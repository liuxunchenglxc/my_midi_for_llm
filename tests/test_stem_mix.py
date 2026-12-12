from __future__ import annotations
import importlib.util
import tempfile
import unittest
from pathlib import Path
from mido import Message,MetaMessage,MidiFile,MidiTrack

SCRIPT=Path(__file__).resolve().parents[1]/"scripts"/"render_stems.py"
SPEC=importlib.util.spec_from_file_location("render_stems",SCRIPT)
assert SPEC is not None and SPEC.loader is not None
render_stems=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(render_stems)

class StemMixConfigTests(unittest.TestCase):
    def write_source(self,folder:Path,gain_yaml:str)->Path:
        p=folder/"test.mmd"
        p.write_text("---\ntitle: Test\nmix:\n  relative_gain_db:\n"+gain_yaml+"---\n",encoding="utf-8")
        return p
    def test_reads_relative_gains(self):
        with tempfile.TemporaryDirectory() as d:
            p=self.write_source(Path(d),"    piano: -4.0\n    strings: 0.0\n")
            self.assertEqual(render_stems.load_mix_config(p,["piano","strings"]),{"piano":-4.0,"strings":0.0})
    def test_rejects_missing_gain(self):
        with tempfile.TemporaryDirectory() as d:
            p=self.write_source(Path(d),"    piano: -4.0\n")
            with self.assertRaisesRegex(ValueError,"missing"): render_stems.load_mix_config(p,["piano","strings"])
    def test_rejects_excessive_gain(self):
        with tempfile.TemporaryDirectory() as d:
            p=self.write_source(Path(d),"    piano: 24.0\n")
            with self.assertRaisesRegex(ValueError,"between -18"): render_stems.load_mix_config(p,["piano"])
    def test_stem_midi_keeps_master_and_target(self):
        midi=MidiFile(type=1,ticks_per_beat=480,charset="utf-8")
        master=MidiTrack([MetaMessage("track_name",name="master"),MetaMessage("text",text="御苑闲庭"),MetaMessage("set_tempo",tempo=500000),MetaMessage("end_of_track")])
        piano=MidiTrack([MetaMessage("track_name",name="piano"),Message("program_change",channel=0,program=0),
            Message("note_on",channel=0,note=60,velocity=70),Message("note_off",channel=0,note=60,velocity=0,time=240),MetaMessage("end_of_track")])
        strings=MidiTrack([MetaMessage("track_name",name="strings"),Message("program_change",channel=1,program=48),
            Message("note_on",channel=1,note=55,velocity=50),Message("note_off",channel=1,note=55,velocity=0,time=480),MetaMessage("end_of_track")])
        midi.tracks.extend([master,piano,strings])
        stem=render_stems.build_stem_midi(midi,"piano")
        names=[render_stems.midi_track_name(t,i) for i,t in enumerate(stem.tracks)]
        self.assertEqual(names,["master","piano"])
        notes=[m.note for t in stem.tracks for m in t if m.type=="note_on" and m.velocity>0]
        self.assertEqual(notes,[60])
        self.assertEqual(stem.charset,"utf-8")

        # A save/reload round-trip guards against the Latin-1 encoding regression.
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"piano-stem.mid"
            stem.save(path)
            reopened=MidiFile(path,charset="utf-8")
            text_events=[m.text for t in reopened.tracks for m in t if m.type=="text"]
            self.assertIn("御苑闲庭",text_events)

if __name__=="__main__": unittest.main()
