#!/usr/bin/env python3
"""Collect and validate the live experiment configuration on Proxmox."""
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


def read(*args):
    return subprocess.check_output(args, text=True, timeout=15).strip()


def require(condition, detail):
    if not condition:
        raise SystemExit(f"Experiment verification failed: {detail}")


def probe(url, parse):
    for attempt in range(3):
        try:
            with urlopen(url, timeout=5) as response:
                return parse(response)
        except (URLError, TimeoutError):
            if attempt == 2:
                raise
            time.sleep(1)


capacity, algorithm = sys.argv[1:]
quotas = {"homogeneous": (1, 1, 1), "heterogeneous": (.5, 1, 1.5)}[capacity]
require(algorithm in ("rr", "wrr", "lc"), "unknown algorithm")
weights = (1, 2, 3) if (capacity, algorithm) == ("heterogeneous", "wrr") else (1, 1, 1)
env = dict(re.findall(r"^IP(10[0-4])=([0-9.]+)$",
                      Path("/etc/saltfarm/network.env").read_text(), re.MULTILINE))
require(len(env) == 5, "network inventory missing container addresses")
require(Path("/etc/saltfarm/capacity").read_text().strip() == capacity, "active capacity differs")
raw = read("pct", "exec", "100", "--", "cat", "/etc/nginx/conf.d/saltfarm.conf")
require(("least_conn;" in raw) == (algorithm == "lc"), "least_conn directive mismatch")
upstream = re.findall(r"\bserver\s+(\S+):8000\s+weight=(\d+)\b", raw)
require(upstream == [(env[str(node)], str(weight)) for node, weight in zip(range(101, 104), weights)],
        "Nginx upstream differs")
header = probe(f"http://{env['100']}/health", lambda response: response.headers.get("X-LB-Algorithm"))
require(header == algorithm, "active Nginx header differs")
data = []
for node, expected_quota in zip(range(101, 104), quotas):
    ctid = str(node)
    config = dict(line.split(": ", 1) for line in read("pct", "config", ctid).splitlines() if ": " in line)
    quota, period = Path(f"/sys/fs/cgroup/lxc/{node}/cpu.max").read_text().split()
    require(quota != "max" and int(quota) == int(period) * expected_quota, f"CT {node} quota mismatch")
    visible = int(read("pct", "exec", ctid, "--", "nproc"))
    require(visible == 2 and config.get("cores") == "2", f"CT {node} visible CPUs: {visible}")
    require(config.get("memory") == "512" and config.get("rootfs", "").endswith("size=2G"),
            f"CT {node} memory or disk differs")
    unit = read("pct", "exec", ctid, "--", "systemctl", "show", "saltfarm", "-p", "ExecStart", "--value")
    require(re.search(r"--workers 2(?:\s|$)", unit), f"CT {node} Uvicorn worker setting differs")
    parent = read("pct", "exec", ctid, "--", "systemctl", "show", "saltfarm", "-p", "MainPID", "--value")
    children = read("pct", "exec", ctid, "--", "ps", "--ppid", parent, "-o", "args=").splitlines()
    require(sum("multiprocessing.spawn import spawn_main" in child for child in children) == 2,
            f"CT {node} Uvicorn worker process count differs")
    app = probe(f"http://{env[ctid]}:8000/api/backend", json.load)
    require(app.get("hostname") == f"backend-{node - 100:02d}", f"CT {node} hostname differs")
    require(app.get("workload_profile") == "saltfarm-domain-v1", f"CT {node} workload version differs")
    data.append({"ctid": node, "visible_vcpus": visible, "cpu_max": f"{quota} {period}",
                 "ram_mib": 512, "disk_gib": 2, "workers": 2,
                 "dataset_sha256": app["dataset_sha256"], "dataset_rows": app["dataset_rows"],
                 "source_sha256": app["source_sha256"], "workload_profile": app["workload_profile"],
                 "pbkdf2_iterations": app["iterations"]})
for name in ("dataset_sha256", "dataset_rows", "source_sha256", "pbkdf2_iterations"):
    require(all(item[name] == data[0][name] for item in data), f"{name} differs among backends")
print(json.dumps({"capacity": capacity, "algorithm": algorithm, "weights": weights, "backends": data}, indent=2))
