"""ENA's emergency log (LUY-024, D-053): its table → rows, the outages they make, and their end.

`table#ctl00_ContentPlaceHolder1_vtarayin` (since 2020) lists one row per address ENA cut off:
`start | address | subscribers`, e.g. `09.12.2026 19:15 | <city>.ԵՐԵՎԱՆ, ԱԳԱՅԱՆ փող. 9 | 153`
(the settlement opens with its type, city or village, abbreviated with a period). It gives a
start, never an end, oldest first. ENA drops a row when the address has power again and keeps
others for months (2 826 rows on 2026-12-13, 933 on 2026-12-20, the oldest from 13.02.2025; 14
of the 82 rows of 2025-03-25 were still there).

`parse_emergency(html, language)` reads the table into an `EmergencyLog`:

- the start is Yerevan wall time (`yerevan_moment`), kept in UTC;
- the address: a settlement and its type (in the village «ԱԳԱՐԱԿ (ԱՇՏԱՐԱԿԻ շրջ.)» the old
  district in brackets is the `region`), maybe an `area` inside it before another comma
  (Yerevan's «ՋՐՎԵԺ, ԲԱՆԱՎԱՆ թաղ. 89», a block before its street: «ԱՋԱՓՆՅԱԿ թաղ., ԱՐԳԻՇՏԻ
  փող. 5»), then a street, block or station and its houses. ENA writes names in capitals and
  type words in small letters, so the street ends with the first type word in small letters
  («Գ.ՆԺԴԵՀԻ ՀՐԱՊԱՐԱԿ մ/կայ.» is a station). What follows is read
  by `parse_houses()`, whose `way` keeps a lane, a dead end or a street inside a block apart
  («ԱՃԱՌՅԱՆ փող. 2 փակ. 6», «ՀԱՑԱՌԱՏ թաղ. ՊԵՏՐՈՎԻ փող.»): the resolver matches
  "<street> <way>" first (LUY-027). Without such a word (blocks: «ԴԱՎԹԱՇԵՆ-4 41»,
  «ՆՈՐԱԳՅՈՒՂ 265») the last token is the house when it starts with a digit, and «-4» stays in
  the name; a lone number is a house without a street (the village Ջրվեժ's «7»). A type word
  glued to its neighbours («ՎԱՆԱՏՈՒՐթաղ.ՊՈՒՐԱԿԱՅԻՆփող.», «1ՓՈՂ») is set apart first. A row
  that names only the settlement has no street: the whole village is hit. A closing «հարակից»
  («ՀԱՂԹԱՆԱԿ զբոսայգի հարակից») is no part of the address: the row is `beside` it.
- a row that does not fit (three cells, a real start from 2010 to 2099, a count, a known
  settlement type, names in the three scripts, an address of at most `ADDRESS_LENGTH`
  characters) is a `MalformedRow`, to be stored as an `UnparsedLine` (`MALFORMED`), never
  dropped.

The page is hostile input: only the table's own slice reaches BeautifulSoup, at most
`TABLE_LENGTH` characters, and a page without exactly one whole table, or with a table or row
nested inside it (unclosed cells: each cell's text would hold every row below it), raises
`ParseError`.

Each page has its own settlement types, Armenian or Russian, so a page read as the other
language (a language cookie, a changed `lang` code) has no valid row and closes nothing. The
Russian page parses too (tests compare the two), but only the Armenian page is stored (D-037):
`outage_values`, `unparsed_values` and `close_unlisted` refuse another language.

One outage per start and address (`EmergencyRow.content_hash`, which covers nothing else, and
the address without case or spaces beside punctuation, `_key`): a fetch every 30 minutes finds
the outage it stored, a respaced page changes no outage, and an address ENA lists twice at one start
(other subscribers there: eight times on 2026-12-20) is one outage whose raw text holds both
rows. The subscriber count stays in the raw text: no column until the map needs one (LUY-086).
Stored texts (raw texts, malformed rows) go through `people_mask(())` cell by cell (D-052: the
log names no one, but a row may; a name in the address must not take the start or the count),
never the hashes: the key is the address as ENA wrote it.

An outage is open while the log lists it (D-053): `close_unlisted()` ends, at the run's time,
each open outage of the log that the page no longer lists. A broken page must not tell
everyone that power is back: it closes nothing when the page lists no row, when more than
`MAX_MALFORMED_SHARE` of its rows are malformed, or when more than `MAX_CLOSED_SHARE` of the
open outages, and more than `CLOSE_FLOOR`, would end at once (a cut, paged or rewritten page)
unless a person allows that many (`force`, the count the refusal logged); each refusal is
logged as an error. A row listed again reopens its
outage (`luyska.parsers.ena.store`: the upsert sets `ends_at` back to None, LUY-028).
"""

import hashlib
import logging
import re
import sys
import unicodedata
from collections.abc import Callable
from datetime import date, datetime, time
from itertools import batched
from typing import Any, Final, NamedTuple

import sqlalchemy as sa
from bs4 import BeautifulSoup, Tag
from sqlalchemy.orm import Session

from luyska.addresses.houses import Houses, parse_houses
from luyska.addresses.normalize import INVISIBLE, type_word
from luyska.languages import Language
from luyska.models.address import SettlementKind
from luyska.models.outage import LINE_LENGTH, Outage, OutageKind, UnparsedReason, Utility
from luyska.models.text import one_line
from luyska.parsers.ena import ParseError
from luyska.parsers.ena.planned import people_mask
from luyska.times import yerevan_moment

__all__ = [
    "ADDRESS_LENGTH",
    "CLOSE_FLOOR",
    "MAX_CLOSED_SHARE",
    "MAX_MALFORMED_SHARE",
    "MAX_ROWS",
    "TABLE_ID",
    "TABLE_LENGTH",
    "EmergencyLog",
    "EmergencyRow",
    "MalformedRow",
    "Settlement",
    "close_unlisted",
    "open_outages_query",
    "outage_values",
    "parse_emergency",
    "unparsed_values",
]

logger = logging.getLogger(__name__)

TABLE_ID: Final = "ctl00_ContentPlaceHolder1_vtarayin"
ADDRESS_LENGTH: Final = 200  # the longest seen: 52 characters
MAX_MALFORMED_SHARE: Final = 0.05  # LUY-031 alerts above it too
# Ending more than this share of the open outages, and more than `CLOSE_FLOOR` of them, in one run
# looks like a cut, paged or rewritten page, not power coming back: it needs `force` that many.
MAX_CLOSED_SHARE: Final = 0.5
CLOSE_FLOOR: Final = 200  # one incident of 2026-12-20 had 157 rows
TABLE_LENGTH: Final = 1_500_000  # characters; 933 rows take 157 000, the most seen were 2 826
# Rows of one table: each is an outage or a line, every run (a hostile table within
# `TABLE_LENGTH` holds 20 000: rows by the million a day if its keys changed every run).
MAX_ROWS: Final = 10_000
_YEARS: Final = range(2010, 2100)  # the log keeps rows for months; ASP.NET's empty date is 0001
_CELLS: Final = " | "  # between the cells of a row's text
_SOURCE: Final = "ena-emergency"  # opens every hash: no other source's outage can share one
_CLOSE_CHUNK: Final = 500  # ids per UPDATE: far below every database's limit of parameters
# Per page: a page in another language than it is read as has no valid row, so it closes nothing.
_SETTLEMENT_KINDS: Final = {
    Language.HY: {"ք": SettlementKind.CITY, "գ": SettlementKind.VILLAGE},
    Language.RU: {"г": SettlementKind.CITY, "с": SettlementKind.VILLAGE},
}

_START: Final = re.compile(r"([0-9]{2})\.([0-9]{2})\.([0-9]{4}) ([0-9]{2}):([0-9]{2})")
_COUNT: Final = re.compile(r"[0-9]{1,7}")
# Capital and small letters of the three scripts (ENA: names in capitals, type words small).
_CAPITAL: Final = "A-Z\u0531-\u0556\u0401\u0410-\u042f"
_SMALL: Final = "a-z\u0561-\u0587\u0430-\u044f\u0451"
_LETTER: Final = f"[{_CAPITAL}{_SMALL}]"
# The type; the name, letters with one space, hyphen or apostrophe between them; a region.
_SETTLEMENT: Final = {
    language: re.compile(
        rf"({'|'.join(kinds)})\. ?({_LETTER}(?:[ '-]?{_LETTER})*)"
        rf"(?: ?\(({_LETTER}[{_CAPITAL}{_SMALL} .'-]{{0,59}})\))?"
    )
    for language, kinds in _SETTLEMENT_KINDS.items()
}
# A run of one case, as a type word glued to its neighbours would be («ՎԱՆԱՏՈՒՐթաղ.», «1ՓՈՂ»).
_RUN: Final = re.compile(rf"[{_SMALL}]+(?:/[{_SMALL}]+)*\.?|[{_CAPITAL}]+\.?")
# A word in small letters (a capital may open it), as ENA writes type words: «փող.», «մ/կայ.».
_SMALL_WORD: Final = re.compile(rf"(?<!\w)[{_CAPITAL}]?[{_SMALL}]+(?:/[{_SMALL}]+)*(?:\.|(?!\w))")
# What a row without a type word ends with: a house («41», «8,10», «41 Ա», «322 տուն»).
_LAST_HOUSE: Final = re.compile(r"(?:^| )([0-9]\S*(?: [^\W\d_])?(?: (?:տուն|շենք))?)$")
_LIST: Final = re.compile(r"(?<=[0-9]) ?, ?(?=[0-9])")  # «8, 10» → «8,10»: one token
_BESIDE: Final = re.compile(r"(?<=[^\s,])[\s,]{1,9}հարակից$")  # after an address: beside it
_NAME_NEXT: Final = re.compile(r", ?(?=[^\W\d_])")  # a comma, then a name: a street in an area
_FORMS: Final = {0x2024: "."}  # the one-dot leader, typed for a period after «փող»
# What stands between «<table» and the id: found back from each id, so a page of «<table»
# without «>» costs one search, not one per tag.
_TABLE_TAG: Final = re.compile(r"<table\b[^<>]*\bid\s{0,5}=\s{0,5}[\"']?", re.IGNORECASE)
_TAG_REACH: Final = 500  # characters before the id where its tag may open
_TABLE_OPEN: Final = re.compile(r"<table\b", re.IGNORECASE)
_TABLE_END: Final = re.compile(r"</table\s{0,20}>", re.IGNORECASE)
_SECTIONS: Final = ("thead", "tbody", "tfoot")
# The outage key: no case, no space beside punctuation («ԱԳԱՅԱՆ փող. 9, 11» = «ագայան փող.9,11»).
_KEY_SPACE: Final = re.compile(r" ?([^\w ]) ?")


class Settlement(NamedTuple):
    """A row's city or village, as ENA names it."""

    kind: SettlementKind
    name: str  # «ԵՐԵՎԱՆ», «ՓՈՔՐ ՎԵԴԻ»
    region: str = ""  # «ԱՇՏԱՐԱԿԻ շրջ.»: the old district, which tells villages of a name apart


class EmergencyRow(NamedTuple):
    """One row of the log (see the module docstring)."""

    starts_at: datetime  # UTC
    settlement: Settlement
    area: str  # a part of the settlement before the street («ՋՐՎԵԺ»), or ""
    street: str  # «ԱՃԱՌՅԱՆ փող.», «ԴԱՎԹԱՇԵՆ-4», «ԵՐԻՏԱՍԱՐԴԱԿԱՆ մ/կայ.», or "" (none named)
    houses: Houses  # what follows the street; all empty: the whole street (or settlement)
    subscribers: int
    address: str  # the address cell, cleaned: with the start, what makes the row an outage
    text: str  # the row in one line, «start | address | subscribers»: the outage's raw text
    beside: bool = False  # «… հարակից»: a subscriber beside the address, not in it

    @property
    def content_hash(self) -> str:
        """The outage's key: the start and the address, nothing else (the module docstring)."""
        key = f"{_SOURCE}\n{self.starts_at.isoformat()}\n{_key(self.address)}"
        return hashlib.sha256(key.encode()).hexdigest()


class MalformedRow(NamedTuple):
    """A row that does not fit the log's format."""

    text: str  # the row's cells in one line, at most `LINE_LENGTH` characters
    problem: str  # what does not fit: "cells", "start", "subscribers", "settlement", "address"


class EmergencyLog(NamedTuple):
    """What `parse_emergency` read from one page."""

    language: Language
    rows: tuple[EmergencyRow, ...]
    malformed: tuple[MalformedRow, ...]

    @property
    def malformed_share(self) -> float:
        total = len(self.rows) + len(self.malformed)
        return len(self.malformed) / total if total else 0.0

    def by_outage(self) -> dict[str, list[EmergencyRow]]:
        """The rows of each outage, by `content_hash`, in the log's order."""
        grouped: dict[str, list[EmergencyRow]] = {}
        for row in self.rows:
            grouped.setdefault(row.content_hash, []).append(row)
        return grouped


def _cell(cell: Tag) -> str:
    """A cell's text in one line: invisible characters (`normalize.INVISIBLE`, joiners and
    variation selectors included) and controls out, spaces collapsed."""
    return one_line(INVISIBLE.sub("", cell.get_text(" ")), "cell", sys.maxsize) or ""


def _key(address: str) -> str:
    """The address as the outage key reads it: a change of case or spacing by ENA must not end
    every outage and start them again. Never change it: stored hashes would no longer match."""
    folded = " ".join(unicodedata.normalize("NFKC", address).casefold().split())
    return _KEY_SPACE.sub(r"\1", folded)


def _start(text: str) -> datetime | None:
    found = _START.fullmatch(text)
    if found is None:
        return None
    day, month, year, hour, minute = map(int, found.groups())
    if year not in _YEARS:
        return None
    try:
        return yerevan_moment(date(year, month, day), time(hour, minute))
    except ValueError:  # 31.02, 25:00
        return None


def _apart(text: str) -> str:
    """`text` with every type word that touches a letter or a digit set apart by spaces."""
    pieces: list[str] = []
    last = 0
    for run in _RUN.finditer(text):
        start, end = run.span()
        glued = text[start - 1 : start].isalnum() or text[end : end + 1].isalnum()
        if glued and type_word(run[0]) is not None:
            pieces += (text[last:start], " ", run[0], " ")
            last = end
    if not pieces:
        return text
    return " ".join("".join((*pieces, text[last:])).split())


def _street_and_houses(text: str) -> tuple[str, str]:
    """The street of an address after its settlement (and area), and the text of its houses."""
    for word in _SMALL_WORD.finditer(text):
        if type_word(word[0]) is not None:
            return text[: word.end()], text[word.end() :].strip()
    if (house := _LAST_HOUSE.search(text)) is not None:
        return text[: house.start()], house[1]
    return text, ""


def _place(text: str) -> tuple[str, str, str]:
    """Area, street and the text of the houses of an address after its settlement.

    The area is what stands before a comma inside the street («ՋՐՎԵԺ, ԲԱՆԱՎԱՆ թաղ.»,
    «ՀԱԹ, Ա-3 ԹԱՂԱՄԱՍ»), or a whole street that a comma and a name follow (a street inside a
    block: «ԱՋԱՓՆՅԱԿ թաղ., ԱՐԳԻՇՏԻ փող. 5»)."""
    text = _LIST.sub(",", _apart(text))
    street, houses = _street_and_houses(text)
    area, comma, rest = street.rpartition(",")
    if comma and area.strip() and rest.strip():
        return area.strip(), rest.strip(), houses
    if (found := _NAME_NEXT.match(houses)) is not None:
        inner, houses = _street_and_houses(houses[found.end() :])
        return street.strip(" ,"), inner.strip(" ,"), houses
    return "", street.strip(" ,"), houses


def _row(cells: list[str], language: Language) -> EmergencyRow | MalformedRow:
    text = _CELLS.join(cells)
    line = text[:LINE_LENGTH]
    if len(cells) != 3:
        return MalformedRow(line, "cells")
    start, address, count = cells
    if (starts_at := _start(start)) is None:
        return MalformedRow(line, "start")
    if _COUNT.fullmatch(count) is None:
        return MalformedRow(line, "subscribers")
    if not address or len(address) > ADDRESS_LENGTH:
        return MalformedRow(line, "address")
    name, _, rest = address.translate(_FORMS).partition(",")
    if (settlement := _SETTLEMENT[language].fullmatch(name.strip())) is None:
        return MalformedRow(line, "settlement")
    kind, settlement_name, region = settlement.groups()
    place = _BESIDE.sub("", rest := rest.strip())
    area, street, houses = _place(place)
    return EmergencyRow(
        starts_at=starts_at,
        settlement=Settlement(_SETTLEMENT_KINDS[language][kind], settlement_name, region or ""),
        area=area,
        street=street,
        houses=parse_houses(houses),
        subscribers=int(count),
        address=address,
        text=text,
        beside=place != rest,
    )


def _table_starts(html: str) -> list[tuple[int, int]]:
    """Where each `<table id=TABLE_ID …` opens, and where its id ends."""
    found: list[tuple[int, int]] = []
    position = html.find(TABLE_ID)
    while position >= 0:
        end = position + len(TABLE_ID)
        tag = html.rfind("<", max(0, position - _TAG_REACH), position)
        if (
            tag >= 0
            and _TABLE_TAG.fullmatch(html, tag, position) is not None
            and not (html[end : end + 1].isalnum() or html[end : end + 1] in "_-")
        ):
            found.append((tag, end))
        position = html.find(TABLE_ID, end)
    return found


def _table(html: str) -> Tag:
    """The log's table alone, parsed from its own slice of the page: the rest of a 4 MB page
    never reaches BeautifulSoup. `ParseError` unless there is one whole table with plain rows."""
    starts = _table_starts(html)
    if len(starts) != 1:
        raise ParseError(
            f"the page has {len(starts) or 'no'} emergency table{'s' * (len(starts) != 1)}"
        )
    (start, id_end) = starts[0]
    end = _TABLE_END.search(html, id_end)
    if end is None:
        raise ParseError("the emergency table is cut off")
    if end.end() - start > TABLE_LENGTH:
        raise ParseError("the emergency table is too large")
    if _TABLE_OPEN.search(html, id_end, end.start()) is not None:
        raise ParseError("the emergency table holds another table")
    table = BeautifulSoup(html[start : end.end()], "html.parser").find("table")
    if not isinstance(table, Tag):
        raise ParseError("the page has no emergency table")
    return table


def _rows(table: Tag) -> list[Tag]:
    """The table's rows; `ParseError` for a row inside a row (unclosed cells nest them, and each
    cell's text would then hold every row below it: quadratic)."""
    sections = [table, *table.find_all(_SECTIONS, recursive=False)]
    rows = [tr for section in sections for tr in section.find_all("tr", recursive=False)]
    if len(rows) != len(table.find_all("tr")):
        raise ParseError("the emergency table has rows inside rows")
    return rows


def parse_emergency(html: str, language: Language) -> EmergencyLog:
    """The rows of the emergency log on ENA's page `html` (a decoded `str`, the rules of
    `luyska.parsers.fetch`) in `language`, Armenian or Russian; `ParseError` when the page lacks
    one whole table of plain rows, at most `TABLE_LENGTH` characters long and `MAX_ROWS` rows."""
    if language not in _SETTLEMENT_KINDS:
        raise ValueError(f"ENA's {language} log is not read")
    rows: list[EmergencyRow] = []
    malformed: list[MalformedRow] = []
    if len(table_rows := _rows(_table(html))) > MAX_ROWS:
        raise ParseError(f"the emergency table has more than {MAX_ROWS} rows")
    for tr in table_rows:
        cells = [_cell(cell) for cell in tr.find_all("td", recursive=False)]
        if not any(cells):
            continue  # the header (`th` cells), or a blank row: nothing to read or keep
        parsed = _row(cells, language)
        (rows if isinstance(parsed, EmergencyRow) else malformed).append(parsed)
    return EmergencyLog(language, tuple(rows), tuple(malformed))


def _armenian(log: EmergencyLog) -> None:
    if log.language is not Language.HY:
        raise ValueError("only ENA's Armenian page is stored (D-037)")


def _masked(text: str, mask: Callable[[str], str]) -> str:
    """A row's text (`EmergencyRow.text`, `MalformedRow.text`) with each cell through `mask`."""
    return _CELLS.join(mask(cell) for cell in text.split(_CELLS))


def outage_values(log: EmergencyLog, source_url: str) -> list[dict[str, Any]]:
    """The `Outage` columns of the log's outages, one per `content_hash` (for the upsert); the
    raw text through `people_mask(())`, cell by cell, its rows sorted."""
    _armenian(log)
    mask = people_mask(())  # per call: its cache of texts must not outlive the run
    return [
        {
            "utility": Utility.POWER,
            "kind": OutageKind.EMERGENCY,
            "starts_at": rows[0].starts_at,
            "ends_at": None,
            "source_url": source_url,
            # Sorted: ENA lists the rows of one start in another order from one fetch to the
            # next (LUY-029, live), which made the outage "changed" every other run.
            "raw_text": "\n".join(sorted(_masked(row.text, mask) for row in rows)),
            "language": log.language,
            "content_hash": digest,
        }
        for digest, rows in log.by_outage().items()
    ]


def unparsed_values(log: EmergencyLog, source_url: str) -> list[dict[str, Any]]:
    """The `UnparsedLine` columns of the log's malformed rows, one per distinct text: the hash
    covers the page and the text as ENA wrote it, so the next fetch finds the line it stored;
    the raw text goes through `people_mask(())`, cell by cell, and is cut after it (a mask may
    lengthen a text: «ԱՁ» becomes «[…]»)."""
    _armenian(log)
    mask = people_mask(())
    lines: dict[str, dict[str, Any]] = {}
    for row in log.malformed:
        digest = hashlib.sha256(f"{_SOURCE}\n{source_url}\n{row.text}".encode()).hexdigest()
        lines.setdefault(
            digest,
            {
                "outage_id": None,
                "reason": UnparsedReason.MALFORMED,
                "source_url": source_url,
                "raw_text": _masked(row.text, mask)[:LINE_LENGTH],
                "language": log.language,
                "content_hash": digest,
            },
        )
    return list(lines.values())


def open_outages_query(source_url: str, now: datetime) -> sa.Select[tuple[int, str]]:
    """Id and hash of the open emergency outages from `source_url` that started before `now`:
    the log's outages `close_unlisted` may end (found through the index on `ends_at`)."""
    return sa.select(Outage.id, Outage.content_hash).where(
        Outage.ends_at.is_(None),
        Outage.source_url == source_url,
        Outage.utility == Utility.POWER,
        Outage.kind == OutageKind.EMERGENCY,
        Outage.starts_at < now,
    )


def close_unlisted(
    session: Session, log: EmergencyLog, source_url: str, now: datetime, *, force: int = 0
) -> int:
    """End, at `now` (the fetch's time), each open emergency outage from `source_url` that `log`
    no longer lists; return how many. Nothing closes when the log has no rows or too many are
    malformed, nor an outage that starts after `now` (an end must follow its start); nor when
    more than `MAX_CLOSED_SHARE` of the open outages, and more than `CLOSE_FLOOR`, would end at
    once, unless a person who checked the page allows that many: `force` is the most that may
    end (the count the refusal logged; a page that drops more than it is refused again). A
    refusal is logged as an error, a forced close as a warning."""
    _armenian(log)
    if not log.rows or log.malformed_share > MAX_MALFORMED_SHARE:
        logger.error(
            "emergency log: %d rows, %d malformed; no outage closed",
            len(log.rows),
            len(log.malformed),
        )
        return 0
    listed = {row.content_hash for row in log.rows}
    open_outages = session.execute(open_outages_query(source_url, now)).all()
    gone = [outage_id for outage_id, digest in open_outages if digest not in listed]
    if len(gone) > max(CLOSE_FLOOR, MAX_CLOSED_SHARE * len(open_outages)):
        if len(gone) > force:
            logger.error(
                "emergency log: %d of %d open outages unlisted; none closed (a cut or changed"
                " page? if the page is right, force %d)",
                len(gone),
                len(open_outages),
                len(gone),
            )
            return 0
        logger.warning(
            "emergency log: forced, %d of %d open outages closed", len(gone), len(open_outages)
        )
    for chunk in batched(gone, _CLOSE_CHUNK, strict=False):
        session.execute(
            sa.update(Outage).where(Outage.id.in_(chunk)).values(ends_at=now),
            execution_options={"synchronize_session": False},
        )
    return len(gone)
