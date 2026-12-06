#!/bin/sh
# Install or update the launcher and its app-menu entry for the current user.
set -eu

source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
data_home=${XDG_DATA_HOME:-"$HOME/.local/share"}
launcher="$HOME/.local/bin/steam-cheat-engine"
icon_source="$source_dir/assets/steam-cheat-engine.png"
window_icon="$data_home/icons/hicolor/512x512/apps/steam-cheat-engine.png"
desktop_entry="$data_home/applications/steam-cheat-engine.desktop"

for source in "$source_dir/steam-cheat-engine.py" "$icon_source"; do
    if [ ! -f "$source" ]; then
        printf 'Missing installer input: %s\n' "$source" >&2
        exit 1
    fi
done

# Desktop launchers may cache an icon by path even after the PNG is replaced.
icon_hash=$(sha256sum < "$icon_source")
menu_icon="$data_home/steam-cheat-engine/icons/steam-cheat-engine-${icon_hash%% *}.png"
install -Dm755 -- "$source_dir/steam-cheat-engine.py" "$launcher"
install -Dm644 -- "$icon_source" "$window_icon"
install -Dm644 -- "$icon_source" "$menu_icon"
mkdir -p -- "$data_home/applications"
cat > "$desktop_entry" <<EOF
[Desktop Entry]
Type=Application
Name=Steam Cheat Engine Launcher
Exec="$launcher" --gui
Icon=$menu_icon
Terminal=false
Categories=Game;Utility;
EOF

printf 'Installed Steam Cheat Engine Launcher. Search for it in your application menu.\n'
