"""Set the Telegram bot's public profile texts in hy, ru and en (LUY-115).

What people see before the bot works: the short description (profile page, shared links) and
the description (an empty chat's "What can this bot do?"). Armenian is the default language
(D-009); Russian and English apply to users whose Telegram runs in those languages.

Usage: uv run python scripts/set_bot_profile.py [--dry-run]
The token comes from TELEGRAM_BOT_TOKEN in the environment, else from `.env`; it is never
printed. Re-runnable: Telegram overwrites the texts. The bot's name stays as set in @BotFather
(setMyName is heavily rate-limited). These texts move to the i18n catalogue with LUY-048.
"""

import argparse
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

import httpx

ROOT = Path(__file__).resolve().parents[1]
API: Final = "https://api.telegram.org"
SHORT_MAX: Final = 120  # Bot API limits
DESCRIPTION_MAX: Final = 512

# "" = the default for every language without its own texts: Armenian (D-009).
PROFILE: Final[Mapping[str, Mapping[str, str]]] = {
    "": {
        "short_description": (
            "Նախազգուշացումներ լույսի, ջրի և գազի անջատումների մասին՝ ձեր հասցեում։"
        ),
        "description": (
            "«Լույս կա՞» բոտը զգուշացնում է ձեր հասցեում լույսի, ջրի և գազի անջատումների "
            "մասին՝ նախորդ երեկոյան և անջատման օրվա առավոտյան։\n\n"
            "Սկսում ենք Երևանից։ Բոտը շուտով կսկսի աշխատել։"
        ),
    },
    "ru": {
        "short_description": "Предупреждения об отключениях света, воды и газа по вашему адресу.",
        "description": (
            "«Լույս կա՞» — по-армянски «Есть свет?». Предупреждения об отключениях света, воды "
            "и газа по вашему адресу: накануне вечером и утром в день отключения.\n\n"
            "Начинаем с Еревана. Бот скоро заработает."
        ),
    },
    "en": {
        "short_description": "Alerts about power, water and gas outages at your address.",
        "description": (
            "“Լույս կա՞” means “Is there power?” Alerts about power, water and gas outages "
            "at your address: the evening before and again on the morning of the outage.\n\n"
            "Starting with Yerevan. The bot launches soon."
        ),
    },
}

METHODS: Final = (
    ("setMyShortDescription", "short_description"),
    ("setMyDescription", "description"),
)


class ProfileError(RuntimeError):
    """Telegram refused a call; the message names the method, never the token."""


def bot_token(environ: Mapping[str, str]) -> str:
    token = environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        from dotenv import dotenv_values  # dev dependency; scripts are dev tools

        token = (dotenv_values(ROOT / ".env").get("TELEGRAM_BOT_TOKEN") or "").strip()
    if not token:
        raise ProfileError("TELEGRAM_BOT_TOKEN is not set (environment or .env).")
    return token


def apply_profile(client: httpx.Client, token: str) -> list[str]:
    """Call the Bot API for every language and text; return one log line per call."""
    done: list[str] = []
    for language, texts in PROFILE.items():
        for method, field in METHODS:
            payload = {field: texts[field], "language_code": language}
            try:
                response = client.post(f"{API}/bot{token}/{method}", json=payload)
                data = response.json()
            except (httpx.HTTPError, ValueError) as exc:  # the URL holds the token: no details
                name = type(exc).__name__
                raise ProfileError(f"{method} [{language or 'default'}]: {name}") from None
            if not data.get("ok"):
                reason = data.get("description", f"HTTP {response.status_code}")
                raise ProfileError(f"{method} [{language or 'default'}]: {reason}")
            done.append(f"{method} [{language or 'default'}]: ok")
    return done


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    transport: httpx.BaseTransport | None = None,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="print the texts, call nothing")
    args = parser.parse_args(argv)
    if args.dry_run:
        for language, texts in PROFILE.items():
            for field, text in texts.items():
                print(f"[{language or 'default'}] {field}: {text}")
        return 0
    try:
        token = bot_token(os.environ if environ is None else environ)
        with httpx.Client(timeout=10, transport=transport) as client:
            for line in apply_profile(client, token):
                print(line)
    except ProfileError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
