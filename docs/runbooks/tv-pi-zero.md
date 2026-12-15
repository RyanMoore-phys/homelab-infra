# A Raspberry Pi Zero 2 W as the TV box

Why: [ADR-0015](../decisions/0015-a-raspberry-pi-zero-2-w-as-the-tv-box.md).
How controllers reach the games, and everything measured so far:
[controllers](../gaming-controllers.md).

The goal: the Pi sits in the TV's HDMI port, powered by the TV's USB port,
starts straight into Moonlight on its console, and streams gaming mode from the
gateway with the Joy-Cons paired to it, buttons, arrows and motion included.
Nothing changes on the gateway: it already makes every controller a Switch Pro
pad with motion sensors and has every emulator mapped for it.

Steps marked **check** settle something not yet confirmed on this hardware.
Settings the owner types (Wi-Fi password, Tailscale key, Sunshine password)
never go into this repository or into a chat.

## What to buy (about $35)
* **Raspberry Pi Zero 2 W** (the "W"; the "WH" only adds pin headers, not needed).
* **microSD card**, 16 GB or more (A1 rated).
* **Mini-HDMI to HDMI** adapter or cable: the Pi's video port is mini-HDMI.
* **Power:** a micro-USB cable from the TV's USB port. If the Pi restarts by
  itself or shows a lightning-bolt symbol, the port is too weak: use a 5 V
  2.5 A micro-USB supply instead.
* Optional: a case with a small heatsink.

## 1. The card (on the Mac)
In **Raspberry Pi Imager**: device **Raspberry Pi Zero 2 W**; operating system
**Raspberry Pi OS Lite (64-bit)**, Bookworm or later (no desktop: Moonlight runs
on the console); then **Edit settings**:
* hostname, for example `tvpi`;
* a user name, and **SSH with public-key authentication only**, with the Mac's
  public key (no password login);
* the Wi-Fi network and password (typed by the owner; the house's guest
  network if it has one, as for any TV box);
* time zone and keyboard layout.

Write the card.

## 2. First start and updates
Card in, Pi on the TV's HDMI and USB. From the Mac on the same Wi-Fi:

```bash
ssh <user>@tvpi.local
sudo apt update && sudo apt full-upgrade -y && sudo reboot
```

Unattended security updates: Raspberry Pi OS ships `unattended-upgrades`;
check it is installed and on (`systemctl status unattended-upgrades`).

## 3. Tailscale, tagged before it reaches anything
First do steps 1 to 3 of [A TV box on the tailnet](gaming.md#a-tv-box-on-the-tailnet)
(device approval on, the tailnet rule, a one-time auth key tagged
`tag:gaming-client`), if not already done for the onn. Then on the Pi:

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up --auth-key=<the one-time key>    # typed by the owner
```

Then steps 5 and 6 there: approve it, check on the gateway that
`tailscale status` lists it as `tag:gaming-client` and that
`tailscale ping <pi>` says "direct".

## 4. Moonlight
The official package for Raspberry Pi OS (Moonlight's Raspberry Pi
instructions):

```bash
curl -1sLf 'https://dl.cloudsmith.io/public/moonlight-game-streaming/moonlight-qt/setup.deb.sh' | distro=raspbian codename=$(lsb_release -cs) sudo -E bash
sudo apt install moonlight-qt
sudo usermod -a -G input,video,render "$USER"     # controllers (hidraw), the display
```

Sound over HDMI (from the same instructions): `sudo apt install pulseaudio`,
then `sudo raspi-config`, **Advanced Options**, **Audio Config**, **PulseAudio**,
and reboot. If there is no sound, start Moonlight with
`SDL_AUDIODRIVER=alsa moonlight-qt`.

Keep the default full KMS display driver (`dtoverlay=vc4-kms-v3d` in
`/boot/firmware/config.txt`).

## 5. The Joy-Cons
For each Joy-Con: hold its small sync button (on the rail) until the lights
run, then on the Pi:

```bash
bluetoothctl
# power on / agent on / default-agent / scan on
# when "Joy-Con (L)" or "Joy-Con (R)" appears: pair <address>, trust <address>, connect <address>
```

**Check:** `grep -A4 -i "joy-con" /proc/bus/input/devices` lists each Joy-Con
and an "IMU" device for each (the kernel's hid-nintendo). If not: `lsmod |
grep nintendo`, and `sudo modprobe hid_nintendo`.

## 6. Pair with Sunshine
Follow [Pair a new device](gaming.md#pair-a-new-device): gaming mode on, then
on the Pi `moonlight-qt` (with a USB keyboard, or the Joy-Cons), add the
gateway by its tailnet name, and type the PIN it shows into Sunshine's page
through the SSH tunnel. Newer Moonlight releases can also pair and stream from
the command line (`moonlight-qt --help` lists `pair`, `list`, `stream`): check
there before relying on it.

## 7. Start straight into Moonlight
`sudo raspi-config`, **System Options**, **Boot / Auto Login**, **Console
Autologin**. Then in `~/.bash_profile`:

```bash
# The TV box: Moonlight on the first console, started again if it quits.
if [ "$(tty)" = /dev/tty1 ]; then
  while true; do moonlight-qt; sleep 2; done
fi
```

Gaming mode must be on for the gateway to answer (Start on Grafana's Gaming
dashboard). In Moonlight: the gateway, then **Games**. Once the command line
is checked (step 6), `moonlight-qt stream <gateway> Games` can replace the plain
`moonlight-qt` to go straight to the games menu.

Settings in Moonlight to start from: 1080p, 60 FPS, H.264 (the Zero 2 W's
decoder has no HEVC), bitrate about 20 Mbps (2.4 GHz Wi-Fi).

## 8. Checks with the next agent (on the gateway)
1. **One controller, with motion.** Stream from the Pi with both Joy-Cons, then
   on the gateway:
   ```bash
   sudo grep -iE "gamepad|motion|ControllerNumber" /var/lib/homelab-gaming/sunshine/sunshine.log | tail
   ```
   Wanted: one "Gamepad 0 will be ... Nintendo Pro Controller", **no** "client
   gamepad does not have motion sensors active", no "ControllerNumber already
   allocated".
2. **Every input arrives.** Copy [`scripts/gaming-pad-readout.py`](../../scripts/gaming-pad-readout.py)
   to the gateway, or feed it over SSH, then `list`, and `watch 60` while
   pressing every button, the arrows, both sticks, and shaking the right
   Joy-Con:
   ```bash
   ssh <admin>@<gateway> 'sudo python3 - list' < scripts/gaming-pad-readout.py
   ssh <admin>@<gateway> 'sudo python3 - watch 60' < scripts/gaming-pad-readout.py
   ```
   Wanted: the arrows as `ABS_HAT0X/Y` on the pad, and `ABS_*` moves on the
   "(IMU)" device while shaking.
3. **Motion in a game.** Wii Sports bowling: if a swing goes the wrong way,
   flip the signs in `roles/gaming/templates/image/esde/controls/dolphin-WiimoteNew.ini.j2`
   (`IMUAccelerometer/*`, `IMUGyroscope/*`), raise the controls version in the
   entrypoint (`homelab-controls-v2` to `v3`), dry run, apply on the owner's
   yes, restart gaming mode. See [controllers](../gaming-controllers.md#changing-a-mapping).
4. **Getting out.** Hold − and + for 2 seconds in a game: back to the games
   menu.
5. **Video.** A few minutes of a fast game: no stutter at 1080p 60 FPS. If it
   stutters: 720p, or a lower bitrate.

Record the results in [verification](../verification.md), and set ADR-0015 to
Accepted.

## Keep it safe
* It is a TV box: `tag:gaming-client` reaches Sunshine on the gateway and
  nothing else. Never plug it into a lab machine; never give it a lab key.
* SSH on it by key only (step 1).
* **Retire the onn** when the Pi works: admin console, **Machines**, the onn,
  **Remove**; and in Sunshine's page, **Clients**, remove it.
