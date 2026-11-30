# ADR-0010: Backups stay inside the lab, append-only, on two machines

**Status:** Accepted · 2026-11-24

## Context
Nothing in the lab was backed up. Data that existed once:
* the gateway's `/workspace` (the training project's runs and brain state);
* node0's shared simulation data, research notebooks, game world and Slurm
  controller state;
* node1's dashboards, job board and campaign databases, and metric history;
* node2's evaluation data.

The owner has no machine outside the lab and chose to keep backups inside it
(2026-11-23). node1 and node2 have the most free disk (535 and 630 GB).

## Decision
* **Repository servers: node1 and node2** (the `backup_servers` group,
  `roles/backup_server`).
  * Each runs Ubuntu's `restic-rest-server` package, with its own hardened
    systemd unit, on its lab address.
  * It runs in **append-only** mode, with **private repositories**: one per
    client machine, reachable only with that machine's login.
* **Every machine backs up to every server except itself** (`roles/backup`),
  nightly, at the lowest CPU and disk priority:
  * the gateway and node0 back up to both servers;
  * node1 backs up to node2, and node2 to node1.
  Every copy is on a different machine from its source.
* **What is backed up:**
  * on every machine, `/etc`, `/root` and the admin's home;
  * on some, their data as well (`backup_paths` in the inventory).

  Caches, virtual environments, conda installations and anything downloaded
  again are excluded. Live SQLite databases are copied with SQLite's online
  backup first.
* **Secrets are made on the server.** Each server generates every client's
  login and repository password, keeps them root-only, and hands them to the
  client at deploy time without logging them. Neither the repository nor the
  inventory holds any.
* **Maintenance runs on the server, never through rest-server.**
  * Weekly: forget and prune (7 daily, 4 weekly, 6 monthly snapshots), then
    check each repository's structure.
  * Monthly: re-read a different twelfth of every repository's data. Then
    restore one client's latest snapshot in full, with `--verify`, rotating
    through the clients.
* **Every step reports, and alerts when it stops working:**
  * a failed backup;
  * no success in 36 hours;
  * a machine that is not backed up;
  * failed maintenance;
  * no passed restore test in 35 days;
  * an overdue structure check.

## Rationale
* **Append-only protects against the client.** A compromised machine, a wrong
  `rm`, or ransomware on a client can add garbage, but cannot delete or encrypt
  what is already stored. Only the server's own maintenance, which a client
  cannot start, removes anything.
* **Direct backups to two servers, not a copy between them.** This was planned
  first as a nightly `restic copy` from one server to the other. Two
  independent backups give the same coverage, with two advantages:
  * no machine needs every repository's password;
  * damage to one copy cannot be copied into the other.

  The cost is a second nightly run on the gateway and node0. It is
  incremental after the first.
* **`restore --verify` instead of a checksum list.** restic hashes every
  file's content when it reads the original. Restoring and verifying compares
  the restored file with those hashes, end to end, without hashing about
  60 GB every night to keep a separate list.
* **Restore tests run on the server.** It is a different machine from the
  source. It already holds the repository and its password, which pruning
  needs anyway. The test runs as the service account, so the repository's
  files keep one owner.

## Rejected
* **A cloud bucket.** It is the usual off-site copy, but the owner chose to
  keep data inside the lab, with no outside account.
* **rsync or snapshots of the file systems.** No deduplication, no
  encryption, and a client that can write there can also delete there.
* **One repository shared by every machine.** Smaller in total, but any
  machine could read every other machine's backups.
* **TLS to rest-server.** The lab network is trusted
  ([ADR-0004](0004-flat-trusted-lab-segmented-at-the-gateway.md)). The data is
  encrypted and authenticated by restic before it leaves the client, so TLS
  would protect only the login, and the login cannot delete anything.

## Consequences
* **One building.** Every copy is in the same place. This protects against:
  * a failed disk or a dead machine;
  * mistakes;
  * a compromised client.

  It does not protect against fire, theft or a power surge that takes several
  machines. An off-site copy, such as a USB drive receiving `restic copy`
  monthly and kept elsewhere, is the first thing to add if that matters. It
  would need the repository passwords, which the runbook shows how to save.
* **Not point-in-time.** Files are read one after another while the machines
  work, so a file being written can be caught mid-change. The live databases
  are copied consistently first. Prometheus's open block and write-ahead log
  are excluded, so its last two hours of metrics are not backed up.
* **Each server is a single point for its repositories.** Losing node2 loses
  repository A. Its clients' data is still on their own disks, and the
  gateway's and node0's is also on node1. A rebuilt server starts empty, and
  its clients' next nightly backups refill it.
* **Plain HTTP on the lab.** Anyone on the lab network who can watch the
  traffic sees a client's login. With it they could add snapshots to that
  client's repository, but not read, change or delete any.
