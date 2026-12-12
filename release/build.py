#!/usr/bin/env python3
import argparse
import hashlib
import lzma
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
RELEASE = ROOT / "release"
CHECKPOINTS = ROOT / "pixel11-vhw/checkpoints"
LIBS = (
    "ld-linux-x86-64.so.2", "libc.so.6", "libm.so.6",
    "libpthread.so.0", "libdl.so.2", "librt.so.1",
    "libz.so.1", "libpixman-1.so.0", "libfdt.so.1", "libglib-2.0.so.0",
    "libatomic.so.1", "libpcre2-8.so.0", "libstdc++.so.6", "libgcc_s.so.1",
    "libxxhash.so.0", "liblz4.so.1",
)
DOC_PACKAGES = (
    "libc6", "libgcc-s1", "libstdc++6", "zlib1g", "libpixman-1-0", "libfdt1",
    "libglib2.0-0t64", "libatomic1", "libpcre2-8-0", "libxxhash0", "liblz4-1",
)
UNPACK_SHA256 = "06b54dd9a07c5281778e29e234e76f6e3faee8bf0c904a5ef88fdee30eeed12e"
ROM_SHA256 = "26be36901db7f8181c306cc62bd74891d8646528965a78e40cceadba5dd7c8e7"
LZ4_SHA256 = "4be960d6f6b0d7ef69e01a9e1a056591c17b8687e9851db128018b2ac5f01da0"
DTB_SHA256 = {
    "dvt": "9049355afd194f6dfc7f93a38b03de29a224cecf8d386e5f539c47aa5e63fd2b",
    "mp": "dff3480adcf1feb4dda0e5d88a952efba693ddad748e4cce2bbe1c8f456bf74e",
}


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def verify_inputs(args):
    for line in (CHECKPOINTS / "SHA256SUMS").read_text().splitlines():
        expected, name = line.split()
        if digest(CHECKPOINTS / name) != expected:
            raise ValueError(f"Checkpoint checksum mismatch: {name}")
    if digest(args.unpack_bootimg) != UNPACK_SHA256:
        raise ValueError("Unexpected unpack_bootimg.py checksum")
    if digest(args.qemu_source / "pc-bios/efi-virtio.rom") != ROM_SHA256:
        raise ValueError("Unexpected QEMU virtio ROM checksum")
    if digest(args.lz4) != LZ4_SHA256:
        raise ValueError("Unexpected lz4 checksum")


def unpack_xz(name, target, executable=False):
    with lzma.open(CHECKPOINTS / name) as source, target.open("wb") as out:
        shutil.copyfileobj(source, out)
    if executable:
        target.chmod(0o755)


def archive_members(archive, prefix, names, directory):
    with tarfile.open(CHECKPOINTS / archive) as payload:
        for name in names:
            with payload.extractfile(prefix + name) as source, (directory / name).open("wb") as out:
                shutil.copyfileobj(source, out)


def bundle(args, stage):
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "out", "evidence",
                                   "REPORT.md", "DEVELOPMENT.md")
    for name in ("pixel11-vhw", "pixel-design"):
        shutil.copytree(ROOT / name, stage / name, ignore=ignore)
    for name in ("NOTICE", "README.md"):
        shutil.copyfile(ROOT / name, stage / name)
    shutil.copytree(RELEASE, stage / "release", ignore=ignore)
    for name in ("START.md", "START.ru.md", "start-pixel11.sh",
                 "Start Pixel 11.cmd", "start-pixel11.ps1"):
        shutil.copy2(RELEASE / name, stage / name)
    (stage / "start-pixel11.sh").chmod(0o755)

    runtime = stage / "runtime"
    for name in ("bin", "lib", "share/qemu"):
        (runtime / name).mkdir(parents=True, exist_ok=True)
    for name in ("qemu", "lz4"):
        shutil.copyfile(RELEASE / name, runtime / name)
        (runtime / name).chmod(0o755)
    for name in LIBS:
        shutil.copyfile(args.system_libs / name, runtime / "lib" / name)
    (runtime / "lib/ld-linux-x86-64.so.2").chmod(0o755)
    shutil.copyfile(args.lz4, runtime / "bin/lz4")
    (runtime / "bin/lz4").chmod(0o755)
    shutil.copyfile(args.unpack_bootimg, runtime / "unpack_bootimg.py")
    shutil.copyfile(args.qemu_source / "pc-bios/efi-virtio.rom", runtime / "share/qemu/efi-virtio.rom")
    for name in ("COPYING", "COPYING.LIB"):
        shutil.copyfile(args.qemu_source / name, runtime / name)
    licenses = runtime / "licenses"
    licenses.mkdir()
    for package in DOC_PACKAGES:
        notice = Path("/usr/share/doc") / package / "copyright"
        if notice.is_file():
            shutil.copyfile(notice, licenses / f"{package}.txt")
    notice = args.lz4.parent.parent / "share/doc/lz4/copyright"
    if notice.is_file():
        shutil.copyfile(notice, licenses / "lz4.txt")

    unpack_xz("2026-12-11-qemu-system-aarch64.xz", runtime / "bin/qemu-system-aarch64", executable=True)
    unpack_xz("2026-12-11-odm-layer-gpu.img.xz", runtime / "odm-gpu.img")
    archive_members("2026-12-10-host-gpu-libs.tar.xz", "",
                    ("librutabaga_gfx_ffi.so.0", "libgfxstream_backend.so.0"), runtime / "lib")
    with tempfile.TemporaryDirectory() as directory:
        stock = Path(directory)
        archive_members("2026-12-10-lean-boot.tar.xz", "2026-12-10-lean-boot/dt/",
                        ("cubs-dvt.dtb", "cubs-mp.dtb"), stock)
        for board, expected in DTB_SHA256.items():
            target = runtime / f"lean-{board}.dtb"
            subprocess.run([sys.executable, str(ROOT / "pixel11-vhw/lean-boot/lean-tree.py"),
                            "--dtb", str(stock / f"cubs-{board}.dtb"),
                            "--output", str(target)], check=True)
            if digest(target) != expected:
                raise ValueError(f"Unexpected device tree checksum: {board}")


def pack(stage, output, tag):
    linux = output / f"Pixel11-Lab-{tag}-linux-x86_64.tar.gz"
    windows = output / f"Pixel11-Lab-{tag}-windows-wsl2-x86_64.zip"
    with tarfile.open(linux, "w:gz") as package:
        package.add(stage, arcname=stage.name)
    with zipfile.ZipFile(windows, "w", compression=zipfile.ZIP_DEFLATED) as package:
        for path in sorted(stage.rglob("*")):
            if path.is_file():
                package.write(path, path.relative_to(stage.parent))
    (output / "SHA256SUMS").write_text("".join(f"{digest(path)}  {path.name}\n" for path in (linux, windows)))
    print(linux, windows, sep="\n")


def main():
    parser = argparse.ArgumentParser(description="Build the Linux and Windows WSL 2 release bundles.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--system-libs", type=Path, default=Path("/usr/lib/x86_64-linux-gnu"))
    parser.add_argument("--qemu-source", type=Path, required=True)
    parser.add_argument("--unpack-bootimg", type=Path, required=True)
    parser.add_argument("--lz4", type=Path, required=True)
    parser.add_argument("--tree-only", action="store_true")
    args = parser.parse_args()
    verify_inputs(args)
    stage = args.output / "Pixel11-Lab"
    stage.mkdir(parents=True)
    bundle(args, stage)
    if not args.tree_only:
        pack(stage, args.output, args.tag)


if __name__ == "__main__":
    main()
