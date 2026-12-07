#!/usr/bin/env python3
"""Sync config/halls.json from the R&DE hours page and linked holiday schedules.

    make hours-sync
    uv run python scripts/sync_hours.py --dry-run
    uv run python scripts/sync_hours.py --force --llm claude
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bsdm import hours as hourslib  # noqa: E402
from bsdm import hours_sync  # noqa: E402
from bsdm.llm import LLMError, Unavailable, pick as pick_llm  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--dry-run", action="store_true",
                    help="parse and report changes without writing config/halls.json or snapshot")
    ap.add_argument("--force", action="store_true",
                    help="sync even when data/hours_snapshot.json reports no change")
    ap.add_argument("--llm", choices=["auto", "gemini", "claude"], default="auto",
                    help="LLM backend: auto uses Gemini API (default: auto)")
    args = ap.parse_args(argv)

    snapshot_path = ROOT / "data" / "hours_snapshot.json"
    check = hourslib.check(snapshot_path, write_first=False)
    if not args.force and not check["first_run"] and not check["changed"]:
        print("Hours page and holiday schedules unchanged.")
        return 0

    client = pick_llm(args.llm, role="hours")
    if not client.available():
        print("Error: LLM backend unavailable (set GEMINI_API_KEY or pass --llm claude).",
              file=sys.stderr)
        return 1

    try:
        res = hours_sync.sync(ROOT, check["bundle"], client, dry_run=args.dry_run)
    except (Unavailable, LLMError) as exc:
        print(f"Error syncing hours: {exc}", file=sys.stderr)
        return 1

    changed = res["changed_halls"]
    if args.dry_run:
        if changed:
            print(f"Dry run: would update {len(changed)} hall(s): {', '.join(changed)}")
        else:
            print("Dry run: schedules already match R&DE sources.")
        return 0

    hourslib.check(snapshot_path, update=True, bundle=check["bundle"])
    if changed:
        print(f"Updated config/halls.json ({', '.join(changed)}) and hours_snapshot.json.")
    else:
        print("No schedule changes; hours_snapshot.json updated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
