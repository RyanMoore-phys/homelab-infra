# Gaming mode

The gateway's GPU, lent to a games container and given back to Slurm
afterwards. Why it is built this way: [ADR-0012](../decisions/0012-gaming-mode-on-the-gpu-gateway.md).

## Play

1. Open Grafana's **Gaming** dashboard and press **Start gaming**. Either
   address works: the HTTPS one (`https://<gateway>.<tailnet>.ts.net:8443`) or
   the monitoring host's own (`http://<monitoring host>:3000`). It is one
   Grafana. Start answers within a minute; if it refuses, it says why (a
   research campaign stage or campaign job is running on the gateway).
2. In Moonlight: **the gateway**, then **Games**. The games menu (ES-DE) opens.
3. Stop with any of:
   * **Stop gaming** in the games menu (under "Stop gaming and help");
   * **Quit ES-DE** in the games menu's settings;
   * **Quit Game** on Games in Moonlight;
   * **Stop gaming** on the dashboard;
   * nothing: it stops by itself 15 minutes after the last stream ends.

Stopping resumes the paused research jobs. "PC offline" in Moonlight afterwards
is expected: Sunshine runs only while gaming mode is on.

Controls are on screen under **How to play and how to stop**. In the menu, A
chooses and B goes back. To leave the stream but keep the game running, hold
Menu + View + LB + RB on a controller, or Ctrl+Option+Shift+Q (Mac) or
Ctrl+Alt+Shift+Q (PC). From a game back to the menu: View + Menu (PS1, NES,
SNES, Game Boy and Genesis so far).

## Add games

RomM, the library: `https://<gateway>.<tailnet>.ts.net:8445`.
* The first visit creates RomM's admin account (the owner types the password).
* Upload a game under its console. RomM and the games menu share the same
  folders (`/srv/games/library/roms/<console>/`, ES-DE's names).
* A BIOS dumped from your own console goes under the console's **Firmware**
  (`library/bios/<console>/`). PS2 needs one.
* Cover art: optional keys for RomM's metadata providers go in
  `/srv/romm/providers.env` on node1, by hand, never in this repository; then
  `cd /srv/romm && sudo docker compose up -d`.

The games share is backed up every night except the ROMs, ES-DE's downloaded
box art and the emulators' caches, which can all come back.

## Pair a new device

Pairing needs a PIN typed on the gateway itself, so a device on the tailnet
cannot pair on its own.
1. Gaming mode on (Start).
2. In Moonlight on the new device: add the gateway (its tailnet name); it shows
   a PIN.
3. On a laptop: `ssh -L 47990:localhost:47990 <admin>@<gateway>`, open
   `https://localhost:47990`, sign in as `gamer` with the password from
   `sudo cat /var/lib/homelab-gaming/sunshine-creds/password` on the gateway,
   and enter the PIN under **PIN**.

To unpair a device (lost, sold, or suspected compromised): the same page,
**Clients**, remove it.

## A TV box on the tailnet

A TV or streaming box is less trusted than the owner's own devices. Before it
joins the tailnet, add an access rule that tags it and lets it reach Sunshine
on the gateway and nothing else. Without the rule it reaches every lab port
through the subnet route, and the lab sees its traffic as the gateway's,
NFS exports included.

In the Tailscale admin console, **Access controls**: replace the default
"everyone reaches everything" rule with the lines below, keeping one line like
the second for each tag you already use. `hosts` holds the gateway's tailnet
address (admin console, **Machines**); it stays there, not in this repository.

```jsonc
{
  "tagOwners": {
    "tag:gaming-client": ["autogroup:admin"]
  },
  "hosts": {
    "gaming-gateway": "<the gateway's tailnet IPv4 address>"
  },
  "acls": [
    // Your own devices: everything, as before.
    {"action": "accept", "src": ["autogroup:member"], "dst": ["*:*"]},
    // One line like this per tag already in use, so those devices keep their access.
    {"action": "accept", "src": ["tag:<existing>"], "dst": ["*:*"]},
    // A TV box: Sunshine on the gateway, nothing else.
    {"action": "accept", "src": ["tag:gaming-client"], "proto": "tcp", "dst": ["gaming-gateway:47984,47989,48010"]},
    {"action": "accept", "src": ["tag:gaming-client"], "proto": "udp", "dst": ["gaming-gateway:47998-48000,48010"]}
  ],
  // Checked by Tailscale when you save: the rule is refused if these fail.
  "tests": [
    {
      "src": "tag:gaming-client",
      "proto": "tcp",
      "accept": ["gaming-gateway:47989"],
      "deny": ["gaming-gateway:22", "gaming-gateway:8443", "gaming-gateway:8445", "gaming-gateway:8446", "gaming-gateway:47990"]
    }
  ]
}
```

Then install Tailscale and Moonlight on the box, tag it `tag:gaming-client`
(**Machines**, the box, **Edit ACL tags**), pair it (above), and check from it:
`tailscale ping <gateway>` says "direct" (a relay adds delay), and Moonlight
streams. Before moving the lab to another site: wire the gateway's internet
connection (streaming over Wi-Fi adds jitter) and run `tailscale netcheck`
there.

## Add a console or an emulator

* **A console's folder:** add its ES-DE name to `games_share_systems`
  (`roles/games_share/defaults/main.yml`) and deploy the NFS server.
* **An emulator from Ubuntu:** add the package to `gaming_apt_emulators`
  (`roles/gaming/defaults/main.yml`).
* **An emulator from its maker** (AppImage): add it to `gaming_downloads` with
  its URL and SHA-256 (from the release page; recorded at first download if
  none is published), and unpack it in `roles/gaming/templates/image/Dockerfile.j2`.
* **Which emulator a console uses**, when ES-DE's default is not installed:
  `gaming_esde_emulators`, with the label from ES-DE's systems list.

Then `make check LIMIT=<gateway>` and `make apply LIMIT=<gateway>`: a changed
image file rebuilds the image (a few minutes). Gaming mode picks it up at the
next start.

## Lower latency

Measured 2026-12-02 with both ends on Wi-Fi: the gateway encoded a frame in
about 1 ms, but pings from the laptop to the gateway ranged from 4 to 176 ms.
The lag was the two Wi-Fi links, not the gateway. A cable at both ends is the
real fix. Until then, each of these helped and each is undone in one step:

| Change | Where | Undo |
|---|---|---|
| Wi-Fi power saving off on the gateway's upstream link (worst spike to the home router 58 ms, then 40-50 ms) | `sudo iw dev <wan_if> set power_save off`; live only, on purpose, until the link is wired | a reboot, or `... set power_save on` |
| RetroArch run-ahead (1 frame), hard GPU sync, two swap images, automatic frame delay, 32 ms audio buffer | `~/.config/retroarch/retroarch.cfg` in the games share's home; also in the image's seed for a fresh home | the copy saved beside it (`retroarch.cfg.bak-20261202`) |
| V-Sync off, 10 Mbps | Moonlight's settings on the playing device | Moonlight's settings |
| AWDL off on a Mac (AirDrop and Handoff's radio hops channels: spikes up to 95 ms to the home router) | `sudo ifconfig awdl0 down` | `sudo ifconfig awdl0 up`, or a restart |

Moonlight's statistics (Ctrl+Option+Shift+S) show network latency and frames
dropped for jitter: compare them before and after a change.

## When something goes wrong

| What you see | Why, and what to do |
|---|---|
| "Not started: a research campaign stage is running" | As designed: wait for the stage to finish, or stop the campaign yourself |
| "The gaming switch on main did not answer" | The page's address is not one the buttons accept: open Grafana by one of the two addresses above |
| Moonlight: "PC offline" | Gaming mode is off (it stopped, or was never started): press Start |
| The stream stutters | `tailscale ping <gateway>` from the device: "via DERP" means a relay; check the device's network |
| A research job is marked "affected" | One episode was cut short when it resumed; that seed may not repeat a same-seed run exactly. The log names it |
| The phone says "jobs still suspended after gaming ended" | The switch could not resume them; it retries every minute. By hand: `sudo homelab-gaming status`, then `sudo scontrol resume <job>` |

Stop everything by hand: `sudo homelab-gaming off`. State: `sudo homelab-gaming
status`. Logs on the gateway: `/var/log/homelab-gaming.log` (the switch),
`/var/log/homelab-gaming-control/control.log` (the buttons, refusals included),
`/var/lib/homelab-gaming/sunshine/sunshine.log` (Sunshine),
`/var/log/homelab-gaming-Xorg.log` (the display). ES-DE's log is on the share,
`/srv/games/home/ES-DE/logs/es_log.txt`.

To try the container without pausing Slurm (for a test, never for play):
`sudo systemctl start homelab-gaming-display`, then
`sudo docker compose -p homelab-gaming -f /etc/homelab-gaming/compose.yml up -d`;
"Stop gaming" stops both.
