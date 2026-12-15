# ADR-0015: The TV box becomes a Raspberry Pi Zero 2 W running Moonlight, so Switch controllers arrive whole

**Status:** Proposed · 2026-12-15 · chosen by the owner; not bought yet
([runbook](../runbooks/tv-pi-zero.md))

## Context
Gaming mode streams games from the gateway to the TV
([ADR-0012](0012-gaming-mode-on-the-gpu-gateway.md)). The box on the TV is an
onn 4K stick (Google TV) running Moonlight, on the tailnet as
`tag:gaming-client`. The owner plays with Nintendo Switch Joy-Cons and wants
them to work "just like a Wii", motion included (Wii Sports bowling, Just
Dance), with something as close to plug and play as possible.

What was measured on 2026-12-15 ([controllers](../gaming-controllers.md),
[verification](../verification.md)):
* **The gateway's side works.** With `/dev/uhid`, Sunshine makes every
  controller a Switch Pro pad with motion sensors; the host's hid-nintendo
  driver drives it (the pad and its IMU); every emulator is mapped for it, and
  Dolphin maps the pad's motion to the Wii Remote.
* **The onn passes Joy-Cons badly:**
  * both Joy-Cons arrive as one player (Sunshine refuses the second as player 0
    again), merged into one controller;
  * the left Joy-Con's arrow buttons send nothing;
  * **no motion**: at every connection Sunshine logs that the client's gamepad
    has no motion sensors active, although Moonlight's "Allow use of gamepad
    motion sensors" is on. Android on the onn does not give apps the Joy-Cons'
    sensors. Its bootloader is locked, so its kernel cannot be changed.
* No box can run on HDMI power alone: an HDMI port need supply only about
  55 mA at 5 V; a streaming stick needs 1 to 2 A. The closest to plug and play
  is power from the TV's own USB port.

## Decision
* **The TV box becomes a Raspberry Pi Zero 2 W** running Raspberry Pi OS Lite
  and the desktop Moonlight (`moonlight-qt`), started on the console, with the
  Joy-Cons paired to the Pi's own Bluetooth.
* **Why it should fix all three:** on Linux the kernel's hid-nintendo driver
  and SDL (which Moonlight uses for controllers) read Joy-Cons fully: every
  button, the IMU, and a left and right Joy-Con joined as one controller; and
  Moonlight's desktop client sends controller motion to Sunshine ("motion
  controls" in its README). Each of these is checked when the Pi is set up
  (runbook step 8), not assumed.
* **It is a TV box like the onn:** `tag:gaming-client`, the same tailnet rule
  (Sunshine on the gateway, nothing else), treated as untrusted, kept out of
  the lab's inventory and never plugged into a lab machine.
* **Power from the TV's USB port** where it gives enough current; otherwise a
  5 V 2.5 A supply.
* **Nothing on the gateway changes:** `gamepad = switch`, the mappings, the
  motion mapping, the back-to-menu combination are already in place.

## Consequences
* About $15 for the board, about $35 with a case, a microSD card and a
  mini-HDMI adapter.
* Video: the Zero 2 W has the Pi 3's video core, which decodes H.264 (not HEVC
  or AV1). Moonlight supports the Pi 2 and later officially (the Pi 2 and 3 since
  6.2.0) and recommends streaming from the console, not a desktop. The Zero 2 W
  is not named in Moonlight's documentation: 1080p at 60 FPS in H.264 is
  expected, and confirmed at setup. It has 512 MB of memory and 2.4 GHz Wi-Fi
  only.
* Set up by hand from the runbook, not by Ansible: the box sits outside the
  lab's trust, like the onn.
* The motion axes' directions in Dolphin's mapping follow Linux's convention
  for the pad and may need flipping after the first swing test.
* The onn is retired afterwards (removed from the tailnet, unpaired in
  Sunshine), or kept for video and media.

## Alternatives considered
* **Keep the onn.** No motion, no arrow buttons, one player: rejected.
* **Modify the onn** (root, a custom kernel): its bootloader is locked, and it
  would weaken a device on the tailnet.
* **A PlayStation controller on the onn.** Android does pass its motion
  through, but swinging a whole gamepad is not a Wii Remote.
* **Real Wii Remotes with a Mayflash DolphinBar** (a USB sensor bar with its
  own Bluetooth) on the gateway: the most Wii-like (real pointing), but the
  gateway must be within Bluetooth range of the couch and the games container
  would need the bar's device too. Kept as the fallback if the Pi falls short.
* **A Raspberry Pi 4 or 5, or a mini PC.** More capable, but more power than a
  TV's USB port gives, and more cost.
* **The owner's Mac on the TV over HDMI.** Works, but is not a box that stays
  on the TV.
