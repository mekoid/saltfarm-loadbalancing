# Ansible deployment

This playbook orchestrates deployment on the **existing** Proxmox host and LXC CT 100–104. Container configuration continues to use the project's idempotent `pct exec`/`pct push` scripts. It does not create containers or alter bridges, DHCP, NAT, DNS, management IP, gateway, firewall, or SSH settings.

## Prerequisites

- Ansible on the Kali/controller machine.
- SSH key or an SSH agent authorized for the Proxmox account in the local inventory; SSH host key checking stays enabled.
- Working `/etc/saltfarm/network.env` on Proxmox and all five existing CTs running.

Create inventory from the example and adjust `collector_ip` to the Proxmox address reachable from CT 104:

```bash
cp ansible/inventory.ini.example ansible/inventory.ini
ansible -i ansible/inventory.ini proxmox -m ping
ansible-playbook -i ansible/inventory.ini ansible/deploy.yml --check
ansible-playbook -i ansible/inventory.ini ansible/deploy.yml
```

The check mode is a preview only; shell scripts that manage Proxmox/LXC are not fully check-mode aware. The actual play uses the same deployment scripts as the tested Bash workflow, then applies the chosen capacity and algorithm and runs the health check. Override inventory variables with `-e`, for example:

```bash
ansible-playbook -i ansible/inventory.ini ansible/deploy.yml \
  -e saltfarm_capacity=heterogeneous -e saltfarm_algorithm=wrr
```

Application/monitoring deployment can be independently skipped with `-e deploy_application=false` or `-e deploy_monitoring=false`. SSH passwords and Grafana credentials are not stored in this directory. Existing DNS configuration is preserved and managed separately by `scripts/deploy-local-dns.sh`.
