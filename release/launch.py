#!/usr/bin/env python3
import argparse
import ctypes
import fcntl
import os
import platform
import signal
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
VHW = ROOT / "pixel11-vhw"
LEAN = VHW / "lean-boot"
RUNTIME = ROOT / "runtime"
QEMU = RUNTIME / "qemu"
LZ4 = RUNTIME / "lz4"
BOOT_FILES = (
    "boot.img", "init_boot.img", "vendor_boot.img", "vendor_kernel_boot.img", "dtbo.img",
    "super_empty.img", "vbmeta.img", "vbmeta_system.img", "vbmeta_vendor.img", "pvmfw.img",
)


def python(script, *args):
    return [sys.executable, "-B", str(script), *(str(arg) for arg in args)]


def preflight(show_window):
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise RuntimeError("An x86-64 Linux host or x86-64 WSL 2 distribution is required.")
    if sys.version_info < (3, 11):
        raise RuntimeError("Python 3.11 or newer is required.")
    subprocess.run([QEMU, "--version"], check=True)
    subprocess.run([LZ4, "--version"], check=True)
    try:
        ctypes.CDLL("libvulkan.so.1")
    except OSError as exc:
        raise RuntimeError("Install your distribution's Vulkan loader and a working Vulkan driver.") from exc
    if show_window:
        try:
            import gi

            gi.require_version("Gtk", "3.0")
            from gi.repository import Gtk
            if not Gtk.init_check()[0]:
                raise RuntimeError("No graphical display found. On Windows, WSLg must be running.")
        except (ImportError, ValueError) as exc:
            raise RuntimeError("The viewer needs Python GObject and GTK 3. See START.md.") from exc


def prepare(state):
    firmware = state / "CP4A.261205.008.B2"
    if firmware.is_dir():
        return firmware
    with tempfile.TemporaryDirectory(prefix="prepare-", dir=state) as work:
        stage = Path(work) / firmware.name
        subprocess.run(
            python(VHW / "firmware.py", "--output", stage / "stock", "extract", *BOOT_FILES),
            check=True,
        )
        subprocess.run(
            python(VHW / "lab.py", "prepare", "--stock", stage / "stock",
                   "--output", stage / "parsed", "--unpack-bootimg", RUNTIME / "unpack_bootimg.py",
                   "--lz4", LZ4),
            check=True,
        )
        stage.rename(firmware)
    return firmware


@contextmanager
def managed(command, **kwargs):
    process = subprocess.Popen(command, start_new_session=True, **kwargs)
    try:
        yield process
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()


def wait_for_disk(process, path, log):
    for _ in range(300):
        if process.poll() is not None:
            raise RuntimeError(f"Factory disk stopped. See {log}.")
        try:
            with socket.socket(socket.AF_UNIX) as peer:
                peer.connect(str(path))
                return
        except (FileNotFoundError, ConnectionRefusedError):
            time.sleep(0.25)
    raise RuntimeError(f"Factory disk did not start. See {log}.")


def boot(args, firmware, session):
    stock = firmware / "stock"
    disk = session / "disk.sock"
    screen = session / "screen"
    touch = session / "touch.sock"
    disk_log = args.state / "disk.log"
    boot_log = args.state / "boot.log"
    print(f"Boot log: {boot_log}\nScreen file: {screen}", flush=True)
    dataset = python(LEAN / "factory-disk.py", "--stock", stock,
                     "--cache", args.cache_dir / "factory.bin", "--socket", disk,
                     "--odm", RUNTIME / "odm-gpu.img")
    with disk_log.open("w") as output, managed(dataset, stdout=output, stderr=subprocess.STDOUT) as server:
        wait_for_disk(server, disk, disk_log)
        overlay = args.state / "data.qcow2"
        if not overlay.exists():
            with tempfile.TemporaryDirectory(prefix="disk-", dir=args.state) as work:
                partial = Path(work) / "data.qcow2"
                subprocess.run(python(LEAN / "mkdata.py", QEMU, partial, disk), check=True)
                partial.rename(overlay)
        command = python(
            LEAN / "boot.py", "--qemu", QEMU, "--prepared", firmware / "parsed", "--stock", stock,
            "--dtb", RUNTIME / f"lean-{args.board}.dtb", "--socket", disk, "--log", boot_log,
            "--fstab", LEAN / "layer/fstab.cubslab", "--graphics", "gpu", "--data", overlay,
            "--console", session / "console.sock", "--frames", screen, "--touch", touch,
            "--memory-mib", args.memory_mib, "--seconds", args.seconds, "--quiet",
        )
        if args.internet:
            command.append("--internet")
        if args.adb_port:
            command.extend(("--adb", str(args.adb_port), "--debug"))
        with managed(command) as guest:
            if args.headless:
                return guest.wait()
            viewer = python(LEAN / "viewer.py", screen, touch, "--boot-log", boot_log)
            if args.adb_port:
                viewer.extend(("--adb", f"127.0.0.1:{args.adb_port}"))
            with managed(viewer):
                return guest.wait()


def main():
    base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    parser = argparse.ArgumentParser(description="Run the Pixel 11 Android 17 guest.")
    parser.add_argument("--state", type=Path, default=base / "pixel11-lab")
    parser.add_argument("--cache-dir", type=Path, help="store the factory download cache separately from the guest disk")
    parser.add_argument("--board", choices=("dvt", "mp"), default="dvt")
    parser.add_argument("--memory-mib", type=int, default=6144)
    parser.add_argument("--seconds", type=int, default=604800)
    parser.add_argument("--internet", action="store_true", help="connect Android through virtual Ethernet")
    parser.add_argument("--adb-port", type=int, choices=range(1024, 65536), metavar="PORT")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--check", action="store_true", help="check this host without downloading firmware")
    args = parser.parse_args()
    preflight(not args.headless)
    if args.check:
        print("Host checks passed.")
        return 0
    args.state = args.state.resolve()
    args.cache_dir = (args.cache_dir or args.state).resolve()
    args.state.mkdir(parents=True, exist_ok=True, mode=0o700)
    args.cache_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (args.state / "boot.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError(f"A guest is already using {args.state}.") from exc
        firmware = prepare(args.state)
        with tempfile.TemporaryDirectory(prefix="pixel11-", dir="/tmp") as session:
            return boot(args, firmware, Path(session))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"Pixel 11: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
