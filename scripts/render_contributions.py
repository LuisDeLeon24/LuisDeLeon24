#!/usr/bin/env python3
"""Draw the last year of GitHub contributions as a burgundy heatmap.

The squares are saved in the repo so the README does not depend on a
third-party image service.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
USER = "LuisDeLeon24"

THEMES = {
    "dark": {
        "empty": "#2A2220",
        "levels": ("#3A0E11", "#781E24", "#A33A42", "#F5F1E9"),
        "label": "#A89890",
    },
    "light": {
        "empty": "#E6DDD4",
        "levels": ("#E4C8C6", "#C48986", "#781E24", "#3A0E11"),
        "label": "#6B534C",
    },
}

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
CELL = 11
GAP = 3
STEP = CELL + GAP


def auth_token() -> str:
    env = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if env:
        return env
    try:
        remote = subprocess.check_output(
            ["git", "remote", "get-url", "origin"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""
    match = re.search(r"x-access-token:([^@]+)@", remote)
    return match.group(1) if match else ""


def fetch_weeks(token: str) -> list[list[dict]]:
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            weeks {
              contributionDays { contributionCount date }
            }
          }
        }
      }
    }
    """
    payload = json.dumps({"query": query, "variables": {"login": USER}}).encode()
    headers = {
        "User-Agent": "luisdeleon-profile",
        "Content-Type": "application/json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request("https://api.github.com/graphql", data=payload, headers=headers)
    with urllib.request.urlopen(request, timeout=40) as response:
        body = json.load(response)
    if body.get("errors"):
        raise SystemExit(body["errors"][0].get("message", "GraphQL error"))
    weeks = body["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    if not weeks:
        raise SystemExit("no contribution weeks")
    return weeks


def level_for(count: int, edges: tuple[int, int, int]) -> int:
    if count <= 0:
        return 0
    if count <= edges[0]:
        return 1
    if count <= edges[1]:
        return 2
    if count <= edges[2]:
        return 3
    return 4


def quartiles(counts: list[int]) -> tuple[int, int, int]:
    ordered = sorted(counts)
    def pick(fraction: float) -> int:
        index = min(len(ordered) - 1, max(0, round(fraction * (len(ordered) - 1))))
        return ordered[index]
    return pick(0.25), pick(0.5), pick(0.75)


def render(weeks: list[list[dict]], theme_name: str) -> str:
    theme = THEMES[theme_name]
    positive = [
        day["contributionCount"]
        for week in weeks
        for day in week["contributionDays"]
        if day["contributionCount"] > 0
    ]
    edges = quartiles(positive) if positive else (1, 2, 3)
    columns = len(weeks)
    label_h = 16
    width = 8 + columns * STEP
    height = label_h + 8 + 7 * STEP
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-label="Contributions in the last year">',
    ]
    last_month = -1
    last_label_column = -10
    for column, week in enumerate(weeks):
        x = 4 + column * STEP
        for row, day in enumerate(week["contributionDays"]):
            y = label_h + row * STEP
            level = level_for(day["contributionCount"], edges)
            fill = theme["empty"] if level == 0 else theme["levels"][level - 1]
            parts.append(
                f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" fill="{fill}">'
                f'<title>{day["date"]}: {day["contributionCount"]}</title></rect>'
            )
        first = week["contributionDays"][0]["date"]
        month = int(first[5:7])
        if month != last_month and column - last_label_column >= 4 and column + 2 < columns:
            parts.append(
                f'<text x="{x}" y="11" fill="{theme["label"]}" '
                f'font-family="ui-monospace, Menlo, Consolas, monospace" font-size="10">'
                f'{MONTHS[month - 1]}</text>'
            )
            last_month = month
            last_label_column = column
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def write_if_changed(path: Path, content: str) -> bool:
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    path.write_text(content, encoding="utf-8")
    return True


def main() -> None:
    weeks = fetch_weeks(auth_token())
    ASSETS.mkdir(parents=True, exist_ok=True)
    changed = False
    for theme_name in THEMES:
        changed |= write_if_changed(
            ASSETS / f"contributions-{theme_name}.svg",
            render(weeks, theme_name),
        )
    readme = ROOT / "README.md"
    if changed and readme.exists():
        version = str(int(dt.datetime.now(dt.timezone.utc).timestamp()))
        text = readme.read_text(encoding="utf-8")
        updated = re.sub(
            r"(contributions-(?:dark|light)\.svg)(?:\?v=\d+)?",
            rf"\1?v={version}",
            text,
        )
        if updated != text:
            readme.write_text(updated, encoding="utf-8")
    total = sum(day["contributionCount"] for week in weeks for day in week["contributionDays"])
    print(f"{len(weeks)} weeks, {total} contributions")


if __name__ == "__main__":
    main()
