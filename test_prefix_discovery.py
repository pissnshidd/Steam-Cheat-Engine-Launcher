import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


LAUNCHER = runpy.run_path(str(Path(__file__).with_name('steam-cheat-engine.py')))


class DefaultPrefixDiscoveryTest(unittest.TestCase):
    def test_detects_managed_and_standard_umu_prefixes(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            data = home / 'custom-data'

            def install(prefix, name):
                exe = prefix / 'drive_c/Program Files/Cheat Engine' / name
                exe.parent.mkdir(parents=True)
                exe.touch()
                return exe

            expected = {
                install(data / 'bottles/umu/prefixes/native-id', 'cheatengine-native.exe'),
                install(home / '.var/app/com.usebottles.bottles/data/bottles/umu/prefixes/flatpak-id/pfx',
                        'cheatengine-flatpak.exe'),
                install(home / 'Games/umu/umu-default', 'cheatengine-umu.exe'),
                install(data / 'bottles/bottles/traditional', 'cheatengine.exe'),
            }
            install(home / 'Games/umu/nested/extra/deeper', 'cheatengine-unrelated.exe')
            with patch.dict(os.environ, HOME=str(home), XDG_DATA_HOME=str(data)):
                self.assertEqual(set(LAUNCHER['default_copies']()), expected)


if __name__ == '__main__':
    unittest.main()
