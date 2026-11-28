"""Regression tests enforcing 0.0.0.0 non-loopback server bind policy across settings, scripts, docs, and PreToolUse hook."""
from __future__ import annotations

import importlib.util
import pathlib

import pytest

from app.settings import DEFAULT_SERVER_BIND_HOST, load_settings, normalize_server_bind_host

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load_guard_module():
    guard_path = REPO_ROOT / ".agents" / "hooks" / "adbrain_guard.py"
    spec = importlib.util.spec_from_file_location("adbrain_guard_under_test", guard_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_settings_enforces_0000_even_if_loopback_env(monkeypatch, tmp_path):
    assert DEFAULT_SERVER_BIND_HOST == "0.0.0.0"
    for bad in ("", "   ", "127.0.0.1", "localhost", "LOCALHOST", "::1", "[::1]"):
        assert normalize_server_bind_host(bad) == "0.0.0.0"
        monkeypatch.setenv("ADBRAIN_HOST", bad)
        s = load_settings(tmp_path)
        assert s.host == "0.0.0.0"

    monkeypatch.delenv("ADBRAIN_HOST", raising=False)
    assert load_settings(tmp_path).host == "0.0.0.0"


def test_repo_scripts_and_docs_use_0000():
    assert "--host 0.0.0.0" in (REPO_ROOT / "start_brain_v3.bat").read_text(encoding="utf-8")
    assert "--host 0.0.0.0" in (REPO_ROOT / "start_dev_8891.bat").read_text(encoding="utf-8")
    assert "ADBRAIN_HOST=0.0.0.0" in (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "--host 0.0.0.0" in readme
    assert "--host 127.0.0.1" not in readme
    agents_md = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "0.0.0.0" in agents_md


@pytest.mark.parametrize(
    "cmd",
    [
        r'".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8890',
        r"uvicorn app.main:app --host=localhost --port 8890",
        r'uvicorn app.main:app --host "::1" --port 8890',
        r'".venv\Scripts\python.exe" -m uvicorn app.main:app --port 8890',
        r'Start-Process "D:\Ad Brain\.venv\Scripts\python.exe" -ArgumentList "-m","uvicorn","app.main:app","--port","8890"',
        r'Start-Process "D:\Ad Brain\.venv\Scripts\python.exe" -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 8890"',
        """python -c "import uvicorn; uvicorn.run('app.main:app', port=8890)" """,
        """python -c "import uvicorn; uvicorn.run('app.main:app', host='127.0.0.1', port=8890)" """,
        r'$env:ADBRAIN_HOST="127.0.0.1"; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8890',
    ],
)
def test_pre_tool_use_blocks_loopback_or_missing_host(cmd):
    guard = _load_guard_module()
    res = guard._handle_pre_tool_use(
        {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}, "cwd": str(REPO_ROOT)}
    )
    assert res["decision"] == "deny", f"Expected deny for: {cmd}"


@pytest.mark.parametrize(
    "cmd",
    [
        r'".venv\Scripts\python.exe" -m uvicorn app.main:app --host 0.0.0.0 --port 8890',
        r'Start-Process "D:\Ad Brain\.venv\Scripts\python.exe" -ArgumentList "-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8890"',
        r'Start-Process "D:\Ad Brain\.venv\Scripts\python.exe" -ArgumentList "-m uvicorn app.main:app --host 0.0.0.0 --port 8890"',
        r"uvicorn --host=0.0.0.0 --port 8890 app.main:app",
        """python -c "import uvicorn; uvicorn.run('app.main:app', host='0.0.0.0', port=8890)" """,
        r"curl.exe -sS http://127.0.0.1:8890/api/health",
        r"Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'uvicorn' }",
        r"uvicorn --version",
        r"pytest tests/test_server_bind_guard.py -v",
    ],
)
def test_pre_tool_use_allows_0000_and_non_server_commands(cmd):
    guard = _load_guard_module()
    res = guard._handle_pre_tool_use(
        {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}, "cwd": str(REPO_ROOT)}
    )
    assert res["decision"] == "allow", f"Unexpected deny for: {cmd} -> {res}"


def test_pre_tool_use_also_checks_run_checks_batch_and_subprocess_cli():
    import json
    import subprocess
    import sys

    guard = _load_guard_module()
    res = guard._handle_pre_tool_use(
        {
            "toolCall": {
                "name": "mcp_agy-fast_fast_run_checks",
                "args": {"commands": [{"name": "srv", "command": "uvicorn app.main:app --host 127.0.0.1 --port 8890"}]},
            },
            "cwd": str(REPO_ROOT),
        }
    )
    assert res["decision"] == "deny"

    # End-to-end hook stdin/stdout JSON check
    payload = {
        "hookEventName": "PreToolUse",
        "cwd": str(REPO_ROOT),
        "toolCall": {
            "name": "run_command",
            "args": {"CommandLine": "uvicorn app.main:app --port 8890"},
        },
    }
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / ".agents" / "hooks" / "adbrain_guard.py")],
        input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        capture_output=True,
        timeout=8,
    )
    assert proc.returncode == 0
    out = json.loads(proc.stdout.decode("utf-8"))
    assert out["decision"] == "deny"
    assert "0.0.0.0" in out["reason"]
