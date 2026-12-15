"""Build theme-aware tech-stack icons from Simple Icons, with Devicon as a fallback.

SQL, REST APIs and CI/CD are original semantic marks. They are not brand logos.
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.request import Request, urlopen

OUT = Path(__file__).resolve().parents[1] / "assets" / "icons"
TILE_W, TILE_H = 116, 84
LIGHT_BG, DARK_BG = "#FFFFFF", "#101A2B"
LIGHT_INK, DARK_INK = "#18283B", "#E5EEF8"
LIGHT_LINE, DARK_LINE = "#D4DFEA", "#263750"

# (file, label, simple-icons slug or None, optional plate color for both themes)
ICONS = (
    ("vscode", "VS Code", None, None),
    ("git", "Git", "git", None),
    ("github", "GitHub", "github", None),
    ("docker", "Docker", "docker", None),
    ("cursor", "Cursor", "cursor", None),
    ("nodejs", "Node.js", "nodedotjs", None),
    ("npm", "npm", "npm", None),
    ("javascript", "JavaScript", "javascript", "#F7DF1E"),
    ("typescript", "TypeScript", "typescript", None),
    ("java", "Java", None, None),
    ("sql", "SQL", None, None),
    ("react", "React", "react", None),
    ("nextjs", "Next.js", "nextdotjs", None),
    ("tailwind", "Tailwind CSS", "tailwindcss", None),
    ("html5", "HTML5", "html5", None),
    ("css3", "CSS3", "css", None),
    ("rest", "REST APIs", None, None),
    ("postgresql", "PostgreSQL", "postgresql", None),
    ("firebase", "Firebase", "firebase", None),
    ("coolify", "Coolify", "coolify", None),
    ("vercel", "Vercel", "vercel", None),
    ("actions", "Actions", "githubactions", None),
    ("cicd", "CI/CD", None, None),
)


def fetch(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": "profile-icons"})
    with urlopen(request, timeout=30) as response:
        return response.read()


def simple_icons_version() -> str:
    payload = json.loads(fetch("https://registry.npmjs.org/simple-icons/latest").decode())
    return payload["version"]


def icon_paths(svg: bytes) -> tuple[list[str], float]:
    root = ET.fromstring(svg)
    view_box = root.get("viewBox", "0 0 24 24").split()
    width, height = float(view_box[2]), float(view_box[3])
    paths = [element.get("d") for element in root.iter() if element.tag.endswith("path") and element.get("d")]
    if not paths:
        raise ValueError("icon has no path")
    return paths, 24 / max(width, height)


def brand_colors(version: str) -> dict[str, str]:
    payload = json.loads(fetch(f"https://cdn.jsdelivr.net/npm/simple-icons@{version}/data/simple-icons.json").decode())
    return {item["slug"]: "#" + item["hex"] for item in payload}


def luminance(hex_color: str) -> float:
    value = hex_color.lstrip("#")
    channels = [int(value[index:index + 2], 16) / 255 for index in (0, 2, 4)]

    def curve(channel: float) -> float:
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    red, green, blue = (curve(channel) for channel in channels)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(left: str, right: str) -> float:
    lighter = max(luminance(left), luminance(right))
    darker = min(luminance(left), luminance(right))
    return (lighter + 0.05) / (darker + 0.05)


def colored_paths(svg: bytes) -> tuple[list[tuple[str, str]], float]:
    root = ET.fromstring(svg)
    view_box = root.get("viewBox", "0 0 24 24").split()
    scale = 24 / max(float(view_box[2]), float(view_box[3]))
    found = []
    for element in root.iter():
        if element.tag.endswith("path") and element.get("d"):
            found.append((element.get("d"), element.get("fill") or root.get("fill") or "#000000"))
    if not found:
        raise ValueError("icon has no path")
    return found, scale


def semantic_paths(name: str) -> list[str]:
    if name == "sql":
        return [
            "M3 3h18v3H3zm0 7.5h18v3H3zM3 18h18v3H3z",
            "M3 3h3v18H3zm7.5 0h3v18h-3zM18 3h3v18h-3z",
        ]
    if name == "rest":
        return [
            "M8 4 3.5 12 8 20h2.4L5.9 12 10.4 4z",
            "M16 4l4.5 8L16 20h-2.4l4.5-8L13.6 4z",
            "M13.6 4.2 11 19.8h2.2L15.8 4.2z",
        ]
    if name == "cicd":
        circles = []
        for center in (5, 12, 19):
            circles.append(
                f"M{center - 2.2} 12a2.2 2.2 0 1 0 4.4 0a2.2 2.2 0 1 0-4.4 0z"
            )
        circles.append("M7.2 10.8h2.6v2.4H7.2zM14.2 10.8h2.6v2.4h-2.6z")
        return circles
    raise KeyError(name)


def mix(origin: str, target: str, amount: float) -> str:
    def channels(value: str) -> list[int]:
        value = value.lstrip("#")
        return [int(value[index:index + 2], 16) for index in (0, 2, 4)]

    left, right = channels(origin), channels(target)
    mixed = [round(left[index] * (1 - amount) + right[index] * amount) for index in range(3)]
    return "#" + "".join(f"{channel:02X}" for channel in mixed)


def readable(color: str, background: str) -> str:
    if contrast(color, background) >= 3:
        return color
    toward = LIGHT_INK if luminance(background) > 0.5 else DARK_INK
    value = color.lstrip("#")
    channels = [int(value[index:index + 2], 16) for index in (0, 2, 4)]
    # Black and white marks use the theme ink. Chromatic marks keep their hue.
    if max(channels) - min(channels) < 16:
        return toward
    for step in range(1, 11):
        candidate = mix(color, toward, step / 10)
        if contrast(candidate, background) >= 4.5:
            return candidate
    return toward


def tile(label: str, paths: list[str], fill_light: str, fill_dark: str, plate: str | None, credit: str, colored: list[tuple[str, str]] | None = None, glyph_scale: float = 1) -> str:
    chip_light = plate or LIGHT_BG
    chip_dark = plate or DARK_BG
    border_light = plate or LIGHT_LINE
    border_dark = plate or DARK_LINE
    if colored:
        mark = "".join(f'<path fill="{color}" d="{path}"/>' for path, color in colored)
        mark_class = ""
    else:
        mark = "".join(f'<path d="{path}"/>' for path in paths)
        mark_class = "mark"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{TILE_W}" height="{TILE_H}" viewBox="0 0 {TILE_W} {TILE_H}" role="img">
<!-- {credit} -->
<title>{label}</title>
<style>
  .chip {{ fill: {chip_light}; stroke: {border_light}; }}
  .mark {{ fill: {fill_light}; }}
  .label {{ fill: {LIGHT_INK}; }}
  @media (prefers-color-scheme: dark) {{
    .chip {{ fill: {chip_dark}; stroke: {border_dark}; }}
    .mark {{ fill: {fill_dark}; }}
    .label {{ fill: {DARK_INK}; }}
  }}
</style>
<rect class="chip" x="34" y="4" width="48" height="48" rx="12" stroke-width="1"/>
<g class="{mark_class}" transform="translate(42 12) scale({1.3333 * glyph_scale:.4f})">{mark}</g>
<text class="label" x="{TILE_W / 2:.0f}" y="74" text-anchor="middle" font-family="Segoe UI, Helvetica, Arial, sans-serif" font-size="13">{label}</text>
</svg>
'''


def fills_for(brand: str, plate: str | None) -> tuple[str, str]:
    if plate:
        return "#24292F", "#24292F"
    return readable(brand, LIGHT_BG), readable(brand, DARK_BG)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    version = simple_icons_version()
    colors = brand_colors(version)
    print("simple-icons", version)
    for filename, label, slug, plate in ICONS:
        credit = "Original semantic mark, not a brand logo"
        colored = None
        paths: list[str] = []
        glyph_scale = 1.0
        if slug:
            svg = fetch(f"https://cdn.jsdelivr.net/npm/simple-icons@{version}/icons/{slug}.svg")
            paths, glyph_scale = icon_paths(svg)
            brand = colors[slug]
            credit = "Simple Icons (CC0)"
        elif filename == "java":
            colored, glyph_scale = colored_paths(fetch("https://cdn.jsdelivr.net/gh/devicons/devicon/icons/java/java-original.svg"))
            brand = "#E76F00"
            credit = "Devicon Java icon, MIT License, https://github.com/devicons/devicon"
        elif filename == "vscode":
            colored, glyph_scale = colored_paths(fetch("https://cdn.jsdelivr.net/gh/devicons/devicon/icons/vscode/vscode-original.svg"))
            brand = "#007ACC"
            credit = "Devicon VS Code icon, MIT License, https://github.com/devicons/devicon"
        else:
            brand, paths = "#087C72", semantic_paths(filename)
        light, dark = fills_for(brand, plate)
        if filename in {"sql", "rest", "cicd"}:
            light, dark = "#087C72", "#68E3CE"
        (OUT / f"{filename}.svg").write_text(tile(label, paths, light, dark, plate, credit, colored, glyph_scale))
        print(filename, brand, light, dark, f"scale {glyph_scale:.3f}")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
