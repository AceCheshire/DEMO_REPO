"""Recount key D1 results from the included CSVs. Uses only the Python standard library.

Run python3 -B verify_results.py or add --zh for Chinese output. The script reads local data only.
It checks summaries and stored measurements. It cannot validate missing simulator state or certify a robot.
"""

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean


ROOT = Path(__file__).resolve().parent


def rows(relative):
    with (ROOT / relative).open(encoding="utf-8", newline="") as stream:
        result = list(csv.DictReader(stream))
    if not result or any(None in r or None in r.values() for r in result):
        raise ValueError(f"Empty or malformed table {relative}")
    return result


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


def basics(zh):
    joints = rows("model/joints.csv")
    check([int(j["action_1based"]) for j in joints], list(range(1, 13)), "D1 actions")
    projected = [j["joint"] for j in joints if abs(float(j["initial_rad"]) - float(j["recorded_rad"])) > 1e-7]
    check(projected, [f"{leg}_ABAD_JOINT" for leg in ("FR", "FL", "RR")], "projected angles")
    for joint in joints:
        low, high = float(joint["min_rad"]), float(joint["max_rad"])
        expected = min(high, max(low, float(joint["recorded_rad"])))
        check(round(float(joint["initial_rad"]), 7), round(expected, 7), joint["joint"])
    print("D1 关节数与初态修正数" if zh else "D1 joints and projected angles", len(joints), len(projected))

    trials = rows("standup/trials.csv")
    check(len(trials), 40, "Stand & Approach trials")
    for workflow in ("stand", "stair"):
        for update in ("10000", "20000"):
            batch = [r for r in trials if r["workflow"] == workflow and r["updates"] == update]
            check(sorted(int(r["seed"]) for r in batch), list(range(43, 53)), "Stand & Approach seeds")
            check((total(batch, "prerequisite"), total(batch, "success")), (10, 0),
                  "Stand & Approach first and final checks")
    approach = [r for r in trials if r["workflow"] == "stand" and r["updates"] == "20000"]
    gap = min(float(r["shortfall_to_approach_goal_or_first_face_mm"]) for r in approach)
    check(gap, 9.81, "closest approach in mm")
    print(
        "起身与接近楼梯 · 站稳 10/10，定点停稳 0/10，最小差距" if zh
        else "Stand & Approach · stand 10/10, approach stop 0/10, closest gap",
        gap,
        "mm",
    )

    history = rows("climb/development.csv")
    check(len(history), 67, "Climb & Stop development reviews")
    first = min(int(r["updates"]) for r in history if int(r["landings"]))
    check(first, 7680, "first recorded stop")
    selected, last = sorted(
        by(rows("climb/trials.csv"), "ascent_update").values(), key=lambda a: int(a[0]["ascent_update"])
    )
    check([i["seed"] for i in selected], [i["seed"] for i in last], "Climb & Stop paired starts")
    passes = [r for r in selected if int(r["success"])]
    speed = mean(float(r["ascent_if_success_m_s"]) for r in passes)
    check((len(selected), len(passes), total(last, "success"), round(speed, 3)), (20, 18, 16, 1.122),
          "Climb & Stop controlled stops")
    print(
        "登阶与停稳 · 选定 / 末次，选定策略成功均速" if zh
        else "Climb & Stop · selected / last, selected mean on success",
        f"{len(passes)}/20 vs {total(last, 'success')}/20 · {speed:.3f} m/s",
    )


def pilots(zh):
    # Each pair has one candidate and one matched frozen controller on the same start.
    settings = [
        ("speed", "提速", (658, 654, 800), (16, 17)),
        ("balance", "固定偏载", (794, 790, 1200), (11, 13)),
        ("basket-bottle", "篮中的水瓶", (7, 12, 200), (0, 2)),
    ]
    for key, label, expected, final in settings:
        prefix = f"branch/{key}/"
        reviews = rows(prefix + "reviews.csv")
        pairs = rows(prefix + "paired.csv")
        blocks = by(pairs, "total_PPO_spent")
        stair = [r for r in reviews if r["stage"] == "stair"]
        check(len(blocks), len(stair), f"{key} blocks")
        for review in stair:
            batch = blocks[review["total_PPO_spent"]]
            check((len(batch), len({r["seed"] for r in batch})), (20, 20), f"{key} starts")
            for field, count in (("candidate_success", "successes"), ("frozen_success", "frozen_successes")):
                check(total(batch, field), int(review[count]), key + field)
        full = [r for r in pairs if float(r["riser_cm"]) == 15]
        scores = total(full, "candidate_success"), total(full, "frozen_success"), len(full)
        check(scores, expected, f"{key} 15 cm totals")
        newest = blocks["12000"]
        last = total(newest, "candidate_success"), total(newest, "frozen_success")
        check(last, final, f"{key} final")
        print(
            label if zh else key,
            "· 15 cm ·",
            f"{scores[0]} vs {scores[1]} / {scores[2]}",
            "· 末轮" if zh else "· final",
            f"{last[0]} vs {last[1]} / 20",
        )
        if key == "basket-bottle":
            funnel = Counter(r["candidate_outcome"] for r in full)
            check([funnel[k] for k in ("no_stop", "lost", "unsettled", "settled")], [94, 83, 16, 7], key)
            print(
                "  停稳、带瓶、送达" if zh else "  Stops, with bottle, delivered",
                len(full) - funnel["no_stop"],
                funnel["unsettled"] + funnel["settled"],
                funnel["settled"],
            )

    candidates = [
        r for r in rows("branch/speed/motor-phases.csv") if r["total_PPO_spent"] == "12000" and r["arm"] == "candidate"
    ]
    climb = next(r for r in candidates if r["phase"] == "climb")
    check((int(climb["clipped_ticks"]), int(climb["ticks"])), (11437, 12121), "speed clipped ascent ticks")
    print(
        "全程与登阶限幅占比" if zh else "All ticks and climbing ticks with torque clipping",
        f"{total(candidates, 'clipped_ticks') / total(candidates, 'ticks'):.2%}",
        f"{int(climb['clipped_ticks']) / int(climb['ticks']):.2%}",
    )


def recovery(zh):
    base = "branch/midway-recovery/"
    flights = rows(base + "routes.csv")
    check(len(flights), 3584, "all recorded route slots")
    video = rows(base + "route-188.csv")
    check((len(video), float(video[-1]["time_s"])), (1644, 65.72), "route frames")
    interruption = rows(base + "sudden-stop-122066.csv")
    check([float(row["time_s"]) for row in interruption], [i / 50 for i in range(205)], "sudden-stop frames")
    forward = [float(row["base_x_m"]) for row in interruption]
    check(round(forward[90] - forward[0], 3), 0.401, "forward displacement at restart")
    check(round(forward[-1] - forward[90], 2), 2.09, "restart displacement in the last frame")
    main = [r for r in flights if r["batch"] in {"A", "B"}]
    adjusted = [r for r in flights if r["batch"] == "adjusted"]
    for r in flights:
        strict = (
            bool(int(r["complete"]))
            and float(r["max_joint_rad_s"]) <= 21
            and float(r["max_position_excess_rad"]) <= 0.001
        )
        check(int(strict), int(r["both_screens_and_complete"]), "route thresholds")
    for batch, reference in ((main, (1024, 954, 0)), (adjusted, (512, 304, 233))):
        stats = (len(batch), total(batch, "complete"), total(batch, "both_screens_and_complete"))
        check(stats, reference, "recovery")
        print(
            "全程与附加检查" if zh else "Route completions and extra screens",
            f"{stats[1]}/{stats[0]} · {stats[2]}/{stats[0]}",
        )
    plans = [
        r
        for r in rows(base + "restart-plans.csv")
        if r["method"] == "anneal" and float(r["solve_ms"]) == 5 and float(r["test_ms"]) == 5
    ]
    check(
        (total(plans, "replays"), total(plans, "stops"), total(plans, "stops_under_speed")),
        (64, 19, 0),
        "annealed plans",
    )
    for step, batch in by(rows(base + "exchanges.csv"), "test_ms").items():
        own = total(batch, "early_pose_early_plan") + total(batch, "late_pose_late_plan")
        other = total(batch, "early_pose_late_plan") + total(batch, "late_pose_early_plan")
        check((own, other, len(batch)), (51 if float(step) == 2.5 else 3, 0, 16), "plan exchange")
        print(step, "ms · 原配与互换" if zh else "ms · matched vs exchanged", f"{own} vs {other} / 256")


def water(zh):
    base = "branch/load-info-sufficiency/"
    pairs = rows(base + "pairs.csv")
    margins = by(rows(base + "foot-margins.csv"), "pair_id")
    check(len(pairs), 768, "paired histories")
    check(set(margins), {str(i) for i in range(768)}, "margin IDs")
    for p in pairs:
        tests = margins[p["pair_id"]]
        check(sorted(float(t["physics_ms"]) for t in tests), [2.5, 5.0], "pair resolutions")
        check(min(int(t["immediate_step_precise"]) for t in tests), int(p["immediate_with_memory"]), "informed step")
        for t in tests:
            # The bound is a necessary condition for a shared foot. Its converse does not prove feasibility.
            worst = [max(float(t[f"K{case}_{foot}_Nms"]) for case in (1, 2)) for foot in ("FR", "FL", "RR", "RL")]
            if int(p["excluded_with_overlap"]):
                check(min(worst) > 0.0001, True, "mechanical exclusion")
            if int(p["also_informed"]):
                for case in (1, 2):
                    foot = t[f"selected_{case}"]
                    check(float(t[f"K{case}_{foot}_Nms"]) <= 0.0001, True, "selected foot")
                check(
                    float(t["terminal_Nms_max"]) <= 0.04
                    and float(t["mean_drift_m_max"]) <= 0.00075
                    and float(t["reserve_Nm_min"]) >= 0.50,
                    True,
                    "release limits",
                )
    columns = [
        "excluded_with_overlap",
        "also_informed",
        "also_both_velocity_tests",
        "immediate_with_memory",
        "wait_40ms_and_read",
        "prepare_80ms_fixed",
        "prepared_after_initial_conflict",
    ]
    values = [total(pairs, col) for col in columns]
    check(values, [712, 329, 328, 357, 366, 427, 411], "paired water outcomes")
    sensitivity = rows(base + "sensitivity.csv")
    check([int(r["percent"]) for r in sensitivity], list(range(101)), "precision ranges")
    check((int(sensitivity[20]["informed"]), int(sensitivity[20]["mechanism"])), (248, 0), "20% sensitivity")
    print(
        "晃水 · 排除共同脚、分别成功、两项速度检验" if zh else "Water · excluded, informed, both diagnostics",
        *values[:3],
    )
    print("记忆、等 40 毫秒、调整 80 毫秒" if zh else "Memory, wait 40 ms, prepare 80 ms", *values[3:6])


def main():
    spec = argparse.ArgumentParser(description=__doc__)
    spec.add_argument("--zh", action="store_true", help="Print the report in Chinese.")
    zh = spec.parse_args().zh
    basics(zh)
    pilots(zh)
    recovery(zh)
    water(zh)
    print("汇总核对通过。结果仅适用于仿真。" if zh else "Summary checks passed. All results are simulated.")


if __name__ == "__main__":
    main()
