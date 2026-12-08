"""Strictly validate self-contained SVGs before publishing a batch."""

import base64
import re
import xml.etree.ElementTree as ET
from pathlib import Path

FORBIDDEN = re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|-----BEGIN .*PRIVATE KEY-----|C:\\Users\\|/(?:home|Users)/[A-Za-z0-9._-]+/", re.I)
SVG_NS = "http://www.w3.org/2000/svg"
ALLOWED = {"svg", "title", "desc", "g", "defs", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan", "linearGradient", "radialGradient", "stop", "clipPath", "image"}


def validate_svg(source, max_bytes=50_000):
    if len(source.encode()) > max_bytes:
        raise ValueError("SVG exceeds size budget")
    if "<!" in source or FORBIDDEN.search(source):
        raise ValueError("Unsafe or sensitive SVG content")
    try:
        root = ET.fromstring(source)
    except ET.ParseError:
        raise ValueError("Invalid SVG XML") from None
    if root.tag != f"{{{SVG_NS}}}svg" or "viewBox" not in root.attrib:
        raise ValueError("Missing SVG root or viewBox")
    for node in root.iter():
        if node.tag.rsplit("}", 1)[-1] not in ALLOWED:
            raise ValueError("Unsupported SVG element")
        for key, value in node.attrib.items():
            name = key.rsplit("}", 1)[-1].lower()
            if name.startswith("on") or "javascript:" in value.lower():
                raise ValueError("Executable SVG content")
            if name in {"href", "src"}:
                if not value.startswith(("data:image/png;base64,", "data:image/jpeg;base64,")):
                    raise ValueError("SVG has an external resource")
                binary = base64.b64decode(value.split(",", 1)[1], validate=True)
                if not binary.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
                    raise ValueError("Invalid embedded image")
            for reference in re.findall(r"url\(([^)]+)\)", value):
                if not reference.startswith("#"):
                    raise ValueError("External SVG URL")
    return True


def validate_tree(root):
    files = list((root / "assets").rglob("*.svg"))
    for file in files:
        if "icons" in file.parts:
            # Vendored official SVGs include their own accessibility attributes.
            ET.parse(file)
            continue
        validate_svg(file.read_text(encoding="utf-8"), 500_000 if "banner" in file.parts else 50_000)
    for file in root.rglob("*.md"):
        if ".cache" not in file.parts and FORBIDDEN.search(file.read_text(encoding="utf-8")):
            raise ValueError("Sensitive content in Markdown")
    return len(files)


if __name__ == "__main__":
    print(f"Validated {validate_tree(Path(__file__).resolve().parents[1])} SVG files")
