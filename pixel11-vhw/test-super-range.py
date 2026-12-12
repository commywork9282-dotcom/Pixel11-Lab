#!/usr/bin/env python3
"""Check the read-only full factory super export using the libnbd client."""

import argparse
import hashlib
import json
import runpy
import struct
from pathlib import Path

import nbd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket", required=True)
    parser.add_argument("--stock", type=Path, required=True)
    args = parser.parse_args()
    layout = runpy.run_path(str(Path(__file__).with_name("super-image.py")))
    handle = nbd.NBD()
    handle.connect_unix(args.socket)
    assert handle.is_read_only()
    size = handle.get_size()
    assert size == 10 << 30
    geometry = bytes(handle.pread(4096, 4096))
    assert geometry == bytes(handle.pread(4096, 8192))
    metadata_size, slots, _ = layout["checked_geometry"](geometry)
    metadata = bytes(handle.pread(metadata_size, 12288))
    _, rows = layout["decode_metadata"](metadata)
    for index in range(1, slots * 2):
        assert metadata == bytes(handle.pread(metadata_size, 12288 + index * metadata_size))

    entries = []
    records = layout["factory_records"](args.stock)
    for row in rows[0]:
        name = layout["part_name"](row)
        _, first, count, _ = struct.unpack_from("<4I", row, 36)
        if not name.endswith("_a") and name != "system_b":
            assert count == 0
            continue
        assert count == 1
        sectors, kind, start, device = struct.unpack("<QIQI", rows[1][first])
        record = records[layout["partition_payload_name"](name)]
        assert (kind, device, sectors * 512) == (0, 0, record["bytes"])
        offset = start * 512
        first_page = bytes(handle.pread(4096, offset))
        last_page = bytes(handle.pread(4096, offset + record["bytes"] - 4096))
        assert struct.unpack_from("<I", first_page, 1024)[0] == 0xE0F5E1E2
        path = args.stock / record["name"]
        if path.is_file():
            with path.open("rb") as image:
                assert first_page == image.read(4096)
                image.seek(-4096, 2)
                assert last_page == image.read(4096)
        entries.append({"name": name, "offset": offset, "bytes": record["bytes"],
                        "first_4k_sha256": hashlib.sha256(first_page).hexdigest(),
                        "last_4k_sha256": hashlib.sha256(last_page).hexdigest()})
    assert {entry["name"] for entry in entries} == {
        "system_a", "system_b", "system_dlkm_a", "system_ext_a",
        "product_a", "vendor_a", "vendor_dlkm_a",
    }
    handle.shutdown()
    print(json.dumps({"bytes": size,
                      "read_only": True, "metadata_copies": slots * 2,
                      "sampled_extents": entries}, indent=2))


if __name__ == "__main__":
    main()
