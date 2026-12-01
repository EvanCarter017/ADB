#!/usr/bin/env python3
"""Ad Brain project-level Antigravity lifecycle guard hook.

Deterministic mechanical checks only (semantic principles live in `AGENTS.md`):
- PreToolUse:
    1) Hard-block file mutations targeting forbidden directories (`_legacy_v21`, `peptides-ad-brain`);
    2) Hard-block Ad Brain server start/restart commands bound to loopback (`127.0.0.1`/`localhost`/`::1`) or omitting `--host 0.0.0.0`.
- PostToolUse: Record files mutated in the current turn (per conversationId) into a temp state file.
- Stop: Validate ONLY files mutated in this turn:
    1) Python syntax check (`py_compile`) on edited `.py` files;
    2) JS syntax check (`node --check`) if `app/static/app.js` was edited;
    3) Frontend `?v=` cache-buster sync check if `app.js` or `styles.css` was edited without updating `index.html`;
    4) `?v=` parity check between `styles.css?v=X` and `app.js?v=Y` inside `index.html`.
"""

from __future__ import annotations

import json
import os
import pathlib
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any


REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
FORBIDDEN_PATH_TOKENS = ("/_legacy_v21/", "/peptides-ad-brain/")
FORBIDDEN_PATH_SUFFIXES = ("/_legacy_v21", "/peptides-ad-brain")
CODEX_NODE_FALLBACK = pathlib.Path(
    r"C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe"
)


def _norm_path(raw: str, base_cwd: str | None = None) -> str:
    txt = str(raw or "").strip()
    if not txt:
        return ""
    p = pathlib.Path(txt)
    if not p.is_absolute():
        root = pathlib.Path(base_cwd) if base_cwd else REPO_ROOT
        p = root / p
    try:
        resolved = p.resolve()
    except OSError:
        resolved = p
    return str(resolved).replace("\\", "/")


def _is_forbidden_path(norm_path: str) -> str | None:
    low = norm_path.lower().rstrip("/")
    for tok in FORBIDDEN_PATH_TOKENS:
        if tok in low:
            return tok.strip("/")
    for suf in FORBIDDEN_PATH_SUFFIXES:
        if low.endswith(suf):
            return suf.strip("/")
    return None


def _extract_target_paths(tool_name: str, args: dict[str, Any], hook_cwd: str | None) -> list[str]:
    if not isinstance(args, dict):
        return []
    # Skip dry-run validation calls on apply_edits
    if args.get("dryRun") is True:
        return []
    base_cwd = str(args.get("cwd") or hook_cwd or REPO_ROOT)
    paths: list[str] = []
    for key in ("Path", "TargetFile", "path", "file_path"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            paths.append(_norm_path(val, base_cwd))
    edits = args.get("edits")
    if isinstance(edits, str):
        try:
            edits = json.loads(edits)
        except ValueError:
            edits = []
    if isinstance(edits, list):
        for item in edits:
            if isinstance(item, dict):
                ep = item.get("path")
                if isinstance(ep, str) and ep.strip():
                    paths.append(_norm_path(ep, base_cwd))
    # Deduplicate preserving order
    out: list[str] = []
    seen: set[str] = set()
    for p in paths:
        if p and p not in seen:
            seen.add(p)
            out.append(p)
    return out


def _state_file(conversation_id: str) -> pathlib.Path:
    safe_id = re.sub(r"[^a-zA-Z0-9._-]+", "_", str(conversation_id or "default"))[:80]
    return pathlib.Path(tempfile.gettempdir()) / f"adbrain_hook_turn_{safe_id}.json"


def _to_repo_rel(norm_path: str) -> str | None:
    repo_norm = str(REPO_ROOT.resolve()).replace("\\", "/").rstrip("/")
    if norm_path.lower().startswith(repo_norm.lower() + "/"):
        return norm_path[len(repo_norm) + 1 :]
    return None


def _find_node() -> str | None:
    found = shutil.which("node")
    if found:
        return found
    if CODEX_NODE_FALLBACK.exists():
        return str(CODEX_NODE_FALLBACK)
    return None


_READONLY_INSPECT_HEADS = (
    "rg",
    "grep",
    "git",
    "findstr",
    "select-string",
    "get-ciminstance",
    "get-process",
    "get-wmiobject",
    "where-object",
    "echo",
    "write-host",
    "pytest",
)
_LOOPBACK_HOST_SET = {"127.0.0.1", "localhost", "::1", "[::1]"}


def _extract_shell_commands(tool_name: str, args: dict[str, Any]) -> list[str]:
    if not isinstance(args, dict):
        return []
    cmds: list[str] = []
    if tool_name == "run_command":
        cl = args.get("CommandLine")
        if isinstance(cl, str) and cl.strip():
            cmds.append(cl)
    elif tool_name == "mcp_agy-fast_fast_run_checks":
        items = args.get("commands")
        if isinstance(items, list):
            for it in items:
                if isinstance(it, dict) and isinstance(it.get("command"), str) and it["command"].strip():
                    cmds.append(it["command"])
    elif tool_name == "call_mcp_tool" and str(args.get("ToolName") or "") == "run_checks":
        inner = args.get("Arguments")
        if isinstance(inner, dict) and isinstance(inner.get("commands"), list):
            for it in inner["commands"]:
                if isinstance(it, dict) and isinstance(it.get("command"), str) and it["command"].strip():
                    cmds.append(it["command"])
    elif tool_name == "mcp_agy-fast_fast_apply_edits":
        v = args.get("verify")
        if isinstance(v, str) and v.strip():
            cmds.append(v)
    return cmds


def _check_server_bind_command(cmd: str) -> str | None:
    """Return a Chinese deny reason if `cmd` starts/restarts the server on loopback or without `--host 0.0.0.0`."""
    if not cmd or not cmd.strip():
        return None
    # Collapse PowerShell `-ArgumentList "-m","uvicorn","app.main:app",...` arrays into space-separated tokens
    norm = re.sub(r"""["']\s*,\s*["']""", " ", cmd)
    segments = [s.strip() for s in re.split(r"(?:\r?\n|&&|\|\||;)", norm) if s.strip()]

    for seg in segments:
        first_tok = seg.lstrip("(& \t\"'").split(None, 1)[0].lower() if seg.lstrip("(& \t\"'") else ""
        if first_tok in _READONLY_INSPECT_HEADS:
            continue

        # 1) Block setting ADBRAIN_HOST to a loopback address
        m_env = re.search(
            r"""(?i)(?:\$env:|\bset\s+|\bexport\s+|(?:^|\s))ADBRAIN_HOST\s*=\s*["']?(127\.0\.0\.1|localhost|::1|\[::1\])["']?(?:$|\s)""",
            seg,
        )
        if m_env:
            return (
                f"[Ad Brain Guard] 拦截将 `ADBRAIN_HOST` 设为环回地址 `{m_env.group(1)}`。"
                "根据项目 AGENTS.md 服务监听红线，后端服务必须监听 `0.0.0.0` 供本机与局域网协同访问。"
            )

        # 2) Block `uvicorn.run(...)` bound to loopback or omitting `host=`
        has_uvicorn_run = False
        for m_run in re.finditer(r"""(?i)\buvicorn\.run\s*\(([^)]*)\)""", seg):
            has_uvicorn_run = True
            call_args = m_run.group(1)
            m_host_kw = re.search(r"""(?i)\bhost\s*=\s*["']([^"']+)["']""", call_args)
            if m_host_kw:
                bound = m_host_kw.group(1).strip().lower()
                if bound != "0.0.0.0":
                    return (
                        f"[Ad Brain Guard] 拦截 `uvicorn.run(..., host={m_host_kw.group(1)!r})` 监听非 `0.0.0.0` 地址。"
                        "请改为 `host='0.0.0.0'`（或使用 `settings.host`）。"
                    )
            elif not re.search(r"""(?i)\bhost\s*=\s*[\w.]+\.host\b""", call_args):
                return (
                    "[Ad Brain Guard] 拦截省略 `host=` 的 `uvicorn.run(...)`（uvicorn 默认监听环回地址 `127.0.0.1`）。"
                    "必须显式传入 `host='0.0.0.0'`。"
                )
        if has_uvicorn_run:
            continue

        # 3) Block CLI `uvicorn` / `python -m uvicorn` server launches without `--host 0.0.0.0`
        has_uvicorn_cli = bool(re.search(r"""(?i)(?:^|[\s"'&(|])(?:-m\s+uvicorn|uvicorn(?:\.exe)?)(?!\.)(?=\s|$)""", seg))
        has_asgi_target = bool(re.search(r"""(?i)(?:^|[\s"'(=])[a-z_][a-z0-9_.]*:[a-z_][a-z0-9_]*\b""", seg))
        is_help_or_ver = bool(re.search(r"""(?i)(?:^|\s)(?:-h|--help|--version)(?:$|\s)""", seg))
        if has_uvicorn_cli and has_asgi_target and not is_help_or_ver:
            m_host = re.search(r"""(?i)--host(?:=|\s+)["']?([^\s"'`,;)|&]+)["']?""", seg)
            if not m_host:
                return (
                    "[Ad Brain Guard] 拦截未显式指定 `--host 0.0.0.0` 的 uvicorn 启动命令（uvicorn 默认绑定环回地址 `127.0.0.1`，会导致局域网不可访问）。"
                    "请显式加上 `--host 0.0.0.0` 后重试。"
                )
            bound = m_host.group(1).strip().lower()
            if bound != "0.0.0.0":
                kind = "环回地址" if bound in _LOOPBACK_HOST_SET else "非全网卡地址"
                return (
                    f"[Ad Brain Guard] 拦截将服务绑定到{kind} `--host {m_host.group(1)}`。"
                    "根据项目 AGENTS.md 硬性红线，每次更新或重启服务必须显式监听 `--host 0.0.0.0`。"
                )
    return None


def _handle_pre_tool_use(payload: dict[str, Any]) -> dict[str, Any]:
    tc = payload.get("toolCall") or {}
    tool_name = str(tc.get("name") or "")
    args = tc.get("args") or {}
    paths = _extract_target_paths(tool_name, args, payload.get("cwd"))
    for p in paths:
        hit = _is_forbidden_path(p)
        if hit:
            return {
                "decision": "deny",
                "reason": (
                    f"[Ad Brain Guard] 拦截禁止写入目录 `{hit}`（目标路径：{p}）。"
                    "根据项目 AGENTS.md 红线，严禁修改 `_legacy_v21` 或 `peptides-ad-brain`，仅允许修改 `D:\\Ad Brain` 主仓文件。"
                ),
            }
    for cmd in _extract_shell_commands(tool_name, args):
        deny_reason = _check_server_bind_command(cmd)
        if deny_reason:
            return {"decision": "deny", "reason": deny_reason}
    return {"decision": "allow"}


def _handle_post_tool_use(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("error"):
        return {}
    tc = payload.get("toolCall") or {}
    tool_name = str(tc.get("name") or "")
    args = tc.get("args") or {}
    paths = _extract_target_paths(tool_name, args, payload.get("cwd"))
    rels = [r for r in (_to_repo_rel(p) for p in paths) if r]
    if not rels:
        return {}
    sf = _state_file(str(payload.get("conversationId") or "default"))
    cur: list[str] = []
    if sf.exists():
        try:
            data = json.loads(sf.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("edited"), list):
                cur = [str(x) for x in data["edited"]]
        except Exception:
            cur = []
    for r in rels:
        if r not in cur:
            cur.append(r)
    try:
        sf.write_text(json.dumps({"edited": cur}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return {}


def _handle_stop(payload: dict[str, Any]) -> dict[str, Any]:
    sf = _state_file(str(payload.get("conversationId") or "default"))
    term_reason = str(payload.get("terminationReason") or "")
    continuation_active = bool(payload.get("continuationActive"))

    edited: list[str] = []
    if sf.exists():
        try:
            data = json.loads(sf.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("edited"), list):
                edited = [str(x) for x in data["edited"]]
        except Exception:
            edited = []
        # Always consume state file so pure Q&A / next turns never carry stale files or loop forever
        try:
            sf.unlink(missing_ok=True)
        except OSError:
            pass

    if term_reason != "NO_TOOL_CALL" or not edited:
        return {}

    edited_set = {x.replace("\\", "/") for x in edited}
    issues: list[str] = []

    # 1) Python syntax gate for all edited `.py` files
    for rel in sorted(edited_set):
        if rel.endswith(".py"):
            full = REPO_ROOT / rel
            if full.exists():
                try:
                    py_compile.compile(str(full), doraise=True)
                except py_compile.PyCompileError as exc:
                    issues.append(f"- Python 语法错误 `{rel}`：{exc.msg}")

    # 2) JS syntax gate if `app/static/app.js` was edited
    if "app/static/app.js" in edited_set:
        js_full = REPO_ROOT / "app/static/app.js"
        node_bin = _find_node()
        if js_full.exists() and node_bin:
            proc = subprocess.run(
                [node_bin, "--check", str(js_full)],
                capture_output=True,
                text=True,
                timeout=8,
            )
            if proc.returncode != 0:
                err_txt = (proc.stderr or proc.stdout or "syntax error").strip()[:500]
                issues.append(f"- JS 语法错误 `app/static/app.js`：\n{err_txt}")

    # 3) Frontend static asset `?v=` cache-buster sync check (once per turn)
    touched_static = bool(edited_set & {"app/static/app.js", "app/static/styles.css"})
    if touched_static and "app/static/index.html" not in edited_set and not continuation_active:
        issues.append(
            "- 前端版本一致守卫：本轮修改了 `app/static/app.js` 或 `app/static/styles.css`，"
            "但未同步递增 `app/static/index.html` 中的 `?v=` 缓存版本号，容易造成新旧前端版本混用差异。请同步递增后再交付。"
        )

    # 4) Verify `styles.css?v=X` and `app.js?v=Y` share identical version in `index.html`
    if "app/static/index.html" in edited_set:
        idx_full = REPO_ROOT / "app/static/index.html"
        if idx_full.exists():
            html = idx_full.read_text(encoding="utf-8", errors="ignore")
            m_css = re.search(r'styles\.css\?v=(\d+)', html)
            m_js = re.search(r'app\.js\?v=(\d+)', html)
            if m_css and m_js and m_css.group(1) != m_js.group(1):
                issues.append(
                    f"- 前端版本不一致：`app/static/index.html` 中 `styles.css?v={m_css.group(1)}` "
                    f"与 `app.js?v={m_js.group(1)}` 版本号不一致，请对齐。"
                )

    if issues:
        return {
            "decision": "continue",
            "reason": "[Ad Brain Stop Guard] 交付前机械核检发现以下问题，请修复后再完成回复：\n" + "\n".join(issues),
        }
    return {}


def main() -> None:
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    except Exception:
        raw = ""
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}

    event = str(payload.get("hookEventName") or "")
    try:
        if event == "PreToolUse":
            result = _handle_pre_tool_use(payload)
        elif event == "PostToolUse":
            result = _handle_post_tool_use(payload)
        elif event == "Stop":
            result = _handle_stop(payload)
        else:
            result = {}
    except Exception:
        # Fail-open safely so a hook exception never bricks the session
        result = {"decision": "allow"} if event == "PreToolUse" else {}

    out_bytes = json.dumps(result, ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(out_bytes)
    sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
