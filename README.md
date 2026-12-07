# Steam Cheat Engine Launcher

Launch an existing Cheat Engine installation from Bottles into the Proton prefix of a running Steam game on Linux. The launcher does not install Cheat Engine or copy its files into the game prefix. The idea is to have a single copy of Cheat Engine for every steam game, or a single copy of any given version of  Cheat Engine for when updates break your cheat tables.

## Features

- Detects running Steam Proton games and launches Cheat Engine in the selected game’s prefix.

- Finds existing Cheat Engine installations across neighboring Wine/Proton prefixes and lets you choose the EXE variant. The optional default-folder scan covers Bottles, Heroic, and Lutris, including Flatpak layouts.

- Requires Protontricks (`protontricks-launch`), but does not need Protonhax.

- Remembers your folders and selections. If you set a cheat tables folder, the launcher adds a shortcut to Favorites in the selected game’s prefix.

- Provides a desktop GUI and a terminal mode with `--dry-run` to preview the launch command.

## Screenshots

**Launch tab** — Select a running Steam Proton game, a Cheat Engine installation, and an EXE variant.

![Launch tab with game, installation, and EXE variant selectors and a launch log](assets/Main-Window.png)

**Config tab** — Set the Wine/Proton prefixes folder and the optional cheat tables folder.

![Config tab with the prefixes and cheat tables folder fields](assets/Config-Tab.png)

## Requirements

- For the ZIP or source checkout: Python 3.9 or newer and Python Tk support for the GUI (`tk` on Arch/CachyOS). The AppImage bundles Python and Tk.

- `protontricks-launch` available on the desktop session's PATH.

- An existing Cheat Engine installation in a Wine/Proton prefix and a running Windows game under Steam Proton. If Steam normally launches a native Linux build, open the game's Properties → Compatibility, force a Proton runner, and restart the game.

## Run the AppImage

Download the x86_64 AppImage from Releases, make it executable, and run it:

```sh
chmod +x steam-cheat-engine_*_x86_64.AppImage
./steam-cheat-engine_v0.1.0_x86_64.AppImage
```

If FUSE is unavailable, prefix the launch command with `APPIMAGE_EXTRACT_AND_RUN=1`. The AppImage still needs host Protontricks and may not run on older Linux distributions. It uses the same saved settings as the installed launcher.

## Install for your user (ZIP or source)

Run the installer on your Linux desktop. No `sudo` is needed. The installer finds the Python script and icon next to itself, so you can run it from any working directory by passing its path. The installed copy is independent of the source directory.

```
./install.sh
```

Search for **Steam Cheat Engine Launcher** in your application menu. You can also start it directly with `"$HOME/.local/bin/steam-cheat-engine" --gui`. In **Config**, set your **Cheat Engine Wine/Proton prefixes folder** and, optionally, your cheat tables folder. Start the Windows game, return to **Launch**, refresh the game list if needed, and select the installation and EXE variant.

To add the usual locations automatically, enable **Detect default Bottles, Heroic, and Lutris prefixes (including Flatpak)** in **Config**. This checks regular bottles and managed `umu/prefixes` under Bottles' native and Flatpak data directories, standalone UMU's `~/Games/umu`, Heroic's `~/Games/Heroic/Prefixes`, Lutris' `~/Games` and the default Wine prefix, plus known Flatpak app-data layouts. It adds to your manually configured folder; you can also leave that field blank. For custom locations, use the manual field because detection does not scan the whole drive.

If terminal launches work but the menu launch cannot find Protontricks, check that `protontricks-launch` is on your graphical session's PATH, not just on a PATH configured by your interactive shell. Without installing, you can preview a launch with `python3 steam-cheat-engine.py /path/to/prefixes --dry-run` while the game is running.

If the menu shows an older or missing icon, rerun `install.sh` and reopen the menu. The installer gives a changed PNG a new filename so the menu does not reuse the old icon path. If the app menu shows the new icon but a pinned shortcut still shows the old one, unpin it and pin the app again from the menu.

### Update

Rerun `install.sh` from the updated checkout to update the script, menu entry, and icon. Preferences are stored separately and carry over.

## Uninstall

Close the launcher, then run this from the project folder. No `sudo` is needed.

```sh
./uninstall.sh
```

This removes the installed launcher, menu entry, and icons. It keeps your preferences, Bottles installation, Steam games, and cheat tables. To also delete your saved launcher preferences:

```sh
./uninstall.sh --purge-settings
```

If you configured a cheat tables folder, the launcher may have created two symbolic links in each game prefix it used. The uninstaller leaves those alone. If you want to clean them up too, locate that game's `pfx/drive_c` (the Launch log shows the prefix), verify these are the launcher-created symbolic links, and remove the links only:

- `users/steamuser/Favorites/Cheat Tables`

- `.steam-cheat-engine/tables`

Do not follow the links when deleting them or delete the real tables directory. Removing the launcher does not require deleting a Steam prefix or uninstalling Protontricks.

## Build the AppImage

On a matching x86_64 or aarch64 host, install Python 3.12+ with Tkinter and venv, and put [appimagetool](https://github.com/AppImage/appimagetool/releases) on PATH. Run `./build-appimage.sh` from a source checkout. Set `VERSION` to override the filename version or `APPIMAGETOOL` to select an absolute tool path. The build may download PyInstaller and the AppImage runtime. For distributing to older Linux systems, build on an older glibc baseline.

## License and credits

I know literally nothing about code licenses.

Feel free to use, modify, or share the launcher code but don't use it for for-profit purposes other than game streaming or something... IDK practice good judgement. It was made with mostly AI for personal use. The launcher itself doesn't use AI when it runs.

I don't own Steam or Cheat Engine. This launcher isn't affiliated with either project, and this permission doesn't cover their software, or other third-party material.

