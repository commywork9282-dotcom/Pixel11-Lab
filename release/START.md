# Start Pixel 11

[Русская версия](START.ru.md)

Get the archive for your PC from [GitHub Releases](https://github.com/commywork9282-dotcom/Pixel11-Lab/releases).
Use the `linux-x86_64.tar.gz` asset on Linux or the `windows-wsl2-x86_64.zip`
asset on Windows. Both include QEMU and lz4. Keep about 16 GB free where the
guest data will live. The VM uses 6 GiB of RAM by default. Keep the PC online
while the launcher fetches the original Android 17 firmware from Google.

## Linux x86-64

Use a graphical desktop with Python 3.11 or newer, GTK 3, OpenGL and a Vulkan
driver. On Ubuntu 24.04, install the dependencies below.

```sh
sudo apt update
sudo apt install python3 python3-gi gir1.2-gtk-3.0 libgl1 libegl1 libvulkan1
```

If your graphics driver uses Mesa, also install `mesa-vulkan-drivers`.
Extract the archive, open a terminal in the resulting `Pixel11-Lab` folder,
and run as your regular user.

```sh
bash start-pixel11.sh --check
bash start-pixel11.sh
```

## Windows x86-64

Use Windows 11 or Windows 10 build 19044 or newer, with Ubuntu 24.04 or
newer in WSL 2. WSLg displays the phone window on the Windows desktop.
The Windows preview still needs end-to-end testing.
[Microsoft's WSLg guide](https://learn.microsoft.com/en-us/windows/wsl/tutorials/gui-apps)

If you need to install Ubuntu, run this from an administrator PowerShell.

```powershell
wsl --install -d Ubuntu-24.04
```

Restart Windows if prompted. Open Ubuntu from the Start menu and create a
Linux username and password when asked. If you already have Ubuntu, use
`wsl --list --verbose` in PowerShell to find its name and check that the
`VERSION` column shows `2`. To convert a WSL 1 distribution, run
`wsl --set-version Ubuntu-24.04 2` with its actual name. [Ubuntu on WSL](https://ubuntu.com/wsl/docs/stable/howto/install-ubuntu-wsl2/)

In the Ubuntu terminal, install the viewer dependencies.

```sh
sudo apt update
sudo apt install python3 python3-gi gir1.2-gtk-3.0 libgl1 libegl1 libvulkan1 mesa-vulkan-drivers
```

Extract the whole ZIP in File Explorer. If your distribution is named
`Ubuntu`, double-click `Start Pixel 11.cmd`. For a different name, open the
extracted `Pixel11-Lab` folder in File Explorer, type `powershell` in the
address bar and press Enter. Run both lines below, using the exact name shown
by `wsl --list --verbose`.

```powershell
$env:PIXEL11_DISTRO = 'Ubuntu-24.04'
& '.\Start Pixel 11.cmd'
```

For a dependency check, run the following from the same folder. Use
`Ubuntu` in place of `Ubuntu-24.04` if that is your distribution's name.

```powershell
wsl --distribution Ubuntu-24.04 --exec bash ./start-pixel11.sh --check
```

## Internet access

The launcher starts Android offline by default. To connect it through
virtual Ethernet, stop the VM and run this from the extracted folder on Linux.

```sh
bash start-pixel11.sh --internet
```

On Windows, run this in PowerShell from the same folder. Keep the
`PIXEL11_DISTRO` setting above if you use a named Ubuntu distribution.

```powershell
& '.\Start Pixel 11.cmd' -Internet
```

Android gets its network settings automatically. QEMU routes the traffic
through your PC's connection, including when the PC uses Wi-Fi.

## First boot

1. Leave the launch terminal open. Preparing the firmware and loading
   Android can take several minutes. The launcher caches parts of the
   firmware as Android reads them.
2. Click and drag in the phone window as you would tap and swipe on a phone.
   Choose a language and region. You can skip copying from another device.
3. If you launched offline, choose **Set up offline** and then **Continue**
   on the Wi-Fi screen.
4. Finish the remaining setup prompts. On the home screen, swipe up to see
   the apps and open **Settings**.

If Pixel Display Services shows a crash during first boot, close the dialog
to return to the setup wizard.

## Window and console

Use **F11** or the fullscreen button to fill the monitor. **Esc** returns to
the window. The phone image scales to the available area so the window has
no side bars.

**Консоль** opens the boot log. For an interactive Android terminal, install
`adb` and `gir1.2-vte-2.91` in Ubuntu and start the VM with `--adb-port 5555`.
On Windows, pass `-AdbPort 5555` to `Start Pixel 11.cmd` from PowerShell.
The terminal connects to Android through the loopback ADB port.

## Guest data

To stop the VM, press **Ctrl+C** in the launch terminal. Closing the phone
window leaves Android running. To reopen it, stop the VM and run the same
launcher again.

The firmware cache and `data.qcow2` are under `~/.local/share/pixel11-lab`
by default, or `$XDG_DATA_HOME/pixel11-lab` if set. On Windows this is inside
Ubuntu. The next launch reuses the same disk and Android settings.

To choose a different device-tree variant or use a separate guest disk,
run these commands from the extracted folder in Linux or Ubuntu under WSL.

```sh
bash start-pixel11.sh --board mp
bash start-pixel11.sh --state "$HOME/pixel11-data"
```

Use `--cache-dir /path/to/cache` to put the factory download cache on a
different filesystem. This is useful when the guest disk is on a RAM disk
with a per-user quota. Keep enough space on the filesystem that holds
`data.qcow2` for apps and their data.

## If it does not start

- Run `--check` first. It checks basic host requirements without downloading
  firmware. If Windows reports **No graphical display found**, check that
  Ubuntu uses WSL 2 and that WSLg is available. [WSLg setup](https://learn.microsoft.com/en-us/windows/wsl/tutorials/gui-apps)
- If the launcher reports a Vulkan error, check your Vulkan driver. On
  Ubuntu with Mesa, check that `mesa-vulkan-drivers` is installed.
- If Android stops while starting, save the terminal output and `boot.log`,
  `boot.qemu.txt` and `disk.log` if present. The terminal prints the log path.
