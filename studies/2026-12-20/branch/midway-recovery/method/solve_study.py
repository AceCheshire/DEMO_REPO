"""Matched, per-stance planning in CUDA PhysX with frozen D1 locomotion actors."""

import json
import numpy as np
import torch
from isaaclab.utils.math import quat_apply_inverse, quat_from_euler_xyz
import landing
import route
from restart_study import Stop, STOP, configure as configure
from stone import materials as materials

METHODS = ["direct", "blend", "crawl_front", "crawl_rear", "push", "random", "cem", "anneal"]
FIELDS = [
    "short",
    "clean",
    "bounded",
    "landing",
    "landing_bounded",
    "progress",
    "contact",
    "tilt",
    "speed",
    "torque",
    "first_bad",
    "higher_feet",
    "score",
    "elapsed",
]
N = 16
DIMS = 23
ROUNDS = 6


def capture(d, root, records):
    bank = np.load(root / "states.npz")
    src = [i for i, r in enumerate(records) if r["arm"] == "bare" and bank["mid_valid"][i] and bank["upper_valid"][i]][
        :64
    ]
    ix = np.repeat(src, 8)
    route.locate(d.env, [records[i] for i in ix])
    route.restore(d.env, d.tensor(bank["mid"][ix]))
    d.hold(STOP * 64)
    h = d.stops.cpu().numpy()
    selected = []
    for i in range(32, 64):
        for j in [5, 4, 6, 3, 7]:
            k = i * 8 + j
            if h[k, 0] and h[k, 7] <= 28.01:
                selected.append(k)
                break
    print("Eligible original cues", len(selected), "of 32", flush=True)
    assert len(selected) >= N
    choice = selected[:N]
    return dict(
        index=ix[choice],
        lag=np.array([STOP[k % 8][1] * 20 for k in choice]),
        origin=np.array([records[ix[k]]["seed"] for k in choice]),
        state=route.state(d.env)[choice].cpu().numpy(),
        initial=d.supported()[1][choice].cpu().numpy(),
        target=d.brake_target[choice].cpu().numpy(),
        braking=h[choice],
        eligible=np.array(len(selected)),
    )


class Trial(Stop):
    def begin(self, bank, owners, records):
        self.reset()
        self.supported()
        route.locate(self.env, [records[i] for i in bank["index"][owners]])
        state = self.tensor(bank["state"][owners])
        route.restore(self.env, state)
        delta = float((route.state(self.env)[:, :63] - state[:, :63]).abs().max())
        assert delta < 1e-4
        self.env.action_manager.action.zero_()
        self.initial = self.tensor(bank["initial"][owners])
        self.brake_target = self.tensor(bank["target"][owners])
        self.start = self.xyz().clone()
        self.feet = (self.d.body_pos_w.torch[:, self.links] - self.env.scene.env_origins[:, None]).clone()
        self.previous = self.d.joint_pos.torch[:, self.joints].reshape(-1, 4, 3).clone()
        assert (self.initial > 0).all()
        return delta

    def crawl(self, k, rear):
        # Four single swings per cycle. Shift toward the supporting triangle first.
        # One stance climbs .315 m per cycle. Test two alternative leg orders.
        tick = k % 32
        j = k // 32
        order = torch.where(rear[:, None], self.tensor([2, 0, 3, 1]), self.tensor([0, 3, 1, 2]))
        rank = order.argsort(1)
        swing = rank == j % 4
        u = landing.smooth(self.zero + (tick + 1) / 10)
        s = (((self.zero + tick) - 9) / 19).clamp(0, 1)
        phase = j // 4 + (rank < j % 4).float()
        path = self.feet.clone()
        path[:, :, 0] += 0.315 * phase
        path[:, :, 2] += 0.150 * phase
        center = path.mean(1)
        projected = (path * (~swing)[:, :, None]).sum(1) / 3
        aim = center + 0.68 * (projected - center)
        aim[:, 2] = center[:, 2] + 0.293
        aim[:, 0] += 0.015
        if not tick:
            self.anchor = self.xyz().clone()
        anchor = torch.lerp(self.anchor, aim, u[:, None])
        through = landing.smooth((s - 0.27) / 0.48)
        lift = 0.201 * landing.smooth(s / 0.32) - 0.051 * landing.smooth((s - 0.73) / 0.27)
        path[:, :, 0] += swing * (0.315 * through[:, None])
        path[:, :, 2] += swing * lift[:, None]
        anchor[:, 0] += 0.055 * through
        anchor[:, 2] += 0.026 * through
        pitch = -0.36 - 0.065 * ((phase[:, :2].mean(1) - phase[:, 2:].mean(1)).clamp(-1, 1))
        ori = quat_from_euler_xyz(self.zero, pitch, self.zero)[:, None].expand(-1, 4, -1)
        local = quat_apply_inverse(ori.reshape(-1, 4), (path - anchor[:, None]).reshape(-1, 3)).reshape(-1, 4, 3)
        q = self.task.stair_foot_ik(local - self.shoulder, self.offset)
        prop = 1 - swing.float() * (u * (1 - landing.smooth((s - 0.93) / 0.07)))[:, None]
        prop /= prop.sum(1, keepdim=True)
        f = -self.d.projected_gravity_b.torch[:, None] * self.mass * 9.81 * prop[:, :, None]
        motion = q + self.feed(q, f) / 20 + 0.92 * (q - self.previous).clamp(-0.20, 0.20)
        self.previous = q
        return torch.lerp(self.brake_target, motion.flatten(1), min(1, (k + 1) / 6))

    def trial(self, p, kind, steps, film=None):
        # Normalized acceleration, phase duration and five smooth residual joint knots.
        ax = (9 + 2.9 * p[:, 0]).clamp(3, 14)
        az = (11 + 5 * p[:, 1]).clamp(3, 25)
        duration = (7 + 1.45 * p[:, 2]).round().clamp(4, 10)
        fixed = kind == 4
        ax = torch.where(fixed, 9.0, ax)
        az = torch.where(fixed, 10.0, az)
        duration = torch.where(fixed, 7.0, duration)
        coeff = p[:, 3:].reshape(-1, 5, 4) * self.tensor([0.135, 0.18, 0.135, 0.18])
        limit = self.limit
        sm = self.zero.clone()
        ticks = self.zero.clone()
        bad = self.zero.bool()
        peak = self.zero.clone()
        higher = self.initial.clone()
        hold = self.zero.clone()
        landed = self.zero.bool()
        short = self.zero.bool()
        early = self.zero.bool()
        when = self.zero + steps
        end = self.zero + steps
        score = self.zero.clone()
        bounded = self.zero.bool()
        clean = self.zero.bool()
        static = (kind == 2) | (kind == 3)
        medley = film is not None
        self.brake_target = self.brake_target.clone()
        for k in range(steps):
            if film is not None and k % 2 == 0:
                film.append(
                    torch.cat(
                        [self.d.body_pos_w.torch - self.env.scene.env_origins[:, None], self.d.body_quat_w.torch], 2
                    ).clone()
                )
            dest = self.task.FINISH_X - self.xyz()[:, 0]
            vx = self.d.root_lin_vel_w.torch[:, 0]
            stop = 0.8 * (1 - dest / 0.25).clamp(0, 1) * ((vx - 0.18) / 0.38).clamp(0, 1)
            v = (0.7 * dest.clamp_min(0) + 0.24**2).sqrt().clamp_max(0.5)
            v = torch.where(dest < -0.025, 0.0, v)
            stop = torch.where(dest < -0.025, 1.0, stop)
            a = min(1.0, (k + 1) / 14)
            nominal = self.policy(torch.where(kind == 1, a * v, v), stop)
            target = nominal
            if k < 27:
                launch = self.launch(k, nominal, ax, az, duration, self.zero)
                t = (k + 1) / 4.5
                b = int(t)

                def knot(i):
                    return coeff[:, i - 1] if 0 < i <= 5 else coeff[:, 0] * 0

                residual = torch.lerp(knot(b), knot(b + 1), t - b)
                delta = torch.stack(
                    [self.zero, residual[:, 0], residual[:, 1], self.zero, residual[:, 2], residual[:, 3]], 1
                )
                launch += delta.view(-1, 2, 1, 3).expand(-1, 2, 2, 3).reshape(-1, 12)
                target = torch.where((kind >= 4)[:, None], launch, nominal)
                target = torch.where((kind == 1)[:, None], torch.lerp(self.brake_target, nominal, a), target)
            if medley and k < 256:
                crawl = self.crawl(k, kind == 3)
                target = torch.where(static[:, None], crawl, target)
            self.advance(target.clamp(limit[..., 0], limit[..., 1]))
            pos = self.xyz()
            support, floor = self.supported()
            fault = self.hit | self.fall | (pos[:, 1].abs() >= 0.715)
            when = torch.where(~bad & fault & ~landed, k, when)
            bad |= fault & ~landed
            live = ~bad
            higher = torch.where(live[:, None], higher.maximum(floor), higher)
            count = ((higher - self.initial) >= 1).sum(1)
            dx = pos[:, 0] - self.start[:, 0]
            peak = torch.where(live, peak.maximum(dx), peak)
            move = (dx >= 0.63) & (count == 4) & live
            ticks = torch.where(move, ticks + 1, 0)
            short |= ticks >= 10
            if k == 114:
                early = short.clone()
                clean = early & live
                bounded = clean & (self.speed <= 28.01)
            quiet = (self.d.root_lin_vel_w.torch.norm(dim=1) < 0.15) & (self.d.root_ang_vel_w.torch.norm(dim=1) < 0.55)
            quiet &= (
                (pos[:, 0] >= self.task.FINISH_X)
                & (pos[:, 2] >= 2.35)
                & (self.d.projected_gravity_b.torch[:, 2] < -0.974)
            )
            quiet &= ((self.d.body_pos_w.torch[:, self.links, 0] - self.env.scene.env_origins[:, :1]) >= 4.095).all(1)
            quiet &= (higher.amin(1) >= 14) & live
            hold = torch.where(quiet, hold + 1, 0)
            win = hold >= 25
            end = torch.where(win & ~landed, k + 1, end)
            sm = torch.where(~landed, self.speed, sm)
            landed |= win
            if k % 8 == 7 or k == steps - 1:
                pitch = self.d.projected_gravity_b.torch
                gain = (
                    dx.clamp(-0.15, 1.4)
                    + 0.12 * count
                    + 0.12 * support.sum(1)
                    + 0.45 * (pos[:, 2] - self.start[:, 2]).clamp(-0.2, 0.65)
                )
                gain += (
                    0.24 * (k + 1) / steps
                    - 0.15 * pitch[:, 1].abs()
                    - 0.08 * self.d.root_ang_vel_w.torch.norm(dim=1).clamp_max(4)
                )
                gain += 0.3 * vx.clamp(-0.25, 1.05)
                score = torch.where(live, score.maximum(gain), score)
                if bool((bad | landed).all()):
                    break
        score += 0.6 * live + 1.2 * short + 0.33 * peak.clamp(0, 1.2) - 0.12 * (sm - 28.01).clamp(0, 5)
        report = torch.stack(
            [
                early,
                clean,
                bounded,
                landed,
                landed & (sm <= 28.01),
                peak,
                self.hit,
                self.fall,
                sm,
                self.tau,
                when,
                count,
                score,
                end,
            ],
            1,
        )
        assert torch.isfinite(report).all()
        return report.cpu().numpy()


def optimize(d, bank, records, rng):
    # One planning problem for each original stance. Identical round-one samples for both optimizers.
    mu = np.zeros((N, 2, DIMS))
    spread = np.ones_like(mu)
    elite = None
    log = []
    best = np.full((N, 2), -np.inf)
    saved = mu.copy()
    owners = np.repeat(np.arange(N), 32)
    ids = np.arange(N)[:, None]
    for it in range(ROUNDS):
        noise = rng.normal(size=(N, 16, DIMS))
        # Correlated residual knots. Later actions retain a wider search radius.
        knots = noise[:, :, 3:].reshape(N, 16, 5, 4)
        for j in range(1, 5):
            knots[:, :, j] = 0.55 * knots[:, :, j - 1] + 0.835 * knots[:, :, j]
        pop = mu[:, :, None, :] + spread[:, :, None, :] * noise[:, None, :, :]
        pop[:, :, 0, :] = mu
        if elite is not None:
            pop[:, 0, 1:4] = elite[:, :3]
            pop[:, 1, 1] = saved[:, 1]
        pop = pop.clip(-2.2, 2.2)
        perm = rng.permutation(512)
        d.begin(bank, owners[perm], records)
        params = d.tensor(pop.reshape(-1, DIMS)[perm])
        report = d.trial(params, d.zero + 6, 68)[np.argsort(perm)].reshape(N, 2, 16, -1)
        fitness = report[:, :, :, 12]
        good = fitness.max(2)
        choice = np.take_along_axis(pop, fitness.argmax(2)[:, :, None, None], axis=2)[:, :, 0]
        saved = np.where((good > best)[:, :, None], choice, saved)
        best = np.maximum(good, best)
        if it == 0:
            random = saved[:, 0].copy()
        elite = pop[:, 0][ids, (-fitness[:, 0]).argsort(1)[:, :4]]
        mu[:, 0] = 0.2 * mu[:, 0] + 0.8 * elite.mean(1)
        spread[:, 0] = (0.2 * spread[:, 0] + 0.8 * elite.std(1)).clip(0.15, 1.25)
        z = fitness[:, 1]
        logits = (z - z.max(1, keepdims=True)) / (0.35 * z.std(1, keepdims=True) + 0.03)
        weight = np.exp(logits)
        mu[:, 1] = (weight[:, :, None] * pop[:, 1]).sum(1) / weight.sum(1, keepdims=True)
        spread[:, 1] = (0.74 ** (it + 1)) * np.r_[np.ones(3) * 0.8, np.repeat(np.linspace(0.60, 1.25, 5), 4)]
        log.append(
            dict(
                best=best.tolist(),
                population=pop.tolist(),
                scores=fitness.tolist(),
                above_63cm=(report[:, :, :, 5] >= 0.63).sum((0, 2)).tolist(),
            )
        )
        print("planner", it, "mean best", best.mean(0), "at .63", log[-1]["above_63cm"], flush=True)
    return np.stack([random, saved[:, 0], saved[:, 1]], 1), log


@torch.no_grad()
def proceed(task, vec, runner, actors, root, out, mode):
    env = vec.unwrapped
    m = json.loads((root / "inputs.json").read_text())
    records = json.loads((root / "course.json").read_text())["result"]["rows"]
    d = Trial(task, env, actors)
    rng = np.random.default_rng(130001)
    if m["design"] == "search":
        if "bank" in m:
            bank = dict(np.load(root / "plans.npz"))
            del bank["params"]
        else:
            bank = capture(d, root, records)
        params, log = optimize(d, bank, records, rng)
        bank["params"] = params
        np.savez_compressed(out / "plans.npz", **bank)
        (out / "search.json").write_text(json.dumps(log, allow_nan=False))
    else:
        bank = dict(np.load(root / "plans.npz"))
    p = np.zeros((N, 8, DIMS))
    p[:, 5:] = bank["params"]
    order = np.random.default_rng(130001 + int(m["physics_dt"] * 1e6)).permutation(512)
    owners = order // 32
    kind = order // 4 % 8
    error = d.begin(bank, owners, records)
    tape = []
    results = d.trial(d.tensor(p[owners, kind]), d.tensor(kind), 350, tape)
    sorted_result = results[np.argsort(order)].reshape(N, 8, 4, -1)
    print("validation", sorted_result[:, :, :, :5].sum((0, 2)).astype(int), flush=True)
    # Retain the first permutation copy per method for each pose, at 25 frames per second.
    selected = np.argsort(order)[::4]
    frames = torch.stack([t[selected] for t in tape]).cpu().numpy().astype("float32")
    np.savez_compressed(
        out / "motion.npz",
        poses=frames,
        names=d.rob.body_names,
        direction=[records[i]["direction"] for i in bank["index"]],
    )
    return dict(
        methods=METHODS,
        fields=FIELDS,
        outcomes=sorted_result.tolist(),
        seeds=bank["origin"].tolist(),
        lag=bank["lag"].tolist(),
        eligible=int(bank["eligible"]),
        error=error,
        physics_dt=env.physics_dt,
        ppo_updates=0,
        deployment_ready=False,
    )
