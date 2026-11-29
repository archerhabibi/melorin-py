"""Sign in with Google: Client ID settings and a connectivity test."""

import logging

import httpx
from fastapi import APIRouter
from sqlalchemy import select

from melorin.core import integrations
from melorin.core.config import get_settings
from melorin.core.urls import origin as _origin
from melorin.core.deps import AdminUser, Session
from melorin.kernel.models.stores import Store
from melorin.core.errors import AppError
from melorin.modules.admin.integrations._audit import record_integration
from melorin.modules.admin.integrations.schemas import GoogleIn
from melorin.modules.identity import google_oidc
from melorin.core.http import outbound_client

log = logging.getLogger(__name__)
router = APIRouter(prefix="/integrations", tags=["admin-integrations"])


async def google_public(session: Session, cfg: dict) -> dict:
    s = get_settings()
    origins = list(dict.fromkeys(o for u in [s.store_web_url, s.public_api_url, *s.cors_origins] if (o := _origin(u))))
    # "Authorized redirect URIs" to paste into Google Cloud Console: one per storefront origin (the main store and every active
    # reseller domain), because Google returns the browser to the exact host it started on.
    domains = (
        await session.scalars(select(Store.domain).where(Store.kind == "reseller", Store.status == "active", Store.domain.is_not(None)))
    ).all()
    main = await session.scalar(select(Store).where(Store.kind == "main"))
    shop_origins = list(dict.fromkeys([google_oidc.callback_origin(main), *(f"https://{d.strip().lower()}" for d in domains if d)]))
    return {
        "enabled": bool(cfg["enabled"]),
        "client_id": cfg["client_id"],
        "admin_login": bool(cfg["admin_login"]),
        "store_login": bool(cfg["store_login"]),
        "redirect_login": bool(cfg.get("redirect_login")),
        "client_secret_set": bool(cfg.get("client_secret_enc")),
        "source": cfg["source"],
        "suggested_origins": origins,
        "redirect_uris": [google_oidc.redirect_uri(o) for o in shop_origins],
    }


@router.put("/google")
async def update_google(body: GoogleIn, admin: AdminUser, session: Session):
    client_id = body.client_id.strip()
    if client_id and not integrations.GOOGLE_CLIENT_ID_RE.match(client_id):
        raise AppError(
            "GOOGLE_CLIENT_ID_INVALID", "فرمت Client ID درست نیست؛ باید مانند 123456789-abc.apps.googleusercontent.com باشد.", 400
        )
    if body.enabled and not client_id:
        raise AppError("GOOGLE_CONFIG_INCOMPLETE", "برای فعال‌سازی، Client ID الزامی است.", 400)
    if body.enabled and not (body.admin_login or body.store_login):
        raise AppError("GOOGLE_NO_SURFACE", "حداقل یکی از ورود ادمین یا ورود مشتریان باید فعال باشد.", 400)
    cur = await integrations.get_google(session)
    secret = integrations.merge_secret(cur.get("client_secret_enc"), body.client_secret.strip() if body.client_secret is not None else None)
    if body.enabled and body.redirect_login and body.store_login and not secret:
        # Not an error: the one-tap button keeps working; the bot's account button just cannot open Google's account page yet.
        log.info("google redirect login saved without a client secret")
    new = {
        "enabled": body.enabled,
        "client_id": client_id,
        "admin_login": body.admin_login,
        "store_login": body.store_login,
        "redirect_login": body.redirect_login,
        "client_secret_enc": secret,
    }
    await integrations.save(session, integrations.GOOGLE_KEY, new)
    record_integration(
        session,
        admin,
        "google.updated",
        "google",
        {k: v for k, v in new.items() if k != "client_secret_enc"} | {"client_secret_set": bool(secret)},
    )
    await session.commit()
    return await google_public(session, {**new, "source": "panel"})


@router.post("/google/test")
async def test_google(admin: AdminUser, session: Session):
    """Checks the saved Client ID format and that this server can fetch Google's public signing keys (egress/DNS/firewall)."""
    cfg = await integrations.get_google(session)
    ok, error = False, None
    if not cfg["client_id"]:
        error = "ابتدا Client ID را ذخیره کنید."
    elif not integrations.GOOGLE_CLIENT_ID_RE.match(cfg["client_id"]):
        error = "فرمت Client ID نامعتبر است."
    else:
        try:
            async with outbound_client("admin_google_check", timeout=10) as c:
                r = await c.get("https://www.googleapis.com/oauth2/v3/certs")
            # These are the public keys the server verifies Google ID tokens with: reachable + well-formed is all we test.
            ok = r.status_code == 200 and bool(r.json().get("keys"))
            error = None if ok else f"پاسخ غیرمنتظره از Google: HTTP {r.status_code}"
        except (httpx.HTTPError, ValueError) as exc:
            error = f"سرور به Google وصل نشد ({type(exc).__name__}). دسترسی خروجی HTTPS به www.googleapis.com را بررسی کنید."
    record_integration(session, admin, "google.tested", "google", {"ok": ok})
    await session.commit()
    return {"ok": ok, "error": error}
