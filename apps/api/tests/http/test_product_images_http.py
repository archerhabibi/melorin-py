"""Product pictures over HTTP: the admin sets / replaces / removes one, the storefront catalog and the public image URL show it.

Everything runs through the real app. Stored files go to a throw-away directory so the tests can prove what is on disk:
two WebP renditions per picture, none left behind by a replacement, a removal, a product delete or a refused upload."""

from __future__ import annotations

import io
import uuid

import pytest
from PIL import Image
from sqlalchemy import select

from _db import make_product
from _http import PASSWORD, add_user, api_client, totp_now
from melorin.core import storage
from melorin.kernel.models.bundles import Bundle, BundleProduct
from melorin.kernel.models.catalog import Product, StoreProduct
from melorin.kernel.models.identity import User
from melorin.kernel.models.system import AuditEvent, FileObject

AUTH = "/api/v1/auth"
ADMIN = "/api/v1/admin"


def _err(r):
    body = r.json()
    return body.get("error", body).get("code") if isinstance(body, dict) else None


def _picture(size=(2400, 1500), fmt="JPEG", color=(30, 90, 200), **save) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format=fmt, **save)
    return buf.getvalue()


def _upload(data: bytes, name="p.jpg", ctype="image/jpeg"):
    return {"file": (name, data, ctype)}


async def _admin(c, maker, *, roles=None, email="root@example.com"):
    user = await add_user(maker, email=email, admin=True, totp=True)
    if roles is not None:
        async with maker() as s:
            (await s.get(User, user.id)).admin_roles = roles
            await s.commit()
    r = await c.post(f"{AUTH}/password/login", json={"email": email, "password": PASSWORD, "totp_code": totp_now()})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _files(root) -> list:
    return [p for p in root.rglob("*") if p.is_file()]


async def _product(maker) -> str:
    async with maker() as s:
        p = await make_product(s)
        await s.commit()
        return str(p.id)


async def _audit(maker, action) -> int:
    async with maker() as s:
        return len((await s.scalars(select(AuditEvent).where(AuditEvent.action == action))).all())


@pytest.fixture
def disk(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "_storage", storage.LocalStorage(str(tmp_path)))
    return tmp_path


# --- set, serve -------------------------------------------------------------------------------------------------------


async def test_admin_sets_a_picture_and_it_is_served_publicly_as_webp(disk):
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        pid = await _product(maker)
        r = await c.put(f"{ADMIN}/products/{pid}/image", files=_upload(_picture()), headers=h)
        assert r.status_code == 200, r.text
        body = r.json()
        assert len(body["image_version"]) == 16
        assert body["image_url"] == f"/api/v1/products/{pid}/image/card?v={body['image_version']}"
        assert len(_files(disk)) == 2  # card + full; the upload itself is never kept
        async with maker() as s:
            rows = (await s.scalars(select(FileObject).where(FileObject.purpose == "product_image"))).all()
            assert sorted(fo.content_type for fo in rows) == ["image/webp", "image/webp"]
        assert await _audit(maker, "product.image_set") == 1

        # anonymous visitors get the card (<= 800 px) and the full rendition (<= 1600 px), aggressively cacheable
        card = await c.get(body["image_url"])
        assert card.status_code == 200
        assert card.headers["content-type"] == "image/webp"
        assert card.headers["cache-control"] == "public, max-age=31536000, immutable"
        assert card.headers["x-content-type-options"] == "nosniff"
        assert Image.open(io.BytesIO(card.content)).size == (800, 500)
        full = await c.get(f"/api/v1/products/{pid}/image/full?v={body['image_version']}")
        assert Image.open(io.BytesIO(full.content)).size == (1600, 1000)


async def test_conditional_requests_and_stale_versions(disk):
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        pid = await _product(maker)
        body = (await c.put(f"{ADMIN}/products/{pid}/image", files=_upload(_picture()), headers=h)).json()
        url = body["image_url"]
        first = await c.get(url)
        again = await c.get(url, headers={"If-None-Match": first.headers["etag"]})
        assert again.status_code == 304 and again.content == b""
        assert (await c.get(url, headers={"If-None-Match": '"something-else"'})).status_code == 200
        # no version, or an outdated one, still works but is not cached "forever"
        bare = await c.get(f"/api/v1/products/{pid}/image/card")
        assert bare.status_code == 200 and bare.headers["cache-control"] == "public, max-age=300"
        assert (await c.get(f"/api/v1/products/{pid}/image/card?v=old")).headers["cache-control"] == "public, max-age=300"


async def test_nothing_to_serve_is_a_404(disk):
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        pid = await _product(maker)
        assert (await c.get(f"/api/v1/products/{pid}/image/card")).status_code == 404  # product without a picture
        assert (await c.get("/api/v1/products/00000000-0000-0000-0000-000000000001/image/card")).status_code == 404
        await c.put(f"{ADMIN}/products/{pid}/image", files=_upload(_picture()), headers=h)
        assert (await c.get(f"/api/v1/products/{pid}/image/huge")).status_code == 404  # unknown rendition
        for path in _files(disk):  # the row exists but the volume lost the file
            path.unlink()
        assert (await c.get(f"/api/v1/products/{pid}/image/card")).status_code == 404


async def test_the_storefront_catalog_carries_the_picture_urls(disk):
    async with api_client() as (c, maker, main):
        h = await _admin(c, maker)
        async with maker() as s:
            with_pic, without_pic = await make_product(s), await make_product(s)
            group = Bundle(name="G", selection_mode="automatic", is_enabled=True)
            s.add(group)
            await s.flush()
            for p in (with_pic, without_pic):
                s.add_all(
                    [BundleProduct(bundle_id=group.id, product_id=p.id), StoreProduct(store_id=main.id, product_id=p.id, is_enabled=True)]
                )
            await s.commit()
            with_id, without_id = str(with_pic.id), str(without_pic.id)
        version = (await c.put(f"{ADMIN}/products/{with_id}/image", files=_upload(_picture()), headers=h)).json()["image_version"]

        items = {i["product_id"]: i for i in (await c.get(f"/api/v1/stores/{main.id}/catalog")).json()}
        assert items[with_id]["image_url"] == f"/api/v1/products/{with_id}/image/card?v={version}"
        assert items[with_id]["image_full_url"] == f"/api/v1/products/{with_id}/image/full?v={version}"
        assert items[without_id]["image_url"] is None and items[without_id]["image_full_url"] is None


# --- replace, remove, delete: no file is left behind -------------------------------------------------------------------


async def test_replacing_a_picture_swaps_the_files_and_the_version(disk):
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        pid = await _product(maker)
        first = (await c.put(f"{ADMIN}/products/{pid}/image", files=_upload(_picture(color=(200, 30, 30))), headers=h)).json()
        old_files = set(_files(disk))
        second = (await c.put(f"{ADMIN}/products/{pid}/image", files=_upload(_picture(color=(30, 200, 30))), headers=h)).json()
        assert second["image_version"] != first["image_version"]
        assert len(_files(disk)) == 2 and not old_files & set(_files(disk))  # the old renditions are gone from disk ...
        async with maker() as s:
            assert (
                len((await s.scalars(select(FileObject).where(FileObject.purpose == "product_image"))).all()) == 2
            )  # ... and from the table
        assert await _audit(maker, "product.image_replaced") == 1
        assert (await c.get(first["image_url"])).headers["cache-control"] == "public, max-age=300"  # the old URL is merely not "forever"


async def test_removing_a_picture_is_idempotent_and_cleans_up(disk):
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        pid = await _product(maker)
        assert (await c.delete(f"{ADMIN}/products/{pid}/image", headers=h)).json()["image_url"] is None  # nothing to remove: fine
        await c.put(f"{ADMIN}/products/{pid}/image", files=_upload(_picture()), headers=h)
        r = await c.delete(f"{ADMIN}/products/{pid}/image", headers=h)
        assert r.status_code == 200 and r.json()["image_version"] is None and r.json()["image_url"] is None
        assert _files(disk) == []
        async with maker() as s:
            assert (await s.scalars(select(FileObject).where(FileObject.purpose == "product_image"))).all() == []
        assert await _audit(maker, "product.image_removed") == 1  # only the real removal is recorded
        assert (await c.get(f"/api/v1/products/{pid}/image/card")).status_code == 404


async def test_deleting_the_product_deletes_its_picture(disk):
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        pid = await _product(maker)
        await c.put(f"{ADMIN}/products/{pid}/image", files=_upload(_picture()), headers=h)
        assert len(_files(disk)) == 2
        assert (await c.delete(f"{ADMIN}/products/{pid}", headers=h)).status_code == 200
        assert _files(disk) == []
        async with maker() as s:
            assert await s.get(Product, uuid.UUID(pid)) is None
            assert (await s.scalars(select(FileObject).where(FileObject.purpose == "product_image"))).all() == []


async def test_the_admin_product_list_shows_the_picture(disk):
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        pid = await _product(maker)
        assert (await c.get(f"{ADMIN}/products", headers=h)).json()[0]["image_url"] is None
        await c.put(f"{ADMIN}/products/{pid}/image", files=_upload(_picture()), headers=h)
        row = (await c.get(f"{ADMIN}/products", headers=h)).json()[0]
        assert row["id"] == pid and row["image_url"].startswith(f"/api/v1/products/{pid}/image/card?v=")


# --- refusals ---------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "data, name, ctype, status, code",
    [
        (b"", "p.jpg", "image/jpeg", 422, "EMPTY_FILE"),
        (b"just some text", "p.jpg", "image/jpeg", 422, "IMAGE_UNREADABLE"),
        (b"%PDF-1.7\n", "p.pdf", "application/pdf", 422, "IMAGE_UNREADABLE"),
        (b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, "p.png", "image/png", 422, "IMAGE_UNREADABLE"),  # signature only
        (_picture(size=(400, 400), fmt="GIF"), "p.gif", "image/gif", 415, "IMAGE_FORMAT"),
        (_picture(size=(150, 900), fmt="PNG"), "p.png", "image/png", 422, "IMAGE_TOO_SMALL"),
        (b"\x00" * (5 * 1024 * 1024 + 1), "p.jpg", "image/jpeg", 413, "FILE_TOO_LARGE"),
    ],
)
async def test_bad_uploads_are_refused_and_leave_no_trace(disk, data, name, ctype, status, code):
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        pid = await _product(maker)
        r = await c.put(f"{ADMIN}/products/{pid}/image", files=_upload(data, name, ctype), headers=h)
        assert (r.status_code, _err(r)) == (status, code), r.text
        assert _files(disk) == []
        async with maker() as s:
            assert (await s.get(Product, uuid.UUID(pid))).image_version is None
            assert (await s.scalars(select(FileObject))).all() == []
        assert await _audit(maker, "product.image_set") == 0


async def test_a_failed_replacement_keeps_the_current_picture(disk):
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        pid = await _product(maker)
        good = (await c.put(f"{ADMIN}/products/{pid}/image", files=_upload(_picture()), headers=h)).json()
        before = set(_files(disk))
        r = await c.put(f"{ADMIN}/products/{pid}/image", files=_upload(b"not a picture"), headers=h)
        assert r.status_code == 422
        assert set(_files(disk)) == before
        assert (await c.get(good["image_url"])).status_code == 200


async def test_an_unknown_product_is_a_404_and_stores_nothing(disk):
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        ghost = "00000000-0000-0000-0000-00000000dead"
        assert (await c.put(f"{ADMIN}/products/{ghost}/image", files=_upload(_picture()), headers=h)).status_code == 404
        assert (await c.delete(f"{ADMIN}/products/{ghost}/image", headers=h)).status_code == 404
        assert _files(disk) == []


# --- who may do it ----------------------------------------------------------------------------------------------------


async def test_only_admins_with_catalog_write_may_change_pictures(disk):
    async with api_client() as (c, maker, _main):
        pid = await _product(maker)
        url = f"{ADMIN}/products/{pid}/image"
        assert (await c.put(url, files=_upload(_picture()))).status_code == 401  # anonymous
        assert (await c.delete(url)).status_code == 401

        await add_user(maker, email="buyer@example.com")
        login = await c.post(f"{AUTH}/password/login", json={"email": "buyer@example.com", "password": PASSWORD})
        customer = {"Authorization": f"Bearer {login.json()['access_token']}"}
        assert (await c.put(url, files=_upload(_picture()), headers=customer)).status_code == 403  # a customer

        support = await _admin(c, maker, roles=["support"], email="help@example.com")  # catalog: read only
        assert (await c.put(url, files=_upload(_picture()), headers=support)).status_code == 403
        assert (await c.delete(url, headers=support)).status_code == 403
        assert (await c.get(f"{ADMIN}/products", headers=support)).status_code == 200  # but may look
        manager = await _admin(c, maker, roles=["manager"], email="boss@example.com")  # catalog: read/write
        assert (await c.put(url, files=_upload(_picture()), headers=manager)).status_code == 200
        assert _files(disk) != []
