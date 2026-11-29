"""OCR must skip malformed, oversized and animated images before a decoder/provider runs."""

import struct
import zlib

import pytest

from melorin.modules.payments import receipt_ocr


def _png(width: int, height: int, *, animated: bool = False) -> bytes:
    def chunk(kind: bytes, payload: bytes) -> bytes:
        checksum = zlib.crc32(kind + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", checksum)

    ihdr = struct.pack(">II", width, height) + bytes((8, 2, 0, 0, 0))
    data = b"\\x89PNG\\r\\n\\x1a\\n" + chunk(b"IHDR", ihdr)
    if animated:
        data += chunk(b"acTL", struct.pack(">II", 2, 0))
    return data + chunk(b"IDAT", b"x") + chunk(b"IEND", b"")


def _jpeg(width: int, height: int) -> bytes:
    # Minimal SOF0 header; the pixel data is intentionally absent because this test
    # verifies header inspection only, never actual image decoding.
    sof = b"\\x08" + struct.pack(">HH", height, width) + bytes((3, 1, 0x11, 0, 2, 0x11, 0, 3, 0x11, 0))
    return b"\\xff\\xd8\\xff\\xc0" + struct.pack(">H", len(sof) + 2) + sof + b"\\xff\\xd9"


def _webp(width: int, height: int, *, animated: bool = False) -> bytes:
    flags = 0x02 if animated else 0
    payload = bytes((flags, 0, 0, 0)) + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
    chunk = b"VP8X" + struct.pack("<I", len(payload)) + payload
    body = b"WEBP" + chunk
    return b"RIFF" + struct.pack("<I", len(body)) + body


@pytest.mark.parametrize(
    ("content_type", "data", "expected"),
    [
        ("image/png", _png(1920, 1080), (1920, 1080)),
        ("image/jpeg", _jpeg(4032, 3024), (4032, 3024)),
        ("image/webp", _webp(2048, 1536), (2048, 1536)),
    ],
)
def test_supported_static_images_return_their_header_dimensions(content_type, data, expected):
    assert receipt_ocr.image_ocr_safety(data, content_type) == (True, None)
    if content_type == "image/png":
        assert receipt_ocr._png_info(data)[:2] == expected
    elif content_type == "image/jpeg":
        assert receipt_ocr._jpeg_info(data) == (*expected, False)
    else:
        assert receipt_ocr._webp_info(data) == (*expected, False)


@pytest.mark.parametrize(
    ("content_type", "data"),
    [
        ("image/png", _png(8193, 1)),
        ("image/png", _png(4000, 4000)),
        ("image/jpeg", _jpeg(1, 9000)),
        ("image/webp", _webp(5000, 3000)),
    ],
)
def test_images_over_side_or_pixel_budget_are_skipped(content_type, data):
    safe, reason = receipt_ocr.image_ocr_safety(data, content_type)
    assert safe is False
    assert reason == "image_dimensions_exceed_limit"


@pytest.mark.parametrize(
    ("content_type", "data"),
    [
        ("image/png", _png(640, 480, animated=True)),
        ("image/webp", _webp(640, 480, animated=True)),
    ],
)
def test_animated_images_are_skipped_for_ocr(content_type, data):
    assert receipt_ocr.image_ocr_safety(data, content_type) == (False, "animated_image_not_supported")


@pytest.mark.parametrize(
    ("content_type", "data"),
    [
        ("image/png", b"\\x89PNG\\r\\n\\x1a\\n"),
        ("image/jpeg", b"\\xff\\xd8\\xff\\xda"),
        ("image/webp", b"RIFF\\x04\\x00\\x00\\x00WEBP"),
        ("image/gif", b"GIF89a"),
    ],
)
def test_malformed_or_unsupported_images_are_skipped(content_type, data):
    safe, reason = receipt_ocr.image_ocr_safety(data, content_type)
    assert safe is False
    assert reason is not None


async def test_read_receipt_does_not_invoke_an_engine_for_oversized_input(monkeypatch):
    calls = []

    async def vision(*args, **kwargs):
        calls.append("vision")
        raise AssertionError("an oversized image must not reach the provider")

    monkeypatch.setattr(receipt_ocr, "_vision", vision)
    cfg = receipt_ocr.OcrConfig("vision", "test-key", "https://ocr.invalid", "test-model", 1, "eng")

    assert await receipt_ocr.read_receipt(_png(9000, 9000), "image/png", cfg) == (None, None)
    assert calls == []
