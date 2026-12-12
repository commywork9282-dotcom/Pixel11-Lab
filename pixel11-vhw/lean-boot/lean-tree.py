#!/usr/bin/env python3
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from devicetree import properties, strings

KEEP = {
    "google,malibu-cubs", "gem5,armv8", "arm,gic-v3", "arm,armv8-timer", "arm,psci-1.0",
    "fixed-clock", "simple-bus", "shared-dma-pool", "google,chip-info",
    "samsung,dma-heap-system",
}

OVERLAY = """/dts-v1/;
/plugin/;
&{{/}} {{
    lab_clk: lab-clk {{ compatible = "fixed-clock"; #clock-cells = <0>; clock-frequency = <24000000>; }};
    lab-uart@9000000 {{
        compatible = "arm,pl011", "arm,primecell";
        reg = <0 0x9000000 0 0x1000>;
        interrupts = <0 1 4 0>;
        clocks = <&lab_clk>, <&lab_clk>;
        clock-names = "uartclk", "apb_pclk";
    }};
    ufs@3c2d0000 {{
        compatible = "pci-host-ecam-generic";
        device_type = "pci";
        reg = <0 0x3c2d0000 0 0x100000>;
        bus-range = <0 0>;
        linux,pci-domain = <0>;
        #address-cells = <3>;
        #size-cells = <2>;
        #interrupt-cells = <1>;
        dma-coherent;
        ranges = <0x02000000 0 0x10000000 0 0x10000000 0 0x10000000>,
                 <0x43000000 0x80 0 0x80 0 0x2 0>;  /* 64-bit window: host GPU memory */
        interrupt-map-mask = <0x1800 0 0 7>;
        interrupt-map = <{irqmap}>;
    }};
}};
"""


def irq_map(gic, parent_cells):
    rows = []
    for slot in range(4):
        for pin in range(4):
            spi = 3 + (pin + slot) % 4
            parent = " ".join(["0"] * parent_cells)
            rows.append(f"{slot << 11:#x} 0 0 {pin + 1} {gic:#x} {parent} 0 {spi} 4 0")
    return "\n            ".join(rows)


def main():
    parser = argparse.ArgumentParser(
        description=(
            'Derive a device tree that lists only hardware the QEMU machine really has.\n'
            '\n'
            "Starts from a composed stock CUBS tree. Every node with a 'compatible' is set to\n"
            'status = "disabled" unless it is on the keep list, so no stock driver touches an\n'
            'unimplemented MMIO block. Factory images are only read.\n'
        )
    )
    parser.add_argument("--dtb", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--keep", nargs="*", default=[], help="extra compatibles to leave enabled")
    args = parser.parse_args()
    keep = KEEP | set(args.keep)

    blob = args.dtb.read_bytes()
    nodes = properties(blob)
    gic = next(p for p, v in nodes.items() if b"arm,gic-v3\0" in v.get("compatible", b""))
    phandle = int.from_bytes(nodes[gic]["phandle"], "big")
    cells = int.from_bytes(nodes[gic].get("#address-cells", b"\0"), "big")

    args.output.write_bytes(blob)
    subprocess.run(["fdtput", "-r", str(args.output), "/ufs@3c2d0000"], check=True)
    for child in [p for p in nodes if p.startswith("/goog_chip_info@ebd2000/") and p.count("/") == 2]:
        subprocess.run(["fdtput", "-r", str(args.output), child], check=True)
    disabled = 0
    for path, props in nodes.items():
        if path.startswith(("/ufs@3c2d0000", "/goog_chip_info@ebd2000/")):
            continue
        names = strings(props.get("compatible", b""))
        if not names or set(names) & keep:
            continue
        subprocess.run(["fdtput", "-t", "s", str(args.output), path, "status", "disabled"], check=True)
        disabled += 1
    with tempfile.TemporaryDirectory() as directory:
        source, overlay = Path(directory, "o.dts"), Path(directory, "o.dtbo")
        source.write_text(OVERLAY.format(irqmap=irq_map(phandle, cells)))
        subprocess.run(["dtc", "-q", "-@", "-I", "dts", "-O", "dtb", "-o", str(overlay), str(source)], check=True)
        merged = Path(directory, "m.dtb")
        subprocess.run(["fdtoverlay", "-i", str(args.output), "-o", str(merged), str(overlay)], check=True)
        args.output.write_bytes(merged.read_bytes())
    print(f"{args.output}: disabled {disabled} of {sum('compatible' in v for v in nodes.values())} device nodes")


if __name__ == "__main__":
    main()
