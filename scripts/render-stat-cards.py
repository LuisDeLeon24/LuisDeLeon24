#!/usr/bin/env python3
"""Build static streak and language cards from public GitHub data.

The third-party SVGs animate their labels in from opacity 0. GitHub shows
those files as images, so the animation never finishes and the cards look
empty. These cards are plain SVG with the final numbers already drawn.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import urllib.request
from pathlib import Path

USER = "LuisDeLeon24"
ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


def token() -> str:
    env = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if env:
        return env
    try:
        url = subprocess.check_output(
            ["git", "remote", "get-url", "origin"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""
    match = re.search(r"x-access-token:([^@]+)@", url)
    return match.group(1) if match else ""


def get_json(url: str, auth: str) -> object:
    headers = {
        "User-Agent": "luisdeleon-stat-cards",
        "Accept": "application/vnd.github+json",
    }
    if auth:
        headers["Authorization"] = f"Bearer {auth}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=40) as response:
        return json.load(response)


def month_day(iso: str, with_year: bool) -> str:
    year, month, day = (int(part) for part in iso.split("-"))
    label = f"{MONTHS[month - 1]} {day}"
    return f"{label}, {year}" if with_year else label


def range_label(start: str, end: str) -> str:
    if start == end:
        return month_day(start, with_year=False)
    same_month = start[:7] == end[:7]
    if same_month:
        year, month, day = (int(part) for part in end.split("-"))
        return f"{month_day(start, with_year=False)}–{day}, {year}"
    return f"{month_day(start, with_year=True)} – {month_day(end, with_year=True)}"


def streak() -> dict[str, str]:
    payload = get_json(
        f"https://streak-stats.demolab.com?user={USER}&type=json",
        "",
    )
    if not isinstance(payload, dict):
        raise SystemExit("streak payload was not an object")
    current = payload["currentStreak"]
    longest = payload["longestStreak"]
    return {
        "total": str(payload["totalContributions"]),
        "since": f"since {month_day(payload['firstContribution'], with_year=True)}",
        "current": str(current["length"]),
        "current_when": range_label(current["start"], current["end"])
        if current["length"]
        else "none",
        "longest": str(longest["length"]),
        "longest_when": range_label(longest["start"], longest["end"])
        if longest["length"]
        else "none",
    }


def languages() -> list[tuple[str, float]]:
    auth = token()
    repos = get_json(
        f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner",
        auth,
    )
    if not isinstance(repos, list):
        raise SystemExit("repo list was not a list")
    totals: dict[str, int] = {}
    for repo in repos:
        if repo.get("fork"):
            continue
        langs = get_json(repo["languages_url"], auth)
        if not isinstance(langs, dict):
            continue
        for name, count in langs.items():
            totals[name] = totals.get(name, 0) + int(count)
    grand = sum(totals.values())
    if grand <= 0:
        raise SystemExit("no language bytes")
    ranked = sorted(totals.items(), key=lambda item: item[1], reverse=True)[:6]
    return [(name, count / grand * 100) for name, count in ranked]


def escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def card(body: str, theme: str) -> str:
    if theme == "dark":
        background, ink = "#000000", "#F5F1E9"
    else:
        background, ink = "#F5F1E9", "#000000"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 480 200" width="480" height="200" role="img">
  <rect width="480" height="200" rx="8" fill="{background}" stroke="#781E24"/>
  <g fill="{ink}" font-family="Inter, 'Segoe UI', Helvetica, Arial, sans-serif">
{body}
  </g>
</svg>
'''


def streak_svg(data: dict[str, str], theme: str) -> str:
    muted = "#C4B8AE" if theme == "dark" else "#6B534C"
    ring = "#A33A42" if theme == "dark" else "#781E24"
    columns = (
        ("total", "Total", "since"),
        ("current", "Current", "current_when"),
        ("longest", "Longest", "longest_when"),
    )
    parts = [
        f'    <circle cx="240" cy="78" r="34" fill="none" stroke="{ring}" stroke-width="4"/>'
    ]
    for index, (number_key, label, when_key) in enumerate(columns):
        x = 80 + index * 160
        parts.append(
            f'    <text x="{x}" y="88" text-anchor="middle" font-size="36" font-weight="700">{escape(data[number_key])}</text>'
        )
        parts.append(
            f'    <text x="{x}" y="122" text-anchor="middle" font-size="14" font-weight="500">{label}</text>'
        )
        parts.append(
            f'    <text x="{x}" y="146" text-anchor="middle" font-size="12" fill="{muted}">{escape(data[when_key])}</text>'
        )
    return card("\n".join(parts), theme)


def langs_svg(rows: list[tuple[str, float]], theme: str) -> str:
    if theme == "dark":
        track = "#2A1214"
        fills = ("#F5F1E9", "#C45A62", "#A33A42", "#781E24", "#5C2428", "#3A0E11")
        muted = "#C4B8AE"
    else:
        track = "#E7D9D4"
        fills = ("#3A0E11", "#781E24", "#8E3036", "#A33A42", "#C45A62", "#D7A39A")
        muted = "#6B534C"
    parts = [
        f'    <text x="24" y="32" font-size="13" font-weight="600" letter-spacing="0.16em" fill="{muted}">MOST USED</text>'
    ]
    for index, (name, percent) in enumerate(rows):
        y = 58 + index * 22
        width = max(4, round(300 * percent / 100))
        fill = fills[index] if index < len(fills) else fills[-1]
        parts.append(f'    <text x="24" y="{y + 11}" font-size="13">{escape(name)}</text>')
        parts.append(f'    <rect x="132" y="{y}" width="300" height="10" rx="5" fill="{track}"/>')
        parts.append(f'    <rect x="132" y="{y}" width="{width}" height="10" rx="5" fill="{fill}"/>')
        parts.append(
            f'    <text x="456" y="{y + 11}" text-anchor="end" font-size="12" fill="{muted}">{percent:.1f}%</text>'
        )
    return card("\n".join(parts), theme)


def main() -> None:
    streak_data = streak()
    language_rows = languages()
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "streak-dark.svg").write_text(streak_svg(streak_data, "dark"), encoding="utf-8")
    (ASSETS / "streak-light.svg").write_text(streak_svg(streak_data, "light"), encoding="utf-8")
    (ASSETS / "langs-dark.svg").write_text(langs_svg(language_rows, "dark"), encoding="utf-8")
    (ASSETS / "langs-light.svg").write_text(langs_svg(language_rows, "light"), encoding="utf-8")
    print(
        f"streak {streak_data['total']} current {streak_data['current']} "
        f"longest {streak_data['longest']}"
    )
    for name, percent in language_rows:
        print(f"{name} {percent:.2f}")


if __name__ == "__main__":
    main()
