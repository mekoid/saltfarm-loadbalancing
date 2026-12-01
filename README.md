# Salt Farm Monitoring & Load Balancing

Research project comparing Round Robin (RR), Weighted Round Robin (WRR), and Least Connections (LC) across three FastAPI backends with homogeneous and heterogeneous CPU quotas.

## System Architecture / Block Diagram

<p align="center">
  <a href="docs/system-architecture.html">
    <img src="docs/system-architecture.svg" alt="Salt Farm Monitoring system block diagram, from the salt pond dashboard through Nginx load balancing and monitoring" width="100%">
  </a>
</p>

Open the [interactive architecture diagram](docs/system-architecture.html) to switch capacity scenarios and load balancing algorithms or select a node to view its role. The pond illustration represents the dashboard using simulated sensor data; the system does not use physical IoT devices.

### System specifications

| Component | CT ID | Visible vCPU | CPU limit (heterogeneous / homogeneous) | RAM | Disk | FastAPI workers |
|---|---:|---:|---:|---:|---:|---:|
| Nginx load balancer | 100 | 1 | 1 | 256 MB | 1 GB | — |
| Backend 01 | 101 | 2 | 0.5 / 1 | 512 MB | 2 GB | 2 |
| Backend 02 | 102 | 2 | 1 / 1 | 512 MB | 2 GB | 2 |
| Backend 03 | 103 | 2 | 1.5 / 1 | 512 MB | 2 GB | 2 |
| Monitoring (Prometheus + Grafana) | 104 | 1 | 1 | 1,024 MB | 3 GB | — |

All backends run the same application and deterministic dataset. RAM, disk, visible vCPU count, and worker count are controlled variables; CPU capacity changes through the container quota. Total backend CPU capacity remains 3 CPUs in both scenarios.

| Capacity scenario | Backend 01 | Backend 02 | Backend 03 | WRR weights |
|---|---:|---:|---:|---:|
| Homogeneous | 1 CPU | 1 CPU | 1 CPU | 1 : 1 : 1 |
| Heterogeneous | 0.5 CPU | 1 CPU | 1.5 CPU | 1 : 2 : 3 |

The configuration checked on **December 2, 2026** had the heterogeneous capacity scenario active. Nginx was running RR at that time; the heterogeneous WRR profile uses weights 1:2:3.

### Request and monitoring flow

```mermaid
flowchart LR
  classDef client fill:#eaf0f2,stroke:#536b76,color:#20323a,stroke-width:2px
  classDef network fill:#d9f2ee,stroke:#08776d,color:#075950,stroke-width:2px
  classDef balancer fill:#fff1d6,stroke:#c47a18,color:#70420b,stroke-width:2px
  classDef backend1 fill:#e1f0ff,stroke:#3b82b4,color:#173c59,stroke-width:2px
  classDef backend2 fill:#eee8ff,stroke:#7963b7,color:#382c63,stroke-width:2px
  classDef backend3 fill:#e5f4e7,stroke:#448b58,color:#244c30,stroke-width:2px
  classDef monitor fill:#fce8e5,stroke:#c45e50,color:#642e28,stroke-width:2px
  classDef host fill:#f0eafb,stroke:#8660aa,color:#442c5c,stroke-width:2px

  subgraph CLIENTS[Clients]
    Browser[Web dashboard]
    K6[k6 load generator]
  end

  subgraph PVE[Proxmox VE · vmbr1]
    DNS[Dnsmasq · .tripens zone]
    LB[CT 100 · Nginx<br/>RR · WRR · Least Connections]
    B1[CT 101 · FastAPI<br/>2 workers · quota 0.5 / 1 (het/hom)]
    B2[CT 102 · FastAPI<br/>2 workers · quota 1 / 1 (het/hom)]
    B3[CT 103 · FastAPI<br/>2 workers · quota 1.5 / 1 (het/hom)]
    Prom[CT 104 · Prometheus]
    Grafana[CT 104 · Grafana]
    Cgroup[Proxmox host cgroup collector]
  end

  Browser -. DNS lookup .-> DNS
  K6 -. DNS lookup .-> DNS
  Browser -->|HTTP request| LB
  K6 -->|test traffic| LB
  LB -->|RR equal weight · WRR weight 1 · LC min active connections| B1
  LB -->|RR equal weight · WRR weight 2 · LC min active connections| B2
  LB -->|RR equal weight · WRR weight 3 · LC min active connections| B3
  B1 -->|API response| LB
  B2 -->|API response| LB
  B3 -->|API response| LB
  LB -->|HTTP response| Browser
  LB -->|HTTP response| K6
  LB -->|Grafana reverse proxy| Grafana
  B1 -. /metrics .-> Prom
  B2 -. /metrics .-> Prom
  B3 -. /metrics .-> Prom
  Cgroup -. CPU quota · throttling · memory .-> Prom
  Prom --> Grafana

  class Browser,K6 client
  class DNS network
  class LB balancer
  class B1 backend1
  class B2 backend2
  class B3 backend3
  class Prom,Grafana monitor
  class Cgroup host
```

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
uvicorn app.main:app --app-dir app --reload
```

The application is available at `http://127.0.0.1:8000`. API endpoints are listed in `docs/architecture.md`.

## Deployment

Deployment targets an existing Proxmox VE host and CT 100–104; it does not create containers. Read [deployment docs](docs/deployment.md) and [Ansible instructions](ansible/README.md) before applying changes. Ansible inventory and SSH credentials are local operator configuration and must not be committed.

## Load testing

Example low-level check through the configured load balancer:

```bash
python3 scripts/stresstest.py low --duration 20s
```

The calibrated default baseline is 400 req/s: low/medium/high offer 80/200/360 req/s. Add `--workload variable` for the 50/30/20 light/medium/heavy mix, `--workload heavy` to make every request run the heavy CPU workload, or `--baseline N` to set another baseline. A short heavy overload check is `python3 scripts/stresstest.py high --workload heavy --baseline 334 --duration 10s --vus 512 --max-vus 1500`. See [methodology](docs/methodology.md) and `python3 scripts/stresstest.py --help` for options. Generated measurements belong in `results/` and are excluded from Git by default; publish only reviewed, anonymized summaries.

To benchmark `/api/statistics` specifically, run `RPS=100 DURATION=60s k6 run tests/statistics.js`. Override `BASE_URL`, `RPS`, `DURATION`, `VUS`, and `MAX_VUS` as needed; output includes per-backend response counts.

The workload benchmark accepts `RPS` and defaults `BASE_URL` to the local load balancer: `k6 run -e RPS=100 tests/benchmark.js`.

## Private local DNS (optional)

The deployment can expose `tambakgaram.tripens`, `monitoring.tripens`, and `proxmox.tripens` through a local Dnsmasq service. These names resolve only for clients configured to use the project's DNS server. See [DNS setup](docs/dns.md). Client resolver configuration requires explicit interface, profile, and DNS address environment variables.
