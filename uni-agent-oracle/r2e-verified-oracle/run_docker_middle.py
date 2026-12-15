#!/usr/bin/env python3
"""Run E2B-aligned late R2E Oracle batches on Docker and promote clean results."""

import argparse
import json
import shutil
import sys
from pathlib import Path

import pyarrow.parquet as pq

sys.path.insert(0, '/home/chushi/mimodata/uni-agent-oracle/r2e-verified-oracle')
from run_batched_oracle import ROOT, DATA, PullRateLimited, StopRequested, run_batch
from summarize_results import summarize

START = 4004
END = 4096
STOP = ROOT / 'stop-docker-middle-after-batch'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--max-batches', type=int)
    parser.add_argument('--start-index', type=int, default=START)
    parser.add_argument('--end-index', type=int, default=END)
    args = parser.parse_args()
    if not (664 <= args.start_index < args.end_index <= 4096):
        parser.error('Require 664 <= start-index < end-index <= 4096')
    if (args.start_index - 664) % 10 or (args.end_index != 4096 and (args.end_index - 664) % 10):
        parser.error('Range must align with E2B 10-row batches')
    table = pq.read_table(DATA)
    source_root = ROOT / 'docker-middle-batches'
    target_root = ROOT / 'e2b-batches'
    source_root.mkdir(exist_ok=True)
    done = 0
    for start in range(args.start_index, args.end_index, 10):
        end = min(start + 10, args.end_index)
        name = f'{start:04d}-{end-1:04d}'
        source = source_root / name
        target = target_root / name
        if (target / 'results.json').exists():
            print(f'Skipping {name}: already complete', flush=True)
            continue
        if STOP.exists():
            print('Stop requested', flush=True)
            break
        if shutil.disk_usage('/').free < 20 * 1024**3:
            print('Less than 20 GiB free; stopping', flush=True)
            break
        try:
            run_batch(table, start, end, min(10, end-start), source_root, STOP)
        except (PullRateLimited, StopRequested) as exc:
            print(f'Stopping at {name}: {exc}', flush=True)
            break
        result_path = source / 'results.json'
        summary = summarize(result_path, end-start)
        errors = [f for f in summary['failures'] if f.get('error')]
        if errors:
            print(f'{name}: {len(errors)} infrastructure errors; leaving for E2B', flush=True)
        else:
            if target.exists():
                raise RuntimeError(f'Target batch directory already exists: {target}')
            source.rename(target)
            (target / 'backend.json').write_text(json.dumps({'provider': 'docker', 'source': str(source)}, indent=2) + '\n')
            print(f'{name}: promoted {summary["passed"]} passed, {summary["failed"]} failed', flush=True)
        done += 1
        if args.max_batches and done >= args.max_batches:
            break


if __name__ == '__main__':
    main()
