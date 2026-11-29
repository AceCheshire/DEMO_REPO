from pathlib import Path
import sys
import unittest
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from render_readme import render_pages
from report_language import bilingual_markdown


class RenderReadmeTests(unittest.TestCase):
    def test_language_menu_links_to_static_translations(self):
        source = bilingual_markdown(
            "# Milestone\n\n[Project](project.md)",
            "# 里程碑\n\n[项目](project.md)",
        )
        output = render_pages(source, Path("index.html"), html_links=True)
        english = output[Path("index.html")]
        chinese = output[Path("index.zh-CN.html")]

        self.assertIn('<html lang="en">', english)
        self.assertIn('<details id="report-language"', english)
        self.assertIn('href="index.zh-CN.html" lang="zh-CN"', english)
        self.assertIn('href="project.html"', english)

        self.assertIn('<html lang="zh-CN">', chinese)
        self.assertIn('<details id="report-language"', chinese)
        self.assertIn('href="index.html" lang="en"', chinese)
        self.assertIn('href="project.zh-CN.html"', chinese)

    def test_subtitle_links_preserve_existing_destinations_and_add_section_links(self):
        source = bilingual_markdown(
            "# Milestone\n\n## [Project](project.md)\n\n### Approach\n\n## Research log",
            "# 里程碑\n\n## [项目](project.md)\n\n## 研究日志",
        )
        pages = render_pages(source, Path("index.html"), html_links=True)
        english = pages[Path("index.html")]
        chinese = pages[Path("index.zh-CN.html")]

        self.assertIn('<h2 id="project"><a href="project.html">Project</a></h2>', english)
        self.assertIn('<h3 id="approach"><a href="#approach">Approach</a></h3>', english)
        self.assertIn('<h2 id="research-log"><a href="#research-log">Research log</a></h2>', english)
        self.assertIn('<h2 id="项目"><a href="project.zh-CN.html">项目</a></h2>', chinese)
        self.assertIn(f'<h2 id="研究日志"><a href="#{quote("研究日志")}">研究日志</a></h2>', chinese)

    def test_background_resolves_from_nested_pages_in_both_languages(self):
        source = bilingual_markdown("# Project", "# 项目")
        pages = render_pages(
            source, Path("preview/projects/agibot-d1/README.html"),
            background=Path("preview/assets/report-background.webp"),
        )

        for page in pages.values():
            self.assertIn('<div class="report-backdrop" aria-hidden="true">', page)
            self.assertIn('<img src="../../assets/report-background.webp" alt="">', page)
            self.assertIn('<main class="report-card">', page)

    def test_recordings_render_with_native_controls_and_localized_captions(self):
        source = bilingual_markdown(
            "# Simulation\n\n```recordings\nd1.mp4\tPayload & stairs\n```",
            "# 仿真\n\n```recordings\nd1.mp4\t负载爬楼\n```",
        )
        pages = render_pages(source, Path("index.html"))
        for filename, caption in (("index.html", "Payload &amp; stairs"), ("index.zh-CN.html", "负载爬楼")):
            page = pages[Path(filename)]
            self.assertIn('<video controls playsinline preload="none" poster="assets/videos/d1.webp"', page)
            self.assertIn('<source src="assets/videos/d1.mp4" type="video/mp4">', page)
            self.assertIn(f"<figcaption>{caption}</figcaption>", page)
