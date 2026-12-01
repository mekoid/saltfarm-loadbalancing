# Optional local DNS

Dnsmasq can provide the private `.tripens` zone for clients on a trusted LAN. No public DNS provider or public domain is used. Use only addresses assigned in the target environment.

| Local name | Destination |
|---|---|
| `tambakgaram.tripens` | Proxmox LAN address; host-published HTTP port → Nginx CT 100 |
| `monitoring.tripens` | Same Proxmox LAN address; Nginx virtual host → Grafana CT 104:3000 |
| `proxmox.tripens` | Same Proxmox LAN address, HTTPS port 8006 |

Dnsmasq's configuration template is `infrastructure/proxmox/tripens-dnsmasq.conf`. The deployment script renders the host address and upstream resolver into a host-only configuration. DNS requests for other zones are forwarded upstream; `.tripens` names remain local. The application and monitoring virtual hosts are handled by Nginx CT 100 so switching RR/WRR/LC does not remove the Grafana proxy.

The Proxmox host and Kali client addresses, interface names, and upstream resolver vary by installation. Review `scripts/deploy-local-dns.sh` and `scripts/configure-kali-dns.sh`, back up resolver settings, and substitute the current values before running. The client script uses NetworkManager and should be adapted to the active connection profile. Do not commit private resolver output or host-specific backups.

Verify from a configured client:

```bash
dig tambakgaram.tripens
nslookup monitoring.tripens
curl -I http://tambakgaram.tripens/
curl -I http://monitoring.tripens/
curl -kI https://proxmox.tripens:8006/
```

Proxmox's default TLS certificate may not be trusted for the private DNS name. `curl -k` above is only for connectivity verification; use a trusted certificate for normal use.
