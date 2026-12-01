#!/usr/bin/env bash
set -euo pipefail
case ${1:-} in
    homogeneous) quotas=(1 1 1) ;;
    heterogeneous) quotas=(0.5 1 1.5) ;;
    *) echo 'Usage: switch-capacity.sh homogeneous|heterogeneous' >&2; exit 2 ;;
esac
exec 9>/run/lock/saltfarm-capacity
flock 9
changed=false
for i in "${!quotas[@]}"; do
    id=$((101+i))
    config=$(pct config "$id")
    if ! awk -v want="${quotas[i]}" '
        $1 == "cores:" { cores=$2 }
        $1 == "cpulimit:" { limit=$2 }
        END { exit !(cores==2 && limit==want) }
    ' <<< "$config"; then
        pct set "$id" -cores 2 -cpulimit "${quotas[i]}"
        changed=true
    fi
    pct config "$id" | awk '/^(cores|cpulimit):/'
    # In an unprivileged LXC the namespace root can report "max". The
    # effective Proxmox quota is on the parent cgroup visible on the host.
    read -r quota period < "/sys/fs/cgroup/lxc/$id/cpu.max"
    awk -v q="$quota" -v p="$period" -v want="${quotas[i]}" 'BEGIN {exit !(p>0 && q/p==want)}'
    printf 'CT %s cpu.max %s %s\n' "$id" "$quota" "$period"
done
if [[ ! -d /etc/saltfarm ]]; then install -d -m 700 /etc/saltfarm; fi
for state in /etc/saltfarm/capacity /run/saltfarm-capacity; do
    if [[ ! -f $state ]] || [[ $(<"$state") != "$1" ]]; then
        printf '%s\n' "$1" >"$state"
        changed=true
    fi
done
if $changed; then echo SALT_FARM_CHANGED; fi
