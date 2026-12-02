# System architecture

![System block diagram](diagrams/system.svg)

One existing Proxmox VE host runs five LXC containers. Nginx serves the Salt Farm application and forwards the Grafana virtual host. Prometheus scrapes each FastAPI instance and a Proxmox host collector. The collector reads the host-side cgroup v2 of each CT, including the effective CPU quota.

| CT | Service | Visible vCPU | RAM | Root disk | Application workers |
|---|---|---:|---:|---:|---:|
| 100 | Nginx | 1 | 256 MiB | 1 GiB | — |
| 101 | FastAPI | 2 | 512 MiB | 2 GiB | 2 |
| 102 | FastAPI | 2 | 512 MiB | 2 GiB | 2 |
| 103 | FastAPI | 2 | 512 MiB | 2 GiB | 2 |
| 104 | Prometheus and Grafana | 1 | 1,024 MiB | 3 GiB | — |

The [HTTP request flowchart](http-request-flowchart.svg) shows routing through Nginx. The [experiment protocol](methodology.md) describes the CPU profiles and how the active configuration is verified.

## Routes

| Route | Function |
|---|---|
| `/`, `/health` | Dashboard and health check |
| `/api/sensors`, `/api/history` | Current observation and historical dataset |
| `/api/statistics`, `/api/prediction` | Dashboard aggregates and simple daily estimate |
| `/api/workload/{light,medium,heavy}` | Sensor read, rolling statistics, and crystallizer simulation |
| `/api/benchmark/pbkdf2/{light,medium,heavy}` | Separate synthetic benchmark |
| `/api/backend`, `/metrics` | Identity and deployment fingerprints, and Prometheus metrics |

All workers use the same deterministic 168 hourly sensor readings. The dashboard datasets and API remain compatible with the existing frontend.

## Client addresses

| Address | Service |
|---|---|
| `http://tambakgaram.tripens` | Salt Farm dashboard and API through CT 100 |
| `http://monitoring.tripens` | Grafana through CT 100 |
| `https://proxmox.tripens:8006` | Proxmox management |
| `http://monitoring.tripens:9090` | Prometheus on the lab network |

The names come from private Dnsmasq. See [DNS setup](dns.md) for environment prerequisites.
