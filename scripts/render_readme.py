"""Render a standalone GitHub-flavored HTML preview of the demo README."""

import argparse
from html import escape
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from markdown_it import MarkdownIt

from report_language import CHINESE, ENGLISH, split_markdown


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
  [hidden] {{ display: none; }}
  .language-picker {{ display: flex; justify-content: end; align-items: center; gap: .6rem; margin-bottom: 1rem; }}
  .language-picker select {{ font: inherit; color: inherit; background: Canvas; border: 1px solid var(--rule);
    border-radius: .5rem; min-width: 8rem; padding: .25rem .55rem; cursor: pointer; }}
  .language-picker select:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 2px; }}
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


LANGUAGE_PICKER = """<div class="language-picker">
  <label for="report-language" id="language-label">Language</label>
  <select id="report-language" aria-controls="report-en report-zh-CN">
    <option value="en" lang="en" selected>English</option>
    <option value="zh-CN" lang="zh-CN">简体中文</option>
  </select>
</div>"""

LANGUAGE_SCRIPT = """<script>
const picker = document.getElementById('report-language');
const languageLabel = document.getElementById('language-label');
const english = document.getElementById('report-en');
const chinese = document.getElementById('report-zh-CN');

function showLanguage(language) {
  const showChinese = language === 'zh-CN';
  english.hidden = showChinese;
  chinese.hidden = !showChinese;
  document.documentElement.lang = language;
  document.title = (showChinese ? chinese : english).dataset.title;
  languageLabel.textContent = showChinese ? '语言' : 'Language';
}

const currentUrl = new URL(window.location.href);
picker.value = currentUrl.searchParams.get('lang') === 'zh-CN' ? 'zh-CN' : 'en';
showLanguage(picker.value);
picker.addEventListener('change', () => {
  showLanguage(picker.value);
  if (window.location.protocol === 'file:') return;
  const url = new URL(window.location.href);
  if (picker.value === 'zh-CN') url.searchParams.set('lang', 'zh-CN');
  else url.searchParams.delete('lang');
  window.history.replaceState(null, '', url);
});
</script>"""


def render_article(source, html_links, language):
    markdown = MarkdownIt("js-default")
    tokens = markdown.parse(source)
    heading = next(
        (inline for token, inline in zip(tokens, tokens[1:]) if token.type == "heading_open" and token.tag == "h1"),
        None,
    )
    default_title = "机器人研究里程碑" if language == CHINESE else "Robot Research Milestone"
    title = heading.content if heading else default_title

    if html_links:
        for token in tokens:
            for child in token.children or []:
                if child.type != "link_open":
                    continue
                url = urlsplit(child.attrGet("href"))
                if not url.scheme and not url.netloc and url.path.endswith(".md"):
                    query = url.query
                    if language == CHINESE:
                        params = [(key, value) for key, value in parse_qsl(query, keep_blank_values=True) if key != "lang"]
                        query = urlencode([*params, ("lang", language)])
                    child.attrSet("href", urlunsplit(url._replace(path=url.path[:-3] + ".html", query=query)))

    body = markdown.renderer.render(tokens, markdown.options, {})
    return escape(title), body


def render(source, html_links=False):
    english, chinese = split_markdown(source)
    title, body = render_article(english, html_links, ENGLISH)
    if not chinese:
        return HTML.format(title=title, body=body, picker="", script="")

    chinese_title, chinese_body = render_article(chinese, html_links, CHINESE)
    articles = (
        f'<article id="report-en" lang="en" data-title="{title}">\n{body}</article>\n'
        f'<article id="report-zh-CN" lang="zh-CN" data-title="{chinese_title}" hidden>\n{chinese_body}</article>'
    )
    return HTML.format(title=title, body=articles, picker=LANGUAGE_PICKER, script=LANGUAGE_SCRIPT)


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
