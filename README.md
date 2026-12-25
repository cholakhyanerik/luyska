# Լույս կա՞ — Luyska

Per-address alerts about **power, water and gas outages in Armenia** — a website and a Telegram bot.

> Status: **0.3.30 — address directory of Yerevan done; ENA parser under way.** App, `/healthz`,
> logging and migrations (SQLite, PostgreSQL 18) work. ENA's log and planned announcement parse
> and resolve to streets and houses (97 % of the places in 35 real announcements reach exactly
> the right streets), and `flask parse-outages` stores a run (moved, ended and withdrawn outages
> follow the page). No pages yet. Next: the street names still open, then the website.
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
uv run flask --app luyska seed-addresses   # districts and streets → database (safe to repeat)
uv run flask --app luyska parse-outages    # fetch ENA's page, store its outages (every 30 min)
uv run flask --app luyska run --debug   # local site, http://127.0.0.1:5000
curl http://127.0.0.1:5000/healthz      # {"status": "ok", "version": …}
uv run python scripts/run_tests.py      # every test, in parallel (`uv run pytest <file>` for one)
TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/postgres uv run python scripts/run_tests.py  # on PostgreSQL 18
uv run ruff check .     # lint
uv run python scripts/fetch_streets.py  # raw OSM street snapshot → data/raw/ (by hand, rarely)
uv run python scripts/council_namings.py --since 2026-12  # the city council's new street names
uv run python scripts/osm_snapshot.py   # check the snapshot: summary + review list of odd names
uv run python scripts/build_streets.py  # snapshot + data/street_overrides.json → street directory
uv run python scripts/save_fixture.py save --lang hy ru  # today's ENA page → tests/fixtures/ena/
```

## Links
- Website: `luyska.com` — domain registered, site not live yet
- Telegram bot: [@luyska_am_bot](https://t.me/luyska_am_bot) — not live yet

## Project docs
- [CLAUDE.md](CLAUDE.md) — project rules and architecture
- [TASKS.md](TASKS.md) — backlog to 1.0
- [CHANGELOG.md](CHANGELOG.md) — release notes
- [docs/design-system.pdf](docs/design-system.pdf) — mandatory design system «Dashboard ’69»
- [docs/decisions.md](docs/decisions.md) — decision log
- `docs/brand/` — bot avatar (rendered by `scripts/make_bot_avatar.py`)
- [docs/market.md](docs/market.md) — competitors and sources
- [docs/street-sources.md](docs/street-sources.md) — street list source (OSM)
- `docs/` — original project description (Russian, PDF)

## Security
Report vulnerabilities privately — see [SECURITY.md](SECURITY.md).

## License
Source available, all rights reserved. Apart from viewing and forking on GitHub (GitHub Terms
of Service, D.5), no licence is granted to use, copy, modify or distribute the code.

Exception: the street data (`src/luyska/addresses/data/`, `data/street_overrides.json`) is
© OpenStreetMap contributors, under the
[Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/).

The test fixtures in `tests/fixtures/ena/` are excerpts of public announcements of Electric
Networks of Armenia, kept unchanged to test the parser; they are not covered by this notice.
