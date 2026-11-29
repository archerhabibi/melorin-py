"""Header-valid image bytes for tests that go through the receipt OCR pipeline.

``receipt_ocr.image_ocr_safety`` inspects the container header without decoding the raster, so a fixture that is only
the PNG magic bytes followed by padding is (correctly) skipped as ``image_dimensions_unreadable``. Tests that need OCR to
actually run must use these builders; tests that only need "some bytes with an image content type" may keep raw bytes.
"""

from __future__ import annotations

import struct
import zlib


def _chunk(kind: bytes, payload: bytes) -> bytes:
    checksum = zlib.crc32(kind + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", checksum)


def png_bytes(width: int = 1, height: int = 1, *, animated: bool = False) -> bytes:
    """A header-complete PNG (IHDR, optional acTL, IDAT, IEND). The pixel data is a stub: it is never decoded."""
    ihdr = struct.pack(">II", width, height) + bytes((8, 2, 0, 0, 0))
    data = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
    if animated:
        data += _chunk(b"acTL", struct.pack(">II", 2, 0))
    return data + _chunk(b"IDAT", b"x") + _chunk(b"IEND", b"")


def jpeg_bytes(width: int = 1, height: int = 1) -> bytes:
    """Minimal SOF0 header; the entropy-coded data is intentionally absent (header inspection only)."""
    sof = b"\x08" + struct.pack(">HH", height, width) + bytes((3, 1, 0x11, 0, 2, 0x11, 0, 3, 0x11, 0))
    return b"\xff\xd8\xff\xc0" + struct.pack(">H", len(sof) + 2) + sof + b"\xff\xd9"


def webp_bytes(width: int = 1, height: int = 1, *, animated: bool = False) -> bytes:
    """Extended-format (VP8X) WebP header; ``animated`` sets the animation flag."""
    flags = 0x02 if animated else 0
    payload = bytes((flags, 0, 0, 0)) + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
    body = b"WEBP" + b"VP8X" + struct.pack("<I", len(payload)) + payload
    return b"RIFF" + struct.pack("<I", len(body)) + body


VALID_PNG = png_bytes(1, 1)
