"""Render the stair-recovery paper's local trial tables and paired replays."""

from collections import Counter, defaultdict
import csv
from html import escape
import json
from math import ceil
import re

from bs4 import BeautifulSoup


# The two clips in each pair share a playback clock, measured from the start of the files.
REPLAYS = {
    ("first", "second"): (2.58, "Compare holds", "对照停姿"),
    ("finishFoot", "putBack"): (2.84, "Compare holds", "对照停姿"),
    ("direct", "adjust"): (1.76, "Before release", "起步前"),
    ("speed", "recall"): (1.76, "Before release", "起步前"),
    ("legA", "legB"): (6.36, "Inspect contact", "查看接触时刻"),
    ("baseWait", "slowWait"): (6.48, "Inspect contact", "查看接触时刻"),
}


def records(directory, name):
    with (directory / f"stop-{name}.csv").open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def clearance_frame(frame, title, zh):
    """Project one measured lower leg and its collision envelope onto the stair profile."""
    mesh, hull = ("腿部轮廓", "碰撞凸包") if zh else ("Mesh", "Hull")
    label = title + (" · 右前小腿与第 9 级台阶" if zh else " · right front lower leg at tread 9")
    return f"""<div class="clearance-frame">
<svg xmlns="http://www.w3.org/2000/svg" viewBox="-355 -145 525 260" role="img" aria-label="{label}">
<rect x="-355" y="-145" width="525" height="260" fill="#f6faf6"/>
<path d="M0 115V0H170V115Z" fill="#d9e4dd"/>
<path d="M0 115V0H170" fill="none" stroke="#536d64" stroke-width="3"/>
<path d="M-322 -120H-272M-322 -125V-115M-272 -125V-115" stroke="#536d64" stroke-width="2"/>
<g font-family="sans-serif" font-size="21" fill="#25483e">
<text x="-260" y="-113">50 mm</text><text x="138" y="33">9</text></g>
<path class="polygon" d="{frame['polygon']}" fill="#efaf7a" stroke="#a74d0a"
 stroke-width="2" stroke-dasharray="5 2"/>
<path class="outline" d="{frame['outline']}" fill="#126d63" stroke="#103d39" stroke-width="2"/>
<path class="foot" d="{frame['foot']}" fill="#92a19c" stroke="#506862" stroke-width="2"/>
<circle r="4.5" fill="#af350a" stroke="#fff" stroke-width="1.5"/>
</svg>
<div class="clearance-readings">
<span>{mesh} <b>{frame['raw']:.2f} mm</b></span>
<span>{hull} <b>{frame['hull']:.2f} mm</b></span>
</div></div>"""


def replay(group, directory, zh):
    links = group.select("a")
    keys = tuple(link["href"].removeprefix("stop-").removesuffix(".webm") for link in links)
    at, label, chinese = REPLAYS[keys]
    series, scrubber = None, ""
    if keys == ("legA", "legB"):
        data = (directory / "stop-clearance.json").read_text(encoding="utf-8")
        series = json.loads(data)
        clock = "放行后经过的时间" if zh else "Time after release"
        scrubber = (
            f'<div class="inspect clearance" hidden><label for="clearance-frame">{clock}</label>'
            f'<output for="clearance-frame"></output>'
            f'<input type="range" id="clearance-frame" min="0" max="{len(series[0]) - 1}" value="2">'
            f'<script type="application/json">{data}</script></div>'
        )
    figures = []
    for index, (key, link) in enumerate(zip(keys, links, strict=True)):
        caption = escape(link.get_text(strip=True))
        title, detail = caption.split(" · ", 1)
        file = f"stop-{key}"
        diagram = clearance_frame(series[index][2], title, zh) if series else ""
        figures.append(
            f'<figure><video src="{file}.webm" poster="{file}.jpg" aria-label="{caption}" '
            f'controls muted playsinline preload="none" width="1024" height="576"></video>'
            f'{diagram}'
            f'<figcaption><b>{title}</b> · {detail} '
            f'<a href="{file}.webm" aria-label="{title} (WebM)">WebM</a></figcaption></figure>'
        )
    buttons = (("replay", "Replay both", "同步回放"), ("slow", "Half speed", "半速回放"),
               ("pause", "Pause", "暂停"), ("seek", label, chinese))
    actions = "".join(f'<button type="button" data-action="{action}">{cn if zh else en}</button>'
                      for action, en, cn in buttons)
    return (f'<div class="replay-pair" data-seek="{at}"><div class="recordings">{"".join(figures)}</div>'
            f'{scrubber}<div class="actions" hidden>{actions}</div></div>')


def histogram(items):
    """Aggregate identical time, travel and joint requirements after matching the trials."""
    return [[*key, count] for key, count in sorted(Counter(items).items())]


def requirements(seconds, meters, joint=True):
    # The controls operate in 20 ms ticks and integer cm. Round distance up to the first
    # permitted whole centimetre, so a 20.1 cm stop cannot qualify under a 20 cm limit.
    return round(float(seconds) * 50), ceil(float(meters) * 100 - 1e-9), int(joint)


def paired_stops(directory):
    poses = list(records(directory, "poses"))
    return [histogram(
        requirements(row[f"{kind}_quiet_confirmed_by_s"], row[f"{kind}_peak_travel_m"])
        for row in poses if row[f"{kind}_finish"] == "1"
    ) for kind in ("planned", "surprise")]


def paired_routes(directory):
    """Match by randomized start before applying either diagnostic threshold."""
    settings = json.loads((directory / "stop-settings.json").read_text(encoding="utf-8"))
    final = settings["final_comparison"]
    runs = defaultdict(dict)
    for row in records(directory, "options"):
        spec = final["runs"].get(row["source"] + "/" + row["batch"])
        if not spec or row["full_pass"] != "1":
            continue
        key = row["rng_seed"], row["env"]
        time = max(float(row[f"{leg}_restart_s"]) for leg in ("first", "second"))
        travel = max(float(row[f"{leg}_max_travel_m"]) for leg in ("first", "second"))
        runs[spec["method"], spec["physics_dt"]][key] = requirements(time, travel, row["extra_joint_pass"])

    results = {}
    for tag in final["tags"]:
        a, b = (runs[tag, step] for step in final["paired_simulation_steps_s"])
        both = [(max(a[k][0], b[k][0]), max(a[k][1], b[k][1]), min(a[k][2], b[k][2]))
                for k in a.keys() & b.keys()]
        results[tag] = [histogram(a.values()), histogram(b.values()), histogram(both)]
    return results


def pose_grid(directory):
    """Recount each combination of forward translation and extra front-foot separation."""
    counts = defaultdict(Counter)
    for row in records(directory, "geometry"):
        if row["batch"] not in ("depthBySpan", "fitDepthBySpan"):
            continue
        edit = json.loads(row["intervention"])
        key = row["batch"] + "-" + str(float(row["physics_step_s"]) * 1000)
        counts[key][edit["width_mm"], edit["shift_mm"]] += int(row["restart"])
    return {key: [[table[width, shift] for shift in range(0, 46, 15)] for width in range(0, 91, 30)]
            for key, table in counts.items()}


def figure(kind, directory, zh):
    def tr(en, cn):
        return cn if zh else en

    def select(name, title, options):
        choices = "".join(f'<option value="{value}">{label}</option>' for value, label in options)
        return f'<label>{title}<select name="{name}">{choices}</select></label>'

    def slider(name, label, low, high, value):
        return (f'<div class="trial-slider"><label for="{kind}-{name}">{label}</label>'
                f'<output for="{kind}-{name}"></output>'
                f'<input type="range" name="{name}" id="{kind}-{name}" '
                f'min="{low}" max="{high}" step="1" value="{value}"></div>')

    if kind == "posture":
        data = pose_grid(directory)
        title = tr("Restart success from 128 stances", "128 个停姿中能再次起步的次数")
        controls = select("gait", tr("Gait", "步态"), [
            ("depthBySpan", tr("Original", "原步态")), ("fitDepthBySpan", tr("Adjusted", "调整后"))])
        controls += select("step", tr("Physics step", "物理步长"), [("5.0", "5 ms"), ("2.5", "2.5 ms")])
        legend = tr("Columns show forward shift. Rows show the increase in front-foot spacing. Both are in mm.",
                    "横向各列表示整个站姿前移的距离，纵向各行表示两前脚间距的增量，单位均为毫米。")
        body = (f'<div class="trial-options">{controls}</div><p class="note">{legend}</p>'
                f'<table class="pose-grid" aria-label="{title}"><thead><tr>'
                f'<th>{tr("mm", "毫米")}</th><th>0</th><th>15</th><th>30</th><th>45</th></tr></thead>'
                '<tbody></tbody></table>')
    else:
        route = kind == "routes"
        if route:
            data = paired_routes(directory)
            title = tr("Recount the 1,024 matched starts", "复算 1,024 个配对起点的结果")
            labels = ["5 ms", "2.5 ms", tr("Both", "两次均通过")]
            choices = select("variant", tr("Controller", "控制方案"), [
                ("aimFaster", tr("380 / 100 ms", "380 / 100 毫秒")),
                ("aimControl", tr("400 / 100 ms", "400 / 100 毫秒")),
                ("aimChange", tr("400 / 100 ms · hip −0.30", "400 / 100 毫秒 · 髋 −0.30"))])
            choices += (f'<label><input name="joints" type="checkbox" checked>'
                        f'{tr("Tighter joint checks", "加严关节检查")}</label>')
            clock = slider("time", tr("Restart by", "再起步时限"), 110, 115, 115)
            presets = [(115, 35, "2.30 s"), (113, 35, "2.26 s"), (115, 20, "20 cm")]
        else:
            data = paired_stops(directory)
            title = tr("Recount the 512 paired approaches", "复算 512 组配对试验")
            labels = [tr("Planned", "计划停步"), tr("Unexpected", "临时叫停")]
            choices = ""
            clock = slider("time", tr("Stable support by", "确认站稳的最迟时刻"), 20, 90, 90)
            presets = [(90, 35, tr("All", "全部到达")), (90, 20, "20 cm"), (50, 35, "1.00 s")]
        bars = "".join(f'<div><span>{label}</span><span class="trial-track"><i></i></span><b></b></div>'
                       for label in labels)
        buttons = "".join(f'<button type="button" data-time="{time}" data-cm="{cm}">{label}</button>'
                          for time, cm, label in presets)
        distance = slider("cm", tr("Peak forward travel", "最大前移距离"), 0, 35, 35 if route else 20)
        body = (f'<div class="trial-options">{choices}</div>{clock}{distance}'
                f'<div class="actions">{buttons}</div><div class="trial-bars" aria-live="polite">{bars}</div>')
    values = json.dumps(data, separators=(",", ":"))
    return (f'<div hidden class="inspect trial-plot" data-check="recovery" data-plot="{kind}">'
            f'<strong>{title}</strong>{body}<script type="application/json">{values}</script></div>')


def recovery_section(section, directory, zh):
    """Keep the readable Markdown captions and add interactive views at their paper positions."""
    soup = BeautifulSoup(section, "html.parser")
    for group in soup.select("ul"):
        if group.select_one('a[href$=".webm"]'):
            group.replace_with(BeautifulSoup(replay(group, directory, zh), "html.parser"))
    for p in soup.find_all("p", string=re.compile(r"^<!-- recovery ")):
        marker = re.fullmatch(r"<!-- recovery (stops|posture|routes) -->", p.string)
        if not marker:
            raise ValueError(f"Unknown recovery figure {p.string}")
        p.replace_with(BeautifulSoup(figure(marker[1], directory, zh), "html.parser"))
    return str(soup)
