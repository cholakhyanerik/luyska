"""ENA fixtures (LUY-023): real pages cut by `scripts/save_fixture.py`, never edited by hand.

Every file is recorded with its source and unchanged since it was cut, named after the Yerevan
day and language of its source, and holds only inert announcement parts with no personal data
(the saver's rules, which grow, and a word list of this test's own); enough distinct planned
announcements; hy and ru list the same rows.
"""

import hashlib
import importlib.util
import json
import re
import sys
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from functools import cache
from itertools import pairwise
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from luyska.times import yerevan_date

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "tests" / "fixtures" / "ena"
PARTS = {
    "planned": "ctl00_ContentPlaceHolder1_attenbody",
    "emergency": "ctl00_ContentPlaceHolder1_vtarayin",
}
LANGS = {"1": "hy", "2": "en", "3": "ru"}
LIVE = re.compile(r"https://www\.ena\.am/Info\.aspx\?id=5&lang=([123])")
CAPTURE = re.compile(
    r"https://web\.archive\.org/web/([0-9]{14})id_/https?://(?:www\.)?ena\.am(?::80|:443)?"
    r"/[Ii]nfo\.aspx\?(?:id=5&lang=([123])|lang=([123])&id=5)"
)
NAME = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2})-(hy|en|ru)\.html")
START = re.compile(r"[0-9]{2}\.[0-9]{2}\.[0-9]{4} [0-9]{2}:[0-9]{2}")
# A second net for personal data (D-052), apart from the saver's rules: words, read from text
# folded to lower case with the dots and slashes inside abbreviations taken out (Ա/Ձ → աձ).
PEOPLE_WORDS = frozenset({"աձ", "ип", "чп", "семья", "семьи", "семье", "семей", "family"})
PEOPLE_STEMS = (
    "սեփականատեր", "տնատեր", "տանտեր", "ընտանիք", "собственник", "владел", "гражданин",
    "физлиц", "families", "owner", "citizen",
)  # fmt: skip
PEOPLE_PAIRS = (("անհատ", "ձեռնարկատեր"), ("ֆիզիկական", "անձ"), ("индивидуальн", "предпринимател"),
                ("физическ", "лиц"), ("individual", "entrepreneur"))  # fmt: skip
ABBREVIATION_DOTS = re.compile(r"(?<=\b\w)[/.\u2024]\s?(?=\w\b)")
WORD = re.compile(r"\w+")
# What the rest of an ASP.NET page holds and a cut never does.
PAGE_ONLY = ("<script", "<form", "<input", "__VIEWSTATE", "<head", "<body")
# Fixtures stay inert: what they use today; a new one needs a look before it joins.
TAGS = frozenset(
    {"meta", "span", "p", "u", "o:p", "table", "thead", "tbody", "tr", "th", "td", "br", "div",
     "a", "strong", "em", "b", "i", "sup", "sub"}
)  # fmt: skip
ATTRIBUTES = frozenset({"charset", "id", "class", "border", "colspan", "rowspan", "align"})


def load_saver() -> object:
    if "save_fixture" not in sys.modules:
        path = ROOT / "scripts" / "save_fixture.py"
        spec = importlib.util.spec_from_file_location("save_fixture", path)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules["save_fixture"] = module
        spec.loader.exec_module(module)
    return sys.modules["save_fixture"]


saver = load_saver()


def sources() -> dict[str, dict[str, object]]:
    return json.loads((FOLDER / "sources.json").read_text(encoding="utf-8"))["fixtures"]


SOURCES = sources()


@cache
def markup(name: str) -> BeautifulSoup:
    return BeautifulSoup((FOLDER / name).read_bytes().decode("utf-8"), "html.parser")


def text(name: str, part: str) -> str:
    return " ".join(markup(name).find(id=PARTS[part]).get_text(" ").split())


def rows(name: str) -> list[list[str]]:
    table = markup(name).find(id=PARTS["emergency"])
    return [
        [cell.get_text(" ", strip=True) for cell in tr.find_all("td")]
        for tr in table.find_all("tr")
        if tr.find("td") is not None
    ]


def captured(name: str) -> datetime:
    moment = str(SOURCES[name]["captured"])
    return datetime.strptime(moment, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def with_part(part: str, lang: str | None = None) -> list[str]:
    return [
        name
        for name, entry in SOURCES.items()
        if part in entry["parts"] and (lang is None or name.endswith(f"-{lang}.html"))
    ]


def test_every_fixture_is_recorded_with_its_source() -> None:
    assert sorted(p.name for p in FOLDER.glob("*.html")) == sorted(SOURCES)


def test_no_fixture_was_edited_by_hand() -> None:
    """A fixture is a real page; a changed byte would test the parser on text ENA never wrote.
    Saving it again (`save_fixture.py --replace`) records the new hash."""
    changed = [
        name
        for name, entry in SOURCES.items()
        if hashlib.sha256((FOLDER / name).read_bytes()).hexdigest() != entry["sha256"]
    ]
    assert not changed


@pytest.mark.parametrize("name", sorted(SOURCES))
def test_a_fixture_is_named_after_the_day_and_language_of_its_source(name: str) -> None:
    entry = SOURCES[name]
    url = str(entry["url"])
    if live := LIVE.fullmatch(url):
        lang = LANGS[live[1]]
    else:
        capture = CAPTURE.fullmatch(url)
        assert capture, "the source is ENA's page or a raw capture of it"
        assert capture[1] == captured(name).strftime("%Y%m%d%H%M%S")
        lang = LANGS[capture[2] or capture[3]]
    assert NAME.fullmatch(name).groups() == (yerevan_date(captured(name)).isoformat(), lang)


@pytest.mark.parametrize("name", sorted(SOURCES))
def test_a_fixture_holds_only_its_parts(name: str) -> None:
    content = (FOLDER / name).read_text(encoding="utf-8")
    assert content.startswith('<!DOCTYPE html>\n<meta charset="utf-8">\n')
    assert not [marker for marker in PAGE_ONLY if marker in content.lower()]
    held = [part for part, ident in PARTS.items() if markup(name).find(id=ident) is not None]
    assert held == SOURCES[name]["parts"]
    assert all(len(markup(name).find_all(id=PARTS[part])) == 1 for part in held)


def people_words(text: str) -> list[str]:
    words = WORD.findall(ABBREVIATION_DOTS.sub("", text.casefold()))
    found = [w for w in words if w in PEOPLE_WORDS or w.startswith(PEOPLE_STEMS)]
    found += [w for w in words if w.startswith("քաղաքացի") and not w.startswith("քաղաքացիակ")]
    found += [
        f"{a} {b}"
        for a, b in pairwise(words)
        for first, second in PEOPLE_PAIRS
        if a.startswith(first) and b.startswith(second)
    ]
    return found


def test_the_word_list_finds_what_it_should() -> None:
    assert people_words("«Ա. Պետրոս» Ա/Ձ-ները, Սեփականատերեր, И.П. Петров, ֆիզիկական անձ")
    assert not people_words("Ա. Հովհաննիսյան փողոց, Քաղաքացիական ավիացիա, Семь Ветров")


@pytest.mark.parametrize("name", sorted(SOURCES))
def test_no_fixture_holds_personal_data(name: str) -> None:
    """The repo is public (D-052): ENA's announcements name sole traders, owners and citizens,
    so pages that do are not saved. The saver's rules are applied again (a fixture saved under
    older ones fails when they grow: `save_fixture.py prune`), then this test's own words."""
    content = (FOLDER / name).read_text(encoding="utf-8")
    for part, piece in saver.cut(content, SOURCES[name]["parts"]).items():
        assert saver.personal_data(part, piece) is None, part
        tag = markup(name).find(id=PARTS[part])
        for joined in (tag.get_text(" "), tag.get_text("")):
            assert not people_words(joined), part
    assert "<o:author" not in content.lower()


@pytest.mark.parametrize("name", sorted(SOURCES))
def test_a_fixture_is_inert(name: str) -> None:
    """No script, frame, image or link target: a fixture is text to parse, nothing to load."""
    elements = markup(name).find_all(True)
    assert {element.name for element in elements} <= TAGS
    assert {attribute for element in elements for attribute in element.attrs} <= ATTRIBUTES


def test_at_least_30_distinct_planned_announcements_in_armenian() -> None:
    """The planned parser (LUY-026) and its accuracy test (LUY-030) need 30; days the page
    repeated an announcement count once."""
    texts = {text(name, "planned") for name in with_part("planned", "hy")}
    announcements = {t for t in texts if "պլանային" in t}
    assert len(announcements) >= 30, len(announcements)


def test_emergency_rows_hold_a_start_an_address_and_a_count() -> None:
    """The log's format, as LUY-024 parses it: three cells a row, the start time first."""
    names = with_part("emergency")
    assert names
    for name in names:
        table = rows(name)
        assert table, name
        odd = [row for row in table if len(row) != 3 or not START.fullmatch(row[0])]
        assert not odd, name
        assert all(row[2].isdigit() for row in table), name


def test_the_languages_list_the_same_emergency_rows() -> None:
    """ENA's hy and ru pages fetched together hold the same rows, by start and subscribers:
    one event, two languages (LUY-024 makes one outage of them). Pages fetched hours apart
    do not: ENA adds and drops rows (captures of 2025-03-24/25: 148 and 83 rows)."""
    pairs: dict[str, dict[str, str]] = defaultdict(dict)
    for name in with_part("emergency"):
        day, lang = NAME.fullmatch(name).groups()
        pairs[day][lang] = name
    together = [
        langs
        for langs in pairs.values()
        if {"hy", "ru"} <= langs.keys()
        and abs(captured(langs["hy"]) - captured(langs["ru"])) <= timedelta(minutes=10)
    ]
    assert together
    for langs in together:
        hy, ru = rows(langs["hy"]), rows(langs["ru"])
        assert [(r[0], r[2]) for r in hy] == [(r[0], r[2]) for r in ru]
