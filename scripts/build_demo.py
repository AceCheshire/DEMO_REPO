"""Build the public README and per-project pages from approved progress snapshots."""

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
from report_language import CHINESE, LANGUAGES, bilingual_markdown, label, markdown_in, milestone_asset


ROOT = Path(__file__).resolve().parents[1]
WALKING_PROJECT = "agibot-d1"
MILESTONE_ALT = "Schematic of the example walking route and the current milestone counts"


def markdown_text(value):
    escaped = re.sub(r"([\\`*_{}\[\]()<>#+!|~&])", r"\\\1", value.strip())
    if escaped.startswith("-"):
        return "\\" + escaped
    return re.sub(r"^(\d{1,9})\.(?= )", r"\1\\.", escaped)


def public_link(link):
    return f"[{markdown_text(link['label'])}](<{link['url']}>)"


def snapshot_path(source_id):
    return Path("projects") / source_id / "progress.json"


def append_research_entries(lines, updates, notes, language, limit=None):
    ordered = sorted(updates, key=lambda update: update["date"], reverse=True)
    notes = notes.copy()
    for update in ordered[:limit]:
        day = update["date"]
        lines.extend(["", f"**{day}** · {markdown_text(update['text'])}"])
        note = notes.pop(day, None)
        if note:
            lines.extend(["", markdown_in(note, language)])


def append_responsibilities(lines, report, language, asset_prefix="", project_name=None):
    if not report:
        return
    text, figure = report
    title = label(language, "Expected Responsibility Division")
    if project_name:
        title += f" · {markdown_text(project_name)}"
    lines.extend(["", f"## {title}"])
    if figure:
        alt = label(language, "Research workstreams branching and rejoining")
        lines.extend(["", f"![{alt}]({asset_prefix}{figure})"])
    lines.extend(["", markdown_in(text, language)])


def project_page(name, progress, research, notes, responsibilities, show_figure, language):
    translate = partial(label, language)
    lines = [f"# {markdown_text(name)}"]
    if show_figure:
        lines.extend(["", f"![{translate(MILESTONE_ALT)}](../../{milestone_asset(language)})"])
    lines.extend(["", f"[{translate('← Research overview')}](../../README.md)"])
    if research:
        lines.extend(["", re.sub(r"^###(?= )", "##", markdown_in(research, language), flags=re.MULTILINE)])
    if progress is None:
        lines.extend(["", translate("Awaiting the first public progress update.")])
        append_responsibilities(lines, responsibilities, language, asset_prefix="../../")
        return "\n".join(lines) + "\n"

    lines.extend([
        "",
        f"## {translate('Evidence')}",
        "",
        markdown_text(progress["summary"]),
        "",
        f"**{translate('Current status.')}** {translate(STATUSES[progress['status']])}",
    ])
    if progress["milestones"]:
        lines.extend(["", f"## {translate('Milestones')}", "", f"| {translate('Milestone')} | {translate('Status')} |", "| --- | --- |"])
        for milestone in progress["milestones"]:
            lines.append(f"| {markdown_text(milestone['title'])} | {translate(STATUSES[milestone['status']])} |")
    if progress["links"]:
        lines.extend(["", f"## {translate('Supporting material')}", ""])
        for link in progress["links"]:
            lines.append(f"- {public_link(link)}")
    append_responsibilities(lines, responsibilities, language, asset_prefix="../../")
    if progress["updates"]:
        lines.extend(["", f"## {translate('Research log')}"])
        append_research_entries(lines, progress["updates"], notes, language)
    return "\n".join(lines) + "\n"


def overview(intro, sources, records, research, log_notes, responsibilities, language):
    translate = partial(label, language)
    lines = [markdown_in(intro, language)]
    for source_id, name in sorted(sources.items()):
        project = f"[{markdown_text(name)}](projects/{source_id}/README.md)"
        lines.extend(["", f"## {project}"])
        if source_id == WALKING_PROJECT:
            lines.extend(["", f"![{translate(MILESTONE_ALT)}]({milestone_asset(language)})"])
        if source_id in research:
            lines.extend(["", markdown_in(research[source_id], language)])
        lines.extend(["", f"### {translate('Evidence')}", ""])
        progress = records.get(source_id)
        if progress is None:
            lines.append(translate("Awaiting the first public progress update."))
            continue
        status = translate(STATUSES[progress["status"]])
        status_punctuation = "。" if language == CHINESE else "."
        lines.extend([markdown_text(progress["summary"]), ""])
        milestones = progress["milestones"]
        if milestones:
            done = sum(milestone["status"] == "done" for milestone in milestones)
            counts = translate("{done} of {total} verification milestones complete.").format(done=done, total=len(milestones))
            lines.append(f"**{status}{status_punctuation}** {counts}")
        else:
            lines.append(f"**{status}{status_punctuation}**")
        next_milestone = next(
            (milestone for milestone in milestones if milestone["status"] in {"in-progress", "planned"}),
            None,
        )
        if next_milestone:
            lines.extend(["", f"**{translate('Next verification step.')}** {markdown_text(next_milestone['title'])}"])
        if progress["links"]:
            lines.extend(["", f"**{translate('Supporting material')}{status_punctuation}** {public_link(progress['links'][0])}"])

    for source_id, report in sorted(responsibilities.items()):
        name = sources[source_id] if len(responsibilities) > 1 else None
        append_responsibilities(lines, report, language, project_name=name)

    logs = [source_id for source_id in sorted(records) if records[source_id]["updates"]]
    if logs:
        lines.extend(["", f"## {translate('Research log')}"])
        for source_id in logs:
            if len(logs) > 1:
                lines.extend(["", f"### {markdown_text(sources[source_id])}"])
            append_research_entries(lines, records[source_id]["updates"], log_notes[source_id], language, limit=5)
    return "\n".join(lines) + "\n"


def translated_record(record, phrases):
    return {
        **record,
        "summary": phrases.get(record["summary"], record["summary"]),
        "milestones": [{**item, "title": phrases.get(item["title"], item["title"])} for item in record["milestones"]],
        "updates": [{**item, "text": phrases.get(item["text"], item["text"])} for item in record["updates"]],
        "links": [{**item, "label": phrases.get(item["label"], item["label"])} for item in record["links"]],
    }


def build(root, output, payload=None):
    sources = read_json(root / "config/sources.json")
    if not isinstance(sources, dict) or not sources:
        raise ValueError("The source registry must map source IDs to public project names.")

    files = {}
    records = {}
    research = {}
    responsibilities = {}
    for source_id, name in sources.items():
        validate_source_id(source_id)
        validate_text(name, "Project name", 120)
        path = root / snapshot_path(source_id)
        if path.exists():
            records[source_id] = read_json(path)
            validate_progress(records[source_id])
        notes = root / "docs/research" / f"{source_id}.md"
        if notes.is_file():
            research[source_id] = notes.read_text(encoding="utf-8").strip()
        division = root / "docs/research" / source_id / "responsibilities.md"
        if division.is_file():
            figure = Path("assets") / f"{source_id}-responsibilities.svg"
            figure_link = None
            if (root / figure).is_file():
                files[figure] = (root / figure).read_text(encoding="utf-8")
                figure_link = figure.as_posix()
            responsibilities[source_id] = (division.read_text(encoding="utf-8").strip(), figure_link)

    if payload is not None:
        validate_payload(payload)
        source_id, progress = payload["source_id"], payload["progress"]
        if source_id not in sources:
            raise ValueError("The dispatch source ID is missing from config/sources.json.")

        previous = records.get(source_id)
        if previous is None or progress["revision"] > previous["revision"]:
            records[source_id] = progress
            files[snapshot_path(source_id)] = json.dumps(
                progress, ensure_ascii=False, indent=2, sort_keys=True
            ) + "\n"
        elif progress["revision"] == previous["revision"] and progress != previous:
            raise ValueError("The revision already exists with different content. Increase the revision.")

    intro = (root / "docs/readme-intro.md").read_text(encoding="utf-8")
    log_notes = {}
    for source_id, progress in records.items():
        details = {}
        for day in {update["date"] for update in progress["updates"]}:
            note = root / "docs/research" / source_id / f"{day}.md"
            if note.is_file():
                details[day] = note.read_text(encoding="utf-8").strip()
        log_notes[source_id] = details

    translation_path = root / "config/zh-CN.json"
    translations = read_json(translation_path) if translation_path.is_file() else {}
    chinese_sources = {source_id: translations.get(source_id, {}).get("name", name) for source_id, name in sources.items()}
    chinese_records = {
        source_id: translated_record(record, translations.get(source_id, {}).get("text", {}))
        for source_id, record in records.items()
    }
    localized = {}
    for language, names, reports in zip(LANGUAGES, (sources, chinese_sources), (records, chinese_records)):
        files[Path(milestone_asset(language))] = milestone_figure(records, language)
        pages = {Path("README.md"): overview(intro, names, reports, research, log_notes, responsibilities, language)}
        for source_id, name in names.items():
            page = Path("projects") / source_id / "README.md"
            pages[page] = project_page(
                name, reports.get(source_id), research.get(source_id), log_notes.get(source_id, {}),
                responsibilities.get(source_id), show_figure=source_id == WALKING_PROJECT, language=language,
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    incoming = parser.add_mutually_exclusive_group()
    incoming.add_argument("--event", type=Path, help="GitHub repository_dispatch event file")
    incoming.add_argument("--payload", type=Path, help="Local dispatch request for a dry run")
    parser.add_argument("--output", type=Path, default=ROOT)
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
        build(ROOT, args.output, payload)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
