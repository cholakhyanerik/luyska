# Decision log

Decisions taken autonomously (CLAUDE.md rule 12). Newest last.
Format: `D-NNN · date · decision` — why; alternatives.

- **D-001 · 2026-12-13 · Repository `cholakhyanerik/luyska`, private.** The planned organisation
  `luyska-am` does not exist and GitHub organisations cannot be created from the CLI. Private,
  because `docs/` holds the business plan. Alternative: public repo (unlimited Actions minutes) —
  rejected for confidentiality; CI is kept lean instead (D-006). *Visibility superseded by D-011.*
  *2026-12-14: the owner created the organisation `luyska-am` in the web UI (the API cannot create
  one on github.com); it is reserved, free plan, owner is admin. The repository stays at
  `cholakhyanerik/luyska`; moving it is optional and would update CLAUDE.md and the deploy rules.*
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
  (Since D-011 this repo is public and its standard-runner minutes are free; CI stays lean.)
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
- **D-011 · 2026-12-13 · Repository made public at the owner's request; no licence — all rights
  reserved.** Before the switch: secret scan of every tracked file and the full history (one
  commit) found nothing; commits use the GitHub noreply email; the spec PDF and market notes
  (prices, targets, launch plan) became public knowingly. No licence file: without one the code
  is source-available only, which keeps every option open for the paid business/HOA plans.
  Alternatives: MIT (lets anyone run a competing copy), AGPL-3.0 (copyleft, but still allows
  hosted clones) — the owner can choose one later. CI stays lean (rule 11) even though public
  repos get free standard-runner minutes.
- **D-012 · 2026-12-13 · GitHub security settings for the public repo:** secret scanning with
  push protection; Dependabot alerts without auto-PRs (fixes go through `/update-deps`; LUY-104
  puts open alerts into the session report); private vulnerability reporting (`SECURITY.md`,
  no response-time promise and no unregistered names — both would speak for the owner);
  workflow runs from all outside contributors need approval; Actions allow-list
  (`actions/checkout`, `astral-sh/setup-uv`) with SHA pinning required; ruleset "Protect main"
  blocks force push and deletion (direct pushes stay allowed, rule 8). Why: rule 9 — the service
  will store addresses and contacts. Not enabled: non-provider secret patterns and validity
  checks (GitHub kept them off — paid feature; the pre-commit hook covers DSNs), CodeQL (adds a
  weekly scheduled run, against rule 11).
- **D-013 · 2026-12-13 · The `luyska` console script stays a short pointer to the Flask CLI;
  all commands run as `flask --app luyska …`.** LUY-001 requires the script to keep working.
  Making it an alias of the Flask CLI (`FlaskGroup`) would change its exit code with no
  arguments from 0 to 2 (Click 8.2+ treats a bare group as a usage error). Alternative: the
  alias with a custom no-argument callback — more code for no current need.
- **D-014 · 2026-12-14 · Design system «Dashboard ’69» (`docs/design-system.pdf`, v1.0) is
  mandatory for the site, bot, emails and OG images; dark theme only; Google Sans is the only
  font.** The owner's decision; when code and the PDF disagree, the PDF wins. Why dark only:
  people check during an outage, at night and on battery — a dark, low-glare UI with no large
  bright areas, and one palette to test instead of two. Why Google Sans: one open-licence family
  (SIL OFL 1.1) draws Armenian, Cyrillic and Latin as one design; weights 400/500/700,
  self-hosted woff2 subsets (LUY-107). It has no Armenian ․ (U+2024), so abbreviations use a
  period (պող., փ.). Fallback, if Google Sans cannot be used (licence or brand concerns — Google
  uses it in its own products): Noto Sans + Noto Sans Armenian joined as one family by
  `unicode-range`; tokens stay the same. Supersedes the light/dark plan of LUY-034.
  Alternatives: light + dark via `prefers-color-scheme` (the old LUY-034) — rejected by the
  owner; Noto Sans from the start — kept as the fallback.
- **D-015 · 2026-12-14 · Where the design system PDF contradicts itself, its written rules beat
  its samples; departures are logged here until the owner issues a new PDF version.** The PDF
  is not editable in the repo (no source), so "update the PDF in the same change" is not
  possible. Two conflicts found: (1) the sample CSS on p. 27 gives buttons a 1 px focus line,
  paragraph links no solid line on focus, the current menu page a 1 px line and touch no
  `:active` line — p. 15 requires the same 2 px / 1 px line on hover, focus and `:active`, so
  LUY-034 follows p. 15; (2) the bot alert order: p. 23 (answer · place · when · kind + source,
  also the owner's bot rule) beats the general tone line on p. 24 ("status, time, place"); emails
  carry the same content as the alert. Also: "only tokens" excepts media-query breakpoints, and
  emails / OG images reuse the token values because they cannot read CSS variables.
  Alternatives: copy p. 27 as is (ships the focus bugs); wait for a new PDF (blocks LUY-034).
  *Superseded by D-016.*
- **D-016 · 2026-12-14 · Design system PDF v1.0.1 resolves the contradictions of D-015; D-015 no
  longer applies.** The owner issued v1.0.1 (SHA-256
  `817b68abc2ebbf7cad86a2cedc5f0f6174ab8620640d7b78c7468d1bc06fac0b`), which fixes the PDF
  itself: p. 27 draws The Line on hover, `:focus-visible` and `:active` — 2 px for menu links, the
  current page and buttons, paragraph links solid on focus, no line on disabled elements; p. 24
  uses the bot order (answer · place · time · source); p. 28 lists the "only tokens" exceptions
  (media-query breakpoints, emails, OG images). Code and rules now cite the PDF pages directly
  (LUY-034: pp. 15 and 27). Departures found later are still logged here until the next PDF
  version (one so far: D-017). Alternative: keep D-015 in force — the PDF itself now fixes the
  conflicts it covered.
- **D-017 · 2026-12-14 · Emails use the bot order; the p. 23 email sample (v1.0.1) puts the time
  before the place, and its own caption ("Same order as the bot") and p. 24 win.** Email body:
  answer · place · when · kind + source. The sample's overline (day · date), dark 600 px layout,
  one button and per-place unsubscribe footer stay. Why: one order on every channel (p. 24) —
  people compare the email with the bot alert; the PDF's caption states the rule, the sample only
  illustrates it. Alternative: copy the sample as is — two orders across channels. Ends when a PDF
  version with a matching sample is issued. *Superseded by D-018.*
- **D-018 · 2026-12-14 · Design system PDF v1.0.2 resolves D-017 and six more inconsistencies;
  D-017 no longer applies.** The owner issued v1.0.2 (SHA-256
  `4a9493c5f29299e7b4b381d62dd60bb2bc2ec28b63c4c8069213ade0fa9b87e4`; p. 2 lists six of the
  changes, the «ՀԷՑ» chip removal shows only on p. 20 itself):
  (1) p. 23 — the email sample uses the bot order (answer · place · time · kind + source), which
  ends D-017; (2) p. 24 — that order is binding for alerts (bot and email), not for every text;
  pages lead with the answer; (3) pp. 13, 20 — one primary button per screen; the header's
  «Ստուգել հասցեն» is a secondary (outline) button, optional, absent on the home page; (4) p. 20
  — the «ՀԷՑ» chip is gone, so the Restored chip style means only a state (the source stays
  text); (5) p. 21 — the phone gauge is 220 px; (6) p. 10 — uppercase only for short labels of at
  most four words (was three); (7) p. 12 — the wordmark's minimum is a 16 px font size (was
  "15 px tall"). Why: the PDF wins over code (rule 15), so the repo follows each new version at
  once; rules, the reviewer agent and tasks (LUY-035, LUY-036, LUY-038, LUY-061) now cite the PDF
  pages directly; one departure stays open (D-019). Alternative: keep D-017 as a standing
  override — the PDF itself now says the same, two sources would only drift.
- **D-019 · 2026-12-14 · No «Ստուգել հասցեն» header button on the home page, although the
  v1.0.2 menu samples show one.** The p. 13 desktop sample (`luyska.am/hy`, home hero) and the
  p. 14 phone menu panel over the home screen end the header with «ՍՏՈՒԳԵԼ ՀԱՍՑԵՆ»; the p. 13
  text ("pages other than home may add a secondary «Ստուգել հասցեն» button") and p. 19 ("No CTA
  here: the hero field is the CTA") say the home page has none. The written rule wins: one
  primary action per screen, and on home that is the address form (LUY-035, LUY-036, LUY-108).
  Why: the samples only illustrate the menu, the text states the rule, and the v1.0.2 change log
  (p. 2) names exactly this rule. Alternative: copy the samples — two "check address" actions on
  one screen. Ends when a PDF version with matching samples is issued. *Superseded by D-020.*
- **D-020 · 2026-12-14 · Design system PDF v1.0.3: an order of authority inside the PDF; D-019
  is resolved and no longer applies.** The owner issued v1.0.3 (SHA-256
  `6af6264d567f0d734c8513f35b4f26a140767ecb182186a3cff751fe3cbb7791`). p. 2: written rules →
  `tokens.css` and base CSS (pp. 26–27) → mockups; sizes, colours and copy come from the rules,
  the tokens and the strings table (p. 24), never from a mockup. Also aligned: p. 13 — the menu
  sample is a district page (`luyska.am/hy/yerevan/kentron`), not home; p. 14 — the phone menu
  has no «Ստուգել հասցեն», which ends D-019; pp. 13–14, 21 — the ban covers navigation
  sidebars, side drawers and bottom navigation bars only, so the phone result's two-button
  action bar and the map's panel / bottom sheet (p. 22) are allowed; p. 22 — the headers carry
  «Մուտք» like every other header (on phones it sits in the ՄԵՆՅՈՒ panel, p. 14); p. 24 — new
  strings `place.follow_short` «Հետևել» and `report.no_power_short` «Լույս չկա»; p. 23 — email
  wordmark 16 px; p. 17 — home hero address field 64 px. Consequences: a D-entry is needed only to
  depart from a written rule (or the tokens / base CSS); a mockup that differs from a rule is not
  a departure — follow the rule, log nothing. No departure is open. Choices within the rules:
  p. 17's control heights 40, 56 and 64 have no token on p. 26 (48 is `--tap`), so LUY-034 adds
  them — values from the rule, names ours; the phone menu panel never shows «Ստուգել հասցեն» —
  p. 13 only allows it on pages other than home ("may"), the p. 14 sample leaves it out, and the
  phone header holds just the wordmark and ՄԵՆՅՈՒ (p. 21); strings the p. 24 table lacks (menu
  items, sign-in «Մուտք», close, share) are written from the glossary in hy/ru/en, mockup text
  is only sample data; «Մուտք» joins the header with site login (LUY-054) and Report joins the
  phone action bar with reports (LUY-084), so 0.5.0 pages ship no dead links. Why: the PDF now
  states the precedence that D-015, D-017 and D-019 had to settle case by case, so this log keeps
  only real departures. Alternative: keep one entry per mockup/rule difference — noise that each
  new PDF version would retire again.
- **D-021 · 2026-12-14 · `/healthz` is a liveness check in its own blueprint without a URL
  prefix; it touches no database or network, sends `Cache-Control: no-store`, and reports the
  version from package metadata (`0+unknown` if the project is not installed).** Why: the
  container healthcheck, the Worker and the uptime monitor (LUY-065, LUY-066, LUY-072) need a
  stable, cheap path that the site's language prefixes (LUY-033) never move; a database ping
  would make the platform restart a healthy process whenever Postgres hiccups; an edge-cached
  answer would hide a dead container; the fallback keeps the check answering when run from a
  bare source tree, and LUY-065 asserts the real version in the image. Accepted risk: the
  version is public anyway (D-011), but `/healthz` shows which one is *running*, so a pushed
  security fix is visible before it is live — LUY-071 keeps that gap under an hour; no caller
  needs the version, so drop it from the body if the gap cannot be kept short. Alternatives: a route on the `web` blueprint (moves with the
  language prefixes); a readiness check with a DB ping — add a separate `/readyz` if a caller
  ever needs one.
- **D-022 · 2026-12-14 · Dependency audit = `uv audit --frozen --preview-features audit-command`;
  never a bare `uvx pip-audit`.** The security audit of LUY-002 found that the documented
  `uvx pip-audit` audits pip-audit's own tool environment (28 packages, none of Flask, psycopg
  or pyTelegramBotAPI), so it never checked the project. `uv audit` (uv 0.13) reads `uv.lock`
  and checks all 44 locked packages on every platform at once (Windows-only colorama and
  non-Windows gunicorn alike) against OSV, with no export step. It is marked experimental;
  the `/update-deps` skill keeps a fallback: `uv export` → strip platform markers →
  `uvx pip-audit -r … --no-deps --disable-pip`, which gave the same result (0 vulnerabilities,
  44 packages). Alternatives: only the export pipeline (more steps, two tools); `pip-audit
  --path .venv/…` (Windows venv, misses gunicorn).
- **D-023 · 2026-12-14 · Settings: `LUYSKA_ENV` = development | testing | production, unset =
  production; servers start only through `luyska.wsgi:production_app()`; the `flask` CLI reads
  `.env` / `.flaskenv` through python-dotenv as a dev dependency; the committed `.flaskenv`
  selects development.** Why: a server that misses the variable must fail closed — production
  refuses a missing, short, low-variety or repository-known `SECRET_KEY` (the dev, test and
  `.env.example` keys are public), a non-PostgreSQL `DATABASE_URL` (the container disk is wiped)
  and `FLASK_DEBUG` on (Flask copies it into `DEBUG` even under gunicorn) — and lists every
  problem at once without echoing a value. A wrong `LUYSKA_ENV` on a server is caught by the
  production-only entry point instead of silently running on a public key. python-dotenv stays
  out of the production image (`--no-dev`), so no stray `.env` is read there; `.flaskenv` holds
  only public values, keeps a fresh clone working without any setup (rule 4: `flask --app
  luyska run` worked before this change) and stops Flask's search of parent folders for another
  project's `.flaskenv`. `testing` ignores the environment (in-memory SQLite, no tokens) and
  `tests/conftest.py` pins it before any fixture. Bare `postgres://` / `postgresql://` get the
  psycopg 3 driver. `PREFERRED_URL_SCHEME` is not set: it has no effect inside a request, so
  external links will come from a configured `SITE_URL` (LUY-113). Alternatives: default to
  development (fails open on a server); always require `LUYSKA_ENV` (a fresh clone fails); one
  config class per environment read at import (env changes in tests would need reloads); read
  `.env` in `create_app()` (tests and servers would read a developer's file).
- **D-024 · 2026-12-14 · Database setup: LUY-007 before LUY-004; one `db` with a naming
  convention and a UTC type map; migrations inside the package with our own `env.py`; local
  SQLite in the Flask instance folder; SQLite foreign keys on, except while migrating.** LUY-004's
  `db` fixture needs the extension, so the dependency went first (LUY-004 now `Depends:` it).
  Naming convention: Alembic and SQLite batch mode can alter only named constraints; index names
  list every column (`ix_<table>_<cols>`), since first-column-only names collided for
  (street) vs (street, time). `Mapped[datetime]` → `DateTime(timezone=True)` keeps the "store
  UTC" rule by default. `luyska/migrations/` ships in the wheel, so `flask db upgrade` works from
  any directory and in the image (LUY-069). `env.py` departs from the Flask-Migrate template:
  Alembic's logging config applies only when nothing configured logging (the template rewires the
  root logger of a running app); the URL with its password is not copied into Alembic's config;
  on SQLite foreign keys are off during migrations, because a batch rebuild's DROP TABLE
  cascade-deleted child rows while the upgrade exited 0, and `foreign_key_check` fails the run on
  orphans. Foreign keys are on for every SQLite connection (in every transaction mode) so tests
  match PostgreSQL. Local file: relative `sqlite:///luyska.db` under `app.instance_path`
  (`src/instance/` for the editable install) — Flask's own convention, git-ignored. Revision
  files are ruff-clean on creation (post-write hooks) and named by time. Alternatives: migrations
  at the repo root (lost from the wheel, cwd-dependent); the template `env.py` as generated (the
  bugs above); an absolute local DB path (machine-specific).
- **D-025 · 2026-12-14 · Test database fixtures: one session-wide app on in-memory SQLite; per
  test, the app's engine entry points at one connection holding an outer transaction, and
  Flask-SQLAlchemy's own session joins it with `join_transaction_mode="create_savepoint"`;
  only that app opens SQLite with `autocommit=False`; `client` always runs inside `db`.** Why:
  Flask-SQLAlchemy 3.1's `Session.get_bind` ignores a session-level bind, and a plain
  replacement session differed from production (thread scope instead of app-context scope, no
  `first_or_404`, closed by nested app contexts); swapping the engine entry keeps the real
  session and makes `db.engine` the test's connection, so `sa.inspect(db.engine)` no longer
  rolls back the test's rows and `db.engine.connect()` fails loudly. In SQLite's legacy mode the
  outermost SAVEPOINT commits on release; `autocommit=False` (PEP 249, Python 3.12+) makes it
  nest — scoped to the fixture app so migration tests keep the dev CLI's mode. Route commits
  in `client`-only tests would otherwise persist for the whole run. Alternatives: a fresh
  database per test (slower, and the schema must be rebuilt); the documented
  `isolation_level=None` + `BEGIN` event recipe (two engine listeners for the same effect).
- **D-026 · 2026-12-14 · Domain `luyska.com` on Cloudflare Registrar instead of `luyska.am`.** The
  owner's decision. Registrar, DNS and hosting stay in one Cloudflare account at cost price, with
  no Armenian registrar, nameserver switch or DNSSEC hand-over. `luyska.com`, `.net` and `.org`
  were unregistered on 2026-12-14 (RDAP 404). Supersedes the domain part of D-007. Trade-off:
  `.am` signals a local service; the site still speaks Armenian first. Mockups in the design
  system show `luyska.am` — sample data, not a rule (D-020), so code uses the configured domain.
  Alternatives: `luyska.am` (the original plan; can still be added later as a redirect); both
  at once (more cost and renewals before there are users).
  *2026-12-14: registered by the owner (the first attempt failed at Cloudflare and was
  refunded); expires 2027-12-14, auto-renew on, transfer lock on, nameservers
  `guy`/`sreeni.ns.cloudflare.com`, DNSSEC enabled (zone signed, DS pending at the registry);
  @luyska_am_bot linked to it for the Login Widget.*
- **D-027 · 2026-12-14 · Bot @luyska_am_bot: public profile texts live in the repo and are set
  through the Bot API (`scripts/set_bot_profile.py`), Armenian as the default language; groups
  off; the token only in the local `.env` (Cloudflare secret at deploy).** Why: texts in
  BotFather are invisible to review and to the i18n check, and they must say the bot is not live
  yet; per-language texts reach Russian and English Telegram users, who are most Armenian users
  (Telegram has no Armenian interface), so the ru/en texts carry the brand «Լույս կա՞» and
  `/start` will ask for the language (LUY-048). The first token was revoked after it appeared in
  a chat. Ruff's RUF001 (look-alike letters in strings) is off: hy/ru text in strings is
  intended; docstring and comment checks stay on. Alternatives: texts typed in BotFather (no
  history, one language); the bot's name per language (`setMyName` is heavily rate-limited).
- **D-028 · 2026-12-14 · Logging: plain-text lines through one console handler on the root
  logger, set up in every `create_app()` (`luyska/logs.py`); servers (`production_app()`) write
  to stdout, the CLI and the dev server to stderr; the app logs each request itself (method,
  path without query string, status, duration; `/healthz` at DEBUG); a formatter escapes and
  masks as a safety net; production SQLAlchemy runs with `hide_parameters=True`.** Why: the
  container's stdout is the log Cloudflare keeps (Workers Logs, billed per line since
  2026-12-01, so the healthcheck stays out at INFO); on stdout in the CLI, log lines would land
  inside `flask db upgrade --sql` scripts and `flask db current` output (stderr is where
  Alembic logged before). Query strings carry searches, emails and magic-link tokens, so only
  the path is logged, and policy keeps personal data out of paths. One record = one line:
  control characters (also bidi controls and lone surrogates) are escaped, colour codes dropped,
  and traceback lines start with `  | `, so user text in a path or an exception message can
  neither fake a record nor send terminal escape sequences. Masking (emails, URL credentials,
  bot tokens, the values PostgreSQL quotes: `Key (…)=(…)`, `Failing row contains (…)`,
  `invalid input …: "…"`, `parameter $1 = '…'`, `out of range`, `malformed … literal`, JSON
  `Token "…"`; a `Key` ending is PostgreSQL's only at the end of the line) also covers
  tracebacks; `hide_parameters` removes bound parameters (emails, Telegram ids) at the source
  in production, while
  development keeps them for debugging. Every pattern is anchored or bounded (linear time; the
  first email pattern took 90 s on 200 000 characters under the handler lock) and a record is
  cut at 32 KB. `LOG_LEVEL` always wins (the `luyska` logger is pinned to it; Flask would switch
  a debug app to DEBUG on first use); loggers that print URLs or payloads (`httpx`, `httpcore`,
  `urllib3`, `sqlalchemy`, `psycopg`) stay at WARNING or above; console handlers from
  `basicConfig()` or libraries (pyTelegramBotAPI adds a raw stderr one) are removed, so each
  record is printed once, masked; the dev server's own request lines (client IP, query string)
  are dropped. Gunicorn's access log stays off; its error log gets the formatter in LUY-065.
  Found by the reviewer and security-auditor agents before the first commit. Alternatives: JSON
  lines (Workers Logs indexes JSON, but plain text reads well locally and in `wrangler tail`;
  switch if queries need fields); stdout for every process (breaks CLI output); gunicorn's
  access log (client IPs, query strings); structlog (a dependency for what the stdlib does);
  masking every long number as a possible Telegram id (would mangle counts and sizes).
- **D-029 · 2026-12-15 · Time: one module `luyska/times.py` (UTC storage, `Asia/Yerevan`
  display, Yerevan "today"/"tomorrow", day spans, dd.mm.yyyy and 24-hour formatting with the
  en dash), a column type `UtcDateTime` behind every `Mapped[datetime]` that converts to UTC
  on write, refuses naive values and returns aware UTC on read, `tzdata` as a direct
  dependency on every platform, and migrations that render the type as
  `sa.DateTime(timezone=True)`.** Why: SQLite (tests, local) keeps no zone, so an aware 10:00
  Yerevan was stored as 10:00 and read back naive — four hours off, and comparing it with an
  aware `now` raises; PostgreSQL returns TIMESTAMPTZ in the session's `TimeZone`, which a
  managed provider may set. Converting at the column makes both databases hand Python the
  same values; SQL-side date functions still differ (session zone vs UTC text), so they are not
  used on these columns (`.claude/rules/python.md`). A `timedelta` operand stays an interval.
  Naive values are refused, never guessed, because a parser handing over Yerevan wall time as
  naive would shift every alert. `tzdata` was only a Windows-only transitive dependency of
  psycopg; as a direct one the zone works on any base image (zoneinfo prefers the system
  database and falls back to the package), and the zone loads at import so a missing database
  stops the app at startup. An outage ending at the next midnight prints as `24:00` (it stays
  on its day); spans across days print a date at each end. Day names (today, tomorrow,
  weekdays) are i18n strings and wait for LUY-033. Alternatives: plain `DateTime(timezone=True)`
  plus a helper at every read (easy to forget); storing naive UTC (`timezone=False`; loses the
  guarantee in PostgreSQL); a fixed `+04:00` offset (breaks if Armenia changes its rules);
  pendulum or arrow (a dependency for what the stdlib does); `tzdata` only on Windows (the task's
  first wording; works, but the zone would then depend on the image having
  `/usr/share/zoneinfo`).
- **D-030 · 2026-12-15 · Security in the session report: `gh api --paginate --jq` counts open
  Dependabot alerts, GitHub advisories against each SHA-pinned Action (version from its
  `# vX.Y.Z` comment) and private vulnerability reports (repository advisories in `triage`,
  shown as `?` unless the token has admin rights); all calls run in parallel with the local
  checks (8 s cap each); a failed call shows `?` and never blocks the session; open items are
  `Rule 9:` lines, so the header no longer says "current"; reports are an owner task: no
  Claude session reads their text until a sandboxed `/triage-report` exists (LUY-118).** Why:
  rule 9 and D-012 (alerts without auto-PRs need a place where they are seen). The dependency
  graph reads `uv.lock` (transitive packages too) but records Actions by commit SHA, and
  advisories match only version numbers, so Dependabot never alerts on SHA pins — hence the
  advisory lookup by the comment's version, per pin (one Action may be pinned at two versions);
  a `uses:` line the parser cannot read is counted and reported, never skipped. A pin counts
  only when its SHA is the commit of its comment's release tag (LUY-119: `refs/tags/vX.Y.Z` or
  `X.Y.Z` in parallel, SHA media type so a large release is one small answer; HTTP 404/422 =
  no such tag, any other failure = unknown and only `?`); a short `# v4` is a moving tag and
  never trusted; a mismatch may be a stale comment or a tag moved upstream (a compromise), so
  `/update-deps` checks which before touching the pin and never re-pins to a moved tag.
  Without admin rights GitHub answers `[]` for the
  report list instead of refusing, so the admin flag is checked first. The report is Claude's
  context in a public repo, and anyone with a GitHub account can file a report: `--jq` keeps
  titles, summaries and descriptions inside gh, printed fields must match strict patterns
  (ecosystem `pip` or `actions`, package and version patterns, GHSA ids, four severities), and
  the hint never points at a report body. A report asks for reproduction steps and a proof of
  concept, so an instruction in it looks legitimate; a session that read it has Bash, push
  rights and the owner's token. Hooks also stop Windows from running `gh.exe` / `uv.exe` /
  `git.exe` from the working directory (`NoDefaultCurrentDirectoryInExePath`). Found by the
  reviewer and security-auditor agents before the first commit. Alternatives: GraphQL
  `vulnerabilityAlerts` (one call, no advisories or Actions); pinning Actions by tag so
  Dependabot sees versions (tags can be moved — SHA pins are required, D-012); showing report
  titles (convenient, but injectable); triage by Claude now (needs the read-only subagent of
  LUY-118 first).
  *2026-12-15: report triage superseded by D-031 (`/triage-report`).*
- **D-031 · 2026-12-15 · Vulnerability reports are triaged only with `/triage-report`:
  `scripts/triage_report.py <GHSA id>` fetches the report into memory (never saved or printed),
  sends its summary and description on stdin to a separate `claude -p` run with no tools, no
  setting sources, no MCP servers and no session file, in an empty temporary folder, with the
  answer forced into a JSON schema, and prints only what passes: form fields (state,
  severity, CWE ids, packages that are in `uv.lock` or our workflows) and from the reader
  tracked paths, our own route patterns (never the reported path, never requested), CWE ids
  and one impact class; the session then confirms the claim with its own regression test;
  fixes are worded neutrally (commit, CHANGELOG, test names, comments, decisions) until the
  owner publishes the advisory; advisory state, credits and replies stay `owner`.** Why: D-030
  — a report is outsider text in a session with Bash, push rights and the owner's token, and
  it asks for reproduction steps, so injected instructions look legitimate. The first design
  (a `Read`-only subagent whose reply the session saved for a checker) was rejected by the
  reviewer and security-auditor agents before the first commit: a subagent's reply enters the
  session before any check, so an obeying reader could relay the report or, through `Read`,
  local secrets; the `--out` folder guard had Windows bypasses (`\\?\` paths, trailing
  spaces); a free-text package name and any path under `/static/` passed as "checked". The
  separate process sees nothing but stdin and can do nothing, and the session sees only the
  script's output. The re-check found that Claude Code attaches any `@path` named in the input
  even with no tools, so every `@` becomes a fullwidth `＠`, and that claude.ai connectors
  load in the background, so `ENABLE_CLAUDEAI_MCP_SERVERS=false`; the repository is fixed
  in the fetch (gh would prefer an `upstream` remote). `--bare` would skip more, but it needs an API key (the owner signs in
  with OAuth). Alternatives: the owner triages every report by hand (safe, but stalls fixes,
  against rule 12); a deterministic parser only (reports put the location in free text);
  permission deny rules for the subagent design (narrows, but the reply still reaches the
  session).
- **D-032 · 2026-12-15 · Address directory schema (LUY-008): names in `name_hy` (required),
  `name_ru`, `name_en`, each with a normalised copy `norm_*` that the model keeps in step on
  ORM writes (`@validates`), that bulk writes take from `name_columns()`, and that CHECKs keep
  present and non-blank; indexed per language
  behind the lookup scope (`city_id` for districts and streets); other spellings of a street in
  `street_alias`, one row per normalised form, without repeating the street's own names; a Latin
  `slug`, unique per city, as URL part and seed key; streets ↔ districts many-to-many; Python
  enums as `VARCHAR(32)` + a named CHECK constraint, never PostgreSQL enum types; a base
  normaliser now; each model task ships its own migration, and one generic test walks every
  migration up and down step by step (LUY-012 done with it).** Why: lookups compare normalised
  text, so stored norms must come from the same function as the searched text. The reviewer
  agent showed that a column default covers only INSERTs without a norm: Core and bulk writes
  skipped cleaning (blank names stored as `""`, so an empty token matched every street), and
  ORM `update()`, bulk UPDATE by primary key and an upsert's `set_` left norms stale. Hence one
  helper for every bypassing write and CHECKs (`norm <> ''`, name and norm both NULL or both
  set) that hold on both databases; a stale norm stays undetectable, so the rules name every
  path. Alembic compares no CHECK constraints, so a test compares a migrated database's CHECKs
  with the models' (a new enum member without a migration would pass every other test and fail
  in production). Per-language columns keep display names typed
  and simple; aliases hold only what the directory lacks (old names, ENA spellings,
  transliterations). LUY-039 URLs (`/hy/yerevan/kentron/baghramyan`) and LUY-016's idempotent
  seed both need a stable key. Streets cross district borders (LUY-015). Native enums need
  `ALTER TYPE`, cannot drop a value and do not exist in SQLite; a CHECK constraint behaves the
  same on both. The base normaliser (NFKC, case folding, «ё», «և» → «եվ», spaces) has to exist
  before any norm is stored: without the «և» rule «Երևան» and ENA's «ԵՐԵՎԱՆ» differ; LUY-017
  adds street-type words, initials and ordinals, and the seed re-computes norms after a change.
  One initial migration after LUY-011 (the old LUY-012) would have left models without a
  migration for three tasks, failing `flask db check` and its test (rule 4). Alternatives: every
  spelling, official ones included, in one alias table (one index, but the street's names twice,
  to keep in sync); norms only in memory (no database lookups for the admin page and seed);
  native enums; a street-type column (deferred: names keep the type word, LUY-017 strips it for
  matching).
- **D-033 · 2026-12-15 · Outage schema (LUY-009): `ends_at` optional (after `starts_at` when
  set); house ranges as inclusive integers `house_from`–`house_to` plus the announcement's text
  in `house_text`; the target level follows from the columns that are set (city always,
  district, street, houses), with `whole_street` derived, not stored; `source_url` limited to
  `http(s)://` by the ORM and a `substr()` CHECK; `raw_text` keeps its `language`;
  `created_at` / `updated_at`.** Why: ENA's emergency log gives only a start time, so a
  required end would force an invented one. Range matching ("is house 12 inside 1–15?",
  LUY-038) needs numbers, while «30Ա» or «1/2» need the original form; parity of ranges
  (odd/even sides) is left to the house-number parser (LUY-020), as an additive column if the
  announcements need it. A stored `whole_street` or `level` would repeat what `street_id` and
  `house_from` already say; CHECKs refuse the impossible combinations instead. The site renders
  `source_url` as a link, and Jinja's escaping does not stop a `javascript:` URL; LIKE was
  avoided because SQLite's LIKE ignores case and psycopg doubles `%` in DDL. ENA publishes hy
  and ru pages, so the language says which one `raw_text` is. District pages show the last
  update time (LUY-040) and upserts change times (LUY-028). Alternatives: text house numbers
  only (no range matching); a `level` enum column (redundant, could disagree); one target row
  per house (lists such as «1-15» would explode and lose their wording). The reviewer agent
  found that the documented day query (`end > start_of_day`) silently drops open-ended outages;
  the rule now says how to query and show them, and LUY-024 decides when they expire (ENA never
  publishes an end). A house text also needs a street: a resolver that lost the street would
  otherwise alert the whole city.
- **D-034 · 2026-12-15 · Accounts (LUY-010): table `user_account` (model `User`) with
  `telegram_id` (BIGINT) and `email`, both unique and nullable, at least one set; emails ASCII
  only (WHATWG local-part characters minus `/` and `=`, LDH domain labels, an IDN domain in
  punycode), lower-cased by `normalize_email` on every ORM write and lookup, backed by
  `CHECK (email = lower(email))`; an email is stored only once its owner clicked a magic link,
  and mail goes to the stored address; `active` is the account-wide alert switch, and a
  blocked bot is a separate Telegram-only mark (LUY-060); `Place` derives its level (city,
  district, street, house) from the columns set, as `OutageTarget` does, keeps `house` as the
  user's text, has one boolean column per `Utility` (at least one set) and the `evening` /
  `morning` slot flags; labels are 24 characters, one line, without invisible or
  direction-changing characters; every foreign key to `user_account` cascades.** Why: `user`
  is reserved in PostgreSQL, where `SELECT … FROM user` silently reads the session user. Telegram
  ids pass 2³¹. Sign-in by Telegram, email or both on one row is LUY-056's single account. The
  security-auditor agent showed that the first email check (anything without spaces around one
  "@") let `x,victim@…` and `a<victim@…>.com` reach a `To:` header as other recipients, let
  the Kelvin sign lower-case onto `kate@…` (another account's key) and let look-alikes create
  twin accounts; ASCII makes `lower()` the same on SQLite and PostgreSQL, so a CHECK can back
  it, and the log masking (`luyska.logs`) now covers exactly the accepted characters. An
  unverified stored email would let a stranger pre-claim an address: the unique constraint
  then routes the owner's sign-in links into the stranger's account. The reviewer agent showed
  that clearing `active` on a Telegram 403 would also stop email alerts of a linked account,
  with nothing to turn them back on — a silent missed outage. A stored level would repeat what
  `street_id` and `house` say (D-033); house numbers are compared in Python after the indexed
  street lookup (few places per street), so parser fixes (LUY-020) apply without a data
  migration. Booleans per utility are portable, indexable and typed; a test fails when a new
  `Utility` member has no column. Inline button labels are at most 24 characters (bot rules,
  design system p. 23); widening later is additive, shrinking is not. An RLO in a label
  reorders the alert line, and «21» plus a zero-width space would never match house 21. Alternatives: table
  `users` (breaks the singular convention) or a quoted `user`; a `place_utility` association
  table (a join per match); a bitmask (opaque in SQL); Unicode emails with IDNA (look-alikes,
  differing `lower()`); an `email_verified_at` column (stores third-party addresses, worse for
  data minimisation); a stored `level` enum; a numeric `house_number` column now (added
  additively if matching needs it).
- **D-035 · 2026-12-15 · Alerts, reports, complaints, unparsed lines (LUY-011): `Notification`
  is the alert's idempotency key — unique (place, outage, channel, slot, announced start),
  claimed by inserting before sending, then `sent_at` or `failed_at` (never both), a partial
  index on open alerts, no user column; `Report` keeps account, utility (no default), kind,
  city and street (no house, no saved place) and the time, indexed for the rate limit, the
  street threshold and the map's last hour; `Complaint` keeps addressee (enum ahead of
  LUY-089), language, a cleaned body of at most 5 000 characters, a status (draft, sent,
  answered) and the outage (SET NULL); `UnparsedLine` keeps the line's text (at most 2 000
  characters), reason, source, a parser-computed unique hash, an optional outage (CASCADE)
  and `resolved_at`, with a partial index on open lines; everything that points into a
  user's data cascades (a test walks the closure); stored complaint bodies will keep
  placeholders for name, apartment and account number (LUY-090); log masking takes
  PostgreSQL's DETAIL and CONTEXT from the exception chain.** Why: the reviewer agent showed
  that a key without the announced start drops every alert for an outage ENA moves (LUY-028
  keeps its id) — a silent missed outage; that a row neither sent nor failed must be found
  without a scan and a Telegram 400 must not be retried forever; that a default utility lets a
  "no water" report feed the power map. The address result page reports one-off addresses,
  so a report holds its street, not a `Place`; the map and threshold work per street, so the
  house is not kept. The place gives the user, so a user column would repeat it. A line from a
  planned announcement lacks its district header, so LUY-102 re-parses the outage's text
  instead of storing a fragment. The security-auditor agent reproduced a leak: PostgreSQL's
  "Failing row contains (…)" keeps the newlines of a value, and the line pattern stopped at the
  first one, printing the rest of a complaint body — exact strings from `diag` close it for
  any value; it also showed that complaint bodies would hold names and account numbers
  forever (hence placeholders), that three free email accounts could fake an outage (LUY-085
  counts accounts with Telegram or a place on the street), that a SET NULL key could keep
  personal text after deletion (allow-list, empty), and that NUL fails PostgreSQL inserts.
  An edit also wrote a regex's `\u` escapes as the invisible characters themselves; a repo
  test now refuses them in tracked files. Alternatives: `user_id` on notifications (spec;
  redundant); a `Slot.CHANGED` instead of the announced start (needs its own "already told"
  rule); a status enum on notifications (`sent_at`/`failed_at` carry the time as well); a
  `place_id` on reports (fails for one-off addresses); a free-text addressee (open relay
  risk, typos); storing the unresolved fragment and its norm on unparsed lines (loses the
  district context); masking the whole traceback after "Failing row" (loses the frames).
- **D-036 · 2026-12-16 · Tests on PostgreSQL (LUY-120): `TEST_DATABASE_URL` names a server,
  not a database — the run creates its own `luyska_test_<random>` databases there (UTF-8 from
  `template0`, sessions in Asia/Yerevan time) and drops them at the end, so the database in the
  URL is only connected to, and must hold no password (`PGPASSWORD` / `~/.pgpass` instead);
  the session `app` and the migration tests that take `empty_database_app` (round trip, schema
  comparison, upgrade and check, CLI) then run on PostgreSQL, tests about SQLite itself
  (autogenerate, batch mode, revision files, pragmas) stay on SQLite; local Docker
  `postgres:18` on loopback port 55432 with trust auth; CI unchanged; on PostgreSQL the index
  tests drop the query's tables' other indexes inside the test's transaction before reading
  the plan, and an index counts only when looked up by its first column (SQLite: a `SEARCH`
  step), partial indexes excepted; a new test compares a migrated database with
  `create_all()`'s, definition by definition, on both databases.** Why: a URL pointed at a real database must never lose data, and parallel runs
  must not share tables. The Yerevan session zone tests D-029's claim that times read back as
  UTC whatever zone the provider sets. Port 5432 was taken on this machine by another
  PostgreSQL, and a password in the documented URL would trip the commit hook for no gain on a
  loopback-only container. PostgreSQL picks indexes by cost, and on empty tables every index
  that starts with the right column costs the same (measured: estimates collapse to one row,
  no cost setting separates them), so it picked the norm_ru index for a norm_hy lookup; with
  the others dropped (DDL is transactional there) the plan shows whether the named index can
  serve the query, as SQLite's rule-based plan does. The reviewer agent showed that a
  whole-index or skip scan of an index that merely contains the column passed too (as did
  SQLite's `SCAN … USING COVERING INDEX` before), hence the first-column rule. The
  security-auditor agent showed that a password in the URL got out: a URL parameter psycopg
  refuses (`?ssl=true`) or a connection lost mid-run printed it about 20 times per module,
  through the arguments pytest's tracebacks show for psycopg's connect; libpq reads
  `PGPASSWORD` and `~/.pgpass` itself, so refusing it closes every path. Alembic's `flask db check` compares no
  CHECK constraints and no partial-index WHERE (shown by changing the notification index's
  WHERE in the model only: the round trip passed, the new test failed on both databases).
  Alternatives: running on the database the URL names after `drop_all()` (destroys data on a
  wrong URL); one PostgreSQL schema per test instead of databases (Alembic and inspector
  defaults would need `search_path` care in every test); a PostgreSQL service job in CI
  (minutes; rule 11 keeps one lean job — `/finish-task` runs it locally when models,
  migrations or SQL change); synthetic rows plus `ANALYZE` so the planner chooses by itself
  (per-table data generators, and autovacuum could change the plan mid-run); keeping the
  index tests SQLite-only (partial indexes would go untested where they run in production);
  masking the password in tracebacks (pytest prints arguments and locals in many places).
- **D-037 · 2026-12-16 · Street source (LUY-013): OpenStreetMap, fetched through Overpass by a
  script run by hand (never by the app) and built into a directory file that ships inside the
  package (`src/luyska/addresses/data/`); municipal lists are not used; the directory holds
  streets, blocks (with house numbers) and metro stations, each with a slug unique per city and
  its districts; OSM `old_name` / `alt_name` become aliases only when they name no other
  current street; an overrides file in the repo wins over OSM; the directory is ODbL, credited
  «© OpenStreetMap contributors» on the site and in the bot, and offered as a public export
  that includes production aliases.** Why: of 50 names drawn from ENA's emergency log, OSM has
  44 (31 by name, 5 under another name, 3 blocks, 1 district, 4 metro stations), 1 in part
  and 5 not at all; Russian names cover 96 % of its 1 315 street names, English 97.7 %, and the
  12 districts are boundaries with hy/ru/en names. No municipal list can be compared:
  government decision N 383-Ն (2008) names 504 hills, parks and monuments but no streets; the
  Cadastre address register is a map viewer without download, API or licence; yerevan.am
  publishes only single renaming decisions; the Wikipedia lists hold 173 and 201 major streets
  (13 of the 50). ENA puts houses on blocks (ՆՈՐԱԳՅՈՒՂ, ԴԱՎԹԱՇԵՆ-4: 29.5 % of Yerevan rows have
  no street type) and names metro stations, so highways alone would miss them. The FOSSGIS
  terms of overpass-api.de ask for an identifying User-Agent, one connection per script,
  attribution with a fixthemap link and no mass downloads, and its busy page sends automated
  users elsewhere: a rare manual run that counts address tags on the server is light use, and
  the app never depends on the service. A file inside the package reaches the production image
  (`uv_build` ships only `src/luyska`), and builds and tests stay offline. The reviewer agent
  showed that the first import rules would have added noise and missed alerts: 62 of the 127
  address-only street values are not Armenian, and others repeat a mapped street or name its
  lane; 9 old or alternative names equal another street's current name (Ամիրյան is an old name
  of Պապ Թագավորի); slugs from English names collide 11 times; and a matcher without type words
  picked a lane over its street — so did a type-blind filter, which the re-check caught. Hence a filtered build with a review list (LUY-124) and type-aware
  matching (LUY-017, LUY-019). ODbL makes the directory a derivative database: it stays ODbL
  inside an otherwise all-rights-reserved repo, and aliases added in production (ENA spellings,
  transliterations, admin entries) belong to it, so an export offers the live directory
  whether or not the repo is public (LUY-125); user data in other tables is a separate
  database. Matching runs on ENA's Armenian page: its ru/en names transliterate the Armenian
  spelling and equal OSM's names for only 4 and 7 of 38 streets (evidence:
  `docs/street-sources.md`). Alternatives: the Cadastre register (best data, no access — ask
  again if it opens an API); Wikipedia lists (too small, CC BY-SA); a Geofabrik extract
  (`.osm.pbf`, no service terms, but needs a PBF reader — the fallback if Overpass stays
  unusable); querying Overpass from the cron (a runtime dependency, discouraged by its terms); the
  directory file at the repo root (missing from the image).
- **D-038 · 2026-12-16 · Raw street snapshot (LUY-014): one JSON file, `data/raw/yerevan-osm.json`
  (git-ignored; `--out` inside the repository only there), holding the city, its 12 districts
  sorted by relation id and, per district, the elements as Overpass returned them, with the
  endpoint and both data timestamps per part and the oldest `timestamp_osm_base` on top; one
  city query and one query per district area; the 12 district relation ids are pinned; an
  answer is accepted only when it is JSON without a `remark`, every element has only the keys
  our queries produce, a string type, an integer id, string tags and in-range coordinates,
  both timestamps match
  `YYYY-MM-DDTHH:MM:SSZ`, the district set is the pinned one and every district has named
  highways with centres; anything else, plus 429, 500 and 502–504 and network errors, is
  retried — six attempts by default (`--attempts` up to 20), alternating the two servers, the
  one that answered last asked first, 10 → 120 s backoff, `Retry-After` up to 300 s; other
  statuses, redirects included, stop the run; only gzip is offered and at most one compression
  layer accepted, 16 MB per answer, 64 MB of accepted answers per run, 240 s per attempt; only
  checked values are printed, id lists cut to five; a failed run leaves the
  previous file.** Why: per-district queries give LUY-015 its membership without geometry and
  stay small (Kentron's address names: 217 grouped counts, 26 KB, instead of every address);
  raw elements keep classification in one place, LUY-124's tested build. Overpass reports a
  timeout or memory stop as status 200 with partial elements and a `remark`, which would
  silently drop streets; a server without area data answers with no elements, so an empty or
  odd answer gets the other server's turn instead of ending the run (the reviewer agent).
  Asking the last good server first spares a busy primary 12 more requests. The
  security-auditor agent showed that OSM names, remarks and timestamps reached the terminal
  raw — escape sequences that write the clipboard or fake lines, and text in Claude's context
  when Claude runs the script — so districts are named by relation id and remarks by a fixed
  word; that stacked gzip layers decompressed 565 bytes into 256 MiB before the cap; that NaN,
  overflowing numbers, unknown keys, deep nesting, lone surrogates and odd tag types crashed
  the run or reached the file; and that the district
  count alone let a substituted boundary through. The first live run met both servers busy
  (502/504) for 4.5 minutes and gave up cleanly, hence `--attempts`; the next wrote 3.5 MB
  (1 315 street names, 10 stations, every element passing the checks), 7 districts from the
  primary and 5 from the mirror. A 400 means our query is
  wrong and a 403 a block, so repeating them only adds load. Alternatives: one query with
  `foreach` and marker elements (one large request that fails as a whole); classified output
  (filters in two places); a committed snapshot (megabytes the built directory already holds);
  always asking the primary first (13 slow failures when it hangs).
- **D-039 · 2026-12-16 · Matching key (LUY-017): `normalize_name()` stays the stored form and
  gains form-only steps — combining marks NFKC could not join go, dashes (Armenian hyphen, en
  and em dash, minus) become a hyphen, more invisible characters go, and a script fold (in a
  word whose letters are mostly of one script, Armenian, Cyrillic or Latin, look-alike letters
  of the other two take that script; a tie or a letter without a look-alike changes nothing);
  everything else lives in a new `street_key(name) → StreetKey(key, type, initials)` that is
  never stored: type words dropped at any position, the head one returned as a
  language-independent `StreetType`, initials (a letter with a period) returned apart,
  ordinals reduced to their number, hyphens split, every trailing «ի» of a word dropped with
  the «յ» of a vowel stem; abbreviations are type words only with their period; the head is
  chosen among type words that modify no other (a genitive modifies; of two side by side the
  first does in Armenian and English, the second in Russian) by rank (lane, dead end, passage,
  row > street-like > block), then the last.** Why: stored norms and typed text must fold the
  same way, so form-only steps belong to the stored form (no norm has been seeded yet,
  LUY-016); type words, ordinals and the «ի» fold would make a street and its lane share a
  norm, and the matcher needs the type beside the key (D-037), so they stay out of it, as D-032
  planned. Evidence from the 2026-12-16 snapshot (1 315 hy names; ru and en too): every type
  word OSM uses (by last word of the hy names, first and last of the ru and en ones, so OSM's
  own words count: "deadlock", "backstreet", «միկրոշրջան», «շարքեր»); 19 hy names keep no
  type (proper names such as «Հյուսիսային ճառագայթ», OSM typos for LUY-124's review). A head
  chosen by language (first type word in Russian) merged «улица Тычина 1-й переулок» with
  «… 1-й тупик» (OSM's ru names often keep the Armenian order), a genitive list alone missed
  «переулок шоссе Тбилисян», and last-wins made «1-й переулок … 5-я улица» a street (the
  reviewer agent; the rank raises hy/ru type agreement from 5 421 to 5 433 of 5 458 elements).
  With the final rules every key two different hy, ru or en names share belongs to spelling
  variants of one street (9 hy pairs: Շովրոյան / Շովրոյանի, «Սայաթ Նովա» / «Սայաթ-Նովայի»),
  every key is its own key and every norm stays put. «ի» goes from every word, not only the
  last: ENA writes «ԴԱՎԹԱՇԵՆ-4» for «Դավթաշենի 4-րդ», and «Արգիշտիի» / «Արգիշտի» need all
  trailing ones; a vowel stem keeps a «յ» before it (Գայի, Սայաթ-Նովայի), which goes too. A
  period is required because «Սարի Թաղ» is a name and ENA always writes «թաղ.»; one-letter
  abbreviations are never type words, as «Գ.» and «Փ.» are initials. The security-auditor
  agent showed that a mark after a folded letter joined it one call later (norms not
  idempotent, 4 109 of 300 000 fuzzed names), that invisible characters outside the set (the
  grapheme joiner, Hangul fillers, variation selectors, tags, U+061C) split words and stayed in
  norms (user text lacked some too: `models/text.py` now drops the ones emoji never need), that
  a lone surrogate would fail the lookup's encoding, and that dropping initials outright loses
  the only clue between same-surname streets (19 snapshot surnames are also another street's
  exact key) — hence `initials`; it also showed that 13 OSM old/alt names equal another
  street's (key, type) but not its norm, so LUY-124 compares aliases by key. The reviewer
  agent found the Armenian hyphen in 4 ordinals, the «-ու» genitives of type words and
  hyphen-joined type words. The fold maps by sight, not by keyboard (Latin «o» becomes «օ», not
  «ո»): single foreign letters come from copied text and ENA's en page, while a layout slip
  changes the rest of the word. Measured: 9 µs per name, about 12 ms for the directory.
  Alternatives: type words, initials and ordinals inside `normalize_name` (street and lane
  share a norm; the type lost); a stored type column (D-032 deferred it; the build can add one
  if the seed needs it); a fold by keyboard layout (wrong for the observed cases); the head by
  language or by position alone (failed above); Unicode's full confusables table (Greek and
  symbols this data never has; the build's review flags mixed scripts instead, LUY-126);
  initials as a filter (ENA's ru and en pages disagree on them, `docs/street-sources.md`).
- **D-040 · 2026-12-16 · Transliteration (LUY-018): `luyska.addresses.translit` writes
  Armenian in Latin script as OSM's English names do (`to_latin`: Ghat "gh", Xeh "kh", Keh "k",
  Tso "ts", Ja "j", «ու» "u"; Yech "ye", Vo "vo", «և» "yev" only at a word's start; for slugs)
  and in Russian with Russian habits (`to_cyrillic`: Ho dropped, «յ» joined to its vowel, «э»
  after a vowel but Ini, a final «իա» as «ия»); nothing converts back to Armenian: one
  `translit_key()` per name, never stored, compares spellings in all three scripts — the
  Latin spelling with its variants folded to a fixed point (j/dj/dzh/zh, c/tz/ts, x/kh, gh/g,
  q/k, h outside sh/ch/kh dropped, i/y glides, "ye" = "e", doubled consonants once, vowel
  runs twice at most), then each
  word's genitive ending dropped (trailing i, u, y and an "a" after a consonant, two letters
  kept), a "y" beside no vowel read as "i". No transliteration aliases are stored: what
  `to_latin` and `to_cyrillic` write keeps the Armenian name's key.** Why: Russian and Latin
  back to Armenian has no single answer (one Russian letter writes Gim, Ghat and Ho), while a
  shared key needs none. Measured on the 2026-12-16 snapshot's 844 hy/ru/en name triples, word
  by word: `to_latin` equals OSM's `name:en` word for 675 of 1 165 (the misses are mostly the
  Armenian genitive OSM drops, and translations: Old, New, Brothers); keys agree with OSM's
  English for 1 056 and Russian for 925 of 1 119 (misses: translations, Russian name forms such
  as «Давид», Ghat as «х», adjectives such as «Аштаракское»); for all 1 385 hy names the key of
  both transliterations equals the name's key; every one of 4 272 names (hy, ru, en, old and
  alternative) keeps its key when keyed again; distinct street keys share a translit key only
  for spelling variants of one street (Չոլագյան / Չօլագյան, a Russian `name` of Abrahamyan, a
  Latin `name` of Chrik) and once wrongly (Արմեն / Արմենուհի Տիգրանյան); single words and
  address-only names collide more (8 word keys): a key finds candidates and an equal key is no
  exact hit — the matcher and search rank exact names first. `to_cyrillic` writes ENA's own
  Russian for 39 of the 42 paired rows of `docs/street-sources.md` (the rest: ENA's other
  initials and a dropped first name), and keys match ENA's English (TH, PH, Q, C, DJ) for the
  same 39. Russian drops Ho at a word's start (27 of 30 snapshot words) and splits mid-word (12
  dropped, 11 «г»): dropping it always follows «Ованес Туманян», «Ваан Терьян», «Шаумян» and
  keeps the round trip; Yech after a vowel is "e" in OSM's English (Daniel, Musaelyan, +3
  exact words). The genitive is folded in the key, not in the transliterations, which stay
  faithful to the Armenian they get. Ho right after Seh, Za, Ken, Keh, Tso, Tsa or Dza reads as
  the Latin digraph (s + h = Sha): no such pair in 12 857 snapshot name tags, so it stays a
  documented limit. Before release a regex ending strip backtracked (20 000 characters took
  8 s; a loop now), and the reviewer agent found a lone Ho, marks inside a word, Ukrainian
  letters and caps lock's «ԵՐևԱՆ» mishandled; doubled vowels folded made «Վահան» «Վան» and
  "Mahari" «Մառ», so only consonants fold (costs one Russian word: «Абрамяна»). The
  security-auditor agent then showed that unfolded vowel runs lost one letter per fold pass
  (20 000 characters: 13 s), hence runs capped at two inside the loop and at most 8 passes
  (no hostile string needs more than 4), and that NFKC is quadratic on long compatibility
  forms (U+FDFA × 166 000: 4.6 s), hence a key reads its first 1 000 characters
  (`MAX_KEY_TEXT`: no name or query is that long) and the search and `/check` boundaries cap
  text before any normalising (LUY-037, LUY-052); `normalize_name` keeps reading all it gets,
  as stored norms must not change. The transliterations do not clean (controls and direction
  characters pass through): they get the directory's cleaned names, and slugs are checked for
  `[a-z0-9-]` (LUY-124, LUY-126).
  About 20 µs per key, 90 ms for the snapshot's names. Alternatives: reverse transliteration
  into Armenian candidates (ambiguous at every Gim, Ghat, Ho, Tyun, Peh); stored
  transliteration aliases (a key covers them; `AliasSource.TRANSLITERATION` stays for aliases
  a later task may need); Ho as «г» mid-word (breaks the round trip for an even split); a
  fold of Russian «г» between vowels for Ho («Ваган»: +10 Russian words, −2 English, a less
  predictable key); Latin "x" as "ks" (chat Latin writes Xeh "x": Xorenaci); BGN's middle
  dot for Ho clusters (no such name).
- **D-041 · 2026-12-16 · Snapshot loader (LUY-126): `scripts/osm_snapshot.py`, next to
  `fetch_streets.py` (a dev tool: it takes the pinned ids from there and the name rules from
  `luyska`), is the only reader of the raw snapshot. Structure `fetch_streets.py` never writes
  stops the load with `SnapshotError`, whose message names only ids, positions and limits: an
  id that is not a positive 64-bit integer, a tag that is not a string, a coordinate that is
  not a number in range, an address count outside 1 to 100 000, more than 50 000 elements in
  a district, a file over 128 MiB or not JSON, another city or district set, a timestamp that
  is no real UTC time or a top one other than the oldest part's, one element twice with
  different content. Content is OSM's and is cleaned and listed: tags allow-listed (`name`,
  `old_name`, `alt_name`, plain and hy/ru/en; `highway`, `place`, `railway`, `station`);
  names through `one_line` and every default-ignorable code point, then an allow-list —
  Armenian, Cyrillic and Latin letters, ASCII digits, spaces and 26 punctuation marks; a name
  with any other character, a blank one or one over 200 characters (norm included) is dropped
  and listed, one that cleaning changed or with a word of two scripts is kept and listed;
  class values other than `[a-z][a-z0-9_]{0,39}`, elements without coordinates or outside
  40.03–40.27 N, 44.33–44.65 E are dropped and listed; one district's address values that
  clean alike are merged with their counts summed. `show()` prints ASCII and the three
  scripts' letters and punctuation as they are and escapes the rest, 80 characters at most;
  `slugify()` writes `[a-z0-9-]` or nothing; `diff_summary()` refuses entries that are not
  maps of text, whole numbers, none or lists of text and prints at most 20 entries per kind
  of change and 8 fields per entry; review lists come most serious first, with a count per
  reason. `normalize.INVISIBLE` now holds every Default_Ignorable_Code_Point.** Why: anyone
  can edit OSM, and the names reach the site, alerts, URLs and, through the build's output,
  Claude's context. Structure is ours, so a deviation means a tampered file or a bug, and
  stopping costs one fetch; content is OSM's, so one vandal must not stop the build but must
  show in it. On the 2026-12-16 snapshot the loader keeps 12 districts, 5 546 elements and
  1 352 address values and lists 14 items (13 doubled spaces, one Latin letter in an Armenian
  word); it drops nothing, and the names use 14 punctuation marks, all left-to-right or
  neutral. The reviewer and security-auditor agents showed that the first version, which
  removed known bad characters and trusted `str.isprintable()`, let a Mongolian variation
  selector or a Braille blank stay in a name unlisted (its key no longer met ENA's spelling: a
  missed alert), let right-to-left punctuation through (it reorders an alert's times), printed
  263 invisible code points raw (variation selectors carry 79 hidden bytes per review line into
  Claude's context), counted two address values that clean alike apart (below LUY-124's three
  addresses), printed a diff of nested lists or many changed fields without bound, and took
  2026-99-99 for a date — hence allow-lists instead of block lists. A name with an odd
  character is dropped rather than stripped or kept: kept, it breaks matching as silently as a
  missing name, and stripped, a blank look-alike joins two words; dropped, it shows plainly in
  the review list and the diff. Tool input decoded `\u` escapes into private-use, unassigned
  and filler characters in the new test file, which the repository scan missed; it now covers
  default-ignorable, format, non-ASCII space, private-use and unassigned characters.
  Alternatives: the loader in the package (ships code the app never runs); trusting
  `fetch_streets.py`'s checks (the file waits on disk between hand runs); Unicode's
  confusables or a script per language tag (LUY-124 picks names per language); the full review
  list in a file (`--limit 0` prints it).
- **D-042 · 2026-12-17 · Street directory build (LUY-124): `scripts/build_streets.py` writes one
  entry per normalised Armenian name (roads, blocks and stations together; blocks and stations
  get their type word in hy/ru/en when the name has none) to
  `src/luyska/addresses/data/yerevan_streets.json`, one entry per line, keyed by slug; districts
  are OSM relation ids until LUY-015; entries that OSM and the rules cannot settle are settled in
  `data/street_overrides.json`, where each says why. Beyond D-037's rules: (1) an entry keeps its
  committed slug; (2) an `old_name` / `alt_name` is an alias only when every block or station of
  the entry (every road, if it has only roads) carries it, and never when it is another entry's
  name, shortens or extends one, or names a district or the city; (3) an address-only name that
  shortens or extends the name of an entry in the same district is listed, not added; (4) a
  district also counts when three addresses of the street lie in it; (5) a block or road named
  like a district or the city makes no entry; (6) an override that matches nothing is listed and
  stops nothing, two entries with one slug stop the build.** Why: the snapshot gives 1 350
  entries (1 242 streets, 98 blocks, 10 stations) and 262 aliases; 40 of the 50 ENA names of
  `docs/street-sources.md` now resolve by `street_key()` alone (two to a block or a street of one
  name), the rest being shortened first names, a synonym, a district and four missing streets
  (LUY-019, LUY-123); no. 1, «ԼԵՆԻՆԱԿԱՆԻ», is
  Սեբաստիայի փողոց (OSM `old_name` on 47 of 50 segments). (1) Slugs are in URLs and the seed
  updates rows by them: when OSM editors unify a romanisation, new slugs would leave every saved
  place on a row no outage reaches. (2) The security-auditor agent showed one-segment ways taking
  «Մաշտոցի պողոտա» (ENA's short form of Մեսրոպ Մաշտոցի) and a whole district's name, and one
  road renaming a block; the reviewer agent, that merging a stray way silenced the old name
  «Ներքին Շենգավիթ 12-րդ» of a street with 44 addresses — merged spellings no longer count. Two
  keys that share only a number are not similar («9-րդ փողոց», «Նորքի 9-րդ փողոց»: the first
  version of the rule dropped three real old names). (3) «Գեներալ Սաֆարյանի» is «Գեներալ Նվեր
  Սաֆարյանի» in Avan, but «Քոչինյան փողոց» (35 addresses, Nor Nork) is not «Անտոն Քոչինյանի» in
  Kentron. (4) Streets on a district border carry addresses on both sides: Վախթանգ Անանյան has 39
  in Ajapnyak, none of its ways. Renamed streets with a leftover segment under the old name were
  merged where the addresses agree (Այգեստան 9-րդ, Նորքի 5-րդ and 10-րդ); Ամիրյան stays its own
  street as D-037 says, though all 24 ways of Պապ Թագավորի carry it as old name (LUY-019 decides).
  Two streets with one name stay one entry (Հովհաննիսյան in Shengavit and Nor Nork, 10.7 km
  apart): ENA's rows name no district either; the review list shows elements 2 km apart. The diff
  now shows what a list gained and lost, changes before additions, and everything with
  `--limit 0`: an alias behind five others, or the 21st change, was printed nowhere.
  Alternatives: type, kind or source fields per entry (the name's type word says it, and the seed
  needs none); old names accepted on a majority of segments (no threshold separates Լենինականի,
  47 of 50, from «улица Нар-Дос», 9 of 40); transliterated ru names where OSM has none (D-040:
  not stored; LUY-128 writes them); a test that rebuilds the file (the snapshot is not in the
  repository: a test compares the file with the overrides instead).
- **D-043 · 2026-12-17 · Districts (LUY-015): the directory file gets a `districts` map (slug →
  names hy/ru/en) and everything names districts by slug. Slugs, pinned beside the OSM relation
  ids in `fetch_streets.DISTRICT_SLUGS`: `ajapnyak`, `arabkir`, `avan`, `davtashen`, `erebuni`,
  `kanaker-zeytun`, `kentron`, `malatia-sebastia`, `nor-nork`, `nork-marash`, `nubarashen`,
  `shengavit`; the English name is the slug's words. Names are OSM's except where
  `data/street_overrides.json` corrects them: en Nor Nork, Nork-Marash, Kanaker-Zeytun (OSM:
  «Nor Norq», «Norq Marash», «Qanaqer-Zeytun»), hy and ru «Նորք-Մարաշ», «Норк-Мараш» (OSM has no
  hyphen), ru «Аджапняк» (OSM: «Ачапняк»). A district without a name in each language, or two of
  one name, stop the build.** Why: the municipality's English pages (yerevan.am) write these
  forms (its menu alone has «Norq-Marash»), as do Wikipedia and OSM's own names of Nor Nork's
  blocks; «ջ» is «дж», and our street names already say «Аджапняк». Slugs are in URLs and the seed
  updates by them, so they are code next to the ids they belong to, not derived from a name
  anyone can edit in OSM; names without a correction still come from OSM, so a change there shows
  in the printed diff (a corrected name stays ours whatever OSM says). The reviewer agent showed
  that the guard against old names that are a district's missed OSM's own spelling of a corrected
  name and the city's ru and en names, and that «Նորք Մարաշ» and «Նորք-Մարաշ» passed as two
  districts: the guard takes every spelling, and districts are compared by `street_key()`. The
  security-auditor agent showed that renaming a district in OSM freed its real name for a
  one-segment street, that «Կենտրոն վարչական շրջան» was not seen as the district, that a district
  could take the city's name, and that a street's `name:en` «Kentron» took the name and the slug:
  the guard also reads the committed districts, knows the words for a district and covers ru and
  en names; a test holds all 36 names and the id of each slug, so a renaming needs a deliberate
  edit. The file is one city's, so a link inside its `districts` map is a link inside the
  city (tested). The ids alone changed in the streets: mapped to slugs, the old file equals the
  new one. Alternatives: all names by hand (nothing would notice a real renaming); slugs in the
  overrides (a deleted line would change a URL); slugs from `slugify(name:en)` («nor-norq», and a
  vandal's); a city entry in the file (LUY-016 decides, with the villages).
- **D-044 · 2026-12-17 · One wording for street names (LUY-128): rules in
  `scripts/street_wording.py`, applied by the build to every OSM `name:ru` / `name:en` before the
  vote; spellings in `words` of `data/street_overrides.json`; names by hand are written so
  already, and a test holds the whole directory to it. English: capitals, one word per type after
  the name in the Armenian order ("Koryun Street 1st Dead End", "Nor Nork 1st Block"), except
  where Armenian has two words: Highway and Road, Block and Microdistrict. Russian: type words
  in full, small and first («2-й переулок 4-й улицы Аван»; adjectives stay before the noun),
  «թաղամաս» always «квартал», people's names declined (by hand), place names not. Surnames
  in -yan, not -ian (Kirk Kerkorian keeps his own spelling); established English names for
  foreign people (Herzen, Chernyshevsky, Henri Verneuil). All slugs were rebuilt once (363
  changed) and stay from now on.** Why: OSM wrote "Qanaker", "Qanaqer" and "Kanaker" for one
  place, "deadlock" for a dead end and «Аван 4-я улица 1-й переулок» beside «1-й переулок 4-й
  улицы»; slugs are public once pages exist, so this was the last cheap moment. Capitals because
  it is how English writes street names, though OSM's majority is small letters. The task asked
  for one word for every block, but "B-1 block" and "B-1 microdistrict" (four such pairs) are
  different places and got one slug. A rule rather than 1 000 overrides: the next fetch brings
  new names. Before the vote, so that "3nd" and "3-rd" count as one name. The district guard
  checks a name before and after the rewriting ("Davidashen" becomes a district's name), and the
  loader's checks run again, since abbreviations grow, long type words shrink and a capital can
  be another character. The security-auditor agent showed that rewording hid OSM's spelling from
  the check of old names ("Titogradian street" was free for a one-segment way): entries are
  indexed by OSM's spelling, the reworded and the hand-made one, old names are compared both
  ways. The i18n-checker agent read all 1 350 names; its sure findings are in the overrides. Alternatives: generating every name from the Armenian
  one (loses Republic Square, Victory Bridge and Russian declension); declining Russian place
  names («Авана»: needs a dictionary; OSM has both); OSM's old spellings as aliases
  (`translit_key()` already equates q and k; the rest is nobody's usual spelling).
- **D-045 · 2026-12-17 · Directory seed (LUY-016): settlements live in their own hand-made file,
  `src/luyska/addresses/data/settlements.json` (slug → names, kind, marz), and
  `<settlement>_streets.json` belongs to the settlement its name says. Slugs are written there,
  never derived; of settlements in different marzes that share an Armenian name all but one must
  end in their marz (`norashen-ararat`), or the seed refuses the file. `flask seed-addresses`
  compares rows in Python and writes only differences: matched by slug, ids kept, rows that left
  the files kept as they are and listed. The files own the district links and the `directory`
  aliases of the streets they hold; aliases from ENA, an admin or a transliteration stay and win
  over a directory alias of the same norm (also on streets that left, and when the street takes
  the name: a rename may be reverted). Every norm in the tables is recomputed, not only those
  of the files; aliases are replaced, not updated.** Why: the build script writes the street file
  from OSM, and the city is neither built nor about to change; villages need no street file. A
  slug derived from the name would change for the first Norashen when the second arrives, and it
  is in URLs. Comparing in Python gives the report (added, changed, left) and touches no row on
  an ordinary release, on SQLite and PostgreSQL alike (under 2 s with start-up). A directory
  alias dropped by the build was usually wrong and would repeat its wrong match, so it must go;
  a learned one was confirmed by a person (LUY-102). Updating alias norms one by one can meet the
  unique constraint (street, norm) halfway, and nothing refers to an alias by id. Alternatives:
  a `city` entry in each street file (a file per village for one line); `ON CONFLICT` upserts
  (two dialects, no report, still a second pass for old norms); deleting what left (places and
  outages refer to it); a data migration (the directory changes more often than the schema).
- **D-046 · 2026-12-17 · Street matcher (LUY-019): an in-memory index of one city's Armenian names
  and aliases, built per run; `match()` returns every street of the first step that finds any
  (own name, alias, first names missing; with initials: the same initials, first names that start
  so, the bare surname), then tries a related type (street, avenue, highway, alley; lane,
  passage), then one unknown word one letter off. A match is sure when it is the only one and no
  fallback was needed; everything else is a set of candidates. A `directory` alias equal to an
  own name in key and type comes along with it, because the build lets one through only from the
  new override field `former`.** Why: of 149 spellings on ENA's page 130 get a sure street, all
  right; 10 get candidates and 9 rightly nothing. «ԱՄԻՐՅԱՆ» must reach a renamed street and its
  leftover segment, while an own name beats any other alias; the snapshot shows one such street
  (old name on 24 of 24 ways), the other 17 clashes being partial or noise, so a person marks it.
  Confidence values are ranks, not probabilities: too few examples to measure any. Steps dropped:
  a longer text meaning a shorter name (it gave «ՄՈՆԹԵ ՄԵԼՔՈՆՅԱՆ փող.» the street of another
  Մելքոնյան, and an unresolved line is at least reviewed). One letter, not a similarity ratio:
  every misspelling seen is one letter off, a ratio needs a threshold and a walk over all
  streets, and surnames two letters apart are other people. `street_key()` gained the genitive
  «ու», «Գ1» and two abbreviations, all from ENA's page. The reviewer agent found sure matches that
  were wrong: partly matched aliases were dropped beside partly matched names («ՇԵՆԳԱՎԻԹ 10»), a
  text without a type took an exact street and hid the block ENA means by it («ՆՈՐՔԻ 4»), aliases
  without a type fitted every type, and the label of «ՍԻԼԻԿՅԱՆ խճուղի» hid that the old and the new
  highway exist. Known risk, kept: a bare surname is sure on the street of that very name though
  streets with first names exist (20 surnames: Տերյան, Վարդանյան …); ENA writes the first name where
  two streets need it («ԱՇՈՏ ՀՈՎՀԱՆՆԻՍՅԱՆ»), and LUY-027 checks the announced district. The security-auditor agent
  showed that an OSM `old_name` without a type word took a short form from its street (aliases come
  before shortened names): the build refuses those now and lists new entries that shorten another.
  Accepted: one OSM word equal to a misspelling ends its respelling; the line then goes to review,
  never to a wrong street. Alternatives: a new alias source or
  column for `former` (a migration for one street); SQL lookups per name (no respelling, a query
  per row); matching ru and en names too (ENA's are transliterations, D-037; search is LUY-021).
- **D-047 · 2026-12-17 · Armenian type words in Latin letters (LUY-127): `street_key()` looks a
  token up among Latin spellings generated once at import from the Armenian type words and a
  table of letters (Ghat "gh", "x", "g", "kh"; Tso and Tsa "ts", "c", "tz"; Keh "k", "q" …),
  genitives included; of the short forms "nrb." and "pak." are listed. "1-in" and "9-i" count as
  ordinals, and an apostrophe inside a Latin word joins ("p'oghots'"), except before a possessive
  "s".** Why: about 500 spellings cost 0.3 ms at
  import and one dict lookup per word (16.6 → 18.1 µs per name), and a new Armenian type word
  gets its Latin forms by itself. Chat Latin writes both Ghat and Xeh "x", which `translit_key()`
  cannot fold without merging names, so the table holds for type words only. Over 6 261 names of
  the snapshot and the directory, checked one by one, two change: "Noy thaghamas" and "Ararat
  t'aghamas", Armenian names in Latin letters, are blocks now; no Russian or English name changes
  key or type, and the built directory is the same. The reviewer agent showed that joining at
  apostrophes in any script glued «Սիլիկյան թաղամաս`13-րդ» ("`" is typed for «՝»), hence Latin
  only, and that a known genitive beside an unknown "nrb." made a lane a street; the
  security-auditor agent, that "Nor'Nork" passed the build's district guard, which now reads glued
  words apart too. Accepted: an
  English "shark" is «շարք», a row. Alternatives: listing the forms by hand
  (incomplete, as "taghamas" alone was); comparing tokens by `translit_key()` (a circular import,
  about 20 µs per Latin word, and "poxota" still missed); "pogh." as a short form (it is «փող.» and
  «պող.» at once).
- **D-048 · 2026-12-17 · House numbers (LUY-020): a range is every number from end to end, both
  sides of the street, without a parity column; a lane, dead end or section before the house is
  returned apart (`way`), and when it is no street of its own it stays in `house_text` and the
  target is `partial`; text that is no house goes to `unread` and makes no target; a number
  after a space is a house of its own; rooms («20 հասցեի 67, 70 տարածքներ») and flats are left
  out.** Why: on ENA's page of 2026-12-17 no announcement names a side of a street, and five of
  its ranges join an even and an odd end (1–4, 32–73, 217–238, 241–242, 252–265), so a range means all
  of it; for «17–41» the other side may be spared, which LUY-058 shows as "possibly your address"
  (a false alarm costs less than a missed outage). House 6 of Աճառյան's 2nd dead end is not
  Աճառյան 6: the matcher finds the dead end as a street, and 39 of the 788 rows have such a way.
  A kiosk («կրպակ», «ՏՆԱԿ», 6 rows) must not alert the whole street, and a dropped text would
  hide an outage, so it is stored for review. Numbers keep their text: «30Ա» is 30 with
  `exact` False. Alternatives: an additive `side` column (nothing to fill it with); the way as a
  column of its own (the text says it, and matching parses that anyway); refusing a whole row
  for one unread part (loses the houses that were read). The security-auditor agent found flat
  numbers left in the text («12кв5») and a removed flat joining its neighbours into a range («5 кв.
  3-40»): flats go in every order and form seen, a comma in their place, and an item that still
  names one is unread. A range over 500 wide is never `exact`. The reviewer agent found houses lost or
  invented without a trace on ENA's own forms («3, 4, 5, 8 փողոցներ» was four houses, «20 հասցեի և
  22 հասցեի տարածքներ» one): what could be read in two ways is unread now, company names in «» and
  parts of a building («16 корп. 2») are set aside as one piece, only a list of numbers goes as
  rooms, and a test checks over 5 000 random mixes that no number disappears.
- **D-049 · 2026-12-17 · Street search (LUY-021): an in-memory index over every word of every name
  (hy, ru, en, aliases); each query word must begin a word of its own in one name, as written,
  by sound (`translit_prefixes()`: the transliteration key with its ending kept) or by a guess
  (an unfinished digraph); type words choose the order, not the streets; a number may be the
  house, so streets without it are listed too; when nothing is found, the city, unfinished ends
  and first names are dropped one by one; the order is in the module's docstring.** Why: prefixes
  of the stored norms would miss later words («Маршала Баграмяна» by «Баг») and other scripts, and
  need an index per language with its own operator class on PostgreSQL; 1 350 streets fit in
  memory. `translit_key()` drops endings, so "Ani" would begin every «Ան…»; hence a prefix form
  that keeps them, with the key only for whole words («Комитаса»). «улица Комитаса» must find the
  avenue: people do not know the type. The reviewer agent showed that people type addresses:
  «Абовяна 2» found only another street numbered 2 (104 streets were lost for some house), and
  «Ованес Туманян», «Абовяна д. 5», "5 Abovyan St" nothing; an ordinal («9-я») still means a
  numbered street. The security-auditor agent showed an empty word («Абовяна-.») that raised, and
  that giving query words to name words by trying every order took seconds for a name of ten
  words: it keeps the best way per set of words now, and indexes ten words of a name. Measured
  over the directory: 0.3 ms median, 6 ms for the slowest full name, 9 ms for the worst letter,
  35 ms for a hostile query of eight letters; the index takes 0.4 s to build. Every name finds its
  own street first, every old name finds its street (9 of 269 share it with another); of 52 901
  beginnings of names (three languages, and the Armenian one in Latin and Cyrillic letters) 9 miss
  their street, all a Latin "h" where the English name is a translation (Republic Square).
  Armenian ordinals in Cyrillic («1-ин погоц») are not understood. Alternatives: `pg_trgm` (not on
  SQLite, no scripts); a ranking by popularity (no data yet); misspellings (the matcher has them for
  ENA; a person sees the list and corrects).
- **D-050 · 2026-12-19 · The `uv_build` range in `[build-system]` follows the installed uv's minor
  (`>=0.14.0,<0.15.0` now), and the session report checks it: a uv outside the range, or a range
  it cannot read (only `>=`, `<=`, `==`, `!=`, `<`, `>` with plain releases are understood), is a
  Rule 2 note.** Why: uv 0.14 resolves an older `uv_build` separately when the range excludes it
  (astral-sh/uv#24006), so builds need PyPI or a warm cache — reproduced: an offline build with
  no cache failed on the old range and passes on the new one; D-037 relies on offline builds.
  uv 0.14.0 had been installed with no report, because the hook compared uv only with PyPI's
  newest release. An unreadable range warns rather than passes, so the check never goes quiet
  by accident, and so do two `uv_build` entries (uv combines them; the check reads one). The
  reviewer agent showed that a pyproject.toml in UTF-16 (PowerShell 5.1) or nested too deep
  escaped the handler and lost the whole report: it is skipped now. Alternatives: a
  repository-rules test in CI (setup-uv installs the newest uv, so
  every upstream minor would turn CI red with no change of ours, rule 11); `required-version`
  pins for uv (a stale pin fights rule 2); `packaging` for the specifiers (the hook runs with
  `--no-project`, standard library only).
- **D-051 · 2026-12-19 · Fetcher (LUY-022): one `Fetcher` per job; a synchronous API over an
  `httpx.AsyncClient` on the fetcher's own loop (`asyncio.Runner`), each attempt under
  `asyncio.timeout(20 s)`; only `https://` on `ALLOWED_HOSTS` (raw host bytes), redirects
  followed by us (each `Location` checked by a response hook, bodies unread, at most 3); 3
  attempts for 429/5xx/timeouts/network errors, 2 s and 5 s apart or `Retry-After` up to 30 s,
  longer ends the fetch; `Accept-Encoding: identity` only; 4 MB cap; conditional GET by
  `Validators` the caller keeps; `Page.charset` from an allow-list; only `FetchError`, with our
  own text, leaves `get()`.** Why: ENA answers 411 KB of UTF-8 with no ETag, Last-Modified,
  compression or redirect (measured 2026-12-19), so conditional GET is kept for later sources,
  nothing is stored for ENA, and changes are found per outage (its `__VIEWSTATE` makes a page
  hash useless). The security-auditor agent showed that httpx's timeouts bound one read each:
  headers sent a byte at a time or endless `100 Continue` responses (httpcore skips them in a
  loop) held a synchronous client forever, and a deadline checked between reads never ran;
  httpx exposes no network backend to bound reads, and `asyncio.timeout` cancels at every read
  (anyio checkpoints even on buffered data). It and the reviewer agent showed that
  `URL.host` IDNA-decodes `xn--` labels and raises with their text, past every handler, and
  that httpx parses `Location` before our code sees it (a protocol error, retried); hence raw
  bytes, the response hook and the catch-all. httpx's own redirects read every redirect body
  whole. A cron run every 30 minutes makes long waits pointless: the next run retries.
  Identity only: no decompression bomb, and ENA does not compress. A server-named codec can be
  pathological (`punycode`: hours on 4 MB), so parsers decode with an allowed charset and give
  BeautifulSoup text; the charset comes from a fixed table of spellings, because
  `codecs.lookup()` caches every name it is given, misses included, for the life of the process.
  A handshake the deadline cuts leaves its socket to the garbage collector (httpcore closes it on
  `Exception` only), so `close()` collects; and a log record that kept the exception object
  kept that socket (pytest keeps records, as Sentry's breadcrumbs will): logs get `str(exc)`.
  An unexpected exception is logged with its class and innermost file and line, never its text,
  so our own bugs stay findable behind the catch-all. Alternatives: a synchronous client with
  deadline checks (blind before the headers); threads with a join timeout (a hung thread keeps running); a custom httpcore
  backend (private API); offering gzip (decoded chunks can reach ~1 000 × a read before the
  cap); a job-level hard limit only (one hung page would stop every other source: both are
  used, LUY-067).
- **D-052 · 2026-12-20 · ENA fixtures (LUY-023): `scripts/save_fixture.py` cuts the planned
  announcement (`span#ctl00_ContentPlaceHolder1_attenbody`) and the emergency log
  (`table#ctl00_ContentPlaceHolder1_vtarayin`) out of ENA's page as byte-exact slices (CRLF
  kept: `-text` in `.gitattributes`), one file per Yerevan day and language, recorded with
  source URL, time, parts and SHA-256 in `sources.json`; older pages come from raw Wayback
  Machine captures (`<timestamp>id_`); a page that repeats a fixture is skipped, and a part that
  may name people is never saved: marker words (sole trader, owner, family, citizen, natural
  person, ENA's short «քաղ․ “…”», a quoted name as «բաժանորդը» or «առանձնատունը»), a quoted
  surname followed by no legal form or place word, a phone number, Word's author metadata, read
  in the markup and in the text with and without spaces between tags; companies and places
  named after people stay.** Why: the live page holds one announcement; the Wayback
  Machine has ~250 captures since 2017, with the same element ids since 2017 (the table since
  2020), and its old pages hold formats today's lacks: «։» in times, digits split across Word
  tags, Word's conditional comments (99 % of a 2020 page's 845 KB), one «Երևան քաղաքում» block
  instead of districts, a year in the lead line, quotes as private-use U+F6B6/U+F6B7. ENA's
  announcements name sole traders («…» ԱՁ, ИП), owners («սեփականատերեր՝ «Ա. …»») and citizens
  («քաղ․ “Ա. …”»): 34 of the 74 pages first saved did, today's too. Marker words alone let 9
  through (the short «քաղ․», names with no marker: «“Ա. …” բաժանորդը», ««…» առանձնատունը», a
  workshop under a full name), found by the reviewer and security-auditor agents; hence the
  quoted-surname rule, measured on every fixture (false hits fixed: -ության, -կայան, Էրեբունի,
  «…» ոչ բնակիչ-բաժանորդ after companies and stations, CSS `font-family`). The line is drawn at
  the legal form: an LLC is a legal person even under a person's name, a sole trader is not. The
  repo is public and the rules forbid personal data in fixtures; masking the names would
  rewrite the text a parser test then relies on, and finding every name is guesswork, so such
  pages are left out; the data test applies the saver's rules again (a fixture saved under older
  ones fails, `save_fixture.py prune` removes it) and a word list of its own, and the parsers
  meet these forms with made-up names. Left: 34 distinct Armenian announcements, but only 3 of
  2025–2026 (LUY-129 adds live ones). Hashes make "never edited by hand" testable;
  git on Windows would turn CRLF into LF in the working tree, so the parser would not meet
  ENA's line endings. The log is no archive: ENA drops rows (2 826 on 2026-12-13, 933 today,
  not the oldest ones), and pages fetched five hours apart held 148 and 83 rows, so hy and ru
  are compared only when fetched together; the emergency part is kept for the live hy + ru
  pair and two older hy logs (2020, 2025). The live page comes through the app's `Fetcher`;
  captures through a client of the script's own, because adding `web.archive.org` to
  `ALLOWED_HOSTS` would put an outside host in the cron's reach for a tool run by hand; built
  like the `Fetcher` (an `httpx.AsyncClient` under `asyncio.timeout`, `identity` only, the
  redirect checked before httpx parses it), it follows a redirect only to the same capture and
  retries the Wayback Machine's frequent 503s (30 of 70 captures on the first run). The
  hidden-character scan lets only U+F6B6 and U+F6B7 pass, and only in recorded ENA fixtures. Alternatives: masking names (a rewrite, and
  guesswork); keeping every page (people's names in a public repo); fixtures outside git (CI
  tests run offline); hashing the whole page (it is not stored, and `__VIEWSTATE` changes per
  request); one file per part (twice the files, no gain).
- **D-053 · 2026-12-20 · ENA's emergency log (LUY-024): `luyska.parsers.ena.emergency` reads the
  table into rows (start in UTC, settlement type, name and old district, an area, the street,
  `parse_houses()` of the rest, the subscriber count); the street ends with the first type word
  in small letters, else a last token that starts with a digit is the house; glued type words
  are set apart first; a row that does not fit is kept for an `UnparsedLine`, a page without
  one whole table raises `ParseError`. One outage per start and address of the Armenian page
  only (the hash covers a source tag, the start and the cleaned address; rows ENA lists twice
  become one outage holding both). An outage is open while the log lists it: each run ends, at
  the fetch's time, the open emergency outages of that page it no longer lists, unless the page
  lists no row or more than 5 % of its rows are malformed; a row listed again reopens its
  outage (LUY-028). No subscriber-count column.** Why: of the 933 rows of 2026-12-20, 157
  started within 6 hours of the fetch, 51 more within a week, 225 more within a month, 397
  within a year and 103 earlier; 14 of the 82 rows of 2025-03-25 were still listed 21 months
  later, and the log shrank from 2 826 rows to 933 in the week before, keeping the oldest. A
  fixed window would end real outages of several days early and keep showing rows ENA dropped
  hours ago: ENA's own list is
  the only sign that power is back. Writing the end into `ends_at` keeps the day queries of
  D-029 as they are and gives an end within 30 minutes of the real one; a `last_seen_at` column
  would need a migration and a record of each source's last good run, and would hide every
  outage when the cron stops, where a stale page with its update time is honest. A page that
  lists nothing or is mostly unreadable (a format change, a cut body) would end every outage at
  once, while one bad row must not block closing for good, hence a share, LUY-031's 5 %. A row
  that flaps keeps its outage id when it returns, so it gets no second alert (LUY-063 alerts per
  outage). ENA writes names in capitals and type words in small letters: 249 of the 272
  distinct Yerevan addresses of the three Armenian logs carry such a word, the others are
  blocks and a park («ԴԱՎԹԱՇԵՆ-4 41», «ՕՂԱԿԱՁԵՎ ԱՅԳԻ 2»); capital type words belong to names
  («Գ.ՆԺԴԵՀԻ ՀՐԱՊԱՐԱԿ մ/կայ.» is a station, «Ա-3 ԹԱՂԱՄԱՍ» a block). What follows the first one
  goes to `parse_houses()`, whose `way` already carries a lane, a dead end or a street inside a
  block, which the resolver tries first. An area stands before a second comma in capitals only
  («ՋՐՎԵԺ», «ՀԱԹ»): house lists use commas without a space («165,165»). The subscriber count is
  no part of the event: ENA lists 8 addresses twice at one start with other counts (Հ.ՔՈՉԱՐԻ 27:
  64 and 56). The Russian page drops streets (842 distinct addresses against 925 in Armenian),
  so it cannot key outages; it still parses, so tests compare the two. The map task asks for no
  count; the raw text keeps it for an additive column later. Alternatives: one outage per start
  holding all its rows (ENA drops them one by one, so one hash would cover a changing set);
  `last_seen_at` or a fixed window (above); hashing the Russian text as well (it loses
  streets). Review: the reviewer agent showed that the language was trusted by its label (the
  Russian page read as Armenian parsed cleanly and closed 925 of 925 outages), so settlement
  types are per language now and such a page is all malformed. The security-auditor agent showed
  that a page of 50 valid rows (paging), one row, or one extra space after «ք.» (every hash new)
  passed the 5 % guard and closed most outages; hence a key without case or spaces beside
  punctuation, and a cap: ending more than half of the open outages and more than 200 at once
  (one incident had 157 rows) needs `force` and logs an error. It may hold back a real mass
  cleanup by ENA until a person forces it; a false "power is back" for thousands is worse. A
  check that the page still holds the newest rows was left out: the newest incident ending first
  looks the same. It also found nested unclosed rows quadratic (20 s for a 50 KB page), ASP.NET's
  empty date `01.01.0001 00:00` crashing the parse (year 0 in UTC), and 1.2 GB of memory for a
  4 MB page of attributes: the table's slice alone is parsed, at most 1.5 MB, nested tables and
  rows are refused, years run from 2010 to 2099, names keep to the three scripts. Alternatives
  for the page: a `SoupStrainer` over the whole page (html.parser still reads every tag);
  a regular-expression row reader (fragile with markup).
- **D-054 · 2026-12-20 · ENA's planned announcement (LUY-026): `luyska.parsers.ena.planned`
  reads the Armenian announcement into days (the year nearest to the fetch, a written year wins;
  days of the «նախնական տեղեկատվություն» section flagged `preliminary`), regions (Yerevan, one of
  its districts, a marz), time slots (an end at or before the start, `24:00` included, on the
  next day; several ranges in one slot) and per slot places, notes and, apart, notes naming
  people. A place is a street, block or settlement, the areas named before it (with an Armenian
  comma, a settlement in the genitive, a settlement itself, a block before a street; a smaller
  settlement inside a larger), `parse_houses()` of the rest and `partial`; lists of streets are
  read one street each, with the name before them; an item opening with a number goes on the
  one before only when it holds houses or a way of that street. Notes are subscribers and what
  lies nearby, institutions and companies, lowercase words; people are never streets. ENA's
  planned abbreviations «փ.», «զանգ.», «անց.», «միկրո.» join `_TYPE_WORDS` (a leading «Փ.» stays
  an initial); `type_word(strict=True)` wants an abbreviation's period, and without it two
  letters; house words take the Armenian article and the kind of house («սեփական տները»). After
  a street, text that `parse_houses()` cannot read makes the whole street `partial` (with a
  number in it, the text also goes to the slot's `unread` for review), as do a kind of house
  without numbers, a dropped bracketed remark and a bare name.
  Lines come from a streaming `HTMLParser` that ends where HTML ends the span. A lead without a
  readable day, a clock that is no slot and a slot without a list are unread, never filed
  elsewhere. Limits: 2 MB of markup, 300 000 characters of text, 60 streets an item, 5 000
  places a page.** Why: the fixtures hold 35 announcements of 2017 to 2026 with 70 days (28
  preliminary), 722 slots, 3 153 places (1 211 in Yerevan) and 841 notes; every line lands in a
  slot, a heading or a footer but one (a Kotayk time without a list, 2026-10-12), and 1 place
  has unreadable houses («53 շենքի 2-րդ փակ. 6-8», 2018: the avenue partly, and the text for
  review). ENA writes
  «փ.» 419 times, «զանգ.» 48 times; without them «Ա.Խաչատրյան փ.» had two initials and no type,
  so the matcher could not tell a street from its passage («Աթոյան փ.» / «Աթոյան անց.»);
  `street_key()` is never stored, and the build's review list stayed the same. «Սարի Թաղ» is a
  name, so the parser asks for the period as `street_key()` does. «16 շենքի 7-13 մուտքերը» was
  read as houses 7 to 13 (an article on «մուտքեր»); a regression test holds it. A digitless
  leftover after a street names a part of it («սեփական տներ», a misspelt «առաձնատներ»,
  «ամառանոցները»), and so does text with a number the house parser cannot read: D-048 makes no
  target of unread text, which here would miss the outage; "possibly your address" for the
  street costs less, and the review line stays. The slot's district (since 2026) and the
  place's area let the resolver choose between same-named streets (LUY-027); marz places are
  parsed (their slots are the same text) but wait for «Regions» after 1.0. People go to a field
  of their own so that storage can drop or mask them (data minimisation). BeautifulSoup's
  `insert_before`/`insert_after` look the tag up among its siblings: 10 000 `<p>`s took 7 s,
  20 000 took 46 s; a streaming parser builds no tree and joins Word's runs (`get_text("\n")`
  split «1», «0», «:00» of one time into lines). Review: the reviewer agent ran the fixtures and
  made-up lists and found addresses lost or misplaced: pieces opening with a number glued to the
  street before («Գայի, 26 Կոմիսարների», «Կորի փողոց 12, 15-րդ թաղամաս 3», «թիվ 204 և 206
  տնակային ավաններ» restricting four streets to two houses), a note deciding a whole item («…
  բաժանորդներ Պռոշյան փ. 20/23», «Կորի փողոց 12 և “…” ՍՊԸ»), «Կենտրոն 1 2» as an institution,
  «47» and an Armenian comma making the street an area, a street inside a block, undated leads
  and odd time lines filed into the previous slot, «բացառությամբ» (except) read as the streets
  cut, lowercase words as streets, and a regression of the shared change: non-strict
  `type_word("Փ")` turned the log's «ԱՂԱՅԱՆ Փող.» into two words. The security-auditor agent
  showed that one short item fanned out into thousands of `parse_houses` calls (a 300 KB page
  ran for minutes to hours and needed GBs), that a long area was read again for every item, a
  quadratic trailing-«և» pattern and a list pattern in `houses.py` now fed 2 000 characters,
  that a span end found by pattern could be faked by a script or an attribute, that stand-ins
  leaked into areas and that unread lines had no length cap. A second pass of both found the
  2018 avenue without a target, a quadratic loop in the comma repair, names inside house texts
  made places, «Գրիգոր և Սարգիս Գուրզադյանների փողոց» split at «և», and «-ն» after a time kept
  in the street; and an area ranked again for every item (84 s for 51 KB: NFKC makes 18
  characters of one U+FDFA), long pieces read word by word, a lookahead backtracking over
  digits and a recursion per note or comma (400 frames from one item): the area is read once,
  `_type_of` refuses other characters before normalising and is cached, loops replace the
  recursion. Left, in marzes only (they wait for «Regions»): numbers after a name without a
  type word before a plural one («Կենտրոն 1 2 և Գործարանային թաղամասեր» gives Կենտրոն with
  houses 1 and 2) and notes of a town's slot without the town. Each fix has a test
  (`FOUND_IN_REVIEW`, `test_no_line_is_lost_or_misfiled`, the hostile-page timings, the span
  tests). Alternatives: a grammar library (a dependency, and ENA's text breaks grammars: missing
  commas, unbalanced quotes); reading only the 2026 format (formats change, the old ones test
  robustness); asking a language model (cost, varying answers, hostile text as a prompt);
  reading the Russian page too (D-037: it transliterates and reorders the Armenian); dropping
  people's notes at once (the resolver's task decides what to store, D-052's rules stay in one
  place).
- **D-055 · 2026-12-20 · Resolver (LUY-027): `luyska.addresses.resolve` turns a source-neutral
  `Address` into `OutageTarget` columns and `Line`s (reason, text); ENA's adapters (`resolve_row`,
  `resolve_slot`) live in `luyska.parsers.ena.resolve`. One `Resolver` per run reads each
  settlement's districts, matcher and street districts once and keeps what it looked up; a name
  longer than `NAME_LENGTH` or of characters no directory name holds is never normalised.
  "Possibly your address" is `OutageTarget.partial`: candidates each get the houses' rows,
  partial, and an `AMBIGUOUS_STREET` line. A district or an area narrows several matches to
  those lying in it, keeps one elsewhere that is surer than all of them, and never drops the only
  one; a sure match outside it is only possible when `fuller()` finds a street of a fuller name
  inside. "<street> <way>" is sure only when the way is the street itself or one of the street
  the name alone surely means (`is_way_of`: a name of the way up to the type word before its
  own, or before its numbers when it ends in a lane's type word), or, when the name alone finds
  nothing, when the way was found by its name or an alias (inside the district the name is);
  else the way and the street are both candidates. A district's name (no type word, or a block's) is
  the district only without a house. A settlement needs its name and kind; one named with a
  region is unknown until «Regions». A village or a district may be hit whole, a village
  partially when a house is named; a city never (a line), nor a district with a house. Villages
  of the log and marz places of the plan are one `UNKNOWN_SETTLEMENT` line each. Slots naming
  only companies and institutions make neither a target nor a line. Street targets name no
  district. A target's house text keeps only words that may be part of a house (numbers with
  their letters, small words, type words) and stops before any other (a name, an initial, a
  quote): what it cuts makes the target possible and a line (`shown_houses`). A planned place's
  line is the place as read (areas, street, way, shown houses), never its list item; every line
  text goes through `people_mask()`: the slot's notes naming people, quoted names with an
  initial, remarks in brackets and pieces between commas and «և» holding a marker of people,
  with the name words and name-only pieces beside them. A place left after a note on people
  without houses is partial (the note names one home); initialled names waiting before such a
  note are people. `PlannedPlace.review` holds unreadable house text (it was in the slot's
  `unread`).** Why: the model already says `partial`
  is shown as "possibly your address", so a column would repeat it; the line beside the
  candidates gives an admin the case to settle with an alias (LUY-102). Narrowing without
  dropping: ENA's districts disagree with OSM's (Մինաս Ավետիսյան: Nor Nork in ENA, Kanaker-Zeytun
  in OSM); of Ավետ, Հունան and Մինաս Ավետիսյան the 2020 «Նոր Նորքի 7-րդ զանգ.՝ Ավետիսյան փ.» is
  Հունան's, the one in Nor Nork; the fuller-name rule is D-046's known risk of bare surnames.
  «ՇԵՆԳԱՎԻԹ մ/կայ.» and «ՆՈՒԲԱՐԱՇԵՆԻ խճ.» share a district's key, and «Շենգավիթ փողոց» exists. ENA
  writes a region only beside villages that share a name, and the directory holds no old
  districts: resolving a unique name anyway would put a village of Lori on one of Aragatsotn. A
  house cannot be stored without a street (D-033's CHECK); a partial alert for a whole city or
  district would be a false alarm for thousands, while a village is small. The waiting lines let
  «Regions» find every waiting outage; LUY-031 leaves their reason out of its share. A bank has no
  address in the directory; its slot keeps its outage and raw text. District pages read
  `street_district` (streets cross districts). Measured: of the 2026-12-20 log's 925 outages,
  641 lie outside Yerevan; 279 of 284 in Yerevan reach a target (245 sure: «24շ. Հ.10» is cut
  to «24շ.», possibly). Of the planned
  fixtures' 1 210 places in Yerevan, 1 052 do (976 sure); the 154 unknown streets are directory
  gaps (LUY-130), as are the log's (LUY-123). All fixtures resolve in about 1.3 s. Review: the
  reviewer agent showed that "<street> <way>" alone made the avenue's 2nd lane sure for
  «ԲԱՂՐԱՄՅԱՆ փող. 2 նրբ.» (Բաղրամյան փողոց got nothing), that a name without a type word lost
  its exact street to a fuller one in the district («ՎԱՐԴԱՆՅԱՆ» under Arabkir; 36 such pairs),
  that «ք.ԵՐԵՎԱՆ» alone alerted the whole city, and that an area naming the settlement itself
  cleared the district; the lane check by parent name keeps Ռաֆայել Լեմկինի փողոց (once
  «Բաղրամյան 1-ին փակուղի») sure. The security-auditor agent showed that masking the parser's
  notes alone let names into lines four ways (after «բացառությամբ», in an item too long to read,
  through a «եւ» the parser rewrote, before «ընտանիք»), so the parser takes people out first,
  slices its text, walks back over a person's name, and lines hold no list item; that areas of
  U+FDFA cost 51 ms a place (4 min a page), hence the character gate and the cache; that a street
  before a quoted company («Կորի փողոց 12 «…» ՓԲԸ») was a note, no place and no line (fixed in the
  parser); that a line of an outage scoped to the page could hide another's (`line_values` now
  refuses it). A second pass of both: the reviewer agent found the name walk making a street sure
  whole for one family's home, a lane of another surname accepted through an untyped parent
  («Ռուբինյանց փողոց նրբ», no period), and ways with no street alone (a block's 5th street) or
  equal to the street turned possible; the security-auditor agent found names in
  `house_text`, the column shown to everyone (D-048 keeps what follows a number: «12
  Ա.Օրինակյանի», «12 «Ա. ՕՐԻՆԱԿՅԱՆ» ԱՁ»), glued initials, names listed before a plural
  marker, brackets and «և» pairs in unread items, and a mask cost of texts times notes (notes
  are now looked up by first word). The house text is safe by construction (an allow-list); the
  lines are a safety net over admin-only text (D-035, deleted after review, LUY-102), not a
  guarantee: finding every name is guesswork (D-052). Known risk, for «Regions»: an area without a settlement word that names a village
  of the directory moves the address there; it will need the marz or the kind. Alternatives: a
  `possibly` column (a migration for what `partial` says); keeping only matches inside the
  district (drops Մինաս Ավետիսյան); choosing the best-ranked candidate (D-046 forbids a silent
  choice); no line for waiting places (nothing would find them when villages come); a district
  target with the house in `house_text` (CHECK refuses it); one line per slot (loses which place
  failed); the list item as line text with names masked (the parser cannot find every name).
- **D-056 · 2026-12-20 · Storing a run (LUY-028): `luyska.parsers.store` upserts outages with one
  `INSERT … ON CONFLICT (content_hash) DO UPDATE` of start, end, source URL, raw text, language
  and `updated_at`, only where one of them differs; an outage's targets are replaced when the
  run's multiset differs from the stored one; lines are inserted `ON CONFLICT DO NOTHING`.
  `luyska.parsers.ena.store` runs ENA's pages: the log (then `close_unlisted`, same
  transaction) and the planned announcement (a slot resolved once, its rows on each span's
  outage). A planned outage is one span of a slot, keyed by the source, the day, the region and
  the slot's lines with each time as «#» (casefolded, spaces folded, no end marks; the key's own
  copy of the time pattern), then the span's order among the distinct spans of that key: a list
  repeated at the same time is one outage. Its raw text is the day's lead and the region's line
  as written (new `PlannedSlot.heading`), each through `people_mask(())`, and the slot's lines
  through `people_mask(slot.people)`; emergency texts are masked cell by cell and cut after;
  hashes keep ENA's unmasked text. A slot holds at most 8 spans, a page 1 000 outages.** Why: a
  key without the times makes a moved slot update its outage (LUY-062 says "moved": its key
  holds the announced start) instead of a second outage that alerts again beside the old one.
  The fixtures show both repeats: 2022-08-09 and 2024-02-24 list slots of a day again in their
  preliminary sections at the same times (one event: one outage), 2026-10-12 one Gegharkunik
  list at 11:00–12:15 and 12:30–13:45 (two outages). The day and the region stay in the key: the
  same list on another day or in another district is another outage. Keying ENA's lines, not
  the parsed places, keeps the keys when the list parser improves (LUY-130 will); the parsed day
  and region and the slot's lines still count, so `test_outage_keys_stay` pins a digest of every
  fixture's keys and a change that moves them is a decision of its own. Folding absorbs
  respacing and Word's paragraphs; NFKC is left out (quadratic on U+FDFA, D-040; lines are
  cleaned). Updating only on a difference makes `updated_at` mean "last changed" and lets a page
  fetched every 30 minutes write nothing (no dead tuples in PostgreSQL); RETURNING gives the
  written rows, a pre-select the unchanged ones' ids, a second select any a concurrent run
  stored. The lead and heading make the raw text readable again by `parse_planned` (LUY-102:
  the district chooses between streets); changing what the raw text holds later costs nothing
  (the next run updates it; the key ignores it). Hashes of ENA's own text stay when the mask is
  tightened; they stay internal. Review: the reviewer agent found the lead, heading and lines
  masked as one text, so a note spanning two paragraphs took everything from the lead's last
  comma (day, district, time), one masked emergency text losing the second row's start and both
  counts, targets compared as sets (duplicates of overlapping runs never repaired), and keys
  depending on the parser's patterns with nothing pinning them. The security-auditor agent
  found one line of thousands of time ranges multiplying a slot's rows into gigabytes (each span
  an outage holding all of them), a masked malformed row longer than `LINE_LENGTH` failing the
  whole run for as long as ENA listed it («ԱՁ» → «[…]»), the lead masked again for each of 15 000
  slots (17 s), a first name kept across a line break, and a name before a lane (««…» ԱՁ 2 նրբ.
  6») reaching `house_text`, shown to everyone (LUY-027's code: `shown_houses` now cuts the way
  as it cuts houses, where the way is shown). A second pass of the reviewer agent found that cut
  taking streets inside blocks too («ԱԵՐԱՑԻԱ թաղ. ՀԵՐՈՍԻ փող. 5» became house 5 of the block and
  a false `UNREADABLE_HOUSES` line: ENA writes names in capitals), so up to three plain capital
  words that a type word follows directly stay (a street's name, public); an initial, a quote,
  another script or a word of two letters («ԱՁ») still cut it. One of the fixtures' 115 ways is
  cut (a marz place); line texts keep the way as read (masked, for admins). Each has a test. Left: a repeated list that loses one of its times shifts the other's order (a false
  "moved"; LUY-131 matches by start), a withdrawn slot keeps its outage (LUY-131), a page of new
  keys every run adds up to 1 000 rows each time (LUY-031 alerts), a relisted mass of old
  emergency rows reopens without a cap (LUY-063 alerts no one on a flood), overlapping runs
  (LUY-029 takes an advisory lock), unread lines of a page share one hash across announcements
  (rare: one in the fixtures; LUY-102 deletes resolved lines after 30 days). Alternatives: times
  in the key (a moved slot is a second outage); the parsed places as key (keys move with the
  parser); one outage per slot with its spans in a child table (a migration, and alerts are per
  outage); ordering a list's spans by start (a withdrawn earlier time shifts it the same way);
  updating every row each run (`updated_at` meaningless, 925 writes every 30 minutes);
  select-then-insert (two overlapping runs collide on the unique index).
- **D-057 · 2026-12-20 · The run (LUY-029): `flask parse-outages` calls
  `luyska.parsers.ena.job.run_ena`, which takes one transaction-level advisory lock on a
  connection of its own (PostgreSQL), fetches ENA's Armenian page once with `limit=MAX_BODY`,
  then stores the emergency log and the planned announcement as two parts, each its own
  transaction (it commits, or rolls back alone and the other runs) under statement, lock and idle
  timeouts. A run that finds the lock held stops before the fetch and exits 0; a failed part
  exits 1. Failures are logged as our own text: fetch and parse messages, database errors by
  class names, anything else by class and place. `--force-close COUNT` lets a person who checked
  the page end that many unlisted outages at once beyond D-053's cap, and is never read from
  the environment. The emergency table holds at most 10 000 rows. A grouped outage's rows are
  sorted in its raw text.** Why: both parts sit on one page, so one fetch serves them, and a
  part's failure (ENA changed the table) must not stop the other. One lock for the run keeps
  the order of fetches: with a lock per part, an older page stored after a newer one reopened
  what the newer closed (reviewer agent). The lock is transaction-level because a pooler in
  transaction mode (PgBouncer at Neon or PlanetScale) takes and releases a session-level lock on
  different server connections; an open transaction keeps its own, and its idle timeout ends it
  when the process is gone, so a dead run cannot keep every later run skipping (security-auditor
  agent: a lock held by a vanished client lasts until TCP keepalive, about 2 h). The part's
  timeouts bound a stuck statement or row lock the same way. A skipped run exits 0 because the
  run holding the lock does the work; LUY-031 alerts when runs keep skipping. The limit is the
  fetcher's 4 MiB: what both parsers may read (about 3.7 MB), the largest page seen about 1.4 MB
  (the task said about 2 MB; that would refuse a page each parser accepts). A run longer than
  the lock's idle timeout (10 min; the fetch takes 2.5 min at most) would go on without the lock;
  accepted. The service commits
  per part (unlike other commands) so that the cron endpoint can call it as the CLI does. A run
  against ENA's live page stored 1 459 emergency and 42 planned outages in 2.4 s, and showed ENA
  listing the rows of one start in another order on every fetch, so a grouped outage counted as
  changed every other run: its rows are sorted now. The security-auditor agent also showed
  Flask reading `FLASK_PARSE_OUTAGES_FORCE_CLOSE` for the option (set once, the cap would be gone
  for every run), a bare `--force-close` applying to whatever page the next run fetched (now a
  count the refusal printed), exceptions logged as objects (their frames keep the page), a
  failed rollback leaving the run with the first error's text in its chain, and 20 000 rows of
  a hostile table becoming as many outages every run. The parsers are imported inside the
  command: 0.2 s each web worker would pay. Alternatives: a session-level lock for the run
  (pooler), per-part locks (order), waiting for the lock (two runs would store one page twice
  in a row), one transaction for the whole run (one part's failure would lose the other),
  `--force-close` as a flag (lifts the cap for any page).
- **D-058 · 2026-12-21 · ENA's Yerevan names in the directory (LUY-123): every Yerevan street,
  block and station name of the saved emergency logs (and the names labelled without a street)
  is settled in `data/street_overrides.json`: a misspelling one letter off of ENA's gets an
  alias (Բագրատունյանց, Սասունցի Դավթի, Արամ Չոլաքյան, Ռուսթավելի); OSM's own typo a corrected
  name merging it (Ֆիզկուլտուրնիկների); a place the evidence shows real becomes an entry with
  district, ru and en (Freedom Square, Circular Park, Zakaria Kanakertsi Street, Nork Block); a
  name nothing identifies goes into a new section, `unidentified`, as ENA writes it, with where
  it was seen and what was tried (ԳՈՐԾԿՈՄԻ, ԶԵՅԹՈՒՆԻ 4 and 8, ԷՋՄԻԱԾՆԻ խճ., ՀԱՂԹԱՆԱԿԻ). The
  build reads and checks that section and makes nothing of it. Tests keep each such name
  labelled `[]` and matching nothing, every Yerevan name of a saved log labelled by hand (a row
  without area or way reaching exactly its labelled streets), and a name labelled with one
  street a sure match of it, but for the names the labels' `unsure` lists with a reason. The
  matcher never finds a name without a type word by its shortened form.** Why: a name that
  reaches no street is an outage nobody is alerted to, and one that reaches it only as
  "possibly" warns its street's followers less clearly. The evidence for the new entries:
  ENA's rows at the same start (Freedom Square with Թումանյան 14 to 54, Մոսկովյան 35 and
  Մաշտոցի 42 and 46; the Circular Park with Աղայան, Տերյան, Մոսկովյան and the Երիտասարդական
  station; Նորք with Դավիթ Բեկի and Արմենակ Արմենակյանի, streets that run into it), the
  2024-02-24 announcement filing «Նորք թաղ. 36» under Նորք Մարաշ, and for Zakaria Kanakertsi,
  which OSM lacks, news reports and church listings. Նորք is a block of Nork-Marash, the
  district named after it and Marash; ENA numbers the blocks of Nor Nork (ՆՈՐՔԻ 4 մկշ.), so
  the bare name is the old village. The park has no type word: «այգի» would be a new type for
  one name, and an untyped entry already fits any type. Unidentified names are not guessed:
  Haghtanak has a block and 18 numbered streets, Zeytun probably old numbered names as Nork's
  were, and a wrong street alerts the wrong people while a line at least reaches review
  (LUY-102); LUY-132 looks for them in the council's renaming decisions. Labels: 17 names of
  the logs were missing from `yerevan-street-names.json` and are added, each checked against
  the directory and the rows beside it. Measured: the 2026-12-20 log's Yerevan outages reach a
  target 283 of 284 times (279 before), 11 more of them sure; the planned fixtures' Yerevan
  places 1 056 of 1 210 (1 052), the other 150 unknown streets LUY-130's. Review: the reviewer
  agent showed that an alias «Մոնթե Մելքոնյան փողոց» (ENA's type word for the avenue) made
  «Մ. ՄԵԼՔՈՆՅԱՆ փող.» the avenue's for sure through the initials step, hiding Nor Nork's
  Մելքոնյան փողոց even under that district: the alias is gone and the name stays a candidate
  (`unsure`), as does ՀՈՎՀԱՆՆԻՍՅԱՆ Հ. (an initial; the only Հովհաննիսյան street has no first
  name). It also showed that the untyped park made a bare «ԱՅԳԻ» or «ԱՅԳՈՒ փող.» the park's for
  sure by the shortened step, as «ՃԱՌԱԳԱՅԹ» already was Հյուսիսային ճառագայթ's: an untyped
  name fits every type, so its last word alone is no evidence, and the matcher no longer
  shortens one. Known risk, kept: a numberless «ՆՈՐՔԻ մկշ.» or «Նորքի զանգված» is Nork Block
  for sure, since every block word is one type; ENA writes Nor Nork's blocks with their
  numbers in every fixture. Alternatives: renaming OSM's «Չոլագյան» to ENA's «Չոլաքյան» (both
  spellings of the surname are in use and OSM's ways agree; an alias costs nothing); a park
  type word; the unidentified names as a list in a test (the task asked for the overrides
  file, where the street data's decisions live); Khaghag Don's 1st lane as a new entry (one row
  of evidence; the street is alerted, possibly); a resolver rule calling an initials match
  "possibly" when a surname-only street lies in the announced district (more rules for one
  name).
- **D-059 · 2026-12-21 · Planned names the key misread (LUY-130, rescoped): `street_key()` reads
  two Armenian letters and a period as initials («Հր.», «Եր.», «Եզ.»; never a type word such as
  «խճ.»), drops a lone «ի» after a hyphen («ՔԱՆԱՔԵՌ ՀԷԿ-Ի») and the `_FILLERS` «անվան» («Գ.Նժդեհի
  անվան հրապարակ») and «ՀԱ»/«ՀԱԹ» (ENA's abbreviation of Հարավ-արևմտյան, the Southwest massif of
  Malatia-Sebastia, before its blocks), and knows ENA's «պող» without its period as an avenue,
  with no Latin spellings; the matcher lets initials agree when one starts the other (ENA's «Գ.»
  and OSM's «Գր. Հարությունյան»). The task's other parts became LUY-134 (other forms and lanes),
  LUY-135 (numbered streets), LUY-136 (Nor Kharberd), LUY-137 (notes and lists the parser takes
  for streets), LUY-138 and LUY-030 (hand labels for the 781 planned names and the 95 % test).**
  Why: the 150 places without a street were five kinds of work, each at least half a day
  (rule 5); the key's misreads come first because they also fix names the fixtures never
  showed. Two-letter initials: «Հր.Քոչարի» was a longer name than Հրաչյա Քոչարի and found
  nothing, and two letters tell more first names apart than one (Հրաչյա from Հովհաննես); OSM's
  one «Գր. Հարությունյան» then became initials too, and «Գ.Հարությունյան» stopped matching it,
  hence the agreement by prefix (found by diffing every fixture's targets). «Գր. Լուսավորչի»,
  which found nothing, now reaches Grigor Lusavorich Street. «ՀԱ» as a filler instead of seven
  aliases: an alias «ՀԱ Բ-1 թաղամաս» could not be found by the search, where own names rank
  before aliases (D-049) and the short words «ՀԱ» and «Բ» begin ten other blocks' names by
  sound. Known limit: «ՀԱ Բ-4 թաղամաս» reaches both the Բ-4 block (Malatia-Sebastia) and
  Nubarashen's Բ-4 microdistrict as "possibly", since «ՀԱ» was the only difference; before, it
  reached nothing. Measured: 11 places of the planned fixtures now reach their street (1 067 of
  1 210 in Yerevan), and no other place or log row changed its targets (every one compared
  before and after); the review list of the build is unchanged. Review: the reviewer agent
  showed that with «ՀԱ» dropped, «ՀԱԹ թաղ. 12» keyed as the bare «թաղ» and was Սարի Թաղ for
  sure, as a lone «թաղ.» or «նրբ.» already was (the end of «Սարի Թաղ», of a lane «… նրբ»): a
  filler now stays when nothing else names the place, and a lone abbreviated type word keys
  to nothing (a whole one, «Փողոց», keeps its word). Alternatives: initials of any
  length (Russian «им.», "St." become initials); «պող» as a bare abbreviation everywhere
  (`type_word` already reads one without its period outside names); aliases per block with a
  search change (D-049 is the search's own decision); keeping LUY-130 whole (days of work in
  one task).
- **D-060 · 2026-12-21 · Withdrawn planned outages (LUY-131): an additive `outage.cancelled_at`,
  set at the fetch's time on each live planned outage of the page that starts after the fetch,
  on a day the announcement still announces, whose hash the run no longer lists; never
  deleted; listed again, the upsert clears it (same id). Each day is decided alone: it keeps
  its outages when more than 5 % of the announcement is unread, a line holding a time is unread
  in it (or outside any day), it lists no slot, or its losses are more than 2 and more than a
  quarter of its outages stored by the run of the newest loss (`created_at` = that run's fetch
  time); losses are its unlisted coming outages, those withdrawn before included unless the run
  that withdrew one stored an outage of the day at an overlapping time (an edit). Refused days
  go too when `--force-withdraw COUNT` allows that many (the count the refusal logged). Each
  refused day is an error naming the date, every withdrawal a warning. A list's spans
  take its stored outages by start (a live one first), then the live ones left that have not
  begun, by start (a moved time), then the lowest order free (a new outage), instead of the
  order they appear in; at most 1 000 orders of a list are looked up.** Why: deleting while no
  alert went out still needs a mark once one did (LUY-062 must tell people), so one rule for
  both; a kept row keeps its id when ENA lists the slot again, so its alert is not sent twice
  (as D-053 reopens an emergency row), keeps the admin's lines (a deleted outage takes them
  along) and the history. A day that left the page is a new announcement replacing the old
  one, not a withdrawal; a whole day ENA cancels looks the same and is not caught (accepted).
  Only outages that have not begun: ENA dropping a running or finished slot says nothing about
  it happening, and a begun outage never "moves". A false "cancelled" is worse than a missed
  one (people would not prepare), and a refusal costs only the state before this task plus an
  error a person reads, so the guards are strict until LUY-139 measures how ENA edits a day:
  ENA's usual edits (a slot re-listed with a street more, again and again) pass on any day,
  since an edit leaves a successor at its time; a page cut short (a stray
  `</span>` ends the span early: everything after it is lost, unread nowhere) loses a day's
  last slots or leaves a day without slots, and is refused unless it lost two or fewer, or a
  quarter (the fixtures: 1 to 52 slots a day). Losses withdrawn before count again, so runs
  cannot take a day away a share at a time; the base is cut at the run that stored the newest
  loss, so a re-keyed page's own new outages never dilute it, in its run or any later one (a
  re-key's withdrawals, forced, have successors and stop counting). A slot whose time the
  parser no longer reads is an unread line holding a time, which holds its day back whatever
  the share (real pages: once, a bare «11:00–16:00» of 2026-10-11); the share is for lines
  without a time. Days are decided alone because a cut or an unread line spoils its own day
  (and the days after it leave the page), not the days before. Here `force` lifts every
  guard of the refused days, all of them: a count per day would need a syntax of its own for
  a rare case. Matching: D-056 ordered a list's
  spans as they appear, so a list at 11:00 and 12:30 that lost 11:00 gave 12:30 the 11:00
  outage (a false "moved") and the 12:30 one stayed; a list that gained an earlier time moved
  its outage there. The hash stays the list key and the order (`outage_hash`;
  `test_outage_keys_stay` unchanged: with nothing stored the orders are as before), so a list's
  stored outages are found by their hashes, orders 0 to its spans and one more, then twice as
  far while all are found: orders have no gap, since a new outage takes the lowest free one.
  Measured cost: one query of about twice the page's outages (129 at most in the fixtures).
  The migration uses plain ALTERs, not batch mode: a batch rebuild rewrote the table's CREATE
  TABLE (quoted name, other order), which `test_every_migration_reverts_exactly_what_it_applied`
  compares; SQLite 3.35+ adds and drops a column in place and restores the text exactly.
  Review: the reviewer agent showed the share counted after the upsert, so a page whose every
  list changed its words counted its own new outages and withdrew all the old ones silently,
  and once refused, the next run let them go; it showed the moved step rewriting an outage
  that had begun (09:00 and 14:00 listed at 15:00 alone at 10:00: the 09:00 one became 15:00,
  the 14:00 one was withdrawn); and that ENA's usual edit (a street added to a slot) gives a
  withdrawn outage beside a new one at the same time, so LUY-062 sends no cancellation notice
  where a live outage of the same day still covers the place at an overlapping time. A first
  fix cut the base by id, which follows a run's slot order: losing a day's first half counted
  a smaller base than losing its last half; hence one `created_at` per run. The
  security-auditor agent showed a stray `</span>` withdrawing a day's last slots, or every
  outage of a day left with its lead only (the share was per page, half, with a floor of 3),
  runs of 4, 2, 1 and 0 of 8 slots withdrawing all 8 in two hours without a log line, and a
  page listing one list at new times piling up its withdrawn outages, all read every run:
  hence the per-day, cumulative, logged guard and the lookup cap. A second pass of the reviewer
  agent showed one slot of 24 whose time ENA bracketed withdrawn (4 % unread, under the share),
  one cut day holding back another day's edit (the guard and `force` were per page), and the
  cumulative count refusing a small day's third edit and every edit after a forced re-key:
  hence unread time lines per day, days decided alone, and edits with a successor not counted.
  Left: a cut losing two
  slots or a quarter of a day passes; a scan of the page after the span for a lost time or
  lead was left out (the full page's tail is unknown: the fixtures hold the span only;
  LUY-139 looks). Alternatives: deletion while no alert went out (above); a `last_seen_at`
  column (D-053's reasons); withdrawing on a day that left the page (each new announcement
  would cancel yesterday's); a list-key column to find a list's outages (a migration and a
  second key to keep stable); keying spans by start (moves every stored key, and a moved time
  becomes a new outage); `force` for the cap only (above); withdrawing only after two runs
  miss an outage (a stray tag stays on the page).
- **D-061 · 2026-12-21 · The planned fixtures' names that are other forms of mapped streets, and
  lanes OSM lacks (LUY-134): each is settled in `data/street_overrides.json` by D-058's rules. An
  alias where the evidence ties ENA's form to one entry (Օրբելի for Orbeli Brothers, Սև Քարեցի
  Սաքոյի, Նազարբեկյան փողոց for the block, Դանիել Վարուժան թաղամաս, Նեկրասովի for
  Loris-Melikov, Անդրանիկ Մանուկյան and ENA's misspelt «Ա. Մաներկյան» for Malatia's Manukyan,
  the official «Սուրբ Աբգար թագավորի», whose shortened form ENA writes). An entry where the city's
  toponym register or the council's 2018 annex shows a street OSM lacks (Դուշանբեի, Գրողների,
  Արհեստավորների 1-ին and 2-րդ; Ջահանգիր աղայի, Shahinyan's 4th lane renamed in 2016, OSM's lane
  merged in, slug `jahangir-agha-street`), where ENA lists a lane or dead end with houses that
  OSM lacks (Բաղրամյան's 1st lane and 2nd dead end, Թումանյան 1-ին անցուղի, Արամ Խաչատրյանի
  2nd lane, Այգեձորի 1st dead end, Նորքի 1st and 2nd lanes, Քոչարյան նրբանցք), and for the old
  Malatia, as LUY-123's Nork. A street's only lane in OSM is ENA's lane with or without «1-ին»
  (Գլինկայի, Նանսենի, Կորյունի, Մոսկովյան), and Ներքին Շենգավիթ 11-րդ's 1st and 2nd dead ends
  its «1, 2 նրբանցքներ» (the numbers match; the street has no lanes). Unidentified: a lane where
  OSM has only a dead end (Լվովյան) or none (Սայաթ-Նովայի), an unnumbered name of numbered
  streets or lanes (Կողբի, Արհեստավորների in three forms, Տիգրան Մեծի նրբանցք twice; LUY-140
  makes them candidates), the group «Նուբարաշենի Բ թաղամաս» (LUY-140), a Kond lane in no register
  (Թափառաշրջիկների), Parakar's «Մայրաքաղաքային փողոց» (Armavir marz: it waits for «Regions»)
  and «Բաբաջանյան այգիներ». `former` also takes a source's name for a place that another entry
  carries: ENA calls Avan's Varuzhan block «Դ. Վարուժանի փողոց», Malatia-Sebastia's street, so
  the announced district chooses and without one both are candidates. `street_key()` reads a
  last Armenian genitive type word as the name's own type («Այգեձոր փ. 1-ին նրբանցքի», declined
  by ENA's sentence): a genitive modifies the type word after it, and there is none.** Why: the
  forms are ENA's; the register (gis.yerevan.am, found by the research agent: official names,
  previous names, council decisions) and the council's annex are the city's own lists, and each
  why names the rows ENA lists beside the name. A street's only lane is called both «the lane»
  and «the 1st lane»: OSM's Moskovyan lane is «1-ին» in Armenian and unnumbered in Russian; an
  entry of its own would split the lane's followers in two, while the alias's risk, a second
  lane OSM lacks, still reaches the street's own lane. The Varuzhan names reached Daniel Varuzhan
  Street in Malatia-Sebastia for sure, under Avan's heading twice: a false alert there and none
  in Avan; ENA's log names no district, so a «Դ.ՎԱՐՈՒԺԱՆԻ փող.» row is now possibly either, and
  so is the full name (an own name keeps a `former` alias beside it); under Malatia-Sebastia's
  heading the street alone, under Avan's the block for «Դ.» and both for the full name (the own
  name outranks the alias; no announcement wrote it so). A narrower alias «Դ. Վարուժանի փողոց»
  was tried: keyed as OSM's alt name «Վարուժանի փողոց», it pushed that alias off the street and
  kept the block under Malatia-Sebastia's heading. «Ա.ՄԱՆՈՒԿՅԱՆ» was Alek Manukyan's for sure;
  with Andranik's name on Malatia's Manukyan it is either, as the register shows two «Ա.»
  Manukyans: Kentron's rows written with the initial alone are now "possibly".
  Measured: the planned fixtures' Yerevan places reaching a street 1 067 → 1 101 of 1 210 (the
  key alone moved five «… նրբանցքի / փակուղու» ways from their street to the lane itself,
  Lemkin Street among them); all 4 349 fixture places diffed after each step, only the intended
  43 moved, no log row; the build's review list unchanged. The slug of Shahinyan's 4th lane
  goes: no page uses slugs yet; a database seeded before keeps the old row (the seed lists rows
  that left the files), and its matcher then sees two streets for the lane's old forms: delete
  it there. After launch a renamed entry keeps its slug. Probing: the register's «Մ. Լորիս-Մելիքյան
  փողոց» as an alias read «Լորիս» as a first name, and a bare «Մելիքյան փ.» (2019) reached
  Loris-Melikov Street: it is left out; another initial gives only a surname candidate, and a
  2nd lane is never caught by a 1st lane's alias. ENA's «Մելիքյան փողոց 3, 5/1» under
  Malatia-Sebastia may be Միքայելյան (a later list writes «Միքայելյան 5/1»): unproven, left to
  the labels (LUY-030). Review: the reviewer agent showed the «Ա.» Manukyan collision (kept and
  pinned by a matcher case), the untested Malatia-Sebastia heading and the full name under Avan
  (both tested now), the old slug's row, and no test holding Russian genitives as modifiers
  (added); Russian declines the title only («улица Джангир-аги», as «Осман-паши»). Alternatives: entries for the single lanes' numbered forms (two entries
  for one lane); unidentified for every lane OSM lacks (a line per outage where ENA's row proves
  the lane); a resolver rule for a block of another type inside the district (one name; `former`
  is the data's tool for a shared name); a group entry «Նուբարաշենի Բ» (it alerts no Բ-N
  follower); importing the register now (its terms come first: LUY-141).
- **D-062 · 2026-12-21 · The planned fixtures' numbered streets that OSM lacks or renamed
  (LUY-135): Yerevan's toponym register (gis.yerevan.am's ArcGIS street and area layers,
  1 581 lines with official names, previous names and council decisions; read once, by hand,
  as evidence) is asked first. A previous name the register gives becomes an alias of the OSM
  entry at its place: Ներքին Շենգավիթի 2-րդ, 3-րդ, 4-րդ, 7-րդ, 8-րդ (Norayr Karganyan, Benik
  Petrosyan, Levon Hayrapetyan, Koryun Hakobyan, Evgeny Bayburdyan; renamed in 2023),
  Ավանի 7-րդ and its lanes (Marshal Khudyakov, 1984), Այգեստանի 6-րդ (Shara Talyan),
  Արաբկիրի 35-րդ (Svetlana Grigoryan), Զեյթունի 10-րդ (Davit Anhaght), Նոր Արեշի 26-րդ
  (Sofia). A form the register's ways explain is an alias too: Նոր Արեշի 41/1 (the 41st
  street's lane: OSM's «Վարդաշենի 5/1-րդ փողոց» lies on the register's 5th street's lane),
  Սարի Թաղի 5-րդ and 6-րդ շարք (rows of the pair OSM maps as one), Նորագավիթ 1-ին's «1, 2
  նրբանցք» and its 3rd to 5th (its dead ends, D-061). `street_key()` reads ENA's misspelt lane
  words «նրբանք» and «նրբանց(ի)», which made «1-ին փողոցի 3-րդ նրբանք» house 3 of the street. An entry where the register has a street OSM lacks
  (Վարդաշենի 2-րդ). Unidentified where neither has it (Այգեստան 12-րդ, the numbered Ավանեսովի
  streets, Էրեբունի 11, Նար-Դոսի 2, Նոր Շենգավիթ's and the Նոր Ուղի collective farm's
  streets) or the form fits two (Շահումյան 8: the Shahumyan district's 8th, now Andranik
  Manukyan, or the S. Shahumyan series). The register also corrects LUY-134 (D-061): Tumanyan's
  1st passage is Avag Petrosyan Street (2004) and Baghramyan's 1st passage Silva Kaputikyan
  Street (2007), not entries of their own (the register has no 1st lane of the avenue; ENA's
  «1-ին նրբ.» is the passage's lane word); Baghramyan's 2nd dead end lies in Arabkir only;
  Lvovyan's lane is the register's name of OSM's dead end, and Moskovyan's «1st lane» its 1st
  dead end; Nork's lanes were renamed on 2026-11-17: the 1st became «Հ. Ադամյան փողոց», the 2nd
  «Նորքի փողոց 1-ին նրբանցք», so entries take the official names, with «Նորքի փողոց» itself,
  and Adamyan keeps its old name as `former`: ENA's «Նորքի 1-ին նրբանցք» is now possibly
  either.** Why: the register is the city's own record of names and renamings, with the
  decision behind each; ENA keeps old names for decades (Avan's 7th, renamed 1984, in 2022).
  An alias needs the register's previous name and its line where OSM maps the street; an entry
  needs the register's line; ENA's rows alone made LUY-134's two passages entries, and the
  register showed them renamed streets: an entry without the register's word is the weaker
  claim. Districts come from the register's line against the OSM elements nearest its vertices
  (Adamyan crosses Nork-Marash and Nor Nork). Measured: the planned fixtures' Yerevan places
  reaching a street 1 101 → 1 125 of 1 210; 38 fixture places moved, all intended: 24 now
  reach a street, 3 moved from LUY-134's removed entries to the right street, 6 others moved
  (4 of them, the Nork names, from a sure match to two candidates), and the misspelt lanes'
  5 (two from a sure house 3 to the lane, partially; three siblings of their item partial, as
  its closing «առանձնատներ» now holds for all of it); no log row; `test_a_sure_match_is_never_wrong` counts
  the names of a directory street, as unidentified names are never sure. Left: Ենգիբարյան,
  Արիստակեսյան, Սմբատյան and other renamings OSM lags, Svetlana Grigoryan's two old numbers
  (the register says 35th, OSM's old name 33rd: both kept), OSM's «3rd lane» of Tigran Mets
  that is the register's unnumbered lane, Verin Shengavit's 6th street (in the register, not
  OSM: a bare «ՇԵՆԳԱՎԻԹ 6» reaches only Nerkin's), and the register as a source of its own
  (LUY-141). The slugs `tumanyan-1st-passage`, `marshal-baghramyan-avenue-1st-lane`,
  `nork-1st-lane` and `nork-2nd-lane` go: no page uses slugs yet; a database seeded before
  keeps their rows (the seed lists them as left), which its matcher then offers beside the
  right street: delete them there. After launch a renamed entry keeps its slug. Review: the
  reviewer agent showed the misspelt lane words, the Noragavit dead ends left out, the new
  collisions unpinned (matcher cases now) and `test_a_sure_match_is_never_wrong`'s loose
  share (0.95 of the names of a directory street; 0.962 measured).
  The untyped «Նորքի 122-152» (2020) was the Nork block for sure; with Nork Street real, it is
  either. Alternatives: entries for every name ENA writes (duplicates of renamed streets); the
  register's names as aliases where only the initial differs from OSM's (the hyphenated
  Լորիս-Մելիքյան showed the risk, D-061); waiting for LUY-141 (the evidence is the same, and
  each alias is a line that LUY-141 can replace).
- **D-063 · 2026-12-22 · «Նոր Խարբերդ» in ENA's Yerevan slots is a part of Yerevan, not the
  village (LUY-136, against the task's own wording): Kharberd's block and its 1st to 28th streets
  take ENA's forms and the city's official names as aliases, the 29th to 33rd become entries.
  «Ներքին Խարբերդ» is the block's lower part: an alias of the block. With «գյուղ», under Yerevan too (2022-05-26), the name stays Ararat marz's
  village: `UNKNOWN_SETTLEMENT`.** Why: the task took both items for the village and asked for
  lines; the evidence says otherwise. Yerevan's toponym register has «Նոր Խարբերդ այգեգործական
  տարածք» (area 2973) with streets 1 to 33, and OSM's «Խարբերդի N-րդ փողոց» lie on its lines of
  the same numbers (all 28 compared; one stray segment of the 21st). ENA's item of 2020-09-21 is
  that name word for word, and «7-31 փողոցներ» fits its numbers. An announcement reprinted by
  news.am (news/877218) lists «Նոր Խարբերդ 2, 7-14, 23, 24 փողոցների առանձնատներ» under Yerevan
  and «Այնթափ, Նոր Խարբերդ գյուղեր» under Ararat marz; one of a November 28
  (hetq.am/hy/article/178389) files «Նոր Խարբերդ այգեգործական 30, 31 փողոցներ» under Yerevan's
  Nubarashen district. Lines would have hidden 25 streets' outages from their residents.
  Nerkin Kharberd is in no register, map or page found: ENA lists it under Yerevan on three days
  without a village's word, and Yerevan has one Kharberd. The three items say «առանձնատներ», so
  they reach the block as "possibly"; the bare name would be sure. A wrong guess costs the block's
  followers a needless alert, the other way costs a missed outage. Districts as D-062's: the register's
  lines against the nearest OSM elements, and ENA's heading (30, 31 and 32 in Nubarashen and
  Shengavit, 29 and 33 in Shengavit). Measured: 29 of the fixtures' places moved, all intended,
  no log row; 1 125 → 1 154 of 1 210. No parser change: «7-31 փողոցներ» was read as 25 streets
  rightly. The review found that the new aliases, shortened to their last words, made «Այգեգործական
  3-րդ փողոց» of any district Kharberd's for sure: common words alone (`_COMMON` in `match.py`:
  «այգեգործական», «տարածք», and «բնակելի», which was three blocks at once) now shorten no name;
  no fixture place moved. Found on the way: «ՆՈՒՇ բջ 6 Նոր Խարբերդ (…)» loses the name after the number
  (LUY-137), and a block's outage does not reach followers of the streets inside it (LUY-142).
  Alternatives: the task's lines (a missed outage each time); «այգեգործական տարածք» as filler
  words of the key (Nubarashen has horticultural areas of its own, which are not Nubarashen);
  the official names as the entries' own (LUY-141 decides for the whole directory);
  `unidentified` for Nerkin Kharberd (no alert at all).
- **D-064 · 2026-12-22 · Planned items the parser took for streets (LUY-137). Notes: an underpass
  («ստորգետնյա անցում»: no type word after «ստորգետնյա»), a printing house («տպարան») and ENA's
  feeders («ՆՈՒՇ բջ 14»: a substation's cell, «բջիջ»); what stands around a feeder is read. A
  block's building by its order («2-րդ շենք») is the block's house. A street without a number
  before numbered ways of its kind («Նոր Արեշ փ. 1-62; 1փ. 6-15») is partial, and when no street
  has its name the resolver looks for the series' name without a type word (`series`). Numbers
  between a street's type word and a plural of the same word («Շերամի փ. 1, 3, 5, 9, 15, 17
  փողոցներ») are ways of the street: the resolver looks each up as a numbered street, else keeps
  the street itself, possibly; behind a numbered street they are its houses and streets of its
  series, all partially, unless a separator or a range comes first. A name joined by a dash that
  the directory lacks is two streets, possibly, when each half surely is one: the resolver's rule,
  not the parser's. A block that opens with its number after a bare name and a comma is that
  name's when the name has blocks of these numbers (`_NUMBERED_BLOCKS`: «Դավիթաշեն, 2-րդ թաղամաս,
  13»). «2-րդ շրջադարձային» is a street, against the task's wording.** Why: the task took «2-րդ
  շրջադարձային 2 շենք» for a building at a bus turnaround; Yerevan's toponym register has «8-րդ
  միկրոշրջան 2-րդ շրջադարձային փողոց» (street 2863, 321 m, off Vilnius Street beside Nor Nork's
  8th block), which OSM lacks: an entry (D-062), found for sure. The register also gives Nor
  Aresh's 1st street as Rostovyan's previous name (1977): all of the old street lies in the new
  one, so an alias, although ENA lists «Ռոստովյան փ. 125-150» beside «1փ. 6-15». The other street
  of that previous name lies there only in part: no alias. Sheram's numbers are most likely
  houses: the register has no numbered Sheram street, and OSM has all six houses together at the
  street's north end, by Tichina Street of the same slot. Read as ways they still warn the whole
  street ("possibly", ENA's number in the text) and lose nothing where a name has both a street
  and numbered ones (Բագրևանդ), which houses would. «Նոր Արեշ փ.» may be any of 45 streets: the
  block's followers are warned, the streets' wait for LUY-142. «Դավիթաշեն»: an alias on the two
  blocks seen was tried and lost the 1st and 3rd, since the matcher respells only words it does
  not know; one spelling in `street_key()` (`_SPELLINGS`) serves every name of the district, and
  the district itself, whose name alone had reached the bridge. Found on the way: a numbered
  street before a list of its series lost itself and turned its houses into streets. Measured:
  1 166 of the planned fixtures' 1 205 Yerevan places reach a target (1 154 of 1 210); every
  place and log row diffed: the task's items and Davtashen's 4th block (now sure) moved, no log
  row, no marz place, no outage key. Review: the reviewer agent ran made-up items through both
  versions and showed the first one too eager: any bare name was glued onto a numbered block
  («Խանջյան, 16 թաղամաս 23» alerted no one), a plural after «7 փողոց 1, 3, 5» made three sure
  streets, «5-րդ սեփական տներ» became a building, a feeder's cells swallowed the streets after
  them, an excepted address was alerted, dropping the type word gave 108 street names other
  candidates, and splitting dashes in the parser cut 15 real names ENA might write with a stray
  hyphen («Վերին-Անտառային»): hence the rules as they stand, each with a test.
  The security-auditor agent showed a street's own numbers each carrying the item's whole tail
  (a page of 14 to 25 s and 422 MB; HEAD 1.4 s) and putting a digit beside a family's name, which
  so reached a stored line: the way is a field of its own now, the houses text shared and read
  once. It also showed what was there before: thousands of numbers under one long name (12 s) and a
  run of digits read again from every digit (8 s), a family's name at the end of a place's name, a
  double surname («Օրինակյան-Գուրզադյան») left in the raw text; all fixed here. Left: through
  feeders, as through «և», one item may name `MAX_ITEM_STREETS` streets per piece (4 200 places in
  24 ms; `MAX_PLACES` holds the page).
  Alternatives: Sheram's numbers as houses (above) or only a line (nobody warned); an alias «Նոր
  Արեշ փողոց» of the block (tried: 45 numbered streets hide it from the search, D-059); every Nor
  Aresh street as a candidate (45 streets for some 60 houses); a list of names with a dash of
  their own in the parser (it cannot know the stray ones).
- **D-065 · 2026-12-22 · A name without its number is each of its numbered streets, possibly
  (LUY-140). The matcher's last step (`How.NUMBERED`, 0.4, under `SURE`): a name with a type word,
  without a number or an initial, that nothing else finds, is every street with a name of exactly
  these words, this type and one number, old names included; one such street alone is no surer. None
  when there are more than 6 (`_MAX_SERIES`), and no street whose number is another's (its lane's
  street) or that stands in a block («Պետրոս Դուրյան թաղամաս 12-րդ փողոց»: `_in_series`). The
  resolver takes the series' name, a district of that name and a way found by its own name before
  such streets, drops them when all lie outside the address's district, and takes no district from
  them as an area. «Նուբարաշենի Բ թաղամաս» is an alias of each of Nubarashen's ten Բ microdistricts,
  not a case of the rule. A letter without its number is no shortened block.** Why: ENA's «Կողբի
  փողոց», «Արհեստավորների փ.» and «Տիգրան Մեծի նրբ.» alerted no one, while each can only be one of
  two streets; a needless "possibly" costs less than a missed outage. The limit: 43 Nor Aresh
  streets for one item were refused in D-064, and the general rule would also have sent the log's
  «ՀԱՂԹԱՆԱԿԻ փող. 1» (one subscriber) to 16 streets. In the directory no street has more than 6
  numbered lanes, and nearly every longer series is an area's grid (Avan 8 to Nor Aresh 43): those
  names stay lines (LUY-132, LUY-142). Last, because an area's or a series' own name says more: «Նոր
  Արեշ փ. 1-62; 1փ. …» stays the block's, «ԴԱՎԹԱՇԵՆ թաղ. 41» a line (D-033), «ԴԱՎԹԱՇԵՆ թաղ. 5 փող.
  3» surely Davtashen's 5th street (a first version made it a candidate beside the four numbered
  blocks; an old test caught it). Nubarashen: the task took the register's «Նուբարաշեն Բ-1 թաղամաս»
  to «Բ-14» for OSM's Բ-1 to Բ-10 microdistricts. The register's outlines (areas 3029 to 3042, read
  once) lie about 2 km to the north-east: other places with the same letters and numbers. ENA means
  the town's: it lists the block with School No. 175, which a school listing with OSM's coordinates
  puts about 150 m from Բ-10. Aliases with numbers would have made an outage of the official Բ-5
  block a sure alert for the wrong homes; the group's bare name cannot. The group has ten blocks and
  each is meant, so the limit of 6 does not apply to it. With that alias «Բ թաղամաս» alone would
  have been shortened to Nubarashen's ten, though Malatia-Sebastia has Բ blocks too: hence the
  letter rule (a first version also dropped «Գ-3 թաղ.», Davtashen's Nazarbekyan block; the diff
  caught it). Measured: all 4 440 fixture places and log rows diffed, 9 moved, no log row: the
  task's 8, which reached no one (planned Yerevan places 1 166 → 1 174 of 1 205), and one the task
  did not name: «Արտաշատի խճուղու նրբանցք» (2025-04-02) reached the highway only, possibly, and now
  also its one lane. It is the same rule on the same kind of name, so it stays. Of 63 152 generated
  names only ones that found nothing find something else. Review: the reviewer agent ran made-up
  addresses through both versions and showed a guess choosing the district («Արարատյան թաղամասի Ա.
  Մանուկյան փ. 5» under Kentron was surely Malatia-Sebastia's street), two full names of people
  reaching only the streets of Avan's blocks named after them (Խաչատուր Աբովյան, Պետրոս Դուրյան),
  the letter rule losing «Վ. I փող.», and Nor Aresh's lanes passing the limit: all fixed, each with
  a test. Left: an unnumbered lane of a street with several («Շիրակի փողոց նրբանցք 5») alerts them
  all, possibly; «Խաչատուր Աբովյանի փողոց» stays a line, as before (no fixture writes it).
  Alternatives: aliases «Կողբի փողոց» on both streets (a hand-made line per name, and ENA writes new
  ones); no limit (above); a limit per district (the log names none); the numbered streets of an
  area's name through LUY-142's blocks (still open); an entry for the group (D-061: it alerts no Բ-N
  follower).
- **D-066 · 2026-12-22 · Hand labels of the planned names of 2017–2021 (LUY-138): a label is every
  directory street the name alone may mean, not the one a slot's area picks («Սաֆարյան փ.»: all
  three Safaryans, though ENA lists it under Nor Nork). All 297 were written from the directory, the
  neighbours in ENA's list and Yerevan's toponym register before the matcher was asked; none stays
  unidentified. The differences were settled in the data: Տաշքենդի, Օդեսայի and Պարսեղովի corrected
  after the register, OSM's spellings merged in (slug `tashkent-street`; `tashkend-street` and its
  lane's go, as nothing uses slugs before launch: a database seeded before keeps their rows, delete
  them there); an entry for «Վ. Սուրենյանց փողոց» (register street 1669, 168 m in Kentron between
  Դեղատան and Պետրոս Ադամյանի, beside which ENA lists it); aliases for Artsakh («փողոց» in the
  register), Gai (a street until 1982), Երկաթգծի, Կատովսկու, Իսրաել Օրու and the lane of Դ. Մալյան;
  «Ներքին Շենգավիթի 9-րդ փողոց» is `former` on Շահամիրյանների (joined by council decision 400-Ն of
  2021-06-22; OSM's 9th lies 22 m from the register's line). Arabkir's 33rd is Zhirayr Ananyan
  alone: the register gives it there (street 2061, 12 m from OSM's point) and the 35th to Svetlana
  Grigoryan (7 m), which corrects D-062 («the register lists nowhere» the 33rd: it writes «Արաբկիր»
  without «ի»). In the matcher, a text without a type word and a number that finds a street no
  longer takes the lane or dead end of the same name along («Շարուրի. 12, 14, 16», «Վաղարշյան 1-3»).
  In the resolver, a district's name with a house reaches a longer name only inside that district.**
  Why: labels copied from the matcher would only prove that it agrees with itself. Written first,
  they moved 18 places with the data they asked for, one from a wrong street 3.5 km away, and 5 of
  297 still differed after it. A shared surname keeps all its streets, because a missed outage costs
  more and the area narrows it later. The lane rule: ENA writes a lane's type word, and the street
  is what its followers expect; with a number the lane stays («Նորքի 1» may be the lane). Measured:
  390 of the 391 places of these years without an area or a way reach exactly their labels (the
  other, «Նալբանդյան 34-59» without a type word, also reaches Arpenik Nalbandyan's street:
  `unsure`); 23 places moved, no log row; the lane rule alone moves 94 of 18 929 generated names,
  each losing only a street's own way. Review: the reviewer agent showed «ԱՎԱՆ թաղ. 12» surely
  Հույսի Ավան in Davtashen, older than this task and hidden by the test's new exemption for «Ավան»
  (fixed, tested; «ՇԵՆԳԱՎԻԹ թաղ. 12» keeps Վերին and Ներքին), and the lane rule missing names with
  initials (fixed). Its third point is declined: with a Surenyants Street in the directory, a
  misspelt «Նազարեթ Սուրենյանց» finds nothing (a line for review), but an alias for it would make
  the real «Սուրենյանց փ.» possibly Kanaker-Zeytun's again; ENA's log writes that street in full and
  right, and the directory already keeps Մամիկոնյան and Մամիկոնյանց, Հակոբյան and Հակոբյանց apart.
  Left: «Ալիխանյան փ.» is Isahak's by its neighbours (Բաղրամյան, Պռոշյան), as ENA writes the
  brothers' street with «եղբայրների»; a page of 2020-06-18 that sets an area off with a comma
  («Ավան, Իսահակյան թաղամաս, թիվ 3/1») alerts the whole district, possibly: one page, a form not
  seen since. Alternatives: labels per slot (the same name in another list would need another);
  merging the 9th street into Shahamiryanner (its houses may keep old numbers: D-046's leftover
  segment); a build field to drop an OSM old name (giving it to its street by hand does the same).
- **D-067 · 2026-12-22 · Hand labels of the planned names of 2022–2026 and the accuracy test
  (LUY-030): all 350 written as D-066's, before the matcher was asked; the test
  `test_95_percent_of_the_planned_places_reach_exactly_their_streets` takes every planned place in
  Yerevan without an area or a way of its own and asks that it reach its labelled streets and no
  other, under a district's heading those of them that lie in it. A place that reaches no one is
  wrong, whatever its label, and a sure alert to a street outside the label fails the test at once,
  in an area too. What the labelling showed is settled so. OSM swapped two renamings of 2026-09-08:
  Arabkir's 41st street is «Ն. Մուշեղյան փողոց» (register street 2062, 9 m from OSM's way), Nerkin
  Shengavit's 14th «Արմենուհի Տիգրանյան» (street 1455, on OSM's 14th): OSM's entry is dropped, the
  41st is an entry, the 14th takes the new name as an alias. Nor Nork's one way «Հովհաննիսյան փողոց»
  lies on Աշոտ Հովհաննիսյանի's line (6 m) and joins it by a new build field, `merge_in`, a merge in
  one district only; the bare name is `former` there. Azatamartikner Avenue takes OSM's one short
  way of that name typed as a street (the register has the avenue only; ENA writes «փ. 75-82, 87,
  89»). Shahumyan 16th is merged into Vakhtang Ananyan (one register line, renamed in 2023).
  «Էջմիածնի հին խճուղի» is an entry (street 1911, 1.45 km in Kentron). Aliases: Ավանի 1-ին
  (Acharyan's name until 1977), Երևանցու (Սիմոն, beside Լեոյի and Կոնդ in both lists; ENA writes the
  other «Հին Երևանցի»), Օգանովի, Սպենդարյան, Տալբուխինի, Զարուբյան, Ս. Տարոնցի, Ֆ. Նանսենի, Նվեր
  Սաֆարյան, Հ. Հովհաննիսյան; «Մուշական», the city's name of OSM's Մուշավան, and «Ազատամարտկների» are
  spellings (`_SPELLINGS`), as they stand in several names. In the resolver, when several matches
  all lie outside the announced district, a street of a fuller name inside it joins them, as it did
  a single one; a lane the directory lacks of a street it has («Նորագավիթ 9-րդ փող. 2-րդ նրբանցքի»)
  is that street, possibly, the lane in its house text. In the parser, a lane listed after a way
  that is itself a street belongs to that street, and a block's one numbered street («Նորագավիթ թաղ.
  9 փողոց 5») is a street, not a way of the block.** Why: the target of the product (≥ 95 %) was
  never measured against a person's reading; `test_most_places_in_yerevan_reach_a_street` counts any
  street, also a wrong one. It found four sure alerts to a wrong street, which no count of hits
  shows: the swapped names, the avenue, Nor Nork's Հովհաննիսյան and the parser's lane. Measured: 894
  of 922 places are right (97.0 %); of the other 28, 26 have an unidentified name (LUY-132 and the
  overrides' list) and reach no one, one is «Նալբանդյան» without a type word and one «ՀԱ Բ-4», each
  also reaching a second street, possibly. No place reaches only a wrong street. 28 places moved,
  all intended, no log row. Limits: 922 of the 1 205 places are measured; an area only narrows the
  same names, a village waits for «Regions», and houses are the tests of D-048. Yesterday's rule
  stays that a label is what the name alone may mean, so the test narrows by the heading's district
  itself. Review: the reviewer agent showed that a first version, in which the announced district
  chose between a street's own name and another's `former` one, made «Նորքի փողոց 1-ին նրբանցք»
  under Nor Nork surely Հ. Ադամյան Street, though the name is another street's since 2026-11-17, and
  guessed from an area ENA's old lists carry over to places outside it: dropped, so «Հովհաննիսյան
  փ.» in Nor Nork is possibly either; that the new `former` name hid Էդգար Հովհաննիսյանի from
  Kentron (the fuller-name rule above); the block's numbered street; that the test let a sure wrong
  alert pass as one mistake of 5 %; a lane's own dead end, and a stale `merge_in` district not
  listed. A database seeded before keeps the rows of `armenuhi-tigranyan-street`,
  `azatamartikner-street` and `shahumyan-16th-street`: delete them there (D-062). Alternatives:
  labels per place (1 205 instead of 928, and nothing to match a new page's names with); asking 97 %
  (one new page of an old district's series would fail it for no fault of the code); renaming Nerkin
  Shengavit's 14th now (LUY-141 decides about official names OSM lags); an alias «Ազատամարտկների
  փողոց» (tried: the avenue's lanes lost the misspelling, D-064).
- **D-068 · 2026-12-23 · Yerevan's toponym register is not a source of the directory (LUY-141): no
  fetch script, no bulk read, no copy; one name at a time may still be looked up as evidence.
  Renamings come from the city council's decisions instead, which are official documents. A
  renamed street keeps OSM's name as its own until OSM changes it; the new official name is an
  alias (`former` when another entry has that name), and a street a decision names and OSM lacks is
  an entry. The owner may ask the city for permission (LUY-148, text in
  `docs/register-request.md`).** Why: the register (gis.yerevan.am: 1 581 lines, 479 of them with
  previous names, and 184 areas, by the server's own counts) answers anonymously but carries no
  licence: copyright text, terms and use limits are empty in the services and in the portal's
  items; the city's GIS app and its IT centre's site (tmcyc.yerevan.am) say «All rights
  reserved», and yerevan.am's terms allow only reprints with a link. Names are not works,
  but the law on copyright and related rights (2006, Art. 58–61) gives the maker of a database the
  right to prohibit extraction and re-use of the whole or a substantial part, whatever its
  contents, for 15 years from publication; the exceptions (teaching and research without
  commerce, public security, private use of a database on paper) do not fit us. The directory is
  ODbL and offered to everyone (D-037), so an import would also grant rights we do not have. A
  lawful user may take insubstantial parts for any purpose (Art. 60), but not repeatedly and
  systematically against the maker's interests (Art. 59): 95 street overrides and 11 unidentified
  names mention the register today, about 6 % of its records, each settled by hand with ENA's and
  OSM's evidence. They stay; D-062's reading of the whole list is not repeated. The mayor said on
  2025-12-22 that most GIS data will be opened to people: an intention, not a licence. I read the
  law in Wikisource's English translation and did not check every later amendment; this is a
  careful reading, not legal advice.
  Council decisions: Art. 4 leaves legal acts unprotected, and yerevan.am lists them by month since
  2009 (`/hy/elders-decisions/archive/2026/10/?page=2`), the subject in the title. Each gives the
  old name, the new one with the full first name, the district and both ends of the street, which
  is more than the register has. Measured: 37 decisions of 2025–2026 name streets, each opened: 31
  whole streets renamed, of which the matcher finds 27 by the old name only («Կոստան Զարյան փողոց», the
  former Silikyan 1st, finds nothing, and «Կ. Զարյան փողոց» is possibly Nairi Zaryan's); one renamed
  in part (Saralanj: Tigran Izmirlyan Street, and the start of Azatutyan Avenue); 14 new streets named after people,
  none known; some numbered streets and dozens of lanes. 78 more titles of 2010–2024
  (54 of them since 2022).
  How the register's records would map, should permission come: `toponym_full_name` is the name
  with its lane, first names mostly shortened («Վ. Արիստակեսյան»: the decision has Վահրամ), the
  period sometimes U+2024; no ru or en; no district, so the line's vertices against the pinned
  boundaries (D-043); joined by place, never by name alone (its «Նուբարաշեն Բ-5» is 2 km from
  OSM's, D-065); the decision field has slips (320-Ն dated 2025 on the street, 2026 on its lanes; the
  archive says 2025). Not measured: how many of its streets OSM lacks, as that needs the bulk read.
  Known differences stay in D-062, D-063, D-065, D-066 and D-067; the task also held that the
  register has Եղբայրության փողոց and the streets of the Ձոր and Աջափնյակ blocks in Nor Kharberd's
  horticultural area, and Nubarashen's lettered blocks «Ա-1» to «Է-9».
  Alias, not a new own name: ENA and residents use an old name for decades (Avan's 7th, renamed
  1984, in 2022), a numbered street's lanes and series hang on its name (D-065), the search finds
  either and shows the one that matched, and OSM follows by itself, whereupon the entry takes the
  new name and keeps its slug through the overrides. This also answers D-063 and D-067: official
  names stay aliases. Alternatives: importing now and removing on complaint (the directory is
  public and copied by others); only the lines with previous names (479 of 1 581 is still
  substantial); adding the renamings to OSM first (its rules ask the same licence questions, and it
  needs the owner's account); news reports of renamings (secondary; the decision is one click on).
  Review: the reviewer agent built the directory with the new names and showed that `former` for a
  part's new name is dropped by the build when no other entry has it, and that «Ազատության պողոտա»
  on Saralanj would turn every outage of the avenue into "possibly": the avenue's part gets no
  alias, so a follower of Saralanj there may miss an outage announced under the avenue until OSM
  moves the part; that a first count of the older titles (41) had read them cut short; that
  Hrazdan Gorge Street and Nikita Simonyan Street are one street in two entries; and streets of
  decision 489 missing from LUY-145.
- **D-069 · 2026-12-23 · The streets the council renamed in 2025–2026 (LUY-144): 27 new names are
  aliases of their OSM entries, and so are the new names of their 19 mapped lanes and dead ends
  (D-068). Where a decision renames a whole street and OSM's leftover way of the old name lies on
  its line, the leftover is merged in and no longer a street of its own: Ամիրյան into King Pap
  Street (623-Ն: from Republic Square to Saryan Street; the way is the last stretch), Hrazdan Gorge
  into Nikita Simonyan (519-Ն; its way lies between two of Simonyan's). This replaces D-046's
  `former` for Ամիրյան and the task's for Hrazdan Gorge. Saralanj is one road under two names in
  OSM: Kentron's four ways of «Սարալանջի փողոց» go to the entry of the highway (`merge_in`), which
  gets «Տիգրան Իզմիրլյան փողոց» (673-Ն) as an alias; the bare name is `former` there, as a way in
  Malatia-Sebastia has it too. The avenue's new part (675-Ն) stays without an alias (D-068).** Why:
  `former` makes an old name "possibly" two streets for ever, which is right only while nobody
  knows whether the leftover's houses kept it. A decision says so: the street is one, and ENA's
  «Ամիրյան», in its announcement of 2026-12-08 too, is now a sure alert, and a follower of either
  name gets it. Shahamiryanner's 9th stays `former`: two streets joined there, which may each have
  a No. 5. Checked: the ends and neighbours a decision names lie by the renamed street wherever OSM
  has both (a coarse check, by the centres of the ways); no number of OSM contradicts a decision.
  The lanes the council counts are OSM's dead ends in two streets (Nerkin Shengavit's 11th and
  14th: same numbers, same places), and Avan 6th's two lanes became one: both have its name,
  possibly. Lanes that OSM lacks (Azat Gasparyan's dead ends) reach the street, possibly (D-067).
  Russian and English need no aliases: the search finds «Костан Зарян» and "Podgorica" from the
  Armenian name; a merged leftover's ru and en names do, as the build keeps only its Armenian one.
  Measured: 7 of the fixtures' 3 147 places and 4 of 1 293 log rows moved, all intended; 28 of 5
  865 generated names; the accuracy test stays at 894 of 922 (97.0 %). The price of a shared
  surname (D-066): «Աճեմյան փ.», «Երզնկացու փ.», «Բաղդասարյան փ.» and «Զարյան փ.» were surely one
  street and are now possibly either, unless the announced district holds only one of them (both
  Yerznkatsis lie in Ajapnyak); «Խանջյան» without a type word also may be Davtashen 9th's, «Խանջյան
  փ.» stays sure. The price of Saralanj: an outage on «Սարալանջի փողոց» was sure and missed the
  highway's followers; it is now possibly the highway or the way in Malatia-Sebastia, under
  Kentron's heading too, as a `former` name never outranks a present one (D-067). ENA has not
  written any of the new names yet. A database seeded before keeps the rows of `amiryan-street` and
  `hrazdan-gorge-street`: delete them there (D-062). Alternatives: the new names without the lanes
  (a lane's outage would alert the whole street, possibly); no aliases for names whose surname
  another street has (they would alert the wrong street, as «Կ. Զարյան» did Nairi Zaryan's);
  treating a `merge_in` name as a present one of its district (the directory file does not carry
  it; worth it if ENA lists Saralanj more than once in seven years). Review: the reviewer agent
  showed that a hand alias «Զարյան փողոց», «the only Զարյան», kept outages of Kostan Zaryan's
  street with Nairi's followers, surely: dropped; that the renamed dead ends lacked ENA's word for
  them, a lane, and the council's lanes OSM's, a dead end: both words now; and the costs above that
  this entry had left out.
- **D-070 · 2026-12-24 · ENA's last unidentified log names (LUY-132): «ԶԵՅԹՈՒՆԻ 4 փող.» is Armen
  Tigranyan Street, «ԶԵՅԹՈՒՆԻ 8 փող.» Nazaret Surenyan, «ԶԵՅԹՈՒՆԻ 5 փող.» (found on the way) Mkrtich
  Yaghubyan, «ՀԱՂԹԱՆԱԿԻ փող.» the Haghtanak block, «ԷՋՄԻԱԾՆԻ խճ.» possibly Admiral Isakov Avenue or
  Ejmiatsin Old Highway (one alias on both entries; an announced district that holds only one of them chooses it); «ԳՈՐԾԿՈՄԻ փող.» stays unidentified, now with its
  neighbourhood. In the street search an alias typed in full ranks with the own names.** Why: the
  register gives «Զեյթունի 4-րդ» (renamed 1955), «Ներքին Զեյթունի 5-րդ» and «8-րդ» (2000) as previous
  names of streets on whose lines OSM has them, one street per number; the city's public page of
  renamed streets repeats the last two. That ENA uses the numbers so is seen for the 5th: its log of
  2024-06-19 lists «ՄԿՐՏԻՉ ՅԱՂՈՒԲՅԱՆ փող. 4» and «ԶԵՅԹՈՒՆԻ 5 փող.» at one start among their neighbours.
  For the 4th the risk is higher: its number is of the older series, ENA's 5th and 8th are of Nerkin
  Zeytun's, whose own 4th no source knows; the alias follows D-062's rule and is one line to take
  back. ENA's log of 2025-03-18 12:08, when the whole Haghtanak block was out, lists «ՀԱՂԹԱՆԱԿԻ
  փող.» with the houses of «ՀԱՂԹԱՆԱԿ թաղ.» (48, 48-N, 49, 49-N, 63, 163) beside the numbered streets
  with houses of their own: the block without a type word of its own, not a street that lost its
  number. The avenue was «a part of the Ejmiatsin highway» until 1983; that the old highway is another
  part is read from its name only. ENA's row is gone from the log, so nothing says which. «Գործկոմի» stands in five notices of
  the water company (2011–2019) beside Tigranyan, Papazyan and Cholakyan streets, in no register,
  list, map or archived ENA page; an entry on notices alone is what D-062 warns of (a renamed street
  twice), and an alias would be a guess. Method: 146 of the Wayback Machine's 151 Armenian captures of
  ENA's page (2017–2026; the log since June 2019) and 18 Russian ones, read in memory for these names
  only, the register by single names, web searches. Search:
  `test_every_old_name_finds_its_street` failed for «Հաղթանակի փողոց», behind ten numbered streets; of 15 406 queries (all
  names, their beginnings, with a house) 60 change their order and 24 their first hit, each to a
  street or block whose old name was typed («Արմենուհի Տիգրանյան» gave Armen Tigranyan first).
  Unnumbered own names typed in full still come before. Measured: of 3 613 names only the intended ones moved; the 2026-12-20
  log's Yerevan outages reach a target 284 of 284 times (283). Limits: Yaghubyan is one entry for two
  streets, so Malatia-Sebastia's followers of the surname, whom only «ՅԱՂՈՒԲՅԱՆ փող.» reached, now get
  Zeytun's 5th and «Մ. ՅԱՂՈՒԲՅԱՆ» too, surely; «Էջմիածնի խճուղի» under Malatia-Sebastia or Shengavit is
  surely the avenue, and under Kentron possibly either; the block's outage does not reach the followers of its streets (LUY-142). Alternatives: Zeytun's 4th as
  unidentified (no alert, for a name with one candidate); «Հաղթանակի փողոց» on the 1st street, which
  has a 63 and a 163 too, but no 48-N or 49-N; an exception in the search test for this alias (the
  residents would not find their block; an unfinished type word, «Հաղթանակի փ», still hides it).
  Review: the reviewer agent showed that a dead end's alias came before Sayat-Nova Avenue and that
  «Մետաքս», on the way to «Մետաքսյա», counted as a whole name (an alias counts only word for word, and
  no lane's); that the block's alias made «ՀԱՂԹԱՆԱԿԻ փող. 5 փող. 48», surely the 5th street before, a
  "possibly" (the resolver sets aside a block found by such an alias when the numbered street is found
  by its own name); and the risk of the 4th, the heading's choice and Yaghubyan's reach left unsaid.
- **D-071 · 2026-12-24 · The test suite runs in parallel with pytest-xdist, the tests that measure
  time alone after it (LUY-143): `scripts/run_tests.py`.** Why: 3 916 tests took 120 s in one process
  on the owner's computer (16 threads); 8 workers and then the timed tests take 43 s (24 + 16 s and the
  start), on PostgreSQL 62 s; 12 workers save 3 s more. xdist spreads single tests, so no file is the
  longest part, replaces a crashed worker and supports Python 3.15; it adds two packages to the
  dev group only. Two pytest runs, `-m "not timed"` and `-m timed`, are the whole suite by
  construction; the script ends with one line for both, as the second run's «passed» would hide a
  failure of the first. A test finds every test that reads a clock and is not marked. `uv run pytest`
  stays serial: one file starts faster without workers, and `--pdb` and `-s` work. Found on the way:
  the order of tests was hiding a leak (`production_app()` leaves the log on stdout), so logging is put
  back after each test, and the suite was run in two random orders besides; a lone surrogate in a
  captured log ended the parallel run with an internal error (execnet sends UTF-8), so reports are
  escaped; a worker that finds no PostgreSQL server stops the run without the reason, so the main
  process checks it first. Alternatives: an own runner by file (no new package, but the same
  leaks, and splitting, output and crashes to handle ourselves); xdist switched on in `addopts` (the
  timed tests would run beside others); wider time limits (they would stop finding slow code); CPU time instead
  of wall time (15.6 ms steps on Windows, and shared cores still slow it). Reviews: the reviewer agent
  found no way to a false «passed», and that the tests that run twice to watch each other could be
  given to two workers (one test now runs both pairs in one process); the security audit found
  that Ctrl+C on Linux would kill pytest before it drops its test databases (the script waits), and
  that `sslpassword` in `TEST_DATABASE_URL` was accepted and could be printed; the app's log masking
  missed it too. A lone surrogate in a warning still ends the run (exit 3, never a false pass).
- **D-072 · 2026-12-24 · The streets the council named for the first time in 2025–2026 (LUY-145): 35
  names in five decisions (372, 489, 576, 584, 675), 14 of them after people. Kharberd's 33rd was
  an entry already (D-063); 29 are new ones, with the decision's district. Five are roads OSM has
  whole under another name, so no second entry: Davit Hambardzumyan is an alias of the
  Ulnetsi–Rubinyants highway, «Սարալանջի փողոց» of Nork-Marash one of «Նոր խճուղի», the Dzor
  block's 8th street one of Kharberd's Dzor Street; Ofelya Hambardzumyan takes OSM's way
  «Պիրումյանների» out of Pirumyanner Street (it was merged there as a misspelling; the spelling
  stays Pirumyanner's), and Noragavit's 15th street is the way OSM calls a lane of the 13th, whose
  name the same decision gives to another road. A new street that covers only a part of an OSM
  street is its own entry, without an alias (D-068): Avagyan, Mehrabyan, Sazandaryan, Vardges
  Petrosyan, Aghajanyan, Regina Ghazaryan. «Սարալանջի փողոց» of Malatia-Sebastia is dropped: it is
  Argavand's (Ararat marz), of which 12 m without a house lie inside the city.** Why: a second
  entry for a road OSM has would split its followers, and an alias on a part would alert the whole
  old street. The names alone did not show this: no new name is in OSM (all of today's 38 353 ways
  searched), and a look at the map missed «Նոր խճուղի», the Dzor street and most of the six. What
  decides is the length: the register's line of the street, looked up by its one name (D-068; some
  45 names, about 3 % of its lines), against OSM's ways, both ways round. The five cover 95 to 100
  % of their OSM street, the six 22 to 84 % (Suren Safaryan: see the limits). Of the 220 addresses
  of the six's old streets 18 stand within 60 m of the new ones, so few followers have an old name
  there. Noragavit's lane is both roads', possibly: OSM has 24 addresses on the 15th by the lane's
  name, and ENA keeps old names for years; so the new 1st lane is an entry although lanes are not
  (D-067), or its outages would surely be the 15th's. The council's lanes and dead ends else reach
  their street, possibly: ENA lists houses on none yet. «Ս. Լուկաշինի N-րդ», as the council writes
  the series, was unsure for the initial: an alias on all five. Dropping Argavand's street makes
  «Սարալանջի փողոց» sure under Nork-Marash, Erebuni and Arabkir; under Kentron, where both roads
  lie, it is possibly either. This corrects D-069, which took the way for a street of
  Malatia-Sebastia. Measured: of the fixtures' 3 147 places none moved, of 1 293 log rows one
  (Saralanj, 2019), of 7 724 generated names 22, all intended. The price of a shared surname
  (D-066): «Համբարձումյան փ.» was surely Victor's and is now possibly any of four, and «Մ.
  Գրիգորյան» Mark's or Markos's, but a heading whose district holds one chooses it, surely. So a
  bare «Համբարձումյան փ.» that ENA files under Kanaker-Zeytun reaches the Ulnetsi–Rubinyants
  highway and not Victor's street in Arabkir, although ENA has filed streets of Arabkir there
  (2026-10-11). Kept: ENA writes «Վ. Համբարձումյան», and a heading chose among streets of one
  surname in 8 of the 3 147 places, plausibly each time; asking all of them instead would blur the
  8 and mend none. A database seeded before keeps the rows of `noragavit-13th-street-lane` and
  `saralanj-street`: delete them there (D-062). Limits: OSM's secondary way from Isabekyan to Nork
  2nd Street is Regina Ghazaryan by the register, while OSM and three addresses call it Suren
  Safaryan, whose own place is the old Nork 10th: an outage on either name does not reach the
  other's followers. Alternatives: entries for all the names, as the task had it; `former` on the
  six old streets (their new names would never be sure); lanes as entries (over a hundred names
  nobody has written yet). Review: the reviewer agent showed that «Սարալանջի 5» without a type
  word had become surely the highway, also under Nork-Marash: the matcher let an alias join an own
  name of the same type only; for a text without a type word any street type counts now (one of
  the 7 724 names moves). It also showed that «Ձորի թաղամաս» under Shengavit was surely Կորեայի
  ձոր of Arabkir, before this task too: the Dzor block is an entry; and the heading's cost above,
  which this entry had passed over.
- **D-073 · 2026-12-24 · The council's namings are found by the titles on yerevan.am's monthly lists
  (LUY-147): a word of naming («անվանակոչել», «անվանափոխել», «վերանվանել») and a word for a street,
  block, square or another place the directory has. Every title the site cut short is listed too. A
  decision that changes an older one is looked up by the date and number it cites, and listed when
  the older one is a naming. The script stops at any list that may have lost items, and uses the
  app's `Fetcher` with a host list of its own.** Why: a renaming we miss is an outage nobody is
  alerted about, and a list that silently lost items looks like a quiet month; extra lines cost a
  glance. Measured on all 386 list pages (3 113 decisions, 2009–2026; saved once, not kept): 122
  whole titles match, which hold what was counted by hand for D-068, plus squares and blocks; 692-Ն
  (Fuchik Street) shows only as a cut title. The changes were found on the way: six decisions (479,
  225, 283, 490, 625, 674) change a naming and say so by number alone, five of them since November
  2024. The namings and changes of 2025–2026 were in the overrides already, or in OSM (438-Ն,
  Kerkorian Street; none of the 22 cut titles but 692-Ն's hides one); 490-Ն adds five lanes to Ofelya Hambardzumyan Street, which reach it, possibly (D-067). A run over
  these two years prints 62 lines, 22 of them cut titles. Cited decisions that no list holds (mostly
  the mayor's; the council's 36-Ն and 37-Ն of 2009) are named on stderr. Limits: a street named only
  in a decision's text, and a change of a change; a hostile site could make a run long (each of its
  months is read once, at most 10 pages). Alternatives: a stored list of known namings (a second
  thing to keep current); reading every decision's text (the newest are PDFs without a Unicode map,
  readable only by eye); a client of the script's own (a third copy of the redirect, size and time
  checks); adding yerevan.am to `ALLOWED_HOSTS` (the app never needs it). Review: the reviewer agent
  found no naming missing in the archive but four ways to lose one without a word: a pager link of
  another form ended the month, cut titles without either word were dropped, «N 682-Ն ԵՎ 684-Ն» was
  read as one number, and a title ended at a law it quotes. The security audit found no limit on one
  item's text (44 s and 400 000 characters printed).
- **D-074 · 2026-12-25 · ENA's names around Haghtanak and Nor Shengavit (LUY-150): «Նոր Շենգավիթ» is
  Nerkin Shengavit, for all its 16 streets; «ՀԱՂԹԱՆԱԿԻ 1–4 նրբ.» are the lanes of the block's 1st
  street; «ՆՈՐԻԿԻ», «ՎԱՐԴԱՆՅԱՆ» and «ԴԵՂՈՅԱՆ» are OSM's streets of Norik Khachatryan, Vardanyan and
  Deghoyan in the block; the summer houses' 2nd «տար.» is OSM's block, the 1st a new entry.
  «ՀԱՂԹԱՆԱԿԻ ԱՇՈՏԻ փող.» and the bare 6th and 8th lanes stay unidentified.** Why: house numbers told
  what names could not. OSM's houses on each street (one small Overpass query) were compared with
  ENA's rows of the outage of 2025-03-18 12:08, which took the whole block. Of OSM's houses the bare
  1st lane has 6 of 7, the 2nd 4 of 5, the 3rd 4 of 4. «Նոր Շենգավիթ 11-րդ փողոց 1, 1/21, 39/1, 39/2»
  are houses of Nerkin's 11th and its 2nd dead end, and Verin's 11th, where ENA put the same four in
  2021, has none of them; ENA also writes «Ն․Շենգավիթ», which reads as either. The 4th lane has no
  house in OSM and follows from the first three; the register has it, on a road OSM leaves without a
  name, and so the 5th. Ashot's street is not Leva Katvalyan's, the block's one other street of a
  person: OSM first called that one «Улица Лева». Nor Shengavit's numbers ENA has not written yet
  (3 to 7, 12, 14 to 16) are aliases too: the area is one, and a missing one is a missed outage.
  An alias with an area is written as an address («Վարդանյան փողոց, Հաղթանակ թաղամաս»), and the
  matcher finds one with a comma whole only: with the block first, «Հ. Վարդանյան» was possibly this
  street, and Hrant's no longer sure. The 1st Dacha Block is an entry on ENA's rows alone, which
  D-062 warns of: that was about ways, which had been renamed streets; here OSM has the 2nd of the
  series, and ENA lists thirty houses beside it. Measured: 7 of 8 051 names moved, all intended (and
  two made-up shortenings of an older alias with a comma); the accuracy test has 901 of 922 (97.7 %, 894 before); of the 349 Haghtanak rows of
  2025-03-18 ten reach no street (Ashot's six, the 6th and 8th lanes' four). Limits: council decision
  489-Ն of 2026-02-10 gave the 1st street's 2nd and 3rd lanes to other roads than OSM and ENA mean,
  and two roads of one name cannot be told apart until OSM or ENA follows; the 1st Dacha Block's
  district is taken from the 2nd's. Alternatives: a rule in `street_key()` for «Նոր Շենգավիթ» (one
  area does not need one; aliases also show in the search); the bare 6th and 8th lanes as other
  names of the 1st street (a sure alert to the houses 2, 3, 4 and 12 of the wrong road). Review:
  the reviewer agent showed that «ՆՈՐ ԱՐԵՇ, 2 տար. 7» had become surely the dacha block («տար» is a
  common word now), that the lane of «Հաղթանակի 3, 18 փողոցներ, 1-ին նրբանցք» had become surely the
  1st street's (a lane after several streets is possibly each one's, up to six), and that the block's
  name, put last without the comma rule, was taken for a surname («Վ. ՀԱՂԹԱՆԱԿԻ փող.»). The security audit
  found that a surname in small letters, glued to a house number, was shown in the house text, before
  this task too: small letters are shown only when they are a house word of a short list. None of the
  4 449 rows and places of the fixtures moved with these fixes.
- **D-075 · 2026-12-25 · Nork and Nerkin Charbakh stay undeclined in the Russian names of their
  streets and lanes (LUY-133): «3-я улица Норк», «улица Норк», «11-я улица Неркин Чарбах».** Why:
  D-044 leaves place names undeclined, 25 of Nerkin Charbakh's 26 streets were so already, and
  «улица Норка» also reads as the mink's street. Other phrases keep their case: «массив Нор Норка»,
  «проезд Старого и Нового Норка», «шоссе Чарбаха». Set name by name in the overrides, held by a test: a
  spelling in `words` («Норка» → «Норк») would rewrite those phrases too. Measured: 15 names
  changed; of 181 searches in both forms all find their own street first (177 before). Haghtanak's
  1st street went the other way in LUY-150, as all of its series is declined; the series still
  mixed are LUY-154. Alternatives: declining both (12 of 16 lanes were, but 27 streets were not).
  Old names (`aliases_ru`) keep the form of their source («17-я улица Норка»): they are there to
  match what is written, and the search takes both forms alike. Review: the reviewer agent showed
  that the test passed over lanes of the place itself («8-й переулок Неркин Чарбах»), and that «8-я
  улица Норк», an old name typed in full, was found after a longer name with the same words: with an
  ordinal typed, own names that hold more words come later (8 of 14 341 first hits moved, each to
  the street or block typed in full).
- **D-076 · 2026-12-25 · Villages' streets at the city's edge leave the directory (LUY-151): 33
  entries are dropped: no house on them stands in Yerevan, and less than a fifth of their road lies
  inside (but for Jrvezh's 3rd, which runs along the edge, and a dead end of Arinj's Abovyan block). Zoravar Andranik Street loses Davtashen and Paruyr Sevak
  Street Ajapnyak, which they had through a village's way only: a new override field, `outside`.**
  Why: Overpass gives a district every way that touches it, so 10 m of a Parakar street were
  Yerevan's «Բաղրամյան փողոց», which took ENA's «ԲԱՂՐԱՄՅԱՆ փող.», surely, and the search's first place
  from Marshal Baghramyan Avenue; so too Mashtots and Melkonyan. Method: one Overpass query (the
  boundary, relation 364087, with the named ways within 400 m and the addresses within 700 m of it),
  each entry's road and houses split at the boundary. For the 38 found, three checks: none of the
  4 449 rows and places of the fixtures reaches one; the city's toponym register has none, looked up
  by its one name, but for Siamanto; ENA's archived pages (29 of 2019–2026) list such names under the
  villages («գ.ԱՐԳԱՎԱՆԴ, ԿԵՆՏՐՈՆԱԿԱՆ», «գ.ՔԱՍԱԽ, ՈՒՌԵՆԻՆԵՐԻ», «Ջրվեժ՝ Բագրևանդ թաղամաս»), never under
  Yerevan. OSM's `addr:city` was no help: it says Yerevan for Jrvezh's Bagrevand houses.
  The snapshot counts one address in the city for three of the names: two buildings that cross the
  line, and «Մելքոնյան 11/4», 300 m from that street beside Tevosyan Street 73/3. Kept, though
  long parts or houses lie outside: the highways (Yerevan–Meghri, –Dilijan, –Kanakeravan, –Gyumri,
  Masis–Yerevan, Bardzrashen–Nubarashen, Artashat–Sevan, Lanjazat–Nubarashen: no other street has
  their names, and they are the city's roads up to its edge); the 12th and 15th streets of the Petros
  Duryan block, a third of whose road lies in Avan beside the block's houses; Siamanto Street, which
  the register has in the Vahagni block, 23 m from OSM's way; the Bagrevand block, partly in Nor Nork;
  and every street with houses on both sides. With Jrvezh's Melkonyan gone and the register's «Մ.
  Մելքոնյան փողոց» on the avenue's line, «Մոնթե Մելքոնյան փողոց» is the avenue's alias (D-058 had no
  room for it). Measured: one fixture row moved, that name's, from possibly to surely. Cost: whoever
  lives in Jrvezh's Bagrevand and calls it Yerevan finds no street until «Regions»; ENA lists their
  outages under Jrvezh, which we store as lines. A database seeded before keeps the 33 rows: delete
  them there (D-062). Alternatives: keeping them as "possibly" (the search would still offer them);
  dropping by length alone (Vahan Teryan Street has 18 houses inside and 1.2 km outside).
  Review: the reviewer agent showed that a way touching an `outside` district and another one
  brought the first back, and that a test of the search had lost its rival street with the drop.
- **D-077 · 2026-12-25 · The council's street namings of 2022–2024 (LUY-146): the 57 decisions name
  or rename 72 streets, a square, a block and 7 lanes and dead ends. 58 of the 81 names were settled
  by OSM; the rest are aliases of the entry on their road, or four new entries (Aleksandr
  Mikayelyan, Emil Dilanyan, Hovhannes Badalyan, Nikol Aghbalyan). «Մկրտիչ Սարգսյան» and Kanaker's
  14th, «Սահակ Պարթև» and Silikyan's 10th were one street in two entries each: merged. «Վերին
  Անտառային» is the own name of one entry and `former` on the six other streets it was divided into.
  «Արմենուհի Տիգրանյան» is an alias of two streets. Aygestan's 1st and 2nd streets and Nork's 1st
  are taken from other roads than OSM names.** Why: a decision's text says which street got the
  name, and OSM had followed most of them, but a name that is found may still stand on the wrong
  road. Two did, and only the measuring of D-072 for their neighbours showed it. In Aygestan the
  register has the 1st street where OSM has the 2nd's name, and the 2nd where OSM has a dead end of
  Sayat-Nova Avenue; OSM's own history says the same: both ways had the right numbers until one
  day's edits of 2021-10-21. In Nork the register has the 1st street on OSM's 3rd (a name no other
  source has today) and the 2nd's 2nd lane on OSM's 1st, and OSM's history has had each road under
  each name: with nothing to decide it, the entry holds both roads, and the lane, an entry (ENA
  lists «ՆՈՐՔԻ 2 փող. 2 նրբ.»), is possibly either. For the rest OSM's history was asked, way by way
  (92 ways of the renamed streets): but for Aygestan's and one short way in Nork, none ever had
  another number than the decision's. That needs no lookup in the register, which was asked for some
  30 names only (D-068). It does not show everything: OSM's Mirzoyan way was never called anything
  but the 1st. Verin Antarayin: OSM has the road's first part by the old name, all of it Artemi
  Ayvazyan Street now, but the old name's 114 addresses stand along all seven (Gohar Gasparyan
  Street by decision 191-Ն of 2020 among them), and ENA lists «Վերին Անտառային 9–192/2, 1–186/13» in
  October 2026, four years after: without `former` a follower of Orbelyan Street gets nothing. The
  price: a follower of the old name gets "possibly" where the alert was sure. Leonid Azgaldyan and
  Gevorg Emin streets, beside which some of the addresses stand too, have no `former`: no decision
  makes them parts of the old street, and ENA lists them by their own names. D-072 refused `former`
  for the other way round, a new name on the old street. Armenuhi Tigranyan: Arabkir's 41st had the
  name by decision 744-Ն from March 2023 to September 2026, so OSM did not swap two renamings, as
  D-067 has it, it is late with one; the heading's district chooses, and without one it is possibly
  either, and so are its lanes in the log, which were surely the 14th's; «Սայաթ-Նովայի պող.» with a
  dead end after it is now possibly the avenue's or Abeghyan Street. Ashot Ghulyan's 1st lane is all
  of OSM's 1st dead end; the council's 1st dead end, «between the 6th and 7th streets», may be
  either of OSM's two. Measured: of 1 517 Yerevan places and log rows of the fixtures 5 moved, of 8
  667 generated names 146, all intended (three shortenings of Tserents Street's «առաջին նրբանցք»
  find nothing now); the accuracy test stays at 901 of 922. ENA's archived logs (17 captures of
  2019–2025) have none of the new names looked for (those OSM lacks or has elsewhere). A database
  seeded before keeps the rows of `kanaker-14th-street`, `silikyan-block-10th-street` and
  `nork-3rd-street`: delete them there (D-062). Alternatives: trusting a name that is found
  (Aygestan's 2nd would stay a road without a house); the register's word alone in Nork (its 2nd
  lane's ten houses are OSM's Mirzoyan Street, and would miss an outage by either name); all the
  other streets looked up in the register (3 % more of it, for what the ways' history shows). Found
  on the way: the session report did not run after `/clear` (the hook's matcher). Review: the
  reviewer agent showed that «Առաջին փողոց», an area's first street written out, had become surely
  Vazgen I Street by its new alias («առաջին» is a common word now), that Gasparyan Street's
  followers still got nothing (its decision was read), the two costs above, and six aliases no test
  held.
- **D-078 · 2026-12-25 · ENA's «ՀԱՂԹԱՆԱԿ զբոսայգի» is Victory Park and «ՆՈՐ ՄԱՐԱՇ թաղ.» the Nor
  Marash block, both new entries; a log's address that ends in «հարակից» (beside it) is that
  address, possibly (LUY-153).** Why: the park's rows stand among the streets around it, in
  Kanaker-Zeytun, where OSM has the park. Parks stay names without a type word, as «Օղակաձև այգի»:
  such a name is found whole only, so «… այգի» alone or another park's name never means it. Nor
  Marash is the neighbourhood that, with Nork, makes the district (Armenian Wikipedia); neither the
  register nor OSM has it, and OSM's «Մարաշ» is a substation in Nor Nork. The task hoped for the
  rows of its start, but the other 706 are in Armash, Yeraskh and Ararat: that one Yerevan address
  may be a filing slip of ENA's, and the block's followers would then get one false alert; the name
  itself has one meaning. «Հարակից» after a street was an unreadable house, so the outage reached no
  one; now the parser takes the word off and marks the row, and the street, lane or house it names
  is alerted as "possibly", but never a whole district for one subscriber beside it. Measured: none
  of 8 740 names and 1 517 places and rows of the fixtures moved. Alternatives: a type word for
  parks («այգի» is also in names of streets and blocks, and one row in a year does not need it); Nor
  Marash as unidentified (no alert for a name with one candidate); an alias «Հաղթանակի այգի» (no
  source writes it); «հարակից» as a sure alert (the row is one subscriber beside the park, not the
  park). Cost: typing «Նորք-Մարաշ» in the street search, which found nothing, now offers the Nor
  Marash block; a district is chosen before the street, as for Malatia-Sebastia. Review: the
  reviewer agent showed that the first version, «հարակից» as a word of the houses, made «փող. 9
  հարակից» a sure alert to house 9, left out lanes, took «ԴԱՎԹԱՇԵՆ հարակից» for the bridge and could
  lose a district in the planned announcement; that the park came before the Haghtanak block in the
  search (names without a type word now rank with the blocks); and an older fault, «ԴԱՎԹԱՇԵՆ 5» as
  surely the bridge's house 5.
- **D-079 · 2026-12-25 · A place has one Russian form in its streets and lanes, by a rule (LUY-154):
  «10-я улица Норагавит», «1-й переулок 34-й улицы Нор Ареш», «2-я улица Мушавана».** The form is
  D-075's: undeclined, unless nearly all of the series is declined (Mushavan, 11 of 12). Noragavit
  had 24 of 31 names declined, but its streets half and half, so it is undeclined too. A lane follows
  its street's own name: «улица Арин Берд», «улица Севан», but «проспект Арцаха» and «улица
  Айгедзора». Why a rule: 49 names were to change, and OSM's editors decline at random, so each fetch
  would bring more. `_RU_PLACES` in `street_wording.py` lists the form to replace, and only right
  after the type word of a street, avenue, lane or dead end at the end of a name: «шоссе Чарбаха»,
  «массив Нор Норка» and «квартал Мушаван» stay. It took over D-075's overrides (six gone, three
  without `name_ru`), and a name set by hand in the other form now fails a test. Shengavit's 9th
  street and Aygedzor Street's 1st lane, which the task did not list, are in it; a test looks at every
  place of the directory, not at a list. Measured: 49 `name_ru` changed, no alias and no slug; 394
  searches in both forms find their own street first, as before. Alternatives: some 50 overrides; a
  key of its own in the overrides (a loader and its checks for fourteen words); declining all (Nor
  Aresh, Nubarashen, Avan, Davtashen and Sari Tagh are not). Old names keep their source's form, as in
  D-075. Review: no defect in the names; the reviewer agent showed an older fault of the wording (a
  hyphen that joins nothing moved on a second pass, fixed) and that the test's place could be two
  people («Есаян» is a woman's street, «Есаяна» would be a man's): such a pair is no place and never
  joins `_RU_PLACES`.
- **D-080 · 2026-12-25 · `scripts/edge_streets.py` finds villages' streets after a fetch (LUY-155), and
  an override's `at_edge` keeps the ones that are Yerevan's.** One Overpass query (4 MB, a second)
  reads the boundary, the named roads within 400 m of it and the addresses within 700 m, as in
  D-076; the build's own `Builder` says which roads are an entry's, so merges, `drop` and `outside`
  mean the same in both. The unit is an entry in one district, with the roads of its name beyond the
  edge that join it: a road the answer lacks lies far inside and settles the district as the
  street's own. Listed: more metres outside than inside, or houses along the road outside and none
  inside. A lane or dead end goes with its street, where that is dropped, `outside` or listed: one of
  Arinj's met neither rule. The whole entry is listed only when nothing in its other districts speaks
  for the city (a house of the name, a road far inside, a district given by hand), as "all" invites a
  `drop`.
  `at_edge` takes districts, not a yes: a village's road that later brings the street another
  district is listed again. Measured: without LUY-151's overrides the script finds all its 32 dropped
  streets and both `outside` districts, and nothing that D-076 had not settled but one: Gevorg Chaush
  Street had Davtashen through a way of Kasakh whose name has no type word (6 m of 420 inside, 11
  houses outside); now `outside`. Kept by `at_edge`: four highways and the Petros Duryan block's 12th and
  15th streets, for D-076's reasons; the rest of D-076's kept streets have more road inside than outside,
  or roads far inside. Alternatives: areas on the server (no lengths); a geometry library (a dependency for 60 lines); a
  baseline file of known findings (a second place for what the overrides say, without a reason).
  Limits: blocks are not looked at, and the snapshot and the answer must be of about one time (roads
  of the edge the answer lacks are named). Review: the reviewer agent showed that the first version
  said "all" of a street with its own houses in another district, passed over lanes spelt with a
  genitive («… փողոցի 1-ին փակուղի») or in an `outside` district, and let one address anywhere in the
  district hide a street whose houses are all outside. The security-auditor agent showed that text of
  a hostile server which no check reads reached the terminal through the traceback of writing the
  file, that names of shops stayed on disk, and that a zigzag boundary within the caps would run for hours:
  the parser now rebuilds the answer of the fields that are read, points must lie near Yerevan, and
  reading ends after a minute.
- **D-081 · 2026-12-25 · The council's street namings of 2010–2021 (LUY-149): 31 decisions give 55
  names, of which 43 were found surely. Six more are new entries: Kasakh, Grigor Tatevatsi, Varaga
  and Geghama Mountains streets of the Vahagni block, Sergey Parajanov Street and Argentina Square;
  four are aliases of the entry on their road: Levon Shant (OSM: Vahan Teryan), Shahamir
  Shahamiryan, Grigor Harutyunyan, «Սուրբ Գրիգոր Լուսավորչի». Two stay out: the park «Կաղնուտ», as
  parks are entries once ENA lists one (D-078), and Mkhitar Heratsi Square, which has no house,
  while «ՀԵՐԱՑՈՒ 4» without a type word would no longer be surely Heratsi Street's. Nerkin
  Shengavit's 9th street and Shahamiryanner, and Lepsius 2nd and Usub Bek Temuryan, were one street
  in two entries each: merged. «Հրազդան փողոց» is `former` on Kasakh Street, «Ձորափի փողոց» on India
  Street, «Շահամիրյանների փողոց» on Hrant Vardanyan Street.** Why: for the renamed streets OSM's
  history of the ways shows the decision's old names, but a street named for the first time has
  none, so the register's line was laid over OSM's roads (30 names looked up, one at a time, D-068).
  In the Vahagni block OSM has two of the 24 names wrong, and their houses too (18 and 26); no
  decision has its names. Five neighbours measured are right, Meghri among them, which OSM called
  «Հրազդան» in 2016–2017. India Street's line is all of OSM's Dzorap Street, where 26 of the old
  name's 30 addresses stand; the rest of Dzorap Street goes on from Uruguay Square. D-069 kept the
  9th street apart, as two joined streets may each have a No. 5: OSM's houses say no, the 11 by the
  old name stand among the others (51, 53, 55, 57) and share no number. Lepsius 2nd shares one, No.
  31, a house entered twice. «Քոչինյան» of Nor Nork, a part of Tevosyan Street since 28-Ն of 2013,
  does have numbers 1 to 5 of its own: it stays an entry, and an outage ENA lists there as
  Tevosyan's reaches only that avenue's followers. Shahamiryanner: 400-Ն of 2021 moved the name from
  Hrant Vardanyan Street to the 9th, 1 km away in the same district, and ENA, whose lists of
  2021–2022 have the 9th by its name of before 2017, may mean either. Samvel Gevorgyan (151-Ա) is
  found, but the register's line runs along OSM's Ashtarak highway, and OSM's one way of the name
  lies 0.1 to 0.4 km from it: a part of the highway, so no alias there (D-072). Measured: of the 951
  names of the fixtures 5 moved, of 6 324 generated ones 62, all intended; the accuracy test stays
  at 901 of 922. Price: «Հրազդան փողոց» under Ajapnyak's heading is possibly Kasakh Street and
  possibly Shengavit's, as a present name elsewhere stays (D-067); «Ձորափի» and «Շահամիրյանների» are
  never sure; and who follows «Ձորափի 40» gets nothing for an outage listed as India Street's (a new
  name is no alias of the old street, D-072). A database seeded before keeps the rows of
  `lepsius-2nd-street` and `nerkin-shengavit-9th-street`: delete them there (D-062). Not measured:
  thirteen names of the Vahagni block against the register, to keep the lookups few (Siamanto is
  D-072's). Alternatives: the block's new names as own names of OSM's entries (own names stay OSM's,
  D-068); an alias «Հովհաննես Թևոսյան» on Kochinyan Street (every outage of a 7 km avenue). Review:
  the reviewer agent showed that an alias «Սամվել Գևորգյան փողոց 1-ին նրբանցք» on Melkumov Street,
  two of whose seven ways are that lane, sent it sure alerts of others (the measure had listed only
  the ways on the line); the price of Heratsi Square; the former name of Vardanyan Street; and a
  Russian name changed by the way (Hrazdan Street).
- **D-082 · 2026-12-25 · Nor Kharberd's Dzor and Ajapnyak blocks (LUY-152): the Dzor block's 1st to
  4th streets, the Ajapnyak block and its 2nd street are entries; the Ajapnyak block's 1st is an alias
  of OSM's «Աջափնյակ փողոց Խարբերդ». There is no 5th or 6th Dzor street, against the task's wording.
  «Աջափնյակի 1-ին» and «7-րդ փողոց» are aliases of Arzumanyan and Sisakyan streets, the 1st of
  Kharberd's too. An area's name found shortened outside the address's district is "possibly"; an
  area and its street are looked up as one name first.** Why: the register's lines (one name at a
  time, D-068) were laid over OSM's roads. The Ajapnyak 1st covers all three ways of OSM's street,
  both ways round, so an entry would split its followers; the others run along roads without a name
  (91 to 100 % of each line). All lie in Shengavit. A 5th and 6th Dzor street are in no source: the
  register (names and previous names, several spellings), decision 489-Ն, which names the 4th alone
  as existing, the city's page of renamed streets, a web search; OSM's 24 houses on a bare «5-րդ» and
  «6-րդ փողոց» near by are the village's. An outage ENA lists there gets a line for review. Short
  names are the risk: «Աջափնյակ» is a district too, whose 1st and 7th streets were renamed in 1966;
  what the 2nd to 6th are called today no source says. So the short 1st is both streets', and the
  district chooses; the 2nd outside Shengavit is Kharberd's only possibly.
  Found on the way: D-063 gave «Նոր Խարբերդ» to the numbered streets only, so «Նոր Խարբերդի
  այգեգործական տարածքի Կենտրոնական փողոց», as the city writes it, reached no one: aliases on the
  named ones, with a comma where the bare name may be another street's (D-074). And «1-4-րդ
  փողոցներ» was one street of no name: ordinals now make a range before a plural word. Before a
  singular one they stay one number, a line for review.
  Measured: none of the 2 024 rows and slots of the fixtures moved; of 12 295 generated names 128,
  all intended; of 960 made-up lists 280, all with an ordinal range before a plural. Limits: without
  a heading «ՁՈՐ-3» in the log is surely Kharberd's, as nothing says where it lies; under Shengavit
  «Աջափնյակ թաղամաս» without «Նոր Խարբերդ» stays the district; and a list that names the area once
  («Նոր Խարբերդի Կենտրոնական, Նալբանդյան փողոցներ») gives it to the first street only. ENA has
  written none of them in the fixtures. Alternatives: entries for a 5th and 6th by the series alone
  (a guess; nothing says where they are); refusing a shortened match outside the district (a missed
  outage instead of a needless alert, D-063); «Նոր Խարբերդ Նալբանդյան փողոց» without the comma,
  which helps in that list (tried: «Նալբանդյան 34-59» of 2020-09-21, among Kentron's streets, was
  possibly Kharberd's). Review: the reviewer agent showed that the 1966 name, given to Arzumanyan
  Street alone, took the block's 1st street for sure; that names without a type word («ԱՋԱՓՆՅԱԿ-2»)
  passed the new rule by; that it made «Ավետիսյան 2 փողոց» unsure under Nor Nork, where ENA files
  it (a surname is no area's name); and that Kharberd's streets were still Kentron's, or a whole
  district, where the area stands apart. My own check found that the rule, for blocks too, made
  ENA's «Գ-3 թաղ.» under Davtashen (2024-02-24), rightly Nazarbekyan's, unsure. The security audit
  found what plain ranges did before and ordinal ones now did too: no cap on streets times houses
  (333 000 targets and 600 MB from one page: `MAX_ROWS`, 20 000 with the spans, 606 seen), lanes after
  a list read long after the item was too long (up to 9 s, now 0.8), and an unread item of too many
  streets stored with the name after it; and that `_in_area` kept every joined text of a long area.
