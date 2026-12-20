"""Audit a release deadline, a preparation budget and matched rigid-load controls.

The controller initially retains two joint targets and two bounded-error
readings. It may follow the specified neutral or active command sequence and
collect further readings. A common observation prefix plus exclusion of all
four feet at every decision instant precludes a guarantee by that deadline
on this input sequence. The separate momentum bound applies to any preparation
that still commits to a common foot. Matched controls replay joint targets
with the internal mass physically locked.
"""

import argparse
import json
from pathlib import Path

import numpy as np

import excitation as ex
import observation_audit as audit

ROOT = Path(__file__).resolve().parent / "runs"


def trial(name):
    folder = (ROOT / name).resolve()
    assert folder.is_relative_to(ROOT)
    spec = json.loads((folder / "settings.json").read_text())["spec"]
    assert not spec.get("free", 0) and spec["tail"] >= 2 and spec["independent"]
    z = dict(np.load(folder / "approach.npz"))
    return folder, spec, z


def limits(z, index, prepare=None):
    a = ex.paired(z, z["pair"])
    diff, identical, _ = audit.limits(z)
    # Include both readings available at the first decision, then retain
    # every new reading. No information is forgotten while waiting.
    first = index - 1
    assert first >= 0 and identical[first:].all()
    target = np.broadcast_to(z["targets"][first], z["targets"][first:].shape).copy()
    if prepare is not None:
        import pulse_fit

        correction = pulse_fit.prep_table(prepare).astype(target.dtype).reshape(-1, 1, 12)
        assert len(correction) + 2 == len(target)
        target[2:] += correction
    assert np.array_equal(z["targets"][first:], target)
    assert np.all(z["targets"][first:] == z["targets"][first:, :1])
    x = diff[first:]
    scale = np.maximum.accumulate(abs(x).max(2), axis=0)[1:]
    varying = 0.5 * (np.maximum.accumulate(x, 0) - np.minimum.accumulate(x, 0)).max(2)[1:]
    compatible = scale <= 1
    stable = np.logical_and.accumulate(a["have"][index:], axis=0)
    if prepare is not None:
        w = z["preparation_velocity"]
        ok = (np.linalg.norm(w[:, :, :3], axis=2) < 0.12) & (np.linalg.norm(w[:, :, 3:], axis=2) < 0.55)
        valid = ok[:, z["pair"]].all(2).reshape(len(correction), -1, len(z["pair"])).all(1)
        stable[1:] &= np.logical_and.accumulate(valid, axis=0)
    # Form a numerical lower bound for each state before maximizing over
    # hidden states. The support diagonal differs between the four choices.
    needed = a["need"][index:]
    foot = np.maximum(needed.max(2), 0)
    value = foot.min(-1)
    excluded = value > ex.test.H_MAX + ex.test.TOL
    all_times = np.logical_and.accumulate(excluded, axis=0)
    certificate = compatible & stable & all_times
    witness = certificate & a["conflict"][index][None] & (a["mirror"][index] > 0).all(1)[None]
    assert np.array_equal(excluded, a["geometric"][index:] > 0)
    assert not (np.diff(certificate.astype(int), axis=0) > 0).any()
    return dict(
        stable=stable,
        compatible=compatible,
        varying=varying,
        foot=foot,
        value=value,
        excluded=excluded,
        certificate=certificate,
        witness=witness,
        threshold=scale,
        can=a["have"][index:],
        velocity=a["velocities"][index:],
        displacement=a["displacement"][index:],
    )


def scan(name, save=False):
    folder, spec, z = trial(name)
    index = spec["length"] + 1
    assert len(z["profile"]) == spec["length"] + spec["tail"]
    x = limits(z, index, spec.get("prepare"))
    rows = []
    for j, value in enumerate(x["value"]):
        live, allow = x["stable"][j], x["compatible"][j]
        cert = x["certificate"][j]
        rows.append(
            dict(
                delay_ms=j * 20,
                steady=int(live.sum()),
                ambiguous=int((live & allow).sum()),
                excluded_now=int((live & x["excluded"][j]).sum()),
                impossible_through_deadline=int(cert.sum()),
                initial_mirror=int(x["witness"][j].sum()),
                varying_quarter=int((cert & (x["varying"][j] <= 0.25)).sum()),
                feet_unresolved=((x["foot"][j] <= ex.test.H_MAX + ex.test.TOL) & live[:, None]).sum(0),
                speed=float(np.median(abs(x["velocity"][j]))),
                median_lower=float(np.median(value)),
                median_FR=float(np.median(x["foot"][j, :, 0])),
            )
        )
    result = dict(
        run=name,
        dt=float(z["step"]),
        n=len(z["pair"]),
        rows=rows,
        condition="After two readings follow the specified target sequence and retain every reading until release",
        prepare=spec.get("prepare"),
        deployment_ready=False,
    )
    if save:
        (folder / "wait.json").write_text(json.dumps(result, indent=2, default=ex.lt.plain, allow_nan=False))
    for row in rows:
        if row["delay_ms"] <= 260 or row["delay_ms"] % 100 == 0:
            print(
                row["delay_ms"],
                row["steady"],
                row["ambiguous"],
                row["excluded_now"],
                row["impossible_through_deadline"],
                row["feet_unresolved"].tolist(),
                round(row["median_FR"] * 1000, 1),
                round(row["speed"], 3),
            )
    return result


def outcome(name, delayed):
    folder, spec, z = trial(name)
    index = spec["length"] + 1
    assert spec["decision"] == len(z["profile"]) - 1
    prefix = limits(z, index, spec.get("prepare"))
    with np.load(folder / "lift.npz") as f:
        r = dict(f)
    omega = z["state"][-1, :, 10].astype(float)
    cfg = spec["release"]
    valid = np.ones(len(z["pair"]), dtype=bool)
    if delayed and "omega_x" in cfg:
        assert cfg["front"] and "history" not in cfg and "constant" not in cfg
        right = omega < cfg["omega_x"]
        assert np.array_equal(r["foot"], np.where(right, 0, 1))
        valid = (abs(omega - cfg["omega_x"]) > ex.EPS[3])[z["pair"]].all(1)
    elif delayed:
        assert "history" not in spec["release"] and "constant" in spec["release"]
        assert np.all(r["foot"] == spec["release"]["constant"])
        assert np.all(r["pulse"] == r["pulse"][:, :1])
    else:
        assert index == spec["decision"] and "history" in spec["release"]
    p = z["pair"]
    g = ex.lift(z, p, r)
    check = audit.step(folder, z, r, g)
    with np.load(folder / "next.npz") as rec:
        advanced = rec["passed"][p]
    steady = prefix["stable"][-1]
    strict = (advanced & g["success"]).all(1)
    normal = (advanced & g["safety"] & g["contacts"]).all(1)
    assert strict.sum() == check["both"] and normal.sum() == check["pairs_with_contact"]
    ok = strict & steady
    assert not (ok & prefix["excluded"][-1] & (g["foot"][:, 0] == g["foot"][:, 1])).any()
    return (
        spec,
        z,
        dict(
            robust=valid & ok,
            reliable=valid,
            steady=steady,
            contact=normal & steady,
            exact=ok,
            certified=ok & prefix["witness"][0] & g["decisive"],
            held=prefix["certificate"],
            initial=prefix["witness"][0],
            possible=~prefix["excluded"],
            error=prefix["threshold"],
        ),
    )


def compare(now, later):
    left, base, a = outcome(now, False)
    right, held, b = outcome(later, True)
    n = left["length"] + 2
    p = base["pair"]
    q = held["pair"]
    assert left["seed"] == right["seed"] and left["length"] == right["length"]
    assert left["width"] == right["width"] and left["dx_mm"] == right["dx_mm"]
    assert left["depth"] == right["depth"] and left["continue"] == right["continue"]
    assert base["step"] == held["step"] and np.array_equal(base["profile"], held["profile"][:n])
    assert np.all(held["profile"][n:] == 0)
    # Waveforms match exactly. Replaying the dynamics on the GPU can still
    # change the realized state. Also test the contradiction within the
    # delayed run itself, without copying it from the immediate simulation.
    deviation = {}
    identical = np.ones(len(p), dtype=bool)
    for key in ("state", "targets", "water", "feet", "moments", "rpy"):
        error = abs(base[key][n - 1, p] - held[key][n - 1, q])
        deviation[key] = audit.stats(error.reshape(len(p), -1).max(1))
        matching = base[key][n - 2 : n, p] == held[key][n - 2 : n, q]
        identical &= matching.reshape(2, len(p), -1).all((0, 2))
    overlap = b["initial"] & a["certified"]
    good = b["robust"] & overlap
    return dict(
        baseline=now,
        delayed=later,
        prefix_error=deviation,
        seed=left["seed"],
        dt=float(base["step"]),
        delay_ms=(right["tail"] - 2) * 20,
        paired=a["certified"],
        prior=overlap,
        robust=good,
        identical=identical,
        exact_replay=identical & good,
        conflict_then_pass=b["initial"] & b["robust"],
        sufficient=b["robust"],
        later_ok=b["exact"],
        later_contact=b["contact"],
        prior_ok=a["exact"],
        steady=b["steady"],
        reliable=b["reliable"],
        excluded=b["held"],
        through=b["held"] & good[None],
        exact_through=b["held"] & (identical & good)[None],
        pass_after=b["held"] & b["robust"][None],
        error=b["error"],
        choice=dict(right["release"], prepare=right.get("prepare")),
        waveforms=held["profile"][:n],
    )


def study(names, save=False):
    assert len(names) % 4 == 0
    records, sums, per_tick = [], {}, {}
    seeds = set()
    counts = (
        "paired",
        "prior",
        "robust",
        "sufficient",
        "later_ok",
        "later_contact",
        "prior_ok",
        "steady",
        "reliable",
        "identical",
        "exact_replay",
        "conflict_then_pass",
    )
    plan = None
    for i in range(0, len(names), 4):
        a, b = (compare(*names[j : j + 2]) for j in (i, i + 2))
        assert a["seed"] == b["seed"] and a["seed"] not in seeds
        seeds.add(a["seed"])
        assert a["dt"] > b["dt"] and np.array_equal(a["waveforms"], b["waveforms"])
        if plan is None:
            plan = (a["delay_ms"], a["choice"])
        assert plan == (a["delay_ms"], a["choice"]) == (b["delay_ms"], b["choice"])
        for row in (a, b):
            del row["waveforms"]
        valid = {k: a[k] & b[k] for k in counts}
        both = {k: a[k] & b[k] for k in ("excluded", "through", "exact_through", "pass_after")}
        both["all_initial"] = both["excluded"] & valid["prior"][None]
        by_deadline = {k: v.sum(1) for k, v in both.items()}
        for k, x in by_deadline.items():
            per_tick[k] = per_tick.get(k, 0) + x
        for key, row in (("coarse", a), ("fine", b), ("both", valid)):
            out = sums.setdefault(key, {})
            for k in counts:
                out[k] = out.get(k, 0) + int(row[k].sum())
        record = dict(
            seed=a["seed"],
            runs=names[i : i + 4],
            errors=[r["prefix_error"] for r in (a, b)],
            paired_ids=np.flatnonzero(valid["paired"]),
            robust_ids=np.flatnonzero(valid["robust"]),
            identical_ids=np.flatnonzero(valid["identical"]),
            exact_replay_ids=np.flatnonzero(valid["exact_replay"]),
            pass_ids=np.flatnonzero(valid["sufficient"]),
            conflict_then_pass_ids=np.flatnonzero(valid["conflict_then_pass"]),
            delay_ids=[np.flatnonzero(t) for t in both["through"]],
            n=len(a["paired"]),
        )
        records.append(record)
        print("Seed", a["seed"], "both", *(int(v.sum()) for v in valid.values()))
    total = dict(
        n=sum(r["n"] for r in records),
        decision=plan,
        counts=sums,
        deadlines=per_tick,
        records=records,
        deployment_ready=False,
    )
    if save:
        folder = (ROOT / names[3]).resolve()
        (folder / "comparison.json").write_text(json.dumps(total, indent=2, default=ex.lt.plain, allow_nan=False))
    print(sums, per_tick)
    return total


def budget(z, index, chosen):
    """Mechanical price of preparing a *common* first foot, for arbitrary preparation.

    K = H + T(G + r - L d) - h. Success requires K <= 0 at commitment.
    Freeze the old diagonal, then separately charge its change. An initial
    positive min_foot max_state K is a lower bound on the change needed
    by any feedback, waiting or preparation that still commits to a common
    foot. The deadline test additionally assumes a specified input prefix.
    """
    p = z["pair"]
    seq = {k: z[k][[index, -1]] for k in ("feet", "moments", "state", "water")}
    stationary = np.repeat(seq["feet"][:1], 2, axis=0)
    actual = ex.row_state(seq)[0] - ex.test.H_MAX
    fixed, muted, _ = ex.row_state(dict(seq, feet=stationary))
    fixed -= ex.test.H_MAX
    muted -= ex.test.H_MAX
    assert np.allclose(actual[0], fixed[0])
    # Use the original endpoints and their discrete tread heights.
    feet = stationary[0].astype(float)
    feet[:, :, 2] = [1.05, 1.05, 0.90, 0.90]
    pivot = feet[:, [1, 0, 0, 1]]
    line = feet[:, [2, 3, 3, 2]] - pivot
    sign = np.sign(np.cross(line, feet[:, ::-1] - pivot)[:, :, 2])
    e = line * sign[:, :, None] / np.linalg.norm(line, axis=2)[:, :, None]
    m0, m1 = seq["moments"].astype(float)
    delta = m0 - m1
    h = (e * (delta[:, None, 3:6] + np.cross(ex.test.CENTER - pivot, delta[:, None, :3]))).sum(-1)
    grav = ex.test.T * (e * np.cross(delta[:, None, 6:], ex.lt.GRAV)).sum(-1)
    axis = fixed[1] - actual[1]
    water = (fixed[0] - muted[0]) - (fixed[1] - muted[1])
    assert np.max(abs(actual[0] - actual[1] - (h + grav + axis))) < 1e-7
    scale = ex.test.MASS * ex.test.T * np.linalg.norm(ex.lt.GRAV)
    movement = np.linalg.norm(delta[:, 6:8], axis=1) / ex.test.MASS
    cap = abs(h) + scale * movement[:, None] + abs(axis)
    assert (abs(actual[0] - actual[1]) <= cap + 1e-7).all()
    required = actual[0, p].max(1).min(-1)
    critical = p[np.arange(len(p)), actual[0, p, chosen].argmax(1)]
    gate = actual[0, critical, chosen]
    final = actual[1, critical, chosen]
    assert (gate >= required - 1e-7).all()
    return dict(
        price=required,
        final_price=actual[1, p].max(1).min(-1),
        chosen_price=gate,
        final=final,
        com_equivalent_mm=np.maximum(0, required) * 1000 / scale,
        change=gate - final,
        momentum=h[critical, chosen],
        relative_mode=water[critical, chosen],
        rest=h[critical, chosen] - water[critical, chosen],
        gravity=grav[critical, chosen],
        axis=axis[critical, chosen],
        peak_budget=cap[p, chosen].max(1),
        com_mm=movement[p].max(1) * 1000,
        spin=np.linalg.norm(z["state"][-1, p, 10:13], axis=-1).max(1),
        peak_water=abs(z["water"][-1, p, 3]).max(1),
    )


def compare_budget(names, save=False):
    assert len(names) % 2 == 0
    rows, groups, identities = [], [], set()
    common_foot = None
    for left, right in zip(names[::2], names[1::2], strict=True):
        matched = []
        for name in (left, right):
            spec, z, tests = outcome(name, True)
            foot = spec["release"]["constant"]
            if common_foot is None:
                common_foot = foot
            assert foot == common_foot
            raw = budget(z, spec["length"] + 1, foot)
            use = tests["robust"]
            assert (raw["final"][use] <= ex.test.TOL).all()
            assert (raw["change"][use] >= raw["price"][use] - ex.test.TOL).all()
            assert (raw["peak_budget"][use] >= raw["price"][use] - ex.test.TOL).all()
            matched.append((raw, tests, z["profile"], float(z["step"])))
        (a, ac, wave, dt), (b, bc, other, fine_dt) = matched
        assert dt > fine_dt and np.array_equal(wave, other)
        for w in wave.T:
            assert w.tobytes() not in identities
            identities.add(w.tobytes())
        valid = ac["robust"] & bc["robust"]
        crossing = ac["initial"] & bc["initial"] & valid
        guaranteed = np.minimum(a["price"], b["price"])
        assert (guaranteed[crossing] > ex.test.TOL).all()
        rows.append(dict(pass_both=valid, crossing=crossing, price=guaranteed))
        groups.append((a, b))
    masks = {k: np.concatenate([r[k] for r in rows]) for k in rows[0]}
    success = masks["crossing"]
    detail = []
    for i in range(2):
        whole = {k: np.concatenate([r[i][k] for r in groups]) for k in groups[0][i]}
        select = {k: v[success] for k, v in whole.items()}
        credit = select["momentum"] + select["gravity"] + select["axis"]
        assert np.allclose(credit, select["change"])
        detail.append(
            dict(
                distribution={k: audit.stats(v) for k, v in select.items()},
                means={k: float(v.mean()) for k, v in select.items()} if success.any() else {},
                insufficient_gravity=int((select["gravity"] < select["chosen_price"] - ex.test.TOL).sum()),
                insufficient_water=int((select["relative_mode"] < select["chosen_price"] - ex.test.TOL).sum()),
                insufficient_without_momentum=int(
                    ((credit - select["momentum"]) < select["chosen_price"] - ex.test.TOL).sum()
                ),
            )
        )
    thresholds = [0.0001, 0.005, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06]
    result = dict(
        trials=names,
        n=len(identities),
        foot=common_foot,
        precise=int(masks["pass_both"].sum()),
        confirmed=int(success.sum()),
        stronger_than={t: int((success & (masks["price"] > t)).sum()) for t in thresholds},
        guarded_counts={t: int((success & (masks["price"] > t + ex.test.TOL)).sum()) for t in thresholds},
        weaker_sorted_Nms=np.sort(masks["price"][success]).tolist(),
        tolerance_Nms=ex.test.TOL,
        weaker_lower_Nms=audit.stats(masks["price"][success]),
        coarse=detail[0],
        fine=detail[1],
        quantiles=[0, 5, 50, 95, 100],
        deployment_ready=False,
    )
    assert len(identities) == len(success)
    if save:
        (ROOT / names[1] / "budget.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    print("Both", result["precise"], "confirmed", result["confirmed"], "min bounds", result["weaker_lower_Nms"])
    for item in detail:
        print({k: round(v, 5) for k, v in item["means"].items()})
    return result


def lock_pair(source, replay):
    """Compare identical joint targets. Do not require a moving mode to classify the locked control."""
    src, original, a = trial(source)
    dest, fixed, b = trial(replay)
    assert json.loads((dest.parent / "inputs.json").read_text())["locked"]
    assert not json.loads((src.parent / "inputs.json").read_text()).get("locked", False)
    assert fixed.pop("targets_from") == source
    assert dict(fixed, tag=original["tag"]) == original
    for key in ("step", "pair", "profile", "targets"):
        assert np.array_equal(a[key], b[key]), key
    summaries = []
    actions = []
    for path, z in ((src, a), (dest, b)):
        idx = original["decision"]
        assert idx == len(z["targets"]) - 1 and original["tail"] == 2
        p = z["pair"]
        m = ex.paired(z, p)
        x = limits(z, idx)
        with np.load(path / "lift.npz") as f:
            r = dict(f)
        actions.append((r["foot"], r["pulse"]))
        g = ex.lift(z, p, r)
        with np.load(path / "next.npz") as f:
            advanced = f["passed"][p]
        ready, ambiguous = x["stable"][0], x["compatible"][0]
        signals, equal, _ = audit.limits(z)
        assert equal[-2:].all()
        distance = abs(signals[-2:]).max(0)
        channel = np.column_stack([c.max(1) for c in np.split(distance, [3, 6, 9, 12, 24], axis=1)])
        assert np.array_equal(ambiguous, channel.max(1) <= 1)
        cut = x["excluded"][0]
        alternatives = m["margin"][idx] < 0
        split = ready & ambiguous & cut & alternatives
        completed = ready & (advanced & g["success"]).all(1)
        summaries.append(
            dict(
                ready=ready,
                ambiguous=ready & ambiguous,
                incompatible=ready & cut,
                split=split,
                individual=ready & alternatives,
                robot_distance=channel.max(1),
                **dict(zip(ex.NAMES, channel.T, strict=True)),
                climb=ready & advanced.all(1),
                completed=completed,
                witnessed=split & completed,
                mechanism=split & completed & x["witness"][0],
                max_excursion=z["summary"][-1, p, 3].max(1),
                relative_speed=abs(z["water"][-1, p, 3]).max(1),
                margin=x["value"][0] - ex.test.H_MAX,
            )
        )
    for left, right in zip(*actions, strict=True):
        assert np.array_equal(left, right)
    return original["seed"], a["profile"], float(a["step"]), summaries


def lock_study(names, save=False):
    """Each group lists moving5, locked5, moving2.5 and locked2.5 at a fresh common seed."""
    assert len(names) % 4 == 0
    rows, seeds = [], []
    for i in range(0, len(names), 4):
        a, b = (lock_pair(*names[j : j + 2]) for j in (i, i + 2))
        assert a[0] == b[0] and a[0] not in seeds
        assert np.array_equal(a[1], b[1]) and a[2] > b[2]
        seeds.append(a[0])
        rows.append((a[3], b[3]))
    keys = rows[0][0][0].keys()
    arms = {}
    for j, title in enumerate(("mobile", "locked")):
        arms[title] = [{k: np.concatenate([r[i][j][k] for r in rows]) for k in keys} for i in range(2)]
    joint = np.logical_and.reduce([item["ready"] for pair in arms.values() for item in pair])
    result = dict(
        trials=names,
        seeds=seeds,
        n=len(joint),
        common_ready=int(joint.sum()),
        quantiles=[0, 5, 50, 95, 100],
        deployment_ready=False,
    )
    for title, (a, b) in arms.items():
        counts = [k for k in keys if a[k].dtype == bool]
        possible = joint & a["individual"] & b["individual"] & a["incompatible"] & b["incompatible"]
        dist = np.maximum(a["robot_distance"], b["robot_distance"])
        grid = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]
        result[title] = dict(
            coarse={k: int(a[k].sum()) for k in counts},
            fine={k: int(b[k].sum()) for k in counts},
            both={k: int((a[k] & b[k]).sum()) for k in counts},
            matched={k: int((joint & a[k] & b[k]).sum()) for k in counts},
            motion={k: [audit.stats(r[k]) for r in (a, b)] for k in keys if k not in counts},
            disjoint_readings={k: [int((joint & (v[k] > 1)).sum()) for v in (a, b)] for k in ex.NAMES},
            split_at_error_scale={s: int((possible & (dist <= s)).sum()) for s in grid},
            witness_at_error_scale={
                s: int((possible & a["completed"] & b["completed"] & (dist <= s)).sum()) for s in grid
            },
        )
    witness = joint & arms["mobile"][0]["mechanism"] & arms["mobile"][1]["mechanism"]
    result["matched_witnesses"] = int(witness.sum())
    result["excluded_when_locked"] = [int((witness & x["incompatible"]).sum()) for x in arms["locked"]]
    if save:
        (ROOT / names[3] / "lock.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="+")
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--paired", action="store_true", help="Groups of four ordered now5, delay5, now2.5, delay2.5")
    parser.add_argument("--budget", action="store_true", help="Pairs of fixed-foot trials ordered 5 ms then 2.5 ms")
    parser.add_argument("--locked", action="store_true", help="Moving and locked replays at each solver step")
    args = parser.parse_args()
    if args.locked:
        lock_study(args.names, args.save)
    elif args.budget:
        compare_budget(args.names, args.save)
    elif args.paired:
        study(args.names, args.save)
    else:
        for requested in args.names:
            scan(requested, args.save)
