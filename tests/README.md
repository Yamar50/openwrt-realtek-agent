# Additional hardware tests for OpenWrt realtek (`rtl_otto`)

Self-contained regression tests for cases that the Linux kernel `net/forwarding`
selftests do not cover: shared `(MAC, VID)` L2/L3 next-hop conflicts, port
isolation during hardware routing, cross-database host FDB coexistence, the
DSA bridge-leave crash with VLAN uppers, and hardware ETS + per-queue TBF.

All scripts run directly on the switch (except `l3-isolation.sh` which can use
either a separate peer or a cable loop) and take switch port names as positional
arguments. Stop `fw4` (`/etc/init.d/firewall stop`) before running traffic tests
on ports outside your LAN bridge.

## Tests

| Script | Ports needed | What it verifies |
|---|---|---|
| `bridge-leave-vlan-crash.sh <p1>` | 1 free port (no cable) | Leaving a VLAN-unaware bridge while a VLAN upper exists does not crash DSA (`br_vlan_get_info` NULL deref) |
| `fdb-cross-db-vlan.sh <p1> <p2>` | 2 free ports (no cable) | Tagged `DSA_DB_PORT` host FDB install/cleanup on `vlan_filtering=1` bridge leave (0 leaks) and cross-DB preservation between `DSA_DB_PORT` and `DSA_DB_BRIDGE` |
| `qos-ets-qtbf.sh <h1> <swp1> <swp2> <h2>` | 2 loops (`h1-swp1`, `swp2-h2`) | Root ETS (SP + DWRR weights + rejection/fallback), simultaneous per-queue TBF shaping, invalid-child de-offload/re-offload, and clean root TBF recovery |
| `nexthop-conflicts.sh <p1> <p2> <p3> <p4> [p5]` | 2 loops (`p1-p2`, `p3-p4`), optional free bridge port `p5` | Same gateway `(MAC, VID)` conflicts: standalone vs. standalone route, standalone route vs. static bridge FDB (both orders), and standalone route vs. bridge route (both orders) |
| `l3-isolation.sh <p1> <p2> <p3> <p4>` | 2 loops (`p1-p2`, `p3-p4`) or external peer | Hardware L3 routing vs. `PORT_ISO_CTRL`: standalone -> other standalone, bridge -> standalone, and same-port standalone HW offload |

## Packages required on the switch

- Basic (`bridge-leave-vlan-crash.sh`, `fdb-cross-db-vlan.sh`): `ip-full`, `ip-bridge`
- Traffic tests (`qos-ets-qtbf.sh`, `nexthop-conflicts.sh`, `l3-isolation.sh`):
  `bash`, `ip-full`, `ip-bridge`, `tc-tiny` (or `tc-full`), `ethtool-full`,
  `mausezahn`, `tcpdump`, `iputils-ping`, `gawk`, `kmod-vrf`, `kmod-sched-core`,
  `kmod-sched-ets` (and `CONFIG_NET_L3_MASTER_DEV=y`).

## Notes

- Every script cleans up its bridges, VLANs, namespaces, VRFs, and qdiscs via
  `trap cleanup EXIT` and checks prerequisites before starting.
- On big-endian MIPS switches, `mausezahn -Q` has an upstream byte-order bug
  (netsniff-ng #225); these scripts use Linux 802.1Q VLAN interfaces so they do
  not depend on `mausezahn -Q`.
- `l3-isolation.sh` and `nexthop-conflicts.sh` put VLAN devices on the far end of
  the cable loops, which are standalone ports. They need a driver whose standalone
  ports accept tagged frames; where standalone ports filter by VLAN, tagged frames
  are dropped at ingress (`dot1dTpPortInDiscards`) and every case that counts
  traffic fails although the router side works. Check one leg with a ping first.
- Run them first after a cold boot when they are to prove a fix: a VLAN that an
  earlier test or bridge touched can hide a table the driver never initialised.
- Remember to test on the target SoC family and report which SoC, kernel, and
  OpenWrt revision you ran against when posting results in a PR.
