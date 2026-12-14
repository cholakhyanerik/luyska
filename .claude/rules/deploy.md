---
paths:
  - "Dockerfile"
  - ".dockerignore"
  - "deploy/**"
  - "wrangler.*"
  - ".github/**"
---

# Deployment on Cloudflare (rule 16) and CI budget (rule 11)

## Target architecture (decided 2026-12-13, see docs/decisions.md D-007)
- **App:** the Flask app in a Docker image (`linux/amd64`, Python 3.15, uv, gunicorn, non-root)
  running as a **Cloudflare Container** (GA since 2026-04; needs Workers Paid, $5/mo). Instance
  type `basic` (1/4 vCPU, 1 GiB) to start.
- **Edge Worker** (`deploy/worker/`, TypeScript, `@cloudflare/containers`): routes the site and
  `/telegram/webhook` to the container.
- **Cron Triggers** on the Worker call authenticated endpoints in the container:
  `*/30 * * * *` → `POST /tasks/parse`; notification runs at 19:00 and 07:00 Asia/Yerevan
  (`0 15 * * *` and `0 3 * * *` UTC). No in-process schedulers.
- **Database:** managed PostgreSQL reached directly with psycopg (PlanetScale Postgres billed via
  Cloudflare, or Neon). Container disk is wiped on restart — store nothing locally.
- **Domain:** `luyska.com` on Cloudflare Registrar (D-026; registered 2026-12-14, auto-renew,
  DNSSEC on): registrar and DNS in one account, no nameserver switch. Until the app sends mail,
  SPF `v=spf1 -all` and DMARC `p=reject` stop anyone sending as `@luyska.com`; LUY-055 changes
  them for the mail provider. `.am` is not sold there; `luyska.am` stays optional
  (a later redirect to `.com`, bought at an Armenian registrar).
- **Analytics:** Cloudflare Web Analytics (cookieless). Errors: Sentry free tier.
- **Logs:** the server writes one line per event to stdout (`LOG_LEVEL`, default INFO; D-028),
  CLI commands (migrations on deploy) to stderr; Workers Logs keeps container output 7 days and
  bills per line, so polling endpoints log at DEBUG. Gunicorn's access log stays off (client
  IPs, query strings); its error log must use the app's redacting formatter (LUY-065).
- Secrets via `wrangler secret put`, never in `wrangler.jsonc`.
- Rejected for now: Python Workers + D1 (Python 3.14 only, no psycopg/C extensions, 128 MB
  memory, raw SQL instead of SQLAlchemy).
- Estimated cost: ~$12–17/month.

## GitHub Actions budget (rule 11)
This repo is public (D-011), so its standard-runner minutes are free. The owner's private repos
share 2,000 free minutes per month, so keep CI lean anyway — and it may go private again.
- Workflow runs from outside contributors' PRs need manual approval (repo setting, D-012); never
  switch to `pull_request_target` to avoid that.
- Repo setting allows only `actions/checkout` and `astral-sh/setup-uv`, pinned to full SHAs. A
  new action must first be added to the allow-list
  (`gh api -X PUT repos/cholakhyanerik/luyska/actions/permissions/selected-actions`).
- One workflow, one job, `ubuntu-latest` only (Windows ×2, macOS ×10 minutes). No matrix,
  no scheduled runs.
- Triggers: `push` to `main` and `pull_request`, with `paths` filters (code, lockfile, the
  files tests read: CLAUDE.md, TASKS.md, CHANGELOG.md, README.md, `.env.example`, `.flaskenv`,
  `docs/brand/`, `.claude/`, workflows). Pushes that touch only `docs/` skip CI.
- `concurrency` with `cancel-in-progress`, `timeout-minutes: 5`, uv cache on.
- Run full checks locally before pushing (`/finish-task`); CI is a safety net, not the test loop.
- Actions pinned to commit SHAs (update via `/update-deps`).
