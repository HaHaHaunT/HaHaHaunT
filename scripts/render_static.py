from .svg import LAYOUT, canvas_width, esc, icon, image_data, rect, section_label, svg, text


def banner(config, theme, mobile=False, light=False):
    width = canvas_width(True) if mobile else LAYOUT["header_width"]
    height = LAYOUT["header_height"]
    body = f'<defs><clipPath id="banner"><rect width="{width}" height="{height}" rx="24"/></clipPath><linearGradient id="fade"><stop stop-color="{theme["background"]}"/><stop offset=".40" stop-color="{theme["background"]}" stop-opacity=".98"/><stop offset=".76" stop-color="{theme["background"]}" stop-opacity="{.3 if light else 0}"/><stop offset="1" stop-color="{theme["background"]}" stop-opacity="0"/></linearGradient></defs>'
    body += f'<g clip-path="url(#banner)"><rect width="{width}" height="{height}" fill="{theme["background"]}"/>'
    image_width = 1320 if mobile else width
    image_x = -580 if mobile else 0
    body += f'<image href="{esc(image_data("assets/banner/atmosphere.jpg"))}" x="{image_x}" y="0" width="{image_width}" height="{height}" preserveAspectRatio="xMidYMid slice"/>'
    body += f'<rect width="{width}" height="{height}" fill="url(#fade)"/></g>'
    left = 37 if mobile else 76
    body += f'<path d="M{left} 83h33" stroke="{theme["accent"]}" stroke-width="2"/>'
    body += text(left + 47, 89, config["username"].upper(), 17 if mobile else 20, "accent", 500, theme, letter_spacing=3)
    body += text(left, 216 if mobile else 230, config["display_name"], 87 if mobile else 116, "text", 600, theme, letter_spacing=-5)
    if mobile:
        parts = config["subtitle"].split(" · ")
        body += text(left + 2, 275, " · ".join(parts[:2]), 25, "bright", 400, theme)
        body += text(left + 2, 312, " · ".join(parts[2:]), 25, "bright", 400, theme)
        body += text(left + 2, 380, config["signature"], 18, "accent", 500, theme, letter_spacing=2)
    else:
        body += text(left + 4, 292, config["subtitle"], 32, "bright", 400, theme)
        body += text(left + 4, 365, config["signature"], 20, "accent", 500, theme, letter_spacing=3)
    body += f'<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="24" stroke="{theme["border"]}"/>'
    return svg(width, height, body, config["display_name"], config["subtitle"])


def technologies(config, theme, mobile=False):
    width, height = canvas_width(mobile), 476 if mobile else 320
    body = section_label(0, 30, "01", "Технологии", theme)
    gap = LAYOUT["gap"]
    primary_width = (width - gap - 2) / 2
    primary_height = 152 if mobile else 126
    for i, tech in enumerate(config["technologies"][:2]):
        x, y = 1 + i * (primary_width + gap), 61
        body += rect(x, y, primary_width, primary_height, theme, fill="secondary")
        body += icon(tech["icon"], x + 24, y + 25, 43, theme["bright"])
        body += text(x + 85, y + 57, tech["name"], 36, "text", 600, theme)
        body += text(x + 25, y + 108, tech["detail"], 21, "muted", 400, theme)
    columns = 3 if mobile else 5
    cell_width = (width - (columns - 1) * gap - 2) / columns
    for i, tech in enumerate(config["technologies"][2:]):
        x = 1 + (i % columns) * (cell_width + gap)
        y = 61 + primary_height + gap + (i // columns) * 124
        body += rect(x, y, cell_width, 108, theme, radius=14)
        body += icon(tech["icon"], x + 19, y + 20, 25, theme["accent"])
        body += text(x + 56, y + 41, tech["name"], 23 if mobile else 22, "text", 500, theme)
        detail = "CI / сборки" if mobile and tech["name"] == "Actions" else tech["detail"]
        body += text(x + 19, y + 82, detail, 22 if mobile else 18, "muted", 400, theme)
    return svg(width, height, body, "Технологии", "Rust и Python; egui, Win32, Serde, Git и GitHub Actions. Подтверждение — публичные исходники и генератор профиля.")


def footer(theme, mobile=False):
    width, height = canvas_width(mobile), 108 if mobile else 94
    body = f'<defs><linearGradient id="line"><stop stop-color="{theme["border"]}" stop-opacity="0"/><stop offset=".5" stop-color="{theme["accent"]}" stop-opacity=".6"/><stop offset="1" stop-color="{theme["border"]}" stop-opacity="0"/></linearGradient></defs><path d="M0 1H{width}" stroke="url(#line)"/>'
    body += f'<g stroke="{theme["accent"]}" stroke-width="2" stroke-linecap="round"><path d="M{width / 2 - 17} 31v20m16-20v20m-16-10h16"/></g>'
    body += text(width / 2, 83, "HAUNTED — BUILT WITH PRECISION", 20 if mobile else 18, "muted", 500, theme, text_anchor="middle", letter_spacing=2.2)
    return svg(width, height, body, "HaunTed — built with precision")


def divider(theme):
    width = canvas_width()
    return svg(width, 20, f'<path d="M0 10H{width}" stroke="{theme["border"]}" stroke-opacity=".6"/>', "Разделитель")
