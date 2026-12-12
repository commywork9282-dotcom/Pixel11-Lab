#!/usr/bin/env python3
import argparse
import http.client
import runpy
import os
import socket
import struct
import sys
import threading
import uuid
import zlib
from pathlib import Path
from urllib.parse import urlsplit

sys.dont_write_bytecode = True
PROJECT = Path(os.environ.get("PIXEL_VHW", Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(PROJECT))
from firmware import SHA256, URL, factory_reader

LBA = 4096
MIB = 1 << 20
CHUNK = MIB
FACTORY_PARTITIONS = {
    "system.img": (7006303181, 1394434048),
    "system_other.img": (8400737290, 149504000),
    "vendor_dlkm.img": (8550241350, 49819648),
    "system_dlkm.img": (8600061058, 13201408),
    "system_ext.img": (8613262525, 535924736),
    "product.img": (9149187337, 5107736576),
    "vendor.img": (14256923968, 1177985024),
}


class Remote:
    def __init__(self, cache):
        self.size = factory_reader().size
        self.url = urlsplit(URL)
        self.file = os.open(cache, os.O_RDWR | os.O_CREAT, 0o600)
        os.ftruncate(self.file, self.size)
        self.index = os.open(f"{cache}.index", os.O_RDWR | os.O_CREAT, 0o600)
        self.have = {i for i, flag in enumerate(os.pread(self.index, self.size // CHUNK + 1, 0)) if flag}
        self.locks = {}
        self.guard = threading.Lock()
        self.local = threading.local()

    def fetch(self, start, count):
        for attempt in range(4):
            try:
                connection = getattr(self.local, "c", None)
                if connection is None:
                    connection = self.local.c = http.client.HTTPSConnection(self.url.netloc, timeout=45)
                end = start + count - 1
                connection.request("GET", self.url.path, headers={
                    "Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"})
                response = connection.getresponse()
                if (response.status != 206 or
                        response.getheader("Content-Range") != f"bytes {start}-{end}/{self.size}"):
                    raise OSError(f"bad range reply {response.status}")
                data = response.read(count + 1)
                if len(data) != count:
                    raise OSError(f"short range reply at {start}")
                return data
            except (OSError, http.client.HTTPException):
                if connection is not None:
                    connection.close()
                self.local.c = None
                if attempt == 3:
                    raise

    def read(self, start, count):
        out = bytearray()
        while count:
            chunk, skip = divmod(start, CHUNK)
            size = min(count, CHUNK - skip)
            if chunk not in self.have:
                with self.guard:
                    lock = self.locks.setdefault(chunk, threading.Lock())
                with lock:
                    if chunk not in self.have:
                        base = chunk * CHUNK
                        data = self.fetch(base, min(CHUNK, self.size - base))
                        try:
                            if os.pwrite(self.file, data, base) == len(data):
                                os.pwrite(self.index, b"\1", chunk)
                                self.have.add(chunk)
                        except OSError:
                            pass
                        if chunk not in self.have:
                            out += data[skip:skip + size]
                            start += size
                            count -= size
                            continue
            out += os.pread(self.file, size, start)
            start += size
            count -= size
        return bytes(out)


def build(stock, cache, odm=None):
    records = {
        name: {"bytes": length, "factory_payload_offset": offset}
        for name, (offset, length) in FACTORY_PARTITIONS.items()
    }
    layout = runpy.run_path(str(PROJECT / "super-image.py"))
    super_size, prefix, sources = layout["plan_layout"](
        (stock[0] / "super_empty.img").read_bytes(), records, None, include_system_other=True)
    remote = Remote(cache)

    def member(name):
        return next(d / name for d in stock if (d / name).exists()).read_bytes()

    plan = [("misc", 4 * MIB, None), ("metadata", 64 * MIB, None)]
    for name in ("vbmeta", "vbmeta_system", "vbmeta_vendor", "boot", "init_boot", "vendor_boot",
                 "vendor_kernel_boot", "dtbo", "pvmfw"):
        data = member(name + ".img")
        plan.append((name + "_a", max(len(data), 64 * 1024), data))
        plan.append((name + "_b", max(len(data), 64 * 1024), None))
    plan += [(name, 32 * MIB, None) for name in
             ("persist", "protect_f", "protect_s", "nvdata", "nvram", "modemdp", "modem_a", "modem_b")]
    devinfo = struct.pack("<IHH40x", 0x49564544, 3, 3) + bytes((7, 2 | 4, 0, 0)) + bytes((0, 0, 0, 0))
    plan += [("devinfo", 64 * 1024, devinfo.ljust(128, b"\0")), ("frp", MIB, None),
             ("super", super_size, "super"), ("userdata", 32 * 1024 * MIB, None)]

    if odm:
        data = odm.read_bytes()
        if len(data) > 64 * MIB:
            raise ValueError("odm layer exceeds its 64 MiB partition")
        plan += [("odm_a", 64 * MIB, data), ("odm_b", 64 * 1024, None)]

    extents, entries, cursor = [], bytearray(), MIB
    for name, size, content in plan:
        size = -(-size // LBA) * LBA
        if content == "super":
            extents.append((cursor, len(prefix), prefix, 0))
            for _, offset, row in sources:
                extents.append((cursor + offset, row["bytes"], remote, row["factory_payload_offset"]))
        elif content is not None:
            extents.append((cursor, len(content), content, 0))
        entries += struct.pack(
            "<16s16sQQQ72s", uuid.UUID("0fc63daf-8483-4772-8e79-3d69d8477de4").bytes_le,
            uuid.uuid5(uuid.NAMESPACE_DNS, "cubs-lab." + name).bytes_le,
            cursor // LBA, (cursor + size) // LBA - 1, 0, name.encode("utf-16-le"))
        cursor = -(-(cursor + size) // MIB) * MIB
    total = cursor + MIB
    table = bytes(entries).ljust(128 * 128, b"\0")
    last = total // LBA - 1

    def gpt(current, backup, table_lba):
        head = struct.pack("<8sIIIIQQQQ16sQIII", b"EFI PART", 0x10000, 92, 0, 0, current, backup,
                           6, last - 6, uuid.uuid5(uuid.NAMESPACE_DNS, "cubs-lab").bytes_le,
                           table_lba, 128, 128, zlib.crc32(table))
        return (head[:16] + struct.pack("<I", zlib.crc32(head)) + head[20:]).ljust(LBA, b"\0")

    mbr = bytearray(LBA)
    mbr[446:462] = struct.pack("<B3sB3sII", 0, b"\0\2\0", 0xEE, b"\xff" * 3, 1, min(last, 0xFFFFFFFF))
    mbr[510:512] = b"\x55\xaa"
    front = bytes(mbr) + gpt(1, last, 2) + table
    extents.append((0, len(front), front, 0))
    back = table + gpt(last, 1, last - 4)
    extents.append((total - len(back), len(back), back, 0))
    return total, sorted(extents, key=lambda e: e[0]), plan


def read(extents, start, count):
    out = bytearray(count)
    for base, size, source, skew in extents:
        low, high = max(start, base), min(start + count, base + size)
        if low < high:
            offset = low - base + skew
            data = source.read(offset, high - low) if isinstance(source, Remote) else source[offset:offset + high - low]
            out[low - start:high - start] = data
    return out


def exact(conn, count):
    data = b""
    while len(data) < count:
        part = conn.recv(count - len(data))
        if not part:
            raise ConnectionError
        data += part
    return data


def serve(conn, total, extents):
    lock = threading.Lock()
    flags = 1 | 2 | 0x100
    try:
        conn.sendall(b"NBDMAGIC" + b"IHAVEOPT" + struct.pack(">H", 3))
        nozero = struct.unpack(">I", exact(conn, 4))[0] & 2
        while True:
            _, option, length = struct.unpack(">8sII", exact(conn, 16))
            body = exact(conn, length)
            reply = lambda kind, data=b"": conn.sendall(
                struct.pack(">QIII", 0x3E889045565A9, option, kind, len(data)) + data)
            if option == 1:
                conn.sendall(struct.pack(">QH", total, flags) + (b"" if nozero else bytes(124)))
                break
            if option in (6, 7):
                reply(3, struct.pack(">HQH", 0, total, flags))
                reply(3, struct.pack(">HIII", 3, 1, 4096, 32 * MIB))
                reply(1)
                if option == 7:
                    break
            elif option == 2:
                reply(1)
                return
            else:
                reply(0x80000001)

        def answer(handle, offset, length):
            try:
                data, error = read(extents, offset, length), 0
            except Exception as problem:
                print("read failed", hex(offset), length, problem, flush=True)
                data, error = b"", 5
            with lock:
                conn.sendall(struct.pack(">IIQ", 0x67446698, error, handle) + data)

        while True:
            _, _, command, handle, offset, length = struct.unpack(">IHHQQI", exact(conn, 28))
            if command == 2:
                return
            if command == 0:
                threading.Thread(target=answer, args=(handle, offset, length), daemon=True).start()
            else:
                exact(conn, length if command == 1 else 0)
                with lock:
                    conn.sendall(struct.pack(">IIQ", 0x67446698, 1 if command == 1 else 0, handle))
    except ConnectionError:
        pass
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(
        description=(
            'Read-only NBD export of a 4K-sector GPT disk built from original CUBS images.\n'
            '\n'
            "Small partitions come from extracted factory members. 'super' uses the project's\n"
            "liblp layout, with payload bytes fetched on demand from Google's archive and\n"
            'cached in a sparse file. misc, metadata and userdata are blank, like a wiped phone.\n'
            "The partition order and LBAs are the lab's own, not the physical UFS layout.\n"
        )
    )
    parser.add_argument("--stock", type=Path, nargs="+", required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--socket", type=Path, required=True)
    parser.add_argument("--odm", type=Path, help="lab layer from odm-layer.py, exported as odm_a")
    args = parser.parse_args()
    total, extents, plan = build(args.stock, args.cache, args.odm)
    print(f"disk {total} bytes, {len(plan)} partitions, source sha256 {SHA256[:12]}", flush=True)
    args.socket.unlink(missing_ok=True)
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(args.socket))
    os.chmod(args.socket, 0o600)
    server.listen(8)
    while True:
        conn, _ = server.accept()
        threading.Thread(target=serve, args=(conn, total, extents), daemon=True).start()


if __name__ == "__main__":
    main()
