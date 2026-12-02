# UAS repository and deployment audit

Audit performed on 2 December 2026 (WIB).

## Deployment and verification

- CT 100–104 were already running. Backend resources remained 2 visible vCPUs, 512 MiB RAM, and 2 GiB disk each. The two Uvicorn workers per backend were checked in both the service configuration and process list.
- The rolling update backed up the CT definitions, Nginx configuration, Grafana dashboard, network interfaces file and application sources to a root-only directory on Proxmox. It installed the workload code on CT 101–103 and the revised Grafana dashboard on CT 104.
- Each backend returned the same source and dataset SHA-256 hashes. All three domain workload endpoints and the PBKDF2 medium endpoint returned HTTP 200 on each backend.
- Nginx syntax validation passed. The RR and WRR templates differ only by substitution at deployment. LC adds `least_conn;`. Proxy timeouts, keepalive and disabled retry remain shared. The verifier checks the live configuration against each selected algorithm and confirms its response header.
- All three application, monitoring and management URLs were reachable. The host management UI uses the lab's certificate, so the HTTPS probe checked connectivity with certificate verification disabled.
- Prometheus reported all three backend targets and the host collector up. The Grafana dashboard includes application throughput, mean/P50/P95/P99, errors, backend distribution, CPU relative to quota, throttling, host usage and Nginx CPU.
- Bash syntax, Python compilation, diagram XML and Ansible syntax checks passed. A quoting bug in the optional DNS client helper was fixed without applying resolver changes.

## Measured system pilot

The first sweep ran 12 RR trials on both capacities and both workloads at 200, 350 and 450 req/s from the external controller. Each measurement lasted 22 seconds. The following are selected actual measurements.

| Capacity / workload | Offered req/s | Achieved req/s | k6 P95 | Dropped | Host CPU | Nginx quota used | Controller CPU | CT 101 quota used / throttled periods |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Homogeneous / uniform | 450 | 449.91 | 13.52 ms | 0 | 61.6% | 8.7% | 24.9% | 74.7% / 1.0% |
| Homogeneous / variable | 450 | 449.52 | 31.55 ms | 0 | 65.6% | 8.9% | 27.5% | 81.2% / 4.0% |
| Heterogeneous / uniform | 200 | 199.99 | 10.94 ms | 0 | 31.8% | 5.6% | 16.1% | 74.8% / 6.1% |
| Heterogeneous / uniform | 350 | 255.90 | 4,001.87 ms | 663 | 47.4% | 8.3% | 20.6% | 99.9% / 100% |
| Heterogeneous / variable | 200 | 108.80 | 11,746.58 ms | 797 | 43.9% | 6.3% | 21.5% | 100% / 100% |

CT 101 was first to reach the near-quota threshold in both overloaded cases shown. These runs show a backend bottleneck despite substantial spare average capacity in Nginx and the host. The controller's peak one-second CPU use across the first sweep was 54.2%. The controller-wide reading can include unrelated processes and virtualization overhead. The k6-only CPU average was recorded separately. Drops and long tail latency are reported separately from HTTP errors. The initial sweep did not establish a sustainable heterogeneous variable rate, so a lower-rate sweep is required before fixing the shared baseline.

The 80 req/s follow-up for heterogeneous RR with variable traffic achieved 71.51 req/s with P95 3,888.97 ms and zero dropped iterations. CT 101 used 99.4% of its quota and was throttled in 100% of observed periods. A direct 65 req/s medium-workload trial to CT 101 achieved 16.58 req/s, with 631 drops, 8.5% HTTP failures, and 100% throttled periods. These overloaded points are bounds, not acceptable calibration rates.

## Shared baseline validation

The lower-rate heterogeneous RR sweep measured 19.99 req/s with P95 44.27 ms at 20 req/s offered. At 40 req/s, P95 reached 1,049.42 ms. The validated common baseline is 20 req/s, corresponding to 4 / 10 / 18 req/s. This baseline follows the weakest measured reference profile.

The 18 req/s variable workload passed verification in all six algorithm/capacity profiles. Observed P95 was 95.22 / 54.30 / 45.32 ms for homogeneous RR / WRR / LC and 52.66 / 34.61 / 46.05 ms for heterogeneous RR / WRR / LC. No dropped iterations were recorded. Each profile has a saved configuration snapshot with effective quotas, verified application and dataset identity, and the observed upstream weights.

## Direct backend pilot

Nine direct trials used the medium workload and heterogeneous quotas. The highest tested passing rates were 20 req/s for CT 101, 100 req/s for CT 102, and 75 req/s for CT 103. CT 101 failed at 65 req/s and CT 103 failed at 150 req/s. CT 102 was not tested above 100 req/s. The initial CT 101 sweep used a 32-second request timeout and the follow-up used 8 seconds. These passing rates are lower bounds at different test points, so they do not establish an empirical capacity ratio.

## Result provenance

The earlier PBKDF2 matrix was stopped between runs. Its 19 completed runs are retained as a separate legacy record. The domain benchmark uses a new manifest and result directory. The first matrix attempt lost connectivity to Proxmox on 2 December 2026 at about 03:51 WIB, so the audited snapshot has **0/360 completed matrix cases**. The pilot measurements are available separately. Resume the matrix with the existing manifest after access is restored.

Raw deployment, pilot and matrix artifacts are kept locally under `results/raw/`, which Git ignores. The local run controller records k6 metrics and CPU observations, including unsuccessful cases and dropped iterations. Compare the standalone rates with the theoretical 1:2:3 weights only after measuring all three nodes.
