# Pixel 11 Lab

This is the Pixel 11 setup I use as a reference for Kernora. It boots
Google's Android 17 build `CP4A.261205.008.B2` in QEMU and lets me check
how a screen actually looks and moves.

The build runs on x86-64 Linux. Pixel Launcher, SystemUI and Settings work.
QEMU provides the devices the guest needs, and the lab uses a test KeyMint
service. The guest stays offline.

## Downloads

The [preview release](https://github.com/commywork9282-dotcom/Pixel11-Lab/releases)
has a Linux bundle and a Windows launcher for WSL 2. Both download the
factory firmware on the first run.

[Windows and Linux setup](release/START.md) · [Инструкция на русском](release/START.ru.md)

## Screenshots

Taken from the running guest with the default dark theme.

<table>
  <tr>
    <td><img src="pixel11-vhw/lean-boot/evidence/2026-12-11-mp-home.png" alt="Pixel Launcher home screen" width="245"></td>
    <td><img src="pixel-design/kit/screens/night/settings-root.png" alt="Android Settings" width="245"></td>
  </tr>
  <tr>
    <td align="center">Home screen</td>
    <td align="center">Settings</td>
  </tr>
</table>

## What's in it

- The QEMU patches and launch scripts for booting the Pixel factory images.
- A local reference for 32 screens in each theme, with sizes, colours, icons
  and samples of common animations.
- A tool for measuring the live guest, looking up design tokens and comparing
  screenshots. It also runs as an MCP server.

## Using the reference

The saved reference works with the guest off. The CLI needs Python 3, NumPy
and Pillow.

```sh
./pixel-design/pixel-design tokens systemui tile
./pixel-design/pixel-design find 'Dark theme'
```

The [design tool manual](pixel-design/README.md) covers live measurements
and animation captures. The [dark theme overview](pixel-design/kit/screens/overview-night.png)
shows the saved screens.

## Building

The [QEMU build notes](pixel11-vhw/README.md) cover fetching and unpacking
the factory images. The [guest setup](pixel11-vhw/lean-boot/README.md) covers
the boot patches, hardware substitutions and local staging layout.

## Layout

- `pixel11-vhw/` holds the QEMU patches, boot scripts, logs and checkpoints.
- `pixel-design/` holds the CLI, Android resource probe and saved reference.

## Credits

The lab uses QEMU and open drivers from Android Cuttlefish. The interface
and captured assets come from Google's Pixel firmware. See [NOTICE](NOTICE)
for the project and upstream material.
