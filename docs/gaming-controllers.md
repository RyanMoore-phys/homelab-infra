# How controllers reach the games

Gaming mode ([ADR-0012](decisions/0012-gaming-mode-on-the-gpu-gateway.md),
[runbook](runbooks/gaming.md)) streams from the gateway to a box on the TV.
This page is the reference for controllers: the path, the pad the games see,
how each emulator is mapped, motion, getting out of a game, and how to
measure all of it again. Everything here was built and measured on
2026-12-15; the records are in [verification](verification.md).

## The path

```
Joy-Cons --Bluetooth--> TV box (Moonlight) --tailnet--> Sunshine (games container, gateway)
  --> /dev/uhid: a virtual Switch Pro pad --> the host's hid-nintendo driver
  --> two input devices: the pad, and its IMU (accelerometer and gyroscope)
  --> udev gives both to the container's device group --> the emulators read them
```

* **Sunshine's controller type** is fixed: `gamepad = switch`
  (`gaming_sunshine_gamepad` in `roles/gaming/defaults/main.yml`). Every
  controller, from any box, becomes the same kind of pad, so one mapping per
  emulator covers them all. `xseries` would make an Xbox Series pad instead,
  which has no motion sensors.
* **`/dev/uhid`** (owner, 2026-12-15) is what lets Sunshine make a pad with
  motion sensors: the compose file's devices, a udev rule giving it to the
  games device group, `uhid` loaded at boot. Without it, Sunshine falls back to
  an Xbox Series pad through `/dev/uinput` ("failed to open /dev/uhid" in its
  log).
* **udev** (`61-homelab-gaming-controllers.rules`, the gaming role) gives the
  container Sunshine's devices only: by name (`Sunshine (libvirtualhid) *`) and,
  for those made through uhid, by where they come from. The gateway's own
  keyboard and mouse stay root's.

## The pad, as measured

`Sunshine (libvirtualhid) Nintendo Pro Controller`, vendor 057e, product 2009,
bus 0005, version 8210. A Joy-Con arrives by position (its A is east).

| Kernel code (order) | Dolphin / RetroArch / SDL joystick index | Switch label |
|---|---|---|
| BTN_SOUTH | 0 | B |
| BTN_EAST | 1 | A |
| BTN_NORTH | 2 | X |
| BTN_WEST | 3 | Y |
| BTN_Z | 4 | Capture |
| BTN_TL, BTN_TR | 5, 6 | L, R |
| BTN_TL2, BTN_TR2 | 7, 8 | ZL, ZR (buttons, not axes) |
| BTN_SELECT, BTN_START, BTN_MODE | 9, 10, 11 | −, +, Home |
| BTN_THUMBL, BTN_THUMBR | 12, 13 | stick clicks |

Axes: 0/1 the left stick, 2/3 the right stick (±32767); hat 0 the D-pad. The
IMU device: accelerometer on `ABS_X/Y/Z` (resolution 4096 per g), gyroscope on
`ABS_RX/RY/RZ`.

The first version (v1) was for the Xbox Series pad (045e:0b13, version 0500):
buttons 0 south, 1 east, 3 west, 4 north, 6/7 shoulders, 10/11/12 back, start,
guide; triggers on axes 2 and 5 (0 to 255). Its SDL layout is kept in the
defaults in case `gamepad` goes back to `xseries`.

## How each emulator is mapped

All by a Switch controller's labels. The files are templates in
`roles/gaming/templates/image/esde/controls/`; the games menu's own input is
SDL's.

| Emulator | File on the games share | Names it uses (checked in its source) |
|---|---|---|
| Dolphin (Wii, GameCube) | `dolphin-emu/WiimoteNew.ini`, `GCPadNew.ini` | evdev: device `evdev/<n>/<name>`; `Button <n>` by kernel code order; `Axis <n>+/-` by axis code order, counted per device node; the IMU's inputs `Accel X±/Y±/Z±`, `Gyro X±/Y±/Z±`. The IMU node joins the pad's device (it takes the pad's name) |
| RetroArch (NES to PS1) | `retroarch/autoconfig/udev/homelab-sunshine-pad.cfg` | udev numbering: buttons from `BTN_MISC` up in code order, axes in code order with hats skipped (`h0up`...) |
| PCSX2 (PS2) | `PCSX2/inis/PCSX2.ini`, `[Pad1]` | SDL names (`SDL-0/FaceSouth`, `SDL-0/+LeftTrigger`); a key may repeat, so the pad's bindings sit beside the keyboard's |
| melonDS (DS) | `melonDS/melonDS.toml`, `[Instance0.Joystick]` | SDL joystick numbers; one value is a button, or a hat (`0x100 | hat<<4 | dir`), plus optionally an axis (`0x10000 | axis<<24 | dir<<20`) |
| Mupen64Plus (N64) | `mupen64plus/mupen64plus.cfg`, `[Input-SDL-Control1]` | `button(n)`, `axis(n±)`, `hat(0 Up)`; mode 0 (manual), device 0 |
| PPSSPP (PSP) | its own defaults | SDL's game-controller names |

**SDL** is told the pad's exact layout (`SDL_GAMECONTROLLERCONFIG`, from
`gaming_pad_sdl_layouts` in the defaults), so the games menu and every SDL
emulator read it by position whatever SDL's database says about a Nintendo
controller.

### Changing a mapping
The entrypoint installs the mappings once per version, at a start of gaming
mode, and marks it with `~/.config/homelab-controls-v<N>` on the games share.
The copy kept of each file is the owner's own from before any of this
(`*.bak-homelab-controls`); a change the owner makes in an emulator afterwards
stays until the next version.

To change one: edit the template, raise the version in the entrypoint's
controller section (`homelab-controls-v2` to `v3`), test the section offline on
copies of the share's files if it does more than copy files, `make test`, dry
run the gaming play, apply on the owner's yes, then stop and start gaming mode.

## Motion

* **Wired on the gateway:** the Wii Remote's motion (`IMUAccelerometer`,
  `IMUGyroscope` in `WiimoteNew.ini`) is mapped to the pad's IMU. The axes'
  directions follow Linux's convention for this pad and are not yet tested:
  flip signs after the first swing test if a motion goes the wrong way.
* **Not arriving yet:** with the onn box, Sunshine logs at every connection
  "Gamepad 0 is emulating a motion-capable controller, but the client gamepad
  does not have motion sensors active". Moonlight's "Allow use of gamepad
  motion sensors" is on there; the onn's Android does not give apps the
  Joy-Cons' sensors. The fix is the TV box:
  [ADR-0015](decisions/0015-a-raspberry-pi-zero-2-w-as-the-tv-box.md),
  [runbook](runbooks/tv-pi-zero.md).

## Getting out of a game

* **Hold − and + for 2 seconds**, in any game: `homelab-back-to-menu`
  (`roles/gaming/files/image/homelab-back-to-menu.cpp`, built and self-tested in
  the image build, started by the entrypoint) closes the running emulator
  (politely, then by force after 4 s). Never while LB or RB is held: Menu +
  View + LB + RB is Moonlight's leave-the-stream combination. It reads only the
  devices the container may open that have Back and Start.
* **The Wii Menu** chosen inside a Wii game: no Wii Menu is installed, and
  Dolphin's warning about it ("Could not launch the Wii Menu because it is
  missing from the NAND", which hangs the game behind a dialog nobody can
  click) now ends Dolphin instead (`AbortOnPanicAlert = True`): the games menu
  comes back.

## Measuring it again

[`scripts/gaming-pad-readout.py`](../scripts/gaming-pad-readout.py) runs on the
gateway as root and only reads. With a stream running and a controller
connected:

```bash
ssh <admin>@<gateway> 'sudo python3 - list' < scripts/gaming-pad-readout.py       # the pads, their buttons, axes, ranges, origin
ssh <admin>@<gateway> 'sudo python3 - watch 60' < scripts/gaming-pad-readout.py   # every press and large move for 60 s
```

Give the owner time to get ready before a `watch`, and say what to press, in
order, before starting it. Other places to look on the gateway:

```bash
sudo grep -iE "gamepad|motion|ControllerNumber|uhid" /var/lib/homelab-gaming/sunshine/sunshine.log | tail
sudo dmesg | grep -i nintendo | tail          # the kernel driver taking the pad
sudo homelab-gaming status                    # gaming mode on, and streams
```

## What the boxes did (2026-12-15)

| Box | Result |
|---|---|
| onn 4K stick (Google TV) + Moonlight | Two Joy-Cons arrive as one player (Sunshine: "ControllerNumber already allocated [0]" for the second), joined into one controller (left stick from the left, right stick from the right); every button by position except the left Joy-Con's arrows, which send nothing; no motion |
| Before `/dev/uhid` | Sunshine tried a Switch Pro pad, failed, and made an Xbox Series pad; ZL and ZR arrived as triggers |
| Moonlight setting | "Allow use of gamepad motion sensors" is the only motion setting on the onn; it was on |
