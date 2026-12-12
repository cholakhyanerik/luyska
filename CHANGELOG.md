# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog 1.1](https://keepachangelog.com/en/1.1.0/) · Versioning: [SemVer](https://semver.org/).

## [0.1.0] - 2026-12-13

### Added
- Project skeleton from `uv init`: Python 3.15, Flask, Flask-SQLAlchemy, Flask-Migrate, psycopg,
  pyTelegramBotAPI, httpx, BeautifulSoup; pytest and Ruff for development.
- `CLAUDE.md` with the 17 project rules, architecture and pointers.
- Path-scoped rules in `.claude/rules/` (python, parsers, i18n, frontend, bot, security, deploy, docs).
- Claude Code skills `/start-task`, `/finish-task`, `/update-deps`.
- Read-only agents `reviewer`, `security-auditor`, `i18n-checker` (session model and effort).
- Hooks: session report (Python / dependency freshness, next tasks), ruff + document limits after
  edits, secret and force-push guard before shell commands.
- `TASKS.md` backlog to 1.0 (102 small tasks in 12 milestones, each with "Done when").
- `docs/decisions.md` (decision log) and `docs/market.md` (competitors and data sources).
- `scripts/clean.py` to remove caches and temporary files.
- Tests guarding repository rules (CLAUDE.md size, rules frontmatter, tasks, changelog, agents)
  and the hook checks.
- GitHub Actions CI: one Ubuntu job (ruff + pytest) with path filters and SHA-pinned actions.
- `.env.example` with the settings the app will read.

### Changed
- Virtual environment rebuilt on system Python 3.15.3 (was 3.15.2).
- uv 0.13.14 → 0.13.15; `uv_build` lower bound raised to 0.13.15; soupsieve 4.1.4 → 4.1.5.

### Security
- `.gitignore` excludes `.env*`, databases and local Claude settings.
