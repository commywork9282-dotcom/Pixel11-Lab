#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import struct
import subprocess
import tempfile
import time
from pathlib import Path


def vbmeta_digest(stock):

    def vbmeta(name):
        data = next(d / f"{name}.img" for d in stock if (d / f"{name}.img").exists()).read_bytes()
        if data[:4] != b"AVB0":
            footer = data[-64:]
            if footer[:4] != b"AVBf":
                raise ValueError(f"{name} has no AVB metadata")
            offset, size = struct.unpack_from(">QQ", footer, 20)
            data = data[offset:offset + size]
        auth, aux = struct.unpack_from(">QQ", data, 12)
        return data[:256 + auth + aux], 256 + auth

    digest, total, pending = hashlib.sha256(), 0, ["vbmeta"]
    while pending:
        data, aux = vbmeta(pending.pop(0))
        digest.update(data)
        total += len(data)
        offset, size = struct.unpack_from(">QQ", data, 96)
        position, end, chained = aux + offset, aux + offset + size, []
        while position < end:
            tag, length = struct.unpack_from(">QQ", data, position)
            body = data[position + 16:position + 16 + length]
            if tag == 4:
                name_length, = struct.unpack_from(">I", body, 4)
                chained.append(body[76:76 + name_length].decode())
            position += 16 + length
        pending = chained + pending
    return digest.hexdigest(), total


def cpio(files):
    out = bytearray()
    for number, (name, data) in enumerate([*files.items(), ("TRAILER!!!", b"")], 1):
        path = name.encode() + b"\0"
        mode = 0o100644 if name != "TRAILER!!!" else 0
        fields = (number, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(path), 0)
        out += b"070701" + b"".join(b"%08X" % field for field in fields) + path
        out += bytes(-len(out) % 4) + data
        out += bytes(-len(out) % 4)
    return bytes(out)


def main():
    parser = argparse.ArgumentParser(description='Boot the stock kernel, ramdisks and partitions on the lean CUBS tree.')
    parser.add_argument("--qemu", required=True)
    parser.add_argument("--prepared", type=Path, required=True, help="output of lab.py prepare")
    parser.add_argument("--stock", type=Path, nargs="+", required=True)
    parser.add_argument("--dtb", type=Path, required=True, help="output of lean-tree.py")
    parser.add_argument("--socket", type=Path, required=True, help="factory-disk.py NBD socket")
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=180)
    parser.add_argument("--memory-mib", type=int, default=4096)
    parser.add_argument("--fstab", type=Path, help="lab fstab, named fstab.<suffix>; installed in RAM")
    parser.add_argument("--debug", action="store_true", help="Android's own force_debuggable switch: log console")
    parser.add_argument("--console", type=Path, help="serial console as a Unix socket instead of stdin")
    parser.add_argument("--quiet", action="store_true", help="kernel errors only on the serial port")
    parser.add_argument("--qmp", type=Path, help="QEMU control socket")
    parser.add_argument("--data", type=Path, help="qcow2 from mkdata.py that keeps guest writes between boots")
    parser.add_argument("--screen", type=Path, help="VNC socket for viewer.py")
    parser.add_argument("--touch", type=Path, help="second QEMU control socket, for viewer.py")
    parser.add_argument("--cpu", default="max,sve-max-vq=1,sme=off,pmu=off")
    parser.add_argument("--internet", action="store_true", help="attach virtual Ethernet with internet access")
    parser.add_argument("--adb", type=int, metavar="PORT",
                        help="forward this host's 127.0.0.1:PORT to guest adb")
    parser.add_argument("--graphics", choices=("gpu", "cpu"),
                        help="screen and touch; gpu draws on the host's graphics card and needs the gpu /odm layer")
    parser.add_argument("--frames", type=Path, help="file that always holds the guest's current screen, for viewer.py")
    parser.add_argument("--device", action="append", default=[], help="extra QEMU -device")
    args = parser.parse_args()

    digest, size = vbmeta_digest(args.stock)
    config = (args.prepared / "vendor_boot/bootconfig").read_text().splitlines()
    config += ["androidboot." + item for item in (
        "hardware=malibu", "hardware.platform=malibu", "slot_suffix=_a", "force_normal_boot=1",
        "verifiedbootstate=orange", "vbmeta.device_state=unlocked", "vbmeta.hash_alg=sha256",
        "vbmeta.avb_version=1.3", "veritymode=enforcing", f"vbmeta.size={size}",
        f"vbmeta.digest={digest}", "serialno=CUBSLAB0001", "revision=DVT1.0", "boot_timeout=7200")]
    devices = list(args.device)
    if args.graphics:
        screen = "bus=pcie.0,addr=2,xres=1080,yres=2424"
        if args.graphics == "gpu":
            devices.append(f"virtio-gpu-rutabaga-pci,{screen},gfxstream-vulkan=on,hostmem=4G")
            config.append("androidboot.hardware.gltransport=virtio-gpu-asg")
        else:
            devices.append(f"virtio-gpu-pci,{screen}")
        devices.append("virtio-multitouch-pci,bus=pcie.0,addr=3")
    config += [f"androidboot.fstab_suffix={args.fstab.suffix[1:]}"] if args.fstab else []
    text = ("\n".join(line for line in config if line) + "\n").encode()
    text += bytes(-len(text) % 4)
    ramdisk = (args.prepared / "stock-initramfs.cpio").read_bytes()
    ramdisk += bytes(-len(ramdisk) % 4)
    extra = {}
    if args.fstab:
        extra["first_stage_ramdisk/system/etc/" + args.fstab.name] = args.fstab.read_bytes()
    if args.debug:
        extra["force_debuggable"] = b""
        extra["adb_debug.prop"] = (b"ro.adb.secure=0\n"
                                   + (b"service.adb.tcp.port=5555\n" if args.adb else b"") +
                                   b"persist.device_config.configuration.disable_rescue_party=true\n")
    if extra:
        ramdisk += cpio(extra)
    header = (args.prepared / "vendor_boot.header.txt").read_text().splitlines()
    vendor = next(line.partition(": ")[2] for line in header if line.startswith("vendor command line args: "))
    command_line = (f"{vendor} google_8250.nr_uarts=4 printk.devkmsg=on "
                    "earlycon=pl011,mmio32,0x09000000 console=ttyAMA0,115200 arm64.nopauth "
                    + ("loglevel=1" if args.quiet else "loglevel=8 ignore_loglevel"))
    args.log.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.log.parent) as directory:
        initrd = Path(directory, "initrd.img")
        initrd.write_bytes(ramdisk + text + struct.pack("<II", len(text), sum(text) & 0xFFFFFFFF)
                           + b"#BOOTCONFIG\n")
        if args.data:
            disk = ["-blockdev", f"driver=nbd,node-name=base,read-only=on,server.type=unix,server.path={args.socket}",
                    "-blockdev", f"driver=qcow2,node-name=disk,discard=unmap,backing=base,"
                                 f"file.driver=file,file.discard=unmap,file.filename={args.data}"]
        else:
            disk = ["-drive", f"if=none,id=disk,snapshot=on,format=raw,file=nbd+unix:///?socket={args.socket}"]
        command = [
            args.qemu, "-no-user-config", "-nodefaults",
            "-M", "cubs-gic-lab,gic-version=3,boot-ecam=on", "-accel", "tcg,thread=multi,tb-size=2048",
            "-cpu", args.cpu, "-smp", "7", "-m", f"{args.memory_mib}M", "-display", "none",
            "-monitor", "none", "-no-reboot",
            *disk,
            "-device", "ufs,id=ufs0,bus=pcie.0,addr=1", "-device", "ufs-lu,bus=ufs0,drive=disk,lun=0",
            "-kernel", str(args.prepared / "cubs-4k.Image"), "-initrd", str(initrd),
            "-dtb", str(args.dtb), "-append", command_line]
        if args.console:
            command += ["-chardev", f"socket,id=uart,path={args.console},server=on,wait=off,logfile={args.log}",
                        "-serial", "chardev:uart"]
        else:
            command += ["-serial", "stdio"]
        if args.qmp:
            command += ["-qmp", f"unix:{args.qmp},server=on,wait=off"]
        if args.touch:
            command += ["-qmp", f"unix:{args.touch},server=on,wait=off"]
        if args.screen:
            command[command.index("-display"):command.index("-display") + 2] = []
            command += ["-vnc", f"unix:{args.screen},share=ignore"]
        if args.internet or args.adb:
            network = "user,id=net" if args.internet else "user,id=net,restrict=on"
            if args.adb:
                network += f",hostfwd=tcp:127.0.0.1:{args.adb}-:5555"
            command += ["-netdev", network,
                        "-device", "virtio-net-pci,netdev=net,bus=pcie.0,addr=4"]
        for device in devices:
            command += ["-device", device]
        started = time.time()
        with (args.log.with_suffix(".qemu.txt") if args.console else args.log).open("wb") as output:
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=output,
                                       stderr=subprocess.STDOUT,
                                       env=dict(os.environ, TMPDIR=directory,
                                                CUBS_PANEL=os.environ.get("CUBS_PANEL", "60,65,146"),
                                                **({"CUBS_SCREEN": str(args.frames)} if args.frames else {})),
                                       preexec_fn=lambda: os.nice(5))
            try:
                process.wait(args.seconds)
                status = {"qemu_exit": process.returncode, "timed_out": False}
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait(10)
                status = {"qemu_exit": None, "timed_out": True}
    args.log.with_suffix(".json").write_text(json.dumps(
        {"argv": command, "seconds": round(time.time() - started), **status}, indent=2) + "\n")
    print(args.log, status)
    if status["timed_out"]:
        return 124
    code = status["qemu_exit"]
    return code if code >= 0 else 128 - code


if __name__ == "__main__":
    raise SystemExit(main())
