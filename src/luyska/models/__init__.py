"""Database models. Importing this package registers every table on `db.metadata`;
`create_app()` does it, so `flask db …` and `db.create_all()` see the whole schema. A new model
module is imported here."""

from luyska.models.address import (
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
from luyska.models.outage import Outage, OutageKind, OutageTarget, Utility
from luyska.models.user import Place, PlaceLevel, Plan, User, normalize_email

__all__ = [
    "AliasSource",
    "City",
    "District",
    "Marz",
    "Outage",
    "OutageKind",
    "OutageTarget",
    "Place",
    "PlaceLevel",
    "Plan",
    "SettlementKind",
    "Street",
    "StreetAlias",
    "User",
    "Utility",
    "name_columns",
    "normalize_email",
    "street_district",
]
