# Architecture

```mermaid
flowchart LR
  subgraph Client["Kali client / load generator"]
    K6["k6"]
    Browser["Web browser"]
  end

  subgraph PVE["Proxmox VE host"]
    DNS["Dnsmasq<br/>local .tripens zone<br/>upstream DNS forwarding"]
    Ports["Published host ports<br/>HTTP 80, 3000, 9090"]
    PVEUI["Proxmox UI<br/>HTTPS 8006"]
    Collector["cgroup metrics collector<br/>HTTP 9105"]
    HostCG["Host parent cgroups<br/>/sys/fs/cgroup/lxc"]
    Bridge["vmbr1 · private LXC bridge<br/>DHCP reservations · NAT"]

    subgraph LXC["Existing LXC containers"]
      LB["CT 100 · Nginx<br/>RR / WRR / LC<br/>app + Grafana reverse proxy"]
      B1["CT 101 · Backend 01<br/>FastAPI · 2 workers<br/>2 vCPU visible · 512 MB"]
      B2["CT 102 · Backend 02<br/>FastAPI · 2 workers<br/>2 vCPU visible · 512 MB"]
      B3["CT 103 · Backend 03<br/>FastAPI · 2 workers<br/>2 vCPU visible · 512 MB"]
      MON["CT 104 · Monitoring<br/>Prometheus + Grafana"]
    end
  end

  Browser -. "DNS lookup" .-> DNS
  K6 -. "DNS lookup" .-> DNS
  Browser -->|"application / Grafana HTTP"| Ports
  K6 -->|"HTTP load"| Ports
  Browser -->|"Proxmox HTTPS"| PVEUI
  Ports -->|"port 80"| LB
  Ports -->|"ports 3000 / 9090"| MON
  LB -->|"Host: tambakgaram.tripens"| B1
  LB -->|"balanced requests"| B2
  LB -->|"balanced requests"| B3
  LB -->|"Host: monitoring.tripens"| MON
  MON -->|"scrape /metrics"| B1
  MON -->|"scrape /metrics"| B2
  MON -->|"scrape /metrics"| B3
  MON -->|"scrape cgroup metrics"| Collector
  Collector -->|"read cgroup counters"| HostCG
  Bridge --- LB
  Bridge --- B1
  Bridge --- B2
  Bridge --- B3
  Bridge --- MON
```

The project uses existing Proxmox LXC containers. The deployment's default internal bridge subnet is `172.29.240.0/24`; addresses and ports are configured on the Proxmox host and should be treated as environment-specific. Container IDs are configurable only by adapting the deployment scripts and playbook.

## Services

| Container | Service | Default listener |
|---|---|---|
| CT 100 | Nginx reverse proxy and load balancer | HTTP 80 |
| CT 101–103 | FastAPI + Uvicorn, two workers each | HTTP 8000 |
| CT 104 | Prometheus, Grafana | 9090, 3000 |

Nginx serves the application and proxies Grafana by virtual host. RR and LC use equal server weights; WRR uses equal weights for homogeneous capacity and 1:2:3 for heterogeneous capacity. A Proxmox-host collector reads parent cgroup metrics so CPU quota and throttling correspond to each LXC.

CPU quota scenarios (the number of visible vCPUs stays the same):

| Capacity scenario | Backend 01 | Backend 02 | Backend 03 |
|---|---:|---:|---:|
| Homogeneous | 1 core | 1 core | 1 core |
| Heterogeneous | 0.5 core | 1 core | 1.5 cores |

## Application API

`/`, `/health`, `/api/sensors`, `/api/history`, `/api/statistics`, `/api/prediction`, `/api/backend`, `/api/workload/{light,medium,heavy}`, and `/metrics`.

## Optional private DNS

Dnsmasq can serve the local `.tripens` zone. A-records point to the Proxmox host's LAN address; Nginx routes application and Grafana by `Host`, while Proxmox UI uses port 8006. Configure the actual LAN and upstream DNS addresses per installation; do not publish credentials or client-specific resolver settings.
