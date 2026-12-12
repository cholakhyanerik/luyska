---
paths:
  - "src/**"
  - ".github/**"
  - "deploy/**"
  - ".env.example"
  - ".claude/hooks/**"
---

# Security rules (rule 9)

- **Secrets** only in environment variables locally (`.env`, git-ignored) and Cloudflare
  secrets in production. The PreToolUse hook blocks commits containing tokens, keys, DSNs with
  passwords or secret files — never bypass it, never use `--no-verify`.
- **SQL:** ORM or `text()` with bound parameters only. No string-built SQL.
- **Templates:** Jinja autoescape stays on; no `|safe` / `Markup` on user data.
- **Forms:** CSRF tokens on every state-changing request; cookies `Secure`, `HttpOnly`,
  `SameSite=Lax`.
- **Auth:** Telegram Login Widget — verify the HMAC-SHA256 hash and `auth_date` freshness.
  Magic links — signed (itsdangerous), ≤ 15 min, single use. Users touch only their own data.
- **Webhook and cron endpoints** require a secret header compared with `hmac.compare_digest`.
- **Abuse:** rate-limit login, `/check` and "no power" reports; a report shows on the map only
  after 3+ reports from one street; 1 report per account per hour.
- **SSRF:** fetchers request only allow-listed hosts, with timeouts and response size limits.
- **Headers:** CSP (no inline JS), HSTS, `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: strict-origin-when-cross-origin`, `frame-ancestors 'none'`.
- **Personal data (RA law on personal data protection):** collect the minimum (no apartment,
  no phone), get consent at subscription, publish a privacy policy, support account deletion,
  keep personal data out of logs and Sentry.
- **Supply chain:** `uvx pip-audit` during `/update-deps`; GitHub Actions pinned to commit SHAs,
  `permissions: contents: read`, never `pull_request_target` with PR code checkout.
- Run the `security-auditor` agent for changes in these areas.
