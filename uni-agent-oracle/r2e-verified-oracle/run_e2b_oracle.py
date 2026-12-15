#!/usr/bin/env python3
"""Resume filtered R2E Oracle tasks on E2B after completed Docker batches."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import subprocess
import time
from pathlib import Path

import pyarrow.parquet as pq

from summarize_results import summarize

ROOT = Path("/tmp/r2e-oracle-verified")
PACKAGE = Path("/home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle")
CHECKOUT = Path("/home/chushi/uni-agent-r2e-57968542")
PYTHON = Path("/home/chushi/r2e-oracle-venv/bin/python")
DATA = ROOT / "data/r2e_verified_dedup_uni_agent.parquet"
CONFIG = PACKAGE / "oracle-e2b.yaml"
RUNNER = PACKAGE / "parallel_infer_api.py"
KEY_FILE = Path("/home/chushi/.config/e2b/api_key")
STOP_FILE = ROOT / "stop-e2b-after-batch"


def write_json(path: Path, value: object) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def batch_dir(root: Path, start: int, end: int) -> Path:
    return root / f"{start:04d}-{end - 1:04d}"


def progress(root: Path, start_index: int, total: int, batch_size: int, end_index: int = 4096) -> dict:
    docker = json.loads((ROOT / "full-batched-summary.json").read_text(encoding="utf-8"))
    if docker["completed"] != start_index:
        raise ValueError("Docker completion count differs from E2B start index")
    tail_path = ROOT / "docker-tail-progress.json"
    tail = json.loads(tail_path.read_text(encoding="utf-8")) if tail_path.exists() else {
        "completed": 0, "passed": 0, "failed": 0,
    }
    completed = passed = failed = docker_middle_completed = 0
    for start in range(start_index, end_index, batch_size):
        end = min(start + batch_size, end_index)
        result_path = batch_dir(root, start, end) / "results.json"
        if not result_path.exists():
            continue
        rows = json.loads(result_path.read_text(encoding="utf-8"))["results"]
        if len(rows) != end - start:
            raise ValueError(f"Incomplete batch: {result_path}")
        completed += len(rows)
        if (batch_dir(root, start, end) / "backend.json").exists():
            docker_middle_completed += len(rows)
        passed += sum(float(row.get("reward") or 0) >= 1 for row in rows)
        failed += sum(float(row.get("reward") or 0) < 1 for row in rows)
    result = {
        "expected": total,
        "completed": start_index + completed + tail["completed"],
        "passed": docker["passed"] + passed + tail["passed"],
        "failed": docker["failed"] + failed + tail["failed"],
        "docker_completed": start_index,
        "e2b_completed": completed - docker_middle_completed,
        "docker_middle_completed": docker_middle_completed,
        "docker_tail_completed": tail["completed"],
        "all_passed": start_index + completed + tail["completed"] == total and docker["failed"] + failed + tail["failed"] == 0,
    }
    write_json(ROOT / "e2b-progress.json", result)
    return result


def run_batch(table, start: int, end: int, concurrency: int, root: Path, key: str) -> dict:
    directory = batch_dir(root, start, end)
    directory.mkdir(parents=True, exist_ok=True)
    result_path = directory / "results.json"
    if result_path.exists():
        summary = summarize(result_path, end - start)
        if any(failure.get("error") for failure in summary["failures"]):
            raise RuntimeError(f"Existing E2B batch has infrastructure errors: {result_path}")
        return summary

    task_path = directory / "tasks.parquet"
    pq.write_table(table.slice(start, end - start), task_path, compression="zstd")
    for name in ("tmp", "logs"):
        (directory / name).mkdir(exist_ok=True)
    ray_tmp = Path(f"/tmp/raye2b{start:04d}")
    ray_tmp.mkdir(exist_ok=True)
    env = os.environ.copy()
    env.update({
        "E2B_API_KEY": key,
        "PYTHONPATH": str(CHECKOUT),
        "HF_HOME": str(ROOT / "huggingface"),
        "NUM_WORKERS": str(concurrency),
        "TMPDIR": str(directory / "tmp"),
        "RAY_TMPDIR": str(ray_tmp),
    })
    env.pop("RAY_ADDRESS", None)
    command = [
        str(PYTHON), str(RUNNER), "--data-path", str(task_path),
        "--task-config", str(CONFIG), "--base-url", "http://unused.invalid/v1",
        "--concurrency", str(concurrency), "--log-dir", str(directory / "logs"),
        "--result-path", str(result_path),
    ]
    print(f"Running E2B Oracle rows {start}-{end - 1}", flush=True)
    with (directory / "driver.log").open("w", encoding="utf-8") as log:
        completed = subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT)
    if completed.returncode or not result_path.exists():
        raise RuntimeError(f"E2B runner failed; see {directory / 'driver.log'}")
    summary = summarize(result_path, end - start)
    write_json(directory / "summary.json", summary)
    print(f"Batch {start}-{end - 1}: {summary['passed']} passed, {summary['failed']} failed", flush=True)
    if any(failure.get("error") for failure in summary["failures"]):
        raise RuntimeError(f"E2B infrastructure errors; see {directory / 'summary.json'}")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-index", type=int, default=664)
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--end-index", type=int, default=4096)
    parser.add_argument("--max-batches", type=int)
    parser.add_argument("--defer-infrastructure-failures", action="store_true",
                        help="After three failed attempts, leave the batch for the final retry pass")
    args = parser.parse_args()
    if args.start_index < 0 or args.batch_size < 1 or not 1 <= args.concurrency <= args.batch_size:
        parser.error("Require start-index >= 0 and 1 <= concurrency <= batch-size")
    if args.max_batches is not None and args.max_batches < 1:
        parser.error("--max-batches must be positive")
    if not args.start_index < args.end_index <= 4517:
        parser.error("Require start-index < end-index <= 4517")
    for path in (PYTHON, CHECKOUT / "uni_agent", DATA, CONFIG, RUNNER, KEY_FILE):
        if not path.exists():
            raise FileNotFoundError(path)
    key = KEY_FILE.read_text(encoding="utf-8").strip()
    if not key:
        raise ValueError("E2B API key file is empty")
    table = pq.read_table(DATA)
    if table.num_rows != 4517:
        raise ValueError(f"Expected 4517 filtered tasks, found {table.num_rows}")
    root = ROOT / "e2b-batches"
    root.mkdir(exist_ok=True)
    settings_path = ROOT / "e2b-settings.json"
    settings = {"start_index": args.start_index, "batch_size": args.batch_size,
                "total": table.num_rows, "end_index": args.end_index}
    with (ROOT / "e2b.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if settings_path.exists():
            previous = json.loads(settings_path.read_text(encoding="utf-8"))
            if any(previous.get(key) != settings[key] for key in ("start_index", "batch_size", "total")):
                raise ValueError("Existing E2B run uses different start index or batch size")
            if previous.get("end_index", 4517) not in (4517, args.end_index):
                raise ValueError("Existing E2B run uses a different end index")
        write_json(settings_path, settings)
        started = 0
        for start in range(args.start_index, args.end_index, args.batch_size):
            end = min(start + args.batch_size, args.end_index)
            directory = batch_dir(root, start, end)
            if (directory / "results.json").exists():
                run_batch(table, start, end, args.concurrency, root, key)
                continue
            deferred = directory / "deferred-infra.json"
            if args.defer_infrastructure_failures and (
                deferred.exists() or (directory / "results-infra-attempt-3.json").exists()
            ):
                if not deferred.exists():
                    write_json(deferred, {"start_index": start, "end_index": end,
                                          "reason": "three prior infrastructure attempts failed"})
                print(f"Deferring E2B rows {start}-{end - 1} until final retry pass", flush=True)
                continue
            if STOP_FILE.exists():
                print(f"Checkpoint requested; stopping before E2B rows {start}-{end - 1}", flush=True)
                break
            for attempt in range(1, 4):
                try:
                    run_batch(table, start, end, args.concurrency, root, key)
                    break
                except RuntimeError:
                    result_path = directory / "results.json"
                    if result_path.exists():
                        result_path.rename(directory / f"results-infra-attempt-{attempt}.json")
                    log_path = directory / "driver.log"
                    if log_path.exists():
                        log_path.rename(directory / f"driver-attempt-{attempt}.log")
                    if STOP_FILE.exists():
                        raise
                    if attempt == 3:
                        if args.defer_infrastructure_failures:
                            write_json(deferred, {"start_index": start, "end_index": end,
                                                  "reason": "three infrastructure attempts failed"})
                            print(f"Deferring E2B rows {start}-{end - 1} until final retry pass", flush=True)
                            break
                        raise
                    print(f"Infrastructure error in batch {start}-{end - 1}; retrying in {60 * attempt}s", flush=True)
                    time.sleep(60 * attempt)
            print(f"Progress: {progress(root, args.start_index, table.num_rows, args.batch_size, args.end_index)}", flush=True)
            started += 1
            if args.max_batches is not None and started >= args.max_batches:
                break
        print(f"Final progress: {progress(root, args.start_index, table.num_rows, args.batch_size, args.end_index)}", flush=True)


if __name__ == "__main__":
    main()
