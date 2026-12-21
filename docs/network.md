# Network

## Addressing plan

| Network | Example CIDR | Default gateway | DHCP | DNS |
|---|---|---|---|---|
| Home (upstream) | 198.51.100.0/24 | ISP router | ISP router | ISP router |
| Lab | 192.0.2.0/24 | gateway `.1` | none (static, netplan) | gateway (dnsmasq → public resolvers) |
| Tailnet | 100.64.0.0/10 (CGNAT) | n/a | Tailscale | MagicDNS |

Every machine has a tailnet address, but remote traffic goes through the
gateway first: nodes are reached by their lab address over its subnet route.
A node's own tailnet address is a fallback for when the gateway is down
([ADR-0002](decisions/0002-tailscale-only-ingress.md)).

## Routing and segmentation

<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:d11a6b8b0f70a43c06ef11e40549816b7c2c982457285c83a2a0d5d97abca414 -->

| Flow | Policy | Mechanism on the gateway |
|---|---|---|
| Lab → Internet | allow | ufw route allow `lan_if → wan_if`; the lab range is masqueraded out `wan_if` by its own nftables table, `homelab_nat` (kept out of ufw, whose reloads used to duplicate the rule) |
| Lab → home network | **deny** | ufw route deny to `home_cidr`, first in the routed rule list |
| Tailnet → lab | allow | Tailscale `ts-forward` accepts, `ts-postrouting` masquerades: nodes see the gateway's lab address |
| Lab → tailnet devices | allow (**known gap**) | Tailscale `ts-forward -o tailscale0 -j ACCEPT` runs before ufw; closing it needs Tailscale ACLs |
| Home network → lab | deny | no route on the ISP router; routed default policy is DROP |
| Internet → anything | none | no port forwards, UPnP off |

The router role retires the old routed UDP exception because a source port
does not identify Tailscale. A node's own tailnet address remains a fallback;
Tailscale can relay when a direct connection is unavailable.

<!-- /coderabbit-ai-generated:v1 -->

## Packet path through the gateway

Drawn from the gateway's live rule set (`iptables -S`, `iptables -t nat -S`).
Tailscale's chains are jumped to **before** ufw's in both INPUT and FORWARD.

```mermaid
flowchart TD
    pkt(["packet arrives"]) --> ing{"ingress<br/>interface?"}

    ing -->|"tailscale0"| tdst{"for the gateway<br/>itself?"}
    tdst -->|"yes · INPUT"| tin["ts-input<br/>-i tailscale0 → ACCEPT"]
    tdst -->|"no · FORWARD"| tfw["ts-forward<br/>mark 0x40000 → ACCEPT"]
    tfw --> tnat["nat ts-postrouting<br/>MASQUERADE → leaves lan_if<br/>as the gateway's lab address"]

    ing -->|"lan_if or wan_if"| dst{"for the gateway<br/>itself?"}

    dst -->|"yes · INPUT"| wg{"ts-input:<br/>UDP 41641?"}
    wg -->|"yes"| wgok["ACCEPT · WireGuard"]
    wg -->|"no"| spoof{"source in<br/>100.64.0.0/10?"}
    spoof -->|"yes"| spoofd["DROP · anti-spoofing"]
    spoof -->|"no"| est1{"ufw-before-input:<br/>ESTABLISHED,<br/>RELATED?"}
    est1 -->|"yes"| ok1["ACCEPT"]
    est1 -->|"no"| usr1{"ufw-user-input on lan_if:<br/>22, 53, 9100, 9835 from lab_cidr<br/>6818 from the Slurm controller<br/>2586 from node1 (Alertmanager)?"}
    usr1 -->|"yes"| ok1
    usr1 -->|"no"| drop1["DROP · default incoming"]

    dst -->|"no · FORWARD"| tout{"ts-forward:<br/>egress tailscale0?"}
    tout -->|"yes"| gap["ACCEPT · lab → tailnet<br/>known gap, see ACL roadmap"]
    tout -->|"no"| est2{"ufw-before-forward:<br/>ESTABLISHED,<br/>RELATED?"}
    est2 -->|"yes"| ok2["ACCEPT"]
    est2 -->|"no"| home{"lan_if → wan_if,<br/>destination in<br/>home_cidr?"}
    home -->|"yes"| drop2["DROP · segmentation"]
    home -->|"no"| out{"lan_if → wan_if?"}
    out -->|"yes"| masq["ACCEPT · masquerade out wan_if<br/>nftables table homelab_nat"]
    out -->|"no"| drop3["DROP · default routed"]

    classDef accept fill:#e8f5e9,stroke:#2e7d32,color:#1a1a1a
    classDef drop fill:#ffebee,stroke:#c62828,stroke-width:2px,color:#1a1a1a
    classDef warn fill:#fff8e1,stroke:#f9a825,stroke-width:2px,color:#1a1a1a
    classDef ts fill:#ede7f6,stroke:#5e35b1,color:#1a1a1a
    classDef decide fill:#ffffff,stroke:#607d8b,color:#1a1a1a
    class tin,tfw,tnat ts
    class wgok,ok1,ok2,masq accept
    class spoofd,drop1,drop2,drop3 drop
    class gap warn
    class pkt,ing,tdst,dst,wg,spoof,est1,usr1,tout,est2,home,out decide
    linkStyle default interpolate linear
```

### Two things that sit in front of ufw

1. **Tailscale** jumps to `ts-input` and `ts-forward` before ufw's chains.
   Tailnet traffic is accepted there, so per-port ufw rules on `tailscale0`
   have no effect, on the gateway and on the nodes alike. Traffic that takes
   the normal path enters through the gateway and reaches a node as ordinary
   lab traffic; a node's firewall does not filter its fallback tailnet path.
2. **Docker** publishes container ports through its own chains, which bypass
   ufw entirely. The port binding (`127.0.0.1:` or a specific address) is the
   access control.

## Port matrix

Listening services reachable from somewhere other than localhost, read from
each machine with `ss -tulnp` and `ufw status` on 2026-11-23. For the
nodes, "Tailnet" is the normal path through the gateway's subnet route; the
same ports also answer on a node's own tailnet address (the fallback). Reachability
of the gateway's Slurm ports was measured from every node (TCP connect).

| Host | Port | Service | Lab | Tailnet | Home / Internet |
|---|---|---|---|---|---|
| gateway | 22/tcp | OpenSSH (keys only) | yes | yes | no |
| gateway | 41641/udp | Tailscale WireGuard | n/a | n/a | via NAT traversal only |
| gateway | 53 | dnsmasq | yes | yes | no |
| gateway | 9100, 9835/tcp | node / GPU exporters | yes | yes | no |
| gateway | 443, 8443, 8444/tcp | `tailscale serve`: wiki, Grafana, ntfy (HTTPS) | no | yes | no |
| gateway | 8445, 8446/tcp | `tailscale serve`: RomM, the gaming Start/Stop buttons (HTTPS; the buttons' service listens on localhost) | no | yes | no |
| gateway | 47984, 47989, 48010/tcp; 47998-48000/udp | Sunshine, only while gaming mode is on ([ADR-0012](decisions/0012-gaming-mode-on-the-gpu-gateway.md)) | no (blocked) | yes | no |
| gateway | 47990/tcp | Sunshine's web page (answers this machine only) | no | refused (403) | no |
| gateway | none (Unix sockets) | AI mode: the model server and its gateway have no network at all; devices reach the gateway over SSH (`homelab-ai-bridge`) ([ADR-0014](decisions/0014-ai-mode-on-the-gpu-gateway.md)) | n/a | via SSH | no |
| gateway | 2586/tcp | ntfy (deny-all; publishers use tokens, the owner a login) | **node1 only** (node2: refused) | yes: the subnet route reaches the lab address ahead of ufw; an anonymous read gets 403 | no |
| gateway | 6818/tcp | slurmd | **Slurm controller only** | no | no |
| gateway | 60001-60100/tcp | srun callbacks | not open (multi-node steps start on node0) | no | no |
| gateway | 8765/tcp | the training project's control service (token required) | no | yes | no |
| gateway | 111 | rpcbind (from the NFS client packages) | no | yes | no |
| node0-2 | 22/tcp | OpenSSH (keys only) | yes | via gateway | no |
| node0-2 | 9100/tcp | node exporter (Ubuntu's package, lab address only); node1 also from its own Docker networks, for the Prometheus container | yes | via gateway | no |
| node0-2 | 6818/tcp, 60001-60100/tcp | slurmd, srun callbacks | yes | via gateway | no |
| node0-2 | 111 | rpcbind | yes (lab trust) | via gateway | no |
| node0 | 2049/tcp | NFS v4.2 (named clients only) | yes | via gateway | no |
| node0 | 25565/tcp | Minecraft (online mode off, wildcard listener on 2026-12-03) | yes (gateway tested) | yes | no |
| node0 | 25575/tcp | Minecraft RCON (plaintext, wildcard listener on 2026-12-03) | yes (gateway tested) | unverified | unverified |
| node0 | 6817/tcp | slurmctld | yes | via gateway | no |
| node1 | 3000, 8080/tcp | Grafana, wiki (lab address) | yes | via gateway | no |
| node1 | 8090/tcp | RomM (lab address; its database is not published) | yes | via gateway | no |
| node1 | 9090/tcp | Prometheus | **localhost only** | no | no |
| node1 | 9093/tcp | Alertmanager | **not published** (the monitoring Compose network only) | no | no |
| node1, node2 | 8000/tcp | restic rest-server (append-only; each machine's login reaches only its own repository) | yes (lab address only) | via gateway | no |
