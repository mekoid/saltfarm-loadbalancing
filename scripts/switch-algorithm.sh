#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
algorithm=${1:-}
case "$algorithm" in rr|wrr|lc) ;; *) exit 2 ;; esac
exec 9>/run/lock/saltfarm-nginx
flock 9
capacity=$(cat /etc/saltfarm/capacity)
weights=(1 1 1)
if [[ $algorithm == wrr && $capacity == heterogeneous ]]; then weights=(1 2 3); fi
source /etc/saltfarm/network.env
config=$(mktemp)
trap 'rm -f "$config"' EXIT
sed -e "s/@BACKEND_01@/$IP101/g;s/@BACKEND_02@/$IP102/g;s/@BACKEND_03@/$IP103/g" \
    -e "s/@WEIGHT_01@/${weights[0]}/g;s/@WEIGHT_02@/${weights[1]}/g;s/@WEIGHT_03@/${weights[2]}/g" \
    -e "s/@ALGORITHM@/$algorithm/g" "infrastructure/nginx/$algorithm.conf" > "$config"
pct push 100 "$config" /etc/nginx/conf.d/saltfarm.candidate
pct exec 100 -- bash -se <<'REMOTE'
target=/etc/nginx/conf.d/saltfarm.conf
candidate=/etc/nginx/conf.d/saltfarm.candidate
apply_config() {
    nginx -t || return
    if systemctl is-active --quiet nginx; then
        systemctl reload nginx
    else
        systemctl start nginx
    fi
}
if cmp -s "$candidate" "$target"; then
    rm -f "$candidate"
    nginx -t
    if ! systemctl is-active --quiet nginx; then
        systemctl start nginx
        echo SALT_FARM_CHANGED
    fi
    exit 0
fi
backup=$(mktemp)
had_config=false
if [[ -f $target ]]; then cp "$target" "$backup"; had_config=true; fi
mv "$candidate" "$target"
if ! apply_config; then
    if $had_config; then mv "$backup" "$target"; else rm -f "$target"; fi
    rm -f "$backup"
    exit 1
fi
rm -f "$backup"
echo SALT_FARM_CHANGED
REMOTE
