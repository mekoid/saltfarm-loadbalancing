#!/usr/bin/env python3
"""Summarize completed runs only; never substitute missing experiments."""
import csv
import gzip
import json
import math
import statistics as stats
import sys
from collections import Counter, defaultdict
from pathlib import Path

run_dir = Path(sys.argv[1])
out_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("results/csv")
out_dir.mkdir(parents=True, exist_ok=True)


def end_values(series, ctid):
    for item in series:
        if item["metric"].get("ctid") == str(ctid) and len(item["values"]) >= 2:
            values = item["values"]
            return float(values[-1][1]) - float(values[0][1])
    return math.nan


def backend_counts(path):
    counts = Counter()
    with gzip.open(path, "rt") as stream:
        for line in stream:
            point = json.loads(line)
            if point.get("type") == "Point" and point.get("metric") == "backend_responses":
                counts[point["data"]["tags"].get("backend", "unattributed")] += int(point["data"]["value"])
    return counts


rows = []
with (run_dir / "matrix.csv").open(newline="") as stream:
    matrix = list(csv.DictReader(stream))
for case in matrix:
    name = "-".join(case[key] for key in ("algorithm", "capacity", "traffic", "workload", "repetition"))
    marker = run_dir / f"{name}.ok"
    if not marker.exists():
        continue
    trial = run_dir / marker.read_text().strip()
    metrics = json.loads((trial / "summary.json").read_text())["metrics"]
    prometheus = json.loads((trial / "prometheus.json").read_text())
    counts = backend_counts(trial / "samples.json.gz")
    elapsed = float((trial / "end-epoch").read_text()) - float((trial / "start-epoch").read_text())
    row = {**case, "trial": str(trial), "elapsed_s": elapsed,
           "throughput_rps": metrics["http_reqs"]["rate"],
           "latency_avg_ms": metrics["http_req_duration"]["avg"],
           "latency_p50_ms": metrics["http_req_duration"]["med"],
           "latency_p95_ms": metrics["http_req_duration"]["p(95)"],
           "latency_p99_ms": metrics["http_req_duration"]["p(99)"],
           "error_rate": metrics["http_req_failed"]["value"],
           "dropped_iterations": metrics.get("dropped_iterations", {}).get("count", 0)}
    for ctid in (101, 102, 103):
        label = f"backend-{ctid - 100:02d}"
        row[f"requests_{ctid}"] = counts[label]
        quota = {"homogeneous": {101: 1, 102: 1, 103: 1},
                 "heterogeneous": {101: .5, 102: 1, 103: 1.5}}[case["capacity"]][ctid]
        cpu = end_values(prometheus["salt_ct_cpu_seconds_total"], ctid)
        throttled = end_values(prometheus["salt_ct_cpu_throttled_periods_total"], ctid)
        periods = end_values(prometheus["salt_ct_cpu_periods_total"], ctid)
        row[f"cpu_quota_util_{ctid}"] = cpu / (elapsed * quota)
        row[f"throttle_fraction_{ctid}"] = throttled / periods if periods > 0 else math.nan
    rows.append(row)

if not rows:
    raise SystemExit("No completed runs found; no analysis generated")
with (out_dir / "runs.csv").open("w", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader(); writer.writerows(rows)


def t95(df):
    z = 1.959963984540054
    return z + (z**3 + z)/(4*df) + (5*z**5 + 16*z**3 + 3*z)/(96*df**2) + (3*z**7 + 19*z**5 + 17*z**3 - 15*z)/(384*df**3)


groups = defaultdict(list)
for row in rows:
    groups[tuple(row[key] for key in ("algorithm", "capacity", "traffic", "workload"))].append(row)
summary = []
measurements = ("throughput_rps", "latency_avg_ms", "latency_p95_ms", "error_rate", "dropped_iterations",
                *(f"cpu_quota_util_{id}" for id in (101, 102, 103)),
                *(f"throttle_fraction_{id}" for id in (101, 102, 103)))
for key, group in sorted(groups.items()):
    result = dict(zip(("algorithm", "capacity", "traffic", "workload"), key))
    result["completed_repetitions"] = len(group)
    for metric in measurements:
        values = [float(row[metric]) for row in group if math.isfinite(float(row[metric]))]
        n = len(values)
        if not n:
            continue
        avg = stats.mean(values)
        sd = stats.stdev(values) if n > 1 else math.nan
        margin = t95(n - 1) * sd / math.sqrt(n) if n > 1 else math.nan
        result.update({f"{metric}_mean": avg, f"{metric}_median": stats.median(values),
                       f"{metric}_sd": sd, f"{metric}_ci95_low": avg - margin,
                       f"{metric}_ci95_high": avg + margin})
    summary.append(result)
fields = list(dict.fromkeys(field for row in summary for field in row))
with (out_dir / "summary.csv").open("w", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=fields)
    writer.writeheader(); writer.writerows(summary)
print(f"Completed {len(rows)}/{len(matrix)} runs across {len(groups)} combinations")
