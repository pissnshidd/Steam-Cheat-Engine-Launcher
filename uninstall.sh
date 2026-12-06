#!/bin/sh
# Uninstall this user's launcher without touching game prefixes or cheat tables.
set -eu

usage() {
    printf '%s\n' 'Usage: uninstall.sh [--purge-settings]' \
        'Remove the launcher, app-menu entry, and icons for the current user.' \
        'Use --purge-settings to also delete saved launcher preferences.'
}

case "$#:${1-}" in
    0:) purge_settings=false ;;
    1:--purge-settings) purge_settings=true ;;
    1:-h|1:--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac

data_home=${XDG_DATA_HOME:-"$HOME/.local/share"}
config_home=${XDG_CONFIG_HOME:-"$HOME/.config"}

rm -f -- "$HOME/.local/bin/steam-cheat-engine" \
    "$data_home/applications/steam-cheat-engine.desktop" \
    "$data_home/icons/hicolor/512x512/apps/steam-cheat-engine.png" \
    "$data_home/steam-cheat-engine/icons"/steam-cheat-engine-*.png

if [ "$purge_settings" = true ]; then
    rm -f -- "$config_home/steam-cheat-engine/settings.json"
    printf 'Uninstalled Steam Cheat Engine Launcher and removed its saved preferences.\n'
else
    printf 'Uninstalled Steam Cheat Engine Launcher. Saved preferences were kept.\n'
fi
