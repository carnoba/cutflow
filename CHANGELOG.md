# Changelog

## v1.4.2 ? 2026-12-12

### Fixed
- **Title auto-fit:** intro/outro/caption text auto-shrinks to fit frame width (prevents clipped titles).
- **Animated intro/outro slate:** gradient + glass card + kinetic slide/fade + subtle whoosh/swell (no drawtext dependency).
- **Eye-comfort subtitles:** `eye_comfort` PIL overlay renderer (soft off-white pill, warm highlight, 3?5 word phrases, colorkey overlay; no libass).
- **Longform:** `--max-source-minutes` to render only the first N source minutes.


## v1.4.1 ? 2026-12-12

### Fixed / Performance
- **Whisper CPU default:** on CPU, videos >15 min default to `base` model (override with `CUTFLOW_WHISPER_MODEL`) for much faster transcription.
- **Windowed Demucs rule:** added `separate_windows()` to separate only flagged short timestamp windows (never full long source) for copyright-music vocal salvage.
- **Whisper decode:** decode audio via ffmpeg to numpy to avoid PyAV metadata_errors incompatibility.


## v1.4.0 ? 2026-12-12

### Added
- **Policy/copyright scanner:** `scan_policy_and_copyright()` flags `copyright_music_flags[]` (sustained non-speech music-like segments) and `platform_policy_flags[]` (profanity/danger keywords) in `video_dom.json`.
- **Speech-boundary snapping:** `trim_silence` auto-transcribes (when faster-whisper installed) and snaps cuts to transcript/silence boundaries to avoid mid-speech cuts.
- **Outro/intro slates in longform:** `--intro-title/--outro-title` render animated PIL+FFmpeg slates (fade + subtle swell) and concat into final MP4.


## v1.3.0 ? 2026-12-12

### Added
- **Sensitive-moment scanner:** `index` now emits `sensitive_flags[]` (speech keyword cues + lightweight visual screen/card heuristics) in `video_dom.json`.
- **Privacy blur engine:** `cutflow blur` / `privacy_blur.py` applies timestamped gaussian/pixelate region blur (ffmpeg crop+overlay) for screen/card/face regions.
- **Client Discovery Gate:** `SKILL.md` requires pre-edit intake (runtime/target, keep-vs-cut, style/intro-outro/captions, proactive privacy alert).
- **Brief parser:** `parse_brief()` maps plain-language instructions to deterministic flags (target, transitions, captions, intro/outro, color, blur regions).
- **MCP/CLI:** added scan/blur/brief tools and commands.


## v1.2.1 ? 2026-12-12

### Fixed / Wired
- **Auto-transcript wiring:** `jumpcut/trim_silence` auto-runs faster-whisper (VAD) when installed for retake dedupe + silence snapping (graceful fallback when unavailable).
- **Empty-frame tail/head trim:** `curate_clips` trims static/empty shot edges (motion drop-out) to avoid empty floor/wall tails.
- **PIL overlay fallback:** `render_edit` can render caption PNG overlay when libass/subtitles filter is missing; adds 9:16 hook-title overlay (first 2.5s). Added `make_pulse_bed()` for subtle -18dB reel pulse bed.


## v1.2.0 ? 2026-12-12

### Fixed
- **Zero-repeat accurate seeking:** longform/vlog chunk extraction now uses hybrid pre-input seek + exact post-input `trim` + `setpts/asetpts` reset; adjacent segments <0.35s merged to prevent stutter/repeated words.
- **Batched long-form assembly:** segments rendered in batches (default 25/pass) with single concat + audio mux; `--resolution source` supported; chunks auto-cleaned.
- **Vlog compression controls:** `jumpcut --target-minutes` budget selection, silence-valley boundary snapping (?0.4s), and retake dedupe hook (drops earlier repeated takes when transcript segments are provided).
- **Framing telemetry:** `peek_frame`/DOM tooling returns numeric `center_x_pct`, `center_y_pct`, `edge_clip_risk`, `subject_present_ratio` for text-only agents.
- **Motion graphics fallback:** added PIL caption PNG helper (`render_caption_png`) for libass-independent overlays/title cards.


## v1.1.0 ? 2026-12-12

### Highlights
- **Universal Video-to-DOM**: index raw footage (5s clips to 5h+ vlogs) into `video_dom.json` so agents query/peek structure instead of raw MP4 (token/RAM savings, frame-accurate decisions).

### Added
- **Video DOM indexer** (`cutflow index`): bounded-RAM streaming analysis. Short (<=60s): ~100ms motion/energy sampling, `peak_impact_ts`, 3-frame micro-filmstrip. Long (>60s): scdet scene cuts, silencedetect dead-air, 1Hz astats energy, optional chunked faster-whisper VAD speech (`words_per_sec`, `energy_level`).
- **DOM query/peek** (`cutflow query` / `cutflow peek`, MCP `query_video_dom`/`peek_frame`): filter nodes by type/keyword/motion/energy/time; hybrid fast pre-input keyframe seek; single frame or start/peak/end strip with thirds + 9:16 safe-zone grid.
- **Planner DOM mode**: `plan --dom video_dom.json` uses impact/highlight nodes and `peak_impact_ts` anchors for beat-synced edits.
- **Low-RAM rendering**: hybrid fast seek in longform chunks, auto HW encoder detect (`h264_nvenc/qsv/amf/videotoolbox` -> libx264), normalized-chunk auto-clean after concat, float32 SFX mixing.
- **Tests**: `tests/test_video_dom.py` (DOM index/query/peak on synthetic lavfi inputs).

