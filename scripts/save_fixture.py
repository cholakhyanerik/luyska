"""Save real ENA outage pages as parser fixtures (LUY-023, D-052).

    uv run python scripts/save_fixture.py save [--lang hy ru] [--part planned] [--replace]
    uv run python scripts/save_fixture.py captures --lang hy [--since 2022]
    uv run python scripts/save_fixture.py save --lang hy --wayback 20250324101500 ...
    uv run python scripts/save_fixture.py prune [--delete]

`save` fetches ENA's outage page (`Info.aspx?id=5`) in each language — live through the app's
`Fetcher`, or as the Wayback Machine captured it — cuts the announcement parts out of it and
writes them to `tests/fixtures/ena/<yyyy-mm-dd>-<lang>.html`, the Yerevan date ENA served the
page (the planned parser takes the year from it). `sources.json` beside them records each
file's source URL, that moment, its parts and a SHA-256 of the file: a test refuses a fixture
edited by hand. `captures` lists the Wayback Machine's captures of the page, one a day;
`prune` lists the fixtures the current rules refuse (`--delete` removes them).

Parts, by element id (the same since 2017; the emergency table since 2020):
- planned: `span#ctl00_ContentPlaceHolder1_attenbody`, the planned-outage announcement;
- emergency: `table#ctl00_ContentPlaceHolder1_vtarayin`, the emergency and preventive log.

A part is a byte-exact slice of the page, CRLF line endings included (ENA's own; the fixtures
are `-text` in `.gitattributes`): cut, never rewritten. A slice whose text differs from the
element as BeautifulSoup reads it in the whole page is refused. The rest of the page (scripts,
`__VIEWSTATE`, menus) is left out. A page whose every part repeats an existing fixture of its
language is skipped, so captures can be saved in bulk; an existing file is not fetched again.

Personal data (D-052): the repo is public, and masking names would rewrite the page, so a part
that may name a person is not saved (`personal_data()`): marker words (sole trader, owner,
family, citizen, natural person, «…» subscriber or private house), a quoted surname followed by
no legal form or place word, a phone number other than ENA's line, Word's author metadata. It
reads the markup, and the text with and without spaces between tags (Word splits words into
runs of a letter or two).

A capture is fetched raw (`<timestamp>id_`, no toolbar) by this script's own client (the app's
`Fetcher` allows ENA only): only `https://web.archive.org`, a redirect only to the same capture
of a spelling of the page's URL (checked before httpx parses `Location`), each request under a
wall-clock limit (an `httpx.AsyncClient` under `asyncio.timeout`, as in the `Fetcher`, D-051),
`identity` only, a pause between requests, 3 attempts while it is busy (it often answers 503
for a while), a 429 ends the run. Page text is outsider text: only checked values
(timestamps, file names, counts) and our own messages are printed.
"""

import argparse
import asyncio
import gc
import hashlib
import json
import re
import sys
import time
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
from html.parser import HTMLParser
from pathlib import Path
from types import TracebackType
from typing import Any, Final, Self

import httpx
from bs4 import BeautifulSoup

from luyska.parsers.fetch import Fetcher, FetchError, user_agent
from luyska.times import utc_now, yerevan_date

ROOT: Final = Path(__file__).resolve().parents[1]
FIXTURES: Final = ROOT / "tests" / "fixtures" / "ena"
SOURCES: Final = "sources.json"
ABOUT: Final = (
    "Real ENA outage pages (Info.aspx?id=5), cut by scripts/save_fixture.py (LUY-023): each "
    "file holds the listed parts as byte-exact slices of the page served at `captured` (UTC), "
    "from `url` (ENA itself or a raw Wayback Machine capture). Never edit a fixture by hand: "
    "a test checks `sha256`."
)

LANGS: Final = {"hy": 1, "en": 2, "ru": 3}  # ENA's `lang` parameter
PAGE: Final = "https://www.ena.am/Info.aspx?id=5&lang={}"
PARTS: Final = {
    "planned": "ctl00_ContentPlaceHolder1_attenbody",
    "emergency": "ctl00_ContentPlaceHolder1_vtarayin",
}
HEAD: Final = '<!DOCTYPE html>\n<meta charset="utf-8">\n'

# --- Personal data (D-052) --------------------------------------------------------------------
# Words that put people's names in an announcement: sole traders, owners, families, citizens
# (ENA's short «քաղ» and a dot before a quoted name), natural persons, a quoted name as a
# subscriber or a private house (a quoted name before «ոչ բնակիչ-բաժանորդ» is mostly a company
# or a station). English words count not after a hyphen: Word's CSS says `font-family`.
# Initials and surnames alone are not searched for: street names carry them too.
_OPEN: Final = '«“„"\uf6b6'  # ENA also writes « » as private-use U+F6B6 and U+F6B7
_CLOSE: Final = '»”“"\uf6b7'
NAMES_PEOPLE: Final = re.compile(
    r"(?<!\w)(?:ԱՁ|Ա\s*[/.․]\s*Ձ|Ֆ\s*/\s*Ա|ИП|И\.\s*П\.|ЧП|IE)(?!\w)"
    r"|անհատ\s+ձեռնարկատեր|սեփականատեր|տնատեր|տանտեր|ընտանիք|քաղաքացի(?!ական)"
    r"|ֆիզիկական\s+անձ"
    rf"|(?<!\w)քաղ\s*[.․]\s*[{_OPEN}]"
    rf"|[{_CLOSE}]\s*(?:բաժանորդ|առանձնատ|սեփական\s+տ)"
    r"|собственник|владел|сем(?:ья|ьи|ье|ей)(?!\w)|гражданин|(?<!\w)гр\.\s*[«“\"А-ЯЁ]"
    r"|индивидуальн\w*\s+предпринимател|физическ\w*\s+лиц|физ\.?\s*лиц"
    r"|(?<![\w-])(?:owners?|famil(?:y|ies)|citizens?|individual\s+entrepreneurs?)(?!\w)",
    re.IGNORECASE,
)
# A run of quoted names («A», «B» և «C») and the word after it. A name in the run whose last
# word ends like a surname names a person, unless that word is a legal form or a place word,
# or a legal form stands before the run, as in Russian (LLCs and blocks are named after people
# too; «ՍՊԸ» may be split by a tag). Not surnames:
# -ության (genitive of -ություն), -կայան (station, substation), -ունի (Էրեբունի).
_QUOTE: Final = rf"[{_OPEN}][^{_OPEN}{_CLOSE}]{{1,80}}[{_CLOSE}]"
QUOTED: Final = re.compile(_QUOTE)
QUOTED_RUN: Final = re.compile(rf"({_QUOTE}(?:\s*(?:,|և|и|and)\s*{_QUOTE})*)\s*(\S*)")
SURNAME: Final = re.compile(
    r"(?:(?<!ութ)(?<!կա)յան|յանց|ենց|ունց|ян|янц|[оеё]в|[оеё]ва|yan|ian|yants)"
    r"(?:ներ|ների|ы)?$",
    re.IGNORECASE,
)
LEGAL_FORM: Final = re.compile(
    r"ՍՊ|ՓԲԸ|ԲԲԸ|ԲԸ|ՊՈԱԿ|ՀՈԱԿ|ՀԿ|ընկերությ|հիմնադրամ|կոոպերատիվ"
    r"|ООО|ЗАО|ОАО|ОДО|АО|ГНКО|фонд|кооператив|LLC|CJSC|OJSC|JSC|LTD",
    re.IGNORECASE,
)
PLACE: Final = re.compile(
    r"թաղամաս|թաղ|կոչվող|տարածք|փողոց|պողոտա|նրբանց|այգի|զանգված|ավան|հրապարակ"
    r"|микрорайон|квартал|улиц|проспект|массив|район|парк|площад",
    re.IGNORECASE,
)
# A phone number: 8 to 13 digits with spaces, hyphens, dots or brackets between them (never
# across lines: every text node is a line), the log's start times taken out first.
PHONE: Final = re.compile(r"(?<!\d)\+?\(?\d(?:[ \t\-().]{0,3}\d){7,12}(?!\d)")
ENA_LINES: Final = frozenset({"080000180"})  # 0 8000 0 180, ENA's own service line
START: Final = re.compile(r"[0-9]{2}\.[0-9]{2}\.[0-9]{4} [0-9]{2}:[0-9]{2}")
# What a Word paste may carry about its author: document properties, a local file path.
WORD_META: Final = re.compile(
    r"<o:(?:Author|LastAuthor|Manager|Company)\b|\bw:(?:author|initials)\b|file:/"
    r"|\b[a-z]:[\\/]+(?:Users|Documents and Settings)[\\/]",
    re.IGNORECASE,
)

# --- The Wayback Machine ----------------------------------------------------------------------
WAYBACK: Final = "https://web.archive.org/web/{}id_/{}"
CDX: Final = "https://web.archive.org/cdx/search/cdx"
TIMESTAMP: Final = re.compile(r"[0-9]{14}")
FIRST_CAPTURE: Final = datetime(1996, 1, 1, tzinfo=UTC)
# Where a capture may redirect: the same capture under another spelling of the page's URL.
CAPTURE: Final = re.compile(
    r"https://web\.archive\.org/web/([0-9]{14})id_/https?://(?:www\.)?ena\.am(?::80|:443)?"
    r"/[Ii]nfo\.aspx\?(?:id=5&lang=([123])|lang=([123])&id=5)"
)
CDX_LINE: Final = re.compile(r"([0-9]{14}) 200")
TIMEOUT: Final = httpx.Timeout(30.0)  # each network operation
DEADLINE: Final = 60.0  # seconds for one whole request: headers and body, however slow
MAX_PAGE: Final = 8 * 1024 * 1024  # a capture of 2020 is 1.2 MB
MAX_CDX: Final = 1024 * 1024
PAUSE: Final = 4.0  # seconds between requests to the Wayback Machine (15 a minute)
ATTEMPTS: Final = 3  # per capture: the Wayback Machine often answers 503 for a while
BACKOFF: Final = (15.0, 45.0)  # seconds before attempts 2 and 3
BUSY_STATUSES: Final = frozenset({500, 502, 503, 504})
MAX_REDIRECTS: Final = 3


class FixtureError(Exception):
    """A page that cannot become a fixture; the message is our own text."""


class SlowDown(FixtureError):
    """The Wayback Machine asked us to stop (429): end the run."""


class Busy(FixtureError):
    """A server error, timeout or network error: worth another attempt after a pause."""


@dataclass(frozen=True, slots=True)
class Source:
    url: str  # where the bytes came from: ENA or a raw Wayback capture
    captured: datetime  # when ENA served the page, UTC
    text: str


class _Cutter(HTMLParser):
    """Offsets of the elements with the wanted ids: from `<` of the start tag to `>` of the
    matching end tag, counting nested elements of the same name."""

    def __init__(self, text: str, ids: Collection[str]) -> None:
        super().__init__(convert_charrefs=False)
        self._text = text
        self._lines = [0, *(m.end() for m in re.finditer("\n", text))]
        self._wanted = frozenset(ids)
        self._open: tuple[str, str, int] | None = None  # id, tag, start offset
        self._depth = 0
        self.found: dict[str, tuple[int, int]] = {}

    def _offset(self) -> int:
        line, column = self.getpos()
        return self._lines[line - 1] + column

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._open is None:
            ident = dict(attrs).get("id")
            if ident in self._wanted and ident not in self.found:
                self._open = (ident, tag, self._offset())
                self._depth = 1
        elif tag == self._open[1]:
            self._depth += 1

    def handle_endtag(self, tag: str) -> None:
        if self._open is None or tag != self._open[1]:
            return
        self._depth -= 1
        if self._depth == 0:
            ident, _, start = self._open
            end = self._text.find(">", self._offset())
            if end != -1:
                self.found[ident] = (start, end + 1)
            self._open = None


def _text_of(markup: BeautifulSoup, ident: str) -> str | None:
    tag = markup.find(id=ident)
    return None if tag is None else " ".join(tag.get_text(" ").split())


def in_order(parts: Collection[str]) -> list[str]:
    """The named parts once each, in page order: how a fixture holds and records them."""
    return [part for part in PARTS if part in parts]


def cut(text: str, parts: Collection[str]) -> dict[str, str]:
    """The named parts of a page, each a byte-exact slice; `FixtureError` when one is missing
    or its slice reads differently from the element in the whole page."""
    parts = in_order(parts)
    cutter = _Cutter(text, [PARTS[part] for part in parts])
    cutter.feed(text)
    cutter.close()
    whole = BeautifulSoup(text, "html.parser")
    slices = {}
    for part in parts:
        ident = PARTS[part]
        if ident not in cutter.found:
            raise FixtureError(f"no {part} part on the page, or it never ends")
        start, end = cutter.found[ident]
        piece = text[start:end]
        if _text_of(BeautifulSoup(piece, "html.parser"), ident) != _text_of(whole, ident):
            raise FixtureError(f"the {part} part could not be cut whole")
        slices[part] = piece
    return slices


def quoted_people(text: str) -> bool:
    """Whether a quoted name ending like a surname stands without a legal form or place word."""
    for run in QUOTED_RUN.finditer(text):
        before = text[max(0, run.start() - 12) : run.start()].split()
        if (
            LEGAL_FORM.match(run[2])
            or PLACE.match(run[2])
            or (before and LEGAL_FORM.fullmatch(before[-1]))
        ):
            continue
        for item in QUOTED.findall(run[1]):
            words = item[1:-1].split()
            if words and SURNAME.search(words[-1].strip(".,:;-՝`'")):
                return True
    return False


def phone_numbers(text: str) -> set[str]:
    """Phone numbers in `text` (digits only), other than ENA's own line."""
    found = {re.sub(r"\D", "", m[0]) for m in PHONE.finditer(START.sub(" ", text))}
    return {digits for digits in found if len(digits) <= 13} - ENA_LINES


def personal_data(part: str, piece: str) -> str | None:
    """Why a cut part may hold personal data (D-052), as our own words; None when it holds none."""
    if WORD_META.search(piece):
        return "carries Word's author or file metadata"
    markup = BeautifulSoup(piece, "html.parser")
    spaced = " ".join(markup.get_text(" ").split())
    joined = " ".join(markup.get_text("").split())  # words Word split into runs, whole again
    if any(NAMES_PEOPLE.search(text) for text in (piece, spaced, joined)) or any(
        quoted_people(text) for text in (spaced, joined)
    ):
        return "names people"
    # Every text node a line: in the log a house and the count after it never run together.
    lines = [markup.get_text("\n")] + ([joined] if part == "planned" else [])
    if any(phone_numbers(text) for text in lines):
        return "gives a phone number"
    return None


def document(slices: Mapping[str, str]) -> bytes:
    return (HEAD + "\n".join(slices.values()) + "\n").encode("utf-8")


def part_texts(content: bytes, parts: Collection[str]) -> dict[str, str]:
    """The text of each part a fixture holds, spaces collapsed: what makes two pages equal."""
    markup = BeautifulSoup(content.decode("utf-8"), "html.parser")
    texts = {part: _text_of(markup, PARTS[part]) for part in in_order(parts)}
    return {part: text for part, text in texts.items() if text is not None}


@cache
def _recorded_texts(path: Path, sha256: str, parts: tuple[str, ...]) -> dict[str, str]:
    del sha256  # part of the key: a replaced file is read again
    return part_texts(path.read_bytes(), parts)


def fixture_name(captured: datetime, lang: str) -> str:
    return f"{yerevan_date(captured).isoformat()}-{lang}.html"


def read_sources(folder: Path) -> dict[str, Any]:
    path = folder / SOURCES
    if not path.exists():
        return {"about": ABOUT, "fixtures": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def write_sources(folder: Path, sources: dict[str, Any]) -> None:
    sources = {"about": ABOUT, "fixtures": dict(sorted(sources["fixtures"].items()))}
    text = json.dumps(sources, ensure_ascii=False, indent=2) + "\n"
    (folder / SOURCES).write_text(text, encoding="utf-8", newline="\n")


def lang_of(name: str) -> str:
    return name.removesuffix(".html").rsplit("-", 1)[1]


def save(
    source: Source,
    lang: str,
    parts: Collection[str],
    *,
    folder: Path = FIXTURES,
    replace: bool = False,
) -> str:
    """Write the fixture of one page and record it; return its file name. `FixtureError` when
    a part may hold personal data, when the file exists (unless `replace`) or when it repeats
    an existing fixture of its language part for part."""
    slices = cut(source.text, parts)
    for part, piece in slices.items():
        if reason := personal_data(part, piece):
            raise FixtureError(f"its {part} part {reason} (D-052)")
    content = document(slices)
    name = fixture_name(source.captured, lang)
    sources = read_sources(folder)
    if name in sources["fixtures"] and not replace:
        raise FixtureError(f"{name} exists (--replace to fetch it again)")
    texts = part_texts(content, slices)
    for other, entry in sources["fixtures"].items():
        if other == name or lang_of(other) != lang or not set(slices) <= set(entry["parts"]):
            continue
        if _recorded_texts(folder / other, entry["sha256"], tuple(slices)) == texts:
            raise FixtureError(f"same {' and '.join(slices)} as {other}")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(content)
    sources["fixtures"][name] = {
        "url": source.url,
        "captured": source.captured.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "parts": list(slices),
        "sha256": hashlib.sha256(content).hexdigest(),
    }
    write_sources(folder, sources)
    return name


def refused(folder: Path = FIXTURES) -> dict[str, str]:
    """The recorded fixtures the current rules would not save, each with the reason."""
    found = {}
    for name, entry in read_sources(folder)["fixtures"].items():
        slices = cut((folder / name).read_bytes().decode("utf-8"), entry["parts"])
        for part, piece in slices.items():
            if reason := personal_data(part, piece):
                found[name] = f"its {part} part {reason}"
                break
    return found


def decode(content: bytes, charset: str | None) -> str:
    if (charset or "utf-8").strip().lower() not in ("utf-8", "utf8"):
        raise FixtureError("the page is not UTF-8")
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        raise FixtureError("the page is not valid UTF-8") from None


def fetch_live(fetcher: Fetcher, lang: str) -> Source:
    url = PAGE.format(LANGS[lang])
    try:
        page = fetcher.get(url)
    except FetchError as exc:
        raise FixtureError(f"ENA: {exc}") from None
    if page.content is None:  # a 304 needs validators, and none were sent
        raise FixtureError("ENA: no content")
    return Source(url, utc_now(), decode(page.content, page.charset))


def capture_time(timestamp: str, *, now: datetime | None = None) -> datetime:
    """The UTC moment of a capture timestamp (`yyyymmddhhmmss`), between 1996 and now."""
    if not TIMESTAMP.fullmatch(timestamp):
        raise FixtureError("a capture timestamp is 14 digits")
    try:
        moment = datetime.strptime(timestamp, "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    except ValueError:
        raise FixtureError("a capture timestamp is a date and time") from None
    if not FIRST_CAPTURE <= moment <= (now or utc_now()):
        raise FixtureError("a capture timestamp lies between 1996 and now")
    return moment


@dataclass(frozen=True, slots=True)
class Answer:
    location: str | None  # a redirect's target, checked: a capture of ENA's page
    charset: str | None
    content: bytes


def _target(response: httpx.Response) -> str:
    try:
        target = str(response.request.url.join(response.headers["location"].strip()))
    except httpx.InvalidURL, ValueError:  # IDNA errors are ValueErrors
        raise FixtureError("redirect to something that is not a URL") from None
    if not CAPTURE.fullmatch(target):
        raise FixtureError("redirect away from this page's captures")
    return target


async def _check_location(response: httpx.Response) -> None:
    # Response hooks run before httpx parses `Location` for `next_request`, which raises a
    # protocol error (counted as busy) on a malformed one (D-051).
    if response.has_redirect_location:
        _target(response)


def _status(response: httpx.Response) -> None:
    if response.status_code == 429:
        raise SlowDown("the Wayback Machine asks to slow down (HTTP 429): try again later")
    if response.status_code in BUSY_STATUSES:
        raise Busy(f"HTTP {response.status_code}")
    if response.status_code != 200:
        raise FixtureError(f"HTTP {response.status_code}")


async def _read(response: httpx.Response, limit: int) -> bytes:
    if response.headers.get("content-encoding", "").strip().lower() not in ("", "identity"):
        raise FixtureError("compressed answer")  # httpx would inflate it before our cap
    length = response.headers.get("content-length", "").strip()
    if length.isascii() and length.isdigit() and (len(length) > 18 or int(length) > limit):
        raise FixtureError(f"answer larger than {limit} bytes")
    chunks, size = [], 0
    async for chunk in response.aiter_bytes():  # identity only: the bytes as sent
        size += len(chunk)
        if size > limit:
            raise FixtureError(f"answer larger than {limit} bytes")
        chunks.append(chunk)
    return b"".join(chunks)


class Wayback:
    """The Wayback Machine through one `httpx.AsyncClient` on its own event loop; each request,
    headers and body, runs under `DEADLINE`: httpx's timeouts bound one read each, and headers
    sent a byte at a time or endless `1xx` answers hold a synchronous client forever (D-051)."""

    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._runner = asyncio.Runner()
        self._client = httpx.AsyncClient(
            headers={"User-Agent": user_agent(), "Accept-Encoding": "identity"},
            timeout=TIMEOUT,
            follow_redirects=False,
            event_hooks={"response": [_check_location]},
            transport=transport,
            trust_env=False,  # no proxy, .netrc or certificate paths from the environment
        )
        self._closed = False

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._runner.run(self._client.aclose())
        finally:
            self._runner.close()
            gc.collect()  # a handshake cut by the deadline leaves its socket to the collector

    def get(self, url: str, *, limit: int, params: Mapping[str, str] | None = None) -> Answer:
        """One request; a redirect is returned (its target checked), not followed."""
        try:
            return self._runner.run(self._get(url, limit, params))
        except FixtureError:
            raise
        except TimeoutError:
            raise Busy(f"request took longer than {DEADLINE:g} s") from None
        except httpx.TransportError as exc:  # timeouts, refused connections, broken streams
            raise Busy(type(exc).__name__) from None
        except (httpx.HTTPError, UnicodeError) as exc:  # by class name: the text may quote
            raise FixtureError(type(exc).__name__) from None

    async def _get(self, url: str, limit: int, params: Mapping[str, str] | None) -> Answer:
        async with (
            asyncio.timeout(DEADLINE),
            self._client.stream("GET", url, params=params) as response,
        ):
            if response.has_redirect_location:
                return Answer(_target(response), None, b"")
            _status(response)
            return Answer(None, response.charset_encoding, await _read(response, limit))


def fetch_capture(wayback: Wayback, timestamp: str, lang: str) -> Source:
    """The page as the Wayback Machine captured it at `timestamp` (UTC, 14 digits)."""
    captured = capture_time(timestamp)
    url = WAYBACK.format(timestamp, PAGE.format(LANGS[lang]))
    for _ in range(MAX_REDIRECTS + 1):
        answer = wayback.get(url, limit=MAX_PAGE)
        if answer.location is None:
            return Source(url, captured, decode(answer.content, answer.charset))
        found = CAPTURE.fullmatch(answer.location)
        if found is None or (found[2] or found[3]) != str(LANGS[lang]):
            raise FixtureError("redirect away from this page's captures")
        if found[1] != timestamp:
            raise FixtureError(f"no such capture; the nearest is {found[1]}")
        url = answer.location
    raise FixtureError(f"more than {MAX_REDIRECTS} redirects")


def fetch_patiently(
    wayback: Wayback, timestamp: str, lang: str, pause: Callable[[float], None]
) -> Source:
    """`fetch_capture`, tried `ATTEMPTS` times while the Wayback Machine is busy."""
    for attempt in range(1, ATTEMPTS):
        try:
            return fetch_capture(wayback, timestamp, lang)
        except Busy:
            pause(BACKOFF[attempt - 1])
    return fetch_capture(wayback, timestamp, lang)


def list_captures(wayback: Wayback, lang: str, since: int | None = None) -> list[str]:
    """Timestamps of the Wayback Machine's captures of the page (HTTP 200), one a UTC day;
    lines that are not a capture between 1996 and now are left out."""
    params = {
        "url": f"ena.am/Info.aspx?id=5&lang={LANGS[lang]}",
        "fl": "timestamp,statuscode",
        "filter": "statuscode:200",
        "collapse": "timestamp:8",
    }
    if since is not None:
        params["from"] = str(since)
    answer = wayback.get(CDX, limit=MAX_CDX, params=params)
    if answer.location is not None:
        raise FixtureError("the index answered with a redirect")
    stamps = []
    for line in answer.content.decode("ascii", errors="replace").splitlines():
        if found := CDX_LINE.fullmatch(line.strip()):
            try:
                capture_time(found[1])
            except FixtureError:
                continue
            stamps.append(found[1])
    return stamps


def _say(line: str) -> None:
    print(line, flush=True)


def run_save(
    args: argparse.Namespace,
    *,
    wayback_factory: Callable[[], Wayback] = Wayback,
    fetcher_factory: Callable[[], Fetcher] = Fetcher,
    pause: Callable[[float], None] = time.sleep,
    folder: Path = FIXTURES,
) -> int:
    parts = in_order(args.part or PARTS)
    langs = args.lang or (["hy"] if args.wayback else ["hy", "ru"])
    failed = 0

    def skip(label: str, reason: str) -> None:
        nonlocal failed
        failed += 1
        _say(f"skipped {label}: {reason}")

    def recorded(name: str) -> bool:
        return not args.replace and name in read_sources(folder)["fixtures"]

    def store(source: Source, lang: str) -> None:
        try:
            _say(f"saved {save(source, lang, parts, folder=folder, replace=args.replace)}")
        except FixtureError as exc:
            skip(fixture_name(source.captured, lang), str(exc))

    if not args.wayback:
        with fetcher_factory() as fetcher:
            for lang in langs:
                if recorded(name := fixture_name(utc_now(), lang)):
                    skip(name, "exists (--replace to fetch it again)")
                    continue
                try:
                    store(fetch_live(fetcher, lang), lang)
                except FixtureError as exc:
                    skip(lang, str(exc))
        return 1 if failed else 0
    requested = False
    with wayback_factory() as wayback:
        for lang in langs:
            for timestamp in args.wayback:
                try:
                    name = fixture_name(capture_time(timestamp), lang)
                except FixtureError as exc:
                    skip(f"{timestamp} {lang}", str(exc))
                    continue
                if recorded(name):
                    skip(name, "exists (--replace to fetch it again)")
                    continue
                if requested:
                    pause(PAUSE)
                requested = True
                try:
                    store(fetch_patiently(wayback, timestamp, lang, pause), lang)
                except SlowDown as exc:
                    _say(f"stopped at {timestamp} {lang}: {exc}")
                    return 1
                except FixtureError as exc:
                    skip(f"{timestamp} {lang}", str(exc))
    return 1 if failed else 0


def run_captures(
    args: argparse.Namespace, *, wayback_factory: Callable[[], Wayback] = Wayback
) -> int:
    with wayback_factory() as wayback:
        try:
            stamps = list_captures(wayback, args.lang, args.since)
        except FixtureError as exc:
            _say(f"failed: {exc}")
            return 1
    for stamp in stamps:
        _say(f"{stamp}  {fixture_name(capture_time(stamp), args.lang)}")
    _say(f"{len(stamps)} captures")
    return 0


def run_prune(args: argparse.Namespace, *, folder: Path = FIXTURES) -> int:
    found = refused(folder)
    for name, reason in sorted(found.items()):
        _say(f"{name}: {reason}")
    if found and args.delete:
        sources = read_sources(folder)
        for name in found:
            (folder / name).unlink()
            del sources["fixtures"][name]
        write_sources(folder, sources)
        _say(f"deleted {len(found)}")
    elif found:
        _say(f"{len(found)} refused (--delete removes them)")
    return 0


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    commands = top.add_subparsers(dest="command", required=True)
    saving = commands.add_parser("save", help="save fixtures of the live page or of captures")
    saving.add_argument("--lang", choices=LANGS, nargs="+", help="default: hy ru; hy for captures")
    saving.add_argument("--wayback", nargs="+", metavar="TIMESTAMP", help="capture timestamps")
    saving.add_argument("--part", choices=PARTS, action="append", help="default: all parts")
    saving.add_argument("--replace", action="store_true", help="overwrite an existing fixture")
    listing = commands.add_parser("captures", help="list the Wayback Machine's captures")
    listing.add_argument("--lang", choices=LANGS, default="hy")
    listing.add_argument("--since", type=int, help="first year")
    pruning = commands.add_parser("prune", help="list fixtures the current rules refuse")
    pruning.add_argument("--delete", action="store_true", help="remove them and their records")
    return top


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "captures":
        return run_captures(args)
    if args.command == "prune":
        return run_prune(args)
    return run_save(args)


if __name__ == "__main__":
    sys.exit(main())
