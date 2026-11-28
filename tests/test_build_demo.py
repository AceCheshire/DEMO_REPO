import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from build_demo import build
from report_language import split_markdown


class BuildDemoTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "config").mkdir()
        (self.root / "config/sources.json").write_text(
            '{"agibot-d1": "Agibot D1", "second-source": "Second source"}', encoding="utf-8"
        )
        (self.root / "docs").mkdir()
        (self.root / "docs/readme-intro.md").write_text("# Test demo\n", encoding="utf-8")
        self.progress = json.loads(
            (ROOT / "docs/public-progress.example.json").read_text(encoding="utf-8")
        )

    def publish(self, source_id, progress):
        build(self.root, self.root, {"source_id": source_id, "progress": progress})

    def read(self, path):
        return (self.root / path).read_text(encoding="utf-8")

    def test_two_sources_update_independently(self):
        self.publish("agibot-d1", self.progress)
        first_page = self.read("projects/agibot-d1/README.md")
        first_snapshot = self.read("projects/agibot-d1/progress.json")
        second = copy.deepcopy(self.progress)
        second["summary"] = "Second source summary"
        second["links"] = [{"label": "Second demo", "url": "https://example.com/second"}]
        self.publish("second-source", second)

        self.assertEqual(self.read("projects/agibot-d1/README.md"), first_page)
        self.assertEqual(self.read("projects/agibot-d1/progress.json"), first_snapshot)
        self.assertIn("Second source summary", self.read("projects/second-source/README.md"))
        self.assertIn("https://example.com/second", self.read("README.md"))
        self.assertIn(self.progress["summary"], self.read("README.md"))

    def test_retries_and_out_of_order_events_keep_newest_revision(self):
        latest = dict(self.progress, revision=2, status="done")
        self.publish("agibot-d1", latest)
        readme = self.read("README.md")
        self.publish("agibot-d1", self.progress)
        self.publish("agibot-d1", latest)
        with self.assertRaisesRegex(ValueError, "revision already exists"):
            self.publish("agibot-d1", dict(latest, status="blocked"))
        self.assertEqual(self.read("README.md"), readme)
        self.assertEqual(json.loads(self.read("projects/agibot-d1/progress.json")), latest)

    def test_figure_reflects_milestones_across_sources(self):
        build(self.root, self.root)
        self.assertIn("0 of 0 are marked complete", self.read("assets/milestone.svg"))
        self.publish("agibot-d1", self.progress)
        complete = dict(self.progress, milestones=[{"title": "Test route", "status": "done"}])
        self.publish("second-source", complete)

        figure = ElementTree.fromstring(self.read("assets/milestone.svg"))
        description = figure.find("{http://www.w3.org/2000/svg}desc")
        self.assertIn("1 of 2 are marked complete", description.text)
        self.assertIn("(assets/milestone.svg)", self.read("README.md"))

    def test_research_subtitles_are_under_their_project_heading(self):
        notes = self.root / "docs/research/agibot-d1.md"
        notes.parent.mkdir()
        notes.write_text("### Question\n\nResearch question.\n\n### Approach\n\nExperimental approach.\n")
        update = self.progress["updates"][0]
        discussion = notes.parent / "agibot-d1" / f"{update['date']}.md"
        discussion.parent.mkdir()
        discussion.write_text("**Proposed work.** Research discussion details.")
        (discussion.parent / "responsibilities.md").write_text("Proposed research roles.")
        figure = self.root / "assets/agibot-d1-responsibilities.svg"
        figure.parent.mkdir()
        figure.write_bytes((ROOT / "assets/agibot-d1-responsibilities.svg").read_bytes())
        progress = dict(self.progress, updates=[update, update])
        self.publish("agibot-d1", progress)
        self.publish("second-source", self.progress)

        readme, _ = split_markdown(self.read("README.md"))
        section = [
            "## [Agibot D1](projects/agibot-d1/README.md)",
            "(assets/milestone.svg)",
            "### Question",
            "### Approach",
            "### Evidence",
            "## [Second source](projects/second-source/README.md)",
            "## Expected Responsibility Division",
            "(assets/agibot-d1-responsibilities.svg)",
            "Proposed research roles.",
            "## Research log",
            "Research discussion details.",
        ]
        positions = [readme.index(heading) for heading in section]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(readme.count("Research discussion details."), 1)

        project_page, _ = split_markdown(self.read("projects/agibot-d1/README.md"))
        self.assertIn("## Question", project_page)
        self.assertIn("Research discussion details.", project_page)
        self.assertLess(project_page.index("../../assets/milestone.svg"), project_page.index("## Research log"))
        self.assertIn("## Expected Responsibility Division\n\n![", project_page)
        self.assertIn("(../../assets/agibot-d1-responsibilities.svg)", project_page)
        self.assertLess(project_page.index("Proposed research roles."), project_page.index("## Research log"))
        self.assertNotIn("Research discussion details.", self.read("projects/second-source/README.md"))

    def test_public_pages_place_translated_progress_after_english(self):
        update = self.progress["updates"][0]
        translations = {
            "agibot-d1": {
                "name": "项目名称",
                "text": {self.progress["summary"]: "进展摘要", update["text"]: "今日进展"},
            }
        }
        (self.root / "config/zh-CN.json").write_text(json.dumps(translations), encoding="utf-8")
        self.publish("agibot-d1", self.progress)

        for path in ("README.md", "projects/agibot-d1/README.md"):
            english, chinese = split_markdown(self.read(path))
            self.assertIn(self.progress["summary"], english)
            self.assertIn("项目名称", chinese)
            self.assertIn("进展摘要", chinese)
            self.assertTrue(chinese.endswith("今日进展"))
            self.assertEqual(chinese.rsplit("\n## ", 1)[1].splitlines()[0], "研究日志")

    def test_preview_leaves_public_state_untouched(self):
        preview = self.root / "preview"
        build(self.root, preview, {"source_id": "agibot-d1", "progress": self.progress})
        self.assertIn(self.progress["summary"], self.read("preview/README.md"))
        self.assertFalse((self.root / "projects").exists())

    def test_rejects_unknown_source(self):
        with self.assertRaisesRegex(ValueError, "source ID is missing"):
            self.publish("unknown-source", self.progress)
        self.assertFalse((self.root / "README.md").exists())

    def test_source_validator_keeps_extra_fields_out_of_dispatch_payload(self):
        source_file = self.root / "public-progress.json"
        source_file.write_text(json.dumps(dict(self.progress, private_notes="private")), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/demo_progress.py"), "agibot-d1", str(source_file)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertFalse(result.stdout)
        self.assertNotIn("private_notes", result.stderr)


if __name__ == "__main__":
    unittest.main()
