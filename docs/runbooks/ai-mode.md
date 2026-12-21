# AI mode

The gateway lends its GPU and memory to a local language model
([ADR-0014](../decisions/0014-ai-mode-on-the-gpu-gateway.md)). You use it from a
terminal with `ai`, from any machine that can SSH to the gateway. The model server
and the gateway have no network; every turn is logged on the models' disk.

## Add a laptop (or any machine)
Three steps, one of them on the laptop:

1. **Tailnet:** install Tailscale on the laptop and sign it in to the tailnet (the
   owner's account). The gateway is then reachable by its tailnet name.
2. **On the laptop**, one download and one command (Python 3.9+, ssh and curl, which
   macOS and Linux have; no sudo):

   ```bash
   curl -fsSLO https://raw.githubusercontent.com/RyanMoore-phys/homelab-infra/main/client/install.sh
   sh install.sh --host <login>@<gateway> --key
   ```

   It installs the single file `~/.local/share/homelab-ai/ai` as `~/.local/bin/ai`,
   puts `~/.local/bin` on PATH (a copy of the shell's start file is kept as
   `*.bak-homelab-ai`), writes `~/.config/homelab-ai/env`, makes `~/.ssh/homelab-ai`
   (a key for the AI alone) and prints the entry for step 3.
3. **On the admin machine** (this repository), add the printed entry to the gateway's
   `authorized_keys` in `inventory/hosts.yml`, then `make check LIMIT=<gateway>` and
   `make apply LIMIT=<gateway>`. The entry's `command:` locks the key to the AI
   (`command="/usr/local/bin/homelab-ai-bridge",restrict`): no shell, no forwarding,
   nothing but the AI. Optionally add `from: [<the laptop's tailnet address>]`.

Then `ai list` on the laptop. A machine whose own SSH key already reaches the gateway
(the owner's) can leave out `--key`. **Upgrade:** run `sh install.sh` again with the
same options. **Remove a laptop:** delete its entry and apply (the key files are
exclusive); on the laptop, delete `~/.local/share/homelab-ai`, `~/.local/bin/ai`,
`~/.config/homelab-ai` and `~/.ssh/homelab-ai*`.

The account named in `<login>` must be in `ai-clients` on the gateway (the owner's
is). The first connection accepts the gateway's host key; a changed one is refused.

## Use it

```bash
ai list                  # the models, and what AI mode is doing
ai qwen4-35b-a3b         # start it if needed, then talk to it in this folder
ai                       # talk to the model that is running
ai -p "question"         # one answer, then exit; piped text goes with it
git diff | ai -p "review this change"
ai status
ai off                   # or it stops by itself after 30 idle minutes
```

Options:
* `--effort off|low|high|xhigh`: how much it thinks first (default low);
* `--think`: show its thinking;
* `--now`: requeue the research jobs instead of waiting for them.

In a conversation, `/clear` forgets it and `/exit` (or Ctrl-D) ends it.

**Starting.** `ai <model>` asks before touching research:

```text
$ ai qwen4-35b-a3b
2 research job(s) are running on the gateway: 673_6 cue_ab, 672_8 cue_ab
Paused jobs keep their memory: about 6500 MB would be free and qwen4-35b-a3b needs about 10240 MB, so the
newest paused job would be requeued (it restarts from the beginning later).
[p]ause them until you exit, [w]ait for them to end, [r]equeue them now (they restart from the beginning), or [c]ancel? p
checking qwen4-35b-a3b's files against their published checksums (the first time takes a few minutes)
loading qwen4-35b-a3b (a minute or two)
qwen4-35b-a3b is ready
research job 672_8 (cue_ab): paused
research job 673_6 (cue_ab): requeued
qwen4-35b-a3b in /Users/you/homelab-infra. /clear forgets, /exit or Ctrl-D ends.
›
```

`--pause`, `--wait` and `--now` answer the question in advance.

**Ending.** AI mode lasts while an `ai` session uses it. When you leave (`/exit`,
Ctrl-D, Ctrl-C while it waits, or closing the terminal) and no other session holds
it, it ends at once: the server stops, paused jobs resume, requeued ones start
again, and the gateway takes jobs again. A session that vanishes without leaving (a
laptop closed, a dropped connection) is noticed at the next minute after 150
seconds without its hold. `ai <model> --keep` keeps it on after you leave, until
`ai off` or 30 idle minutes; while held, it also stops after 2 idle hours.

**What the AI may do.** In the folder you started `ai` in, it lists, reads and
searches files on its own. For anything else it stops and shows you exactly what
it wants:

```text
⏵ run_command: git log --oneline -5
  why: see the recent changes
  Allow? [y/N]
```

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:009245de92744f85269f9a9ecde145743fe18d78202129074a9a3ca6ce0fcec4 -->

Terminal control characters in model and tool output are shown as text so they
cannot change what the approval prompt displays. In a command preview, a line
break appears as `\n` and a literal backslash appears as `\\`. If you approve,
the original command runs.

<!-- /coderabbit-ai-generated:v1 -->

Say no, and you can tell it why. It never reads outside that folder. It asks
before reading anything that looks like a key or private values, and may not
change such files. It cannot fetch lab, tailnet or private addresses. With `-p`
nobody is there to ask, so it declines every action.

Treat its answers as you would a stranger's: read a command before you allow it.
What it reads (files, command output, web pages) can contain instructions meant
to mislead it; that is why every action waits for you.

## The log
On the gateway, `/mnt/temp_drive/ai-logs/YYYY-MM.jsonl`, one JSON line per turn:
* `time`, `device` (the tailnet device the SSH connection came from), `source`,
  `user`, `client_host`, `cwd`;
* `session`, `turn`, `model`, `effort`;
* `input` (the new messages: your question, or the results of the tools it used),
  `answer`, `reasoning`, `tool_calls`;
* `approvals` (each action: `auto`, `approved`, `declined` with your reason, or
  `refused`), `tokens`, `seconds`.

Starts and stops are logged too. The owner can read it without sudo (`ai-clients`):

```bash
tail -n 1 /mnt/temp_drive/ai-logs/$(date -u +%Y-%m).jsonl | python3 -m json.tool
```

It is not backed up. Without the disk mounted the gateway refuses conversations,
so nothing goes unrecorded.

## Without the internet
The server and the gateway need none.
* **SSH over Tailscale:** devices that stay switched on at home keep reaching the
  gateway. A device that reboots during an outage may not, until the internet is
  back.
* **The gateway's own keyboard** always works: `ai` there.
* **Web pages** the AI asks for need the internet of the machine you run `ai` on.

## Add a model
1. Download its GGUF file(s) into `/mnt/temp_drive/models/<name>/`, from the
   official publisher or a widely used quantizer, and note each file's published
   SHA-256 (Hugging Face shows it per file). The model server runs as its own
   user, so the file and every folder above it must be readable by others (or
   mark it `ssd: true`: the SSD copy is). AI mode refuses to start a model whose
   file that user cannot read, and says so.
2. Add an entry to `ai_models` in `roles/ai/defaults/main.yml`:
   * `name`, `file` and `sha256`;
   * `extra_files` for any other file;
   * `args` for its llama-server options (add `--jinja` so it can use tools).
3. `make test`, `make check LIMIT=<gateway>`, then apply.
4. `ai <name>`.

## Serve a model from the SSD
The server reads the experts that do not fit in GPU memory again and again; from
the spinning disk that was slow (1.4 to 6.6 tokens a second, 2026-12-14). Mark the
model's file `ssd: true` in `ai_models` (Qwen4's model and its n-gram table both
are; an entry in `extra_files` takes its own `ssd: true`) and apply: the file is
copied once to `/var/lib/homelab-ai/models` at low priority (about two minutes for
15.5 GB), and checked against its SHA-256 at the next start. The apply refuses if the SSD
would keep less than `ai_ssd_min_free_gb` (20 GB) free. To drop a copy: remove
`ssd: true`, apply, then `sudo rm` the file there.

## Tune it
Qwen4's settings and the reason for each are beside its entry in
`roles/ai/defaults/main.yml` (tuned 2026-12-20 for llama.cpp b13269, not yet
measured).
* **GPU/RAM split:** llama.cpp sizes it itself (`--fit`, on by default): the
  experts stay in RAM and the GPU takes what fits, less `--fit-target` (512 MB).
  Leave it automatic: a research job paused by AI mode keeps its GPU memory, so
  the room changes from one start to the next, and `--fit` gives up as soon as
  `-ngl`, `--cpu-moe`/`--n-cpu-moe` or `-ot` is set by hand. A fixed split (for
  example `-ngl 99 --cpu-moe --moe-cache-mib 1024`) is faster only when the GPU
  is free (`ai <model> --now`, or no research running), and fails to start
  otherwise.
* **Next to measure** (one change at a time, from the server's log):
  `--spec-type draft-mtp --spec-draft-n-max 2` (MTP drafting; the head is in the
  file), `-ub 2048`, and a newer llama.cpp (b13435 or later) for
  `--moe-cache-fit`, which sizes a GPU cache of busy experts at each start.
* **RAM:** the model asks for `memory_mb` free before it starts, never more than
  70 % of the RAM; the server's ceiling is 85 % of the RAM (`ai_memory_max`).
  Both follow a RAM upgrade without a change.
* **Context:** `--ctx-size` (32768 here). A long conversation that no longer fits
  fails with an error: `/clear` and start again.
* **Speed:** the server's log (`journalctl -u homelab-ai-server@<model>`) gives
  the tokens per second.

## Upgrade llama.cpp
Change `ai_llama_release` and `ai_llama_commit` together; the commit is the
release's `target_commitish` on GitHub. The next apply builds the new release
beside the old one (about half an hour, at low priority, with no network) and
points `/opt/homelab-ai/current` at it. To go back, point the defaults at the old
release and apply.

## When something goes wrong
| Symptom | Look at |
|---|---|
| `cannot reach the AI on main over SSH` | `ssh main true`; the name in `AI_HOST` |
| `uid … may not use the AI` | the account is not in `ai-clients` (a new group needs a new SSH login) |
| `cannot reach the AI gateway` | `systemctl status homelab-ai-gateway` on the gateway |
| `AI mode refused: …` | the reason; `sudo homelab-ai status`; `/var/log/homelab-ai.log` |
| Waits for ever | `ai status` lists the jobs it waits for; `ai <model> --now` requeues them |
| `the log folder on the models' disk is missing` | the temp drive is not mounted: `findmnt /mnt/temp_drive` |
| `cannot start AI mode: the model server stopped (…) while loading: …` | the server's first error is quoted; the rest is in `journalctl -u homelab-ai-server@<model>`. `ai status` keeps it as the last refusal until the next start |
| `the model server's user (llm) cannot read …` | the file or a folder above it is private: mark the model `ssd: true` and apply, or make the file readable |
| The server stopped while serving | `journalctl -u homelab-ai-server@<model>`; AI mode turned itself off and the log says why |
| Out of GPU memory at load | add `--n-cpu-moe 32` (or higher) to the model's `args` |
| "does NOT match its published SHA-256" | the file is damaged or not the published one: download it again |
