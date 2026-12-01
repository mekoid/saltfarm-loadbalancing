# Architecture

The system flow diagram is at the top of the repository [README](../README.md#architecture). This page documents service roles, capacity scenarios, and API routes.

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
