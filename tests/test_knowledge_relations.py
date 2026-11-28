"""Declared claim evidence stays separate from truth and survives source changes."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend import knowledge_atlas as atlas


class KnowledgeRelationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="gg-relations-test-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "state"
        self.path = self.base / "manual.txt"
        self.path.write_text("Rotor clearance is 0.04 mm.\fA second independent page.", encoding="utf-8")
        self.source = atlas.import_paths([str(self.path)], root=self.root)["results"][0]["source_id"]
        self.page = atlas.source_page(self.source, 1, root=self.root)

    def payload(self, **changes):
        value = {"claim": "Rotor clearance is reported as 0.04 mm.", "relation_type": "SUPPORTS",
                 "citations": [{"source_id": self.source, "page": 1,
                                "quote": "Rotor clearance is 0.04 mm.", "revision": self.page["revision"]}]}
        value.update(changes)
        return value

    def test_citation_identity_not_truth_and_duplicate_is_cached(self):
        result = atlas.add_relation(self.payload(), root=self.root)
        self.assertEqual(result["status"], "RELATION_ADDED", result)
        relation = result["relation"]
        self.assertEqual(relation["status"], "SOURCE_BOUND")
        self.assertEqual(relation["quote_validation"], "QUOTE_IDENTITY_ONLY")
        self.assertEqual(relation["citations"][0]["current_revision"], self.page["revision"])
        again = atlas.add_relation(self.payload(), root=self.root)
        self.assertTrue(again["cached"])
        self.assertEqual(again["relation"]["id"], relation["id"])
        self.assertEqual(atlas.relations(root=self.root)["relation_counts"]["total"], 1)
        snapshot = atlas.snapshot(root=self.root)
        self.assertEqual(snapshot["relations"][0]["id"], relation["id"])
        self.assertTrue(all(e["provenance"] == "EXTRACTED" for e in snapshot["edges"]))
        self.assertEqual(atlas.detail(self.source, root=self.root)["relations"][0]["id"], relation["id"])
        rotor = next(n for n in snapshot["nodes"] if n["kind"] == "CONCEPT" and n["label"] == "rotor")
        self.assertEqual(atlas.detail(rotor["id"], root=self.root)["relations"][0]["id"], relation["id"])
        other = next(n for n in snapshot["nodes"] if n["kind"] == "CONCEPT" and n["label"] == "independent")
        self.assertEqual(atlas.detail(other["id"], root=self.root)["relations"], [])

    def test_interpretation_cannot_promote_itself(self):
        result = atlas.add_relation(self.payload(relation_type="INTERPRETATION", status="VERIFIED"), root=self.root)
        self.assertEqual(result["relation"]["status"], "PROPOSED")
        self.assertEqual(atlas.relations(root=self.root)["relation_counts"]["proposed"], 1)

    def test_changed_source_marks_old_citation_stale_instead_of_deleting_it(self):
        atlas.add_relation(self.payload(relation_type="CONTRADICTS"), root=self.root)
        self.path.write_text("Revised rotor clearance is 0.08 mm.", encoding="utf-8")
        imported = atlas.import_paths([str(self.path)], root=self.root)
        self.assertEqual(imported["results"][0]["source_id"], self.source)
        values = atlas.relations(root=self.root)
        self.assertEqual(values["relation_counts"]["stale"], 1)
        relation = values["relations"][0]
        self.assertEqual(relation["status"], "STALE")
        citation = relation["citations"][0]
        self.assertEqual(citation["quote"], "Rotor clearance is 0.04 mm.")
        self.assertNotEqual(citation["current_revision"], citation["revision"])
        self.assertEqual(atlas.detail(self.source, root=self.root)["relations"][0]["status"], "STALE")

    def test_missing_source_preserves_unavailable_evidence(self):
        atlas.add_relation(self.payload(), root=self.root)
        with atlas._LOCK, atlas._db(self.root) as db:
            db.execute("DELETE FROM sources WHERE id=?", (self.source,))
        relation = atlas.relations(root=self.root)["relations"][0]
        self.assertEqual(relation["status"], "UNAVAILABLE")
        self.assertEqual(relation["citations"][0]["quote"], "Rotor clearance is 0.04 mm.")

    def test_wrong_page_quote_revision_and_boolean_page_are_rejected(self):
        cases = [("page", 2, "CITATION_QUOTE_NOT_ON_PAGE"),
                 ("page", True, "CITATION_PAGE_INVALID"),
                 ("quote", "Rotor clearance is 4 mm.", "CITATION_QUOTE_NOT_ON_PAGE"),
                 ("revision", "older-revision", "CITATION_SOURCE_CHANGED")]
        for key, value, reason in cases:
            with self.subTest(key=key, value=value):
                payload = self.payload()
                payload["citations"][0][key] = value
                result = atlas.add_relation(payload, root=self.root)
                self.assertEqual(result["status"], "ERROR")
                self.assertEqual(result["reason"], reason)
        self.assertEqual(atlas.relations(root=self.root)["relations"], [])

    def test_whitespace_is_normalized_but_case_changes_are_not_invented(self):
        payload = self.payload()
        payload["citations"][0]["quote"] = "Rotor\n clearance is 0.04 mm."
        self.assertEqual(atlas.add_relation(payload, root=self.root)["status"], "RELATION_ADDED")
        payload["citations"][0]["quote"] = "ROTOR clearance is 0.04 mm."
        self.assertEqual(atlas.add_relation(payload, root=self.root)["reason"], "CITATION_QUOTE_NOT_ON_PAGE")

    def test_limits_are_explicit_and_cached_retries_do_not_consume_slots(self):
        with patch.object(atlas, "MAX_RELATIONS", 1):
            self.assertEqual(atlas.add_relation(self.payload(), root=self.root)["status"], "RELATION_ADDED")
            self.assertTrue(atlas.add_relation(self.payload(), root=self.root)["cached"])
            result = atlas.add_relation(self.payload(claim="Another claim"), root=self.root)
            self.assertEqual(result["reason"], "RELATION_COUNT_LIMIT")
        payload = self.payload()
        payload["citations"] *= 5
        self.assertEqual(atlas.add_relation(payload, root=self.root)["reason"], "RELATION_CITATIONS_REQUIRED")

    def test_invalid_types_and_filters_do_not_create_records(self):
        for payload in (None, self.payload(claim=""), self.payload(relation_type="VERIFIED_FACT"),
                        self.payload(citations=[])):
            self.assertEqual(atlas.add_relation(payload, root=self.root)["status"], "ERROR")
        for value in (0, 65, True):
            self.assertEqual(atlas.relations(limit=value, root=self.root)["status"], "ERROR")
        self.assertEqual(atlas.relations(root=self.root)["relations"], [])


if __name__ == "__main__":
    unittest.main()
