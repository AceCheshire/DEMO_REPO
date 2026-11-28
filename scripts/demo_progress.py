"""Validate the public progress file and prepare a GitHub dispatch request."""

import argparse
from datetime import date
import json
from pathlib import Path
import re
from urllib.parse import urlsplit


EVENT_TYPE = "public-progress"
STATUSES = {
    "planned": "Planned",
    "in-progress": "In progress",
    "blocked": "Blocked",
    "done": "Done",
}


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError(f"Could not read valid JSON from {path.name}.") from None


def validate_source_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value):
        raise ValueError("The source ID must contain lowercase letters, numbers, or hyphens.")
    if len(value) > 64:
        raise ValueError("The source ID must be at most 64 characters.")


def fields(value, required, name):
    if not isinstance(value, dict) or value.keys() != set(required.split()):
        raise ValueError(f"{name} must contain exactly these fields: {required}.")


def validate_text(value, name, limit):
    if (not isinstance(value, str) or not value.strip() or len(value) > limit
            or value.splitlines() != [value] or not value.isprintable()):
        raise ValueError(f"{name} must be a single line of at most {limit} printable characters.")


def validate_status(value, name):
    if not isinstance(value, str) or value not in STATUSES:
        raise ValueError(f"{name} must be one of: {', '.join(STATUSES)}.")


def validate_date(value):
    try:
        if date.fromisoformat(value).isoformat() == value:
            return
    except (TypeError, ValueError):
        pass
    raise ValueError("Update dates must be valid YYYY-MM-DD dates.")


def validate_url(value):
    validate_text(value, "Link URL", 1000)
    try:
        url = urlsplit(value)
        if (url.scheme == "https" and url.hostname and url.username is None
                and all(not char.isspace() and char not in '<>\\|"' for char in value)):
            return
    except ValueError:
        pass
    raise ValueError("Links must be public HTTPS URLs without credentials.")


def entries(progress, name, required):
    items = progress[name]
    if not isinstance(items, list) or len(items) > 20:
        raise ValueError(f"{name} must be a list of up to 20 items.")
    for item in items:
        fields(item, required, name)
    return items


def validate_progress(progress):
    fields(progress, "revision status summary milestones updates links", "Public progress")
    if type(progress["revision"]) is not int or progress["revision"] < 1:
        raise ValueError("The revision must be a positive integer.")
    validate_status(progress["status"], "Project status")
    validate_text(progress["summary"], "Summary", 500)

    for milestone in entries(progress, "milestones", "title status"):
        validate_text(milestone["title"], "Milestone title", 120)
        validate_status(milestone["status"], "Milestone status")
    for update in entries(progress, "updates", "date text"):
        validate_date(update["date"])
        validate_text(update["text"], "Update text", 500)
    for link in entries(progress, "links", "label url"):
        validate_text(link["label"], "Link label", 120)
        validate_url(link["url"])


def validate_payload(payload):
    fields(payload, "source_id progress", "Dispatch payload")
    validate_source_id(payload["source_id"])
    validate_progress(payload["progress"])
    if len(json.dumps(payload, ensure_ascii=False).encode("utf-8")) >= 64 * 1024:
        raise ValueError("The public progress payload must be smaller than 64 KiB.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_id")
    parser.add_argument("progress_file", type=Path)
    args = parser.parse_args()
    try:
        payload = {"source_id": args.source_id, "progress": read_json(args.progress_file)}
        validate_payload(payload)
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps({"event_type": EVENT_TYPE, "client_payload": payload}, ensure_ascii=False))


if __name__ == "__main__":
    main()
