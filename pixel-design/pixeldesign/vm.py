"""The guest machine itself: started as a user service, so that it outlives whoever started it."""
import os, re, subprocess, time
from . import device as dev

LAB = os.environ.get("PIXEL_LAB", "/tmp/claude-1000/s/425897342529/scratchpad")
DATA = os.environ.get("PIXEL_DATA", "/dev/shm/cubs/data.qcow2")
STORE = os.environ.get("PIXEL_STORE", "/mnt/hdd2tb/pixel11-lab")
ARCHIVE = STORE + "/lab.tar.zst"
PROJECT = os.path.join(os.path.dirname(dev.HERE), "pixel11-vhw")
UNIT, WINDOW = "pixel11", "pixel11-window"


def alive(): return subprocess.run(["pgrep", "-x", "qemu-system-aar"], capture_output=True).returncode == 0


def active(unit): return subprocess.run(["systemctl", "--user", "is-active", "-q", unit]).returncode == 0


def run(unit, env, *cmd):
    for k in ("DISPLAY", "XAUTHORITY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR"):
        if k in os.environ: env.setdefault(k, os.environ[k])
    r = subprocess.run(["systemd-run", "--user", "--unit=" + unit, "--collect", "-q", *("--setenv=%s=%s" % e for e in env.items()), *cmd], capture_output=True, text=True)
    if r.returncode: raise dev.PixelError(r.stderr.strip())


def start(board="dvt"):
    if alive(): print("already running"); return wait(30)
    up = LAB + "/work/up.sh"
    need = (up, LAB + "/qemu/build/qemu-system-aarch64", LAB + "/odm/odm-gpu.img", LAB + "/dt/lean-%s.dtb" % board, DATA)
    if any(not os.path.exists(p) for p in need) and os.path.exists(ARCHIVE): restore()
    gone = [p for p in need if not os.path.exists(p)]
    if gone:
        raise dev.PixelError("the guest's files are gone (they live in memory and do not survive a restart of the PC): %s\nThe saved copy %s is %s. Is the 2 TB disk mounted? Otherwise rebuild them by following %s/lean-boot/README.md; until then use the saved reference in %s." % (", ".join(gone), ARCHIVE, "there but incomplete" if os.path.exists(ARCHIVE) else "missing", PROJECT, dev.KIT))
    run(UNIT, {"LD_PRELOAD": LAB + "/gpu/tr.so", "ADB": dev.SERIAL.split(":")[-1], "DATA": DATA, "GRAPHICS": "gpu", "DT": board}, up, "agent", "2592000", "--quiet", "--memory-mib", os.environ.get("PIXEL_MEMORY_MIB", "6144"))
    return wait(330)


def wait(limit):
    t0 = time.time()
    time.sleep(3)
    while time.time() - t0 < limit:
        if not alive() and time.time() - t0 > 20: raise dev.PixelError("the guest died while booting; see %s/work/agent.log and journalctl --user -u %s" % (LAB, UNIT))
        subprocess.run(["adb", "connect", dev.SERIAL], capture_output=True, timeout=15)
        try:
            if dev.adb("shell", "getprop sys.boot_completed", timeout=8).strip() == "1": break
        except dev.PixelError: pass
        time.sleep(3)
    else: raise dev.PixelError("the guest has not finished booting after %d s" % limit)
    print("running, booted (waited %d s). It is slow for about four minutes after a boot, while Google's apps start up." % (time.time() - t0))
    return 0


def stop():
    if not alive(): print("not running"); return 0
    try: dev.sh("svc power reboot", timeout=10)
    except dev.PixelError: raise dev.PixelError("the guest does not answer, so it cannot be shut down cleanly; systemctl --user stop %s pulls the plug" % UNIT)
    for _ in range(60):
        time.sleep(1)
        if not alive(): print("stopped"); return 0
    raise dev.PixelError("still running after a minute")


def pipe(first, second):
    a = subprocess.Popen(first, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    b = subprocess.run(second, stdin=a.stdout, capture_output=True)
    a.stdout.close()
    err = a.stderr.read().decode(errors="replace")
    a.wait()
    def harmless(l):
        m = re.match(r"tar: (.*): file changed as we read it$", l)
        return l.endswith("socket ignored") or (m and os.path.isdir("/" + m.group(1)))
    noise = [l for l in err.splitlines() if l.strip() and not harmless(l)]
    if (a.returncode and not (a.returncode == 1 and not noise)) or b.returncode or noise:
        raise dev.PixelError("%s | %s failed: %s %s" % (first[0], second[0], "\n".join(noise[-5:]), b.stderr.decode(errors="replace").strip()))


def save():
    """Copy the guest's files, its disk included, from memory to the 2 TB disk, so that they survive a restart of the PC."""
    if alive(): raise dev.PixelError("stop the guest first (vm stop): its disk changes while it runs")
    gone = [p for p in (LAB + "/work/up.sh", DATA) if not os.path.exists(p)]
    if gone: raise dev.PixelError("nothing to save, these are missing: " + ", ".join(gone))
    try: os.makedirs(STORE, exist_ok=True)
    except OSError as e: raise dev.PixelError("cannot write to %s: %s. Is the 2 TB disk mounted read-write?" % (STORE, e))
    part = ARCHIVE + ".part"
    t0 = time.time()
    print("saving to %s (a few minutes)" % ARCHIVE, flush=True)
    pipe(["tar", "-C", "/", "--sparse", "--exclude=__pycache__", "--exclude=" + LAB.lstrip("/") + "/work/tmp*", "-cf", "-", LAB.lstrip("/"), DATA.lstrip("/")],
         ["zstd", "-q", "-f", "-T4", "-3", "-o", part])
    os.replace(part, ARCHIVE)
    with open(STORE + "/README.txt", "w") as f:
        f.write("The Pixel 11 guest's files, saved by `pixel-design vm save` on %s.\n`pixel-design vm start` puts them back by itself when they are missing after a restart of the PC.\nBy hand: zstd -dc lab.tar.zst | tar -C / --skip-old-files -xpf -\n" % time.strftime("%Y-%m-%d %H:%M"))
    print("saved, %.1f GB, in %d s" % (os.path.getsize(ARCHIVE) / 1e9, time.time() - t0))
    return 0


def restore():
    """Put back whatever is missing from the saved copy. Files that are there already are kept as they are."""
    if alive(): raise dev.PixelError("the guest is running")
    if not os.path.exists(ARCHIVE): raise dev.PixelError("no saved copy at %s. Is the 2 TB disk mounted?" % ARCHIVE)
    t0 = time.time()
    print("putting the guest's files back from %s (saved %s; a few minutes)" % (ARCHIVE, time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(ARCHIVE)))), flush=True)
    pipe(["zstd", "-q", "-dc", ARCHIVE], ["tar", "-C", "/", "--skip-old-files", "-xpf", "-"])
    print("put back in %d s" % (time.time() - t0))
    return 0


def window():
    if active(WINDOW): print("the window is open already"); return 0
    run(WINDOW, {}, "/usr/bin/python3", "-I", PROJECT + "/lean-boot/viewer.py", dev.FRAMES, LAB + "/work/touch.sock")
    print("window opened; closing it leaves the guest running")
    return 0


def main(a):
    verb = a[0] if a else "status"
    if verb == "start": return start(*a[1:2])
    if verb == "stop": return stop()
    if verb == "window": return window()
    if verb == "save": return save()
    if verb == "restore": return restore()
    if verb == "status":
        print("the machine is %s" % ("running" if alive() else "off"))
        if alive():
            from . import tools
            print(tools.status()[0])
        return 0
    raise dev.PixelError("vm start [dvt|mp] | stop | status | window | save | restore")
