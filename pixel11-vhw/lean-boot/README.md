# Pixel 11 graphical boot

Run Google's Pixel 11 factory firmware (`cubs`, Android 17,
`CP4A.261205.008.B2`) with a device tree for QEMU's hardware. For the
packaged VM, see the [startup guide](../../release/START.md).

The graphical boot uses QEMU PCI UFS and virtio devices. The test setup
can boot the DVT and MP variants of the tree.

## Guest configuration

Stock and unmodified: kernel, ramdisks, all six slot A partitions, dm-verity on every logical partition, SELinux enforcing with the factory policy, and all apps.

The lab adds one thing to the disk, an `odm` partition. It is listed in a replacement fstab in the ramdisk and is not signed. The rest of this table says what it holds and what else differs from a real phone.

| Area | What the lab does |
| --- | --- |
| Verified boot | Acts as the bootloader of an **unlocked** phone: `verifiedbootstate=orange`, with the real vbmeta digest. It never claims a green boot. `system_dlkm` and `vendor_dlkm` report `VerificationError`, which an unlocked phone tolerates. |
| KeyMint | AOSP's open `nonsecure` test service with its own test keys. It does not imitate Pixel hardware attestation. Trusty, GSA, Citadel, Gatekeeper and Weaver do not run. A PIN or password was not tried. |
| Graphics | Open gfxstream guest driver, minigbm and drm_hwcomposer in place of PowerVR. HWUI draws through ANGLE, because Skia's Vulkan backend draws circles wrong on gfxstream. |
| Kernel modules | `virtio-gpu`, `virtio_input` and `virtio_net` from public GKI build 17188881. |
| Absent hardware | Modem, NFC, GNSS, sensors, fingerprint, vibrator, TPU and camera services are kept from starting. [List](layer/services-off.txt) |
| Bluetooth | Declared but off: there is no radio. Settings crashes on three pages when it is declared absent: Connected devices, Sound and Accessibility. |
| Battery | Reported as full and on mains. |
| `com.android.pixeldisplayservice` | Uninstalled for user 0. It needs the panel's HAL and otherwise crashes and restarts for ever. |
| Network | `--internet` connects virtio Ethernet to QEMU's user-mode network. Without it, the guest runs offline. `--adb` optionally forwards a loopback port to the guest. |

The open guest parts come from Cuttlefish build 17174557 (`aosp_cf_arm64_only_phone`). They are drivers and test HALs; no part of the system image or the interface is replaced.

## Run

Apply the eight base patches in the [QEMU build notes](../README.md), then apply `qemu-10.2.1-cubs-boot-ecam.patch`, `qemu-10.2.1-cubs-tcg-speed.patch` and `qemu-10.2.1-cubs-gpu.patch` before configuring QEMU. The GPU build needs rutabaga and gfxstream. The [checkpoints](../checkpoints/) contain the host libraries and the builds used in the lab.

`tools/up.sh` records the original launch and its machine-specific paths. On a new checkout, supply the local stock images, lean DTB and ODM layer, then run `factory-disk.py` and `boot.py` with those paths. Both scripts list their arguments with `--help`. A staged copy of `factory-disk.py` can locate the project's Python modules through `PIXEL_VHW`.

```bash
DATA=/dev/shm/cubs/data.qcow2 GRAPHICS=gpu ADB=5555 tools/up.sh run1 28800 --quiet --memory-mib 6144
python3 -I viewer.py /dev/shm/cubs/screen touch.sock   # closing the window leaves the guest running
adb -s 127.0.0.1:5555 shell svc power reboot           # clean shutdown: QEMU exits on guest reset
```

`DT=mp` selects the other board. `layer/plan.py` and `odm-layer.py` rebuild the `odm` image.

To read the interface's design off the running phone, use [pixel-design](../../pixel-design/README.md).
