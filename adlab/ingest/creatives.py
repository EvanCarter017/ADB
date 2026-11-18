"""Creative files (images / videos): filed under creatives/<buyer>/ and linked to ads by creative code."""
from __future__ import annotations

import shutil
from pathlib import Path

from ..i18n import _
from ..naming import code_from_filename

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


def load(cfg, con, buyer, path: Path, sha: str, now, res) -> None:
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
    target = folder / path.name
    if target.exists():
        target = folder / f"{path.stem}_{sha[:6]}{path.suffix}"
    shutil.move(str(path), str(target))
    code = code_from_filename(target.name)
    media = "image" if target.suffix.lower() in IMAGE_EXT else "video"
    con.execute(
        "INSERT OR REPLACE INTO creative_assets (buyer_id, filename, code, path, media_type, sha, first_seen) "
        "VALUES (?,?,?,?,?,?,?)",
        (buyer.id, target.name, code, str(target.relative_to(cfg.root)), media, sha, now.date().isoformat()),
    )
    res.rows = 1
    # `media` is what the database keeps; the verdict is a whole sentence for each case
    if code:
        res.message = (_("image stored, linked to creative code {code}", code=code) if media == "image"
                       else _("video stored, linked to creative code {code}", code=code))
    else:
        res.message = _("image stored") if media == "image" else _("video stored")
        res.warnings.append(_(
            "The file name does not start with a creative code (e.g. C012_...). It is stored, but cannot be linked "
            "to ads automatically. Rename and re-upload, or follow docs/03-naming-and-utm.md."
        ))
