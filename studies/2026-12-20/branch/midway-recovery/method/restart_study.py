"""Interruption on actual D1 ascents. Evaluation-only stop and resume design screen."""

import json
import math
import numpy as np
import torch
from isaaclab.utils.math import quat_apply_inverse, quat_from_euler_xyz

import landing
import route
from grf import solve_grf
from stone import materials as materials

# An immediate pause request, or a short planned delay in control ticks.
PILOT = [("zero", 0), ("stand", 0), ("freeze", 0), ("zero", 8)] + [
    (kind, lag) for kind in ("stance", "balance", "compact") for lag in (0, 5, 10, 15)
]


def configure(cfg, m):
    landing.configure(cfg, m, [dict(spec=landing.SPEC, radius=0.065, locked=True, bare=True)] * m["num_envs"])


class Stop(route.Driver):
    def __init__(self, task, env, actors):
        super().__init__(task, env, actors)
        self.frame(False)
        planner = env._stair_step_plan
        self.shoulder = planner.shoulder
        self.offset = planner.hip_offset
        self.sign = self.tensor([-1, 1, -1, 1])
        self.front = self.tensor([1, 1, -1, -1])
        self.links = [self.rob.find_bodies(f"{s}_FOOT_LINK")[0][0] for s in ("FR", "FL", "RR", "RL")]
        self.limit = self.d.joint_pos_limits.torch[:, self.joints]
        self.mass = 15.186
        self.Wq = torch.diag(self.tensor([1.0, 1.0, 10.0, 1.0, 1.0, 0.3]))
        self.eye = torch.eye(3, device=env.device).expand(env.num_envs, -1, -1)

    def balance(self, launch=None):
        # World-frame centroidal model. Use the public solve_grf routine with D1-specific inputs.
        r = self.d.body_pos_w.torch[:, self.links] - self.d.root_link_pos_w.torch[:, None]
        px, py, pz = r.unbind(-1)
        z = px * 0
        skew = torch.stack([z, -pz, py, pz, z, -px, -py, px, z], 2).reshape(-1, 4, 3, 3)
        A = torch.cat(
            [
                self.eye.repeat(1, 1, 4) / self.mass,
                skew.permute(0, 2, 1, 3).reshape(-1, 3, 12) / self.tensor([0.18, 0.48, 0.53])[None, :, None],
            ],
            1,
        )
        v = self.d.root_lin_vel_w.torch
        w = self.d.root_ang_vel_w.torch
        g = self.d.projected_gravity_b.torch
        pitch = torch.asin(g[:, 0].clamp(-1, 1))
        roll = torch.atan2(-g[:, 1], -g[:, 2])
        acc = -v * self.tensor([4.0, 3.0, 2.0])
        rot = -4 * w - 14 * torch.stack([roll, pitch + 0.36, self.d.heading_w.torch], 1)
        target = torch.cat([acc.clamp(-3, 3), rot.clamp(-5, 5)], 1)
        if launch is not None:
            ax, az = launch
            target[:, 0] = (ax - 2 * v[:, 0]).clamp(0, 14)
            target[:, 1] = (-5 * v[:, 1]).clamp(-2.5, 2.5)
            target[:, 2] = (az - 3 * v[:, 2]).clamp(0, 25)
            target[:, 3:] = (-12 * w - 40 * torch.stack([roll, pitch + 0.36, self.d.heading_w.torch], 1)).clamp(-20, 20)
        contact = self.sensor.data.net_forces_w.torch[:, self.env._tread_foot_ids[0], 2] > 4
        contact = torch.where((contact.sum(1) < 2)[:, None], True, contact)
        A = A * contact.repeat_interleave(3, 1)[:, None]
        f = solve_grf(A, target, self.eye, self.Wq, 0.001, 0.65, True, contact, str(self.env.device))[0].reshape(
            -1, 4, 3
        )
        return quat_apply_inverse(
            self.d.root_link_quat_w.torch[:, None].expand(-1, 4, -1).reshape(-1, 4), f.reshape(-1, 3)
        ).view(-1, 4, 3)

    def nominal(self, kind):
        compact = self.tensor([x == "compact" for x in kind])[:, None]
        pitch = self.zero - 0.36
        base = quat_from_euler_xyz(self.zero, pitch, self.zero)[:, None].expand(-1, 4, -1)
        dx = 0.1575 * self.front - 0.018 + self.zero[:, None]
        dy = 0.169 * self.sign + self.zero[:, None]
        dz = 0.075 * self.front - 0.292 + 0.024 * compact
        xyz = torch.stack([dx, dy, dz], 2)
        local = quat_apply_inverse(base.reshape(-1, 4), xyz.reshape(-1, 3)).reshape(-1, 4, 3)
        return self.task.stair_foot_ik(local - self.shoulder, self.offset)

    def feed(self, q, forces):
        a, h, k = q.unbind(2)
        x = -0.2 * h.sin() - 0.21366 * (h + k).sin()
        z = -0.2 * h.cos() - 0.21366 * (h + k).cos()
        fx, fy, fz = forces.unbind(2)
        fplane = -fy * a.sin() + fz * a.cos()
        abad = (z * a.cos() + self.offset * a.sin()) * fy - (self.offset * a.cos() - z * a.sin()) * fz
        hip = -z * fx + x * fplane
        knee = 0.21366 * ((h + k).cos() * fx - (h + k).sin() * fplane)
        return torch.stack([abad, hip, knee], 2)

    def hold(self, options, record=None):
        self.reset()
        kind = [a for a, _ in options]
        lag = self.tensor([b for _, b in options])

        def mask(name):
            return self.tensor([x == name for x in kind]).bool()[:, None]

        stance = self.nominal(kind)
        use_grf = mask("balance")
        self.supported()
        origin = self.xyz().clone()
        frozen = self.d.joint_pos.torch[:, self.joints].clone()
        count = self.zero.clone()
        feet = self.zero.clone()
        for k in range(90):
            if record:
                record()
            elapsed = k - lag
            ramp = (elapsed / 6).clamp(0, 1)
            policy = self.policy(0.50 * (1 - ramp), mask("stand")[:, 0].float() * ramp)
            q = self.d.joint_pos.torch[:, self.joints]
            frozen = torch.where((elapsed == 0)[:, None], q, frozen)
            base = self.d.projected_gravity_b.torch
            f = -base[:, None] * self.mass * 9.81 / 4
            if "balance" in kind:
                f = torch.where(use_grf[:, :, None], self.balance(), f)
            static = stance + self.feed(stance, f) / 20
            # Neutral pose in the requested frame. Brake with a small forward foot bias.
            static[:, :, 1] -= 0.15 * self.d.root_lin_vel_b.torch[:, :1].clamp(-0.25, 1.2)
            goal = torch.where(mask("freeze"), frozen, static.flatten(1))
            goal = torch.where(mask("zero") | mask("stand"), policy, goal)
            target = torch.lerp(policy, goal, ramp[:, None]).clamp(self.limit[..., 0], self.limit[..., 1])
            self.advance(target)
            if k >= 55:
                support, level = self.supported()
                speed = self.d.root_lin_vel_w.torch.norm(dim=1)
                omega = self.d.root_ang_vel_w.torch.norm(dim=1)
                quiet = (speed < 0.12) & (omega < 0.55) & (~self.hit) & (~self.fall) & (self.xyz()[:, 1].abs() < 0.715)
                split = (level.amin(1) > 0) & (level.amax(1) > level.amin(1))
                feet += support.all(1)
                count = torch.where(quiet & support.all(1) & split, count + 1, 0)
        self.brake_target = target.clone()
        self.delta = self.xyz()[:, 0] - origin[:, 0]
        self.held = (count >= 20) & (self.delta >= -0.05) & (self.delta <= 0.63)
        self.stops = torch.stack(
            [
                self.held,
                self.delta,
                feet,
                count,
                self.hit,
                self.fall,
                self.tau,
                self.speed,
                self.clip / self.samples,
                speed,
                omega,
                self.d.projected_gravity_b.torch[:, 0],
            ],
            1,
        )
        assert torch.isfinite(self.stops).all()

    def stride(self, k, period, parity, propel):
        # Move one diagonal up at a time, then switch diagonals. World targets
        # are expressed relative to the sloping reference through the four feet.
        t = (k + 1) / period[:, None]
        diagonal = self.tensor([0, 1, 1, 0])[None, :]
        s = (t - (diagonal + parity[:, None]) % 2).clamp_min(0)
        u = s.remainder(2).clamp_max(1.0)
        step = (s / 2).floor()
        across = landing.smooth((u - 0.24) / 0.63)
        up = landing.smooth(u / 0.45)
        down = landing.smooth((u - 0.60) / 0.40)
        x = step + across - t / 2
        z = step + 1.30 * up - 0.30 * down - t / 2
        cx = self.front * 0.1575 + 0.315 * x - 0.015 - propel[:, None] * t.clamp_max(1.0)
        cy = self.sign * 0.169 + 0 * t
        cz = self.front * 0.075 + 0.15 * z - 0.284
        base = quat_from_euler_xyz(self.zero, self.zero - 0.38, self.zero)[:, None].expand(-1, 4, -1)
        xyz = torch.stack([cx, cy, cz], 2)
        loc = quat_apply_inverse(base.reshape(-1, 4), xyz.reshape(-1, 3)).reshape(-1, 4, 3)
        q = self.task.stair_foot_ik(loc - self.shoulder, self.offset)
        stance = (1 - torch.sin(math.pi * u).clamp_min(0).sqrt()).square()
        pressure = stance / stance.sum(1, keepdim=True).clamp_min(1)
        forces = -self.d.projected_gravity_b.torch[:, None] * (self.mass * 9.81) * pressure[:, :, None]
        dq = (q - self.old).clamp(-0.20, 0.20)
        self.old = q.clone()
        return (q + 0.85 * self.feed(q, forces) / 20 + 0.84 * dq).flatten(1)

    def launch(self, k, policy, ax, az, duration, tuck):
        # Short horizon momentum test. Request extra support force while in contact.
        # Return torque commands to D1's explicit PD target interface, without gain changes.
        if k >= 24:
            return policy
        q = self.d.joint_pos.torch[:, self.joints].reshape(-1, 4, 3)
        v = self.d.joint_vel.torch[:, self.joints].reshape(-1, 4, 3)
        if k < 10:
            f = self.balance((ax, az))
            f *= self.sensor.data.net_forces_w.torch[:, self.env._tread_foot_ids[0], 2:3] > 4
            force = q + (self.feed(q, f) + 0.35 * v) / 20
        else:
            force = q
        u = ((k - duration + 1) / 3).clamp(0, 1)[:, None]
        z = 0.075 * self.front - 0.300 + tuck[:, None] * u
        x = 0.1575 * self.front - 0.025 + 0 * z
        y = 0.169 * self.sign + 0 * z
        r = quat_from_euler_xyz(self.zero, self.zero - 0.37, self.zero)[:, None].expand(-1, 4, -1)
        local = quat_apply_inverse(r.reshape(-1, 4), torch.stack([x, y, z], 2).reshape(-1, 3)).reshape(-1, 4, 3)
        neutral = self.task.stair_foot_ik(local - self.shoulder, self.offset)
        goal = torch.where((k < duration)[:, None, None], force, neutral).flatten(1)
        blend = torch.where(tuck > 0, ((k - duration - 4) / 4).clamp(0, 1), (k >= duration).float())
        return torch.lerp(goal, policy, blend[:, None])

    def resume(self, options, record=None):
        self.reset()
        self.env.action_manager.action.zero_()
        start = self.xyz().clone()
        initial = self.initial if hasattr(self, "initial") else self.supported()[1]
        levels = initial.clone()
        params = self.tensor([list(x) + [0.0] * (6 - len(x)) for x in options])
        rate, side, period, parity, propel, duration = params.T
        ok = self.zero.bool()
        best = self.zero.clone()
        ticks = self.zero.clone()
        self.old = self.d.joint_pos.torch[:, self.joints].view(-1, 4, 3).clone()
        first_bad = self.zero + 116
        first_link = self.zero - 1
        for k in range(115):
            if record:
                record()
            blend = ((k + 1) / rate.clamp_min(1)).clamp(0, 1)
            q = self.policy(0.5 * blend)
            target = torch.lerp(self.brake_target, q, blend[:, None])
            if getattr(self, "push", False):
                kick = self.launch(k, q, period, parity, propel, duration)
                target = torch.where((period > 0)[:, None], kick, target)
            elif k < 45 and len(options[0]) > 2:
                ref = self.stride(k, period.clamp_min(8), parity, propel)
                target = torch.lerp(target, ref, ((duration - k) / 6).clamp(0, 1)[:, None] * (period > 0)[:, None])
            target[:, ::3] += side[:, None] * math.sin(math.pi * min(1, (k + 1) / 16))
            self.advance(target.clamp(self.limit[..., 0], self.limit[..., 1]))
            pos = self.xyz()
            support, level = self.supported()
            live = ~(self.hit | self.fall) & (pos[:, 1].abs() < 0.715)
            event = (first_bad > 115) & ~live
            first_bad = torch.where(event, k, first_bad)
            first_link = torch.where(
                event, self.sensor.data.net_forces_w.torch[:, self.nonfeet].norm(dim=2).argmax(1), first_link
            )
            levels = torch.where(live[:, None], levels.maximum(level), levels)
            best = torch.where(live, best.maximum(pos[:, 0] - start[:, 0]), best)
            moved = (pos[:, 0] - start[:, 0] >= 0.63) & ((levels - initial).amin(1) >= 1)
            ticks = torch.where(live & moved, ticks + 1, 0)
            ok |= ticks >= 10
        return torch.stack(
            [
                ok & self.held,
                best,
                self.hit,
                self.fall,
                self.tau,
                self.speed,
                self.clip / self.samples,
                first_bad,
                first_link,
                (levels - initial).amin(1),
            ],
            1,
        )


STOP = [("stand", 0), ("zero", 0), ("stance", 5)] + [("balance", k) for k in (3, 4, 5, 6, 7)]
GO = [
    (1, 0, 0, 0, 0, 0),
    (14, 0, 0, 0, 0, 0),
    (15, 0.075, 0, 0, 0, 0),
    (15, -0.075, 0, 0, 0, 0),
    (1, 0, 11, 0, 0.02, 26),
    (1, 0, 11, 1, 0.02, 26),
    (1, 0, 14, 0, 0.04, 34),
    (1, 0, 14, 1, 0.04, 34),
]


PUSH = [
    GO[0],
    GO[1],
    (1, 0, 7, 5, 7, 0),
    (1, 0, 9, 10, 7, 0),
    (1, 0, 8, 14, 7, 0.050),
    (1, 0, 11, 16, 6, 0.080),
    (1, 0, 12, 20, 6, 0.075),
    (1, 0, 8, 18, 8, 0.075),
]


def compare(d, m, records, S, sources, out):
    d.push = m["design"] in ("momentum", "replicate")
    choices = PUSH if d.push else GO
    n = 64
    # A split by original ascent, with no test seeds used by the pilot.
    indices = sources[:32] + sources[32:64] if m["design"] != "replicate" else sources[64:96] * 2
    names = ["mid"] * n if m["design"] != "replicate" else ["lower"] * 32 + ["upper"] * 32
    assert len(indices) == n
    cues = [dict(seed=records[i]["seed"], stage=name) for i, name in zip(indices, names)]
    D = d.env
    opts = STOP
    trials = [(i, name, o) for i, name in zip(indices, names) for o in opts]
    rows = [records[i] for i, _, _ in trials]
    route.locate(D, rows)
    st = d.tensor(np.stack([S[name][i] for i, name, _ in trials]))
    route.restore(D, st)

    def frame():
        return torch.cat([d.d.body_pos_w.torch - D.scene.env_origins[:, None], d.d.body_quat_w.torch], 2).clone()

    tape = []
    d.hold([o for _, _, o in trials], lambda: tape.append(frame()))
    stopped = route.state(D)
    initial = d.supported()[1]
    ref = d.brake_target.clone()
    held = d.held.clone()
    ix = torch.where(held)[0].tolist()
    print("hold", held.view(n, -1).sum(0).tolist(), "total", len(ix), flush=True)
    assert len(ix) > 0
    result = np.zeros((n * len(opts), len(choices), 10))
    best_clip = None
    for block in range(0, len(ix), 64):
        selected = ix[block : block + 64]
        sample = [i for i in selected for _ in choices]
        source = sample + [sample[0]] * (512 - len(sample))
        route.locate(D, [rows[i] for i in source])
        route.restore(D, stopped[source])
        d.held = held[source]
        d.initial = initial[source]
        d.brake_target = ref[source]
        tape2 = []
        rs = d.resume(choices * 64, lambda: tape2.append(frame()))
        assert torch.isfinite(rs).all()
        result[selected] = rs[: len(sample)].view(-1, len(choices), 10).cpu().numpy()
        for j, index in enumerate(selected):
            if m["design"] != "replicate" and index // len(opts) < 32:
                continue
            ranking = (
                int(result[index, :, 0].max() - result[index, 0, 0]),
                result[index, :, 0].max(),
                result[index, :, 1].max() - result[index, 0, 1],
            )
            if best_clip is None or ranking > best_clip[0]:
                choice = int(np.argmax(result[index, :, 0] * 10 + result[index, :, 1]))
                best_clip = (
                    ranking,
                    index,
                    choice,
                    torch.stack([v[:, :, :][[j * 8, j * 8 + choice]] for v in tape2]).cpu().numpy(),
                )
        print("restart batch", block, "passed", int(rs[: len(sample), 0].sum()), flush=True)
    if best_clip:
        _, index, choice, links = best_clip
        np.savez_compressed(
            out / "motion.npz",
            names=d.rob.body_names,
            brake=torch.stack([f[index] for f in tape]).cpu().numpy(),
            resume=links,
            cue=index // len(opts),
            stop=index % len(opts),
            restart=choice,
            direction=rows[index]["direction"],
        )
    result = result.reshape(n, len(opts), len(choices), -1)
    print("restart by stop and method", result[:, :, :, 0].sum(0).astype(int).tolist(), flush=True)
    return dict(
        cues=cues,
        stops=opts,
        restarts=choices,
        hold=d.stops.view(n, len(opts), -1).tolist(),
        outcomes=result.tolist(),
        links=[d.sensor.body_names[i] for i in d.nonfeet],
        end_pose=stopped[:, :13].view(n, len(opts), 13).tolist(),
        deployment_ready=False,
        ppo_updates=0,
    )


@torch.no_grad()
def proceed(task, vec, runner, actors, root, out, mode):
    env = vec.unwrapped
    m = json.loads((root / "inputs.json").read_text())
    records = json.loads((root / "course.json").read_text())["result"]["rows"]
    S = np.load(root / "states.npz")
    sources = [i for i, r in enumerate(records) if r["arm"] == "bare" and S["mid_valid"][i] and S["upper_valid"][i]]
    d = Stop(task, env, actors)
    if m["design"] == "pilot":
        opts = PILOT
        indices = sources[:32]
        trials = [(i, "mid", o) for i in indices for o in opts]
        route.locate(env, [records[i] for i, _, _ in trials])
        st = d.tensor(np.stack([S[name][i] for i, name, _ in trials]))
        route.restore(env, st)
        d.hold([o for _, _, o in trials])
        summary = d.stops.view(32, len(opts), -1)
        for j, option in enumerate(opts):
            a = summary[:, j]
            print(
                option,
                "held/4feet/quiet/contact/fall",
                int(a[:, 0].sum()),
                int((a[:, 2] >= 20).sum()),
                int((a[:, 9] < 0.12).sum()),
                int(a[:, 4].sum()),
                int(a[:, 5].sum()),
                "medians",
                np.round(a.median(0).values.cpu().numpy(), 3).tolist(),
                flush=True,
            )
        result = d.resume([(1, 0)] * len(trials))
        print("resume", result.view(32, len(opts), -1)[:, :, 0].sum(0).tolist(), flush=True)
        return dict(
            options=opts,
            seeds=[records[i]["seed"] for i in indices],
            measurements=summary.tolist(),
            restart=result.view(32, len(opts), -1).tolist(),
            deployment_ready=False,
            ppo_updates=0,
        )
    result = compare(d, m, records, S, sources, out)
    if m["design"] == "momentum":
        extra = out / "replication"
        extra.mkdir()
        d = Stop(task, env, actors)
        result["replication"] = compare(d, dict(m, design="replicate"), records, S, sources, extra)
    return result
