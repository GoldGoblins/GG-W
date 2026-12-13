"""Compact recipes retain original identities across durable full/compact IO."""
from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from backend import game_engine_cloud_store as module
from backend.game_engine_cloud_store import CloudStore, expand_archive, validate_bundle
from backend.test_artifact_budget import ArtifactBudget
from tests.test_game_engine_cloud_store import digest, encoded, fixture

PROJECT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


def archive(full):
    nodes = {full["root"]: copy.deepcopy(full["nodes"][full["root"]])}
    for address, record in full["nodes"].items():
        if address == full["root"]:
            continue
        n, b = record["points"], record["phaseBits"]
        phases = struct.unpack("<" + "H" * n, bytes.fromhex(record["phaseSymbols"]))
        rates = bytes.fromhex(record["rateSymbols"])
        # An independent whole-integer packing oracle, rather than a copy of
        # the production byte-at-a-time expansion loop.
        integer = sum((p + (r << b)) << ((b + 2) * i) for i, (p, r) in enumerate(zip(phases, rates)))
        packed = integer.to_bytes((n * (b + 2) + 7) // 8, "little").hex()
        nodes[address] = {"schema": "gg.relation-cloud.recipe.v1", "points": n, "phaseBits": b,
            "symbols": packed, "geometry": {"schema": "gg.relation-cloud.geometry.f32.v1",
                "radii": record["radii"], "heights": record["heights"]}}
    return {"schema": "gg.relation-cloud.archive.v1", "root": full["root"], "nodes": nodes}


def padded_fixture():
    full = fixture()
    address = next(k for k in full["nodes"] if k != full["root"])
    content = full["nodes"].pop(address)
    n, b = 9, 5
    symbols, rates = list(range(n)), [i % 4 for i in range(n)]
    content.update(points=n, phaseBits=b, phases=encoded("f", [s * 2 * math.pi / 2**b for s in symbols]),
        rates=encoded("f", [(-1.5, -.5, .5, 1.5)[r] for r in rates]),
        radii=encoded("f", [.75] * n), heights=encoded("f", [.1] * n),
        phaseSymbols=encoded("H", symbols), rateSymbols=encoded("B", rates))
    new_address = digest(content)
    manifest = full["nodes"].pop(full["root"])
    manifest.update(pointsPerCloud=n, phaseBits=b)
    manifest["instances"][0]["content"] = new_address
    full["root"] = digest(manifest)
    full["nodes"] = {new_address: content, full["root"]: manifest}
    return full


class RelationCloudArchiveStoreTests(unittest.TestCase):
    def setUp(self):
        self.budget = ArtifactBudget(Path(tempfile.gettempdir()).resolve())
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.root = self.budget.path / "relation-clouds"
        self.store = CloudStore(self.root)

    def tearDown(self):
        self.budget.check_budget()

    def test_literal_packed_symbols_reconstruct_original_full_nodes_and_keep_compact_wire(self):
        full = fixture()
        compact = archive(full)
        leaf = next(v for k, v in compact["nodes"].items() if k != compact["root"])
        self.assertEqual(leaf["symbols"], "004182c3044586c7")
        self.assertEqual(expand_archive(compact), full)
        raw = json.dumps(compact, separators=(",", ":"))
        self.assertEqual(validate_bundle(raw)[0], compact)
        saved = self.store.request("save", raw)
        self.assertEqual(saved["status"], "PASS", saved)
        path = self.root / (full["root"] + ".json")
        self.assertEqual(path.read_bytes(), raw.encode())
        loaded = CloudStore(self.root).request("load", full["root"])
        self.assertEqual(loaded["bundle"], compact)
        self.assertEqual(expand_archive(loaded["bundle"]), full)

    @unittest.skipUnless(NODE, "Installed Node required for actual motion/archive interoperability")
    def test_actual_js_volume_motion_archive_roundtrips_through_python_store(self):
        script = """
import {readFileSync} from 'node:fs';
import {webcrypto} from 'node:crypto';
globalThis.crypto ||= webcrypto;
const root=process.argv[1],url=s=>'data:text/javascript;base64,'+Buffer.from(s).toString('base64');
const mathURL=url(readFileSync(root+'/RelationCloudMath.js','utf8'));
const merkleURL=url(readFileSync(root+'/RelationCloudMerkle.js','utf8')
 .replaceAll("'./RelationCloudMath.js'",JSON.stringify(mathURL)));
const archiveURL=url(readFileSync(root+'/RelationCloudArchive.js','utf8')
 .replaceAll("'./RelationCloudMath.js'",JSON.stringify(mathURL))
 .replaceAll("'./RelationCloudMerkle.js'",JSON.stringify(merkleURL)));
const C=await import(mathURL),M=await import(merkleURL),A=await import(archiveURL);
const m=C.createModel({clouds:9,pointsPerCloud:32,phaseBits:12,seed:193,
 layout:'central',distribution:'volume'});
m.motion.spin[0]=-.37;m.motion.orbit[2]=.19;
const full=await M.packModel(m),compact=await A.compactBundle(full);
console.log(JSON.stringify({full,compact}));
"""
        result = subprocess.run([NODE, '--input-type=module', '-e', script,
                                 str(PROJECT/'qml/components/engine')],
                                cwd=PROJECT, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-3000:])
        values = json.loads(result.stdout)
        full, compact = values['full'], values['compact']
        self.assertEqual(full['nodes'][full['root']]['schema'], 'gg.relation-cloud.manifest.v2')
        self.assertEqual(validate_bundle(json.dumps(full))[0], full)
        self.assertEqual(validate_bundle(json.dumps(compact))[0], compact)
        expanded = expand_archive(compact)
        self.assertEqual(expanded['nodes'], full['nodes'])
        raw = json.dumps(compact, separators=(',', ':'))
        self.assertEqual(self.store.request('save', raw)['status'], 'PASS')
        loaded = CloudStore(self.root).request('load', compact['root'])
        self.assertEqual(loaded['bundle'], compact)
        self.assertEqual(expand_archive(loaded['bundle'])['nodes'], full['nodes'])
        self.assertEqual((self.root/(compact['root']+'.json')).read_bytes(), raw.encode())
        # A rehashed manifest cannot make an invalid central orbit acceptable
        # through the compact path either.
        bad = copy.deepcopy(compact)
        manifest = bad['nodes'].pop(bad['root'])
        motion = manifest['motion']
        rates = [0.0] * (manifest['clouds']*3)
        rates[motion['centerCloud']*3] = .2
        motion['orbit'] = encoded('f', rates)
        bad['root'] = digest(manifest)
        bad['nodes'][bad['root']] = manifest
        self.assertEqual(self.store.request('save', json.dumps(bad))['error'], 'CENTRAL_ORBIT_INVALID')

    def test_explicit_smaller_archive_migrates_existing_root_at_full_quota(self):
        full = fixture()
        raw_full = json.dumps(full, indent=2)
        raw_compact = json.dumps(archive(full), separators=(",", ":"))
        self.assertLess(len(raw_compact), len(raw_full))
        self.assertEqual(self.store.request("save", raw_full)["status"], "PASS")
        original_wire = (self.root / (full["root"] + ".json")).read_bytes()
        self.assertEqual(original_wire, raw_full.encode())
        with patch.object(module, "MAX_ENTRIES", 1), patch.object(module, "STORE_LIMIT", len(raw_full.encode())):
            compacted = self.store.request("save", raw_compact)
        self.assertEqual(compacted["status"], "PASS", compacted)
        self.assertTrue(compacted["compacted"])
        self.assertTrue(compacted["deduplicated"])
        self.assertEqual(compacted["previousBytes"], len(raw_full))
        self.assertEqual(compacted["savedBytes"], len(raw_full)-len(raw_compact))
        self.assertEqual(compacted["bytes"], len(raw_compact))
        loaded = CloudStore(self.root).request("load", full["root"])
        self.assertEqual(loaded["bundle"]["schema"], "gg.relation-cloud.archive.v1")
        listed = self.store.request("list")
        self.assertEqual(len(listed["entries"]), 1)
        self.assertEqual(listed["storageBytes"], len(raw_compact))
        larger = self.store.request("save", raw_full)
        self.assertTrue(larger["deduplicated"])
        self.assertEqual(larger["bytes"], len(raw_compact))
        self.assertEqual(self.store.request("load", full["root"])["bundle"], archive(full))

    def test_failed_migration_retains_original_legacy_bytes(self):
        full = fixture()
        raw = json.dumps(full, indent=2)
        self.store.request("save", raw)
        with patch.object(module, "atomic_replace", side_effect=OSError("owned test")):
            saved = self.store.request("save", json.dumps(archive(full), separators=(",", ":")))
        self.assertEqual(saved["status"], "ERROR")
        self.assertEqual((self.root / (full["root"] + ".json")).read_bytes(), raw.encode())
        self.assertEqual(list(self.root.glob(".cloud-save-*.tmp")), [])
        self.assertEqual(CloudStore(self.root).request("load", full["root"])["bundle"], full)

    def test_nonzero_unused_bits_missing_nodes_and_changed_recipes_are_rejected(self):
        full = padded_fixture()
        compact = archive(full)
        self.assertEqual(expand_archive(compact), full)
        address = next(k for k in compact["nodes"] if k != compact["root"])
        damaged = []
        padding = copy.deepcopy(compact)
        wire = bytearray.fromhex(padding["nodes"][address]["symbols"])
        self.assertEqual(wire[-1] >> 7, 0)
        wire[-1] |= 0x80
        padding["nodes"][address]["symbols"] = wire.hex()
        self.assertEqual(self.store.request("save", json.dumps(padding))["error"], "SYMBOL_PADDING_INVALID")
        changed = copy.deepcopy(compact)
        changed["nodes"][address]["symbols"] = "00" * len(wire)
        damaged.append(changed)
        missing = copy.deepcopy(compact)
        del missing["nodes"][address]
        damaged.append(missing)
        extra = copy.deepcopy(compact)
        extra["nodes"]["a" * 64] = copy.deepcopy(compact["nodes"][address])
        damaged.append(extra)
        stats = copy.deepcopy(compact)
        stats["stats"] = {"ignored": True}
        damaged.append(stats)
        bad_geometry = copy.deepcopy(compact)
        bad_geometry["nodes"][address]["geometry"] = {"schema": "gg.relation-cloud.shell.v1"}
        damaged.append(bad_geometry)  # Different geometry cannot keep the old address.
        for value in damaged:
            with self.subTest(root=value["root"][:6]):
                self.assertEqual(self.store.request("save", json.dumps(value))["status"], "ERROR")
        self.assertFalse(self.root.exists())

    def test_input_and_expansion_budgets_are_both_checked(self):
        full = fixture()
        compact = archive(full)
        raw = json.dumps(compact, separators=(",", ":"))
        expanded_size = len(json.dumps(full, sort_keys=True, separators=(",", ":")).encode())
        self.assertLess(len(raw), expanded_size)
        with patch.object(module, "BUNDLE_LIMIT", len(raw)):
            rejected = self.store.request("save", raw)
            self.assertEqual(rejected["error"], "EXPANDED_BUNDLE_SIZE_INVALID", rejected)
        with patch.object(module, "BUNDLE_LIMIT", len(raw)-1):
            rejected = self.store.request("save", raw)
            self.assertEqual(rejected["error"], "BUNDLE_SIZE_INVALID")
        self.assertFalse(self.root.exists())

    def test_literal_legacy_negative_zero_content_is_retained_without_normalization(self):
        full = fixture()
        content_key = next(k for k in full["nodes"] if k != full["root"])
        content = full["nodes"].pop(content_key)
        content["phases"] = "00000080" + content["phases"][8:]
        address = digest(content)
        manifest = full["nodes"].pop(full["root"])
        manifest["instances"][0]["content"] = address
        full["root"] = digest(manifest)
        full["nodes"] = {address: content, full["root"]: manifest}
        compact = {"schema": "gg.relation-cloud.archive.v1", "root": full["root"],
                   "nodes": copy.deepcopy(full["nodes"])}
        self.assertEqual(expand_archive(compact), full)
        self.assertEqual(self.store.request("save", json.dumps(compact))["status"], "PASS")
        loaded = CloudStore(self.root).request("load", full["root"])
        self.assertEqual(loaded["bundle"], compact)
        self.assertEqual(expand_archive(loaded["bundle"])["nodes"][address]["phases"][:8], "00000080")

    @unittest.skipUnless(NODE, "Installed Node required for actual JS compact archive interoperability")
    def test_shell_recipe_float32_geometry_matches_js_across_supported_grid_sizes(self):
        sizes = [8, 9, 23, 31, 32, 63, 64, 127, 128, 255, 256, 511, 512, 1023, 1024, 2047, 2048]
        script = """
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
const source=readFileSync(process.argv[1],'utf8');
const C=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const sizes=JSON.parse(process.argv[2]),output={};
for(const pointsPerCloud of sizes){
 const model=C.createModel({clouds:1,pointsPerCloud,phaseBits:6,seed:123});
 const bytes=new Uint8Array(pointsPerCloud*8),view=new DataView(bytes.buffer);
 for(let i=0;i<pointsPerCloud;i++){
  view.setFloat32(i*4,model.radii[i],true);
  view.setFloat32(pointsPerCloud*4+i*4,model.heights[i],true);
 }
 output[pointsPerCloud]=createHash('sha256').update(bytes).digest('hex');
}
console.log(JSON.stringify(output));
"""
        result = subprocess.run([NODE, "--input-type=module", "-e", script,
                                 str(PROJECT / "qml/components/engine/RelationCloudMath.js"), json.dumps(sizes)],
                                cwd=PROJECT, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        expected = json.loads(result.stdout)
        for points in sizes:
            recipe = {"schema": "gg.relation-cloud.recipe.v1", "points": points, "phaseBits": 6,
                      "symbols": "00" * points, "geometry": {"schema": "gg.relation-cloud.shell.v1"}}
            expanded = module._expand_recipe(recipe)
            actual = hashlib.sha256(bytes.fromhex(expanded["radii"] + expanded["heights"])).hexdigest()
            self.assertEqual(actual, expected[str(points)], points)

    @unittest.skipUnless(NODE, "Installed Node required for actual JS compact archive interoperability")
    def test_actual_js_shell_and_custom_archives_roundtrip_through_fresh_store(self):
        def run_js(body, data=None):
            source = """
import {readFileSync} from 'node:fs';
import {webcrypto} from 'node:crypto';
globalThis.crypto ||= webcrypto;
const directory=process.argv[1];
const url=s=>'data:text/javascript;base64,'+Buffer.from(s).toString('base64');
const mathURL=url(readFileSync(directory+'/RelationCloudMath.js','utf8'));
const C=await import(mathURL);
const merkleURL=url(readFileSync(directory+'/RelationCloudMerkle.js','utf8').replace("'./RelationCloudMath.js'",JSON.stringify(mathURL)));
const M=await import(merkleURL);
const archiveURL=url(readFileSync(directory+'/RelationCloudArchive.js','utf8')
 .replace("'./RelationCloudMath.js'",JSON.stringify(mathURL))
 .replace("'./RelationCloudMerkle.js'",JSON.stringify(merkleURL)));
const A=await import(archiveURL);
const input=JSON.parse(readFileSync(0,'utf8')||'null');
""" + body
            result = subprocess.run([NODE, "--input-type=module", "-e", source,
                                     str(PROJECT / "qml/components/engine")],
                                    input=json.dumps(data), cwd=PROJECT, capture_output=True,
                                    text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr[-2500:])
            return json.loads(result.stdout)
        for custom, negative_zero in ((False, False), (True, False), (False, True)):
            data = run_js("""
const model=C.createModel({clouds:2,pointsPerCloud:256,phaseBits:6,seed:123});
if(input.custom){model.radii[7]=Math.fround(.731234);model.heights[9]=Math.fround(-.41234);}
if(input.negativeZero){C.editSymbol(model,0,0,0);model.phases[0]=-0;}
const full=await M.packModel(model), archive=await A.compactBundle(full);
console.log(JSON.stringify({full,archive}));
""", {"custom": custom, "negativeZero": negative_zero})
            full, compact = data["full"], data["archive"]
            if negative_zero:
                self.assertTrue(any(record["schema"] == "gg.relation-cloud.content.v1"
                                    for record in compact["nodes"].values()))
            for record in compact["nodes"].values():
                if record["schema"] == "gg.relation-cloud.recipe.v1":
                    # The first cloud is customized only in the second fixture.
                    if not custom:
                        self.assertEqual(record["geometry"]["schema"], "gg.relation-cloud.shell.v1")
            self.assertEqual(self.store.request("save", json.dumps(full))["status"], "PASS")
            saved = self.store.request("save", json.dumps(compact))
            self.assertEqual(saved["status"], "PASS", saved)
            self.assertTrue(saved["compacted"])
            self.assertLess(saved["bytes"], saved["previousBytes"])
            loaded = CloudStore(self.root).request("load", full["root"])
            self.assertEqual(loaded["bundle"], compact)
            expanded = expand_archive(loaded["bundle"])
            self.assertEqual(expanded["nodes"], full["nodes"])
            check = run_js("""
const expanded=await A.expandArchive(input), restored=await M.restoreModel(expanded);
console.log(JSON.stringify({root:expanded.root,points:restored.count,errors:C.measureReadback(restored,{time:23}).bitErrors,
 negativeZero:Object.is(restored.phases[0],-0)}));
""", loaded["bundle"])
            self.assertEqual(check, {"root": full["root"], "points": 512, "errors": 0,
                                     "negativeZero": negative_zero})


if __name__ == "__main__":
    unittest.main()
