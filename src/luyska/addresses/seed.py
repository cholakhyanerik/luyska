"""The directory seed (LUY-016): brings the address tables in line with the files in
`luyska/addresses/data/`, which ship in the package. `flask seed-addresses` runs it.

- `settlements.json` (by hand): slug → names, kind and marz of every city and village. Slugs are
  in URLs, so they are written down, not derived; settlements of different marzes that share an
  Armenian name carry their marz (`norashen-ararat`), and only one of them, the first published,
  may go without it.
- `<settlement slug>_streets.json` (`scripts/build_streets.py`): the districts and streets of
  that settlement, by slug. Blocks and metro stations are streets too: their names say what
  they are. `aliases_hy` / `_ru` / `_en` become aliases with the source `directory`.

`seed_addresses()` may run any number of times, and after every release:

- Rows are matched by slug and written only when something differs. Ids never change: places,
  outages and reports refer to them.
- A settlement, district or street that left the files stays as it is, aliases and district
  links included, and is named in the result: people may follow it.
- The files own the district links and the `directory` aliases of the streets they hold: what
  they no longer list goes (a wrong alias would repeat its wrong match). Aliases from every other
  source stay, even when the street takes that name; where one has the spelling of a directory
  alias, the directory's is not added.
- Every stored norm is recomputed, also of rows and aliases the files do not hold, so a run
  after a change of `normalize_name()` leaves none stale. Aliases of a street whose norms
  became equal are merged (one from another source before the directory's, then the oldest).
"""

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from importlib.resources import files
from typing import Any, Final, NamedTuple

import sqlalchemy as sa
from sqlalchemy.orm import Session

from luyska.languages import Language
from luyska.models.address import (
    SLUG,
    SLUG_LENGTH,
    AliasSource,
    City,
    District,
    Marz,
    SettlementKind,
    Street,
    StreetAlias,
    name_columns,
    street_district,
)

__all__ = ["Directory", "SeedError", "Synced", "read_directory", "seed_addresses"]

SETTLEMENTS: Final = "settlements.json"
STREETS: Final = "_streets.json"  # after the settlement's slug
_NAMES: Final = tuple(f"name_{language}" for language in Language)

type Key = tuple[str, ...]  # slugs from the settlement down: ("yerevan", "kentron")
type Columns = dict[str, Any]


class SeedError(ValueError):
    """The directory files hold something the database must not get."""


# --- Files ------------------------------------------------------------------------------------
class Alias(NamedTuple):
    """An alias as stored, its street and norm apart."""

    name: str
    language: Language
    source: AliasSource


@dataclass(frozen=True, slots=True)
class Directory:
    """What the files say, as column values. Aliases by street and norm."""

    cities: dict[Key, Columns]
    districts: dict[Key, Columns]
    streets: dict[Key, Columns]
    links: dict[Key, tuple[Key, ...]]  # street → its districts
    aliases: dict[Key, dict[str, Alias]]


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """A JSON object; a repeated key is an error (Python would keep the last one silently)."""
    result = dict(pairs)
    if len(result) < len(pairs):
        keys = [key for key, _ in pairs]
        repeated = sorted({key for key in keys if keys.count(key) > 1})
        raise SeedError(f"repeated key: {', '.join(repeated)}")
    return result


def _columns(slug: str, entry: Mapping[str, Any]) -> Columns:
    if len(slug) > SLUG_LENGTH or SLUG.fullmatch(slug) is None:
        raise SeedError(f"{slug!a} is not a slug")
    return {"slug": slug, **name_columns(**{name: entry.get(name) for name in _NAMES})}


def _aliases(entry: Mapping[str, Any], own_norms: set[str | None]) -> dict[str, Alias]:
    """The entry's aliases by norm, without the street's own names."""
    aliases: dict[str, Alias] = {}
    for language in Language:
        names = entry.get(f"aliases_{language}", [])
        if not isinstance(names, list):  # a string would give an alias per letter
            raise SeedError(f"aliases_{language} must be a list")
        for name in names:
            columns = name_columns(name=name)
            if columns["norm"] not in own_norms:
                aliases.setdefault(
                    columns["norm"], Alias(columns["name"], language, AliasSource.DIRECTORY)
                )
    return aliases


def _check_shared_names(cities: Mapping[Key, Columns]) -> None:
    """Settlements of one Armenian name in different marzes: all but one carry their marz in
    the slug. Two in one marz (the city and the village of Ararat) only need distinct slugs."""
    bare: dict[str, str] = {}
    for (slug,), columns in cities.items():
        if slug.endswith(f"-{columns['marz']}"):
            continue
        other = bare.setdefault(columns["norm_hy"], slug)
        if (marz := cities[other,]["marz"]) is not columns["marz"]:
            raise SeedError(
                f"{other} and {slug} share a name: one of them must end in its marz"
                f" (-{marz} or -{columns['marz']})"
            )


def read_directory(texts: Mapping[str, str] | None = None) -> Directory:
    """Read and check the files: file name → content, by default those of the installed
    package. Raises `SeedError` for anything that must not be stored."""
    if texts is None:
        folder = files("luyska.addresses") / "data"
        texts = {
            path.name: path.read_text(encoding="utf-8")
            for path in folder.iterdir()
            if path.name == SETTLEMENTS or path.name.endswith(STREETS)
        }
    directory = Directory({}, {}, {}, {}, {})
    where = SETTLEMENTS
    try:
        for slug, entry in json.loads(texts[SETTLEMENTS], object_pairs_hook=_object).items():
            where = f"{SETTLEMENTS}: {slug!a}"
            directory.cities[slug,] = _columns(slug, entry) | {
                "kind": SettlementKind(entry["kind"]),
                "marz": Marz(entry["marz"]),
            }
        where = SETTLEMENTS
        _check_shared_names(directory.cities)
        for name in sorted(texts.keys() - {SETTLEMENTS}):
            where = name
            city = (name.removesuffix(STREETS),)
            if city not in directory.cities:
                raise SeedError(f"no such settlement in {SETTLEMENTS}")
            content = json.loads(texts[name], object_pairs_hook=_object)
            for slug, entry in content["districts"].items():
                where = f"{name}: district {slug!a}"
                directory.districts[*city, slug] = _columns(slug, entry)
            for slug, entry in content["streets"].items():
                where = f"{name}: street {slug!a}"
                street = (*city, slug)
                columns = _columns(slug, entry)
                links = tuple((*city, district) for district in dict.fromkeys(entry["districts"]))
                if not directory.districts.keys() >= set(links):
                    raise SeedError("a district that is not in the file")
                directory.streets[street] = columns
                directory.links[street] = links
                directory.aliases[street] = _aliases(
                    entry, {columns[f"norm_{language}"] for language in Language}
                )
    except KeyError as error:
        raise SeedError(f"{where}: {error} is missing") from error
    except (ValueError, TypeError, AttributeError) as error:
        raise SeedError(f"{where}: {error}") from error
    return directory


# --- Database ---------------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Synced:
    """What a run did to one table."""

    table: str
    total: int  # rows the files ask for
    added: int
    changed: int = 0
    removed: int = 0
    left: tuple[str, ...] = ()  # rows that are no longer in the files, kept: "yerevan/x-street"


def _sync(
    session: Session,
    model: type[City | District | Street],
    wanted: Mapping[Key, Columns],
    cities: Mapping[str, int],
) -> tuple[Synced, dict[Key, int]]:
    """Insert and update the rows of `model` by slug; returns the ids of the wanted rows.
    `cities`: ids of the settlements by slug, empty for the settlements themselves."""

    def stored() -> Iterator[tuple[Key, sa.RowMapping]]:
        for row in session.execute(sa.select(model.__table__).order_by(model.id)).mappings():
            parent = (city_slugs[row["city_id"]],) if cities else ()
            yield (*parent, row["slug"]), row

    city_slugs = {city_id: slug for slug, city_id in cities.items()}
    changed: list[Columns] = []
    left: list[Key] = []
    ids: dict[Key, int] = {}
    for key, row in stored():
        columns = wanted.get(key)
        if columns is None:  # kept, with fresh norms
            left.append(key)
            columns = name_columns(**{name: row[name] for name in _NAMES})
        else:
            ids[key] = row["id"]
        if any(row[column] != value for column, value in columns.items()):
            changed.append({"id": row["id"], **columns})
    new = [
        columns | ({"city_id": cities[key[0]]} if cities else {})
        for key, columns in wanted.items()
        if key not in ids
    ]
    if changed:
        session.execute(sa.update(model), changed)
    if new:
        session.execute(sa.insert(model), new)
        ids = {key: row["id"] for key, row in stored() if key in wanted}
    synced = Synced(
        model.__tablename__, len(wanted), len(new), len(changed), left=tuple(map("/".join, left))
    )
    return synced, ids


def _sync_links(session: Session, wanted: set[tuple[int, int]], streets: set[int]) -> Synced:
    """District links of `streets` (ids); those of other streets stay."""
    stored = {
        (street_id, district_id)
        for street_id, district_id in session.execute(
            sa.select(street_district.c.street_id, street_district.c.district_id)
        )
        if street_id in streets
    }
    if gone := stored - wanted:
        session.execute(
            sa.delete(street_district).where(
                street_district.c.street_id == sa.bindparam("street"),
                street_district.c.district_id == sa.bindparam("district"),
            ),
            [{"street": street, "district": district} for street, district in sorted(gone)],
        )
    if new := wanted - stored:
        session.execute(
            sa.insert(street_district),
            [{"street_id": street, "district_id": district} for street, district in sorted(new)],
        )
    return Synced(street_district.name, len(wanted), len(new), removed=len(gone))


def _sync_aliases(session: Session, wanted: Mapping[int, Mapping[str, Alias]]) -> Synced:
    """Aliases by street id. Rows are replaced, never updated: nothing refers to an alias, and
    updating norms one by one could meet the unique constraint halfway."""
    table = StreetAlias.__table__
    stored = session.execute(sa.select(table).order_by(table.c.id)).all()
    result: dict[tuple[int, str], Alias] = {}
    # What stays: other sources, then (the sort is stable) streets the files do not hold.
    for row in sorted(stored, key=lambda row: row.source is AliasSource.DIRECTORY):
        if row.source is not AliasSource.DIRECTORY or row.street_id not in wanted:
            norm = name_columns(name=row.name)["norm"]
            result.setdefault((row.street_id, norm), Alias(row.name, row.language, row.source))
    for street_id, aliases in wanted.items():
        for norm, alias in aliases.items():
            result.setdefault((street_id, norm), alias)
    gone = []
    for row in stored:
        key = (row.street_id, row.norm)
        if result.get(key) == (row.name, row.language, row.source):
            del result[key]  # stored already
        else:
            gone.append({"alias": row.id})
    if gone:
        session.execute(sa.delete(table).where(table.c.id == sa.bindparam("alias")), gone)
    if result:
        session.execute(
            sa.insert(table),
            [
                {
                    "street_id": street_id,
                    **name_columns(name=alias.name),
                    "language": alias.language,
                    "source": alias.source,
                }
                for (street_id, _), alias in result.items()
            ],
        )
    total = sum(map(len, wanted.values()))
    return Synced(StreetAlias.__tablename__, total, len(result), removed=len(gone))


def seed_addresses(session: Session, directory: Directory | None = None) -> tuple[Synced, ...]:
    """Bring the address tables in line with `directory` (by default the package's files; see
    the module docstring) and say what changed, table by table. The caller commits."""
    if directory is None:
        directory = read_directory()
    session.flush()
    cities, _ = _sync(session, City, directory.cities, {})
    city_ids = {slug: city_id for city_id, slug in session.execute(sa.select(City.id, City.slug))}
    districts, district_ids = _sync(session, District, directory.districts, city_ids)
    streets, street_ids = _sync(session, Street, directory.streets, city_ids)
    links = {
        (street_ids[street], district_ids[district])
        for street, linked in directory.links.items()
        for district in linked
    }
    synced = (
        cities,
        districts,
        streets,
        _sync_links(session, links, set(street_ids.values())),
        _sync_aliases(
            session, {street_ids[key]: aliases for key, aliases in directory.aliases.items()}
        ),
    )
    session.expire_all()  # the bulk writes passed by any loaded object
    return synced
