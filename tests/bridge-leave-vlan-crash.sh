#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Reproducer for the DSA bridge_leave crash with a VLAN upper on a VLAN-unaware
# bridge port (br_vlan_get_info() NULL deref in dsa_port_reset_vlan_filtering()).
# Runs on the switch on a single free port (no cable required).
# Usage: sh bridge-leave-vlan-crash.sh <port>
set -eu

P=${1:-}
[ -n "$P" ] || { echo "Usage: $0 <free-switch-port>"; exit 2; }
[ -d "/sys/class/net/$P" ] || { echo "ABORT: interface $P not found"; exit 1; }
[ ! -e "/sys/class/net/$P/master" ] || { echo "ABORT: $P is already in a bridge"; exit 1; }

BR=br_crash_test

cleanup() {
	trap "" INT TERM
	ip link set "$P" nomaster 2>/dev/null || true
	ip link del "$P.100" 2>/dev/null || true
	ip link del "$BR" 2>/dev/null || true
}
trap cleanup EXIT
trap "exit 130" INT TERM

echo "# bridge-leave-vlan-crash on $P ($(uname -r), $(date '+%F %T'))"
ip link set "$P" up
ip link add link "$P" name "$P.100" type vlan id 100
ip link set "$P.100" up
ip link add "$BR" type bridge vlan_filtering 0
ip link set "$BR" up
ip link set "$P" master "$BR"
ip link set "$P" nomaster
echo "PASS: $P left VLAN-unaware bridge with $P.100 active without crashing"
