"""Fetch, normalize, render, validate; publish only a completely valid batch."""

import json
import os
import re
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

from . import render_activity, render_projects, render_static, render_stats
from .github_api import APIError, GitHubAPI, get_public_activity
from .svg import LAYOUT, ROOT, THEMES, esc
from .validate_assets import FORBIDDEN, validate_svg


def public_url(url):
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "github.com" or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Expected a public GitHub URL")
    return url


def normalize_calendar(days, start, end):
    result = []
    current = start
    while current <= end:
        key = current.isoformat()
        if key not in days or type(days[key]) is not int or days[key] < 0:
            raise APIError("Incomplete daily calendar; previous assets retained")
        result.append({"date": key, "count": days[key]})
        current += timedelta(days=1)
    return result


def collect(api, config, now):
    login = config["username"]
    if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", login):
        raise ValueError("Invalid username")
    repos = api.public_repositories(login)
    owned = [r for r in repos if r["owner"]["login"].lower() == login.lower()]
    start = datetime(now.year, 1, 1, tzinfo=timezone.utc)
    days, totals = get_public_activity(api, login, start, now)
    year_calendar = normalize_calendar(days, start.date(), now.date())
    month_start = now.date() - timedelta(days=config["activity_days"] - 1)
    if month_start < start.date():
        earlier, _ = get_public_activity(api, login, datetime.combine(month_start, datetime.min.time(), timezone.utc), start - timedelta(microseconds=1))
        days = earlier | days
    projects = []
    for item in config["projects"]:
        repo = next((r for r in owned if r["name"] == item["repository"] and not r["fork"]), None)
        # A project that is made private or removed disappears from the showcase.
        if repo is None:
            continue
        release = api.request(f'/repos/{login}/{repo["name"]}/releases/latest', missing_ok=True)
        project = {"name": repo["name"], "url": public_url(repo["html_url"]), "stars": repo["stargazers_count"], "release": None}
        if release:
            if release["draft"] or release["prerelease"]:
                raise APIError("Latest stable release validation failed")
            asset = next((a for a in release["assets"] if a["name"] == item["download_asset"] and a["state"] == "uploaded"), None)
            version = release["tag_name"]
            if len(version) > 24 or FORBIDDEN.search(version):
                raise APIError("Invalid release version")
            project["release"] = {"version": version, "url": public_url(release["html_url"]), "download": public_url(asset["browser_download_url"]) if asset else None}
        projects.append(project)
    return {
        "as_of": now.date().isoformat(), "scope": "public-repository-contributions-utc",
        "repositories": len(owned), "stars": sum(r["stargazers_count"] for r in owned),
        "year": totals, "year_total": sum(d["count"] for d in year_calendar),
        "days": normalize_calendar(days, month_start, now.date()), "projects": projects,
    }


def picture(path, alt):
    # GitHub supports <picture>; mobile gets larger type, not a shrunk desktop dashboard.
    breakpoint = LAYOUT["mobile_breakpoint"]
    return f'''<picture>
  <source media="(prefers-color-scheme: dark) and (max-width: {breakpoint}px)" srcset="{path}-mobile-dark.svg">
  <source media="(max-width: {breakpoint}px) and (prefers-color-scheme: light)" srcset="{path}-mobile-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="{path}-dark.svg">
  <img src="{path}-light.svg" width="100%" alt="{esc(alt)}">
</picture>'''


def readme(config, data):
    stack = ", ".join(technology["name"] for technology in config["technologies"])
    chunks = [picture("assets/banner/header", config["display_name"] + " — " + config["subtitle"]), "", config["bio"], "", picture("assets/generated/technologies", "Технологии: " + stack), "", picture("assets/generated/stats", "Публичные репозитории, звёзды, коммиты и contributions"), ""]
    for i, project in enumerate(data["projects"]):
        chunks += [f'<a href="{esc(project["url"])}">\n' + picture(f"assets/generated/project-{i}", project["name"] + " — нативный редактор прицелов для Windows") + "\n</a>", ""]
        links = [f'[Исходный код]({project["url"]})']
        if project["release"]:
            release = project["release"]
            links += [f'[Релиз {release["version"]}]({release["url"]})']
            if release["download"]:
                links += [f'[Скачать для Windows]({release["download"]})']
        chunks += [" · ".join(links), ""]
    if not data["projects"]:
        chunks += ["Публичные проекты появятся здесь после публикации.", ""]
    chunks += [picture("assets/generated/activity", "График публичных contributions за 30 календарных дней"), "", f'<sub>Данные на {data["as_of"]} · UTC · сегодняшний день ещё не завершён. Contributions включают коммиты, PR, issues, reviews и создание публичных репозиториев. [Как это считается](docs/MAINTENANCE.md#данные-и-приватность).</sub>', "", picture("assets/decorative/footer", "HaunTed — built with precision"), ""]
    return "\n".join(chunks)


def render_all(config, data):
    output = {}
    for mode in ("dark", "light"):
        theme = THEMES[mode]
        for mobile in (False, True):
            suffix = ("-mobile" if mobile else "") + "-" + mode + ".svg"
            output["assets/banner/header" + suffix] = render_static.banner(config, theme, mobile, mode == "light")
            output["assets/generated/technologies" + suffix] = render_static.technologies(config, theme, mobile)
            output["assets/generated/stats" + suffix] = render_stats.render(data, theme, mobile)
            output["assets/generated/activity" + suffix] = render_activity.render(data, theme, mobile)
            for i, project in enumerate(data["projects"]):
                settings = next(p for p in config["projects"] if p["repository"] == project["name"])
                output[f"assets/generated/project-{i}" + suffix] = render_projects.render(project, settings, theme, mobile)
            output["assets/decorative/footer" + suffix] = render_static.footer(theme, mobile)
        output[f"assets/decorative/divider-{mode}.svg"] = render_static.divider(theme)
    output["README.md"] = readme(config, data)
    output["assets/generated/public-data.json"] = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    return output


def publish_batch(root, output):
    # Validate everything before touching a single known-good file.
    for path, content in output.items():
        destination = root / path
        if not destination.resolve().is_relative_to(root.resolve()) or FORBIDDEN.search(content):
            raise ValueError("Invalid publication path or sensitive content")
        if path.endswith(".svg"):
            validate_svg(content, 500_000 if "/banner/" in path else 50_000)
    changed = 0
    # Staging is on the same filesystem; each replacement is atomic. CI pushes the
    # complete git tree only after all steps pass, so a failed run publishes nothing.
    with tempfile.TemporaryDirectory(dir=root / ".cache") as stage:
        for i, (path, content) in enumerate(output.items()):
            destination = root / path
            data = content.encode("utf-8")
            if destination.exists() and destination.read_bytes() == data:
                continue
            staged = Path(stage) / str(i)
            staged.write_bytes(data)
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(staged, destination)
            changed += 1
    # Remove stale showcase cards if a formerly public project is no longer listed.
    for obsolete in (root / "assets/generated").glob("project-*.svg"):
        if obsolete.relative_to(root).as_posix() not in output:
            obsolete.unlink()
            changed += 1
    return changed


def main():
    (ROOT / ".cache").mkdir(exist_ok=True)
    config = json.loads((ROOT / "config/profile.json").read_text(encoding="utf-8"))
    data = collect(GitHubAPI(), config, datetime.now(timezone.utc))
    changed = publish_batch(ROOT, render_all(config, data))
    print(f"Validated public data; {changed} files changed")


if __name__ == "__main__":
    main()
