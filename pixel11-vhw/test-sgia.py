#!/usr/bin/env python3
"""Test SGIA registers and GIC pending state on the stock CUBS wiring."""

import argparse
import socket
import subprocess
import tempfile
import time
from pathlib import Path


GICD = 0x09228000
LEVEL = 0x0D105000
PULSE = 0x38061000
CASCADE = 0x0E602020
CASCADE_PARENT = 0x0E6020C0
HIGH_SPI = 0x091C2020


def exercise(channel):
    with channel.makefile("rwb") as stream:
        def command(message):
            stream.write(f"{message}\n".encode())
            stream.flush()
            reply = stream.readline().decode().split()
            if not reply or reply[0] != "OK":
                raise RuntimeError(f"{message}: {reply}")
            return reply[1:]

        def write(address, value):
            command(f"writel {address:#x} {value:#x}")

        def read(address):
            return int(command(f"readl {address:#x}")[0], 0)

        def pin(base, line, level):
            command(f"set_irq_in /machine/sgia-{base:x} source {line} {level}")

        def expect(address, value, mask=0xFFFFFFFF):
            measured = read(address) & mask
            if measured != value:
                raise AssertionError(f"{address:#x}: expected {value:#x}, got {measured:#x}")

        def expect_pending(spi, asserted):
            intid = spi + 32
            bit = 1 << (intid % 32)
            expect(GICD + 0x200 + 4 * (intid // 32), bit if asserted else 0, bit)

        expect(LEVEL + 8, 0)
        expect(LEVEL + 12, 0)
        write(LEVEL + 8, 0xFFFFFFFF)
        expect(LEVEL + 8, 0xFFFFFFFF)
        pin(LEVEL, 3, 1)
        expect(LEVEL, 8)
        expect_pending(13, False)
        write(LEVEL + 12, 8)
        expect_pending(13, True)
        pin(LEVEL, 3, 0)
        expect_pending(13, False)
        write(LEVEL + 16, 8)
        expect_pending(13, True)
        write(LEVEL + 8, 0)
        expect_pending(13, False)
        write(LEVEL + 8, 8)
        expect_pending(13, True)
        write(LEVEL + 16, 0)
        expect_pending(13, False)
        print("Level SGIA passes mask, enable, software trigger and GIC SPI 13 tests.")

        write(PULSE + 8, 2)
        write(PULSE + 12, 2)
        pin(PULSE, 1, 1)
        pin(PULSE, 1, 0)
        expect(PULSE, 2)
        expect_pending(123, True)
        write(PULSE, 2)
        expect(PULSE, 0)
        expect_pending(123, False)
        write(PULSE + 16, 2)
        expect(PULSE + 4, 2)
        expect_pending(123, True)
        write(PULSE + 4, 2)
        expect(PULSE + 4, 0)
        expect_pending(123, False)
        print("Pulse SGIA latches both modelled sources and clears them on acknowledgement.")

        write(CASCADE_PARENT + 8, 1 << 5)
        write(CASCADE_PARENT + 12, 1 << 5)
        write(CASCADE + 8, 1)
        write(CASCADE + 12, 1)
        pin(CASCADE, 0, 1)
        expect(CASCADE_PARENT, 1 << 5)
        expect_pending(23, True)
        write(CASCADE + 12, 0)
        expect(CASCADE_PARENT, 0)
        expect_pending(23, False)
        print("Cascaded SGIA follows device-tree input 5 through to GIC SPI 23.")

        write(HIGH_SPI + 8, 1)
        write(HIGH_SPI + 12, 1)
        pin(HIGH_SPI, 0, 1)
        expect_pending(555, True)
        pin(HIGH_SPI, 0, 0)
        expect_pending(555, False)
        print("GIC SPI 555 asserts and deasserts within the expanded distributor.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qemu", type=Path, required=True)
    parser.add_argument("--dtb", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="cubs-sgia-qtest-") as directory:
        path = f"{directory}/qtest.sock"
        logfile = Path(directory) / "qemu.log"
        with logfile.open("w") as output:
            qemu = subprocess.Popen(
                [str(args.qemu), "-M", "cubs-gic-lab,sgia=on", "-accel", "tcg",
                 "-cpu", "max", "-smp", "7", "-m", "3072M", "-dtb", str(args.dtb),
                 "-nodefaults", "-display", "none", "-monitor", "none",
                 "-serial", "none", "-S", "-qtest", f"unix:{path},server=on,wait=off",
                 "-qtest-log", "none"],
                stdout=output, stderr=subprocess.STDOUT,
            )
            try:
                with socket.socket(socket.AF_UNIX) as channel:
                    channel.settimeout(5)
                    for _ in range(100):
                        if qemu.poll() is not None:
                            raise RuntimeError(logfile.read_text())
                        try:
                            channel.connect(path)
                        except (FileNotFoundError, ConnectionRefusedError):
                            time.sleep(0.05)
                        else:
                            break
                    else:
                        raise TimeoutError(logfile.read_text())
                    exercise(channel)
            finally:
                qemu.terminate()
                qemu.wait(timeout=5)


if __name__ == "__main__":
    main()
