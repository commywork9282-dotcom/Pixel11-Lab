#!/usr/bin/env python3
"""Verify available stock AVB metadata, chained keys and partition bytes."""

import argparse
import hashlib
import importlib.util
import re
import runpy
import struct
from pathlib import Path


AVBTOOL_SHA256 = "1aa6f2b462aa67aa3fdf488bee83ab517de8ad9d8228c7b45c35267ab2cf6781"


def super_regions(handle):
    layout = runpy.run_path(str(Path(__file__).with_name("super-image.py")))
    capacity = handle.get_size()
    metadata_size, _, _ = layout["checked_geometry"](handle.pread(4096, 4096))
    _, rows = layout["decode_metadata"](handle.pread(metadata_size, 3 * 4096))
    regions = {}
    for row in rows[0]:
        name = layout["part_name"](row)
        if not name.endswith("_a"):
            continue
        _, first, count, _ = struct.unpack_from("<4I", row, 36)
        if count != 1:
            raise ValueError(f"expected one linear extent for {name}")
        sectors, kind, start, device = struct.unpack("<QIQI", rows[1][first])
        if kind != 0 or device != 0 or (start + sectors) * 512 > capacity:
            raise ValueError(f"invalid range for {name}")
        regions[name[:-2]] = (start * 512, sectors * 512)
    return regions


def verify_verity_samples(avbtool, desc, read, capacity):
    block = desc.data_block_size
    if (desc.dm_verity_version != 1 or desc.hash_algorithm != "sha256" or
            not block or block != desc.hash_block_size or desc.image_size % block or
            desc.image_size > desc.tree_offset or desc.tree_offset + desc.tree_size > capacity or
            len(desc.root_digest) != 32):
        raise ValueError(f"unsupported hashtree geometry for {desc.partition_name}")
    digest_size = len(desc.root_digest)
    levels, tree_size = avbtool.calc_hash_level_offsets(desc.image_size, block, digest_size)
    if not levels or tree_size != desc.tree_size:
        raise ValueError(f"unexpected tree size for {desc.partition_name}")
    for page in (0, desc.image_size // block - 1):
        page_index = page
        digest = hashlib.sha256(desc.salt + read(block, page * block)).digest()
        for level in levels:
            tree_block, entry = divmod(page_index, block // digest_size)
            data = read(block, desc.tree_offset + level + tree_block * block)
            start = entry * digest_size
            if digest != data[start:start + digest_size]:
                raise ValueError(f"AVB super proof mismatch for {desc.partition_name}, page {page}")
            digest = hashlib.sha256(desc.salt + data).digest()
            page_index = tree_block
        if digest != desc.root_digest:
            raise ValueError(f"AVB signed root mismatch for {desc.partition_name}, page {page}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--avbtool", type=Path, required=True)
    parser.add_argument("--stock", type=Path, required=True)
    parser.add_argument("--extra", type=Path, action="append", default=[])
    parser.add_argument("--super-socket", help="verify sampled slot A data through a read-only NBD export")
    args = parser.parse_args()
    source = args.avbtool.read_bytes()
    if hashlib.sha256(source).hexdigest() != AVBTOOL_SHA256:
        raise ValueError("avbtool differs from the pinned Google source")
    spec = importlib.util.spec_from_file_location("stock_avbtool", args.avbtool)
    avbtool = importlib.util.module_from_spec(spec)
    repairs = (
        (b".format(hex(pub), oid)", b".format(pub.hex(), oid)"),
        (b"len(self.pub) != algorithm.public_key_num_bytes:",
         b"len(self.pub) != algorithm.public_key_num_bytes - 4:"),
    )
    repaired = source
    for original, correction in repairs:
        if repaired.count(original) != 1:
            raise ValueError("unexpected pinned ML-DSA key handling")
        repaired = repaired.replace(original, correction, 1)
    exec(compile(repaired, str(args.avbtool), "exec"), avbtool.__dict__)
    parser_api = avbtool.Avb()
    missing = set()
    seen = {}
    sampled = set()
    regions = {}
    if args.super_socket:
        import nbd

        handle = nbd.NBD()
        handle.connect_unix(args.super_socket)
        if not handle.is_read_only():
            raise ValueError("super export must be read-only")
        regions = super_regions(handle)

    def find_partition(name):
        if not re.fullmatch(r"[a-zA-Z0-9_]+", name):
            raise ValueError(f"unsafe AVB partition name: {name!r}")
        for directory in [args.stock, *args.extra]:
            candidate = directory / f"{name}.img"
            if candidate.is_file():
                return candidate
        missing.add(name)
        return None

    def verify_metadata(path, expected_key=None):
        if path in seen:
            if expected_key is not None and seen[path] != expected_key:
                raise ValueError(f"conflicting chain key for {path.name}")
            return

        image = avbtool.ImageHandler(str(path), read_only=True)
        _, header, descriptors, _ = parser_api._parse_image(image)
        blob = parser_api._load_vbmeta_blob(image)
        algorithm, _ = avbtool.lookup_algorithm_by_type(header.algorithm_type)
        if algorithm == "NONE" or not avbtool.verify_vbmeta_signature(header, blob):
            raise ValueError(f"no valid signature in {path.name}")
        offset = header.SIZE + header.authentication_data_block_size + header.public_key_offset
        key = blob[offset:offset + header.public_key_size]
        if expected_key is not None and key != expected_key:
            raise ValueError(f"chain key mismatch for {path.name}")
        seen[path] = key
        key_origin = "parent descriptor key" if expected_key is not None else "embedded root key"
        print(f"{path.name}: {algorithm} signature verified against {key_origin}", flush=True)

        for desc in descriptors:
            if isinstance(desc, avbtool.AvbChainPartitionDescriptor):
                child = find_partition(desc.partition_name)
                if child is not None:
                    verify_metadata(child, desc.public_key)
            elif isinstance(desc, (avbtool.AvbHashDescriptor, avbtool.AvbHashtreeDescriptor)):
                target = find_partition(desc.partition_name) if desc.partition_name else path
                if target is not None and not desc.verify(str(target.parent), ".img", {}, image, False):
                    raise ValueError(f"AVB data verification failed for {target.name}")
                if isinstance(desc, avbtool.AvbHashtreeDescriptor) and desc.partition_name in regions:
                    offset, capacity = regions[desc.partition_name]
                    verify_verity_samples(avbtool, desc,
                                          lambda size, address: bytes(handle.pread(size, offset + address)),
                                          capacity)
                    sampled.add(desc.partition_name)
                    print(f"{desc.partition_name}_a: first and last verity data pages match signed root",
                          flush=True)

    verify_metadata(args.stock / "vbmeta.img")
    if args.super_socket:
        handle.shutdown()
        if sampled != regions.keys():
            raise ValueError(f"no signed sample proof for {sorted(regions.keys() - sampled)}")
    print(f"Verified {len(seen)} signed metadata blobs.")
    print("Partitions omitted from full image verification: " + ", ".join(sorted(missing)))
    print("Root signer identity requires an independently trusted public key or transparency proof.")


if __name__ == "__main__":
    main()
