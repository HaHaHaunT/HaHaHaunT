"""Shared, escaped SVG primitives. All assets are self-contained."""

import base64
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
THEMES = json.loads((ROOT / "config/theme.json").read_text(encoding="utf-8"))
LAYOUT = THEMES["layout"]


def canvas_width(mobile=False):
    return LAYOUT["mobile_width" if mobile else "width"]


def esc(value):
    return html.escape(str(value), quote=True)


def text(x, y, value, size=22, fill="text", weight=400, theme=None, **attrs):
    color = (theme or {}).get(fill, fill)
    extra = " ".join(f'{key.replace("_", "-")}="{esc(value)}"' for key, value in attrs.items())
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}" {extra}>{esc(value)}</text>'


def rect(x, y, width, height, theme, radius=None, fill="surface", stroke=True):
    radius = LAYOUT["radius"] if radius is None else radius
    return f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{radius}" fill="{theme.get(fill, fill)}" stroke="{theme["border"] if stroke else "none"}"/>'


def svg(width, height, body, title, description=""):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'fill="none" role="img" aria-labelledby="title desc" font-family="{esc(THEMES["font"])}">'
        f'<title id="title">{esc(title)}</title><desc id="desc">{esc(description)}</desc>{body}</svg>\n'
    )


def icon(name, x, y, size, color):
    file = ROOT / "assets/icons" / (name + ".svg")
    if not file.resolve().is_relative_to((ROOT / "assets/icons").resolve()):
        raise ValueError("Invalid icon path")
    source = file.read_text(encoding="utf-8")
    inner = source[source.index(">") + 1:source.rindex("</svg>")]
    inner = re.sub(r"<title>.*?</title>", "", inner, flags=re.S)
    if name.startswith("lucide/"):
        style = f'fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
    else:
        style = f'fill="{color}"'
    return f'<g transform="translate({x} {y}) scale({size / 24:.5f})" {style}>{inner}</g>'


def image_data(path):
    file = ROOT / path
    mime = "image/jpeg" if file.suffix == ".jpg" else "image/png"
    return f'data:{mime};base64,' + base64.b64encode(file.read_bytes()).decode()


def section_label(x, y, number, name, theme):
    return text(x, y, number, 17, "accent", 600, theme, letter_spacing=2) + text(x + 40, y, name, 25, "text", 600, theme)
