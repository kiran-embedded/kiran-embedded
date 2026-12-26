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

SCAN_CYCLE = 6.2  # seconds per neural scan sweep across the 53-week matrix
SCAN_START = 0.08  # fraction of cycle when line hits week 0
SCAN_SPAN = 0.80  # fraction of cycle spent sweeping across all weeks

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


def _hit_keyframes(hit_t: float, half_win: float = 0.045) -> tuple[str, str]:
    """Return valid (keyTimes, opacity_values) pair for a neural line hit flash."""
    t0 = 0.0
    t1 = max(0.01, hit_t - half_win)
    t2 = max(t1 + 0.005, hit_t)
    t3 = min(0.985, hit_t + half_win * 2.2)
    t4 = 1.0
    return f"{t0:.3f};{t1:.3f};{t2:.3f};{t3:.3f};{t4:.3f}", "0.52;0.58;1;0.66;0.52"


def _build_neural_synapses(active_points: list[tuple[float, float, str]]) -> str:
    """Build glowing neural synapse lines connecting active contribution nodes."""
    if len(active_points) < 2:
        return ""

    # Primary neural spine connects all active points left-to-right via Manhattan/diagonal legs.
    d_parts = [f"M{active_points[0][0]:.1f},{active_points[0][1]:.1f}"]
    for i in range(1, len(active_points)):
        px, py, _ = active_points[i - 1]
        cx, cy, _ = active_points[i]
        mid_x = (px + cx) / 2.0
        d_parts.append(f"L{mid_x:.1f},{py:.1f} L{mid_x:.1f},{cy:.1f} L{cx:.1f},{cy:.1f}")
    spine_d = " ".join(d_parts)

    # Secondary fast-travel shortcut arcs across larger gaps for a richer neural feel.
    shortcut_paths: list[str] = []
    for i in range(0, len(active_points) - 3, 4):
        x1, y1, _ = active_points[i]
        x2, y2, _ = active_points[i + 3]
        mx = (x1 + x2) / 2.0
        my = min(y1, y2) - 10.0
        arc_d = f"M{x1:.1f},{y1:.1f} Q{mx:.1f},{my:.1f} {x2:.1f},{y2:.1f}"
        shortcut_paths.append(
            f'<path d="{arc_d}" stroke="#4a0817" stroke-width="0.9" fill="none" opacity="0.55"/>'
            f'<path d="{arc_d}" stroke="#ff3b5c" stroke-width="1.2" fill="none" '
            f'stroke-dasharray="14 260" opacity="0.85">'
            f'<animate attributeName="stroke-dashoffset" values="274;0" '
            f'dur="{3.4 + (i % 5) * 0.55:.2f}s" begin="-{(i * 0.43) % 3.2:.2f}s" repeatCount="indefinite"/>'
            f'</path>'
        )

    return (
        f'<g fill="none" stroke-linecap="round" stroke-linejoin="round" pointer-events="none">'
        f'<path d="{spine_d}" stroke="#590a1d" stroke-width="1.15" opacity="0.52"/>'
        f'<path d="{spine_d}" stroke="#ff1e42" stroke-width="1.8" stroke-dasharray="48 920" '
        f'filter="url(#cDotGlow)" opacity="0.95">'
        f'<animate attributeName="stroke-dashoffset" values="968;0" dur="{SCAN_CYCLE:.1f}s" repeatCount="indefinite"/>'
        f'</path>'
        f'<path d="{spine_d}" stroke="#ffd1da" stroke-width="1.1" stroke-dasharray="16 952" opacity="0.95">'
        f'<animate attributeName="stroke-dashoffset" values="968;0" dur="{SCAN_CYCLE:.1f}s" repeatCount="indefinite"/>'
        f'</path>'
        f'{"".join(shortcut_paths)}'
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

    # Contribution matrix cells + neural hit flashes synced to the sweeping scan beam.
    cells: list[str] = []
    hit_rings: list[str] = []
    active_points: list[tuple[float, float, str]] = []
    last_active: tuple[float, float, str] | None = None

    for wi, week in enumerate(weeks):
        cx = GRID_X + wi * STEP
        week_progress = wi / max(1, num_weeks - 1)
        hit_t = SCAN_START + SCAN_SPAN * week_progress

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
            active_points.append((center_x, center_y, stroke))
            last_active = (center_x, center_y, stroke)

            kt, vals = _hit_keyframes(hit_t)
            glow_attr = ' filter="url(#cDotGlow)"' if level in ("THIRD_QUARTILE", "FOURTH_QUARTILE") else ""

            # Outer base dot with neural hit flash synchronized to scanline arrival.
            cells.append(
                f'<rect x="{cx}" y="{cy}" width="{CELL}" height="{CELL}" rx="3.5" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="1.0"{glow_attr}>'
                f'<animate attributeName="opacity" values="{vals}" '
                f'keyTimes="{kt}" dur="{SCAN_CYCLE:.1f}s" repeatCount="indefinite"/>'
                f'<title>{title}</title></rect>'
            )

            # White-blush core flash on neural line hit for bright tactile impact.
            t_pre = max(0.01, hit_t - 0.025)
            t_peak = max(t_pre + 0.005, hit_t)
            t_post = min(0.985, hit_t + 0.085)
            cells.append(
                f'<rect x="{cx + 2.5:.1f}" y="{cy + 2.5:.1f}" width="{CELL - 5:.1f}" height="{CELL - 5:.1f}" '
                f'rx="2" fill="#ffd1da" opacity="0" pointer-events="none">'
                f'<animate attributeName="opacity" values="0;0;0.9;0;0" '
                f'keyTimes="0;{t_pre:.3f};{t_peak:.3f};{t_post:.3f};1" '
                f'dur="{SCAN_CYCLE:.1f}s" repeatCount="indefinite"/>'
                f'</rect>'
            )

            # Expanding shockwave ring on high-intensity active dots when the neural line hits.
            if level in ("SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"):
                hit_rings.append(
                    f'<circle cx="{center_x:.1f}" cy="{center_y:.1f}" r="6" fill="none" '
                    f'stroke="#ff5c77" stroke-width="1.2" opacity="0" pointer-events="none">'
                    f'<animate attributeName="r" values="5;5;15;18;5" '
                    f'keyTimes="0;{t_pre:.3f};{t_peak + 0.03:.3f};{t_post:.3f};1" '
                    f'dur="{SCAN_CYCLE:.1f}s" repeatCount="indefinite"/>'
                    f'<animate attributeName="opacity" values="0;0;0.85;0;0" '
                    f'keyTimes="0;{t_pre:.3f};{t_peak:.3f};{t_post:.3f};1" '
                    f'dur="{SCAN_CYCLE:.1f}s" repeatCount="indefinite"/>'
                    f'</circle>'
                )

    synapses_svg = _build_neural_synapses(active_points)

    beacon_svg = ""
    if last_active is not None:
        bx, by, bcolor = last_active
        beacon_svg = (
            f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="7" fill="none" stroke="{bcolor}" stroke-width="1.4" opacity="0">'
            f'<animate attributeName="r" values="6;16;19" keyTimes="0;0.75;1" dur="2.2s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0.9;0.2;0" keyTimes="0;0.75;1" dur="2.2s" repeatCount="indefinite"/>'
            f'</circle>'
        )

    pills = [
        _stat_pill(676, 22, 118, "TOTAL", f"{stats['total']:,}", accent=True),
        _stat_pill(806, 22, 118, "ACTIVE DAYS", str(stats["active_days"])),
        _stat_pill(936, 22, 114, "STREAK", f"{stats['current_streak']}d"),
        _stat_pill(1062, 22, 92, "PEAK", f"{stats['peak_count']}/d"),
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

    # Scan beam sweeps from GRID_X - 10 to GRID_X + grid_w + 10 matching hit_t math.
    scan_start_x = GRID_X
    scan_travel = grid_w
    scan_kt = f"0;{SCAN_START:.3f};{SCAN_START + SCAN_SPAN:.3f};1"
    scan_vals = f"-60 0;0 0;{scan_travel:.1f} 0;{scan_travel + 60:.1f} 0"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {CANVAS_WIDTH} {CONTRIB_CANVAS_HEIGHT}" width="{CANVAS_WIDTH}" height="{CONTRIB_CANVAS_HEIGHT}" preserveAspectRatio="xMidYMid meet">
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
  <linearGradient id="cScanTrail" x1="0%" y1="0%" x2="100%" y2="0%">
    <stop offset="0%" stop-color="#ff1e42" stop-opacity="0"/>
    <stop offset="70%" stop-color="#ff1e42" stop-opacity="0.18"/>
    <stop offset="96%" stop-color="#ff4769" stop-opacity="0.46"/>
    <stop offset="100%" stop-color="#ffd1da" stop-opacity="0.88"/>
  </linearGradient>
  <radialGradient id="cCornerGlow" cx="12%" cy="0%" r="55%">
    <stop offset="0%" stop-color="#ff1e42" stop-opacity="0.18"/>
    <stop offset="65%" stop-color="#000000" stop-opacity="0"/>
  </radialGradient>
  <filter id="cDotGlow" x="-60%" y="-60%" width="220%" height="220%">
    <feGaussianBlur stdDeviation="1.8" result="b"/>
    <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
  </filter>
  <clipPath id="cCardClip"><rect x="0" y="{CARD_Y}" width="{CARD_WIDTH}" height="{CARD_H}" rx="18"/></clipPath>
  <clipPath id="cGridClip"><rect x="{GRID_X - 8}" y="{GRID_Y - 8}" width="{grid_w + 16}" height="{grid_h + 16}" rx="6"/></clipPath>
  <style>
    .s {{ font-family: system-ui, -apple-system, 'Segoe UI', Inter, Roboto, sans-serif; }}
    .m {{ font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
  </style>
</defs>

<rect width="{CANVAS_WIDTH}" height="{CONTRIB_CANVAS_HEIGHT}" fill="{BACKGROUND_COLOR}"/>

<!-- Right-gutter PCB return trace matching profile.svg -->
<g fill="none" stroke-linecap="round" stroke-linejoin="round" pointer-events="none" opacity="0.9">
  <path d="M1214,0 V260 L1200,274" stroke="#26060f" stroke-width="1.2"/>
  <path d="M1214,0 V260 L1200,274" stroke="#ff1e42" stroke-width="1.5" stroke-dasharray="38 174" opacity="0.92">
    <animate attributeName="stroke-dashoffset" values="212;0" dur="3.6s" repeatCount="indefinite"/>
  </path>
  <circle cx="1214" cy="144" r="2.4" fill="#2c0711" stroke="#ff4769" stroke-width="1.0">
    <animate attributeName="opacity" values="0.45;1;0.45" keyTimes="0;0.5;1" dur="2.4s" repeatCount="indefinite"/>
  </circle>
</g>

<!-- Main Obsidian Glass Panel -->
<g clip-path="url(#cCardClip)">
  <rect x="0" y="{CARD_Y}" width="{CARD_WIDTH}" height="{CARD_H}" rx="18" fill="url(#cCardBg)"/>
  <rect x="0" y="{CARD_Y}" width="{CARD_WIDTH}" height="{CARD_H}" rx="18" fill="url(#cCornerGlow)"/>

  <!-- Top specular hairline + sweeping neural loading runner -->
  <line x1="24" y1="{CARD_Y + 0.9:.1f}" x2="{CARD_WIDTH - 24}" y2="{CARD_Y + 0.9:.1f}" stroke="url(#cRubyLine)" stroke-width="1.2" opacity="0.9"/>
  <rect x="-260" y="{CARD_Y}" width="260" height="2.6" fill="url(#cRubyLine)" opacity="0.95">
    <animateTransform attributeName="transform" type="translate" values="0 0;1520 0" keyTimes="0;1" dur="4.4s" repeatCount="indefinite"/>
  </rect>

  <!-- Header -->
  <g>
    <circle cx="52" cy="34" r="3.6" fill="#ff1e42">
      <animate attributeName="opacity" values="0.45;1;0.45" keyTimes="0;0.5;1" dur="1.8s" repeatCount="indefinite"/>
    </circle>
    <circle cx="52" cy="34" r="6.5" fill="none" stroke="#ff4769" stroke-width="1.0" opacity="0">
      <animate attributeName="r" values="4;11;12" keyTimes="0;0.75;1" dur="1.8s" repeatCount="indefinite"/>
      <animate attributeName="opacity" values="0.75;0.15;0" keyTimes="0;0.75;1" dur="1.8s" repeatCount="indefinite"/>
    </circle>
    <text x="66" y="37.5" class="m" font-size="10.5" font-weight="600" letter-spacing="2.1" fill="#ff5c77">CONTRIBUTION TELEMETRY</text>
    <text x="46" y="56" class="s" font-size="14" font-weight="600" fill="#f2f2f7">Commit &amp; Kernel Activity</text>
    <text x="228" y="56" class="m" font-size="11" fill="#7a7a8f">· @{escape(username)}</text>
  </g>

  <!-- Metric Pills -->
  {"".join(pills)}

  <!-- Neural loading divider rail -->
  <line x1="46" y1="74" x2="1154" y2="74" stroke="#ffffff" stroke-opacity="0.09" stroke-width="1"/>
  <line x1="46" y1="74" x2="1154" y2="74" stroke="#ff1e42" stroke-width="1.4" stroke-dasharray="110 1000" opacity="0.9">
    <animate attributeName="stroke-dashoffset" values="1110;0" dur="{SCAN_CYCLE:.1f}s" repeatCount="indefinite"/>
  </line>

  <!-- Axes -->
  {"".join(month_labels)}
  {"".join(day_labels)}

  <!-- Neural synapse network layer underneath dots -->
  <g clip-path="url(#cGridClip)">
    {synapses_svg}
  </g>

  <!-- 53-week Contribution Matrix with synchronized neural hit flash -->
  <g>
    {"".join(cells)}
    {"".join(hit_rings)}
    {beacon_svg}
  </g>

  <!-- Live sweeping neural scan line -->
  <g clip-path="url(#cGridClip)" pointer-events="none">
    <g>
      <rect x="{scan_start_x - 86}" y="{GRID_Y - 6}" width="86" height="{grid_h + 12}" fill="url(#cScanTrail)"/>
      <line x1="{scan_start_x}" y1="{GRID_Y - 6}" x2="{scan_start_x}" y2="{GRID_Y + grid_h + 6}" stroke="#ffd1da" stroke-width="1.6" filter="url(#cDotGlow)"/>
      <animateTransform attributeName="transform" type="translate" values="{scan_vals}" keyTimes="{scan_kt}" dur="{SCAN_CYCLE:.1f}s" repeatCount="indefinite"/>
    </g>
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
