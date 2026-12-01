#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source /etc/saltfarm/network.env
: "${COLLECTOR_IP:?Set IP of Proxmox interface reachable from CT 104}"
[[ $COLLECTOR_IP =~ ^[0-9.]+$ ]]
pct exec 104 -- df -h /
pct exec 104 -- free -m
install -D -m 644 monitoring/collector.py /opt/saltfarm-monitoring/collector.py
cat > /etc/systemd/system/saltfarm-collector.service <<UNIT
[Unit]
Description=Salt Farm cgroup collector
After=network-online.target saltfarm-network.service
[Service]
ExecStart=/usr/bin/python3 /opt/saltfarm-monitoring/collector.py $COLLECTOR_IP
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable saltfarm-collector
systemctl restart saltfarm-collector
pct exec 104 -- apt-get update
pct exec 104 -- apt-get install -y --no-install-recommends prometheus ca-certificates curl
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
sed "s/@IP101@/$IP101/g;s/@IP102@/$IP102/g;s/@IP103@/$IP103/g;s/@COLLECTOR_IP@/$COLLECTOR_IP/g" monitoring/prometheus.yml > "$tmp"
pct push 104 "$tmp" /etc/prometheus/saltfarm.candidate
pct exec 104 -- bash -se <<'CT'
promtool check config /etc/prometheus/saltfarm.candidate
mv /etc/prometheus/saltfarm.candidate /etc/prometheus/prometheus.yml
printf '%s\n' 'ARGS="--config.file=/etc/prometheus/prometheus.yml --storage.tsdb.path=/var/lib/prometheus/metrics2 --storage.tsdb.retention.time=3d --storage.tsdb.retention.size=384MB --web.listen-address=0.0.0.0:9090"' >/etc/default/prometheus
install -d /etc/systemd/system/prometheus.service.d
printf '[Service]\nPrivateUsers=false\n' > /etc/systemd/system/prometheus.service.d/saltfarm-lxc.conf
systemctl daemon-reload
systemctl enable prometheus
systemctl restart prometheus
install -d /etc/apt/keyrings
curl -fsS https://apt.grafana.com/gpg-full.key -o /etc/apt/keyrings/saltfarm-grafana.asc
printf '%s\n' 'deb [signed-by=/etc/apt/keyrings/saltfarm-grafana.asc] https://apt.grafana.com stable main' >/etc/apt/sources.list.d/saltfarm-grafana.list
apt-get update
# Grafana 13 copies every bundled plugin at configure time. On this 3 GB CT
# only its Prometheus datasource is needed; remove other bundled datasources
# before the package configure step to avoid exhausting the filesystem.
if ! dpkg-query -W -f='${db:Status-Abbrev}' grafana 2>/dev/null | grep -q '^ii'; then
    apt-get install -y --download-only --no-install-recommends grafana
    dpkg --unpack /var/cache/apt/archives/grafana_*.deb
    apt-get clean
    find /usr/share/grafana/data/plugins-bundled -mindepth 1 -maxdepth 1 ! -name prometheus -exec rm -rf -- {} +
    dpkg --configure grafana
fi
apt-get clean
install -d /var/lib/grafana/saltfarm-dashboards
CT
pct push 104 monitoring/grafana/dashboard.json /var/lib/grafana/saltfarm-dashboards/saltfarm.json
pct push 104 monitoring/grafana/provider.yml /etc/grafana/provisioning/dashboards/saltfarm.yml
pct push 104 monitoring/grafana/datasource.yml /etc/grafana/provisioning/datasources/saltfarm.yml
pct exec 104 -- bash -se <<'CT'
install -d /etc/systemd/system/grafana-server.service.d
printf '[Service]\nEnvironment=GF_AUTH_ANONYMOUS_ENABLED=true\nEnvironment=GF_AUTH_ANONYMOUS_ORG_ROLE=Viewer\nEnvironment=GF_PLUGINS_PREINSTALL_DISABLED=true\n' > /etc/systemd/system/grafana-server.service.d/saltfarm.conf
if [[ ! -s /root/.saltfarm-grafana-admin-password ]]; then
    umask 077
    openssl rand -hex 20 > /root/.saltfarm-grafana-admin-password
    grafana cli --homepath /usr/share/grafana --config /etc/grafana/grafana.ini admin reset-admin-password --password-from-stdin < /root/.saltfarm-grafana-admin-password
fi
systemctl daemon-reload
CT
pct exec 104 -- systemctl enable grafana-server
pct exec 104 -- systemctl restart grafana-server
pct exec 104 -- systemctl is-active prometheus grafana-server
pct exec 104 -- curl -fsS --retry 5 --retry-connrefused http://127.0.0.1:9090/-/ready
pct exec 104 -- curl -fsS --retry 5 --retry-connrefused "http://$COLLECTOR_IP:9105/metrics"
pct exec 104 -- curl -fsS --retry 5 --retry-connrefused http://127.0.0.1:3000/api/health
