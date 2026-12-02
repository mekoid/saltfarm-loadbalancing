#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source /etc/saltfarm/network.env
exec 9>/run/lock/saltfarm-release
flock -n 9
umask 077
backup=$(mktemp -d /var/backups/saltfarm-release.XXXXXXXX)
printf 'Backup: %s\n' "$backup"
cp -a /etc/network/interfaces /etc/saltfarm/capacity "$backup/"
for id in {100..104}; do pct config "$id" >"$backup/ct-$id.conf"; done
pct exec 100 -- nginx -T >"$backup/nginx.conf" 2>&1
pct exec 104 -- cat /var/lib/grafana/saltfarm-dashboards/saltfarm.json >"$backup/grafana.json"
backend_files=(main.py workloads.py dataset/generate.py)
for id in {101..103}; do
    pct exec "$id" -- tar -C /opt/saltfarm/app -czf - main.py dataset/generate.py >"$backup/backend-$id.tgz"
    if pct exec "$id" -- test -f /opt/saltfarm/app/workloads.py; then
        pct exec "$id" -- cat /opt/saltfarm/app/workloads.py >"$backup/workloads-$id.py"
    fi
done
changed=()
grafana_changed=false
rollback() {
    status=$?
    trap - EXIT
    if (( status != 0 )); then
        echo "Deployment failed. Restoring files from $backup" >&2
        set +e
        for id in "${changed[@]}"; do
            pct exec "$id" -- tar -C /opt/saltfarm/app -xzf - <"$backup/backend-$id.tgz"
            if [[ -f $backup/workloads-$id.py ]]; then
                pct push "$id" "$backup/workloads-$id.py" /opt/saltfarm/app/workloads.py --perms 0644
            else
                pct exec "$id" -- rm -f /opt/saltfarm/app/workloads.py
            fi
            pct exec "$id" -- systemctl restart saltfarm
        done
        if $grafana_changed; then
            pct push 104 "$backup/grafana.json" /var/lib/grafana/saltfarm-dashboards/saltfarm.json --perms 0644
            pct exec 104 -- systemctl restart grafana-server
        fi
    fi
    exit "$status"
}
trap rollback EXIT
for id in {101..103}; do
    changed+=("$id")
    for file in "${backend_files[@]}"; do
        pct push "$id" "app/$file" "/opt/saltfarm/app/$file" --perms 0644
    done
    pct exec "$id" -- systemctl restart saltfarm
    ip=IP$id
    curl -fsS --retry 8 --retry-connrefused --retry-delay 1 --max-time 6 "http://${!ip}:8000/api/backend" |
        python3 -c 'import json, sys; d=json.load(sys.stdin); assert d["workload_profile"]=="saltfarm-domain-v1"; print(d["hostname"], d["dataset_sha256"], d["source_sha256"])'
done
python3 -m json.tool monitoring/grafana/dashboard.json >/dev/null
if ! cmp -s "$backup/grafana.json" monitoring/grafana/dashboard.json; then
    grafana_changed=true
    pct push 104 monitoring/grafana/dashboard.json /var/lib/grafana/saltfarm-dashboards/saltfarm.json --perms 0644
    pct exec 104 -- systemctl restart grafana-server
fi
curl -fsS --retry 8 --retry-connrefused --retry-delay 1 --max-time 6 "http://$IP104:3000/api/health"
pct exec 100 -- nginx -t
printf '\nDeployment verified\n'
