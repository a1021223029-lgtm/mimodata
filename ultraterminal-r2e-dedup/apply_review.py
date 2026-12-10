#!/usr/bin/env python3
"""Apply recorded candidate decisions after audit.py, without fuzzy auto-deletion."""
import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def read_json(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))

def write_json(name, value):
    (ROOT / name).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

def main():
    report = read_json("report.json")
    decisions = read_json("review-decisions.json")
    hard = [x for x in read_json("exclusions.json") if x["reason"] != "semantic_overlap_quarantine"]
    with (ROOT / "candidate_pairs.csv").open(encoding="utf-8", newline="") as source:
        pairs = list(csv.DictReader(source))
    by_row = defaultdict(list)
    for pair in pairs:
        by_row[int(pair["r2e_row_index"])].append(pair)
    by_decision = {int(x["row_index"]): x for x in decisions}
    if len(by_decision) != len(decisions) or set(by_decision) != set(by_row):
        raise ValueError("Every candidate R2E row must have exactly one recorded decision")
    if len(by_row) != report["counts"]["candidate_r2e_rows"]:
        raise ValueError("Candidate ledger and report counts disagree")
    exclusions = {int(x["row_index"]): x for x in hard}
    for index, decision in by_decision.items():
        action = decision["decision"]
        if action not in {"retain", "exclude"} or not decision.get("reason"):
            raise ValueError(f"Invalid review decision for R2E row {index}")
        if index in exclusions and action != "exclude":
            raise ValueError(f"Hard match cannot be retained: {index}")
        if action == "exclude" and index not in exclusions:
            pairs_for_row = by_row[index]
            exemplar = pairs_for_row[0]
            exclusions[index] = {
                "row_index": index,
                "repo_name": exemplar["r2e_repo"],
                "commit_hash": exemplar["r2e_commit"],
                "reason": "semantic_overlap_quarantine",
                "review_reason": decision["reason"],
                "ultra_task_ids": sorted({x["ultra_task_id"] for x in pairs_for_row
                                           if x["ultra_task_id"] == decision["top_ultra_task_id"]}),
            }
    exclusions = [exclusions[i] for i in sorted(exclusions)]
    with (ROOT / "rows.csv").open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        fields = reader.fieldnames
        rows = list(reader)
    if len(rows) != report["counts"]["r2e_rows_scanned"]:
        raise ValueError("Row ledger and report counts disagree")
    excluded = {x["row_index"] for x in exclusions}
    for row in rows:
        index = int(row["row_index"])
        row["decision"] = "exclude" if index in excluded else "retain"
    with (ROOT / "rows.csv").open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    report["counts"]["semantic_overlap_quarantined_r2e_rows"] = sum(x["reason"] == "semantic_overlap_quarantine" for x in exclusions)
    report["counts"]["retained_rows"] = len(rows) - len(exclusions)
    report["counts"]["candidate_rows_screened_retain"] = sum(x["decision"] == "retain" for x in decisions)
    report["method"]["semantic_quarantine"] = "Explicit recorded decisions in review-decisions.json; fuzzy score alone never excludes."
    write_json("exclusions.json", exclusions)
    write_json("report.json", report)
    print(f"Reviewed {len(decisions)} candidate rows; excluded {len(exclusions)}; retained {len(rows)-len(exclusions)}")

if __name__ == "__main__":
    main()
