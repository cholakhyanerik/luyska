"""Bot profile script (LUY-115): texts in hy/ru/en, Bot API calls, the token never shown."""

import importlib.util
import json
import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "set_bot_profile", ROOT / "scripts/set_bot_profile.py"
)
assert spec and spec.loader
profile = importlib.util.module_from_spec(spec)
sys.modules["set_bot_profile"] = profile
spec.loader.exec_module(profile)

FAKE_TOKEN = "123456789" + ":" + "B" * 35  # assembled at runtime (see tests/test_hooks.py)


def recording_transport(calls: list[httpx.Request], *, ok: bool = True) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        body = {"ok": True, "result": True} if ok else {"ok": False, "description": "Bad Request"}
        return httpx.Response(200 if ok else 400, json=body)

    return httpx.MockTransport(handler)


def test_texts_fit_the_bot_api_limits() -> None:
    for texts in profile.PROFILE.values():
        assert 0 < len(texts["short_description"]) <= profile.SHORT_MAX
        assert 0 < len(texts["description"]) <= profile.DESCRIPTION_MAX


def test_armenian_is_the_default_and_every_language_has_every_text() -> None:
    assert set(profile.PROFILE) == {"", "ru", "en"}
    fields = {field for _, field in profile.METHODS}
    assert all(set(texts) == fields for texts in profile.PROFILE.values())
    armenian = profile.PROFILE[""]
    assert all(text.endswith("։") for text in armenian.values())  # Armenian full stop
    assert "Լույս կա՞" in armenian["description"]  # «՞» on the stressed vowel, never «?»


def test_profile_is_sent_for_every_language(capsys: pytest.CaptureFixture[str]) -> None:
    calls: list[httpx.Request] = []
    code = profile.main(
        [], environ={"TELEGRAM_BOT_TOKEN": FAKE_TOKEN}, transport=recording_transport(calls)
    )
    assert code == 0
    sent = {(r.url.path.rsplit("/", 1)[1], json.loads(r.content)["language_code"]) for r in calls}
    assert sent == {
        (method, language) for language in ("", "ru", "en") for method, _ in profile.METHODS
    }
    out = capsys.readouterr()
    assert FAKE_TOKEN not in out.out + out.err


def test_refusal_names_the_method_but_not_the_token(capsys: pytest.CaptureFixture[str]) -> None:
    calls: list[httpx.Request] = []
    code = profile.main(
        [],
        environ={"TELEGRAM_BOT_TOKEN": FAKE_TOKEN},
        transport=recording_transport(calls, ok=False),
    )
    assert code == 1
    err = capsys.readouterr().err
    assert "setMyShortDescription [default]: Bad Request" in err
    assert FAKE_TOKEN not in err


def test_network_errors_never_show_the_url(capsys: pytest.CaptureFixture[str]) -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {request.url}", request=request)

    code = profile.main(
        [], environ={"TELEGRAM_BOT_TOKEN": FAKE_TOKEN}, transport=httpx.MockTransport(fail)
    )
    assert code == 1
    err = capsys.readouterr().err
    assert "ConnectError" in err
    assert FAKE_TOKEN not in err


def test_dry_run_calls_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    calls: list[httpx.Request] = []
    assert profile.main(["--dry-run"], environ={}, transport=recording_transport(calls)) == 0
    assert calls == []
    assert "Լույս կա՞" in capsys.readouterr().out


def test_missing_token_is_reported(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(profile, "ROOT", tmp_path)  # no .env there
    with pytest.raises(profile.ProfileError, match="not set"):
        profile.bot_token({})
