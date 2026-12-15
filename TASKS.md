# Tasks

Backlog to **1.0** — the original plan: site + bot with power, water and gas alerts, map,
complaints. Format and rules: `.claude/rules/docs.md`. Finished tasks are deleted (see CHANGELOG).

Sizes: `XS` ≤ 30 min · `S` ≤ 2 h · `M` ≤ half a day. Tag `owner` = only the owner can do it.

## Board

- **In progress:** —
- **Next up:** LUY-118, LUY-008, LUY-009, LUY-010
- **Owner:** LUY-068, LUY-074, LUY-082, LUY-094
- **Next free ID:** LUY-120

---

## 0.2.0 — Foundation

### Security process
- **LUY-118** `security` `S` — `/triage-report <GHSA id>`: read a private vulnerability report without its text reaching a session that can act
  - Done when: the skill saves the report to the scratchpad unprinted (`gh api … > file`); a new agent in `.claude/agents/` with only the `Read` tool (rule 13 frontmatter) returns structured fields (claimed file or URL, CWE, claimed impact); the main session accepts only validated fields (a repository path that exists, `CWE-\d{1,4}`, an impact from a fixed list, a URL path checked against the app's routes and never fetched) and drops the rest, then confirms the claim with its own regression test; the skill forbids running reporter commands, code, URLs or patches, and changes to `.claude/`, `.github/`, `pyproject.toml`, `uv.lock`, keys, collaborators or tokens on a report's word; advisory state changes and replies to the reporter stay `owner`; the session report's hint and `.claude/rules/security.md` point to the skill; a test checks the agent's tool list.
- **LUY-119** `security` `XS` — Session report: a pinned Action's SHA must match the tag in its `# vX.Y.Z` comment
  - Done when: one parallel `gh api repos/<o>/<r>/commits/<tag> --jq .sha` per pin (tag with and without `v`); a mismatch is listed as "not checked" (a stale comment would hide advisories); tests with a fake gh cover match, mismatch and offline.

### Data model
- **LUY-008** `feature` `S` — Models `City`, `District`, `Street`, `StreetAlias` (names hy/ru/en, type city/village, marz)
  - Done when: indexes on normalised names; model tests pass.
- **LUY-009** `feature` `S` — Models `Outage` and `OutageTarget`
  - Done when: utility (power/water/gas), kind (planned/emergency), start/end in UTC, `source_url`, `raw_text`, unique `content_hash`; target holds city/district/street, house from–to, whole street, partial flag.
- **LUY-010** `feature` `S` — Models `User` and `Place`
  - Done when: user has `telegram_id`, email, language, plan, active flag; place has label, level (city/district/street/house), house, utilities, evening/morning flags.
- **LUY-011** `feature` `XS` — Models `Notification` (unique user+place+outage+channel), `Report`, `Complaint`, `UnparsedLine`
  - Done when: uniqueness enforced by a DB constraint; tests pass.
- **LUY-012** `test` `XS` — Initial Alembic migration with upgrade + downgrade test
  - Done when: the test applies and reverts all migrations on an empty DB.
  - Depends: LUY-008…011

## 0.3.0 — Address directory (Yerevan)

- **LUY-013** `research` `S` — Choose the street source (OSM Overpass vs municipality lists)
  - Done when: decision in `docs/decisions.md` after comparing 50 streets in hy/ru/en.
- **LUY-014** `chore` `S` — `scripts/fetch_streets.py`: Yerevan streets with `name:hy/ru/en` → `data/yerevan_streets.json`
  - Done when: file committed; script is re-runnable; licence note (ODbL) in README.
- **LUY-015** `feature` `S` — Map streets to the 12 administrative districts
  - Done when: every street has ≥ 1 district; streets crossing districts list all of them.
- **LUY-016** `feature` `S` — `flask seed-addresses` loads cities, districts, streets idempotently
  - Done when: running twice leaves the same row counts.
- **LUY-017** `feature` `S` — Address normaliser
  - Done when: handles case, `ё`, «և», street-type words (ул., пр., փող., պող., street), initials («АВЕТИСЯН А.»), ordinals («2-րդ», «2-й»); table-driven tests.
- **LUY-018** `feature` `S` — Transliteration hy ↔ ru ↔ Latin for search and aliases
  - Done when: «Բաղրամյան» ↔ «Баграмяна» ↔ «Baghramyan» round-trip tests pass.
- **LUY-019** `feature` `M` — Street matcher: exact alias → normalised → fuzzy, with confidence
  - Done when: ≥ 98 % correct on 100 real street spellings from ENA pages; ambiguous names return candidates.
- **LUY-020** `feature` `S` — House-number parser
  - Done when: `16`, `30Ա`, `21-23`, `8,10`, `1/2`, `2 туп. 6`, missing → ranges or whole street; tests pass.
- **LUY-021** `feature` `S` — Prefix search service across three scripts
  - Done when: «Баг» → Баграмяна first; < 20 ms over the full directory.

## 0.4.0 — ENA parser (power)

- **LUY-022** `chore` `S` — Fetcher: one httpx client, timeout, retries with backoff, conditional GET, host allow-list
  - Done when: tests with a mocked transport cover 200, 304, 5xx, timeout, foreign host.
- **LUY-023** `test` `S` — ENA fixtures: hy + ru pages (planned + emergency), incl. older Wayback Machine snapshots
  - Done when: ≥ 30 planned announcements saved under `tests/fixtures/ena/`; `scripts/save_fixture.py` exists.
- **LUY-024** `feature` `S` — Emergency table parser → rows (start, settlement type, settlement, street, house, subscribers)
  - Done when: every row of the fixtures parses; malformed rows go to `UnparsedLine`.
- **LUY-025** `feature` `S` — Align hy/ru emergency rows → `StreetAlias` pairs
  - Done when: aliases learned from fixtures improve matcher accuracy (measured in a test).
- **LUY-026** `feature` `M` — Planned-outage text parser
  - Done when: day (year inferred), district blocks, time ranges, street + house lists, «մասնակի» partial flag, non-residential notes extracted from all fixtures.
- **LUY-027** `feature` `S` — Resolver: parsed addresses → `OutageTarget`; unresolved → `UnparsedLine` with reason
  - Done when: fixture run stores targets for resolved lines and a reason for every unresolved one.
  - Depends: LUY-019, LUY-020
- **LUY-028** `feature` `S` — Upsert by content hash; changed times update the outage
  - Done when: three repeated runs on the same page create no duplicates.
- **LUY-029** `feature` `S` — `flask parse-outages` CLI: fetch → parse → store, summary log, exit ≠ 0 on failure
  - Done when: end-to-end test on fixtures.
- **LUY-030** `test` `S` — Accuracy test on 30 hand-labelled announcements
  - Done when: ≥ 95 % of addresses resolved correctly; the test fails below that.
- **LUY-031** `feature` `XS` — Alert when the unparsed share exceeds 5 % (error log now, Sentry later)
  - Done when: a test with a broken fixture triggers the alert.
- **LUY-032** `research` `XS` — Look for fallback ENA channels (Facebook, Telegram, news)
  - Done when: findings recorded in `docs/market.md`.

## 0.5.0 — Website MVP

- **LUY-033** `feature` `S` — i18n layer: URL prefixes `/hy` `/ru` `/en`, switcher, `<html lang>`, `hreflang`
  - Done when: library choice recorded (Flask-Babel vs own catalog); a missing-key test fails the build; the catalogue starts from the strings table on `docs/design-system.pdf` p. 24, including `place.follow_short` (Հետևել · Следить · Follow) and `report.no_power_short` (Լույս չկա · Нет света · No power); keys for strings the table lacks (menu items, sign-in, close, share) are written from the glossary in `.claude/rules/i18n.md`, not copied from mockups; day labels (today, tomorrow) and weekday names (the bot's «15.12, երեքշաբթի») are catalogue keys, next to the language-neutral `luyska.times` formatting (D-029).
- **LUY-034** `feature` `S` — Design tokens `src/luyska/static/css/tokens.css` + base CSS (dark only — no light theme, no toggle)
  - Done when: `tokens.css` is page 26 of `docs/design-system.pdf` as is, plus tokens for values p. 27 hard-codes (focus offset, menu slide) and for the p. 17 control heights 40, 56 and 64 (48 is `--tap`; D-020); base CSS covers page 27 (dark `html`, The Line, focus ring, image zoom, dark map tiles) with The Line as on pp. 15 and 27: the same line on hover, `:focus-visible` and `:active`, 2 px for buttons, menu links and the current page, paragraph links turn solid on focus, no line on disabled elements; contrast meets WCAG AA as in the PDF (p. 8) — a test recomputes the ratios from the token hex values.
- **LUY-107** `chore` `S` — Self-host Google Sans: woff2 subsets latin, latin-ext, cyrillic, armenian × 400/500/700 + `OFL.txt`
  - Done when: files in `static/fonts/` next to `OFL.txt`; one `@font-face` per file (subset × weight) with `unicode-range` and `font-display: swap`; a size-adjusted fallback face avoids layout shift; only the Armenian 400 file is preloaded; no request to a font CDN; licence checked at the source (else the D-014 fallback, Noto Sans + Noto Sans Armenian).
  - Depends: LUY-034
- **LUY-035** `feature` `S` — Base layout: header (wordmark «ԼՈՒՅՍ ԿԱ՞», language switch), footer (sources, privacy, contact, reference-only disclaimer)
  - Done when: `base.html` renders in all three languages and follows the page anatomy of `docs/design-system.pdf` p. 11; wordmark font size ≥ 16 px (p. 12); the favicon is the bot avatar's mark (Ivory Լ, amber ՞ on Asphalt, p. 12), rendered by `scripts/make_bot_avatar.py`; the header has no primary button — «Ստուգել հասցեն» is an optional secondary (outline) button, never on the home page (p. 13); Jinja filters for `luyska.times` (`format_date`, `format_time`, `format_time_range`), so templates never format times themselves; snapshot test of key elements.
- **LUY-108** `feature` `S` — Top menu (`docs/design-system.pdf` pp. 13–14): hover panels on desktop, «ՄԵՆՅՈՒ» `<details>` panel on phones
  - Done when: one Jinja macro renders both menus; works without JS (`:hover` / `:focus-within`, `<details>`); JS adds Esc (focus returns to the item), outside click and `aria-expanded`; tests check that items with a panel are `<button>` elements and the current page has `aria-current="page"`; the desktop header and the end of the phone panel hold the language switch (sign-in «Մուտք» joins with LUY-054); no «Ստուգել հասցեն» on the home page, and the phone panel never shows it (`docs/design-system.pdf` pp. 13–14; D-020).
  - Depends: LUY-035
- **LUY-036** `feature` `S` — Home page: hero "Power at your address" + address form that works without JS
  - Done when: submitting the form without JS reaches the result page (test); the form's «Ստուգել» is the only primary button on the page and the hero address field is 64 px (`docs/design-system.pdf` pp. 13, 17).
- **LUY-037** `feature` `S` — Street autocomplete (vanilla JS, debounce) on `GET /api/streets?q=` (rate-limited)
  - Done when: API returns ≤ 10 ranked matches in < 50 ms; excess requests get 429; limits key on the real client IP (the Worker overwrites `X-Forwarded-For` with `CF-Connecting-IP`, the app uses `ProxyFix`), and `/healthz` is exempt.
- **LUY-038** `feature` `S` — Address result page: today/tomorrow outages, link to the original text, "Follow this address"
  - Done when: fixture-backed test shows the right outages for a house inside and outside a range; layout as `docs/design-system.pdf` pp. 20–21 — "Follow" is the only primary button, chips show state only (source as text), gauge 220 px on phones; on phones Follow sits in the bottom action bar as a 56 px primary with the short label `place.follow_short` (pp. 21, 24); Report joins the bar with LUY-084.
- **LUY-039** `feature` `S` — City → district → street pages with SEO URLs (`/hy/yerevan/kentron/baghramyan`)
  - Done when: every street has a page per language with canonical + `hreflang` built from `SITE_URL`.
  - Depends: LUY-113
- **LUY-040** `feature` `S` — "Outages today / tomorrow in Yerevan" pages per district, refreshed after each parse
  - Done when: pages list current outages and show the last update time.
- **LUY-041** `feature` `XS` — `sitemap.xml` (all languages) + `robots.txt`
  - Done when: sitemap lists all street/district pages; validated against the sitemap schema in a test.
- **LUY-042** `feature` `XS` — Meta + OpenGraph tags; JSON-LD where useful
  - Done when: every page has title, description and OG tags in its language (test).
- **LUY-109** `feature` `S` — OG share image 1200 × 630 per district, street and address result page (`docs/design-system.pdf` p. 23), in `src/luyska/web/og.py`
  - Done when: dark image with wordmark, overline (place · date), status, time, stripe and domain in the page language; colours are the token values; cached until the data changes; test checks size, language and cache hit.
  - Depends: LUY-038, LUY-039, LUY-042, LUY-107
- **LUY-043** `security` `S` — Security headers (CSP, HSTS, nosniff, referrer, frame-ancestors) + CSRF
  - Done when: tests assert headers, `/healthz` included (set app-wide, not per blueprint); POST without token → 400; HTTPS is enforced at the Cloudflare edge, not by an in-app redirect (the container healthcheck uses plain HTTP); no security check is ever switched off by `TESTING` / `app.testing` (a mis-set `LUYSKA_ENV=testing` would switch it off in production).
- **LUY-113** `security` `XS` — `SITE_URL`: the canonical https origin for every link that leaves a request
  - Done when: production refuses to start without an `https://` `SITE_URL`; one helper builds external links (canonical, OG, magic links, alerts sent from cron) from it, never from the request's `Host`; a test with a forged `Host` header still gets the canonical origin.
- **LUY-114** `security` `S` — Proxy and request hardening behind the Worker
  - Done when: `ProxyFix` with the exact hop count (`request.is_secure` true behind the Worker); `TRUSTED_HOSTS` in production (the domain plus the container healthcheck's localhost); app-wide `MAX_CONTENT_LENGTH`; production session cookie named `__Host-session` before login ships; one cookie helper sets `Secure`, `HttpOnly`, `SameSite=Lax`, and a test checks every production `Set-Cookie`.
- **LUY-044** `feature` `XS` — 404 / 500 pages in three languages
  - Done when: tests hit an unknown URL and a forced error in each language.
- **LUY-045** `test` `S` — Accessibility + Lighthouse pass on home and street pages
  - Done when: Lighthouse ≥ 90 for performance, accessibility and SEO; results noted in CHANGELOG.

## 0.6.0 — Accounts and Telegram bot

- **LUY-047** `feature` `S` — `/telegram/webhook` with secret-token check + `flask set-webhook` CLI
  - Done when: wrong or missing secret → 403 (test); with the bot module imported, `TeleBot` records are printed once, masked (`remove_library_handlers`, D-028; test); update bodies and message texts are never logged.
- **LUY-048** `feature` `S` — `/start`: language choice (hy/ru/en) → main menu; user upserted
  - Done when: handler tests for new and returning users in each language; `/start` asks for the language outright (Telegram has no Armenian interface, so `language_code` is rarely `hy`); the profile texts of `scripts/set_bot_profile.py` move into the i18n catalogue.
- **LUY-049** `feature` `M` — Add-place dialog: city → district → street (prefix search) → house / whole street → utilities → time
  - Done when: dialog state stored in DB (survives restarts); handler tests for each step.
- **LUY-050** `feature` `S` — Location share → nearest street via Nominatim reverse geocoding (≤ 1 req/s, cached)
  - Done when: mocked Nominatim test resolves a point to the right street; cache hit skips the request.
- **LUY-051** `feature` `S` — `/places`: list, rename, edit, delete
  - Done when: handler tests cover each action; users only see their own places.
- **LUY-052** `feature` `S` — `/today` and `/check <address>`
  - Done when: fixture-backed tests return outages for a saved place and a one-off address.
- **LUY-053** `feature` `XS` — Free limit of 3 places with a clear message
  - Done when: the fourth place is refused in bot and site (tests).
- **LUY-054** `security` `S` — Site login with the Telegram Login Widget (hash + `auth_date` check)
  - Done when: tampered hash or stale `auth_date` → rejected (tests); sign-in «Մուտք» shows in every desktop header and at the end of the phone menu panel (`docs/design-system.pdf` pp. 13–14, 22) (the bot is already linked to `luyska.com` through `/setdomain`).
- **LUY-055** `security` `S` — Site login by email magic link (signed, 15 min, single use) + SMTP sender
  - Done when: expired and reused links are rejected (tests); SMTP mocked; links built from `SITE_URL`, never from `Host`; the domain's SPF, DKIM and DMARC records allow the chosen mail provider (until then SPF `-all` and DMARC `reject` refuse all mail from the domain).
  - Depends: LUY-113, LUY-114
- **LUY-056** `feature` `S` — "My places" page; one account across site and bot (link Telegram + email)
  - Done when: a place added in the bot shows on the site and vice versa (test).
- **LUY-057** `feature` `S` — Delete account and all data (site button + bot command)
  - Done when: after deletion no rows reference the user (test).

## 0.7.0 — Notifications

- **LUY-058** `feature` `M` — Matching service: `OutageTarget` ↔ `Place` at house / street / district / city level
  - Done when: partial matches are flagged "possibly your address"; table-driven tests.
- **LUY-059** `feature` `S` — Notification composer in hy/ru/en: utility, time, address, source link, share buttons
  - Done when: snapshot tests of the text in three languages; format as in `.claude/rules/bot.md` (answer · place · when · kind + source, ≤ 2 inline buttons per row).
- **LUY-060** `feature` `S` — Telegram sender: ≤ 30 msg/s, 429 retry, 403 → user inactive
  - Done when: tests with a fake Telegram API cover throttling, retry and blocked users.
- **LUY-061** `feature` `S` — Email sender with a signed unsubscribe link
  - Done when: the unsubscribe link disables email for that place only (test); template and body as the email sample on `docs/design-system.pdf` p. 23 — dark, 600 px, inline styles, bot order (answer · place · time · kind + source), one button, unsubscribe per place.
- **LUY-062** `feature` `S` — `flask send-notifications --slot evening|morning`, idempotent via `Notification`
  - Done when: running a slot twice sends each alert once (test).
- **LUY-063** `feature` `S` — Instant alert for new emergency outages (opt-in per place)
  - Done when: a new emergency row for a subscribed street triggers one alert (test).
- **LUY-064** `feature` `XS` — "Share with neighbours" / "Add parents' address" deep links in every alert
  - Done when: links open the bot with a prefilled street (test of link format).

## 0.8.0 — Cloudflare deploy and closed beta

- **LUY-065** `ops` `S` — Dockerfile (python:3.15-slim, uv, gunicorn, non-root, healthcheck) + `.dockerignore`
  - Done when: image < 200 MB; `docker run` serves `/healthz` with the real version (not `0+unknown`, which means the project was not installed); `.dockerignore` excludes `.env*`, `.venv`, `instance/`, `*.db`; `HEALTHCHECK` uses the Python stdlib (no curl in the image); debug is off; `CMD` is `gunicorn 'luyska.wsgi:production_app()'` (never `flask run`); `LUYSKA_ENV=production` and `FLASK_SKIP_DOTENV=1` set in the image, no secret in `ENV` / `ARG`; dependencies installed with `--no-dev` (no python-dotenv, so no `.env` is ever read); `.dockerignore` also excludes `.flaskenv`; `docker run` without secrets, and with `-e LUYSKA_ENV=development`, exits non-zero with `ConfigError`; gunicorn's access log stays off (it logs client IPs and query strings; the app logs each request itself, D-028); gunicorn's error log uses the app's `RedactingFormatter` (a `logger_class` in the gunicorn config) and its "Error handling request" line drops the query string (test).
- **LUY-066** `ops` `S` — Edge Worker in `deploy/worker/` routing to the Container; `wrangler.jsonc` without secrets
  - Done when: `wrangler dev` routes `/healthz` and `/telegram/webhook` to the container locally; the Worker never answers or caches `/healthz` itself; `TELEGRAM_BOT_TOKEN` and `TELEGRAM_WEBHOOK_SECRET` are Cloudflare secrets (`wrangler secret put`), never in the config; once deployed, `https://luyska.com/healthz` answers with a valid certificate (Universal SSL).
- **LUY-067** `ops` `S` — Cron Triggers → `POST /tasks/parse` (every 30 min) and notification slots; secret-header check
  - Done when: crons defined in config; endpoint rejects calls without the secret (test).
- **LUY-068** `ops` `XS` `owner` — Workers Paid plan + managed Postgres account (PlanetScale via Cloudflare or Neon)
  - Done when: plan active; `DATABASE_URL` stored as a Cloudflare secret.
- **LUY-069** `ops` `S` — Migrations on deploy; Postgres settings (SSL required, small pool)
  - Done when: a deploy applies pending migrations before traffic switches; SSL enforced: production sets `sslmode=verify-full` and `sslrootcert=system` in the engine's `connect_args`, which win over URL parameters, so `?sslmode=disable` cannot downgrade it (psycopg's default `prefer` falls back to plaintext; check in the Linux image that `system` finds the CA bundle); small pool with `pool_pre_ping`; tests.
- **LUY-071** `ops` `S` — Deploy path: local `wrangler deploy` script vs Actions (public repo: minutes free; but a Cloudflare API token would live in repo secrets) — decide and implement
  - Done when: decision recorded; one command deploys; README documents it; a pushed security fix can be live within the hour (`/healthz` shows the running version, D-021).
- **LUY-072** `ops` `S` — Sentry, Cloudflare Web Analytics, uptime check on `/healthz`
  - Done when: a test error reaches Sentry without personal data; analytics shows visits; the uptime check requires 200 and `"status": "ok"`; `/healthz` is left out of Sentry traces; Sentry runs with `include_local_variables=False` and `send_default_pii=False` (config frames hold every environment variable); events and log breadcrumbs pass through `luyska.logs.redact` (`before_send`, `before_breadcrumb`): Sentry reads log records before the stdout formatter masks them.
- **LUY-073** `ops` `S` — Database backups (provider PITR or nightly dump to R2) + restore test
  - Done when: a restore into a scratch DB succeeds and is documented.
- **LUY-074** `ops` `XS` `owner` — Closed beta: invite 50 people
  - Done when: 50 invitations sent; feedback collected through LUY-075.
- **LUY-075** `feature` `XS` — `/feedback` bot command + site form, stored in DB
  - Done when: messages from both channels are stored and listed for the admin (test).

## 0.9.0 — Water and public launch

- **LUY-076** `research` `S` — Veolia Jur source: `veolia.am` blocks bots (403); find a fetchable channel
  - Done when: a working channel is recorded in `docs/decisions.md` and `.claude/rules/parsers.md`.
- **LUY-077** `test` `S` — 30 water announcement fixtures
  - Done when: fixtures saved under `tests/fixtures/veolia/`.
- **LUY-078** `feature` `M` — Water parser (planned + emergency; street / area level)
  - Done when: all fixtures parse; accuracy ≥ 95 % in a labelled test.
- **LUY-079** `feature` `S` — Water in the parse CLI, notifications and page filters (power / water)
  - Done when: an end-to-end test sends a water alert; pages filter by utility.
- **LUY-080** `research` `XS` — Capabilities of @anjatumbot and the Veolia Jur bot
  - Done when: `docs/market.md` updated with what each does (or "unverifiable" with the reason).
- **LUY-081** `docs` `S` — Privacy policy + terms (reference info; official sources) in hy/ru/en; consent at first subscription
  - Done when: pages published; subscription is impossible without consent (test).
- **LUY-082** `ops` `XS` `owner` — Contact the «Армения ЖКХ» channel admin about cross-promotion; posts in district chats
  - Done when: outcome noted in `docs/market.md`.
- **LUY-083** `feature` `XS` — Cookieless referral tracking for launch channels (`?ref=`), aggregated only
  - Done when: counts per `ref` stored without personal data (test).

## 0.10.0 — Map and "no power" reports

- **LUY-084** `feature` `S` — "I have no power" / "Power is back" in bot and site → `Report` (1 per hour per account)
  - Done when: a second report within an hour is refused (test); on phones Report joins Follow in the address result's bottom action bar with the short label `report.no_power_short` (`docs/design-system.pdf` pp. 21, 24).
- **LUY-085** `feature` `S` — Show an outage after ≥ 3 reports from one street within 1 h; auto-expire
  - Done when: tests cover the threshold and expiry.
- **LUY-086** `feature` `S` — Map page (Leaflet + OSM): ENA emergency outages + aggregated reports; street geocodes cached
  - Done when: the map shows both layers from fixture data; works on mobile.
- **LUY-087** `feature` `XS` — Map JSON API with 60 s cache and rate limit
  - Done when: repeated calls within 60 s hit the cache; excess requests get 429.
- **LUY-088** `feature` `S` — Opt-in "outage near you" alert from reports
  - Done when: crossing the threshold alerts subscribed users on that street once (test).

## 0.11.0 — Complaints, compensation, partners

- **LUY-089** `research` `S` — Complaint addressees (ENA, PSRC, government e-request) and compensation rules
  - Done when: addressees, formats and legal basis recorded with sources in `docs/`.
- **LUY-090** `feature` `S` — Complaint generator: hy/ru/en templates filled with outage data
  - Done when: generated text includes address, outage times and source link (snapshot tests).
- **LUY-091** `feature` `S` — Compensation wizard for damaged appliances: steps, documents, generated application
  - Done when: the wizard produces a complete application for a fixture case.
- **LUY-092** `feature` `XS` — Collective complaint per building (residents join one complaint)
  - Done when: joining increments the count once per user (test).
- **LUY-093** `feature` `S` — Partner block (stabilisers, UPS, power banks) on outage pages; click tracking
  - Done when: partner links come from config; clicks counted without personal data.
- **LUY-094** `ops` `XS` `owner` — Agree commissions with 1–2 local shops
  - Done when: partner links and terms added to config.

## 0.12.0 — Gas

- **LUY-095** `research` `S` — Gas outage sources (Gazprom Armenia notices via news sites) + fixtures
  - Done when: source recorded; ≥ 10 fixtures saved under `tests/fixtures/gas/`.
- **LUY-096** `feature` `M` — Gas parser + notifications, pages and filters
  - Done when: an end-to-end test sends a gas alert; pages filter by gas.

## 1.0.0 — Launch-ready

- **LUY-097** `test` `S` — End-to-end: fixture announcement → parse → match → alert text in three languages
  - Done when: one test covers the full path for power, water and gas.
- **LUY-098** `test` `S` — Load test: 2 000 users per notification slot
  - Done when: a slot completes in < 2 min; cached page TTFB < 300 ms.
- **LUY-099** `security` `S` — Full audit (`security-auditor` agent) + clean `uv audit`
  - Done when: no open critical or high findings.
- **LUY-100** `docs` `S` — Help / FAQ page in hy/ru/en
  - Done when: page live and linked from the footer and the bot menu.
- **LUY-101** `feature` `S` — Admin metrics: subscribers, 30-day retention, parse accuracy, unparsed lines
  - Done when: admin-only page shows the four numbers (access test).
- **LUY-102** `feature` `S` — Admin page to review `UnparsedLine` and add street aliases
  - Done when: adding an alias re-resolves matching lines (test).

---

## After 1.0 (spec v3 — start only after validation: 2 000 subscribers, ≥ 60 % 30-day retention)

Coarse items; split into small tasks before starting.
- Business plan: 10 addresses, history, monthly report, team alerts, payments (4 900 ֏/month) — interview 10 owners first (`owner`).
- HOA plan: building-wide broadcast, collective complaints (9 900 ֏/month per building).
- Regions: marzes and villages.
- Auto-detector: home router / old phone reports power loss.
- Data API for media, developers, real-estate agencies (after 6 months of data).
- Local ads on district pages (after 10 000 visits/month).
