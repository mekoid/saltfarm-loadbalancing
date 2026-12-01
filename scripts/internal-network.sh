#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
# Explicit opt-in after upstream DHCP diagnosis. Keep management untouched.
[[ ${1:-} == --apply && ${2:-} =~ ^[a-zA-Z0-9.:-]+$ ]] || {
    echo "Usage: $0 --apply EGRESS_INTERFACE" >&2; exit 2;
}
egress=$2
[[ $egress != vmbr1 ]]
ip link show "$egress" >/dev/null
ip -4 route get 1.1.1.1 | grep -F "dev $egress " >/dev/null
install -d -m 700 /etc/saltfarm
if [[ -f /etc/saltfarm/network.env ]]; then
    echo "Existing inventory found. Verify leases with network-check.sh."
    exit 0
fi
! ip link show vmbr1 >/dev/null 2>&1
python3 - <<'PY'
import ipaddress, json, subprocess
pool = ipaddress.ip_network("172.29.240.0/24")
for row in json.loads(subprocess.check_output(["ip", "-j", "-4", "route", "show", "table", "all"])):
    if row["dst"] != "default" and pool.overlaps(ipaddress.ip_network(row["dst"], strict=False)):
        raise SystemExit(f"Subnet conflicts with {row['dst']}")
PY
backup=$(./backup-network.sh)
sysctl -n net.ipv4.ip_forward > "$backup/ip_forward"
export DEBIAN_FRONTEND=noninteractive
# The installed Proxmox Enterprise feeds require a subscription. Use the
# existing official Debian source for these Debian packages only.
apt_sources=(-o Dir::Etc::sourcelist=/etc/apt/sources.list.d/debian.sources -o Dir::Etc::sourceparts=-)
apt-get "${apt_sources[@]}" update
apt-get "${apt_sources[@]}" install -y --no-install-recommends dnsmasq-base nftables
install -d /etc/saltfarm
: > /etc/saltfarm/dhcp.conf
: > /etc/saltfarm/network.pending
for id in {100..104}; do
    nic=$(sed -n 's/^net0: //p' "$backup/lxc/$id.conf")
    [[ $nic =~ (^|,)hwaddr=([[:xdigit:]:]{17})(,|$) && $nic == *ip=dhcp* && $nic == *bridge=vmbr0* ]]
    printf 'dhcp-host=%s,172.29.240.%s,infinite\n' "${BASH_REMATCH[2]}" "$id" >> /etc/saltfarm/dhcp.conf
    printf 'IP%s=172.29.240.%s\n' "$id" "$id" >> /etc/saltfarm/network.pending
done
cat >> /etc/saltfarm/dhcp.conf <<'CFG'
interface=vmbr1
bind-interfaces
listen-address=172.29.240.1
dhcp-range=172.29.240.100,172.29.240.104,255.255.255.0,12h
dhcp-option=option:router,172.29.240.1
dhcp-option=option:dns-server,172.29.240.1
dhcp-authoritative
dhcp-leasefile=/var/lib/saltfarm-dhcp/leases
log-dhcp
CFG
cat > /etc/saltfarm/nat.nft <<CFG
table ip saltfarm {
    chain postrouting {
        type nat hook postrouting priority srcnat; policy accept;
        ip saddr 172.29.240.0/24 oifname "$egress" masquerade
    }
}
CFG
cat > /etc/systemd/system/saltfarm-network.service <<'UNIT'
[Unit]
Description=Salt Farm internal network
After=network-online.target
Wants=network-online.target
Before=pve-guests.service
[Service]
Type=simple
StateDirectory=saltfarm-dhcp
ExecStartPre=/usr/sbin/ip link add vmbr1 type bridge
ExecStartPre=/usr/sbin/ip address add 172.29.240.1/24 dev vmbr1
ExecStartPre=/usr/sbin/ip link set vmbr1 up
ExecStartPre=/usr/sbin/nft -f /etc/saltfarm/nat.nft
ExecStartPre=/usr/sbin/sysctl -w net.ipv4.ip_forward=1
ExecStart=/usr/sbin/dnsmasq --keep-in-foreground --conf-file=/etc/saltfarm/dhcp.conf
ExecStopPost=-/usr/sbin/nft delete table ip saltfarm
ExecStopPost=-/usr/sbin/ip link delete vmbr1
[Install]
WantedBy=multi-user.target
UNIT
declare -a moved=()
rollback() {
    status=$?
    trap - EXIT
    if (( status )); then
        set +e
        for id in "${moved[@]}"; do
            pct set "$id" -net0 "$(sed -n 's/^net0: //p' "$backup/lxc/$id.conf")"
            pct reboot "$id" --timeout 60
        done
        systemctl disable --now saltfarm-network
        sysctl -w "net.ipv4.ip_forward=$(cat "$backup/ip_forward")"
        echo "Backup: $backup" >&2
    fi
    exit "$status"
}
trap rollback EXIT
systemctl daemon-reload
systemctl enable --now saltfarm-network
systemctl is-active saltfarm-network
for id in {100..104}; do
    nic=$(sed -n 's/^net0: //p' "$backup/lxc/$id.conf")
    moved+=("$id")
    pct set "$id" -net0 "${nic/bridge=vmbr0/bridge=vmbr1}"
    if pct status "$id" | grep -q running; then pct reboot "$id" --timeout 60; else pct start "$id"; fi
    ready=false
    for attempt in {1..30}; do
        if pct exec "$id" -- ip -o -4 addr show dev eth0 | grep -Fq "172.29.240.$id/24"; then
            ready=true
            break
        fi
        sleep 2
    done
    "$ready"
    pct exec "$id" -- getent ahostsv4 deb.debian.org
    pct exec "$id" -- apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=0 update
done
for source in {100..104}; do
    for target in {100..104}; do
        pct exec "$source" -- ping -c 1 -W 2 "172.29.240.$target"
    done
done
mv /etc/saltfarm/network.pending /etc/saltfarm/network.env
echo "Backup: $backup"
