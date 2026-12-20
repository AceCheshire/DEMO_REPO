import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from render_readme import TEXT_MOTION, render_pages
from report_language import bilingual_markdown


class RenderReadmeTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to exercise browser animation callbacks")
    def test_reveals_do_not_restart_at_viewport_edge(self):
        script = TEXT_MOTION.removeprefix("<script>").removesuffix("</script>")
        harness = r"""
import assert from 'node:assert/strict';
import vm from 'node:vm';

function scene(motionEnabled = true, largeScreen = true, freshVisit = false, hash = '') {
  const observed = new Set();
  let observer;
  const listeners = {};
  const windowListeners = {};
  const classes = new Set();
  const properties = new Map();
  function element(tagName, top) {
    return {
      tagName, classList: {add() {}}, calls: [],
      closest() { return null; }, querySelector() { return null; },
      getBoundingClientRect() { return {top, bottom: top + 40}; },
      matches() { return false; }, contains(target) { return target === this; },
      animate(frames, options) {
        // Unobserve before moving: the transform must not feed the observer.
        assert.equal(observed.has(this), false);
        const animation = {frames, options, cancelled: false,
          finished: new Promise(() => {}), cancel() { this.cancelled = true; }};
        this.calls.push(animation);
        return animation;
      },
    };
  }
  const title = element('H1', 50);
  const teaser = element('P', 720);
  const picture = element('IMG', 840);
  const text = element('P', 1000);
  const media = {matches: motionEnabled, addEventListener(name, fn) { this.change = fn; }};
  const card = {
    querySelectorAll() { return [title, teaser, picture, text]; },
    getBoundingClientRect() { return {top: 32}; },
    classList: {add(name) { classes.add(name); }, remove(name) { classes.delete(name); }},
    style: {setProperty(name, value) { properties.set(name, value); }},
    addEventListener(name, fn) { listeners[name] = fn; },
  };
  class Observer {
    constructor(callback) { this.callback = callback; observer = this; }
    observe(target) { observed.add(target); }
    unobserve(target) { observed.delete(target); }
  }
  function Element() {}
  Element.prototype.animate = function () {};
  vm.runInNewContext(SCRIPT, {
    document: {querySelector() { return card; }, getElementById() { return null; }}, Element,
    IntersectionObserver: Observer,
    window: {innerHeight: 800, scrollY: freshVisit ? 0 : 100, location: {hash},
      IntersectionObserver: Observer,
      matchMedia(query) { return query.includes('min-width') ? {matches: largeScreen} : media; },
      addEventListener(name, fn) { windowListeners[name] = fn; },
      removeEventListener(name, fn) {
        if (windowListeners[name] === fn) delete windowListeners[name];
      }},
  });
  function emit(target, isIntersecting, top = 799) {
    observer.callback([{target, isIntersecting, boundingClientRect: {top}}]);
  }
  function fire(name) { windowListeners[name]?.(); }
  return {title, teaser, picture, text, observed, listeners, classes, properties, media, emit, fire};
}

const s = scene();
assert.equal(s.observed.has(s.title), false); // Initially visible text stays readable.
assert.equal(s.title.calls.length, 0);
s.emit(s.text, false);
assert.equal(s.text.calls.length, 0);
s.emit(s.picture, true);
s.emit(s.text, true);
assert.equal(s.text.calls[0].options.delay, 35); // Keep picture/text sequencing brief.
assert.equal(s.text.calls[0].options.fill, 'backwards');
assert.equal(s.observed.size, 0);
// Mimic transform-induced crossings, queued callbacks, and later scroll re-entry.
for (let i = 0; i < 20; i++) {
  s.emit(s.text, false);
  s.emit(s.text, true);
  s.emit(s.picture, false);
  s.emit(s.picture, true);
}
assert.equal(s.text.calls.length, 1);
assert.equal(s.picture.calls.length, 1);
assert.equal(s.text.calls[0].cancelled, false);
s.listeners.focusin({target: s.text});
assert.equal(s.text.calls[0].cancelled, true); // Focus restores immediate readability.

const reduced = scene(false);
reduced.emit(reduced.text, true);
assert.equal(reduced.text.calls.length, 0);
assert.equal(reduced.observed.has(reduced.text), false);

const jump = scene();
jump.emit(jump.text, true, 400);
assert.equal(jump.text.calls.length, 0); // A large scroll lands directly in the reading area.
assert.equal(jump.observed.has(jump.text), false);

const mobile = scene(true, false);
mobile.emit(mobile.picture, true);
mobile.emit(mobile.text, true);
assert.equal(mobile.text.calls[0].options.duration, 750);
assert.equal(mobile.picture.calls[0].options.duration, 1000);
assert.equal(mobile.text.calls[0].options.delay, 180);
assert.equal(mobile.text.calls[0].frames[0].filter, 'blur(3px)');
assert.equal(mobile.text.calls[0].frames[0].transform, 'translateY(24px) scale(1)');
for (const kind of ['picture', 'text']) {
  const pcEffect = s[kind].calls[0];
  const mobileEffect = mobile[kind].calls[0];
  assert.ok(pcEffect.options.duration < mobileEffect.options.duration / 2);
  assert.ok(pcEffect.frames[0].opacity >= .6);
  assert.match(pcEffect.frames[0].transform, /^translateY\(14px\)/);
  assert.equal(pcEffect.frames[0].filter, 'blur(0px)');
  assert.equal(pcEffect.frames.at(-1).opacity, 1);
  assert.equal(pcEffect.frames.at(-1).filter, 'blur(0)');
}

for (const desktop of [true, false]) {
  for (const gesture of ['wheel', 'touchmove', 'scroll']) {
    const opening = scene(true, desktop, true);
    assert.equal(opening.classes.has('report-intro'), true);
    assert.equal(opening.properties.get('--intro-clear'), desktop ? '656px' : '464px');
    assert.equal(opening.properties.get('--intro-hidden'), desktop ? '752px' : '688px');
    opening.emit(opening.teaser, true);
    assert.equal(opening.teaser.calls.length, 0); // Wait even if already in view.
    opening.fire(gesture);
    assert.equal(opening.classes.has('report-intro'), false);
    assert.equal(opening.teaser.calls.length, 1);
    assert.equal(opening.title.calls.length, 0);
    assert.equal(opening.observed.has(opening.teaser), false);
    opening.fire(gesture);
    opening.emit(opening.teaser, false);
    opening.emit(opening.teaser, true);
    assert.equal(opening.teaser.calls.length, 1);
  }
}
for (const event of ['resize', 'hashchange']) {
  const opening = scene(true, true, true);
  opening.fire(event);
  assert.equal(opening.classes.has('report-intro'), false);
  assert.equal(opening.teaser.calls.length, 0);
  assert.equal(opening.observed.has(opening.teaser), false);
}
const focused = scene(true, true, true);
focused.listeners.focusin({target: focused.teaser});
assert.equal(focused.classes.has('report-intro'), false);
assert.equal(focused.teaser.calls.length, 0);
const changed = scene(true, true, true);
changed.media.matches = false;
changed.media.change();
assert.equal(changed.classes.has('report-intro'), false);
assert.equal(changed.teaser.calls.length, 0);
assert.equal(scene(false, false, true).classes.has('report-intro'), false);
assert.equal(scene(true, true, true, '#evidence').classes.has('report-intro'), false);
"""
        result = subprocess.run(
            [shutil.which("node"), "--input-type=module"],
            input="const SCRIPT = " + json.dumps(script) + ";\n" + harness,
            text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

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

    def test_section_headings_are_plain_and_report_links_remain(self):
        source = bilingual_markdown(
            "# Milestone\n\n## [Project](project.md)\n\n### Approach\n\n#### Detail\n\n"
            "[Read report](project.md)\n\n## Research log",
            "# 里程碑\n\n## [项目](project.md)\n\n### 实验方法\n\n#### 细节\n\n"
            "[查看报告](project.md)\n\n## 研究日志",
        )
        pages = render_pages(source, Path("index.html"), html_links=True)
        english = pages[Path("index.html")]
        chinese = pages[Path("index.zh-CN.html")]

        self.assertIn('<h2 id="project">Project</h2>', english)
        self.assertIn('<h3 id="approach">Approach</h3>', english)
        self.assertIn('<h4 id="detail">Detail</h4>', english)
        self.assertIn('<h2 id="research-log">Research log</h2>', english)
        self.assertIn('<a href="project.html">Read report</a>', english)
        self.assertIn('<h2 id="项目">项目</h2>', chinese)
        self.assertIn('<h3 id="实验方法">实验方法</h3>', chinese)
        self.assertIn('<h4 id="细节">细节</h4>', chinese)
        self.assertIn('<h2 id="研究日志">研究日志</h2>', chinese)
        self.assertIn('<a href="project.zh-CN.html">查看报告</a>', chinese)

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
            self.assertIn('<video controls playsinline preload="metadata" poster="assets/videos/d1.webp"', page)
            self.assertIn('<source src="assets/videos/d1.mp4" type="video/mp4">', page)
            self.assertIn(f"<figcaption>{caption}</figcaption>", page)
