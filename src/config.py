"""Centralized canvas, layer ordering, and output configuration."""

from pathlib import Path

# Root paths
ROOT_DIR = Path(__file__).resolve().parent.parent
SVG_SRC_DIR = ROOT_DIR / "src" / "svg"
OUTPUT_SVG = ROOT_DIR / "assets" / "profile.svg"

# Master SVG canvas dimensions (includes 28px right gutter for RX return bus)
CANVAS_WIDTH = 1228
CANVAS_HEIGHT = 1412
BACKGROUND_COLOR = "#000000"

# Ordered SVG partial files composed into assets/profile.svg
LAYER_FILES = [
    "background.svg",
    "hero.svg",
    "bento.svg",
    "repos.svg",
    "footer_dock.svg",
    "signals.svg",
]
