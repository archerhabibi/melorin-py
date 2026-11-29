"""OCR must skip malformed, oversized and animated images before a decoder/provider runs."""

import pytest

from _images import jpeg_bytes as _jpeg
from _images import png_bytes as _png
from _images import webp_bytes as _webp
from melorin.modules.payments import receipt_ocr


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
        ("image/png", b"\x89PNG\r\n\x1a\n"),
        ("image/jpeg", b"\xff\xd8\xff\xda"),
        ("image/webp", b"RIFF\x04\x00\x00\x00WEBP"),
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
