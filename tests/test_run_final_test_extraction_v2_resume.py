from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "extraction"))

from run_final_test_extraction_v2 import (  # noqa: E402
    checkpoint_run_status,
    existing_prediction_state,
    pending_prediction_ids,
)


class FinalTestExtractionResumeTests(unittest.TestCase):
    def test_existing_files_are_validated_reused_and_checkpoint_reflects_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "docling"
            folder.mkdir()
            first = folder / "page_a.formulas.json"
            first.write_text('["x = 1"]\n', encoding="utf-8")
            second = folder / "page_b.formulas.json"
            second.write_text("[]\n", encoding="utf-8")
            original = {p.name: p.read_bytes() for p in (first, second)}

            existing, hashes, missing = existing_prediction_state(
                "docling", ["page_a", "page_b", "page_c"], root
            )
            self.assertEqual(existing, ["page_a", "page_b"])
            self.assertEqual(missing, ["page_c"])
            self.assertEqual(pending_prediction_ids(["page_a", "page_b", "page_c"], existing), ["page_c"])
            self.assertEqual(hashes["page_a"], hashlib.sha256(first.read_bytes()).hexdigest())

            records = {
                "page_ids": ["page_a", "page_b", "page_c"],
                "reader_selection": ["docling"],
                "readers": {"docling": {"configuration": "frozen local config"}},
                "failure_count": 0,
            }
            checkpoint_run_status(records, root)
            status = json.loads((root / "partial_run_status.json").read_text(encoding="utf-8"))
            self.assertEqual(status["readers"]["docling"]["processed"], ["page_a", "page_b"])
            self.assertEqual(status["readers"]["docling"]["missing"], ["page_c"])
            self.assertEqual(status["status"], "in_progress")
            self.assertEqual({p.name: p.read_bytes() for p in (first, second)}, original)

    def test_invalid_existing_prediction_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "docling"
            folder.mkdir()
            (folder / "page_a.formulas.json").write_text('{"formula": "x"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "invalid list-of-strings format"):
                existing_prediction_state("docling", ["page_a"], root)


if __name__ == "__main__":
    unittest.main()
