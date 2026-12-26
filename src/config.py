"""Centralized canvas, layer ordering, and output configuration."""

from pathlib import Path

# Root paths
ROOT_DIR = Path(__file__).resolve().parent.parent
SVG_SRC_DIR = ROOT_DIR / "src" / "svg"
OUTPUT_SVG = ROOT_DIR / "assets" / "profile.svg"
CONTRIB_OUTPUT_SVG = ROOT_DIR / "assets" / "contributions.svg"
GITHUB_USERNAME = "kiran-embedded"

# Master SVG canvas dimensions (includes 28px right gutter for RX return bus)
CANVAS_WIDTH = 1228
CANVAS_HEIGHT = 1412
CONTRIB_CANVAS_HEIGHT = 288
BACKGROUND_COLOR = "#000000"

# Obsidian + ruby-crimson contribution ramp indexed by GitHub contributionLevel
CONTRIB_LEVELS = ("NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE")
CONTRIB_COLORS = {
    "NONE": ("#101015", "#1c1c24"),
    "FIRST_QUARTILE": ("#4d0818", "#7d102a"),
    "SECOND_QUARTILE": ("#960022", "#c4002e"),
    "THIRD_QUARTILE": ("#e1062c", "#ff2f54"),
    "FOURTH_QUARTILE": ("#ff3b5c", "#ffb3c1"),
}

# Ordered SVG partial files composed into assets/profile.svg
LAYER_FILES = [
    "background.svg",
    "hero.svg",
    "bento.svg",
    "repos.svg",
    "footer_dock.svg",
    "signals.svg",
]
