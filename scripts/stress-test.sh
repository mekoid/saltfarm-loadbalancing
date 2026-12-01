#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

# Run a reproducible k6 load against the Nginx VIP and preserve the summary,
# per-request samples, and console output for later comparison.
: "${BASE_URL:=http://tambakgaram.tripens}"
: "${BASELINE:=160}"
: "${LEVEL:=medium}"       # low=20%, medium=50%, high=90% of BASELINE
: "${WORKLOAD:=uniform}"   # uniform | variable
: "${DURATION:=60s}"
: "${PREALLOCATED_VUS:=64}"
: "${MAX_VUS:=128}"
: "${COOLDOWN:=10s}"

[[ "$BASELINE" =~ ^[1-9][0-9]*$ ]] || { echo "BASELINE must be a positive integer" >&2; exit 2; }

case "$LEVEL" in
  low)    rate=$((BASELINE * 20 / 100)) ;;
  medium) rate=$((BASELINE * 50 / 100)) ;;
  high)   rate=$((BASELINE * 90 / 100)) ;;
  *) echo "LEVEL must be low, medium, or high" >&2; exit 2 ;;
esac
case "$WORKLOAD" in
  uniform) test_file=tests/uniform.js ;;
  variable) test_file=tests/variable.js ;;
  *) echo "WORKLOAD must be uniform or variable" >&2; exit 2 ;;
esac
k6_bin=$(command -v k6 || true)
if [[ -z "$k6_bin" && -x "$HOME/.local/bin/k6" ]]; then k6_bin="$HOME/.local/bin/k6"; fi
[[ -n "$k6_bin" ]] || { echo "k6 not found; install k6 or add it to PATH" >&2; exit 127; }

stamp=$(date -u +%Y%m%dT%H%M%SZ)
output=${RUN_DIR:-"results/raw/stress-${LEVEL}-${WORKLOAD}-${stamp}"}
mkdir -p "$output"
exec 9>"$output/.lock"
flock -n 9 || { echo "Another test is using $output" >&2; exit 1; }

echo "Target: $BASE_URL | rate: ${rate} req/s (${LEVEL}) | workload: $WORKLOAD | duration: $DURATION"
curl -fsS --max-time 5 "$BASE_URL/health" >/dev/null || {
  echo "Health check failed: $BASE_URL/health" >&2; exit 1;
}
curl -fsS -D "$output/lb-headers.txt" -o /dev/null --max-time 10 "$BASE_URL/api/backend"
{
  printf 'started_utc=%s\n' "$(date -u +%FT%TZ)"
  printf 'base_url=%s\nrate=%s\nlevel=%s\nworkload=%s\nduration=%s\n' \
    "$BASE_URL" "$rate" "$LEVEL" "$WORKLOAD" "$DURATION"
} > "$output/config.txt"

export BASE_URL RATE="$rate" DURATION PREALLOCATED_VUS MAX_VUS
set +e
"$k6_bin" run --summary-export "$output/summary.json" \
  --out "json=$output/samples.json.gz" "$test_file" 2>&1 | tee "$output/k6.log"
status=${PIPESTATUS[0]}
set -e
date -u +%FT%TZ > "$output/finished_utc.txt"
echo "k6_exit_code=$status" >> "$output/config.txt"
echo "Results: $output"
echo "Grafana: http://monitoring.tripens/d/saltfarm/salt-farm-monitoring"
if [[ "$COOLDOWN" != 0 && "$COOLDOWN" != 0s ]]; then sleep "$COOLDOWN"; fi
exit "$status"
