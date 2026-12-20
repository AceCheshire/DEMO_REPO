"""Fast A stair PPO. One continuous belly-down start, fixed approach, learned ascent and landing."""
import json
import math
import os
import statistics
import time

import torch

import course
import pilot
import relay
from gait_reference import Diagonal


class FlightMotion(course.CourseMotion):
    def measure(self, action, live=None):
        super().measure(action, live)
        if live is not None and self.capture:
            pose = torch.cat((self.data.body_pos_w.torch[0] - self.env.scene.env_origins[0],
                              self.data.body_quat_w.torch[0]), dim=1)
            self.frames.append((pose, live[0].clone()))

    def physics(self, dt):
        self.original(dt=dt)
        if self.ticks >= 4:
            return
        assert dt == .005
        gap = (self.data.computed_torque.torch - self.data.applied_torque.torch).abs().amax(1)
        excess = (self.data.joint_vel.torch.abs().amax(1) - 21.).clamp(0., 12.)
        self.cost += dt * (torch.log1p(gap) + 2 * (gap > .1) + .10 * excess.square())
        self.ticks += 1


def evaluate(task, vec, policies, motion, plan, out, capture):
    """Run both policies on 20 identical starts in the same scene. Freeze the entire approach."""
    env = vec.unwrapped
    seeds = list(range(plan["seed"], plan["seed"] + 20))
    rise, walk, climb, reference = policies
    first = (torch.arange(env.num_envs, device=env.device) < 20)[:, None]

    def paired(obs):
        return torch.where(first, climb(obs), reference(obs))

    motion.capture = capture
    samples = course.Samples(motion)
    env.scene.update = samples.update
    try:
        rows = relay.evaluate(task, vec, (rise, walk, paired), seeds * 2, len(env.cfg.mission_risers) - 1)
    finally:
        env.scene.update = samples.original
    assert len(rows) == 40
    stats = {}
    for name, offset in (("candidate", 0), ("walk", 20)):
        group = rows[offset:offset + 20]
        for row, ref in zip(group, rows[:20], strict=True):
            assert row["seed"] == ref["seed"] and row["yaw_rad_lateral_m"] == ref["yaw_rad_lateral_m"]
            row["success"] = row["success"] and row["complete_risers"] == 14
        s = stats[name] = samples.summary(rows, offset, offset + 20)
        speeds = [t["ascent_m_s"] for t in group if t["success"] and t["ascent_m_s"] is not None]
        s["speed"] = statistics.median(speeds) if speeds else None
        s["full_support"] = sum(min(t["loaded_level_per_foot"]) == 14 for t in group)
        phases = list(s["phases"].values())
        assert max(p["applied_nm"] for p in phases) <= 33.5001
        s["clipping"] = sum(p["clip_ticks"] for p in phases) / sum(p["ticks"] for p in phases)
        moving = [s["phases"][p] for p in course.PHASES[2:] if p in s["phases"]]
        s["peak"] = max(p["peak_speed_rad_s"] for p in moving)
        s["slip"] = sum((p["slip_m_s"] or 0) * p["loaded_samples"] for p in moving) / max(
            1, sum(p["loaded_samples"] for p in moving))
        relay.save(out / f"{name}.json", dict(stats=s, trials=group, riser_m=.15))
        print("Stair review", name, s["success"], s["post_switch_stable"], s["speed"], s["peak"], flush=True)
    if capture:
        pilot.save_replay(motion, out)
    return stats


def optimize(task, vec, runner, actors, motion, plan, out, probe):
    env, alg, cmd = vec.unwrapped, runner.alg, motion.cmd
    env.cfg.mission_training, env.cfg.mission_testing = True, False
    relay.terrain(env, len(env.cfg.mission_risers) - 1)
    alg.train_mode()
    assert runner.cfg["num_steps_per_env"] == 24 and alg.optimizer.state
    assert all(not p.requires_grad for f in actors[:2] for p in f.parameters())
    alg.learning_rate = plan["rate"]
    for group in alg.optimizer.param_groups:
        group["lr"] = plan["rate"]
    obs, _ = vec.reset()
    motion.reset()
    start, count = plan["spent"], plan["count"]
    assert 8000 <= start < start + count <= 12000 and count <= 100
    ends = {k: 0 for k in env.termination_manager.active_terms}
    history, skipped = [], 0
    since = time.monotonic()
    print("Stage A stair initialized", plan, flush=True)
    while len(history) < count and (probe or time.time() < int(os.environ["D1_STOP_EPOCH"]) - 25):
        with torch.no_grad():
            weights = []
            for _ in range(24):
                brake = relay.landing_blend(env)
                credit = cmd.share * (cmd.phase == 2) * (1 - brake)
                weights.append(credit)
                sampled = alg.act(obs)
                act = relay.control(cmd, obs, *actors, sample=sampled, brake=brake)
                motion.measure(act)
                motion.ticks = 0
                motion.cost = env.step_dt * .15 * motion.delta.square()
                obs, reward, done, extra = vec.step(act)
                assert motion.ticks == 4
                reward = reward - (credit * motion.cost * plan["penalty"]).reshape_as(reward)
                assert torch.isfinite(reward).all() and all(torch.isfinite(x).all() for x in obs.values())
                alg.process_env_step(obs, reward, done, extra)
                if done.any():
                    for key in ends:
                        ends[key] += int(env.termination_manager.get_term(key).sum())
            w = torch.stack(weights).unsqueeze(-1)
            n = float(w.sum())
            if n < (1000 if probe else 1):
                alg.storage.clear()
                skipped += 1
                assert skipped < 160, "No usable stair samples"
                continue
            alg.compute_returns(obs)
            a = alg.storage.advantages
            assert a.shape == w.shape and torch.isfinite(a).all()
            center = (a * w).sum() / n
            scale = ((a - center).square() * w).sum().div(n).sqrt().clamp_min(1e-6)
            a.copy_((a - center) * w / scale)
            if probe:
                assert a.abs().sum() > 0 and (a[w == 0] == 0).all()
                alg.storage.clear()
                return dict(ppo_updates=0, effective_samples=n, termination_counts=ends)
        loss = {key: float(value) for key, value in alg.update().items()}
        assert all(math.isfinite(v) for v in loss.values())
        step = start + len(history) + 1
        runner.current_learning_iteration = step - 1
        history.append(dict(updates=step, loss=loss, effective_samples=n, seconds=time.monotonic() - since))
        if len(history) == 1 or step % 10 == 0:
            free, total = torch.cuda.mem_get_info()
            used = (total - free) // 2**20
            history[-1]["device_used_mib"] = used
            print(f"Stage A stair PPO {step}/12000, review at {start + count}, "
                  f"{env.num_envs} envs, {used} MiB used, losses {loss}", flush=True)
    assert history
    relay.save(out / "progress.json", dict(plan=plan, start=start, cumulative=start + len(history),
               updates=len(history), num_envs=env.num_envs, history=history, skipped_rollouts=skipped,
               termination_counts=ends, deployment_ready=False, exploration_seed=42 + start))
    return len(history)


def proceed(task, vec, runner, actors, root, out, mode):
    env = vec.unwrapped
    assert not task.IS_PREP and env.step_dt == .02 and env.physics_dt == .005
    assert env.cfg.lower_landing_m == 4. and env.cfg.transfer_seconds == .06
    assert env.cfg.mission_risers[-1] == .15 and task.NUM_RISERS == 14 and env.cfg.step_speed == .50
    plan = json.loads((root / "plan.json").read_text())
    assert plan["stage"] == "ascent" and relay.digest(root / "approach.pt") == plan["walk_sha256"]
    assert relay.digest(root / "walk.pt") == plan["anchor"] and relay.digest(root / "climb.pt") == plan["climb"]
    rise, climb, reference = actors
    walk = relay.load_actor(task, climb, root / "approach.pt", env.device)
    anchor = relay.load_actor(task, climb, root / "walk.pt", env.device)
    motion = env.prep_motion = FlightMotion(task, env, 12000)
    motion.reference = Diagonal(motion, plan["settings"], anchor)
    motion.capture = False
    src = root / ("candidate.pt" if (root / "candidate.pt").exists() else "climb.pt")
    parent = runner.load(str(src), map_location=env.device)
    assert parent["workflow"] == "stair" and runner.alg.optimizer.state
    policies = rise, walk, climb, reference
    if mode == "review":
        runner.alg.eval_mode()
        return evaluate(task, vec, policies, motion, plan, out, True)
    assert relay.digest(src) == plan["source"]
    assert runner.current_learning_iteration + 1 == plan["parent_spent"]
    assert mode == "flight_check" or (os.environ["D1_METHOD"] == "A" and env.num_envs == 512)
    torch.manual_seed(42 + plan["spent"])
    motion.original, motion.ticks = env.scene.update, 4
    env.scene.update = motion.physics
    try:
        result = optimize(task, vec, runner, policies[:3], motion, plan, out, mode == "flight_check")
    finally:
        env.scene.update = motion.original
    if mode == "flight_check":
        runner.alg.eval_mode()
        motion.reference = Diagonal(motion, plan["settings"], anchor)
        return dict(result, comparison=evaluate(task, vec, policies, motion, plan, out, False))
    total = plan["spent"] + result
    info = dict(workflow="stair", method="A", new_updates=total, plan=plan, block_updates=result,
                stage="ascent", stair_updates=total-8000, source_sha256=plan["climb"],
                frozen_walk_sha256=plan["walk_sha256"], frozen_recovery_sha256=relay.digest(root / "stand.pt"),
                parent_sha256=relay.digest(src), parameters=relay.settings(env.cfg), deployment_ready=False)
    path = out / "latest.pt"
    runner.save(str(path), infos=info)
    task.validate_checkpoint(torch.load(path, weights_only=True, map_location="cpu"))
    return dict(info, sha256=relay.digest(path))
