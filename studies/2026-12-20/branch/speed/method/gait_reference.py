"""Simulation-only D1 diagonal foot trajectories, with per-leg load compensation."""
import math
import xml.etree.ElementTree as ET

import torch


class Diagonal:
    def __init__(self, motion, settings, anchor):
        self.motion = motion
        self.anchor = anchor
        task, env, data = motion.task, motion.env, motion.data
        robot = env.scene["robot"]
        ids = [robot.joint_names.index(n) for n in task.JOINT_NAMES]
        self.default = data.default_joint_pos.torch[:, ids]
        self.low, self.high = data.joint_pos_limits.torch[:, ids].unbind(-1)
        tensor = motion.scale.new_tensor
        tree = ET.parse(task.SOURCE_URDF)
        origins = [tree.find(f"./joint[@name='{name}']/origin").get("xyz").split() for name in task.JOINT_NAMES]
        origin = tensor([[float(x) for x in row] for row in origins]).view(4, 3, 3)
        self.x = origin[:, 0, 0]
        self.y = origin[:, 0, 1] + origin[:, 1, 1]
        self.offset = origin[:, 1, 1]
        self.phase = tensor([0., 0.5, 0.5, 0.])
        self.configure(settings)

    def configure(self, settings):
        self.settings = self.motion.scale.new_tensor(settings)
        if self.settings.ndim == 1:
            self.settings = self.settings[None, :]
        self.weight = 0.0

    def apply(self, walking, obs):
        m = self.motion
        cmd, env, data = m.cmd, m.env, m.data
        period, duty, height, lift, load, stride, gain, shift, width, damping, fade = self.settings.split(1, dim=1)
        elapsed = (env.episode_length_buf * env.step_dt - cmd.walk_start_time)[:, None]
        phase = (elapsed / period + self.phase).remainder(1.0)
        x = m.task.relative_position(env)[:, 0:1]
        ramp = ((elapsed - 0.12) / 0.46).clamp(0, 1)
        ramp = torch.where(fade > 0, ramp.minimum(((-x - 2.2) / fade.clamp_min(0.01)).clamp(0, 1)), ramp)
        self.weight = ramp.square() * (3 - 2 * ramp) * (cmd.phase == 2)[:, None]
        speed = cmd.vel_command_b[:, 0:1]
        yaw = 1.6 * cmd.vel_command_b[:, 2:3]
        velocity = data.root_lin_vel_b.torch[:, :2]
        error_x = (velocity[:, :1] - speed).clamp(-0.45, 0.45)
        error_y = velocity[:, 1:2].clamp(-0.35, 0.35)
        # Cubic horizontal return matches the stance velocity at lift-off and touchdown.
        u = ((phase - duty) / (1 - duty)).clamp(0, 1)
        contact = (phase / duty).clamp(0, 1)
        travel = (duty / 2 - phase + u.square() * (3 - 2 * u)) * period
        vx = speed * stride - yaw * self.y
        vy = yaw * self.x - 0.6 * m.task.relative_position(env)[:, 1:2].clamp(-0.3, 0.3)
        step_x = travel * vx + gain * error_x + shift
        step_y = self.offset + self.offset.sign() * width + travel * vy + gain * error_y
        step_z = -height + lift * torch.sin(math.pi * u).square()
        xyz = torch.stack((step_x, step_y, step_z), dim=2)
        angles = m.task.stair_foot_ik(xyz, self.offset)
        # Approximate the vertical ground load by a smooth stance envelope. Convert
        # -Jz.T F to a target offset through the existing 20 Nm/rad explicit drive.
        pressure = torch.sin(math.pi * contact).clamp_min(0).sqrt()
        pressure = pressure / pressure.sum(1, keepdim=True).clamp_min(0.5)
        abad, hip, knee = angles.unbind(2)
        jac_z = torch.stack((step_y, -step_x * abad.cos(), 0.21366 * (hip + knee).sin() * abad.cos()), dim=2)
        ff = -(15.186 * 9.81 / 20) * (load * pressure)[:, :, None] * jac_z
        active = m.previous[:, None, None]
        if not hasattr(self, "previous"):
            self.previous = angles
        lead = damping[:, :, None] * (angles - self.previous).clamp(-0.18, 0.18) * active
        self.previous = angles.clone()
        self.swing = phase >= duty
        self.arc = torch.sin(math.pi * u).square()
        reference = (angles + ff + lead).flatten(1)
        # At initialization the learned correction is exactly zero. Keep the raw
        # walking controller for startup and blend back before the stair handoff.
        residual = (walking - self.anchor(obs)) * m.scale
        target = reference + 0.12 * torch.tanh(residual / 0.24)
        action = (target.clamp(self.low, self.high) - self.default) / m.scale
        return torch.lerp(walking, action, self.weight)
