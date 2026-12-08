#!/usr/bin/env python3
"""Summarize completed Harbor trials without exporting task or agent content."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path


PHASES = ("environment_setup", "agent_setup", "agent_execution", "verifier")


def timestamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def duration(phase):
    start = phase.get("started_at")
    end = phase.get("finished_at")
    if start and end:
        return round((timestamp(end) - timestamp(start)).total_seconds(), 3)
    return None


def collect(log_dir, agent, since, until, expected):
    outcomes = []
    unreadable = 0
    for path in log_dir.glob("*/harbor/result.json"):
        try:
            trial = json.loads(path.read_text(encoding="utf-8"))
            started_at = trial.get("started_at")
            finished_at = trial.get("finished_at")
            if not started_at or not finished_at:
                continue
            if timestamp(started_at) < since or timestamp(finished_at) > until:
                continue
            config = json.loads(path.with_name("config.json").read_text(encoding="utf-8"))
            if config.get("agent", {}).get("name") != agent:
                continue
        except (OSError, ValueError, AttributeError, TypeError):
            unreadable += 1
            continue

        exception = (trial.get("exception_info") or {}).get("exception_type")
        reward = ((trial.get("verifier_result") or {}).get("rewards") or {}).get("reward")
        if type(reward) not in (int, float):
            reward = None

        if exception:
            status = "timeout" if "timeout" in exception.lower() else "error"
            reward = None
        elif reward is None:
            status = "unscored"
        else:
            status = "passed" if reward > 0 else "wrong_answer"

        phases = {phase: duration(trial.get(phase) or {}) for phase in PHASES}
        outcomes.append({
            "finished_at_internal": timestamp(finished_at),
            "status": status,
            "reward": reward,
            "duration_seconds": round((timestamp(finished_at) - timestamp(started_at)).total_seconds(), 3),
            "phases_seconds": phases,
        })

    outcomes.sort(key=lambda row: row["finished_at_internal"])
    counts = Counter(row["status"] for row in outcomes)
    scores = [row["reward"] for row in outcomes if row["reward"] is not None]
    completed = len(outcomes)
    passed = counts["passed"]
    return {
        "summary": {
            "started_at_utc": since.isoformat(),
            "cutoff_utc": until.isoformat(),
            "elapsed_seconds_at_cutoff": round((until - since).total_seconds(), 3),
            "expected": expected,
            "recorded_completed": completed,
            "remaining_or_missing": max(0, expected - completed),
            "passed": passed,
            "wrong_answer": counts["wrong_answer"],
            "timeout": counts["timeout"],
            "error": counts["error"],
            "unscored": counts["unscored"],
            "unreadable_records": unreadable,
            "pass_rate_all_completed": passed / completed if completed else None,
            "average_reward_scored_only": sum(scores) / len(scores) if scores else None,
            "scored": len(scores),
        },
        "trials": [
            {key: value for key, value in row.items() if key != "finished_at_internal"}
            for row in outcomes
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log_dir", type=Path)
    parser.add_argument("--agent", required=True)
    parser.add_argument("--since", required=True, type=timestamp)
    parser.add_argument("--until", type=timestamp)
    parser.add_argument("--expected", required=True, type=int)
    args = parser.parse_args()
    cutoff = args.until or datetime.now(timezone.utc)
    if not args.log_dir.is_dir():
        parser.error(f"log directory does not exist: {args.log_dir}")
    if cutoff < args.since or args.expected < 1:
        parser.error("provide a cutoff after the start and a positive expected count")
    print(json.dumps(collect(args.log_dir, args.agent, args.since, cutoff, args.expected), indent=2))


if __name__ == "__main__":
    main()
