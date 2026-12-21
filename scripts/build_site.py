"""Compile the bilingual Pages archive and its offline downloads from repository files."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from html import escape
import os
from pathlib import Path
import re
import shutil
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

from build_demo import (
    ROOT, SIMULATION_PROJECT, append_figure, append_project_details, load_projects, markdown_text, project_updates,
)
from render_readme import LANGUAGE_NAMES, LEGACY_REDIRECT, TEXT_MOTION, html_suffix, render_article
from report_language import CHINESE, ENGLISH, LANGUAGES, split_markdown
from recovery_report import recovery_section
from site_figures import experiment, illustration
from style_site_images import style_site_images


@dataclass
class Article:
    title: str
    body: str
    styles: str = ""
    script: str = ""
    study_nav: str = ""
    feature: str = ""


def localized(path, language):
    """Resolve a page relative to the published site, keeping fragment identifiers."""
    return str(path).removesuffix(".html") + html_suffix(language)


def relative(path, output):
    return os.path.relpath(path, output.parent).replace(os.sep, "/")


def rebase(body, source, output, language):
    """Rebase copied files for the homepage alias and preserve the language on local pages."""
    def link(match):
        key, value = match.groups()
        url = urlsplit(value)
        if url.scheme or url.netloc or not url.path or url.path.startswith("/"):
            return match[0]
        target = Path(os.path.normpath(source.parent / url.path))
        fragment = url.fragment
        if target.name == "report.md":
            target = target.with_name("index.html")
        elif target.name == "README.md" and source.suffix == ".md" and target.parts[0] == "studies":
            target = target.with_name("index.html")
            if fragment in ("en", "zh"):
                fragment = ""
        if target.suffix == ".html":
            target = Path(localized(target, language))
        href = url._replace(path=relative(target, output), fragment=fragment).geturl()
        return f'{key}="{href}"'

    return re.sub(r'\b(href|src|poster)="([^"]+)"', link, body)


def extract_study(path, language):
    """Keep the supplied plots, video players, equations and data intact, without an iframe."""
    html = path.read_text(encoding="utf-8")
    head, _, body = html.partition("<body>")
    styles = head[head.index("<style>"):head.index("</head>")]
    article, scripts = body.split("</footer>", 1)
    scripts = scripts.split("</body>")[0]
    title = BeautifulSoup(article.split("</h1>", 1)[0].split("<h1>")[1], "html.parser")
    nav = article.split('<div class="navset">')[1].split('</div><button')[0]
    nav_label = "楼梯实验" if language == CHINESE else "Stair studies"
    article = article.split("</nav>", 1)[1] + "</footer>"
    study_nav = f'<nav aria-label="{nav_label}" class="study-nav">{nav}</nav>'

    # The source implements an in-page language toggle. The archive has stable URLs for each
    # language instead. Leave all of the experiment-specific script outside these markers.
    start = scripts.index("const root=document.documentElement")
    end = scripts.index("const T=", start)
    scripts = scripts[:start] + "const root=document.documentElement, zh=root.lang==='zh-CN';\n" + scripts[end:]
    start = scripts.index("function lang(change=false){")
    end = scripts.index("$('jump').onchange=", start)
    scripts = scripts[:start] + """function lang(){
 all('.indexer option').forEach(o=>o.textContent=zh?o.dataset.z:o.dataset.e);
 all('[data-en]').forEach(el=>el.setAttribute(el.dataset.attr||'aria-label',T(el.dataset.en,el.dataset.zh)));
 render.forEach(f=>f());
 toc();
}
""" + scripts[end:]
    scripts = scripts.replace("all('details:not([open])')", "all('main details:not([open])')")
    return Article(title.find(lang=language).get_text(strip=True), article, styles, scripts, study_nav)


def markdown_body(source, language):
    return render_article(source, False, language)[1]


def reading_room(heading, lead, cover, scores, sections, language, kicker, footer):
    """Use the same reading order for the short reports, the meetings and the stair lab."""
    zh = language == CHINESE
    toc, jump, main = [], [], []
    for index, (title, section) in enumerate(sections, 1):
        text = escape(title)
        key = f"part-{index}"
        toc.append(f'<a href="#{key}" data-to="{key}"><em>{index:02}</em><span>{text}</span></a>')
        jump.append(f'<option value="{key}">{index:02}  {text}</option>')
        main.append(f'<section id="{key}"><div class="sectionhead"><span class="no">{index:02}</span>'
                    f'<h2>{text}</h2></div>{section}</section>')
    title = escape(heading)
    score_row = f'<div class="scores" style="--n:{len(scores)}">{"".join(scores)}</div>' if scores else ""
    body = f"""<header id="top"><div class="top"><div class="lead{' prose' if not cover else ''}">
<div><div class="kicker">{escape(kicker)}</div><h1>{title}</h1>{lead}</div>{cover}
</div>{score_row}</div></header>
<div class="indexer"><label for="jump">{"目录" if zh else "Section"}</label>
<select id="jump">{"".join(jump)}</select></div>
<div class="sheet"><aside class="toc"><strong>{"本页目录" if zh else "On this page"}</strong>
{"".join(toc)}</aside><main id="main">{"".join(main)}</main></div>
<footer><div class="bottom"><span>{escape(footer)}</span>
<a href="#top">{"返回顶部 ↑" if zh else "Back to top ↑"}</a></div></footer>"""
    return Article(heading, body)


def dated_report(root, day, config, site, language):
    """Read the localized article directly. Its opening table supplies the four highlights."""
    directory = root / "studies" / day
    zh = language == CHINESE
    markdown = split_markdown((directory / "report.md").read_text(encoding="utf-8"))[int(zh)]
    intro, *parts = markdown.split("\n## ")
    header = BeautifulSoup(markdown_body(intro, language), "html.parser")
    if not parts or not header.h1 or not header.p or not header.table:
        raise ValueError(f"Missing title, lead, highlights or sections for {day} ({language})")
    scores = [f'<div><b>{escape(value.text)}</b><span>{escape(label.text)}</span></div>'
              for label, value in zip(header.select("th"), header.select("td"), strict=True)]
    figure = config["figure"]
    cover = illustration(figure, directory, zh)
    sections = []
    for index, part in enumerate(parts):
        heading, _, text = part.partition("\n")
        section = markdown_body(text, language)
        section = section.replace("<table>", '<div class="scroll" tabindex="0"><table>').replace(
            "</table>", "</table></div>")
        if figure == "recovery":
            section = recovery_section(section, directory, zh)
        else:
            section += experiment(figure, index, directory, zh)
        sections.append((heading.strip(), section))

    for source, recording_day in site.get("recording_dates", {}).items():
        if recording_day != day:
            continue
        clips = site["recordings"][source]
        listing = "\n".join(f"{item['file']}\t{item[language]}" for item in clips)
        videos = markdown_body(f"```recordings\n{listing}\n```", language).replace(
            '="assets/videos/', '="../../assets/videos/')
        if source == SIMULATION_PROJECT:
            videos = videos.replace('<div class="recordings">', '<div class="recordings" id="simulation-footage">')
        for i, (heading, section) in enumerate(sections):
            if ".mp4" in section:
                sections[i] = (heading, re.sub(r'<p><a href="[^"]+\.mp4">.*?</a></p>', lambda _: videos, section))
                break
        else:
            sections.append(("仿真录像" if zh else "Simulation footage", videos))

    subject = "仿真验证" if config["source"] == "agibot-d1-sim" else "机器人实验"
    if not zh:
        subject = "Simulation" if config["source"] == "agibot-d1-sim" else "Robot experiments"
    article = reading_room(header.h1.text, str(header.p), cover, scores, sections, language,
                           f"D1 / {subject} · {day}", f"Agibot-D1 · {day}")
    if figure == "recovery":
        article.feature = "recovery"
    return article


def meeting_report(site, names, reports, language):
    zh = language == CHINESE
    sections = []
    for source in site["meetings"]:
        report = reports[source]
        content = []
        if "abstract" in report:
            abstract = report["abstract"][language].removeprefix("---\n")
            figures = report["figures"]
            # The approved first subsection consists only of a heading and the stair diagram.
            first, _, rest = abstract.partition("\n")
            diagram = figures[1]
            content.extend([first, "", f'![{diagram[language]}]({diagram["asset"]})', "", rest])
        else:
            append_figure(content, source, report, language)
            for name, paragraphs in report[language].items():
                content.extend(["", f"### {name}", "", "\n\n".join(paragraphs)])
        title = names[source]
        if source == "responsibility-division":
            title = "11 月 28 日 · 送水任务与团队分工" if zh else "November 28 · Delivery task and responsibilities"
        sections.append((title, markdown_body("\n".join(content), language)))
    cover = reports[site["meetings"][0]]["figures"][0]
    picture = f'<div class="cover diagram"><img src="{cover["asset"]}" alt="{escape(cover[language])}"></div>'
    lead = ("11 月 28 日，团队明确了送水任务的场地和分工。12 月 7 日，讨论转向真机爬楼、负载稳定性和仿真场景。"
            "以下按时间倒序收录两次讨论，方便对照研究计划和后续实验。"
            if zh else "The team defined the water-delivery task and assigned responsibilities on November 28. "
            "On December 7 the discussion turned to stair climbing, load stability and simulation environments. "
            "The more recent meeting appears first.")
    return reading_room("会议纪要" if zh else "Meetings", f"<p>{lead}</p>", picture, [], sections, language,
                        "D1 / 研究讨论" if zh else "D1 / Research discussions",
                        "讨论记录与工作计划" if zh else "Discussion notes and research plans")


def calendar(site, names, records, reports, language):
    """Merge same-day source updates. Keep meetings and excluded snapshot entries out of dates."""
    updates = defaultdict(list)
    for source in names:
        for item in project_updates(records.get(source), reports.get(source, {}), language):
            day = date.fromisoformat(item["date"]).isoformat()
            key = "meetings" if source in site.get("meetings", []) else day
            text = f"{day} · {item['text']}" if key == "meetings" else item["text"]
            if (source, text) not in updates[key]:
                updates[key].append((source, text))
    for day, config in site["studies"].items():
        date.fromisoformat(day)
        if config["source"] not in names:
            raise ValueError(f"Unregistered study source for {day}")
        if day not in updates:
            # A newer dispatch can roll an old log entry out of the upstream snapshot.
            updates[day].append((config["source"], names[config["source"]]))
    days = sorted((day for day in updates if day != "meetings"), reverse=True)
    if site.get("meetings"):
        days.append("meetings")
    return {day: updates[day] for day in days}


def dispatched_report(day, items, names, records, reports, language):
    """New approved source days get a readable report even before a long article is authored."""
    zh = language == CHINESE
    sections = []
    for source in dict.fromkeys(source for source, _ in items):
        lines = [markdown_text(text) for owner, text in items if owner == source]
        details = reports.get(source, {})
        append_figure(lines, source, details, language, "../../")
        progress = records.get(source)
        if progress or details:
            append_project_details(lines, source, progress, details, language, "###", "../../")
        # Two sources can both have a Milestones heading in a single day's report.
        section = BeautifulSoup(markdown_body("\n\n".join(lines), language), "html.parser")
        for heading in section.select("h3[id],h4[id],h5[id],h6[id]"):
            heading["id"] = f'{source}-{heading["id"]}'
        sections.append((names[source], str(section)))
    return reading_room("研究进展" if zh else "Research update", "", "", [], sections, language,
                        f"D1 / {day}", day)


def target(day):
    return Path("meetings.html") if day == "meetings" else Path("studies", day, "index.html")


def pdf_name(path, language):
    slug = "-".join(path.parent.parts[1:]) if path.name == "index.html" else path.stem
    return Path("pdf", slug + (".zh-CN" if language == CHINESE else "") + ".pdf")


def toolbar(site, dates, selected, output, origin, language, study_nav=""):
    zh = language == CHINESE
    title = escape(site["title"][language])
    repo = escape(site["repository_url"])
    menu = []
    for code in LANGUAGES:
        current = ' aria-current="page"' if language == code else ""
        href = relative(localized(origin, code), output)
        menu.append(f'<a hreflang="{code}" href="{href}"{current}>{LANGUAGE_NAMES[code]}</a>')
    tabs = []
    # Point old homepage bookmarks to the original recording in its dated report.
    footage = site.get("recording_dates", {}).get(SIMULATION_PROJECT)
    homepage = output == Path(localized("index.html", language))
    for key, notes in dates.items():
        href = relative(localized(target(key), language), output)
        tab = ("会议" if zh else "Meetings") if key == "meetings" else key
        current = ' aria-current="page"' if key == selected else ""
        bookmark = ' data-footage' if homepage and key == footage else ""
        entries = "".join(f'<span>{escape(text)}</span>' for text in dict.fromkeys(t for _, t in notes))
        tabs.append(f'<a href="{href}" aria-describedby="log-{key}"{current}{bookmark}>{tab}</a>'
                    f'<span class="sr-only" id="log-{key}">{entries}</span>')
    pdf = relative(pdf_name(origin, language), output)
    download = "下载本报告的 PDF" if zh else "Download this report as PDF"
    return f"""<div class="mast">
<div class="mast-row">
<div class="identity"><a class="site-title" href="{relative(localized('index.html', language), output)}">{title}</a>
<a class="repository" href="{repo}">GitHub <span aria-hidden="true">↗</span></a></div>
<div class="mast-actions">
<a class="pdf" href="{pdf}" download aria-label="{download}" title="{download}"><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 2v11m-4-4 4 4 4-4M3 13v4h14v-4"/></svg>PDF</a>
<details id="report-language"><summary aria-label="{'选择语言' if zh else 'Choose language'}">
<span class="wide-label">{LANGUAGE_NAMES[language]}</span><span class="short-label">{'中文' if zh else 'EN'}</span>
</summary><div class="language-options">{"".join(menu)}</div></details>
</div></div>
<nav class="dates" aria-label="{'按日期选择报告' if zh else 'Reports by date'}">{"".join(tabs)}</nav>
{study_nav}
<div class="log-popover" aria-hidden="true" hidden><b>{"研究日志" if zh else "Research log"}</b><div></div></div>
</div>"""


def compose(article, site, dates, selected, source, origin, output, language):
    title = site["title"][language]
    zh = language == CHINESE
    build = escape(os.environ.get("GITHUB_RUN_ID", "local"))
    prefix = relative("ui", output)
    background = relative("assets/report-background.webp", output)
    styles = article.styles or f'<link rel="stylesheet" href="{prefix}/article.css">'
    script = article.script
    if article.feature:
        styles += f'<link rel="stylesheet" href="{prefix}/{article.feature}.css">'
        script += f'<script src="{prefix}/{article.feature}.js"></script>'
    alternate = "".join(f'<link rel="alternate" hreflang="{lang}" href="{relative(localized(origin, lang), output)}">'
                        for lang in LANGUAGES)
    body = rebase(article.body, source, output, language)
    study_nav = rebase(article.study_nav, source, output, language)
    bar = toolbar(site, dates, selected, output, origin, language, study_nav)
    return f"""<!doctype html>
<html lang="{language}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="report-build" content="{build}">
<title>{escape(title)} · {escape(article.title)}</title>{alternate}
{LEGACY_REDIRECT if language == ENGLISH else ""}
{styles}<link rel="stylesheet" href="{prefix}/report.css">
</head><body>
<a id="skip" href="#main">{"跳到正文" if zh else "Skip to article"}</a>
<div class="report-backdrop" aria-hidden="true"><img src="{background}" alt=""></div>
<div class="glass">{bar}
<div class="report-card">{body}</div></div>
<script src="{prefix}/report.js"></script>
{script}
<script src="{prefix}/motion.js"></script>
</body></html>
"""


def copy_public_files(root, output, site):
    ui = output / "ui"
    shutil.copytree(root / "scripts/site", ui, dirs_exist_ok=True)
    (ui / "motion.js").write_text(TEXT_MOTION.removeprefix("<script>").removesuffix("</script>"), encoding="utf-8")
    assets = output / "assets"
    style_site_images(root / "assets", assets)
    shutil.copy2(root / "assets/report-background.webp", assets)
    (assets / "videos").mkdir(exist_ok=True)
    for group in site.get("recordings", {}).values():
        for clip in group:
            video = Path(clip["file"])
            for name in (video, video.with_suffix(".webp")):
                shutil.copy2(root / "assets/videos" / name, assets / "videos" / name)
    for day, config in site["studies"].items():
        source = root / "studies" / day
        if config.get("interactive"):
            # Use the supplied study typography, tables and reading grid throughout the archive.
            sample = (source / "standup/index.html").read_text(encoding="utf-8")
            css = sample.split("<style>", 1)[1].split("</style>", 1)[0]
            (ui / "article.css").write_text(css, encoding="utf-8")
        for item in source.rglob("*"):
            if item.is_symlink():
                raise ValueError(f"Expected a local copy of {item}")
            if (item.suffix in {".csv", ".jpg", ".json", ".md", ".mp4", ".py", ".sh", ".webm"}
                    or item.relative_to(source).as_posix() in config.get("downloads", [])):
                destination = output / item.relative_to(root)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, destination)


def old_addresses(output, dates, language, meetings):
    """Retain shared links from the former project pages without repeating the articles."""
    mapping = {"README.html": (Path("index.html"), "")}
    for index, source in enumerate(meetings, 1):
        mapping[f"projects/{source}/README.html"] = (target("meetings"), f"#part-{index}")
    for day, items in dates.items():
        for source, _ in items:
            mapping.setdefault(f"projects/{source}/README.html", (target(day), ""))
    for alias, (new, section) in mapping.items():
        path = Path(localized(alias, language))
        link = relative(localized(new, language), path) + section
        (output / path).parent.mkdir(parents=True, exist_ok=True)
        (output / path).write_text(
            f'<!doctype html><html lang="{language}"><meta charset="utf-8">'
            f'<meta http-equiv="refresh" content="0; url={link}">'
            f'<title>Agibot-D1</title><a href="{link}">Agibot-D1</a></html>\n', encoding="utf-8")


def build_site(root, output):
    from report_pdf import export_pdf

    site, projects, reports, _ = load_projects(root)
    copy_public_files(root, output, site)
    count = 0
    for language, (names, records) in projects.items():
        dates = calendar(site, names, records, reports, language)
        for day, notes in dates.items():
            config = site["studies"].get(day)
            home = target(day)
            pages = [home]
            if config and config.get("interactive"):
                pages.extend(sorted(path.relative_to(root) for path in (root / home.parent).glob("*/**/index.html")))
            for origin in pages:
                source = origin
                if day == "meetings":
                    article = meeting_report(site, names, reports, language)
                elif not config:
                    # Curated paragraphs in report.json use the project README as their base.
                    source = Path("projects", notes[0][0], "README.md")
                    article = dispatched_report(day, notes, names, records, reports, language)
                elif config.get("interactive"):
                    article = extract_study(root / origin, language)
                else:
                    article = dated_report(root, day, config, site, language)
                    source = origin.with_name("report.md")

                path = Path(localized(origin, language))
                page = compose(article, site, dates, day, source, origin, path, language)
                (output / path).parent.mkdir(parents=True, exist_ok=True)
                (output / path).write_text(page, encoding="utf-8")
                pdf = output / pdf_name(origin, language)
                export_pdf(pdf, page, output / path, language, site, day, article.title, root)
                count += 1
                if day == next(iter(dates)) and origin == home:
                    alias = Path(localized("index.html", language))
                    (output / alias).write_text(
                        compose(article, site, dates, day, source, origin, alias, language), encoding="utf-8")
        old_addresses(output, dates, language, site.get("meetings", []))
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=ROOT / "readme-preview")
    args = parser.parse_args()
    output = args.output.resolve()
    if output == ROOT or output in ROOT.parents or (ROOT in output.parents and output != ROOT / "readme-preview"):
        parser.error("Build into readme-preview or a separate output directory.")
    output.mkdir(parents=True, exist_ok=True)
    count = build_site(ROOT, output)
    print(f"Built {count} reports and matching PDFs in {output}")


if __name__ == "__main__":
    main()
