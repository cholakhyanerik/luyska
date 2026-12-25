"""ENA's parsed addresses → the resolver (LUY-027, `luyska.addresses.resolve`).

- An emergency row (`EmergencyRow`, D-053): its settlement with kind and region, its area, street
  and houses; the line text is the address cell. Rows that ENA lists twice at one start are one
  outage (`EmergencyLog.by_outage()`): resolve one of them.
- A planned slot (`PlannedSlot`, D-054): its places lie in Yerevan, in the slot's district when
  the heading names one (since 2026); a place keeps its areas, `partial` and `review`. Its line
  text is the place as read (areas, street, way and houses), never the list item, whose notes
  may name people; the slot's unread items are `MALFORMED` lines. Notes name no address, and a
  slot of notes only (companies, institutions) makes no target and no line.
- People are never stored (D-052): every line text goes through `people_mask()`, which also
  catches markers of people the parser could not set apart (an item too long to read, a remark).
- Places of a marz (1 942 of the fixtures' 3 153) wait for «Regions» (after 1.0): each is one
  `UNKNOWN_SETTLEMENT` line, as a village of the emergency log is, so that both are found and
  resolved again once the directory holds them. LUY-031's unparsed share leaves
  `UNKNOWN_SETTLEMENT` out: it measures the directory's coverage, not the parsers.
"""

from typing import Final

from luyska.addresses.resolve import Address, Line, Resolved, Resolver, merge, shown_houses
from luyska.models.address import SettlementKind
from luyska.models.outage import UnparsedReason
from luyska.parsers.ena.emergency import EmergencyRow
from luyska.parsers.ena.planned import PlannedPlace, PlannedSlot, RegionKind, people_mask

__all__ = ["resolve_row", "resolve_slot"]

_YEREVAN: Final = "Երևան"  # where every slot of a city or district heading lies


def resolve_row(resolver: Resolver, row: EmergencyRow) -> Resolved:
    """The targets and lines of one row of the emergency log. Its mask is made per row: one kept
    by the module would hold every address it ever saw (a leak in a long-lived worker). A row
    beside an address is possibly the address, but never a whole district or settlement."""
    text = people_mask(())(row.address)  # the markers alone: the log sets no notes apart
    resolved = resolver.resolve(
        Address(
            settlement=row.settlement.name,
            text=text,
            kind=row.settlement.kind,
            region=row.settlement.region,
            areas=(row.area,) if row.area else (),
            street=row.street,
            houses=row.houses,
            partial=row.beside,
        )
    )
    if row.beside and any(target["street_id"] is None for target in resolved.targets):
        return Resolved(lines=(Line(UnparsedReason.UNKNOWN_STREET, text),))
    return resolved


def _as_read(place: PlannedPlace) -> str:
    """The place as the parser read it: its areas and street, each followed by an Armenian
    comma, then the way and the houses («Ավետիսյան փ. 5, 7» in the block of its area)."""
    where = "՝ ".join(part for part in (*place.area, place.street) if part)
    houses, _ = shown_houses(place.houses)  # as the targets show them: no name after a number
    numbers = ", ".join((*(r.house_text for r in houses.ranges), *houses.unread))
    # The way as read: it names the place (a line is masked and seen by admins only).
    return " ".join(part for part in (where, place.houses.way, numbers, place.review) if part)


def resolve_slot(resolver: Resolver, slot: PlannedSlot) -> Resolved:
    """The targets and lines of one slot of a planned announcement (all its spans share them)."""
    mask = people_mask(slot.people)
    unread = Resolved(
        lines=tuple(Line(UnparsedReason.MALFORMED, mask(text)) for text in slot.unread)
    )
    if slot.region.kind is RegionKind.MARZ:
        waiting = tuple(
            Line(UnparsedReason.UNKNOWN_SETTLEMENT, mask(_as_read(place))) for place in slot.places
        )
        return merge(unread, Resolved(lines=waiting))
    district = slot.region.name if slot.region.kind is RegionKind.DISTRICT else ""
    return merge(
        unread,
        *(
            resolver.resolve(
                Address(
                    settlement=_YEREVAN,
                    text=mask(_as_read(place)),
                    kind=SettlementKind.CITY,
                    areas=place.area,
                    district=district,
                    street=place.street,
                    houses=place.houses,
                    partial=place.partial,
                    review=(place.review,) if place.review else (),
                    series=place.series,
                )
            )
            for place in slot.places
        ),
    )
