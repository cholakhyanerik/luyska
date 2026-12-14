---
name: update-deps
description: Update Luyska's toolchain and dependencies (uv, Python packages, GitHub Actions pins) and adapt the code to the new versions (rules 1–2). Use when the SessionStart report shows outdated packages or a newer uv, or when asked to update dependencies.
---

# Update dependencies

1. **uv.** It is installed with pip into the system Python:
   `"$(uv python find --system)" -m pip install --upgrade uv`
   (inside an activated venv, plain `python` is the venv's — use the system interpreter).
   Keep `uv_build` in `[build-system]` within the new uv's range.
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
   If `uv audit` is gone or broken, export the lock and audit that instead:
   `uv export --frozen --all-groups --no-emit-project --no-hashes --format requirements-txt
   | sed 's/ *;.*$//' > <scratchpad>/req.txt`, then
   `uvx pip-audit -r <scratchpad>/req.txt --no-deps --disable-pip` (the `sed` drops platform
   markers, so Linux-only packages such as gunicorn are checked on Windows too).
6. **GitHub Actions.** For each action in `.github/workflows/*.yml`:
   `gh api repos/<owner>/<repo>/releases/latest --jq .tag_name`, then
   `gh api repos/<owner>/<repo>/commits/<tag> --jq .sha`; update the pinned SHA and the
   `# vX.Y.Z` comment.
7. **Verify.** `uv run ruff check .`, `uv run pytest`. Fix every break (rule 4).
8. **Finish** with `/finish-task` (CHANGELOG `Changed` / `Security`, PATCH bump, commit
   `chore(deps): …`, push).
