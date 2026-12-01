#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source /etc/saltfarm/network.env
host_ip=$(ip -o -4 addr show dev vmbr0 | awk '{split($4, a, "/"); print a[1]; exit}')
upstream_dns=$(awk '/^nameserver / {print $2; exit}' /etc/resolv.conf)
for address in "$host_ip" "$upstream_dns" "$IP100" "$IP104"; do
    [[ $address =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || exit 1
done
[[ $host_ip != "$upstream_dns" ]]
[[ $(ip -4 route get "$upstream_dns") == *'dev vmbr0'* ]]
pct status 100 | grep -q running
pct status 104 | grep -q running
backup=$(mktemp -d /root/saltfarm-tripens.XXXXXXXX)
chmod 700 "$backup"
cp -a /etc/saltfarm/dhcp.conf "$backup/internal-dns.conf"
cp -a /etc/saltfarm/publish.nft "$backup/publish.nft"
if [[ -f /etc/saltfarm/tripens.conf ]]; then cp -a /etc/saltfarm/tripens.conf "$backup/tripens.conf"; fi
pct pull 100 /etc/nginx/conf.d/saltfarm.conf "$backup/nginx-saltfarm.conf"
if pct exec 100 -- test -f /etc/nginx/conf.d/saltfarm-monitoring.conf; then
    pct pull 100 /etc/nginx/conf.d/saltfarm-monitoring.conf "$backup/nginx-monitoring.conf"
fi
pct pull 104 /etc/systemd/system/grafana-server.service.d/saltfarm.conf "$backup/grafana-service.conf"
sed -e "s/@HOST_IP@/$host_ip/g" -e "s/@UPSTREAM_DNS@/$upstream_dns/g" \
    infrastructure/proxmox/tripens-dnsmasq.conf > /etc/saltfarm/tripens.conf
dnsmasq --test --conf-file=/etc/saltfarm/tripens.conf
cat > /etc/systemd/system/saltfarm-tripens-dns.service <<'UNIT'
[Unit]
Description=Salt Farm private tripens DNS for LAN clients
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0
[Service]
Type=simple
ExecStart=/usr/sbin/dnsmasq --keep-in-foreground --conf-file=/etc/saltfarm/tripens.conf
Restart=on-failure
RestartSec=5s
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable saltfarm-tripens-dns.service
systemctl restart saltfarm-tripens-dns.service
systemctl is-active saltfarm-tripens-dns.service

candidate=$(mktemp)
trap 'rm -f "$candidate"' EXIT
sed "s/@MONITORING_IP@/$IP104/g" infrastructure/nginx/monitoring.conf > "$candidate"
pct push 100 "$candidate" /etc/nginx/conf.d/saltfarm-monitoring.candidate
pct exec 100 -- bash -se <<'CT'
target=/etc/nginx/conf.d/saltfarm-monitoring.conf
if [[ -f $target ]]; then cp -a "$target" "$target.previous"; fi
mv /etc/nginx/conf.d/saltfarm-monitoring.candidate "$target"
if ! nginx -t; then
    if [[ -f $target.previous ]]; then mv "$target.previous" "$target"; else rm -f "$target"; fi
    exit 1
fi
rm -f "$target.previous"
systemctl reload nginx
CT
algorithm=$(pct exec 100 -- sed -n 's/^[[:space:]]*add_header X-LB-Algorithm \(rr\|wrr\|lc\) always;/\1/p' /etc/nginx/conf.d/saltfarm.conf)
[[ $algorithm =~ ^(rr|wrr|lc)$ ]]
scripts/switch-algorithm.sh "$algorithm"

pct exec 104 -- bash -se <<'CT'
dropin=/etc/systemd/system/grafana-server.service.d/saltfarm.conf
if ! grep -q '^Environment=GF_SERVER_ROOT_URL=http://monitoring.tripens/$' "$dropin"; then
    printf 'Environment=GF_SERVER_ROOT_URL=http://monitoring.tripens/\nEnvironment=GF_SERVER_DOMAIN=monitoring.tripens\n' >> "$dropin"
fi
systemctl daemon-reload
systemctl restart grafana-server
CT
scripts/publish-ports.sh "$host_ip"
dig +short @"$host_ip" tambakgaram.tripens A | grep -Fx "$host_ip"
dig +short @"$host_ip" monitoring.tripens A | grep -Fx "$host_ip"
dig +short @"$host_ip" proxmox.tripens A | grep -Fx "$host_ip"
dig +short @"$host_ip" deb.debian.org A | grep -Eq '^[0-9]+\.'
curl -fsS --retry 10 --retry-delay 2 --retry-connrefused -H 'Host: tambakgaram.tripens' "http://$IP100/health" >/dev/null
curl -fsS --retry 10 --retry-delay 2 --retry-connrefused -H 'Host: monitoring.tripens' "http://$IP100/api/health" >/dev/null
printf 'Backup: %s\nDNS: %s:53; upstream: %s\n' "$backup" "$host_ip" "$upstream_dns"
