# Verification

Every control has a test that would fail if the control broke, run from both
sides where possible: the path that must work, and the path that must be
refused. Each section is dated with its last run; the latest are alerting
(2026-11-23/24) and backups (2026-11-24).

## Configuration matches the code

| Test | Command | Expected | Result |
|---|---|---|---|
| Every machine matches the roles (incl. Slurm, GPU, patching) | check mode, all hosts, after the deploy `apply` of 2026-11-23 | `changed=0` | `changed=0` on 4/4 (gateway 31 ok, nodes 21-25 ok) |
| Ansible reaches nodes through the gateway | `ansible lab_nodes -m ping -e ansible_become=false` | `pong`, client address = gateway | pass, 3/3 |
| Patching change (ADR-0008), before apply | `make check`, all hosts | gateway: origins file, `slurm.conf`; nodes: also the reboot script and timer | as expected on 4/4, 0 failed (each node also shows the pending 41641/udp rule) |

## Patching

| Control | Test | Result |
|---|---|---|
| Outside repositories update unattended | the rendered origins file parses (`apt-config -c`), and unattended-upgrades' own matcher, run on node2, allows Tailscale's next version | pass |
| Drained reboot asks only when it should | the reboot script against node2's real `scontrol` output, with a stand-in that prints instead of acting: idle and busy → reboot requested after jobs; drained, down, already requested → left alone; unknown node → refused | pass, 6/6 |
| Runners survive a reboot | on a copy of the homelab runner, the shutdown de-register fails without a valid token and leaves `.runner` and `.credentials` in place | pass |
| Status report | `make patch-status` | pass: the three nodes show the waiting reboot and an enabled timer; the gateway shows none |
| First drained reboots | the three nodes (kernel three updates behind) reboot through Slurm and return to service | pending: on the first weekly run, or started by hand |

## Grounding pass, 2026-11-23

Every factual statement in the README and the nine diagrams was checked
against the code, this page, read-only reads of the four machines (`ss`,
`ufw status`, `iptables -S`, `docker ps`, `systemctl`, `exportfs`, `findmnt`,
`sshd -T`, `scontrol`, Prometheus' target list, `authorized_keys` options
and 30 days of root logins) and the GitHub API.

| Claim | Found | Now |
|---|---|---|
| Packet path through the gateway | jump order, `ts-input`, `ts-forward`, NAT match the diagram | unchanged |
| Slurm: four nodes, gateway 12 CPUs + GPU, 2 GB held back, cgroup v2, no swap | matches `scontrol` | 32 CPUs, 38 GB and `vram:7600` since 2026-12-24 (last section) |
| Prometheus: five targets every 10 s | 4 node exporters + GPU exporter, all up | unchanged |
| Grafana requires a login | `401` without one; sign-up off | unchanged |
| Deploy needs the owner's approval | environment `homelab`: required reviewers, branch policy | unchanged |
| Ansible badge 2.19 | 2.21.6 pinned | corrected |
| "Every host setting is an Ansible role" | Docker stacks, NFS client mounts, runners, game server are set up by hand | corrected; listed under Maintenance |
| node1 runs "a CI runner" | two runners, plus a wiki behind Caddy | corrected |
| node0 runs a game server | unit installed and enabled, not running | corrected |
| NFS share `/srv/data`; only the gateway mounts with `nofail` | `/srv/openmc`; all three clients use `nofail` | corrected |
| Port matrix complete | missing: the gateway's control service (8765, tailnet only), rpcbind (111), node0's game-server rule | rows added |
| Every automation key pinned with `from=` | the gateway's root has a second key without `from=`, unused for 30 days | **fixed** the same day: key files are exclusive, the key is gone |
| One NAT rule for the lab | the same `MASQUERADE` rule seven times in `POSTROUTING` (each reload appends a copy; the first match wins, so traffic is unaffected) | **fixed** the same day: NAT moved to its own nftables table |
| Firewalls hold only the roles' rules | node2 still allows DHCP, TFTP, HTTP, DNS and HTTPS from anywhere, and node0-2 carry a few malformed address rules; nothing listens on those ports | **fixed** the same day: 41 rules retired through the firewall role |
| `main` requires the `ci` checks | `main` is protected, with no required status checks | **open**: owner setting |
| ISP router: no port forwards, UPnP off | not readable from the lab | **open**: owner checks the router's admin page |

### Fixes applied, 2026-11-23

| Control | Allowed path (must work) | Refused or removed (must be gone) | Result |
|---|---|---|---|
| Exclusive key files | owner key on 4/4; CI key from the runner container with `sudo -n` on 4/4; the runner's root key from node1 | the unpinned root key: no longer in the gateway's root `authorized_keys`; a role run without the owner key in the inventory stops before writing (it did, once, on a quoting mistake) | pass |
| NAT in its own table | from node2: HTTPS 200, the security mirror 3/3, `apt-get update` with 0 errors | `MASQUERADE` copies in iptables: 0, and still 0 after two `ufw reload`s; Tailscale's own NAT rule kept | pass |
| Retired firewall rules | NFS readable on all three clients; a three-node `srun`; 5/5 Prometheus targets up; Grafana healthy | node0 12, node1 12, node2 17 rules gone; each node now holds only tailnet, SSH, lab trust and 41641/udp | pass |
| Code matches the machines | check mode, all hosts | | `changed=0` on 4/4 |

### Monitoring: one exporter per machine, 2026-11-23

| Control | Test | Result |
|---|---|---|
| Ubuntu's node exporter on every machine | `systemctl is-active prometheus-node-exporter` and the listening address | active on 4/4, lab address only; the gateway's hand-installed exporter and the containers on node0 and node2 are gone (`sudo docker ps`) |
| Targets come from the inventory | Prometheus' target list | 5/5 up: `main:9100`, `node1:9100`, `node2:9100`, `skybot:9100`, `main:9835` |
| The configuration is valid before it is used | `promtool check config` on the new `prometheus.yml` with the generated file, in the same image, before the swap; `docker compose ... up --dry-run` | valid; only `prometheus` and `gpu-metrics` recreated, the old exporter removed |
| Status metrics are well-formed | each script run on its machine, its output piped to `promtool check metrics` | no problems on 3/3 |
| Status metrics arrive | Prometheus query per metric | apt and reboot metrics and the last unattended run on 4/4; Slurm states from node0; certificate expiry from the gateway (2027-02-20); node1's Intel GPU through the new exporter |
| History kept, retention restored | `count_over_time` on the old node1 series; Prometheus' flags | 2,154 old samples in the last 6 h still readable; retention 120 d, 20 GiB |
| node1 scrapes itself | the `node1:9100` target | down until node1's firewall admitted 9100 from its Docker networks (the container's scrape arrives from the bridge); up after |

### Alerting, 2026-11-23/24

| Control | Test | Result |
|---|---|---|
| Rules fire when they should and stay quiet otherwise | `make rules`: `promtool test rules`, synthetic series for every rule (in CI) | 13/13 pass |
| Routing | `amtool config routes test` for Watchdog, a critical and a warning alert | `heartbeat`, `phone-urgent`, `phone` |
| ntfy refuses strangers | anonymous read of the alert topic, from the tailnet; ntfy's lab port from node2 | 403; refused (node1 only) |
| A machine stops answering | node2's exporter stopped 23:41:58, started 00:00:24 UTC | ExporterDown fired 23:47:04, at ntfy 23:47:32; Resolved 00:02:32; 0 failed deliveries. **Found:** the text was raw JSON, because Ubuntu Pro's ntfy 2.11 had been installed ([ADR-0009](decisions/0009-alerting-through-self-hosted-ntfy.md)) |
| Monitoring itself stops | Alertmanager on node1 stopped 02:51:49 UTC (a timer would have restarted it at 03:16), started 03:04:54 | "Monitoring is down" 03:01:15, 15 min after the last heartbeat; first heartbeat back 03:06:02; "Monitoring is back" 03:06:15; both seen on the phone |
| ntfy's own build after the fix | `apt-cache policy ntfy`; `ps`; `ntfy user list`, `ntfy token list` | 2.38.1 from ntfy's repository, running as `ntfy`; the three logins and one token per service account kept; user database migrated (schema 6 → 11); databases backed up first to `/var/backups/ntfy-20261124/` |
| A machine stops answering, after the fix | node2's exporter stopped 03:08:29, started 03:14:58 UTC | ExporterDown at ntfy 03:14:32 as "🚨 Alert: ExporterDown" with instance, severity, summary and description on their own lines; "✅ Resolved: ExporterDown" 03:19:32; 0 failed deliveries |
| Drift after the fix | check mode, all four machines | `changed=0` on 4/4 |

### Backups, 2026-11-24

| Control | Test | Result |
|---|---|---|
| Servers on the lab address only | `ss -tlnp` on node1 and node2 | rest-server listening on the lab address, port 8000, on both |
| Secrets stay where they are made | file owners and modes on the servers and clients | login passwords root 600 and repository passwords root:restic-rest-server 640 on the servers; client settings and passwords root 600; none in the repository or inventory |
| Each machine reaches its own repositories | `homelab-restic <server> snapshots` on all four | 6/6 pairs answered |
| A login reaches only its own repository | from node2, with node2's login, against node1's server | own repository 200; no login or a wrong password 401; main's repository 401 |
| Append-only | `DELETE` of a data file and of a key file in node2's own repository, with node2's login (names that do not exist: a server that is not append-only answers 404) | 403 and 403; the repository still readable |
| First backups | `homelab-backup` on all four, by hand, 09:51 UTC | exit 0 on 6/6. Gateway: 298,893 files, 60.5 GiB in the snapshot, 16.7 min to node1 and 10.5 min to node2, load average under 1 throughout. node0: 13,996 files to each server in 6.3 and 3.1 min. node1: 1,735 files; node2: 8,613 files. On disk: the gateway's 39.6 GB, node0's 4.8 GB, node2's 2.4 GB, node1's 0.7 GB |
| Gateway memory during the first backup | systemd's memory peak for the unit; `free`; kernel log | 11 GB peak, which was file cache from reading 60 GB once (13 GiB still available, no OOM kill); nightly runs read only what changed |
| Exclusions | `restic ls latest` of the gateway's snapshot | no caches, Ollama models, `__pycache__`, Gradle caches or shader cache; the two venvs only as their directory and `pyvenv.cfg` |
| Live databases | node1's backup | four SQLite copies made with the online backup API and passing `quick_check`; exit 0 |
| Weekly prune and check | `homelab-backup-prune` on node1, by hand | prune and check exit 0 for all three repositories |
| Monthly data check | `homelab-backup-verify` on node2, by hand | node1's and node0's twelfths read clean. **The gateway's failed once:** one 16.9 MB pack read back with a different hash and two blobs that did not decrypt. The file on disk was intact (its SHA-256 matched its name twice, re-read from disk), the kernel log showed no disk or memory error, and two re-runs on the same packs found no errors: a transient read error on node2, most likely its memory (a 2011 Mac mini without ECC). `BackupMaintenanceFailed` fired as designed |
| Every stored byte on node2 | `restic check --read-data` of all three repositories | no errors: the gateway's 40 GB in 14.6 min (the pack that failed above included), node0's in 105 s, node1's in 21 s |
| The failed check reaches the phone, and clears | the alert from the failed data check; `homelab-backup-verify` run again | "🚨 Alert: BackupMaintenanceFailed" at 10:36:32 UTC; the re-run passed all four steps; "✅ Resolved" at 10:41:32 |
| Full restore | the same run: node0's latest snapshot restored in full by node2 with `--verify` | exit 0; 13,996 files (the count the backup read), 10.9 GB, 5.1 min; the restore folder removed after |
| Metrics and alerts | Prometheus query; rule health | backup metrics from all four machines and both servers; 19 rules, all healthy |
| Script templates | `make scripts` with the original `${#list[@]}` put back in a copy | the check fails on it ("Missing end of comment tag") |
| Drift | check mode, all four machines, after the apply | `changed=0` on 4/4 |

### No RSA, and images by digest, 2026-11-30

[ADR-0011](decisions/0011-no-rsa-in-what-the-lab-trusts.md). Applied to node2 first, then the other three.

| Control | Test | Result |
|---|---|---|
| No RSA host key offered | `ssh -o HostKeyAlgorithms=rsa-sha2-512,rsa-sha2-256` to each machine | "no matching host key type found; their offer: ecdsa-sha2-nistp256,ssh-ed25519", 4/4 |
| No RSA login key accepted | `sshd -T`; a throwaway RSA-3072 key offered to node2 | no RSA in either effective list, 4/4; the client skipped the key ("not supported by server") and got `Permission denied (publickey)` |
| Ed25519 still logs in | new connections from the laptop, strict host-key checking | 4/4, with an Ed25519 host key and `mlkem768x25519-sha256` key exchange |
| No client still trusts an old RSA host key | the four RSA host keys, matched by key, removed from every `known_hosts`; then strict connections | removed: 4 (laptop), 4 (runner's copy), 2 to 4 on each machine, none for root. Afterwards no "host key verification failed" anywhere: laptop 4/4, every machine to every other, runner container 3/3 nodes |
| apt refuses a weak signing key | the Kubernetes repository alone, in a throwaway folder, under the machine's own rule | key `rsa2048`: "OpenPGP signature verification failed … is not signed" |
| apt still updates everything else | `apt-get update` on all four | no errors or warnings, 4/4; the Kubernetes source gone, 4/4 |
| Images pinned by digest | `docker inspect` on node1 | Alertmanager, Prometheus, Grafana, both Python services, Caddy and kiwix run from `@sha256:` references; no version changed |
| A delegated task checks the right host key | a task on node2 delegated to node1, with no open connection to reuse | before: "REMOTE HOST IDENTIFICATION HAS CHANGED" (node1 checked against node2's key); after the per-host alias: ok, and `make apply LIMIT=node2` exit 0 |
| Prometheus back, and given time to stop | `docker inspect`; readiness; the watchdog ([PM-005](postmortems/pm-005-prometheus-stopped-after-a-reboot.md)) | stop timeout 120 s; ready with every target up at 02:06 UTC; "Monitoring is back" at 02:07:46 |
| Drift | check mode, all four machines, after the apply | `changed=0` on 4/4 |

### Gaming mode, 2026-12-01

[ADR-0012](decisions/0012-gaming-mode-on-the-gpu-gateway.md); [gaming runbook](runbooks/gaming.md). Pausing was tested on dummy Slurm jobs, never on research.

| Control | Test | Result |
|---|---|---|
| Docker cannot touch routing | firewall, nftables, forwarding and interfaces compared before and after installing Docker; a node's internet through the gateway | identical; no bridge network; the node reached the internet |
| Pause and resume | two dummy jobs holding an open `run.log`; one logs the step warning when it wakes | both suspended and the gateway drained; resumed and undrained; the warning job marked affected, the other clean |
| Campaign jobs are never touched | a dummy job named `sw_*` on the gateway, then Start | refused, the reason published as a metric; the job kept running |
| Memory short | Start with the threshold above the machine's memory | newest job requeued first, both released from hold; a requeued job restarts by itself after 136 s |
| Idle stop | gaming on, no stream, a 30 s limit for the test | stopped by itself |
| Request file | "on", "off" and junk written to it | acted on, acted on, ignored and removed |
| Alert reaches the phone | a published "gaming off, 1 job still suspended" | GamingLeftJobsSuspended on the phone after 10 minutes; cleared when the real value returned |
| Container unprivileged | inside the running container | uid 1500; capabilities 0 (effective and bounding); no new privileges; no block devices; `mount` refused; binding port 900 refused; no Docker socket; read-only root; no setuid programs; the host's folders not visible |
| Sunshine only on the tailnet | port 47989 from a lab node and from the tailnet; Sunshine's web page from the tailnet | blocked; open; 403 |
| SysRq keys off | `sysctl kernel.sysrq` on the gateway | 0 |
| Buttons refuse | no token; a wrong token; a foreign origin; a browser preflight from a foreign page; the preflight from either Grafana address | 401; 401; 403; 403; 204 |
| Buttons work | Start, then Stop, pressed in Grafana from both of its addresses (owner) | gaming on, then off; each answered in about 2 s |
| Games share | a write from the gateway and from node1; a mount from node2 | stored as 1500:1500; node2 refused |
| RomM | its listening address; its page over the tailnet | node1's lab address only, the database not published; HTTP 200 |
| Stream | Moonlight on the owner's Mac over the tailnet | 1080p at 59 fps, about 1 ms to encode a frame, direct path; sound and keyboard work; Stop gaming and Quit Game end it |
| Every console's emulator found and starting (2026-12-02) | for each console folder, ES-DE's own rules (from the image) resolve the emulator or RetroArch core it launches, in a clean container as uid 1500; each started with `--version` and its libraries checked | 13 of 13: PCSX2, Dolphin (GameCube, Wii), melonDS, PPSSPP, Mupen64Plus, and RetroArch with Beetle PSX, Snes9x, Nestopia, mGBA, Gambatte (Game Boy, Color) and Genesis Plus GX |
| Homebrew games play (2026-12-02) | Nova the Squirrel (NES) and µCity (Game Boy Color) over Moonlight from the Mac, with the keyboard; Esc back to the menu | both played; the menu kept the keyboard after a game closed (once the window manager was added) |
| Dolphin runs a Wii game (2026-12-02) | the owner's Wii game through Dolphin in the locked-down container, before and after giving it 2 GB of shared memory | before: bus error within seconds (64 MB `/dev/shm`); after: running past 25 s in a test container with the same settings |
| Wii game plays and Esc returns to the menu (2026-12-02) | `dolphin-emu -b -e <game>` as the menu runs it; then a real Esc keypress | Dolphin's Qt front end stalled before the game (CPU idle, game files never read); through the launcher the no-GUI front end read the game's 33 start-up files, and Esc stopped it and its key binding |
| Controls entries open each emulator's settings (2026-12-02) | each of the five "Controls" entries run as the menu runs it | Dolphin, RetroArch, PCSX2 (its setup wizard), melonDS and PPSSPP windows opened; PPSSPP had failed through a symlink (its launcher finds its files from the path it was started by), fixed with launch scripts; the build now starts every emulator and stops on "not found" |
| Dolphin's buttons respond (2026-12-02) | clicks sent to Ubuntu's Dolphin through the X server, then to Dolphin 2609b built from source, in the games container | Ubuntu's: the File menu opened but Controllers opened nothing, with or without the window manager; its output was full of "signal not found" (linked at fixed addresses, `EXEC`). Source build: position-independent, no copies of Qt functions, 0 "signal not found"; Controllers opened Settings, Configure opened Wii Remote 1 with the owner's mapping |
| PCSX2 and melonDS take clicks (2026-12-02) | the same check on the emulators that bring their own Qt | 0 "signal not found"; PCSX2's setup wizard moved on when Next was clicked |
| Wii game in the full Dolphin, Esc back to the menu (2026-12-02) | the source-built Dolphin started as the menu starts it (`-b -e`), then Esc and Enter | the game booted (OpenGL, its files read, CPU climbing); Esc asked "stop the current emulation?", Yes stopped it and Dolphin closed. Again after the apply, from the deployed image (built in about 17 minutes): the Controls entry opened Settings from Controllers; Wii Play started by `dolphin-emu -b -e`, and Yes closed it in about 6 s; `make check` on main then `changed=0` |
| Games share read speed from the gateway (2026-12-02) | 1 GiB read in order and 300 random 128 KiB reads of a 7 GB game, uncached on the gateway, while research wrote to the share's disk (85-97 % busy) | 45 MB/s; random reads: median 1.9 ms, 1 in 10 over 33 ms, worst 285 ms (a frame lasts 17 ms). The gateway was idle: no job ran during the owner's sessions |
| Game copies on the gateway's SSD (2026-12-02) | the copy helper in the games image with small files (first launch, second launch, a full copies folder, a game larger than it, a folder it cannot write); after the apply, Brawl (7.1 GB) through the menu's own command | identical copy; the second launch found it in 12 ms; the least recently played copy went first; both fallbacks played from the share. Brawl: the "First play" window showed the MB copied, 157 s (43 MB/s), then the game started from the copy. The file system is mounted `nosuid,nodev,noexec`; the container's user writes only its own folder in it |
| Brawl's boot, share against copy (2026-12-02) | screenshots every 1.6 s from launch, the gateway's cache emptied before each run | the first boot after the shader setting compiled shaders once (20 s, a progress bar): first game frame at 43 s. With shaders cached, share and copy both reached it at 12.7 s, the share's disk then 7 % busy; the save prompt at about 38 s comes after the game's own warning screens. One cold run waited 27 s for Dolphin's home folder on the share (a repeat: 3.7 s). Not yet checked: stutter while playing |
| Saves on the games share, `sync` against `async` (2026-12-02) | Brawl's first save watched on the gateway (file size every 5 s, `nfsiostat`, 3 s of Dolphin's calls); then from the gateway, 10 s of 2.6 KB writes the server must keep on disk (`O_DSYNC`), and 10 s of small writes through two handles on one file, before and after the export change | Brawl's save: a 14.6 MB collection file growing 14 KB/s, each write to the share taking 40 ms, the game's thread waiting on it; 19 minutes in all. Before: 44.6 ms per kept write (60 KB/s); writes through two handles never waited. After (`async` for the gateway only; node1 and the research share stay `sync`): 0.40 ms (6.7 MB/s); `make check` on skybot then `changed=0`. Not yet checked: a new Wii save in play |
| Sunshine's folder in a fixed-size file system (2026-12-02) | the move script on the gateway with made-up files (a move, a second run, a move that runs out of space); then the apply with gaming mode off, and Sunshine started in test mode | test: identical files, mount point root's 0755 and empty, old folder root's 0700; a second run refused; out of space, the original came back unchanged with nothing left behind. Apply: mounted `nosuid,nodev,noexec`, 56 MB usable, 260 KB used; the 12 files identical to the kept old folder; Sunshine started from it and kept its server key (pairings stay valid), start-up errors as before (19; earlier starts 20); `make check` on main then `changed=0`. Not yet checked: Moonlight connecting after the move |
| The display with no monitor plugged in (2026-12-02) | gaming mode started with the gateway's monitor unplugged, before and after a fixed 1080p60 monitor description (EDID, checked with `edid-decode --check`) | before: the display had no screen (640 x 480, mode "NULL"); Sunshine found no display or encoder and a TV stick's Moonlight showed error 503. The EDID first failed one conformity rule (sRGB colours, flag not set), then passed. After: "HLB Homelab 1080p (DFP-0): connected", screen 1920 x 1080; Sunshine captured with NvFBC and found its H.264, HEVC and AV1 encoders; `make check` on main then `changed=0`. Not yet checked: a stream to the stick |
| Controllers from a stream reach the games (2026-12-02) | a fake gamepad named like Sunshine's ("Sunshine (libvirtualhid) Test Pad", through `/dev/uinput`), before the change in a test container with the planned access, after it in the running games container | before the change: Moonlight's TV remote made Sunshine create a virtual controller the container could not see (no `/dev/input`), "ControllerNumber [0] not allocated". After: the device group `gamingdev` is a system group (978) owning `/dev/uinput`; the rule gave the fake pad to it (`ID_INPUT_JOYSTICK=1`); the container opened it, and was refused the gateway's keyboard and mouse ("Permission denied") and writes to `/run/udev`; ES-DE logged "Added controller … Xbox Series X Controller" when it appeared and "Removed" when it went; `make check` on main then `changed=0`. The TV stick's remote then worked once Moonlight's "Automatic gamepad presence detection" was off (the owner): with it on, Moonlight announced the remote's controller and withdrew it at once ("Added", then "Removed controller" in the same second). Not yet checked: a real controller through Moonlight |
| Dolphin: Esc, "No", then the controls (2026-12-02) | test mode, Brawl, real key presses (XTEST); Dolphin's CPU use and its screenshot key (F9) as probes, as set then and with each setting changed for one run; then Esc with the owner's settings changed | as set: after Esc and "No" the game ran again (43 % CPU, 1 % while asking, 45 % after) but Dolphin ignored every key, its own included, and the window manager had given the focus back (`_NET_ACTIVE_WINDOW` the game's); re-activating or re-showing the window did not help; "hotkeys need no focus" made the answering Esc reopen the question. Changed (no question on Stop, Background Input on; the owner's file kept as `Dolphin.ini.bak-20261202-stop`): one Esc closed Dolphin in 1.7 s, no question, focus back on the menu; both settings kept after Dolphin rewrote its file |
| Games library read-only in the games container (2026-12-02) | writes into the library and BIOS folders from the games image, before the apply with the same mounts and after it in the running container; the game-copy step on a NES game | before and after: "Read-only file system" for the library and BIOS, the home writable, the copy identical; melonDS's settings seeded in the home with its save folders (it saved next to the game by default) |

Still open: the emulators with real games (and the memory threshold measured with one running); the "back to
the menu" controller combination in the PS2, GameCube, Wii, DS and PSP emulators; streaming with no monitor
attached; a TV box with its tailnet rule.

## Access

| Control | Allowed path (must work) | Refused path (must fail) | Result |
|---|---|---|---|
| Keys only | `ssh admin@<host>` with the owner key | `ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password admin@<host>` → `Permission denied (publickey)` | pass, 4/4 hosts |
| Through the gateway first | `ssh <node>` by lab address; `echo $SSH_CONNECTION` shows the gateway's lab address as client | | pass, 3/3 |
| Fallback path | SSH to a node's own tailnet address reaches it directly, without the gateway | | pass, 3/3 |
| `from=` on automation keys | gateway → nodes; runner → gateway root | gateway key from an unlisted source (`ssh -b <ipv6 link-local>`) → refused | pass |
| X11 off | `ssh -X <host> 'echo $DISPLAY'` prints nothing | | pass |
| CI runner key | from the runner container on node1: logs in on all four machines (node1 itself from its Docker network) | the same key from the gateway → `Permission denied (publickey)` | pass, 4/4 · refused: pass |
| Unattended sudo for CI | `sudo -n true` and `sudo.ws -n true` as the admin account on every machine | | pass, 4/4 |
| Runner job hook | the owner's manual `deploy.yml` on main → allowed | pull request event, another branch, another workflow file, `deploy.yml` from a pull request's merge ref, another actor or re-runner, another repository, no variables → refused | pass, 11/11 locally; allowed and refused cases also inside the container; first live run pending |
| CI deploy rehearsal | the job's steps inside the runner container: setup-python's 3.12 build, pinned Ansible, mounted key, inventory and known_hosts, strict host keys, check mode, all hosts | | exit 0; 4/4 reached |
| Owner key passphrase | | `ssh-keygen -y -P "" -f ~/.ssh/id_ed25519` fails (a passphrase is required) | pass |
| SkyBot collector and runner keys (2026-12-03) | from node1, each new key logs in to the gateway as the admin account: the collector fetched what it had missed since 2026-10-20 (metrics 1,065 → 1,207 records, all of the gateway's; heartbeat 46,749 → 47,654) and the job board's database shows the same counts; the runner's key, from a copy of the runner's container (`docker compose run --entrypoint sh`), runs `hostname` on the gateway | each new key as root → `Permission denied (publickey)`; the RunPod key as root → refused, and root's `authorized_keys` on the gateway is empty; the gateway's log: no refused login after the switch (it had refused the collector every 10 s) | pass · refused: pass |
| Spare keys removed (2026-12-03) | before: every private key on the four machines offered to GitHub's SSH login (`ssh -T`: all refused) and looked up in every account's `authorized_keys`; the account's 7 repositories hold one deploy key, the laptop's | node1: the RunPod key, a spare `skybot-runner` key and `node1 deploy key` deleted, with its `~/.ssh/config` entry; node2: its default key and the brain mirror's deleted, the mirror's timer disabled | pass; the SkyBot runner is offline until re-registered (hardening log, 2026-12-03) |
| One wire: the gateway's way out (2026-12-13) | the gateway's network file changed by hand under a 5-minute automatic rollback (cancelled once checked): default route through the home router on its Ethernet port, Wi-Fi profiles moved out, radio off; then `make check` and `make apply` on the gateway (5 router changes); from each node: internet and DNS through the gateway, Tailscale `Running` on all four; from the Mac: a direct Tailscale path to the gateway | the gateway forwards and masquerades only the three nodes' addresses, never to the house range (ufw route rules, `homelab_nat` table); `send_redirects` 0 | pass; `make check` afterwards: `changed=0`. The runner's copies of the CI inventory and of the cleaned `known_hosts` (no RSA host keys, 4 ECDSA and 4 Ed25519) are in its container. Interim: house devices still reach the lab until the WireGuard step |
| The lab's own WireGuard network (2026-12-14, ADR-0013 step 1) | `make apply LIMIT=lab_mesh` in two runs: first the tools, a key made on each machine (never copied or logged) and the port rules, then, with the four public keys in the inventory, the tunnel files (each lists the other three, pinned to their keys and one tunnel address each). Every machine handshook with all three peers within 3 minutes; ping through the tunnel from the gateway, node1 and node2 to every other machine; from skybot (no `ping` on it) TCP to node1's and node2's SSH ports through the tunnel. Afterwards internet through the gateway and Tailscale `Running` on all four, and the SkyBot containers on node1 unchanged | WireGuard's port on each wired port only from the other three machines' addresses (3 rules on each); the gateway's SSH port from the tunnel does not answer (its firewall does not trust the tunnel range yet: step 2) | pass, every pair both ways (skybot to the gateway shown by the gateway's pings to skybot being answered); `make check` afterwards: `changed=0` on all four. The runner's copy of the CI inventory (with the public keys) matches the laptop's. Services still use the wired addresses until step 2 |
| Lab trust over the lab network, and the tailnet's way into it (2026-12-14, ADR-0013 step 2a) | `make apply`: on each machine ufw trusts the lab network's range on `wg-lab` only; the gateway routes `tailscale0` to `wg-lab` and offers the range to the tailnet, beside the current one; the owner approved the new range in Tailscale's admin console. From each machine: TCP to every other machine's SSH port at its lab-network address. From the laptop: `route -n get` for each lab-network address, the SSH port, and a login checked against each machine's pinned host key | pass: every machine reaches every other over the lab network, the gateway included; the laptop's traffic goes into Tailscale (`utun`), and it reaches and logs in to all four through the gateway; the CI runner's inventory updated (hash matches) |
| Old hand-made `wg0` tunnel retired (2026-12-14) | backup of its file compared byte for byte before removal; afterwards the lab network still has 3 fresh peers and answers from the gateway to all three, Tailscale `Running`, the nodes' masquerade rule in place | `wg-quick@wg0` disabled; no failed units on the gateway; no `wg0` interface and no `wg0` forward rules | pass |

## Network

| Control | Allowed path | Refused path | Result |
|---|---|---|---|
| No inbound from the internet | | ISP router: no port forwards, UPnP off (admin page); gateway's upstream interface accepts only 41641/udp | gateway: pass · router: manual check |
| Lab → home blocked | node → internet (HTTPS 200), DNS resolves | node → home router `:80` | pass (one narrow exception: UDP from port 41641, for Tailscale) |
| UIs via the gateway only | Grafana `https://<gateway>.<tailnet>.ts.net:8443/api/health` → 200; wiki on `:443` → 200 | Prometheus `:9090` from any other host → refused | pass |
| Scrapes over the LAN | Prometheus targets page: all `up` | | pass, 5/5 |
| NFS scoped | node1, node2 and the gateway mount `/srv/openmc` (NFS 4.2, `hard`, `nofail` on all three) | `exportfs -v` lists only those three clients, each `root_squash` | pass (2026-11-23) |

## Cluster

| Check | Command | Expected | Result |
|---|---|---|---|
| Identical config | `md5sum /etc/slurm/slurm.conf` on every node | same hash | pass, 4/4 |
| Nodes in service | `sinfo -N -o "%N %T %c %m %G"` | four nodes, none `down` or `drain`; gateway `12 15000 gpu:rtx5050:1` | pass |
| Memory kept for routing | `scontrol show node gateway` | `RealMemory=15000 MemSpecLimit=2048` | pass |
| munge across machines | `munge -n` on the controller, `unmunge` on the gateway | `STATUS: Success (0)` | pass |
| Gateway slurmd reachable only from the controller | TCP connect to the gateway's 6818 and 60001 from every node | controller: 6818 open; node1, node2: filtered; 60001 filtered from all | pass |
| Multi-node job | `srun -N4 hostname` on node0 | four host names | to run (cluster was busy) |
| Slurm job board | node1 crontab has the `slurm_board` line; push log is current | last push within minutes | pass |

## The repository itself

| Guard | Falsifier | Result |
|---|---|---|
| `scripts/check-private-data.sh` | plant the real inventory as a tracked file | caught addresses, tailnet IPs, email, 3 keys; exit 1 |
| `scripts/check-workflows.sh` | plant a workflow with `pull_request` + `runs-on: self-hosted` | refused on both rules; exit 1 |
| gitleaks / detect-secrets | full scan | no secrets (one false positive: a line naming the secret variables) |
| SSH accepts only post-quantum key exchange (2026-12-03) | before: every authorized key's logins over 30 days and each client's OpenSSH (`ssh -V`, `ssh -Q kex`); after: from the laptop to each machine a normal login and one forced to classic exchanges, `sshd -T`, and main's log since the change | before: every client has a hybrid (OpenSSH 10.2 everywhere, the RunPod key from node1, 9.7 in the monitoring collector with `sntrup761x25519` only). After, on all four machines: normal logins `mlkem768x25519-sha256`, a classic offer refused ("no matching key exchange method found"; main logged that one failure, from the laptop's test); main offers ML-KEM/X25519 and both names for the sntrup761/X25519 hybrid. The collector got past key exchange and was refused its login key ("Connection closed by authenticating user … [preauth]"), as on every attempt since 2026-10-20 (168,300): a separate fault. `make check` then `changed=0` everywhere |
| CI's gitleaks scan (2026-12-02) | CI's exact command (`gitleaks:v8.21.2 detect`, full history) on this Mac, before and after `.gitleaks.toml`; then a planted random "API key" beside the real fingerprint line, outside git | before: 2 findings, `ntfy_key_fingerprint` and `ntfy_key_sha256`, the public fingerprint of ntfy's signing key and its key file's checksum (failing CI since 2026-11-24). After: no leaks in 21 commits; the planted key was still found (1 finding: the fingerprint line allowed, the key not) |
| ansible-lint | `make lint` | production profile passes |
| Diagrams | render all 9 Mermaid blocks (Mermaid 11) in GitHub's light and dark themes; inspect for crossings and overlaps | all render; checked in both themes |

## Encryption survey (2026-12-03)

| Control | Measurement | Result |
|---|---|---|
| SSH transport | Fresh strict logins from the Mac to all four hosts. Separate logins from the collector and deploy runner to the gateway. | The Mac negotiated ML-KEM-768/X25519. Both containers negotiated sntrup761/X25519. All used an Ed25519 host key and ChaCha20-Poly1305. The collector test supplied the verified gateway key explicitly. Its scheduled script still disables host verification. |
| Published HTTPS | From the Mac, OpenSSL checked the tailnet hostname and certificate on ports 443 and 8443–8446. | All five passed with TLS 1.3, X25519MLKEM768, AES-128-GCM and an ECDSA P-256 signature. |
| VPN and uplink | Tailscale client versions and the gateway's active Wi-Fi association. | All four Linux clients ran 1.106.3. The Mac ran 1.104.7. The gateway uplink negotiated WPA2-PSK and CCMP. |
| Game and control ports | Listener addresses, Minecraft properties and TCP connects from the gateway. Direct HTTP request from node1 to the gateway's lab address. | The gateway reached both Minecraft and RCON on node0. Both listened on wildcard addresses with online mode disabled and RCON enabled. The gateway control service listened on all IPv4 addresses on 8765. The direct lab request timed out. |
| Shared storage and backups | Mounted NFS options on the three clients, server export options and anonymous HTTP requests to both backup servers. | NFSv4.2 used TCP and AUTH_SYS. The backup servers returned HTTP 401. The backup role configures HTTP for repository access, so the REST login lacks transport encryption. Restic encrypts repository contents. |
| Local storage and cluster credentials | Root block-device ancestry, a local MUNGE encode/decode and apt's active signing policy on all four hosts. | Each root volume showed LVM on a disk partition with no visible dm-crypt layer. MUNGE credentials used AES-128 and SHA-256. This measures credential protection only. Apt accepted RSA from 3072 bits, Ed25519 and Ed448. |
| Cleartext application paths | From node1, anonymous HTTP requests to ntfy, the two gateway exporters and the Grafana, wiki and RomM backends. From the gateway, a loopback request to port 8765. | All six backend requests returned 200. The control service returned HTTP 404 for its root path. A public HTTPS frontend protects only the connection that terminates there. |
| Sunshine pairing | Read the public certificate with OpenSSL and checked the gateway's listening TCP sockets. | The pairing certificate used RSA-2048. No stream listener was active, so a session cipher could not be measured. |
| Deploy runner trust file | Compared the Mac's verified CI file, node1's staged copy and the active container copy. Compared retained keys by content. | The Mac and staging checksums matched. The active file contained the same eight Ed25519/ECDSA entries plus four retired RSA entries. |

## 2026-12-04 · Alert history and GPU node recovery

| Control | Measurement | Result |
|---|---|---|
| Alert history | Read-only cache counts and topic grant count, private HTTPS checks from the Mac. | Four alert messages and 241 heartbeats were cached. Retention was 24 hours. One explicit read grant covered the alert topic. The advertised server matched the gateway's tailnet name, its health endpoint returned 200, and anonymous topic history returned 403. The owner confirmed that reconnecting the phone to Tailscale restored its topic history. |
| GPU node recovery | Checked GPU visibility, active slurmd, NFS and reference driver readability, idle gaming mode before resuming the node through the controller. | The controller reported MIXED and dispatched the first two tasks of array 445. |

## 2026-12-14 · AI mode

[ADR-0014](decisions/0014-ai-mode-on-the-gpu-gateway.md); [AI mode runbook](runbooks/ai-mode.md). Applied with
`--tags ai` (and `--tags gaming` for its new refusal) while two research jobs ran on the gateway; they were not
touched. AI mode itself was not turned on: no model has been loaded yet.

| Control | Test | Result |
|---|---|---|
| Model files | aria2c's check of each file's published SHA-256, then an independent `sha256sum -c` | both files OK (15,537,914,144 and 21,760,487,616 bytes) |
| llama.cpp build | built on the gateway from commit `467be7e` in a transient unit with the network denied, 4 GB memory limit, low priority | 26 minutes; the server reports commit `467be7e`; the research jobs kept running |
| Server sees only what it needs | `llama-server --list-devices` as `llm` with no network, only the GPU's devices, read-only system | the RTX 5050 listed; from the same sandbox, a name lookup fails |
| Units are sound | `systemd-analyze verify` and `security` on the server and gateway units | no errors; exposure 2.3 and 2.2 ("OK") |
| Gateway has no network | its network namespace; a request to the internet from it | only `lo`; the name lookup fails |
| No new port | listening TCP ports before and after the apply | identical |
| Only `ai-clients` may use it | the bridge run as `nobody` | "Permission denied" at the socket |
| `ai` from the Mac over SSH | `ai list`, `ai status`, an unknown model, a question with AI mode off | listed the model and the research jobs; clear refusals; about 0.24 s per call once the SSH connection is reused |
| The first design's API key and TCP settings | `/etc/homelab-ai` after the apply | gone; only the gateway's and the model's settings remain |
| Idempotent | `make check` with `--tags ai,gaming` | `changed=0` |
| The switch | 28 scenarios against stand-in Slurm, systemd and curl in a scratch folder: refusals (gaming, campaign stage, `sw_*` job, a bad checksum), waiting, `--now`, start, idle stop, the server dying, a drain left by someone else, requests from the gateway including a hostile line (a command list and a shell substitution after the model's name) | each behaved as intended; the hostile line did nothing |
| Gateway, bridge and `ai` | 17 scenarios end to end against a stand-in model server: reads in the folder, a read outside it, a secret-looking file, commands and writes approved and declined, lab and tailnet fetches, a start through a request, a refusal, an outside user | reads allowed in the folder only; every action waited for a yes (declined in one-shot mode); lab and tailnet addresses refused before asking; only the allowed fields reached the model; each turn logged with the device, the approvals and the tokens |
| Gaming refuses while AI mode is on | the gaming switch with AI mode's marker present, against stand-ins | refused with no Slurm call; without the marker it started as before |

Still open: a real model answering, its speed and memory, and the conversation log from a real session.

### AI mode, the first real run (2026-12-14)

`ai qwen4-35b-a3b --pause` from the owner's Mac, with two research jobs on the gateway (owner's yes to pause them).

| Control | Test | Result |
|---|---|---|
| Model files checked before anything is paused | the first start | both files matched their published SHA-256 (2 min 50 s); the jobs ran on meanwhile |
| A start that takes minutes | ai 0.1.0 | gave up after 90 s and released, and the queued release ended AI mode right after it started; one research job was requeued for nothing, another paused 7 s. Fixed in ai 0.1.1 (waits while the files are checked), tested with a 130 s check |
| Pause with too little memory | `--pause` with two jobs, Qwen4 needing about 10 GB | both paused; the newest requeued for memory; the other stayed paused |
| Load | the server's start to serving | 2.5 minutes; 6.7 of 8 GB GPU memory in use, with the paused job's 1.1 GB |
| Answers and tools | a question that needs a file in the folder | the model read `README.md` by itself (inside the folder: no approval asked) and answered correctly |
| Speed | the server's own timings, one job paused | 1.4 to 6.6 tokens a second written, 4 to 16 read; 45 to 150 s for an answer with one file read |
| `--effort off` | a question with thinking off | refused by the model's chat template ("conflicting thinking settings"): the gateway must also switch thinking off by its own name; not yet fixed |
| The terminal closes | a hangup sent to the open `ai` session | released; AI mode ended at once; the paused job resumed (50 min in, running on); the gateway was undrained and the queue moved on |
| The log | the month's file on the models' disk | every turn: the device (the Mac's tailnet name), user, model, question, answer, tool calls with `auto` approvals, tokens, seconds, the two errors; starts and each release |

### AI mode from the SSD (2026-12-14)

The same questions, with Qwen4's model file served from the gateway's SSD (n-gram table still on the spinning disk).

| Control | Test | Result |
|---|---|---|
| The copy | size after the apply; its SHA-256 at the next start | 15,537,914,144 bytes; matched; 41 GB left free on the SSD |
| Load | start to serving | 37 s (2.5 minutes from the spinning disk) |
| Speed, one research job paused | the server's timings | 10.5 to 12.9 tokens a second written (was 1.4 to 6.6), 19 to 41 read (was 4 to 16); 38 s for the file question (was 150), 19 s for the second (was 45) |
| `--effort off` | a question with thinking off | answered (the gateway now also sends enable_thinking=false) |
| Pausing Slurm array tasks | `--pause` with tasks 673_7 and 674_14 | **failed:** 674_14 runs as job 674, the array's own number; "suspend 674" paused the task but reported an error (the array's waiting tasks cannot be paused), so the switch did not record it; it then requeued the only one it knew, 673_7 (71 minutes in), and 674_14 stayed paused after AI mode ended, until it was resumed by hand (it ran on). Fixed: jobs are named as Slurm shows them (674_14), and the job's state, not the exit code, decides; tested with array task names and a suspend that errs; applied the same day (second dry run changed=0) |
| The terminal closes | a hangup to the open session | released; AI mode ended at once; the gateway undrained |

### `ai` web fetches, the address check (2026-12-14)

`ai` 0.1.2 checked a web address and then let the connection look the name up again. Fixed in 0.1.3 (the check and the connection share one lookup; no proxies). Tested on the Mac with Python 3.9, 3.13 and 3.15, with a stand-in "lab" page on the loopback address.

| Control | Test | Result |
|---|---|---|
| DNS rebinding | a name that answers public to the first lookup and the lab page to the second | 0.1.2 **fetched the lab page**; 0.1.3 refused it |
| Non-public answers | tailnet range, private IPv4, IPv4 inside IPv6 (mapped and NAT64), unique-local IPv6 | all refused before any fetch; NAT64 of a public address allowed |
| Names, ports, schemes | a bare lab name, a tailnet name, the loopback address, port 8443, `file:` | refused, as before |
| Public pages | `https://example.com/`, `http://example.com/` | fetched |
| Certificates | wrong name, expired, self-signed, untrusted root (badssl.com) | refused by name on every version; the test site sometimes reset a connection instead (nothing fetched) |
| Proxy in the environment | `HTTPS_PROXY` pointing nowhere | not used; the page fetched |
| Rolled out | the gateway's own copy (`/usr/local/bin/ai`, was 0.1.1) and the owner's Mac (through `install.sh` from GitHub) | 0.1.3 on both; applied with the `ai` tag (the gateway restarted with AI mode off), second dry run changed=0 |

### Retired kubelet, and the gateway's SSD freed (2026-12-14)

Both shown as a dry run first and applied on the owner's "Apply both".

| Control | Test | Result |
|---|---|---|
| kubelet stopped where no cluster exists | `make check` (all four): only `Stop retired services` changes, on skybot, node1 and node2; `make apply` on those three | changed=1 each, 0 failed; the gateway's kubelet was already off |
| It stays stopped | `systemctl is-active`, `is-enabled` and `NRestarts` twice, 30 s apart, on each | `inactive`, `disabled`, 0 then 0 (it had about 6,600 restarts each); no failed units |
| Nothing else drifted | `make check` on all four after the apply | changed=0 on all four, 0 failed |
| SkyBot's campaign data off the gateway's SSD | file count and total bytes on the temp drive against the move list, before anything was deleted | 105,665 files, 35,800,377,539 bytes, both matching; 0 bulk files left behind |
| Records kept | stage folders and their json files before and after | 272 and 4,544, unchanged; the campaign's status reads as before |
| Space | `df -h /` before and after | 82 % (41 GB free) to 60 % (90 GB free); the two research jobs on the gateway kept running |

### Controllers in every emulator (2026-12-15)

What reaches the games was measured first, on a stream from the onn box with two Joy-Cons: one controller, Sunshine's virtual Xbox Series pad (its Switch Pro pad needs `/dev/uhid`, which the container does not have); the onn joins the two Joy-Cons into it, the left stick from the left Joy-Con and the right stick from the right; every button pressed arrived by position except the left Joy-Con's arrows, which sent nothing.

| Control | Test | Result |
|---|---|---|
| Mappings named as each emulator reads them | button, axis and setting names checked in the source of the versions in the image (Dolphin 2609b, PCSX2 2.8.2, melonDS 1.1, RetroArch's udev driver, Mupen64Plus's SDL input plugin) | each mapping uses them |
| Installed once, keeping what it replaces | the start script's controller section run offline on copies of the games share's settings | every file updated, a `.bak-homelab-controls` beside each; PCSX2 keeps the keyboard binding beside the pad's; a second run changed nothing |
| Applied | the gaming play on the gateway (owner's yes) | changed=3 (the build folder, 7 files, the image rebuilt), 0 failed |
| The image holds them | the mapping files copied out of a created, never-started container | identical (SHA-256) to the ones tested offline; the start script carries the section |
| Nothing left | the gaming play's dry run again | changed=0 |
| In a game | a Wii game with the Joy-Con pair, a GameCube game, a RetroArch game, at the next start of gaming mode | pending (the owner) |

### Back to the menu, the Wii Menu, and `/dev/uhid` (2026-12-15)

| Control | Test | Result |
|---|---|---|
| The watcher's rules | its self-test (hold 1.5 s; once per hold; reset on release; not with LB or RB, Moonlight's leave combination; only games are closed), compiled with `-Wall -Wextra -Werror` on the Mac and with GCC 15 and `_FORTIFY_SOURCE=3` on the gateway | ALL PASS; the first image build stopped on two GCC warnings (file-name buffers, `poll` count), fixed |
| In the image | the build runs the self-test; the binary copied out of a created, never-started container and run with `--self-test` | ALL PASS; the entrypoint starts it |
| The Wii Menu | Dolphin's source: a missing Wii Menu raises a warning, behind which the game hangs; with `AbortOnPanicAlert` Dolphin exits instead | the seed and the existing settings carry `AbortOnPanicAlert = True` |
| `/dev/uhid` for the games user only | `ls -l /dev/uhid`; the compose file's devices; the controllers rule | `root:gamingdev 0660`, `uhid` loaded; the compose file lists it; uhid-made input devices go to the device group by path |
| Nothing left | the gaming play's dry run | changed=0 |
| In a game | the combination, the Wii Menu, and motion | pending: at the next start of gaming mode, the Switch Pro pad is read and the mappings redone for it |

### Controllers as a Switch Pro pad (2026-12-15)

With `/dev/uhid`, Sunshine made the Joy-Cons a Switch Pro pad: the host's hid-nintendo took it (factory calibration read, an IMU device beside it), and the container could open both. Read on a stream from the onn: A, X, Y, L, R, ZL, ZR, -, +, Home by position as separate buttons (B was not pressed in that read-out; Capture and the arrows sent nothing); no motion while shaking, and Sunshine logged that the client reports no active motion sensors.

| Control | Test | Result |
|---|---|---|
| Names | Dolphin's evdev source: each node numbered on its own, the IMU's inputs named Accel/Gyro X±, Y±, Z±, the joined device named after the pad | the mappings use them |
| Version 2 over version 1 | the start script's controller section run offline on copies of the games share's files (v1 installed) | each mapping replaced once; melonDS and Mupen64Plus hold one controller section; PCSX2 not duplicated; the owner's original backups untouched; a second run changed nothing |
| Applied | the gaming play (owner's yes) | changed=3: Sunshine `gamepad = switch`, 6 files, the image rebuilt; 0 failed |
| The image holds them | mapping files copied out of a created, never-started container | identical (SHA-256) to the tested ones |
| Nothing left | the gaming play's dry run | changed=0 |
| In a game | buttons in each emulator; motion in a Wii game | pending (the owner); motion waits on the onn's Moonlight |

### Qwen4 at 4-bit, tuned (2026-12-20)

Owner: make the model 4-bit, delete the 3-bit, tune it; "Don't test it, just make changes that you believe should work". So these are the checks of the change, not of the model's answers or speed (nothing was started).

| Control | Test | Result |
|---|---|---|
| The file | ISTA-DASLab's `Q4_K_S` at commit 38e9fe2, read from its header before download | same build as the 3-bit (`qwen4exp`, MTP head, the same n-gram shard layout); 20,924,383,520 bytes; SHA-256 matched the published one |
| The 3-bit | deleted (owner's request) after the new file matched | the temp drive's original and the SSD copy, 15.5 GB each; AI mode was off |
| SSD copies | the apply's copy step and its 20 GB floor | model 20.9 GB and n-gram table 21.8 GB copied; 54 GiB left free |
| Settings | the switch, the model's settings file, the server unit | `--ple` reads the SSD copy; flags `--fit-target 512 -fa on -ctk q8_0 -ctv q8_0 -np 1 -ub 1024`; each exists in llama.cpp b13269's argument list; asks for 10,738 MB on 15 GiB (70 % cap); `MemoryMax=85%` |
| Idempotence | a second dry run | changed=0 |
| Not done | the first start (it checks both files, about 42 GB, then loads) and any speed reading | open: measure once the RAM is 40 GB |


### `ai status` once AI mode is off (2026-12-20)

Owner: `ai status` still listed "research job 673 (cue_ab): requeued by AI mode" six days after the run, which read as if AI mode were busy. Each start empties the list of jobs it touched, and nothing emptied it at the end. Now, while AI mode is off, `ai status` (the state file) and `homelab-ai status` show only a job it has not resumed yet (the minute tick keeps retrying those); while it is on, every job it touched, as before.

| Control | Test | Result |
|---|---|---|
| The filter | both copies (the state file's Python, `do_status`'s shell) run on a sample list: requeued, resumed, paused | off: only the paused job; on: all three; off with every job resumed, or no list: nothing shown |
| The repo checks | `make test` | passed |
| Applied | the ai play (owner's yes), after a dry run that changed only the switch | changed=1 (the switch), no restart; 0 failed |
| On the gateway | `ai status` and `ai list` from the Mac after the minute tick | "AI mode is off" with no job line (job 673 gone) |
| Nothing left | a second dry run | changed=0 |

### The 7B would not load, and nothing said why (2026-12-20)

Owner: `ai deepseek-r1-7b`, answered p, "the model never started, just exited", and `ai status` said only "AI mode is off". Main's log: on, jobs paused, server started, then "off (the model server stopped (exit-code))" 12 and 55 seconds later. The server's journal: `failed to open GGUF file '…/qwen-r1-7b/r1-7b-q4_k_m.gguf' (Permission denied)`. The file and its folder on the temp drive are the owner's and private (0600 and 0700, from 31 October); the server runs as `llm`. The file check runs as root, so it passed. Qwen4 is not affected (both its files are on the SSD, 0644; not tried today).

Fixes: the 7B is served from the SSD (`ssd: true`, copied by root, 0644). The switch checks that the server's user can read every model file and refuses with that reason. When a started model fails to load, the reason (the result and the server's first error line) is kept as a refusal, so `ai` prints it at once instead of "AI mode did not start" after two minutes, and `ai status` shows it. The client is unchanged (0.1.3 already prints a refusal).

| Control | Test | Result |
|---|---|---|
| The cause | main's AI mode log and the server's journal (owner's yes to read them) | Permission denied on the 7B file, both tries; paused jobs were resumed each time |
| The error line | the extraction run on the journal's own lines, and on an empty journal | the first `E` line without its time and level; nothing when there is none, and the message still reads whole |
| The repo checks | `make test` | passed |
| Applied | the ai play (owner's yes), after a dry run showing the 7B's SSD folder, its settings file and the switch | changed=4 (those three and the 4.7 GB copy); no restart; 0 failed; 50 GB left on the SSD |
| Readable by the server | `runuser -u llm -- test -r` on every model file, and on the 7B's old path as a control | all three files readable (0644, root); the old path not readable, so the check tells them apart |
| Nothing left | a second dry run | changed=0 |
| A real start | `ai deepseek-r1-7b` | pending (the owner; it pauses research jobs) |

### Fixes from an outside review (2026-12-21)

CodeRabbit's pull requests, checked and taken in a smaller form ([hardening log](security/hardening-log.md#2026-12-21-an-outside-review)).
Everything below ran on the owner's Mac, in containers without a network, before any apply; the apply is
[further down](#applied-the-outside-reviews-fixes-and-the-graphics-memory-check-2026-12-24).

| Control | Test | Result |
|---|---|---|
| Array tasks | the rendered gaming switch against a stand-in Slurm: tasks of array 675 on the gateway and on node1 | only the gateway's task paused, resumed or requeued; with Slurm silent the list is kept and a new start refused; a plain-number record from before still resumes |
| The container's stop request | the rendered switch given "on", a link to `/etc/shadow`, a pipe, folders and a 200 kB file | none starts gaming, stops it or hangs; "off" stops it; an "off" left by the last session does not end the next |
| The buttons after a flood | the units under systemd in a container, old and new, then 40 odd requests in the container's folder | old: the shared watcher failed, both buttons dead; new: only the container's watcher failed, both buttons work, quitting is still immediate |
| A campaign stage starting while AI mode waits | the rendered AI switch, old and new, against the same stand-in | old: job paused and model started; new: AI mode ends with the reason, before either |
| The games share's folders | the role's tasks as root in a container, with links planted at `saves` and `romm` | old: both targets handed to uid 1500; new: refused by name, targets untouched; second run changed=0 |
| `ai` 0.1.4 | `client/test_homelab_ai.py` on Python 3.9 and 3.13 | 7 of 7; 0.1.3 fails the six that can run on it (the seventh would read `/dev/zero` for ever) |
| Exports and key entries | the two checks on 29 made-up entries, and on the real inventories (no machine contacted) | 9 good accepted, 20 bad refused; every real entry passes |
| The Tailscale port exception | the router role's tasks with a stand-in `ufw` holding two copies of the rule | both removed, nothing else; second run changed=0 |
| The private-data guard | a test repository with a file named `-s`, accents, a line break in a name, an unreadable file, `/32` | old: "clean (1 files)"; new: all seven reported, the CGNAT block alone accepted |
| No ICMP redirects | the router role's two tasks in a container with a card that is up, old and new, then systemd's own boot step (`systemd-sysctl`) after resetting the values | old: the card still sends after the apply, and everything is lost at the restart; new: off after the apply, after the restart, and for a card that appears late; second run changed=0 |
| The "node unavailable" alert | the metric script, old and new, with eight nodes in different states, seven with a kept reason | old: idle and busy nodes counted as unavailable; new: only drained, draining, down and failing ones |
| AI mode when Slurm is silent | the rendered AI switch, old and new, with Slurm silent at the end, after a pause, during a resume and while waiting | old: the job left frozen in 4 of 4 cases, and the model started beside a running job; new: resumed in 4 of 4, the model waits; a normal pause and resume, a cancelled job, one task of an array and short memory work as before |

### The gateway's new processor, memory and cooler (2026-12-24)

Owner: a 16-core processor (32 threads), a 32 GB module beside the old 8 GB one, and a new cooler; "update slurm for tasks in the future as well as on the homelab-infra repo". Only the Slurm role was applied. The whole playbook's dry run also showed changes that are not part of this and were left alone: network settings of the `lab_mesh` and `router` roles, and the games display's GPU address (the card moved from PCI 1 to PCI 6), which was applied afterwards by itself (owner's yes).

| Control | Test | Result |
|---|---|---|
| Cooling | every thread at full load for 150 s, a stop at 90 °C | 59 °C at most, all cores at 4.1 GHz (the old cooler reached the 95 °C limit) |
| Sums are right | the same matrix product on every thread, compared bit for bit | 167,240 products, 0 wrong |
| Memory is right | about 32 GB in use for 120 s, half of it written and read back with changing patterns (the modules have no error correction) | 142 rounds, 0 wrong; no hardware errors in the kernel log |
| Applied | the Slurm role alone, after a dry run that changed only the node line, `GresTypes` and `gres.conf` | 0 failed; a second dry run changed=0 |
| Size | `sinfo -N -o "%N %T %c %m %G"` | gateway `idle 32 38000 gpu:rtx5050:1,vram:7600` |
| A job gets it all | `srun -c 32 --mem=35000`, touching 30 GB | 32 CPUs, 30 GB touched |
| The GPU's memory is shared out | three jobs of `vram:3000` | two run, the third waits (`Resources`) |
| Too much is refused | a job of `vram:9000` | "Requested node configuration is not available" |
| Games display finds the card | the gaming play alone, after a dry run that changed only `BusID`; compared with `nvidia-smi` | changed=1, nothing restarted; both say PCI 6:0:0 |
| A game on the TV | a real start of gaming mode | pending (the owner; it pauses research jobs) |

### Gaming mode and the graphics card's memory (2026-12-24)

Pausing a job frees none of the graphics memory it holds, and gaming mode looked at the machine's memory only. The card's
readings in Prometheus: 350 to 510 MB while streaming in the sessions of 2 to 15 December; research jobs at 7.6 of 8 GB at
the fullest moment of the last day, 5.5 GB as the median of two. The rendered switch, old and new, against a stand-in
Slurm and card in containers without a network. The first rows ran with a limit of 1 GB; the owner then set it to 0.5 GB.

| Control | Test | Result |
|---|---|---|
| Enough free | two jobs paused, 3.6 GB free | nothing requeued |
| Card nearly full | a 3.7 GB job, a newer 3.8 GB job and a CPU job, the newest; 641 MB free | old: starts with 641 MB; new: the newer GPU job requeued, the other two paused and resumed |
| A job that takes 14 to 16 s to end | the newest of three, and a `gpubench` requeued by name | one requeued; without the wait, a second was lost each time |
| Array tasks | task 3 of array 675 on the gateway, task 1 on node1 | only the gateway's task requeued |
| The card or Slurm silent | `nvidia-smi` failing; Slurm silent from the start, and after a requeue | no further job requeued; the paused ones resumed |
| The card filled by something else | 551 MB free, only a CPU job paused | the job kept; logged, and started anyway |
| The machine's own memory short | as before the change | same jobs requeued, old and new |
| The limit of 0.5 GB | 2244, 641, 512, 511 and 196 MB free with two GPU jobs and a CPU job paused | nothing requeued down to 512; below it, the newest GPU job alone; the others resumed |

### Applied: the outside review's fixes and the graphics-memory check (2026-12-24)

Owner's yes, on the gateway and skybot, with three research jobs running on the gateway throughout.

| Control | Test | Result |
|---|---|---|
| Applied | the whole playbook on both, after a dry run | gateway changed=12, skybot changed=2, 0 failed |
| Nothing left | a second dry run | changed=0 on both |
| No ICMP redirects | `sysctl` on every card of the gateway | 0 on `all`, `default` and both cards (one yes would be enough to send them) |
| The Tailscale port exceptions | `ufw status` | both gone; node1 and node2 still reach the internet through the gateway |
| The "node unavailable" metric | Slurm's metric file on skybot | 0 for all four machines |
| Services | `systemctl` on the gateway and skybot | gaming watchers, timer, buttons' service and AI gateway active; no failed units |
| The check sees real jobs | `nvidia-smi`'s processes against `scontrol listpids` | all three running jobs recognised as holding graphics memory |
| Gaming starts on the new hardware | the display and the container by hand beside the running jobs, without the switch, for under a minute | screen 1920x1080; the stream server ready with H.264, HEVC and AV1; the games menu loaded; uid 1500, not privileged; 216 MB of the card; its log's errors are those of the working sessions of 15 December |
| Research undisturbed | the jobs' state and processor time before, during and after | running all the time, none paused or requeued |
| A game on the TV, with jobs paused by the switch | a real start | pending (the owner) |

### Built: runs that keep going beside a game (2026-12-24)

Tested in containers against a stand-in for Slurm and the graphics card, then applied the same day.

| Control | Test | Result |
|---|---|---|
| Runs that fit | three jobs asking for 6.6 GB of the card and using 4.3 GB | all go on; the node drained; undrained at the end |
| Runs that could outgrow the card | two jobs asking for 3.7 GB and using 2 GB | paused, with the reason; resumed at the end |
| A job that cannot be counted | no `vram` request, a whole-GPU request, or more in use than asked for | all paused, with the job's number |
| Too little memory in the machine; the card silent | jobs allowed more than is free; `nvidia-smi` failing | paused, with the reason |
| Slurm silent | `squeue` failing | not started, nothing touched |
| Jobs that measure time | `gpubench` beside a learning job | `gpubench` requeued, the other goes on |
| Pausing later | "Pause runs now"; and the card down to 142 MB while playing | all paused, gaming stays on, resumed at the end |
| The games container cannot use it | "keep" and "pause" in the container's own request file | ignored; "off" still works |
| The buttons | the real service: a wrong token, an unknown word, start, pause, pause again, stop | 401, 404, done, done, "no running jobs to pause", done |
| Plain Start unchanged | old and new switch in eight situations (room, card short, memory short, silent card, campaign job, no jobs) | same jobs paused, requeued, resumed and logged |
| Applied (owner's yes) | `--tags gaming` on the gateway, then `--tags dashboards` on node1 | the switch, the buttons' service (restarted) and the dashboard; 0 failed; a second dry run changed=0 on both |
| Research undisturbed by the apply | the card's load and memory over it | 100 % busy and the same 4282 MB throughout |
| The live buttons' service, over HTTPS | a wrong token; "pause" while gaming is off | 401; 409 with the reason |
| Left out on purpose | the full dry run on node1 also showed ADR-0013 step 2b's `ip_nonlocal_bind` | not applied; it waits for that step |
| A real game beside real runs | ten minutes on the TV | pending (the owner) |

### Built: the game library opens without a password on the owner's devices (2026-12-29)

Tested on a copy of RomM first, then applied the same day.

| Control | Test | Result |
|---|---|---|
| The owner's device | the site over the tailnet, no password typed | signed in as `homelab`; the library opens; the live connection scans use is accepted |
| An old, dead session cookie (copy) | the page asked with it | signed in again |
| An upload (copy) | 200 MB through the page | same SHA-256 on disk; the page's scan completed |
| No Tailscale login (the TV box), another person (copy) | the same request | 401, RomM's login page |
| Another website using the owner's browser | a cross-site request, live | 401 |
| The sign-in address asked directly | live | 404 |
| A lab machine straight to the site | from skybot, with and without the owner's login forged | 401 both times |
| The games user (uid 1500) on the gateway, straight to the site | live | connection refused by `homelab_guard` |
| The gateway through its own published address | uid 0 and 1500, IPv4 and IPv6, with and without a forged login | 401 in all eight |
| Applied (owner's yes) | the gateway, then `--tags library` on node1 | changed=4 and 6, 0 failed; a second dry run changed=0 on both |
| Research undisturbed by the apply | the running job before and after | the same job running, same start time |
| The runner's private inventory | checksums of the staged and the active copy | both equal to the new file. The active copy had missed the 24 December change (the gateway's new processors and memory): a deploy from GitHub before today would have put the old Slurm values back |
| An upload through the live site; the TV box itself | the owner's own use | not tested |

### Fixed: the sign-in trusted an address that can be faked (review, 2026-12-29)

The first version trusted the gateway's address on the wire shared with the house, where any device can claim
any address (ADR-0013). The tests above tried other machines only from their own addresses, so they missed it.

| Control | Test | Result |
|---|---|---|
| The hole (throwaway network, the live sign-in file, a stand-in for RomM) | a device claims the gateway's address by ARP and names the owner | signed in, 3 of 3 |
| The fix (same network) | the same device claims the gateway's encrypted address, and its wire address | no answer; 401 |
| Who gets in over the encrypted link (same network) | the owner over IPv4 and IPv6; a lab machine; no visitor address; two of them; no login; another person | 200, 200; 401 for the other five |
| Signs of misuse while it was live (about an hour) | RomM's log | three sign-ins, all with tailnet addresses; no proof, a visitor could have forged that address |
| Applied (owner's yes) | the gateway, then node1 | changed=3 and 4, 0 failed; a second dry run changed=0 on both |
| The owner's device, live | port 8445 | signed in, one session cookie, the library opens, live connection accepted |
| The house network, live | RomM at node1's address on the shared wire, from the laptop and from skybot | connection refused |
| A tailnet device around the front door, live | the encrypted address through the subnet route, the owner's name forged | refused by `homelab_guard` (its counter moved) |
| A lab machine, live | the encrypted address, the owner's name forged | 401 |
| The games user on the gateway, live | the encrypted address; port 8445; both forged | refused; 401 |
| Research undisturbed by the apply | the jobs before and after | the same four running, same start times |
| Not tested | node1's restart (RomM starting before the encrypted network is up); changing the sign-in password | pending |
