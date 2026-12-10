#!/usr/bin/env python3
"""Build a local R2E train Parquet from the pinned source and reviewed exclusions."""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from datasets import load_dataset

R2E_REPO = "PrimeIntellect/R2E-Gym-Subset-Verified"
R2E_REVISION = "b91b703c6e6d4000e609b931bafad193d226ebe0"


def _range_patch(value: Mapping[str, Any]) -> str:
    start = value["start"]
    length = value.get("length")
    return str(start) if length is None else f"{start},{length}"


def get_gold_patch(example: Mapping[str, Any]) -> str:
    """Reconstruct the patch as Uni-Agent 57968542's r2e_gym/utils.py does.

    Uni-Agent is Apache-2.0; see LICENSE.uni-agent.
    """
    ready = example.get("patch")
    if isinstance(ready, str) and ready.strip():
        return ready
    content = example.get("parsed_commit_content")
    if isinstance(content, str):
        content = json.loads(content)
    if not isinstance(content, Mapping):
        raise ValueError("R2E row has neither a patch nor parsed_commit_content")

    patch: list[str] = []
    for file_diff in content.get("file_diffs", []):
        header = file_diff["header"]
        path = header["file"]["path"]
        if not path.endswith(".py"):
            continue
        patch.append(f"diff --git a/{path} b/{path}\n")
        if misc_line := header.get("misc_line"):
            patch.append(f"{misc_line}\n")
        if index_line := file_diff.get("index_line"):
            mode = index_line.get("mode") or ""
            suffix = f" {mode}" if mode else ""
            patch.append(f"index {index_line['old_commit_hash']}..{index_line['new_commit_hash']}{suffix}\n")
        if file_diff.get("is_binary_file"):
            patch.append(f"{file_diff['binary_line']}\n")
        minus_file = file_diff.get("minus_file")
        plus_file = file_diff.get("plus_file")
        if minus_file and plus_file:
            patch.append(f"--- {minus_file['path']}\n")
            patch.append(f"+++ {plus_file['path']}\n")
        for hunk in file_diff.get("hunks", []):
            descriptor = hunk["descriptor"]
            line = f"@@ -{_range_patch(descriptor['old_range'])} +{_range_patch(descriptor['new_range'])} @@"
            if section := descriptor.get("section"):
                line += f" {section}"
            patch.append(f"{line}\n")
            prefixes = {"context": " ", "added": "+", "deleted": "-", "note": "\\ "}
            for diff_line in hunk["line_group"].get("all_lines", []):
                line_type = diff_line["type"]
                if line_type not in prefixes:
                    raise ValueError(f"unknown R2E diff line type: {line_type!r}")
                patch.append(f"{prefixes[line_type]}{diff_line['content']}\n")
    return "".join(patch)


def build_uni_agent_row(example: dict) -> dict:
    repo = str(example["repo_name"])
    commit = str(example["commit_hash"])
    problem = str(example["problem_statement"])
    return {
        "data_source": R2E_REPO,
        "prompt": [{"role": "user", "content": problem}],
        "extra_info": {
            "tools_kwargs": {
                "task": {
                    "name": "r2e_gym",
                    "sandbox": {"image": str(example["docker_image"])},
                    "metadata": {
                        "repo": repo,
                        "instance_id": f"{repo}__{commit[:10]}",
                        "base_commit": commit,
                        "patch": get_gold_patch(example),
                        "expected_output_json": example["expected_output_json"],
                        "problem_statement": problem,
                    },
                }
            }
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path(__file__).resolve().parent / "exclusions.json")
    parser.add_argument("--report", type=Path, default=Path(__file__).resolve().parent / "report.json")
    parser.add_argument("--review-decisions", type=Path, default=Path(__file__).resolve().parent / "review-decisions.json")
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent / "generated")
    parser.add_argument("--limit", type=int, help="Write only the first N retained rows for a smoke test.")
    parser.add_argument("--uni-agent", action="store_true", help="Also write Uni-Agent Task Config Parquet.")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")

    exclusions = json.loads(args.manifest.read_text(encoding="utf-8"))
    report = json.loads(args.report.read_text(encoding="utf-8"))
    decisions = json.loads(args.review_decisions.read_text(encoding="utf-8"))
    candidate_path = args.report.parent / "candidate_pairs.csv"
    candidate_indices = {int(item["r2e_row_index"]) for item in csv.DictReader(candidate_path.open(encoding="utf-8", newline=""))}
    if len(candidate_indices) != report["counts"]["candidate_r2e_rows"]:
        raise ValueError("Candidate ledger and report disagree")
    reviewed_indices = {item["row_index"] for item in decisions}
    if candidate_indices != reviewed_indices or len(decisions) != len(reviewed_indices):
        raise ValueError("Every review candidate must have exactly one recorded decision")
    excluded_review_indices = {item["row_index"] for item in decisions if item["decision"] == "exclude"}
    if any(item["decision"] not in {"retain", "exclude"} for item in decisions):
        raise ValueError("Unknown review decision")
    if excluded_review_indices != ({item["row_index"] for item in exclusions} & reviewed_indices):
        raise ValueError("Review decisions and exclusions disagree")
    expected_source = report["sources"]["r2e"]
    if expected_source["repo_id"] != R2E_REPO or expected_source["revision"] != R2E_REVISION:
        raise ValueError("Manifest and script refer to different R2E source revisions")

    dataset = load_dataset(R2E_REPO, revision=R2E_REVISION, split="train")
    if len(dataset) != report["counts"]["r2e_rows_scanned"]:
        raise ValueError("Source row count differs from the audited dataset")
    excluded_indices = set()
    for item in exclusions:
        index = int(item["row_index"])
        if index in excluded_indices or not 0 <= index < len(dataset):
            raise ValueError(f"Invalid or repeated exclusion index: {index}")
        row = dataset[index]
        if row["repo_name"] != item["repo_name"] or row["commit_hash"].lower() != item["commit_hash"]:
            raise ValueError(f"Exclusion identity does not match source row {index}")
        excluded_indices.add(index)

    kept = [index for index in range(len(dataset)) if index not in excluded_indices]
    if len(kept) != report["counts"]["retained_rows"]:
        raise ValueError("Retained row count differs from the audited report")
    if args.limit is not None:
        kept = kept[: args.limit]
    selected = dataset.select(kept)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    raw_path = args.output_dir / "r2e_verified_dedup_train.parquet"
    selected.to_parquet(raw_path)
    print(f"Wrote {len(selected)} raw R2E rows to {raw_path}", flush=True)

    if args.uni_agent:
        adapted = selected.map(build_uni_agent_row, remove_columns=selected.column_names)
        task_path = args.output_dir / "r2e_verified_dedup_uni_agent.parquet"
        adapted.to_parquet(task_path)
        print(f"Wrote {len(adapted)} Uni-Agent tasks to {task_path}", flush=True)


if __name__ == "__main__":
    main()
