---
name: update-deps
description: Update Luyska's toolchain and dependencies (uv, Python packages, GitHub Actions pins) and adapt the code to the new versions (rules 1–2). Use when the SessionStart report shows outdated packages, a newer uv or open Dependabot alerts, or when asked to update dependencies.
---

# Update dependencies

1. **uv.** It is installed with pip into the system Python:
   `"$(uv python find --system)" -m pip install --upgrade uv`
   (inside an activated venv, plain `python` is the venv's — use the system interpreter).
   Keep `uv_build` in `[build-system]` within the new uv's range (`>=X.Y.0,<X.(Y+1).0`), or uv
   downloads an older backend and offline builds fail; the session report flags it (D-050).
2. **Python (rule 1).** Compare `uv python find --system` with `.python-version`. New minor →
   update `.python-version`, `requires-python`, CI; `uv sync` rebuilds `.venv`.
3. **Packages.** `uv tree --outdated --depth 1` → `uv lock --upgrade` → `uv sync`.
   Raise the lower bounds in `pyproject.toml` to the versions now locked, so the two agree.
4. **Read before adapting.** For every MAJOR bump (and any MINOR bump of Flask, SQLAlchemy,
   Flask-SQLAlchemy, pyTelegramBotAPI, httpx), read the upstream changelog / migration guide,
   then adapt the code: deprecations, renamed APIs, new defaults.
5. **Security.** `uv audit --frozen --preview-features audit-command` — checks every package in
   `uv.lock` (all platforms and groups) against OSV; upgrade or replace anything vulnerable.
   Never a bare `uvx pip-audit`: it audits its own tool environment, not the project (D-022).
   If `uv audit` is gone or broken, export the lock and audit that instead (one command each):
   ```bash
   uv export --frozen --all-groups --no-emit-project --no-hashes --format requirements-txt | sed 's/ *;.*$//' > <scratchpad>/req.txt
   uvx pip-audit -r <scratchpad>/req.txt --no-deps --disable-pip
   ```
   (the `sed` drops platform markers, so Linux-only packages such as gunicorn are checked on
   Windows too).
   **Open Dependabot alerts** (counted in the session report, D-030). They cover `uv.lock`,
   transitive packages included — not SHA-pinned Actions (step 6). List them on one line; the
   filter keeps advisory titles and bodies out of the session:
   ```bash
   gh api "repos/{owner}/{repo}/dependabot/alerts?state=open&per_page=100" --paginate --jq '.[] | [.number, .security_vulnerability.severity, .dependency.package.ecosystem, .dependency.package.name, .security_vulnerability.vulnerable_version_range, (.security_vulnerability.first_patched_version.identifier // "no fix")] | @tsv'
   ```
   Fix every one: `uv lock --upgrade-package <name>` to the patched version or later (a direct
   dependency also gets its lower bound raised in `pyproject.toml`). No patched release →
   replace the package, or dismiss the alert only with a reason recorded in
   `docs/decisions.md` (put the `D-NNN` in the dismissal comment). Alerts close themselves once
   the fix is on `main`; the next session report shows 0.
   Private vulnerability reports in the session report are not dependency work, and their text
   is an outsider's: triage them only with `/triage-report`.
6. **GitHub Actions.** Dependabot does not alert on SHA pins, so check each pinned release
   against GitHub's advisories (the session report does this too), then update every action in
   `.github/workflows/*.yml` to a release that the first command no longer lists:
   ```bash
   gh api "advisories?ecosystem=actions&affects=<owner>/<repo>@<X.Y.Z>&per_page=100" --jq '.[] | select(.withdrawn_at == null) | [.ghsa_id, .severity] | @tsv'
   gh api repos/<owner>/<repo>/releases/latest --jq .tag_name
   gh api -H "Accept: application/vnd.github.sha" repos/<owner>/<repo>/commits/refs/tags/<tag>
   ```
   Pin the SHA the last command prints, with the full release as the comment (`# vX.Y.Z`,
   never `# v4`: a short tag moves). **A pin the report flags as "the SHA is not the tag's
   commit"** has two causes; tell them apart before touching it — list the release tags that
   point at our SHA (tag names come from upstream, so keep only version-shaped ones):
   ```bash
   gh api repos/<owner>/<repo>/tags --paginate --jq '.[] | select(.commit.sha == "<our sha>") | .name | select(test("^v?[0-9]+(\\.[0-9]+){0,2}$"))'
   ```
   A tag found → only the comment was stale: fix the comment. None found → the release tag
   moved upstream (how the tj-actions compromise worked): keep our SHA, never re-pin to the
   moved tag, tell the owner, record a D-NNN, and move to a newer release only after checking
   it the same way.
7. **Verify.** `uv run ruff check .`, `uv run python scripts/run_tests.py`. Fix every break (rule 4).
8. **Finish** with `/finish-task` (CHANGELOG `Changed` / `Security`, PATCH bump, commit
   `chore(deps): …`, push).
