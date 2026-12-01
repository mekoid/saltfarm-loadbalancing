#!/usr/bin/env bash
set -euo pipefail
# Publish only the project ports; the management address and routes stay intact.
source /etc/saltfarm/network.env
host_ip=${1:?Usage: $0 PROXMOX_VMbr0_IP}
[[ $host_ip =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]
ip -4 addr show dev vmbr0 | grep -Fq "$host_ip/"
for port in 80 8080 3000 9090 8101 8102 8103; do
    if ss -H -lnt "sport = :$port" | grep -q .; then
        echo "Port $port is already in use" >&2; exit 1
    fi
done
install -d -m 700 /etc/saltfarm
cat > /etc/saltfarm/publish.nft <<EOF
table ip saltfarm_publish {
    chain prerouting {
        type nat hook prerouting priority dstnat; policy accept;
        iifname "vmbr0" ip daddr $host_ip tcp dport 80 dnat to $IP100:80
        iifname "vmbr0" ip daddr $host_ip tcp dport 8080 dnat to $IP100:80
        iifname "vmbr0" ip daddr $host_ip tcp dport 3000 dnat to $IP104:3000
        iifname "vmbr0" ip daddr $host_ip tcp dport 9090 dnat to $IP104:9090
        iifname "vmbr0" ip daddr $host_ip tcp dport 8101 dnat to $IP101:8000
        iifname "vmbr0" ip daddr $host_ip tcp dport 8102 dnat to $IP102:8000
        iifname "vmbr0" ip daddr $host_ip tcp dport 8103 dnat to $IP103:8000
    }
}
EOF
cat > /usr/local/sbin/saltfarm-publish-ports <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
nft list table ip saltfarm_publish >/dev/null 2>&1 && nft delete table ip saltfarm_publish
nft -f /etc/saltfarm/publish.nft
EOF
chmod 755 /usr/local/sbin/saltfarm-publish-ports
cat > /etc/systemd/system/saltfarm-publish.service <<'EOF'
[Unit]
Description=Publish Salt Farm application and monitoring ports
After=saltfarm-network.service
Requires=saltfarm-network.service
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/saltfarm-publish-ports
ExecStop=/usr/sbin/nft delete table ip saltfarm_publish
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable saltfarm-publish.service
systemctl restart saltfarm-publish.service
nft list table ip saltfarm_publish
