# Լույս կա՞ — Luyska

Per-address alerts about **power, water and gas outages in Armenia** — a website and a Telegram bot.

> Status: **0.1.23 — foundation.** The app starts, answers `GET /healthz`, logs requests to
> stdout, keeps time in UTC (shown in Yerevan time) and migrates the database to the address
> directory, outage and account schema (cities, districts, streets, aliases; outages and the
> places they hit; users and the places they follow); no data or pages yet.
> Plan: [TASKS.md](TASKS.md).

## What it will do
- Warn the evening before and the morning of an outage at your saved addresses.
- Check any address without signing up.
- Show current outages on a map, from official data and resident reports.
- Help write complaints and compensation claims for damaged appliances.
- Speak Armenian, Russian and English.

## Data sources
- Electric Networks of Armenia (ENA): planned and emergency power outages.
- Veolia Jur: water outages.
- Gazprom Armenia: gas outages (via public notices).

## Stack
- Python 3.15, uv
- Flask, Jinja, Flask-SQLAlchemy, Flask-Migrate, PostgreSQL (SQLite locally)
- pyTelegramBotAPI, httpx, BeautifulSoup
- Plain HTML/CSS/JS, Leaflet + OpenStreetMap
- Hosting: Cloudflare (Container + Worker + Cron Triggers)

## Quick start
```bash
uv sync                 # install from uv.lock
cp .env.example .env    # local secrets, LOG_LEVEL (optional); .flaskenv selects development
uv run flask --app luyska db upgrade    # local database: src/instance/luyska.db
uv run flask --app luyska run --debug   # local site, http://127.0.0.1:5000
curl http://127.0.0.1:5000/healthz      # {"status": "ok", "version": …}
uv run pytest           # tests
uv run ruff check .     # lint
```

## Links
- Website: `luyska.com` — domain registered, site not live yet
- Telegram bot: [@luyska_am_bot](https://t.me/luyska_am_bot) — not live yet

## Project docs
- [CLAUDE.md](CLAUDE.md) — project rules and architecture
- [TASKS.md](TASKS.md) — backlog to 1.0
- [CHANGELOG.md](CHANGELOG.md) — release notes
- [docs/design-system.pdf](docs/design-system.pdf) — design system «Dashboard ’69», mandatory for the site, bot, emails and OG images
- [docs/decisions.md](docs/decisions.md) — decision log
- `docs/brand/` — bot avatar (rendered by `scripts/make_bot_avatar.py`)
- [docs/market.md](docs/market.md) — competitors and sources
- `docs/` — original project description (Russian, PDF)

## Security
Report vulnerabilities privately — see [SECURITY.md](SECURITY.md).

## License
Source available, all rights reserved. Apart from viewing and forking on GitHub (GitHub Terms
of Service, D.5), no licence is granted to use, copy, modify or distribute the code.
