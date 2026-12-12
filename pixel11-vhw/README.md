# Pixel 11 virtual hardware lab

The target is Google's Android 17 factory firmware for the Pixel 11, `cubs`, build `CP4A.261205.008.B2`, on x86-64 Linux with QEMU TCG. It boots to its own SystemUI, Pixel Launcher and Settings on both device trees. [How, with what substitutions, and how fast](lean-boot/README.md)

The rest of this page prepares the stock components and covers the earlier approach, which modelled the Pixel's own hardware blocks and stopped at first-stage init. [That architecture](REPORT.md) · [Development log](DEVELOPMENT.md)

## Prepare the stock components

Use a disposable writable staging directory. The lab uses Python 3.11+, GNU core utilities, LZ4, device-tree-compiler, and AArch64 GNU binutils. EROFS path inspection additionally uses a C compiler and `dump.erofs`.

```bash
project=$(pwd -P)
stage=$(mktemp -d)
mkdir -p "$stage/upstream"
curl -fsSL 'https://android.googlesource.com/platform/system/tools/mkbootimg/+/4a27dd13adf9846e12d585d6fe99a375ebb58396/unpack_bootimg.py?format=TEXT' |
  base64 -d > "$stage/upstream/unpack_bootimg.py"
printf '%s  %s\n' 06b54dd9a07c5281778e29e234e76f6e3faee8bf0c904a5ef88fdee30eeed12e "$stage/upstream/unpack_bootimg.py" |
  sha256sum -c -
python3 firmware.py --output "$stage/stock" inventory
python3 firmware.py --output "$stage/stock" boot
python3 lab.py prepare --stock "$stage/stock" --output "$stage/parsed" \
  --unpack-bootimg "$stage/upstream/unpack_bootimg.py"
python3 devicetree.py --dtb "$stage/parsed/vendor_kernel_boot/dtb" \
  --dtbo "$stage/stock/dtbo.img" --output "$stage/dt"
fdtoverlay -i "$stage/dt/base-00.dtb" -o "$stage/dt/cubs-dvt.dtb" "$stage/dt/overlay-06.dtbo"
```

The default workflow verifies the ZIP CRC of each extracted member over official HTTPS ranges. To verify the complete factory archive before extraction, pass `--archive /path/to/factory.zip` to `firmware.py`. The archive is about 15.5 GB. The inventory records both the published archive digest and how the source was checked. All firmware extraction writes separate files. Point the lab only at an ordinary staging directory.

The optional EROFS probe reads small ranges from a stored partition without downloading the whole filesystem. The example confirms the individual Pixel product fingerprint.

```bash
cc -O2 -shared -fPIC -o "$stage/range-image.so" range-image.c -ldl
python3 partition.py --inventory "$stage/stock/inventory-manifest.json" \
  --helper "$stage/range-image.so" product cat /etc/build.prop
```

## Verify the extracted AVB chain

The offline check needs OpenSSL with ML-DSA support. The lab used OpenSSL 3.5.5. It checks the root signature against the key embedded in `vbmeta.img` and the four child signatures against the parent descriptors. It also checks available partition hashes and complete DLKM hashtrees. The verifier prints its coverage and the missing partitions. An independently trusted root key or transparency proof is needed to establish signer identity.

```bash
python3 firmware.py --output "$stage/secure-stock" extract abl.img bl31.img gsa_bl1.img gsa_fw.img tzsw.img
curl -fsSL 'https://android.googlesource.com/platform/external/avb/+/ba2dec4b035b0a3b61c5f8f8a74d86bcd450b1ee/avbtool.py?format=TEXT' |
  base64 -d > "$stage/upstream/avbtool.py"
python3 verify-avb.py --avbtool "$stage/upstream/avbtool.py" \
  --stock "$stage/stock" --extra "$stage/secure-stock"
```

The verifier checks the downloaded `avbtool.py` digest before applying two in-memory corrections to its ML-DSA key conversion. The downloaded Python source and factory files remain intact.

Inspect the bootloader bundle and cross-check its physical `super` partition size against Android's factory logical-partition metadata.

```bash
python3 inspect-bootloader.py "$stage/stock"/bootloader-cubs-*.img \
  --compare "$stage/secure-stock" --super-empty "$stage/stock/super_empty.img" \
  > "$stage/bootloader-layout.json"
```

This audit reads both original artifacts and checks the `super_empty.img` metadata header and table checksums. It verifies the five standalone boot and secure images against their matching bundle entries. The bundle offsets describe the files within the archive. Physical bootload addresses remain undetermined.

## Build the experimental QEMU machine

Use QEMU 10.2.1 and build dependencies in an isolated development environment or a local tool prefix. The build here used Ubuntu packages extracted into tmpfs, with the tool prefix exposed through `PATH`, `PYTHONPATH`, `PKG_CONFIG_PATH`, `PKG_CONFIG_SYSROOT_DIR` and `LD_LIBRARY_PATH`. Meson and Ninja were 1.10.1 and 1.13.2. A normal developer environment with GLib, Pixman, zlib and libfdt headers can use the commands below directly. For a local prefix, add its include and library directories through `--extra-cflags` and `--extra-ldflags`. The first two patches reproduce the [pre-SGIA checkpoint](evidence/pre-sgia-checkpoint.json). The third patch adds the optional `sgia` machine property.

```bash
curl -fL 'https://download.qemu.org/qemu-10.2.1.tar.xz' -o "$stage/qemu-10.2.1.tar.xz"
printf '%s  %s\n' a3717477d8e2c84d630bfffbc20f6cd3293eb45aa1e6dac6d0cc27689991c9e1 "$stage/qemu-10.2.1.tar.xz" |
  sha256sum -c -
mkdir -p "$stage/qemu-src" "$stage/qemu-build"
tar -xJf "$stage/qemu-10.2.1.tar.xz" -C "$stage/qemu-src" --strip-components=1
patch -d "$stage/qemu-src" -p1 < qemu-10.2.1-cubs-gic-lab.patch
patch -d "$stage/qemu-src" -p1 < qemu-10.2.1-cubs-mpidr.patch
patch -d "$stage/qemu-src" -p1 < qemu-10.2.1-cubs-sgia.patch
patch -d "$stage/qemu-src" -p1 < qemu-10.2.1-cubs-mba.patch
patch -d "$stage/qemu-src" -p1 < qemu-10.2.1-cubs-ufs-test.patch
patch -d "$stage/qemu-src" -p1 < qemu-10.2.1-ufs-sysbus-backport.patch
patch -d "$stage/qemu-src" -p1 < qemu-10.2.1-cubs-ufs-hci.patch
patch -d "$stage/qemu-src" -p1 < qemu-10.2.1-cubs-aoc-mba.patch
(
  cd "$stage/qemu-build"
  "$stage/qemu-src/configure" --target-list=aarch64-softmmu --without-default-features \
    --enable-tcg --enable-fdt=system --disable-docs --disable-werror --disable-download
  ninja -j6 qemu-system-aarch64
)
qemu="$stage/qemu-build/qemu-system-aarch64"
"$qemu" -machine help | grep cubs-gic-lab
```

The [pre-UFS checkpoint](evidence/pre-ufs-hci-checkpoint.json) records the first five patches. The sixth and seventh patches backport the upstream UFS frontend and wire it to the CUBS lab. The eighth adds the optional AoC doorbell banks and mailbox MMIO tracing. The [current checkpoint](evidence/aoc-mba-boot-checkpoint.json) records all eight patches and the experimental boot settings. [QEMU UFS core split](https://github.com/qemu/qemu/commit/42feb94b790523f83c1d39141c59face0e327211), [QEMU SysBus frontend](https://github.com/qemu/qemu/commit/6ed05d5e65208a5ee23a02667d5df0dc6491c156)

## Reproduce the boot probes

The independent assembly control checks QEMU's Linux boot handoff and PL011 serial path. The `init` probe uses stock Android ramdisk contents. The `stock-tree` probe supplies the composed CUBS DVT tree and stops before Android when an early hardware access fails.

```bash
aarch64-linux-gnu-as -o "$stage/control.o" control.S
aarch64-linux-gnu-objcopy -O binary -j .text "$stage/control.o" "$stage/control.Image"
python3 lab.py probe control --qemu "$qemu" --prepared "$stage/parsed" \
  --cpu cortex-a72 --control-image "$stage/control.Image" --log "$stage/control.log"
python3 lab.py probe init --qemu "$qemu" --prepared "$stage/parsed" \
  --seconds 12 --log "$stage/stock-init-generic-tree.log"
python3 lab.py probe stock-tree --qemu "$qemu" --prepared "$stage/parsed" \
  --dtb "$stage/dt/cubs-dvt.dtb" --log "$stage/stock-tree-generic-machine.log"
python3 lab.py probe stock-tree --qemu "$qemu" --prepared "$stage/parsed" \
  --machine cubs-gic-lab --smp 7 --dtb "$stage/dt/cubs-dvt.dtb" \
  --log "$stage/stock-tree-cubs-machine.log"
```

The diagnostic experiments isolate hardware dependencies with successive copies of the same stock device tree. Run each command before editing the next copy.

```bash
cp "$stage/dt/cubs-dvt.dtb" "$stage/dt/cubs-diagnostic.dtb"
fdtput -t s "$stage/dt/cubs-diagnostic.dtb" /bus@9000000/funnel@1e0000 status disabled
python3 lab.py probe init --qemu "$qemu" --prepared "$stage/parsed" \
  --machine cubs-gic-lab --smp 7 --dtb "$stage/dt/cubs-diagnostic.dtb" \
  --seconds 21 --log "$stage/dsu-fault.log"

cp "$stage/dt/cubs-diagnostic.dtb" "$stage/dt/cubs-no-dsu.dtb"
fdtput -t s "$stage/dt/cubs-no-dsu.dtb" /dsu-pmu status disabled
python3 lab.py probe init --qemu "$qemu" --prepared "$stage/parsed" \
  --machine cubs-gic-lab --smp 7 --dtb "$stage/dt/cubs-no-dsu.dtb" \
  --seconds 21 --log "$stage/trusty-smc-fault.log"
python3 lab.py probe init --qemu "$qemu" --prepared "$stage/parsed" \
  --machine cubs-gic-lab --smp 7 --dtb "$stage/dt/cubs-no-dsu.dtb" --secure \
  --exception-log "$stage/el3-exceptions.log" --log "$stage/trusty-el3.log"
python3 lab.py probe init --qemu "$qemu" --prepared "$stage/parsed" \
  --machine cubs-gic-lab --smp 7 --dtb "$stage/dt/cubs-no-dsu.dtb" \
  --secure --virtualization --seconds 22 --log "$stage/gcdd-fault.log"

cp "$stage/dt/cubs-no-dsu.dtb" "$stage/dt/cubs-no-gcdd.dtb"
fdtput -t s "$stage/dt/cubs-no-gcdd.dtb" /gcdd status disabled
python3 lab.py probe init --qemu "$qemu" --prepared "$stage/parsed" \
  --machine cubs-gic-lab --smp 7 --dtb "$stage/dt/cubs-no-gcdd.dtb" \
  --secure --virtualization --seconds 22 --log "$stage/google-perf-fault.log"

cp "$stage/dt/cubs-no-gcdd.dtb" "$stage/dt/cubs-no-perf-monitor.dtb"
fdtput -t s "$stage/dt/cubs-no-perf-monitor.dtb" /gs_perf_mon status disabled
python3 lab.py probe init --qemu "$qemu" --prepared "$stage/parsed" \
  --machine cubs-gic-lab --smp 7 --dtb "$stage/dt/cubs-no-perf-monitor.dtb" \
  --secure --virtualization --seconds 22 --log "$stage/famodel-fault.log"
python3 lab.py probe init --qemu "$qemu" --prepared "$stage/parsed" \
  --machine cubs-gic-lab --smp 7 --dtb "$stage/dt/cubs-no-perf-monitor.dtb" \
  --secure --virtualization --memory-mib 3072 --seconds 22 --log "$stage/gia-fault.log"
```

Three GiB of guest RAM covers the stock tree's `famodel` carve-out at `0xc0000000`. The last run should show successful heap registration and the pre-SGIA fault in `irq_gia_lib`. The four disabled nodes and the direct kernel entry are diagnostic choices. The secure service remains unavailable even when EL3 is enabled.

## Test and enable SGIA

The focused qtest runs on the DVT tree and checks the level and pulse registers, a cascaded line, and pending state in the GIC distributor. Boot the same diagnostic tree with `--sgia` to exercise the original drivers. The most advanced DVT probe loads both GIA modules and then stops at `goog_mba_ctrl_probe`.

```bash
python3 test-sgia.py --qemu "$qemu" --dtb "$stage/dt/cubs-no-perf-monitor.dtb"
python3 lab.py probe init --qemu "$qemu" --prepared "$stage/parsed" \
  --machine cubs-gic-lab --smp 7 --dtb "$stage/dt/cubs-no-perf-monitor.dtb" \
  --secure --virtualization --memory-mib 3072 --sgia --seconds 27 \
  --log "$stage/sgia-mba-fault.log"
```

The same result was reproduced on the tree labelled `CUBS MP`. Compose base 0 with `overlay-10.dtbo` and apply the four diagnostic changes to that copy to reproduce the MP result. The model is restricted to direct kernel boot with a composed CUBS tree. Its hardware assumptions are in the [technical report](REPORT.md).

## Reproduce the AONSS transport probe

The mailbox change is optional. The [pre-MBA checkpoint](evidence/pre-mba-checkpoint.json) uses the first three patches and the same DVT and MP trees. The MBA test uses QEMU GPIO as the remote endpoint and sets a synthetic register profile for test coverage. The stock firmware probe enables the transport without injecting a hardware revision.

```bash
python3 test-mba.py --qemu "$qemu" --dtb "$stage/dt/cubs-no-perf-monitor.dtb"
python3 lab.py probe init --qemu "$qemu" --prepared "$stage/parsed" \
  --machine cubs-gic-lab --smp 7 --dtb "$stage/dt/cubs-no-perf-monitor.dtb" \
  --secure --virtualization --memory-mib 3072 --sgia --aonss-mba --psci-topology --seconds 40 \
  --log "$stage/aonss-stock.log"
```

The same commands work with the diagnostic MP tree. The model expects hardware profile data in the form `revision:words:client-db:host-db:...`, with one capability tuple for each client index 0–3. The qtest profile is for transport testing. The stock probe reports unknown identity at `0x0b9d0004` and returns an MMIO transaction error. No peer firmware responses are generated.

`--psci-topology` preserves the original children under `/psci` while QEMU installs its standard PSCI method and function IDs. The guest finds phandle `0x3cf`, which the stock UFS node references. QEMU still lacks the extended CPU suspend behavior required to register those power domains. Omitting the flag reproduces the previous checkpoint. [DTB check](evidence/psci-topology-test.txt), [DVT boot](evidence/psci-dvt-stock.txt), [MP boot](evidence/psci-mp-stock.txt)

The experimental profiles use major 1, 2 or 3 with four payload words and sixteen doorbells in each direction per client. The stock probe consumes global capacity words for majors 1 and 2, and client-local capacity words for major 3. The optional extra banks use the same test profile. With all three banks enabled the original kernel executes 84 traced transactions across twelve doorbell clients and then faults at physical `0x0ea60034`, the separate CPM queue-mode request mailbox. AoC firmware and its services have yet to initialize. [Trace checks](evidence/aoc-mba-boot/trace-checks.txt), [CPM address](evidence/aoc-mba-boot/cpm-physical.txt)

```bash
python3 lab.py probe init --qemu "$qemu" --prepared "$stage/parsed" \
  --machine cubs-gic-lab --smp 7 --dtb "$stage/dt/cubs-no-perf-monitor.dtb" \
  --secure --virtualization --memory-mib 3072 --sgia --aonss-mba --psci-topology \
  --experimental-aonss-major 3 --experimental-aoc-mba adsp-ambss \
  --aonss-trace "$stage/aoc-mmio.txt" --seconds 120 --log "$stage/aoc-uart.txt"
python3 check-mba-trace.py "$stage/aoc-mmio.txt" --major 3 --scope adsp-ambss
for bank in sc adsp ambss; do
  python3 test-mba.py --qemu "$qemu" --dtb "$stage/dt/cubs-dvt.dtb" --bank "$bank"
done
```

## Test original partition data over UFS

Build a read-only, sparse 10 GiB `super` backed by original DLKM payloads. The `--partitions` selection leaves the other logical partitions unpopulated. The command checks the payloads against the factory ZIP directory and records their hashes and byte offsets. The full build path needs all six slot A images in the staging directory and enough writable space for the inputs and resulting image. On the current host, the verified partial image uses about 61 MiB of tmpfs allocations.

```bash
python3 super-image.py build --stock "$stage/stock" --image "$stage/super-dlkm.raw" \
  --partitions system_dlkm vendor_dlkm
python3 super-image.py verify --stock "$stage/stock" --image "$stage/super-dlkm.raw"
```

The PCI regression checks the reconstructed image's capacity, liblp metadata, DLKM extents and write rejection alongside the upstream controller tests.

```bash
ninja -C "$stage/qemu-build" -j6 tests/qtest/qos-test
QTEST_QEMU_BINARY="$qemu" CUBS_TEST_SUPER="$stage/super-dlkm.raw" \
  "$stage/qemu-build/tests/qtest/qos-test" \
  -r /aarch64/virt/generic-pcihost/pci-bus-generic/pci-bus/ufs
```

For the complete factory logical payload, run the read-only NBD export with nbdkit's Python plugin. It fetches original stored ZIP ranges on demand. The export includes the six slot A filesystems and `system_other.img` mapped to `system_b` as directed by the stock flash plan. The remaining slot B entries have no factory payload in that plan.

```bash
nbdkit -f -r -U "$stage/super.sock" python "$project/super-range.py" stock="$stage/stock"
```

With the export running, use Python bindings for libnbd to check the metadata copies, sample all seven extents and validate two dm-verity data pages per slot A partition against the signed AVB roots. The standard HCI test exercises DMA and the stock IRQ route. The QEMU machine accepts this HCI mapping only under qtest with no kernel or firmware.

```bash
python3 test-super-range.py --socket "$stage/super.sock" --stock "$stage/stock"
python3 verify-avb.py --avbtool "$stage/upstream/avbtool.py" --stock "$stage/stock" \
  --extra "$stage/secure-stock" --super-socket "$stage/super.sock"
fdtoverlay -i "$stage/dt/base-00.dtb" -o "$stage/dt/cubs-mp.dtb" "$stage/dt/overlay-10.dtbo"
for tree in "$stage/dt/cubs-dvt.dtb" "$stage/dt/cubs-mp.dtb"; do
  QTEST_QEMU_BINARY="$qemu" CUBS_TEST_DTB="$tree" CUBS_TEST_SUPER_SOCKET="$stage/super.sock" \
    "$stage/qemu-build/tests/qtest/qos-test" -p /cubs/ufs-hci/readonly-super
done
```

The physical UFS GPT, platform clocks and reset, PHY SRAM, SMMU and secure storage services remain open. The NBD export supplies the reconstructed `super` content as a standalone test LUN.

Each probe writes a serial log and a JSON file with the exact arguments and exit or timeout status. The serial markers determine the guest milestone. QEMU can exit with zero after a guest panic when `-no-reboot` is set.
