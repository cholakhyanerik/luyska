"""ENA's planned announcement (LUY-026): `luyska.parsers.ena.planned`, on every real fixture and
on made-up pages. Names of people are made up (D-052): fixtures hold none."""

import contextlib
import json
import re
import sys
from datetime import UTC, date, datetime, timedelta
from functools import cache
from pathlib import Path
from time import perf_counter

import pytest

from luyska.addresses.houses import Houses
from luyska.addresses.normalize import StreetType, street_key
from luyska.languages import Language
from luyska.models.outage import LINE_LENGTH
from luyska.parsers.ena import ParseError, page_url, planned
from luyska.parsers.ena.planned import (
    MAX_OUTAGES,
    MAX_SPANS,
    SPAN_ID,
    PlannedAnnouncement,
    PlannedDay,
    PlannedPlace,
    PlannedSlot,
    Region,
    RegionKind,
    Span,
    StoredSpan,
    match_spans,
    outage_values,
    parse_planned,
)
from luyska.times import to_yerevan

FOLDER = Path(__file__).resolve().parent / "fixtures" / "ena"
SOURCES = json.loads((FOLDER / "sources.json").read_text(encoding="utf-8"))["fixtures"]
ANNOUNCEMENTS = sorted(
    name for name, entry in SOURCES.items() if "planned" in entry["parts"] and "-hy." in name
)
NOW = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)  # 13:00 in Yerevan
LEAD = (
    "«Հայաստանի էլեկտրական ցանցեր» փակ բաժնետիրական ընկերությունը տեղեկացնում է, որ դեկտեմբերի"
    " 21-ին պլանային նորոգման աշխատանքներ իրականացնելու նպատակով ժամանակավորապես կդադարեցվի"
    " հետևյալ հասցեների էլեկտրամատակարարումը`"
)
FOOTER = (
    "Սպառած էլեկտրաէներգիայի, անջատումների … կարող եք զանգահարել 1-80 և 0 8000 0 180 շուրջօրյա"
    " գործող հեռախոսահամարներով:"
)
DISTRICT = "Երևանի Կենտրոն վարչական շրջան՝"
# Several days on one page: two announcements and a section of preliminary information.
DAYS = {
    "2022-08-09-hy.html": 17,
    "2022-12-27-hy.html": 2,
    "2024-02-24-hy.html": 8,
    "2024-12-13-hy.html": 2,
    "2025-04-02-hy.html": 9,
    "2026-10-11-hy.html": 2,
    "2026-12-08-hy.html": 2,
}
SUBSCRIBERS = re.compile(r"բ\w{0,3}ժան")  # «բաժանորդներ» and ENA's misspellings of it
# Lines ENA left without what they need: a time without a list (Kotayk, 2026-10-12).
UNREAD = {"2026-10-11-hy.html": ("11:00\N{EN DASH}16:00",)}
# Houses with a number that cannot be read: the street partly, the text for review (`review`).
REVIEW = {"2018-06-25-hy.html": ["53 շենքի 2-րդ փակ. 6-8 սեփական տները"]}
NAME = re.compile(r"(?<!\w)[\u0531-\u0556][\u0561-\u0587]")  # a word opening with a capital
STREET_AND_NUMBER = re.compile(r"(?:փողոց|պողոտա|փ\.|պող\.|նրբ\.|թաղ\.)\s*\d")
PRIVATE = re.compile("[\ue000-\uf8ff]")


def captured(name: str) -> datetime:
    moment = str(SOURCES[name]["captured"])
    return datetime.strptime(moment, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


@cache
def fixture(name: str) -> PlannedAnnouncement:
    html = (FOLDER / name).read_bytes().decode("utf-8")
    return parse_planned(html, Language.HY, now=captured(name))


def page(*lines: str, lead: str = LEAD, footer: str = FOOTER) -> str:
    """ENA's page with an announcement of `lines`, one paragraph each (made-up text)."""
    body = "".join(f"<p>{line}</p>" for line in (lead, *lines, footer) if line)
    return (
        f'<html><body><form><span id="{SPAN_ID}"><div>{body}</div></span>'
        '<table id="ctl00_ContentPlaceHolder1_vtarayin"></table></form></body></html>'
    )


def read(*lines: str, now: datetime = NOW, lead: str = LEAD) -> PlannedAnnouncement:
    return parse_planned(page(*lines, lead=lead), Language.HY, now=now)


def slot(text: str, region: str = DISTRICT) -> PlannedSlot:
    (day,) = read(region, f"10:00–13:00 {text}").days
    (found,) = day.slots
    return found


type Place = tuple[tuple[str, ...], str, list[str], bool]


def places(text: str, region: str = DISTRICT) -> list[Place]:
    """Area, street, house texts (the way first, if any) and `partial` of each place."""
    return [
        (p.area, p.street, [p.houses.way] * bool(p.houses.way) + [r.house_text for r in p.houses.ranges], p.partial)  # noqa: E501
        for p in slot(text, region).places
    ]  # fmt: skip


def all_places(announcement: PlannedAnnouncement) -> list[tuple[PlannedSlot, PlannedPlace]]:
    return [(s, p) for day in announcement.days for s in day.slots for p in s.places]


# --- Every fixture ------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ANNOUNCEMENTS)
def test_every_announcement_of_the_fixtures_parses(name: str) -> None:
    """Every line lands in a day, a region and a slot, or in the footer; every slot names
    places or notes, its times run forward, its places are no subscribers, companies or schools,
    each mention of subscribers is kept as a note; no house text holds a name (a comma ENA left
    out), no note a street and its number, no place an exception or a stand-in."""
    announcement = fixture(name)
    assert announcement.unread == UNREAD.get(name, ())
    assert len(announcement.days) == DAYS.get(name, 1)
    assert [u for d in announcement.days for s in d.slots for u in s.unread] == []
    assert [p.review for _, p in all_places(announcement) if p.review] == REVIEW.get(name, [])
    for day in announcement.days:
        assert day.slots
        for found in day.slots:
            assert found.places or found.notes
            assert found.people == ()  # the fixtures name no one (D-052)
            assert all(span.starts_at < span.ends_at for span in found.spans)
            assert all(to_yerevan(span.starts_at).date() == day.day for span in found.spans)
            for place in found.places:
                where = " ".join((*place.area, place.street))
                assert where.strip()
                assert not SUBSCRIBERS.search(where)
                assert not re.search(r"ՍՊԸ|ՓԲԸ|թիվ \d+ դպրոց|հյուրանոց|բացառությամբ", where)
                assert not PRIVATE.search(where)
                houses = [r.house_text for r in place.houses.ranges] + list(place.houses.unread)
                assert not any(NAME.search(text) for text in houses), houses
            if SUBSCRIBERS.search(found.text):
                assert any(SUBSCRIBERS.search(note) for note in found.notes)
            for note in found.notes:
                assert not STREET_AND_NUMBER.search(re.sub(r"\([^()]*\)", "", note)), note


def test_districts_head_the_slots_of_the_current_format() -> None:
    day = fixture("2026-10-11-hy.html").days[0]
    assert day.day == date(2026, 10, 12)
    regions = list(dict.fromkeys(s.region for s in day.slots))
    yerevan = [r.name for r in regions if r.kind is RegionKind.DISTRICT]
    assert yerevan == [
        "Կենտրոն", "Քանաքեռ Զեյթուն", "Աջափնյակ", "Դավթաշեն", "Մալաթիա-Սեբաստիա", "Ավան",
        "Նոր Նորք", "Նորք Մարաշ", "Էրեբունի", "Շենգավիթ",
    ]  # fmt: skip
    marzes = [r.name for r in regions if r.kind is RegionKind.MARZ]
    assert marzes[:3] == ["Արմավիրի", "Արարատի", "Վայոց Ձորի"]


def test_the_current_format_reads_streets_houses_and_notes() -> None:
    """2026-12-08, Կենտրոն's second slot and Ավան's long one, place by place."""
    day = fixture("2026-12-08-hy.html").days[0]
    second = day.slots[1]
    assert second.region == Region(RegionKind.DISTRICT, "Կենտրոն")
    assert [s.ends_at - s.starts_at for s in second.spans] == [timedelta(hours=3)]
    assert [(p.street, [r.house_text for r in p.houses.ranges]) for p in second.places][:5] == [
        ("Կորի փողոց", ["12", "16"]),
        ("Գրողների փողոց", ["1", "3"]),
        ("Արհեստավորների փողոց", ["5–118"]),
        ("Մարտի 8-ի փողոց", ["13", "18", "34", "36"]),
        ("Այգեստան 12-րդ փողոց", ["12–26"]),
    ]
    avan = next(s for s in day.slots if "Ջհանգիր" in s.text)
    streets = {p.street: p for p in avan.places}
    assert {f"Ավանի {n} փողոց" for n in ("1-ին", "3-րդ", "12-րդ")} <= set(streets)
    assert streets["Ավանի 12-րդ փողոց"].partial  # «… և կից նրբանցքների առանձնատներ»
    assert streets["Մ. Խուդյակովի փողոցի 5-րդ նրբանցք"].partial
    assert not streets["Ջհանգիր Աղայի փողոց"].partial
    assert [r.house_text for r in streets["Դ. Վարուժանի փողոց"].houses.ranges] == ["4–10"]
    assert "«Նելա» ՍՊԸ-ներ" in avan.notes
    assert "հարակից ոչ բնակիչ-բաժանորդներ" in avan.notes


# --- Days ---------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("lead", "now", "expected"),
    [
        ("դեկտեմբերի 21-ին", NOW, date(2026, 12, 21)),
        ("դեկտեմբերի 30-ին", datetime(2027, 1, 2, 9, 0, tzinfo=UTC), date(2026, 12, 30)),
        ("հունվարի 2-ին", datetime(2026, 12, 30, 9, 0, tzinfo=UTC), date(2027, 1, 2)),
        ("ս/թ դեկտեմբերի 04-ին", NOW, date(2026, 12, 4)),  # «this year»: still the nearest
        ("2019թ. դեկտեմբերի 2-ին", NOW, date(2019, 12, 2)),  # a written year wins
        ("փետրվարի 29-ին", datetime(2027, 12, 20, 9, 0, tzinfo=UTC), date(2028, 2, 29)),
        ("Դեկտեմբերի 22 -ին", NOW, date(2026, 12, 22)),
    ],
)
def test_the_day_takes_the_year_nearest_to_the_fetch(
    lead: str, now: datetime, expected: date
) -> None:
    text = f"«ՀԷՑ» ընկերությունը տեղեկացնում է, որ {lead} կդադարեցվի հետևյալ հասցեների …`"
    (day,) = read(DISTRICT, "10:00–13:00 Կորի փողոց 12", lead=text, now=now).days
    assert day.day == expected


def test_a_day_that_never_was_is_unread() -> None:
    lead = "«ՀԷՑ» ընկերությունը տեղեկացնում է, որ 2027թ. փետրվարի 29-ին կդադարեցվի …`"
    announcement = read(DISTRICT, "10:00–13:00 Կորի փողոց 12", lead=lead)
    assert announcement.days == ()
    assert announcement.unread[0] == lead
    assert "10:00–13:00 Կորի փողոց 12" in announcement.unread  # a slot without a day


def test_old_announcements_keep_their_days_and_this_year() -> None:
    """ "This year" in 2017's leads; a page of 2022 with two announcements and preliminary
    days."""
    assert [d.day for d in fixture("2017-06-06-hy.html").days] == [date(2017, 6, 7)]
    assert [d.day for d in fixture("2017-12-02-hy.html").days] == [date(2017, 12, 4)]
    days = fixture("2022-08-09-hy.html").days
    assert [(d.day.day, d.preliminary) for d in days[:4]] == [
        (9, False), (10, False), (5, True), (8, True),
    ]  # fmt: skip
    assert all(d.preliminary for d in days[2:])
    assert days[-1].day == date(2022, 8, 29)


def test_a_notice_with_a_date_after_the_footer_is_no_day() -> None:
    """2024-12-13: «Ընկերությունը տեղեկացնում է նաև …» and a date after it is a notice."""
    assert [d.day for d in fixture("2024-12-13-hy.html").days] == [
        date(2024, 12, 13), date(2024, 12, 16),
    ]  # fmt: skip


# --- Regions and times --------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("heading", "region"),
    [
        ("Երևանի Կենտրոն վարչական շրջան՝", Region(RegionKind.DISTRICT, "Կենտրոն")),
        ("Երևանի Մալաթիա-Սեբաստիա վարչական շրջան `",
         Region(RegionKind.DISTRICT, "Մալաթիա-Սեբաստիա")),
        ("Երևան քաղաքում՝", Region(RegionKind.CITY, "Երևան")),
        ("Երևանում`", Region(RegionKind.CITY, "Երևան")),
        ("Երևան քաղաքի՝", Region(RegionKind.CITY, "Երևան")),
        ("Արագածոտնի մարզում՝", Region(RegionKind.MARZ, "Արագածոտնի")),
        ("Վայոց Ձորի մարզ", Region(RegionKind.MARZ, "Վայոց Ձորի")),
        ("Գեղարքունիքի մարզ\N{ONE DOT LEADER}", Region(RegionKind.MARZ, "Գեղարքունիքի")),
        ("Սյունիքի մազրում՝", Region(RegionKind.MARZ, "Սյունիքի")),  # ENA's misspelling
    ],
)  # fmt: skip
def test_region_headings(heading: str, region: Region) -> None:
    assert slot("Կորի փողոց 12", region=heading).region == region


def test_one_block_for_all_of_yerevan_in_old_announcements() -> None:
    day = fixture("2021-04-23-hy.html").days[0]
    assert day.slots[0].region == Region(RegionKind.CITY, "Երևան")


@pytest.mark.parametrize(
    ("times", "hours"),
    [
        ("10:00–13:00", [(10, 0, 13, 0)]),
        ("10։00-16։00", [(10, 0, 16, 0)]),  # Armenian full stops
        ("11\N{ONE DOT LEADER}00-16\N{ONE DOT LEADER}00", [(11, 0, 16, 0)]),
        ("10։00 -11։30", [(10, 0, 11, 30)]),
        ("09:00 10:15", [(9, 0, 10, 15)]),  # no dash
        ("11:00-12:00 և 12:30-13:30", [(11, 0, 12, 0), (12, 30, 13, 30)]),
        ("22:00-02:00", [(22, 0, 26, 0)]),  # past midnight: the next day
        ("20:00-24:00", [(20, 0, 24, 0)]),
    ],
)
def test_time_slots(times: str, hours: list[tuple[int, int, int, int]]) -> None:
    (day,) = read(DISTRICT, f"{times} Կորի փողոց 12").days
    start = datetime(2026, 12, 21, tzinfo=UTC) - timedelta(hours=4)  # Yerevan's midnight
    assert [(s.starts_at - start, s.ends_at - start) for s in day.slots[0].spans] == [
        (timedelta(hours=a, minutes=b), timedelta(hours=c, minutes=d)) for a, b, c, d in hours
    ]


def test_two_times_on_lines_of_their_own_make_one_slot() -> None:
    (day,) = read(DISTRICT, "11:00-12:00", "և", "12:30-16:30", "Կորի փողոց 12,").days
    (found,) = day.slots
    assert len(found.spans) == 2
    assert [p.street for p in found.places] == ["Կորի փողոց"]


def test_digits_split_across_word_runs_join_again() -> None:
    """2021-04-23: «<u>1</u><u>0</u><u>:</u><u>0</u><u>0-1</u><u>6</u>…»."""
    first = fixture("2021-04-23-hy.html").days[0].slots[0]
    assert [(to_yerevan(s.starts_at).hour, to_yerevan(s.ends_at).hour) for s in first.spans] == [
        (10, 16)
    ]
    assert first.places[0].street == "Թումանյան փ."


@pytest.mark.parametrize("times", ["25:00-16:00", "10:00-24:30", "10:61-12:00"])
def test_a_time_that_is_none_is_unread(times: str) -> None:
    announcement = read(DISTRICT, f"{times} Կորի փողոց 12")
    assert announcement.unread == (f"{times} Կորի փողոց 12",)
    assert announcement.days[0].slots == ()


def test_the_hourly_cut_of_a_block_is_a_slot() -> None:
    """2024-12-13: «Ժամը 10:00-16:00-ն … 1 ժամով մաս-մաս կդադարեցվի» and «Երևան քաղաքի Բ-2
    թաղամասը»."""
    first = fixture("2024-12-13-hy.html").days[0].slots[0]
    assert first.region == Region(RegionKind.CITY, "Երևան")
    assert [(p.area, p.street) for p in first.places] == [((), "Բ-2 թաղամաս")]
    assert "1 ժամով մաս-մաս" in first.notes


# --- Places -------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Նար-Դոսի փողոց 132–150 առանձնատներ,", [((), "Նար-Դոսի փողոց", ["132–150"], False)]),
        ("Չարենցի 2-րդ նրբանցք 32/3, 32/28 առանձնատներ",
         [((), "Չարենցի 2-րդ նրբանցք", ["32/3", "32/28"], False)]),
        ("Սարի Թաղ 6-րդ շարք 158–182", [((), "Սարի Թաղ 6-րդ շարք", ["158–182"], False)]),
        ("Բաղրամյան պող. 1-ին փակ. 7-15", [((), "Բաղրամյան պող.", ["1-ին փակ.", "7-15"], False)]),
        ("Նորագյուղ 51–354, 148–396 առանձնատներ",
         [((), "Նորագյուղ", ["51–354", "148–396"], False)]),
        ("Ծարավ Աղբյուրի առանձնատներ մասնակի", [((), "Ծարավ Աղբյուրի", [], True)]),
        ("Ղափանցյան փողոցի սեփական տներ", [((), "Ղափանցյան փողոցի", [], True)]),
        ("Թաիրով փողոցը մասնակի", [((), "Թաիրով փողոց", [], True)]),
        ("Վ.Փափազյան փողոցի վերջնամասը", [((), "Վ.Փափազյան փողոցի", [], True)]),
        ("Աթոյան փ. 12/3 և Աթոյան անց. 2, 8 շենքերը",
         [((), "Աթոյան փ.", ["12/3"], False), ((), "Աթոյան անց.", ["2", "8"], False)]),
        ("Մելիքյան փ. 5-9, 13-17 շենքերը և սեփական տները",
         [((), "Մելիքյան փ.", ["5-9", "13-17"], False)]),
        ("Նորքի թիվ 122-152 և 151-173 սեփական տներ",
         [((), "Նորքի", ["122-152", "151-173"], False)]),
        ("Դ. Մալյան փողոց, թիվ 2, 3, 6", [((), "Դ. Մալյան փողոց", ["2", "3", "6"], False)]),
        ("Խաղաղ Դոնի փ. 16 շենքի 7-13 մուտքերը",
         [((), "Խաղաղ Դոնի փ.", ["16 շենքի 7-13 մուտքերը"], False)]),
        # A remark in brackets (flats) is left out, and the street is only partly meant.
        ("Նար-Դոսի 2 փողոցը (13-15 բն.)", [((), "Նար-Դոսի 2 փողոց", [], True)]),
        ("Դեմիրճյան փ. 40 շենք (8-12 մուտքեր)", [((), "Դեմիրճյան փ.", ["40"], False)]),
        # Words without a number after a street: the street, partly (D-054).
        ("Վերին Շենգավիթ 1-ին փողոցի առաձնատներ", [((), "Վերին Շենգավիթ 1-ին փողոցի", [], True)]),
        # A name without a type word or houses may mean anything of that name: partly.
        ("Ձորաղբյուրի", [((), "Ձորաղբյուրի", [], True)]),
    ],
)  # fmt: skip
def test_a_place_and_its_houses(text: str, expected: list[Place]) -> None:
    assert places(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Ավանեսովի 1, 2 փողոցները",
         [((), "Ավանեսովի 1 փողոց", [], False), ((), "Ավանեսովի 2 փողոց", [], False)]),
        ("Սիլիկյան թաղ. 1, 3 փողոցների սեփական տներ",
         [((), "Սիլիկյան թաղ. 1 փողոց", [], True), ((), "Սիլիկյան թաղ. 3 փողոց", [], True)]),
        ("Ավան՝ 3-րդ, 5-րդ փողոցների սեփական տներ",
         [(("Ավան",), "Ավան 3-րդ փողոց", [], True), (("Ավան",), "Ավան 5-րդ փողոց", [], True)]),
        ("Ավան՝ 6-րդ փողոց 1-ին և 2-րդ նրբանցքների սեփական տներ",
         [(("Ավան",), "Ավան 6-րդ փողոց 1-ին նրբանցք", [], True),
          (("Ավան",), "Ավան 6-րդ փողոց 2-րդ նրբանցք", [], True)]),
        ("Սարի Թաղ 13–15 փողոցներ մասնակի",
         [((), f"Սարի Թաղ {n} փողոց", [], True) for n in (13, 14, 15)]),
        # Ordinals make a range too: it was one street «13-15-րդ փողոց» of no name (LUY-152).
        ("Սարի Թաղ 13-15-րդ փողոցներ",
         [((), f"Սարի Թաղ {n} փողոց", [], False) for n in (13, 14, 15)]),
        ("Սարի Թաղ 1-ին – 3-րդ, 7-րդ փողոցների առանձնատներ",
         [((), f"Սարի Թաղ {n} փողոց", [], True) for n in ("1", "2", "3", "7-րդ")]),
        # Before a singular word it names no street: a line for review, never the block's houses.
        ("Նորագավիթ թաղ. 7-9-րդ փողոց 5", [((), "Նորագավիթ թաղ. 7-9-րդ փողոց", ["5"], False)]),
        ("Դավիթաշեն, 3-5-րդ թաղամաս 13", [((), "Դավիթաշեն 3-5-րդ թաղամաս", ["13"], False)]),
        ("Արեշ 4փ. 69-100; 15փ. 1-34, 3",
         [((), "Արեշ 4 փ.", ["69-100"], False), ((), "Արեշ 15 փ.", ["1-34", "3"], False)]),
        ("Վարդաշեն 2 փողոց 11-35, 4 փողոց 14-46 առանձնատներ",
         [((), "Վարդաշեն 2 փողոց", ["11-35"], False), ((), "Վարդաշեն 4 փողոց", ["14-46"], False)]),
        ("Նոր Շենգավիթ 8-րդ, 9-րդ փողոցների, 11-րդ փողոցի 1-ին և 2-րդ նրբանցքների առանձնատներ",
         [((), "Նոր Շենգավիթ 8-րդ փողոց", [], True), ((), "Նոր Շենգավիթ 9-րդ փողոց", [], True),
          ((), "Նոր Շենգավիթ 11-րդ փողոցի 1-ին նրբանցք", [], True),
          ((), "Նոր Շենգավիթ 11-րդ փողոցի 2-րդ նրբանցք", [], True)]),
        ("Սարալանջի փ. 16 շենքը և 10, 11 փողոցները",
         [((), "Սարալանջի փ.", ["16"], False), ((), "10 փողոց", [], False),
          ((), "11 փողոց", [], False)]),  # streets of the area, not of Սարալանջի
        # Bare names take the plural type word after them, and what it says.
        ("Ծերենցի, Միքայելյան, Ջիվանի փողոցներ",
         [((), f"{n} փողոց", [], False) for n in ("Ծերենցի", "Միքայելյան", "Ջիվանի")]),
        ("Մ.Ավետիսյան, Ուլնեցի փողոցների սեփական տները",
         [((), "Մ.Ավետիսյան փողոց", [], True), ((), "Ուլնեցի փողոց", [], True)]),
        ("Վշտունի և Խաչատրյան փողոցների սեփական տներ",
         [((), "Վշտունի փողոց", [], True), ((), "Խաչատրյան փողոց", [], True)]),
        ("Բաղյան 1-ին նրբանցքի և Բաղյան փողոցի առանձնատներ մասնակի",
         [((), "Բաղյան 1-ին նրբանցքի", [], True), ((), "Բաղյան փողոցի", [], True)]),
    ],
)  # fmt: skip
def test_a_list_of_streets_is_read_street_by_street(text: str, expected: list[Place]) -> None:
    """«3, 4 փողոցներ», which `parse_houses` leaves unread, is one street each here, with the
    name before it."""
    assert places(text) == expected


def test_an_area_holds_until_another_one() -> None:
    found = places(
        "Նոր Նորքի 1-ին զանգ.՝ Նանսենի փ. 2, Գայի պող. 8, Ավան՝ Նարեկացի թաղ. 38 շենքը, "
        "Ավան Առինջ՝ 1-ին միկրո.՝ Բաբաջանյան փ. 7 շենք"
    )
    assert [(area, street) for area, street, _, _ in found] == [
        (("Նոր Նորքի 1-ին զանգ.",), "Նանսենի փ."),
        (("Նոր Նորքի 1-ին զանգ.",), "Գայի պող."),
        (("Ավան",), "Նարեկացի թաղ."),
        (("Ավան Առինջ", "1-ին միկրո."), "Բաբաջանյան փ."),
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Արտաշատ քաղաքի Սպանդարյան, Իսահակյան փողոցները մասնակի",
         [(("Արտաշատ քաղաք",), "Սպանդարյան փողոց", [], True),
          (("Արտաշատ քաղաք",), "Իսահակյան փողոց", [], True)]),
        ("Կապուտան, Կամարիս գյուղեր մասնակի, Արաքսավան գյուղը",
         [(("Կապուտան գյուղ",), "", [], True), (("Կամարիս գյուղ",), "", [], True),
          (("Արաքսավան գյուղ",), "", [], False)]),
        ("Մասիս քաղաք, Արարատյան փողոց մասնակի",
         [(("Մասիս քաղաք",), "", [], False), (("Մասիս քաղաք",), "Արարատյան փողոց", [], True)]),
        ("Աշոցքի տարածաշրջանի Կրասար գյուղի կենտրոնական մասը",
         [(("Աշոցքի տարածաշրջան", "Կրասար գյուղ"), "", [], True)]),
        ("Ամասիայի տարածաշրջան՝ Ծաղկուտ, Դարիկ գյուղեր",
         [(("Ամասիայի տարածաշրջան", "Ծաղկուտ գյուղ"), "", [], False),
          (("Ամասիայի տարածաշրջան", "Դարիկ գյուղ"), "", [], False)]),
        ("Անիի տարածաշրջանի Հայկաձոր համայնքի 2 փողոցը, Ամասիայի տարածաշրջանի Հայակերտ համայնքը",
         [(("Անիի տարածաշրջան", "Հայկաձոր համայնք"), "Հայկաձոր 2 փողոց", [], False),
          (("Ամասիայի տարածաշրջան", "Հայակերտ համայնք"), "", [], False)]),
        ("Եղվարդ քաղաքի «Սումգայիթի» և «Բաքվի» թաղամասերը",
         [(("Եղվարդ քաղաք",), "Սումգայիթի թաղամաս", [], False),
          (("Եղվարդ քաղաք",), "Բաքվի թաղամաս", [], False)]),
    ],
)  # fmt: skip
def test_settlements_of_a_marz(text: str, expected: list[Place]) -> None:
    assert places(text, region="Արարատի մարզում՝") == expected


# --- Notes --------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("text", "notes"),
    [
        ("հարակից ոչ բնակիչ-բաժանորդներ", ["հարակից ոչ բնակիչ-բաժանորդներ"]),
        ("«Էկոպլանտ» ՍՊԸ, «Ա.Բ.Գ.» ՓԲԸ-ներ", ["«Էկոպլանտ» ՍՊԸ", "«Ա.Բ.Գ.» ՓԲԸ-ներ"]),
        ("թիվ 112 դպրոց, թիվ 2 մարզադպրոց", ["թիվ 112 դպրոց", "թիվ 2 մարզադպրոց"]),
        ("թիվ 242, 251 մսուր-մանկապարտեզներ", ["թիվ 242, 251 մսուր-մանկապարտեզներ"]),
        ("«Սուրբ Գրիգոր Լուսավորիչ» ծննդատուն", ["«Սուրբ Գրիգոր Լուսավորիչ» ծննդատուն"]),
        ("Վարդանանց խաչմերուկի պոմպակայան", ["Վարդանանց խաչմերուկի պոմպակայան"]),
        ("«Վեոն Արմենիա» ընկերության բջջային կայանը",
         ["«Վեոն Արմենիա» ընկերության բջջային կայանը"]),
    ],
)  # fmt: skip
def test_what_names_no_address_is_a_note(text: str, notes: list[str]) -> None:
    found = slot(text)
    assert (found.places, list(found.notes)) == ((), notes)


def test_subscribers_after_a_place_are_a_note_and_the_place_stays() -> None:
    found = slot("Արշակունյաց պող. 65 շենքըև հարակից ոչ բնակիչ-բաժանորդները")
    assert [(p.street, [r.house_text for r in p.houses.ranges]) for p in found.places] == [
        ("Արշակունյաց պող.", ["65"])
    ]
    assert found.notes == ("հարակից ոչ բնակիչ-բաժանորդները",)


def test_a_street_named_like_a_legal_form_stays_a_street() -> None:
    """«ՊԱՏ» is a note, «Պատկանյան» a street."""
    assert [p.street for p in slot("Կողբի, Պատկանյան փողոցների սեփական տները").places] == [
        "Կողբի փողոց", "Պատկանյան փողոց",
    ]  # fmt: skip


@pytest.mark.parametrize(
    "text",
    [
        "«Ա. Օրինակյան» ԱՁ",
        "Ա/Ձ «Օրինակյան»",
        "սեփականատերեր՝ «Ա. Օրինակյան», «Բ. Օրինակյան»",
        "քաղ\N{ONE DOT LEADER} “Ա. Օրինակյան”",
        "“Ա. Օրինակյան” բաժանորդը",
        "«Օրինակյան» առանձնատունը",
        "Օրինակյանների ընտանիք",
        "ֆիզիկական անձ Ա. Օրինակյան",
    ],
)
def test_people_are_notes_never_streets(text: str) -> None:
    """Sole traders, owners, citizens and named subscribers (made-up names, D-052), kept apart
    in `people` so that storage can drop or mask them."""
    found = slot(f"Կորի փողոց 12, {text}, Գրողների փողոց 1")
    assert [p.street for p in found.places] == ["Կորի փողոց", "Գրողների փողոց"]
    assert any("Օրինակյան" in note for note in found.people)
    assert not any("Օրինակյան" in note for note in found.notes)


@pytest.mark.parametrize(
    ("text", "streets", "people"),
    [
        ("Կորի փողոց 12 շենքի սեփականատերեր", [("Կորի փողոց", ["12 շենքի"])], ["սեփականատերեր"]),
        ("Կորի փողոց 12 շենք և «Ա. Օրինակյան» ԱՁ", [("Կորի փողոց", ["12"])],
         ["«Ա. Օրինակյան» ԱՁ"]),
        ("Կորի փողոց 6 – 12 (զույգ) սեփական տներ", [("Կորի փողոց", ["6 – 12"])], []),
    ],
)  # fmt: skip
def test_a_note_on_people_leaves_the_place_before_it(
    text: str, streets: list[tuple[str, list[str]]], people: list[str]
) -> None:
    """Review of LUY-026: a marker of people made the whole item a note, and a bracketed
    remark before «սեփական տներ» was taken for a quoted name."""
    found = slot(text)
    assert [(p.street, [r.house_text for r in p.houses.ranges]) for p in found.places] == streets
    assert list(found.people) == people


@pytest.mark.parametrize(
    ("text", "streets", "people"),
    [
        # A name before the marker, after a house: the person's, not the street's houses.
        ("Կորի փողոց 12 Արամ Օրինակյանի ընտանիք", [("Կորի փողոց", ["12"])],
         ["Արամ Օրինակյանի ընտանիք"]),
        ("Կորի փողոց 12 Ա. Օրինակյանի ընտանիք", [("Կորի փողոց", ["12"])],
         ["Ա. Օրինակյանի ընտանիք"]),
        # People among the exceptions of «բացառությամբ» are people too.
        ("Կորի փողոց բացառությամբ 5 շենքի և «Ա. Օրինակյան» ԱՁ-ի", [("Կորի փողոց", [])],
         ["«Ա. Օրինակյան» ԱՁ-ի"]),
        # Initials glued to the name, as ENA writes them («Ա.Խաչատրյան»).
        ("Կորի փողոց 12 Ա.Օրինակյանի ընտանիք", [("Կորի փողոց", ["12"])],
         ["Ա.Օրինակյանի ընտանիք"]),
    ],
)  # fmt: skip
def test_people_found_in_review_of_the_resolver(
    text: str, streets: list[tuple[str, list[str]]], people: list[str]
) -> None:
    """LUY-027's security review: these names reached stored lines."""
    found = slot(text)
    assert [(p.street, [r.house_text for r in p.houses.ranges]) for p in found.places] == streets
    assert list(found.people) == people
    assert not any("Օրինակյան" in note for note in found.notes)
    assert not any("Օրինակյան" in house for p in found.places for house in p.houses.unread)


@pytest.mark.parametrize(
    "text",
    [
        "Կորի փողոց Արամ Օրինակյանի ընտանիք",
        "Կորի փողոց Օրինակյանների ընտանիք",
        "Կորի փողոց Ա. Օրինակյանի տնատեր",
        "Կորի փողոց Ա. Օրինակյանի առանձնատուն",
        "Նոր Նորք 9-րդ զանգ. Ա. Օրինակյանի ընտանիք",
    ],
)
def test_a_place_left_by_a_note_on_one_home_is_partial(text: str) -> None:
    """LUY-027's second review: the note names one home, not the whole street or block."""
    (place,) = slot(text).places
    assert (place.houses.ranges, place.partial) == ((), True)


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        ("Կորի փողոց 12 և «Ա. Օրինակյան» ԱՁ", "Կորի փողոց 12 և […]"),  # a note the parser found
        ("«Ա. Օրինակյան» ԱՁ և Կորի փողոց ա ա ա", "[…] և Կորի փողոց ա ա ա"),  # one it could not
        ("Կորի փողոց 12 (սեփականատեր՝ «Ա. Օրինակյան»)", "Կորի փողոց 12 […]"),  # a remark
        # LUY-027's second security review.
        ("Կորի փողոց 12, Ա. Օրինակյանի, Բ. Օրինակյանի ընտանիքներ", "Կորի փողոց 12, […], […]"),
        ("Կորի փողոց 12 (սեփականատեր՝ Ա. Օրինակյան, Բ. Օրինակյան) ա ա", "Կորի փողոց 12 […] ա ա"),
        ("Կորի փողոց 12 «Ա. Օրինակյան» և «Բ. Օրինակյան» ԱՁ-ներ", "Կորի փողոց 12 […] և […]"),
        ("Կորի փողոց 12 «Ա. Օրինակյան» խանութ", "Կորի փողոց 12 […] խանութ"),
        ("Կորի փողոց 12, «Ա. Օրինակյան», «Բ. Օրինակյան» ԱՁ", "Կորի փողոց 12, […], […]"),
        ("Կորի փողոց 12 Ա.Օրինակյանի ընտանիք", "[…]"),
        ("Կորի փողոց 12, «Արարատ» ՍՊԸ", "Կորի փողոց 12, «Արարատ» ՍՊԸ"),  # a company stays
        ("Կորի փողոց 12, Գրողների փողոց 1", "Կորի փողոց 12, Գրողների փողոց 1"),
        # LUY-028's reviews: a slot's lines joined by line breaks (an outage's raw text).
        ("10:00–13:00\nԱրամ Օրինակյան, Բ. Օրինակյանի ընտանիքներ", "10:00–13:00\n[…], […]"),
        ("10:00–13:00\n«Ա. Օրինակյան»\nԱՁ, Կորի փողոց 12", "10:00–13:00\n[…], Կորի փողոց 12"),
        ("Կորի փողոց 12, Արամ\nՕրինակյանի ընտանիք", "Կորի փողոց 12, […]\n[…]"),
    ],
)
def test_people_mask_replaces_notes_and_pieces_naming_people(text: str, masked: str) -> None:
    mask = planned.people_mask(["«Ա. Օրինակյան» ԱՁ", ""])
    assert mask(text) == masked
    assert mask(text) is mask(text)  # each text once


@pytest.mark.parametrize(
    "text",
    [
        "Կորի փողոց 12 Օրինակյան-Գուրզադյան ընտանիքներ",
        "Կորի փողոց 12, Ա. Օրինակյան-Գուրզադյանի տունը",
        "Դավիթաշեն Ա. Օրինակյանի, Բ. Օրինակյանի ընտանիքներ",
        "Շերամի փ. 1, 3 փողոցներ Ա. Օրինակյանի, Բ. Օրինակյանի ընտանիքներ",
    ],
)
def test_a_raw_text_keeps_no_name_of_a_note(text: str) -> None:
    """Security audit of LUY-137: a double surname was left beside its masked note."""
    assert "Օրինակյան" not in planned.people_mask(slot(text).people)(text)


# --- Old formats --------------------------------------------------------------------------------
def test_words_conditional_comments_are_skipped() -> None:
    """2020-02-26: 845 KB, 99 % Word's conditional comments."""
    assert len((FOLDER / "2020-02-26-hy.html").read_bytes()) > 800_000
    (day,) = fixture("2020-02-26-hy.html").days
    assert day.slots[0].places[0].street == "Արշակունյաց պող."


def test_private_use_quotes_are_quotes() -> None:
    """2024-12-13 writes «Երևան Սիթի» with U+F6B6 and U+F6B7."""
    notes = [n for d in fixture("2024-12-13-hy.html").days for s in d.slots for n in s.notes]
    assert "«Երևան Սիթի» սուպերմարկետ" in notes


def test_an_empty_announcement_has_no_day() -> None:
    """2020-10-30's Russian page served an empty span: the same in every language."""
    html = (FOLDER / "2020-10-30-ru.html").read_bytes().decode("utf-8")
    assert parse_planned(html, Language.HY, now=NOW) == PlannedAnnouncement(Language.HY, (), ())


def test_a_line_before_any_region_is_unread_when_the_lead_names_no_city() -> None:
    lead = "«ՀԷՑ» ընկերությունը տեղեկացնում է, որ դեկտեմբերի 21-ին կդադարեցվի …`"
    announcement = read("10:00–13:00 Կորի փողոց 12", "Կորի փողոց 14", lead=lead)
    assert announcement.unread == ("10:00–13:00 Կորի փողոց 12", "Կորի փողոց 14")


def test_a_lead_that_names_yerevan_is_its_region() -> None:
    """2020-06-18: «… հունիսի 18-ին Երևանում … կդադարեցվի …`», then times."""
    first = fixture("2020-06-18-hy.html").days[0].slots[0]
    assert first.region == Region(RegionKind.CITY, "Երևան")


# --- The page -----------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("html", "message"),
    [
        ("<p>nothing</p>", "the page has no planned announcement"),
        (f'<span id="{SPAN_ID}"></span><span id="{SPAN_ID}"></span>', "2 planned announcements"),
        (f'<span id="{SPAN_ID}_x"></span>', "the page has no planned announcement"),
        (f'<span id="{SPAN_ID}"><p>cut', "cut off"),
        (f'<span id="{SPAN_ID}"><!-- </span>', "cut off"),
    ],
)
def test_a_page_without_one_whole_announcement_is_refused(html: str, message: str) -> None:
    with pytest.raises(ParseError, match=message):
        parse_planned(html, Language.HY, now=NOW)


def test_only_the_span_is_read() -> None:
    html = (
        f'<span id="{SPAN_ID}"><p>{LEAD}</p><span><p>{DISTRICT}</p></span>'
        "<!-- </span> --><p>10:00–13:00 Կորի փողոց 12</p><script>10:00–13:00 Ա փողոց</script>"
        "</span><p>11:00–13:00 Գրողների փողոց 1</p>"
    )
    (day,) = parse_planned(html, Language.HY, now=NOW).days
    assert [p.street for s in day.slots for p in s.places] == ["Կորի փողոց"]


def test_an_announcement_too_large_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(planned, "TEXT_LENGTH", 100)
    with pytest.raises(ParseError, match="too large"):
        read(DISTRICT, "10:00–13:00 Կորի փողոց 12")
    monkeypatch.setattr(planned, "ANNOUNCEMENT_LENGTH", 100)
    with pytest.raises(ParseError, match="cut off or too large"):
        read(DISTRICT, "<!--" + "x" * 200 + "-->")


def test_a_page_of_too_many_places_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(planned, "MAX_PLACES", 2)
    with pytest.raises(ParseError, match="too many places"):
        read(DISTRICT, "10:00–13:00 Կորի փողոց 12, Գրողների փողոց 1", "11:00–13:00 Ա փողոց 1")


def test_a_page_of_too_many_houses_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """LUY-152's security audit: 5 000 places of 60 streets an item with 390 houses each made
    333 000 targets. A slot's rows count for each of its spans: every one is an outage."""
    monkeypatch.setattr(planned, "MAX_ROWS", 6)
    item = "Նոր Արեշի 1-2-րդ փողոցներ 5, 7, 9"
    assert len(read(DISTRICT, f"10:00–13:00 {item}").days) == 1
    with pytest.raises(ParseError, match="too many houses"):
        read(DISTRICT, f"10:00–13:00, 14:00–16:00 {item}")
    with pytest.raises(ParseError, match="too many houses"):
        read(DISTRICT, f"10:00–13:00 {item}", "14:00–16:00 Կորի փողոց 12")


def test_only_the_armenian_page_is_read() -> None:
    with pytest.raises(ValueError, match="not read"):
        parse_planned(page(), Language.RU, now=NOW)


def test_a_list_item_too_long_is_unread() -> None:
    found = slot("Կորի փողոց " + "1 " * 1500)
    assert found.places == ()
    assert len(found.unread) == 1


def test_an_item_of_too_many_streets_is_unread() -> None:
    found = slot("Ա " + ", ".join(f"{n}-{n + 29}" for n in range(1, 120, 30)) + " փողոցներ")
    assert (found.places, len(found.unread)) == ((), 1)


def test_unread_lines_and_leads_are_cut_to_a_line() -> None:
    """Security audit of LUY-026: an `UnparsedLine` refuses a longer text."""
    long = "Ա" * 5000
    announcement = read(DISTRICT, "10:00–13:00 Կորի փողոց 12", lead=LEAD + long)
    assert len(announcement.days[0].lead) == LINE_LENGTH
    announcement = read(DISTRICT, f"(10:00–13:00) {long}")
    assert [len(line) for line in announcement.unread] == [LINE_LENGTH]


# Ranges of streets with one long houses text (security audit of LUY-026).
RANGES_ITEM = ("ա " + "1-31, " * 99 + "1-31 փողոցներ " + " ".join(map(str, range(200))))[:1_999]


@pytest.mark.timed
@pytest.mark.parametrize(
    "body",
    [
        "<p></p>" * 40_000,  # siblings: BeautifulSoup's inserts were quadratic here
        "<u>" * 40_000 + "x",  # unclosed, nested
        "<span>" * 20_000 + "</span>" * 20_000,
        "<p>" + "Ա գյուղի " * 30_000 + "</p>",  # settlements in settlements
        "<p>10:00–13:00 " + ("Ա փ. 1, " * 6 + "<br>") * 2_500 + "</p>",
        "<p>10:00–13:00 " + "«Ա», " * 40_000 + "</p>",  # more quotes than stand-ins
        "<p>10:00–13:00 " + ("Ա " + "1, " * 300 + "փողոցներ, ") * 120 + "</p>",
        "<p>10:00–13:00 " + "Ա, " * 50_000 + "</p>",  # names waiting for a type word
        # Security audit of LUY-026: one houses text for thousands of streets, ranges of
        # streets, a long area read again for every item, «և» runs, a list before «մուտք».
        "<p>10:00–13:00 "
        + "ա, " * 4_000
        + "ա փողոցների "
        + "".join(f"{i}," for i in range(1, 500))[:1_960]
        + "</p>",
        "<p>10:00–13:00 "
        + ", ".join([RANGES_ITEM] * 100)
        + "</p>",
        "<p>10:00–13:00 " + "\ufdfa" * 1_990 + "՝ ա փ. 1, " + "ա փ. 1, " * 4_000 + "</p>",
        "<p>10:00–13:00 " + ", ".join(["և " * 990 + "x հարակից"] * 140) + "</p>",
        "<p>10:00–13:00 "
        + ", ".join([("ա փ. 1 " + " ".join(f"{i} և" for i in range(2, 400)))[:1_990]] * 148)
        + "</p>",
        "<p>10:00–13:00 " + "ա՝" * 990 + " x, " + "ա փ. 1, " * 4_000 + "</p>",
        "<p>10:00–13:00 " + ", ".join(["Կորի փողոց 1 " + "Աբ 2 " * 330] * 140) + "</p>",
        # Second pass: an area of U+FDFA (18 characters each in NFKC) ranked for every item, a
        # long piece read word by word, a lookahead backtracking over a run of digits.
        "<p>10:00–13:00 Աբ "
        + " ".join(["\ufdfa" * 25] * 75)
        + "՝ Աբ փ. 1, "
        + "ամառանոց, " * 4_900
        + "</p>",
        "<p>10:00–13:00 Աբ փ. 1, 1 " + ("\ufdfa" * 25 + " ") * 11_000 + "</p>",
        "<p>10:00–13:00 " + ", ".join(["Աբ փ. 1 և թիվ " + "1" * 41 + "ա" * 1_900] * 150) + "</p>",
        # LUY-137: feeders with a name after each, remarks never closed, a list of buildings
        # that names none, a street and its series again and again.
        "<p>10:00–13:00 " + ", ".join(["ՆՈՒՇ բջ 1 Աբ " * 150] * 150) + "</p>",
        "<p>10:00–13:00 " + ", ".join(["ՆՈՒՇ բջ " + "1, " * 600 + "ա"] * 150) + "</p>",
        "<p>10:00–13:00 " + ", ".join(["Աբ փ. 1 " + "(" * 1_900] * 150) + "</p>",
        "<p>10:00–13:00 Աբ՝ " + "1-ին և 2-րդ, " * 20_000 + "</p>",
        "<p>10:00–13:00 "
        + ", ".join(["Աբ 2 փողոց" + ", 4, 5 փողոցներ, 2 փողոց" * 80] * 150)
        + "</p>",
        # Security audit of LUY-137: a street's own numbers with a long tail each, a long name
        # for thousands of numbers, a run of digits read again from every one of them.
        "<p>10:00–13:00 "
        + ", ".join(f"Աբ փ. {'1-31, ' * 165}1-31 փողոցներ {'ա ' * 470}{i}" for i in range(75))
        + "</p>",
        "<p>10:00–13:00 "
        + ", ".join(f"Աբ փ. 1-31 փողոցներ {i} " + "ա " * 930 for i in range(75))
        + "</p>",
        "<p>10:00–13:00 "
        + ", ".join("աբ " * 320 + "1-31, " * 165 + f"1-31 փողոցներ {i}" for i in range(75))
        + "</p>",
        "<p>10:00–13:00 " + ", ".join(["5" * 1_900 + " «Ա» փողոց"] * 100) + "</p>",
        # Security audit of LUY-152: lanes after a list of streets, again and again.
        "<p>10:00–13:00 "
        + ", ".join(["ա 1-6-րդ փողոցներ" + ", 1-31-րդ,1-31-րդ նրբանցքներ" * 69] * 149)
        + "</p>",
    ],
    ids=["siblings", "nested", "spans", "settlements", "ways", "quotes", "numbers", "bare",
         "fan-out", "ranges", "area", "and", "parts", "areas", "segments", "area-rank",
         "long-piece", "lookahead", "feeders", "cells", "remarks", "ordinals", "series",
         "own-numbers", "own-ranges", "long-name", "digits", "lanes"],
)  # fmt: skip
def test_a_hostile_announcement_is_read_quickly(body: str) -> None:
    html = f'<span id="{SPAN_ID}"><p>{LEAD}</p><p>{DISTRICT}</p>{body}</span>'
    started = perf_counter()
    with contextlib.suppress(ParseError):  # «too many places»: refused, as quickly
        parse_planned(html, Language.HY, now=NOW)
    assert perf_counter() - started < 3


@pytest.mark.parametrize(
    "item",
    ["բժան." * 399, "Աբ փ. 1՝" * 248, "ՆՈՒՇ բջ 1 Աբ " * 150,
     "բջ." * 397 + " 5" * 397,  # what stands around a feeder must not make another one
     "Աբ 2 փողոց" + ", 4, 5 փողոցներ, 2 փողոց" * 80],
)  # fmt: skip
def test_notes_and_places_in_one_item_need_no_recursion(item: str) -> None:
    """Security audit of LUY-026: a recursion per subscribers' note or Armenian comma nested
    400 frames on one item; loops now."""
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(200)
    try:
        slot(item)
    finally:
        sys.setrecursionlimit(limit)


@pytest.mark.parametrize(
    "inside",
    [
        '<script>var s = "<span>";</script>',
        '<p title="<span>">x</p>',
        "<!-->",
        '<span title="' + "x" * 2_100 + '">a</span>',
        '<p title="</span>">x</p>',
    ],
)
def test_the_span_ends_where_html_ends_it(inside: str) -> None:
    """Security audit of LUY-026: counting tags by pattern read text after the span, or dropped
    the span's own lines; the parser follows HTML for scripts, attributes and comments."""
    html = (
        f'<span id="{SPAN_ID}"><p>{LEAD}</p><p>{DISTRICT}</p>{inside}'
        "<p>10:00–13:00 Կորի փողոց 12</p></span><p>11:00–13:00 Գրողների փողոց 1</p>"
    )
    (day,) = parse_planned(html, Language.HY, now=NOW).days
    assert [p.street for s in day.slots for p in s.places] == ["Կորի փողոց"]


def test_a_span_left_open_is_refused() -> None:
    """«<span/>» opens a span in HTML: the announcement's end is never found."""
    with pytest.raises(ParseError, match="cut off"):
        parse_planned(f'<span id="{SPAN_ID}"><p>{LEAD}</p><span/></span><p>x</p>', Language.HY,
                      now=NOW)  # fmt: skip


@pytest.mark.parametrize(
    ("text", "area"),
    [
        ("«Նոր» թաղ.՝ Կորի փ. 1", ("Նոր թաղ.",)),
        ("Ավան (հին)՝ Կորի փ. 1", ("Ավան",)),
    ],
)
def test_no_stand_in_reaches_an_area(text: str, area: tuple[str, ...]) -> None:
    """Security audit of LUY-026: areas kept the private-use stand-ins of quotes and remarks."""
    assert [p.area for p in slot(text).places] == [area]


# --- LUY-137: items the parser took for streets ------------------------------------------------
@pytest.mark.parametrize(
    ("text", "expected", "notes"),
    [
        # An underpass, a printing house, a feeder of ENA's: notes.
        ("ստորգետնյա անցումներ", [], ["ստորգետնյա անցումներ"]),
        ("Կիևյան ստորգետնյա անցում", [], ["Կիևյան ստորգետնյա անցում"]),
        ("Հին և Նոր Նորքերի անցում 5",  # a passage that is a street stays one
         [((), "Հին և Նոր Նորքերի անցում", ["5"], False)], []),
        ("Գունավոր տպարանի տարածք", [], ["Գունավոր տպարանի տարածք"]),
        ("Տպագրիչների փողոց 5", [((), "Տպագրիչների փողոց", ["5"], False)], []),
        ("ՆՈՒՇ բջ 14", [], ["ՆՈՒՇ բջ 14"]),
        ("ՆՈՒՇ բջ 6 Նոր Խարբերդ (այգեգործական տարածք)",
         [((), "Նոր Խարբերդ", [], True)], ["ՆՈՒՇ բջ 6"]),
        ("Կորի փողոց 12, ՆՈՒՇ բջ. 6, 14, Գրողների փողոց 1",
         [((), "Կորի փողոց", ["12"], False), ((), "Գրողների փողոց", ["1"], False)],
         ["ՆՈՒՇ բջ. 6, 14"]),
        ("Սարի Թաղ՝ ՆՈՒՇ բջ 14, 7-8 փողոցներ",  # streets after a feeder are no cells of it
         [(("Սարի Թաղ",), "Սարի Թաղ 7 փողոց", [], False),
          (("Սարի Թաղ",), "Սարի Թաղ 8 փողոց", [], False)], ["ՆՈՒՇ բջ 14"]),
        # A building of a block, named by its order; the remark ENA never closed goes.
        ("Նոր Նորք 7-րդ զանգ.՝ 2-րդ շենք (մուտքի վերանորոգում/ և Հ.Ավետիսյան փ. 38 շենք",
         [((), "Նոր Նորք 7-րդ զանգ.", ["2"], False),
          (("Նոր Նորք 7-րդ զանգ.",), "Հ.Ավետիսյան փ.", ["38"], False)], []),
        ("Նոր Նորք 7-րդ զանգ.՝ 1-ին և 2-րդ շենքեր մասնակի",
         [((), "Նոր Նորք 7-րդ զանգ.", ["1", "2"], True)], []),
        # The 2nd turnaround street of the 8th block (the city's register), not a remark.
        ("Նոր-Նորքի 8-րդ զանգ.՝ 2-րդ շրջադարձային 2 շենք",
         [(("Նոր-Նորքի 8-րդ զանգ.",), "2-րդ շրջադարձային", ["2"], False)], []),
        # The name of numbered streets with the first one's number left out.
        ("Նոր Արեշ փ. 1-62; 1փ. 6-15; 4փ. 1-59 սեփական տներ",
         [((), "Նոր Արեշ փ.", ["1-62"], True), ((), "Նոր Արեշ 1 փ.", ["6-15"], False),
          ((), "Նոր Արեշ 4 փ.", ["1-59"], False)], []),
        # Names joined by a dash stay one here: the resolver knows the directory.
        ("Բագրևանդ-Մոլդովական փողոցներին հարող սեփական տներ",
         [((), "Բագրևանդ-Մոլդովական փողոց", [], True)], []),
        # Numbers between a street's type word and a plural of the same word: its ways.
        ("Շերամի փ. 1, 3 փողոցներ",
         [((), "Շերամի փ.", ["1 փողոց"], False), ((), "Շերամի փ.", ["3 փողոց"], False)], []),
        # A comma for the area's mark.
        ("Դավիթաշեն, 2-րդ թաղամաս, 13, Դավիթաշեն 4-րդ թաղամաս, 4 և 15 շենքեր",
         [((), "Դավիթաշեն 2-րդ թաղամաս", ["13"], False),
          ((), "Դավիթաշեն 4-րդ թաղամաս", ["4", "15"], False)], []),
        ("Դավիթաշեն մասնակի, 2-րդ թաղամաս 13",  # a place of its own
         [((), "Դավիթաշեն", [], True), ((), "2-րդ թաղամաս", ["13"], False)], []),
        ("Ավան, Իսահակյան թաղամաս 3",
         [((), "Ավան", [], True), ((), "Իսահակյան թաղամաս", ["3"], False)], []),
        # Found on the way: the street before a list of its series was lost, and its houses
        # became streets (25 of them here).
        ("Վարդաշեն 2 փողոց, 4, 5 փողոցները",
         [((), f"Վարդաշեն {n} փողոց", [], False) for n in (2, 4, 5)], []),
        ("Վարդաշեն 2 փողոց 11-35, 4, 5 փողոցները",
         [((), "Վարդաշեն 2 փողոց", ["11-35"], False), ((), "Վարդաշեն 4 փողոց", [], False),
          ((), "Վարդաշեն 5 փողոց", [], False)], []),
        # Review: numbers alone there may be houses, with a slip of the pen after them.
        ("Նոր Արեշ 7 փողոց 1, 3 փողոցներ",
         [((), "Նոր Արեշ 7 փողոց", ["1", "3"], True), ((), "Նոր Արեշ 1 փողոց", [], True),
          ((), "Նոր Արեշ 3 փողոց", [], True)], []),
        # Review: a name before a numbered block is its own place, unless it has such blocks.
        ("Խանջյան, 16 թաղամաս 23, 24 շենքեր",
         [((), "Խանջյան", [], True), ((), "16 թաղամաս", ["23", "24"], False)], []),
        ("Դավիթաշեն, 16 թաղամաս 23",
         [((), "Դավիթաշեն", [], True), ((), "16 թաղամաս", ["23"], False)], []),
        # Review: private houses of the 5th street are no building of the block.
        ("Նոր Արեշ՝ 5-րդ սեփական տներ", [(("Նոր Արեշ",), "5-րդ", [], True)], []),
        # Review: a name after the block's building, a comma left out.
        ("Նոր Նորք 7-րդ զանգ.՝ 2-րդ շենք Արամ Օրինակյան",
         [((), "Նոր Նորք 7-րդ զանգ.", ["2"], False)], ["Արամ Օրինակյան"]),
        ("Նոր Նորք 7-րդ զանգ.՝ 2-րդ շենք Գայի պող. 5",
         [((), "Նոր Նորք 7-րդ զանգ.", ["2"], False),
          (("Նոր Նորք 7-րդ զանգ.",), "Գայի պող.", ["5"], False)], []),
        # Review: what follows a feeder's number is no cell when a word closes it.
        ("Սարի Թաղ՝ ՆՈՒՇ բջ 14, 7, 8 փողոցներ",
         [(("Սարի Թաղ",), "Սարի Թաղ 7 փողոց", [], False),
          (("Սարի Թաղ",), "Սարի Թաղ 8 փողոց", [], False)], ["ՆՈՒՇ բջ 14"]),
        ("Կորի փ. ՆՈՒՇ բջ 14, 5, 7 շենքեր", [((), "Կորի փ.", ["5", "7"], False)], ["ՆՈՒՇ բջ 14"]),
        ("Կորի փողոց 12 ՆՈՒՇ բջ 6 մասնակի", [((), "Կորի փողոց", ["12"], True)], ["ՆՈՒՇ բջ 6"]),
        ("Կորի փողոց բացառությամբ ՆՈՒՇ բջ 6 Գրողների փողոց 5",
         [((), "Կորի փողոց", [], True)], ["բացառությամբ ՆՈՒՇ բջ 6 Գրողների փողոց 5"]),
        # Review: a remark that never closes is one all the same.
        ("Կորի փողոց (սեփական տներ", [((), "Կորի փողոց", [], True)], []),
        ("Ստորգետնյա անցումներ", [], ["Ստորգետնյա անցումներ"]),
    ],
)  # fmt: skip
def test_notes_and_lists_the_parser_took_for_streets(
    text: str, expected: list[Place], notes: list[str]
) -> None:
    assert places(text) == expected
    assert list(slot(text).notes) == notes


def test_the_numbered_blocks_are_the_directorys() -> None:
    """LUY-137: a block's number after «Դավիթաշեն,» is Davtashen's; the 15th to 17th blocks have
    no name before the number, so «Խանջյան, 16 թաղամաս» is a street and a block."""
    file = Path(planned.__file__).parents[2] / "addresses" / "data" / "yerevan_streets.json"
    entries = json.loads(file.read_text(encoding="utf-8"))["streets"].values()
    highest: dict[str, int] = {}
    for name in (name for e in entries for name in (e["name_hy"], *e.get("aliases_hy", ()))):
        key = street_key(name)
        *words, number = key.key.split()
        if key.type is StreetType.BLOCK and number.isdigit() and len(" ".join(words)) > 3:
            highest[" ".join(words)] = max(highest.get(" ".join(words), 0), int(number))
    assert highest.pop("հյուսիս արևմտյան գ", 0) in {0, 3}  # a letter's block, never written so
    assert {k: v for k, v in highest.items() if "գ" not in k.split()} == planned._NUMBERED_BLOCKS


# --- Review of LUY-026: each finding, from the fixture's own line or a made-up one -----------
MARZ = "Արարատի մարզում՝"
FOUND_IN_REVIEW: list[tuple[str, str, list[Place]]] = [
    # An item that opens with a number is no house of the street before it.
    (MARZ, "Վեդի քաղաք` Կասյան, Գայի, 26 Կոմիսարների, Սայաթ-Նովայի փողոցներ մասնակի",
     [(("Վեդի քաղաք",), f"{name} փողոց", [], True)
      for name in ("Կասյան", "Գայի", "26 Կոմիսարների", "Սայաթ-Նովայի")]),
    (DISTRICT, "Կորի փողոց 12, 15-րդ թաղամաս 3",
     [((), "Կորի փողոց", ["12"], False), ((), "15-րդ թաղամաս", ["3"], False)]),
    (DISTRICT, "Նար-Դոսի փողոց 132–150 առանձնատներ, 26 Կոմիսարների փողոց",
     [((), "Նար-Դոսի փողոց", ["132–150"], False), ((), "26 Կոմիսարների փողոց", [], False)]),
    (DISTRICT, "Կորի փողոց 12, 2-րդ ամառանոցային թաղամաս",
     [((), "Կորի փողոց", ["12"], False), ((), "2-րդ ամառանոցային թաղամաս", [], False)]),
    (MARZ, "Արծվանիստ գյուղ՝ Կենտրոնական փողոցն ամբողջությամբ, 3-րդ փողոց մասնակի",
     [(("Արծվանիստ գյուղ",), "Կենտրոնական փողոց", [], False),
      (("Արծվանիստ գյուղ",), "Արծվանիստ 3-րդ փողոց", [], True)]),
    (MARZ, "Գյումրի քաղաք՝ Բորյան, Կրիտյան փողոցներ, թիվ 204 և 206 տնակային ավաններ",
     [(("Գյումրի քաղաք",), "Բորյան փողոց", [], False),
      (("Գյումրի քաղաք",), "Կրիտյան փողոց", [], False),
      (("Գյումրի քաղաք",), "", [], True)]),
    (DISTRICT, "Կոմիտասի պող. 45/1-49, 54-56Ա շեքներ",
     [((), "Կոմիտասի պող.", ["45/1-49", "54-56Ա շեքներ"], False)]),
    (DISTRICT, "Բաղրամյան պող. 1-ին փակուղի 1/3, 5 շենքեր և 1-ին փակուղի 1-7",
     [((), "Բաղրամյան պող.", ["1-ին փակուղի", "1/3", "5"], False),
      ((), "Բաղրամյան պող. 1-ին փակուղի", ["1-7"], False)]),
    # A note decides only its own part of the item.
    (DISTRICT, "Կորի փողոց 12 և «Էկոպլանտ» ՍՊԸ", [((), "Կորի փողոց", ["12"], False)]),
    (DISTRICT, "Կորի փողոց 12 և թիվ 5 դպրոց", [((), "Կորի փողոց", ["12"], False)]),
    (DISTRICT, "Կորի փողոց 12 շենք և հարակից ոչ բնակիչ-բաժանորդներ Գրողների փողոց 1",
     [((), "Կորի փողոց", ["12"], False), ((), "Գրողների փողոց", ["1"], False)]),
    (DISTRICT, "Կորի փողոց 12 շենք և կից տարածք և Գրողների փողոց 1",
     [((), "Կորի փողոց", ["12"], False), ((), "Գրողների փողոց", ["1"], False)]),
    (MARZ, "Նոր Կյանք գյուղ և դպրոց", [(("Նոր Կյանք գյուղ",), "", [], False)]),
    (MARZ, "Լեռնահովիտ, Մեդովկա, Կլուգլայա-Շիշկա գյուղեր և անասնաբուժակայան",
     [((f"{name} գյուղ",), "", [], False)
      for name in ("Լեռնահովիտ", "Մեդովկա", "Կլուգլայա-Շիշկա")]),
    (MARZ, "Քասախ գյուղ մասնակի և հարակից ոչ բնակիչ-բաժանորդներ և Զովունի համայնք՝ 34, 35 "
           "փողոցների բաժանորդներ, Պարույր Սևակի փողոց",
     [(("Քասախ գյուղ",), "", [], True),
      (("Զովունի համայնք",), "Զովունի 34 փողոց", [], False),
      (("Զովունի համայնք",), "Զովունի 35 փողոց", [], False),
      (("Զովունի համայնք",), "Պարույր Սևակի փողոց", [], False)]),
    # «Կենտրոն» with a number is a block, not an institution.
    (MARZ, "Սպիտակ քաղաք՝ Կենտրոն թաղամաս", [(("Սպիտակ քաղաք",), "Կենտրոն թաղամաս", [], False)]),
    # An Armenian comma after a house: the street and a note, no area.
    (DISTRICT, "Կորի փողոց 47՝ «Յուքոմ» ՓԲԸ, Գրողների փողոց 1",
     [((), "Կորի փողոց", ["47"], False), ((), "Գրողների փողոց", ["1"], False)]),
    # A street in a block.
    (MARZ, "Գյումրի քաղաք՝ Անի թաղամաս Մ. Ավետիսյան փ. 3, 5",
     [(("Գյումրի քաղաք", "Անի թաղամաս"), "Մ. Ավետիսյան փ.", ["3", "5"], False)]),
    (DISTRICT, "Նոր Նորքի 1-ին զանգ. Նանսենի փ. 2, 4",
     [(("Նոր Նորքի 1-ին զանգ.",), "Նանսենի փ.", ["2", "4"], False)]),
    # «Except»: the town partly, the exceptions a note, what follows a place again.
    (MARZ, "Արթիկ քաղաք` բացառությամբ Շահումյան, Բաղրամյան փողոցներ), Անկախության հրապարակ",
     [(("Արթիկ քաղաք",), "", [], True), (("Արթիկ քաղաք",), "Անկախության հրապարակ", [], False)]),
    # Lowercase words: no streets.
    (DISTRICT, "Կորի փողոց 12, ավտոսերվիս, խանութներ", [((), "Կորի փողոց", ["12"], False)]),
    (MARZ, "Ջրվեժ գյուղի ամառանոցներ", [(("Ջրվեժ գյուղ",), "", [], True)]),
    (MARZ, "Դիլիջան քաղաքի Ներքին Գոշ և Հովք գյուղեր",
     [(("Դիլիջան քաղաք", "Ներքին Գոշ գյուղ"), "", [], False), (("Հովք գյուղ",), "", [], False)]),
    # A comma ENA left out before a name; a name without a type word there is a note.
    (DISTRICT, "Աղայան փ. 9 շենք Այգեստան 2, 9 փողոցների սեփական տներ",
     [((), "Աղայան փ.", ["9"], False), ((), "Այգեստան 2 փողոց", [], True),
      ((), "Այգեստան 9 փողոց", [], True)]),
    (DISTRICT, "Կորի փողոց 12 Սուրբ Աննա եկեղեցի", [((), "Կորի փողոց", ["12"], False)]),
    (DISTRICT, "Կոմիտասի պող. 5 Երևան Մոլ", [((), "Կոմիտասի պող.", ["5"], False)]),
    # One name of two people or places is not split at «և».
    (DISTRICT, "Գրիգոր և Սարգիս Գուրզադյանների փողոց 5",
     [((), "Գրիգոր և Սարգիս Գուրզադյանների փողոց", ["5"], False)]),
    (DISTRICT, "Հին և Նոր Նորքերի անցում 5", [((), "Հին և Նոր Նորքերի անցում", ["5"], False)]),
    # An unquoted person's house is no street.
    (DISTRICT, "Կորի փողոց 12, Ա. Օրինակյանի առանձնատուն", [((), "Կորի փողոց", ["12"], False)]),
    # Houses with a number that cannot be read: the street partly (and the text for review).
    (DISTRICT, "Տիգրան Մեծի պող. 53 շենքի 2-րդ փակ. 6-8 սեփական տները",
     [((), "Տիգրան Մեծի պող.", [], True)]),
    # LUY-027's review: a street and its house before a quoted company, a comma left out.
    (DISTRICT, "Կորի փողոց 12 «Յուքոմ» ՓԲԸ", [((), "Կորի փողոց", ["12"], False)]),
    (DISTRICT, "Կորի փողոց 12 «Ա. Օրինակյան» խանութ", [((), "Կորի փողոց", ["12"], False)]),
    # «եւ» in one name of two people stays as written.
    (DISTRICT, "Գրիգոր եւ Սարգիս Գուրզադյանների փողոց 5",
     [((), "Գրիգոր եւ Սարգիս Գուրզադյանների փողոց", ["5"], False)]),
    # LUY-030: a lane after a way that is a street is that street's: the last one was a lane of
    # Նորագավիթ, which its 2nd street's lane took for sure (2025-04-02).
    (DISTRICT, "Նորագավիթ՝ 1, 12 փողոցներ, 9-րդ փող. 1-ին նրբանցք, 2-րդ նրբանցքի առանձնատներ",
     [(("Նորագավիթ",), "Նորագավիթ 1 փողոց", [], True),
      (("Նորագավիթ",), "Նորագավիթ 12 փողոց", [], True),
      (("Նորագավիթ",), "Նորագավիթ 9-րդ փող.", ["1-ին նրբանցք"], True),
      (("Նորագավիթ",), "Նորագավիթ 9-րդ փող. 2-րդ նրբանցքի", [], True)]),
    (DISTRICT, "Արեշ 4փ. 5; 15փ. 1-34; 2-րդ նրբ. 3; 3-րդ նրբ. 7; 17փ. 9",
     [((), "Արեշ 4 փ.", ["5"], False), ((), "Արեշ 15 փ.", ["1-34"], False),
      ((), "Արեշ 15 փ. 2-րդ նրբ.", ["3"], False), ((), "Արեշ 15 փ. 3-րդ նրբ.", ["7"], False),
      ((), "Արեշ 17 փ.", ["9"], False)]),
    # LUY-150's review: a lane after several streets is possibly each one's; it took the area's
    # name, «Հաղթանակի 1-ին նրբանցք», which surely means a lane of the 1st street.
    (DISTRICT, "Հաղթանակի 3, 18 փողոցներ, 1-ին նրբանցք 5",
     [((), "Հաղթանակի 3 փողոց", [], False), ((), "Հաղթանակի 18 փողոց", [], False),
      ((), "Հաղթանակի 3 փողոց 1-ին նրբանցք", ["5"], True),
      ((), "Հաղթանակի 18 փողոց 1-ին նրբանցք", ["5"], True)]),
    # Its review: a block's numbered street is a street too, and takes its lanes.
    (DISTRICT, "Նորագավիթ թաղ. 9 փողոց 5, 2-րդ նրբ. 3",
     [((), "Նորագավիթ թաղ. 9 փողոց", ["5"], False),
      ((), "Նորագավիթ թաղ. 9 փողոց 2-րդ նրբ.", ["3"], False)]),
    (DISTRICT, "Սիլիկյան թաղ. 5 փողոց 1-10, 2-րդ նրբ. 3",
     [((), "Սիլիկյան թաղ. 5 փողոց", ["1-10"], False),
      ((), "Սիլիկյան թաղ. 5 փողոց 2-րդ նրբ.", ["3"], False)]),
]  # fmt: skip


@pytest.mark.parametrize(("region", "text", "expected"), FOUND_IN_REVIEW)
def test_found_in_review(region: str, text: str, expected: list[Place]) -> None:
    assert places(text, region=region) == expected


def test_unreadable_houses_with_a_number_are_kept_for_review() -> None:
    """With the place they belong to, which stays: the whole street, partially (LUY-027 files
    the text as `UNREADABLE_HOUSES`)."""
    found = slot("Տիգրան Մեծի պող. 53 շենքի 2-րդ փակ. 6-8 սեփական տները")
    assert found.unread == ()
    (place,) = found.places
    assert (place.street, place.houses, place.partial) == ("Տիգրան Մեծի պող.", Houses(), True)
    assert place.review == "53 շենքի 2-րդ փակ. 6-8 սեփական տները"


def test_a_note_after_subscribers_in_a_fixture_keeps_its_street() -> None:
    """2022-07-21: «… և հարակից ոչ բնակիչ-բաժանորդներ Պռոշյան փ. 20/23» (no comma)."""
    found = [p for d in fixture("2022-07-21-hy.html").days for s in d.slots for p in s.places]
    assert any(p.street == "Պռոշյան փ." and p.houses.ranges[:1] and
               p.houses.ranges[0].house_text == "20/23" for p in found)  # fmt: skip


@pytest.mark.parametrize(
    ("lines", "streets", "unread"),
    [
        # A lead whose day cannot be read closes the day before: nothing lands there.
        ((DISTRICT, "10:00–13:00 Կորի փողոց 12", "«ՀԷՑ» ընկերությունը տեղեկացնում է, որ "
          "22.12.2026թ. … կդադարեցվի …`", DISTRICT, "11:00–12:00 Գրողների փողոց 1"),
         ["Կորի փողոց"],
         ("«ՀԷՑ» ընկերությունը տեղեկացնում է, որ 22.12.2026թ. … կդադարեցվի …`",
          "11:00–12:00 Գրողների փողոց 1")),
        ((DISTRICT, "ժամը 14:00-17:00 Գրողների փողոց 1"), ["Գրողների փողոց"], ()),
        ((DISTRICT, "10:00-ից 13:00 Կորի փողոց 12"), ["Կորի փողոց"], ()),
        ((DISTRICT, "14:00-17:00-ն Գրողների փողոց 1"), ["Գրողների փողոց"], ()),
        ((DISTRICT, "10:00–13:00 Կորի փողոց 12", "(14:00-17:00) Գրողների փողոց 1"),
         ["Կորի փողոց"], ("(14:00-17:00) Գրողների փողոց 1",)),
        ((DISTRICT, "11:00-12:00", "12:30-16:30", "Կորի փողոց 12,"), ["Կորի փողոց"],
         ("11:00-12:00",)),
        ((DISTRICT, "10:00–13:00", "Կորի փողոց 12", "Գրողների փողոց 1"),
         ["Կորի փողոց", "Գրողների փողոց"], ()),
    ],
)  # fmt: skip
def test_no_line_is_lost_or_misfiled(
    lines: tuple[str, ...], streets: list[str], unread: tuple[str, ...]
) -> None:
    announcement = read(*lines)
    assert [p.street for d in announcement.days for s in d.slots for p in s.places] == streets
    assert announcement.unread == unread


# --- Outages (LUY-028) --------------------------------------------------------------------------
def hashes(announcement: PlannedAnnouncement) -> list[str]:
    return list(announcement.by_outage())


def test_a_slot_keeps_the_line_of_its_region() -> None:
    """With the day's lead, enough to read the slot again (LUY-102: the district chooses)."""
    assert slot("Կորի փողոց 12").heading == DISTRICT
    assert slot("Կորի փողոց 12", "Երևան քաղաքում՝").heading == "Երևան քաղաքում՝"
    in_yerevan = LEAD.replace("հետևյալ", "Երևանի հետևյալ")  # the old format: no heading
    ((found,),) = (day.slots for day in read("10:00–13:00 Կորի փողոց 12", lead=in_yerevan).days)
    assert (found.region, found.heading) == (Region(RegionKind.CITY, "Երևան"), "")


def test_an_outage_is_known_by_its_list_without_the_times() -> None:
    """A time ENA moves updates the stored outage; another day, district or list is another."""
    first = read(
        DISTRICT, "10:00–13:00 Կորի փողոց 12", "11:00–12:00 և 12:30–13:30 Գրողների փողոց 1"
    )
    spans = [(o.span.starts_at.hour, o.slot.places[0].street) for o in first.by_outage().values()]
    assert spans == [(6, "Կորի փողոց"), (7, "Գրողների փողոց"), (8, "Գրողների փողոց")]
    moved = read(
        DISTRICT, "09:00-12:00 Կորի  փողոց 12,", "ժամը 11:00–12:30 և 13:00–14:00 Գրողների փողոց 1"
    )
    assert hashes(moved) == hashes(first)
    others = [
        read(DISTRICT, "10:00–13:00 Կորի փողոց 12", lead=LEAD.replace("21-ին", "22-ին")),
        read("Երևանի Արաբկիր վարչական շրջան՝", "10:00–13:00 Կորի փողոց 12"),
        read(DISTRICT, "10:00–13:00 Կորի փողոց 14"),
    ]
    assert len({hashes(found)[0] for found in (first, *others)}) == 4


def test_a_list_repeated_at_the_same_time_is_one_outage_and_at_other_times_two() -> None:
    found = read(
        DISTRICT,
        "10:00–13:00 Կորի փողոց 12",
        "14:00–15:00 Կորի փողոց 12",
        "10:00-13:00 Կորի փողոց 12:",
    )
    assert [o.span.starts_at.hour for o in found.by_outage().values()] == [6, 10]
    # 2022-08-09: four slots repeated at their times in the preliminary section.
    repeated = fixture("2022-08-09-hy.html")
    spans = sum(len(s.spans) for day in repeated.days for s in day.slots)
    assert len(repeated.by_outage()) == spans - 4
    # 2026-10-12: one list of Gegharkunik at two times.
    tsovinar = "Ծովինար գյուղ՝ 5-րդ թաղամաս մասնակի և հարակից ոչ բնակիչ-բաժանորդներ,"
    twice = [o for o in fixture("2026-10-11-hy.html").by_outage().values()
             if o.slot.text.endswith(tsovinar)]  # fmt: skip
    assert [(o.span.starts_at.hour, o.span.starts_at.minute) for o in twice] == [(7, 0), (8, 30)]


def at(hour: int) -> Span:
    start = datetime(2026, 12, 21, hour, tzinfo=UTC)
    return Span(start, start + timedelta(minutes=30))


LIVE, WITHDRAWN, BEGUN = True, False, True


@pytest.mark.parametrize(
    ("spans", "stored", "orders"),
    [
        ([9, 11], {}, [0, 1]),  # nothing stored: as they appear (D-056's keys)
        ([9, 11], {0: (9, LIVE), 1: (11, LIVE)}, [0, 1]),
        ([11], {0: (9, LIVE), 1: (11, LIVE)}, [1]),  # lost a time: the other keeps its outage
        ([9, 11], {0: (11, LIVE)}, [1, 0]),  # gained an earlier time
        ([10], {0: (9, LIVE)}, [0]),  # moved
        ([12, 10], {0: (9, LIVE), 1: (11, LIVE)}, [1, 0]),  # both moved: by start
        ([9, 13], {0: (9, LIVE), 1: (11, LIVE)}, [0, 1]),  # one stays, one moved
        ([9], {0: (9, WITHDRAWN)}, [0]),  # listed again: live again
        ([10], {0: (9, WITHDRAWN)}, [1]),  # a withdrawn outage never moves
        ([9], {0: (9, WITHDRAWN), 1: (9, LIVE)}, [1]),  # a live one first
        ([8, 9, 10], {0: (9, LIVE), 2: (20, WITHDRAWN)}, [1, 0, 3]),  # new: the lowest free
        ([15], {0: (9, LIVE, BEGUN), 1: (14, LIVE)}, [1]),  # a begun outage never moves
        ([15], {0: (9, LIVE, BEGUN)}, [1]),
        ([9], {0: (9, LIVE, BEGUN)}, [0]),  # but keeps its start
    ],
)
def test_a_lists_spans_take_its_stored_outages_by_start(
    spans: list[int],
    stored: dict[int, tuple[int, bool] | tuple[int, bool, bool]],
    orders: list[int],
) -> None:
    """LUY-131: by start, then the live ones left that have not begun, by start, then the
    lowest orders free."""
    found = {nth: StoredSpan(at(hour).starts_at, *flags) for nth, (hour, *flags) in stored.items()}
    assert match_spans([at(hour) for hour in spans], found) == orders


def test_a_stored_list_moves_no_key_of_an_unstored_one() -> None:
    """`by_outage(stored)` gives a list's stored outages' hashes, the others' as before."""
    first = read(DISTRICT, "11:00–12:00 և 12:30–13:30 Կորի փողոց 12", "10:00–13:00 Կորի փողոց 14")
    kori, *_ = first.lists()
    later = read(DISTRICT, "12:30–13:30 Կորի փողոց 12", "10:00–13:00 Կորի փողոց 14")
    half_past = datetime(2026, 12, 21, 8, 30, tzinfo=UTC)  # 12:30 in Yerevan
    stored = {kori: {0: StoredSpan(at(7).starts_at, LIVE), 1: StoredSpan(half_past, LIVE)}}
    assert list(later.by_outage(stored)) == [hashes(first)[1], hashes(first)[2]]
    assert later.by_outage({}) == later.by_outage()


def test_the_day_of_every_unread_time_line_is_kept() -> None:
    """LUY-131: a slot the parser may have lost there must not look withdrawn."""
    day = date(2026, 12, 21)
    assert read(DISTRICT, "(14:00-17:00) Կորի փողոց 3", "10:00–13:00 Կորի փողոց 12").unread_days == (day,)  # fmt: skip  # noqa: E501
    no_list = read(DISTRICT, "11:00-12:00", "12:30-16:30", "Կորի փողոց 12,")
    assert (no_list.unread, no_list.unread_days) == (("11:00-12:00",), (day,))
    undated = read(DISTRICT, "10:00–13:00 Կորի փողոց 12", lead="Տեղեկացնում ենք, որ կդադարեցվի")
    assert undated.unread_days == (None,)  # no day open: every day of the page
    assert read(DISTRICT, "10:00–13:00 Կորի փողոց 12").unread_days == ()


@pytest.mark.timed
def test_a_long_list_is_matched_quickly() -> None:
    """20 000 spans against 20 000 stored outages, half of them withdrawn: two sorts."""
    start = datetime(2026, 12, 21, 6, tzinfo=UTC)
    spans = [Span(start + timedelta(minutes=i), start + timedelta(days=1)) for i in range(20_000)]
    stored = {
        nth: StoredSpan(start + timedelta(minutes=nth * 2), nth % 2 == 0) for nth in range(20_000)
    }
    started = perf_counter()
    orders = match_spans(spans, stored)
    assert perf_counter() - started < 1
    assert len(set(orders)) == len(spans)


@pytest.mark.timed
def test_the_outages_of_a_hostile_announcement_are_keyed_quickly() -> None:
    """One list at 20 000 times, a list of 280 000 characters: linear, no NFKC."""
    region = Region(RegionKind.CITY, "Երևան")
    start = datetime(2026, 12, 21, 6, tzinfo=UTC)
    many = tuple(
        PlannedSlot(region, (Span(start + timedelta(minutes=i), start + timedelta(days=1)),),
                    (), (), (), (), "10:00–13:00 Կորի փողոց 12")
        for i in range(20_000)
    )  # fmt: skip
    long = PlannedSlot(region, many[0].spans, (), (), (), (), "1:00 " + "1:00 1 ,\ufdfa " * 28_000)
    announcement = PlannedAnnouncement(
        Language.HY, (PlannedDay(date(2026, 12, 21), False, LEAD, (*many, long)),), ()
    )
    started = perf_counter()
    assert len(announcement.by_outage()) == 20_001
    assert perf_counter() - started < 3


def test_only_the_armenian_announcement_is_stored() -> None:
    found = read(DISTRICT, "10:00–13:00 Կորի փողոց 12")
    (values,) = outage_values(found, page_url(Language.HY))
    assert values["raw_text"] == f"{LEAD}\n{DISTRICT}\n10:00–13:00 Կորի փողոց 12"
    with pytest.raises(ValueError, match="Armenian"):
        outage_values(found._replace(language=Language.RU), page_url(Language.RU))


def test_a_slot_holds_a_few_spans_at_most() -> None:
    """LUY-028's security review: each span is an outage holding all the slot's targets, lines
    and text; one line of thousands of ranges multiplied them into gigabytes."""
    ranges = [f"{hour:02}:00-{hour:02}:30" for hour in range(8, 8 + MAX_SPANS + 1)]
    ((most,),) = (
        day.slots for day in read(DISTRICT, f"{', '.join(ranges[:-1])} Կորի փողոց 12").days
    )
    assert len(most.spans) == MAX_SPANS
    too_many = read(DISTRICT, f"{', '.join(ranges)} Կորի փողոց 12")
    assert [day.slots for day in too_many.days] == [()]
    assert too_many.unread == (f"{', '.join(ranges)} Կորի փողոց 12",)
    # Ranges on lines of their own, joined by «և» lines.
    lines = [line for pair in zip(ranges, ["և"] * len(ranges), strict=True) for line in pair]
    one_by_one = read(DISTRICT, *lines[:-1], "Կորի փողոց 12")
    assert [day.slots for day in one_by_one.days] == [()]
    assert one_by_one.unread == (*ranges, "Կորի փողոց 12")  # nothing lost


@pytest.mark.timed
def test_a_page_of_too_many_outages_is_refused_quickly() -> None:
    lines = [f"10:00–13:00 Կորի փողոց {i}" for i in range(MAX_OUTAGES + 1)]
    started = perf_counter()
    with pytest.raises(ParseError, match="too many time slots"):
        read(DISTRICT, *lines)
    assert perf_counter() - started < 3
    assert len(read(DISTRICT, *lines[:-1]).by_outage()) == MAX_OUTAGES


@pytest.mark.timed
def test_the_raw_texts_of_many_slots_are_made_quickly() -> None:
    """LUY-028's security review: the lead was masked again for every slot (17 s)."""
    lead = LEAD + " ա," * 600  # a long lead, as many pieces as the mask may cut
    lines = [f"10:00–13:00 «Բանկ {i}» ՓԲԸ" for i in range(MAX_OUTAGES)]
    found = read(DISTRICT, *lines, lead=lead)
    started = perf_counter()
    assert len(outage_values(found, page_url(Language.HY))) == MAX_OUTAGES
    assert perf_counter() - started < 3
