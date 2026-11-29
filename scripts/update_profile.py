#!/usr/bin/env python3
"""Rebuild the profile card from the live GitHub avatar.

The card is one self-contained SVG: an ASCII portrait on the left and a
short terminal on the right. A scheduled Action commits both color modes
when the portrait changes.
"""

from __future__ import annotations

import datetime as dt
import html
import io
import os
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
USER = "LuisDeLeon24"
AVATAR_URL = "https://github.com/LuisDeLeon24.png"
PANEL_X = 430
PANEL_CHARS = 72
PALETTE = " .:-=+*#%@"

# Keys stay burgundy. Values stay ivory on black, and black on ivory.
THEMES = {
    "dark": {
        "background": "#000000",
        "border": "#781E24",
        "portrait": "#E4D4C8",
        "heading": "#E7A3A8",
        "key": "#E7A3A8",
        "value": "#F5F1E9",
        "muted": "#6A5E58",
    },
    "light": {
        "background": "#F5F1E9",
        "border": "#781E24",
        "portrait": "#2C2422",
        "heading": "#781E24",
        "key": "#781E24",
        "value": "#000000",
        "muted": "#A89890",
    },
}

ROWS = (
    ("name", "Luis Eduardo De León"),
    ("role", "Software Developer · Head of Builders @Open2"),
    ("focus", "Applied AI & AI security"),
    ("motto", "Learn, Build, Repeat"),
)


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


def request(url: str, token: str, data: bytes | None = None, accept: str | None = None) -> bytes:
    headers = {"User-Agent": "luisdeleon-profile"}
    if accept:
        headers["Accept"] = accept
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=40) as response:
        return response.read()


def portrait_lines(image: Image.Image) -> list[str]:
    """Turn a light-background photo into dark marks on empty space."""
    gray = image.convert("L").crop((30, 0, 430, 330))
    gray = ImageOps.autocontrast(gray, cutoff=1)
    gray = ImageEnhance.Contrast(gray).enhance(1.5)
    gray = gray.filter(ImageFilter.UnsharpMask(radius=1.0, percent=120, threshold=2))
    columns = 56
    rows = max(1, round(columns * gray.height / gray.width * 0.55))
    small = gray.resize((columns, rows), Image.Resampling.LANCZOS)
    pixels = small.load()
    lines: list[str] = []
    last = len(PALETTE) - 1
    for y in range(rows):
        chars: list[str] = []
        for x in range(columns):
            value = pixels[x, y]
            if value > 228:
                chars.append(" ")
                continue
            index = round((255 - value) / 255 * last)
            chars.append(PALETTE[max(0, min(last, index))])
        lines.append("".join(chars).rstrip())
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def load_portrait(token: str) -> list[str]:
    art_path = ASSETS / "art.txt"
    try:
        raw = request(AVATAR_URL, token)
        image = Image.open(io.BytesIO(raw))
        lines = portrait_lines(image)
        ink = sum(sum(ch != " " for ch in line) for line in lines)
        if lines and ink > 80:
            art_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return lines
    except (OSError, urllib.error.URLError, ValueError):
        pass
    if art_path.exists():
        return [line.rstrip() for line in art_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return ["Luis", "De León"]


def escape(value: str) -> str:
    return html.escape(value, quote=False)


def dot_fill(length: int) -> str:
    return (". " * (max(0, length) // 2 + 1))[: max(0, length)]


def row(key: str, value: str, y: int) -> str:
    prefix = f". {key}: "
    gap = PANEL_CHARS - len(prefix) - len(value) - 1
    return (
        f'<text x="{PANEL_X}" y="{y}" xml:space="preserve">'
        f'<tspan fill="var(--muted)">. </tspan>'
        f'<tspan fill="var(--key)">{escape(key)}:</tspan>'
        f'<tspan fill="var(--muted)"> {escape(dot_fill(gap))} </tspan>'
        f'<tspan fill="var(--value)">{escape(value)}</tspan></text>'
    )


def portrait_markup(lines: list[str], line_height: float) -> str:
    return "\n".join(
        f'<tspan x="28" y="{36 + index * line_height:.1f}">{escape(line or " ")}</tspan>'
        for index, line in enumerate(lines)
    )


def render(lines: list[str], theme_name: str) -> str:
    theme = THEMES[theme_name]
    line_height = 15.5
    portrait_top = 36
    height = int(portrait_top + len(lines) * line_height + 32)
    width = 1180
    # Spread the prompt and the four lines across the same height as the portrait.
    prompt_y = portrait_top + 28
    last_y = portrait_top + (len(lines) - 1) * line_height - 24
    step = (last_y - prompt_y) / len(ROWS)
    text_top = prompt_y + step
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
        "<title id=\"title\">Luis De León</title>",
        "<desc id=\"desc\">ASCII portrait and a short terminal card.</desc>",
        "<style>",
        ":root {" + " ".join(f"--{key}: {value};" for key, value in theme.items()) + "}",
        'text { font-family: ui-monospace, "SFMono-Regular", Menlo, Consolas, "Liberation Mono", monospace; font-size: 16px; }',
        '.portrait { font-size: 12px; font-weight: 700; fill: var(--portrait); }',
        "</style>",
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="12" fill="var(--background)" stroke="var(--border)"/>',
        f'<text class="portrait" xml:space="preserve">{portrait_markup(lines, line_height)}</text>',
        f'<text x="{PANEL_X}" y="{prompt_y:.0f}" fill="var(--heading)" font-weight="700" xml:space="preserve">'
        f'luis@deleon:~</text>',
    ]
    for index, (key, value) in enumerate(ROWS):
        parts.append(row(key, value, round(text_top + index * step)))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def picture(dark: str, light: str, alt: str, width: str) -> str:
    return (
        "<picture>\n"
        f'  <source media="(prefers-color-scheme: dark)" srcset="{dark}">\n'
        f'  <source media="(prefers-color-scheme: light)" srcset="{light}">\n'
        f'  <img alt="{alt}" src="{dark}" width="{width}">\n'
        "</picture>"
    )


def readme(version: int) -> str:
    card = picture(
        f"assets/dark_mode.svg?v={version}",
        f"assets/light_mode.svg?v={version}",
        "Luis De León",
        "100%",
    )
    stack = picture(
        "assets/stack-dark.svg",
        "assets/stack-light.svg",
        "TypeScript, JavaScript, Python, Java, React, Vite, Node.js, Express, MongoDB, Three.js, Tailwind",
        "488",
    )
    graph = picture(
        f"assets/contributions-dark.svg?v={version}",
        f"assets/contributions-light.svg?v={version}",
        "Contributions in the last year",
        "100%",
    )
    links = (
        ("https://ldeleon.com", "site", "ldeleon.com"),
        ("https://www.linkedin.com/in/ldeleonb", "linkedin", "LinkedIn"),
        ("https://x.com/luisdeleondev", "x", "X"),
        ("https://instagram.com/luisdeleondev", "instagram", "Instagram"),
        ("https://devpost.com/LuisDeLeon24", "devpost", "Devpost"),
    )
    social = []
    for href, name, label in links:
        icon = picture(
            f"assets/social/{name}-dark.svg",
            f"assets/social/{name}-light.svg",
            label,
            "36",
        )
        social.append(f'  <a href="{href}">{icon}</a>')
    return (
        card
        + "\n\n<p align=\"center\">\n"
        + stack
        + "\n</p>\n\n<p align=\"center\">\n"
        + graph
        + "\n</p>\n\n<p align=\"center\">\n"
        + "\n  &nbsp;&nbsp;\n  ".join(social)
        + "\n</p>\n"
    )


def write_if_changed(path: Path, content: str) -> bool:
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    path.write_text(content, encoding="utf-8")
    return True


def main() -> None:
    token = auth_token()
    ASSETS.mkdir(parents=True, exist_ok=True)
    lines = load_portrait(token)
    changed = False
    for theme_name in THEMES:
        changed |= write_if_changed(ASSETS / f"{theme_name}_mode.svg", render(lines, theme_name))
    readme_path = ROOT / "README.md"
    current = readme_path.read_text(encoding="utf-8") if readme_path.exists() else ""
    if changed or 'alt="ldeleon.com" src="assets/social/site-dark.svg" width="36"' not in current:
        version = int(dt.datetime.now(dt.timezone.utc).timestamp())
        write_if_changed(readme_path, readme(version))
    print(f"portrait {len(lines)} lines")


if __name__ == "__main__":
    main()
