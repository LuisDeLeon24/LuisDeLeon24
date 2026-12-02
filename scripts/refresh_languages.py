import argparse
from collections import Counter
from html import escape
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import quote

from PIL import Image, ImageDraw, ImageFont


def github_api(endpoint, *options):
    output = subprocess.check_output(["gh", "api", endpoint, *options], encoding="utf-8")
    return json.loads(output)


def language_usage(owner):
    pages = github_api(
        f"users/{quote(owner, safe='')}/repos?per_page=100&type=owner",
        "--paginate",
        "--slurp",
    )
    repositories = [repo for page in pages for repo in page if not repo["fork"] and not repo["private"]]
    totals = Counter()
    for repo in repositories:
        name = quote(repo["name"], safe="")
        totals.update(github_api(f"repos/{quote(owner, safe='')}/{name}/languages"))
    return len(repositories), totals


def render_cards(root, repository_count, totals):
    languages = sorted(totals.items(), key=lambda row: (-row[1], row[0]))
    total = sum(totals.values())
    if not total:
        raise ValueError("GitHub returned no language data")

    shown = languages[:6]
    if len(languages) > 6:
        shown = languages[:5] + [("Other", sum(size for _, size in languages[5:]))]

    scale = 2
    width, height = 452, 202
    font_directory = Path("C:/Windows/Fonts")
    title_font = ImageFont.truetype(str(font_directory / "georgia.ttf"), 25 * scale)
    label_font = ImageFont.truetype(str(font_directory / "seguisb.ttf"), 14 * scale)
    detail_font = ImageFont.truetype(str(font_directory / "segoeui.ttf"), 13 * scale)
    themes = {
        "light": {
            "background": "#F5F1E9", "ink": "#271B1B", "muted": "#614F4F", "border": "#D8C9BE",
            "segments": ["#781E24", "#AD6252", "#A37835", "#456E78", "#5B6C4E", "#8B7D76"],
        },
        "dark": {
            "background": "#181316", "ink": "#F5F1E9", "muted": "#C3B2AD", "border": "#4D393D",
            "segments": ["#DA777F", "#DC9B82", "#DAB06A", "#86B5C2", "#AAB990", "#8C7F83"],
        },
    }
    for mode, theme in themes.items():
        card = Image.new("RGBA", (width * scale, height * scale))
        draw = ImageDraw.Draw(card)
        draw.rounded_rectangle(
            (0, 0, width * scale - 1, height * scale - 1),
            radius=12 * scale, fill=theme["background"], outline=theme["border"], width=scale,
        )
        draw.text((22 * scale, 14 * scale), "Languages by file size", fill=theme["ink"], font=title_font)
        subtitle = f"Code bytes across {repository_count} public, non-fork repos"
        draw.text((23 * scale, 50 * scale), subtitle, fill=theme["muted"], font=detail_font)

        bar_width, bar_height = (width - 46) * scale, 10 * scale
        bar = Image.new("RGB", (bar_width, bar_height), theme["segments"][-1])
        segment_draw = ImageDraw.Draw(bar)
        cumulative = 0
        for (_, size), color in zip(shown, theme["segments"]):
            start = round(cumulative / total * bar_width)
            cumulative += size
            stop = round(cumulative / total * bar_width)
            if stop > start:
                segment_draw.rectangle((start, 0, stop - 1, bar_height - 1), fill=color)
        mask = Image.new("L", bar.size)
        ImageDraw.Draw(mask).rounded_rectangle(
            (0, 0, bar_width - 1, bar_height - 1), radius=bar_height // 2, fill=255,
        )
        card.paste(bar, (23 * scale, 80 * scale), mask)

        for index, ((language, size), color) in enumerate(zip(shown, theme["segments"])):
            row, column = divmod(index, 2)
            x = (23 + column * 207) * scale
            y = (109 + row * 25) * scale
            draw.ellipse((x, y + 7 * scale, x + 8 * scale, y + 15 * scale), fill=color)
            left = x + 15 * scale
            draw.text((left, y), language, fill=theme["ink"], font=label_font)
            left += draw.textlength(language, font=label_font) + 7 * scale
            percentage = f"{size / total:.1%}"
            draw.text((left, y + scale), percentage, fill=theme["muted"], font=detail_font)
        card.save(root / "assets" / f"languages-{mode}.png", optimize=True)

    readme = root / "README.md"
    percentages = ", ".join(f"{language} {size / total:.1%}" for language, size in shown)
    alt = f"Languages by file size across {repository_count} public, non-fork repositories. {percentages}."
    original = readme.read_text(encoding="utf-8")
    updated, replacements = re.subn(
        r'(src="assets/languages-light\.png"[^>]*? alt=")[^"]*(")',
        lambda match: match[1] + escape(alt, quote=True) + match[2],
        original,
    )
    if replacements != 1:
        raise ValueError("Expected exactly one language card in README.md")
    if updated != original:
        readme.write_text(updated, encoding="utf-8", newline="\n")
    print(alt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Refresh the GitHub profile's language cards.")
    parser.add_argument("owner", help="GitHub username")
    args = parser.parse_args()
    count, bytes_by_language = language_usage(args.owner)
    render_cards(Path(__file__).resolve().parents[1], count, bytes_by_language)
