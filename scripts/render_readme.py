"""Render a standalone GitHub-flavored HTML preview of the demo README."""

import argparse
from html import escape
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from markdown_it import MarkdownIt


HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{ color-scheme: light dark; --accent: #075e81; --rule: #c9d6e0; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --accent: #8ed6f0; --rule: #495a6d; }}
  }}
  body {{ font: 16px/1.65 system-ui, sans-serif; margin: 0; }}
  main {{ box-sizing: border-box; max-width: 62rem; margin: auto; padding: clamp(1.25rem, 5vw, 4rem); }}
  h1, h2, h3 {{ line-height: 1.2; }}
  h1 {{ font-size: clamp(2.2rem, 6vw, 4rem); letter-spacing: -.045em; margin: 0 0 .5rem; }}
  h2 {{ border-top: 1px solid var(--rule); font-size: 1.625rem; margin-top: 2rem; padding-top: 1.25rem; }}
  a {{ color: var(--accent); text-underline-offset: .18em; }}
  p {{ max-width: 72ch; }}
  p:has(> img) {{ max-width: none; }}
  img {{ display: block; max-width: 100%; height: auto; margin: 1.75rem 0; }}
  table {{ border-collapse: collapse; width: 100%; }}
  th, td {{ text-align: left; padding: .5rem .75rem; border: 1px solid var(--rule); }}
</style>
</head>
<body>
<main>
{body}
</main>
</body>
</html>
"""


def render(source, html_links=False):
    markdown = MarkdownIt("js-default")
    tokens = markdown.parse(source)
    heading = next(
        (inline for token, inline in zip(tokens, tokens[1:]) if token.type == "heading_open" and token.tag == "h1"),
        None,
    )
    title = heading.content if heading else "Robot Research Milestone"

    if html_links:
        for token in tokens:
            for child in token.children or []:
                if child.type != "link_open":
                    continue
                url = urlsplit(child.attrGet("href"))
                if not url.scheme and not url.netloc and url.path.endswith(".md"):
                    child.attrSet("href", urlunsplit(url._replace(path=url.path[:-3] + ".html")))

    body = markdown.renderer.render(tokens, markdown.options, {})
    return HTML.format(title=escape(title), body=body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("readme", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--html-links", action="store_true", help="Link to HTML copies of local Markdown pages")
    args = parser.parse_args()

    rendered = render(args.readme.read_text(encoding="utf-8"), args.html_links)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")


if __name__ == "__main__":
    main()
