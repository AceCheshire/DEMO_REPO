"""Render English and Simplified Chinese HTML pages from a bilingual report."""

import argparse
from html import escape
import os
from pathlib import Path
import re
from urllib.parse import quote, urlsplit, urlunsplit

from markdown_it import MarkdownIt
from markdown_it.token import Token

from report_language import CHINESE, ENGLISH, split_markdown


LANGUAGE_NAMES = {ENGLISH: "English", CHINESE: "简体中文"}

HTML = """<!doctype html>
<html lang="{language}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="report-build" content="{build_id}">
<title>{title}</title>
{alternates}
<style>
  :root {{ color-scheme: light dark; --accent: #075e81; --rule: #c9d6e0; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --accent: #8ed6f0; --rule: #495a6d; }}
  }}
  body {{ font: 16px/1.65 system-ui, sans-serif; margin: 0; }}
  main {{ box-sizing: border-box; max-width: 62rem; margin: auto; padding: clamp(1.25rem, 5vw, 4rem); }}
  .report-toolbar {{ display: flex; justify-content: end; margin: 0 0 1.3rem; }}
  .language-menu {{ position: relative; font-size: .95rem; }}
  .language-menu summary {{ display: flex; gap: .65rem; align-items: center; list-style: none;
    border: 1px solid var(--rule); border-radius: .55rem; padding: .35rem .75rem;
    color: var(--accent); background: Canvas; cursor: pointer; font-weight: 600; }}
  .language-menu summary::-webkit-details-marker {{ display: none; }}
  .language-menu summary:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; }}
  .language-options {{ position: absolute; z-index: 1; inset-inline-end: 0; min-width: 9rem; padding: .3rem;
    margin-top: .35rem; border: 1px solid var(--rule); border-radius: .55rem; background: Canvas; }}
  .language-options a {{ display: block; padding: .25rem .5rem; text-decoration: none; white-space: nowrap; }}
  .language-options a:hover, .language-options a:focus-visible {{ text-decoration: underline; }}
  .language-options a[aria-current="page"] {{ font-weight: 700; }}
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
{picker}
{body}
</main>
{script}
</body>
</html>
"""


LANGUAGE_MENU = """<nav class="report-toolbar" aria-label="{label}">
  <details id="report-language" class="language-menu">
    <summary>{label} · {current} <span aria-hidden="true">▾</span></summary>
    <div class="language-options">
      {items}
    </div>
  </details>
</nav>"""

LEGACY_REDIRECT = """<script>
if (new URLSearchParams(window.location.search).get('lang') === 'zh-CN') {
  const target = document.querySelector('link[rel="alternate"][hreflang="zh-CN"]');
  window.location.replace(target.href + window.location.hash);
}
</script>"""


def html_suffix(language):
    return ".zh-CN.html" if language == CHINESE else ".html"


def link_section_headings(tokens):
    used_ids = set()
    for opening, inline in zip(tokens, tokens[1:]):
        if opening.type != "heading_open" or opening.tag == "h1" or not inline.children:
            continue
        children = inline.children
        text = "".join(child.content for child in children if child.type in {"text", "code_inline", "image"})
        slug = "-".join(re.sub(r"[^\w\s-]", "", text.lower()).split()) or "section"
        anchor = slug
        suffix = 1
        while anchor in used_ids:
            anchor = f"{slug}-{suffix}"
            suffix += 1
        opening.attrSet("id", anchor)
        used_ids.add(anchor)

        if not any(child.type == "link_open" for child in children):
            link = Token("link_open", "a", 1)
            link.attrSet("href", f"#{quote(anchor)}")
            inline.children = [link, *children, Token("link_close", "a", -1)]


def render_article(source, html_links, language):
    markdown = MarkdownIt("js-default")
    tokens = markdown.parse(source)
    heading = next(
        (inline for token, inline in zip(tokens, tokens[1:]) if token.type == "heading_open" and token.tag == "h1"),
        None,
    )
    default_title = "机器人研究里程碑" if language == CHINESE else "Robot Research Milestone"
    title = heading.content if heading else default_title
    link_section_headings(tokens)

    if html_links:
        for token in tokens:
            for child in token.children or []:
                if child.type != "link_open":
                    continue
                url = urlsplit(child.attrGet("href"))
                if not url.scheme and not url.netloc and url.path.endswith(".md"):
                    path = url.path[:-3] + html_suffix(language)
                    child.attrSet("href", urlunsplit(url._replace(path=path)))

    body = markdown.renderer.render(tokens, markdown.options, {})
    return escape(title), body


def render_pages(source, output, html_links=False):
    english, chinese = split_markdown(source)
    versions = {ENGLISH: (english, output)}
    if chinese:
        versions[CHINESE] = (chinese, output.with_suffix(html_suffix(CHINESE)))

    outputs = {}
    for language, (text, path) in versions.items():
        title, body = render_article(text, html_links, language)
        picker = ""
        alternates = ""
        script = ""
        if chinese:
            items = []
            for code, (_, target) in versions.items():
                current = ' aria-current="page"' if code == language else ""
                items.append(f'<a href="{escape(target.name)}" lang="{code}"{current}>{LANGUAGE_NAMES[code]}</a>')
            picker = LANGUAGE_MENU.format(
                label="语言" if language == CHINESE else "Language",
                current=LANGUAGE_NAMES[language], items="\n      ".join(items),
            )
            alternates = "\n".join(
                f'<link rel="alternate" hreflang="{code}" href="{escape(target.name)}">'
                for code, (_, target) in versions.items()
            )
            if language == ENGLISH:
                script = LEGACY_REDIRECT
        outputs[path] = HTML.format(
            language=language, title=title, body=body, picker=picker, script=script,
            alternates=alternates, build_id=escape(os.environ.get("GITHUB_RUN_ID", "local")),
        )
    return outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("readme", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--html-links", action="store_true", help="Link to HTML copies of local Markdown pages")
    args = parser.parse_args()

    pages = render_pages(args.readme.read_text(encoding="utf-8"), args.output, args.html_links)
    for path, page in pages.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
