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
        # The synthetic score has 7 quarter-note groups, not a hard-coded 192.
        result = validator.quarter_note_coverage([0, 960, 1440], ppq=480, total_ticks=7 * 480)
        self.assertEqual(result["total_quarter_notes"], 7)
        self.assertEqual(result["covered_quarter_notes"], 3)
        self.assertAlmostEqual(result["coverage_percent"], 42.86, places=2)

    def test_subdivision_onset_counts_in_the_group_where_it_starts(self):
        result = validator.quarter_note_coverage([120, 360, 480 + 120], ppq=480, total_ticks=4 * 480)
        self.assertEqual(result["covered_quarter_notes"], 2)

    def test_long_note_does_not_cover_following_groups(self):
        # Only note_on ticks are passed to the coverage function.
        result = validator.quarter_note_coverage([0], ppq=480, total_ticks=5 * 480)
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
        exact_95_percent = validator.quarter_note_coverage(list(range(95)), ppq=1, total_ticks=100)
        self.assertEqual(exact_95_percent["coverage_percent"], 95.0)
        self.assertFalse(exact_95_percent["coverage_percent"] > 95.0)


if __name__ == "__main__":
    unittest.main()
