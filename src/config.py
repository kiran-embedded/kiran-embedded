"""Centralized canvas, layer ordering, and output configuration."""

from pathlib import Path

# Root paths
ROOT_DIR = Path(__file__).resolve().parent.parent
SVG_SRC_DIR = ROOT_DIR / "src" / "svg"
OUTPUT_SVG = ROOT_DIR / "assets" / "profile.svg"
CONTRIB_PARTIAL_SVG = SVG_SRC_DIR / "contributions.svg"
GITHUB_USERNAME = "kiran-embedded"

# Master SVG canvas dimensions (includes 28px right gutter for RX return bus)
CANVAS_WIDTH = 1228
CANVAS_HEIGHT = 1708
CONTRIB_OFFSET_Y = 1412
CONTRIB_CANVAS_HEIGHT = 296
BACKGROUND_COLOR = "#000000"

# Obsidian + ruby-crimson contribution ramp indexed by GitHub contributionLevel
CONTRIB_LEVELS = ("NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE")
CONTRIB_COLORS = {
    "NONE": ("#13131a", "#252532"),
    "FIRST_QUARTILE": ("#5c0a1e", "#941434"),
    "SECOND_QUARTILE": ("#a60026", "#e00034"),
    "THIRD_QUARTILE": ("#e1062c", "#ff4769"),
    "FOURTH_QUARTILE": ("#ff4769", "#ffd1da"),
}

# Ordered SVG partial files composed into assets/profile.svg
LAYER_FILES = [
    "background.svg",
    "hero.svg",
    "bento.svg",
    "repos.svg",
    "footer_dock.svg",
    "signals.svg",
    "contributions.svg",
]
