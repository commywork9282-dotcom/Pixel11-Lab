#!/usr/bin/env python3
"""Read selected EROFS paths from a stored factory partition over HTTPS."""

import argparse
import json
import os
import socketserver
import struct
import subprocess
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from firmware import SHA256, URL, factory_reader


BLOCK = 512 * 1024


class RangeRequest(socketserver.StreamRequestHandler):
    def handle(self):
        while request := self.rfile.read(16):
            offset, count = struct.unpack("=QQ", request)
            if offset + count > self.server.length:
                raise ValueError("attempted read beyond the partition")
            while count:
                block, start = divmod(offset, BLOCK)
                data = self.server.get_block(block)
                size = min(count, len(data) - start)
                self.wfile.write(data[start:start + size])
                offset += size
                count -= size


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--helper", type=Path, required=True, help="compiled range-image.c")
    parser.add_argument("--dump-erofs", default="dump.erofs")
    parser.add_argument("partition")
    parser.add_argument("action", choices=("ls", "cat", "super"))
    parser.add_argument("paths", nargs="*")
    args = parser.parse_args()
    if (args.action == "ls" and not args.paths or args.action == "cat" and len(args.paths) != 1
            or args.action == "super" and args.paths):
        parser.error("ls needs paths; cat needs one path; super takes no paths")

    inventory = json.loads(args.inventory.read_text())
    if inventory["url"] != URL or inventory["published_sha256"] != SHA256:
        raise ValueError("inventory does not describe the pinned cubs release")
    entry = next(row for row in inventory["inner"] if row["name"] == args.partition + ".img")
    base, length = entry["factory_payload_offset"], entry["bytes"]

    with factory_reader() as source, TemporaryDirectory(prefix="cubs-erofs-") as directory:
        if base + length > source.size:
            raise ValueError("partition extent exceeds factory archive")
        shadow = Path(directory) / "partition.img"
        with shadow.open("wb") as handle:
            handle.truncate(length)
        socket_path = str(Path(directory) / "range.sock")

        @lru_cache(maxsize=32)
        def get_block(block):
            offset = block * BLOCK
            return source.fetch(base + offset, min(BLOCK, length - offset))

        env = dict(os.environ, PIXEL_RANGE_IMAGE=str(shadow), PIXEL_RANGE_SOCKET=socket_path,
                   LD_PRELOAD=str(args.helper.resolve()))
        with socketserver.UnixStreamServer(socket_path, RangeRequest) as server:
            server.length = length
            server.get_block = get_block
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                if args.action == "super":
                    subprocess.run([args.dump_erofs, "-s", str(shadow)], env=env, check=True)
                else:
                    for path in args.paths:
                        if len(args.paths) > 1:
                            print(path, flush=True)
                        subprocess.run([args.dump_erofs, "--" + args.action, "--path=" + path, str(shadow)],
                                       env=env, check=True)
            finally:
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    main()
