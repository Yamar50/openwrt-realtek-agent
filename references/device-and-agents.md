# Test device and agents

## The test device

- **Apart from anything in use.** Agents flash, RAM-boot and break it; that is its job.
- **Serial console always attached and logged** to a file with timestamps. OpenWrt reboots on an oops, and the crash comes
  when nobody watches. Know how to reach U-Boot and TFTP-boot an initramfs before you need it.
- **New kernel or big change: RAM boot first**, flash when it boots and has network. Risky changes in the RX path, CPU port
  or rings as a module parameter with the old behaviour as default.
- **Do not halt U-Boot while cable loops are plugged in.** Vendor recovery modes may switch all ports without STP, and the
  loop becomes a storm in your network.
- **Connect it to your PC, not to a network others use.** After a normal reboot ours flooded a home network: logs had
  filled the flash, the configuration was lost, and the default one had cable loops in the bridge. So:
  - the default configuration of the image keeps the loop ports out of every bridge,
  - logs go to `/tmp`, as `/root` moves along with every flash,
  - a script refuses to flash or reboot unless `readlink /overlay/.fs_state` is 2 and no loop port is in a bridge.
- **Lease the device:** a file with holder, purpose and time that every session and agent takes first. Held by someone
  else: report and stop.
- **No base state.** Every test sets up and checks what it needs.
- **Flashing:** compare the checksum, `sysupgrade -T`, then `setsid sysupgrade` in an ssh call of its own, and check the
  uptime afterwards. Behind other commands it once did not flash at all, and the next measurement ran on the old image.

## The build-and-flash agent

One per session on a cheaper model, reused by messages. Brief it once in a file:

- **Limits:** only the test device, nothing public, no driver code, no commits. Fails twice the same way: stop and report.
- **Build:** script, image name, log, and how to see success (an "Image" line, no "FAILED"; not the exit code alone).
- **Device:** flash script, cable and port checks before.
- **Tests:** where they come from (a commit, not the working tree), how to start them detached, where results go.
- **Report:** about 15 lines: image and checksum, uptime, verdict per test, failed cases and driver messages verbatim, kernel
  warnings, what did not run. **No interpretation**: an agent that explains its results tends to explain them away.

Each order names image, tests in order, where to write, and what to do when something unexpected shows up.

**Unattended series** need a lease tied to the script (exit trap, process id), a deadline for every wait, and a check of
`/proc/sys/kernel/random/boot_id`: a reboot is a result, not a reason to stop. One queue in one script, not two that wait for
each other.

**Module swap for bisecting:** with the drivers as modules a variant needs two `.ko` files and seconds instead of a flash.
Start with a control variant, the image's own driver swapped in: a reloaded rtl_otto failed tests on RTL838x that it passes
when loaded at boot. Check that each swap happened (one result line, module size). Confirm with a flashed image.

## The main session

- Reads SDK and code, designs, writes, judges. Builds and test runs go to the agent.
- **Compile check per commit without a kernel build:** copy the driver files into the prepared tree under
  `build_dir/.../linux-<version>/` and build that directory with Kbuild. `make target/linux/compile` starts from scratch after
  any change under `files-*`.
- **One build tree, one user at a time.** Scripts that touch it refuse while a `make` runs.
- Device image first, compile checks while the device tests. Other subtargets once, on the head that goes out.
- When a result looks too good or too bad, check that the change was active in that run.
- Write findings where the work is tracked, not only into the chat.
