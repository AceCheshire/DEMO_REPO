"""Feedback gait parameterization and independent contact checks on the two D1 flights."""

import math
import torch
from isaaclab.utils.math import quat_from_euler_xyz, quat_apply_inverse
import landing

DEPTH = 0.315
RISE = 0.15
EDGE = 13 * DEPTH
WIDTH = 1.55
DT = 0.020


def sat(t):
    return t.clamp(0, 1)


def ease(t):
    t = sat(t)
    return t * t * (3 - 2 * t)


# mean, population scale and bounds of the gait search
PRIOR = dict(
    height=(0.302, 0.016, 0.263, 0.339),
    pitch=(0.36, 0.043, 0.20, 0.49),
    bias=(0.020, 0.014, -0.03, 0.065),
    width=(0.176, 0.009, 0.146, 0.212),
    depth=(0.119, 0.024, 0.054, 0.23),
    clearance=(0.075, 0.017, 0.036, 0.126),
    push=(0.82, 0.105, 0.42, 1.22),
    lead=(0.96, 0.20, 0.18, 1.8),
    rise=(0.395, 0.07, 0.21, 0.61),
    travel=(0.24, 0.05, 0.11, 0.42),
    land=(0.765, 0.05, 0.59, 0.92),
    wrist=(0.0, 0.020, -0.07, 0.07),
    swing=(0.395, 0.033, 0.30, 0.472),
    slope=(0.0, 0.035, -0.10, 0.12),
    dip=(0.013, 0.012, -0.036, 0.04),
    foot_gain=(0.46, 0.20, -0.05, 1.0),
    vx_gain=(0.085, 0.035, -0.02, 0.22),
    vy_gain=(0.105, 0.035, 0.0, 0.25),
    vert=(0.008, 0.010, -0.025, 0.035),
    pitch_gain=(0.43, 0.25, -0.20, 1.35),
    roll_gain=(0.54, 0.23, -0.20, 1.35),
    drive=(0.60, 0.25, -0.3, 1.5),
    az=(0.60, 0.25, -0.3, 1.5),
    tz=(-0.025, 0.04, -0.14, 0.15),
    pressure=(0.025, 0.022, -0.06, 0.095),
    regulate_x=(25.0, 14, -4, 90),
    regulate_y=(30.0, 14, -4, 100),
    damp_x=(4.0, 2.5, -1, 16),
    damp_y=(4.0, 2.5, -1, 16),
    heading=(0.56, 0.28, -0.2, 1.6),
    yaw_rate=(0.041, 0.024, -0.02, 0.14),
    surge=(0.25, 0.18, -0.55, 0.95),
    shift=(0.015, 0.019, -0.065, 0.075),
    swing2=(0.0, 0.020, -0.05, 0.05),
    flat_height=(0.307, 0.018, 0.271, 0.343),
    flat_bias=(0.018, 0.020, -0.035, 0.06),
    flat_depth=(0.115, 0.029, 0.048, 0.205),
    flat_width=(0.173, 0.009, 0.152, 0.201),
    flat_length=(0.337, 0.017, 0.277, 0.394),
    top_span=(0.202, 0.023, 0.132, 0.254),
    top_center=(0.155, 0.015, 0.115, 0.203),
    flat_lift=(0.052, 0.019, 0.021, 0.115),
    flat_wrist=(0.0, 0.019, -0.075, 0.075),
    anchor_x=(0.0, 0.28, -0.35, 1.3),
    anchor_y=(0.0, 0.28, -0.35, 1.3),
    place_x=(0.0, 0.34, -0.75, 1.7),
    place_y=(0.0, 0.34, -0.75, 1.7),
    yaw_place=(0.0, 0.31, -0.75, 1.6),
    reach_x=(0.0, 0.015, -0.050, 0.050),
    reach_y=(0.0, 0.015, -0.050, 0.050),
    front_lift=(0.0, 0.016, -0.035, 0.035),
    front_reach=(0.0, 0.018, -0.045, 0.045),
    front_start=(0.0, 0.015, -0.04, 0.04),
    retract=(0.0, 0.018, -0.045, 0.045),
    air_lead=(0.0, 0.18, -0.50, 0.50),
    soften=(0.0, 0.085, -0.20, 0.35),
    load_shift=(0.0, 0.12, -0.28, 0.28),
    foot_lead=(0.0, 0.15, -0.50, 0.50),
    front_land=(0.0, 0.039, -0.075, 0.145),
    front_length=(0.0, 0.016, -0.04, 0.04),
    tuck=(0.0, 0.014, -0.035, 0.035),
    boost=(0.0, 0.011, -0.024, 0.026),
    race=(0.0, 0.012, -0.027, 0.03),
    guard=(0.0, 0.48, -0.25, 1.55),
    guard_bias=(0.0, 0.007, -0.018, 0.018),
    guard_look=(0.04, 0.015, 0.004, 0.08),
    guard_retract=(0.0, 0.28, -0.55, 0.85),
    guard_rear=(0.0, 0.32, -0.46, 0.84),
    rear_bend=(0.0, 0.0, 0.0, 1.15),
    hip_bend=(1.0, 0.0, 0.0, 1.4),
    knee_window=(0.0, 0.0, 0.0, 1.0),
    rear_early=(0.0, 0.0, 0.0, 0.15),
    rear_relief=(0.0, 0.0, 0.0, 0.06),
)


class Gait:
    def __init__(self, task, env):
        self.task = task
        self.env = env
        self.n = env.num_envs
        self.dev = env.device
        self.rob = env.scene["robot"]
        self.d = self.rob.data
        self.sensor = env.scene["contact_forces"]
        self.ids = torch.arange(self.n, device=self.dev)
        self.zeros = torch.zeros(self.n, device=self.dev)
        self.tensor = self.zeros.new_tensor
        self.joints = [self.rob.joint_names.index(i) for i in task.JOINT_NAMES]
        self.links = [self.rob.body_names.index(i + "_FOOT_LINK") for i in ("FR", "FL", "RR", "RL")]
        self.contacts = [self.sensor.body_names.index(i + "_FOOT_LINK") for i in ("FR", "FL", "RR", "RL")]
        self.others = [j for j in range(len(self.sensor.body_names)) if j not in self.contacts]
        self.shoulder = env._stair_step_plan.shoulder
        self.off = env._stair_step_plan.hip_offset
        self.side = self.tensor([-1, 1, -1, 1])
        self.front = self.tensor([1, 1, -1, -1])
        self.order = self.tensor([0, 1, 1, 0])
        self.limit = self.d.joint_pos_limits.torch[:, self.joints]
        self.task.explicit_pd_ramp(self.rob, self.zeros[:, None] + 1)
        self.dt = self.env.physics_dt
        self.substeps = round(DT / self.dt)
        assert abs(self.env.step_dt - DT) < 1e-6
        self.params = {}
        self.gravity = self.tensor([0, 0, 9.81])
        self.graphs = {}
        self.fast = False
        self.physx_steps = 0
        self.locate()

    def locate(self):
        terrain = self.env.scene.terrain
        terrain.terrain_levels[:] = self.ids % 2
        terrain.terrain_types[:] = (self.ids // 2) % 8
        terrain.env_origins[:] = terrain.terrain_origins[terrain.terrain_levels, terrain.terrain_types]
        self.origin = terrain.env_origins.clone()
        self.direction = 1.0 - 2.0 * terrain.terrain_levels.float()
        self.frame(False)

    def frame(self, second):
        self.second = second
        self.base = self.origin.clone()
        if second:
            self.base[:, 0] += EDGE
            self.base[:, 1] += self.direction * WIDTH
            self.base[:, 2] += 14 * RISE
        self.axes = self.tensor([-1, -1, 1] if second else [1, 1, 1])
        self.heading = math.pi if second else 0.0

    def setup(self, params):
        self.vector = self.tensor(params)
        self.params = dict(zip(PRIOR, self.vector.unbind(1), strict=True))
        self.templates = {}

    def xyz(self):
        return (self.d.root_link_pos_w.torch - self.base) * self.axes

    def feet(self):
        return (self.d.body_pos_w.torch[:, self.links] - self.base[:, None]) * self.axes

    def rpy(self):
        g = self.d.projected_gravity_b.torch
        return torch.stack(
            [
                torch.atan2(-g[:, 1], -g[:, 2]),
                g[:, 0].clamp(-1, 1).asin(),
                landing.angle(self.d.heading_w.torch - self.heading),
            ],
            1,
        )

    def q(self):
        return self.d.joint_pos.torch[:, self.joints].view(-1, 4, 3)

    def state(self):
        return torch.cat(
            (
                self.d.root_link_pos_w.torch - self.origin,
                self.d.root_link_quat_w.torch,
                self.d.root_com_vel_w.torch,
                self.d.joint_pos.torch,
                self.d.joint_vel.torch,
            ),
            dim=1,
        )

    def restore(self, state):
        self.env.scene.reset()
        st = state.clone()
        st[:, :3] += self.origin
        self.rob.write_root_state_to_sim(st[:, :13])
        self.rob.write_joint_position_to_sim_index(position=st[:, 13:25].contiguous())
        self.rob.write_joint_velocity_to_sim_index(velocity=st[:, 25:37].contiguous())
        self.env.action_manager.action.zero_()
        self.env.sim.forward()
        self.prev = self.q().clone()
        self.clear()

    def clear(self):
        self.hit = self.zeros.bool()
        self.tilt = self.zeros.bool()
        self.max_speed = self.zeros.clone()
        self.max_tau = self.zeros.clone()
        self.max_contact = self.zeros.clone()
        self.max_overrun = self.zeros.clone()
        self.max_knee = self.zeros.clone()
        self.extended = self.zeros.clone()
        self.moving_fast = self.zeros.clone()
        self.collision = self.zeros.long() - 1
        self.clip = self.zeros.clone()
        self.count = 0

    def initialize(self, level, perturb=None):
        # level is the index of the rear tread at a hold, with the front feet one tread ahead.
        p = self.params
        f, pos, euler = self.rest(level)
        rot = quat_from_euler_xyz(*euler.unbind(1))
        angles = self.ik(f - pos[:, None], rot)
        pos, euler = pos.clone(), euler.clone()
        if perturb is not None:
            pos += perturb[:, :3]
            euler += perturb[:, 3:6]
            angles += perturb[:, 6:18].reshape(-1, 4, 3)
        euler[:, 2] += self.heading
        state = self.zeros.new_zeros((self.n, 37))
        state[:, :3] = (self.base - self.origin) + (pos + self.tensor([0, 0, 0.005])) * self.axes
        state[:, 3:7] = quat_from_euler_xyz(*euler.unbind(1))
        state[:, self.tensor(self.joints).long() + 13] = angles.flatten(1)
        self.restore(state)
        self.prev = angles.clone()
        self.center = pos.clone()
        self.hold_q = angles
        assert p

    def rest(self, level):
        if (self.second, level) in self.templates:
            return self.templates[(self.second, level)]
        p = self.params
        front = (1 + self.front) * 0.5
        index = (self.zeros + level)[:, None] + front
        x = (index - 1) * DEPTH + p["depth"][:, None]
        y = self.side * p["width"][:, None]
        z = index.clamp(0, 14) * RISE + 0.030
        h, b = p["height"], p["bias"]
        if level < 0 or level >= 14:
            h, b = p["flat_height"], p["flat_bias"]
            y = self.side * p["flat_width"][:, None]
            pivot = (level - 0.5) * DEPTH + p["flat_depth"]
            length = p["flat_length"]
            if self.second and level == 14:
                pivot = EDGE + p["top_center"]
                length = p["top_span"]
            x = pivot[:, None] + self.front * length[:, None] * 0.5
        pos = torch.stack([x.mean(1) + b, self.zeros, z.mean(1) + h], 1)
        slope = (z[:, 0] - z[:, 2]) / RISE
        self.templates[(self.second, level)] = (
            torch.stack([x, y, z], 2),
            pos,
            torch.stack([self.zeros, -p["pitch"] * slope, self.zeros], 1),
        )
        return self.templates[(self.second, level)]

    def ik(self, relative, rotation):
        rot = rotation[:, None].expand(-1, 4, -1)
        real = quat_apply_inverse(rot.reshape(-1, 4), relative.reshape(-1, 3)).reshape(-1, 4, 3)
        return self.task.stair_foot_ik(real - self.shoulder, self.off)

    def ff(self, q, forces):
        a, h, k = q.unbind(2)
        x = -0.2 * h.sin() - 0.21366 * (h + k).sin()
        z = -0.2 * h.cos() - 0.21366 * (h + k).cos()
        fx, fy, fz = forces.unbind(2)
        fplane = -fy * a.sin() + fz * a.cos()
        abad = (z * a.cos() + self.off * a.sin()) * fy - (self.off * a.cos() - z * a.sin()) * fz
        hip = -z * fx + x * fplane
        knee = 0.21366 * ((h + k).cos() * fx - (h + k).sin() * fplane)
        return torch.stack([abad, hip, knee], 2)

    def forces(self, desired, rot, pressure, acceleration):
        prop = pressure / pressure.sum(1, keepdim=True).clamp_min(0.2)
        force = (acceleration + self.gravity) * 15.186
        return self.ff(desired, prop[:, :, None] * quat_apply_inverse(rot, force)[:, None]) / 20

    def advance(self, q):
        target = q.reshape(self.n, 12).clamp(self.limit[..., 0], self.limit[..., 1])
        self.rob.set_joint_position_target_index(target=target, joint_ids=self.joints)
        count = 1 if self.env._physics_handles_decimation else self.substeps
        for _ in range(count):
            self.env.scene.write_data_to_sim()
            self.env.sim.step(render=False)
            self.env.scene.update(dt=DT / count)
            force = self.sensor.data.net_forces_w.torch[:, self.others].norm(dim=2)
            high, link = force.max(1)
            self.collision = torch.where((high > 5) & ~self.hit, link, self.collision)
            self.hit |= high > 5
            self.max_contact = self.max_contact.maximum(high)
            self.tilt |= self.d.projected_gravity_b.torch[:, 2] > -math.cos(0.65)
            peak = self.d.joint_vel.torch.abs().amax(1)
            self.max_speed = self.max_speed.maximum(peak)
            if getattr(self, "audit_motion", False):
                actual = self.d.joint_pos.torch[:, self.joints]
                excess = torch.maximum(self.limit[:, :, 0] - actual, actual - self.limit[:, :, 1])
                self.max_overrun = self.max_overrun.maximum(excess.amax(1))
                self.max_knee = self.max_knee.maximum(excess[:, 2::3].amax(1))
                self.extended += (excess > 0.001).any(1)
                self.moving_fast += peak > 21.0
            tau = self.d.applied_torque.torch
            self.max_tau = self.max_tau.maximum(tau.abs().amax(1))
            self.clip += (tau - self.d.computed_torque.torch).abs().amax(1) > 0.1
            self.count += 1
            self.physx_steps += self.substeps // count
            if getattr(self, "measure_step", None):
                self.measure_step()

    def support(self):
        forces = self.sensor.data.net_forces_w.torch[:, self.contacts]
        points = (self.sensor.data.contact_pos_w.torch[:, self.contacts, 0] - self.base[:, None]) * self.axes
        x, y, z = points.unbind(2)
        ix = (x / DEPTH).floor().add(1).clamp(0, 14)
        edge = x.remainder(DEPTH)
        flight = (x >= 0) & (x < (14 * DEPTH if self.second else EDGE))
        safe = ~flight | ((edge > 0.020) & (edge < DEPTH - 0.020))
        safe &= (z - ix * RISE).abs() < 0.020
        safe &= (x < (14 * DEPTH if self.second else EDGE + 1.75)) & (y.abs() < 0.743)
        safe &= (forces[..., 2] > 5) & (forces[..., :2].norm(dim=2) < forces[..., 2])
        return safe, torch.where(safe, ix, 0), forces

    def command(self, level, time, period=36, flip=False):
        t = self.zeros + time / period
        order = 1 - self.order if flip else self.order
        sign = -1 if flip else 1
        clock = ()
        if hasattr(self, "batch_period"):
            t = time / self.batch_period
            change = self.batch_reverse ^ (self.batch_alternate & bool(level % 2))
            order = torch.where(change[:, None], 1 - self.order, self.order)
            sign = 1 - 2 * change.float()
            clock = (self.batch_period,)
        x = (
            *self.rest(level),
            *self.rest(level + 1),
            t,
            order,
            self.zeros + sign,
            self.vector,
            self.prev,
            self.d.root_lin_vel_w.torch * self.axes,
            self.d.root_ang_vel_w.torch * self.axes,
            self.xyz(),
            self.rpy(),
            self.feet(),
            *clock,
        )
        if self.fast:
            if period not in self.graphs:
                self.cache(period, x)
            graph, inputs, outputs = self.graphs[period]
            for dest, source in zip(inputs, x, strict=True):
                dest.copy_(source)
            graph.replay()
            y = tuple(a.clone() for a in outputs)
        else:
            y = self.control(period, *x)
        target, self.prev, self.goal, self.body_goal, self.tilt_goal, self.expected, self.weight = y
        self.current = self.prev
        return target

    def cache(self, period, values):
        # Only graph the pure Torch calculation. PhysX, sensors, and the motor interface stay live.
        x = tuple(a.clone() for a in values)
        stream = torch.cuda.Stream(device=self.dev)
        stream.wait_stream(torch.cuda.current_stream())
        with torch.cuda.stream(stream):
            for _ in range(3):
                y = self.control(period, *x)
        torch.cuda.current_stream().wait_stream(stream)
        graph = torch.cuda.CUDAGraph()
        with torch.cuda.graph(graph, stream=stream, capture_error_mode="thread_local"):
            output = self.control(period, *x)
        graph.replay()
        assert all(torch.allclose(left, right, atol=1e-5) for left, right in zip(y, output, strict=True))
        self.graphs[period] = graph, x, output

    def control(
        self,
        period,
        a,
        start,
        init,
        b,
        stop,
        terminal,
        t,
        order,
        sign,
        vector,
        prev,
        vel,
        omega,
        xyz,
        attitude,
        feet,
        *clock,
    ):
        if clock:
            period = clock[0]
        p = dict(zip(PRIOR, vector.unbind(1), strict=True))
        front = (1.0 + self.front) * 0.5
        trailing = order * (1.0 - front)
        duration = p["swing"][:, None] + front * p["front_length"][:, None]
        u = sat(
            (
                t[:, None]
                - (0.5 + p["swing2"][:, None]) * order
                - self.front * p["front_start"][:, None]
                + trailing * p["rear_early"][:, None]
            )
            / duration
        )
        mid = p["travel"][:, None]
        alpha = ease((u - mid) / (p["land"][:, None] - mid))
        first = ease(u / p["rise"][:, None])
        drop = (p["land"][:, None] + front * p["front_land"][:, None]).clamp(0.52, 0.91)
        down = ease((u - drop) / (1 - drop))
        ground = b[:, :, 2] - a[:, :, 2]
        foot = torch.lerp(a, b, alpha[:, :, None])
        wrist = torch.where(ground > 0.1, p["wrist"][:, None], p["flat_wrist"][:, None])
        lift = torch.where(ground > 0.1, p["clearance"][:, None], p["flat_lift"][:, None])
        lift = lift + self.front * p["front_lift"][:, None]
        wrist = wrist + self.front * p["front_reach"][:, None] + p["retract"][:, None] * (2 * u - 1)
        foot[:, :, 0] += wrist * torch.sin(math.pi * u)
        reach = ease((u - 0.15) / 0.37) * ease((1.0 - u) / 0.20) * front
        foot[:, :, 0] -= reach * p["tuck"][:, None]
        foot[:, :, 2] = a[:, :, 2] + first * ground + (first - down) * lift
        # Reference changes from the first to second support line.
        z = sat(t - p["tz"])
        wave = 0.5 - 0.5 * (z * math.pi).cos()
        pos = torch.lerp(start, stop, wave[:, None])
        pulse = ease(sat(t) / 0.22) * ease((0.54 - sat(t)) / 0.24)
        pos[:, 0] += pulse * p["race"]
        pos[:, 2] += pulse * p["boost"]
        pos[:, 2] -= p["dip"] * (4 * wave * (1 - wave))
        pos[:, 1] += sign * p["shift"] * (2 * math.pi * sat(t)).sin()
        rpy = torch.lerp(init, terminal, wave[:, None])
        rpy[:, 1] += p["slope"] * (4 * wave * (1 - wave))
        ref_vel = (stop - start) * (math.pi / (period * DT * 2) * (z * math.pi).sin())[:, None]
        dv = (vel - ref_vel).clamp(-0.5, 0.5)
        error = (xyz - pos).clamp(-0.08, 0.08)
        corr = p["foot_gain"][:, None] * error
        corr[:, 0] += p["vx_gain"] * dv[:, 0]
        corr[:, 1] += p["vy_gain"] * dv[:, 1]
        swing = (4 * u * (1 - u))[:, :, None]
        foot += swing * corr[:, None]
        err = (attitude - rpy).clamp(-0.2, 0.2)
        offset = (err + 0.047 * omega).clamp(-0.25, 0.25)
        rel = foot - pos[:, None]
        # Keep measured ground anchors under the stance feet and correct the landing
        # location only while the foot is airborne. The gains are learned independently.
        air = ease(u / 0.20) * ease((1.0 - u) / 0.18)
        weight = 1.0 - air
        anchor = (feet - foot).clamp(-0.06, 0.06)
        rel[:, :, 0] += p["anchor_x"][:, None] * anchor[:, :, 0] * weight
        rel[:, :, 1] += p["anchor_y"][:, None] * anchor[:, :, 1] * weight
        turn = err[:, 2:3] * p["yaw_place"][:, None]
        land = air * ease(u / 0.60)
        rel[:, :, 0] += land * (self.side * 0.17 * turn - error[:, :1] * p["place_x"][:, None] + p["reach_x"][:, None])
        rel[:, :, 1] += land * (
            -self.front * 0.16 * turn - error[:, 1:2] * p["place_y"][:, None] + sign[:, None] * p["reach_y"][:, None]
        )
        yaw = (err[:, 2] * p["heading"] + omega[:, 2] * p["yaw_rate"]).clamp(-0.20, 0.20)
        yaw = yaw[:, None] * (1 - 1.8 * swing[:, :, 0])
        rel[:, :, 0] -= self.side * 0.17 * yaw
        rel[:, :, 1] += self.front * 0.16 * yaw
        rel[:, :, 0] += p["surge"][:, None] * error[:, :1]
        rel[:, :, 2] -= self.front * 0.16 * p["pitch_gain"][:, None] * offset[:, 1:2]
        rel[:, :, 2] += self.side * 0.165 * p["roll_gain"][:, None] * offset[:, :1]
        # A corner of the body can pitch and roll down toward a riser even when
        # the base is on track. Use the measured twist to predict this loss.
        xarm = (foot[:, :, 0] - pos[:, :1]).clamp(-0.36, 0.38)
        yarm = foot[:, :, 1] - pos[:, 1:2]
        local_height = error[:, 2:3] + DT * ref_vel[:, 2:3] + yarm * err[:, :1] - xarm * err[:, 1:2]
        local_rate = dv[:, 2:3] + yarm * omega[:, :1] - xarm * omega[:, 1:2]
        lost = (p["guard_bias"][:, None] - local_height - p["guard_look"][:, None] * local_rate).clamp(0, 0.057)
        risk = lost * ease(u / 0.40) * ease((1.0 - u) / 0.21)
        rel[:, :, 2] += risk * (front * p["guard"][:, None] + (1.0 - front) * p["guard_rear"][:, None])
        rel[:, :, 0] -= risk * front * p["guard_retract"][:, None]
        # Gently lift the remaining rear support before its scheduled swing.
        # This applies a kinematic reference only. Contact is resolved by PhysX.
        release = ease((t - 0.27) / 0.18) * ease((0.69 - t) / 0.14)
        rel[:, :, 2] += (p["rear_relief"] * release)[:, None] * trailing
        rot = quat_from_euler_xyz(*rpy.unbind(1))
        q = self.ik(rel, rot)
        # The plain IK solution can ask the trailing knee to straighten past
        # its URDF extension limit. Shorten the commanded leg and compensate
        # the hip to keep the hip-to-foot vector on its original ray.
        bend = p["rear_bend"][:, None]
        old = q[:, :, 2]
        phase = ease((t - 0.25) / 0.12) * ease((0.60 - t) / 0.09)
        gate = 1.0 - p["knee_window"] * (1.0 - phase)
        new = old - (old + bend).clamp_min(0.0) * (1.0 - front) * gate[:, None]
        shift = torch.atan2(0.21366 * old.sin(), 0.20 + 0.21366 * old.cos()) - torch.atan2(
            0.21366 * new.sin(), 0.20 + 0.21366 * new.cos()
        )
        q = torch.stack((q[:, :, 0], q[:, :, 1] + p["hip_bend"][:, None] * shift, new), dim=2)
        norm = p["pressure"] / p["swing"]
        pressure = (1 - ease((u + norm[:, None]) / 0.22)) + ease((u - 0.78 + norm[:, None]) / 0.22)
        pressure = torch.where((u <= 0) | (u >= 1), 1.0, pressure)
        pressure *= 1.0 + self.front * p["vert"][:, None] * 8.0
        pressure *= 1.0 + self.front * (p["load_shift"] * torch.sin(2 * math.pi * sat(t)))[:, None]
        acc = (stop - start) * ((z * math.pi).cos() * (math.pi / (period * DT)) ** 2 * 0.5)[:, None]
        acc *= ((z > 0) & (z < 1))[:, None]
        acc[:, 0] *= p["drive"]
        acc[:, 2] *= p["az"]
        acc[:, 0] -= (p["regulate_x"] * error[:, 0] + p["damp_x"] * dv[:, 0]).clamp(-3.5, 3.5)
        acc[:, 1] -= (p["regulate_y"] * error[:, 1] + p["damp_y"] * dv[:, 1]).clamp(-3.5, 3.5)
        target = q + p["push"][:, None, None] * self.forces(q, rot, pressure, acc)
        lead = p["lead"][:, None] + self.front * p["foot_lead"][:, None] + air * p["air_lead"][:, None]
        delta = (q - prev).clamp(-0.18, 0.18)
        target += lead[:, :, None] * delta
        target -= p["soften"][:, None, None] * (q - prev).clamp(-0.45, 0.45)
        return target, q, foot, pos, rpy, ref_vel, pressure
