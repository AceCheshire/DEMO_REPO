"""Fit and verify contact-aware D1 locomotion in local Isaac Lab."""

import json
import hashlib
import importlib.util
from pathlib import Path
import numpy as np
import torch
import stride


def config(spec, home):
    keys = list(stride.PRIOR)
    param = np.array(list(stride.PRIOR.values()), float)
    mu, sd, lo, hi = param.T.copy()
    if "parent" in spec:
        src = (home / "runs" / spec["parent"]).resolve()
        assert src.is_relative_to(home / "runs")
        bank = json.loads(src.read_text())
        initial = bank[spec.get("start", "params")]
        for j, k in enumerate(keys):
            mu[j] = initial.get(k, mu[j])
    for name, value in spec.get("init", {}).items():
        mu[keys.index(name)] = value
    return keys, mu, sd, lo, hi


def variations(rng, size, cols):
    # Maintain the original CEM random streams. The new bend values are
    # compared by matched grid tests, with zero Gaussian perturbation.
    count = list(stride.PRIOR).index("rear_bend")
    return np.pad(rng.standard_normal((size, count)), ((0, 0), (0, cols - count)))


def load_holds(d, spec, home):
    """The selected full-run starts are training data only. Full evaluations never call this."""
    r = spec["replay"]
    folder = (home / "runs" / r["run"]).resolve()
    assert folder.is_relative_to(home / "runs")
    saved = np.load(folder / "course.npz")
    if "mix" in r:
        # Every interior stair has the same geometry. Rotate return-flight
        # starts by pi, then translate by whole treads for a common replay
        # frame. Never use this transform while measuring a complete course.
        assert not spec.get("second") and 0 < spec["level"] <= 11
        info = json.loads((folder / "result.json").read_text())
        labels = [stage["label"] for stage in info["stages"]]
        bank = []
        for name in r["mix"]:
            level = int(name.split(".")[1])
            assert 0 < level < 13
            state = saved["from_" + name].copy()
            if name.startswith("II."):
                state[:, 0] = stride.EDGE - state[:, 0]
                state[:, 1] = saved["direction"] * stride.WIDTH - state[:, 1]
                state[:, 2] -= stride.RISE * 14
                state[:, 3:7] = state[:, [4, 3, 6, 5]] * [1, -1, -1, 1]
                state[:, [7, 8, 10, 11]] *= -1.0
            state[:, 0] += (spec["level"] - level) * stride.DEPTH
            state[:, 2] += (spec["level"] - level) * stride.RISE
            ok = state[:, -1] > 0
            fail = saved["stages"][labels.index(name) + 1, :, 17] == 0
            bank.extend([state[ok], np.repeat(state[ok & fail], r.get("extra", 6), axis=0)])
        bank = np.concatenate(bank)
        assert len(bank) and np.isfinite(bank).all()
        assert np.max(abs(bank[:, 1])) < 0.25
        assert np.max(abs(bank[:, 0] - spec["level"] * stride.DEPTH)) < 0.25
        assert np.max(abs(bank[:, 5])) < 0.28
        d.replay = d.tensor(bank[:, :37]), None, d.tensor(bank[:, 37:49].reshape(-1, 4, 3))
        d.before = None
        d.draw = np.random.default_rng(spec["seed"] + 108)
        print("Mixed course replay starts", len(bank), flush=True)
        return
    ix = r.get("hold")
    row = saved["from_" + r["stage"]] if "stage" in r else saved["holds"][ix]
    use = row[:, -1] > 0
    assert use.any() and np.isfinite(row[use]).all()
    state = torch.as_tensor(row[use, :37], device=d.dev).clone()
    direction = d.tensor(saved["direction"][use])
    if "stage" in r:
        prev = d.tensor(row[use, 37:49].reshape(-1, 4, 3))
    else:
        prev = d.tensor(saved["previous"][ix, use]) if "previous" in saved else None
    if "challenge" in r:
        # Sample the approach poses that actually failed a later checkpoint
        # more often in training. Confirmation never uses this sampling.
        info = json.loads((folder / "result.json").read_text())
        after = [stage["label"] for stage in info["stages"]].index(r["challenge"])
        difficult = np.flatnonzero(saved["stages"][after, use, 17] == 0)
        print("Extra training starts", len(difficult), r["challenge"], flush=True)
        take = np.r_[np.arange(len(state)), np.tile(difficult, r.get("extra", 6))]
        state, direction = state[take], direction[take]
        if prev is not None:
            prev = prev[take]
    if r.get("additional"):
        # Mix successful approaches from both physics resolutions, retaining
        # the actual joint velocities and the controller's last reference.
        assert "stage" in r and prev is not None
        for reference in r["additional"]:
            other = (home / "runs" / reference / "course.npz").resolve()
            assert other.is_relative_to(home / "runs")
            with np.load(other) as data:
                before = data["from_" + r["stage"]]
                mask = before[:, -1] > 0
                assert mask.any() and np.isfinite(before[mask]).all()
                state = torch.cat([state, d.tensor(before[mask, :37])])
                direction = torch.cat([direction, d.tensor(data["direction"][mask])])
                prev = torch.cat([prev, d.tensor(before[mask, 37:49].reshape(-1, 4, 3))])
    print("starts", int(use.sum()), r["run"], ix, "saved control", prev is not None, flush=True)
    d.replay = state, direction, prev
    d.before = None
    if prev is None and "prior" in r:
        mu = config(dict(parent=r["prior"]), home)[1]
        d.before = np.repeat(mu[None], d.n, axis=0)
    d.draw = np.random.default_rng(spec["seed"] + 108)


def resume(d, spec, params):
    r = spec["replay"]
    state, direction, prev = d.replay
    if hasattr(d, "slots"):
        index = d.draw.permutation(len(state))[d.slots % len(state)]
    else:
        index = d.draw.integers(len(state), size=d.n)
    st = state[index].clone()
    if spec.get("second"):
        st[:, 1] += (d.direction - direction[index]) * stride.WIDTH
    d.restore(st)
    if prev is not None:
        d.prev = prev[index]
    elif d.before is not None:
        # Earlier archives store the measured pose, without the controller's previous IK reference.
        # Recompute that reference once. This step advances neither the plant nor its physics clock.
        d.setup(d.before)
        d.command(r.get("level", spec["level"]), r.get("tick", -3), r.get("period", 38))
        d.setup(d.fixed.get(0, params))


def rollout(d, spec, params, noise):
    d.setup(d.fixed.get(0, params))
    level, count = spec.get("level", 6), spec.get("count", 1)
    period = spec.get("period", 36)
    stride_ticks = period + spec.get("pause", 0)
    hold, end = spec.get("hold", 25), spec.get("end", 30)
    d.frame(spec.get("second", False))
    if "replay" in spec:
        resume(d, spec, params)
    else:
        d.initialize(level, noise)
    history = []
    for k in range(-hold, stride_ticks * (count - 1) + period + end):
        j = max(0, min(count - 1, k // stride_ticks))
        if j > 0 and k == j * stride_ticks and (j in d.fixed or j - 1 in d.fixed):
            d.setup(d.fixed.get(j, params))
        flip = spec.get("flip", False) ^ bool(spec.get("alternate") and j % 2)
        targets = d.command(level + j, k + 1 - j * stride_ticks, period, flip)
        d.advance(targets)
        f = d.feet()
        ok, ix, forces = d.support()
        vel = d.d.root_lin_vel_w.torch * d.axes
        omega = d.d.root_ang_vel_w.torch * d.axes
        history.append(
            torch.cat(
                (
                    d.xyz(),
                    d.rpy(),
                    vel,
                    omega,
                    d.body_goal,
                    d.tilt_goal,
                    d.expected,
                    f.flatten(1),
                    d.goal.flatten(1),
                    forces[:, :, 2],
                    ok,
                    ix,
                    d.hit[:, None],
                    d.tilt[:, None],
                    d.max_speed[:, None],
                    d.max_tau[:, None],
                    d.collision[:, None],
                    d.max_contact[:, None],
                    d.q().flatten(1),
                    d.current.flatten(1),
                ),
                1,
            )
        )
    z = torch.stack(history).cpu().numpy()
    assert np.isfinite(z).all()
    return z


def shin_margin(z, spec):
    """Projected clearance of two lower generators of the D1 knee collision hull.

    These two mesh segments are a search signal. The untouched PhysX meshes and
    contact sensor still decide collisions, including the rest of the leg.
    """
    hold, period = spec.get("hold", 25), spec.get("period", 36)
    count = spec.get("count", 1)
    cycle = period + spec.get("pause", 0)
    clock = hold + np.arange(count)[:, None] * cycle + np.arange(period + 2)
    s = z[clock.clip(max=len(z) - 1)]
    roll, pitch, yaw = [s[..., j, None] for j in range(3, 6)]
    abad, hip, knee = np.moveaxis(s[..., 63:75].reshape(*s.shape[:3], 4, 3), -1, 0)
    fx, _, fz = np.moveaxis(s[..., 21:33].reshape(*s.shape[:3], 4, 3), -1, 0)
    c, u = np.cos(hip + knee), np.sin(hip + knee)
    cy, sy = np.cos(yaw), np.sin(yaw)
    ca, sa = np.cos(roll + abad), np.sin(roll + abad)
    cp, sp = np.cos(pitch), np.sin(pitch)
    levels = np.arange(count)[:, None, None, None] + spec.get("level", 6)
    index = levels + np.array([2, 2, 1, 1])
    edge, top = (index - 1) * 0.315, index * 0.15

    def transform(x, y, depth):
        height = 0.21366 - depth
        a = c * x + u * height
        b = -u * x + c * height
        return (
            fx + cy * (cp * a + sp * (sa * y + ca * b)) - sy * (ca * y - sa * b),
            fz - sp * a + cp * (sa * y + ca * b),
        )

    margin = np.full_like(fx, 0.04)
    for sign in (-1.0, 1.0):
        ax, az = transform(-0.020, sign * 0.007, 0.0005)
        bx, bz = transform(-0.015, sign * 0.015, 0.195)
        at = ((edge - ax) / (bx - ax).clip(min=1e-5)).clip(0, 1)
        gap = az + (bz - az) * at - top
        active = (index > 0) & (index <= 14) & (bx >= edge) & (bx > ax)
        margin = np.where(active, np.minimum(margin, gap), margin)
    return margin.min(axis=1)


def score(z, spec):
    level, count = spec.get("level", 6), spec.get("count", 1)
    hold = spec.get("hold", 25)
    tilt = np.abs(z[:, :, 3:6] - z[:, :, 15:18])
    dx = z[:, :, :3] - z[:, :, 12:15]
    dv = z[:, :, 6:9] - z[:, :, 18:21]
    feet = (z[:, :, 21:33] - z[:, :, 33:45]).reshape(*z.shape[:2], 4, 3)
    support = z[:, :, 49:53].sum(-1)
    live = (z[:, :, 57:59].sum(-1) == 0) & (np.linalg.norm(dx, axis=2) < 0.17)
    live = np.logical_and.accumulate(live)
    quality = (
        np.linalg.norm(dx, axis=2) * 8.0
        + np.linalg.norm(dv, axis=2) * 0.65
        + np.linalg.norm(tilt, axis=2) * 2.2
        + np.linalg.norm(z[:, :, 9:12], axis=2) * 0.065
        + np.linalg.norm(feet, axis=3).mean(-1) * 7.0
    )
    time = live.sum(0)
    if spec.get("speed_penalty", 0):
        live &= z[:, :, 59] <= 28.01
        time = live.sum(0)
    slow = (np.linalg.norm(z[:, :, 6:9], axis=2) < 0.12) & (np.linalg.norm(z[:, :, 9:12], axis=2) < 0.55)
    settled = live & (support == 4) & slow
    desired = (np.array([1, 1, 0, 0]) + level + count).clip(0, 14)
    placed = ((z[:, :, 53:57] == desired) & (z[:, :, 49:53] > 0)).sum(-1)
    valid = settled & (placed == 4) & (z[:, :, 59] <= 28.01)
    final = valid[-20:].all(0)
    reward = (live * (2.6 - quality.clip(0, 2.4) + 0.10 * support)).mean(0)
    reward += (live[-20:] * (placed[-20:] * 0.18 + 0.42 * slow[-20:])).mean(0)
    reward += 0.28 * final + 0.11 * settled[max(0, hold - 10) : max(1, hold)].mean(0)
    reward -= 0.07 * (z[-1, :, 59] - 26).clip(0, 3)
    if spec.get("clear", 0.0):
        gaps = shin_margin(z, spec)
        worst = gaps.min(2)
        reserve = (worst / 0.009).clip(-0.5, 1.0)
        reward += spec["clear"] * (0.65 * reserve.mean(0) + 0.35 * reserve.min(0))
    if spec.get("slow_joint", 0.0):
        reward -= spec["slow_joint"] * ((z[-1, :, 59] - 22.0) / 6.0).clip(0, 1.5)
    reward += spec.get("sustain", 0.0) * (time / len(z))
    reward -= spec.get("align", 0.0) * (
        (np.linalg.norm(dx[-10:], axis=2) + 0.4 * np.abs(tilt[-10:, :, 2])).mean(0).clip(0, 0.16)
    )
    if spec.get("cycle", 0.0):
        ix = hold - 1 + spec.get("period", 36) + spec.get("pause", 0)
        sample = np.minimum(ix + np.arange(count) * (ix + 1 - hold), len(z) - 1)
        errors = (
            np.linalg.norm(dx[sample], axis=2) * 12
            + np.linalg.norm(tilt[sample], axis=2) * 3
            + np.linalg.norm(feet[sample], axis=3).mean(2) * 12
            + np.linalg.norm(z[sample, :, 6:9], axis=2) * 1.8
        )
        local = live[sample] * (2.2 - errors.clip(0.0, 2.0) + 0.15 * support[sample])
        reward += spec["cycle"] * local.mean(0)
        if spec.get("robust", 0.0):
            goal = (np.arange(1, count + 1)[:, None] + level + np.array([1, 1, 0, 0])).clip(0, 14)
            correct = (z[sample, :, 53:57] == goal[:, None, :]) & (z[sample, :, 49:53] > 0)
            quality = correct.all(2) & slow[sample] & live[sample]
            vertical = z[sample, :, 45:49].min(2)
            reserve = ((vertical - 5.0) / 25.0).clip(0.0, 1.0)
            safety = ((z[sample, :, 59] - 23.0) / 5.0).clip(0.0, 1.0)
            reward += spec["robust"] * ((quality * (1.2 + reserve) - 0.7 * safety).mean(0) + 0.75 * quality.all(0))
    return reward, final, time


def contest(d, home, out, spec):
    # Re-evaluate fixed controllers across several placements and matched perturbations.
    keys = list(stride.PRIOR)
    source = (home / "runs" / spec["source"]).resolve()
    assert source.is_relative_to(home / "runs")
    log = json.loads((source / "progress.json").read_text())
    repeat = spec.get("repeat", 16)
    size = d.n // repeat
    methods = []
    for epoch in reversed(range(len(log))):
        for kind in ("elite", "params"):
            p = log[epoch][kind]
            if not any(m["params"] == p for m in methods):
                methods.append(dict(params=p, epoch=epoch + 1, kind=kind))
    methods = methods[:size]
    if len(methods) < size:
        for i in range(size - len(methods)):
            methods.append(dict(methods[0], extra=i))
    params = np.array([[m["params"].get(k, stride.PRIOR[k][0]) for k in keys] for m in methods])
    seed = spec.get("seed", 2026)
    results = []
    scores = np.zeros(size)
    for j, hold in enumerate(spec.get("holds", [25, 45])):
        run = dict(spec, hold=hold)
        rng = np.random.default_rng(seed + j)
        order = rng.permutation(d.n)
        perturb = rng.normal(size=(repeat, 18)) * [0.004, 0.006, 0.001, 0.008, 0.008, 0.01, *([0.008] * 12)]
        d.slots = order % repeat
        z = rollout(d, run, params[order // repeat], d.tensor(perturb[order % repeat] * run.get("noise", 0.75)))
        z = z[:, np.argsort(order)]
        reward, hit, time = score(z, run)
        quality = reward.reshape(size, repeat).mean(1)
        passed = hit.reshape(size, repeat).sum(1)
        print("test", hold, "passes", passed.tolist(), flush=True)
        scores += quality + 4 * passed / repeat
        results.append(
            dict(
                hold=hold,
                success=passed.tolist(),
                score=quality.tolist(),
                ticks=time.reshape(size, repeat).mean(1).tolist(),
            )
        )
        k = int(np.argmax(scores))
        np.savez_compressed(out / f"test{j}.npz", best=z[:, k * repeat : k * repeat + repeat], time=time, success=hit)
        (out / "gait.json").write_text(json.dumps(methods[k], indent=2))
    return dict(methods=methods, log=results, scores=scores.tolist(), selected=k, physx_steps=d.physx_steps)


def cadence(d, home, out, spec):
    """Interleave controller clocks on matched perturbations, without skipping physics ticks."""
    keys, base, *_ = config(spec, home)
    settings = spec["candidates"]
    size = len(settings)
    assert d.n % size == 0
    repeat = d.n // size
    params = np.repeat(base[None, :], size, axis=0)
    for i, row in enumerate(settings):
        for key, value in row.get("init", {}).items():
            params[i, keys.index(key)] = value
    rng = np.random.default_rng(spec["seed"])
    order = rng.permutation(d.n)
    idx = order // repeat
    if "replay" in spec:
        d.slots = order % repeat
    d.audit_motion = True
    d.batch_period = d.tensor([s["period"] for s in settings])[idx]
    d.batch_reverse = d.tensor([s.get("flip", False) for s in settings])[idx].bool()
    d.batch_alternate = d.tensor([s.get("alternate", False) for s in settings])[idx].bool()
    perturb = rng.normal(size=(repeat, 18)) * [0.004, 0.006, 0.001, 0.008, 0.008, 0.01, *([0.008] * 12)]
    noise = d.tensor(perturb[order % repeat] * spec.get("noise", 0.75))
    records = []
    for cycle in spec["cycles"]:
        period = max(s["period"] for s in settings)
        assert cycle >= period
        trial = dict(spec, period=period, pause=cycle - period, speed_penalty=1)
        z = rollout(d, trial, params[idx], noise)[:, np.argsort(order)]
        scores, success, ticks = score(z, trial)
        shape = (size, repeat)
        clean = success.reshape(shape).sum(1)
        t = ticks.reshape(shape).mean(1)
        clash = z[-1, :, 57].reshape(shape).sum(1).astype(int)
        fast = (z[-1, :, 59] > 28.01).reshape(shape).sum(1)
        print("cadence", cycle, "passed", clean.tolist(), "speed", fast.tolist(), flush=True)
        residual = d.max_overrun.cpu().numpy()[np.argsort(order)].reshape(shape)
        rate = d.max_speed.cpu().numpy()[np.argsort(order)].reshape(shape)
        records.append(
            dict(
                cycle=cycle,
                success=clean.tolist(),
                ticks=t.tolist(),
                strikes=clash.tolist(),
                fast=fast.tolist(),
                scores=scores.reshape(shape).mean(1).tolist(),
                median_residual=np.median(residual, axis=1).tolist(),
                median_speed=np.median(rate, axis=1).tolist(),
            )
        )
        winner = np.argmax(clean + t / (len(z) + 1))
        np.savez_compressed(
            out / f"clock{cycle}.npz",
            best=z[:, winner * repeat : (winner + 1) * repeat],
            periodic=z[trial.get("hold", 25) + cycle - 1 :: cycle],
            success=success,
            ticks=ticks,
            speed=z[:, :, 59],
            cause=z[-1, :, 61],
            strikes=z[:, :, 57],
            turn=z[:, :, 5],
        )
        (out / "progress.json").write_text(json.dumps(records, indent=2))
    return dict(log=records, candidates=settings, repeat=repeat, physx_steps=d.physx_steps)


def restart_grid(d, home, out, spec):
    """Compare pairs of post-stop pauses from identical held states. No model state edits after launch."""
    keys, mu, *_ = config(spec, home)
    period = spec.get("period", 38)
    level = spec["level"]
    n = d.n
    configs = spec["candidates"]
    repeat = d.n // len(configs)
    assert repeat * len(configs) == n
    x = np.repeat(mu[None], len(configs), axis=0)
    for i, row in enumerate(configs):
        for name, value in row.items():
            x[i, keys.index(name)] = value
    rng = np.random.default_rng(spec["seed"])
    order = rng.permutation(n)
    d.frame(spec.get("second", False))
    source, side, prev = d.replay
    indices = rng.choice(len(source), repeat, replace=len(source) < repeat)[order % repeat]
    assert prev is not None
    st = source[indices].clone()
    if d.second:
        st[:, 1] += (d.direction - side[indices]) * stride.WIDTH
    ref = d.tensor(mu).expand(n, -1)
    d.setup(x[order // repeat])
    results = []
    for pauses in spec["timings"]:
        post = [*pauses, spec.get("third", 28), spec.get("end", 40)]
        times = sum(post) + len(post) * period
        d.restore(st)
        d.prev = prev[indices]
        begin = d.xyz()
        prog = []
        observed = []
        d.setup(x[order // repeat])
        for j, pause in enumerate(post):
            if j == len(pauses) + 1:
                d.setup(ref.cpu().numpy())
            for k in range(period + pause):
                target = d.command(level + j, k + 1, period)
                d.advance(target)
                ok, ix, forces = d.support()
                p = d.xyz()
                speed = d.d.root_lin_vel_w.torch.norm(dim=1)
                spin = d.d.root_ang_vel_w.torch.norm(dim=1)
                step = (level + j + 1) + (1 + d.front) * 0.5
                stable = (speed < 0.12) & (spin < 0.55) & ok.all(1) & (ix == step).all(1)
                moved = p[:, 0] - begin[:, 0]
                state = torch.stack(
                    [
                        moved,
                        stable,
                        d.hit,
                        d.tilt,
                        d.max_speed,
                        d.max_tau,
                        speed,
                        spin,
                        forces[:, :, 2].amin(1),
                        p[:, 1],
                    ],
                    1,
                )
                prog.append(state)
                observed.append(ix)
        z = torch.stack(prog).cpu().numpy()
        assert np.isfinite(z).all() and len(z) == times
        visited = np.maximum.accumulate(torch.stack(observed).cpu().numpy()[:115], 0)
        passed = (visited >= level + np.array([2, 2, 1, 1])).all(2)
        enough = (z[:115, :, 0] >= 0.63) & passed
        met = np.lib.stride_tricks.sliding_window_view(enough, 10, axis=0).all(-1)
        timely = met.any(0)
        clean = (z[-1, :, 2:4].sum(1) == 0) & (z[-1, :, 4] <= 28.01) & (z[-1, :, 5] <= 33.501)
        finish = clean & z[-20:, :, 1].all(0)

        def grouped(field):
            return field[np.argsort(order)].reshape(len(configs), repeat).sum(1).astype(int).tolist()

        item = dict(
            pauses=pauses,
            strict=grouped(finish),
            timely=grouped(timely & finish),
            fast=grouped(z[-1, :, 4] > 28.01),
            hit=grouped(z[-1, :, 2] > 0),
            n=repeat,
        )
        print("restart timings", pauses, "passed both", item["timely"], flush=True)
        results.append(item)
        np.savez_compressed(
            out / ("interval-" + "-".join(map(str, pauses)) + ".npz"),
            progress=z,
            order=order,
            index=indices,
            strict=finish,
            timely=timely,
        )
        (out / "progress.json").write_text(json.dumps(results, indent=2))
    return dict(log=results, count=repeat, physx_steps=d.physx_steps)


def touchdown(d, home, out, spec):
    """Follow the first foot impact from the same approach with competing landing profiles."""
    keys, mu, *_ = config(spec, home)
    rng = np.random.default_rng(spec["seed"])
    methods = spec["candidates"]
    repeat = d.n // len(methods)
    assert repeat * len(methods) == d.n
    choices = np.repeat(mu[None], len(methods), axis=0)
    for i, row in enumerate(methods):
        for key, value in row.items():
            choices[i, keys.index(key)] = value
    results = []
    for name in spec["starts"]:
        second = name.startswith("II.")
        level = int(name.split(".")[1])
        source = spec["from_run"]
        test = dict(spec, level=level, hold=0, second=second, replay=dict(run=source, stage=name))
        load_holds(d, test, home)
        order = rng.permutation(d.n)
        d.slots = order % repeat
        previous = []

        def track():
            vel = d.d.joint_vel.torch[:, d.joints]
            previous.append(torch.cat((vel, d.d.joint_pos.torch[:, d.joints], d.max_contact[:, None]), 1))

        d.measure_step = track
        z = rollout(d, test, choices[order // repeat], None)
        d.measure_step = None
        frames = torch.stack(previous).cpu().numpy()[:, np.argsort(order)]
        z = z[:, np.argsort(order)]
        _, passed, _ = score(z, test)
        step = d.substeps
        vel = abs(frames[:, :, :12])
        fast = z[-1, :, 59] > 28.01
        joint = np.argmax(vel.max(0), 1)
        tick = np.argmax(vel.max(2), 0)

        def report(mask):
            return mask.reshape(-1, repeat).sum(1).astype(int).tolist()

        item = dict(
            start=name,
            passed=report(passed),
            impact=report(z[-1, :, 57] > 0),
            too_fast=report(fast),
            clean=report((z[-1, :, 57:59].sum(1) == 0) & ~fast),
            speed_p95=np.percentile(z[-1, :, 59].reshape(-1, repeat), 95, axis=1).tolist(),
            speed_mean=z[-1, :, 59].reshape(-1, repeat).mean(1).tolist(),
            fast_joint=np.bincount(joint[fast], minlength=12).tolist(),
            peak_tick=np.bincount(tick[fast] // step, minlength=len(z)).tolist(),
        )
        results.append(item)
        loc = np.clip(tick[None, :] + np.arange(-6, 3)[:, None], 0, len(frames) - 1)
        np.savez_compressed(
            out / (name + ".npz"),
            z=z[:, :, 39:63],
            actual=z[:, :, 63:75],
            reference=z[:, :, 75:87],
            passed=passed,
            joint=joint,
            substep=tick,
            motion=frames[loc, np.arange(d.n)[None, :]],
            peak=z[-1, :, 59],
        )
        print("impact study", name, "clean", item["clean"], "joint", item["fast_joint"], flush=True)
        (out / "progress.json").write_text(json.dumps(results))
    return dict(repeat=repeat, methods=methods, tests=results, physx_steps=d.physx_steps)


@torch.no_grad()
def run(task, vec, runner, actors, root, out, spec):
    d = stride.Gait(task, vec.unwrapped)
    d.fixed = {}
    for key, info in spec.get("chain", {}).items():
        field = info if isinstance(info, dict) else dict(parent=info)
        param = config(field, out.parents[2])[1]
        d.fixed[int(key)] = np.repeat(param[None], d.n, axis=0)
    if spec.get("mode") == "course":
        path = Path(__file__).with_name("switchback.py")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        loader = importlib.util.spec_from_file_location("switchback", path)
        module = importlib.util.module_from_spec(loader)
        loader.loader.exec_module(module)
        assert digest == hashlib.sha256(path.read_bytes()).hexdigest()
        result = module.run(d, spec, out.parents[2], out)
        result["evaluator_sha256"] = digest
        return result
    d.fast = spec.get("graph", True)
    if "replay" in spec:
        load_holds(d, spec, out.parents[2])
    if spec.get("mode") == "cadence":
        return cadence(d, out.parents[2], out, spec)
    if spec.get("mode") == "timing":
        return restart_grid(d, out.parents[2], out, spec)
    if spec.get("mode") == "touch":
        return touchdown(d, out.parents[2], out, spec)
    if spec.get("mode") == "contest":
        return contest(d, out.parents[2], out, spec)
    keys, mu, sd, lo, hi = config(spec, out.parents[2])
    d.audit_motion = bool(spec.get("joint_margin"))
    rng = np.random.default_rng(spec.get("seed", 42))
    repeat = spec.get("repeat", 1)
    size = d.n // repeat
    assert repeat * size == d.n
    scale = sd * spec.get("scale", 1.0)
    for name, value in spec.get("explore", {}).items():
        scale[keys.index(name)] = sd[keys.index(name)] * value
    for name, value in spec.get("tune", {}).items():
        sd[keys.index(name)] = scale[keys.index(name)] = value
    for name in spec.get("freeze", []):
        sd[keys.index(name)] = scale[keys.index(name)] = 0
    rounds = spec.get("rounds", 1)
    best = -np.inf
    best_params = mu.copy()
    log = []
    for epoch in range(rounds):
        trial = dict(spec)
        for key, values in spec.get("rotate", {}).items():
            trial[key] = values[epoch % len(values)]
        eps = variations(rng, size, len(keys))
        for name in spec.get("tune", {}):
            eps[:, keys.index(name)] = rng.standard_normal(size)
        candidates = np.clip(mu + eps * scale, lo, hi)
        candidates[0] = mu
        candidates[1] = best_params
        order = rng.permutation(d.n)
        noise = rng.standard_normal((d.n, 18)) * [0.004, 0.006, 0.001, 0.008, 0.008, 0.01, *([0.008] * 12)]
        if spec.get("matched"):
            # Each candidate sees the same starts in a round, whether they
            # come from a physical replay bank or from the perturbed reset.
            slots = order % repeat
            if "replay" in spec:
                d.slots = slots
            else:
                noise = noise[slots]
                paired = noise[np.argsort(order)].reshape(size, repeat, -1)
                assert (paired == paired[:1]).all()
        z = rollout(d, trial, candidates[order // repeat], d.tensor(noise * trial.get("noise", 0)))
        z = z[:, np.argsort(order)]
        scores, hit, time = score(z, trial)
        extra = {}
        if d.audit_motion:
            # Use the worst *physical* overshoot during the complete motion.
            # Reducing it by deleting difficult frames would invalidate this fit.
            obs = (
                torch.stack((d.max_overrun, d.extended / d.count, d.max_speed, d.moving_fast / d.count), 1)
                .cpu()
                .numpy()[np.argsort(order)]
            )
            assert np.isfinite(obs).all()
            cost = (
                (obs[:, 0] / 0.005).clip(0.0, 2.0)
                + (obs[:, 1] / 0.012).clip(0.0, 1.0)
                + (obs[:, 3] / 0.018).clip(0.0, 1.0) * 0.4
            )
            scores -= spec["joint_margin"] * cost
            extra["physical"] = obs
        scores += trial.get("bonus", 0.0) * hit
        fitness = scores.reshape(size, repeat).mean(1)
        fitness += spec.get("tail", 0.0) * scores.reshape(size, repeat).min(1)
        rank = np.argsort(-fitness)
        j = rank[0] * repeat
        elite = candidates[rank[: max(4, size // 12)]]
        mu = 0.22 * mu + 0.78 * elite.mean(0)
        scale = np.maximum(0.25 * scale + 0.75 * elite.std(0), sd * spec.get("floor", 0.12))
        winner = float(fitness[rank[0]])
        if winner > best:
            best = winner
            best_params = candidates[rank[0]].copy()
        item = dict(
            params=dict(zip(keys, best_params.tolist())),
            elite=dict(zip(keys, mu.tolist())),
            std=scale.tolist(),
            epoch=epoch + 1,
            score=winner,
            best=best,
            success=int(hit.sum()),
            mean_ticks=round(float(time.mean()), 2),
            maximum=int(time.max()),
            clean=int((time == len(z)).sum()),
            placed=int((z[-1, :, 49:53].sum(1) == 4).sum()),
            trial={k: trial[k] for k in spec.get("rotate", {})},
        )
        if d.audit_motion:
            item["winner_median"] = np.median(obs[j : j + repeat], axis=0).tolist()
            item["winner_peak"] = obs[j : j + repeat].max(0).tolist()
            item["winner_valid"] = int(hit[j : j + repeat].sum())
        log.append(item)
        (out / "progress.json").write_text(json.dumps(log))
        (out / "gait.json").write_text(json.dumps(item, indent=2))
        print(
            "round",
            epoch + 1,
            "best",
            round(best, 4),
            "ticks",
            item["mean_ticks"],
            item["maximum"],
            "clean",
            item["clean"],
            "success",
            item["success"],
            "of",
            d.n,
            flush=True,
        )
        if winner == best or epoch == rounds - 1 or spec.get("stop", d.n + 1) <= hit.sum():
            np.savez_compressed(
                out / "trace.npz",
                first=z[:, 0],
                best=z[:, j],
                ticks=time,
                success=hit,
                score=scores,
                params=candidates,
                ranking=rank,
                final=z[-1],
                causes=z[-1, :, 61],
                **extra,
            )
            if spec.get("debug"):
                contact = (z[:, :, 57] > 0) | (z[:, :, 59] > 28.01)
                loc = np.where(contact.any(0), np.argmax(contact, 0), len(z) - 1)
                around = (loc[None, :] + np.arange(-12, 3)[:, None]).clip(0, len(z) - 1)
                np.savez_compressed(
                    out / "development.npz",
                    stream=z[around, np.arange(d.n)[None, :]],
                    loc=loc,
                    contact=contact.any(0),
                    prev=z[trial.get("hold", 25) - 1],
                    elite=z[:, 0:repeat],
                    params=candidates,
                    epoch=epoch + 1,
                )
        if spec.get("stop", d.n + 1) <= hit.sum():
            break
    return dict(
        log=log,
        physx_steps=d.physx_steps,
        controllers=keys,
        other_links=[d.sensor.body_names[k] for k in d.others],
        deployment_ready=False,
    )
