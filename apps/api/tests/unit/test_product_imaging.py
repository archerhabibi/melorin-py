"""core.imaging: what an uploaded product picture is allowed to be, and what comes out of it."""

from __future__ import annotations

import io

import pytest
from PIL import Image, ImageCms

from melorin.core import imaging
from melorin.core.errors import AppError


def _jpeg(size=(3000, 2000), *, exif: bytes | None = None, icc: bytes | None = None, mode="RGB") -> bytes:
    kw = {}
    if exif is not None:
        kw["exif"] = exif
    if icc is not None:
        kw["icc_profile"] = icc
    out = io.BytesIO()
    Image.new(mode, size, (200, 30, 30) if mode == "RGB" else None).save(out, "JPEG", **kw)
    return out.getvalue()


def _png(size=(800, 600), mode="RGBA", color=(0, 0, 0, 0), **kw) -> bytes:
    out = io.BytesIO()
    Image.new(mode, size, color).save(out, "PNG", **kw)
    return out.getvalue()


def _decode(data: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(data))
    im.load()
    return im


def _rejected(data: bytes) -> AppError:
    with pytest.raises(AppError) as e:
        imaging.process_product_image(data)
    return e.value


def test_large_photo_becomes_two_webp_renditions_within_the_size_limits():
    r = imaging.process_product_image(_jpeg((4000, 3000)))
    full, thumb = _decode(r.full), _decode(r.thumb)
    assert full.format == thumb.format == "WEBP"
    assert max(full.size) == imaging.FULL_MAX_SIDE and full.size == (r.width, r.height) == (1280, 960)
    assert max(thumb.size) == imaging.THUMB_MAX_SIDE
    assert len(r.thumb) < len(r.full)


def test_small_picture_is_never_upscaled():
    r = imaging.process_product_image(_jpeg((600, 400)))
    assert (r.width, r.height) == (600, 400)
    assert _decode(r.thumb).size == (480, 320)


def test_exif_is_stripped_and_the_rotation_flag_is_applied_to_the_pixels():
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation: rotate 90 degrees clockwise to display
    exif[0x010F] = "SecretCameraMaker"
    exif[0x8825] = {1: "N", 2: (35.0, 41.0, 0.0)}  # a GPS block
    data = _jpeg((3000, 2000), exif=exif.tobytes())
    assert b"SecretCameraMaker" in data
    r = imaging.process_product_image(data)
    assert (r.width, r.height) == (853, 1280)  # landscape source, shown portrait
    for blob in (r.full, r.thumb):
        assert b"SecretCameraMaker" not in blob and b"Exif" not in blob
        assert not _decode(blob).getexif()


def test_embedded_icc_profile_is_converted_not_carried_over():
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    r = imaging.process_product_image(_jpeg(icc=profile))
    assert "icc_profile" not in _decode(r.full).info


def test_a_broken_icc_profile_does_not_reject_the_picture():
    r = imaging.process_product_image(_jpeg(icc=b"not a profile"))
    assert _decode(r.full).size == (1280, 853)


def test_transparency_is_kept():
    r = imaging.process_product_image(_png())
    assert _decode(r.full).mode == "RGBA"
    assert _decode(r.full).getpixel((10, 10))[3] == 0


def test_cmyk_jpeg_is_converted_to_rgb():
    r = imaging.process_product_image(_jpeg((900, 900), mode="CMYK"))
    assert _decode(r.full).mode == "RGB"


def test_output_is_deterministic_so_the_same_upload_gets_the_same_version():
    data = _jpeg((1500, 1000))
    assert imaging.process_product_image(data).full == imaging.process_product_image(data).full


@pytest.mark.parametrize(
    ("name", "data", "code", "status"),
    [
        ("gif", lambda: _gif(), "UNSUPPORTED_FILE", 415),
        ("svg", lambda: b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", "UNSUPPORTED_FILE", 415),
        ("html", lambda: b"<html><script>alert(1)</script></html>", "UNSUPPORTED_FILE", 415),
        ("pdf", lambda: b"%PDF-1.7\n" + b"0" * 500, "UNSUPPORTED_FILE", 415),
        ("empty", lambda: b"", "EMPTY_FILE", 422),
        ("too small", lambda: _jpeg((150, 400)), "IMAGE_TOO_SMALL", 422),
        ("truncated", lambda: _jpeg()[:4000], "INVALID_IMAGE", 422),
        ("png canvas bomb", lambda: _png((5000, 5000), mode="L", color=0), "IMAGE_DIMENSIONS_TOO_LARGE", 422),
    ],
)
def test_files_that_are_not_usable_pictures_are_refused_with_a_clear_error(name, data, code, status):
    err = _rejected(data())
    assert (err.code, err.status) == (code, status), name


def _gif() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (400, 400)).save(out, "GIF")
    return out.getvalue()


def test_only_jpeg_png_and_webp_are_decoded():
    assert set(imaging.ACCEPTED_FORMATS) == {"JPEG", "PNG", "WEBP"}


def test_webp_upload_is_accepted():
    out = io.BytesIO()
    Image.new("RGB", (700, 500), (10, 20, 30)).save(out, "WEBP")
    r = imaging.process_product_image(out.getvalue())
    assert (r.width, r.height) == (700, 500)
