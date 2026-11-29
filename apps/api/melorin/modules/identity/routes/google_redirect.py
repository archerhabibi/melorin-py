"""/auth/google/start|callback|pending|confirm|cancel: Sign in with Google by redirect (the "Choose an account" page).

``start`` and ``callback`` are top-level browser navigations, so every outcome - success or failure - ends in a redirect back to the
storefront (``/#/dashboard``, ``/#/auth/google-confirm`` or ``/?g=<reason>``) instead of a JSON page. A failure always leaves the
visitor a guest: the shop without an account.

Two ways in, one callback:

* from the bot: ``start?h=<single-use hand-off token>``. The token proves WHICH Telegram account is asking; Google proves who owns the
  Google account. Both must hold before the site opens that account. A Google account that is not linked yet needs ONE confirmation
  tap on the site that names both accounts (``pending`` / ``confirm``), so a link someone else forwarded cannot attach a stranger's
  Google account silently. An already-linked Google account goes straight in. A Google account that belongs to another person is never
  merged: it opens an identity-link review (the admin panel's «هویت» tab).
* straight from the site (no token): plain Google sign-in with the same rules as the one-tap button.
"""

import logging
import uuid
from urllib.parse import urlencode

from fastapi import Depends, Request, Response
from fastapi.responses import RedirectResponse

from melorin.core import audit, channel, flags, integrations
from melorin.core.config import get_settings
from melorin.core.deps import Session
from melorin.core.errors import AppError
from melorin.core.ratelimit import RateLimit
from melorin.core.security import safe_equal
from melorin.domain import admin_access
from melorin.kernel.models.identity import User
from melorin.kernel.models.stores import Store
from melorin.modules.identity import google as google_signin, google_oidc as oidc, service
from melorin.modules.identity.routes._common import _after_signup, _set_refresh_cookie
from melorin.modules.identity.routes.sign_in import auth
from melorin.modules.identity.schemas import TokenPair

log = logging.getLogger(__name__)
NO_STORE = {"Cache-Control": "no-store"}


def _set_cookie(resp: Response, name: str, value: str, max_age: int) -> None:
    resp.set_cookie(name, value, max_age=max_age, httponly=True, secure=not get_settings().is_dev, samesite="lax", path=oidc.COOKIE_PATH)


def _back(origin: str, reason: str | None = None, *, to: str = "/#/dashboard", keep: tuple[str, ...] = ()) -> RedirectResponse:
    """303 to the storefront and clear the one-shot flow cookie (and the confirmation cookie unless it is ``keep``-ed)."""
    target = f"{origin}{to}" if reason is None else f"{origin}/?{urlencode({'g': reason})}"
    resp = RedirectResponse(target, status_code=303, headers=NO_STORE)
    for name in (oidc.COOKIE, oidc.CONFIRM_COOKIE):
        if name not in keep:
            resp.delete_cookie(name, path=oidc.COOKIE_PATH)
    return resp


def _google_hint(user: User) -> str | None:
    """E-mail of the Google account this customer already linked (Google pre-selects it); None when none or unknown."""
    for ident in user.identities:
        if ident.provider == "google" and ident.status == "active":
            email = (ident.data or {}).get("email")
            return str(email) if email else None
    return None


def _telegram_label(user: User) -> dict:
    username = next(((i.data or {}).get("username") for i in user.identities if i.provider == "telegram"), None)
    return {"name": user.display_name or "", "username": username or ""}


async def _active_store(session, request: Request, hint: uuid.UUID | None) -> tuple[Store, str]:
    site = await channel.site_channel(session, request, hint=hint)  # the Host decides; ``store_id`` can only agree
    store = await session.get(Store, site.store_id)
    if store is None or store.status != "active":
        raise AppError("CHANNEL_DISABLED", "فروشگاه فعال نیست.", 403)
    return store, oidc.callback_origin(store)


@auth.get("/google/start", dependencies=[Depends(RateLimit("gstart", 20, 60))])
async def google_start(session: Session, request: Request, h: str | None = None, store_id: uuid.UUID | None = None):
    cfg = await integrations.get_google(session)
    fallback = oidc.callback_origin(None)
    if not integrations.google_redirect_ready(cfg):
        return _back(fallback, "unavailable")
    try:
        store, origin = await _active_store(session, request, store_id)
    except AppError:
        return _back(fallback, "unavailable")
    if not get_settings().is_dev and (request.headers.get("host") or "").lower() != origin.split("://", 1)[1]:
        return _back(fallback, "origin_mismatch")  # the state cookie would be set on one host and Google would return to another
    uid, hint = "", None
    if h:
        try:
            site = await channel.site_channel(session, request, hint=store.id)
            user = await service.redeem_web_handoff(session, h, site)  # single use: consumed here, the cookie carries the proof on
        except AppError:
            return _back(origin, "expired")
        await session.commit()
        if user.is_super_admin and not admin_access.may_shop_as_customer(store.kind):
            return _back(origin, "admin_use_panel")
        uid, hint = str(user.id), _google_hint(user)
    url, sealed = oidc.new_flow(cfg["client_id"], store.id, origin, user_id=uid, login_hint=hint)
    resp = RedirectResponse(url, status_code=303, headers=NO_STORE)
    _set_cookie(resp, oidc.COOKIE, sealed, oidc.FLOW_TTL_SECONDS)
    resp.delete_cookie(oidc.CONFIRM_COOKIE, path=oidc.COOKIE_PATH)  # a new attempt replaces any unconfirmed one
    return resp


@auth.get("/google/callback", dependencies=[Depends(RateLimit("gcallback", 30, 60))])
async def google_callback(session: Session, request: Request, code: str | None = None, state: str | None = None, error: str | None = None):
    flow = oidc.unseal_flow(request.cookies.get(oidc.COOKIE))
    if flow is None:
        return _back(oidc.callback_origin(None), "session_expired")
    origin = flow["org"]
    if error or not code or not state:
        return _back(origin, "denied" if error == "access_denied" else "failed")
    if not safe_equal(state, flow["state"]):
        audit.security_event(session, "g_oidc_state_mismatch", None, {})
        await session.commit()
        return _back(origin, "failed")
    cfg = await integrations.get_google(session)
    store = await session.get(Store, uuid.UUID(flow["sid"]))
    if not integrations.google_redirect_ready(cfg) or store is None or store.status != "active":
        return _back(origin, "unavailable")
    try:
        g = await oidc.claims_from_code(cfg["client_id"], integrations.google_client_secret(cfg), code, flow)
    except AppError as exc:
        audit.security_event(session, "g_oidc_rejected", None, {"code": exc.code, **(exc.details or {})})
        await session.commit()
        reason = {
            "GOOGLE_OIDC_UNREACHABLE": "unreachable",
            "GOOGLE_UNREACHABLE": "unreachable",
            "GOOGLE_OIDC_CLIENT_REJECTED": "unavailable",
        }
        return _back(origin, reason.get(exc.code, "failed"))
    try:
        site = await channel.site_channel(session, request, hint=store.id)  # the callback lands on the store's own host
    except AppError:
        return _back(origin, "origin_mismatch")
    if flow.get("uid"):
        return await _finish_handoff(session, request, flow, g, site, store, origin)
    return await _finish_plain(session, request, g, site, store, origin)


async def _issue(session, request: Request, user: User, site, store: Store, origin: str, *, audit_event: str) -> RedirectResponse:
    pair = await service.issue_tokens(session, user, site, ua=request.headers.get("user-agent"))
    audit.record(session, audit_event, actor_id=user.id, entity_type="user", entity_id=user.id, store_id=store.id)
    await session.commit()
    resp = _back(origin)
    _set_refresh_cookie(resp, pair)
    return resp


async def _finish_handoff(session, request: Request, flow: dict, g: dict, site, store: Store, origin: str) -> RedirectResponse:
    """The bot said WHO (hand-off), Google proved the Google account: open that Telegram customer's account on the site."""
    user = await session.get(User, uuid.UUID(flow["uid"]))
    if user is None or not user.is_active:
        return _back(origin, "account_disabled")
    cfg = await integrations.get_google(session)
    if not cfg["store_login"]:
        return _back(origin, "unavailable")
    where = await google_signin.google_link_state(session, user, g)
    if where == "free":  # first link of this Google account: one tap on the site, naming both accounts
        email_ok = str(g.get("email_verified")).lower() == "true"
        sealed = oidc.seal_confirm(
            uid=str(user.id),
            sid=str(store.id),
            org=origin,
            sub=g["sub"],
            email=(g.get("email") or "").lower(),
            ev=email_ok,
            name=g.get("name") or "",
        )
        resp = _back(origin, None, to="/#/auth/google-confirm", keep=(oidc.CONFIRM_COOKIE,))  # also drops the spent flow cookie
        _set_cookie(resp, oidc.CONFIRM_COOKIE, sealed, oidc.CONFIRM_TTL_SECONDS)
        return resp
    try:
        await google_signin.link_google_claims(session, user, g)  # "linked": a no-op that confirms it; "taken": opens the review
    except AppError as exc:
        if exc.code == "IDENTITY_LINK_REVIEW":
            return _back(origin, "review")  # recorded for the admin panel (identity tab); the visitor stays a guest
        if exc.code == "IDENTITY_MERGED":
            return _back(origin, "merged")
        audit.security_event(session, "g_oidc_link_failed", user.id, {"code": exc.code})
        await session.commit()
        return _back(origin, "failed")
    return await _issue(session, request, user, site, store, origin, audit_event="google_redirect_login.handoff")


async def _finish_plain(session, request: Request, g: dict, site, store: Store, origin: str) -> RedirectResponse:
    """No hand-off: plain Google sign-in with the one-tap button's rules."""
    cfg = await integrations.get_google(session)
    if not cfg["store_login"]:
        return _back(origin, "unavailable")
    try:
        user, created = await google_signin.login_with_google_claims(session, g)
        if created:
            await flags.ensure_enabled(session, "registration")
    except AppError:
        await session.rollback()
        return _back(origin, "registration_closed")
    if not user.is_active:
        return _back(origin, "account_disabled")
    if user.is_super_admin:  # admins never get a storefront session from here (same rule as the Telegram redirect flow)
        audit.security_event(session, "g_oidc_admin_refused", user.id, {})
        await session.commit()
        return _back(origin, "admin_use_panel")
    await _after_signup(session, user, created, site.store_id, None)
    return await _issue(session, request, user, site, store, origin, audit_event="google_redirect_login.approved")


# ---------------- confirmation of a first link ----------------
def _pending(request: Request) -> dict:
    data = oidc.unseal_confirm(request.cookies.get(oidc.CONFIRM_COOKIE))
    if data is None:
        raise AppError("GOOGLE_CONFIRM_EXPIRED", "زمان تأیید به پایان رسیده است؛ دوباره از ربات تلگرام وارد شوید.", 410)
    return data


@auth.get("/google/pending")
async def google_pending(session: Session, request: Request, response: Response):
    """What the confirmation page shows: the Google account that signed in and the Telegram account it would be linked to."""
    response.headers.update(NO_STORE)
    data = _pending(request)
    user = await session.get(User, uuid.UUID(data["uid"]))
    if user is None or not user.is_active:
        raise AppError("GOOGLE_CONFIRM_EXPIRED", "زمان تأیید به پایان رسیده است؛ دوباره از ربات تلگرام وارد شوید.", 410)
    return {"google": {"email": data["email"], "name": data["name"]}, "telegram": _telegram_label(user)}


@auth.post("/google/confirm", response_model=TokenPair)
async def google_confirm(session: Session, request: Request, response: Response):
    """The customer confirmed the link: attach that Google account to the Telegram account and open the session."""
    data = _pending(request)
    site = await channel.site_channel(session, request, hint=uuid.UUID(data["sid"]))
    user = await session.get(User, uuid.UUID(data["uid"]))
    if user is None or not user.is_active:
        raise AppError("GOOGLE_CONFIRM_EXPIRED", "زمان تأیید به پایان رسیده است؛ دوباره از ربات تلگرام وارد شوید.", 410)
    g = {"sub": data["sub"], "email": data["email"], "email_verified": data["ev"], "name": data["name"]}
    await google_signin.link_google_claims(session, user, g)  # a race may have taken it meanwhile: the 409 review answer reaches the page
    pair = await service.issue_tokens(session, user, site, ua=request.headers.get("user-agent"))
    audit.record(
        session, "google_redirect_login.confirmed", actor_id=user.id, entity_type="user", entity_id=user.id, store_id=site.store_id
    )
    await session.commit()
    _set_refresh_cookie(response, pair)
    response.delete_cookie(oidc.CONFIRM_COOKIE, path=oidc.COOKIE_PATH)
    return pair


@auth.post("/google/cancel")
async def google_cancel(response: Response):
    """ "No, this is not my account": drop the pending link; the visitor stays a guest."""
    response.delete_cookie(oidc.CONFIRM_COOKIE, path=oidc.COOKIE_PATH)
    return {"ok": True}
