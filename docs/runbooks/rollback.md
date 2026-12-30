# Rollback

Every manual change of 2026-11-21 left a backup next to it.

| Change | Undo |
|---|---|
| SSH hardening | `sudo rm /etc/ssh/sshd_config.d/00-hardening.conf && sudo systemctl reload ssh` |
| `from=` key limits | restore `~/.ssh/authorized_keys.bak-from-20261121` (root's on the gateway) |
| Removed keys | restore `~/.ssh/authorized_keys.bak-20261121` |
| Gateway firewall | `sudo ufw status numbered`, then `sudo ufw delete <n>` for the rule with the matching comment; full copy in `/root/ufw.bak-20261121` |
| Node firewall (lab trust) | `sudo ufw delete` the rule commented `lab trust 2026-11-21` |
| Slurm | restore `/etc/slurm/slurm.conf.bak-20261121`, then `sudo scontrol reconfigure` on the controller |
| Monitoring ports | restore `docker-compose.yml.bak-20261121b` (or `...-20261121` for the first change), then `docker compose up -d grafana prometheus` |
| Prometheus targets | restore `prometheus.yml.bak-20261121b`, then `docker compose restart prometheus` |
| Wiki binding | restore `~/stack/compose.yml.bak-20261121b`, then `docker compose up -d caddy` |
| Gateway publishing | `sudo tailscale serve --https=443 off`, `sudo tailscale serve --https=8443 off` |
| Owner SSH config | restore `~/.ssh/config.bak-20261121b` |
| Gateway in Slurm and the NFS export | the Undo section of [add-gateway-to-slurm.md](add-gateway-to-slurm.md) |
| Any file the `slurm` role wrote | Ansible keeps a timestamped copy next to it (`slurm.conf.<date>~`) |

Changes of 2026-12-14 ([ADR-0014](../decisions/0014-ai-mode-on-the-gpu-gateway.md)):

| Change | Undo |
|---|---|
| AI mode on the gateway (the switch, its timer and request watcher, the gateway, the server unit, the bridge, `ai`) | `sudo homelab-ai off`; `sudo systemctl disable --now homelab-ai-gateway homelab-ai-request.path homelab-ai-tick.timer`; take the gateway out of the `ai` group and the play out of `site.yml`; then remove `/usr/local/sbin/homelab-ai*`, `/usr/local/bin/ai`, `/usr/local/bin/homelab-ai-bridge`, `/usr/local/lib/homelab-ai-gateway.py`, `/etc/systemd/system/homelab-ai-*`, `/etc/homelab-ai`, `/etc/tmpfiles.d/homelab-ai.conf`, `/etc/logrotate.d/homelab-ai`, and `sudo systemctl daemon-reload` |
| llama.cpp built on the gateway | `sudo rm -r /opt/homelab-ai /var/lib/homelab-ai`; the build tools (`build-essential`, `cmake`, `git`) were already installed |
| The users `llm` and `aigw`, the group `ai-clients` | `sudo userdel llm && sudo userdel aigw && sudo groupdel ai-clients` |
| The temp drive in `/etc/fstab` | remove its line (mount point `/mnt/temp_drive`) and `sudo umount /mnt/temp_drive`; the models and `ai-logs` on it stay |
| The conversation log | `/mnt/temp_drive/ai-logs` (the owner's records; delete only on purpose) |
| SkyBot's campaign data on the temp drive (2026-12-14) | `/mnt/temp_drive/archive/workspace-experiments/` mirrors the gateway's `/workspace/experiments`: `sudo rsync -a /mnt/temp_drive/archive/workspace-experiments/ /workspace/experiments/` puts it back (about 36 GB). The deleted dry-run, pilot and pre-flight files cannot be restored; the lists are beside it (`move.tsv`, `delete.tsv`, `trees.txt`). Delete only on purpose |
| A laptop's key for the AI (`command:` in authorized_keys, 2026-12-14) | delete its entry and apply; the template change itself renders every existing key as before |
| Qwen4 at 4-bit, tuned, memory as shares of the RAM (2026-12-20) | revert the commit and apply; the 3-bit file was deleted, so download `Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf` (15.5 GB, SHA-256 in the reverted entry) from the same repository into the temp drive first; a single tuning flag comes off by deleting it from the model's `args` |
| The 7B model on the SSD; a model the server cannot read refused; a failed start says why (2026-12-20) | revert the commit and apply; then `sudo rm` the 7B copy in `/var/lib/homelab-ai/models/qwen-r1-7b/` (4.7 GB). The 7B then cannot load again until its file on the temp drive is readable by the server's user |
| Model files on the SSD (2026-12-14) | remove `ssd: true` from the model in `roles/ai/defaults/main.yml`, apply, then `sudo rm -r /var/lib/homelab-ai/models`; the originals stay on the temp drive |
| The first design's API key and TCP settings (removed the same day) | not to be restored: nothing reads them |
| Gaming mode refuses while AI mode is on | remove the `GPU_LOCK` and `AI_ACTIVE` lines from `roles/gaming/templates/homelab-gaming.j2` and `gaming_ai_active_file` from its defaults, then apply with `--tags gaming` |

With Ansible, a rollback is a revert commit followed by a deploy in `apply`
mode; use `--check` first to see exactly what will change back.

The roles only add: removing a role from `site.yml` leaves what it installed
running. To switch off a service a role set up, after the revert:

| Service | Switch off |
|---|---|
| Nightly backups (all four) | `sudo systemctl disable --now homelab-backup.timer` |
| Backup servers (node1, node2) | `sudo systemctl disable --now restic-rest-server homelab-backup-prune.timer homelab-backup-verify.timer`; the repositories stay in `/srv/restic` |
| Alertmanager (node1) | `docker compose -f /srv/monitoring/alertmanager/docker-compose.yml down`, then remove the `alerting` block from the training repository's `prometheus.yml` |
| ntfy and the watchdog (gateway) | `sudo systemctl disable --now ntfy homelab-watchdog.timer`, then `sudo tailscale serve --https=8444 off` |
| ntfy's version pin (gateway) | `sudo rm /etc/apt/preferences.d/ntfy` (apt then prefers Ubuntu Pro's older build again) |

Changes of 2026-11-30 ([ADR-0011](../decisions/0011-no-rsa-in-what-the-lab-trusts.md)):

| Change | Undo |
|---|---|
| SSH offers and accepts no RSA | remove the `HostKeyAlgorithms` and `PubkeyAcceptedAlgorithms` lines from `ssh_hardening_settings` (both the role's defaults and `playbooks/group_vars/all.yml`), then deploy |
| Old RSA host keys removed from `known_hosts` | each file has a copy beside it, `known_hosts.bak-20261130` (laptop, each machine's admin account, and the runner's `homelab-runner/private/`, where Ansible's copy is `known_hosts.*~`) |
| apt refuses signing keys under RSA-3072 | `sudo rm /etc/apt/apt.conf.d/50homelab-signing-keys`, after removing the task from `auto_updates` |
| Kubernetes repository removed | add it back from pkgs.k8s.io's instructions, after relaxing `auto_updates_min_signing_key` on purpose (its key is RSA-2048) and taking it off `auto_updates_retired_sources` |
| Images pinned by digest; Prometheus's two-minute stop grace period (node1) | restore `~/skybot-monitor/docker-compose.yml.bak-20261130` or `~/stack/compose.yml.bak-20261130`, then `docker compose up -d` |
| Per-host `HostKeyAlias` in the inventories | not to be undone: the shared `{{ inventory_hostname }}` form checks the wrong host key on delegated tasks |

Changes of 2026-12-01 ([ADR-0012](../decisions/0012-gaming-mode-on-the-gpu-gateway.md)):

| Change | Undo |
|---|---|
| Gaming mode on the gateway (the switch, its units, Docker, the games image) | `sudo homelab-gaming off`; disable `homelab-gaming-request.path`, `homelab-gaming-tick.timer` and `homelab-gaming-control.service`; take the gateway out of the `gaming` group and the play out of `site.yml`; `sudo docker image rm homelab/gaming:current`; `sudo apt purge docker.io docker-compose-v2 docker-buildx nvidia-container-toolkit` |
| SysRq keys off | `sudo rm /etc/sysctl.d/60-homelab-gaming.conf && sudo sysctl --system` |
| The games share and its export | stop gaming mode and RomM; on the gateway and node1 `sudo umount /srv/games` and remove its line from `/etc/fstab`; remove the `games` entry from `nfs_exports`; then on the NFS server `sudo rm /etc/exports.d/games.exports && sudo exportfs -ra` (the role only adds: deploying without the entry leaves the share exported). The files stay in `/srv/games` |
| RomM | `cd /srv/romm && sudo docker compose down` (`-v` also deletes its database); take node1 out of `games_library` |
| RomM without a password (2026-12-29) | empty `romm_signin_users` and apply on node1 (RomM's login page is back); disable the `homelab` account under RomM's Administration; `sudo rm -r /srv/romm/signin`. The gateway's rule: empty `router_published_only`, then `sudo systemctl disable --now homelab-guard` (stopping it removes its table) and remove `/etc/nftables.d/homelab-guard.nft` and the unit |
| Published ports 8445 (RomM) and 8446 (Start/Stop) | remove them from `router_tailscale_serve`, then on the gateway `sudo tailscale serve --https=8445 off` and `--https=8446 off` (the role only adds) |
| The Gaming dashboard | delete `homelab-gaming.json` from the dashboards folder on node1 |
| The GamingLeftJobsSuspended alert | remove the rule and its tests, then deploy the monitoring host |
| Game copies on the gateway's SSD (2026-12-02) | `gaming_copies_gb: 0` in the gaming role's defaults, then apply: it unmounts the copies' file system and deletes its 30 GB file; games play from the share |
| One key each for the SkyBot collector and runner, RunPod key off root (2026-12-03) | the inventory's backup `hosts.yml.bak-20261203-retire` (and `hosts.ci.yml.…`, copied to the runner), then apply the gateway; on node1, in `~/skybot-monitor` and `~/skybot-runner`, restore `.env.bak-20261203-keys` and `docker-compose.yml.bak-20261203-keys`, then `docker compose up -d`. The deleted keys (RunPod, `skybot-runner`, `node1 deploy key`, node2's two) cannot be restored: make new ones |
| The gateway's way out moved to its one wired port (2026-12-13) | network file: on the gateway, `sudo cp -a /root/netplan.bak-20261213/. /etc/netplan/ && sudo netplan apply` (the Wi-Fi profiles are in its `removed-wifi-profiles/`; `nmcli radio wifi on`); router: restore `inventory/hosts.yml.bak-20261213-wired` (and `hosts.ci.yml.…`), empty `router_forward_from`, then apply the gateway (the role only adds: `ufw route delete` the three per-node rules on `<wired port>`) |
| The lab's own WireGuard network (2026-12-14, ADR-0013 step 1) | on each machine: `sudo rm /etc/netplan/60-lab-mesh.yaml && sudo netplan apply`, then `sudo ip link delete wg-lab` if it is still there, and `sudo ufw delete` the three `lab network from …` rules (`sudo ufw status numbered`); the key `/etc/wireguard/lab.key` can stay. In the repo: take the `Lab network (WireGuard)` play out of `site.yml`; the inventory without the public keys is `hosts.yml.bak-20261214-pubkeys` (and `hosts.ci.yml.…`, copied to the runner) |
| Lab trust over the lab network, and the tailnet's way into it (2026-12-14, ADR-0013 step 2a) | on each machine `sudo ufw status numbered`, then `sudo ufw delete` the rule commented `lab trust over the lab network`; on the gateway also the routed rule `tailscale0` → `wg-lab`. Offered routes: set `router_tailscale_routes` back to the old range alone and apply the gateway (or `sudo tailscale set --advertise-routes=<old range>`); remove the new route in Tailscale's admin console |
| The lab moved onto its own network (ADR-0013 step 2b, [runbook](lab-network-cutover.md)) | part B: drain Slurm, stop RomM, unmount the shared storage, restore the inventory copies `hosts.yml.bak-<date>-pre2b` (and the CI one), `make apply`, restart slurmctld, put back the `*.bak-<date>-2b` copies of the hand-made files on node1 and the gateway. Part C, per node: `sudo rm -f /etc/netplan/*.yaml && sudo cp -a /root/netplan.bak-2c/. /etc/netplan/ && sudo netplan apply` (the 10-minute timer does this by itself if the change is not confirmed) |
| The games container's own stop request (2026-12-21) | gaming mode off; on the gateway `sudo systemctl disable --now homelab-gaming-container-request.path` and remove it and its `.service` from `/etc/systemd/system`; revert the commit and apply, then `sudo systemctl restart homelab-gaming-request.path` |
| The other fixes of 2026-12-21 (array tasks in gaming mode, the campaign check in AI mode, the games share's folders, the NFS and SSH key checks, the private-data guard, `ai` 0.1.4) | revert the commit and apply; nothing else is left on a machine. Turn gaming mode off first: the older switch does not know `675_3`-style job names |
| The lab-to-home exception for Tailscale's port retired (2026-12-21) | revert the commit and apply the gateway: the role adds the rule again above the deny |
| The gateway sends no ICMP redirects, kept over restarts (2026-12-21) | `sudo rm /etc/sysctl.d/60-homelab-router.conf` on the gateway, then revert the commit; the values last until the next restart. Forwarding stays on: ufw and Tailscale set it too |
| The "node unavailable" metric and AI mode's list of paused jobs (2026-12-21) | revert the commit and apply; turn AI mode off first and check that `sudo homelab-ai status` lists no paused job |
| Runs that keep going beside a game (2026-12-24) | nothing to undo to stop using it: plain Start pauses as before. To remove it, turn gaming mode off, revert the commit and apply on the gateway and node1 |
| Gaming mode's graphics-memory check (2026-12-24) | `gaming_gpu_memory_needed_mb: 0` in the inventory and apply turns it off; or revert the commit and apply |
| kubelet stopped on skybot, node1 and node2 (2026-12-14) | take `kubelet` off `auto_updates_retired_services`, apply, then on each `sudo systemctl enable --now kubelet` (it fails every 10 s again until a cluster exists) |
| The gateway's old hand-made `wg0` tunnel retired (2026-12-14) | `sudo cp -a /root/wireguard.bak-20261214/wg0.conf /etc/wireguard/ && sudo systemctl enable wg-quick@wg0`. It never worked (a broken line in its file) and uses the lab network's port: fix both before starting it |
| node2's brain mirror retired (2026-12-03) | trust a new node2 key for the admin account on the gateway (from node2), point `MAIN_SSH_KEYFILE` in `~/skybot-brain-mirror/brain_mirror.env` at it, then `sudo systemctl enable --now skybot-brain-mirror.timer` |
| SSH accepts only post-quantum key exchange (2026-12-03) | remove the `KexAlgorithms` line from `roles/ssh_hardening/defaults/main.yml` and apply; sshd reloads with OpenSSH's defaults |
| The games container's `/dev/uhid`, the back-to-menu watcher, Dolphin's `AbortOnPanicAlert` (2026-12-15) | `/dev/uhid`: take its line out of the compose file's devices and of the uinput udev rule, the by-path line out of the controllers rule, `uhid` out of the modules-load file, then apply (Sunshine then makes Xbox pads again, which have no motion). The watcher: remove its line from the entrypoint and its build step from the Dockerfile, then apply. Dolphin: `AbortOnPanicAlert = False` in its settings on the games share |
| Controller mappings for every emulator (2026-12-15) | on the games share, in the games' home: put back each `*.bak-homelab-controls` beside its file (Dolphin's `WiimoteNew.ini` and `GCPadNew.ini`, RetroArch's `retroarch.cfg`, PCSX2's `PCSX2.ini`, melonDS's `melonDS.toml`, Mupen64Plus's `mupen64plus.cfg`), delete `retroarch/autoconfig/udev/homelab-sunshine-pad.cfg`; leave `homelab-controls-v1` so they are not installed again, or remove the role's controller block and rebuild the image |
| Controllers from a stream reach the games (2026-12-02) | remove `/dev/input` and `/run/udev`, `device_cgroup_rules` and the device group from `roles/gaming/templates/compose.yml.j2`, the controller rule task from `container.yml` (then `sudo rm /etc/udev/rules.d/61-homelab-gaming-controllers.rules`), and put `gaming_group` back in the uinput rule; apply, then start gaming mode again |
| The display's fixed 1080p60 monitor (2026-12-02) | remove the two `ConnectedMonitor` and `CustomEDID` lines from `roles/gaming/templates/xorg.conf.j2` and the task that copies `edid-1080p60.bin`, apply, and start gaming mode again; the display then needs a monitor plugged in |
| The games library read-only in the games container (2026-12-02) | remove the `{{ gaming_games_share }}/library:/games/library:ro` line from `roles/gaming/templates/compose.yml.j2`, apply, and start gaming mode again |
| Sunshine's folder in a fixed-size file system (2026-12-02) | gaming mode off; take the four Sunshine file-system tasks out of `roles/gaming/tasks/container.yml`; on the gateway `sudo umount /var/lib/homelab-gaming/sunshine`, remove its line from `/etc/fstab`, `sudo rmdir` the folder and rename `sunshine.before-fixed-size` back (owner 1500, mode 0700; if it was deleted, mount `sunshine.img` elsewhere and copy the files out), then delete `sunshine.img` |
| The games share exported `async` to the gateway (2026-12-02) | `sync` again on the gateway's line of the `games` export in the inventory, then deploy the NFS server (it runs `exportfs -ra`; mounts carry on) |
| Dolphin's Esc stopping at once, and its Background Input (2026-12-02) | Dolphin's Config window (Interface: Confirm on Stop) and its Controllers window (Background Input), or restore `~/.config/dolphin-emu/Dolphin.ini.bak-20261202-stop` in the games share's home |
| Dolphin's shader settings (2026-12-02) | Dolphin's Graphics window, or restore `~/.config/dolphin-emu/GFX.ini.bak-20261202` in the games share's home |
