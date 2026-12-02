#!/usr/bin/env python3
"""Archive the observed Prometheus series for one actual k6 run."""
import json
import math
import os
import sys
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

trial = Path(sys.argv[1])
start = float((trial / "start-epoch").read_text())
end = float((trial / "end-epoch").read_text())
base = os.environ.get("PROMETHEUS_URL", "http://monitoring.tripens:9090").rstrip("/")
metrics = [
    "salt_ct_cpu_seconds_total", "salt_ct_cpu_throttled_seconds_total",
    "salt_ct_cpu_periods_total", "salt_ct_cpu_throttled_periods_total",
    "salt_ct_quota_cores", "salt_ct_memory_bytes", "salt_ct_memory_limit_bytes",
    "salt_ct_network_receive_bytes_total", "salt_ct_network_transmit_bytes_total",
    "salt_ct_collector_success", "salt_host_cpu_seconds_total",
    "salt_host_memory_available_bytes", "salt_host_memory_total_bytes",
    "salt_host_root_used_bytes", "salt_host_root_size_bytes",
    "salt_host_thin_pool_percent", "salt_active_requests",
]
archive = {}
for metric in metrics:
    # A range vector returns original scrape times. A query_range of an instant
    # vector repeats the last scraped counter on each evaluation step.
    span = max(1, math.ceil(end - start) + 1)
    query = urlencode({"query": f"{metric}[{span}s]", "time": end})
    with urlopen(f"{base}/api/v1/query?{query}", timeout=10) as response:
        data = json.load(response)
    if data["status"] != "success":
        raise RuntimeError(f"Prometheus query failed: {metric}: {data}")
    archive[metric] = [
        {**series, "values": [point for point in series["values"] if start <= point[0] <= end]}
        for series in data["data"]["result"]
    ]
min_samples = int(os.getenv("MIN_CPU_SAMPLES", "2"))
for metric in ("salt_ct_cpu_seconds_total", "salt_ct_cpu_periods_total",
               "salt_ct_cpu_throttled_periods_total"):
    observed = {s["metric"].get("ctid") for s in archive[metric] if len(s["values"]) >= min_samples}
    if not {"100", "101", "102", "103"} <= observed:
        raise RuntimeError(f"Insufficient samples for {metric}: {observed}")
pending = trial / ".prometheus.pending"
pending.write_text(json.dumps(archive, separators=(",", ":")))
pending.replace(trial / "prometheus.json")
