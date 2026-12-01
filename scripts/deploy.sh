#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
case ${1:-} in
    ''|--install-only) ;;
    *) echo 'Usage: deploy.sh [--install-only]' >&2; exit 2 ;;
esac
if [[ ${1:-} != --install-only ]]; then source /etc/saltfarm/network.env; fi
changed=false
archive=$(mktemp)
trap 'rm -f "$archive"' EXIT
tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner --exclude=__pycache__ -czf "$archive" app
app_hash=$(sha256sum "$archive" | cut -d' ' -f1)
unit=infrastructure/systemd/saltfarm.service
unit_hash=$(sha256sum "$unit" | cut -d' ' -f1)
packages() {
    local id=$1 package status
    shift
    for package in "$@"; do
        status=$(pct exec "$id" -- dpkg-query -W '-f=${db:Status-Abbrev}' "$package" 2>/dev/null) || status=
        [[ $status == ii* ]] || break
    done
    if [[ $status == ii* ]]; then return; fi
    pct exec "$id" -- apt-get -o APT::Update::Error-Mode=any update
    pct exec "$id" -- env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "$@"
    pct exec "$id" -- apt-get clean
    changed=true
}
for id in {101..103}; do
    packages "$id" python3-fastapi python3-uvicorn python3-prometheus-client
    restart=false
    installed_hash=$(pct exec "$id" -- cat /opt/saltfarm/.app-sha256 2>/dev/null) || installed_hash=
    if [[ $installed_hash != "$app_hash" ]] || ! pct exec "$id" -- test -f /opt/saltfarm/app/main.py; then
        pct exec "$id" -- mkdir -p /opt/saltfarm
        pct push "$id" "$archive" /opt/saltfarm/.app-candidate.tar.gz
        pct exec "$id" -- tar --no-same-owner -xzf /opt/saltfarm/.app-candidate.tar.gz -C /opt/saltfarm
        pct exec "$id" -- rm /opt/saltfarm/.app-candidate.tar.gz
        restart=true
    fi
    installed_unit=$(pct exec "$id" -- sha256sum /etc/systemd/system/saltfarm.service 2>/dev/null) || installed_unit=
    if [[ ${installed_unit%% *} != "$unit_hash" ]]; then
        pct push "$id" "$unit" /etc/systemd/system/saltfarm.service
        pct exec "$id" -- systemctl daemon-reload
        restart=true
    fi
    if ! pct exec "$id" -- systemctl is-enabled --quiet saltfarm; then
        pct exec "$id" -- systemctl enable saltfarm
        changed=true
    fi
    if $restart || ! pct exec "$id" -- systemctl is-active --quiet saltfarm; then
        pct exec "$id" -- systemctl restart saltfarm
        pct exec "$id" -- bash -c 'printf "%s\n" "$1" > /opt/saltfarm/.app-sha256' _ "$app_hash"
        changed=true
    fi
done
packages 100 nginx-light
pct exec 100 -- bash -ec 'if [[ $(readlink -f /etc/nginx/sites-enabled/default) == /etc/nginx/sites-available/default ]]; then unlink /etc/nginx/sites-enabled/default; echo SALT_FARM_CHANGED; fi'
if $changed; then echo SALT_FARM_CHANGED; fi
if [[ ${1:-} == --install-only ]]; then exit 0; fi
scripts/switch-capacity.sh homogeneous
scripts/switch-algorithm.sh rr
scripts/health-check.sh rr
