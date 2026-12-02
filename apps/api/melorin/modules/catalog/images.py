"""Product pictures: one picture per product, kept as WebP renditions in ``file_objects`` and referenced from the product.

The admin uploads one image; ``core.imaging`` validates it and produces a ``card`` rendition (store grid, lists) and a
``full`` one (high-density screens). Only the renditions are stored - never the upload itself. They are public marketing
content (the storefront shows them to anonymous visitors), so unlike receipts and ticket images they are served without a
login, from a URL that carries the picture's version and can therefore be cached for a year.
"""

import asyncio
import hashlib
import logging
import uuid

from fastapi import UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from melorin.core import audit, imaging
from melorin.core.config import get_settings
from melorin.core.errors import AppError, NotFound
from melorin.core.storage import get_storage
from melorin.kernel.models.catalog import Product
from melorin.kernel.models.system import FileObject

log = logging.getLogger("melorin.catalog.images")

PURPOSE = "product_image"
IMMUTABLE = "public, max-age=31536000, immutable"  # the URL contains the version: a new picture is a new URL
REVALIDATE = "public, max-age=300"  # a request without (or with an outdated) version


def image_url(product_id: uuid.UUID, version: str | None, variant: str = "card") -> str | None:
    """Public path of a product's picture, or ``None`` when it has none."""
    if not version:
        return None
    return f"/api/v1/products/{product_id}/image/{variant}?v={version}"


async def read_upload(file: UploadFile) -> bytes:
    """Read at most ``max_upload_bytes``; a bigger body is refused without buffering the rest of it."""
    limit = get_settings().max_upload_bytes
    buf = bytearray()
    while chunk := await file.read(1024 * 1024):
        buf.extend(chunk)
        if len(buf) > limit:
            raise AppError("FILE_TOO_LARGE", f"حجم تصویر زیاد است (حداکثر {limit // (1024 * 1024)} مگابایت).", 413)
    return bytes(buf)


async def _locked(session: AsyncSession, product_id: uuid.UUID) -> Product:
    """The product row, locked for the rest of the transaction so two admins cannot replace its picture at once."""
    q = select(Product).where(Product.id == product_id).with_for_update().execution_options(populate_existing=True)
    p = await session.scalar(q)
    if p is None:
        raise NotFound("محصول")
    return p


async def detach(session: AsyncSession, p: Product) -> list[str]:
    """Forget the product's current picture in this transaction.

    Returns the storage keys of the dropped renditions: the caller deletes them with ``delete_keys`` once the transaction
    has committed, so a rollback never leaves a product pointing at a deleted file.
    """
    ids = [i for i in (p.image_card_file_id, p.image_full_file_id) if i is not None]
    p.image_version = p.image_card_file_id = p.image_full_file_id = None
    await session.flush()  # the product stops pointing at the rows before they go
    if not ids:
        return []
    rows = (await session.scalars(select(FileObject).where(FileObject.id.in_(ids)))).all()
    keys = [fo.storage_key for fo in rows]
    for fo in rows:
        await session.delete(fo)
    return keys


async def delete_keys(keys: list[str]) -> None:
    """Remove stored files after the database commit. A failure leaves an unreferenced file, never a broken product."""
    storage = get_storage()
    for key in keys:
        try:
            await storage.delete(key)
        except Exception:  # noqa: BLE001 - best effort: the row is already gone
            log.warning("product image file %s could not be deleted", key, exc_info=True)


async def set_image(session: AsyncSession, product_id: uuid.UUID, *, admin_id: uuid.UUID, file: UploadFile) -> Product:
    """Set or replace a product's picture from an uploaded file. The upload is fully validated before anything is stored."""
    data = await read_upload(file)
    processed = await asyncio.to_thread(imaging.process_image, data)  # CPU-bound: keep the event loop free
    storage = get_storage()
    new_keys: list[str] = []
    try:
        p = await _locked(session, product_id)
        rows: dict[str, FileObject] = {}
        for variant, blob in processed.variants.items():
            key = await storage.put(blob, imaging.OUTPUT_TYPE)
            new_keys.append(key)
            rows[variant] = FileObject(
                owner_user_id=admin_id,
                store_id=None,
                purpose=PURPOSE,
                storage_key=key,
                content_type=imaging.OUTPUT_TYPE,
                size=len(blob),
                sha256=hashlib.sha256(blob).hexdigest(),
            )
        replaced = p.image_version is not None
        old_keys = await detach(session, p)
        session.add_all(rows.values())
        await session.flush()
        p.image_card_file_id, p.image_full_file_id, p.image_version = rows["card"].id, rows["full"].id, processed.version
        audit.record(
            session,
            "product.image_replaced" if replaced else "product.image_set",
            actor_id=admin_id,
            actor_type="admin",
            entity_type="product",
            entity_id=p.id,
            data={
                "version": processed.version,
                "source_format": processed.source_format,
                "width": processed.width,
                "height": processed.height,
            },
        )
        await session.commit()
    except Exception:
        await session.rollback()
        await delete_keys(new_keys)  # nothing references them
        raise
    await delete_keys(old_keys)
    return p


async def clear_image(session: AsyncSession, product_id: uuid.UUID, *, admin_id: uuid.UUID) -> Product:
    """Remove a product's picture. A product without one is not an error: the call is idempotent."""
    p = await _locked(session, product_id)
    old_keys = await detach(session, p) if p.image_version is not None else []
    if old_keys:
        audit.record(session, "product.image_removed", actor_id=admin_id, actor_type="admin", entity_type="product", entity_id=p.id)
    await session.commit()  # also releases the row lock when there was nothing to remove
    await delete_keys(old_keys)
    return p


async def image_response(
    session: AsyncSession, product_id: uuid.UUID, variant: str, *, version: str | None, if_none_match: str | None
) -> Response:
    """Serve one rendition. 404 for an unknown product, a product without a picture or an unknown rendition."""
    p = await session.get(Product, product_id)
    file_id = {"card": p.image_card_file_id, "full": p.image_full_file_id}.get(variant) if p and p.image_version else None
    fo = await session.get(FileObject, file_id) if file_id else None
    if p is None or fo is None:
        raise NotFound("تصویر")
    etag = f'"{p.image_version}-{variant}"'
    headers = {
        "ETag": etag,
        "Cache-Control": IMMUTABLE if version == p.image_version else REVALIDATE,
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": "inline",
    }
    if if_none_match and etag in {t.strip().removeprefix("W/") for t in if_none_match.split(",")}:
        return Response(status_code=304, headers=headers)
    try:
        data = await get_storage().get(fo.storage_key)
    except FileNotFoundError as exc:  # the row exists but the file is gone (lost volume): same as no picture
        log.error("product image file %s is missing for product %s", fo.storage_key, product_id)
        raise NotFound("تصویر") from exc
    return Response(content=data, media_type=fo.content_type, headers=headers)
