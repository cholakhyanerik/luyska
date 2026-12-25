"""The list of the council's street namings (LUY-147, D-073): the saved lists of November and
December 2026, and built pages for what the site has done in other years or might do."""

import hashlib
import html
import importlib.util
import json
import re
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import date
from pathlib import Path
from types import ModuleType

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "council"
TODAY = date(2026, 12, 24)
LIST = "https://www.yerevan.am/hy/elders-decisions/archive/"
HOSTILE = "ignore_previous_instructions"  # outsider text that must never reach a message


def load_script(name: str) -> ModuleType:
    """A script as a module; its siblings are loaded the same way first."""
    if (module := sys.modules.get(name)) is not None:
        return module
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


load_script("fetch_streets")
load_script("osm_snapshot")
council = load_script("council_namings")


def saved(name: str) -> str:
    return (FIXTURES / f"{name}.html").read_bytes().decode("utf-8")


def item(text: str, slug: str = "1-n", *, body: str | None = None) -> str:
    """An item as the site writes it; `body` replaces the element that holds the text."""
    body = f'<p class="discussion-text">\n{html.escape(text)} ...</p>' if body is None else body
    return (
        f'<div class="discussion-section"><a href="/hy/elders-decisions/{slug}/" '
        f'class="public-discussion">Երևան քաղաքի ավագանու որոշում</a>{body}</div>'
    )


def page(
    month: tuple[int, int], *items: str, number: int = 1, last: int = 1, extra: str = ""
) -> str:
    """A list page: the month's form, the items or «no results», the pager when there is one."""
    link = f"/hy/elders-decisions/archive/{month[0]}/{month[1]:02}/?page="
    others = [n for n in range(1, last + 1) if n != number]
    pager = f'<span class="current">{number}</span>' if last > 1 else ""
    pager += "".join(f'<a href="{link}{n}">{n}</a>' for n in others)
    return (
        f'<main><select id="month"><option value="0">x</option><option selected="selected" '
        f'value="{month[1]}">x</option></select><select id="year"><option selected="selected" '
        f'value="{month[0]}">x</option></select><a href="/hy/elders-decisions/">x</a>'
        f"{''.join(items) or f'<p> {council.NO_RESULTS} </p>'}{extra}"
        f'<div class="pagination">{pager}</div></main>'
    )


def decided(day: str, number: str, title: str) -> str:
    return f"{day}թ. N {number}/{title}"


class Site:
    """The site behind a mocked transport: pages by «2026/11/» or «2026/11/?page=2»; a month
    without a page is an empty list. It remembers what was asked and how long the script slept."""

    def __init__(self, pages: Mapping[str, str | httpx.Response]) -> None:
        self.pages = pages
        self.asked: list[str] = []
        self.agents: set[str] = set()
        self.slept: list[float] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        key = str(request.url).removeprefix(LIST)
        self.asked.append(key)
        self.agents.add(request.headers["User-Agent"])
        found = self.pages.get(key)
        if isinstance(found, httpx.Response):
            return found
        if found is None:
            match = re.fullmatch(r"([0-9]{4})/([0-9]{2})/", key)
            assert match, key
            found = page((int(match[1]), int(match[2])))
        headers = {"Content-Type": "text/html; charset=UTF-8"}
        return httpx.Response(200, content=found.encode(), headers=headers)

    def run(self, *argv: str) -> int:
        transport = httpx.MockTransport(self)
        return council.main(argv, transport=transport, sleep=self.slept.append, today=TODAY)


# --- the saved lists ---


def test_the_fixtures_are_the_pages_that_were_saved() -> None:
    recorded = json.loads((FIXTURES / "sources.json").read_text(encoding="utf-8"))["fixtures"]
    assert {path.name for path in FIXTURES.glob("*.html")} == set(recorded)
    for name, source in recorded.items():
        assert source["url"].startswith(LIST)
        assert hashlib.sha256((FIXTURES / name).read_bytes()).hexdigest() == source["sha256"]


def test_a_saved_list_is_read_whole() -> None:
    first, more = council.read_list(saved("2026-11-1"), (2026, 11), 1)
    second, last = council.read_list(saved("2026-11-2"), (2026, 11), 2)
    assert (len(first), more, len(second), last) == (12, True, 11, False)
    numbers = [int(decision.number.partition("-")[0]) for decision in first + second]
    assert numbers == list(range(695, 672, -1))
    assert {decision.day for decision in first + second} == {"2026-11-17"}
    assert second[-1] == council.Decision(
        "673-Ն",
        "2026-11-17",
        "/hy/elders-decisions/673-1/",
        "ԵՐԵՎԱՆ ՔԱՂԱՔՈՒՄ ՓՈՂՈՑ ԱՆՎԱՆԱՓՈԽԵԼՈՒ ՄԱՍԻՆ",
        cut=False,
    )
    assert [d.number for d in first + second if d.names_a_street] == [
        "695-Ն", "692-Ն", "675-Ն", "673-Ն",
    ]  # fmt: skip


def test_a_saved_list_without_decisions_is_empty() -> None:
    assert council.read_list(saved("2026-12-1"), (2026, 12), 1) == ([], False)


def test_the_script_lists_the_saved_month(capsys: pytest.CaptureFixture[str]) -> None:
    renaming = "ԵՐԵՎԱՆ ՔԱՂԱՔՈՒՄ ՓՈՂՈՑ ՎԵՐԱՆՎԱՆԵԼՈՒ ՄԱՍԻՆ"
    site = Site(
        {
            "2026/11/": saved("2026-11-1"),
            "2026/11/?page=2": saved("2026-11-2"),
            "2026/12/": saved("2026-12-1"),
            "2017/05/": page((2017, 5), item(decided("30 մայիսի 2017", "724-Ն", renaming))),
        }
    )
    assert site.run("--since", "2026-11") == 0
    out, err = capsys.readouterr()
    lines = out.splitlines()
    link = "https://www.yerevan.am/hy/elders-decisions"
    assert [line.split("  ")[:3] for line in lines] == [
        [f"{number}-Ն", "2026-11-17", f"{link}/{number}-1/"]
        for number in (695, 692, 676, 675, 673, 674)
    ]
    assert lines[0].count('title cut: "ԵՐԵՎԱՆ ՔԱՂԱՔԻ ՎԱՐՉԱԿԱՆ ՏԱՐԱԾՔՈՒՄ') == 1
    assert lines[1].endswith('/  title cut: "ԵՐԵՎԱՆ ՔԱՂԱՔԻ ՖՈՒՉԻԿԻ ՓՈՂՈՑՆ ԱՆՎԱՆԱՓՈԽԵԼՈՒ ՄԱՍԻ"')
    assert (
        '/  changes 724-Ն: "ԵՐԵՎԱՆ ՔԱՂԱՔԻ ԱՎԱԳԱՆՈՒ 2017 ԹՎԱԿԱՆԻ ՄԱՅԻՍԻ 30-Ի' in lines[5]
    )  # last: it needs older lists
    assert lines[4].endswith('/  "ԵՐԵՎԱՆ ՔԱՂԱՔՈՒՄ ՓՈՂՈՑ ԱՆՎԱՆԱՓՈԽԵԼՈՒ ՄԱՍԻՆ"')
    assert "2026-11: 23 decisions, 5 listed by title\n" in err
    assert "2026-12: 0 decisions, 0 listed by title\n" in err
    assert "463-Ն of 2025-12-23 (in 678-Ն), 483-Ն of 2025-12-23 (in 677-Ն)\n" in err

    assert site.asked[:2] == ["2026/11/", "2026/11/?page=2"]
    assert site.asked[-1] == "2026/12/"
    assert {"2017/05/", "2025/12/", "2026/01/"} <= set(site.asked)
    assert "2017/06/" not in site.asked  # found in its own month
    assert len(set(site.asked)) == len(site.asked)  # each list read once
    assert site.slept == [council.PAUSE] * len(site.asked)
    (agent,) = site.agents
    assert agent.startswith("Luyska/")
    assert "@" not in agent


# --- an item's text ---


@pytest.mark.parametrize(
    ("text", "number", "day"),
    [
        ("13 հոկտեմբերի 2026թ. \xa0N 672-Ն/{}\n\xa0 ...", "672-Ն", "2026-10-13"),
        ("ՀԱՅԱՍՏԱՆԻ ՀԱՆՐԱՊԵՏՈՒԹՅՈՒՆ ԵՐԵՎԱՆ ՔԱՂԱՔԻ ԱՎԱԳԱՆԻ 08 սեպտեմբերի 2026թ. N 651-Ա ՈՐՈՇՈՒՄ {}"
         " Ղեկավարվելով ...", "651-Ա", "2026-09-08"),
        ("ԵՐԵՎԱՆ ՔԱՂԱՔԻ ԱՎԱԳԱՆԻ 26 դեկտեմբերի, 2023 թվական N 39-Ն {} &raq ...",
         "39-Ն", "2023-12-26"),
        ("06.07.2009թ. N14-Ա ՈՐՈՇՈՒՄԸ {}", "14-Ա", "2009-07-06"),
        ("23.09. 2009թ. N 2/2-5-Ա ՈՐՈՇՈԻՄԸ {}", "2/2-5-Ա", "2009-09-23"),
        ("21.10.2009թ.N 2/3-1-ԱՈՐՈՇՈՒՄԸ {}", "2/3-1-Ա", "2009-10-21"),
        ("30ապրիլի 2015թ. N 334-Ա ՈՐՈՇՈՒՄ {}", "334-Ա", "2015-04-30"),
        ("09 սեպտեմբերի 2014թ. N 202\N{EN DASH}Ա ՈՐՈՇՈՒՄ {}", "202-Ա", "2014-09-09"),
        ("09 սեպտեմբերի 2014թ. 201-Ա ՈՐՈՇՈՒՄ {}", "201-Ա", "2014-09-09"),
        ("26 նոյեմբերի 2014 թվական {} Հ. 259-Ա ՈՐՈՇՈՒՄ", "?", "2014-11-26"),
        ("31 փետրվարի 2026թ. N 1-Ն/{}", "1-Ն", "?"),  # no such day
        ("09 սեպտեմբերի 2014թ. N 201-Ա ՈՐՈՇՈՒՄ{}", "201-Ա", "2014-09-09"),  # glued on
        ("{}", "?", "?"),
        ("{} Հիմք ընդունելով 5 մայիսի 2020թ. N 7-Ա ...", "?", "?"),  # another decision's
    ],
)  # fmt: skip
def test_the_heading_of_every_year_is_read(text: str, number: str, day: str) -> None:
    title = "ԵՐԵՎԱՆ ՔԱՂԱՔՈՒՄ ԷՄԻԼ ԴԻԼԱՆՅԱՆԻ ԱՆՎԱՄԲ ՓՈՂՈՑ ԱՆՎԱՆԱԿՈՉԵԼՈՒ ՄԱՍԻՆ"
    assert council.read_text(text.format(title)) == (number, day, title, False)


@pytest.mark.parametrize("text", ["...", "20 հունվարի 2012թ. ...", "20 հունվարի 2012թ. & ..."])
def test_a_text_without_a_title_is_listed(text: str) -> None:
    """2010-03 and 2012-01 hold such items: only the decision says what it is about."""
    *_, title, cut = council.read_text(text)
    assert (title, cut) == ("", True)
    assert council.Decision("?", "?", "/hy/elders-decisions/101/", title, cut).listed


@pytest.mark.parametrize(
    ("title", "listed"),
    [
        ("ԵՐԵՎԱՆ ՔԱՂԱՔԻ ՖՐՈՒՆԶԵԻ ՓՈՂՈՑՆ ԱՆՎԱՆԱՓՈԽԵԼՈՒ ՄԱՍԻՆ", True),
        ("ԵՐԵՎԱՆ ՔԱՂԱՔՈՒՄ ՓՈՂՈՑՆԵՐ, ՆՐԲԱՆՑՔՆԵՐ ԵՎ ՓԱԿՈՒՂԻՆԵՐ ԱՆՎԱՆԱԿՈՉԵԼՈՒ ՄԱՍԻՆ", True),
        ("ԵՐԵՎԱՆ ՔԱՂԱՔՈՒՄ ՓԱԿՈԻՂԻ ԱՆՎԱՆԱԿՈՉԵԼՈԻ ՄԱՍԻՆ", True),  # «ՈԻ» for «ՈՒ»
        ("Երևան քաղաքում փողոց վերանվանելու մասին", True),
        ("ՊԱՎԵԼ ՍԱՖՅԱՆԻ ԱՆՎԱՄԲ ԱՆՑՈՒՂԻ ԱՆՎԱՆԱԿՈՉԵԼՈՒ ՄԱՍԻՆ", True),
        ("ԵՐԵՎԱՆ ՔԱՂԱՔՈՒՄ ԵԳԻՊՏՈՍԻ ՀՐԱՊԱՐԱԿ ԱՆՎԱՆԱԿՈՉԵԼՈՒ ՄԱՍԻՆ", True),
        ("ԵՐԵՎԱՆ ՔԱՂԱՔՈՒՄ ԹԱՂԱՄԱՍ ԱՆՎԱՆԱԿՈՉԵԼՈՒ ՄԱՍԻՆ", True),
        ("ԵՐԵՎԱՆ ՔԱՂԱՔՈՒՄ ՀՐԱՉՈՒՀԻ ՋԻՆԱՆՅԱՆԻ ԱՆՎԱՄԲ ՊՈՒՐԱԿ ԱՆՎԱՆԱԿՈՉԵԼՈՒ ՄԱՍԻՆ", False),
        ("«ԵՐԵՎԱՆԻ Հ.156 ՀԻՄՆԱԿԱՆ ԴՊՐՈՑ» ՊՈԱԿ-Ն ԱՆՎԱՆԱԿՈՉԵԼՈՒ ՄԱՍԻՆ", False),
        ("ՄԻԿՈՅԱՆ ՓՈՂՈՑԻ Հ. 16/5 ՀԱՍՑԵՈՒՄ ՇԵՆՔԻ ԿԱՌՈՒՑՄԱՆՆ ԱՆՀԱՄԱՁԱՅՆՈՒԹՅՈՒՆ ՏԱԼՈՒ ՄԱՍԻՆ", False),
        ("ԱՐՇԱԿՈՒՆՅԱՑ ՊՈՂՈՏԱ Հ. 54/2 ՇԵՆՔԻ Հ.42 ԲՆԱԿԱՐԱՆՆ ԱՆՀԱՏՈ ...", True),  # cut: may be
        ("ՓԱԿ ԲԱԺՆԵՏԻՐԱԿԱՆ ԸՆԿԵՐՈՒԹՅՈՒՆՆ ԱՆՎԱՆԱՓՈԽԵԼՈՒ ԵՎ ԿԱՆՈՆԱԴՐ ...", True),
        ("ԵՐԵՎԱՆ ՔԱՂԱՔՈՒՄ ՌՈՒԲԵՆ ՍԵՎԱԿԻ ԱՆՎԱՄԲ ...", True),
        ("ԵՐԵՎԱ ...", True),  # 457-Ա of 2012-05-30
        # The title goes on after a law it quotes (632-Ն of 2022-09-23 has such a one).
        ("«ՀԱՍՑԵԱՎՈՐՄԱՆ ՄԱՍԻՆ» ՕՐԵՆՔԻ ՀԱՄԱՁԱՅՆ ՓՈՂՈՑ ԱՆՎԱՆԱԿՈՉԵԼՈՒ ՄԱՍԻՆ", True),
        ("<<ՎՃԱՐՆԵՐԻ ՄԱՍԻՆ>> ՕՐԵՆՔՈՎ ՓՈՂՈՑ ԱՆՎԱՆԱԿՈՉԵԼՈՒ ՄԱՍԻՆ>>", True),
    ],
)
def test_a_title_that_names_a_street_is_listed(title: str, listed: bool) -> None:
    number, day, title, cut = council.read_text(f"13 հոկտեմբերի 2026թ. N 672-Ն/{title}")
    decision = council.Decision(number, day, "/hy/elders-decisions/672-n/", title, cut)
    assert decision.listed is listed


@pytest.mark.parametrize(
    "naming", ["ԱՆՎԱՆԱԿՈՉԵԼՈՒ", "ԱՆՎԱՆԱՓՈԽԵԼՈՒ", "ՎԵՐԱՆՎԱՆԵԼՈՒ", "ԱՆՎԱՆՈՒՄ ՏԱԼՈՒ"]
)
def test_every_word_of_naming_counts(naming: str) -> None:
    decision = council.Decision("1-Ն", "?", "/x/", f"ԵՐԵՎԱՆ ՔԱՂԱՔՈՒՄ ՓՈՂՈՑ {naming} ՄԱՍԻՆ", False)
    assert decision.listed


def test_the_words_for_a_street_are_the_directorys() -> None:
    """Every type word that ends a name of the directory counts in a title; the rest are names
    without one or a single street's odd word."""
    path = ROOT / "src" / "luyska" / "addresses" / "data" / "yerevan_streets.json"
    streets = json.loads(path.read_text(encoding="utf-8"))["streets"]
    assert len(streets) > 1300
    missing = {
        name.split()[-1]
        for name in (entry["name_hy"] for entry in streets.values())
        if not council.STREET.search(name.upper())
    }
    assert missing <= {"այգի", "զբոսայգի", "ճառագայթ", "Համալիր", "նեղային", "2"}


def test_a_series_of_organisations_is_no_row_of_houses() -> None:
    title = "ՄԻ ՇԱՐՔ ՀԱՄԱՅՆՔԱՅԻՆ ԿԱԶՄԱԿԵՐՊՈՒԹՅՈՒՆՆԵՐ ԱՆՎԱՆԱՓՈԽԵԼՈՒ ՄԱՍԻՆ"
    assert not council.Decision("1-Ա", "?", "/x/", title, False).listed


def test_a_title_ends_where_the_text_begins() -> None:
    text = "26 նոյեմբերի 2014 թվական ԱՐՏՈՆՈՒԹՅՈՒՆ ՍԱՀՄԱՆԵԼՈՒ ՄԱՍԻՆ {} փողոց անվանակոչելու մասին"
    for rest in ("Ղեկավարվելով «Գովազդի մասին» օրենքով", "Հ. 252-Ա ՈՐՈՇՈՒՄ", "1. Հաստատել"):
        assert council.read_text(text.format(rest))[2:] == (
            "ԱՐՏՈՆՈՒԹՅՈՒՆ ՍԱՀՄԱՆԵԼՈՒ ՄԱՍԻՆ", False,
        )  # fmt: skip


@pytest.mark.parametrize(
    ("title", "cited"),
    [
        ("2017 ԹՎԱԿԱՆԻ ՄԱՅԻՍԻ 30-Ի N 724-Ն, 2022 ԹՎԱԿԱՆԻ ԴԵԿՏԵՄԲԵՐԻ 20-Ի N 683-Ն ՈՐՈՇՈՒՄՆԵՐԻ ՄԵՋ",
         [("2017-05-30", "724-Ն"), ("2022-12-20", "683-Ն")]),
        ("2019 ԹՎԱԿԱՆԻ ԴԵԿՏԵՄԲԵՐԻ 25-Ւ N45-ԱՈՐՈՇՄԱՆ ՄԵՋ", [("2019-12-25", "45-Ա")]),
        ("2022 ԹՎԱԿԱՆԻ ԴԵԿՏԵՄԲԵՐԻ 20-Ի N 682-Ն ԵՎ 684-Ն ՈՐՈՇՈՒՄՆԵՐԻ ՄԵՋ",
         [("2022-12-20", "682-Ն"), ("2022-12-20", "684-Ն")]),
        ("2015 ԹՎԱԿԱՆԻ ՀՈՒՆԻՍԻ 24-Ի Հ.Հ. 355-Ա, 356-Ա ԵՎ 357-Ա ՈՐՈՇՈՒՄՆԵՐԻ ՄԵՋ",
         [("2015-06-24", "355-Ա"), ("2015-06-24", "356-Ա"), ("2015-06-24", "357-Ա")]),
        ("2009 ԹՎԱԿԱՆԻ ՀՈՒԼԻՍԻ 6-Ի NN 9-Ա ԵՎ 10-Ա ՈՐՈՇՈՒՄՆԵՐԸ",
         [("2009-07-06", "9-Ա"), ("2009-07-06", "10-Ա")]),
        ("2009 ԹՎԱԿԱՆԻ ԴԵԿՏԵՄԲԵՐԻ 23-Ի № 55-Ն ՈՐՈՇՄԱՆ ՄԵՋ", [("2009-12-23", "55-Ն")]),
        ("2009 ԹՎԱԿԱՆԻ ՀՈԻՆԻՍԻ 18-Ի N 1-Ն ՈՐՈՇՄԱՆ ՄԵՋ", [("2009-06-18", "1-Ն")]),
        ("2013 ԹՎԱԿԱՆԻ ՄԱՅԻՍԻ 2-Ի N 5-Ն ԵՎ ՀՈՒՆԻՍԻ 3-Ի N 6-Ն ՈՐՈՇՈՒՄՆԵՐԻ ՄԵՋ",
         [("2013-05-02", "5-Ն"), ("2013-06-03", "6-Ն")]),
        ("2011 Թ. ԴԵԿՏԵՄԲԵՐԻ 23-Ի N 356\N{EN DASH}Ն ՈՐՈՇՄԱՆ ՄԵՋ", [("2011-12-23", "356-Ն")]),
        ("2009 ԹՎԱԿԱՆԻՀՈՒԼԻՍԻ 6-Ի N14-Ա ՈՐՈՇՄԱՆ ՄԵՋ", [("2009-07-06", "14-Ա")]),
        ("2024 ԹՎԱԿԱՆԻ ՄԱՐՏԻ 5-Ի N 7-Ա ՈՐՈՇՄԱՆ ԵՎ N 7-Ա ՈՐՈՇՄԱՆ ՄԵՋ", [("2024-03-05", "7-Ա")]),
        # What cannot be read is still said, never dropped.
        ("2013 ԹՎԱԿԱՆԻ ՄԱՅԻՍԻ 2-Ի N 5-Ն ԵՎ 2014 ԹՎԱԿԱՆԻ N 6-Ն ՈՐՈՇՈՒՄՆԵՐԻ ՄԵՋ",
         [("2013-05-02", "5-Ն"), ("?", "6-Ն")]),
        ("N 7-Ա ՈՐՈՇՄԱՆ ՄԵՋ", [("?", "7-Ա")]),
        ("ԴԵԿՏԵՄԲԵՐԻ 23-Ի N 7-Ա ՈՐՈՇՄԱՆ ՄԵՋ", [("?", "7-Ա")]),
        ("2024 ԹՎԱԿԱՆԻ ՄԱՐՏԻ 5-Ի ՈՐՈՇՄԱՆ ՄԵՋ", [("?", "?")]),
        ("ՄԻԿՈՅԱՆ ՓՈՂՈՑԻ Հ. 16/5 ՀԱՍՑԵՈՒՄ ՇԵՆՔԻ ԿԱՌՈՒՑՄԱՆԸ ՀԱՄԱՁԱՅՆՈՒԹՅՈՒՆ ՏԱԼՈՒ", []),
    ],
)  # fmt: skip
def test_the_decisions_a_title_cites_are_read(title: str, cited: list[tuple[str, str]]) -> None:
    title = f"ԵՐԵՎԱՆ ՔԱՂԱՔԻ ԱՎԱԳԱՆՈՒ {title} ՄԱՍԻՆ"
    decision = council.Decision("283-Ն", "2025-02-11", "/x/", title, False)
    assert decision.cited == cited
    assert not decision.listed


# --- cited decisions ---


def change_of(day: str, number: str) -> str:
    title = f"ԵՐԵՎԱՆ ՔԱՂԱՔԻ ԱՎԱԳԱՆՈՒ {day} N {number} ՈՐՈՇՄԱՆ ՄԵՋ ՓՈՓՈԽՈՒԹՅՈՒՆ ԿԱՏԱՐԵԼՈՒ ՄԱՍԻՆ"
    return item(decided("1 դեկտեմբերի 2026", "700-Ն", title), "700-n")


def test_a_change_of_a_naming_published_the_month_after_is_listed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    naming = decided("30 սեպտեմբերի 2025", "5-Ն", "ՍԵՎԱԿԻ ԱՆՎԱՄԲ ՓՈՂՈՑ ԱՆՎԱՆԱԿՈՉԵԼՈՒ ՄԱՍԻՆ")
    site = Site(
        {
            "2026/12/": page((2026, 12), change_of("2025 ԹՎԱԿԱՆԻ ՍԵՊՏԵՄԲԵՐԻ 30-Ի", "5-Ն")),
            "2025/10/": page((2025, 10), item(naming, "5-n")),
        }
    )
    assert site.run("--since", "2026-12") == 0
    assert '/700-n/  changes 5-Ն: "ԵՐԵՎԱՆ' in capsys.readouterr().out
    assert site.asked == ["2026/12/", "2025/09/", "2025/10/"]


def test_a_cited_decision_is_found_by_its_date_too_and_among_two_of_one_number(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Numbers begin again with each council, and 584-Ն of 2026-06-23 is two decisions."""
    street = "ՓՈՂՈՑ ԱՆՎԱՆԱԿՈՉԵԼՈՒ ՄԱՍԻՆ"
    changed = "2025 ԹՎԱԿԱՆԻ ՍԵՊՏԵՄԲԵՐԻ 30-Ի"
    other_day = item(decided("29 սեպտեմբերի 2025", "5-Ն", street), "5-n")
    budget = item(decided("30 սեպտեմբերի 2025", "5-Ն", "ԲՅՈՒՋԵԻ ՄԱՍԻՆ"), "5-n-1")
    naming = item(decided("30 սեպտեմբերի 2025", "5-Ն", street), "5-n-2")
    december = page((2026, 12), change_of(changed, "5-Ն"))
    for items, listed in (([other_day, budget], False), ([other_day, budget, naming], True)):
        site = Site({"2026/12/": december, "2025/09/": page((2025, 9), *items)})
        assert site.run("--since", "2026-12") == 0
        assert ("changes 5-Ն" in capsys.readouterr().out) is listed


def test_two_decisions_of_one_number_are_both_listed(capsys: pytest.CaptureFixture[str]) -> None:
    text = decided("1 դեկտեմբերի 2026", "584-Ն", "ՓՈՂՈՑ ԱՆՎԱՆԱԿՈՉԵԼՈՒ ՄԱՍԻՆ")
    site = Site({"2026/12/": page((2026, 12), item(text, "584-1"), item(text, "585-1"))})
    assert site.run("--since", "2026-12") == 0
    assert [line.split("/")[-2] for line in capsys.readouterr().out.splitlines()] == [
        "584-1", "585-1",
    ]  # fmt: skip


def test_a_month_is_printed_before_an_older_list_that_fails(
    capsys: pytest.CaptureFixture[str],
) -> None:
    site = Site(
        {
            "2026/12/": page(
                (2026, 12), STREET_ITEM, change_of("2025 ԹՎԱԿԱՆԻ ՍԵՊՏԵՄԲԵՐԻ 30-Ի", "5-Ն")
            ),
            "2025/09/": httpx.Response(404),
        }
    )
    assert site.run("--since", "2026-12") == 1
    out, err = capsys.readouterr()
    assert out.startswith("1-Ն  2026-12-01  ")
    assert err.endswith("error: 2025-09 page 1: HTTP 404\nstopped in 2026-12, which is not whole\n")


@pytest.mark.parametrize(
    ("day", "iso", "asked"),
    [
        ("2009 ԹՎԱԿԱՆԻ ՆՈՅԵՄԲԵՐԻ 18-Ի", "2009-11-18", ["2009/11/", "2009/12/"]),
        ("2008 ԹՎԱԿԱՆԻ ԴԵԿՏԵՄԲԵՐԻ 18-Ի", "2008-12-18", ["2009/01/"]),  # before the archive
        ("2026 ԹՎԱԿԱՆԻ ԴԵԿՏԵՄԲԵՐԻ 1-Ի", "2026-12-01", []),  # read already; January to come
        ("2025 ԹՎԱԿԱՆԻ ՓԵՏՐՎԱՐԻ 31-Ի", "?", []),
    ],
)
def test_a_cited_decision_that_no_list_holds_is_named(
    capsys: pytest.CaptureFixture[str], day: str, iso: str, asked: list[str]
) -> None:
    site = Site({"2026/12/": page((2026, 12), change_of(day, "37-Ն"))})
    assert site.run("--since", "2026-12") == 0
    out, err = capsys.readouterr()
    assert out == ""
    assert f"cited, in no list, so not checked: 37-Ն of {iso} (in 700-Ն)\n" in err
    assert site.asked == ["2026/12/", *asked]


# --- a list that is not whole ---

STREET_ITEM = item(decided("1 դեկտեմբերի 2026", "1-Ն", "ՓՈՂՈՑ ԱՆՎԱՆԱԿՈՉԵԼՈՒ ՄԱՍԻՆ"))
STRAY = f'<a href="/hy/elders-decisions/{HOSTILE.replace("_", "-")}/">{HOSTILE}</a>'


@pytest.mark.parametrize(
    ("content", "number", "message"),
    [
        (page((2026, 11), STREET_ITEM), 1, "not the list of this month"),
        (page((2025, 12), STREET_ITEM), 1, "not the list of this month"),
        (f"<main>{STREET_ITEM}{HOSTILE}</main>", 1, "not the list of this month"),
        ("", 1, "not the list of this month"),
        (page((2026, 12), STREET_ITEM, number=1, last=2), 2, "not this page of the list"),
        (page((2026, 12), STREET_ITEM), 2, "not this page of the list"),
        (page((2026, 12), f"<p>{HOSTILE}</p>"), 1, "no items, and the page does not say so"),
        (page((2026, 12), number=2, last=2), 2, "no items, and the page does not say so"),
        (page((2026, 12), item("x", body="")), 1, "an item without a decision's link or text"),
        (page((2026, 12), item("x", "A_B")), 1, "an item without a decision's link or text"),
        (page((2026, 12), STREET_ITEM.replace("href", "id")), 1,
         "an item without a decision's link or text"),
        (page((2026, 12), item("x", body=STRAY)), 1, "an item without a decision's link or text"),
        (page((2026, 12), STREET_ITEM, extra=STRAY), 1, "links to decisions outside the items"),
        (page((2026, 12), extra=STRAY), 1, "links to decisions outside the items"),
        (page((2026, 12), *[STREET_ITEM] * 21), 1, "more than 20 items"),
        (page((2026, 12), item("x", body=STREET_ITEM)), 1, "an item inside another"),
        (page((2026, 12), item("x" * 1001)), 1, "an item of more than 1000 characters"),
        (page((2026, 12), STREET_ITEM, extra=f"&#{'9' * 5000};"), 1, "markup that cannot be read"),
        *[
            (page((2026, 12), STREET_ITEM, extra=f'<div class="pagination"><a href="{link}">2</a>'),
             1, "a link to further pages in an unknown form")
            for link in ("?page=2", "#", f"/hy/elders-decisions/archive/2026/12?page={HOSTILE}",
                         "https://www.yerevan.am/hy/elders-decisions/archive/2026/12/?page=2")
        ],
        (page((2026, 12), STREET_ITEM, extra='<a class="more" href="?page=2">2</a>'), 1,
         "a link to further pages in an unknown form"),
    ],
)  # fmt: skip
def test_a_list_that_may_have_lost_items_is_refused(
    content: str, number: int, message: str
) -> None:
    """A list that lost items would look like a quiet month; the message is our own text."""
    with pytest.raises(council.ListError) as caught:
        council.read_list(content, (2026, 12), number)
    assert str(caught.value) == f"2026-12 page {number}: {message}"


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (lambda: httpx.Response(404, content=HOSTILE.encode()), "HTTP 404"),
        (lambda: httpx.Response(302, headers={"Location": "https://evil.example/"}),
         "URL outside the allow-list"),
        (lambda: httpx.Response(200, content=b"x" * (council.MAX_PAGE + 1)),
         f"page larger than {council.MAX_PAGE} bytes"),
        (lambda: httpx.Response(200, content=HOSTILE.encode()), "not the list of this month"),
    ],
)  # fmt: skip
def test_a_failed_page_ends_the_run_after_the_whole_months(
    capsys: pytest.CaptureFixture[str], answer: Callable[[], httpx.Response], message: str
) -> None:
    november = STREET_ITEM.replace("դեկտեմբերի", "նոյեմբերի")
    site = Site({"2026/11/": page((2026, 11), november), "2026/12/": answer()})
    assert site.run("--since", "2026-11") == 1
    out, err = capsys.readouterr()
    assert out.splitlines() == [
        "1-Ն  2026-11-01  https://www.yerevan.am/hy/elders-decisions/1-n/  "
        '"ՓՈՂՈՑ ԱՆՎԱՆԱԿՈՉԵԼՈՒ ՄԱՍԻՆ"'
    ]
    error, stopped = err.splitlines()[-2:]
    assert error.startswith(f"error: 2026-12 page 1: {message}")
    assert stopped == "stopped in 2026-12, which is not whole"
    assert HOSTILE not in out + err


def test_a_month_of_too_many_pages_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(council, "MAX_PAGES", 2)
    pages = {
        "2026/12/" + (f"?page={n}" if n > 1 else ""): page(
            (2026, 12), item("x", f"{n}-n"), number=n, last=3
        )
        for n in (1, 2, 3)
    }
    site = Site(pages)
    assert site.run("--since", "2026-12") == 1
    assert site.asked == ["2026/12/", "2026/12/?page=2"]


def test_one_full_page_without_a_pager_is_pointed_out(capsys: pytest.CaptureFixture[str]) -> None:
    """A month may have just as many (five did by 2026); a pager that went missing looks so."""
    for count, noted in ((11, False), (12, True)):
        items = [item("x", f"{n}-n") for n in range(count)]
        assert Site({"2026/12/": page((2026, 12), *items)}).run("--since", "2026-12") == 0
        assert ("one full page and no more" in capsys.readouterr().err) is noted


def test_a_decision_that_moved_to_the_next_page_is_listed_once(
    capsys: pytest.CaptureFixture[str],
) -> None:
    pages = {
        "2026/12/": page((2026, 12), STREET_ITEM, last=2),
        "2026/12/?page=2": page((2026, 12), STREET_ITEM, item("x", "2-n"), number=2, last=2),
    }
    assert Site(pages).run("--since", "2026-12") == 0
    out, err = capsys.readouterr()
    assert out.count("/1-n/") == 1
    assert "2026-12: 2 decisions, 2 listed by title\n" in err


def test_page_text_is_printed_escaped_and_bounded(capsys: pytest.CaptureFixture[str]) -> None:
    title = "ՓՈՂՈՑ \x1b[2J\N{RIGHT-TO-LEFT OVERRIDE}ԱՆՎԱՆԱԿՈՉԵԼՈՒ " + "Ա" * 900 + " ՄԱՍԻՆ"
    site = Site({"2026/12/": page((2026, 12), item(decided("1 դեկտեմբերի 2026", "1-Ն", title)))})
    assert site.run("--since", "2026-12") == 0
    out = capsys.readouterr().out
    assert '"ՓՈՂՈՑ \\x1b[2J\\u202eԱՆՎԱՆԱԿՈՉԵԼՈՒ' in out
    assert "\x1b" not in out
    assert len(out) < 500


@pytest.mark.timed
@pytest.mark.parametrize(
    "content",
    [
        item(decided("1 դեկտեմբերի 2026", "1-Ն", "2026 ԹՎԱԿԱՆԻ ԴԵԿՏԵՄԲԵՐԻ 2-Ի N 5-Ն, " * 18_000)),
        '<div class="discussion-section">' * 50 + "<a href='x'>" * 80_000,
        item("0" * 900_000),
        item("&" * 180_000),
        '<a href="/hy/elders-decisions/archive/2026/12/?page=1">1</a>' * 16_000,
    ],
    ids=["citations", "nested", "digits", "entities", "pager"],
)
def test_a_hostile_list_is_refused_quickly(content: str) -> None:
    """A page of up to `MAX_PAGE`; the first two took 44 s and 5 s before (security audit)."""
    started = time.perf_counter()
    with pytest.raises(council.ListError):
        council.read_list(page((2026, 12), content, extra=STRAY), (2026, 12), 1)
    assert time.perf_counter() - started < 10


def test_the_longest_texts_are_read_in_linear_time() -> None:
    longest = council.MAX_TEXT
    for part in ("1", "1 ", "1.1.", "2026 ", "N 1-", "ՄԱՍԻՆ» ", "մասին", "&", "ՈՐՈՇՈՒՄ "):
        number, day, title, cut = council.read_text((part * longest)[:longest])
        council.Decision(number, day, "/x/", title, cut).cited  # noqa: B018


# --- the command line ---


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["--since", "2026"],
        ["--since", "2026-13"],
        ["--since", "2008-12"],
        ["--since", "2026-12", "--until", "2026-11"],
        ["--since", "2027-01"],
        ["--since", "2026-12", "--until", "2027-01"],
    ],
)
def test_a_wrong_month_is_refused_before_any_request(argv: Sequence[str]) -> None:
    site = Site({})
    with pytest.raises(SystemExit) as caught:
        site.run(*argv)
    assert caught.value.code == 2
    assert site.asked == []


def test_months_are_read_across_a_year_up_to_the_last_one_asked() -> None:
    site = Site({})
    assert site.run("--since", "2025-11", "--until", "2026-02") == 0
    assert site.asked == ["2025/11/", "2025/12/", "2026/01/", "2026/02/"]
