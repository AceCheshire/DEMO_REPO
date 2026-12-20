"""Independently audit sensing assumptions and the complete first step after a release.

For a finite history each measurement component can have its own constant
offset and a time-dependent error. The offset is bounded by (1-f)*eps and
the remaining error by f*eps. The two physical histories may have different
errors, but the truly applied joint targets must be equal without tolerance.
"""

import argparse
import json
from pathlib import Path

import numpy as np

import excitation as ex

ROOT = Path(__file__).resolve().parent / "runs"


def limits(z):
    """Return normalized, signed half-differences for two trajectories of robot readings."""
    state = z["state"].astype(float)
    pair = z["pair"]
    channels = [
        state[:, :, :3],
        z["rpy"],
        state[:, :, 7:10],
        state[:, :, 10:13],
        state[:, :, 39:51],
        state[:, :, 51:63],
    ]

    def subtract(v):
        return (v[:, pair[:, 0]] - v[:, pair[:, 1]]) / 2

    signals = np.concatenate([subtract(s) / e for s, e in zip(channels, ex.EPS, strict=True)], -1)
    known = (subtract(z["targets"]) == 0).all(-1)
    extras = {}
    for name in ("normal", "motor"):
        if name in z:
            extras[name] = abs(subtract(z[name])).max(-1)
    return signals, known, extras


def stats(seq):
    return np.percentile(seq, [0, 5, 50, 95, 100]).tolist() if len(seq) else []


def bias(z, paired, good):
    x, equal, extra = limits(z)
    assert np.allclose(abs(x).max(-1), paired["ambiguity"], atol=1e-6)
    answer = []
    for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 16, 20, len(x)):
        a = x[-n:]
        # Let L = max_t delta_t, R = min_t delta_t in one component.
        # Intersect [L-f,R+f] with [f-1,1-f]. This yields two requirements,
        # max abs(delta) <= 1 and f >= (L-R)/2.
        radius = abs(a).max((0, 2))
        fmin = 0.5 * np.ptp(a, axis=0).max(-1)
        known = equal[-n:].all(0)
        covered = (radius <= 1.0) & known & good
        tests = {}
        for f in (0, 0.05, 0.1, 0.2, 0.4, 0.6, 0.8, 1.0):
            low = np.maximum(a.max(0) - f, f - 1)
            high = np.minimum(a.min(0) + f, 1 - f)
            check = known & good & (low <= high + 1e-10).all(-1)
            assert np.array_equal(covered & (fmin <= f), check)
            tests[f] = int(check.sum())
        observed = {}
        for name, delta in extra.items():
            bound = delta[-n:].max(0)[covered]
            grid = [0.1, 0.25, 0.5, 1.0, 2.0, 5.0] if name == "normal" else [0.01, 0.05, 0.1, 0.2, 0.5, 1.0]
            observed[name] = dict(error=stats(bound), remaining={s: int((bound <= s).sum()) for s in grid})
        answer.append(
            dict(
                retained=n,
                identical_targets=int(known.sum()),
                overlap=int((known & (radius <= 1)).sum()),
                smallest_error_scale=stats(radius[known & good]),
                minimal_noise_fraction=stats(fmin[covered]),
                witnesses=tests,
                more_sensors=observed,
            )
        )
    return answer


def step(path, z, r, report):
    with np.load(path / "next.npz") as m:
        pair, w = z["pair"], m["history"].astype(float)
        assert np.array_equal(m["pairs"], pair)
        last = w[-1]
        final = w[-20:]
        advance = last[:, 0] - r["state"][-1, :, 0]
        assert np.allclose(advance, m["advance"], atol=2e-5)
        assert (np.diff(w[:, :, 44], axis=0) >= 0).all()
        assert (np.diff(w[:, :, 45], axis=0) >= 0).all()
        clear = (last[:, 40:42].sum(1) == 0) & (last[:, 42] <= 28.01) & (last[:, 43] <= 33.501)
        no_touch = last[:, 44] == 0
        within = last[:, 45] < 0.0389
        supported = ((final[:, :, 12:16] == [8, 8, 7, 7]) & (final[:, :, 16:20] > 0)).all((0, 2))
        stable = (np.linalg.norm(final[:, :, 6:9], axis=-1) < 0.12) & (
            np.linalg.norm(final[:, :, 9:12], axis=-1) < 0.55
        )
        advanced = (advance >= 0.24) & stable.all(0) & supported & clear
        accepted = advanced & within & no_touch
        assert np.array_equal(accepted, m["passed"])
        with_lift = accepted[pair] & report["success"]
        all_both = with_lift.all(1)
        certified = all_both & report["decisive"]
        # A negative control releases the same foot for both histories. It
        # can still meet the motion/contact tests with the three precision
        # constraints removed. Count that outcome separately for each pair.
        ordinary = accepted[pair] & report["contacts"] & report["safety"]
        assert np.all(~with_lift | ordinary)
        x, equal, _ = limits(z)
        windows = {}
        for k in (1, 2, 3, 4):
            overlap = equal[-k:].all(0) & (abs(x[-k:]).max((0, 2)) <= 1)
            windows[k] = np.flatnonzero(certified & overlap)
        raw = np.abs(report["contact_reserve"] - report["effective_reserve"])
        bound = ex.paired(z, pair)
        threshold = bound["geometric"][-1] / ex.test.T
        unbiased = np.min(bound["mirror"][-1], axis=1) / ex.test.T
        conservative = (threshold > 0.05) & (unbiased > 0.05) & (raw.max(1) <= 0.05)
        contact = last[:, 47].astype(int)
        return dict(
            physical_dt=float(z["step"]),
            subsequent_seconds=len(w) * 0.02,
            trials=len(clear),
            no_collision_and_limits=int(clear.sum()),
            no_return=int(no_touch.sum()),
            within_mode_travel=int(within.sum()),
            full_support=int(supported.sum()),
            reaches_tread=int(advanced.sum()),
            continuation=int(accepted.sum()),
            motion_with_contact=int(ordinary.sum()),
            pairs_with_contact=int(ordinary.all(1).sum()),
            pair_contact_ids=np.flatnonzero(ordinary.all(1)),
            passed_lift=int(report["success"].sum()),
            complete=int(with_lift.sum()),
            both=int(all_both.sum()),
            certified=int(certified.sum()),
            cases=np.where(certified)[0].tolist(),
            certified_by_window=windows,
            certified_at_005=np.flatnonzero(conservative & certified),
            max_joint_speed=stats(last[accepted, 42]),
            max_torque=stats(last[accepted, 43]),
            max_modal_displacement=stats(last[accepted, 45]),
            progress=stats(advance[accepted]),
            first_nonfoot={str(v): int((contact == v).sum()) for v in np.unique(contact)},
        )


def assess(path, save=False):
    z = dict(np.load(path / "approach.npz"))
    p = z["pair"]
    a = ex.paired(z, p)
    possible = a["conflict"][-1] & (a["mirror"][-1] > 0).all(-1)
    report = dict(
        total=len(p),
        dt=float(z["step"]),
        conflicts=int(possible.sum()),
        reads=ex.NAMES,
        tolerance=ex.EPS,
        measured=False,
        deployment_ready=False,
    )
    if (path / "lift.npz").exists():
        r = dict(np.load(path / "lift.npz"))
        g = ex.lift(z, p, r)
        report["measured"] = True
        possible &= g["individual"]
        report.update(
            success=int(g["success"].sum()), both=int(g["individual"].sum()), verified_pairs=int(possible.sum())
        )
        # Moment about a fixed spatial axis. Subtract the moment estimated at
        # the (unweighted) mean contact point only for the approximation audit.
        direct = g["contact_reserve"]
        approx = g["mean_location_reserve"]
        implied = g["effective_reserve"]
        rtol = abs(implied - direct)
        report["wrench"] = dict(
            patch_measurements="patch_moment" in r,
            abs_discrepancy_Nm=stats(rtol),
            abs_average_point_discrepancy_Nm=stats(abs(implied - approx)),
            changed_reserve_gate=int(((direct >= ex.test.SUPPORT) != (approx >= ex.test.SUPPORT)).sum()),
            precise_witnesses=int((g["decisive"] & (rtol <= 0.05).all(1)).sum()),
            alternative_bounds=[],
        )
        if "patch_count" in r:
            report["wrench"]["max_patch_count"] = r["patch_count"][1:].max((0, 1, 2))
            report["wrench"]["force_reproduction_N"] = stats(abs(r["force"][1:] - r["patch_force"][1:]))
        # If only the physical support reserve is specified, relax the lower
        # bound by rho*T. The contact discrepancy would need to be bounded
        # for all policies in order to use this version as a theorem.
        for rho in (0.01, 0.025, 0.05, 0.1, 0.2, 0.25, 0.3, 0.4, 0.5):
            survives = a["geometric"][-1] > rho * ex.test.T
            twins = (a["mirror"][-1] > rho * ex.test.T).all(1)
            agrees = (rtol <= rho).all(1)
            report["wrench"]["alternative_bounds"].append(
                dict(
                    rho=rho,
                    survives=int((g["decisive"] & survives).sum()),
                    observed=int((g["decisive"] & survives & agrees).sum()),
                    also_mirror=int((g["decisive"] & survives & agrees & twins).sum()),
                )
            )
        if (path / "next.npz").exists():
            report["step"] = step(path, z, r, g)
    rows = bias(z, a, possible)
    report["windows"] = rows
    if save:
        (path / "history.json").write_text(json.dumps(report, default=ex.lt.plain, indent=2, allow_nan=False))
    print(
        path.name,
        "eligible",
        int(possible.sum()),
        "windows",
        [r["witnesses"][1.0] for r in rows],
        "complete",
        report.get("step", {}).get("complete", "n/a"),
        "certified",
        report.get("step", {}).get("certified", "n/a"),
    )
    return report


def cohort(root, names, save=False):
    """Pool disjoint, fixed-rule trials with common observation assumptions."""
    assert len(set(names)) == len(names) and len(names) >= 2
    runs, traces, predictions, kept = [], [], [], []
    base = None
    for tag in names:
        folder = (root / tag).resolve()
        assert folder.is_relative_to(ROOT)
        s = json.loads((folder / "settings.json").read_text())["spec"]
        assert s["independent"]
        setting = {k: v for k, v in s.items() if k not in {"tag", "seed"}}
        if base is not None:
            assert setting == base
        base = setting
        age, col, threshold = s["release"]["history"]
        z = np.load(folder / "approach.npz")
        v = z["water"][-1, :, 3]
        command = z["targets"][-age, :, col]
        pick = command > threshold
        foot = np.load(folder / "lift.npz")["foot"]
        assert np.array_equal(pick, foot % 2 == 0)
        predictions.extend(pick == (v > 0))
        kept.extend((command - threshold) * np.sign(v))
        traces.extend(z["profile"].T)
        runs.append(assess(folder, save))
    assert len(np.unique(traces, axis=0)) == len(traces) and len({r["dt"] for r in runs}) == 1

    def pooled(rows):
        return {k: sum(row[k] for row in rows) for k in rows[0]}

    windows = []
    for group in zip(*(r["windows"] for r in runs), strict=True):
        extra = {}
        for name in group[0]["more_sensors"]:
            extra[name] = pooled([m["more_sensors"][name]["remaining"] for m in group])
        windows.append(
            dict(retained=group[0]["retained"], witnesses=pooled([m["witnesses"] for m in group]), extra=extra)
        )
    summary = {k: sum(r[k] for r in runs) for k in ("success", "total", "both", "conflicts", "verified_pairs")}
    print("Cohort", names, summary, sum(predictions), len(predictions))
    summary.update(
        dt=runs[0]["dt"],
        runs=names,
        matched=int(sum(predictions)),
        choices=len(predictions),
        margin=stats(np.asarray(kept)),
        profile=base,
        windows=windows,
        deployment_ready=False,
    )
    if "step" in runs[0]:
        summary["step"] = {
            k: sum(r["step"][k] for r in runs)
            for k in ("continuation", "motion_with_contact", "pairs_with_contact", "complete", "both", "certified")
        }
        summary["step"]["retained"] = {
            n: sum(len(r["step"]["certified_by_window"][n]) for r in runs) for n in (1, 2, 3, 4)
        }
    if save:
        target = (root / names[0]).resolve() / "cohort.json"
        target.write_text(json.dumps(summary, default=ex.lt.plain, indent=2, allow_nan=False))
    return summary


def compare_rules(root, names, save=False):
    """Keep the excitation, placement, pulse per foot and subsequent gait fixed.

    The actuator command at -60 ms may be retained or ignored. Because each
    run executes its entire prefix again, also report physical differences
    at commitment rather than assuming deterministic solver replay.
    """
    result = cohort(root, names, save)
    summary = {}
    for key, rule in (("", "history"), ("f0", "right"), ("f1", "left")):
        table, residual = [], []
        for tag in names:
            original = (root / tag).resolve()
            trial = (root / (tag + key)).resolve()
            assert original.is_relative_to(ROOT) and trial.is_relative_to(ROOT)
            specs = [json.loads((f / "settings.json").read_text())["spec"] for f in (original, trial)]
            base, test = specs
            assert base["release"]["history"][0] == 3
            if key:
                side = int(key[-1])
                del base["release"]["history"]
                base["release"]["constant"] = side
                base["tag"] += key
            assert base == test
            z0, z = [dict(np.load(f / "approach.npz")) for f in (original, trial)]
            assert np.array_equal(z["profile"], z0["profile"])
            assert float(z["step"]) == float(z0["step"])
            p, p0 = z["pair"], z0["pair"]
            delta = abs(z["state"][-1, p] - z0["state"][-1, p0])
            residual.extend(
                np.stack(
                    [
                        delta[..., :3].max(-1),
                        delta[..., 7:10].max(-1),
                        delta[..., 39:51].max(-1),
                        abs(z["water"][-1, p, 3] - z0["water"][-1, p0, 3]),
                    ],
                    -1,
                ).reshape(-1, 4)
            )
            q0, q = [dict(np.load(f / "lift.npz")) for f in (original, trial)]
            if key:
                assert (q["foot"] == side).all()
                assert np.allclose(q["pulse"], q["pulse"][:, :1], rtol=0, atol=1.0e-6)
                ref = q0["pulse"][:, q0["foot"] == side]
                assert np.allclose(ref, q["pulse"][:, :1], rtol=0, atol=1.0e-6)
            g = ex.lift(z, p, q)
            s = step(trial, z, q, g)
            passed = np.load(trial / "next.npz")["passed"][p]
            strict = g["success"] & passed
            ordinary = g["safety"] & g["contacts"] & passed
            table.append(
                dict(
                    trials=int(p.size),
                    precision=s["complete"],
                    pairs_precision=s["both"],
                    motion=s["motion_with_contact"],
                    pairs_motion=s["pairs_with_contact"],
                    continuation=s["continuation"],
                    pairs_continuation=int(passed.all(1).sum()),
                    total_contact=int((g["safety"] & g["contacts"]).sum()),
                    positive=int((strict & (z["water"][-1, p, 3] > 0)).sum()),
                    negative=int((strict & (z["water"][-1, p, 3] < 0)).sum()),
                )
            )
            assert s["pairs_with_contact"] == ordinary.all(1).sum()
        measures = ("position_m", "velocity_ms", "joint_rad", "water_ms")
        summary[rule] = {k: sum(r[k] for r in table) for k in table[0]}
        summary[rule]["at_release"] = {k: stats(v) for k, v in zip(measures, np.stack(residual).T, strict=True)}
    print("Same pulses and profiles", {k: (v["pairs_motion"], v["pairs_precision"]) for k, v in summary.items()})
    result.update(policies=summary)
    if save:
        path = root / names[0] / "rules.json"
        path.write_text(json.dumps(result, default=ex.lt.plain, indent=2, allow_nan=False))
    return result


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("runs", nargs="+")
    args.add_argument("--save", action="store_true")
    args.add_argument("--combine", action="store_true")
    args.add_argument("--rules", action="store_true", help="Compare held-out history and two constant choices")
    opt = args.parse_args()
    if opt.rules:
        compare_rules(ROOT, opt.runs, opt.save)
        raise SystemExit
    if opt.combine:
        cohort(ROOT, opt.runs, opt.save)
        raise SystemExit
    for trial in opt.runs:
        folder = (ROOT / trial).resolve()
        assert folder.is_relative_to(ROOT)
        assess(folder, opt.save)
