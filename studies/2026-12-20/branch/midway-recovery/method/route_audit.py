"""Audit complete runs and the stricter legacy restart-distance check using saved PhysX telemetry."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

BASE = Path(__file__).resolve().parent / "runs"


def distribution(x):
    return np.percentile(x, [0.0, 5.0, 50.0, 95.0, 100.0]).tolist() if len(x) else []


def intervals(x, count):
    a = np.lib.stride_tricks.sliding_window_view(x, count, axis=0).all(-1)
    return np.argmax(a, axis=0) + count if a.any() else -1


def progression(d, steps, done):
    """Account for each lost route once, including missing tread contacts.

    A segment can contain multiple physical flags. Report them together and
    do not infer which caused another from an end-of-segment record.
    """
    eligible = np.ones_like(done, dtype=bool)
    detail = []
    n = 0
    for step, row in zip(steps, d["stages"], strict=True):
        strict = row[:, 17] > 0
        lost = eligible & ~strict
        eligible &= strict
        absent = np.zeros((len(done), 4), dtype=bool)
        if step["label"] not in ("start", "turn"):
            absent = ~d["coverage"][n] & eligible[:, None]
            n += 1
            eligible &= ~absent.any(1)
        detail.append(
            dict(
                stage=step["label"],
                time_s=step["t"],
                failed_gate=int(lost.sum()),
                physical_flags=dict(
                    speed=int((row[lost, 23] > 28.01).sum()),
                    torque=int((row[lost, 24] > 33.501).sum()),
                    body=int(row[lost, 20].sum()),
                    tilt=int(row[lost, 21].sum()),
                    bounds=int(row[lost, 22].sum()),
                ),
                missing_tread=int(absent.any(1).sum()),
                missing_by_foot=absent.sum(0).tolist(),
                remaining=int(eligible.sum()),
            )
        )
    assert n == len(d["coverage"]) and np.array_equal(eligible, done)
    assert len(done) - done.sum() == sum(row["failed_gate"] + row["missing_tread"] for row in detail)
    return detail


def speeds(d, steps, success):
    """Net horizontal velocity in the local flight frame, including pauses."""
    labels = [step["label"] for step in steps]
    segments = [("I.0", "I.14"), ("II.0", "II.14")]
    if "I.-1" in labels:
        segments.insert(0, ("start", "I.-1"))
        segments[1] = ("I.-1", "I.14")
    if "turn" in labels:
        segments[-1] = ("turn", "II.14")
    out = []
    for start, end in segments:
        i, j = labels.index(start), labels.index(end)
        duration = steps[j]["t"] - steps[i]["t"]
        advance = d["stages"][j, success, 0] - d["stages"][i, success, 0]
        out.append(
            dict(
                begin=start,
                end=end,
                elapsed_s=duration,
                advance_m=distribution(advance),
                net_horizontal_m_s=distribution(advance / duration),
            )
        )
    return out


def arrival(d, done):
    """Last instant of the second flight. World -x points up that flight.

    The landing frame is centered on the near edge of the last tread in
    world x. Use the recorded contact point, not an ankle or a foot origin.
    The control test separately requires a continuous 0.40 s hold.
    """
    end = d["holds"][-1]
    assert end.shape[1] == 74
    contact = end[:, 49:61].reshape(-1, 4, 3)
    along = -contact[:, :, 0].astype(float)
    nearest = np.minimum(along, 0.315 - along)
    previous = (d["stages"][-2, :, 17] > 0) & d["coverage"][:-1].all((0, 2))
    lost = previous & ~done
    stable = d["stages"][-1, :, 19]
    assert (stable[done] >= 20).all()
    assert np.isfinite(nearest[done]).all() and (nearest[done] > 0.01999).all()
    close = np.isfinite(nearest) & (nearest <= 0.020)
    return dict(
        eligible=int(previous.sum()),
        failed_last=int(lost.sum()),
        foot_order=["FR", "FL", "RR", "RL"],
        edge_failures=close[lost].sum(0).tolist(),
        failed_rr_edge_distance_mm=distribution(1000 * nearest[lost & close[:, 2], 2]),
        success_min_edge_margin_mm=distribution(1000 * nearest[done].min(1)),
        success_by_foot_mm=[distribution(1000 * v) for v in nearest[done].T],
        at_terminal_tick=True,
    )


def one(d, m, rank):
    i = int(d["ids"][rank])
    z = d["history"][:, rank].astype(float)
    assert len(z) == m["time"] and np.isfinite(z).all()
    stages = m["stages"]
    keys = [s["label"] for s in stages]
    start = stages[0]["level"]
    assert start <= -1
    assert keys == ["start", *[f"I.{k}" for k in range(start + 1, 16)], "turn", *[f"II.{k}" for k in range(15)]]
    begin = 0
    support = z[:, 28:32] > 0
    speed = np.linalg.norm(z[:, 6:9], axis=1)
    spin = np.linalg.norm(z[:, 9:12], axis=1)
    steady = (speed < 0.12) & (spin < 0.55)
    assert not np.any(z[:, [41, 43, 44]] > [5, 0, 0])
    assert z[:, 39].max() <= 28.01 and z[:, 40].max() <= 33.501
    assert z[:, 37].min() > 0 and d["good"][i]
    stops, events, dwell, min_load = [], [], [], []
    for step in stages:
        end = step["tick"]
        label = step["label"]
        level = min(step["level"], 14)
        required = np.clip([level + 1, level + 1, level, level], 0, 14)
        contact = support[begin:end] & (z[begin:end, 32:36] == required)
        if label not in ("turn", "start"):
            for leg in range(4):
                ok = contact[:, leg]
                assert intervals(ok, 3) >= 0
                changes = np.flatnonzero(np.diff(np.r_[False, ok, False]))
                dwell.append(int(np.diff(changes.reshape(-1, 2), axis=1).max()))
        if step["hold"]:
            assert step["hold"] >= 20 and contact[-20:].all() and steady[end - 20 : end].all()
            s = slice(end - 20, end)
            min_load.append(float(z[s, 24:28].min()))
            assert min_load[-1] > 5
            stops.append(
                dict(
                    label=label,
                    at=end * 0.02,
                    duration=float(z[end - 1, 38] * 0.02),
                    levels=required.tolist(),
                    vmax=float(speed[s].max()),
                    spinmax=float(spin[s].max()),
                    min_load=min_load[-1],
                    pitch_deg=float(np.degrees(z[end - 1, 4])),
                    roll_deg=float(np.degrees(z[end - 1, 3])),
                    height=float(z[end - 1, 2]),
                    drift=float(np.linalg.norm(z[end - 1, :3] - z[end - 20, :3])),
                )
            )
        if label in {s[0] for s in m["spans"]}:
            assert level in range(1, 13)
            sign = -1.0 if label.startswith("II.") else 1.0
            advance = sign * (z[end : end + 160, 0] - z[end - 1, 0])
            upper = np.maximum.accumulate(z[end : end + 160, 32:36], axis=0)
            enough = (advance >= 0.63) & (upper >= required + 1).all(1)
            time = intervals(enough, 10)
            segment = z[end : end + 115]
            result = 0 < time <= 115
            if "restart_" + label in d:
                assert bool(d["restart_" + label][i, 0]) == result
            events.append(
                dict(
                    label=label,
                    strict_deadline=bool(result),
                    time=float(time * 0.02) if time > 0 else None,
                    peak_230=float(advance[:115].max()),
                    advance_m=float(advance[114]),
                    peak_speed=float(segment[:, 39].max()),
                    brake_distance=float(sign * (z[end - 1, 0] - z[begin - 1, 0])),
                )
            )
        begin = end
    assert begin == len(z) and min(dwell) >= 3 and len(dwell) == 4 * (30 - start)
    assert d["coverage"][:, i].all()
    traj = [
        dict(
            t=k * 0.02,
            x=float(z[k, 0]),
            y=float(z[k, 1]),
            z=float(z[k, 2]),
            roll=float(np.degrees(z[k, 3])),
            pitch=float(np.degrees(z[k, 4])),
            speed=float(speed[k]),
            w=float(spin[k]),
            jmax=float(z[k, 39]),
            tau=float(z[k, 40]),
            ground=[float(x) for x in z[k, 24:28]],
            touch=[int(x) for x in z[k, 28:32]],
            support=[int(x) for x in z[k, 32:36]],
        )
        for k in range(0, len(z), 2)
    ]
    return dict(
        sample=rank,
        id=i,
        direction=int(d["direction"][i]),
        stages=stops,
        events=events,
        trace=traj,
        all_timed=all(e["strict_deadline"] for e in events),
        shortest_dwell_ticks=min(dwell),
        max_roll_deg=float(np.degrees(abs(z[:, 3]).max())),
        max_speed=float(z[:, 39].max()),
        max_torque=float(z[:, 40].max()),
        max_contact=float(z[:, 41].max()),
        turn=float(np.degrees(d["sweep"][i])),
        arrival=float(z[-1, 2] - z[0, 2]),
        min_hold_load=min(min_load),
    )


def matched_groups(d, spec, done):
    """Report each controller separately and verify the order of the paired starts."""
    if "sweep" not in spec:
        return []
    groups = []
    reference = d["method"] == 0
    success = done & d["timely"]
    slow = d["peak_speed"] <= 21.0
    tight = d["limit_residual"] <= 0.001
    methods = spec.get("extension", [None] * len(spec["sweep"]))
    for index, (changes, knee) in enumerate(zip(spec["sweep"], methods, strict=True)):
        subset = d["method"] == index
        for name in ("noise", "direction"):
            assert np.array_equal(d[name][reference], d[name][subset])
        ok = subset & success
        groups.append(
            dict(
                method=index,
                changes=changes,
                knee_reference=knee,
                n=int(subset.sum()),
                task=int(ok.sum()),
                below_no_load=int((ok & slow).sum()),
                within_mrad=int((ok & tight).sum()),
                both=int((ok & slow & tight).sum()),
                matched_task_table=np.bincount(
                    2 * success[reference].astype(int) + success[subset], minlength=4
                ).tolist(),
                speed=distribution(d["peak_speed"][ok]),
                position=distribution(d["limit_residual"][ok]),
            )
        )
    assert sum(g["task"] for g in groups) == success.sum()
    return groups


def audit(path, save=False):
    d = dict(np.load(path / "course.npz"))
    m = json.loads((path / "result.json").read_text())
    settings = json.loads((path / "settings.json").read_text())
    spec = settings["spec"]
    controller = {}
    if "extension" in spec:
        controller["knee_reference"] = spec["extension"]
        controller["extension_sha256"] = settings["files"]["extension_study"]
        assert settings["files"]["switchback"] == m["evaluator_sha256"]
    library = path / "library.json"
    if library.is_file():
        controller["library_sha256"] = hashlib.sha256(library.read_bytes()).hexdigest()
    if "library" in spec:
        # A confirmation trial must execute the exact frozen controller.
        ref = (BASE / spec["library"]).resolve()
        assert ref.is_relative_to(BASE) and ref.name == "library.json"
        original = json.loads((ref.parent / "settings.json").read_text())
        model = json.loads((ref.parent / "result.json").read_text())
        assert json.loads(library.read_text()) == json.loads(ref.read_text())
        assert m["evaluator_sha256"] == model["evaluator_sha256"] and original["files"] == settings["files"]
        allowed = {"tag", "library", "phases", "seed", "film", "save_at", "first", "noise", "hold", "stops", "track"}
        baseline = {k: v for k, v in original["spec"].items() if k not in allowed}
        assert baseline == {k: v for k, v in spec.items() if k not in allowed}
        controller.update(
            frozen_from=spec["library"],
            same_evaluator_and_schedule=True,
            switchback_sha256=m["evaluator_sha256"],
            model_files=settings["files"],
        )
    done = d["good"] & d["coverage"].all((0, 2))
    assert int(done.sum()) == m["complete"]
    assert m["physx_steps"] == m["time"] * round(0.02 / m["sim_dt"])
    assert m["stages"][-1]["label"] == "II.14" and m["stages"][0]["label"] == "start"
    assert not np.any(d["contact_id"][done] >= 0)
    assert np.all(abs(d["sweep"][done] - np.pi) < np.deg2rad(12))
    stages = []
    for k, step in enumerate(m["stages"]):
        row = d["stages"][k]
        assert step["strict"] == np.count_nonzero(row[:, 17])
        if step["hold"]:
            assert np.all(row[done, 19] >= step["hold"])
        assert np.all(row[done, 17:19] == 1)
        assert np.all(row[done, 20:23] == 0)
        stages.append(dict(**step, t=step["tick"] * 0.02))
    n = len(done)
    saved = []
    for rank, i in enumerate(d["ids"]):
        if not done[i]:
            continue
        sample = one(d, m, rank)
        if rank == 0:
            if (path / "motion.npz").exists():
                frames = np.load(path / "motion.npz")
                assert (frames["ids"] == d["ids"]).all()
                f = frames["frames"][:, rank, 0]
                assert np.allclose(f[:, :3], d["history"][::2, rank, :3], atol=0.0001)
                yaw = np.unwrap(Rotation.from_quat(f[:, 3:7]).as_euler("xyz")[:, 2])
                sample["world_rotation"] = float(np.rad2deg(yaw[-1] - yaw[0]))
                assert abs(abs(sample["world_rotation"]) - 180) < 15
        else:
            del sample["trace"]
        saved.append(sample)
    passed = d["stages"][-1, done]
    # The motor no-load speed is the zero crossing of the torque-speed curve.
    # Keep it visible next to the harder solver limit. Similarly, report
    # position-constraint error at physics rate even for completed courses.
    limits = {
        key: distribution(d[key][done])
        for key in ("limit_residual", "knee_residual", "overrun_fraction", "above_no_load")
        if key in d
    }
    if "limit_residual" in d:
        limits["within_milliradian"] = int((done & (d["limit_residual"] <= 0.001)).sum())
        limits["within_centiradian"] = int((done & (d["limit_residual"] <= 0.01)).sum())
        timely = done & d["timely"]
        rate = d["peak_speed"] <= 21.0
        tight = d["limit_residual"] <= 0.001
        assert np.array_equal(d["peak_speed"], d["stages"][-1, :, 23])
        assert np.isfinite(d["limit_residual"][done]).all()
        limits["on_time_screen"] = dict(
            total=int(timely.sum()),
            speed_at_most_21=int((timely & rate).sum()),
            position_within_mrad=int((timely & tight).sum()),
            both=int((timely & rate & tight).sum()),
            both_ids=np.flatnonzero(timely & rate & tight).tolist(),
            speed_and_zero_detected_overshoot=int((timely & rate & (d["limit_residual"] == 0)).sum()),
        )
    if "tracking" in d:
        count, speed, sliding, total, front, pitch, missed, ticks = d["tracking"][done].T
        assert (count > 0).all() and (total > 0).all() and (ticks > 0).all()
        limits.update(
            tangent_m_s=distribution(speed / count),
            tangent_above_point1=distribution(sliding / count),
            front_support_share=distribution(front / total),
            pitch_deg=distribution(np.rad2deg(pitch)),
            without_valid_foot=distribution(missed / ticks),
        )
    assert int((done & d["timely"]).sum()) == m.get("timely_complete", 0) or not m.get("spans")
    by_side = [
        dict(turn=s, total=int((d["direction"] == s).sum()), passed=int((done & (d["direction"] == s)).sum()))
        for s in (1, -1)
    ]
    diagnostics = []
    for name in m.get("timed_stops", []):
        a = d["restart_" + name][done]
        diagnostics.append(
            dict(
                name=name,
                hit=int(a[:, 0].sum()),
                n=int(done.sum()),
                distance=distribution(a[:, 1]),
                time=distribution(a[a[:, 0] > 0, 2]),
            )
        )
    result = dict(
        run=str(path.relative_to(BASE)),
        seed=spec["seed"],
        dt=m["sim_dt"],
        n=n,
        duration=m["duration"],
        complete=int(done.sum()),
        stages=stages,
        controller=controller,
        matched_groups=matched_groups(d, spec, done),
        by_side=by_side,
        stops=diagnostics,
        limits=limits,
        timely=m.get("timely_complete"),
        strict=m["strict"],
        progression=progression(d, stages, done),
        speeds=speeds(d, stages, done & d["timely"]),
        arrival=arrival(d, done) if "holds" in d and d["holds"].shape[-1:] == (74,) and stages[-1]["hold"] else None,
        deadline_misses_among_completions=int((done & ~d["timely"]).sum()),
        samples=saved,
        roll_deg=distribution(np.degrees(d["max_roll"][done])),
        speed=distribution(passed[:, 23]),
        torque=distribution(passed[:, 24]),
        angle=distribution(np.degrees(d["sweep"][done])),
        clipped=distribution(d["clip"][done]),
        duration_s=m["duration"],
        deployment_ready=False,
    )
    if save:
        (path / "audit.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+")
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    for trial in args.files:
        folder = (BASE / trial).resolve()
        assert folder.is_relative_to(BASE)
        result = audit(folder, args.save)
        print(trial, {k: v for k, v in result.items() if k in ("complete", "timely", "by_side", "duration_s", "stops")})
        if result["samples"]:
            print("Example", {k: v for k, v in result["samples"][0].items() if k not in ("trace", "stages")})
