#!/usr/bin/env python3
"""Prepare stock boot components and run a bounded, serial-only QEMU lab."""

import argparse
import json
import resource
import shutil
import subprocess
import sys
from pathlib import Path


def prepare(args):
    args.output.mkdir(parents=True, exist_ok=True)
    for name in ("boot", "init_boot", "vendor_boot", "vendor_kernel_boot"):
        with (args.output / f"{name}.header.txt").open("w") as report:
            subprocess.run(
                [sys.executable, str(args.unpack_bootimg), "--boot_img", str(args.stock / f"{name}.img"),
                 "--out", str(args.output / name)],
                stdout=report,
                check=True,
            )
    subprocess.run([args.lz4, "-df", str(args.output / "boot/kernel"), str(args.output / "cubs-4k.Image")],
                   check=True)
    fragments = ("vendor_boot/vendor_ramdisk00", "vendor_kernel_boot/vendor_ramdisk00", "init_boot/ramdisk")
    with (args.output / "stock-initramfs.cpio").open("wb") as assembled:
        for name in fragments:
            subprocess.run([args.lz4, "-dc", str(args.output / name)], stdout=assembled, check=True)


def boot_arguments(prepared):
    header = (prepared / "vendor_boot.header.txt").read_text()
    original = next(line.partition(": ")[2] for line in header.splitlines()
                    if line.startswith("vendor command line args: "))
    bootconfig = " ".join((prepared / "vendor_boot/bootconfig").read_text().splitlines())
    lab = (
        "printk.devkmsg=on androidboot.hardware=malibu androidboot.hardware.platform=malibu "
        "androidboot.slot_suffix=_a androidboot.force_normal_boot=1"
    )
    return f"{original} {bootconfig} {lab}"


def cap_log_files():
    limit = 32 * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))


def probe(args):
    machine = f"{args.machine},gic-version=3"
    if args.secure:
        machine += ",secure=on"
    if args.virtualization:
        machine += ",virtualization=on"
    if args.sgia:
        if args.machine != "cubs-gic-lab" or args.dtb is None:
            raise ValueError("--sgia requires cubs-gic-lab and an explicit --dtb")
        machine += ",sgia=on"
    if args.aonss_mba:
        if not args.sgia:
            raise ValueError("--aonss-mba requires --sgia")
        machine += ",aonss-mba=on"
    if args.experimental_aonss_major is not None:
        if not args.aonss_mba or args.scenario != "init":
            raise ValueError("--experimental-aonss-major requires the AONSS init probe")
        revision = args.experimental_aonss_major << 24
        machine += f",aonss-mba-profile={revision:#010x}" + ":4:16:16" * 4
    if args.experimental_aoc_mba:
        if args.experimental_aonss_major is None:
            raise ValueError("--experimental-aoc-mba requires a synthetic revision")
        machine += f",aoc-mba-extra={args.experimental_aoc_mba}"
    if args.psci_topology:
        if args.machine != "cubs-gic-lab" or args.dtb is None:
            raise ValueError("--psci-topology requires cubs-gic-lab and an explicit --dtb")
        machine += ",psci-topology=on"
    command = [
        args.qemu, "-no-user-config", "-nodefaults", "-M", machine, "-accel", "tcg",
        "-cpu", args.cpu, "-smp", str(args.smp), "-m", f"{args.memory_mib}M", "-display", "none",
        "-monitor", "none", "-serial", "stdio", "-no-reboot",
    ]
    if args.bios_dir:
        command.extend(["-L", str(args.bios_dir)])
    trace_file = args.mmio_log or args.exception_log
    if trace_file:
        trace_file.parent.mkdir(parents=True, exist_ok=True)
        command.extend(["-d", "guest_errors,unimp" if args.mmio_log else "int",
                        "-D", str(trace_file)])
    if args.aonss_trace:
        if not args.aonss_mba:
            raise ValueError("--aonss-trace requires --aonss-mba")
        args.aonss_trace.parent.mkdir(parents=True, exist_ok=True)
        trace_path = str(args.aonss_trace).replace(",", ",,")
        command.extend(["-trace", f"enable=cubs_mba_*,file={trace_path}"])
    if args.scenario == "control":
        if args.control_image is None:
            raise ValueError("the control scenario requires --control-image")
        command.extend(["-kernel", str(args.control_image)])
    else:
        command.extend(["-kernel", str(args.prepared / "cubs-4k.Image")])
        console = "earlycon=pl011,mmio32,0x09000000 console=ttyAMA0,115200 loglevel=8 ignore_loglevel panic=-1"
        if args.scenario == "init":
            command.extend(["-initrd", str(args.prepared / "stock-initramfs.cpio")])
            console = f"{boot_arguments(args.prepared)} {console}"
        if args.scenario == "stock-tree" and args.dtb is None:
            raise ValueError("stock-tree requires the chosen base+overlay in --dtb")
        if args.dtb is not None:
            command.extend(["-dtb", str(args.dtb)])
        command.extend(["-append", console])

    args.log.parent.mkdir(parents=True, exist_ok=True)
    with args.log.open("wb") as output:
        try:
            result = subprocess.run(command, stdout=output, stderr=subprocess.STDOUT,
                                    timeout=args.seconds, preexec_fn=cap_log_files)
            status = {"qemu_exit": result.returncode, "timed_out": False}
        except subprocess.TimeoutExpired:
            status = {"qemu_exit": None, "timed_out": True}
    metadata = args.log.with_suffix(".json")
    if args.experimental_aonss_major is not None:
        status["experimental_aonss_major"] = args.experimental_aonss_major
    if args.experimental_aoc_mba:
        status["experimental_aoc_mba"] = args.experimental_aoc_mba
    metadata.write_text(json.dumps({"scenario": args.scenario, "argv": command, **status}, indent=2) + "\n")
    print(f"{args.log}: {status}")
    if args.scenario == "control" and b"AArch64 entry, DTB and PL011 OK" not in args.log.read_bytes():
        raise SystemExit("control did not reach the known-good UART marker")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    operations = parser.add_subparsers(required=True, dest="operation")
    unpack = operations.add_parser("prepare")
    unpack.add_argument("--stock", type=Path, required=True)
    unpack.add_argument("--output", type=Path, required=True)
    unpack.add_argument("--unpack-bootimg", type=Path, required=True)
    unpack.add_argument("--lz4", default=shutil.which("lz4") or "lz4")
    unpack.set_defaults(run=prepare)
    run = operations.add_parser("probe")
    run.add_argument("scenario", choices=("control", "kernel", "init", "stock-tree"))
    run.add_argument("--qemu", default="qemu-system-aarch64")
    run.add_argument("--bios-dir", type=Path)
    run.add_argument("--prepared", type=Path, required=True)
    run.add_argument("--control-image", type=Path)
    run.add_argument("--dtb", type=Path)
    run.add_argument("--machine", choices=("virt", "cubs-gic-lab"), default="virt")
    run.add_argument("--cpu", default="max")
    run.add_argument("--smp", type=int, choices=range(1, 8), default=2)
    run.add_argument("--memory-mib", type=int, default=1536)
    run.add_argument("--secure", action="store_true", help="enable QEMU EL3")
    run.add_argument("--virtualization", action="store_true", help="enable QEMU EL2")
    run.add_argument("--sgia", action="store_true", help="enable the experimental CUBS SGIA model")
    run.add_argument("--aonss-mba", action="store_true", help="enable the AONSS mailbox transport")
    run.add_argument("--experimental-aonss-major", type=int, choices=(1, 2, 3),
                     help="select a synthetic revision branch for this init probe")
    run.add_argument("--experimental-aoc-mba", choices=("adsp", "adsp-ambss"),
                     help="apply that synthetic profile to additional AoC doorbell banks")
    run.add_argument("--psci-topology", action="store_true", help="preserve stock PSCI power-domain DT nodes")
    run.add_argument("--seconds", type=int, choices=range(1, 181), default=15, metavar="1..180")
    run.add_argument("--log", type=Path, required=True)
    tracing = run.add_mutually_exclusive_group()
    tracing.add_argument("--mmio-log", type=Path)
    tracing.add_argument("--exception-log", type=Path)
    tracing.add_argument("--aonss-trace", type=Path, help="record AONSS MMIO to a separate file")
    run.set_defaults(run=probe)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
