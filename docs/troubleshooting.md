# Troubleshooting

## LXC containers have no IPv4 address

Check `ip -br address`, `ip route`, bridge membership (`bridge link`), DHCP client logs, and packet flow (`tcpdump -ni <bridge> port 67 or port 68`). Confirm a DHCP Offer arrives and inspect DNS with `getent ahostsv4 deb.debian.org` inside the container. If upstream DHCP does not bridge to LXC, review `scripts/internal-network.sh`; it uses a private bridge with dnsmasq reservations and NAT. Back up Proxmox and CT network configuration first. Do not modify the management interface or gateway as part of this workaround.

## Backend services

On Proxmox, use `pct status <id>`, `pct exec <id> -- systemctl status saltfarm`, and `pct exec <id> -- journalctl -u saltfarm`. Check reserved addresses in `/etc/saltfarm/network.env` and verify `/health` and `/metrics` directly on port 8000.

## Nginx algorithm switch

Run `scripts/switch-algorithm.sh rr|wrr|lc` on Proxmox. If validation fails, inspect `nginx -t` output and the rendered upstream config. The script validates before reload and restores its prior config if the reload fails. Check `X-LB-Algorithm` on an application response.

## Prometheus/Grafana

Check service status in CT 104 and Prometheus targets at `/targets`. The host cgroup collector must be reachable from CT 104 and read `/sys/fs/cgroup/lxc/<CTID>` on the Proxmox host. In unprivileged LXC, the container's own `cpu.max` may not show the effective Proxmox quota. If Grafana package installation exhausts disk, inspect free space and package cache before retrying; keep retention short and avoid installing unused plugins.

## APT repository errors

Proxmox Enterprise repositories require a subscription. Use the official Debian repositories for Debian packages and do not disable or rewrite Proxmox repositories blindly.
