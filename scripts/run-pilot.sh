#!/usr/bin/env bash
# Run on the external k6 controller. Each invocation creates a separate result set.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${PVE_SSH:?Set the existing Proxmox SSH target}"
: "${BASE_URL:?Set the external Nginx URL}"
mode=${1:-system}
case $mode in direct|system|verify) ;; *) echo 'Usage: run-pilot.sh direct|system|verify' >&2; exit 2 ;; esac
exec 8>results/.saltfarm-benchmark.lock
flock -n 8
mkdir -p "${PILOT_ROOT:-results/raw}"
out=$(mktemp -d "${PILOT_ROOT:-results/raw}/pilot-$mode-$(date -u +%Y%m%dT%H%M%SZ).XXXXXXXX")
printf '%s\n' "$out"
remote_dir=${REMOTE_DIR:-/opt/saltfarm-loadbalancing}
[[ $remote_dir =~ ^/[A-Za-z0-9_/-]+$ ]]
ssh_host() { ssh -n -i "${SSH_KEY:-$HOME/.ssh/saltfarm_pve}" -o BatchMode=yes -o ConnectTimeout=10 "$PVE_SSH" "$1"; }
control() { ssh_host "cd $remote_dir && scripts/$*"; }
original_capacity=$(ssh_host 'cat /etc/saltfarm/capacity')
original_algorithm=$(curl -fsS -D - -o /dev/null "$BASE_URL/health" | awk 'tolower($1)=="x-lb-algorithm:"{gsub(/\r/,"",$2);print $2}')
case "$original_capacity:$original_algorithm" in
    homogeneous:rr|homogeneous:wrr|homogeneous:lc|heterogeneous:rr|heterogeneous:wrr|heterogeneous:lc) ;;
    *) echo 'Could not read the original profile' >&2; exit 1 ;;
esac
restore() {
    local status=$?
    trap - EXIT
    control "switch-capacity.sh $original_capacity" &&
        control "switch-algorithm.sh $original_algorithm" || status=1
    exit "$status"
}
trap restore EXIT
export BENCHMARK_PROFILE=domain VUS=${VUS:-192} MAX_VUS=${MAX_VUS:-512}
export PROMETHEUS_URL=${PROMETHEUS_URL:-http://monitoring.tripens:9090}
export DURATION=${PILOT_DURATION:-20s}
export REQUEST_TIMEOUT=${PILOT_REQUEST_TIMEOUT:-8s} GRACEFUL_STOP=${PILOT_GRACEFUL_STOP:-10s}
unset RPS ENFORCE_THRESHOLDS
printf '%s\n' 'case,capacity,algorithm,workload,offered_rps,target_backend' >"$out/cases.csv"
run() {
    local capacity=$1 algorithm=$2 workload=$3 rate=$4 url=$5 target=${6:-lb}
    local name=$capacity-$algorithm-$workload-$rate-$target
    local trial=$out/$name
    mkdir "$trial"
    printf '%s,%s,%s,%s,%s,%s\n' "$name" "$capacity" "$algorithm" "$workload" "$rate" "$target" >>"$out/cases.csv"
    echo "Running $name"
    (
        export BASE_URL="$url" RATE="$rate" EXPECTED_ALGORITHM="$algorithm" EXPECTED_BACKEND=""
        if [[ $target != lb ]]; then
            export EXPECTED_ALGORITHM="" EXPECTED_BACKEND="$target"
        fi
        DURATION=3s k6 run --no-color "tests/$workload.js"
        date +%s.%N >"$trial/start-epoch"
        python3 scripts/measure-k6.py "$trial/generator.json" run --no-color --summary-export "$trial/summary.json" "tests/$workload.js"
        date +%s.%N >"$trial/end-epoch"
        python3 scripts/capture-prometheus.py "$trial"
    ) >"$trial/run.log" 2>&1
    sleep 3
}
defaults=${PILOT_RATES:-200 350 450}
case $mode in
direct)
    control 'switch-capacity.sh heterogeneous' >"$out/capacity.log"
    control 'switch-algorithm.sh rr' >>"$out/capacity.log"
    for node in 1 2 3; do
        printf -v target 'backend-%02d' "$node"
        case $node in
            1) rates=${PILOT_DIRECT_RATES_101:-10 20 35} ;;
            2) rates=${PILOT_DIRECT_RATES_102:-35 75 150} ;;
            3) rates=${PILOT_DIRECT_RATES_103:-50 110 220} ;;
        esac
        for rate in $rates; do
            [[ $rate =~ ^[1-9][0-9]*$ ]] || exit 2
            run heterogeneous direct uniform "$rate" "${DIRECT_BASE_URL:-$BASE_URL}:810$node" "$target"
        done
    done
    ;;
system)
    for capacity in ${PILOT_CAPACITIES:-homogeneous heterogeneous}; do
        [[ $capacity == homogeneous || $capacity == heterogeneous ]] || exit 2
        control "switch-capacity.sh $capacity" >"$out/$capacity.log"
        control 'switch-algorithm.sh rr' >>"$out/$capacity.log"
        for workload in ${PILOT_WORKLOADS:-uniform variable}; do
            [[ $workload == uniform || $workload == variable ]] || exit 2
            for rate in $defaults; do
                [[ $rate =~ ^[1-9][0-9]*$ ]] || exit 2
                run "$capacity" rr "$workload" "$rate" "$BASE_URL"
            done
        done
    done
    ;;
verify)
    : "${BASELINE:?Set the pilot-derived shared baseline}"
    [[ $BASELINE =~ ^[1-9][0-9]*$ ]] || exit 2
    rate=$(( (9 * BASELINE + 5) / 10 ))
    for capacity in homogeneous heterogeneous; do
        control "switch-capacity.sh $capacity" >"$out/$capacity.log"
        for algorithm in rr wrr lc; do
            control "switch-algorithm.sh $algorithm" >>"$out/$capacity.log"
            ssh_host "cd $remote_dir && python3 scripts/verify-experiment.py $capacity $algorithm" >"$out/$capacity-$algorithm.json"
            for workload in ${PILOT_VERIFY_WORKLOADS:-uniform variable}; do
                [[ $workload == uniform || $workload == variable ]] || exit 2
                run "$capacity" "$algorithm" "$workload" "$rate" "$BASE_URL"
            done
        done
    done
    ;;
esac
touch "$out/pilot.done"
