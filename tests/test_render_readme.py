from pathlib import Path
import sys
import unittest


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
