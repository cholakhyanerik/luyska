"""The street matcher (LUY-019): `luyska.addresses.match`."""

import json
from pathlib import Path
from time import perf_counter
from typing import Final

import pytest
import sqlalchemy as sa
from flask_sqlalchemy import SQLAlchemy

from luyska.addresses.match import (
    SURE,
    How,
    Match,
    StreetMatcher,
    StreetName,
    load_matcher,
    sure_match,
)
from luyska.addresses.normalize import normalize_name
from luyska.addresses.seed import read_directory, seed_addresses
from luyska.languages import Language
from luyska.models import AliasSource, City, Marz, SettlementKind, Street, StreetAlias

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ena" / "yerevan-street-names.json"
LABELS: Final = json.loads(FIXTURE.read_text(encoding="utf-8"))
ENA_NAMES: dict[str, list[str]] = LABELS["names"]
UNSURE: dict[str, str] = LABELS["unsure"]  # one street, rightly a candidate: why
OVERRIDES = Path(__file__).resolve().parents[1] / "data" / "street_overrides.json"
UNIDENTIFIED: dict[str, dict[str, str]] = json.loads(OVERRIDES.read_text(encoding="utf-8")).get(
    "unidentified", {}
)


class Directory:
    """The package's directory behind a matcher, by slug instead of id."""

    def __init__(self) -> None:
        directory = read_directory()
        self.slugs = [slug for _, slug in directory.streets]
        ids = {key: i for i, key in enumerate(directory.streets)}
        self.matcher = StreetMatcher(
            [
                *(StreetName(ids[key], c["name_hy"]) for key, c in directory.streets.items()),
                *(
                    StreetName(ids[key], alias.name, alias.source)
                    for key, aliases in directory.aliases.items()
                    for alias in aliases.values()
                    if alias.language is Language.HY
                ),
            ]
        )

    def match(self, name: str) -> list[tuple[str, How]]:
        return [(self.slugs[m.street_id], m.how) for m in self.matcher.match(name)]

    def sure(self, name: str) -> str | None:
        found = sure_match(self.matcher.match(name))
        return None if found is None else self.slugs[found]


@pytest.fixture(scope="module")
def directory() -> Directory:
    return Directory()


def matcher(*names: str | tuple[str, AliasSource]) -> StreetMatcher:
    """Own names, each a street of its own (ids 0, 1, …); `(name, source)` is an alias of the
    street before it."""
    found: list[StreetName] = []
    street_id = -1
    for name in names:
        if isinstance(name, str):
            street_id += 1
            found.append(StreetName(street_id, name))
        else:
            found.append(StreetName(street_id, *name))
    return StreetMatcher(found)


def ids(matches: tuple[Match, ...]) -> list[int]:
    return [match.street_id for match in matches]


# --- ENA's spellings ----------------------------------------------------------------------------
def test_at_least_98_percent_of_enas_spellings_match(directory: Directory) -> None:
    """Right = exactly the labelled streets, best first; also none where there is none."""
    assert len(ENA_NAMES) >= 100
    slugs = set(directory.slugs)
    assert all(slugs.issuperset(expected) for expected in ENA_NAMES.values())
    wrong = {
        name: found
        for name, expected in ENA_NAMES.items()
        if (found := [slug for slug, _ in directory.match(name)]) != expected
    }
    assert len(wrong) <= 0.02 * len(ENA_NAMES), wrong


def test_a_sure_match_is_never_wrong(directory: Directory) -> None:
    """Over ENA's spellings: the resolver alerts these without "possibly". The share counts the
    names of one street: an unidentified one (`[]`, LUY-135) or one of several is never sure. A
    district's bare name («Ավան», LUY-138) is the resolver's: the district, or with a house only
    a street in it (`test_a_districts_name_with_a_house_is_no_longer_name_elsewhere`)."""
    districts = {
        normalize_name(columns["name_hy"]) for columns in read_directory().districts.values()
    }
    names = [name for name in ENA_NAMES if normalize_name(name) not in districts]
    sure = {name: slug for name in names if (slug := directory.sure(name))}
    assert len(sure) > 0.98 * sum(1 for slugs in ENA_NAMES.values() if len(slugs) == 1)
    assert {name: [slug] for name, slug in sure.items()} == {name: ENA_NAMES[name] for name in sure}


def test_a_name_of_one_street_is_sure(directory: Directory) -> None:
    """LUY-123: a spelling one letter off («ԲԱԳՐԱՏՈՒՆՅԱՆՑ») or with another type word gets an
    alias, or OSM's misspelt name a correction («Ֆիզկուլտուրնիկերի»), in the overrides: ENA's
    names of one street are alerted without "possibly"."""
    unsure = {
        name: directory.match(name)
        for name, expected in ENA_NAMES.items()
        if len(expected) == 1 and directory.sure(name) != expected[0]
    }
    assert unsure.keys() == UNSURE.keys(), unsure


def test_an_unidentified_name_is_labelled_without_a_street_and_matches_none(
    directory: Directory,
) -> None:
    """LUY-123: one the matcher finds now is stale: label it and take it out of the overrides."""
    for name in UNIDENTIFIED:
        assert ENA_NAMES.get(name) == [], name
        assert directory.match(name) == [], name


@pytest.mark.parametrize(
    ("name", "found"),
    [
        # The type word decides between objects of one name.
        ("ՄԱՐՇԱԼ ԲԱԲԱՋԱՆՅԱՆ փող.", [("marshal-babajanyan-street", How.NAME)]),
        ("ՄԱՐՇԱԼ ԲԱԲԱՋԱՆՅԱՆ նրբ.", [("marshal-babajanyan-street-lane", How.NAME)]),
        ("ՍԱՍՈՒՆՑԻ ԴԱՎԻԹ մ/կայ.", [("sasuntsi-davit-metro-station", How.NAME)]),
        ("ՍԱՍՈՒՆՑԻ ԴԱՎԻԹ փող.", [("sasuntsi-davit-street", How.NAME)]),
        # None: every type, blocks first.
        (
            "ԴԱՎԹԱՇԵՆ-4",
            [("davtashen-4th-block", How.NAME), ("davtashen-4th-street", How.NAME)],
        ),
        # Two entries of one name and type.
        ("Բ1 թաղ.", [("b-1-block", How.NAME), ("b-1-microdistrict", How.NAME)]),
        # Renamed as a whole (LUY-144): OSM's leftover way of the old name is merged in.
        ("ԱՄԻՐՅԱՆ փող.", [("king-pap-street", How.ALIAS)]),
        ("ԱՄԻՐՅԱՆ", [("king-pap-street", How.ALIAS)]),
        ("ՀՐԱԶԴԱՆԻ կիրճ", [("nikita-simonyan-street", How.ALIAS)]),
        # OSM calls one road of Kentron a highway and a street; the New Highway is officially the
        # street too (LUY-145). The avenue got a part of the first, which must not make it unsure.
        ("ՍԱՐԱԼԱՆՋԻ փող.", [("new-highway", How.ALIAS), ("saralanj-highway", How.ALIAS)]),
        ("ՆՈՐ խճ.", [("new-highway", How.NAME)]),
        # Without a type word the highway's own name hides no street of the name.
        ("ՍԱՐԱԼԱՆՋԻ", [("saralanj-highway", How.NAME), ("new-highway", How.ALIAS)]),
        ("ՍԱՐԱԼԱՆՋԻ խճ.", [("saralanj-highway", How.NAME)]),
        ("ՏԻԳՐԱՆ ԻԶՄԻՐԼՅԱՆ փող.", [("saralanj-highway", How.ALIAS)]),
        ("ԱԶԱՏՈՒԹՅԱՆ պող.", [("azatutyan-avenue", How.NAME)]),
        # An own name beats another street's alias («Դավթաշենի 2-րդ փողոց» is now Պարիս Հերունու).
        ("ԴԱՎԹԱՇԵՆ-2", [("davtashen-2nd-block", How.NAME)]),
        # Shortened, synonym and old names: hand-made aliases.
        (
            "ԶԱՐՅԱՆ փող.",  # Նաիրի, and Կոստան since 2026 (LUY-144)
            [
                ("nairi-zaryan-street", How.SHORTENED),
                ("silikyan-block-1st-street", How.SHORTENED),
            ],
        ),
        ("ԳՅՈՒԼԻՔԵՎԽՅԱՆ փող.", [("hayk-gyulikevkhyan-street", How.ALIAS)]),
        ("ԾՈՎԱԿԱԼ ԻՍԱԿՈՎԻ պող.", [("admiral-isakov-avenue", How.ALIAS)]),
        ("ՆՈՐՔԻ 9 փող.", [("sargis-baghdasaryan-street", How.ALIAS)]),
        # Shortened, no alias.
        ("ԽՈՐԵՆԱՑՈՒ փող.", [("movses-khorenatsi-street", How.SHORTENED)]),
        # Initials.
        ("Գ. ՔՈՉԱՐ փող.", [("gevorg-kochar-street", How.INITIALS)]),
        ("ՔՈՉԱՐ Ե. փող.", [("yervand-kochar-street", How.INITIALS)]),
        ("Հ. ԲԱՂՐԱՄՅԱՆ պող.", [("marshal-baghramyan-avenue", How.INITIALS)]),
        # Review of LUY-019: a partly matched alias counts like a partly matched name.
        (
            "ՇԵՆԳԱՎԻԹ 10 փող.",
            [
                ("elvina-makaryan-street", How.SHORTENED),
                ("verin-shengavit-10th-street", How.SHORTENED),
            ],
        ),
        ("Մ. ԱՄԻՐՅԱՆ փող.", [("king-pap-street", How.SURNAME)]),
        # An alias without a type word («Կոնդ») has its street's type.
        ("ԿՈՆԴԻ նրբ.", []),
        # LUY-151: villages' streets at the city's edge took these names from the avenues.
        ("ԲԱՂՐԱՄՅԱՆ փող.", [("marshal-baghramyan-avenue", How.SHORTENED)]),
        ("Մ. ՄԱՇՏՈՑԻ փող.", [("mesrop-mashtots-avenue", How.INITIALS)]),
        ("Կենտրոնական փողոց", []),
        ("1-ին փողոց", []),
        # The register's street is the avenue, and the other Մելքոնյան was Jrvezh's.
        ("Մ. ՄԵԼՔՈՆՅԱՆ փող.", [("monte-melkonyan-avenue", How.INITIALS)]),
        ("ՄՈՆԹԵ ՄԵԼՔՈՆՅԱՆ փող.", [("monte-melkonyan-avenue", How.ALIAS)]),
        # LUY-136: Yerevan's own «Նոր Խարբերդ» (its horticultural area), as ENA and the city write
        # it; OSM lacks the 29th to 33rd streets.
        ("Նոր Խարբերդ այգեգործական 30 փողոց", [("kharberd-30th-street", How.ALIAS)]),
        (
            "Նոր Խարբերդ այգեգործական տարածքի 7-րդ փողոց",
            [("kharberd-7th-street", How.ALIAS)],
        ),
        ("ՆՈՐ ԽԱՐԲԵՐԴ 2 փող.", [("kharberd-2nd-street", How.ALIAS)]),
        ("ԽԱՐԲԵՐԴ 33 փող.", [("kharberd-33rd-street", How.NAME)]),
        ("ՆՈՐ ԽԱՐԲԵՐԴ", [("kharberd-block", How.ALIAS)]),
        ("Նոր Խարբերդ այգեգործական տարածք", [("kharberd-block", How.ALIAS)]),
        # LUY-130: ENA's two-letter initials, OSM's own, «ՀԷԿ-ի», «պող» without its period,
        # «անվան», and «ՀԱ» of the Southwest massif (its Բ blocks share names with Nubarashen's
        # microdistricts: «ՀԱ» is the only difference, and the key drops it).
        ("Հր.Քոչարի փ.", [("hrachya-kochar-street", How.INITIALS)]),
        ("Եր. Քոչարի փ.", [("yervand-kochar-street", How.INITIALS)]),
        ("Եզ. Կողբացի փ.", [("yeznik-koghbatsi-street", How.INITIALS)]),
        ("Գր. Լուսավորչի փող.", [("grigor-lusavorich-street", How.INITIALS)]),
        ("Գ.Հարությունյան փ.", [("grigor-harutyunyan-street", How.NAME)]),
        ("Քանաքեռ ՀԷԿ-ի", [("kanaker-hps-block", How.NAME)]),
        ("Հյուսիսային պող", [("northern-avenue", How.NAME)]),
        ("Գ.Նժդեհի անվան հրապարակի", [("garegin-nzhdeh-square", How.INITIALS)]),
        ("ՀԱ Ա-1 թաղ.", [("a-1-block", How.NAME)]),
        ("ՀԱ Բ-4 թաղամաս", [("b-4-block", How.NAME), ("b-4-microdistrict", How.NAME)]),
        # Review of LUY-130: with «ՀԱ» gone, «ՀԱԹ թաղ. 12» was Սարի Թաղ for sure, as was a lone
        # «թաղ.» (its key fell back to the abbreviation, the end of «Սարի Թաղ»).
        ("ՀԱԹ թաղ.", []),
        ("ՀԱ նրբ.", []),
        ("թաղ.", []),
        ("ՆՐԲ.", []),
        # A name without a type word is found whole, never by its last word.
        ("ՕՂԱԿԱՁԵՎ ԱՅԳԻ", [("circular-park", How.NAME)]),
        ("ԱՅԳԻ", []),
        ("ԱՅԳՈՒ փող.", []),
        ("ՃԱՌԱԳԱՅԹ", []),
        # LUY-134: two streets of an «Ա.» Manukyan (the register's «Ան. Մանուկյան» of
        # Malatia-Sebastia beside Kentron's Ալեք) are both candidates; ENA's name for Avan's
        # Varuzhan block is Malatia-Sebastia's street, `former` on the block: both, the full
        # name too (the announced district chooses); a compound surname is no first name.
        (
            "Ա.ՄԱՆՈՒԿՅԱՆ փող.",
            [
                ("alek-manukyan-street", How.INITIALS),
                ("davtashen-5th-street", How.INITIALS),  # Աշոտ since 2025 (LUY-144)
                ("manukyan-street", How.INITIALS),
            ],
        ),
        ("ԱԼԵՔ ՄԱՆՈՒԿՅԱՆԻ փող.", [("alek-manukyan-street", How.NAME)]),
        (
            "Դ.ՎԱՐՈՒԺԱՆԻ փող.",
            [("daniel-varuzhan-street", How.INITIALS), ("varuzhan-block", How.INITIALS)],
        ),
        (
            "ԴԱՆԻԵԼ ՎԱՐՈՒԺԱՆԻ փող.",
            [("daniel-varuzhan-street", How.NAME), ("varuzhan-block", How.ALIAS)],
        ),
        ("ՎԱՐՈՒԺԱՆԻ փող.", [("daniel-varuzhan-street", How.ALIAS)]),
        # LUY-135: Nork Street is real (the register), so the bare «Նորք» fits it too; its lanes
        # were renamed on 2026-11-17, the 1st (now Հ. Ադամյան) keeping its name as `former`;
        # a third Adamyan street joins the bare surname; Nerkin Shengavit's renamed streets
        # take a bare «ՇԵՆԳԱՎԻԹ N» for sure where Verin Shengavit has no such number.
        ("ՆՈՐՔ", [("nork-block", How.NAME), ("nork-street", How.NAME)]),
        ("ՆՈՐՔԻ փող.", [("nork-street", How.NAME)]),
        ("ՆՈՐՔ թաղ.", [("nork-block", How.NAME)]),
        (
            "Նորքի 1-ին նրբանցք",
            [("nork-street-1st-lane", How.NAME), ("h-adamyan-street", How.ALIAS)],
        ),
        ("Նորքի 2-րդ նրբանցք", [("nork-street-1st-lane", How.ALIAS)]),
        (
            "ԱԴԱՄՅԱՆ փող.",
            [
                ("h-adamyan-street", How.SHORTENED),
                ("melik-adamyan-street", How.SHORTENED),
                ("petros-adamyan-street", How.SHORTENED),
            ],
        ),
        ("Պ. ԱԴԱՄՅԱՆ փող.", [("petros-adamyan-street", How.INITIALS)]),
        ("Մ. ԱԴԱՄՅԱՆ փող.", [("melik-adamyan-street", How.INITIALS)]),
        ("Հր. ԱԴԱՄՅԱՆ փող.", [("h-adamyan-street", How.NAME)]),
        (
            "ՇԵՆԳԱՎԻԹ 2 փող.",
            [
                ("norayr-karganyan-street", How.SHORTENED),
                ("verin-shengavit-2nd-street", How.SHORTENED),
            ],
        ),
        ("ՇԵՆԳԱՎԻԹ 3 փող.", [("benik-petrosyan-street", How.SHORTENED)]),
        (
            "ՄԵԼԻՔՅԱՆ փող.",  # not Loris-Melikov's: the register's «Լորիս-Մելիքյան» is no alias
            [("melik-melikyan-street", How.SHORTENED), ("romanos-melikyan-street", How.SHORTENED)],
        ),
        # LUY-137: Nor Aresh's 1st street was renamed in 1977, the block keeps the bare name;
        # ENA's «Դավիթաշեն» is Davtashen in every name of it.
        ("Նոր Արեշ 1 փ.", [("rostovyan-street", How.ALIAS)]),
        ("Նոր Արեշ", [("nor-aresh-block", How.NAME)]),
        ("2-րդ շրջադարձային", [("nor-nork-8th-block-2nd-shrjadardzayin-street", How.ALIAS)]),
        ("Դավիթաշեն 1-ին թաղամաս", [("davtashen-1st-block", How.NAME)]),
        ("Դավիթաշեն 2-րդ թաղամաս", [("davtashen-2nd-block", How.NAME)]),
        # LUY-140: a name without its number is each numbered street of it, never surely.
        (
            "ԿՈՂԲԻ փող.",
            [("koghb-1st-street", How.NUMBERED), ("koghb-2nd-street", How.NUMBERED)],
        ),
        (
            "ԱՐՀԵՍՏԱՎՈՐՆԵՐԻ փող.",
            [
                ("arhestavorner-1st-street", How.NUMBERED),
                ("arhestavorner-2nd-street", How.NUMBERED),
            ],
        ),
        (
            "ՏԻԳՐԱՆ ՄԵԾԻ նրբ.",
            [
                ("tigran-mets-avenue-1st-lane", How.NUMBERED),
                ("tigran-mets-avenue-3rd-lane", How.NUMBERED),
            ],
        ),
        ("ԱՐՏԱՇԱՏԻ խճ. նրբ.", [("artashat-highway-1st-lane", How.NUMBERED)]),
        ("ԿՈՂԲԻ", [("koghb-block", How.NAME)]),  # without a type word: the block, as before
        ("ՆՈՒԲԱՐԱՇԵՆԻ փող.", [("nubarashen-street", How.NAME)]),  # its own name, no number
        ("ՀԱՂԹԱՆԱԿԻ փող.", [("haghtanak-block", How.ALIAS)]),  # LUY-132; no guess at its 16 streets
        ("Նոր Արեշ փ.", []),  # 43 streets: the block's grid
        # A district's name too: the resolver takes the district (`test_address_resolve`).
        (
            "ԴԱՎԹԱՇԵՆ թաղ.",
            [(f"davtashen-{n}-block", How.NUMBERED) for n in ("1st", "2nd", "3rd", "4th")],
        ),
        # The group's name is an alias of Nubarashen's ten microdistricts. The city register's
        # «Նուբարաշեն Բ-5 թաղամաս» is another place, 2 km away: never one of them (D-065). The
        # letter alone, Malatia-Sebastia's too, names nothing; with its number it is a block.
        (
            "Նուբարաշեն Բ թաղամաս",
            [(f"b-{n}-microdistrict", How.ALIAS) for n in (1, 10, 2, 3, 4, 5, 6, 7, 8, 9)],
        ),
        ("Նուբարաշեն Բ-5 թաղամաս", []),
        ("Բ թաղամաս", []),
        ("Գ-3 թաղ.", [("nazarbekyan-block", How.SHORTENED)]),
        ("Վ. I փող.", [("vazgen-i-street", How.INITIALS)]),  # the letter rule is for blocks
        # Review of LUY-140: the streets of Avan's block are no streets of this person.
        ("Պետրոս Դուրյան փողոց", []),
        ("Նոր Արեշի նրբ.", []),  # lanes of its 11th, 20th and 50th streets
        # LUY-138: without a type word or a number, a street's own unnumbered lane is not meant;
        # typed it is, and a block or a square of the name still comes along.
        ("Շարուրի.", [("sharur-street", How.NAME)]),
        ("ՇԱՐՈՒՐԻ նրբ.", [("sharur-lane", How.NAME)]),
        ("ՏԱՐՈՆՑԻ", [("taronts-street", How.NAME)]),
        ("ԱԶԱՏՈՒԹՅԱՆ", [("azatutyan-avenue", How.NAME), ("freedom-square", How.NAME)]),
        # So with first names left out or as initials (review of LUY-138).
        ("ՎԱՂԱՐՇՅԱՆ", [("vagharsh-vagharshyan-street", How.SHORTENED)]),
        ("Դ. ՄԱԼՅԱՆ", [("davit-malyan-street", How.INITIALS)]),
        ("Հ. ՀԱԿՈԲՅԱՆ", [("hakob-hakobyan-street", How.INITIALS)]),
        # Without a street of the name the lane stays.
        ("Ղ. ՓԱՐՊԵՑԻ", [("ghazar-parpetsi-lane", How.INITIALS)]),
        ("ՄԱԼՅԱՆ նրբ.", [("malyan-lane", How.NAME)]),
        # Arabkir's 33rd is Ananyan's alone: OSM gives it to Grigoryan too, once the 35th.
        ("ԱՐԱԲԿԻՐԻ 33 փող.", [("zhirayr-ananyan-street", How.ALIAS)]),
        ("ԱՐԱԲԿԻՐԻ 35 փող.", [("svetlana-grigoryan-street", How.ALIAS)]),
        # The 9th street is Shahamiryanner since 2017: OSM has both names on one street (D-081).
        ("ՆԵՐՔԻՆ ՇԵՆԳԱՎԻԹ 9 փող.", [("shahamiryanner-street", How.ALIAS)]),
        # Surenyants of Kentron is not Kanaker-Zeytun's Surenyan, one letter off.
        ("ՍՈՒՐԵՆՅԱՆՑ փող.", [("v-surenyants-street", How.SHORTENED)]),
        ("ՍՈՒՐԵՆՅԱՆ փող.", [("nazaret-surenyan-street", How.SHORTENED)]),
        # LUY-030: the city and ENA write Մուշական, OSM Մուշավան, in every name of it.
        ("ՄՈՒՇԱԿԱՆ 5 փող.", [("mushavan-5th-street", How.NAME)]),
        ("Մուշական թաղամաս", [("mushavan-block", How.NAME)]),
        ("Հին Մուշավան թաղամաս", [("old-mushavan-block", How.NAME)]),
        # Arabkir's 41st from 2023 until 2026-09-08 (Մուշեղյան since), Shengavit's 14th from then.
        (
            "ԱՐՄԵՆՈՒՀԻ ՏԻԳՐԱՆՅԱՆ փող.",
            [("n-musheghyan-street", How.ALIAS), ("nerkin-shengavit-14th-street", How.ALIAS)],
        ),
        ("ԱՐԱԲԿԻՐԻ 41 փող.", [("n-musheghyan-street", How.ALIAS)]),
        # The avenue, which ENA calls a street; OSM's one short way of that name is it too.
        ("ԱԶԱՏԱՄԱՐՏԻԿՆԵՐԻ փող.", [("azatamartikner-avenue", How.ALIAS)]),
        ("ԱԶԱՏԱՄԱՐՏԿՆԵՐԻ փող.", [("azatamartikner-avenue", How.ALIAS)]),
        ("ԱԶԱՏԱՄԱՐՏԿՆԵՐԻ պող. 1 նրբ.", [("azatamartikner-avenue-1st-lane", How.NAME)]),
        # One bare name, two streets (`former`), and the initial that tells them apart.
        (
            "ՀՈՎՀԱՆՆԻՍՅԱՆ փող.",
            [("hovhannisyan-street", How.NAME), ("ashot-hovhannisyan-street", How.ALIAS)],
        ),
        ("Ա. ՀՈՎՀԱՆՆԻՍՅԱՆ փող.", [("ashot-hovhannisyan-street", How.INITIALS)]),
        ("ՀՈՎՀԱՆՆԻՍՅԱՆ Հ. փող.", [("hovhannisyan-street", How.ALIAS)]),
        # LUY-132: the avenue was a part of the highway, whose old part keeps the name.
        ("Էջմիածնի հին խճուղի", [("ejmiatsin-old-highway", How.NAME)]),
        (
            "ԷՋՄԻԱԾՆԻ խճ.",
            [("admiral-isakov-avenue", How.ALIAS), ("ejmiatsin-old-highway", How.ALIAS)],
        ),
        # Zeytun's old numbers, which ENA writes beside the new names.
        ("ԶԵՅԹՈՒՆԻ 4 փող.", [("armen-tigranyan-street", How.ALIAS)]),
        ("ԶԵՅԹՈՒՆԻ 5 փող.", [("yaghubyan-street", How.ALIAS)]),
        ("ՄԿՐՏԻՉ ՅԱՂՈՒԲՅԱՆ փող.", [("yaghubyan-street", How.ALIAS)]),
        ("ԶԵՅԹՈՒՆԻ 8 փող.", [("nazaret-surenyan-street", How.ALIAS)]),
        ("ԶԵՅԹՈՒՆ 10 փող.", [("davit-anhaght-street", How.ALIAS)]),
        ("ՀԻՆ ԵՐԵՎԱՆՑՈՒ փող.", [("hin-yerevantsi-street", How.NAME)]),
        ("ԵՐԵՎԱՆՑՈՒ փող.", [("simon-yerevantsi-street", How.ALIAS)]),
        # OSM's misspelt names still find the corrected entries.
        ("ՏԱՇԿԵՆԴԻ փող.", [("tashkent-street", How.ALIAS)]),
        ("ՕԴԵՍՍԱՅԻ փող.", [("odessa-street", How.ALIAS)]),
    ],
)
def test_the_cases_of_the_directory(
    directory: Directory, name: str, found: list[tuple[str, How]]
) -> None:
    assert directory.match(name) == found


def test_a_surname_of_several_streets_returns_them_all(directory: Directory) -> None:
    found = directory.match("ՔՈՉԱՐ փող.")
    assert {slug for slug, _ in found} == {
        "gevorg-kochar-street",
        "hrachya-kochar-street",
        "yervand-kochar-street",
    }
    assert directory.sure("ՔՈՉԱՐ փող.") is None


@pytest.mark.parametrize("name", ["ՆՈՐՔԻ 4", "ՆՈՐՔԻ-4", "ԲԱՂՐԱՄՅԱՆ", "ԴՈՒՐՅԱՆ"])
def test_without_a_type_word_a_street_hides_no_block(directory: Directory, name: str) -> None:
    """Review of LUY-019: ENA leaves the type out for blocks and drops first words, so an exact
    hit on a street alone was sure and wrong."""
    found = directory.match(name)
    assert directory.sure(name) is None
    assert len(found) > 1
    if "4" in name:
        assert "nor-nork-4th-block" in {slug for slug, _ in found}


# --- Rules --------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["", "  ", "փ.", "Գ.", "«»", "Ա" * 201, "ՉԿԱ փող."])
def test_nothing_matches_a_blank_long_or_unknown_name(name: str) -> None:
    assert matcher("Աբովյան փողոց", "Գ.").match(name) == ()


def test_word_order_does_not_matter() -> None:
    streets = matcher("Մինաս Ավետիսյան 1-ին փողոց", "Մինաս Ավետիսյան 2-րդ փողոց")
    assert streets.match("ԱՎԵՏԻՍՅԱՆ ՄԻՆԱՍ 2 փող.") == (Match(1, 1.0, How.NAME),)


@pytest.mark.parametrize("source", [AliasSource.ENA, AliasSource.MANUAL])
def test_an_own_name_beats_a_learned_alias(source: AliasSource) -> None:
    streets = matcher("Ամիրյան փողոց", "Պապ Թագավորի փողոց", ("Ամիրյան փողոց", source))
    assert ids(streets.match("ԱՄԻՐՅԱՆ փող.")) == [0]


def test_a_learned_alias_is_found() -> None:
    streets = matcher("Պապ Թագավորի փողոց", ("Գործկոմի փողոց", AliasSource.ENA))
    assert streets.match("ԳՈՐԾԿՈՄԻ փող.") == (Match(0, 0.95, How.ALIAS),)


def test_a_street_with_the_name_and_the_alias_is_one_match() -> None:
    streets = matcher("Դրոյի փողոց", ("Դրոյ փողոց", AliasSource.DIRECTORY))
    assert streets.match("ԴՐՈՅԻ փող.") == (Match(0, 1.0, How.NAME),)


def test_initials_choose_the_first_name_and_never_make_a_surname_exact() -> None:
    streets = matcher("Քոչարի փողոց", "Գևորգ Քոչարի փողոց", "Երվանդ Քոչարի փողոց")
    assert streets.match("Գ. ՔՈՉԱՐ փող.") == (Match(1, 0.9, How.INITIALS),)
    assert streets.match("ՔՈՉԱՐ փող.") == (Match(0, 1.0, How.NAME),)
    (surname,) = streets.match("Հ. ՔՈՉԱՐ փող.")  # nobody's initial: the bare surname, unsure
    assert (surname.street_id, surname.how) == (0, How.SURNAME)
    assert surname.confidence < SURE
    assert matcher("Երվանդ Քոչարի փողոց").match("Գ. ՔՈՉԱՐ փող.") == ()


def test_initials_of_two_letters_tell_more_first_names_apart() -> None:
    """LUY-130: ENA cuts some first names to two letters («Հր.», «Եր.»), and OSM once does
    («Գր. Հարությունյան»): one initial and two agree when one starts the other."""
    streets = matcher("Հրաչյա Քոչարի փողոց", "Հովհաննես Քոչարի փողոց", "Գր. Հարությունյան փողոց")
    assert ids(streets.match("Հր.Քոչարի փ.")) == [0]
    assert ids(streets.match("Հ. ՔՈՉԱՐ փող.")) == [0, 1]
    assert streets.match("Գ.Հարությունյան փ.") == (Match(2, 1.0, How.NAME),)
    assert streets.match("Գր. ՀԱՐՈՒԹՅՈՒՆՅԱՆ փող.") == (Match(2, 1.0, How.NAME),)
    assert streets.match("Ար. Հարությունյան փ.") == ()  # another person
    # A type word is no initial: «ԽՃ.» is a highway, the streets only its related type's.
    assert {(m.how, m.confidence < SURE) for m in streets.match("ԽՃ. ՔՈՉԱՐԻ")} == {
        (How.SHORTENED, True)
    }


def test_a_directory_name_with_initials() -> None:
    streets = matcher("Ս. Սարգսյան փողոց", "Սոս Սարգսյան փողոց", "Արա Սարգսյանի փողոց")
    # The first name of the second street fits the initial as well: not sure.
    assert streets.match("Ս.ՍԱՐԳՍՅԱՆ փող.") == (
        Match(0, 1.0, How.NAME),
        Match(1, 0.9, How.INITIALS),
    )
    assert ids(streets.match("ՍԱՐԳՍՅԱՆ փող.")) == [0, 1, 2]  # no exact hit on the first
    assert ids(streets.match("Վ. ՍԱՐԳՍՅԱՆ փող.")) == []  # another person


def test_numbers_must_agree() -> None:
    streets = matcher("Նոր Նորքի 4-րդ զանգված", "Հաղթանակ 1-ին փողոց", "Նորքի 9-րդ փողոց")
    assert ids(streets.match("ՆՈՐՔԻ 4 մկշ.")) == [0]
    assert streets.match("ՆՈՐՔ թաղ.") == ()
    assert streets.match("ՀԱՂԹԱՆԱԿԻ 2 փող.") == ()
    assert streets.match("9 փող.") == ()  # a number alone shortens nothing


def test_a_name_without_its_number_is_each_numbered_street_never_surely() -> None:
    """LUY-140: ENA's «Կողբի փողոց» reached no one; only its 1st and 2nd streets exist."""
    streets = matcher(
        "Կողբի 1-ին փողոց",
        "Կողբի 2-րդ փողոց",
        "Կողբի 3-րդ նրբանցք",
        "Կողբի 1-ին փողոց 4-րդ նրբանցք",  # a lane of the 1st street
        "Պապ Թագավորի փողոց",
        ("Կողբի 5-րդ փողոց", AliasSource.DIRECTORY),
    )
    numbered = tuple(Match(i, 0.4, How.NUMBERED) for i in (0, 1, 4))
    assert streets.match("ԿՈՂԲԻ փող.") == streets.match("Կողբ փողոցի") == numbered
    (lane,) = streets.match("ԿՈՂԲԻ նրբ.")  # the only one is no surer: a number is missing
    assert (lane.street_id, lane.how) == (2, How.NUMBERED)
    assert lane.confidence < SURE
    # Another type, no type word, an initial, other words, one letter off: not its words and type.
    for name in ("ԿՈՂԲԻ թաղ.", "ԿՈՂԲԻ", "Ե. ԿՈՂԲԻ փող.", "ՆՈՐ ԿՈՂԲԻ փող.", "ԿՈՂԲԱՑԻ փող."):
        assert streets.match(name) == (), name


def test_a_number_of_something_else_makes_no_series() -> None:
    """Review of LUY-140: the number of a lane's street, and the streets of a block."""
    streets = matcher("Նոր Արեշի 11-րդ փողոց նրբանցք", "Պետրոս Դուրյան թաղամաս 12-րդ փողոց")
    assert streets.match("ՆՈՐ ԱՐԵՇԻ նրբ.") == streets.match("ՊԵՏՐՈՍ ԴՈՒՐՅԱՆ փող.") == ()
    lanes = matcher("Տիգրան Մեծի պողոտա 1-ին նրբանցք", "Դավթաշենի 1-ին թաղամաս")
    assert ids(lanes.match("ՏԻԳՐԱՆ ՄԵԾԻ նրբ.")) == [0]
    assert ids(lanes.match("ԴԱՎԹԱՇԵՆԻ թաղ.")) == [1]


def test_whatever_else_a_name_means_comes_before_its_numbered_streets() -> None:
    numbered = ("Կողբի 1-ին փողոց", "Կողբի 2-րդ փողոց")
    for other, how in (
        ("Կողբի փողոց", How.NAME),
        ("Եզնիկ Կողբի փողոց", How.SHORTENED),
        ("Կողբի պողոտա", How.NAME),  # a related type
    ):
        (found,) = matcher(*numbered, other).match("ԿՈՂԲԻ փող.")
        assert (found.street_id, found.how) == (2, how), other


def test_a_long_series_is_an_area_not_a_street_without_its_number() -> None:
    """ "Possibly" to all 16 numbered streets of a block would be false for nearly everyone."""
    names = [f"Հաղթանակ {n}-րդ փողոց" for n in range(2, 9)]
    assert ids(matcher(*names[:6]).match("ՀԱՂԹԱՆԱԿԻ փող.")) == [0, 1, 2, 3, 4, 5]
    assert matcher(*names).match("ՀԱՂԹԱՆԱԿԻ փող.") == ()


def test_only_the_first_words_may_be_missing() -> None:
    streets = matcher("Ավետիս Ահարոնյանի փողոց", "Սարգսյան փողոց")
    assert ids(streets.match("ԱՀԱՐՈՆՅԱՆԻ փող.")) == [0]
    assert streets.match("ԱՎԵՏԻՍ փող.") == ()
    assert streets.match("ՍՈՍ ՍԱՐԳՍՅԱՆ փող.") == ()  # another person's street


def test_a_related_type_is_a_candidate_only_when_the_type_itself_has_none() -> None:
    streets = matcher(
        "Մոնթե Մելքոնյանի պողոտա", "Մելքոնյան փողոց", "Իսահակյան թաղամաս", "Գայի նրբանցք"
    )
    (found,) = streets.match("ՄՈՆԹԵ ՄԵԼՔՈՆՅԱՆ փող.")
    assert (found.street_id, found.how) == (0, How.NAME)
    assert found.confidence < SURE
    assert ids(streets.match("ՄԵԼՔՈՆՅԱՆ փող.")) == [1]
    assert streets.match("ԻՍԱՀԱԿՅԱՆ փող.") == ()  # a block is no street
    assert streets.match("ԳԱՅԻ պող.") == ()  # nor is a lane


@pytest.mark.parametrize(
    ("name", "found"),
    [
        ("ԱՐԱՄ ՉՈԼԱՔՅԱՆ փող.", [0]),  # replaced
        ("ԱՐԱՄ ՉՈԼԱԳՅԱՆՑ փող.", [0]),  # added
        ("ԱՐԱՄ ՉՈԼԳՅԱՆ փող.", [0]),  # dropped
        ("ԱՐԱՄ ՉՈԼԱԳՅՆԱ փող.", [0]),  # swapped
        ("ՉՈԼԱՔՅԱՆ փող.", [0]),  # shortened too
        ("ԱՐԱՄ ՉՈԼԱՔՅԱՆՑ փող.", []),  # two letters
        ("ԱՐԱՄ ԽՈԼԱԳՅԱՆ փող.", []),  # the first letter
        ("ԱՐԱՄԱ ՉՈԼԱՔՅԱՆ փող.", []),  # two words
        ("ԳԱՅՔԻ պող.", []),  # too short
        ("ԱԲՈՎՅԱՆՑ փող.", [2]),
    ],
)
def test_one_unknown_word_may_be_one_letter_off(name: str, found: list[int]) -> None:
    streets = matcher("Արամ Չոլագյան փողոց", "Գայի պողոտա", "Աբովյան փողոց", "Ասատրյան փողոց")
    matches = streets.match(name)
    assert ids(matches) == found
    assert all(match.confidence < SURE for match in matches)


def test_a_name_without_a_type_word_is_never_shortened() -> None:
    """LUY-123: it fits every type, so its last word alone would catch any text ending so."""
    streets = matcher("Օղակաձև այգի", "Հյուսիսային ճառագայթ 2", "Նաիրի Զարյան փողոց")
    assert ids(streets.match("ՕՂԱԿԱՁԵՎ ԱՅԳԻ")) == [0]
    assert ids(streets.match("ՕՂԱԿԱՁԵՎ ԱՅԳԻ փող.")) == [0]  # whole, it fits any type
    assert streets.match("ԱՅԳԻ") == streets.match("ԱՅԳԻ փող.") == ()
    assert streets.match("ՃԱՌԱԳԱՅԹ 2") == streets.match("Ա. ԱՅԳԻ") == ()
    assert ids(streets.match("ԶԱՐՅԱՆ փող.")) == [2]  # a typed name still is


@pytest.mark.parametrize(
    "name",
    [
        "Այգեգործական 3-րդ փողոց",
        "ԱՅԳԵԳՈՐԾԱԿԱՆ 3 փող.",
        "Այգեգործական տարածքի 2-րդ փողոց",
        "ԱՅԳԵԳՈՐԾԱԿԱՆ ՏԱՐԱԾՔ",
        "Տարածք",
        "տարածքը",  # one letter off
        "5-րդ փողոցի տարածք",
        "Բնակելի թաղամաս",
        "ԲՆԱԿԵԼԻ",
    ],
)
def test_common_words_alone_name_no_street(directory: Directory, name: str) -> None:
    """Review of LUY-136: «Նոր Խարբերդ այգեգործական տարածք» shortened to its last words made any
    "horticultural area" Kharberd for sure, and «Բնակելի թաղամաս» was three blocks at once."""
    assert directory.match(name) == []
    assert directory.matcher.fuller(name) == ()


def test_kharberds_33_streets_answer_to_every_form_of_nor_kharberd(directory: Directory) -> None:
    """LUY-136, D-063: each number is its own street, in the forms of ENA and the register."""
    links = read_directory().links
    for n in range(1, 34):
        ending = "th" if n in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        slug = f"kharberd-{n}{ending}-street"
        ordinal = f"{n}-{'ին' if n == 1 else 'րդ'}"
        for name in (
            f"Խարբերդի {ordinal} փողոց",
            f"ՆՈՐ ԽԱՐԲԵՐԴ {n} փող.",
            f"Նոր Խարբերդ այգեգործական {n} փողոց",
            f"Նոր Խարբերդ այգեգործական տարածքի {ordinal} փողոց",
            f"Խարբերդ այգեգործական {ordinal} փողոց",  # shortened, but not to common words
        ):
            assert directory.sure(name) == slug, name
        if n > 28:  # ours, not OSM's: the register's lines and ENA's heading
            both = {"nubarashen", "shengavit"} if n in (30, 31, 32) else {"shengavit"}
            assert {district for _, district in links["yerevan", slug]} == both, slug


def test_a_known_word_is_not_respelled() -> None:
    """Սարգսյան and Սարգիսյան may both be streets; a known one is never read as the other."""
    streets = matcher("Արա Սարգսյանի փողոց", "Լևոն Սարգիսյանի փողոց")
    assert streets.match("ԱՐԱ ՍԱՐԳԻՍՅԱՆ փող.") == ()


def test_fuller_names_are_what_a_bare_surname_may_also_mean(directory: Directory) -> None:
    """LUY-027: `match()` stops at Վարդանյան; the resolver asks the district about the others."""
    assert directory.sure("ՎԱՐԴԱՆՅԱՆ փող.") == "vardanyan-street"

    def fuller(name: str) -> list[str]:
        return [directory.slugs[m.street_id] for m in directory.matcher.fuller(name)]

    assert sorted(fuller("ՎԱՐԴԱՆՅԱՆ փող.")) == [
        "gevorg-vardanyan-street",
        "hrant-vardanyan-street",
        "yerem-vardanyan-street",
    ]
    assert fuller("Գ. ՎԱՐԴԱՆՅԱՆ փող.") == ["gevorg-vardanyan-street"]  # the initials agree
    assert fuller("ՎԱՐԴԱՆՅԱՆ նրբ.") == []  # the type agrees
    assert fuller("ԳԵՎՈՐԳ ՎԱՐԴԱՆՅԱՆ փող.") == []  # nothing fuller
    assert fuller("ՆՈՐՔԻ փող.") == []  # numbers never go missing: not Նորքի 2-րդ փողոց
    assert fuller("") == fuller("Ա" * 201) == []


def test_a_way_is_of_the_street_its_names_mean(directory: Directory) -> None:
    """LUY-027: "<street> <way>" alone found a lane of another street of a similar name."""
    ids = {slug: i for i, slug in enumerate(directory.slugs)}

    def way_of(way: str, street: str) -> bool:
        return directory.matcher.is_way_of(ids[way], ids[street])

    assert way_of("hrachya-acharyan-street-2nd-dead-end", "hrachya-acharyan-street")
    assert way_of("marshal-baghramyan-avenue-2nd-lane", "marshal-baghramyan-avenue")
    avenue = "Մարշալ Բաղրամյան պողոտա"
    made_up = matcher(avenue, f"{avenue} 2-րդ նրբանցք", "Բաղրամյան փողոց")
    assert made_up.is_way_of(1, 0)
    assert not made_up.is_way_of(1, 2)
    assert way_of("raphael-lemkin-street", "marshal-baghramyan-avenue")  # «Բաղրամյան 1-ին փակուղի»
    assert not way_of("raphael-lemkin-street", "kor-street")
    # «Ռուբինյանց փողոց նրբ»: «նրբ» without its period names no type, so no parent is known.
    assert not way_of("rubinyants-street-lane", "ulnetsi-rubinyants-highway")
    assert not way_of("hrachya-acharyan-street", "hrachya-acharyan-street")


def test_sure_match_needs_one_match_above_the_threshold() -> None:
    sure, unsure = Match(1, SURE, How.NAME), Match(2, SURE - 0.01, How.NAME)
    assert sure_match((sure,)) == 1
    assert sure_match((unsure,)) is sure_match((sure, unsure)) is sure_match(()) is None


@pytest.mark.timed
def test_matching_is_fast(directory: Directory) -> None:
    """A lookup must not walk the directory (rule 3), nor grow with a hostile text."""
    texts = [
        "\ufdfa" * 200,
        "Ա" * 200,
        "Ա. " * 66,
        " ".join("ԱԲԳԴԵ" for _ in range(33)),
        "1 " * 100,
    ]
    start = perf_counter()
    for text in [*ENA_NAMES, *texts] * 5:
        directory.matcher.match(text)
    assert perf_counter() - start < 1.0  # ~50 ms measured


@pytest.mark.parametrize(
    ("decision", "new", "old", "slug"),
    [
        (320, "Վահրամ Արիստակեսյան", "Ներքին Շենգավիթի 11-րդ", "nerkin-shengavit-11th-street"),
        (358, "Խորեն Պալյան", "Սիլիկյան 4-րդ", "silikyan-block-4th-street"),
        (359, "Աշոտ Մանուկյան", "Դավթաշենի 5-րդ", "davtashen-5th-street"),
        (435, "Ալեքսանդր Աճեմյան", "Սիլիկյան 5-րդ", "silikyan-block-5th-street"),
        (436, "Արամ Սաթունցի", "Սիլիկյան 6-րդ", "silikyan-block-6th-street"),
        (438, "Քըրք Քըրքորյան", "Լենինգրադյան", "kirk-kerkorian-street"),
        (451, "Վլադիմիր Ենգիբարյան", "Նորագավիթի 1-ին", "noragavit-1st-street"),
        (488, "Արշավիր Շավարշյան", "Դավթաշենի 6-րդ", "davtashen-6th-street"),
        (516, "Խաչատուր Ավետիսյան", "Սիլիկյան 8-րդ", "silikyan-block-8th-street"),
        (519, "Նիկիտա Սիմոնյան", "Հրազդանի կիրճ", "nikita-simonyan-street"),
        (552, "Պոդգորիցայի", "Տիտոգրադյան", "titogradyan-street"),
        (553, "Կոստան Զարյան", "Սիլիկյան թաղամասի 1-ին", "silikyan-block-1st-street"),
        (554, "Մխիթար Սեբաստացու", "Սիլիկյան թաղամասի 2-րդ", "silikyan-block-2nd-street"),
        (555, "Աշոտ Սաթյան", "Սիլիկյան 9-րդ", "silikyan-block-9th-street"),
        (574, "Գրիգոր Խանջյան", "Դավթաշենի 9-րդ", "davtashen-9th-street"),
        (575, "Հենրիկ Սիրավյան", "Դավթաշենի 4-րդ", "davtashen-4th-street"),
        (577, "Էդուարդ Աբաջյան", "Նոր Արեշի 4-րդ", "nor-aresh-4th-street"),
        (585, "Գուրգեն Էդիլյան", "Ավանի 6-րդ", "avan-6th-street"),
        (618, "Անանիա Շիրակացու", "Սիլիկյան թաղամասի 12-րդ", "silikyan-block-12th-street"),
        (619, "Կոստանդին Երզնկացու", "Սիլիկյան թաղամասի 3-րդ", "silikyan-block-3rd-street"),
        (620, "Ավետ Տերտերյան", "Սիլիկյան թաղամասի 7-րդ", "silikyan-block-7th-street"),
        (621, "Գրիգոր Եղիազարյան", "Սիլիկյան թաղամասի 11-րդ", "silikyan-block-11th-street"),
        (622, "Էդուարդ Բաղդասարյան", "Սիլիկյան թաղամասի 13-րդ", "silikyan-block-13th-street"),
        (623, "Պապ թագավորի", "Արսեն Ամիրյան", "king-pap-street"),
        (627, "Կարեն Սմբատյան", "Շահումյան 4-րդ", "shahumyan-4th-street"),
        (629, "Գուրգեն Դալիբալթայան", "Դավթաշենի 1-ին", "davtashen-1st-street"),
        (649, "Ազատ Գասպարյան", "Ներքին Շենգավիթ 13-րդ", "nerkin-shengavit-13th-street"),
        (663, "Մետաքսեի", "Նոր Արեշի 3-րդ", "nor-aresh-3rd-street"),
        (665, "Երվանդունիների", "Ֆրունզեի", "frunze-street"),
        (692, "Վլադիլեն Բալյան", "Ֆուչիկի", "fuchik-street"),
        # 2010 to 2021 (LUY-149).
        (351, "Ռուբեն Սևակի", "Արաբկիրի 21-րդ", "ruben-sevak-street"),
        (350, "Վանի 1915 թվականի հերոսամարտի", "Այգեստանի 10-րդ", "1915-battle-of-van-street"),
        (394, "Հայրիկ Մուրադյան", "Արաբկիրի 43-րդ", "hayrik-muradyan-street"),
        (669, "Շահամիր Շահամիրյան", "Ներքին Շենգավիթի 9-րդ", "shahamiryanner-street"),
        (95, "Սուրբ Գրիգոր Լուսավորչի", "Գրիգոր Լուսավորիչ", "grigor-lusavorich-street"),
        (276, "Ուսուբ Բեկ Թեմուրյան", "Լեփսիուսի 2-րդ", "usub-bek-temuryan-street"),
        # 2022 to 2024 (LUY-146).
        (539, "Նիկոլ Աղբալյան", "Այգեստանի 1-ին", "nikol-aghbalyan-street"),
        (539, "Մանուկ Աբեղյան", "Այգեստանի 2-րդ", "manuk-abeghyan-street"),
        (539, "Գրիգոր Չուբարյան", "Այգեստանի 3-րդ", "grigor-chubaryan-street"),
        (539, "Թադևոս Ավդալբեգյան", "Այգեստանի 4-րդ", "tadevos-avdalbegyan-street"),
        (539, "Սերգեյ Մերգելյան", "Այգեստանի 5-րդ", "sergey-mergelyan-street"),
        (539, "Արմեն Թախտաջյան", "Այգեստանի 7-րդ", "armen-takhtajyan-street"),
        (539, "Միքայել Չայլախյան", "Այգեստանի 9-րդ", "mikayel-chailakhyan-street"),
        (539, "Գևորգ Ջահուկյան", "Այգեստանի 11-րդ", "gevorg-jahukyan-street"),
        (561, "Խորեն Աբրահամյան", "Մայիսյան", "khoren-abrahamyan-street"),
        (558, "Նոր Զմյուռնիայի", "Նուբարաշենի 13-րդ", "nor-zmyurnia-street"),
        (606, "Գրիգոր և Սարգիս Գուրզադյանների", "Լիսինյան", "grigor-and-sargis-gurzadyan-street"),
        (661, "Մարիա Յակոբսեն", "Արաբկիրի 51-րդ", "maria-jacobsen-street"),
        (684, "Բուժաշխատողների", "Նորքի 17-րդ", "buzhashkhatoghner-street"),
        (683, "Օհան Դուրյան", "Նորքի 5-րդ", "ohan-duryan-street"),
        (682, "Սլավիկ Չիլոյան", "Արաբկիրի 25-րդ", "slavik-chiloyan-street"),
        (681, "Լևոն Խեչոյան", "Արաբկիրի 17-րդ", "levon-khechoyan-street"),
        (681, "Դավիթ Հովհաննեսի", "Արաբկիրի 19-րդ", "davit-hovhannes-street"),
        (681, "Հրաչյա Թամրազյան", "Արաբկիրի 23-րդ", "hrachya-tamrazyan-street"),
        (680, "Գևորգ Վարդանյան", "Արաբկիրի 39-րդ", "gevorg-vardanyan-street"),
        (679, "Կարպ Խաչվանքյան", "Արաբկիրի 37-րդ", "karp-khachvankyan-street"),
        (678, "Ալեքսեյ Հեքիմյան", "Արաբկիրի 49-րդ", "alexey-hekimyan-street"),
        (724, "Ժիրայր Անանյան", "Արաբկիրի 33-րդ", "zhirayr-ananyan-street"),
        (723, "Լուսինե Զաքարյան", "Նորքի 7-րդ", "lusine-zakaryan-street"),
        (722, "Սվետլանա Գրիգորյան", "Արաբկիրի 35-րդ", "svetlana-grigoryan-street"),
        (746, "Էդուարդ Իսաբեկյան", "Նորքի 8-րդ", "eduard-isabekyan-street"),
        (745, "Սարգիս Բաղդասարյան", "Նորքի 9-րդ", "sargis-baghdasaryan-street"),
        (744, "Մարո Մարգարյան", "Արաբկիրի 27-րդ", "maro-margaryan-street"),
        (744, "Էլեն Բյուզանդի", "Արաբկիրի 53-րդ", "elen-byuzand-street"),
        (743, "Հովհաննես Գրիգորյան", "Ներքին Շենգավիթի 1-ին", "hovhannes-grigoryan-street"),
        (742, "Արմեն Խոստիկյան", "Ներքին Շենգավիթի 12-րդ", "armen-khostikyan-street"),
        (741, "Աննա Տեր-Ավետիքյան", "Արաբկիրի 38-րդ", "anna-ter-avetikyan-street"),
        (737, "Հենրիկ Մալյան", "Արաբկիրի 45-րդ", "henrik-malyan-street"),
        (737, "Սոս Սարգսյան", "Արաբկիրի 47-րդ", "sos-sargsyan-street"),
        (770, "Արա Հարությունյան", "Նորքի 6-րդ", "ara-harutyunyan-street"),
        (769, "Սուրեն Սաֆարյան", "Նորքի 10-րդ", "suren-safaryan-street"),
        (768, "Թերեզա Միրզոյան", "Նորքի 1-ին", "tereza-mirzoyan-street"),
        (767, "Պարիս Հերունու", "Դավթաշենի 2-րդ", "paris-heruni-street"),
        (758, "Ֆրունզե Դովլաթյան", "Ներքին Շենգավիթի 6-րդ", "frunze-dovlatyan-street"),
        (788, "Արփենիկ Նալբանդյան", "Նորքի 11-րդ", "arpenik-nalbandyan-street"),
        (787, "Այծեմնիկ Ուրարտուի", "Նորքի 13-րդ", "aytsemnik-urartu-street"),
        (786, "Էլվինա Մակարյան", "Ներքին Շենգավիթի 10-րդ", "elvina-makaryan-street"),
        (785, "Երեմ Վարդանյան", "Նորքի 4-րդ", "yerem-vardanyan-street"),
        (830, "Լևոն Հայրապետյան", "Ներքին Շենգավիթի 4-րդ", "levon-hayrapetyan-street"),
        (829, "Սահակ Պարթևի", "Սիլիկյան 10-րդ", "sahak-partev-street"),
        (828, "Եվգենի Բայբուրդյան", "Ներքին Շենգավիթի 8-րդ", "evgeny-bayburdyan-street"),
        (827, "Ստեփան և Ռուզան Քյուրքչյաններ", "Նորքի 15-րդ", "nork-15th-street"),
        (826, "Բենիկ Պետրոսյան", "Ներքին Շենգավիթի 3-րդ", "benik-petrosyan-street"),
        (825, "Նորայր Կարգանյան", "Ներքին Շենգավիթի 2-րդ", "norayr-karganyan-street"),
        (824, "Մկրտիչ Սեդրակյան", "Ներքին Շենգավիթի 5-րդ", "mkrtich-sedrakyan-street"),
        (814, "Վախթանգ Անանյան", "Շահումյանի 16-րդ", "vakhtang-ananyan-street"),
        (813, "Վազգեն Առաջին Վեհափառի", "Կասյան", "vazgen-i-street"),
        (40, "Կորյուն Հակոբյան", "Ներքին Շենգավիթի 7-րդ", "koryun-hakobyan-street"),
        (39, "Յուրի Երզնկյան", "Դավթաշենի 7-րդ", "davtashen-7th-street"),
        (73, "Ազատ Շերենցի", "Դավթաշենի 8-րդ", "davtashen-8th-street"),
        (72, "Պերճ Զեյթունցյան", "Քանաքեռի 2-րդ", "kanaker-2nd-street"),
        (72, "Աղասի Այվազյան", "Քանաքեռի 3-րդ", "kanaker-3rd-street"),
        (72, "Ղուկաս Սիրունյան", "Քանաքեռի 8-րդ", "kanaker-8th-street"),
        (125, "Մկրտիչ Սարգսյան", "Քանաքեռի 14-րդ", "mkrtich-sargsyan-street"),
        (206, "Աշոտ Ղուլյան", "Շահումյանի 6-րդ", "shahumyan-6th-street"),
    ],
)
def test_a_street_the_council_renamed_is_found_by_both_names(
    directory: Directory, decision: int, new: str, old: str, slug: str
) -> None:
    """LUY-144, LUY-146, LUY-149: the whole streets renamed since 2010, as the council's decisions
    write them; ENA may use either name for years. With an initial the street is one of those it may
    mean."""
    assert directory.sure(f"{new} փողոց") == slug
    assert directory.sure(f"{old.upper()} փող.") == slug
    first, *rest = new.split()
    if rest:
        found = [street for street, _ in directory.match(f"{first[0]}. {' '.join(rest)} փ.")]
        assert slug in found


@pytest.mark.parametrize(
    ("name", "slugs"),
    [
        ("Խորեն Պալյան փողոց, 1-ին նրբանցք", ["silikyan-block-4th-street-1st-lane"]),
        ("Գուրգեն Դալիբալթայան փողոց 2-րդ նրբանցք", ["davtashen-1st-street-2nd-lane"]),
        ("Կարեն Սմբատյան փ. 3-րդ նրբ.", ["shahumyan-4th-street-3rd-lane"]),
        ("Վլադիլեն Բալյան փ. 1-ին նրբ.", ["fuchik-street-1st-lane"]),
        ("Վ. Ենգիբարյան փ. 5-րդ փակուղի", ["noragavit-1st-street-5th-dead-end"]),
        # ENA calls these dead ends lanes; the council, OSM or ENA differ on the next ones too.
        ("Վ. Ենգիբարյան փ. 5-րդ նրբ.", ["noragavit-1st-street-5th-dead-end"]),
        ("Վահրամ Արիստակեսյան փ. 2 փակ.", ["nerkin-shengavit-11th-street-2nd-dead-end"]),
        ("Արմենուհի Տիգրանյան փ. 1 փակ.", ["nerkin-shengavit-14th-street-1st-dead-end"]),
        ("Վահրամ Արիստակեսյան փ. 2 նրբ.", ["nerkin-shengavit-11th-street-2nd-dead-end"]),
        ("Արմենուհի Տիգրանյան փ. 1 նրբ.", ["nerkin-shengavit-14th-street-1st-dead-end"]),
        ("Ներքին Շենգավիթի 14 փ. 1 նրբ.", ["nerkin-shengavit-14th-street-1st-dead-end"]),
        ("Պերճ Զեյթունցյան փողոց, 1-ին նրբանցք", ["kanaker-2nd-street-2nd-lane"]),
        ("Քանաքեռի 2-րդ փողոց 1-ին նրբանցք", ["kanaker-2nd-street-2nd-lane"]),
        ("Արա Հարությունյան փողոցի 2-րդ նրբանցք", ["ara-harutyunyan-street-2nd-lane"]),
        ("Այծեմնիկ Ուրարտուի փողոց, 1-ին նրբանցք", ["aytsemnik-urartu-street-1st-lane"]),
        ("Բուժաշխատողների փողոց, 1-ին նրբանցք", ["nork-17th-street-1st-lane"]),
        ("Լուսինե Զաքարյան փ. 1 նրբ.", ["nork-7th-street-1st-lane"]),
        ("Գևորգ Ջահուկյան փ. 1 նրբ.", ["aygestan-11th-street-1st-lane"]),
        ("Գևորգ Ջահուկյան փ. փակ.", ["aygestan-11th-street-dead-end"]),
        ("Արմեն Խոստիկյան փ. 1 նրբ.", ["nerkin-shengavit-12th-street-dead-end"]),
        ("Արմեն Խոստիկյան փ. փակ.", ["nerkin-shengavit-12th-street-dead-end"]),
        ("Ներքին Շենգավիթի 12 փ. 1 նրբ.", ["nerkin-shengavit-12th-street-dead-end"]),
        # The council's lane is OSM's 1st dead end, and its 1st dead end either of OSM's two.
        ("Աշոտ Ղուլյան փողոց, 1-ին նրբանցք", ["shahumyan-6th-street-1st-dead-end"]),
        ("Շահումյանի 6 փ. 1 նրբ.", ["shahumyan-6th-street-1st-dead-end"]),
        ("Աշոտ Ղուլյան փ. 2 փակ.", ["shahumyan-6th-street-2nd-dead-end"]),
        (
            "Աշոտ Ղուլյան փողոց, 1-ին փակուղի",
            ["shahumyan-6th-street-1st-dead-end", "shahumyan-6th-street-2nd-dead-end"],
        ),
        # Decision 585 makes one lane of two.
        (
            "Գուրգեն Էդիլյան փողոց 1-ին նրբանցք",
            ["avan-6th-street-1st-lane", "avan-6th-street-2nd-lane"],
        ),
    ],
)
def test_the_lanes_of_a_renamed_street_are_found_by_its_new_name(
    directory: Directory, name: str, slugs: list[str]
) -> None:
    assert [street for street, _ in directory.match(name)] == slugs


@pytest.mark.parametrize(
    ("decision", "name", "slug", "district"),
    [
        (372, "Օֆելյա Համբարձումյան", "ofelya-hambardzumyan-street", "davtashen"),
        (489, "Էդուարդ Ավագյան", "eduard-avagyan-street", "avan"),
        (489, "Բորիս Մեհրաբյան", "boris-mehrabyan-street", "avan"),
        (489, "Տաթևիկ Սազանդարյան", "tatevik-sazandaryan-street", "davtashen"),
        (489, "Վարդգես Պետրոսյան", "vardges-petrosyan-street", "malatia-sebastia"),
        (489, "Դավիթ Համբարձումյան", "ulnetsi-rubinyants-highway", "kanaker-zeytun"),
        (576, "Համլետ Թամազյան", "hamlet-tamazyan-street", "kanaker-zeytun"),
        (675, "Սերգեյ Համբարձումյան", "sergey-hambardzumyan-street", "arabkir"),
        (675, "Կամո Ուդումյան", "kamo-udumyan-street", "arabkir"),
        (675, "Հովհաննես Զանազանյան", "hovhannes-zanazanyan-street", "arabkir"),
        (675, "Սերգեյ Աղաջանյան", "sergey-aghajanyan-street", "nor-nork"),
        (675, "Ռեգինա Ղազարյան", "regina-ghazaryan-street", "nork-marash"),
        (675, "Մարկոս Գրիգորյան", "markos-grigoryan-street", "nork-marash"),
        (675, "Վլադիմիր Մսրյան", "vladimir-msryan-street", "nork-marash"),
        (489, "Ս. Լուկաշինի 4-րդ", "lukashin-4th-street", "ajapnyak"),
        (489, "Լուկաշինի 5-րդ", "lukashin-5th-street", "ajapnyak"),
        (489, "Ս. Լուկաշինի 1-ին", "lukashin-1st-street", "ajapnyak"),
        (489, "Ներքին Չարբախի 16-րդ", "nerkin-charbakh-16th-street", "shengavit"),
        (489, "Ներքին Չարբախի 20-րդ", "nerkin-charbakh-20th-street", "shengavit"),
        (489, "Ներքին Չարբախի 21-րդ", "nerkin-charbakh-21st-street", "shengavit"),
        (489, "Ներքին Չարբախի 26-րդ", "nerkin-charbakh-26th-street", "shengavit"),
        (584, "Նուբարաշենի 21-րդ", "nubarashen-21st-street", "nubarashen"),
        (675, "Նորագավիթի 15-րդ", "noragavit-15th-street", "shengavit"),
        # 2010 to 2021 (LUY-149): the Vahagni block's first.
        *(
            (420, name, f"{slug}-street", "ajapnyak")
            for name, slug in {
                "Արարատի": "ararat",
                "Արա լեռ": "ara-ler",
                "Ներսես Շնորհալու": "nerses-shnorhali",
                "Սիամանթոյի": "siamanto",
                "Ռուբեն Զարդարյան": "ruben-zardaryan",
                "Ռուբեն Սևակի": "ruben-sevak",
                "Լևոն Շանթի": "vahan-teryan",
                "Հովհաննես Երզնկացու": "hovhannes-yerznkatsi",
                "Ղևոնդ Ալիշանի": "ghevond-alishan",
                "Գրիգոր Տաթևացու": "grigor-tatevatsi",
                "Արաքսի": "araks",
                "Քասախի": "kasakh",
                "Արփայի": "arpa",
                "Վեդիի": "vedi",
                "Մեղրիի": "meghri",
                "Որոտանի": "vorotan",
                "Դեբեդի": "debed",
                "Հատիսի": "hatis",
                "Բազումի": "bazum",
                "Սիփանի": "sipan",
                "Նեմրութի": "nemrut",
                "Վարագայի": "varaga",
                "Գանձասարի": "gandzasar",
                "Գեղամա լեռների": "geghama-mountains",
            }.items()
        ),
        (151, "Սամվել Գևորգյան", "samvel-gevorgyan-street", "davtashen"),
        (459, "Գրիգոր Հարությունյան", "grigor-harutyunyan-street", "kentron"),
        (489, "Անրի Վերնոյի", "henri-verneuil-street", "kentron"),
        (28, "Անտոն Քոչինյանի", "anton-kochinyan-street", "kentron"),
        (146, "Կարեն Դեմիրճյանի", "karen-demirchyan-street", "kentron"),
        (396, "Ոսկերիչների", "voskerichner-street", "kentron"),
        (395, "Գալոյան եղբայրների", "galoyan-brothers-street", "kentron"),
        (536, "Ջահանգիր աղայի", "jahangir-agha-street", "avan"),
        (622, "Նորքի 2-րդ", "nork-2nd-street", "nork-marash"),
        (724, "Նորքի", "nork-street", "nork-marash"),
        (72, "Լեոնիդ Ազգալդյան", "leonid-azgaldyan-street", "kentron"),
        (65, "Մոնթե Մելքոնյան", "monte-melkonyan-avenue", "ajapnyak"),
        (64, "Սերգեյ Փարաջանովի", "sergey-parajanov-street", "kentron"),
        (63, "Հնդկաստանի", "india-street", "kentron"),
        (24, "Ռաֆայել Լեմկինի", "raphael-lemkin-street", "kentron"),
        (191, "Գոհար Գասպարյան", "gohar-gasparyan-street", "kentron"),
        (400, "Հրանտ Վարդանյան", "hrant-vardanyan-street", "shengavit"),
        # 2022 to 2024 (LUY-146).
        (518, "Լևոն Ներսիսյան", "levon-nersisyan-street", "kanaker-zeytun"),
        (559, "Ալեքսանդր Միքայելյան", "aleksandr-mikayelyan-street", "nor-nork"),
        (588, "Արտաշես Քալանթարյան", "artashes-kalantaryan-street", "malatia-sebastia"),
        (607, "Արտեմի Այվազյան", "verin-antarayin-street", "kentron"),
        (607, "Էդվարդ Միրզոյան", "eduard-mirzoyan-street", "kentron"),
        (607, "Կոնստանտին Օրբելյան", "konstantin-orbelyan-street", "kentron"),
        (607, "Ալեքսանդր Հարությունյան", "aleksandr-harutyunyan-street", "kentron"),
        (607, "Էդգար Հովհաննիսյան", "edgar-hovhannisyan-street", "kentron"),
        (790, "Մետաքսյա Սիմոնյան", "metaksia-simonyan-street", "ajapnyak"),
        (789, "Վարդուհի Վարդերեսյան", "varduhi-varderesyan-street", "ajapnyak"),
        (126, "Էմիլ Դիլանյան", "emil-dilanyan-street", "nork-marash"),
        (124, "Հովհաննես Բադալյան", "hovhannes-badalyan-street", "kentron"),
    ],
)
def test_a_street_the_council_named_for_the_first_time_is_found(
    directory: Directory, decision: int, name: str, slug: str, district: str
) -> None:
    """LUY-145, LUY-146, LUY-149, D-072: an entry, or an alias where OSM has all of the road by
    another name."""
    assert directory.sure(f"{name} փողոց") == slug
    assert directory.sure(f"{name.upper()} փող.") == slug
    assert ("yerevan", district) in read_directory().links["yerevan", slug]


def test_a_square_a_block_and_the_gurzadyans(directory: Directory) -> None:
    """LUY-146: decisions 761-Ն, 654-Ա and 606-Ն."""
    assert directory.sure("Եգիպտոսի հրապարակ") == "egypt-square"
    assert directory.sure("«Դեֆանս Հաուզինգ» թաղամաս") == "defanse-housing-block"
    for name in ("Գրիգոր և Սարգիս Գուրզադյանների փողոց", "ԼԻՍԻՆՅԱՆ փող."):
        assert directory.sure(name) == "grigor-and-sargis-gurzadyan-street", name


def test_the_squares_the_block_and_the_passage_of_2010_to_2021(directory: Directory) -> None:
    """LUY-149: decisions 14-Ն, 67-Ն, 216-Ա, 554-Ն and 459-Ա. The square of 124-Ա is no entry: a
    text without a type word («ՀԵՐԱՑՈՒ 4») would no longer be the street's, surely."""
    for name, slug in {
        "Արգենտինայի Հանրապետության հրապարակ": "argentina-square",
        "Արգենտինայի հրապարակ": "argentina-square",
        "Եվրոպայի հրապարակ": "europe-square",
        "«Վահագնի» թաղամաս": "vahagni-block",
        "Պավել Սաֆյանի անցուղի": "pavel-safyan-passage",
        "Դ. Դեմիրճյանի փող. փակուղի": "grigor-harutyunyan-street",
    }.items():
        assert directory.sure(name) == slug, name
    for name in ("Մ. ՀԵՐԱՑՈՒ փող.", "ՀԵՐԱՑՈՒ", "Մխիթար Հերացու"):
        assert directory.sure(name) == "mkhitar-heratsi-street", name
    # A part of Melkumov Street is Samvel Gevorgyan's 1st lane: no alias (D-072).
    assert directory.match("Սամվել Գևորգյան փ. 1 նրբ.") == []


def test_a_name_whose_road_has_another_since(directory: Directory) -> None:
    """LUY-149: OSM's Hrazdan Street in the Vahagni block is Kasakh Street, and most houses of
    Dzorap Street stand on India Street: the old name is possibly either."""
    assert directory.match("ՀՐԱԶԴԱՆԻ փող.") == [
        ("hrazdan-street", How.NAME),
        ("kasakh-street", How.ALIAS),
    ]
    assert directory.match("ՁՈՐԱՓԻ փող.") == [
        ("dzorap-street", How.NAME),
        ("india-street", How.ALIAS),
    ]
    # Hrant Vardanyan's until 2021-06-22, Nerkin Shengavit's 9th since: ENA may mean either.
    assert directory.match("ՇԱՀԱՄԻՐՅԱՆՆԵՐԻ փող.") == [
        ("shahamiryanner-street", How.NAME),
        ("hrant-vardanyan-street", How.ALIAS),
    ]


def test_a_first_street_is_not_vazgen_the_firsts(directory: Directory) -> None:
    """LUY-146's review: «Առաջին» was taken for the surname of «Վազգեն Առաջին», so an area's
    first street, written out, was surely a street of Arabkir (its first lane, Tserents')."""
    for name in ("Առաջին փողոց", "ԱՌԱՋԻՆ փող.", "Առաջին", "առաջին նրբանցք"):
        assert directory.match(name) == [], name
    for name in ("Վազգեն Առաջին փողոց", "ՎԱԶԳԵՆ ԱՌԱՋԻՆ ՎԵՀԱՓԱՌԻ փող.", "ԿԱՍՅԱՆ փող."):
        assert directory.sure(name) == "vazgen-i-street", name


def test_verin_antarayin_is_every_street_it_was_divided_into(directory: Directory) -> None:
    """LUY-146: ENA lists all of the old street by its old name four years after; the parts'
    followers get it, possibly, and each new name is one street."""
    parts = {
        "Կոնստանտին Օրբելյան": "konstantin-orbelyan-street",
        "Ալեքսանդր Հարությունյան": "aleksandr-harutyunyan-street",
        "Էդգար Հովհաննիսյան": "edgar-hovhannisyan-street",
        "Էդվարդ Միրզոյան": "eduard-mirzoyan-street",
        "Հովհաննես Բադալյան": "hovhannes-badalyan-street",
        "Գոհար Գասպարյան": "gohar-gasparyan-street",
        "Արտեմի Այվազյան": "verin-antarayin-street",
    }
    found = directory.match("Վերին Անտառային փ.")
    assert found[0] == ("verin-antarayin-street", How.NAME)
    assert sorted(slug for slug, _ in found) == sorted(parts.values())
    for name, slug in parts.items():
        assert directory.sure(f"{name} փողոց") == slug, name
    assert directory.sure("ԱՆՏԱՌԱՅԻՆ փող.") == "antarayin-street"


def test_aygestans_first_two_streets_are_not_the_ones_osm_names(directory: Directory) -> None:
    """LUY-146: OSM has the 2nd's names on the 1st, and calls the 2nd a dead end of the avenue."""
    for name in ("Այգեստանի 1-ին փողոց", "ԱՅԳԵՍՏԱՆ 1 փող.", "Նիկոլ Աղբալյան փ."):
        assert directory.sure(name) == "nikol-aghbalyan-street", name
    for name in ("Այգեստանի 2-րդ փողոց", "ԱՅԳԵՍՏԱՆ 2 փող.", "Մանուկ Աբեղյան փ."):
        assert directory.sure(name) == "manuk-abeghyan-street", name
    assert directory.match("Սայաթ-Նովայի պողոտա փակուղի") == [
        ("sayat-nova-avenue-dead-end", How.NAME),
        ("manuk-abeghyan-street", How.ALIAS),
    ]


def test_norks_first_street_has_two_roads(directory: Directory) -> None:
    """LUY-146: the register and OSM disagree which road is the 1st street and which the 2nd's
    2nd lane, so the lane's name means both, never surely."""
    for name in ("Նորքի 1-ին փողոց", "ՆՈՐՔԻ 3 փող.", "Թերեզա Միրզոյան փ."):
        assert directory.sure(name) == "tereza-mirzoyan-street", name
    assert directory.match("ՆՈՐՔԻ 2 փող. 2 նրբ.") == [
        ("nork-2nd-street-2nd-lane", How.NAME),
        ("tereza-mirzoyan-street", How.ALIAS),
    ]
    assert directory.sure("ՆՈՐՔԻ 2 փող.") == "nork-2nd-street"


def test_the_dzor_blocks_streets_are_not_kharberds_of_the_same_number(
    directory: Directory,
) -> None:
    """LUY-145, LUY-152: the council's name, the register's and ENA's likely one; the 8th is OSM's
    way, and no source has a 5th or 6th."""
    for n, slug in {
        1: "kharberd-dzor-block-1st-street",
        2: "kharberd-dzor-block-2nd-street",
        3: "kharberd-dzor-block-3rd-street",
        4: "kharberd-dzor-block-4th-street",
        7: "kharberd-dzor-block-7th-street",
        8: "kharberd-dzor-street",
        9: "kharberd-dzor-block-9th-street",
        10: "kharberd-dzor-block-10th-street",
    }.items():
        ordinal = f"{n}-{'ին' if n == 1 else 'րդ'}"
        for name in (
            f"Նոր Խարբերդի այգեգործական տարածքի Ձորի թաղամասի {ordinal} փողոց",
            f"Նոր Խարբերդ այգեգործական տարածքի Ձոր թաղամասի {ordinal} փողոց",
            f"ՆՈՐ ԽԱՐԲԵՐԴ ՁՈՐԻ թաղ. {n} փող.",
            f"Ձորի թաղամասի {ordinal} փողոց",
        ):
            assert directory.sure(name) == slug, name
        ending = {1: "st", 2: "nd", 3: "rd"}.get(n, "th")
        assert directory.sure(f"Նոր Խարբերդ {n} փողոց") == f"kharberd-{n}{ending}-street"
    for n in (5, 6):
        assert directory.match(f"Նոր Խարբերդ Ձորի թաղամասի {n}-րդ փողոց") == []
    assert directory.sure("Նոր Խարբերդի այգեգործական տարածքի Ձորի թաղամաս") == "kharberd-dzor-block"


def test_kharberds_ajapnyak_block_and_the_districts_old_streets(directory: Directory) -> None:
    """LUY-152: the 1st street is all of OSM's «Աջափնյակ փողոց Խարբերդ». The district of that name
    had a 1st and a 7th street of its own until 1966: the short name of the 1st is both's."""
    for area in ("Նոր Խարբերդ", "Նոր Խարբերդի այգեգործական տարածքի"):
        for name, slug in {
            "Աջափնյակ թաղամաս": "kharberd-ajapnyak-block",
            "Աջափնյակ թաղամասի 1-ին փողոց": "ajapnyak-street-kharberd",
            "Աջափնյակ փողոց": "ajapnyak-street-kharberd",
            "Աջափնյակ թաղամասի 2-րդ փողոց": "kharberd-ajapnyak-block-2nd-street",
        }.items():
            assert directory.sure(f"{area} {name}") == slug, (area, name)
    for name in ("ԱՋԱՓՆՅԱԿԻ 1 փող.", "Աջափնյակ թաղամասի 1-ին փողոց"):
        assert directory.match(name) == [
            ("ajapnyak-street-kharberd", How.ALIAS),
            ("arzumanyan-street", How.ALIAS),
        ]
    assert directory.sure("Աջափնյակի 7-րդ փողոց") == "sisakyan-street"


def test_kharberds_named_streets_answer_to_every_form_of_nor_kharberd(
    directory: Directory,
) -> None:
    """LUY-152: only the numbered ones did (D-063); the city writes «Նոր Խարբերդի այգեգործական
    տարածքի Կենտրոնական փողոց». A bare name stays the street's elsewhere."""
    for name, slug in {
        "Կենտրոնական": "kentronakan-street-kharberd",
        "Անտառային": "kharberd-antarayin-street",
        "Եղբայրության": "yeghbayrutyan-street",
        "Միքայել Նալբանդյան": "mikayel-nalbandyan-street-kharberd",
        "Նալբանդյան": "mikayel-nalbandyan-street-kharberd",
        "Ձորի": "kharberd-dzor-street",
    }.items():
        for area in (
            "Նոր Խարբերդ",
            "Նոր Խարբերդ այգեգործական",
            "Նոր Խարբերդի այգեգործական տարածքի",
        ):
            assert directory.sure(f"{area} {name} փողոց") == slug, (area, name)
            assert directory.sure(f"{area} {name} փող.".upper().replace("ՓՈՂ.", "փող.")) == slug
    assert directory.sure("ՆԱԼԲԱՆԴՅԱՆ փող.") == "nalbandyan-street"
    assert directory.sure("ԱՆՏԱՌԱՅԻՆ փող.") == "antarayin-street"
    assert directory.match("Մ. ՆԱԼԲԱՆԴՅԱՆ փող.") == [("nalbandyan-street", How.SURNAME)]
    assert directory.match("ԿԵՆՏՐՈՆԱԿԱՆ փող.") == []


def test_the_way_osm_calls_a_lane_of_noragavits_13th_street(directory: Directory) -> None:
    """LUY-145: it is the 15th street, and the lane's name now another road's: until ENA writes
    the new names, the lane's means either of them, never surely."""
    both = ["noragavit-13th-street-1st-lane", "noragavit-15th-street"]
    for name in ("Նորագավիթի 13-րդ փողոց, 1-ին նրբանցք", "ՆՈՐԱԳԱՎԻԹ 13 փող. նրբ."):
        assert [street for street, _ in directory.match(name)] == both, name
        assert directory.sure(name) is None
    assert directory.sure("Նորագավիթ 13-րդ փողոց") == "noragavit-13th-street"


def test_the_misspelt_neighbour_of_pirumyanner_street(directory: Directory) -> None:
    """LUY-145: OSM's way «Պիրումյանների» is Ofelya Hambardzumyan Street, but the misspelling
    still means Pirumyanner Street."""
    for name in ("Պիրումյանների փողոց", "Փիրումյաններ փողոց", "ՓԻՐՈՒՄՅԱՆՆԵՐԻ փող."):
        assert directory.sure(name) == "pirumyanner-street"


@pytest.mark.parametrize("number", range(1, 17))
def test_nor_shengavit_is_nerkin_shengavit(directory: Directory, number: int) -> None:
    """LUY-150: ENA's name since December 2026, whatever the street is called today."""
    ordinal = "1-ին" if number == 1 else f"{number}-րդ"
    meant = directory.match(f"Ներքին Շենգավիթ {ordinal} փողոց")
    assert meant
    for name in (f"Նոր Շենգավիթ {ordinal} փողոց", f"ՆՈՐ ՇԵՆԳԱՎԻԹԻ {number} փող."):
        assert {s for s, _ in directory.match(name)} == {s for s, _ in meant}, name


def test_haghtanaks_vardanyan_street_takes_no_initial(directory: Directory) -> None:
    """LUY-150: an alias that began with the block's name made «Հ. Վարդանյան» this street too."""
    assert directory.sure("ՀԱՂԹԱՆԱԿԻ ՎԱՐԴԱՆՅԱՆ փող.") == "vardanyan-street"
    assert directory.sure("Հ. Վարդանյան փողոց") == "hrant-vardanyan-street"
    assert directory.sure("ՀԱՂԹԱՆԱԿԻ փող.") == "haghtanak-block"
    # Nor is the block its surname (review): these are the block, possibly, as before.
    for name in ("Վ. ՀԱՂԹԱՆԱԿԻ փող.", "Ն.ՀԱՂԹԱՆԱԿ", "Դ.ՀԱՂԹԱՆԱԿԻ փող."):
        assert directory.sure(name) is None, name
        assert "haghtanak-block" in [slug for slug, _ in directory.match(name)], name


def test_a_numbered_area_alone_is_no_summer_houses(directory: Directory) -> None:
    """LUY-150's review: «տար.» ends ENA's name of the summer houses, and «ՆՈՐ ԱՐԵՇ, 2 տար. 7»
    was surely theirs."""
    assert directory.match("1 տար.") == directory.match("2 տար.") == []
    assert directory.sure("ՀԱՂԹԱՆԱԿԻ ԱՄԱՌԱՆՈՑԱՅԻՆ 1 տար.") == "1st-dacha-block"
    assert directory.sure("ՀԱՂԹԱՆԱԿԻ ԱՄԱՌԱՆՈՑԱՅԻՆ 2 տար.") == "2nd-dacha-block"


# --- Database -----------------------------------------------------------------------------------
def test_load_matcher_reads_one_citys_armenian_names(db: SQLAlchemy) -> None:
    seed_addresses(db.session)
    cities = dict(iter(db.session.execute(sa.select(City.slug, City.id))))
    village = City(
        slug="norashen-ararat", name_hy="Նորաշեն", kind=SettlementKind.VILLAGE, marz=Marz.ARARAT
    )
    db.session.add(Street(city=village, slug="abovyan-street", name_hy="Աբովյան փողոց"))
    db.session.flush()
    in_yerevan = sa.select(Street.slug, Street.id).where(Street.city_id == cities["yerevan"])
    by_slug = dict(iter(db.session.execute(in_yerevan)))
    for name, language, source in (
        ("Գործկոմի փողոց", Language.HY, AliasSource.ENA),
        ("Xyz Street", Language.EN, AliasSource.ENA),
    ):
        db.session.add(
            StreetAlias(
                street_id=by_slug["aghayan-street"], name=name, language=language, source=source
            )
        )
    db.session.flush()
    streets = load_matcher(db.session, cities["yerevan"])
    assert ids(streets.match("ԱԲՈՎՅԱՆ փող.")) == [by_slug["abovyan-street"]]
    assert ids(streets.match("ԳՈՐԾԿՈՄԻ փող.")) == [by_slug["aghayan-street"]]
    assert ids(streets.match("ՁՈՐԱՓԻ փող.")) == [by_slug["dzorap-street"], by_slug["india-street"]]
    assert streets.match("Xyz Street") == ()  # Armenian names only
    assert len(load_matcher(db.session, village.id).match("ԱԲՈՎՅԱՆ փող.")) == 1
    assert load_matcher(db.session, village.id).match("ԱՂԱՅԱՆ փող.") == ()
