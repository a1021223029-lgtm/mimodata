#!/usr/bin/env python3
"""Bundle every completed R2E Oracle batch and the prepared task data for resume."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import tarfile
from datetime import datetime, timezone
from pathlib import Path

import pyarrow.parquet as pq

from run_batched_oracle import ROOT, DATA, update_progress


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True, help="Checkpoint directory label, for example 2026-12-10-2030")
    args = parser.parse_args()
    if not args.label.replace("-", "").isdigit():
        parser.error("label must contain only digits and hyphens")

    destination = ROOT / "checkpoints" / args.label
    destination.mkdir(parents=True, exist_ok=True)
    with (ROOT / "full-batched.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if pq.ParquetFile(DATA).metadata.num_rows != 4517:
            raise ValueError("Prepared task file does not contain 4517 rows")
        settings = json.loads((ROOT / "full-batched-settings.json").read_text(encoding="utf-8"))
        progress = update_progress(ROOT / "batches", 4517, settings["batch_size"])
        if progress["completed"] == 0:
            raise ValueError("No completed batches to save")
        manifest = {
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "label": args.label,
            "source_dataset": "PrimeIntellect/R2E-Gym-Subset-Verified",
            "source_revision": "b91b703c6e6d4000e609b931bafad193d226ebe0",
            "expected_rows_after_dedup": 4517,
            "completed_batches": progress["completed"] // settings["batch_size"],
            "progress": progress,
            "task_parquet_sha256": sha256(DATA),
            "restore_root": str(ROOT),
        }
        manifest_path = destination / "checkpoint-manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        archive = destination / "checkpoint.tar.gz"
        included = [
            Path("data/r2e_verified_dedup_uni_agent.parquet"),
            Path("batches"),
            Path("full-batched-settings.json"),
            Path("full-batched-summary.json"),
            Path("orchestrator.log"),
            Path("smoke"),
            Path("e2b-smoke"),
        ]
        with tarfile.open(archive, "w:gz") as bundle:
            for relative in included:
                path = ROOT / relative
                if path.exists():
                    bundle.add(path, arcname=str(relative))
            bundle.add(manifest_path, arcname="checkpoint-manifest.json")
        archive_hash = sha256(archive)
        (destination / "checkpoint.sha256").write_text(
            f"{archive_hash}  checkpoint.tar.gz\n", encoding="ascii"
        )
        print(json.dumps({"archive": str(archive), "sha256": archive_hash, "progress": progress}))


if __name__ == "__main__":
    main()
