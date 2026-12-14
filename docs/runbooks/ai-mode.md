# AI mode

The gateway lends its GPU and memory to a local language model
([ADR-0014](../decisions/0014-ai-mode-on-the-gpu-gateway.md)). You use it from a
terminal with `ai`, from any machine that can SSH to the gateway. The model server
and the gateway have no network; every turn is logged on the models' disk.

## Install `ai` on a machine
Needs Python 3.9 or later and SSH to the gateway (as for any other lab work):

```bash
pipx install "git+https://github.com/RyanMoore-phys/homelab-infra.git#subdirectory=client"
```

* Without pipx, in a small virtual environment of its own (what pipx does; on
  macOS the system Python's pip is too old for a plain `pip install --user`):

  ```bash
  python3 -m venv ~/.local/share/homelab-ai/venv
  ~/.local/share/homelab-ai/venv/bin/python -m pip install -U pip "git+https://github.com/RyanMoore-phys/homelab-infra.git#subdirectory=client"
  ln -sf ~/.local/share/homelab-ai/venv/bin/ai ~/.local/bin/ai     # a folder on your PATH
  ```

  Upgrade: the same `pip install -U` line.
* Upgrade with `pipx upgrade homelab-ai`.
* The gateway itself has `ai` already; the role installs the same file.
* If the gateway's SSH name is not `main`, or your SSH settings give no login
  name for it, put `AI_HOST=<login>@<name>` in `~/.config/homelab-ai/env`.

The account you reach the gateway as must be in the `ai-clients` group (the owner's
is). For another person or device, give it an SSH key on the gateway limited to
the AI (in `authorized_keys`):

```text
command="/usr/local/bin/homelab-ai-bridge",restrict <the device's public key, one line>
```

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
   SHA-256 (Hugging Face shows it per file).
2. Add an entry to `ai_models` in `roles/ai/defaults/main.yml`:
   * `name`, `file` and `sha256`;
   * `extra_files` for any other file;
   * `args` for its llama-server options (add `--jinja` so it can use tools).
3. `make test`, `make check LIMIT=<gateway>`, then apply.
4. `ai <name>`.

## Serve a model from the SSD
The server reads the experts that do not fit in GPU memory again and again; from
the spinning disk that was slow (1.4 to 6.6 tokens a second, 2026-12-14). Mark the
model's file `ssd: true` in `ai_models` (Qwen4's is) and apply: the file is copied
once to `/var/lib/homelab-ai/models` at low priority (about two minutes for 15.5 GB),
and checked against its SHA-256 at the next start. The apply refuses if the SSD
would keep less than `ai_ssd_min_free_gb` (20 GB) free. To drop a copy: remove
`ssd: true`, apply, then `sudo rm` the file there.

## Tune it
* **Memory:** llama.cpp sizes the GPU/RAM split itself (`--fit`, on by default).
  To force it, add `--n-cpu-moe <n>` to the model's `args`: the experts of the
  first `n` layers stay in RAM. Raise `n` if the GPU runs out of memory; lower it
  for speed.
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
| The server stopped | `journalctl -u homelab-ai-server@<model>`; AI mode turned itself off and the log says why |
| Out of GPU memory at load | add `--n-cpu-moe 32` (or higher) to the model's `args` |
| "does NOT match its published SHA-256" | the file is damaged or not the published one: download it again |
