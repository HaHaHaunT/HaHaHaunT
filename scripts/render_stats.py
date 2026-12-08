from .svg import LAYOUT, canvas_width, icon, rect, section_label, svg, text


def render(data, theme, mobile=False):
    width = canvas_width(mobile)
    gap, pad = LAYOUT["gap"], 1
    card_width = (width - gap - 2) / 2
    height = 492 if mobile else 410
    card_height = 169 if mobile else 146
    top = 62
    year = data["as_of"][:4]
    items = [
        ("git-fork", "Публичные репозитории", data["repositories"], "Собственные · включая профиль"),
        ("star", "Звёзды проектов", data["stars"], "В публичных репозиториях"),
        ("git-commit-horizontal", f"Коммиты · {year}", data["year"]["commits"], "Публичные · по правилам GitHub"),
        ("activity", "Contributions · 30 дней", sum(d["count"] for d in data["days"]), "В публичных репозиториях"),
    ]
    if mobile:
        items = [
            ("git-fork", "Репозитории", data["repositories"], "Публичные · включая профиль"),
            ("star", "Звёзды", data["stars"], "Публичные проекты"),
            ("git-commit-horizontal", f"Коммиты · {year}", data["year"]["commits"], "По правилам GitHub"),
            ("activity", "Вклады · 30 дней", sum(d["count"] for d in data["days"]), "Публичные contributions"),
        ]
    body = section_label(0, 29, "02", "В цифрах", theme)
    for i, (name, label, value, note) in enumerate(items):
        x = pad + (i % 2) * (card_width + gap)
        y = top + (i // 2) * (card_height + gap)
        body += rect(x, y, card_width, card_height, theme)
        body += icon("lucide/" + name, x + 24, y + 22, 23, theme["accent"])
        font = 24 if mobile else 22
        body += text(x + 60, y + 40, label, font, "muted", 400, theme)
        body += text(x + 24, y + 100, f'{value:,}'.replace(",", " "), 54, "text", 600, theme, letter_spacing=-1.5)
        body += text(x + 25, y + 132, note, 19, "muted", 400, theme)
    baseline = top + 2 * card_height + gap + 33
    if mobile:
        body += text(2, baseline, f'{year}: {data["year_total"]} contributions · {data["year"]["pull_requests"]} PR · {data["year"]["issues"]} issues', 20, "muted", 400, theme)
        body += text(2, baseline + 30, "Текущий год · только публичные данные", 19, "muted", 400, theme)
    else:
        body += text(2, baseline, f'{year}: {data["year_total"]} contributions / {data["year"]["pull_requests"]} pull requests / {data["year"]["issues"]} issues', 20, "muted", 400, theme)
        body += text(width - 1, baseline, "Только публичные данные", 19, "muted", 400, theme, text_anchor="end")
    return svg(width, height, body, "Публичная статистика HaunTed", f'Данные GitHub на {data["as_of"]}, UTC. Коммиты не равны contributions.')
