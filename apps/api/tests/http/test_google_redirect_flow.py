"""The bot's single account button: hand-off token -> Google's "Choose an account" page -> the account on the site.

Covers the whole redirect flow over HTTP (``/auth/google/start|callback|pending|confirm|cancel``) and what ``/me/web-handoff`` now
returns. Google itself is faked at the two network seams (code exchange, ID-token verification); everything else - the signed flow
cookie, PKCE/state/nonce checks, link rules, identity-link reviews, sessions - is the real code."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import select

from _http import add_user, api_client
from melorin.core import integrations
from melorin.core.security import create_access_token
from melorin.kernel.models.identity import Identity, IdentityLinkReview
from melorin.modules.identity import google as google_signin, google_oidc as oidc

AUTH = "/api/v1/auth"
ME = "/api/v1/me"
CLIENT_ID = "123456789012-abc123def456.apps.googleusercontent.com"
GOOGLE = {"sub": "g-sub-1", "email": "Ali@Gmail.com", "email_verified": True, "name": "Ali G"}


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _configure(maker, *, secret: str | None = "s3cret", **kw) -> None:
    async with maker() as s:
        cfg = {
            "enabled": True,
            "client_id": CLIENT_ID,
            "admin_login": True,
            "store_login": True,
            "redirect_login": True,
            "client_secret_enc": integrations.merge_secret(None, secret) if secret else None,
            **kw,
        }
        await integrations.save(s, integrations.GOOGLE_KEY, cfg)
        await s.commit()


@pytest.fixture
def fake_google(monkeypatch):
    """Google's two network answers: the code exchange returns an opaque token; verifying it yields CLAIMS (+ the nonce of the flow)."""
    box = {"claims": dict(GOOGLE), "nonce": None, "exchanges": []}

    async def exchange(client_id, client_secret, code, redirect, verifier):
        box["exchanges"].append({"client_id": client_id, "secret": client_secret, "code": code, "redirect": redirect, "cv": verifier})
        return "fake.id.token"

    async def verify(id_token, client_id):
        assert id_token == "fake.id.token" and client_id == CLIENT_ID
        return {**box["claims"], "nonce": box["nonce"]}

    monkeypatch.setattr(oidc, "exchange_code", exchange)
    monkeypatch.setattr(google_signin, "verify_google_token", verify)
    return box


async def _handoff(c, user, main) -> str:
    bot, _ = create_access_token(user.id, False, store_id=main.id, channel="bot")
    r = await c.post(f"{ME}/web-handoff", json={}, headers=_bearer(bot))
    assert r.status_code == 200, r.text
    return r.json()["url"]


async def _start(c, fake, token: str | None = None):
    r = await c.get(f"{AUTH}/google/start", params={"h": token} if token else None)
    assert r.status_code == 303, r.text
    loc = r.headers["location"]
    if loc.startswith("https://accounts.google.com/"):
        q = parse_qs(urlparse(loc).query)
        fake["nonce"] = q["nonce"][0]
        return r, q
    return r, None


def _reason(r) -> str | None:
    return parse_qs(urlparse(r.headers["location"]).query).get("g", [None])[0]


def _set_cookies(r) -> str:
    return " | ".join(r.headers.get_list("set-cookie"))


# --- what the bot's button opens -----------------------------------------------------------------------------------------


async def test_handoff_url_goes_straight_to_google_when_the_redirect_flow_is_configured():
    async with api_client() as (c, maker, main):
        user = await add_user(maker, email="tg@example.com")
        await _configure(maker)
        r = await c.post(
            f"{ME}/web-handoff", json={}, headers=_bearer(create_access_token(user.id, False, store_id=main.id, channel="bot")[0])
        )
        body = r.json()
        assert body["google_flow"] is True and "/api/v1/auth/google/start?h=" in body["url"] and "#/auth/handoff" not in body["url"]


async def test_handoff_url_falls_back_to_the_direct_sign_in_without_a_client_secret():
    async with api_client() as (c, maker, main):
        user = await add_user(maker, email="tg@example.com")
        await _configure(maker, secret=None)
        r = await c.post(
            f"{ME}/web-handoff", json={}, headers=_bearer(create_access_token(user.id, False, store_id=main.id, channel="bot")[0])
        )
        body = r.json()
        assert body["google_flow"] is False and "/#/auth/handoff?t=" in body["url"] and "&n=" not in body["url"]


async def test_the_destination_field_is_gone_so_a_client_cannot_steer_the_url():
    async with api_client() as (c, maker, main):
        user = await add_user(maker, email="tg@example.com")
        await _configure(maker)
        bot = create_access_token(user.id, False, store_id=main.id, channel="bot")[0]
        r = await c.post(f"{ME}/web-handoff", json={"next": "https://evil.example"}, headers=_bearer(bot))
        assert r.status_code == 200 and "evil" not in r.json()["url"]


# --- start ---------------------------------------------------------------------------------------------------------------


async def test_start_redirects_to_the_account_chooser_with_pkce_state_and_nonce(fake_google):
    async with api_client() as (c, maker, main):
        await _configure(maker)
        user = await add_user(maker, email="tg@example.com")
        token = (await _handoff(c, user, main)).split("h=")[1]
        r, q = await _start(c, fake_google, token)
        assert q is not None
        assert q["client_id"] == [CLIENT_ID] and q["response_type"] == ["code"] and q["prompt"] == ["select_account"]
        assert q["code_challenge_method"] == ["S256"] and q["code_challenge"][0] and q["state"][0] and q["nonce"][0]
        assert q["redirect_uri"][0].endswith("/api/v1/auth/google/callback") and "openid" in q["scope"][0]
        cookie = _set_cookies(r)
        assert oidc.COOKIE in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie and f"Path={oidc.COOKIE_PATH}" in cookie
        assert "login_hint" not in q  # nothing linked yet


async def test_start_without_a_token_is_a_plain_google_sign_in(fake_google):
    async with api_client() as (c, maker, _main):
        await _configure(maker)
        r, q = await _start(c, fake_google)
        assert q is not None and r.headers["location"].startswith("https://accounts.google.com/o/oauth2/v2/auth?")


async def test_start_consumes_the_token_so_a_replayed_link_leaves_the_visitor_a_guest(fake_google):
    async with api_client() as (c, maker, main):
        await _configure(maker)
        user = await add_user(maker, email="tg@example.com")
        token = (await _handoff(c, user, main)).split("h=")[1]
        _, q = await _start(c, fake_google, token)
        assert q is not None
        again, q2 = await _start(c, fake_google, token)
        assert q2 is None and _reason(again) == "expired"


async def test_start_is_unavailable_until_the_admin_saved_a_client_secret(fake_google):
    async with api_client() as (c, maker, _main):
        await _configure(maker, secret=None)
        r, q = await _start(c, fake_google)
        assert q is None and _reason(r) == "unavailable"


# --- callback ------------------------------------------------------------------------------------------------------------


async def _callback(c, q, **over):
    params = {"code": "auth-code", "state": q["state"][0], **over}
    return await c.get(f"{AUTH}/google/callback", params={k: v for k, v in params.items() if v is not None})


async def test_a_new_google_account_asks_for_one_confirmation_naming_both_accounts_then_signs_in(fake_google):
    async with api_client() as (c, maker, main):
        await _configure(maker)
        user = await add_user(maker, email="tg@example.com")
        token = (await _handoff(c, user, main)).split("h=")[1]
        _, q = await _start(c, fake_google, token)
        cb = await _callback(c, q)
        assert cb.status_code == 303 and cb.headers["location"].endswith("/#/auth/google-confirm")
        assert "melorin_refresh" not in _set_cookies(cb)  # no session yet: Google proved itself, the customer has not confirmed
        # the code exchange carried the PKCE verifier and the client secret, and went to this site's redirect URI
        ex = fake_google["exchanges"][0]
        assert ex["secret"] == "s3cret" and ex["cv"] and ex["redirect"].endswith("/api/v1/auth/google/callback")

        pending = await c.get(f"{AUTH}/google/pending")
        assert pending.status_code == 200
        assert pending.json()["google"] == {"email": "ali@gmail.com", "name": "Ali G"}
        assert pending.json()["telegram"]["name"] == "tg"

        done = await c.post(f"{AUTH}/google/confirm")
        assert done.status_code == 200, done.text
        assert done.json()["channel"] == "site" and done.json()["access_token"]
        assert "melorin_refresh" in _set_cookies(done)
        async with maker() as s:
            ident = await s.scalar(select(Identity).where(Identity.provider == "google", Identity.subject == "g-sub-1"))
        assert ident is not None and ident.user_id == user.id
        assert (await c.post(f"{AUTH}/google/confirm")).status_code == 410  # the confirmation is spent


async def test_cancelling_the_confirmation_links_nothing(fake_google):
    async with api_client() as (c, maker, main):
        await _configure(maker)
        user = await add_user(maker, email="tg@example.com")
        _, q = await _start(c, fake_google, (await _handoff(c, user, main)).split("h=")[1])
        await _callback(c, q)
        assert (await c.post(f"{AUTH}/google/cancel")).status_code == 200
        assert (await c.post(f"{AUTH}/google/confirm")).status_code == 410
        async with maker() as s:
            assert await s.scalar(select(Identity).where(Identity.provider == "google")) is None


async def test_an_already_linked_google_account_goes_straight_to_the_dashboard(fake_google):
    async with api_client() as (c, maker, main):
        await _configure(maker)
        user = await add_user(maker, email="tg@example.com")
        async with maker() as s:
            s.add(Identity(user_id=user.id, provider="google", subject="g-sub-1", data={"email": "ali@gmail.com"}))
            await s.commit()
        _, q = await _start(c, fake_google, (await _handoff(c, user, main)).split("h=")[1])
        assert q["login_hint"] == ["ali@gmail.com"]  # Google pre-selects the account that was linked
        cb = await _callback(c, q)
        assert cb.status_code == 303 and cb.headers["location"].endswith("/#/dashboard") and _reason(cb) is None
        assert "melorin_refresh" in _set_cookies(cb)


async def test_a_google_account_of_someone_else_is_reported_for_review_and_opens_no_session(fake_google):
    async with api_client() as (c, maker, main):
        await _configure(maker)
        user = await add_user(maker, email="tg@example.com")
        owner = await add_user(maker, email="owner@example.com")
        async with maker() as s:
            s.add(Identity(user_id=owner.id, provider="google", subject="g-sub-1", data={"email": "ali@gmail.com"}))
            await s.commit()
        _, q = await _start(c, fake_google, (await _handoff(c, user, main)).split("h=")[1])
        cb = await _callback(c, q)
        assert _reason(cb) == "review" and "melorin_refresh" not in _set_cookies(cb)
        async with maker() as s:
            review = await s.scalar(select(IdentityLinkReview))
        assert review is not None and review.provider == "google" and review.source_user_id == user.id


async def test_a_plain_google_sign_in_creates_the_account_and_opens_the_session(fake_google):
    async with api_client() as (c, maker, _main):
        await _configure(maker)
        _, q = await _start(c, fake_google)
        cb = await _callback(c, q)
        assert cb.headers["location"].endswith("/#/dashboard") and "melorin_refresh" in _set_cookies(cb)
        async with maker() as s:
            ident = await s.scalar(select(Identity).where(Identity.provider == "google", Identity.subject == "g-sub-1"))
        assert ident is not None


# --- what must never open an account -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("over", "reason"),
    [({"state": "forged"}, "failed"), ({"error": "access_denied", "code": None}, "denied"), ({"code": None}, "failed")],
)
async def test_a_forged_state_a_refusal_or_a_missing_code_leave_the_visitor_a_guest(fake_google, over, reason):
    async with api_client() as (c, maker, main):
        await _configure(maker)
        user = await add_user(maker, email="tg@example.com")
        _, q = await _start(c, fake_google, (await _handoff(c, user, main)).split("h=")[1])
        cb = await _callback(c, q, **over)
        assert _reason(cb) == reason and "melorin_refresh" not in _set_cookies(cb)


async def test_a_callback_without_this_browsers_flow_cookie_is_refused(fake_google):
    async with api_client() as (c, maker, _main):
        await _configure(maker)
        r = await c.get(f"{AUTH}/google/callback", params={"code": "x", "state": "y"})
        assert r.status_code == 303 and _reason(r) == "session_expired"


async def test_a_token_google_did_not_issue_for_this_request_is_refused(fake_google):
    async with api_client() as (c, maker, main):
        await _configure(maker)
        user = await add_user(maker, email="tg@example.com")
        _, q = await _start(c, fake_google, (await _handoff(c, user, main)).split("h=")[1])
        fake_google["nonce"] = "someone-elses-nonce"  # a token minted for another flow
        cb = await _callback(c, q)
        assert _reason(cb) == "failed" and "melorin_refresh" not in _set_cookies(cb)


async def test_the_flow_cookie_cannot_be_used_as_a_confirmation(fake_google):
    async with api_client() as (c, maker, main):
        await _configure(maker)
        user = await add_user(maker, email="tg@example.com")
        r, _ = await _start(c, fake_google, (await _handoff(c, user, main)).split("h=")[1])
        flow = r.cookies.get(oidc.COOKIE)
        c.cookies.set(oidc.CONFIRM_COOKIE, flow, path=oidc.COOKIE_PATH)
        assert (await c.post(f"{AUTH}/google/confirm")).status_code == 410  # different token type: never accepted


async def test_a_super_admin_never_gets_a_storefront_session_from_a_plain_google_sign_in(fake_google):
    async with api_client() as (c, maker, _main):
        await _configure(maker)
        admin = await add_user(maker, email="boss@example.com", admin=True)
        async with maker() as s:
            s.add(Identity(user_id=admin.id, provider="google", subject="g-sub-1", data={"email": "ali@gmail.com"}))
            await s.commit()
        _, q = await _start(c, fake_google)
        cb = await _callback(c, q)
        assert _reason(cb) == "admin_use_panel" and "melorin_refresh" not in _set_cookies(cb)
