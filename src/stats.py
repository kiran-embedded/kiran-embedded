#!/usr/bin/env python3
"""Fetch live GitHub hero stats (KERNEL, REPOS, STARS) and update src/svg/hero.svg."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

from src.config import GITHUB_USERNAME, SVG_SRC_DIR

HERO_SVG = SVG_SRC_DIR / "hero.svg"
AETHER_RELEASES_REPO = f"{GITHUB_USERNAME}/AETHER-Releases"


def _github_get(url: str) -> object | None:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{GITHUB_USERNAME}-profile-bot",
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"[stats] WARNING: failed to fetch {url}: {exc}")
        return None


def fetch_repo_stats() -> tuple[int, int] | None:
    """Return (public_repo_count, total_stars) across all public repos."""
    repos: list[dict] = []
    page = 1
    while True:
        url = (
            f"https://api.github.com/users/{GITHUB_USERNAME}/repos"
            f"?per_page=100&page={page}"
        )
        data = _github_get(url)
        if not isinstance(data, list):
            return None
        if not data:
            break
        repos.extend(data)
        if len(data) < 100:
            break
        page += 1
    total_stars = sum(int(r.get("stargazers_count", 0)) for r in repos)
    return len(repos), total_stars


def fetch_latest_kernel_tag() -> str | None:
    """Return latest release tag from AETHER-Releases (e.g. 'v2.2.1')."""
    data = _github_get(
        f"https://api.github.com/repos/{AETHER_RELEASES_REPO}/releases/latest"
    )
    if isinstance(data, dict):
        tag = str(data.get("tag_name", "")).strip()
        if tag:
            return tag
    return None


def _replace_stat_value(svg: str, label: str, new_value: str) -> str:
    pattern = re.compile(
        rf'(<text\b[^>]*>{re.escape(label)}</text>\s*<text\b[^>]*>)([^<]*)(</text>)'
    )
    updated, count = pattern.subn(rf"\g<1>{new_value}\g<3>", svg, count=1)
    if count != 1:
        print(f"[stats] WARNING: could not locate stat label '{label}' in hero.svg")
    return updated


def update_hero_svg() -> bool:
    """Update KERNEL, REPOS, and STARS inside src/svg/hero.svg; return True if changed."""
    original = HERO_SVG.read_text(encoding="utf-8")
    updated = original

    repo_stats = fetch_repo_stats()
    if repo_stats is not None:
        repo_count, total_stars = repo_stats
        updated = _replace_stat_value(updated, "REPOS", str(repo_count))
        updated = _replace_stat_value(updated, "STARS", str(total_stars))
        print(f"[stats] REPOS={repo_count} STARS={total_stars}")

    kernel_tag = fetch_latest_kernel_tag()
    if kernel_tag is not None:
        updated = _replace_stat_value(updated, "KERNEL", f"AETHER {kernel_tag}")
        print(f"[stats] KERNEL=AETHER {kernel_tag}")

    if updated != original:
        HERO_SVG.write_text(updated, encoding="utf-8")
        print(f"[stats] Updated {HERO_SVG.name}")
        return True
    print("[stats] No hero stat changes.")
    return False


if __name__ == "__main__":
    update_hero_svg()
