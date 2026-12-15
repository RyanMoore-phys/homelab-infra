# ADR-0013: The lab talks only over its own WireGuard network; the house network is not trusted

**Status:** Accepted · 2026-12-13 · being built: step 0 done; step 1 (the network)
done 2026-12-14, every machine handshakes with the other three and reaches them
through it; step 2a (additive: the machines trust each other over it, the
tailnet reaches it through the gateway, which offers its range) done
2026-12-14, the range approved by the owner and tested from the laptop to all
four; step 2b (moving the lab onto it, then closing the wired ports) built
2026-12-14, not applied ([runbook](../runbooks/lab-network-cutover.md)).
Replaces [ADR-0004](0004-flat-trusted-lab-segmented-at-the-gateway.md).

## Context
The gateway lost its Wi-Fi uplink, and the owner wired the lab switch to the
home router. The lab and the house now share one wire and one address range:
from a house device the lab's NFS share, Slurm controller, backup servers and
web pages answered. There is no managed switch (no VLANs) and the gateway has
one Ethernet port. The owner asked for zero trust: not even the home router is
trusted, the nodes still reach the internet only through the gateway, tailnet
devices (the laptop, the TV stick) keep working, and no device off the tailnet
can reach the lab.

## Decision
* **A WireGuard network for the lab** (`lab_mesh` role): each of the four
  machines makes its own key, which never leaves it; each peer is pinned to its
  public key and to the one address it may use inside the tunnel.
* **The lab moves onto it** (step 2): the inventory's lab addresses become the
  WireGuard addresses, so NFS, Slurm, backups, monitoring and alerts follow.
* **Each wired port carries only WireGuard** (step 2): a node accepts and sends
  nothing else on it; its default route and DNS go to the gateway through the
  tunnel.
* **The gateway stays the filter and the only way out**: it forwards and
  masquerades only the lab, never toward house devices, sends no ICMP
  redirects, and accepts nothing new on its wired port except WireGuard and
  Tailscale.
* **Tailnet**: the gateway advertises the lab network's range instead of the
  house range; nodes keep their own Tailscale as a fallback, through the gateway.
* **A way in without the internet**: the keyboard and screen on the gateway
  (owner, 2026-12-14). Day to day every device comes in through Tailscale.
* **Step 0 (done)**: the gateway leaves through the home router on its one
  wired port, Wi-Fi removed, and forwards only the three nodes.

## Rationale
* **The key decides, not the address.** On a shared wire any device can claim
  any address; firewall rules by address stop honest devices only. WireGuard
  drops every packet that is not sealed with a peer's key, and encrypts the
  rest, so the home router sees traffic but cannot read or change it.
* **No new hardware.** A managed switch with VLANs, or a second port, would
  restore the old segmentation; neither is here, and this costs nothing.
* **Built from what is already installed.** The kernel has WireGuard and
  netplan writes it for systemd-networkd; only `wireguard-tools` is added.

## Rejected
* **Host firewalls by address alone:** a house device can fake an address,
  and NFS (`sec=sys`) trusts addresses.
* **Tailscale for lab traffic:** it needs its coordination server on the
  internet; the lab's own traffic must not stop when the internet does (it
  did for a day on 2026-12-12).
* **Nodes through the home router directly:** the owner wants the gateway to
  stay the only way out, so a compromised router cannot reach the nodes.
* **Tailnet Lock:** not now (owner).
* **A WireGuard key for the laptop, as a way in when Tailscale is down:** the
  gateway would have to accept WireGuard from the whole house range. The owner
  prefers the gateway's keyboard and screen (2026-12-14), so the gateway
  accepts WireGuard only from the three nodes.

## Consequences
* **The home router still carries the traffic**: it can see that the lab is
  talking and can cut the internet; it cannot read or change what is sent.
* **The gateway is a single point**: if it is down, the nodes have no internet
  and no Tailscale until it is back (as before).
* **Adding a machine** means giving it a WireGuard key and an address
  (inventory) before it can join anything.
* **Without Tailscale, the only way in is the gateway's keyboard and screen**:
  once the wired ports are closed (step 2) they answer nothing but the lab's
  own WireGuard, so a Tailscale outage like 2026-12-12 cannot be repaired from
  another device on the house network.
