# ai: the homelab's local AI from a terminal

One file (`homelab_ai.py`, Python standard library) that talks to AI mode on the
gateway over SSH ([ADR-0014](../docs/decisions/0014-ai-mode-on-the-gpu-gateway.md)).
Install on a machine that is on the tailnet:

```bash
curl -fsSLO https://raw.githubusercontent.com/RyanMoore-phys/homelab-infra/main/client/install.sh
sh install.sh --host <login>@<gateway> --key
```

Then follow the printed step, and see the [AI mode runbook](../docs/runbooks/ai-mode.md)
for use, adding and removing machines, and the log. The gateway gets the same file
from the `ai` role. `pyproject.toml` also allows `pipx install`.
