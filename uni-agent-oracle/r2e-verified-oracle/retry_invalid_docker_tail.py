#!/usr/bin/env python3
"""Retry only Docker tail rows whose pytest output could not be parsed."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from run_batched_oracle import DATA, ROOT, atomic_json, run_batch
from summarize_results import summarize


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True, help="Exclusive row index")
    parser.add_argument("--concurrency", type=int, default=17)
    args = parser.parse_args()
    original_dir = ROOT / "docker-tail-batches" / f"{args.start:04d}-{args.end - 1:04d}"
    original_path = original_dir / "results.json"
    original = json.loads(original_path.read_text(encoding="utf-8"))
    rows = original["results"]
    if len(rows) != args.end - args.start:
        raise ValueError("Original batch length does not match row range")
    retry_offsets = [
        i for i, row in enumerate(rows)
        if not row.get("eval_report", {}).get("found_eval_status", False)
    ]
    if not retry_offsets:
        print("No unparseable results remain")
        return
    all_tasks = pq.read_table(DATA)
    selected = all_tasks.take(pa.array([args.start + i for i in retry_offsets]))
    retry_root = ROOT / "docker-tail-retries" / f"{args.start:04d}-{args.end - 1:04d}"
    run_batch(selected, 0, len(retry_offsets), args.concurrency, retry_root, ROOT / "stop-docker-tail-after-batch")
    retry_path = retry_root / f"0000-{len(retry_offsets) - 1:04d}" / "results.json"
    retry_rows = json.loads(retry_path.read_text(encoding="utf-8"))["results"]
    expected_ids = {rows[i]["instance_id"] for i in retry_offsets}
    retry_by_id = {row["instance_id"]: row for row in retry_rows}
    if len(retry_by_id) != len(retry_rows) or set(retry_by_id) != expected_ids:
        raise ValueError("Retry result IDs do not match the original invalid rows")
    backup = original_dir / "results-before-retry.json"
    if not backup.exists():
        shutil.copy2(original_path, backup)
    replaced = 0
    for i in retry_offsets:
        retry_row = retry_by_id[rows[i]["instance_id"]]
        if retry_row.get("eval_report", {}).get("found_eval_status", False):
            rows[i] = retry_row
            replaced += 1
    atomic_json(original_path, original)
    summary = summarize(original_path, args.end - args.start)
    atomic_json(original_dir / "summary.json", summary)
    print(f"Retried {len(retry_offsets)}; valid replacements={replaced}; passed={summary['passed']}; failed={summary['failed']}")


if __name__ == "__main__":
    main()
