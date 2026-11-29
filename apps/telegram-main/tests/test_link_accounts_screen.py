"""Docs/25 section 8.1: ONE account entry in the menu. The hub shows which logins are linked (only what Core reports), opens the site
signed in, and leads to the linking screen, whose site link lands on the linking tab."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tgmain.errors import CoreError  # noqa: E402
from tgmain.handlers.identity import IdentityMixin  # noqa: E402
from tgmain.ui import ACCOUNT_BUTTON, LEGACY_ACCOUNT_BUTTONS, MAIN_MENU, MENU  # noqa: E402

IDENTITIES = [
    {"provider": "telegram", "label": "123456789"},
    {"provider": "google", "label": "a<b>@example.com"},
]


class Bot(IdentityMixin):
    def __init__(self, url="https://shop.example.com/h/abc", identities=None, linked_error=False):
        self.url, self.screens, self.calls, self.urls_asked = url, [], [], []
        self.identities = IDENTITIES if identities is None else identities
        self.linked_error = linked_error

    async def api(self, ctx, method, path, **kw):
        self.calls.append((method, path))
        if path == "/api/v1/me":
            return {"id": "u1", "display_name": "Ali <b>", "referral_code": "R1"}
        if self.linked_error:
            raise CoreError(403, "down")
        return {"accounts": [{"id": "1"}, {"id": "2"}], "identities": self.identities}

    async def account_url(self, ctx, *, to_linking=False):
        self.urls_asked.append(to_linking)
        return self.url

    async def screen(self, ctx, text, rows):
        self.screens.append((text, rows))


def test_one_account_entry_in_the_menus_and_the_old_texts_still_resolve():
    flat = [t for row in MAIN_MENU for t in row]
    assert ACCOUNT_BUTTON in flat and not any("اتصال حساب" in t or "در سایت" in t for t in flat)
    assert any(cb == "menu:me" for row in MENU for _, cb in row)
    assert ACCOUNT_BUTTON not in LEGACY_ACCOUNT_BUTTONS and "🔗 اتصال حساب‌های من" in LEGACY_ACCOUNT_BUTTONS


def test_hub_lists_linked_and_missing_logins_escaped_and_opens_the_site():
    bot = Bot()
    asyncio.run(bot.cmd_me(None, ""))
    text, rows = bot.screens[0]
    assert ("GET", "/api/v1/identity/linked-accounts") in bot.calls
    assert "✅ Google: <code>a&lt;b&gt;@example.com</code>" in text and "<b>@" not in text
    assert "▫️ ایمیل: هنوز متصل نیست" in text and "Ali &lt;b&gt;" in text
    assert rows[0] == [("🌐 باز کردن حساب در سایت", bot.url)]
    assert ("🔗 اتصال Google و ایمیل", "menu:link") in [b for r in rows for b in r]
    assert bot.urls_asked == [False]  # the hub mints exactly one handoff token (the linking one is minted on demand)


def test_hub_with_everything_linked_offers_management_not_a_nudge():
    bot = Bot(identities=IDENTITIES + [{"provider": "email", "label": "x@example.com"}])
    asyncio.run(bot.cmd_me(None, ""))
    text, rows = bot.screens[0]
    assert "▫️" not in text and ("🔗 مدیریت اتصال‌ها", "menu:link") in [b for r in rows for b in r]


def test_hub_still_works_when_the_linked_list_cannot_be_read_and_without_a_usable_site_url():
    bot = Bot(url=None, linked_error=True)
    asyncio.run(bot.cmd_me(None, ""))
    text, rows = bot.screens[0]
    assert "حساب من" in text and rows[0][0][1] == "menu:link"  # no URL button, the rest is intact


def test_linking_screen_lands_on_the_linking_tab_and_offers_a_way_back():
    bot = Bot()
    asyncio.run(bot.cmd_link_accounts(None, ""))
    text, rows = bot.screens[0]
    assert bot.urls_asked == [True]
    assert "123456789" not in text  # the numeric Telegram id is not needed on screen; the chat itself is the proof
    assert rows[0][0][1].startswith("https://") and ("👤 حساب من", "menu:me") in rows[-1]


def test_linking_screen_without_a_site_url_or_core_data_degrades_quietly():
    bot = Bot(url=None)
    asyncio.run(bot.cmd_link_accounts(None, ""))
    assert bot.screens[0][1] == [[("👤 حساب من", "menu:me"), ("🏠 خانه", "menu:home")]]
    down = Bot(linked_error=True)
    asyncio.run(down.cmd_link_accounts(None, ""))
    assert "⚠️" in down.screens[0][0] and down.urls_asked == []


class PopupBot(Bot):
    """Core answers GET /me/mini-app with the store's pop-up address."""

    def __init__(self, popup="https://shop.example.com/tg/?s=1", **kw):
        super().__init__(**kw)
        self.popup = popup

    async def api(self, ctx, method, path, **kw):
        if path == "/api/v1/me/mini-app":
            self.calls.append((method, path))
            return {"url": self.popup}
        return await super().api(ctx, method, path, **kw)


def test_hub_offers_the_popup_as_the_single_entry_while_something_is_not_linked():
    from tgmain.ui import keyboard, webapp

    bot = PopupBot()
    asyncio.run(bot.cmd_me(None, ""))
    _, rows = bot.screens[0]
    assert rows[0] == [("🔗 اتصال سریع Google و ایمیل", webapp(bot.popup))]
    assert bot.urls_asked == []  # no hand-off token is minted: the pop-up signs itself in from Telegram's initData
    assert keyboard(rows)["inline_keyboard"][0][0]["web_app"] == {"url": bot.popup}


def test_popup_falls_back_to_the_classic_buttons_when_it_is_not_a_public_https_address():
    for bad in ("http://shop.example.com/tg/", "https://localhost/tg/", ""):
        bot = PopupBot(popup=bad)
        asyncio.run(bot.cmd_me(None, ""))
        _, rows = bot.screens[0]
        assert rows[0] == [("🌐 باز کردن حساب در سایت", bot.url)], bad


def test_popup_is_not_pushed_once_everything_is_linked():
    bot = PopupBot(identities=IDENTITIES + [{"provider": "email", "label": "x@example.com"}])
    asyncio.run(bot.cmd_me(None, ""))
    assert ("GET", "/api/v1/me/mini-app") not in bot.calls
