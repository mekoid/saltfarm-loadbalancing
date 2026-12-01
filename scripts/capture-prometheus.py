#!/usr/bin/env python3
"""Archive the observed Prometheus series for one actual k6 run."""
import json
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
    query = urlencode({"query": metric, "start": start, "end": end, "step": 5})
    with urlopen(f"{base}/api/v1/query_range?{query}", timeout=10) as response:
        data = json.load(response)
    if data["status"] != "success":
        raise RuntimeError(f"Prometheus query failed: {metric}: {data}")
    archive[metric] = data["data"]["result"]
(trial / "prometheus.json").write_text(json.dumps(archive, separators=(",", ":")))
