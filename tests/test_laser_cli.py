"""The shell Laser exposes only local source and Knowledge lookup results."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

from backend import knowledge_atlas, knowledge_scenes
from backend.platform_support import workspace_root
from backend.test_artifact_budget import ArtifactBudget


PROJECT = Path(__file__).resolve().parents[1]


class LaserCliTests(unittest.TestCase):
    def setUp(self):
        self.scratch = self.enterContext(ArtifactBudget(Path(tempfile.gettempdir()).resolve()))
        self.atlas = self.scratch.path / "atlas"

    def command(self, *args):
        completed = subprocess.run(
            [sys.executable, "-B", str(PROJECT / "gg-laser"), "--root", str(self.atlas), *args],
            cwd=self.scratch.path, capture_output=True, text=True, encoding="utf-8", timeout=15,
            env={**os.environ, "GG_DESKTOP_STATE_ROOT": str(self.scratch.path / "desktop-state")},
        )
        self.assertEqual(completed.stderr, "")
        return completed.returncode, json.loads(completed.stdout)

    def test_lookup_resolves_alias_and_exposes_only_knowledge_metadata(self):
        document = self.scratch.path / "Cellanteckningar.txt"
        document.write_text("En mitokondrie förekommer i cellen.", encoding="utf-8")
        imported = knowledge_atlas.import_paths([document], root=self.atlas)["results"][0]
        self.assertEqual(imported["status"], "IMPORTED")
        cited = self.scratch.path / "Studiekälla.txt"
        quote = "Organellen producerar energi."
        cited.write_text(quote, encoding="utf-8")
        source = knowledge_atlas.import_paths([cited], root=self.atlas)["results"][0]
        self.assertEqual(source["status"], "IMPORTED")
        image = self.scratch.path / "scen.png"
        Image.new("RGB", (64, 64), "#26313a").save(image)
        scene = {
            "schema": knowledge_scenes.SCHEMA, "title": "Citerad vy", "image_path": str(image),
            "hotspots": [{"id": "part", "label": "Mitokondrie", "x": .5, "y": .5, "summary": quote,
                          "citations": [{"source_id": source["source_id"], "page": 1, "quote": quote}]}],
        }
        self.assertEqual(knowledge_scenes.publish(scene, root=self.atlas)["status"], "SCENE_PUBLISHED")

        code, result = self.command("lookup", "Mitokondrien")
        self.assertEqual(code, 0, result)
        self.assertEqual(result["domain"], "KNOWLEDGE")
        node = result["object"]
        self.assertEqual(set(node),
                         {"label", "summary", "kind", "occurrences", "relations", "sources", "mentions", "reference"})
        self.assertEqual(node["label"], "Mitokondrie")
        self.assertEqual({row["title"] for row in node["occurrences"]},
                         {"Cellens inre värld", "Mitokondrie i närbild", "Citerad vy"})
        self.assertEqual(node["sources"], [{"title": "Studiekälla", "page": 1, "stale": False}])
        self.assertEqual(node["mentions"], [{"title": "Cellanteckningar", "page": 1}])
        self.assertNotIn(imported["source_id"], json.dumps(result))
        self.assertNotIn(source["source_id"], json.dumps(result))

    def test_ambiguous_alias_is_not_routed_to_source_search(self):
        image = self.scratch.path / "fixture.png"
        Image.new("RGB", (64, 64), "#26313a").save(image)
        for key, kind in (("fixture:hinge-type", "TYPE"), ("fixture:hinge-one", "INSTANCE")):
            scene = {
                "schema": knowledge_scenes.SCHEMA, "title": kind, "image_path": str(image), "illustrative": True,
                "hotspots": [{"id": "part", "label": "Gångjärn", "x": .5, "y": .5, "summary": "Ett gångjärn.",
                              "object": {"key": key, "kind": kind, "label": "Gångjärn"}}],
            }
            self.assertEqual(knowledge_scenes.publish(scene, root=self.atlas)["status"], "SCENE_PUBLISHED")

        code, result = self.command("lookup", "Gångjärn")
        self.assertEqual(code, 1, result)
        self.assertEqual(result["reason"], "OBJECT_ALIAS_AMBIGUOUS")
        self.assertEqual(result["domain"], "KNOWLEDGE")
        self.assertCountEqual([item["kind"] for item in result["suggestions"]], ["TYPE", "INSTANCE"])

    def test_object_miss_can_suggest_existing_object(self):
        code, result = self.command("object", "Mitok")
        self.assertEqual(code, 1, result)
        self.assertEqual(result["reason"], "OBJECT_NOT_FOUND")
        self.assertEqual(result["suggestions"], [{"kind": "TYPE", "label": "Mitokondrie"}])
        self.assertFalse(self.atlas.exists())

    def test_source_lookup_returns_existing_relative_paths_from_other_directory(self):
        manifest = json.loads((PROJECT / "SOURCE-MANIFEST.json").read_text(encoding="utf-8"))
        prefix = manifest["files"]["backend/compiled_focus.py"][:16]
        code, result = self.command("source", f"laser merkle neighborhood compiled focus knowledge {prefix}")
        self.assertEqual(code, 0, result)
        self.assertEqual(set(result), {"status", "domain", "origin", "sources"})
        self.assertEqual(result["domain"], "SOURCE")
        self.assertEqual(result["origin"], "QUERY")
        workspace = workspace_root()
        self.assertIn((PROJECT / "backend/compiled_focus.py").relative_to(workspace).as_posix(), result["sources"])
        self.assertTrue(all(not Path(path).is_absolute() and (workspace / path).is_file()
                            for path in result["sources"]))
        self.assertFalse(self.atlas.exists())


if __name__ == "__main__":
    unittest.main()
