import json
import unittest
from unittest.mock import patch

from backend import thought_desk


class LessonContextTests(unittest.TestCase):
    def research(self, limitation="Only for declared local fixtures."):
        method = {"name": "Source-aware correction", "status": "PROPOSED", "steps_json": json.dumps(["Apply the correction"]),
            "lesson": {"before": "Wrong answer", "after": "Corrected answer", "limitations": limitation,
                       "regression_case": "A different input must still pass", "source_freshness": "STALE",
                       "review_required": True, "reusable": False}}
        with patch("backend.research_desk.match_methods", return_value=[method]):
            return thought_desk._research("correction")

    def test_actual_prompt_keeps_limits_regression_and_freshness(self):
        value = thought_desk.render_research_context(self.research())
        self.assertIn("Only for declared local fixtures.", value)
        self.assertIn("A different input must still pass", value)
        self.assertIn('"source_freshness": "STALE"', value)
        self.assertIn('"reusable": false', value)
        self.assertIn("Test PROPOSED claims", value)

    def test_budget_cannot_keep_steps_but_drop_limits(self):
        value = thought_desk.render_research_context(self.research("x" * 4000 + " NEVER USE ON LIVE DATA"), budget=500)
        self.assertLessEqual(len(value), 500)
        self.assertNotIn("Apply the correction", value)
        self.assertIn("REVIEW_REQUIRED", value)

    def test_tiny_budget_does_not_overflow_or_remove_wrapper(self):
        for budget in (0, 20, 100):
            self.assertEqual(thought_desk.render_research_context(self.research(), budget=budget), "")


if __name__ == "__main__":
    unittest.main()
