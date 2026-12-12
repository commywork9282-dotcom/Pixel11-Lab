#!/usr/bin/env python3
"""nbdkit Python plugin exposing the factory CUBS logical partitions read-only."""

import errno
import json
import runpy
import sys
from bisect import bisect_right
from functools import lru_cache
from http.client import IncompleteRead
from pathlib import Path

import nbdkit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from firmware import SHA256, URL, factory_reader


API_VERSION = 2
RANGE_BYTES = 1024 * 1024
layout = runpy.run_path(str(Path(__file__).with_name("super-image.py")))
stock = None


def config(key, value):
    global stock
    if key != "stock" or stock is not None:
        raise ValueError("provide a single stock= staging directory")
    stock = Path(value)


def config_complete():
    global size, prefix, regions, starts, reader
    if stock is None:
        raise ValueError("stock= staging directory is required")
    inventory = json.loads((stock / "inventory-manifest.json").read_text())
    if inventory["url"] != URL or inventory["published_sha256"] != SHA256:
        raise ValueError("inventory does not describe the pinned stock CUBS archive")
    instructions = (stock / "fastboot-info.txt").read_text().splitlines()
    if "flash --slot-other system system_other.img" not in instructions:
        raise ValueError("factory instructions do not identify the system_b payload")
    records = {row["name"]: row for row in inventory["inner"]}
    size, prefix, regions = layout["plan_layout"]((stock / "super_empty.img").read_bytes(),
                                                  records, None, include_system_other=True)
    if len(regions) != 7:
        raise ValueError("expected six slot A logical partitions and system_b")
    starts = [offset for _, offset, _ in regions]
    reader = factory_reader()
    for name, _, row in regions:
        source = row["factory_payload_offset"]
        if row["zip_method"] != 0 or source < 0 or source + row["bytes"] > reader.size:
            raise ValueError(f"{name} is not inside the official stored archive")


@lru_cache(maxsize=16)
def source_chunk(index, chunk):
    record = regions[index][2]
    position = chunk * RANGE_BYTES
    size = min(RANGE_BYTES, record["bytes"] - position)
    offset = record["factory_payload_offset"] + position
    for attempt in range(3):
        try:
            data = reader.fetch(offset, size)
            if len(data) != size:
                raise OSError(f"short factory archive range at {offset}")
            return data
        except (OSError, IncompleteRead):
            if attempt == 2:
                raise


def open(readonly):
    return object()


def can_write(handle):
    return False


def get_size(handle):
    return size


def pread(handle, buf, offset, flags):
    progress = 0
    try:
        while progress < len(buf):
            count = len(buf) - progress
            if offset < len(prefix):
                count = min(count, len(prefix) - offset)
                buf[progress:progress + count] = prefix[offset:offset + count]
            else:
                index = bisect_right(starts, offset) - 1
                if index >= 0 and offset < starts[index] + regions[index][2]["bytes"]:
                    chunk, position = divmod(offset - starts[index], RANGE_BYTES)
                    data = source_chunk(index, chunk)
                    count = min(count, len(data) - position)
                    buf[progress:progress + count] = data[position:position + count]
                else:
                    boundary = starts[index + 1] if index + 1 < len(starts) else size
                    count = min(count, boundary - offset)
                    if count <= 0:
                        raise OSError("read request exceeds the super image")
                    buf[progress:progress + count] = bytes(count)
            offset += count
            progress += count
    except (OSError, IncompleteRead):
        nbdkit.set_error(errno.EIO)
        raise
