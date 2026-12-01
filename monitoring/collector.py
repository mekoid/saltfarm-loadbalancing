"""Read each container's actual cgroup from its init PID on the Proxmox host."""
import re
import shutil
import subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


def pairs(path):
    return dict(line.split() for line in path.read_text().splitlines())


def exposition():
    for ctid in range(100, 105):
        try:
            pid = subprocess.check_output(
                ["lxc-info", "-n", str(ctid), "-pH"], text=True, timeout=2
            ).strip()
            proc = Path("/proc") / pid
            if not pid.isdecimal():
                continue
            relative = (proc / "cgroup").read_text().split("0::", 1)[1].strip()
            group = Path("/sys/fs/cgroup") / relative.lstrip("/")
            while group != Path(f"/sys/fs/cgroup/lxc/{ctid}"):
                if group == Path("/sys/fs/cgroup"):
                    raise ValueError("LXC payload cgroup not found")
                group = group.parent
            cpu = pairs(group / "cpu.stat")
            quota, period = (group / "cpu.max").read_text().split()
            stats = {
                "cpu_seconds_total": int(cpu["usage_usec"]) / 1e6,
                "cpu_throttled_seconds_total": int(cpu["throttled_usec"]) / 1e6,
                "cpu_periods_total": cpu["nr_periods"],
                "cpu_throttled_periods_total": cpu["nr_throttled"],
                "quota_cores": int(quota) / int(period) if quota != "max" else "NaN",
                "memory_bytes": (group / "memory.current").read_text().strip(),
                "memory_limit_bytes": (group / "memory.max").read_text().strip().replace("max", "NaN"),
            }
            for line in (proc / "net/dev").read_text().splitlines()[2:]:
                interface, values = line.split(":", 1)
                if interface.strip() == "eth0":
                    stats["network_receive_bytes_total"] = values.split()[0]
                    stats["network_transmit_bytes_total"] = values.split()[8]
            for metric, value in stats.items():
                yield f'salt_ct_{metric}{{ctid="{ctid}"}} {value}'
            yield f'salt_ct_collector_success{{ctid="{ctid}"}} 1'
        except (OSError, ValueError, IndexError, KeyError, subprocess.SubprocessError):
            yield f'salt_ct_collector_success{{ctid="{ctid}"}} 0'
    cpu = Path("/proc/stat").read_text().splitlines()[0].split()[1:9]
    for mode, ticks in zip(("user", "nice", "system", "idle", "iowait", "irq", "softirq", "steal"), cpu):
        import os
        yield f'salt_host_cpu_seconds_total{{mode="{mode}"}} {int(ticks) / os.sysconf("SC_CLK_TCK")}'
    memory = Path("/proc/meminfo").read_text()
    for key, label in (("MemTotal", "total"), ("MemAvailable", "available")):
        yield f"salt_host_memory_{label}_bytes {int(re.search(rf'^{key}:\s+(\d+)', memory, re.M)[1]) * 1024}"
    total, used, _ = shutil.disk_usage("/")
    yield f"salt_host_root_used_bytes {used}"
    yield f"salt_host_root_size_bytes {total}"
    try:
        volumes = subprocess.check_output(
            ["lvs", "--noheadings", "--select", "lv_attr=~^t", "-o", "vg_name,lv_name,data_percent,metadata_percent"],
            text=True, timeout=2,
        )
        for line in volumes.splitlines():
            vg, lv, data, metadata = line.split()
            for kind, value in (("data", data), ("metadata", metadata)):
                yield f'salt_host_thin_pool_percent{{vg="{vg}",lv="{lv}",kind="{kind}"}} {float(value)}'
    except (OSError, ValueError, subprocess.SubprocessError):
        pass


class Metrics(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/metrics":
            self.send_error(404)
            return
        data = ("\n".join(exposition()) + "\n").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    import sys
    HTTPServer((sys.argv[1], 9105), Metrics).serve_forever()
