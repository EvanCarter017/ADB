"""Backward-compatible wrapper delegating to Dual-Protocol `LLMRouter` (`app/ai/llm_router.py`)."""
from __future__ import annotations

from .llm_router import LLMRouter, mask_api_key


class GeminiClient(LLMRouter):
    """Alias preserving legacy import paths while using the upgraded dual-protocol router."""


__all__ = ["GeminiClient", "LLMRouter", "mask_api_key"]
