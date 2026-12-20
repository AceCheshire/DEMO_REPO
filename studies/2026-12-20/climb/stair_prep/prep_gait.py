"""Walking-only PPO continuation. Keep the recovery and selected stair actors frozen."""
import json
import math
import statistics
import time
from pathlib import Path

import relay
import torch

TOTAL = 10_000
STAIR = relay.BASE / "stair/runs/ascent/best.pt"
STAIR_HASH = "104eca587e38f0e6e87ef5c0e2d17bd2f93eae2130b426e618157819befcc0ca"
NAMES = ("roll_pitch_rate_rms", "rate_change_rms", "joint_speed_change_rms", "target_change_rms",
         "slip_m_s", "short_taps_per_foot_s", "clear_swing_fraction", "diagonal_fraction",
         "vertical_speed_rms", "cruise_m_s", "touchdowns_per_foot_s")


def budget(task):
    source = task.ROOT / "runs/relay"
    state = json.loads((source / "status.json").read_text())
    if (not task.IS_PREP or state["state"] != "completed" or state["updates"] != 3360
            or state["best_updates"] != state["updates"] or relay.digest(source / "best.pt") != relay.PREP_DIGEST
            or relay.digest(STAIR) != STAIR_HASH or state["best_sha256"] != relay.PREP_DIGEST):
        raise RuntimeError("Unverified preparation or stair source")
    return TOTAL - state["updates"]


class Motion:
    """Measure motion at 50 Hz, excluding recovery, acceleration transients and stair control from scores."""

    def __init__(self, task, env, limit):
        self.task, self.env, self.limit = task, env, limit
        self.cmd = task.mission(env)
        self.data = env.scene["robot"].data
        self.scale = torch.full((12,), 0.25, device=env.device)
        self.scale[::3] = 0.125
        self.strength = 1.0
        self.phase_offset = self.scale.new_tensor([0.0, math.pi, math.pi, 0.0])
        env.cfg.walk_alpha, env.cfg.walk_lift = 1.0, 0.0
        self.probes = None

    def command(self, walking):
        """Shape the walking actor only. The policy observes the actual previous command."""
        env, cmd = self.env, self.cmd
        alpha, lift = env.cfg.walk_alpha, env.cfg.walk_lift
        if self.probes is not None:
            alpha, lift = self.probes
        elif alpha == 1.0 and lift == 0.0:
            return walking
        elapsed = env.episode_length_buf * env.step_dt - cmd.walk_start_time
        phase = elapsed[:, None] * (2 * math.pi / 0.40) + self.phase_offset
        size = lift * (cmd.vel_command_b[:, :1] / 0.5).clamp(0, 1)
        flex = size * phase.cos().clamp_min(0)
        hip = 0.52 * flex - 0.32 * size * phase.sin()
        delta = torch.stack((torch.zeros_like(flex), hip, -flex), dim=2).flatten(1)
        desired = walking + delta / self.scale
        return torch.lerp(env.action_manager.action, desired, alpha)

    def reset(self):
        n = self.env.num_envs
        zero = self.scale.new_zeros
        self.previous = zero(n).bool()
        self.air = zero((n, 4))
        self.high = zero((n, 4))
        self.omega = zero((n, 2))
        self.dq = zero((n, 12))
        self.action = zero((n, 12))
        self.count = zero(n)
        self.total = zero((n, len(NAMES)))
        self.support = zero((n, 4))
        self.strides = zero((n, 4))
        self.recent_lift = zero((n, 4))
        self.duty = zero((n, 4)) + 0.60

    def measure(self, action, live=None):
        env, cmd, data = self.env, self.cmd, self.data
        walking = (cmd.phase == 2) & ~cmd.transferred
        active = walking & self.previous
        support, forces, feet = self.task.foot_contacts(env)
        points = env.scene["contact_forces"].data.contact_pos_w.torch[:, env._tread_foot_ids[0], 0]
        offset = points - data.body_com_pos_w.torch[:, feet]
        velocity = data.body_com_lin_vel_w.torch[:, feet] + torch.linalg.cross(
            data.body_com_ang_vel_w.torch[:, feet], offset
        )
        loaded = support.sum(1)
        slip = torch.where(support, velocity[:, :, :2].norm(dim=2), 0).sum(1) / loaded.clamp_min(1)
        z = data.body_pos_w.torch[:, feet, 2] - env.scene.env_origins[:, 2:3]
        clearance = (z - self.task.FOOT_COLLISION_RADIUS_M).clamp_min(0)
        free = (forces.norm(dim=2) < 5) & walking[:, None]
        landed = support & (self.air > 0) & active[:, None]
        tap = (landed & (self.air < 0.079)).float().mean(1)
        stride = landed & (self.air >= 0.10) & (self.air <= 0.34) & (self.high >= 0.022)
        self.high = torch.where(free, self.high.maximum(clearance), 0)
        self.air = torch.where(free, self.air + env.step_dt, 0)
        swing = (free & (clearance >= 0.022)).float().mean(1)
        diagonal = ((support[:, 0] & support[:, 3]) | (support[:, 1] & support[:, 2])) & (loaded == 2)
        omega = data.root_ang_vel_b.torch[:, :2]
        dq = data.joint_vel.torch
        rate = omega.square().sum(1)
        jitter = (omega - self.omega).square().sum(1)
        joint = (dq - self.dq).square().mean(1)
        target = ((action - self.action) * self.scale).square().mean(1)
        self.previous = walking.clone()
        self.omega, self.dq, self.action = omega.clone(), dq.clone(), action.clone()
        vx, _, vz = data.root_lin_vel_w.torch.unbind(1)
        if live is not None:
            scored = active & live & (cmd.vel_command_b[:, 0] >= 0.475)
            self.count += scored
            self.support += scored[:, None] & support
            self.strides += scored[:, None] & stride
            values = torch.stack((rate, jitter, joint, target, slip, tap / env.step_dt, swing, diagonal.float(),
                                  vz.square(), vx, landed.float().mean(1) / env.step_dt), dim=1)
            self.total += values * scored[:, None]
            return
        # Diminishing returns for repeatedly swinging the same leg. Give partial credit
        # for toe clearance before a foot can reach the full 22 mm stride threshold.
        lift = free * (clearance / 0.022).clamp(0, 1)
        credit = (1.0 - self.recent_lift / 0.22).clamp(0.05, 1.0)
        self.recent_lift = torch.where(active[:, None], torch.lerp(self.recent_lift, lift, 0.04), 0)
        opposite = support[:, [1, 0, 3, 2]] & support[:, [2, 3, 0, 1]]
        paired = (opposite * lift * lift.flip(1)).sum(1) * 0.5
        flow = (2.5 * (credit * lift).sum(1) + 1.5 * paired + 0.7 * diagonal
                + 6.0 * (credit * stride).sum(1) - 6.0 * tap)
        # A planted foot receives no lift signal. Reward releasing that foot and maintaining
        # its swing for several samples, provided at least two other feet remain loaded.
        need = ((self.duty - 0.60) / 0.18).clamp(0, 1)
        self.duty = torch.where(active[:, None], torch.lerp(self.duty, support.float(), 0.05), 0.60)
        release = free * (self.air / 0.10).clamp(0, 1) * (self.air < 0.28)
        flow += 4.0 * (need * release).sum(1) * (loaded >= 2)
        coordination = flow * (vx / 0.4).clamp(0, 1) - 1.5 * (loaded < 2)
        coordination -= 3.0 * (support * need).sum(1)
        shake = 0.42 * rate + 1.2 * jitter + 0.045 * joint + 11.0 * target + 20.0 * vz.square()
        # Keep a gradient when rapid alternation pushes the original cost above eight.
        cost = 4.0 * torch.log1p(shake / 4.0) + 8.0 * slip.clamp_max(0.6)
        return self.strength * env.step_dt * (coordination - cost) * active * (cmd.vel_command_b[:, 0] / 0.5)

    def trial(self, i):
        ticks = int(self.count[i])
        values = (self.total[i] / max(1, ticks)).tolist()
        result = {name: value**0.5 if name.endswith("_rms") else value for name, value in zip(NAMES, values)}
        result.update(ticks=ticks, duty_fr_fl_rr_rl=(self.support[i] / max(1, ticks)).tolist(),
                      strides_fr_fl_rr_rl=self.strides[i].int().tolist())
        return result


def summary(rows):
    stats = relay.summarize(rows)
    walks = [r["walk"] for r in rows if r["success"] and r["walk"]["ticks"] >= 40]
    stats["scored_walks"] = len(walks)
    stats["walk"] = {k: statistics.mean(w[k] for w in walks) if walks else None for k in NAMES}
    stats["balanced"] = sum(min(w["duty_fr_fl_rr_rl"]) > 0.18 and max(w["duty_fr_fl_rr_rl"]) < 0.90
                            for w in walks)
    stats["four_strides"] = sum(min(w["strides_fr_fl_rr_rl"]) > 0 for w in walks)
    return stats


def score(stats, baseline):
    w, ref = stats["walk"], baseline["walk"]
    if not stats["scored_walks"]:
        return (0, stats["success"], -100.0, 0)
    smooth = sum(weight * min(3.0, w[key] / max(floor, ref[key] or 0.0)) for key, weight, floor in (
        ("rate_change_rms", 0.24, 0.10), ("roll_pitch_rate_rms", 0.16, 0.15),
        ("joint_speed_change_rms", 0.18, 0.25), ("target_change_rms", 0.10, 0.02),
        ("short_taps_per_foot_s", 0.10, 0.5), ("slip_m_s", 0.16, 0.04), ("vertical_speed_rms", 0.06, 0.02)))
    quality = (-smooth + 0.14 * stats["four_strides"] / 20 + 0.10 * w["diagonal_fraction"]
               - 1.5 * abs(w["cruise_m_s"] - 0.5))
    qualifies = stats["balanced"] >= 18 and 0.45 <= w["cruise_m_s"] <= 0.55
    return (int(qualifies), min(stats["success"], 19), quality, stats["success"])


def compare_walk(task, out, runner, vec, actors, state, motion):
    """Parallel trials share offsets. Evaluate the same saved weights in every cohort."""
    cfg = vec.unwrapped.cfg
    info = runner.load(str(out / "best.pt"), map_location=vec.unwrapped.device)
    runner.alg.eval_mode()
    relay.apply(cfg, info["parameters"])
    initial = cfg.walk_alpha, cfg.walk_lift
    seeds = list(range(320000 + state["updates"], 320020 + state["updates"]))
    candidates = []
    for group in (
        [initial, (0.96, 0), (0.9, 0), (0.82, 0), (0.72, 0), (0.60, 0)],
        [(a, f) for a in (1.0, 0.90, 0.76) for f in (0.16, 0.32)],
    ):
        settings = group * 20 + [initial] * (vec.unwrapped.num_envs - 120)
        motion.probes = motion.scale.new_tensor(settings).split(1, dim=1)
        rows = relay.evaluate(task, vec, actors, [seed for seed in seeds for _ in group], 0)
        for index, (alpha, lift) in enumerate(group):
            trials = rows[index::len(group)]
            stats = summary(trials)
            rank = score(stats, state["baseline"])
            candidates.append(dict(alpha=alpha, lift=lift, score=rank, summary=stats, trials=trials))
            print("Walk comparison", alpha, lift, rank, stats["walk"], flush=True)
    motion.probes = None
    picked = max(candidates, key=lambda c: c["score"])
    if not picked["score"][0] or picked["summary"]["success"] < 18:
        picked = candidates[0]
    cfg.walk_alpha, cfg.walk_lift = picked["alpha"], picked["lift"]
    name = f"walk-comparison-{state['updates']:05}.json"
    record = dict(report=name, updates=state["updates"], parent=state["best_updates"],
                  parent_sha256=state["best_sha256"], parameters=relay.settings(cfg), deployment_ready=False,
                  code={p.name: relay.digest(p) for p in (Path(__file__), Path(relay.__file__))})
    relay.save(out / name, dict(**record, candidates=candidates))
    state.setdefault("comparisons", []).append(record)
    print("Continuing from selected walk", record, flush=True)


def experiment(task, args, out, runner, vec):
    env = vec.unwrapped
    cfg = env.cfg
    limit = budget(task)
    cfg.prep_relay_updates = TOTAL - limit
    cfg.frozen_stair_hash = STAIR_HASH
    source = task.ROOT / "runs/relay/best.pt"
    actor = runner.alg.actor
    actors = (relay.load_actor(task, actor, relay.RECOVERY, env.device), actor,
              relay.load_actor(task, actor, STAIR, env.device))
    motion = env.prep_motion = Motion(task, env, limit)
    env.last_progress_notice = time.monotonic()
    state_file = out / "status.json"
    if args.mode == "demo":
        info = runner.load(str(out / "best.pt"), load_cfg={"actor": True}, map_location=env.device)
        relay.apply(cfg, info["parameters"])
        runner.alg.eval_mode()
        relay.evaluate(task, vec, actors, [310001], 0, demo=True)
        return
    if args.mode == "resume":
        state = json.loads(state_file.read_text())
        if (state["state"] != "training" or state["limit_new_updates"] != limit
                or relay.digest(out / "latest.pt") != args.resume_sha256
                or relay.digest(out / "best.pt") != state["best_sha256"]):
            raise ValueError("Expected an intact reviewed gait run")
        last = state["history"][-1]
        updates, count, lr = state["updates"], last["next_updates"], last["next_lr"]
        restore = "best.pt" if last["restored"] else "latest.pt"
        info = runner.load(str(out / restore), map_location=env.device)
        if info["new_updates"] != (state["best_updates"] if last["restored"] else updates):
            raise ValueError("Gait checkpoint update mismatch")
        relay.apply(cfg, info["parameters"])
        motion.strength = last["next_strength"]
        state.setdefault("resumes", []).append(dict(
            updates=updates, latest_sha256=args.resume_sha256, comparison=args.review_walk,
            code={p.name: relay.digest(p) for p in (Path(__file__), Path(relay.__file__))},
        ))
        if args.review_walk:
            compare_walk(task, out, runner, vec, actors, state, motion)
            lr = min(lr, 0.000004)
            count = min(200, limit - updates)
    else:
        info = runner.load(str(source), map_location=env.device)
        if (runner.current_learning_iteration != cfg.prep_relay_updates - 1 or not runner.alg.optimizer.state
                or info["workflow"] != "stair_prep" or info["source_sha256"] != relay.HASHES[relay.WALK]):
            raise ValueError("Missing relay training state")
        relay.apply(cfg, info["parameters"])
        cfg.transfer_seconds = 0.06
        updates = count = 0
        lr = 0.000006
        state = dict(run=args.run, workflow=task.WORKFLOW, relay_updates=cfg.prep_relay_updates, combined_limit=TOTAL,
                     limit_new_updates=limit, history=[], deployment_ready=False, run_seed=42,
                     files={str(p.relative_to(relay.BASE.parent)): relay.digest(p) for p in
                            (source, STAIR, relay.RECOVERY, Path(__file__).resolve(), Path(relay.__file__).resolve(),
                             task.ROOT / "d1_stairs.py", task.ROOT / "stair_assets.py")})
    state.update(state="training", updates=updates, combined_updates=cfg.prep_relay_updates + updates)
    relay.save(state_file, state)
    relay.announce(task, f"Prep gait +{updates}/{limit}, {state['combined_updates']}/{TOTAL} combined. Stair frozen.")
    while True:
        start = time.monotonic()
        ends = {}
        if count:
            with torch.no_grad():
                actor.distribution.std_param.clamp_(0.06, 0.13)
            ends = relay.learn(task, vec, runner, actors, count, 0, lr, updates, out)
            updates += count
        runner.current_learning_iteration = updates - 1
        runner.alg.eval_mode()
        relay.checkpoint(task, runner, out / "latest.pt", updates, cfg)
        first = 300000 + len(state["history"]) * 20
        rows = relay.evaluate(task, vec, actors, list(range(first, first + 20)), 0)
        stats = summary(rows)
        baseline = state.setdefault("baseline", stats)
        rank = score(stats, baseline)
        name = f"monitor-{updates:05}.json"
        relay.save(out / name, dict(updates=updates, parameters=relay.settings(cfg), summary=stats, trials=rows,
                                   height_m=0.15, deployment_ready=False))
        if "best_score" not in state or rank > tuple(state["best_score"]):
            relay.checkpoint(task, runner, out / "best.pt", updates, cfg)
            state.update(best_updates=updates, best_score=rank, best_parameters=relay.settings(cfg),
                         best_sha256=relay.digest(out / "best.pt"))
        restored = False
        strength, new_lr = motion.strength, lr
        if updates == limit:
            count, decision = 0, "Combined budget exhausted"
        elif stats["success"] < 16 or stats["balanced"] < 15:
            if state["best_updates"] != updates:
                info = runner.load(str(out / "best.pt"), map_location=env.device)
                relay.apply(cfg, info["parameters"])
                restored = True
            strength, new_lr = max(0.45, strength * 0.80), max(0.000002, lr * 0.75)
            count, decision = 160, "Protect stable walking and reduce policy drift"
        elif stats["success"] < 19:
            count, decision = 200, "Consolidate the moving transfer"
            new_lr = max(0.000002, lr * 0.92)
        else:
            count, decision = 320, "Refine foot timing and smoothness"
            strength = min(1.65, strength + 0.06)
        count = min(count, limit - updates)
        state["history"].append(dict(updates=updates, report=name, metrics=stats, lr=lr, strength=motion.strength,
                                     training_terminations=ends, restored=restored, next_updates=count, next_lr=new_lr,
                                     next_strength=strength, decision=decision, elapsed_seconds=time.monotonic() - start))
        state.update(updates=updates, combined_updates=cfg.prep_relay_updates + updates,
                     state="training" if count else "validating")
        relay.save(state_file, state)
        message = (f"Prep gait +{updates}/{limit}, {state['combined_updates']}/{TOTAL} combined. "
                   f"{stats['success']}/20 handoffs. {decision}. Next block {count}.")
        relay.report(task, state, message)
        relay.announce(task, message)
        env.last_progress_notice = time.monotonic()
        if not count:
            break
        lr, motion.strength = new_lr, strength

    for label, checkpoint in (("final", out / "best.pt"), ("reference", source), ("final-latest", out / "latest.pt")):
        if label == "final-latest" and state["best_updates"] == updates:
            continue
        info = runner.load(str(checkpoint), load_cfg={"actor": True}, map_location=env.device)
        relay.apply(cfg, info["parameters"])
        cfg.transfer_seconds = 0.06
        runner.alg.eval_mode()
        rows = relay.evaluate(task, vec, actors, list(range(310000, 310020)), 0)
        result = summary(rows)
        relay.save(out / f"{label}.json", dict(updates=info["new_updates"], checkpoint_sha256=relay.digest(checkpoint),
                                               parameters=relay.settings(cfg), summary=result, trials=rows,
                                               deployment_ready=False))
        state[label] = result
    state.update(state="completed")
    relay.save(state_file, state)
    message = f"Prep gait finished at {TOTAL} combined. Selected +{state['best_updates']}, {state['final']['success']}/20."
    relay.report(task, state, message)
    relay.announce(task, message)
