"""Render a standalone GitHub-flavored HTML preview of the demo README."""

import argparse
from pathlib import Path

from markdown_it import MarkdownIt


HTML = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Agibot D1 Demo</title>
<style>
  :root {{ color-scheme: light dark; }}
  body {{ font: 16px/1.6 system-ui, sans-serif; margin: 0; }}
  main {{ box-sizing: border-box; max-width: 60rem; margin: auto; padding: 2rem 1rem; }}
  table {{ border-collapse: collapse; width: 100%; }}
  th, td {{ text-align: left; padding: .5rem .75rem; border: 1px solid GrayText; }}
</style>
<main>
{body}
</main>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("readme", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    markdown = MarkdownIt("js-default")
    rendered = markdown.render(args.readme.read_text(encoding="utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(HTML.format(body=rendered), encoding="utf-8")


if __name__ == "__main__":
    main()
