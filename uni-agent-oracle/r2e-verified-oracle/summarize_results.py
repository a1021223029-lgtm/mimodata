#!/usr/bin/env python3
"""Summarize R2E Oracle results without treating test exit status as infrastructure status."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def summarize(results_path: Path, expected: int) -> dict:
    payload = json.loads(results_path.read_text(encoding="utf-8"))
    rows = payload["results"]
    if not isinstance(rows, list):
        raise ValueError("results must be a list")

    failures = []
    for row in rows:
        reward = float(row.get("reward") or 0)
        if reward >= 1.0:
            continue
        report = row.get("eval_report") or {}
        status = report.get("test_status") or {}
        failures.append(
            {
                "instance_id": row.get("instance_id"),
                "reward": reward,
                "eval_completed": row.get("eval_completed"),
                "error": row.get("error"),
                "found_eval_status": report.get("found_eval_status"),
                "parsed_status": status.get("parsed_status"),
                "expected_status": status.get("expected_status"),
                "log_id": row.get("log_id"),
            }
        )

    return {
        "input_results": str(results_path.resolve()),
        "expected_tasks": expected,
        "completed_tasks": len(rows),
        "passed": len(rows) - len(failures),
        "failed": len(failures),
        "all_passed": len(rows) == expected and not failures,
        "failures": failures,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--expected", required=True, type=int)
    args = parser.parse_args()
    if args.expected <= 0:
        parser.error("--expected must be positive")
    summary = summarize(args.results, args.expected)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"Oracle: {summary['passed']}/{summary['expected_tasks']} passed; "
        f"{summary['failed']} failed. Summary: {args.output}"
    )
    if not summary["all_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
