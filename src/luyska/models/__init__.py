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
from luyska.models.notification import Channel, Notification, Slot
from luyska.models.outage import (
    Outage,
    OutageKind,
    OutageTarget,
    UnparsedLine,
    UnparsedReason,
    Utility,
)
from luyska.models.report import Addressee, Complaint, ComplaintStatus, Report, ReportKind
from luyska.models.user import Place, PlaceLevel, Plan, User, normalize_email

__all__ = [
    "Addressee",
    "AliasSource",
    "Channel",
    "City",
    "Complaint",
    "ComplaintStatus",
    "District",
    "Marz",
    "Notification",
    "Outage",
    "OutageKind",
    "OutageTarget",
    "Place",
    "PlaceLevel",
    "Plan",
    "Report",
    "ReportKind",
    "SettlementKind",
    "Slot",
    "Street",
    "StreetAlias",
    "UnparsedLine",
    "UnparsedReason",
    "User",
    "Utility",
    "name_columns",
    "normalize_email",
    "street_district",
]
