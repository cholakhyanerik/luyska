---
name: finish-task
description: Close a completed Luyska task — checks, review, TASKS.md, version bump, CHANGELOG, README, CLAUDE.md/rules, commit and push without asking, then clean up (rules 4–10, 17). Use right after a task's "Done when" criteria are met.
---

# Finish a task

Run every step; skip none. All docs in English (rule 7).

1. **Checks (rule 4).** `uv run ruff format .`, `uv run ruff check .`,
   `uv run python scripts/run_tests.py` (every test; its last line is the result).
   Changed models, migrations or SQL: run it on PostgreSQL too
   (`TEST_DATABASE_URL`, `.claude/rules/python.md` → Tests); CI runs SQLite only.
   Everything green. A failure is fixed now, not deferred.
2. **Review.** Spawn the `reviewer` agent on the change. Also spawn `security-auditor` if the
   change touches input, auth, the webhook, fetchers, secrets, CI or deployment, and
   `i18n-checker` if it touches user-facing text. Fix what they confirm, re-run step 1.
3. **TASKS.md (rules 5–6).** Delete the finished task(s). Add new tasks found during the work
   (take the Board's **Next free ID**, then increase it; small: ≤ half a day, with "Done when").
   Update the Board (**In progress**, **Next up**, **Next free ID**). The file must describe reality.
4. **Version (rule 7).** SemVer in `pyproject.toml`: bump PATCH for a task; bump MINOR (reset
   patch) when the last task of a milestone closes; 1.0.0 = milestone "1.0". Then `uv lock`.
5. **CHANGELOG.md.** New section at the top: `## [x.y.z] - YYYY-MM-DD` with `Added` /
   `Changed` / `Fixed` / `Security` / `Removed` bullets and the task IDs.
6. **README.md.** Update when features, setup or commands changed. Short lists only.
7. **CLAUDE.md and rules (rule 17).** Improve CLAUDE.md only for core rules or architecture.
   Feature details, gotchas and folder rules go to `.claude/rules/*.md` with `paths:`. No history
   in CLAUDE.md. `uv run pytest tests/test_repo_rules.py` guards the limits.
8. **Decisions (rule 12).** Append decisions you made to `docs/decisions.md`.
9. **Commit and push (rule 8) — without asking.**
   First `gh run list --workflow CI --limit 1`: a red last run is fixed in this push (CI runs
   Linux, local runs Windows).
   First delete scratch/temp files you created and check `git status --short` for anything
   unexpected (junk must never be staged). Then `git add -A` → `git commit` with message
   `type(scope): summary (LUY-xxx)` and the trailer `Co-Authored-By: Claude <noreply@anthropic.com>`
   (use the model name from the session's attribution reminder when given) → `git push`.
   The PreToolUse hook scans for secrets; never bypass it. One push per task keeps CI minutes
   low (rule 11).
10. **Clean up (rule 10).** After the push: `uv run python scripts/clean.py` (caches), then
    `git status` must be clean.
11. **Report** to the user in 3–5 lines: task, version, what changed, what is next.
