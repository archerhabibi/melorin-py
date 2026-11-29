"""Sign in with Google by redirect: the real "Choose an account" page (OAuth 2.0 authorization code + PKCE).

Used by the bot's single «🌐 حساب من در سایت» button. The Telegram user taps it, the browser opens and goes STRAIGHT to Google's
account chooser; only a proven Google sign-in opens the account on the site, otherwise the visitor stays a guest.

1. ``GET /auth/google/start``     builds the authorize URL. ``state``, ``nonce``, the PKCE verifier and (when the visit comes from the
   bot) the id of the Telegram account its hand-off token proved travel in a short-lived, signed, HttpOnly cookie that only this
   browser holds (the token itself is single-use and consumed at ``start``);
2. Google redirects the browser to ``/auth/google/callback?code=...&state=...``;
3. the server swaps the code for an ``id_token`` (Client ID + Client Secret + PKCE verifier), verifies it exactly like the
   one-tap flow does (signature, issuer, audience, expiry) and checks that Google echoed OUR nonce;
4. the verified claims are handed to the same link / login rules as the one-tap flow (``identity.google``), so a Google
   account maps to one customer whichever way it signed in.

Same shape as ``channels.telegram.oidc``; the helpers are duplicated on purpose (``channels`` sits above ``modules`` in the import
layers, so identity must not import from it).
"""

import base64
import hashlib
import hmac
import secrets
import time
import uuid
from urllib.parse import urlencode

import httpx
import jwt

from melorin.core.config import get_settings
from melorin.core.errors import AppError
from melorin.core.http import outbound_client
from melorin.core.security import safe_equal
from melorin.core.urls import origin as _origin
from melorin.kernel.models.stores import Store
from melorin.modules.identity import google as google_signin

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPE = "openid email profile"
COOKIE = "mlr_g_oidc"  # the flow (state / nonce / PKCE) of one attempt
CONFIRM_COOKIE = "mlr_g_confirm"  # a proven Google account waiting for the customer's one-tap confirmation
COOKIE_PATH = "/api/v1/auth/google"
CALLBACK_PATH = "/api/v1/auth/google/callback"
FLOW_TTL_SECONDS = 600
CONFIRM_TTL_SECONDS = 300
HTTP_TIMEOUT = 10.0
_FLOW_TYP = "g_oidc_flow"
_CONFIRM_TYP = "g_oidc_confirm"


def callback_origin(store: Store | None) -> str:
    """Origin the customer is browsing (and Google redirects back to): the reseller's own domain or the main store."""
    if store is not None and store.kind == "reseller" and store.domain:
        return f"https://{store.domain.strip().lower()}"
    return _origin(get_settings().store_web_url) or "http://localhost:3000"


def redirect_uri(origin: str) -> str:
    return f"{origin}{CALLBACK_PATH}"


# ---------------- signed cookies ----------------
def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def _key() -> bytes:
    """Own HMAC key derived from the app secret: these cookies can never validate as any other token signed with ``jwt_secret``."""
    return hmac.new(get_settings().jwt_secret.encode(), b"melorin:google-oidc:v1", hashlib.sha256).digest()


def seal(typ: str, ttl: int, **claims) -> str:
    return jwt.encode({**claims, "typ": typ, "exp": int(time.time()) + ttl}, _key(), algorithm="HS256")


def unseal(token: str | None, typ: str) -> dict | None:
    if not token:
        return None
    try:
        data = jwt.decode(token, _key(), algorithms=["HS256"], options={"require": ["exp"]})
    except jwt.PyJWTError:
        return None
    return data if data.get("typ") == typ else None


def seal_flow(**claims) -> str:
    return seal(_FLOW_TYP, FLOW_TTL_SECONDS, **claims)


def unseal_flow(token: str | None) -> dict | None:
    return unseal(token, _FLOW_TYP)


def seal_confirm(**claims) -> str:
    return seal(_CONFIRM_TYP, CONFIRM_TTL_SECONDS, **claims)


def unseal_confirm(token: str | None) -> dict | None:
    return unseal(token, _CONFIRM_TYP)


# ---------------- the flow ----------------
def authorize_url(client_id: str, redirect: str, state: str, challenge: str, nonce: str, login_hint: str | None = None) -> str:
    params = {
        "client_id": client_id,
        "redirect_uri": redirect,
        "response_type": "code",
        "scope": SCOPE,
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",  # always the "Choose an account" page, even when only one Google account is signed in
    }
    if login_hint:
        params["login_hint"] = login_hint  # an account the customer already linked: Google pre-selects it
    return f"{AUTH_URL}?{urlencode(params)}"


def new_flow(client_id: str, store_id: uuid.UUID, origin: str, *, user_id: str = "", login_hint: str | None = None) -> tuple[str, str]:
    """Returns ``(authorize_url, sealed_cookie)`` for a fresh attempt. ``user_id`` is the account a bot hand-off proved ("" = none)."""
    state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    verifier, challenge = pkce_pair()
    ru = redirect_uri(origin)
    cookie = seal_flow(state=state, nonce=nonce, cv=verifier, sid=str(store_id), org=origin, ru=ru, uid=user_id)
    return authorize_url(client_id, ru, state, challenge, nonce, login_hint), cookie


def _oauth_error(r: httpx.Response) -> str:
    """The RFC 6749 ``error`` code of a failed token call (a short ASCII token, safe to log); empty when absent."""
    try:
        err = (r.json() or {}).get("error")
    except ValueError:
        return ""
    return err[:40] if isinstance(err, str) and err.replace("_", "").isalnum() else ""


async def exchange_code(client_id: str, client_secret: str, code: str, redirect: str, verifier: str) -> str:
    """Server-to-server code exchange; returns the raw ``id_token``."""
    try:
        async with outbound_client("google_oidc", timeout=HTTP_TIMEOUT) as c:
            r = await c.post(
                TOKEN_URL,
                headers={"Accept": "application/json"},
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": redirect,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "code_verifier": verifier,
                },
            )
    except httpx.HTTPError as exc:
        raise AppError("GOOGLE_OIDC_UNREACHABLE", "اتصال به سرور ورود Google برقرار نشد.", 502) from exc
    if r.status_code >= 500:
        raise AppError("GOOGLE_OIDC_UNREACHABLE", "سرور ورود Google موقتاً در دسترس نیست.", 502)
    if r.status_code != 200:
        err = _oauth_error(r)
        if err in ("invalid_client", "unauthorized_client"):
            # Wrong / rotated Client Secret: an admin problem, not the customer's. Surfaced in the security events.
            raise AppError("GOOGLE_OIDC_CLIENT_REJECTED", "Google، Client ID/Secret را نپذیرفت.", 502, {"google_error": err})
        raise AppError("GOOGLE_OIDC_EXCHANGE_FAILED", "Google کد ورود را نپذیرفت.", 401, {"google_error": err})
    try:
        token = (r.json() or {}).get("id_token")
    except ValueError:
        token = None
    if not isinstance(token, str) or not token:
        raise AppError("GOOGLE_OIDC_EXCHANGE_FAILED", "پاسخ Google شامل id_token نبود.", 401)
    return token


async def claims_from_code(client_id: str, client_secret: str, code: str, flow: dict) -> dict:
    """Code -> verified ID-token claims, bound to this browser's flow (PKCE verifier + the nonce Google must echo)."""
    id_token = await exchange_code(client_id, client_secret, code, flow["ru"], flow["cv"])
    claims = await google_signin.verify_google_token(id_token, client_id)
    if not safe_equal(str(claims.get("nonce") or ""), str(flow["nonce"])):
        raise AppError("GOOGLE_NONCE_INVALID", "توکن Google برای این درخواست صادر نشده است.", 401)
    return claims
