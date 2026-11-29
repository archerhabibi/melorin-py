"""The Google nonce cookie must reach EVERY route that checks it. A cookie only travels to paths under its Path; it used to be scoped to
/api/v1/auth/google, so sign-in saw it but the two link routes never did and every «connect Google» from a signed-in session failed with
GOOGLE_NONCE_INVALID in a real browser (the unit tests built fake requests with the cookie already attached and could not notice)."""

from __future__ import annotations

import pytest

from _http import api_client
from melorin.core.errors import AppError
from melorin.modules.identity import google as google_signin
from melorin.modules.identity.routes._common import GOOGLE_NONCE_COOKIE, GOOGLE_NONCE_LEGACY_PATH, GOOGLE_NONCE_PATH

API = "/api/v1/auth"
ROUTES = ("/api/v1/auth/google", "/api/v1/identity/link/google", "/api/v1/me/identities/google")


@pytest.mark.parametrize("path", ROUTES)
async def test_the_browser_sends_the_nonce_cookie_to_every_google_route(monkeypatch, path):
    seen: list = []

    async def fake_claims(session, id_token, nonce):
        seen.append(nonce)
        raise AppError("STOP", "stop here: only the nonce the server received matters", 400)

    monkeypatch.setattr(google_signin, "google_claims", fake_claims)
    async with api_client() as (c, _maker, _main):
        code = (await c.post(f"{API}/email/request-code", json={"email": "n@example.com"})).json()["dev_code"]
        pair = (await c.post(f"{API}/email/verify-code", json={"email": "n@example.com", "code": code})).json()
        nonce = (await c.get(f"{API}/google/nonce")).json()["nonce"]
        # the httpx cookie jar applies the same domain/path matching as a browser
        await c.post(path, json={"id_token": "x" * 40}, headers={"Authorization": "Bearer " + pair["access_token"]})
    assert seen == [nonce]


async def test_issuing_a_nonce_clears_the_old_narrow_cookie_so_it_cannot_shadow_the_new_one():
    async with api_client() as (c, _maker, _main):
        c.cookies.set(GOOGLE_NONCE_COOKIE, "stale", path=GOOGLE_NONCE_LEGACY_PATH)
        r = await c.get(f"{API}/google/nonce")
        cookies = r.headers.get_list("set-cookie")
    assert any(f"Path={GOOGLE_NONCE_PATH}" in h and "HttpOnly" in h for h in cookies)
    assert any(f"Path={GOOGLE_NONCE_LEGACY_PATH}" in h and "Max-Age=0" in h for h in cookies)
