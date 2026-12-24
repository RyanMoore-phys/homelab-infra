# Hardening log

The incidents behind several entries are written up as blameless
[postmortems](../postmortems/README.md), with timelines taken from the records.

## 2026-11-21, part 1: audit and first fixes

Starting point: ufw on every machine, Tailscale on every machine, nothing
forwarded from the internet. The audit was read-only first; every change was
then tested from the allowed and the refused side.

| Finding | Risk | Fix |
|---|---|---|
| Password SSH still on (gateway, two nodes) | Brute force from anything that reaches port 22 | `00-hardening.conf` drop-in; keys only |
| Cloud-init's `50-cloud-init.conf` sets `PasswordAuthentication yes` | Any later drop-in loses to it | sshd keeps the FIRST value it reads, so the drop-in is named `00-` |
| Grafana and Prometheus published as `0.0.0.0` ports | Prometheus (no login) readable from the whole lab and tailnet, despite ufw | Docker ports bypass ufw: explicit binds ([ADR-0003](../decisions/0003-explicit-binds-and-gateway-published-uis.md)) |
| rpcbind, NFS, slurmd reachable from the tailnet | Larger attack surface | ufw denies on `tailscale0` were tried and did nothing: Tailscale's `ts-input` runs first. Accepted while the tailnet holds only the owner's devices; ACLs on the roadmap |
| Lab could open connections to the home network | A compromised node reaches personal devices | Gateway route rule: deny lab → home |
| One automation key opens every node; the CI runner's key gives root on the gateway | A copied key works from anywhere | `from=` limits to each key's real source, taken from 14 days of SSH logs |
| Unknown and stale SSH keys, an unused firewall port | Forgotten access | Removed, with backups |
| Slurm: firewall blocked srun callbacks and node-to-node traffic; one node excluded | Multi-node jobs failed | Lab nodes trust each other; the node returned to the partition |

## 2026-11-21, part 2: gateway first

Goal: every remote session reaches the lab through the gateway
([ADR-0002](../decisions/0002-tailscale-only-ingress.md)).

| Step | Detail | Check |
|---|---|---|
| 1. Map dependencies on node tailnet addresses | live connections, serve configs, config files, cron, timers, CI and bridge settings | only Prometheus scrapes and node1's `tailscale serve` used them |
| 2. Prometheus scrapes over the LAN | two targets moved from tailnet to lab addresses | all 5 targets `up` |
| 3. Web UIs published by the gateway | Grafana and wiki bound to node1's lab address; gateway `tailscale serve` :8443 / :443 | both answer through the gateway |
| 4. SSH to nodes through the gateway | owner's SSH config uses lab addresses (`HostKeyAlias` keeps the trusted host keys) | each node sees sessions from the gateway's address |
| 5. Key limits tightened | `from=` lists reduced to lab addresses only | gateway → nodes and runner → gateway still log in |
| 6. Nodes leave the tailnet | a script that stops `tailscaled` and refuses to run over a tailnet session | **not applied**: on 2026-11-22 the owner kept Tailscale on every node as a fallback; the script was deleted |
| 7. Gateway exception kept | the UDP 41641 exception stays, so nodes keep direct WireGuard paths | encoded in the `router` role |

Found while reading the gateway's live rules: Tailscale's `ts-forward` also
accepts lab → tailnet traffic. Documented as a known gap; the fix is an ACL.

## 2026-11-21, part 3: the gateway joins Slurm

Decision: [ADR-0007](../decisions/0007-gateway-joins-slurm.md). Security-relevant parts:

| Change | Control | Check |
|---|---|---|
| The boundary host runs slurmd | firewall admits 6818 from the controller only; `firewall_trust_lab` stays off on the gateway | TCP connect: controller open; node1, node2 filtered |
| Slurm jobs on the router | `MemSpecLimit=2048`; cgroup memory confinement, no swap | `scontrol show node`: 15000 MB, 2048 held back |
| The munge key on one more machine | copied node to node over SSH, never through a laptop or this repository | `munge -n | unmunge` succeeds |
| The gateway mounts the share | NFS export names it; mounted with `nofail` so a missing share never blocks boot | `/etc/fstab`, `findmnt` |
| sudo-rs on the nodes broke Ansible's become prompt | `ansible_become_exe: sudo.ws` for the lab nodes | `make check-host` reaches every node |

## 2026-11-22: the CI deploy identity

| Change | Control | Check |
|---|---|---|
| A second runner on node1 for this repository | own registration, own work volume, label `homelab` | registered and listening |
| Its SSH key | created on node1, mounted read-only into the container, never uploaded to GitHub | `test -r` in the deploy job |
| Who it logs in as | the owner's admin account, `from=` node1's lab address only | accepted from node1 on 4/4, refused from the gateway |
| Unattended sudo | `sudo_nopasswd` role on the nodes (the gateway already had it), validated with `visudo` | `sudo -n true` and `sudo.ws -n true`: 4/4 |
| Host-key checking in CI | `--ssh-extra-args=` (inventory SSH args override CLI common args); guard rule in `check-workflows.sh` | empty known_hosts refused, real key accepted |
| A pull request could add a workflow that targets the runner | job-started hook on the runner: only `deploy.yml` on main, started by the owner; read-only and root-owned in the container | 11 cases: 1 allowed, 10 refused |
| Private CI files in GitHub | none: key, inventory and known_hosts mounted read-only from node1; the environment secrets were never created | deploy job checks they are readable |
| The runner could not log in to node1, its own host | the container reaches node1 from its Docker bridge address, so node1 also accepts the CI key from its own Docker networks (`ci_runner_from`, node1 only) | check mode from the container: 4/4 reached |

## 2026-11-23: patching gaps

Decision: [ADR-0008](../decisions/0008-unattended-patching-and-drained-reboots.md); how it works: [patching](../patching.md).

| Finding | Risk | Fix |
|---|---|---|
| The three nodes up 54 days, three kernel updates behind (two with a libc update too) | Patched packages on disk, unpatched kernel in memory | Weekly drained reboot through Slurm (`scontrol reboot ASAP nextstate=RESUME`), after running jobs; `RebootProgram`, `ResumeTimeout=600` |
| Tailscale never updated itself on any machine; skybot's Docker CE neither | The program carrying every remote session stays on old versions | Their repositories added to unattended-upgrades (`Origins-Pattern`) |
| Monitoring containers pinned to versions nothing watched | Known vulnerabilities in Grafana or Prometheus go unnoticed | Dependabot on the monitoring stack's images, patch and minor versions |
| No single view of what each machine still needs | Pending reboots and held packages found by accident | `make patch-status`, read-only |

## 2026-11-23: grounding pass

Every statement in the README and the diagrams was checked against the live
machines ([verification](../verification.md#grounding-pass-2026-11-23)). The
documentation was corrected where it was wrong. Found on the machines, and
fixed the same day:

| Finding | Risk | Fix |
|---|---|---|
| A second root key on the gateway, without `from=`, unused for 30 days | A copy of it opens root on the router from anywhere that reaches SSH | Key files are now exclusive (`authorized_keys_exclusive`): a key not in the inventory is removed. A guard stops the role unless the admin account keeps the owner's key; it caught a quoting mistake in the inventory before anything was written |
| The lab's `MASQUERADE` rule seven times in `POSTROUTING` | None today (the first match wins), but the table grows with every firewall reload | The rule was hand-written into ufw's `before.rules`, which ufw re-applies without flushing. NAT now lives in its own nftables table (`homelab_nat`), loaded by `homelab-nat.service`, masquerading only the lab range; the old copies were deleted and stay at 0 across reloads |
| Leftover firewall rules: node2 allows DHCP, TFTP, HTTP, DNS and HTTPS from anywhere; malformed address rules on node0-2 | Any service later started on those ports is open beyond the lab | `firewall_rules_absent` retires exact rules: 41 removed across the three nodes. Kept on purpose: node1's SSH from anywhere, which the runner container needs to reach its own host |

## 2026-11-23: one exporter per machine

| Finding | Risk | Fix |
|---|---|---|
| Three hand-made node exporters: a binary on the gateway, containers on node0 and node2, plus one in node1's monitoring stack | No updates; each set up differently; nothing recorded how | Ubuntu's packaged exporter on every machine, on the lab address, with security updates through unattended-upgrades (`node_exporter` role) |
| `group_vars/all.yml` sat at the repository root, where Ansible never reads it | Shared settings silently ignored; it only worked because the SSH role's defaults matched | Moved to `playbooks/group_vars/`, which every inventory loads |
| node1's live monitoring stack had drifted from the training repository: Prometheus kept 15 days instead of 120, and scraped by address, so the dashboards' `main:9100` filters matched nothing | History lost after two weeks; dashboard panels empty | Retention restored to 120 days with a 20 GB cap; targets generated from the inventory and named after the machines; the same edits made in the training repository |
| Scraping node1's own exporter from the Prometheus container | Arrives from the Docker bridge, which node1's firewall refused | node1 admits 9100 from Docker's networks only (same reasoning as the runner's key) |

## 2026-11-23/24: alerting

| Finding | Risk | Fix |
|---|---|---|
| Nothing watched the metrics: every failure in the postmortems was found by a person | Outages, full disks and stuck patching go unnoticed for days | 13 alert rules in the repository, each unit-tested in CI; Alertmanager on node1; ntfy on the gateway; a watchdog for the monitoring itself ([ADR-0009](../decisions/0009-alerting-through-self-hosted-ntfy.md)) |
| apt installed Ubuntu Pro's ntfy 2.11 instead of ntfy's own 2.38.1: the ESM Apps source is pinned at priority 510, above every other repository | The first live alert reached the phone as raw JSON: 2.11 has no `alertmanager` template | `/etc/apt/preferences.d/ntfy` pins ntfy's repository for that one package; the role checks the installed version against the one that was tested |
| ntfy's own package runs as `ntfy`, Ubuntu's as `_ntfy`, and neither package makes the data directories that ntfy needs before its first start | The service fails at start, or the new build cannot open the old databases | The role makes the account and directories and owns the databases before the package installs |
| `get_url` reported a change in every check-mode run for a key file that was already in place (ansible-core 2.21 fetches it again and, in check mode, compares against nothing) | A drift check that never reads `changed=0` hides real drift | The key file's SHA-256 is pinned; an existing, matching key is not fetched at all |
| The owner's ntfy login had no password, so the phone app reported "not authorized to read this topic" | No alerts on the phone, with the server working | Runbook: the login is made and its password typed by the owner (`ntfy user add`), with read access to the alert topic only |

## 2026-11-24: backups

| Finding | Risk | Fix |
|---|---|---|
| Nothing was backed up: the training runs, the research notebooks, the shared simulation data, the dashboards and their databases each existed once | One failed disk, mistake or compromised machine loses them for good | Nightly restic backups of every machine to append-only, private repositories on two other machines, restores tested monthly ([ADR-0010](../decisions/0010-backups-inside-the-lab.md)) |
| The planned list of what to back up was written from memory | Data left off the list is lost with its machine | Every home folder was measured: research notebooks on node0 were added, and 191 GB of downloadable archives on node1 left out |
| A Bash array length, `${#list[@]}`, opens a comment in Jinja | The server role's script would have failed only when deployed | Every shell-script template in the roles is rendered and shellchecked in CI (`make scripts`) |
| A systemd service has no `$HOME`, so restic ran without its cache | Every nightly run reads each repository's whole index from the server again | Both scripts set `RESTIC_CACHE_DIR=/var/cache/restic` |
| node2's first data check read one pack of the gateway's repository wrong (a different hash, two blobs that did not decrypt), although the file on disk was intact and two re-runs were clean | A repository server whose memory makes errors can also store data wrong after the upload check; restores could then fail when they are needed | Recorded as transient; the monthly data checks and restore tests will catch a repeat; a memory test of node2 is recommended (owner) |
| The "data added" metric used restic's size before compression | Repository growth read 1.4 to 3.6 times larger than it was | It uses `data_added_packed`, what the repository actually grew by |

## 2026-11-30: what if RSA is broken

| Finding | Risk | Fix |
|---|---|---|
| Every machine offered an RSA-3072 SSH host key, and every client (laptop, runner, each machine) trusted it next to the Ed25519 key | With RSA broken, anyone on the path could pose as a lab machine to those clients | sshd offers and accepts no RSA; the old RSA host keys were removed from every `known_hosts` ([ADR-0011](../decisions/0011-no-rsa-in-what-the-lab-trusts.md)) |
| The Kubernetes apt repository, signed with RSA-2048, was trusted on all four machines; no cluster exists | A forged signature would let its packages install as root | Repository and key removed, packages held; apt refuses signing keys under RSA-3072 |
| Container images were pulled by tag, some by moving tags (`caddy:2`, `latest`, `python:3.11-alpine`); Docker Hub's TLS is RSA-2048 from leaf to root | A forged certificate, or a moved tag, changes what runs | Every image on node1 pinned by digest to what was running |
| The node group's `HostKeyAlias={{ inventory_hostname }}`: a task on node2 delegated to node1 checked node1 against node2's key | A deploy limited to one machine failed (strict checking refused it); with checking off it would have trusted the wrong key | Each node names its own alias |
| Prometheus stayed stopped for 44 hours after node1's weekly reboot ([PM-005](../postmortems/pm-005-prometheus-stopped-after-a-reboot.md)) | No alerts | Two-minute stop grace period; started again |
| The monitoring collector container connects to the gateway with host-key checking off (`StrictHostKeyChecking no`, `/dev/null` as known_hosts) | Anyone on the lab network could pose as the gateway to it | Open: pin the gateway's Ed25519 key in that image (training repository) |
| Grafana 11.1.0 and Prometheus 2.54.1 are over two years old | Later releases carry security fixes these lack | Open: upgrade through the training repository's Dependabot pull requests (tag and digest together) |

## 2026-12-01: gaming mode

| Finding | Risk | Fix |
|---|---|---|
| The first test container ran privileged, as root | anything that broke Sunshine would have been root on the router | rebuilt unprivileged (uid 1500, no capabilities, read-only root, no setuid programs); Xorg moved to the host ([ADR-0012](../decisions/0012-gaming-mode-on-the-gpu-gateway.md)) |
| The kernel's SysRq keys were on (`kernel.sysrq=176`), and the stream's keyboard is a real input device on the gateway | a streaming device could reboot the router | `kernel.sysrq=0` |
| A TV box on the tailnet would reach every lab port, and through the subnet route the lab sees it as the gateway, NFS exports included | a compromised box could mount the shares | a tailnet rule limits a tagged box to Sunshine's ports ([gaming runbook](../runbooks/gaming.md#a-tv-box-on-the-tailnet)); no box joins before it |
| Docker, by default, manages the forwarding policy and adds its own firewall rules | on a router, that is the routing | Docker runs with no firewall management and no bridge; checked identical before and after |
| The games menu stopped gaming when a new player pressed A twice, or quit its "no games" dialog | an accidental stop | the help entry comes first; the dialog no longer appears (trap 19) |

## 2026-12-03: quantum-safe key exchange

| Finding | Risk | Fix |
|---|---|---|
| sshd still accepted classic key exchanges (`curve25519`, `ecdh`) beside the post-quantum hybrids every measured client used | a client without the hybrids would make a session a quantum computer could decrypt later from a recording | every client found from the logins of every authorized key (30 days): OpenSSH 10.2 on the laptop, the machines and the CI runner, the "RunPod" key from node1, 9.7 in the monitoring collector (`sntrup761x25519` only); sshd now removes every classic exchange ([ADR-0011](../decisions/0011-no-rsa-in-what-the-lab-trusts.md)) |
| Tailscale 1.106 adds post-quantum key exchange to the tunnel, only between two devices that both run it; the gateway had 1.106.3, node1, node2, skybot and the laptop 1.104.7 | the tailnet's traffic (the game stream included) recordable for later decryption | the nodes install it at the next morning's automatic update (their first run had not yet seen the release); the owner's devices need their apps updated |
| Backups go to the backup server in plain HTTP on the lab network | the backup login can be read on the lab network (the data is encrypted by restic) | open: TLS on rest-server |

## 2026-12-03: one key per job, spare keys removed

| Finding | Risk | Fix |
|---|---|---|
| The SkyBot monitoring collector and the SkyBot Actions runner, both on node1, logged in to the gateway as the admin account with the "RunPod" key, which the gateway trusted only for root: every login was refused (the collector every 10 s since 2026-10-20, about 168,000 times; the runner's driver release 5 times on 2026-12-03) | the job board stopped updating and releases failed, and nothing alerted | one key each, made on node1, trusted for the admin account from node1 only; both log in ([verification](../verification.md#access)) |
| The RunPod key was mounted into the runner container of the public SkyBot repository, and the gateway trusted it for root from node1 | a workflow running on that runner could log in to the gateway as root | taken off root (`authorized_keys_retired`, new in the role: the role leaves an account it no longer lists alone) and deleted from node1; no machine has a root key now |
| Five private keys on node1 and node2 were trusted nowhere: no `authorized_keys` held them and GitHub refused each | a spare key that someone later trusts by mistake | deleted, with the owner's approval |
| node2's SkyBot brain mirror failed every run: the gateway never trusted its key | a failing job that hides real failures | retired by the owner: timer disabled, key deleted; restoring it needs a new key trusted from node2 |
| The SkyBot runner registers with a GitHub token that GitHub now rejects (401); it ran only on the registration its first container held. Recreating the container for the key change lost that registration (trap 25) | the runner is offline | open: the owner registers it again, preferably with a one-time registration token rather than a stored token, which every job on the runner could read |

## 2026-12-13: one wire, and the house network is not trusted

| Finding | Risk | Fix |
|---|---|---|
| The gateway's Wi-Fi uplink was gone: the card saw no network at all ("unavailable"). The lab had no way out, so all four machines dropped off Tailscale for about a day | no remote access, no updates, no alerts | the owner wired the lab switch to the home router; the gateway now uses its one Ethernet port for both the lab and the way out, Wi-Fi removed (profiles moved out, radio off) |
| With the lab switch on the home router, the lab and the house share one wire and one address range: from a house device, NFS, RCON, slurmctld, both backup servers, RomM and the wiki answered | any house device, or the home router, could reach lab services | step 0 (this day): the gateway forwards and masquerades only the three nodes (`router_forward_from`), never toward other house devices, and sends no ICMP redirects, so the nodes cannot be steered to the home router (the redirect half did not hold: see [2026-12-21](#2026-12-21-found-by-the-dry-run)). Step 1 (2026-12-14): the encrypted WireGuard network between the four machines is up (`lab_mesh` role, [ADR-0013](../decisions/0013-the-lab-talks-only-over-its-own-wireguard-network.md)). Open until step 2: moving the lab's services onto it and closing each wired port to everything else |
| The gateway asks the home router to open a port for Tailscale (UPnP / NAT-PMP, "portmap" in its log) | the untrusted router is asked to forward from the internet | open: switch Tailscale's port mapping off on the gateway |
| Found 2026-12-14: kubelet enabled on skybot, node1 and node2 with no cluster to join (Kubernetes was installed for practice, [ADR-0011](../decisions/0011-no-rsa-in-what-the-lab-trusts.md)): it failed every 10 s for want of its configuration, about 6,600 restarts on each | a root service that starts by itself as soon as a configuration appears; a journal full of noise that hides real failures | stopped and not started at boot (`auto_updates_retired_services`, owner's yes 2026-12-14); the packages stay installed and held |
| Found 2026-12-14: the gateway's SSD 82 % full (41 GB free); 48 GB of it the raw data of SkyBot's October–November test campaign | a full root disk stops routing, Tailscale and training together | owner's yes 2026-12-14: the data of completed runs moved to the temp drive (`/mnt/temp_drive/archive`), that of dry runs, pilots and a stopped run deleted, with old pre-flight code copies; each run's records stay in place (training repository, ASS-013) |
| Found 2026-12-14: the gateway has an older hand-made WireGuard tunnel (`wg0`, 2026-10-31, one laptop peer) outside Ansible. Its service is enabled but has never started: a line break in its config fails the parse at every boot (15 times). Its start-up commands would accept any forwarding from the tunnel and masquerade it out, and it uses the same port as the lab network | if it were ever repaired, a second way in that no role knows about, and a clash with the lab network's port | retired 2026-12-14 (owner's yes): service disabled, its file moved to a root-only backup on the gateway; no `wg0` interface or rules were ever present |

## 2026-12-15: controllers in the games container

| Finding | Risk | Fix |
|---|---|---|
| Motion controls need a controller with motion sensors; without `/dev/uhid` Sunshine could make only an Xbox pad, which has none | Wii games that need motion (bowling, dancing) cannot be played | owner's yes: the games container may open `/dev/uhid` (udev rule to its device group, the compose file's device list); the input devices made through it go to the container too, matched by path (a Bluetooth LE keyboard would match; the gateway has no Bluetooth); the host's HID drivers now parse virtual devices the container describes, a wider kernel surface than `/dev/uinput`, accepted ([ADR-0012](../decisions/0012-gaming-mode-on-the-gpu-gateway.md)) |
| A hung game or a dialog no controller can answer left the stream stuck (choosing the Wii Menu: Dolphin's "Wii Menu missing" warning behind a hung game, a black screen) | only quitting Moonlight got out | `homelab-back-to-menu`: hold - and + for 2 s closes any game (never with LB or RB, Moonlight's leave combination); Dolphin closes on such a warning (`AbortOnPanicAlert`) |

## 2026-12-21: an outside review

CodeRabbit (an automated reviewer) opened 24 pull requests. Each claim was checked
against the code and in simulation: nearly all were real, 14 of the fixes were
taken, most in a smaller form, and the rest closed or left for later.

| Finding | Risk | Fix |
|---|---|---|
| Gaming mode named a job by its plain number, which for an array task can be the whole array's | pausing one task paused the array on every machine; "off" could then mark it resumed and leave it frozen | jobs are named as Slurm shows them (`675_3`), the job's state decides, and a job stays on the list until Slurm says it runs |
| The games container and the Start/Stop buttons shared one request watcher, and "on" from the container was obeyed | code in the container could restart gaming mode, make systemd give up on the buttons' watcher, or hang the switch with a pipe | the container has a watcher of its own, only "off" counts, and a request is moved out of its writer's reach before it is read |
| An approval in `ai` printed the model's text as it came | an escape sequence could redraw the question as a harmless command; the approval is the only limit on what runs | control characters are printed as visible marks, in approvals and in everything the model or a command outputs |
| `ai` said whether a guess matched before refusing to edit a secret file, followed links in a search, looked an address up before asking, and matched secret folders by exact case | a misled model could read a secret without one question, or send it out in a DNS lookup | refused before anything is said; links skipped; the lookup waits for the yes; any case matches |
| The private-data guard stopped at a file name that starts with a dash, skipped names with accents or quotes, and passed a tailnet address followed by a slash | private data could be committed under a "clean" | zero-separated names, unreadable files fail, only the CGNAT block itself is allowed |
| Root made the games share's folders, and followed links in a share its clients can write | a planted link would have handed a system folder on the NFS server to the games user at the next deploy | the share's own user makes them |
| Exports and key entries were checked late or not at all | a slip in the inventory could export a share to everyone, or install a key without its `from=` | both refused before anything is written |
| Any program on a node could reach the home network from UDP port 41641 | the lab-to-home block had a hole that proved nothing about the sender (item 7 of 2026-11-21) | the exception is retired |
| AI mode did not ask about the campaign again after waiting | a campaign stage and the model on the GPU together | asked again before jobs are paused and before the model starts |

Open: any program on the gateway, the games container included, can reach the
buttons' service on localhost and tie it up with idle connections (only the
buttons; SSH and the idle stop still work). After the wired ports close
(ADR-0013), a node can still send straight to a house device. Pull requests 15 and
28 proposed fixes for the two; each is to be redone in a simpler form.

## 2026-12-21: found by the dry run

The dry run of the fixes above showed two changes on the gateway that were not
part of them, and the alerts showed a node that was fine as unavailable.

| Finding | Risk | Fix |
|---|---|---|
| The gateway was still sending ICMP redirects, about 12,400 in the 25 hours since its last restart. The setting of 2026-12-13 was written to `/etc/sysctl.conf`, which Ubuntu 26.04 does not read when it starts, and as `default`, which does not reach a card that is already up | a machine that follows one sends its traffic straight to the home router, around the gateway's filter. No node did: ufw makes each ignore redirects, and none held a redirected route | the settings have a file of their own in `/etc/sysctl.d`, and name the gateway's cards |
| Slurm kept node2's drain reason and its time after a reboot that had worked, so the "unavailable for 3 days" alert fired from 2026-12-16 while the node was idle | an alert that is always on hides the next real one | the time counts only while the node is drained, down or failing |
| AI mode took silence from Slurm for an answer: a paused job was marked gone or resumed, and a new start emptied the list of paused jobs | research stays frozen with nothing left to resume it | as in gaming mode: a job stays on the list until Slurm says it runs, a new start is refused while one is paused, and the model does not start on a guess that no job runs |

## Traps worth knowing

1. **Docker publishes around ufw.** Bind every published port to an address.
2. **Tailscale accepts on `tailscale0` before ufw**, for input and forwarding.
   Control tailnet access with ACLs, or keep Tailscale off hosts whose
   firewall must decide.
3. **sshd: first value wins**, so a drop-in that must win needs a low number.
4. **Actions logs of a public repo are public.** Values from a `.env` or an
   inventory are not masked unless you mask them.
5. **NFS v4.2 clients do not need rpcbind**; only the server's port 2049 matters.
6. **Move dependencies before removing a path**, and make the change script
   refuse to run over the path it removes.
7. **Ubuntu 26.04 ships sudo-rs as `sudo`**, which does not honour Ansible's
   prompt option; point `ansible_become_exe` at the classic `sudo.ws`.
8. **Ubuntu Pro's ESM sources outrank every other repository** (apt priority
   510). A package that also comes from its vendor's repository installs from
   ESM, often years older, unless that repository is pinned higher.
9. **`get_url` reports a change in check mode** for a file already in place,
   unless it is given the file's checksum.
10. **Jinja reads `{#` as a comment**, also inside a shell script:
    `${#array[@]}` breaks the template. Render templates in CI, not only on
    the machines.
11. **A systemd service has no `$HOME`.** Tools that keep a cache or config
    there (restic, pip, git) need it set explicitly.
12. **A task delegated to another host keeps the first host's variables.** A
    connection setting written with `{{ inventory_hostname }}` names the wrong
    machine. Full runs hid it by reusing a connection that was already open.
13. **Turning off a key on the server does not untrust it on the clients.** A
    client that still lists a host's old key accepts a forgery made with it:
    clean `known_hosts` too.
14. **Docker gives a container 10 seconds to stop.** A database needs more
    (`stop_grace_period`), and a restart policy is not proof of a restart:
    check what is running after a reboot.
15. **Docker on a router.** By default Docker sets the forwarding policy and
    adds firewall rules. On the gateway it runs with `iptables`, `ip6tables`
    and `ip-forward` off and no bridge; containers use the host's network.
16. **A suspended Slurm job keeps its memory, and a requeued suspended job is
    held.** With no swap for jobs, suspending frees nothing; requeueing a
    suspended job leaves it on hold until `scontrol release`.
17. **Pause only jobs nobody else manages.** The research campaign's
    dispatcher cancels any of its jobs it finds suspended or requeued.
18. **A frozen process wakes with its timers expired.** A 120 s step timeout
    fired when a paused training job resumed; a pause looks like a hang.
19. **Files from a root-only build folder stay root-only in the image.** The
    unprivileged container could not read its own menu; the image makes its
    files readable (`chmod -R a+rX`).
20. **Slurm keeps a drain reason after an undrain** if jobs ran during the
    drain: compare the reason, not only the state, before undoing a drain. It can
    keep it after a reboot too: a reason alone does not mean the node is out of use.
21. **A container's shared memory is 64 MB unless set.** Emulators keep the
    console's memory there: Dolphin died with a bus error on a Wii game until
    the games container got `shm_size: 2g`.
22. **A distribution's package can be built wrong for its own libraries.**
    Ubuntu 26.04's Dolphin is linked at fixed addresses, so it and Qt disagree
    on where each signal is ("signal not found"): menus opened but no button
    did anything, and games stalled at "Starting". A menu opening is no proof
    that clicks work; read the program's own output. Dolphin is now built from
    source, and the build checks for the fault.
23. **In bash 5.2 and later, `&` in `${var//pattern/replacement}` means the
    matched text.** Escaping a name for markup with `${n//</&lt;}` gave
    `<lt;`; write `\&lt;`. Escaping `&` itself happened to come out right,
    which hid it. zenity reads its progress text as markup and silently skips
    a line that is not valid, so the window would have shown no progress for a
    game with `<` in its name (found 2026-12-02, before any such game existed).
24. **A container that can make input devices cannot necessarily use them.**
    Sunshine made a virtual controller for each stream through `/dev/uinput`,
    but games read controllers from `/dev/input`, which the container did not
    have: keyboard and mouse worked (the display reads those on the host) and
    no controller ever did. Giving it all of `/dev/input` would have let it read
    the gateway's own keyboard; a udev rule gives it only Sunshine's devices.
    And `udevadm verify` warns that systemd is dropping device ownership by
    non-system groups: the devices now belong to a system group of their own.
25. **A runner that registers inside its own container loses the
    registration when the container is recreated.** The SkyBot runner keeps
    its registration in a file in the container, not in a volume, so
    `docker compose up -d` after an `.env` change had to register it again,
    and the token it registers with had stopped working (when is not known)
    without anyone noticing. Before recreating a runner, check where its registration
    lives and that its token still works.
26. **A systemd path unit that fires too often stops for good.** Its service's
    start limit (5 starts in 10 seconds) fails the path unit too, and nothing
    starts it again. Two writers must not share one: whoever can flood it takes
    the other's away. Shown with systemd in a test container (2026-12-21).
27. **A sysctl can be written, read back correctly, and still do nothing.**
    Ubuntu 26.04 does not read `/etc/sysctl.conf` at boot (`systemd-analyze
    cat-config sysctl.d` shows what it does read), and `net.ipv4.conf.default.*`
    only reaches cards that appear afterwards. Use a file in `/etc/sysctl.d`,
    name the card, and check the card's own value after a restart.
