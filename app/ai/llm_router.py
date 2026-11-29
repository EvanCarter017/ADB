"""Dual-Protocol Hot-Configurable LLM Router & Local Privacy Scrubber (`app/ai/llm_router.py`).
Implements V3.1 Module 9:
- Supports both `gemini_native` (Google Gemini REST/SDK) and `openai_compatible` (`/chat/completions` Bearer endpoints).
- First-class support for OpenAI next-gen multimodal reasoning models (`gpt-6.2-astra`, `gpt-6*`, `gpt-5*`, `o3`/`o4`):
  * Task-adaptive `reasoning_effort` (`low` for fast gate/tagging, `medium` for multimodal creative vision, `high`/`xhigh` for deep multi-table review & rule evolution).
  * Automatic `temperature` guard: next-gen OpenAI reasoning models strictly require default `temperature=1` (rejecting custom temperatures like `0.25` with HTTP 400), whereas non-reasoning models & Gemini apply user-configured `temperature`.
  * High-resolution vision tiling (`detail="high"`) for reading peptide vial labels, mg specs, and COA purity badges.
- External LLMs are strictly stateless calculators; persistent memory lives 100% in local SQLite (`memory_vault.py`).
- Automatic local PII scrubber strips customer names, emails, and phones BEFORE any payload leaves the local machine.
"""
from __future__ import annotations

import asyncio
import base64
import io
import json
import re
import threading
import time
import weakref
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

try:
    import h2 as _h2_mod  # noqa: F401
    _HTTP2_AVAILABLE = True
except ImportError:
    _HTTP2_AVAILABLE = False

from ..settings import AppSettings

PII_KEYS = {"customer_name", "customer_email", "customer_phone", "email", "phone", "full_name"}
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d[\d\-\s().]{8,}\d)")
VALID_REASONING_EFFORTS = ("low", "medium", "high", "xhigh")

# Short-lived in-process cooldown for stalled primary models (avoids repeated 20-60s timeout waits)
_UNHEALTHY_MODEL_UNTIL: dict[str, float] = {}
_TRANSIENT_MODEL_COOLDOWN_SEC = 180.0

# Persistent HTTP/2 keep-alive pools for LLM gateways (eliminates repeated 3-RTT TLS handshakes per AI turn)
_ORIG_HTTPX_POST = httpx.post
_ORIG_HTTPX_STREAM = httpx.stream
_LLM_SYNC_LOCK = threading.Lock()
_LLM_SYNC_CLIENT: httpx.Client | None = None
_LLM_ASYNC_POOLS: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def _get_llm_sync_client() -> httpx.Client:
    global _LLM_SYNC_CLIENT
    with _LLM_SYNC_LOCK:
        if _LLM_SYNC_CLIENT is None or _LLM_SYNC_CLIENT.is_closed:
            _LLM_SYNC_CLIENT = httpx.Client(
                http2=_HTTP2_AVAILABLE,
                follow_redirects=True,
                limits=httpx.Limits(max_connections=24, max_keepalive_connections=16, keepalive_expiry=120.0),
            )
        return _LLM_SYNC_CLIENT


def _get_llm_async_client() -> httpx.AsyncClient:
    loop = asyncio.get_running_loop()
    cli = _LLM_ASYNC_POOLS.get(loop)
    if cli is None or cli.is_closed:
        cli = httpx.AsyncClient(
            http2=_HTTP2_AVAILABLE,
            follow_redirects=True,
            limits=httpx.Limits(max_connections=24, max_keepalive_connections=16, keepalive_expiry=120.0),
        )
        _LLM_ASYNC_POOLS[loop] = cli
    return cli


def _llm_post(url: str, *, headers: dict[str, str], json: dict[str, Any], timeout: float) -> httpx.Response:
    if httpx.post is not _ORIG_HTTPX_POST:
        return httpx.post(url, headers=headers, json=json, timeout=timeout)
    return _get_llm_sync_client().post(url, headers=headers, json=json, timeout=timeout)


def _llm_stream(
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    json: dict[str, Any],
    timeout: float,
    params: dict[str, str] | None = None,
):
    if httpx.stream is not _ORIG_HTTPX_STREAM:
        return httpx.stream(method, url, headers=headers, params=params, json=json, timeout=timeout)
    return _get_llm_sync_client().stream(method, url, headers=headers, params=params, json=json, timeout=timeout)


def is_openai_reasoning_model(model_name: str) -> bool:
    m = (model_name or "").strip().lower()
    return m.startswith(("gpt-6", "gpt-5", "o1", "o3", "o4"))


def is_gemini_thinking_model(model_name: str) -> bool:
    m = (model_name or "").strip().lower()
    if m.startswith("models/"):
        m = m[7:]
    if "lite" in m and ("2.5" not in m and "4-" not in m):
        return False
    return any(tok in m for tok in ("gemini-4", "gemini-3", "gemini-2.5", "pro-latest", "flash-latest"))


def _clean_gemini_model_name(model_name: str) -> str:
    m = (model_name or "").strip()
    return m[7:] if m.startswith("models/") else m


def _build_gemini_thinking_config(model_name: str, effort: str) -> dict[str, Any] | None:
    """Build first-try 200-OK `thinkingConfig` for Gemini 3/4 (`thinkingLevel`) vs Gemini 2.5 (`thinkingBudget`).
    Never sends `thinkingBudget: 0` or unsupported `MINIMAL` to Gemini 3/4 models.
    """
    m = _clean_gemini_model_name(model_name).lower()
    if not is_gemini_thinking_model(m):
        return None
    eff = (effort or "medium").strip().lower()
    if any(tok in m for tok in ("gemini-4", "gemini-3")):
        if eff in ("none", "zero", "0", "low"):
            return {"thinkingLevel": "LOW"}
        if eff == "medium":
            return {"thinkingLevel": "MEDIUM"}
        return {"thinkingLevel": "HIGH"}
    if eff in ("none", "zero", "0") and "pro" not in m:
        return {"thinkingBudget": 0}
    budget_map = {"none": 1024, "low": 1024, "medium": 4096, "high": 8192, "xhigh": 16384}
    return {"thinkingBudget": budget_map.get(eff, 4096)}


def mask_api_key(key: str) -> str:
    k = (key or "").strip()
    if not k:
        return ""
    if len(k) <= 10:
        return k[:2] + "****" + k[-2:]
    return f"{k[:6]}...{k[-4:]}"


def scrub_pii_text(text: str) -> str:
    raw = str(text or "")
    s = EMAIL_RE.sub("[已脱敏邮箱]", raw)

    _ISO_DATE_LIKE_RE = re.compile(
        r"^(?:19|20)\d{2}[-/]\d{1,2}[-/]\d{1,2}(?:[\sT]\d{1,2}:\d{2}(?::\d{2})?)?$|"
        r"^(?:19|20)\d{2}[-/]\d{1,2}[-/]\d{1,2}\s*[~至-]\s*(?:19|20)\d{2}[-/]\d{1,2}[-/]\d{1,2}$"
    )

    def _mask_phone(m: re.Match[str]) -> str:
        val = m.group(0)
        val_s = val.strip()
        if _ISO_DATE_LIKE_RE.match(val_s) or re.search(r"\b(?:19|20)\d{2}[-/]\d{2}[-/]\d{2}\b", val_s):
            return val
        digits = re.sub(r"\D", "", val)
        if len(digits) < 9 or len(digits) > 15:
            return val
        prefix = s[max(0, m.start() - 18) : m.start()].lower()
        if any(tok in prefix for tok in ("ad_id", "archive_id", "account_id", "order_id", "ad_", "ord_", "act_", "date", "time", "区间", "日期")):
            return val
        return "[已脱敏电话]"

    return PHONE_RE.sub(_mask_phone, s)


def scrub_pii_payload(obj: Any) -> Any:
    """Recursively strip customer PII fields and mask emails/phones before calling external LLMs."""
    if isinstance(obj, dict):
        cleaned: dict[str, Any] = {}
        for k, v in obj.items():
            if str(k).lower() in PII_KEYS:
                continue
            cleaned[k] = scrub_pii_payload(v)
        return cleaned
    if isinstance(obj, list):
        return [scrub_pii_payload(x) for x in obj]
    if isinstance(obj, str):
        return scrub_pii_text(obj)
    return obj


def _parse_json_safely(raw_text: str) -> dict[str, Any] | None:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", (raw_text or "").strip(), flags=re.I)
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except ValueError:
        m = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if m:
            try:
                obj = json.loads(m.group(0))
                return obj if isinstance(obj, dict) else None
            except ValueError:
                return None
    return None


def _normalize_image_for_vision(image_bytes: bytes, fallback_mime: str = "image/jpeg") -> tuple[str, str]:
    """Ensure image is clean RGB JPEG/PNG <= 1536px and compact (<450KB) for sharp vial-label OCR without slow multi-MB uploads."""
    try:
        from PIL import Image

        with Image.open(io.BytesIO(image_bytes)) as im:
            w, h = im.size
            if max(w, h) > 1536 or im.mode not in ("RGB", "RGBA") or len(image_bytes) > 450_000:
                rgb = im.convert("RGB")
                rgb.thumbnail((1536, 1536))
                buf = io.BytesIO()
                rgb.save(buf, format="JPEG", quality=88)
                return base64.b64encode(buf.getvalue()).decode("ascii"), "image/jpeg"
            fmt = (im.format or "").upper()
            mime = "image/png" if fmt == "PNG" else ("image/webp" if fmt == "WEBP" else "image/jpeg")
            return base64.b64encode(image_bytes).decode("ascii"), mime
    except Exception:
        return base64.b64encode(image_bytes).decode("ascii"), fallback_mime


class LLMRouter:
    def __init__(self, settings: AppSettings):
        self.settings = settings
        self.last_error: str = ""
        self.last_model_used: str = ""

    def load_config(self) -> dict[str, Any]:
        default_provider = self.settings.llm_provider
        default_key = self.settings.openai_api_key if default_provider == "openai_compatible" else self.settings.gemini_api_key
        default_base = self.settings.openai_base_url if default_provider == "openai_compatible" else self.settings.gemini_base_url
        default_model = self.settings.openai_model if default_provider == "openai_compatible" else self.settings.gemini_model
        default_pro = self.settings.openai_model if default_provider == "openai_compatible" else self.settings.gemini_pro_model

        default_fast = "gpt-4.1" if default_provider == "openai_compatible" else "gemini-4-hydrogen"

        cfg: dict[str, Any] = {
            "provider": default_provider,  # gemini_native | openai_compatible
            "enabled": True,
            "api_key": default_key,
            "model": default_model,
            "pro_model": default_pro,
            "fast_model": default_fast,         # non-thinking fast model for instant pre-generation & rapid Q&A
            "image_model": self.settings.gemini_image_model or "gemini-2.5-flash-image",
            "base_url": default_base,
            "temperature": 1.0 if (
                (default_provider == "openai_compatible" and is_openai_reasoning_model(default_model))
                or (default_provider == "gemini_native" and is_gemini_thinking_model(default_model))
            ) else 0.2,
            "reasoning_effort": "low",          # low | medium | high | xhigh (daily multimodal & diagnostics)
            "pro_reasoning_effort": "medium",   # low | medium | high | xhigh (deep review, reports, battle planner)
            "image_detail": "high",             # high | auto | low
            "max_completion_tokens": 8192,
            "timeout_sec": 60,
            "updated_at": "",
        }
        p: Path = self.settings.ai_runtime_path
        alt_p: Path = self.settings.root_dir / "config" / "ai.local.json"
        cfg_file = p if p.exists() else (alt_p if alt_p.exists() else p)
        if cfg_file.exists():
            try:
                saved = json.loads(cfg_file.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    if saved.get("api_key_cleared"):
                        cfg["api_key"] = ""
                    for k in ("api_key", "model", "pro_model", "fast_model", "image_model", "base_url", "reasoning_effort", "pro_reasoning_effort", "image_detail", "updated_at"):
                        if k == "api_key" and saved.get("api_key_cleared"):
                            continue
                        if k in saved and saved[k] is not None and str(saved[k]).strip() != "":
                            cfg[k] = str(saved[k]).strip()
                    for fk in ("temperature",):
                        if fk in saved and saved[fk] is not None and str(saved[fk]).strip() != "":
                            try:
                                cfg[fk] = round(float(saved[fk]), 2)
                            except ValueError:
                                pass
                    for ik in ("max_completion_tokens", "timeout_sec"):
                        if ik in saved and saved[ik] is not None and str(saved[ik]).strip() != "":
                            try:
                                cfg[ik] = int(saved[ik])
                            except ValueError:
                                pass
                    if "enabled" in saved:
                        cfg["enabled"] = bool(saved["enabled"])
                    if saved.get("provider"):
                        prov = str(saved["provider"]).strip().lower()
                        cfg["provider"] = "openai_compatible" if "openai" in prov else "gemini_native"
            except (ValueError, OSError):
                pass

        if cfg["reasoning_effort"] not in VALID_REASONING_EFFORTS:
            cfg["reasoning_effort"] = "medium"
        if cfg["pro_reasoning_effort"] not in VALID_REASONING_EFFORTS:
            cfg["pro_reasoning_effort"] = "high"
        if cfg["image_detail"] not in ("low", "high", "auto"):
            cfg["image_detail"] = "high"
        cfg["max_completion_tokens"] = max(512, min(32768, int(cfg.get("max_completion_tokens") or 16384)))
        cfg["timeout_sec"] = max(15, min(240, int(cfg.get("timeout_sec") or 110)))
        return cfg

    def save_config(self, updates: dict[str, Any]) -> dict[str, Any]:
        cur = self.load_config()
        if updates.get("provider"):
            prov = str(updates["provider"]).strip().lower()
            cur["provider"] = "openai_compatible" if "openai" in prov else "gemini_native"
            if not updates.get("base_url"):
                cur["base_url"] = (
                    "https://api.openai.com/v1"
                    if cur["provider"] == "openai_compatible"
                    else "https://generativelanguage.googleapis.com"
                )
        for k in ("model", "pro_model", "fast_model", "image_model", "base_url"):
            if updates.get(k) and str(updates[k]).strip():
                cur[k] = str(updates[k]).strip().rstrip("/")
        if cur["provider"] == "gemini_native" and "api.openai.com" in cur.get("base_url", ""):
            cur["base_url"] = "https://generativelanguage.googleapis.com"
        elif cur["provider"] == "openai_compatible" and "googleapis.com" in cur.get("base_url", ""):
            cur["base_url"] = "https://api.openai.com/v1"
        for rk in ("reasoning_effort", "pro_reasoning_effort"):
            if updates.get(rk) and str(updates[rk]).strip().lower() in VALID_REASONING_EFFORTS:
                cur[rk] = str(updates[rk]).strip().lower()
        if updates.get("image_detail") and str(updates["image_detail"]).strip().lower() in ("low", "high", "auto"):
            cur["image_detail"] = str(updates["image_detail"]).strip().lower()
        if "temperature" in updates and updates["temperature"] is not None and str(updates["temperature"]).strip() != "":
            try:
                cur["temperature"] = max(0.0, min(2.0, round(float(updates["temperature"]), 2)))
            except ValueError:
                pass
        for ik in ("max_completion_tokens", "timeout_sec"):
            if ik in updates and updates[ik] is not None and str(updates[ik]).strip() != "":
                try:
                    cur[ik] = int(updates[ik])
                except ValueError:
                    pass
        if "enabled" in updates:
            cur["enabled"] = bool(updates["enabled"])
        if "api_key" in updates and str(updates["api_key"]).strip():
            cur["api_key"] = str(updates["api_key"]).strip()
            cur.pop("api_key_cleared", None)
        if updates.get("clear_key"):
            cur["api_key"] = ""
            cur["api_key_cleared"] = True
        cur["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        serialized = json.dumps(cur, ensure_ascii=False, indent=2)
        self.settings.ai_runtime_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_p = self.settings.ai_runtime_path.with_suffix(".json.tmp")
        tmp_p.write_text(serialized, encoding="utf-8")
        tmp_p.replace(self.settings.ai_runtime_path)
        return self.public_status(is_admin=True)

    def public_status(self, is_admin: bool = False) -> dict[str, Any]:
        c = self.load_config()
        configured = bool(c["api_key"])
        active = configured and bool(c["enabled"])
        prov = c["provider"]
        is_oai_reasoning = prov == "openai_compatible" and is_openai_reasoning_model(c["model"])
        is_gem_thinking = prov == "gemini_native" and is_gemini_thinking_model(c["model"])
        is_reasoning = is_oai_reasoning or is_gem_thinking
        mode = (
            ("OPENAI_COMPATIBLE_LIVE" if prov == "openai_compatible" else "GEMINI_NATIVE_LIVE")
            if active
            else "LOCAL_DETERMINISTIC_ENGINE"
        )
        temp_note = (
            "推理模型原生锁定温度 1.0（由思考深度控制严谨度）"
            if is_oai_reasoning
            else (
                f"Gemini 思考模型（温度 {c['temperature']} · 思考深度 {c['reasoning_effort']}）"
                if is_gem_thinking
                else f"采样温度 {c['temperature']}"
            )
        )
        out: dict[str, Any] = {
            "provider": prov,
            "provider_label_cn": "OpenAI 兼容协议" if prov == "openai_compatible" else "Google Gemini 原生协议",
            "configured": configured,
            "enabled": bool(c["enabled"]),
            "active": active,
            "model": c["model"],
            "pro_model": c["pro_model"],
            "fast_model": c["fast_model"],
            "image_model": c.get("image_model") or self.settings.gemini_image_model or "gemini-2.5-flash-image",
            "is_reasoning_model": is_reasoning,
            "reasoning_effort": c["reasoning_effort"],
            "pro_reasoning_effort": c["pro_reasoning_effort"],
            "temperature": 1.0 if is_oai_reasoning else c["temperature"],
            "temperature_note_cn": temp_note,
            "image_detail": c["image_detail"],
            "engine_mode": mode,
            "memory_storage_note": "本地 SQLite 双螺旋记忆库已挂载 · 更换 API Key 或切换模型不丢记忆",
        }
        if is_admin:
            out.update(
                {
                    "masked_key": mask_api_key(c["api_key"]),
                    "base_url": c["base_url"],
                    "max_completion_tokens": c["max_completion_tokens"],
                    "timeout_sec": c["timeout_sec"],
                    "updated_at": c.get("updated_at") or "",
                }
            )
        return out

    def _call_openai_compatible(
        self,
        cfg: dict[str, Any],
        *,
        system_prompt: str,
        user_prompt: str,
        image_bytes: bytes | None = None,
        mime_type: str = "image/jpeg",
        expect_json: bool = True,
        use_pro: bool = False,
        reasoning_effort: str | None = None,
        temperature: float | None = None,
    ) -> str | None:
        model_name = (cfg["pro_model"] if use_pro else cfg["model"]).strip()
        url = f"{cfg['base_url'].rstrip('/')}/chat/completions"
        user_content: Any = scrub_pii_text(user_prompt)
        if image_bytes:
            b64, norm_mime = _normalize_image_for_vision(image_bytes, fallback_mime=mime_type)
            user_content = [
                {"type": "text", "text": scrub_pii_text(user_prompt)},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{norm_mime};base64,{b64}",
                        "detail": cfg.get("image_detail") or "high",
                    },
                },
            ]
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": scrub_pii_text(system_prompt)})
        messages.append({"role": "user", "content": user_content})

        is_reasoning = is_openai_reasoning_model(model_name)
        eff_effort = (reasoning_effort or (cfg["pro_reasoning_effort"] if use_pro else cfg["reasoning_effort"]) or "medium").strip().lower()
        if eff_effort not in VALID_REASONING_EFFORTS:
            eff_effort = "medium"
        max_toks = int(cfg.get("max_completion_tokens") or 4096)
        if use_pro:
            max_toks = max(max_toks, 6144)

        payload: dict[str, Any] = {
            "model": model_name,
            "messages": messages,
        }
        if is_reasoning:
            # OpenAI reasoning models (gpt-6.2-astra, gpt-5*, o-series) require reasoning_effort in {low,medium,high,xhigh},
            # max_completion_tokens, and reject non-1 temperature values!
            payload["reasoning_effort"] = eff_effort
            payload["max_completion_tokens"] = max_toks
        else:
            payload["max_tokens"] = min(max_toks, 4096)
            payload["temperature"] = float(temperature if temperature is not None else cfg.get("temperature", 0.2))

        if expect_json:
            payload["response_format"] = {"type": "json_object"}

        headers = {"Authorization": f"Bearer {cfg['api_key']}", "Content-Type": "application/json"}
        timeout = float(cfg.get("timeout_sec") or 75.0)
        try:
            r = _llm_post(url, headers=headers, json=payload, timeout=timeout)
            if r.status_code == 400:
                # Self-healing fallback for third-party gateways or hybrid models
                err_txt = r.text[:600]
                fallback_payload = {"model": model_name, "messages": messages}
                if expect_json and "response_format" not in err_txt:
                    fallback_payload["response_format"] = {"type": "json_object"}
                if "max_completion_tokens" in err_txt:
                    fallback_payload["max_tokens"] = min(max_toks, 4096)
                else:
                    fallback_payload["max_completion_tokens"] = max_toks
                if "reasoning_effort" not in err_txt and is_reasoning:
                    fallback_payload["reasoning_effort"] = "medium"
                r = _llm_post(url, headers=headers, json=fallback_payload, timeout=timeout)
            r.raise_for_status()
            data = r.json()
            self.last_error = ""
            content = data["choices"][0]["message"]["content"]
            if isinstance(content, list):
                return "\n".join(p.get("text", "") for p in content if isinstance(p, dict))
            return str(content or "")
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {str(exc)[:240]}"
            return None

    def _build_gemini_stream_payload(
        self,
        cfg: dict[str, Any],
        *,
        model_name: str,
        system_prompt: str,
        user_prompt: str,
        history: list[dict[str, str]] | None = None,
        use_fast: bool = False,
    ) -> dict[str, Any]:
        contents: list[dict[str, Any]] = []
        for h in (history or [])[-8:]:
            role_h = "user" if str(h.get("sender_role") or h.get("role") or "").upper() == "USER" else "model"
            txt_h = scrub_pii_text(str(h.get("content_md") or h.get("content") or ""))
            if not txt_h:
                continue
            if contents and contents[-1]["role"] == role_h:
                contents[-1]["parts"][0]["text"] += "\n\n" + txt_h[:2500]
            else:
                contents.append({"role": role_h, "parts": [{"text": txt_h[:2500]}]})
        clean_user = scrub_pii_text(user_prompt)
        if contents and contents[-1]["role"] == "user":
            contents[-1]["parts"][0]["text"] += "\n\n" + clean_user
        else:
            contents.append({"role": "user", "parts": [{"text": clean_user}]})

        max_out_toks = (
            max(2048, min(16384, int(cfg.get("max_completion_tokens") or 8192)))
            if use_fast
            else max(2048, min(32768, int(cfg.get("max_completion_tokens") or 8192)))
        )
        gen_cfg: dict[str, Any] = {
            "temperature": 0.2 if use_fast else float(cfg.get("temperature", 1.0)),
            "maxOutputTokens": max_out_toks,
        }
        eff = "low" if use_fast else str(cfg.get("pro_reasoning_effort") or cfg.get("reasoning_effort") or "high").lower()
        t_cfg = _build_gemini_thinking_config(model_name, eff)
        if t_cfg is not None:
            tb = int(t_cfg.get("thinkingBudget") or 0)
            if tb > 0 and tb >= int(gen_cfg["maxOutputTokens"]) - 1024:
                if int(gen_cfg["maxOutputTokens"]) < 32768:
                    gen_cfg["maxOutputTokens"] = min(32768, tb + 4096)
                if tb >= int(gen_cfg["maxOutputTokens"]) - 1024:
                    t_cfg = {**t_cfg, "thinkingBudget": max(512, int(gen_cfg["maxOutputTokens"]) - 2048)}
            gen_cfg["thinkingConfig"] = t_cfg

        payload: dict[str, Any] = {"contents": contents, "generationConfig": gen_cfg}
        if system_prompt:
            payload["systemInstruction"] = {"parts": [{"text": scrub_pii_text(system_prompt)}]}
        return payload

    def _call_gemini_native(
        self,
        cfg: dict[str, Any],
        *,
        system_prompt: str,
        user_prompt: str,
        image_bytes: bytes | None = None,
        mime_type: str = "image/jpeg",
        expect_json: bool = True,
        use_pro: bool = False,
        reasoning_effort: str | None = None,
        temperature: float | None = None,
        timeout_sec: float | None = None,
    ) -> str | None:
        primary_model = _clean_gemini_model_name(cfg["pro_model"] if use_pro else cfg["model"])
        fast_fallback = _clean_gemini_model_name(str(cfg.get("fast_model") or ""))
        now_mono = time.monotonic()
        primary_cooling = bool(
            fast_fallback
            and fast_fallback != primary_model
            and _UNHEALTHY_MODEL_UNTIL.get(primary_model, 0.0) > now_mono
        )
        if primary_cooling:
            candidate_models = [fast_fallback, primary_model]
        else:
            candidate_models = [primary_model]
            if fast_fallback and fast_fallback != primary_model:
                candidate_models.append(fast_fallback)

        parts: list[dict[str, Any]] = [{"text": scrub_pii_text(user_prompt)}]
        if image_bytes:
            b64, norm_mime = _normalize_image_for_vision(image_bytes, fallback_mime=mime_type)
            parts.append(
                {
                    "inlineData": {
                        "mimeType": norm_mime,
                        "data": b64,
                    }
                }
            )
        base_url = cfg["base_url"].rstrip("/")
        if "api.openai.com" in base_url:
            base_url = "https://generativelanguage.googleapis.com"
        max_out_toks = max(2048, min(32768, int(cfg.get("max_completion_tokens") or 8192)))
        eff_effort = (reasoning_effort or (cfg["pro_reasoning_effort"] if use_pro else cfg["reasoning_effort"]) or "medium").lower()
        inst_timeout = getattr(self, "_interactive_timeout_sec", None)
        base_timeout = float(timeout_sec if timeout_sec is not None else (inst_timeout if inst_timeout is not None else (cfg.get("timeout_sec") or 75.0)))
        headers = {"x-goog-api-key": cfg["api_key"], "Content-Type": "application/json"}

        for attempt_idx, model_name in enumerate(candidate_models):
            url = f"{base_url}/v1beta/models/{model_name}:generateContent"
            gen_cfg: dict[str, Any] = {
                "temperature": float(temperature if temperature is not None else cfg.get("temperature", 1.0)),
                "maxOutputTokens": max_out_toks,
            }
            use_low_effort = (attempt_idx > 0) or (primary_cooling and model_name == fast_fallback)
            t_cfg = _build_gemini_thinking_config(model_name, "low" if use_low_effort else eff_effort)
            if t_cfg is not None:
                tb = int(t_cfg.get("thinkingBudget") or 0)
                if tb > 0 and tb >= int(gen_cfg["maxOutputTokens"]) - 1024:
                    if int(gen_cfg["maxOutputTokens"]) < 32768:
                        gen_cfg["maxOutputTokens"] = min(32768, tb + 4096)
                    if tb >= int(gen_cfg["maxOutputTokens"]) - 1024:
                        t_cfg = {**t_cfg, "thinkingBudget": max(512, int(gen_cfg["maxOutputTokens"]) - 2048)}
                gen_cfg["thinkingConfig"] = t_cfg
            if expect_json:
                gen_cfg["responseMimeType"] = "application/json"
            payload: dict[str, Any] = {"contents": [{"role": "user", "parts": parts}], "generationConfig": gen_cfg}
            if system_prompt:
                payload["systemInstruction"] = {"parts": [{"text": scrub_pii_text(system_prompt)}]}
            req_timeout = base_timeout if attempt_idx == 0 else max(30.0, base_timeout)
            try:
                r = _llm_post(url, headers=headers, json=payload, timeout=req_timeout)
                if r.status_code == 400 and "thinkingConfig" in gen_cfg:
                    fallback_gen = {k: v for k, v in gen_cfg.items() if k != "thinkingConfig"}
                    fallback_payload = {**payload, "generationConfig": fallback_gen}
                    r = _llm_post(url, headers=headers, json=fallback_payload, timeout=req_timeout)
                r.raise_for_status()
                data = r.json()
                self.last_error = ""
                self.last_model_used = model_name
                _UNHEALTHY_MODEL_UNTIL.pop(model_name, None)
                cand_parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
                non_thought = [p["text"] for p in cand_parts if isinstance(p, dict) and "text" in p and not p.get("thought")]
                if non_thought:
                    return "\n".join(non_thought)
                # Never fall back to internal `thought: true` reasoning parts (corrupts downstream JSON/UI output)
                self.last_error = f"EmptyNonThoughtOutput({model_name}): thinking budget consumed all output tokens"
                if attempt_idx + 1 < len(candidate_models):
                    continue
                return None
            except Exception as exc:
                self.last_error = f"{type(exc).__name__}({model_name}): {str(exc)[:220]}"
                is_transient = isinstance(exc, (httpx.TimeoutException, httpx.ConnectError)) or (
                    isinstance(exc, httpx.HTTPStatusError) and exc.response is not None and exc.response.status_code in (429, 500, 502, 503, 504)
                )
                if is_transient and model_name == primary_model and fast_fallback and fast_fallback != primary_model:
                    _UNHEALTHY_MODEL_UNTIL[primary_model] = time.monotonic() + _TRANSIENT_MODEL_COOLDOWN_SEC
                if attempt_idx + 1 < len(candidate_models) and is_transient:
                    continue
                return None
        return None

    def generate_json(
        self,
        prompt: str,
        *,
        system_prompt: str = "",
        image_bytes: bytes | None = None,
        mime_type: str = "image/jpeg",
        use_pro: bool = False,
        reasoning_effort: str | None = None,
        temperature: float | None = None,
        timeout_sec: float | None = None,
    ) -> dict[str, Any] | None:
        cfg = self.load_config()
        if not cfg.get("enabled") or not cfg.get("api_key"):
            return None
        if cfg["provider"] == "openai_compatible":
            raw = self._call_openai_compatible(
                cfg,
                system_prompt=system_prompt,
                user_prompt=prompt,
                image_bytes=image_bytes,
                mime_type=mime_type,
                expect_json=True,
                use_pro=use_pro,
                reasoning_effort=reasoning_effort,
                temperature=temperature,
            )
        else:
            raw = self._call_gemini_native(
                cfg,
                system_prompt=system_prompt,
                user_prompt=prompt,
                image_bytes=image_bytes,
                mime_type=mime_type,
                expect_json=True,
                use_pro=use_pro,
                reasoning_effort=reasoning_effort,
                temperature=temperature,
                timeout_sec=timeout_sec,
            )
        return _parse_json_safely(raw or "") if raw else None

    def generate_text(
        self,
        prompt: str,
        *,
        system_prompt: str = "",
        image_bytes: bytes | None = None,
        mime_type: str = "image/jpeg",
        use_pro: bool = False,
        reasoning_effort: str | None = None,
        temperature: float | None = None,
    ) -> str | None:
        cfg = self.load_config()
        if not cfg.get("enabled") or not cfg.get("api_key"):
            return None
        if cfg["provider"] == "openai_compatible":
            return self._call_openai_compatible(
                cfg,
                system_prompt=system_prompt,
                user_prompt=prompt,
                image_bytes=image_bytes,
                mime_type=mime_type,
                expect_json=False,
                use_pro=use_pro,
                reasoning_effort=reasoning_effort,
                temperature=temperature,
            )
        return self._call_gemini_native(
            cfg,
            system_prompt=system_prompt,
            user_prompt=prompt,
            image_bytes=image_bytes,
            mime_type=mime_type,
            expect_json=False,
            use_pro=use_pro,
            reasoning_effort=reasoning_effort,
            temperature=temperature,
        )

    def generate_fast_json(
        self,
        prompt: str,
        *,
        system_prompt: str = "",
    ) -> dict[str, Any] | None:
        """Non-thinking rapid JSON generation (uses `fast_model` @ temp=0.2, zero reasoning delay)."""
        cfg = self.load_config()
        if not cfg.get("enabled") or not cfg.get("api_key"):
            return None
        default_fast = "gpt-4.1" if cfg["provider"] == "openai_compatible" else "gemini-4-hydrogen"
        fast_cfg = {**cfg, "model": cfg.get("fast_model") or default_fast, "temperature": 0.2, "reasoning_effort": "low"}
        if fast_cfg["provider"] == "openai_compatible":
            raw = self._call_openai_compatible(
                fast_cfg,
                system_prompt=system_prompt,
                user_prompt=prompt,
                expect_json=True,
                use_pro=False,
                reasoning_effort="low",
                temperature=0.2,
            )
        else:
            raw = self._call_gemini_native(
                fast_cfg,
                system_prompt=system_prompt,
                user_prompt=prompt,
                expect_json=True,
                use_pro=False,
                reasoning_effort="none",
                temperature=0.2,
            )
        return _parse_json_safely(raw or "") if raw else None

    def stream_text(
        self,
        prompt: str,
        *,
        system_prompt: str = "",
        history: list[dict[str, str]] | None = None,
        mode: str = "deep",
    ):
        """Yield live text chunks via SSE from Gemini `:streamGenerateContent?alt=sse` or OpenAI `/chat/completions`."""
        cfg = self.load_config()
        if not cfg.get("enabled") or not cfg.get("api_key"):
            return

        use_fast = str(mode or "").lower() == "fast"
        if cfg["provider"] != "openai_compatible":
            gem_model = _clean_gemini_model_name(
                (cfg.get("fast_model") or "gemini-4-hydrogen") if use_fast else (cfg.get("pro_model") or cfg.get("model") or "gemini-4-carbon")
            )
            base_url = cfg["base_url"].rstrip("/")
            if "api.openai.com" in base_url:
                base_url = "https://generativelanguage.googleapis.com"
            url = f"{base_url}/v1beta/models/{gem_model}:streamGenerateContent"
            payload = self._build_gemini_stream_payload(
                cfg,
                model_name=gem_model,
                system_prompt=system_prompt,
                user_prompt=prompt,
                history=history,
                use_fast=use_fast,
            )
            yielded = False
            gem_headers = {"x-goog-api-key": cfg["api_key"], "Content-Type": "application/json"}
            try:
                with _llm_stream(
                    "POST",
                    url,
                    headers=gem_headers,
                    params={"alt": "sse"},
                    json=payload,
                    timeout=float(cfg.get("timeout_sec") or 110.0),
                ) as r:
                    if r.status_code != 200 and "thinkingConfig" in payload.get("generationConfig", {}):
                        fb_payload = {
                            **payload,
                            "generationConfig": {k: v for k, v in payload["generationConfig"].items() if k != "thinkingConfig"},
                        }
                        with _llm_stream(
                            "POST",
                            url,
                            headers=gem_headers,
                            params={"alt": "sse"},
                            json=fb_payload,
                            timeout=float(cfg.get("timeout_sec") or 110.0),
                        ) as r2:
                            if r2.status_code == 200:
                                for line in r2.iter_lines():
                                    if not line or not line.startswith("data: "):
                                        continue
                                    data_str = line[6:].strip()
                                    if not data_str or data_str == "[DONE]":
                                        continue
                                    try:
                                        chunk = json.loads(data_str)
                                        parts = (((chunk.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
                                        for part in parts:
                                            if isinstance(part, dict) and part.get("text") and not part.get("thought"):
                                                yielded = True
                                                yield str(part["text"])
                                    except ValueError:
                                        continue
                    elif r.status_code == 200:
                        for line in r.iter_lines():
                            if not line or not line.startswith("data: "):
                                continue
                            data_str = line[6:].strip()
                            if not data_str or data_str == "[DONE]":
                                continue
                            try:
                                chunk = json.loads(data_str)
                                parts = (((chunk.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
                                for part in parts:
                                    if isinstance(part, dict) and part.get("text") and not part.get("thought"):
                                        yielded = True
                                        yield str(part["text"])
                            except ValueError:
                                continue
            except Exception as exc:
                self.last_error = f"{type(exc).__name__}: {str(exc)[:240]}"
            if not yielded:
                full = self.generate_text(
                    prompt,
                    system_prompt=system_prompt,
                    use_pro=not use_fast,
                    reasoning_effort="low" if use_fast else None,
                    temperature=0.2 if use_fast else None,
                )
                if full:
                    yield full
            return

        model_name = (cfg.get("fast_model") or "gpt-4.1").strip() if use_fast else (cfg.get("pro_model") or cfg.get("model")).strip()
        is_reasoning = is_openai_reasoning_model(model_name)
        messages: list[dict[str, Any]] = []
        if system_prompt:
            messages.append({"role": "system", "content": scrub_pii_text(system_prompt)})
        for h in (history or [])[-8:]:
            role_h = "user" if str(h.get("sender_role") or h.get("role") or "").upper() == "USER" else "assistant"
            txt_h = scrub_pii_text(str(h.get("content_md") or h.get("content") or ""))
            if txt_h:
                messages.append({"role": role_h, "content": txt_h[:2500]})
        messages.append({"role": "user", "content": scrub_pii_text(prompt)})

        payload: dict[str, Any] = {
            "model": model_name,
            "messages": messages,
            "stream": True,
        }
        if is_reasoning:
            payload["reasoning_effort"] = "low" if use_fast else str(cfg.get("pro_reasoning_effort") or "high")
            payload["max_completion_tokens"] = max(4096, int(cfg.get("max_completion_tokens") or 8192))
        else:
            payload["temperature"] = 0.2
            payload["max_tokens"] = min(int(cfg.get("max_completion_tokens") or 8192), 8192)

        url = f"{cfg['base_url'].rstrip('/')}/chat/completions"
        headers = {"Authorization": f"Bearer {cfg['api_key']}", "Content-Type": "application/json"}
        try:
            with _llm_stream("POST", url, headers=headers, json=payload, timeout=float(cfg.get("timeout_sec") or 75.0)) as r:
                if r.status_code != 200:
                    return
                for line in r.iter_lines():
                    if not line or not line.startswith("data: "):
                        continue
                    data_str = line[6:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                        choices = chunk.get("choices") or []
                        if choices:
                            delta = (choices[0].get("delta") or {}).get("content")
                            if delta:
                                yield str(delta)
                    except ValueError:
                        continue
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {str(exc)[:240]}"
            return

    async def astream_text(
        self,
        prompt: str,
        *,
        system_prompt: str = "",
        history: list[dict[str, str]] | None = None,
        mode: str = "deep",
    ):
        """Non-blocking async SSE token stream (`httpx.AsyncClient`) for both Gemini Native & OpenAI Compatible."""
        cfg = self.load_config()
        if not cfg.get("enabled") or not cfg.get("api_key"):
            return

        self.last_error = ""
        use_fast = str(mode or "").lower() == "fast"
        base_cfg_timeout = float(cfg.get("timeout_sec") or 110.0)
        deep_read_timeout = max(150.0, base_cfg_timeout)
        fast_read_timeout = max(75.0, base_cfg_timeout)

        if cfg["provider"] != "openai_compatible":
            primary_model = _clean_gemini_model_name(
                (cfg.get("fast_model") or "gemini-4-hydrogen") if use_fast else (cfg.get("pro_model") or cfg.get("model") or "gemini-4-carbon")
            )
            fast_fallback = _clean_gemini_model_name(str(cfg.get("fast_model") or "gemini-4-hydrogen"))
            base_url = cfg["base_url"].rstrip("/")
            if "api.openai.com" in base_url:
                base_url = "https://generativelanguage.googleapis.com"
            gem_headers = {"x-goog-api-key": cfg["api_key"], "Content-Type": "application/json"}
            candidate_attempts: list[tuple[str, bool, float]] = [
                (primary_model, use_fast, fast_read_timeout if use_fast else deep_read_timeout)
            ]
            if not use_fast and fast_fallback and fast_fallback != primary_model:
                candidate_attempts.append((fast_fallback, True, fast_read_timeout))

            client = _get_llm_async_client()
            for model_name, attempt_fast, read_sec in candidate_attempts:
                url = f"{base_url}/v1beta/models/{model_name}:streamGenerateContent"
                payload = self._build_gemini_stream_payload(
                    cfg,
                    model_name=model_name,
                    system_prompt=system_prompt,
                    user_prompt=prompt,
                    history=history,
                    use_fast=attempt_fast,
                )
                req_timeout = httpx.Timeout(connect=15.0, read=read_sec, write=30.0, pool=15.0)
                yielded_any = False
                try:
                    async with client.stream("POST", url, headers=gem_headers, params={"alt": "sse"}, json=payload, timeout=req_timeout) as r:
                        if r.status_code != 200 and "thinkingConfig" in payload.get("generationConfig", {}):
                            fb_payload = {
                                **payload,
                                "generationConfig": {k: v for k, v in payload["generationConfig"].items() if k != "thinkingConfig"},
                            }
                            async with client.stream("POST", url, headers=gem_headers, params={"alt": "sse"}, json=fb_payload, timeout=req_timeout) as r2:
                                if r2.status_code != 200:
                                    self.last_error = f"HTTP {r2.status_code} ({model_name})"
                                else:
                                    async for line in r2.aiter_lines():
                                        if not line or not line.startswith("data: "):
                                            continue
                                        data_str = line[6:].strip()
                                        if not data_str or data_str == "[DONE]":
                                            continue
                                        try:
                                            chunk = json.loads(data_str)
                                            parts = (((chunk.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
                                            for part in parts:
                                                if isinstance(part, dict) and part.get("text") and not part.get("thought"):
                                                    yielded_any = True
                                                    yield str(part["text"])
                                        except ValueError:
                                            continue
                            if yielded_any:
                                self.last_error = ""
                                return
                            continue
                        if r.status_code != 200:
                            self.last_error = f"HTTP {r.status_code} ({model_name})"
                            continue
                        async for line in r.aiter_lines():
                            if not line or not line.startswith("data: "):
                                continue
                            data_str = line[6:].strip()
                            if not data_str or data_str == "[DONE]":
                                continue
                            try:
                                chunk = json.loads(data_str)
                                parts = (((chunk.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
                                for part in parts:
                                    if isinstance(part, dict) and part.get("text") and not part.get("thought"):
                                        yielded_any = True
                                        yield str(part["text"])
                            except ValueError:
                                continue
                    if yielded_any:
                        self.last_error = ""
                        return
                    if not self.last_error:
                        self.last_error = f"EmptyStream ({model_name})"
                except Exception as exc:
                    self.last_error = f"{type(exc).__name__}({model_name}): {str(exc)[:220]}"
                    if yielded_any:
                        return
                    continue
            return

        model_name = (cfg.get("fast_model") or "gpt-4.1").strip() if use_fast else (cfg.get("pro_model") or cfg.get("model")).strip()
        is_reasoning = is_openai_reasoning_model(model_name)
        messages: list[dict[str, Any]] = []
        if system_prompt:
            messages.append({"role": "system", "content": scrub_pii_text(system_prompt)})
        for h in (history or [])[-8:]:
            role_h = "user" if str(h.get("sender_role") or h.get("role") or "").upper() == "USER" else "assistant"
            txt_h = scrub_pii_text(str(h.get("content_md") or h.get("content") or ""))
            if txt_h:
                messages.append({"role": role_h, "content": txt_h[:2500]})
        messages.append({"role": "user", "content": scrub_pii_text(prompt)})

        payload: dict[str, Any] = {
            "model": model_name,
            "messages": messages,
            "stream": True,
        }
        if is_reasoning:
            payload["reasoning_effort"] = "low" if use_fast else str(cfg.get("pro_reasoning_effort") or "high")
            payload["max_completion_tokens"] = max(4096, int(cfg.get("max_completion_tokens") or 8192))
        else:
            payload["temperature"] = 0.2
            payload["max_tokens"] = min(int(cfg.get("max_completion_tokens") or 8192), 8192)

        url = f"{cfg['base_url'].rstrip('/')}/chat/completions"
        headers = {"Authorization": f"Bearer {cfg['api_key']}", "Content-Type": "application/json"}
        req_timeout = httpx.Timeout(connect=15.0, read=(fast_read_timeout if use_fast else deep_read_timeout), write=30.0, pool=15.0)
        try:
            client = _get_llm_async_client()
            async with client.stream("POST", url, headers=headers, json=payload, timeout=req_timeout) as r:
                if r.status_code != 200:
                    self.last_error = f"HTTP {r.status_code} ({model_name})"
                    return
                async for line in r.aiter_lines():
                    if not line or not line.startswith("data: "):
                        continue
                    data_str = line[6:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                        choices = chunk.get("choices") or []
                        if choices:
                            delta = (choices[0].get("delta") or {}).get("content")
                            if delta:
                                yield str(delta)
                    except ValueError:
                        continue
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}({model_name}): {str(exc)[:220]}"
            return

    def test_connection(self, override: dict[str, Any] | None = None) -> dict[str, Any]:
        cfg = self.load_config()
        if override:
            for k in ("provider", "api_key", "base_url", "model", "pro_model", "fast_model", "reasoning_effort", "pro_reasoning_effort", "image_detail"):
                if override.get(k) and str(override[k]).strip():
                    cfg[k] = str(override[k]).strip()
            if override.get("provider"):
                cfg["provider"] = "openai_compatible" if "openai" in str(override["provider"]).lower() else "gemini_native"
            if cfg["provider"] == "gemini_native" and "api.openai.com" in cfg.get("base_url", ""):
                cfg["base_url"] = "https://generativelanguage.googleapis.com"
            elif cfg["provider"] == "openai_compatible" and "googleapis.com" in cfg.get("base_url", ""):
                cfg["base_url"] = "https://api.openai.com/v1"
            if override.get("temperature") is not None and str(override["temperature"]).strip() != "":
                try:
                    cfg["temperature"] = float(override["temperature"])
                except ValueError:
                    pass
        if not cfg.get("api_key"):
            return {"ok": False, "error": "尚未填写 API Key"}
        t0 = time.perf_counter()
        if cfg["provider"] == "openai_compatible":
            raw = self._call_openai_compatible(
                cfg,
                system_prompt="你是跨境多肽投放智能引擎自检助手，只输出简短中文 JSON。",
                user_prompt='请返回 JSON: {"ok": true, "msg": "AI 多模态与推理引擎连通正常"}',
                expect_json=True,
                use_pro=False,
                reasoning_effort="low",
            )
        else:
            raw = self._call_gemini_native(
                cfg,
                system_prompt="只输出简短中文 JSON。",
                user_prompt='请返回 JSON: {"ok": true, "msg": "Gemini 4 多模态与推理引擎连通正常"}',
                expect_json=True,
                use_pro=False,
                reasoning_effort="low",
            )
        ms = int(round((time.perf_counter() - t0) * 1000))
        parsed = _parse_json_safely(raw or "")
        if not parsed:
            return {"ok": False, "model": cfg["model"], "latency_ms": ms, "error": self.last_error or "接口未返回有效 JSON"}
        return {
            "ok": True,
            "provider": cfg["provider"],
            "model": self.last_model_used or cfg["model"],
            "configured_model": cfg["model"],
            "pro_model": cfg["pro_model"],
            "fast_model": cfg.get("fast_model") or "",
            "reasoning_effort": cfg["reasoning_effort"],
            "pro_reasoning_effort": cfg["pro_reasoning_effort"],
            "is_reasoning_model": (
                (cfg["provider"] == "openai_compatible" and is_openai_reasoning_model(cfg["model"]))
                or (cfg["provider"] == "gemini_native" and is_gemini_thinking_model(cfg["model"]))
            ),
            "latency_ms": ms,
            "reply": parsed.get("msg") or "连通正常",
        }

    def generate_image_nano_banana(
        self,
        prompt: str,
        *,
        reference_image_bytes: bytes | None = None,
        reference_mime: str = "image/png",
        model_override: str | None = None,
        output_subdir: str = "nano_banana",
    ) -> dict[str, Any]:
        """RETIRED (V4 Round-2 §2.6): In-app AI image generation has been permanently removed.
        Only plain-text image edit prompts are generated for external copy & use.
        """
        return {
            "ok": False,
            "retired": True,
            "error": "站内 AI 生图功能已下线（仅保留纯文本改图提示词复制功能）",
        }
