#!/usr/bin/env python3
"""Test the CUBS AONSS doorbell transport with a synthetic qtest peer."""

import argparse
import socket
import subprocess
import tempfile
import time
from pathlib import Path


CLIENT_STRIDE = 0x1000
GICD = 0x09228000
REVISION = 0x02000000
PROFILE = f"{REVISION:#x}:" + ":".join(["4:16:12"] * 4)
BANKS = {
    "sc": ("aonss-mba-controller", 0x0B9D0000, 0x0B9E0000, 0, 1),
    "adsp": ("adsp-mba-controller", 0x0BA10000, 0x0BA20000, 0, 5),
    "ambss": ("ambss-mba-controller", 0x0D010000, 0x0D022000, 2, 9),
}


def exercise(channel, bank):
    name, global_addr, client_addr, first_index, first_spi = BANKS[bank]
    device = f"/machine/{name}"
    gic_mask = 0xF << first_spi
    with channel.makefile("rwb") as stream:
        events = []

        def command(message):
            stream.write(f"{message}\n".encode())
            stream.flush()
            while True:
                line = stream.readline().decode().strip()
                if line.startswith("IRQ "):
                    events.append(line)
                    continue
                if line == "OK" or line.startswith("OK "):
                    return line.split()[1:]
                raise RuntimeError(f"{message}: {line}")

        def write(addr, value):
            command(f"writel {addr:#x} {value:#x}")

        def read(addr):
            return int(command(f"readl {addr:#x}")[0], 0)

        def inject(kind, pin):
            for level in (1, 0):
                command(f"set_irq_in {device} {kind} {pin} {level}")

        for client in range(4):
            base = client_addr + client * CLIENT_STRIDE
            gic_bit = 1 << (client + first_spi)
            assert read(global_addr + 4) == REVISION
            assert read(global_addr + 0x10 + 4 * (first_index + client)) == 4
            assert [read(base + offset) for offset in (0x34, 0x38, 0x3C)] == [4, 12, 16]
            assert read(base + 0x24) == 0 and read(base + 0x28) == 0

            inject("peer-ring", 32 * client + 2)
            inject("peer-ring", 32 * client + 15)
            assert read(base + 0x28) == 0x8004
            assert read(GICD + 0x204) & gic_mask == 0
            write(base + 0x24, 0x8004)
            assert read(GICD + 0x204) & gic_mask == gic_bit
            write(base + 0x28, 4)
            assert read(base + 0x28) == 0x8000
            assert read(GICD + 0x204) & gic_mask == gic_bit
            write(base + 0x28, 0x8000)
            assert read(base + 0x28) == 0
            assert read(GICD + 0x204) & gic_mask == 0
            inject("peer-ring", 32 * client + 16)
            assert read(base + 0x28) == 0
        print(f"Four {bank} clients pass capacity, isolated IRQ routing, masking and W1C tests.")

        command(f"irq_intercept_out {device} peer-tx")
        write(client_addr + 2 * CLIENT_STRIDE + 0x20, 1 << 11)
        assert events == ["IRQ raise 75"], events
        write(client_addr + 2 * CLIENT_STRIDE + 0x20, 1 << 11)
        assert events == ["IRQ raise 75"], events
        assert read(client_addr + 2 * CLIENT_STRIDE + 0x28) == 0
        inject("peer-consume", 75)
        assert events == ["IRQ raise 75", "IRQ lower 75"], events
        print("Transmit is delivered to the peer pin, held until consumption and creates no reply.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qemu", required=True, type=Path)
    parser.add_argument("--dtb", required=True, type=Path)
    parser.add_argument("--bank", choices=BANKS, default="sc")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="cubs-mba-qtest-") as temp:
        path = Path(temp) / "qtest.sock"
        log = Path(temp) / "qemu.log"
        machine = f"cubs-gic-lab,sgia=on,aonss-mba=on,aonss-mba-profile={PROFILE}"
        if args.bank != "sc":
            scope = "adsp" if args.bank == "adsp" else "adsp-ambss"
            machine += f",aoc-mba-extra={scope}"
        with log.open("w") as output:
            cmd = [str(args.qemu), "-M", machine, "-accel", "tcg", "-cpu", "max",
                   "-smp", "7", "-m", "3072M", "-dtb", str(args.dtb), "-nodefaults",
                   "-display", "none", "-monitor", "none", "-serial", "none", "-S",
                   "-qtest", f"unix:{path},server=on,wait=off", "-qtest-log", "none"]
            qemu = subprocess.Popen(cmd, stdout=output, stderr=subprocess.STDOUT)
            try:
                with socket.socket(socket.AF_UNIX) as channel:
                    channel.settimeout(5)
                    for _ in range(100):
                        if qemu.poll() is not None:
                            raise RuntimeError(log.read_text())
                        try:
                            channel.connect(str(path))
                        except (FileNotFoundError, ConnectionRefusedError):
                            time.sleep(0.05)
                        else:
                            break
                    else:
                        raise TimeoutError(log.read_text())
                    exercise(channel, args.bank)
            except OSError as exc:
                raise RuntimeError(log.read_text() or "QEMU qtest disconnected") from exc
            finally:
                qemu.terminate()
                qemu.wait(timeout=5)


if __name__ == "__main__":
    main()
