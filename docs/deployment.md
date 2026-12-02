# Deployment

This project deploys into an existing Proxmox VE host with five running Debian LXC containers (CT 100–104). It does not create or resize containers. The automation configures application services, Nginx, monitoring, and experiment capacity. Network changes are separate, explicit operations.

## Prerequisites

- Root SSH access to Proxmox using a key or agent; never store passwords in the repository.
- Existing CTs 100–104 running, with working network connectivity and `/etc/saltfarm/network.env` on Proxmox.
- Kali/Linux controller with Bash, Python 3, curl, and k6 for load tests.
- For Ansible: `ansible-core` on the controller and SSH access to Proxmox.

## Ansible deployment

Copy `ansible/inventory.ini.example` to `ansible/inventory.ini`, then set the host and `collector_ip` to values reachable in the target environment. The playbook synchronizes the deployment files over SSH, installs the application and Nginx, then applies and verifies the selected capacity and algorithm.

```bash
ansible -i ansible/inventory.ini proxmox -m ping
ansible-playbook -i ansible/inventory.ini ansible/deploy.yml --syntax-check
ansible-playbook -i ansible/inventory.ini ansible/deploy.yml
```

See [Ansible README](../ansible/README.md) for variables and safe operation details. The playbook does not configure bridge, DHCP, NAT, DNS, host firewall, management address, or SSH.

## Bash deployment on Proxmox

The source tree must be present on the Proxmox host. From its project directory:

```bash
scripts/deploy.sh
COLLECTOR_IP=<proxmox-address-reachable-from-CT-104> scripts/deploy-monitoring.sh
scripts/switch-capacity.sh homogeneous   # or heterogeneous
scripts/switch-algorithm.sh rr           # rr, wrr, or lc
scripts/health-check.sh rr
```

`deploy.sh` uses `pct exec` and `pct push`; package installation is limited to required packages. The capacity switch verifies effective cgroup quotas. Algorithm changes run `nginx -t` before reload.

## Rolling workload update on an existing deployment

From the Proxmox checkout, run `scripts/deploy-workloads.sh` between benchmarks. It stores the CT configurations, current Nginx configuration, application files, Grafana dashboard and network interfaces configuration in a root-only backup on Proxmox. It rolls the three backends one at a time, checks the new workload profile, updates the Grafana dashboard, and restores the original files if verification fails.

Install `scripts/verify-experiment.py` beside the switch scripts on Proxmox. External matrix runs use it to record the effective configuration before and after every case. Keep the controller's application source and deployed backend source in sync.

## Optional networking and DNS

`scripts/internal-network.sh` can create a private bridge and DHCP/NAT when upstream DHCP does not reach the LXC containers. Review the script and create a backup before using it. `scripts/deploy-local-dns.sh` and `scripts/configure-kali-dns.sh` configure private DNS and a client resolver; adapt the LAN address and DNS upstream first. These scripts are intentionally excluded from the default Ansible playbook.

## Verification and artifacts

Run `scripts/health-check.sh <rr|wrr|lc>` on Proxmox. From the load generator, run `python3 scripts/stresstest.py low`; choose `medium` or `high` for greater offered load. Generated logs and measurements are ignored by Git by default; review and anonymize any evidence before publishing.
