"""ADR-R3: ``Melorin`` is the platform's name, never a store's. One validation of a store name; customer text uses the store's."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from melorin.core import brand
from melorin.core.errors import AppError

ROOT = Path(__file__).parents[4]


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Paris VPN", "Paris VPN"),
        ("  فروشگاه   پارس \n", "فروشگاه پارس"),
        ("multi\nline\tname", "multi line name"),
        ("نیم\u200cفاصله", "نیم\u200cفاصله"),  # ZWNJ is a format character, not a control character: Persian needs it
        ("Melorin", "Melorin"),  # a store MAY be called Melorin; it just is not assumed to be
    ],
)
def test_normalize_store_name_cleans_whitespace_and_keeps_persian(raw, expected):
    assert brand.normalize_store_name(raw) == expected


@pytest.mark.parametrize("raw", [None, "", "   ", "\n\t", "a\x00b", "x" * 201])
def test_normalize_store_name_refuses_empty_control_characters_and_overlong_names(raw):
    with pytest.raises(ValueError):
        brand.normalize_store_name(raw)


def test_normalize_store_name_allows_exactly_the_column_width():
    assert len(brand.normalize_store_name("x" * brand.STORE_NAME_MAX)) == brand.STORE_NAME_MAX


def test_the_default_main_store_name_is_neutral_and_valid():
    assert brand.DEFAULT_MAIN_STORE_NAME.casefold() != brand.PRODUCT_NAME.casefold()
    assert brand.normalize_store_name(brand.DEFAULT_MAIN_STORE_NAME) == brand.DEFAULT_MAIN_STORE_NAME


@pytest.mark.parametrize(
    "name, expected", [("Paris VPN", "Paris VPN"), ("  Paris   VPN ", "Paris VPN"), ("", "Melorin"), (None, "Melorin"), ("  ", "Melorin")]
)
def test_brand_or_product_uses_the_store_name_and_falls_back_only_when_there_is_none(name, expected):
    assert brand.brand_or_product(name) == expected


async def test_store_brand_without_a_store_is_the_product_name():
    assert await brand.store_brand(object(), None) == brand.PRODUCT_NAME


async def test_site_brand_never_raises_when_the_host_is_unknown(monkeypatch):
    """``site_channel`` refuses an unknown host in production; a mail subject must not turn that into an error."""
    from melorin.core import channel

    async def refuse(session, request, **kw):
        raise AppError("CHANNEL_UNKNOWN", "x", 403)

    monkeypatch.setattr(channel, "site_channel", refuse)
    assert await brand.site_brand(object(), object()) == brand.PRODUCT_NAME


def test_otpauth_url_encodes_a_persian_or_spaced_store_name_and_keeps_the_account_readable():
    from melorin.core.brand import otpauth_url

    url = otpauth_url("فروشگاه علی", "user@example.com", "ABCDEF234567")
    assert url.startswith("otpauth://totp/%D9%81")
    assert ":user@example.com?secret=ABCDEF234567&issuer=" in url
    assert " " not in url and "فروشگاه" not in url
    assert otpauth_url("Melorin", "a@b.co", "S") == "otpauth://totp/Melorin:a@b.co?secret=S&issuer=Melorin"


# ------------------------------------------------ the installer's shell twin of normalize_store_name (scripts/install_server.sh)
def _installer_store_name(raw: str) -> str:
    """Run the installer's own ``normalize_store_name`` in real bash. ``raw`` travels in the environment, so any character is safe."""
    src = (ROOT / "scripts/install_server.sh").read_text()
    m = re.search(r"^normalize_store_name\(\) \{.*?^\}\n", src, re.S | re.M)
    assert m, "normalize_store_name not found in scripts/install_server.sh"
    out = subprocess.run(
        ["bash", "-c", m.group(0) + '\nprintf "%s" "$(normalize_store_name "$RAW_NAME")"'],  # $(...) as the installer uses it
        capture_output=True,
        env={**os.environ, "RAW_NAME": raw},
        check=True,
    ).stdout
    return out.decode("utf-8")


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Paris VPN", "Paris VPN"),
        ("  فروشگاه   من  ", "فروشگاه من"),
        ("نیم\u200cفاصله", "نیم\u200cفاصله"),  # ZWNJ survives, as in Python
        ("line1\nline2\tx\r", "line1 line2 x"),
        ('My "Shop" $HOME #1', "My Shop HOME 1"),  # `$` would interpolate and `#` would start a comment in a Compose .env
        ("it's `id`", "its id"),
        ("A\\B", "AB"),  # ONE backslash (a regression: the pattern was two literal backslashes, so this one survived)
        ("A\\\\B", "AB"),
        ("Shop\\", "Shop"),  # a trailing backslash would otherwise continue the .env line
    ],
)
def test_installer_cleans_the_store_name_for_the_env_file(raw, expected):
    assert _installer_store_name(raw) == expected


@pytest.mark.parametrize("raw", ["فروشگاه پارس", "Paris VPN", 'نیم\u200cفاصله "x" $y #z \\', "ف" * 150, "a" * 500])
def test_installer_output_is_always_a_name_core_accepts_unchanged(raw):
    """The installer writes this into .env and the first bootstrap feeds it to ``normalize_store_name``: it must never be refused,
    never differ, and never carry a character Compose's .env syntax would reinterpret (``"'`$#\\``)."""
    out = _installer_store_name(raw)
    assert out and len(out.encode()) <= 200  # a character split by the byte cut would make the helper's decode raise
    assert not set(out) & set("\"'`$#\\")
    assert brand.normalize_store_name(out) == out
