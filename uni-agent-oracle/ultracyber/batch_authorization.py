"""Inventory UltraCyber train authorization policies and validate them with Oracle and NOP."""

import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from pathlib import Path, PurePosixPath
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from prepare_tasks import index_row, load_manifest, verify_task


TRAIN_URL = "https://huggingface.co/datasets/harness-hub/UltraCyber/resolve/main/data/train.jsonl"
PUBLIC_SOURCE = "harness-hub/UltraTerminal"
PUBLIC_ARCHIVE_URL = (
    "https://huggingface.co/datasets/harness-hub/UltraTerminal/resolve/main/bundles/cyber-authorization.tar.gz"
)
PUBLIC_ARCHIVE_SHA256 = "6720c802b48f5c15b9952370f527408c4672cfd0ea5e50c16833f59e4d317cbd"
DATASET = "UltraCyber/train/authorization_policy"
AGENTS = {"oracle": 1.0, "nop": 0.0}
REQUIRED_FILES = (
    "task.toml", "instruction.md", "environment/Dockerfile", "solution/solve.sh", "tests/test.sh",
)
PUBLIC_REQUIRED_FILES = REQUIRED_FILES + (
    "solution/reference.json", "tests/expected.json", "tests/grading.py", "tests/verify.py",
)


def download(url: str, destination: Path) -> None:
    for attempt in range(3):
        try:
            with urlopen(url, timeout=30) as response, destination.open("wb") as target:
                shutil.copyfileobj(response, target)
            return
        except OSError:
            if attempt == 2:
                raise


def load_train(path: Path) -> dict[str, dict]:
    tasks = {}
    with path.open(encoding="utf-8") as source:
        for line in source:
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("pool") != "authorization_policy" or row.get("split") != "train":
                continue
            name = row["task_id"]
            if not name or PurePosixPath(name).name != name or name in {".", ".."} or name in tasks:
                raise ValueError(f"Invalid or duplicate task ID: {name!r}")
            tasks[name] = {
                "task_id": name,
                "source_dataset": row.get("source_dataset"),
                "bundle_path": row.get("bundle_path"),
                "package_status": "no_public_bundle_mapping",
                "package_detail": "Supply the original reviewed task directory and digest if available.",
            }
    if not tasks:
        raise ValueError("No train authorization_policy rows found.")
    return tasks


def stage_local(rows: dict, source: Path, manifest: Path, staged: Path) -> None:
    _, reviewed = load_manifest(manifest)
    unknown = reviewed.keys() - rows.keys()
    if unknown:
        raise ValueError(f"Manifest IDs outside the selected train authorization pool: {', '.join(sorted(unknown))}")
    for name, digest in sorted(reviewed.items()):
        task = source / name
        missing = [part for part in REQUIRED_FILES if not (task / part).is_file()]
        if missing:
            rows[name].update(package_status="incomplete_local_bundle", package_detail=", ".join(missing))
            continue
        if any((task / "environment").glob("*compose*.y*ml")):
            rows[name].update(package_status="custom_compose", package_detail="Select tasks without custom host mounts.")
            continue
        try:
            verify_task(task, digest)
        except ValueError as error:
            rows[name].update(package_status="local_digest_mismatch", package_detail=str(error))
            continue
        target = staged / name
        shutil.copytree(task, target)
        verify_task(target, digest)
        rows[name].update(package_status="ready", package_detail="reviewed local bundle")


def stage_public(rows: dict, archive: Path, staged: Path) -> None:
    eligible = {
        name for name, row in rows.items()
        if row["source_dataset"] == PUBLIC_SOURCE and row["package_status"] != "ready"
    }
    if not eligible:
        return
    try:
        download(PUBLIC_ARCHIVE_URL, archive)
        with archive.open("rb") as source:
            actual = hashlib.file_digest(source, "sha256").hexdigest()
        if actual != PUBLIC_ARCHIVE_SHA256:
            raise ValueError(f"Public authorization archive SHA-256 changed: {actual}")
        with tarfile.open(archive, "r:gz") as bundle:
            members = (
                member for member in bundle
                if len(parts := PurePosixPath(member.name).parts) >= 3
                and parts[0] == "tasks" and parts[1] in eligible
            )
            bundle.extractall(staged.parent, members=members, filter="data")
    except (OSError, ValueError, tarfile.TarError) as error:
        for name in eligible:
            rows[name].update(package_status="public_bundle_error", package_detail=str(error))
        return

    for name in eligible:
        task = staged / name
        missing = [part for part in PUBLIC_REQUIRED_FILES if not (task / part).is_file()]
        if missing:
            rows[name].update(package_status="incomplete_public_bundle", package_detail=", ".join(missing))
        else:
            rows[name].update(package_status="ready", package_detail="pinned UltraTerminal authorization bundle")


def run_agent(args: argparse.Namespace, run: Path, parquet: Path, agent: str) -> tuple[list[dict], int]:
    output = run / agent
    output.mkdir()
    (output / "tmp").mkdir()
    config = output / "task.yaml"
    config.write_text(
        f"- name: harbor\n  agent:\n    name: {agent}\n  harbor_env: docker\n"
        "  add_model_host_to_allowlist: false\n",
        encoding="utf-8",
    )
    result_path = output / "results.json"
    entrypoint = args.checkout / "examples" / "inference" / "parallel_infer_api.py"
    environment = os.environ.copy()
    environment.pop("RAY_ADDRESS", None)
    environment.update(
        PYTHONPATH=str(args.checkout), NUM_WORKERS=str(args.workers), TMPDIR=str(output / "tmp"),
        HF_HOME=str(run / "hf-cache"), CUDA_VISIBLE_DEVICES="", HIP_VISIBLE_DEVICES="", ROCR_VISIBLE_DEVICES="",
    )
    command = [
        sys.executable, str(entrypoint), "--data-path", str(parquet), "--task-config", str(config),
        "--base-url", "http://unused.invalid/v1", "--concurrency", str(args.concurrency),
        "--log-dir", str(output / "logs"), "--result-path", str(result_path),
    ]
    print(f"Starting {agent}, log: {output / 'driver.log'}", flush=True)
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="uaray.") as ray_tmp:
        environment["RAY_TMPDIR"] = ray_tmp
        with (output / "driver.log").open("w", encoding="utf-8") as log:
            result = subprocess.run(command, cwd=run, env=environment, stdout=log, stderr=subprocess.STDOUT)
    try:
        results = json.loads(result_path.read_text(encoding="utf-8"))["results"]
    except (OSError, ValueError, KeyError) as error:
        print(f"Unable to read {agent} results: {error}", file=sys.stderr)
        return [], result.returncode or 1
    return results, result.returncode


def merge_results(rows: dict, agent: str, results: list[dict], exit_code: int) -> None:
    by_id = {result["instance_id"]: result for result in results}
    for row in rows.values():
        if row["package_status"] != "ready":
            continue
        result = by_id.get(f"{DATASET}/{row['task_id']}", {})
        completed = result.get("eval_completed") is True
        report = result.get("eval_report") or {}
        row[f"{agent}_reward"] = result.get("reward") if completed else None
        row[f"{agent}_status"] = (
            ("passed" if result.get("reward") == AGENTS[agent] else "unexpected_reward") if completed else "error"
        )
        row[f"{agent}_error"] = (
            result.get("error") or report.get("error") or
            (f"No result for task (driver exit {exit_code})" if not result else "")
        )


def write_reports(rows: dict, run: Path, agent_exits: dict) -> None:
    records = list(rows.values())
    for row in records:
        statuses = [row.get(f"{agent}_status") for agent in AGENTS]
        if row["package_status"] != "ready":
            row["pair_status"] = "no_runnable_package"
        elif "error" in statuses:
            row["pair_status"] = "execution_error"
        elif "unexpected_reward" in statuses:
            row["pair_status"] = "unexpected_reward"
        else:
            row["pair_status"] = "passed" if statuses == ["passed", "passed"] else "pending"
    columns = ["task_id", "source_dataset", "bundle_path", "package_status", "package_detail", "pair_status"]
    columns.extend(f"{agent}_{field}" for agent in AGENTS for field in ("status", "reward", "error"))
    with (run / "tasks.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=columns)
        writer.writeheader()
        writer.writerows(records)
    summary = {
        "total_tasks": len(records),
        "packages": dict(Counter(row["package_status"] for row in records)),
        "pairs": dict(Counter(row["pair_status"] for row in records)),
        "driver_exit_codes": agent_exits,
    }
    (run / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True, type=Path, help="New output directory outside the user home.")
    parser.add_argument("--checkout", type=Path, help="Checkout of the pinned uni-agent commit.")
    parser.add_argument("--train-index", type=Path, help="Read an existing snapshot instead of downloading train.jsonl.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--inventory-only", action="store_true", help="Report package coverage without running containers.")
    modes.add_argument("--prepare-only", action="store_true", help="Stage tasks and write Parquet without running containers.")
    parser.add_argument("--reviewed-tasks-dir", type=Path, help="Local parent directory of additional reviewed policy tasks.")
    parser.add_argument("--manifest", type=Path, help="Digest manifest for --reviewed-tasks-dir.")
    parser.add_argument("--concurrency", type=int, default=8, help="Maximum in-flight Docker trials per phase.")
    parser.add_argument("--workers", type=int, default=4, help="Maximum number of uni-agent Ray workers per phase.")
    args = parser.parse_args()
    if bool(args.reviewed_tasks_dir) != bool(args.manifest):
        parser.error("--reviewed-tasks-dir and --manifest must be provided together")
    if args.workers < 1 or args.concurrency < 1:
        parser.error("workers and concurrency must be positive")
    run = args.run_dir.resolve()
    if run.is_relative_to(Path.home().resolve()):
        parser.error("--run-dir must be outside the user home")
    if not (args.inventory_only or args.prepare_only):
        if not args.checkout or not (args.checkout / "uni_agent").is_dir():
            parser.error("--checkout must contain the uni_agent Python package")
        args.checkout = args.checkout.resolve()
        if not (args.checkout / "examples" / "inference" / "parallel_infer_api.py").is_file():
            parser.error("--checkout must contain examples/inference/parallel_infer_api.py")
        docker_root = Path(subprocess.check_output(["docker", "info", "--format", "{{.DockerRootDir}}"], text=True).strip())
        if docker_root.resolve().is_relative_to(Path.home().resolve()):
            parser.error("Docker data root is inside the user home")
        subprocess.run(["harbor", "--version"], check=True)

    run.mkdir()
    index = run / "train.jsonl"
    if args.train_index:
        shutil.copyfile(args.train_index, index)
    else:
        download(TRAIN_URL, index)
    rows = load_train(index)
    staged = run / "tasks"
    staged.mkdir()
    if args.reviewed_tasks_dir:
        stage_local(rows, args.reviewed_tasks_dir.resolve(), args.manifest, staged)
    stage_public(rows, run / "ultraterminal-authorization.tar.gz", staged)
    agent_exits = {}
    write_reports(rows, run, agent_exits)
    print((run / "summary.json").read_text(encoding="utf-8"), flush=True)
    if args.inventory_only:
        return 0

    from datasets import Dataset

    tasks = [staged / name for name, row in rows.items() if row["package_status"] == "ready"]
    if not tasks:
        return 1
    for task in tasks:
        for script in task.rglob("*.sh"):
            script.chmod(0o755)
    parquet = run / "tasks.parquet"
    Dataset.from_list([index_row(task, DATASET) for task in tasks]).to_parquet(parquet)
    if args.prepare_only:
        print(f"Indexed {len(tasks)} tasks at {parquet}", flush=True)
        return 0
    for agent in AGENTS:
        results, exit_code = run_agent(args, run, parquet, agent)
        agent_exits[agent] = exit_code
        merge_results(rows, agent, results, exit_code)
        write_reports(rows, run, agent_exits)
    print((run / "summary.json").read_text(encoding="utf-8"))
    return int(any(row["pair_status"] != "passed" for row in rows.values() if row["package_status"] == "ready"))


if __name__ == "__main__":
    raise SystemExit(main())
