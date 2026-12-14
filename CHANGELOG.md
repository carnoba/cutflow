# Changelog

## v2.7.0 - 2026-12-14

### Viral Retention Engine
- **`--viral-mode`** for `cutflow explainer` (plus the `viral_comedy` theme, `viral_presets.py` and a built-in demo script): full-frame terminal by default (`keyboard: false`), +5% natural narration, seamless-loop guard (sign-off stripping, zero tail silence), blink easter-egg injection and a dark-dev-comedy pacing preset.
- **1.6s visual resets** (`dopamine_director.py`): damped-spring punch-ins (1.0 -> 1.15, capped by a measured safe viewport), +/-6px micro-shakes and beat-driven mascot expression swaps.
- **Kinetic spring captions** (`kinetic_captions.py`): 2-3 word bursts, 3-frame 1.0 -> 1.24 -> 1.0 bounce, explicit word spacing, neon power/code highlights, bursts split at protected pauses; also available in `cutflow captions` as `kinetic_pop`.
- **Loop-safe tail trimming:** the final word keeps a 120ms decay buffer and 0.0s dead silence, and explicit `[pause: Xs]` tags survive silence stripping.
- **Platform-safe profanity handling:** captions mask profanity (`f*cking`, `sh*t`, `d*mbass`, ...) and classic partial-onset comedy bleeps (1000Hz, 10ms fades, -19.5 LUFS) cover only the vowel core while the consonant onset/tail stay audible; voice is ducked -28 dB under the bleep. Zero noise-based SFX.
- **`cutflow qa`:** `--viral` gate (0.15s silent-gap limit) and caption/terminal safe-margin bounds check.
- **`subtitles.py`:** decodes media to 16kHz mono through FFmpeg before Whisper, so transcription no longer depends on PyAV container demuxing.
- Vector padlock badge icon for `punch_badge` (`icon: "lock"`).

## v2.6.0 - 2026-12-13

### Public launch-ready release
- **Real CLI surface:** `cutflow --version` (from `pyproject.toml` / installed metadata), `cutflow captions` (`--list`, `--style`, text/SRT preview, burn onto a clip), `cutflow qa <video> [--strict]` (measured loudness, true peak, ASS overlaps, blank frames, A/V sync, silent gaps) and `cutflow themes`.
- **Cross-version FFmpeg:** `cutflow/core/probe.py` gained `ffmpeg_version()`, `supports_flag()` and `filter_complex_args()`; `core/render.py` now feeds the filter graph through the supported option (`-filter_complex_script` on FFmpeg 6.x, `-/filter_complex` on FFmpeg 8/9) so Ubuntu 24.04 and Windows/macOS both pass.
- **Wheel/sdist assets:** the Montserrat caption font and the YuNet face model now live under `cutflow/assets/` and are declared in `[tool.setuptools.package-data]`, so `uvx`/wheel installs have everything they need. Verified by building the wheel and inspecting its contents.
- **Cross-platform paths:** no hardcoded `F:\...` or `C:\Windows\Fonts` defaults remain - fonts and models resolve from the installed package with per-OS fallbacks (Windows, macOS, Linux).
- **Docs:** removed UTF-8 mojibake and `?` artifacts from README/SKILL/CHANGELOG; clarified that rendering, compositing, Whisper and QA run locally while optional `edge-tts` narration uses Microsoft's online TTS (pre-recorded local audio stays fully offline).
- **Reproducible demo:** `examples/cutflow_demo_reel/` contains the demo reel config and instructions with relative paths.

### Explainer
- Five selectable themes (`keynote_light`, `emerald_gold`, `obsidian_indigo`, `sunset_graphite`, `monochrome_pro`) with themed terminal, keyboard, captions and cards.
- Four mascot presets (`director_bot`, `cyber_orb`, `pixel_fox`, `keycap_classic`); the new `director_bot` is a brushed-titanium clapper-bot with LED visor eyes, animated clapper crest and lip-synced mouth.
- New `compare` (real moving BEFORE/AFTER panels), `meta_pill`, `qa_card` and `punch_badge` overlays; higher terminal font sizes; camera push-in up to 112%.
- Re-rendered demo reel: `cutflow_vip_demo_reel.mp4` (keynote_light + director_bot + meta-proof narration).

## v2.5.0 - 2026-12-12

### Explainer engine (speaking avatar + interactive stage)
- **Audio-driven lip-sync:** `cutflow/explainer/mascot.py` now animates the mouth over 5 vector shapes (`closed_smile`, `small_o`, `mid_open`, `wide_ah`, `excited_grin`) from per-frame voice RMS + word-boundary pulses (`lip_levels`), with head bob/tilt, natural blinks every ~2.8s, presenter arm poses (point/cool/panic/happy), 1.22x scale and a soft spotlight.
- **High-energy voiceover:** `en-US-AndrewMultilingualNeural` at `+9%` rate / `+6Hz` pitch (fallback `en-US-GuyNeural`), new 6-beat excited script.
- **Timed sub-captions:** scenes support `captions: [{at, lines}]` so beat 6 switches from "Free on / every OS" to "Follow / for more" exactly when the word is spoken.
- **Interactive stage:** live keycap lighting synced to typing speed (cyan/magenta), eased 100% -> 105% camera push-ins with a micro-shake on `5x SPEED`, and a live scrolling mini-terminal inside the WebAssembly browser card.
- CLI: `cutflow explainer --config reel.json --out reel.mp4`.

## v2.3.1 - 2026-12-12

### Fixes
- **Zero subtitle overlap guard:** ASS dialogue timestamps are normalized so cues never overlap (`end <= next.start - 0.02`).
- **Strict face gate for PiP/split:** `split_top_card`/`pip_bottom_left` fall back to `fullscreen` unless speaker passes YuNet face gate (>=0.70) and is perceptually distinct from secondary B-roll (dHash distance >=12).
- **Post-render QA self-audit:** `cutflow/core/qa.py` runs on every export (ASS overlap check, keyframe extraction/blank-frame check, loudness/TP, silence-gap audit) and fails loudly on defects.

## v2.3.0 - 2026-12-12

### Fixes
- **Continuous speech lock:** speech audio is always sourced from the speaker segment (`src`), so B-roll/PiP/split visual switches never mute voice. Added Gate 9 speech-continuity audit (fails on >1.2s silent gap during captioned speech windows).
- **Soft Foley SFX:** replaced harsh sine beeps with low-frequency damped pops (95-220Hz), soft ticks/clicks, and band-pass filtered noise whooshes (180-1100Hz) at subtle levels.
- **Distinct layout sources:** split/PiP layouts require a distinct secondary B-roll/card source; render swaps speaker/src when a face-verified source is detected in the secondary slot.
- **Animated glass cards:** checklist/progress/counter/pill/CTA cards use slide+scale+alpha entry/exit animation with frosted dark-glass styling (qtrle/argb). CTA is blocked from overlapping `pip_bottom_left` and clamped to safe Y.

## v2.2.0 - 2026-12-12

### Layouts
- Per-segment `layout` modes in timeline v2: `fullscreen` (default), `split_top_card` (bordered top screen/UI card + speaker bottom), `pip_bottom_left` (full-screen main + speaker PiP).

### Motion cards + UI SFX
- True-alpha animated motion cards (`qtrle`/`argb` MOV, no colorkey): `checklist_card` (sweeping highlight rows + counter), `progress_bar`, `counter_pop`, `floating_pill`, `cta_overlay`.
- New caption preset `active_pill` (white rounded pill with active-word highlight). Total 9 caption styles.
- Procedural UI micro-SFX: `pop`, `click`, `tick`, `ding` (plus existing whoosh/riser/sub_drop/glitch_zap/ui_pop), mixed into the -14 LUFS master.

### Brief
- `parse_user_brief` maps "split screen top card", "PiP corner mode", "sweeping checklist card", "active pill captions", "UI pop sound effects" to timeline settings.

## v2.1.0 - 2026-12-12

### Captions
- **Default is boxless:** `clean_outline` uses libass `BorderStyle=1` with a crisp dark outline + soft shadow (no black rectangle behind text).
- **8 selectable styles (`--caption-style`):** `clean_outline` (default), `minimal_shadow`, `tiktok_pop`, `hormozi_bold`, `karaoke_glow`, `cinematic_serif`, `soft_pill`, `boxed_classic`.
- **Whisper name context:** `--whisper-prompt "FaZe Rug, Brawadis, Twitch"` passes `initial_prompt` to faster-whisper so proper nouns transcribe correctly.

### Studio control
- **Plain-language brief parser:** `cutflow.core.brief.parse_user_brief` / `cutflow.cli brief` maps English/Urdu requests (caption style, pacing, transitions, color grade, music/voice, blur timestamps) to deterministic settings, with a numbered option menu.

## v2.0.0 - 2026-12-12

### Re-architecture
- **One timeline, one core:** every render path (`render`, `longform`, `render-timeline`, MCP) builds one validated timeline v2 and calls `cutflow/core/render.py`. Picture is encoded once per memory batch and stream-copied; audio is assembled separately and muxed with `-c:v copy`.
- **A/V sync:** durations are frame-snapped; the mux is cut to the probed picture duration (stream-copied video is authoritative). Render fails loudly on duration mismatch or missing audio.
- **Audio craft:** numpy speech assembly with 0.3 s J/L windows, ducked music, procedural SFX, two-pass `loudnorm` to -14 LUFS plus `alimiter`.
- **Captions:** native libass ASS with boxed style, safe margins, word-pop timing, and source-event remapping for jump cuts. No colorkey, no PNG fallback.
- **Overlays:** true alpha via PNG -> `qtrle -pix_fmt argb` MOV -> `overlay`. Verified with ffprobe; non-`argb` fails.
- **Transitions:** real `xfade` with validated names; hard cut is the default. No fake `TRANSITION_ENTRY` effects.
- **Reframe:** sampled YuNet face box with EMA damping and clean center fallback. No per-frame rotoscoping.
- **Doctor:** fixed the 2-character FFmpeg filter-flag parser that falsely reported `ass`/`subtitles`/`xfade` missing; now reports working encoders truthfully.

### Removed
- `vision.py`, `vfx_engine.py`, `motion_graphics.py`; `make_pulse_bed`, `separate_windows`, unused utils/AST helpers, static "RAW GYM WORKOUT" title, colorkey caption path, and duplicated encoder blocks.
- CLI/MCP flags that never had a real implementation: `--vfx`, `--layout`, `--fit`, `--stabilize`.
- Phantom docs claiming 25+ VFX presets, speed ramps, multi-panel layouts, and a Playwright overlay bridge.

### Tests / CI
- New tests for timeline validation, J/L layout, ASS injection/margins, live libass + xfade execution, alpha `argb`, and full core render (single encode pass, -14 LUFS, A/V delta < 0.1 s).
- CI exercises the real v2 CLI and generates its overlay PNG through `core.graphics`.

## v1.4.2 - 2026-12-12

### Fixed
- **Title auto-fit:** intro/outro/caption text auto-shrinks to fit frame width (prevents clipped titles).
- **Animated intro/outro slate:** gradient + glass card + kinetic slide/fade + subtle whoosh/swell (no drawtext dependency).
- **Eye-comfort subtitles:** `eye_comfort` PIL overlay renderer (soft off-white pill, warm highlight, 3?5 word phrases, colorkey overlay; no libass).
- **Longform:** `--max-source-minutes` to render only the first N source minutes.


## v1.4.1 - 2026-12-12

### Fixed / Performance
- **Whisper CPU default:** on CPU, videos >15 min default to `base` model (override with `CUTFLOW_WHISPER_MODEL`) for much faster transcription.
- **Windowed Demucs rule:** added `separate_windows()` to separate only flagged short timestamp windows (never full long source) for copyright-music vocal salvage.
- **Whisper decode:** decode audio via ffmpeg to numpy to avoid PyAV metadata_errors incompatibility.


## v1.4.0 - 2026-12-12

### Added
- **Policy/copyright scanner:** `scan_policy_and_copyright()` flags `copyright_music_flags[]` (sustained non-speech music-like segments) and `platform_policy_flags[]` (profanity/danger keywords) in `video_dom.json`.
- **Speech-boundary snapping:** `trim_silence` auto-transcribes (when faster-whisper installed) and snaps cuts to transcript/silence boundaries to avoid mid-speech cuts.
- **Outro/intro slates in longform:** `--intro-title/--outro-title` render animated PIL+FFmpeg slates (fade + subtle swell) and concat into final MP4.


## v1.3.0 - 2026-12-12

### Added
- **Sensitive-moment scanner:** `index` now emits `sensitive_flags[]` (speech keyword cues + lightweight visual screen/card heuristics) in `video_dom.json`.
- **Privacy blur engine:** `cutflow blur` / `privacy_blur.py` applies timestamped gaussian/pixelate region blur (ffmpeg crop+overlay) for screen/card/face regions.
- **Client Discovery Gate:** `SKILL.md` requires pre-edit intake (runtime/target, keep-vs-cut, style/intro-outro/captions, proactive privacy alert).
- **Brief parser:** `parse_brief()` maps plain-language instructions to deterministic flags (target, transitions, captions, intro/outro, color, blur regions).
- **MCP/CLI:** added scan/blur/brief tools and commands.


## v1.2.1 - 2026-12-12

### Fixed / Wired
- **Auto-transcript wiring:** `jumpcut/trim_silence` auto-runs faster-whisper (VAD) when installed for retake dedupe + silence snapping (graceful fallback when unavailable).
- **Empty-frame tail/head trim:** `curate_clips` trims static/empty shot edges (motion drop-out) to avoid empty floor/wall tails.
- **PIL overlay fallback:** `render_edit` can render caption PNG overlay when libass/subtitles filter is missing; adds 9:16 hook-title overlay (first 2.5s). Added `make_pulse_bed()` for subtle -18dB reel pulse bed.


## v1.2.0 - 2026-12-12

### Fixed
- **Zero-repeat accurate seeking:** longform/vlog chunk extraction now uses hybrid pre-input seek + exact post-input `trim` + `setpts/asetpts` reset; adjacent segments <0.35s merged to prevent stutter/repeated words.
- **Batched long-form assembly:** segments rendered in batches (default 25/pass) with single concat + audio mux; `--resolution source` supported; chunks auto-cleaned.
- **Vlog compression controls:** `jumpcut --target-minutes` budget selection, silence-valley boundary snapping (?0.4s), and retake dedupe hook (drops earlier repeated takes when transcript segments are provided).
- **Framing telemetry:** `peek_frame`/DOM tooling returns numeric `center_x_pct`, `center_y_pct`, `edge_clip_risk`, `subject_present_ratio` for text-only agents.
- **Motion graphics fallback:** added PIL caption PNG helper (`render_caption_png`) for libass-independent overlays/title cards.


## v1.1.0 - 2026-12-12

### Highlights
- **Universal Video-to-DOM**: index raw footage (5s clips to 5h+ vlogs) into `video_dom.json` so agents query/peek structure instead of raw MP4 (token/RAM savings, frame-accurate decisions).

### Added
- **Video DOM indexer** (`cutflow index`): bounded-RAM streaming analysis. Short (<=60s): ~100ms motion/energy sampling, `peak_impact_ts`, 3-frame micro-filmstrip. Long (>60s): scdet scene cuts, silencedetect dead-air, 1Hz astats energy, optional chunked faster-whisper VAD speech (`words_per_sec`, `energy_level`).
- **DOM query/peek** (`cutflow query` / `cutflow peek`, MCP `query_video_dom`/`peek_frame`): filter nodes by type/keyword/motion/energy/time; hybrid fast pre-input keyframe seek; single frame or start/peak/end strip with thirds + 9:16 safe-zone grid.
- **Planner DOM mode**: `plan --dom video_dom.json` uses impact/highlight nodes and `peak_impact_ts` anchors for beat-synced edits.
- **Low-RAM rendering**: hybrid fast seek in longform chunks, auto HW encoder detect (`h264_nvenc/qsv/amf/videotoolbox` -> libx264), normalized-chunk auto-clean after concat, float32 SFX mixing.
- **Tests**: `tests/test_video_dom.py` (DOM index/query/peak on synthetic lavfi inputs).

