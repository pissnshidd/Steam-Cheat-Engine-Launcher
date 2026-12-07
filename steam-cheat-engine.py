#!/usr/bin/env python3
"""Launch an existing Bottles copy of Cheat Engine into a live Steam Proton prefix."""

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile


REMINDER = (
    'Steam reminder: If the game has a native Linux version, open Properties → '
    'Compatibility, enable “Force the use of a specific Steam Play compatibility tool”, '
    'choose a Proton runner, and restart the game to launch the Windows version.'
)
CE_DIR = re.compile(r'cheat engine(?:\s+.+)?', re.IGNORECASE)
CE_EXE = re.compile(r'cheatengine(?:-[a-z0-9_-]+)?\.exe', re.IGNORECASE)
PREFERRED_EXE = 'cheatengine-x86_64-sse4-avx2.exe'
WINE_HELPERS = {
    'conhost.exe', 'crashhandler.exe', 'crashhandler64.exe', 'explorer.exe',
    'plugplay.exe', 'rpcss.exe', 'services.exe', 'steam.exe', 'steamwebhelper.exe',
    'svchost.exe', 'werfault.exe', 'wineboot.exe', 'winedevice.exe', 'winemenubuilder.exe',
    'winedbg.exe', 'start.exe',
}


@dataclass(frozen=True)
class Game:
    appid: str
    compatdata: Path
    executables: tuple[str, ...]


def prefix_root(path: Path) -> Path:
    path = Path(os.path.abspath(path.expanduser()))
    if not path.exists():
        raise ValueError(f'Bottles path does not exist: {path}')
    for directory in (path, *path.parents):
        if directory.name.casefold() == 'drive_c':
            return directory.parent.parent
    if path.is_dir():
        return path.parent if (path / 'drive_c').is_dir() else path
    raise ValueError('Supply the directory containing the Bottles prefixes, or a path inside a prefix.')


def prefix_copies(prefix: Path):
    drive = prefix / 'drive_c'
    for parent in (drive / 'Program Files', drive / 'Program Files (x86)'):
        if not parent.is_dir():
            continue
        for install in parent.iterdir():
            if install.is_dir() and CE_DIR.fullmatch(install.name):
                yield from (exe for exe in install.iterdir()
                            if CE_EXE.fullmatch(exe.name) and exe.is_file())


def copy_sort_key(exe):
    return exe.parent.name.casefold(), exe.name.casefold(), str(exe)


def copies(root: Path) -> list[Path]:
    return sorted((exe for prefix in root.iterdir() for exe in prefix_copies(prefix)), key=copy_sort_key)


def default_copies():
    home = Path.home()
    data_home = Path(os.environ.get('XDG_DATA_HOME', ''))
    if not data_home.is_absolute():
        data_home = home / '.local/share'
    flatpak = home / '.var/app'
    bottles_data = data_home / 'bottles'
    bottles_flatpak_data = flatpak / 'com.usebottles.bottles/data/bottles'
    heroic = home / 'Games/Heroic/Prefixes'
    heroic_data = flatpak / 'com.heroicgameslauncher.hgl/data/heroic/Prefixes'
    lutris_data = flatpak / 'net.lutris.Lutris/data/lutris'
    roots = (
        bottles_data / 'bottles', bottles_flatpak_data / 'bottles',
        bottles_data / 'umu/prefixes', bottles_flatpak_data / 'umu/prefixes',
        home / 'Games/umu',
        heroic, heroic / 'default', heroic / 'shared',
        heroic_data, heroic_data / 'default', heroic_data / 'shared',
        home / 'Games', home / 'Games/Lutris',
        lutris_data / 'prefixes', lutris_data / 'games',
    )
    candidates = {home / '.wine'}
    for root in roots:
        candidates.add(root)
        try:
            candidates.update(child for child in root.iterdir() if child.is_dir())
        except OSError:
            continue
    # Check common wrapper names without descending into games or Wine drives.
    matches = []
    for candidate in candidates:
        for prefix in (candidate, candidate / 'pfx', candidate / 'prefix'):
            try:
                matches.extend(prefix_copies(prefix))
            except OSError:
                continue
    return sorted(matches, key=copy_sort_key)


def live_games(proc: Path = Path('/proc')) -> list[Game]:
    games = {}
    for process in proc.iterdir():
        if not process.name.isdecimal():
            continue
        try:
            if process.stat().st_uid != os.getuid():
                continue
            argv0 = os.fsdecode((process / 'cmdline').read_bytes().split(b'\0', 1)[0])
            exe = argv0.replace('\\', '/').rsplit('/', 1)[-1]
            lower = exe.casefold()
            if not lower.endswith('.exe') or lower in WINE_HELPERS or CE_EXE.fullmatch(exe):
                continue
            info = {}
            for entry in (process / 'environ').read_bytes().split(b'\0'):
                key, _, value = entry.partition(b'=')
                if key in {b'SteamAppId', b'STEAM_COMPAT_APP_ID', b'SteamGameId',
                           b'STEAM_COMPAT_DATA_PATH', b'WINEPREFIX'}:
                    info[key] = os.fsdecode(value)
            appid = next((info[key] for key in (b'SteamAppId', b'STEAM_COMPAT_APP_ID', b'SteamGameId')
                          if re.fullmatch(r'[1-9][0-9]*', info.get(key, ''))), None)
            data = Path(info.get(b'STEAM_COMPAT_DATA_PATH', ''))
            if appid is None or not data.is_absolute():
                continue
            data = data.resolve()
            pfx = data / 'pfx'
            if not (pfx / 'drive_c').is_dir():
                continue
            active = info.get(b'WINEPREFIX')
            if active and Path(active).resolve() != pfx.resolve():
                continue
        except (OSError, RuntimeError):
            continue  # Process exited, is inaccessible, or has an invalid symlink.
        games.setdefault((appid, data), set()).add(exe)
    return [Game(appid, data, tuple(sorted(names, key=str.casefold)))
            for (appid, data), names in sorted(games.items(), key=lambda row: (int(row[0][0]), row[0][1]))]


def choose(label, options, lines, number=None):
    if number is None and len(options) == 1:
        return options[0]
    if number is None:
        print(f'Choose {label}:', file=sys.stderr)
        for index, line in enumerate(lines, 1):
            print(f'  {index}. {line}', file=sys.stderr)
        if not sys.stdin.isatty():
            raise ValueError(f'Multiple {label} choices; run in a terminal or pass the selection option.')
        number = input('Number (Enter to cancel): ').strip()
        if not number:
            raise EOFError
    if not str(number).isascii() or not str(number).isdigit() or not 1 <= int(number) <= len(options):
        raise ValueError(f'Invalid selection for {label}: {number}')
    return options[int(number) - 1]


def game_label(game):
    return f'{game.appid}: {", ".join(game.executables)} — {game.compatdata / "pfx"}'


def launch_command(game, exe, debug):
    if (exe.parents[3] / 'drive_c').resolve() == (game.compatdata / 'pfx/drive_c').resolve():
        raise ValueError('The selected executable is already in the target prefix, not a separate bottle.')
    return ['protontricks-launch', *(['-v'] if debug else []), '--appid', game.appid, str(exe)]


def add_tables_favorite(game, folder):
    folder = folder.expanduser().resolve()
    if not folder.is_dir():
        raise ValueError(f'Cheat tables folder does not exist: {folder}')
    prefix = (game.compatdata / 'pfx').resolve()
    profile = prefix / 'drive_c/users/steamuser'
    if not profile.is_dir() or not profile.resolve().is_relative_to(prefix):
        raise ValueError('Could not find the Proton steamuser profile in the selected game prefix.')
    favorites = profile / 'Favorites'
    if not favorites.resolve().is_relative_to(prefix):
        raise ValueError('The Proton Favorites folder is redirected outside the game prefix.')
    favorites.mkdir(exist_ok=True)
    shortcut = favorites / 'Cheat Tables'
    managed = prefix / 'drive_c/.steam-cheat-engine'
    target = managed / 'tables'
    relative = os.path.relpath(target, favorites.resolve())
    if any(p.name.casefold() == shortcut.name.casefold() and p != shortcut for p in favorites.iterdir()):
        raise ValueError(f'A Favorites entry named {shortcut.name} already exists.')
    if os.path.lexists(shortcut) and (not shortcut.is_symlink() or os.readlink(shortcut) != relative):
        raise ValueError(f'A Favorites entry named {shortcut.name} already exists.')
    if managed.is_symlink() or (os.path.lexists(target) and not target.is_symlink()):
        raise ValueError(f'Cannot use the launcher shortcut path: {target}')
    managed.mkdir(exist_ok=True)
    if not target.is_symlink() or target.readlink() != folder:
        with tempfile.TemporaryDirectory(dir=managed) as temporary:
            pending = Path(temporary) / 'tables'
            pending.symlink_to(folder, target_is_directory=True)
            pending.replace(target)
    if not shortcut.is_symlink():
        shortcut.symlink_to(relative, target_is_directory=True)
    return r'C:\users\steamuser\Favorites\Cheat Tables'


def start_launcher(command, game, exe, debug, *, output=None, report=None, tables_folder=None):
    launcher = shutil.which(command[0])
    if launcher is None:
        raise ValueError('protontricks-launch is required on PATH. Install Protontricks for your desktop Steam installation.')
    if not any(g.appid == game.appid and g.compatdata == game.compatdata for g in live_games()):
        raise ValueError('The selected game is no longer running. Restart it and try again.')
    if not exe.is_file():
        raise ValueError('The selected Cheat Engine executable is no longer available. Refresh and try again.')
    if tables_folder is not None:
        favorite = add_tables_favorite(game, tables_folder)
        report(f'Cheat tables folder available at {favorite}\n')
    env = os.environ.copy()
    # PyInstaller prepends its bundled libraries; Protontricks needs the host ones.
    if getattr(sys, 'frozen', False):
        original = env.pop('LD_LIBRARY_PATH_ORIG', None)
        if original is None:
            env.pop('LD_LIBRARY_PATH', None)
        else:
            env['LD_LIBRARY_PATH'] = original
    for key in ('WINEPREFIX', 'WINE', 'WINESERVER', 'PROTON_VERSION', 'STEAM_RUNTIME'):
        env.pop(key, None)
    env['STEAM_COMPAT_DATA_PATH'] = str(game.compatdata)
    if debug:
        env.setdefault('WINEDEBUG', '-all,err+all,warn+module')
        report(f'Launcher: {launcher}\nCommand: {shlex.join(command)}\n')
        report(f'Display variables: DISPLAY={"set" if env.get("DISPLAY") else "unset"}, '
               f'WAYLAND_DISPLAY={"set" if env.get("WAYLAND_DISPLAY") else "unset"}\n')
    return subprocess.Popen(command, env=env, cwd=exe.parent, stdout=output,
                            stderr=subprocess.STDOUT if output is not None else None)


def settings_file():
    xdg = Path(os.environ.get('XDG_CONFIG_HOME', ''))
    config = xdg if xdg.is_absolute() else Path.home() / '.config'
    return config / 'steam-cheat-engine' / 'settings.json'


def load_settings(file):
    try:
        saved = json.loads(file.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return saved if isinstance(saved, dict) else {}


def write_settings(file, settings):
    file.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=file.parent, delete=False) as pending:
        path = Path(pending.name)
        try:
            json.dump(settings, pending, indent=2)
            pending.write('\n')
            pending.close()
            path.replace(file)
        finally:
            path.unlink(missing_ok=True)


def build_window(window, bottles_path=None, *, appid=None, debug=False):
    import tkinter as tk
    from tkinter import filedialog, ttk

    default = Path('/media/games/prefixes/prefixes')
    config = settings_file()
    saved = load_settings(config)

    def saved_path(key):
        value = saved.get(key)
        return Path(value) if isinstance(value, str) and value else None

    initial_path = bottles_path or saved_path('bottles_path')
    if initial_path is None and 'bottles_path' not in saved and default.is_dir():
        initial_path = default
    path = tk.StringVar(master=window, value=str(initial_path or ''))
    tables = tk.StringVar(master=window, value=str(saved_path('tables_folder') or ''))
    detect_defaults = tk.BooleanVar(master=window, value=saved.get('detect_default_prefixes') is True)
    debug_on = tk.BooleanVar(master=window, value=debug or saved.get('debug') is True)
    status = tk.StringVar(master=window)
    games, installs, variants = [], [], []
    executables_by_install = {}
    scanned_sources = None
    window.title('Steam Cheat Engine Launcher')
    data_home = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share')
    for icon_path in (
        Path(__file__).resolve().parent / 'assets/steam-cheat-engine.png',
        data_home / 'icons/hicolor/512x512/apps/steam-cheat-engine.png',
    ):
        if not icon_path.is_file():
            continue
        try:
            icon = tk.PhotoImage(master=window, file=str(icon_path))
            width = max(icon.width(), icon.height())
            scales = dict.fromkeys((width + size - 1) // size for size in (16, 32, 64, 128))
            window.iconphoto(True, *(icon.subsample(scale) for scale in scales))
        except tk.TclError:
            continue
        break
    window.geometry('850x530')
    window.minsize(540, 440)
    window.columnconfigure(0, weight=1)
    window.rowconfigure(0, weight=1)
    tabs = ttk.Notebook(window, name='tabs')
    tabs.grid(sticky='nsew')
    panel = ttk.Frame(tabs, name='launch', padding=14)
    config_panel = ttk.Frame(tabs, name='config', padding=14)
    tabs.add(panel, text='Launch')
    tabs.add(config_panel, text='Config')
    tabs.enable_traversal()
    panel.columnconfigure(0, weight=1)
    panel.rowconfigure(8, weight=1)
    config_panel.columnconfigure(0, weight=1)

    def log(text):
        output.configure(state='normal')
        output.insert('end', text)
        output.delete('1.0', 'end - 500 lines')
        output.see('end')
        output.configure(state='disabled')

    def set_choices(widget, items, labels, selected):
        widget['values'] = labels
        if items:
            widget.current(items.index(selected) if selected in items else 0)
        else:
            widget.set('')

    def refresh_variants(selected=None):
        index = copy_picker.current()
        variants[:] = executables_by_install[installs[index]] if index >= 0 else []
        if selected not in variants:
            selected = next((exe for exe in variants if exe.name.casefold() == PREFERRED_EXE), None)
        set_choices(variant_picker, variants, [exe.name for exe in variants], selected)
        variant_picker.state(['!disabled'] if variants else ['disabled'])
        launch.state(['!disabled'] if games and variants and not refresh_button.instate(['disabled'])
                     else ['disabled'])

    def game_key(game):
        return [game.appid, str(game.compatdata)]

    def save():
        value = path.get().strip()
        saved['bottles_path'] = os.path.abspath(os.path.expanduser(value)) if value else ''
        value = tables.get().strip()
        saved['tables_folder'] = os.path.abspath(os.path.expanduser(value)) if value else ''
        saved['detect_default_prefixes'] = detect_defaults.get()
        saved['debug'] = debug_on.get()
        if game_picker.current() >= 0:
            saved['game'] = game_key(games[game_picker.current()])
        if copy_picker.current() >= 0 and variant_picker.current() >= 0:
            saved['installation'] = str(installs[copy_picker.current()])
            saved['variant'] = str(variants[variant_picker.current()])
        try:
            write_settings(config, saved)
        except OSError as exc:
            log(f'Could not save preferences: {exc}\n')
            print(f'Could not save preferences: {exc}', file=sys.stderr)

    def close_window():
        save()
        window.destroy()

    def refresh():
        nonlocal scanned_sources
        scanned_sources = path.get().strip(), detect_defaults.get()
        manual_path, scan_defaults = scanned_sources
        previous_game = game_key(games[game_picker.current()]) if game_picker.current() >= 0 else saved.get('game')
        previous_install = installs[copy_picker.current()] if copy_picker.current() >= 0 else saved_path('installation')
        previous_exe = variants[variant_picker.current()] if variant_picker.current() >= 0 else saved_path('variant')
        errors = []
        try:
            games[:] = [g for g in live_games() if appid is None or appid == g.appid]
        except OSError as exc:
            games.clear()
            errors.append(str(exc))
        if not games:
            errors.append('No running Steam Proton game found. Start the Windows version and refresh.')
        selected_game = next((g for g in games if game_key(g) == previous_game), None)
        set_choices(game_picker, games, [game_label(g) for g in games], selected_game)
        executables_by_install.clear()
        installs.clear()
        manual_root = None
        found = []
        if manual_path:
            try:
                manual_root = prefix_root(Path(manual_path))
                found.extend(copies(manual_root))
            except (OSError, ValueError) as exc:
                errors.append(str(exc))
        if scan_defaults:
            found.extend(default_copies())
        seen = set()
        for exe in found:
            try:
                key = exe.parent.resolve(), exe.name
            except (OSError, RuntimeError):
                continue
            if key not in seen:
                seen.add(key)
                executables_by_install.setdefault(exe.parent, []).append(exe)
        installs[:] = sorted(executables_by_install, key=lambda p: (p.name.casefold(), str(p)))
        labels = [f'{install.name} — ' + str(install.parent.relative_to(manual_root)
                  if manual_root is not None and install.is_relative_to(manual_root) else install.parent)
                  for install in installs]
        if not installs and (manual_path or scan_defaults):
            errors.append('No Cheat Engine copies found. Check the prefix locations in Config.')
        elif not installs:
            errors.append('Choose a prefixes folder or enable default prefix detection in Config.')
        set_choices(copy_picker, installs, labels, previous_install)
        refresh_variants(previous_exe)
        status.set(' '.join(errors) or 'Select a running game, a Cheat Engine installation, and an EXE variant.')

    def browse():
        selected = filedialog.askdirectory(parent=window, title='Choose the folder containing the bottle prefixes')
        if selected:
            path.set(selected)

    def refresh_paths():
        if (path.get().strip(), detect_defaults.get()) != scanned_sources and not refresh_button.instate(['disabled']):
            refresh()

    def save_paths():
        refresh_paths()
        save()
        tabs.select(panel)

    def browse_tables():
        current = Path(tables.get().strip()).expanduser()
        selected = filedialog.askdirectory(parent=window, title='Choose the cheat tables folder',
                                           initialdir=str(current) if tables.get().strip() and current.is_dir() else None)
        if selected:
            tables.set(selected)

    def run_selection():
        source = None
        if game_picker.current() < 0 or variant_picker.current() < 0:
            return
        game, exe = games[game_picker.current()], variants[variant_picker.current()]
        save()
        try:
            command = launch_command(game, exe, debug_on.get())
            source = tempfile.TemporaryFile()
            log(f'\nGame prefix: {game.compatdata / "pfx"}\nCheat Engine: {exe}\n')
            folder = tables.get().strip()
            child = start_launcher(command, game, exe, debug_on.get(), output=source, report=log,
                                   tables_folder=Path(folder) if folder else None)
        except (OSError, ValueError) as exc:
            if source is not None:
                source.close()
            log(f'Error: {exc}\n')
            status.set('Launch failed. See the log below.')
            return
        launch.state(['disabled'])
        refresh_button.state(['disabled'])
        status.set('Protontricks is running. Launch output appears below.')
        offset = 0

        def poll():
            nonlocal offset
            result = child.poll()
            chunk = os.pread(source.fileno(), 65536, offset)
            offset += len(chunk)
            if chunk:
                log(chunk.decode(errors='replace'))
            if result is None or len(chunk) == 65536:
                window.after(120, poll)
            else:
                source.close()
                log(f'Protontricks exit status: {result}\n')
                for button in (launch, refresh_button):
                    button.state(['!disabled'])
                status.set('Protontricks exited.' if result == 0 else 'Launch failed. See the log below.')
                refresh_paths()

        window.after(120, poll)

    ttk.Label(panel, text='Running Steam Proton game').grid(row=0, column=0, sticky='w')
    game_picker = ttk.Combobox(panel, name='game', state='readonly')
    game_picker.grid(row=1, column=0, sticky='ew')
    refresh_button = ttk.Button(panel, name='refresh', text='Refresh', command=refresh)
    refresh_button.grid(row=1, column=1, padx=(8, 0), sticky='ew')
    ttk.Label(panel, text='Cheat Engine installation').grid(row=2, column=0, pady=(10, 0), sticky='w')
    copy_picker = ttk.Combobox(panel, name='copy', state='readonly')
    copy_picker.grid(row=3, column=0, sticky='ew')
    copy_picker.bind('<<ComboboxSelected>>', lambda _: refresh_variants())
    ttk.Label(panel, text='EXE variant').grid(row=4, column=0, pady=(10, 0), sticky='w')
    variant_picker = ttk.Combobox(panel, name='variant', state='readonly')
    variant_picker.grid(row=5, column=0, sticky='ew')
    launch = ttk.Button(panel, name='launch', text='Launch', command=run_selection)
    launch.grid(row=5, column=1, padx=(8, 0), sticky='ew')
    ttk.Checkbutton(panel, text='Verbose launch diagnostics', variable=debug_on).grid(row=6, column=0, sticky='w')
    ttk.Label(panel, textvariable=status, wraplength=500).grid(row=7, column=0, columnspan=2, pady=(6, 6), sticky='w')
    output = tk.Text(panel, name='log', height=8, wrap='word', state='disabled')
    output.grid(row=8, column=0, columnspan=2, sticky='nsew')
    scroll = ttk.Scrollbar(panel, orient='vertical', command=output.yview)
    scroll.grid(row=8, column=2, sticky='ns')
    output.configure(yscrollcommand=scroll.set)
    ttk.Label(panel, text=REMINDER, wraplength=500).grid(row=9, column=0, columnspan=2, pady=(10, 0), sticky='w')

    ttk.Label(config_panel, text='Cheat Engine Wine/Proton prefixes folder').grid(row=0, column=0, sticky='w')
    entry = ttk.Entry(config_panel, name='prefixes', textvariable=path)
    entry.grid(row=1, column=0, sticky='ew')
    ttk.Button(config_panel, text='Browse…', command=browse).grid(row=1, column=1, padx=(8, 0), sticky='ew')
    ttk.Label(config_panel, text='Cheat tables folder (optional; added to the game prefix’s Favorites)').grid(
        row=2, column=0, pady=(10, 0), sticky='w')
    tables_entry = ttk.Entry(config_panel, name='tables', textvariable=tables)
    tables_entry.grid(row=3, column=0, sticky='ew')
    ttk.Button(config_panel, text='Browse…', command=browse_tables).grid(row=3, column=1, padx=(8, 0), sticky='ew')
    ttk.Checkbutton(config_panel, text='Detect default Bottles, Heroic, and Lutris prefixes (including Flatpak)',
                    variable=detect_defaults).grid(row=4, column=0, columnspan=2, pady=(10, 0), sticky='w')
    ttk.Button(config_panel, name='save', text='Save Paths', command=save_paths).grid(
        row=5, column=0, pady=(14, 0), sticky='w')
    for field in (entry, tables_entry):
        field.bind('<Return>', lambda _: save_paths())
    tabs.bind('<<NotebookTabChanged>>', lambda _: refresh_paths() if tabs.select() == str(panel) else None)
    window.protocol('WM_DELETE_WINDOW', close_window)
    refresh()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, epilog=REMINDER)
    parser.add_argument('bottles_path', type=Path, nargs='?',
                        help='parent of neighboring bottle prefixes, or an existing path inside any one')
    parser.add_argument('--appid', help='select a running Steam game by AppID')
    parser.add_argument('--copy', type=int, metavar='N', help='select the numbered Cheat Engine copy')
    parser.add_argument('--dry-run', action='store_true', help='show selections and command without launching')
    parser.add_argument('--debug', action='store_true', help='show Protontricks and Wine launch diagnostics')
    parser.add_argument('--gui', action='store_true', help='open a graphical game and Cheat Engine picker')
    args = parser.parse_args()
    if args.gui:
        if args.copy is not None or args.dry_run:
            parser.error('--copy and --dry-run are terminal-only options')
        try:
            import tkinter as tk
        except ImportError:
            parser.exit(1, 'GUI requires Python Tk support (install the tk package on Arch/CachyOS).\n')
        try:
            window = tk.Tk()
            build_window(window, args.bottles_path, appid=args.appid, debug=args.debug)
            window.mainloop()
        except tk.TclError as exc:
            parser.exit(1, f'Could not open the GUI: {exc}\n')
        return 0
    if args.bottles_path is None:
        parser.error('supply a Bottles path or use --gui')
    print(REMINDER, file=sys.stderr)
    try:
        root = prefix_root(args.bottles_path)
        engines = copies(root)
        if not engines:
            raise ValueError(f'No Cheat Engine executables found in the neighboring prefixes under {root}')
        games = [g for g in live_games() if args.appid is None or args.appid == g.appid]
        if not games:
            target = f' for AppID {args.appid}' if args.appid else ''
            raise ValueError(f'No running Steam Proton game found{target}. Start the Windows version and try again.')
        game = choose('a running game', games, [game_label(g) for g in games])
        exe = choose('a Cheat Engine copy', engines, [str(p.relative_to(root)) for p in engines], args.copy)
        command = launch_command(game, exe, args.debug)
        print(f'Game prefix: {game.compatdata / "pfx"}\nCheat Engine: {exe}', flush=True)
        if args.dry_run:
            print(f'STEAM_COMPAT_DATA_PATH={shlex.quote(str(game.compatdata))} {shlex.join(command)}')
            return 0
        with start_launcher(command, game, exe, args.debug, report=sys.stderr.write) as child:
            status = child.wait()
        if args.debug or status:
            print(f'Protontricks exit status: {status}', file=sys.stderr)
        return status if status >= 0 else 128 - status
    except (OSError, ValueError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print('\nCancelled.', file=sys.stderr)
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
