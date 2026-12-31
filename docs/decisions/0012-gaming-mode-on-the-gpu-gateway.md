# ADR-0012: Gaming mode lends the gateway's GPU to a locked-down games container

**Status:** Accepted · 2026-12-01

## Context
The owner wants to play console games (PS2, GameCube, Wii, DS, PSP and older)
streamed to a TV, now on the home network and later from another site. The
lab has one GPU, in the gateway, and that machine also routes the lab and runs
research jobs through Slurm. Requirements from the owner:
* start from a button in Grafana; stop from the controller, from Moonlight, or
  by itself when nobody plays;
* games on the NFS share, added through a web library (RomM);
* research paused, not killed, and never a running campaign stage;
* an attacker who takes over the TV or its streaming box must not reach the lab.

## Decision
**Gaming mode** is a switch on the gateway (`homelab-gaming`, root):
1. It refuses, and says why, while a research campaign stage runs on the
   gateway or a campaign job (`sw_*`) is on it: the campaign cancels jobs it
   finds suspended or requeued.
2. It drains the gateway in Slurm and suspends its running jobs. Jobs that
   measure time (`gpubench`) are requeued instead. Suspended jobs keep their
   memory (the cluster gives jobs no swap), and what they hold on the graphics
   card, so while too little of either is free the most recently started one is
   requeued: for the card's memory, only a job that holds some (2026-12-24).
   **Start, runs keep going** (2026-12-24) leaves the running jobs running
   instead, if a game fits beside them (below).
3. It starts the display (Xorg, on the host) and the games container.
4. It stops on any of: "Stop gaming" in the games menu, quitting the menu,
   Moonlight's Quit Game, the Stop button, or 15 minutes without a stream. It
   then resumes the jobs and undrains the gateway (only if it drained it).

Every job it touches is logged. A resumed training job can have one episode
cut short (its 120 s step timeout fires on waking); the switch counts the
warning that leaves in the job's log and marks the job "affected" or "clean".

**Runs that keep going** (2026-12-24, asked for by the owner; plain Start still
pauses). The gateway is drained as usual, so no new job starts, and jobs that
measure time are still requeued. The rest go on only if a game fits even after
every job has grown to what it asked Slurm for, in the machine's memory and on
the card (`gaming_memory_needed_mb`, `gaming_gpu_memory_needed_mb`). Slurm counts
graphics memory but does not enforce it, so a job that holds more than it asked
for, or asked for none, cannot be counted: then all are paused, as on a plain
Start, and the answer says why. While they run, the switch looks at the card
every minute and pauses them if less than `gaming_gpu_memory_floor_mb` is free.
**Pause runs now** does the same by hand, without ending the game.

**Where things run:**
* **Xorg** on the host, as root, only during gaming mode, never on the network.
* **The games container** holds everything a streaming device can reach:
  Sunshine (the stream), ES-DE (the games menu) and the emulators. It runs as
  uid 1500 with every capability dropped, no new privileges, a read-only root
  file system, only the GPU, `/dev/uinput`, `/dev/uhid`, the sound devices and
  Sunshine's own virtual controllers, and no Docker socket. `/dev/uhid` since
  2026-12-15 (owner, for Wii motion controls): Sunshine makes controllers with
  motion sensors (a Switch Pro or DualSense pad) through it, and the host's HID
  drivers (hid-nintendo, hid-playstation) then parse a device the container
  describes, more kernel code within its reach than `/dev/uinput` alone; accepted.
  The input devices those drivers make are given to the container by where they
  come from (under `/dev/uhid`), not by name; Bluetooth LE keyboards would come
  through there too, and the gateway has no Bluetooth. It sees `/dev/input` read-only, but
  a udev rule gives only Sunshine's controllers to its group; the gateway's own
  keyboard and mouse stay root's (2026-12-02). Its files are pinned by checksum
  or digest.
* **Docker on the gateway** may not touch the firewall or forwarding and makes
  no bridge (`iptables`, `ip6tables`, `ip-forward` off, `bridge: none`), so the
  container uses the host's network and ufw decides who reaches it: only the
  tailnet.
* **RomM** on node1, on the games share, published over HTTPS by the gateway.
  Since 2026-12-29 the owner's own Tailscale devices are signed in without a
  password (owner's request). RomM's own no-login mode only reads, so it could
  not take uploads. Instead a second web server inside RomM's container signs
  a visitor in when `tailscale serve` names the owner. A tagged device has no
  name there, the lab's own machines are refused, and only the gateway's root
  may connect to RomM from the gateway, so the games container cannot pretend
  (`homelab_guard`). The two machines talk over the lab's WireGuard network
  (ADR-0013): the first version trusted the gateway's address on the shared
  house wire, which any device there can claim (review, the same day). Everyone
  else still gets RomM's login page.
* **The Start/Stop buttons** are a small service on the gateway: its own
  unprivileged user, sandboxed by systemd, localhost only, published over
  HTTPS. It takes a token and only Grafana's two addresses as origins, and its
  one power is writing one of four words ("on", "keep", "pause", "off") into a
  folder the switch reads.
* **The games container** asks to stop through a folder of its own, with its own
  watcher. Only "off" counts there, and flooding it cannot stop the buttons'
  watcher (2026-12-21; until then the two shared one, and an "on" from the
  container was obeyed).

**A compromised TV or streaming box:**
* It may join the tailnet only under a tag whose access rule allows Sunshine's
  ports on the gateway and nothing else ([gaming runbook](../runbooks/gaming.md#a-tv-box-on-the-tailnet)).
  Without that rule it could reach every lab port through the subnet route,
  and the lab would see it as the gateway, including the NFS exports.
* It cannot pair new devices (the PIN is typed on the gateway itself), cannot
  start gaming mode, and cannot use the kernel's SysRq keys through the
  stream's keyboard (`kernel.sysrq=0`). The container stops before the display,
  so its keyboard is gone before the text console returns.

## Rationale
* One GPU, so by default it is lent and given back, not shared: games and
  research at once slow both. Sharing it became possible when the gateway got
  40 GB of memory and jobs began to state their graphics memory (2026-12-24). It
  stays a choice at each start until a real game beside real runs is measured:
  the card cannot give a game priority, so it may stutter.
* Suspending loses nothing in the common case and its rare effect is recorded;
  the owner chose it over requeueing everything (2026-12-01).
* The process a streaming device talks to (Sunshine) is the one most likely to
  carry a bug, so it is the one with no privileges. The test container first
  ran privileged; that was the version rejected.
* The switch, the request files and the button service are each small enough
  to read in a few minutes.

## Rejected
* **A privileged container, or Xorg inside the container:** root on the router
  for anything that breaks Sunshine.
* **Wolf (Games on Whales):** container-native, but it starts games through the
  Docker socket, which is root on the host.
* **Sunshine always listening, started from the TV:** more exposure on the
  router for one less button press.
* **A second machine with its own GPU:** the clean answer if gaming becomes
  frequent; not bought.
* **Requeueing every job:** exact results, but every session would throw away
  up to three seeds of progress.

## Consequences
* A research run paused by gaming may not repeat a same-seed run exactly; the
  log names it.
* Docker now runs on the gateway, without network management.
* Moonlight pairs with RSA-2048 certificates, which [ADR-0011](0011-no-rsa-in-what-the-lab-trusts.md)
  otherwise keeps out; accepted because the stream travels inside Tailscale.
* The buttons' token is in the deployed dashboard file on node1, readable by
  its owner and Grafana only.
* Dolphin is compiled from its makers' source in the image build, because
  Ubuntu 26.04's package is broken (2026-12-02). It is pinned by commit, not by
  a published checksum; the compilers stay in a build stage, out of the image;
  the first build takes about a quarter of an hour on the gateway.
* Wii and GameCube games are copied to the gateway's SSD at their first launch
  and played from there (2026-12-02): the games share is a laptop hard disk
  that research also writes to, and games loaded slowly and hitched. The
  copies sit in a fixed-size file system (30 GB) with nothing runnable on it,
  so the container cannot fill the router's disk through it; saves stay on
  the share. Sunshine's folder became a fixed-size file system too (64 MB,
  2026-12-02), moved once with gaming mode off.
* The PS2, GameCube, Wii, DS and PSP emulators still need their "back to the
  menu" controller combination set and tested with a controller.
