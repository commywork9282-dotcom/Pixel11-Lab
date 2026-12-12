#!/usr/bin/env python3
"""Inspect concatenated FDTs and Android DTBO v0 entries."""

import argparse
import json
import re
import struct
from pathlib import Path


FDT_MAGIC = 0xD00DFEED
DTBO_MAGIC = 0xD7B7AB1E
NODE, END_NODE, PROPERTY, NOP, END = 1, 2, 3, 4, 9
INTERESTING = re.compile(
    r"gic|interrupt-controller|arch-timer|psci|uart|serial|ufs|iommu|smmu|"
    r"watchdog|clock-controller|socinfo|pinctrl|mailbox|display|gpu|aoc|gsa|cpm|"
    r"regulator|spmi|power-domain|reserved-memory",
    re.I,
)


def aligned(value):
    return (value + 3) & ~3


def header(blob, offset=0):
    fields = struct.unpack_from(">10I", blob, offset)
    if fields[0] != FDT_MAGIC or not 40 <= fields[1] <= len(blob) - offset:
        raise ValueError(f"invalid FDT at offset {offset:#x}")
    return fields


def packed_trees(blob):
    offset = 0
    while offset < len(blob):
        if not any(blob[offset:]):
            break
        size = header(blob, offset)[1]
        yield offset, blob[offset:offset + size]
        offset += size
        if offset < len(blob) and blob[offset:offset + 4] != b"\xd0\x0d\xfe\xed":
            offset = aligned(offset)


def overlay_trees(blob):
    magic, total, header_size, entry_size, count, offset, page, version = struct.unpack_from(">8I", blob)
    if magic != DTBO_MAGIC or version != 0:
        raise ValueError("expected a DTBO v0 image with uncompressed FDTs")
    if not 32 <= header_size <= offset or entry_size < 32:
        raise ValueError("invalid DTBO table layout")
    if total > len(blob) or offset + count * entry_size > total:
        raise ValueError("DTBO extends outside input")
    for index in range(count):
        size, start, board, revision, *custom = struct.unpack_from(">8I", blob, offset + index * entry_size)
        if start < offset + count * entry_size or start + size > total:
            raise ValueError(f"DTBO entry {index} extends outside its payload area")
        tree = blob[start:start + size]
        header(tree)
        yield {"index": index, "offset": start, "id": hex(board), "rev": hex(revision),
               "custom": [hex(value) for value in custom], "page_size": page}, tree


def properties(blob):
    _, total, offset, strings, _, _, _, _, strings_size, struct_size = header(blob)
    limit = offset + struct_size
    if limit > total or strings + strings_size > total:
        raise ValueError("FDT structure or strings area exceeds input")
    names = blob[strings:strings + strings_size]
    stack = []
    nodes = {}
    while offset + 4 <= limit:
        token, = struct.unpack_from(">I", blob, offset)
        offset += 4
        if token == NODE:
            stop = blob.index(0, offset, limit)
            stack.append(blob[offset:stop].decode())
            nodes["/".join(stack) or "/"] = {}
            offset = aligned(stop + 1)
        elif token == END_NODE:
            stack.pop()
        elif token == PROPERTY:
            size, name_offset = struct.unpack_from(">II", blob, offset)
            offset += 8
            if not stack or offset + size > limit:
                raise ValueError("invalid property inside FDT")
            stop = names.index(0, name_offset)
            key = names[name_offset:stop].decode()
            nodes["/".join(stack) or "/"][key] = blob[offset:offset + size]
            offset = aligned(offset + size)
        elif token == END:
            return nodes
        elif token != NOP:
            raise ValueError(f"unexpected FDT token {token}")
    raise ValueError("FDT has no end token")


def strings(value):
    return [part.decode(errors="replace") for part in value.split(b"\x00") if part]


def cells(value):
    if len(value) % 4:
        raise ValueError("unaligned FDT cells")
    return [f"0x{v:08x}" for v, in struct.iter_unpack(">I", value)]


def summarize(blob, *, include_nodes):
    nodes = properties(blob)
    root = nodes["/"]
    summary = {
        "model": strings(root.get("model", b"")),
        "compatible": strings(root.get("compatible", b"")),
        "cubs_properties": [
            [path, key] for path, props in nodes.items()
            for key, value in props.items() if b"cubs" in value or "cubs" in path or "cubs" in key
        ],
    }
    if include_nodes:
        rows = []
        for path, props in nodes.items():
            compatible = strings(props.get("compatible", b""))
            if not (INTERESTING.search(path.rsplit("/", 1)[-1] + " " + " ".join(compatible))
                    or path.startswith(("/cpus/cpu@", "/memory", "/reserved-memory/"))
                    or path in ("/chosen", "/aliases")):
                continue
            row = {"path": path, "status": strings(props.get("status", b"okay")), "compatible": compatible}
            for key in ("reg", "interrupts", "ranges", "#address-cells", "#size-cells"):
                if key in props:
                    row[key + "_raw_cells"] = cells(props[key])
            for key in ("method", "bootargs", "stdout-path", "device_type"):
                if key in props:
                    row[key] = strings(props[key])
            if path == "/aliases":
                row["aliases"] = {key: strings(value) for key, value in props.items()
                                  if key.startswith("serial")}
            rows.append(row)
        summary["hardware_nodes"] = rows
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dtb", type=Path, required=True)
    parser.add_argument("--dtbo", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    report = {"base_trees": [], "overlays": []}
    for index, (offset, tree) in enumerate(packed_trees(args.dtb.read_bytes())):
        name = f"base-{index:02d}.dtb"
        (args.output / name).write_bytes(tree)
        report["base_trees"].append(
            {"file": name, "offset": offset, "bytes": len(tree), **summarize(tree, include_nodes=True)}
        )
    for entry, tree in overlay_trees(args.dtbo.read_bytes()):
        name = f"overlay-{entry['index']:02d}.dtbo"
        (args.output / name).write_bytes(tree)
        report["overlays"].append(
            {"file": name, "bytes": len(tree), **entry, **summarize(tree, include_nodes=False)}
        )
    target = args.output / "devicetree.json"
    target.write_text(json.dumps(report, indent=2) + "\n")
    print(f"{len(report['base_trees'])} base FDTs, {len(report['overlays'])} overlays: {target}")


if __name__ == "__main__":
    main()
