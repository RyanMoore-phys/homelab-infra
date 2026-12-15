"""Read what reaches the games from a controller streamed in (gaming mode, ADR-0012).

Runs on the gateway as root and only reads; feed it over SSH, with a stream
running and the controller connected:

    ssh <admin>@<gateway> 'sudo python3 - list' < scripts/gaming-pad-readout.py
    ssh <admin>@<gateway> 'sudo python3 - watch 60' < scripts/gaming-pad-readout.py

list:  each controller device Sunshine made (and the kernel driver's devices
       for it, such as a Switch Pro pad's IMU): name, vendor and product, event
       node, the buttons and axes it declares, each axis's range, whether it
       is a motion sensor, and where it comes from.
watch: for N seconds, every button press and every large stick, trigger, hat
       or motion move, labelled pad0, pad1... in event-node order.

Nothing is written or sent anywhere. Used to build the controller mappings
(docs/gaming-controllers.md); give the person time to get ready before a watch.
"""
import os, re, select, struct, sys, time

KEYS = {0x130: "BTN_SOUTH", 0x131: "BTN_EAST", 0x132: "BTN_C", 0x133: "BTN_NORTH", 0x134: "BTN_WEST",
        0x135: "BTN_Z", 0x136: "BTN_TL", 0x137: "BTN_TR", 0x138: "BTN_TL2", 0x139: "BTN_TR2",
        0x13a: "BTN_SELECT", 0x13b: "BTN_START", 0x13c: "BTN_MODE", 0x13d: "BTN_THUMBL", 0x13e: "BTN_THUMBR",
        0x220: "BTN_DPAD_UP", 0x221: "BTN_DPAD_DOWN", 0x222: "BTN_DPAD_LEFT", 0x223: "BTN_DPAD_RIGHT"}
ABS = {0: "ABS_X", 1: "ABS_Y", 2: "ABS_Z", 3: "ABS_RX", 4: "ABS_RY", 5: "ABS_RZ", 9: "ABS_GAS", 10: "ABS_BRAKE",
       16: "ABS_HAT0X", 17: "ABS_HAT0Y"}

def pads():
    out, block = [], {}
    for line in open("/proc/bus/input/devices").read().split("\n") + [""]:
        if not line.strip():
            name = block.get("N", "")
            wanted = any(w in name for w in ("Sunshine", "Nintendo", "Pro Controller", "IMU", "DualSense", "Wireless Controller", "Joy-Con"))
            if wanted and not any(w in name for w in ("Keyboard", "Mouse", "Touchscreen", "Pen Tablet")):
                ev = re.search(r"event(\d+)", block.get("H", ""))
                if ev:
                    out.append((int(ev.group(1)), block))
            block = {}
        elif line[1:2] == ":":
            block[line[0]] = (block.get(line[0], "") + " " + line[3:]).strip()
    return [b for _, b in sorted(out, key=lambda x: x[0])], [n for n, _ in sorted(out, key=lambda x: x[0])]

def bits(hexwords):
    words = hexwords.split()
    val = 0
    for w in words:
        val = (val << 64) | int(w, 16)
    return [i for i in range(val.bit_length()) if val >> i & 1]

blocks, nodes = pads()
if sys.argv[1] == "list":
    if not blocks:
        print("no Sunshine pads right now (is a stream with a controller running?)")
    for i, (b, n) in enumerate(zip(blocks, nodes)):
        cap = "/sys/class/input/event%d/device/capabilities/" % n
        keys = [KEYS.get(c, hex(c)) for c in bits(open(cap + "key").read()) if c >= 0x100]
        axes = [ABS.get(c, str(c)) for c in bits(open(cap + "abs").read())]
        ident = re.findall(r"(Vendor|Product)=(\w+)", b.get("I", ""))
        print("pad%d: %s | %s | event%d" % (i, b.get("N", "").replace("Name=", ""), " ".join("%s=%s" % x for x in ident), n))
        print("   buttons (in kernel order): " + ", ".join(keys))
        print("   axes: " + ", ".join(axes))
        import fcntl, struct
        fd = os.open("/dev/input/event%d" % n, os.O_RDONLY | os.O_NONBLOCK)
        for c in bits(open(cap + "abs").read()):
            buf = bytearray(24); fcntl.ioctl(fd, 0x80184540 + c, buf)
            v, mn, mx, fz, fl, res = struct.unpack("6i", buf)
            print("     %s: %d..%d res %d" % (ABS.get(c, str(c)), mn, mx, res))
        os.close(fd)
        props = open("/sys/class/input/event%d/device/properties" % n).read().strip()
        print("   properties: %s (0x40 = accelerometer)   path: %s" % (props, os.path.realpath("/sys/class/input/event%d" % n).replace("/sys", "")))
        print("   phys=[%s] uniq=[%s]" % (b.get("P", ""), b.get("U", "")))
else:
    secs = float(sys.argv[2])
    fds = {os.open("/dev/input/event%d" % n, os.O_RDONLY | os.O_NONBLOCK): i for i, n in enumerate(nodes)}
    last = {}
    end = time.time() + secs
    print("watching %d pad(s) for %d s" % (len(fds), secs)); sys.stdout.flush()
    while time.time() < end and fds:
        r, _, _ = select.select(list(fds), [], [], 0.5)
        for fd in r:
            data = os.read(fd, 24 * 64)
            for off in range(0, len(data) - 23, 24):
                _, _, typ, code, value = struct.unpack("qqHHi", data[off:off + 24])
                t = "%.1f" % (secs - (end - time.time()))
                if typ == 1 and value == 1:
                    print("%ss pad%d press %s" % (t, fds[fd], KEYS.get(code, hex(code))))
                elif typ == 3:
                    k = (fds[fd], code)
                    big = abs(value) > 20000 or (code in (2, 5, 9, 10) and value > 100) or code in (16, 17) and value != 0
                    if big and last.get(k) != (value > 0):
                        print("%ss pad%d move %s %s" % (t, fds[fd], ABS.get(code, str(code)), "+" if value > 0 else "-"))
                    last[k] = (value > 0) if big else None
        sys.stdout.flush()
    for fd in fds:
        os.close(fd)
