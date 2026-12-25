"""The directory seed (LUY-016): `flask seed-addresses`, `luyska.addresses.seed`."""

import json
from collections.abc import Callable
from typing import Any

import pytest
import sqlalchemy as sa
from flask import Flask
from flask_sqlalchemy import SQLAlchemy

from luyska.addresses import seed
from luyska.addresses.normalize import normalize_name
from luyska.addresses.seed import SeedError, Synced, read_directory, seed_addresses
from luyska.languages import Language
from luyska.models import (
    AliasSource,
    City,
    District,
    Marz,
    Place,
    SettlementKind,
    Street,
    StreetAlias,
    User,
    address,
    street_district,
)

TABLES = [model.__table__ for model in (City, District, Street, StreetAlias)] + [street_district]
YEREVAN = {
    "name_hy": "Երևան",
    "name_ru": "Ереван",
    "name_en": "Yerevan",
    "kind": "city",
    "marz": "yerevan",
}
ABOVYAN = {
    "name_hy": "Աբովյան փողոց",
    "name_ru": "улица Абовяна",
    "name_en": "Abovyan Street",
    "districts": ["kentron"],
    "aliases_hy": ["Աստաֆյան փողոց"],
    "aliases_ru": ["улица Астафьева"],
}
KOMITAS = {
    "name_hy": "Կոմիտասի պողոտա",
    "name_ru": "проспект Комитаса",
    "name_en": "Komitas Avenue",
    "districts": ["arabkir", "kentron"],
}
STREETS = {"abovyan-street": ABOVYAN, "komitas-avenue": KOMITAS}
DISTRICTS = {
    "arabkir": {"name_hy": "Արաբկիր", "name_ru": "Арабкир", "name_en": "Arabkir"},
    "kentron": {"name_hy": "Կենտրոն", "name_ru": "Кентрон", "name_en": "Kentron"},
}


def directory(
    streets: dict[str, Any] = STREETS,
    districts: dict[str, Any] = DISTRICTS,
    settlements: dict[str, Any] | None = None,
    **more: dict[str, Any],
) -> seed.Directory:
    """`more`: the street files of other settlements, by slug with "_" for "-"."""
    texts = {
        "settlements.json": json.dumps(settlements or {"yerevan": YEREVAN}),
        "yerevan_streets.json": json.dumps({"districts": districts, "streets": streets}),
    }
    for slug, content in more.items():
        texts[f"{slug.replace('_', '-')}_streets.json"] = json.dumps(content)
    return read_directory(texts)


def snapshot(db: SQLAlchemy) -> dict[str, list[tuple[Any, ...]]]:
    """Every row of the address tables, ids included."""
    return {
        table.name: sorted(map(tuple, db.session.execute(sa.select(table))), key=repr)
        for table in TABLES
    }


def street(db: SQLAlchemy, slug: str) -> Street:
    return db.session.scalars(sa.select(Street).where(Street.slug == slug)).one()


def aliases(db: SQLAlchemy, slug: str) -> set[tuple[str, str, str, str]]:
    return {(a.name, a.norm, a.language, a.source) for a in street(db, slug).aliases}


def test_the_package_directory_loads_and_a_second_run_changes_nothing(
    app: Flask, db: SQLAlchemy
) -> None:
    """Through the command, from the installed package's files."""
    files = read_directory()
    first = app.test_cli_runner().invoke(args=["seed-addresses"])
    assert first.exit_code == 0, first.output
    loaded = snapshot(db)
    assert [len(loaded[name]) for name in ("city", "district", "street")] == [1, 12, 1406]
    assert len(loaded["street_alias"]) == sum(map(len, files.aliases.values())) > 250
    assert len(loaded["street_district"]) == sum(map(len, files.links.values())) > 1406
    assert "street: 1406 in the directory, 1406 added, 0 changed, 0 removed" in first.stdout

    second = app.test_cli_runner().invoke(args=["seed-addresses"])
    assert second.exit_code == 0, second.output
    assert snapshot(db) == loaded  # the same rows, not just as many
    assert "street: 1406 in the directory, 0 added, 0 changed, 0 removed" in second.stdout
    assert "kept" not in second.stdout

    city = db.session.scalars(sa.select(City)).one()
    assert (city.slug, city.kind, city.marz) == ("yerevan", SettlementKind.CITY, Marz.YEREVAN)
    assert (city.name_hy, city.name_ru, city.name_en) == ("Երևան", "Ереван", "Yerevan")
    # A block and a metro station are streets whose name carries the type word.
    assert street(db, "nor-nork-1st-block").name_hy == "Նոր Նորքի 1-ին զանգված"
    assert db.session.scalar(
        sa.select(sa.func.count()).select_from(Street).where(Street.name_en.endswith(" Station"))
    )


def test_rows_names_links_and_aliases(db: SQLAlchemy) -> None:
    synced = seed_addresses(db.session, directory())
    assert synced == (
        Synced("city", 1, 1),
        Synced("district", 2, 2),
        Synced("street", 2, 2),
        Synced("street_district", 3, 3),
        Synced("street_alias", 2, 2),
    )
    komitas = street(db, "komitas-avenue")
    assert (komitas.name_ru, komitas.norm_ru) == ("проспект Комитаса", "проспект комитаса")
    assert komitas.city.slug == "yerevan"
    assert {d.slug for d in komitas.districts} == {"arabkir", "kentron"}
    assert aliases(db, "abovyan-street") == {
        ("Աստաֆյան փողոց", "աստաֆյան փողոց", Language.HY, AliasSource.DIRECTORY),
        ("улица Астафьева", "улица астафьева", Language.RU, AliasSource.DIRECTORY),
    }


def test_a_changed_directory_updates_rows_in_place(db: SQLAlchemy) -> None:
    seed_addresses(db.session, directory())
    ids = {slug: street(db, slug).id for slug in STREETS}
    renamed = ABOVYAN | {
        "name_hy": "Խաչատուր Աբովյանի փողոց",
        "name_ru": None,
        "districts": ["arabkir"],
        "aliases_hy": ["Աբովյան փողոց"],
        "aliases_ru": [],
    }
    synced = seed_addresses(db.session, directory(STREETS | {"abovyan-street": renamed}))
    assert synced == (
        Synced("city", 1, 0),
        Synced("district", 2, 0),
        Synced("street", 2, 0, changed=1),
        Synced("street_district", 3, 1, removed=1),
        Synced("street_alias", 1, 1, removed=2),
    )
    assert {slug: street(db, slug).id for slug in STREETS} == ids  # places refer to them
    abovyan = street(db, "abovyan-street")
    assert (abovyan.name_hy, abovyan.norm_hy) == (
        "Խաչատուր Աբովյանի փողոց",
        "խաչատուր աբովյանի փողոց",
    )
    assert (abovyan.name_ru, abovyan.norm_ru) == (None, None)
    assert [d.slug for d in abovyan.districts] == ["arabkir"]
    assert {name for name, *_ in aliases(db, "abovyan-street")} == {"Աբովյան փողոց"}


def test_what_left_the_directory_stays_and_is_reported(app: Flask, db: SQLAlchemy) -> None:
    seed_addresses(db.session, directory())
    abovyan, kentron = (
        street(db, "abovyan-street"),
        db.session.scalars(sa.select(District).where(District.slug == "kentron")).one(),
    )
    user = User(telegram_id=1, language=Language.HY)
    db.session.add(Place(user=user, city_id=abovyan.city_id, street_id=abovyan.id))
    db.session.commit()
    before = snapshot(db)
    smaller = directory(
        {"komitas-avenue": KOMITAS | {"districts": ["arabkir"]}}, {"arabkir": DISTRICTS["arabkir"]}
    )
    _, districts, streets, links, alias = seed_addresses(db.session, smaller)
    assert districts.left == ("yerevan/kentron",)
    assert streets.left == ("yerevan/abovyan-street",)
    assert (links.removed, alias.removed) == (1, 0)
    after = snapshot(db)
    assert (after["street"], after["street_alias"]) == (before["street"], before["street_alias"])
    assert street(db, "abovyan-street").districts == [kentron]

    result = app.test_cli_runner().invoke(args=["seed-addresses"])  # the package's directory
    assert result.exit_code == 0, result.output


def test_the_command_lists_what_it_kept(app: Flask, db: SQLAlchemy) -> None:
    old = {"gone-street": ABOVYAN | {"name_hy": "Անհետացած փողոց"}}
    seed_addresses(db.session, directory(old, DISTRICTS))
    result = app.test_cli_runner().invoke(args=["seed-addresses"])
    assert "  no longer in the directory, kept: yerevan/gone-street\n" in result.stdout


def test_aliases_of_other_sources_stay(db: SQLAlchemy) -> None:
    seed_addresses(db.session, directory({"abovyan-street": ABOVYAN | {"aliases_hy": []}}))
    learned = [
        ("ԱՍՏԱՖՅԱՆ ՓՈՂՈՑ", Language.HY, AliasSource.ENA),  # the directory's spelling, soon
        ("Abovian", Language.EN, AliasSource.MANUAL),
    ]
    street(db, "abovyan-street").aliases += [
        StreetAlias(name=name, language=language, source=source)
        for name, language, source in learned
    ]
    db.session.commit()
    seed_addresses(db.session, directory())
    expected = [*learned, ("улица Астафьева", Language.RU, AliasSource.DIRECTORY)]
    assert {(n, lang, s) for n, _, lang, s in aliases(db, "abovyan-street")} == set(expected)
    seed_addresses(db.session, directory({"abovyan-street": ABOVYAN | {"aliases_ru": []}}))
    assert {(n, lang, s) for n, _, lang, s in aliases(db, "abovyan-street")} == set(learned)


def test_a_streets_own_names_are_not_aliases(db: SQLAlchemy) -> None:
    entry = ABOVYAN | {"aliases_hy": ["ԱԲՈՎՅԱՆ փողոց", "Հին փողոց", "հին  փողոց"]}
    seed_addresses(db.session, directory({"abovyan-street": entry}))
    assert {name for name, *_ in aliases(db, "abovyan-street")} == {"Հին փողոց", "улица Астафьева"}


def test_a_run_after_a_change_of_normalize_name_rewrites_every_norm(
    db: SQLAlchemy, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Rows the files hold, rows that left them and learned aliases alike; a street renamed in
    the same release gets both. Two aliases whose norms become equal are merged."""
    seed_addresses(db.session, directory(STREETS | {"old-street": KOMITAS | {"aliases_hy": ["Հ"]}}))
    street(db, "old-street").aliases += [
        StreetAlias(name="Կոմիտաս-1", language=Language.HY, source=AliasSource.MANUAL),
        StreetAlias(name="Կոմիտաս 1", language=Language.HY, source=AliasSource.ENA),
    ]
    # Norms that swap places between two aliases: a row-by-row update would hit the constraint.
    street(db, "komitas-avenue").aliases += [
        StreetAlias(name=name, language=Language.HY, source=AliasSource.ENA) for name in "աբ"
    ]
    db.session.commit()

    def changed(name: str) -> str:
        return normalize_name(name).replace("-", " ").translate(str.maketrans("աբ", "բա"))

    monkeypatch.setattr(address, "normalize_name", changed)
    renamed = STREETS | {"abovyan-street": ABOVYAN | {"name_hy": "Նոր-անուն փողոց"}}
    seed_addresses(db.session, directory(renamed))
    db.session.commit()
    assert street(db, "abovyan-street").norm_hy == "նոր բնուն փողոց"
    for model in (City, District, Street):
        for row in db.session.scalars(sa.select(model)):
            for language in Language:
                name = getattr(row, f"name_{language}")
                assert getattr(row, f"norm_{language}") == changed(name), name
    stored = db.session.scalars(sa.select(StreetAlias)).all()
    assert all(alias.norm == changed(alias.name) for alias in stored)
    assert {name for name, *_ in aliases(db, "old-street")} == {"Հ", "Կոմիտաս-1"}
    assert {name for name, *_ in aliases(db, "komitas-avenue")} == {"ա", "բ"}


def test_a_learned_alias_outlives_a_directory_one_on_a_street_that_left(
    db: SQLAlchemy, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review of LUY-016: the older directory alias won the merge, and the next directory that
    held the street again removed it: the learned spelling was lost for good."""
    entry = ABOVYAN | {"aliases_hy": ["Ա-1"], "aliases_ru": []}
    seed_addresses(db.session, directory(STREETS | {"abovyan-street": entry}))
    abovyan = street(db, "abovyan-street")  # a name: the session keeps only weak references
    abovyan.aliases.append(StreetAlias(name="Ա 1", language=Language.HY, source=AliasSource.MANUAL))
    db.session.commit()
    monkeypatch.setattr(address, "normalize_name", lambda n: normalize_name(n).replace("-", " "))
    seed_addresses(db.session, directory({"komitas-avenue": KOMITAS}))
    seed_addresses(db.session, directory(STREETS | {"abovyan-street": entry | {"aliases_hy": []}}))
    assert {(name, source) for name, _, _, source in aliases(db, "abovyan-street")} == {
        ("Ա 1", AliasSource.MANUAL)
    }


def norashen(marz: str, **other: str) -> dict[str, str]:
    return {"name_hy": "Նորաշեն", "name_en": "Norashen", "kind": "village", "marz": marz} | other


def test_villages_of_one_name_keep_distinct_slugs_and_their_own_streets(db: SQLAlchemy) -> None:
    files = directory(
        settlements={
            "yerevan": YEREVAN,
            "norashen-ararat": norashen("ararat"),
            "norashen-aragatsotn": norashen("aragatsotn"),
        },
        norashen_ararat={
            "districts": {},
            "streets": {"abovyan-street": {**ABOVYAN, "districts": []}},
        },
        norashen_aragatsotn={
            "districts": {},
            "streets": {"abovyan-street": {**KOMITAS, "districts": []}},
        },
    )
    for _ in range(2):
        seed_addresses(db.session, files)
    villages = db.session.scalars(sa.select(City).where(City.norm_hy == "նորաշեն")).all()
    assert {(v.slug, v.kind, v.marz) for v in villages} == {
        ("norashen-ararat", SettlementKind.VILLAGE, Marz.ARARAT),
        ("norashen-aragatsotn", SettlementKind.VILLAGE, Marz.ARAGATSOTN),
    }
    named = db.session.execute(
        sa.select(City.slug, Street.name_en)
        .join(Street, Street.city_id == City.id)
        .where(Street.slug == "abovyan-street")
    )
    assert {tuple(row) for row in named} == {
        ("yerevan", "Abovyan Street"),
        ("norashen-ararat", "Abovyan Street"),
        ("norashen-aragatsotn", "Komitas Avenue"),
    }


def test_settlements_of_one_name_need_their_marz_in_the_slug() -> None:
    one = {"norashen": norashen("ararat")}
    two = one | {"norashen-2": norashen("aragatsotn")}
    with pytest.raises(SeedError, match=r"must end in its marz \(-ararat or -aragatsotn\)"):
        directory(settlements={"yerevan": YEREVAN} | two)
    # The first one published keeps its slug; a city and a village of one marz just differ.
    marz = one | {"norashen-aragatsotn": norashen("aragatsotn")}
    directory(settlements={"yerevan": YEREVAN} | marz)
    directory(settlements={"yerevan": YEREVAN} | one | {"norashen-village": norashen("ararat")})


def streets_with(**changes: Any) -> Callable[[], seed.Directory]:
    return lambda: directory({"abovyan-street": ABOVYAN | changes})


@pytest.mark.parametrize(
    ("read", "message"),
    [
        (streets_with(name_hy=" "), "street 'abovyan-street': name_hy must not be blank"),
        (streets_with(name_ru="ы" * 201), "at most 200"),
        (streets_with(aliases_hy=["\u00ad"]), "name must not be blank"),
        (streets_with(aliases_hy="Հին"), "aliases_hy must be a list"),
        (streets_with(districts=["avan"]), "a district that is not in the file"),
        (lambda: directory({"Abovyan": ABOVYAN}), "'Abovyan' is not a slug"),
        (lambda: directory({"a" * 101: ABOVYAN}), "is not a slug"),
        (lambda: directory({"x": {"name_hy": "Ա"}}), "street 'x': 'districts' is missing"),
        (lambda: directory({"x": []}), "street 'x'"),
        (lambda: directory(settlements={"yerevan": YEREVAN | {"marz": "x"}}), "'yerevan': 'x'"),
        (
            lambda: directory(gyumri={"districts": {}, "streets": {}}),
            "gyumri_streets.json: no such",
        ),
        (lambda: read_directory({}), "'settlements.json' is missing"),
        (lambda: read_directory({"settlements.json": '{"a": 1, "a": 2}'}), "repeated key: a"),
        (lambda: read_directory({"settlements.json": "{"}), "settlements.json: "),
    ],
)
def test_bad_files_are_refused(read: Callable[[], seed.Directory], message: str) -> None:
    with pytest.raises(SeedError) as error:
        read()
    assert message in str(error.value)


def test_the_command_fails_without_writing_on_a_bad_file(
    app: Flask, db: SQLAlchemy, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse() -> None:
        raise SeedError("settlements.json: repeated key: a")

    monkeypatch.setattr(seed, "read_directory", refuse)
    result = app.test_cli_runner().invoke(args=["seed-addresses"])
    assert (result.exit_code, result.stdout) == (1, "")
    assert "repeated key: a" in result.stderr
    assert not any(snapshot(db).values())
