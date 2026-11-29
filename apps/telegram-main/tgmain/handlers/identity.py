"""Account linking, website login approval, referral link and profile commands."""

import logging

from tgmain.ui import (
    esc,
    referral_text,
    webapp,
)
from tgmain.errors import CoreError
from tgmain.client import Ctx

log = logging.getLogger("melorin.telegram.main")


class IdentityMixin:
    """Account linking, website login approval, referral link and profile commands."""

    LINE = "┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

    WEB_LOGIN_DENIED = {
        "user_denied": "⛔ درخواست ورود رد شد.\nاگر شما آن را نداده بودید، کار درستی کردید ✅",
        "too_many_wrong_choices": "⛔ عدد اشتباه انتخاب شد و برای امنیت شما درخواست بسته شد.\nاگر خودتان وارد می‌شدید، از وب‌سایت دوباره شروع کنید.",
        "admin_use_panel": "⛔ ورود مدیران فقط از پنل مدیریت انجام می‌شود.",
        "account_disabled": "⛔ حساب شما غیرفعال است. با پشتیبانی تماس بگیرید.",
        "registration_closed": "⛔ ثبت‌نام جدید موقتاً بسته است.",
        "rate_limited": "⛔ تلاش‌های ورود زیاد بود. کمی بعد دوباره امتحان کنید.",
        "login_disabled": "⛔ ورود با تلگرام موقتاً غیرفعال شده است.",
        "device_account_mismatch": "⛔ این مرورگر برای حساب دیگری تأیید شده بود؛ درخواست بسته شد.",
    }

    async def account_url(self, ctx: Ctx, *, to_linking: bool = False) -> str | None:
        """Core builds the one-time sign-in URL of THIS store's website (reseller domain or main store URL).
        ``to_linking`` asks the site to open on its linked-accounts tab after the automatic sign-in."""
        store = await self.store_info()
        body: dict = {"store_id": store["id"]}
        if to_linking:
            body["next"] = "linking"
        try:
            out = await self.api(ctx, "POST", "/api/v1/me/web-handoff", json=body)
        except CoreError:
            return None
        url = str(out.get("url") or "")
        host = url.split("/")[2] if url.count("/") >= 2 else ""
        if not url.startswith(("https://", "http://")) or host.split(":")[0] in (
            "localhost",
            "127.0.0.1",
        ):
            return None  # Telegram rejects such URL buttons; fall back to the in-bot summary only
        return url

    async def popup_url(self, ctx: Ctx) -> str | None:
        """Core says where THIS store's account pop-up (Telegram Mini App) lives. None when it cannot be reached or is not a public
        https address (Telegram refuses ``web_app`` buttons on anything else), so every screen still works without the pop-up."""
        try:
            out = await self.api(ctx, "GET", "/api/v1/me/mini-app")
        except CoreError:
            return None
        url = str(out.get("url") or "") if isinstance(out, dict) else ""
        host = url.split("/")[2] if url.count("/") >= 2 else ""
        if not url.startswith("https://") or host.split(":")[0] in ("localhost", "127.0.0.1"):
            return None
        return url

    PROVIDER_NAMES = {"telegram": "تلگرام", "google": "Google", "email": "ایمیل"}

    async def _linked(self, ctx: Ctx) -> dict | None:
        """What Core says is linked to this person; None when it cannot be read (the screens still work without it)."""
        try:
            data = await self.api(ctx, "GET", "/api/v1/identity/linked-accounts")
        except CoreError:
            return None
        return data if isinstance(data, dict) else None

    def _methods_lines(self, data: dict | None) -> tuple[list[str], bool]:
        """One line per login method (✅ linked / ▫️ not yet) and whether Google or e-mail is still missing."""
        by = {}
        for i in (data or {}).get("identities") or []:
            by.setdefault(i.get("provider"), i)
        lines = []
        for prov in ("telegram", "google", "email"):
            name = self.PROVIDER_NAMES[prov]
            i = by.get(prov)
            if prov == "telegram":
                lines.append(f"✅ {name} (همین چت)")
            elif i:
                lines.append(f"✅ {name}: <code>{esc(i.get('label'))}</code>")
            else:
                lines.append(f"▫️ {name}: هنوز متصل نیست")
        return lines, not (by.get("google") and by.get("email"))

    async def cmd_me(self, ctx, arg):
        """THE account screen (one entry in the menu): who you are, which logins are linked to this one account, and one tap to
        the website already signed in. Linking itself (Google needs the person's own consent in a browser) is one tap further."""
        me = await self.api(ctx, "GET", "/api/v1/me")
        who = me.get("display_name") or me.get("email") or me["id"]
        lines, missing = self._methods_lines(await self._linked(ctx))
        text = (
            f"👤 <b>حساب من</b>\n\nنام: {esc(who)}\nکد دعوت: <code>{esc(me.get('referral_code', '-'))}</code>\n\n"
            "<b>روش‌های ورود به این حساب</b>\n"
            + "\n".join(lines)
            + "\n\nیک حساب، یک کیف پول: با اتصال Google یا ایمیل، موجودی و سفارش‌هایتان در ربات و سایت یکی است."
        )
        rows = []
        popup = await self.popup_url(ctx) if missing else None
        if popup:  # ONE entry: the pop-up connects Google/e-mail in a few taps (and reaches the site from there)
            rows.append([("🔗 اتصال سریع Google و ایمیل", webapp(popup))])
        else:
            url = await self.account_url(ctx)
            if url:
                rows.append([("🌐 باز کردن حساب در سایت", url)])
            rows.append([("🔗 اتصال Google و ایمیل" if missing else "🔗 مدیریت اتصال‌ها", "menu:link")])
        rows.append([("💰 کیف پول", "menu:wallet"), ("🔑 اکانت‌ها", "menu:accounts")])
        rows.append([("🔐 مرورگرهای مطمئن", "menu:devices")])
        await self.screen(ctx, text, rows)

    async def cmd_link_accounts(self, ctx, arg):
        """Second level of the account screen (docs/25 section 8.1): what is linked now and a one-tap way into the site's linking
        tab. The bot only shows what Core says; ownership proof for every new login method happens on the site."""
        data = await self._linked(ctx)
        if data is None:
            return await self.screen(ctx, "⚠️ اطلاعات اتصال‌ها در دسترس نیست؛ کمی بعد دوباره امتحان کنید.", [[("👤 حساب من", "menu:me")]])
        lines, _ = self._methods_lines(data)
        text = (
            "🔗 <b>اتصال حساب‌های من</b>\n\n"
            + "\n".join(lines)
            + f"\n\nحساب‌های یکپارچه: {len(data.get('accounts') or [])}\n\n"
            "اگر قبلاً در سایت با همین Google یا ایمیل خرید کرده‌اید، همان را متصل کنید تا کیف پول و سفارش‌های قبلی‌تان هم "
            "یکی شود. اتصال فقط پس از تأیید مالکیت خودتان در سایت انجام می‌شود."
        )
        rows = []
        url = await self.account_url(ctx, to_linking=True)
        if url:
            rows.append([("🔗 اتصال و مدیریت در سایت", url)])
        rows.append([("👤 حساب من", "menu:me"), ("🏠 خانه", "menu:home")])
        await self.screen(ctx, text, rows)

    async def cmd_link(self, ctx, arg):
        code = arg.strip()
        if not code:
            return await self.send(
                ctx.chat_id,
                "کد اتصال را از بخش «پروفایل» وبسایت بگیرید و به‌صورت /link کد بفرستید.",
            )
        r = await self.client.post(
            f"{self.core}/api/v1/auth/telegram/link",
            headers={"X-Bot-Secret": self.secret, "Accept": "application/json"},
            json={
                "code": code,
                "telegram_id": ctx.user["id"],
                "first_name": ctx.user.get("first_name"),
                "last_name": ctx.user.get("last_name"),
                "username": ctx.user.get("username"),
                "store_id": (await self.store_info())["id"],
            },
        )  # Core binds the session to THIS bot's store
        if r.status_code >= 500:
            r.raise_for_status()
        await self.send(
            ctx.chat_id,
            "حساب تلگرام به حساب وب شما متصل شد ✅"
            if r.status_code < 400
            else f"⚠️ {self._err(r)}",
        )

    # ----- website login approved here (Core: /api/v1/auth/telegram/web/bot/*) -----
    async def _web_login_call(self, action: str, body: dict) -> tuple[int, dict]:
        r = await self.client.post(
            f"{self.core}/api/v1/auth/telegram/web/bot/{action}",
            headers={"X-Bot-Secret": self.secret, "Accept": "application/json"},
            json=body,
        )
        if r.status_code >= 500:
            r.raise_for_status()  # transient: let the runner retry the update
        try:
            data = r.json()
        except ValueError:
            data = {}
        return r.status_code, data if isinstance(data, dict) else {}

    def _profile(self, ctx: Ctx) -> dict:
        u = ctx.user
        return {
            "telegram_id": u["id"],
            "first_name": u.get("first_name"),
            "last_name": u.get("last_name"),
            "username": u.get("username"),
            "language_code": u.get("language_code"),
        }

    @staticmethod
    def _ago(seconds) -> str:
        n = int(seconds or 0)
        return f"{n} ثانیه پیش" if n < 60 else f"{n // 60} دقیقه پیش"

    def _web_login_view(
        self,
        sid: str,
        choices: list,
        number_match: bool,
        *,
        info: dict | None = None,
        note: str = "",
        store_name: str | None = None,
    ) -> tuple[str, list]:
        """Identity-confirmation card: who asks (device / IP / age), how long it stays valid, what to do, and an
        always-visible «not me» exit. Callback data is unchanged (wla:<sid>:<choice>, wld:<sid>)."""
        lines = ["🔐 <b>تأیید هویت برای ورود به وب‌سایت</b>"]
        if store_name:
            lines.append(f"🏬 {esc(store_name)}")
        lines += [self.LINE]
        if info:
            lines += [
                f"🖥 دستگاه: <b>{esc(info.get('device'))}</b>",
                f"🌐 آی‌پی: <code>{esc(info.get('ip') or '-')}</code>",
                f"🕒 درخواست: {self._ago(info.get('age_seconds'))}",
            ]
            if info.get("expires_in") is not None:
                lines.append(f"⏳ اعتبار: {self._left(info.get('expires_in'))}")
            lines.append(self.LINE)
        if note:
            lines += [note, ""]
        if number_match:
            lines += [
                "اگر همین الان خودتان در وب‌سایت «ورود با تلگرام» را زده‌اید:",
                "",
                "1️⃣ عددی را که <b>روی صفحهٔ وب‌سایت</b> می‌بینید پیدا کنید",
                "2️⃣ همان عدد را از دکمه‌های زیر بزنید",
            ]
            rows = [[(str(c), f"wla:{sid}:{c}") for c in choices]]
        else:
            lines += [
                "اگر همین الان خودتان در وب‌سایت «ورود با تلگرام» را زده‌اید، تأیید کنید:"
            ]
            rows = [[("✅ بله، خودم هستم", f"wla:{sid}:ok")]]
        lines += [
            "",
            "🛡 این عدد را برای هیچ‌کس نفرستید. اگر این درخواست را شما نداده‌اید یا کسی از شما خواسته این‌جا چیزی را تأیید کنید، «این من نبودم» را بزنید.",
        ]
        rows.append([("⛔ این من نبودم", f"wld:{sid}")])
        return "\n".join(lines), rows

    @staticmethod
    def _left(seconds) -> str:
        n = max(0, int(seconds or 0))
        return f"{n} ثانیه دیگر" if n < 60 else f"{n // 60} دقیقه دیگر"

    async def cmd_web_login(self, ctx, sid):
        store = await self.store_info()
        status, d = await self._web_login_call(
            "inspect",
            {
                **self._profile(ctx),
                "session_id": sid.strip()[:32],
                "store_id": store["id"],
            },
        )
        if status >= 400:
            return await self.send(ctx.chat_id, f"⚠️ {self._err_of(d)}")
        if d.get("auto_approved"):
            # Trusted browser: opening the link was the whole approval. No number to match, nothing to tap.
            return await self.screen(
                ctx,
                "✅ <b>ورود تأیید شد</b>\n"
                + self.LINE
                + f"\n🖥 {esc(d.get('device'))}\n🌐 <code>{esc(d.get('ip') or '-')}</code>\n"
                "این مرورگر قبلاً تأیید شده بود، پس نیازی به تأیید دستی نبود. به مرورگر برگردید.\n\n"
                "🛡 اگر این ورود از طرف شما نبود: /devices",
                [[("⛔ این من نبودم", "wdr:all")]],
            )
        if d.get("auto_reason"):
            return await self.screen(ctx, self.WEB_LOGIN_DENIED.get(d["auto_reason"], "⛔ این درخواست ورود بسته شد."))
        text, rows = self._web_login_view(
            sid.strip()[:32],
            d.get("choices") or [],
            bool(d.get("number_match")),
            info=d,
            store_name=store.get("name"),
        )
        await self.screen(ctx, text, rows)

    async def cb_web_login(self, ctx, rest):
        sid, _, choice = rest.partition(":")
        store = await self.store_info()
        status, d = await self._web_login_call(
            "decide",
            {
                **self._profile(ctx),
                "session_id": sid,
                "store_id": store["id"],
                "action": "approve",
                "choice": choice,
            },
        )
        if status >= 400:
            return await self.screen(ctx, f"⚠️ {esc(self._err_of(d))}")
        result = d.get("result")
        if result == "approved":
            return await self.screen(
                ctx,
                "✅ <b>ورود تأیید شد</b>\n"
                + self.LINE
                + "\nبه مرورگر برگردید؛ چند ثانیهٔ دیگر وارد حساب‌تان می‌شوید.\n\n🛡 اگر خودتان این ورود را شروع نکرده بودید، بلافاصله با پشتیبانی تماس بگیرید.",
            )
        if result == "retry":
            note = f"❌ عدد انتخاب‌شده درست نبود. <b>{int(d.get('remaining') or 0)}</b> فرصت دیگر دارید."
            text, rows = self._web_login_view(
                sid,
                d.get("choices") or [],
                True,
                note=note,
                store_name=store.get("name"),
            )
            return await self.screen(ctx, text, rows)
        await self.screen(
            ctx,
            self.WEB_LOGIN_DENIED.get(
                d.get("reason") or "", "⛔ این درخواست ورود بسته شد."
            ),
        )

    async def cb_web_login_deny(self, ctx, sid):
        store = await self.store_info()
        status, d = await self._web_login_call(
            "decide",
            {
                **self._profile(ctx),
                "session_id": sid,
                "store_id": store["id"],
                "action": "deny",
            },
        )
        if status >= 400:
            return await self.screen(ctx, f"⚠️ {esc(self._err_of(d))}")
        await self.screen(ctx, self.WEB_LOGIN_DENIED["user_denied"])

    # ----- trusted browsers (/devices): list and "this was not me" -----
    @staticmethod
    def _span(seconds) -> str:
        n = max(0, int(seconds or 0))
        if n < 3600:
            return f"{max(1, n // 60)} دقیقه"
        if n < 86400:
            return f"{n // 3600} ساعت"
        return f"{n // 86400} روز"

    async def cmd_devices(self, ctx, arg):
        store = await self.store_info()
        status, d = await self._web_login_call("devices", {"telegram_id": ctx.user["id"], "store_id": store["id"]})
        if status >= 400:
            return await self.screen(ctx, f"⚠️ {esc(self._err_of(d))}")
        devices = d.get("devices") or []
        if not devices:
            return await self.screen(
                ctx,
                "🔐 <b>مرورگرهای مطمئن</b>\n" + self.LINE + "\nهیچ مرورگر مطمئنی ثبت نشده است. ورود بعدی شما با تأیید دستی انجام می‌شود.",
            )
        lines = ["🔐 <b>مرورگرهای مطمئن</b>", self.LINE]
        rows = []
        for i, dev in enumerate(devices, 1):
            lines.append(
                f"{i}. 🖥 <b>{esc(dev.get('label') or 'دستگاه ناشناس')}</b>\n"
                f"   🌐 <code>{esc(dev.get('last_ip') or '-')}</code> · آخرین ورود: {self._span(dev.get('last_seen_ago_seconds'))} پیش\n"
                f"   ⏳ اعتبار: {self._span(dev.get('expires_in_seconds'))} دیگر"
            )
            rows.append([(f"🗑 حذف مورد {i}", f"wdr:{dev['id']}")])
        lines += [
            "",
            "ورود از این مرورگرها بدون عدد (و در شبکهٔ آشنا بدون هیچ مرحله‌ای) انجام می‌شود. اگر موردی را نمی‌شناسید، حذف کنید.",
        ]
        rows.append([("⛔ همه را حذف کن و از همه‌جا خارج شو", "wdr:all")])
        await self.screen(ctx, "\n".join(lines), rows)

    async def cb_device_revoke(self, ctx, rest):
        store = await self.store_info()
        target = rest.strip()
        body = {"telegram_id": ctx.user["id"], "store_id": store["id"], "device_id": None if target in ("", "all") else target[:32]}
        status, d = await self._web_login_call("revoke", body)
        if status >= 400:
            return await self.screen(ctx, f"⚠️ {esc(self._err_of(d))}")
        n = int(d.get("revoked") or 0)
        text = (
            f"✅ همهٔ مرورگرهای مطمئن ({n}) حذف شد و نشست‌های وب شما بسته شد."
            if body["device_id"] is None
            else ("✅ مرورگر حذف شد؛ ورود بعدی از آن با تأیید دستی است." if n else "ℹ️ این مرورگر قبلاً حذف شده بود.")
        )
        await self.screen(ctx, text, [[("🔐 مرورگرهای مطمئن", "menu:devices")]])

    @staticmethod
    def _err_of(d: dict) -> str:
        e = d.get("error") if isinstance(d.get("error"), dict) else {}
        return e.get("message") or "درخواست انجام نشد."

    # ----- engagement / support -----
    async def cmd_referral(self, ctx, arg):
        data = await self.api(ctx, "GET", "/api/v1/me/referrals")
        bot = await self.tg("getMe", {})
        username = bot.get("username")  # THIS bot's own name; never a guessed one (a link to someone else's bot is worse than none)
        code = data.get("referral_code") or ctx.user["id"]
        text = referral_text(data, f"https://t.me/{username}?start=ref_{code}" if username else None)
        await self.send(ctx.chat_id, text, html=True)
