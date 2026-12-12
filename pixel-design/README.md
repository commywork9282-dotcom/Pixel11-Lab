# pixel-design

The CLI reads colours, sizes, icons and motion from the Pixel 11 guest. Its
saved kit works on its own and includes light and dark screens.

## The saved kit

For offline commands in a Git checkout, unpack a preview archive and copy
its `pixel-design/kit` folder into this directory. The kit holds design
tokens, screen specifications, icons and motion samples.
[Download the preview](https://github.com/commywork9282-dotcom/Pixel11-Lab/releases/tag/v0.1.0-preview.1)

Run the CLI from this directory with Python 3, NumPy and Pillow installed.

```sh
./pixel-design tokens systemui tile
./pixel-design find Switch
```

## Measuring the guest

```sh
./pixel-design do "open settings:display"
./pixel-design elements
./pixel-design redline "Dark theme"
./pixel-design press "Dark theme"
./pixel-design motion "tap Dark theme"
./pixel-design compare /path/to/screenshot.png
```

Pictures go into `out/`. Measurements use dp at 2.625 pixels per dp.
View bounds come from Android. Fills and corner radii are estimated from
the rendered picture. A gesture may change the guest, for example by
turning a switch on. `press` cancels the gesture after recording it.

```sh
./pixel-design icon systemui find wifi
./pixel-design icon settings ic_homepage_display light
./pixel-design theme
```

The saved palette uses seed `#485A8C` and style `TONAL_SPOT`. Icon colours
that follow the theme are shown as `currentColor` in SVG.

## VM and MCP

ADB defaults to `127.0.0.1:5555`. The live commands use the frame file at
`/dev/shm/cubs/screen`. Set `PIXEL_SERIAL` or `PIXEL_FRAMES` for another
guest. The [boot notes](../pixel11-vhw/lean-boot/README.md) describe the
local VM staging layout. `PIXEL_LAB`, `PIXEL_DATA` and `PIXEL_STORE` select
the existing staging directory, guest disk and backup directory for
`pixel-design vm`.

`./pixel-design mcp` runs the same tools over standard input and output.
