"""Render English and Simplified Chinese HTML pages from a bilingual report."""

import argparse
from html import escape
import os
from pathlib import Path
import re
from urllib.parse import urlsplit, urlunsplit

from markdown_it import MarkdownIt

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
  :root {{ color-scheme: light dark; --accent: #075c58; --rule: #314f5238; --text: #14292c;
    --surface: #eef5f0; --glass: rgb(238 247 240 / 79%); --edge: rgb(255 255 255 / 68%);
    --backdrop-travel: 56px; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --accent: #91e5d6; --rule: #cae6dc38; --text: #edf6ef;
      --surface: #152729; --glass: rgb(13 26 28 / 79%); --edge: rgb(215 243 232 / 24%); }}
  }}
  @media (prefers-reduced-motion: reduce) {{
    :root {{ --backdrop-travel: 0px; }}
  }}
  body {{ font: 16px/1.65 system-ui, sans-serif; color: var(--text); background: #0c1b19;
    display: grid; grid-template-columns: minmax(0, 1fr); min-height: 100vh; margin: 0; }}
  .report-backdrop {{ grid-area: 1 / 1; align-self: start; position: sticky;
    top: calc(-1 * var(--backdrop-travel)); height: calc(100vh + var(--backdrop-travel));
    height: calc(100dvh + var(--backdrop-travel)); overflow: hidden; pointer-events: none; }}
  .report-backdrop img {{ width: 100%; height: 100%; max-width: none; margin: 0;
    object-fit: cover; object-position: 25% 55%; }}
  @media (max-aspect-ratio: 4/3) {{
    .report-backdrop img {{ object-position: 86% 55%; }}
  }}
  .report-backdrop::after {{ content: ""; position: absolute; inset: 0;
    background: linear-gradient(165deg, #0c1b1930, #0c1b1950); }}
  .report-card {{ grid-area: 1 / 1; align-self: start; position: relative; z-index: 1; box-sizing: border-box;
    width: min(58rem, calc(100% - clamp(1rem, 8vw, 6rem))); min-width: 0;
    margin: clamp(1rem, 5vw, 3.25rem) auto; padding: clamp(1.2rem, 5vw, 3.75rem);
    border: 1px solid var(--edge); border-radius: clamp(1rem, 3vw, 2rem);
    background: var(--surface); box-shadow: 0 1.3rem 4rem #020e1060, inset 0 1px #ffffff38; }}
  @supports ((backdrop-filter: blur(1px)) or (-webkit-backdrop-filter: blur(1px))) {{
    .report-backdrop + .report-card {{ background: var(--glass);
      -webkit-backdrop-filter: blur(18px) saturate(140%); backdrop-filter: blur(18px) saturate(140%); }}
  }}
  .report-card.report-intro {{
    -webkit-mask-image: linear-gradient(to bottom, #000 var(--intro-clear), transparent var(--intro-hidden));
    mask-image: linear-gradient(to bottom, #000 var(--intro-clear), transparent var(--intro-hidden)); }}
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
  .report-card p:has(> img) {{ max-width: none; margin: 1.75rem 0; }}
  .report-card p > img {{ width: 100%; margin: 0; border-radius: clamp(.65rem, 1.5vw, 1rem);
    --picture-feather: clamp(1rem, 3.6vw, 2.25rem);
    --picture-feather-y: min(var(--picture-feather), 12%);
    --picture-mask: linear-gradient(to right, transparent, #000 var(--picture-feather),
      #000 calc(100% - var(--picture-feather)), transparent),
      linear-gradient(to bottom, transparent, #000 var(--picture-feather-y),
      #000 calc(100% - var(--picture-feather-y)), transparent);
    -webkit-mask-image: var(--picture-mask); -webkit-mask-composite: source-in;
    mask-image: var(--picture-mask); mask-composite: intersect; }}
  img {{ display: block; max-width: 100%; height: auto; margin: 1.75rem 0; }}
  table {{ border-collapse: collapse; width: 100%; }}
  th, td {{ text-align: left; padding: .5rem .75rem; border: 1px solid var(--rule); overflow-wrap: anywhere; }}
  .recordings {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: clamp(.5rem, 2vw, 1rem); margin: 1rem 0 1.5rem; }}
  .recordings figure {{ min-width: 0; margin: 0; }}
  .recordings figure:only-child {{ grid-column: 1 / -1; }}
  .recordings video {{ display: block; width: 100%; height: auto; aspect-ratio: 16 / 9;
    border-radius: .55rem; background: #0c1b19; }}
  .recordings figcaption {{ margin: .4rem 0 0; font-size: .9rem; }}
  @media screen and (prefers-reduced-motion: no-preference) {{
    .report-picture {{ transform-origin: center; }}
    .report-card p:has(> img) {{ transition: transform 350ms cubic-bezier(.2, .75, .25, 1); }}
  }}
  @media screen and (hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference) {{
    .report-card p:has(> img):hover {{ transform: translateY(-2px); }}
  }}
  @media print {{
    .report-card.report-intro {{ -webkit-mask-image: none; mask-image: none; }}
    .report-card p > img {{ -webkit-mask-image: none; mask-image: none; }}
  }}
</style>
</head>
<body>
{backdrop}
<main class="report-card">
{picker}
{body}
</main>
{script}
{text_motion}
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


TEXT_MOTION = """<script>
(() => {
  const card = document.querySelector(".report-card");
  const motion = window.matchMedia("(prefers-reduced-motion: no-preference)");
  const desktop = window.matchMedia("(min-width: 64rem)");
  if (!card || !("IntersectionObserver" in window) || !("animate" in Element.prototype)) return;

  const running = new Map();
  const items = new Map();
  // A fast scroll can land a paragraph in the middle of the screen in one frame.
  // Keep the desktop animation in the bottom edge so that paragraph is already legible.
  const desktopEdge = () => window.innerHeight - Math.min(136, Math.round(window.innerHeight * .14));
  const introStart = desktop.matches ? desktopEdge() : window.innerHeight * .62;
  const introEnd = window.innerHeight * (desktop.matches ? .98 : .9);
  let introActive = motion.matches && window.scrollY === 0 && !window.location.hash;
  if (introActive) {
    const top = card.getBoundingClientRect().top;
    card.style.setProperty("--intro-clear", `${Math.max(0, introStart - top)}px`);
    card.style.setProperty("--intro-hidden", `${Math.max(0, introEnd - top)}px`);
    card.classList.add("report-intro");
  }
  let section = {picture: null};
  card.querySelectorAll("h1, h2, h3, h4, h5, h6, p, li, th, td, figcaption, img").forEach(element => {
    if (element.closest(".report-toolbar") || element.querySelector("img, video, svg, p, ul, ol")) return;
    if (element.tagName === "H2") section = {picture: null};
    const picture = element.tagName === "IMG";
    if (picture) {
      element.classList.add("report-picture");
      section.picture = element;
    }
    const bounds = element.getBoundingClientRect();
    items.set(element, {
      picture, section,
      revealed: bounds.bottom > 0 && bounds.top < window.innerHeight &&
        (!introActive || bounds.top < introStart),
    });
  });

  function stop(element) {
    running.get(element)?.cancel();
    running.delete(element);
  }

  // Reveal once, then stop observing before transforms can change intersection.
  // After the opening gesture, the underlying document is always fully visible.
  function reveal(target, boundingClientRect, animate = true) {
    const item = items.get(target);
    if (item.revealed) return;
    item.revealed = true;
    observer.unobserve(target);
    if (!animate || !motion.matches || target.matches(":focus-within, :target")) return;

    const largeScreen = desktop.matches;
    if (largeScreen && boundingClientRect.top < desktopEdge()) return;
    const distance = largeScreen ? 14 : 24;
    const picture = item.picture;
    const offset = boundingClientRect.top < 0 ? -distance / 2 : distance;
    const delay = !picture && running.has(item.section.picture) ? (largeScreen ? 35 : 180) : 0;
    const animation = target.animate([
      {opacity: largeScreen ? .6 : .06,
        transform: `translateY(${offset}px) scale(${picture ? (largeScreen ? .99 : .96) : 1})`,
        filter: `blur(${largeScreen ? 0 : 3}px)`},
      {offset: largeScreen ? .9 : .7, opacity: 1,
        transform: "translateY(0) scale(1)", filter: "blur(0)"},
      {opacity: 1, transform: "translateY(0) scale(1)", filter: "blur(0)"},
    ], {
      duration: largeScreen ? (picture ? 460 : 360) : (picture ? 1000 : 750),
      delay, easing: "cubic-bezier(.2, .75, .25, 1)",
      fill: "backwards",
    });
    running.set(target, animation);
    animation.finished.then(() => {
      if (running.get(target) === animation) running.delete(target);
    }, () => {});
  }
  const observer = new IntersectionObserver(entries => {
    if (introActive) return;
    entries.forEach(({target, isIntersecting, boundingClientRect}) => {
      if (isIntersecting) reveal(target, boundingClientRect);
    });
  }, {threshold: 0});
  items.forEach((item, element) => {
    if (!item.revealed) observer.observe(element);
  });

  function releaseIntro(animate = true) {
    if (!introActive) return;
    introActive = false;
    card.classList.remove("report-intro");
    ["wheel", "touchmove", "scroll"].forEach(name => window.removeEventListener(name, firstScroll));
    window.removeEventListener("resize", skipIntro);
    items.forEach((item, element) => {
      const bounds = element.getBoundingClientRect();
      if (!item.revealed && bounds.bottom > 0 && bounds.top < window.innerHeight) {
        reveal(element, bounds, animate);
      }
    });
  }
  function firstScroll() { releaseIntro(); }
  function skipIntro() { releaseIntro(false); }
  if (introActive) {
    ["wheel", "touchmove", "scroll"].forEach(name =>
      window.addEventListener(name, firstScroll, {passive: true}));
    window.addEventListener("resize", skipIntro, {passive: true});
  }

  // Keyboard focus and section links take priority over a reveal in progress.
  card.addEventListener("focusin", event => {
    releaseIntro(false);
    running.forEach((animation, element) => {
      if (element.contains(event.target)) stop(element);
    });
  });
  function revealTarget() {
    releaseIntro(false);
    let target;
    try { target = document.getElementById(decodeURIComponent(window.location.hash.slice(1))); }
    catch { return; }
    running.forEach((animation, element) => {
      if (target && (element.contains(target) || target.contains(element))) stop(element);
    });
  }
  window.addEventListener("hashchange", revealTarget);
  motion.addEventListener?.("change", () => {
    if (!motion.matches) {
      releaseIntro(false);
      running.forEach((animation, element) => stop(element));
    }
  });
})();
</script>"""


def html_suffix(language):
    return ".zh-CN.html" if language == CHINESE else ".html"


def format_section_headings(tokens):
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
        inline.children = [child for child in children if child.type not in {"link_open", "link_close"}]


def render_recordings(renderer, tokens, index, options, env):
    token = tokens[index]
    if token.info != "recordings":
        return renderer.fence(tokens, index, options, env)

    figures = ['<div class="recordings">']
    for line in token.content.splitlines():
        filename, _, caption = line.partition("\t")
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*\.mp4", filename) or not caption.strip():
            raise ValueError("A recording needs an MP4 filename and a caption separated by a tab.")
        video = f"assets/videos/{filename}"
        poster = f"assets/videos/{filename[:-4]}.webp"
        caption = escape(caption)
        figures.extend([
            "  <figure>",
            f'    <video controls playsinline preload="metadata" poster="{poster}" aria-label="{caption}">',
            f'      <source src="{video}" type="video/mp4">',
            f'      <a href="{video}">{caption} (MP4)</a>',
            "    </video>",
            f"    <figcaption>{caption}</figcaption>",
            "  </figure>",
        ])
    figures.append("</div>\n")
    return "\n".join(figures)


def render_article(source, html_links, language):
    markdown = MarkdownIt("js-default")
    markdown.add_render_rule("fence", render_recordings)
    tokens = markdown.parse(source)
    heading = next(
        (inline for token, inline in zip(tokens, tokens[1:]) if token.type == "heading_open" and token.tag == "h1"),
        None,
    )
    default_title = "机器人研究里程碑" if language == CHINESE else "Robot Research Milestone"
    title = heading.content if heading else default_title
    format_section_headings(tokens)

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


def render_pages(source, output, html_links=False, background=None):
    english, chinese = split_markdown(source)
    versions = {ENGLISH: (english, output)}
    if chinese:
        versions[CHINESE] = (chinese, output.with_suffix(html_suffix(CHINESE)))

    backdrop = ""
    if background:
        asset = Path(os.path.relpath(background, output.parent)).as_posix()
        backdrop = f'<div class="report-backdrop" aria-hidden="true"><img src="{escape(asset)}" alt=""></div>'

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
            backdrop=backdrop, text_motion=TEXT_MOTION,
        )
    return outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("readme", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--html-links", action="store_true", help="Link to HTML copies of local Markdown pages")
    parser.add_argument("--background", type=Path, help="Background image in the published site")
    args = parser.parse_args()
    if args.background and not args.background.is_file():
        parser.error(f"background image is missing: {args.background}")

    pages = render_pages(args.readme.read_text(encoding="utf-8"), args.output, args.html_links, args.background)
    for path, page in pages.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(page, encoding="utf-8")


if __name__ == "__main__":
    main()
