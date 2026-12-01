# Salt Farm Monitoring & Load Balancing

Research project comparing Round Robin (RR), Weighted Round Robin (WRR), and Least Connections (LC) across three FastAPI backends with homogeneous and heterogeneous CPU quotas.

## System Architecture

<p align="center">
  <a href="docs/system-architecture.html">
    <img src="docs/system-architecture.svg" alt="Skema terpadu dari dashboard kondisi tambak ke Nginx load balancer, backend FastAPI, dan monitoring" width="100%">
  </a>
</p>

**Buka [diagram interaktif](docs/system-architecture.html)** untuk memilih kapasitas homogen/heterogen, mengganti RR/WRR/Least Connections, dan memilih node untuk melihat perannya. Diagram menunjukkan satu alur utuh: tampilan kondisi tambak berbasis data simulasi → browser atau k6 → DNS lokal → Nginx → backend terpilih → Prometheus/Grafana dan metrik cgroup host.

Ilustrasi tambak adalah visualisasi aplikasi, bukan sensor IoT fisik. Seluruh backend menggunakan aplikasi dan dataset deterministik yang sama. RAM, disk, worker, serta vCPU terlihat sama; hanya quota CPU yang berubah antarprofil. Pada WRR heterogen, bobot backend adalah 1:2:3.

**Component map · click to open source**

**Buka [diagram interaktif](docs/system-architecture.html)** untuk memilih kapasitas homogen/heterogen, mengganti RR/WRR/Least Connections, dan memilih node untuk melihat perannya. Skema tunggal ini mengikuti alur dashboard tambak berbasis data simulasi → browser atau k6 → DNS lokal → Nginx → backend terpilih → Prometheus/Grafana dan metrik cgroup host.

Ilustrasi tambak adalah visualisasi aplikasi, bukan sensor IoT fisik. Seluruh backend memakai aplikasi dan dataset deterministik yang sama. RAM, disk, worker, serta vCPU terlihat sama; hanya quota CPU yang berubah antarprofil. Pada WRR heterogen, bobot backend adalah 1:2:3.

Untuk menjalankan versi interaktif secara lokal, buka file HTML di browser atau jalankan `python3 -m http.server 8000 --directory docs` lalu buka `http://localhost:8000/system-architecture.html`.

**Component map · click to open source**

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
      <strong>Dashboard tambak garam</strong><br>
      <a href="docs/images/dashboard-tambak.png"><img src="docs/images/dashboard-tambak.png" alt="Dashboard Salt Farm Monitoring System" width="100%"></a>
    </td>
    <td width="50%" align="center">
      <strong>Grafana monitoring</strong><br>
      <a href="docs/images/grafana-monitoring.png"><img src="docs/images/grafana-monitoring.png" alt="Grafana dashboard dengan panel monitoring tiga backend" width="100%"></a>
    </td>
  </tr>
  <tr>
    <td colspan="2" align="center">
      <strong>Proxmox Server View</strong><br>
      <a href="docs/images/proxmox-server-view.png"><img src="docs/images/proxmox-server-view.png" alt="Tampilan Proxmox Server View untuk CT 100 sampai CT 104" width="100%"></a>
    </td>
  </tr>
</table>

Klik gambar untuk membuka ukuran penuh. Screenshot dashboard dan Grafana diambil langsung dari layanan pada 2 Desember 2026; screenshot Proxmox berasal dari tampilan yang diberikan untuk proyek ini. Grafik RPS/latency Grafana tampak mendekati nol karena tidak ada load test aktif saat screenshot diambil. Data dashboard memakai timestamp dataset simulasi yang deterministik.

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
