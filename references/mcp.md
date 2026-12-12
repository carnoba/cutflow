# MCP / Plug-and-Play

## Run via uvx (no local clone required)
```bash
uvx --from git+https://github.com/carnoba/cutflow cutflow-mcp
```

## Claude Desktop / Cursor / OpenCode MCP config
```json
{
  "mcpServers": {
    "cutflow": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/carnoba/cutflow", "cutflow-mcp"]
    }
  }
}
```

## Local dev
```bash
python -m pip install -r requirements.txt
python mcp_server.py
```

## Tools
- `check_studio_environment()` - ffmpeg/ffprobe, real filters, working encoders, optional dep hints
- `create_edit_plan(...)` - beat_sync / voice_explainer / hybrid plan
- `analyze_beat_grid(audio_path, out_json)` - BPM + cut grid
- `curate_and_dedupe_clips(input_path, out_json)` - score + dedupe
- `generate_voiceover(text, out_path, voice, bgm_path?, duck?)` - edge-tts + ducking
- `generate_kinetic_subtitles(out_ass, media_path|srt_path|text, style, aspect)` - libass ASS
- `render_beat_synced_edit(...)` - timeline -> one encode (color/captions/overlay/xfade)
- `render_timeline(timeline_json, out_mp4)` - render a validated timeline v2
- `render_longform(segments_json, out_mp4, ...)` - long-form single-pass batches
- `jumpcut_video`, `assemble_vlog`, `index_video_dom`, `query_video_dom`, `peek_frame`
- `scan_sensitive_moments_tool`, `apply_privacy_blur`, `parse_edit_brief`
- `inspect_output_video(video_path, expect_aspect)` - QA report

## Notes
- Core deps are minimal; voice/subtitle/motion extras install on demand.
- All tools return JSON-friendly dicts and fail loudly with install hints when optional deps are missing.
