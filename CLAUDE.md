# Luyska — «Լույս կա՞» ("Is there power?")

Website + Telegram bot that warns people in Armenia about **power, water and gas outages at their
address** ahead of time, shows current outages on a map and helps file complaints. Free for
residents; revenue from business/HOA subscriptions and affiliate sales. Start: Yerevan.

- Plan of record: `TASKS.md` · decisions: `docs/decisions.md` · market notes: `docs/market.md`
- Original spec (Russian): `docs/Luyska описание проекта и бизнес-идея.pdf`
- Repo: `github.com/cholakhyanerik/luyska` (public, all rights reserved), branch `main`
  (force push and deletion blocked by a ruleset)

## Rules — numbering matches the owner's list

1. **Python version = system Python.** `.python-version` pins the system minor (3.15; system
   3.15.3). When the system Python changes, update `.python-version`, `requires-python` and CI,
   then `uv sync`. *Why:* one interpreter everywhere, no drift.
2. **Dependencies first.** Each session starts by checking for updates (the SessionStart hook
   reports them). Update with `/update-deps` and adapt the code to new versions. *Why:* security
   fixes and small upgrades instead of painful big ones.
3. **Write optimised code** — no N+1 queries, compiled regexes, reused HTTP clients, indexes,
   caching of static data (details: `.claude/rules/python.md`). *Why:* cheap hosting, fast pages.
4. **New code never breaks old code.** What worked keeps working: tests green, stable URLs / CLI /
   bot commands, additive DB migrations, a regression test for every fix. *Why:* users rely on
   alerts; a silent regression means a missed outage.
5. **`TASKS.md` is the backlog**, Jira/Trello style, tasks as small as possible (≤ half a day,
   each with "Done when"). Every session: update, improve, delete finished tasks. Milestones lead
   to 1.0 (the original plan). *Why:* small tasks finish within one session and show progress.
6. **Bugs found during a task are fixed in the same session**, not filed. New tasks and
   improvements go to `TASKS.md`, which must always be current. *Why:* known bugs never pile up.
7. **After every task:** CHANGELOG, version bump, README, and improve CLAUDE.md / rules — all in
   **English**. `/finish-task` runs the whole routine. *Why:* docs never lag behind the code.
8. **Commit and push after every task, without asking** (`gh` CLI is authenticated; push via SSH).
   Commit message `type(scope): summary (LUY-xxx)` + `Co-Authored-By` trailer. *Why:* every
   finished task is saved and reviewable; no work is lost.
9. **Security is a top priority.** Secrets only in `.env` / Cloudflare secrets; a hook blocks
   commits with secrets and force pushes. Rules: `.claude/rules/security.md`; use the
   `security-auditor` agent. *Why:* the service stores addresses and contacts.
10. **Clean up after push:** scratch files before staging, `uv run python scripts/clean.py` after;
    `git status` clean. *Why:* no junk in the repo or on disk.
11. **Respect the GitHub Actions free minutes:** one lean Ubuntu job, path filters,
    cancel-in-progress, checks run locally first. Details: `.claude/rules/deploy.md`.
    *Why:* the owner's private repos share the free minutes; this repo may go private again.
12. **Autonomy.** Rely on yourself. Ask no one and wait for no answer. Never hand work to the
    user (no "please do X manually"). Do everything needed yourself. If something is unclear,
    choose the most reasonable option, record the decision and why in `docs/decisions.md`, and
    continue. Only what truly needs the owner in person (payments, personal accounts, speaking to
    people on the owner's behalf) is tagged `owner` in TASKS.md and worked around.
    *Why:* work never stalls waiting for answers.
13. **Subagents, hooks, skills** live in `.claude/` (see below). Subagents use `model: inherit`
    and no `effort` field, so they run on the model and effort chosen in the current session.
    *Why:* repeatable routines and automatic checks; one quality level for all agents.
14. **Three languages by default: Armenian (hy, "AM"), Russian (ru), English (en)** — UI, bot,
    emails, SEO. Rules + glossary: `.claude/rules/i18n.md`. *Why:* Armenia's audience reads all three.
15. **Follow the project design; improve UI/UX when possible** — design tokens, mobile-first,
    accessible. Details: `.claude/rules/frontend.md`.
    `docs/design-system.pdf` («Dashboard ’69») is the mandatory design system for the site, bot, emails and OG images; when code and the PDF disagree, the PDF wins.
    *Why:* a consistent, trustworthy product.
16. **Hosting and domains on Cloudflare** — Flask in a Cloudflare Container, Worker + Cron
    Triggers, DNS on Cloudflare. Details: `.claude/rules/deploy.md`. *Why:* the owner runs all
    web projects there.
17. **Keep CLAUDE.md short:** target ≤ 200 lines, hard max 400 (enforced by a hook and
    `tests/test_repo_rules.py`). Only these rules, architecture and pointers. Details go to
    `.claude/rules/*.md` with mandatory `paths:` frontmatter (loaded only for matching files).
    No `@import`, no history (that is CHANGELOG + git). README uses short lists. *Why:* CLAUDE.md
    loads into every session; long files waste context and are followed worse.

## Architecture

```
ENA (power) ─┐
Veolia Jur ──┼─> parsers (cron, every 30 min) ─> PostgreSQL ─> notification service
Gas (news) ──┘                                     │   ▲              │
                                       website (Flask+Jinja)   Telegram bot (webhook)
                                                   └── users: places, "no power" reports
```

- One Flask app (`create_app()`), one repo, shared models: website, bot webhook, parser CLI.
- Stack: Python 3.15 · uv · Flask + Blueprints · Jinja SSR · Flask-SQLAlchemy + Flask-Migrate ·
  PostgreSQL (SQLite locally) · pyTelegramBotAPI · httpx + BeautifulSoup · vanilla HTML/CSS/JS ·
  Leaflet + OSM · pytest · Ruff.
- Production: Docker image (`gunicorn 'luyska.wsgi:production_app()'`) → Cloudflare Container
  behind a Worker; Cron Triggers call `/tasks/*`; managed Postgres; DNS on Cloudflare.

Planned layout (`src/` layout from `uv init`):

```
src/luyska/  __init__.py (create_app) · config.py · extensions.py (db, migrate) · migrations/
             wsgi.py (servers) · version.py · cli.py · health.py · models/ · web/ · bot/ · parsers/
             addresses/ · notifications/ · translations/ · templates/ · static/{css,js,img,fonts}/
tests/       unit + parser tests, fixtures/ with real announcements
scripts/     clean.py, the street directory's fetch, council and edge lists, build, the fixture saver, one-off tools
data/        street_overrides.json (hand-made); raw/ (OSM snapshot, git-ignored)
deploy/      Worker + Cloudflare config
```

## Commands

```bash
uv sync                                   # install exactly from uv.lock
cp .env.example .env                      # local secrets; .flaskenv already selects development
uv run flask --app luyska run --debug     # local site
uv run flask --app luyska db upgrade      # apply migrations
uv run flask --app luyska seed-addresses  # street directory → database (safe to repeat)
uv run flask --app luyska parse-outages   # run parsers once
uv run ruff format . && uv run ruff check .
uv run python scripts/run_tests.py        # every test, in parallel (under a minute)
uv run pytest tests/test_houses.py        # one file or test
TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/postgres uv run python scripts/run_tests.py  # on PostgreSQL (python rules)
uv run python scripts/clean.py            # remove junk (rule 10)
```

## Claude Code setup (`.claude/`)

| What | Where | Purpose |
| --- | --- | --- |
| Skills | `skills/start-task`, `skills/finish-task`, `skills/update-deps`, `skills/triage-report` | `/start-task`, `/finish-task`, `/update-deps`, `/triage-report` |
| Agents | `agents/reviewer`, `agents/security-auditor`, `agents/i18n-checker` | read-only reviews |
| Hooks | `settings.json` → `hooks/*.py` | session report (rules 1, 2, 5, 9: security alerts and reports); ruff + CLAUDE.md/rules limits after edits; secret/force-push guard before Bash |
| Rules | `rules/*.md` (path-scoped) | details per area, see below |

## Where details live

| File | Loads when touching | Covers |
| --- | --- | --- |
| `.claude/rules/python.md` | `src/`, `tests/`, `scripts/`, hooks, `pyproject.toml` | style, performance, compatibility, Windows venv |
| `.claude/rules/parsers.md` | parsers, addresses, fixtures, street data | source formats (ENA, Veolia, gas), street source (OSM), parsing rules, storing a run |
| `.claude/rules/i18n.md` | templates, bot, translations, notifications | languages, typography, glossary |
| `.claude/rules/frontend.md` | templates, static, OG image code | design system summary, a11y, performance |
| `.claude/rules/bot.md` | bot, notifications | webhook, commands, rate limits, message format |
| `.claude/rules/security.md` | `src/`, CI, deploy | security checklist |
| `.claude/rules/deploy.md` | Docker, deploy, wrangler, CI | Cloudflare architecture, Actions budget |
| `.claude/rules/docs.md` | TASKS, CHANGELOG, README, CLAUDE.md, docs, `.claude/` | doc formats, versioning |
