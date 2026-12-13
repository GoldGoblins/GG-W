"""Read only the two registered Doom inputs; guests never receive a host path."""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import stat

from backend.application_paths import PROJECT_ROOT, STATE_ROOT
from backend.platform_files import secure_open


def _read(path: Path, limit: int) -> bytes:
    if path.is_symlink():
        raise ValueError('GUEST_ASSET_LINK_INVALID')
    fd = secure_open(path, os.O_RDONLY)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            raise ValueError('GUEST_ASSET_SIZE_INVALID')
        value = stream.read(limit + 1)
    if not 0 < len(value) <= limit:
        raise ValueError('GUEST_ASSET_SIZE_INVALID')
    return value


def load_doom_assets(guest_dir=None, asset_dir=None):
    try:
        guest_dir = Path(guest_dir) if guest_dir is not None else PROJECT_ROOT / 'qml/components/engine/guest'
        asset_dir = Path(asset_dir) if asset_dir is not None else STATE_ROOT / 'geometric-guest-assets'
        manifest = json.loads(_read(guest_dir / 'doom.json', 8192).decode('utf-8'))
        if (type(manifest) is not dict or manifest.get('schema') != 'gg.geometric-guest.image.v1'
                or manifest.get('imageFile') != 'doom.bin' or manifest.get('assetName') != 'doom1.wad'
                or manifest.get('entry') != 4096 or manifest.get('loadAddress') != 4096
                or manifest.get('ramBytes') != 16 * 1024**2 or manifest.get('isa') != 'RV32IM'
                or manifest.get('abi') != 'gg.geometric-guest.ecall.v1'
                or type(manifest.get('clockHz')) is not int or not 1000 <= manifest['clockHz'] <= 10**9):
            raise ValueError('GUEST_IMAGE_MANIFEST_INVALID')
        image = _read(guest_dir / 'doom.bin', 2 * 1024**2)
        asset = _read(asset_dir / 'doom1.wad', 32 * 1024**2)
        for value, size, digest in ((image, manifest.get('imageBytes'), manifest.get('sha256')),
                                    (asset, manifest.get('assetBytes'), manifest.get('assetSha256'))):
            if type(size) is not int or len(value) != size or hashlib.sha256(value).hexdigest() != digest:
                raise ValueError('GUEST_ASSET_INTEGRITY_INVALID')
        if len(asset) < 12 or asset[:4] != b'IWAD':
            raise ValueError('GUEST_WAD_INVALID')
        kernel = None
        if 'kernelBytes' in manifest or 'kernelSha256' in manifest:
            if manifest.get('kernelFile') != 'geometry_cpu.wasm':
                raise ValueError('GUEST_KERNEL_MANIFEST_INVALID')
            kernel = _read(guest_dir / 'geometry_cpu.wasm', 1024**2)
            if (not kernel.startswith(b'\0asm\x01\0\0\0') or type(manifest.get('kernelBytes')) is not int
                    or len(kernel) != manifest['kernelBytes'] or hashlib.sha256(kernel).hexdigest() != manifest.get('kernelSha256')):
                raise ValueError('GUEST_KERNEL_INTEGRITY_INVALID')
        return {'status': 'PASS', 'manifest': manifest,
                'image': base64.b64encode(image).decode('ascii'),
                'asset': base64.b64encode(asset).decode('ascii'),
                **({'kernel': base64.b64encode(kernel).decode('ascii')} if kernel is not None else {})}
    except FileNotFoundError:
        return {'status': 'ERROR', 'error': 'GUEST_DOOM_ASSET_MISSING'}
    except (OSError, ValueError, UnicodeError, RecursionError):
        return {'status': 'ERROR', 'error': 'GUEST_DOOM_ASSET_INVALID'}
