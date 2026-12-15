# AGENTS.md: working on this repository

Instructions for AI coding agents, and a checklist for people. Read this
before changing anything. The README says what the lab is; this says how to
change it without breaking it or leaking it.

## What this is

Ansible configuration for a four-machine homelab:
* a Linux gateway that routes the lab, sends alerts and runs Slurm jobs on its
  GPU;
* three nodes: an NFS server and Slurm controller (node0), monitoring and
  runners (node1), and compute (node2).

Ansible is the source of truth
([ADR-0001](docs/decisions/0001-ansible-as-source-of-truth.md)). Every
decision with a trade-off has an ADR in `docs/decisions/`, and every
procedure has a runbook in `docs/runbooks/`.

## Rules that are never bent

1. **The repository is public. Nothing private goes in it:**
   * no real IP addresses, interface names, logins, emails, tailnet names,
     SSH keys, tokens or passwords;
   * examples use the documentation ranges `192.0.2.0/24` (lab) and
     `198.51.100.0/24` (home);
   * real values live only in the gitignored `inventory/hosts.yml` (and
     `hosts.ci.yml` for the runner).

   `scripts/check-private-data.sh` and gitleaks enforce this. Never weaken,
   skip or allow-list them to get a change through.
2. **Service secrets are made on the machine that issues them** (ntfy
   tokens, backup logins and passwords). They are copied with `slurp`, and
   every task that touches them has `no_log: true`. Never print, log or
   commit one, and never move one into the inventory.
3. **Nothing changes on a machine without the owner's approval.** Dry run
   first (`make check`) and show the diff, then apply only after a clear yes.
   Approval covers that change, not the next one.
4. **No commits, branches or pushes unless the owner asks.** The owner
   pushes.
5. **Keep it explainable.** This repository is shown in interviews.
   * Prefer a small change the owner can explain over a clever one.
   * Ask before adding a new service, tool or dependency.
   * Write down the "why" in the ADR or the runbook.

## How a change is made

```bash
make setup                 # once: pinned Ansible, linters, collections in .venv
make test                  # what CI runs: guards, lint, syntax, script templates, alert rule tests
make check LIMIT=node2     # dry run against the real machines; read the diff
make apply LIMIT=node2     # only after the owner approves
make check                 # afterwards: expect changed=0 on every machine
make patch-status          # read-only: reboots and updates waiting
```

1. Change the role or the inventory.
2. Run `make test`.
3. Run `make check` on the affected machines, and show the owner the diff.
4. Apply, after the owner approves.
5. Test the live result both ways: the path that must work, and the path that
   must be refused.
6. Record the result in `docs/verification.md`. Update the README and the
   docs the change touches (see "Documentation").

`make check` and `make apply` need SSH to the machines, which only the
owner's laptop and the runner on node1 have. Deploys from CI are manual and
approved (`deploy.yml`, [ADR-0005](docs/decisions/0005-self-hosted-runner-on-a-public-repo.md)).
After changing `inventory/hosts.ci.yml`, copy it to the runner
([self-hosted-runner runbook](docs/runbooks/self-hosted-runner.md)).

## How the roles are written

* **Roles only add.** Removing something from a list does not remove it
  from the machine. To retire something, use the explicit lists
  (`firewall_rules_absent`, `node_exporter_retire_units`,
  `authorized_keys_retired`) or a removal task,
  and say so in the rollback runbook.
* **Check mode must not fail on a first run.** A task that needs something
  an earlier task installs is guarded with
  `when: not (ansible_check_mode and <that task> is changed)`. A handler for a
  service that may not exist yet carries the same guard.
* **Idempotent, and proven so.** After an apply, `make check` must show
  `changed=0`. A task that always reports a change hides real drift: fix it
  (for `get_url`, give a `checksum`).
* **Scripts are templates.** Shell scripts in `roles/*/templates/` are
  rendered and shellchecked by `make scripts`. In Jinja, `{#` starts a
  comment, so avoid `${#array[@]}`.
* **Timers, not cron.** Each job is a `.service` and `.timer` pair, with a
  `# Managed by Ansible (<role> role)` header.
* **Status is a metric.** Roles report their state as `.prom` files in
  `node_exporter_textfile_dir`, written atomically (temp file, then `mv`).
* **Every alert has a test.** A rule goes in
  `roles/alerting/files/rules/homelab.yml`, with a case in `homelab_test.yml`
  that fires and one that stays quiet. Run `make rules`.
* **Shared values live in `playbooks/group_vars/all.yml`.** Ansible reads
  `group_vars` only beside the inventory or the playbook. It wins over role
  defaults: `ssh_hardening_settings` is in both, kept identical.
* **No RSA, images by digest** ([ADR-0011](docs/decisions/0011-no-rsa-in-what-the-lab-trusts.md)).
  New keys are Ed25519. An apt repository must sign with RSA-3072 or
  stronger, or apt refuses it. A container image is written
  `name:tag@sha256:<digest>`; an upgrade changes both.
* **Gaming mode** ([ADR-0012](docs/decisions/0012-gaming-mode-on-the-gpu-gateway.md)).
  Everything a streaming device can reach runs in the games container as
  uid 1500 with no capabilities; Docker on the gateway manages no network.
  Gaming mode never pauses a job the research campaign manages (`sw_*`).
  Controllers: every controller becomes one virtual Switch Pro pad and every
  emulator is mapped for it; read [controllers](docs/gaming-controllers.md)
  before changing a mapping, and measure with `scripts/gaming-pad-readout.py`
  (give the owner time to get ready before a `watch`). The next step is the
  TV box ([ADR-0015](docs/decisions/0015-a-raspberry-pi-zero-2-w-as-the-tv-box.md),
  [runbook](docs/runbooks/tv-pi-zero.md)).
* **AI mode** ([ADR-0014](docs/decisions/0014-ai-mode-on-the-gpu-gateway.md)).
  The model server (`llm`) and the gateway (`aigw`) have no network at all
  (`PrivateNetwork`), only Unix sockets; devices reach the gateway over SSH. No
  web page, no TCP port, no API key. The model's tools run in `ai` on the
  person's machine, and every action waits for their yes; keep it that way.
  AI mode drains and waits (or requeues), never suspends. It and gaming mode
  refuse while the other is on.

## Common tasks

| Task | Where |
|---|---|
| Add a machine | the inventory (copy a node's shape from `inventory/hosts.example.yml`), then deploy everything: Slurm, NFS exports, scrape targets and backups all follow from the inventory; [backup runbook](docs/runbooks/backup-restore.md#adding-a-machine) |
| Open a port | that host's `firewall_rules` in the inventory, with a `comment` (no apostrophes: ufw rejects them); then the port matrix in `docs/network.md` |
| Publish a web UI to the tailnet | `router_tailscale_serve` on the gateway; bind the service to its lab address, never `0.0.0.0` ([ADR-0003](docs/decisions/0003-explicit-binds-and-gateway-published-uis.md)) |
| Back up more data | that host's `backup_paths`, `backup_excludes` or `backup_sqlite` |
| Add an alert | the rule and its test (above); [alerting runbook](docs/runbooks/alerting.md) |
| Restore a file | [backup runbook](docs/runbooks/backup-restore.md) |
| Undo a change | [rollback runbook](docs/runbooks/rollback.md) |

## Documentation

| Kind | File | Rule |
|---|---|---|
| Decision with a trade-off | `docs/decisions/NNNN-*.md`, plus its row in `docs/decisions/README.md` | Context, Decision, Rationale, Rejected, Consequences; numbered in the order decided |
| Procedure | `docs/runbooks/*.md` | exact commands, as run |
| Evidence | `docs/verification.md` | a dated row per control: what was run, what came back, both paths |
| Finding | `docs/security/hardening-log.md` | finding, risk, fix; general lessons go under "Traps worth knowing" |
| Incident | `docs/postmortems/` | blameless, with a UTC timeline from records |
| Risk accepted | `docs/security/threat-model.md` | why it is accepted, and what would close it |
| What the owner does by hand | README, "Maintenance" | |

Further rules:
* **Diagrams are Mermaid,** in the colours of
  [the diagram conventions](docs/architecture.md#diagram-conventions). Check
  that a changed diagram renders before calling it done.
* **Write what is true now, from the machines.** Read the live state (`ss`,
  `ufw status`, `systemctl`) before describing it, and date measurements.
* **No internal plan or phase numbers** in the docs. Plain words, short
  sentences.

## Traps already paid for

Each of these cost a failed change. Details are in the
[hardening log](docs/security/hardening-log.md#traps-worth-knowing).
* Docker publishes ports around ufw, and Tailscale accepts on `tailscale0`
  before ufw.
* sshd keeps the first value it reads, so the hardening drop-in is `00-`.
* Ubuntu 26.04's `sudo` is sudo-rs, which ignores Ansible's password
  prompt; the nodes' become uses `sudo.ws` (`ansible_become_exe`).
* Ubuntu Pro's ESM sources outrank other repositories: pin a vendor
  repository you rely on.
* A systemd service has no `$HOME`.
* A container reaches its own host from its Docker bridge address, not the
  host's lab address.
* On a network that overlaps the lab's range, the subnet route loses: reach
  the nodes by jumping through the gateway (`ProxyJump`).
* A task delegated to another host keeps the first host's variables, so the
  nodes' `HostKeyAlias` is written per host, never with
  `{{ inventory_hostname }}`.
* Turning a key off on a server does not untrust it on clients: clean
  `known_hosts` too.
* Docker gives a container 10 seconds to stop; a database needs
  `stop_grace_period`. After a reboot, check what is running, not the
  restart policy.
* Docker on a router manages forwarding unless told not to; on the gateway it
  runs with no firewall management and no bridge.
* A suspended Slurm job keeps its memory; a requeued suspended job is held
  until released.
* Files copied from a root-only build folder stay root-only in the image: an
  unprivileged container cannot read them.
