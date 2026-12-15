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

__all__ = [
    "AliasSource",
    "City",
    "District",
    "Marz",
    "Outage",
    "OutageKind",
    "OutageTarget",
    "SettlementKind",
    "Street",
    "StreetAlias",
    "Utility",
    "name_columns",
    "street_district",
]
