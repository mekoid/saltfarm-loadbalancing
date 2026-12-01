# Salt Farm Monitoring & Load Balancing

Research project comparing Round Robin (RR), Weighted Round Robin (WRR), and Least Connections (LC) across three FastAPI backends with homogeneous and heterogeneous CPU quotas.

## Field Monitoring & System Architecture

<p align="center">
  <img src="docs/field-monitoring.svg" alt="Ilustrasi animasi kondisi tambak garam dengan telemetry sensor simulasi" width="100%">
</p>

Ilustrasi lapangan di atas adalah visualisasi data simulasi penelitian. Tidak ada sensor IoT fisik yang terpasang; setiap backend menghasilkan dataset deterministik yang sama.

```mermaid
flowchart LR
  classDef client fill:#eaf0f2,stroke:#536b76,color:#20323a,stroke-width:2px
  classDef dns fill:#d9f2ee,stroke:#08776d,color:#075950,stroke-width:2px
  classDef ingress fill:#fff1d6,stroke:#c47a18,color:#70420b,stroke-width:2px
  classDef backend1 fill:#e1f0ff,stroke:#3b82b4,color:#173c59,stroke-width:2px
  classDef backend2 fill:#eee8ff,stroke:#7963b7,color:#382c63,stroke-width:2px
  classDef backend3 fill:#e5f4e7,stroke:#448b58,color:#244c30,stroke-width:2px
  classDef observe fill:#fce8e5,stroke:#c45e50,color:#642e28,stroke-width:2px
  classDef host fill:#f0eafb,stroke:#8660aa,color:#442c5c,stroke-width:2px

  subgraph CLIENTS[Client & Load Generator]
    Browser[Browser<br/>tambakgaram.tripens]
    K6[k6<br/>constant arrival rate]
  end

  DNS[Dnsmasq<br/>Private zone .tripens]

  subgraph PROXMOX[Proxmox VE · private bridge vmbr1]
    LB[CT 100 · Nginx<br/>RR · WRR · Least Connections<br/>Grafana reverse proxy]

    subgraph POOL[Homogeneous application and deterministic dataset]
      B1[CT 101 · Backend 01<br/>FastAPI · 2 workers · 512 MB · 2 GB<br/>2 vCPU · CPU 1 / 0.5 · WRR 1]
      B2[CT 102 · Backend 02<br/>FastAPI · 2 workers · 512 MB · 2 GB<br/>2 vCPU · CPU 1 / 1 · WRR 2]
      B3[CT 103 · Backend 03<br/>FastAPI · 2 workers · 512 MB · 2 GB<br/>2 vCPU · CPU 1 / 1.5 · WRR 3]
    end

    MON[CT 104 · Prometheus + Grafana<br/>Metrics · dashboards · retention]
    CG[Proxmox host cgroup collector<br/>CPU quota · throttling · memory]
  end

  Browser -. DNS lookup .-> DNS
  K6 -. DNS lookup .-> DNS
  Browser -->|HTTP dashboard| LB
  K6 -->|HTTP load| LB
  LB -->|balanced requests| B1
  LB -->|balanced requests| B2
  LB -->|balanced requests| B3
  LB -->|Grafana proxy| MON
  MON -. scrape /metrics .-> B1
  MON -. scrape /metrics .-> B2
  MON -. scrape /metrics .-> B3
  MON -. host resource metrics .-> CG

  class Browser,K6 client
  class DNS dns
  class LB ingress
  class B1 backend1
  class B2 backend2
  class B3 backend3
  class MON observe
  class CG host
```

Backend profiles in the schema are shown as **homogeneous CPU limit / heterogeneous CPU limit**. RAM, disk, application, dataset, and worker count stay fixed; only the CPU quota changes between capacity scenarios. Weighted Round Robin uses weights **1:2:3** for the heterogeneous scenario and **1:1:1** for the homogeneous scenario.

**Component map · click to open source**

```mermaid
flowchart LR
  classDef client fill:#e2e8f0,stroke:#475569,color:#0f172a,stroke-width:2px
  classDef dns fill:#ccfbf1,stroke:#0f766e,color:#134e4a,stroke-width:2px
  classDef network fill:#dbeafe,stroke:#2563eb,color:#172554,stroke-width:2px
  classDef balancer fill:#fef3c7,stroke:#d97706,color:#78350f,stroke-width:3px
  classDef backend1 fill:#dbeafe,stroke:#2563eb,color:#172554,stroke-width:2px
  classDef backend2 fill:#fce7f3,stroke:#db2777,color:#831843,stroke-width:2px
  classDef backend3 fill:#ede9fe,stroke:#7c3aed,color:#3b0764,stroke-width:2px
  classDef monitoring fill:#dcfce7,stroke:#16a34a,color:#14532d,stroke-width:2px
  classDef host fill:#f3e8ff,stroke:#9333ea,color:#581c87,stroke-width:2px

  subgraph Clients["Clients"]
    Browser["Browser"]
    K6["k6 load generator"]
  end

  subgraph PVE["Proxmox VE · existing containers"]
    DNS["Dnsmasq<br/>local .tripens DNS"]
    Ingress["Host port forwarding<br/>80 · 3000 · 9090"]
    PVEUI["Proxmox UI<br/>HTTPS :8006"]
    Bridge["vmbr1 private bridge<br/>DHCP · NAT"]
    Collector["cgroup collector<br/>:9105"]
    Cgroups["Host cgroup metrics"]

    subgraph Services["LXC services"]
      LB["CT 100 · Nginx<br/>RR · WRR · LC<br/>App + Grafana proxy"]
      B1["CT 101 · Backend 01<br/>FastAPI · 2 workers<br/>2 vCPU · 512 MB"]
      B2["CT 102 · Backend 02<br/>FastAPI · 2 workers<br/>2 vCPU · 512 MB"]
      B3["CT 103 · Backend 03<br/>FastAPI · 2 workers<br/>2 vCPU · 512 MB"]
      MON["CT 104 · Prometheus + Grafana"]
    end
  end

  Browser -. "DNS lookup" .-> DNS
  K6 -. "DNS lookup" .-> DNS
  Browser -->|"web traffic"| Ingress
  K6 -->|"constant arrival rate"| Ingress
  Browser -->|"management"| PVEUI
  Ingress -->|":80"| LB
  Ingress -->|":3000 / :9090"| MON
  LB -->|"application requests"| B1
  LB -->|"application requests"| B2
  LB -->|"application requests"| B3
  LB -->|"monitoring.tripens"| MON
  MON -. "scrape /metrics" .-> B1
  MON -. "scrape /metrics" .-> B2
  MON -. "scrape /metrics" .-> B3
  MON -. "scrape :9105" .-> Collector
  Collector --> Cgroups
  Bridge --- LB
  Bridge --- B1
  Bridge --- B2
  Bridge --- B3
  Bridge --- MON

  class Browser,K6 client
  class DNS dns
  class Ingress,Bridge network
  class PVEUI,Collector,Cgroups host
  class LB balancer
  class B1 backend1
  class B2 backend2
  class B3 backend3
  class MON monitoring

  linkStyle 0,1 stroke:#0f766e,stroke-width:2px,stroke-dasharray:5 4
  linkStyle 2,3,5,7,8,9 stroke:#2563eb,stroke-width:2px
  linkStyle 4 stroke:#9333ea,stroke-width:2px
  linkStyle 6,10 stroke:#16a34a,stroke-width:2px
  linkStyle 11,12,13,14,15 stroke:#16a34a,stroke-width:2px,stroke-dasharray:5 4
  linkStyle 16,17,18,19,20 stroke:#64748b,stroke-width:1px
```

**Component map · click to open source**

| Layer | Source |
|---|---|
| Load balancer and algorithms | [`infrastructure/nginx/`](infrastructure/nginx/) |
| FastAPI application and sensor data | [`app/`](app/) |
| Prometheus and Grafana | [`monitoring/`](monitoring/) |
| k6 workloads | [`tests/`](tests/) |
| Proxmox deployment and Ansible | [`ansible/`](ansible/) · [`scripts/`](scripts/) |
| Architecture notes and experiment method | [`docs/architecture.md`](docs/architecture.md) · [`docs/methodology.md`](docs/methodology.md) |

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
