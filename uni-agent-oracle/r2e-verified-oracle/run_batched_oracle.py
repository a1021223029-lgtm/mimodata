#!/usr/bin/env python3
"""Run R2E Oracle in resumable batches and remove only this run's newly pulled images."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pyarrow.parquet as pq
import requests

from summarize_results import summarize

ROOT = Path("/tmp/r2e-oracle-verified")
PACKAGE = Path("/home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle")
CHECKOUT = Path("/home/chushi/uni-agent-r2e-57968542")
PYTHON = Path("/home/chushi/r2e-oracle-venv/bin/python")
DATA = ROOT / "data/r2e_verified_dedup_uni_agent.parquet"
CONFIG = PACKAGE / "oracle-docker.yaml"
RUNNER = PACKAGE / "parallel_infer_api.py"
STOP_FILE = ROOT / "stop-after-batch"


class PullRateLimited(RuntimeError):
    """The batch must be retried after Docker Hub replenishes its quota."""


class StopRequested(RuntimeError):
    """A checkpoint has been requested between batches."""


def wait_for_pull_budget(image_count: int, stop_file: Path = STOP_FILE) -> None:
    """Use Docker Hub's read-only HEAD check to pace anonymous image pulls."""
    token_url = (
        "https://auth.docker.io/token?service=registry.docker.io"
        "&scope=repository:ratelimitpreview/test:pull"
    )
    manifest_url = "https://registry-1.docker.io/v2/ratelimitpreview/test/manifests/latest"
    while True:
        if stop_file.exists():
            raise StopRequested("Checkpoint requested while waiting for pull quota")
        try:
            token_response = requests.get(token_url, timeout=15)
            token_response.raise_for_status()
            token = token_response.json()["token"]
            response = requests.head(
                manifest_url, headers={"Authorization": f"Bearer {token}"}, timeout=15
            )
            response.raise_for_status()
            raw_remaining = response.headers.get("ratelimit-remaining")
            raw_limit = response.headers.get("ratelimit-limit")
            if raw_remaining is None:
                print("Docker Hub did not return a pull quota; continuing", flush=True)
                return
            remaining = int(raw_remaining.split(";", 1)[0])
            print(f"Docker Hub quota: {remaining} remaining ({raw_limit})", flush=True)
            if remaining >= image_count + 4:
                return
            print("Waiting 5 minutes for Docker Hub pull quota", flush=True)
            time.sleep(300)
        except (requests.RequestException, KeyError, ValueError) as exc:
            print(f"Docker Hub quota check failed: {exc}; retrying in 1 minute", flush=True)
            time.sleep(60)


def atomic_json(path: Path, value: object) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def docker_image_present(tag: str) -> bool:
    return subprocess.run(["docker", "image", "inspect", tag], capture_output=True).returncode == 0


def cleanup_new_images(tags: list[str], preexisting: set[str]) -> None:
    for tag in tags:
        if tag in preexisting or not docker_image_present(tag):
            continue
        result = subprocess.run(["docker", "image", "rm", tag], capture_output=True, text=True)
        if result.returncode:
            print(f"Kept image {tag}: {result.stderr.strip()}", flush=True)
        else:
            print(f"Removed this run's image tag: {tag}", flush=True)


def update_progress(batch_root: Path, total: int, batch_size: int) -> dict:
    completed = passed = failed = 0
    for start in range(0, total, batch_size):
        end = min(start + batch_size, total)
        result_path = batch_root / f"{start:04d}-{end - 1:04d}" / "results.json"
        if not result_path.exists():
            continue
        rows = json.loads(result_path.read_text(encoding="utf-8"))["results"]
        if len(rows) != end - start:
            raise ValueError(f"Incomplete batch result: {result_path}")
        completed += len(rows)
        passed += sum(float(row.get("reward") or 0) >= 1 for row in rows)
        failed += sum(float(row.get("reward") or 0) < 1 for row in rows)
    progress = {
        "expected": total,
        "completed": completed,
        "passed": passed,
        "failed": failed,
        "all_passed": completed == total and failed == 0,
    }
    atomic_json(ROOT / "full-batched-summary.json", progress)
    return progress


def run_batch(
    table, start: int, end: int, concurrency: int, batch_root: Path,
    stop_file: Path = STOP_FILE,
) -> None:
    batch_dir = batch_root / f"{start:04d}-{end - 1:04d}"
    batch_dir.mkdir(parents=True, exist_ok=True)
    result_path = batch_dir / "results.json"
    if result_path.exists():
        return
    batch_table = table.slice(start, end - start)
    batch_path = batch_dir / "tasks.parquet"
    pq.write_table(batch_table, batch_path, compression="zstd")
    records = batch_table.to_pylist()
    tags = sorted({row["extra_info"]["tools_kwargs"]["task"]["sandbox"]["image"] for row in records})
    before_path = batch_dir / "images-before.json"
    if before_path.exists():
        preexisting = set(json.loads(before_path.read_text(encoding="utf-8")))
    else:
        preexisting = {tag for tag in tags if docker_image_present(tag)}
        atomic_json(before_path, sorted(preexisting))
    wait_for_pull_budget(sum(tag not in preexisting for tag in tags), stop_file)

    tmp = batch_dir / "tmp"
    logs = batch_dir / "logs"
    ray_tmp = Path(f"/tmp/uaray-r2e-{start:04d}")
    for path in (tmp, logs, ray_tmp):
        path.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update({
        "PYTHONPATH": str(CHECKOUT),
        "HF_HOME": str(ROOT / "huggingface"),
        "TMPDIR": str(tmp),
        "RAY_TMPDIR": str(ray_tmp),
        "NUM_WORKERS": str(concurrency),
    })
    env.pop("RAY_ADDRESS", None)
    command = [
        str(PYTHON), str(RUNNER), "--data-path", str(batch_path),
        "--task-config", str(CONFIG), "--base-url", "http://unused.invalid/v1",
        "--concurrency", str(concurrency), "--log-dir", str(logs),
        "--result-path", str(result_path),
    ]
    print(f"Running R2E rows {start}-{end - 1}; images={len(tags)}", flush=True)
    with (batch_dir / "driver.log").open("w", encoding="utf-8") as log:
        completed = subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT)
    cleanup_new_images(tags, preexisting)
    if completed.returncode:
        raise RuntimeError(f"Oracle runner exited {completed.returncode}; see {batch_dir / 'driver.log'}")
    if not result_path.exists():
        raise RuntimeError(f"Oracle runner produced no results; see {batch_dir / 'driver.log'}")
    results = json.loads(result_path.read_text(encoding="utf-8"))["results"]
    if any(
        any(marker in str(row.get("error") or "").lower() for marker in
            ("pull rate limit", "toomanyrequests", "too many requests", "429"))
        for row in results
    ):
        archived = batch_dir / f"results-rate-limited-{int(time.time())}.json"
        result_path.rename(archived)
        raise PullRateLimited(f"Docker Hub throttled this batch; saved {archived}")
    summary = summarize(result_path, end - start)
    atomic_json(batch_dir / "summary.json", summary)
    print(f"Batch {start}-{end - 1}: {summary['passed']} passed, {summary['failed']} failed", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--min-free-gib", type=int, default=80)
    parser.add_argument("--max-batches", type=int, help="Only start this many new batches, for a trial.")
    args = parser.parse_args()
    if args.batch_size < 1 or args.concurrency < 1 or args.min_free_gib < 1:
        parser.error("batch-size, concurrency, and min-free-gib must be positive")
    if args.max_batches is not None and args.max_batches < 1:
        parser.error("max-batches must be positive")
    if not all(path.exists() for path in (PYTHON, CHECKOUT / "uni_agent", DATA, CONFIG, RUNNER)):
        raise FileNotFoundError("Oracle environment or prepared task Parquet is missing")

    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / "full-batched.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        table = pq.read_table(DATA)
        if table.num_rows != 4517:
            raise ValueError(f"Expected 4517 filtered tasks, found {table.num_rows}")
        batch_root = ROOT / "batches"
        batch_root.mkdir(exist_ok=True)
        settings_path = ROOT / "full-batched-settings.json"
        settings = {"batch_size": args.batch_size, "total": table.num_rows}
        if settings_path.exists() and json.loads(settings_path.read_text(encoding="utf-8")) != settings:
            raise ValueError("Batch size or total differs from the existing run")
        atomic_json(settings_path, settings)
        started = 0
        for start in range(0, table.num_rows, args.batch_size):
            end = min(start + args.batch_size, table.num_rows)
            batch_dir = batch_root / f"{start:04d}-{end - 1:04d}"
            if (batch_dir / "results.json").exists():
                continue
            if STOP_FILE.exists():
                print(f"Checkpoint requested; stopping before rows {start}-{end - 1}", flush=True)
                break
            free_gib = shutil.disk_usage("/").free / (1024 ** 3)
            if free_gib < args.min_free_gib:
                raise RuntimeError(f"Only {free_gib:.1f} GiB free; stopping before next batch")
            while True:
                try:
                    run_batch(table, start, end, args.concurrency, batch_root)
                    break
                except PullRateLimited as exc:
                    print(f"{exc}; retrying after quota recovers", flush=True)
                    time.sleep(300)
                except StopRequested as exc:
                    print(str(exc), flush=True)
                    progress = update_progress(batch_root, table.num_rows, args.batch_size)
                    print(f"Final progress: {progress}", flush=True)
                    return
            progress = update_progress(batch_root, table.num_rows, args.batch_size)
            print(f"Progress: {progress}; free={shutil.disk_usage('/').free / (1024 ** 3):.1f} GiB", flush=True)
            started += 1
            if args.max_batches is not None and started >= args.max_batches:
                break
        progress = update_progress(batch_root, table.num_rows, args.batch_size)
        print(f"Final progress: {progress}", flush=True)
        if args.max_batches is None and progress["completed"] == table.num_rows and progress["failed"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
