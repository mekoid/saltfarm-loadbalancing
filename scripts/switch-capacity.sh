#!/usr/bin/env bash
set -euo pipefail
case ${1:-} in
    homogeneous) quotas=(1 1 1) ;;
    heterogeneous) quotas=(0.5 1 1.5) ;;
    *) echo 'Usage: switch-capacity.sh homogeneous|heterogeneous' >&2; exit 2 ;;
esac
exec 9>/run/lock/saltfarm-capacity
flock 9
rm -f /run/saltfarm-capacity
for i in "${!quotas[@]}"; do
    id=$((101+i))
    pct set "$id" -cores 2 -cpulimit "${quotas[i]}"
    pct config "$id" | awk '/^(cores|cpulimit):/'
    # In an unprivileged LXC the namespace root can report "max". The
    # effective Proxmox quota is on the parent cgroup visible on the host.
    read -r quota period < "/sys/fs/cgroup/lxc/$id/cpu.max"
    awk -v q="$quota" -v p="$period" -v want="${quotas[i]}" 'BEGIN {exit !(p>0 && q/p==want)}'
    printf 'CT %s cpu.max %s %s\n' "$id" "$quota" "$period"
done
install -d -m 700 /etc/saltfarm
printf '%s\n' "$1" >/etc/saltfarm/capacity
printf '%s\n' "$1" >/run/saltfarm-capacity
