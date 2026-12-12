# Market notes (checked 2026-12-13)

## Competitors and alternatives
| Who | What it does | Gap |
| --- | --- | --- |
| ENA website, outages page | Planned outages (free text) and an emergency log table (time, address, subscribers) in hy/ru/en | No search, no alerts; no app, bot or subscription |
| Veolia Jur Telegram bot (since May 2024) | Alerts about upcoming water outages at an address | Water only; handle and features unverified (site blocks bots) |
| «⚠️ Армения ЖКХ» channel (`@armeniablackouts`), 11.7k subscribers | Reposts ENA and Veolia emergency outages as address lists, ~20 posts/day | No per-address subscription |
| `@anjatumbot` "Anjatumner" | Unknown — no description | Check (LUY-080) |
| News sites (news.am, newsarmenia.am, arka.am) | Reprint announcements | Long text, no search |
| Ukraine: DTEK, YASNO bots; ping bots | Address schedules, Wi-Fi-based detection | Not in Armenia; DTEK/YASNO are the utilities' own bots |
| South Africa: EskomSePush | Load-shedding app; revenue from ads, in-app purchases, paid API | Shows demand fades when outages ease |

## What this means
- Power alerts by address are an open niche: ENA has no own alert channel.
- Water alone is not a differentiator (Veolia's bot). Position: "power at your address" +
  "everything in one bot" (power, water, gas, complaints, three languages).
- The 11.7k-subscriber channel proves demand even for raw lists; possible partner.
- Risk: the state-run ENA (temporary manager since July 2025, licence revoked Nov 2025,
  nationalisation under way in 2026) may launch its own bot, as Ukrainian utilities did.
- Revenue lesson (EskomSePush): data API and ads earn more than consumer subscriptions.

## Data sources
- ENA: `https://www.ena.am/Info.aspx?id=5&lang=1|2|3` — format notes in `.claude/rules/parsers.md`.
- Veolia Jur: `veolia.am` (403 for automated requests), Telegram bot and channel.
- Gas: Gazprom Armenia notices via arka.am, news.am, armenpress.am.

## Sources
- ENA outages page: https://www.ena.am/Info.aspx?id=5&lang=3
- «Армения ЖКХ»: https://t.me/s/armeniablackouts
- Veolia Jur news (Telegram bot, May 2024): https://www.veolia.am/en/news?page=11
- ENA nationalisation: https://armenpress.am/en/article/1257186
- EskomSePush API: https://eskomsepush.gumroad.com/l/api
