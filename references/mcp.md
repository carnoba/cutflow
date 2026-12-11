# MCP / Plug-and-Play

## Run via uvx (no local clone required)
```bash
uvx --from git+https://github.com/carnoba/cutflow video-studio-mcp
```

## Claude Desktop / Cursor / OpenCode MCP config
```json
{
  "mcpServers": {
    "cutflow": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/carnoba/cutflow", "video-studio-mcp"]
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
- `check_studio_environment()` Ã¢â‚¬â€ ffmpeg/ffprobe + optional dep hints
- `create_edit_plan(...)` Ã¢â‚¬â€ beat_sync / voice_explainer / hybrid plan
- `analyze_beat_grid(audio_path, out_json)` Ã¢â‚¬â€ BPM + cut grid
- `curate_and_dedupe_clips(input_path, out_json)` Ã¢â‚¬â€ score + dedupe
- `generate_voiceover(text, out_path, voice, bgm_path?, duck?)` Ã¢â‚¬â€ edge-tts + ducking
- `generate_kinetic_subtitles(out_ass, media_path|srt_path|text, style, aspect)` Ã¢â‚¬â€ ASS subtitles
- `render_beat_synced_edit(...)` Ã¢â‚¬â€ FFmpeg render (FX/color/subtitles/overlay)
- `inspect_output_video(video_path, expect_aspect)` Ã¢â‚¬â€ QA report

## Notes
- Core deps are minimal; voice/subtitle/motion extras install on demand.
- All tools return JSON-friendly dicts and fail loudly with install hints when optional deps are missing.


