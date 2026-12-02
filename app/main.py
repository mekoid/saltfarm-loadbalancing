import hashlib
import json
import os
import socket
from pathlib import Path
from statistics import mean, stdev
from time import perf_counter
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest, multiprocess

from .dataset.generate import generate
from .workloads import current_sensor, rolling_statistics, simulate_evaporation

ROOT = Path(__file__).resolve().parent
HOST = socket.gethostname()
DATA = generate()
DATASET_HASH = hashlib.sha256(json.dumps(DATA, sort_keys=True).encode()).hexdigest()
SOURCE_HASH = hashlib.sha256(b"".join(
    (ROOT / path).read_bytes() for path in ("main.py", "workloads.py", "dataset/generate.py")
)).hexdigest()
WORKLOAD_PROFILE = "saltfarm-domain-v1"
ITERATIONS = {
    level: int(os.getenv(f"ITERATIONS_{level.upper()}", default))
    for level, default in (("light", "12000"), ("medium", "40000"), ("heavy", "120000"))
}
app = FastAPI(title="Salt Farm Monitoring System")
app.mount("/static", StaticFiles(directory=ROOT / "static"))
requests = Counter("salt_requests", "HTTP responses", ["route", "status"])
latency = Histogram("salt_request_seconds", "Application response time", ["route"],
                    buckets=(.001, .0025, .005, .01, .025, .05, .1, .25, .5, 1, 2.5, 5, 10, 30))
active = Gauge("salt_active_requests", "In-flight application requests", multiprocess_mode="livesum")


@app.middleware("http")
async def instrument(request, call_next):
    if request.url.path == "/metrics":
        return await call_next(request)
    start = perf_counter()
    status = 500
    with active.track_inprogress():
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Backend-Hostname"] = HOST
            response.headers["X-Backend-Instance"] = f"{HOST}:{os.getpid()}"
            return response
        finally:
            route = getattr(request.scope.get("route"), "path", "unmatched")
            requests.labels(route, status).inc()
            latency.labels(route).observe(perf_counter() - start)


@app.get("/")
def dashboard():
    return FileResponse(ROOT / "templates" / "index.html")


@app.get("/health")
def health():
    return {"status": "ok", "backend": HOST}


@app.get("/api/sensors")
def sensors():
    return current_sensor(DATA)


@app.get("/api/history")
def history():
    return DATA


@app.get("/api/statistics")
def statistics():
    result = {}
    for field in DATA[0].keys() - {"timestamp"}:
        sample = [row[field] for row in DATA]
        result[field] = {"mean": mean(sample), "sd": stdev(sample), "min": min(sample), "max": max(sample)}
    return result


@app.get("/api/prediction")
def prediction():
    row = DATA[-1]
    rate = (row["water"] - 10) * (1 - row["humidity"] / 100) * .95
    return {"evaporation_mm_day": round(rate, 2),
            "salt_kg_day": round(rate * 100 * row["salinity"] / 1000 * .65, 2),
            "pond_area_m2": 100, "timestamp": row["timestamp"]}


@app.get("/api/backend")
def backend():
    return {"hostname": HOST, "instance": f"{HOST}:{os.getpid()}",
            "workload_profile": WORKLOAD_PROFILE, "dataset_sha256": DATASET_HASH,
            "source_sha256": SOURCE_HASH, "dataset_rows": len(DATA), "iterations": ITERATIONS}


@app.get("/api/benchmark/pbkdf2/{level}")
def synthetic_workload(level: Literal["light", "medium", "heavy"]):
    start = perf_counter()
    digest = hashlib.pbkdf2_hmac("sha256", b"saltfarm simulation", b"benchmark-v1", ITERATIONS[level])
    return {"checksum": digest.hex(), "level": level, "iterations": ITERATIONS[level],
            "compute_ms": round((perf_counter() - start) * 1000, 3)}


@app.get("/api/workload/light")
def light():
    return {"profile": WORKLOAD_PROFILE, "rows_processed": 1, "sensor": current_sensor(DATA)}


@app.get("/api/workload/medium")
def medium():
    return {"profile": WORKLOAD_PROFILE, "rows_processed": len(DATA), "statistics": rolling_statistics(DATA)}


@app.get("/api/workload/heavy")
def heavy():
    return {"profile": WORKLOAD_PROFILE, "rows_processed": len(DATA), **simulate_evaporation(DATA)}


@app.get("/metrics")
def metrics():
    registry = None
    if os.getenv("PROMETHEUS_MULTIPROC_DIR"):
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
    return Response(generate_latest(registry) if registry else generate_latest(),
                    media_type="text/plain; version=0.0.4",
                    headers={"X-Backend-Hostname": HOST,
                             "X-Backend-Instance": f"{HOST}:{os.getpid()}"})
