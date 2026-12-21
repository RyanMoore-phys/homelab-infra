# ADR-0014: AI mode lends the gateway's GPU to a local model, reached only over SSH

**Status:** Accepted · 2026-12-14 · applied; not yet run with a model

## Context
The owner wants an "AI section" like gaming mode: stop the research work on the
gateway and give its whole GPU and memory to a large language model. In the
owner's words, it should:
* be used from a terminal, "like using claude code on this computer but using
  the local AI", with `ai list` and `ai <model>`, from this Mac or any tailnet
  device, installed as "one simple program" kept in this repository;
* have no web page ("not very secure and just adds to complexity");
* work with the homelab and this repository, and use the internet, while a
  hacked server or a prompt-injected model cannot compromise the lab;
* log every request on the 5.5 TB disk: device, prompt, time, model.

Facts (2026-12-14):
* The gateway has one GPU (RTX 5050, 8 GB), 15 GiB of RAM and 4 GB of swap. It
  routes the lab and runs research jobs through Slurm. On the day, two jobs ran,
  each holding about 4.2 GB of RAM and 1.1 GB of GPU memory.
* The first model is Qwen4-35B-A3B at IQ3_XXS (ISTA-DASLab):
  * a 15.5 GB model file plus a 21.8 GB n-gram table;
  * a mixture of experts, 3B of 35B parameters per token, so part of it can live
    in RAM;
  * it needs about 7 GB of GPU memory and about 10 GB of RAM, so it does not fit
    beside a research job.
* The models are on a 6 TB spinning disk added for them (the "temp drive").
* No language model can be made immune to instructions hidden in what it reads
  (prompt injection). What can be controlled is what a misled model is able to do.

## Decision
**Four pieces, each with as little power as it needs:**

| Piece | Runs as | Network | Can do |
|---|---|---|---|
| Model server (llama.cpp's `llama-server`, built here, pinned by commit) | `llm`, no capabilities | **none** (`PrivateNetwork`); a Unix socket only the gateway may open | read the models (read-only), use the GPU, answer |
| Gateway (`homelab-ai-gateway`, Python standard library) | `aigw`, no capabilities | **none**; a Unix socket only the `ai-clients` group may open | list models, ask the switch to start or stop, pass conversations with only the fields it allows, write the log |
| Switch (`homelab-ai`, like `homelab-gaming`) | root | Slurm and Tailscale's status, as before | drain and give back the gateway, start and stop the server, publish the state |
| `ai` (one Python file, standard library) | the person, on their own machine | SSH to the gateway; public web pages after a yes | run the conversation and the tools |

**How a device reaches it: SSH, nothing else.** `ai` runs
`ssh <gateway> homelab-ai-bridge` (connections are reused). The bridge passes the
request to the gateway's socket and names the device the SSH connection came
from. There is no TCP port, no web page and no API key: SSH keys are the access,
as for everything else in the lab, and the `ai-clients` group decides who may use
the AI. A new device needs an SSH key on the gateway; that key can be limited to
the AI alone (`command="homelab-ai-bridge",restrict`).

**What the model may do (the person's own machine, in the folder `ai` started in):**
* on its own: list, read and search files inside that folder; never outside it;
  never `.git` or tool folders;
* after the person's yes, each time:
  * run a command (shown exactly);
  * create or change a file (shown as a diff);
  * read a file that looks like a key or private values (`.env`, `*.key`, SSH
    folders, the real inventory);
  * fetch a web page (the full address shown);
* never: fetch a lab, tailnet, local or private address (refused before asking,
  redirects included); change a secret-looking file; act when nobody is at the
  keyboard (one-shot `ai -p` declines every action).

Everything the model reads is passed to it marked as data, not instructions, and
its instructions say to report instructions it finds instead of following them.
That lowers the chance of being misled; the approvals are what limit the harm.

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:0852f22c5334e98ec0c5442013e05c80559dabfd9865f9c94a23498eb21db9ce -->

The client shows the complete file diff, with control characters escaped. It
refuses proposals whose displayed diff exceeds 6,000 characters. Propose a
smaller change so the person can review everything they would approve.

<!-- /coderabbit-ai-generated:v1 -->

**The switch**, as gaming mode (ADR-0012):
* it refuses while gaming mode, a research campaign stage or a campaign job
  (`sw_*`) runs, and each mode refuses while the other is on (one shared lock);
* it checks the model's files against their publishers' SHA-256 before anything
  is paused;
* it drains the gateway, then, as the person chooses when research jobs run there:
  * **pause** them (suspend; owner 2026-12-14): they resume when AI mode ends. A
    paused job keeps its memory, so while the model's need (`memory_mb`) is not
    free, the most recently started paused job is requeued, as gaming mode does;
    with Qwen4 and two research runs of 4.4 GB each, that is one of them;
  * **wait** for them to end;
  * **requeue** them (each starts again from its beginning later);
* **it lasts while a terminal session holds it** (owner 2026-12-14): every open
  `ai` session renews a hold about every minute; when the last one ends (`/exit`,
  Ctrl-D, Ctrl-C while waiting, a closed terminal) AI mode ends at once, and with
  no hold renewed for 150 seconds (a laptop closed, a dropped connection) at the
  next minute. `ai <model> --keep` starts it without a hold;
* it also stops after 2 hours without a request while held (30 minutes when not),
  when the server stops, and with `ai off`; then it resumes the paused jobs and
  undrains.

The gateway asks it through a request file, as gaming mode's buttons do: the
gateway cannot run anything itself.

**The log**, on the models' disk (`/mnt/temp_drive/ai-logs/YYYY-MM.jsonl`):
* one JSON line per turn: time, device (from its tailnet address), user, the
  client machine's name and folder, model, the new messages, the answer, the
  model's reasoning, the tool calls it asked for, each approval or refusal with
  its reason, and the token counts;
* starts and stops are logged too;
* written only by the gateway, readable by the owner (`ai-clients`);
* without the disk, the gateway refuses conversations rather than lose records.

## "Entirely local" and the internet
* **The AI itself needs no internet**: the server and the gateway have no network
  at all.
* **The internet the model can use** is the person's own connection, through
  `fetch_url` on their machine, one approved address at a time, never toward the
  lab or the tailnet. Approving each address is also what stops a misled model
  from smuggling data out in an address.
* **How "never toward the lab" holds** (`ai` 0.1.3): http and https on ports 80
  and 443 only; local and tailnet names refused; the name is looked up once, every
  answer must be a public address (an IPv4 address inside IPv6 is judged as IPv4),
  and the connection goes only to an address from that same answer, so a name
  cannot answer "public" to the check and a lab address to the connection (DNS
  rebinding); every redirect is checked the same way; proxies are not used (a proxy
  would look the name up itself); certificates are checked by name and date. The
  page goes back to the model marked as data, not instructions. What this cannot
  stop is a person approving a bad address or command: read what you approve.
* **Needed once:** downloading a model, and fetching and building llama.cpp.
* **SSH over Tailscale:** devices that stay switched on at home keep reaching the
  gateway without the internet. A device that reboots during an outage may not,
  until it is back. The gateway's own keyboard always works.

## If something is compromised
* **The model server** (a bug in llama.cpp, or a crafted model file): it can
  reach no network, not even this machine's own ports. It can write nowhere but
  its socket, holds no key, and cannot open the gateway's socket or the logs.
* **The gateway:** no network; it can write the log, the request file and its
  socket, and read the state the switch publishes. A request it writes is cut to
  letters, digits and a few signs, and the switch accepts only `on [--now] <model>`
  or `off`.
* **The model, misled by what it reads:** it can propose. Every command, change
  and fetch waits for the person, who sees exactly what it would do.
* **A device's SSH key:** with a restricted key, only the AI; the owner's own
  keys give a shell, as before.

## Rationale
* **Lend, not share**, as for gaming: one GPU and 15 GiB cannot hold a 35B model
  and a research run at once.
* **Pause, wait or requeue, the person's choice each time.** Pausing loses no
  progress but keeps the paused jobs' memory, so a large model may still force a
  requeue; the prompt says so before anyone chooses. A resumed training run can
  have one episode cut short (its step timeout fires on waking), as with gaming.
* **Held by terminal sessions:** research gets the machine back as soon as nobody
  is using the AI, without anyone remembering `ai off`.
* **The tools run where the person is**, as in an agent like Claude Code: on the
  person's own machine and files, with their own access. The gateway, on the
  router, runs nothing.
* **SSH instead of HTTPS:** the access the lab already has and audits, no new port
  or key to manage, and the device is named by its address. It works without
  publishing anything on the tailnet.
* **llama.cpp's server:** it runs a model split across GPU and RAM, speaks the
  OpenAI API with tool calls, listens on a Unix socket, supports this model's
  n-gram table, and is one binary pinned by commit.
* **The Python standard library only:** nothing to install but the file; any
  machine with Python 3.9 and SSH can use it.

## Rejected
* **A web page** (llama.cpp's own chat page, or Odysseus): more to secure and
  manage; the owner chose the terminal. The server runs with `--no-webui`, and the
  next build leaves the page out entirely.
* **HTTPS on the tailnet with an API key** (the first design, built and replaced
  the same day): a new port, keys to hand out, and it waited for ADR-0013's move.
* **The tools on the gateway:** the router would run what a model asks for.
* **Commands run without asking**, even "read-only" ones: a shell command is never
  only read-only once a model writes it.
* **Ollama:** installed by hand on the gateway earlier (0.40.13, outside Ansible),
  too old for Qwen4, and it hides the GPU/RAM split and the separate n-gram table.
  It is left installed and stopped, untouched.
* **Always suspending, as gaming does:** with this model the paused jobs' memory
  leaves too little; the person chooses instead, and the memory rule requeues
  what must go.
* **Pausing the research campaign:** a campaign stage runs outside Slurm, the
  campaign cancels jobs it finds suspended, and its stages must never be stopped
  (the training project's rule); AI mode refuses while one runs, as gaming does.

## Consequences
* While AI mode is on, research does not run on the gateway, and waiting can
  delay AI mode by up to a run's length.
* New on the gateway:
  * llama.cpp built from source;
  * the users `llm` and `aigw`, the group `ai-clients`;
  * the gateway service, the server template, the switch with its timer and
    request watcher;
  * the bridge and the `ai` command;
  * the temp drive in `/etc/fstab` (`nofail`).
* The conversation log holds everything said to the model. It is not backed up
  (the disk is not in the backups), and it is the owner's to keep or delete.
* Speed, measured 2026-12-14 with one research job paused (it keeps 4.4 GB):
  Qwen4 wrote 1.4 to 6.6 tokens a second and read prompts at 4 to 16, far below
  the 8 to 20 estimated. The model's experts that live in RAM did not all fit
  beside the paused job and were read again from the spinning disk. The first
  `on` with a new model checks its files (2 min 50 s); loading took 2.5 minutes.
  So Qwen4's model file is now served from a copy on the gateway's SSD (15.5 GB of
  56 GB free; at least 20 GB must stay free); the n-gram table, read once a token,
  stays on the spinning disk (owner 2026-12-14). From the SSD, still beside one
  paused job: 10.5 to 12.9 tokens a second written, 19 to 41 read; loading 37 s.
* **4-bit, both files on the SSD, tuned** (owner 2026-12-20, before the RAM goes
  from 16 to 40 GB; "Don't test it, just make changes that you believe should
  work"): Qwen4 is now ISTA-DASLab's Q4_K_S (20.9 GB, same repository and n-gram
  table; the 3-bit file was deleted). The n-gram table moved to the SSD too: it
  is read at random, a few rows a token, and every miss on the spinning disk is a
  seek. Placement stays with llama.cpp's `--fit`, because paused research jobs
  keep their GPU memory (about 3 GB each that day) and a fixed placement would
  fail to start when it is short; it gets more room from an 8-bit KV cache, one
  slot and a 512 MB margin. MTP drafting is left out (each drafted token reads its
  own experts from RAM). The switch now asks for at most 70 % of the RAM and the
  server's ceiling is 85 % of it, so both follow the RAM upgrade with no change.
  Until the RAM is in, the 4-bit model is likely slower than the 3-bit was (its
  experts do not fit in 16 GB). **Not measured yet.**
* No Start/Stop buttons on Grafana yet; `ai <model>` and `ai off` start and stop
  it from any device.
* SkyBot's rule against outside-model weights in its brain (its ADR-016) is
  untouched: this model never feeds a SkyBot brain.
