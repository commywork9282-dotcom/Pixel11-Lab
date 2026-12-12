#!/usr/bin/env python3
"""Build and verify a sparse raw CUBS super image from verified factory members."""

import argparse
import hashlib
import json
import os
import struct
import tempfile
import zlib
from collections import defaultdict
from pathlib import Path


GEOMETRY_BYTES = 4096
RESERVED = 4096
SECTOR = 512
HEADER_BYTES = 256
BUFFER = 1024 * 1024
TABLE_WIDTHS = (52, 24, 48, 64)


def checked_geometry(block):
    geometry = bytearray(block[:52])
    magic, size = struct.unpack_from("<II", geometry)
    expected = bytes(geometry[8:40])
    geometry[8:40] = bytes(32)
    if (magic, size) != (0x616C4467, 52) or hashlib.sha256(geometry).digest() != expected:
        raise ValueError("invalid liblp geometry")
    metadata_size, slots, block_size = struct.unpack_from("<III", geometry, 40)
    if not (0 < metadata_size <= (1 << 20) and metadata_size % SECTOR == 0
            and 0 < slots <= 4 and block_size == 4096):
        raise ValueError("unsupported metadata geometry")
    return metadata_size, slots, block_size


def decode_metadata(data):
    header = bytearray(data[:HEADER_BYTES])
    if struct.unpack_from("<IHHI", header) != (0x414C5030, 10, 2, HEADER_BYTES):
        raise ValueError("expected stock liblp metadata v10.2")
    table_size, = struct.unpack_from("<I", header, 44)
    tables = data[HEADER_BYTES:HEADER_BYTES + table_size]
    expected = bytes(header[12:44])
    header[12:44] = bytes(32)
    if hashlib.sha256(header).digest() != expected or len(tables) != table_size:
        raise ValueError("metadata header checksum or size mismatch")
    if hashlib.sha256(tables).digest() != header[48:80]:
        raise ValueError("metadata table checksum mismatch")
    rows = []
    next_offset = 0
    for index, width in enumerate(TABLE_WIDTHS):
        offset, count, size = struct.unpack_from("<III", header, 80 + index * 12)
        end = offset + count * size
        if size != width or offset != next_offset or end > len(tables):
            raise ValueError("unsupported metadata table layout")
        rows.append([tables[start:start + width] for start in range(offset, end, width)])
        next_offset = end
    if next_offset != len(tables) or len(rows[3]) != 1:
        raise ValueError("expected one physical super partition")
    return header, rows


def encode_metadata(header, rows):
    tables = bytearray()
    for index, (records, width) in enumerate(zip(rows, TABLE_WIDTHS)):
        struct.pack_into("<III", header, 80 + index * 12, len(tables), len(records), width)
        tables.extend(b"".join(records))
    struct.pack_into("<I", header, 44, len(tables))
    header[48:80] = hashlib.sha256(tables).digest()
    header[12:44] = bytes(32)
    header[12:44] = hashlib.sha256(header).digest()
    return bytes(header + tables)


def part_name(row):
    return row[:36].split(b"\0", 1)[0].decode("ascii")


def geometry_from_rows(rows):
    first_sector, alignment, displacement, size = struct.unpack_from("<QIIQ", rows[3][0])
    if not alignment or displacement or size % SECTOR:
        raise ValueError("unsupported super extent alignment")
    return first_sector * SECTOR, alignment, size


def copy_factory_payload(source, size, expected_crc, target=None):
    crc = 0
    digest = hashlib.sha256()
    remaining = size
    while remaining:
        chunk = source.read(min(BUFFER, remaining))
        if not chunk:
            raise ValueError("factory member is shorter than expected")
        crc = zlib.crc32(chunk, crc)
        digest.update(chunk)
        if target is not None:
            target.write(chunk)
        remaining -= len(chunk)
    if f"{crc:08x}" != expected_crc:
        raise ValueError("factory member CRC differs from the ZIP directory")
    return digest.hexdigest()


def factory_records(stock):
    inventory = json.loads((stock / "inventory-manifest.json").read_text())
    return {record["name"]: record for record in inventory["inner"]}


def partition_payload_name(name):
    return "system_other.img" if name == "system_b" else name[:-2] + ".img"


def plan_layout(template, records, chosen, include_system_other=False):
    geometry = template[:GEOMETRY_BYTES]
    metadata_size, slots, block_size = checked_geometry(geometry)
    header, rows = decode_metadata(template[GEOMETRY_BYTES:])
    if rows[1]:
        raise ValueError("the factory template already has extents")
    first_offset, alignment, super_size = geometry_from_rows(rows)
    metadata_start = RESERVED + 2 * GEOMETRY_BYTES
    if metadata_start + 2 * slots * metadata_size > first_offset:
        raise ValueError("metadata copies overlap logical partition space")
    active_names = {part_name(row)[:-2] for row in rows[0] if part_name(row).endswith("_a")}
    chosen = set(chosen) if chosen is not None else active_names
    if not chosen <= active_names:
        raise ValueError(f"unknown slot A partitions: {sorted(chosen - active_names)}")
    populated = {name + "_a" for name in chosen}
    if include_system_other:
        if not any(part_name(row) == "system_b" for row in rows[0]):
            raise ValueError("factory metadata has no system_b partition")
        populated.add("system_b")

    sources = []
    group_sizes = defaultdict(int)
    cursor = first_offset
    for index, row in enumerate(rows[0]):
        name = part_name(row)
        if name not in populated:
            continue
        image_name = partition_payload_name(name)
        record = records[image_name]
        size = record["bytes"]
        if not size or size % block_size:
            raise ValueError(f"{image_name} has invalid length for its factory record")
        attributes, _, _, group = struct.unpack_from("<4I", row, 36)
        if attributes != 1:
            raise ValueError(f"{name} is not a read-only factory logical partition")
        group_sizes[group] += size
        limit, = struct.unpack_from("<Q", rows[2][group], 40)
        if limit and group_sizes[group] > limit:
            raise ValueError(f"{name} exceeds its factory group limit")
        cursor = ((cursor + alignment - 1) // alignment) * alignment
        if cursor + size > super_size:
            raise ValueError(f"{name} does not fit the verified super geometry")
        rows[0][index] = row[:40] + struct.pack("<III", len(rows[1]), 1, group)
        rows[1].append(struct.pack("<QIQI", size // SECTOR, 0, cursor // SECTOR, 0))
        sources.append((image_name, cursor, record))
        cursor += size

    metadata = encode_metadata(header, rows)
    if len(metadata) > metadata_size:
        raise ValueError("new metadata exceeds the factory slot size")
    prefix = bytearray(first_offset)
    prefix[RESERVED:metadata_start] = geometry * 2
    for slot in range(2 * slots):
        start = metadata_start + slot * metadata_size
        prefix[start:start + len(metadata)] = metadata
    return super_size, bytes(prefix), sources


def build(stock, output, chosen, include_system_other):
    template = (stock / "super_empty.img").read_bytes()
    super_size, prefix, sources = plan_layout(
        template, factory_records(stock), chosen, include_system_other)
    for image_name, _, record in sources:
        if (stock / image_name).stat().st_size != record["bytes"]:
            raise ValueError(f"{image_name} has invalid length for its factory record")
    handle = tempfile.NamedTemporaryFile(dir=output.parent, prefix=f".{output.name}.", delete=False)
    temporary = Path(handle.name)
    try:
        with handle as disk:
            disk.truncate(super_size)
            disk.write(prefix)
            for image_name, offset, record in sources:
                disk.seek(offset)
                with (stock / image_name).open("rb") as image:
                    copy_factory_payload(image, record["bytes"], record["crc32"], disk)
        temporary.chmod(0o444)
        output.hardlink_to(temporary)
    finally:
        temporary.unlink()


def verify(stock, image):
    records = factory_records(stock)
    with image.open("rb") as disk:
        disk.seek(RESERVED)
        geometry = disk.read(GEOMETRY_BYTES)
        metadata_size, slots, _ = checked_geometry(geometry)
        if disk.read(GEOMETRY_BYTES) != geometry:
            raise ValueError("backup geometry differs")
        metadata = disk.read(metadata_size)
        _, rows = decode_metadata(metadata)
        for _ in range(2 * slots - 1):
            if disk.read(metadata_size) != metadata:
                raise ValueError("a metadata copy differs")
        first_offset, alignment, super_size = geometry_from_rows(rows)
        if super_size != image.stat().st_size:
            raise ValueError("super capacity differs from the metadata")
        previous_end = first_offset
        populated = []
        empty = []
        for row in rows[0]:
            name = part_name(row)
            _, first, count, _ = struct.unpack_from("<4I", row, 36)
            if count == 0:
                empty.append(name)
                continue
            if (not name.endswith("_a") and name != "system_b") or count != 1:
                raise ValueError("unexpected populated extent")
            sectors, kind, start, device = struct.unpack("<QIQI", rows[1][first])
            offset, size = start * SECTOR, sectors * SECTOR
            record = records[partition_payload_name(name)]
            if (kind or device or offset % alignment or offset < previous_end
                    or size != record["bytes"] or offset + size > super_size):
                raise ValueError(f"invalid extent for {name}")
            disk.seek(offset)
            digest = copy_factory_payload(disk, size, record["crc32"])
            populated.append({"name": name, "offset": offset, "bytes": size, "sha256": digest})
            previous_end = offset + size
    return {"super_bytes": super_size, "metadata_copies": 2 * slots,
            "populated": populated, "unpopulated": empty}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify"))
    parser.add_argument("--stock", type=Path, required=True)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--partitions", nargs="+", help="build only the named slot A partitions")
    parser.add_argument("--include-system-other", action="store_true",
                        help="add factory system_other.img to system_b")
    args = parser.parse_args()
    if args.action == "build":
        build(args.stock, args.image, args.partitions, args.include_system_other)
    elif args.partitions is not None or args.include_system_other:
        parser.error("partition selection applies only to build")
    print(json.dumps(verify(args.stock, args.image), indent=2))


if __name__ == "__main__":
    main()
