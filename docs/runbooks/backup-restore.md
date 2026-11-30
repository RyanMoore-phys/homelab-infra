# Backups and restores

What is backed up where, how to get a file or a whole machine back, and how
the backups are tested. The design and its limits are in
[ADR-0010](../decisions/0010-backups-inside-the-lab.md).

```
gateway ──┬──► node1  (repository server B)      node1 ──► node2
node0  ───┤                                       node2 ──► node1
          └──► node2  (repository server A)
```

Every machine backs up nightly (01:30-02:30 UTC, lowest priority) to every
repository server except itself.

## Where things are

| What | Where |
|---|---|
| Repositories | `/srv/restic/<client>/` on node1 and node2, owned by `restic-rest-server` |
| Each client's secrets | `/etc/restic-rest-server/clients/<client>.{rest,repo}-password` on each server (made there; root only, the repository password also readable by the service) |
| A client's settings | `/etc/restic/<server>.env` and `<server>.password` (root only), `paths`, `excludes`, `sqlite.list` |
| Scripts | `homelab-backup` (nightly), `homelab-backup-sqlite`, `homelab-restic` (any restic command with one repository's settings); on the servers, `homelab-backup-server` |
| Timers | `homelab-backup.timer` (every machine); `homelab-backup-prune.timer` (Sundays 12:00 UTC) and `homelab-backup-verify.timer` (first Sunday, 14:00 UTC) on the servers |
| Logs | `journalctl -u homelab-backup` (clients); `journalctl -u homelab-backup-prune -u homelab-backup-verify` (servers) |
| Metrics | `homelab_backup.prom` and `homelab_backup_server.prom` in the node exporter's textfile directory; the alerts are in the [alerting runbook](alerting.md) |

## Everyday tasks

All as root (`sudo -i`) on the machine named.

**Back up now** (any machine):
`systemctl start homelab-backup`, then `journalctl -u homelab-backup -f`.

**List a machine's snapshots** (on that machine):
`homelab-restic node2 snapshots`. Use the other server's name for the other
copy.

**Get one file or folder back** (on that machine), into a separate folder
first, never straight over the original:
```bash
homelab-restic node2 restore latest --target /var/tmp/restore --include /etc/hostname
homelab-restic node2 restore <snapshot-id> --target /var/tmp/restore --include /home/<admin>/notes
homelab-restic node2 dump latest /etc/hostname     # print one file
```
Then copy what you need into place and delete `/var/tmp/restore`.

**Compare two snapshots:** `homelab-restic node2 diff <id-1> <id-2>`.

## A machine that is gone

**Its data, on a repository server**, without the machine:
```bash
c=skybot   # the lost machine
runuser -u restic-rest-server -- env RESTIC_REPOSITORY=/srv/restic/$c \
  RESTIC_PASSWORD_FILE=/etc/restic-rest-server/clients/$c.repo-password \
  restic --no-cache restore latest --target /var/tmp/restore-$c
```
Files restored this way belong to `restic-rest-server`. Move them with
`rsync -a --chown` as needed.

**The machine itself, rebuilt:**
1. Reinstall Ubuntu, add the owner's key and the host key as for any new
   machine, and deploy. The deploy gives it its old logins and passwords
   again, from the servers.
2. `homelab-restic <server> snapshots`, then restore its data paths into
   `/var/tmp/restore`.
3. Copy the data into place, and check it before starting services that
   use it.

`/etc` is backed up for reference. Restoring it wholesale over a fresh
install would bring back the old machine's host keys and its configuration,
and fight with Ansible. Take single files from it.

**A repository server that is gone:** its clients still have their data, and
the gateway and node0 also have it on the other server. Rebuild the server
and deploy: the role makes new, empty repositories with new secrets. Then
deploy every client so it picks them up. The next nightly backup fills them
again; the history on the lost server is gone.

## Tests

**Automatic, monthly (first Sunday):**
* every repository re-reads a twelfth of its data (`check --read-data-subset`,
  a different twelfth each month);
* then one client's latest snapshot is restored in full, as the service
  account, into `/var/tmp/homelab-restore-test`, with `--verify`, which
  compares every restored file with the hash taken from the original at
  backup time. It needs that snapshot's size plus 20 GB free, or it records
  exit code 28 and does not start. The client changes each month.

Run either by hand: `systemctl start homelab-backup-verify` (or
`homelab-backup-prune`) on a server. The two cannot run at the same time.

**By hand, quarterly** (record each in [verification](../verification.md)):
1. **Grafana from backup:**
   1. On node1, restore Grafana's database copy
      (`/var/lib/homelab-backup/sqlite/...grafana.db`) to `/var/tmp/restore`.
   2. Start a throwaway Grafana on it:
      `docker run --rm -p 127.0.0.1:3999:3000 -v /var/tmp/restore/...:/var/lib/grafana grafana/grafana`.
   3. Log in through an SSH tunnel, and check that the dashboards are there.
2. **The game world:** restore `/opt/minecraft` from node0's snapshot to
   `/var/tmp/restore`, and start the server there on another port, briefly.

## Keeping the repository passwords outside the lab (optional)

Each repository password exists on its client and its server. Both machines
would have to be lost for a password to be lost, and then that copy of the
data is gone too. A copy outside the lab matters once the repositories are
also copied outside it (ADR-0010, Consequences). To save them, on node1 and
node2:
```bash
sudo grep -H . /etc/restic-rest-server/clients/*.repo-password
```
Store each line in a password manager, then clear the terminal.

## Adding a machine

Add it to the inventory, with any `backup_paths`, `backup_excludes` and
`backup_sqlite` it needs, and deploy. `site.yml` sets up the servers first:
they make the new machine's secrets and repository. The machine then picks
them up and backs up from the next night. Until it is deployed,
`BackupNotSetUp` fires for it.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success |
| 1 | restic failed (see the log) |
| 3 | some files could not be read; the snapshot was made without them |
| 10 | no repository (the server role has not made it) |
| 11 | the repository is locked (maintenance running, or a stale lock) |
| 12 | wrong password |
| 20 | a live database could not be copied; the rest was backed up |
| 21 | restore test: nothing was restored |
| 28 | restore test: not enough free disk to try |
