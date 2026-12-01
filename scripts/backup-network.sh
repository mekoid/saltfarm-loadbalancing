#!/usr/bin/env bash
set -euo pipefail
umask 077
backup=$(mktemp -d /root/saltfarm-network.XXXXXXXX)
cp -a /etc/network "$backup/"
mkdir "$backup/lxc"
for id in {100..104}; do cp "/etc/pve/lxc/$id.conf" "$backup/lxc/"; done
ip -j address > "$backup/addresses.json"
ip -j route show table all > "$backup/routes.json"
if command -v nft >/dev/null; then nft list ruleset > "$backup/nft.txt"; fi
printf '%s\n' "$backup"
