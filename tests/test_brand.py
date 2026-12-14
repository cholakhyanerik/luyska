"""Brand assets (LUY-116): the committed bot avatar matches `docs/design-system.pdf` p. 12."""

import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AVATAR = ROOT / "docs" / "brand" / "bot-avatar.png"
ASPHALT = bytes.fromhex("0D0C0A")  # --c-asphalt, the background


def png_header_and_first_pixel(path: Path) -> tuple[int, int, int, bytes]:
    """Width, height, colour type and the top-left pixel, read with the standard library.
    The first pixel of the first row is stored raw whatever the row's PNG filter."""
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    width, height, _depth, colour_type = struct.unpack(">IIBB", data[16:26])
    idat, offset = b"", 8
    while offset < len(data):
        (length,) = struct.unpack(">I", data[offset : offset + 4])
        kind = data[offset + 4 : offset + 8]
        if kind == b"IDAT":
            idat += data[offset + 8 : offset + 8 + length]
        offset += 12 + length
    first_row = zlib.decompress(idat)
    return width, height, colour_type, first_row[1:4]  # byte 0 is the row's filter type


def test_bot_avatar_is_a_square_rgb_png_on_asphalt() -> None:
    width, height, colour_type, pixel = png_header_and_first_pixel(AVATAR)
    assert (width, height) == (640, 640)  # Telegram: square, at least 512 px
    assert colour_type == 2  # RGB, no transparency: Telegram would fill it with white
    assert pixel == ASPHALT
