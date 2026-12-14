"""Stage reviewed Harbor tasks and build a uni-agent Parquet index."""

import argparse
import hashlib
import json
import re
import shutil
import tarfile
import tempfile
from pathlib import Path


def task_digest(task: Path) -> str:
    if task.is_symlink() or not (task / "task.toml").is_file():
        raise ValueError(f"Expected a Harbor task directory: {task}")
    digest = hashlib.sha256()
    for entry in sorted(task.rglob("*"), key=lambda p: p.relative_to(task).as_posix()):
        if entry.is_symlink() or not (entry.is_dir() or entry.is_file()):
            raise ValueError(f"Unsupported entry in {task.name}: {entry}")
        if entry.is_file():
            name = entry.relative_to(task).as_posix()
            with entry.open("rb") as source:
                checksum = hashlib.file_digest(source, "sha256").hexdigest()
            digest.update(f"{name}\0{checksum}\n".encode())
    return digest.hexdigest()


def verify_task(task: Path, expected: str) -> None:
    if task_digest(task) != expected:
        raise ValueError(f"Task contents differ from the reviewed version: {task}")


def load_manifest(path: Path) -> tuple[str, dict[str, str]]:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("Expected a JSON object in the task manifest")
    dataset = manifest.get("dataset")
    tasks = manifest.get("tasks")
    if not isinstance(dataset, str) or not dataset.strip() or not isinstance(tasks, dict) or not tasks:
        raise ValueError("The manifest needs a dataset name and a nonempty tasks object")
    for name, digest in tasks.items():
        if not re.fullmatch(r"[\w.-]+", name) or name in {".", ".."}:
            raise ValueError(f"Invalid task directory name in manifest: {name!r}")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(f"Expected a lowercase SHA-256 digest for {name}")
    return dataset, tasks


def stage_tasks(sources: list[Path], destination: Path, reviewed: dict[str, str]) -> list[Path]:
    tasks = {}
    for source in sources:
        for config in sorted(source.rglob("task.toml")):
            task = config.parent
            if task.name not in reviewed:
                continue
            if task.name in tasks:
                raise ValueError(f"More than one input contains {task.name}")
            verify_task(task, reviewed[task.name])
            tasks[task.name] = task
    if not tasks:
        raise ValueError("No reviewed task IDs found in the input")
    missing = sorted(reviewed.keys() - tasks.keys())
    if missing:
        raise ValueError(f"Tasks listed in the manifest were not found: {', '.join(missing)}")

    destination.mkdir()
    staged = []
    for name, source in sorted(tasks.items()):
        target = destination / name
        shutil.copytree(source, target)
        verify_task(target, reviewed[name])
        for script in target.rglob("*.sh"):
            script.chmod(0o755)
        staged.append(target)
    return staged


def index_row(task: Path, dataset: str) -> dict:
    return {
        "data_source": dataset,
        "prompt": [{"role": "user", "content": (task / "instruction.md").read_text(encoding="utf-8").strip()}],
        "extra_info": {
            "tools_kwargs": {
                "task": {
                    "name": "harbor",
                    "metadata": {
                        "instance_id": f"{dataset}/{task.name}",
                        "dataset": dataset,
                        "task_path": str(task),
                    },
                },
            },
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--archive", type=Path, action="append", help="Repeat for each .tar or .tar.gz input.")
    sources.add_argument("--archives-dir", type=Path, help="Recursively discover .tar, .tar.gz and .tgz files.")
    sources.add_argument("--tasks-dir", type=Path, help="Harbor task directory or a parent containing task directories.")
    parser.add_argument("--manifest", type=Path, required=True, help="JSON manifest of reviewed tasks and digests.")
    parser.add_argument("--run-dir", type=Path, required=True, help="Existing run directory outside the user home.")
    args = parser.parse_args()

    run_dir = args.run_dir.resolve(strict=True)
    if run_dir.is_relative_to(Path.home().resolve()):
        parser.error("--run-dir must be outside the user home for Docker runs")

    from datasets import Dataset

    try:
        dataset, reviewed = load_manifest(args.manifest)
        with tempfile.TemporaryDirectory(prefix="unpack-", dir=run_dir) as temporary:
            if args.tasks_dir is not None:
                source_dirs = [args.tasks_dir.resolve(strict=True)]
            else:
                archives = args.archive
                if args.archives_dir is not None:
                    archive_root = args.archives_dir.resolve(strict=True)
                    archives = sorted(
                        path for path in archive_root.rglob("*")
                        if path.is_file() and path.name.endswith((".tar", ".tar.gz", ".tgz"))
                    )
                    if not archives:
                        raise ValueError(f"No .tar, .tar.gz or .tgz archives found under {archive_root}")
                source_dirs = []
                for number, archive in enumerate(archives):
                    destination = Path(temporary) / str(number)
                    destination.mkdir()
                    with tarfile.open(archive) as bundle:
                        bundle.extractall(destination, filter="data")
                    source_dirs.append(destination)
            tasks = stage_tasks(source_dirs, run_dir / "tasks", reviewed)
        output = run_dir / "tasks.parquet"
        Dataset.from_list([index_row(task, dataset) for task in tasks]).to_parquet(output)
    except (OSError, ValueError, tarfile.TarError) as error:
        parser.exit(1, f"Unable to prepare task index: {error}\n")
    print(f"Indexed {len(tasks)} reviewed tasks at {output}")


if __name__ == "__main__":
    main()
