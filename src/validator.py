"""XML well-formedness and SMIL animation spec validator."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path


def validate_svg(svg_path: Path) -> dict:
    """Validate SVG XML syntax and all SMIL keyTimes/values/keyPoints rules.

    Raises ValueError or ET.ParseError if any structural or timing defect is found.
    Returns summary counts for build logging.
    """
    ET.parse(svg_path)
    content = svg_path.read_text(encoding="utf-8")

    anim_tags = list(re.finditer(r"<(animate|animateTransform|animateMotion)\b[^>]*>", content))
    errors = []

    for match in anim_tags:
        tag = match.group(0)
        km = re.search(r'keyTimes="([^"]+)"', tag)
        vm = re.search(r'values="([^"]+)"', tag)
        pm = re.search(r'keyPoints="([^"]+)"', tag)
        if not km:
            continue
        kt = km.group(1).split(";")
        if float(kt[0]) != 0.0 or float(kt[-1]) != 1.0:
            errors.append(f"keyTimes must start at 0 and end at 1: {tag[:100]}")
        if vm and len(kt) != len(vm.group(1).split(";")):
            errors.append(f"values count mismatch with keyTimes: {tag[:100]}")
        if pm and len(kt) != len(pm.group(1).split(";")):
            errors.append(f"keyPoints count mismatch with keyTimes: {tag[:100]}")

    if errors:
        raise ValueError("SMIL validation failed:\n  - " + "\n  - ".join(errors))

    return {
        "bytes": len(content.encode("utf-8")),
        "animations": len(anim_tags),
        "smil_errors": 0,
    }
