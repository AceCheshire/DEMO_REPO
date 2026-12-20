"""Train phase-conditional joint references with a mechanical upper bound.

Every episode samples a recorded pre-lift state for development only. The
delivered correction is one 4 x 12 table per foot. It never observes a
liquid coordinate and is identical in both signs when the chosen foot is
fixed. Final confirmation reruns physical motion and reads this table.
"""

import hashlib
import json
from pathlib import Path

import numpy as np

import catch_test as ct
import lift_theory as lt

HERE = Path(__file__).resolve().parent
ROOT = HERE / "runs"


def read(name):
    path = (ROOT / name).resolve()
    assert path.is_relative_to(ROOT)
    update = np.asarray(json.loads(path.read_text())["correction"])
    assert update.shape == (4, 4, 4, 3) and abs(update).max() <= 0.2
    return update


def population(spec):
    pre, base = [], []
    seed = 0 if spec.get("front") else 2
    blind = spec.get("blind")
    for ref in spec["sources"]:
        folder = (ROOT / ref).resolve()
        assert folder.is_relative_to(ROOT)
        if (folder / "lift.npz").exists():
            r = np.load(folder / "lift.npz")
            o = r["pairs"]
            if blind is not None:
                # Preserve both signs even when a long wait reverses the water.
                idx = o
                assert blind in (seed, seed + 1) and np.all(r["foot"] == blind)
                assert (r["pulse"] == r["pulse"][:, :1]).all()
                release = json.loads((folder / "settings.json").read_text())["spec"]["release"]
                assert release["constant"] == blind and release.get("correction") == spec.get("base_correction")
            else:
                # Order the simulated histories by the selected foot, right then left.
                idx = np.take_along_axis(o, np.argsort(r["foot"][o]), axis=1)
                assert np.all(r["foot"][idx] == np.array([seed, seed + 1]))
                v = r["water"][0, idx, 3]
                assert np.all(v[:, 0] > 0) and np.all(v[:, 1] < 0)
        else:
            assert blind is None
            r = np.load(folder / "response.npz")
            o = np.lexsort((r["slot"], r["group"])).reshape(-1, 4, 2)
            idx = np.stack([o[:, seed, 1], o[:, seed + 1, 0]], 1)
            assert np.max(abs(r["pulse"][:, o][:, :, :, 0] - r["pulse"][:, o][:, :, :, 1])) < 1e-7
        pre.append(r["state"][0, idx])
        template = r["pulse"][:, idx].transpose(1, 2, 0, 3, 4)
        if blind is None and "base_correction" in spec:
            # Start a new search from a previously trained table. Recover
            # the original reference so that evaluation applies it once.
            release = json.loads((folder / "settings.json").read_text())["spec"]["release"]
            assert release["correction"] == spec["base_correction"]
            template = template - read(spec["base_correction"])[seed : seed + 2]
        base.append(template)
    return np.concatenate(pre), np.concatenate(base), seed


def measure(z, foot, mode):
    t = ct.T
    assert np.isclose(float(z["step"]) * (len(z["state"]) - 1), t)
    count = len(foot)
    valid = np.arange(count)
    m = z["moments"].astype(float)
    corners = z["feet"][0].astype(float)
    corners[:, :, 2] = [1.05, 1.05, 0.90, 0.90]
    p = corners[valid, np.array([1, 0, 0, 1])[foot]]
    line = corners[valid, np.array([2, 3, 3, 2])[foot]] - p
    sign = np.sign(np.cross(line, corners[valid, 3 - foot] - p)[:, 2])
    e = line * sign[:, None] / np.linalg.norm(line, axis=1)[:, None]
    lever = ct.CENTER - p
    spin = ((m[..., 3:6] + np.cross(lever, m[..., :3])) * e).sum(-1)
    gravity = (np.cross(m[..., 6:] + lever * ct.MASS, lt.GRAV) * e).sum(-1)
    impulse = spin[-1] - spin[0] - t * gravity[:-1].mean(0)
    drift = np.linalg.norm(m[:-1, :, 6:8].mean(0) - m[0, :, 6:8], axis=-1) / ct.MASS
    # A lower terminal speed is useful even inside the loose acceptance box.
    speed = np.linalg.norm(z["state"][:, :, 7:10], axis=-1).max(0)
    turn = np.linalg.norm(z["state"][:, :, 10:13], axis=-1).max(0)
    force = z["force"][1:, :, :, 2]
    mask = np.eye(4, dtype=bool)[foot]
    other = np.where(mask, np.inf, force).min((0, 2))
    contact = np.where(mask, force, 0.0).max((0, 2))
    dh = z["feet"][-1, valid, foot, 2] - z["feet"][0, valid, foot, 2]
    safety = (z["flags"][-1, :, :2].sum(1) == 0) & (z["flags"][-1, :, 2] <= 28.01) & (z["flags"][-1, :, 3] <= 33.501)
    inside = abs(z["water"][:, :, :2]).max((0, 2)) < 0.0389
    good = (other > 5) & (contact < 1) & (dh > 0.005) & (speed < 0.12) & (turn < 0.55) & safety & inside
    H = abs(spin[-1])
    cost = H + ct.MASS * 9.81 * t * drift + np.maximum(0.0, -impulse)
    precision = (H <= ct.H_MAX) & (impulse >= t * ct.SUPPORT) & (drift <= ct.DRIFT)
    charge = (
        np.clip(5.7 - other, 0, 12) * 0.07
        + np.clip(contact - 0.5, 0, 8) * 0.12
        + np.clip(0.012 - dh, 0, 0.04) * 50.0
        + np.clip(speed - 0.085, 0, 0.3) * 6.0
        + np.clip(turn - 0.39, 0, 1) * 1.5
    )
    score = -np.minimum(7.0, cost / 0.021) - charge + good * 0.50
    if mode == "precision":
        score += 0.65 * (precision & good) - np.clip(t * 0.57 - impulse, 0, 0.2) * 17.0
    if mode == "tripod":
        # A minimum alone has zero slope if a second foot has already
        # detached. Penalize the depth and duration of the force deficit.
        deficit = np.where(mask, 0.0, (5.6 - force).clip(0, 9)).max(2)
        two_feet = deficit.mean(0) + 0.8 * deficit.max(0)
        score = 1.5 * good + 2.0 * (precision & good) - 0.61 * two_feet - charge
        score -= 0.15 * cost / 0.021 + 38 * (H - 0.035).clip(0.0, 0.20)
        score -= 27 * (t * 0.56 - impulse).clip(0.0, 0.20) + 1400 * np.maximum(drift - 0.00062, 0)
    return dict(
        H=spin[-1],
        drift=drift,
        impulse=impulse,
        min_load=other,
        max_load=contact,
        dh=dh,
        speed=speed,
        spin=turn,
        good=good,
        precision=precision & good,
        cost=cost,
        score=score,
    )


def prep_table(name):
    path = (ROOT / name).resolve()
    assert path.is_relative_to(ROOT)
    table = np.asarray(json.loads(path.read_text())["prepare"])
    assert table.shape[1:] == (4, 3) and 1 <= len(table) <= 10 and abs(table).max() <= 0.1
    return table


def fit_preparation(d, out, spec):
    """Optimize a single sequence across signs. Every phase keeps the same first foot.

    A common 50 Hz adjustment precedes the release. All four feet must
    stay supported throughout that adjustment. Motion is replayed only for
    training. Evaluation executes the original full excitation in one run.
    """
    import route

    source = (ROOT / spec["sources"][0]).resolve()
    assert source.is_relative_to(ROOT) and len(spec["sources"]) == 1
    cfg = json.loads((source / "settings.json").read_text())["spec"]
    assert cfg["tail"] == 2 and cfg["release"]["front"] and cfg["independent"]
    with np.load(source / "lift.npz") as lift, np.load(source / "approach.npz") as origin:
        p = lift["pairs"]
        foot = spec["blind"]
        assert foot in (0, 1) and np.all(np.sort(lift["foot"][p]) == [0, 1])
        ix = np.flatnonzero(lift["foot"] == foot)
        fixed = lift["pulse"][:, ix]
        assert (fixed == fixed[:, :1]).all()
        initial = lift["state"][0, p]
        nominal = origin["targets"][-1]
        assert (nominal == nominal[:1]).all() and np.array_equal(initial, origin["state"][-1, p])
    ticks = spec["prepare_ticks"]
    assert 1 <= ticks <= 10
    baseline = np.concatenate([np.repeat(nominal[:1].reshape(1, 4, 3), ticks, axis=0), fixed[:, 0]])
    root = read(cfg["release"]["correction"])
    rng = np.random.default_rng(spec["seed"])
    count = d.n // 2
    starts = spec.get("repeats", 4)
    size = count // starts
    assert size >= 8 and size * starts == count
    lower = np.full_like(baseline, -0.09)
    upper = -lower
    lower[ticks:] = np.maximum(lower[ticks:], -0.199 - root[foot])
    upper[ticks:] = np.minimum(upper[ticks:], 0.199 - root[foot])
    mean = np.zeros_like(baseline, dtype=float)
    if "init" in spec:
        prior = prep_table(spec["init"])
        mean[ticks - len(prior) : ticks] = prior
        mean[ticks:] = read(spec["init"])[foot] - root[foot]
    std = np.full_like(mean, spec.get("scale", 0.005))
    std[:ticks] = spec.get("pre_scale", 0.012)
    if spec.get("freeze_pulse"):
        lower[ticks:] = upper[ticks:] = mean[ticks:]
    best, elite = -1e6, mean.copy()
    feet = np.full(d.n, foot, dtype=int)
    log = []
    for epoch in range(spec["rounds"]):
        cand = rng.normal(size=(size, *mean.shape))
        cand = 0.77 * cand + 0.64 * rng.normal(size=(size, 1, 4, 3))
        cand = np.clip(mean + cand * std, lower, upper)
        cand[0], cand[1] = mean, elite
        order = rng.permutation(count)
        scenes = rng.integers(0, len(initial), size=starts)[order % starts]
        assignment = np.repeat(order // starts, 2)
        d.clear()
        route.restore(d.env, d.tensor(initial[scenes].reshape(d.n, -1)))
        d.clear()
        d.record.clear()
        d.sample()
        d.measure_step = d.sample
        commands = d.tensor(baseline) + d.tensor(cand[assignment])
        for k in range(ticks + 4):
            d.advance(commands[:, k])
        d.measure_step = None
        raw = d.export()
        split = ticks * round(0.02 / d.h)
        move = {key: raw[key][split:] for key in ("moments", "feet", "state", "water", "flags", "force")}
        m = measure(dict(move, step=d.h), feet, "tripod")
        load = raw["force"][1 : split + 1, :, :, 2].min((0, 2))
        speed = np.linalg.norm(raw["state"][1 : split + 1, :, 7:10], axis=2).max(0)
        spin = np.linalg.norm(raw["state"][1 : split + 1, :, 10:13], axis=2).max(0)
        legal = (load > 5.0) & (speed < 0.12) & (spin < 0.55)
        penalty = np.maximum(6.0 - load, 0.0) * 1.2
        penalty += np.maximum(speed - 0.09, 0.0) * 26.0 + np.maximum(spin - 0.42, 0.0) * 4.0
        score = m["score"] - penalty + 1.5 * (m["precision"] & legal)
        val = score.reshape(count, 2)[np.argsort(order)].reshape(size, starts, 2)
        common = 0.65 * val.min(2) + 0.35 * val.mean(2)
        rating = 0.6 * common.mean(1) + 0.4 * common.min(1) - 1.8 * np.sqrt((cand**2).mean((1, 2, 3)))
        ids = np.argsort(-rating)
        selected = cand[ids[: max(5, size // 8)]]
        mean = 0.15 * mean + 0.85 * selected.mean(0)
        std = np.maximum(0.24 * std + 0.76 * selected.std(0), spec.get("floor", 0.00025))
        if rating[ids[0]] > best:
            best = float(rating[ids[0]])
            elite = cand[ids[0]]
        for name, option in (("pulse", mean), ("elite", elite)):
            table = root.copy()
            table[foot] += option[ticks:]
            data = dict(
                correction=table.tolist(),
                prepare=option[:ticks].tolist(),
                release=cfg["release"],
                constant=foot,
                development=spec["sources"],
                round=epoch + 1,
                deployment_ready=False,
            )
            (out / (name + ".json")).write_text(json.dumps(data, indent=2))
        exact = (m["precision"] & legal).reshape(count, 2)
        item = dict(
            iteration=epoch + 1,
            both=int(exact.all(1).sum()),
            one=int(exact.sum()),
            pre=int(legal.sum()),
            best=best,
            score=float(rating.max()),
            width=float(std.mean()),
        )
        log.append(item)
        (out / "progress.json").write_text(json.dumps(log, indent=2))
        print("Preparation", epoch + 1, item["pre"], item["one"], item["both"], round(item["score"], 3), flush=True)
    return dict(
        rounds=len(log), log=log, runner=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), deployment_ready=False
    )


def fit(d, out, spec):
    import route

    if spec.get("prepare_ticks"):
        return fit_preparation(d, out, spec)
    initial, commands, offset = population(spec)
    pairs = d.n // 2
    rng = np.random.default_rng(spec["seed"])
    starts = spec.get("repeats", 4)
    size = pairs // starts
    assert size * starts == pairs and size >= 8
    mean = np.zeros((2, 4, 4, 3))
    if "init" in spec:
        mean = read(spec["init"])[offset : offset + 2]
    if spec.get("mirror_init"):
        # Copy the complete target, not an increment about an asymmetric
        # baseline. The four ABAD signs reverse under sagittal reflection.
        assert np.allclose(commands, commands[:1], rtol=0, atol=1.0e-6)
        nominal = commands[0]
        right = nominal[0] + mean[0]
        mean[1] = right[:, [1, 0, 3, 2]] * [-1, 1, 1] - nominal[1]
        assert np.abs(mean).max() < 0.14
    std = np.full_like(mean, spec.get("scale", 0.017))
    elite = mean.copy()
    best = np.full(2, -1e6)
    sides = np.arange(d.n) % 2
    feet = offset + sides
    blind = spec.get("blind")
    if blind is not None:
        feet[:] = blind
        table0 = read(spec["base_correction"]) if "base_correction" in spec else np.zeros((4, 4, 4, 3))
        assert np.allclose(commands, commands[:1, :1], rtol=0, atol=1e-7)
    history = []
    source_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    for j in range(spec["rounds"]):
        cand = rng.standard_normal((size, *mean.shape))
        # A constant component changes the preload throughout the interval.
        cand = 0.75 * cand + 0.66 * rng.standard_normal((size, 2, 1, 4, 3))
        cand = (mean + cand * std).clip(-0.14, 0.14)
        cand[0], cand[1] = mean, elite
        if blind is not None:
            cand[:, 0] = np.clip(cand[:, 0], -0.199 - table0[blind], 0.199 - table0[blind])
            cand[:, 1] = cand[:, 0]
        # Identical inputs at all parameter values within a comparison group.
        order = rng.permutation(pairs)
        selected = order // starts
        scene = rng.integers(0, len(initial), size=starts)[order % starts]
        ix = np.repeat(selected, 2)
        src = np.repeat(scene, 2)
        d.clear()
        route.restore(d.env, d.tensor(initial[src, sides]))
        d.clear()
        d.record.clear()
        d.sample()
        d.measure_step = d.sample
        control = d.tensor(commands[src, sides]) + d.tensor(cand[ix, sides])
        for k in range(4):
            d.advance(control[:, k])
        d.measure_step = None
        z = d.export()
        m = measure(z, feet, spec.get("goal", "gap"))
        fitness = m["score"].reshape(-1, 2)[np.argsort(selected)].reshape(size, starts, 2)
        if blind is not None:
            common = 0.65 * fitness.min(2) + 0.35 * fitness.mean(2)
            fitness = np.repeat(common[:, :, None], 2, axis=2)
        score = 0.6 * fitness.mean(1) + 0.4 * fitness.min(1)
        score -= 1.2 * np.sqrt((cand**2).mean((2, 3, 4)))
        for sid in (0, 1):
            rank = np.argsort(-score[:, sid])
            keep = cand[rank[: max(5, size // 8)], sid]
            mean[sid] = 0.17 * mean[sid] + 0.83 * keep.mean(0)
            std[sid] = np.maximum(0.24 * std[sid] + 0.76 * keep.std(0), spec.get("floor", 0.0008))
            if score[rank[0], sid] > best[sid]:
                best[sid] = score[rank[0], sid]
                elite[sid] = cand[rank[0], sid]

        def save(path, choice):
            if blind is not None:
                assert np.allclose(choice[0], choice[1])
                table = table0.copy()
                table[blind] += choice[0]
            else:
                table = np.zeros((4, 4, 4, 3))
                table[offset : offset + 2] = choice
            data = dict(correction=table.tolist(), development=spec["sources"], round=j + 1, deployment_ready=False)
            (out / path).write_text(json.dumps(data, indent=2))

        save("pulse.json", mean)
        save("elite.json", elite)
        good = m["good"].reshape(-1, 2)
        cost = m["cost"].reshape(-1, 2)
        quant = np.median(cost, axis=0).tolist()
        line = dict(
            iteration=j + 1,
            passes=good.sum(0).tolist(),
            joint=int(good.all(1).sum()),
            precision=m["precision"].reshape(-1, 2).sum(0).tolist(),
            median=quant,
            score=score.max(0).tolist(),
            deviation=std.mean((1, 2, 3)).tolist(),
        )
        history.append(line)
        (out / "progress.json").write_text(json.dumps(history, indent=2))
        print(
            "Pulse",
            j + 1,
            "both",
            line["joint"],
            "valid",
            line["passes"],
            "mNms",
            np.round(np.array(quant) * 1000, 2),
            flush=True,
        )
    np.savez_compressed(out / "terminal.npz", **m, feet=feet, source=src, updates=cand, assignment=ix)
    return dict(rounds=len(history), log=history, runner=source_hash, deployment_ready=False)
