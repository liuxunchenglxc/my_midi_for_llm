from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import mido


ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "scripts" / "music_review.py"
SPEC = importlib.util.spec_from_file_location("music_review_under_test", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
music_review = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(music_review)


class ReviewContextTests(unittest.TestCase):
    def make_fixture(self, root: Path) -> tuple[Path, Path, Path]:
        source_path = root / "compositions" / "test.mmd"
        source_path.parent.mkdir(parents=True)
        source_path.write_text(
            """---
title: "Test"
ppq: 480
tempo: 120
time_signature: [4, 4]
---

@track master

[1.1.0]
- marker "引子｜开场"
- text "Piano and pad establish the texture; cello introduces the motif."

[3.1.0]
- marker "主题｜主旋律"
- text "Cello carries the main motif."

[4.1.0]
- end_of_track
""",
            encoding="utf-8",
        )

        build_dir = root / "build"
        build_dir.mkdir()
        midi_path = build_dir / "imperial_garden.mid"
        midi = mido.MidiFile(type=1, ticks_per_beat=480)
        track = mido.MidiTrack()
        midi.tracks.append(track)
        track.append(mido.MetaMessage("track_name", name="cello", time=0))
        track.append(mido.Message("program_change", channel=1, program=42, time=0))
        track.append(mido.Message("control_change", channel=1, control=7, value=94, time=0))
        track.append(mido.Message("control_change", channel=1, control=11, value=48, time=0))
        track.append(mido.Message("note_on", channel=1, note=62, velocity=48, time=0))
        track.append(mido.Message("note_off", channel=1, note=62, velocity=0, time=480))
        track.append(mido.Message("note_on", channel=1, note=64, velocity=52, time=3360))
        track.append(mido.Message("note_off", channel=1, note=64, velocity=0, time=1920))
        track.append(mido.MetaMessage("end_of_track", time=0))
        midi.save(midi_path)

        report_path = build_dir / "report.json"
        report = {
            "source": "compositions/test.mmd",
            "midi": {
                "ticks_per_beat": 480,
                "duration_seconds": 6.0,
                "tracks": [
                    {"index": 0, "name": "cello", "events": len(track), "notes": 2}
                ],
                "program_changes": [
                    {"track": 0, "channel": 2, "program": 42}
                ],
                "arrangement_scale_validation": {
                    "valid": True,
                    "scale": "D major pentatonic (all pitched tracks)",
                    "pitch_classes": ["D", "E", "F#", "A", "B"],
                },
            },
        }
        report_path.write_text(json.dumps(report), encoding="utf-8")
        return source_path, midi_path, report_path

    def test_build_context_uses_exact_midi_schedule_and_mmd_roles(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _, midi_path, report_path = self.make_fixture(root)
            with (
                patch.object(music_review, "ROOT", root),
                patch.object(music_review, "MIDI", midi_path),
                patch.object(music_review, "BUILD_REPORT", report_path),
            ):
                context, prompt = music_review.build_verified_composition_context(6.0)

        self.assertEqual(len(context["sections"]), 2)
        self.assertEqual(context["sections"][0]["declared_intent"],
                         "Piano and pad establish the texture; cello introduces the motif.")
        self.assertEqual(context["sections"][1]["declared_intent"],
                         "Cello carries the main motif.")
        self.assertEqual(context["sections"][0]["time_range"], "00:00–00:04")
        self.assertEqual(context["sections"][1]["time_range"], "00:04–00:06")
        self.assertEqual(len(context["tracks"]), 1)

        cello = context["tracks"][0]
        self.assertEqual(cello["name"], "cello")
        self.assertEqual(cello["note_count"], 2)
        self.assertEqual(cello["gm_program_zero_based"], 42)
        self.assertEqual(cello["start_bar"], 1)
        self.assertEqual(cello["end_bar"], 3)
        self.assertEqual([x["note_count"] for x in cello["notes_by_section"]], [1, 1])
        self.assertIn("GM 42 Cello", prompt)
        self.assertIn("Cello carries the main motif.", prompt)

    def test_recommendation_audit_flags_out_of_scale_and_scope(self) -> None:
        body = (
            "建议添加 G#m7b5/F，并将弦乐群延迟进入。"
            "还建议调整麦克风位置和钢琴踏板。"
        )
        audit = music_review.audit_model_recommendations(body, {})
        self.assertIn("G#m7b5/F", audit["out_of_scale_tokens"])
        self.assertIn("麦克风", audit["out_of_workflow_terms"])
        self.assertIn("钢琴踏板", audit["out_of_workflow_terms"])
        self.assertTrue(audit["track_schedule_change_mentions"])
        self.assertTrue(audit["warnings"])

    def test_recommendation_audit_accepts_only_allowed_pitch_material(self) -> None:
        body = "保持 D、E、F#、A、B 音级，尾声维持 D-A-D 的开放终止。"
        audit = music_review.audit_model_recommendations(body, {})
        self.assertEqual(audit["out_of_scale_tokens"], [])
        self.assertEqual(audit["warnings"], [])


if __name__ == "__main__":
    unittest.main()
