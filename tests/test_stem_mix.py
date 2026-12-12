from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

from mido import Message, MetaMessage, MidiFile, MidiTrack

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "render_stems.py"
SPEC = importlib.util.spec_from_file_location("render_stems", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
render_stems = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(render_stems)


class StemDistanceMixTests(unittest.TestCase):
    def write_source(self, folder: Path, gain_yaml: str) -> Path:
        path = folder / "test.mmd"
        path.write_text(
            "---\ntitle: Test\nmix:\n  distance_gain_db:\n"
            + gain_yaml
            + "---\n",
            encoding="utf-8",
        )
        return path

    def test_reads_authored_distance_gains(self):
        with tempfile.TemporaryDirectory() as directory:
            source = self.write_source(Path(directory), "    piano: -4.0\n    strings: -1.0\n")
            self.assertEqual(
                render_stems.load_distance_config(source, ["piano", "strings"]),
                {"piano": -4.0, "strings": -1.0},
            )

    def test_rejects_missing_distance_gain(self):
        with tempfile.TemporaryDirectory() as directory:
            source = self.write_source(Path(directory), "    piano: -4.0\n")
            with self.assertRaisesRegex(ValueError, "missing"):
                render_stems.load_distance_config(source, ["piano", "strings"])

    def test_rejects_excessive_distance_gain(self):
        with tempfile.TemporaryDirectory() as directory:
            source = self.write_source(Path(directory), "    piano: 24.0\n")
            with self.assertRaisesRegex(ValueError, "between -18"):
                render_stems.load_distance_config(source, ["piano"])

    def test_gain_matches_first_track_then_applies_distance(self):
        # x1=-39.7 LUFS, xi=-56.9 LUFS, di=-2.5 dB:
        # gi=(x1-xi)+di=+14.7 dB and yi=x1+di=-42.2 LUFS.
        applied = render_stems.calculate_applied_gain_db(-39.7, -56.9, -2.5)
        self.assertAlmostEqual(applied, 14.7, places=6)
        self.assertAlmostEqual(-56.9 + applied, -42.2, places=6)

    def test_first_track_still_receives_its_authored_distance_trim(self):
        # The piano lead's authored -4 dB trim remains meaningful even though
        # it is also the measurement reference track.
        applied = render_stems.calculate_applied_gain_db(-36.9, -36.9, -4.0)
        self.assertAlmostEqual(applied, -4.0, places=6)
        self.assertAlmostEqual(-36.9 + applied, -40.9, places=6)

    def test_rejects_non_finite_level_measurements(self):
        with self.assertRaisesRegex(ValueError, "finite"):
            render_stems.calculate_applied_gain_db(-40.0, float("-inf"), -2.0)

    def test_stem_midi_keeps_master_and_target(self):
        midi = MidiFile(type=1, ticks_per_beat=480, charset="utf-8")
        master = MidiTrack([
            MetaMessage("track_name", name="master"),
            MetaMessage("text", text="御苑闲庭"),
            MetaMessage("set_tempo", tempo=500000),
            MetaMessage("end_of_track"),
        ])
        piano = MidiTrack([
            MetaMessage("track_name", name="piano"),
            Message("program_change", channel=0, program=0),
            Message("note_on", channel=0, note=60, velocity=70),
            Message("note_off", channel=0, note=60, velocity=0, time=240),
            MetaMessage("end_of_track"),
        ])
        strings = MidiTrack([
            MetaMessage("track_name", name="strings"),
            Message("program_change", channel=1, program=48),
            Message("note_on", channel=1, note=55, velocity=50),
            Message("note_off", channel=1, note=55, velocity=0, time=480),
            MetaMessage("end_of_track"),
        ])
        midi.tracks.extend([master, piano, strings])
        stem = render_stems.build_stem_midi(midi, "piano")
        names = [render_stems.midi_track_name(track, index) for index, track in enumerate(stem.tracks)]
        self.assertEqual(names, ["master", "piano"])
        notes = [
            message.note
            for track in stem.tracks
            for message in track
            if message.type == "note_on" and message.velocity > 0
        ]
        self.assertEqual(notes, [60])
        self.assertEqual(stem.charset, "utf-8")

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "piano-stem.mid"
            stem.save(path)
            reopened = MidiFile(path, charset="utf-8")
            text_events = [
                message.text
                for track in reopened.tracks
                for message in track
                if message.type == "text"
            ]
            self.assertIn("御苑闲庭", text_events)


if __name__ == "__main__":
    unittest.main()
