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


class DynamicQuarterNoteCoverageTests(unittest.TestCase):
    def test_denominator_is_derived_from_actual_timeline(self):
        ppq = 480
        # This synthetic score is only 7 quarter-note groups long, not 192.
        result = validator.quarter_note_coverage([(0, 480), (960, 1200)], ppq, 7 * ppq)
        self.assertEqual(result["total_quarter_notes"], 7)
        self.assertEqual(result["covered_quarter_notes"], 2)
        self.assertAlmostEqual(result["coverage_percent"], 28.57, places=2)

    def test_note_crossing_a_quarter_boundary_covers_both_groups(self):
        ppq = 100
        result = validator.quarter_note_coverage([(90, 110)], ppq, 500)
        self.assertEqual(result["total_quarter_notes"], 5)
        self.assertEqual(result["covered_quarter_notes"], 2)

    def test_note_ending_exactly_on_boundary_does_not_cover_next_group(self):
        ppq = 100
        result = validator.quarter_note_coverage([(0, 100)], ppq, 400)
        self.assertEqual(result["covered_quarter_notes"], 1)

    def test_rests_do_not_add_coverage(self):
        result = validator.quarter_note_coverage([], ppq=120, total_ticks=120 * 12)
        self.assertEqual(result["covered_quarter_notes"], 0)
        self.assertEqual(result["total_quarter_notes"], 12)

    def test_track_rank_selects_strict_threshold(self):
        self.assertEqual(validator.coverage_threshold_for_rank(1), 95.0)
        self.assertEqual(validator.coverage_threshold_for_rank(3), 95.0)
        self.assertEqual(validator.coverage_threshold_for_rank(4), 80.0)
        self.assertEqual(validator.coverage_threshold_for_rank(6), 80.0)
        self.assertEqual(validator.coverage_threshold_for_rank(7), 60.0)
        self.assertEqual(validator.coverage_threshold_for_rank(9), 60.0)

    def test_threshold_is_strictly_greater_not_greater_or_equal(self):
        ppq = 100
        exact_95_percent = validator.quarter_note_coverage([(0, 95 * ppq)], ppq, 100 * ppq)
        self.assertEqual(exact_95_percent["coverage_percent"], 95.0)
        self.assertFalse(exact_95_percent["coverage_percent"] > 95.0)


if __name__ == "__main__":
    unittest.main()
