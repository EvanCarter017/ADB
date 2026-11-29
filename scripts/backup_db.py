#!/usr/bin/env python3
"""WAL-safe online SQLite backup & integrity-check CLI for Peptides Ad Brain (`scripts/backup_db.py`).

Uses Python's native `sqlite3.Connection.backup()` API so live WAL-mode databases can be backed up
safely while `uvicorn` is actively serving LAN traffic, then runs `PRAGMA integrity_check` on the
backup snapshot and rotates older snapshots beyond `--keep`.

Usage:
    .venv\\Scripts\\python.exe scripts/backup_db.py
    .venv\\Scripts\\python.exe scripts/backup_db.py --keep 14 --dest-dir data/backups
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def backup_sqlite_online(
    src_db: Path,
    dest_dir: Path,
    *,
    keep: int = 7,
    tag: str = "",
) -> dict[str, object]:
    src = Path(src_db).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Source SQLite database not found: {src}")

    out_dir = Path(dest_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
    clean_tag = "".join(ch for ch in (tag or "") if ch.isalnum() or ch in ("-", "_"))[:24]
    suffix = f"_{clean_tag}" if clean_tag else ""
    dest_file = out_dir / f"{src.stem}_{ts}{suffix}.sqlite"
    tmp_file = out_dir / f".{dest_file.name}.tmp"

    src_con = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True, timeout=30.0)
    dst_con = sqlite3.connect(str(tmp_file), timeout=30.0)
    try:
        src_con.backup(dst_con)
        dst_con.commit()
    finally:
        dst_con.close()
        src_con.close()

    # Verify backup integrity before promoting
    chk_con = sqlite3.connect(str(tmp_file), timeout=30.0)
    try:
        chk_rows = chk_con.execute("PRAGMA integrity_check").fetchall()
        chk_ok = len(chk_rows) == 1 and str(chk_rows[0][0]).lower() == "ok"
        if not chk_ok:
            raise RuntimeError(f"Backup integrity check failed: {chk_rows[:5]}")
        table_cnt = int(
            chk_con.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            ).fetchone()[0]
        )
    finally:
        chk_con.close()

    tmp_file.replace(dest_file)
    size_bytes = dest_file.stat().st_size

    # Rotate oldest snapshots beyond `keep`
    pruned: list[str] = []
    if keep > 0:
        snaps = sorted(
            out_dir.glob(f"{src.stem}_*.sqlite"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old in snaps[keep:]:
            try:
                old.unlink()
                pruned.append(old.name)
            except OSError:
                pass

    return {
        "ok": True,
        "source": str(src),
        "backup_path": str(dest_file),
        "size_bytes": size_bytes,
        "table_count": table_cnt,
        "integrity_check": "ok",
        "pruned_count": len(pruned),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Online WAL-safe SQLite backup & integrity verifier")
    parser.add_argument("--db-path", default=str(REPO_ROOT / "data" / "ad_brain_v3.sqlite"))
    parser.add_argument("--dest-dir", default=str(REPO_ROOT / "data" / "backups"))
    parser.add_argument("--keep", type=int, default=7, help="Number of recent backups to retain (0 = unlimited)")
    parser.add_argument("--tag", default="", help="Optional label appended to backup filename")
    args = parser.parse_args(argv)

    res = backup_sqlite_online(Path(args.db_path), Path(args.dest_dir), keep=args.keep, tag=args.tag)
    print(
        f"[OK] Online backup verified: {res['backup_path']} "
        f"({int(res['size_bytes']) / 1024:.1f} KB, {res['table_count']} tables, integrity=ok, pruned={res['pruned_count']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
