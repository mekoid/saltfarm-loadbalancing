#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source /etc/saltfarm/network.env
archive=$(mktemp)
trap 'rm -f "$archive"' EXIT
tar --exclude=__pycache__ -czf "$archive" app
packages() {
    id=$1
    shift
    pct exec "$id" -- apt-get -o APT::Update::Error-Mode=any update
    pct exec "$id" -- env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "$@"
    pct exec "$id" -- apt-get clean
}
for id in {101..103}; do
    packages "$id" python3-fastapi python3-uvicorn python3-prometheus-client
    pct exec "$id" -- mkdir -p /opt/saltfarm
    pct push "$id" "$archive" /tmp/saltfarm.tar.gz
    pct exec "$id" -- tar -xzf /tmp/saltfarm.tar.gz -C /opt/saltfarm
    pct exec "$id" -- rm /tmp/saltfarm.tar.gz
    pct push "$id" infrastructure/systemd/saltfarm.service /etc/systemd/system/saltfarm.service
    pct exec "$id" -- systemctl daemon-reload
    pct exec "$id" -- systemctl enable saltfarm
    pct exec "$id" -- systemctl restart saltfarm
done
packages 100 nginx-light
pct exec 100 -- bash -ec 'if [[ $(readlink /etc/nginx/sites-enabled/default) == /etc/nginx/sites-available/default ]]; then unlink /etc/nginx/sites-enabled/default; fi'
scripts/switch-capacity.sh homogeneous
scripts/switch-algorithm.sh rr
scripts/health-check.sh rr
