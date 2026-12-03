"""Product pictures over HTTP: the admin attaches one per product, the storefront catalog and the public image route serve it.

Drives the real app with a real admin session. The picture bytes are written to a throw-away LocalStorage so the tests can prove that
replacing, removing and deleting really remove the files, not just the rows."""

from __future__ import annotations

import io
import os
import uuid

import pytest
from PIL import Image
from sqlalchemy import func, select

from _db import make_product, make_store
from _http import PASSWORD, add_user, api_client, totp_now
from melorin.core import storage
from melorin.kernel.models.bundles import Bundle, BundleProduct
from melorin.kernel.models.catalog import Product, ProductImage, StoreProduct
from melorin.kernel.models.system import AuditEvent, FileObject

AUTH = "/api/v1/auth"
ADMIN = "/api/v1/admin"
API = "/api/v1"


@pytest.fixture(autouse=True)
def _storage(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "_storage", storage.LocalStorage(str(tmp_path)))
    return tmp_path


def _picture(fmt="JPEG", size=(1600, 1000), color=(30, 120, 200)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, fmt)
    return out.getvalue()


def _upload(data: bytes, name="photo.jpg", ctype="image/jpeg"):
    return {"file": (name, data, ctype)}


async def _admin(c, maker, email="root@example.com"):
    await add_user(maker, email=email, admin=True, totp=True)
    r = await c.post(f"{AUTH}/password/login", json={"email": email, "password": PASSWORD, "totp_code": totp_now()})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def _product(maker) -> uuid.UUID:
    async with maker() as s:
        p = await make_product(s)
        await s.commit()
        return p.id


def _files_on_disk(root) -> list[str]:
    return sorted(os.path.join(d, f) for d, _, fs in os.walk(root) for f in fs)


async def _count(maker, model) -> int:
    async with maker() as s:
        return int(await s.scalar(select(func.count()).select_from(model)) or 0)


def _code(r) -> str | None:
    body = r.json()
    return body.get("error", body).get("code") if isinstance(body, dict) else None


async def test_admin_uploads_a_picture_and_the_product_carries_its_urls(_storage):
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        pid = await _product(maker)
        r = await c.put(f"{ADMIN}/products/{pid}/image", headers=h, files=_upload(_picture()))
        assert r.status_code == 200, r.text
        image = r.json()["image"]
        assert image["url"] == f"{API}/products/{pid}/image?v={image['version']}"
        assert image["thumb_url"] == f"{API}/products/{pid}/image?v={image['version']}&size=thumb"
        assert (image["width"], image["height"]) == (1280, 800)
        # the list endpoint returns the same picture
        listed = (await c.get(f"{ADMIN}/products", headers=h)).json()
        assert [p["image"]["version"] for p in listed if p["id"] == str(pid)] == [image["version"]]
        assert await _count(maker, ProductImage) == 1 and await _count(maker, FileObject) == 2
        assert len(_files_on_disk(_storage)) == 2


async def test_the_public_route_serves_webp_with_etag_and_year_long_cache_for_the_current_version():
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        pid = await _product(maker)
        v = (await c.put(f"{ADMIN}/products/{pid}/image", headers=h, files=_upload(_picture()))).json()["image"]["version"]

        full = await c.get(f"{API}/products/{pid}/image", params={"v": v})  # no sign-in: product pictures are public
        assert full.status_code == 200 and full.headers["content-type"] == "image/webp"
        assert full.headers["cache-control"] == "public, max-age=31536000, immutable"
        assert full.headers["x-content-type-options"] == "nosniff"
        assert Image.open(io.BytesIO(full.content)).size == (1280, 800)

        thumb = await c.get(f"{API}/products/{pid}/image", params={"v": v, "size": "thumb"})
        assert Image.open(io.BytesIO(thumb.content)).size == (480, 300)

        again = await c.get(f"{API}/products/{pid}/image", params={"v": v}, headers={"If-None-Match": full.headers["etag"]})
        assert again.status_code == 304 and not again.content

        stale = await c.get(f"{API}/products/{pid}/image", params={"v": "oldversion"})  # an old link still works, but is revalidated
        assert stale.status_code == 200 and "immutable" not in stale.headers["cache-control"]


async def test_replacing_the_picture_changes_the_version_and_removes_the_old_files(_storage):
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        pid = await _product(maker)
        first = (await c.put(f"{ADMIN}/products/{pid}/image", headers=h, files=_upload(_picture(color=(255, 0, 0))))).json()["image"]
        before = _files_on_disk(_storage)
        second = (
            await c.put(
                f"{ADMIN}/products/{pid}/image", headers=h, files=_upload(_picture("PNG", (900, 900), (0, 255, 0)), "p.png", "image/png")
            )
        ).json()["image"]
        assert second["version"] != first["version"] and (second["width"], second["height"]) == (900, 900)
        after = _files_on_disk(_storage)
        assert len(after) == 2 and not set(before) & set(after)  # old blobs are gone
        assert await _count(maker, ProductImage) == 1 and await _count(maker, FileObject) == 2
        async with maker() as s:
            actions = (await s.scalars(select(AuditEvent.action).where(AuditEvent.entity_type == "product"))).all()
        assert "product.image_set" in actions and "product.image_replaced" in actions


async def test_removing_the_picture_deletes_rows_and_files_and_is_idempotent(_storage):
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        pid = await _product(maker)
        await c.put(f"{ADMIN}/products/{pid}/image", headers=h, files=_upload(_picture()))
        r = await c.delete(f"{ADMIN}/products/{pid}/image", headers=h)
        assert r.status_code == 200 and r.json()["image"] is None
        assert await _count(maker, ProductImage) == 0 and await _count(maker, FileObject) == 0
        assert _files_on_disk(_storage) == []
        assert (await c.get(f"{API}/products/{pid}/image")).status_code == 404
        assert (await c.delete(f"{ADMIN}/products/{pid}/image", headers=h)).status_code == 200  # nothing left to remove


async def test_deleting_a_product_takes_its_picture_with_it(_storage):
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        pid = await _product(maker)
        await c.put(f"{ADMIN}/products/{pid}/image", headers=h, files=_upload(_picture()))
        assert (await c.delete(f"{ADMIN}/products/{pid}", headers=h)).status_code == 200
        assert await _count(maker, ProductImage) == 0 and await _count(maker, FileObject) == 0
        assert _files_on_disk(_storage) == []


@pytest.mark.parametrize(
    ("name", "data", "ctype", "status", "code"),
    [
        ("svg", b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", "image/svg+xml", 415, "UNSUPPORTED_FILE"),
        ("html renamed to jpg", b"<html><script>alert(1)</script></html>", "image/jpeg", 415, "UNSUPPORTED_FILE"),
        ("empty", b"", "image/jpeg", 422, "EMPTY_FILE"),
        ("tiny", _picture(size=(120, 120)), "image/jpeg", 422, "IMAGE_TOO_SMALL"),
        ("too many bytes", b"\xff\xd8\xff" + b"0" * (5 * 1024 * 1024 + 10), "image/jpeg", 413, "FILE_TOO_LARGE"),
    ],
)
async def test_unusable_uploads_are_refused_and_leave_nothing_behind(_storage, name, data, ctype, status, code):
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        pid = await _product(maker)
        r = await c.put(f"{ADMIN}/products/{pid}/image", headers=h, files=_upload(data, "x", ctype))
        assert (r.status_code, _code(r)) == (status, code), name
        assert await _count(maker, ProductImage) == 0 and await _count(maker, FileObject) == 0
        assert _files_on_disk(_storage) == []


async def test_a_failed_replacement_keeps_the_old_picture(_storage):
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        pid = await _product(maker)
        good = (await c.put(f"{ADMIN}/products/{pid}/image", headers=h, files=_upload(_picture()))).json()["image"]
        r = await c.put(f"{ADMIN}/products/{pid}/image", headers=h, files=_upload(b"not an image at all", "x.jpg", "image/jpeg"))
        assert r.status_code == 415
        still = await c.get(f"{API}/products/{pid}/image", params={"v": good["version"]})
        assert still.status_code == 200
        assert len(_files_on_disk(_storage)) == 2


async def test_unknown_product_is_404():
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        ghost = uuid.uuid4()
        assert (await c.put(f"{ADMIN}/products/{ghost}/image", headers=h, files=_upload(_picture()))).status_code == 404
        assert (await c.delete(f"{ADMIN}/products/{ghost}/image", headers=h)).status_code == 404
        assert (await c.get(f"{API}/products/{ghost}/image")).status_code == 404


async def test_only_an_admin_session_may_change_a_picture():
    async with api_client() as (c, maker, _main):
        pid = await _product(maker)
        anon = await c.put(f"{ADMIN}/products/{pid}/image", files=_upload(_picture()))
        assert anon.status_code in (401, 403)
        await add_user(maker, email="cust@example.com")
        login = await c.post(f"{AUTH}/password/login", json={"email": "cust@example.com", "password": PASSWORD})
        h = {"Authorization": f"Bearer {login.json()['access_token']}"}
        assert (await c.put(f"{ADMIN}/products/{pid}/image", headers=h, files=_upload(_picture()))).status_code in (401, 403)
        assert (await c.delete(f"{ADMIN}/products/{pid}/image", headers=h)).status_code in (401, 403)
        assert await _count(maker, ProductImage) == 0


async def test_the_store_catalog_shows_each_package_with_its_picture_or_none(_storage):
    async with api_client() as (c, maker, main):
        h = await _admin(c, maker)
        with_pic = await _product(maker)
        without = await _product(maker)
        v = (await c.put(f"{ADMIN}/products/{with_pic}/image", headers=h, files=_upload(_picture()))).json()["image"]["version"]
        async with maker() as s:
            bundle = Bundle(name="main bundle")
            s.add(bundle)
            await s.flush()
            for pid in (with_pic, without):  # sellable = enabled for the store AND listed in a sales bundle
                s.add(StoreProduct(store_id=main.id, product_id=pid, is_enabled=True, is_listed=True))
                s.add(BundleProduct(bundle_id=bundle.id, product_id=pid, is_listed=True))
            await s.commit()
        r = await c.get(f"{API}/stores/{main.id}/catalog")
        assert r.status_code == 200, r.text
        by_id = {i["product_id"]: i for i in r.json()}
        assert by_id[str(with_pic)]["image_url"] == f"{API}/products/{with_pic}/image?v={v}"
        assert by_id[str(with_pic)]["thumb_url"].endswith(f"?v={v}&size=thumb")
        assert by_id[str(without)]["image_url"] is None and by_id[str(without)]["thumb_url"] is None


async def test_a_store_that_does_not_sell_the_package_still_cannot_list_it_just_because_it_has_a_picture():
    """The picture route is public by design (marketing content), but it never makes a package appear in a catalog."""
    async with api_client() as (c, maker, _main):
        h = await _admin(c, maker)
        pid = await _product(maker)
        await c.put(f"{ADMIN}/products/{pid}/image", headers=h, files=_upload(_picture()))
        async with maker() as s:
            other = await make_store(s, kind="reseller")
            await s.commit()
        r = await c.get(f"{API}/stores/{other.id}/catalog")
        assert r.status_code == 200 and all(i["product_id"] != str(pid) for i in r.json())
        async with maker() as s:
            assert (await s.scalar(select(Product.id).where(Product.id == pid))) is not None
