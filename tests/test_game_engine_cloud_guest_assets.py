"""Registered read-only guest assets; no guest-selected host path or network."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from backend.game_engine_guest_assets import load_doom_assets
from backend.game_engine_cloud_store import CloudStore
from backend.test_artifact_budget import ArtifactBudget


class GuestAssetsTests(unittest.TestCase):
    def fixture(self, root):
        guest, assets = root/'guest', root/'assets'
        guest.mkdir(); assets.mkdir()
        image, asset = b'\x13\x00\x00\x00', b'IWAD'+b'\0'*12
        manifest = dict(schema='gg.geometric-guest.image.v1', imageFile='doom.bin', assetName='doom1.wad',
            entry=4096, loadAddress=4096, ramBytes=16*1024**2, clockHz=1000000, isa='RV32IM',
            abi='gg.geometric-guest.ecall.v1', imageBytes=len(image), sha256=hashlib.sha256(image).hexdigest(),
            assetBytes=len(asset), assetSha256=hashlib.sha256(asset).hexdigest())
        (guest/'doom.bin').write_bytes(image); (assets/'doom1.wad').write_bytes(asset)
        (guest/'doom.json').write_text(json.dumps(manifest),encoding='utf-8')
        return guest, assets, manifest

    def test_registered_inputs_are_verified_and_read_only(self):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            guest, assets, _ = self.fixture(scratch.path)
            before = {p.name:p.read_bytes() for p in [guest/'doom.bin',guest/'doom.json',assets/'doom1.wad']}
            result = load_doom_assets(guest,assets)
            self.assertEqual(result['status'],'PASS')
            self.assertEqual(result['image'],'EwAAAA==')
            self.assertEqual(before,{p.name:p.read_bytes() for p in [guest/'doom.bin',guest/'doom.json',assets/'doom1.wad']})
            scratch.check_budget()
        self.assertFalse(scratch.path.exists())

    def test_tampering_and_path_selected_by_manifest_reject(self):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            guest, assets, manifest = self.fixture(scratch.path)
            (guest/'doom.bin').write_bytes(b'changed')
            self.assertEqual(load_doom_assets(guest,assets)['status'],'ERROR')
            manifest['imageFile']='../../other.bin'
            (guest/'doom.json').write_text(json.dumps(manifest),encoding='utf-8')
            self.assertEqual(load_doom_assets(guest,assets)['status'],'ERROR')
            scratch.check_budget()

    def test_missing_asset_is_explicit_and_never_installed_on_read(self):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            guest, assets, _ = self.fixture(scratch.path)
            (assets/'doom1.wad').unlink()
            self.assertEqual(load_doom_assets(guest,assets)['error'],'GUEST_DOOM_ASSET_MISSING')
            self.assertFalse((assets/'doom1.wad').exists())
            scratch.check_budget()

    def test_cloud_action_rejects_all_guest_selected_paths(self):
        with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
            result=CloudStore(scratch.path/'clouds').request('guest-doom-load','../private')
            self.assertEqual(result['status'],'ERROR')
            self.assertFalse((scratch.path/'clouds').exists())
            scratch.check_budget()
