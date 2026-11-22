"""CLI entry point for automated external competitor ad intelligence V2 (`python -m app.intel_cli run`)."""
from __future__ import annotations

import argparse
import json
import sys

from .db.schema import connect_db, init_schema
from .ingestors.intel_scraper import (
    purge_dirty_intel_records,
    reanalyze_existing_intel_creatives,
    run_collection_pipeline,
)
from .settings import load_settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Peptides Ad Brain External Competitor Intelligence CLI V2")
    sub = parser.add_subparsers(dest="cmd")
    run_p = sub.add_parser("run", help="Run V2 global ALL external ad collection, funnel penetration & SKU-bound AI tagging")
    run_p.add_argument("--max-keywords", type=int, default=0, help="Optional cap on keywords scanned")
    run_p.add_argument("--max-ads", type=int, default=0, help="Optional cap on max ads per keyword")
    run_p.add_argument("--clean-first", action="store_true", help="Purge dirty records & restore genuine factory rows before running")
    run_p.add_argument("--reanalyze-existing", action="store_true", help="Re-run V2 funnel probe + SKU AI breakdown on existing rows first")
    sub.add_parser("clean", help="Purge dirty skincare/pet/Alibaba records & restore genuine peptide records")
    sub.add_parser("reanalyze", help="Re-run V2 funnel penetration & SKU-bound AI tagging on existing active gallery items")
    args = parser.parse_args(argv)

    if args.cmd not in ("run", "clean", "reanalyze"):
        parser.print_help()
        return 1

    settings = load_settings()
    con = connect_db(settings.db_path)
    clean_res = None
    reanalyze_res = None
    try:
        init_schema(con)
        if args.cmd == "clean" or getattr(args, "clean_first", False):
            clean_res = purge_dirty_intel_records(settings, con)
            if args.cmd == "clean":
                print(json.dumps(clean_res, ensure_ascii=False, indent=2))
                return 0
        if args.cmd == "reanalyze" or getattr(args, "reanalyze_existing", False):
            reanalyze_res = reanalyze_existing_intel_creatives(settings, con)
            if args.cmd == "reanalyze":
                print(json.dumps(reanalyze_res, ensure_ascii=False, indent=2))
                return 0
    finally:
        con.close()

    res = run_collection_pipeline(
        settings,
        trigger_source="cli",
        max_keywords_limit=args.max_keywords if args.max_keywords > 0 else None,
        max_ads_override=args.max_ads if args.max_ads > 0 else None,
    )
    if clean_res is not None:
        res["clean_summary"] = clean_res
    if reanalyze_res is not None:
        res["reanalyze_summary"] = reanalyze_res
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 2


if __name__ == "__main__":
    sys.exit(main())
