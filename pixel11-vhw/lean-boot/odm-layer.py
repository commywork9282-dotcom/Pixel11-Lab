#!/usr/bin/env python3
"""Build the lab's read-only /odm image: open replacements for hardware the lab lacks.

Factory images stay untouched. /odm is Android's own override layer; the factory
system image ships it as links into /vendor/odm, which the layer copies verbatim.
Every file gets the label the stock policy already assigns to that role.
"""

import argparse
import io
import json
import subprocess
import tarfile
import tempfile
from pathlib import Path

SELINUX_FILES = {
    "odm_file_contexts": "file_contexts_file", "odm_hwservice_contexts": "hwservice_contexts_file",
    "odm_mac_permissions.xml": "mac_perms_file", "odm_property_contexts": "property_contexts_file",
    "odm_seapp_contexts": "seapp_contexts_file", "odm_sepolicy.cil": "sepolicy_file", "precompiled_sepolicy": "sepolicy_file",
    "odm_service_contexts": "vendor_service_contexts_file"}


def label(path, kind):
    """Labels from the stock plat_file_contexts rules for /odm; kind overrides for executables."""
    if kind:
        return kind
    if path.startswith("etc/selinux/") and path.rsplit("/", 1)[1] in SELINUX_FILES:
        return SELINUX_FILES[path.rsplit("/", 1)[1]]
    if path == "etc" or path.startswith("etc/"):
        return "vendor_configs_file"
    if path == "lib64/hw":
        return "vendor_hal_file"
    if path == "lib64/egl" or path.startswith("lib64/egl/"):
        return "same_process_hal_file"
    for directory, name in (("usr/keylayout", "vendor_keylayout_file"), ("usr/keychars", "vendor_keychars_file"),
                            ("usr/idc", "vendor_idc_file"), ("overlay", "vendor_overlay_file")):
        if path == directory or path.startswith(directory + "/"):
            return name
    return "vendor_file"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True, help="JSON: list of {path, from|text, mode, label}")
    parser.add_argument("--root", type=Path, required=True, help="base directory for relative 'from' paths")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mkfs", default="mkfs.erofs")
    args = parser.parse_args()

    files = {}
    for item in json.loads(args.plan.read_text()):
        if item["path"] in files:
            raise ValueError(f"{item['path']} is listed twice")
        source = item["from"] if "from" in item else None
        data = item["text"].encode() if source is None else (args.root / source).read_bytes()
        files[item["path"]] = (data, int(item.get("mode", "0644"), 8), item.get("label"))
    directories = {""}
    for path in files:
        parts = path.split("/")[:-1]
        directories.update("/".join(parts[:i + 1]) for i in range(len(parts)))

    with tempfile.TemporaryDirectory(dir=args.output.parent) as scratch:
        archive = Path(scratch, "odm.tar")
        with tarfile.open(archive, "w", format=tarfile.PAX_FORMAT) as tar:
            for path in sorted(directories | set(files)):
                info = tarfile.TarInfo("./" + path if path else "./")
                info.mtime = 1230768000
                kind = None
                if path in directories:
                    info.type, info.mode, info.gid, data = tarfile.DIRTYPE, 0o755, 2000, b""
                else:
                    data, info.mode, kind = files[path]
                    info.gid = 2000 if path.startswith("bin/") else 0
                    info.size = len(data)
                info.pax_headers = {"SCHILY.xattr.security.selinux": f"u:object_r:{label(path, kind)}:s0"}
                tar.addfile(info, io.BytesIO(data))
        args.output.unlink(missing_ok=True)
        subprocess.run([args.mkfs, "--tar=f", "-b4096", "-T1230768000", "-U", "c0b5c0b5-0000-4000-8000-000000000001",
                        "-x1", str(args.output), str(archive)], check=True, stdout=subprocess.DEVNULL)
    print(args.output, args.output.stat().st_size, "bytes", len(files), "files")


if __name__ == "__main__":
    main()
