Turn FASTQ files, or the output you got from a core facility or company, into a Seurat v5 `.rds` and an AnnData `.h5ad`, now with installers for every computer.

## Download

| Your computer | File |
|---|---|
| Mac with Apple Silicon (M1 and later) | [`ursoDATA-{VER}-arm64.dmg`](https://github.com/ursomics/ursoDATA/releases/download/v{VER}/ursoDATA-{VER}-arm64.dmg) |
| Mac with an Intel processor | [`ursoDATA-{VER}-x86_64.dmg`](https://github.com/ursomics/ursoDATA/releases/download/v{VER}/ursoDATA-{VER}-x86_64.dmg) |
| Windows 10/11 (64-bit) | [`ursoDATA-Setup-{VER}.exe`](https://github.com/ursomics/ursoDATA/releases/download/v{VER}/ursoDATA-Setup-{VER}.exe) |
| Linux (64-bit, any distribution) | [`ursoDATA-{VER}-x86_64.AppImage`](https://github.com/ursomics/ursoDATA/releases/download/v{VER}/ursoDATA-{VER}-x86_64.AppImage) |
| Linux (Ubuntu, Debian, Mint, Pop!_OS) | [`ursodata_{VER}_amd64.deb`](https://github.com/ursomics/ursoDATA/releases/download/v{VER}/ursodata_{VER}_amd64.deb) |
| Linux (plain folder, no install) | [`ursoDATA-{VER}-x86_64-linux.tar.gz`](https://github.com/ursomics/ursoDATA/releases/download/v{VER}/ursoDATA-{VER}-x86_64-linux.tar.gz) |

The Mac apps are **signed and notarized by Apple**, so they open with a normal double-click: open the dmg and drag ursoDATA to Applications. On Windows, SmartScreen may ask once: click **More info → Run anyway**. On Linux, make the AppImage executable (`chmod +x ursoDATA-*.AppImage`, or right-click → Properties → Permissions) and double-click it; or install the .deb (`sudo apt install ./ursodata_{VER}_amd64.deb`); or unpack the .tar.gz and run `./ursoDATA` (or `./install.sh` for a menu entry, no sudo). Step-by-step help with screenshots is in the [manual](https://github.com/ursomics/ursoDATA/blob/main/docs/MANUAL.md).

The apps include everything for starting from existing pipeline output and writing `.h5ad`. Aligners (STAR, kb, salmon…) and R/Seurat are installed separately: the app has an **Install** button for each one.

## New in 0.1.6

- **Two more Linux downloads:** a **.deb** for Ubuntu, Debian, Mint and Pop!_OS (normal install with an app-menu icon and the `ursodata` command) and a **.tar.gz** folder that needs no installation.

## What's new since 0.1.1

- **About this step** box at the top of every step: what goes in → what the step does → what comes out, with *Why*, *What it does* and *What to check*.
- **New sidebar:** numbered steps with a status line under each, drag the thin line to make it wider, A / A / A text sizes, Light / Auto / Dark, **Packages in this machine** with Install buttons.
- **New U-bear look:** app icon, logo in the app and web UI, and a Mac installer window with an arrow to Applications.
- **Progress bar at the bottom** while a run or download is working; the run log is on the Run page.
