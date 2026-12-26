#!/usr/bin/env python3
"""Fetch GitHub contribution calendar and render animated assets/contributions.svg."""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import urllib.error
import urllib.request
from xml.sax.saxutils import escape

from src.config import (
    BACKGROUND_COLOR,
    CANVAS_WIDTH,
    CONTRIB_CANVAS_HEIGHT,
    CONTRIB_COLORS,
    CONTRIB_LEVELS,
    CONTRIB_OUTPUT_SVG,
    GITHUB_USERNAME,
)
from src.validator import validate_svg

CARD_WIDTH = 1200
CARD_Y = 4
CARD_H = 278

GRID_X = 94
GRID_Y = 104
CELL = 14
GAP = 6
STEP = CELL + GAP
ROWS = 7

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

    # Current streak allows today to still be 0 if yesterday had activity.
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
    stroke_opacity = "0.42" if accent else "0.11"
    val_color = "#ffb3c1" if accent else "#f8f8fa"
    return (
        f'<g>'
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="38" rx="9" '
        f'fill="#09090d" stroke="{stroke}" stroke-opacity="{stroke_opacity}" stroke-width="1"/>'
        f'<text x="{x + 12:.1f}" y="{y + 14:.1f}" class="m" font-size="8.5" '
        f'letter-spacing="1.2" fill="#8e8ea0">{escape(label)}</text>'
        f'<text x="{x + 12:.1f}" y="{y + 30:.1f}" class="m" font-size="13.5" '
        f'font-weight="700" fill="{val_color}">{escape(value)}</text>'
        f'</g>'
    )


def render_contributions_svg(calendar: dict, username: str = GITHUB_USERNAME) -> str:
    """Build the full standalone SVG markup for assets/contributions.svg."""
    weeks = calendar["weeks"][-53:]
    num_weeks = len(weeks)
    grid_w = max(0, (num_weeks - 1) * STEP + CELL)
    grid_h = (ROWS - 1) * STEP + CELL
    stats = compute_stats(calendar)

    today_str = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")

    # Month labels placed above the first week column where each month begins.
    month_labels: list[str] = []
    last_month = None
    last_label_x = -999.0
    for wi, week in enumerate(weeks):
        if not week["contributionDays"]:
            continue
        # Skip partial leading week (wi == 0) if the very next week starts a new month.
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
                    f'letter-spacing="1.1" fill="#7c7c8e">{MONTH_ABBR[month_num]}</text>'
                )
                last_label_x = lx
            last_month = month_num

    # Weekday labels aligned with Mon/Wed/Fri rows.
    day_labels = []
    for row_idx, name in ((1, "MON"), (3, "WED"), (5, "FRI")):
        ly = GRID_Y + row_idx * STEP + 10.5
        day_labels.append(
            f'<text x="46" y="{ly:.1f}" class="m" font-size="9" '
            f'letter-spacing="1.0" fill="#6f6f82">{name}</text>'
        )

    # Contribution dot matrix with subtle SMIL animations on active cells only.
    cells: list[str] = []
    last_active: tuple[float, float, str] | None = None
    active_idx = 0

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

            # Staggered breathing pulse for active cells (lightweight SMIL opacity only).
            active_idx += 1
            dur = 3.6 + (active_idx % 7) * 0.45
            begin = -((wi * 0.19 + di * 0.37) % dur)
            if level == "FOURTH_QUARTILE":
                min_op, max_op = "0.78", "1"
            elif level == "THIRD_QUARTILE":
                min_op, max_op = "0.72", "1"
            elif level == "SECOND_QUARTILE":
                min_op, max_op = "0.68", "0.96"
            else:
                min_op, max_op = "0.64", "0.92"

            glow_attr = ' filter="url(#cDotGlow)"' if level == "FOURTH_QUARTILE" else ""
            cells.append(
                f'<rect x="{cx}" y="{cy}" width="{CELL}" height="{CELL}" rx="3.5" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="0.9"{glow_attr}>'
                f'<animate attributeName="opacity" values="{min_op};{max_op};{min_op}" '
                f'keyTimes="0;0.5;1" dur="{dur:.2f}s" begin="{begin:.2f}s" repeatCount="indefinite"/>'
                f'<title>{title}</title></rect>'
            )
            last_active = (cx + CELL / 2, cy + CELL / 2, stroke)

    # Expanding ruby radar ring on the most recent active day.
    beacon_svg = ""
    if last_active is not None:
        bx, by, bcolor = last_active
        beacon_svg = (
            f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="7" fill="none" stroke="{bcolor}" stroke-width="1.2" opacity="0">'
            f'<animate attributeName="r" values="6;14;16" keyTimes="0;0.75;1" dur="2.8s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0.75;0.18;0" keyTimes="0;0.75;1" dur="2.8s" repeatCount="indefinite"/>'
            f'</circle>'
        )

    # Header metric pills aligned right inside the 1200px card.
    pills = [
        _stat_pill(676, 22, 118, "TOTAL", f"{stats['total']:,}", accent=True),
        _stat_pill(806, 22, 118, "ACTIVE DAYS", str(stats["active_days"])),
        _stat_pill(936, 22, 114, "STREAK", f"{stats['current_streak']}d"),
        _stat_pill(1062, 22, 92, "PEAK", f"{stats['peak_count']}/d"),
    ]

    # Bottom-right legend swatches matching the exact theme ramp.
    legend_x = GRID_X + grid_w - 134
    legend_y = GRID_Y + grid_h + 15
    legend_parts = [
        f'<text x="{legend_x - 10:.1f}" y="{legend_y + 9.5:.1f}" text-anchor="end" '
        f'class="m" font-size="8.5" letter-spacing="1.2" fill="#707082">LESS</text>'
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
        f'class="m" font-size="8.5" letter-spacing="1.2" fill="#707082">MORE</text>'
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {CANVAS_WIDTH} {CONTRIB_CANVAS_HEIGHT}" width="{CANVAS_WIDTH}" height="{CONTRIB_CANVAS_HEIGHT}" preserveAspectRatio="xMidYMid meet">
<defs>
  <linearGradient id="cCardBg" x1="0%" y1="0%" x2="0%" y2="100%">
    <stop offset="0%" stop-color="#0c0c10"/>
    <stop offset="55%" stop-color="#050507"/>
    <stop offset="100%" stop-color="#020203"/>
  </linearGradient>
  <linearGradient id="cCardRim" x1="0%" y1="0%" x2="100%" y2="100%">
    <stop offset="0%" stop-color="#ff1e42" stop-opacity="0.52"/>
    <stop offset="32%" stop-color="#2b2b34" stop-opacity="0.55"/>
    <stop offset="72%" stop-color="#191920" stop-opacity="0.72"/>
    <stop offset="100%" stop-color="#ff3b5c" stop-opacity="0.44"/>
  </linearGradient>
  <linearGradient id="cRubyLine" x1="0%" y1="0%" x2="100%" y2="0%">
    <stop offset="0%" stop-color="#000000" stop-opacity="0"/>
    <stop offset="28%" stop-color="#7a0019" stop-opacity="0.55"/>
    <stop offset="50%" stop-color="#ff1e42" stop-opacity="1"/>
    <stop offset="72%" stop-color="#7a0019" stop-opacity="0.55"/>
    <stop offset="100%" stop-color="#000000" stop-opacity="0"/>
  </linearGradient>
  <linearGradient id="cScanBeam" x1="0%" y1="0%" x2="100%" y2="0%">
    <stop offset="0%" stop-color="#ff1e42" stop-opacity="0"/>
    <stop offset="48%" stop-color="#ff1e42" stop-opacity="0.14"/>
    <stop offset="55%" stop-color="#ffb3c1" stop-opacity="0.22"/>
    <stop offset="100%" stop-color="#ff1e42" stop-opacity="0"/>
  </linearGradient>
  <radialGradient id="cCornerGlow" cx="12%" cy="0%" r="55%">
    <stop offset="0%" stop-color="#ff1e42" stop-opacity="0.15"/>
    <stop offset="65%" stop-color="#000000" stop-opacity="0"/>
  </radialGradient>
  <filter id="cDotGlow" x="-60%" y="-60%" width="220%" height="220%">
    <feGaussianBlur stdDeviation="1.6" result="b"/>
    <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
  <clipPath id="cCardClip"><rect x="0" y="{CARD_Y}" width="{CARD_WIDTH}" height="{CARD_H}" rx="18"/></clipPath>
  <clipPath id="cGridClip"><rect x="{GRID_X - 2}" y="{GRID_Y - 2}" width="{grid_w + 4}" height="{grid_h + 4}" rx="4"/></clipPath>
  <style>
    .s {{ font-family: system-ui, -apple-system, 'Segoe UI', Inter, Roboto, sans-serif; }}
    .m {{ font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
  </style>
</defs>

<rect width="{CANVAS_WIDTH}" height="{CONTRIB_CANVAS_HEIGHT}" fill="{BACKGROUND_COLOR}"/>

<!-- Right-gutter PCB return trace matching profile.svg -->
<g fill="none" stroke-linecap="round" stroke-linejoin="round" pointer-events="none" opacity="0.82">
  <path d="M1214,0 V260 L1200,274" stroke="#26060f" stroke-width="1.1"/>
  <path d="M1214,0 V260 L1200,274" stroke="#b80024" stroke-width="1.3" stroke-dasharray="32 180" opacity="0.85">
    <animate attributeName="stroke-dashoffset" values="212;0" dur="5.6s" repeatCount="indefinite"/>
  </path>
  <circle cx="1214" cy="144" r="2.1" fill="#2c0711" stroke="#ff1e42" stroke-width="0.9">
    <animate attributeName="opacity" values="0.45;1;0.45" keyTimes="0;0.5;1" dur="3.4s" repeatCount="indefinite"/>
  </circle>
</g>

<!-- Main Obsidian Glass Panel -->
<g clip-path="url(#cCardClip)">
  <rect x="0" y="{CARD_Y}" width="{CARD_WIDTH}" height="{CARD_H}" rx="18" fill="url(#cCardBg)"/>
  <rect x="0" y="{CARD_Y}" width="{CARD_WIDTH}" height="{CARD_H}" rx="18" fill="url(#cCornerGlow)"/>

  <!-- Top specular hairline -->
  <line x1="24" y1="{CARD_Y + 0.8:.1f}" x2="{CARD_WIDTH - 24}" y2="{CARD_Y + 0.8:.1f}" stroke="url(#cRubyLine)" stroke-width="1.2" opacity="0.9"/>
  <rect x="-260" y="{CARD_Y}" width="240" height="2.2" fill="url(#cRubyLine)" opacity="0.85">
    <animateTransform attributeName="transform" type="translate" values="0 0;1520 0" keyTimes="0;1" dur="7.5s" repeatCount="indefinite"/>
  </rect>

  <!-- Subtle sweeping ruby scan beam across grid -->
  <g clip-path="url(#cGridClip)" pointer-events="none">
    <rect x="{GRID_X - 180}" y="{GRID_Y - 2}" width="160" height="{grid_h + 4}" fill="url(#cScanBeam)">
      <animateTransform attributeName="transform" type="translate" values="0 0;{grid_w + 220} 0" keyTimes="0;1" dur="9.2s" repeatCount="indefinite"/>
    </rect>
  </g>

  <!-- Header -->
  <g>
    <circle cx="52" cy="34" r="3.4" fill="#ff1e42">
      <animate attributeName="opacity" values="0.5;1;0.5" keyTimes="0;0.5;1" dur="2.2s" repeatCount="indefinite"/>
    </circle>
    <circle cx="52" cy="34" r="6.5" fill="none" stroke="#ff1e42" stroke-width="0.9" opacity="0">
      <animate attributeName="r" values="4;10;11" keyTimes="0;0.75;1" dur="2.2s" repeatCount="indefinite"/>
      <animate attributeName="opacity" values="0.65;0.12;0" keyTimes="0;0.75;1" dur="2.2s" repeatCount="indefinite"/>
    </circle>
    <text x="66" y="37.5" class="m" font-size="10.5" font-weight="600" letter-spacing="2.1" fill="#ff5c77">CONTRIBUTION TELEMETRY</text>
    <text x="46" y="56" class="s" font-size="14" font-weight="600" fill="#f2f2f7">Commit &amp; Kernel Activity</text>
    <text x="228" y="56" class="m" font-size="11" fill="#707082">· @{escape(username)}</text>
  </g>

  <!-- Metric Pills -->
  {"".join(pills)}

  <!-- Thin divider -->
  <line x1="46" y1="74" x2="1154" y2="74" stroke="#ffffff" stroke-opacity="0.08" stroke-width="1"/>

  <!-- Axes -->
  {"".join(month_labels)}
  {"".join(day_labels)}

  <!-- 53-week Contribution Matrix -->
  <g>
    {"".join(cells)}
    {beacon_svg}
  </g>

  <!-- Footer -->
  <text x="46" y="{legend_y + 9.5:.1f}" class="m" font-size="8.5" letter-spacing="1.2" fill="#6f6f82">LAST 365 DAYS · AUTO-SYNCED {today_str} UTC</text>
  {"".join(legend_parts)}
</g>

<!-- Outer card border & precision corner ticks -->
<rect x="0.5" y="{CARD_Y + 0.5:.1f}" width="{CARD_WIDTH - 1}" height="{CARD_H - 1}" rx="18" fill="none" stroke="url(#cCardRim)" stroke-width="1.1"/>
<g stroke="#ff1e42" stroke-width="1.4" opacity="0.65" fill="none" stroke-linecap="round">
  <path d="M18,{CARD_Y + 26} V{CARD_Y + 14} H30"/>
  <path d="M{CARD_WIDTH - 30},{CARD_Y + 14} H{CARD_WIDTH - 18} V{CARD_Y + 26}"/>
  <path d="M18,{CARD_Y + CARD_H - 26} V{CARD_Y + CARD_H - 14} H30"/>
  <path d="M{CARD_WIDTH - 30},{CARD_Y + CARD_H - 14} H{CARD_WIDTH - 18} V{CARD_Y + CARD_H - 26}"/>
</g>
</svg>
"""


def build_contributions() -> None:
    """Fetch live GitHub contributions, write SVG, and validate XML/SMIL."""
    calendar = fetch_calendar(GITHUB_USERNAME)
    svg = render_contributions_svg(calendar, GITHUB_USERNAME)
    CONTRIB_OUTPUT_SVG.parent.mkdir(parents=True, exist_ok=True)
    CONTRIB_OUTPUT_SVG.write_text(svg, encoding="utf-8")

    stats = validate_svg(CONTRIB_OUTPUT_SVG)
    print(
        f"Built {CONTRIB_OUTPUT_SVG.name}: {stats['bytes']:,} bytes | "
        f"{stats['animations']} animations | {stats['smil_errors']} SMIL errors"
    )


if __name__ == "__main__":
    build_contributions()
