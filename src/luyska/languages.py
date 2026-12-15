"""The three languages of the site, bot, emails and address directory (CLAUDE.md rule 14, D-009).

Codes are ISO 639-1: `hy` Armenian (shown as "AM"), `ru` Russian, `en` English. Armenian is
the default. Enum members are plain strings (`Language.HY == "hy"`), so they work as URL
prefixes, template keys and database values alike.
"""

from enum import StrEnum
from typing import Final

__all__ = ["DEFAULT_LANGUAGE", "Language"]


class Language(StrEnum):
    HY = "hy"
    RU = "ru"
    EN = "en"


DEFAULT_LANGUAGE: Final = Language.HY
