"""Authentication & Multi-Role M:N RBAC Middleware (`app/auth.py`).
Supports role-based access control:
- `ADMIN`: 投放主管（全盘数据总览、规则进化与系统货盘配置）
- `BUYER`: 一线投手（严格按有效排班隔离，跨人/跨站一律 HTTP 403 拦截）
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
from typing import Any

from fastapi import HTTPException, Request

from .config.dynamic_registry import DynamicRegistry
from .settings import AppSettings


def hash_password(password: str, salt: str = "pab_v3_salt") -> str:
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return f"pbkdf2${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    if not stored_hash or not stored_hash.startswith("pbkdf2$"):
        return hmac.compare_digest(password, stored_hash or "")
    parts = stored_hash.split("$", 2)
    if len(parts) != 3:
        return False
    expected = hash_password(password, parts[1])
    return hmac.compare_digest(expected, stored_hash)


class SessionManager:
    def __init__(self, settings: AppSettings):
        self.path = settings.sessions_path

    def _load(self) -> dict[str, str]:
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    out: dict[str, str] = {}
                    for k, v in data.items():
                        if isinstance(v, dict) and v.get("user_id"):
                            out[str(k)] = str(v["user_id"])
                        elif isinstance(v, str) and v.strip():
                            out[str(k)] = v.strip()
                    return out
            except (ValueError, OSError):
                pass
        return {}

    def _save(self, sessions: dict[str, str]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(sessions, ensure_ascii=False), encoding="utf-8")

    def create_session(self, user_id: str) -> str:
        sessions = self._load()
        token = secrets.token_urlsafe(28)
        sessions[token] = user_id
        self._save(sessions)
        return token

    def resolve_user_id(self, token: str | None) -> str | None:
        if not token:
            return None
        return self._load().get(token)

    def revoke_session(self, token: str | None) -> None:
        if not token:
            return
        sessions = self._load()
        if token in sessions:
            sessions.pop(token, None)
            self._save(sessions)


def extract_token(request: Request) -> str | None:
    auth = request.headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.cookies.get("pab_v3_session")


def get_current_user_context(request: Request, settings: AppSettings, con: sqlite3.Connection) -> dict[str, Any]:
    tok = extract_token(request)
    sm = SessionManager(settings)
    uid = sm.resolve_user_id(tok)
    if not uid:
        raise HTTPException(status_code=401, detail="401 未登录：请先登录广告投放工作台账号")

    row = con.execute("SELECT * FROM users_and_buyers WHERE user_id = ? AND is_active = 1", (uid,)).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="401 账号已停用或会话失效")

    reg = DynamicRegistry(con)
    role = row["role"].upper()
    allowed_sites = reg.get_user_active_site_ids(uid, role)
    onboarding_done = int(row["onboarding_done"] or 0) if "onboarding_done" in row.keys() else 0
    csv_cnt = con.execute(
        "SELECT COUNT(*) AS n FROM ad_insights_snapshots WHERE user_id_at_time = ?",
        (uid,),
    ).fetchone()["n"]

    return {
        "user_id": row["user_id"],
        "username": row["username"],
        "buyer_code": row["buyer_code"],
        "display_name": row["display_name"],
        "role": role,
        "weekly_explore_quota": int(row["weekly_explore_quota"] or 0),
        "weekly_explore_used": int(row["weekly_explore_used"] or 0),
        "onboarding_done": bool(onboarding_done),
        "has_csv_imports": int(csv_cnt or 0) > 0,
        "show_onboarding_banner": role == "BUYER" and (not onboarding_done or int(csv_cnt or 0) == 0),
        "allowed_site_ids": allowed_sites,
    }


def enforce_site_scope(user_ctx: dict[str, Any], site_id: str) -> None:
    if user_ctx["role"] == "ADMIN":
        return
    if site_id not in user_ctx["allowed_site_ids"]:
        raise HTTPException(
            status_code=403,
            detail=f"403 越权物理隔离拦截：当前账号 ({user_ctx['buyer_code']}) 未获授权访问站点 {site_id}",
        )


def enforce_user_scope(user_ctx: dict[str, Any], target_user_id: str) -> None:
    if user_ctx["role"] == "ADMIN":
        return
    if target_user_id != user_ctx["user_id"]:
        raise HTTPException(
            status_code=403,
            detail=f"403 跨投手越权拦截：当前账号 ({user_ctx['buyer_code']}) 仅可查看本人数据，禁止查看 {target_user_id}",
        )


def enforce_roles(user_ctx: dict[str, Any], *allowed_roles: str) -> None:
    if user_ctx["role"] not in {r.upper() for r in allowed_roles}:
        raise HTTPException(
            status_code=403,
            detail=f"403 角色权限拦截：此操作仅限 {' / '.join(allowed_roles)} 执行（当前角色: {user_ctx['role']}）",
        )
