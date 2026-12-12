#!/usr/bin/env python3
"""Read the observed CUBS FBPK v2 bundle and compare its storage metadata."""

import argparse
import hashlib
import json
import struct
import uuid
from pathlib import Path


SECURE_IMAGES = {"abl", "bl31", "gsa_bl1", "gsa_fw", "tzsw"}


def ascii_field(data):
    return data.split(b"\0", 1)[0].decode("ascii")


def read_fbpt(payload, name):
    version, lun, _, count = struct.unpack_from("<4I", payload, 4)
    if version != 2 or len(payload) != 64 + 136 * count:
        raise ValueError(f"unexpected FBPT records in {name}")
    disk_guid = str(uuid.UUID(ascii_field(payload[20:57])))
    rows = []
    for index in range(count):
        start = 64 + 136 * index
        record = payload[start:start + 136]
        size_field, flags_field = struct.unpack_from("<QI", record)
        rows.append({
            "name": ascii_field(record[12:48]),
            "size_field": size_field,
            "flags_field": flags_field,
            "type_guid": str(uuid.UUID(ascii_field(record[48:85]))),
            "partition_guid": str(uuid.UUID(ascii_field(record[85:122]))),
            "filesystem_hint": ascii_field(record[122:136]),
        })
    return {"lun": lun, "disk_guid": disk_guid, "partitions": rows}


def read_fbpk(bundle, compare):
    magic, version, header, entry_size = struct.unpack_from("<4sIII", bundle)
    if (magic, version, header, entry_size) != (b"FBPK", 2, 112, 104):
        raise ValueError("expected the audited CUBS FBPK v2 layout")
    count, total_size = struct.unpack_from("<II", bundle, 104)
    next_offset = header + entry_size * count
    if total_size != len(bundle) or next_offset > len(bundle):
        raise ValueError("FBPK header size or table is inconsistent")

    rows = []
    verified = set()
    for index in range(count):
        base = header + entry_size * index
        name = ascii_field(bundle[base + 4:base + 72])
        offset, size = struct.unpack_from("<QQ", bundle, base + 80)
        if offset < next_offset or size > len(bundle) - offset:
            raise ValueError(f"out-of-bounds or overlapping FBPK entry {index} ({name})")
        next_offset = offset + size
        payload = bundle[offset:next_offset]
        row = {"name": name, "offset": offset, "size": size,
               "sha256": hashlib.sha256(payload).hexdigest()}
        if payload.startswith(b"FBPT"):
            row["layout"] = read_fbpt(payload, name)
        if name == "ufs":
            row["magic"] = ascii_field(payload[:4])
        if compare and name in SECURE_IMAGES:
            if payload != (compare / f"{name}.img").read_bytes():
                raise ValueError(f"standalone factory image differs from FBPK entry {name}")
            verified.add(name)
        rows.append(row)

    if compare and verified != SECURE_IMAGES:
        raise ValueError("one or more requested secure entries are missing")
    return {
        "platform": ascii_field(bundle[16:32]),
        "build": ascii_field(bundle[32:96]),
        "matches_standalone_factory_images": sorted(verified),
        "entries": rows,
    }


def read_super_metadata(data):
    offset = 4096
    magic, major, minor, header_size = struct.unpack_from("<IHHI", data, offset)
    if (magic, major, minor) != (0x414C5030, 10, 2) or header_size != 256:
        raise ValueError("expected stock super_empty metadata layout")
    table_size, = struct.unpack_from("<I", data, offset + 44)
    header = bytearray(data[offset:offset + header_size])
    tables = data[offset + header_size:]
    if len(tables) != table_size:
        raise ValueError("metadata tables size disagrees with the image size")
    header_hash = bytes(header[12:44])
    header[12:44] = bytes(32)
    if hashlib.sha256(header).digest() != header_hash:
        raise ValueError("super metadata header checksum mismatch")
    if hashlib.sha256(tables).digest() != header[48:80]:
        raise ValueError("super metadata table checksum mismatch")

    block_offset, count, width = struct.unpack_from("<III", header, 116)
    if (count, width) != (1, 64) or block_offset + width > len(tables):
        raise ValueError("unexpected super block-device table")
    first_sector, alignment, alignment_offset, size = struct.unpack_from(
        "<QIIQ", tables, block_offset)
    return {
        "name": ascii_field(tables[block_offset + 24:block_offset + 60]),
        "size_bytes": size,
        "alignment_bytes": alignment,
        "alignment_offset_bytes": alignment_offset,
        "first_logical_sector_512b": first_sector,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--compare", type=Path, help="directory of separately extracted secure images")
    parser.add_argument("--super-empty", type=Path, help="stock super_empty.img for the size cross-check")
    args = parser.parse_args()
    report = read_fbpk(args.bundle.read_bytes(), args.compare)
    if args.super_empty:
        metadata = read_super_metadata(args.super_empty.read_bytes())
        matches = [
            row["size_field"] for entry in report["entries"] if "layout" in entry
            for row in entry["layout"]["partitions"] if row["name"] == metadata["name"]
        ]
        if matches != [metadata["size_bytes"]]:
            raise ValueError("FBPT and Android dynamic-partition metadata disagree")
        report["checked_super_block_device"] = metadata
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
