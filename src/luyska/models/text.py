"""Cleaning of text users type: one line (place labels, houses) or a block (complaints).

- A line: control characters become spaces and whitespace runs one space (a newline would
  break an alert's line). A block keeps tabs and line breaks (CRLF and CR become LF) and
  drops the other controls, NUL included (PostgreSQL refuses it).
- Both remove invisible and direction-changing characters, which reorder a line or hide a
  difference («21» plus a zero-width space is not house 21): format characters, the grapheme
  joiner, Hangul fillers (letters that render blank), and lone surrogates (UTF-8 cannot store
  them). ZWJ, ZWNJ, variation selectors and tag characters stay: emoji sequences, flags and
  some scripts need them.
- The patterns are written as escapes: a literal invisible character in source is lost by an
  editor without anyone seeing it (`test_no_invisible_characters_in_tracked_files`).
"""

import re
from typing import Final

__all__ = ["INVISIBLE", "clean_block", "one_line"]

INVISIBLE: Final = re.compile(
    "[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180e\u200b\u200e\u200f"
    "\u202a-\u202e\u2060-\u2064\u2066-\u206f\u3164\ufeff\uffa0\ufff9-\ufffb\ud800-\udfff]"
)
_CONTROL: Final = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_BLOCK_CONTROL: Final = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_LINE_BREAK: Final = re.compile(r"\r\n?")


def one_line(text: str | None, key: str, limit: int) -> str | None:
    """User text for one line of a message: invisible characters removed, controls and
    whitespace runs as one space, trimmed; blank → None; longer than `limit` → `ValueError`."""
    visible = INVISIBLE.sub("", _CONTROL.sub(" ", text or ""))
    cleaned = " ".join(visible.split()) or None
    if cleaned is not None and len(cleaned) > limit:
        raise ValueError(f"{key} must be at most {limit} characters")
    return cleaned


def clean_block(text: str) -> str:
    """Multi-line user text: line breaks as LF, tabs kept, other controls and invisible
    characters removed. Leading and trailing blank space is kept (the caller decides)."""
    return INVISIBLE.sub("", _BLOCK_CONTROL.sub("", _LINE_BREAK.sub("\n", text)))
