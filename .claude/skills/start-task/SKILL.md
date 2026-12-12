---
name: start-task
description: Start a work session or the next task in Luyska — sync Python and dependencies first (rules 1–2), pick the task from TASKS.md, plan and implement it with tests. Use at the beginning of a session or when asked to "continue", "do the next task" or a task ID like LUY-012.
---

# Start a task

1. **Toolchain (rule 1).** Read the SessionStart report (`[luyska] …`). If the system Python
   minor differs from `.python-version`: update `.python-version`, `requires-python` in
   `pyproject.toml` and the CI workflow, then `uv sync`. If only the patch differs, `uv sync`
   rebuilds `.venv` (Windows lock workaround: `.claude/rules/python.md`).
2. **Dependencies (rule 2).** If the report lists outdated packages or a newer uv, run
   `/update-deps` first and commit that separately.
3. **Pick the task (rule 5).** Open `TASKS.md`. Take the task the user named, else the first ID in
   **Next up**. Skip tasks tagged `owner` (only the owner can do them: payments, personal
   accounts) — work around them with local or test config. Move the chosen ID to **In progress**.
4. **Understand.** Read the code and the `.claude/rules/*.md` files for the paths you will touch
   (they load automatically when you read matching files). Check `docs/decisions.md` for earlier
   decisions.
5. **Implement** in small steps with tests: new behaviour gets tests; every bug fix gets a
   regression test. Keep old behaviour working (rule 4). Write optimised code (rule 3).
6. **Bugs found on the way are fixed now (rule 6)**, in this session, not turned into tasks.
   New ideas or improvements go to `TASKS.md` as new small tasks.
7. **Unclear? Decide (rule 12).** Choose the most reasonable option, add one line to
   `docs/decisions.md` (date · decision · why) and continue. Do not ask the user.
8. When the task's "Done when" holds, run `/finish-task`.
