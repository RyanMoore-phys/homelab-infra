# Architecture decision records

Short records of decisions that shaped this lab: the context, what was
decided, what it costs, and what was rejected. Format after Michael Nygard.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-ansible-as-source-of-truth.md) | Ansible is the single source of truth for host configuration | Accepted |
| [0002](0002-tailscale-only-ingress.md) | Tailscale is the only way in; the gateway is the normal path, node clients are a fallback | Accepted |
| [0003](0003-explicit-binds-and-gateway-published-uis.md) | Bind container ports explicitly; publish web UIs from the gateway | Accepted |
| [0004](0004-flat-trusted-lab-segmented-at-the-gateway.md) | Lab nodes trust each other; segmentation is enforced at the gateway | Replaced by 0013 (being built) |
| [0005](0005-self-hosted-runner-on-a-public-repo.md) | A self-hosted runner on a public repo, behind dispatch + environment gates | Accepted |
| [0006](0006-services-are-not-slurm-jobs.md) | Long-running services are not Slurm jobs | Accepted |
| [0007](0007-gateway-joins-slurm.md) | The gateway joins Slurm, uncapped, with its GPU and the NFS share | Accepted |
| [0008](0008-unattended-patching-and-drained-reboots.md) | Unattended patching, including outside repositories; nodes reboot through Slurm after their jobs | Accepted |
| [0009](0009-alerting-through-self-hosted-ntfy.md) | Alerts reach the phone through a self-hosted ntfy on the gateway, with a watchdog for monitoring itself | Accepted |
| [0010](0010-backups-inside-the-lab.md) | Backups stay inside the lab: append-only restic repositories on node1 and node2, every machine on two, restores tested monthly | Accepted |
| [0011](0011-no-rsa-in-what-the-lab-trusts.md) | Nothing the lab trusts depends on RSA: SSH offers and accepts none, apt refuses signing keys under RSA-3072, container images are pinned by digest | Accepted |
| [0012](0012-gaming-mode-on-the-gpu-gateway.md) | Gaming mode lends the gateway's GPU to a locked-down games container: research paused and logged, everything a TV box can reach unprivileged, the box itself limited by a tailnet rule | Accepted |
| [0013](0013-the-lab-talks-only-over-its-own-wireguard-network.md) | The lab talks only over its own WireGuard network: the house network and its router are not trusted, each wired port carries only WireGuard, the gateway stays the filter and the only way out | Accepted, being built |
| [0014](0014-ai-mode-on-the-gpu-gateway.md) | AI mode lends the gateway's GPU to a local model, reached only over SSH: research drained and given back; the server and its gateway have no network; tools run on the person's own machine and every action waits for their yes; every turn logged | Accepted |
| [0015](0015-a-raspberry-pi-zero-2-w-as-the-tv-box.md) | The TV box becomes a Raspberry Pi Zero 2 W running the desktop Moonlight on its console, so Switch controllers arrive whole: every button, a Joy-Con pair as one controller, and motion | Proposed |
