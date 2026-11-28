"""Read-only headless CLI checks; never installs, opens profiles or starts nodes."""
from __future__ import annotations

import importlib.util
import os
import re
import sys

MODULES = ('prompt_toolkit', 'wcwidth', 'psutil', 'Crypto', 'bech32', 'mnemonic',
           'nacl', 'cffi', 'pycparser')


def _dependencies():
    missing = []
    for name in MODULES:
        try:
            found = importlib.util.find_spec(name) is not None
        except (ImportError, ValueError):
            found = False
        if not found:
            missing.append(name)
    return missing


def _native():
    try:
        from backend import gg_consensus as core
        if not core.BINARY.is_file():
            return {'id': 'native', 'state': 'MISSING', 'error': 'GG_CONSENSUS_TOOLCHAIN_REQUIRED'}
        core._validate_binary_at(core.TOOLS, core.BINARY)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError) as error:
        code = str(error)
        if not re.fullmatch(r'GG_[A-Z0-9_]{1,90}', code):
            code = 'GG_CLI_NATIVE_CHECK_FAILED'
        return {'id': 'native', 'state': 'INVALID', 'error': code}
    return {'id': 'native', 'state': 'VERIFIED',
            'verification_scope': 'INSTALLED_RECEIPT_SOURCE_AND_BINARY_HASH_NOT_EXECUTION'}


def check():
    """Report native CLI prerequisites without opening a node."""
    python_ready = sys.version_info >= (3, 10)
    missing = _dependencies()
    checks = [
        {'id': 'python', 'state': 'READY' if python_ready else 'UNSUPPORTED',
         'required': '>=3.10'},
        {'id': 'dependencies', 'state': 'READY' if not missing else 'MISSING',
         'missing': missing},
    ]
    if missing:
        checks[-1]['action'] = 'python support/gg-cli/install.py'
    if python_ready and not missing:
        native = _native()
    else:
        native = {'id': 'native', 'state': 'NOT_CHECKED',
                  'action': 'Install the CLI Python prerequisites, then repeat --check.'}
    native_ready = native['state'] == 'VERIFIED'
    if not native_ready and native['state'] != 'NOT_CHECKED':
        native['action'] = 'python support/gg-consensus/install_toolchain.py --native-only'
    checks.append(native)
    termux = bool(sys.platform == 'android' or os.environ.get('TERMUX_VERSION') or
                  '/com.termux/' in os.environ.get('PREFIX', ''))
    platform = 'windows' if os.name == 'nt' else 'termux' if termux else sys.platform
    return {'schema': 'gg.cli.readiness.v1',
            'ready': python_ready and not missing and native_ready,
            'python_ready': python_ready, 'dependencies_ready': not missing,
            'native_ready': native_ready, 'platform': platform,
            'checks': checks,
            'effects': {'network_requested': False, 'node_start': False, 'profiles_opened': False},
            'scope': 'LOCAL_PRIVATE_PROTOCOL_V7_PREREQUISITES',
            'genesis_schema': 'gg.native.genesis.v7', 'certified_rule_version': None,
            'physical_phone_verified': False, 'public_network_ready': False}
