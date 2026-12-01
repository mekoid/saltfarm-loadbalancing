# Proxmox integration

The project expects existing LXC containers with IDs 100–104. Host scripts use `pct` and keep their generated state under `/etc/saltfarm/`. Container network reservations and the Proxmox address are installation-specific and must be configured locally.

`scripts/internal-network.sh` is an explicit network setup path for cases where upstream DHCP does not reach the LXC bridge. It creates a private bridge, dnsmasq DHCP/DNS, and NAT after checks and backup. `scripts/backup-network.sh` captures host and CT network configuration. Review both scripts and confirm the egress interface/subnet before applying. Do not commit generated backups, lease files, or access credentials.

Application and monitoring deployment are handled by `scripts/deploy.sh` and `scripts/deploy-monitoring.sh`; Ansible orchestration is documented in `ansible/README.md`.
