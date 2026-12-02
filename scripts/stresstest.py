#!/usr/bin/env python3
"""Run a reproducible k6 load test against the Salt Farm load balancer."""

from __future__ import annotations

import fcntl
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent


def env(name: str, default: str) -> str:
    return os.environ.get(name, default)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("level", nargs="?", choices=("low", "medium", "high"),
                        default=env("LEVEL", "medium"),
                        help="load level (default: medium; or LEVEL environment variable)")
    parser.add_argument("--base-url", default=env("BASE_URL", "http://tambakgaram.tripens"))
    parser.add_argument("--baseline", default=env("BASELINE", "200"), type=int,
                        help="reference requests per second (exploratory default: 200; use the pilot for research)")
    parser.add_argument("--profile", choices=("domain", "pbkdf2"), default=env("BENCHMARK_PROFILE", "domain"))
    parser.add_argument("--workload", choices=("uniform", "variable", "heavy"), default=env("WORKLOAD", "uniform"))
    parser.add_argument("--duration", default=env("DURATION", "60s"))
    parser.add_argument("--vus", default=env("VUS", "64"), type=int,
                        help="pre-allocated k6 virtual users")
    parser.add_argument("--max-vus", default=env("MAX_VUS", "128"), type=int,
                        help="maximum k6 virtual users")
    parser.add_argument("--cooldown", default=env("COOLDOWN", "10"), type=float,
                        help="cooldown after test, in seconds")
    parser.add_argument("--run-dir", default=env("RUN_DIR", ""), help="override result directory")
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")
    baseline_value = args.baseline
    level = args.level
    workload = args.workload
    duration = args.duration
    preallocated_vus = args.vus
    max_vus = args.max_vus
    cooldown_seconds = args.cooldown

    try:
        if baseline_value <= 0:
            raise ValueError
    except ValueError:
        print("BASELINE must be a positive integer", file=sys.stderr)
        return 2
    try:
        if cooldown_seconds < 0:
            raise ValueError
    except ValueError:
        print("COOLDOWN must be a non-negative number of seconds", file=sys.stderr)
        return 2
    if preallocated_vus <= 0 or max_vus < preallocated_vus:
        print("VUS must be positive and MAX_VUS must be at least VUS", file=sys.stderr)
        return 2

    level_percent = {"low": 20, "medium": 50, "high": 90}
    if level not in level_percent:
        print("LEVEL must be low, medium, or high", file=sys.stderr)
        return 2
    test_file = {"uniform": "uniform.js", "variable": "variable.js", "heavy": "heavy.js"}.get(workload)
    if test_file is None:
        print("WORKLOAD must be uniform or variable", file=sys.stderr)
        return 2
    rate = max(1, (baseline_value * level_percent[level] + 50) // 100)

    k6 = shutil.which("k6")
    if not k6:
        local_k6 = Path.home() / ".local/bin/k6"
        if local_k6.is_file() and os.access(local_k6, os.X_OK):
            k6 = str(local_k6)
    if not k6:
        print("k6 not found; install k6 or add it to PATH", file=sys.stderr)
        return 127

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    raw = ROOT / "results" / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    lock_file = (raw.parent / ".saltfarm-benchmark.lock").open("a")
    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("Another Salt Farm benchmark is active on this controller", file=sys.stderr)
        return 1
    try:
        if args.run_dir:
            output = ROOT / args.run_dir
            output.mkdir(parents=True, exist_ok=False)
        else:
            output = Path(tempfile.mkdtemp(prefix=f"stress-{args.profile}-{level}-{workload}-{timestamp}.", dir=raw))
    except FileExistsError:
        print("Choose a new --run-dir; previous results are preserved", file=sys.stderr)
        return 2

    print(f"Target: {base_url} | rate: {rate} req/s ({level}) | workload: {workload} | duration: {duration}")
    try:
        with urlopen(f"{base_url}/health", timeout=5) as response:
            if response.status != 200:
                raise RuntimeError(f"health check returned HTTP {response.status}")
        with urlopen(f"{base_url}/api/backend", timeout=10) as response:
            headers = "".join(f"{key}: {value}\n" for key, value in response.headers.items())
        (output / "lb-headers.txt").write_text(headers)
    except (URLError, TimeoutError, RuntimeError) as error:
        print(f"Health check failed for {base_url}: {error}", file=sys.stderr)
        return 1

    started = datetime.now(timezone.utc).isoformat()
    (output / "config.txt").write_text(
        f"started_utc={started}\nbase_url={base_url}\nrate={rate}\n"
        f"level={level}\nworkload={workload}\nprofile={args.profile}\nduration={duration}\n"
    )
    command = [
        k6,
        "run",
        "--summary-export",
        str(output / "summary.json"),
        "--out",
        f"json={output / 'samples.json.gz'}",
        str(ROOT / "tests" / test_file),
    ]
    run_env = os.environ.copy()
    run_env.pop("RPS", None)
    run_env.update(
        BASE_URL=base_url,
        RATE=str(rate),
        DURATION=duration,
        VUS=str(preallocated_vus),
        MAX_VUS=str(max_vus),
        BENCHMARK_PROFILE=args.profile,
    )
    log_path = output / "k6.log"
    with log_path.open("w") as log:
        try:
            process = subprocess.Popen(
                command,
                cwd=ROOT,
                env=run_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
        except (OSError, TypeError, ValueError) as error:
            message = f"Could not start k6: {error}"
            print(message, file=sys.stderr)
            log.write(message + "\n")
            return 127
        assert process.stdout is not None
        for line in process.stdout:
            print(line, end="")
            log.write(line)
            log.flush()
        status = process.wait()

    (output / "finished_utc.txt").write_text(datetime.now(timezone.utc).isoformat() + "\n")
    with (output / "config.txt").open("a") as config:
        config.write(f"k6_exit_code={status}\n")
    print(f"Results: {output}")
    print("Grafana: http://monitoring.tripens/d/saltfarm/salt-farm-monitoring")
    if cooldown_seconds > 0:
        time.sleep(cooldown_seconds)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
