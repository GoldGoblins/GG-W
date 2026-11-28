#!/usr/bin/env python3
"""Launch GG's headless terminal without importing the desktop application."""
from __future__ import annotations
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def _normalize_data_environment():
    """Ignore invalid directory hints before backend path constants are loaded.

    XDG paths must be absolute. Empty or relative values otherwise become the
    caller's directory in application_paths, including protected node profiles.
    This changes only the CLI child's environment, never Desktop path rules.
    """
    names = ['XDG_DATA_HOME', 'XDG_STATE_HOME', 'XDG_CACHE_HOME']
    if os.name == 'nt':
        names.extend(('LOCALAPPDATA', 'GG_DATA_HOME', 'GG_USER_HOME'))
    for name in names:
        value = os.environ.get(name)
        if value is not None and not Path(value).is_absolute():
            os.environ.pop(name, None)


def terminal_home():
    if os.name == 'nt':
        fallback = Path.home()/'AppData/Local'
        base = Path(os.environ.get('LOCALAPPDATA') or fallback).expanduser()
        return (base if base.is_absolute() else fallback)/'GoldGoblins/gg-terminal'
    fallback = Path.home()/'.local/share'
    base = Path(os.environ.get('XDG_DATA_HOME') or fallback).expanduser()
    return (base if base.is_absolute() else fallback)/'goldgoblins/gg-terminal'


def main():
    if sys.version_info < (3, 10):
        print('GG CLI requires Python 3.10 or newer.', file=sys.stderr); return 2
    _normalize_data_environment()
    if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
    from backend.platform_support import configure_stdio
    configure_stdio()
    home = terminal_home()
    # A terminal started inside the desktop must still use its own state.
    os.environ['GG_DESKTOP_STATE_ROOT'] = str(Path(os.environ.get('GG_TERMINAL_STATE_ROOT') or home/'state').expanduser().absolute())
    os.environ['GG_DESKTOP_DATA_ROOT'] = str(Path(os.environ.get('GG_TERMINAL_DATA_ROOT') or home/'data').expanduser().absolute())
    carrier_args = sys.argv[sys.argv.index('--carrier')+1:] if '--carrier' in sys.argv else None
    carrier_inventory = carrier_args is not None and (not carrier_args or carrier_args[0] in ('discover', '--help', '-h'))
    required = () if carrier_inventory else ('prompt_toolkit', 'wcwidth', 'psutil', 'Crypto', 'bech32', 'mnemonic', 'nacl')
    if any(importlib.util.find_spec(name) is None for name in required):
        candidates = ([ROOT/'.venv-windows/Scripts/python.exe'] if os.name == 'nt' else [])
        candidates.append(ROOT/'.venv'/('Scripts/python.exe' if os.name == 'nt' else 'bin/python'))
        candidates.append(home/'venv'/('Scripts/python.exe' if os.name == 'nt' else 'bin/python'))
        for candidate in candidates:
            if candidate.is_file() and candidate.resolve() != Path(sys.executable).resolve():
                probe = 'import importlib.util,sys;sys.exit(any(importlib.util.find_spec(n) is None for n in '+repr(required)+'))'
                try:
                    checked = subprocess.run([str(candidate), '-B', '-c', probe], capture_output=True, timeout=15)
                except (OSError, subprocess.TimeoutExpired):
                    continue
                if checked.returncode == 0:
                    return subprocess.call([str(candidate), '-B', str(Path(__file__).resolve()), *sys.argv[1:]])
        if '--check' not in sys.argv[1:]:
            print('Install the small terminal environment first: python support/gg-cli/bootstrap.py', file=sys.stderr)
            return 2
    from backend.terminal_cli import main as terminal_main
    return terminal_main()


if __name__ == '__main__': raise SystemExit(main())
