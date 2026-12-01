# Threat model

## Assets

The owner's personal devices, the lab's data (shared simulation data on
NFS, research notebooks, the training project's runs), its backups, the hosts
themselves, and the credentials that reach them: the owner's SSH key, the
automation keys, the backup and alert secrets made on the machines, and the
GitHub and Tailscale accounts.

## Protected against

| Threat | Control |
|---|---|
| Scanning and brute force from the internet | Nothing listens on the internet: no port forwards, UPnP off; SSH is keys only |
| Losing remote access when one machine fails | Remote traffic goes through the gateway first; each node's own tailnet address is a fallback ([ADR-0002](../decisions/0002-tailscale-only-ingress.md)) |
| A stolen automation key | `from=` limits: each key works only from the one lab address that uses it |
| Password guessing on SSH | Password and keyboard-interactive login are off on every machine |
| A compromised lab machine attacking the home network | The gateway drops new lab → home connections |
| Unauthenticated dashboards (Prometheus has no login) | Bound to localhost; Grafana (login) published by the gateway over HTTPS |
| A pull request running code on the self-hosted runner | The runner's job-started hook refuses every job except the owner's manual `deploy.yml` on main, including workflows a pull request adds; fork pull requests wait for approval; CI keeps this repository's self-hosted workflows dispatch-only |
| Secrets or addresses leaking through this public repo | Gitignored inventory, nothing private in GitHub (the runner's key and inventory are mounted on node1), gitleaks over full history, a private-data guard, masked deploy logs |
| Unpatched packages or kernels | Unattended upgrades everywhere, Tailscale and Docker CE included; nodes reboot through Slurm after their running jobs when an update needs it; the gateway's reboots are the owner's, shown by `make patch-status` ([patching](../patching.md)) |
| A lab node reaching the boundary host's Slurm daemon | The gateway admits slurmd traffic from the controller only |
| A runaway Slurm job starving the router | `MemSpecLimit` keeps 2 GB for the gateway's own work; cgroups kill a job that outgrows its request |
| A failure nobody notices (a machine down, a disk filling, patching stuck, a failed backup) | 19 alert rules, each unit-tested, reach the owner's phone; the gateway reports when the monitoring itself goes quiet ([ADR-0009](../decisions/0009-alerting-through-self-hosted-ntfy.md)) |
| A dead disk, a mistake, or ransomware on one machine | Nightly encrypted backups of every machine to another machine; the servers are append-only, so a client cannot delete or rewrite its backups, and its login reaches only its own repository; restores are tested monthly ([ADR-0010](../decisions/0010-backups-inside-the-lab.md)) |
| Alerts read by others, or forged | ntfy denies everything by default: the owner reads with a login, Alertmanager and the watchdog publish with tokens; it is reached only from node1 and over the tailnet |
| RSA being broken | No SSH host or login key is RSA, and no client trusts one; apt refuses signing keys under RSA-3072; container images are pinned by digest, so a forged registry certificate cannot change them ([ADR-0011](../decisions/0011-no-rsa-in-what-the-lab-trusts.md)) |

## Accepted, knowingly

| Risk | Why accepted | What would close it |
|---|---|---|
| Lab machines trust each other completely | NFS, Slurm and MPI need many dynamic ports | VLANs / more trust zones |
| The lab can open connections to tailnet devices | Tailscale's `ts-forward` accepts them before ufw | Tailscale ACL (roadmap) |
| Tailnet devices reach every lab port through the subnet route | the tailnet holds only the owner's devices | ACL limiting the route to SSH and HTTPS (roadmap) |
| Each node is also directly reachable over the tailnet, and its firewall does not filter that traffic | the tailnet holds only the owner's devices; it keeps access when the gateway is down | Tailscale ACLs (roadmap) |
| The admin account has password-free sudo on every machine, and CI logs in as it | unattended deploys; owner's choice over a separate account (2026-11-22) | automation keys pinned with `from=`; a dedicated `deploy` user with limited sudo would narrow it |
| The boundary host runs batch jobs as the submitting user, and holds the munge key | the lab has one user, the owner ([ADR-0007](../decisions/0007-gateway-joins-slurm.md)) | revisit before anyone else gets Slurm access |
| Every backup is in the same building | the owner keeps data inside the lab ([ADR-0010](../decisions/0010-backups-inside-the-lab.md)) | an off-site copy (a USB drive receiving `restic copy`, kept elsewhere) |
| Backup logins travel in plain HTTP on the lab | the lab network is trusted; data is encrypted on the client, and a login can only add | TLS on rest-server |
| If the gateway is down, no alert can be sent (ntfy and the watchdog run on it) | it is the one always-on machine that is not the monitoring host | a second notification path outside the lab |
| Two schedulers share the gateway: work outside Slurm is invisible to it (an out-of-memory risk) | its training workload is not yet a Slurm job | drain the gateway before a large GPU stage; submit that work through Slurm |
| A quantum computer would break Ed25519, ECDSA and Curve25519 as well as RSA | no post-quantum logins or signatures exist yet in OpenSSH, Tailscale or apt; SSH's and the gateway's web pages' key exchange already is post-quantum, so recorded traffic stays private | vendor updates, which install themselves ([ADR-0011](../decisions/0011-no-rsa-in-what-the-lab-trusts.md)) |
| Choosing a new image or package version trusts the web's certificate system once, and it includes RSA-2048 authorities | it is how every vendor publishes | pin the digest at the moment of choosing, as the running images are |
| The monitoring collector skips host-key checking when it connects to the gateway | it was built for cloud hosts that reuse addresses | pin the gateway's Ed25519 key in its image |

## Out of scope

Physical access, the ISP router's firmware, and the Tailscale and GitHub
accounts themselves. Protect those accounts with MFA; for Tailscale also turn
on device approval and Tailnet Lock.
