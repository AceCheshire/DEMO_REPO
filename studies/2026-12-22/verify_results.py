"""Recount the D1 stair recovery experiments with the Python standard library.

Run python3 -B verify_results.py or add --zh for Chinese output.
The checks read the local tables and require no simulator or trained policy.
"""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import median


ROOT = Path(__file__).resolve().parent


def records(relative):
    """Stream the large comparison tables so only the selected starts stay in memory."""
    with (ROOT / relative).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        count = 0
        for count, row in enumerate(reader, 1):
            if None in row or None in row.values():
                raise ValueError(f"Malformed row {count} in {relative}")
            yield row
        if not count:
            raise ValueError(f"Empty table {relative}")


def rows(relative):
    return list(records(relative))


def check(actual, expected, metric):
    if actual != expected:
        raise ValueError(f"{metric} = {actual}, expected {expected}")


def total(records, field):
    return sum(int(item[field]) for item in records)


def by(records, field):
    groups = defaultdict(list)
    for record in records:
        groups[record[field]].append(record)
    return groups


def unexpected_stops(zh):
    poses = rows("stop-poses.csv")
    check((len(poses), len({r["env"] for r in poses}), total(poses, "both_held")), (512, 512, 506), "paired cues")
    held = [r for r in poses if int(r["both_held"])]
    check(sum(int(r["surprise_feet_below_support_test_at_cue"]) > 0 for r in held), 385, "feet without support")
    for name, travel, quiet, bounded, early in (
        ("planned", 3.0, 0.54, 504, 504),
        ("surprise", 15.7, 0.92, 299, 319),
    ):
        distance = median(float(r[name + "_peak_travel_m"]) for r in held)
        time = median(float(r[name + "_quiet_confirmed_by_s"]) for r in held)
        check((round(distance * 100, 1), time), (travel, quiet), name + " median cm and seconds")
        landed = [r for r in poses if int(r[name + "_finish"])]
        under_limit = sum(float(r[name + "_peak_travel_m"]) <= 0.20 for r in landed)
        by_one = sum(float(r[name + "_quiet_confirmed_by_s"]) <= 1 for r in landed)
        check((len(landed), under_limit, by_one), (504, bounded, early), name + " first landing")
    offset = median(float(r["base_delta_mm"]) for r in held)
    check(round(offset, 2), 0.17, "median base separation in mm")
    print(
        "第一平台 · 预定与临时叫停" if zh else "First landing · planned vs unexpected",
        "504 vs 504 / 512 · 20 cm → 504 vs 299",
    )

    # Synthetic pose changes and restored holds diagnose the restart in isolation.
    pose_cases = defaultdict(list)
    for r in records("stop-geometry.csv"):
        if r["batch"] == "poseFactors":
            pose_cases[float(r["physics_step_s"]), r["intervention"]].append(r)
    for step in (0.005, 0.0025):
        for edit, successes in (({}, 128), ({"shift_mm": 60}, 0), ({"width_mm": 100}, 0)):
            trial = pose_cases[step, json.dumps(edit)]
            check((len(trial), total(trial, "restart")), (128, successes), f"pose change {step} {edit}")
    fast = [r for r in rows("stop-velocity.csv") if r["bank"] != "interrupt02/planned7"]
    check((len(fast), total(fast, "oldZero_r1"), total(fast, "oldZero_r2")), (744, 0, 0), "fast holds at rest")

    methods = by(rows("stop-branches.csv"), "method")
    common = {r["seed"] for r in methods["direct"]}
    check(len(common), 128, "matched fast holds")
    for method, expected in (("direct", 0), ("speed", 0), ("angles", 0), ("recall", 0), ("adjusted", 114)):
        group = methods[method]
        check({r["seed"] for r in group}, common, method + " holds")
        check((len(group), total(group, "restart")), (128, expected), method + " restart")
    print(
        "快爬停姿 · 直接、渐增速度、回位、反馈" if zh else "Fast holds · direct, ramp, return, feedback",
        "0, 0, 0, 114 / 128",
    )
    handover = [r for r in rows("stop-handover.csv") if r["batch"] == "handoverCheck"]
    for kind, time, outcome in (("hybrid", 2.28, (128, 113, 0)), ("feedback", 0, (128, 114, 111))):
        subset = [r for r in handover if r["kind"] == kind and float(r["transfer_start_s"] or 0) == time]
        check((len(subset), total(subset, "restart"), total(subset, "strict_landing")), outcome, "return to PPO")
    cues = rows("stop-cues.csv")
    check((len(cues), total(cues, "issued"), total(cues, "strict")), (1024, 909, 624), "position cues")
    live = rows("stop-live.csv")
    counts = tuple(total(live, key) for key in ("issued", "qualified", "restarted", "strict"))
    check((len(live), *counts), (1536, 1395, 1122, 1014, 980), "continuous approach")
    print("从起身到第一平台 · 全部出发" if zh else "Stand-up to first landing · all starts", "980/1,536")


def matched_restarts(zh):
    """Count intersections on the same starts, keeping failures before the first cue."""
    settings = json.loads((ROOT / "stop-settings.json").read_text(encoding="utf-8"))
    check((settings["deployment_ready"], settings["ppo_updates"]), (False, 0), "simulation scope")
    final = settings["final_comparison"]
    check(final["parameters"]["aimFaster"]["wait_ticks"], [19, 5], "first two pauses")
    ms5, ms25 = "interrupt09", "interrupt08"
    cases = defaultdict(dict)
    braking = defaultdict(list)
    restart_times = defaultdict(dict)
    starts = {}
    for r in records("stop-options.csv"):
        if r["source"] == "interrupt05" and r["batch"] in ("alwaysPlace", "simpleReturn"):
            braking[r["batch"]].append(r)
        spec = final["runs"].get(r["source"] + "/" + r["batch"])
        if spec is None:
            continue
        key = int(r["rng_seed"]), int(r["env"])
        family = spec["method"], r["source"]
        check(key[0], spec["seed"], "seed")
        check(float(r["physics_step_s"]), spec["physics_dt"], "physics step")
        waits = [round(float(r[tag + "_wait_s"]) / settings["control_dt"], 6) for tag in ("first", "second")]
        check(waits, final["parameters"][spec["method"]]["wait_ticks"], "waits")
        cue = tuple(r[k] for k in ("direction", "first_phase", "first_cue_tread", "second_phase", "second_cue_tread"))
        check(cue, starts.setdefault(key, cue), "paired turn and cues")
        check(key in cases[family], False, "duplicate start")
        finish = bool(int(r["full_pass"]))
        joint = finish and float(r["peak_rad_s"]) <= 21 and float(r["position_excess_rad"]) <= 0.001
        check(int(joint), int(r["extra_joint_pass"]), "joint checks")
        latest = max(float(r[k + "_restart_s"]) for k in ("first", "second")) if finish else None
        travel = max(float(r[k + "_max_travel_m"]) for k in ("first", "second")) if finish else None
        cases[family][key] = finish, joint, joint and latest <= 2.26, joint and travel <= 0.20
        if joint:
            restart_times[family][key] = latest

    for name, expected in (("alwaysPlace", (512, 480, 169)), ("simpleReturn", (512, 442, 270))):
        finished = [r for r in braking[name] if int(r["full_pass"])]
        bounded = sum(max(float(r[tag + "_max_travel_m"]) for tag in ("first", "second")) <= 0.20
                      for r in finished)
        check((len(braking[name]), len(finished), bounded), expected, name + " braking")

    primary = rows("stop-routes.csv")
    check((len(primary), total(primary, "full_pass")), (1024, 955), "original 5 ms result")
    check(sum(float(r["peak_rad_s"]) > 21 for r in primary if int(r["full_pass"])), 955, "joint speeds")
    pairs = []
    seen = set()
    for r in records("stop-physics.csv"):
        if r["left"].startswith("interrupt03/confirmRoute"):
            pairs.append(r)
        if r["left"] not in final["runs"]:
            continue
        key = int(r["rng_seed"]), int(r["env_or_fast_seed"])
        for side in ("left", "right"):
            run = r[side]
            family = final["runs"][run]["method"], run.split("/")[0]
            check((family, key) in seen, False, "duplicate paired outcome")
            seen.add((family, key))
            outcome = int(r[side + "_full_pass"]), int(r[side + "_joint_screen"])
            check(outcome, cases[family][key][:2], "paired outcome vs trial table")
    check((len(pairs), total(pairs, "left_full_pass"), total(pairs, "right_full_pass")), (1024, 955, 562), "replays")
    check(total(pairs, "left_joint_screen"), 0, "original 5 ms extra checks")
    print("原方案 · 5 与 2.5 毫秒" if zh else "Earlier routine · 5 and 2.5 ms", "955 vs 562 / 1,024")

    check(len(starts), 1024, "final distinct starts")
    check(len(seen), 3 * 2 * len(starts), "all final replays paired")
    intersections = {}
    slowest = {}
    for method, expected in (
        ("aimControl", (669, 596, 11, 200)),
        ("aimChange", (675, 601, 24, 216)),
        ("aimFaster", (672, 594, 434, 223)),
    ):
        a, b = cases[method, ms5], cases[method, ms25]
        check(a.keys() == b.keys() == starts.keys(), True, method + " paired IDs")
        intersections[method] = tuple(sum(a[k][i] and b[k][i] for k in starts) for i in range(4))
        check(intersections[method], expected, method + " intersections")
        left, right = restart_times[method, ms5], restart_times[method, ms25]
        slowest[method] = {k: max(left[k], right[k]) for k in left.keys() & right.keys()}
    reference, shorter = slowest["aimControl"], slowest["aimFaster"]
    overlap = reference.keys() & shorter.keys()
    saved = median(reference[k] - shorter[k] for k in overlap)
    check((len(overlap), round(saved, 3)), (400, 0.02), "paired change in restart time")
    check(sum(t == 2.26 for t in shorter.values()), 420, "exactly at 2.26 s")
    check(sum(t <= 2.24 for t in shorter.values()), 14, "by 2.24 s")
    print(
        "双段临时叫停 · 完程、加严关节、再限时或再限距"
        if zh
        else "Unexpected stops · route, joints, also early or also ≤20 cm"
    )
    for label, group, expected in (
        ("  5 ms", ms5, (883, 793, 663, 290)),
        ("  2.5 ms", ms25, (779, 777, 671, 289)),
    ):
        cohort = cases["aimFaster", group]
        values = tuple(map(sum, zip(*cohort.values())))
        check(values, expected, label)
        print(label, *values)
    print("  两遍均通过" if zh else "  Both", *intersections["aimFaster"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zh", action="store_true", help="print the summary in Chinese")
    args = parser.parse_args()
    unexpected_stops(args.zh)
    matched_restarts(args.zh)


if __name__ == "__main__":
    main()
