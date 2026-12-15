"""Shared palette for the profile banner and the repository-hosted cards."""

THEMES = {
    "dark": {
        "bg": "#0A101F",
        "surface": "#101A2B",
        "ink": "#E5EEF8",
        "muted": "#95A8BF",
        "line": "#263750",
        "accent": "#68E3CE",
    },
    "light": {
        "bg": "#F5F8FC",
        "surface": "#FFFFFF",
        "ink": "#18283B",
        "muted": "#52667B",
        "line": "#D4DFEA",
        "accent": "#087C72",
    },
}

# Cards sit side by side at 49% of the README. The streak SVG stays at the
# service's native height and grows in width so the rendered heights match.
CARD_WIDTH = 540
CARD_HEIGHT = 320
CARD_RADIUS = 13
STREAK_HEIGHT = 195
STREAK_WIDTH = round(STREAK_HEIGHT * CARD_WIDTH / (0.49 * CARD_HEIGHT))

LANG_COLORS = {
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "SCSS": "#c6538c",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "Python": "#3572A5",
    "Java": "#b07219",
    "Shell": "#89e051",
    "Dockerfile": "#384d54",
    "Vue": "#41b883",
    "PHP": "#4F5D95",
    "Go": "#00ADD8",
    "Rust": "#dea584",
    "C": "#555555",
    "C++": "#f34b7d",
    "Ruby": "#701516",
    "Swift": "#F05138",
    "Kotlin": "#A97BFF",
    "Dart": "#00B4AB",
    "Jupyter Notebook": "#DA5B0B",
}
LANG_FALLBACK = ("#68E3CE", "#7AA2F7", "#E0A36A", "#C792EA", "#F07178")
