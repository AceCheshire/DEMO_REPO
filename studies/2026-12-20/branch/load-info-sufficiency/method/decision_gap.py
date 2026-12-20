"""Lower bound on a shared release vs two measured alternatives, with no preset precision budget.

Let e be oriented so the third support gives a positive normal moment about
the initial support diagonal for the chosen foot. Let b=H(0)+T*G(0) on e.
For a trajectory its *total* external nongravitational angular impulse I is
H(T)-H(0)-integral G, regardless of how the controller reacts. Then

    b <= |H(T)| + MgT||mean(COM_xy)-COM_xy(0)|| + [-I]_+ .

The last term charges any net impulse in the direction unavailable from an
ideal third unilateral contact. It can be supplied, for instance, by contact
migration. Price it explicitly so no lower limit on support is needed. The
same argument controls the three worst components separately. This is a
performance lower bound for a specified decision, not a fall predictor.
"""

import argparse
import json
from itertools import product
from pathlib import Path

import numpy as np

import catch_test as ct
import excitation as ex
import lift_theory as lt
import observation_audit as audit

ROOT = Path(__file__).resolve().parent / "runs"
L = float(ct.T * ct.MASS * np.linalg.norm(lt.GRAV))
SCALES = [ct.TOL, 0.001, 0.002, 0.005, 0.01, 0.02]


def terms(final_h, drift, effort):
    return np.stack([abs(final_h), L * drift, np.maximum(-effort * ct.T, 0.0)], -1)


def compare(path, initial, price, allowed, info, chosen, use, zero, residual):
    """Axes pair, scenario, proposed foot for initial and pair, scenario, metric for price."""
    assert initial.shape[1:] == (2, 4)
    assert price.shape == (len(initial), 2, 3)
    assert (np.isfinite(price) & (price >= 0)).all() and np.isfinite(initial).all()
    actual = np.take_along_axis(initial, chosen[..., None], 2).squeeze(-1)
    cost = price.sum(2)
    assert np.max(actual - cost) < 1.0e-6
    # A distinct policy can be selected for each pair. Adversarial uncertainty
    # between the two members remains for policies with the same information.
    bound = np.maximum(initial.max(1), 0).min(1)
    upper = cost.max(1)
    worst_components = price.max(1)
    margin = bound - upper
    box = bound - worst_components.sum(1)
    # A stronger stress on the measurement audit charges any difference
    # between force-based and momentum-based estimates to the upper cost.
    cautious = bound - (cost + ct.T * abs(residual)).max(1)
    assert np.all(box <= margin + 1.0e-9)
    assert np.all(cautious <= margin + 1.0e-9)
    valid = allowed.all(1) & use & (chosen[:, 0] != chosen[:, 1])
    with_gain = valid & (margin > ct.TOL)
    no_momentum = np.maximum(zero.max(1), 0).min(1)
    ids = np.flatnonzero(with_gain)
    example = None
    if len(ids):
        i = ids[np.argmax(margin[ids])]
        example = dict(
            id=i,
            start=initial[i],
            component_cost=price[i],
            selected=chosen[i],
            upper=upper[i],
            bound=bound[i],
            max_components=worst_components[i],
            gap=margin[i],
            box=box[i],
            mm=1000 * margin[i] / L,
            discrepancy_Nm=residual[i],
        )
    wider = [int((valid & (margin > t)).sum()) for t in SCALES]
    return dict(
        source=path,
        n=len(valid),
        accepted=int(valid.sum()),
        gap=int(with_gain.sum()),
        box=int((valid & (box > ct.TOL)).sum()),
        after_discrepancy=int((valid & (cautious > ct.TOL)).sum()),
        only_with_velocity=int((with_gain & (no_momentum <= upper + ct.TOL)).sum()),
        larger_than=wider,
        order=info,
        example=example,
        lower_Nms=audit.stats(bound[valid]),
        observed_upper_Nms=audit.stats(upper[valid]),
        margin_Nms=audit.stats(margin[valid]),
        positive_mm=audit.stats(1000 * margin[with_gain] / L),
        proof=dict(
            accepted=valid,
            pair_lower=bound,
            lower_each=initial,
            component_cost=price,
            choice=chosen,
            advantage=margin,
            conservative=cautious,
            discrepancy_Nm=residual,
            zero_bound=no_momentum,
            box=box,
        ),
    )


def active(run, length):
    folder = (ROOT / run).resolve()
    assert folder.is_relative_to(ROOT)
    z = dict(np.load(folder / "approach.npz"))
    r = dict(np.load(folder / "lift.npz"))
    p = z["pair"]
    a = ex.paired(z, p)
    g = ex.lift(z, p, r)
    vel = z["water"][-1, p, 3]
    ok = g["contacts"] & g["safety"]
    # Eligibility is independent of the earlier drift and reserve thresholds.
    x, known, _ = audit.limits(z)
    use = a["have"][-1] & (vel.prod(1) < 0) & known[-length:].all(0) & (abs(x[-length:]).max((0, 2)) <= 1)
    pos = z["feet"][-1].astype(float).copy()
    pos[..., 2] = [1.05, 1.05, 0.9, 0.9]
    diagonal = pos[:, [2, 3, 3, 2]] - pos[:, [1, 0, 0, 1]]
    direction = diagonal / np.linalg.norm(diagonal, axis=-1, keepdims=True)
    arm = ct.MASS * np.linalg.norm(np.cross(direction, lt.GRAV), axis=-1)
    before, mute, _ = ex.row_state({k: v[-1:] for k, v in z.items() if k in ["state", "feet", "water", "moments"]})
    correction = ct.T * (ct.SUPPORT - arm * ct.DRIFT)
    initial = (before[0] - correction)[p]
    zero = (mute[0] - correction)[p]
    price = terms(g["end"], g["mean_com"], g["effective_reserve"])
    delta = g["contact_reserve"] - g["effective_reserve"]
    result = compare(
        run,
        initial,
        price,
        ok,
        dict(ticks=length, dt=float(r["step"]), patch="patch_moment" in r),
        g["foot"],
        use,
        zero,
        delta,
    )
    conflict = g["decisive"] & use
    ratio = abs(x[-length:]).max((0, 2))
    noise = 0.5 * np.ptp(x[-length:], axis=0).max(-1)
    result["proof"].update(
        precision=conflict,
        margin=a["geometric"][-1],
        scale=ratio,
        varying=noise,
        sign_mismatch=g["foot"] % 2 != (vel < 0),
    )
    if (folder / "next.npz").exists():
        step = audit.step(folder, z, r, g)
        completed = np.zeros(len(p), dtype=bool)
        completed[step["pair_contact_ids"]] = True
        full = completed & result["proof"]["accepted"]
        result["proof"]["continued"] = full
        result["direct_step"] = dict(
            executed=int(full.sum()),
            lower_bound=int((full & (result["proof"]["advantage"] > ct.TOL)).sum()),
            after_charge=int((full & (result["proof"]["conservative"] > ct.TOL)).sum()),
            conditional_ids=step["certified_by_window"].get(length, []),
        )
    return result, z["profile"].copy()


def twins(run):
    folder = (ROOT / run).resolve()
    assert folder.is_relative_to(ROOT)
    data = dict(np.load(folder / "response.npz"))
    z = ct.evaluate(data)
    o = z["indexing"]
    robot = data["state"][0, o]
    visible = np.concatenate((robot[..., :26], robot[..., 39:]), axis=-1)
    assert (visible == visible[:, :1, :1]).all()
    assert abs(data["q"][o]).max() < 1e-15  # cos(pi/2) in the requested phase
    assert (robot[..., :33] == robot[:, :1, :1, :33]).all()
    assert (robot[..., 36:] == robot[:, :1, :1, 36:]).all()
    assert np.all(data["v"][o[:, :, 0]] < 0) and np.all(data["v"][o[:, :, 1]] > 0)
    assert (data["pulse"][:, o][:, :, :, 0] == data["pulse"][:, o][:, :, :, 1]).all()
    initial = (z["initial_H"] + ct.T * z["initial_G"]).transpose(0, 2, 1)
    # The copies differ only by equal, opposite modal velocities. Their mean
    # removes that contribution to initial H while preserving the geometry.
    zero = np.broadcast_to(initial.mean(1, keepdims=True), initial.shape)
    chosen = np.tile([3, 2], (len(o), 1))

    def pick(v):
        return v[np.arange(len(o))[:, None], chosen, np.arange(2)]

    allowed = pick(z["safety"] & z["contact"])
    price = terms(pick(z["end_H"]), pick(z["avg_com"]), pick(z["effective"]))
    delta = pick(z["residual"])
    result = compare(
        run,
        initial,
        price,
        allowed,
        dict(dt=float(data["step"]), robot_equal=True, patch="patch_moment" in data),
        chosen,
        np.ones(len(o), bool),
        zero,
        delta,
    )
    result["proof"].update(
        precision=pick(z["good"]).all(1) & z["excluded"],
        margin=z["lower"] - ct.H_MAX - ct.TOL,
    )
    return result, np.concatenate(
        [robot.reshape(len(o), -1), data["pulse"][:, o].swapaxes(0, 1).reshape(len(o), -1)], axis=1
    )


def cross(left, right):
    a, b = left["proof"], right["proof"]
    valid = a["accepted"] & b["accepted"] & (a["choice"] == b["choice"]).all(1)

    def count(item):
        return int((valid & (np.minimum(a[item], b[item]) > ct.TOL)).sum())

    bound = np.minimum(a["pair_lower"], b["pair_lower"])
    price = np.maximum(a["component_cost"].max(1), b["component_cost"].max(1))
    upper = np.maximum(a["component_cost"].sum(2).max(1), b["component_cost"].sum(2).max(1))
    gap = bound - upper
    hit = valid & (gap > ct.TOL)
    box = bound - price.sum(1)
    # Allow the comparison to use exactly one budget at both resolutions.
    # Even charge the largest absolute force-reconstruction discrepancy for
    # either velocity, in either solver, to the action with the larger cost.
    penalty = ct.T * np.maximum(abs(a["discrepancy_Nm"]).max(1), abs(b["discrepancy_Nm"]).max(1))
    safe_gap, safe_box = gap - penalty, box - penalty
    witness = valid & (safe_box > ct.TOL)
    assert np.all(safe_box <= safe_gap + 1.0e-9)
    examples = np.flatnonzero(witness)
    precision = a["precision"] & b["precision"] & valid
    strict = precision & (np.minimum(a["margin"], b["margin"]) > 0.05 * ct.T) & (penalty <= 0.05 * ct.T)
    example = None
    if len(examples):
        i = examples[np.argmax(safe_box[examples])]
        example = dict(
            index=i,
            choice=a["choice"][i],
            shared_lower=bound[i],
            upper=upper[i],
            max_components=price[i],
            discrepancy_charge=penalty[i],
            remaining_gap=safe_gap[i],
            remaining_box=safe_box[i],
            lower_without_initial_modal_velocity=[arm["zero_bound"][i] for arm in (a, b)],
        )
    result = dict(
        accepted=int(valid.sum()),
        each=count("advantage"),
        box_each=count("box"),
        force_check_each=count("conservative"),
        same_budget=int(hit.sum()),
        same_box=int((valid & (box > ct.TOL)).sum()),
        charged=int((valid & (safe_gap > ct.TOL)).sum()),
        charged_box=int(witness.sum()),
        charged_larger=[int((valid & (safe_gap > t)).sum()) for t in SCALES],
        charged_box_larger=[int((valid & (safe_box > t)).sum()) for t in SCALES],
        charged_example=example,
        charged_ids=np.flatnonzero(valid & (safe_gap > ct.TOL)),
        charged_box_ids=examples,
        precision_ids=np.flatnonzero(precision),
        precision_stress_ids=np.flatnonzero(strict),
        precision_and_cost_ids=np.flatnonzero(precision & witness),
        positive_mm=audit.stats(1000 * gap[hit] / L),
        larger_than=[int((valid & (gap > t)).sum()) for t in SCALES],
        same_ids=np.flatnonzero(hit),
    )
    if "varying" in a:
        result["history"] = [
            dict(
                share=fraction,
                precision=int((precision & (np.maximum(a["varying"], b["varying"]) <= fraction)).sum()),
                component_gain=int((witness & (np.maximum(a["varying"], b["varying"]) <= fraction)).sum()),
            )
            for fraction in (0, 0.1, 0.25, 0.5, 0.75, 1)
        ]
    if all("continued" in arm for arm in (a, b)):
        full = valid & a["continued"] & b["continued"]
        conditional = np.intersect1d(left["direct_step"]["conditional_ids"], right["direct_step"]["conditional_ids"])
        result["direct_step"] = dict(
            continued=int(full.sum()),
            after_charge=int((full & (safe_gap > ct.TOL)).sum()),
            after_charge_box=int((full & (safe_box > ct.TOL)).sum()),
            after_charge_ids=np.flatnonzero(full & (safe_gap > ct.TOL)),
            conditional_ids=conditional,
            both_claims=np.flatnonzero(full & precision & witness),
        )
    return result


def run_study(trials, length, path=None):
    assert len(trials) in (1, 2)
    arms = []
    prior = None
    for trial in trials:
        record, key = twins(trial) if length == 0 else active(trial, length)
        if prior is not None:
            assert key.shape == prior.shape
            if length:
                assert np.array_equal(key, prior)
            else:
                assert np.max(abs(key - prior)) < 1.0e-5, np.max(abs(key - prior))
        prior = key
        arms.append(record)
        print(
            record["source"],
            "valid",
            record["accepted"],
            "gap",
            record["gap"],
            "box",
            record["box"],
            "robust",
            record["after_discrepancy"],
            "only v",
            record["only_with_velocity"],
        )
    result = dict(arms=arms, scale=L, tolerance=ct.TOL, cutoffs=SCALES, dt_window=ct.T, deployment_ready=False)
    if len(arms) == 2:
        value = cross(*arms)
        result.update(comparison=value)
        print({k: v for k, v in value.items() if isinstance(v, int)}, value["larger_than"])
    if path:
        assert path.parent.is_relative_to(ROOT)
        path.write_text(json.dumps(result, default=lt.plain, indent=2, allow_nan=False))
    return result


def series(cases, length, save=False):
    """Pair fresh, disjoint batches at both integration steps before pooling them."""
    if not cases or len(cases) % 2:
        raise ValueError("Supply alternating 5 ms and 2.5 ms run paths")
    seen = set()
    matched, records, recipes, steps = [], [], [], []
    errors, old_errors = [], []
    for left, right in zip(cases[::2], cases[1::2], strict=True):
        dirs = [(ROOT / t).resolve() for t in (left, right)]
        assert all(f.is_relative_to(ROOT) for f in dirs)
        specs = [json.loads((f / "settings.json").read_text())["spec"] for f in dirs]
        assert specs[0]["seed"] == specs[1]["seed"]
        for spec in specs:
            recipes.append({k: v for k, v in spec.items() if k not in {"reference", "tag", "seed"}})
            assert recipes[-1] == recipes[0]
        if length:
            assert specs[0]["independent"]
            inputs = np.load(dirs[0] / "approach.npz")["profile"].T
        else:
            inputs = np.load(dirs[0] / "response.npz")
            ids = np.lexsort((inputs["slot"], inputs["group"])).reshape(-1, 4, 2)[:, 0, 0]
            inputs = inputs["state"][0, ids]
        for x in inputs:
            assert x.tobytes() not in seen
            seen.add(x.tobytes())
        for folder in dirs:
            if length:
                z = dict(np.load(folder / "approach.npz"))
                r = dict(np.load(folder / "lift.npz"))
                assert "patch_moment" in r
                g = ex.lift(z, z["pair"], r)
                errors.append(g["contact_reserve"] - g["effective_reserve"])
                old_errors.append(g["mean_location_reserve"] - g["effective_reserve"])
                if (folder / "next.npz").exists():
                    steps.append(audit.step(folder, z, r, g))
            else:
                q = ct.evaluate(dict(np.load(folder / "response.npz")))
                assert q["direct_patches"]
                errors.append(q["residual"])
                old_errors.append(q["average_point"] - q["effective"])
        path = dirs[1] / f"gap-{length}.json" if save else None
        result = run_study([left, right], length, path)
        a, b = result["arms"]
        assert np.allclose([a["order"]["dt"], b["order"]["dt"]], [0.005, 0.0025])
        assert len(inputs) == a["n"] == b["n"]
        matched.append(result["comparison"])
        records.extend(result["arms"])

    def pooled(index):
        rows = records[index::2]
        return {
            **{key: sum(r[key] for r in rows) for key in ("accepted", "gap", "box", "after_discrepancy")},
            "precision": sum(int(r["proof"]["precision"].sum()) for r in rows),
            "median_patch_Nm": float(np.median(abs(np.stack(errors[index::2])))),
            "median_average_Nm": float(np.median(abs(np.stack(old_errors[index::2])))),
            "maximum_patch_Nm": float(np.max(abs(np.stack(errors[index::2])))),
        }

    summary = dict(
        runs=cases,
        observations=length,
        n=len(seen),
        limits=SCALES,
        coarse=pooled(0),
        fine=pooled(1),
        joint={
            key: int(sum(r[key] for r in matched))
            for key in ("accepted", "same_budget", "same_box", "charged", "charged_box")
        },
        cost_larger=np.sum([r["charged_larger"] for r in matched], axis=0),
        box_larger=np.sum([r["charged_box_larger"] for r in matched], axis=0),
        deployment_ready=False,
    )
    for key in ("precision", "precision_stress", "precision_and_cost"):
        summary["joint"][key] = sum(len(r[key + "_ids"]) for r in matched)
    if length:
        summary["noise"] = [
            dict(share=values[0]["share"], **{k: sum(v[k] for v in values) for k in ("precision", "component_gain")})
            for values in zip(*(r["history"] for r in matched), strict=True)
        ]
    if steps:
        assert len(steps) == len(cases)
        counts = ("continuation", "motion_with_contact", "pairs_with_contact", "complete", "both", "certified")
        for key, first in [("coarse", 0), ("fine", 1)]:
            summary[key]["step"] = {item: sum(r[item] for r in steps[first::2]) for item in counts}
        summary["joint"]["step"] = {
            k: sum(int(v[k]) if np.isscalar(v[k]) else len(v[k]) for v in [r["direct_step"] for r in matched])
            for k in ("continued", "after_charge", "after_charge_box", "both_claims", "conditional_ids")
        }
    print("Joint", summary["n"], summary["joint"])
    if save:
        target = ROOT / cases[1] / f"paired-{length}.json"
        target.write_text(json.dumps(summary, indent=2, default=lt.plain, allow_nan=False))
    return summary


def contract_inputs(run, length):
    """Extract the terms of the four per-foot inequalities and the measured informed costs."""
    folder = (ROOT / run).resolve()
    assert folder.is_relative_to(ROOT)
    with np.load(folder / "approach.npz") as data, np.load(folder / "lift.npz") as release:
        z, pulse = dict(data), dict(release)
    assert "patch_moment" in pulse
    p = z["pair"]
    g = ex.lift(z, p, pulse)
    ids = audit.step(folder, z, pulse, g)["pair_contact_ids"]
    step = np.zeros(len(p), dtype=bool)
    step[ids] = True
    x, known, _ = audit.limits(z)
    assert 0 < length <= len(known)
    ok = ex.paired(z, p)["have"][-1] & known[-length:].all(0) & (abs(x[-length:]).max((0, 2)) <= 1)
    ok &= (z["water"][-1, p, 3].prod(1) < 0) & (g["foot"][:, 0] != g["foot"][:, 1])
    # At rho=0 the new calculation must reproduce the earlier step-by-step audit.
    reference = step & ok & g["decisive"]
    last = {k: z[k][-1:] for k in ("feet", "state", "water", "moments")}
    need, muted, _ = ex.row_state(last)
    corners = last["feet"][0].astype(float)
    corners[:, :, 2] = [1.05, 1.05, 0.90, 0.90]
    axis = corners[:, [2, 3, 3, 2]] - corners[:, [1, 0, 0, 1]]
    axis /= np.linalg.norm(axis, axis=-1, keepdims=True)
    lever = ct.MASS * np.linalg.norm(np.cross(axis, lt.GRAV), axis=-1)
    shift = ct.H_MAX + ct.T * (ct.SUPPORT + lever * ct.DRIFT)
    return (
        z["profile"].T,
        float(pulse["step"]),
        dict(
            reference=reference,
            ready=ok,
            step=step,
            foot=g["foot"],
            need=need[0, p],
            mute=muted[0, p],
            shift=shift[p],
            spin=abs(g["end"]).max(1),
            drift=g["mean_com"].max(1),
            reserve=np.minimum(g["contact_reserve"], g["effective_reserve"]).min(1),
        ),
    )


def evaluate_box(b, rho):
    """Uniform certificate over all independent relative changes of h, d, r up to rho."""
    assert 0 <= rho <= 1
    threshold = ct.H_MAX + ct.TOL
    change = rho * b["shift"]
    # Larger terminal budget, larger COM budget and smaller reserve weaken every exclusion.
    # The opposite corner makes the two measured steps and the velocity-deletion control hardest.
    split = (b["need"] - change).max(2).min(-1) > threshold
    each = (b["need"] + change).min(-1).max(-1) < threshold
    muted = (b["mute"] + change).max(2).min(-1) <= threshold
    mirror = (b["mute"] + abs(b["need"] - b["mute"]) - change).min((2, 3)) > threshold
    step = b["step"] & (b["spin"] <= (1 - rho) * ct.H_MAX)
    step &= (b["drift"] <= (1 - rho) * ct.DRIFT) & (b["reserve"] >= (1 + rho) * ct.SUPPORT)
    exclude = b["ready"] & split
    positive = exclude & step & each
    return dict(
        excluded=exclude.all(1),
        informed=positive.all(1),
        deletion=(positive & muted).all(1),
        reflection=(positive & mirror).all(1),
        mechanism=(positive & muted & mirror).all(1),
    )


def corner_check(b, rho):
    """Independently evaluate the eight corner contracts using their physical units."""
    h_cost = ct.H_MAX
    r_cost = ct.T * ct.SUPPORT
    d_cost = b["shift"] - h_cost - r_cost
    active = np.ones(len(b["ready"]), dtype=bool)
    result = dict(excluded=active.copy(), informed=active.copy(), mechanism=active.copy())
    for h, d, r in product((1 - rho, 1 + rho), repeat=3):
        offset = r_cost * (r - 1) - d_cost * (d - 1)
        limit = h * h_cost + ct.TOL
        need, zero = b["need"] + offset, b["mute"] + offset
        split = ((need > limit).any(2)).all(2)
        possible = (need < limit).any(3).all(2)
        deletion = (zero <= limit).all(2).any(2)
        reflection = (np.maximum(need, 2 * zero - need) > limit).all((2, 3))
        verified = b["step"] & (b["spin"] <= h * h_cost) & (b["drift"] <= d * ct.DRIFT)
        verified &= b["reserve"] >= r * ct.SUPPORT
        ok = b["ready"] & split
        result["excluded"] &= ok.all(1)
        result["informed"] &= (ok & verified & possible).all(1)
        result["mechanism"] &= (ok & verified & possible & deletion & reflection).all(1)
    analytic = evaluate_box(b, rho)
    assert all(np.array_equal(v, analytic[k]) for k, v in result.items())


def contract_box(cases, length, save=False):
    """Retain the same histories, control inputs and decisions throughout each parameter box."""
    assert cases and len(cases) % 2 == 0 and length > 0
    rows, seen, protocols = [], set(), []
    for i in range(0, len(cases), 2):
        a, dt, left = contract_inputs(cases[i], length)
        b, ds, right = contract_inputs(cases[i + 1], length)
        for run in cases[i : i + 2]:
            spec = json.loads((ROOT / run / "settings.json").read_text())["spec"]
            assert spec["independent"]
            protocols.append({k: v for k, v in spec.items() if k not in {"reference", "tag", "seed"}})
            assert protocols[-1] == protocols[0]
        assert np.allclose([dt, ds], [0.005, 0.0025]) and np.array_equal(a, b)
        assert np.array_equal(left["foot"], right["foot"])
        for profile in a:
            assert profile.tobytes() not in seen
            seen.add(profile.tobytes())
        rows.append({k: np.stack([left[k], right[k]], 1) for k in left})
    data = {k: np.concatenate([r[k] for r in rows]) for k in rows[0]}
    n = len(data["ready"])
    assert n == len(seen)
    baseline = evaluate_box(data, 0.0)
    assert np.array_equal(baseline["mechanism"], data["reference"].all(1))
    for radius in (0.0, 0.05, 0.10, 0.15, 0.20, 0.30, 0.45):
        corner_check(data, radius)
    previous = baseline
    trace = []
    for tick in range(101):
        result = evaluate_box(data, tick / 100)
        assert all(not (v & ~previous[k]).any() for k, v in result.items())
        trace.append(dict(percent=tick, **{k: int(v.sum()) for k, v in result.items()}))
        previous = result
    selected = {
        str(k): {name: np.flatnonzero(flag) for name, flag in evaluate_box(data, k / 100).items()}
        for k in (0, 5, 10, 15, 20, 25, 30, 40, 50)
    }
    report = dict(
        runs=cases,
        n=n,
        observations=length,
        deployment_ready=False,
        nominal=dict(terminal=ct.H_MAX, mean_displacement=ct.DRIFT, reserve=ct.SUPPORT, tolerance=ct.TOL),
        ordering="Pairs in argument order, then original pair index, zero based.",
        counts=trace,
        ids=selected,
    )
    print("Uniform threshold test", n, [trace[k] for k in range(0, 26, 5)])
    if save:
        path = (ROOT / cases[1] / f"contracts-{length}.json").resolve()
        assert path.is_relative_to(ROOT)
        path.write_text(json.dumps(report, indent=2, default=lt.plain, allow_nan=False))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trials", nargs="+")
    parser.add_argument("--ticks", type=int, default=0, help="Zero selects the exact-state velocity-only experiment")
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--series", action="store_true", help="Alternating 5 ms and 2.5 ms trials")
    parser.add_argument("--contracts", action="store_true", help="Full steps across a box of precision requirements")
    cases = parser.parse_args()
    assert cases.ticks >= 0
    if cases.contracts:
        contract_box(cases.trials, cases.ticks, cases.save)
        raise SystemExit
    if cases.series:
        series(cases.trials, cases.ticks, cases.save)
        raise SystemExit
    target = (ROOT / cases.trials[-1] / f"gap-{cases.ticks}.json").resolve() if cases.save else None
    run_study(cases.trials, cases.ticks, target)
