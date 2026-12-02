#!/usr/bin/env python3
"""Lock a matrix directory to one source revision and measurement protocol."""
import hashlib
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

trial_root = Path(sys.argv[1])
locked = ("app/main.py", "app/workloads.py", "app/dataset/generate.py", "tests/common.js",
          "tests/uniform.js", "tests/variable.js", "scripts/run-experiment.sh", "scripts/matrix.py",
          "scripts/verify-experiment.py", "scripts/measure-k6.py", "scripts/capture-prometheus.py",
          "scripts/experiment-manifest.py",
          "infrastructure/nginx/rr.conf", "infrastructure/nginx/wrr.conf", "infrastructure/nginx/lc.conf")
configuration = (
    "BASE_URL", "PROMETHEUS_URL", "BASELINE", "BENCHMARK_PROFILE", "REPETITIONS",
    "SEED", "VUS", "MAX_VUS", "WARMUP", "DURATION", "COOLDOWN", "K6_VERSION",
    "REQUEST_TIMEOUT", "GRACEFUL_STOP", "MIN_CPU_SAMPLES",
)
for name in ("BASE_URL", "PROMETHEUS_URL"):
    parsed = urlsplit(os.environ[name])
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password or parsed.query:
        raise SystemExit(f"{name} must be an HTTP(S) service URL without credentials or query string")
document = {
    "schema": 2,
    "configuration": {key: os.environ[key] for key in configuration},
    "source_files": {path: hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in locked},
    "app_source_sha256": hashlib.sha256(b"".join(Path(path).read_bytes() for path in locked[:3])).hexdigest(),
    "matrix_sha256": hashlib.sha256((trial_root / "matrix.csv").read_bytes()).hexdigest(),
}
path = trial_root / "manifest.json"
if path.exists():
    if json.loads(path.read_text()) != document:
        raise SystemExit("Manifest differs. Use a new RUN_DIR or restore the original files and settings.")
elif list(trial_root.glob("*.ok")):
    raise SystemExit("Legacy results have no manifest. Start a new RUN_DIR.")
else:
    with path.open("x") as stream:
        json.dump(document, stream, indent=2, sort_keys=True)
        stream.write("\n")
print(document["app_source_sha256"])
