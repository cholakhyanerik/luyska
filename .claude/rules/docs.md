---
paths:
  - "TASKS.md"
  - "CHANGELOG.md"
  - "README.md"
  - "CLAUDE.md"
  - "docs/**"
  - ".claude/**"
---

# Project documents

All repository docs are in English (rule 7). The owner's original spec (Russian PDF) stays in
`docs/` unchanged.

## TASKS.md (rules 5–6)
- Board at the top: **In progress**, **Next up** (3–5 IDs), **Owner** (tasks only the owner can do),
  **Next free ID**.
- Tasks grouped by milestone (= target version), then epic. Format, one task per item:
  `- **LUY-123** \`type\` \`size\` — Title` + an indented `Done when:` line (+ `Depends:`).
  Types: feature, chore, test, research, docs, security, ops. Sizes: XS ≤ 30 min, S ≤ 2 h,
  M ≤ half a day. Bigger → split.
- IDs are never reused; new tasks take the Board's **Next free ID**, which is then increased
  (a test checks it is above every ID in TASKS.md and CHANGELOG.md).
- Finished tasks are deleted (history lives in CHANGELOG and git). Bugs found while working are
  fixed in the same session, not filed.
- Tag `owner` = needs the owner in person (payments, personal accounts, speaking to people on the
  owner's behalf) — same scope as CLAUDE.md rule 12. Work around them (local config, test
  tokens) so they never block code. Every task, including `owner` ones, has a `Done when:` line
  (a test enforces it).

## Versioning and CHANGELOG (rule 7)
- SemVer. PATCH per finished task, MINOR when a milestone closes, `1.0.0` = milestone 1.0.
- Version source: `pyproject.toml` (code reads it via `importlib.metadata`).
- CHANGELOG follows Keep a Changelog 1.1: newest first, `## [x.y.z] - YYYY-MM-DD`, sections
  Added / Changed / Fixed / Security / Removed, task IDs in bullets.

## README
Short lists, no long paragraphs: what it is, features, quick start, commands, structure, links.

## CLAUDE.md (rule 17)
≤ 200 lines target, 400 hard limit (hook + test). Only the numbered rules, architecture and
pointers. Details → `.claude/rules/*.md` with mandatory `paths:`. No `@import`. No history.

## docs/decisions.md (rule 12)
One entry per autonomous decision: `D-NNN · date · decision · why · alternatives`.

## Writing files on Windows
Edit with the Edit tool, `sed` in Git Bash or Python with `newline="\n"` (else CRLF) — never
through PowerShell 5.1 `Set-Content` / `Out-File`, which add a UTF-8 BOM that breaks JSON and
TOML readers (details: `.claude/rules/python.md`).
