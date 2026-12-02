#!/usr/bin/env python3
"""Run k6 and record Linux load generator CPU, including the k6 process."""
import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path


def host_ticks():
    columns = Path("/proc/stat").read_text().splitlines()[0].split()[1:9]
    user, nice, system, idle, wait, irq, softirq, steal = map(int, columns)
    return sum((user, nice, system, idle, wait, irq, softirq, steal)), idle + wait


def busy_fraction(previous, current):
    elapsed = current[0] - previous[0]
    return 1 - (current[1] - previous[1]) / elapsed if elapsed else None


output = Path(sys.argv[1])
if output.exists():
    raise SystemExit(f"CPU artifact already exists: {output}")
before = resource.getrusage(resource.RUSAGE_CHILDREN)
start = time.monotonic()
initial = previous = host_ticks()
samples = []
process = subprocess.Popen(["k6", *sys.argv[2:]])
while True:
    try:
        status = process.wait(timeout=1)
        break
    except subprocess.TimeoutExpired:
        current = host_ticks()
        usage = busy_fraction(previous, current)
        if usage is not None:
            samples.append(usage)
        previous = current
after = resource.getrusage(resource.RUSAGE_CHILDREN)
elapsed = time.monotonic() - start
cpu_time = (after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime)
output.write_text(json.dumps({
    "elapsed_seconds": elapsed,
    "visible_cpus": len(os.sched_getaffinity(0)),
    "k6_average_cpu_cores": cpu_time / elapsed,
    "system_average_cpu_fraction": busy_fraction(initial, host_ticks()),
    "system_peak_1s_cpu_fraction": max(samples, default=None),
    "exit_status": status,
}, indent=2) + "\n")
raise SystemExit(status if status >= 0 else 128 - status)
