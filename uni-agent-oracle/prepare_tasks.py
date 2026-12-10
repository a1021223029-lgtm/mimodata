"""Stage the reviewed Harbor tasks and build a uni-agent Parquet index."""

import argparse
import hashlib
import shutil
import tarfile
import tempfile
from pathlib import Path


REVIEWED_TASKS = {
    "format-code-task-001157": "3d5dfbb430d8e2e0e201a008773369b4e69eca7fd7c871308944bfc0c102b278",
    "format-code-task-001457": "9fed1746052c9f74f1a6a862170e3073042e1aa70033b94fb39e976b542af20d",
}
DATASET = "harness-hub/UltraCyber/dev_100"


def verify_task(task: Path) -> None:
    digest = hashlib.sha256()
    for entry in sorted(task.rglob("*"), key=lambda p: p.relative_to(task).as_posix()):
        if entry.is_symlink() or not (entry.is_dir() or entry.is_file()):
            raise ValueError(f"Unsupported entry in {task.name}: {entry}")
        if entry.is_file():
            name = entry.relative_to(task).as_posix()
            with entry.open("rb") as source:
                checksum = hashlib.file_digest(source, "sha256").hexdigest()
            digest.update(f"{name}\0{checksum}\n".encode())
    if task.is_symlink() or digest.hexdigest() != REVIEWED_TASKS[task.name]:
        raise ValueError(f"Task contents differ from the reviewed version: {task}")


def stage_tasks(sources: list[Path], destination: Path) -> list[Path]:
    tasks = {}
    for source in sources:
        for config in sorted(source.rglob("task.toml")):
            task = config.parent
            if task.name not in REVIEWED_TASKS:
                continue
            if task.name in tasks:
                raise ValueError(f"More than one input contains {task.name}")
            verify_task(task)
            tasks[task.name] = task
    if not tasks:
        raise ValueError("No reviewed task IDs found in the input")

    destination.mkdir()
    staged = []
    for name, source in sorted(tasks.items()):
        target = destination / name
        shutil.copytree(source, target)
        verify_task(target)
        for script in target.rglob("*.sh"):
            script.chmod(0o755)
        staged.append(target)
    return staged


def index_row(task: Path) -> dict:
    return {
        "data_source": DATASET,
        "prompt": [{"role": "user", "content": (task / "instruction.md").read_text(encoding="utf-8").strip()}],
        "extra_info": {
            "tools_kwargs": {
                "task": {
                    "name": "harbor",
                    "metadata": {
                        "instance_id": f"ultracyber/{task.name}",
                        "dataset": DATASET,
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
    sources.add_argument("--tasks-dir", type=Path, help="Harbor task directory or a parent containing task directories.")
    parser.add_argument("--run-dir", type=Path, required=True, help="Existing run directory outside the user home.")
    args = parser.parse_args()

    run_dir = args.run_dir.resolve(strict=True)
    if run_dir.is_relative_to(Path.home().resolve()):
        parser.error("--run-dir must be outside the user home for Docker runs")

    from datasets import Dataset

    try:
        with tempfile.TemporaryDirectory(prefix="unpack-", dir=run_dir) as temporary:
            if args.tasks_dir is not None:
                source_dirs = [args.tasks_dir.resolve(strict=True)]
            else:
                source_dirs = []
                for number, archive in enumerate(args.archive):
                    destination = Path(temporary) / str(number)
                    destination.mkdir()
                    with tarfile.open(archive) as bundle:
                        bundle.extractall(destination, filter="data")
                    source_dirs.append(destination)
            tasks = stage_tasks(source_dirs, run_dir / "tasks")
        output = run_dir / "tasks.parquet"
        Dataset.from_list([index_row(task) for task in tasks]).to_parquet(output)
    except (OSError, ValueError, tarfile.TarError) as error:
        parser.exit(1, f"Unable to prepare task index: {error}\n")
    print(f"Indexed {len(tasks)} reviewed tasks at {output}")


if __name__ == "__main__":
    main()
