"""Tests for the checks used by Claude Code hooks (.claude/hooks)."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / ".claude" / "hooks"


def load(name: str):
    sys.path.insert(0, str(HOOKS))
    spec = importlib.util.spec_from_file_location(name, HOOKS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checks = load("_checks")
pre_bash = load("pre_bash")

# Fake secrets are assembled at runtime so this file never contains one literally.
FAKE_TG = "123456789" + ":" + "A" * 35
FAKE_KEY_HEADER = "-----BEGIN " + "RSA PRIVATE KEY-----"
FAKE_GH = "ghp" + "_" + "a" * 36
FAKE_PASS = "s3cr3t" + "Value"
FAKE_VALUE = "9f8e7d6c" + "5b4a3f2e1d0c"
FAKE_DB_URL = "postgresql://app:" + FAKE_PASS + "@db.example.com/luyska"


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        (f'TOKEN = "{FAKE_TG}"', "Telegram bot token"),
        (FAKE_KEY_HEADER, "private key"),
        (f"export GH={FAKE_GH}", "GitHub token"),
        (f"DATABASE_URL={FAKE_DB_URL}", "database URL"),
        (f'api_key = "{FAKE_VALUE}"', "hard-coded credential"),
        (f"TELEGRAM_WEBHOOK_SECRET={FAKE_VALUE}", "secret in env assignment"),
    ],
)
def test_scan_text_finds_secrets(text: str, kind: str) -> None:
    hits = checks.scan_text(text)
    assert hits and hits[0][1].startswith(kind)


@pytest.mark.parametrize(
    "text",
    [
        (ROOT / ".env.example").read_text(encoding="utf-8"),
        "DATABASE_URL=postgresql://user:password@localhost/luyska",
        "SECRET_KEY=change-me",
        "token = request.headers.get('X-Token')",
    ],
)
def test_scan_text_ignores_placeholders(text: str) -> None:
    assert checks.scan_text(text) == []


@pytest.mark.parametrize(
    ("name", "forbidden"),
    [
        (".env", True),
        ("config/.env.production", True),
        (".env.example", False),
        ("deploy/key.pem", True),
        ("credentials.json", True),
        (".claude/settings.local.json", True),
        (".claude/settings.json", False),
        ("deploy/worker/.dev.vars", True),
        ("src/luyska/keyboard.py", False),
    ],
)
def test_forbidden_name(name: str, forbidden: bool) -> None:
    assert checks.forbidden_name(name) is forbidden


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        ('---\npaths:\n  - "src/**/*.py"\n---\n# x\n', True),
        ('---\npaths: "src/**/*.py"\n---\n', True),
        ("---\npaths:\n---\n", False),
        ("---\ndescription: x\n---\n", False),
        ("# no frontmatter\npaths: x\n", False),
    ],
)
def test_has_paths_frontmatter(text: str, ok: bool) -> None:
    assert checks.has_paths_frontmatter(text) is ok


@pytest.mark.parametrize(
    ("command", "blocked"),
    [
        ("git push --force origin main", True),
        ("git push -f", True),
        ("git push origin +main", True),
        ("cd repo && git push --force", True),
        ("git push --force-with-lease origin feature", False),
        ("git push --force-with-lease --force-if-includes origin feature", False),
        ("git push origin main", False),
        ("git status && git push", False),
        ('echo "git push --force"', False),
    ],
)
def test_force_push_detection(command: str, blocked: bool) -> None:
    assert bool(pre_bash.FORCE_PUSH.search(command)) is blocked


@pytest.mark.parametrize(
    ("command", "is_commit"),
    [
        ("git commit -m x", True),
        ("git add -A && git commit -m 'feat: x'", True),
        ("git -C repo commit -am x", True),
        ('echo "remember to git commit"', False),
        ("git log --grep commit", False),
        ("git status", False),
    ],
)
def test_commit_detection(command: str, is_commit: bool) -> None:
    assert bool(pre_bash.COMMIT.search(command)) is is_commit


def test_scan_text_allows_env_placeholders() -> None:
    assert checks.scan_text("SECRET_KEY=change-me-to-a-long-random-string") == []
    assert checks.scan_text("TELEGRAM_BOT_TOKEN=") == []


def test_pre_bash_ignores_non_git_commands() -> None:
    result = subprocess.run(
        [sys.executable, str(HOOKS / "pre_bash.py")],
        input=json.dumps({"tool_input": {"command": "ls -la"}}),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0


def test_scan_pending_in_temp_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            cwd=tmp_path,
            check=True,
            capture_output=True,
        )

    git("init", "-q")
    (tmp_path / "server.pem").write_text("x", encoding="utf-8")
    git("add", "server.pem")
    git("commit", "-q", "-m", "init")
    monkeypatch.setattr(pre_bash, "ROOT", tmp_path)

    git("rm", "-q", "--cached", "server.pem")  # un-tracking a secret must stay possible
    (tmp_path / "server.pem").unlink()
    assert pre_bash.scan_pending() == []

    (tmp_path / "ключ.pem").write_text("x", encoding="utf-8")  # non-ASCII name
    (tmp_path / "app.py").write_text(f'TOKEN = "{FAKE_TG}"\n', encoding="utf-8")
    findings = pre_bash.scan_pending()
    assert any(f.startswith("ключ.pem") for f in findings)
    assert any(f.startswith("app.py:1") for f in findings)


def test_scan_pending_skips_only_pattern_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression: the whole hooks folder used to be skipped, so a token in a hook passed."""
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True, capture_output=True)
    hooks = tmp_path / ".claude" / "hooks"
    hooks.mkdir(parents=True)
    (hooks / "_checks.py").write_text(f'EXAMPLE = "{FAKE_TG}"\n', encoding="utf-8")
    (hooks / "notify.py").write_text(f'TOKEN = "{FAKE_TG}"\n', encoding="utf-8")
    monkeypatch.setattr(pre_bash, "ROOT", tmp_path)

    findings = pre_bash.scan_pending()
    assert any(f.startswith(".claude/hooks/notify.py:1") for f in findings)
    assert not any(f.startswith(".claude/hooks/_checks.py") for f in findings)
