"""Build the public overview, project reports, and combined Pages report."""

import argparse
from functools import partial
import json
from pathlib import Path
import re

from demo_progress import (
    EVENT_TYPE,
    STATUSES,
    read_json,
    validate_payload,
    validate_progress,
    validate_source_id,
    validate_text,
)
from milestone_figure import milestone_figure
from report_language import CHINESE, ENGLISH, LANGUAGES, bilingual_markdown, label, milestone_asset
from responsibility_figure import responsibility_asset, responsibility_figure
from simulation_figure import simulation_asset, simulation_figure


ROOT = Path(__file__).resolve().parents[1]
WALKING_PROJECT = "agibot-d1"
SIMULATION_PROJECT = "agibot-d1-sim"
RESPONSIBILITY_PROJECT = "responsibility-division"
MILESTONE_ALT = "Schematic of the example walking route and the current milestone counts"


def markdown_text(value):
    escaped = re.sub(r"([\\`*_{}\[\]()<>#+!|~&])", r"\\\1", value.strip())
    if escaped.startswith("-"):
        return "\\" + escaped
    return re.sub(r"^(\d{1,9})\.(?= )", r"\1\\.", escaped)


def public_link(link):
    return f"[{markdown_text(link['label'])}](<{link['url']}>)"


def project_dir(source_id):
    return Path("projects") / source_id


def append_research_log(lines, updates, language, limit=None):
    entries = dict.fromkeys((update["date"], update["text"]) for update in updates)
    if entries:
        lines.extend(["", f"## {label(language, 'Research log')}"])
    for day, text in sorted(entries, key=lambda entry: entry[0], reverse=True)[:limit]:
        lines.extend(["", f"**{day}** · {markdown_text(text)}"])


def project_updates(progress, report, language):
    updates = progress["updates"] if progress else []
    notes = [{"date": note["date"], "text": note[language]} for note in report.get("research_log", [])]
    return [*updates, *notes]


def append_report_figure(lines, figure, language, asset_prefix):
    lines.extend(["", f"![{markdown_text(figure[language])}]({asset_prefix}{figure['asset']})"])


def append_figure(lines, source_id, report, language, asset_prefix=""):
    if report.get("figures"):
        append_report_figure(lines, report["figures"][0], language, asset_prefix)
        return
    if source_id == WALKING_PROJECT:
        alt = MILESTONE_ALT
        asset = milestone_asset(language)
    elif source_id == SIMULATION_PROJECT:
        alt = "Simulated stair geometry, payload, and training speed range"
        asset = simulation_asset(language)
    elif source_id == RESPONSIBILITY_PROJECT:
        alt = "Research workstreams and team responsibilities"
        asset = responsibility_asset(language)
    else:
        return
    lines.extend(["", f"![{label(language, alt)}]({asset_prefix}{asset})"])


def append_project_details(lines, source_id, progress, report, language, heading, asset_prefix=""):
    translate = partial(label, language)
    if "abstract" in report:
        if heading == "##":
            lines.extend(["", f"## {translate('Meeting abstract')}"])
        lines.extend(["", report["abstract"][language]])
        for figure in report.get("figures", [])[1:]:
            append_report_figure(lines, figure, language, asset_prefix)
        return
    for title, paragraphs in report.get(language, {}).items():
        lines.extend(["", f"{heading} {markdown_text(title)}"])
        for paragraph in paragraphs:
            lines.extend(["", paragraph])
    if progress is None:
        lines.extend(["", translate("Awaiting the first public progress update.")])
        return

    progress_heading = "Evidence" if source_id == WALKING_PROJECT else "Progress"
    lines.extend([
        "",
        f"{heading} {translate(progress_heading)}",
        "",
        markdown_text(progress["summary"]),
        "",
        f"**{translate('Current status.')}** {translate(STATUSES[progress['status']])}",
    ])
    if progress["milestones"]:
        lines.extend([
            "",
            f"{heading} {translate('Milestones')}",
            "",
            f"| {translate('Milestone')} | {translate('Status')} |",
            "| --- | --- |",
        ])
        for milestone in progress["milestones"]:
            lines.append(f"| {markdown_text(milestone['title'])} | {translate(STATUSES[milestone['status']])} |")
    if progress["links"]:
        lines.extend(["", f"{heading} {translate('Supporting material')}", ""])
        for link in progress["links"]:
            lines.append(f"- {public_link(link)}")


def project_page(source_id, name, progress, report, language):
    lines = [f"# {markdown_text(name)}"]
    append_figure(lines, source_id, report, language, "../../")
    lines.extend(["", f"[{label(language, '← Research overview')}](../../README.md)"])
    append_project_details(lines, source_id, progress, report, language, "##", "../../")
    append_research_log(lines, project_updates(progress, report, language), language)
    return "\n".join(lines)


def overview(site, sources, records, reports, language, full=False):
    if full:
        link_text = label(language, "View repository on GitHub ↗")
        link_url = site["repository_url"]
    else:
        link_text = label(language, "Read the full report on GitHub Pages ↗")
        link_url = site["pages_url"]
        if language == CHINESE:
            link_url = link_url.rstrip("/") + "/index.zh-CN.html"
    lines = [f"# {markdown_text(site['title'][language])}", "", f"[{link_text}]({link_url})"]
    if not full:
        tip = (
            "电脑、平板和手机均可阅读。手机上左右滑动日期栏，点选要看的报告。查看交互图表或并排对照录像时，建议使用大屏。"
            if language == CHINESE else
            "Read on a desktop, tablet or phone. On mobile, swipe the date bar and tap a report. "
            "A larger screen helps with interactive plots and side-by-side videos."
        )
        return "\n".join([*lines, "", f"> {tip}"])

    updates = []
    for source_id, name in sorted(sources.items()):
        progress = records.get(source_id)
        report = reports.get(source_id, {})
        lines.extend(["", f"## {markdown_text(name)}"])
        append_figure(lines, source_id, report, language)
        append_project_details(lines, source_id, progress, report, language, "###")
        recordings = site.get("recordings", {}).get(source_id, [])
        if recordings:
            lines.extend(["", f"### {label(language, 'Simulation footage')}", "", "```recordings"])
            lines.extend(f"{clip['file']}\t{clip[language]}" for clip in recordings)
            lines.append("```")
        updates.extend(project_updates(progress, report, language))
    append_research_log(lines, updates, language)
    return "\n".join(lines)


def translated_record(record, phrases):
    return {
        **record,
        "summary": phrases.get(record["summary"], record["summary"]),
        "milestones": [{**item, "title": phrases.get(item["title"], item["title"])} for item in record["milestones"]],
        "updates": [{**item, "text": phrases.get(item["text"], item["text"])} for item in record["updates"]],
        "links": [{**item, "label": phrases.get(item["label"], item["label"])} for item in record["links"]],
    }


def load_projects(root, payload=None):
    sources = read_json(root / "config/sources.json")
    if not isinstance(sources, dict) or not sources:
        raise ValueError("The source registry must map source IDs to public project names.")

    files = {}
    records = {}
    reports = {}
    for source_id, name in sources.items():
        validate_source_id(source_id)
        validate_text(name, "Project name", 120)
        directory = root / project_dir(source_id)
        path = directory / "progress.json"
        if path.exists():
            records[source_id] = read_json(path)
            validate_progress(records[source_id])
        report = directory / "report.json"
        if report.is_file():
            details = read_json(report)
            if "abstract" in details:
                details["abstract"] = {
                    language: (directory / details["abstract"][language]).read_text(encoding="utf-8").rstrip("\n")
                    for language in LANGUAGES
                }
            reports[source_id] = details

    if payload is not None:
        validate_payload(payload)
        source_id, progress = payload["source_id"], payload["progress"]
        if source_id not in sources:
            raise ValueError("The dispatch source ID is missing from config/sources.json.")

        previous = records.get(source_id)
        if previous is None or progress["revision"] > previous["revision"]:
            records[source_id] = progress
            files[project_dir(source_id) / "progress.json"] = json.dumps(
                progress, ensure_ascii=False, indent=2, sort_keys=True
            ) + "\n"
        elif progress["revision"] == previous["revision"] and progress != previous:
            raise ValueError("The revision already exists with different content. Increase the revision.")

    site = read_json(root / "config/site.json")
    for source_id, exclusions in site.get("research_log_exclusions", {}).items():
        if source_id in records:
            progress = records[source_id]
            records[source_id] = {
                **progress,
                "updates": [update for update in progress["updates"] if update not in exclusions],
            }
    translation_path = root / "config/zh-CN.json"
    translations = read_json(translation_path) if translation_path.is_file() else {}
    chinese_sources = {source_id: translations.get(source_id, {}).get("name", name) for source_id, name in sources.items()}
    chinese_records = {
        source_id: translated_record(record, translations.get(source_id, {}).get("text", {}))
        for source_id, record in records.items()
    }
    projects = {
        ENGLISH: (sources, records),
        CHINESE: (chinese_sources, chinese_records),
    }
    return site, projects, reports, files


def build(root, output, payload=None):
    site, projects, reports, files = load_projects(root, payload)
    sources, records = projects[ENGLISH]
    localized = {}
    combined = []
    for language, (names, progress) in projects.items():
        if WALKING_PROJECT in sources:
            milestones = records.get(WALKING_PROJECT, {}).get("milestones", [])
            files[Path(milestone_asset(language))] = milestone_figure(milestones, language)
        if SIMULATION_PROJECT in sources:
            files[Path(simulation_asset(language))] = simulation_figure(language)
        if RESPONSIBILITY_PROJECT in sources:
            files[Path(responsibility_asset(language))] = responsibility_figure(language)
        combined.append(overview(site, names, progress, reports, language, full=True))
        pages = {Path("README.md"): overview(site, names, progress, reports, language)}
        for source_id, name in names.items():
            pages[project_dir(source_id) / "README.md"] = project_page(
                source_id, name, progress.get(source_id), reports.get(source_id, {}), language
            )
        for path, page in pages.items():
            localized.setdefault(path, []).append(page)
    files.update({path: bilingual_markdown(*versions) for path, versions in localized.items()})

    for relative, content in files.items():
        path = output / relative
        if path.exists() and path.read_text(encoding="utf-8") == content:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    return bilingual_markdown(*combined)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    incoming = parser.add_mutually_exclusive_group()
    incoming.add_argument("--event", type=Path, help="GitHub repository_dispatch event file")
    incoming.add_argument("--payload", type=Path, help="Local dispatch request for a dry run")
    parser.add_argument("--output", type=Path, default=ROOT)
    parser.add_argument("--site-markdown", type=Path, help="Write the combined bilingual report for GitHub Pages")
    args = parser.parse_args()
    if args.payload and args.output.resolve() == ROOT:
        parser.error("--payload requires a separate --output directory for preview.")

    try:
        payload = None
        if args.event or args.payload:
            request = read_json(args.event or args.payload)
            event_key = "action" if args.event else "event_type"
            if (not isinstance(request, dict) or request.get(event_key) != EVENT_TYPE
                    or "client_payload" not in request):
                raise ValueError(f"Expected a {EVENT_TYPE} dispatch.")
            payload = request["client_payload"]
            validate_payload(payload)
        site_markdown = build(ROOT, args.output, payload)
        if args.site_markdown:
            args.site_markdown.write_text(site_markdown, encoding="utf-8", newline="\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
