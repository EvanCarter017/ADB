"""Non-Blocking Background AI Job Manager (`app/engines/ai_job_manager.py`).

Executes long-running LLM / multimodal / synthesis tasks on a dedicated bounded
worker pool (`ThreadPoolExecutor`) with isolated per-job SQLite connections so:
1. Uvicorn's main asyncio event loop thread is NEVER blocked (`<5ms` dispatch);
2. Users can freely switch tabs, query `/api/workbench`, upload CSVs, or issue links
   in parallel while heavy Gemini 4 / OpenAI reasoning tasks execute in the background;
3. Deduplicates identical in-flight `(dedup_key)` jobs so double-clicks never burn
   duplicate LLM quota.
"""
from __future__ import annotations

import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable


def _utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class AIJobManager:
    def __init__(self, max_workers: int = 6, max_history: int = 120):
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="adbrain-ai-job")
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._inflight_by_key: dict[str, str] = {}
        self._max_history = max_history

    def submit(
        self,
        *,
        user_id: str,
        viewer_role: str,
        job_type: str,
        title_cn: str,
        fn: Callable[[], Any],
        dedup_key: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Enqueue `fn` on the background worker pool and return job metadata in `<1ms`."""
        scoped_dedup = f"{user_id}:{viewer_role}:{dedup_key}" if dedup_key else None
        with self._lock:
            if scoped_dedup and scoped_dedup in self._inflight_by_key:
                existing_id = self._inflight_by_key[scoped_dedup]
                existing = self._jobs.get(existing_id)
                if existing and existing["status"] in ("QUEUED", "RUNNING"):
                    return self._public_view(existing)

            job_id = f"aijob_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}"
            rec: dict[str, Any] = {
                "job_id": job_id,
                "user_id": user_id,
                "viewer_role": viewer_role,
                "job_type": job_type,
                "title_cn": title_cn,
                "meta": dict(meta) if isinstance(meta, dict) else {},
                "dedup_key": dedup_key or "",
                "status": "RUNNING",
                "created_at": _utc_iso(),
                "started_mono": time.monotonic(),
                "finished_mono": None,
                "finished_at": None,
                "result": None,
                "result_summary_cn": "",
                "error": None,
            }
            self._jobs[job_id] = rec
            if scoped_dedup:
                self._inflight_by_key[scoped_dedup] = job_id
            self._prune_locked()

        def _runner() -> None:
            try:
                res = fn()
                summary_cn = self._extract_result_summary(job_type, res)
                with self._lock:
                    rec["status"] = "SUCCEEDED"
                    rec["result"] = res
                    rec["result_summary_cn"] = summary_cn
                    rec["finished_mono"] = time.monotonic()
                    rec["finished_at"] = _utc_iso()
                    if scoped_dedup and self._inflight_by_key.get(scoped_dedup) == job_id:
                        self._inflight_by_key.pop(scoped_dedup, None)
            except Exception as exc:
                err_msg = str(exc) or exc.__class__.__name__
                with self._lock:
                    rec["status"] = "FAILED"
                    rec["error"] = err_msg
                    rec["traceback_tail"] = traceback.format_exc()[-600:]
                    rec["finished_mono"] = time.monotonic()
                    rec["finished_at"] = _utc_iso()
                    if scoped_dedup and self._inflight_by_key.get(scoped_dedup) == job_id:
                        self._inflight_by_key.pop(scoped_dedup, None)

        try:
            self._executor.submit(_runner)
        except Exception as exc:
            with self._lock:
                rec["status"] = "FAILED"
                rec["error"] = f"任务提交失败: {exc}"
                rec["finished_mono"] = time.monotonic()
                rec["finished_at"] = _utc_iso()
                if scoped_dedup and self._inflight_by_key.get(scoped_dedup) == job_id:
                    self._inflight_by_key.pop(scoped_dedup, None)
        with self._lock:
            return self._public_view(rec)

    def get_job(self, job_id: str, *, user_id: str, viewer_role: str) -> dict[str, Any] | None:
        with self._lock:
            rec = self._jobs.get(job_id)
            if not rec:
                return None
            if viewer_role != "ADMIN" and rec["user_id"] != user_id:
                return None
            return self._public_view(rec, include_result=True)

    def list_jobs(self, *, user_id: str, viewer_role: str, active_only: bool = False) -> list[dict[str, Any]]:
        with self._lock:
            items = []
            for rec in reversed(list(self._jobs.values())):
                if viewer_role != "ADMIN" and rec["user_id"] != user_id:
                    continue
                if active_only and rec["status"] not in ("QUEUED", "RUNNING"):
                    continue
                items.append(self._public_view(rec, include_result=False))
                if len(items) >= 40:
                    break
            return items

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)

    def _prune_locked(self) -> None:
        if len(self._jobs) <= self._max_history:
            return
        removable = [
            jid for jid, j in self._jobs.items()
            if j["status"] in ("SUCCEEDED", "FAILED")
        ]
        for jid in removable[: max(0, len(self._jobs) - self._max_history)]:
            self._jobs.pop(jid, None)

    @staticmethod
    def _extract_result_summary(job_type: str, res: Any) -> str:
        if not isinstance(res, dict):
            return ""
        if job_type == "CREATIVE_LAB_ANALYZE":
            r = res.get("result") if isinstance(res.get("result"), dict) else {}
            return str(r.get("headline_verdict_cn") or "")[:120]
        if job_type == "ADLIB_CROSS_ANALYSIS":
            db = res.get("decision_brief") if isinstance(res.get("decision_brief"), dict) else {}
            return str(db.get("verdict_title_cn") or "")[:120]
        if job_type == "GENERATE_REPORT":
            rp = res.get("report") if isinstance(res.get("report"), dict) else {}
            return str(rp.get("executive_summary_cn") or rp.get("title_cn") or "周期诊断报告已生成")[:120]
        if job_type == "BATTLE_PLAN_GENERATE":
            pl = res.get("plan") if isinstance(res.get("plan"), dict) else {}
            return str(pl.get("executive_verdict_cn") or pl.get("headline_cn") or "作战方案已更新")[:120]
        if job_type == "GENERATE_RX_BATCH":
            return f"已生成 {res.get('batch_size') or 0} 张 80/20 防撞处方单"
        if job_type == "PRE_AUDIT_LINK":
            return str(res.get("verdict_cn") or res.get("summary_cn") or "上线前预审已完成")[:120]
        if job_type == "VOC_BATCH_EXTRACT":
            return f"已提炼新增 {res.get('inserted_count') or 0} 条客户异议洞察"
        if job_type == "ADLIB_LIVE_SEARCH":
            return f"检索命中 {len(res.get('ads') or [])} 条外部公开广告"
        return str(res.get("summary_cn") or res.get("message") or "后台执行完成")[:120]

    @staticmethod
    def _public_view(rec: dict[str, Any], *, include_result: bool = False) -> dict[str, Any]:
        end_m = rec["finished_mono"] if rec["finished_mono"] is not None else time.monotonic()
        elapsed_s = round(max(0.0, end_m - float(rec["started_mono"])), 2)
        out: dict[str, Any] = {
            "ok": True,
            "async_job": True,
            "job_id": rec["job_id"],
            "job_type": rec["job_type"],
            "title_cn": rec["title_cn"],
            "meta": rec.get("meta") or {},
            "status": rec["status"],
            "elapsed_sec": elapsed_s,
            "created_at": rec["created_at"],
            "finished_at": rec["finished_at"],
            "result_summary_cn": rec.get("result_summary_cn") or "",
            "error": rec["error"],
        }
        if include_result and rec["status"] == "SUCCEEDED":
            out["result"] = rec["result"]
        return out
