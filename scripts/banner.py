"""Animated profile banners. Portrait processing parameters are fixed.

Grid 300×340, serpentine Floyd–Steinberg, contrast 1.3, autocontrast cutoff 1,
UnsharpMask radius 3 percent 140. Dots are SVG paths with crispEdges.
"""
from __future__ import annotations

import argparse
import io
import os
import xml.etree.ElementTree as ET
from pathlib import Path

import cairosvg
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps
from scipy.optimize import linear_sum_assignment

from theme import THEMES

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
GRID_W, GRID_H = 300, 340
BANNER_W, BANNER_H = 1180, 610
PARTICLES = 750
BANDS = 94
INTRO_GROUPS = 60
INTRO_SECONDS = 3.2
CYCLE = 14.2
# Hold and transition marks inside the repeating cycle. The intro runs once, before it.
CYCLE_MARKS = (0, 3, 4.3, 6.3, 7.6, 9.6, 10.9, 12.9, 14.2)
# Portrait band opacity: visible, fade out, hidden, fade back. Matches 3s / 4.3s / 12.9s / 14.2s.
BAND_KEYS = "0;0.2112676;0.3028169;0.9084507;1"
FONT_CANDIDATES = (
    "DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
)
# Inset chosen by rasterizing the portrait at the width GitHub uses for an 1180px
# banner in a ~900px column. A full 1×1 cell still forms runs up to ~85px.
# A 0.70 mark with crispEdges keeps every source point and limits connected
# runs to a few pixels, so the shirt no longer reads as horizontal rules.
DOT_MARK = 0.70
DOT_ORIGIN = (1 - DOT_MARK) / 2


def load_font(size: int) -> ImageFont.ImageFont:
    for candidate in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    raise OSError("DejaVu Sans Mono Bold was not found")


def dither(image: Image.Image) -> np.ndarray:
    values = np.asarray(image, dtype=float).copy() / 255
    out = np.zeros_like(values, dtype=bool)
    for y in range(GRID_H):
        step = 1 if y % 2 == 0 else -1
        columns = range(GRID_W) if step == 1 else range(GRID_W - 1, -1, -1)
        for x in columns:
            level = values[y, x]
            black = level >= 0.5
            out[y, x] = black
            error = level - int(black)
            for dx, dy, weight in ((step, 0, 7), (-step, 1, 3), (0, 1, 5), (step, 1, 1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < GRID_W and ny < GRID_H:
                    values[ny, nx] += error * weight / 16
    return out


def portrait_masks(photo: Path | None, mask_path: Path | None, crop: tuple[int, int, int, int] | None):
    if photo is None:
        return None, None
    image = ImageOps.exif_transpose(Image.open(photo)).convert("RGB")
    if crop:
        image = image.crop(crop)
    image = ImageOps.fit(image, (GRID_W, GRID_H), centering=(0.5, 0.42))
    rgb = np.asarray(image)
    if mask_path:
        mask_image = Image.open(mask_path).convert("L")
        if crop:
            mask_image = mask_image.crop(crop)
        mask = np.asarray(ImageOps.fit(mask_image, (GRID_W, GRID_H), centering=(0.5, 0.42))) > 127
    else:
        grab = np.zeros((GRID_H, GRID_W), np.uint8)
        background = np.zeros((1, 65), np.float64)
        foreground = np.zeros((1, 65), np.float64)
        cv2.grabCut(rgb, grab, (9, 4, GRID_W - 18, GRID_H - 5), background, foreground, 5, cv2.GC_INIT_WITH_RECT)
        mask = (grab == 1) | (grab == 3)
    gray = ImageOps.autocontrast(ImageOps.grayscale(image), cutoff=1)
    gray = ImageEnhance.Contrast(gray).enhance(1.3).filter(ImageFilter.UnsharpMask(radius=3, percent=140))
    dark_dots = dither(gray) & mask
    light_dots = dither(ImageOps.invert(gray)) & mask
    return dark_dots, light_dots


def logo_points(name: str) -> np.ndarray:
    if name == "glyph":
        canvas = Image.new("L", (240, 240))
        draw = ImageDraw.Draw(canvas)
        draw.text((120, 120), ">", font=load_font(230), fill=255, anchor="mm")
        alpha = np.asarray(canvas) > 100
    else:
        png = cairosvg.svg2png(url=str(ASSETS / "logos" / f"{name}.svg"), output_width=240, output_height=240)
        rendered = Image.open(io.BytesIO(png)).convert("RGBA")
        alpha = np.asarray(rendered)[:, :, 3] > 100
    y, x = np.where(alpha)
    points = np.column_stack([x + 30, y + 50])
    picker = np.random.default_rng(42)
    return points[picker.choice(len(points), PARTICLES, replace=False)]


def match(origin: np.ndarray, target: np.ndarray) -> np.ndarray:
    cost = ((origin[:, None, :] - target[None, :, :]) ** 2).sum(2)
    _, columns = linear_sum_assignment(cost)
    return target[columns]


def dot_path(points: np.ndarray) -> str:
    """One inset square per lit pixel. Neighbors do not share an edge."""
    if len(points) == 0:
        return ""
    mark = f"{DOT_MARK:.2f}".rstrip("0").rstrip(".")
    xs = points[:, 0].astype(int)
    ys = points[:, 1].astype(int)
    return "".join(f"M{x + DOT_ORIGIN:.2f} {y + DOT_ORIGIN:.2f}h{mark}v{mark}h-{mark}z" for x, y in zip(xs, ys))


def text(x, y, value, size=19, color="#E5EEF8", weight=400) -> str:
    return (
        f'<text x="{x}" y="{y}" font-family="ui-monospace,Consolas,monospace" '
        f'font-size="{size}" font-weight="{weight}" fill="{color}">{value}</text>'
    )


def validate_banner(path: Path) -> None:
    tree = ET.parse(path)
    root = tree.getroot()
    if not root.tag.endswith("svg"):
        raise ValueError(f"{path.name} is not an SVG")
    if root.get("width") != str(BANNER_W) or root.get("height") != str(BANNER_H):
        raise ValueError(f"{path.name} must be {BANNER_W}×{BANNER_H}")
    if root.get("viewBox") != f"0 0 {BANNER_W} {BANNER_H}":
        raise ValueError(f"{path.name} viewBox mismatch")
    if path.stat().st_size < 50_000:
        raise ValueError(f"{path.name} is unexpectedly small")


def build(photo: Path | None, mask_path: Path | None, crop, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    portraits = portrait_masks(photo, mask_path, crop)
    logos = [logo_points(name) for name in ("react", "glyph", "node")]
    rng = np.random.default_rng(17)
    counts = {}
    # Portrait marks stay inset. Traveling particles stay at 1.5px so the
    # logos remain readable once the banner is scaled to the profile column.
    offset, size = 0.0, 1.5
    # Integer placement. A fractional scale with crispEdges snaps thin rows into stripes.
    origin_x = 65 + (355 - GRID_W) // 2
    origin_y = 103 + (391 - GRID_H) // 2
    for theme_name, mask in zip(("dark", "light"), portraits):
        palette = THEMES[theme_name]
        if mask is not None:
            yy, xx = np.where(mask)
            points = np.column_stack([xx, yy])
            if len(points) == 0:
                raise ValueError(f"{theme_name} portrait produced no dots")
            choice = rng.choice(len(points), PARTICLES, replace=len(points) < PARTICLES)
            start = points[choice]
            remaining = points
        else:
            start = logos[0]
            remaining = np.empty((0, 2), int)
        react = match(start, logos[0])
        glyph = match(react, logos[1])
        node = match(glyph, logos[2])
        states = [start, start, react, react, glyph, glyph, node, node, start]
        key_times = ";".join(str(round(mark / CYCLE, 7)) for mark in CYCLE_MARKS)
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{BANNER_W}" height="{BANNER_H}" '
            f'viewBox="0 0 {BANNER_W} {BANNER_H}" role="img" '
            f'aria-label="Miguel Alvares Vitorino developer profile">',
            "<style>"
            ".still{display:none}"
            "@media(prefers-reduced-motion:reduce){.moving{display:none}.still{display:inline}}"
            "</style>",
            f'<rect width="{BANNER_W}" height="{BANNER_H}" rx="20" fill="{palette["bg"]}"/>',
            f'<rect x="12" y="12" width="1156" height="586" rx="15" fill="none" stroke="{palette["line"]}"/>',
            f'<path d="M12 65H1168" stroke="{palette["line"]}"/>',
        ]
        for index, color in enumerate(("#F87171", "#FBBF24", "#34D399")):
            parts.append(f'<circle cx="{38 + index * 22}" cy="39" r="5" fill="{color}"/>')
        parts += [
            text(110, 45, "profile.sh -live", 17, palette["muted"]),
            text(1010, 45, "● ONLINE", 15, palette["accent"]),
            f'<rect x="30" y="85" width="425" height="493" rx="12" fill="{palette["surface"]}" stroke="{palette["line"]}"/>',
            f'<rect x="65" y="103" width="355" height="391" rx="7" fill="none" stroke="{palette["line"]}"/>',
            f'<g transform="translate({origin_x} {origin_y})" fill="{palette["accent"]}" shape-rendering="crispEdges">',
        ]
        if len(remaining):
            order = rng.permutation(len(remaining))
            groups = np.empty(len(remaining), int)
            groups[order] = np.arange(len(remaining)) % INTRO_GROUPS
            bands = (remaining[:, 1] * BANDS // GRID_H).clip(0, BANDS - 1)
            parts.append('<g class="moving">')
            for band in range(BANDS):
                dx = int(rng.integers(-28, 29))
                dy = int(rng.integers(-18, 19))
                parts.append(
                    "<g>"
                    f'<animateTransform attributeName="transform" type="translate" '
                    f'values="0 0;0 0;{dx} {dy};{dx} {dy};0 0" keyTimes="{BAND_KEYS}" '
                    f'begin="{INTRO_SECONDS}s" dur="{CYCLE}s" repeatCount="indefinite"/>'
                    f'<animate attributeName="opacity" values="1;1;0;0;1" keyTimes="{BAND_KEYS}" '
                    f'begin="{INTRO_SECONDS}s" dur="{CYCLE}s" repeatCount="indefinite"/>'
                )
                for group in range(INTRO_GROUPS):
                    cohort = remaining[(bands == band) & (groups == group)]
                    if len(cohort) == 0:
                        continue
                    begin = group * 2 / INTRO_GROUPS
                    parts.append(
                        f'<path d="{dot_path(cohort)}" opacity="0">'
                        f'<animate attributeName="opacity" from="0" to="1" begin="{begin:.3f}s" '
                        f'dur="1.2s" fill="freeze"/></path>'
                    )
                parts.append("</g>")
            parts.append("</g>")
        still_points = remaining if len(remaining) else start
        parts.append(f'<path class="still" d="{dot_path(still_points)}"/>')
        parts.append('<g class="moving">')

        def coordinate(value: float) -> str:
            if offset == 0:
                return str(int(value))
            return f"{float(value) + offset:.2f}"

        for index in range(PARTICLES):
            x = coordinate(start[index, 0])
            y = coordinate(start[index, 1])
            vx = ";".join(coordinate(state[index, 0]) for state in states)
            vy = ";".join(coordinate(state[index, 1]) for state in states)
            opacity = 0 if len(remaining) else 1
            fade = ""
            if len(remaining):
                fade = (
                    f'<animate attributeName="opacity" values="0;0;1;1;0" keyTimes="{BAND_KEYS}" '
                    f'begin="{INTRO_SECONDS}s" dur="{CYCLE}s" repeatCount="indefinite"/>'
                )
            parts.append(
                f'<rect x="{x}" y="{y}" width="{size}" height="{size}" opacity="{opacity}">'
                f'<animate attributeName="x" values="{vx}" keyTimes="{key_times}" '
                f'begin="{INTRO_SECONDS}s" dur="{CYCLE}s" repeatCount="indefinite"/>'
                f'<animate attributeName="y" values="{vy}" keyTimes="{key_times}" '
                f'begin="{INTRO_SECONDS}s" dur="{CYCLE}s" repeatCount="indefinite"/>'
                f"{fade}</rect>"
            )
        parts += [
            "</g></g>",
            text(48, 526, "MIGUEL ALVARES VITORINO", 23, palette["ink"], 700),
            text(48, 551, "Full-Stack Developer | Frontend &amp; Web", 15, palette["muted"]),
            text(490, 111, "$ whoami", 19, palette["accent"]),
            text(490, 149, "Miguel Alvares Vitorino", 32, palette["ink"], 700),
            text(490, 180, "Full-Stack Developer | Frontend &amp; Web", 20, palette["muted"]),
            text(490, 218, "Franca, Brasil  /  Ensino Médio Completo", 17, palette["muted"]),
            text(490, 259, "$ stack --list", 19, palette["accent"]),
        ]
        rows = (
            ("TOOLCHAIN", "VS Code · Git · GitHub · Docker · Cursor · npm"),
            ("LANGUAGES", "JavaScript · TypeScript · Java · SQL"),
            ("FRONTEND", "React · Next.js · Tailwind CSS · HTML5/CSS3"),
            ("BACKEND", "Node.js · REST APIs"),
            ("DATABASE", "PostgreSQL · Firebase"),
            ("INFRA", "Docker · Coolify · Firebase · Vercel · CI/CD"),
        )
        for index, (label, value) in enumerate(rows):
            y = 296 + index * 36
            parts.extend((text(490, y, label, 15, palette["accent"], 700), text(625, y, value, 16, palette["ink"])))
        parts += [
            f'<path d="M490 505H1140" stroke="{palette["line"]}"/>',
            text(490, 542, "$ status", 18, palette["accent"]),
            text(490, 570, "Building + Developing + Shipping", 21, palette["ink"], 700),
            "</svg>",
        ]
        destination = out_dir / f"{theme_name}.svg"
        temporary = destination.with_suffix(".svg.tmp")
        temporary.write_text("".join(parts))
        validate_banner(temporary)
        os.replace(temporary, destination)
        counts[theme_name] = int(mask.sum()) if mask is not None else 0
    return counts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--photo", type=Path)
    parser.add_argument("--mask", type=Path)
    parser.add_argument("--crop", nargs=4, type=int)
    parser.add_argument("--out", type=Path, default=ASSETS)
    args = parser.parse_args()
    crop = tuple(args.crop) if args.crop else None
    counts = build(args.photo, args.mask, crop, args.out)
    print("dots", counts)


if __name__ == "__main__":
    main()
