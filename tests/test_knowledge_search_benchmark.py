"""Frozen relevant-page cases and negative controls for local lexical retrieval."""
from pathlib import Path
import tempfile
import unittest

from backend import knowledge_atlas as atlas


CASES = (
    ("rotor axialspel", "rotor", 1, "Rotor axialspel"),
    ("AX-12", "rotor", 1, "Part AX-12"),
    ("Vad är rotor axialspel", "rotor", 1, "Rotor axialspel"),
    ("Vilka är växellådans service", "service", 1, "Växellådans service"),
    ("How does rotor clearance", "rotor", 2, "Rotor clearance"),
    ("Hur är GPU minne", "service", 2, "GPU minne"),
    ("Vad är kvasidel okänddel", None, None, None),
    ("heltfrånvarande", None, None, None),
)


class KnowledgeSearchBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="gg-search-eval-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "state"
        documents = {"rotor": "Rotor axialspel är 0.04 mm. Part AX-12.\fRotor clearance uses 0.04 mm.",
                     "service": "Växellådans service använder olja.\fGPU minne mäts per process."}
        self.sources = {}
        for name, text in documents.items():
            path = self.base / (name + ".txt")
            path.write_text(text, encoding="utf-8")
            source = atlas.import_paths([str(path)], root=self.root)["results"][0]["source_id"]
            self.sources[name] = source
        self.cases = []
        for query, name, page, quote in CASES:
            if name is None:
                self.cases.append({"query": query, "expect_no_hits": True})
            else:
                source = self.sources[name]
                revision = atlas.source_page(source, page, root=self.root)["revision"]
                self.cases.append({"query": query, "expected": [{"source_id": source, "page": page,
                                                                  "revision": revision, "quote": quote}]})

    def test_frozen_page_cases_improve_without_false_hits_on_negative_controls(self):
        result = atlas.search_benchmark({"cases": self.cases}, root=self.root)
        self.assertEqual(result["status"], "BENCHMARK_READY", result)
        self.assertEqual(result["counts"], {"cases": 8, "literal_accepted": 4, "question_terms_accepted": 8})
        self.assertEqual(result["model_calls"], 0)
        self.assertTrue(all(r["question_terms"]["accepted"] for r in result["cases"]))

    def test_fallback_is_visible_and_keeps_all_content_words(self):
        result = atlas.snapshot("Vad är rotor axialspel", root=self.root)
        self.assertEqual(result["query_mode"], "QUESTION_TERMS")
        self.assertEqual(result["matching_terms"], ["rotor", "axialspel"])
        self.assertTrue(result["notices"])
        self.assertEqual(len(result["hits"]), 1)
        self.assertEqual(atlas.snapshot("rotor axialspel", root=self.root)["query_mode"], "ALL_TERMS")
        self.assertEqual(atlas.snapshot("rotor okänddel", root=self.root)["hits"], [])
        self.assertEqual(atlas.snapshot("vad är det", root=self.root)["hits"], [])

    def test_stale_or_wrong_reference_cannot_create_a_passing_benchmark(self):
        self.cases[0]["expected"][0]["revision"] = "old-reference"
        self.assertEqual(atlas.search_benchmark({"cases": self.cases}, root=self.root)["reason"], "BENCHMARK_REFERENCE_STALE")
        source = self.sources["rotor"]
        self.cases[0]["expected"][0]["revision"] = atlas.source_page(source, root=self.root)["revision"]
        self.cases[0]["expected"][0]["quote"] = "A quote absent from the page"
        self.assertEqual(atlas.search_benchmark({"cases": self.cases}, root=self.root)["reason"], "BENCHMARK_QUOTE_NOT_ON_PAGE")

    def test_question_fallback_keeps_negation_and_domain_words(self):
        path = self.base / "permissions.txt"
        path.write_text("Source import function access is permitted.", encoding="utf-8")
        atlas.import_paths([str(path)], root=self.root)
        denied = atlas.snapshot("What is not permitted", root=self.root)
        self.assertEqual(denied["matching_terms"], ["not", "permitted"])
        self.assertEqual(denied["hits"], [])
        domain = atlas.snapshot("What is source import function", root=self.root)
        self.assertEqual(domain["matching_terms"], ["source", "import", "function"])
        self.assertEqual(len(domain["hits"]), 1)

    def test_empty_ambiguous_and_excessive_case_sets_are_rejected(self):
        for cases in ([], [{}], [{"query": "rotor"}], [self.cases[0]] * 33,
                      [{**self.cases[0], "expect_no_hits": True}]):
            self.assertEqual(atlas.search_benchmark({"cases": cases}, root=self.root)["status"], "ERROR")


if __name__ == "__main__":
    unittest.main()
