"""Public CLI exercises for source-bound claims and imported static code maps."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from backend import knowledge_atlas as atlas

PROJECT = Path(__file__).resolve().parents[1]


class KnowledgeResearchCliTests(unittest.TestCase):
    def test_cli_map_relation_readback_and_frozen_benchmark(self):
        with tempfile.TemporaryDirectory(prefix="gg-knowledge-cli-") as raw:
            base = Path(raw)
            state = base / "state"
            source = base / "target.py"
            source.write_text("def rotor():\n    return 1\n", encoding="utf-8")

            def command(*args):
                result = subprocess.run([sys.executable, "-B", str(PROJECT / "gg-knowledge"),
                                         "--root", str(state), *map(str, args)], cwd=PROJECT,
                                        capture_output=True, text=True, encoding="utf-8", timeout=20)
                return result.returncode, json.loads(result.stdout)

            code, imported = command("code-map", source, "--import")
            self.assertEqual(code, 0, imported)
            self.assertEqual(imported["status"], "CODE_MAP_IMPORTED")
            self.assertFalse(imported["target_executed"])
            source_id = imported["imported"]["results"][0]["source_id"]
            page = atlas.source_page(source_id, 1, root=state)
            citation = {"source_id": source_id, "page": 1, "revision": page["revision"],
                        "quote": '"name": "rotor"'}
            relation = base / "claim.json"
            relation.write_text(json.dumps({"claim": "The AST contains a rotor function.",
                                            "relation_type": "SUPPORTS", "citations": [citation]}), encoding="utf-8")
            code, added = command("relation-add", relation)
            self.assertEqual(code, 0, added)
            self.assertEqual(added["relation"]["status"], "SOURCE_BOUND")
            code, listed = command("relations", "--source", source_id)
            self.assertEqual(code, 0, listed)
            self.assertEqual(len(listed["relations"]), 1)
            benchmark = base / "benchmark.json"
            benchmark.write_text(json.dumps({"cases": [{"query": "What is rotor", "expected": [citation]},
                                                        {"query": "nonexistenttoken", "expect_no_hits": True}]}), encoding="utf-8")
            code, measured = command("search-benchmark", benchmark)
            self.assertEqual(code, 0, measured)
            self.assertEqual(measured["counts"]["question_terms_accepted"], 2)
            self.assertEqual(measured["counts"]["literal_accepted"], 1)


if __name__ == "__main__":
    unittest.main()
