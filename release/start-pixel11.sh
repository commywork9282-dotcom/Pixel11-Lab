#!/bin/bash
set -e
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
for file in qemu lz4 lib/ld-linux-x86-64.so.2 bin/qemu-system-aarch64 bin/lz4; do
  path="$root/runtime/$file"
  [ -x "$path" ] || chmod u+x "$path"
done
exec python3 "$root/release/launch.py" "$@"
