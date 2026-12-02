#!/usr/bin/env python3
"""Choose the weakest passing RR reference rate from completed pilot sweeps."""
import csv
import sys
from collections import defaultdict
from pathlib import Path

passed = defaultdict(list)
for name in sys.argv[1:]:
    root = Path(name)
    if not (root / "pilot.done").is_file():
        raise SystemExit(f"Pilot has no completion marker: {root}")
    with (root / "summary.csv").open() as stream:
        for row in csv.DictReader(stream):
            if row["algorithm"] == "rr" and row["target_backend"] == "lb" and row["sustainable"] == "True":
                key = row["capacity"], row["workload"]
                passed[key].append(int(row["offered_rps"]))
expected = {(capacity, workload)
            for capacity in ("homogeneous", "heterogeneous")
            for workload in ("uniform", "variable")}
missing = expected - passed.keys()
if missing:
    raise SystemExit(f"No sustainable measurement for {', '.join('/'.join(x) for x in sorted(missing))}")
print(min(max(passed[key]) for key in expected))
