# cutflow v2.0 — Architecture Audit & Re-Architecture Blueprint

Status: **historical — written as the Phase A approval gate; v2.0.0 has since shipped.**
Repo: `F:\amv-studio-team-repo` @ `25e8394` (clean tree)
Baseline frozen as v1.4.2. This document is the approval gate before implementation.

---

## 0. Verdict

`cutflow` is a strong **indexing and planning toolkit** wrapped around a weak **renderer**.

The good parts are real and should survive: `indexer.py` (bounded-memory Video DOM), `vlog_cut.py` (silence trim, retake dedupe, budget selection, speech snapping), `policy_guard.py`, `privacy_blur.py`, `inspect_output.py`, and the procedural SFX generator.

The render core is a demo, not a renderer:

- It **does not implement transitions**. Every named "dissolve / wipe / whip" is an entry effect on the *new* clip, applied after a hard `concat`. Most are `fade=t=in`, i.e. a flash from black.
- It **does not use libass even though libass is installed**. A doctor parser bug falsely reports `subtitles` and `xfade` as missing. That false negative caused the entire colorkey/PNG-caption detour, which is the direct cause of the black halo.
- It **hardcodes a gym title** (`RAW GYM WORKOUT`) into every 9:16 render.
- It **has no audio craft**: no J/L cuts, no loudness normalization, no ducking, no limiter.
- It **does not do face-aware crop**. `vision.py` is entirely unwired, and `mediapipe`/`rembg`/`cv2` are not installed.
- It **re-encodes video up to three times** to append a 3.5 s slate, on a CPU that does 1080p at ~0.72× realtime.

The "AI slop" look is not a taste problem. It is traceable to specific lines. Section 4 maps every visible defect to code.

---

## 1. Runtime reality (measured, not assumed)

| Capability | Result | Evidence |
|---|---|---|
| FFmpeg | 9.1-full_build (gyan.dev) | `ffmpeg -version` |
| `libass` (`ass`, `subtitles`) | **Works** | `ffmpeg -vf ass=test.ass -f null -` → rc 0 |
| `xfade` | **Works** | 2-input fade test → rc 0 |
| `alphamerge`, `maskedmerge` | Works | filter test → rc 0 |
| `overlay` with PNG alpha | Works | RGBA PNG composited → rc 0 |
| `qtrle -pix_fmt argb` | Works | alpha MOV encode → rc 0 |
| `loudnorm`, `ebur128`, `sidechaincompress` | Works | filter run → rc 0 |
| `h264_nvenc` | **Fails** | `-40` / "Could not open encoder before EOF" |
| `h264_qsv` | **Fails** | `-1313558101` |
| `h264_amf` | **Fails** | `-1313558101` |
| `libx264` | Works | all renders |
| GPU | GTX 750 Ti, 2 GB, driver 581.80 | `nvidia-smi` |
| CPU | i5-3470, 4 cores / 4 threads | `Win32_Processor` |
| Disk | F: 33.2 GB free, C: 6.7 GB free | `Get-PSDrive` |
| `faster-whisper` | 1.2.1 | import |
| `demucs` | 4.1.0 | import |
| `Pillow` / `numpy` / `scipy` / `librosa` | 12.3.0 / 2.2.6 / 1.17.0 / 1.0.1 | import |
| `rembg` / `mediapipe` / `cv2` | **Missing** | import |

Encode speed, 10 s of source:

| Output | Preset | Time | Real-time factor |
|---|---|---|---|
| 854×480 | veryfast | 1.52 s | 0.15× |
| 1080×1920 | veryfast | 7.19 s | 0.72× |
| 1080×1920 | ultrafast | 2.58 s | 0.26× |

Consequences:

1. **"NVENC" cannot be pillar one on this machine.** The GTX 750 Ti on driver 581.80 fails every `h264_nvenc` invocation tested (default, `p1`, `constqp`). Treat hardware encode as unavailable here and capability-gated elsewhere; v2.0 must be designed for `libx264`.
2. A 12-minute 1080p master costs ~9 minutes of pure encode. The current path pays the batch encode plus up to two slate re-encodes (and one more if the concat copy falls back), so ~18–27 minutes. v2 must encode **once** and stream-copy the rest.
3. `yuva420p` is **8-bit 4:2:0 + alpha**, not "32-bit RGBA". For true 32-bit alpha use `argb`/`rgba` (`qtrle` is lossless and available) or `yuva444p10le` if 10-bit is needed. Prescribe the correct format.

---

## 2. Doctor bug: the root of the subtitle failure

`cutflow/doctor.py:30-45` parses `ffmpeg -filters` like this:

```python
parts = line.split()
if len(parts) >= 2 and len(parts[0]) >= 3:
    names.add(parts[1])
```

FFmpeg's filter list begins with a **2-character flag column**:

```
 T. xfade            VV->V
 .. subtitles        V->V
 TS overlay          VV->V
```

`len(parts[0]) >= 3` discards `T.` and `..`, so most filters — including `xfade` and `subtitles` — are never recorded. `doctor` then prints:

```
hint: FFmpeg build missing 'subtitles' filter (libass)
hint: FFmpeg build missing 'xfade' filter
```

Both are false. Direct execution of `ass`, `subtitles`, and `xfade` all return 0.

This one bug cascaded into:

- a "libass-free" caption fallback,
- an opaque-black PNG overlay,
- `colorkey=black` compositing,
- dark fringes around every caption.

Fix the parser, and the reason for the fallback disappears.

`render_edit._has_subtitles_filter()` uses a different (correct) test, `'subtitles' in out.split()`, so the burn-in path itself works. The fallback block is effectively dead — and if it ever ran, it would crash with `NameError` because `render_caption_png` is never imported. The `except Exception` hides it.

---

## 3. Module audit (all 22 modules + MCP)

Legend: **E** = executed in a real pipeline, **P** = partial / conditionally executed, **D** = dead or unwired.

| Module | LOC | Status | Findings |
|---|---:|---|---|
| `__init__.py` | 1 | — | Package marker |
| `analyze_beats.py` | 190 | E | Used by `render_edit`, CLI, MCP. Demucs drum-stem path is real. Keep. |
| `cli.py` | 291 | E | 20 subcommands, all dispatched by rewriting `sys.argv` and calling module `main()`. Duplicated argument definitions, untestable, two sources of truth. Rebuild. |
| `color_grade.py` | 101 | E | `grade_filter` used by `render_edit`; LUT generation used by CLI. Keep, fold into core. |
| `curate_clips.py` | 215 | E | `curate` used by `render_edit`; contact sheet used by MCP/CI. `_trim_static_edges` (L127) dead. |
| `doctor.py` | 99 | E | Correct intent, broken filter parser (§2). No encoder check at all, and it advertises a `playwright` "HTML motion-graphics bridge" that no code uses. Fix. |
| `generate_demo_assets.py` | 89 | E | CI fixture only. Keep. |
| `indexer.py` | 384 | E | Best module in the repo. Video DOM, chunked VAD, policy scan wired. `_parse_astats_rms` (L33), `_thumb_paths` (L126) dead. |
| `inspect_output.py` | 212 | E | QA heuristics; false-positive on dark intros (known). Keep, tighten thresholds, add loudness. |
| `longform.py` | 203 | E | The actual vlog renderer. Correct hybrid seek. But: ignores `--resolution`, has no transitions/captions/grade/audio craft, re-encodes for slates, `_append_slate` silently copies on failure, `clips` param unused. |
| `motion_graphics.py` | 337 | P | Only `render_title_slate_video` is wired (longform). `render_caption_png` is test-only and referenced-but-not-imported in `render_edit`. `render_subtitle_overlay_video` is the colorkey source. `overlay_filter`, `make_lower_third`, `make_title_card`, `make_callout`, `make_progress_bar` reachable only via module CLI. ~200 lines of demo surface. |
| `plan_edit.py` | 186 | E | Produces a plausible timeline, but the plan format has **no `src_in`**, and the transitions it emits are the fake entry effects. `_act_for_progress` etc. are good bones. |
| `policy_guard.py` | 65 | E | Wired through `indexer`. Keep. |
| `privacy_blur.py` | 187 | E | Wired through CLI/MCP/indexer. Keep. |
| `render_edit.py` | 510 | E | The core defect surface. See §4. |
| `sfx_engine.py` | 149 | P | `build_sfx_timeline` and generator functions are used; `make_pulse_bed` (L161) dead. Mono int16 output, no limiter. |
| `stems.py` | 64 | P | `separate_stems` used; `separate_windows` (L49) is a v1.4.1 feature that is **not reachable** from CLI, MCP, or the renderer. |
| `subtitles.py` | 189 | P | `transcribe`, `segments_to_ass`, `srt_to_segments` are good. `render_eye_comfort_overlay` is the colorkey path. ASS style is basic. |
| `utils.py` | 143 | E | Foundation. `detect_best_encoder` is correct in intent but returns args that break NVENC downstream (§4.9). `eprint`, `clamp`, `run_ffmpeg`, `run_ffprobe` unused. |
| `vfx_engine.py` | 76 | D | A data graveyard. `TRANSITIONS` xfade strings are never used; `render_edit` has its own `TRANSITION_ENTRY`. `SPEED_RAMPS`, `LAYOUTS`, `get_preset`, `list_presets` unused outside tests/CLI. Only `FILTERS` is partially read. |
| `vision.py` | 77 | D | Entire module unreachable. `detect_face_center` only called by its own `main()`. README claims face-aware crop; there is none. |
| `vlog_cut.py` | 248 | E | Real pipeline logic. Keep. |
| `mcp_server.py` | ~260 | P | 20 thin wrappers; **no `longform`, no `vlog`, no `jumpcut`**. The flagship 5–12 minute pipeline is not exposed over MCP. |

Totals: **~4,105 LOC in `cutflow/` + ~260 in MCP**, 5 unit-test files. CI has a render smoke test, but it asserts metadata and black/freeze heuristics only — no pixel, safe-area, or loudness assertion.

Functions never imported anywhere (AST + text search):

```
curate_clips._trim_static_edges
indexer._parse_astats_rms
indexer._thumb_paths
motion_graphics.overlay_filter
motion_graphics.render_caption_png        (referenced in render_edit, not imported)
privacy_blur._blur_filter                 (never called; duplicated inline)
sfx_engine.make_pulse_bed
stems.separate_windows
utils.clamp
utils.eprint
utils.run_ffmpeg
utils.run_ffprobe
vision.*                                  (whole module)
```

`mcp_server` "never imported" hits are false positives: FastMCP registers by decorator.

---

## 4. Defect ledger — every visible slop symptom has a line number

### 4.1 Hardcoded gym title in every vertical render

`cutflow/render_edit.py:392-397`

```python
if aspect == '9:16':
    hook_title_path = Path(workdir) / 'hook_title.png'
    _make_hook_title('RAW GYM WORKOUT', hook_title_path, W, H)
```

Every 9:16 edit gets "RAW GYM WORKOUT" for 2.5 s. This is leftover demo code. It is not gated by clip content, plan, or CLI input.

**Fix:** delete. A hook title must come from the plan (`hook_text`), or not exist.

### 4.2 Transitions are entry effects, not transitions

`render_edit.py:64-78` and `:321-327`

```python
"dissolve":     lambda: "fade=t=in:st=0:d=0.20",
"wipe_circle":  lambda: "fade=t=in:st=0:d=0.18",
"slide_push":   lambda: "fade=t=in:st=0:d=0.12",
```

Clips are joined with `concat` (hard cut). The "transition" is then applied to the incoming clip. A dissolve is a fade from black; a whip is a 3-frame `tblend`. The real `xfade` presets in `vfx_engine.TRANSITIONS` are never called.

Also: `zoom_crash_in` is a white `drawbox` flash, not a zoom. `dissolve`, `wipe_circle`, and `slide_push` are all the same fade-from-black, only with 0.12–0.20 s durations.

**Fix:** one transition implementation on the assembled pair (`xfade`), duration 0.12–0.25 s, applied only where planned. Delete `TRANSITION_ENTRY`.

### 4.3 Silent no-op options

`render_edit.py:204` accepts any name in `FILTERS`, then `:361-371` only implements `SIMPLE_VFX`, `halation_glow`, and `radial_focus_blur`. Anything else in `FILTERS` is accepted and silently ignored.

`SIMPLE_VFX["vertical_bg_blur"] = None` (L88), so `--vfx vertical_bg_blur` validates and does nothing. The README sells vertical background blur for Shorts.

`radial_focus_blur` has a special branch at L369 that is **unreachable** because `vf = SIMPLE_VFX.get("radial_focus_blur")` is truthy at L366.

**Fix:** validation must equal implementation. One registry; no `None` placeholders; no unreachable branches.

### 4.4 Colorkey halo

`motion_graphics.py:109-183` renders captions onto an **opaque black** canvas:

```python
bg = Image.new("RGBA", (width, height), (0,0,0,255))
Image.alpha_composite(bg, pill).convert("RGB").save(cap)
```

The docstring tells the caller to `colorkey=black`. A pill with alpha 210 composited on black produces RGB ≈ (12,14,19), not pure black. The 4:2:0 chroma subsampling smears those values further. `colorkey` keys only exact/near-exact black, so the pill edge and the anti-aliased glyph edge survive as a dark fringe.

**Fix:** never key. Keep alpha:
- captions: `ass=` (libass, real alpha, resolution-independent); or
- graphics: `qtrle -pix_fmt argb` (or PNG with alpha) + `overlay=format=auto`.

Delete `render_subtitle_overlay_video` and the colorkey advice.

### 4.5 No audio editing

- The video timeline is cut; the audio is a single pre-mixed track (`--audio`). Cuts happen *under* continuous audio.
- No J-cut / L-cut. No overlap. No room tone.
- No `loudnorm`, `ebur128`, or `acrossfade` anywhere in the repo (verified by grep). Output loudness is whatever the source was.
- No ducking in the edit path. `sidechaincompress` exists only inside the separate `voice_audio` BGM tool, not in `render_edit` or `longform`.
- SFX are `amix`-ed at 0.85 with no ducking and no limiter (`render_edit.py:433-435`).
- `afade` in/out only (`:454`).

This is the single biggest reason the edits feel mechanical: image cuts on the beat, but no audio lead/lag, no sound design under the cut, no consistent level.

### 4.6 No punch-ins, only wobble

`render_edit.py:312-319` computes a sine/cosine `x`/`y` shake and a zoom pulse on **every** segment. That is the "floating camera" amateur look. There is no deliberate 100% ↔ 108% punch-in held for a whole shot.

### 4.7 Plan in-points are lost

`plan_edit.py:121-133` emits `t`, `dur`, `clip_path`, `speed_ramp`, `act` — but no `src_in`.

- `render_edit.py:225-233` only reads the fields above, then center-samples each source (`:284-286`).
- `longform.py:188` reads `row.get("src_in", 0.0)`, which is always `0.0` for planner output.

So a plan-driven long-form render starts **every** segment at source 0:00. The 12-minute vlog escaped this only because it used a hand-built segments list, not a plan.

### 4.8 Long-form ignores `--resolution`

`longform.py:69-78`:

```python
if aspect == "9:16": ...
elif aspect == "1:1": ...
elif resolution == "source": ...
else: W, H = 1920, 1080
```

`--resolution 854x480` is parsed, documented as "WxH or 'source'", and silently ignored. The 854×480 outputs are not reproducible through the CLI.

### 4.9 Encoder detection is incompatible with its own output

`utils.detect_best_encoder()` returns `["-c:v", "h264_nvenc"]` with no rate-control args. `longform.py:106` appends `-crf 20` for every encoder. NVENC does not accept `-crf`; it uses `-cq`/`-rc`. On a machine where NVENC works, the batch render would fail, fall back to per-segment, fail again, and exit.

`render_edit.py:451` hardcodes `libx264 -preset veryfast -crf 20` and never calls the detector.

**Fix:** one encoder registry that returns a **complete** argument list including rate control, and one place that uses it.

### 4.10 Silent fallbacks that hide failure

- `render_edit.py:390-391`: `except Exception: caption_png = None` (hides `NameError`).
- `render_edit.py:489-492`: layout failure silently keeps the un-laid-out render.
- `longform.py:157-159`: `_append_slate` failure silently copies the video without the slate.
- `longform.py:207-214`: intro concat failure silently skips the intro (no `else`).
- `render_edit.py:354-357`: grade failure becomes `null`.

Per the project rules, each of these must either succeed or fail loudly. Silent degradation is how the current outputs passed QA while looking wrong.

### 4.11 Duplication

- Scale/crop/pad + `libx264 -preset veryfast -crf 20` appears in `render_edit` (three times), `longform` (four to five times), `motion_graphics` (four times).
- Aspect → dimensions is defined in `render_edit.ASPECTS`, `subtitles` (`playres`), `longform` (`if/elif`), and `vfx_engine` callers.
- Transition/layout data exists in both `vfx_engine.py` and `render_edit.py`.
- CLI re-declares every module's argparse, then rewrites `sys.argv`.

### 4.12 Phantom capabilities (README claims that no code path fulfils)

| Claim | Reality |
|---|---|
| "Face-aware 9:16 smart crop" | `vision.py` is unreachable; `mediapipe`/`rembg`/`cv2` are not installed; `render_edit` always center-crops |
| "Vertical bg blur" for Shorts | `SIMPLE_VFX["vertical_bg_blur"] = None`; accepted and ignored |
| "HTML motion-graphics bridge" | `doctor` checks for `playwright`; no code imports or uses it |
| "25+ named VFX/transition presets" | `vfx_engine` presets are unused; the renderer implements ~6 entry flashes |

Either implement these or remove the claims from `README.md`, `doctor`, and `SKILL.md`. Shipping phantom features is worse than shipping fewer features.

### 4.13 MCP parity gap

`mcp_server.py` exposes montage tools but not `longform`, `vlog`, `jumpcut`, or `stems --two-stems`. The actual production path (5–12 min talking-head) cannot be driven by an agent through MCP. The README's "full-stack video editor" claim is not true at the tool layer.

---

## 5. What v2.0 should be

One rule: **a timeline is the only source of truth, and there is exactly one renderer.**

```
plan / indexer / vlog_cut
        ↓
   timeline.json  (validated)
        ↓
 normalize segments → assemble video → build audio → composite graphics/captions → encode once → QA
```

No module may build its own FFmpeg command for the final output. Modules may produce intermediate assets (PNG, WAV, ASS), but only `core/render.py` assembles.

### Pillar 1 — Capability-aware static FFmpeg (CPU-first)

- One probe module: parse `-filters`, `-encoders`, `-hwaccels` correctly (fix the 2-char flag column). Cache to JSON.
- `doctor` and the renderer read the **same** probe. No second opinion.
- Encoder registry returns full args:
  - `h264_nvenc`: `-rc constqp -qp 20 -preset p5 -pix_fmt yuv420p`
  - `h264_qsv`: `-global_quality 20 -look_ahead 0`
  - `libx264`: `-preset veryfast -crf 20 -pix_fmt yuv420p`
- Default on this machine: `libx264 veryfast`. Accept `ultrafast` for drafts, `medium` only for final masters of short clips.
- **Encode once.** Normalize each segment to a uniform intermediate, `concat` demuxer with `-c copy`, mux audio once. Slates are built with matching codec/params and stream-copied into the concat.
- For short-form (<40 cuts) with real transitions, use a single `xfade` chain; offsets accumulate: `offset_i = sum(dur_0..i-1) - i * xfade_dur`.
- Hard limits: refuse to start if free disk < 8 GB; delete segment intermediates after a successful concat.

### Pillar 2 — Real alpha motion graphics

- **Captions: libass.** `ass=` is installed, resolution-independent, and has proper alpha. No PNG text, no colorkey.
- **Graphics: RGBA intermediates.** PNG with alpha for stills; `qtrle -pix_fmt argb` for short animated overlays. `overlay=format=auto`. Never `colorkey`.
- **Intro (1.5–2.5 s):** take the strongest source frame, `scale` + `gblur` + slight push, overlay a real typographic title (bundled font, not Arial fallback), add a riser and a 120 ms whoosh on the cut. No "INTRO" badge, no wireframe card.
- **Lower third / callout:** one PNG with alpha, `overlay` with `enable='between(t,a,b)'`, 6-frame fade via `format=rgba,fade=alpha=1`.
- **Progress bar:** `drawbox` with `w='iw*t/DURATION'`; no per-frame PNG.
- **No static full-frame card** anywhere in the middle of an edit. If a card is needed, it is 1.5 s maximum and carries information, not decoration.

### Pillar 3 — Subject-aware framing (honest scope)

Reality check: no `mediapipe`, no `rembg`, no `cv2`, 2 GB VRAM, 4 CPU threads. Per-frame rotoscoping is not viable. Do not pretend otherwise.

Ship in two tiers:

1. **Auto-reframe (default, cheap):** sample 2 frames/s, detect the largest face/person box, convert to a normalized center path, smooth with an EMA (α≈0.12) or a one-euro filter, clamp inside the crop bounds, and emit a piecewise-linear `crop x/y` expression over 8–20 keypoints. Fallback: center crop. This fixes the common "subject off-frame in 9:16" failure without segmentation.
2. **Alpha matte (opt-in, short clips only):** `rembg`/`mediapipe` on keyframes for thumbnails, lower thirds, and 3–8 s hero moments. Budget ~1 s/frame at 480p; cache masks. Never in the long-form hot path.

`vision.py` is deleted now. It returns as `core/reframe.py` only when tier 1 is actually wired and tested.

Damped tracking implementation note: FFmpeg's `crop` evaluates `x`/`y` per frame from `t`, so a nested `if(between(t,...), lerp(...), ...)` chain is deterministic and needs no external process. Build it in Python from the smoothed path.

### Pillar 4 — Human editing rhythm and sound design

This is the pillar the current code does not attempt at all.

**Structure (enforced by the planner, not optional):**

| Act | Duration | Cut length | Camera | Audio |
|---|---|---|---|---|
| Hook | 0–3 s | 1 shot, strongest line | 100% or 108% hold | dry voice, no music, sub-drop on first frame |
| Escalation | 3 s–60% | 1.2–2.5 s | alternate 100/108 | music enters at −18 LUFS, whoosh on cuts |
| Payoff | 60–90% | 0.8–1.5 s | 108% punch-ins | music up, riser 0.8 s before, impact on first payoff cut |
| Outro | last 2–4 s | 1 shot | 100% | music down, room tone, no CTA card unless requested |

**J/L cuts:** for each cut, audio from the outgoing segment extends 0.25–0.35 s past the video cut (L-cut), or the incoming audio starts 0.25–0.35 s early (J-cut). Alternate. Never cut voice and picture on the same frame for every cut.

**Punch-ins:** a boolean per segment. `punch_in=True` means `scale=1.08*iw:1.08*ih` + centered crop, held for the whole shot. No per-frame sine shake.

**Audio chain:** assemble speech in numpy, add music bed, sidechain-duck music by 6–9 dB under speech, mix SFX at −18 to −12 LUFS relative, then two-pass `loudnorm=I=-14:TP=-1.5:LRA=11`. Limit peaks. Target −14 LUFS integrated, true peak ≤ −1.5 dBTP.

**SFX placement:** whoosh 80–120 ms *before* the cut, not on it. Riser ends exactly on the payoff cut. Sub-drop on the hook frame and the payoff frame only. No SFX on every fifth cut (current `render_edit.py:421-427`).

**Captions:** 2–5 words per phrase, bottom safe area (8% for 9:16), pop-in `\t(0,70,\fscx108\fscy108)` settling to 100%, no outline halo, max two lines. Use Whisper word timestamps; if absent, distribute within the segment but never let a phrase outlive its audio.

### Pillar 5 — Zero-bloat core

Target: **core render path ~1,000–1,300 LOC**, total repo ~3,200–3,600 (down from ~4,365). The retained analyzer/QA tools are not rewritten; only the render path is consolidated.

```
cutflow/
  core/
    probe.py        # ffmpeg capabilities, once, correct
    timeline.py     # schema + validation + invariants
    normalize.py    # segment → uniform intermediate (parallel, bounded)
    assemble.py     # concat demuxer / xfade chain
    audio.py        # PCM IO, J/L cuts, ducking, loudnorm
    graphics.py     # RGBA PNG/ASS builders, intro slate
    captions.py     # Whisper → phrases → ASS
    render.py       # the only final encoder
    qa.py           # duration, black/freeze, loudness, safe area
  plan.py           # structure/pacing (was plan_edit)
  indexer.py        # keep
  vlog_cut.py       # keep
  policy_guard.py   # keep
  privacy_blur.py   # keep
  sfx_engine.py     # keep generators, public write_wav
  cli.py            # direct calls, 8 subcommands
mcp_server.py       # 8 tools, same core
```

Deleted: `vision.py`, `vfx_engine.py` (data merged), `motion_graphics.py` (pruned to `graphics.py`), `render_edit.py` (replaced), `longform.py` (merged into `render.py`).

---

## 6. Deletion / merge list (approval required)

### Delete outright

| File / symbol | Lines | Reason |
|---|---:|---|
| `cutflow/vision.py` (whole file) | 77 | Unreachable; false README claim; deps missing |
| `motion_graphics.render_subtitle_overlay_video` | 75 | Colorkey source; replaced by ASS + alpha |
| `motion_graphics.overlay_filter` | 4 | Unused; wrong graph shape (`[in]` inside a filter_complex string) |
| `motion_graphics.make_lower_third` / `make_title_card` / `make_callout` / `make_progress_bar` | 68 | CLI-only demo surface; superseded by `graphics.py` |
| `vfx_engine.TRANSITIONS` / `SPEED_RAMPS` / `LAYOUTS` / `get_preset` / `list_presets` | ~60 | Never used by a renderer |
| `render_edit.TRANSITION_ENTRY` | 15 | Fake transitions |
| `render_edit._make_hook_title` + hardcoded call | 20 | Gym leftover |
| `render_edit._has_subtitles_filter` | 7 | Unnecessary after probe fix |
| `render_edit` caption-PNG fallback block | 21 | Dead (`NameError`) and wrong approach |
| `render_edit` vidstab prepass | 19 | Runs on all pool clips, not used ones; slow; no measured benefit |
| `longform._append_slate` | 6 | Silent-copy fallback; slate becomes part of core |
| `sfx_engine.make_pulse_bed` | 25 | Never called |
| `utils.eprint`, `utils.clamp`, `utils.run_ffmpeg`, `utils.run_ffprobe` | 12 | Never called |
| `doctor` `playwright` check + hint | 4 | Phantom dependency; no code path |
| `indexer._parse_astats_rms`, `indexer._thumb_paths` | 14 | Never called |
| `curate_clips._trim_static_edges` | 20 | Never called |
| `privacy_blur._blur_filter` | 16 | Never called; its logic is duplicated inline in `apply_blur_regions`, and the two copies have already diverged (`boxblur=20:2` vs `boxblur=10:1`). Delete the helper, keep the live inline path. |

### Merge / rewrite

| Item | Action |
|---|---|
| `render_edit.py` + `longform.py` | One `core/render.py`; timeline-driven; no duplicated scale/encode blocks |
| `cli.py` | Direct function calls; 8 subcommands: `index`, `plan`, `render`, `captions`, `audio`, `qa`, `doctor`, `demo` |
| `mcp_server.py` | 8 tools mirroring the CLI; add long-form, drop thin wrappers |
| `plan_edit.py` | Emit `src_in`/`src_out` per segment; emit real transitions; enforce act durations |
| `vfx_engine.FILTERS` | Move surviving filters into `core/graphics.py` or a small `looks.py`; delete the module |
| `motion_graphics.render_title_slate_video` | Move to `core/graphics.py`; build in the same encode params as the master; no separate re-encode |
| `subtitles.segments_to_ass` | Keep; upgrade style, safe margins, pop-in, two-line cap |
| `utils.detect_best_encoder` | Replace with `core/probe.py` encoder registry returning full args |
| `stems.separate_windows` | Wire into `core/audio.py` or delete; do not leave a dead feature |

---

## 7. Migration plan with hard gates

No step starts until the previous gate passes. Each gate is a command + numeric pass criterion.

### Gate 0 — Freeze
- Tag `v1.4.2-baseline`; copy `faze_rug_vlog_final.mp4` and `faze_rug_5min_intro_subs.mp4` to a read-only reference folder.
- Do not touch raw sources or `F:\agentic-video-edits`.

### Gate 1 — Probe truth
- Fix the `-filters` parser (flag column is 2 chars).
- `doctor` must print: ffmpeg yes, ffprobe yes, `subtitles` yes, `xfade` yes, encoder `libx264`, `nvenc` "unavailable (tested)".
- Add `tests/test_probe.py` asserting the local build reports `xfade` and `subtitles`. CI runs on Ubuntu ffmpeg; assert only if the filter is actually runnable, not by string.
- Pass: `python -m cutflow.cli doctor` exit 0 and a live 1-frame `ass` + `xfade` test exits 0.

### Gate 2 — Dead code removal
- Apply §6 delete list only. No behavior changes.
- Pass: `pytest -q` green; CI green; a 20 s render still produces the same duration/resolution/stream count as baseline; `grep -r "colorkey" cutflow/` returns 0.

### Gate 3 — Unified short-form core
- `timeline.json` schema + validator; one `core/render.py`.
- Real `xfade` transitions; 100/108 punch-ins; no per-frame shake.
- Pass: 30 s montage, 1080×1920, cuts within ±1 frame of the plan; `blackdetect` finds no segment > 0.1 s; `freezedetect` finds none > 0.5 s; frame extract at every cut shows no duplicate frame.

### Gate 4 — Audio craft
- numpy speech assembly with alternating J/L cuts; music duck; SFX pre-roll; two-pass loudnorm.
- Pass: integrated loudness −14 ± 0.5 LUFS; true peak ≤ −1.5 dBTP; A/V duration delta ≤ 20 ms; audible J/L on at least 30% of cuts (verified by waveform offset at the cut, not by ear).

### Gate 5 — Captions and graphics
- ASS burn-in with word-pop; alpha PNG/qtrle overlays; animated intro from source frame.
- Pass: caption render over a mid-gray frame has no ring darker than 8% around the glyph box; no text outside the safe area at 854×480, 1080×1920, 1920×1080; `ffprobe` of the overlay intermediate reports `argb` (not `yuv420p`); zero `colorkey` in the repo.
- Fonts: bundle one sans (e.g. Inter/Montserrat) so Windows and CI render identically; pass `fontsdir`.

### Gate 6 — Long-form
- Concatenate normalized segments with `-c copy`; one audio mux; chapters; slates stream-copied.
- Fix `--resolution` (parse `WxH`, `source`, and named presets).
- Pass: 5-minute and 12-minute re-renders; duration within 0.5 s of the timeline; video encoded exactly once (count `libx264` invocations in the log); wall time ≤ 1.3× the pure encode estimate from §1; disk peak < 8 GB and cleaned.

### Gate 7 — Optional reframe
- `core/reframe.py` with sampled detection + EMA + piecewise crop expression.
- Pass: subject center stays within the inner 70% of the crop for 10 sampled frames; with `mediapipe` absent, render succeeds via center crop and logs one warning (no silent fallback).

### Gate 8 — Release
- CLI/MCP parity table in README; version `2.0.0`; release notes list deleted features.
- Pass: CI green; one 30 s and one 5-minute artifact attached; README claims match `--help` and MCP tools exactly.

---

## 8. Risks and constraints

| Risk | Impact | Mitigation |
|---|---|---|
| No hardware encode | 1080p long-form is ~0.72× RT | One encode; 720p for >20 min; `ultrafast` drafts |
| 33 GB free on F: | Alpha/segment intermediates can fill disk | 8 GB preflight; delete intermediates; cap workdir |
| `rembg`/`mediapipe` absent | Pillar 3 tier 2 unavailable | Tier 1 (face box + EMA) works with a small install; ship fallback first |
| libass font drift Windows vs CI | Different caption metrics | Bundle font + `fontsdir`; snapshot a rendered frame |
| Whisper word timing on long videos | Caption drift | Force `word_timestamps=True`; per-segment re-time; never exceed audio span |
| Plan/segments schema divergence | Lost in-points (current bug) | Single schema with required `src_in`/`src_out`; validator rejects missing |
| `xfade` chain on 100+ cuts | Slow/heavy graph | Long-form uses concat; `xfade` only for planned short-form cuts |
| Existing QA false positives | Dark intros flagged | Compare against baseline; raise black threshold to 0.10 with 0.1 s minimum |

---

## 9. What this audit did **not** verify

- Pixel-level halo measurement on the existing MP4s (text-only session; mechanism is clear from code, but no frame was sampled).
- The exact commands used to produce `faze_rug_5min_intro_subs.mp4` (workdirs exist; not replayed).
- Whether NVENC can be revived with legacy presets (`llhq`) on this driver. Not worth pursuing; default and constqp both fail.
- `rembg`/`mediapipe` throughput on this CPU (not installed).
- Actual A/V sync error of the existing outputs.
- Long-form peak RAM during a 12-minute render.

These are Phase B measurements, not assumptions to build on.

---

## 10. Decision requested

Approve one of:

1. **Full v2.0** — Gates 1–8, clean re-architecture, ~1,000–1,300 LOC render core, old renderer deleted.
2. **Render-core only** — Gates 1–6, keep CLI/MCP mostly as-is, defer reframe.
3. **Surgical rescue** — Gate 1 + fix the six highest-impact defects (doctor, hardcoded title, fake transitions, colorkey, loudness, resolution) without restructuring. Fastest visible improvement, leaves the duplication.

No code will be written until you choose.
