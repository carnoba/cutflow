"""MCP tool coverage: every exposed tool carries explicit, accurate annotation hints.

The server exposes 20 tools in this repo (the M8ven brief listed 13, including
``init_timeline_otio``/``query_timeline_otio``/``inspect_rendered_video`` which do not
exist here - OTIO support is not part of this codebase). Coverage is therefore 20/20.
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "mcp_server.py"

# (read_only, destructive, open_world, idempotent)
EXPECTED = {
    "check_studio_environment": (True, False, False, True),
    "create_edit_plan": (True, False, False, True),
    "analyze_beat_grid": (False, True, False, True),
    "curate_and_dedupe_clips": (False, True, False, True),
    "generate_voiceover": (False, True, True, False),
    "generate_kinetic_subtitles": (False, True, True, False),
    "generate_procedural_sfx": (False, True, False, True),
    "separate_audio_stems": (False, True, True, True),
    "index_video_dom": (False, True, False, True),
    "query_video_dom": (True, False, False, True),
    "peek_frame": (True, False, False, True),
    "scan_sensitive_moments_tool": (True, False, False, True),
    "apply_privacy_blur": (False, True, False, True),
    "parse_edit_brief": (True, False, False, True),
    "render_beat_synced_edit": (False, True, False, True),
    "render_timeline": (False, True, False, True),
    "render_longform": (False, True, False, True),
    "jumpcut_video": (False, True, False, True),
    "assemble_vlog": (False, True, False, True),
    "inspect_output_video": (True, False, False, True),
}


def _parse():
    tree = ast.parse(SRC.read_text(encoding="utf-8"))
    tools = {}
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call) and getattr(dec.func, "attr", "") == "tool":
                ann = None
                for kw in dec.keywords:
                    if kw.arg == "annotations":
                        ann = kw.value
                tools[node.name] = ann
    table = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", "") == "ANNOTATIONS":
            for key, val in zip(node.value.keys, node.value.values):
                name = ast.literal_eval(key)
                if isinstance(val, ast.Call):  # dict(read_only=True, ...)
                    table[name] = {kw.arg: ast.literal_eval(kw.value) for kw in val.keywords}
                else:
                    table[name] = ast.literal_eval(val)
    return tools, table


def test_every_mcp_tool_has_explicit_annotations():
    tools, table = _parse()
    assert len(tools) >= 13
    assert all(v is not None for v in tools.values())   # every @mcp.tool() passes annotations
    assert set(tools) == set(table)                     # one table entry per exposed tool
    for name, cfg in table.items():
        assert set(cfg) == {"read_only", "destructive", "open_world", "idempotent"}, name
        assert all(isinstance(v, bool) for v in cfg.values()), name


def test_mcp_tool_coverage_is_complete():
    tools, _ = _parse()
    covered = set(tools) & set(EXPECTED)
    assert covered == set(tools), f"uncovered: {set(tools) - covered}"
    print(f"MCP tool coverage {len(covered)}/{len(tools)} (100%)")


def test_mcp_annotation_values_match_behaviour():
    _, table = _parse()
    for name, (ro, de, op, idem) in EXPECTED.items():
        assert table[name] == {"read_only": ro, "destructive": de, "open_world": op,
                               "idempotent": idem}, name
    # explicit examples from the M8ven brief
    assert table["check_studio_environment"]["read_only"] is True
    assert table["query_video_dom"]["read_only"] is True
    assert table["peek_frame"]["read_only"] is True
    assert table["inspect_output_video"]["read_only"] is True
    assert table["generate_voiceover"]["open_world"] is True
