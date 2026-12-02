#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${BASE_URL:?Set reachable load balancer URL}"
: "${BASELINE:?Set common pilot-derived capacity in requests/s}"
: "${PVE_SSH:?Set the Proxmox SSH target}"
remote_dir=${REMOTE_DIR:-/opt/saltfarm-loadbalancing}
[[ $remote_dir =~ ^/[A-Za-z0-9_/-]+$ ]]
export BASE_URL BASELINE
export WARMUP=${WARMUP:-10s} DURATION=${DURATION:-30s} COOLDOWN=${COOLDOWN:-10}
export REQUEST_TIMEOUT=32s GRACEFUL_STOP=35s MIN_CPU_SAMPLES=3
export REPETITIONS=${REPETITIONS:-10} SEED=${SEED:-241}
export VUS=${VUS:-192} MAX_VUS=${MAX_VUS:-512}
export BENCHMARK_PROFILE=${BENCHMARK_PROFILE:-domain}
export PROMETHEUS_URL=${PROMETHEUS_URL:-http://monitoring.tripens:9090}
export K6_VERSION
K6_VERSION=$(k6 version)
for value in "$BASELINE" "$REPETITIONS" "$SEED" "$VUS" "$MAX_VUS" "$COOLDOWN" "${RUN_LIMIT:-0}"; do
    [[ $value =~ ^(0|[1-9][0-9]*)$ ]] || { echo 'Expected a nonnegative integer' >&2; exit 2; }
done
(( REPETITIONS > 0 && VUS > 0 && MAX_VUS >= VUS ))
[[ $WARMUP =~ ^[1-9][0-9]*s$ && $DURATION =~ ^[1-9][0-9]*s$ ]]
(( ${DURATION%s} >= 30 ))
[[ $BENCHMARK_PROFILE == domain || $BENCHMARK_PROFILE == pbkdf2 ]]
unset RPS ENFORCE_THRESHOLDS EXPECTED_BACKEND
mkdir -p results/raw
exec 8>results/.saltfarm-benchmark.lock
flock -n 8
if [[ -z ${RUN_DIR:-} ]]; then
    output=$(mktemp -d "results/raw/$BENCHMARK_PROFILE-$(date -u +%Y%m%dT%H%M%SZ).XXXXXXXX")
else
    output=$RUN_DIR
    mkdir -p "$output"
fi
printf 'Results: %s\n' "$output"
exec 9>"$output/.lock"
flock -n 9
python3 scripts/matrix.py "$REPETITIONS" "$BASELINE" "$SEED" >"$output/matrix.candidate"
if [[ -e $output/matrix.csv ]]; then
    cmp "$output/matrix.candidate" "$output/matrix.csv"
    rm "$output/matrix.candidate"
else
    mv "$output/matrix.candidate" "$output/matrix.csv"
fi
local_app_hash=$(python3 scripts/experiment-manifest.py "$output")
ssh_host() { ssh -n -i "${SSH_KEY:-$HOME/.ssh/saltfarm_pve}" -o BatchMode=yes -o ConnectTimeout=10 "$PVE_SSH" "$1"; }
control() { ssh_host "cd $remote_dir && scripts/$*"; }
initial_capacity=$(ssh_host 'cat /etc/saltfarm/capacity')
initial_algorithm=$(curl -fsS --max-time 10 -D - -o /dev/null "$BASE_URL/health" |
    awk 'tolower($1)=="x-lb-algorithm:"{gsub(/\r/,"",$2);print $2}')
case "$initial_capacity:$initial_algorithm" in
    homogeneous:rr|homogeneous:wrr|homogeneous:lc|heterogeneous:rr|heterogeneous:wrr|heterogeneous:lc) ;;
    *) echo 'Could not determine original service profile' >&2; exit 1 ;;
esac
restore() {
    local status=$?
    trap - EXIT
    control "switch-capacity.sh $initial_capacity" &&
        control "switch-algorithm.sh $initial_algorithm" || status=1
    exit "$status"
}
trap restore EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
verify() {
    local capacity=$1 algorithm=$2 artifact=$3
    ssh_host "cd $remote_dir && python3 scripts/verify-experiment.py $capacity $algorithm" >"$artifact" || return
    python3 - "$local_app_hash" "$artifact" <<'PY'
import json, sys
d = json.load(open(sys.argv[2]))
if any(node["source_sha256"] != sys.argv[1] for node in d["backends"]):
    raise SystemExit("Deployed application does not match the benchmark manifest")
PY
}
failures=0
processed=0
paused=false
while IFS=, read -r algo capacity traffic workload repetition rate <&3; do
    if [[ -e $output/PAUSE ]]; then paused=true; break; fi
    name="$algo-$capacity-$traffic-$workload-$repetition"
    [[ ! -e $output/$name.ok ]] || continue
    passed=false
    for attempt in 1 2; do
        trial=$(mktemp -d "$output/$name.attempt.XXXXXXXX")
        printf '%s\n' "Running $name (attempt $attempt)"
        if (
            python3 scripts/experiment-manifest.py "$output" >/dev/null || exit
            control "switch-capacity.sh $capacity" || exit
            control "switch-algorithm.sh $algo" || exit
            verify "$capacity" "$algo" "$trial/config-before.json" || exit
            export RATE="$rate" EXPECTED_ALGORITHM="$algo"
            DURATION="$WARMUP" k6 run --no-color "tests/$workload.js" || exit
            date -u +%FT%TZ >"$trial/start"
            date +%s.%N >"$trial/start-epoch"
            python3 scripts/measure-k6.py "$trial/generator.json" run --no-color --summary-export "$trial/summary.json" \
                --out "json=$trial/samples.json.gz" "tests/$workload.js" || exit
            date +%s.%N >"$trial/end-epoch"
            test -s "$trial/samples.json.gz" || exit 1
            python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["metrics"]; assert d["http_reqs"]["count"] > 0; assert not d.get("config_mismatches", {}).get("count")' "$trial/summary.json" || exit
            python3 scripts/capture-prometheus.py "$trial" || exit
            verify "$capacity" "$algo" "$trial/config-after.json" || exit
            cmp "$trial/config-before.json" "$trial/config-after.json" || exit
            python3 scripts/experiment-manifest.py "$output" >/dev/null || exit
        ) >"$trial/run.log" 2>&1; then
            date -u +%FT%TZ >"$trial/end"
            printf '%s\n' "$(basename "$trial")" >"$output/$name.pending"
            mv "$output/$name.pending" "$output/$name.ok"
            passed=true
        fi
        sleep "$COOLDOWN"
        if "$passed" || [[ -e $output/PAUSE ]]; then break; fi
    done
    if ! "$passed"; then failures=$((failures+1)); fi
    processed=$((processed+1))
    if (( ${RUN_LIMIT:-0} > 0 && processed >= RUN_LIMIT )); then break; fi
done 3< <(tail -n +2 "$output/matrix.csv")
completed=$(find "$output" -maxdepth 1 -type f -name '*.ok' -printf '1\n' | wc -l)
expected=$(( $(wc -l <"$output/matrix.csv") - 1 ))
printf 'Completed runs: %s/%s. Failed cases this session: %s\n' "$completed" "$expected" "$failures"
(( failures == 0 )) && { $paused || (( ${RUN_LIMIT:-0} > 0 || completed == expected )); }
