"""Product pictures: attach, replace, remove and serve the one picture an admin gives a product.

Storage and bookkeeping only; decoding and re-encoding is ``core.imaging`` (pure) and the bytes go through ``core.storage``.
Every change is one transaction: new blobs are written first, the rows switch to them, the old rows go, and only after the commit are
the old blobs deleted. A failure before the commit removes the blobs just written, so a failed upload leaves nothing behind.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import uuid
from typing import Literal

from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from melorin.core import audit
from melorin.core.errors import NotFound
from melorin.core.imaging import OUTPUT_CONTENT_TYPE, ProcessedImage, process_product_image
from melorin.core.storage import get_storage
from melorin.kernel.models.catalog import Product, ProductImage
from melorin.kernel.models.system import FileObject
from melorin.modules.catalog.schemas import ProductImageOut

log = logging.getLogger("melorin.catalog.images")

PURPOSE = "product_image"
Size = Literal["full", "thumb"]
_ONE_YEAR = 365 * 24 * 3600


# ---------------------------------------------------------------- URLs and output shapes
def image_path(product_id: uuid.UUID, version: str, size: Size = "full") -> str:
    """Root-relative public URL (the API is mounted under /api/v1 and reached through the same host as the storefront)."""
    suffix = "&size=thumb" if size == "thumb" else ""
    return f"/api/v1/products/{product_id}/image?v={version}{suffix}"


def image_out(img: ProductImage) -> ProductImageOut:
    return ProductImageOut(
        url=image_path(img.product_id, img.version, "full"),
        thumb_url=image_path(img.product_id, img.version, "thumb"),
        width=img.width,
        height=img.height,
        version=img.version,
        updated_at=img.updated_at,
    )


async def images_for(session: AsyncSession, product_ids: list[uuid.UUID]) -> dict[uuid.UUID, ProductImage]:
    """One query for any number of products (catalog pages and the admin list never ask per product)."""
    if not product_ids:
        return {}
    rows = await session.scalars(select(ProductImage).where(ProductImage.product_id.in_(set(product_ids))))
    return {r.product_id: r for r in rows}


# ---------------------------------------------------------------- blobs
async def _put_blobs(processed: ProcessedImage) -> list[tuple[str, bytes]]:
    storage = get_storage()
    written: list[tuple[str, bytes]] = []
    try:
        for data in (processed.full, processed.thumb):
            written.append((await storage.put(data, OUTPUT_CONTENT_TYPE), data))
    except Exception:
        await delete_blobs([k for k, _ in written])
        raise
    return written


async def delete_blobs(keys: list[str]) -> None:
    """Best effort, after the database commit: a blob that cannot be removed is only wasted disk, never a broken product."""
    storage = get_storage()
    for key in keys:
        try:
            await storage.delete(key)
        except Exception:  # logged, never raised; the row is already gone
            log.warning("could not delete product image blob %s", key, exc_info=True)


async def _drop_file_rows(session: AsyncSession, file_ids: list[uuid.UUID]) -> list[str]:
    """Delete the FileObject rows and return their storage keys (to delete once the transaction has committed)."""
    keys: list[str] = []
    for fid in file_ids:
        fo = await session.get(FileObject, fid)
        if fo is not None:
            keys.append(fo.storage_key)
            await session.delete(fo)
    return keys


# ---------------------------------------------------------------- changes (the caller has locked the product row)
async def set_image(session: AsyncSession, product: Product, *, actor_id: uuid.UUID, data: bytes) -> ProductImage:
    """Attach ``data`` (an uploaded picture) as the product's picture, replacing the current one. Commits."""
    processed = await asyncio.to_thread(process_product_image, data)  # CPU bound; also raises the 4xx for a bad file
    written = await _put_blobs(processed)
    old_keys: list[str] = []
    try:
        file_rows = []
        for key, blob in written:
            fo = FileObject(
                owner_user_id=actor_id,
                store_id=None,
                purpose=PURPOSE,
                storage_key=key,
                content_type=OUTPUT_CONTENT_TYPE,
                size=len(blob),
                sha256=hashlib.sha256(blob).hexdigest(),
            )
            session.add(fo)
            file_rows.append(fo)
        await session.flush()
        full_row, thumb_row = file_rows
        current = await session.scalar(select(ProductImage).where(ProductImage.product_id == product.id))
        replaced = current is not None
        old_file_ids: list[uuid.UUID] = []
        if current is None:
            current = ProductImage(product_id=product.id)
            session.add(current)
        else:
            old_file_ids = [current.file_id, current.thumb_file_id]
        current.file_id, current.thumb_file_id = full_row.id, thumb_row.id
        current.version = full_row.sha256[:12]
        current.width, current.height = processed.width, processed.height
        await session.flush()  # the row points at the new files before the old ones are deleted
        old_keys = await _drop_file_rows(session, old_file_ids)
        audit.record(
            session,
            "product.image_replaced" if replaced else "product.image_set",
            actor_id=actor_id,
            actor_type="admin",
            entity_type="product",
            entity_id=product.id,
            data={"version": current.version, "width": current.width, "height": current.height, "bytes": len(data)},
        )
        await session.commit()
    except Exception:
        await session.rollback()
        await delete_blobs([k for k, _ in written])
        raise
    await delete_blobs(old_keys)
    return current


async def remove_image(session: AsyncSession, product: Product, *, actor_id: uuid.UUID) -> bool:
    """Remove the product's picture. Returns False when it had none. Commits."""
    keys = await detach(session, product.id)
    if keys is None:
        return False
    audit.record(
        session,
        "product.image_removed",
        actor_id=actor_id,
        actor_type="admin",
        entity_type="product",
        entity_id=product.id,
    )
    await session.commit()
    await delete_blobs(keys)
    return True


async def detach(session: AsyncSession, product_id: uuid.UUID) -> list[str] | None:
    """Delete a product's picture rows inside the caller's transaction.

    Returns the blob keys to pass to ``delete_blobs`` once the caller has committed, or ``None`` when the product had no picture.
    Used by ``remove_image`` and by product deletion, which must not leave a picture behind.
    """
    current = await session.scalar(select(ProductImage).where(ProductImage.product_id == product_id))
    if current is None:
        return None
    file_ids = [current.file_id, current.thumb_file_id]
    await session.delete(current)
    await session.flush()
    return await _drop_file_rows(session, file_ids)


# ---------------------------------------------------------------- public serving
def _etag(sha256: str) -> str:
    return f'"{sha256}"'


async def image_response(
    session: AsyncSession, product_id: uuid.UUID, *, size: Size, version: str | None, if_none_match: str | None
) -> Response:
    """The picture bytes. Product pictures are public store content (no sign-in), so they can be cached by browsers and proxies.

    A URL carrying the current ``version`` never changes its content (a replaced picture has a new version), so it is cached as
    immutable for a year; a stale or missing version is served too (an old link keeps working) but is revalidated after a few minutes.
    """
    img = await session.scalar(select(ProductImage).where(ProductImage.product_id == product_id))
    if img is None:
        raise NotFound("تصویر")
    fo = await session.get(FileObject, img.thumb_file_id if size == "thumb" else img.file_id)
    if fo is None:
        raise NotFound("تصویر")
    etag = _etag(fo.sha256)
    cache = f"public, max-age={_ONE_YEAR}, immutable" if version == img.version else "public, max-age=300, must-revalidate"
    headers = {"ETag": etag, "Cache-Control": cache, "X-Content-Type-Options": "nosniff", "Content-Disposition": "inline"}
    if if_none_match and etag in {part.strip().removeprefix("W/") for part in if_none_match.split(",")}:
        return Response(status_code=304, headers=headers)
    data = await get_storage().get(fo.storage_key)
    return Response(content=data, media_type=fo.content_type, headers=headers)
