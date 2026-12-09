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
        track.append(mido.Message("note_on", channel=1, note=64, velocity=52, time=3120))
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
        self.assertEqual([x["note_count"] for x in cello["notes_by_section"]], [2, 0])
        self.assertEqual([x["note_overlap_count"] for x in cello["notes_by_section"]], [2, 1])
        self.assertEqual([x["carry_in_count"] for x in cello["notes_by_section"]], [0, 1])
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
        body = """保持 D、E、F#、A、B 音级，尾声维持开放终止。
BEGIN_RECOMMENDATIONS_JSON
{"recommendations":[]}
END_RECOMMENDATIONS_JSON"""
        audit = music_review.audit_model_recommendations(body, {})
        self.assertEqual(audit["out_of_scale_tokens"], [])
        self.assertEqual(audit["warnings"], [])

class ReviewAuditV4Tests(unittest.TestCase):
    def make_context(self) -> dict:
        sections = [
            {"id": "S2", "label": "主题 A｜沿水而行", "bar": 5, "end_bar": 12,
             "end_bar_exclusive": 13, "start_seconds": 12.632, "end_seconds": 37.895,
             "time_range": "00:13–00:38"},
            {"id": "S3", "label": "主题 B｜回廊与风", "bar": 13, "end_bar": 20,
             "end_bar_exclusive": 21, "start_seconds": 37.895, "end_seconds": 63.158,
             "time_range": "00:38–01:03"},
            {"id": "S4", "label": "发展｜曲径转折", "bar": 21, "end_bar": 28,
             "end_bar_exclusive": 29, "start_seconds": 63.158, "end_seconds": 88.421,
             "time_range": "01:03–01:28"},
            {"id": "S5", "label": "再现｜庭深花明", "bar": 29, "end_bar": 40,
             "end_bar_exclusive": 41, "start_seconds": 88.421, "end_seconds": 126.316,
             "time_range": "01:28–02:06"},
            {"id": "S6", "label": "尾声｜水静云闲", "bar": 41, "end_bar": 48,
             "end_bar_exclusive": 49, "start_seconds": 126.316, "end_seconds": 151.776,
             "time_range": "02:06–02:32"},
        ]
        def track(name: str, s2: int, s3: int, first: float, last: float) -> dict:
            by_bar = {}
            if s2:
                by_bar.update({"5": 3, "6": 3})
            if s3:
                by_bar.update({"13": 3, "14": 3})
            by_bar["41"] = 2
            vel = {bar: {"note_count": count, "min": 30, "max": 50, "median": 40}
                   for bar, count in by_bar.items()}
            carry_s2 = 1 if name == "piano" and s2 else 0
            carry_s3 = 1 if name == "piano" and s3 else 0
            carry_s6 = 1 if name == "piano" else 0
            return {
                "name": name, "notes_by_section": [
                    {"section_id": "S2", "note_count": s2, "note_overlap_count": s2 + carry_s2, "carry_in_count": carry_s2},
                    {"section_id": "S3", "note_count": s3, "note_overlap_count": s3 + carry_s3, "carry_in_count": carry_s3},
                    {"section_id": "S6", "note_count": 2, "note_overlap_count": 2 + carry_s6, "carry_in_count": carry_s6},
                ],
                "notes_by_bar": by_bar, "velocity_by_bar": vel,
                "cc11_events": [{"bar": 41, "tick": 38400, "value": 36}],
                "first_note_seconds": first, "last_note_end_seconds": last,
            }
        return {
            "sections": sections,
            "tracks": [
                track("cello", 23, 0, 11.842, 151.776),
                track("violin", 0, 22, 37.895, 149.684),
                track("piano", 16, 16, 0.0, 151.776),
                track("warm_synth_pad", 8, 8, 0.0, 151.776),
            ],
        }

    def test_run20_timeline_and_source_conflicts_are_rejected(self) -> None:
        context = self.make_context()
        body = """小提琴在13秒后接续主题。
引子部分（0:00–0:13）：钢琴主导，大提琴短暂点缀；主题A段（00:13–00:38）：小提琴旋律突出，大提琴退居背景；主题B段（00:38–01:03）：大提琴持续的低音作为内声部；发展段（01:03–02:06）：多声部交织；再现段（02:06–02:32）：配器更丰满；尾声段（02:32–02:56）：声音缓缓消散。
BEGIN_RECOMMENDATIONS_JSON
{"recommendations":[]}
END_RECOMMENDATIONS_JSON"""
        audit = music_review.audit_model_recommendations(body, context)
        self.assertEqual(audit["status"], "rejected")
        self.assertTrue(audit["source_section_track_conflicts"])
        self.assertTrue(audit["track_entry_time_conflicts"])
        self.assertTrue(audit["section_time_range_mismatches"])
        self.assertFalse(audit["missing_sections"])

    def test_structured_velocity_edit_passes_when_scope_is_verified(self) -> None:
        context = self.make_context()
        body = """引子｜雾面与水光
主题 A｜沿水而行
主题 B｜回廊与风
发展｜曲径转折
再现｜庭深花明
尾声｜水静云闲
BEGIN_RECOMMENDATIONS_JSON
{"recommendations":[{"section_id":"S2","track_id":"piano","start_bar":5,"end_bar":12,"parameter":"velocity_delta","delta":2,"audible_evidence":"主题段中钢琴音头略被持续弦乐掩蔽，轻微提高其现有音符力度有助于辨识。"}]}
END_RECOMMENDATIONS_JSON"""
        audit = music_review.audit_model_recommendations(body, context)
        self.assertEqual(audit["status"], "passed")
        self.assertEqual(len(audit["approved_recommendations"]), 1)

    def test_cc11_requires_exact_existing_value(self) -> None:
        context = self.make_context()
        body = """BEGIN_RECOMMENDATIONS_JSON
{"recommendations":[{"section_id":"S6","track_id":"warm_synth_pad","start_bar":41,"end_bar":41,"parameter":"cc11_set","bar":41,"current_value":35,"value":40,"audible_evidence":"尾声垫音的持续感略弱，适度增加现有表达控制值可增强其可听存在。"}]}
END_RECOMMENDATIONS_JSON"""
        audit = music_review.audit_model_recommendations(body, context)
        self.assertEqual(audit["status"], "rejected")
        self.assertTrue(any("current_value" in item or "CC11" in item
                            for item in audit["structured_recommendation_errors"]))


    def test_section_block_associates_heading_with_following_track_claim(self) -> None:
        context = self.make_context()
        body = """### 主题 A｜沿水而行
时间：00:13–00:38
源角色：大提琴介绍五声音型。
听感：小提琴接管主旋律，旋律突出。
### 主题 B｜回廊与风
时间：00:38–01:03
### 发展｜曲径转折
时间：01:03–01:28
### 再现｜庭深花明
时间：01:28–02:06
### 尾声｜水静云闲
时间：02:06–02:32
BEGIN_RECOMMENDATIONS_JSON
{"recommendations":[]}
END_RECOMMENDATIONS_JSON"""
        audit = music_review.audit_model_recommendations(body, context)
        self.assertTrue(any(
            item["section_id"] == "S2" and item["track"] == "violin"
            and item.get("audit_scope") == "section_block"
            for item in audit["source_section_track_conflicts"]
        ))
        self.assertEqual(audit["status"], "rejected")

    def test_zero_onsets_can_still_have_a_sustained_note_carry_in(self) -> None:
        context = self.make_context()
        body = """### 主题 A｜沿水而行
时间：00:13–00:38
### 主题 B｜回廊与风
时间：00:38–01:03
听感：大提琴延续上一段的长音，在小提琴主题下形成安静内声部。
### 发展｜曲径转折
时间：01:03–01:28
### 再现｜庭深花明
时间：01:28–02:06
### 尾声｜水静云闲
时间：02:06–02:32
BEGIN_RECOMMENDATIONS_JSON
{"recommendations":[]}
END_RECOMMENDATIONS_JSON"""
        cello = next(track for track in context["tracks"] if track["name"] == "cello")
        cello["notes_by_bar"]["12"] = 1
        cello["velocity_by_bar"]["12"] = {"note_count": 1, "min": 52, "max": 52, "median": 52}
        theme_b = next(item for item in cello["notes_by_section"] if item["section_id"] == "S3")
        theme_b["note_overlap_count"] = 1
        theme_b["carry_in_count"] = 1
        self.assertEqual(theme_b["note_count"], 0)
        self.assertEqual(theme_b["note_overlap_count"], 1)
        self.assertEqual(theme_b["carry_in_count"], 1)
        audit = music_review.audit_model_recommendations(body, context)
        self.assertFalse(any(
            item["section_id"] == "S3" and item["track"] == "cello"
            for item in audit["source_section_track_conflicts"]
        ))

    def test_declared_mmd_role_is_not_mistaken_for_an_audible_claim(self) -> None:
        context = self.make_context()
        body = """### 主题 B｜回廊与风
时间：00:38–01:03
源文件角色：MMD 标注大提琴作为安静内声部，这是写作意图。
实际听感：本段没有大提琴声音，无法可靠识别该声部。
### 发展｜曲径转折
时间：01:03–01:28
### 再现｜庭深花明
时间：01:28–02:06
### 尾声｜水静云闲
时间：02:06–02:32
BEGIN_RECOMMENDATIONS_JSON
{"recommendations":[]}
END_RECOMMENDATIONS_JSON"""
        audit = music_review.audit_model_recommendations(body, context)
        self.assertFalse(any(
            item["section_id"] == "S3" and item["track"] == "cello"
            for item in audit["source_section_track_conflicts"]
        ))

    def test_section_block_allows_explicit_zero_activity_statement(self) -> None:
        context = self.make_context()
        body = """### 主题 A｜沿水而行
时间：00:13–00:38
小提琴本段没有音符，不在本段演奏。
### 主题 B｜回廊与风
时间：00:38–01:03
### 发展｜曲径转折
时间：01:03–01:28
### 再现｜庭深花明
时间：01:28–02:06
### 尾声｜水静云闲
时间：02:06–02:32
BEGIN_RECOMMENDATIONS_JSON
{"recommendations":[]}
END_RECOMMENDATIONS_JSON"""
        audit = music_review.audit_model_recommendations(body, context)
        self.assertFalse(any(
            item["section_id"] == "S2" and item["track"] == "violin"
            for item in audit["source_section_track_conflicts"]
        ))

    def test_missing_structured_block_fails_closed_and_f16_is_not_a_pitch(self) -> None:
        audit = music_review.audit_model_recommendations("F16 audio tower; 建议提高钢琴力度。", self.make_context())
        self.assertEqual(audit["status"], "rejected")
        self.assertEqual(audit["out_of_scale_tokens"], [])
        self.assertTrue(any("结构化建议" in item for item in audit["warnings"]))


if __name__ == "__main__":
    unittest.main()
