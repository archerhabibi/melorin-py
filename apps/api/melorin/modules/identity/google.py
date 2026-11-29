"""Sign in with Google (Google Identity Services): local ID-token verification, account linking and login.

Split out of ``identity/service.py`` in Phase 3.11 (behaviour unchanged). Tests patch the names in *this* module.
"""

from melorin.core.security import safe_equal
import uuid
import logging
import re
import time

import httpx
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from melorin.core import audit, integrations
from melorin.core.db import utcnow
from melorin.core.errors import AppError
from melorin.kernel.models.identity import Identity, IdentityLinkReview, User
from melorin.modules.identity import auto_link
from melorin.modules.identity.lookup import email_taken as _email_taken
from melorin.domain.account_linking import Evidence
from melorin.modules.identity.account_linking import linking, persons
from melorin.modules.identity.lookup import find_identity
from melorin.core.http import outbound_client

log = logging.getLogger(__name__)

# Sign in with Google (Google Identity Services). The browser hands us a signed ID token (a JWT). Following Google's
# guidance we verify it locally against Google's published public keys instead of the debugging-only /tokeninfo
# endpoint: signature (RS256), issuer, audience (= our Client ID), expiry and - because the page binds every sign-in
# to a nonce cookie - the nonce claim, which stops a stolen/replayed token from being accepted.
GOOGLE_CERTS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")
GOOGLE_CLOCK_SKEW = 30  # seconds of leeway for exp/iat
_GOOGLE_KEYS_MIN_TTL, _GOOGLE_KEYS_MAX_TTL, _GOOGLE_KEYS_MISS_COOLDOWN = 300, 86400, 60
_google_keys: dict = {"keys": {}, "expires": 0.0, "fetched": 0.0}


def _google_invalid() -> AppError:
    return AppError("GOOGLE_INVALID", "توکن Google نامعتبر است.", 401)


async def _load_google_keys(force: bool = False) -> dict:
    """Google's signing keys by ``kid``, cached for as long as Google's Cache-Control allows (clamped)."""
    now = time.time()
    if not force and _google_keys["keys"] and now < _google_keys["expires"]:
        return _google_keys["keys"]
    if force and now - _google_keys["fetched"] < _GOOGLE_KEYS_MISS_COOLDOWN and _google_keys["keys"]:
        return _google_keys["keys"]  # unknown kid: do not let a forged header make us hammer Google
    try:
        async with outbound_client("google_signin", timeout=10) as c:
            r = await c.get(GOOGLE_CERTS_URL)
        r.raise_for_status()
        jwks = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("google certs fetch failed: %s", type(exc).__name__)
        if _google_keys["keys"]:
            return _google_keys["keys"]  # keep verifying with the last known keys while Google is unreachable
        raise AppError("GOOGLE_UNREACHABLE", "اتصال سرور به Google برقرار نشد؛ کمی بعد دوباره تلاش کنید.", 503) from exc
    keys = {}
    for jwk in jwks.get("keys", []):
        if jwk.get("kid") and jwk.get("kty") == "RSA":
            keys[jwk["kid"]] = jwt.PyJWK(jwk, algorithm="RS256").key
    if not keys:
        raise AppError("GOOGLE_UNREACHABLE", "پاسخ کلیدهای Google نامعتبر بود.", 503)
    m = re.search(r"max-age=(\d+)", r.headers.get("cache-control", ""))
    ttl = min(max(int(m.group(1)) if m else 3600, _GOOGLE_KEYS_MIN_TTL), _GOOGLE_KEYS_MAX_TTL)
    _google_keys.update(keys=keys, expires=now + ttl, fetched=now)
    return keys


async def verify_google_token(id_token: str, client_id: str) -> dict:
    """Verify a Google ID token and return its claims. Raises GOOGLE_INVALID for any token we must not trust."""
    if not client_id:
        raise AppError("GOOGLE_DISABLED", "ورود با Google پیکربندی نشده است.", 400)
    try:
        header = jwt.get_unverified_header(id_token)
    except jwt.PyJWTError as exc:
        raise _google_invalid() from exc
    kid = header.get("kid")
    if header.get("alg") != "RS256" or not kid:
        raise _google_invalid()
    keys = await _load_google_keys()
    if kid not in keys:
        keys = await _load_google_keys(force=True)  # Google rotates keys; refresh once for an unknown kid
    if kid not in keys:
        raise _google_invalid()
    try:
        claims = jwt.decode(
            id_token,
            keys[kid],
            algorithms=["RS256"],
            audience=client_id,
            issuer=list(GOOGLE_ISSUERS),
            leeway=GOOGLE_CLOCK_SKEW,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )
    except jwt.PyJWTError as exc:
        raise _google_invalid() from exc
    return claims


async def google_claims(session: AsyncSession, id_token: str, nonce: str | None) -> dict:
    """Verified claims of a Google ID token that is bound to this browser's nonce cookie (see GET /auth/google/nonce)."""
    cfg = await integrations.get_google(session)
    if not integrations.google_ready(cfg):
        raise AppError("GOOGLE_DISABLED", "ورود با Google فعال نیست.", 400)
    g = await verify_google_token(id_token, cfg["client_id"])
    if not nonce or not safe_equal(str(g.get("nonce") or ""), nonce):
        raise AppError("GOOGLE_NONCE_INVALID", "نشست ورود با Google منقضی شده است؛ دوباره تلاش کنید.", 401)
    return g


async def link_google(session: AsyncSession, user: User, id_token: str, nonce: str | None = None) -> str:
    """Attach a Google account to the signed-in user (e.g. an account created from Telegram), so both logins open the
    same account. A Google account that already belongs to another user is never merged: it is reported for review."""
    return await link_google_claims(session, user, await google_claims(session, id_token, nonce))


async def link_google_claims(session: AsyncSession, user: User, g: dict) -> str:
    """Same as :func:`link_google` for claims that were ALREADY verified (one-tap ID token, or the redirect flow's code exchange)."""
    sub, email = g["sub"], (g.get("email") or "").lower() or None
    ident = await find_identity(session, "google", sub)
    if ident and ident.user_id == user.id:
        return "already"
    if ident and await linking.person_id_of_identity(session, ident) == (await persons.ensure_person(session, user)).id:
        return "already"  # another account of the same person
    if ident:
        review = IdentityLinkReview(
            email=email or "",
            source_user_id=user.id,
            candidate_user_ids=[str(ident.user_id)],
            provider="google",
            reason="google_account_belongs_to_other_user",
        )
        session.add(review)
        audit.security_event(session, "identity_link_conflict", user.id, {"provider": "google", "candidate_user_id": str(ident.user_id)})
        await session.flush()
        res = await auto_link.try_auto_resolve(session, review)  # empty shell on either side: settled by itself (docs/23)
        if res is None:
            # Both sides are proven (signed in + the Google token): record it so the user can confirm both profiles are theirs.
            op = await linking.open_conflict(
                session,
                user,
                await persons.ensure_person(session, user),
                "google",
                sub,
                await linking.person_id_of_identity(session, ident),
                Evidence.OAUTH_GOOGLE,
            )
            await session.commit()
            raise AppError(
                "IDENTITY_LINK_REVIEW",
                "این حساب Google به حساب دیگری متصل است و برای بررسی دستی گزارش شد.",
                409,
                {"operation_id": str(op.id), "status": op.status},
            )
        await session.commit()
        if res.keeper != str(user.id):  # the signed-in account was the empty shell: its session ended with the merge
            raise AppError("IDENTITY_MERGED", "حساب‌ها به‌طور خودکار یکی شدند؛ دوباره وارد شوید.", 409)
        return "merged"
    email_verified = bool(email) and str(g.get("email_verified")).lower() == "true"
    outcome = await linking.attach_identity(
        session, user, "google", sub, evidence=Evidence.OAUTH_GOOGLE, data={"email": email, "email_verified": email_verified}
    )
    if email and email_verified and not user.email and not await _email_taken(session, email):
        user.email = email
    audit.record(session, "identity.linked", actor_id=user.id, entity_type="user", entity_id=user.id, data={"provider": "google"})
    await session.commit()
    return outcome


async def login_with_google(session: AsyncSession, id_token: str, nonce: str | None = None) -> tuple[User, bool]:
    """``nonce`` is the value of the httpOnly nonce cookie issued by GET /auth/google/nonce; the ID token must carry
    the same value (it was passed to google.accounts.id.initialize), which binds the token to this browser."""
    return await login_with_google_claims(session, await google_claims(session, id_token, nonce))


async def login_with_google_claims(session: AsyncSession, g: dict) -> tuple[User, bool]:
    """Same as :func:`login_with_google` for claims that were ALREADY verified (the redirect flow binds them with PKCE + nonce)."""
    sub, email = g["sub"], (g.get("email") or "").lower() or None
    ident = await find_identity(session, "google", sub)
    if ident:
        found = await session.get(User, ident.user_id)
        if found is None:
            raise AppError("USER_NOT_FOUND", "کاربر یافت نشد.", 404)
        ident.last_used_at = utcnow()
        return found, False
    user: User | None = None
    created = False
    email_verified = email and str(g.get("email_verified")).lower() == "true"
    # Verified email may connect to the existing central User. An ambiguous/conflicting
    # match is recorded for Admin review, never guessed or merged.
    if email_verified:
        e_idents = (
            await session.scalars(
                select(Identity).where(Identity.provider == "email", Identity.subject == email, Identity.verified_at.is_not(None))
            )
        ).all()
        candidate_ids = {i.user_id for i in e_idents}
        if len(candidate_ids) == 1:
            user = await session.get(User, next(iter(candidate_ids)))
        elif len(candidate_ids) > 1:
            user = User(display_name=g.get("name"), is_guest=True)
            created = True
            session.add(user)
            await session.flush()
            session.add(  # several candidates: ambiguous by definition, always an admin decision
                IdentityLinkReview(
                    email=email,
                    source_user_id=user.id,
                    candidate_user_ids=[str(x) for x in candidate_ids],
                    provider="google",
                    reason="multiple_verified_email_users",
                )
            )
            audit.security_event(
                session, "identity_link_conflict", user.id, {"email": email, "candidate_user_ids": [str(x) for x in candidate_ids]}
            )
        elif email and await _email_taken(session, email):
            # User.email can be populated without an Identity in legacy data.
            owner_id = await session.scalar(select(User.id).where(User.email == email))
            user = User(display_name=g.get("name"), is_guest=True)
            created = True
            session.add(user)
            await session.flush()
            review = IdentityLinkReview(
                email=email,
                source_user_id=user.id,
                candidate_user_ids=[str(owner_id)],
                provider="google",
                reason="email_field_conflict",
            )
            session.add(review)
            audit.security_event(session, "identity_link_conflict", user.id, {"email": email, "candidate_user_id": str(owner_id)})
            await session.flush()
            res = await auto_link.try_auto_resolve(session, review)  # the verified Google e-mail proves ownership (docs/23)
            if res is not None:
                user = await session.get(User, uuid.UUID(res.keeper))
                created = user is not None and user.id == review.source_user_id
    if user is None:
        user = User(display_name=g.get("name"), email=email if email_verified else None)
        created = True
        session.add(user)
        await session.flush()
    await linking.adopt_identity(session, user, "google", sub, data={"email": email, "email_verified": bool(email_verified)})
    audit.record(session, "identity.linked", actor_id=user.id, entity_type="user", entity_id=user.id, data={"provider": "google"})
    return user, created


async def google_link_state(session: AsyncSession, user: User, g: dict) -> str:
    """Where this verified Google account stands for ``user``, WITHOUT changing anything:
    ``"linked"`` (already on this user or on another account of the same person), ``"free"`` (attached to nobody) or
    ``"taken"`` (attached to another person: linking it opens an identity-link review)."""
    ident = await find_identity(session, "google", g["sub"])
    if ident is None:
        return "free"
    if ident.user_id == user.id:
        return "linked"
    if await linking.person_id_of_identity(session, ident) == (await persons.ensure_person(session, user)).id:
        return "linked"
    return "taken"
