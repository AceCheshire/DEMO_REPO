"""PPO on a bounded correction with causal proprioception, supervised only during simulation."""
import math
import os
import time

import numpy as np
import torch
from torch import nn

from gait_reference import Diagonal
import pilot
import relay

HISTORY = 20
STD = .14
LIMIT = 6000


class Correction(nn.Module):
    """Keep baseline actor inputs intact. Predict load, signed moments and relative cargo motion."""
    def __init__(self):
        super().__init__()
        self.encoder = nn.Sequential(nn.Linear(225, 128), nn.ELU(), nn.Linear(128, 64), nn.ELU())
        self.estimate = nn.Linear(64, 10)
        self.action = nn.Sequential(nn.Linear(74, 64), nn.ELU(), nn.Linear(64, 12))
        nn.init.zeros_(self.action[-1].weight)
        nn.init.zeros_(self.action[-1].bias)
        self.value = nn.Sequential(nn.Linear(235, 256), nn.ELU(), nn.Linear(256, 128), nn.ELU(), nn.Linear(128, 1))

    def forward(self, state):
        code = self.encoder(state)
        estimate = self.estimate(code)
        mean = self.action(torch.cat([code, estimate], 1))
        return mean, estimate


class LoadedMotion(pilot.Motion):
    def __init__(self, task, env, payload, net, walk):
        super().__init__(task, env, LIMIT)
        self.payload, self.net = payload, net
        self.reference = Diagonal(self, payload.plan["settings"], walk)
        self.knees = [env.scene["robot"].body_names.index(leg + "_KNEE_LINK") for leg in ("FR", "FL", "RR", "RL")]
        self.front = payload.plan.get("front_bias_rad", 0.)
        if self.front:
            assert self.front == .06 and payload.bottles and payload.plan["clearance_reward"]
            self.bias = self.scale.new_tensor([0., -.52 * self.front, self.front] * 2 + [0.] * 6)
        self.balance_weight, self.goal_ticks, self.goal_height = 1., 5, .022
        self.training = self.capture = self.correct = False
        self.reset()

    def reset(self):
        super().reset()
        self.history = self.scale.new_zeros(self.env.num_envs, HISTORY, 45)
        self.lost = self.count.bool()
        self.loss_tick = torch.full_like(self.count, -1)
        self.loss_phase = torch.full_like(self.count, -4)
        self.peak_tilt = self.count.clone()
        self.motion_risk = self.count.clone()
        self.cargo_frames = []
        self.seen = self.count.clone()
        self.err = self.count.clone()
        self.filtered_speed = self.count.clone()

    def command(self, walking, obs):
        base = super().command(walking, obs)
        self.history = self.history.roll(1, dims=1)
        reset = self.env.episode_length_buf == 0
        self.history[reset] = 0
        self.history[:, 0] = obs["policy"]
        avgs = self.history.unflatten(1, (4, 5)).mean(2).flatten(1)
        self.features = torch.cat([obs["policy"], avgs], 1)
        mean, est = self.net(self.features)
        self.prediction = est[:, :5]
        self.raw = mean + torch.randn_like(mean) * STD if self.training else mean
        self.logp = -.5 * ((self.raw - mean) / STD).square().sum(1)
        # Use no correction during passive startup. The relay supplies the handover blend.
        if not self.correct:
            return base
        delta = .085 * self.raw.tanh()
        if self.front:
            delta = (delta + self.reference.weight * self.bias).clamp(-.085, .085)
        return base + delta / self.scale

    def rise_action(self, standing):
        """Keep acquisition and the existing 0.6 s blend intact. No privileged cargo observation."""
        if not self.correct:
            return standing
        assert self.payload.plan["powered_rise"]
        return standing + (self.cmd.phase == -1)[:, None] * (.085 * self.raw.tanh() / self.scale)

    def measure(self, action, live=None):
        truth, risk, lost = self.payload.sample()
        self.truth = truth
        tilt = torch.acos((-self.data.projected_gravity_b.torch[:, 2]).clamp(-1., 1.))
        if live is not None:
            first = live & lost & ~self.lost
            self.loss_tick[first] = self.env.episode_length_buf[first].to(self.loss_tick.dtype)
            self.loss_phase[first] = self.cmd.phase[first].to(self.loss_phase.dtype)
            self.lost |= live & lost
            self.peak_tilt = self.peak_tilt.maximum(tilt * live)
            self.motion_risk = self.motion_risk.maximum(live * risk)
            self.seen += live
            self.err += live * (self.prediction - truth).abs().mean(1)
            if self.capture and self.payload.bottles:
                poses = torch.stack([o.root_link_pose_w.torch[0] for o in self.payload.objects])
                poses[:, :3] -= self.env.scene.env_origins[0]
                self.cargo_frames.append(poses)
            return super().measure(action, live)
        self.lost &= self.env.episode_length_buf > 0
        first_loss = lost & ~self.lost
        self.lost |= lost
        gait = super().measure(action)
        moving = self.cmd.phase == 2
        # Keep minimizing instability after the first large impulse. Count an ejection once.
        cost = 12 * tilt.square() + 9 * risk.clamp(0, 2) + .2 * self.raw.square().mean(1) + 3 * self.lost
        self.active = moving * (1. - self.cmd.share)
        if self.payload.plan.get("clearance_reward"):
            # Lane height is relative to the flat platform. Only the training reward uses link poses.
            z = self.data.body_pos_w.torch[:, self.knees, 2] - self.env.scene.env_origins[:, 2:3]
            low = ((.18 - z.amin(1)) / .04).clamp(0, 2)
            vx = self.data.root_lin_vel_w.torch[:, 0]
            self.filtered_speed = torch.where(moving, torch.lerp(self.filtered_speed, vx, .065), 0.)
            excess = ((self.filtered_speed - self.cmd.vel_command_b[:, 0] - .02) / .08).clamp(0, 2)
            cost += 24 * low.square() + 5 * excess.square()
        if self.payload.plan.get("powered_rise"):
            rising = self.cmd.phase == -1
            weight = ((self.env.episode_length_buf * self.env.step_dt - 3.5) / .6).clamp(0, 1)
            self.active += rising * weight
            rate = self.data.root_ang_vel_b.torch[:, :2].square().sum(1)
            cost_rise = cost + .6 * rate.clamp_max(25) + 12 * risk.clamp(0, 2)
            gait -= rising * (self.env.step_dt * cost_rise + 8 * first_loss)
        return gait - moving * (self.env.step_dt * cost + 5 * first_loss)

    def trial(self, i):
        return dict(super().trial(i), lost=bool(self.lost[i]), peak_tilt_deg=math.degrees(float(self.peak_tilt[i])),
                    first_loss_s=float(self.loss_tick[i]) * self.env.step_dt if self.lost[i] else None,
                    first_loss_phase=int(self.loss_phase[i]) if self.lost[i] else None,
                    peak_cargo_risk=float(self.motion_risk[i]), mean_estimation_error=float(self.err[i] / self.seen[i]))


def optimize(net, opt, batch, bootstrap, preflight=False):
    state, critic, raw, lp, value, rew, done, weights, truth = [torch.stack(x) for x in zip(*batch)]
    with torch.no_grad():
        target = torch.zeros_like(value)
        gae = 0.
        for t in reversed(range(len(batch))):
            valid = 1. - done[t].float()
            delta = rew[t] + .99 * valid * bootstrap - value[t]
            gae = delta + .99 * .95 * valid * gae
            target[t] = gae + value[t]
            bootstrap = value[t]
        n = weights.sum().clamp_min(1.)
        adv = target - value
        adv -= (weights * adv).sum() / n
        adv /= ((weights * adv.square()).sum() / n + 1.e-6).sqrt()
    x, c, a, old, ret, w, y, advantage = [
        v.flatten(0, 1) for v in (state, critic, raw, lp, target, weights, truth, adv)]
    for _ in range(4):
        for idx in torch.randperm(len(x), device=x.device).chunk(4):
            mean, est = net(x[idx])
            mu, lv = est.chunk(2, 1)
            lv = lv.clamp(-4, 3)
            aux = ((mu - y[idx]).square() * (-lv).exp() + lv).mean()
            new = -.5 * ((a[idx] - mean) / STD).square().sum(1)
            ratio = (new - old[idx]).clamp(-5, 5).exp()
            clipped = ratio.clamp(.8, 1.2)
            pg = torch.minimum(ratio * advantage[idx], clipped * advantage[idx])
            policy = -(pg * w[idx]).sum() / w[idx].sum().clamp_min(1.)
            value_loss = (net.value(c[idx]).flatten() - ret[idx]).square().mean()
            loss = policy + .5 * value_loss + .10 * aux + .01 * mean.square().mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 1., error_if_nonfinite=True)
            if preflight:
                assert torch.isfinite(loss) and not opt.state
                if w[idx].sum() > 0 and net.action[-1].weight.grad.abs().sum() > 0:
                    return dict(loss=float(loss.detach()), policy_samples=int((w[idx] > 0).sum()))
                continue
            opt.step()
    if preflight:
        raise RuntimeError("No active stair policy gradient")
    return dict(policy=float(policy.detach()), value=float(value_loss.detach()), estimation=float(aux.detach()))


def learn(task, vec, actors, motion, opt, root, out, preflight=False):
    plan, env, net = motion.payload.plan, motion.env, motion.net
    stair = plan.get("stage") == "stair"
    limit = 12000 if stair else LIMIT
    assert env.num_envs == plan["num_envs"] == 512 and plan["plan_version"] == (3 if stair else 2)
    assert (preflight or os.environ["D1_METHOD"] == "A") and 0 < plan["count"] <= limit - plan["spent"]
    assert all(not p.requires_grad for a in actors for p in a.parameters())
    motion.payload.set_load(training=True)
    env.cfg.mission_training, env.cfg.mission_testing = True, False
    motion.training, motion.correct = True, not stair
    if not plan.get("checkpoint_sha256"):
        torch.manual_seed(42 + plan["spent"])
    obs, _ = vec.reset()
    motion.reset()
    terms = torch.zeros(len(env.termination_manager.active_terms), device=env.device)
    started, history, skipped = time.monotonic(), [], 0
    print("Stage A load PPO ready", plan, flush=True)
    while len(history) < plan["count"] and (preflight or time.time() < int(os.environ["D1_STOP_EPOCH"]) - 25):
        with torch.no_grad():
            batch = []
            for _ in range(24):
                act = relay.control(motion.cmd, obs, *actors)
                extra = motion.measure(act)
                critic = obs["critic"].clone()
                value = net.value(critic).flatten()
                obs, rew, done, _ = vec.step(act)
                reward = rew.flatten() + extra
                if stair:
                    reward = motion.after_step(reward)
                    done = done.bool().flatten() | motion.lost
                if not (torch.isfinite(reward).all() and torch.isfinite(critic).all()
                        and torch.isfinite(obs["policy"]).all() and torch.isfinite(motion.truth).all()):
                    raise RuntimeError("Nonfinite rollout")
                batch.append((motion.features, critic, motion.raw, motion.logp, value, reward,
                              done.flatten().clone(), motion.active, motion.truth))
                if done.any():
                    for i, name in enumerate(env.termination_manager.active_terms):
                        terms[i] += env.termination_manager.get_term(name).sum()
            bootstrap = net.value(obs["critic"]).flatten()
            active = float(torch.stack([x[7] for x in batch]).sum())
        if active < 1:
            skipped += 1
            if skipped > 130:
                raise RuntimeError("No active control samples. Inspect recovery and handoff")
            continue
        if preflight:
            if active < 1000 and skipped < 60:
                skipped += 1
                continue
            check = optimize(net, opt, batch, bootstrap, preflight=True)
            assert not opt.state and all(not p.requires_grad for a in motion.preps for p in a.parameters())
            return dict(check, updates=0, num_envs=env.num_envs, active=active, rollout_steps=24,
                        load_enabled=int(motion.payload.enabled.sum()), skipped_rollouts=skipped,
                        termination_counts=dict(zip(env.termination_manager.active_terms, terms.int().tolist())))
        losses = optimize(net, opt, batch, bootstrap)
        spent = plan["spent"] + len(history) + 1
        elapsed = time.monotonic() - started
        history.append(dict(updates=spent, seconds=elapsed, active=active, losses=losses))
        if len(history) == 1 or len(history) % 10 == 0 or len(history) == plan["count"]:
            free, total = torch.cuda.mem_get_info()
            print(f'Load PPO {spent}/{limit}, {(total-free)//2**20} MiB used, {env.num_envs} envs, {losses}',
                  flush=True)
    assert history
    data = dict(cumulative=spent, updates=len(history), plan=plan, history=history, skipped_rollouts=skipped,
                num_envs=env.num_envs, rollout_steps=24, transitions_per_update=24 * env.num_envs,
                termination_counts=dict(zip(env.termination_manager.active_terms, terms.int().tolist())),
                deployment_ready=False)
    relay.save(out / "progress.json", data)
    torch.save(dict(net=net.state_dict(), optimizer=opt.state_dict(), updates=spent, plan=plan,
                    rng=torch.get_rng_state(), cuda_rng=torch.cuda.get_rng_state(), deployment_ready=False),
               out / "latest.pt")
    return dict(updates=spent, sha256=relay.digest(out / "latest.pt"), deployment_ready=False)


def proceed(task, vec, actors, payload, root, out, mode):
    plan, env = payload.plan, vec.unwrapped
    torch.manual_seed(42)
    net = Correction().to(env.device)
    opt = torch.optim.Adam(net.parameters(), lr=plan["rate"])
    assert (root / "correction.pt").is_file() == bool(plan.get("checkpoint_sha256"))
    if (root / "correction.pt").is_file():
        saved = torch.load(root / "correction.pt", weights_only=True, map_location=env.device)
        assert relay.digest(root / "correction.pt") == plan["checkpoint_sha256"]
        for k in ("project", "manifest", "plan_version"):
            assert saved["plan"][k] == plan[k]
        net.load_state_dict(saved["net"])
        opt.load_state_dict(saved["optimizer"])
        assert opt.state
        if mode == "train":
            assert saved["updates"] == plan.get("parent_spent", plan["spent"])
            if saved["updates"] == plan["spent"]:
                torch.set_rng_state(saved["rng"].cpu())
                torch.cuda.set_rng_state(saved["cuda_rng"].cpu(), env.device)
            else:
                # A rollback restores the optimizer but must not replay the identical exploration stream.
                assert saved["updates"] < plan["spent"]
                torch.manual_seed(42 + plan["spent"])
                print("Rollback exploration seed", 42 + plan["spent"], flush=True)
            print("Resumed correction and Adam", saved["updates"], plan["checkpoint_sha256"], flush=True)
        for g in opt.param_groups:
            g["lr"] = plan["rate"]
    motion = env.prep_motion = LoadedMotion(task, env, payload, net, actors[1])
    if mode == "train":
        return learn(task, vec, actors, motion, opt, root, out)
    seeds = list(range(plan["seed"], plan["seed"] + 20))
    results = {}
    for key in (["walk", "candidate"] if mode == "review" else ["walk"]):
        motion.capture = motion.correct = key == "candidate"
        rows = relay.evaluate(task, vec, actors, seeds, 0)
        for row in rows:
            row["relay_success"] = row["success"]
            row["success"] = row["success"] and not row["walk"]["lost"]
        stats = pilot.prep_gait.summary(rows)
        results[key] = stats
        relay.save(out / f"{key}.json", dict(stats=stats, trials=rows))
        print("Load evaluation", key, stats, flush=True)
        if motion.capture:
            frames, live = zip(*motion.frames)
            mask = torch.stack(live).bool()
            poses = torch.stack(frames)[mask].cpu().numpy()
            cargo = torch.stack(motion.cargo_frames)[mask].cpu().numpy() if payload.bottles else np.empty((0,))
            assert np.isfinite(poses).all() and np.isfinite(cargo).all()
            offset = [] if payload.bottles else payload.offset[0].cpu().tolist()
            np.savez_compressed(out / "poses.npz", poses=poses, names=env.scene["robot"].body_names,
                                cargo=cargo, offset=offset)
    return results
