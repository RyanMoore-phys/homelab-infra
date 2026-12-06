# ADR-0011: Nothing the lab trusts depends on RSA

**Status:** Accepted · 2026-11-30

## Context
The question was: if RSA-2048 were broken, what in the lab would fall? Every
machine was surveyed on 2026-11-30, reading algorithm names only.

**Already independent of RSA:**
* Every SSH login key is Ed25519.
* SSH key exchange is `mlkem768x25519-sha256`, a post-quantum hybrid, with
  every client measured.
* The pages `tailscale serve` publishes use an ECDSA certificate chain and an
  `X25519MLKEM768` key exchange.
* Tailscale (WireGuard) uses Curve25519.
* restic (AES-256), munge and the ntfy tokens use no public-key cryptography.
* Ubuntu's archive and every vendor repository but one sign with RSA-4096 or
  RSA-3072.

**Still depending on RSA:**
1. **SSH host keys.** Every machine offered an RSA-3072 host key, and every SSH
   client (the laptop, the CI runner, each machine) trusted it alongside the
   Ed25519 key. A client that trusts a host's RSA key accepts a forged RSA
   signature as that host.
2. **One apt repository.** The Kubernetes repository is signed with an
   RSA-2048 key, and all four machines trusted it. Kubernetes was installed for
   later practice; no cluster exists. A forged signature there would let
   someone serve packages that `apt upgrade` installs as root.
3. **Container images.** They were pulled by tag (`caddy:2`,
   `kiwix-serve:latest`, `python:3.11-alpine`, Grafana, Prometheus,
   Alertmanager). Docker Hub's TLS chain is RSA-2048 from leaf to root, so a
   forged certificate would let someone on the path hand node1 a different
   image.

## Decision
* **SSH offers and accepts no RSA.** `HostKeyAlgorithms` and
  `PubkeyAcceptedAlgorithms` remove `rsa-sha2-*` and `ssh-rsa*` from OpenSSH's
  defaults (`ssh_hardening`). The lab's retired RSA host keys must also be removed from client trust
  files. On 2026-12-03 the deploy runner still held four retired RSA entries
  in its active copy. Its staged file on node1 had the verified replacement.
  Node1 also had two RSA entries in its admin account's file. The survey
  identified one as GitHub. The other hostname is unknown.
* **apt refuses signing keys weaker than RSA-3072:**
  `APT::Key::Assert-Pubkey-Algo ">=rsa3072,ed25519,ed448"` (`auto_updates`).
  This is the value apt already lists as its future default.
* **The Kubernetes repository and its key are removed**
  (`auto_updates_retired_sources`). The kubeadm, kubelet and kubectl packages
  stay installed and held.
* **Container images are pinned by digest** as well as tag, to the images
  that were running: Alertmanager in this repository, the monitoring stack in
  the training repository, and the wiki stack on node1.

## Rationale
* **Turn off what nothing uses.** Every key was already Ed25519, so refusing
  RSA cost nothing and removed a downgrade path.
* **The client side is what protects.** A host that stops offering RSA can
  still be impersonated to a client that keeps trusting its RSA key. Cleaning
  `known_hosts` is the part that closes it.
* **A digest does not depend on TLS.** Docker checks a pulled image against its
  digest, so a forged registry certificate or a moved tag cannot change what
  runs. It also makes every restart run the same image.
* **A rule instead of a reminder.** A repository added later with a weak key
  fails `apt update` loudly, instead of being trusted quietly.

## Rejected
* **Allowing only post-quantum SSH key exchange.** Every measured client
  already negotiates it, and an older client would be locked out (the machine
  behind the RunPod key was not measured). Revisit when every client is known.
  *Done 2026-12-03:* every client was found and checked (the RunPod key logs in
  from node1; the monitoring collector's OpenSSH 9.7 has `sntrup761x25519`),
  and sshd now refuses every classic key exchange ([hardening log](../security/hardening-log.md)).
* **Deleting the RSA host key files.** While sshd does not offer them they do
  nothing, and the openssh package makes missing host keys again.
* **Removing the ECDSA host key too.** An RSA break does not touch it.
* **An exception for the Kubernetes repository.** apt's rule is global; an
  exception would be a second, quieter rule.

## Consequences
* **Kubernetes practice means relaxing this rule on purpose.** pkgs.k8s.io
  signs with RSA-2048. Adding it back means changing
  `auto_updates_min_signing_key` and noting why here. Until then, the held
  packages get no updates.
* **Upgrading an image means changing its digest too,** in the same line as
  the tag.
* **What this does not cover:**
  * **A quantum computer.** One that breaks RSA also breaks Ed25519, ECDSA and
    Curve25519. Recorded traffic stays safe where the key exchange is already
    post-quantum (SSH and the gateway's web pages). Logins and signatures have
    no post-quantum replacement yet in OpenSSH, Tailscale or apt; those come
    as updates, which install themselves
    ([ADR-0008](0008-unattended-patching-and-drained-reboots.md)).
  * **The web's certificate system.** It includes RSA-2048 certificate
    authorities. Choosing a new image or package version trusts it once; after
    that, the digest or the package signature decides.
  * **Ubuntu's archive key.** It is RSA-4096, and Ubuntu's to replace.
