#!/usr/bin/env bash
set -u
hostname
pveversion
ip -br address
ip route show table all
bridge link
bridge vlan
cat /etc/network/interfaces
df -h
free -m
pvesm status
for id in {100..104}; do
    pct status "$id"
    pct config "$id"
    pct exec "$id" -- sh -c 'ip -br address; ip route; cat /etc/resolv.conf; cat /etc/network/interfaces; command -v dhclient udhcpc; getent ahostsv4 deb.debian.org; df -h /; cat /sys/fs/cgroup/cpu.max'
done
