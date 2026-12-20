"""ENA (Electric Networks of Armenia, power): its outage page, `Info.aspx?id=5`, per language.

The page holds the planned announcement (LUY-026) and the emergency log (`emergency`). It exists
in Armenian, English and Russian; only the Armenian page is resolved (D-037: the others
transliterate ENA's Armenian spelling and lose streets and initials).
"""

from typing import Final

from luyska.languages import Language

__all__ = ["PAGE_LANGUAGES", "ParseError", "page_url"]

PAGE_LANGUAGES: Final = {Language.HY: 1, Language.EN: 2, Language.RU: 3}  # the `lang` parameter


class ParseError(ValueError):
    """The page lacks what a parser reads (ENA changed it, or the body was cut): nothing on it
    can be trusted. The message is our own text, safe to log."""


def page_url(language: Language) -> str:
    """The outage page in `language`: what the fetcher asks for and outages keep as source.
    The emergency log's outages are found by it (`close_unlisted`): when it changes, the open
    ones stored under the old URL move to the new one in the same change (D-053)."""
    return f"https://www.ena.am/Info.aspx?id=5&lang={PAGE_LANGUAGES[language]}"
