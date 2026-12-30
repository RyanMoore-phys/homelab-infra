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
| A compromised TV or streaming box reaching the lab | It may join the tailnet only under a tag limited to Sunshine's ports on the gateway; pairing needs a PIN typed on the gateway; it cannot start gaming mode (the container it reaches may only ask to stop, 2026-12-21); what it reaches runs unprivileged in a container; the kernel's SysRq keys are off ([ADR-0012](../decisions/0012-gaming-mode-on-the-gpu-gateway.md)) |
| Gaming pausing research by mistake | Campaign stages and jobs are never touched; every paused job is logged and checked; an alert if jobs stay suspended after gaming ends |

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
| A quantum computer would break Ed25519, ECDSA and Curve25519 as well as RSA | recorded traffic stays private where key exchange is post-quantum: SSH (only post-quantum hybrids accepted, 2026-12-03), the gateway's web pages, and the tailnet between devices that both run Tailscale 1.106 or later; logins and signatures have no post-quantum replacement on Ubuntu 26.04 yet (OpenSSH 10.6's hybrid ML-DSA keys are newer than its 10.2), nor in apt or Tailscale's node keys | vendor updates, which install themselves ([ADR-0011](../decisions/0011-no-rsa-in-what-the-lab-trusts.md)); the owner's devices need their Tailscale apps kept current |
| Choosing a new image or package version trusts the web's certificate system once, and it includes RSA-2048 authorities | it is how every vendor publishes | pin the digest at the moment of choosing, as the running images are |
| The monitoring collector skips host-key checking when it connects to the gateway | it was built for cloud hosts that reuse addresses | pin the gateway's Ed25519 key in its image |
| Moonlight pairs with RSA-2048 certificates | the stream travels inside Tailscale (WireGuard); pairing needs a PIN typed on the gateway | Sunshine moving to modern keys |
| Docker and Xorg run on the gateway (the router) while gaming | one GPU; Docker cannot touch the firewall or routing; the container is unprivileged; Xorg is not on the network | a second machine with a GPU for games |
| The games container can write to two folders on the gateway's disk | each is a fixed-size file system with nothing runnable on it: game copies (30 GB) and Sunshine's folder (64 MB, 2026-12-02), so a compromised Sunshine cannot fill the gateway's disk | — |
| The games container can still fill two places it writes to: the stop-request folder on the gateway's `/run` (memory, 3 GB) and the games share, which is the NFS server's system disk, shared with research | filling either is an outage, not access; the container is unprivileged, the games library is read-only in it (2026-12-02), and only the owner's devices and tagged TV boxes reach Sunshine | a small fixed-size memory file system for the request folder; a quota or a file system of its own for the games share |
| The games container sees the gateway's input devices (`/dev/input`, read-only) and may open input devices | games read controllers directly; file permissions decide which it can open: a udev rule gives only Sunshine's virtual controllers to its device group, and the gateway's own keyboard and mouse stay root's (tested: "Permission denied", 2026-12-02); it can list the devices and read udev's device data | a controller pass-through that hands the container only the devices Sunshine made |
| The gateway's writes to the games share are answered before they reach the server's disk (`async`) | with `sync` each small save write waited for the busy hard disk (45 ms), and Brawl's first save took 19 minutes (2026-12-02); only the games share, only for the gateway | a crash or power cut of the server can lose the last seconds of saves (the share is backed up nightly); an SSD for the games share would allow `sync` again |
| The Start/Stop token sits in the dashboard file on node1 | readable by its owner and Grafana only; it can only switch gaming on or off | a newer Grafana's server-side actions |
| RomM asks the owner's own devices for no password (2026-12-29) | the owner asked for it; Tailscale already proves whose device it is; TV boxes, other people, the lab's machines and the games container still get the login page | an unlocked, stolen laptop or phone could change or delete games until it is removed from the tailnet; empty `romm_signin_users` |
| A research run paused by gaming may not repeat a same-seed run exactly | the switch logs it; the owner chose suspending over requeueing | requeue every job (throws away progress) |
| The tailnet rule for a TV box is not in place yet | no TV box is on the tailnet; only the owner's devices are | apply it ([gaming runbook](../runbooks/gaming.md#a-tv-box-on-the-tailnet)) before a box joins |

## Out of scope

Physical access, the ISP router's firmware, and the Tailscale and GitHub
accounts themselves. Protect those accounts with MFA; for Tailscale also turn
on device approval and Tailnet Lock.
