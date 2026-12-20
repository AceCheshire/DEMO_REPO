"""A moving-body, time-integrated test of a committed support choice on D1.

Use the impulse of *all* nongravitational forces, including possible foot torques,
about the original support edge. No point-foot, frozen-body or liquid dynamics
assumption enters the exclusion. Finite-grid contact samples are checks and do
not prove any constraint in between samples. SI units throughout.
"""

import argparse
import json
from pathlib import Path

import numpy as np

import lift_theory as lt


HERE = Path(__file__).resolve().parent
T = 0.080
MASS = 15.18616174 + lt.SPEC["total_kg"]
CENTER = np.array([1.85, 0, 0.975])
H_MAX = 0.040
DRIFT = 0.00075
SUPPORT = 0.50
TOL = 0.0001


def velocity_limit(corners, momentum, mode, axis, v, impulse=H_MAX, drift=DRIFT, support=SUPPORT):
    """Exact onset of exclusion by the impulse test for a velocity-only reversal.

    Pairs consist of the same component positions, spins and velocities,
    except for the sign of the current relative transverse velocity v.
    Momentum may be sampled at any time during real motion.
    """
    assert np.max(abs(np.linalg.norm(axis, axis=-1) - 1.0)) < 1.0e-5
    a = corners[..., [1, 0], :]
    line = corners[..., [2, 3], :] - a
    unit = line / np.linalg.norm(line, axis=-1, keepdims=True)
    shift = CENTER - a

    def dot(y):
        return (unit * y).sum(-1)

    angular = dot(momentum[..., None, 3:6] + np.cross(shift, momentum[..., None, :3]))
    grav = dot(np.cross(momentum[..., None, 6:9] + shift * MASS, lt.GRAV))
    lever = MASS * np.linalg.norm(np.cross(unit, lt.GRAV), axis=-1)
    gain = lt.M * dot(np.cross(mode[..., None, :] - a, axis[..., None, :]))
    zero = angular - gain * v[..., None] + grav * T
    delta = impulse + TOL + T * (lever * drift - support)
    assert np.all(delta >= 0), "this speed test is for the information-limited range"
    # Two opposite feet share one diagonal. To exclude both nominations we
    # need both a positive and a negative signed excursion outside ±delta.
    critical = (abs(zero) + delta) / abs(gain).clip(min=1.0e-12)
    lower = (delta / abs(gain).clip(min=1.0e-12)).max(-1)
    onset = critical.max(-1)
    adverse = np.minimum(abs(gain * v[..., None]) - abs(zero) - delta, 1.0e5).min(-1)
    assert ((abs(v) > onset) == (adverse > 0)).all()
    return onset, lower, adverse


def screen(path, save=False):
    """At visible four-foot poses, reflect only the current transverse velocity.

    A positive observation here is just a necessary-condition exclusion.
    The two mirrored states may not both have been visited by the real controller.
    """
    spec = json.loads((path / "settings.json").read_text())["spec"]
    with np.load(path / "response.npz") as d:
        assert d["link_inertia"]
        z, w, m = (d[key].astype(float) for key in ("history", "water", "sensing"))
        assert np.isfinite(m).all()
        good = d["success"]
        o = np.lexsort((d["slot"], d["group"])).reshape(-1, 8)
    no_clip = np.maximum.accumulate(np.abs(w[:, :, :2]).max(2), 0) < 0.0389
    still = (np.linalg.norm(z[:, :, 6:9], axis=2) < 0.12) & (np.linalg.norm(z[:, :, 9:12], axis=2) < 0.55)
    ready = z[:, :, 49:53].all(2) & (z[:, :, 57:59].sum(2) == 0) & (z[:, :, 59] <= 28.01) & (z[:, :, 60] <= 33.501)
    ready &= still & no_clip
    index = z[:, :, 53:57]
    ready &= (
        (index[:, :, 0] == index[:, :, 1]) & (index[:, :, 2] == index[:, :, 3]) & (index[:, :, 0] == index[:, :, 2] + 1)
    )
    corners = z[:, :, 21:33].reshape(len(z), len(good), 4, 3).copy()
    corners[:, :, :, 2] = index * 0.15
    vel = w[:, :, 3]
    vlim, floor, margin = velocity_limit(corners[ready], m[ready, :9], m[ready, 9:12], m[ready, 12:15], vel[ready])
    above = np.zeros_like(ready)
    critical = np.zeros_like(vel)
    low = np.zeros_like(vel)
    above[ready] = margin > 0
    critical[ready] = vlim
    low[ready] = floor
    stable = np.zeros_like(ready)
    stable[19:] = np.lib.stride_tricks.sliding_window_view(ready, 20, axis=0).all(-1)

    def point(which, ticks):
        active = which & ticks[:, None]
        some = active.any(0)
        earliest = np.argmax(active, axis=0)
        selected = (earliest[some], np.flatnonzero(some))

        def describe(x):
            return np.percentile(x[selected], [5, 50, 95]).tolist() if some.any() else []

        return dict(
            eligible=int(some.sum()),
            excluded=int(above[selected].sum()),
            unique=int(some[o].any(1).sum()),
            any_excluded=int((active & above).any(0).sum()),
            time=describe(np.broadcast_to((np.arange(len(z))[:, None] + 1) * 0.02, above.shape)),
            transverse_speed=describe(abs(vel)),
            critical=describe(critical),
            floor=describe(low),
            over_floor=int((abs(vel[selected]) > low[selected]).sum()),
        )

    t = np.arange(len(z))
    start = spec["wait"]
    end = start + spec["period"] - 1
    result = dict(
        count=len(good),
        success=int(good.sum()),
        initial=spec["amplitude"],
        no_limit=int(no_clip[-1].sum()),
        before=point(ready, t == start - 1),
        early=point(ready, t >= end),
        settled=point(stable, t >= end + 19),
        final=point(ready, t == t[-1]),
        valid=point(ready, t >= 0),
        deployment_ready=False,
    )
    print(path.name, "init", result["initial"], "step", result["success"])
    for k in ["before", "early", "settled", "final"]:
        r = result[k]
        print(
            k,
            r["eligible"],
            r["excluded"],
            r["any_excluded"],
            r["over_floor"],
            np.round(r["transverse_speed"], 3),
            np.round(r["critical"], 3),
        )
    if save:
        (path / "screen.json").write_text(json.dumps(result, indent=2))
    return result


def velocity_trials(folder, save=False):
    """Hold every visible state fixed while raising only the hidden speed."""
    reference = HERE / "runs/liquid-physics04/caught"
    base = json.loads((reference / "catch.json").read_text())
    vstar = np.asarray(base["threshold"])
    rows = []
    with np.load(reference / "response.npz") as initial:
        for n in (10, 20, 30, 40, 50, 55):
            trial = folder / f"speed-{n}"
            with np.load(trial / "response.npz") as data:
                assert np.array_equal(initial["pre"], data["pre"])
                assert np.array_equal(initial["slot"], data["slot"])
                x = evaluate(data)
            diff = abs(x["threshold"] - vstar)
            estimate = n / 100 > vstar
            rows.append(
                dict(
                    requested=n / 100,
                    predicted=int(estimate.sum()),
                    measured_bound=int(x["excluded"].sum()),
                    mismatch=int((estimate != x["excluded"]).sum()),
                    largest_drift=float(diff.max()),
                    executed=int(x["informed"].sum()),
                    certified=int(x["separation"].sum()),
                    shared=int(x["common"].sum()),
                    safety_only=int((x["safety"] & x["contact"]).all(2).any(1).sum()),
                )
            )
    if save:
        (folder / "speed-study.json").write_text(json.dumps(dict(trials=rows, deployment_ready=False), indent=2))
    for row in rows:
        print(
            row["requested"],
            row["predicted"],
            row["measured_bound"],
            row["executed"],
            row["certified"],
            row["shared"],
            row["safety_only"],
            "drift",
            round(row["largest_drift"], 7),
        )


def cross_check(folder, save=False, confirm=False):
    """Compare identical trajectories at two solver rates. Exclude retuned commands from replication."""
    fine = folder.parent / "liquid-physics05"
    coarse = folder.parent / "liquid-physics04"

    def load(path):
        with np.load(path / "response.npz") as d:
            # The saved slot order can differ between trials, so match by logical start, foot and sign.
            index = np.lexsort((d["slot"], d["group"]))
            return {k: d[k][index] for k in ("pre", "q", "v", "slot", "group")} | dict(
                pulse=d["pulse"][:, index], state=d["state"][0, index], r=evaluate(d), h=float(d["step"])
            )

    def compare(a, b, exact=True):
        x, y = load(a), load(b)
        assert abs(x["h"] - 0.005) < 1.0e-7 and abs(y["h"] - 0.0025) < 1.0e-7
        for k in ("q", "v", "slot", "group"):
            assert np.array_equal(x[k], y[k])
        same = bool(np.array_equal(x["pre"], y["pre"]))
        for trial in (x, y):
            # A given nominated foot cannot receive different target
            # sequences for the two velocities it is being asked to handle.
            assert abs(trial["pulse"][:, 1::2] - trial["pulse"][:, 0::2]).max() < 1.0e-7
        command = float(abs(x["pulse"] - y["pulse"]).max())
        initial = float(abs(x["state"] - y["state"]).max())
        assert (same and initial < 1.0e-5 and command < 1.0e-6) or not exact
        r, s = x["r"], y["r"]
        common = (r["good"] & s["good"]).any(1).all(1) & r["excluded"] & s["excluded"]
        relaxed = (r["contact"] & r["safety"] & s["contact"] & s["safety"]).all(2).any(1)
        viable = r["good"] & s["good"]
        side = np.where(viable.any(1), viable.argmax(1), -1)
        return dict(
            coarse=str(a.relative_to(folder.parent)),
            fine=str(b.relative_to(folder.parent)),
            exact_start=same,
            max_joint_target_delta=command,
            max_state_delta=initial,
            same_exclusion=int((r["excluded"] & s["excluded"]).sum()),
            x=int(r["separation"].sum()),
            y=int(s["separation"].sum()),
            both=int(common.sum()),
            ids=np.flatnonzero(common),
            foot=side,
            relaxed=int(relaxed.sum()),
            support_pass=[int((z["support_min"] > 5).any(1).all(1).sum()) for z in (r, s)],
        )

    if confirm:
        coarse = folder.parent / "liquid-physics07"
        rows = []
        samples = set()
        for family in ("", "b"):
            for seed in (1, 2, 3):
                name = f"verify{seed}{family}"
                row = compare(coarse / name, folder / name)
                start = load(coarse / name)["pre"][::8]
                assert len(np.unique(start, axis=0)) == 64
                for pose in start:
                    assert (pose.tobytes() in samples) == bool(family)
                    samples.add(pose.tobytes())
                rows.append(row)
        assert len(samples) == 192
        result = dict(
            primary=rows[:3],
            alternate=rows[3:],
            development=compare(coarse / "pre2", folder / "pre2"),
            unique=len(samples),
            deployment_ready=False,
        )
        for tag in ("primary", "alternate"):
            data = result[tag]
            counts = {k: sum(r[k] for r in data) for k in ("same_exclusion", "x", "y", "both", "relaxed")}
            # Wilson interval based on the 192 sampled placements. The two
            # paired velocities and the two timesteps are never counted twice.
            n = len(samples)
            z = 1.95996398454
            p = counts["both"] / n
            width = z * np.sqrt(p * (1.0 - p) / n + z * z / (4 * n * n)) / (1.0 + z * z / n)
            centre = (p + z * z / (2 * n)) / (1.0 + z * z / n)
            counts["interval"] = [centre - width, centre + width]
            counts["paired"] = [r["both"] for r in data]
            result[tag + "_total"] = counts
            print(tag, counts)
        if save:
            (folder / "paired-confirmation.json").write_text(
                json.dumps(result, indent=2, default=lt.plain, allow_nan=False)
            )
        return result
    rows = [
        compare(coarse / "caught", fine / "caught", False),
        compare(coarse / "caught", fine / "paired"),
        compare(folder / "verbatim", fine / "caught"),
    ]
    for k in range(1, 5):
        rows.append(compare(folder / f"preload{k}", fine / f"preload{k}"))
    for row in rows:
        print(
            row["coarse"],
            row["fine"],
            row["exact_start"],
            row["max_state_delta"],
            row["max_joint_target_delta"],
            row["x"],
            row["y"],
            row["both"],
        )
    if save:
        (folder / "joint-replication.json").write_text(
            json.dumps(dict(rows=rows, deployment_ready=False), indent=2, default=lt.plain, allow_nan=False)
        )
    return rows


def evaluate(data, impulse=H_MAX, drift=DRIFT, support=SUPPORT):
    """All choices, same observed state, both phases. A decision precedes the first sample."""
    if "link_inertia" not in data:
        raise ValueError("Legacy trial used principal-axis spin. Use a corrected link-frame trial.")
    if "spin_delta" in data:
        assert np.max(abs(data["spin_delta"])) < 1.0e-6
        assert np.max(abs(data["urdf_inertia"] - data["sim_inertia"])) < 1.0e-6
    dt = float(data["step"])
    n = round(T / dt)
    assert abs(dt * n - T) < 1.0e-7
    o = np.lexsort((data["slot"], data["group"])).reshape(-1, 4, 2)
    feet = data["feet"][: n + 1, o].astype(float)
    # Use projected foot centres. They are well-defined even once a foot loses ground.
    corners = feet[0, :, 0, 0].copy()
    assert abs(feet[0] - corners[:, None, None]).max() < 1.0e-4
    corners[:, :, 2] = [1.05, 1.05, 0.9, 0.9]
    A = corners[:, [1, 0, 0, 1]]
    edge = corners[:, [2, 3, 3, 2]] - A
    direction = edge / np.linalg.norm(edge, axis=-1, keepdims=True)
    sign = np.sign(np.cross(direction, corners[:, ::-1] - A)[:, :, 2])
    e = (direction * sign[..., None])[:, :, None]
    R = CENTER - A[:, :, None]
    mom = data["moments"][: n + 1, o].astype(float)
    assert abs(mom[0] - mom[0, :, :1]).max() < 1.0e-4
    H = ((mom[..., 3:6] + np.cross(R, mom[..., :3])) * e).sum(-1)
    G = (np.cross(mom[..., 6:9] + MASS * R, lt.GRAV) * e).sum(-1)
    average = G[:-1].mean(0)
    effort = (H[-1] - H[0]) / T - average
    com = mom[..., 6:8] / MASS
    offset = np.linalg.norm(com[:-1].mean(0) - com[0], axis=-1)
    grav_arm = np.linalg.norm(np.cross(e, lt.GRAV), axis=-1) * MASS
    assert (abs(average - G[0]) <= offset * grav_arm + 1.0e-6).all()
    # Exact lower bound on terminal projected momentum for each choice.
    initial = -H[0] / T - G[0]
    needed = np.maximum(0.0, (support - initial - drift * grav_arm) * T)
    common_min = needed.max(2).min(1)
    impossible = common_min > impulse + TOL
    invalid = needed > impulse + TOL
    forces = data["force"][1 : n + 1, o].astype(float)
    points = data["points"][1 : n + 1, o].astype(float)
    observed = np.cross(np.nan_to_num(points) - A[:, :, None, None], forces).sum(-2).mean(0)
    measured = (observed * e).sum(-1)
    average_point = measured.copy()
    if "patch_moment" in data:
        assert np.max(abs(data["patch_force"][1 : n + 1, o] - forces)) < 0.005
        patches = data["patch_moment"][1 : n + 1, o].astype(float)
        from_points = (patches + np.cross(R[..., None, :], forces)).sum(-2).mean(0)
        measured = (from_points * e).sum(-1)
    extra = effort - measured
    linear = (mom[-1, ..., :3] - mom[0, ..., :3]) / T - MASS * lt.GRAV - forces.sum(-2).mean(0)
    assert np.max(abs(linear)) < 0.002
    status = data["flags"][n, o]
    safe = (status[..., :2].sum(-1) == 0) & (status[..., 2] <= 28.01) & (status[..., 3] <= 33.501)
    vel = data["state"][1 : n + 1, o, 7:13]
    safe &= np.linalg.norm(vel[..., :3], axis=-1).max(0) < 0.12
    safe &= np.linalg.norm(vel[..., 3:], axis=-1).max(0) < 0.55
    safe &= np.abs(data["water"][1 : n + 1, o, :2]).max((0, 4)) < 0.03899
    assert float(data["delta"]) < 1.0e-5
    safe &= (data["preforce"][o, ..., 2].min(-1) > 5.0) & ~data["prehit"][o] & ~data["pretilt"][o]
    mask = np.eye(4, dtype=bool)[None, :, None, :]
    other = np.where(mask, np.inf, forces[..., 2]).min((0, -1))
    swing = np.where(mask, forces[..., 2], 0.0).max((0, -1))
    height = (mask * (feet[-1, ..., 2] - feet[0, ..., 2])).sum(-1)
    contact = (other > 5) & (swing < 1) & (height > 0.005)
    # Also require the independent ground force reconstruction to point inside the
    # triangle with the same margin. Contact reports omit distributed moments.
    controlled = (abs(H[-1]) <= impulse) & (offset <= drift) & (effort >= support)
    check = measured >= support
    ok = safe & contact & controlled & check
    assert not (ok & invalid).any()
    always = ok.all(2).any(1)
    adaptive = ok.any(1).all(1)
    conflict = impossible & adaptive
    assert not (always & impossible).any()
    sweep_speed = {}
    if np.max(abs(data["q"])) < 1.0e-6:
        from scipy.spatial.transform import Rotation

        idx = o[:, 0, 1]
        observed = data["state"][0, idx]
        direction = Rotation.from_quat(observed[:, 16:20]).as_matrix()[:, :, 1]
        vlim, floor, margin = velocity_limit(
            corners, mom[0, :, 0, 1], observed[:, 26:29], direction, data["v"][idx], impulse, drift, support
        )
        assert ((margin > 0) == impossible).all() or np.max(abs(margin - (common_min - impulse - TOL))) < 1.0e-5
        sweep_speed = dict(threshold=vlim, velocity_floor=floor, margin=margin)
    # Bound with a force-only reconstruction and a declared measurement residual budget.
    best = np.where(ok, abs(extra), np.inf).min(1).max(1)
    room = (common_min - impulse) / T
    dual = conflict & (best < room - TOL)
    return dict(
        **sweep_speed,
        foot=["FR", "FL", "RR", "RL"],
        dy_mm=data["offsets"][data["idx"][o[:, 0, 0]]],
        rep=data["rep"][o[:, 0, 0]],
        dt=dt,
        state_error=data["delta"].item(),
        heading=e.squeeze(2),
        lever=grav_arm,
        indexing=o,
        link_inertia=True,
        impulse=impulse,
        drift=drift,
        support=support,
        mass=MASS,
        duration=T,
        initial_H=H[0],
        initial_G=G[0],
        start=initial,
        end_H=H[-1],
        effective=effort,
        sensor=measured,
        direct_patches="patch_moment" in data,
        average_point=average_point,
        residual=extra,
        linear_error=np.max(abs(linear)),
        avg_com=offset,
        necessary=needed,
        lower=common_min,
        per_foot_excluded=invalid,
        excluded=impossible,
        contact=contact,
        safety=safe,
        reserve=check,
        peak_swing=swing,
        rise=height,
        support_min=other,
        good=ok,
        common=always,
        informed=adaptive,
        separation=conflict,
        crosscheck=dual,
        slack=room,
        groups=len(o),
        deployment_ready=False,
    )


def sweep(r, impulse=H_MAX, drift=DRIFT, support=SUPPORT, residual=None):
    # A second, more conservative test can rely on the contact reconstruction
    # alone, provided the absolute mismatch is at most the specified residual.
    contact = r["contact"] & r["safety"]
    valid = (abs(r["end_H"]) <= impulse) & (r["avg_com"] <= drift)
    ok = contact & valid & (r["sensor"] >= support)
    if residual is None:
        ok &= r["effective"] >= support
    else:
        ok &= abs(r["residual"]) <= residual
    need = T * (support - (residual or 0) - r["start"] - drift * r["lever"])
    invalid = need > impulse + TOL
    assert not (ok & invalid).any()
    exclude = invalid.any(2).all(1)
    common = ok.all(2).any(1)
    have = ok.any(1).all(1)
    locked = exclude & have
    return dict(
        impulse=impulse,
        drift=drift,
        support=support,
        residual=residual,
        excluded=int(exclude.sum()),
        informed=int(have.sum()),
        separated=int(locked.sum()),
        shared=int(common.sum()),
        passed=int(ok.sum()),
    )


def analyze(path, save=False):
    with np.load(path / "response.npz") as data:
        r = evaluate(data)
        r["velocity"] = data["v"][r["indexing"][0, 0]]
        r["position"] = data["q"][r["indexing"][0, 0]]
        r["unique_pre"] = len(np.unique(data["pre"], axis=0))
        r["actuator_pair_error"] = abs(np.diff(data["pulse"][:, r["indexing"]], axis=3)).max()
        r["spin_check"] = np.max(abs(data["spin_delta"])) if "spin_delta" in data else None
        assert r["actuator_pair_error"] < 1.0e-7
    r["sensitivity"] = [
        sweep(r, j, d * 0.001, s, u)
        for j, d, s, u in (
            (0.04, 0.75, 0.50, None),
            (0.04, 0.75, 0.0, None),
            (0.02, 0.75, 0.0, None),
            (0.04, 0.75, 0.69052, None),
            (0.04, 0.75, 0.50, 0.25),
            (0.04, 0.75, 0.50, 0.50),
            (0.03, 0.75, 0.69052, 0.50),
            (0.04, 1.5, 0.50, None),
            (0.07, 2, 0.50, None),
            (0.12, 2, 0.50, None),
            (0.18, 4, 0.50, None),
        )
    ]
    r["boundary"] = [sweep(r, j * 0.001) for j in range(201)]
    contact = r["contact"] & r["safety"]
    r["contact_only"] = int(contact.all(2).any(1).sum())
    counts = {
        k: int(r[k].sum()) for k in ("excluded", "contact", "good", "common", "informed", "separation", "crosscheck")
    }
    if save:
        (path / "catch.json").write_text(json.dumps(dict(**r, counts=counts), default=lt.plain, indent=2))
    print(path.name, counts, "IDs", np.flatnonzero(r["separation"])[:16], flush=True)
    return r


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("run")
    args.add_argument("tags", nargs="*")
    args.add_argument("--save", action="store_true")
    args.add_argument("--screen", action="store_true")
    args.add_argument("--speeds", action="store_true")
    args.add_argument("--compare", action="store_true")
    args.add_argument("--confirm", action="store_true")
    cli = args.parse_args()
    if cli.speeds:
        velocity_trials(HERE / "runs" / cli.run, cli.save)
    if cli.compare:
        cross_check(HERE / "runs" / cli.run, cli.save)
    if cli.confirm:
        cross_check(HERE / "runs" / cli.run, cli.save, True)
    for tag in cli.tags:
        (screen if cli.screen else analyze)(HERE / "runs" / cli.run / tag, cli.save)
