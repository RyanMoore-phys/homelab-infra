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
