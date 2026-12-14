# AI mode

The gateway lends its GPU and memory to a local language model
([ADR-0014](../decisions/0014-ai-mode-on-the-gpu-gateway.md)). The model server
can reach no network but the gateway's own; nothing it does needs the internet.
`<gateway>` below is the gateway's tailnet name.

## Turn it on and off

```bash
ai on            # from a machine with `ai` and SSH to the gateway; or on the gateway itself
ai on --now      # requeue the research jobs running there instead of waiting for them
ai mode          # what AI mode is doing
ai off
```

On the gateway, the same switch is `sudo homelab-ai on|off|status|models`.

What `on` does:
1. It refuses while gaming mode, a research campaign stage or a campaign job
   (`sw_*`) is on the gateway.
2. It checks the model's files against their published SHA-256. The first time
   takes a few minutes for 37 GB on the spinning disk.
3. It drains the gateway in Slurm and waits for the running jobs to end
   (`ai mode` lists them), or requeues them with `--now`.
4. It starts the server. Loading takes a minute or two, then `ai status` answers.

It stops by itself after 30 minutes without a request. The research jobs then
start again by themselves.

## Talk to it

**From the gateway** (keyboard and screen, or SSH): `ai "question"`, or `ai` for
a conversation. Nothing to set up: the owner's account is in `ai-clients`.

**From another tailnet machine** (Python 3.8 or later, nothing to install):

```bash
scp <gateway>:/usr/local/bin/ai ~/bin/ai
mkdir -p ~/.config/homelab-ai && chmod 700 ~/.config/homelab-ai
ssh <gateway> sudo cat /etc/homelab-ai/api-key   # copy it into the file below
```

```bash
# ~/.config/homelab-ai/env (chmod 600)
AI_URL=https://<gateway>:8447
AI_KEY=<the key>
AI_SSH=<gateway>
```

Then:

```bash
ai "explain this error"            # one question; the answer streams
ai                                 # a conversation: /reset forgets, /exit ends
git diff | ai "review this"        # piped text goes with the question
ai --effort off "quick question"   # off, low (default), high, xhigh: how much it thinks first
ai --think "hard question"         # show its thinking, dimmed
ai status
```

If HTTPS fails with a certificate error on a python.org Python on macOS, run its
"Install Certificates.command" once, or set `AI_CA_FILE`.

**In a browser**: `https://<gateway>:8447/`. Open the settings and paste the API
key. Conversations stay in that browser.

**From Odysseus**: Settings, add an OpenAI-compatible provider:
* base URL `https://<gateway>:8447/v1`;
* API key: the key;
* the model is listed under its name (`qwen4-35b-a3b`).

## Without the internet
The AI needs none. Tailscale needs the internet for logins and new devices:
* devices that stay switched on at home keep reaching the gateway;
* a device that reboots during an outage may not, until the internet is back;
* the gateway's own keyboard always works: `ai` there.

Details: ADR-0014.

## Add a model
1. Download its GGUF file(s) into `/mnt/temp_drive/models/<name>/`, from the
   official publisher or a widely used quantizer, and note each file's published
   SHA-256 (Hugging Face shows it per file).
2. Add an entry to `ai_models` in `roles/ai/defaults/main.yml`:
   * `name`, `file` and `sha256`;
   * `extra_files` for any other file;
   * `args` for its llama-server options.
3. `make test`, `make check LIMIT=<gateway>`, then apply.
4. `ai on <name>`.

## Tune it
* **Memory:** llama.cpp sizes the GPU/RAM split itself (`--fit`, on by default).
  To force it, add `--n-cpu-moe <n>` to the model's `args`: the experts of the
  first `n` layers stay in RAM. Raise `n` if the GPU runs out of memory; lower
  it for speed.
* **Context:** `--ctx-size` (32768 by default here).
* **Speed:** measure with `ai --effort off "Count from 1 to 200"`; the server's
  log gives the tokens per second.

## Upgrade llama.cpp
Change `ai_llama_release`, `ai_llama_commit` and the chat page's `ai_llama_ui_url`
and `ai_llama_ui_sha256` together.
* The commit is the release's `target_commitish` on GitHub.
* The SHA-256 is the release asset's `digest`.

The next apply builds the new release beside the old one and points
`/opt/homelab-ai/current` at it. To go back, point the defaults at the old
release and apply.

## When something goes wrong
| Symptom | Look at |
|---|---|
| `on` refused | the reason it printed; `sudo homelab-ai status`; `/var/log/homelab-ai.log` |
| Waits for ever | `ai mode` lists the jobs it waits for; `ai on --now` requeues them |
| The server stopped | `journalctl -u homelab-ai-server@<model>`; AI mode turned itself off and the log says why |
| Out of GPU memory at load | add `--n-cpu-moe 32` (or higher) to the model's `args` |
| `ai`: the server refused the key | the key in `~/.config/homelab-ai/env` against `/etc/homelab-ai/api-key` |
| `ai`: cannot reach | AI mode is off or still loading (`ai mode`) |
| "does NOT match its published SHA-256" | the file is damaged or not the published one: download it again |
