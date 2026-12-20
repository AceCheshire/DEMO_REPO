"""A stair residual. Keep the selected loaded prep controller active through the handoff."""
import math
import statistics

import numpy as np
import torch
from isaaclab.utils.math import quat_apply, quat_apply_inverse

import learning
import relay


class StairMotion(learning.LoadedMotion):
    def __init__(self, task, env, payload, net, walk, preps, screen):
        super().__init__(task, env, payload, net, walk)
        self.preps = preps
        # During selection the first N groups of 20 test 5 cm, then the same groups test 15 cm.
        self.group = (payload.ids // 20) % len(preps)
        self.enabled = (payload.ids < 20) & (not screen)
        self.screen = screen
        self.original = env.scene.update
        env.scene.update = self.physics

    def reset(self):
        super().reset()
        self.sampling = False
        self.tilted = self.lost.clone()
        self.supported = self.lost.clone()
        self.quiet = self.count.clone()
        self.last_speed = self.count.clone()
        self.last_angle = self.count.clone()
        self.last_spin = self.count.clone()
        self.ground_hit = self.lost.clone()
        self.clip_run = self.count.clone()
        self.longest_clip = self.count.clone()
        self.clip_time = self.count.clone()
        self.motion_time = self.count.clone()
        self.slip_sum = self.count.clone()
        self.loads = self.count.clone()
        self.tread_ticks = self.air.clone()
        self.peak_speed = self.count.clone()
        self.peak_excess = self.count.clone()
        self.peak_applied = self.count.clone()
        self.penalty = self.count.clone()

    def command(self, walking, obs):
        # The inherited history builder produces the stair action, never a walking correction.
        assert not self.correct
        base = super().command(walking, obs)
        outputs = [policy(self.features)[0] for policy in self.preps]
        self.prep_raw = outputs[0]
        for i, other in enumerate(outputs[1:], 1):
            self.prep_raw = torch.where((self.group == i)[:, None], other, self.prep_raw)
        delta = .085 * self.prep_raw.tanh()
        if self.front:
            delta = (delta + self.reference.weight * self.bias).clamp(-.085, .085)
        return base + delta / self.scale

    def rise_action(self, standing):
        return standing + (self.cmd.phase == -1)[:, None] * (.085 * self.prep_raw.tanh() / self.scale)

    def climb(self, climbing):
        # relay.control will apply cmd.share, braking and the phase mask exactly once.
        delta = self.payload.plan["residual_rad"] * self.raw.tanh() / self.scale
        return climbing + (delta if self.training else self.enabled[:, None] * delta)

    def measure(self, action, live=None):
        self.previous = (self.cmd.phase == 2) & ~self.cmd.transferred
        self.active = (self.cmd.phase == 2) * self.cmd.share
        self.live = live if live is not None else torch.ones_like(self.lost)
        # The simulator resets finished environments while their peers keep moving.
        # Only a new training episode may clear ejection. Evaluations score the first attempt.
        if self.training:
            self.lost &= self.env.episode_length_buf > 0
        self.was_lost = self.lost.clone()
        self.active *= ~self.was_lost
        self.sampling = True
        self.penalty.zero_()
        self.truth, risk, _ = self.payload.sample()
        tilt = torch.acos((-self.data.projected_gravity_b.torch[:, 2]).clamp(-1., 1.))
        self.motion_risk = self.motion_risk.maximum(self.live * risk)
        self.peak_tilt = self.peak_tilt.maximum(tilt * self.live)
        self.seen += self.live
        self.err += self.live * (self.prediction - self.truth).abs().mean(1)
        if self.capture:
            poses = torch.cat((self.data.body_pos_w.torch[0] - self.env.scene.env_origins[0],
                               self.data.body_quat_w.torch[0]), dim=1)
            self.frames.append((poses, live[0].clone()))
            if self.payload.bottles:
                cargo = torch.stack([obj.root_link_pose_w.torch[0] for obj in self.payload.objects])
                cargo[:, :3] -= self.env.scene.env_origins[0]
                self.cargo_frames.append(cargo)
        if live is not None:
            return
        vx = self.data.root_lin_vel_w.torch[:, 0]
        x = self.task.relative_position(self.env)[:, 0]
        flight = (x >= -.55) & (x < self.task.LAST_RISER_X)
        tracking = ((vx - self.cmd.vel_command_b[:, 0]) / .20).square().clamp_max(4)
        overspeed = (vx - self.payload.plan["flight_command"] - .10).clamp(0., 1.25)
        rate = self.data.root_ang_vel_b.torch[:, :2].square().sum(1)
        # Use surveyed terrain for the training cost only. Penalize a low knee before it meets a riser.
        knees = self.data.body_pos_w.torch[:, self.knees] - self.env.scene.env_origins[:, None]
        floor, valid = self.task.surveyed_height(knees[:, :, 0] + .04, knees[:, :, 1],
                                                 self.payload.plan["riser"], self.env.cfg.lower_landing_m)
        low = ((.10 + floor - knees[:, :, 2]) / .06).clamp(0., 2.) * valid
        cost = (10 * tilt.square() + .6 * rate + 12 * risk.clamp(0, 3) + 12 * low.amax(1).square()
                + (3 * tracking + 32 * overspeed.square()) * flight
                + .15 * self.raw.square().mean(1) + 5 * self.lost)
        return -self.env.step_dt * self.active * cost

    def cargo_tick(self, dt):
        basket = self.payload.objects[0]
        q = basket.root_link_quat_w.torch
        supported = torch.ones_like(self.lost)
        speed, angle, spin = (torch.zeros_like(self.count) for _ in range(3))
        for i, obj in enumerate(self.payload.bottles):
            arm = obj.root_com_pos_w.torch - basket.root_link_pos_w.torch
            pos = quat_apply_inverse(q, arm)
            vel = (obj.root_com_lin_vel_w.torch - basket.root_link_lin_vel_w.torch
                   - torch.linalg.cross(basket.root_link_ang_vel_w.torch, arm))
            up = quat_apply(obj.root_link_quat_w.torch, pos.new_tensor([0., 0., 1.]).expand_as(pos))
            angle = angle.maximum(torch.acos(quat_apply_inverse(q, up)[:, 2].clamp(-1, 1)))
            speed = speed.maximum(vel.norm(dim=1))
            spin = spin.maximum(obj.root_link_ang_vel_w.torch.norm(dim=1))
            contact = self.env.scene[f"bottle_contact_{i}"].data
            hit = contact.normal_force_matrix_w.torch.flatten(1).abs().amax(1) > 0
            self.ground_hit |= hit & self.live & self.payload.enabled
            # Require upward support in the tray footprint. Ground contact always invalidates a delivery.
            supported &= contact.net_forces_w.torch[:, 0, 2] > .1
            outside = (pos[:, 0].abs() > .18) | (pos[:, 1].abs() > .106) | (pos[:, 2] < -.01)
            lost = self.live & self.payload.enabled & (outside | hit)
            first = lost & ~self.lost
            self.loss_phase = torch.where(first, self.cmd.phase.float(), self.loss_phase)
            self.loss_tick = torch.where(first, self.env.episode_length_buf.float(), self.loss_tick)
            self.lost |= lost
        self.supported = torch.where(self.live, supported, self.supported)
        self.tilted |= self.live & (angle > math.pi / 4)
        self.last_angle = torch.where(self.live, angle, self.last_angle)
        self.last_spin = torch.where(self.live, spin, self.last_spin)
        self.last_speed = torch.where(self.live, speed, self.last_speed)
        slow = (self.cmd.phase == 3) & (speed < .05)
        self.quiet = torch.where(self.live, torch.where(slow, self.quiet + dt, 0.), self.quiet)

    def physics(self, dt):
        self.original(dt=dt)
        if not self.sampling:
            return
        assert dt == .005
        if self.payload.bottles:
            self.cargo_tick(dt)
        data = self.data
        moving = self.live & (self.cmd.phase >= 2)
        applied = data.applied_torque.torch
        gap = (data.computed_torque.torch - applied).abs().amax(1)
        clip = (gap > .1) & moving
        speed = data.joint_vel.torch.abs().amax(1)
        lo, hi = data.joint_pos_limits.torch.unbind(2)
        q = data.joint_pos.torch
        excess = torch.maximum(lo - q, q - hi).amax(1).clamp_min(0)
        self.penalty += dt * (2 * clip + torch.log1p(gap) + 140 * excess
                              + .08 * (speed - 21.).clamp(0., 10.).square())
        if self.training:
            return
        support, _, feet = self.task.foot_contacts(self.env, first_flight_only=True)
        self.clip_run = torch.where(clip, self.clip_run + dt, 0.)
        self.longest_clip = self.longest_clip.maximum(self.clip_run)
        self.clip_time += dt * clip
        self.motion_time += dt * moving
        self.peak_speed = self.peak_speed.maximum(speed * moving)
        self.peak_applied = self.peak_applied.maximum(applied.abs().amax(1) * self.live)
        self.peak_excess = self.peak_excess.maximum(excess * moving)
        points = self.env.scene["contact_forces"].data.contact_pos_w.torch[:, self.env._tread_foot_ids[0], 0]
        arm = points - data.body_com_pos_w.torch[:, feet]
        v = data.body_com_lin_vel_w.torch[:, feet] + torch.linalg.cross(data.body_com_ang_vel_w.torch[:, feet], arm)
        loaded = moving[:, None] & support
        self.tread_ticks += loaded
        self.slip_sum += torch.where(loaded, v[:, :, :2].norm(dim=2), 0.).sum(1)
        self.loads += loaded.sum(1)

    def after_step(self, reward):
        # Stop credit propagation at ejection. An empty robot reaching the landing earns no delivery bonus.
        loss = torch.where(self.was_lost, 0., -20.)
        return torch.where(self.lost, loss, reward - self.active * self.penalty)

    def trial(self, i):
        cargo = bool(self.payload.bottles)
        assert not self.ground_hit[i] or self.lost[i]
        return dict(lost=bool(self.lost[i]), ground_hit=bool(self.ground_hit[i]),
                    first_loss_phase=int(self.loss_phase[i]) if self.lost[i] else None,
                    settled=not cargo or (bool(self.supported[i]) and float(self.quiet[i]) >= .4999),
                    tipped=bool(self.tilted[i]), final_angle_deg=math.degrees(float(self.last_angle[i])),
                    final_spin_rad_s=float(self.last_spin[i]), final_relative_m_s=float(self.last_speed[i]),
                    quiet_s=float(self.quiet[i]), supported=bool(self.supported[i]) if cargo else None,
                    peak_tilt_deg=math.degrees(float(self.peak_tilt[i])), peak_cargo_risk=float(self.motion_risk[i]),
                    clip_fraction=float(self.clip_time[i] / self.motion_time[i].clamp_min(.005)),
                    longest_clip_ms=1000 * float(self.longest_clip[i]), peak_joint_rad_s=float(self.peak_speed[i]),
                    excursion_rad=float(self.peak_excess[i]), applied_nm=float(self.peak_applied[i]),
                    tread_ticks=self.tread_ticks[i].int().tolist(),
                    slip_m_s=float(self.slip_sum[i] / self.loads[i].clamp_min(1)),
                    mean_estimation_error=float(self.err[i] / self.seen[i].clamp_min(1)))


def summarize(rows):
    stats = relay.summarize(rows)
    stats["retained"] = sum(not r["walk"]["lost"] for r in rows)
    stats["tipped"] = sum(r["walk"]["tipped"] for r in rows)
    stats["before_walk"] = sum(r["walk"]["first_loss_phase"] in (-3, -2, -1, 0) for r in rows)
    stats["feet"] = sum(min(r["walk"]["tread_ticks"]) > 0 for r in rows)
    stats["landing"] = sum(r["relay_success"] for r in rows)
    stats["upright"] = sum(r["success"] and r["walk"]["final_angle_deg"] < 45 for r in rows)
    speeds = [r["ascent_m_s"] for r in rows if r["success"] and r["ascent_m_s"] is not None]
    stats["completed_speed"] = statistics.median(speeds) if speeds else None
    for key in ("slip_m_s", "clip_fraction", "peak_tilt_deg"):
        stats[key] = statistics.mean(r["walk"][key] for r in rows)
    for key in ("peak_joint_rad_s", "excursion_rad", "applied_nm"):
        stats[key] = max(r["walk"][key] for r in rows)
    stats["p95_clip_ms"] = float(np.percentile([r["walk"]["longest_clip_ms"] for r in rows], 95))
    return stats


def evaluate(task, vec, actors, motion, plan, out, screen):
    env = vec.unwrapped
    seeds = list(range(plan["seed"], plan["seed"] + 20))
    if screen:
        groups = [(f"prep-{item['spent']}-{round(100 * height)}cm", height)
                  for height in (.05, .15) for item in plan["preps"]]
    else:
        groups = [("candidate", plan["riser"]), ("walk", plan["riser"])]
    levels = torch.zeros(env.num_envs, device=env.device, dtype=torch.long)
    for i, (_, height) in enumerate(groups):
        levels[20 * i:20 * (i + 1)] = env.cfg.mission_risers.index(height)
    assert 20 * len(groups) <= env.num_envs
    motion.capture = not screen
    rows = relay.evaluate(task, vec, actors, seeds * len(groups), levels)
    assert torch.equal(env.scene.terrain.terrain_levels, levels)
    results = {}
    for i, (label, height) in enumerate(groups):
        trials = rows[20 * i:20 * (i + 1)]
        assert [r["seed"] for r in trials] == seeds
        for j, row in enumerate(trials):
            assert row["yaw_rad_lateral_m"] == rows[j]["yaw_rad_lateral_m"]
            row["relay_success"] = row["success"]
            w = row["walk"]
            row["success"] = (row["relay_success"] and not w["lost"] and w["settled"]
                              and row["complete_risers"] == 14 and min(w["tread_ticks"]) > 0)
        stats = summarize(trials)
        results[label] = stats
        relay.save(out / f"{label}.json", dict(stats=stats, trials=trials, riser_m=height))
        print("Stair evaluation", label, stats, flush=True)
    if motion.capture:
        frames, live = zip(*motion.frames)
        mask = torch.stack(live).bool()
        poses = torch.stack(frames)[mask].cpu().numpy()
        cargo = torch.stack(motion.cargo_frames)[mask].cpu().numpy() if motion.payload.bottles else np.empty((0,))
        assert np.isfinite(poses).all() and np.isfinite(cargo).all()
        offset = [] if motion.payload.bottles else motion.payload.offset[0].cpu().tolist()
        np.savez_compressed(out / "poses.npz", poses=poses, names=env.scene["robot"].body_names,
                            cargo=cargo, offset=offset)
    return results


def proceed(task, vec, actors, payload, root, out, mode):
    plan, env = payload.plan, vec.unwrapped
    assert not task.IS_PREP and env.cfg.lower_landing_m == 4. and env.step_dt == .02
    screen = mode == "screen"
    assert mode in ("screen", "train", "review", "preflight") and 6000 <= plan["spent"] < 12000
    assert screen or len(plan["preps"]) == 1
    if "inspected_at" in plan:
        assert not screen and 6000 < plan["inspected_at"] <= plan["spent"]
        assert len(plan["inspection_sha256"]) == 64 and 0 < plan["residual_rad"] <= .06
    else:
        assert plan["residual_rad"] == .06
    torch.manual_seed(42)
    preps = []
    for item in plan["preps"]:
        path = root / f"prep-{item['spent']}.pt"
        assert relay.digest(path) == item["sha256"]
        state = torch.load(path, map_location=env.device, weights_only=True)
        assert state["updates"] == item["spent"] and state["plan"]["plan_version"] == 2
        assert all(state["plan"][key] == plan[key] for key in ("project", "settings", "manifest"))
        prep = learning.Correction().to(env.device)
        prep.load_state_dict(state["net"])
        preps.append(prep.eval().requires_grad_(False))
    net = learning.Correction().to(env.device)
    net.encoder.load_state_dict(preps[0].encoder.state_dict())
    net.estimate.load_state_dict(preps[0].estimate.state_dict())
    opt = torch.optim.Adam(net.parameters(), lr=plan["rate"])
    if plan.get("checkpoint_sha256"):
        path = root / "correction.pt"
        assert relay.digest(path) == plan["checkpoint_sha256"]
        saved = torch.load(path, map_location=env.device, weights_only=True)
        assert saved["plan"]["stage"] == "stair" and saved["plan"]["preps"] == plan["preps"]
        assert saved["plan"]["project"] == plan["project"] and saved["plan"]["manifest"] == plan["manifest"]
        net.load_state_dict(saved["net"])
        opt.load_state_dict(saved["optimizer"])
        assert opt.state
        for group in opt.param_groups:
            group["lr"] = plan["rate"]
        if mode == "train":
            assert saved["updates"] == plan["parent_spent"] <= plan["spent"]
            if saved["updates"] == plan["spent"]:
                torch.set_rng_state(saved["rng"].cpu())
                torch.cuda.set_rng_state(saved["cuda_rng"].cpu(), env.device)
            else:
                torch.manual_seed(42 + plan["spent"])
    else:
        assert mode != "review" and not net.action[-1].weight.any() and not net.action[-1].bias.any()
    motion = env.prep_motion = StairMotion(task, env, payload, net, actors[1], preps, screen)
    try:
        if mode in ("train", "preflight"):
            return learning.learn(task, vec, actors, motion, opt, root, out, preflight=mode == "preflight")
        return evaluate(task, vec, actors, motion, plan, out, screen)
    finally:
        env.scene.update = motion.original
