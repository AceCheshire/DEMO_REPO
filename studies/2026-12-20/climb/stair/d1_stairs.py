"""Build, train, evaluate, and show the D1 preparation or stair PhysX workflow."""

import hashlib
import json
import math
import os
import re
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path
from xml.etree import ElementTree as ET

from stair_assets import (
    FINISH_X,
    FIRST_RISER_X,
    LAST_RISER_X,
    NUM_RISERS,
    PASSIVE_BASE_HEIGHT_M,
    PASSIVE_POS_RAD,
    RISERS_M,
    SECOND_FLIGHT_X,
    STAIR_END_X,
    TREAD_M,
    WIDTH_M,
    stair_mesh,
)

ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parent.parent
WORKFLOW = ROOT.name
IS_PREP = WORKFLOW == "stair_prep"
ROBOT_LAB = WORKSPACE / ".upstream/robot_lab/source/robot_lab"
RUNTIME = ROOT / ".runtime"
SHARED_MODEL = WORKSPACE / ".runtime/model"
SOURCE_URDF = WORKSPACE / "model/edu_description/urdf/edu.urdf"
SEED = 42
SPAWN_BASE_HEIGHT_M = 0.35
JOINT_NAMES = [f"{leg}_{joint}_JOINT" for leg in ("FR", "FL", "RR", "RL") for joint in ("ABAD", "HIP", "KNEE")]
UPSTREAM_COMMIT = "26acb225aad129e222da7a34ba11f39e29b73e39"
FOOT_COLLISION_RADIUS_M = 0.036
LEVELS = (0.03, 0.05, 0.08, 0.10, 0.12, 0.15)


def spawn_x(lower_landing_m):
    return -lower_landing_m + 0.89


def verify_common_assets():
    other = ROOT.parent / ("stair" if IS_PREP else "stair_prep") / "stair_assets.py"
    if not other.is_file() or other.read_bytes() != (ROOT / "stair_assets.py").read_bytes():
        raise ValueError("The two workflows must retain identical stair and D1 asset generation code")


def explicit_pd_ramp(asset, gain):
    """Update explicit DC-motor gains without enabling a second PhysX joint drive."""
    actuator = asset.actuators["legs"]
    if getattr(actuator, "is_implicit_model", False):
        raise RuntimeError("The D1 task requires an explicit DC-motor actuator")
    actuator.stiffness[:] = 20.0 * gain
    actuator.damping[:] = 0.5 * gain


def unexpected_body_contact(env):
    # Belly support is allowed while learning to rise, then disqualifies the attempt.
    return nonfoot_contact(env) & mission(env).standing_confirmed


def stair_body_contact(env):
    # Include brief contacts from the intermediate 5 ms samples in the 20 ms termination check.
    return mission(env).body_supported | unexpected_body_contact(env)


def stair_failure(env):
    terms = env.termination_manager
    return (terms.get_term("body_support") | terms.get_term("fall") | terms.get_term("failed_transfer")).float()


def acquisition_timeout(env):
    return (env.episode_length_buf * env.step_dt >= 30) & (mission(env).phase < 2) & env.cfg.prep_supervisor


def premature_travel(env):
    travel = (relative_position(env)[:, 0] - spawn_x(env.cfg.lower_landing_m)).abs()
    return (travel > 0.30) & (mission(env).phase < 2) & env.cfg.prep_supervisor


def surveyed_height(x, y, riser, lower_landing_m, tread=TREAD_M, width=WIDTH_M):
    """Piecewise surveyed walking surface, with an explicit validity mask."""
    import torch

    level = (torch.floor(x / tread) + 1).clamp(0, NUM_RISERS)
    level = torch.where(x >= (NUM_RISERS - 1) * tread, NUM_RISERS, level)
    height = level * riser
    second = (torch.floor((x - SECOND_FLIGHT_X) / tread) + 1).clamp(0, NUM_RISERS)
    height += second * riser
    end = STAIR_END_X
    valid = torch.isfinite(x) & torch.isfinite(y) & (x >= -lower_landing_m) & (x <= end) & (y.abs() <= width / 2)
    return height, valid


def mission(env):
    return env.command_manager.get_term("base_velocity")


def walking_alignment_cost(env):
    import torch

    y = relative_position(env)[:, 1]
    heading = env.scene["robot"].data.heading_w.torch
    yaw = torch.atan2(heading.sin(), heading.cos())
    cost = (y / 0.25).square() + (yaw / 0.35).square()
    return cost.clamp(max=2.0) * (mission(env).phase == 2)


def foot_contacts(env, *, first_flight_only=False):
    """Tread-top support, including contact location and the force direction."""
    import torch

    robot = env.scene["robot"]
    sensor = env.scene["contact_forces"]
    if not hasattr(env, "_tread_foot_ids"):
        names = [f"{leg}_FOOT_LINK" for leg in ("FR", "FL", "RR", "RL")]
        env._tread_foot_ids = (
            [sensor.find_bodies(name)[0][0] for name in names],
            [robot.find_bodies(name)[0][0] for name in names],
        )
    ids, body_ids = env._tread_foot_ids
    forces = sensor.data.net_forces_w.torch[:, ids]
    points = sensor.data.contact_pos_w
    if points is None:
        raise RuntimeError("Tread support requires tracked contact points; do not substitute foot origins")
    points = points.torch[:, ids]
    if points.shape[2] != 1:
        raise RuntimeError("Expected one terrain partner per foot contact sensor")
    points = points[:, :, 0] - env.scene.env_origins[:, None]
    rise = forces.new_tensor(env.cfg.mission_risers)[env.scene.terrain.terrain_levels, None]
    height, valid = surveyed_height(points[:, :, 0], points[:, :, 1], rise, env.cfg.lower_landing_m)
    # Reject contacts on the vertical face or within 2 cm of a riser edge.
    edge_distance = torch.remainder(points[:, :, 0], TREAD_M)
    flight = (points[:, :, 0] >= FIRST_RISER_X) & (points[:, :, 0] < LAST_RISER_X)
    away_from_edge = ~flight | ((edge_distance > 0.02) & (edge_distance < TREAD_M - 0.02))
    top = valid & ((points[:, :, 2] - height).abs() < 0.02) & away_from_edge
    if first_flight_only:
        top &= (points[:, :, 0] >= FIRST_RISER_X) & (points[:, :, 0] < LAST_RISER_X + TREAD_M)
    supported = top & (forces[:, :, 2] > 5) & (forces[:, :, :2].norm(dim=2) < forces[:, :, 2].clamp_min(0))
    return supported, forces, body_ids


def nonfoot_contact(env):
    sensor = env.scene["contact_forces"]
    ids = [i for i, name in enumerate(sensor.body_names) if not name.endswith("_FOOT_LINK")]
    force = sensor.data.net_forces_w.torch[:, ids].norm(dim=2)
    audit = getattr(env, "_gait_audit", None)
    if audit is not None:
        active = audit.active & mission(env).standing_confirmed
        audit.body_peak = audit.body_peak.maximum(force * active[:, None])
    return (force > 5).any(dim=1)


def relative_base_height(env):
    pos = relative_position(env)
    rise = pos.new_tensor(env.cfg.mission_risers)[env.scene.terrain.terrain_levels]
    floor, _ = surveyed_height(pos[:, 0], pos[:, 1], rise, env.cfg.lower_landing_m)
    return pos[:, 2] - floor


def prep_reset_fraction(env, env_ids):
    """Deterministic batches with matched root and joint resets."""
    import torch

    ids = torch.arange(env.num_envs, device=env.device)[env_ids]
    if not env.cfg.mission_training:
        return torch.ones(len(ids), device=env.device)
    belly, intermediate = env.cfg.prep_reset_mix
    fraction = torch.frac(ids * 0.61803398875)
    return torch.where(fraction < belly, 1.0, torch.where(fraction < belly + intermediate, 0.55, 0.0))


def sequence_complete(env):
    cmd = mission(env)
    done = cmd.entry_confirmed
    if not IS_PREP:
        done = done & (cmd.stop_time >= 0.5)
    return done & ~cmd.body_supported


def failed_transfer(env):
    cmd = mission(env)
    x = relative_position(env)[:, 0]
    return ((x >= -1.43) & ~cmd.transferred) | ((x >= -0.20) & ~cmd.entry_confirmed)


def transfer_quality(env):
    cmd = mission(env)
    vx = env.scene["robot"].data.root_lin_vel_w.torch[:, 0]
    return (1 - ((vx - 0.50) / 0.15).square()).clamp(-1, 1) * (
        cmd.standing_confirmed & ~cmd.entry_confirmed & (cmd.vel_command_b[:, 0] > 0.46)
    )


def transfer_tilt_cost(env):
    """Build tilt margin while the stair actor is qualifying on the flat approach."""
    cmd = mission(env)
    vertical = -env.scene["robot"].data.projected_gravity_b.torch[:, 2]
    margin = (math.cos(0.15) - vertical) / (math.cos(0.15) - math.cos(0.25))
    return margin.clamp(0, 2) * (cmd.transferred & ~cmd.entry_confirmed)


def transfer_confirmed(env):
    return mission(env).just_entered.float()


def mission_progress(env, min_command=0.15):
    cmd = mission(env)
    velocity = env.scene["robot"].data.root_lin_vel_w.torch[:, 0]
    return velocity.clamp(-0.25, 0.60) * ((cmd.phase == 2) & (cmd.vel_command_b[:, 0] > min_command))


def arrival_hold_progress(env):
    return (mission(env).stop_time / 0.5).clamp(0, 1)


def front_tread_progress(env, include_entry=False):
    """Favor front paws bearing weight on treads while the robot advances."""
    support, forces, _ = foot_contacts(env, first_flight_only=include_entry)
    pos = relative_position(env)
    flight = (pos[:, 0] >= FIRST_RISER_X) & (pos[:, 0] <= LAST_RISER_X)
    advancing = env.scene["robot"].data.root_lin_vel_w.torch[:, 0].clamp(0, 0.5) / 0.5
    if include_entry:
        flight |= (pos[:, 0] >= FIRST_RISER_X - 0.35) & (pos[:, 0] < FIRST_RISER_X)
        advancing = (0.20 + 0.80 * advancing) * (mission(env).phase == 2)
    vertical = forces[:, :2, 2].nan_to_num().clamp(0, 40)
    return (support[:, :2] * vertical).sum(dim=1).clamp(max=40) * (flight * advancing) / 40


def front_swing_clearance(env, partial_credit=False, rear_weight=0.0):
    """Reward unloaded, advancing feet for clearing the tread ahead."""
    import torch

    _, force, body_ids = foot_contacts(env)
    robot = env.scene["robot"]
    swing_ids = body_ids if rear_weight else body_ids[:2]
    feet = robot.data.body_pos_w.torch[:, swing_ids] - env.scene.env_origins[:, None]
    x, y, z = feet.unbind(dim=2)
    riser = z.new_tensor(env.cfg.mission_risers)[env.scene.terrain.terrain_levels, None]
    current, _ = surveyed_height(x, y, riser, env.cfg.lower_landing_m)
    ahead, valid = surveyed_height(x + 0.13, y, riser, env.cfg.lower_landing_m)
    approaching_edge = valid & (ahead > current + 0.005) & (x <= LAST_RISER_X)
    airborne = torch.linalg.vector_norm(force[:, :len(swing_ids)], dim=2) < 5.0
    forward = (robot.data.body_lin_vel_w.torch[:, swing_ids, 0] / 0.4).clamp(0, 1)
    if partial_credit:
        # Start rewarding lift on the approach to a riser, before the foot reaches tread height.
        target_lift = (ahead - current + 0.015).clamp_min(0.015)
        clearance = ((z - current - 0.015) / target_lift).clamp(0, 1)
    else:
        clearance = ((z - ahead - 0.015) / 0.055).clamp(0, 1)
    per_foot = clearance * forward * (approaching_edge & airborne)
    front_score = per_foot[:, :2].mean(dim=1)
    return front_score + rear_weight * per_foot[:, 2:].mean(dim=1) if rear_weight else front_score


def stair_vertical_progress(env):
    """Give signed credit for gaining elevation in the riser approach and flight."""
    env_x = relative_position(env)[:, 0]
    climbing = (env_x >= FIRST_RISER_X - 0.35) & (env_x <= LAST_RISER_X + TREAD_M) & (mission(env).phase == 2)
    return env.scene["robot"].data.root_lin_vel_w.torch[:, 2].clamp(-0.5, 0.5) * climbing


def stair_stall_cost(env):
    cmd = mission(env)
    desired = cmd.vel_command_b[:, 0]
    minimum = (0.45 * desired).clamp_min(0.08)
    forward = env.scene["robot"].data.root_lin_vel_w.torch[:, 0]
    return ((minimum - forward) / minimum).clamp(0, 1) * ((cmd.phase == 2) & (desired > 0.18))


def loaded_foot(env):
    return mission(env).new_feet


def step_event(env, event):
    # Each event is paid only once per foot and riser, even on retries.
    plan = env._stair_step_plan
    events = plan.events[:, event].float() + plan.rear.events[:, event].float()
    return events * ~stair_body_contact(env)


def stair_riser_progress(env):
    cmd = mission(env)
    return cmd.new_risers_passed * (cmd.foot_level[:, :2].amax(1) >= cmd.risers_passed)


def step_overspeed(env):
    plan = env._stair_step_plan
    speed = env.scene["robot"].data.root_lin_vel_w.torch[:, 0]
    limit = env.cfg.step_speed + 0.12 if env.cfg.moving_step else 0.12
    active = (plan.active & ~plan.touched_down) | (plan.rear.active & ~plan.rear.touched_down)
    return (speed - limit).clamp(0, 0.6).square() * active


def stair_low_body_cost(env):
    x = relative_position(env)[:, 0]
    on_flight = (x >= FIRST_RISER_X) & (x <= LAST_RISER_X + TREAD_M) & (mission(env).phase == 2)
    shortfall = ((0.22 - relative_base_height(env)) / 0.12).clamp(0, 1)
    return shortfall.square() * on_flight


def stair_foot_ik(toe_from_shoulder, hip_offset):
    """Solve D1's abduction, hip and knee angles for a toe target in base coordinates."""
    import torch

    thigh, shank = 0.20, 0.21366
    x, y, z = toe_from_shoulder.unbind(dim=-1)
    sagittal_z = -(y.square() + z.square() - hip_offset.square()).clamp_min(1e-6).sqrt()
    abad = torch.atan2(z, y) - torch.atan2(sagittal_z, hip_offset)
    abad = torch.atan2(abad.sin(), abad.cos())
    cosine = (x.square() + sagittal_z.square() - thigh**2 - shank**2) / (2 * thigh * shank)
    knee = -cosine.clamp(-1, 1).acos()
    hip = torch.atan2(-x, -sagittal_z) - torch.atan2(shank * knee.sin(), thigh + shank * knee.cos())
    return torch.stack((abad, hip, knee), dim=-1)


class StairStepPlanner:
    """Guide one foot or a supported diagonal pair while the policy controls stance."""

    def __init__(self, env, robot, joint_ids, rear_only=False):
        import torch

        self.env, self.robot, self.joint_ids = env, robot, joint_ids
        self.ids = torch.arange(env.num_envs, device=env.device)
        self.leg = torch.zeros_like(self.ids)
        self.active = torch.zeros_like(self.ids, dtype=torch.bool)
        self.touched_down = torch.zeros_like(self.active)
        self.shifted = torch.zeros_like(self.active)
        self.crossed = torch.zeros_like(self.active)
        self.events = torch.zeros((env.num_envs, 3), device=env.device, dtype=torch.bool)
        self.rewarded = torch.zeros((env.num_envs, 4, 3), device=env.device)
        self.origin = torch.zeros((env.num_envs, 3), device=env.device)
        self.shift_time = torch.zeros(env.num_envs, device=env.device)
        self.cleared_tread = torch.zeros_like(self.active)
        self.elapsed = torch.zeros_like(self.ids, dtype=torch.float32)
        self.progress = torch.zeros_like(self.elapsed)
        self.cooldown = torch.zeros_like(self.elapsed)
        self.start = torch.zeros((env.num_envs, 3), device=env.device)
        self.goal = torch.zeros_like(self.start)
        self.stance_feet = torch.zeros((env.num_envs, 4, 3), device=env.device)
        urdf = ET.parse(SOURCE_URDF).getroot()
        shoulder = []
        hip_offset = []
        for leg in ("FR", "FL", "RR", "RL"):
            abad_origin = urdf.find(f"./joint[@name='{leg}_ABAD_JOINT']/origin").get("xyz").split()
            hip_origin = urdf.find(f"./joint[@name='{leg}_HIP_JOINT']/origin").get("xyz").split()
            shoulder.append([float(value) for value in abad_origin])
            hip_offset.append(float(hip_origin[1]))
        self.shoulder = self.start.new_tensor(shoulder)
        self.hip_offset = self.start.new_tensor(hip_offset)
        self.rear_only = rear_only
        self.rear = None if rear_only else StairStepPlanner(env, robot, joint_ids, rear_only=True)
        self.legs = torch.arange(4, device=env.device)[None, :]
        self.depth = torch.zeros_like(self.elapsed)

    def reset(self, ids):
        if self.rear is not None:
            self.rear.reset(ids)
        self.active[ids] = False
        self.shifted[ids] = False
        self.crossed[ids] = False
        self.events[ids] = False
        self.rewarded[ids] = 0
        self.shift_time[ids] = 0
        self.touched_down[ids] = False
        self.cleared_tread[ids] = False
        self.elapsed[ids] = 0
        self.progress[ids] = 0
        self.cooldown[ids] = 0

    def moving_swing(self, targets, peer, contact):
        """Permit overlapping swings only on diagonals with two other load-bearing feet."""
        import torch
        from isaaclab.utils.math import quat_apply_inverse

        env, robot, ids = self.env, self.robot, self.ids
        cfg = env.cfg
        support, force, foot_ids = contact
        feet = robot.data.body_pos_w.torch[:, foot_ids] - env.scene.env_origins[:, None]
        x, y, z = feet.unbind(dim=2)
        edge = (torch.floor(x / TREAD_M) + 1) * TREAD_M
        lead = edge - x
        rise = z.new_tensor(cfg.mission_risers)[env.scene.terrain.terrain_levels, None]
        top, valid = surveyed_height(edge + 0.07, y, rise, cfg.lower_landing_m)
        paired = torch.as_tensor(cfg.paired_step, device=env.device).reshape(-1, 1)
        rear = self.legs >= 2
        enabled = (paired & rear) if self.rear_only else ~(paired & rear)
        near = (edge >= 0) & (edge <= LAST_RISER_X + 1e-4) & (lead <= cfg.lead)
        walking = (mission(env).phase == 2) & mission(env).entry_confirmed
        busy = paired & (peer.active & ~peer.touched_down)[:, None]
        available = support & ~(busy & (self.legs == peer.leg[:, None]))
        enabled = enabled & (~busy | (self.legs + peer.leg[:, None] == 3))
        load = force[:, :, 2].clamp(0, 250) * available
        others = available.sum(1, keepdim=True) - available.int()
        supported = (others >= 2) & ((load.sum(1, keepdim=True) - load) >= 70)
        unloading = (force[:, :, 2] < cfg.release_n) & (robot.data.body_lin_vel_w.torch[:, foot_ids, 2] > -0.15)
        speed_ok = robot.data.root_lin_vel_w.torch[:, :2].norm(dim=1) <= cfg.plan_speed
        ready = near & valid & supported & unloading & speed_ok[:, None] & enabled
        self.gates = torch.stack((
            near, valid, others >= 2, others >= 3, unloading, speed_ok[:, None].expand_as(near),
            (self.cooldown <= 0)[:, None].expand_as(near), ready,
        ), dim=2)
        # The reference rises quickly, then moves across the edge during the natural swing.
        done = self.active & (~walking | (self.elapsed >= 0.28) | self.touched_down)
        self.cooldown = torch.where(done, 0.04, (self.cooldown - env.step_dt).clamp_min(0))
        self.active &= ~done
        starting = ~self.active & (self.cooldown <= 0) & walking & ready.any(1) & (cfg.assist > 0)
        leg = torch.where(ready, lead, float("inf")).argmin(1)
        self.leg = torch.where(starting, leg, self.leg)
        selected = (ids, self.leg)
        toe = feet[selected]
        self.active |= starting
        self.shifted &= ~starting
        released = self.active & ~self.shifted & (force[selected][:, 2] < 12) & supported[selected]
        self.shifted |= released
        self.elapsed = torch.where(starting, 0.0, self.elapsed)
        self.start = torch.where(starting[:, None], toe, self.start)
        depth = torch.where(self.leg >= 2, cfg.rear_depth, 0.070)
        self.depth = torch.where(starting, depth, self.depth)
        dest = torch.stack((edge[selected] + depth, toe[:, 1], top[selected] + 0.028), 1)
        self.goal = torch.where(starting[:, None], dest, self.goal)
        self.cleared_tread &= ~starting
        self.crossed &= ~starting
        self.touched_down &= ~starting
        lip = self.goal[:, 0] - self.depth
        floor = self.goal[:, 2] - 0.028
        air = self.active & (force[selected].norm(dim=1) < 5.0)
        high = toe[:, 2] >= floor + FOOT_COLLISION_RADIUS_M + 0.005
        clearance = air & high & ~self.cleared_tread & (toe[:, 0] < lip)
        self.cleared_tread |= clearance
        crossing = air & high & self.cleared_tread & ~self.crossed & (toe[:, 0] >= lip + 0.025)
        self.crossed |= crossing
        contacts = env.scene["contact_forces"].data.contact_pos_w.torch[:, env._tread_foot_ids[0], 0]
        point = contacts[selected] - env.scene.env_origins
        touchdown = self.active & self.crossed & ~self.touched_down & support[selected]
        touchdown &= (point[:, 0] > lip + 0.02) & (point[:, 0] < lip + TREAD_M)
        touchdown &= (point[:, 2] - floor).abs() < 0.02
        self.touched_down |= touchdown
        level = (lip / TREAD_M).round() + 1
        previous = self.rewarded[selected]
        self.events[:] = torch.stack((clearance, crossing, touchdown), 1) & (level[:, None] > previous)
        self.rewarded[selected] = torch.where(self.events, level[:, None], previous)
        self.elapsed += env.step_dt * self.active
        lift = (self.elapsed / 0.070).clamp(0, 1)
        advance = ((self.elapsed - 0.035) / 0.095).clamp(0, 1)
        lower = ((self.elapsed - 0.13) / 0.07).clamp(0, 1)
        target = torch.lerp(self.start, self.goal, advance[:, None])
        peak = torch.maximum(self.start[:, 2], floor + cfg.clearance + 0.028)
        target[:, 2] = torch.lerp(torch.lerp(self.start[:, 2], peak, lift), self.goal[:, 2], lower)
        target_b = quat_apply_inverse(robot.data.root_quat_w.torch, target - relative_position(env))
        angles = stair_foot_ik(target_b - self.shoulder[self.leg], self.hip_offset[self.leg])
        limits = robot.data.joint_pos_limits.torch[:, self.joint_ids].reshape(env.num_envs, 4, 3, 2)[selected]
        angles = angles.clamp(limits[:, :, 0], limits[:, :, 1])
        # Small residuals leave the stance and gait timing entirely with the PPO actor.
        fade = ((0.22 - self.elapsed) / 0.075).clamp(0, 1)
        weight = cfg.assist * fade * (self.elapsed / 0.04).clamp(0, 1) * self.active * ~self.touched_down
        targets[selected] = torch.lerp(targets[selected], angles, weight[:, None])
        audit = getattr(env, "_gait_audit", None)
        if audit is not None:
            gap = (target[:, 2] - toe[:, 2]).clamp_min(0)
            audit.record_toe_assist(gap, self.active, starting, released, clearance, crossing, touchdown)
        if env.cfg.mission_training:
            metrics = mission(env).metrics
            metrics["planned_stair_steps"] += starting
            metrics["planned_tread_touchdowns"] += touchdown

    def apply(self, targets):
        import torch
        from isaaclab.utils.math import quat_apply_inverse, quat_from_euler_xyz

        if self.env.cfg.moving_step:
            contact = foot_contacts(self.env)
            self.moving_swing(targets, self.rear, contact)
            paired = self.env.cfg.paired_step
            if isinstance(paired, torch.Tensor) or paired:
                self.rear.moving_swing(targets, self, contact)
                self.gates[:, 2:] = torch.where(
                    torch.as_tensor(paired, device=self.env.device).reshape(-1, 1, 1),
                    self.rear.gates[:, 2:], self.gates[:, 2:],
                )
            return

        env, robot = self.env, self.robot
        ids = self.ids
        dt = env.step_dt
        root_position = relative_position(env)
        support, force, foot_ids = foot_contacts(env)
        feet = robot.data.body_pos_w.torch[:, foot_ids] - env.scene.env_origins[:, None]
        x, y, z = feet.unbind(dim=2)
        riser = z.new_tensor(env.cfg.mission_risers)[env.scene.terrain.terrain_levels, None]
        edge = (torch.floor(x / TREAD_M) + 1) * TREAD_M
        lead = edge - x
        tread_z, valid = surveyed_height(edge + 0.09, y, riser, env.cfg.lower_landing_m)
        loaded = force[:, :, 2] > 7
        other_support = loaded.sum(dim=1, keepdim=True) - loaded.int()
        blocked = force[:, :, 0] < -6
        slow = robot.data.root_lin_vel_w.torch[:, 0].abs() < 0.12
        walking = (mission(env).phase == 2) & mission(env).entry_confirmed
        near = (edge >= FIRST_RISER_X) & (edge <= LAST_RISER_X + 1e-4) & (lead <= env.cfg.lead)
        # Start preparing with two supports. Require load transfer before lifting.
        eligible = near & valid & (other_support >= 2)
        swing = ~loaded | blocked | slow[:, None] | (lead < 0.09)
        speed_ok = robot.data.root_lin_vel_w.torch[:, :2].norm(dim=1) <= env.cfg.plan_speed
        self.gates = torch.stack((
            near, valid, other_support >= 2, other_support >= 3, swing, speed_ok[:, None].expand_as(near),
            (self.cooldown <= 0)[:, None].expand_as(near), eligible & swing & speed_ok[:, None],
        ), dim=2)
        candidates = eligible & swing & speed_ok[:, None]
        score = lead + 0.035 * (self.leg[:, None] == torch.arange(4, device=env.device))
        chosen = torch.where(candidates, score, float("inf")).argmin(dim=1)
        # Retain a loaded foothold while blending stance authority back to the policy.
        settled = self.touched_down & (self.progress >= 0.56)
        failed_shift = ~self.shifted & (self.elapsed >= 0.46)
        finished = self.active & (settled | failed_shift | (self.elapsed >= 1.16) | ~walking)
        self.cooldown = torch.where(finished, 0.06, (self.cooldown - dt).clamp_min(0))
        self.active &= ~finished
        starting = ~self.active & walking & (self.cooldown <= 0) & candidates.any(dim=1)
        self.leg = torch.where(starting, chosen, self.leg)
        for flag in (self.touched_down, self.cleared_tread, self.shifted, self.crossed):
            flag &= ~starting
        self.elapsed = torch.where(starting, 0, self.elapsed)
        self.progress = torch.where(starting, 0, self.progress)
        self.shift_time = torch.where(starting, 0, self.shift_time)
        toe = feet[ids, self.leg]
        self.start = torch.where(starting[:, None], toe, self.start)
        self.origin = torch.where(starting[:, None], root_position, self.origin)
        # A raised stance foot at initiation must come down to support the shift.
        ground, _ = surveyed_height(x, y, riser, env.cfg.lower_landing_m)
        anchors = feet.clone()
        anchors[:, :, 2] = ground + 0.030
        self.stance_feet = torch.where(starting[:, None, None], anchors, self.stance_feet)
        next_toe = torch.stack((edge[ids, self.leg] + 0.07, toe[:, 1], tread_z[ids, self.leg] + 0.019), dim=1)
        self.goal = torch.where(starting[:, None], next_toe, self.goal)
        self.active |= starting
        stance = self.leg[:, None] != torch.arange(4, device=env.device)
        load = force[:, :, 2].clamp(0, 250)
        other_load = (load * stance * support).sum(dim=1)
        ready = ((support & stance).sum(dim=1) >= 2) & (other_load >= 85.0)
        ready &= (load[ids, self.leg] < 0.20 * load.sum(1)) & (load.sum(1) > 0)
        ready &= robot.data.root_lin_vel_w.torch[:, :2].norm(dim=1) < 0.32
        self.shift_time = torch.where(self.active & ready, self.shift_time + dt, 0)
        release = self.active & ~self.shifted & (self.elapsed >= 0.12) & (self.shift_time >= 0.039)
        self.shifted |= release
        self.start = torch.where(release[:, None], toe, self.start)
        floor = self.goal[:, 2] - 0.019
        edge_x = self.goal[:, 0] - 0.07
        # No lifting, crossing or touchdown credit for an IK target alone.
        airborne = force[ids, self.leg].norm(dim=1) < 5.0
        high = toe[:, 2] >= floor + FOOT_COLLISION_RADIUS_M + 0.005
        lifted = self.active & self.shifted & airborne & high
        clearance = lifted & ~self.cleared_tread & (toe[:, 0] < edge_x)
        self.cleared_tread |= clearance
        crossing = lifted & self.cleared_tread & ~self.crossed & (toe[:, 0] >= edge_x + 0.025)
        self.crossed |= crossing
        points = env.scene["contact_forces"].data.contact_pos_w.torch[:, env._tread_foot_ids[0], 0]
        point = points[ids, self.leg] - env.scene.env_origins
        touchdown = self.active & self.crossed & ~self.touched_down & support[ids, self.leg]
        touchdown &= (point[:, 0] >= edge_x + 0.02) & (point[:, 0] < edge_x + TREAD_M)
        touchdown &= (point[:, 2] - floor).abs() < 0.02
        self.touched_down |= touchdown
        level = (edge_x / TREAD_M).round() + 1
        previous = self.rewarded[ids, self.leg]
        self.events[:] = torch.stack((clearance, crossing, touchdown), dim=1) & (level[:, None] > previous)
        self.rewarded[ids, self.leg] = torch.where(self.events, level[:, None], previous)

        def smooth(value):
            u = value.clamp(0, 1)
            return u.square() * (3 - 2 * u)

        # Hold each waypoint until the measured foot reaches it. A timeout never counts as success.
        at_lift = (self.progress >= 0.159) & ~self.cleared_tread
        at_edge = (self.progress >= 0.319) & ~self.crossed
        self.progress += dt * (self.active & self.shifted & ~at_lift & ~at_edge)
        self.elapsed += dt * self.active
        peak = torch.maximum(self.start[:, 2], self.goal[:, 2] + env.cfg.clearance)
        rising = smooth(self.progress / 0.16)
        advancing = smooth((self.progress - 0.16) / 0.16)
        lowering = smooth((self.progress - 0.32) / 0.12)
        target = torch.lerp(self.start, self.goal, advancing[:, None])
        target[:, 2] = torch.lerp(torch.lerp(self.start[:, 2], peak, rising), self.goal[:, 2], lowering)

        # Move the torso toward the other feet and brake through the stance legs.
        # Keep the stance anchor height relative to the stair, independent of swing gain.
        velocity = robot.data.root_lin_vel_w.torch
        center = (self.stance_feet * stance[:, :, None]).sum(dim=1) / 3
        shift = (0.65 * (center[:, :2] - self.origin[:, :2])).clamp(-0.035, 0.035)
        desired_xy = self.origin[:, :2] + shift * smooth(self.elapsed / 0.14)[:, None]
        desired_xy[:, 0] += 0.045 * advancing
        feedback = (desired_xy - root_position[:, :2] - 0.09 * velocity[:, :2]).clamp(-0.06, 0.06)
        virtual_base = root_position.clone()
        virtual_base[:, :2] += feedback
        virtual_base[:, 2] = self.stance_feet[:, :, 2].mean(1) + 0.36 - 0.035 * velocity[:, 2].clamp(-0.5, 0.5)
        span = self.stance_feet[:, :2].mean(dim=1) - self.stance_feet[:, 2:].mean(dim=1)
        pitch = -torch.atan2(span[:, 2], span[:, 0].clamp_min(0.15)).clamp(-0.36, 0.36)
        yaw = robot.data.heading_w.torch
        stance_quat = quat_from_euler_xyz(torch.zeros_like(yaw), pitch, yaw)
        stance_b = quat_apply_inverse(stance_quat[:, None], self.stance_feet - virtual_base[:, None])
        limits = robot.data.joint_pos_limits.torch[:, self.joint_ids].reshape(env.num_envs, 4, 3, 2)
        stance_angles = stair_foot_ik(stance_b - self.shoulder, self.hip_offset)
        stance_angles = stance_angles.clamp(limits[:, :, :, 0], limits[:, :, :, 1])
        fade = torch.where(self.touched_down, 1 - smooth((self.progress - 0.46) / 0.10), 1)
        strength = self.active.float() * fade * smooth(self.elapsed / 0.08)
        targets.lerp_(stance_angles, (0.85 * stance * strength[:, None])[:, :, None])
        target_b = quat_apply_inverse(robot.data.root_quat_w.torch, target - root_position)
        angles = stair_foot_ik(target_b - self.shoulder[self.leg], self.hip_offset[self.leg])
        leg_limits = limits[ids, self.leg]
        angles = angles.clamp(leg_limits[:, :, 0], leg_limits[:, :, 1])
        original = targets[ids, self.leg]
        targets[ids, self.leg] = torch.lerp(original, angles, (strength * env.cfg.assist)[:, None])
        audit = getattr(env, "_gait_audit", None)
        if audit is not None:
            lift = (target[:, 2] - toe[:, 2]).clamp_min(0)
            audit.record_toe_assist(lift, self.active, starting, release, clearance, crossing, touchdown)
        if env.cfg.mission_training:
            metrics = mission(env).metrics
            metrics["planned_stair_steps"] += starting
            metrics["planned_tread_touchdowns"] += touchdown


def mission_bonus(env):
    return (env.termination_manager.get_term("landing_reached") & ~unexpected_body_contact(env)).float()


def reset_mission_root(env, env_ids):
    import torch
    from isaaclab.utils.math import quat_from_euler_xyz

    if env_ids is None:
        env_ids = torch.arange(env.num_envs, device=env.device)
    elif isinstance(env_ids, slice):
        env_ids = torch.arange(env.num_envs, device=env.device)[env_ids]
    robot = env.scene["robot"]
    state = robot.data.default_root_state.torch[env_ids].clone()
    state[:, :3] += env.scene.env_origins[env_ids]
    start = spawn_x(env.cfg.lower_landing_m)
    state[:, 0] = env.scene.env_origins[env_ids, 0] + start
    n = len(env_ids)
    if env.cfg.close_approach_probability > 0:
        close = torch.rand(n, device=env.device) < env.cfg.close_approach_probability
        state[:, 0] = torch.where(close, env.scene.env_origins[env_ids, 0] - 0.95, state[:, 0])
    if env.cfg.mission_testing:
        yaw, lateral = env.trial_offsets[env_ids].unbind(1)
    elif env.cfg.mission_training:
        yaw = torch.empty(n, device=env.device).uniform_(-0.15, 0.15)
        lateral = torch.empty(n, device=env.device).uniform_(-0.08, 0.08)
    else:
        yaw = lateral = torch.zeros(n, device=env.device)
    state[:, 3:7] = quat_from_euler_xyz(torch.zeros_like(yaw), torch.zeros_like(yaw), yaw)
    state[:, 1] += lateral
    if env.cfg.prep_supervisor:
        fraction = prep_reset_fraction(env, env_ids)
        height = SPAWN_BASE_HEIGHT_M + fraction * (env.cfg.passive_base_height_m - SPAWN_BASE_HEIGHT_M)
        state[:, 2] = env.scene.env_origins[env_ids, 2] + height
    state[:, 7:] = 0
    robot.write_root_state_to_sim(state, env_ids=env_ids)


def reset_mission_joints(env, env_ids):
    import torch

    robot = env.scene["robot"]
    ids = slice(None) if env_ids is None else env_ids
    q = robot.data.default_joint_pos.torch[ids].clone()
    if env.cfg.prep_supervisor:
        fraction = prep_reset_fraction(env, ids)[:, None]
        passive = q.new_tensor([env.cfg.passive_pose_rad[JOINT_NAMES.index(name)] for name in robot.joint_names])
        q += fraction * (passive - q)
    elif env.cfg.mission_training or env.cfg.mission_testing:
        q += torch.empty_like(q).uniform_(-0.02, 0.02)
    bounds = robot.data.joint_pos_limits.torch[ids]
    q = q.clamp(bounds[:, :, 0], bounds[:, :, 1])
    robot.write_joint_position_to_sim_index(position=q, env_ids=env_ids)
    robot.write_joint_velocity_to_sim_index(velocity=torch.zeros_like(q), env_ids=env_ids)


def validate_checkpoint(saved):
    import torch

    required = {"actor_state_dict", "critic_state_dict", "optimizer_state_dict", "iter", "infos"}
    if not required <= saved.keys():
        raise ValueError("Raw RSL-RL checkpoint format changed")
    actor = saved["actor_state_dict"]
    dimensions = (45, 512, 256, 128, 12)
    for i, (inputs, outputs) in enumerate(zip(dimensions, dimensions[1:])):
        if actor[f"mlp.{2 * i}.weight"].shape != (outputs, inputs) or actor[f"mlp.{2 * i}.bias"].shape != (outputs,):
            raise ValueError("Actor architecture does not match GitHub 45/512/256/128/12 actor")
    if any(key.startswith("obs_normalizer.") for key in actor):
        raise ValueError("The GitHub D1 actor must not contain observation-normalizer statistics")
    if actor["distribution.std_param"].shape != (12,):
        raise ValueError("Unexpected action distribution state")
    if not all(torch.isfinite(value).all() for value in actor.values() if isinstance(value, torch.Tensor)):
        raise ValueError("Actor contains non-finite values")


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def terrain_tile(difficulty, cfg):
    import numpy as np

    height = cfg.risers[min(int(difficulty * len(cfg.risers) + 1e-6), len(cfg.risers) - 1)]
    mesh = stair_mesh(height, cfg.lower_landing_m)
    origin = np.array([cfg.lower_landing_m + 0.1, cfg.size[1] / 2, 0.0])
    mesh.apply_translation(origin)
    return [mesh], origin


def relative_position(env):
    return env.scene["robot"].data.root_pos_w.torch - env.scene.env_origins


def landing_reached(env, risers, feet):
    import torch

    robot = env.scene[feet.name]
    position = relative_position(env)
    rise = position.new_tensor(risers)[env.scene.terrain.terrain_levels] * NUM_RISERS
    foot_x = robot.data.body_pos_w.torch[:, feet.body_ids, 0] - env.scene.env_origins[:, 0, None]
    feet_on_landing = torch.all(foot_x >= LAST_RISER_X, dim=1)
    if IS_PREP:
        return sequence_complete(env)
    return (
        (position[:, 0] >= FINISH_X)
        & (position[:, 2] >= rise + 0.18)
        & (position[:, 1].abs() < WIDTH_M / 2 - 0.06)
        & (robot.data.projected_gravity_b.torch[:, 2] < -math.cos(0.23))
        & feet_on_landing
        & sequence_complete(env)
    )


def left_stair(env):
    x, y, z = relative_position(env).unbind(1)
    low_body = (z < 0.09) & (mission(env).phase >= 2)
    return low_body


def build_configs(args, scratch):
    import isaaclab.sim as sim
    import torch
    from isaaclab.envs import mdp
    from isaaclab.envs.mdp.actions.joint_actions import JointPositionAction
    from isaaclab.envs.mdp.commands.velocity_command import UniformVelocityCommand
    from isaaclab.managers import (
        RewardTermCfg,
        SceneEntityCfg,
        TerminationTermCfg,
    )
    from isaaclab.terrains import SubTerrainBaseCfg, TerrainGeneratorCfg
    from isaaclab.utils import configclass
    from isaaclab_physx.physics import PhysxCfg
    from isaaclab_rl.rsl_rl import handle_deprecated_rsl_rl_cfg
    from robot_lab.tasks.manager_based.locomotion.velocity.config.quadruped.agibot_d1.agents.rsl_rl_ppo_cfg import (
        AgibotD1RoughPPORunnerCfg,
    )
    from robot_lab.tasks.manager_based.locomotion.velocity.config.quadruped.agibot_d1.rough_env_cfg import (
        AgibotD1RoughEnvCfg,
    )

    @configclass
    class StairTerrainCfg(SubTerrainBaseCfg):
        risers: tuple[float, ...] = RISERS_M
        lower_landing_m: float = args.lower_landing_m

    class MissionCommand(UniformVelocityCommand):
        def __init__(self, command_cfg, env):
            super().__init__(command_cfg, env)
            self.phase = torch.zeros(self.num_envs, dtype=torch.long, device=self.device)
            self.stop_time = torch.zeros(self.num_envs, device=self.device)
            self.hold_time = self.stop_time
            self.body_supported = torch.zeros(self.num_envs, dtype=torch.bool, device=self.device)
            self.sensor_fault = torch.zeros_like(self.body_supported)
            self.standing_confirmed = torch.zeros_like(self.body_supported)
            self.standing_just_confirmed = torch.zeros_like(self.body_supported)
            self.entry_confirmed = torch.zeros_like(self.body_supported)
            self.just_entered = torch.zeros_like(self.body_supported)
            self.ready_time = torch.zeros_like(self.stop_time)
            self.walk_time = torch.zeros_like(self.stop_time)
            self.walk_start_time = torch.zeros_like(self.stop_time)
            self.stop_start_time = torch.zeros_like(self.stop_time)
            self.risers_passed = torch.zeros_like(self.stop_time)
            self.new_risers_passed = torch.zeros_like(self.stop_time)
            self.traversal_stopped = torch.zeros_like(self.body_supported)
            self.transferred = torch.zeros_like(self.body_supported)
            self.switch_time = torch.zeros_like(self.stop_time)
            self.walk_before = torch.zeros_like(self.stop_time)
            self.share = torch.zeros_like(self.stop_time)
            self.foot_level = torch.zeros((self.num_envs, 4), device=self.device)
            self.new_feet = torch.zeros_like(self.stop_time)
            if not IS_PREP:
                self.metrics["peak_risers_passed_by_base"] = torch.zeros_like(self.stop_time)
                self.metrics["approach_walking_gate_passed"] = torch.zeros_like(self.stop_time)
                self.metrics["planned_stair_steps"] = torch.zeros_like(self.stop_time)
                self.metrics["planned_tread_touchdowns"] = torch.zeros_like(self.stop_time)

        def _update_metrics(self):
            super()._update_metrics()
            if "peak_risers_passed_by_base" in self.metrics:
                x = relative_position(self._env)[:, 0]
                risers = (((x - FIRST_RISER_X) / TREAD_M).floor() + 1).clamp(0, NUM_RISERS)
                peak = self.metrics["peak_risers_passed_by_base"]
                torch.maximum(peak, risers, out=peak)
                self.metrics["approach_walking_gate_passed"].copy_(self.entry_confirmed)

        def _resample_command(self, env_ids):
            super()._resample_command(env_ids)
            self.phase[env_ids] = -3
            self.vel_command_b[env_ids] = 0
            for buffer in (
                self.transferred, self.switch_time, self.walk_before, self.share, self.foot_level, self.new_feet,
                self.stop_time, self.body_supported, self.standing_confirmed, self.standing_just_confirmed,
                self.entry_confirmed, self.just_entered, self.ready_time, self.walk_time, self.walk_start_time,
                self.traversal_stopped,
                self.risers_passed, self.new_risers_passed, self.stop_start_time,
            ):
                buffer[env_ids] = 0

        def _update_command(self):
            env = self._env
            t = env.episode_length_buf.float() * env.step_dt
            pos = relative_position(env)
            robot = env.scene["robot"]
            frame_vel = robot.data.root_lin_vel_w.torch
            omega = robot.data.root_ang_vel_b.torch.norm(dim=1)
            gravity = robot.data.projected_gravity_b.torch[:, 2]
            supported_by_body = nonfoot_contact(env)
            self.phase[:] = torch.where((self.phase == -3) & (t >= 0.5), -2, self.phase)
            self.phase[:] = torch.where((self.phase == -2) & (t >= 3.5), -1, self.phase)
            height = relative_base_height(env)
            ready = (
                (frame_vel.norm(dim=1) <= 0.12) & (omega <= 0.40)
                & (gravity < -math.cos(0.20)) & (height >= 0.27) & ~supported_by_body
            )
            acquiring = (self.phase >= -1) & (self.phase <= 0)
            self.ready_time[:] = torch.where(ready & acquiring, self.ready_time + env.step_dt, 0)
            self.standing_just_confirmed[:] = (self.ready_time >= 1.0) & ~self.standing_confirmed
            self.standing_confirmed |= self.standing_just_confirmed
            self.phase[:] = torch.where(self.standing_just_confirmed, 2, self.phase)
            self.walk_start_time[:] = torch.where(self.standing_just_confirmed, t, self.walk_start_time)
            x = pos[:, 0]
            walking = (
                (self.phase == 2) & (x < -0.20) & (frame_vel[:, 0] >= 0.325) & (frame_vel[:, 0] <= 0.675)
                & (gravity < -math.cos(0.25)) & (height >= 0.25) & ~supported_by_body
            )
            self.walk_before[:] = torch.where(walking & ~self.transferred, self.walk_before + env.step_dt, 0)
            switch = (self.walk_before >= 0.5) & (x >= -1.65) & (x < -1.43) & ~self.transferred
            self.switch_time[:] = torch.where(switch, t, self.switch_time)
            self.transferred |= switch
            duration = env.cfg.transfer_seconds
            fraction = ((t - self.switch_time) / max(duration, 0.001)).clamp(0, 1) if duration else 1.0
            self.share[:] = self.transferred.float() * fraction
            # Only count frames after stair has already applied a full command.
            after = self.transferred & (t >= self.switch_time + duration + env.step_dt - 1e-5)
            self.walk_time[:] = torch.where(walking & after, self.walk_time + env.step_dt, 0)
            self.just_entered[:] = (self.walk_time >= 0.5) & ~self.entry_confirmed
            self.entry_confirmed |= self.just_entered
            if not IS_PREP:
                level = ((x / TREAD_M).floor() + 1).clamp(0, NUM_RISERS)
                upright = (gravity < -math.cos(0.50)) & (height >= 0.16) & ~supported_by_body
                credit = (self.phase == 2) & self.entry_confirmed & upright
                self.new_risers_passed[:] = torch.where(credit, (level - self.risers_passed).clamp_min(0), 0)
                self.risers_passed += self.new_risers_passed
                support, _, _ = foot_contacts(env)
                points = env.scene["contact_forces"].data.contact_pos_w.torch[:, env._tread_foot_ids[0], 0, 0]
                levels = (((points - env.scene.env_origins[:, :1]) / TREAD_M).floor() + 1).clamp(0, NUM_RISERS)
                gain = torch.where(support & credit[:, None], (levels - self.foot_level).clamp(0, 1), 0)
                self.new_feet[:] = gain.sum(1)
                self.foot_level[:] = torch.where(support & credit[:, None], self.foot_level.maximum(levels),
                                                 self.foot_level)
            finish = FINISH_X
            vx = (env.cfg.acceleration * (t - self.walk_start_time)).clamp(0, 0.50)
            if not IS_PREP:
                near = ((x + 0.80) / 0.55).clamp(0, 1) * ((LAST_RISER_X + 0.65 - x) / 0.45).clamp(0, 1)
                vx = vx.minimum(0.50 - near * (0.50 - env.cfg.step_speed))
                vx = vx.minimum((0.70 * (finish - x).clamp_min(0) + 0.24**2).sqrt())
                planner = getattr(env, "_stair_step_plan", None)
                if planner is not None and not env.cfg.moving_step:
                    cap = torch.where(planner.crossed, 0.12, 0.05)
                    vx = torch.where(planner.active & ~planner.touched_down, vx.minimum(cap), vx)
                self.phase[:] = torch.where((x >= finish + 0.025) & (self.phase == 2), 3, self.phase)
            self.vel_command_b.zero_()
            self.vel_command_b[:, 0] = torch.where(self.phase == 2, vx, 0)
            heading = robot.data.heading_w.torch
            correction = (-heading - 1.6 * pos[:, 1]).clamp(-0.20, 0.20)
            self.vel_command_b[:, 2] = torch.where(self.phase == 2, correction, 0)
            self.body_supported |= supported_by_body & self.standing_confirmed

            settled = (
                (frame_vel.norm(dim=1) <= 0.15) & (omega <= 0.55) & (gravity < -math.cos(0.23))
                & (height >= 0.25) & ~supported_by_body
            )
            self.stop_time[:] = torch.where(
                (self.phase == 3) & (pos[:, 0] >= finish) & settled, self.stop_time + env.step_dt, 0
            )
            self.traversal_stopped |= sequence_complete(env)

    class HeldJointPositionAction(JointPositionAction):
        """Held policy targets, delay queue, and passive acquisition/gain ramp."""

        def __init__(self, action_cfg, env):
            super().__init__(action_cfg, env)
            low, high = env.cfg.actuator_delay_ms
            self.queue_length = math.ceil(high / 1000 / env.physics_dt) + 1
            self.queue = torch.zeros((self.queue_length, self.num_envs, self.action_dim), device=self.device)
            self.queue[:] = self._offset
            self.delay = torch.zeros(self.num_envs, dtype=torch.long, device=self.device)
            self.cursor = 0
            self.acquired_target = self._offset.clone()
            self.acquired = torch.zeros(self.num_envs, dtype=torch.bool, device=self.device)
            self.stair_steps = (
                StairStepPlanner(env, self._asset, self._joint_ids) if env.cfg.stair_swing_assist else None
            )
            if self.stair_steps is not None:
                env._stair_step_plan = self.stair_steps

        def reset(self, env_ids=None):
            super().reset(env_ids)
            ids = slice(None) if env_ids is None else env_ids
            measured = self._asset.data.joint_pos.torch[:, self._joint_ids]
            self.acquired_target[ids] = measured[ids]
            self.acquired[ids] = False
            self.queue[:, ids] = measured[ids]
            low, high = self._env.cfg.actuator_delay_ms
            delay_ms = torch.empty_like(self.delay[ids], dtype=torch.float).uniform_(low, high)
            self.delay[ids] = (delay_ms / (1000 * self._env.physics_dt)).ceil().long()
            if self.stair_steps is not None:
                self.stair_steps.reset(ids)

        def process_actions(self, actions):
            super().process_actions(actions)
            if self.stair_steps is not None:
                self.stair_steps.apply(self._processed_actions.view(self.num_envs, 4, 3))

        def apply_actions(self):
            cmd = mission(self._env)
            measured = self._asset.data.joint_pos.torch[:, self._joint_ids]
            target = self._processed_actions.clone()
            if self._env.cfg.prep_supervisor:
                t = self._env.episode_length_buf.float() * self._env.step_dt
                acquire = (cmd.phase == -2) & ~self.acquired
                self.acquired_target[acquire] = measured[acquire]
                self.acquired |= acquire
                target[cmd.phase == -3] = measured[cmd.phase == -3]
                target[cmd.phase == -2] = self.acquired_target[cmd.phase == -2]
                fraction = prep_reset_fraction(self._env, slice(None))
                ramp = ((t - 0.5) / 3.0).clamp(0, 1)
                # Smoothly release the acquired pose into the learned target after the gain ramp.
                blend = ((t - 3.5) / 0.6).clamp(0, 1)[:, None]
                target = torch.where(
                    (fraction >= 1)[:, None],
                    torch.lerp(self.acquired_target, target, blend),
                    target,
                )
                gain = torch.where(fraction >= 1, ramp, 1.0)[:, None].expand_as(target)
                explicit_pd_ramp(self._asset, gain)
            self.queue[self.cursor] = target
            index = (self.cursor - self.delay) % self.queue_length
            delayed = self.queue[index, torch.arange(self.num_envs, device=self.device)]
            self.cursor = (self.cursor + 1) % self.queue_length
            cmd.body_supported |= unexpected_body_contact(self._env)
            audit = getattr(self._env, "_gait_audit", None)
            if audit is not None:
                region = cmd.phase >= 2
                audit.update(region & (cmd.phase >= 0) & audit.active)
            self._asset.set_joint_position_target_index(target=delayed, joint_ids=self._joint_ids)

    @configclass
    class MissionCommandCfg(mdp.UniformVelocityCommandCfg):
        class_type: type = MissionCommand

    cfg = AgibotD1RoughEnvCfg()
    cfg.seed = args.seed
    cfg.sim.device = args.device
    cfg.sim.physics = PhysxCfg(solver_type=1)
    cfg.sim.use_newton_actuators = False
    cfg.sim.dt = 0.005
    cfg.decimation = 4
    cfg.episode_length_s = 16.0 if IS_PREP else 65.0
    cfg.lower_landing_m = args.lower_landing_m
    cfg.mission_training = False
    cfg.mission_testing = False
    cfg.actuator_delay_ms = (0.0, 0.0)
    cfg.cruise_speed_m_s = 0.50
    cfg.prep_supervisor = True
    cfg.passive_pose_rad = list(PASSIVE_POS_RAD)
    cfg.passive_base_height_m = PASSIVE_BASE_HEIGHT_M
    cfg.prep_reset_mix = (1.0, 0.0)
    cfg.mission_finish_x = FINISH_X
    cfg.transfer_seconds = 0.0
    cfg.acceleration = 0.65
    cfg.step_speed = 0.36
    cfg.lead = 0.16
    cfg.clearance = 0.065
    cfg.plan_speed = 0.52
    cfg.assist = 0.92
    cfg.moving_step = False
    cfg.release_n = 12.0
    cfg.paired_step = False
    cfg.rear_depth = 0.070
    cfg.stair_swing_assist = not IS_PREP
    cfg.close_approach_probability = 0.0
    risers = (0.15,) if IS_PREP else LEVELS
    cfg.mission_risers = risers
    cfg.scene.num_envs = args.num_envs
    # Distribute environments across the current stage's terrain rows from the first reset.
    cfg.scene.terrain.max_init_terrain_level = len(risers) - 1
    cfg.scene.terrain.terrain_generator = TerrainGeneratorCfg(
        seed=args.seed,
        size=(STAIR_END_X + args.lower_landing_m + 0.2, WIDTH_M + 0.4),
        num_rows=len(risers),
        num_cols=min(cfg.scene.num_envs, 8),
        curriculum=True,
        cache_dir=str(RUNTIME / "cache/terrains"),
        sub_terrains={"straight_stair": StairTerrainCfg(function=terrain_tile, risers=risers)},
    )
    cfg.scene.terrain.physics_material = sim.RigidBodyMaterialCfg(
        static_friction=0.80, dynamic_friction=0.65, restitution=0.0
    )
    cfg.sim.physics_material = cfg.scene.terrain.physics_material
    cfg.scene.terrain.visual_material = sim.PreviewSurfaceCfg(diffuse_color=(0.48, 0.46, 0.42), roughness=0.85)
    cfg.scene.sky_light.spawn = sim.DomeLightCfg(intensity=1200.0)

    robot = cfg.scene.robot
    robot.init_state.pos = (spawn_x(args.lower_landing_m), 0.0, SPAWN_BASE_HEIGHT_M)
    if cfg.joint_names != JOINT_NAMES:
        raise ValueError("The deployment contract requires FR/FL/RR/RL leg-major joint ordering")
    motor = robot.actuators["legs"]
    source_urdf = SOURCE_URDF
    robot.spawn.asset_path = str(source_urdf)
    tree = ET.parse(source_urdf)
    model = {
        "source_urdf": str(source_urdf),
        "source_sha256": hashlib.sha256(source_urdf.read_bytes()).hexdigest(),
        "upstream_commit": UPSTREAM_COMMIT,
        "total_mass_kg": sum(float(node.attrib["value"]) for node in tree.findall("./link/inertial/mass")),
        "joint_limits_rad": {
            joint.attrib["name"]: tuple(float(joint.find("limit").attrib[key]) for key in ("lower", "upper"))
            for joint in tree.findall("./joint[@type='revolute']")
        },
        "actuator_effort_nm": motor.actuator_effort_limit,
        "actuator_velocity_rad_s": motor.actuator_velocity_limit,
    }
    limits = [joint.find("limit") for joint in tree.findall("./joint[@type='revolute']")]
    if set(model["joint_limits_rad"]) != set(JOINT_NAMES) or len(limits) != len(JOINT_NAMES):
        raise ValueError("Workspace D1 model must provide the twelve configured joints")
    for urdf_name, cfg_name, unit in (
        ("effort", "joint_effort_limit", "nm"), ("velocity", "joint_velocity_limit", "rad_s"),
    ):
        values = {float(limit.attrib[urdf_name]) for limit in limits}
        if len(values) != 1 or not all(math.isfinite(value) and value > 0 for value in values):
            raise ValueError(f"Expected one positive shared D1 joint {urdf_name} limit in the supplied model")
        value = values.pop()
        setattr(motor, cfg_name, value)
        model[f"source_{urdf_name}_limit_{unit}"] = value
    # Isolate converted USD by combined URDF and mesh content.
    digest = hashlib.sha256(source_urdf.read_bytes())
    for path in sorted(source_urdf.parent.parent.glob("meshes/*.STL")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    robot.spawn.usd_dir = str(SHARED_MODEL / f"local-d1-{digest.hexdigest()[:12]}")
    usd = Path(robot.spawn.usd_dir) / "edu/edu.usda"
    if not usd.is_file():
        raise FileNotFoundError(usd)
    model["shared_usd"] = str(usd)
    # Read the matching shared conversion directly. No writes to the workspace model cache.
    from dataclasses import fields

    shared = {f.name: getattr(robot.spawn, f.name) for f in fields(sim.UsdFileCfg)
              if hasattr(robot.spawn, f.name) and f.name not in {"func", "usd_path"}}
    robot.spawn = sim.UsdFileCfg(usd_path=str(usd), **shared)
    if not all(
        math.isfinite(value) and value > 0 for value in (motor.stiffness, motor.damping, motor.saturation_effort)
    ):
        raise ValueError("Missing or invalid D1 actuator gain or saturation effort")
    for joint, (lower, upper) in model["joint_limits_rad"].items():
        defaults = [value for expr, value in robot.init_state.joint_pos.items() if re.fullmatch(expr, joint)]
        if len(defaults) != 1 or not lower < defaults[0] < upper:
            raise ValueError(f"Missing or out-of-range default position for {joint}")
    cfg.actions.joint_pos.preserve_order = True
    cfg.actions.joint_pos.class_type = HeldJointPositionAction
    cfg.scene.contact_forces.track_contact_points = True
    cfg.scene.contact_forces.filter_prim_paths_expr = ["/World/ground/terrain/mesh"]
    cfg.scene.contact_forces.max_contact_data_count_per_prim = 16
    cfg.scene.contact_forces.history_length = 4
    cfg.scene.contact_forces.update_period = cfg.sim.dt

    # Online D1: 45 actor inputs; only the privileged critic uses ray heights.
    cfg.observations.policy.enable_corruption = False
    cfg.commands.base_velocity = MissionCommandCfg(
        asset_name="robot",
        resampling_time_range=(1e9, 1e9),
        debug_vis=False,
        heading_command=False,
        rel_standing_envs=0.0,
        ranges=mdp.UniformVelocityCommandCfg.Ranges(
            lin_vel_x=(0.0, args.speed), lin_vel_y=(0.0, 0.0), ang_vel_z=(-0.20, 0.20)
        ),
    )
    events = cfg.events
    # Keep nominal physics for the interleaved evaluations. Randomize lateral offset and yaw on reset.
    for name in (
        "randomize_rigid_body_material", "randomize_rigid_body_mass_base", "randomize_rigid_body_mass_others",
        "randomize_com_positions", "randomize_apply_external_force_torque", "randomize_actuator_gains",
        "randomize_push_robot",
    ):
        setattr(events, name, None)
    events.randomize_reset_base.func = reset_mission_root
    events.randomize_reset_base.params = {}
    events.randomize_reset_joints.func = reset_mission_joints
    events.randomize_reset_joints.params = {}

    cfg.terminations.terrain_out_of_bounds = None
    cfg.terminations.left_stair = TerminationTermCfg(func=left_stair)
    cfg.terminations.body_support = TerminationTermCfg(func=unexpected_body_contact if IS_PREP else stair_body_contact)
    cfg.terminations.acquisition_timeout = TerminationTermCfg(func=acquisition_timeout)
    cfg.terminations.premature_travel = TerminationTermCfg(func=premature_travel)
    cfg.terminations.fall = TerminationTermCfg(func=mdp.bad_orientation, params={"limit_angle": 0.65})
    cfg.terminations.base_contact = None  # Covered by the phase-aware all-link body-support check.
    cfg.terminations.landing_reached = TerminationTermCfg(
        func=landing_reached,
        params={
            "risers": risers,
            "feet": SceneEntityCfg("robot", body_names=cfg.foot_link_name),
        },
    )
    cfg.curriculum.terrain_levels = None
    cfg.terminations.failed_transfer = TerminationTermCfg(func=failed_transfer)
    cfg.rewards.track_lin_vel_xy_exp.weight = 5.0 if IS_PREP else 2.0
    cfg.rewards.track_lin_vel_xy_exp.params["std"] = 0.20
    cfg.rewards.mission_progress = RewardTermCfg(func=mission_progress, weight=6.0 if IS_PREP else 12.0)
    cfg.rewards.mission_complete = RewardTermCfg(func=mission_bonus, weight=650.0)
    cfg.rewards.walking_alignment = RewardTermCfg(func=walking_alignment_cost, weight=-1.5)
    cfg.rewards.transfer_quality = RewardTermCfg(func=transfer_quality, weight=4.0)
    if not IS_PREP:
        cfg.rewards.stair_failure = RewardTermCfg(func=stair_failure, weight=-250.0)
        cfg.rewards.transfer_tilt = RewardTermCfg(func=transfer_tilt_cost, weight=-10.0)
        cfg.rewards.transfer_confirmed = RewardTermCfg(func=transfer_confirmed, weight=200.0)
        cfg.rewards.feet_height_body = None
        cfg.rewards.lin_vel_z_l2.weight = -0.35
        cfg.rewards.joint_mirror.weight = -0.01
        cfg.rewards.front_tread_progress = RewardTermCfg(
            func=front_tread_progress, weight=2.0, params={"include_entry": True}
        )
        cfg.rewards.front_swing_clearance = RewardTermCfg(
            func=front_swing_clearance, weight=5.0, params={"partial_credit": True, "rear_weight": 1.0}
        )
        cfg.rewards.stair_vertical_progress = RewardTermCfg(func=stair_vertical_progress, weight=5.0)
        cfg.rewards.arrival_hold_progress = RewardTermCfg(func=arrival_hold_progress, weight=6.0)
        cfg.rewards.stair_stall = RewardTermCfg(func=stair_stall_cost, weight=-6.0)
        cfg.rewards.stair_riser_progress = RewardTermCfg(func=stair_riser_progress, weight=120.0)
        cfg.rewards.loaded_foot = RewardTermCfg(func=loaded_foot, weight=70.0)
        cfg.rewards.step_lift = RewardTermCfg(func=step_event, weight=30.0, params={"event": 0})
        cfg.rewards.step_crossing = RewardTermCfg(func=step_event, weight=50.0, params={"event": 1})
        cfg.rewards.step_touchdown = RewardTermCfg(func=step_event, weight=90.0, params={"event": 2})
        cfg.rewards.step_overspeed = RewardTermCfg(func=step_overspeed, weight=-20.0)
        cfg.rewards.stair_low_body = RewardTermCfg(func=stair_low_body_cost, weight=-4.0)
    if args.mode in {"demo", "record"}:
        from isaaclab_visualizers.kit import KitVisualizerCfg

        if args.mode == "record":
            cfg.sim.default_visualizer_cfg = KitVisualizerCfg(
                headless=True,
                eye=(2.45, -5.0, 2.55),
                lookat=(1.90, 0.0, 0.70),
                origin_type="env",
            )
        else:
            focus_x = spawn_x(args.lower_landing_m)
            cfg.sim.default_visualizer_cfg = KitVisualizerCfg(
                eye=(focus_x + 1.1, -2.0, 1.2) if IS_PREP else (LAST_RISER_X / 2, -6.5, 3.6),
                lookat=(focus_x + 0.15, 0.0, 0.25)
                if IS_PREP
                else (LAST_RISER_X / 2, 0.0, NUM_RISERS * RISERS_M[-1] / 2),
                origin_type="env",
            )
    agent = AgibotD1RoughPPORunnerCfg()
    agent.obs_groups = {"actor": ["policy"], "critic": ["critic"]}
    agent.seed = args.seed
    agent.device = args.device
    agent.max_iterations = args.iterations
    agent.experiment_name = f"d1_{WORKFLOW}"
    agent.init_at_random_ep_len = False
    agent.actor.distribution_cfg.std_range = (0.05, 0.18 if IS_PREP else 0.36)
    agent.algorithm.entropy_coef = 0.0005 if IS_PREP else 0.002
    agent.algorithm.schedule = "fixed"
    cfg.validate()
    agent = handle_deprecated_rsl_rl_cfg(agent, version("rsl-rl-lib"))
    return cfg, agent, model


def validate_spawn(env, model):
    import torch

    robot = env.scene["robot"]
    if set(robot.joint_names) != set(model["joint_limits_rad"]):
        raise RuntimeError(f"Unexpected PhysX joints: {robot.joint_names}")
    mass = robot.data.body_mass.torch
    if not env.cfg.mission_training and not torch.allclose(
        mass.sum(dim=1),
        mass.new_full((env.num_envs,), model["total_mass_kg"]),
        atol=0.05,
        rtol=0,
    ):
        raise RuntimeError(f"PhysX mass differs from workspace URDF: {mass[0].sum().item():.4f} kg")
    if not torch.isfinite(mass).all() or (mass <= 0).any():
        raise RuntimeError("PhysX produced invalid body mass")
    motor = robot.actuators["legs"]
    if not torch.allclose(motor.actuator_velocity_limit, mass.new_full(motor.actuator_velocity_limit.shape, 21.0)):
        raise RuntimeError("D1 motor rated speed differs from upstream 21 rad/s")
    for name, limits in (
        ("effort", robot.data.joint_effort_limits.torch), ("velocity", robot.data.joint_vel_limits.torch),
    ):
        unit = "nm" if name == "effort" else "rad_s"
        expected = model[f"source_{name}_limit_{unit}"]
        if not torch.allclose(limits, torch.full_like(limits, expected), atol=0.02, rtol=0):
            raise RuntimeError(f"PhysX {name} limits differ from local model: {limits[0].tolist()}")
    if not torch.isfinite(robot.data.body_inertia.torch).all():
        raise RuntimeError("PhysX produced invalid link inertias")
    if robot.data.joint_stiffness.torch.any() or robot.data.joint_damping.torch.any():
        raise RuntimeError("Explicit D1 motor control requires zero PhysX drive gains")
    print(
        f"PhysX D1: {mass[0].sum().item():.3f} kg, {len(robot.joint_names)} joints, finite inertias",
        flush=True,
    )


class GaitMetrics:
    """Physics-tick foot/contact/motion audit; no files unless trace explicitly enabled."""

    def __init__(self, env, trace=None):
        import torch

        self.env, self.trace = env, trace
        self.active = torch.ones(env.num_envs, dtype=torch.bool, device=env.device)
        self.names = [f"{leg}_FOOT_LINK" for leg in ("FR", "FL", "RR", "RL")]
        self.sensor = env.scene["contact_forces"]
        self.ids = [self.sensor.find_bodies(name)[0][0] for name in self.names]
        self.count = torch.zeros(env.num_envs, device=env.device)
        self.duty = torch.zeros((env.num_envs, 4), device=env.device)
        self.force = torch.zeros_like(self.duty)
        self.no_front = torch.zeros_like(self.count)
        self.no_front_run = torch.zeros_like(self.count)
        self.no_front_max = torch.zeros_like(self.count)
        self.angle_sum = torch.zeros((env.num_envs, 2), device=env.device)
        self.angle_sq = torch.zeros_like(self.angle_sum)
        self.rate_sq = torch.zeros_like(self.angle_sum)
        self.peak_force = torch.zeros_like(self.duty)
        self.slip_sum = torch.zeros_like(self.count)
        self.body_support_ticks = torch.zeros_like(self.count)
        self.body_names = [name for name in self.sensor.body_names if not name.endswith("_FOOT_LINK")]
        self.body_peak = self.count.new_zeros((env.num_envs, len(self.body_names)))
        self.preparation_body_support_ticks = torch.zeros_like(self.count)
        self.peak_action = torch.zeros_like(self.count)
        self.peak_torque = torch.zeros_like(self.count)
        self.peak_requested_torque = torch.zeros_like(self.count)
        self.active_ticks = torch.zeros_like(self.count)
        self.torque_clip_ticks = torch.zeros_like(self.count)
        self.prestand_ticks = torch.zeros_like(self.count)
        self.prestand_torque_clip_ticks = torch.zeros_like(self.count)
        self.peak_joint_speed = torch.zeros_like(self.count)
        self.joint_limit_ticks = torch.zeros_like(self.count)
        self.limit_error = self.count.new_zeros((env.num_envs, 3, 12))
        self.final_rear_foot_clearance = torch.zeros_like(self.count)
        self.pre_riser_front_tread_ticks = torch.zeros_like(self.count)
        self.pre_riser_front_tread_peak_n = torch.zeros_like(self.count)
        self.cruise_ticks = torch.zeros_like(self.count)
        self.cruise_front_support_ticks = torch.zeros_like(self.duty[:, :2])
        self.cruise_supported_force_n = torch.zeros_like(self.duty)
        self.toe_assist_policy_ticks = torch.zeros_like(self.count)
        self.toe_assist_peak_requested_lift_m = torch.zeros_like(self.count)
        self.planned_stair_steps = torch.zeros_like(self.count)
        self.weight_shifts = torch.zeros_like(self.count)
        self.crossings = torch.zeros_like(self.count)
        self.planned_riser_clearances = torch.zeros_like(self.count)
        self.planned_tread_touchdowns = torch.zeros_like(self.count)
        self.first_riser_front_swing_peak_m = torch.zeros_like(self.duty[:, :2])
        self.first_riser_front_swing_ticks = torch.zeros_like(self.duty[:, :2])
        self.first_riser_front_face_ticks = torch.zeros_like(self.duty[:, :2])

    def record_toe_assist(self, lift, active, starting, release, clearance, crossing, touchdown):
        import torch

        peak = lift * (active & self.active)
        self.toe_assist_policy_ticks += active & self.active
        self.toe_assist_peak_requested_lift_m = torch.maximum(self.toe_assist_peak_requested_lift_m, peak)
        self.planned_stair_steps += starting & self.active
        self.weight_shifts += release & self.active
        self.crossings += crossing & self.active
        self.planned_riser_clearances += clearance & self.active
        self.planned_tread_touchdowns += touchdown & self.active

    def update(self, mask):
        import torch

        support, all_force, body_ids = foot_contacts(self.env)
        robot = self.env.scene["robot"]
        force = all_force[:, :, 2].clamp_min(0)
        cmd = mission(self.env)
        cruise = mask & (cmd.phase == 2) & (cmd.vel_command_b[:, 0] >= 0.95 * self.env.cfg.cruise_speed_m_s)
        self.cruise_ticks += cruise
        self.cruise_front_support_ticks += support[:, :2] * cruise[:, None]
        self.cruise_supported_force_n += torch.where(support & cruise[:, None], force, 0)
        if not IS_PREP:
            contacts = self.sensor.data.contact_pos_w.torch[:, self.ids[:2], 0]
            contacts = contacts - self.env.scene.env_origins[:, None]
            points_x = contacts[:, :, 0]
            base_x = relative_position(self.env)[:, 0]
            before_riser = self.active & (base_x < FIRST_RISER_X)
            first_tread_support = (
                support[:, :2] & (points_x >= FIRST_RISER_X) & (points_x < TREAD_M) & before_riser[:, None]
            )
            self.pre_riser_front_tread_ticks += first_tread_support.any(dim=1)
            peak = torch.where(first_tread_support, force[:, :2], 0).amax(dim=1)
            self.pre_riser_front_tread_peak_n = torch.maximum(self.pre_riser_front_tread_peak_n, peak)
            foot_xyz = robot.data.body_pos_w.torch[:, body_ids[:2]] - self.env.scene.env_origins[:, None]
            foot_x = foot_xyz[:, :, 0]
            front_swing = (
                self.active[:, None] & (cmd.phase[:, None] == 2)
                & (foot_x >= FIRST_RISER_X - 0.18) & (foot_x < FIRST_RISER_X)
                & (all_force[:, :2].norm(dim=2) < 5.0)
            )
            self.first_riser_front_swing_ticks += front_swing
            self.first_riser_front_swing_peak_m = torch.maximum(
                self.first_riser_front_swing_peak_m, torch.where(front_swing, foot_xyz[:, :, 2], 0)
            )
            risers = contacts.new_tensor(self.env.cfg.mission_risers)[self.env.scene.terrain.terrain_levels, None]
            face_hit = (
                before_riser[:, None] & ((points_x - FIRST_RISER_X).abs() < 0.02)
                & (contacts[:, :, 2] > 0.015) & (contacts[:, :, 2] < risers - 0.015)
                & (all_force[:, :2, 0] < -5)
            )
            self.first_riser_front_face_ticks += face_hit
        self.count += mask
        self.duty += support * mask[:, None]
        self.force += force * mask[:, None]
        self.peak_force = torch.maximum(self.peak_force, all_force.norm(dim=2) * mask[:, None])
        unsupported = ~support[:, :2].any(dim=1) & mask
        self.no_front += unsupported
        self.no_front_run = torch.where(unsupported, self.no_front_run + 1, 0)
        self.no_front_max = torch.maximum(self.no_front_max, self.no_front_run)
        gravity = robot.data.projected_gravity_b.torch
        angles = torch.stack(
            (torch.atan2(-gravity[:, 1], -gravity[:, 2]), torch.asin(gravity[:, 0].clamp(-1, 1))), dim=1
        )
        rates = robot.data.root_ang_vel_b.torch[:, :2]
        self.angle_sum += angles * mask[:, None]
        self.angle_sq += angles.square() * mask[:, None]
        self.rate_sq += rates.square() * mask[:, None]
        slip = robot.data.body_lin_vel_w.torch[:, body_ids, :2].norm(dim=2)
        self.slip_sum += (slip * support).sum(dim=1) * mask
        self.body_support_ticks += unexpected_body_contact(self.env) * self.active
        self.preparation_body_support_ticks += (nonfoot_contact(self.env) & (mission(self.env).phase < 0)) * self.active
        self.peak_action = torch.maximum(
            self.peak_action, self.env.action_manager.action.abs().amax(dim=1) * self.active
        )
        applied = robot.data.applied_torque.torch
        requested = robot.data.computed_torque.torch
        clipped = ((requested - applied).abs().amax(dim=1) > 0.1) & self.active
        prestand = (mission(self.env).phase < 2) & self.active
        self.active_ticks += self.active
        self.prestand_ticks += prestand
        self.torque_clip_ticks += clipped
        self.prestand_torque_clip_ticks += clipped & prestand
        self.peak_torque = torch.maximum(self.peak_torque, applied.abs().amax(dim=1) * self.active)
        self.peak_requested_torque = torch.maximum(
            self.peak_requested_torque, requested.abs().amax(dim=1) * self.active
        )
        self.peak_joint_speed = torch.maximum(
            self.peak_joint_speed, robot.data.joint_vel.torch.abs().amax(dim=1) * self.active
        )
        limits = robot.data.joint_pos_limits.torch
        q = robot.data.joint_pos.torch
        error = torch.maximum(limits[:, :, 0] - q, q - limits[:, :, 1]).clamp_min(0)
        band = (cmd.phase >= -1).long() + (cmd.phase >= 2).long()
        mask_phase = (band[:, None] == band.new_tensor([0, 1, 2])) & self.active[:, None]
        self.limit_error = torch.maximum(self.limit_error, mask_phase[:, :, None] * error[:, None, :])
        self.joint_limit_ticks += ((q < limits[:, :, 0]) | (q > limits[:, :, 1])).any(dim=1) * self.active
        clearance = (robot.data.body_pos_w.torch[:, body_ids, 0] - self.env.scene.env_origins[:, :1]).amin(
            dim=1
        ) - LAST_RISER_X
        self.final_rear_foot_clearance = torch.where(self.active, clearance, self.final_rear_foot_clearance)
        if self.trace is not None:
            points = self.sensor.data.contact_pos_w.torch[:, self.ids, 0]
            for i in torch.where(self.active)[0].tolist():
                row = {
                    "env": i,
                    "policy_tick": self.env.common_step_counter,
                    "physics_samples": int(self.count[i].item()),
                    "phase": int(mission(self.env).phase[i].item()),
                    "foot_names": self.names,
                    "foot_force_w_n": all_force[i].tolist(),
                    "contact_point_w_m": points[i].nan_to_num().tolist(),
                    "contact_point_valid": torch.isfinite(points[i]).all(dim=1).tolist(),
                    "tread_top_support": support[i].tolist(),
                    "foot_slip_m_s": slip[i].tolist(),
                    "nonfoot_contact": bool(nonfoot_contact(self.env)[i].item()),
                    "roll_pitch_rad": angles[i].tolist(),
                    "angular_rate_b_rad_s": robot.data.root_ang_vel_b.torch[i].tolist(),
                    "joint_names": robot.joint_names,
                    "joint_pos_rad": q[i].tolist(),
                    "joint_vel_rad_s": robot.data.joint_vel.torch[i].tolist(),
                    "torque_nm": robot.data.applied_torque.torch[i].tolist(),
                    "action": self.env.action_manager.action[i].tolist(),
                    "sensor_fault": bool(mission(self.env).sensor_fault[i].item()),
                }
                self.trace.write(json.dumps(row, allow_nan=False) + "\n")

    def episode(self, index):
        n = self.count[index].item()
        active = self.active_ticks[index].item()
        prestand = self.prestand_ticks[index].item()
        effort = {
            "peak_limit_error_rad_passive_rise_motion": self.limit_error[index].tolist(),
            "peak_torque_nm": self.peak_torque[index].item(),
            "peak_requested_torque_nm": self.peak_requested_torque[index].item(),
            "actuator_clipping_fraction": self.torque_clip_ticks[index].item() / active if active else None,
            "prestand_actuator_clipping_fraction": (
                self.prestand_torque_clip_ticks[index].item() / prestand if prestand else None
            ),
            "peak_joint_speed_rad_s": self.peak_joint_speed[index].item(),
            "joint_limit_violation_ticks": int(self.joint_limit_ticks[index].item()),
            "body_support_ticks": int(self.body_support_ticks[index].item()),
            "nonfoot_peak_over_5n_after_standing": {
                name: peak for name, peak in zip(self.body_names, self.body_peak[index].tolist()) if peak > 5
            },
            "preparation_body_support_ticks": int(self.preparation_body_support_ticks[index].item()),
        }
        cruise_ticks = self.cruise_ticks[index].item()
        cruise_forces = self.cruise_supported_force_n[index]
        effort.update(
            gait_cruise_ticks=int(cruise_ticks),
            cruise_front_foot_support_duty=dict(
                zip(self.names[:2], (self.cruise_front_support_ticks[index] / cruise_ticks).tolist())
            ) if cruise_ticks else None,
            cruise_front_vertical_force_share=(cruise_forces[:2].sum() / cruise_forces.sum()).item()
            if cruise_forces.sum().item() > 0 else None,
        )
        if not IS_PREP:
            swing_ticks = self.first_riser_front_swing_ticks[index].tolist()
            swing_peaks = self.first_riser_front_swing_peak_m[index].tolist()
            effort.update(
                first_tread_front_support_before_base_entry_s=self.pre_riser_front_tread_ticks[index].item()
                * self.env.physics_dt,
                first_tread_front_peak_vertical_force_before_base_entry_n=(
                    self.pre_riser_front_tread_peak_n[index].item()
                ),
                toe_assist_active_policy_ticks=int(self.toe_assist_policy_ticks[index].item()),
                toe_assist_peak_requested_lift_m=self.toe_assist_peak_requested_lift_m[index].item(),
                planned_stair_steps=int(self.planned_stair_steps[index].item()),
                weight_shifts=int(self.weight_shifts[index].item()),
                planned_crossings=int(self.crossings[index].item()),
                planned_riser_clearances=int(self.planned_riser_clearances[index].item()),
                planned_tread_touchdowns=int(self.planned_tread_touchdowns[index].item()),
                first_riser_front_foot_origin_peak_swing_height_m={
                    name: peak if ticks else None for name, peak, ticks in zip(self.names[:2], swing_peaks, swing_ticks)
                },
                first_riser_front_face_contact_ticks=dict(
                    zip(self.names[:2], self.first_riser_front_face_ticks[index].int().tolist())
                ),
            )
        if not n:
            return {"flight_samples": 0, **effort}
        force = self.force[index]
        mean = self.angle_sum[index] / n
        std = (self.angle_sq[index] / n - mean.square()).clamp_min(0).sqrt()
        return {
            "flight_samples": int(n),
            "foot_support_duty": dict(zip(self.names, (self.duty[index] / n).tolist())),
            "front_vertical_force_share": (force[:2].sum() / force.sum().clamp_min(1e-6)).item(),
            "neither_front_foot_support_fraction": (self.no_front[index] / n).item(),
            "longest_without_front_support_s": self.no_front_max[index].item() * self.env.physics_dt,
            "roll_pitch_mean_deg": (mean * (180 / math.pi)).tolist(),
            "roll_pitch_std_deg": (std * (180 / math.pi)).tolist(),
            "roll_pitch_rate_rms_rad_s": (self.rate_sq[index] / n).sqrt().tolist(),
            "foot_peak_force_n": dict(zip(self.names, self.peak_force[index].tolist())),
            "supported_foot_slip_sum_mean_m_s": self.slip_sum[index].item() / n,
            **effort,
            "peak_action": self.peak_action[index].item(),
            "final_min_foot_clearance_past_last_riser_m": self.final_rear_foot_clearance[index].item(),
        }

    def clear(self):
        import torch

        for key, value in vars(self).items():
            if isinstance(value, torch.Tensor) and key != "active":
                value.zero_()


def smoke_rollout(vec):
    """Check PhysX/interfaces/reset recovery; learned standing is a subsequent performance test."""
    import torch

    env = vec.unwrapped
    obs, _ = vec.reset()
    steps = math.ceil(5.0 / env.step_dt)
    terminations = {name: 0 for name in env.termination_manager.active_terms}
    confirmed = torch.zeros(env.num_envs, dtype=torch.bool, device=env.device)
    for _ in range(steps):
        # Zero joint-offset probe; smoke does not test a trained policy.
        action = torch.zeros((env.num_envs, 12), device=env.device)
        obs, reward, done, _ = vec.step(action)
        if not torch.isfinite(reward).all() or not all(torch.isfinite(value).all() for value in obs.values()):
            raise RuntimeError("Non-finite observations or rewards in PhysX interface smoke")
        robot = env.scene["robot"]
        if not all(
            torch.isfinite(value).all()
            for value in (
                robot.data.joint_pos.torch,
                robot.data.joint_vel.torch,
                robot.data.applied_torque.torch,
            )
        ):
            raise RuntimeError("Non-finite physical state in PhysX interface smoke")
        for name in terminations:
            terminations[name] += int(env.termination_manager.get_term(name).sum().item())
        confirmed |= mission(env).standing_confirmed
        if robot.data.joint_stiffness.torch.any() or robot.data.joint_damping.torch.any():
            raise RuntimeError("Explicit gain ramp enabled duplicate native PhysX drives")
    end_height = relative_base_height(env).clone()
    obs, _ = vec.reset()
    if not all(torch.isfinite(value).all() for value in obs.values()):
        raise RuntimeError("Non-finite observations after explicit reset")
    return {
        "policy_steps": steps,
        "final_probe_height_m": {
            "min": end_height.min().item(), "mean": end_height.mean().item(), "max": end_height.max().item(),
        },
        "simulated_seconds_per_env": steps * env.step_dt,
        "num_envs": env.num_envs,
        "finite_interfaces_and_physics": True,
        "termination_counts": terminations,
        "standing_confirmed_envs": int(confirmed.sum().item()),
        "stability_qualified": False,
        "scope": "Physics/control interface and reset smoke",
    }


def notify_training(message):
    """Optional local desktop notification; notification failure must not stop learning."""
    if os.environ.get("D1_TRAIN_DESKTOP_NOTIFICATIONS") != "1":
        return
    try:
        result = subprocess.run(
            ["notify-send", "--app-name=D1 CUDA training", "D1 training", message],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if result.returncode:
            print(f"Desktop notification unavailable: {result.stderr.strip()}", flush=True)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"Desktop notification unavailable: {error}", flush=True)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT.parent))
    import relay

    relay.main(sys.modules[__name__])
