"""Product picture processing: what is accepted, what is refused, and what survives into the stored renditions."""

import io

import pytest
from PIL import Image

from melorin.core import imaging
from melorin.core.errors import AppError


def _encode(size=(1000, 700), fmt="PNG", mode="RGB", color=(200, 30, 30), **save):
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, format=fmt, **save)
    return buf.getvalue()


def _decode(data: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(data))
    im.load()
    return im


@pytest.mark.parametrize("fmt, name", [("PNG", "PNG"), ("JPEG", "JPEG"), ("WEBP", "WEBP")])
def test_accepts_the_three_formats_and_outputs_webp(fmt, name):
    out = imaging.process_image(_encode(fmt=fmt))
    assert out.source_format == name
    assert set(out.variants) == {"card", "full"}
    for data in out.variants.values():
        assert data[:4] == b"RIFF" and data[8:12] == b"WEBP"  # always re-encoded, never the upload itself


def test_never_enlarges_and_keeps_the_aspect_ratio():
    out = imaging.process_image(_encode(size=(1000, 700)))
    card, full = _decode(out.variants["card"]), _decode(out.variants["full"])
    assert full.size == (1000, 700)  # below the 1600 limit: untouched size
    assert card.size == (800, 560)  # longest side 800
    assert (out.width, out.height) == (1000, 700)


def test_large_pictures_are_shrunk_to_the_variant_limits():
    out = imaging.process_image(_encode(size=(3200, 1600)))
    assert _decode(out.variants["full"]).size == (1600, 800)
    assert _decode(out.variants["card"]).size == (800, 400)


def test_exif_orientation_is_applied_then_all_metadata_is_dropped():
    src = Image.new("RGB", (600, 300), (10, 120, 200))
    exif = Image.Exif()
    exif[0x0112] = 6  # "rotate 90 degrees clockwise to display"
    exif[0x010F] = "SecretCameraMaker"
    buf = io.BytesIO()
    src.save(buf, format="JPEG", exif=exif)
    assert b"SecretCameraMaker" in buf.getvalue()
    out = imaging.process_image(buf.getvalue())
    full = _decode(out.variants["full"])
    assert full.size == (300, 600)  # orientation baked into the pixels
    assert not full.getexif()
    assert all(b"SecretCameraMaker" not in data and b"EXIF" not in data for data in out.variants.values())


def test_transparency_survives_and_opaque_pictures_stay_rgb():
    assert _decode(imaging.process_image(_encode(mode="RGBA", color=(1, 2, 3, 0))).variants["full"]).mode == "RGBA"
    assert _decode(imaging.process_image(_encode(mode="RGB")).variants["full"]).mode == "RGB"


def test_palette_and_cmyk_inputs_are_normalised():
    palette = Image.new("P", (400, 400))
    buf = io.BytesIO()
    palette.save(buf, format="PNG")
    assert _decode(imaging.process_image(buf.getvalue()).variants["full"]).mode == "RGB"
    cmyk = io.BytesIO()
    Image.new("CMYK", (400, 400), (0, 0, 0, 0)).save(cmyk, format="JPEG")
    assert _decode(imaging.process_image(cmyk.getvalue()).variants["full"]).mode == "RGB"


def test_animated_input_uses_the_first_frame():
    frames = [Image.new("RGB", (400, 300), c) for c in ((255, 0, 0), (0, 255, 0))]
    buf = io.BytesIO()
    frames[0].save(buf, format="WEBP", save_all=True, append_images=frames[1:], duration=100, lossless=True)
    full = _decode(imaging.process_image(buf.getvalue()).variants["full"]).convert("RGB")
    r, g, b = full.getpixel((10, 10))
    assert r > 200 and g < 60 and b < 60


def test_version_changes_with_the_picture_and_is_stable_for_the_same_one():
    a, b = _encode(color=(200, 30, 30)), _encode(color=(30, 30, 200))
    assert imaging.process_image(a).version == imaging.process_image(a).version
    assert imaging.process_image(a).version != imaging.process_image(b).version
    assert len(imaging.process_image(a).version) == 16


@pytest.mark.parametrize(
    "data, code, status",
    [
        (b"", "EMPTY_FILE", 422),
        (b"this is not a picture at all", "IMAGE_UNREADABLE", 422),
        (b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n", "IMAGE_UNREADABLE", 422),
        (b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, "IMAGE_UNREADABLE", 422),  # right signature, no picture behind it
    ],
)
def test_refuses_what_is_not_a_picture(data, code, status):
    with pytest.raises(AppError) as err:
        imaging.process_image(data)
    assert (err.value.code, err.value.status) == (code, status)


def test_refuses_a_truncated_file_that_only_starts_like_a_picture():
    whole = _encode(size=(900, 900), fmt="PNG")
    with pytest.raises(AppError) as err:
        imaging.process_image(whole[: len(whole) // 2])
    assert err.value.code == "IMAGE_UNREADABLE"


@pytest.mark.parametrize("fmt", ["GIF", "BMP", "TIFF"])
def test_refuses_other_picture_formats(fmt):
    with pytest.raises(AppError) as err:
        imaging.process_image(_encode(fmt=fmt, size=(300, 300)))
    assert (err.value.code, err.value.status) == ("IMAGE_FORMAT", 415)


def test_refuses_pictures_that_are_too_small():
    with pytest.raises(AppError) as err:
        imaging.process_image(_encode(size=(199, 600)))
    assert err.value.code == "IMAGE_TOO_SMALL"
    imaging.process_image(_encode(size=(200, 200)))  # exactly the minimum is fine


def test_refuses_pixel_bombs_before_decoding(monkeypatch):
    monkeypatch.setattr(imaging, "MAX_PIXELS", 250_000)
    with pytest.raises(AppError) as err:
        imaging.process_image(_encode(size=(600, 600)))  # 360 000 px > 250 000
    assert (err.value.code, err.value.status) == ("IMAGE_TOO_BIG", 413)
