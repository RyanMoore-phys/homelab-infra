# ADR-0014: AI mode lends the gateway's GPU and memory to a local model server

**Status:** Accepted · 2026-12-14 · built; published to the tailnet once ADR-0013's move is finished

## Context
The owner wants an "AI section" like gaming mode: stop the research work on the
gateway and give its whole GPU and memory to a large language model. In the
owner's words:
* reach it from this Mac or any tailnet device "through a very easy terminal
  command", a web page, or Odysseus (a self-hosted AI workspace);
* "entirely local and not online dependent".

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

## Decision
**AI mode** is a switch on the gateway (`homelab-ai`, root), built like gaming
mode (ADR-0012):
1. **It refuses, and says why**, while:
   * gaming mode is on (each mode refuses while the other is on, through one
     shared lock);
   * a research campaign stage runs, or a campaign job (`sw_*`) is on the
     gateway (gaming mode's rules and settings, reused).
2. **It checks the model's files against their publishers' SHA-256** before
   anything is paused. It checks again whenever a file's size or time changes.
3. **It drains the gateway in Slurm and waits** for the running jobs to end.
   * `homelab-ai on --now` requeues them instead; each restarts from its
     beginning later.
   * Jobs are never suspended: a suspended job keeps its memory, and the model
     needs it.
4. **It starts the model server**: llama.cpp's `llama-server`, one model at a
   time. It offers the OpenAI-compatible API, which Odysseus and most tools
   speak, and its own chat page.
5. **It stops** on any of:
   * `homelab-ai off` (or `ai off`);
   * 30 minutes without a request (its token counters, read every minute);
   * the server stopping.

   It then undrains the gateway (only if it drained it).

Every step and every requeued job is logged, and the state is a metric.

**Where things run:**
* **The server** is a systemd unit that only the switch starts, never at boot:
  * it runs as its own user `llm`, with no capabilities;
  * it listens on 127.0.0.1 only;
  * `IPAddressDeny=any` with `IPAddressAllow=localhost`: it can reach no network
    address but the gateway's own;
  * it sees the models read-only and, of the devices, only the GPU's;
  * a memory ceiling leaves the router its share;
  * it takes an API key made on the gateway (never in the inventory or the
    repository).
* **llama.cpp** is built on the gateway from its makers' source, pinned by the
  release's full commit:
  * the build itself runs with the network denied, at low priority and in its
    own memory limit;
  * it has no HTTPS client (so it cannot download models) and runs with
    `--offline`;
  * its chat page is the release's own prebuilt archive, pinned by its published
    SHA-256.
* **Published to the tailnet only**, by `tailscale serve`, HTTPS on port 8447
  (ADR-0003). The server accepts browser calls only from that page.
* **`ai`**, one Python file using only the standard library:
  * `ai "question"`, `ai` for a conversation, `ai status`, `ai on`/`ai off`
    (over SSH);
  * installed on the gateway; on any other machine, copy the file and give it
    the address and the key.
* **Odysseus** runs on the owner's Mac, not on the router. It gets one
  OpenAI-compatible provider: the published address plus `/v1`, and the key.

## "Entirely local": what needs the internet
**Nothing the AI does at run time.** The model, the server and every request
stay inside the lab and the tailnet, and the server cannot call out. The
internet is needed only:
* **once**: to download a model, and to fetch and build llama.cpp;
* **for Tailscale's coordination**: logins, key refresh, the peer list, relays.

With the internet down:
* **keeps working:**
  * AI mode on the gateway;
  * `ai` on the gateway's own keyboard and screen (ADR-0013's way in without
    the internet);
  * tailnet devices that stay switched on at home: they reach each other
    directly with the peer list they hold, and MagicDNS names and the HTTPS
    certificate already issued keep working;
  * Odysseus chat to this provider.
* **may stop until the internet is back:**
  * a device that reboots, restarts Tailscale or needs a fresh login;
  * a new device;
  * anything away from home, or relayed;
  * renewal of the HTTPS certificate (every 90 days, renewed early).

Three actions in the chat page reach outside: attaching an iPhone HEIC photo
(it loads a converter from a public CDN), "Share to Hugging Face", and adding
an outside MCP server. They come from the browser, never from the server.
Offline they fail, and nothing else is affected.

## Rationale
* **Lend, not share**, as for gaming: one GPU and 15 GiB cannot hold a 35B model
  and a research run at once.
* **Wait by default.** Requeueing throws away up to three runs of progress, the
  reason gaming mode suspends instead. Suspending cannot work here, because the
  model needs the memory a suspended job keeps.
* **llama.cpp's server:**
  * it runs a model split across GPU and RAM; vLLM and SGLang need the whole
    model in GPU memory, and 8 GB is too small;
  * it speaks the API every client knows, and supports this model's separate
    n-gram table;
  * it is one binary, pinned by commit.
* **Localhost plus `tailscale serve`** is the lab's existing pattern: no new
  firewall port, HTTPS without managing certificates, and the server's network
  sandbox shows that it talks to nobody.

## Rejected
* **Ollama** (installed by hand on the gateway earlier, 0.40.13, outside
  Ansible):
  * Qwen4 needs 0.40.21 or later;
  * it hides the GPU/RAM split and the separate n-gram table behind its own
    model store.

  It is left installed and stopped, untouched.
* **Suspending jobs, as gaming does:** the model would not fit.
* **The server in a container:** the NVIDIA container runtime in the request
  path for one binary. systemd's sandbox gives the same limits with less to
  explain.
* **Always on:** it would hold 7 GB of GPU memory and 10 GB of RAM away from
  research all the time.
* **Odysseus on the gateway:** a database, a search engine and more services on
  the router.
* **Headscale** (a self-hosted Tailscale coordination server), to remove the
  last internet dependency: a new service that moves every device's login. Not
  needed while the gateway's keyboard is the offline way in.
* **A house-network listener for the API:** ADR-0013 lets the gateway's wired
  port carry only WireGuard and Tailscale.

## Consequences
* While AI mode is on, research does not run on the gateway, and waiting can
  delay AI mode by up to a run's length.
* New on the gateway:
  * llama.cpp built from source;
  * the user `llm` and the group `ai-clients`;
  * one service template, one switch and its minute timer;
  * the `ai` command;
  * the temp drive in `/etc/fstab` (`nofail`: a missing disk never stops a boot);
  * one `tailscale serve` port.
* The model files are not backed up: they can be downloaded again.
* Speed is unmeasured. The estimate is 8 to 20 tokens a second. The first load
  from the spinning disk takes a minute or two, and the first `on` with a new
  model checks its files for a few minutes.
* The Start/Stop buttons and a Grafana panel, like gaming mode's, are not built
  yet; AI mode starts from `ai on` or `homelab-ai on`.
* SkyBot's rule against outside-model weights in its brain (its ADR-016) is
  untouched: this model never feeds a SkyBot brain.
