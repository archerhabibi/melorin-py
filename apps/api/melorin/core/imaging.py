"""Picture processing for product images (Pillow): decode, validate, strip metadata, resize, re-encode to WebP.

Bytes in, bytes out - no database, no storage, no request objects. Everything a customer's browser will ever receive is
produced here, never the uploaded file itself: the upload is fully decoded (a file that only *starts* like a PNG is
refused), EXIF/ICC/XMP and any trailing bytes are dropped by re-encoding, the orientation flag is applied before it is
dropped, and the pixel count is bounded so a tiny file that decodes to gigabytes cannot exhaust memory.

``process_image`` is CPU-bound; async callers run it with ``asyncio.to_thread``.
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

from melorin.core.errors import AppError

# Formats a store admin may upload (what a phone or a design tool exports). Pillow's detected format decides, not the
# file name or the declared content type.
ACCEPTED_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})

MAX_PIXELS = 40_000_000  # width * height; a 6000x6000 photo is 36 MP
MIN_SIDE = 200  # px; smaller than this looks blurry on a store card

# Output renditions: name -> longest side in px. Images are only ever shrunk, never enlarged.
VARIANTS: dict[str, int] = {"card": 800, "full": 1600}
OUTPUT_TYPE = "image/webp"
WEBP_QUALITY = 82
WEBP_METHOD = 4  # 0 fast .. 6 slow/small; 4 is the library default trade-off


@dataclass(frozen=True)
class ProcessedImage:
    variants: dict[str, bytes]  # rendition name -> WebP bytes
    width: int  # of the oriented source, before shrinking
    height: int
    source_format: str  # JPEG | PNG | WEBP
    version: str  # first 16 hex chars of the sha256 of the "full" rendition: changes whenever the picture changes


def _reject(code: str, message: str, status: int = 422) -> AppError:
    return AppError(code, message, status)


def _open(data: bytes) -> Image.Image:
    """Open without decoding pixels yet and refuse everything that is not an accepted, bounded picture."""
    try:
        im = Image.open(io.BytesIO(data))
    except Image.DecompressionBombError as exc:
        raise _reject("IMAGE_TOO_BIG", "ابعاد تصویر بیش از حد بزرگ است.", 413) from exc
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise _reject("IMAGE_UNREADABLE", "فایل، تصویر معتبری نیست یا خراب است.") from exc
    if im.format not in ACCEPTED_FORMATS:
        raise _reject("IMAGE_FORMAT", "فقط تصویر JPG، PNG یا WebP مجاز است.", 415)
    width, height = im.size
    if width * height > MAX_PIXELS:
        raise _reject("IMAGE_TOO_BIG", f"ابعاد تصویر بیش از حد بزرگ است (حداکثر {MAX_PIXELS // 1_000_000} مگاپیکسل).", 413)
    return im


def _decode(im: Image.Image) -> Image.Image:
    """Decode the first frame fully (a truncated or corrupt file fails here), apply the camera orientation, normalise the mode."""
    try:
        im.seek(0)  # animated PNG/WebP: the first frame is the picture
        im.load()
        im = ImageOps.exif_transpose(im)  # a phone photo stores "rotate me" in EXIF; bake it in before EXIF is dropped
        has_alpha = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
        return im.convert("RGBA" if has_alpha else "RGB")
    except (OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError) as exc:
        raise _reject("IMAGE_UNREADABLE", "فایل، تصویر معتبری نیست یا خراب است.") from exc


def _encode(im: Image.Image, longest_side: int) -> bytes:
    out = im.copy()
    out.thumbnail((longest_side, longest_side), Image.Resampling.LANCZOS)  # shrinks only, keeps the aspect ratio
    buf = io.BytesIO()
    # No exif / icc_profile / xmp arguments: nothing from the upload (GPS position, camera serial...) survives.
    out.save(buf, format="WEBP", quality=WEBP_QUALITY, method=WEBP_METHOD)
    return buf.getvalue()


def process_image(data: bytes) -> ProcessedImage:
    """Validate an uploaded picture and build its WebP renditions. Raises ``AppError`` with a Persian message for any rejection."""
    if not data:
        raise _reject("EMPTY_FILE", "فایل خالی است.")
    im = _open(data)
    source_format = str(im.format)
    decoded = _decode(im)
    width, height = decoded.size
    if min(width, height) < MIN_SIDE:
        raise _reject("IMAGE_TOO_SMALL", f"تصویر خیلی کوچک است؛ هر ضلع باید دست‌کم {MIN_SIDE} پیکسل باشد.")
    variants = {name: _encode(decoded, side) for name, side in VARIANTS.items()}
    version = hashlib.sha256(variants["full"]).hexdigest()[:16]
    return ProcessedImage(variants=variants, width=width, height=height, source_format=source_format, version=version)
