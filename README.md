# Salt Farm Monitoring & Load Balancing

Research project comparing Round Robin (RR), Weighted Round Robin (WRR), and Least Connections (LC) across three FastAPI backends with homogeneous and heterogeneous CPU quotas.

## System architecture

![Existing Proxmox services with Nginx, three FastAPI backends, and monitoring](docs/diagrams/system.svg)

CT 100 runs Nginx and CT 101–103 run FastAPI. CT 104 hosts Prometheus and Grafana. The Proxmox host exports effective cgroup metrics. Clients use the private `.tripens` DNS zone. See [system specifications](docs/architecture.md) and [the experiment protocol](docs/methodology.md).

### Request and monitoring flow

<p align="center">
  <a href="docs/http-request-flowchart.svg">
    <img src="docs/http-request-flowchart.svg" alt="HTTP request flow from DNS lookup to the client response, with branches for Round Robin, Weighted Round Robin, and Least Connections" width="760">
  </a>
</p>

Prometheus periodically scrapes the three FastAPI backends and the Proxmox host collector. Grafana queries Prometheus to display request rates, latency, and container resource usage.

**Component map · source code**

| Layer | Source |
|---|---|
| Load balancer and algorithms | [`infrastructure/nginx/`](infrastructure/nginx/) |
| FastAPI application and sensor data | [`app/`](app/) |
| Prometheus and Grafana | [`monitoring/`](monitoring/) |
| k6 workloads | [`tests/`](tests/) |
| Proxmox deployment and Ansible | [`ansible/`](ansible/) · [`scripts/`](scripts/) |
| Architecture notes and experiment method | [`docs/architecture.md`](docs/architecture.md) · [`docs/methodology.md`](docs/methodology.md) |

## Screenshots

<table>
  <tr>
    <td width="50%" align="center">
      <strong>Salt Farm Dashboard</strong><br>
      <a href="docs/images/dashboard-tambak.png"><img src="docs/images/dashboard-tambak.png" alt="Salt Farm Monitoring System dashboard" width="100%"></a>
    </td>
    <td width="50%" align="center">
      <strong>Grafana Monitoring</strong><br>
      <a href="docs/images/grafana-monitoring.png"><img src="docs/images/grafana-monitoring.png" alt="Grafana dashboard with monitoring panels for three backends" width="100%"></a>
    </td>
  </tr>
  <tr>
    <td colspan="2" align="center">
      <strong>Proxmox Server View</strong><br>
      <a href="docs/images/proxmox-server-view.png"><img src="docs/images/proxmox-server-view.png" alt="Proxmox Server View for CT 100 through CT 104" width="100%"></a>
    </td>
  </tr>
</table>

## Components

- FastAPI dashboard and deterministic simulated sensor data on three identical backends.
- Nginx load balancer with switchable RR, WRR, and LC configurations.
- Prometheus metrics and Grafana panels for per-backend performance.
- k6 workloads and scripts for reproducible experiments.
- Bash deployment and capacity controls, plus Ansible orchestration for existing Proxmox LXC containers.

## Local development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r app/requirements.txt
uvicorn app.main:app --reload
```

The application is available at `http://127.0.0.1:8000`. API endpoints are listed in `docs/architecture.md`.

## Deployment

Deployment targets an existing Proxmox VE host and CT 100–104; it does not create containers. Read [deployment docs](docs/deployment.md) and [Ansible instructions](ansible/README.md) before applying changes. Ansible inventory and SSH credentials are local operator configuration and must not be committed.

## Experiments

Run k6 from a machine outside Proxmox. First measure an appropriate common baseline, then use the resulting low, medium, and high offered rates for every algorithm and capacity profile.

```bash
export BASE_URL=http://tambakgaram.tripens
export PVE_SSH=root@your-proxmox-host
scripts/run-pilot.sh system
scripts/run-pilot.sh direct
python3 scripts/summarize-pilot.py results/raw/<pilot-directory>
```

The documented lab pilot validated `BASELINE=20`, or 4, 10, and 18 req/s at the three load levels. Recalibrate for a different environment. Start the 360-run matrix with `scripts/run-experiment.sh`. Set `RUN_DIR` to the printed directory to resume with the same configuration. A `PAUSE` file in that directory stops the runner between trials. Each completed trial includes the before/after configuration, k6 results, load generator CPU, and Prometheus samples. Use k6 for client-side P95 and P99 latency.

The main workload uses salt farm sensor data. To benchmark PBKDF2 separately, set `BENCHMARK_PROFILE=pbkdf2` and use a separate result directory. [Methodology and result handling](docs/methodology.md). See the [deployment audit and measured pilot](docs/audit.md).

## Private local DNS (optional)

The deployment can expose `tambakgaram.tripens`, `monitoring.tripens`, and `proxmox.tripens` through a local Dnsmasq service. These names resolve only for clients configured to use the project's DNS server. See [DNS setup](docs/dns.md). Client resolver configuration requires explicit interface, profile, and DNS address environment variables.
