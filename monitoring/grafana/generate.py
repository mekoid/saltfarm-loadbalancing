import json

routes = 'route=~"/api/workload/.*"'
panels = [
    ("Requests per second", ("sum(rate(salt_requests_total{" + routes + "}[1m]))",)),
    ("Response latency", (
        "sum(rate(salt_request_seconds_sum{" + routes + "}[1m])) / sum(rate(salt_request_seconds_count{" + routes + "}[1m]))",
        *(f"histogram_quantile({p}, sum by(le)(rate(salt_request_seconds_bucket{{{routes}}}[1m])))"
          for p in (.50, .95, .99)),
    )),
    ("Request distribution", ("sum by(ctid)(rate(salt_requests_total{" + routes + "}[1m]))",)),
    ("Backend CPU utilization", (
        '100 * rate(salt_ct_cpu_seconds_total{ctid=~"101|102|103"}[1m]) / on(ctid) salt_ct_quota_cores',
        'rate(salt_ct_cpu_seconds_total{ctid=~"101|102|103"}[1m])',
    )),
    ("Backend CPU throttling", (
        '100 * rate(salt_ct_cpu_throttled_periods_total{ctid=~"101|102|103"}[1m]) / rate(salt_ct_cpu_periods_total{ctid=~"101|102|103"}[1m])',
    )),
    ("Error rate", (
        "100 * (sum(rate(salt_requests_total{" + routes + ',status=~"[45].."}[1m])) or vector(0)) / sum(rate(salt_requests_total{' + routes + "}[1m]))",
    )),
    ("Backend memory utilization", ('100 * salt_ct_memory_bytes{ctid=~"101|102|103"} / salt_ct_memory_limit_bytes',)),
    ("Backend availability", ('up{job="salt-backends"}',)),
    ("Host resource utilization", (
        '100 * (1 - sum(rate(salt_host_cpu_seconds_total{mode="idle"}[1m])) / sum(rate(salt_host_cpu_seconds_total[1m])))',
        '100 * (1 - salt_host_memory_available_bytes / salt_host_memory_total_bytes)',
        '100 * salt_host_root_used_bytes / salt_host_root_size_bytes',
        'salt_host_thin_pool_percent',
    )),
    ("Load balancer CPU quota utilization", (
        '100 * rate(salt_ct_cpu_seconds_total{ctid="100"}[1m]) / on(ctid) salt_ct_quota_cores{ctid="100"}',
    )),
    ("Active requests", ("salt_active_requests",)),
    ("Container network bytes/s", ("rate(salt_ct_network_receive_bytes_total[1m])", "rate(salt_ct_network_transmit_bytes_total[1m])")),
]
datasource = {"type": "prometheus", "uid": "salt-prometheus"}
dashboard = {
    "title": "Salt Farm Monitoring", "uid": "saltfarm", "schemaVersion": 39,
    "description": "Application metrics show HTTP requests reaching FastAPI. Use k6 results for end-to-end latency, proxy errors, and dropped iterations.",
    "time": {"from": "now-30m", "to": "now"}, "refresh": "10s",
    "panels": [
        {"id": i + 1, "title": title, "type": "timeseries", "datasource": datasource,
         "gridPos": {"x": (i % 2) * 12, "y": i // 2 * 8, "w": 12, "h": 8},
         "targets": [{"refId": chr(65 + j), "expr": query} for j, query in enumerate(queries)]}
        for i, (title, queries) in enumerate(panels)
    ],
}

summary_units = {
    "Requests per second": "reqps", "Response latency": "s", "Request distribution": "reqps",
    "Backend CPU utilization": "percent", "Backend CPU throttling": "percent",
    "Error rate": "percent", "Backend memory utilization": "percent", "Host resource utilization": "percent",
    "Load balancer CPU quota utilization": "percent", "Container network bytes/s": "Bps",
}
for panel in dashboard["panels"]:
    if panel["title"] in summary_units:
        panel["fieldConfig"] = {"defaults": {"unit": summary_units[panel["title"]], "min": 0}}
    if panel["title"] == "Response latency":
        for target, label in zip(panel["targets"], ("Average", "P50", "P95", "P99")):
            target["legendFormat"] = label
    if panel["title"] == "Backend CPU utilization":
        panel["targets"] = panel["targets"][:1]
    if panel["title"] == "Host resource utilization":
        for target, label in zip(panel["targets"], ("Host CPU", "Host memory", "Root disk", "Thin pool {{kind}}")):
            target["legendFormat"] = label

next_id = len(dashboard["panels"]) + 1
remaining_summary = dashboard["panels"][2:]
dashboard["panels"] = dashboard["panels"][:2]
base_y = max(panel["gridPos"]["y"] + panel["gridPos"]["h"] for panel in dashboard["panels"])


def node_panel(title, expression, kind, unit, x, y, width, height):
    global next_id
    panel = {
        "id": next_id, "title": title, "type": kind, "datasource": datasource,
        "gridPos": {"x": x, "y": y, "w": width, "h": height},
        "targets": [{"refId": "A", "expr": expression}],
        "fieldConfig": {"defaults": {"unit": unit, "min": 0}},
    }
    if kind == "stat":
        panel["options"] = {"reduceOptions": {"calcs": ["lastNotNull"],
                                               "fields": "", "values": False}}
    else:
        panel["options"] = {"legend": {"displayMode": "hidden"},
                            "tooltip": {"mode": "single"}}
    next_id += 1
    return panel


for index, ctid in enumerate((101, 102, 103)):
    y = base_y + index * 13
    dashboard["panels"].append({
        "id": next_id, "title": f"Backend {ctid - 100:02d} · CT {ctid}",
        "type": "row", "collapsed": False, "panels": [],
        "gridPos": {"x": 0, "y": y, "w": 24, "h": 1},
    })
    next_id += 1
    selector = f'ctid="{ctid}",route=~"/api/workload/.*"'
    requests = f"sum(rate(salt_requests_total{{{selector}}}[1m]))"
    errors = (f'sum(rate(salt_requests_total{{{selector},status=~"[45].."}}[1m]))'
              " or vector(0)")
    node = f'ctid="{ctid}"'
    top = [
        ("Requests per second", requests, "reqps"),
        ("P95 latency", f"histogram_quantile(0.95, sum by (le) (rate(salt_request_seconds_bucket{{{selector}}}[1m])))", "s"),
        ("CPU quota utilization", f"100 * rate(salt_ct_cpu_seconds_total{{{node}}}[1m]) / salt_ct_quota_cores{{{node}}}", "percent"),
        ("CPU throttling", f"100 * rate(salt_ct_cpu_throttled_periods_total{{{node}}}[1m]) / clamp_min(rate(salt_ct_cpu_periods_total{{{node}}}[1m]), 1e-9)", "percent"),
    ]
    for column, (title, expression, unit) in enumerate(top):
        dashboard["panels"].append(node_panel(title, expression, "timeseries", unit,
                                                column * 6, y + 1, 6, 7))
    bottom = [
        ("Memory utilization", f"100 * salt_ct_memory_bytes{{{node}}} / salt_ct_memory_limit_bytes{{{node}}}", "percent"),
        ("HTTP error rate", f"100 * ({errors}) / clamp_min({requests}, 1e-9)", "percent"),
        ("Availability", f'up{{job="salt-backends",{node}}}', "none"),
    ]
    for column, (title, expression, unit) in enumerate(bottom):
        panel = node_panel(title, expression, "stat", unit, column * 8, y + 8, 8, 5)
        if title == "Availability":
            panel["fieldConfig"]["defaults"].update({
                "mappings": [{"type": "value", "options": {
                    "0": {"text": "Down", "color": "red"},
                    "1": {"text": "Up", "color": "green"},
                }}],
                "thresholds": {"mode": "absolute", "steps": [
                    {"color": "red", "value": None},
                    {"color": "green", "value": 1},
                ]},
            })
        dashboard["panels"].append(panel)

for panel in remaining_summary:
    panel["gridPos"]["y"] += 39
dashboard["panels"].extend(remaining_summary)

print(json.dumps(dashboard, indent=2))
