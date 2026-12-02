"""Deterministic computations used by the salt farm workload endpoints."""

from math import sqrt

SENSOR_FIELDS = ("air", "water", "humidity", "salinity", "depth")
POND_AREA_M2 = 100
STAT_WINDOW_HOURS = (6, 24, 72)
WEATHER_SCENARIOS = tuple(
    (humidity_shift, wind)
    for humidity_shift in (-6, -2, 2, 6)
    for wind in (0.8, 1.0, 1.2, 1.4, 1.6, 1.8)
)
STEPS_PER_HOUR = 24
CRYSTALLIZER_DEPTH_MM = 45
BRINE_CONCENTRATION_G_L = 200


def current_sensor(rows):
    row = rows[-1]
    return {**row, "status": "Normal" if row["depth"] >= 10 else "Air rendah"}


def rolling_statistics(rows):
    """Aggregate rolling sensor windows using a single pass per window and field."""
    fields = {}
    for field in SENSOR_FIELDS:
        series = [row[field] for row in rows]
        windows = {}
        for hours in STAT_WINDOW_HOURS:
            average_sum = sd_sum = 0.0
            minimum, maximum = min(series), max(series)
            window_count = len(series) - hours + 1
            for start in range(window_count):
                average = m2 = 0.0
                for count in range(1, hours + 1):
                    value = series[start + count - 1]
                    delta = value - average
                    average += delta / count
                    m2 += delta * (value - average)
                average_sum += average
                sd_sum += sqrt(m2 / (hours - 1))
            windows[str(hours)] = {
                "mean": round(average_sum / window_count, 3),
                "mean_sample_sd": round(sd_sum / window_count, 3),
                "range": [minimum, maximum],
            }
        fields[field] = windows
    return fields


def simulate_evaporation(rows):
    """Model a shallow crystallizer fed with concentrated brine."""
    evaporation = []
    recoverable_salt = []
    for humidity_shift, wind in WEATHER_SCENARIOS:
        depth_mm = CRYSTALLIZER_DEPTH_MM
        initial_depth_mm = depth_mm
        dissolved_kg = depth_mm * POND_AREA_M2 * BRINE_CONCENTRATION_G_L / 1000
        precipitated_kg = 0.0
        for row in rows:
            humidity = min(98, max(0, row["humidity"] + humidity_shift)) / 100
            # Simplified empirical evaporation model for a comparative simulation.
            potential = max(0.0, row["water"] - 10) * (1 - humidity) * 0.95 * wind / 24
            for _ in range(STEPS_PER_HOUR):
                lost = min(max(0.0, depth_mm - 1.0), potential / STEPS_PER_HOUR)
                depth_mm -= lost
                capacity_kg = depth_mm * POND_AREA_M2 * 260 / 1000
                precipitation = max(0.0, dissolved_kg - capacity_kg)
                dissolved_kg -= precipitation
                precipitated_kg += precipitation
        evaporation.append((initial_depth_mm - depth_mm) * 24 / len(rows))
        recoverable_salt.append(precipitated_kg * 0.65 * 24 / len(rows))
    return {
        "evaporation_mm_day": round(sum(evaporation) / len(evaporation), 3),
        "salt_kg_day": round(sum(recoverable_salt) / len(recoverable_salt), 3),
        "evaporation_range_mm_day": [round(min(evaporation), 3), round(max(evaporation), 3)],
        "weather_scenarios": len(WEATHER_SCENARIOS),
        "integration_steps": len(WEATHER_SCENARIOS) * len(rows) * STEPS_PER_HOUR,
        "pond_area_m2": POND_AREA_M2,
        "initial_brine_g_l": BRINE_CONCENTRATION_G_L,
    }
