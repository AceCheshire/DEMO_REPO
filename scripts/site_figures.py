"""Small data figures and interactive checks for the earlier D1 reports."""

import csv
from html import escape
import json


def rows(directory, name):
    with (directory / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def text(x, y, value, anchor="middle"):
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}">{escape(value)}</text>'


def dot(x, y, radius=4):
    return f'<circle cx="{x}" cy="{y}" r="{radius}"/>'


def line(points, accent=False):
    return f'<polyline class="{"gold" if accent else "mint"}" points="{points}"/>'


def illustration(key, directory, zh):
    if key == "recovery":
        alt = "临时叫停前，D1 正沿第一段楼梯上行" if zh else "D1 on the first flight just before the stop command"
        return (f'<div class="cover"><img src="stop-first.jpg" width="1024" height="576" alt="{alt}"></div>')
    if key == "route":
        caption = "三个航点 · 线路示意" if zh else "Three targets · planned route"
        drawn = line("92,162 220,162 220,34")
        for x, y, name in ((92, 162, "01"), (220, 162, "02"), (220, 34, "03")):
            drawn += f'<circle class="ring" cx="{x}" cy="{y}" r="13"/>' + dot(x, y)
            drawn += text(x + 23, y + 5, name, "start")
        drawn += text(156, 143, "1 m") + text(244, 103, "1 m", "start")
        drawn += line("202,162 202,144 220,144", True)
    elif key == "flight":
        caption = "两段楼梯 · 同一比例" if zh else "Two flights · same scale"
        drawn = ""
        for count, rise, tread, label in [(8, 16, 28, "Stair 0"), (14, 15, 32, "Stair 1")]:
            x, y = 40, 180
            points = ["12,180", "40,180"]
            for i in range(count):
                y -= rise * 0.66
                points.append(f"{x:.1f},{y:.1f}")
                x += tread * 0.66
                points.append(f"{x:.1f},{y:.1f}")
            drawn += line(" ".join(points), count == 8)
            drawn += text(x - 3, y - 13, label, "end")
    elif key == "policy":
        caption = "一次推理 · 从观测到关节动作" if zh else "One tick · observations to actions"
        drawn = text(44, 30, "45") + text(176, 30, "v9") + text(314, 30, "12")
        for i, group in enumerate(rows(directory, "actor-layout.csv")):
            y = 54 + 23 * i
            width = (int(group["last_index"]) - int(group["first_index"]) + 1) * 3
            drawn += f'<rect x="{70-width}" y="{y-5}" width="{width}" height="10" rx="3"/>'
            drawn += line(f"74,{y} 105,{y} 148,110", i < 3)
        drawn += '<rect class="ring" x="148" y="76" width="56" height="68" rx="12"/>'
        drawn += text(176, 115, "ONNX")
        for i in range(4):
            y = 60 + i * 35
            drawn += line(f"205,110 253,{y} 284,{y}", True)
            drawn += "".join(dot(296 + j * 15, y) for j in range(3))
    else:
        raise ValueError(f"Unknown study figure: {key}")
    return (f'<figure class="study-sketch"><svg viewBox="0 0 360 202" role="img" aria-label="{caption}">'
            f'{drawn}</svg><figcaption>{caption}</figcaption></figure>')


def experiment(figure, index, directory, zh):
    """Pair each report with a local inspection tool. Tables remain readable without JavaScript."""
    where = {"route": 1, "flight": 3, "policy": 1}
    if index != where[figure]:
        return ""

    def tr(en, cn):
        return cn if zh else en

    def slider(label, start, low, high, step):
        return (f'<label>{label} <input type="range" value="{start}" min="{low}" max="{high}" step="{step}">'
                '<output></output></label>')

    controls, data = "", None
    if figure == "route":
        title = tr("Try the steering rule", "试算下一条行走指令")
        controls = slider(tr("Range (m)", "距离（米）"), .20, 0, 1.5, .01)
        controls += slider(tr("Bearing (rad)", "偏角（弧度）"), .10, -1.6, 1.6, .01)
    elif figure == "flight":
        title = tr("Inspect an unloaded Stair 1 run group", "按指令速度查看空载 Stair 1 的结果")
        data = rows(directory, "front-support.csv")
        controls = '<select aria-label="' + tr("Command", "指令速度") + '">' + "".join(
            f'<option value="{i}">{r["command_m_s"]} m/s</option>' for i, r in enumerate(data)) + '</select>'
    elif figure == "policy":
        title = tr("Find a value in the actor input", "查一个输入位置对应的物理量")
        controls = slider(tr("Index", "序号"), 21, 0, 44, 1)
        data = rows(directory, "actor-layout.csv")
    payload = escape(json.dumps(data, separators=(",", ":")), quote=True)
    return (f'<div class="inspect" data-check="{figure}" data-values="{payload}" hidden>'
            f'<strong>{title}</strong>{controls}<div class="result" aria-live="polite"></div></div>')
