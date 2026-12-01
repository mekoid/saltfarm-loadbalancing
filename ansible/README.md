# Ansible deployment

Run this playbook from the repository root on Kali or another Ansible controller. It connects to Proxmox over SSH and provisions the existing CT 100–104 through `pct`.

## Configure the inventory

```bash
cp ansible/inventory.ini.example ansible/inventory.ini
```

Set `ansible_host` to the Proxmox management address and `collector_ip` to the Proxmox address reachable from CT 104. Use an SSH agent or pass `--private-key`. Keep the working inventory local. The Proxmox host needs `/etc/saltfarm/network.env` with IP addresses for all five running containers. See [Deployment](../docs/deployment.md) and [Local DNS](../docs/dns.md).

## Preview and deploy

```bash
ansible-playbook ansible/deploy.yml --check -e saltfarm_capacity=heterogeneous -e saltfarm_algorithm=wrr
ansible-playbook ansible/deploy.yml -e saltfarm_capacity=heterogeneous -e saltfarm_algorithm=wrr
```

Check mode verifies inventory and container prerequisites and previews source synchronization. Package and service changes, and post-deployment HTTP checks, run during a full deployment.

The play installs FastAPI and Nginx, sets and verifies the effective cgroup CPU quotas, applies the chosen Nginx configuration, and checks the API and algorithm header. It then deploys the monitoring stack and checks Prometheus, Grafana, and collector readiness.

Reapplying the same application, service unit, capacity, and algorithm skips unnecessary backend restarts and Nginx reloads. The monitoring stage uses the existing Bash installer, which still refreshes packages and restarts monitoring services on each run.

## Change the benchmark profile

With the services already deployed, skip both installers to switch CPU quotas and the algorithm and run the application health checks.

```bash
ansible-playbook ansible/deploy.yml \
  -e deploy_application=false -e deploy_monitoring=false \
  -e saltfarm_capacity=homogeneous -e saltfarm_algorithm=lc
```
