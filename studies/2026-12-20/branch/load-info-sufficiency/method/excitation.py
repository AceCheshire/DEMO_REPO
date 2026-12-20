"""Can D1 generate an information-sensitive release by its own motion?

Each candidate consists of two histories from an initially equilibrated passive
load. All inputs are 50 Hz joint references. No motion or liquid state is reset
between initial placement and the attempted release. The complete history is
deliberately different. Only a finite-accuracy observation at the decision time
is compared. The error boxes below are assumptions for this experiment.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

import catch_test as test
import lift_theory as lt

HERE = Path(__file__).resolve().parent
NAMES = ["base_position_m", "rpy_rad", "base_speed_m_s", "spin_rad_s", "joint_rad", "joint_speed_rad_s"]
EPS = np.array([0.002, 0.006, 0.015, 0.05, 0.01, 0.15])


def impulse(corners, moment, liquid_com, direction, velocity):
    """Evaluate the necessary cost of each lift independently at each sampled initial state."""
    a = corners[..., [1, 0, 0, 1], :]
    edge = corners[..., [2, 3, 3, 2], :] - a
    unit = edge / np.maximum(np.linalg.norm(edge, axis=-1, keepdims=True), 0.001)
    sign = np.sign(np.cross(unit, corners[..., ::-1, :] - a)[..., 2])
    e = unit * sign[..., None]

    def dot(x):
        return (e * x).sum(-1)

    radius = test.CENTER - a
    spin = dot(moment[..., None, 3:6] + np.cross(radius, moment[..., None, :3]))
    grav = dot(np.cross(moment[..., None, 6:9] + radius * test.MASS, lt.GRAV))
    arm = test.MASS * np.linalg.norm(np.cross(e, lt.GRAV), axis=-1)
    c = lt.M * dot(np.cross(liquid_com[..., None, :] - a, direction[..., None, :]))
    vol = test.T * (test.SUPPORT + grav - arm * test.DRIFT) + spin
    return vol, vol - c * velocity[..., None], c


def row_state(z):
    st = z["state"].astype(float)
    rot = Rotation.from_quat(st[..., 16:20].reshape(-1, 4))
    axis = rot.as_matrix()[:, :, 1].reshape(st.shape[:-1] + (3,))
    corners = z["feet"].astype(float)
    corners[..., 2] = [1.05, 1.05, 0.9, 0.9]
    v = z["water"][..., 3]
    return impulse(corners, z["moments"].astype(float), st[..., 26:29], axis, v)


def paired(z, p, detail=True):
    """Rows are consecutive samples, then environment. p stores two physical histories per candidate."""
    need, mute, gain = row_state(z)
    v = z["water"][..., 3]
    w = z["water"][..., 1]
    minus = test.H_MAX + test.TOL

    def shared(x):
        return x[:, p].max(2).min(-1) - minus

    both = shared(need)
    removed = shared(mute)
    individual = need[:, p].min(-1).max(-1) - minus
    mirrored = (mute + np.abs(v[..., None] * gain)).min(-1) - minus
    requires_v = (both > 0) & (removed <= 0)
    sig = z["rpy"]
    state = z["state"]
    values = [state[:, :, :3], sig, state[:, :, 7:10], state[:, :, 10:13], state[:, :, 39:51], state[:, :, 51:63]]
    diffs = np.stack([abs(x[:, p[:, 1]] - x[:, p[:, 0]]).max(-1) for x in values], -1)
    # Half the componentwise distance is the smallest uniform error radius
    # that permits a common report for two exact sensor vectors.
    ratio = (0.5 * diffs / EPS).max(-1)
    u = z["targets"]
    same = np.max(abs(u[:, p[:, 1]] - u[:, p[:, 0]]), axis=-1) < 1e-6
    stable = (np.linalg.norm(state[:, :, 7:10], axis=-1) < 0.12) & (np.linalg.norm(state[:, :, 10:13], axis=-1) < 0.55)
    m = z["summary"]
    clean = (m[:, :, 0] == 0) & (m[:, :, 1] <= 28.01) & (m[:, :, 2] <= 33.501) & (m[:, :, 3] < 0.0389)
    supported = m[:, :, 4] > 5.0
    can = (stable & clean & supported & (m[:, :, 5] > 0))[:, p].all(2)
    opp = v[:, p].prod(-1) < 0
    joint = can & opp & requires_v & (individual < 0)
    blind = joint & (ratio <= 1.0) & same
    if detail:
        return dict(
            have=can,
            conflict=joint,
            blind=blind,
            geometric=both,
            no_velocity=removed,
            ambiguity=ratio,
            margin=individual,
            mirror=mirrored[:, p],
            equal=same,
            diff=diffs,
            need=need[:, p],
            velocities=v[:, p],
            displacement=w[:, p],
            eligible=(clean & supported)[:, p].all(2),
        )
    return both, removed, ratio, individual, can, opp, same, blind, mirrored[:, p]


def evaluate(z, pairs, start=0, spec=None):
    both, removed, ratio, individual, can, opp, same, blind, mirror = paired(z, pairs, False)
    speed = abs(z["water"][:, :, 3][:, pairs]).min(-1)
    # Search for a large impulse gap, avoiding distinguishable observations.
    # The criteria applied to a reported witness are separate from this score.
    usefulness = np.minimum(both / 0.018, 1.4) + 0.50 * np.minimum(-removed / 0.016, 1.0)
    usefulness += 0.50 * np.minimum(-individual / 0.030, 1.0)
    usefulness += 0.55 * np.minimum(speed / 0.35, 1.25) + 0.22 * np.minimum(mirror.min(-1) / 0.025, 1.0)
    penalty = 1.15 * np.minimum(ratio, 4.0) + 2.0 * (~can) + 0.7 * (~opp) + 0.5 * (~same)
    raw = usefulness - penalty + 1.0 * blind
    if spec and spec.get("focus") in ("mirror", "fine"):
        # Require a velocity-only reversal to activate the bound at each
        # actual approach, in addition to a conflict across both histories.
        bridge = mirror.min(-1)
        raw = 1.2 * (bridge / 0.018).clip(-4, 1.5) + 0.5 * (both / 0.018).clip(-4, 1.5)
        raw += 0.75 * (speed / 0.41).clip(0, 1.3) + 0.25 * ((-removed) / 0.018).clip(-3, 1.0)
        raw -= 1.85 * ratio.clip(0, 4) + 3.0 * (~can) + 2.0 * (~opp) + 0.5 * (~same)
        raw += blind * 0.7 + 0.45 * (blind & (bridge > 0))
        if spec["focus"] == "fine":
            # Reward compact sensor overlap and preserve a strictly positive
            # margin on the physical test at both actual decision states.
            raw -= 2.25 * ratio.clip(0, 3.0) + 1.35 * np.minimum(1.0, ratio / 0.45)
            raw += 0.75 * (bridge / 0.008).clip(-2.0, 1.0)
            raw -= 0.4 * np.maximum(0.0, (speed - 0.5) / 0.08)
        if spec.get("window"):
            # The controller also remembers the recent targets.  Any unequal
            # target or separated proprioceptive sample breaks this ambiguity.
            history = int(spec["window"])
            k = spec["decision"]
            assert 0 < history <= k - start + 1
            peak = ratio[k - history + 1 : k + 1].max(0)
            known = same[k - history + 1 : k + 1].all(0)
            raw[k] -= 4.0 * peak.clip(0, 4) + 8.0 * (~known)
            raw[k] += 1.5 * ((peak <= 1) & known & blind[k] & (bridge[k] > 0))
        if "decision" in spec:
            raw[np.arange(len(raw)) != spec["decision"]] = -1.0e6
    raw[:start] = -1.0e6
    tick = np.argmax(raw, 0)
    idx = (tick, np.arange(len(tick)))
    return raw[idx], tick


def waveform(parameters, length, tail):
    """Start and finish a short transverse acceleration command through the legs."""
    t = (np.arange(length)[:, None] + 1) * 0.02
    amp, hz, phase, decay = parameters[:, :4].T
    duration = length * 0.02
    angle = 2 * np.pi * hz * t + phase
    onset = np.clip(t / 0.15, 0, 1)
    fade = np.clip((duration - t + 0.02) / np.maximum(0.02, decay), 0, 1)
    pulse = amp * np.sin(angle) * onset * fade
    count = parameters.shape[1] - 4
    pulse[-count:] += parameters[:, 4:].T
    return np.pad(pulse, ((0, tail), (0, 0)))


def simulate(d, out, spec):
    import torch
    import liquid_test as lab
    import route

    if spec.get("mode") == "fit_step":
        return fit_step(d, out, spec)
    seed = spec["seed"]
    rng = np.random.default_rng(seed + 35)
    length = spec.get("length", 50)
    tail = spec.get("tail", 32)
    copies = spec.get("copies", 1)
    n = d.n // (copies * 2)
    assert n * copies * 2 == d.n
    rounds = spec.get("rounds", 1)
    mean = np.array(spec.get("mean", [1.45, 2.56, 0.0, 0.10, *([0.0] * 7)]), float)
    sigma = np.array(spec.get("sigma", [0.70, 0.19, 1.9, 0.06, *([0.2] * 7)]), float)
    assert mean.shape == sigma.shape and len(mean) > 4
    minimum = sigma * 0.026
    upper = np.array([3.7, 3.1, 12.0, 0.35, *([2.3] * (len(mean) - 4))])
    lower = np.array([0.15, 1.95, -12.0, 0.02, *([-2.3] * (len(mean) - 4))])
    champion = mean.copy()
    value = -np.inf
    rows = []
    for epoch in range(rounds):
        params = np.clip(mean + rng.normal(size=(n, len(mean))) * sigma, lower, upper)
        if "release" in spec:
            assert rounds == 1
        if not spec.get("independent", False):
            params[0] = mean
            params[1] = champion
        if "fixed" in spec:
            for k, p in enumerate(spec["fixed"]):
                params[k] = p
        params_all = np.repeat(params, copies, axis=0)
        profile = waveform(params_all, length, tail)
        state = dict(spec, shifts_mm=[spec.get("lateral_mm", 0.5)], depth=spec.get("depth", 0.12))
        diag = {}
        preparation_states = []

        def observe():
            if diag.get("preparing"):
                preparation_states.append(route.state(d.env)[:, 7:13].clone())
            diag["max_travel"] = diag["max_travel"].maximum(d.observe_water()[:, :2].abs().amax(1))
            diag["min_load"] = diag["min_load"].minimum(d.contact()[1][:, :, 2].amin(1))

        diag["max_travel"] = d.zeros.clone()
        diag["min_load"] = d.zeros + 1.0e4
        d.measure_step = observe
        data = lab.build(d, state, seed + epoch, slots=2)
        g = data["group"]
        s = data["slot"]
        pair = np.lexsort((s, g)).reshape(-1, 2)
        signs = d.tensor((2 * s - 1).astype(float))
        idx = data["idx"]
        models = data["poses"]
        Q = d.tensor(np.stack([m.q for m in models]))[idx]
        nominal = Q + d.tensor(np.stack([lab.least_torque(m, -1)[0] for m in models]))[idx]
        origin = d.tensor(np.stack([m.p for m in models]))[idx]
        center = d.tensor(np.stack([m.center for m in models]))[idx]
        matrix = d.tensor(np.stack([lab.balance_matrix(m) for m in models]))[idx]
        mass = float(models[0].mass.sum()) + lab.SPEC["total_kg"]
        desired = d.tensor([0.0, -0.36, 0.0])
        drive = d.tensor(profile[:, g]) * signs[None, :]
        recorded = None
        if "targets_from" in spec:
            # Isolate a change to the bottle constraint without letting the
            # outer balance controller generate a different joint trajectory.
            # Only position references are replayed. States and forces evolve.
            path = (HERE / "runs" / spec["targets_from"]).resolve()
            assert path.is_relative_to(HERE / "runs") and rounds == 1 and "prepare" not in spec
            with np.load(path / "approach.npz") as prior:
                assert np.array_equal(prior["profile"], profile) and np.array_equal(prior["pair"], pair)
                assert abs(float(prior["step"]) - d.h) < 1e-8
                recorded = d.tensor(prior["targets"]).reshape(len(profile), d.n, 4, 3)
        prep = None
        if "prepare" in spec:
            import pulse_fit

            prep = d.tensor(pulse_fit.prep_table(spec["prepare"]))
            assert len(prep) + 2 == tail and not spec.get("free")
            assert spec["release"]["constant"] in (0, 1)
        diag["min_load"] = d.zeros + 1.0e4
        latent = d.observe_water().clone()
        samples = []
        for k, cmd in enumerate(drive):
            error = d.xyz() - origin
            velocity = d.d.root_lin_vel_w.torch
            cor = (36.0 * error + 7.0 * velocity).clamp(-1.5, 1.5)
            force = -mass * cor
            force[:, 1] += mass * cmd
            moment = torch.linalg.cross(origin - center, force) + torch.linalg.cross(error, d.gravity[None] * mass)
            moment -= 18.0 * (d.rpy() - desired) + 1.5 * d.d.root_ang_vel_w.torch
            wrench = torch.cat([force, moment], 1)
            target = nominal + (matrix @ wrench[:, :, None]).view(d.n, 4, 3).clamp(-0.3, 0.3)
            if k >= length + spec.get("free", 0):
                target = nominal
            if prep is not None and k >= length + 2:
                target = nominal + prep[k - length - 2]
                diag["preparing"] = True
            if recorded is not None:
                target = recorded[k]
            d.advance(target)
            valid, level, _ = d.support()
            ready = (valid & (level == d.tensor([7, 7, 6, 6]))).all(1)
            fields = torch.stack(
                [d.hit | d.tilt, d.max_speed, d.max_tau, diag["max_travel"], diag["min_load"], ready], 1
            )
            samples.append(
                torch.cat(
                    [
                        route.state(d.env),
                        d.rpy(),
                        d.observe_water(),
                        d.feet().flatten(1),
                        d.momentum(),
                        target.flatten(1),
                        fields,
                        d.contact()[1][:, :, 2],
                        d.d.applied_torque.torch,
                    ],
                    1,
                )
            )
        d.measure_step = None
        z = torch.stack(samples).cpu().numpy()
        assert z.shape == (len(profile), d.n, 137) and np.isfinite(z).all()
        result = dict(
            state=z[:, :, :75],
            rpy=z[:, :, 75:78],
            water=z[:, :, 78:82],
            feet=z[:, :, 82:94].reshape(len(z), d.n, 4, 3),
            moments=z[:, :, 94:103],
            targets=z[:, :, 103:115],
            summary=z[:, :, 115:121],
            normal=z[:, :, 121:125],
            motor=z[:, :, 125:137],
        )
        if prep is not None:
            result["preparation_velocity"] = torch.stack(preparation_states).cpu().numpy()
            assert len(preparation_states) == len(prep) * round(0.020 / d.h)
        if "release" in spec:
            released = execute(d, out, spec, pair, rng, models, result["targets"], result["state"][-1, :, 10])
            if "continue" in spec:
                continue_step(d, out, spec, released, rng, pair)
        score, tick = evaluate(result, pair, length + spec.get("free", 0), spec)
        score = score.reshape(n, copies)
        fitness = 0.5 * (score.min(1) + score.mean(1))
        order = np.argsort(-fitness)
        top = order[0]
        if fitness[top] > value:
            value = fitness[top]
            champion = params[top].copy()
        keep = params[order[: max(5, n // 10)]]
        mean = 0.2 * mean + 0.8 * keep.mean(0)
        sigma = np.maximum(0.25 * sigma + 0.75 * keep.std(0), minimum)
        audit = paired(result, pair)
        sl = slice(length, None)
        summary = dict(
            epoch=epoch + 1,
            score=float(fitness[top]),
            best=float(value),
            winner=champion.tolist(),
            eligible=int(audit["have"][sl].any(0).sum()),
            disjoint=int(audit["conflict"][sl].any(0).sum()),
            ambiguous=int(audit["blind"][sl].any(0).sum()),
            mirror=int((audit["blind"][sl] & (audit["mirror"][sl] > 0).all(-1)).any(0).sum()),
            max_speed=float(abs(audit["velocities"][sl]).max()),
            winner_index=int(top),
        )
        print(
            "Drive",
            epoch + 1,
            "score",
            round(value, 3),
            "eligible",
            summary["eligible"],
            "conflict",
            summary["disjoint"],
            "ambiguous",
            summary["ambiguous"],
            flush=True,
        )
        rows.append(summary)
        (out / "progress.json").write_text(json.dumps(rows, indent=2))
        if fitness[top] == value:
            np.savez_compressed(
                out / "approach.npz",
                **result,
                params=params_all,
                profile=profile,
                initial=latent.cpu().numpy(),
                pair=pair,
                slot=s,
                group=g,
                epoch=epoch + 1,
                tick=tick,
                score=score.reshape(-1),
                step=d.dt,
            )
    return dict(rounds=rounds, rows=rows, measured_pairs=d.n // 2, champion=champion.tolist(), deployment_ready=False)


def execute(d, out, spec, pair, rng, models, targets, omega_x):
    """Continue from the actual moving states. Use one target trace per nominated foot."""
    cfg = spec["release"]
    base = (HERE / "runs" / cfg["parent"] / "response.npz").resolve()
    assert base.is_relative_to(HERE / "runs")
    with np.load(base) as ref:
        idx = np.lexsort((ref["slot"], ref["group"])).reshape(-1, 4, 2)
        u = ref["pulse"][:, idx]
        assert np.max(abs(u[:, :, :, 0] - u[:, :, :, 1])) < 1.0e-7
        nominal = np.mean(u[:, :, :, 0], axis=1).astype(float)
    assert nominal.shape == (4, 4, 4, 3) and len(models) == 1
    # Commit using exactly one source. The 80 ms pulse is open loop.
    m = models[0]
    assert sum(k in cfg for k in ("history", "constant", "omega_x")) <= 1
    if "history" in cfg:
        age, joint, threshold = cfg["history"]
        foot = np.where(targets[-age, :, joint] > threshold, 2, 3)
    elif "omega_x" in cfg:
        foot = np.where(omega_x < cfg["omega_x"], 2, 3)
    elif "constant" in cfg:
        foot = np.full(d.n, int(cfg["constant"]))
    else:
        direction = d.observe_water()[:, 3].cpu().numpy()
        foot = np.where(direction > 0, 2, 3)
    if cfg.get("front") and "constant" not in cfg:
        foot = foot - 2
    if cfg.get("flip"):
        foot = 3 - foot if cfg.get("flip_both") else foot ^ 1
    if "constant" in cfg:
        assert not cfg.get("flip")
    if cfg.get("front"):
        assert (foot < 2).all()
    if "feet" in cfg:
        assert all(k not in cfg for k in ("constant", "front", "flip"))
        mapping = np.asarray(cfg["feet"])
        assert mapping.shape == (2,) and mapping[0] in (0, 2) and mapping[1] in (1, 3)
        foot = mapping[foot % 2]
    pattern = np.zeros((4, 4, 3))
    pattern[:, :, 2] = -0.5
    pattern[np.arange(4), np.arange(4), 2] = 0.0
    pattern[np.arange(4), 3 - np.arange(4), 2] = 1.0
    gradient = -(pattern.reshape(4, 12) @ m.jac.T).reshape(4, 4, 3) / 20.0
    means = np.array(cfg.get("profile", [0.0, 0.0, 0.0, 0.0]))
    sigma = np.array(cfg.get("scatter", [0.0, 0.0, 0.0, 0.0]))
    tests = means + rng.standard_normal((len(pair), *means.shape)) * sigma
    tests[0] = means
    for i, profile in enumerate(cfg.get("fixed", [])):
        tests[i] = profile
    param = np.empty((d.n, *means.shape))
    param[pair] = tests[:, None]
    if param.ndim == 2:
        values = param
    else:
        values = param[np.arange(d.n), foot % 2]
    assert np.allclose(param[pair[:, 0]], param[pair[:, 1]])
    command = nominal[:, foot] + gradient[foot][None] * values.T[:, :, None, None]
    target = d.tensor(command)
    if "correction" in cfg:
        import pulse_fit

        paths = cfg["correction"]
        if isinstance(paths, list):
            assert len(paths) == 2
            values = np.concatenate([pulse_fit.read(paths[0])[:2], pulse_fit.read(paths[1])[2:]])
        else:
            values = pulse_fit.read(paths)
        target += d.tensor(values[foot].swapaxes(0, 1))
    d.record.clear()
    d.sample()
    d.measure_step = d.sample
    for k in range(4):
        d.advance(target[k])
    d.measure_step = None
    arrays = d.export(pulse=target.cpu().numpy(), foot=foot, nominal=nominal, settings=tests, pairs=pair)
    assert np.array_equal(arrays["state"][0, :, 10], omega_x)
    if not any(k in cfg for k in ("history", "constant", "omega_x")):
        assert np.array_equal(arrays["water"][0, :, 3], direction)
    np.savez_compressed(out / "lift.npz", **arrays)
    return arrays


def continue_step(d, out, spec, archive, rng, pairs, idx=None):
    """Try to land the released foot one tread higher without reloading its old tread."""
    import learn_stride
    import stride
    import torch

    cfg = spec["continue"]
    if "trained" in cfg:
        location = (HERE / "runs" / cfg["trained"]).resolve()
        assert location.is_relative_to(HERE / "runs")
        learned = json.loads(location.read_text())
        cfg = {**learned, **cfg, "init": {**learned["init"], **cfg.get("init", {})}}
    if "by_foot" in cfg:
        # The discrete release decision is already available to the controller.
        # Condition the subsequent swing on that choice with no further liquid input.
        assert idx is None and "choices" not in cfg and "trained" not in cfg
        paths = cfg["by_foot"]
        rows = []
        for i, (key, name) in enumerate(paths.items()):
            path = (HERE / "runs" / name).resolve()
            assert path.is_relative_to(HERE / "runs")
            rows.append(json.loads(path.read_text()))
        assert len({row["parent"] for row in rows}) == 1
        assert not any(row.get("prepare") for row in rows)
        cfg = dict(cfg, parent=rows[0]["parent"], choices=rows)
        lookup = {int(k): i for i, k in enumerate(paths)}
        idx = np.array([lookup[f] for f in archive["foot"]])
    seed = dict(parent=cfg.get("parent", "flight-train01/test05/gait.json"))
    keys, mu, *_ = learn_stride.config(seed, Path(stride.__file__).resolve().parent)
    options = cfg.get("choices", [{}])
    assert len(pairs) % len(options) == 0
    training = idx is not None and "by_foot" not in cfg
    if idx is None:
        pick = rng.permutation(len(pairs)) % len(options)
        assignment = np.empty(d.n, dtype=int)
        assignment[pairs] = pick[:, None]
    else:
        assignment = idx
    params = np.repeat(mu[None], len(options), axis=0)

    def setting(name, default):
        return d.tensor([x.get(name, cfg.get(name, default)) for x in options])[assignment]

    for i, change in enumerate(options):
        for name, value in {**cfg.get("init", {}), **change.get("init", {})}.items():
            params[i, keys.index(name)] = value
    d.setup(params[assignment])
    foot = d.tensor(archive["foot"]).long()
    assert ((0 <= foot) & (foot < 4)).all()
    d.fast = True
    d.batch_reverse = (foot == 2) | (foot == 1)
    d.batch_alternate = d.batch_reverse & False
    d.batch_period = setting("period", 38.0)
    start, position, rotation = d.rest(6)
    # All four feet start on actual anchors, except that one is now in air.
    # d.command uses a continuous first swing and a reversed diagonal if RR lifted.
    real = d.feet().clone()
    pose = d.xyz().clone()
    anchors = real.clone()
    anchors[:, :, 2] = start[:, :, 2]
    lift = setting("lift", 0.020)
    anchors[d.ids, foot, 2] += lift
    p = position.clone()
    p[:, 0] = torch.lerp(p[:, 0], pose[:, 0], setting("position", 1.0))
    p[:, 2] = torch.lerp(p[:, 2], pose[:, 2], setting("height", 1.0))
    side = d.batch_reverse.float() * 2.0 - 1.0
    p[:, 0] += setting("x0", 0.0)
    p[:, 1] += setting("y0", 0.0) * side
    p[:, 2] += setting("z0", 0.0)
    rotation = rotation.clone()
    rotation[:, 0] += setting("roll0", 0.0) * side
    rotation[:, 1] += setting("pitch0", 0.0)
    d.templates[(False, 6)] = (anchors, p, rotation)
    d.prev = d.q().clone()
    contact = d.zeros.bool()
    clips = d.zeros.clone()
    peak = d.zeros.clone()
    target_level = 7 + (foot < 2).float()

    def track():
        nonlocal contact, clips, peak
        points, f = d.contact()
        normal = f[d.ids, foot, 2]
        # Any loaded contact on the old surface or below the next riser is a failure.
        reloaded = (normal > 1.0) & (
            (points[d.ids, foot, 2] < target_level * 0.15 - 0.02)
            | (points[d.ids, foot, 0] < (target_level - 1) * 0.315)
        )
        contact |= reloaded
        peak = peak.maximum(torch.where(reloaded, normal, 0.0))
        clips = clips.maximum(abs(d.observe_water()[:, :2]).amax(1))

    d.measure_step = track
    blend = setting("blend", 0.0)
    previous = d.tensor(archive["pulse"][-1])
    inherit = setting("inherit", 0.0)
    handoff = setting("handoff", 0.0)
    released = d.tensor(np.arange(4))[None] == foot[:, None]
    keep_pulse = any("inherit" in c or "handoff" in c for c in [cfg, *options])
    protect = any("tuck0" in c for c in [cfg, *options])
    if protect:
        # The lifting foot can strike the original tread again during the
        # first double-support transition. Temporarily shorten this leg by
        # bending the knee. Compensate hip angle to preserve its direction.
        increments = [setting("tuck" + str(i), 0.0) for i in range(4)]
        axis = torch.stack([d.zeros, setting("hip_ratio", 0.53), d.zeros - 1.0], 1)
        bend = released[:, :, None] * axis[:, None, :]
    history = []
    delay = setting("delay", 0.0)
    duration = int((delay + d.batch_period).max()) + cfg.get("hold", 45)
    if cfg.get("prepare"):
        from isaaclab.utils.math import quat_from_euler_xyz

        # Move the COM into the support triangle before swinging the
        # diagonally opposite leg. The released foot stays in air.
        # No kinematic attachment to the terrain is used at any point.
        r = quat_from_euler_xyz(*rotation.unbind(1))
        q = d.ik(anchors - p[:, None], r)
        weight = setting("front_fraction", 0.63)
        fixed = setting("side_fraction", 0.5)
        first = (foot == 2).float()
        pressure = torch.stack(
            [
                torch.lerp(weight - fixed, fixed, first),
                torch.lerp(fixed, weight - fixed, first),
                (1.0 - first) * (1.0 - weight),
                first * (1.0 - weight),
            ],
            dim=-1,
        )
        if (foot < 2).any():
            forepressure = torch.stack(
                [
                    (foot == 1) * (1 - weight),
                    (foot == 0) * (1 - weight),
                    torch.where(foot == 0, fixed, weight - fixed),
                    torch.where(foot == 1, fixed, weight - fixed),
                ],
                dim=-1,
            )
            pressure = torch.where((foot < 2)[:, None], forepressure, pressure)
        assert (pressure >= 0).all()
        compensation = d.forces(q, r, pressure, d.zeros[:, None].expand(-1, 3))
        preload = q + setting("support", 1.0)[:, None, None] * compensation
        prep = setting("preparation", 0.8)
        fade = setting("fade", 1.0)
    for k in range(duration):
        command = d.command(6, k + 1 - delay, 38)
        if cfg.get("prepare"):
            shift = stride.ease((k + 1) / (delay * prep).clamp_min(1))
            stance = torch.lerp(previous, preload, shift[:, None, None])
            lam = ((k + 1 - delay) / (1.0 + fade))[:, None, None].clamp(0, 1)
            command = torch.lerp(stance, command, lam)
        else:
            lam = ((k + 1) / (1.0 + blend))[:, None, None].clamp(0, 1)
            command = torch.lerp(previous, command, lam)
        if keep_pulse:
            # The regular controller assumes initial support on all four
            # feet. The released leg must stay unloaded as the diagonal
            # begins to swing, especially for a rear-first transition.
            alpha = ((k + 1 - inherit) / (1 + handoff)).clamp(0, 1)
            active = torch.lerp(previous, command, alpha[:, None, None])
            command = torch.where(released[:, :, None], active, command)
        if protect and k < len(increments):
            command = command + increments[k][:, None, None] * bend
        d.advance(command)
        flags, index, loads = d.support()
        history.append(
            torch.cat(
                [
                    d.xyz(),
                    d.rpy(),
                    d.d.root_lin_vel_w.torch,
                    d.d.root_ang_vel_w.torch,
                    index,
                    flags,
                    loads[:, :, 2],
                    d.feet().flatten(1),
                    d.observe_water(),
                    d.hit[:, None],
                    d.tilt[:, None],
                    d.max_speed[:, None],
                    d.max_tau[:, None],
                    contact[:, None],
                    clips[:, None],
                    peak[:, None],
                    d.collision[:, None],
                    command.flatten(1),
                ],
                1,
            )
        )
    d.measure_step = None
    stream = torch.stack(history).cpu().numpy()
    assert stream.shape[2] == 60 and np.isfinite(stream).all()
    recent = stream[-20:]
    if training:
        return stream
    supported = ((recent[:, :, 12:16] == [8, 8, 7, 7]) & (recent[:, :, 16:20] > 0)).all((0, 2))
    quiet = (np.linalg.norm(recent[:, :, 6:9], axis=-1) < 0.12) & (np.linalg.norm(recent[:, :, 9:12], axis=-1) < 0.55)
    last = stream[-1]
    viable = (last[:, 40:42].sum(-1) == 0) & (last[:, 42] <= 28.01) & (last[:, 43] <= 33.501)
    travel = last[:, 0] - pose[:, 0].cpu().numpy()
    reached = viable & supported & quiet.all(0) & (travel >= 0.24)
    passed = reached & (last[:, 44] == 0) & (last[:, 45] < 0.0389)
    np.savez_compressed(
        out / "next.npz",
        history=stream,
        pairs=pairs,
        choice=assignment,
        advance=travel,
        settled=quiet.all(0),
        support=supported,
        clear=viable,
        regained=reached,
        passed=passed,
    )
    print(
        "Next tread",
        int(viable.sum()),
        int(reached.sum()),
        int(passed.sum()),
        "both",
        int(passed[pairs].all(1).sum()),
        "no retouch",
        int((last[:, 44] == 0).sum()),
        "no clipping",
        int((last[:, 45] < 0.0389).sum()),
        flush=True,
    )


def fit_step(d, out, spec):
    """Train a continuation from recorded liquid and joint velocities. Replays are development only."""
    import route
    import learn_stride

    source = (HERE / "runs" / spec["source"]).resolve()
    assert source.is_relative_to(HERE / "runs")
    info = json.loads((source / "settings.json").read_text())["spec"]
    with np.load(source / "lift.npz") as saved:
        pairs = saved["pairs"]
        start = saved["state"][-1]
        archive = dict(foot=saved["foot"], pulse=saved["pulse"])
    assert len(pairs) * 2 == d.n
    cfg = spec["continue"]
    engine = dict(parent=cfg.get("parent", "flight-train01/test05/gait.json"), init=cfg.get("init", {}))
    base = Path(learn_stride.stride.__file__).resolve().parent
    keys, params, std, low, high = learn_stride.config(engine, base)
    # Reference offsets applied only at the first transition from three supports.
    aux = {
        "x0": [0.018, 0.018, -0.04, 0.075],
        "z0": [-0.004, 0.009, -0.034, 0.034],
        "pitch0": [0.03, 0.037, -0.13, 0.18],
        "y0": [0.0, 0.016, -0.075, 0.075],
        "roll0": [0.0, 0.045, -0.22, 0.22],
        "lift": [0.026, 0.014, 0.004, 0.085],
        "period": [39.0, 2.4, 33.0, 51.0],
        "blend": [1.4, 1.0, 0.0, 6.0],
        "delay": [0.0, 0.7, -2.0, 4.0],
        "placement": [0.104, 0.017, 0.056, 0.145],
    }
    aux.update(spec.get("bounds", {}))
    names = list(aux)
    ref, sig, lo, hi = np.array(list(aux.values())).T
    ref = np.r_[ref, params]
    sig = np.r_[sig, std * spec.get("scale", 0.22)]
    lo = np.r_[lo, low]
    hi = np.r_[hi, high]
    for key, value in spec.get("tune", {}).items():
        sig[len(names) + keys.index(key)] = value
    if "start" in spec:
        path = (HERE / "runs" / spec["start"] / "step-gait.json").resolve()
        assert path.is_relative_to(HERE / "runs")
        if spec.get("start_elite"):
            path = path.with_name("elite.json")
        trained = json.loads(path.read_text())
        ref = np.array(
            [trained.get(k, ref[i]) for i, k in enumerate(names)]
            + [trained["init"].get(k, ref[len(names) + j]) for j, k in enumerate(keys)]
        )
    for key, value in spec.get("initial", {}).items():
        ref[names.index(key)] = value
    shape = ref.copy()
    best = -1.0e6
    floor = sig * spec.get("floor", 0.07)
    rng = np.random.default_rng(spec["seed"])
    repeat = spec.get("repeats", 1)
    size = len(pairs) // repeat

    def decode(row):
        return dict(
            **dict(zip(names, row[: len(names)])),
            init=dict(zip(keys, row[len(names) :])),
            prepare=cfg.get("prepare", False),
            parent=engine["parent"],
        )

    def quality(z, state):
        last = z[-1]
        viable = (z[:, :, 40:42].sum(-1) == 0) & (z[:, :, 42] <= 28.01) & (z[:, :, 43] <= 33.501)
        q = (z[:, :, 12:16] == [8, 8, 7, 7]) & (z[:, :, 16:20] > 0)
        loaded = q.sum(2)
        stable = (np.linalg.norm(z[:, :, 6:9], axis=2) < 0.12) & (np.linalg.norm(z[:, :, 9:12], axis=2) < 0.55)
        distance = z[:, :, 0] - state[None, :, 0]
        ascend = z[:, :, 2] - state[None, :, 2]
        progress = (distance / 0.29).clip(0, 1) + 0.5 * (ascend / 0.15).clip(0, 1)
        standing = (loaded == 4) & stable & viable
        end = standing[-20:].all(0) & (distance[-1] >= 0.24)
        travel = z[:, :, 45]
        safe = viable & (z[:, :, 44] == 0) & (travel < 0.0389)
        success = end & safe[-1]
        # Penalise roll, pitch and relative liquid displacement at each instant.
        rate = (
            abs(z[:, :, 3]) * 4
            + abs(z[:, :, 4] + 0.36) * 3
            + abs(z[:, :, 1]) * 5
            + 0.07 * np.linalg.norm(z[:, :, 9:12], axis=2)
        )
        periodic = np.minimum(1.0, (np.abs(z[:, :, 36:38]).max(2) / 0.0389) ** 2)
        score = viable * (2.7 + progress + 0.28 * loaded - 0.55 * rate.clip(0, 2) - 0.30 * periodic)
        # Include the prefix so an early fall cannot win by standing again at the end.
        score = (score + 1.6 * safe).mean(0) + 2.0 * viable[:44].mean(0) + 1.3 * safe[:44].mean(0)
        score += standing[-20:].mean(0) + 0.5 * end + 1.5 * success
        score -= 0.4 * ((travel[-1] - 0.030) / 0.010).clip(0, 1) + 0.45 * last[:, 44]
        if spec.get("keep_clear"):
            # Add graded feedback on the initial toe clearance and impact.
            # The success test still rejects any early reloading over 1 N.
            j = archive["foot"]
            minimum = z[:5, np.arange(d.n), 26 + 3 * j].min(0) - np.where(j < 2, 1.084, 0.934)
            score += spec["keep_clear"] * ((minimum / 0.015).clip(-0.5, 1) - (last[:, 46] / 100.0).clip(0, 1.0))
        if spec.get("target_foot"):
            # A collision-free return to the lower tread can satisfy the
            # prefix score. Penalise the distal foot deficit independently.
            toes = z[:, :, 24:36].reshape(len(z), d.n, 4, 3)
            threshold = np.array([7, 7, 6, 6]) * 0.315 + 0.043
            high = np.array([8, 8, 7, 7]) * 0.15 + 0.032
            approach = ((toes[..., 0] - threshold + 0.16) / 0.16).clip(0, 1)
            approach *= (1.0 - abs(toes[..., 2] - high) / 0.20).clip(0, 1)
            loaded_goal = 0.95 * approach + 1.0 * q
            progress = loaded_goal[..., :2].sum(2) + 0.55 * loaded_goal[..., 2:].sum(2)
            progress += (1.0 - np.abs(z[:, :, 1]) / 0.12).clip(0, 1) * 0.65
            progress += (distance / 0.27).clip(0.0, 1.0) * 1.25
            score += spec["target_foot"] * (progress[14:] * (0.25 + 0.75 * viable[14:])).mean(0)
        return score, success, viable[-1], end

    rows = []
    for iteration in range(spec["rounds"]):
        cand = np.clip(ref + rng.standard_normal((size, len(ref))) * sig, lo, hi)
        cand[0], cand[1] = ref, shape
        cand[:, names.index("period")] = np.rint(cand[:, names.index("period")])
        options = [decode(row) for row in cand]
        ix = rng.permutation(len(pairs)) % size
        mapping = np.empty(d.n, int)
        mapping[pairs] = ix[:, None]
        # Apply a rigid translation only during training. The confirmation
        # run really starts on the adjusted depth and excites its own water.
        delta = cand[mapping, names.index("placement")] - info.get("depth", 0.12)
        state = start.copy()
        state[:, [0, 13, 26]] += delta[:, None]
        d.clear()
        route.restore(d.env, d.tensor(state))
        d.clear()
        test_cfg = dict(spec)
        test_cfg["continue"] = dict(cfg, choices=options)
        z = continue_step(d, out, test_cfg, archive, rng, pairs, idx=mapping)
        score, passed, clear, reached = quality(z, state)
        if "specialize" in spec:
            focus = np.flatnonzero(archive["foot"] == spec["specialize"])
            assert np.all(np.bincount(mapping[focus], minlength=size) == repeat)
            values = score[focus[np.argsort(mapping[focus])]].reshape(size, repeat)
        else:
            values = score[np.argsort(mapping)].reshape(size, repeat * 2)
        fitness = 0.4 * values.mean(1) + 0.6 * values.min(1)
        order = np.argsort(-fitness)
        top = order[0]
        keep = cand[order[: max(5, size // 12)]]
        ref = ref * 0.22 + 0.78 * keep.mean(0)
        sig = np.maximum(0.24 * sig + 0.76 * keep.std(0), floor)
        if fitness[top] > best:
            best = fitness[top]
            shape = cand[top].copy()
            (out / "step-gait.json").write_text(json.dumps(decode(shape), indent=2, default=lt.plain))
            np.savez_compressed(
                out / "training.npz",
                scores=score,
                order=order,
                parameters=cand,
                assignment=mapping,
                history=z[:, mapping == top],
                foot=archive["foot"][mapping == top],
                passed=passed,
                valid=clear,
                reached=reached,
                terminal=z[-1],
                epoch=iteration + 1,
            )
        item = dict(
            epoch=iteration + 1,
            score=float(fitness[top]),
            peak=float(best),
            clear=int(clear.sum()),
            reached=int(reached.sum()),
            passed=int(passed.sum()),
            joint=int(passed[pairs].all(1).sum()),
            valid_travel=int((z[-1, :, 45] < 0.0389).sum()),
            no_reloading=int((z[-1, :, 44] == 0).sum()),
            prefix=float((z[:, :, 40:42].sum(-1) == 0).sum(0).mean()),
        )
        rows.append(item)
        (out / "progress.json").write_text(json.dumps(rows, indent=2))
        print(
            "Continue",
            iteration + 1,
            "best",
            round(best, 3),
            "steps",
            item["clear"],
            item["reached"],
            item["passed"],
            "of pairs",
            item["joint"],
            "mean",
            round(item["prefix"], 2),
            flush=True,
        )
    (out / "elite.json").write_text(json.dumps(decode(ref), indent=2, default=lt.plain))
    return dict(generations=len(rows), progress=rows, training_from=spec["source"], deployment_ready=False)


def lift(z, p, r):
    data = r["state"].astype(float)
    assert np.array_equal(data[0], z["state"][-1])
    assert np.array_equal(r["moments"][0], z["moments"][-1])
    assert np.array_equal(p, r["pairs"])
    t = test.T
    assert abs((len(data) - 1) * float(r["step"]) - t) < 1.0e-7
    n = len(data[0])
    idx = np.arange(n)
    feet = r["feet"].astype(float)
    corners = feet[0].copy()
    corners[:, :, 2] = [1.05, 1.05, 0.9, 0.9]
    foot = r["foot"]
    pivot = corners[idx, np.array([1, 0, 0, 1])[foot]]
    line = corners[idx, np.array([2, 3, 3, 2])[foot]] - pivot
    sign = np.sign(np.cross(line, corners[idx, 3 - foot] - pivot)[:, 2])
    e = line * sign[:, None] / np.linalg.norm(line, axis=1)[:, None]
    mom = r["moments"].astype(float)
    R = test.CENTER - pivot
    spin = ((mom[..., 3:6] + np.cross(R, mom[..., :3])) * e).sum(-1)
    gravity = (np.cross(mom[..., 6:] + R * test.MASS, lt.GRAV) * e).sum(-1)
    H = spin[-1]
    reserve = (H - spin[0]) / t - gravity[:-1].mean(0)
    centre = mom[..., 6:8] / test.MASS
    delta = np.linalg.norm(centre[:-1].mean(0) - centre[0], axis=-1)
    lever = test.MASS * np.linalg.norm(np.cross(e, lt.GRAV), axis=-1)
    assert (abs(gravity[:-1].mean(0) - gravity[0]) <= delta * lever + 1.0e-6).all()
    force = r["force"][1:].astype(float)
    linear = (mom[-1, :, :3] - mom[0, :, :3]) / t - test.MASS * lt.GRAV - force.sum(2).mean(0)
    assert np.max(abs(linear)) < 0.002
    points = r["points"][1:].astype(float)
    torque = np.cross(np.nan_to_num(points) - pivot[:, None], force).sum(2).mean(0)
    support = (torque * e).sum(-1)
    mean_location = support.copy()
    if "patch_moment" in r:
        assert np.max(abs(force - r["patch_force"][1:])) < 0.005
        individual = r["patch_moment"][1:].astype(float) + np.cross(R[:, None], force)
        support = (individual.sum(2).mean(0) * e).sum(-1)
    mask = np.eye(4, dtype=bool)[foot]
    minimum = np.where(mask, np.inf, force[..., 2]).min((0, 2))
    maximum = np.where(mask, force[..., 2], 0.0).max((0, 2))
    clearance = feet[-1, idx, foot, 2] - feet[0, idx, foot, 2]
    contact = (minimum > 5.0) & (maximum < 1.0) & (clearance > 0.005)
    status = r["flags"][-1]
    safe = (status[:, :2].sum(1) == 0) & (status[:, 2] <= 28.01) & (status[:, 3] <= 33.501)
    safe &= np.linalg.norm(data[1:, :, 7:10], axis=2).max(0) < 0.12
    safe &= np.linalg.norm(data[1:, :, 10:13], axis=2).max(0) < 0.55
    safe &= abs(r["water"][:, :, :2]).max((0, 2)) < 0.0389
    good = (
        contact
        & safe
        & (abs(H) <= test.H_MAX)
        & (delta <= test.DRIFT)
        & (support >= test.SUPPORT)
        & (reserve >= test.SUPPORT)
    )
    metrics = paired(z, p)
    possible = metrics["need"][-1][np.arange(len(p))[:, None], np.array([0, 1]), foot[p]] <= test.H_MAX + test.TOL
    assert not (good[p] & ~possible).any()
    informed = good[p].all(1)
    valid = metrics["blind"][-1]
    strict = valid & (metrics["mirror"][-1] > 0).all(1)
    decisive = strict & informed
    return dict(
        foot=foot[p],
        minimum=minimum[p],
        maximum=maximum[p],
        lift=clearance[p],
        end=H[p],
        mean_com=delta[p],
        contact_reserve=support[p],
        mean_location_reserve=mean_location[p],
        effective_reserve=reserve[p],
        safety=safe[p],
        contacts=contact[p],
        success=good[p],
        certificate=valid,
        mirrored=strict,
        individual=informed,
        confirmed=valid & informed,
        decisive=decisive,
        command=r["settings"],
    )


def release_report(data, record, fields, path):
    raw = dict(np.load(path / "lift.npz"))
    pairs = data["pair"]
    result = lift(data, pairs, raw)
    keys = ("certificate", "mirrored", "individual", "confirmed", "decisive", "success", "contacts", "safety")
    counts = {k: int(result[k].sum()) for k in keys}
    print("Executed lifts", counts)
    record.update(release_counts=counts, dose=raw["settings"], valid_lifts=result)
    signals = fields["ambiguity"]
    # Exact command history is available as controller memory if retained.
    mask = fields["equal"] & (signals <= 1.0)
    length = np.flip(np.cumprod(np.flip(mask, axis=0), axis=0), axis=0).sum(0)
    record["shared_ticks"] = length
    rank = np.argsort(signals[-1] - result["decisive"] * 12.0 - result["confirmed"] * 5.0 - result["individual"] * 2.0)
    case = []
    for i in rank[:10]:
        before = {k: v[-1, i] for k, v in fields.items()}
        after = {k: v[i] for k, v in result.items()}
        case.append(
            dict(
                group=i,
                before=before,
                after=after,
                observation_ticks=length[i],
                waveform=data["params"][i],
                travel=data["summary"][-1, pairs[i], 3],
                initial=data["initial"][pairs[i]],
                approach_load=data["summary"][-1, pairs[i], 4],
            )
        )
    record["executed"] = case
    print(
        "First candidate",
        rank[0],
        "signals",
        np.round(case[0]["before"]["diff"], 4),
        "N",
        np.round(case[0]["after"]["minimum"], 3),
        "H",
        np.round(case[0]["after"]["end"], 4),
    )


def rate_audit(folder, save=True):
    """Sensitivities of the observation model. A command is remembered exactly."""
    data = dict(np.load(folder / "approach.npz"))
    pairs = data["pair"]
    m = paired(data, pairs)
    outcome = lift(data, pairs, dict(np.load(folder / "lift.npz")))
    strict = outcome["individual"] & m["conflict"][-1] & (m["mirror"][-1] > 0.0).all(1)
    trial = np.array([0.1, 0.2, 0.35, 0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0, 1.1, 1.25, 1.5, 2.0, 3.0])
    rows = []
    for history in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 16, 20):
        radius = m["ambiguity"][-history:].max(0)
        memory = m["equal"][-history:].all(0)
        rows.append(
            dict(
                ticks=history,
                equal=int(memory.sum()),
                common_report=[int(((radius <= s) & memory).sum()) for s in trial],
                jointly_certified=[int(((radius <= s) & memory & strict).sum()) for s in trial],
            )
        )
    info = dict(
        tolerances=dict(zip(NAMES, EPS)),
        scale=trial,
        windows=rows,
        distinct_commands=len(np.unique(data["profile"].T, axis=0)),
        n=len(pairs),
        strict_without_sensing=int(strict.sum()),
        control_steps=len(data["state"]),
        total_body_range=np.max(np.linalg.norm(data["state"][:, :, :3] - data["state"][:1, :, :3], axis=-1)),
        foot_shift=np.percentile(
            np.max(np.linalg.norm(data["feet"][-1] - data["feet"][0], axis=-1), axis=1), [5, 50, 95]
        ),
        initial_velocity=np.percentile(abs(data["initial"][:, 3]), [50, 95, 100]),
        deployment_ready=False,
    )
    if save:
        (folder / "sensitivity.json").write_text(json.dumps(info, default=lt.plain, allow_nan=False, indent=2))
    return info


def audit(path, save=False):
    meta = json.loads((path / "settings.json").read_text())["spec"]
    sl = meta.get("length", 50) + meta.get("free", 0)
    data = dict(np.load(path / "approach.npz"))
    fields = paired(data, data["pair"])
    ready = fields["have"][sl:]
    correct = fields["conflict"][sl:]
    overlap = fields["blind"][sl:]
    assert not (overlap & ~correct).any()
    x = fields["ambiguity"][sl:]
    alternate = fields["mirror"][sl:].min(-1) > 0
    v = abs(fields["velocities"][sl:]).min(2)

    def span(z, take):
        return np.percentile(z[take], [0, 5, 50, 95, 100]).tolist() if take.any() else []

    def count(y):
        return int(y.any(0).sum())

    record = dict(
        count=len(data["pair"]),
        epoch=data["epoch"].item(),
        n_valid=count(ready),
        n_excluded=count(correct),
        n_individual_mirror=count(alternate & ready),
        n_coincident=count(overlap),
        visual_error=span(x, correct),
        speed=span(v, ready),
        bounds=dict(zip(NAMES, EPS)),
        quiet=span(v, ready & (x < 1)),
        step=data["step"].item(),
        deployment_ready=False,
    )
    if correct.any():
        group = np.where(correct, x, np.inf).argmin(0)
        order = np.argsort(np.where(correct, x, np.inf).min(0))
    else:
        group = data["tick"] - sl
        order = np.argsort(-data["score"])
    picks = []
    for j in order[: min(12, max(1, count(correct)))]:
        t = int(sl + group[j])
        row = {k: val[t, j] for k, val in fields.items()}
        row.update(j=j, tick=t, motion=data["params"][j])
        picks.append(row)
    record["example"] = picks
    if "release" in meta:
        release_report(data, record, fields, path)
        rate_audit(path, save)
    print(
        {
            k: v
            for k, v in record.items()
            if k in ("count", "epoch", "n_valid", "n_excluded", "n_coincident", "n_individual_mirror", "visual_error")
        }
    )
    print(
        "example",
        {
            k: np.round(v, 4).tolist()
            for k, v in picks[0].items()
            if k in ("j", "tick", "diff", "geometric", "no_velocity", "velocities", "ambiguity", "margin", "mirror")
        },
    )
    if save:
        (path / "drive.json").write_text(json.dumps(record, indent=2, default=lt.plain, allow_nan=False))
    return record


def study(root=HERE / "runs", trials=("liquid-physics07/hold04", "liquid-physics08/hold04"), save=False):
    """Use the same prescribed paired waveforms, integrate the robot independently at each timestep."""
    arm = []
    labels = []
    files = []
    for trial in trials:
        folder = root / trial
        note = rate_audit(folder, save=save)
        values = dict(np.load(folder / "approach.npz"))
        raw = dict(np.load(folder / "lift.npz"))
        pairs = values["pair"]
        z = lift(values, pairs, raw)
        fields = paired(values, pairs)
        mask = z["decisive"]
        report = dict(
            trial=trial,
            **note,
            passed=int(z["success"].sum()),
            proven=int(z["certificate"].sum()),
            two_lifts=int(z["individual"].sum()),
            strict=int(mask.sum()),
            two_readings=int((mask & fields["equal"][-2] & (fields["ambiguity"][-2] <= 1.0)).sum()),
        )
        report["p50"] = np.median(fields["diff"][-1, mask], axis=0) if mask.any() else []
        report["p50_ratio"] = np.median(fields["ambiguity"][-1, mask]) if mask.any() else None
        predicted = values["targets"][-3, :, 0] > 0.106
        actual = values["water"][-1, :, 3] > 0.0
        report["predicts"] = int((predicted == actual).sum())
        report["oracle_matches"] = int(((raw["foot"] == 2) == actual).sum())
        sign = raw["foot"][pairs]
        alt = fields["need"][-1]
        assert not (mask & (alt.max(1).min(1) <= test.H_MAX + test.TOL)).any()
        if "constant" not in json.loads((folder / "settings.json").read_text())["spec"]["release"]:
            assert not (mask & (sign[:, 0] == sign[:, 1])).any()
        if (folder / "next.npz").exists():
            motion = dict(np.load(folder / "next.npz"))
            assert np.array_equal(motion["pairs"], pairs)
            final = motion["passed"][pairs] & z["success"]
            report.update(
                continuation_trials=int(final.sum()),
                both_continue=int(final.all(1).sum()),
                certified_continue=int((mask & final.all(1)).sum()),
            )
        print(
            folder.parent.name,
            folder.name,
            "foot decision",
            report["predicts"],
            "certified",
            report["strict"],
            "also two samples",
            report["two_readings"],
            "plus next step",
            report.get("certified_continue", "—"),
        )
        arm.append(report)
        labels.append(mask)
        files.append(values)
    first, second = files
    assert np.array_equal(first["profile"], second["profile"])
    assert np.array_equal(first["pair"], second["pair"])
    shared = labels[0] & labels[1]
    _, unique = np.unique(first["profile"].T, axis=0, return_index=True)
    history = shared.copy()
    for data in files:
        s = paired(data, data["pair"])
        history &= s["equal"][-2] & (s["ambiguity"][-2] <= 1.0)
    common = dict(
        arms=arm,
        ids=np.flatnonzero(shared),
        strict=int(shared.sum()),
        unique=len(unique),
        first_only=int(shared[unique].sum()),
        two_samples=int(history.sum()),
        deployment_ready=False,
    )
    print(
        "Same waveform",
        common["strict"],
        "two reads",
        common["two_samples"],
        "distinct",
        len(unique),
        common["first_only"],
    )
    if save:
        (root / trials[-1] / "repeat.json").write_text(json.dumps(common, indent=2, default=lt.plain, allow_nan=False))
    return common


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jobs", nargs="+")
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--compare", action="store_true")
    cases = parser.parse_args()
    if cases.compare:
        assert len(cases.jobs) == 2
        for name in cases.jobs:
            assert (HERE / "runs" / name).resolve().is_relative_to(HERE / "runs")
        study(trials=cases.jobs, save=cases.save)
        raise SystemExit
    for name in cases.jobs:
        root = (HERE / "runs" / name).resolve()
        assert root.is_relative_to(HERE / "runs")
        audit(root, cases.save)
