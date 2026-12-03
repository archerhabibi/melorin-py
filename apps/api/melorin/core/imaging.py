"""Product pictures: decode, validate, normalise and re-encode an uploaded image.

An admin may upload a photo straight from a phone: 12 MP, Display-P3 colours, GPS position in the EXIF block, a rotation flag
instead of rotated pixels. Storing those bytes as they are would put the camera's metadata on a public page and make every
storefront visit download megabytes. Instead the upload is decoded with Pillow and written again as two WebP renditions:

* ``full``  - longest side at most ``FULL_MAX_SIDE`` px, used on the package card;
* ``thumb`` - longest side at most ``THUMB_MAX_SIDE`` px, used in lists.

The result carries no metadata at all (WebP is written without EXIF/ICC chunks), the colours are converted to sRGB first, and the
rotation flag is applied to the pixels. The declared content type and the file name of the upload are ignored: what the bytes
really are decides. Only JPEG, PNG and WebP are decoded (``formats=`` below), so SVG (script), GIF/TIFF/BMP and every other
Pillow plugin are refused before any decoder runs.

Pure and synchronous (CPU bound): callers run it in a worker thread (``asyncio.to_thread``).
"""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError

from melorin.core.errors import AppError

ACCEPTED_FORMATS = ("JPEG", "PNG", "WEBP")
OUTPUT_CONTENT_TYPE = "image/webp"

FULL_MAX_SIDE = 1280
THUMB_MAX_SIDE = 480
MIN_SIDE = 200  # the shorter side of the original; smaller pictures look broken on a card
WEBP_QUALITY = 82

# Decoded size limits, in pixels. A small PNG can describe a gigantic canvas (decompression bomb) and the API container has a
# fixed memory budget. JPEG is decoded at a reduced scale (``Image.draft``), so a 50 MP phone photo costs little; PNG and WebP
# have no such shortcut and are bounded tighter.
MAX_PIXELS = {"JPEG": 50_000_000, "PNG": 16_000_000, "WEBP": 16_000_000}

_SRGB = ImageCms.createProfile("sRGB")


@dataclass(frozen=True)
class ProcessedImage:
    full: bytes
    thumb: bytes
    width: int  # of the ``full`` rendition
    height: int


def _unsupported() -> AppError:
    return AppError("UNSUPPORTED_FILE", "فقط تصویر JPG، PNG یا WebP مجاز است.", 415)


def _invalid() -> AppError:
    return AppError("INVALID_IMAGE", "فایل تصویر خراب است یا خوانده نمی‌شود.", 422)


def _to_srgb(im: Image.Image) -> Image.Image:
    """Convert an embedded ICC profile (phones shoot Display-P3) to sRGB, the colour space browsers assume for untagged images."""
    icc = im.info.get("icc_profile")
    if not icc or im.mode not in ("RGB", "CMYK"):
        return im
    try:
        converted = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(BytesIO(icc)), _SRGB, outputMode="RGB")
    except (ImageCms.PyCMSError, OSError, ValueError):
        return im  # a broken profile must not reject a good picture; fall back to the pixel values as they are
    return converted or im


def _flatten_mode(im: Image.Image) -> Image.Image:
    """RGB, or RGBA when the picture really has transparency (a cut-out product on a transparent background)."""
    has_alpha = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
    return im.convert("RGBA" if has_alpha else "RGB")


def _encode(im: Image.Image, max_side: int) -> tuple[bytes, tuple[int, int]]:
    rendition = im.copy()
    rendition.thumbnail((max_side, max_side), Image.Resampling.LANCZOS, reducing_gap=2.0)  # never upscales
    buf = BytesIO()
    rendition.save(buf, "WEBP", quality=WEBP_QUALITY, method=4)  # no exif=/icc_profile= argument: nothing is carried over
    return buf.getvalue(), rendition.size


def process_product_image(data: bytes) -> ProcessedImage:
    """Validate ``data`` as a picture and return its two WebP renditions. Raises ``AppError`` (4xx, Persian message) otherwise."""
    if not data:
        raise AppError("EMPTY_FILE", "فایل خالی است.", 422)
    try:
        # The pixel limits below are far under Pillow's own bomb threshold (about 89 MP), so they decide first and nothing is decoded
        # for an oversized canvas. (No warnings.catch_warnings here: it is not thread-safe and this runs in worker threads.)
        opened = Image.open(BytesIO(data), formats=ACCEPTED_FORMATS)
        fmt = str(opened.format)
        width, height = opened.size
        if width * height > MAX_PIXELS[fmt]:
            raise AppError("IMAGE_DIMENSIONS_TOO_LARGE", "ابعاد تصویر بیش از حد بزرگ است؛ تصویر کوچک‌تری انتخاب کنید.", 422)
        if min(width, height) < MIN_SIDE:
            raise AppError("IMAGE_TOO_SMALL", f"تصویر خیلی کوچک است؛ ضلع کوچک‌تر باید حداقل {MIN_SIDE} پیکسل باشد.", 422)
        if fmt == "JPEG":
            opened.draft("RGB", (FULL_MAX_SIDE, FULL_MAX_SIDE))  # decode at 1/2, 1/4 or 1/8 scale when the picture is far larger
        opened.load()
        im = _flatten_mode(_to_srgb(ImageOps.exif_transpose(opened)))  # exif_transpose: the rotation flag becomes real rotation
        full, (out_w, out_h) = _encode(im, FULL_MAX_SIDE)
        thumb, _ = _encode(im, THUMB_MAX_SIDE)
    except AppError:
        raise
    except UnidentifiedImageError as e:
        raise _unsupported() from e
    except (OSError, SyntaxError, ValueError, EOFError, Image.DecompressionBombError) as e:
        raise _invalid() from e
    return ProcessedImage(full=full, thumb=thumb, width=out_w, height=out_h)
