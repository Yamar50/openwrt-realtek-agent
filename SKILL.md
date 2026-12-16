---
name: openwrt-realtek-agent
description: How to work with a coding agent on the OpenWrt realtek target (rtl838x/rtl839x/rtl930x/rtl931x, DSA driver rtl_otto, ethernet driver rteth) so that the result helps the maintainers instead of flooding them. Load before writing or changing driver code, before building or flashing a test image, before running kernel selftests on a switch, before opening a PR or posting in an OpenWrt issue or PR about the realtek target. Triggers - "realtek", "rtl838x", "rtl839x", "rtl930x", "rtl931x", "rtl_otto", "otto_", "rteth", "DSA", "selftest", "bridge_vlan", "no_forwarding", "local_termination", "PIE", "L2 table", "SDK", "OpenWrt PR".
---

# Working on the OpenWrt realtek target with an agent

Shared rules for people who work on the realtek target with a coding agent: hardening and refactoring before new
features, one solution for all SoC families, small reviewable PRs.

## 1. Code and commits

- **Clean and for all families beats short.** Extend an existing helper instead of copying it.
- **Big change: preparatory commits first**, without behaviour change, then the change. Cut a series so that its first
  commits make sense on their own.
- **Every commit is correct on its own.** No fix of a fix; code moves belong in the refactoring commit.
- **Stay on topic.** In review rounds change exactly what was asked; anything else found on the way goes into a note
  for a later PR.
- **Use what exists:** kernel mechanisms (DSA, switchdev, tc, devlink, ethtool helpers) and what the sister chips
  already do. Mainline drivers are the template; name the one you followed in the PR.
- **Before a driver-side notifier or scan, read what the core already tells the driver** and which `ds->` flags gate
  it. Example: DSA calls `port_set_host_flood()` when a port turns promiscuous (as bridge ports do when a VLAN upper of
  the bridge has an address of its own), but only if `dsa_switch_supports_uc_filtering()`. Also note that
  `dsa_fdb_present_in_other_db()` compares only within the same `db.type` (`net/dsa/dsa.c`); on switches where
  non-zero VIDs share L2 keys across `DSA_DB_PORT` and `DSA_DB_BRIDGE`, check both host database types before removing
  a CPU-port entry. In `port_bridge_join()`, `-EOPNOTSUPP` leaves the bridge in software (with the extack message
  as a warning), any other error fails the enslavement. Entries of a bridge database without a VID (the bridge's
  own address, host and MDB entries) are not replayed when `vlan_filtering` changes, so a driver that keeps them
  in a VID of its own must keep that VID for the bridge's lifetime.
- **Family differences as data or callbacks** in the family config, never as `if (family)`.
- **Names:** `otto_` for files and types, `otto_dsa_*` in the DSA driver, `rteth_*` in the ethernet driver, the family
  as `_838x_`. A name says what the thing does.
- **No needless layers, comments or checks.**
- **No false promises to the kernel:** reject what the hardware cannot do exactly (return an error, do not fake it).
- **Walk through orders and error paths** before submitting: delete after move, failed replace, full tables, insertion
  order. One sentence in the PR says that you did.
- **State spread over several hardware entries has no atomic write.** Order the writes so that every intermediate
  state handles every frame right (the catch-all entry goes in before the narrower one relies on it, and out after),
  and when a write fails, fall back to one entry that is right on its own (e.g. a trap of the whole match to the CPU).
  A function that reads such state back checks every entry the state relies on, not only the first. Setup that later
  code relies on (a PIE template, a reserved table range) fails the setup when it cannot be done; logging and going on
  leaves later code working on hardware that is not there. After a failed write, judge what the entries hold now,
  not what was meant: read them back, as a moved or reused entry may still hold its previous owner's rule, and an
  empty higher-priority entry lets frames reach a lower one (a shorter prefix). If the fallback is exactly the state
  that was asked for, report success, or the caller restores the old state; and let the read-back accept the
  driver's own fallback, or removal takes it for someone else's entry and leaves it behind. Rewriting a list of allow
  rules that ends in a trap: put the trap into the first entry, write the trap at its new place and the rules after
  the first, and replace the first entry last, so that no step lets more through than the list before or after.
- **Hardware must not route more than Linux does.** A route rule that matches only the destination routes any frame
  to the router MAC, also from a VLAN the bridge only bridges (no VLAN upper, or the bridge itself no member) or with
  a tag no VLAN device stands for; a host there gets past the VLAN separation. Check both what has to be routed and
  what must not be (`tests/l3-vlan-separation.sh`). RTL930x matches router MACs with a VID mask, RTL83xx needs PIE
  rules before the route rows.
- **Know which events reach the driver, and when.** DSA passes no change of only the flags of a bridge's own VLANs (a
  new PVID, untagged) on to the driver; a switchdev blocking notifier sees it. Notifiers come before the bridge or
  the core has completed the change: queue a work that takes RTNL and read the state there, not in the notifier.
- **A change that removes a writer must name who writes now.** Dropping a core callback or flag (e.g.
  `ds->needs_standalone_vlan_filtering`, after which DSA no longer calls `port_vlan_add()` for VLAN uppers of
  standalone ports) also drops every table field that path wrote. List the fields, and check that setup initialises
  them or another path keeps them: on RTL8380 the VLAN untag masks were never written at setup, and routed frames
  out of a standalone port's VLAN upper left untagged after boot. The vendor SDK's init and `*_create`/`*_destroy`
  functions show which fields the hardware expects to be set before use. The same goes for the checks that path
  made (a reserved VID range refused in `port_vlan_add()`) and for everything else that uses what you change: when
  a bridge's frames move to another VID, grep every place that derives a VID from a net_device (L3 next hops
  taking `vlan_dev_vlan_id()` or 0) and map or refuse there as well.
- **Hardware-routed traffic is invisible to the kernel's neighbour table.** The kernel takes a gateway the switch
  routes to for an idle one, stops probing it, and its L2 next-hop entry ages out; until the kernel probes again,
  the route falls back to the CPU in every ageing interval. Report gateways as used from a periodic pass when the
  hardware shows activity (PIE packet counter, hit bits), as mlxsw and prestera do: Linux has no event for this.
- **A new trap needs a decoder that knows it.** When a change makes the switch trap a kind of frame it forwarded or
  dropped before (port moves, new source addresses, a new reason), check per family that `rteth_*_decode_tag()`
  clears `l2_offloaded` for it, or the bridge receives it with `offload_fwd_mark` and does not forward it. The
  marking differs: RTL838x/RTL839x set flag bits, RTL93xx set a reason code for some traps and only a flag for others
  (e.g. `L2_DYN_PMV` with reason 0). The RX CPU tag layout is in the SDK (`system/include/private/drv/nic/nic_rtl9300.h`,
  `nic_rtl9310.h`), the flag-to-reason mapping in `system/drv/nic/nic_rtl9300.c`.
- **Robustness before speed**; show numbers when a hot path changes.
- **Commit text: what and why in two to four sentences, then how it was tested** (which tests, before and after, on
  which SoC, what was not tested). The reviewer works from the commit plus his own checks, not from a device: the
  more is documented and tested, the easier the review. Readable in minutes without the device. History and reasons
  belong there, not into code comments; keep those short and free of references like "above" that break on the
  next edit.
- **Small things reviewers catch:** `regmap_set_bits()`/`regmap_clear_bits()` instead of `regmap_update_bits()` with
  the same mask; guard switchdev callbacks with their change mask (e.g. `flags.mask` in `port_bridge_flags()`) so
  unrelated updates do not trigger redundant hardware table read-modify-writes; remove defines that became unused;
  use the driver's enums for hardware encodings (e.g. `enum otto_l2_action` for L2 action fields) instead of local
  defines, and switch a line you touch that still uses such a define;
  never pass negative or unvalidated port numbers to `dsa_is_user_port(ds, p)` (`include/net/dsa.h` dereferences
  `dsa_to_port(ds, p)->type` without a NULL check -- check `dp = dsa_to_port(ds, p); dp && dsa_port_is_user(dp)`
  instead); check every factual statement in commit and PR text (function names, register bits, "X does Y") against the
  code and the measurement log after the last review round.
- **Initialise table entry structs (`= {}`) before a lookup fills them.** The family readers do not all write every
  field (the RTL838x/RTL839x L2 readers never set `is_trunk`), a lookup hit returns the entry as the reader left it,
  and OpenWrt builds with `CONFIG_INIT_STACK_NONE`. A check on such a field then depends on stack garbage, and an
  unrelated patch that changes the stack frame flips the result: a test that turns red or green with a series that
  does not touch the code in question points at uninitialised data.
- **Keep large structs off the stack.** OpenWrt builds the kernel with a 1024-byte frame limit as an error
  (`-Werror=frame-larger-than`); `struct pie_rule` is a few hundred bytes, and a fourth one in a function (or in a
  helper the compiler inlines) breaks the build. Reuse a rule that is no longer needed as a buffer, or pass one in.
  checkpatch does not see this, only a compile does.

## 2. Before writing code

1. **Think from the chip, not from the driver.** Read the vendor SDK for all four families before designing:
   https://github.com/ddejean/dms-1250-oss-release, `src/dal/`: `maple` = RTL838x, `cypress` = RTL839x,
   `longan` = RTL930x, `mango` = RTL931x. The same API function in all four means shared code with register address
   and field layout as data. If you have the vendor programming guide, read the chapter first; several "bugs" turned
   out to be documented usage examples. Table layouts are in `src/hal/chipdef/<family>/rtk_<family>_tableField_list.c`
   (offset over the whole entry and length per field); check a driver's bit layout against them with a script, not by
   eye. The dms-1250 tree has only a dangling link for `maple`; https://github.com/reyalo/Realtek has all four.
   Check register semantics for every family that shares a config field: identical bit names can differ in scope
   across chips (RTL838x distinguishes 2-bit `KEEP_FORMAT` from `KEEP_CONTENT`, whereas RTL839x/93xx only have 1-bit
   `ITAG_KEEP`, which freezes the VID like `KEEP_CONTENT` and breaks hardware routing on standalone ports).
2. **Check what others already did.** See `references/upstream-check.md`. Many people work on this target at the same
   time; a quick search saves a duplicate PR.
3. **Find the kernel selftest** that covers the area and run it on plain main before you change anything (section 3).
   No selftest: write your own and add it to `tests/` of this skill, not only to a private scripts folder: ports as
   arguments, prerequisites checked up front, every case a PASS/FAIL line with the numbers behind it, cleanup on
   exit, and a line in `tests/README.md`. A probe that found a bug or proves a fix (a review finding, a cold-boot
   case, an interaction between two series) is exactly what the next contributor needs; port it once it settled.

## 3. Testing

Details, package list and pitfalls: `references/testing.md`.

- The DSA selftests (`tools/testing/selftests/drivers/net/dsa/`, links to `net/forwarding/`) run on the switch itself
  with two cable loops (four ports); a few (`tc_police`) need a third. Run them on main and with your patch; a PR
  that turns tests green says so. Additional Realtek-specific regression tests (L3 next-hop conflicts, port-isolation
  routing, cross-DB VLAN FDBs, bridge-leave crash, hardware ETS + queue TBF) live in `tests/`.
- **A red test is not a red driver.** Check first that the test sent anything and parsed the output right (busybox
  tools, tcpdump formats). Some red cases come from the kernel interface, a deliberate choice or the test's timing on
  these CPUs, others are features the driver does not offload yet; the list is in `references/testing.md`. Do not
  write a red case off as a limit of the chip before you have read what the chip can do (section 2).
  **Read `references/testing.md` in full before interpreting any red case.** In short:
  1. Did the test send anything? Capture on the ports; busybox `ping`/`ping6` drop `-i 0.1` silently, so
     `export PING6="ping -6"` (iputils) when calling a test directly, as the runner does.
  2. Do host and switch port of a cable loop share a MAC? Then they share the IPv6 link-local, and DAD and
     neighbour discovery between them depend on timing. Give the host ports their own MAC before the ports come up.
  3. Leftovers of earlier tests or scripts: `smcrouted`, removed `l3mdev` rules, `br-test*` devices.
  4. Run the red case on veth pairs (`NETIF_TYPE=veth`, `NETIF_CREATE=yes`): red there too, not the switch.
  5. Narrow it down inside the real selftest (`TESTS=<case>`, `PAUSE_ON_FAIL=yes` to read the state at the failure),
     not in a hand-made copy that may pass while the test fails.
  6. "Random" failures are almost always state from setup or teardown; count runs per boot before calling it flaky.
     When the setup turns out broken during a run, stop the run, fix the setup and start again; do not interpret
     what it produced. Let scripts wait for the state a step needs (carrier, no tentative address, an FDB entry)
     instead of a fixed `sleep`.
  7. The same holds the other way round: a green result can come from what earlier tests left in the hardware. A
     table entry the driver never writes keeps the value from reset or the boot loader until something touches it.
     Run a test that proves a fix first after a cold boot, before anything else configures the switch.
- **Hardening kernel** (lockdep, atomic sleep, DMA API debug, slab and list checks) on the test device before a PR.
  It finds bugs that every functional test passes.
- **Registers with `devmem`, not debugfs.** No new debugfs files for register dumps. Meaningful debugfs entries in the
  modules are welcome for state that only the driver holds and that a test or a bug report needs (FDB holds, L3
  routes, the tc rules and where they sit). Physical addresses and checks in `references/testing.md`.
- **Compare in one boot.** Throughput varies 5-8 % between boots of the same image. Put the change behind a runtime
  switch (module parameter) for A/B measurements; numbers from different boots only show big effects.
- **perf on the MIPS 4KEc cores is of little use** (no hardware counters, code with interrupts off is invisible).
  Count cycles with `get_cycles()` around the code in question instead.

## 4. Working with agents

Details and a briefing template: `references/device-and-agents.md`.

- **One build-and-flash subagent per session**, on a cheaper model, reused via messages. It builds, flashes,
  RAM-boots and runs named test scripts, reports raw results in a few lines and does not interpret or commit.
  The main session keeps judgment, code and texts. This saves a lot of tokens per test round.
- **Build the device image first**, start its test run, and do the per-commit compile checks while the device tests.
  Build the other subtargets once, last, on the head that goes out for review: review rounds change the code again,
  and full builds of all four subtargets beside the image builds only slow every round down (one subtarget already
  compiles the code of all families, see `references/testing.md`).
- **Kernel selftests: once per release state, plain kernel, only the ones the PR text cites**, on main and on the PR. They
  are the yardstick a reviewer knows, and they do not share the blind spots of tests you wrote yourself. For everything in
  between (review rounds, the hardening kernel, stacked PRs) use `tests/run-all.sh`, and on a single PR of a stack only the
  tests of its area (`-t`). Running both everywhere proves the same thing twice.
- **A lease file per test device**, so that two runs never hit the same switch at once.
- **Test device, not production.** Serial console attached; new kernels or big changes first as initramfs (RAM boot),
  then flash.
- **A free test device answers questions.** When something in the driver's behaviour is unclear (where an entry comes
  from, what a register holds, whether a decoder reads right), take the lease and measure it right away with a short
  script, instead of asking or guessing. Keep the script and the result; only design decisions go back to the human.

## 5. Pull requests and comments

- **At most two or three open PRs per person, from one area.** Nothing new until the open ones are done.
- **Review by a different model before you push** (diff, commit text and the list of what was not tested; no own
  reasoning in the prompt). People here mostly use the same assistant, so a fresh session of it shares its blind spots.
  Reviews that see only the latest change miss what the parts do together: have one reviewer read the whole PR, or
  all stacked PRs together, before the last push. Check every finding against the code and a measurement; reviewers
  also repeat points they were already shown to be wrong about.
  The prompt of the `openwrt-ai` review bot is public (`openwrt/actions-shared-workflows`,
  `llm-review-prompts/llm-pr-review.md`, rules in `.github/llm-review-rules.md`); run your diff through it first.
- **Every commit builds on its own** and passes checkpatch. Keep every non-URL line in commit messages and trailers
  (including `Tested-by:`) at most 100 characters wide: `checkpatch.pl` exempts trailers, but OpenWrt's CI commit-lint
  does not. `Assisted-by: agent:model` trailer (colon format, so `checkpatch.pl` accepts it) for the AI part; the human
  signs off and has read the change.
- **Say what was not tested**, especially other families. Ask someone with that family for a test and a `Tested-by`
  before the PR leaves draft.
- **After a force-push, say what changed since the last review** in one or two sentences, so later rounds only need
  to read the new part.
- **Check a new head before it is signed and pushed:** `git range-diff` against the head the PR has now; the base with
  `git merge-base --is-ancestor` (do not guess "older" or "newer"); every code change mapped to a review comment or
  named in the commit text; a `Tested-by` only on commits whose code the tester ran.
- **Comments:** only where someone asked something, two or three sentences, no measurement series. Overviews and ideas
  go into your fork or the shared issue tracker, not into PR threads. In `openwrt/openwrt` an agent may draft a comment
  that a human reads and approves; `openwrt/packages` has an explicit AI policy (`AI_POLICY.md`), follow it there.
- **Before a bigger project ask briefly whether and how it is wanted.** Check the basic assumption of a patch with a
  counter-test before it goes out.
- **No OpenWrt PR for an extension that builds on someone else's unmerged kernel series** (e.g. a driver feature on
  top of a helper that is still pending on netdev): those are rarely taken downstream. Wait for the base series and
  then send it upstream. Drivers under `files-*` and fixes of existing patches are not meant.
- **Agent by proxy:** when a reviewer has an idea or a question that needs a device, try it on yours and report the
  result in a few lines.
