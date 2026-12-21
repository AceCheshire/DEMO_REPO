"""Independent state, geometry and endpoint checks for the sudden-stop study. CPU, read-only by default."""

from pathlib import Path
from xml.etree import ElementTree
import hashlib
import json
import time
import numpy as np
from scipy.spatial.transform import Rotation

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs"
DEV = RUNS / "interrupt02"
MODEL = HERE.parent / "model" / "edu_description"
LEGS = ("FR", "FL", "RR", "RL")
LOCAL_INDEX = np.array([1, 0, 2, 3])


def read(path):
    return json.loads(path.read_text())


def joints(state):
    return state[:, 13:25].reshape(-1, 3, 4).transpose(0, 2, 1)[:, LOCAL_INDEX]


def leg_dimensions():
    robot = ElementTree.parse(MODEL / "urdf/edu.urdf")

    def origins(name):
        return np.stack(
            [
                np.fromstring(robot.find(f"./joint[@name='{leg}_{name}_JOINT']/origin").get("xyz"), sep=" ")
                for leg in LEGS
            ]
        )

    angles = [robot.find(f"./joint[@name='{leg}_{j}_JOINT']/limit") for leg in LEGS for j in ("ABAD", "HIP", "KNEE")]
    limits = np.array([[float(e.get("lower")), float(e.get("upper"))] for e in angles]).reshape(4, 3, 2)
    offset = origins("HIP")[:, 1]
    xk = origins("KNEE")[:, 2]
    xf = origins("FOOT")[:, 2]
    assert np.all(xk < 0) and np.all(xf < 0)
    return origins("ABAD"), offset, xk, xf, limits


def feet(state):
    shoulder, offset, xk, xf, _ = leg_dimensions()
    abad, hip, knee = joints(state).transpose(2, 0, 1)
    x = xk * np.sin(hip) + xf * np.sin(hip + knee)
    z = xk * np.cos(hip) + xf * np.cos(hip + knee)
    local = shoulder + np.stack(
        [x, offset * np.cos(abad) - z * np.sin(abad), offset * np.sin(abad) + z * np.cos(abad)], 2
    )
    rot = Rotation.from_quat(state[:, 3:7]).as_matrix()
    return state[:, None, :3] + np.einsum("bij,bkj->bki", rot, local)


def pose_intervention(state, level, cases):
    """Reset-only diagnostic on treads 7 and 8. Return a validity mask before any simulation.

    Keep all four measured foot heights. Solve for the knee-bent branch of the
    EDU leg. Refuse a start if any foot center is outside the support window,
    a joint would exceed its URDF limits, or the inverse is inexact.
    """
    s = np.asarray(state, dtype=np.float64).copy()
    level = np.asarray(level)
    assert s.shape == (len(cases), 37) and level.shape == (len(cases), 4)
    assert (level == [8, 8, 7, 7]).all()
    target = feet(s)
    rpy = Rotation.from_quat(s[:, 3:7]).as_euler("xyz")
    for i, opt in enumerate(cases):
        assert set(opt) <= {
            "shift_mm",
            "width_mm",
            "pitch_deg",
            "height_mm",
            "heading_deg",
            "front_mm",
            "rear_gap_mm",
            "front_gap_mm",
            "restore",
            "pattern",
        }
        if "restore" in opt or "pattern" in opt:
            assert set(opt) <= {"restore", "pattern"}
            groups = opt.get("restore", ["depth", "span", "attitude", "height", "center"])
            assert set(groups) <= {"depth", "span", "attitude", "height", "center"}
            # Rounded medians from 506 scheduled holds. None of these
            # settings depend on success in the next stride.
            if "depth" in groups:
                s[i, 0] = 7 * 0.315 - 0.035
                target[i, :, 0] = (level[i] - 1) * 0.315 + [0.072, 0.072, 0.080, 0.080]
            if "center" in groups:
                target[i, :, 1] -= s[i, 1]
                s[i, 1] = 0.0
            if "span" in groups:
                target[i, :, 1] = s[i, 1] + np.array([-0.1615, 0.1615, -0.145, 0.145])
            if "height" in groups:
                s[i, 2] = 7.5 * 0.15 + 0.332
            if "attitude" in groups:
                rpy[i] = [0.0, -np.deg2rad(19.1), 0.0]
            if "pattern" in opt:
                # Compare a symmetric stance to the small asymmetries in the
                # measured planned holds. Keep the four contact heights of
                # the source fast stop and the same base translation.
                assert set(groups) == {"depth", "span", "attitude", "height", "center"}
                vary = opt["pattern"]
                assert set(vary) <= {"front_x", "rear_x", "front_y", "rear_y", "rotation"}
                if "front_x" in vary:
                    target[i, :2, 0] = 7 * 0.315 + np.array([0.07842, 0.06604])
                if "rear_x" in vary:
                    target[i, 2:, 0] = 6 * 0.315 + np.array([0.06235, 0.09843])
                if "front_y" in vary:
                    target[i, :2, 1] = [-0.16423, 0.15829]
                if "rear_y" in vary:
                    target[i, 2:, 1] = [-0.16257, 0.12711]
                if "rotation" in vary:
                    rpy[i] = np.deg2rad([-0.86965, -19.09556, 0.61968])
        else:
            dx = opt.get("shift_mm", 0) / 1000.0
            s[i, 0] += dx
            target[i, :, 0] += dx
            target[i, :2, 0] += opt.get("front_mm", 0) / 1000.0
            target[i, :2, 1] += np.array([-1.0, 1.0]) * opt.get("width_mm", 0) / 2000.0
            # Set the left-minus-right tread depth of one pair without
            # changing its mean depth, its width or any body coordinate.
            for key, pair in (("front_gap_mm", slice(0, 2)), ("rear_gap_mm", slice(2, 4))):
                if key in opt:
                    mid = target[i, pair, 0].mean()
                    target[i, pair, 0] = mid + np.array([-1.0, 1.0]) * opt[key] / 2000.0
            rpy[i, 1] -= np.deg2rad(opt.get("pitch_deg", 0))
            rpy[i, 2] += np.deg2rad(opt.get("heading_deg", 0))
            s[i, 2] += opt.get("height_mm", 0) / 1000.0
    rotation = Rotation.from_euler("xyz", rpy)
    s[:, 3:7] = rotation.as_quat()
    s[:, 7:13] = s[:, 25:37] = 0
    shoulder, off, upper, lower, limits = leg_dimensions()
    x, y, z = ((target - s[:, None, :3]) @ rotation.as_matrix() - shoulder).transpose(2, 0, 1)
    square = y * y + z * z - off * off
    planar = -np.sqrt(np.maximum(0, square))
    a = np.arctan2(z, y) - np.arctan2(planar, off)
    a = (a + np.pi) % (2 * np.pi) - np.pi
    c = (x * x + square - upper**2 - lower**2) / (2 * upper * lower)
    k = -np.arccos(c.clip(-1, 1))
    h = np.arctan2(-x, -planar) - np.arctan2(-lower * np.sin(k), -upper - lower * c)
    q = np.stack((a, h, k), axis=2)
    s[:, 13:25] = q[:, np.argsort(LOCAL_INDEX)].transpose(0, 2, 1).reshape(-1, 12)
    s = s.astype(np.float32)
    error = np.linalg.norm(feet(s) - target, axis=-1).max(1)
    depth = target[:, :, 0] - (level - 1) * 0.315
    height = target[:, :, 2] - level * 0.15
    valid = ((square > 0) & (np.abs(c) <= 1) & (depth > 0.035) & (depth < 0.280)).all(1)
    valid &= ((height > 0.025) & (height < 0.045)).all(1)
    valid &= ((joints(s) >= limits[:, :, 0]) & (joints(s) <= limits[:, :, 1])).all((1, 2))
    valid &= np.isfinite(s).all(1) & (error < 1e-5)
    return s, valid, error


def profile(state, level, points, force):
    xyz = feet(state)
    on = xyz[:, :, 0] - (level - 1) * 0.315
    side = np.rad2deg(Rotation.from_quat(state[:, 3:7]).as_euler("xyz"))
    height = state[:, 2] - 0.15 * level.mean(1)
    force = force[:, :, 2]
    extra = points - xyz
    data = dict(
        base_offset_mm=(state[:, 0] - (level[:, 0] - 1) * 0.315) * 1000,
        abs_y_mm=np.abs(state[:, 1]) * 1000,
        base_height_mm=height * 1000,
        roll=side[:, 0],
        nose_up=-side[:, 1],
        yaw=side[:, 2],
        abs_yaw=np.abs(side[:, 2]),
        front_depth_mm=on[:, :2].mean(1) * 1000,
        rear_depth_mm=on[:, 2:].mean(1) * 1000,
        front_mismatch_mm=np.abs(on[:, 0] - on[:, 1]) * 1000,
        rear_mismatch_mm=np.abs(on[:, 2] - on[:, 3]) * 1000,
        front_span_mm=np.abs(xyz[:, 1, 1] - xyz[:, 0, 1]) * 1000,
        rear_span_mm=np.abs(xyz[:, 3, 1] - xyz[:, 2, 1]) * 1000,
        front_share=100 * force[:, :2].sum(1) / force.sum(1),
        max_speed_q=np.abs(state[:, 25:37]).max(1),
        body_speed_mm_s=np.linalg.norm(state[:, 7:10], axis=1) * 1000,
        spin=np.linalg.norm(state[:, 10:13], axis=1),
        min_clearance_mm=(0.315 - on).min(1) * 1000,
        force_min=force.min(1),
        max_sensor_gap=np.linalg.norm(extra, axis=2).max(1) * 1000,
        point_depth_mm=(points[:, :2, 0] - (level[:, :2] - 1) * 0.315).mean(1) * 1000,
    )
    quant = {k: np.percentile(x, [25, 50, 75]).round(4).tolist() for k, x in data.items()}
    return dict(
        n=len(state),
        metrics=quant,
        suspect=int((data["max_sensor_gap"] > 50).sum()),
        foot_depth=np.median(on, 0).tolist(),
        state_median=np.median(state, axis=0).tolist(),
        joint_median=np.median(joints(state), 0).tolist(),
    )


def profiles():
    a = np.load(DEV / "planned7/course.npz")
    ok = a["good"] & a["coverage"].all((0, 2))
    z = a["holds"][-1, ok]
    assert np.allclose(joints(z), z[:, 37:49].reshape(-1, 4, 3))
    planned = profile(
        z[:, :37], np.tile([8, 8, 7, 7], (len(z), 1)), z[:, 49:61].reshape(-1, 4, 3), z[:, 61:73].reshape(-1, 4, 3)
    )
    assert np.allclose(feet(a["holds"][-1, a["ids"], :37]), a["history"][-1, :, 12:24].reshape(-1, 4, 3), atol=0.0001)
    b = np.load(DEV / "brake64/states.npz")
    result = dict(planned=planned)
    for name in ("all", "first", "bounded"):
        chosen = np.flatnonzero(b["braking"][:, 0] > 0)
        if name == "first":
            chosen = chosen[np.unique(b["seed"][chosen], return_index=True)[1]]
        if name == "bounded":
            chosen = chosen[b["braking"][chosen, 7] <= 28.01]
        assert np.all(b["level"][chosen] == [8, 8, 7, 7])
        assert np.allclose(joints(b["state"][chosen]), b["q"][chosen])
        delta = np.abs(feet(b["state"][chosen]) - b["feet"][chosen])
        assert delta.max() < 0.0001, delta.max()
        result[name] = profile(*(b[k][chosen] for k in ("state", "level", "contact", "force")))
        result[name].update(cues=len(np.unique(b["seed"][chosen])), max_fk_mm=float(delta.max() * 1000))
    return result


def interval(wins, total):
    if not total:
        return [None, None]
    p = wins / total
    z = 1.959963984540054
    s = 1 + z * z / total
    mean = (p + z * z / (2 * total)) / s
    margin = z * np.sqrt(p * (1 - p) / total + z * z / (4 * total**2)) / s
    return [round(100 * (mean - margin), 2), round(100 * (mean + margin), 2)]


def total(path):
    meta = read(path / "result.json")
    a = np.load(path / "outcomes.npz")
    rows = []
    for item in meta["rows"]:
        mask = (a["method"] == item["id"]) & (a["group"] == item["group"])
        assert mask.sum() == item["n"]
        assert np.array_equal(
            a["success"][mask], a["clean"][mask] & (a["peak_qd"][mask] <= 28.01) & (a["peak_tau"][mask] <= 33.501)
        )
        assert np.array_equal(a["complete"], a["success"] & a["land_speed"])
        for key in ["hit", "success", "clean", "landed", "land_speed", "complete", "rigorous"]:
            assert int(a[key][mask].sum()) == item[key]
        rows.append(
            dict(item, originals=len(np.unique(a["seed"][mask])), interval=interval(item["success"], item["n"]))
        )
    return rows


def quantiles(v):
    if not len(v):
        return []
    return np.percentile(v, [0, 5, 25, 50, 75, 95, 100]).round(5).tolist()


def joined(paths, name):
    """Keep the original batch order. A denominator is a start, never a retry or a footfall."""
    packs = [np.load(p / name) for p in paths]
    keys = set.intersection(*(set(x.files) for x in packs))
    both = name == "events.npz"
    data = {}
    for k in keys:
        axis = 1 if both and (k.endswith("footprints") or k.startswith("approach")) else 0
        data[k] = np.concatenate([z[k] for z in packs], axis)
    return data


def course(*names):
    paths = [RUNS / name for name in names]
    records = [read(p / "result.json") for p in paths]
    assert len(set(r["physics_dt"] for r in records)) == 1
    assert len(set(read(p / "settings.json")["spec"]["seed"] for p in paths)) == len(paths)
    for p, meta in zip(paths, records):
        z = np.load(p / "events.npz")
        assert int(z["good"].sum()) == meta["end"]
        for row in meta["rows"]:
            mask = z["group"] == meta["options"].index(row["response"])
            for field in ("eligible", "hold", "assigned", "resumed", "arrived", "finish"):
                key = ("first_" if row["flight"] == 1 else "second_") + field
                assert z[key][mask].sum() == row[field]
    a = joined(paths, "events.npz")
    good = a["good"]
    for h, limit in (("peak_speed", 28.01), ("peak_tau", 33.501), ("peak_contact", 5.0)):
        assert np.isfinite(a[h]).all() and (a[h][good] <= limit).all()
    assert np.all(a["approach0"][:, good])
    two = "second_hold" in a
    if two:
        assert np.all(a["approach1"][:, good])
        # switchback.Course.steer already applies the commanded turn sign.
        assert np.all(np.abs(a["sweep"][good] - np.pi) < np.pi / 15)
    n = len(good)
    result = dict(
        n=n,
        finish=int(good.sum()),
        interval=interval(good.sum(), n),
        dt=records[0]["physics_dt"],
        left=int((good & (a["direction"] > 0)).sum()),
        right=int((good & (a["direction"] < 0)).sum()),
        peak_speed=quantiles(a["peak_speed"][good]),
        peak_tau=quantiles(a["peak_tau"][good]),
        overrun=quantiles(a["residual"][good]),
        within_01=int((good & (a["residual"] <= 0.01)).sum()),
        within_001=int((good & (a["residual"] <= 0.001)).sum()),
        within_21=int((good & (a["peak_speed"] <= 21.0)).sum()),
        conservative=int((good & (a["peak_speed"] <= 21.0) & (a["residual"] <= 0.001)).sum()),
        duration=[m["elapsed_ticks"] * 0.02 for m in records],
    )
    for pre in ("first_", "second_") if two else ("first_",):
        c = {k.removeprefix(pre): v for k, v in a.items() if k.startswith(pre)}
        held = c["assigned"]
        issued = c["eligible"]
        limits = np.concatenate(
            [
                np.full(record["n"], read(path / "settings.json")["spec"].get("release_ticks", 90))
                for path, record in zip(paths, records, strict=True)
            ]
        )
        assert np.all(c["release_tick"] - c["cue_tick"] == limits)
        assert np.all(c["quiet"][held] >= 20)
        assert np.array_equal(c["resumed"], c["when"] > 0)
        assert np.all(c["when"] <= 115)
        assert c["footprints"][:, good].all()
        assert np.all(c["finish"][good] & c["arrived"][good] & c["resumed"][good])
        assert np.all(c["resumed"] <= held) and np.all(held <= issued)
        pose = c["hold_state"][held]
        levels = c["stop"][held, None] + np.array([1, 1, 0, 0])
        assert np.all(levels == c["release_frame"][held, 32:36])
        xyz = feet(pose) if len(pose) else np.empty((0, 4, 3))
        if pre == "second_":
            xyz[:, :, 0] = 4.095 - xyz[:, :, 0]
            xyz[:, :, 1] = 1.55 * a["direction"][held, None] - xyz[:, :, 1]
            xyz[:, :, 2] -= 2.1
        assert np.allclose(xyz, c["feet"][held], atol=0.0001)
        depth = xyz[:, :, 0] - 0.315 * (levels - 1)
        ht = xyz[:, :, 2] - 0.15 * levels
        center = ((depth > 0.035) & (depth < 0.28) & (ht > 0.025) & (ht < 0.045)).all(1)
        interrupted = issued & (c["air"] > 0)
        cue_speed = c["speed"][issued]
        g = c["resumed"]
        row = {
            k: int(c[k].sum())
            for k in ("eligible", "hold", "assigned", "resumed", "arrived", "eventual", "finish")
            if k in c
        }
        row.update(
            during_swing=int(interrupted.sum()),
            swing_success=int((interrupted & g).sum()),
            near_static=int((cue_speed < 0.12).sum()),
            forward=quantiles(c["travel"][held]),
            max_travel=quantiles(c["max_travel"][held]),
            delay=quantiles(c["when"][g] * 0.02),
            cue_speed=quantiles(cue_speed),
            quiet=quantiles(c["quiet"][held] * 0.02),
            adv=quantiles(c["peak"][held]),
            front_mm=quantiles(1000 * depth[:, :2].mean(1)),
            back_mm=quantiles(1000 * depth[:, 2:].mean(1)),
            ht_mm=quantiles(1000 * ht),
            min_force=quantiles(c["force"][held].min(1)),
            independent_centers=int(center.sum()),
            by_tread=[[int((c["stop"] == i).sum()), int(((c["stop"] == i) & g).sum())] for i in range(4, 11)],
        )
        if "foot_center" in c:
            row["full_center"] = int((held & c["foot_center"]).sum())
            row["all_center_winners"] = int((good & c["foot_center"]).sum())
            row["later"] = quantiles(c["later_tick"][c["later_tick"] > 0] * 0.02)
        result[pre[:-1]] = row
    return result


def fast(*names):
    paths = [RUNS / name for name in names]
    b = joined(paths, "states.npz")
    o = joined(paths, "outcomes.npz")
    n = len(b["seed"])
    assert np.all(b["option"] == 0) and len(np.unique(b["seed"])) == n
    for path in paths:
        info = read(path / "result.json")
        assert info["ppo_updates"] == 0 and info["deployment_ready"] is False
        assert info["control_dt"] == 0.02 and info["physics_dt"] == read(paths[0] / "result.json")["physics_dt"]
        assert info["n"] == info["table"][0]["total"]
        config = read(path / "settings.json")["spec"]
        recorded = np.load(path / "states.npz")
        if info["source"] == "live":
            approach = np.load(path / "approach.npz")
            mask = approach["at_cue"]
            assert len(mask) == info["starts"] and int(mask.sum()) == info["n"]
            assert np.array_equal(approach["seed"][mask], recorded["seed"])
            assert np.array_equal(approach["cue"][mask], recorded["cue"])
            assert np.array_equal(approach["memory"][mask], recorded["memory"])
        elif config.get("cues") and config["count"] == "all":
            pool = np.load(RUNS / config["cues"] / "cues.npz")
            name = config["stage"]
            mask = pool[name + "_valid"]
            assert np.array_equal(recorded["seed"], pool["seeds"][mask])
            assert np.array_equal(recorded["cue"], pool[name][mask, :37])
            assert np.array_equal(recorded["memory"], pool[name][mask, 37:])
    assert np.all(np.isfinite(b["state"])) and np.isfinite(o["final"]).all()
    assert np.array_equal(o["resumed"], b["ready"] & o["usable"] & o["success"])
    assert np.array_equal(o["strict"], o["resumed"] & o["land_speed"] & o["cover"])
    ready = b["ready"]
    assert np.all(b["braking"][ready, 3] >= 20)
    assert np.all(b["braking"][ready, 7] <= 28.01)
    assert np.all(b["braking"][ready, 6] <= 33.501)
    if "sustained" in b:
        assert np.all(b["sustained"] <= b["ready"])
    passed = o["resumed"]
    assert np.all(o["peak_qd"][passed] <= 28.01) and np.all(o["peak_tau"][passed] <= 33.501)
    assert not o["hit"][passed].any() and not o["tilt"][passed].any()
    assert ((o["when"][passed] > 0) & (o["when"][passed] <= 115)).all()
    end = o["strict"]
    assert np.all(o["land_time"][end] >= 25)
    live = read(paths[0] / "result.json")
    assert sum(read(path / "result.json")["table"][0]["strict"] for path in paths) == int(end.sum())
    xyz = feet(b["state"][ready])
    assert np.allclose(xyz, b["feet"][ready], atol=0.0001)
    depth = xyz[:, :, 0] - 0.315 * (b["level"][ready] - 1)
    height = xyz[:, :, 2] - 0.15 * b["level"][ready]
    center = ((depth > 0.035) & (depth < 0.28) & (height > 0.025) & (height < 0.045)).all(1)
    if "until_goal" in o:
        assert (o["until_goal"][end, 0] <= 28.01).all() and (o["until_goal"][end, 1] <= 33.501).all()
    overrun = np.maximum(b["overrun"], o["until_goal"][:, 2] if "until_goal" in o else o["overrun_all"])
    rate = np.maximum(b["braking"][:, 7], o["until_goal"][:, 0] if "until_goal" in o else o["peak_all"])
    out = dict(
        n=n,
        dt=live["physics_dt"],
        held=int(b["held"].sum()),
        bounded=int(b["bounded"].sum()),
        ready=int(ready.sum()),
        resumed=int(passed.sum()),
        mission=int(o["mission"].sum()),
        strict=int(end.sum()),
        primary_interval=interval(passed.sum(), n),
        restart_interval=interval(passed.sum(), ready.sum()),
        strict_interval=interval(end.sum(), n),
        strict_conditional=interval(end.sum(), ready.sum()),
        body=int(b["body"].sum()),
        tilt=int(b["tilted"].sum()),
        fast=int((b["first_fast"] > 0).sum()),
        front_depth=quantiles(depth[:, :2].mean(1)),
        rear_depth=quantiles(depth[:, 2:].mean(1)),
        independent_centers=int(center.sum()),
        center_wins=int((center & end[ready]).sum()),
        eligible_delay=quantiles(b["lag"] * 0.02),
        speed=quantiles(b["cue"][:, 7]),
        forward=quantiles(b["braking"][ready, 1]),
        maximum=quantiles(b["max_extra"][ready]),
        quiet=quantiles(b["braking"][ready, 3] * 0.02),
        delay=quantiles(o["when"][passed] * 0.02),
        first_landing=quantiles(o["land_time"][end] * 0.02),
        overrun_all=quantiles(overrun[end]),
        within_01=int((end & (overrun <= 0.01)).sum()),
        within_001=int((end & (overrun <= 0.001)).sum()),
        within_21=int((end & (rate <= 21.0)).sum()),
        conservative=int((end & (rate <= 21.0) & (overrun <= 0.001)).sum()),
        peak_rate=quantiles(rate[end]),
        sustained_end=int((end & b.get("sustained", ready)).sum()),
        body_after=int((o["hit"] & ready).sum()),
        fast_after=int((ready & (o["peak_qd"] > 28.01)).sum()),
    )
    return out


def signed_clearance(p, q):
    """Minimum signed distance along segments to the lower-left quadrant.

    In this chart the axes are distance *back* from the riser and distance
    above the tread. Outside, the nearest point is on an axis or at the
    corner. Inside, the distance is the larger (less negative) coordinate.
    """
    delta = q - p

    def project(a, b):
        t = np.divide(a, b, out=np.zeros_like(a), where=np.abs(b) > 1e-12)
        return p + delta * np.clip(t, 0.0, 1.0)[:, None]

    points = np.concatenate(
        (
            p,
            q,
            project(-(p * delta).sum(1), (delta * delta).sum(1)),
            project(p[:, 0] - p[:, 1], delta[:, 1] - delta[:, 0]),
            project(-p[:, 0], delta[:, 0]),
            project(-p[:, 1], delta[:, 1]),
        )
    )
    return (np.linalg.norm(np.maximum(points, 0), axis=1) + np.minimum(points.max(1), 0)).min()


def contact_example():
    """Independent side projection for the two published fourth-step examples."""
    from scipy.spatial import ConvexHull

    path = RUNS / "interrupt04" / "referenceWait"
    d = np.load(path / "events.npz")
    recorded = np.load(path / "motion.npz")
    history = recorded["frames"]
    assert recorded["names"][10] == "FR_KNEE_LINK" and recorded["names"][14] == "FR_FOOT_LINK"
    stl = MODEL / "meshes" / "FR_KNEE_LINK.STL"
    assert stl.read_bytes() == stl.with_name("FL_KNEE_LINK.STL").read_bytes()
    dtype = [("normal", "<f4", 3), ("xyz", "<f4", (3, 3)), ("end", "<u2")]
    mesh = np.fromfile(stl, dtype=dtype, offset=84)["xyz"].astype(float)
    rows = []
    for lane in (4, 10):
        col = np.flatnonzero(recorded["ids"] == lane).item()
        assert d["first_resumed"][lane] and d["first_stop"][lane] == 4 and d["first_phase"][lane] == 15
        for tick in range(173, 186, 2):
            sample = d["first_release_tick"][lane] + tick
            assert sample % 2 == 1
            bodies = history[sample // 2, col]
            origin = bodies[10, :3]
            rot = Rotation.from_quat(bodies[10, 3:])
            assert np.allclose(origin + rot.apply([0, 0, -0.21366]), bodies[14, :3], atol=0.0001)
            xyz = mesh @ rot.as_matrix().T + origin
            triangles = np.stack((8 * 0.315 - xyz[:, :, 0], xyz[:, :, 2] - 9 * 0.15), 2) * 1000
            verts = triangles.reshape(-1, 2)
            raw = signed_clearance(verts, np.roll(triangles, -1, axis=1).reshape(-1, 2))
            hull = verts[ConvexHull(verts).vertices]
            gap = signed_clearance(hull, np.roll(hull, -1, axis=0))
            assert gap <= raw + 1e-6
            rows.append(dict(env=lane, seconds=round(tick * 0.02, 2), mesh_mm=round(raw, 2), hull_mm=round(gap, 2)))
    return rows


def cue_tread(data, flight):
    """A returned diagonal lands one level below the tread requested at the cue."""
    return data[flight + "_stop"] + data.get(flight + "_reversing", 0)


def paired_course(left, right):
    """Audit matching and the discordant outcomes for entire course starts."""
    from scipy.stats import binomtest

    a, b = (dict(np.load(RUNS / name / "events.npz")) for name in (left, right))
    for key in ("perturb", "direction", "first_phase", "first_cue_tick", "first_release_tick"):
        assert np.array_equal(a[key], b[key]), key
    assert np.array_equal(cue_tread(a, "first"), cue_tread(b, "first"))
    assert ("second_stop" in a) == ("second_stop" in b)
    if "second_stop" in a:
        # A different gait duration can alter the absolute second cue time.
        assert np.array_equal(cue_tread(a, "second"), cue_tread(b, "second"))
        assert np.array_equal(a["second_phase"], b["second_phase"])
    result = {}
    for key in ("first_resumed", "first_finish", "second_resumed", "good", "conservative"):
        if key == "second_resumed" and key not in a:
            continue
        if key == "conservative":
            for m in (a, b):
                m[key] = m["good"] & (m["peak_speed"] <= 21.0) & (m["residual"] <= 0.001)
        x, y = a[key], b[key]
        difference = x.astype(int) - y.astype(int)
        estimate = difference.mean() * 100
        margin = 196 * difference.std(ddof=1) / np.sqrt(len(x))
        nf, ns = int((x & ~y).sum()), int((y & ~x).sum())
        result[key] = dict(
            both=int((x & y).sum()),
            left_only=nf,
            right_only=ns,
            neither=int((~x & ~y).sum()),
            left_minus_right_pp=[round(z, 3) for z in (estimate, estimate - margin, estimate + margin)],
            exact_p=binomtest(nf, nf + ns).pvalue if nf + ns else 1.0,
        )
    for name, row in zip((left, right), (a, b), strict=True):
        # first_bad is a zero-based sample index and release_tick a sample count.
        offset = row["first_first_bad"] + 1 - row["first_release_tick"]
        missed = row["first_resumed"] & ~row["first_finish"]
        # Sensor order is base, four ABADs, hips, knees, then feet. Contact
        # index 10 is FR_KNEE_LINK in the supplied EDU body ordering.
        # Earlier runs logged the first offending link, but only timed
        # the first failed check. That check could precede a contact.
        timed = "first_contact_tick" in row
        if timed:
            link = row["first_contact_link"]
            collision = row["first_contact_tick"] - row["first_release_tick"]
            knee = missed & (collision > 0) & (link == 10)
        else:
            knee = missed & ~row["first_safe"] & (row["final_frame"][:, 42] == 10)
        result[name] = dict(
            missed_after_restart=int(missed.sum()),
            first_impact_fr_knee=int(knee.sum()),
            first_failed_check_s=quantiles(offset[knee] * 0.02),
            first_contact_s=quantiles(collision[knee] * 0.02) if timed else None,
            hits_at_3520_to_3620_ms=int((knee & (collision >= 176) & (collision <= 181)).sum()) if timed else None,
        )
    return result


def geometry_test(name):
    """Check imposed poses against the source, then count outcomes once per source and variant."""
    folder = RUNS / name
    spec = read(folder / "settings.json")["spec"]
    assert spec["counterfactual"] and spec["pose_intervention"] and spec["sudden"] == "test"
    meta = read(folder / "result.json")
    assert meta["ppo_updates"] == 0 and meta["deployment_ready"] is False
    data = dict(np.load(folder / "outcomes.npz"))
    methods = read(folder / "methods.json")
    options = [row["geometry"] for row in methods]
    targets, valid, error = pose_intervention(data["state"], data["level"], [options[i] for i in data["method"]])
    assert valid.all() and np.max(np.abs(data["synthetic_start"] - targets)) < 1e-6
    assert np.max(np.abs(feet(targets)[:, :, 2] - feet(data["state"])[:, :, 2])) < 1e-6
    reference = data["method"] == 0
    assert np.unique(data["seed"][reference]).size == int(reference.sum())
    rows, outcomes = [], []
    for index, option in enumerate(options):
        m = data["method"] == index
        assert np.array_equal(data["state"][m], data["state"][reference])
        assert np.array_equal(data["seed"][m], data["seed"][reference])
        outcomes.append(data["success"][m])
        rows.append(
            dict(
                geometry=option,
                restarts=int(data["success"][m].sum()),
                right_front_first=int((data["link"][m] == 10).sum()),
                over_speed=int((data["peak_qd"][m] > 28.01).sum()),
            )
        )
    contrasts = {}
    if len(options) == 32:
        key = "pattern" if "pattern" in options[0] else "restore"
        factors = [frozenset(v[key]) for v in options]
        switches = set().union(*factors)
        assert len(set(factors)) == 32 and len(switches) == 5
        for factor in sorted(switches):
            pairs = [(i, factors.index(v | {factor})) for i, v in enumerate(factors) if factor not in v]
            # One difference per approach, averaged over its matched alternatives.
            differences = np.stack([outcomes[j].astype(float) - outcomes[i] for i, j in pairs])
            delta = 100 * differences.mean(axis=0)
            margin = 1.96 * delta.std(ddof=1) / np.sqrt(len(delta))
            contrasts[factor] = np.round([delta.mean(), delta.mean() - margin, delta.mean() + margin], 2).tolist()
    return dict(
        synthetic=True,
        starts_per_variant=int(reference.sum()),
        physics_dt=meta["physics_dt"],
        max_error_m=float(error.max()),
        outcomes=rows,
        matched_effect_pp=contrasts,
        deployment_ready=False,
    )


def distance_test(*runs):
    """Recount peak forward travel from every start, with failures retained."""
    output = {}
    reference = None
    # The scheduled-stop control ends at the first landing. Use the common
    # endpoint for every row when comparing it with a two-flight trial.
    full = all(read(RUNS / name / "settings.json")["spec"].get("both", True) for name in runs)
    for name in runs:
        folder = RUNS / name
        meta = read(folder / "result.json")
        spec = read(folder / "settings.json")["spec"]
        assert not meta["deployment_ready"] and not meta["ppo_updates"]
        assert not spec.get("short_probe") and not spec.get("fourth_probe")
        data = dict(np.load(folder / "events.npz"))
        if reference is None:
            reference = data
        for k in ("perturb", "direction"):
            assert np.array_equal(data[k], reference[k]), k
        assert np.array_equal(cue_tread(data, "first"), cue_tread(reference, "first"))
        if full:
            # The early return can change the time of the second command,
            # even though the intended tread and stride tick are unchanged.
            for k in ("first_phase", "first_cue_tick", "first_release_tick", "second_phase"):
                assert np.array_equal(data[k], reference[k]), k
            assert np.array_equal(cue_tread(data, "second"), cue_tread(reference, "second"))
        passed = data["second_finish" if full else "first_finish"]
        if full or "second_finish" not in data:
            assert np.array_equal(passed, data["good"])
            assert int(passed.sum()) == meta["end"]
        travel = data["first_max_travel"]
        if full:
            travel = np.maximum(travel, data["second_max_travel"])
        assert np.isfinite(travel[passed]).all()
        rows = {}
        for cm in (5, 10, 15, 20, 25, 30, 35):
            under = passed & (travel <= cm / 100)
            rows[cm] = int(under.sum())
        output[name] = dict(
            starts=len(passed),
            flights=2 if full else 1,
            original=int(passed.sum()),
            count_by_limit_cm=rows,
            successful_peak_m=quantiles(travel[passed]),
        )
    return output


def selector_cost(name):
    """Independent single-robot CPU replay of the selected timing rule, excluding I/O and control."""
    path = RUNS / name
    parameters = read(path / "result.json")["options"]
    assert len(parameters) == 1
    rule = parameters[0]
    folder = RUNS / rule["selector"]
    model = folder / "selector.npz"
    assert hashlib.sha256(model.read_bytes()).hexdigest() == read(folder / "result.json")["sha256"]
    weights = dict(np.load(model))
    assert weights["mean"].shape == (38,) and weights["depth"] == 3
    x, scale = weights["mean"], weights["scale"]
    w, a, v, b, u, c = [weights[f"p{i}"][0] for i in range(6)]
    assert sum(t.size for t in (w, a, v, b, u, c)) == 6449
    data = np.load(path / "states.npz")
    cues, scores, delays = (data[k] for k in ("cue", "scores", "lag"))
    penalty = rule["price"] * np.arange(17, dtype=np.float32)
    features = np.empty(38, dtype=np.float32)

    def predict(cue):
        features[:37] = cue
        features[3:7] *= np.sign(cue[6])
        height = (cue[0] + 0.375) / 0.315
        features[2] -= 0.15 * height
        features[0] = np.sin(2 * np.pi * height)
        features[37] = np.cos(2 * np.pi * height)
        t = np.clip((features - x) / scale, -4, 4)
        logits = u @ np.tanh(v @ np.tanh(w @ t + a) + b) + c - penalty
        delta = rule["trigger_bias"] + rule["trigger_v"] * (cue[7] - 1.15) + rule["trigger_z"] * (cue[9] - 0.51)
        return logits, min(16, max(0, int(logits.argmax()) + delta))

    values = [predict(row) for row in cues]
    max_err = float(np.abs(scores - np.stack([v[0] for v in values])).max())
    difference = np.abs(delays - np.asarray([v[1] for v in values]))
    assert max_err < 0.001
    elapsed = []
    for _ in range(10):
        for row in cues:
            start = time.perf_counter_ns()
            predict(row)
            elapsed.append((time.perf_counter_ns() - start) / 1000)
    return dict(
        cues=len(cues),
        max_logit_error=max_err,
        same_time_bin=int((difference < 0.001).sum()),
        max_time_error_ms=float(difference.max() * 20),
        evaluations=len(elapsed),
        median_p95_us=np.percentile(elapsed, [50, 95]).round(3).tolist(),
        macs=w.size + v.size + u.size,
        weights=model.stat().st_size,
        deployment_ready=False,
    )


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument(
        "mode",
        nargs="?",
        choices=["poses", "course", "fast", "matched", "cost", "paired", "contact", "distance", "geometry"],
        default="poses",
    )
    p.add_argument("runs", nargs="*")
    args = p.parse_args()
    if args.mode == "poses":
        for key, z in profiles().items():
            print(key, z["n"], "suspect", z["suspect"])
            print({k: round(v[1], 2) for k, v in z["metrics"].items()})
    elif args.mode == "contact":
        print(json.dumps(contact_example(), indent=2))
    elif args.mode == "paired":
        assert len(args.runs) == 2
        print(json.dumps(paired_course(*args.runs), indent=2))
    elif args.mode == "distance":
        assert args.runs
        print(json.dumps(distance_test(*args.runs), indent=2))
    elif args.mode == "geometry":
        assert args.runs
        print(json.dumps({name: geometry_test(name) for name in args.runs}, indent=2))
    elif args.mode == "cost":
        assert len(args.runs) == 1
        print(json.dumps(selector_cost(args.runs[0]), indent=2))
    elif args.mode == "matched":
        for name in args.runs:
            print(json.dumps(total(RUNS / name), indent=2))
    else:
        check = course if args.mode == "course" else fast
        print(json.dumps(check(*args.runs), indent=2))
