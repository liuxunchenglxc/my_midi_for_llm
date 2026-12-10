from __future__ import annotations

import importlib.util
import unittest
from collections import Counter
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "validate_arrangements.py"
SPEC = importlib.util.spec_from_file_location("validate_arrangements", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
validator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)


class NoteDifferenceTests(unittest.TestCase):
    def test_velocity_and_instrument_changes_do_not_count(self):
        a = Counter({(0, 74, 240): 1, (240, 78, 180): 1})
        b = Counter({(0, 74, 240): 1, (240, 78, 180): 1})
        self.assertEqual(validator.difference(a, b)[0], 0.0)

    def test_onset_pitch_or_duration_changes_count(self):
        a = Counter({(0, 74, 240): 1, (240, 78, 180): 1})
        b = Counter({(0, 76, 240): 1, (480, 78, 180): 1})
        self.assertEqual(validator.difference(a, b)[0], 100.0)

    def test_multiset_intersection_preserves_duplicates(self):
        a = Counter({(0, 74, 240): 2, (240, 78, 180): 1})
        b = Counter({(0, 74, 240): 1, (240, 78, 180): 1})
        self.assertEqual(validator.difference(a, b)[1:], (2, 3, 2))


if __name__ == "__main__":
    unittest.main()
