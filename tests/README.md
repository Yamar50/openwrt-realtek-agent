# Additional hardware tests for OpenWrt realtek (`rtl_otto`)

Hardware tests that run on the switch itself, with one to three cables that connect its
ports in pairs. They cover what the kernel's `net/forwarding` selftests do not ask
(hardware routing and VLAN separation, next-hop conflicts on a shared `(MAC, VID)` table,
tc rules against routes, QinQ, bonds, host FDB entries, hardware ETS and TBF), and they
ask some of what those do ask in a fraction of the time.

`port-separation.sh`, `host-delivery.sh`, `bridge-basics.sh` and `bridge-multicast.sh` are
modelled on `no_forwarding`, `local_termination`, `bridge_vlan_unaware`,
`bridge_vlan_aware`, `bridge_locked_port`, `bridge_mdb` and `bridge_vlan_mcast` in
`tools/testing/selftests/net/forwarding` (GPL-2.0). They are for daily work; results of the
kernel selftests are still what a reviewer expects in a PR.

All scripts take switch port names as arguments. Use ports that nobody needs, on a test
device: while a test runs, the switch forwards between them, has addresses and routes from
192.0.0.0/16, 198.18.0.0/15, 198.51.0.0/16 and 203.0.0.0/16, and may stop offloading or
routing other traffic for a moment. Stop `fw4` (`/etc/init.d/firewall stop`) before.

## Running all of them

Copy the directory to the switch together with the commit it is from, which `run-all.sh`
prints in its first line, next to a checksum of the scripts:

    git log -1 --format=%h -- . > VERSION
    tar c . | ssh root@switch 'mkdir -p /root/tests && tar x -C /root/tests'

`bash run-all.sh <r1> <p1> <r2> <p2> <r3> <p3>` runs every test that the given cable
loops (one to three) allow and prints one table: cases passed, failed and skipped,
warnings in the kernel log while a test ran, and what it did not put back (port MAC
addresses, masters, devices, namespaces). Start it right after a cold boot; `-f <port>`
names one more switch port (default: the third loop), `-t "<test> ..."` picks tests. Run it without and with your patch, the
second time with `-b <logs of the first run>`: it then lists every case and every single
check that changed, so what is red on your family anyway does not get in the way, and a
red case that breaks more is still noticed. Post the whole output: the
first lines name the tests, the SoC and the OpenWrt revision, and the NOTE and FAIL lines stand below the table.

## Tests

| Script | Ports needed | What it verifies |
|---|---|---|
| `bridge-leave-vlan-crash.sh <p1>` | 1 free port (no cable) | Leaving a VLAN-unaware bridge while a VLAN upper exists does not crash DSA (`br_vlan_get_info` NULL deref) |
| `fdb-cross-db-vlan.sh <p1> <p2>` | 2 free ports (no cable) | Tagged `DSA_DB_PORT` host FDB install/cleanup on `vlan_filtering=1` bridge leave (0 leaks) and cross-DB preservation between `DSA_DB_PORT` and `DSA_DB_BRIDGE` |
| `qos-ets-qtbf.sh <h1> <swp1> <swp2> <h2>` | 2 loops (`h1-swp1`, `swp2-h2`) | Root ETS (SP + DWRR weights + rejection/fallback), simultaneous per-queue TBF shaping, invalid-child de-offload/re-offload, and clean root TBF recovery |
| `nexthop-conflicts.sh <r1> <p1> <r2> <p2>` | 2 loops (`r1-p1`, `r2-p2`) | Same gateway `(MAC, VID)` conflicts: standalone vs. standalone route, standalone route vs. static bridge FDB (both orders), and standalone route vs. bridge route (both orders) |
| `l3-isolation.sh <r1> <p1> <r2> <p2>` | 2 loops (`r1-p1`, `r2-p2`) | Hardware L3 routing vs. `PORT_ISO_CTRL`: standalone -> other standalone, bridge -> standalone, and same-port standalone HW offload |
| `l3-vlan-separation.sh <r1> <p1> <r2> <p2>` | 2 loops (`r1-p1`, `r2-p2`) | Hardware L3 routing only from VLANs Linux routes: a VLAN that is only bridged (untagged or tagged), the bridge joining and leaving it, its upper down, a PVID change by flags alone, bridge admin down/up for its untagged PVID, a tag without a VLAN upper on a standalone port; routed VLANs must still get through |
| `l3-bridge-vid.sh <r1> <p1> <r2> <p2> [r3]` | 2 loops (`r1-p1`, `r2-p2`), optional free port `r3` | Routes through a bridge while its VID changes: VLAN filtering turned on and off, two bridges built again in the other order, a route added before the first port joined, a VLAN upper before and after VLAN filtering; the offload flag must match what happens |
| `l3-gateway-move.sh <r1> <p1> <r2> <p2> <r3> <p3>` | 3 loops | A gateway moving between an ordinary and an isolated port of its bridge without any event: no black hole for hosts on isolated ports |
| `l3-standalone-vlan-routing.sh <r> <p>` | 1 loop | Routing between VLAN uppers of one standalone port, received tagged; run it first after a cold boot |
| `bridge-unaware-isolation.sh <p1> <p2> <p3> <p4>` | 2 loops (`p1-p2`, `p3-p4`) | Two VLAN-unaware bridges learning the same peer MAC keep isolated FDBs (both ports hold it at the same time), `bridge fdb show` leaks no VID of the driver, and a VLAN-unaware bridge preserves 802.1Q tags intact |
| `l3-hw-contract.sh <r1> <p1> <r2> <p2>` | 2 loops (`r1-p1`, `r2-p2`) | End-to-end HW L3 contract (IPv4 + IPv6): CPU tx=0 + TTL/HL decrement, TTL/HL=1 exception trap (Time Exceeded), `GW_MAC_ERR` L2 bridging for non-switch DMAC, LPM add/delete order (`/28` vs `/24`), and delivery while the egress MAC is another one, back in hardware afterwards |
| `port-separation.sh <s1> <h1> <s2> <h2>` | 2 loops (`s1-h1`, `s2-h2`) | Nothing passes between ports that are not bridged together: standalone, two bridges (VLAN-unaware, and VLAN-aware with the same VLANs), different PVIDs, isolated ports; 7 kinds of frames in 11 VLANs, both directions, with a control before and after. Asks what the kernel selftest `no_forwarding` asks, without waiting 5 s for every ping that must fail |
| `two-bridges.sh <r1> <p1> <r2> <p2> <r3> <p3>` | 3 loops (`r1-p1`, `r2-p2`, `r3-p3`) | Two bridges with a host of the same MAC address each: frames for the host in one bridge arrive there also after its twin in the other has spoken, for VLAN-unaware bridges, VLAN-aware ones with different VLANs and with the same VLAN (untagged and tagged), and one of each kind; and the router answers in both bridges with one address |
| `l2-bucket.sh <r1> <p1> <r2> <p2>` | 2 loops (`r1-p1`, `r2-p2`) | More addresses in one bucket of the L2 table than it and the CAM take: every one still gets its frames, also after all of them moved to the other port, a static entry next to them works, and a flush leaves none behind. The addresses collide by construction, for both hash algorithms of each family |
| `l3-ipv6-src-route.sh` | none | An IPv6 route next to a source-specific one for the same destination: once it is deleted, its network device can be removed. If the driver still holds the route, the removal never finishes |
| `l3-write-failure.sh <r1> <p1> <r2> <p2>` | 2 loops (`r1-p1`, `r2-p2`) | Routes as PIE rules (RTL838x, RTL839x): after a table write that fails, frames go to the CPU and not to an old gateway, and the driver writes the rules again by itself. Needs a test kernel with `l3-write-failure.diff`, which makes writes fail on request; skipped without it |
| `bridge-basics.sh <s1> <h1> <s2> <h2>` | 2 loops (`s1-h1`, `s2-h2`) | The bridge forwards as configured, with and without VLAN filtering: learning, moving, ageing, flood flags, VLAN membership, other TPIDs, priority tags, no PVID, locked ports and MAB. Asks what the kernel selftests `bridge_vlan_unaware`, `bridge_vlan_aware` and `bridge_locked_port` ask, and names what failed |
| `bridge-multicast.sh <s1> <h1> <s2> <h2>` | 2 loops (`s1-h1`, `s2-h2`) | Multicast goes where the bridge wants it: entries by hand, real IGMPv2/v3 and MLDv1/v2 joins and leaves, two groups that share a MAC address and two sources of one group, groups of the bridge itself, 224.0.0.x and ff02::1, port down and up, queries with the tag of their VLAN. Asks what the forwarding parts of `bridge_mdb` and `bridge_vlan_mcast` ask; no source lists, which DSA does not hand to drivers |
| `host-delivery.sh <s> <h>` | 1 loop (`s-h`) | The CPU gets what is meant for it, in eight set-ups (port, VLAN upper, bridges with and without VLAN filtering, and VLAN uppers of those): own and second address, broadcast, joined groups, promiscuous and allmulticast, STP, LLDP, 802.1X, PTP. Asks what the kernel selftest `local_termination` asks, plus the control protocols |
| `bridge-qinq.sh <r1> <p1> <r2> <p2>` | 2 loops (`r1-p1`, `r2-p2`) | 802.1ad bridge: S-tag pushed and popped with the C-tag left alone (also when its number is that of another S-VLAN, and for full-size frames), no leaks between two S-VLANs, the same VID in an 802.1Q bridge, and the port back on an 802.1Q bridge |
| `tc-vs-l3.sh <r1> <p1> <r2> <p2>` | 2 loops (`r1-p1`, `r2-p2`) | tc flower against offloaded routes: drop and trap win over the route whichever came first, the route comes back, counters start at 0 in a reused entry, `pref` order, and routes and VLAN separation with as many tc rules as the driver takes |
| `lag-hw.sh <r1> <p1> <r2> <p2> <r3> <p3>` | 3 loops (`r1-p1` and `r2-p2` form the bond) | Traffic through an offloaded bond: both members used, broadcasts once and not back, a member down, without link, leaving and joining, frames lost at failover, and routing from a VLAN upper of the bond |

## Packages required on the switch

- All: `bash`, `ip-full`, `ip-bridge`, `gawk`; all that send traffic: `iputils-ping`,
  `tcpdump`, `mausezahn` (busybox `ping` does not do; the scripts check).
- `host-delivery.sh`, `fdb-cross-db-vlan.sh`: `kmod-macvlan`. `l3-bridge-vid.sh`: `kmod-dummy`.
  `lag-hw.sh`: `kmod-bonding`. `tc-vs-l3.sh`, `bridge-basics.sh` (L4): `tc-tiny` or `tc-full`,
  `kmod-sched-core`, `kmod-sched-flower`.
- `qos-ets-qtbf.sh`: `tc-tiny` or `tc-full`, `ethtool-full`, `kmod-vrf`, `kmod-sched-core`,
  `kmod-sched-ets`, and `CONFIG_NET_L3_MASTER_DEV=y`.

## Other switch drivers

Only `fdb-cross-db-vlan.sh` needs `rtl_otto` (it reads its debugfs). The others use `ip`,
`bridge`, `tc` and what the kernel reports, and read the driver's debugfs only for extra
output. They put the far ends of the cable loops into network namespaces, which every DSA
driver allows; `mlxsw`, `prestera` and `rocker` do not (6.18), there the kernel selftests with
their VRFs are the way. On a driver without route offload the `l3-*` tests say so in a NOTE or
fail where they ask for the hardware. So far all of them have run on RTL838x only.

## Notes

- Every script cleans up its bridges, VLANs, namespaces, VRFs, and qdiscs via
  `trap cleanup EXIT` and checks prerequisites before starting.
- On big-endian MIPS switches, `mausezahn -Q` has an upstream byte-order bug
  (netsniff-ng #225); these scripts use Linux 802.1Q VLAN interfaces so they do
  not depend on `mausezahn -Q`.
- `l3-isolation.sh`, `nexthop-conflicts.sh`, `l3-standalone-vlan-routing.sh` and cases 6
  and 7 of `l3-bridge-vid.sh` put VLAN devices on the far end of
  the cable loops, which are standalone ports. They need a driver whose standalone
  ports accept tagged frames; where standalone ports filter by VLAN, tagged frames
  are dropped at ingress (`dot1dTpPortInDiscards`) and every case that counts
  traffic fails although the router side works. Check one leg with a ping first.
- `NOTE` lines say what a result does not prove, such as a route that the CPU forwards.

### Red on `rtl_otto` for known reasons (RTL8380, December 2026)

With openwrt#27421 and openwrt#27497 applied, these are left:

| Cases | Reason |
|---|---|
| `bridge-basics.sh` U3, A3 | RTL83xx ignores the flood flags of a port (openwrt#27387) |
| `bridge-basics.sh` U2, A2, L3 | an entry added from outside, or a locked one, does not move with its host (openwrt#27365) |
| `bridge-multicast.sh` M2 | DSA does not count the entries of a user port by MAC address: leaving one group silences another with the same address. A gap of the kernel, not of the driver |
| `host-delivery.sh` 3a, 4a, 5a, 7a, 8a "second", 3b to 8b | macvlan on a bridge and a promiscuous bridge do not reach the hardware |
| `tc-vs-l3.sh` 9, 10 | rules are placed in the order they were added, not by `pref` |
| `two-bridges.sh` 3, 4 | the switch has one FDB per VID, and VLAN-aware bridges with the same VID share it |

On a kernel with lockdep, `host-delivery.sh` can bring up "inconsistent lock state" in
`macvlan_process_broadcast` (the log names `macvlan_common_newlink`, the next symbol an
OpenWrt module keeps): a bug of `macvlan` on 32-bit CPUs (6.18), not of the switch driver. Lockdep is off after it, so run the other tests first, or reboot.

Without those two pull requests much more is red. Standalone ports drop tagged frames, and the far ends of the
loops are standalone ports: most of `bridge-multicast.sh` and parts of `bridge-qinq.sh`,
`port-separation.sh` (the controls), `nexthop-conflicts.sh` and `bridge-basics.sh` fail for
that reason alone. `host-delivery.sh` 5a to 7a "own" and `fdb-cross-db-vlan.sh` 2 and 4b show
addresses that are not entered, and there is no route offload on RTL838x. Compare runs with
`-b` instead of counting red cases. `bridge-leave-vlan-crash.sh` crashes such a kernel: leave
it out with `-t`, or expect a reboot.

With openwrt#27497 alone, `l3-isolation.sh` 1 to 3, `nexthop-conflicts.sh` 1c, 2b, 3b and
`lag-hw.sh` 12 are red because the gateway of the test is cabled to the same switch: its port
finds the next hop entry of the route and drops the frame for port isolation. A gateway of its
own is not affected.

### More

- What the switch has to do may not be done by the CPU: that is a failure. `NOHW=1` makes
  the tests accept forwarding by the CPU. A routing test is skipped if the driver leaves no
  flag (`rt_offload`, `rt_trap`) on the route at all, so offloads no routes. With `NOHW=1`
  they pass on veth pairs of any Linux machine, which tells a broken test from a broken switch.
- Run them first after a cold boot when they are to prove a fix: a VLAN that an
  earlier test or bridge touched can hide a table the driver never initialised.
- Remember to test on the target SoC family and report which SoC, kernel, and
  OpenWrt revision you ran against when posting results in a PR.
