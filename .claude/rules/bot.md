---
paths:
  - "src/luyska/bot/**"
  - "tests/bot/**"
  - "src/luyska/notifications/**"
  - "tests/notifications/**"
---

# Telegram bot

- pyTelegramBotAPI (sync) behind a Flask webhook route; no polling in production.
- Verify `X-Telegram-Bot-Api-Secret-Token` with `hmac.compare_digest` on every update; reject
  otherwise with 403.
- Handlers are thin: they call the same services as the website (places, outages, matching).
- Commands are a public contract: `/start`, `/places`, `/today`, `/check <address>`. Keep them
  backward compatible (rule 4).
- Sending: ≤ 30 messages/s globally, ≤ 1/s per chat; on 429 wait `retry_after`; on 403 (user
  blocked the bot) mark the user's Telegram as blocked — never `User.active`, the account-wide
  switch, or their email alerts stop too (D-034); `/start` clears the mark. A 400 is not a block.
- User text (place labels, houses) is stored raw: escape it for the message's parse mode.
- Language per user (hy/ru/en); all texts through the i18n layer.
- Minimal personal data: Telegram id, language, places (street + house, never apartment).
- The bot cannot be registered from code: creating it in @BotFather is an `owner` task. Develop
  against a local token from `.env`.

## Message format (design system, `docs/design-system.pdf` p. 23)
- Alert text: line 1 = the answer, line 2 = place, line 3 = when (bold), line 4 = kind + source.
  Example: «⚡ Վաղը լույս չի լինի» / «Տուն · Մաշտոցի 21» / **«15.12, երեքշաբթի · 10:00–17:00»** /
  «Պլանային անջատում · ena.am».
- Emoji only ⚡ 💧 🔥 (power, water, gas) and ✅ (back on). No caps lock, no "!!!".
- At most 2 inline buttons per row; labels up to 24 characters.
- Main menu keyboard: two buttons per row, short verbs or nouns, no emoji.
- Tone (p. 24): calm and factual, the answer first; alerts keep the 4-line order above; polite
  «դուք / вы» form.
- Emails use the same order (the p. 23 email sample); one button, unsubscribe per place.
