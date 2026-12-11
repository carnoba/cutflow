# Changelog

## v1.1.0 ? 2026-12-12

### Highlights
- **Universal Video-to-DOM**: index raw footage (5s clips to 5h+ vlogs) into `video_dom.json` so agents query/peek structure instead of raw MP4 (token/RAM savings, frame-accurate decisions).

### Added
- **Video DOM indexer** (`cutflow index`): bounded-RAM streaming analysis. Short (<=60s): ~100ms motion/energy sampling, `peak_impact_ts`, 3-frame micro-filmstrip. Long (>60s): scdet scene cuts, silencedetect dead-air, 1Hz astats energy, optional chunked faster-whisper VAD speech (`words_per_sec`, `energy_level`).
- **DOM query/peek** (`cutflow query` / `cutflow peek`, MCP `query_video_dom`/`peek_frame`): filter nodes by type/keyword/motion/energy/time; hybrid fast pre-input keyframe seek; single frame or start/peak/end strip with thirds + 9:16 safe-zone grid.
- **Planner DOM mode**: `plan --dom video_dom.json` uses impact/highlight nodes and `peak_impact_ts` anchors for beat-synced edits.
- **Low-RAM rendering**: hybrid fast seek in longform chunks, auto HW encoder detect (`h264_nvenc/qsv/amf/videotoolbox` -> libx264), normalized-chunk auto-clean after concat, float32 SFX mixing.
- **Tests**: `tests/test_video_dom.py` (DOM index/query/peak on synthetic lavfi inputs).

