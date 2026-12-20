"""Opt-in tests of a 50 Hz knee reference adjustment on the unloaded D1.

Only position targets change. The original joint model, contact integration,
step clock, feedback, state measurements and route evaluator stay intact.
"""

import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np
import torch

import learn_stride
import stride
import switchback


# Distances are radians. Lead is in seconds. Hip compensation is dimensionless.
DEFAULT = dict(margin=0.0, lead=0.0, gain=0.0, ceiling=0.0, flex=4.0, hip=0.0, front=1.0, rear=1.0, close=0.0)


class Guarded(stride.Gait):
    def coefficients(self, methods, index):
        if any(set(row) - DEFAULT.keys() for row in methods):
            raise ValueError("Unknown knee adjustment")
        self.ext = {}
        for key, default in DEFAULT.items():
            table = self.tensor([m.get(key, default) for m in methods])
            self.ext[key] = table[index, None]
        self.trace = []

    def command(self, level, time, period=36, flip=False):
        raw = super().command(level, time, period, flip)
        if not (0 <= level <= 12 and 0 < time <= period):
            return raw
        p = self.ext
        knee = self.q()[:, :, 2]
        rate = self.d.joint_vel.torch[:, self.joints][:, 2::3]
        limit = self.limit[:, 2::3, 1]
        # Predict motion only toward extension. Blend the correction out again
        # during flexion. The slew constraint applies near the extension stop.
        gap = limit - knee
        approach = (p["margin"] + p["lead"] * rate.clamp_min(0.0) - gap).clamp_min(0.0)
        target = raw[:, :, 2].minimum(limit)
        bounded = target.minimum(limit - p["ceiling"]) - p["gain"] * approach
        near = ((0.72 - gap) / 0.15).clamp(0.0, 1.0)
        shaped = torch.lerp(bounded, bounded.maximum(knee - p["flex"]), near)
        scale = torch.where(self.front > 0, p["front"], p["rear"])
        delta = (shaped - target) * scale
        # A small additional flexion during the loaded diagonal can unload a
        # straightening knee even if its position target has not reached the stop.
        window = max(0.0, min(1.0, (time - 9) / 5, (23 - time) / 4))
        delta -= p["close"] * scale * window * (self.order == (0 if flip else 1))
        if self.sample:
            self.trace.append(torch.stack((knee, rate, target, delta), 2))
        return torch.stack((raw[:, :, 0], raw[:, :, 1] - p["hip"] * delta, target + delta), 2)


def probe(d, home, out, spec):
    """Compare gains on matched initial rows using stored, physically reached states."""
    rng = np.random.default_rng(spec["seed"])
    methods = spec["extension"]
    group = len(methods)
    repeat = d.n // group
    if group * repeat != d.n:
        raise ValueError("Each method needs the same number of trials")
    path = (home / "runs" / spec["from_run"]).resolve()
    assert path.is_relative_to(home / "runs")
    library = json.loads((path / "library.json").read_text())
    records = []
    d.fast = True
    d.audit_motion = True
    d.sample = spec.get("sample", False)
    for start, phase in spec["starts"].items():
        level = int(start.split(".")[1])
        info = library[phase]
        order = rng.permutation(d.n)
        d.slots = order % repeat
        d.coefficients(methods, order // repeat)
        vector = np.array([info["params"][key] for key in stride.PRIOR])
        trial = dict(
            seed=spec["seed"],
            level=level,
            hold=0,
            count=spec.get("count", 1),
            period=info["period"],
            pause=info["pause"],
            end=spec.get("end", 32),
            second=start.startswith("II."),
            replay=dict(run=spec["from_run"], stage=start),
        )
        learn_stride.load_holds(d, trial, home)
        z = learn_stride.rollout(d, trial, np.tile(vector, (d.n, 1)), None)
        idx = np.argsort(order)
        _, stable, _ = learn_stride.score(z, trial)
        shape = (group, repeat)
        vv = d.max_speed.cpu().numpy()[idx].reshape(shape)
        residual = d.max_overrun.cpu().numpy()[idx].reshape(shape)
        ok = stable[idx].reshape(shape) & (vv <= 28.01)
        safe = ok & (residual <= 0.001) & (vv <= 21.0)
        record = dict(
            source=start,
            phase=phase,
            passed=ok.sum(1).tolist(),
            conservative=safe.sum(1).tolist(),
            drift=np.median(residual, axis=1).tolist(),
            rate=np.median(vv, axis=1).tolist(),
            collision=d.hit.cpu().numpy()[idx].reshape(shape).sum(1).tolist(),
        )
        records.append(record)
        arrays = dict(passed=ok, speed=vv, residual=residual, contact=d.hit.cpu().numpy()[idx].reshape(shape))
        if d.sample:
            trace = torch.stack(d.trace).cpu().numpy()[:, idx]
            arrays["diagnostic"] = np.median(trace.reshape(len(trace), group, repeat, 4, 4), axis=2)
        np.savez_compressed(out / (start + ".npz"), **arrays)
        print(
            "Knee study",
            start,
            "original criteria",
            record["passed"],
            "both screens",
            record["conservative"],
            flush=True,
        )
    return dict(methods=methods, trials=repeat, probes=records, sim_dt=d.dt, physx_steps=d.physx_steps)


# (initial standard deviation, lower bound, upper bound)
SEARCH = dict(
    margin=(0.067, 0.035, 0.48),
    gain=(0.22, 0.22, 2.25),
    lead=(0.008, 0.0, 0.065),
    flex=(0.036, 0.17, 0.50),
    front=(0.09, 0.48, 1.20),
    rear=(0.14, 0.40, 1.40),
    close=(0.037, -0.045, 0.16),
    hip=(0.11, -0.25, 0.56),
    ceiling=(0.027, 0.0, 0.18),
)


def train(d, home, out, spec):
    """Learn a common position-target adjustment from independent matched stair starts."""
    parent = (home / "runs" / spec["from_run"]).resolve()
    assert parent.is_relative_to(home / "runs")
    library = json.loads((parent / "library.json").read_text())
    for phase in ("stair", "restart", "post", "push_off"):
        if phase in library:
            library[phase]["params"].update(spec.get("swing", {}))
    population, keep = spec.get("size", 32), spec.get("elite", 6)
    repeats = d.n // population
    assert repeats * population == d.n and 1 < keep < population
    d.sample = False
    d.fast = True
    d.audit_motion = True
    phases = spec["phases"]
    # Each state has a measured approach velocity, previous IK reference,
    # and a matching gait. All interior stairs are identical in the simulator.
    bank = []
    for label, phase in phases.items():
        trial = dict(seed=spec["seed"], level=6, replay=dict(run=spec["from_run"], mix=[label], extra=2))
        learn_stride.load_holds(d, trial, home)
        state, _, prev = d.replay
        cfg = library[phase]
        assert cfg["period"] == 38 and not cfg.get("flip", False)
        params = np.array([cfg["params"][k] for k in stride.PRIOR])
        bank.append((state, prev, params))
    assert repeats % len(bank) == 0
    trial.update(hold=0, count=spec.get("count", 1), period=38, pause=28, end=36, clear=0.3, robust=0.4, cycle=0.5)
    if trial["count"] >= 2:
        # Follow every first stride with a standard climbing stride. Full
        # course evaluation retains the original phase-specific pauses.
        base = np.array([library["stair"]["params"][k] for k in stride.PRIOR])
        for j in range(1, trial["count"]):
            d.fixed[j] = np.tile(base, (d.n, 1))
    rng = np.random.default_rng(spec["seed"])
    initial = {**DEFAULT, **spec["extension"]}
    mean = np.array([initial[key] for key in SEARCH])
    sigma0, low, high = np.array(list(SEARCH.values())).T
    assert np.all((low <= mean) & (mean <= high))
    sigma = sigma0.copy()
    records = []
    for iteration in range(spec["rounds"]):
        candidates = (mean + sigma * rng.normal(size=(population, len(mean)))).clip(low, high)
        candidates[0] = mean
        candidates[1] = [initial[k] for k in SEARCH]
        methods = [dict(zip(SEARCH, row.tolist(), strict=True)) for row in candidates]
        # The rollout helper randomizes initial rows once. Use its exact
        # permutation for the associated stride parameters as well.
        chosen = [rng.choice(len(st), repeats // len(bank), replace=False) for st, _, _ in bank]
        states = torch.cat([row[0][ix] for row, ix in zip(bank, chosen, strict=True)])
        reference = torch.cat([row[1][ix] for row, ix in zip(bank, chosen, strict=True)])
        params = np.repeat(np.stack([row[2] for row in bank]), repeats // len(bank), 0)
        order = rng.permutation(d.n)
        index = np.argsort(order)
        seed = int(rng.integers(0, 2**31))
        d.draw = np.random.default_rng(seed)
        slot_order = np.random.default_rng(seed).permutation(repeats)
        d.slots = order % repeats
        d.replay = states, None, reference
        d.coefficients(methods, order // repeats)
        z = learn_stride.rollout(d, trial, params[slot_order[d.slots]], None)
        quality, stable, _ = learn_stride.score(z, trial)
        vv = d.max_speed.cpu().numpy()
        residual = d.max_overrun.cpu().numpy()
        assert np.isfinite(residual).all() and np.isfinite(vv).all()
        controlled = stable & (vv <= 28.01) & (d.max_tau.cpu().numpy() <= 33.501)
        tight = controlled & (vv <= 21.0) & (residual <= 0.001)
        clearance = (0.001 - residual) / 0.001
        speed = (21.0 - vv) / 2.0
        penalty = (-clearance).clip(0, 5) + (-speed).clip(0, 4)
        reward = 4 * controlled + 1.8 * tight + 0.35 * quality - 0.5 * penalty
        reward += 0.38 * clearance.clip(-1, 1) + 0.24 * speed.clip(-1, 1)
        reward -= 0.7 * (z[-1, :, 57] > 0)

        def grouped(x):
            return x[index].reshape(population, repeats)

        batch = grouped(reward)
        fitness = 0.75 * batch.mean(1) + 0.25 * np.sort(batch, 1)[:, : max(1, repeats // 4)].mean(1)
        elite = np.argsort(-fitness)[:keep]
        mean = 0.3 * mean + 0.7 * candidates[elite].mean(0)
        sigma = np.maximum(0.105 * sigma0, 0.42 * sigma + 0.58 * candidates[elite].std(0))
        champ = elite[0]
        record = dict(
            iteration=iteration + 1,
            mean=dict(zip(SEARCH, mean.tolist(), strict=True)),
            best=methods[champ],
            spread=sigma.tolist(),
            score=fitness.tolist(),
            passed=grouped(controlled).sum(1).tolist(),
            strict=grouped(tight).sum(1).tolist(),
            speed=np.median(grouped(vv), 1).tolist(),
            residual=np.median(grouped(residual), 1).tolist(),
        )
        records.append(record)
        (out / "progress.json").write_text(json.dumps(records, allow_nan=False))
        print(
            "Knee fit",
            iteration + 1,
            "mean/initial/best",
            *[record["strict"][i] for i in [0, 1, champ]],
            "of",
            repeats,
            "best task",
            record["passed"][champ],
            flush=True,
        )
    return dict(
        rounds=len(records),
        population=population,
        repeats=repeats,
        selected=records[-1]["mean"],
        best=records[-1]["best"],
        sim_dt=d.dt,
        physx_steps=d.physx_steps,
    )


# Controller search over actual, consecutive transfers. The spreads are small
# because many ordinary stair controllers cannot clear even the first riser.
CHAIN = dict(
    margin=(0.013, 0.18, 0.32),
    gain=(0.085, 1.10, 1.85),
    lead=(0.0013, 0.0, 0.014),
    flex=(0.012, 0.28, 0.38),
    hip=(0.032, -0.32, 0.02),
    close=(0.009, -0.085, 0.02),
    climb=(0.061, 0.50, 1.08),
    restart=(0.065, 0.49, 1.10),
    early=(0.0026, -0.003, 0.015),
    restart_early=(0.0028, -0.003, 0.015),
    relief=(0.0012, -0.004, 0.004),
    lift=(0.002, -0.006, 0.010),
)


def recipe(values):
    knee = {key: v for key, v in values.items() if key in DEFAULT}
    ordinary = dict(
        guard=values["climb"], rear_early=values["early"], rear_relief=values["relief"], front_lift=values["lift"]
    )
    restart = dict(guard=values["restart"], rear_early=values["restart_early"])
    return dict(extension=knee, phases={"stair,post": ordinary, "restart,push_off": restart})


def segment_fitness(path, population):
    """Score one unturned training segment. Full switchbacks use route_audit."""
    with np.load(path) as z:
        assert len(z["stages"]) == len(z["coverage"]) + 1
        group = z["method"]
        size = len(group) // population
        by_group = np.argsort(group, kind="stable").reshape(population, size)
        assert (group[by_group] == np.arange(population)[:, None]).all()
        assert (z["noise"][by_group] == z["noise"][by_group[:1]]).all()
        good = z["good"] & z["timely"] & z["coverage"].all((0, 2))
        rate, residual = z["peak_speed"], z["limit_residual"]
        tight = good & (rate <= 21.0) & (residual <= 0.001)
        clean = (z["stages"][1:, :, 17] > 0) & z["coverage"].all(2)
        reached = np.logical_and.accumulate(clean, axis=0).mean(0)
        risk = ((rate - 20.2) / 1.5).clip(0, 1.6) + (residual / 0.001).clip(0, 1.6)
        utility = 4.5 * good + 3.0 * tight + 1.8 * reached - 0.60 * risk - 0.5 * z["max_roll"].clip(0, 1)
        u = utility[by_group]
        fit = 0.76 * u.mean(1) + 0.24 * np.sort(u, 1)[:, : max(1, size // 4)].mean(1)
        assert np.isfinite(fit).all()
        return fit, dict(
            passed=good[by_group].sum(1).tolist(),
            strict=tight[by_group].sum(1).tolist(),
            speed=np.median(rate[by_group], 1).tolist(),
            residual=np.median(residual[by_group], 1).tolist(),
            progress=reached[by_group].mean(1).tolist(),
        )


def train_chain(task, vec, home, out, spec):
    """Train directly over a walk-in or a stop and recovery. No state replay within a trial."""
    rng = np.random.default_rng(spec["seed"])
    population, keep = spec.get("size", 32), spec.get("elite", 6)
    assert 1 < keep < population and vec.unwrapped.num_envs % (2 * population) == 0
    sigma0, low, high = np.array(list(CHAIN.values())).T
    opening = np.array([spec["extension"][key] for key in CHAIN])
    assert np.all((low <= opening) & (opening <= high))
    mean = opening.copy()
    sigma = sigma0.copy()
    best = opening.copy()
    records = []
    steps = 0
    with tempfile.TemporaryDirectory(dir=home / ".runtime") as scratch:
        directory = Path(scratch)
        for i in range(spec["rounds"]):
            x = (mean + sigma * rng.normal(size=(population, len(mean)))).clip(low, high)
            x[:3] = [mean, opening, best]
            methods = [recipe(dict(zip(CHAIN, row.tolist(), strict=True))) for row in x]
            walking = i % 4 == 1
            trial = dict(
                tag=spec["tag"],
                mode="course",
                phases=spec["phases"],
                cut=False,
                verbose=False,
                film=False,
                track=False,
                samples=1,
                align_entry=dict(ready=60, ease=13),
                approach_hold=True,
                seed=int(rng.integers(1, 2**30)),
                noise=1.0,
                sweep=[m["phases"] for m in methods],
                first=-3 if walking else 4,
                last=5 if walking else 11,
                stops=[] if walking else [6],
                finish_hold=False,
                restart_pause=spec["restart_pause"],
                second_pause=spec["second_pause"],
            )
            d = Guarded(task, vec.unwrapped)
            d.sample = False
            course = switchback.Course(d, trial, home, directory)
            d.coefficients([m["extension"] for m in methods], course.method)
            result = course.run()
            steps += result["physx_steps"]
            fit, metrics = segment_fitness(directory / "course.npz", population)
            order = np.argsort(-fit)
            best = x[order[0]].copy()
            elite = x[order[:keep]]
            mean = 0.34 * mean + 0.66 * elite.mean(0)
            sigma = np.maximum(0.14 * sigma0, 0.4 * sigma + 0.6 * elite.std(0))
            updated = recipe(dict(zip(CHAIN, mean.tolist(), strict=True)))
            rec = dict(
                iteration=i + 1,
                seed=trial["seed"],
                walk=walking,
                score=fit.tolist(),
                selected=updated,
                methods=methods,
                deviation=sigma.tolist(),
                winner=int(order[0]),
                **metrics,
            )
            records.append(rec)
            tmp = out / "progress.tmp"
            tmp.write_text(json.dumps(records, allow_nan=False))
            tmp.replace(out / "progress.json")
            print(
                "Chain fit",
                i + 1,
                "walk" if walking else "stop",
                "mean / initial / best",
                *[(metrics["passed"][j], metrics["strict"][j]) for j in [0, 1, order[0]]],
                flush=True,
            )
            del course, d
    return dict(
        selected=records[-1]["selected"],
        population=population,
        repeat=vec.unwrapped.num_envs // population,
        rounds=len(records),
        physx_steps=steps,
        evaluator_sha256=hashlib.sha256(Path(switchback.__file__).read_bytes()).hexdigest(),
    )


@torch.no_grad()
def run(task, vec, runner, actors, root, out, spec):
    if spec["mode"] == "chain_fit":
        return train_chain(task, vec, out.parents[2], out, spec)
    d = Guarded(task, vec.unwrapped)
    d.fixed = {}
    if spec["mode"] == "extension":
        return probe(d, out.parents[2], out, spec)
    if spec["mode"] == "knee_fit":
        return train(d, out.parents[2], out, spec)
    if spec["mode"] != "course":
        raise ValueError("Expected a knee study or a continuous course")
    d.sample = False
    windows = spec.get("knee_trace", {})
    if windows:
        # These are windows of the original integration loop, recorded after
        # each PhysX advance. No interpolation or extra controller calls.
        capture = {k: [] for k in windows}
        ids = d.joints[2::3]

        def observe_knees():
            for label, (start, stop) in windows.items():
                if start * d.substeps < d.count <= stop * d.substeps:
                    theta = d.d.joint_pos.torch[:, ids]
                    rate = d.d.joint_vel.torch[:, ids]
                    capture[label].append(torch.stack((theta, rate), -1))

        d.measure_step = observe_knees
    if "sweep" in spec:
        methods = spec["extension"]
        assert len(methods) == len(spec["sweep"])
        course = switchback.Course(d, spec, out.parents[2], out)
        d.coefficients(methods, course.method)
        result = course.run()
    else:
        d.coefficients([spec["extension"]], np.zeros(d.n, dtype=int))
        result = switchback.run(d, spec, out.parents[2], out)
    result["evaluator_sha256"] = hashlib.sha256(Path(switchback.__file__).read_bytes()).hexdigest()
    if windows:
        edges = {s["label"]: s["tick"] for s in result["stages"]}
        traces = {}
        for label, (start, stop) in windows.items():
            number, tread = label.split(".")
            assert (start, stop) == (edges[f"{number}.{int(tread) - 1}"], edges[label])
            track = torch.stack(capture[label]).cpu().numpy()
            assert track.shape == ((stop - start) * d.substeps, d.n, 4, 2) and np.isfinite(track).all()
            traces[label] = track
        np.savez_compressed(
            out / "knees.npz",
            step=d.dt,
            joints=np.asarray([d.rob.joint_names[k] for k in ids]),
            position_limits=d.limit[0, 2::3].cpu().numpy(),
            **traces,
        )
        d.measure_step = None
    return result
