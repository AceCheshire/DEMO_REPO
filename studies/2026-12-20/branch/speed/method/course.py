"""Desktop only. Compare two walking policies in the same continuous 9F mission."""
import json
from collections import Counter

import torch

import pilot
import relay
from gait_reference import Diagonal

PHASES = ("passive", "rise", "level", "transition", "climb", "brake")


class CourseMotion(pilot.Motion):
    """Keep the lane controller's damping state without applying its 12 m scoring window."""

    def measure(self, action, live):
        self.previous = (self.cmd.phase == 2) & ~self.cmd.transferred
        self.delta = ((action - self.env.action_manager.action) * self.scale).abs().amax(1)

    def trial(self, i):
        return {}


class Samples:
    """Reduce synchronized post-solver samples on device. Ignore auto-resets after the first attempt."""

    def __init__(self, motion):
        self.motion = motion
        self.env = env = motion.env
        self.dt = env.physics_dt
        self.ids = torch.arange(env.num_envs, device=env.device)
        self.last = torch.full_like(self.ids, -1)
        new = motion.scale.new_zeros
        shape = (env.num_envs, len(PHASES))
        self.streak = new(env.num_envs)
        self.totals = new((*shape, 4))
        self.peaks = new((*shape, 5))
        self.joint_max = new((*shape, 12, 3))
        self.joint_clips = new((*shape, 12))
        self.original = env.scene.update

    def update(self, dt):
        self.original(dt=dt)
        audit = getattr(self.env, "_gait_audit", None)
        if audit is None:
            return
        assert dt == self.dt
        live = audit.active
        m = self.motion
        task, env, cmd, data = m.task, m.env, m.cmd, m.data
        x = task.relative_position(env)[:, 0]
        phase = torch.where(cmd.phase == -3, 0, 1)
        phase = torch.where(cmd.phase >= 2, torch.where(cmd.transferred, 3, 2), phase)
        phase = torch.where((cmd.phase >= 2) & (x >= 0), 4, phase)
        phase = torch.where((x >= task.LAST_RISER_X) | (cmd.phase == 3), 5, phase)
        index = self.ids, phase
        requested, applied = data.computed_torque.torch, data.applied_torque.torch
        gap = (requested - applied).abs()
        clipped = gap.amax(1) > 0.1
        self.streak = torch.where(live & clipped, 1 + self.streak * (phase == self.last), 0)
        self.last = phase
        lo, hi = data.joint_pos_limits.torch.unbind(2)
        q = data.joint_pos.torch
        excursion = torch.maximum(lo - q, q - hi).clamp_min(0)
        support, force, bodies = task.foot_contacts(env)
        points = audit.sensor.data.contact_pos_w.torch[:, audit.ids, 0]
        arm = points - data.body_com_pos_w.torch[:, bodies]
        velocity = data.body_com_lin_vel_w.torch[:, bodies] + torch.linalg.cross(
            data.body_com_ang_vel_w.torch[:, bodies], arm
        )
        slip = torch.where(support, velocity[:, :, :2].norm(dim=2), 0)
        totals = torch.stack((live, clipped, support.sum(1), slip.sum(1)), dim=1)
        peaks = torch.stack((self.streak, force.norm(dim=2).amax(1), m.delta, requested.abs().amax(1),
                             applied.abs().amax(1)), dim=1)
        joints = torch.stack((gap, data.joint_vel.torch.abs(), excursion), dim=2)
        self.totals[index] += torch.where(live[:, None], totals, 0)
        self.peaks[index] = torch.maximum(self.peaks[index], torch.where(live[:, None], peaks, 0))
        values = torch.where(live[:, None, None], joints, 0)
        self.joint_max[index] = torch.maximum(self.joint_max[index], values)
        self.joint_clips[index] += live[:, None] & (gap > 0.1)

    def summary(self, rows, start, stop):
        total, peak, joint = (t[start:stop].cpu() for t in (self.totals, self.peaks, self.joint_max))
        assert all(t.isfinite().all() for t in (total, peak, joint))
        trials = rows[start:stop]
        for ticks, row in zip(total[:, :, 0].sum(1), trials, strict=True):
            assert abs(float(ticks) * self.dt - row["elapsed_s"]) < self.dt
        phases = {}
        for i, name in enumerate(PHASES):
            present = total[:, i, 0] > 0
            if not present.any():
                continue
            ticks, clips, loads, slip = total[:, i].sum(0).tolist()
            peaks = peak[present, i]
            per_joint = joint[:, i].amax(0)
            phases[name] = dict(
                trials=int(present.sum()), ticks=int(ticks), clip_ticks=int(clips), clipping=clips / ticks,
                p95_longest_clip_ms=float(torch.quantile(peaks[:, 0], 0.95)) * self.dt * 1000,
                max_clip_ms=float(peaks[:, 0].max()) * self.dt * 1000, loaded_samples=int(loads),
                slip_m_s=slip / loads if loads else None, peak_foot_n=float(peaks[:, 1].max()),
                target_delta_rad=float(peaks[:, 2].max()), requested_nm=float(peaks[:, 3].max()),
                applied_nm=float(peaks[:, 4].max()), peak_speed_rad_s=float(per_joint[:, 1].max()),
                excursion_rad=float(per_joint[:, 2].max()), peak_gap_nm_by_joint=per_joint[:, 0].tolist(),
                peak_speed_rad_s_by_joint=per_joint[:, 1].tolist(), excursion_rad_by_joint=per_joint[:, 2].tolist(),
                clip_ticks_by_joint=self.joint_clips[start:stop, i].sum(0).int().tolist(),
            )
        return dict(phases=phases, ends=dict(Counter(",".join(r["end"]) for r in trials)),
                    **{key: sum(r[key] for r in trials)
                       for key in ("standing", "switch", "post_switch_stable", "success")})


def proceed(task, vec, runner, actors, root, out, mode):
    env = vec.unwrapped
    assert mode == "course" and env.cfg.lower_landing_m == 4 and env.cfg.transfer_seconds == 0.06
    assert env.cfg.mission_risers[-1] == 0.15 and task.NUM_RISERS == 14 and env.step_dt == 0.02
    plan = json.loads((root / "plan.json").read_text())
    start = json.loads((root / "inputs.json").read_text())["first_seed"]
    seeds = list(range(start, start + 120))
    motion = env.prep_motion = CourseMotion(task, env, pilot.LIMIT)
    anchor = relay.load_actor(task, runner.alg.actor, root / "walk.pt", env.device)
    result = dict(physics_dt=env.physics_dt, step_dt=env.step_dt, lower_landing_m=env.cfg.lower_landing_m,
                  riser_m=env.cfg.mission_risers[-1], risers=task.NUM_RISERS, ppo_updates=0,
                  joints=env.scene["robot"].joint_names)
    for name in ("walk", "candidate"):
        print("Full course", name, "physics dt", env.physics_dt, flush=True)
        motion.reference = Diagonal(motion, plan["settings"], anchor)
        runner.load(str(root / f"{name}.pt"), map_location=env.device)
        runner.alg.eval_mode()
        samples = Samples(motion)
        env.scene.update = samples.update
        try:
            rows = relay.evaluate(task, vec, actors, seeds, len(env.cfg.mission_risers) - 1)
        finally:
            env.scene.update = samples.original
        assert [row["seed"] for row in rows] == seeds
        result[name] = dict(screen=samples.summary(rows, 0, 20), development=samples.summary(rows, 20, 120),
                            trials=[{k: row[k] for k in ("seed", "yaw_rad_lateral_m", "success", "standing", "switch",
                                                         "post_switch_stable", "end", "complete_risers", "elapsed_s",
                                                         "cruise_m_s", "ascent_m_s")} for row in rows])
        print(name, [result[name][key]["success"] for key in ("screen", "development")], flush=True)
    return result
