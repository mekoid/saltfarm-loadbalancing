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

from bench_metrics import delta, first_near_quota, host_cpu, samples


run_dir = Path(sys.argv[1])
out_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("results/csv")
out_dir.mkdir(parents=True, exist_ok=True)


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
    near_quota = {}
    for ctid in (101, 102, 103):
        label = f"backend-{ctid - 100:02d}"
        row[f"requests_{ctid}"] = counts[label]
        quota = {"homogeneous": {101: 1, 102: 1, 103: 1},
                 "heterogeneous": {101: .5, 102: 1, 103: 1.5}}[case["capacity"]][ctid]
        cpu_samples = samples(prometheus["salt_ct_cpu_seconds_total"], ctid)
        cpu, sample_seconds = delta(cpu_samples)
        throttled, _ = delta(samples(prometheus["salt_ct_cpu_throttled_periods_total"], ctid))
        periods, _ = delta(samples(prometheus["salt_ct_cpu_periods_total"], ctid))
        row[f"cpu_quota_util_{ctid}"] = cpu / (sample_seconds * quota) if sample_seconds > 0 else math.nan
        row[f"throttle_fraction_{ctid}"] = throttled / periods if periods > 0 else math.nan
        first = first_near_quota(cpu_samples, quota)
        if math.isfinite(first):
            near_quota[ctid] = first
    row["first_backend_near_quota"] = "/".join(
        str(ctid) for ctid in near_quota if near_quota[ctid] == min(near_quota.values())
    )
    row["requests_unattributed"] = counts["unattributed"]
    row["successful_rps"] = row["throughput_rps"] * (1 - row["error_rate"])
    cpu_rates = [row[f"cpu_quota_util_{ctid}"] for ctid in (101, 102, 103)]
    row["backend_cpu_spread"] = max(cpu_rates) - min(cpu_rates) if all(map(math.isfinite, cpu_rates)) else math.nan
    row["host_cpu_util"] = host_cpu(prometheus.get("salt_host_cpu_seconds_total", []))
    lb, seconds = delta(samples(prometheus["salt_ct_cpu_seconds_total"], 100))
    row["nginx_quota_util"] = lb / seconds if seconds > 0 else math.nan
    generator = trial / "generator.json"
    observed = json.loads(generator.read_text()) if generator.is_file() else {}
    for key in ("k6_average_cpu_cores", "system_average_cpu_fraction", "system_peak_1s_cpu_fraction"):
        val = observed.get(key)
        row[key] = val if val is not None else math.nan
    rows.append(row)

if not rows:
    raise SystemExit("No completed runs found; no analysis generated")
with (out_dir / "runs.csv").open("w", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader(); writer.writerows(rows)


def t95(df):
    # Student's t critical values for the designed 2–10 sample groups.
    critical = (12.7062, 4.3027, 3.1824, 2.7764, 2.5706, 2.4469, 2.3646, 2.3060, 2.2622)
    if df <= len(critical):
        return critical[df - 1]
    z = 1.959963984540054
    return z + (z**3 + z)/(4*df) + (5*z**5 + 16*z**3 + 3*z)/(96*df**2) + (3*z**7 + 19*z**5 + 17*z**3 - 15*z)/(384*df**3)


groups = defaultdict(list)
for row in rows:
    groups[tuple(row[key] for key in ("algorithm", "capacity", "traffic", "workload"))].append(row)
summary = []
measurements = ("throughput_rps", "successful_rps", "latency_avg_ms", "latency_p50_ms", "latency_p95_ms",
                "latency_p99_ms", "error_rate", "dropped_iterations", "requests_unattributed",
                "backend_cpu_spread", "host_cpu_util", "nginx_quota_util", "k6_average_cpu_cores",
                "system_average_cpu_fraction", "system_peak_1s_cpu_fraction",
                *(f"requests_{id}" for id in (101, 102, 103)),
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
