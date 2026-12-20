"""Switchback landing and crossed water-direction × front-leg experiment in Isaac Lab PhysX."""

import json
import math
import random

import numpy as np
import torch
from isaaclab.utils.math import quat_apply, quat_apply_inverse, quat_from_euler_xyz

import bottle

import stone

LANE = stone.LANE
LENGTH = 1.75
RUN = 0.315
RISE = 0.15
LEVEL = RISE * 14
EDGE = RUN * 13
SPEC = bottle.parameters(0.4, capacity=2.0, radius=0.065, dry=0.15)
DT = 0.02


def tile(difficulty, cfg):
    """Two mirrored lanes with a continuous landing. The local origin is the incoming first riser."""
    import trimesh

    sign = 1 if difficulty < 0.5 else -1
    base = np.array([4.6, cfg.size[1] / 2, 0.0])
    solids = []

    def block(x, y, z, dx, dy, dz):
        part = trimesh.creation.box(extents=(dx, dy, dz))
        part.apply_translation(base + np.array([EDGE + x, sign * y, z]))
        solids.append(part)

    # Top blocks isolate each 15 cm riser face for the photo material.
    for returning in (False, True):
        count = 14 if returning else 13
        x0 = 0 if returning else -EDGE
        h0 = LEVEL if returning else 0.0
        for i in range(count):
            x = x0 + (-1 if returning else 1) * (i + 0.5) * RUN
            y = LANE + stone.HALF / 2 if returning else -stone.HALF / 2
            top = h0 + RISE * (i + 1)
            block(x, y, top - RISE / 2, RUN, stone.SLAB, RISE)
            block(x, y, (top - RISE - 0.18) / 2, RUN, stone.SLAB, top - RISE + 0.18)
    block(-EDGE - 2.0, -stone.HALF / 2, -0.09, 4.0, stone.SLAB, 0.18)
    block(LENGTH / 2, LANE / 2, LEVEL / 2 - 0.09, LENGTH, stone.SLAB * 2, LEVEL + 0.18)
    return [trimesh.util.concatenate(solids)], base


materials = stone.materials


def layout(manifest):
    # Each matched group contains one unloaded, one rigid, and six identical mobile rigs.
    trials = []
    for i in range(manifest["num_envs"] // 8):
        seed = manifest["first_seed"] + i
        rng = random.Random(seed)
        direction = 1 if i % 2 == 0 else -1
        common = dict(
            direction=direction,
            seed=seed,
            x=rng.uniform(-0.04, 0.04),
            y=rng.uniform(-0.04, 0.04),
            yaw=rng.uniform(-0.08, 0.08),
            column=(i // 2) % 8,
        )
        slots = list(range(8))
        rng.shuffle(slots)
        for j in slots:
            if manifest.get("recovery") and j < 2:
                j += 8  # All copies carry mobile water. Slot two remains the matched turn source.
            trials.append(dict(**common, slot=j, bare=j == 0, locked=j < 2, spec=SPEC, radius=0.065))
    return trials


def configure(cfg, manifest, cases=None):
    gen = cfg.scene.terrain.terrain_generator
    gen.size = (11.0, 5.4)
    gen.num_rows = 2
    gen.num_cols = 8
    gen.difficulty_range = (0.0, 1.0)
    cfg.mission_risers = (0.15, 0.15)
    cfg.scene.terrain.max_init_terrain_level = 1
    gen.sub_terrains["straight_stair"].function = stone.decorate(tile)
    bottle.install(cfg, layout(manifest) if cases is None else cases)


def angle(x):
    return torch.atan2(x.sin(), x.cos())


def smooth(x):
    x = x.clamp(0, 1)
    return x.square() * (3 - 2 * x)


class Rig:
    def __init__(self, task, env, manifest, cases=None):
        self.task, self.env, self.manifest = task, env, manifest
        self.cases = layout(manifest) if cases is None else cases
        self.n = env.num_envs
        self.robot = env.scene["robot"]
        self.data = self.robot.data
        self.tensor = self.data.joint_pos.torch.new_tensor
        self.zeros = torch.zeros(self.n, device=env.device)
        self.ids = torch.arange(self.n, device=env.device)
        self.joints = [self.robot.joint_names.index(n) for n in task.JOINT_NAMES]
        self.sensor = env.scene["contact_forces"]
        self.feet = [self.sensor.find_bodies(f"{name}_FOOT_LINK")[0][0] for name in ("FR", "FL", "RR", "RL")]
        self.links = [self.robot.find_bodies(f"{name}_FOOT_LINK")[0][0] for name in ("FR", "FL", "RR", "RL")]
        self.links_tensor = torch.tensor(self.links, device=env.device)
        self.side = self.tensor([-1, 1, -1, 1])
        self.hip = self.tensor([0.17449, 0.17449, -0.17449, -0.17449])
        self.offset = self.tensor([-0.097399, 0.097412, -0.09740, 0.097412])
        self.y0 = self.side * 0.062 + self.offset
        self.direction = self.col("direction")
        self.slot = self.col("slot").long()
        self.group = self.ids // 8
        self.source = self.ids.reshape(-1, 8)[(self.slot == 2).reshape(-1, 8)]
        self.src = self.source[self.group]
        self.limits = self.data.joint_pos_limits.torch[:, self.joints]
        terrain = env.scene.terrain
        terrain.terrain_levels[:] = (self.direction < 0).long()
        terrain.terrain_types[:] = self.col("column").long()
        terrain.env_origins[:] = terrain.terrain_origins[terrain.terrain_levels, terrain.terrain_types]
        self.origin = terrain.env_origins + self.tensor([EDGE, 0.0, LEVEL])
        self.shell = env.scene["shell"]
        self.mode = env.scene["mode_mass"]
        for obj, key in [(self.mode, "modal_kg"), (self.shell, "fixed_kg")]:
            expected = self.tensor([c["spec"][key] for c in self.cases])
            assert (obj.data.body_mass.torch.view(self.n) - expected).abs().max() < 1e-4
        self.task.explicit_pd_ramp(self.robot, self.zeros[:, None] + 1)
        self.height = 0.31
        self.previous = None
        assert abs(env.step_dt - DT) < 1e-6

    def col(self, k):
        return self.tensor([c[k] for c in self.cases])

    def pose(self):
        return self.data.root_link_pos_w.torch - self.origin

    def start(self, x, y, yaw):
        state = self.zeros.new_zeros(self.n, 13)
        state[:, :3] = self.origin + torch.stack([x, y, self.zeros + self.height + 0.033], 1)
        state[:, 3:7] = quat_from_euler_xyz(self.zeros, self.zeros, yaw)
        self.robot.write_root_state_to_sim(state)
        q = self.idle()
        self.robot.write_joint_position_to_sim_index(position=q.flatten(1), joint_ids=self.joints)
        self.robot.write_joint_velocity_to_sim_index(velocity=q.flatten(1) * 0, joint_ids=self.joints)
        modal_z = self.tensor([c["spec"]["modal_z"] for c in self.cases])
        for obj, h in [(self.shell, 0), (self.mode, modal_z)]:
            p = state.clone()
            p[:, 2] += bottle.BASE + h - 5 * (self.slot == 0)
            obj.write_root_state_to_sim(p)
        self.previous = q.clone()
        self.env.sim.forward()
        self.clear()

    def idle(self):
        return self.ik(self.zeros[:, None] + self.hip * 0 - 0.022, self.offset + self.side * 0.010, -self.height)

    def ik(self, x, y, z):
        xyz = torch.stack(torch.broadcast_tensors(x, y, torch.as_tensor(z, device=x.device)), 2)
        return self.task.stair_foot_ik(xyz, self.offset)

    def clear(self):
        self.bad = self.zeros.bool()
        self.fell = self.zeros.bool()
        self.body = self.zeros.bool()
        self.peak = self.zeros.clone()
        self.peakroll = self.zeros.clone()
        self.torque = self.zeros.clone()
        self.clip = self.zeros.clone()
        self.samples = 0
        self.first_body = self.zeros - 1
        self.touch = self.zeros.new_zeros(self.n, len(self.sensor.body_names))

    def contacts(self):
        return (
            self.sensor.data.net_forces_w.torch[:, self.feet],
            self.sensor.data.contact_pos_w.torch[:, self.feet, 0] - self.origin[:, None],
        )

    def measure(self):
        g = self.data.projected_gravity_b.torch
        self.peakroll = self.peakroll.maximum(torch.atan2(-g[:, 1], -g[:, 2]).abs())
        self.fell |= (-g[:, 2] < math.cos(0.65)) | (self.pose()[:, 2] < 0.16)
        self.body |= self.task.nonfoot_contact(self.env)
        self.first_body = torch.where(
            self.body & (self.first_body < 0), self.env.physics_dt * self.samples, self.first_body
        )
        self.touch = self.touch.maximum(self.sensor.data.net_forces_w.torch.norm(dim=2))
        self.peak = self.peak.maximum(self.data.joint_vel.torch.abs().amax(1))
        tau = self.data.applied_torque.torch
        self.torque = self.torque.maximum(tau.abs().amax(1))
        self.clip += (self.data.computed_torque.torch - tau).abs().amax(1) > 0.1
        self.samples += 1
        self.bad |= self.body | self.fell

    def drive(self, q, pressure, ff=0.78, lead=0.85):
        # Offsets implement the same Jacobian gravity approximation as the local diagonal gait.
        abad, hip, knee = q.unbind(2)
        x = -0.20 * hip.sin() - 0.21366 * (hip + knee).sin()
        y = self.offset * abad.cos() + (0.20 * hip.cos() + 0.21366 * (hip + knee).cos()) * abad.sin()
        jac = torch.stack([y, -x * abad.cos(), 0.21366 * (hip + knee).sin() * abad.cos()], 2)
        support = pressure / pressure.sum(1, keepdim=True).clamp_min(0.25)
        extra = -ff * (15.186 * 9.81 / 20) * support[:, :, None] * jac
        target = q + extra + lead * (q - self.previous).clamp(-0.18, 0.18)
        self.previous = q.clone()
        target = target.flatten(1).clamp(self.limits[..., 0], self.limits[..., 1])
        self.robot.set_joint_position_target_index(target=target, joint_ids=self.joints)
        env = self.env
        count = 1 if env._physics_handles_decimation else env.cfg.decimation
        for _ in range(count):
            env.scene.write_data_to_sim()
            env.sim.step(render=False)
            env.scene.update(dt=env.step_dt / count)
            self.measure()

    def info(self, i):
        return dict(
            peak_roll_deg=float(self.peakroll[i].rad2deg()),
            peak_joint=float(self.peak[i]),
            peak_torque=float(self.torque[i]),
            clip=float(self.clip[i]) / self.samples,
            body=bool(self.body[i]),
            fall=bool(self.fell[i]),
        )

    def turn(self, window=None):
        self.start(0.64 + self.col("x"), self.col("y"), self.col("yaw"))
        duration = 6.0
        duty = 0.64
        count = int((duration + 4.5) / DT)
        phase0 = self.tensor([0.0, 0.5, 0.5, 0.0])
        yaw0 = self.col("yaw")
        last = yaw0
        rotation = self.zeros.clone()
        outside = self.zeros.bool()
        hold = self.zeros.clone()
        rms = self.zeros.clone()
        min_edge = self.zeros + torch.inf
        start = torch.cat(
            [self.pose(), self.data.root_link_quat_w.torch, self.data.joint_pos.torch, self.data.joint_vel.torch], 1
        )
        self.start_delta = (start - start[self.src]).abs().max().item()
        assert self.start_delta < 1e-5
        peak = self.zeros.clone()
        brake = self.zeros + 20
        for k in (range(count) if window is None else range(*window)):
            t = k * DT
            p = self.pose()
            heading = self.data.heading_w.torch
            turn = min(1.0, max(0.0, (t - 0.60) / duration))
            a = math.pi * turn
            speed = math.pi / duration if 0 < turn < 1 else 0
            goal_h = a * self.direction
            goal_x = 0.64 + 0.53 * math.sin(a) - 0.39 * turn**3
            goal_y = self.direction * 0.775 * (1 - math.cos(a))
            dx = (0.53 * math.cos(a) - 1.17 * turn**2 / math.pi) * speed + 2.0 * (goal_x - p[:, 0])
            dy = self.direction * 0.775 * math.sin(a) * speed + 2.0 * (goal_y - p[:, 1])
            c, s = heading.cos(), heading.sin()
            vx = (dx * c + dy * s).clamp(-0.32, 0.55)[:, None]
            vy = (dy * c - dx * s).clamp(-0.25, 0.25)[:, None]
            wz = (self.direction * speed + 3 * angle(goal_h - heading)).clamp(-1.35, 1.35)[:, None]
            if hasattr(self, "approach"):
                vx, brake, braking = self.approach(t, vx, p[:, 0], brake)
            else:
                brake = torch.where(((p[:, 0] < 0.352) & (t > 6.5)) | (t >= 9.0), brake.clamp_max(t), brake)
                braking = ((t - brake) / 0.42).clamp(0, 1)[:, None]
            ramp = min(1.0, max(0.0, (t - 0.36) / 0.34)) * (1 - braking)
            phase = (t / 0.36 + phase0).remainder(1.0)
            u = ((phase - duty) / (1 - duty)).clamp(0, 1)
            travel = 0.36 * (duty / 2 - phase + smooth(u))
            vel = self.data.root_lin_vel_b.torch
            shift = (0.005 + self.zeros)[:, None]
            end_x = getattr(self, "stop_target", 0.267)
            fb = (0.48 * (end_x - p[:, :1]) + 0.135 * vel[:, :1]).clamp(-0.085, 0.085)
            x = -0.022 + (0.010 + fb) * braking
            if hasattr(self, "capture_pitch"):
                x = x + self.capture_pitch(braking)
            x = x + ramp * (
                -shift + travel * (vx * 1.18 - wz * self.y0 * 1.25) + 0.10 * (vel[:, :1] - vx).clamp(-0.4, 0.4)
            )
            y = (
                self.offset
                + self.side * 0.01
                + ramp * (travel * (vy * 1.25 + wz * self.hip * 1.25) + 0.10 * (vel[:, 1:2] - vy).clamp(-0.3, 0.3))
            )
            y += braking * 0.12 * vel[:, 1:2].clamp(-0.30, 0.30)
            z = -self.height + ramp * 0.052 * torch.sin(math.pi * u).square()
            pitch = self.data.projected_gravity_b.torch[:, :1]
            z -= braking * self.hip * (0.70 * pitch + 0.04 * self.data.root_ang_vel_b.torch[:, 1:2]).clamp(-0.2, 0.2)
            q = self.ik(x, y, z)
            pressure = torch.sin(math.pi * (phase / duty).clamp(0, 1)).clamp_min(0).sqrt()
            pressure = (1 - ramp) + ramp * pressure.expand(self.n, 4)
            if hasattr(self, "transition"):
                self.transition(k, q, pressure, rotation, outside, hold, min_edge)
            else:
                self.drive(q, pressure)
            heading = self.data.heading_w.torch
            rotation += angle(heading - last)
            last = heading.clone()
            p = self.pose()
            feet = self.data.body_pos_w.torch[:, self.links] - self.origin[:, None]
            margin = torch.stack(
                [
                    feet[:, :, 0],
                    LENGTH - feet[:, :, 0],
                    feet[:, :, 1] * self.direction[:, None] + LANE / 2,
                    1.5 * LANE - feet[:, :, 1] * self.direction[:, None],
                ],
                2,
            ).amin((1, 2))
            outside |= margin < 0.03
            min_edge = min_edge.minimum(margin)
            offset = self.mode.data.root_link_pos_w.torch - self.shell.data.root_link_pos_w.torch
            dist = quat_apply_inverse(self.shell.data.root_link_quat_w.torch, offset)[:, :2].norm(dim=1)
            rms += dist.square()
            peak = peak.maximum(dist)
            ready = ((rotation * self.direction - math.pi).abs() < math.radians(12)) & (
                angle(heading - math.pi).abs() < math.radians(10)
            )
            ready &= ((p[:, 1] - self.direction * LANE).abs() < 0.15) & ((p[:, 0] - 0.34).abs() < 0.11)
            ready &= (
                (self.data.root_lin_vel_w.torch.norm(dim=1) < 0.15)
                & (self.data.root_ang_vel_w.torch.norm(dim=1) < 0.55)
                & (-self.data.projected_gravity_b.torch[:, 2] > math.cos(0.23))
            )
            hold = torch.where(ready, hold + 1, 0)
            if k % 50 == 49 or k == count - 1:
                print(
                    "turn",
                    round(t, 2),
                    "xy, heading, roll, failed, edge, hold",
                    [
                        round(float(x), 3)
                        for x in [
                            p[:, 0].median(),
                            (p[:, 1] * self.direction).median(),
                            (rotation * self.direction).median(),
                            self.peakroll.median(),
                            self.bad.sum(),
                            outside.sum(),
                            (hold >= 25).sum(),
                        ]
                    ],
                    flush=True,
                )
        if window is not None:
            self.turn_end = (rotation, outside, hold, min_edge)
            return
        self.good = (hold >= 25) & ~outside & ~self.bad
        if hasattr(self, "transition"):
            self.turn_end = (rotation, outside, hold, min_edge)
        assert torch.isfinite(torch.stack([p[:, 0], rotation, self.peakroll, rms, self.peak, self.torque])).all()
        self.turns = []
        for i in self.ids.tolist():
            case = self.cases[i]
            if self.slot[i] > 2 and "arm" not in case:
                continue
            self.turns.append(
                dict(
                    seed=self.cases[i]["seed"],
                    direction=int(self.direction[i]),
                    load=case["arm"] if "arm" in case else ["bare", "locked", "water"][self.slot[i]],
                    slot=int(self.slot[i]),
                    success=bool(self.good[i]),
                    initial=[self.cases[i][k] for k in ("x", "y", "yaw")],
                    end_heading_deg=float(heading[i].rad2deg()),
                    min_edge=float(min_edge[i]),
                    rotation_deg=float(rotation[i].rad2deg()),
                    end_xy=p[i, :2].tolist(),
                    outside=bool(outside[i]),
                    hold_s=DT * float(hold[i]),
                    rms_mm=float(rms[i].div(count).sqrt() * 1000),
                    peak_mm=float(peak[i] * 1000),
                    **self.info(i),
                )
            )
        print(
            "turn successes",
            [sum(r["success"] for r in self.turns if r["load"] == k) for k in ("bare", "locked", "water")],
            flush=True,
        )

    def water(self):
        p = self.mode.data.root_link_pos_w.torch - self.shell.data.root_link_pos_w.torch
        q = self.shell.data.root_link_quat_w.torch
        v = self.mode.data.root_link_lin_vel_w.torch - self.shell.data.root_link_lin_vel_w.torch
        v = v - torch.linalg.cross(self.shell.data.root_link_ang_vel_w.torch, p)
        return quat_apply_inverse(q, p), quat_apply_inverse(q, v)

    def fork(self, replay):
        # All six mobile copies share the same measured robot, bottle and joint state at the turn exit.
        src = torch.where(self.slot >= 2, self.src, self.ids)
        source_ok = self.good[src]
        states = [
            torch.cat([obj.data.root_link_pose_w.torch, obj.data.root_com_vel_w.torch], 1)[src].clone()
            for obj in (self.robot, self.shell, self.mode)
        ]
        joints = self.data.joint_pos.torch[src].clone()
        rates = self.data.joint_vel.torch[src].clone()
        order = [0, 1, 5, 4, 3, 2, 7, 6] if replay else list(range(8))
        self.choice = torch.tensor(order, device=self.env.device)[self.slot]
        self.lead = self.choice % 2
        self.phase = self.tensor([0, 0, -1, -1, 1, 1, 0, 0])[self.choice]
        self.test = self.phase != 0
        pos, speed = self.water()
        if not hasattr(self, "capture"):
            self.capture = (
                states,
                joints,
                rates,
                pos,
                speed,
                self.previous.clone(),
                self.shell.data.root_link_lin_vel_w.torch[src].clone(),
            )
        states, joints, rates, pos, speed, self.previous, saved_v = self.capture
        states = [x.clone() for x in states]
        shell, mode = states[1:]
        self.natural_velocity = speed[src, 1].clone()
        self.natural_offset = pos[src, 1].clone()
        # Zero-crossing intervention. Only the liquid coordinate changes, with equal energy for each sign.
        center = self.zeros.new_zeros(self.n, 3)
        center[:, 2] = SPEC["modal_z"]
        separation = quat_apply(shell[:, 3:7], center)
        shift = torch.zeros_like(center)
        shift[:, 1] = self.phase * 0.32
        speed = saved_v + torch.linalg.cross(shell[:, 10:13], separation) + quat_apply(shell[:, 3:7], shift)
        mode[self.test, :3] = (shell[:, :3] + separation)[self.test]
        mode[self.test, 7:10] = speed[self.test]
        self.env.scene.reset()
        for obj, state in zip([self.robot, self.shell, self.mode], states, strict=True):
            obj.write_root_state_to_sim(state)
        self.robot.write_joint_position_to_sim_index(position=joints)
        self.robot.write_joint_velocity_to_sim_index(velocity=rates)
        self.task.explicit_pd_ramp(self.robot, self.zeros[:, None] + 1)
        self.env.sim.forward()
        self.previous = self.previous[src].clone()
        self.clear()
        pos, vel = self.water()
        self.start_y = pos[:, 1].clone()
        self.start_v = vel[:, 1].clone()
        self.mismatch = 0.0
        for field in [
            self.data.root_link_pose_w,
            self.data.root_com_vel_w,
            self.data.joint_pos,
            self.data.joint_vel,
            self.shell.data.root_link_pose_w,
            self.shell.data.root_com_vel_w,
        ]:
            values = field.torch
            diff = (values - values[src]).abs().max().item()
            self.mismatch = max(self.mismatch, diff)
        print(
            "Fork checks",
            self.mismatch,
            float(self.start_y[self.test].abs().max()),
            float((self.start_v - 0.32 * self.phase)[self.test].abs().max()),
            flush=True,
        )
        self.start_feet = self.data.body_link_pos_w.torch[:, self.links] - self.origin[:, None]
        self.foot_delta = (self.start_feet - self.start_feet[src]).abs().max().item()
        print("Initial foot discrepancy", self.foot_delta, flush=True)
        assert self.foot_delta < 1e-5
        assert self.mismatch < 1e-5 and self.start_y[self.test].abs().max() < 1e-5
        assert (self.start_v - 0.32 * self.phase)[self.test].abs().max() < 1e-4
        return source_ok

    def support_margin(self, support):
        # Signed distance of the projected combined COM from the convex support polygon.
        feet = self.sensor.data.contact_pos_w.torch[:, self.feet, 0, :2]
        feet = torch.nan_to_num(feet - self.origin[:, None, :2])
        mass = self.data.body_mass.torch
        com = ((self.data.body_com_pos_w.torch[:, :, :2] - self.origin[:, None, :2]) * mass[..., None]).sum(1)
        for obj, key in [(self.mode, "modal_kg"), (self.shell, "fixed_kg")]:
            com += (obj.data.root_com_pos_w.torch[:, :2] - self.origin[:, :2]) * SPEC[key]
        com = com / (mass.sum(1)[:, None] + SPEC["total_kg"])
        # Order FR, FL, RL, RR is counter-clockwise. Skip a missing corner for three contacts.
        order = [0, 1, 3, 2]
        feet, support = feet[:, order], support[:, order]
        right = torch.where(support.roll(-1, 1)[..., None], feet.roll(-1, 1), feet.roll(-2, 1))
        line = right - feet
        v = com[:, None] - feet
        d = (line[:, :, 0] * v[:, :, 1] - line[:, :, 1] * v[:, :, 0]) / line.norm(dim=2).clamp_min(1e-5)
        return torch.where(support & (support.sum(1) >= 3)[:, None], d, torch.inf).amin(1)

    def step_targets(self, u, start_x, params, selected, sign, diagonal, weight, reach):
        bias, _, approach, height, descent, onset, support_pitch = params
        shift = smooth(u / 0.18)
        load = smooth((u - 0.05) / 0.16)
        lift = smooth((u - 0.16) / 0.19)
        lift -= descent * smooth((u - 0.438) / 0.16)
        advance = smooth((u - onset) / 0.18)
        land = smooth((u - 0.53) / 0.22)
        settle = smooth((u - 0.59) / 0.25)
        y = self.offset + self.side * 0.01 + sign * bias * shift * (1 - 0.65 * settle)
        p = self.pose()
        vel = self.data.root_lin_vel_b.torch
        fb = (0.48 * (start_x - p[:, :1]) + 0.135 * vel[:, :1]).clamp(-0.085, 0.085)
        y += 0.12 * vel[:, 1:2].clamp(-0.30, 0.30)
        y = torch.where(selected, self.offset + self.side * 0.01 + 0.02 * sign * shift, y)
        x = -0.012 + fb + approach * shift - 0.005 * settle
        x = torch.where(selected, x * (1 - advance) + reach * advance - 0.010 * settle, x)
        z = -self.height + selected * (height * lift - 0.009 * settle)
        pitch = self.data.projected_gravity_b.torch[:, :1]
        correct = self.hip * (0.80 * pitch + 0.04 * self.data.root_ang_vel_b.torch[:, 1:2]).clamp(-0.2, 0.2)
        z -= (~selected) * self.hip * support_pitch * shift * (1 + 2.0 * settle)
        z += torch.where(selected, (x + self.hip) * pitch.clamp(-0.2, 0.2) * lift, -correct)
        roll = -self.data.projected_gravity_b.torch[:, 1:2]
        z += (~selected) * self.y0 * (0.8 * roll + 0.035 * self.data.root_ang_vel_b.torch[:, :1]).clamp(-0.23, 0.23)
        z -= selected * 0.13 * sign * roll.clamp(-0.15, 0.15) * lift
        q = self.ik(x, y, z)
        pressure = torch.lerp(weight * 0.25, diagonal, load)
        pressure = torch.lerp(pressure, weight * 0.25, land)
        return q, pressure

    def step_contacts(self):
        forces, pts = self.contacts()
        foot = self.data.body_link_pos_w.torch[self.ids, self.links_tensor[self.lead]] - self.origin
        depth = -pts[:, :, 0]
        loaded = (forces[:, :, 2] > 5) & (forces[:, :, :2].norm(dim=2) < forces[:, :, 2])
        top = loaded & (depth > 0.02) & (depth < RUN - 0.02) & ((pts[:, :, 2] - RISE).abs() < 0.02)
        top &= (pts[:, :, 1] - self.direction[:, None] * LANE).abs() < LANE / 2
        support = (loaded & (depth < 0) & (pts[:, :, 2].abs() < 0.02)) | top
        contact = top[self.ids, self.lead]
        return forces, foot, depth, top, support, contact

    def test_step(self, replay=False, profile=None):
        bias, reach0, approach = 0.049, 0.047, 0.035
        height, descent, onset, support_pitch = 0.226, 0.26, 0.291, 0.04
        if profile is not None:
            bias, reach0, approach, height, descent, onset, support_pitch = profile.split(1, dim=1)
        valid = self.fork(replay)
        weight = torch.ones_like(self.zeros[:, None]).expand(-1, 4)
        selected = self.lead[:, None] == self.tensor([0, 1, 2, 3])
        sign = self.side[self.lead][:, None]
        diagonal = torch.where(
            self.side == sign, self.tensor([0.0, 0.0, 0.44, 0.44]), self.tensor([0.44, 0.44, 0.12, 0.12])
        )
        start_x = self.pose()[:, :1].clone()
        reach = (start_x + reach0 - self.hip[0]).clamp(0.08, 0.31)
        slip = self.zeros.clone()
        good_ticks = self.zeros.clone()
        sustained = self.zeros.clone()
        first = self.zeros - 1
        edge = self.zeros.bool()
        bad_order = self.zeros.bool()
        minimum = self.zeros + torch.inf
        valid_samples = self.zeros.clone()
        clearance = self.zeros - 1
        front_dist = self.zeros - 1
        start_angle = self.data.heading_w.torch.clone()
        for k in range(61):
            t = k * DT
            u = self.zeros[:, None] + t
            params = bias, reach0, approach, height, descent, onset, support_pitch
            q, pressure = self.step_targets(u, start_x, params, selected, sign, diagonal, weight, reach)
            self.drive(q, pressure)
            forces, foot, depth, top, support, contact = self.step_contacts()
            bad_order |= top[self.ids, 1 - self.lead] & (first < 0)
            edge |= (depth[self.ids, self.lead].abs() < 0.02) & (forces[self.ids, self.lead, 0] > 5)
            first = torch.where(contact & (first < 0), t, first)
            good_ticks = torch.where(contact, good_ticks + 1, 0)
            sustained = sustained.maximum(good_ticks)
            foot_v = self.data.body_lin_vel_w.torch[:, self.links, :2].norm(dim=2)
            slip += DT * (foot_v * support).sum(1)
            if k >= 8:
                if profile is None:
                    minimum = minimum.minimum(self.support_margin(support))
                valid_samples += support.sum(1) >= 3
                clearance = clearance.maximum(foot[:, 2] - 0.036)
                front_dist = front_dist.maximum(-foot[:, 0])
        settled = -self.data.projected_gravity_b.torch[:, 2] > math.cos(0.30)
        settled &= angle(self.data.heading_w.torch - start_angle).abs() < 0.30
        success = ~self.bad & ~bad_order & settled & (sustained >= 5) & (good_ticks > 0)
        assert torch.isfinite(torch.stack([self.peak, self.peakroll, self.torque, self.start_v, front_dist])).all()
        if profile is not None:
            return dict(
                success=success,
                body=self.body,
                fall=self.fell,
                contact=good_ticks > 0,
                first=first,
                ticks=sustained,
                peak=self.peak,
                tilt=self.peakroll.rad2deg(),
                clip=self.clip / self.samples,
                slip=slip,
                torque=self.torque,
                depth=front_dist,
                clearance=clearance,
                wrong_first=bad_order,
            )
        fields = dict(
            first_body=self.first_body,
            success=success,
            turn_ok=valid,
            hit=edge,
            wrong_first=bad_order,
            first=first,
            slip_sum_m=slip,
            contact_s=DT * sustained,
            end_contact=good_ticks > 0,
            clearance=clearance,
            forward_depth=front_dist,
            start_x=start_x[:, 0],
            margin=minimum,
            margin_ticks=valid_samples,
            vy=self.start_v,
            y=self.start_y,
            natural_vy=self.natural_velocity,
            natural_y=self.natural_offset,
            roll_deg=self.peakroll.rad2deg(),
            peak_joint=self.peak,
            peak_torque=self.torque,
            clip=self.clip / self.samples,
            fall=self.fell,
            body=self.body,
        )
        raw = {k: v.tolist() for k, v in fields.items()}
        trials = []
        for i, c in enumerate(self.cases):
            if c["slot"] < 2:
                continue
            row = {k: v[i] for k, v in raw.items()}
            if not math.isfinite(row["margin"]):
                row["margin"] = None
            row["front_x"] = self.start_feet[i, :2, 0].tolist()
            branch = int(self.choice[i])
            row.update(
                seed=c["seed"],
                direction=c["direction"],
                lead=("FR", "FL")[branch % 2],
                condition=("right", "left", "natural")[branch // 2 - 1],
            )
            row["contacts"] = {
                k: round(v, 2)
                for k, v in zip(self.sensor.body_names, self.touch[i].tolist())
                if v > 5 and not k.endswith("_FOOT_LINK")
            }
            trials.append(row)
        print("step successes", [int((success & (self.choice == s)).sum()) for s in range(2, 8)], flush=True)
        return trials


@torch.no_grad()
def proceed(task, vec, runner, actors, root, out, mode):
    manifest = json.loads((root / "inputs.json").read_text())
    rig = Rig(task, vec.unwrapped, manifest)
    rig.turn()
    steps = rig.test_step()
    replay = rig.test_step(replay=True)
    return dict(
        turns=rig.turns,
        steps=steps,
        replay=replay,
        fork_error=rig.mismatch,
        spec=SPEC,
        initial_error=rig.start_delta,
        foot_error=rig.foot_delta,
        physics_dt=rig.env.physics_dt,
        control_dt=DT,
        ppo_updates=0,
        deployment_ready=False,
    )
