"""Repository-hosted SVG cards from the public GitHub API. No third-party stats service."""
from __future__ import annotations

import collections
import html
import json
import os
import urllib.request
from pathlib import Path

from theme import CARD_HEIGHT, CARD_RADIUS, CARD_WIDTH, LANG_COLORS, LANG_FALLBACK, THEMES

ASSETS = Path(__file__).resolve().parents[1] / "assets"
USER = "MiguelAlvaresv"


def get(path: str):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-cards"}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request("https://api.github.com" + path, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def collect():
    user = get(f"/users/{USER}")
    repos = []
    for page in range(1, 100):
        batch = get(f"/users/{USER}/repos?per_page=100&page={page}&type=owner")
        repos.extend(batch)
        if len(batch) < 100:
            break
    repos = [repo for repo in repos if not repo["fork"]]
    languages: collections.Counter[str] = collections.Counter()
    for repo in repos:
        languages.update(get(f"/repos/{repo['full_name']}/languages"))
    if not languages:
        raise SystemExit("GitHub returned no language bytes for the public repositories")
    return user, repos, languages


def color_for(name: str, index: int) -> str:
    return LANG_COLORS.get(name, LANG_FALLBACK[index % len(LANG_FALLBACK)])


def shell(theme: str, body: str, label: str) -> str:
    palette = THEMES[theme]
    # Dark cards use the banner background; light cards use the white surface.
    fill = palette["bg"] if theme == "dark" else palette["surface"]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{CARD_WIDTH}" height="{CARD_HEIGHT}" '
        f'viewBox="0 0 {CARD_WIDTH} {CARD_HEIGHT}" role="img" aria-label="{html.escape(label)}">'
        f'<rect x="1" y="1" width="{CARD_WIDTH - 2}" height="{CARD_HEIGHT - 2}" rx="{CARD_RADIUS}" '
        f'fill="{fill}" stroke="{palette["line"]}"/>'
        f'<g font-family="Segoe UI, Helvetica, Arial, sans-serif">{body}</g></svg>'
    )


def stats_card(theme: str, rows: list[tuple[str, str]]) -> str:
    palette = THEMES[theme]
    body = (
        f'<text x="28" y="42" font-size="22" font-weight="700" fill="{palette["accent"]}">'
        f"GitHub statistics</text>"
    )
    for index, (label, value) in enumerate(rows):
        y = 96 + index * 42
        body += (
            f'<text x="28" y="{y}" font-size="18" fill="{palette["muted"]}">'
            f"{html.escape(label)}</text>"
            f'<text x="{CARD_WIDTH - 28}" y="{y}" font-size="22" font-weight="700" '
            f'text-anchor="end" fill="{palette["ink"]}">'
            f"{html.escape(value)}</text>"
        )
        if index < len(rows) - 1:
            body += (
                f'<path d="M28 {y + 16}H{CARD_WIDTH - 28}" stroke="{palette["line"]}" stroke-width="1"/>'
            )
    return shell(theme, body, "GitHub statistics")


def language_card(theme: str, ranked: list[tuple[str, int]], total: int) -> str:
    palette = THEMES[theme]
    shown = ranked[:5]
    shown_bytes = sum(value for _, value in shown)
    remainder = max(total - shown_bytes, 0)
    body = (
        f'<text x="28" y="40" font-size="22" font-weight="700" fill="{palette["accent"]}">'
        f"Top languages</text>"
    )
    bar_x, bar_y, bar_w, bar_h = 28, 58, CARD_WIDTH - 56, 16
    body += (
        f'<clipPath id="lang-bar"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="8"/></clipPath>'
        f'<g clip-path="url(#lang-bar)">'
    )
    cursor = bar_x
    segments = [(name, value, color_for(name, index)) for index, (name, value) in enumerate(shown)]
    if remainder:
        segments.append(("Other", remainder, palette["line"]))
    for name, value, color in segments:
        width = bar_w * value / total
        body += f'<rect x="{cursor:.2f}" y="{bar_y}" width="{width:.2f}" height="{bar_h}" fill="{color}"/>'
        cursor += width
    body += "</g>"
    track = CARD_WIDTH - 56
    for index, (name, value) in enumerate(shown):
        y = 112 + index * 36
        share = value / total
        color = color_for(name, index)
        body += (
            f'<rect x="28" y="{y - 12}" width="12" height="12" rx="3" fill="{color}"/>'
            f'<text x="50" y="{y}" font-size="18" fill="{palette["ink"]}">{html.escape(name)}</text>'
            f'<text x="{CARD_WIDTH - 28}" y="{y}" font-size="18" font-weight="700" text-anchor="end" '
            f'fill="{palette["ink"]}">{share:.1%}</text>'
            f'<rect x="28" y="{y + 8}" width="{track}" height="6" rx="3" fill="{palette["line"]}"/>'
            f'<rect x="28" y="{y + 8}" width="{track * share:.2f}" height="6" rx="3" fill="{color}"/>'
        )
    body += (
        f'<text x="28" y="302" font-size="13" fill="{palette["muted"]}">'
        f"Percentages show public code volume, not skill level.</text>"
    )
    return shell(theme, body, "Top languages by public code volume")


def main() -> None:
    user, repos, languages = collect()
    rows = [
        ("Public repositories", str(user["public_repos"])),
        ("Stars earned (non-forks)", str(sum(repo["stargazers_count"] for repo in repos))),
        ("Forks received", str(sum(repo["forks_count"] for repo in repos))),
        ("Followers", str(user["followers"])),
        ("Following", str(user["following"])),
    ]
    total = sum(languages.values())
    ranked = languages.most_common()
    for theme in ("dark", "light"):
        (ASSETS / f"stats-{theme}.svg").write_text(stats_card(theme, rows))
        (ASSETS / f"langs-{theme}.svg").write_text(language_card(theme, ranked, total))
    print("stats", rows)
    print("languages", [(name, f"{value / total:.1%}") for name, value in ranked[:5]])


if __name__ == "__main__":
    main()
