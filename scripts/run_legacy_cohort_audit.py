"""Run lossless legacy 4-cohort migration on `data/ad_brain_v3.sqlite` and output the structured audit report."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db.schema import connect_db, init_schema
from app.ingestors.legacy_archive_importer import reconcile_and_migrate_workspace_legacy_data
from app.settings import load_settings


def main() -> None:
    settings = load_settings(ROOT)
    con = connect_db(settings.db_path)
    try:
        init_schema(con)
        audit = reconcile_and_migrate_workspace_legacy_data(settings, con)
        print(json.dumps(audit, ensure_ascii=False, indent=2))
    finally:
        con.close()


if __name__ == "__main__":
    main()
