#!/usr/bin/env python3
"""Inventory and extract Google's pinned cubs factory ZIP without flashing it."""

import argparse
import contextlib
import hashlib
import io
import json
import shutil
import struct
import tempfile
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen


BUILD = "CP4A.261205.008.B2"
SLUG = BUILD.lower()
FACTORY = f"cubs-{SLUG}-factory-3d9b83d6.zip"
URL = "https://dl.google.com/dl/android/aosp/" + FACTORY
SHA256 = "3d9b83d6983f35a13bada41295983e48f86af93e7161c424f826bd56adc03707"
INNER = f"cubs-{SLUG}/image-cubs-{SLUG}.zip"
BUFFER = 4 * 1024 * 1024
BOOT_FILES = (
    "android-info.txt", "fastboot-info.txt", "boot.img", "init_boot.img",
    "vendor_boot.img", "vendor_kernel_boot.img", "dtbo.img", "kernel_16k",
    "ramdisk_16k.img", "super_empty.img", "system_dlkm.img", "vendor_dlkm.img",
    "vbmeta.img", "vbmeta_system.img", "vbmeta_vendor.img", "pvmfw.img",
)


class ArchiveReader(io.RawIOBase):
    """Read from an HTTP archive or bounded slice of a seekable archive."""

    def __init__(self, *, size, fetch):
        super().__init__()
        self.size = size
        self.position = 0
        self.fetch = fetch

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=io.SEEK_SET):
        if whence == io.SEEK_CUR:
            offset += self.position
        elif whence == io.SEEK_END:
            offset += self.size
        elif whence != io.SEEK_SET:
            raise ValueError("invalid seek origin")
        if offset < 0:
            raise OSError("negative archive offset")
        self.position = offset
        return offset

    def read(self, size=-1):
        available = max(0, self.size - self.position)
        count = available if size < 0 else min(available, size)
        if not count:
            return b""
        data = self.fetch(self.position, count)
        if len(data) != count:
            raise OSError(f"incomplete archive read at {self.position}")
        self.position += count
        return data


def factory_reader():
    with urlopen(Request(URL, method="HEAD"), timeout=20) as response:
        size = int(response.headers["Content-Length"])

    def fetch(offset, count):
        end = offset + count - 1
        request = Request(URL, headers={
            "Range": f"bytes={offset}-{end}", "Accept-Encoding": "identity",
        })
        with urlopen(request, timeout=45) as response:
            expected = f"bytes {offset}-{end}/{size}"
            if response.status != 206 or response.headers.get("Content-Range") != expected:
                raise OSError(f"unexpected download range for {offset}-{end}")
            return response.read()

    return ArchiveReader(size=size, fetch=fetch)


def payload_offset(source, entry):
    source.seek(entry.header_offset)
    header = source.read(30)
    if len(header) != 30 or header[:4] != b"PK\x03\x04":
        raise ValueError(f"invalid ZIP member header for {entry.filename}")
    return entry.header_offset + 30 + sum(struct.unpack_from("<HH", header, 26))


@contextlib.contextmanager
def open_factory(local_archive):
    if local_archive is None:
        source = factory_reader()
        provenance = "official HTTPS byte ranges and ZIP member CRC32"
    else:
        source = local_archive.open("rb")
        provenance = "complete archive SHA-256 matched Google's published digest"
    with source:
        if local_archive is not None:
            if hashlib.file_digest(source, "sha256").hexdigest() != SHA256:
                raise ValueError(f"factory archive SHA-256 mismatch: {local_archive}")
            source.seek(0)
        with zipfile.ZipFile(source) as outer:
            entry = outer.getinfo(INNER)
            if entry.compress_type != zipfile.ZIP_STORED:
                raise ValueError("expected a stored nested ZIP in the pinned factory archive")
            offset = payload_offset(source, entry)

            def fetch(position, count):
                source.seek(offset + position)
                return source.read(count)

            with ArchiveReader(size=entry.file_size, fetch=fetch) as inner_reader:
                with zipfile.ZipFile(inner_reader) as inner:
                    info = inner.read("android-info.txt").decode()
                    boards = {
                        board for line in info.splitlines() if line.startswith("require board=")
                        for board in line.partition("=")[2].split("|")
                    }
                    if "cubs" not in boards:
                        raise ValueError(f"unexpected target board in android-info.txt: {info!r}")
                    yield outer, inner, offset, info, provenance


def members(archive, *, payload_base=None):
    inventory = []
    for entry in archive.infolist():
        row = {
            "name": entry.filename,
            "bytes": entry.file_size,
            "zip_bytes": entry.compress_size,
            "zip_method": entry.compress_type,
            "crc32": f"{entry.CRC:08x}",
        }
        if payload_base is not None and entry.compress_type == zipfile.ZIP_STORED:
            row["factory_payload_offset"] = payload_base + payload_offset(archive.fp, entry)
        inventory.append(row)
    return inventory


def extract(archive, name, output):
    entry = archive.getinfo(name)
    if entry.is_dir() or not Path(name).name:
        raise ValueError(f"not a regular member: {name}")
    destination = output / Path(name).name
    if destination.exists():
        raise FileExistsError(f"{destination} already exists; use an empty extraction directory")
    handle = tempfile.NamedTemporaryFile(dir=output, prefix=f".{destination.name}.", delete=False)
    partial = Path(handle.name)
    try:
        with handle, archive.open(entry) as source:
            shutil.copyfileobj(source, handle, BUFFER)
        with partial.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        partial.chmod(0o444)
        destination.hardlink_to(partial)
    finally:
        partial.unlink(missing_ok=True)
    return {"member": name, "bytes": entry.file_size, "sha256": digest}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="use a complete, locally verified factory ZIP")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("action", choices=("inventory", "boot", "extract"))
    parser.add_argument("files", nargs="*", help="explicit nested member names for extract")
    args = parser.parse_args()
    if (args.action == "extract") != bool(args.files):
        parser.error("only 'extract' takes an explicit nonempty member list")
    args.output.mkdir(parents=True, exist_ok=True)
    with open_factory(args.archive) as (outer, inner, offset, info, provenance):
        if args.action == "inventory":
            report = {
                "url": URL, "published_sha256": SHA256, "provenance": provenance,
                "android_info": info, "outer": members(outer),
                "inner": members(inner, payload_base=offset),
            }
        else:
            selected = BOOT_FILES if args.action == "boot" else args.files
            report = {"provenance": provenance, "members": []}
            for name in selected:
                row = extract(inner, name, args.output)
                report["members"].append(row)
                print(f"Extracted {row['bytes']:>10} bytes  {name}", flush=True)
            if args.action == "boot":
                for name in outer.namelist():
                    if Path(name).name.startswith(("bootloader-cubs-", "radio-cubs-")):
                        row = extract(outer, name, args.output)
                        report["members"].append(row)
        target = args.output / (args.action + "-manifest.json")
        target.write_text(json.dumps(report, indent=2) + "\n")
        print(target)


if __name__ == "__main__":
    main()
