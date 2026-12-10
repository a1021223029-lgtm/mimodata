#!/usr/bin/env python3
"""Run the last R2E rows on Docker while E2B handles the middle range."""

from __future__ import annotations

import argparse
import fcntl
import json
import shutil
import time
from pathlib import Path

import pyarrow.parquet as pq

from run_batched_oracle import DATA, ROOT, PullRateLimited, StopRequested, atomic_json, run_batch

START = 4096
END = 4517
STOP_FILE = ROOT / "stop-docker-tail-after-batch"


def progress(batch_size: int = 32) -> dict:
    root = ROOT / "docker-tail-batches"
    completed = passed = failed = 0
    for start in range(START, END, batch_size):
        end = min(start + batch_size, END)
        result_path = root / f"{start:04d}-{end - 1:04d}" / "results.json"
        if not result_path.exists():
            continue
        rows = json.loads(result_path.read_text(encoding="utf-8"))["results"]
        if len(rows) != end - start:
            raise ValueError(f"Incomplete Docker tail batch: {result_path}")
        completed += len(rows)
        passed += sum(float(row.get("reward") or 0) >= 1 for row in rows)
        failed += sum(float(row.get("reward") or 0) < 1 for row in rows)
    result = {"start_index": START, "end_index": END, "completed": completed,
              "passed": passed, "failed": failed}
    atomic_json(ROOT / "docker-tail-progress.json", result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--concurrency", type=int, default=32)
    parser.add_argument("--min-free-gib", type=int, default=80)
    args = parser.parse_args()
    if args.batch_size < 1 or not 1 <= args.concurrency <= args.batch_size:
        parser.error("Require 1 <= concurrency <= batch-size")
    if pq.ParquetFile(DATA).metadata.num_rows != END:
        raise ValueError("Expected 4517 prepared R2E tasks")
    root = ROOT / "docker-tail-batches"
    root.mkdir(exist_ok=True)
    with (ROOT / "docker-tail.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        settings = {"start_index": START, "end_index": END, "batch_size": args.batch_size}
        settings_path = ROOT / "docker-tail-settings.json"
        if settings_path.exists() and json.loads(settings_path.read_text(encoding="utf-8")) != settings:
            raise ValueError("Existing Docker tail uses different settings")
        atomic_json(settings_path, settings)
        table = pq.read_table(DATA)
        for start in range(START, END, args.batch_size):
            end = min(start + args.batch_size, END)
            directory = root / f"{start:04d}-{end - 1:04d}"
            if (directory / "results.json").exists():
                continue
            if STOP_FILE.exists():
                print(f"Checkpoint requested; stopping before Docker rows {start}-{end - 1}", flush=True)
                break
            free_gib = shutil.disk_usage("/").free / (1024 ** 3)
            if free_gib < args.min_free_gib:
                raise RuntimeError(f"Only {free_gib:.1f} GiB free")
            while True:
                try:
                    run_batch(table, start, end, args.concurrency, root, STOP_FILE)
                    break
                except PullRateLimited as exc:
                    print(f"{exc}; retrying after quota recovers", flush=True)
                    time.sleep(300)
                except StopRequested as exc:
                    print(str(exc), flush=True)
                    print(f"Final Docker tail progress: {progress(args.batch_size)}", flush=True)
                    return
            print(f"Docker tail progress: {progress(args.batch_size)}", flush=True)
        print(f"Final Docker tail progress: {progress(args.batch_size)}", flush=True)


if __name__ == "__main__":
    main()
