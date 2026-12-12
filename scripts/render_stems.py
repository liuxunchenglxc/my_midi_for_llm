#!/usr/bin/env python3
"""Render MIDI note tracks separately as float32, meter, trim, and sum."""
from __future__ import annotations
import argparse, hashlib, json, math, re, shutil, subprocess, tempfile
from pathlib import Path
from typing import Any
import mido, numpy as np, yaml
from mido import MidiFile, MidiTrack

def read_frontmatter(source: Path) -> dict[str, Any]:
    text=source.read_text(encoding="utf-8")
    match=re.match(r"\A---\s*\r?\n(.*?)\r?\n---(?:\s*\r?\n|$)",text,re.S)
    if not match: raise ValueError(f"MMD frontmatter is missing or malformed: {source}")
    data=yaml.safe_load(match.group(1)) or {}
    if not isinstance(data,dict): raise ValueError("MMD frontmatter must be a YAML mapping")
    return data

def midi_track_name(track: MidiTrack,index: int) -> str:
    for msg in track:
        if msg.type=="track_name": return msg.name.strip()
    return f"track_{index}"

def note_tracks(midi: MidiFile) -> list[tuple[str,MidiTrack]]:
    found=[]; names=set()
    for i,track in enumerate(midi.tracks):
        name=midi_track_name(track,i)
        if name.lower()=="master": continue
        if any(m.type=="note_on" and m.velocity>0 for m in track):
            if name in names: raise ValueError(f"Duplicate MIDI track name: {name}")
            names.add(name); found.append((name,track))
    if not found: raise ValueError("Canonical MIDI contains no pitched note tracks")
    return found

def load_distance_config(source: Path,stem_names: list[str]) -> dict[str,float]:
    """Read authored per-track distance/placement trims (d_i), not level corrections."""
    mix=read_frontmatter(source).get("mix")
    if not isinstance(mix,dict) or not isinstance(mix.get("distance_gain_db"),dict):
        raise ValueError("MMD frontmatter must declare mix.distance_gain_db")
    gains=mix["distance_gain_db"]
    missing=sorted(set(stem_names)-set(gains)); extra=sorted(set(gains)-set(stem_names))
    if missing or extra: raise ValueError(f"Distance map must match every MIDI note track; missing={missing}, extra={extra}")
    result={}
    for name in stem_names:
        try: value=float(gains[name])
        except (TypeError,ValueError) as exc: raise ValueError(f"Invalid distance gain for {name!r}") from exc
        if not math.isfinite(value) or not -18<=value<=12:
            raise ValueError(f"distance_gain_db for {name!r} must be finite and between -18 and +12 dB")
        result[name]=value
    return result


def calculate_applied_gain_db(anchor_lufs: float,stem_lufs: float,distance_gain_db: float) -> float:
    """g_i = (x_1 - x_i) + d_i; y_i = x_1 + d_i."""
    if not all(math.isfinite(value) for value in (anchor_lufs,stem_lufs,distance_gain_db)):
        raise ValueError("Anchor, stem, and distance levels must all be finite")
    return anchor_lufs-stem_lufs+distance_gain_db

def build_stem_midi(source_midi: MidiFile,target_track: str) -> MidiFile:
    output=MidiFile(
        type=source_midi.type,
        ticks_per_beat=source_midi.ticks_per_beat,
        charset=getattr(source_midi, "charset", "latin1"),
    ); found=False
    for i,track in enumerate(source_midi.tracks):
        name=midi_track_name(track,i)
        if name.lower()=="master" or name==target_track:
            output.tracks.append(MidiTrack(msg.copy(time=msg.time) for msg in track))
            found=found or name==target_track
    if not found: raise ValueError(f"Could not isolate MIDI track {target_track!r}")
    return output

def run_checked(command: list[str],timeout: int=900,input_bytes: bytes|None=None):
    result=subprocess.run(command,check=False,capture_output=True,input=input_bytes,timeout=timeout)
    if result.returncode:
        stderr=result.stderr.decode("utf-8",errors="replace")
        raise RuntimeError(f"Command failed ({result.returncode}): {' '.join(command)}\n{stderr[-3000:]}")
    return result

def decode_float_stereo(path: Path,ffmpeg: str,sample_rate: int) -> np.ndarray:
    r=run_checked([ffmpeg,"-hide_banner","-loglevel","error","-i",str(path),"-vn","-ac","2","-ar",str(sample_rate),
                   "-acodec","pcm_f32le","-f","f32le","pipe:1"],300)
    audio=np.frombuffer(r.stdout,dtype="<f4").astype(np.float32,copy=True)
    if not audio.size or audio.size%2 or not np.all(np.isfinite(audio)): raise ValueError(f"Invalid stereo float audio: {path}")
    return audio.reshape(-1,2)

def measure_ebu_r128(path: Path,ffmpeg: str) -> tuple[float,float]:
    r=run_checked([ffmpeg,"-hide_banner","-nostats","-i",str(path),"-filter_complex","ebur128=peak=true","-f","null","-"],300)
    stderr=r.stderr.decode("utf-8",errors="replace")
    vals=re.findall(r"\bI:\s*(-?(?:\d+(?:\.\d*)?|\.\d+|inf))\s+LUFS",stderr)
    peaks=re.findall(r"\bPeak:\s*(-?(?:\d+(?:\.\d*)?|\.\d+|inf))\s+dBFS",stderr)
    if not vals or not peaks: raise ValueError(f"Could not read EBU R128 metrics from {path}")
    return float(vals[-1]),float(peaks[-1])

def dbfs(value: float) -> float: return round(20*math.log10(max(abs(value),1e-12)),3)

def write_float_wav(audio: np.ndarray,path: Path,ffmpeg: str,sample_rate: int) -> None:
    raw=np.ascontiguousarray(audio,dtype="<f4").tobytes()
    run_checked([ffmpeg,"-hide_banner","-loglevel","error","-y","-f","f32le","-ar",str(sample_rate),"-ac","2","-i","pipe:0",
                 "-c:a","pcm_f32le",str(path)],600,raw)

def render(args: argparse.Namespace) -> dict[str,Any]:
    fluidsynth=shutil.which(args.fluidsynth) if "/" not in args.fluidsynth else args.fluidsynth
    ffmpeg=shutil.which(args.ffmpeg) if "/" not in args.ffmpeg else args.ffmpeg
    if not fluidsynth or not Path(fluidsynth).is_file(): raise FileNotFoundError("FluidSynth executable was not found")
    if not ffmpeg or not Path(ffmpeg).is_file(): raise FileNotFoundError("FFmpeg executable was not found")
    if not args.soundfont.is_file(): raise FileNotFoundError(f"SoundFont does not exist: {args.soundfont}")
    midi=MidiFile(args.midi,charset="utf-8"); tracks=note_tracks(midi)
    distance_gains=load_distance_config(args.source,[n for n,_ in tracks])
    mix=np.zeros((0,2),dtype=np.float64); stem_reports=[]
    anchor_track=None; anchor_lufs=None
    with tempfile.TemporaryDirectory(prefix="midi-float-stems-") as temp_name:
        temp_dir=Path(temp_name)
        for index,(name,track) in enumerate(tracks,1):
            stem_mid=temp_dir/f"stem-{index:02d}.mid"; stem_wav=temp_dir/f"stem-{index:02d}.wav"
            build_stem_midi(midi,name).save(stem_mid)
            run_checked([fluidsynth,"-ni","-g",str(args.synth_gain),"-r",str(args.sample_rate),"-O","float","-F",
                         str(stem_wav),str(args.soundfont),str(stem_mid)],900)
            if not stem_wav.is_file() or stem_wav.stat().st_size<=44: raise RuntimeError(f"FluidSynth did not create a float WAV for {name}")
            audio=decode_float_stereo(stem_wav,ffmpeg,args.sample_rate)
            if float(np.max(np.abs(audio)))<=1e-9: raise RuntimeError(f"Stem {name!r} rendered as silence")
            integrated,true_peak=measure_ebu_r128(stem_wav,ffmpeg)
            if not math.isfinite(integrated):
                raise ValueError(f"Stem {name!r} has no finite integrated LUFS measurement")
            if anchor_lufs is None:
                anchor_track=name
                anchor_lufs=integrated
            distance_gain=distance_gains[name]
            level_match_gain=anchor_lufs-integrated
            applied_gain=calculate_applied_gain_db(anchor_lufs,integrated,distance_gain)
            sample_peak=float(np.max(np.abs(audio))); rms=float(np.sqrt(np.mean(np.square(audio,dtype=np.float64))))
            programs=[int(m.program) for m in track if m.type=="program_change"]
            pans=[int(m.value) for m in track if m.type=="control_change" and m.control==10]
            stem_reports.append({
                "track":name,"gm_program_zero_based":programs[0] if programs else None,
                "note_count":sum(1 for m in track if m.type=="note_on" and m.velocity>0),
                "pan_cc10":pans[0] if pans else 64,
                "pre_gain_integrated_lufs":integrated,"pre_gain_true_peak_dbfs":true_peak,
                "pre_gain_rms_dbfs":dbfs(rms),"pre_gain_sample_peak_dbfs":dbfs(sample_peak),
                "pre_gain_crest_factor_db":round(dbfs(sample_peak)-dbfs(rms),3),
                "level_match_gain_db":round(level_match_gain,3),
                "distance_gain_db":distance_gain,
                "applied_gain_db":round(applied_gain,3),
                "post_gain_estimated_integrated_lufs":round(anchor_lufs+distance_gain,3),
                "post_gain_estimated_true_peak_dbfs":round(true_peak+applied_gain,3) if math.isfinite(true_peak) else true_peak,
            })
            if len(audio)>len(mix):
                extended=np.zeros((len(audio),2),dtype=np.float64); extended[:len(mix)]=mix; mix=extended
            mix[:len(audio)]+=audio.astype(np.float64)*(10**(applied_gain/20))
    if not mix.size: raise RuntimeError("No audio stems were mixed")
    write_float_wav(mix.astype(np.float32),args.output_wav,ffmpeg,args.sample_rate)
    mix_lufs,mix_peak=measure_ebu_r128(args.output_wav,ffmpeg)
    mix_rms=float(np.sqrt(np.mean(np.square(mix,dtype=np.float64)))); mix_sample_peak=float(np.max(np.abs(mix)))
    report={
        "status":"success",
        "method":"one FluidSynth float32 render per MIDI note track; EBU R128 stem metering; match each stem to the first note track's measured LUFS, then apply the MMD-authored distance trim; float64 sum; float32 premaster WAV",
        "source_file":args.source.name,"source_sha256":hashlib.sha256(args.source.read_bytes()).hexdigest(),
        "midi_sha256":hashlib.sha256(args.midi.read_bytes()).hexdigest(),"soundfont":args.soundfont.name,
        "soundfont_sha256":hashlib.sha256(args.soundfont.read_bytes()).hexdigest(),"sample_rate_hz":args.sample_rate,
        "channels":2,"stem_count":len(stem_reports),
        "level_reference":{"track":anchor_track,"integrated_loudness_lufs":anchor_lufs,"selection":"first MIDI note track"},
        "distance_gain_db":distance_gains,"stems":stem_reports,
        "premaster_mix":{"integrated_loudness_lufs":mix_lufs,"true_peak_dbfs":mix_peak,"rms_dbfs":dbfs(mix_rms),
                         "sample_peak_dbfs":dbfs(mix_sample_peak),"duration_seconds":round(len(mix)/args.sample_rate,3),
                         "format":"32-bit float WAV"},
        "mastering":{"performed_here":False,"next_stage":"constant-gain EBU R128 normalization and true-peak ceiling in build.py; final 16-bit FLAC with triangular dither"},
    }
    args.output_wav.with_name("stem_mix_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return report

def main() -> int:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--midi",type=Path,required=True); p.add_argument("--source",type=Path,required=True)
    p.add_argument("--soundfont",type=Path,required=True); p.add_argument("--output-wav",type=Path,required=True)
    p.add_argument("--sample-rate",type=int,default=48000); p.add_argument("--synth-gain",type=float,default=0.90)
    p.add_argument("--fluidsynth",default="fluidsynth"); p.add_argument("--ffmpeg",default="ffmpeg")
    args=p.parse_args()
    if not 8000<=args.sample_rate<=192000: p.error("--sample-rate must be between 8000 and 192000")
    report=render(args)
    print(json.dumps({"status":report["status"],"stem_count":report["stem_count"],
                      "premaster_mix":report["premaster_mix"],"report":"stem_mix_report.json"},ensure_ascii=False,indent=2))
    return 0

if __name__=="__main__": raise SystemExit(main())
