# Alerting

How an alert reaches the phone, what each alert means, and what to do. The
design and its trade-offs are in
[ADR-0009](../decisions/0009-alerting-through-self-hosted-ntfy.md).

```
Prometheus (node1) ──rules──► Alertmanager (node1) ──webhook + token──► ntfy (gateway, lab address)
                                                                          │
   homelab-watchdog.timer (gateway) ── reads homelab-heartbeat ───────────┤
                                     └─ posts to homelab-alerts ──────────┤
                                                                          ▼
                              phone ◄── tailscale serve, HTTPS 8444 ── ntfy
                                ▲
                  ntfy.sh (wake-up only: message ID, no text)
```

## Where things are

| What | Where |
|---|---|
| Alert rules and their tests | `roles/alerting/files/rules/` (deployed to `/srv/monitoring/rules/` on node1) |
| Alertmanager config | `roles/alerting/templates/alertmanager.yml.j2` (rendered to `/srv/monitoring/alertmanager/` on node1) |
| ntfy config and accounts | `roles/ntfy` (gateway: `/etc/ntfy/server.yml`, `/var/lib/ntfy/user.db`) |
| Service tokens | `/etc/ntfy/alertmanager.token`, `/etc/ntfy/watchdog.token` on the gateway, root-only; Alertmanager's copy is `/srv/monitoring/alertmanager/ntfy_token` on node1 |
| Watchdog | `/usr/local/sbin/homelab-watchdog`, `homelab-watchdog.timer`, state in `/var/lib/homelab-watchdog/state` (gateway) |

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:50c07376b3228157b4dc64a5711adb7a39b1ffe95dd271f4b0d339fdc264b71e -->

## Webhook transport

Alertmanager sends its publish token and alert body by HTTP inside the lab’s
WireGuard tunnel. Move the gateway’s ntfy listener to its WireGuard address
before deploying Alertmanager; use [Part B of the cutover](lab-network-cutover.md#part-b).
The role refuses the old wired inventory. The monitoring host’s Docker
firewall also drops traffic to the ntfy webhook endpoint if the route leaves
through another interface. Alertmanager does not follow webhook redirects.
The phone still uses the gateway’s tailnet HTTPS endpoint.

Run `make check` before applying. After the approved apply, check that a test
alert reaches the phone and that the gateway receives heartbeats. If this
installation previously sent webhooks over the shared wire, rotate the
Alertmanager token using the steps below after confirming the cutover.

## Phone setup (once)

<!-- /coderabbit-ai-generated:v1 -->
1. Install the ntfy app. In its settings, add the server
   `https://<gateway's tailnet name>:8444`. The phone must be on the tailnet.
2. Make the owner's read login on the gateway, then type its password:
   `sudo ntfy user add <name>`, then
   `sudo ntfy access <name> homelab-alerts read-only`.
3. In the app, sign in to that server and subscribe to `homelab-alerts`.
   Do not subscribe to `homelab-heartbeat`: it carries a message every 5
   minutes.

## The alerts

Critical alerts arrive at high priority. Every alert is sent again every 12 h
while it lasts, and a "Resolved" message follows when it clears.

| Alert | Fires when | First look |
|---|---|---|
| ExporterDown | a machine's node exporter has not answered for 5 min (critical) | Is the machine up (`ping`, `ssh`)? If it is, `systemctl status prometheus-node-exporter` |
| DiskAlmostFull | a real file system is under 10 % free for 15 min (critical) | `df -h`, then `du -xh --max-depth=1 <mount> \| sort -h` |
| DiskWillFill | under 15 % free and on course to fill within 24 h | the same; look for a growing log or run directory |
| RebootOverdue | an update has needed a reboot for 8 days | Nodes: is the node drained for a long job, or did the weekly reboot fail (`journalctl -u reboot-when-drained`)? Gateway: the owner reboots it |
| SecurityUpdatesStuck | security updates pending for 3 days | `sudo unattended-upgrade --dry-run -d`; a held package or a dpkg prompt |
| UnattendedUpgradesNotRunning | no unattended-upgrades run for 2 days | `systemctl list-timers apt-daily-upgrade.timer` |
| SlurmNodeDown | Slurm sees a node down, failing or not responding for 15 min (critical) | `sinfo -R`; `systemctl status slurmd` on the node |
| SlurmDrainStuck | a node has been unavailable to Slurm for 3 days | `sinfo -R` for the reason; `scontrol update nodename=<n> state=resume` once fixed |
| NFSShareMissing | a client of the NFS export does not have it mounted, for 10 min (critical) | `findmnt /srv/openmc`; `sudo mount /srv/openmc`; is skybot up? |
| CertificateExpiring | a tailnet HTTPS certificate has under 14 days left | `tailscale serve status`; renewal is automatic, so look at `tailscaled`'s log |
| CertificateUnreadable | the gateway could not read a certificate for 2 days | `systemctl status homelab-tls-metrics` |
| GPUHot | the gateway's GPU is above 85 °C for 10 min | `nvidia-smi`; fans, airflow, a stuck process |
| Monitoring is down | no heartbeat reached the gateway in 15 min (sent by the watchdog, not by Alertmanager) | Is node1 up? `docker ps` there: are `prometheus` and `alertmanager` running? |

## Everyday tasks

**Silence an alert** (planned work): on node1,
`docker exec alertmanager amtool --alertmanager.url=http://localhost:9093 silence add alertname=<name> instance=<instance> --duration=2h --comment="<why>"`.
List silences with `silence query`, and end one with `silence expire <id>`.

**See what is firing:** on node1,
`docker exec alertmanager amtool --alertmanager.url=http://localhost:9093 alert query`.

**Add or change a rule:**
1. Edit `roles/alerting/files/rules/homelab.yml`.
2. Add a case to `homelab_test.yml` that fires and one that stays quiet.
3. Run `make rules`.
4. Deploy. Prometheus reloads the rules itself.

**Rotate a service token:**
1. On the gateway, `sudo ntfy token list <account>` and
   `sudo ntfy token remove <account> <token>`.
2. Delete `/etc/ntfy/<account>.token`.
3. Deploy. The role makes a new token and copies Alertmanager's to node1.

## When alerts do not arrive

1. **Did Alertmanager send it?** On node1,
   `docker exec alertmanager wget -qO- http://localhost:9093/metrics | grep alertmanager_notifications`.
   `failed_total` should be 0. `docker logs alertmanager` gives the reason.
2. **Did ntfy accept it?** On the gateway, `journalctl -u ntfy`. A 401 or 403
   means a token or access grant is wrong: deploy again.
3. **The message arrived but reads as raw JSON.** The installed ntfy does not
   have the `alertmanager` template. Run `apt-cache policy ntfy`: the
   installed version must come from `archive.ntfy.sh` and be at least
   `ntfy_min_version`. See the pin in `/etc/apt/preferences.d/ntfy`.
4. **Nothing on the phone at all.** Check that the phone is on the tailnet and
   signed in to the server, and that it is subscribed to `homelab-alerts`.
   "Not authorized to read this topic" means the login has no password or no
   read access (Phone setup, step 2).

## An alert opens an empty topic

Connect the phone to the tailnet, open the private HTTPS server on port 8444 in its browser, and sign in with the owner's existing reader account. Select the same server and `homelab-alerts` topic in the app. Compare a message sent within the last day; the server retains 24 hours.

From another tailnet client, `/v1/health` should return 200. An anonymous request to `/homelab-alerts/json?poll=1&since=all` should be refused. On the gateway, count cached alerts without printing their text:

```sh
sudo python3 -c "import sqlite3; db = sqlite3.connect('file:/var/cache/ntfy/cache.db?mode=ro', uri=True); print(db.execute('SELECT COUNT(*), MAX(time) FROM messages WHERE topic=?', ('homelab-alerts',)).fetchone())"
```

If the signed-in phone browser shows the cached alerts, compare the native app's server URL, port, topic and selected user, then refresh the topic. If both clients on the phone fail, check its tailnet connection and reader grant first. Keep credentials on the phone.
