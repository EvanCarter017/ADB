"""Shared OpenAI (and OpenAI-compatible) AI Engine for Peptides Ad Brain V2.1.

Architecture:
- Super Admin (`admin`) configures the API Key / Base URL / Models once via Web UI or config file upload.
- Credentials are stored locally in `config/ai.local.json` (git-ignored) and NEVER exposed to media buyers.
- Once enabled by Super Admin, ALL roles (`admin` + `b1..bM` media buyers) share the server-side AI capabilities:
  1. Real-time Multimodal Vision Anti-Ban Gate on creative image uploads (`audit_creative_vision`)
  2. One-click AI Chief Strategist Daily Brief persisted into `Analyst notes` (`generate_site_brief`)
  3. Role-isolated Tactical Media-Buying Copilot Q&A (`ask_copilot` — buyers strictly restricted to own site)
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

AI_CONFIG_FILENAME = "ai.local.json"

DEFAULT_AI_CONFIG = {
    "enabled": True,
    "api_key": "",
    "base_url": "https://api.openai.com/v1",
    "model": "gpt-4o",
    "vision_model": "gpt-4o",
    "vision_gate_enabled": True,
    "timeout_sec": 40,
    "updated_at": "",
}


class AIError(Exception):
    """Clean user-facing error from AI configuration or upstream OpenAI call."""


def config_path(root: Path) -> Path:
    return root / "config" / AI_CONFIG_FILENAME


def mask_key(key: str) -> str:
    k = (key or "").strip()
    if not k:
        return ""
    if len(k) <= 10:
        return k[:2] + "****" + k[-2:]
    return f"{k[:6]}...{k[-4:]}"


def load_ai_config(root: Path) -> dict:
    cfg = dict(DEFAULT_AI_CONFIG)
    p = config_path(root)
    if p.exists():
        try:
            saved = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                for k in DEFAULT_AI_CONFIG:
                    if k in saved and saved[k] is not None:
                        cfg[k] = saved[k]
        except Exception:
            pass
    if not cfg["api_key"]:
        env_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if env_key:
            cfg["api_key"] = env_key
        env_base = os.environ.get("OPENAI_BASE_URL", "").strip()
        if env_base:
            cfg["base_url"] = env_base
    cfg["base_url"] = str(cfg.get("base_url") or "https://api.openai.com/v1").strip().rstrip("/")
    cfg["model"] = str(cfg.get("model") or "gpt-4o").strip()
    cfg["vision_model"] = str(cfg.get("vision_model") or cfg["model"] or "gpt-4o").strip()
    cfg["enabled"] = bool(cfg.get("enabled", True))
    cfg["vision_gate_enabled"] = bool(cfg.get("vision_gate_enabled", True))
    cfg["timeout_sec"] = max(5, min(120, int(cfg.get("timeout_sec") or 40)))
    return cfg


def public_ai_status(root: Path, is_owner: bool = False) -> dict:
    """Return role-appropriate AI status (Buyers NEVER see masked_key or base_url)."""
    c = load_ai_config(root)
    configured = bool(c["api_key"])
    active = configured and c["enabled"]
    base = {
        "configured": configured,
        "enabled": c["enabled"],
        "active": active,
        "vision_gate_enabled": active and c["vision_gate_enabled"],
        "model": c["model"],
    }
    if is_owner:
        base.update(
            {
                "masked_key": mask_key(c["api_key"]),
                "base_url": c["base_url"],
                "vision_model": c["vision_model"],
                "updated_at": c.get("updated_at") or "",
            }
        )
    return base


def parse_uploaded_config_text(raw: str) -> dict:
    """Parse uploaded JSON, .env, or plain API-key text into normalized config fields."""
    text = (raw or "").strip()
    if not text:
        raise AIError("导入的配置文件内容为空")

    # 1. Try JSON object
    if text.startswith("{"):
        try:
            obj = json.loads(text)
        except ValueError as exc:
            raise AIError(f"JSON 配置文件解析失败: {exc}") from None
        if not isinstance(obj, dict):
            raise AIError("JSON 顶层必须是对象")
        out = {}
        for k_src, k_dst in (
            ("api_key", "api_key"),
            ("apiKey", "api_key"),
            ("OPENAI_API_KEY", "api_key"),
            ("key", "api_key"),
            ("base_url", "base_url"),
            ("baseUrl", "base_url"),
            ("OPENAI_BASE_URL", "base_url"),
            ("model", "model"),
            ("OPENAI_MODEL", "model"),
            ("vision_model", "vision_model"),
            ("OPENAI_VISION_MODEL", "vision_model"),
            ("enabled", "enabled"),
            ("vision_gate_enabled", "vision_gate_enabled"),
        ):
            if k_src in obj and obj[k_src] not in (None, ""):
                out[k_dst] = obj[k_src]
        return out

    # 2. Try bare sk-... token
    if re.match(r"^sk-[A-Za-z0-9_\-]{12,}$", text):
        return {"api_key": text}

    # 3. Try .env / INI / TOML key=value lines
    out = {}
    key_map = {
        "openai_api_key": "api_key",
        "api_key": "api_key",
        "openai_base_url": "base_url",
        "base_url": "base_url",
        "openai_model": "model",
        "model": "model",
        "openai_vision_model": "vision_model",
        "vision_model": "vision_model",
        "enabled": "enabled",
        "vision_gate_enabled": "vision_gate_enabled",
    }
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if s.lower().startswith("export "):
            s = s[7:].strip()
        if "=" in s:
            k, v = s.split("=", 1)
            k_norm = k.strip().lower()
            v_clean = v.strip().strip("'\"")
            if k_norm in key_map and v_clean:
                dst = key_map[k_norm]
                if dst in ("enabled", "vision_gate_enabled"):
                    out[dst] = v_clean.lower() in ("1", "true", "yes", "on")
                else:
                    out[dst] = v_clean
    if not out:
        raise AIError("未能从配置文件中识别出 OPENAI_API_KEY / api_key 字段，请上传 JSON 或 .env 格式配置")
    return out


def save_ai_config(root: Path, body: dict) -> dict:
    """Save Super Admin AI configuration (supports form fields and/or uploaded `raw_config` text)."""
    cur = load_ai_config(root)
    updates = {}
    if body.get("raw_config"):
        updates.update(parse_uploaded_config_text(str(body["raw_config"])))

    for field in ("base_url", "model", "vision_model"):
        if field in body and str(body[field]).strip():
            updates[field] = str(body[field]).strip()
    for bfield in ("enabled", "vision_gate_enabled"):
        if bfield in body and isinstance(body[bfield], bool):
            updates[bfield] = body[bfield]
    if "api_key" in body and str(body["api_key"]).strip():
        updates["api_key"] = str(body["api_key"]).strip()
    if body.get("clear_key"):
        updates["api_key"] = ""

    cur.update(updates)
    cur["base_url"] = str(cur.get("base_url") or "https://api.openai.com/v1").strip().rstrip("/")
    if cur["base_url"].endswith("/chat/completions"):
        cur["base_url"] = cur["base_url"][: -len("/chat/completions")].rstrip("/")
    cur["model"] = str(cur.get("model") or "gpt-4o").strip()
    cur["vision_model"] = str(cur.get("vision_model") or cur["model"]).strip()
    cur["updated_at"] = datetime.now().isoformat(timespec="seconds")

    p = config_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cur, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return public_ai_status(root, is_owner=True)


def _chat_completion(ai_cfg: dict, messages: list[dict], model: str | None = None, max_tokens: int = 900, temperature: float = 0.25) -> str:
    api_key = (ai_cfg.get("api_key") or "").strip()
    if not api_key:
        raise AIError("超管尚未配置 OpenAI API Key，请先由超管在左侧「AI 引擎配置」中填入或导入密钥")
    base_url = (ai_cfg.get("base_url") or "https://api.openai.com/v1").rstrip("/")
    url = f"{base_url}/chat/completions"
    use_model = (model or ai_cfg.get("model") or "gpt-4o").strip()
    m_low = use_model.lower()
    is_nextgen = m_low.startswith(("o1", "o3", "o4", "gpt-5", "gpt-6"))

    payload: dict = {
        "model": use_model,
        "messages": messages,
    }
    # Next-gen / reasoning models (gpt-5, gpt-6.2-astra, o-series) use max_completion_tokens & include reasoning budget
    if is_nextgen:
        payload["max_completion_tokens"] = max(max_tokens * 3, 1024)
    else:
        payload["max_tokens"] = max_tokens
        payload["temperature"] = temperature

    def _send(body_dict: dict) -> str:
        req = urllib.request.Request(
            url,
            data=json.dumps(body_dict).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
                "User-Agent": "PeptidesAdBrain/2.1",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")

    timeout = int(ai_cfg.get("timeout_sec") or 60)
    try:
        raw = _send(payload)
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:600]
        # Auto-adapt if a compatible gateway expects max_tokens instead of max_completion_tokens (or vice versa)
        if exc.code == 400 and ("max_completion_tokens" in err_body or "max_tokens" in err_body or "temperature" in err_body):
            alt = {"model": use_model, "messages": messages}
            if "max_completion_tokens" in payload:
                alt["max_tokens"] = max_tokens
            else:
                alt["max_completion_tokens"] = max(max_tokens * 3, 1024)
            try:
                raw = _send(alt)
            except urllib.error.HTTPError as exc2:
                err2 = exc2.read().decode("utf-8", errors="replace")[:500]
                raise AIError(f"OpenAI 接口返回 HTTP {exc2.code}: {err2}") from None
        else:
            try:
                err_json = json.loads(err_body)
                msg = (err_json.get("error") or {}).get("message") or err_body
            except Exception:
                msg = err_body
            raise AIError(f"OpenAI 接口返回 HTTP {exc.code}: {msg}") from None
    except urllib.error.URLError as exc:
        raise AIError(f"无法连接 OpenAI 接口 ({base_url}): {exc.reason}") from None
    except TimeoutError:
        raise AIError(f"OpenAI 接口响应超时 (>{timeout}s)") from None

    try:
        data = json.loads(raw)
        content = data["choices"][0]["message"]["content"]
        if isinstance(content, list):
            return "\n".join(part.get("text", "") for part in content if isinstance(part, dict))
        return str(content or "").strip()
    except Exception as exc:
        raise AIError(f"OpenAI 响应格式异常: {exc}") from None


def test_connection(root: Path, override: dict | None = None) -> dict:
    ai_cfg = load_ai_config(root)
    if override:
        if override.get("raw_config"):
            ai_cfg.update(parse_uploaded_config_text(str(override["raw_config"])))
        for k in ("api_key", "base_url", "model", "vision_model"):
            if override.get(k) and str(override[k]).strip():
                ai_cfg[k] = str(override[k]).strip()
    t0 = time.perf_counter()
    reply = _chat_completion(
        ai_cfg,
        messages=[
            {"role": "system", "content": "Reply concisely in Simplified Chinese."},
            {"role": "user", "content": "请回复：Peptides Ad Brain V2.1 AI 引擎连通正常"},
        ],
        model=ai_cfg["model"],
        max_tokens=40,
    )
    ms = int(round((time.perf_counter() - t0) * 1000))
    return {"ok": True, "model": ai_cfg["model"], "latency_ms": ms, "reply": reply}


def _encode_image_for_vision(path: Path) -> str | None:
    """Validate and compress image to <= 1024px JPEG data URI; returns None if not a real decodable image."""
    try:
        from PIL import Image

        with Image.open(path) as im:
            rgb = im.convert("RGB")
            rgb.thumbnail((1024, 1024))
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=85)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"
    except Exception:
        return None


def audit_creative_vision(cfg, path: Path) -> dict | None:
    """Run OpenAI Multimodal Vision pre-audit on a creative image when Vision Gate is enabled & configured.

    Returns None when AI/Vision is not configured or `path` is not a decodable image.
    """
    ai_cfg = load_ai_config(cfg.root)
    if not (ai_cfg.get("enabled") and ai_cfg.get("vision_gate_enabled") and ai_cfg.get("api_key")):
        return None
    data_uri = _encode_image_for_vision(path)
    if not data_uri:
        return None

    sys_prompt = cfg.domain.get("vision_audit_prompt_template") or (
        "你是严格的跨境多肽独立站 Meta 防炸户多模态预审专家。"
    )
    instruction = (
        f"{sys_prompt}\n\n"
        "请仔细审阅这张待上传的 Meta 广告图片（包括瓶身贴纸文字、背景器械、人体特征及画面文案），"
        "严格只输出一段合法 JSON（不要加 Markdown 代码块），字段如下：\n"
        '{"verdict": "pass" 或 "block", "risk_items": ["命中的违规点"], "summary": "画面元素简述", "remediation": "具体中文改图指导"}'
    )
    raw = _chat_completion(
        ai_cfg,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": instruction},
                    {"type": "image_url", "image_url": {"url": data_uri, "detail": "low"}},
                ],
            }
        ],
        model=ai_cfg.get("vision_model") or ai_cfg["model"],
        max_tokens=350,
    )
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE)
    try:
        parsed = json.loads(cleaned)
    except ValueError:
        m = re.search(r"\{.*\}", cleaned, re.DOTALL)
        parsed = json.loads(m.group(0)) if m else {"verdict": "pass", "summary": cleaned[:200], "risk_items": [], "remediation": ""}
    verdict = str(parsed.get("verdict", "pass")).lower().strip()
    return {
        "blocked": verdict in ("block", "fail", "reject", "blocked"),
        "risk_items": parsed.get("risk_items") or [],
        "summary": str(parsed.get("summary") or ""),
        "remediation": str(parsed.get("remediation") or ""),
        "model": ai_cfg.get("vision_model") or ai_cfg["model"],
    }


def _site_context_snapshot(cfg, con, buyer_id: str) -> dict:
    """Extract compact, scrubbed, high-signal site facts for AI analysis (strictly single-site scoped)."""
    from . import webdata

    folder = webdata.latest_folder(cfg)
    buyer = cfg.buyer(buyer_id)
    as_of_hint = folder.name if folder else datetime.now().date().isoformat()
    snap: dict = {
        "buyer_id": buyer.id,
        "buyer_name": buyer.label,
        "site": buyer.site,
        "experience": buyer.experience,
        "persona": buyer.persona,
        "site_cap_usd": cfg.site_cap_for(buyer.id, as_of_hint),
    }
    if folder:
        f_zh = folder / "zh" / f"{buyer.id}.facts.json"
        f_en = folder / f"{buyer.id}.facts.json"
        target = f_zh if f_zh.exists() else f_en
        if target.exists():
            facts = json.loads(target.read_text(encoding="utf-8"))
            snap.update(
                {
                    "as_of": facts.get("as_of"),
                    "stage": facts.get("stage"),
                    "tracking_health": (facts.get("tracking") or {}).get("health"),
                    "economics": facts.get("econ"),
                    "d7_metrics": (facts.get("windows") or {}).get("d7"),
                    "d3_metrics": (facts.get("windows") or {}).get("d3"),
                    "peptides_profit": facts.get("peptides_profit"),
                    "checkout_breaker": (facts.get("funnel") or {}).get("checkout_breaker"),
                    "budget_plan_totals": (facts.get("plan") or {}).get("totals"),
                    "campaigns": [
                        {
                            "name": c.get("name"),
                            "mode": c.get("mode"),
                            "cap": c.get("cap"),
                            "current_total": c.get("current_total"),
                            "proposed_total": c.get("proposed_total"),
                            "adsets": [
                                {
                                    "name": r.get("name"),
                                    "action": r.get("action"),
                                    "current": r.get("current"),
                                    "proposed": r.get("proposed"),
                                    "spend7": r.get("spend7"),
                                    "purchases7": r.get("purchases7"),
                                    "roas7": r.get("roas7"),
                                    "reason": r.get("reason"),
                                }
                                for r in (c.get("rows") or [])[:8]
                            ],
                        }
                        for c in ((facts.get("plan") or {}).get("campaigns") or [])
                    ],
                    "top_recommendations": [
                        {"rule": r.get("rule"), "priority": r.get("priority"), "title": r.get("title"), "why": r.get("why")}
                        for r in (facts.get("recs") or [])[:8]
                    ],
                }
            )
    return snap


def _team_context_snapshot(cfg, con) -> dict:
    return {
        "platform": cfg.domain.get("platform_name", "Peptides Ad Brain V2.1"),
        "vip_threshold_usd": cfg.domain.get("vip_order_threshold_usd", 600.0),
        "payment_risk_deductions": cfg.domain.get("payment_risk_deductions"),
        "sites": [_site_context_snapshot(cfg, con, b.id) for b in cfg.buyers],
    }


def _persist_analyst_notes(brief_path: Path, markdown_notes: str) -> None:
    if not brief_path.exists():
        return
    txt = brief_path.read_text(encoding="utf-8")
    marker = "\n## Analyst notes (Claude)"
    idx = txt.find(marker)
    if idx != -1:
        txt = txt[:idx].rstrip()
    updated = f"{txt.rstrip()}\n\n## Analyst notes (Claude)\n\n{markdown_notes.strip()}\n"
    brief_path.write_text(updated, encoding="utf-8")


def generate_site_brief(cfg, con, buyer_id: str) -> dict:
    """Generate AI Chief Strategist review for `buyer_id` and persist into `Analyst notes (Claude)`."""
    from . import webdata

    ai_cfg = load_ai_config(cfg.root)
    if not ai_cfg.get("enabled"):
        raise AIError("超管已暂停 AI 引擎共享开关")
    ctx = _site_context_snapshot(cfg, con, buyer_id)
    sys_msg = (
        "你是 Peptides Ad Brain V2.1 的首席跨境多肽 Meta 投放增长架构师与投手带教导师。"
        "请严格遵循以下实战铁律输出复盘（使用纯正跨境多肽实战简体中文 Markdown，精炼狠辣，不超过 380 字）：\n"
        "1. 绝不建议突破 site_cap 总预算硬上限，单次扩量绝不超过 +20%，编辑冷却期未满严禁乱改；\n"
        "2. 结合真实净利 POAS（已扣通道7.5%+拒付2.5%）、$600+ B2B 诊所混批大单、美本 US vs 波多黎各 PR 剪刀差与收银台 Pending 熔断状态研判；\n"
        "3. 针对该投手的性格画像（persona）点破其最容易犯的操作误区，并最后用加粗给出【今日唯一核心动作】。"
    )
    user_msg = f"以下是站点 `{ctx['site']}`（投手：{ctx['buyer_name']}）的最新结构化诊断数据：\n```json\n{json.dumps(ctx, ensure_ascii=False)}\n```\n请输出今日 AI 首席操盘官深度复盘："
    reply = _chat_completion(ai_cfg, [{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}], max_tokens=750)

    folder = webdata.latest_folder(cfg)
    if folder:
        _persist_analyst_notes(folder / f"{buyer_id}.md", reply)
        _persist_analyst_notes(folder / "zh" / f"{buyer_id}.md", reply)
    return {"ok": True, "buyer": buyer_id, "markdown": reply, "model": ai_cfg["model"]}


def ask_copilot(cfg, con, question: str, target: str) -> dict:
    """Answer an interactive tactical question using real site or team data (`target` is `b1..bM` or `'team'`)."""
    ai_cfg = load_ai_config(cfg.root)
    if not ai_cfg.get("enabled"):
        raise AIError("超管已暂停 AI 引擎共享开关")
    q = (question or "").strip()
    if not q:
        raise AIError("请输入你要咨询的操盘问题")

    ctx = _team_context_snapshot(cfg, con) if target == "team" else _site_context_snapshot(cfg, con, target)
    sys_msg = (
        "你是 Peptides Ad Brain V2.1 的多肽独立站 Meta 投放总参谋（全员共享 AI 大脑）。"
        "请基于传入的站点真实经营数据回答老板或投手的问题，要求：\n"
        "1. 纯正跨境多肽实战简体中文，直接给可执行结论与数字依据，不讲空话套话；\n"
        "2. 若涉及广告文案/素材建议，必须严守 Meta 防炸 BM 安检门红线（严禁露出受控多肽英文原名、针管注射器、皮下剂量或减重身材对比，统一用盲标代号如 GLP-3 / Research Kit、Janoshik 99%+ COA 编码、满 $600 诊所阶梯混批与美东/美西/波多黎各 48h 本土直发）；\n"
        "3. 严守单站预算上限 site_cap 与单次扩量 <= +20% 铁律。"
    )
    user_msg = f"当前数据上下文：\n```json\n{json.dumps(ctx, ensure_ascii=False)}\n```\n\n提问：{q}"
    answer = _chat_completion(ai_cfg, [{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}], max_tokens=850)
    return {"ok": True, "target": target, "answer": answer, "model": ai_cfg["model"]}
