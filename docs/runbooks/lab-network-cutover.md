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

## Part B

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

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:ac921803e606d1344566f417cf7d0dbd187dc05c42f76e67890b60cc58dce9c1 -->

One step at a time, each with its own dry run:
1. **The gateway first:** dnsmasq answers on both ports, the gateway forwards
   and masquerades the nodes' lab-network addresses beside their wired ones.
2. **Each node, one at a time,** with `lab_mesh_gateway: main` for it: its peer
   for the gateway carries the default route and DNS. The wired port keeps
   its address and connected route so WireGuard can reach its peers. The node
   drops IP traffic leaving that port unless WireGuard marked it and it is
   addressed to a configured peer's tunnel port. The filter covers host and
   forwarded traffic and loads at boot with UFW. ARP still resolves peers.
   The installer's netplan file is kept beside it as a dated copy. Before
   applying, on the node:
   ```bash
   sudo cp -a /etc/netplan /root/netplan.bak-2c
   sudo systemd-run --on-active=10min --unit=lab-net-rollback \
     sh -ec 'rm -f /etc/systemd/system/ufw.service.d/lab-wired-egress.conf; systemctl daemon-reload
       if test -x /etc/ufw/lab-wired-egress; then /etc/ufw/lab-wired-egress remove; fi
       rm -f /etc/netplan/*.yaml; cp -a /root/netplan.bak-2c/. /etc/netplan/; netplan apply'
   ```
   Then `make apply LIMIT=<node>`. Check SSH by the node's lab-network address
   and tailnet name, `resolvectl query github.com`, an HTTPS fetch on the node,
   and current lab WireGuard handshakes. Also check that a known reachable
   home LAN service cannot be reached directly over the wired interface and
   that the drop counter increases (`sudo iptables -t mangle -nvL lab-wired-egress`).
   Only then run `sudo systemctl stop lab-net-rollback.timer`. If the laptop
   loses the node, wait for the timer to remove the filter and restore netplan.
3. **The gateway again:** dnsmasq on `wg-lab` only; it forwards only the
   lab-network addresses; it offers only the lab network's range on the tailnet
   (then remove the old route in Tailscale's admin console).
4. **Close the wire:** exports and keys accept only lab-network addresses; the
   old wired rules are retired (`firewall_rules_absent`, exact `ufw show added`
   text, on every machine); `firewall_docker_block_if` on the Docker host.
   Check from a house device (or the laptop with Tailscale off): nothing on any
   lab machine answers but WireGuard and Tailscale.

<!-- /coderabbit-ai-generated:v1 -->

## Undo

See [rollback](rollback.md): part B is undone by the pre-2b inventory copies and
the `*.bak-<date>-2b` files, then `make apply` and a remount; part C per node by
its rollback copy (`/root/netplan.bak-2c`).
