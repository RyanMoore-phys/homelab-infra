# Gaming mode

The gateway's GPU, lent to a games container and given back to Slurm
afterwards. Why it is built this way: [ADR-0012](../decisions/0012-gaming-mode-on-the-gpu-gateway.md).

## Play

1. Open Grafana's **Gaming** dashboard and press **Start gaming**. Either
   address works: the HTTPS one (`https://<gateway>.<tailnet>.ts.net:8443`) or
   the monitoring host's own (`http://<monitoring host>:3000`). It is one
   Grafana. Start answers within a minute; if it refuses, it says why (a
   research campaign stage or campaign job is running on the gateway).
   **Start, runs keep going** does the same without pausing the running research
   jobs, if they and a game fit in memory together; if not, it pauses them and
   says why. Both are slower meanwhile. **Pause runs now** pauses them later,
   for instance when the game stutters; the game goes on.
2. In Moonlight: **the gateway**, then **Games**. The games menu (ES-DE) opens.
3. Stop with any of:
   * **Stop gaming** in the games menu (under "Settings and help");
   * **Quit ES-DE** in the games menu's settings;
   * **Quit Game** on Games in Moonlight;
   * **Stop gaming** on the dashboard;
   * nothing: it stops by itself 15 minutes after the last stream ends.

Stopping resumes the paused research jobs. "PC offline" in Moonlight afterwards
is expected: Sunshine runs only while gaming mode is on.

**Controllers work straight away (2026-12-15).** Every controller, from any
streaming device, reaches the games as one virtual Switch Pro pad (Sunshine's
`gamepad = switch`; it has motion sensors, made through `/dev/uhid`), and every
emulator comes mapped for it (installed once per version of the mappings at a
start of gaming mode; the owner's own files from before are kept beside them as
`*.bak-homelab-controls`). By a Switch controller's labels:

| Games | Mapping |
|---|---|
| Wii (Dolphin) | the right Joy-Con is the Wii Remote: A, ZR = B, X = 1, Y (or B) = 2, +, −, Home, its stick points (stick click recentres), R shakes, the pad's motion is the Wii Remote's. The left Joy-Con is the Nunchuk: its stick, L = C, ZL = Z, stick click shakes |
| GameCube (Dolphin) | A, B, X, Y as labelled; R = Z; ZL and ZR = L and R; sticks = control stick and C stick; ports 1-4 = controllers 1-4 |
| PS2 (PCSX2) | by position (B = Cross, A = Circle, Y = Square, X = Triangle); the keyboard still works |
| DS (melonDS) | as labelled, L and R; the D-pad also on the left stick |
| NES to PS1 (RetroArch) | as labelled; ZL and ZR = L2 and R2; the left stick also works the D-pad where the game's pad has no stick |
| N64 (Mupen64Plus) | A, B; ZL = Z; L, R; right stick = C buttons |

The onn box joins two Joy-Cons into one controller (left stick left, right stick
right). Its left Joy-Con's arrow buttons have not come through (2026-12-15); in
RetroArch and melonDS the left stick also works the D-pad. **Motion:** the pad's
motion sensors are mapped to the Wii Remote, but no motion has arrived yet:
Sunshine logs that Moonlight on the onn reports no active motion sensors for the
controller. Check Moonlight's settings there for a motion or sensor option, and
its version. The directions of the motion axes follow Linux's convention for
this pad and may need flipping once motion arrives.

How controllers reach the games, the pad's layout, each emulator's mapping and
how to measure it again: [controllers](../gaming-controllers.md). Motion with
Joy-Cons needs a different TV box:
[ADR-0015](../decisions/0015-a-raspberry-pi-zero-2-w-as-the-tv-box.md),
[runbook](tv-pi-zero.md).

**Changing a mapping, or a keyboard or mouse:** the games menu's **Settings and
help** has a **Controls** entry for each emulator (Wii and GameCube: Dolphin;
NES, SNES, Game Boy, GBA, PS1, Genesis: RetroArch; PS2: PCSX2; DS: melonDS;
PSP: PPSSPP). Each opens that emulator's own settings without a game; map the
buttons once, close it, and every game on that emulator uses them. They are
kept on the games share (and in its backups). The menu's own input settings
only move around the menu.

Controls are on screen under **How to play and how to stop**. In the menu, A
chooses and B goes back. To leave the stream but keep the game running, hold
Menu + View + LB + RB on a controller, or Ctrl+Option+Shift+Q (Mac) or
Ctrl+Alt+Shift+Q (PC). From a game back to the menu: hold − and + (View + Menu)
together for 2 seconds, in any game, even one that hangs (`homelab-back-to-menu` in
the container closes it: politely, then by force after 4 seconds; not while LB or
RB is held, which is the leave-the-stream combination). It stops the game at once,
so save first. Choosing the Wii Menu inside a Wii game also comes back: no Wii Menu
is installed, and Dolphin closes on that warning (`AbortOnPanicAlert`) instead of
hanging behind a dialog nobody can click, which was a black screen (2026-12-15). On
a keyboard, Wii and GameCube also stop with Esc. Dolphin asks nothing first: when it asked and
the answer was "No", the game resumed but Dolphin wrongly believed its window
had lost focus and ignored every control until the game was closed (measured
2026-12-02). Its Background Input is on as well, so a lost focus can never
freeze the controls; while a game runs, nothing else takes input.

## Add games

RomM, the library: `https://<gateway>.<tailnet>.ts.net:8445`.
* **No password on the owner's devices** (2026-12-29): a device signed in to
  Tailscale as the owner is signed in by itself, as RomM's `homelab` account.
  Everything else gets RomM's login page: tagged devices (a TV box), other
  people, and the lab's machines. If the login page appears on your own device,
  check that Tailscale is on, then reload. How it works: `roles/romm/templates/signin.conf.j2`;
  who: `romm_signin_users` in the private inventory.
* A device that is not signed in by itself needs an account with a password:
  make one, or change a forgotten password, under **Administration** on your own
  device. On a new install RomM no longer asks for a first account, because the
  `homelab` one already exists.
* Upload a game under its console. RomM and the games menu share the same
  folders (`/srv/games/library/roms/<console>/`, ES-DE's names).
* A BIOS dumped from your own console goes under the console's **Firmware**
  (`library/bios/<console>/`). PS2 needs one.
* Cover art: optional keys for RomM's metadata providers go in
  `/srv/romm/providers.env` on node1, by hand, never in this repository; then
  `cd /srv/romm && sudo docker compose up -d`.

The games share is backed up every night except the ROMs, ES-DE's downloaded
box art and the emulators' caches, which can all come back.

## Pair a new device

Pairing needs a PIN typed on the gateway itself, so a device on the tailnet
cannot pair on its own.
1. Gaming mode on (Start).
2. In Moonlight on the new device: add the gateway (its tailnet name); it shows
   a PIN.
3. On a laptop: `ssh -L 47990:localhost:47990 <admin>@<gateway>`, open
   `https://localhost:47990`, sign in as `gamer` with the password from
   `sudo cat /var/lib/homelab-gaming/sunshine-creds/password` on the gateway,
   and enter the PIN under **PIN**.

To unpair a device (lost, sold, or suspected compromised): the same page,
**Clients**, remove it.

## A TV box on the tailnet

The same steps hold for the Raspberry Pi planned to replace the onn
([runbook](tv-pi-zero.md)).

A TV or streaming box is treated as compromised from the day it arrives:
cheap Android sticks have shipped with malware installed at the factory (the
FBI's BADBOX 2.0 warning, 2025). It may reach Sunshine on the gateway and
nothing else. Without the rule below it would reach every lab port through the
subnet route, and the lab would see its traffic as the gateway's, NFS exports
included. In this order:

1. **Device approval on** (admin console, **Settings**, **Device management**,
   *Manually approve new devices*). A new device then reaches nothing until it
   is approved, so the box is tagged before it can reach anything.
2. **The access rule** (admin console, **Access controls**, the JSON editor).
   The box's lines below are added; every existing rule and section stays as
   it is. Existing tags get no new lines: that would widen their access. One
   exception: a rule whose `src` is `"*"` (everyone, tagged devices included,
   as in Tailscale's starting policy) would let the box reach everything;
   change that `"*"` to `"autogroup:member"` (your own devices, as before), and
   give any tag that relied on it a rule of its own. `hosts` holds the
   gateway's tailnet address and `tests` names lab addresses; both stay in
   the admin console, not in this repository. Saving runs the tests: the file
   is refused if one fails.
3. **An auth key that tags the box** (**Settings**, **Keys**, *Generate auth
   key*): not reusable, expiring in 1 day, not ephemeral, not pre-approved,
   tag `tag:gaming-client`.
4. **The box:** in the TV's HDMI input with its own power supply, never plugged
   into a lab machine; on the router's guest Wi-Fi if it has one (5 GHz). It
   needs Android 8.0 or later (Tailscale's minimum). Tailscale and Moonlight
   come from its Play Store, or without one, `adb install` from a laptop with
   the APKs from Tailscale's package page and Moonlight's GitHub releases only;
   network debugging off again afterwards.
5. **Join:** in Tailscale on the box, log in with the auth key if the app offers
   it. If it only offers a code, log in that way, then at once **Machines**, the
   box, **Edit ACL tags**: `tag:gaming-client`. Only then **Approve** it.
6. **Check** on the gateway: `tailscale status` lists the box as
   `tag:gaming-client`, and `tailscale ping <box>` says "direct". "via DERP" is
   a relay (more delay): a guest network can block the direct path; choose
   between the delay and the main network (the rule still holds the box).
7. **Pair** it (above), adding the gateway in Moonlight by its tailnet address.

```jsonc
// Added to the existing policy file; "..." stands for what is already there.
"tagOwners": {
  // ...
  "tag:gaming-client": ["autogroup:admin"],
},
"hosts": {
  "gaming-gateway": "<the gateway's tailnet IPv4 address>",
},
"acls": [
  // ...
  // A TV box: Sunshine on the gateway, nothing else.
  {"action": "accept", "src": ["tag:gaming-client"], "proto": "tcp", "dst": ["gaming-gateway:47984,47989,48010"]},
  {"action": "accept", "src": ["tag:gaming-client"], "proto": "udp", "dst": ["gaming-gateway:47998-48000,48010"]},
],
// Checked by Tailscale when you save: the file is refused if these fail.
"tests": [
  {
    "src": "tag:gaming-client",
    "proto": "tcp",
    "accept": ["gaming-gateway:47989"],
    "deny": ["gaming-gateway:22", "gaming-gateway:8443", "gaming-gateway:8445",
             "gaming-gateway:8446", "gaming-gateway:47990",
             "<the gateway's lab address>:22", "<the NFS server's lab address>:2049"],
  },
  {"src": "tag:gaming-client", "proto": "udp", "accept": ["gaming-gateway:47998"]},
],
```

If the box is compromised it can still talk to Sunshine while gaming mode is
on (an unprivileged container, where the games are read-only and the saves are
writable and backed up nightly) and reach other devices on its home network.
To remove it: **Machines**, the box, **Remove**, and unpair it in Sunshine.

Before moving the lab to another site: wire the gateway's internet connection
(streaming over Wi-Fi adds jitter) and run `tailscale netcheck` there.

## Add a console or an emulator

* **A console's folder:** add its ES-DE name to `games_share_systems`
  (`roles/games_share/defaults/main.yml`) and deploy the NFS server.
* **An emulator from Ubuntu:** add the package to `gaming_apt_emulators`
  (`roles/gaming/defaults/main.yml`).
* **An emulator from its maker** (AppImage): add it to `gaming_downloads` with
  its URL and SHA-256 (from the release page; recorded at first download if
  none is published), and unpack it in `roles/gaming/templates/image/Dockerfile.j2`.
* **Which emulator a console uses**, when ES-DE's default is not installed:
  `gaming_esde_emulators`, with the label from ES-DE's systems list.
* **ES-DE finds an emulator by its own names**, not by the package's: it looks
  for `dolphin-emu` (a small launcher in the image starts the Dolphin built
  below) and for `m64p` for N64 (a small launcher starts Ubuntu's `mupen64plus`,
  in `/usr/games`, which is on the image's search path). Check the names in ES-DE's
  `resources/systems/linux/es_find_rules.xml` before adding an emulator, and add
  its command to the build's check in `Dockerfile.j2`: the build stops if any
  emulator the menu uses is missing (found 2026-12-02: a Wii game reported
  Dolphin "not found").
* **Dolphin (Wii, GameCube) is built from its makers' source** in the image
  build, at the commit in `gaming_dolphin_commit` (`roles/gaming/defaults/main.yml`).
  Ubuntu 26.04's own package is linked at fixed addresses, so Qt finds none of
  its signals: no button works and games stall at "Starting" (found
  2026-12-02). The build stops if that fault comes back. The first build takes
  about a quarter of an hour on 3 cores (`gaming_dolphin_build_jobs`); later
  builds reuse Docker's cache. To upgrade: the new release's tag and full
  commit from Dolphin's tags page on GitHub, in `gaming_dolphin_release` and
  `gaming_dolphin_commit`.

Then `make check LIMIT=<gateway>` and `make apply LIMIT=<gateway>`: a changed
image file rebuilds the image (a few minutes). Gaming mode picks it up at the
next start.

## Lower latency

Measured 2026-12-02 with both ends on Wi-Fi: the gateway encoded a frame in
about 1 ms, but pings from the laptop to the gateway ranged from 4 to 176 ms.
The lag was the two Wi-Fi links, not the gateway. A cable at both ends is the
real fix. Until then, each of these helped and each is undone in one step:

| Change | Where | Undo |
|---|---|---|
| Wi-Fi power saving off on the gateway's upstream link (worst spike to the home router 58 ms, then 40-50 ms) | `sudo iw dev <wan_if> set power_save off`; live only, on purpose, until the link is wired | a reboot, or `... set power_save on` |
| RetroArch run-ahead (1 frame), hard GPU sync, two swap images, automatic frame delay, 32 ms audio buffer | `~/.config/retroarch/retroarch.cfg` in the games share's home; also in the image's seed for a fresh home | the copy saved beside it (`retroarch.cfg.bak-20261202`) |
| V-Sync off, 10 Mbps | Moonlight's settings on the playing device | Moonlight's settings |
| AWDL off on a Mac (AirDrop and Handoff's radio hops channels: spikes up to 95 ms to the home router) | `sudo ifconfig awdl0 down` | `sudo ifconfig awdl0 up`, or a restart |

Moonlight's statistics (Ctrl+Option+Shift+S) show network latency and frames
dropped for jitter: compare them before and after a change.

## Loading times and stutter

Measured 2026-12-02 with Wii games, stuttering on the gateway's own monitor as
well as on the stream: the games share is a laptop hard disk that research also
writes to. Read from the gateway it gave 45 MB/s, and one read in ten took over
33 ms (the worst 285 ms, against 17 ms per frame), so games loaded slowly and
hitched whenever they read the disc during play. The gateway itself was idle:
no research job ran, and nothing limits the games' CPU or GPU.

* **Game copies on the gateway's SSD.** The first time a Wii or GameCube game
  is launched, it is copied to the gateway (a "First play of ..." progress
  window says so) and it is played from the copy after that. The copies live
  in a file system of their own, `gaming_copies_gb` in size (30 GB; the file
  `/var/lib/homelab-gaming/copies.img`), so they can never fill the gateway's
  disk, and nothing on it can be run. When it is full, the least recently
  played copy goes. A game larger than the space, or any failure, plays from
  the share as before. Saves and settings are not copied: they stay on the
  share. Another emulator's launcher can use it the same way, by passing the
  game through `homelab-game-copy` (as `roles/gaming/files/image/dolphin-emu` does).
* **Saves stay on the share, which answers the gateway's writes at once**
  (`async` on the gateway's line of the `games` export). With `sync`, each
  small save write waited for the busy hard disk (45 ms each): Brawl's first
  save, a 14.6 MB collection file written a few KB at a time, took 19 minutes
  and the game looked frozen (2026-12-02). With `async`, such a write takes
  0.4 ms. Brawl's first save is slow in Dolphin anyway (about two minutes);
  leave the game running until it ends.
  The cost: a crash of the share's server can lose the last seconds of saves.
* **Dolphin compiles shaders in the background:** its Graphics window,
  General: Shader Compilation **Hybrid Ubershaders** and **Compile Shaders
  Before Starting** (set 2026-12-02; a fresh home gets them from the image).
  Without them a game stutters the first time each effect appears.

Measured after the change (2026-12-02): Brawl (7.1 GB) took 157 s to copy
(43 MB/s, the share busy). The first boot after the shader setting spent 20 s
compiling shaders, once. With them cached, Brawl showed its first frame 12.7 s
after launch from the copy, and from the share too while the share's disk was
quiet: the copy pays off when research keeps that disk busy. Dolphin's own
files (settings, saves, shader caches) stay on the share, so a start can still
wait on that disk (one cold start took 27 s before Dolphin's window appeared).

Empty the copies (gaming mode off): `sudo find /var/lib/homelab-gaming/copies/games -mindepth 1 -delete`.
Remove them for good: `gaming_copies_gb: 0` and apply, which unmounts the file
system and deletes its file. To change the size, do that first, then apply
again with the new size.

## When something goes wrong

| What you see | Why, and what to do |
|---|---|
| "Not started: a research campaign stage is running" | As designed: wait for the stage to finish, or stop the campaign yourself |
| "The gaming switch on main did not answer" | The page's address is not one the buttons accept: open Grafana by one of the two addresses above |
| Moonlight: "PC offline" | Gaming mode is off (it stopped, or was never started): press Start |
| The stream stutters | `tailscale ping <gateway>` from the device: "via DERP" means a relay; check the device's network |
| A controller (or a TV remote) through Moonlight does nothing; the keyboard works | Games read controllers themselves: Sunshine's virtual controller must be the device group's (`ls -l /dev/input/` on the gateway: `gamingdev` on "Sunshine (libvirtualhid)" devices, via `/etc/udev/rules.d/61-homelab-gaming-controllers.rules`), and the container must see `/dev/input`. Sunshine's log saying "ControllerNumber [0] not allocated" means Moonlight sent no controller it kept. A TV remote: in Moonlight on the box, **Gamepad Settings**, untick **Automatic gamepad presence detection** (Moonlight counts a remote as no controller; with it off, the remote and every controller paired to the box are player 1) |
| The picture is black on a cheap streaming stick, the stream connected | Its HEVC decoder fails: Moonlight's settings, video codec H.264 (found 2026-12-02) |
| Moonlight: error 503, "Failed to initialize video capture/encoding" | The display had no screen to capture. It always has one now: a fixed 1920x1080 60 Hz monitor on the first HDMI port (`gaming_display_port`), plugged in or not; a real monitor goes on that port. If it comes back: `/var/log/homelab-gaming-Xorg.log` should say "Virtual screen size determined to be 1920 x 1080" |
| "First play of ..." and a progress bar before a Wii or GameCube game | It is being copied to the gateway's SSD, once ([loading times](#loading-times-and-stutter)); later launches start at once |
| The game also stutters on the gateway's own monitor | Not the stream: see [loading times and stutter](#loading-times-and-stutter) |
| The game stutters after "Start, runs keep going" | The runs and the game share the card, which cannot give the game priority: press **Pause runs now** |
| "Start, runs keep going" paused the runs after all | The answer and the dashboard say why. "Uses more graphics memory than it asked Slurm for": that job's `--gres=vram:N` is missing or too low, so its use cannot be counted. "The graphics card was almost full": it was paused while you played, before either ran out (`gaming_gpu_memory_floor_mb`) |
| A research job is marked "affected" | One episode was cut short when it resumed; that seed may not repeat a same-seed run exactly. The log names it |
| A research job started over after gaming | It was requeued, because memory or graphics memory was short with every job paused; the log says which ("too little graphics memory") and how much was free. The games ask for `gaming_memory_needed_mb` and `gaming_gpu_memory_needed_mb` (streaming takes about 0.5 GB of the card); the newest job goes first |
| Stop gaming or Quit Game takes up to a minute instead of a few seconds | The container's watcher has stopped, which takes a flood of odd requests: `systemctl status homelab-gaming-container-request.path` on the gateway, and look for "ignored a request from the games container" in the switch's log. The next start of gaming mode turns it on again; treat it as a sign that something in the container misbehaves |
| The phone says "jobs still suspended after gaming ended" | The switch could not resume them; it retries every minute. By hand: `sudo homelab-gaming status`, then `sudo scontrol resume <job>` with the number exactly as shown: `675_3` is one task, `675` alone is its whole array |
| "Refused: jobs from the last session are still paused" | Gaming mode does not start until they are resumed, because starting clears the list of paused jobs. The row above says how to resume them by hand; within a minute the switch sees it and Start works |

The dashboard is applied by itself with `--tags dashboards` on the monitoring
host, the switch and the buttons with `--tags gaming` on the gateway.

Stop everything by hand: `sudo homelab-gaming off`. State: `sudo homelab-gaming
status`. Logs on the gateway: `/var/log/homelab-gaming.log` (the switch),
`/var/log/homelab-gaming-control/control.log` (the buttons, refusals included),
`/var/lib/homelab-gaming/sunshine/sunshine.log` (Sunshine),
`/var/log/homelab-gaming-Xorg.log` (the display). ES-DE's log is on the share,
`/srv/games/home/ES-DE/logs/es_log.txt`.

Sunshine's folder (pairings, its keys, its logs) is a 64 MB file system of its
own, `/var/lib/homelab-gaming/sunshine.img`, mounted at
`/var/lib/homelab-gaming/sunshine` (2026-12-02): the container cannot fill the
gateway's disk through it. When it was made, the old folder was kept as
`sunshine.before-fixed-size` (root's only; it holds Sunshine's keys): once
Moonlight still connects without pairing again, delete it with
`sudo rm -rf /var/lib/homelab-gaming/sunshine.before-fixed-size`. The role
moves the folder only while gaming mode is off, and says so if it is on.

To try the container without pausing Slurm (for a test, never for play):
`sudo systemctl start homelab-gaming-display`, then
`sudo docker compose -p homelab-gaming -f /etc/homelab-gaming/compose.yml up -d`;
"Stop gaming" stops both.
