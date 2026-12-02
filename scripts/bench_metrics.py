"""Shared calculations for archived Prometheus counters."""
import math


def samples(series, ctid):
    for item in series:
        if item["metric"].get("ctid") == str(ctid):
            return [(float(t), float(value)) for t, value in item["values"]]
    return []


def delta(values):
    if len(values) < 2 or any(b[1] < a[1] for a, b in zip(values, values[1:])):
        return math.nan, math.nan
    return values[-1][1] - values[0][1], values[-1][0] - values[0][0]


def first_near_quota(cpu_samples, quota):
    """First observed 15-second interval averaging at least 95% of quota."""
    for start, (time, _) in enumerate(cpu_samples):
        for end in range(start + 1, len(cpu_samples)):
            if cpu_samples[end][0] - time < 15:
                continue
            cpu, seconds = delta(cpu_samples[start:end + 1])
            if cpu / (seconds * quota) >= .95:
                return cpu_samples[end][0]
            break
    return math.nan


def host_cpu(series):
    counters = {}
    for item in series:
        mode = item["metric"].get("mode")
        values = [(float(t), float(value)) for t, value in item["values"]]
        count, _ = delta(values)
        counters[mode] = count
    total = sum(counters.values())
    return 1 - counters.get("idle", math.nan) / total if total > 0 else math.nan
