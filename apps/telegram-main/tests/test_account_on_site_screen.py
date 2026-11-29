"""Docs/25 section 8.1: ONE account entry, «🌐 حساب من در سایت». It lists which logins are linked (only what Core reports) and gives ONE
link button that opens the person's browser straight on Google's "Choose an account" page (the account opens on the site only after
Google is proven)."""

import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runner import TelegramRunner  # noqa: E402
from tgmain.client import Ctx  # noqa: E402
from tgmain.errors import CoreError  # noqa: E402
from tgmain.handlers.identity import IdentityMixin  # noqa: E402
from tgmain.ui import ACCOUNT_BUTTON, LEGACY_ACCOUNT_BUTTONS, MAIN_MENU, MENU, keyboard  # noqa: E402

TELEGRAM = {"provider": "telegram", "label": "123456789"}
GOOGLE = {"provider": "google", "label": "a<b>@example.com"}
EMAIL = {"provider": "email", "label": "x@example.com"}


class Bot(IdentityMixin):
    def __init__(
        self, identities=None, url="https://shop.example.com/h/abc", linked_error=False
    ):
        self.screens, self.calls, self.urls_asked = [], [], []
        self.identities = [TELEGRAM] if identities is None else identities
        self.url, self.linked_error = url, linked_error

    async def api(self, ctx, method, path, **kw):
        self.calls.append((method, path))
        if self.linked_error:
            raise CoreError(403, "down")
        return {"accounts": [{"id": "1"}], "identities": self.identities}

    async def account_url(self, ctx):
        self.urls_asked.append("asked")
        return self.url or None

    async def screen(self, ctx, text, rows):
        self.screens.append((text, rows))


def _run(bot):
    asyncio.run(bot.cmd_me(None, ""))
    return bot.screens[-1]


def test_one_account_entry_in_the_menus_and_the_older_texts_still_resolve():
    flat = [t for row in MAIN_MENU for t in row]
    assert flat.count(ACCOUNT_BUTTON) == 1 and ACCOUNT_BUTTON == "🌐 حساب من در سایت"
    assert not any("اتصال حساب" in t for t in flat)
    assert (ACCOUNT_BUTTON, "menu:me") in [b for row in MENU for b in row]
    assert ACCOUNT_BUTTON not in LEGACY_ACCOUNT_BUTTONS
    assert {"👤 حساب من", "👤 حساب کاربری", "🔗 اتصال حساب‌های من"} <= set(
        LEGACY_ACCOUNT_BUTTONS
    )


BUTTON = "🔐 ورود با Google و باز کردن حساب"


def test_google_missing_gives_one_button_that_opens_the_google_page():
    bot = Bot()
    text, rows = _run(bot)
    assert rows[0] == [(BUTTON, "https://shop.example.com/h/abc")]
    assert bot.urls_asked == ["asked"]  # exactly one hand-off token is minted
    assert (
        "✅ تلگرام (همین چت)" in text
        and "▫️ Google: هنوز متصل نیست" in text
        and "▫️ ایمیل: هنوز متصل نیست" in text
    )
    assert (
        "صفحهٔ ورود Google" in text and "به‌صورت مهمان" in text
    )  # says what happens, and what happens without Google
    assert all(
        cb != "menu:link" for row in rows for _, cb in row
    )  # no second linking screen any more
    assert rows[-1] == [("🔐 مرورگرهای مطمئن", "menu:devices")]
    inline = keyboard(rows)["inline_keyboard"]
    assert (
        inline[0][0]["url"].startswith("https://")
        and "callback_data" not in inline[0][0]
    )


def test_google_linked_escapes_the_label_and_still_has_just_one_site_button():
    bot = Bot(identities=[TELEGRAM, GOOGLE])
    text, rows = _run(bot)
    assert (
        "✅ Google: <code>a&lt;b&gt;@example.com</code>" in text and "<b>@" not in text
    )
    assert [r[0][0] for r in rows] == [
        BUTTON,
        "🔐 مرورگرهای مطمئن",
    ]  # no separate «افزودن ایمیل» button any more
    assert bot.urls_asked == ["asked"]


def test_everything_linked_is_just_the_site_button():
    bot = Bot(identities=[TELEGRAM, GOOGLE, EMAIL])
    _, rows = _run(bot)
    assert [r[0][0] for r in rows] == [BUTTON, "🔐 مرورگرهای مطمئن"]


def test_unreadable_link_state_does_not_claim_anything_is_missing():
    bot = Bot(linked_error=True)
    text, rows = _run(bot)
    assert "▫️" not in text and "الان در دسترس نیست" in text
    assert rows[0][0][0] == BUTTON and bot.urls_asked == [
        "asked"
    ]  # the Google page offers the right account either way


def test_when_core_cannot_mint_the_link_the_screen_says_so_and_offers_a_retry():
    bot = Bot(url=None)
    text, rows = _run(bot)
    assert "ساخت لینک ورود به سایت ناموفق بود" in text
    assert rows[0] == [("🔄 تلاش دوباره", "menu:me")]


@pytest.fixture
def runner(tmp_path, monkeypatch):
    monkeypatch.setenv("MELORIN_CORE_URL", "http://core.invalid")
    monkeypatch.setenv("MELORIN_BOT_SERVICE_SECRET", "x" * 32)
    r = TelegramRunner(token="123:abc", offset_file=tmp_path / "offset.json")
    r.events = []

    async def send(chat_id, text, rows=None, *, reply=False, html=False):
        r.events.append(("send", text, rows, reply))

    async def cmd_me(ctx, arg):
        r.events.append(("cmd_me",))

    r.send, r.cmd_me = send, cmd_me
    return r


def _ctx():
    return Ctx(42, {"id": 42, "first_name": "علی"}, {"access_token": "tok"}, 1)


@pytest.mark.asyncio
@pytest.mark.parametrize("old_label", LEGACY_ACCOUNT_BUTTONS)
async def test_a_cached_old_button_is_answered_and_the_reply_keyboard_is_refreshed_first(
    runner, old_label
):
    await runner.on_text(_ctx(), old_label)
    kinds = [e[0] for e in runner.events]
    assert kinds == [
        "send",
        "cmd_me",
    ]  # the screen is the LAST thing the person sees, right above the keyboard
    _, text, rows, reply = runner.events[0]
    assert reply is True and "منو به‌روز شد" in text
    assert [ACCOUNT_BUTTON in row for row in rows].count(True) == 1 and not any(
        old_label in row for row in rows
    )


@pytest.mark.asyncio
async def test_the_current_button_just_opens_the_screen_without_resending_the_menu(
    runner,
):
    await runner.on_text(_ctx(), ACCOUNT_BUTTON)
    assert [e[0] for e in runner.events] == ["cmd_me"]
