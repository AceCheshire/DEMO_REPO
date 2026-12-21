import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from build_demo import load_projects
from build_site import build_site, calendar, dispatched_report, localized, pdf_name, rebase, target
from check_site import check_site
from report_language import LANGUAGES, split_markdown
from report_pdf import svg_to_png


class PdfRendererTests(unittest.TestCase):
    def test_missing_renderer_explains_ubuntu_install(self):
        with patch.dict("os.environ", PATH=""):
            with self.assertRaisesRegex(RuntimeError, "apt-get install librsvg2-bin"):
                svg_to_png(b'<svg xmlns="http://www.w3.org/2000/svg"/>')


class SiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.scratch.cleanup)
        cls.output = Path(cls.scratch.name)
        cls.site = json.loads((ROOT / "config/site.json").read_text(encoding="utf-8"))
        cls.count = build_site(ROOT, cls.output)

    def page(self, filename, language="en"):
        path = self.output / localized(filename, language)
        return BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")

    def test_archive_is_self_contained_and_localized(self):
        pages, links, pdfs = check_site(self.output)
        self.assertGreater(links, pages)
        self.assertEqual(pdfs, self.count)
        self.assertFalse(any(p.is_symlink() for p in self.output.rglob("*")))
        for name in ("assets/report-background.jpg", "meeting", "deploy.md", ".git", "config"):
            self.assertFalse((self.output / name).exists())
        picture = Path("assets/report-background.webp")
        self.assertEqual((ROOT / picture).read_bytes(), (self.output / picture).read_bytes())
        for source in (ROOT / "studies").rglob("*"):
            if source.is_file() and source.suffix in (".mp4", ".webm", ".csv", ".jpg", ".py", ".md", ".json"):
                self.assertEqual(source.read_bytes(), (self.output / source.relative_to(ROOT)).read_bytes())
        for day, config in self.site["studies"].items():
            for name in config.get("downloads", []):
                file = Path("studies", day, name)
                self.assertEqual((ROOT / file).read_bytes(), (self.output / file).read_bytes())

    def test_calendar_and_meetings(self):
        folders = {path.name for path in (ROOT / "studies").iterdir() if path.is_dir()}
        self.assertEqual(folders, set(self.site["studies"]))
        for lang in LANGUAGES:
            home = self.page("index.html", lang)
            self.assertEqual(home.html["lang"], lang)
            self.assertEqual(home.select_one(".site-title").text, self.site["title"][lang])
            days = [a.text for a in home.select(".dates a")]
            self.assertEqual(days[:-1], sorted(set(days[:-1]), reverse=True))
            self.assertTrue(set(self.site["studies"]).issubset(days[:-1]))
            self.assertEqual(days[-1], "Meetings" if lang == "en" else "会议")
            self.assertNotIn("2026-11-28", days)
            self.assertNotIn("2026-12-07", days)
            self.assertEqual(len(home.select("#log-2026-11-29 > span")), 2)
            self.assertIn("2026-11-28", home.select_one("#log-meetings").text)
            self.assertIn("2026-12-07", home.select_one("#log-meetings").text)
            self.assertEqual(home.select_one(".dates [aria-current]").text, days[0])
            self.assertTrue(home.select_one("details#report-language"))
            self.assertEqual("window.location.replace" in str(home.head), lang == "en")
            self.assertEqual(len(home.select("#report-language a[hreflang]")), 2)
            self.assertIsNone(home.select_one("h2 a"))
            meeting = self.page("meetings.html", lang)
            self.assertEqual(len(meeting.select("main > section")), 2)
            self.assertEqual(meeting.select_one(".dates [aria-current]").text, days[-1])
            self.assertIn("Tianle", meeting.main.get_text())
            self.assertIn("Yafei", meeting.main.get_text())
            self.assertIn("Baixiang", meeting.main.get_text())
            self.assertEqual(len(meeting.select(".report-card img")), 3)
            for index, source in enumerate(self.site["meetings"], 1):
                redirect = self.page(f"projects/{source}/README.html", lang)
                expected = "../../" + localized("meetings.html", lang) + f"#part-{index}"
                self.assertEqual(redirect.a["href"], expected)
                self.assertTrue(redirect.meta.find_next_sibling("meta")["content"].endswith(expected))

    def test_video_files_are_unique_and_used_in_both_languages(self):
        media = {p for p in self.output.rglob("*") if p.suffix in {".mp4", ".webm"}}
        self.assertTrue(media)
        self.assertEqual(len(media), len({hashlib.sha256(p.read_bytes()).digest() for p in media}))
        for language in LANGUAGES:
            playable = set()
            for path in (self.output / "studies").rglob(localized("index.html", language)):
                page = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
                for video in page.select("video"):
                    self.assertIn("controls", video.attrs)
                    self.assertIn("playsinline", video.attrs)
                    src = video.get("src") or video.source["src"]
                    playable.add((path.parent / src).resolve())
            self.assertEqual(playable, media)

    def test_sudden_stop_replay_and_frame_controls(self):
        day = Path("studies/2026-12-20")
        report = day / "branch/midway-recovery"
        recording = "sudden-stop-122066"
        with (self.output / report / f"{recording}.csv").open(encoding="utf-8", newline="") as stream:
            rows = csv.reader(stream)
            self.assertEqual(next(rows), ["time_s", "base_x_m", "base_y_m", "base_z_m"])
            positions = [list(map(float, row)) for row in rows]
        self.assertEqual(len(positions), 205)
        for lang in LANGUAGES:
            with self.subTest(lang=lang):
                for source in (day, day / "branch"):
                    overview = self.page(source / "index.html", lang)
                    link = localized(report.relative_to(source) / "index.html", lang) + "#cue"
                    self.assertIsNotNone(overview.select_one(f'a[href="{link}"]'))
                cue = self.page(report / "index.html", lang).select_one("#cue")
                video = cue.select_one("video#cueFilm")
                self.assertEqual(video["src"], f"{recording}.webm")
                self.assertEqual(video["poster"], f"{recording}.jpg")
                self.assertIsNotNone(cue.select_one(f'a[download][href="{recording}.csv"]'))
                self.assertEqual(json.loads(cue.select_one("#cueTrace").string), positions)
                self.assertEqual(int(cue.select_one("#cueFrame")["max"]), len(positions) - 1)
                jumps = cue.select('button[data-sim="cueFilm"][data-cmd="seek"]')
                self.assertEqual([float(button["data-t"]) for button in jumps], [0, 0.12, 1.4, 1.8])
                self.assertTrue(all(button.find(lang=lang) for button in jumps))

    def test_recovery_paper_is_a_standalone_date_with_local_evidence(self):
        day = "2026-12-22"
        path = target(day)
        files = {p.relative_to(self.output / path.parent).as_posix() for p in (self.output / path.parent).rglob("*")
                 if p.is_file() and p.suffix not in (".md", ".html")}
        for lang in LANGUAGES:
            with self.subTest(lang=lang):
                report = self.page(path, lang)
                self.assertEqual(report.select_one(".dates [aria-current]").text, day)
                self.assertIsNone(report.select_one(".study-nav, iframe, h2 a, h3 a"))
                self.assertEqual(report.select_one(".pdf")["href"], "../../" + str(pdf_name(path, lang)))
                self.assertIn("recovery" if lang == "en" else "再起步", report.h1.text)
                self.assertEqual(len(report.select("main > section")), 12)
                self.assertIn("Abstract" if lang == "en" else "摘要", report.select_one(".lead p").text)
                self.assertIn("Conclusion" if lang == "en" else "结论", report.main.get_text())
                for number in ("672", "594"):
                    self.assertIn(number, report.select_one(f"#log-{day}").text)
                self.assertIsNotNone(report.select_one('script[src="../../ui/recovery.js"]'))
                self.assertIsNotNone(report.select_one('link[href="../../ui/recovery.css"]'))
                self.assertIsNone(self.page(target("2026-12-20"), lang).select_one('script[src$="recovery.js"]'))
                resources = {node[attr] for attr in ("src", "href", "poster")
                             for node in report.main.select(f"[{attr}]") if not node[attr].startswith("https://")}
                self.assertEqual(resources, files)
                pairs = report.select(".replay-pair")
                self.assertEqual([float(p["data-seek"]) for p in pairs], [2.58, 2.84, 1.76, 1.76, 6.36, 6.48])
                for pair in pairs:
                    self.assertEqual(len(pair.select("video[aria-label]")), 2)
                    self.assertEqual([b["data-action"] for b in pair.select("button")],
                                     ["replay", "slow", "pause", "seek"])
                    for figure in pair.select("figure"):
                        self.assertEqual(figure.video["src"], figure.figcaption.a["href"])
                        self.assertEqual(figure.video["poster"], figure.video["src"].replace(".webm", ".jpg"))
                home = self.page("index.html", lang)
                if home.select_one(".dates [aria-current]").text == day:
                    self.assertEqual(home.h1.text, report.h1.text)
                    self.assertEqual(home.video["src"], f"studies/{day}/stop-first.webm")

    def test_recovery_figures_reproduce_paired_results(self):
        def counts(groups, ticks=115, cm=35, strict=False):
            return [sum(n for t, distance, joint, n in hist
                        if t <= ticks and distance <= cm and (joint or not strict)) for hist in groups]

        for lang in LANGUAGES:
            report = self.page(target("2026-12-22"), lang)
            plots = {box["data-plot"]: json.loads(box.script.string) for box in report.select(".trial-plot")}
            self.assertEqual(counts(plots["stops"], 90, 20), [504, 299])
            self.assertEqual(counts(plots["stops"], 50), [504, 319])
            self.assertEqual(plots["posture"]["depthBySpan-5.0"][1][2], 1)
            self.assertEqual(plots["posture"]["fitDepthBySpan-5.0"][1][2], 123)
            shorter = plots["routes"]["aimFaster"]
            self.assertEqual(counts(shorter), [883, 779, 672])
            self.assertEqual(counts(shorter, strict=True), [793, 777, 594])
            self.assertEqual(counts(shorter, ticks=113, strict=True), [663, 671, 434])
            self.assertEqual(counts(shorter, ticks=112, strict=True)[2], 14)
            self.assertEqual(counts(shorter, cm=20, strict=True), [290, 289, 223])
            self.assertEqual(counts(plots["routes"]["aimControl"], ticks=113, strict=True)[2], 11)
            self.assertEqual(counts(plots["routes"]["aimChange"], ticks=113, strict=True)[2], 24)
            clearance = report.select_one(".clearance")
            series = json.loads(clearance.script.string)
            self.assertEqual([len(frames) for frames in series], [7, 7])
            b = series[1][int(clearance.input["value"])]
            self.assertEqual((b["t"], b["raw"], b["hull"]), (3.54, 26.93, -0.39))
            self.assertEqual(report.select(".clearance-frame .polygon")[1]["d"], b["polygon"])

    def test_stair_study_names_match_in_markdown_navigation_and_log(self):
        base = Path("studies/2026-12-20")
        names = {
            "standup": ("Stand & Approach", "起身与接近楼梯"),
            "climb": ("Climb & Stop", "登阶与停稳"),
        }
        for index, lang in enumerate(LANGUAGES):
            overview = self.page(base / "index.html", lang)
            log = overview.select_one("#log-2026-12-20").get_text()
            for folder, translations in names.items():
                name = translations[index]
                href = localized(f"{folder}/index.html", lang)
                link = overview.select_one(f'.study-nav a[href="{href}"] [lang="{lang}"]')
                self.assertEqual(link.get_text(), name)
                self.assertIn(name, log)
                study = self.page(base / folder / "index.html", lang)
                self.assertIn(name, study.select_one(f'.kicker [lang="{lang}"]').get_text())
                markdown = (ROOT / base / folder / "README.md").read_text(encoding="utf-8")
                self.assertIn(name, split_markdown(markdown)[index])

    def test_stair_menu_follows_dates_in_the_sticky_header(self):
        base = Path("studies/2026-12-20")
        pages = [p.relative_to(ROOT) for p in (ROOT / base).rglob("index.html")]
        for lang in LANGUAGES:
            home = self.page("index.html", lang)
            if home.select_one(".dates [aria-current]").text == base.name:
                self.assertTrue(home.select_one(".mast > .dates + .study-nav"))
                self.assertEqual(home.select_one(".study-nav [aria-current]")["href"],
                                 localized(base / "index.html", lang))
            for path in pages:
                with self.subTest(path=path, lang=lang):
                    page = self.page(path, lang)
                    self.assertEqual(len(page.select(".study-nav")), 1)
                    nav = page.select_one(".mast > .dates + .study-nav")
                    self.assertIsNotNone(nav)
                    self.assertEqual(len(nav.select("a[aria-current=page]")), 1)
                    selected = (self.output / path.parent / nav.select_one("[aria-current]")["href"]).resolve()
                    parent = base / "branch" if path.is_relative_to(base / "branch") else path.parent
                    self.assertEqual(selected, self.output / localized(parent / "index.html", lang))
            self.assertIsNone(self.page("meetings.html", lang).select_one(".study-nav"))

    def test_numbered_study_sections_and_reading_order(self):
        for source in (ROOT / "studies").rglob("*.md"):
            if source.name not in {"README.md", "report.md"}:
                continue
            path = source.relative_to(ROOT).with_name("index.html")
            versions = split_markdown(source.read_text(encoding="utf-8"))
            for lang, markdown in zip(LANGUAGES, versions, strict=True):
                with self.subTest(path=path, lang=lang):
                    page = self.page(path, lang)
                    sections = page.select("main > section")
                    keys = [s["id"] for s in sections]
                    self.assertEqual(keys, [a["data-to"] for a in page.select(".toc [data-to]")])
                    self.assertEqual(keys, [o["value"] for o in page.select("#jump option")])
                    titles = []
                    for i, section in enumerate(sections, 1):
                        number = f"{i:02}"
                        self.assertEqual(section.select_one(".sectionhead .no").text, number)
                        title = (section.h2.find(lang=lang) or section.h2).get_text(strip=True)
                        self.assertNotRegex(title, r"[?？]$")
                        titles.append(title)
                        marker = f"### {number} " if source.name == "README.md" else "## "
                        self.assertIn(marker + title, markdown.splitlines())
                    limits, conclusion = ("Limitations", "Conclusion") if lang == "en" else ("局限性", "结论")
                    index = titles.index(limits)
                    self.assertTrue(sections[index].select_one("p"))
                    self.assertEqual(titles[index + 1], conclusion)

    def test_method_export_restores_per_task_source_files(self):
        directory = self.output / "studies/2026-12-20"
        scripts = [p for p in directory.rglob("*") if p.suffix in {".py", ".sh"}]
        self.assertEqual(len(scripts), len({p.read_bytes() for p in scripts}))
        with tempfile.TemporaryDirectory() as scratch:
            dest = Path(scratch) / "methods"
            subprocess.run([sys.executable, "-B", directory / "export_methods.py", dest], check=True)
            for stage in ("standup", "climb"):
                for name in ("d1_stairs.py", "stair_assets.py", "show_d1.sh"):
                    ascent = dest / stage / "stair" / name
                    prep = dest / stage / "stair_prep" / name
                    self.assertEqual(ascent.read_bytes(), prep.read_bytes())
            for study in ("midway-recovery", "load-info-sufficiency"):
                for name in ("bottle.py", "landing.py", "stone.py"):
                    self.assertTrue((dest / "branch" / study / "method" / name).is_file())
            for study in ("balance", "basket-bottle"):
                self.assertTrue((dest / "branch" / study / "method/learning.py").is_file())

    def test_interactive_package_and_earlier_reports(self):
        for lang in LANGUAGES:
            for day, record in self.site["studies"].items():
                path = f"studies/{day}/index.html"
                page = self.page(path, lang)
                self.assertEqual(page.select_one(".dates [aria-current]").text, day)
                self.assertTrue(page.select_one('script[src$="motion.js"]'))
                if record.get("interactive"):
                    self.assertTrue(page.select_one("#findRef"))
                    self.assertTrue(page.select_one(".study-nav"))
                    self.assertTrue(page.select_one('a[href*="basket-bottle/"]'))
                    self.assertFalse(page.select_one("iframe"))
                    self.assertFalse(page.select_one("#lang"))
                else:
                    self.assertFalse(page.select_one(".study-nav"))
                    self.assertTrue(page.select_one('[data-check="' + record["figure"] + '"]'))
                    self.assertGreaterEqual(len(page.select("main > section")), 4)
                    self.assertGreater(len(page.main.get_text()), 700)
            basket = self.page("studies/2026-12-20/branch/basket-bottle/index.html", lang)
            self.assertEqual(len(basket.select("video")), 2)
            self.assertTrue(basket.select_one("[data-sim]"))
            self.assertIn("basket", basket.select_one("header").text)
            self.assertIn("载物篮", basket.select_one("header").text)
            bookmark = self.page("index.html", lang).select_one(".dates [data-footage]")
            self.assertEqual(bookmark["href"], localized("studies/2026-11-29/index.html", lang))
            recording = self.page("studies/2026-11-29/index.html", lang)
            self.assertTrue(recording.select_one("#simulation-footage video[controls]"))
            self.assertEqual(len(recording.select("video")), 1)
            self.assertIn("1.12", recording.video["poster"])

    def test_measurements_match_the_earlier_studies(self):
        def data(filename):
            with (self.output / "studies" / filename).open(encoding="utf-8") as stream:
                return list(csv.DictReader(stream))

        trial_groups = data("2026-11-29/front-support.csv")
        self.assertEqual([int(row["completed"]) for row in trial_groups], [6, 6, 9])
        layout = data("2026-12-11/actor-layout.csv")
        slots = [i for row in layout for i in range(int(row["first_index"]), int(row["last_index"]) + 1)]
        self.assertEqual(slots, list(range(45)))
        tests = data("2026-12-11/test-results.csv")
        self.assertEqual(len(tests), 43)
        self.assertEqual(len(set(case["package"] for case in tests)), 6)
        for markdown in (ROOT / "studies").rglob("*.md"):
            self.assertTrue(all(split_markdown(markdown.read_text(encoding="utf-8"))), markdown)

    @unittest.skipUnless(shutil.which("pdfimages"), "Poppler is needed to verify PDF diagrams")
    def test_downloads_include_inline_plots_and_repository_diagrams(self):
        # The waypoint report has one inline plot and one SVG file. Meetings has three SVG files.
        for lang in LANGUAGES:
            for day, minimum in (("2026-11-27", 2), ("meetings", 3), ("2026-12-22", 15)):
                pdf = self.output / pdf_name(target(day), lang)
                listing = subprocess.check_output(["pdfimages", "-list", pdf], text=True)
                images = [line for line in listing.splitlines()[2:] if line.split()[2] == "image"]
                self.assertGreaterEqual(len(images), minimum, pdf)

    @unittest.skipUnless(shutil.which("pdftotext"), "Poppler is needed to verify PDF text")
    def test_downloads_are_searchable_in_the_selected_language(self):
        for pdf in (self.output / "pdf").glob("*.pdf"):
            text = subprocess.check_output(["pdftotext", str(pdf), "-"], text=True)
            lang = "zh-CN" if ".zh-CN." in pdf.name else "en"
            self.assertIn(self.site["title"][lang], text, pdf)
            self.assertGreater(len(text), 550, pdf)
            if pdf.name.startswith(tuple(self.site["studies"])):
                limit = "Limitations" if lang == "en" else "局限性"
                self.assertRegex(text, rf"\b\d{{2}}\s+{limit}\b")
            if pdf.name.startswith("2026-12-20-climb"):
                step = "Stand" if lang == "en" else "起立"
                self.assertRegex(text, rf"01\s+{step}\s+·")
            if pdf.name.startswith("2026-12-11"):
                self.assertIn("43", text)
            if "basket-bottle" in pdf.name:
                self.assertIn("篮" if lang == "zh-CN" else "basket", text)

    def test_dispatch_day_combines_sources_without_duplicating_entries(self):
        site, projects, reports, _ = load_projects(ROOT)
        names, records = projects["en"]
        day = "2099-06-12"
        for source in ("agibot-d1", "agibot-d1-sim"):
            note = {"date": day, "text": f"Report for {source} <sample>"}
            records[source]["updates"] = [note, note]
        dates = calendar(site, names, records, reports, "en")
        self.assertEqual(next(iter(dates)), day)
        self.assertEqual(len(dates[day]), 2)
        self.assertIn("2026-11-27", dates)
        article = dispatched_report(day, dates[day], names, records, reports, "en")
        self.assertEqual(article.body.count("<section "), 2)
        self.assertIn("&lt;sample&gt;", article.body)
        self.assertNotIn("<sample>", article.body)
        for output in (Path("index.html"), target(day)):
            html = rebase(article.body, Path("projects/agibot-d1/README.md"), output, "zh-CN")
            section = BeautifulSoup(html, "html.parser")
            ids = [tag["id"] for tag in section.select("[id]")]
            self.assertEqual(len(ids), len(set(ids)))
            for node in section.select("[href],[src]"):
                url = node.get("href") or node["src"]
                if url.startswith("https://"):
                    continue
                if url.startswith("#"):
                    self.assertIsNotNone(section.find(id=url[1:]), url)
                    continue
                self.assertTrue((self.output / output.parent / url).resolve().is_file(), url)
                if url.endswith(".html"):
                    self.assertTrue(url.endswith(".zh-CN.html"), url)


if __name__ == "__main__":
    unittest.main()
