# Decision log

Decisions taken autonomously (CLAUDE.md rule 12). Newest last.
Format: `D-NNN · date · decision` — why; alternatives.

- **D-001 · 2026-12-13 · Repository `cholakhyanerik/luyska`, private.** The planned organisation
  `luyska-am` does not exist and GitHub organisations cannot be created from the CLI. Private,
  because `docs/` holds the business plan. Alternative: public repo (unlimited Actions minutes) —
  rejected for confidentiality; CI is kept lean instead (D-006).
- **D-002 · 2026-12-13 · Default branch `main`.** Matches the configured main branch.
- **D-003 · 2026-12-13 · Repository docs in English** (TASKS, CHANGELOG, README, CLAUDE.md,
  rules, decisions). Rule 7 requires English for most of them; one language keeps it consistent.
  The original Russian PDF stays as is.
- **D-004 · 2026-12-13 · Scope of 1.0 = spec features marked MVP and v2** (power, water, gas,
  map, reports, complaints, partner links). Spec v3 (business/HOA plans, regions, auto-detector,
  data API, ads) comes after 1.0 and only after the validation goals in the spec.
- **D-005 · 2026-12-13 · Versioning:** SemVer; PATCH per task, MINOR per milestone, 1.0.0 at
  launch-ready.
- **D-006 · 2026-12-13 · CI = one Ubuntu job with path filters, concurrency cancel, 5-min
  timeout, SHA-pinned actions.** The owner's private repos share 2 000 free minutes/month.
- **D-007 · 2026-12-13 · Hosting: Flask in a Cloudflare Container behind a Worker; Cron
  Triggers for parsing and notifications; managed Postgres (PlanetScale via Cloudflare or Neon).**
  Keeps the planned stack and Python 3.15; ~$12–17/month. Alternative: Python Workers + D1
  (~$5/month) — rejected: Python 3.14 only, no psycopg/C extensions, 128 MB memory, no
  SQLAlchemy dialect for D1. `.am` is not sold by Cloudflare Registrar → buy locally, DNS on
  Cloudflare.
- **D-008 · 2026-12-13 · Hooks are Python scripts (stdlib only) run with
  `uv run --no-project python … || true`** — works in Git Bash on Windows and sh on
  macOS/Linux; uses the active venv's interpreter when one is set, else the system Python.
  Deliberate blocks are JSON (`permissionDecision: deny` / `decision: block`) with exit 0, so
  any failure of uv, Python or the hook itself fails open instead of blocking every command.
- **D-009 · 2026-12-13 · Language codes `hy`, `ru`, `en`; default `hy`; UI label "AM".**
  ISO 639-1 code for Armenian is `hy`; "AM" is the familiar label for users.
- **D-010 · 2026-12-13 · Market-driven plan changes:** parse ENA's emergency table from the
  start (structured data, basis for the map); position the product as "power at your address"
  plus "everything in one bot", because Veolia Jur already runs its own water bot. Details:
  `docs/market.md`.
