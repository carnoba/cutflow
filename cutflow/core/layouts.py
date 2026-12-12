"""Per-segment layout filters (fullscreen, split_top_card, pip_bottom_left).

Builds FFmpeg filter graph fragments that emit a labeled video stream `[v{i}]`
at the timeline size/fps. No new deps; uses ffmpeg drawbox/overlay/scale/crop.
"""
from __future__ import annotations

from cutflow.core.timeline import Segment


def fullscreen_chain(i: int, seg: Segment, W: int, H: int, fps: int, ref: dict, rot_filter: str) -> str:
    cx = 0.5 if rot_filter else ref["x"]
    cy = 0.5 if rot_filter else ref["y"]
    chain = f"[{i}:v]setpts=PTS-STARTPTS,fps={fps}"
    if rot_filter:
        chain += "," + rot_filter
    chain += (
        f",scale={W}:{H}:force_original_aspect_ratio=increase,"
        f"crop={W}:{H}:x='min(max({cx:.5f}*iw-{W}/2,0),iw-{W})'"
        f":y='min(max({cy:.5f}*ih-{H}/2,0),ih-{H})',setsar=1,format=yuv420p"
    )
    if seg.punch > 1.0001:
        frames = max(1, int(round(seg.dur * fps)) - 1)
        z = f"min(1+{seg.punch - 1.0:.5f}*on/{frames},{seg.punch:.5f})"
        chain += (f",zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                  f":d=1:s={W}x{H}:fps={fps}")
    chain += f",tpad=stop_mode=clone:stop_duration=1,trim=duration={seg.dur:.6f},setpts=PTS-STARTPTS[v{i}]"
    return chain


def split_top_card_chain(main_idx: int, card_idx: int, seg: Segment, W: int, H: int, fps: int,
                         ref: dict, rot_filter: str) -> list[str]:
    """Dark studio canvas + bordered top card (42%) + framed speaker bottom (58%)."""
    top_h = int(H * 0.42)
    bot_y = top_h
    bot_h = H - top_h
    pad = max(18, int(W * 0.04))
    card_w = W - pad * 2
    card_h = top_h - pad - int(pad * 0.5)
    card_x = pad
    card_y = pad

    cx = 0.5 if rot_filter else ref["x"]
    cy = 0.5 if rot_filter else ref["y"]
    main = f"[{main_idx}:v]setpts=PTS-STARTPTS,fps={fps}"
    if rot_filter:
        main += "," + rot_filter
    main += (
        f",scale={W}:{bot_h}:force_original_aspect_ratio=increase,"
        f"crop={W}:{bot_h}:x='min(max({cx:.5f}*iw-{W}/2,0),iw-{W})'"
        f":y='min(max({cy:.5f}*ih-{bot_h}/2,0),ih-{bot_h})',setsar=1,format=rgba[main{main_idx}]"
    )
    card = (
        f"[{card_idx}:v]setpts=PTS-STARTPTS,fps={fps},"
        f"scale={card_w}:{card_h}:force_original_aspect_ratio=increase,"
        f"crop={card_w}:{card_h},setsar=1,format=rgba[card{main_idx}]"
    )
    bg = (f"color=c=0x0E121B:s={W}x{H}:r={fps},format=rgba,"
          f"drawbox=x={card_x+8}:y={card_y+12}:w={card_w}:h={card_h}:color=0x000000@0.40:t=fill,"
          f"drawbox=x={card_x-3}:y={card_y-3}:w={card_w+6}:h={card_h+6}:color=0x334466@0.85:t=fill[bg{main_idx}]")
    return [
        bg, main, card,
        f"[bg{main_idx}][card{main_idx}]overlay=x={card_x}:y={card_y}:shortest=1[tmp{main_idx}]",
        f"[tmp{main_idx}][main{main_idx}]overlay=x=0:y={bot_y}:shortest=1,"
        f"tpad=stop_mode=clone:stop_duration=1,trim=duration={seg.dur:.6f},setpts=PTS-STARTPTS,format=yuv420p[v{main_idx}]",
    ]


def pip_bottom_left_chain(main_idx: int, pip_idx: int, seg: Segment, W: int, H: int, fps: int,
                          ref: dict, rot_filter: str) -> list[str]:
    """Full-screen B-roll (pip_src) with bordered speaker (src) PiP at bottom-left."""
    pip_w = int(W * 0.30)
    pip_h = int(H * 0.24) if H > W else int(pip_w * 4 / 3)
    margin = max(20, int(W * 0.04))
    pip_x = margin
    pip_y = H - pip_h - margin - int(H * 0.08)

    bg = (f"[{pip_idx}:v]setpts=PTS-STARTPTS,fps={fps},"
          f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,format=rgba[bg{main_idx}]")
    spk = f"[{main_idx}:v]setpts=PTS-STARTPTS,fps={fps}"
    cx = 0.5 if rot_filter else ref["x"]
    cy = 0.5 if rot_filter else ref["y"]
    if rot_filter:
        spk += "," + rot_filter
    spk += (
        f",scale={pip_w}:{pip_h}:force_original_aspect_ratio=increase,"
        f"crop={pip_w}:{pip_h}:x='min(max({cx:.5f}*iw-{pip_w}/2,0),iw-{pip_w})'"
        f":y='min(max({cy:.5f}*ih-{pip_h}/2,0),ih-{pip_h})',setsar=1,format=rgba[spk{main_idx}]"
    )
    return [
        bg, spk,
        f"color=c=0xFFD400@0.95:s={pip_w+8}x{pip_h+8}:r={fps},format=rgba[bd{main_idx}]",
        f"[bg{main_idx}][bd{main_idx}]overlay=x={pip_x-4}:y={pip_y-4}:shortest=1[tmp{main_idx}]",
        f"[tmp{main_idx}][spk{main_idx}]overlay=x={pip_x}:y={pip_y}:shortest=1,"
        f"tpad=stop_mode=clone:stop_duration=1,trim=duration={seg.dur:.6f},setpts=PTS-STARTPTS,format=yuv420p[v{main_idx}]",
    ]
