"""Unannounced commands on the old D1 ascent and on the continuous switchback gait.

The stop and go clocks run in the same simulation. Do not set any poses after the cue.
"""

import hashlib
import json
from pathlib import Path
import numpy as np
import torch
from isaaclab.utils.math import quat_from_euler_xyz

import stride
import switchback
import sudden_study as test
from restart_study import Stop


def begin(d, p, home, src, stage="mid", source=None):
    if hasattr(d, "live_cues"):
        # The simulator, contact solver, action memory and motor states stay
        # on the approach. Only the stop controller's internal clock restarts.
        data = d.live_cues
        assert np.array_equal(src, np.arange(d.n)) and not source
        assert float((d.state() - d.tensor(data["cue"])).abs().max()) < 1e-5
        delta = d.env.action_manager.action - d.tensor(data["memory"])
        assert float(delta.abs().max()) < 1e-6
        d.prev = d.q().clone()
        d.clear()
        return dict(data)
    if source:
        path = (home / "runs" / source / "cues.npz").resolve()
        assert path.is_relative_to(home / "runs")
        bank = np.load(path)
        ids = np.flatnonzero(bank[stage + "_valid"])[src]
        rows = [dict(direction=int(bank["direction"][i]), column=int(bank["column"][i])) for i in ids]
        test.place(d, rows)
        cue = bank[stage][ids]
        d.restore(d.tensor(cue[:, :37]))
        assert float((d.state() - d.tensor(cue[:, :37])).abs().max()) < 1e-4
        p.reset()
        p.supported()
        d.env.action_manager.action[:] = d.tensor(cue[:, 37:])
        return dict(
            cue=cue[:, :37],
            memory=cue[:, 37:],
            seed=bank["seeds"][ids],
            index=ids,
            row=test.as_array(d.env.scene.terrain.terrain_levels).copy(),
            col=test.as_array(d.env.scene.terrain.terrain_types).copy(),
        )
    saved, rows, eligible = test.source(home)
    ix = eligible[src]
    test.place(d, [rows[i] for i in ix])
    cue = saved[stage][ix]
    st = test.state_from_recording(cue)
    d.restore(d.tensor(st))
    assert float((d.state() - d.tensor(st)).abs().max()) < 1e-4
    p.reset()
    p.supported()
    d.env.action_manager.action[:] = d.tensor(cue[:, 63:])
    return dict(
        cue=st,
        memory=cue[:, 63:],
        seed=np.array([rows[j]["seed"] for j in ix]),
        index=ix,
        row=test.as_array(d.env.scene.terrain.terrain_levels).copy(),
        col=test.as_array(d.env.scene.terrain.terrain_types).copy(),
    )


def nominal(d, get):
    """Use the original four-foot reference and optionally shift its body or footholds."""
    side, front = d.side, d.front
    x = get("span", 0.1575)[:, None] * front - get("bias", 0.018)[:, None]
    y = get("width", 0.169)[:, None] * side
    z = 0.075 * front - get("height", 0.292)[:, None]
    rot = quat_from_euler_xyz(d.zeros, -get("pitch", 0.36), d.zeros)
    return d.ik(torch.stack([x, y, z], 2), rot)


def load_delay(d, home, name):
    """Load a frozen predictor once, outside the feedback loop."""
    path = (home / "runs" / name / "selector.npz").resolve()
    assert path.is_relative_to(home / "runs")
    assert (
        hashlib.sha256(path.read_bytes()).hexdigest() == json.loads(path.with_name("result.json").read_text())["sha256"]
    )
    with np.load(path) as model:
        return {k: d.tensor(model[k]) if k != "depth" else int(model[k]) for k in model}


def predict_delay(model, observation, memory):
    """Predict all 17 stop qualities from one observation, without a simulation preview."""
    state = observation.clone()
    state[:, 3:7] *= state[:, 6:7].sign()
    position = (state[:, 0] + 0.375) / stride.DEPTH
    state[:, 2] -= position * stride.RISE
    state[:, 0] = torch.sin(2 * np.pi * position)
    u = torch.cat([state, torch.cos(2 * np.pi * position)[:, None], memory], dim=1)
    mean = model["mean"]
    u = ((u[:, : len(mean)] - mean) / model["scale"]).clamp(-4, 4)[None]
    for i in range(model["depth"]):
        w, b = model[f"p{2 * i}"], model[f"p{2 * i + 1}"]
        u = (u.tanh() if i else u) @ w.transpose(1, 2) + b[:, None]
    return u.mean(0)


def brake(d, p, home, src, settings, spec, log=False, trace=False):
    data = begin(d, p, home, src, spec.get("stage", "mid"), spec.get("cues"))

    def get(key, default=0.0):
        return d.tensor([c.get(key, default) for c in settings])

    # Estimate the swing phase once at the cue. The right rear hip is farther
    # flexed for a low, late trailing foot in the recorded middle-flight approaches.
    hip = d.q()[:, 2, 1]
    tread = spec.get("tread", 7)
    deficit = (0.15 * tread + 0.034 - d.feet()[:, 2, 2]).clamp(-0.12, 0.12)
    vel = d.d.root_lin_vel_w.torch
    rpy = d.rpy()
    error = d.xyz()[:, 0] - (tread * stride.DEPTH - 0.363)
    state_term = (
        get("hip_lag") * (hip - get("hinge", 0.285)).clamp(0, 0.20)
        + get("leg_lag") * deficit
        + get("vz_lag") * (vel[:, 2] - 0.55)
        + get("vx_lag") * (vel[:, 0] - 1.17)
        + get("pitch_lag") * (rpy[:, 1] + 0.38)
        + get("roll_lag") * (rpy[:, 0] + 0.1)
        + get("yaw_lag") * (rpy[:, 2] + 0.18)
    )
    # Count down to a suitable part of this step, allowing at most one extra
    # support transfer. The 90 ticks still run from the actual external command.
    offset = error - stride.DEPTH * (error > get("wrap", 1.0))
    weight = (1.0 - get("fade_phase") * offset.abs()).clamp(0.0, 1.0)
    lag = (get("lag", 5.0) + state_term * weight - offset * get("spatial")).clamp(0, 16)
    if "fixed" in settings[0]:
        lag = get("fixed")
    selectors = sorted(set(c["selector"] for c in settings if "selector" in c))
    for name in selectors:
        chosen = d.tensor([c.get("selector") == name for c in settings]).bool()
        model = load_delay(d, home, name)
        scores = predict_delay(model, d.tensor(data["cue"]), d.tensor(data["memory"]))
        scores -= get("price")[:, None] * torch.arange(17, device=d.dev)
        scores.masked_fill_(torch.arange(17, device=d.dev) > get("max_lag", 16)[:, None], -1e6)
        correction = get("trigger_bias") + get("trigger_v") * (vel[:, 0] - 1.15) + get("trigger_z") * (vel[:, 2] - 0.51)
        lag = torch.where(chosen, (scores.argmax(1).float() + correction).clamp(0.0, 16.0), lag)
        data["scores"] = scores
    refresh = any(c.get("refresh") for c in settings)
    if refresh:
        # Optional feedback ablation. A new observation may change the decision
        # only before the blend starts. Keep the original deadline and horizon.
        assert len(selectors) == 1 and all("selector" in c for c in settings)
        first_decision = lag.clone()
        check_every = get("refresh")
        choice = torch.arange(17, device=d.dev)[None]
        max_lag = get("max_lag", 16).clamp(0, 16)
        price = get("price")
        inertia = get("inertia")
        bias = get("trigger_bias")
        vx_weight, vz_weight = get("trigger_v"), get("trigger_z")
        data["initial_lag"] = first_decision
    if spec.get("quantize"):
        lag = lag.round()
    fade = get("fade", 6.0).clamp_min(0.1)
    tau = get("bias_v", 0.15)
    width = get("side_v")
    head = get("side_w")
    support = get("force", 1.0)
    limit = get("limit", 4.0)
    damp = get("damp", 0.0)
    gain = get("speed", 0.50)
    end = get("blend_stop", 1.0)
    stance = nominal(d, get)
    origin = d.xyz()
    first = d.zeros.long() - 1
    when = d.zeros.long() - 1
    quiet = d.zeros.clone()
    consecutive = d.zeros.clone()
    frames = []
    report = []
    valid = d.zeros.bool() | True
    max_extra = d.zeros.clone()
    high = d.zeros.clone()
    limit_end = get("until", 12)
    rise = get("settle")
    planned = p.nominal(["stance"] * d.n)
    if log:
        frames.append(test.view(d))
    ticks_to_go = int(spec.get("release_ticks", 90))
    assert ticks_to_go >= 90
    for k in range(ticks_to_go):
        if refresh and 0 < k < 16:
            # At k the robot has executed k actions. A decision for k is
            # still possible. Never change a brake already in progress.
            allow = (check_every > 0) & (lag >= k) & (k % check_every.clamp_min(1) == 0)
            state = d.state()
            fresh = predict_delay(model, state, d.env.action_manager.action)
            fresh -= price[:, None] * choice
            fresh -= inertia[:, None] * (choice + k - first_decision[:, None]).abs()
            fresh.masked_fill_(choice + k > max_lag[:, None], -1e6)
            correction = bias + vx_weight * (state[:, 7] - 1.15) + vz_weight * (state[:, 9] - 0.51)
            choice_now = (fresh.argmax(1).float() + correction).clamp_min(0) + k
            lag = torch.where(allow, choice_now.minimum(max_lag), lag)
        ramp = ((k - lag) / fade).clamp(0, 1)
        if k <= 27:
            policy = p.policy(gain * (1 - ramp * end))
        f = p.balance()
        lift = rise * stride.ease(d.zeros + (k - 24) / 22.0)
        aim = torch.lerp(stance, planned, lift[:, None, None])
        weight = torch.lerp(support, d.zeros + 1, lift)
        goal = aim + p.feed(aim, f) * weight[:, None, None] / 20
        goal[:, :, 1] -= (tau * d.d.root_lin_vel_b.torch[:, 0].clamp(-0.25, 1.2))[:, None]
        goal[:, :, 0] += ((1.0 - lift) * (width * d.d.root_lin_vel_b.torch[:, 1] + head * d.rpy()[:, 2]))[:, None]
        target = torch.lerp(policy, goal.flatten(1), ramp[:, None])
        q = d.q().flatten(1)
        dq = d.d.joint_vel.torch[:, d.joints]
        delta = target - q - damp[:, None] * dq
        bounded = q + delta.clamp(-limit[:, None], limit[:, None])
        target = torch.where((k < limit_end)[:, None], bounded, target)
        d.advance(target)
        if log and (k + 1) % 2 == 0:
            frames.append(test.view(d))
        first = torch.where((first < 0) & (d.hit | d.tilt), k + 1, first)
        when = torch.where((when < 0) & (d.max_speed > 28.01), k + 1, when)
        speed = d.d.root_lin_vel_w.torch.norm(dim=1)
        omega = d.d.root_ang_vel_w.torch.norm(dim=1)
        pos = d.xyz()
        support_ok, level, forces = d.support()
        split = (level.amin(1) > 0) & (level.amax(1) > level.amin(1))
        valid &= (~d.hit) & (~d.tilt) & (pos[:, 1].abs() < 0.715) & (d.feet()[:, :, 1].abs().amax(1) < 0.743)
        gate = valid & support_ok.all(1) & split & (speed < 0.12) & (omega < 0.55)
        consecutive = torch.where(gate, consecutive + 1, 0.0)
        quiet += gate
        dx = pos[:, 0] - origin[:, 0]
        max_extra = max_extra.maximum(dx)
        high = torch.where(valid, high.maximum(pos[:, 2] - origin[:, 2]), high)
        if trace:
            report.append(
                torch.cat(
                    [
                        pos,
                        d.rpy(),
                        d.d.root_lin_vel_w.torch,
                        d.d.root_ang_vel_w.torch,
                        d.feet().flatten(1),
                        forces[:, :, 2],
                        level,
                        speed[:, None],
                        omega[:, None],
                        d.max_speed[:, None],
                        d.max_tau[:, None],
                        d.hit[:, None],
                        d.tilt[:, None],
                        d.d.joint_vel.torch[:, d.joints],
                        consecutive[:, None],
                    ],
                    1,
                )
            )
    held = (consecutive >= 20) & (dx >= -0.05) & (dx <= 0.63)
    bounded = held & (d.max_tau <= 33.501) & (d.max_speed <= 28.01)
    canonical = (level == (level[:, 2:3] + d.tensor([1, 1, 0, 0]))).all(1)
    ready = bounded & canonical
    summary = torch.stack(
        [
            held,
            dx,
            quiet,
            consecutive,
            d.hit,
            d.tilt,
            d.max_tau,
            d.max_speed,
            d.clip / d.count,
            speed,
            omega,
            d.d.projected_gravity_b.torch[:, 0],
        ],
        1,
    )
    data.update(
        **test.describe(d),
        braking=summary,
        prev=target.clamp(d.limit[..., 0], d.limit[..., 1]),
        previous=torch.zeros_like(d.q()),
        lag=lag,
        held=held,
        bounded=bounded,
        canonical=canonical,
        ready=ready,
        sustained=ready & (consecutive >= ticks_to_go - 70),
        first_hit=first,
        first_fast=when,
        hit_link=d.collision,
        max_extra=max_extra,
        max_rise=high,
        overrun=d.max_overrun,
        body=d.hit,
        tilted=d.tilt,
    )
    bank = {k: test.as_array(v).copy() for k, v in data.items()}
    extra = dict(
        links=torch.stack(frames).cpu().numpy() if frames else None,
        trace=torch.stack(report).cpu().numpy() if report else None,
    )
    return bank, extra


def brake_batch(d, p, home, out, spec):
    choices = [test.read_choice(home, c) for c in spec["options"]]
    first = spec.get("first", 0)
    count = spec.get("count", 64)
    live = hasattr(d, "live_cues")
    if live:
        assert len(choices) == 1 and first == 0
        count = d.n
    elif count == "all":
        raw = np.load(home / "runs" / spec["cues"] / "cues.npz")
        count = int(raw[spec.get("stage", "mid") + "_valid"].sum()) - first
    n = count * len(choices)
    assert n <= d.n and (live or spec.get("cues") or first + count <= 111)
    total = np.arange(d.n) % n
    src = first + total // len(choices)
    index = total % len(choices)
    cfg = [choices[i] for i in index]
    film = spec.get("film", False)
    brake_film = film or spec.get("brake_film", False)
    bank, extra = brake(d, p, home, src, cfg, spec, log=brake_film, trace=spec.get("trace", False))
    keep = bank["at_cue"] if live else np.arange(d.n) < n
    result = {k: x[keep] for k, x in bank.items()}
    result["option"] = index[keep]
    np.savez_compressed(out / "states.npz", **result)
    if brake_film:
        np.savez_compressed(out / "brake.npz", frames=extra["links"][:, keep], names=d.rob.body_names)
    if extra["trace"] is not None:
        np.savez_compressed(out / "trace.npz", frames=extra["trace"][:, keep])
    if spec.get("methods"):
        methods = [test.read_choice(home, c) for c in spec["methods"]]
        assert len(methods) in (1, len(choices))
        (out / "methods.json").write_text(json.dumps(methods, indent=2))
        use = [methods[i % len(methods)] for i in index]
        # Failed/noncanonical brakes remain in the denominator. A dummy reference keeps
        # the failing GPU lanes finite while valid robots climb without a reset.
        stage = int(spec.get("tread", 7))
        run = dict(bank)
        usable = bank["held"] & bank["canonical"] & (bank["level"][:, 2] >= 3) & (bank["level"][:, 2] <= 11)
        run["level"] = np.where(usable[:, None], bank["level"], [stage + 1, stage + 1, stage, stage])
        finished, tape = test.rollout(d, p, run, use, spec, home, spec.get("steps", 610), log=film, continuous=True)
        finished.update(
            resumed=bank["ready"] & usable & finished["success"],
            mission=bank["ready"] & usable & finished["complete"],
            strict=bank["ready"] & usable & finished["rigorous"],
            usable=usable,
        )
        np.savez_compressed(out / "outcomes.npz", **{k: x[keep] for k, x in finished.items()})
        if film:
            np.savez_compressed(out / "motion.npz", frames=tape["film"][:, keep], names=d.rob.body_names)
        if tape["trace"] is not None:
            np.savez_compressed(out / "restart.npz", frames=tape["trace"][:, keep])
    else:
        finished = {}
    table = []
    for j, c in enumerate(choices):
        mask = (index == j) & keep
        record = dict(option=j, total=int(mask.sum()), speed=int((bank["first_fast"][mask] > 0).sum()))
        for s in ["held", "bounded", "ready", "body", "tilted"]:
            record[s] = int(bank[s][mask].sum())
        for s in ["resumed", "mission", "strict"]:
            if s in finished:
                record[s] = int(finished[s][mask].sum())
        table.append(record)
        print("stop", list(record.values()), flush=True)
    if live:
        return dict(table=table, options=choices, source="live", starts=d.n, n=int(keep.sum()), tick=spec["live_tick"])
    return dict(table=table, options=choices, source=spec.get("cues", test.SOURCE), first=first, n=count)


class Gentle(stride.Gait):
    """Vectorized knee correction from extension_study.Guarded for asynchronous stops."""

    def choose_knee(self, home, spec):
        path = home / "runs" / "flight-train12" / "jointCheck" / "settings.json"
        default = json.loads(path.read_text())["spec"]["extension"]
        methods = spec["knee_options"]
        assert self.n % (len(methods) * 2) == 0
        group = np.arange(self.n) // 2
        self.knee_choice = (group + group // len(methods)) % len(methods)
        self.protection = [dict(default, **override) for override in methods]
        self.gains = {}
        for key, fallback in dict(ceiling=0.0, front=1.0, rear=1.0, **default).items():
            self.gains[key] = self.tensor([c.get(key, fallback) for c in self.protection])[self.knee_choice, None]

    def protect(self, raw, step, active, order):
        p = self.gains
        knee = self.q()[:, :, 2]
        rate = self.d.joint_vel.torch[:, self.joints][:, 2::3]
        limit = self.limit[:, 2::3, 1]
        gap = limit - knee
        approach = (p["margin"] + p["lead"] * rate.clamp_min(0.0) - gap).clamp_min(0.0)
        q = raw.reshape(-1, 4, 3)
        target = q[:, :, 2].minimum(limit)
        bounded = target.minimum(limit - p["ceiling"]) - p["gain"] * approach
        near = ((0.72 - gap) / 0.15).clamp(0.0, 1.0)
        shaped = torch.lerp(bounded, bounded.maximum(knee - p["flex"]), near)
        scale = torch.where(self.front > 0, p["front"], p["rear"])
        window = ((step - 9) / 5).minimum((23 - step) / 4).clamp(0, 1)
        delta = scale * (shaped - target - p["close"] * window[:, None] * order)
        result = torch.stack((q[:, :, 0], q[:, :, 1] - p["hip"] * delta, target + delta), 2)
        return torch.where(active[:, None, None], result, q).reshape_as(raw)

    def command(self, level, time, period=36, flip=False):
        raw = super().command(level, time, period, flip)
        if not (0 <= level <= 12 and 0 < time <= period):
            return raw
        return self.protect(raw, self.zeros + time, self.zeros == 0, 1 - self.order if flip else self.order)


@torch.no_grad()
def run(task, vec, runner, actors, root, out, spec):
    home = out.parents[2]
    if spec["sudden"] == "cues":
        return collect(task, vec, actors, root, out, spec)
    if spec["sudden"] == "live":
        live = collect(task, vec, actors, root, out, spec)
    p = Stop(task, vec.unwrapped, actors)
    if "knee_options" in spec:
        assert spec["sudden"] == "course"
        d = Gentle(task, vec.unwrapped)
        d.choose_knee(home, spec)
    else:
        d = stride.Gait(task, vec.unwrapped)
    d.audit_motion = True
    d.fast = True
    if spec["sudden"] == "live":
        d.live_cues = live
        result = brake_batch(d, p, home, out, spec)
    elif spec["sudden"] == "brake":
        result = brake_batch(d, p, home, out, spec)
    elif spec["sudden"] == "brakefit":
        result = fit_brake(d, p, home, out, spec)
    elif spec["sudden"] == "timing":
        result = timing_experiment(d, p, home, out, spec)
    else:
        result = switchback_trial(d, home, out, spec)
    return dict(
        result,
        physics_dt=d.dt,
        control_dt=stride.DT,
        ppo_updates=0,
        sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    )


BRAKE_RANGES = dict(
    lag=(4.7, 0.88, 1.0, 7.0),
    fade=(6.0, 1.3, 3.0, 11.0),
    pitch=(0.36, 0.025, 0.27, 0.43),
    bias=(0.018, 0.014, -0.02, 0.055),
    height=(0.292, 0.009, 0.26, 0.312),
    span=(0.1575, 0.012, 0.124, 0.190),
    width=(0.169, 0.009, 0.145, 0.192),
    force=(1.0, 0.055, 0.84, 1.16),
    bias_v=(0.15, 0.052, 0.0, 0.33),
    side_v=(0.0, 0.06, -0.18, 0.18),
    side_w=(0.0, 0.08, -0.24, 0.24),
    limit=(1.10, 0.27, 0.50, 2.5),
    damp=(0.002, 0.004, -0.006, 0.019),
    speed=(0.50, 0.1, 0.25, 0.72),
    blend_stop=(1.0, 0.28, 0.0, 1.2),
)


def fit_brake(d, p, home, out, spec):
    ranges = {**spec.get("ranges", BRAKE_RANGES), **spec.get("extra", {})}
    keys = list(ranges)
    mean, sigma, lo, hi = np.array(list(ranges.values()), float).T
    base = test.read_choice(home, spec.get("base", {}))
    for k, v in base.items():
        if k in keys:
            mean[keys.index(k)] = v
    rng = np.random.default_rng(spec["seed"])
    n = spec.get("samples", 32)
    assert d.n % n == 0
    m = d.n // n
    spread = sigma.copy() * spec.get("scale", 1.0)
    log = []
    traces = []
    elite = None
    initial = spec.get("first", 0)
    restart = test.read_choice(home, spec["restart"]) if "restart" in spec else None
    records = spec.get("records", [spec.get("cues")])
    for epoch in range(spec["rounds"]):
        ids = rng.choice(spec.get("count", 64), m, replace=False) + initial
        pop = mean + spread * rng.normal(size=(n, len(keys)))
        pop[0] = mean
        if epoch:
            pop[1:4] = elite[:3]
        pop = np.clip(pop, lo, hi)
        candidates = [dict(base, **dict(zip(keys, row.tolist(), strict=True))) for row in pop]
        configs = [item for item in candidates for _ in ids]
        path = records[epoch % len(records)]
        z, _ = brake(d, p, home, np.tile(ids, n), configs, dict(spec, cues=path))
        h = z["braking"]
        time = np.where(z["first_hit"] < 0, 90, z["first_hit"])
        edge = z["feet"][:, :, 0] - (z["level"] - 1) * stride.DEPTH
        center = z["state"][:, 0] - stride.DEPTH * z["level"][:, 2]
        shift = (z["feet"][:, :, 1] - np.array([-0.17, 0.17, -0.17, 0.17])).mean(1)
        # Approach the successful measured stance range and retain contact margin.
        quality = (
            0.7 * np.abs(center - 0.025) / 0.08
            + np.mean(np.abs(edge - 0.15), 1) / 0.09
            + 0.50 * np.abs(shift) / 0.06
            + 1.2 * np.abs(z["rpy"][:, 2])
            + 0.8 * np.abs(z["rpy"][:, 1] + 0.31)
        ).clip(0, 3.0)
        score = (
            time / 90
            + 0.45 * (h[:, 3] / 45).clip(0, 1)
            + 1.0 * z["held"]
            + 3.5 * z["ready"]
            + 0.55 * (h[:, 7] <= 28.01)
            + 0.28 * z["canonical"]
            + 0.12 * (z["level"] > 0).sum(1)
            - 0.2 * (h[:, 7] - 26).clip(0, 2.1)
            + spec.get("stance", 0.38) * z["held"] * (3.0 - quality)
        )
        objectives = {}
        if restart:
            # Optimize a shared brake for its *next* step, retaining every bad stop.
            # This lookahead exists only during fitting, never at a live cue.
            usable = z["ready"] & (z["level"][:, 2] >= 3) & (z["level"][:, 2] <= 11)
            batch = dict(z, level=np.where(usable[:, None], z["level"], [8, 8, 7, 7]))
            horizon = next(t for end, t in spec["stages"] if epoch < end)
            future, _ = test.rollout(d, p, batch, [restart] * d.n, spec, home, horizon, continuous=True)
            win = usable & future["success"]
            alive = win & (future["first_all"] < 0)
            score = 0.50 * score + 3.8 * win + 2.4 * alive + 0.85 * usable * future["safe_peak"].clip(0, 1.1)
            score -= 0.5 * z["ready"] * (z["max_extra"] - 0.45).clip(0, 0.25)
            objectives = dict(
                restarts=int(win.sum()),
                survivors=int(alive.sum()),
                horizon=horizon,
                mean_pass=int(win[:m].sum()),
                mean_alive=int(alive[:m].sum()),
            )
        fitness = score.reshape(n, m).mean(1)
        best = np.argsort(-fitness)
        elite = pop[best[: spec.get("elite", max(5, n // 6))]]
        mean = 0.2 * mean + 0.8 * elite.mean(0)
        spread = (0.35 * spread + 0.65 * elite.std(0)).clip(sigma * spec.get("floor", 0.11), sigma * 1.15)
        passed = z["ready"].reshape(n, m).sum(1)
        item = dict(
            **objectives,
            round=epoch + 1,
            source=path or test.SOURCE,
            held=int(z["held"].sum()),
            passed=int(passed.sum()),
            avg=int(passed[0]),
            top=int(passed[best[0]]),
            highest=int(passed.max()),
            limit=int((h[:, 7] > 28.01).sum()),
            best=candidates[best[0]],
            mean=dict(base, **dict(zip(keys, mean.tolist(), strict=True))),
            ids=ids.tolist(),
        )
        log.append(item)
        traces.append(dict(params=pop, score=score, held=z["held"], passed=z["ready"], report=h))
        print(
            "brake fit",
            epoch + 1,
            "held/qualified/fast",
            item["held"],
            item["passed"],
            item["limit"],
            "mean/top",
            item["avg"],
            item["top"],
            "of",
            m,
            objectives,
            flush=True,
        )
        (out / "progress.json").write_text(json.dumps(log, indent=2, allow_nan=False))
    np.savez_compressed(out / "fit.npz", **{k: np.array([row[k] for row in traces]) for k in traces[0]})
    return dict(
        n=spec["rounds"] * d.n,
        ranges=keys,
        source=records if records[0] else test.SOURCE,
        simulated_lane_steps=sum((90 + row.get("horizon", 0)) * d.n for row in log),
        final=log[-1],
    )


@torch.no_grad()
def collect(task, vec, actors, root, out, spec):
    """Archive actual moving poses before the braking intervention. Never condition on a future landing."""
    from course import CourseMotion
    import pilot
    import relay
    from gait_reference import Diagonal

    class StopNow(Exception):
        """Break out of the rollout immediately before issuing its next action."""

    class Record(CourseMotion):
        def reset(self):
            super().reset()
            self.samples = {}
            self.tick = 0

        def measure(self, action, live):
            super().measure(action, live)
            r = self.env.scene["robot"].data
            st = torch.cat(
                [
                    r.root_link_pos_w.torch - self.env.scene.env_origins,
                    r.root_link_quat_w.torch,
                    r.root_com_vel_w.torch,
                    r.joint_pos.torch,
                    r.joint_vel.torch,
                    self.env.action_manager.action,
                ],
                1,
            )
            active = live & (self.cmd.phase >= 2)
            if self.tick == spec.get("live_tick", -1):
                # No future condition. Check that the robot is on flight I.
                selected = active & (st[:, 0] >= 0) & (st[:, 0] < stride.EDGE)
                self.live_cues = dict(
                    cue=test.as_array(st[:, :37]).copy(),
                    memory=test.as_array(st[:, 37:]).copy(),
                    at_cue=test.as_array(selected).copy(),
                    seed=seeds,
                    index=np.arange(len(seeds)),
                    row=(direction < 0).astype(int),
                    col=column,
                )
                np.savez_compressed(out / "approach.npz", **self.live_cues, perturb=test.as_array(env.trial_offsets))
                assert selected.any()
                print("continuous handoff", self.tick, int(selected.sum()), flush=True)
                raise StopNow
            for name, x in thresholds.items():
                if name not in self.samples:
                    self.samples[name] = [
                        torch.zeros_like(st),
                        torch.zeros_like(live),
                        torch.zeros_like(live, dtype=torch.long),
                    ]
                saved, seen, k = self.samples[name]
                hit = active & ~seen & (st[:, 0] >= x)
                saved[:] = torch.where(hit[:, None], st, saved)
                k[:] = torch.where(hit, self.tick, k)
                seen |= hit
            # Optional acquisition-only run. Stop collecting after the last
            # source either reaches the requested markers or ends its episode.
            # No uninterrupted landing rate can be inferred in that case.
            if spec.get("markers_only", False):
                live &= ~torch.stack([values[1] for values in self.samples.values()]).all(0)
            if self.tick % 250 == 0:
                print("collect", self.tick, "live", int(live.sum()), flush=True)
            self.tick += 1

    env = vec.unwrapped
    motion = env.prep_motion = Record(task, env, pilot.LIMIT)
    # The training runner's middle actor is an empty template in a course job.
    # Match course_study.py by loading the archived walking weights explicitly.
    walk = relay.load_actor(task, actors[1], root / "walk.pt", env.device)
    plan = json.loads((root / "plan.json").read_text())
    motion.reference = Diagonal(motion, plan["settings"], walk)
    seeds = spec["seed"] + np.arange(env.num_envs)
    rng = np.random.default_rng(spec["seed"] + 1)
    jitter = rng.uniform(-1, 1, env.num_envs)
    criteria = {k: x + jitter * r for k, (x, r) in spec.get("markers", {}).items()}
    thresholds = {k: torch.as_tensor(v, device=env.device, dtype=torch.float32) for k, v in criteria.items()}
    direction = 1 - 2 * (np.arange(env.num_envs) % 2)
    column = np.arange(env.num_envs) // 2 % 8

    def setup(env, row):
        terrain = env.scene.terrain
        for field, vals in (("terrain_levels", direction < 0), ("terrain_types", column)):
            value = getattr(terrain, field)
            value[:] = value.new_tensor(vals)
        terrain.env_origins[:] = terrain.terrain_origins[terrain.terrain_levels, terrain.terrain_types]

    original = relay.terrain
    before = env.cfg.mission_testing
    try:
        relay.terrain = setup
        rows = relay.evaluate(task, vec, (actors[0], walk, actors[2]), seeds.tolist(), 1)
    except StopNow:
        assert spec["sudden"] == "live"
        return motion.live_cues
    finally:
        env._gait_audit = None
        relay.terrain = original
        env.cfg.mission_testing = before
        del env.prep_motion
    keep = dict(seeds=seeds, direction=direction, column=column, initial=env.trial_offsets.cpu().numpy())
    count = {}
    for name, (st, seen, tick) in motion.samples.items():
        assert torch.isfinite(st).all()
        keep[name] = test.as_array(st)
        keep[name + "_valid"] = test.as_array(seen)
        keep[name + "_tick"] = test.as_array(tick)
        keep[name + "_threshold"] = criteria[name]
        count[name] = int(seen.sum())
    np.savez_compressed(out / "cues.npz", **keep)
    print("actual cues", count, flush=True)
    return dict(
        counts=count,
        starts=len(seeds),
        seed=spec["seed"],
        markers=spec["markers"],
        reached_landing_uninterrupted=(
            None if spec.get("markers_only", False) else sum(bool(x["success"]) for x in rows)
        ),
        physics_dt=env.physics_dt,
        control_dt=env.step_dt,
        ppo_updates=0,
        deployment_ready=False,
    )


class Timetable(test.Reference):
    """Batch independent cue times without peeking at them before they arrive."""

    def __init__(self, course, stop, phase, response, second):
        d = course.d
        self.d = d
        self.fast = True
        self.order = d.order[None].expand(d.n, -1)
        self.sign = d.zeros + 1.0
        self.last = 14 if second else 15
        if course.spec.get("short_probe"):
            # Development only. Keep at least 160 post-release samples.
            # A probe ends on an intermediate tread, never on the landing.
            assert not course.spec.get("both", True) and (stop == 4).all()
            self.last = 7
        if course.spec.get("fourth_probe"):
            # Leave several more placements after the fourth step to check
            # the recovery. This short diagnostic never credits a landing.
            assert not course.spec.get("both", True) and (stop == 4).all()
            self.last = 10
        self.frontier = [np.zeros(d.n, dtype=int)]
        pairs = []
        units = []
        params = []
        conf = course.spec
        self.reverse = phase <= conf.get("back_before", 0)
        self.can_retreat = bool(self.reverse.any())
        if self.can_retreat:
            # Which way to finish is decided at the cue. Neither the
            # approaching trajectory nor the target before the cue may change.
            assert np.array_equal(course.params["restart"], course.params["stair"])
        self.request = stop
        self.ticks_to_go = int(conf.get("release_ticks", 90))
        assert self.ticks_to_go >= 90
        rest_level = stop - self.reverse.astype(int)
        self.setback = "setback_cases" in conf
        self.recenter = np.zeros(d.n, dtype=int)
        if self.setback:
            active_bias = (
                ~self.reverse & (phase >= conf.get("setback_start", 1)) & (phase <= conf.get("setback_end", 37))
            )
            if course.setback.shape[1] == 6:
                # This extra interpolation runs AFTER release and counts against
                # the 115 tick deadline. The pause before release never changes.
                self.recenter[active_bias] = course.setback[active_bias, 5]
                assert np.all((self.recenter >= 0) & (self.recenter <= 40))
        for level in range(3, self.last):
            kind = course.name(level, second)
            p = course.params[kind].copy()
            settings = course.config[kind]
            period = settings["period"]
            pause = np.full(d.n, settings["pause"], dtype=int)
            if level < 13:
                # For every sample the action up to and including the cue is
                # exactly its ordinary climbing action. No early slowdown.
                on_step = (level + 1 == stop) & ~self.reverse
                pause[on_step] = phase[on_step] + self.ticks_to_go + self.recenter[on_step] - period
                resting = level - rest_level
                change = (response != "ordinary") & (response != "reference")
                alter = (response != "ordinary") & (response != "clock")
                p[(resting == 0) & alter] = course.params["restart"][(resting == 0) & alter]
                p[(resting == 1) & alter] = course.params["push_off"][(resting == 1) & alter]
                for j in (0, 1):
                    mask = (resting == j) & change
                    pause[mask] = course.waits[mask, j]
                if course.after_go is not None:
                    # The intervention can only start after the timed launch.
                    # Do not change the motion leading into the stop, the
                    # two strides judged at release, or the crest and top.
                    for group, option in enumerate(course.after_go):
                        chosen = course.after_index == group
                        if "third_wait" in option:
                            pause[chosen & (resting == 2)] = option["third_wait"]
                        if "extra_push" in option:
                            selected = chosen & (resting >= 2) & (resting < 2 + option["extra_push"])
                            p[selected] = course.params["push_off"][selected]
                        if "retract" in option:
                            # Count from the first stride after release. Reuse
                            # the local height prediction in stride.control.
                            first, last, gain = option["retract"]
                            selected = chosen & (resting >= first - 1) & (resting < last)
                            p[selected, list(stride.PRIOR).index("guard_retract")] = gain
                        for field, value in option.get("fourth", {}).items():
                            p[chosen & (resting == 3), list(stride.PRIOR).index(field)] = value
                again = (level + 1 == stop) & self.reverse
                pause[again] += phase[again] + self.ticks_to_go
            if level + 1 == self.last or level == 13:
                pause = np.maximum(pause, conf.get("top_pause", 45) if second else 45)
            assert (pause >= 0).all()
            d.setup(p)
            params.append(d.vector)
            pairs.append([*d.rest(level), *d.rest(level + 1)])
            units.append(d.zeros + period)
            self.frontier.append(self.frontier[-1] + period + pause)
        self.frontier = np.array(self.frontier)
        self.edges = d.tensor(self.frontier)
        self.local = torch.stack(params)
        self.fields = [torch.stack(z) for z in zip(*pairs)]
        self.periods = torch.stack(units)
        self.cue = self.frontier[stop - 4, np.arange(d.n)] + phase
        self.release = self.cue + self.ticks_to_go
        assert ((self.frontier[stop - 3, np.arange(d.n)] == self.release + self.recenter) | self.reverse).all()
        self.stop = rest_level
        self.phase = phase
        self.response = response
        self.shorten = "shorten_cases" in conf
        if self.shorten:
            # The leading diagonal is already close to touchdown. Change
            # the body goal and the remaining diagonal's horizontal targets.
            lower, upper = conf["shorten_window"]
            assert 10 <= lower <= upper <= 25
            command = ~self.reverse & (phase >= lower) & (phase <= upper)
            values = d.tensor(course.shorten_options) * d.tensor(command)[:, None]
            body, front_shift, rear_shift, pitch, rise = values.unbind(1)
            self.body_delta = torch.stack((-body, d.zeros, rise), 1)
            delta = torch.where(d.front > 0, front_shift[:, None], rear_shift[:, None])
            self.foot_delta = torch.zeros((d.n, 4, 3), device=d.dev)
            self.foot_delta[:, :, 0] = -self.order * delta
            self.angle_delta = torch.stack((d.zeros, pitch, d.zeros), 1)
            self.adjust_step = d.tensor(stop - 4).long()
            self.change_at = d.tensor(self.cue)
            self.blend_ticks = conf.get("shorten_blend", 6)
            assert 1 <= self.blend_ticks <= 20
        self.lift = None
        if course.after_go and any("pulse" in o for o in course.after_go):
            # The leading front leg is FR in the saved stair reference.
            # A brief target offset acts on this leg only, leaving the final
            # tread transfer, support phases and simulator state untouched.
            pulses = np.array([o.get("pulse", [0.0, 0.0, 7, 5]) for o in course.after_go])
            self.lift = d.tensor(pulses[course.after_index])
            self.fourth = d.tensor(rest_level).long()
        if self.setback:
            # A request for less travel can arrive while both diagonals are
            # moving. Change the hip references only after the actual cue.
            cases = d.tensor(course.setback)
            self.first_bias = d.tensor(self.cue) + (cases[:, 0] - d.tensor(phase)).clamp_min(0)
            self.rise_time = cases[:, 1].clamp_min(1)
            self.last_bias = d.tensor(self.release)
            self.fade_time = cases[:, 2].clamp_min(1)
            self.bias = torch.lerp(cases[:, 4:5], cases[:, 3:4], 0.5 * (1 + d.front))
            self.bias *= d.tensor(active_bias)[:, None]
        if self.can_retreat:
            self.drop = d.tensor(self.reverse).bool()
            self.step = d.tensor(stop - 4)
            self.trigger = d.tensor(self.cue)
            self.point = d.tensor(phase)
            self.rate = d.tensor(course.reversal[:, 0])
            self.kick = d.tensor(course.reversal[:, 1])
            self.rest = d.tensor(course.reversal[:, 2])
            self.damping = d.tensor(course.reversal[:, 3])
            if conf.get("keep_first_four"):
                # Preserve the original one-tick return through tick 4.
                # Apply the new feedback only when the foot is higher.
                affected = self.point > 4
                self.rate = torch.where(affected, self.rate, 4.0)
                self.kick *= affected
                self.rest *= affected
                self.damping *= affected
                assert conf.get("withdraw_after", 4) == 4
            self.cubic = conf.get("smooth_return", False)
            self.withdraw = course.reversal.shape[1] > 4
            if self.withdraw:
                # The first diagonal is still in the air. Flex each knee
                # briefly as the hip draws that foot away from the riser.
                assert course.reversal.shape[1] in (9, 11)
                front = 0.5 * (1 + d.front)
                change = d.tensor(course.reversal[:, 4:])
                self.draw = torch.lerp(change[:, 2:3], change[:, :1], front)
                self.bend = torch.lerp(change[:, 3:4], change[:, 1:2], front)
                self.duration = change[:, 4].clamp_min(1.0)
                self.spread = None
                if course.reversal.shape[1] == 11:
                    # Only the first diagonal is moving. Correct its inward
                    # drift as it comes back down to the previous tread.
                    assert (np.abs(course.reversal[:, 9]) <= 0.35).all()
                    assert ((course.reversal[:, 10] >= 1) & (course.reversal[:, 10] <= 15)).all()
                    self.spread = change[:, 5:6] * d.side
                    self.spread_ticks = change[:, 6]
                self.amplitude = ((self.point - conf.get("withdraw_after", 4)) / conf.get("withdraw_ramp", 1)).clamp(
                    0, 1
                )

    def stop_progress(self, tick, ix, period, phase):
        """Return the reference to the preceding support only for very early cues.

        No simulator state is written. The stop interval still starts at the cue.
        """
        delta = tick - self.trigger
        reschedule = self.drop & (ix == self.step) & (delta > 0.0)
        u = (1.0 - self.rate * delta / self.point).clamp(0.0, 1.0)
        if self.cubic:
            u = stride.ease(u)
        rewind = self.point * u
        held = torch.where(u <= 0.0, -3.0, rewind)
        altered = torch.where(delta > self.ticks_to_go, delta - self.ticks_to_go, held)
        return torch.where(reschedule, altered / period, phase)

    def brake_bias(self, tick, target):
        """Damp forward speed only when putting a newly lifted foot back."""
        delta = tick - self.trigger
        active = self.drop & (delta > 0) & (delta <= self.ticks_to_go)
        speed = self.d.d.root_lin_vel_w.torch[:, 0] * self.d.axes[0]
        pitch = (self.kick * speed + self.rest) * (1.0 - delta / 20.0).clamp(0.0, 1.0)
        q = target.reshape(-1, 4, 3)
        vel = self.d.d.joint_vel.torch[:, self.d.joints].reshape(-1, 4, 3)
        out = q - vel * (self.damping * (1.0 - delta / 12.0).clamp(0.0, 1.0))[:, None, None]
        out[:, :, 1] -= pitch[:, None]
        if self.withdraw:
            width = (self.duration - delta + 1).clamp(0, 1)
            weight = (width * self.amplitude)[:, None] * (1 - self.order)
            out[:, :, 1] += weight * self.draw
            out[:, :, 2] -= weight * self.bend
            if self.spread is not None:
                winding = (self.spread_ticks - delta + 1).clamp(0, 1)
                out[:, :, 0] += (winding * self.amplitude)[:, None] * (1 - self.order) * self.spread
        return torch.where(active[:, None], out.flatten(1), target)

    def shorten_targets(self, tick, ix, points):
        """Alter only the end of the current placement and the start of the next."""
        a, start, initial, b, stop, final = points
        weight = stride.ease((tick - self.change_at) / self.blend_ticks)
        arriving = (weight * (ix == self.adjust_step))[:, None]
        leaving = (weight * (ix == self.adjust_step + 1))[:, None]
        return (
            a + self.foot_delta * leaving[:, None],
            start + self.body_delta * leaving,
            initial + self.angle_delta * leaving,
            b + self.foot_delta * arriving[:, None],
            stop + self.body_delta * arriving,
            final + self.angle_delta * arriving,
        )

    def lift_front(self, ix, phase, target):
        hip, knee, center, radius = self.lift.unbind(1)
        t = phase * self.periods[ix, self.d.ids]
        window = stride.ease(1.0 - (t - center).abs() / radius)
        weight = ((ix == self.fourth) & (ix < 10)) * window
        result = target.clone()
        result[:, 1] += weight * hip
        result[:, 2] += weight * knee
        return result

    def stay_back(self, tick, target):
        """Let the body settle slightly farther down the flight, keeping the same foot schedule."""
        weight = stride.ease((tick - self.first_bias) / self.rise_time)
        weight *= 1.0 - stride.ease((tick - self.last_bias) / self.fade_time)
        q = target.reshape(-1, 4, 3).clone()
        q[:, :, 1] -= weight[:, None] * self.bias
        return q.flatten(1)


def covered(samples, expected):
    support = (samples[..., 28:32] > 0) & (samples[..., 32:36] == expected)
    return (support[:-2] & support[1:-1] & support[2:]).any(0)


class InterruptedCourse(switchback.Course):
    def observe(self, label, level, turning=False):
        super().observe(label, level, turning)
        if self.clip_ids is not None and self.time % 2 == 1:
            self.frames.append(test.view(self.d)[self.clip_ids].cpu())

    def approach_part(self, first, second):
        d = self.d
        self.ref = None
        self.spec.update(stops=[], finish_hold=False)
        start = len(self.segment)
        self.climb(first, 3, second)
        self.ref = None
        tick = self.segment[start - 1]["tick"]
        visit = []
        for stage in self.segment[start:]:
            expected = (stage["level"] + np.array([1, 1, 0, 0])).clip(0, 14)
            end = stage["tick"]
            samples = torch.stack(self.history[tick:end]).cpu().numpy()
            visit.append(covered(samples, expected))
            tick = end
        footprints = np.stack(visit)
        self.good &= d.tensor(footprints.all((0, 2))).bool()
        self.extra["approach" + str(int(second))] = footprints
        print("approach", second, "valid", int(self.good.sum()), flush=True)

    def interrupted(self, second, stop, phase, response):
        d = self.d
        start = self.time
        plan = Timetable(self, stop, phase, response, second)
        stop = plan.stop
        d.graphs.clear()
        elapsed = int(plan.frontier[-1].max())
        cue = d.tensor(plan.cue)
        freeze = d.tensor(response == "freeze").bool()
        self.ref = None
        self.gate.zero_()
        frozen = d.q().flatten(1)
        go_state = d.state()
        go_force = d.zeros[:, None].expand(-1, 4).clone()
        go_foot = d.feet().clone()
        for k in range(1, elapsed + 1):
            target, ix, frac = plan.command(k)
            if plan.lift is not None:
                target = plan.lift_front(ix, frac, target)
            if isinstance(d, Gentle):
                active = (ix < 10) & (frac > 0) & (frac <= 1)
                target = d.protect(target, frac * plan.periods[ix, d.ids], active, d.order)
            if plan.can_retreat:
                target = plan.brake_bias(k, target)
            if plan.setback:
                target = plan.stay_back(k, target)
            holding = (k > cue) & (k <= cue + plan.ticks_to_go) & freeze
            d.advance(torch.where(holding[:, None], frozen, target))
            frozen = torch.where((k == cue)[:, None], d.q().flatten(1), frozen)
            last = (k == cue + plan.ticks_to_go)[:, None]
            go_state = torch.where(last, d.state(), go_state)
            go_foot = torch.where(last[:, :, None], d.feet(), go_foot)
            go_force = torch.where(last, d.sensor.data.net_forces_w.torch[:, d.contacts, 2], go_force)
            self.observe("interrupt", None)
        hist = torch.stack(self.history[start:]).cpu().numpy()
        assert np.isfinite(hist).all()
        ids = np.arange(d.n)
        perf = hist[plan.cue - 1, ids]
        pose = hist[plan.release - 1, ids]
        sign = -1 if second else 1
        delay = plan.release
        before = hist[plan.cue[None, :] - 1 + np.arange(1, plan.ticks_to_go + 1)[:, None], ids]
        after = hist[delay[None, :] + np.arange(115)[:, None], ids]
        dx = sign * (pose[:, 0] - perf[:, 0])
        bound = (dx >= -0.05) & (dx <= 0.63)
        # The same motor and contact failures are cumulative over the entire course.
        live = perf[:, 37] > 0
        speed = np.linalg.norm(before[:, :, 6:9], axis=2)
        spin = np.linalg.norm(before[:, :, 9:12], axis=2)
        valid = (before[:, :, 28:32] > 0).all(2)
        split = (before[:, :, 32:36].max(2) > before[:, :, 32:36].min(2)) & (before[:, :, 32:36].min(2) > 0)
        safe = (before[:, :, 37] > 0) & (speed < 0.12) & (spin < 0.55) & valid & split
        expected = stop[:, None] + np.array([1, 1, 0, 0])
        aligned = (before[:, :, 32:36] == expected).all(2)
        quiet = (safe & aligned)[::-1].cumprod(0).sum(0)
        hold = bound & live & safe[-20:].all(0)
        assigned = hold & (quiet >= 20)
        travel = (after[:, :, 0] - pose[:, 0]) * sign
        higher = np.maximum.accumulate(after[:, :, 32:36], axis=0)
        moved = (travel >= 0.63) & (higher >= pose[None, :, 32:36] + 1).all(2) & (after[:, :, 37] > 0)
        sustained = np.lib.stride_tricks.sliding_window_view(moved, 10, axis=0).all(-1)
        release_ok = sustained.any(0) & (after[-1, :, 37] > 0) & assigned
        when = np.where(release_ok, sustained.argmax(0) + 10, -1)
        extended = hist[delay[None, :] + np.arange(160)[:, None], ids]
        farther = (extended[:, :, 0] - pose[None, :, 0]) * sign
        gain = np.maximum.accumulate(extended[:, :, 32:36], axis=0) >= pose[None, :, 32:36] + 1
        late = (farther >= 0.63) & gain.all(2) & (extended[:, :, 37] > 0)
        reached = np.lib.stride_tricks.sliding_window_view(late, 10, axis=0).all(-1)
        deadline = np.where(reached.any(0) & assigned, reached.argmax(0) + 10, -1)
        # Independent link-origin cross-check. It does not replace the
        # contact, friction, velocity or stair-level tests.
        xyz = before[-20:, :, 12:24].reshape(20, d.n, 4, 3)
        depth = xyz[:, :, :, 0] - (expected[None, :, :] - 1) * 0.315
        height = xyz[:, :, :, 2] - expected[None, :, :] * 0.15
        on_tread = ((depth > 0.035) & (depth < 0.280) & (height > 0.025) & (height < 0.045)).all((0, 2))
        support = []
        ended = np.ones(d.n, dtype=bool)
        for k in range(len(plan.frontier) - 1):
            first = plan.frontier[k]
            last = plan.frontier[k + 1]
            samples = hist[
                (first[None, :] + np.arange(int((last - first).max()))[:, None]).clip(max=len(hist) - 1), ids
            ]
            mask = np.arange(len(samples))[:, None] < (last - first)[None, :]
            repeated = (plan.request - 4 == k) & plan.reverse
            mask &= (~repeated[None, :]) | (first[None, :] + np.arange(len(samples))[:, None] >= plan.release[None, :])
            levels = (k + 4 + np.array([1, 1, 0, 0])).clip(0, 14)
            samples[..., 28:32] *= mask[:, :, None]
            support.append(covered(samples, levels))
            if k + 4 >= 14:
                block = hist[last[None, :] - np.arange(1, 21)[:, None], ids]
                precise = (block[:, :, 28:32] > 0).all(2) & (block[:, :, 32:36] == levels).all(2)
                precise &= (np.linalg.norm(block[:, :, 6:9], axis=2) < 0.12) & (
                    np.linalg.norm(block[:, :, 9:12], axis=2) < 0.55
                )
                ended &= precise.all(0)
        coverage = np.stack(support)
        arrival = assigned & coverage.all((0, 2)) & ended & (hist[-1, :, 37] > 0)
        complete = release_ok & arrival
        before_gate = self.good.clone()
        eventually = arrival & (hist[-1, :, 38] >= 20)
        # The first broken check might be a speed or boundary violation.
        # Record contact separately, before any later fall can obscure it.
        touch = hist[:, :, 42] >= 0
        touch_tick = np.where(touch.any(0), start + touch.argmax(0) + 1, -1)
        touch_tick[touch[0]] = -1  # The flag can have been set during the approach.
        self.good &= d.tensor(complete).bool()
        self.live &= d.tensor(assigned).bool()
        self.check(("II" if second else "I") + f".{plan.last}", plan.last, hold=20)
        d.graphs.clear()
        self.ref = None
        success = test.as_array(self.good)
        book = dict(
            stop=stop,
            reversing=plan.reverse,
            phase=phase,
            eligible=live,
            cue_tick=plan.cue + start,
            release_tick=plan.release + start,
            after_go_ticks=plan.recenter,
            speed=np.linalg.norm(perf[:, 6:9], axis=1),
            air=(perf[:, 28:32] == 0).sum(1),
            travel=dx,
            max_travel=(sign * (before[:, :, 0] - perf[:, 0])).max(0),
            quiet=quiet,
            hold=hold,
            assigned=assigned,
            sustained=assigned & (quiet >= plan.ticks_to_go - 70),
            resumed=release_ok,
            when=when,
            peak=travel.max(0),
            arrived=arrival,
            finish=success,
            footprints=coverage,
            end_hold=ended,
            first_bad=self.first_bad.cpu().numpy(),
            contact_tick=touch_tick,
            contact_link=hist[-1, :, 42].astype(int),
            safe=test.as_array(before_gate),
            later_tick=deadline,
            foot_center=on_tread,
            eventual=eventually,
            hold_state=test.as_array(go_state),
            force=test.as_array(go_force),
            feet=test.as_array(go_foot),
            cue_frame=perf,
            release_frame=pose,
        )
        prefix = "second_" if second else "first_"
        self.extra.update({prefix + k: v for k, v in book.items()})
        print(
            prefix,
            "present,hold,assigned,restart,complete",
            *(int(x.sum()) for x in (live, hold, assigned, release_ok, success)),
            flush=True,
        )
        return book

    def apply(self):
        d, s = self.d, self.spec
        self.extra = {}
        if isinstance(d, Gentle):
            self.extra.update(knee_choice=d.knee_choice)
            (self.out / "corrections.json").write_text(json.dumps(d.protection, indent=2))
        self.frames = []
        self.clip_ids = d.tensor(s["clips"]).long() if s.get("clips") else None
        if "stair_guard" in s:
            # Same scalar correction on ordinary climbing steps of both
            # flights, including the approach. Keep the explicit restart,
            # push-off, entry and final transfers at their archived values.
            value = float(s["stair_guard"])
            assert "sweep" not in s and stride.PRIOR["guard"][2] <= value <= stride.PRIOR["guard"][3]
            self.config["stair"]["params"]["guard"] = value
            self.params["stair"][:, list(stride.PRIOR).index("guard")] = value
        if "top_placement" in s:
            assert "sweep" not in s
            for key, value in zip(("top_span", "top_center"), s["top_placement"], strict=True):
                self.config["top"]["params"][key] = value
                self.params["top"][:, list(stride.PRIOR).index(key)] = value
        first = s.get("first", -9)
        d.audit_motion = True
        d.fast = True
        cfg = self.use(self.name(first, False))
        perturb = switchback.noise(self.rng, d.n, s.get("noise", 1.0))
        d.initialize(first, d.tensor(perturb))
        for k in range(45):
            d.advance(d.command(first, k - 46, cfg["period"]))
            self.observe("start", first)
        self.check("start", first, 20)
        options = s.get("response", ["finish"])
        assert all(k in ("freeze", "finish", "ordinary", "clock", "reference") for k in options)
        order = self.rng.permutation(d.n)
        reverse_cases = np.array(s.get("reverse_cases", [[s.get("return_rate", 1.0), 0.0, 0.0, 0.0]]))
        self.reversal = reverse_cases[order % len(reverse_cases)]
        self.extra.update(reverse_ix=order % len(reverse_cases))
        variants = len(reverse_cases)
        if "setback_cases" in s:
            options_back = np.asarray(s["setback_cases"])
            assert options_back.shape[1] in (5, 6) and len(reverse_cases) == 1
            variants = len(options_back)
            self.setback = options_back[order % variants]
            self.extra.update(setback_ix=order % variants)
        if "shorten_cases" in s:
            options_short = np.asarray(s["shorten_cases"], float)
            assert options_short.ndim == 2 and options_short.shape[1] == 5 and "setback_cases" not in s
            assert np.all(np.abs(options_short) <= [0.08, 0.045, 0.045, 0.09, 0.045])
            assert len(reverse_cases) == 1
            variants = len(options_short)
            assert d.n % variants == 0
            self.shorten_options = options_short[order % variants]
            self.extra.update(shorten_ix=order % variants)
        group = order % len(options)
        response = np.array(options)[group]
        waits = np.array(s.get("waits", [[s.get("first_pause", 18), s.get("second_pause", 6)]]), dtype=int)
        assert waits.ndim == 2 and waits.shape[1] == 2 and np.all((waits >= 0) & (waits <= 28))
        self.waits = waits[order % len(waits)]
        self.extra.update(waits=self.waits, wait_ix=order % len(waits))
        self.after_go = s.get("after_go")
        if self.after_go is not None:
            assert self.after_go and d.n % len(self.after_go) == 0
            assert len(options) == len(waits) == variants == 1
            for option in self.after_go:
                assert set(option) <= {"third_wait", "fourth", "pulse", "extra_push", "retract"}
                if "extra_push" in option:
                    assert option["extra_push"] in (1, 2, 3)
                if "retract" in option:
                    first_step, last_step, gain = option["retract"]
                    assert isinstance(first_step, int) and isinstance(last_step, int)
                    assert 3 <= first_step <= last_step <= 9
                    assert stride.PRIOR["guard_retract"][2] <= gain <= stride.PRIOR["guard_retract"][3]
                    assert "guard_retract" not in option.get("fourth", {})
                nt = option.get("third_wait", 28)
                assert isinstance(nt, int) and 5 <= nt <= 50
                if "pulse" in option:
                    hip, knee, center, radius = option["pulse"]
                    assert abs(hip) <= 0.25 and abs(knee) <= 0.4 and 2 <= radius <= center <= 14
                    assert center + radius <= 20
                for key, value in option.get("fourth", {}).items():
                    assert key in {
                        "front_lift",
                        "front_reach",
                        "guard",
                        "guard_retract",
                        "guard_bias",
                        "clearance",
                        "tuck",
                        "rise",
                        "boost",
                        "front_start",
                        "dip",
                        "race",
                        "travel",
                        "land",
                        "shift",
                        "air_lead",
                        "rear_relief",
                        "front_land",
                        "az",
                        "wrist",
                    }
                    assert stride.PRIOR[key][2] <= value <= stride.PRIOR[key][3]
            self.after_index = order % len(self.after_go)
            self.extra.update(after_index=self.after_index)
        reports = []
        for second in range(2 if s.get("both", True) else 1):
            self.approach_part(-1 if second else first, bool(second))
            stops = self.rng.integers(4, 11, d.n)
            phases = self.rng.integers(1, 38, d.n)
            if s.get("balance_phases"):
                phases = s.get("phase_begin", 1) + (order // variants) % s["balance_phases"]
            if s.get("stop"):
                stops[:] = s["stop"]
            if s.get("phase") is not None:
                phases[:] = s["phase"]
            result = self.interrupted(bool(second), stops, phases, response)
            reports.append(result)
            if not second and s.get("both", True):
                self.steer()
        self.extra.update(
            perturb=perturb,
            direction=test.as_array(d.direction),
            group=group,
            good=test.as_array(self.good),
            sweep=getattr(self, "sweep", np.array([])),
            variant=self.method,
            final_frame=test.as_array(self.history[-1]),
            final_foot=test.as_array(d.feet()),
            final_pose=test.as_array(d.state()),
            peak_speed=test.as_array(d.max_speed),
            peak_tau=test.as_array(d.max_tau),
            residual=test.as_array(d.max_overrun),
            peak_contact=test.as_array(d.max_contact),
        )
        if not s.get("tune_early"):
            np.savez_compressed(self.out / "events.npz", **self.extra)
        if self.frames:
            np.savez_compressed(
                self.out / "motion.npz",
                frames=torch.stack(self.frames).numpy(),
                names=d.rob.body_names,
                ids=test.as_array(self.clip_ids),
                direction=test.as_array(d.direction[self.clip_ids]),
            )
        (self.out / "library.json").write_text(json.dumps(self.config, indent=2))
        rows = []
        for j, name in enumerate(options):
            m = group == j
            for i, book in enumerate(reports):
                row = dict(response=name, flight=i + 1, total=int(m.sum()))
                row.update(
                    {
                        k: int(book[k][m].sum())
                        for k in ("eligible", "hold", "assigned", "resumed", "arrived", "eventual", "finish")
                    }
                )
                rows.append(row)
        return dict(
            rows=rows,
            n=d.n,
            elapsed_ticks=self.time,
            stages=self.segment,
            options=options,
            end=int(self.good.sum()),
            physx_steps=d.physx_steps,
        )


def switchback_trial(d, home, out, spec):
    cfg = json.loads((home / "runs/flight-train10/validation1/settings.json").read_text())["spec"]
    cfg.update(
        track=False,
        film=False,
        verbose=False,
        **{k: v for k, v in spec.items() if k not in ("track", "film", "verbose")},
    )
    (out / "route.json").write_text(json.dumps(cfg, indent=2))
    if cfg.get("tune_early"):
        return tune_early_return(d, home, out, cfg)
    return InterruptedCourse(d, cfg, home, out).apply()


def tune_early_return(d, home, out, cfg):
    """Fit one brief retreat for a range of early cues, with no search at release."""
    assert cfg["short_probe"] and not cfg["both"] and cfg["first"] == 1 and cfg["stop"] == 4
    assert 5 <= cfg["phase_begin"] <= cfg["back_before"] <= 12
    assert cfg["phase_begin"] + cfg["balance_phases"] == cfg["back_before"] + 1
    assert cfg["response"] == ["finish"] and not cfg.get("clips")
    rounds = cfg["tune_early"]
    count = 32
    assert 1 <= rounds <= 100 and d.n % (count * cfg["balance_phases"]) == 0
    rng = np.random.default_rng(cfg["seed"] + 1)
    # Early cues command the previous planting target in one tick. The free
    # terms shape the knee, hip and abduction targets for a few ticks only.
    # No setting can change the 1.80 s pause or the subsequent stride library.
    initial = np.array([0, 0, 0.28, 0.0, 0.28, 0.0, 4, 0.07, 4])
    center = np.asarray(cfg.get("initial_retreat", initial), float)
    sigma = np.array([0.07, 0.006, 0.14, 0.20, 0.14, 0.20, 1.5, 0.070, 2.0])
    minimum = np.array([-0.3, 0, -0.25, -0.45, -0.25, -0.45, 1, -0.25, 1])
    maximum = np.array([0.3, 0.04, 0.85, 1.20, 0.85, 1.20, 10, 0.35, 12])
    spread = sigma.copy()
    history, data = [], []
    elite = None
    for epoch in range(rounds):
        proposal = center + spread * rng.normal(size=(count, len(center)))
        proposal[0] = center
        proposal[1] = initial
        if elite is not None:
            proposal[2:5] = elite[:3]
        proposal = np.clip(proposal, minimum, maximum)
        proposal[:, [6, 8]] = np.round(proposal[:, [6, 8]])
        cases = [[12.0, 0.0, bias, damping, *values] for bias, damping, *values in proposal.tolist()]
        settings = dict(cfg, reverse_cases=cases, seed=cfg["seed"] + 997 * epoch)
        course = InterruptedCourse(d, settings, home, out)
        course.apply()
        e = course.extra
        index = e["reverse_ix"]
        valid, held, launch = (e["first_" + key] for key in ("eligible", "assigned", "resumed"))
        travel = e["first_max_travel"]
        recovered = e["good"] & (travel <= 0.20)
        # Smooth feedback before the binary endpoint is common. Never
        # credit a longer run for getting to the threshold after a fault.
        survival = np.where(e["first_first_bad"] < 0, 115, e["first_first_bad"] + 1 - e["first_release_tick"])
        quality = 0.35 * held + 0.55 * held * np.clip(survival / 115, 0, 1) + 1.5 * launch + 3.0 * recovered
        numbers = np.bincount(index, valid.astype(float))
        score = np.bincount(index, quality) / np.maximum(numbers, 1)
        # Do not let a candidate with a tiny number of clean approaches win.
        score[numbers < d.n // (2 * count)] = -1
        rank = np.argsort(-score, kind="stable")
        elite = proposal[rank[:6]]
        center = 0.30 * center + 0.70 * elite.mean(0)
        spread = (0.35 * spread + 0.65 * elite.std(0)).clip(sigma * 0.15, sigma * 1.5)
        history.append(
            dict(
                epoch=epoch,
                seed=settings["seed"],
                cases=cases,
                score=score.tolist(),
                best=cases[rank[0]],
                center=center.tolist(),
                eligible=int(valid.sum()),
                held=int(held.sum()),
                resumed=int(launch.sum()),
                short=int(recovered.sum()),
            )
        )
        data.append(
            np.stack([index, e["first_phase"], valid, held, launch, e["good"], travel, recovered, survival], axis=1)
        )
        (out / "progress.json").write_text(json.dumps(history, allow_nan=False))
        print(
            "early return",
            epoch + 1,
            "cues/held/resumed/short",
            valid.sum(),
            held.sum(),
            launch.sum(),
            recovered.sum(),
            flush=True,
        )
    np.savez_compressed(
        out / "screen.npz",
        samples=np.stack(data),
        columns=["case", "phase", "eligible", "assigned", "resumed", "finished", "travel", "short", "survival"],
    )
    return dict(rounds=rounds, trajectories=rounds * d.n, final_center=center.tolist(), physx_steps=d.physx_steps)


def timing_experiment(d, p, home, out, spec):
    """Offline stop-timing ablation, with all failures retained for fitting a cue-time rule."""
    raw = np.load(home / "runs" / spec["cues"] / "cues.npz")
    conf = test.read_choice(home, spec["option"])
    n = int(raw[spec["stage"] + "_valid"].sum())
    assert n <= d.n
    src = np.arange(d.n) % n
    samples = []
    for lag in spec["delays"]:
        z, _ = brake(d, p, home, src, [dict(conf, fixed=lag)] * d.n, spec)
        samples.append({k: v[:n] for k, v in z.items()})
        print("ticks", lag, int(z["ready"][:n].sum()), int(z["held"][:n].sum()), "of", n, flush=True)
    b = {k: np.stack([x[k] for x in samples], 1) for k in samples[0]}
    np.savez_compressed(out / "grid.npz", **b)
    # The union uses future outcomes. It is an upper bound for this finite sweep only.
    return dict(n=n, option=conf, eligible=b["ready"].sum(0).tolist(), any_delay=int(b["ready"].any(1).sum()))
