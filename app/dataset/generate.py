from datetime import datetime, timedelta, timezone
from math import sin, tau
from random import Random


def generate():
    rng = Random(241)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    for hour in range(168):
        daylight = sin(tau * (hour - 8) / 24)
        rows.append({
            "timestamp": (start + timedelta(hours=hour)).isoformat(),
            "air": round(30 + 4 * daylight + rng.uniform(-1, 1), 1),
            "water": round(29 + 2 * daylight + rng.uniform(-1, 1), 1),
            "humidity": round(72 - 9 * daylight + rng.uniform(-2, 2), 1),
            "salinity": round(92 + hour * .25 + rng.uniform(-2, 2), 1),
            "depth": round(21 - hour * .045 + rng.uniform(-.3, .3), 1),
        })
    return sorted(rows, key=lambda row: row["timestamp"])
