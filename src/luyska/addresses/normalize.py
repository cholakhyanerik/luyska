"""One normal form for place names, so spellings that differ only in form compare equal.

`normalize_name()` is stored next to every name in the address directory (`norm_*` columns,
indexed) and applied to every name we look up, so both sides always go through this one
function. Steps:

- invisible format characters go (soft hyphen, zero-width space and joiners, direction marks,
  byte order mark: scraped HTML carries `&shy;` and `&#8203;`);
- Unicode NFKC, case folding, NFKC again (compatibility forms such as fullwidth digits and
  ligatures become plain letters; the second pass recomposes what folding decomposed);
- Russian «ё» loses its dots (announcements and maps write both);
- Armenian «և» → «եվ»: case folding turns the ligature into classical «եւ», while capitals are
  written «ԵՎ» (ENA's «ԵՐԵՎԱՆ» vs «Երևան»). In reformed spelling «ւ» follows «ե» only in the
  ligature, so the rewrite touches nothing else;
- runs of whitespace → one space, trimmed.

Changing these steps changes stored values: re-run the directory seed (`flask seed-addresses`,
LUY-016) after any change, and keep the function idempotent (tests check it). Street-type words,
initials and ordinals come next (LUY-017).
"""

import re
import unicodedata
from typing import Final

__all__ = ["normalize_name"]

_WHITESPACE: Final = re.compile(r"\s+")
# Unicode format characters (category Cf) that turn up in web text; none is part of a name.
_INVISIBLE: Final = re.compile("[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]")
_LETTER_FIXES: Final = str.maketrans({"ё": "е"})
_ARMENIAN_EV_FOLDED: Final = "եւ"  # what case folding makes of «և»
_ARMENIAN_EV: Final = "եվ"


def normalize_name(name: str) -> str:
    """The normal form of a place name (see the module docstring); `""` for blank input."""
    visible = _INVISIBLE.sub("", name)
    folded = unicodedata.normalize("NFKC", unicodedata.normalize("NFKC", visible).casefold())
    folded = folded.translate(_LETTER_FIXES).replace(_ARMENIAN_EV_FOLDED, _ARMENIAN_EV)
    return _WHITESPACE.sub(" ", folded).strip()
