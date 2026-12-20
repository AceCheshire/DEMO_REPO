"""Continuous, unassisted D1 course evaluation. No state reset between segments or at the turn."""

import json
import math

import numpy as np
import torch
from isaaclab.utils.math import quat_from_euler_xyz

import landing
import stride


def read_policy(home, source):
    if isinstance(source, dict):
        return source
    path = (home / "runs" / source).resolve()
    assert path.is_relative_to(home / "runs")
    return json.loads(path.read_text())


def noise(rng, n, amplitude):
    scale = [0.004, 0.006, 0.001, 0.008, 0.008, 0.01, *([0.008] * 12)]
    return rng.normal(size=(n, 18)) * scale * amplitude


def parameters(spec, home, n):
    def get(source):
        if isinstance(source, str):
            source = dict(file=source)
        # A saved library is a complete snapshot. Do not silently fall back to
        # its training parents if their parameters change after a selection.
        if "params" in source:
            missing = set(stride.PRIOR) - source["params"].keys()
            if missing:
                raise ValueError(f"Selected library lacks {sorted(missing)}")
            return {**source, "params": dict(source["params"])}
        saved = read_policy(home, source["file"])
        table = {k: row[0] for k, row in stride.PRIOR.items()}
        table.update(saved[source.get("kind", "params")])
        table.update(source.get("init", {}))
        return {**source, "params": table}

    if "library" in spec:
        library = read_policy(home, spec["library"])
    else:
        library = spec["phases"]
    base = get(library["stair"])
    config = {}
    for key in ("entry", "stair", "crest", "top", "flat", "post"):
        phase = get(library[key]) if key in library else base.copy()
        if key not in library and key != "stair":
            phase["params"] = base["params"].copy()
        phase.setdefault("period", 38)
        phase.setdefault("pause", 18)
        config[key] = phase
    for separate in ("return", "restart", "opening", "settle", "approach", "turn_alignment", "push_off"):
        if separate not in library:
            continue
        phase = get(library[separate])
        phase.setdefault("period", 38)
        phase.setdefault("pause", 18)
        config[separate] = phase
    return config


class Course:
    def __init__(self, d, spec, home, out):
        self.d, self.spec, self.out, self.home = d, spec, out, home
        self.config = parameters(spec, home, d.n)
        self.rng = np.random.default_rng(spec.get("seed", 42))
        self.params = {}
        self.clock = {}
        for name, settings in self.config.items():
            v = np.array([settings["params"][k] for k in stride.PRIOR])[None]
            self.params[name] = np.repeat(v, d.n, axis=0)
            self.clock[name] = np.full(d.n, settings.get("tempo", settings["period"]), float)
        self.variable_clock = any("tempo" in c for c in self.config.values())
        # Compare gait settings on a matched set of complete courses. Assign
        # controllers cyclically across terrain columns and use both turn signs.
        self.method = np.zeros(d.n, dtype=int)
        if "sweep" in spec:
            count = len(spec["sweep"])
            assert d.n % (2 * count) == 0 and "turn_replay" not in spec
            pair = np.arange(d.n) // 2
            self.method = (pair + pair // count) % count
            for i, changes in enumerate(spec["sweep"]):
                for phases, values in changes.items():
                    for phase in phases.split(","):
                        for field, number in values.items():
                            if field == "tempo":
                                self.variable_clock = True
                                self.clock[phase][self.method == i] = number
                            else:
                                self.params[phase][self.method == i, list(stride.PRIOR).index(field)] = number
        self.ref = None
        self.time = 0
        self.live = torch.ones_like(d.zeros, dtype=torch.bool)
        self.good = self.live.clone()
        self.segment = []
        self.history = []
        self.film = []
        self.pauses = []
        self.previous = []
        self.first_bad = d.zeros.long() - 1
        self.gate = d.zeros.long()
        self.max_wobble = d.zeros.clone()
        self.measured = []
        self.cross = d.zeros.bool()
        self.record = spec.get("film", False)
        self.over = False
        self.spans = []
        self.snapshots = {}
        self.stats = {}
        if self.spec.get("track", False):
            self.loaded = d.zeros[:, None].expand(d.n, 4).clone()
            self.track = d.zeros[:, None].expand(d.n, 8).clone()

    def use(self, name):
        if name != self.ref:
            self.ref = name
            self.d.setup(self.params[name])
            if self.variable_clock:
                # The phase may end on a fractional control tick. The overall
                # stride time remains period + pause whole ticks in every lane.
                cfg = self.config[name]
                assert np.all((self.clock[name] > 0) & (self.clock[name] <= cfg["period"] + cfg["pause"]))
                self.d.batch_period = self.d.tensor(self.clock[name])
                self.d.batch_reverse = self.d.zeros.bool() | bool(cfg.get("flip", False))
                self.d.batch_alternate = self.d.zeros.bool() | bool(cfg.get("alternate", False))
        return self.config[name]

    def observe(self, label, level, turning=False):
        d = self.d
        vel = d.d.root_lin_vel_w.torch * d.axes
        ang = d.d.root_ang_vel_w.torch * d.axes
        speed, spin = vel.norm(dim=1), ang.norm(dim=1)
        f = d.feet()
        valid, ix, forces = d.support()
        rpy = d.rpy()
        if self.spec.get("track", False):
            # Velocity at the reported contact point removes the effect of
            # a rotating foot. Omit the first two frames of each contact.
            # Exclude the turn where the support estimator changes frames.
            mask = valid & (not turning)
            self.loaded = torch.where(mask, self.loaded + 1.0, 0.0)
            rolling = self.loaded >= 3
            points = d.sensor.data.contact_pos_w.torch[:, d.contacts, 0]
            arm = points - d.d.body_com_pos_w.torch[:, d.links]
            twist = d.d.body_com_vel_w.torch[:, d.links]
            point_v = twist[:, :, :3] + torch.linalg.cross(twist[:, :, 3:], arm)
            tangent = torch.where(rolling, point_v[:, :, :2].norm(dim=2), 0.0)
            load = torch.where(mask, forces[:, :, 2], 0.0)
            self.track[:, 0] += rolling.sum(1)
            self.track[:, 1] += tangent.sum(1)
            self.track[:, 2] += (tangent > 0.1).sum(1)
            self.track[:, 3] += load.sum(1)
            self.track[:, 4] += load[:, :2].sum(1)
            self.track[:, 5] = torch.maximum(self.track[:, 5], rpy[:, 1].abs())
            self.track[:, 6] += (~mask.any(1)) & (not turning)
            self.track[:, 7] += float(not turning)
        if turning:
            x, y = f[:, :, 0] - stride.EDGE, f[:, :, 1] * d.direction[:, None]
            clear = (x > 0.025) & (x < 1.725) & (y > -0.743) & (y < 2.293)
            inside = clear.all(1)
        else:
            inside = (f[:, :, 1].abs().amax(1) < 0.743) & (rpy[:, 2].abs() < 0.65)
            if d.second:
                inside &= (f[:, :, 0].amax(1) < 14 * stride.DEPTH) & (f[:, :, 0].amin(1) > -1.75)
            else:
                inside &= (f[:, :, 0].amin(1) > -4.0) & (f[:, :, 0].amax(1) < stride.EDGE + 1.75)
        self.cross |= ~inside
        self.live &= ~(d.hit | d.tilt | self.cross)
        self.good &= self.live & (d.max_speed <= 28.01) & (d.max_tau <= 33.501)
        self.first_bad = torch.where((self.first_bad < 0) & ~self.good, self.time, self.first_bad)
        self.max_wobble = torch.maximum(self.max_wobble, rpy[:, 0].abs())
        correct = valid.all(1) & (speed < 0.12) & (spin < 0.55)
        if level is not None:
            expect = (level + (d.front + 1) / 2).clamp(0, 14)
            correct &= (ix == expect).all(1)
        self.gate = torch.where(correct, self.gate + 1, 0)
        views = (
            d.d.root_link_pos_w.torch - d.origin,
            d.rpy(),
            vel,
            ang,
            f.flatten(1),
            forces[:, :, 2],
            valid,
            ix,
            self.live[:, None],
            self.good[:, None],
            self.gate[:, None],
            d.max_speed[:, None],
            d.max_tau[:, None],
            d.max_contact[:, None],
            d.collision[:, None],
            d.tilt[:, None],
            self.cross[:, None],
        )
        self.history.append(torch.cat(views, 1))
        if self.record and self.time % 2 == 0:
            frames = torch.cat((d.d.body_pos_w.torch - d.origin[:, None], d.d.body_quat_w.torch), 2)
            self.film.append(frames.cpu())
        self.time += 1

    def check(self, label, level, hold=0, turn=False, require_support=False):
        d = self.d
        valid, ix, forces = d.support()
        if turn:
            precise = (d.rpy()[:, 2].abs() < math.radians(10)) & (d.xyz()[:, 1].abs() < 0.15)
            precise &= (d.xyz()[:, 0] + 0.34).abs() < 0.11
            self.good &= precise
            self.live &= precise
        else:
            precise = (ix == (level + (d.front + 1) / 2).clamp(0, 14)) & valid
            placed = precise.sum(1) >= 3
            if require_support:
                self.good &= placed
                self.live &= placed
        if hold:
            self.good &= self.gate >= hold
            self.live &= self.gate >= hold
            points = d.sensor.data.contact_pos_w.torch[:, d.contacts, 0] - d.origin[:, None]
            self.pauses.append(
                torch.cat(
                    [d.state(), d.q().flatten(1), points.flatten(1), forces.flatten(1), self.good[:, None]], 1
                ).cpu()
            )
            self.previous.append(d.prev.cpu())
        self.first_bad = torch.where((self.first_bad < 0) & ~self.good, self.time - 1, self.first_bad)
        if label in self.spec.get("save_at", []):
            self.snapshots["from_" + label] = (
                torch.cat((d.state(), d.prev.flatten(1), self.good[:, None]), dim=1).cpu().numpy()
            )
        self.measured.append(
            torch.cat(
                [
                    d.xyz(),
                    d.rpy(),
                    d.d.root_lin_vel_w.torch * d.axes,
                    ix,
                    valid,
                    self.good[:, None],
                    self.live[:, None],
                    self.gate[:, None],
                    d.hit[:, None],
                    d.tilt[:, None],
                    self.cross[:, None],
                    d.max_speed[:, None],
                    d.max_tau[:, None],
                ],
                1,
            ).cpu()
        )
        m = self.measured[-1]
        self.segment.append(
            dict(
                label=label,
                tick=self.time,
                level=level,
                hold=hold,
                strict=int(self.good.sum()),
                contact_safe=int(self.live.sum()),
                nonfoot=int(d.hit.sum()),
                tilt=int(d.tilt.sum()),
                space=int(self.cross.sum()),
                speed=int((d.max_speed > 28.01).sum()),
                full_hold=int((self.gate >= 20).sum()),
            )
        )
        if self.spec.get("verbose", True) or hold:
            print(
                "course",
                label,
                self.time,
                self.segment[-1]["strict"],
                self.segment[-1]["contact_safe"],
                "xyz rpy",
                np.round(np.median(m[:, :6].numpy(), 0), 3).tolist(),
                flush=True,
            )
        self.over = self.spec.get("cut", True) and not self.live.any().item()

    def ground_cycle(self, k, vx, vy, wz, ramp, init, phase0, hip, duty):
        """Same 18-tick diagonal gait on both flat sections. Only the path follower changes."""
        d = self.d
        phase = (k / 18.0 + phase0).remainder(1.0)
        u = stride.sat((phase - duty) / (1 - duty))
        travel = 0.36 * (duty / 2 - phase + stride.ease(u))
        v = d.d.root_lin_vel_b.torch
        x = -0.022 + ramp * (
            -0.005
            + travel * (vx * 1.18 - wz * (d.off + d.side * 0.062) * 1.25)
            + 0.1 * (v[:, :1] - vx).clamp(-0.4, 0.4)
        )
        y = (
            d.off
            + d.side * 0.01
            + ramp * (travel * (vy * 1.25 + wz * hip * 1.25) + 0.1 * (v[:, 1:2] - vy).clamp(-0.3, 0.3))
        )
        z = -0.31 + ramp * 0.052 * (math.pi * u).sin().square()
        q = d.task.stair_foot_ik(torch.stack(torch.broadcast_tensors(x, y, z), 2), d.off)
        press = (1 - ramp) + ramp * (torch.pi * stride.sat(phase / duty)).sin().clamp_min(0).sqrt()
        if k < 15:
            q = torch.lerp(init, q, (k + 1) / 15.0)
        rot = quat_from_euler_xyz(d.zeros, d.zeros, d.zeros)
        target = q + 0.78 * d.forces(q, rot, press.expand(d.n, 4), d.zeros[:, None].expand(-1, 3))
        target += 0.85 * (q - d.prev).clamp(-0.18, 0.18)
        d.prev = q
        return target

    def approach(self, first):
        """Trot across the lower platform and brake at a measured distance from the first riser."""
        cfg = self.spec["walk_in"]
        d = self.d
        # Keep the initial stance, approach, deceleration, and transfer fully continuous.
        assert first < -1 and not d.second
        assert "sweep" not in self.spec or "tune" not in cfg
        ticks = cfg.get("ticks", 432)
        ramp_out = cfg.get("ramp", 23)
        count = -first - 1
        assert ticks % 9 == 0 and ticks // count >= 20 and ramp_out > 0
        c0 = d.xyz()[:, 0].clone()
        if "tune" in cfg:
            cases = np.array(cfg["tune"], dtype=float)
            size = len(cases)
            assert d.n % (2 * size) == 0
            pair = np.arange(d.n) // 2
            self.method = (pair + pair // size) % size
            speed, brake, heading, offset = d.tensor(cases[self.method]).unbind(1)
        else:
            speed, brake, heading, offset = (
                d.zeros + cfg.get(field, default)
                for field, default in (("speed", 0.5), ("brake", 0.32), ("heading", 0.0), ("bias_y", 0.0))
            )
        phase0 = d.tensor([0.0, 0.5, 0.5, 0.0])
        hip = d.front * 0.17449
        init = d.prev.clone()
        stationary = d.zeros + ticks
        self.gate.zero_()
        # Mark equal time windows on continuous flat ground to audit contact.
        # The stair sections below retain their actual tread-by-tread checks.
        segments = np.rint(np.linspace(0, ticks, count + 1)).astype(int)
        level = first
        for k in range(ticks):
            xyz = d.xyz()
            yaw = d.d.heading_w.torch
            if (ticks - k - ramp_out) % cfg.get("brake_every", 9) == 0:
                near = (-xyz[:, 0] <= brake) & (stationary > k + ramp_out)
                stationary = torch.where(near, k + ramp_out, stationary)
            ramp = min(1.0, max(0.0, (k - 3) / 18.0)) * ((stationary - k) / ramp_out).clamp(0.0, 1.0)[:, None]
            dx = torch.minimum(speed, (2.6 * (-xyz[:, 0] - 0.22) + 0.06).clamp(-0.25, 0.56))
            dy = 2.6 * (offset - xyz[:, 1])
            vx = (dx * yaw.cos() + dy * yaw.sin()).clamp(-0.32, 0.56)[:, None]
            vy = (dy * yaw.cos() - dx * yaw.sin()).clamp(-0.24, 0.24)[:, None]
            wz = (3.3 * landing.angle(heading - yaw)).clamp(-0.75, 0.75)[:, None]
            target = self.ground_cycle(k, vx, vy, wz, ramp, init, phase0, hip, 0.64)
            d.advance(target)
            self.observe("approach", -1)
            if k + 1 == segments[level - first + 1] and k + 1 < ticks:
                level += 1
                self.check(f"I.{level}", level)
                if self.over:
                    return
        self.stats["walk_brake"] = stationary.cpu().numpy()
        self.stats["walk_end"] = torch.cat((d.xyz(), d.rpy()), 1).cpu().numpy()
        self.use("entry")
        self.gate.zero_()
        ease = cfg.get("transition", 13)
        ready = cfg.get("ready", 72)
        previous = target.clone()
        for k in range(ready):
            target = d.command(-1, -ready + k - 2, self.config["entry"]["period"])
            if k < ease:
                target = torch.lerp(previous, target, (k + 1) / ease)
            d.advance(target)
            self.observe("ready1", -1)
        self.stats["walk_distance"] = (d.xyz()[:, 0] - c0).cpu().numpy()
        self.check("I.-1", -1, hold=20, turn=True)

    def steer(self):
        d = self.d
        cfg = self.spec.get("turn", {})
        ticks = cfg.get("ticks", 320)
        duration = ticks * stride.DT
        duty = 0.64
        t0 = 16
        radius = cfg.get("radius", 0.72)
        bias = cfg.get("bias", 0.0)
        side = d.direction
        c0 = (d.xyz()[:, 0] - stride.EDGE).clamp(0.23, 0.55)
        y0 = d.xyz()[:, 1].clamp(-0.10, 0.10)
        ep = self.params["entry"]
        k0 = list(stride.PRIOR)
        # In the incoming frame the second run-up points toward decreasing x.
        cx = d.tensor(0.4725 - ep[:, k0.index("flat_depth")] - ep[:, k0.index("flat_bias")]) + bias
        phase0 = d.tensor([0.0, 0.5, 0.5, 0.0])
        hip = d.front * 0.17449
        init = d.prev.clone()
        last = d.d.heading_w.torch.clone()
        sweep = d.zeros.clone()
        finish = cfg.get("finish", 240)
        bias = cfg.get("bias_x", 0.0)
        feed_x = cfg.get("feed_x", 0.0)
        bias_y = cfg.get("bias_y", 0.0)
        bias_heading = cfg.get("heading", 0.0)
        brake = cfg.get("brake")
        stationary = d.zeros + ticks + t0 + finish
        if "tune" in cfg:
            # The same controller choices are crossed with both directions and repeated placements.
            choices = np.array(cfg["tune"], dtype=float)
            tuning = d.tensor(choices)[(d.ids // 2) % len(choices)]
            bias, feed_x = tuning[:, :2].unbind(1)
            feed_x = feed_x[:, None]
            if tuning.shape[1] > 2:
                bias_y = tuning[:, 2]
            if tuning.shape[1] > 3:
                bias_heading = tuning[:, 3]
            if tuning.shape[1] > 4:
                radius = tuning[:, 4]
            if tuning.shape[1] > 5:
                bias_y = bias_y + side * tuning[:, 5]
            if tuning.shape[1] > 6:
                brake = tuning[:, 6]
            self.turn_grid = tuning.cpu().numpy()
        cx = cx + bias
        for k in range(ticks + t0 + finish):
            p = d.xyz()
            yaw = d.d.heading_w.torch
            s = min(1.0, max(0.0, (k - t0) / ticks))
            a = math.pi * s
            w = math.pi / duration if 0 < s < 1 else 0.0
            gx = c0 + (cx - c0) * s + radius * math.sin(a)
            gy = (1 - s) * y0 + side * 0.775 * (1 - math.cos(a)) + s * bias_y
            dx = (radius * math.cos(a) + (cx - c0) / math.pi) * w + 2.6 * (gx + stride.EDGE - p[:, 0])
            dy = (side * 0.775 * math.sin(a) - y0 / math.pi) * w + 2.6 * (gy - p[:, 1])
            c, s0 = yaw.cos(), yaw.sin()
            vx = (dx * c + dy * s0).clamp(-0.32, 0.53)[:, None]
            vy = (dy * c - dx * s0).clamp(-0.24, 0.24)[:, None]
            wz = (w * side + 3.3 * landing.angle(side * a + s * bias_heading - yaw)).clamp(-1.35, 1.35)[:, None]
            if k >= ticks + t0:
                vx = (vx + feed_x).clamp(-0.35, 0.53)
            ramp = min(1.0, max(0.0, (k - 3) / 18.0)) * min(1.0, max(0.0, (ticks + t0 + finish - k) / 23.0))
            if brake is not None and k >= ticks + t0:
                # Keep the same gait phase for braking in each lane. Allow
                # earlier deceleration if the next riser has come within reach.
                if (ticks + t0 + finish - k - 23) % cfg.get("brake_every", 9) == 0:
                    brake_now = (p[:, 0] - stride.EDGE <= brake) & (stationary > k + 23)
                    stationary = torch.where(brake_now, k + 23, stationary)
                ramp = ((stationary - k) / 23.0).clamp(0.0, 1.0)[:, None]
            target = self.ground_cycle(k, vx, vy, wz, ramp, init, phase0, hip, duty)
            d.advance(target)
            self.observe("turn", None, True)
            now = d.d.heading_w.torch
            sweep += landing.angle(now - last)
            last = now.clone()
        self.sweep = (sweep * side).cpu().numpy()
        if brake is not None:
            self.stats["turn_brake"] = (stationary - ticks - t0).cpu().numpy()
        d.frame(True)
        self.turn_pose = torch.cat((d.xyz(), d.rpy(), d.d.root_lin_vel_w.torch * d.axes), 1).cpu().numpy()
        print("turn end median", np.round(np.median(self.turn_pose, axis=0), 3), flush=True)
        self.good &= (sweep * side - math.pi).abs() < math.radians(12)
        self.live &= (sweep * side - math.pi).abs() < math.radians(12)
        # A trot into the turn and a slow approach on the ground leave
        # different joint velocities. Keep their planted targets independent.
        alignment = "turn_alignment" if "turn_alignment" in self.config else "entry"
        self.use(alignment)
        self.gate.zero_()
        ease = cfg.get("transition", 0)
        ready = cfg.get("ready", 42)
        previous = target.clone()
        for k in range(ready):
            target = d.command(-1, -ready + k - 2, self.config[alignment]["period"])
            if k < ease:
                target = torch.lerp(previous, target, (k + 1) / ease)
            d.advance(target)
            self.observe("ready2", -1)
        self.check("turn", -1, hold=20, turn=True)

    def name(self, level, second):
        if level < -1:
            return "approach" if "approach" in self.config else "flat"
        if level == -1:
            return "entry"
        if level == 13:
            return "top" if second else "crest"
        if level >= 14:
            return "flat"
        return "stair"

    def climb(self, first, last, second):
        d = self.d
        d.frame(second)
        stops = self.spec.get("stops", [6])
        for level in range(first, last):
            name = self.name(level, second)
            if name == "entry" and second and "return" in self.config:
                name = "return"
            if name == "stair" and "restart" in self.config and "restart_guard" not in self.spec:
                if any(0 <= level - k < self.spec.get("restart_count", 3) for k in stops):
                    name = "restart"
            if name == "stair" and self.spec.get("post"):
                # Second step after leaving the flat entry stance or restarting.
                # The previous transfer has left the trailing knee moving quickly.
                post = self.spec["post"]
                after_entry = (second or post.get("both")) and level == 1
                if (level - 1 in stops and post.get("restart", True)) or after_entry:
                    name = "post"
            # Transients differ after an entry from flat ground and after a
            # stationary hold. The schedule depends only on completed strides.
            if name == "stair" and "opening" in self.config and level in self.spec.get("opening", [0, 1, 2]):
                name = "opening"
            if name == "stair" and "settle" in self.config:
                if any(level - k in self.spec.get("settle", [3]) for k in stops):
                    name = "settle"
            if name in ("stair", "restart") and "push_off" in self.config and level - 1 in stops:
                # The second stride is faster than an ordinary climbing stride.
                # It must continue from the previous joint and contact state.
                name = "push_off"
            # The comparison grid changes the gait for exactly three strides
            # after an actual stop. Switching parameters does not touch robot state.
            if name == "stair" and "restart_guard" in self.spec and any(0 <= level - k < 3 for k in stops):
                name = "restart"
                if name not in self.config:
                    self.params[name] = self.params["stair"].copy()
                    self.clock[name] = self.clock["stair"].copy()
                    key = list(stride.PRIOR).index("guard")
                    self.params[name][:, key] = self.spec["restart_guard"]
                    policy = dict(self.config["stair"])
                    policy["params"] = dict(policy["params"], guard=self.spec["restart_guard"])
                    self.config[name] = policy
            settings = self.use(name)
            label = ("II" if second else "I") + f".{level + 1}"
            start = self.time
            period = settings["period"]
            pause = settings["pause"]
            if level in stops:
                pause = self.spec.get("restart_pause", pause)
            if level - 1 in stops:
                pause = self.spec.get("second_pause", pause)
            if level == 12:
                pause = self.spec.get("precrest_pause", pause)
            flip = settings.get("flip", False) ^ bool(settings.get("alternate") and level % 2)
            stop = level + 1 in stops
            required_hold = 20 if stop or level == 13 else 0
            if level == -2 and self.spec.get("approach_hold", False):
                required_hold = 20
            if level == last - 1 and self.spec.get("finish_hold", True):
                required_hold = 20
            if required_hold:
                pause = max(pause, self.spec.get("hold", 45))
            align = self.spec.get("align_entry") if not second and level == -2 else None
            if align:
                assert required_hold and align["ready"] >= required_hold + align["ease"]
                pause = max(pause, align.get("wait", settings["pause"]) + align["ready"])
                handoff = period + pause - align["ready"]
                assert handoff > 0
            self.gate.zero_()
            target = None
            for k in range(period + pause):
                if align and k >= handoff:
                    if k == handoff:
                        # Align by commanding the joints while planted. The measured
                        # posture, contact forces and velocities remain continuous.
                        self.use("entry")
                        self.gate.zero_()
                        assert target is not None
                        previous = target.clone()
                    desired = d.command(-1, k - period - pause - 2, self.config["entry"]["period"])
                    blend = min(1.0, (k - handoff + 1) / max(1, align["ease"]))
                    target = torch.lerp(previous, desired, blend)
                else:
                    target = d.command(level, k + 1, period, flip)
                d.advance(target)
                self.observe(label, level + 1)
            self.check(label, level + 1, required_hold, require_support=self.spec.get("each", False))
            if stop:
                self.spans.append((label, start, self.time))
            if self.over:
                return

    def run(self):
        d, s = self.d, self.spec
        d.audit_motion = True
        d.fast = s.get("graph", True)
        first, last = s.get("first", -1), s.get("last", 14)
        second = s.get("second", False)
        turn_only = s.get("turn_only", False)
        first = s.get("turn_level", 15) if turn_only else first
        if s.get("both") and last == 14 and s.get("bridge", True) and not second:
            last = 15
        d.frame(second)
        settings = self.use("flat" if turn_only else self.name(first, second))
        x = noise(self.rng, d.n, s.get("noise", 0.5))
        if "sweep" in s:
            x = x[np.arange(d.n) // (2 * len(s["sweep"]))]
        if "tune" in s.get("walk_in", {}):
            x = x[np.arange(d.n) // (2 * len(s["walk_in"]["tune"]))]
        if "turn_replay" in s:
            assert turn_only and not s.get("both") and not second and first == 15
            source = (self.home / "runs" / s["turn_replay"] / "course.npz").resolve()
            assert source.is_relative_to(self.home / "runs")
            with np.load(source) as saved:
                meta = json.loads((source.parent / "result.json").read_text())
                labels = [row["label"] for row in meta["stages"] if row["hold"]]
                turn_index = labels.index("I.15")
                previous = saved["holds"][turn_index]
                rows = np.flatnonzero(previous[:, -1] > 0)
                span = 2 * len(s.get("turn", {}).get("tune", [None]))
                assert d.n % span == 0 and len(rows) > 0
                idx = np.repeat(self.rng.choice(rows, size=d.n // span, replace=False), span)
                self.turn_start = idx
                d.restore(d.tensor(previous[idx, :37]))
                d.prev = d.tensor(saved["previous"][turn_index, idx])
            assert not s.get("initial", 45) and not s.get("start_hold", True)
        else:
            d.initialize(first, d.tensor(x))
        hold = s.get("initial", 45)
        for k in range(hold):
            target = d.command(first, -hold + k - 1, settings["period"])
            d.advance(target)
            self.observe("start", first)
        self.check("start", first, 20 if s.get("start_hold", True) else 0)
        if not self.over and "walk_in" in s:
            self.approach(first)
            first = -1
        if not self.over:
            self.climb(first, last, second)
        if (s.get("both") or turn_only) and not self.over:
            self.steer()
            if not self.over and not s.get("only_turn"):
                self.climb(-1, s.get("second_last", 14), True)
        strict = self.good.cpu().numpy()
        contact = self.live.cpu().numpy()
        t = self.first_bad.cpu().numpy()
        hist = torch.stack(self.history).cpu().numpy()
        assert np.isfinite(hist).all()
        stages = torch.stack(self.measured).numpy()
        # Count footprints on every required stair. A single toe touching a riser is insufficient.
        begin = 0
        steps = []
        for ix, item in enumerate(self.segment):
            end = item["tick"]
            if item["label"] not in ("start", "turn"):
                n = item["level"]
                expected = np.clip(n + np.array([1, 1, 0, 0]), 0, 14)
                ok = (hist[begin:end, :, 32:36] == expected) & (hist[begin:end, :, 28:32] > 0)
                dwell = int(self.spec.get("dwell", 3))
                foot = np.lib.stride_tricks.sliding_window_view(ok, dwell, axis=0).all(-1).any(0)
                steps.append(foot)
            begin = end
        visits = np.stack(steps) if steps else np.ones((1, d.n, 4), dtype=bool)
        coverage = visits.all((0, 2))
        events = {}
        timely = np.ones(d.n, bool)
        for label, _, tick in self.spans:
            if tick + 115 > len(hist):
                continue
            start = hist[tick - 1]
            traj = hist[tick : tick + 115]
            travel = (traj[..., 0] - start[:, 0]) * (-1 if label.startswith("II.") else 1)
            seen = np.maximum.accumulate(traj[..., 32:36], axis=0)
            advanced = (seen >= start[None, :, 32:36] + 1).all(2)
            moved = (travel >= 0.63) & advanced & (traj[..., 37] > 0)
            qualifies = np.lib.stride_tricks.sliding_window_view(moved, 10, axis=0).all(-1)
            event = qualifies.any(0) & (traj[-1, :, 37] > 0)
            timely &= event
            events[label] = np.stack(
                (event, travel.max(0), np.where(event, (qualifies.argmax(0) + 10) * 0.02, -1.0)), 1
            )
        ids = np.lexsort(
            (
                np.arange(d.n),
                self.max_wobble.cpu().numpy(),
                -np.where(t < 0, self.time, t),
                -contact.astype(int),
                -strict.astype(int),
                -(strict & coverage).astype(int),
                -(strict & coverage & timely).astype(int),
            )
        )
        chosen = ids[: s.get("samples", 4)]
        if self.spec.get("track", False):
            records = self.track.cpu().numpy()
            assert np.isfinite(records).all()
            self.stats["tracking"] = records
        if self.record:
            seq = torch.stack(self.film).numpy()
            np.savez_compressed(
                self.out / "motion.npz",
                frames=seq[:, chosen],
                ids=chosen,
                names=d.rob.body_names,
                direction=d.direction[chosen].cpu().numpy(),
            )
        np.savez_compressed(
            self.out / "course.npz",
            stages=stages,
            noise=x,
            history=hist[:, chosen],
            method=self.method,
            timely=timely,
            **{"restart_" + key: values for key, values in events.items()},
            peak_speed=d.max_speed.cpu().numpy(),
            peak_torque=d.max_tau.cpu().numpy(),
            limit_residual=d.max_overrun.cpu().numpy(),
            knee_residual=d.max_knee.cpu().numpy(),
            overrun_fraction=(d.extended / d.count).cpu().numpy(),
            above_no_load=(d.moving_fast / d.count).cpu().numpy(),
            peak_strike=d.max_contact.cpu().numpy(),
            **self.snapshots,
            **self.stats,
            coverage=visits,
            good=strict,
            contact=contact,
            first=t,
            ids=chosen,
            sweep=getattr(self, "sweep", np.zeros(d.n)),
            turn_start=getattr(self, "turn_start", np.zeros(0)),
            turn_pose=getattr(self, "turn_pose", np.array([])),
            turn_grid=getattr(self, "turn_grid", np.array([])),
            holds=torch.stack(self.pauses).numpy() if self.pauses else np.array([]),
            previous=torch.stack(self.previous).numpy() if self.previous else np.array([]),
            direction=d.direction.cpu().numpy(),
            max_roll=self.max_wobble.cpu().numpy(),
            clip=(d.clip / d.count).cpu().numpy(),
            contact_id=d.collision.cpu().numpy(),
        )
        (self.out / "library.json").write_text(json.dumps(self.config, indent=2))
        return dict(
            strict=int(strict.sum()),
            complete=int((strict & coverage).sum()),
            contact_safe=int(contact.sum()),
            timely_complete=int((strict & coverage & timely).sum()) if events else None,
            timed_stops=list(events),
            n=d.n,
            time=self.time,
            sim_dt=d.dt,
            duration=self.time * stride.DT,
            stages=self.segment,
            spans=self.spans,
            selected=chosen.tolist(),
            physx_steps=d.physx_steps,
            other_links=[d.sensor.body_names[k] for k in d.others],
            deployment_ready=False,
        )


def run(d, spec, home, out):
    return Course(d, spec, home, out).run()
