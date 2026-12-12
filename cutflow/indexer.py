from __future__ import annotations
import argparse, json, math, os, re, subprocess, tempfile
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    import sys as _sys
    _sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cutflow.utils import ensure_dir, ffmpeg, ffprobe, probe, video_stream, audio_stream, duration_s, display_size, safe_media_path, dump_json, load_json, run

def _run(cmd: list[str], max_chars: int = 200000) -> str:
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (p.stderr or "") + "\n" + (p.stdout or "")
    if len(out) > max_chars:
        out = out[:max_chars//2] + "\n...[trimmed]...\n" + out[-max_chars//2:]
    return out

def _parse_silences(text: str) -> list[dict]:
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", text)]
    ends = []
    for m in re.finditer(r"silence_end: ([0-9.]+)", text):
        ends.append(float(m.group(1)))
    out = []
    for i in range(min(len(starts), len(ends))):
        if ends[i] > starts[i]:
            out.append({"start": starts[i], "end": ends[i], "duration": ends[i]-starts[i]})
    # dangling start
    if len(starts) > len(ends):
        out.append({"start": starts[-1], "end": None, "duration": None})
    return out

def _parse_astats_rms(text: str) -> list[float]:
    # astats per-frame/channel gives many RMS values; sample coarse by collecting and downsampling
    vals = [float(x) for x in re.findall(r"RMS level dB:\s*(-?[0-9.inf]+)", text)]
    clean = []
    for v in vals:
        if math.isinf(v) or math.isnan(v):
            clean.append(-60.0)
        else:
            clean.append(v)
    return clean

def _parse_scene_times(text: str) -> list[float]:
    # scdet or showinfo pts_time with scene score; easier use select='gt(scene,0.25)',showinfo
    times = [float(x) for x in re.findall(r"pts_time:([0-9.]+)", text)]
    return times

def _sample_signalstats(src: Path, dur: float, points: int = 20) -> list[dict]:
    # Sample frames at intervals using framestep-like seeks to bound RAM; extract YAVG/lavfi.signalstats.YDIF
    pts = [min(dur - 0.05, max(0.0, dur * i / max(1, points-1))) for i in range(points)]
    rows = []
    for t in pts:
        cmd = [ffmpeg(), "-v", "info", "-ss", f"{max(0,t-0.5):.3f}", "-i", str(src), "-ss", "0.5", "-frames:v", "1",
               "-vf", "signalstats,metadata=print:file=-", "-f", "null", "-"]
        out = _run(cmd)
        yavg = re.search(r"lavfi\.signalstats\.YAVG=([0-9.]+)", out)
        ydif = re.search(r"lavfi\.signalstats\.YDIF=([0-9.]+)", out)
        rows.append({"t": round(t,3), "yavg": float(yavg.group(1)) if yavg else None, "ydif": float(ydif.group(1)) if ydif else None})
    return rows

def _motion_profile(src: Path, dur: float, short: bool) -> tuple[list[dict], list[float]]:
    # Use select scene changes + sampled signalstats as cheap motion proxy
    # scene changes
    scene_cmd = [ffmpeg(), "-v", "info", "-i", str(src), "-vf", "select='gt(scene,0.30)',showinfo", "-f", "null", "-"]
    scene_out = _run(scene_cmd)
    scene_times = _parse_scene_times(scene_out)
    samples = _sample_signalstats(src, dur, points=min(60, max(20, int(dur*10))) if short else 12)
    return samples, scene_times

def _energy_profile(src: Path, dur: float) -> list[dict]:
    # Sample RMS at ~1s intervals (bounded), works for long files without huge logs
    points = min(120, max(12, int(dur)))  # cap samples
    rows = []
    for i in range(points):
        t = min(dur - 0.2, dur * i / max(1, points-1))
        cmd = [ffmpeg(), "-v", "info", "-ss", f"{max(0,t):.2f}", "-t", "0.4", "-i", str(src),
               "-af", "astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-", "-f", "null", "-"]
        out = _run(cmd, max_chars=20000)
        m = re.search(r"lavfi\.astats\.Overall\.RMS_level=(-?[0-9.infNaN]+)", out)
        if m:
            try:
                fv = float(m.group(1))
                if math.isinf(fv) or math.isnan(fv): fv = -60.0
            except Exception:
                fv = -60.0
            rows.append({"t": round(t,3), "rms_db": round(fv,3)})
    return rows

def _speech_nodes(src: Path, dur: float) -> tuple[list[dict], str]:
    # try faster-whisper; fallback empty
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except Exception:
        return [], "none"
    # fast CPU default: base for long videos (>15 min) unless overridden
    default_model = "small"
    if dur > 900:
        default_model = "base"
    model_name = os.environ.get("CUTFLOW_WHISPER_MODEL", default_model)
    try:
        model = WhisperModel(model_name, device="cpu", compute_type="int8")
        # decode via ffmpeg to avoid PyAV version incompat issues
        import numpy as _np, subprocess as _sp, tempfile as _tf, os as _os
        tmpwav = _tf.NamedTemporaryFile(suffix='.wav', delete=False)
        tmpwav.close()
        try:
            _sp.run([ffmpeg(), '-y', '-v', 'error', '-i', str(src), '-vn', '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', tmpwav.name], capture_output=True, text=True)
            audio = _np.fromfile(tmpwav.name, dtype=_np.int16)[44:].astype(_np.float32) / 32768.0
        finally:
            try: _os.unlink(tmpwav.name)
            except Exception: pass
        segments, _info = model.transcribe(audio, vad_filter=True)
        nodes = []
        for seg in segments:
            text = (seg.text or "").strip()
            if not text: continue
            d = max(0.01, float(seg.end) - float(seg.start))
            wps = len(text.split()) / d
            energy = "hype" if wps >= 3.2 else ("conversational" if wps >= 1.8 else "quiet")
            nodes.append({"start": round(float(seg.start),3), "end": round(float(seg.end),3), "text": text, "words_per_sec": round(wps,2), "energy_level": energy})
        return nodes, model_name
    except Exception as e:
        return [], f"error:{type(e).__name__}" 

def _thumb_paths(src: Path, out_dir: Path, times: list[float], prefix: str) -> list[str]:
    out = []
    for i,t in enumerate(times):
        p = out_dir / f"{prefix}_{i}.jpg"
        cmd = [ffmpeg(), "-y", "-v", "error", "-ss", f"{max(0,t-0.8):.3f}", "-i", str(src), "-ss", "0.8", "-frames:v", "1", "-vf", "scale=320:-2", str(p)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0 and p.exists():
            out.append(str(p))
    return out

def _safe_zone_grid(in_path: Path, out_path: Path) -> None:
    # subtle thirds + 9:16 safe-zone guide
    vf = "drawgrid=w=iw/3:h=ih/3:t=1:c=white@0.18,drawbox=x=iw*0.2:y=ih*0.05:w=iw*0.6:h=ih*0.9:color=yellow@0.25:t=2"
    cmd = [ffmpeg(), "-y", "-v", "error", "-i", str(in_path), "-vf", vf, "-frames:v", "1", str(out_path)]
    subprocess.run(cmd, capture_output=True, text=True)

def _composite_strip(frames: list[Path], out: Path) -> None:
    # hstack 3 images
    if len(frames) == 1:
        import shutil; shutil.copyfile(frames[0], out); return
    inputs = []
    for f in frames: inputs += ["-i", str(f)]
    n = len(frames)
    filter = "".join([f"[{i}:v]scale=320:-2:force_original_aspect_ratio=decrease,pad=320:180:(ow-iw)/2:(oh-ih)/2[v{i}];" for i in range(n)])
    filter += "".join([f"[v{i}]" for i in range(n)]) + f"hstack=inputs={n}[v]"
    cmd = [ffmpeg(), "-y", "-v", "error", *inputs, "-filter_complex", filter, "-map", "[v]", str(out)]
    subprocess.run(cmd, capture_output=True, text=True)

def index_media(source: str | Path, out_json: str | Path, thumbs_dir: str | Path | None = None) -> dict:
    src = safe_media_path(source)
    info = probe(src)
    vs = video_stream(info)
    au = audio_stream(info)
    dur = duration_s(info, vs)
    short = dur <= 60.0
    mode = "short_fine" if short else "long_stream"
    out_json = Path(out_json)
    ensure_dir(out_json.parent)
    tdir = ensure_dir(Path(thumbs_dir) if thumbs_dir else out_json.with_suffix(".thumbs"))

    # silence / dead air
    sil_out = _run([ffmpeg(), "-v", "info", "-i", str(src), "-af", "silencedetect=noise=-30dB:d=0.35", "-f", "null", "-"])
    silences = _parse_silences(sil_out)

    # energy
    energy = _energy_profile(src, dur) if au else []
    energy_avg = (sum(e["rms_db"] for e in energy)/len(energy)) if energy else -35.0

    # motion / scenes
    samples, scene_times = _motion_profile(src, dur, short)

    # speech nodes (chunked by whisper internal VAD)
    speech, whisper_model = _speech_nodes(src, dur)

    nodes = []
    nid = 0
    def add_node(**kw):
        nonlocal nid
        nid += 1
        base = {"node_id": f"n{nid:04d}", "source_file": str(src)}
        base.update(kw)
        nodes.append(base)

    # build nodes from scene cuts / windows
    cut_points = [0.0] + [t for t in scene_times if 0.2 < t < dur-0.2] + [dur]
    cut_points = sorted(set(round(x,3) for x in cut_points))
    # if too few cuts for long video, create windows
    if not short and len(cut_points) < 4:
        step = 30.0
        cut_points = [round(min(dur, i*step),3) for i in range(int(dur//step)+1)]
        if cut_points[-1] < dur: cut_points.append(round(dur,3))
    # short clip: ensure fine windows if no scene cuts
    if short and len(cut_points) < 3:
        step = max(1.0, dur/4)
        cut_points = [round(min(dur, i*step),3) for i in range(int(math.ceil(dur/step))+1)]
        if cut_points[-1] != round(dur,3): cut_points.append(round(dur,3))

    # motion lookup
    def motion_at(t0,t1):
        vals = [s["ydif"] for s in samples if s.get("ydif") is not None and t0-0.5 <= s["t"] <= t1+0.5]
        if not vals: return 0.0
        return float(sum(vals)/len(vals))

    def energy_at(t0,t1):
        vals = [e["rms_db"] for e in energy if t0-1.0 <= e["t"] <= t1+1.0]
        if not vals: return energy_avg
        return float(sum(vals)/len(vals))

    for i in range(len(cut_points)-1):
        t0,t1 = cut_points[i], cut_points[i+1]
        if t1 - t0 < 0.15: continue
        ms = motion_at(t0,t1)
        ae = energy_at(t0,t1)
        # peak impact ts (for short clips / any node) - use max ydif sample in window, else midpoint
        win = [s for s in samples if s.get("ydif") is not None and t0 <= s["t"] <= t1]
        peak = max(win, key=lambda x: x["ydif"])["t"] if win else (t0+t1)/2
        # classify
        node_type = "motion_flow"
        if ae <= -45 and ms < 2.0:
            node_type = "dead_air"
        if ms >= 8.0 or (short and ms >= max(4.0, (sum((s.get('ydif') or 0) for s in samples)/max(1,len(samples))) * 1.3)):
            node_type = "impact_shot" if short else "broll_action"
        if ae >= -20 and ms >= 4.0:
            node_type = "highlight"
        # attach speech
        texts = [sp["text"] for sp in speech if not (sp["end"] < t0 or sp["start"] > t1)]
        sp_nodes = [sp for sp in speech if not (sp["end"] < t0 or sp["start"] > t1)]
        if texts:
            node_type = "dialogue" if node_type not in ("highlight",) else node_type
        transcript = " ".join(texts).strip()
        wps = (sum(s["words_per_sec"] for s in sp_nodes)/len(sp_nodes)) if sp_nodes else None
        speak_energy = sp_nodes[0]["energy_level"] if sp_nodes else ("hype" if ae > -18 else ("conversational" if ae > -30 else "quiet"))
        thumb = None
        if short or node_type in ("impact_shot","highlight","broll_action"):
            tp = tdir / f"node_{i:03d}.jpg"
            cmd = [ffmpeg(), "-y", "-v", "error", "-ss", f"{max(0,peak-0.5):.3f}", "-i", str(src), "-ss", "0.5", "-frames:v", "1", "-vf", "scale=320:-2", str(tp)]
            subprocess.run(cmd, capture_output=True, text=True)
            if tp.exists(): thumb = str(tp)
        add_node(start=round(t0,3), end=round(t1,3), duration=round(t1-t0,3), node_type=node_type,
                 peak_impact_ts=round(float(peak),3), motion_score=round(ms,3), audio_energy_db=round(ae,3),
                 transcript=transcript, words_per_sec=(round(wps,2) if wps else None), energy_level=speak_energy,
                 thumb_path=thumb)

    # mark dead air from silences
    for s in silences:
        if s["end"] is None or (s["end"]-s["start"]) < 0.5: continue
        add_node(start=round(s["start"],3), end=round(s["end"],3), duration=round(s["end"]-s["start"],3),
                 node_type="dead_air", peak_impact_ts=round(s["start"],3), motion_score=0.0,
                 audio_energy_db=-60.0, transcript="", words_per_sec=0.0, energy_level="quiet", thumb_path=None)

    nodes.sort(key=lambda n: (n["start"], n["end"]))

    # micro filmstrip for short clips
    filmstrip = []
    if short:
        peak_node = max([n for n in nodes if n["node_type"] != "dead_air"], key=lambda n: (n["motion_score"], n["audio_energy_db"]), default=None)
        peak_ts = peak_node["peak_impact_ts"] if peak_node else dur/2
        times = [min(dur-0.05, max(0.05, x)) for x in [0.1, peak_ts, max(0.1, dur-0.1)]]
        frames = []
        for idx, t in enumerate(times):
            raw = tdir / f"film_{idx}.jpg"
            cmd = [ffmpeg(), "-y", "-v", "error", "-ss", f"{max(0,t-0.5):.3f}", "-i", str(src), "-ss", "0.5", "-frames:v", "1", "-vf", "scale=320:-2", str(raw)]
            subprocess.run(cmd, capture_output=True, text=True)
            if raw.exists():
                grid = tdir / f"film_{idx}_grid.jpg"
                _safe_zone_grid(raw, grid)
                frames.append(grid if grid.exists() else raw)
        strip = tdir / "micro_filmstrip.jpg"
        if frames:
            _composite_strip(frames, strip)
            if strip.exists(): filmstrip = [str(strip)]

    # sensitive flags (speech + visual heuristics)
    try:
        from cutflow.privacy_blur import scan_sensitive_moments
        sensitive_flags = scan_sensitive_moments(src, transcript_segments=speech)
    except Exception:
        sensitive_flags = []
    # policy/copyright flags
    try:
        from cutflow.policy_guard import scan_policy_and_copyright
        policy = scan_policy_and_copyright({"nodes": nodes}, transcript_segments=speech)
        copyright_music_flags = policy.get("copyright_music_flags", [])
        platform_policy_flags = policy.get("platform_policy_flags", [])
    except Exception:
        copyright_music_flags, platform_policy_flags = [], []

    dom = {
        "version": "1.2",
        "sensitive_flags": sensitive_flags,
        "copyright_music_flags": copyright_music_flags,
        "platform_policy_flags": platform_policy_flags,
        "source": {"path": str(src), "duration_s": round(dur,3), "width": display_size(vs)[0], "height": display_size(vs)[1], "mode": mode},
        "summary": {"nodes": len(nodes), "scene_cuts": len(scene_times), "silences": len(silences), "speech_segments": len(speech), "whisper_model": whisper_model, "avg_audio_db": round(energy_avg,3)},
        "filmstrip": filmstrip,
        "nodes": nodes,
    }
    dump_json(out_json, dom)
    return dom

def query_dom(dom_path: str | Path, node_type: str | None = None, keyword: str | None = None,
              min_motion: float | None = None, min_energy: float | None = None,
              t_start: float | None = None, t_end: float | None = None, limit: int = 50) -> list[dict]:
    dom = load_json(Path(dom_path))
    out = []
    kw = (keyword or "").lower().strip()
    for n in dom.get("nodes", []):
        if node_type and n.get("node_type") != node_type: continue
        if kw and kw not in (n.get("transcript","" ).lower()) and kw not in n.get("node_type",""): continue
        if min_motion is not None and float(n.get("motion_score",0)) < min_motion: continue
        if min_energy is not None and float(n.get("audio_energy_db",-999)) < min_energy: continue
        if t_start is not None and float(n.get("end",0)) < t_start: continue
        if t_end is not None and float(n.get("start",0)) > t_end: continue
        out.append(n)
        if len(out) >= limit: break
    return out

def _frame_telemetry(image_path: Path) -> dict:
    # numeric framing telemetry (no vision model required)
    try:
        from PIL import ImageStat, Image
        import numpy as np
        img = Image.open(image_path).convert("L")
        arr = np.asarray(img, dtype=np.float32)
        h, w = arr.shape
        # subject proxy: brightest/moving-interest fallback = center-weighted brightness mass
        ys, xs = np.indices(arr.shape)
        weights = np.clip(arr - arr.mean(), 0, None) + 1.0
        total = float(weights.sum())
        cx = float((xs * weights).sum() / total) / max(1, w)
        cy = float((ys * weights).sum() / total) / max(1, h)
        # edge clip risk if mass near edges
        edge_clip_risk = bool(cx < 0.12 or cx > 0.88 or cy < 0.10 or cy > 0.90)
        # subject present ratio proxy: contrast/energy in center region
        ch0, ch1 = int(h*0.2), int(h*0.8); cw0, cw1 = int(w*0.2), int(w*0.8)
        center = arr[ch0:ch1, cw0:cw1]
        subject_present_ratio = float(min(1.0, (center.std() / 64.0)))
        return {"center_x_pct": round(cx*100,2), "center_y_pct": round(cy*100,2), "edge_clip_risk": edge_clip_risk, "subject_present_ratio": round(subject_present_ratio,3)}
    except Exception:
        return {"center_x_pct": 50.0, "center_y_pct": 50.0, "edge_clip_risk": False, "subject_present_ratio": None}

def peek_frame(source: str | Path, ts: float, out_path: str | Path, mode: str = "single", peak_ts: float | None = None) -> dict:
    src = safe_media_path(source)
    out_path = Path(out_path); ensure_dir(out_path.parent)
    def grab(t: float, dest: Path):
        pre = max(0.0, t - 1.5)
        post = t - pre
        tmp = dest.with_suffix(".raw.jpg")
        cmd = [ffmpeg(), "-y", "-v", "error", "-ss", f"{pre:.3f}", "-i", str(src), "-ss", f"{post:.3f}", "-frames:v", "1", "-vf", "scale=640:-2", str(tmp)]
        subprocess.run(cmd, capture_output=True, text=True)
        if tmp.exists():
            _safe_zone_grid(tmp, dest)
            try: tmp.unlink()
            except Exception: pass
        return dest.exists()
    telemetry = {}
    if mode == "strip":
        t0 = max(0.0, ts)
        t1 = peak_ts if peak_ts is not None else t0 + 0.5
        t2 = t0 + max(0.5, (t1 - t0) * 2)
        frames = []
        for i,t in enumerate([t0,t1,t2]):
            p = out_path.with_suffix(f".{i}.jpg")
            if grab(t,p): frames.append(p)
        if frames:
            _composite_strip(frames, out_path)
            telemetry = _frame_telemetry(out_path)
        for p in out_path.parent.glob(out_path.stem + ".*.jpg"):
            try: p.unlink()
            except Exception: pass
        return {"out": str(out_path), "mode": "strip", "timestamps": [t0,t1,t2], **telemetry}
    else:
        ok = grab(ts, out_path)
        if ok and out_path.exists():
            telemetry = _frame_telemetry(out_path)
        return {"out": str(out_path), "mode": "single", "timestamp": ts, "ok": ok, **telemetry}

def main():
    ap = argparse.ArgumentParser(description="Video DOM indexer/query/peek")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("index")
    p.add_argument("source", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--thumbs-dir", type=Path, default=None)
    q = sub.add_parser("query")
    q.add_argument("dom", type=Path)
    q.add_argument("--type", default=None)
    q.add_argument("--keyword", default=None)
    q.add_argument("--min-motion", type=float, default=None)
    q.add_argument("--min-energy", type=float, default=None)
    q.add_argument("--t-start", type=float, default=None)
    q.add_argument("--t-end", type=float, default=None)
    q.add_argument("--limit", type=int, default=50)
    k = sub.add_parser("peek")
    k.add_argument("source", type=Path)
    k.add_argument("--ts", type=float, required=True)
    k.add_argument("--out", type=Path, required=True)
    k.add_argument("--mode", choices=["single","strip"], default="single")
    k.add_argument("--peak-ts", type=float, default=None)
    args = ap.parse_args()
    if args.cmd == "index":
        dom = index_media(args.source, args.out, thumbs_dir=args.thumbs_dir)
        print(json.dumps({"out": str(args.out), "nodes": len(dom["nodes"]), "mode": dom["source"]["mode"]}, ensure_ascii=False))
    elif args.cmd == "query":
        res = query_dom(args.dom, node_type=args.type, keyword=args.keyword, min_motion=args.min_motion, min_energy=args.min_energy, t_start=args.t_start, t_end=args.t_end, limit=args.limit)
        print(json.dumps({"count": len(res), "nodes": res}, ensure_ascii=False))
    elif args.cmd == "peek":
        res = peek_frame(args.source, args.ts, args.out, mode=args.mode, peak_ts=args.peak_ts)
        print(json.dumps(res, ensure_ascii=False))

if __name__ == "__main__":
    main()
