#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
connection=${NM_CONNECTION:?Set NM_CONNECTION to the active NetworkManager profile}
device=${NM_DEVICE:?Set NM_DEVICE to the client's active interface}
dns_server=${DNS_SERVER:?Set DNS_SERVER to the project DNS address}
upstream_dns=${UPSTREAM_DNS:?Set UPSTREAM_DNS to a reachable resolver}
[[ $dns_server =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]
[[ $upstream_dns =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]
nmcli -g GENERAL.CONNECTION device show "$device" | grep -Fx "$connection"
if [[ ! -f results/dns-client-before.txt ]]; then
    nmcli -f GENERAL,IP4 connection show "$connection" > results/dns-client-before.txt
    cp /etc/resolv.conf results/resolv-before.txt
fi
nmcli connection modify "$connection" ipv4.dns "$dns_server $upstream_dns" ipv4.ignore-auto-dns yes
nmcli device reapply "$device"
nmcli -g IP4.DNS device show "$device"
cat /etc/resolv.conf
