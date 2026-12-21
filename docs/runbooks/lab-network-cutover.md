# Moving the lab onto its own network (ADR-0013 step 2b)

The lab's encrypted network (`wg-lab`) is up and trusted (steps 1 and 2a). Step 2b
moves the lab onto it in two parts, each shown as a dry run and applied only on the
owner's yes:

* **Part B, move.** Every lab service and every client of one changes to the lab
  network's addresses: the shared storage, Slurm, monitoring and alerts, backups,
  the pages the gateway publishes on the tailnet, the keys limited by source, the
  nodes' `/etc/hosts`. The nodes still go out and ask for names over the wire.
  Needs a quiet lab: the shared storage is remounted and Slurm restarted.
* **Part C, close.** The nodes go out and ask for names through the gateway over
  the lab network, one node at a time under a rollback timer; then the gateway
  forwards only lab-network addresses, the old wired rules are retired, and
  Docker's published ports refuse the wire.

Nothing here prints or stores an address in this repository: the inventory
(untracked) holds them. Part B's inventory is `inventory/hosts.2b.yml` (and
`hosts.ci.2b.yml` for the CI runner), made from the live ones: every `lab_ip`
becomes the machine's `mesh_ip`, `lan_if` becomes `wg-lab`, `lab_cidr` the lab
network's range (the wire keeps its own name, `wire_cidr`; `home_cidr` is the
wire), keys and exports accept both addresses for the move, and the hand-made
NFS mounts are listed (`nfs_mounts`) so Ansible keeps them.

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:018a01fb29ad903b10f8d44e8fda6961790d0f281e0194b11651734368b2d27b -->

## Part B

The monitoring play checks that the monitoring host and every exporter target
are keyed members of `lab_mesh` and use their own `mesh_ip` as `lab_ip` before
it writes the scrape file. Add new exporters to the mesh before deploying their
scrape targets. Neither scrape job follows redirects.

On the monitoring host, check that `ip route get <exporter mesh_ip>` uses the lab
WireGuard interface for remote targets (the monitoring host's own address is
local). Finish Part C to remove the monitoring host's wired default route.

<!-- /coderabbit-ai-generated:v1 -->

**Before:** the owner picks the time.
1. Drain Slurm and let the running jobs finish (or requeue them, the owner's call):
   `sudo scontrol update nodename=ALL state=drain reason="ADR-0013 2b"` on the
   controller; wait until `squeue` is empty.
2. Gaming mode and AI mode off; the training campaign idle
   (`sudo homelab-gaming status`, `homelab-ai status`).
3. Keep copies of both live inventories (`*.bak-<date>-pre2b`).

**Move:**
1. Stop what holds the shared storage: RomM on node1
   (`cd /srv/romm && sudo docker compose stop`).
2. Unmount the shared storage on its clients: the gateway and node1
   `sudo umount /srv/games /srv/openmc`, node2 `sudo umount /srv/openmc`.
3. Make part B the live inventory (`cp inventory/hosts.2b.yml inventory/hosts.yml`).
4. `make apply`. Exports gain the lab-network addresses; the clients mount from
   the NFS server's; the node exporters, the GPU exporter, ntfy, the backup
   servers and RomM listen on theirs; Slurm's configuration, the scrape targets,
   Alertmanager's ntfy address, the backups' repository addresses and the
   gateway's published pages follow; RomM starts again.
5. Slurm: `sudo systemctl restart slurmctld` on the controller (a node's address
   is read at start); `scontrol show node` shows the lab-network addresses;
   `sudo scontrol update nodename=ALL state=resume`.
6. Files outside this repository, each copied first to `*.bak-<date>-2b`:
   * node1, `~/skybot-monitor/.env` (`MAIN_HOST`, `MC_HOST`) and
     `~/skybot-monitor/docker-compose.yml` (Grafana's published address);
     `~/stack/compose.yml` (the wiki's); `~/skybot-runner/.env` (`MAIN_HOST`,
     `MC_SERVER_TS_IP`, `POD_HOST`): the gateway's or skybot's lab-network
     address; then `docker compose up -d` in each folder and restart the runner.
   * The gateway, the admin's `~/.ssh/config`: the nodes' `HostName`.
   * The CI runner: part B's CI inventory into `~/homelab-runner/private/` and
     the container, and the gateway's host keys in its known-hosts file under
     the name `main` (the runner now checks the gateway by that name).
7. Check (all from the laptop over the tailnet unless said):
   * `make check`: nothing left to change.
   * On each client, `findmnt /srv/openmc` (and `/srv/games`): the NFS server's
     lab-network address; a file written on one is read on another.
   * `sinfo`: every node idle; a one-node `srun hostname` on each.
   * Prometheus: every target up; Grafana and the wiki and RomM through the
     gateway's tailnet pages; a test alert reaches the phone.
   * `ss -ltn` on each machine: nothing listens on its wired address any more
     except SSH, NFS and Slurm on all addresses, which the firewall limits.
   * The SkyBot collector and runner reach the gateway (their logs).

## Part C

One step at a time, each with its own dry run:
1. **The gateway first:** dnsmasq answers on both ports, the gateway forwards
   and masquerades the nodes' lab-network addresses beside their wired ones.
2. **Each node, one at a time,** with `lab_mesh_gateway: main` for it: its peer
   for the gateway carries the default route, the gateway is its name server,
   and its wired port keeps only its address (`00-wired.yaml.j2`; the
   installer's file is kept beside it as a dated copy). Before applying, on the
   node:
   ```bash
   sudo cp -a /etc/netplan /root/netplan.bak-2c
   sudo systemd-run --on-active=10min --unit=lab-net-rollback \
     sh -c 'rm -f /etc/netplan/*.yaml && cp -a /root/netplan.bak-2c/. /etc/netplan/ && netplan apply'
   ```
   then `make apply LIMIT=<node>`, then from the laptop: SSH by its lab-network
   address and by its tailnet name, `resolvectl query github.com` and an HTTPS
   fetch on the node, its Tailscale online. Only then
   `sudo systemctl stop lab-net-rollback.timer`. If the laptop loses the node,
   wait: the timer puts the old files back after ten minutes.
3. **The gateway again:** dnsmasq on `wg-lab` only; it forwards only the
   lab-network addresses; it offers only the lab network's range on the tailnet
   (then remove the old route in Tailscale's admin console).
4. **Close the wire:** exports and keys accept only lab-network addresses; the
   old wired rules are retired (`firewall_rules_absent`, exact `ufw show added`
   text, on every machine); `firewall_docker_block_if` on the Docker host.
   Check from a house device (or the laptop with Tailscale off): nothing on any
   lab machine answers but WireGuard and Tailscale.

## Undo

See [rollback](rollback.md): part B is undone by the pre-2b inventory copies and
the `*.bak-<date>-2b` files, then `make apply` and a remount; part C per node by
its rollback copy (`/root/netplan.bak-2c`).
