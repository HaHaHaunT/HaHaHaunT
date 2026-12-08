import math
from datetime import date

from .svg import rect, section_label, svg, text


def coordinates(counts, left, top, width, height):
    if not counts or any(type(v) is not int or v < 0 for v in counts):
        raise ValueError("Invalid daily activity")
    maximum = max(counts)
    step = max(1, math.ceil(maximum / 4))
    ceiling = step * 4
    return [(left + i * width / max(1, len(counts) - 1), top + height - v / ceiling * height) for i, v in enumerate(counts)], ceiling


def render(data, theme, mobile=False):
    width = 720 if mobile else 1000
    height = 566 if mobile else 464
    counts = [d["count"] for d in data["days"]]
    total, maximum = sum(counts), max(counts)
    body = section_label(0, 30, "04", "Ритм работы", theme)
    body += rect(1, 60, width - 2, height - 61, theme)
    start = date.fromisoformat(data["days"][0]["date"]).strftime("%d.%m")
    end = date.fromisoformat(data["days"][-1]["date"]).strftime("%d.%m.%Y")
    body += text(29, 102, f"{start} — {end}", 23, "text", 500, theme)
    body += text(29, 135, "Contributions в публичных репозиториях · UTC", 20, "muted", 400, theme)
    left, top, plot_width, plot_height = 66, 173, width - 100, 177 if mobile else 143
    points, ceiling = coordinates(counts, left, top, plot_width, plot_height)
    bottom = top + plot_height
    body += f'<defs><linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop stop-color="{theme["accent"]}" stop-opacity=".24"/><stop offset="1" stop-color="{theme["accent"]}" stop-opacity="0"/></linearGradient></defs>'
    for index in range(5):
        y = top + index * plot_height / 4
        body += f'<path d="M{left} {y}H{left + plot_width}" stroke="{theme["border"]}" stroke-dasharray="3 7"/>'
        body += text(left - 17, y + 6, ceiling - index * ceiling // 4, 18, "muted", 400, theme, text_anchor="end")
    line = "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in points)
    body += f'<path d="{line} L{points[-1][0]:.2f} {bottom} L{left} {bottom}Z" fill="url(#area)"/>'
    # Straight interpolation is honest: no overshoot, negative values or invented peaks.
    body += f'<path d="{line}" stroke="{theme["accent"]}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>'
    for i, (x, y) in enumerate(points):
        if counts[i]:
            body += f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3" fill="{theme["bright"]}"/>'
    for i in [0, len(counts) // 2, len(counts) - 1]:
        label = date.fromisoformat(data["days"][i]["date"]).strftime("%d.%m")
        body += text(points[i][0], bottom + 30, label, 19, "muted", 400, theme, text_anchor="middle")
    summary_top = bottom + 75
    summaries = [(str(total), "за период"), (f"{total / len(counts):.1f}".replace(".", ","), "в среднем / день"), (str(maximum), "максимум / день"), (str(sum(v > 0 for v in counts)), "активных дней")]
    for i, (value, label) in enumerate(summaries):
        if mobile:
            x = 30 + (i % 2) * 346
            y = summary_top + (i // 2) * 65
            body += text(x, y, value, 31, "bright", 600, theme)
            body += text(x + 78, y - 2, label, 20, "muted", 400, theme)
        else:
            x = 30 + i * 243
            body += text(x, summary_top, value, 34, "bright", 600, theme)
            body += text(x, summary_top + 29, label, 20, "muted", 400, theme)
    return svg(width, height, body, "Активность за последние 30 календарных дней", "Коммиты, созданные PR и issues, code reviews и создание публичных репозиториев. Сегодняшний день не завершён. Приватные вклады и регистрация аккаунта исключены.")
