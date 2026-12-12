---
paths:
  - "src/luyska/bot/**"
  - "tests/bot/**"
---

# Telegram bot

- pyTelegramBotAPI (sync) behind a Flask webhook route; no polling in production.
- Verify `X-Telegram-Bot-Api-Secret-Token` with `hmac.compare_digest` on every update; reject
  otherwise with 403.
- Handlers are thin: they call the same services as the website (places, outages, matching).
- Commands are a public contract: `/start`, `/places`, `/today`, `/check <address>`. Keep them
  backward compatible (rule 4).
- Sending: ≤ 30 messages/s globally, ≤ 1/s per chat; on 429 wait `retry_after`; on 403 (user
  blocked the bot) mark the user inactive.
- Language per user (hy/ru/en); all texts through the i18n layer.
- Minimal personal data: Telegram id, language, places (street + house, never apartment).
- The bot cannot be registered from code: creating it in @BotFather is an `owner` task. Develop
  against a local token from `.env`.
