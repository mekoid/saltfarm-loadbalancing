#!/usr/bin/env bash
set -euo pipefail
source /etc/saltfarm/network.env
for id in {101..103}; do
    variable=IP$id
    pct exec "$id" -- systemctl is-active saltfarm
    for endpoint in health api/sensors api/history api/statistics api/prediction api/backend api/workload/light api/workload/medium api/workload/heavy metrics; do
        curl -fsS --retry 5 --retry-connrefused --max-time 12 "http://${!variable}:8000/$endpoint" >/dev/null
    done
done
pct exec 100 -- systemctl is-active nginx
headers=$(curl -fsS -D - -o /dev/null "http://$IP100/")
printf '%s\n' "$headers"
if [[ -n ${1:-} ]]; then grep -Eiq "^X-LB-Algorithm: $1[[:space:]]*$" <<< "$headers"; fi
