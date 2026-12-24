"""List the decisions of Yerevan's council that name or rename a street (LUY-147, D-073).

    uv run python scripts/council_namings.py --since 2026-12 [--until 2026-12]

Run it with every `fetch_streets.py`, from the month of the last run: the council names streets
nearly every month, and OpenStreetMap follows late. It reads the lists of
`www.yerevan.am/hy/elders-decisions/archive/<year>/<month>/`, every page of each month (the month
of publication, days after the decision's own date), and prints a line per decision: number,
date, link, title. Read each one and settle its names in `data/street_overrides.json`
(`.claude/rules/parsers.md`).

- A title counts when it holds a word of naming and a word for a street, block, square or another
  place the directory has (in any case; the site also types «ՈԻ» for «ՈՒ»).
- The site cuts a list's text at some 200 to 450 characters and ends each with "..." either way. A
  title that never reaches its last word («մասին») is listed as "title cut", whatever is left.
- A decision that changes an older one names it only by date and number («2017 … N 724-Ն»), and
  may rename a street so (625-Ն of 2026 did). Each one cited is looked up in the list of its own
  month, then of the next; when that is a naming, the change is listed as "changes 724-Ն". Those
  the lists do not hold (mostly the mayor's) are named on stderr.
- Not found: a street named only in a decision's text, a change of a change.
- "?" stands for a number or date the list's text does not give in a known form. The site has
  slips (one number on two decisions): cite what the decision itself says.

A list that lost items looks like a quiet month, so the run stops at a page that is not the month
and page number asked for, holds no item without saying «no results», holds an item without its
link or text, one inside another or one of far more text than the site shows, links to a
decision outside its items, or links to further pages in another form. Requests go through the
parsers' `Fetcher` (one connection, its limits, this script's host only) with a pause between
them. Page text is outsider text: it is printed only through `osm_snapshot.show()`, a link only
in a decision's form, and error messages hold only our own text and checked values.
"""

import argparse
import re
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Final

import httpx
from bs4 import BeautifulSoup, Tag
from bs4.exceptions import ParserRejectedMarkup
from osm_snapshot import show

from luyska.parsers.fetch import Fetcher, FetchError
from luyska.times import yerevan_today

HOST: Final = "www.yerevan.am"
DECISIONS: Final = "/hy/elders-decisions/"
FIRST: Final = (2009, 1)  # the archive's first year
PAUSE: Final = 1.0  # seconds between requests
MAX_PAGE: Final = 1024 * 1024  # bytes; a list page has 0.2 MB
MAX_PAGES: Final = 10  # per month; the longest had 4 by 2026
PAGE_ITEMS: Final = 12  # what the site lists on a full page
MAX_ITEMS: Final = 20  # per page
MAX_TEXT: Final = 1000  # characters of an item's text; the longest had 556 by 2026
TITLE_LIMIT: Final = 300  # characters printed

NO_RESULTS: Final = "Արդյունքներ չկան"
MONTH: Final = re.compile(r"(20[0-9]{2})-(0[1-9]|1[0-2])")
LINK: Final = re.compile(rf"{DECISIONS}[a-z0-9-]{{1,60}}/")
PAGE_LINK: Final = re.compile(
    r"/(?:hy|ru|en)/elders-decisions/archive/[0-9]{4}/[0-9]{1,2}/\?page=([0-9]{1,4})"
)
MONTHS: Final = (
    "հունվարի", "փետրվարի", "մարտի", "ապրիլի", "մայիսի", "հունիսի", "հուլիսի", "օգոստոսի",
    "սեպտեմբերի", "հոկտեմբերի", "նոյեմբերի", "դեկտեմբերի",
)  # fmt: skip
# «13 հոկտեմբերի 2026թ. N 672-Ն/», «… ԱՎԱԳԱՆԻ 08 սեպտեմբերի 2026թ. N 651-Ա ՈՐՈՇՈՒՄ»,
# «… 06.07.2009թ. N 2/2-8-Ա ՈՐՈՇՈՒՄԸ», «26 նոյեմբերի 2014 թվական» without a number.
HEAD: Final = re.compile(
    rf"(?<![0-9])(?:([0-9]{{1,2}}) ?({'|'.join(MONTHS)})|([0-9]{{1,2}})\. ?([0-9]{{1,2}})\.)"
    r" ?,? ?(20[0-9]{2}) ?,? ?(?:թվական|թ)?[.,]{0,2}"
    r"(?: ?(?:N|Հ\.)? ?-? ?([0-9][0-9/-]{0,10}?) ?[-\N{EN DASH}]? ?([ԱՆ])(?=ՈՐՈՇ|\W|$))?"
    r"(?: ?ՈՐՈՇՈ[ՒԻ]Մ(?!ՆԵՐ)Ը?)?[ /]{0,3}",
    re.IGNORECASE,
)
HEAD_LENGTH: Final = 100  # characters, the letterhead before it included
# The parts of «2017 ԹՎԱԿԱՆԻ ՄԱՅԻՍԻ 30-Ի N 724-Ն ԵՎ 725-Ն, ՀՈՒՆԻՍԻ 2-Ի № 7-Ա» in a folded title: a
# year holds for the dates after it, a date for the numbers after it.
CITED: Final = re.compile(
    rf"(20[0-9]{{2}}) ?Թ|({'|'.join(month.upper() for month in MONTHS)}) ?([0-9]{{1,2}}) ?-? ?[ԻՒ]"
    r"|(?<![0-9/-])([0-9][0-9/-]{0,10}?) ?[-\N{EN DASH}] ?([ԱՆ])(?=ՈՐՈՇ|\W|$)"
)
CHANGES: Final = re.compile(r"ՈՐՈՇ(?:ՄԱՆ|ՈՒՄՆԵՐԻ|ՈՒՄԸ|ՈՒՄՆԵՐԸ)(?!\w)")
# The title's last word: in capitals it is not the last while more capitals follow («… «ՏՈՒՐՔԵՐԻ
# ՄԱՍԻՆ» ՕՐԵՆՔՈՎ ՆԱԽԱՏԵՍՎԱԾ …»), but the text's first word, or «Հ. 259-Ա», ends it.
END: Final = re.compile(r"(?<!\w)(?:[Մմ]ասին|ՄԱՍԻՆ(?!\W{0,4}[Ա-Ֆ]{2}))(?!\w)")
CUT: Final = re.compile(r"(?:&[a-z]{0,6})? ?\.\.\.$")  # an HTML entity may be cut in two
NAMING: Final = re.compile(r"ԱՆՎԱՆԱԿՈՉ|ԱՆՎԱՆԱՓՈԽ|ՎԵՐԱՆՎԱՆ|ԱՆՎԱՆՈՒՄ")
STREET: Final = re.compile(  # a test holds it to the type words of the directory's names
    r"ՓՈՂՈՑ|ՊՈՂՈՏԱ|ՆՐԲԱՆ|ՓԱԿՈՒՂ|ԽՃՈՒՂ|ՄԱՅՐՈՒՂ|ՃԱՆԱՊԱՐՀ|ԵՐԹՈՒՂ|ԱՆՑՈՒ[ՂՄ]|ԾԱՌՈՒՂ|ՀՐԱՊԱՐԱԿ"
    r"|ԹԱՂԱՄԱՍ|ԶԱՆԳՎԱԾ|ՄԻԿՐՈՇՐՋԱՆ|ԿԱՄՈՒՐՋ|ԿԱՄՐՋ|ԿԱՅԱՐԱՆ|(?<!ՄԻ )ՇԱՐՔ"
)

Month = tuple[int, int]
_MONTH_NUMBERS: Final = {name.upper(): number for number, name in enumerate(MONTHS, 1)}


class ListError(RuntimeError):
    """A list that cannot be read whole; the message holds only our text and checked values."""


@dataclass(frozen=True, slots=True)
class Decision:
    number: str  # «672-Ն»; "?" when the list's text gives none
    day: str  # its own date, ISO; "?" likewise
    path: str  # matches `LINK`
    title: str  # outsider text: print it through `show()`
    cut: bool  # the title does not reach its last word

    @property
    def folded(self) -> str:
        return self.title.upper().replace("ՈԻ", "ՈՒ")

    @property
    def cited(self) -> list[tuple[str, str]]:
        """Date and number of each decision the title says this one changes or repeals, once;
        "?" for what it does not say in a known form."""
        text, found = self.folded, []
        year = day = "?"
        for match in CITED.finditer(text):
            if match[1]:
                year, day = match[1], "?"
            elif match[2]:
                month = _MONTH_NUMBERS[match[2]]
                day = _iso(year, month, match[3]) if year != "?" else "?"
            else:
                found.append((day, f"{match[4]}-{match[5]}"))
        if not found and CHANGES.search(text):
            return [("?", "?")]
        return list(dict.fromkeys(found))

    @property
    def names_a_street(self) -> bool:
        """Whether the title holds both words, or is cut and holds one, or none is left of it."""
        naming, street = NAMING.search(self.folded), STREET.search(self.folded)
        if self.cut:
            return bool(naming or street or not self.title)
        return bool(naming and street)

    @property
    def listed(self) -> bool:
        return self.cut or self.names_a_street

    def line(self, note: str = "") -> str:
        note += "title cut: " if self.cut else ""
        title = show(self.title, TITLE_LIMIT)
        return f"{self.number}  {self.day}  https://{HOST}{self.path}  {note}{title}"


def _iso(year: str, month: int, day: str) -> str:
    try:
        return date(int(year), month, int(day)).isoformat()
    except ValueError:
        return "?"


def read_text(text: str) -> tuple[str, str, str, bool]:
    """Number, date, title and whether the title is cut, from an item's text in the list."""
    text = CUT.sub("", " ".join(text.split())).strip()
    number = day = "?"
    head = HEAD.search(text, 0, HEAD_LENGTH)
    if head and not END.search(text, 0, head.start()):  # else a date after the title
        month = _MONTH_NUMBERS[head[2].upper()] if head[2] else int(head[4])
        day = _iso(head[5], month, head[1] or head[3])
        if head[6]:
            number = f"{head[6]}-{head[7].upper()}"
        text = text[head.end() :]
    end = END.search(text)
    return number, day, text[: end.end()] if end else text, end is None


def _decision(item: Tag, label: str) -> Decision:
    links = {str(a["href"]) for a in item.find_all("a", href=True)}
    text = item.find("p", class_="discussion-text")
    if len(links) != 1 or not LINK.fullmatch(path := links.pop()) or text is None:
        raise ListError(f"{label}: an item without a decision's link or text")
    if len(content := text.get_text()) > MAX_TEXT:
        raise ListError(f"{label}: an item of more than {MAX_TEXT} characters")
    number, day, title, cut = read_text(content)
    return Decision(number, day, path, title, cut)


def _selected(page: BeautifulSoup, ident: str) -> str | None:
    option = page.select_one(f"select#{ident} option[selected]")
    return None if option is None else str(option.get("value"))


def read_list(html: str, month: Month, number: int) -> tuple[list[Decision], bool]:
    """The decisions of one list page, and whether the month has a page after it."""
    label = f"{month[0]}-{month[1]:02} page {number}"
    try:
        page = BeautifulSoup(html, "html.parser")
    except ParserRejectedMarkup, ValueError:  # such as a character reference of 5 000 digits
        raise ListError(f"{label}: markup that cannot be read") from None
    if (_selected(page, "year"), _selected(page, "month")) != (str(month[0]), str(month[1])):
        raise ListError(f"{label}: not the list of this month")
    current = page.select_one(".pagination .current")
    if (current.get_text(strip=True) if current else "1") != str(number):
        raise ListError(f"{label}: not this page of the list")
    items = page.select("div.discussion-section", limit=MAX_ITEMS + 1)
    if len(items) > MAX_ITEMS:
        raise ListError(f"{label}: more than {MAX_ITEMS} items")
    if page.select_one("div.discussion-section div.discussion-section"):
        raise ListError(f"{label}: an item inside another")
    if not items and (number > 1 or NO_RESULTS not in page.get_text()):
        raise ListError(f"{label}: no items, and the page does not say so")
    found = [_decision(item, label) for item in items]
    links = [str(a["href"]) for a in page.find_all("a", href=True)]
    decisions = {
        link
        for link in links
        if DECISIONS in link and "/archive/" not in link and not link.endswith(DECISIONS)
    }
    if decisions != {decision.path for decision in found}:
        raise ListError(f"{label}: links to decisions outside the items")
    pager = {link for link in links if "page=" in link}
    pager |= {str(a["href"]) for a in page.select(".pagination a[href]")}
    pages = [PAGE_LINK.fullmatch(link) for link in pager]
    if not all(pages):
        raise ListError(f"{label}: a link to further pages in an unknown form")
    return found, max((int(m[1]) for m in pages if m), default=1) > number


def read_month(
    fetcher: Fetcher, month: Month, *, pause: Callable[[float], None] = time.sleep
) -> list[Decision]:
    """Every decision the site lists under `month`, each once, in its order (newest first)."""
    url = f"https://{HOST}{DECISIONS}archive/{month[0]}/{month[1]:02}/"
    found: dict[str, Decision] = {}
    for number in range(1, MAX_PAGES + 1):
        pause(PAUSE)
        try:
            page = fetcher.get(url if number == 1 else f"{url}?page={number}", limit=MAX_PAGE)
        except FetchError as exc:
            raise ListError(f"{month[0]}-{month[1]:02} page {number}: {exc}") from None
        html = (page.content or b"").decode(page.charset or "utf-8", errors="replace")
        decisions, more = read_list(html, month, number)
        for decision in decisions:  # one published meanwhile moves the others a place on
            found.setdefault(decision.path, decision)
        if not more:
            return list(found.values())
    raise ListError(f"{month[0]}-{month[1]:02}: more than {MAX_PAGES} pages")


def after(month: Month) -> Month:
    return (month[0], month[1] + 1) if month[1] < 12 else (month[0] + 1, 1)


class Archive:
    """The site's lists by month, each read once; `last` is the month that has begun."""

    def __init__(self, fetcher: Fetcher, last: Month, pause: Callable[[float], None]) -> None:
        self._fetcher = fetcher
        self._last = last
        self._pause = pause
        self._months: dict[Month, list[Decision]] = {}

    def month(self, month: Month) -> list[Decision]:
        if month not in self._months:
            self._months[month] = read_month(self._fetcher, month, pause=self._pause)
        return self._months[month]

    def find(self, day: str, number: str) -> list[Decision]:
        """The decisions of that date and number (the site has numbers twice): in the list of
        its month, or of the next, as those of a month's last days are published."""
        if day == "?":
            return []
        month = (int(day[:4]), int(day[5:7]))
        for listed in (month, after(month)):
            if FIRST <= listed <= self._last:
                found = [d for d in self.month(listed) if (d.day, d.number) == (day, number)]
                if found:
                    return found
        return []


def changes(archive: Archive, month: Month) -> tuple[list[str], list[str]]:
    """Lines of the month's decisions that change a naming, and what they cite that no list
    holds."""
    lines, unknown = [], []
    for decision in archive.month(month):
        if decision.listed:
            continue
        changed = []
        for day, number in decision.cited:
            found = archive.find(day, number)
            if not found:
                unknown.append(f"{number} of {day} (in {decision.number})")
            elif any(old.names_a_street for old in found):
                changed.append(number)
        if changed:
            lines.append(decision.line(f"changes {', '.join(changed)}: "))
    return lines, unknown


def month_of(value: str) -> Month:
    match = MONTH.fullmatch(value)
    if match is None or (month := (int(match[1]), int(match[2]))) < FIRST:
        raise argparse.ArgumentTypeError(f"a month as YYYY-MM, from {FIRST[0]}-{FIRST[1]:02}")
    return month


def main(
    argv: Sequence[str] | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
    today: date | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--since", type=month_of, required=True, metavar="YYYY-MM")
    parser.add_argument(
        "--until", type=month_of, metavar="YYYY-MM", help="the last month (default: this one)"
    )
    args = parser.parse_args(argv)
    today = today or yerevan_today()
    now = (today.year, today.month)
    until = args.until or now
    if not args.since <= until <= now:
        parser.error("--since is after --until, or a month has not begun")

    month = args.since
    try:
        with Fetcher(transport=transport, sleep=sleep, hosts={HOST}) as fetcher:
            archive = Archive(fetcher, now, sleep)
            while month <= until:
                _run(archive, month)
                month = after(month)
    except ListError as exc:
        print(f"error: {exc}", file=sys.stderr)
        print(f"stopped in {month[0]}-{month[1]:02}, which is not whole", file=sys.stderr)
        return 1
    return 0


def _run(archive: Archive, month: Month) -> None:
    """Print a month: its own namings first, as an older month may fail to be read."""
    decisions = archive.month(month)
    namings = [decision.line() for decision in decisions if decision.listed]
    name = f"{month[0]}-{month[1]:02}"
    print(f"{name}: {len(decisions)} decisions, {len(namings)} listed by title", file=sys.stderr)
    if len(decisions) == PAGE_ITEMS:  # a month may have just as many; a lost pager looks so too
        print("  one full page and no more: check it on the site", file=sys.stderr)
    for line in namings:
        print(line, flush=True)
    lines, unknown = changes(archive, month)
    for line in lines:
        print(line, flush=True)
    if unknown:
        print(f"  cited, in no list, so not checked: {', '.join(unknown)}", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
