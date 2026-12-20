"""Adaptive D1 experiments. The two workflows share a single episode and keep separate PPO budgets."""
import argparse
import hashlib
import json
import os
import random
import sys
import time
from copy import deepcopy
from pathlib import Path

BASE = Path(__file__).resolve().parent
ARCHIVE = BASE.parent / "standup"
LIMIT = 20_000
ASCENT = "ascent"
STAIR_SOURCE = BASE / "stair/runs/relay/best.pt"
STAIR_DIGEST = "13ea754681cd0cff7c5bb73b90adb7c5871afc7e27fd4b230ce1421adba81c28"
PREP_DIGEST = "f2d32e4791d1c5057aeba4a36111f2102ae52250fc8b69ea15a2d23474a95c03"
RECOVERY = ARCHIVE / "stair_prep/runs/main-9f-v9/stage-04/policy.pt"
WALK = ARCHIVE / "stair_prep/runs/main-9f-v9-arrival-resumed-20k/stage-07/policy.pt"
CLIMB = ARCHIVE / "stair/runs/main-9f-v9-step-20k/stage-07/policy.pt"
HASHES = {
    RECOVERY: "52730f3e17fff4a9152cbe81872bf027fb733b50258fdc3e1c09428d7e3966e2",
    WALK: "10f6b4124115ba3faa1c0e93f7f99a37bde330ed16e65409b4c9a218ed67de12",
    CLIMB: "9d55496995e6b8ba372560ab03396e16f3afc3d0db8766d7b5d30f4796ced1e6",
}
KNOBS = ("acceleration", "transfer_seconds", "step_speed", "lead", "plan_speed", "clearance", "assist")
GATES = ("near", "valid", "two_other_loaded", "three_other_loaded", "free_or_blocked_or_slow",
         "speed_ok", "cooldown_ok", "eligible")
BLENDS = (0.0, 0.06, 0.10)


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def configure(task):
    os.chdir(task.ROOT)
    sys.path.insert(0, str(task.ROBOT_LAB))
    for var, folder in {
        "TMPDIR": "tmp", "XDG_CACHE_HOME": "cache", "XDG_CONFIG_HOME": "config", "XDG_DATA_HOME": "data",
        "CUDA_CACHE_PATH": "cache/cuda", "WARP_CACHE_PATH": "cache/warp", "NUMBA_CACHE_DIR": "cache/numba",
        "TORCH_HOME": "cache/torch", "MPLCONFIGDIR": "cache/matplotlib", "TORCHINDUCTOR_CACHE_DIR": "cache/inductor",
        "TRITON_CACHE_DIR": "cache/triton", "XDG_STATE_HOME": "state",
    }.items():
        target = task.RUNTIME / folder
        target.mkdir(parents=True, exist_ok=True)
        os.environ[var] = str(target)
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    task.verify_common_assets()
    for path, expected in HASHES.items():
        if digest(path) != expected:
            raise ValueError(f"Archive hash mismatch at {path}")


def main(task):
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["train", "smoke", "demo", "audit", "resume"])
    parser.add_argument("--review-step", action="store_true", help="Re-score the new step planner before resuming")
    parser.add_argument("--review-gait", action="store_true", help="Compare swing guidance on matched starts")
    parser.add_argument("--review-walk", action="store_true", help="Compare prep walking control on matched starts")
    parser.add_argument("--run", default="relay")
    parser.add_argument("--resume-sha256")
    args = parser.parse_args()
    if args.run == ASCENT and args.mode not in {"train", "resume", "demo"}:
        parser.error("Use train, resume or demo for an ascent continuation")
    gait_run = args.run == ASCENT and task.IS_PREP
    if args.review_walk and (args.mode != "resume" or not gait_run):
        parser.error("Walking comparisons require a reviewed prep ascent checkpoint")
    if Path(args.run).name != args.run or args.run in {"", ".", ".."}:
        parser.error("Use a simple run name")
    configure(task)
    import torch
    from isaaclab.app import launch_simulation

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA required")
    args.seed, args.num_envs = 42, 1 if args.mode == "demo" else 128
    args.speed, args.lower_landing_m, args.device, args.iterations = 0.5, 4.0, "cuda:0", LIMIT
    out = task.ROOT / "runs" / args.run
    if args.mode == "smoke":
        out = task.RUNTIME / "preflight"
    if args.mode in {"train", "smoke"}:
        out.mkdir(parents=True, exist_ok=args.mode == "smoke")
    elif not out.is_dir():
        parser.error("Missing run directory")
    if args.mode == "resume" and ((task.IS_PREP and not gait_run) or not args.resume_sha256):
        parser.error("Resume from a reviewed checkpoint with --resume-sha256")
    if (args.review_step or args.review_gait) and (args.mode != "resume" or task.IS_PREP):
        parser.error("Controller comparisons require a saved stair training boundary")
    torch.set_num_threads(2)
    if gait_run:
        import prep_gait

        args.iterations = prep_gait.budget(task)
    cfg, agent, model = task.build_configs(args, out)
    launch = dict(physics="isaacsim_physx", device=args.device, headless=args.mode != "demo",
                  visualizer=["kit"] if args.mode == "demo" else [], enable_cameras=False,
                  kit_args="--portable-root .runtime/kit")
    with launch_simulation(cfg, launch):
        from isaaclab.envs import ManagerBasedRLEnv
        from isaaclab.sim.utils.stage import get_current_stage
        from isaaclab_rl.rsl_rl import RslRlVecEnvWrapper, create_rsl_rl_runner
        from stair_assets import apply_stair_materials

        env = ManagerBasedRLEnv(cfg=cfg)
        try:
            task.validate_spawn(env, model)
            vec = RslRlVecEnvWrapper(env, clip_actions=agent.clip_actions)
            dims = env.observation_manager.group_obs_dim
            if dims["policy"] != (45,) or dims["critic"] != (235,) or env.action_manager.total_action_dim != 12:
                raise ValueError("Unexpected policy interfaces")
            appearance = apply_stair_materials(
                get_current_stage(), "/World/ground/terrain/mesh", task.WORKSPACE / "stair1.jpeg",
                env.scene.terrain.terrain_origins[0, :, 1].cpu().numpy(), cfg.mission_risers,
            )
            expected = 4 * task.NUM_RISERS * cfg.scene.terrain.terrain_generator.num_cols * len(cfg.mission_risers)
            if appearance["textured_riser_triangles"] != expected or appearance["rail_triangles"] == 0:
                raise RuntimeError(str(appearance))
            if args.mode != "demo":
                terrain(env, len(cfg.mission_risers) - 1)
                smoke = task.smoke_rollout(vec)
                smoke.update(appearance=appearance, model=model, interfaces=[45, 235, 12], deployment_ready=False)
                destination = out / "smoke.json" if args.mode in {"train", "smoke"} else (
                    task.RUNTIME / f"{args.mode}-smoke.json"
                )
                save(destination, smoke)
                print("PhysX preflight passed", smoke["termination_counts"], flush=True)
                if args.mode == "smoke":
                    return
            runner = create_rsl_rl_runner(vec, agent, log_dir=None)
            if gait_run:
                prep_gait.experiment(task, args, out, runner, vec)
            else:
                experiment(task, args, out, runner, vec)
        finally:
            env.close()


def terrain(env, row):
    ground = env.scene.terrain
    ground.terrain_levels[:] = row
    ground.env_origins[:] = ground.terrain_origins[ground.terrain_levels, ground.terrain_types]


def load_actor(task, actor, path, device):
    import torch

    saved = torch.load(path, map_location=device, weights_only=True)
    task.validate_checkpoint(saved)
    frozen = deepcopy(actor)
    frozen.load_state_dict(saved["actor_state_dict"])
    return frozen.eval().requires_grad_(False)


def landing_blend(env):
    """Ease into the frozen stand controller on the landing. Release the blend if progress stalls."""
    import torch

    data = env.scene["robot"].data
    x = data.root_pos_w.torch[:, 0] - env.scene.env_origins[:, 0]
    distance = torch.as_tensor(env.cfg.brake_distance, device=env.device)
    remaining = env.cfg.mission_finish_x - x
    ramp = (1 - remaining / distance.clamp_min(0.001)).clamp(0, 1)
    moving = ((data.root_lin_vel_w.torch[:, 0] - 0.18) / 0.38).clamp(0, 1)
    return 0.80 * ramp * moving * (distance > 0)


def control(cmd, obs, stand, walk, stair, sample=None, prep=False, brake=None):
    import torch

    walking = sample if prep and sample is not None else walk(obs)
    if hasattr(cmd._env, "prep_motion"):
        walking = cmd._env.prep_motion.command(walking)
    climbing = sample if not prep and sample is not None else stair(obs)
    motion = torch.lerp(walking, climbing, cmd.share[:, None])
    standing = stand(obs)
    if hasattr(cmd._env.cfg, "brake_distance"):
        if brake is None:
            brake = landing_blend(cmd._env)
        motion = torch.lerp(motion, standing, brake[:, None])
    return torch.where((cmd.phase == 2)[:, None], motion, standing)


def offsets(seeds, count, device):
    import torch

    # Each trial has an independent generator for its physical initial yaw and lateral displacement.
    values = []
    for seed in seeds:
        rng = random.Random(seed)
        values.append((rng.uniform(-0.15, 0.15), rng.uniform(-0.08, 0.08)))
    return torch.tensor(values + [(0, 0)] * (count - len(values)), device=device, dtype=torch.float32)


def evaluate(task, vec, actors, seeds, row, demo=False, compare=False):
    import torch

    env = vec.unwrapped
    env.cfg.mission_training = False
    env.cfg.mission_testing = True
    env.trial_offsets = offsets(seeds, env.num_envs, env.device)
    terrain(env, row)
    obs, _ = vec.reset()
    cmd = task.mission(env)
    robot = env.scene["robot"]
    n = len(seeds)
    audit = task.GaitMetrics(env)
    env._gait_audit = audit
    motion = getattr(env, "prep_motion", None)
    if motion is not None:
        motion.reset()
    live = audit.active
    live[n:] = False
    zeros = cmd.stop_time.new_zeros
    stood, switched, stable = (live.clone().zero_() for _ in range(3))
    peak = task.relative_position(env)[:, 0].clone()
    peak_feet = zeros((env.num_envs, 4))
    peak_riser = zeros(env.num_envs)
    v_sum, ticks, climb_sum, climb_ticks, max_jump, max_tilt = (zeros(env.num_envs) for _ in range(6))
    gate_ticks = zeros((env.num_envs, 4, len(GATES)))
    overlap_ticks = zeros(env.num_envs)
    transfer_ticks = zeros((env.num_envs, 6))
    endings = {name: torch.zeros_like(live) for name in env.termination_manager.active_terms}
    elapsed = zeros(env.num_envs)
    start_stand, switch_x = zeros(env.num_envs), zeros(env.num_envs)
    samples = []
    joint_ids = [robot.joint_names.index(name) for name in task.JOINT_NAMES]
    previous_q = robot.data.joint_pos.torch[:, joint_ids].clone()
    scale = zeros(12) + 0.25
    scale[::3] = 0.125
    if demo:
        print("Starting continuous D1 playback", flush=True)
    with torch.no_grad():
        for _ in range(env.max_episode_length + 1):
            x = task.relative_position(env)[:, 0]
            velocity = robot.data.root_lin_vel_w.torch[:, 0]
            start_stand[:] = torch.where(live & ~stood & cmd.standing_confirmed, elapsed, start_stand)
            switch_x[:] = torch.where(live & ~switched & cmd.transferred, x, switch_x)
            stood |= live & cmd.standing_confirmed
            switched |= live & cmd.transferred
            awaiting_entry = live & switched & ~stable
            stable |= live & cmd.entry_confirmed
            peak = torch.where(live, peak.maximum(x), peak)
            peak_feet = torch.where(live[:, None], peak_feet.maximum(cmd.foot_level), peak_feet)
            peak_riser = torch.where(live, peak_riser.maximum(cmd.risers_passed), peak_riser)
            cruise = live & (cmd.vel_command_b[:, 0] >= 0.475) & (x < -0.80)
            v_sum += velocity * cruise
            ticks += cruise
            climbing = live & (x >= 0) & (x < task.LAST_RISER_X)
            climb_sum += velocity * climbing
            climb_ticks += climbing
            actions = control(cmd, obs, *actors)
            if motion is not None:
                motion.measure(actions, live)
            transfer = live & switched & ~stable
            delta = ((actions - env.action_manager.action) * scale).abs().amax(dim=1)
            if compare:
                # Matched 25-command windows. Contact-point speed includes rotation about the foot COM.
                support, _, feet = task.foot_contacts(env)
                points = audit.sensor.data.contact_pos_w.torch[:, audit.ids, 0]
                offset = points - robot.data.body_com_pos_w.torch[:, feet]
                v = robot.data.body_com_lin_vel_w.torch[:, feet] + torch.linalg.cross(
                    robot.data.body_com_ang_vel_w.torch[:, feet], offset
                )
                slip = torch.where(support, v[:, :, :2].norm(dim=2), 0)
                q = robot.data.joint_pos.torch[:, joint_ids]
                change = (q - previous_q).abs().amax(1)
                previous_q = q.clone()
                joint = ((actions - env.action_manager.action) * scale).abs().argmax(1)
                samples.append(torch.stack((live, switched, delta, joint, change, slip.sum(1), support.sum(1)), 1)
                               [:n].clone())
            max_jump = max_jump.maximum(delta * transfer)
            tilt = torch.acos((-robot.data.projected_gravity_b.torch[:, 2]).clamp(-1, 1))
            max_tilt = max_tilt.maximum(tilt * transfer)
            if not task.IS_PREP:
                after = (env.episode_length_buf.float() * env.step_dt
                         >= cmd.switch_time + env.cfg.transfer_seconds + env.step_dt - 1e-5)
                checking = awaiting_entry & after & (x < -0.20)
                low = task.relative_base_height(env) < 0.25
                transfer_ticks[:, :5] += torch.stack((
                    checking, checking & (velocity < 0.325), checking & (velocity > 0.675),
                    checking & (tilt >= 0.25), checking & low,
                ), 1)
                transfer_ticks[:, 5] = transfer_ticks[:, 5].maximum(cmd.walk_time / env.step_dt * checking)
            near = live & cmd.entry_confirmed & (x >= -0.45) & (x <= task.LAST_RISER_X)
            obs, reward, done, _ = vec.step(actions)
            if not torch.isfinite(reward).all() or not torch.isfinite(obs["policy"]).all():
                raise ValueError("Nonfinite evaluation")
            if not task.IS_PREP:
                planner = env._stair_step_plan
                gate_ticks += planner.gates * near[:, None, None]
                overlap_ticks += near & planner.active & planner.rear.active
            elapsed += live * env.step_dt
            for key, ended in endings.items():
                ended |= live & env.termination_manager.get_term(key)
            live &= ~done.bool()
            if not live.any():
                break
    env._gait_audit = None
    if live.any():
        raise RuntimeError("An evaluation attempt did not terminate")
    rows = []
    if compare:
        series = torch.stack(samples).cpu()
    for i, seed in enumerate(seeds):
        reasons = [key for key, flags in endings.items() if flags[i]]
        feet = peak_feet[i].int().tolist()
        result = {
            "seed": seed, "yaw_rad_lateral_m": env.trial_offsets[i].tolist(), "end": reasons,
            "success": reasons == ["landing_reached"] and bool(stable[i]) and not audit.body_support_ticks[i].item(),
            "standing": bool(stood[i]), "switch": bool(switched[i]), "post_switch_stable": bool(stable[i]),
            "standing_time_s": start_stand[i].item() if stood[i] else None,
            "switch_x_m": switch_x[i].item() if switched[i] else None, "peak_x_m": peak[i].item(),
            "max_transfer_target_change_rad": max_jump[i].item(), "max_transfer_tilt_rad": max_tilt[i].item(),
            "elapsed_s": elapsed[i].item(), "cruise_m_s": (v_sum[i] / ticks[i]).item() if ticks[i] else None,
            "ascent_m_s": (climb_sum[i] / climb_ticks[i]).item() if climb_ticks[i] else None,
            "loaded_level_per_foot": feet, "base_risers": int(peak_riser[i]),
            "complete_risers": min(min(feet), int(peak_riser[i])),
            "gait": audit.episode(i),
        }
        if motion is not None:
            result["walk"] = motion.trial(i)
        if not task.IS_PREP:
            result["planner_gate_ticks"] = dict(zip(GATES, gate_ticks[i].T.int().tolist()))
            result["diagonal_overlap_ticks"] = int(overlap_ticks[i])
            result["handoff_ticks"] = dict(zip(
                ("sampled", "too_slow", "too_fast", "tilted", "low", "longest_stable_run"),
                transfer_ticks[i].round().int().tolist(),
            ))
        if compare and switched[i]:
            trace = series[:, i]
            at = int(trace[:, 1].argmax())
            result["switch_tick_change_rad"] = float(trace[at, 2])
            result["switch_tick_joint"] = task.JOINT_NAMES[int(trace[at, 3])]
            for name, first in (("before", at - 25), ("after", at)):
                window = trace[first:first + 25]
                window = window[window[:, 0].bool()]
                loads = window[:, 6].sum().item()
                result[name] = dict(
                    samples=len(window), peak_target_delta_rad=window[:, 2].max().item(),
                    peak_measured_delta_rad=window[:, 4].max().item(),
                    mean_loaded_contact_slip_m_s=window[:, 5].sum().item() / loads if loads else None,
                )
        rows.append(result)
    return rows


def ascent_levels(cmd):
    return cmd.foot_level.amin(1).minimum(cmd.risers_passed), cmd.foot_level[:, 2:].sum(1)


def ascent_reward(env, cmd, before, dones):
    """Additional per-transition credit. Counters are monotone within a live episode and restart at zero."""
    import torch

    complete, hind = ascent_levels(cmd)
    progress = 3.0 * (complete - before[0]).clamp(0, 1) + 0.7 * (hind - before[1]).clamp(0, 2)
    data = env.scene["robot"].data
    speed = (data.joint_vel.torch.abs().amax(1) - 21.0).clamp(0, 10) / 7.0
    limits = data.joint_pos_limits.torch
    q = data.joint_pos.torch
    excursion = torch.maximum(limits[:, :, 0] - q, q - limits[:, :, 1]).amax(1).clamp(0, 0.03)
    roll = data.projected_gravity_b.torch[:, 1].abs()
    cost = 2.0 * speed.square() + 150 * excursion + 8.0 * (roll - 0.12).clamp_min(0)
    # The episode previously rewarded fast progress even if D1 ran through the landing and fell.
    x = data.root_pos_w.torch[:, 0] - env.scene.env_origins[:, 0]
    landing = (1 - (env.cfg.mission_finish_x - x) / 0.70).clamp(0, 1)
    target = 0.60 - 0.38 * landing
    overspeed = (data.root_lin_vel_w.torch[:, 0] - target).clamp(0, 1.25)
    cost += (82.0 + 30.0 * landing) * overspeed.square() * (x >= 0)
    target_error = (data.root_lin_vel_w.torch[:, 0] - 0.50) / 0.15
    cost -= 6.0 * (1 - target_error.square()).clamp_min(0) * (x >= 0) * (1 - landing)
    valid = cmd.entry_confirmed & ~cmd.body_supported & ~dones.view(-1).bool()
    return (progress - env.step_dt * cost) * valid


def learn(task, vec, runner, actors, count, row, lr, start, out):
    """PPO on the sampled policy's contribution only. Frozen controllers share the live actuator state."""
    import math
    import torch

    env = vec.unwrapped
    motion = getattr(env, "prep_motion", None)
    limit = motion.limit if motion is not None else LIMIT
    assert 0 < count <= limit - start
    ascent = out.name == ASCENT and not task.IS_PREP
    env.cfg.mission_training, env.cfg.mission_testing = True, False
    levels = torch.full_like(env.scene.terrain.terrain_levels, row)
    # Give the actor practice at the next height before promotion. All scored attempts use the exact review row.
    if not task.IS_PREP and row + 1 < len(env.cfg.mission_risers):
        levels[2::4] = row + 1
    if row:
        levels[::8] = row - 1
        levels[1::8] = len(env.cfg.mission_risers) - 1
    if ascent:
        assert not task.IS_PREP and env.cfg.mission_risers[row] == 0.15
        levels.fill_(row)
        if start < 16000:
            levels[::4 if start < 8000 else 8] = row - 1
    terrain(env, levels)
    obs, _ = vec.reset()
    cmd = task.mission(env)
    alg = runner.alg
    if motion is not None:
        motion.reset()
    alg.train_mode()
    if ascent:
        with torch.no_grad():
            alg.actor.distribution.std_param.clamp_(0.07, 0.18)
    alg.learning_rate = lr
    for group in alg.optimizer.param_groups:
        group["lr"] = lr
    assert runner.cfg["num_steps_per_env"] == 24
    total = 0
    skipped = 0
    ends = {name: 0 for name in env.termination_manager.active_terms}
    while total < count:
        with torch.no_grad():
            weights = []
            for _ in range(24):
                share = 1 - cmd.share if task.IS_PREP else cmd.share
                brake = landing_blend(env) if ascent else None
                if ascent:
                    share = share * (1 - brake)
                weights.append((share * (cmd.phase == 2)).clone())
                sample = alg.act(obs)
                action = control(cmd, obs, *actors, sample=sample, prep=task.IS_PREP, brake=brake)
                if motion is not None:
                    gait_reward = motion.measure(action)
                if ascent:
                    before = ascent_levels(cmd)
                obs, rewards, dones, extras = vec.step(action)
                if motion is not None:
                    rewards = rewards + gait_reward.reshape_as(rewards)
                if ascent:
                    extra = ascent_reward(env, cmd, before, dones)
                    rewards = rewards + extra.reshape_as(rewards)
                if not torch.isfinite(rewards).all() or not all(torch.isfinite(t).all() for t in obs.values()):
                    raise RuntimeError("Nonfinite rollout")
                alg.process_env_step(obs, rewards, dones, extras)
                if dones.any():
                    for name in ends:
                        ends[name] += int(env.termination_manager.get_term(name).sum().item())
            weight = torch.stack(weights).unsqueeze(-1)
            if weight.sum() < 1:
                alg.storage.clear()
                skipped += 1
                if skipped > 150:
                    raise RuntimeError("No controllable PPO samples in 150 consecutive rollouts")
                continue
            skipped = 0
            alg.compute_returns(obs)
            advantages = alg.storage.advantages
            center = (advantages * weight).sum() / weight.sum()
            variance = ((advantages - center).square() * weight).sum() / weight.sum()
            advantages.copy_(weight * (advantages - center) / (variance.sqrt() + 1e-6))
        loss = alg.update()
        if ascent:
            with torch.no_grad():
                alg.actor.distribution.std_param.clamp_(0.07, 0.18)
        if not all(math.isfinite(float(value)) for value in loss.values()):
            raise RuntimeError("Nonfinite PPO losses")
        total += 1
        runner.current_learning_iteration = start + total - 1
        if (ascent or motion is not None) and time.monotonic() - env.last_progress_notice >= 600:
            announce(task, f"{task.WORKFLOW} ascent +{start + total}/{limit} PPO. Next 20 trials at +{start + count}.")
            env.last_progress_notice = time.monotonic()
        if total % 25 == 0 or total == count:
            print(f"PPO {start + total}/{limit}, next evaluation {start + count}, losses {loss}", flush=True)
        if total % 250 == 0 and total != count:
            checkpoint(task, runner, out / "latest.pt", start + total, env.cfg)
    return ends


def settings(cfg):
    values = {**{key: getattr(cfg, key) for key in KNOBS}, "moving_step": cfg.moving_step,
              "release_n": cfg.release_n, "paired_step": cfg.paired_step, "rear_depth": cfg.rear_depth}
    if hasattr(cfg, "brake_distance"):
        values["brake_distance"] = cfg.brake_distance
    if hasattr(cfg, "walk_alpha"):
        values.update(walk_alpha=cfg.walk_alpha, walk_lift=cfg.walk_lift)
    return values


def apply(cfg, values):
    if not 0 <= values["transfer_seconds"] <= 0.10:
        raise ValueError("Handoff must be within 0–100 ms")
    for key in KNOBS:
        setattr(cfg, key, values[key])
    cfg.moving_step = values.get("moving_step", False)
    cfg.release_n = values.get("release_n", 12.0)
    cfg.paired_step = values.get("paired_step", False)
    cfg.rear_depth = values.get("rear_depth", 0.070)
    if hasattr(cfg, "brake_distance"):
        cfg.brake_distance = values.get("brake_distance", 0.0)
    if hasattr(cfg, "walk_alpha"):
        cfg.walk_alpha = values.get("walk_alpha", 1.0)
        cfg.walk_lift = values.get("walk_lift", 0.0)


def checkpoint(task, runner, path, updates, cfg):
    import torch

    info = dict(workflow=task.WORKFLOW, new_updates=updates, imported_updates=20000, parameters=settings(cfg),
                source_sha256=HASHES[WALK if task.IS_PREP else CLIMB], deployment_ready=False)
    if path.parent.name == ASCENT and task.IS_PREP:
        info.update(imported_updates=20000 + cfg.prep_relay_updates, source_sha256=PREP_DIGEST,
                    combined_updates=cfg.prep_relay_updates + updates, stair_sha256=cfg.frozen_stair_hash, run=ASCENT)
    elif path.parent.name == ASCENT:
        info.update(imported_updates=39680, source_sha256=STAIR_DIGEST, prep_sha256=PREP_DIGEST,
                    prior_relay_budget_spent=20000, run=ASCENT)
    temp = path.with_suffix(".tmp")
    runner.save(str(temp), infos=info)
    task.validate_checkpoint(torch.load(temp, map_location="cpu", weights_only=True))
    temp.replace(path)


def summarize(rows):
    assert len(rows) == 20 and len({r["seed"] for r in rows}) == 20
    stats = {k: sum(r[k] for r in rows) for k in ("standing", "switch", "post_switch_stable", "success")}
    for name in ("cruise_m_s", "ascent_m_s", "max_transfer_target_change_rad", "max_transfer_tilt_rad", "peak_x_m"):
        values = [r[name] for r in rows if r[name] is not None]
        stats[name] = sum(values) / len(values) if values else None
    stats["first_loaded_front"] = sum(max(r["loaded_level_per_foot"][:2]) >= 1 for r in rows)
    stats["steps_sum"] = sum(r["complete_risers"] for r in rows)
    stats["planned"] = sum(r["gait"].get("planned_stair_steps", 0) for r in rows)
    if "weight_shifts" in rows[0]["gait"]:
        stats["shifts"] = sum(r["gait"]["weight_shifts"] for r in rows)
        stats["lifts"] = sum(r["gait"]["planned_riser_clearances"] for r in rows)
        stats["crossings"] = sum(r["gait"]["planned_crossings"] for r in rows)
    stats["touchdowns"] = sum(r["gait"].get("planned_tread_touchdowns", 0) for r in rows)
    stats["falls_or_body"] = sum(bool({"fall", "body_support"} & set(r["end"])) for r in rows)
    stats["furthest_complete"] = max(r["complete_risers"] for r in rows)
    return stats


def rank(prep, stats, row):
    speed = -abs((stats["cruise_m_s"] or 0) - 0.50)
    if prep:
        return (stats["success"], -stats["falls_or_body"], speed, -stats["max_transfer_target_change_rad"])
    return (row, stats["success"], stats["steps_sum"], stats["first_loaded_front"],
            stats["post_switch_stable"], -stats["falls_or_body"], stats["peak_x_m"], speed)


def swing_score(stats):
    """Guidance starts after transfer. Rank step outcomes per eligible approach, keeping all trials on record."""
    stable = stats["post_switch_stable"]
    n = max(1, stable)
    return (stable >= 12, stats["success"], stats["steps_sum"] / n, stats["first_loaded_front"] / n,
            stats["touchdowns"] / n, stats["crossings"] / n, stats["lifts"] / n,
            -stats["falls_or_body"], stable)


def compare_gaits(task, vec, actors, seeds, row, out, updates, original, audit=False):
    """Six independent 20-trial cohorts in the same PhysX scene. Compare the same initial offsets."""
    import torch

    env = vec.unwrapped
    cfg = env.cfg
    assert len(seeds) == 20 and env.num_envs == 128
    prior = settings(cfg)
    # Compare deeper rear placement alone, diagonal timing alone, and their combination.
    variants = [(False, 0.125), (True, 0.070), (True, 0.125)]
    trials = [dict(prior, moving_step=True, step_speed=0.50, assist=gain, lead=lead, clearance=lift,
                   release_n=release, plan_speed=0.70, paired_step=paired, rear_depth=depth)
              for gain, lead, lift, release in [(0.96, 0.15, 0.060, 12.0), (1.0, 0.19, 0.100, 32.0)]
              for paired, depth in variants]
    if out.name == ASCENT:
        # Hold lift, release and speed fixed across the first four cohorts. Vary speed alone in the last two.
        trials = [dict(prior, paired_step=paired, rear_depth=depth, step_speed=speed)
                  for paired, depth, speed in (
                      (False, 0.070, 0.50), (False, 0.125, 0.50), (True, 0.070, 0.50), (True, 0.125, 0.50),
                      (prior["paired_step"], prior["rear_depth"], 0.42),
                      (prior["paired_step"], prior["rear_depth"], 0.35),
                  )]
    braking = out.name == ASCENT and original["furthest_complete"] >= 7
    if braking:
        trials = [dict(prior, step_speed=speed, brake_distance=distance)
                  for speed in (0.50, 0.42) for distance in (0.0, 0.25, 0.50)]
    apply(cfg, trials[0])
    keys = ["step_speed", "assist", "lead", "clearance", "release_n", "paired_step", "rear_depth"]
    if braking:
        keys.append("brake_distance")
    for key in keys:
        values = [t[key] for t in trials for _ in seeds] + [trials[0][key]] * 8
        values = torch.tensor(values, device=env.device)
        setattr(cfg, key, values[:, None] if key in ("lead", "release_n") else values)
    try:
        batch = evaluate(task, vec, actors, seeds * len(trials), row)
    finally:
        apply(cfg, prior)
    results = []
    for i, values in enumerate(trials):
        rows = batch[20 * i:20 * (i + 1)]
        stats = summarize(rows)
        results.append(dict(parameters=values, summary=stats, trials=rows))
        print(f"Compare +{updates}: speed {values['step_speed']:.3f}, swing {values['assist']:.2f}, "
              f"stable {stats['post_switch_stable']}, front {stats['first_loaded_front']}, "
              f"complete risers {stats['steps_sum']}, falls/contact {stats['falls_or_body']}", flush=True)

    winner = max(results, key=lambda result: swing_score(result["summary"]))
    improved = swing_score(winner["summary"]) > swing_score(original)
    chosen = winner["parameters"] if improved else prior
    name = f"rear-{updates:05}.json" if audit else f"gaits-{updates:05}.json"
    if not audit and (out / name).exists():
        name = f"rear-{updates:05}.json"
    if (out / name).exists():
        raise FileExistsError(out / name)
    save(out / name, dict(updates=updates, height_m=cfg.mission_risers[row], current=original,
                          candidates=results, selected=chosen, deployment_ready=False))
    return name, chosen, winner["summary"] if improved else original, improved


def decide(prep, cfg, stats, index, passed, lr, step):
    """One decision after each batch. Thresholds only affect practice, never the final mission score."""
    if prep:
        if passed:
            cfg.transfer_seconds = BLENDS[index % len(BLENDS)]
            return 80, max(0.000004, lr * 0.8), "Compare transfer duration while reducing policy drift"
        if stats["switch"] < 19:
            cfg.acceleration = min(0.90, cfg.acceleration + 0.05)
            return 160, min(0.00003, lr * 1.1), "Improve pre-switch velocity tracking and acceleration"
        cfg.transfer_seconds = BLENDS[index % len(BLENDS)]
        return 100, max(0.000005, lr * 0.8), "Retune blending for unstable post-switch gait"
    if passed:
        return 240, min(0.000045, lr * 1.05), "Advance the measured stair curriculum and check adaptation early"
    if stats["post_switch_stable"] < 18:
        cfg.transfer_seconds = BLENDS[index % len(BLENDS)]
        return 160, max(0.000008, lr * 0.65), "Retune blending and train upright transfer before stepping"
    if cfg.moving_step:
        if stats["steps_sum"] == 0:
            return 200, min(0.00003, lr * 1.08), "Practice swing timing with the selected gait"
        return 320, max(0.000008, lr * 0.92), "Consolidate loaded steps with the selected gait"
    if stats["planned"] < 10:
        cfg.lead = min(0.21, cfg.lead + 0.01)
        cfg.plan_speed = min(0.67, cfg.plan_speed + 0.03)
        return 300, lr, "Expand the foot planning window while preserving support requirements"
    if stats["shifts"] < 0.5 * stats["planned"]:
        cfg.step_speed = (0.22, 0.25, 0.28)[index % 3]
        cfg.lead = (0.15, 0.13, 0.17)[index % 3]
        return 160, max(0.00001, lr * 0.85), "Adjust approach timing for insufficient load transfer"
    if stats["lifts"] < 0.60 * stats["shifts"]:
        cfg.clearance = min(0.105, cfg.clearance + 0.01)
        cfg.assist = min(0.98, cfg.assist + 0.025)
        return 160, max(0.00001, lr * 0.9), "Increase swing assistance and lift after missed clearances"
    if stats["crossings"] < 0.6 * stats["lifts"]:
        cfg.lead = max(0.10, cfg.lead - 0.015)
        cfg.assist = min(0.98, cfg.assist + 0.02)
        return 160, lr, "Shorten forward reach and retain swing guidance for crossing"
    if stats["falls_or_body"] > 5 or stats["touchdowns"] < 0.6 * stats["crossings"]:
        cfg.step_speed = (0.23, 0.26, 0.29)[index % 3]
        cfg.clearance = (0.060, 0.075, 0.085)[index % 3]
        return 240, max(0.00001, lr * 0.9), "Adjust approach and descent while retaining swing assistance"
    cfg.step_speed = (0.32, 0.38, 0.43)[index % 3]
    return (450 if step == 1 else 650), lr, "Vary forward speed to promote rear-foot transfer and sustained ascent"


def report(task, progress, message):
    path = BASE / "TEST_RESULTS.md"
    if not path.exists():
        path.write_text("# D1 · Climb & Stop simulation results\n\nAll counts use 20 attempts. "
                        "Prep success is a moving transfer. Stair success includes the landing hold. "
                        "Practice heights differ from the 0.15 m final test. Hardware deployment remains disabled.\n")
    with path.open("a") as log:
        log.write(f"\n- {time.strftime('%F %T %Z')}  {message} "
                  f"[Run details]({task.WORKFLOW}/runs/{progress['run']}/status.json)\n")


def announce(task, message):
    print(message, flush=True)
    task.notify_training(message)


def audit_stairs(task, vec, actors, runner, out, selected, info):
    """Keep the official validation untouched. Compare fixed controllers and retest on unseen offsets."""
    cfg = vec.unwrapped.cfg
    row = len(cfg.mission_risers) - 1
    updates = info["new_updates"]
    assert cfg.mission_risers[row] == 0.15 and updates == selected["best_updates"]
    assert selected["updates"] == LIMIT and (out / "final.json").is_file()
    path = out / "stair-audit.json"
    if path.exists() or (out / f"rear-{updates:05}.json").exists():
        raise FileExistsError("Preserve the existing stair comparison")
    original = settings(cfg)
    development = list(range(91001, 91021))
    fresh = list(range(92001, 92021))

    def assess(params, seeds):
        apply(cfg, params)
        rows = evaluate(task, vec, actors, seeds, row)
        result = dict(parameters=params, summary=summarize(rows), trials=rows)
        print(f"Frozen stair test at seed {seeds[0]}: {result['summary']}", flush=True)
        return result

    base = assess(original, development)
    name, candidate, _, improved = compare_gaits(
        task, vec, actors, development, row, out, updates, base["summary"], audit=True
    )
    audit = dict(height_m=0.15, updates=updates, best_sha256=selected["best_sha256"], deployment_ready=False,
                 sources={str(p.relative_to(BASE)): digest(p) for p in [Path(__file__), task.ROOT / "d1_stairs.py"]},
                 baseline=base, comparison=name, improved_on_development=improved, selected=candidate)
    audit["fresh_baseline"] = assess(original, fresh)
    if improved:
        audit["fresh_candidate"] = assess(candidate, fresh)
    if updates != LIMIT:
        latest = out / "latest.pt"
        meta = runner.load(str(latest), load_cfg={"actor": True}, map_location=vec.unwrapped.device)
        assert meta["new_updates"] == LIMIT and meta["workflow"] == "stair"
        runner.alg.eval_mode()
        audit["latest_sha256"] = digest(latest)
        audit["fresh_latest"] = assess(meta["parameters"], fresh)
    save(path, audit)
    announce(task, "Frozen 15 cm stair comparison complete. No PPO updates or checkpoint changes.")


def lost_landings(history, best_success):
    """Require two consecutive weak reviews before restoring the strongest landing policy."""
    return (len(history) >= 2 and best_success >= 10
            and all(2 * record["metrics"]["success"] < best_success for record in history[-2:]))


def experiment(task, args, out, runner, vec):
    import torch

    env = vec.unwrapped
    cfg = env.cfg
    prep = task.IS_PREP
    actor = runner.alg.actor
    ascent = args.run == ASCENT
    seed_policy = WALK if prep else CLIMB
    prep_dir = BASE / "stair_prep/runs" / ("relay" if ascent else args.run)
    if ascent:
        seed_policy = STAIR_SOURCE
        cfg.brake_distance = 0.0
        parent = json.loads((seed_policy.parent / "status.json").read_text())
        if (parent["state"] != "completed" or parent["updates"] != 20000 or parent["best_updates"] != 19680
                or parent["best_sha256"] != STAIR_DIGEST or digest(seed_policy) != STAIR_DIGEST
                or digest(prep_dir / "best.pt") != PREP_DIGEST):
            raise RuntimeError("Unexpected stair or preparation source")
        env.last_progress_notice = time.monotonic()
    stand = load_actor(task, actor, RECOVERY, env.device)
    if prep:
        walk = actor
        stair = load_actor(task, actor, CLIMB, env.device)
    else:
        selection = json.loads((prep_dir / "status.json").read_text())
        prep_file = prep_dir / "best.pt"
        if selection["state"] != "completed" or selection["best_sha256"] != digest(prep_file):
            raise RuntimeError("Stair requires the selected, evaluated prep checkpoint")
        walk = load_actor(task, actor, prep_file, env.device)
        stair = actor
        apply(cfg, selection["best_parameters"])
    actors = (stand, walk, stair)
    if args.mode == "audit":
        selected = json.loads((out / "status.json").read_text())
        if selected["state"] != "completed" or digest(out / "best.pt") != selected["best_sha256"]:
            raise RuntimeError("Expected a verified, completed run")
        info = runner.load(str(out / "best.pt"), load_cfg={"actor": True}, map_location=env.device)
        apply(cfg, info["parameters"])
        runner.alg.eval_mode()
        if not prep:
            return audit_stairs(task, vec, actors, runner, out, selected, info)
        results = []
        for duration in BLENDS:
            cfg.transfer_seconds = duration
            rows = evaluate(task, vec, actors, list(range(90001, 90021)), 0, compare=True)
            stats = summarize(rows)
            results.append(dict(parameters=settings(cfg), summary=stats, trials=rows))
            print(f"Matched {duration:.2f} s assessment: {stats}", flush=True)
        save(out / "handoff.json", dict(prep_sha256=selected["best_sha256"], stair_sha256=HASHES[CLIMB],
                                        updates=info["new_updates"], batches=results, deployment_ready=False))
        return
    if args.mode == "demo":
        metadata = runner.load(str(out / "best.pt"), load_cfg={"actor": True}, map_location=env.device)
        apply(cfg, metadata["parameters"])
        runner.alg.eval_mode()
        evaluate(task, vec, actors, [43], len(cfg.mission_risers) - 1, demo=True)
        return

    task.validate_checkpoint(torch.load(seed_policy, weights_only=True, map_location="cpu"))
    meta = runner.load(str(seed_policy), load_cfg={"actor": True, "critic": True, "optimizer": True, "iteration": True},
                       map_location=env.device)
    if ascent:
        if (meta["workflow"] != "stair" or meta["new_updates"] != 19680 or meta["source_sha256"] != HASHES[CLIMB]
                or runner.current_learning_iteration != 19679 or not runner.alg.optimizer.state):
            raise ValueError("Expected the selected relay stair policy and full optimizer state")
        apply(cfg, meta["parameters"])
        cfg.paired_step, cfg.rear_depth = True, 0.125
        cfg.assist, cfg.lead, cfg.clearance, cfg.release_n = 1.0, 0.19, 0.10, 32.0
    elif meta["completed_ppo_updates_total"] != 20000 or runner.current_learning_iteration != 19999:
        raise ValueError("Source checkpoint must be the 20k archive")
    runner.current_learning_iteration = -1
    if not ascent:
        with torch.no_grad():
            actor.distribution.std_param.clamp_(0.07, 0.16 if prep else 0.32)
    progress = dict(run=args.run, state="training", workflow=task.WORKFLOW, deployment_ready=False,
                    imported_updates=20000,
                    limit_new_updates=LIMIT, updates=0, run_seed=42, history=[],
                    joint_order=env.scene["robot"].joint_names,
                    files={str(p.relative_to(BASE.parent)): digest(p) for p in
                           [*HASHES, Path(__file__), task.ROOT / "d1_stairs.py", task.ROOT / "stair_assets.py"]})
    if not prep:
        progress["files"][str(prep_file.relative_to(BASE.parent))] = digest(prep_file)
    if ascent:
        progress.update(imported_updates=39680, prior_relay_budget_spent=20000, parent_best_updates=19680,
                        source_sha256=STAIR_DIGEST, prep_sha256=PREP_DIGEST)
        progress["files"][str(seed_policy.relative_to(BASE.parent))] = STAIR_DIGEST
    # Include the actual landing stop after the 14-riser progress test.
    curriculum = [(0, 0)] if prep else [(i, 1) for i in range(len(task.LEVELS))] + [(5, n) for n in (3, 7, 14, 15)]
    if ascent:
        curriculum = [(len(task.LEVELS) - 1, goal) for goal in (1, 3, 7, 14, 15)]
    stage = 0
    best = None
    streak = 0
    updates = 0
    count = 0
    lr = 0.000012 if prep else 0.00003
    if ascent:
        lr = 0.000008
    index = 0
    if args.mode == "resume":
        sources = progress["files"]
        progress = json.loads((out / "status.json").read_text())
        history = progress["history"]
        last = history[-1]
        updates = progress["updates"]
        index = len(history)
        latest = out / "latest.pt"
        if (progress["state"] != "training" or progress["workflow"] != "stair"
                or progress["limit_new_updates"] != LIMIT or updates != last["updates"]
                or progress["best_sha256"] != digest(out / "best.pt") or digest(latest) != args.resume_sha256
                or progress["files"][str(prep_file.relative_to(BASE.parent))] != digest(prep_file)):
            raise ValueError("Stair resume provenance mismatch")
        trial = json.loads((out / last["report"]).read_text())
        if trial["updates"] != updates or summarize(trial["trials"]) != last["metrics"]:
            raise ValueError("Last review does not match the saved results")
        state = torch.load(latest, map_location="cpu", weights_only=True)
        task.validate_checkpoint(state)
        info = state["infos"]
        source_hash = STAIR_DIGEST if ascent else HASHES[CLIMB]
        if (info["workflow"] != "stair" or info["source_sha256"] != source_hash
                or info["parameters"] != last["parameters"] or state["iter"] + 1 != updates
                or info["new_updates"] != updates or not state["optimizer_state_dict"]["state"]):
            raise ValueError("Expected full training state at the review boundary")
        restore = out / "best.pt" if "Restored best policy" in last["decision"] else latest
        if ascent and lost_landings(history, progress["best_score"][1]):
            restore = out / "best.pt"
        runner.load(str(restore), map_location=env.device)
        stage = curriculum.index(tuple(last["next_goal"]))
        lr, count = last["next_lr"], last["next_updates"]
        if ascent:
            lr = min(lr, 0.000003)
        if not 0 < count <= LIMIT - updates:
            raise ValueError("Invalid remaining PPO budget")
        for record in reversed(history):
            if record["step_goal"] != 15 or not record["passed"]:
                break
            if ascent:
                prior = json.loads((out / record["report"]).read_text())["trials"]
                speeds = [r["ascent_m_s"] for r in prior if r["success"] and r["ascent_m_s"] is not None]
                if not speeds or not 0.40 <= sum(speeds) / len(speeds) <= 0.60:
                    break
            streak += 1
        best = max(rank(False, r["metrics"], task.LEVELS.index(r["height_m"])) for r in history)
        best = max(best, tuple(progress.get("best_score", best)))
        apply(cfg, last["next_parameters"])
        if ascent and restore != latest:
            apply(cfg, progress["best_parameters"])
            announce(task, f"At +{updates} restored +{progress['best_updates']} with optimizer and controller.")
        if args.review_gait:
            if restore != latest or last["passed"]:
                raise ValueError("Expected the most recent reviewed checkpoint on the current terrain")
            runner.alg.eval_mode()
            apply(cfg, last["parameters"])
            review_row, goal = curriculum[stage]
            seeds = [r["seed"] for r in trial["trials"]]
            name, chosen, stats, improved = compare_gaits(
                task, vec, actors, seeds, review_row, out, updates, last["metrics"]
            )
            progress.setdefault("planner_checks", []).append(name)
            if improved:
                apply(cfg, chosen)
                if rank(False, stats, review_row) > best:
                    best = rank(False, stats, review_row)
                    checkpoint(task, runner, out / "best.pt", updates, cfg)
                    progress.update(best_updates=updates, best_parameters=chosen, best_score=best,
                                    best_sha256=digest(out / "best.pt"))
            else:
                apply(cfg, last["next_parameters"])
            detail = (f"Stair +{updates} matched gait review. Selected speed {cfg.step_speed:.3f} m/s, "
                      f"swing guidance {cfg.assist:.2f}, {stats['first_loaded_front']}/20 front loads, "
                      f"{stats['steps_sum']} complete risers across 20 attempts.")
            report(task, progress, detail)
            announce(task, detail)
        if args.review_step:
            if restore != latest:
                raise ValueError("A matched comparison requires the last evaluated policy")
            cfg.assist, cfg.clearance, cfg.lead = 0.92, 0.075, 0.15
            cfg.plan_speed = 0.46
            cfg.step_speed = 0.25
            runner.alg.eval_mode()
            review_row, goal = curriculum[stage]
            seeds = [r["seed"] for r in trial["trials"]]
            if cfg.mission_risers[review_row] != trial["height_m"]:
                raise ValueError("Cannot compare across different stair heights")
            print(f"Testing staged planner at +{updates} on the same 20 starts", flush=True)
            rows = evaluate(task, vec, actors, seeds, review_row)
            stats = summarize(rows)
            reviewed = settings(cfg)
            count, lr, reason = decide(False, cfg, stats, index - 1, False, lr, goal)
            count = min(count, LIMIT - updates)
            comparison = f"step-check-{updates:05}.json"
            save(out / comparison, dict(updates=updates, height_m=trial["height_m"], parameters=reviewed,
                                         trials=rows, summary=stats, decision=reason, next_parameters=settings(cfg),
                                         next_lr=lr, next_updates=count, deployment_ready=False))
            progress.setdefault("planner_checks", []).append(comparison)
            detail = (f"Stair +{updates} matched review on {trial['height_m']:.2f} m steps. "
                      f"{stats['shifts']} shifts, {stats['lifts']} lifts, {stats['crossings']} crossings, "
                      f"{stats['touchdowns']} loaded touchdowns. {reason}.")
            report(task, progress, detail)
            announce(task, detail)
        progress.setdefault("resumes", []).append(dict(
            at_update=updates, checkpoint_sha256=digest(restore), previous_files=progress["files"],
            simulation_restored=False, blend_options_s=BLENDS,
        ))
        progress["files"] = sources
        message = f"Stair resumed at +{updates} with optimizer restored. Next 20 trials at +{updates + count}."
    else:
        message = f"{task.WORKFLOW} CUDA preflight passed. Starting 20 baseline trials."
    save(out / "status.json", progress)
    announce(task, message)
    while True:
        row, step = curriculum[stage]
        start = time.monotonic()
        params = settings(cfg)
        terminations = {}
        if count:
            print(f"Starting {count} new PPO updates from {updates}, row {row}, {params}", flush=True)
            terminations = learn(task, vec, runner, actors, count, row, lr, updates, out)
            updates += count
        runner.alg.eval_mode()
        checkpoint(task, runner, out / "latest.pt", updates, cfg)
        first_seed = (100_000 if ascent else 1000) + 20 * index
        seeds = list(range(first_seed, first_seed + 20))
        print(f"Scoring 20 trials at {updates} new updates", flush=True)
        rows = evaluate(task, vec, actors, seeds, row)
        stats = summarize(rows)
        score = rank(prep, stats, row)
        result = out / f"monitor-{updates:05}.json"
        save(result, dict(updates=updates, parameters=params, summary=stats, trials=rows,
                          height_m=cfg.mission_risers[row], stage_goal=step, deployment_ready=False))
        if best is None or score > best:
            best = score
            checkpoint(task, runner, out / "best.pt", updates, cfg)
            progress.update(best_updates=updates, best_parameters=params, best_score=best,
                            best_sha256=digest(out / "best.pt"))
        if prep:
            passed = stats["success"] >= 19 and 0.40 <= (stats["cruise_m_s"] or 0) <= 0.60
            streak = streak + 1 if passed and updates else 0
        elif step == 15:
            passed = stats["success"] >= 18
            speeds = [r["ascent_m_s"] for r in rows if r["success"] and r["ascent_m_s"] is not None]
            in_range = bool(speeds) and 0.40 <= sum(speeds) / len(speeds) <= 0.60
            streak = streak + 1 if passed and updates and (not ascent or in_range) else 0
        else:
            passed = sum(r["post_switch_stable"] and r["complete_risers"] >= step for r in rows) >= 18
            if passed:
                stage += 1
        previous_lr = lr
        if updates >= LIMIT or streak >= (3 if prep else 2):
            count = 0
            decision = "Budget exhausted" if updates >= LIMIT else "Repeated success, validate selected checkpoint"
        else:
            count, lr, decision = decide(prep, cfg, stats, index, passed, lr, step)
            stalled = stats["steps_sum"] < (90 if ascent else 35) and stats["success"] == 0
            missed_stop = ascent and stats["furthest_complete"] == 14 and stats["success"] < 15
            if (not prep and not passed and stats["post_switch_stable"] >= 12 and index % 3 == 0
                    and (stalled or missed_stop)):
                proposed = settings(cfg)
                apply(cfg, params)
                name, chosen, alternate, improved = compare_gaits(
                    task, vec, actors, seeds, row, out, updates, stats
                )
                progress.setdefault("planner_checks", []).append(name)
                apply(cfg, chosen if improved else proposed)
                if improved:
                    decision = (f"Matched trials selected {cfg.step_speed:.3f} m/s with {cfg.assist:.2f} guidance, "
                                f"paired={cfg.paired_step}, rear target {cfg.rear_depth:.3f} m")
                    if ascent:
                        decision += f", landing blend over {cfg.brake_distance:.2f} m"
                    if rank(False, alternate, row) > best:
                        best = rank(False, alternate, row)
                        checkpoint(task, runner, out / "best.pt", updates, cfg)
                        progress.update(best_updates=updates, best_parameters=chosen, best_score=best,
                                        best_sha256=digest(out / "best.pt"))
                    if stats["post_switch_stable"] < 18:
                        cfg.transfer_seconds = proposed["transfer_seconds"]
                        decision += ". Retune handoff independently"
            # A successful climb can become best before 18 transfers. Keep a recovery path for that case too.
            recover_transfer = (
                not prep and row == best[0] and (
                    (stats["post_switch_stable"] < 12 and best[4] >= 18)
                    or (stats["post_switch_stable"] < 4 and best[4] >= 8 and best[1] > 0)
                )
            )
            weak = ascent and lost_landings(progress["history"][-1:] + [{"metrics": stats}], best[1])
            if (prep and stats["success"] + 3 < best[0]) or recover_transfer or weak:
                runner.load(str(out / "best.pt"), map_location=env.device)
                if ascent:
                    apply(cfg, progress["best_parameters"])
                decision += ". Restored best policy and optimizer, retained cumulative budget"
            if ascent:
                lr = max(0.0000015, min(0.000003, previous_lr * (0.80 if weak or recover_transfer else 1.0)))
                if step == 15 and passed and not in_range:
                    decision = "Practice controlled ascent speed after landing success"
            count = min(count, LIMIT - updates)
        progress["history"].append(dict(
            updates=updates, report=result.name, parameters=params, height_m=cfg.mission_risers[row],
            step_goal=step, passed=passed, metrics=stats, training_terminations=terminations,
            elapsed_seconds=time.monotonic() - start, lr=previous_lr, decision=decision,
            next_parameters=settings(cfg), next_lr=lr, next_updates=count, next_goal=curriculum[stage],
        ))
        progress.update(updates=updates, state="training" if count else "validating")
        save(out / "status.json", progress)
        label = "stair ascent" if ascent else task.WORKFLOW
        if ascent:
            env.last_progress_notice = time.monotonic()
        report(task, progress, f"{label} +{updates} at {cfg.mission_risers[row]:.2f} m, "
               f"{stats['success']}/20 successes, {stats['post_switch_stable']}/20 stable transfers, "
               f"{stats['first_loaded_front']}/20 front loads. {decision}.")
        announce(task, f"{label} +{updates}: {stats['success']}/20 task successes, "
                 f"{stats['post_switch_stable']}/20 stable transfers, {stats['first_loaded_front']}/20 front loads. "
                 f"{decision}. Next block {count}.")
        if not count:
            break
        index += 1

    runner.load(str(out / "best.pt"), load_cfg={"actor": True}, map_location=env.device)
    runner.alg.eval_mode()
    apply(cfg, progress["best_parameters"])
    final_seeds = list(range(200_000, 200_020)) if ascent else list(range(43, 63))
    rows = evaluate(task, vec, actors, final_seeds, len(cfg.mission_risers) - 1)
    final = summarize(rows)
    save(out / "final.json", dict(updates=progress["best_updates"], height_m=0.15, parameters=settings(cfg),
                                  summary=final, trials=rows, deployment_ready=False))
    if ascent and progress["best_updates"] != updates:
        metadata = runner.load(str(out / "latest.pt"), load_cfg={"actor": True}, map_location=env.device)
        assert metadata["new_updates"] == updates and metadata["source_sha256"] == STAIR_DIGEST
        runner.alg.eval_mode()
        apply(cfg, metadata["parameters"])
        rows = evaluate(task, vec, actors, final_seeds, len(cfg.mission_risers) - 1)
        progress["final_latest"] = summarize(rows)
        save(out / "final-latest.json", dict(updates=updates, height_m=0.15, parameters=settings(cfg),
                                             summary=progress["final_latest"], trials=rows, deployment_ready=False))
    progress.update(state="completed", final=final, decision="Freeze selection after held-out validation")
    save(out / "status.json", progress)
    report(task, progress, f"{label} selected +{progress['best_updates']}. "
           f"Final held-out result at 0.15 m was {final['success']}/20.")
    announce(task, f"{task.WORKFLOW} finished after {updates} new PPO updates. "
             f"Selected +{progress['best_updates']}, {final['success']}/20 held-out successes.")
