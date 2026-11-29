"""Shared pytest hygiene fixtures (`tests/conftest.py`).

Resets module-level mutable caches between tests so test ordering never leaks state
across files while keeping `@lru_cache` on deterministic PBKDF2 hashing fast.
"""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _reset_transient_module_caches():
    yield
    try:
        from app.ai import llm_router

        llm_router._UNHEALTHY_MODEL_UNTIL.clear()
    except Exception:
        pass
    try:
        from app import auth

        auth._SESSION_CACHE.clear()
    except Exception:
        pass
