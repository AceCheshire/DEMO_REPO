"""Flat-lane blocks at 0.50 m/s for method A. Only the walking actor and its critic are trainable."""
import json
import math
import os
import time

from gait_reference import Diagonal
import prep_gait
import relay
import torch

LIMIT = 8000


def configure(task, cfg):
    # A 12 m lower lane keeps 6 m of cruise clear of acceleration and approach.
    cfg.episode_length_s = 40.0
    cfg.walk_alpha, cfg.walk_lift = 1.0, 0.0
    parent = cfg.commands.base_velocity.class_type

    class LaneCommand(parent):
        def _update_command(self):
            super()._update_command()
            if not self._env.cfg.mission_training:
                return
            x = task.relative_position(self._env)[:, 0]
            # Retain one slower training environment in five. Blend back to nominal before transfer.
            slow = torch.arange(self._env.num_envs, device=x.device).remainder(5) == 0
            cap = 0.50 - 0.10 * slow * ((-x - 3.0) / 1.0).clamp(0, 1)
            self.vel_command_b[:, 0] = self.vel_command_b[:, 0].minimum(cap)

    cfg.commands.base_velocity.class_type = LaneCommand


class Motion(prep_gait.Motion):
    def command(self, walking, obs):
        return self.reference.apply(walking, obs)

    def reset(self):
        super().reset()
        self.toe_off = self.air.clone()
        self.last_toe = self.air.clone()
        self.cruise = self.count.clone()
        self.distance = self.count.clone()
        self.clipping = self.count.clone()
        self.swing_ticks = self.air.clone()
        self.peak = self.air.clone()
        self.recent = self.air.clone()
        self.planted = self.air.bool()
        self.valid_lift = self.air.bool()
        self.advancing = self.air.clone()
        self.clear_steps = self.air.clone()
        self.longest = self.air.clone()
        self.max_z = self.air.clone()
        self.frames = []

    def measure(self, action, live=None):
        cmd, env, data = self.cmd, self.env, self.data
        support, forces, feet = self.task.foot_contacts(env)
        x = self.task.relative_position(env)[:, 0]
        walking = (cmd.phase == 2) & ~cmd.transferred
        active = self.previous & walking
        toe = data.body_pos_w.torch[:, feet]
        if getattr(self, "capture", False):
            self.frames.append((torch.cat((data.body_pos_w.torch[0] - env.scene.env_origins[0],
                                           data.body_quat_w.torch[0]), dim=1),
                                live[0].clone() if live is not None else x.new_tensor(True)))
        clearance = (toe[:, :, 2] - env.scene.env_origins[:, 2:3] - self.task.FOOT_COLLISION_RADIUS_M).clamp_min(0)
        torque = (data.computed_torque.torch - data.applied_torque.torch).abs()
        free = (forces.norm(dim=2) < 5) & active[:, None]
        lifting = self.planted & free
        self.toe_off = torch.where(lifting, self.last_toe, self.toe_off)
        self.last_toe = toe[:, :, 0].clone()
        self.valid_lift = (self.valid_lift | lifting) & active[:, None]
        landed = self.valid_lift & support & (self.swing_ticks > 0)
        advance = (self.last_toe - self.toe_off).clamp_min(0)
        clear = landed & (self.swing_ticks >= 5) & (self.swing_ticks <= 17) & (self.peak >= 0.022)
        tap = landed & (self.swing_ticks < 4)
        placement = (advance / 0.08).clamp_max(1)
        duration = (self.swing_ticks / self.goal_ticks).clamp_max(1)
        height = (self.peak / self.goal_height).clamp_max(1)
        touchdown = landed * (self.swing_ticks <= 17) * placement * duration * height
        self.swing_ticks = torch.where(free, self.swing_ticks + 1, 0)
        self.peak = torch.where(free, self.peak.maximum(clearance), 0)
        self.valid_lift &= free
        self.planted = support & walking[:, None]
        if live is not None:
            mask = live & active & (x >= -10.0) & (x < -4.0) & (cmd.vel_command_b[:, 0] >= 0.475)
            self.cruise += mask * env.step_dt
            self.distance += data.root_lin_vel_w.torch[:, 0] * mask * env.step_dt
            self.clipping += (torque.amax(1) > 0.1) * mask * env.step_dt
            self.advancing += mask[:, None] & clear & (advance >= 0.045)
            self.clear_steps += mask[:, None] & clear
            self.longest = self.longest.maximum(mask[:, None] * self.swing_ticks)
            self.max_z = self.max_z.maximum(mask[:, None] * clearance)
            return super().measure(action, mask)

        # Score support and clearance in the appropriate phase, including the very
        # first front-leg lift. A rapidly tapping foot cannot collect touchdown credit.
        enough_support = support.sum(1) >= 2
        swing = self.valid_lift & (self.swing_ticks <= 12) & enough_support[:, None]
        sustained = ((self.swing_ticks - 1) / (self.goal_ticks - 1)).clamp(0, 1)
        lift = (clearance / self.goal_height).clamp_max(1)
        signal = swing * sustained * lift * placement
        signal += 2 * touchdown * (duration >= 1) * enough_support[:, None]
        self.recent = torch.where(active[:, None], torch.lerp(self.recent, signal, 0.05), 0)
        ref = self.reference
        expected = ref.arc
        loaded = torch.where(ref.swing, free, support).float()
        track = torch.exp(-((clearance - 0.045 * expected) / 0.025).square())
        phase = (loaded + track + 2 * lift * expected * free).mean(1)
        quality = (ref.weight[:, 0] * (4 * phase + 3 * signal.sum(1) + 15 * self.recent.amin(1))
                   * enough_support)

        points = env.scene["contact_forces"].data.contact_pos_w.torch[:, env._tread_foot_ids[0], 0]
        offset = points - data.body_com_pos_w.torch[:, feet]
        velocity = data.body_com_lin_vel_w.torch[:, feet] + torch.linalg.cross(
            data.body_com_ang_vel_w.torch[:, feet], offset
        )
        slip = torch.where(support, velocity[:, :, :2].norm(dim=2), 0).sum(1) / support.sum(1).clamp_min(1)
        vx, _, vz = data.root_lin_vel_w.torch.unbind(1)
        requested = cmd.vel_command_b[:, 0]
        speed_error = ((vx - requested) / 0.12).square().clamp_max(4)
        omega = data.root_ang_vel_b.torch[:, :2]
        shake = (0.5 * omega.square().sum(1) + 1.2 * (omega - self.omega).square().sum(1)
                 + 0.045 * (data.joint_vel.torch - self.dq).square().mean(1)
                 + 11 * ((action - self.action) * self.scale).square().mean(1) + 20 * vz.square())
        self.previous = walking.clone()
        self.omega, self.dq, self.action = omega.clone(), data.joint_vel.torch.clone(), action.clone()
        costs = (4.0 * speed_error + 1.2 * torch.log1p(torque.mean(1)) + 15 * slip.clamp_max(0.6)
                 + 5 * torch.log1p(shake / 4) + 3.0 * (~enough_support)
                 + 3.0 * (tap & (duration < 1)).float().sum(1) + 2 * (self.swing_ticks > 12).float().sum(1))
        return env.step_dt * active * (self.balance_weight * quality * (vx / 0.40).clamp(0, 1) - costs)

    def trial(self, i):
        values = super().trial(i)
        duration = float(self.cruise[i])
        values["legacy_strides_fr_fl_rr_rl"] = values["strides_fr_fl_rr_rl"]
        values["strides_fr_fl_rr_rl"] = self.clear_steps[i].int().tolist()
        return dict(values, advancing_fr_fl_rr_rl=self.advancing[i].int().tolist(),
                    max_air_ticks=self.longest[i].int().tolist(), max_height_mm=(self.max_z[i] * 1000).tolist(),
                    lane_seconds=duration, lane_m=float(self.distance[i]),
                    clip_fraction_50hz=float(self.clipping[i]) / max(0.02, duration))


def update(vec, runner, actors, env, motion, out, plan):
    """Use the inherited PPO with advantages gated by the walking actor's contribution."""
    alg = runner.alg
    env.cfg.mission_training, env.cfg.mission_testing = True, False
    relay.terrain(env, 0)
    obs, _ = vec.reset()
    cmd = motion.cmd
    motion.reset()
    alg.train_mode()
    start, block, rate = plan["spent"], plan["count"], plan["rate"]
    assert 0 < block <= LIMIT - start
    alg.learning_rate = rate
    for group in alg.optimizer.param_groups:
        group["lr"] = rate
    assert runner.cfg["num_steps_per_env"] == 24
    assert all(not p.requires_grad for f in (actors[0], actors[2]) for p in f.parameters())
    started = time.monotonic()
    terms = {k: 0 for k in env.termination_manager.active_terms}
    count = skipped = 0
    history = []
    print(f"Stage A prep initialized. Frozen recovery and stair. Target +{block} PPO.", flush=True)
    while count < block and time.time() < float(os.environ["D1_STOP_EPOCH"]) - 20:
        with torch.no_grad():
            weights = []
            for _ in range(24):
                weights.append(((1 - cmd.share) * (cmd.phase == 2)).clone())
                sample = alg.act(obs)
                action = relay.control(cmd, obs, *actors, sample=sample, prep=True)
                gait = motion.measure(action)
                obs, rewards, done, extras = vec.step(action)
                rewards += gait.reshape_as(rewards)
                if not torch.isfinite(rewards).all() or not all(torch.isfinite(t).all() for t in obs.values()):
                    raise RuntimeError("Nonfinite rollout")
                alg.process_env_step(obs, rewards, done, extras)
                if done.any():
                    for key in terms:
                        terms[key] += int(env.termination_manager.get_term(key).sum())
            weight = torch.stack(weights).unsqueeze(-1)
            if weight.sum() < 1:
                alg.storage.clear()
                skipped += 1
                if skipped > 150:
                    raise RuntimeError("No controllable samples")
                continue
            alg.compute_returns(obs)
            adv = alg.storage.advantages
            mean = (adv * weight).sum() / weight.sum()
            var = ((adv - mean).square() * weight).sum() / weight.sum()
            adv.copy_(weight * (adv - mean) / (var.sqrt() + 1e-6))
        loss = {key: float(value) for key, value in alg.update().items()}
        if not all(math.isfinite(value) for value in loss.values()):
            raise RuntimeError("Nonfinite PPO loss")
        count += 1
        runner.current_learning_iteration = start + count - 1
        history.append(dict(updates=start + count, loss=loss, effective_samples=float(weight.sum()),
                            seconds=time.monotonic() - started))
        if count == 1 or count % 25 == 0:
            free, total = torch.cuda.mem_get_info()
            used = (total - free) // 2**20
            history[-1]["device_used_mib"] = used
            print(f"Stage A prep PPO {start + count}/{LIMIT}, review at {start + block}, "
                  f"{env.num_envs} envs, {used} MiB used, losses {loss}", flush=True)
    assert count > 0
    result = dict(updates=count, prep_limit=LIMIT, skipped_rollouts=skipped, termination_counts=terms,
                  history=history, rate=rate, start=start, cumulative=start + count, plan=plan, seed=42,
                  exploration_seed=42 + start, command_m_s=0.50, lower_landing_m=12.0, num_envs=env.num_envs)
    relay.save(out / "progress.json", result)
    return count


@torch.no_grad()
def check_reward(vec, runner, actors, motion, plan):
    """Exercise all revised reward terms at nominal timing with no optimizer updates."""
    env = vec.unwrapped
    runner.alg.eval_mode()
    env.cfg.mission_training, env.cfg.mission_testing = True, False
    torch.manual_seed(42 + plan["spent"])
    obs, _ = vec.reset()
    motion.reset()
    samples = 0
    total = 0.0
    cmd = motion.cmd
    for _ in range(550):
        action = relay.control(cmd, obs, *actors)
        reward = motion.measure(action)
        assert reward.shape == (env.num_envs,) and torch.isfinite(reward).all()
        assert (reward[cmd.phase != 2] == 0).all()
        total += float(reward.sum())
        samples += int((cmd.phase == 2).sum())
        obs, _, _, _ = vec.step(action)
    assert samples > 0 and runner.current_learning_iteration == plan["parent_spent"] - 1
    return dict(plan=plan, active_samples=samples, mean_extra_reward=total / samples, ppo_updates=0)


def save_replay(motion, out):
    import numpy as np
    frames, live = zip(*motion.frames)
    poses = torch.stack(frames)[torch.stack(live).bool()].cpu().numpy()
    assert len(poses) > 0 and np.isfinite(poses).all()
    np.savez_compressed(out / "poses.npz", poses=poses, names=motion.env.scene["robot"].body_names)


def proceed(task, vec, runner, actors, root, out, mode):
    env = vec.unwrapped
    motion = env.prep_motion = Motion(task, env, LIMIT)
    plan = json.loads((root / "plan.json").read_text())
    motion.balance_weight = plan["balance_weight"]
    motion.goal_ticks = plan["goal_ticks"]
    motion.goal_height = plan["goal_mm"] / 1000
    assert env.cfg.transfer_seconds == 0.06 and env.cfg.lower_landing_m == 12.0
    assert relay.digest(root / "walk.pt") == plan["anchor"]
    anchor = relay.load_actor(task, runner.alg.actor, root / "walk.pt", env.device)
    motion.reference = Diagonal(motion, plan["settings"], anchor)
    if mode == "review":
        stats = {}
        for name in ("walk", "candidate"):
            motion.capture = name == "candidate"
            runner.load(str(root / f"{name}.pt"), map_location=env.device)
            runner.alg.eval_mode()
            rows = relay.evaluate(task, vec, actors, list(range(plan["seed"], plan["seed"] + 20)), 0)
            stats[name] = prep_gait.summary(rows)
            relay.save(out / f"{name}.json", dict(stats=stats[name], trials=rows))
            print("Lane review", name, stats[name], flush=True)
        save_replay(motion, out)
        return stats
    assert mode == "baseline" or (mode == "train" and os.environ["D1_METHOD"] == "A")
    source = root / ("candidate.pt" if (root / "candidate.pt").exists() else "walk.pt")
    parent = runner.load(str(source), map_location=env.device)
    assert parent["workflow"] == "stair_prep" and runner.alg.optimizer.state
    assert relay.digest(source) == plan["source"]
    assert runner.current_learning_iteration == parent["new_updates"] - 1
    assert parent["new_updates"] == plan["parent_spent"]
    if source.name == "walk.pt":
        assert parent["imported_updates"] + parent["lineage_updates"] == plan["imported_updates"]
    else:
        assert parent["plan"]["revision"] == plan["revision"] and parent["source_sha256"] == plan["anchor"]
    if mode == "baseline":
        check = check_reward(vec, runner, actors, motion, plan)
        rows = relay.evaluate(task, vec, actors, list(range(plan["seed"], plan["seed"] + 20)), 0)
        check["handoff"] = prep_gait.summary(rows)
        check["advancing"] = sum(r["success"] and min(r["walk"]["advancing_fr_fl_rr_rl"]) >= 1
                                 and r["walk"]["lane_m"] >= 5 and r["walk"]["lane_seconds"] >= 3 for r in rows)
        relay.save(out / "candidate.json", dict(stats=check["handoff"], trials=rows))
        print("Before optimization", check["handoff"], "advancing", check["advancing"], flush=True)
        return check
    # Keep Adam moments, but count only PPO steps in the new campaign.
    lineage = 0 if source.name == "walk.pt" else parent["lineage_updates"]
    runner.current_learning_iteration = plan["spent"] - 1
    torch.manual_seed(42 + plan["spent"])
    count = update(vec, runner, actors, env, motion, out, plan)
    info = dict(workflow="stair_prep", method="A", new_updates=plan["spent"] + count,
                imported_updates=plan["imported_updates"], lineage_updates=lineage + count,
                parent_sha256=relay.digest(source), block_updates=count, plan=plan,
                parameters=relay.settings(env.cfg), deployment_ready=False, stage="lane-0.50",
                frozen_stair_sha256=relay.digest(root / "climb.pt"), source_sha256=relay.digest(root / "walk.pt"),
                frozen_recovery_sha256=relay.digest(root / "stand.pt"), selected=False)
    path = out / "latest.pt"
    runner.save(str(path), infos=info)
    task.validate_checkpoint(torch.load(path, weights_only=True, map_location="cpu"))
    return dict(info, sha256=relay.digest(path))
