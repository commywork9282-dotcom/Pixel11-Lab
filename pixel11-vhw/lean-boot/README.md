# Pixel 11 firmware on a lean device tree

Google's factory firmware for the Pixel 11 (`cubs`, Android 17, `CP4A.261205.008.B2`) boots to its own SystemUI, Pixel Launcher and Settings in QEMU, on both the DVT and MP device trees (2026-12-11). Drawing runs on the host's graphics card. A boot takes about two minutes, and Google's apps keep the guest busy for roughly four more.

![Every launcher app on DVT](evidence/2026-12-10-dvt-apps.jpg)

The tree lists only hardware QEMU really has: 666 of 729 device nodes are set to `disabled` in a scratch copy, so the stock drivers load and bind to nothing. CPM, AONSS, AoC, SGIA, SMMU and the Pixel UFS controller are not involved.

## What is stock and what is not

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
| Network | Isolated. Only adb on `127.0.0.1:5555` reaches the guest. Google's setup wizard was skipped through settings, and no terms were accepted. |

The open guest parts come from Cuttlefish build 17174557 (`aosp_cf_arm64_only_phone`). They are drivers and test HALs; no part of the system image or the interface is replaced.

## Speed

Measured on an i5-10400F with a GTX 1650, on DVT. "Scroll" is the Settings list: median and 90th percentile frame time, and frames drawn in the same scripted swipes.

| State | Boot | Settings cold start | Scroll p50 / p90 | Frames |
| --- | --- | --- | --- | --- |
| Crash loops and power HAL retries fixed, QEMU as released | 212 s | 5.9 s | 48 / 150 ms | 94 |
| + CPU emulation patch | 116 s | 4.6 s | 25 / 31 ms | 269 |
| + PGO and LTO build | 114 s | 4.0 s | 22 / 28 ms | 258 |
| + one 60 Hz panel mode | 116 s | 2.8–3.8 s | 29 / 48 ms | 360 |

The last step raises the frame count by 40 %. The frame times rise because Android was previously held to 37.5 frames a second. MP gives 31 / 48 ms and 356 frames.

What made the difference:

- **[CPU emulation patch](../qemu-10.2.1-cubs-tcg-speed.patch).** Exceptions no longer take QEMU's global lock, an address space switch no longer discards kernel translations, and a TLB invalidation by ASID goes only to the vCPUs that run it. It is correct only for a machine without EL2 and EL3, which it checks for.
- **[Graphics patch](../qemu-10.2.1-cubs-gpu.patch).** Reading a frame back no longer holds the global lock. Frames go to a shared file, which [viewer.py](viewer.py) maps.
- **Guest settings.** [The layer](layer/) drops power hints for absent hardware. The kernel runs with `arm64.nopauth`. SVE and PAuth must stay in the CPU model, since the userland is built for them.

## Faults worth knowing

- **Boot stalls with `VIRTGPU_WAIT failed with EBUSY`.** The guest has filled its graphics queue and waits; QEMU was never told. One way to get there is a missing barrier in QEMU between writing `avail_event` and reading the avail index. The graphics patch adds it, yet one later boot stalled the same way, for a reason not found. So the patch also looks at the queue every 5 ms, and takes buffers that have waited through two looks. The log then says `missed N notifications`. Most come in the first minutes after boot.
- **The guest dies when its screen goes off.** Android suspends the kernel, and nothing in the lab can wake it: touch, console and `system_wakeup` all fail. [`lab-awake`](layer/awake/Awake.java) holds a wake lock, so the screen can now go off and come back.
- **The camera cutout is tiny and off centre, and animation is capped at 37.5 Hz.** QEMU's EDID offers 5120×2160, which Android takes for the panel size. `CUBS_PANEL=hz,width_mm,height_mm` describes a phone panel instead. `boot.py` sets it.
- **Random I/O errors in the guest.** Ubuntu limits each user to 80 % of a tmpfs. Keep the guest disk on a different tmpfs from the build tree.
- **The phone powers off after boot.** A battery that is present at 0 % does that. `lab-boot.sh` sets `present` last.

## Tests

| Test | Result |
| --- | --- |
| 27 launcher apps | All open. Now Playing crashes in `com.google.android.as`, on a malformed UUID; the cause is not known. Apps that need an account or the internet stop at that screen. |
| 21 Settings pages | All open, 16 of them checked on the current layer. Developer options crashes if the lab sets `ro.debuggable=1`, so it does not. |
| MP | Boots in 122 s. Home screen, scrolling and three Settings pages checked. |
| Restart | Guest-initiated shutdown and restart on the same `/data`, repeatedly. |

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
