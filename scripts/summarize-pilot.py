#!/usr/bin/env python3
"""Summarize measured pilot cases and identify a conservative common baseline."""
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

from bench_metrics import delta, first_near_quota, host_cpu, samples

root = Path(sys.argv[1])
with (root / "cases.csv").open() as stream:
    cases = list(csv.DictReader(stream))
rows = []
for case in cases:
    trial = root / case["case"]
    if not all((trial / name).is_file() for name in ("summary.json", "generator.json", "prometheus.json")):
        continue
    k6 = json.loads((trial / "summary.json").read_text())["metrics"]
    generator = json.loads((trial / "generator.json").read_text())
    prometheus = json.loads((trial / "prometheus.json").read_text())
    expected = float(case["offered_rps"])
    count, dropped = k6["http_reqs"]["count"], k6.get("dropped_iterations", {}).get("count", 0)
    error_rate = k6["http_req_failed"]["value"]
    throughput = k6["http_reqs"]["rate"]
    p95 = k6["http_req_duration"]["p(95)"]
    cpu_gen = generator["system_average_cpu_fraction"]
    quota_map = (1, 1, 1) if case["capacity"] == "homogeneous" else (.5, 1, 1.5)
    stats = {}
    near = {}
    for node, quota in zip((100, 101, 102, 103), (1, *quota_map)):
        data = samples(prometheus["salt_ct_cpu_seconds_total"], node)
        cores, elapsed = delta(data)
        stats[f"cpu_quota_{node}"] = cores / elapsed / quota if elapsed > 0 else math.nan
        throttled, _ = delta(samples(prometheus["salt_ct_cpu_throttled_periods_total"], node))
        periods, _ = delta(samples(prometheus["salt_ct_cpu_periods_total"], node))
        stats[f"throttled_period_pct_{node}"] = 100 * throttled / periods if periods > 0 else math.nan
        if node != 100:
            t = first_near_quota(data, quota)
            if math.isfinite(t):
                near[node] = t
    row = {
        **case, "throughput_rps": throughput, "average_ms": k6["http_req_duration"]["avg"],
        "p95_ms": p95, "p99_ms": k6["http_req_duration"]["p(99)"],
        "error_rate": error_rate, "dropped_iterations": dropped,
        "generator_cpu": cpu_gen, "generator_peak": generator["system_peak_1s_cpu_fraction"],
        "k6_cores": generator["k6_average_cpu_cores"],
        "host_cpu": host_cpu(prometheus["salt_host_cpu_seconds_total"]), **stats,
        "first_backend_near_quota": "/".join(str(i) for i in near if near[i] == min(near.values())),
        "sustainable": (count > 0 and throughput >= .97 * expected and p95 <= 250
                        and error_rate <= .01 and dropped / max(count + dropped, 1) <= .01
                        and not k6.get("config_mismatches", {}).get("count")
                        and cpu_gen is not None and cpu_gen < .85 and stats["cpu_quota_100"] < .90),
    }
    rows.append(row)
if not rows:
    raise SystemExit("No completed cases found")
with (root / "summary.csv").open("w", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
references = defaultdict(list)
for row in rows:
    key = (row["capacity"], row["algorithm"], row["workload"], row["target_backend"])
    references[key].append(row)
any_bad = False
lower_bounds = []
for key, measurements in sorted(references.items()):
    ok = [r for r in measurements if r["sustainable"]]
    if ok:
        lower_bounds.append(max(int(row["offered_rps"]) for row in ok))
    else:
        any_bad = True
    print(*key, "highest tested sustainable rate", lower_bounds[-1] if ok else "not established")
if not any_bad and len(rows) == len(cases) and (root / "pilot.done").is_file():
    baseline = min(lower_bounds)
    (root / "sustainable-floor.txt").write_text(f"{baseline}\n")
    print("Shared verified floor for these cases:", baseline)
print(f"Archived {len(rows)}/{len(cases)} listed cases")
