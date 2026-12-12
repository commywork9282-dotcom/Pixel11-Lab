#!/usr/bin/env python3
"""Check the stock driver's mailbox initialization against an experimental trace."""

import argparse
import re
from pathlib import Path


BANKS = (
    ("SC", 0x0B9D0000, 0x0B9E0000, 0),
    ("ADSP", 0x0BA10000, 0x0BA20000, 0),
    ("AMBSS", 0x0D010000, 0x0D020000, 2),
)
MMIO = re.compile(r"cubs_mba_(read|write|unhandled) addr=(0x[0-9a-f]+)(?: value=(0x[0-9a-f]+))?")


def expected_init(major, global_addr, client_addr, first_index):
    for index in range(first_index, first_index + 4):
        base = client_addr + 0x1000 * index
        words_addr = global_addr + 0x10 + 4 * index if major <= 2 else base + 0x34
        yield from (
            ("read", global_addr + 0x04, major << 24),
            ("read", words_addr, 4),
            ("read", base + 0x3C, 16),
            ("read", base + 0x38, 16),
            ("write", base + 0x24, 0),
            ("read", base + 0x08, 0),
            ("write", base + 0x08, 0),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--major", type=int, choices=(1, 2, 3), required=True)
    parser.add_argument("--scope", choices=("sc", "adsp", "adsp-ambss"), default="sc")
    args = parser.parse_args()
    bank_count = {"sc": 1, "adsp": 2, "adsp-ambss": 3}[args.scope]
    matches = MMIO.finditer(args.trace.read_text())
    observed = [(op, int(addr, 16), int(value, 16) if value else None)
                for op, addr, value in (match.groups() for match in matches)]

    cursor = 0
    for name, global_addr, client_addr, first_index in BANKS[:bank_count]:
        expected = list(expected_init(args.major, global_addr, client_addr, first_index))
        for event in expected:
            if cursor == len(observed):
                raise ValueError(f"{name}: trace ended before {event}")
            if observed[cursor] != event:
                raise ValueError(f"{name}: expected {event}, got {observed[cursor]}")
            cursor += 1
        source = "global capacity table" if args.major <= 2 else "client capacity register"
        print(f"{name}: four clients initialized using the {source}")
    print(f"Matched {cursor} initialization transactions in the synthetic major {args.major} profile.")


if __name__ == "__main__":
    main()
