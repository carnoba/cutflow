from __future__ import annotations

if __package__ in (None, ""):
    import sys as _sys
    from pathlib import Path as _Path
    _sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

import argparse
from pathlib import Path

PRESETS = {
    "phonk_dark": "eq=contrast=1.15:brightness=-0.04:saturation=1.20,unsharp=5:5:0.40:5:5:0.0",
    "anime_vivid": "eq=contrast=1.14:saturation=1.35:gamma=1.02,unsharp=5:5:0.35:5:5:0.0",
    "anime_halation": "eq=contrast=1.10:saturation=1.20:gamma=1.03,curves=preset=lighter",
    "teal_orange": "colorbalance=rs=0.25:gs=-0.05:bs=-0.20:rm=0.10:gm=0.0:bm=-0.10:rh=0.05:gh=0.0:bh=0.10,eq=contrast=1.08:saturation=1.10",
    "cyberpunk_neon": "eq=contrast=1.18:saturation=1.45, colorbalance=rs=-0.1:bs=0.25:gs=0.05:rm=0.15:bm=0.2:rh=0.1:bh=0.15",
    "kodak_warm": "colortemperature=temperature=4500,eq=contrast=1.06:saturation=1.12,unsharp=5:5:0.15:5:5:0.0",
    "bleach_bypass": "eq=contrast=1.25:saturation=0.55:brightness=-0.02,unsharp=5:5:0.30:5:5:0.0",
    "noir_contrast": "hue=s=0,eq=contrast=1.30:brightness=-0.03",
    "vhs_90s": "noise=alls=12:allf=t+u,eq=saturation=0.85:contrast=1.08,colorbalance=rs=0.08:bs=-0.05",
    "saas_crisp": "eq=contrast=1.06:saturation=1.05:brightness=0.01,unsharp=5:5:0.20:5:5:0.0",
    "moody_forest": "colorbalance=gs=0.15:bs=-0.05:rm=-0.05,eq=contrast=1.10:saturation=1.05:brightness=-0.02",
    "golden_hour": "colortemperature=temperature=3800,eq=contrast=1.05:saturation=1.15:gamma=1.03",
    "neutral": "eq=contrast=1.0:saturation=1.0",
}


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def _apply_preset_math(r: float, g: float, b: float, preset: str) -> tuple[float, float, float]:
    # lightweight approximations for LUT generation
    if preset == "phonk_dark":
        r, g, b = r * 1.08, g * 1.02, b * 1.05
        r, g, b = (r - 0.5) * 1.15 + 0.48, (g - 0.5) * 1.15 + 0.48, (b - 0.5) * 1.15 + 0.48
    elif preset == "anime_vivid":
        l = 0.299 * r + 0.587 * g + 0.114 * b
        r, g, b = l + (r - l) * 1.35, l + (g - l) * 1.35, l + (b - l) * 1.35
        r, g, b = (r - 0.5) * 1.12 + 0.5, (g - 0.5) * 1.12 + 0.5, (b - 0.5) * 1.12 + 0.5
    elif preset == "teal_orange":
        r, b = r * 1.08 + 0.02, b * 0.92 + 0.04
        g = g * 0.98
    elif preset == "cyberpunk_neon":
        r, b = r * 1.05, b * 1.20
        g = g * 1.02
        l = 0.299 * r + 0.587 * g + 0.114 * b
        r, g, b = l + (r - l) * 1.35, l + (g - l) * 1.35, l + (b - l) * 1.35
    elif preset == "kodak_warm":
        r, b = r * 1.08, b * 0.90
    elif preset == "bleach_bypass":
        l = 0.299 * r + 0.587 * g + 0.114 * b
        r, g, b = l + (r - l) * 0.55, l + (g - l) * 0.55, l + (b - l) * 0.55
        r, g, b = (r - 0.5) * 1.25 + 0.5, (g - 0.5) * 1.25 + 0.5, (b - 0.5) * 1.25 + 0.5
    elif preset == "noir_contrast":
        l = 0.299 * r + 0.587 * g + 0.114 * b
        r = g = b = (l - 0.5) * 1.3 + 0.5
    elif preset == "vhs_90s":
        l = 0.299 * r + 0.587 * g + 0.114 * b
        r, g, b = l + (r - l) * 0.85, l + (g - l) * 0.85, l + (b - l) * 0.85
        r, b = r * 1.05, b * 0.95
    elif preset == "saas_crisp":
        r, g, b = (r - 0.5) * 1.06 + 0.505, (g - 0.5) * 1.06 + 0.505, (b - 0.5) * 1.06 + 0.505
    elif preset == "moody_forest":
        g, r = g * 1.08, r * 0.96
    elif preset == "golden_hour":
        r, b = r * 1.10, b * 0.88
        l = 0.299 * r + 0.587 * g + 0.114 * b
        r, g, b = l + (r - l) * 1.15, l + (g - l) * 1.15, l + (b - l) * 1.15
    elif preset == "anime_halation":
        r, g, b = (r - 0.5) * 1.08 + 0.52, (g - 0.5) * 1.08 + 0.52, (b - 0.5) * 1.08 + 0.52
        l = 0.299 * r + 0.587 * g + 0.114 * b
        r, g, b = l + (r - l) * 1.2, l + (g - l) * 1.2, l + (b - l) * 1.2
    return _clamp(r), _clamp(g), _clamp(b)


def generate_cube(preset: str, out: Path, size: int = 17) -> Path:
    if preset not in PRESETS:
        raise SystemExit(f"unknown preset: {preset}")
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"TITLE \"{preset}\"", f"LUT_3D_SIZE {size}", "DOMAIN_MIN 0.0 0.0 0.0", "DOMAIN_MAX 1.0 1.0 1.0", ""]
    for bi in range(size):
        for gi in range(size):
            for ri in range(size):
                r, g, b = ri / (size - 1), gi / (size - 1), bi / (size - 1)
                rr, gg, bb = _apply_preset_math(r, g, b, preset)
                lines.append(f"{rr:.6f} {gg:.6f} {bb:.6f}")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def grade_filter(preset: str = "neutral", lut: str | None = None) -> str:
    if lut:
        lut_path = Path(lut).as_posix().replace(":", "\\:")
        return f"lut3d='{lut_path}'"
    if preset not in PRESETS:
        raise SystemExit(f"unknown color preset: {preset}. choices={sorted(PRESETS)}")
    return PRESETS[preset]


def main() -> None:
    ap = argparse.ArgumentParser(description="Color grade filter / .cube LUT generator.")
    ap.add_argument("--preset", default="neutral", choices=sorted(PRESETS))
    ap.add_argument("--lut", default=None, help="path to .cube LUT (overrides preset)")
    ap.add_argument("--generate-cube", type=Path, default=None, help="write a .cube 3D LUT file")
    ap.add_argument("--cube-size", type=int, default=17)
    args = ap.parse_args()
    if args.generate_cube:
        p = generate_cube(args.preset, args.generate_cube, size=args.cube_size)
        print(f"cube -> {p}")
        return
    print(grade_filter(args.preset, args.lut))


if __name__ == "__main__":
    main()

