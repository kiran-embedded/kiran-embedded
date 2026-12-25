#!/usr/bin/env python3
"""Compose modular src/svg/*.svg partials into assets/profile.svg and validate."""

from src.config import (
    BACKGROUND_COLOR,
    CANVAS_HEIGHT,
    CANVAS_WIDTH,
    LAYER_FILES,
    OUTPUT_SVG,
    SVG_SRC_DIR,
)
from src.validator import validate_svg


def load_partial(filename: str) -> str:
    """Read an SVG fragment from src/svg/."""
    return (SVG_SRC_DIR / filename).read_text(encoding="utf-8").strip()


def build() -> None:
    """Assemble all SVG partials, write assets/profile.svg, and validate SMIL/XML."""
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {CANVAS_WIDTH} {CANVAS_HEIGHT}" '
        f'width="{CANVAS_WIDTH}" height="{CANVAS_HEIGHT}" '
        f'preserveAspectRatio="xMidYMid meet">',
        load_partial("defs.svg"),
        f'<rect width="{CANVAS_WIDTH}" height="{CANVAS_HEIGHT}" fill="{BACKGROUND_COLOR}"/>',
        *(load_partial(layer) for layer in LAYER_FILES),
        "</svg>",
    ]

    OUTPUT_SVG.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_SVG.write_text("\n".join(parts) + "\n", encoding="utf-8")

    stats = validate_svg(OUTPUT_SVG)
    print(
        f"Built {OUTPUT_SVG.name}: {stats['bytes']:,} bytes | "
        f"{stats['animations']} animations | {stats['smil_errors']} SMIL errors"
    )


if __name__ == "__main__":
    build()
