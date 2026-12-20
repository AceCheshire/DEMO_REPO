import copy
import json
from pathlib import Path
import re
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
        (self.root / "config/site.json").write_text(
            (ROOT / "config/site.json").read_text(encoding="utf-8"), encoding="utf-8"
        )
        self.progress = json.loads(
            (ROOT / "docs/public-progress.example.json").read_text(encoding="utf-8")
        )

    def publish(self, source_id, progress):
        return build(self.root, self.root, {"source_id": source_id, "progress": progress})

    def read(self, path):
        return (self.root / path).read_text(encoding="utf-8")

    def test_two_sources_update_independently(self):
        self.publish("agibot-d1", self.progress)
        first_page = self.read("projects/agibot-d1/README.md")
        first_snapshot = self.read("projects/agibot-d1/progress.json")
        second = copy.deepcopy(self.progress)
        second["summary"] = "Second source summary"
        second["links"] = [{"label": "Second demo", "url": "https://example.com/second"}]
        combined = self.publish("second-source", second)

        self.assertEqual(self.read("projects/agibot-d1/README.md"), first_page)
        self.assertEqual(self.read("projects/agibot-d1/progress.json"), first_snapshot)
        self.assertIn("Second source summary", self.read("projects/second-source/README.md"))
        self.assertIn("https://example.com/second", self.read("projects/second-source/README.md"))
        self.assertIn(self.progress["summary"], combined)
        self.assertIn(second["summary"], combined)
        english, _ = split_markdown(combined)
        self.assertEqual(english.count(self.progress["updates"][0]["text"]), 1)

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

    def test_motion_figure_counts_only_motion_milestones(self):
        build(self.root, self.root)
        self.assertIn("0 of 0 are marked complete", self.read("assets/milestone.svg"))
        self.publish("agibot-d1", self.progress)
        complete = dict(self.progress, milestones=[{"title": "Test route", "status": "done"}])
        self.publish("second-source", complete)

        figure = ElementTree.fromstring(self.read("assets/milestone.svg"))
        description = figure.find("{http://www.w3.org/2000/svg}desc")
        self.assertIn("0 of 1 are marked complete", description.text)
        self.assertIn("(../../assets/milestone.svg)", self.read("projects/agibot-d1/README.md"))

    def test_misfiled_log_entry_is_hidden_without_changing_the_snapshot(self):
        discussion = self.progress["updates"][0]
        motion = {"date": discussion["date"], "text": "Verified the walking route."}
        site = json.loads(self.read("config/site.json"))
        site["research_log_exclusions"] = {"agibot-d1": [discussion]}
        (self.root / "config/site.json").write_text(json.dumps(site), encoding="utf-8")

        progress = dict(self.progress, updates=[discussion, motion])
        self.publish("agibot-d1", progress)
        combined = self.publish("second-source", self.progress)

        motion_page = self.read("projects/agibot-d1/README.md")
        self.assertIn(motion["text"], motion_page)
        self.assertNotIn(discussion["text"], motion_page)
        self.assertIn(discussion["text"], self.read("projects/second-source/README.md"))
        english, _ = split_markdown(combined)
        self.assertEqual(english.count(discussion["text"]), 1)
        self.assertEqual(json.loads(self.read("projects/agibot-d1/progress.json")), progress)

    def test_overview_is_brief_and_combined_report_includes_all_projects(self):
        combined = build(ROOT, self.root)
        self.assertFalse((self.root / "project.md").exists())
        overviews = split_markdown(self.read("README.md"))
        site_config = json.loads((ROOT / "config/site.json").read_text(encoding="utf-8"))
        for language, readme, site in zip(("en", "zh-CN"), overviews, split_markdown(combined)):
            self.assertEqual(readme.splitlines()[0], site.splitlines()[0])
            self.assertIn(f"]({site_config['repository_url']})", site.splitlines()[2])
            log = "Research log" if language == "en" else "研究日志"
            self.assertEqual(site.rsplit("\n## ", 1)[1].splitlines()[0], log)
            self.assertNotIn("## ", readme)
            self.assertEqual(len(readme.split("\n\n")), 3)
            self.assertIn(site_config["pages_url"], readme.splitlines()[2])
            self.assertIn("phone" if language == "en" else "手机", readme.splitlines()[4])

            suffix = "" if language == "en" else ".zh-CN"
            for source, figure in (
                ("agibot-d1", "milestone"),
                ("agibot-d1-sim", "agibot-d1-sim"),
                ("responsibility-division", "responsibility-division"),
            ):
                report = json.loads((ROOT / "projects" / source / "report.json").read_text(encoding="utf-8"))
                path = f"projects/{source}/README.md"
                english, chinese = split_markdown(self.read(path))
                detail = english if language == "en" else chinese
                cover = rf"^[^\n]+\n\n!\[.+\]\(assets/{figure}{suffix}\.svg\)"
                self.assertNotIn(path, readme)
                self.assertTrue(any(re.match(cover, part) for part in site.split("\n## ")))
                self.assertNotIn(f"]({path})", site)
                for title, paragraphs in report[language].items():
                    self.assertIn(f"\n## {title}\n", detail)
                    self.assertIn(f"\n### {title}\n", site)
                    for paragraph in paragraphs:
                        self.assertIn(paragraph, detail)
                        self.assertIn(paragraph, site)
                        self.assertNotIn(paragraph, readme)
            self.assertIn("```recordings", site)
            self.assertNotIn("```recordings", readme)
            for clip in site_config["recordings"]["agibot-d1-sim"]:
                self.assertIn(f"{clip['file']}\t{clip[language]}", site)
                video = ROOT / "assets/videos" / clip["file"]
                self.assertTrue(video.is_file())
                self.assertTrue(video.with_suffix(".webp").is_file())

    def test_public_pages_place_translated_progress_after_english(self):
        update = self.progress["updates"][0]
        translations = {
            "agibot-d1": {
                "name": "项目名称",
                "text": {self.progress["summary"]: "进展摘要", update["text"]: "今日进展"},
            }
        }
        (self.root / "config/zh-CN.json").write_text(json.dumps(translations), encoding="utf-8")
        combined = self.publish("agibot-d1", self.progress)

        for page in (combined, self.read("projects/agibot-d1/README.md")):
            english, chinese = split_markdown(page)
            self.assertIn("项目名称", chinese)
            self.assertIn(self.progress["summary"], english)
            self.assertIn("进展摘要", chinese)
            self.assertTrue(chinese.endswith("今日进展"))
            self.assertEqual(chinese.rsplit("\n## ", 1)[1].splitlines()[0], "研究日志")

    def test_preview_leaves_public_state_untouched(self):
        preview = self.root / "preview"
        combined = build(self.root, preview, {"source_id": "agibot-d1", "progress": self.progress})
        self.assertIn(self.progress["summary"], combined)
        self.assertIn(self.progress["summary"], self.read("preview/projects/agibot-d1/README.md"))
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
