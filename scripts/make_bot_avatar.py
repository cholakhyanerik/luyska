# /// script
# requires-python = ">=3.15"
# dependencies = ["pillow>=12"]
# ///
"""Render the bot avatar (LUY-116): Ivory «Լ» with the amber «՞» on Asphalt.

`docs/design-system.pdf` p. 12: "Bot avatar and favicon: Ivory Լ with the amber ՞ on Asphalt",
Google Sans 700; colours from `tokens.css` (p. 26). Telegram shows avatars as circles, so the
mark stays well inside the inscribed circle.

Usage: uv run scripts/make_bot_avatar.py   (isolated env with Pillow; the project gains no
dependency). Downloads the two glyphs of Google Sans 700 from Google Fonts (SIL OFL 1.1, D-014)
and writes docs/brand/bot-avatar.png. Upload it in @BotFather with /setuserpic.
"""

import io
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Final

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUTPUT: Final = ROOT / "docs" / "brand" / "bot-avatar.png"
SIZE: Final = 640  # Telegram profile photos: square, ≥ 512 px
MARK_SHARE: Final = 0.6  # larger side of the mark: legible in a 40 px chat-list circle

ASPHALT: Final = "#0D0C0A"  # --c-asphalt
IVORY: Final = "#EEE6D3"  # --c-ivory
AMBER: Final = "#F0B340"  # --c-amber
LETTER: Final = "Լ"
LAMP: Final = "՞"  # Armenian question mark: the amber "lamp"

FONTS_CSS: Final = "https://fonts.googleapis.com/css2"
TTF_URL = re.compile(r"src:\s*url\((https://fonts\.gstatic\.com/[^)]+)\)\s*format\('truetype'\)")


def google_sans_bold(text: str) -> bytes:
    """Google Sans 700 subset holding `text`, as TrueType (Google Fonts serves TTF when the
    client does not announce WOFF2 support)."""
    query = urllib.parse.urlencode({"family": "Google Sans:wght@700", "text": text})
    with urllib.request.urlopen(f"{FONTS_CSS}?{query}", timeout=20) as response:  # noqa: S310
        css = response.read().decode()
    match = TTF_URL.search(css)
    if match is None:
        raise RuntimeError("Google Fonts sent no TrueType source for Google Sans 700.")
    with urllib.request.urlopen(match.group(1), timeout=20) as response:  # noqa: S310
        return response.read()


def render(font_data: bytes) -> Image.Image:
    probe = ImageFont.truetype(io.BytesIO(font_data), 100)
    left, top, right, bottom = probe.getbbox(LETTER + LAMP, anchor="ls")
    scale = SIZE * MARK_SHARE / max(right - left, bottom - top)
    font = ImageFont.truetype(io.BytesIO(font_data), round(100 * scale))

    left, top, right, bottom = font.getbbox(LETTER + LAMP, anchor="ls")
    x = (SIZE - (right - left)) / 2 - left  # centre the mark's ink box
    baseline = (SIZE - (bottom - top)) / 2 - top

    image = Image.new("RGB", (SIZE, SIZE), ASPHALT)
    draw = ImageDraw.Draw(image)
    draw.text((x, baseline), LETTER, font=font, fill=IVORY, anchor="ls")
    draw.text((x + font.getlength(LETTER), baseline), LAMP, font=font, fill=AMBER, anchor="ls")
    return image


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    render(google_sans_bold(LETTER + LAMP)).save(OUTPUT, optimize=True)
    print(f"wrote {OUTPUT.relative_to(ROOT)} ({SIZE}×{SIZE})")


if __name__ == "__main__":
    main()
