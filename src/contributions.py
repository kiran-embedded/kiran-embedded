#!/usr/bin/env python3
"""Fetch GitHub contribution calendar, emit src/svg/contributions.svg, and rebuild profile.svg."""

from __future__ import annotations

import datetime as dt
import json
import os
import random
import subprocess
import urllib.error
import urllib.request
from xml.sax.saxutils import escape

from src.config import (
    CONTRIB_COLORS,
    CONTRIB_LEVELS,
    CONTRIB_OFFSET_Y,
    CONTRIB_PARTIAL_SVG,
    GITHUB_USERNAME,
)

CARD_WIDTH = 1200
CARD_Y = 8
CARD_H = 278

GRID_X = 94
GRID_Y = 108
CELL = 14
GAP = 6
STEP = CELL + GAP
ROWS = 7

CYCLE = 5.4  # seconds per single-rail collision -> split -> return cycle
CENTER_X = 600
RAIL_Y = 78  # single ultra-clean horizontal rail strictly above month labels (baseline y=96)
DOCK_PORTS = (141, 447, 753, 1059)
COLLECT_Y = -10  # single clean horizontal bus between dock pills (y=-26) and card top (y=8)

# Probability weights for active-dot sparkle hits based on contribution intensity.
HIT_PROBABILITY = {
    "NONE": 0.0,
    "FIRST_QUARTILE": 0.35,
    "SECOND_QUARTILE": 0.58,
    "THIRD_QUARTILE": 0.80,
    "FOURTH_QUARTILE": 1.00,
}

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""

MONTH_ABBR = ("", "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")


def fetch_calendar(username: str = GITHUB_USERNAME) -> dict:
    """Fetch contributionCalendar via GITHUB_TOKEN HTTP API or `gh` CLI."""
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode("utf-8")
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=payload,
            headers={
                "Authorization": f"bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": "kiran-embedded-contrib-svg",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"GitHub GraphQL request failed: HTTP {exc.code}") from exc
    else:
        proc = subprocess.run(
            ["gh", "api", "graphql", "-f", f"query={GRAPHQL_QUERY}", "-f", f"login={username}"],
            check=True,
            capture_output=True,
            text=True,
        )
        data = json.loads(proc.stdout)

    if data.get("errors"):
        raise RuntimeError(f"GitHub GraphQL returned errors: {data['errors']}")
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def compute_stats(calendar: dict) -> dict:
    """Calculate total contributions, active days, streaks, and peak day."""
    days = [d for w in calendar["weeks"] for d in w["contributionDays"]]
    days.sort(key=lambda d: d["date"])

    active_days = sum(1 for d in days if d["contributionCount"] > 0)
    peak_day = max(days, key=lambda d: d["contributionCount"], default={"contributionCount": 0, "date": ""})

    longest = 0
    run = 0
    for d in days:
        if d["contributionCount"] > 0:
            run += 1
            if run > longest:
                longest = run
        else:
            run = 0

    current = 0
    trimmed = days[:]
    if trimmed and trimmed[-1]["contributionCount"] == 0:
        trimmed.pop()
    for d in reversed(trimmed):
        if d["contributionCount"] > 0:
            current += 1
        else:
            break

    return {
        "total": int(calendar.get("totalContributions", 0)),
        "active_days": active_days,
        "longest_streak": longest,
        "current_streak": current,
        "peak_count": int(peak_day["contributionCount"]),
    }


def _stat_pill(x: float, y: float, w: float, label: str, value: str, accent: bool = False) -> str:
    """Render a compact dark glass metric pill in the card header."""
    stroke = "#ff1e42" if accent else "#ffffff"
    stroke_opacity = "0.48" if accent else "0.12"
    val_color = "#ffb3c1" if accent else "#f8f8fa"
    return (
        f'<g>'
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="38" rx="9" '
        f'fill="#09090d" stroke="{stroke}" stroke-opacity="{stroke_opacity}" stroke-width="1"/>'
        f'<text x="{x + 12:.1f}" y="{y + 14:.1f}" class="m" font-size="8.5" '
        f'letter-spacing="1.2" fill="#9292a6">{escape(label)}</text>'
        f'<text x="{x + 12:.1f}" y="{y + 30:.1f}" class="m" font-size="13.5" '
        f'font-weight="700" fill="{val_color}">{escape(value)}</text>'
        f'</g>'
    )


def _spark_burst(cx: float, cy: float, hit_t: float, count: int = 8, radius: float = 26.0) -> str:
    """Emit crisp radial micro-sparks radiating outward when the main ball collides & splits."""
    rng = random.Random(int(cx * 13 + cy * 7))
    parts: list[str] = []
    t_pre = max(0.01, hit_t - 0.008)
    t_mid = min(0.96, hit_t + 0.055)
    t_end = min(0.99, hit_t + 0.115)

    for i in range(count):
        angle_deg = (360.0 / count) * i + rng.uniform(-12.0, 12.0)
        import math

        rad = math.radians(angle_deg)
        dist = radius * rng.uniform(0.65, 1.25)
        tx = cx + math.cos(rad) * dist
        ty = cy + math.sin(rad) * dist
        color = "#ffd1da" if i % 2 == 0 else "#ff3b5c"
        r_size = rng.uniform(1.2, 2.0)
        parts.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r_size:.1f}" fill="{color}" opacity="0">'
            f'<animate attributeName="cx" values="{cx:.1f};{cx:.1f};{tx:.1f};{tx:.1f}" '
            f'keyTimes="0;{t_pre:.3f};{t_end:.3f};1" dur="{CYCLE:.1f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="cy" values="{cy:.1f};{cy:.1f};{ty:.1f};{ty:.1f}" '
            f'keyTimes="0;{t_pre:.3f};{t_end:.3f};1" dur="{CYCLE:.1f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0;0;1;0.55;0;0" '
            f'keyTimes="0;{t_pre:.3f};{hit_t:.3f};{t_mid:.3f};{t_end:.3f};1" '
            f'dur="{CYCLE:.1f}s" repeatCount="indefinite"/>'
            f'</circle>'
        )
    return "".join(parts)


def _build_single_rail_and_collision() -> str:
    """Single ultra-clean collector rail -> center collision -> sparkling split balls -> RX return."""
    # Collision happens at t = 0.22 of CYCLE at (CENTER_X=600, RAIL_Y=78).
    hit_t = 0.22
    t_pre = hit_t - 0.015
    t_peak = hit_t + 0.015
    t_fade = hit_t + 0.11

    # Single clean dock collector bar feeding one center drop into (600, RAIL_Y).
    dock_stubs = "".join(
        f'<line x1="{px}" y1="-26" x2="{px}" y2="{COLLECT_Y}" stroke="#2f0713" stroke-width="1.4"/>'
        f'<circle cx="{px}" cy="-26" r="2.0" fill="#ff4769" opacity="0.85"/>'
        for px in DOCK_PORTS
    )

    # Split paths:
    #   - Left rail ball: shoots left from (600,78) -> (46,78) -> bounces back right to (1214,78) -> up RX bus (1214,-124)
    #   - Right rail ball: shoots right from (600,78) -> (1214,78) -> straight up RX bus (1214,-124)
    left_spark_d = f"M{CENTER_X},{RAIL_Y} H46 H1214 V-124"
    right_spark_d = f"M{CENTER_X},{RAIL_Y} H1214 V-124"
    drop_d = f"M{CENTER_X},{COLLECT_Y} V{RAIL_Y}"

    return f"""
  <!-- Single clean dock collector bus (zero crossing lines) -->
  <g fill="none" stroke-linecap="round" stroke-linejoin="round" pointer-events="none">
    {dock_stubs}
    <line x1="{DOCK_PORTS[0]}" y1="{COLLECT_Y}" x2="{DOCK_PORTS[-1]}" y2="{COLLECT_Y}" stroke="#2f0713" stroke-width="1.5"/>
    <line x1="{DOCK_PORTS[0]}" y1="{COLLECT_Y}" x2="{DOCK_PORTS[-1]}" y2="{COLLECT_Y}" stroke="#ff1e42" stroke-width="1.5" stroke-dasharray="42 260" opacity="0.85">
      <animate attributeName="stroke-dashoffset" values="302;0" dur="3.4s" repeatCount="indefinite"/>
    </line>
    <!-- Single center drop straight through open header bay -->
    <line id="cDropRail" x1="{CENTER_X}" y1="{COLLECT_Y}" x2="{CENTER_X}" y2="{RAIL_Y}" stroke="#3b0916" stroke-width="1.6"/>
    <path id="cDropPath" d="{drop_d}" stroke="none"/>
    <circle cx="{CENTER_X}" cy="{COLLECT_Y}" r="2.6" fill="#ff4769"/>
    <circle cx="{CENTER_X}" cy="{CARD_Y}" r="3.0" fill="#18040a" stroke="#ff4769" stroke-width="1.15"/>

    <!-- Single ultra-clean horizontal rail inside card (strictly above month labels) -->
    <line x1="46" y1="{RAIL_Y}" x2="1154" y2="{RAIL_Y}" stroke="#ffffff" stroke-opacity="0.10" stroke-width="1.1"/>
    <line x1="46" y1="{RAIL_Y}" x2="1214" y2="{RAIL_Y}" stroke="#3a0814" stroke-width="1.2" opacity="0.85"/>
    <path id="cLeftSplit" d="{left_spark_d}" stroke="none"/>
    <path id="cRightSplit" d="{right_spark_d}" stroke="none"/>

    <!-- Right-gutter RX RETURN bus -->
    <line x1="1214" y1="-124" x2="1214" y2="{RAIL_Y}" stroke="#2f0713" stroke-width="1.4"/>
    <line x1="1214" y1="-124" x2="1214" y2="{RAIL_Y}" stroke="#ff1e42" stroke-width="1.5" stroke-dasharray="30 190" opacity="0.88">
      <animate attributeName="stroke-dashoffset" values="220;0" dur="3.6s" repeatCount="indefinite"/>
    </line>
    <rect x="1197" y="{RAIL_Y - 5}" width="6" height="10" rx="1.5" fill="#18040a" stroke="#ff4769" stroke-width="1.0"/>
    <circle cx="{CENTER_X}" cy="{RAIL_Y}" r="3.6" fill="#18040a" stroke="#ff5c77" stroke-width="1.2"/>
  </g>

  <!-- Main descending neural ball -> collides at (600, 78) -->
  <g pointer-events="none">
    <circle r="6.8" fill="#ff1e42" opacity="0" filter="url(#cDotGlow)">
      <animateMotion dur="{CYCLE:.1f}s" keyPoints="0;1;1" keyTimes="0;{hit_t:.3f};1" calcMode="linear" repeatCount="indefinite">
        <mpath href="#cDropPath"/>
      </animateMotion>
      <animate attributeName="opacity" values="0;0.42;0.42;0;0" keyTimes="0;0.03;{t_pre:.3f};{t_peak:.3f};1" dur="{CYCLE:.1f}s" repeatCount="indefinite"/>
    </circle>
    <circle r="3.3" fill="#ffd1da" stroke="#ff1e42" stroke-width="1.1" opacity="0">
      <animateMotion dur="{CYCLE:.1f}s" keyPoints="0;1;1" keyTimes="0;{hit_t:.3f};1" calcMode="linear" repeatCount="indefinite">
        <mpath href="#cDropPath"/>
      </animateMotion>
      <animate attributeName="opacity" values="0;1;1;0;0" keyTimes="0;0.03;{t_pre:.3f};{t_peak:.3f};1" dur="{CYCLE:.1f}s" repeatCount="indefinite"/>
    </circle>

    <!-- Collision shockwave ring + radial sparkle burst at (600, 78) -->
    <circle cx="{CENTER_X}" cy="{RAIL_Y}" r="4" fill="none" stroke="#ffd1da" stroke-width="1.6" opacity="0">
      <animate attributeName="r" values="3;3;20;28;3" keyTimes="0;{t_pre:.3f};{t_peak + 0.03:.3f};{t_fade:.3f};1" dur="{CYCLE:.1f}s" repeatCount="indefinite"/>
      <animate attributeName="opacity" values="0;0;0.95;0;0" keyTimes="0;{t_pre:.3f};{hit_t:.3f};{t_fade:.3f};1" dur="{CYCLE:.1f}s" repeatCount="indefinite"/>
    </circle>
    <circle cx="{CENTER_X}" cy="{RAIL_Y}" r="6" fill="#ff3b5c" opacity="0" filter="url(#cDotGlow)">
      <animate attributeName="r" values="2;2;11;2" keyTimes="0;{t_pre:.3f};{hit_t:.3f};1" dur="{CYCLE:.1f}s" repeatCount="indefinite"/>
      <animate attributeName="opacity" values="0;0;0.92;0;0" keyTimes="0;{t_pre:.3f};{hit_t:.3f};{t_peak + 0.04:.3f};1" dur="{CYCLE:.1f}s" repeatCount="indefinite"/>
    </circle>
    {_spark_burst(CENTER_X, RAIL_Y, hit_t, count=10, radius=28.0)}

    <!-- Split sparkling balls racing along single rail & returning UP RX bus -->
    <circle r="5.6" fill="#ff1e42" opacity="0" filter="url(#cDotGlow)">
      <animateMotion dur="{CYCLE:.1f}s" keyPoints="0;0;1" keyTimes="0;{hit_t:.3f};1" calcMode="linear" repeatCount="indefinite">
        <mpath href="#cLeftSplit"/>
      </animateMotion>
      <animate attributeName="opacity" values="0;0;0.38;0.38;0" keyTimes="0;{t_pre:.3f};{hit_t:.3f};0.95;1" dur="{CYCLE:.1f}s" repeatCount="indefinite"/>
    </circle>
    <circle r="2.7" fill="#ffd1da" stroke="#ff3b5c" stroke-width="0.9" opacity="0">
      <animateMotion dur="{CYCLE:.1f}s" keyPoints="0;0;1" keyTimes="0;{hit_t:.3f};1" calcMode="linear" repeatCount="indefinite">
        <mpath href="#cLeftSplit"/>
      </animateMotion>
      <animate attributeName="opacity" values="0;0;1;1;0" keyTimes="0;{t_pre:.3f};{hit_t:.3f};0.95;1" dur="{CYCLE:.1f}s" repeatCount="indefinite"/>
    </circle>

    <circle r="5.8" fill="#ff1e42" opacity="0" filter="url(#cDotGlow)">
      <animateMotion dur="{CYCLE:.1f}s" keyPoints="0;0;1" keyTimes="0;{hit_t:.3f};1" calcMode="linear" repeatCount="indefinite">
        <mpath href="#cRightSplit"/>
      </animateMotion>
      <animate attributeName="opacity" values="0;0;0.40;0.40;0" keyTimes="0;{t_pre:.3f};{hit_t:.3f};0.92;1" dur="{CYCLE:.1f}s" repeatCount="indefinite"/>
    </circle>
    <circle r="2.8" fill="#ffd1da" stroke="#ff3b5c" stroke-width="0.9" opacity="0">
      <animateMotion dur="{CYCLE:.1f}s" keyPoints="0;0;1" keyTimes="0;{hit_t:.3f};1" calcMode="linear" repeatCount="indefinite">
        <mpath href="#cRightSplit"/>
      </animateMotion>
      <animate attributeName="opacity" values="0;0;1;1;0" keyTimes="0;{t_pre:.3f};{hit_t:.3f};0.92;1" dur="{CYCLE:.1f}s" repeatCount="indefinite"/>
    </circle>

    <!-- Trailing secondary micro-spark ball on right split -->
    <circle r="1.9" fill="#ffb3c1" opacity="0">
      <animateMotion dur="{CYCLE:.1f}s" keyPoints="0;0;0;1" keyTimes="0;{hit_t:.3f};{hit_t + 0.04:.3f};1" calcMode="linear" repeatCount="indefinite">
        <mpath href="#cRightSplit"/>
      </animateMotion>
      <animate attributeName="opacity" values="0;0;0.9;0;0" keyTimes="0;{hit_t + 0.03:.3f};{hit_t + 0.05:.3f};0.96;1" dur="{CYCLE:.1f}s" repeatCount="indefinite"/>
    </circle>
  </g>
"""


def render_contributions_partial(calendar: dict, username: str = GITHUB_USERNAME) -> str:
    """Build the clean SVG fragment composed into assets/profile.svg below the footer dock."""
    weeks = calendar["weeks"][-53:]
    num_weeks = len(weeks)
    grid_w = max(0, (num_weeks - 1) * STEP + CELL)
    grid_h = (ROWS - 1) * STEP + CELL
    stats = compute_stats(calendar)
    today_str = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")

    month_labels: list[str] = []
    last_month = None
    last_label_x = -999.0
    for wi, week in enumerate(weeks):
        if not week["contributionDays"]:
            continue
        first_date = week["contributionDays"][0]["date"]
        month_num = int(first_date.split("-")[1])
        if wi == 0 and len(weeks) > 1 and weeks[1]["contributionDays"]:
            next_month = int(weeks[1]["contributionDays"][0]["date"].split("-")[1])
            if next_month != month_num:
                continue
        if month_num != last_month:
            lx = GRID_X + wi * STEP
            if lx - last_label_x >= 44 and lx + 28 <= GRID_X + grid_w + 8:
                month_labels.append(
                    f'<text x="{lx:.1f}" y="{GRID_Y - 12:.1f}" class="m" font-size="9" '
                    f'letter-spacing="1.1" fill="#828296">{MONTH_ABBR[month_num]}</text>'
                )
                last_label_x = lx
            last_month = month_num

    day_labels = []
    for row_idx, name in ((1, "MON"), (3, "WED"), (5, "FRI")):
        ly = GRID_Y + row_idx * STEP + 10.5
        day_labels.append(
            f'<text x="46" y="{ly:.1f}" class="m" font-size="9" '
            f'letter-spacing="1.0" fill="#77778a">{name}</text>'
        )

    # Probability-weighted sparkle hits rippling outward from CENTER_X after collision (t = 0.22).
    rng = random.Random(f"kiran-contrib-{stats['total']}")
    cells: list[str] = []
    hit_fx: list[str] = []
    last_active: tuple[float, float, str] | None = None

    for wi, week in enumerate(weeks):
        cx = GRID_X + wi * STEP
        for di, day in enumerate(week["contributionDays"]):
            cy = GRID_Y + di * STEP
            count = int(day["contributionCount"])
            level = day.get("contributionLevel", "NONE")
            if level not in CONTRIB_COLORS:
                level = "NONE"
            fill, stroke = CONTRIB_COLORS[level]
            date_str = day["date"]
            plural = "contribution" if count == 1 else "contributions"
            title = escape(f"{date_str} · {count} {plural}")

            if level == "NONE":
                cells.append(
                    f'<rect x="{cx}" y="{cy}" width="{CELL}" height="{CELL}" rx="3.5" '
                    f'fill="{fill}" stroke="{stroke}" stroke-width="0.75">'
                    f'<title>{title}</title></rect>'
                )
                continue

            center_x = cx + CELL / 2
            center_y = cy + CELL / 2
            last_active = (center_x, center_y, stroke)

            # Timing proportional to horizontal distance from center collision point (600, 78).
            dist_norm = abs(center_x - CENTER_X) / max(1.0, grid_w / 2.0)
            hit_t = min(0.86, 0.25 + 0.56 * dist_norm)
            t_pre = max(0.01, hit_t - 0.025)
            t_post = min(0.98, hit_t + 0.11)

            prob = HIT_PROBABILITY.get(level, 0.4)
            is_spark_hit = rng.random() < prob

            glow_attr = ' filter="url(#cDotGlow)"' if level in ("THIRD_QUARTILE", "FOURTH_QUARTILE") else ""
            cells.append(
                f'<rect x="{cx}" y="{cy}" width="{CELL}" height="{CELL}" rx="3.5" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="1.0"{glow_attr}>'
                f'<animate attributeName="opacity" values="0.62;0.66;1;0.74;0.62" '
                f'keyTimes="0;{t_pre:.3f};{hit_t:.3f};{t_post:.3f};1" '
                f'dur="{CYCLE:.1f}s" repeatCount="indefinite"/>'
                f'<title>{title}</title></rect>'
            )

            # Probability-selected active dots receive a bright blush sparkle pop + shockwave ring.
            if is_spark_hit:
                hit_fx.append(
                    f'<rect x="{cx + 2.8:.1f}" y="{cy + 2.8:.1f}" width="{CELL - 5.6:.1f}" height="{CELL - 5.6:.1f}" '
                    f'rx="2" fill="#ffd1da" opacity="0" pointer-events="none">'
                    f'<animate attributeName="opacity" values="0;0;0.92;0;0" '
                    f'keyTimes="0;{t_pre:.3f};{hit_t:.3f};{t_post:.3f};1" '
                    f'dur="{CYCLE:.1f}s" repeatCount="indefinite"/>'
                    f'</rect>'
                )
                if level in ("THIRD_QUARTILE", "FOURTH_QUARTILE"):
                    hit_fx.append(
                        f'<circle cx="{center_x:.1f}" cy="{center_y:.1f}" r="5" fill="none" '
                        f'stroke="#ff5c77" stroke-width="1.15" opacity="0" pointer-events="none">'
                        f'<animate attributeName="r" values="5;5;13;15;5" '
                        f'keyTimes="0;{t_pre:.3f};{hit_t + 0.03:.3f};{t_post:.3f};1" '
                        f'dur="{CYCLE:.1f}s" repeatCount="indefinite"/>'
                        f'<animate attributeName="opacity" values="0;0;0.85;0;0" '
                        f'keyTimes="0;{t_pre:.3f};{hit_t:.3f};{t_post:.3f};1" '
                        f'dur="{CYCLE:.1f}s" repeatCount="indefinite"/>'
                        f'</circle>'
                    )

    beacon_svg = ""
    if last_active is not None:
        bx, by, bcolor = last_active
        beacon_svg = (
            f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="6" fill="none" stroke="{bcolor}" stroke-width="1.3" opacity="0">'
            f'<animate attributeName="r" values="6;14;16" keyTimes="0;0.75;1" dur="2.2s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0.88;0.2;0" keyTimes="0;0.75;1" dur="2.2s" repeatCount="indefinite"/>'
            f'</circle>'
        )

    pills = [
        _stat_pill(676, 26, 118, "TOTAL", f"{stats['total']:,}", accent=True),
        _stat_pill(806, 26, 118, "ACTIVE DAYS", str(stats["active_days"])),
        _stat_pill(936, 26, 114, "STREAK", f"{stats['current_streak']}d"),
        _stat_pill(1062, 26, 92, "PEAK", f"{stats['peak_count']}/d"),
    ]

    legend_x = GRID_X + grid_w - 134
    legend_y = GRID_Y + grid_h + 15
    legend_parts = [
        f'<text x="{legend_x - 10:.1f}" y="{legend_y + 9.5:.1f}" text-anchor="end" '
        f'class="m" font-size="8.5" letter-spacing="1.2" fill="#77778a">LESS</text>'
    ]
    for i, level in enumerate(CONTRIB_LEVELS):
        fill, stroke = CONTRIB_COLORS[level]
        sx = legend_x + i * 18
        legend_parts.append(
            f'<rect x="{sx:.1f}" y="{legend_y:.1f}" width="11" height="11" rx="2.8" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="0.8"/>'
        )
    legend_parts.append(
        f'<text x="{legend_x + 5 * 18 + 4:.1f}" y="{legend_y + 9.5:.1f}" '
        f'class="m" font-size="8.5" letter-spacing="1.2" fill="#77778a">MORE</text>'
    )

    rail_and_collision_svg = _build_single_rail_and_collision()

    return f"""<!-- Auto-generated contribution telemetry matrix with clean single-rail collision split. -->
<defs>
  <linearGradient id="cCardBg" x1="0%" y1="0%" x2="0%" y2="100%">
    <stop offset="0%" stop-color="#0c0c11"/>
    <stop offset="55%" stop-color="#050507"/>
    <stop offset="100%" stop-color="#020203"/>
  </linearGradient>
  <linearGradient id="cCardRim" x1="0%" y1="0%" x2="100%" y2="100%">
    <stop offset="0%" stop-color="#ff1e42" stop-opacity="0.62"/>
    <stop offset="32%" stop-color="#2b2b36" stop-opacity="0.58"/>
    <stop offset="72%" stop-color="#191922" stop-opacity="0.72"/>
    <stop offset="100%" stop-color="#ff3b5c" stop-opacity="0.54"/>
  </linearGradient>
  <linearGradient id="cRubyLine" x1="0%" y1="0%" x2="100%" y2="0%">
    <stop offset="0%" stop-color="#000000" stop-opacity="0"/>
    <stop offset="28%" stop-color="#7a0019" stop-opacity="0.65"/>
    <stop offset="50%" stop-color="#ff1e42" stop-opacity="1"/>
    <stop offset="72%" stop-color="#7a0019" stop-opacity="0.65"/>
    <stop offset="100%" stop-color="#000000" stop-opacity="0"/>
  </linearGradient>
  <radialGradient id="cCornerGlow" cx="12%" cy="0%" r="55%">
    <stop offset="0%" stop-color="#ff1e42" stop-opacity="0.18"/>
    <stop offset="65%" stop-color="#000000" stop-opacity="0"/>
  </radialGradient>
  <filter id="cDotGlow" x="-60%" y="-60%" width="220%" height="220%">
    <feGaussianBlur stdDeviation="1.6" result="b"/>
    <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
  <clipPath id="cCardClip"><rect x="0" y="{CARD_Y}" width="{CARD_WIDTH}" height="{CARD_H}" rx="18"/></clipPath>
  <clipPath id="cGridClip"><rect x="{GRID_X - 4}" y="{GRID_Y - 4}" width="{grid_w + 8}" height="{grid_h + 8}" rx="4"/></clipPath>
</defs>

<g transform="translate(0,{CONTRIB_OFFSET_Y})">
  <!-- Main Obsidian Glass Panel -->
  <g clip-path="url(#cCardClip)">
    <rect x="0" y="{CARD_Y}" width="{CARD_WIDTH}" height="{CARD_H}" rx="18" fill="url(#cCardBg)"/>
    <rect x="0" y="{CARD_Y}" width="{CARD_WIDTH}" height="{CARD_H}" rx="18" fill="url(#cCornerGlow)"/>

    <!-- Top specular hairline -->
    <line x1="24" y1="{CARD_Y + 0.9:.1f}" x2="{CARD_WIDTH - 24}" y2="{CARD_Y + 0.9:.1f}" stroke="url(#cRubyLine)" stroke-width="1.2" opacity="0.9"/>

    <!-- Header -->
    <g>
      <circle cx="52" cy="38" r="3.6" fill="#ff1e42">
        <animate attributeName="opacity" values="0.45;1;0.45" keyTimes="0;0.5;1" dur="1.8s" repeatCount="indefinite"/>
      </circle>
      <circle cx="52" cy="38" r="6.5" fill="none" stroke="#ff4769" stroke-width="1.0" opacity="0">
        <animate attributeName="r" values="4;11;12" keyTimes="0;0.75;1" dur="1.8s" repeatCount="indefinite"/>
        <animate attributeName="opacity" values="0.75;0.15;0" keyTimes="0;0.75;1" dur="1.8s" repeatCount="indefinite"/>
      </circle>
      <text x="66" y="41.5" class="m" font-size="10.5" font-weight="600" letter-spacing="2.1" fill="#ff5c77">CONTRIBUTION TELEMETRY</text>
      <text x="46" y="60" class="s" font-size="14" font-weight="600" fill="#f2f2f7">Commit &amp; Kernel Activity</text>
      <text x="228" y="60" class="m" font-size="11" fill="#7a7a8f">· @{escape(username)}</text>
    </g>

    <!-- Metric Pills -->
    {"".join(pills)}

    <!-- Axes -->
    {"".join(month_labels)}
    {"".join(day_labels)}

    <!-- Clean 53-week Contribution Matrix with probability-weighted sparkle hits -->
    <g clip-path="url(#cGridClip)">
      {"".join(cells)}
      {"".join(hit_fx)}
      {beacon_svg}
    </g>

    <!-- Footer -->
    <text x="46" y="{legend_y + 9.5:.1f}" class="m" font-size="8.5" letter-spacing="1.2" fill="#77778a">LAST 365 DAYS · NEURAL SYNC {today_str} UTC</text>
    {"".join(legend_parts)}
  </g>

  <!-- Outer card border & precision corner ticks -->
  <rect x="0.5" y="{CARD_Y + 0.5:.1f}" width="{CARD_WIDTH - 1}" height="{CARD_H - 1}" rx="18" fill="none" stroke="url(#cCardRim)" stroke-width="1.15"/>
  <g stroke="#ff1e42" stroke-width="1.4" opacity="0.72" fill="none" stroke-linecap="round">
    <path d="M18,{CARD_Y + 26} V{CARD_Y + 14} H30"/>
    <path d="M{CARD_WIDTH - 30},{CARD_Y + 14} H{CARD_WIDTH - 18} V{CARD_Y + 26}"/>
    <path d="M18,{CARD_Y + CARD_H - 26} V{CARD_Y + CARD_H - 14} H30"/>
    <path d="M{CARD_WIDTH - 30},{CARD_Y + CARD_H - 14} H{CARD_WIDTH - 18} V{CARD_Y + CARD_H - 26}"/>
  </g>

  <!-- Single clean rail -> collision -> sparkling split balls -> RX return -->
  {rail_and_collision_svg}
</g>
"""


def build_contributions() -> None:
    """Fetch live GitHub contributions, write src/svg/contributions.svg, and rebuild profile.svg."""
    from build import build as build_profile

    calendar = fetch_calendar(GITHUB_USERNAME)
    fragment = render_contributions_partial(calendar, GITHUB_USERNAME)
    CONTRIB_PARTIAL_SVG.parent.mkdir(parents=True, exist_ok=True)
    CONTRIB_PARTIAL_SVG.write_text(fragment, encoding="utf-8")
    build_profile()


if __name__ == "__main__":
    build_contributions()
