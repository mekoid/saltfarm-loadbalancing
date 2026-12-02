# Experiment methodology

![Experiment flowchart](diagrams/experiment.svg)

## Controlled variables and algorithms

| Profile | CT 101 quota | CT 102 quota | CT 103 quota | RR and LC weights | WRR weights |
|---|---:|---:|---:|---|---|
| Homogeneous | 1 | 1 | 1 | 1:1:1 | 1:1:1 |
| Heterogeneous | 0.5 | 1 | 1.5 | 1:1:1 | 1:2:3 |

The quota is expressed in CPU cores. Total quota is three cores in both cases. Every backend has two visible CPUs, two Uvicorn workers, 512 MiB RAM, and a 2 GiB root disk. Each backend serves the same source and seed 241 dataset. Nginx uses its default RR for RR and WRR, and `least_conn` for LC. Proxy timeouts, retry behavior and keepalive are held constant. WRR weights come from the configured quota ratio `0.5:1:1.5 = 1:2:3`. Compare measured standalone throughput ratios against this theoretical ratio.

`switch-capacity.sh` checks `/sys/fs/cgroup/lxc/<id>/cpu.max` after every profile application. The matrix records a verification snapshot before and after each trial, covering live quota, visible CPU count, RAM, disk, worker configuration, Nginx active header, upstream weights, and application and dataset hashes.

## Workload

| Tier | Computation |
|---|---|
| Light | Read the newest observation and classify water level. |
| Medium | Compute rolling mean and sample deviation for five fields over 6-, 24-, and 72-hour windows. The fixed dataset produces 57,210 value visits. |
| Heavy | Integrate water loss and salt precipitation in a shallow crystallizer across 24 humidity/wind scenarios and 96,768 total steps. |

The crystallizer model is a simplified deterministic estimate under specified brine and pond assumptions. Uniform traffic calls the medium endpoint. Variable traffic schedules 50% light, 30% medium, and 20% heavy. The separate PBKDF2 profile retains fixed iteration counts of 12,000, 40,000, and 120,000. It has its own namespace and result directory.

## Calibration

Run the system and direct pilots from the external controller. The system pilot probes RR across both capacities and both workload types. The direct pilot uses the existing ports 8101–8103 and measures each heterogeneous backend at several offered rates using the medium endpoint. The highest tested sustainable rate is a lower bound if the next rate has not been tested.

The pilot checks for throughput ≥97% of offered load, P95 ≤250 ms, error and dropped shares ≤1% each, load generator average CPU below 85%, and Nginx CPU below 90% of quota. Inspect CPU and throttling for the host and each CT. Use `python3 scripts/select-baseline.py <system-pilot-directory> [<additional-system-pilot-directory> ...]` to select the weakest passing reference profile. Set `BASELINE` and run `scripts/run-pilot.sh verify` to exercise all algorithms and both capacity profiles at the planned high level.

## Matrix and recovery

The shared offered rates are 20%, 50%, and 90% of the validated baseline. The full matrix is 3 algorithms × 2 capacity profiles × 3 traffic levels × 2 workloads × 10 repeats = **360 runs**. Each of the ten repetition blocks contains all 36 combinations in a randomized order derived from seed 241. The default warm-up, measurement and cooldown are 10 s, 30 s and 10 s. The 30-second measurement requires at least three CPU and throttling samples per relevant CT. k6 controls arrivals, and dropped iterations are recorded separately from HTTP errors. The external controller records total CPU and k6 CPU consumption. Prometheus archives original scrape timestamps for quota, throttling and host usage.

The first run creates a unique result directory and a manifest of shared rates, runner settings, and source hashes. Pass the same `RUN_DIR` and settings to resume. The runner skips completed cases, retains failed attempts, and retries once. Create `PAUSE` inside the run directory to stop between cases, then remove it to resume. Keep pilot artifacts and prior workload versions in separate directories. Use `RUN_LIMIT=36` on a new matrix to finish the first repetition across all combinations before resuming the same directory for the remaining nine blocks.

Use `python3 scripts/analyze.py RUN_DIR OUT_DIR` to calculate per-run metrics, group statistics, and 95% confidence intervals. A backend is flagged as first near saturation when its observed CPU average reaches at least 95% of quota over a window of at least 15 seconds. Treat same-window observations as ties. Evaluate throttling, latency, error, and drops alongside this flag. Equal request counts can consume very different fractions of each backend's quota.

[Earlier PBKDF2 measurements](legacy-pbkdf2.md) are historical.
