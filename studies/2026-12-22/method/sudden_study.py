"""Sudden stopping and restart tests. Reuse frozen D1 policies, never overwrite checkpoints."""

import hashlib
import json
from pathlib import Path

import numpy as np
import torch

import route
import stride
import switchback
from restart_study import STOP, Stop

LIBRARY = "flight-train09/long3/library.json"
SOURCE = "course-122001-5000us"


def source(home):
    folder = home.parent / "6.3-movetilt" / "B_support" / "runs" / SOURCE
    bank = np.load(folder / "states.npz")
    rows = json.loads((folder / "complete.json").read_text())["result"]["rows"]
    ix = np.array(
        [i for i, r in enumerate(rows) if r["arm"] == "bare" and bank["mid_valid"][i] and bank["upper_valid"][i]]
    )
    assert len(ix) == 111
    return bank, rows, ix


def state_from_recording(x):
    # Earlier recordings contain two inactive rig entries between the unloaded D1's root and joints.
    return np.concatenate((x[:, :13], x[:, 39:63]), 1)


def place(d, rows):
    route.locate(d.env, rows)
    d.origin = d.env.scene.env_origins.clone()
    d.direction = 1.0 - 2.0 * d.env.scene.terrain.terrain_levels.float()
    d.frame(False)


def view(d):
    return torch.cat((d.d.body_pos_w.torch - d.origin[:, None], d.d.body_quat_w.torch), 2).clone()


def describe(d):
    valid, level, force = d.support()
    contact = d.sensor.data.contact_pos_w.torch[:, d.contacts, 0] - d.origin[:, None]
    return dict(
        state=d.state(), level=level, valid=valid, rpy=d.rpy(), q=d.q(), feet=d.feet(), contact=contact, force=force
    )


def as_array(x):
    return x.detach().cpu().numpy() if torch.is_tensor(x) else np.asarray(x)


def capture(d, p, home, out, spec):
    s, rows, eligible = source(home)
    stage = spec.get("stage", "mid")
    start = spec.get("first", 0)
    options = spec.get("brakes", STOP)
    count = min(spec.get("count", d.n // len(options)), len(eligible) - start)
    assert 0 < count * len(options) <= d.n
    ids = np.arange(d.n) % (count * len(options))
    ix = eligible[ids // len(options) + start]
    experiment = [options[i % len(options)] for i in ids]
    place(d, [rows[i] for i in ix])
    raw = s[stage][ix]
    cue = state_from_recording(raw)
    d.restore(d.tensor(cue))
    err = float((d.state() - d.tensor(cue)).abs().max())
    assert err < 1e-4
    d.env.action_manager.action[:] = d.tensor(raw[:, 63:])
    saved = []
    opt = ids % len(options)
    record = spec.get("film", False)
    p.hold(experiment, (lambda: saved.append(view(d))) if record else None)
    data = dict(
        **describe(d),
        braking=p.stops,
        prev=p.brake_target,
        cue=cue,
        memory=raw[:, 63:],
        seed=[rows[i]["seed"] for i in ix],
        index=ix,
        opt=opt,
        lag=[b for _, b in experiment],
        row=d.env.scene.terrain.terrain_levels,
        col=d.env.scene.terrain.terrain_types,
    )
    if record:
        np.savez_compressed(
            out / "brake.npz",
            frames=torch.stack(saved).cpu().numpy()[:, : count * len(options)],
            names=d.rob.body_names,
        )
    z = {k: as_array(x)[: count * len(options)] for k, x in data.items()}
    np.savez_compressed(out / "states.npz", **z)
    h = z["braking"]
    ok = h[:, 0] > 0
    bounded = ok & (h[:, 7] <= 28.01) & (h[:, 6] <= 33.501)
    summary = []
    for j, option in enumerate(options):
        subset = z["opt"] == j
        summary.append(
            dict(
                option=option,
                total=count,
                held=int(sum(ok & subset)),
                bounded=int(sum(bounded & subset)),
                hit=int(sum(h[subset, 4])),
                tilt=int(sum(h[subset, 5])),
                speed=int(sum(h[subset, 7] > 28.01)),
            )
        )
    levels, n = np.unique(z["level"][bounded], axis=0, return_counts=True)
    print("Brakes", [(r["held"], r["bounded"]) for r in summary], "levels", levels.tolist(), n.tolist(), flush=True)
    return dict(
        brakes=summary,
        start=start,
        max_restore_error=err,
        sources=count,
        valid_cues=int(np.unique(z["seed"][bounded]).size),
        source=SOURCE,
        stage=stage,
    )


@torch.no_grad()
def run(task, vec, runner, actors, root, out, spec):
    home = out.parents[2]
    if spec.get("pose_intervention"):
        # The interactive launcher reloads controllers between jobs. Include
        # the offline kinematics in that refresh before recording its digest.
        import importlib
        import interrupt_audit

        assert Path(interrupt_audit.__file__).resolve() == home / "interrupt_audit.py"
        importlib.reload(interrupt_audit)
    p = Stop(task, vec.unwrapped, actors)
    d = stride.Gait(task, vec.unwrapped)
    d.fast = True
    d.audit_motion = True
    if spec["sudden"] == "capture":
        results = capture(d, p, home, out, spec)
    elif spec["sudden"] == "fit":
        results = fit(d, p, home, out, spec)
    elif spec["sudden"] == "prune":
        results = prune(d, p, home, out, spec)
    elif spec["sudden"] == "price":
        results = benchmark(d, p, home, out, spec)
    else:
        results = study(d, p, home, out, spec)
    results.update(
        physics_dt=d.dt,
        control_dt=stride.DT,
        trials_per_batch=d.n,
        ppo_updates=0,
        sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    )
    if spec.get("pose_intervention"):
        results["geometry_sha256"] = hashlib.sha256((home / "interrupt_audit.py").read_bytes()).hexdigest()
    return results


def read_bank(home, name, screen="holds", marker="mid"):
    old, rows, _ = source(home)
    folder = (home / "runs" / name).resolve()
    assert folder.is_relative_to(home / "runs")
    if screen == "first_hold":
        # A diagnostic using measured state alone. Do not restore the gait clock.
        a = np.load(folder / "events.npz")
        ids = np.flatnonzero(a["first_assigned"])
        n = len(ids)
        state = a["first_hold_state"][ids]
        level = a["first_stop"][ids, None] + np.array([1, 1, 0, 0])
        return dict(
            state=state,
            prev=np.zeros((n, 12)),
            level=level,
            cue=state.copy(),
            memory=np.zeros((n, 12)),
            lag=np.zeros(n),
            braking=np.zeros((n, 12)),
            index=ids,
            seed=ids,
            row=(a["direction"][ids] < 0),
            col=ids // 2 % 8,
            previous=np.zeros((n, 4, 3)),
        )
    if screen == "moving":
        # Uninterrupted control diagnostic. This is not a held stance and
        # must never be included in a restart denominator.
        a = np.load(folder / "cues.npz")
        ids = np.flatnonzero(a[marker + "_valid"])
        st = a[marker][ids]
        n = len(st)
        return dict(
            state=st[:, :37],
            cue=st[:, :37],
            prev=np.zeros((n, 12)),
            index=ids,
            memory=st[:, 37:],
            level=np.zeros((n, 4)),
            previous=np.zeros((n, 4, 3)),
            lag=np.zeros(n),
            seed=a["seeds"][ids],
            row=(a["direction"][ids] < 0),
            col=a["column"][ids],
            braking=np.zeros((n, 12)),
        )
    if screen == "grid":
        # This branch is used only for building OFFLINE labels.
        a = np.load(folder / "grid.npz")
        keep = a["ready"] & (a["level"][:, :, 2] >= 3) & (a["level"][:, :, 2] <= 11)
        rows = {
            k: a[k][keep]
            for k in (
                "state",
                "prev",
                "level",
                "cue",
                "memory",
                "braking",
                "index",
                "lag",
                "row",
                "col",
                "seed",
                "previous",
            )
        }
        return rows
    if (folder / "plans.npz").exists():
        a = np.load(folder / "plans.npz")
        ids = a["index"]
        cue = old["mid"][ids]
        return dict(
            state=state_from_recording(a["state"]),
            prev=a["target"],
            level=a["initial"],
            cue=state_from_recording(cue),
            memory=cue[:, 63:],
            braking=a["braking"],
            index=ids,
            lag=a["lag"] // 20,
            seed=a["origin"],
            row=np.array([rows[i]["direction"] < 0 for i in ids]),
            col=np.array([rows[i]["column"] for i in ids]),
            previous=np.zeros((len(ids), 4, 3)),
        )
    if (folder / "course.npz").exists():
        a = np.load(folder / "course.npz")
        stages = json.loads((folder / "result.json").read_text())["stages"]
        level = [x["level"] for x in stages if x["hold"]][-1]
        assert 1 <= level < 13
        ids = np.flatnonzero(a["good"] & a["coverage"].all((0, 2)))
        z = a["holds"][-1, ids]
        n = len(z)
        return dict(
            state=z[:, :37],
            prev=z[:, 37:49],
            level=np.tile([level + 1] * 2 + [level] * 2, (n, 1)),
            cue=z[:, :37],
            memory=np.zeros((n, 12)),
            lag=np.zeros(n),
            braking=np.zeros((n, 12)),
            index=ids,
            seed=ids,
            row=(ids % 2),
            col=ids // 2 % 8,
            previous=a["previous"][-1, ids],
        )
    a = np.load(folder / "states.npz")
    chosen = np.flatnonzero(a["braking"][:, 0] > 0)
    if screen in ("bounded", "unique"):
        chosen = chosen[(a["braking"][chosen, 7] <= 28.01) & (a["braking"][chosen, 6] <= 33.501)]
    if screen == "ready":
        chosen = np.flatnonzero(a["ready"] & (a["level"][:, 2] >= 3) & (a["level"][:, 2] <= 11))
    if screen in ("unique", "first"):
        chosen = chosen[np.unique(a["seed"][chosen], return_index=True)[1]]
    b = {
        k: a[k][chosen]
        for k in ("state", "prev", "level", "cue", "memory", "braking", "index", "lag", "row", "col", "seed")
    }
    b["previous"] = np.zeros((len(chosen), 4, 3))
    return b


def stack_banks(home, spec):
    parts = []
    for i, group in enumerate(spec["banks"]):
        if isinstance(group, str):
            group = dict(file=group)
        b = read_bank(home, group["file"], group.get("screen"), group.get("marker", "mid"))
        ids = np.arange(len(b["state"]))
        if group.get("shuffle"):
            ids = np.random.default_rng(group["shuffle"]).permutation(ids)
        if "ids" in group:
            ids = np.array(group["ids"])
        start = group.get("start", 0)
        ix = ids[start : start + group.get("n", len(ids))]
        assert len(ix) and ("n" not in group or len(ix) == group["n"])
        parts.append(dict(group=np.full(len(ix), i), source_index=ix, **{k: x[ix] for k, x in b.items()}))
    return {k: np.concatenate([part[k] for part in parts]) for k in parts[0]}


def load_start(d, p, bank):
    n = d.n
    assert len(bank["state"]) == n
    terrain = d.env.scene.terrain
    terrain.terrain_levels[:] = d.tensor(bank["row"]).long()
    terrain.terrain_types[:] = d.tensor(bank["col"]).long()
    terrain.env_origins[:] = terrain.terrain_origins[terrain.terrain_levels, terrain.terrain_types]
    d.origin = d.env.scene.env_origins.clone()
    d.direction = 1.0 - 2.0 * terrain.terrain_levels.float()
    d.frame(False)
    s = d.tensor(bank["state"])
    d.restore(s)
    p.reset()
    p.supported()
    error = float((d.state() - s).abs().max())
    assert error < 0.0001
    return error


class Reference:
    """Use the existing feedback law with per-lane stride clocks and optional measured first anchors."""

    def __init__(self, d, home, cfg, level, spec):
        self.d = d
        self.spec = spec
        self.cfg = cfg

        def get(key, default=0.0):
            return d.tensor([item.get(key, default) for item in cfg])

        self.param = get
        library = switchback.parameters(dict(library=spec.get("library", LIBRARY)), home, d.n)
        self.names = ("restart", "push_off", "stair", "crest", "flat", "approach")
        levels = np.asarray(level).astype(int)
        # A short route must keep holding its own final placement while
        # other lanes are still climbing. Repeating 15 -> 16 starts the
        # landing step again and prevents a sustained hold.
        self.final_index = d.tensor(15 - levels).long()
        root = d.xyz().clone()
        feet = d.feet().clone()
        # A straight flight permits climbing on the line through the
        # stopped base. Do not force an unnecessary lateral step to y=0.
        guide = (get("line") * root[:, 1]).clamp(-0.22, 0.22)
        line = torch.stack((d.zeros, guide, d.zeros), 1)
        self.adaptive = any("follow_x" in row for row in cfg)
        if self.adaptive:
            self.offset_x = (root[:, 0] - stride.DEPTH * d.tensor(levels) - 0.040).clamp(-0.09, 0.08)
            self.offset_y = (root[:, 1] - 0.015).clamp(-0.10, 0.10)
            self.angle = (d.rpy()[:, 2] - 0.05).clamp(-0.16, 0.16)
            # The second diagonal has to carry the robot until the first
            # feet land. Shallow positions require a longer reach.
            depth = feet[:, :, 0] - stride.DEPTH * (d.tensor(levels)[:, None] - (1 - d.front) / 2)
            self.long_reach = (0.188 - depth[:, 1]).maximum(0.150 - depth[:, 2]).clamp(0.0, 0.12)
            self.split = (depth[:, 1] - depth[:, 0]).clamp(-0.12, 0.12)
        count = 16 - min(levels)
        assert 3 <= min(levels) and max(levels) <= 11
        self.start = get("wait")
        self.ids = d.ids
        self.periods, self.edges = [], [self.start]
        self.local = []
        self.pair = []
        self.flip = get("flip").bool()
        self.root = root
        self.feet = feet
        # Cache a pair of foothold references for each stride. The flight geometry is known.
        for k in range(count):
            lv = (levels + k).clip(max=15)
            phase = np.where(lv >= 14, 4, np.where(lv == 13, 3, min(k, 2)))
            phase = np.where((phase == 1) & np.array([c.get("plain", False) for c in cfg]), 2, phase)
            params = np.array([[library[name]["params"][key] for key in stride.PRIOR] for name in self.names])[phase]
            walk = np.array([c.get("walk", 17) for c in cfg])
            approach = lv >= walk
            if approach.any():
                params[approach] = np.array([library["approach"]["params"][key] for key in stride.PRIOR])
            if max(lv) >= 13:
                for row, c in enumerate(cfg):
                    stage = "crest" if lv[row] == 13 else "flat" if lv[row] >= 14 else ""
                    for key, v in c.get(stage, {}).items():
                        params[row, list(stride.PRIOR).index(key)] = v
            if k < 4:
                for row, c in enumerate(cfg):
                    for key, v in c.get(f"set{k}", {}).items():
                        params[row, list(stride.PRIOR).index(key)] = v
                    for key, v in c.get(f"add{k}", {}).items():
                        params[row, list(stride.PRIOR).index(key)] += v
            else:
                for row, c in enumerate(cfg):
                    if lv[row] < 13:
                        for key, v in c.get("late", {}).items():
                            params[row, list(stride.PRIOR).index(key)] += v
            d.setup(params)
            klevel = d.tensor(lv)
            pair = []
            for side in (0, 1):
                current = lv + side
                ordinary = min(int(current.min()), 13)
                f, body, pose = d.rest(ordinary)
                # Translate a stair template by whole risers only for reference generation.
                advance = (klevel + side - ordinary).clamp(max=13 - ordinary)
                shift = advance[:, None] * d.tensor([stride.DEPTH, 0.0, stride.RISE])
                f = f + shift[:, None]
                if ordinary < 13:
                    f[:, :2, 2] = ((klevel + side + 1).clamp(max=14) * stride.RISE + 0.030)[:, None]
                body = body + shift
                for j in sorted(set(current[current >= 14])):
                    alt_f, alt_body, alt_pose = d.rest(int(j))
                    mask = (klevel + side == j)[:, None]
                    f = torch.where(mask[:, :, None], alt_f, f)
                    body = torch.where(mask, alt_body, body)
                    pose = torch.where(mask, alt_pose, pose)
                body = body + line
                f = f + line[:, None]
                if k == side == 0:
                    self.shift = root - body
                if k < 4:
                    f, body, pose = self.adjust(f, body, pose, k, side)
                pair.extend((f, body, pose))
            self.pair.append(pair)
            self.local.append(d.vector)
            period = get(f"time{k}", 38)
            pause = get(f"pause{k}", [18, 6][k] if k < 2 else 28)
            if self.adaptive and k == 0:
                pause = (pause - get("trim") * self.offset_x).clamp(5.0, 18.0)
            pause = torch.where(klevel == 13, get("crest_pause", 18.0), pause)
            pause = torch.where(klevel >= 14, get("flat_pause", 18.0), pause)
            self.periods.append(period)
            edge = self.edges[-1] + period + pause
            if spec.get("round_clock", False):
                edge = torch.round(edge)
            self.edges.append(edge)
        self.fields = [torch.stack(x) for x in zip(*self.pair)]
        self.periods = torch.stack(self.periods)
        self.edges = torch.stack(self.edges)
        self.local = torch.stack(self.local)
        self.order = torch.where(self.flip[:, None], 1 - d.order, d.order)
        self.sign = 1.0 - 2 * self.flip.float()
        self.fast = True

    def adjust(self, f, body, pose, k, side):
        get = self.param
        j = k + side
        # Translation of the reference never moves simulator state.
        offset = self.shift * self.d.tensor([1, 1, 0]) * get(f"shift{j}")[:, None]
        offset = offset + torch.stack((get(f"x{j}"), get(f"y{j}"), get(f"z{j}")), 1)
        if self.adaptive and j in (1, 2):
            # Share a measured error across the next placements. A small
            # yaw term changes opposite sides of the next support polygon.
            scale = get("decay") if j == 2 else self.d.zeros + 1.0
            offset[:, 0] += scale * (get("follow_x") * self.offset_x + get("cross_xy") * self.offset_y)
            offset[:, 1] += scale * (get("follow_y") * self.offset_y + get("cross_yx") * self.offset_x)
            offset[:, 2] += scale * (get("slope_x") * self.offset_x + get("slope_y") * self.offset_y)
            yaw = scale * (get("follow_yaw") * self.angle + get("turn_y") * self.offset_y)
            arm = f[:, :, :2] - body[:, None, :2]
            f[:, :, 0] -= yaw[:, None] * arm[:, :, 1]
            f[:, :, 1] += yaw[:, None] * arm[:, :, 0]
            pose[:, 2] += yaw
            body[:, 0] += scale * (get("lean_x") * self.offset_x + get("lean_y") * self.offset_y)
            body[:, 2] += scale * (get("rise_x") * self.offset_x + get("rise_y") * self.offset_y)
            body[:, 0] += scale * (get("lean_reach") * self.long_reach + get("lean_split") * self.split)
            body[:, 2] += scale * (get("rise_reach") * self.long_reach + get("rise_split") * self.split)
            offset[:, 1] += scale * (get("avoid_reach") * self.long_reach + get("avoid_split") * self.split)
            pose[:, 1] += scale * get("angle_reach") * self.long_reach
        f = f + offset[:, None]
        body = body + offset
        if j == 0:
            foot = self.feet.clone()
            foot[:, :, 2] = f[:, :, 2]
            anchor = get("feet")[:, None] + get("front_anchor")[:, None] * self.d.front
            f = torch.lerp(f, foot, anchor[:, :, None])
            w = get("root")[:, None] + torch.stack([self.d.zeros, get("lateral"), get("vertical")], 1)
            body = torch.lerp(body, self.root, w)
            pose = torch.lerp(pose, self.d.rpy(), get("pose")[:, None])
        return f, body, pose

    def command(self, tick):
        d = self.d
        ix = (self.edges[1:-1] < tick).sum(0)
        if hasattr(self, "final_index"):
            ix = ix.minimum(self.final_index)
        pos = (ix, d.ids)
        period = self.periods[pos]
        phase = (tick - self.edges[pos]) / period
        if getattr(self, "can_retreat", False):
            phase = self.stop_progress(tick, ix, period, phase)
        points = tuple(f[pos] for f in self.fields)
        if getattr(self, "shorten", False):
            points = self.shorten_targets(tick, ix, points)
        x = (
            *points,
            phase,
            self.order,
            self.sign,
            self.local[pos],
            d.prev,
            d.d.root_lin_vel_w.torch * d.axes,
            d.d.root_ang_vel_w.torch * d.axes,
            d.xyz(),
            d.rpy(),
            d.feet(),
            period,
        )
        if self.fast:
            if 38 not in d.graphs:
                d.cache(38, x)
            graph, inputs, outputs = d.graphs[38]
            for dest, source in zip(inputs, x, strict=True):
                dest.copy_(source)
            graph.replay()
            y = tuple(a.clone() for a in outputs)
        else:
            y = d.control(38, *x)
        target, d.prev, d.goal, d.body_goal, d.tilt_goal, d.expected, d.weight = y
        return target.flatten(1), ix, phase


class Evaluator:
    """Count a restart only with a clean full 115-tick window and the original peak limits."""

    def __init__(self, d, level):
        self.d = d
        self.initial = level
        self.x = d.xyz().clone()
        z = d.zeros
        self.high = level.clone()
        self.bad = z.bool()
        self.first_fault = z.long() - 1
        self.run = z.clone()
        self.when = z.long() - 1
        self.win = z.bool()
        self.landing = z.bool()
        self.land_early = z.bool()
        self.end = z.long() - 1
        self.quiet = z.clone()
        self.peak = z.clone()
        self.advance = z.clone()
        self.trace = []
        self.values = {}
        self.ticks = 0
        self.count = torch.zeros((d.n, 4, 14), dtype=torch.int16, device=d.dev)
        self.cover = self.count.bool()
        self.stairs = torch.arange(1, 15, device=d.dev)
        self.first_foot = z.long() - 1
        self.until_goal = torch.zeros((d.n, 3), device=d.dev)

    def check(self, tick, track=False):
        self.ticks = tick
        d = self.d
        ok, level, forces = d.support()
        speed = d.d.root_lin_vel_w.torch.norm(dim=1)
        ang = d.d.root_ang_vel_w.torch.norm(dim=1)
        pos = d.xyz()
        fail = d.hit | d.tilt | (pos[:, 1].abs() >= 0.715)
        fail |= (d.feet()[:, :, 1].abs().amax(1) >= 0.743) | (pos[:, 0] >= stride.EDGE + 1.75)
        self.bad |= fail & ~self.landing
        valid = ~self.bad
        bounded = valid & (d.max_speed <= 28.01) & (d.max_tau <= 33.501)
        self.first_fault = torch.where((self.first_fault < 0) & ~bounded & ~self.landing, tick, self.first_fault)
        dx = pos[:, 0] - self.x[:, 0]
        self.high = torch.where(valid[:, None], self.high.maximum(level), self.high)
        lifted = (self.high > self.initial).sum(1)
        self.first_foot = torch.where((self.first_foot < 0) & (lifted > 0), tick, self.first_foot)
        self.peak = torch.where(valid, self.peak.maximum(dx), self.peak)
        progress = (dx >= 0.63) & (lifted == 4) & valid
        self.run = torch.where(progress, self.run + 1, 0)
        self.when = torch.where((self.when < 0) & (self.run >= 10), tick, self.when)
        self.advance = torch.where(bounded, self.advance.maximum(dx), self.advance)
        if tick == 115:
            self.win = (self.when > 0) & bounded
            self.values.update(
                event=self.when > 0,
                clean=(self.when > 0) & valid,
                success=self.win,
                when=self.when.clone(),
                peak=self.peak.clone(),
                hit=d.hit.clone(),
                tilt=d.tilt.clone(),
                peak_qd=d.max_speed.clone(),
                peak_tau=d.max_tau.clone(),
                excess=d.max_overrun.clone(),
                clip=d.clip / d.count,
                gained=lifted,
                first=self.first_fault.clone(),
                link=d.collision.clone(),
                safe_peak=self.advance.clone(),
                supported=ok.sum(1),
                end=pos.clone(),
            )
        quiet = (speed < 0.15) & (ang < 0.55) & (pos[:, 0] >= d.task.FINISH_X) & (pos[:, 2] >= 2.35)
        quiet &= (d.d.projected_gravity_b.torch[:, 2] < -0.974) & (d.feet()[:, :, 0] >= stride.EDGE).all(1)
        quiet &= (self.high.amin(1) >= 14) & valid
        self.quiet = torch.where(quiet, self.quiet + 1, 0)
        done = self.quiet >= 25
        self.end = torch.where(done & ~self.landing, tick, self.end)
        active = ~self.landing
        limits = torch.stack((d.max_speed, d.max_tau, d.max_overrun), 1)
        self.until_goal = torch.where(active[:, None], limits, self.until_goal)
        self.landing |= done
        self.land_early |= done & bounded
        self.count = torch.where(level[..., None] == self.stairs, self.count + 1, 0)
        self.cover |= (self.count >= 3) & active[:, None, None]
        if track:
            self.trace.append(
                torch.cat(
                    (
                        pos,
                        d.rpy(),
                        d.d.root_lin_vel_w.torch,
                        d.d.root_ang_vel_w.torch,
                        d.feet().flatten(1),
                        forces[:, :, 2],
                        level,
                        valid[:, None],
                        bounded[:, None],
                        dx[:, None],
                        d.max_speed[:, None],
                        d.max_tau[:, None],
                        d.max_overrun[:, None],
                        d.q().flatten(1),
                    ),
                    1,
                )
            )

    def finish(self):
        d = self.d
        coverage = (self.cover | (self.stairs <= self.initial[..., None])).all((1, 2))
        self.values.update(
            landed=self.landing,
            land_speed=self.land_early,
            land_time=self.end,
            complete=self.win & self.land_early,
            cover=coverage,
            rigorous=self.win & self.land_early & coverage,
            first_all=self.first_fault,
            until_goal=self.until_goal,
            link_all=d.collision,
            peak_all=d.max_speed,
            contact_all=d.hit,
            overrun_all=d.max_overrun,
            peak_tau_all=d.max_tau,
            first_foot=self.first_foot,
            max_x=self.peak,
            progress_time=self.when,
            final=d.xyz(),
            final_level=self.high,
        )
        return {k: as_array(v) for k, v in self.values.items()}


def actor_target(d, p, tick, params, old, pose, memory):
    vx = d.d.root_lin_vel_w.torch[:, 0]
    dist = d.task.FINISH_X - d.xyz()[:, 0]
    end = 0.8 * (1 - dist / 0.25).clamp(0, 1) * ((vx - 0.18) / 0.38).clamp(0, 1)
    limit = torch.where(tick <= params["duration"], params["v"], 0.50)
    speed = (0.7 * dist.clamp_min(0) + 0.24**2).sqrt().minimum(limit)
    speed = torch.where(dist < -0.025, 0.0, speed)
    end = torch.where(dist < -0.025, 1.0, end)
    t = tick - params["recall"] - params["dwell"] - params["handoff"]
    speed = speed * (t / params["ramp"].clamp_min(1)).clamp(0, 1)
    copy = (params["remember"] > 0) & (t == 1)
    d.env.action_manager.action[:] = torch.where(copy[:, None], memory, d.env.action_manager.action)
    q = p.policy(speed, end)
    u = (tick / params["recall"].clamp_min(1)).clamp(0, 1)
    recalled = torch.lerp(old, pose, (u * params["fraction"] * (params["recall"] > 0))[:, None])
    if tick <= params["feed_ticks"]:
        # The 20 N m/rad gain converts a support moment into a target correction.
        bias = p.feed(recalled.view(-1, 4, 3), p.balance()).flatten(1) / 20
        corrected = recalled + bias * (params["feed"] * u)[:, None]
        recalled = torch.where((params["feed"] > 0)[:, None], corrected, recalled)
    blend = (t / params["blend"].clamp_min(1)).clamp(0, 1)
    raw = torch.lerp(recalled, q, blend[:, None])
    if params["use_pulse"] and tick <= 24:
        launch = p.launch(tick - 1, raw, params["ax"], params["az"], params["duration_force"], params["tuck"])
        raw = torch.where((params["duration_force"] > 0)[:, None], launch, raw)
    if params["use_damping"]:
        # Oppose only the part of a joint velocity beyond a chosen threshold.
        vel = d.d.joint_vel.torch[:, d.joints]
        excess = (vel.abs() - params["qd"][:, None]).clamp(min=0)
        raw = raw - params["damp"][:, None] * vel.sign() * excess
    m = params["cap"][:, None]
    measured = d.q().flatten(1)
    return torch.where(m < 5.0, measured + (raw - measured).clamp(-m, m), raw)


def rollout(d, p, bank, methods, spec, home, steps, log=False, continuous=False):
    if spec.get("pose_intervention"):
        # Synthetic geometry diagnostics cannot be mixed with live runs,
        # the timing predictor, or the motor targets of a different stance.
        from interrupt_audit import joints, pose_intervention

        assert spec["sudden"] == "test" and spec["counterfactual"] and not continuous
        assert all(c.get("still") and not c.get("translate") for c in methods)
        pose, valid, inverse_error = pose_intervention(bank["state"], bank["level"], [c["geometry"] for c in methods])
        assert valid.all(), f"{int((~valid).sum())} states outside the geometric test"
        bank = dict(bank, state=pose, prev=joints(pose).reshape(len(pose), 12))
    if spec.get("counterfactual"):
        # Matched reset-only diagnostic. These trials are never credited as recoveries.
        bank = dict(bank, state=bank["state"].copy(), previous=np.zeros_like(bank["previous"]))
        for i, cfg in enumerate(methods):
            if cfg.get("still"):
                bank["state"][i, 7:13] = 0.0
                bank["state"][i, 25:37] = 0.0
            bank["state"][i, 0] += cfg.get("translate", 0.0)
    if continuous:
        assert not spec.get("counterfactual")
        # Zero the score counters only. Positions, velocities, actuator and contact state stay live.
        error = float((d.state() - d.tensor(bank["state"])).abs().max())
        assert error < 1e-6
        d.clear()
        if any(x.get("method") == "actor" for x in methods):
            p.reset()
            d.env.action_manager.action.zero_()
    else:
        error = load_start(d, p, bank)
    level = d.tensor(bank["level"])
    old = d.tensor(bank["prev"])
    matched = intermediate = None
    if spec.get("stance_test"):
        # Decide from the current feet and the stair only. No trial identifier,
        # source, past action, or future contact may enter the decision.
        same = d.feet()[:, :2]
        depth = same[:, :, 0].mean(1) - stride.DEPTH * (level[:, 0] - 1)
        width = (same[:, 0, 1] - same[:, 1, 1]).abs()
        narrow = width <= 0.36
        three = d.tensor([bool(c.get("middle_fit")) for c in methods]).bool()
        matched = narrow & (depth <= torch.where(three, 0.080, 0.095))
        intermediate = three & narrow & ~matched
        retain = d.tensor([bool(c.get("reuse_held")) for c in methods]).bool()
        old = torch.where((retain & ~matched & ~intermediate)[:, None], old, d.q().flatten(1))
        selected = []
        mid = {}
        for c, fits, middle in zip(methods, as_array(matched), as_array(intermediate), strict=True):
            if c.get("select_by_feet") and fits:
                selected.append(dict(name="planted"))
            elif middle:
                key = c["middle_fit"]
                if key not in mid:
                    mid[key] = read_choice(home, {"from": key, "epoch": c["middle_epoch"]})
                selected.append(mid[key])
            else:
                selected.append(c)
        methods = selected
    cue = d.tensor(bank["cue"][:, 13:25])[:, d.joints]
    memory = d.tensor(bank["memory"])
    prev = d.tensor(bank["previous"])
    kind = [x.get("method", "stride") for x in methods]
    actor = d.tensor([x == "actor" for x in kind]).bool()
    use_actor, use_gait = any(x in ("actor", "hybrid") for x in kind), any(x != "actor" for x in kind)

    def get(key, default=0.0):
        return d.tensor([x.get(key, default) for x in methods])

    valid = torch.isfinite(d.state()).all(1)
    assert valid.all()
    params = {
        k: get(k, v)
        for k, v in dict(
            remember=0.0,
            recall=0.0,
            feed=0.0,
            dwell=0.0,
            duration=115.0,
            v=0.5,
            ramp=1.0,
            blend=1.0,
            fraction=1.0,
            cap=6.0,
            handoff=0.0,
            ax=9.0,
            az=10.0,
            duration_force=0.0,
            tuck=0.0,
            qd=18.0,
            damp=0.0,
        ).items()
    }
    params["use_pulse"] = any(c.get("duration_force", 0) > 0 for c in methods)
    params["use_damping"] = any(c.get("damp", 0) > 0 for c in methods)
    if any("actor_blend" in c for c in methods):
        # The first stride interpolates from the stored motor target. A later
        # return to PPO can instead interpolate from the current stride alone,
        # without reintroducing the stored target at the policy handover.
        assert all(c.get("actor_blend", 1) >= 1 for c in methods)
        params["blend"] = d.tensor([c.get("actor_blend", c.get("blend", 1)) for c in methods])
    params["feed_ticks"] = max(
        (int(c["recall"] + c.get("dwell", 0) + c.get("blend", 1)) for c in methods if c.get("feed")), default=0
    )
    sample = {int(c["recall"] + c.get("dwell", 0)) for c in methods if c.get("recall")}
    if spec.get("measure_recall"):
        saved_pose = d.tensor(bank["cue"])
        initial_error = (d.q().flatten(1) - cue).square().mean(1).sqrt()
        handback = d.zeros[:, None].repeat(1, 7)
    handoff = params["handoff"]
    switches = {int(c["handoff"]) + 1 for c in methods if "handoff" in c}
    switch_blend = get("switch_blend", 1.0).clamp_min(1.0)
    if use_gait:
        g = Reference(d, home, methods, bank["level"][:, 2], spec)
        d.prev = torch.where((prev.abs().sum((1, 2)) > 0)[:, None, None], prev, d.q()).clone()
    film = []
    measure = Evaluator(d, level)
    track = spec.get("trace", False)
    blend = get("blend", 1.0).clamp_min(1)
    for tick in range(1, steps + 1):
        if log and (tick - 1) % spec.get("decimate", 2) == 0:
            film.append(view(d))
        if use_actor:
            if tick in switches:
                ids = d.ids[handoff + 1 == tick]
                p.env._stair_step_plan.reset(ids)
                d.env.action_manager.action[ids] = 0.0
            target = actor_target(d, p, tick, params, old, cue, memory)
        if use_gait:
            q, ix, phase = g.command(tick)
            q = torch.lerp(old, q, (tick / blend).clamp(0, 1)[:, None])
            if use_actor:
                w = ((tick - handoff) / switch_blend).clamp(0, 1)
                w = torch.where(actor, 1.0, torch.where(handoff > 0, w, 0.0))
                target = torch.lerp(q, target, w[:, None])
            else:
                target = q
        d.advance(target)
        measure.check(tick, track)
        if spec.get("measure_recall") and tick in sample:
            current = d.state()
            rms = (d.q().flatten(1) - cue).square().mean(1).sqrt()
            error_x = (current[:, :3] - saved_pose[:, :3]).norm(dim=1)
            error_v = (current[:, 7:10] - saved_pose[:, 7:10]).norm(dim=1)
            feet = d.support()[0].sum(1)
            v = torch.stack((initial_error, rms, error_x, error_v, feet, d.hit, d.max_speed), 1)
            handback = torch.where(((params["recall"] + params["dwell"]) == tick)[:, None], v, handback)
        if tick > 115 and tick % 30 == 0 and bool((measure.landing | measure.bad).all()):
            break
    report = measure.finish()
    if spec.get("pose_intervention"):
        report["synthetic_start"] = bank["state"]
        report["inverse_error_m"] = inverse_error
    if matched is not None:
        report["near_planted"] = as_array(matched)
        report["intermediate"] = as_array(intermediate)
    if spec.get("measure_recall"):
        report["tracking"] = as_array(handback)
    z = dict(
        trace=torch.stack(measure.trace).cpu().numpy() if track else None,
        film=torch.stack(film).cpu().numpy() if film else None,
        error=error,
    )
    return report, z


def report_table(a, choices):
    out = []
    for j, method in enumerate(choices):
        for group in np.unique(a["group"]):
            m = (a["method"] == j) & (a["group"] == group)
            fields = "event clean success hit tilt landed land_speed complete cover rigorous".split()
            out.append(
                dict(
                    id=j,
                    name=method.get("name", str(j)),
                    group=int(group),
                    n=int(m.sum()),
                    **{k: int(a[k][m].sum()) for k in fields},
                    speed=int((a["peak_qd"][m] > 28.01).sum()),
                    median_peak=float(np.median(a["peak"][m])),
                    median_gained=float(np.median(a["gained"][m])),
                    median_first=float(np.median(np.where(a["first"][m] < 0, 116, a["first"][m]))),
                )
            )
    return out


def study(d, p, home, out, spec):
    bank = stack_banks(home, spec)
    choices = [read_choice(home, c) for c in spec["methods"]]
    moving = any(isinstance(x, dict) and x.get("screen") == "moving" for x in spec["banks"])
    if moving:
        assert all(c.get("method") == "actor" and c.get("remember") for c in choices)
    (out / "methods.json").write_text(json.dumps(choices, indent=2))
    steps = spec.get("steps", 115)
    assert steps >= 115
    reps = spec.get("reps", 1)
    n = len(bank["level"])
    group = np.repeat(np.arange(n), reps * len(choices))
    method = np.tile(np.arange(len(choices)), reps * n)
    repetition = np.tile(np.repeat(np.arange(reps), len(choices)), n)
    order = np.random.default_rng(spec.get("seed", 72413)).permutation(len(group))
    part = []
    films, traces = [], []
    max_err = 0
    for j in range(0, len(group), d.n):
        ids = order[j : j + d.n]
        idx = np.resize(ids, d.n)
        batch = {k: x[group[idx]] for k, x in bank.items()}
        cfg = [choices[i] for i in method[idx]]
        results, extra = rollout(d, p, batch, cfg, spec, home, steps, log=spec.get("film", False))
        if moving:
            # The zero placeholder for starting tread is only meaningful
            # for eventual ascent. Erase all restart wins in this control.
            for key in ("event", "clean", "success", "complete", "rigorous"):
                results[key][:] = False
        part.append({k: x[: len(ids)] for k, x in results.items()})
        max_err = max(max_err, extra["error"])
        if extra["film"] is not None:
            films.append(extra["film"][:, : len(ids)])
        if extra["trace"] is not None:
            traces.append(extra["trace"][:, : len(ids)])
        if len(group) > d.n:
            print(
                "block",
                j,
                len(ids),
                "restart",
                int(results["success"][: len(ids)].sum()),
                "complete",
                int(results["complete"][: len(ids)].sum()),
                flush=True,
            )
    results = {k: np.concatenate([item[k] for item in part])[np.argsort(order)] for k in part[0]}
    results.update({k: x[group] for k, x in bank.items() if k not in ("prev", "memory", "previous")})
    results.update(method=method, repetition=repetition)
    assert all(np.isfinite(x).all() for x in results.values())
    np.savez_compressed(out / "outcomes.npz", **results)
    for label, chunks in [("motion", films), ("trace", traces)]:
        if chunks:
            size = max(len(chunk) for chunk in chunks)
            full = np.concatenate([chunk[np.arange(size).clip(max=len(chunk) - 1)] for chunk in chunks], axis=1)
            assert np.isfinite(full).all()
            np.savez_compressed(out / (label + ".npz"), frames=full[:, np.argsort(order)], names=d.rob.body_names)
    table = report_table(results, choices)
    for row in table:
        print(
            row["name"],
            row["group"],
            "restart/landing/complete/hit/fast",
            row["success"],
            row["land_speed"],
            row["complete"],
            row["hit"],
            row["speed"],
            "peak",
            round(row["median_peak"], 3),
            flush=True,
        )
    return dict(
        rows=table,
        n=len(group),
        sources=n,
        max_restore_error=max_err,
        steps=steps,
        other_links=[d.sensor.body_names[i] for i in d.others],
        library=spec.get("library", LIBRARY),
    )


# Fit a shared, fixed first stride OFFLINE. No rollout is used to choose the command in a trial.
FIRST = dict(
    feet=(0.95, 0.17, 0.4, 1.15),
    root=(1.0, 0.22, 0.4, 1.5),
    pose=(0.45, 0.23, 0, 1.1),
    blend=(3, 1.6, 1, 7),
    time0=(38, 1.5, 33, 41),
    shift1=(0.02, 0.12, -0.1, 0.35),
    wrist=(-0.01, 0.018, -0.065, 0.045),
    front_reach=(-0.021, 0.018, -0.064, 0.028),
    retract=(0.019, 0.019, -0.040, 0.07),
    front_start=(0.001, 0.013, -0.037, 0.037),
    clearance=(0.079, 0.017, 0.045, 0.125),
    front_lift=(-0.003, 0.012, -0.032, 0.032),
    rise=(0.42, 0.048, 0.29, 0.57),
    travel=(0.23, 0.048, 0.08, 0.35),
    land=(0.71, 0.04, 0.60, 0.86),
    slope=(0.0, 0.03, -0.11, 0.11),
    dip=(0.01, 0.014, -0.025, 0.045),
    race=(0.006, 0.012, -0.03, 0.035),
    boost=(0.015, 0.012, -0.02, 0.04),
    shift=(-0.006, 0.014, -0.045, 0.035),
    rear_early=(0.033, 0.025, 0.0, 0.125),
    rear_relief=(0.01, 0.015, 0, 0.055),
    swing=(0.441, 0.015, 0.38, 0.48),
    swing2=(-0.01, 0.018, -0.06, 0.05),
    drive=(1.1, 0.27, 0.2, 1.8),
    az=(0.64, 0.24, 0.0, 1.5),
    tz=(-0.02, 0.025, -0.085, 0.05),
    guard=(0.9, 0.3, 0.1, 1.7),
    guard_rear=(0.35, 0.38, -0.2, 1.8),
    lead=(1.16, 0.16, 0.65, 1.6),
    foot_lead=(0.015, 0.10, -0.25, 0.26),
    front_land=(0.0, 0.025, -0.07, 0.10),
    roll_gain=(0.45, 0.20, -0.2, 1.0),
    pitch_gain=(0.48, 0.20, -0.2, 1.0),
    heading=(0.91, 0.19, 0.2, 1.5),
    push=(0.93, 0.11, 0.63, 1.27),
    place_x=(0.25, 0.23, -0.5, 0.9),
    load_shift=(0.0, 0.10, -0.35, 0.35),
)


def make_trial(base, keys, cand):
    item = dict(base)
    phase = dict(item.get("set0", {}))
    for k, v in zip(keys, cand, strict=True):
        if "." in k:
            section, name = k.split(".")
            item[section] = dict(item.get(section, {}))
            item[section][name] = float(v)
        elif k in stride.PRIOR:
            phase[k] = float(v)
        else:
            item[k] = int(round(v)) if k in {"blend", "pause0", "pause1", "wait", "recall", "ramp"} else float(v)
    if phase:
        item["set0"] = phase
    return item


def fitness(x, results, bank, methods, spec):
    pos = x[:, :, :3]
    start = bank["state"][:, :3]
    ok = x[:, :, 33] > 0
    legal = x[:, :, 32] > 0
    forward = (pos[:, :, 0] - start[:, 0]).clip(-0.1, 1.1)
    higher = np.maximum.accumulate(x[:, :, 28:32], axis=0) - bank["level"]
    reached = (higher > 0).sum(2)
    paid = ok * 0.85 + legal * 0.15
    expected = bank["level"] + 1
    correct = (x[:, :, 28:32] == expected).sum(2)
    tilt = np.abs(x[:, :, 3]) + 0.7 * np.abs(x[:, :, 4] + 0.34) + 0.4 * np.abs(x[:, :, 5])
    v = np.linalg.norm(x[:, :, 6:9], axis=2)
    w = np.linalg.norm(x[:, :, 9:12], axis=2)
    gain = forward + 0.16 * reached + 0.055 * correct
    score = (paid * (1.8 + gain - (1.4 * tilt + 0.03 * w).clip(max=1.3))).mean(0) + (paid * gain).max(0)
    turn = np.array([c.get("time0", 38) + c.get("pause0", 18) + c.get("wait", 0) for c in methods])
    ix = (np.rint(turn).astype(int) - 1).clip(0, len(x) - 1)
    cols = np.arange(x.shape[1])
    goal = np.stack(
        (expected[:, 2] * stride.DEPTH - 0.031, np.zeros(len(cols)), expected[:, 2] * stride.RISE + 0.407), 1
    )
    if spec.get("follow_lane"):
        goal[:, 1] = start[:, 1] * np.array([c.get("line", 0.0) for c in methods])
    miss = np.linalg.norm(pos[ix, cols] - goal, axis=1)
    q = 1.8 * (miss / 0.09) + 1.25 * tilt[ix, cols] + v[ix, cols] * 1.2 + 0.07 * w[ix, cols]
    score += paid[ix, cols] * ((1.35 - 0.6 * q).clip(min=0) + 0.45 * correct[ix, cols])
    score += 0.7 * (paid[ix, cols] * (correct[ix, cols] == 4))
    score -= 0.08 * (x[-1, :, 35] - 25).clip(0, 3)
    if len(x) >= 115:
        score += spec.get("bonus", 2.1) * results["success"] + 0.85 * ok[114] + 0.45 * legal[114]
        score += np.maximum(0, 1 - (forward[104] - 0.68) ** 2 / 0.05) * ok[104]
    if len(x) > 120:
        score += 1.2 * ok[-1] + 0.5 * (paid[115:]).mean(0)
        score += spec.get("survival", 0.0) * ok[-1] * results["success"]
        score += spec.get("landing_bonus", 0.0) * results["rigorous"]
        score += (
            spec.get("coverage", 0.0)
            * (np.diff(np.maximum.accumulate(x[:, :, 28:32], axis=0), axis=0) > 0).sum((0, 2))
            / 16
        )
    return score, (correct[ix, cols] == 4) & ok[ix, cols]


def read_choice(home, item):
    if "from" not in item:
        return item
    path = (home / "runs" / item["from"] / "progress.json").resolve()
    assert path.is_relative_to(home / "runs")
    r = json.loads(path.read_text())[item.get("epoch", -1)]
    choice = dict(r[item.get("which", "mean")])
    for k, v in item.items():
        if k not in ("from", "epoch", "which"):
            choice[k] = {**choice.get(k, {}), **v} if isinstance(v, dict) else v
    return choice


def prune(d, p, home, out, spec):
    """Drop optional changes to an old stride. Fit one subset for all development poses."""
    rng = np.random.default_rng(spec["seed"])
    bank = stack_banks(home, spec)
    base = read_choice(home, spec["base"])
    # Restrict the fast restart to a few rounded settings in the first two steps.
    optional = {k: round(base[k], 3) for k in ("shift1", "front_anchor", "lateral", "vertical")}
    for part in ("set0", "add1"):
        optional.update({part + "." + key: round(value, 3) for key, value in base[part].items()})

    def proposal(mask):
        choice = dict(spec["simple"])
        for (key, value), include in zip(optional.items(), mask, strict=True):
            if not include:
                continue
            if "." in key:
                part, name = key.split(".")
                choice.setdefault(part, {})[name] = value
            else:
                choice[key] = value
        return choice

    n = spec.get("samples", 32)
    size = d.n // n
    assert size * n == d.n
    probability = np.full(len(optional), 0.65)
    history = []
    elite = None
    last = None
    ticks = spec.get("steps", 155)
    for i in range(spec["rounds"]):
        ids = rng.choice(len(bank["level"]), size, replace=False)
        batch = {k: a[np.tile(ids, n)] for k, a in bank.items()}
        bits = rng.random((n, len(optional))) < probability
        bits[0] = probability >= 0.50
        if elite is not None:
            bits[1:4] = elite[:3]
            # Try deleting small groups from the incumbent.
            bits[4:12] = last & (rng.random((8, len(optional))) > 0.16)
        methods = [proposal(row) for row in bits for _ in range(size)]
        a, _ = rollout(d, p, batch, methods, spec, home, ticks)
        win = a["success"].reshape(n, size)
        survived = win & (a["first_all"] < 0).reshape(n, size)
        merit = 0.45 * win.mean(1) + 0.55 * survived.mean(1)
        score = merit - spec.get("penalty", 0.009) * bits.sum(1)
        order = np.argsort(-score)
        elite = bits[order[:6]]
        probability = (0.4 * probability + 0.6 * elite.mean(0)).clip(0.028, 0.955)
        last = elite[0]
        item = dict(
            round=i + 1,
            sources=ids.tolist(),
            mean=proposal(probability >= 0.50),
            best=proposal(last),
            best_count=int(last.sum()),
            restarted=int(win[order[0]].sum()),
            retained=int(survived[order[0]].sum()),
            scores=score.tolist(),
            masks=bits.astype(int).tolist(),
            probability=probability.tolist(),
        )
        history.append(item)
        print("subset", i + 1, item["best_count"], item["restarted"], item["retained"], "of", size, flush=True)
        (out / "progress.json").write_text(json.dumps(history))
    return dict(
        rounds=len(history), samples=n, ticks=ticks, keys=optional, simulated_lane_steps=ticks * d.n * len(history)
    )


def fit(d, p, home, out, spec):
    rng = np.random.default_rng(spec["seed"])
    bank = stack_banks(home, spec)
    samples = spec.get("samples", 64)
    assert d.n % samples == 0
    n = d.n // samples
    base = read_choice(home, spec.get("base", dict(pause0=12, pause1=6)))
    front = {**spec.get("ranges", FIRST), **spec.get("extra", {})}
    cols = list(front)
    initial, width, lo, hi = np.array(list(front.values()), float).T
    ref = np.array([base.get("set0", {}).get(k, base.get(k, v)) for k, v in zip(cols, initial, strict=True)])
    for i, k in enumerate(cols):
        if "." in k:
            sub, key = k.split(".")
            ref[i] = base.get(sub, {}).get(key, ref[i])
    mu = ref.copy()
    width = width * spec.get("scale", 1)
    spread = width.copy()
    progress = []
    history = []
    elites = None
    for it in range(spec["rounds"]):
        steps = next(t for end, t in spec["stages"] if it < end)
        ids = rng.choice(len(bank["level"]), n, replace=False)
        batch = {k: x[np.tile(ids, samples)] for k, x in bank.items()}
        params = rng.normal(size=(samples, len(cols))) * spread + mu
        params[0] = mu
        if it:
            params[1:4] = elites[:3]
        params = np.clip(params, lo, hi)
        proposals = [make_trial(base, cols, z) for z in params]
        methods = [c for c in proposals for _ in range(n)]
        results, extra = rollout(d, p, batch, methods, dict(spec, trace=True), home, steps, False)
        value, good = fitness(extra["trace"], results, batch, methods, spec)
        score = value.reshape(samples, n)
        total = 0.78 * score.mean(1) + 0.22 * np.sort(score, 1)[:, : max(2, n // 3)].mean(1)
        assert np.isfinite(total).all()
        m = np.argsort(-total)
        elites = params[m[: spec.get("elite", max(4, samples // 6))]]
        mu = 0.25 * mu + 0.75 * elites.mean(0)
        spread = (0.4 * spread + 0.6 * elites.std(0)).clip(width * spec.get("floor", 0.14), width * 1.17)
        passed = results.get("success", good)
        item = dict(
            round=it + 1,
            steps=steps,
            best=proposals[m[0]],
            mean=make_trial(base, cols, mu),
            best_score=float(total[m[0]]),
            mean_score=float(total.mean()),
            transfer=int(good.sum()),
            alive=int(extra["trace"][-1, :, 33].sum()),
            success=int(passed.sum()),
            best_count=int(passed.reshape(samples, n).sum(1).max()),
            mean_count=int(passed[:n].sum()),
            sources=ids.tolist(),
        )
        progress.append(item)
        history.append(dict(score=score, params=params, spread=spread, good=good, passed=passed, ids=ids))
        (out / "progress.json").write_text(json.dumps(progress, indent=1, allow_nan=False))
        print(
            "fit",
            it + 1,
            steps,
            "transfer/live/goal",
            item["transfer"],
            item["alive"],
            item["success"],
            "mean/max",
            item["mean_count"],
            item["best_count"],
            "of",
            n,
            "score",
            round(item["best_score"], 3),
            flush=True,
        )
    np.savez_compressed(out / "fit.npz", **{k: np.array([x[k] for x in history]) for k in history[0]})
    return dict(
        rounds=len(progress),
        samples=samples,
        columns=cols,
        final=progress[-1],
        simulated_lane_steps=sum(q["steps"] * d.n for q in progress),
    )


def benchmark(d, p, home, out, spec):
    """Re-time the actual archived planning loop against one batched feedback update."""
    import time
    import solve_study

    class Matched(solve_study.Trial):
        def begin(self, bank, owners, records):
            selected = {k: x[owners] for k, x in bank.items()}
            err = load_start(d, self, selected)
            self.initial = d.tensor(selected["level"])
            self.brake_target = d.tensor(selected["prev"])
            self.start = self.xyz().clone()
            self.feet = d.feet().clone()
            self.previous = d.q().clone()
            return err

        def trial(self, *args, **kwargs):
            torch.cuda.synchronize()
            at = time.perf_counter()
            result = super().trial(*args, **kwargs)
            torch.cuda.synchronize()
            measure.append(time.perf_counter() - at)
            return result

    old = read_bank(home, "solve-130001-5000us")
    pilot = Matched(d.task, d.env, p.actors)
    assert d.n == 512
    measure = []
    torch.cuda.synchronize()
    t0 = time.perf_counter()
    plans, logs = solve_study.optimize(pilot, old, [], np.random.default_rng(130001))
    torch.cuda.synchronize()
    total = time.perf_counter() - t0
    np.savez_compressed(out / "timed_plans.npz", params=plans, score=[a["best"] for a in logs])
    print("measured six rounds", total, "seconds", flush=True)
    held = {k: x[np.arange(d.n) % len(x)] for k, x in old.items()}
    load_start(d, p, held)
    choice = read_choice(home, spec["method"])
    torch.cuda.synchronize()
    t0 = time.perf_counter()
    g = Reference(d, home, [choice] * d.n, held["level"][:, 2], spec)
    start_target = d.tensor(held["prev"])
    torch.cuda.synchronize()
    preparation = time.perf_counter() - t0
    timing = {"feedback": [], "physics": []}
    for k in range(1, 116):
        torch.cuda.synchronize()
        start = time.perf_counter()
        q, _, _ = g.command(k)
        target = torch.lerp(start_target, q, min(1.0, k / max(1, choice["blend"])))
        torch.cuda.synchronize()
        timing["feedback"].append(time.perf_counter() - start)
        d.advance(target)
        torch.cuda.synchronize()
        timing["physics"].append(time.perf_counter() - start)
    summary = {k: np.round(np.percentile(a[5:], [50, 95, 99]) * 1000, 4).tolist() for k, a in timing.items()}
    print("median/p95/p99 ms", summary, flush=True)
    return dict(
        n_poses=16,
        candidates=16,
        rounds=6,
        horizon=68,
        compared=["cem", "anneal"],
        wall_s=total,
        round_s=measure,
        median_p95_p99_ms=summary,
        feedback_setup_s=preparation,
        timings_s=timing,
        device=torch.cuda.get_device_name(d.dev),
        planner_sha256=hashlib.sha256((home / "solve_study.py").read_bytes()).hexdigest(),
    )
