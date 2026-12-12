# Start Pixel 11

Unpack the archive first. The first launch downloads the pinned Pixel 11
Android 17 firmware from Google. It downloads small boot images first and
caches the system partitions as Android reads them. Keep around 16 GB free.
The default guest gets 6 GiB of RAM. The virtual phone stays offline.

## Linux x86-64

Open a terminal in the extracted folder and run:

```sh
bash start-pixel11.sh
```

The bundle carries its own QEMU and lz4. It needs Python 3.11 or newer,
Python GObject, GTK 3, OpenGL and a Vulkan driver on the host. On supported
Ubuntu releases the packages are `python3-gi gir1.2-gtk-3.0 libgl1 libegl1
libvulkan1` and the vendor's Vulkan driver. Mesa users also need
`mesa-vulkan-drivers`.

## Windows x86-64

This version runs in Ubuntu under WSL 2, with the window shown by WSLg.
It needs Windows 11 or Windows 10 build 19044 or newer.
[Microsoft's WSLg setup](https://learn.microsoft.com/en-us/windows/wsl/tutorials/gui-apps)
has the WSL and graphics driver steps.

Use Ubuntu 24.04 or newer for Python 3.11 or newer. Inside Ubuntu, install
the viewer packages:

```sh
sudo apt update
sudo apt install python3-gi gir1.2-gtk-3.0 libgl1 libegl1 libvulkan1 mesa-vulkan-drivers
```

Extract the ZIP and double-click `Start Pixel 11.cmd`. The launcher expects
a WSL distribution named `Ubuntu`. The `PIXEL11_DISTRO` environment variable
selects a different name.

## Guest data

Guest writes go to a separate qcow2 disk under
`${XDG_DATA_HOME:-$HOME/.local/share}/pixel11-lab`. On Windows that's inside
Ubuntu's filesystem. Run the same launcher again to keep using the same data.
Closing the viewer leaves Android running. Ctrl+C in the launch terminal
stops the session.

```sh
bash start-pixel11.sh --check
bash start-pixel11.sh --board mp
bash start-pixel11.sh --state /path/with/space/for/data
```

`--check` runs before any firmware download. The launch terminal prints
the path to the boot log. The first boot can take a few minutes.
