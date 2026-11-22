"""Creative files (images / videos): 3-second Anti-Ban BM gate + cross-site pHash check + filing."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from .. import compliance_gate
from ..i18n import _
from ..naming import code_from_filename

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


def load(cfg, con, buyer, path: Path, sha: str, now, res) -> None:
    from . import IngestError

    folder = cfg.creatives / buyer.id
    folder.mkdir(parents=True, exist_ok=True)
    same = con.execute(
        "SELECT filename FROM creative_assets WHERE buyer_id=? AND sha=?", (buyer.id, sha)
    ).fetchone()
    if same:
        res.status = "duplicate"
        res.message = _("same file already stored as {filename} - skipped", filename=same["filename"])
        path.unlink()
        return

    media = "image" if path.suffix.lower() in IMAGE_EXT else "video"
    md5_hex, phash_hex = None, None
    compliance_status = "ok"
    compliance_notes = ""

    if media == "image":
        audit = compliance_gate.audit_creative_upload(cfg, con, buyer.id, path)
        md5_hex = audit["md5"]
        phash_hex = audit["phash"]
        if audit["blocked"]:
            raise IngestError(audit["message"])
        if audit["violations"]:
            compliance_status = "warn"
            compliance_notes = json.dumps(audit["violations"], ensure_ascii=False)
    else:
        # Video files: scan filename & sidecar text against hot-reloaded compliance rules
        v_hits = compliance_gate.scan_text_violations(cfg.root, compliance_gate.extract_creative_text(path))
        if v_hits:
            details = "；".join(f"命中【{v['id']}】'{v['match']}'（整改：{v['suggest']}）" for v in v_hits)
            raise IngestError(f"🚨 防炸 BM 视频安检红灯拦截！{details}")

    target = folder / path.name
    if target.exists():
        target = folder / f"{path.stem}_{sha[:6]}{path.suffix}"
    shutil.move(str(path), str(target))
    code = code_from_filename(target.name)
    con.execute(
        "INSERT OR REPLACE INTO creative_assets "
        "(buyer_id, filename, code, path, media_type, sha, md5, phash, compliance_status, compliance_notes, first_seen) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            buyer.id,
            target.name,
            code,
            str(target.relative_to(cfg.root)),
            media,
            sha,
            md5_hex,
            phash_hex,
            compliance_status,
            compliance_notes,
            now.date().isoformat(),
        ),
    )
    res.rows = 1
    if code:
        res.message = (
            _("image stored, linked to creative code {code}", code=code)
            if media == "image"
            else _("video stored, linked to creative code {code}", code=code)
        )
    else:
        res.message = _("image stored") if media == "image" else _("video stored")
        res.warnings.append(
            _(
                "The file name does not start with a creative code (e.g. C012_...). It is stored, but cannot be linked "
                "to ads automatically. Rename and re-upload, or follow docs/03-naming-and-utm.md."
            )
        )
