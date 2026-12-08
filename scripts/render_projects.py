from .svg import canvas_width, esc, icon, image_data, rect, section_label, svg, text


def render(project, config, theme, mobile=False):
    width = canvas_width(mobile)
    height = 351 if mobile else 311
    body = section_label(0, 29, "03", "Проект в фокусе", theme)
    body += rect(1, 61, width - 2, height - 62, theme)
    body += f'<defs><radialGradient id="projectGlow"><stop stop-color="{theme["emerald"]}" stop-opacity=".12"/><stop offset="1" stop-color="{theme["emerald"]}" stop-opacity="0"/></radialGradient><clipPath id="card"><rect x="1" y="61" width="{width - 2}" height="{height - 62}" rx="18"/></clipPath></defs>'
    body += f'<circle cx="{width - 80}" cy="180" r="250" fill="url(#projectGlow)" clip-path="url(#card)"/>'
    body += rect(29, 91, 82, 82, theme, radius=20, fill="secondary")
    body += f'<image href="{esc(image_data(config["logo"]))}" x="37" y="99" width="66" height="66"/>'
    body += text(132, 118, "ПРИЛОЖЕНИЕ ДЛЯ WINDOWS", 17, "accent", 600, theme, letter_spacing=1.6)
    body += text(132, 158, project["name"], 39 if mobile else 42, "text", 600, theme, letter_spacing=-1)
    y = 214 if mobile else 214
    if mobile:
        for line in config["description"]:
            body += text(30, y, line, 26, "muted", 400, theme)
            y += 34
    else:
        body += text(30, y, " ".join(config["description"]), 25, "muted", 400, theme)
    body += text(30, height - 40, config["tags"], 21, "accent", 500, theme)
    release = project.get("release")
    version = release["version"] if release else "Релиз не опубликован"
    body += text(width - 30, height - 40, version, 24, "bright", 600, theme, text_anchor="end")
    body += icon("lucide/star", width - 92, 99, 22, theme["accent"])
    body += text(width - 32, 119, project["stars"], 23, "muted", 400, theme, text_anchor="end")
    return svg(width, height, body, project["name"], " ".join(config["description"]) + " Ссылки на код, релизы и загрузку расположены под карточкой.")
