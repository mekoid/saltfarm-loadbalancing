#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${BASE_URL:?Set reachable load balancer URL}"
: "${BASELINE:?Set common validated pilot capacity in requests/s}"
: "${PVE_SSH:?Set SSH target with noninteractive authorization}"
remote_dir=${REMOTE_DIR:-/opt/saltfarm-loadbalancing}
[[ $remote_dir =~ ^/[a-zA-Z0-9_/-]+$ ]]
output=${RUN_DIR:-results/raw/$(date -u +%Y%m%dT%H%M%SZ)}
mkdir -p "$output"
exec 9>"$output/.lock"
flock -n 9
python3 scripts/matrix.py "${REPETITIONS:-10}" "$BASELINE" "${SEED:-241}" > "$output/matrix.candidate"
if [[ -e $output/matrix.csv ]]; then
    cmp "$output/matrix.candidate" "$output/matrix.csv"
    rm "$output/matrix.candidate"
else
    mv "$output/matrix.candidate" "$output/matrix.csv"
fi
control() { ssh -i "${SSH_KEY:-$HOME/.ssh/saltfarm_pve}" -o BatchMode=yes "$PVE_SSH" "cd $remote_dir && scripts/$*"; }
failures=0
processed=0
while IFS=, read -r algo capacity traffic workload repetition rate; do
    name="$algo-$capacity-$traffic-$workload-$repetition"
    [[ ! -e $output/$name.ok ]] || continue
    passed=false
    for attempt in 1 2; do
        trial=$(mktemp -d "$output/$name.attempt.XXXXXXXX")
        if (
            control "switch-capacity.sh $capacity" || exit
            control "switch-algorithm.sh $algo" || exit
            control "health-check.sh $algo" || exit
            export BASE_URL RATE="$rate"
            DURATION="${WARMUP:-15s}" k6 run "tests/$workload.js" || exit
            date -u +%FT%TZ > "$trial/start"
            date -u +%s > "$trial/start-epoch"
            DURATION="${DURATION:-45s}" k6 run --summary-export "$trial/summary.json" \
                --out "json=$trial/samples.json.gz" "tests/$workload.js"
            date -u +%s > "$trial/end-epoch"
            python3 scripts/capture-prometheus.py "$trial"
        ) >"$trial/run.log" 2>&1; then
            date -u +%FT%TZ > "$trial/end"
            printf '%s\n' "$(basename "$trial")" > "$output/$name.ok"
            passed=true
        fi
        sleep "${COOLDOWN:-15}"
        if "$passed"; then break; fi
    done
    if ! "$passed"; then failures=$((failures+1)); fi
    processed=$((processed+1))
    if (( ${RUN_LIMIT:-0} > 0 && processed >= RUN_LIMIT )); then break; fi
done < <(tail -n +2 "$output/matrix.csv")
printf 'Failed combinations: %s\n' "$failures"
(( failures == 0 ))
