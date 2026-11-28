import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from backend import knowledge_atlas as atlas, knowledge_objects as objects, knowledge_scenes as scenes
from backend.test_artifact_budget import ArtifactBudget


class KnowledgeObjectTests(unittest.TestCase):
    def setUp(self):
        self.budget = self.enterContext(ArtifactBudget(Path(tempfile.gettempdir()).resolve()))
        self.root = self.budget.path / "atlas"
        self.image = self.budget.path / "house.png"
        Image.new("RGB", (64, 64), "#26313a").save(self.image)

    def import_citation(self, name, quote):
        path = self.budget.path / (name + ".txt")
        path.write_text(quote, encoding="utf-8")
        source = atlas.import_paths([path], root=self.root)["results"][0]
        self.assertEqual(source["status"], "IMPORTED")
        return {"source_id": source["source_id"], "page": 1, "quote": quote}

    def scene(self, title, summary, citation, *, key="construction:hinge", label="Gångjärn", kind="TYPE"):
        part = {"id": "part", "label": label, "x": .25, "y": .5, "summary": summary,
                "citations": [citation] if citation else []}
        if key is not None:
            part["object"] = {"key": key, "kind": kind, "label": label, "aliases": []}
        return {"schema": scenes.SCHEMA, "title": title, "image_path": str(self.image),
                "illustrative": citation is None, "hotspots": [part]}

    def publish(self, payload):
        result = scenes.publish(payload, root=self.root)
        self.assertEqual(result["status"], "SCENE_PUBLISHED", result.get("reason"))
        return result["scene_id"]

    def detail(self, key):
        result = objects.detail(key, root=self.root)
        self.assertEqual(result["status"], "OBJECT_READY", result.get("reason"))
        return result["object"]

    def test_builtin_links_two_scenes_through_the_same_type(self):
        node = self.detail("Mitokondrien")
        self.assertEqual(node["key"], "biology:mitochondrion")
        self.assertEqual(node["reference"]["chapter"], "4.3")
        self.assertEqual({(part["scene_id"], part["part_id"]) for part in node["occurrences"]},
                         {("builtin-cell", "mitochondrion"), ("builtin-mitochondrion", "mitochondrion")})
        self.assertIn("biology:cell", {relation["key"] for relation in node["relations"]})
        with patch.object(objects, "_assemble", side_effect=AssertionError("exact focus cache missed")):
            self.assertEqual(self.detail(node["key"]), node)

    def test_repeated_claims_attach_independent_citations_and_distinct_occurrences(self):
        first = self.import_citation("dorr", "Ett gångjärn låter dörren svänga.")
        second = self.import_citation("skap", "Skåpet har ett gångjärn så att luckan kan röra sig.")
        statement = "Ett gångjärn låter en lucka svänga."
        payload = self.scene("Dörr", statement, first)
        door = self.publish(payload)
        self.assertEqual(self.publish(payload), door)
        cabinet = self.publish(self.scene("Skåp", statement, second))
        self.publish(self.scene("Ytterdörr", "Gångjärn monteras längs en kant.", first))
        node = self.detail("construction:hinge")
        self.assertEqual(len(scenes.list_scenes(root=self.root)), 3)
        self.assertEqual(len(node["claims"]), 2)
        claim = next(claim for claim in node["claims"] if claim["text"] == statement)
        self.assertEqual({citation["source_id"] for citation in claim["citations"]},
                         {first["source_id"], second["source_id"]})
        self.assertTrue({door, cabinet} <= {row["scene_id"] for row in node["occurrences"]})
        saved = scenes.read(cabinet, root=self.root)["scene"]["hotspots"][0]
        self.assertEqual(saved["object_key"], "construction:hinge")

    def test_homonyms_keep_distinct_keys_and_an_existing_kind_cannot_change(self):
        self.publish(self.scene("Dörr", "En illustration.", None))
        self.publish(self.scene("Konstverk", "En illustration.", None, key="museum:hinge", kind="INSTANCE"))
        self.assertEqual(objects.detail("Gångjärn", root=self.root)["reason"], "OBJECT_ALIAS_AMBIGUOUS")
        keys = {result["key"] for result in objects.search("Gångjärn", root=self.root)}
        self.assertEqual(keys, {"construction:hinge", "museum:hinge"})
        self.assertEqual(self.detail("museum:hinge")["kind"], "INSTANCE")
        self.assertEqual(self.detail("construction:hinge")["claims"], [])
        invalid = self.scene("Ändring", "En illustration.", None, kind="PHENOMENON")
        self.assertEqual(scenes.publish(invalid, root=self.root)["reason"], "OBJECT_KIND_CONFLICT")

    def test_already_imported_and_new_mentions_and_citation_revisions(self):
        first = self.import_citation("dorr", "Ett gångjärn låter dörren svänga.")
        self.publish(self.scene("Dörr", "Ett gångjärn låter en lucka svänga.", first))
        before = self.detail("construction:hinge")
        self.assertEqual([m["source_id"] for m in before["mentions"]], [first["source_id"]])
        second = self.import_citation("annat", "Gångjärn förekommer i den importerade texten.")
        after = self.detail("construction:hinge")
        self.assertEqual({m["source_id"] for m in after["mentions"]}, {first["source_id"], second["source_id"]})
        self.assertEqual(after["claims"], before["claims"])
        self.assertNotEqual(before["revision"], after["revision"])
        self.import_citation("dorr", first["quote"] + " Ändrat sammanhang.")
        changed = self.detail("construction:hinge")
        self.assertTrue(changed["claims"][0]["citations"][0]["stale"])
        self.assertTrue(changed["occurrences"][0]["stale"])
        self.assertNotEqual(changed["revision"], after["revision"])

    def test_existing_scene_without_object_metadata_uses_only_exact_curated_alias(self):
        scene_id = self.publish(self.scene("Annan cellbild", "En illustration.", None,
                                          key=None, label="Mitokondrien"))
        path = self.root / "scenes" / (scene_id + ".json")
        scene = json.loads(path.read_text(encoding="utf-8"))
        del scene["hotspots"][0]["object"]
        del scene["hotspots"][0]["object_key"]
        path.write_text(json.dumps(scene), encoding="utf-8")
        self.publish(self.scene("Planritning", "En illustration.", None, key=None, label="Cell"))
        mito = self.detail("biology:mitochondrion")
        self.assertIn(scene_id, {row["scene_id"] for row in mito["occurrences"]})
        read = scenes.read(scene_id, root=self.root)["scene"]
        self.assertEqual(read["hotspots"][0]["object_key"], mito["key"])
        self.assertEqual(len(self.detail("biology:cell")["occurrences"]), 1)
        self.assertNotIn("object", json.loads(path.read_text(encoding="utf-8"))["hotspots"][0])

    def test_distinct_whole_objects_share_one_part_and_reversible_cited_relations(self):
        hinge = "construction:hinge"
        door = "construction:door"
        cabinet = "construction:cabinet"
        quote = self.import_citation("dorr", "Ett gångjärn håller dörren vid karmen.")
        door_scene = self.scene("Dörrens insida", quote["quote"], quote)
        door_scene["object"] = {"key": door, "kind": "TYPE", "label": "Dörr"}
        front = self.publish(door_scene)
        duplicate_angle = self.publish({**door_scene, "title": "Dörrens utsida"})
        cabinet_scene = self.scene("Skåpets insida", "Gångjärn på skåpet.", None)
        cabinet_scene["object"] = {"key": cabinet, "kind": "INSTANCE", "label": "Skåp"}
        third = self.publish(cabinet_scene)
        whole = self.detail(door)
        self.assertEqual({(item["scene_id"], item["part_id"]) for item in whole["occurrences"]},
                         {(front, ""), (duplicate_angle, "")})
        self.assertEqual(whole["claims"], [])
        self.assertEqual(len(whole["relations"]), 1)
        link = whole["relations"][0]
        self.assertEqual((link["kind"], link["key"]), ("HAS_PART", hinge))
        self.assertEqual({item["scene_id"] for item in link["occurrences"]}, {front, duplicate_angle})
        cabinet_atlas = scenes.read(third, root=self.root)["scene"]
        self.assertEqual(cabinet_atlas["object_key"], cabinet)
        self.assertEqual(cabinet_atlas["hotspots"][0]["object_key"], hinge)
        self.assertEqual({(link["kind"], link["key"]) for link in self.detail(hinge)["relations"]},
                         {("PART_OF", door), ("PART_OF", cabinet)})
        self.import_citation("dorr", quote["quote"] + " Ändrad källa.")
        self.assertTrue(self.detail(door)["relations"][0]["stale"])
        self.assertFalse(self.detail(cabinet)["relations"][0]["stale"])


if __name__ == "__main__":
    unittest.main()
