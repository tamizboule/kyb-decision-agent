"""Tests for the pipeline runner and empty-store review queue."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pipeline import load_cases, run_pipeline  # noqa: E402
from tools.registry import CompanyRegistry  # noqa: E402
from tools.sanctions import SanctionsList  # noqa: E402
from ui.review import human_queue, queue_summary  # noqa: E402


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "kyb.db"
        self.cases = load_cases()
        self.registry = CompanyRegistry.from_cases(self.cases)
        self.sanctions = SanctionsList.from_cases(self.cases)

    def tearDown(self):
        self.tmp.cleanup()

    def test_empty_store_queue_is_empty_not_a_crash(self):
        self.assertEqual(human_queue(db_path=self.db), [])
        self.assertEqual(queue_summary(db_path=self.db)["total"], 0)

    def test_rules_only_pipeline_fills_queue(self):
        routes = run_pipeline(self.cases, self.registry,
                              self.sanctions, db_path=self.db)
        self.assertEqual(routes["auto"], 69)
        self.assertEqual(routes["document_chase"], 12)
        self.assertEqual(routes["human_review"], 19)
        summary = queue_summary(db_path=self.db)
        self.assertEqual(summary["total"], 31)
        self.assertEqual(summary["by_route"],
                         {"document_chase": 12, "human_review": 19})


if __name__ == "__main__":
    unittest.main()
