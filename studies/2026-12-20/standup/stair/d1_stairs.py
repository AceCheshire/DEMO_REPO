"""Build, train, evaluate, and show the D1 preparation or stair PhysX workflow."""

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
from copy import deepcopy
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from xml.etree import ElementTree as ET

from stair_assets import (
    FINISH_X,
    FIRST_RISER_X,
    LAST_RISER_X,
    LOWER_LANDING_M,
    NUM_RISERS,
    PASSIVE_BASE_HEIGHT_M,
    PASSIVE_POS_RAD,
    PASSIVE_RECORDED_POS_RAD,
    REAR_CLEARANCE_M,
    RISERS_M,
    SECOND_FLIGHT_X,
    STAIR_END_X,
    TREAD_M,
    UPPER_LANDING_M,
    WIDTH_M,
    apply_stair_materials,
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
# (forward command, new PPO updates, first-flight riser heights, belly/intermediate reset probabilities)
INITIAL_STAGES = (
    (0.30, 2000, (0.0, 0.02, 0.04), (0.20, 0.30)),
    (0.40, 2500, (0.04, 0.07, 0.10), (0.35, 0.35)),
    (0.50, 2500, (0.04, 0.07, 0.10, 0.13, 0.15), (0.60, 0.25)),
    (0.50, 3000, (0.15,), (0.45, 0.35)),
)
CONTINUATION_STAGE = len(INITIAL_STAGES)
CONTINUATION_STAGES = (
    (
        (0.35, 2500, (0.15,), (0.75, 0.25)),
        (0.45, 2500, (0.15,), (0.85, 0.15)),
        (0.50, 5000, (0.15,), (1.0, 0.0)),
    )
    if IS_PREP
    else (
        (0.50, 2500, (0.04, 0.08, 0.12, 0.15), INITIAL_STAGES[-1][3]),
        (0.50, 2500, (0.04, 0.07, 0.10, 0.15), INITIAL_STAGES[-1][3]),
        (0.50, 5000, (0.15,), INITIAL_STAGES[-1][3]),
    )
)
STAGES = (*INITIAL_STAGES, *CONTINUATION_STAGES)
ITERATIONS = sum(stage[1] for stage in INITIAL_STAGES)
TARGET_SPEED = STAGES[-1][0]
SEED = 42
BASE_HEIGHT_M = 0.33
SPAWN_BASE_HEIGHT_M = 0.35  # Reduce the drop at reset with upstream nominal joint angles.
JOINT_NAMES = [f"{leg}_{joint}_JOINT" for leg in ("FR", "FL", "RR", "RL") for joint in ("ABAD", "HIP", "KNEE")]
UPSTREAM_COMMIT = "26acb225aad129e222da7a34ba11f39e29b73e39"
TASK_REVISION = f"local_d1_{WORKFLOW}_v9"
PREP_GOAL_X = -1.05
PREP_CONTINUATION_GOALS_X = (-2.11, -1.61, PREP_GOAL_X)
PREP_STAND_POLICY = Path("runs/main-9f-v9/stage-04/policy.pt")
PREP_STOP_MARGIN_M = 0.06
PREP_STOP_ENTRY_COMMAND_M_S = 0.24
PREP_STOP_BLEND_S = 0.20
FOOT_COLLISION_RADIUS_M = 0.036
ACTUATOR_DELAY_MS = (0.0, 0.0)
DELAY_RECORD_PREFIX = "delay_1796561943807711702"
DELAY_RECORD_HASHES = {
    "raw.csv": "c4db77527de80fd64ff5460d437cd1e5795b0961e1ceddcbf09c1367699ab7e7",
    "summary.csv": "c3807afdba51d58d054c47e091aae719305b4e04dbf9b1d03c45d63a3b24e1fa",
}


def delay_provenance(args):
    return {
        "range_ms": list(args.actuator_delay_ms),
        "basis": (
            "github_d1_no_added_target_delay"
            if tuple(args.actuator_delay_ms) == ACTUATOR_DELAY_MS
            else "explicit_operator_range_unverified"
        ),
        "isolated_lowlevel_delay_measured": False,
        "observed_measurement_type": "highlevel_standUp_request_to_observed_joint_motion",
        "host_onset_envelope_ms": [20.457836, 141.837276],
        "reliable_joint_estimates": 10,
        "missing_joint_estimates": ["RR_HIP_JOINT", "RR_KNEE_JOINT"],
        "feedback_source_age_known": False,
        "standing_confirmed": False,
        "source_files": {
            f"agibotD1_exe/actuator_delay/{DELAY_RECORD_PREFIX}_{name}": digest
            for name, digest in DELAY_RECORD_HASHES.items()
        },
        "limitation": "The configured range is a simulation assumption, not a measured actuator bound; "
        "the HighLevel record includes controller, transport and feedback timing and unknown source age.",
    }


def passive_provenance(args):
    if not IS_PREP:
        return None
    return {
        "initial_condition": "powered-on robot with belly resting on the floor",
        "configured_pose_rad": list(args.passive_pose_rad),
        "pose_basis": (
            "recorded_baseline_projected_to_model_limits"
            if tuple(args.passive_pose_rad) == PASSIVE_POS_RAD
            else "explicit_operator_pose_override"
        ),
        "configured_base_height_m": args.passive_base_height_m,
        "height_basis": (
            "operator_selected_raw_csv_minimum"
            if args.passive_base_height_m == PASSIVE_BASE_HEIGHT_M
            else "explicit_operator_height_override"
        ),
        "recorded_baseline_pose_rad": list(PASSIVE_RECORDED_POS_RAD),
        "default_model_projection_rad": [q - raw for q, raw in zip(PASSIVE_POS_RAD, PASSIVE_RECORDED_POS_RAD)],
        "csv_minimum_line": 94,
        "csv_minimum_phase": "stand_up",
        "hardware_zero_calibrated": False,
        "measurement_frame_verified": False,
        "limitation": "Initial simulation pose uses explicit model-limit projections; the minimum is a "
        "reported HighLevel height during stand_up. PhysX support/rise still requires validation.",
    }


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
    return nonfoot_contact(env) & (mission(env).standing_confirmed if IS_PREP else True)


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
    return (sensor.data.net_forces_w.torch[:, ids].norm(dim=2) > 5).any(dim=1)


def relative_base_height(env):
    pos = relative_position(env)
    rise = pos.new_tensor(env.cfg.mission_risers)[env.scene.terrain.terrain_levels]
    floor, _ = surveyed_height(pos[:, 0], pos[:, 1], rise, env.cfg.lower_landing_m)
    return pos[:, 2] - floor


def rise_reward(env):
    """Dense height objective prevents motionless belly support earning the full standing return."""
    robot = env.scene["robot"]
    upright = (-robot.data.projected_gravity_b.torch[:, 2]).clamp(0, 1)
    height = (relative_base_height(env) - PASSIVE_BASE_HEIGHT_M) / (BASE_HEIGHT_M - PASSIVE_BASE_HEIGHT_M)
    return height.clamp(0, 1) * upright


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
    return (cmd.stop_time >= 0.5) & ~cmd.body_supported & cmd.entry_confirmed


def mission_progress(env, min_command=0.15):
    cmd = mission(env)
    velocity = env.scene["robot"].data.root_lin_vel_w.torch[:, 0]
    return velocity.clamp(-0.25, 0.60) * ((cmd.phase == 2) & (cmd.vel_command_b[:, 0] > min_command))


def arrival_hold_progress(env):
    return (mission(env).stop_time / 0.5).clamp(0, 1)


def standing_bonus(env):
    return mission(env).standing_just_confirmed.float()


def prep_walk_tracking_reward(env, command_name, std, track):
    """Reward command tracking once the recovery has produced a measured stand."""
    tracking = track(env, command_name=command_name, std=std)
    return tracking * mission(env).standing_confirmed


def sustained_stance_reward(env):
    """Give dense feedback for holding a raised, feet-supported pose before walking."""
    robot = env.scene["robot"]
    speed = robot.data.root_lin_vel_b.torch.norm(dim=1)
    angular_rate = robot.data.root_ang_vel_b.torch.norm(dim=1)
    height_score = ((relative_base_height(env) - 0.21) / 0.08).clamp(0, 1)
    tilt_score = ((-robot.data.projected_gravity_b.torch[:, 2] - 0.92) / 0.08).clamp(0, 1)
    settled = (-((speed / 0.25).square() + (angular_rate / 0.6).square())).exp()
    cmd = mission(env)
    return height_score * tilt_score * settled * ((cmd.phase >= -1) & (cmd.phase < 2) & ~nonfoot_contact(env))


def prestand_drift_penalty(env):
    travel = (relative_position(env)[:, 0] - spawn_x(env.cfg.lower_landing_m)).abs()
    cmd = mission(env)
    return (travel / 0.30).square().clamp(max=1) * ((cmd.phase >= -1) & (cmd.phase < 2))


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


def stair_riser_progress(env):
    return mission(env).new_risers_passed.float()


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
    """Guide one foot at a time to the next tread while the policy controls the other legs."""

    def __init__(self, env, robot, joint_ids):
        import torch

        self.env, self.robot, self.joint_ids = env, robot, joint_ids
        self.ids = torch.arange(env.num_envs, device=env.device)
        self.leg = torch.zeros_like(self.ids)
        self.active = torch.zeros_like(self.ids, dtype=torch.bool)
        self.touched_down = torch.zeros_like(self.active)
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

    def reset(self, ids):
        self.active[ids] = False
        self.touched_down[ids] = False
        self.cleared_tread[ids] = False
        self.elapsed[ids] = 0
        self.progress[ids] = 0
        self.cooldown[ids] = 0

    def apply(self, targets):
        import torch
        from isaaclab.utils.math import quat_apply_inverse, quat_from_euler_xyz

        env, robot = self.env, self.robot
        ids = self.ids
        dt = env.step_dt
        dwell = 0.20 if env.cfg.stair_balance_hold else 0.0
        swing_progress = self.progress - dwell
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
        walking = mission(env).phase == 2
        support_needed = 3 if env.cfg.stair_tripod_support else 2
        candidates = (
            valid & (edge >= FIRST_RISER_X) & (edge <= LAST_RISER_X + 1e-4)
            & (lead <= 0.13) & (other_support >= support_needed) & (~loaded | blocked | slow[:, None])
        )
        score = lead + 0.035 * (self.leg[:, None] == torch.arange(4, device=env.device))
        chosen = torch.where(candidates, score, float("inf")).argmin(dim=1)
        swing_x = feet[ids, self.leg, 0]
        touchdown = (
            self.active & ~self.touched_down & (swing_progress >= 0.36 - 1e-5)
            & (swing_x >= self.goal[:, 0] - 0.05) & support[ids, self.leg]
        )
        self.touched_down |= touchdown
        step_done = swing_progress >= 0.48
        if env.cfg.stair_balance_hold:
            step_done = (swing_progress >= 0.66) & self.touched_down
        finished = self.active & (step_done | (self.elapsed >= 0.85 + dwell) | ~walking)
        self.cooldown = torch.where(finished, 0.08, (self.cooldown - dt).clamp_min(0))
        self.active &= ~finished
        starting = ~self.active & walking & (self.cooldown <= 0) & candidates.any(dim=1)
        if env.cfg.stair_tripod_support:
            starting &= robot.data.root_lin_vel_w.torch[:, :2].norm(dim=1) <= 0.28
        self.leg = torch.where(starting, chosen, self.leg)
        self.touched_down &= ~starting
        self.cleared_tread &= ~starting
        self.elapsed = torch.where(starting, 0, self.elapsed)
        self.progress = torch.where(starting, 0, self.progress)
        toe = feet[ids, self.leg]
        self.start = torch.where(starting[:, None], toe, self.start)
        self.stance_feet = torch.where(starting[:, None, None], feet, self.stance_feet)
        next_toe = torch.stack((edge[ids, self.leg] + 0.09, toe[:, 1], tread_z[ids, self.leg] + 0.019), dim=1)
        self.goal = torch.where(starting[:, None], next_toe, self.goal)
        self.active |= starting

        peak_margin = 0.07 if env.cfg.stair_balance_hold else 0.05
        peak = torch.maximum(self.start[:, 2], self.goal[:, 2] + peak_margin)
        swing_progress = self.progress - dwell
        rising = (swing_progress / 0.18).clamp(0, 1)
        advancing = ((swing_progress - 0.18) / 0.18).clamp(0, 1)
        lowering = ((swing_progress - 0.36) / 0.12).clamp(0, 1)
        rising = rising.square() * (3 - 2 * rising)
        advancing = advancing.square() * (3 - 2 * advancing)
        lowering = lowering.square() * (3 - 2 * lowering)
        target = torch.lerp(self.start, self.goal, advancing[:, None])
        target[:, 2] = torch.lerp(torch.lerp(self.start[:, 2], peak, rising), self.goal[:, 2], lowering)
        at_lift = (swing_progress >= 0.18 - 1e-5) & (swing_progress < 0.20 - 1e-5)
        at_crossing = (swing_progress >= 0.36 - 1e-5) & (swing_progress < 0.38 - 1e-5)
        clearance_z = self.goal[:, 2] + 0.012
        if env.cfg.stair_balance_hold:
            clearance_z = self.goal[:, 2] - 0.019 + FOOT_COLLISION_RADIUS_M + 0.005
        wait_for_lift = at_lift & (toe[:, 2] < clearance_z)
        clearance = self.active & ~self.cleared_tread & at_lift & ~wait_for_lift
        self.cleared_tread |= clearance
        wait_for_crossing = at_crossing & (toe[:, 0] < self.goal[:, 0] - 0.05)
        self.progress += dt * (self.active & ~wait_for_lift & ~wait_for_crossing)
        self.elapsed += dt * self.active

        root_position = relative_position(env)
        root_quat = robot.data.root_quat_w.torch
        target_b = quat_apply_inverse(root_quat, target - root_position)
        angles = stair_foot_ik(target_b - self.shoulder[self.leg], self.hip_offset[self.leg])
        limits = robot.data.joint_pos_limits.torch[:, self.joint_ids].reshape(env.num_envs, 4, 3, 2)
        blend_out = self.active.float()
        if env.cfg.stair_balance_hold:
            fade = (1 - (swing_progress - 0.56) / 0.10).clamp(0, 1)
            blend_out *= torch.where(self.touched_down, fade, 1)
        if env.cfg.stair_tripod_support:
            stance = self.leg[:, None] != torch.arange(4, device=env.device)
            support_center = (self.stance_feet * stance[:, :, None]).sum(dim=1) / 3
            base_shift = (0.6 * (support_center[:, :2] - root_position[:, :2])).clamp(-0.045, 0.045)
            extension = 0.055 if env.cfg.stair_balance_hold else 0.018
            base_shift = torch.cat((base_shift, torch.full_like(base_shift[:, :1], extension)), dim=1)
            stance_quat = root_quat
            if env.cfg.stair_balance_hold:
                span = self.stance_feet[:, :2].mean(dim=1) - self.stance_feet[:, 2:].mean(dim=1)
                pitch = -torch.atan2(span[:, 2], span[:, 0].clamp_min(0.15)).clamp(-0.36, 0.36)
                yaw = robot.data.heading_w.torch
                stance_quat = quat_from_euler_xyz(torch.zeros_like(yaw), pitch, yaw)
            stance_b = quat_apply_inverse(
                stance_quat[:, None], self.stance_feet - (root_position + base_shift)[:, None]
            )
            stance_angles = stair_foot_ik(stance_b - self.shoulder, self.hip_offset)
            stance_angles = stance_angles.clamp(limits[:, :, :, 0], limits[:, :, :, 1])
            stance_weight = 0.95 if env.cfg.stair_balance_hold else 0.65
            stance_blend = stance_weight * stance * blend_out[:, None] * (self.elapsed / 0.08).clamp(0, 1)[:, None]
            targets.lerp_(stance_angles, stance_blend[:, :, None])
        leg_limits = limits[ids, self.leg]
        angles = angles.clamp(leg_limits[:, :, 0], leg_limits[:, :, 1])
        original = targets[ids, self.leg]
        blend = (self.elapsed / 0.06).clamp(0, 1) * blend_out * 0.9
        targets[ids, self.leg] = torch.lerp(original, angles, blend[:, None])
        audit = getattr(env, "_gait_audit", None)
        if audit is not None:
            lift = (target[:, 2] - toe[:, 2]).clamp_min(0)
            audit.record_toe_assist(lift, self.active, starting, clearance, touchdown)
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
    yaw = (
        torch.empty(n, device=env.device).uniform_(-0.15, 0.15)
        if env.cfg.mission_training or env.cfg.mission_testing
        else torch.zeros(n, device=env.device)
    )
    state[:, 3:7] = quat_from_euler_xyz(torch.zeros_like(yaw), torch.zeros_like(yaw), yaw)
    if env.cfg.mission_training or env.cfg.mission_testing:
        state[:, 1] += torch.empty(n, device=env.device).uniform_(-0.08, 0.08)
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


def deployment_contract(args, model):
    stages = STAGES if args.stage_index >= CONTINUATION_STAGE else INITIAL_STAGES
    return {
        "schema_version": 2,
        "observation_layout": "github_d1_policy45_v1",
        "activation": "ELU",
        "observation_normalization": False,
        "joint_names": JOINT_NAMES,
        "default_joint_pos_rad": [0.0, 0.8, -1.5] * 4,
        "action_scale_rad": [0.125, 0.25, 0.25] * 4,
        "joint_lower_rad": [model["joint_limits_rad"][name][0] for name in JOINT_NAMES],
        "joint_upper_rad": [model["joint_limits_rad"][name][1] for name in JOINT_NAMES],
        "kp_nm_per_rad": [20.0] * 12,
        "kd_nm_s_per_rad": [0.5] * 12,
        "policy_hz": 50.0,
        "simulation_motor_hz": 200.0,
        "action_clip": None,
        "action_term_clip": [-100.0, 100.0],
        "actor_observations": 45,
        "critic_observations": 235,
        "command_min": [0.0, 0.0, -0.20],
        "command_max": [args.speed, 0.0, 0.20],
        "training_stages": stages,
        "ppo_updates_total": sum(stage[1] for stage in stages),
        "height_mode": "critic_only_upstream_raycast",
        "actor_uses_heights": False,
        "deployment_ready": False,
        "qualification": "Unqualified: requires measured lower platform, actuator/sensor calibration, physics smoke, "
        "new 45-input deployment adapter, full-workflow qualification, contact review, "
        "PyTorch/ONNX/C++ parity, RGB/VIO faults, and hardware bench verification.",
        "task_revision": TASK_REVISION,
        "workflow": WORKFLOW,
        "actor_id": "ground_walk" if IS_PREP else "stair_walk",
        "standing_policy": prep_stand_policy_metadata() if IS_PREP and args.stage_index >= CONTINUATION_STAGE else None,
        "ramped_prep_motion": IS_PREP and args.stage_index >= CONTINUATION_STAGE,
        "prep_stance_stop": IS_PREP and args.stage_index >= CONTINUATION_STAGE,
        "stair_motion_envelope": None,
        "stair_entry_slowdown": not IS_PREP and args.stage_index >= CONTINUATION_STAGE,
        "stair_swing_assist": not IS_PREP and args.stage_index >= CONTINUATION_STAGE,
        "stair_swing_controller": (
            "terrain-aware foot placement" if not IS_PREP and args.stage_index >= CONTINUATION_STAGE else None
        ),
        "stair_tripod_support": not IS_PREP and args.stage_index > CONTINUATION_STAGE,
        "stair_balance_hold": not IS_PREP and args.stage_index == len(STAGES) - 1,
        "training_target_step_guard_rad": None,
        "passive_pose_rad": args.passive_pose_rad if IS_PREP else None,
        "passive_base_height_m": args.passive_base_height_m if IS_PREP else None,
        "passive_initialization_provenance": passive_provenance(args),
        "preparation": "learned rise after passive acquisition/gain ramp; hardware execution unqualified",
        "actor_normalizer": "disabled, matching GitHub",
        "completion": "controlled arrival at the configured mission goal",
        "lower_landing_m": args.lower_landing_m,
        "camera_xyz_m": [0.265, 0.0, 0.02],
        "camera_rpy_rad": [-math.pi / 2, 0.0, -math.pi / 2],
        "base_height_m": BASE_HEIGHT_M,
        "standing_spawn_height_m": SPAWN_BASE_HEIGHT_M,
        "actor_initialization": actor_initialization_description(),
        "solver_joint_effort_limit_nm": model["source_effort_limit_nm"],
        "solver_joint_velocity_limit_rad_s": model["source_velocity_limit_rad_s"],
        "curriculum_progress": "fixed training-stage terrain and reset distributions",
        "camera_floor_height_m": 0.35,
        "rear_clearance_m": REAR_CLEARANCE_M,
        "actuator_delay_ms": args.actuator_delay_ms,
        "actuator_delay_provenance": delay_provenance(args),
        "lower_landing_provenance": {
            "operator_estimate_m": [4.0, 5.0],
            "configured_m": args.lower_landing_m,
            "survey_verified": False,
        },
        "motor_response_verified": False,
        "upstream_commit": UPSTREAM_COMMIT,
        "source_model_sha256": model["source_sha256"],
        "legacy_ros93_adapter_compatible": False,
    }


def provenance():
    packages = ("isaacsim", "isaaclab", "isaaclab-rl", "torch", "rsl-rl-lib", "onnx", "onnxruntime")
    versions = {}
    for name in packages:
        try:
            versions[name] = version(name)
        except Exception:
            versions[name] = "not installed"
    sources = {}
    paths = [ROOT / "d1_stairs.py", ROOT / "stair_assets.py"]
    paths += [WORKSPACE / name for name in ("AGENTS.md", "STAIR_ASSUMPTIONS.md", "robot_config_change.md")]
    paths += sorted((WORKSPACE / ".upstream/robot_lab").rglob("*.py"))
    paths += sorted((WORKSPACE / ".upstream/robot_lab").rglob("*.pyi"))
    paths += sorted(
        path for path in (ROBOT_LAB / "robot_lab/assets/data/Robots/agibot/d1").rglob("*") if path.is_file()
    )
    paths += [WORKSPACE / "stair1.jpeg", SOURCE_URDF, *sorted(SOURCE_URDF.parent.parent.glob("meshes/*.STL"))]
    for path in paths:
        if not path.is_file():
            continue
        sources[str(path.relative_to(WORKSPACE))] = hashlib.sha256(path.read_bytes()).hexdigest()
    revisions = {}
    for name in ("IsaacLab", "robot_lab", "agibotD1_exe"):
        path = WORKSPACE.parent.parent / name
        result = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True)
        dirty = subprocess.run(
            ["git", "--no-optional-locks", "-C", str(path), "status", "--porcelain"], capture_output=True, text=True
        )
        revisions[name] = {
            "commit": result.stdout.strip() if result.returncode == 0 else None,
            "dirty": bool(dirty.stdout.strip()) if dirty.returncode == 0 else None,
        }
    return {
        "packages": versions,
        "repositories": revisions,
        "task_source_sha256": sources,
        "python": sys.version,
        "task_revision": TASK_REVISION,
    }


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


def checkpoint_artifact(checkpoint, name):
    prefix = checkpoint.name.removesuffix("policy.pt") if checkpoint.name.endswith("policy.pt") else ""
    return checkpoint.with_name(prefix + name)


def prep_stand_policy_metadata():
    checkpoint = ROOT / PREP_STAND_POLICY
    metadata = completed_checkpoint_metadata(checkpoint)
    if metadata["completed_ppo_updates_total"] != ITERATIONS:
        raise ValueError("Prep recovery requires the original 10,000-update policy")
    return {"checkpoint": str(PREP_STAND_POLICY), "sha256": hashlib.sha256(checkpoint.read_bytes()).hexdigest()}


def load_stand_policy(actor, metadata, device):
    import torch

    provenance = prep_stand_policy_metadata()
    if metadata != provenance:
        raise ValueError("The prep walking checkpoint requires its original stand-up policy")
    saved = torch.load(ROOT / PREP_STAND_POLICY, weights_only=True, map_location=device)
    validate_checkpoint(saved)
    standing_actor = deepcopy(actor)
    standing_actor.load_state_dict(saved["actor_state_dict"])
    return standing_actor.eval().requires_grad_(False)


def prep_policy_with_stand(env, walk_policy, stand_policy):
    import torch

    def act(observations):
        # Recovery and the settled hold use the frozen actor.
        walking = walk_policy(observations)
        standing = stand_policy(observations)
        cmd = mission(env)
        if not env.cfg.prep_stance_stop:
            return torch.where(cmd.standing_confirmed[:, None], walking, standing)
        elapsed = (env.episode_length_buf * env.step_dt - cmd.stop_start_time).clamp_min(0)
        walk_share = torch.where(cmd.phase == 3, (1 - elapsed / PREP_STOP_BLEND_S).clamp(0, 1), cmd.standing_confirmed)
        return torch.lerp(standing, walking, walk_share[:, None].to(walking.dtype))

    return act


def completed_checkpoint_metadata(checkpoint):
    metadata = json.loads(checkpoint_artifact(checkpoint, "train.json").read_text(encoding="utf-8"))
    if metadata.get("task_revision") != TASK_REVISION or metadata.get("status") != "completed":
        raise ValueError("Speed inheritance requires a completed checkpoint from this workflow revision")
    completed = metadata.get("completed_ppo_updates_total", 0)
    if metadata.get("iterations", 0) < 1 or completed < metadata["iterations"]:
        raise ValueError("The checkpoint does not record completed PPO updates")
    stage = metadata.get("stage_index", -1)
    if stage not in range(len(STAGES)) or metadata["speed"] != STAGES[stage][0]:
        raise ValueError("The checkpoint is outside this curriculum")
    if completed != sum(item[1] for item in STAGES[: stage + 1]):
        raise ValueError("The checkpoint does not match the cumulative curriculum budget")
    return metadata


def load_training_checkpoint(runner, checkpoint, device):
    metadata = completed_checkpoint_metadata(checkpoint)
    infos = runner.load(
        str(checkpoint),
        load_cfg={"actor": True, "critic": True, "optimizer": True, "iteration": True},
        map_location=device,
    )
    if (
        not isinstance(infos, dict)
        or infos.get("completed_ppo_updates_total") != metadata["completed_ppo_updates_total"]
        or infos.get("task_revision") != TASK_REVISION
        or infos.get("stage_index") != metadata["stage_index"]
        or infos.get("speed") != metadata["speed"]
        or infos.get("status") != "completed"
    ):
        raise ValueError("Use a completed policy.pt; intermediate model snapshots cannot inherit a full speed stage")
    # RSL saves a zero-based last update; the next stage starts at the completed-update count.
    runner.current_learning_iteration = metadata["completed_ppo_updates_total"]
    runner.alg.learning_rate = runner.alg.optimizer.param_groups[0]["lr"]


def scheduled_stages(checkpoint=None):
    first = completed_checkpoint_metadata(checkpoint)["stage_index"] + 1 if checkpoint else 0
    if first >= len(STAGES):
        raise ValueError("The supplied checkpoint already completed the final curriculum stage")
    stop = len(STAGES) if first >= CONTINUATION_STAGE else CONTINUATION_STAGE
    return range(first, stop)


def verify_snapshot(args, index):
    """Accept only an interrupted stage's own periodic RSL snapshot and immediate parent."""
    import torch

    path = args.resume_snapshot
    if args.checkpoint is None or not path.is_relative_to(ROOT / "runs"):
        raise ValueError("Snapshot recovery requires the previous stage checkpoint and a local run")
    previous = completed_checkpoint_metadata(args.checkpoint)["completed_ppo_updates_total"]
    metadata = json.loads((path.parent / "train.json").read_text(encoding="utf-8"))
    expected = {
        "status": "running", "workflow": WORKFLOW, "task_revision": TASK_REVISION,
        "stage_index": index, "warm_start": str(args.checkpoint), "speed": STAGES[index][0],
        "seed": args.seed, "num_envs": args.num_envs, "device": args.device,
        "lower_landing_m": args.lower_landing_m, "actuator_delay_ms": list(args.actuator_delay_ms),
        "passive_pose_rad": args.passive_pose_rad, "passive_base_height_m": args.passive_base_height_m,
    }
    for key, value in expected.items():
        if metadata.get(key) != value:
            raise ValueError(f"Interrupted stage mismatch for {key}")
    if IS_PREP and index >= CONTINUATION_STAGE and metadata["standing_policy"] != prep_stand_policy_metadata():
        raise ValueError("Recovery actor changed since the snapshot")
    saved = torch.load(path, map_location="cpu", weights_only=True)
    validate_checkpoint(saved)
    count = saved["iter"] + 1
    if path.name != f"model_{count - 1}.pt" or not previous < count < previous + STAGES[index][1]:
        raise ValueError("Snapshot falls outside the interrupted stage")
    states = saved["optimizer_state_dict"]["state"]
    if not states or {state["step"].item() for state in states.values()} != {count * 5 * 4}:
        raise ValueError("Adam step counts disagree with PPO updates (5 epochs, 4 minibatches)")
    return {"snapshot": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "completed_ppo_updates": count, "simulation_state_restored": False}


def log_tail(path):
    with path.open("rb") as log:
        log.seek(max(0, path.stat().st_size - 65536))
        return log.read().decode(errors="replace")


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
        return (position[:, 0] >= env.cfg.mission_finish_x) & sequence_complete(env)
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
    if not IS_PREP:
        return low_body
    return (x < -env.cfg.lower_landing_m + 0.15) | (x > -0.55) | (y.abs() > WIDTH_M / 2 - 0.04) | low_body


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
            self.ready_time = torch.zeros_like(self.stop_time)
            self.walk_time = torch.zeros_like(self.stop_time)
            self.walk_start_time = torch.zeros_like(self.stop_time)
            self.stop_start_time = torch.zeros_like(self.stop_time)
            self.risers_passed = torch.zeros_like(self.stop_time)
            self.new_risers_passed = torch.zeros_like(self.stop_time)
            self.traversal_stopped = torch.zeros_like(self.body_supported)
            if env.cfg.mission_training and not IS_PREP:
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
            self.phase[env_ids] = 0
            if IS_PREP:
                fraction = prep_reset_fraction(self._env, env_ids)
                self.phase[env_ids] = torch.where(fraction >= 1, -3, torch.where(fraction > 0, -1, 0))
            for buffer in (
                self.stop_time, self.body_supported, self.standing_confirmed, self.standing_just_confirmed,
                self.entry_confirmed, self.ready_time, self.walk_time, self.walk_start_time, self.traversal_stopped,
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
            if IS_PREP:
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
            if IS_PREP:
                self.entry_confirmed |= self.standing_confirmed
                self.phase[:] = torch.where(acquiring & self.entry_confirmed, 2, self.phase)
                self.walk_start_time[:] = torch.where(self.standing_just_confirmed, t, self.walk_start_time)
            else:
                self.phase[:] = torch.where((self.phase == 0) & (t >= 0.35), 2, self.phase)
                velocity = frame_vel[:, 0]
                walking = (
                    (self.phase == 2) & (pos[:, 0] < -0.20) & (velocity >= 0.65 * env.cfg.cruise_speed_m_s)
                    & (velocity <= 1.35 * env.cfg.cruise_speed_m_s)
                    & (gravity < -math.cos(0.25)) & (height >= 0.25) & ~supported_by_body
                )
                self.walk_time[:] = torch.where(walking, self.walk_time + env.step_dt, 0)
                self.entry_confirmed |= self.walk_time >= 0.50
                if env.cfg.stair_riser_bonus:
                    level = (((pos[:, 0] - FIRST_RISER_X) / TREAD_M).floor() + 1).clamp(0, NUM_RISERS)
                    upright = (gravity < -math.cos(0.40)) & (height >= 0.20) & ~supported_by_body
                    credit = (self.phase == 2) & self.entry_confirmed & upright
                    self.new_risers_passed[:] = torch.where(credit, (level - self.risers_passed).clamp_min(0), 0)
                    self.risers_passed += self.new_risers_passed

            finish = env.cfg.mission_finish_x
            decel_target = finish + (0.05 if env.cfg.ramped_prep_motion else 0.20)
            if env.cfg.prep_stance_stop:
                decel_target = finish + PREP_STOP_MARGIN_M
            distance = (decel_target - pos[:, 0]).clamp_min(0)
            deceleration = 0.22 if env.cfg.ramped_prep_motion else 0.35
            end_speed = PREP_STOP_ENTRY_COMMAND_M_S if env.cfg.prep_stance_stop else 0.0
            vx = (2 * deceleration * distance + end_speed**2).sqrt().clamp(max=env.cfg.cruise_speed_m_s)
            if env.cfg.ramped_prep_motion:
                vx = vx.minimum((0.65 * (t - self.walk_start_time)).clamp_min(0))
            if env.cfg.stair_entry_slowdown:
                if env.cfg.stair_tripod_support:
                    entry_blend = (1 - (pos[:, 0] - FIRST_RISER_X + 0.24).abs() / 0.60).clamp(0, 1)
                    vx = vx.minimum(env.cfg.cruise_speed_m_s * (1 - 0.54 * entry_blend))
                    step_plan = getattr(env, "_stair_step_plan", None)
                    if step_plan is not None:
                        step_speed = 0.12 if env.cfg.stair_balance_hold else 0.23
                        vx = torch.where(step_plan.active, vx.clamp(max=step_speed), vx)
                else:
                    entry_blend = (1 - (pos[:, 0] - FIRST_RISER_X + 0.03).abs() / 0.62).clamp(0, 1)
                    vx = vx.minimum(env.cfg.cruise_speed_m_s * (1 - 0.40 * entry_blend))
            stop_line = decel_target if env.cfg.prep_stance_stop else finish
            starting_stop = (pos[:, 0] >= stop_line) & (self.phase == 2)
            self.stop_start_time[:] = torch.where(starting_stop, t, self.stop_start_time)
            self.phase[:] = torch.where(starting_stop, 3, self.phase)
            self.vel_command_b.zero_()
            motion_command = (self.phase == 2) if env.cfg.prep_stance_stop else (self.phase >= 2)
            self.vel_command_b[:, 0] = torch.where(motion_command, vx, 0)
            heading = robot.data.heading_w.torch
            correction = (-heading - 1.6 * pos[:, 1]).clamp(-0.20, 0.20)
            self.vel_command_b[:, 2] = torch.where(motion_command, correction, 0)
            self.body_supported |= supported_by_body & (self.standing_confirmed if IS_PREP else True)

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
                x = relative_position(self._env)[:, 0]
                region = x < FIRST_RISER_X if IS_PREP else (x >= FIRST_RISER_X) & (x <= LAST_RISER_X)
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
    cfg.episode_length_s = 60.0 if IS_PREP else 45.0
    cfg.lower_landing_m = args.lower_landing_m
    cfg.mission_training = args.mode == "train-stage"
    cfg.mission_testing = args.mode == "eval"
    cfg.sensor_fault_trial = args.sensor_fault_trial
    cfg.actuator_delay_ms = tuple(args.actuator_delay_ms)
    cfg.cruise_speed_m_s = args.speed
    cfg.prep_supervisor = IS_PREP
    cfg.passive_pose_rad = args.passive_pose_rad
    cfg.passive_base_height_m = args.passive_base_height_m
    is_training = cfg.mission_training
    continuation = is_training and args.stage_index >= CONTINUATION_STAGE
    stage = STAGES[args.stage_index] if is_training else STAGES[-1]
    cfg.prep_reset_mix = stage[3]
    cfg.mission_finish_x = PREP_GOAL_X if IS_PREP else FINISH_X
    cfg.ramped_prep_motion = IS_PREP and continuation
    cfg.prep_stance_stop = IS_PREP and continuation
    cfg.stair_entry_slowdown = not IS_PREP and continuation
    cfg.stair_riser_bonus = not IS_PREP and continuation and args.stage_index > CONTINUATION_STAGE
    cfg.stair_swing_assist = not IS_PREP and (continuation or args.mode == "smoke")
    cfg.stair_tripod_support = not IS_PREP and continuation and args.stage_index > CONTINUATION_STAGE
    cfg.stair_balance_hold = not IS_PREP and continuation and args.stage_index == len(STAGES) - 1
    if IS_PREP and continuation:
        cfg.mission_finish_x = PREP_CONTINUATION_GOALS_X[args.stage_index - CONTINUATION_STAGE]
    if args.mode in {"eval", "demo", "record"}:
        checkpoint_settings = completed_checkpoint_metadata(args.checkpoint)
        cfg.ramped_prep_motion = IS_PREP and checkpoint_settings.get("ramped_prep_motion", False)
        cfg.prep_stance_stop = IS_PREP and checkpoint_settings.get("prep_stance_stop", False)
        cfg.stair_entry_slowdown = not IS_PREP and checkpoint_settings.get("stair_entry_slowdown", False)
        cfg.stair_swing_assist = not IS_PREP and checkpoint_settings.get("stair_swing_assist", False)
        cfg.stair_tripod_support = not IS_PREP and checkpoint_settings.get("stair_tripod_support", False)
        cfg.stair_balance_hold = not IS_PREP and checkpoint_settings.get("stair_balance_hold", False)
    cfg.close_approach_probability = 0.25 if is_training and not IS_PREP and args.stage_index >= 3 else 0.0
    risers = stage[2] if is_training and not IS_PREP else (RISERS_M[-1],)
    cfg.mission_risers = risers
    cfg.scene.num_envs = args.num_envs if args.mode in {"train-stage", "smoke"} else 1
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
    robot.spawn.run_multi_physics_conversion = False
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
    cfg.observations.policy.enable_corruption = is_training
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
    # Training retains upstream domain randomization; smoke and evaluation use nominal physics.
    if not is_training:
        for name in (
            "randomize_rigid_body_material", "randomize_rigid_body_mass_base", "randomize_rigid_body_mass_others",
            "randomize_com_positions", "randomize_apply_external_force_torque", "randomize_actuator_gains",
            "randomize_push_robot",
        ):
            setattr(events, name, None)
    if IS_PREP:
        # Passive acquisition/ramp uses explicit 20/0.5 gains as a task-specific startup protocol.
        events.randomize_actuator_gains = None
    events.randomize_reset_base.func = reset_mission_root
    events.randomize_reset_base.params = {}
    events.randomize_reset_joints.func = reset_mission_joints
    events.randomize_reset_joints.params = {}

    cfg.terminations.terrain_out_of_bounds = None
    cfg.terminations.left_stair = TerminationTermCfg(func=left_stair)
    cfg.terminations.body_support = TerminationTermCfg(func=unexpected_body_contact)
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
    cfg.rewards.track_lin_vel_xy_exp.weight = 4.0
    cfg.rewards.track_lin_vel_xy_exp.params["std"] = 0.30
    cfg.rewards.mission_progress = RewardTermCfg(func=mission_progress, weight=2.0)
    cfg.rewards.mission_complete = RewardTermCfg(func=mission_bonus, weight=600.0)
    if IS_PREP:
        cfg.rewards.rise_height = RewardTermCfg(func=rise_reward, weight=6.0)
        cfg.rewards.confirmed_standing = RewardTermCfg(func=standing_bonus, weight=100.0)
        if not is_training or args.stage_index > 0:
            cfg.rewards.sustained_stance = RewardTermCfg(func=sustained_stance_reward, weight=5.0)
            cfg.rewards.prestand_drift = RewardTermCfg(func=prestand_drift_penalty, weight=-2.0)
        if is_training and args.stage_index >= 3:
            for term in (cfg.rewards.track_lin_vel_xy_exp, cfg.rewards.track_ang_vel_z_exp):
                term.params["track"] = term.func
                term.func = prep_walk_tracking_reward
        if continuation:
            from robot_lab.tasks.manager_based.locomotion.velocity.mdp.rewards import feet_air_time

            cfg.rewards.rise_height.weight = 2.0
            cfg.rewards.sustained_stance = None
            cfg.rewards.track_lin_vel_xy_exp.weight = 6.0
            cfg.rewards.mission_progress.weight = 8.0
            if cfg.ramped_prep_motion:
                cfg.rewards.mission_progress.params["min_command"] = 0.03
                cfg.rewards.arrival_hold_progress = RewardTermCfg(func=arrival_hold_progress, weight=6.0)
            cfg.rewards.feet_air_time = RewardTermCfg(
                func=feet_air_time,
                weight=3.0,
                params={
                    "command_name": "base_velocity",
                    "sensor_cfg": SceneEntityCfg("contact_forces", body_names=cfg.foot_link_name),
                    "threshold": 0.12,
                },
            )
    else:
        cfg.rewards.front_tread_progress = RewardTermCfg(func=front_tread_progress, weight=1.0)
        if not is_training or args.stage_index > 0:
            cfg.rewards.walking_alignment = RewardTermCfg(func=walking_alignment_cost, weight=-1.5)
        if not is_training or args.stage_index >= 2:
            cfg.rewards.front_swing_clearance = RewardTermCfg(func=front_swing_clearance, weight=1.0)
        if continuation:
            cfg.rewards.front_tread_progress.params["include_entry"] = True
            cfg.rewards.front_tread_progress.weight = 2.0
            cfg.rewards.front_swing_clearance.params.update(partial_credit=True, rear_weight=0.5)
            cfg.rewards.front_swing_clearance.weight = 2.0
            cfg.rewards.stair_vertical_progress = RewardTermCfg(func=stair_vertical_progress, weight=5.0)
            cfg.rewards.arrival_hold_progress = RewardTermCfg(func=arrival_hold_progress, weight=6.0)
            if args.stage_index > CONTINUATION_STAGE:
                cfg.rewards.stair_stall = RewardTermCfg(func=stair_stall_cost, weight=-4.0)
                cfg.rewards.stair_riser_progress = RewardTermCfg(func=stair_riser_progress, weight=120.0)
            if args.stage_index == len(STAGES) - 1:
                cfg.rewards.stair_low_body = RewardTermCfg(func=stair_low_body_cost, weight=-4.0)
    # Fit the gait and rise before introducing external pushes. Keep upstream material/mass variation.
    if is_training:
        events.randomize_apply_external_force_torque = None
        events.randomize_push_robot = None
        if args.stage_index == 0:
            for name in ("randomize_com_positions", "randomize_actuator_gains"):
                setattr(events, name, None)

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
    if is_training and args.stage_index >= 2:
        if IS_PREP:
            # Large Gaussian noise made the sustained standing gate hard to encounter in rollouts.
            agent.actor.distribution_cfg.std_range = (0.14, 0.45) if continuation else (0.05, 0.35)
            agent.algorithm.entropy_coef = 0.001
        else:
            upper_std = 0.75 if args.stage_index == 2 else 0.60
            agent.actor.distribution_cfg.std_range = (0.08, upper_std)
            agent.algorithm.entropy_coef = 0.003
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
        self.final_rear_foot_clearance = torch.zeros_like(self.count)
        self.pre_riser_front_tread_ticks = torch.zeros_like(self.count)
        self.pre_riser_front_tread_peak_n = torch.zeros_like(self.count)
        self.cruise_ticks = torch.zeros_like(self.count)
        self.cruise_front_support_ticks = torch.zeros_like(self.duty[:, :2])
        self.cruise_supported_force_n = torch.zeros_like(self.duty)
        self.toe_assist_policy_ticks = torch.zeros_like(self.count)
        self.toe_assist_peak_requested_lift_m = torch.zeros_like(self.count)
        self.planned_stair_steps = torch.zeros_like(self.count)
        self.planned_riser_clearances = torch.zeros_like(self.count)
        self.planned_tread_touchdowns = torch.zeros_like(self.count)
        self.first_riser_front_swing_peak_m = torch.zeros_like(self.duty[:, :2])
        self.first_riser_front_swing_ticks = torch.zeros_like(self.duty[:, :2])
        self.first_riser_front_face_ticks = torch.zeros_like(self.duty[:, :2])

    def record_toe_assist(self, lift, active, starting, clearance, touchdown):
        import torch

        peak = lift * (active & self.active)
        self.toe_assist_policy_ticks += active & self.active
        self.toe_assist_peak_requested_lift_m = torch.maximum(self.toe_assist_peak_requested_lift_m, peak)
        self.planned_stair_steps += starting & self.active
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
        prestand = (mission(self.env).phase < 2) & self.active & IS_PREP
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
            "peak_torque_nm": self.peak_torque[index].item(),
            "peak_requested_torque_nm": self.peak_requested_torque[index].item(),
            "actuator_clipping_fraction": self.torque_clip_ticks[index].item() / active if active else None,
            "prestand_actuator_clipping_fraction": (
                self.prestand_torque_clip_ticks[index].item() / prestand if prestand else None
            ),
            "peak_joint_speed_rad_s": self.peak_joint_speed[index].item(),
            "joint_limit_violation_ticks": int(self.joint_limit_ticks[index].item()),
            "body_support_ticks": int(self.body_support_ticks[index].item()),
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


def evaluate(vec, policy, args):
    import torch

    env = vec.unwrapped
    robot = env.scene["robot"]
    obs, _ = vec.reset()
    results = []
    active = torch.ones(env.num_envs, dtype=torch.bool, device=env.device)
    velocity_sum = torch.zeros((env.num_envs, 2), device=env.device)
    sample_count = torch.zeros_like(velocity_sum, dtype=torch.int32)
    cruise_band_count = torch.zeros_like(sample_count)
    furthest_x = relative_position(env)[:, 0].clone()
    terminal = env.termination_manager
    is_demo = args.mode == "demo"
    gait = GaitMetrics(env, getattr(env, "_physics_trace", None)) if args.gait_metrics else None
    if gait is not None:
        gait.active = active
        env._gait_audit = gait
    stop_start = torch.full((env.num_envs,), float("nan"), device=env.device)
    stop_distance = torch.zeros_like(stop_start)
    goal_entry_speed = torch.full_like(stop_start, float("nan"))
    final_hold = torch.zeros_like(stop_start)
    standing_confirmed = torch.zeros_like(active)
    traversal_stopped = torch.zeros_like(active)
    entry_confirmed = torch.zeros_like(active)
    peak_height = relative_base_height(env).clone()
    peak_base_elevation = relative_position(env)[:, 2].clone()
    longest_ready = torch.zeros_like(stop_start)
    confirmed_height = torch.full_like(stop_start, float("nan"))
    stand_x = torch.full_like(stop_start, float("nan"))
    stand_time = torch.full_like(stop_start, float("nan"))
    post_stand_progress = torch.zeros_like(stop_start)
    stationary_height_sum = torch.zeros_like(stop_start)
    stationary_height_count = torch.zeros_like(stop_start)
    with torch.inference_mode():
        while len(results) < args.episodes:
            start = time.monotonic()
            x_before = relative_position(env)[:, 0]
            # Preserve the ending phase/hold before auto-reset replaces the command state.
            final_hold = torch.maximum(final_hold, mission(env).hold_time)
            standing_confirmed |= mission(env).standing_confirmed
            first_stand = active & standing_confirmed & torch.isnan(confirmed_height)
            confirmed_height = torch.where(first_stand, relative_base_height(env), confirmed_height)
            stand_x = torch.where(first_stand, x_before, stand_x)
            stand_time = torch.where(first_stand, env.episode_length_buf * env.step_dt, stand_time)
            entry_confirmed |= mission(env).entry_confirmed
            traversal_stopped |= mission(env).traversal_stopped
            episode_time_s = (env.episode_length_buf + 1) * env.step_dt
            obs, _, done, _ = vec.step(policy(obs))
            if is_demo and env.common_step_counter == 1:
                print(
                    f"Demo playback started at {args.speed:.2f} m/s with {args.payload_kg:g} kg",
                    flush=True,
                )
            position_after = relative_position(env)
            x_after = position_after[:, 0]
            x_midpoint = (x_before + x_after) / 2
            alive = active & ~done.bool()
            approach = x_midpoint < FIRST_RISER_X
            flight = ~approach & (x_midpoint <= LAST_RISER_X)
            cruising = (mission(env).phase == 2) & (mission(env).vel_command_b[:, 0] >= 0.95 * args.speed)
            sample = torch.stack((approach, flight), dim=1) & (alive & cruising)[:, None]
            height = relative_base_height(env)
            peak_height = torch.where(alive, torch.maximum(peak_height, height), peak_height)
            peak_base_elevation = torch.where(
                alive, torch.maximum(peak_base_elevation, position_after[:, 2]), peak_base_elevation
            )
            post_stand_progress = torch.where(
                alive & standing_confirmed, torch.maximum(post_stand_progress, x_after - stand_x), post_stand_progress
            )
            stationary = alive & standing_confirmed & (robot.data.root_lin_vel_w.torch.norm(dim=1) < 0.05)
            stationary_height_sum += torch.where(stationary, height, 0)
            stationary_height_count += stationary
            longest_ready = torch.maximum(longest_ready, mission(env).ready_time)
            stopping = mission(env).phase >= 3
            first_stop = stopping & torch.isnan(stop_start) & alive
            stop_start[first_stop] = x_after[first_stop]
            crossed_goal = (x_after >= env.cfg.mission_finish_x) & torch.isnan(goal_entry_speed) & alive
            goal_entry_speed[crossed_goal] = robot.data.root_lin_vel_w.torch[crossed_goal].norm(dim=1)
            stop_distance = torch.where(stopping & alive, x_after - stop_start, stop_distance)
            final_hold = torch.maximum(final_hold, mission(env).hold_time)
            sample_count += sample
            vx = robot.data.root_lin_vel_w.torch[:, :1]
            velocity_sum += sample * vx
            cruise_band_count += sample & ((vx - args.speed).abs() <= 0.20 * args.speed)
            furthest_x = torch.where(alive, torch.maximum(furthest_x, x_after), furthest_x)
            done_ids = torch.where(active & done.bool())[0]
            for index in done_ids.tolist():
                causes = [name for name in terminal.active_terms if terminal.get_term(name)[index].item()]
                survived = set(causes) <= {"landing_reached", "time_out"}
                counts = sample_count[index].tolist()
                in_band = cruise_band_count[index].tolist()
                sums = velocity_sum[index].tolist()
                results.append(
                    {
                        "ascent_completed": not IS_PREP and "landing_reached" in causes and survived,
                        "workflow_completed": "landing_reached" in causes and survived,
                        "workflow": WORKFLOW,
                        "termination": causes,
                        "approach_mean_vx_m_s": sums[0] / counts[0] if counts[0] else None,
                        "flight_mean_vx_m_s": sums[1] / counts[1] if counts[1] else None,
                        "approach_cruise_samples": counts[0],
                        "approach_cruise_speed_band_fraction": in_band[0] / counts[0] if counts[0] else None,
                        "flight_cruise_speed_band_fraction": in_band[1] / counts[1] if counts[1] else None,
                        "flight_samples": counts[1],
                        "furthest_x_m": furthest_x[index].item(),
                        "goal_entry_speed_m_s": goal_entry_speed[index].item()
                        if goal_entry_speed[index].isfinite() else None,
                        "remaining_distance_to_goal_m": max(
                            0.0, env.cfg.mission_finish_x - furthest_x[index].item()
                        ),
                        "stop_distance_m": stop_distance[index].item(),
                        "stop_handoff_x_m": stop_start[index].item() if stop_start[index].isfinite() else None,
                        "arrival_hold_s": max(
                            final_hold[index].item(), 0.5 if "landing_reached" in causes and survived else 0.0
                        ),
                        "stable_walking_before_first_riser": bool(entry_confirmed[index].item())
                        if not IS_PREP else None,
                        "initial_standing_confirmed": bool(standing_confirmed[index].item()),
                        "peak_base_height_above_surface_m": peak_height[index].item(),
                        "peak_base_elevation_above_lower_platform_m": peak_base_elevation[index].item(),
                        "risers_passed_by_base_position": min(
                            NUM_RISERS, max(0, math.floor((furthest_x[index].item() - FIRST_RISER_X) / TREAD_M) + 1)
                        ) if not IS_PREP else None,
                        "longest_initial_standing_hold_s": longest_ready[index].item(),
                        "base_height_at_confirmed_stand_m": confirmed_height[index].item()
                        if confirmed_height[index].isfinite() else None,
                        "time_to_confirmed_stand_s": stand_time[index].item()
                        if stand_time[index].isfinite() else None,
                        "forward_progress_after_stand_m": post_stand_progress[index].item()
                        if stand_time[index].isfinite() else None,
                        "mean_stationary_height_after_stand_m": stationary_height_sum[index].item()
                        / stationary_height_count[index].item() if stationary_height_count[index] else None,
                        "traversal_stop_completed": bool(traversal_stopped[index].item()),
                        "episode_duration_s": float(episode_time_s[index].item()),
                        "seed": args.seed,
                        "sensor_fault_trial": args.sensor_fault_trial,
                        "body_supported": (bool(gait.body_support_ticks[index].item()) if gait else None)
                        or bool({"body_support", "base_contact"} & set(causes)),
                    }
                )
                if gait is not None:
                    results[-1]["gait"] = gait.episode(index)
                if env.num_envs == 1:
                    sample_count.zero_()
                    cruise_band_count.zero_()
                    velocity_sum.zero_()
                    furthest_x = x_after.clone()
                    stop_start.fill_(float("nan"))
                    stop_distance.zero_()
                    goal_entry_speed.fill_(float("nan"))
                    final_hold.zero_()
                    standing_confirmed.zero_()
                    traversal_stopped.zero_()
                    entry_confirmed.zero_()
                    peak_height = relative_base_height(env).clone()
                    peak_base_elevation = position_after[:, 2].clone()
                    longest_ready.zero_()
                    confirmed_height.fill_(float("nan"))
                    stand_x.fill_(float("nan"))
                    stand_time.fill_(float("nan"))
                    post_stand_progress.zero_()
                    stationary_height_sum.zero_()
                    stationary_height_count.zero_()
                    if gait is not None:
                        gait.clear()
                else:
                    active[index] = False
                if is_demo:
                    print(
                        f"Demo attempt {len(results)} ended with {', '.join(causes)}",
                        flush=True,
                    )
            if is_demo:
                import omni.kit.app

                if not omni.kit.app.get_app().is_running():
                    break
                time.sleep(max(0.0, env.step_dt - (time.monotonic() - start)))
    measured = [row["flight_mean_vx_m_s"] for row in results if row["flight_mean_vx_m_s"] is not None]
    approach = [row["approach_mean_vx_m_s"] for row in results if row["approach_mean_vx_m_s"] is not None]
    report = {
        "workflow": WORKFLOW,
        "success_definition": (
            "belly-down rise and walk to approach goal" if IS_PREP else "stable walking into first-flight ascent"
        ),
        "command_m_s": args.speed,
        "actuator_delay_ms": list(args.actuator_delay_ms),
        "actuator_delay_provenance": delay_provenance(args),
        "lower_landing_m": args.lower_landing_m,
        "passive_initialization_provenance": passive_provenance(args),
        "payload_kg": args.payload_kg,
        "riser_m": RISERS_M[-1],
        "tread_m": TREAD_M,
        "task_revision": TASK_REVISION,
        "deployment_ready": False,
        "risers_per_flight": NUM_RISERS,
        "flight_count": 2,
        "seed": args.seed,
        "backend": "isaacsim_physx",
        "completed": sum(row["workflow_completed"] for row in results),
        "attempts": len(results),
        "measured_attempts": len(measured),
        "mean_approach_vx_m_s": sum(approach) / len(approach) if approach else None,
        "mean_flight_vx_m_s": sum(measured) / len(measured) if measured else None,
        "episodes": results,
    }
    if gait is not None:
        report["gait_method"] = {
            "sampling_hz": 1 / env.physics_dt,
            "support_threshold_vertical_n": 5.0,
            "actuator_clipping_threshold_nm": 0.1,
            "region": "lower platform after rise" if IS_PREP else "base between first and last riser",
            "limitation": "Simulator contact-location audit; physical gait thresholds and hardware checks remain open.",
        }
    print(json.dumps(report, indent=2), flush=True)
    return report


def record_ascent(vec, policy, args):
    import imageio_ffmpeg
    import torch

    env = vec.unwrapped
    visualizer = next(viz for viz in env.sim.visualizers if viz.cfg.visualizer_type == "kit")
    output = args.output / "ascent.mp4"
    frame_stride = 2
    fps = round(1 / (frame_stride * env.step_dt))

    def capture_frame():
        env.sim.forward()
        return visualizer.render_rgb_array().tobytes()

    with torch.inference_mode():
        obs, _ = vec.reset()
        for _ in range(60):
            warmup_frame = capture_frame()
            if max(warmup_frame) > min(warmup_frame):
                break
        else:
            raise RuntimeError("The Kit camera produced only blank frames")
        print(
            f"Recording at {args.speed:.2f} m/s commanded speed and {fps} fps",
            flush=True,
        )

        for attempt in range(1, args.episodes + 1):
            writer = imageio_ffmpeg.write_frames(
                str(output),
                (visualizer.cfg.window_width, visualizer.cfg.window_height),
                fps=fps,
                codec="libx264",
                quality=8,
                output_params=["-movflags", "+faststart"],
            )
            writer.send(None)
            try:
                last_frame = None
                for step in range(env.max_episode_length):
                    obs, _, done, _ = vec.step(policy(obs))
                    if done.item():
                        break
                    if (step + 1) % frame_stride == 0:
                        frame = capture_frame()
                        if last_frame is None:
                            for _ in range(fps // 2):
                                writer.send(frame)
                        last_frame = frame
                        writer.send(last_frame)
                if last_frame is not None:
                    for _ in range(fps // 2):
                        writer.send(last_frame)
            finally:
                writer.close()
            terminal = env.termination_manager
            causes = {name for name in terminal.active_terms if terminal.get_term(name)[0].item()}
            if "landing_reached" in causes and causes <= {
                "landing_reached",
                "time_out",
            }:
                print(
                    f"Recorded a completed ascent on attempt {attempt} to {output}",
                    flush=True,
                )
                return
            print(
                f"Recording attempt {attempt} ended with {', '.join(sorted(causes))}",
                flush=True,
            )
        if args.keep_incomplete_video and last_frame is not None:
            print(f"Saved the last incomplete ascent to {output}", flush=True)
            return
        raise RuntimeError("No recording attempt completed the ascent")


def use_cached_stage_logger(runner):
    from rsl_rl.utils.logger import Logger
    from torch.utils.tensorboard import SummaryWriter

    class StageLogger(Logger):
        def init_logging_writer(self):
            self.writer = SummaryWriter(log_dir=self.log_dir, flush_secs=10)

        def stop_logging_writer(self):
            self.writer.close()

    runner.logger = StageLogger(
        log_dir=runner.logger.log_dir,
        cfg=runner.cfg,
        env_cfg=runner.env.cfg,
        num_envs=runner.env.num_envs,
        is_distributed=runner.is_distributed,
        gpu_world_size=runner.gpu_world_size,
        gpu_global_rank=runner.gpu_global_rank,
        device=runner.device,
    )


def actor_initialization_description():
    return "upstream RSL-RL MLP/Gaussian initialization; no pose-following initialization or normalizer"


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


def run_task(args):
    import torch
    from isaaclab.app import launch_simulation

    scratch = args.output
    scratch.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(2)
    cfg, agent, model = build_configs(args, scratch)
    if args.mode == "check":
        print(json.dumps({"model": model, "contract": deployment_contract(args, model)}, indent=2))
        return
    launch_args = {
        "physics": "isaacsim_physx",
        "device": args.device,
        "headless": args.mode != "demo",
        "visualizer": ["kit"] if args.mode in {"demo", "record"} else [],
        "enable_cameras": args.mode == "record",
        "kit_args": "--portable-root .runtime/kit",
    }
    with launch_simulation(cfg, launch_args):
        from isaaclab.envs import ManagerBasedRLEnv
        from isaaclab_rl.rsl_rl import RslRlVecEnvWrapper, create_rsl_rl_runner

        env = ManagerBasedRLEnv(cfg=cfg)
        try:
            validate_spawn(env, model)
            if args.physics_trace and args.mode in {"eval", "demo"}:
                args.gait_metrics = True
                env._physics_trace = (scratch / "physics_trace.jsonl").open("w", encoding="utf-8")
            vec = RslRlVecEnvWrapper(env, clip_actions=agent.clip_actions)
            dims = env.observation_manager.group_obs_dim
            if dims["policy"] != (45,) or dims["critic"] != (235,) or env.action_manager.total_action_dim != 12:
                raise RuntimeError("D1 requires exactly 45 actor / 235 critic observations and 12 ordered actions")
            if args.mode in {"smoke", "demo", "record"}:
                from isaaclab.sim.utils.stage import get_current_stage

                appearance = apply_stair_materials(
                    get_current_stage(), "/World/ground/terrain/mesh", WORKSPACE / "stair1.jpeg",
                    env.scene.terrain.terrain_origins[0, :, 1].cpu().numpy(), cfg.mission_risers,
                )
                expected = 2 * 2 * NUM_RISERS * cfg.scene.terrain.terrain_generator.num_cols
                if appearance["textured_riser_triangles"] != expected or appearance["rail_triangles"] == 0:
                    raise RuntimeError(f"Two-flight stair USD appearance does not match geometry: {appearance}")
            if args.mode == "smoke":
                result = smoke_rollout(vec)
                result.update(appearance=appearance, source_model=model)
                write_json(scratch / "smoke.json", result)
                print("PhysX smoke passed: " + json.dumps(result), flush=True)
                return
            log_dir = str(scratch) if args.mode == "train-stage" else None
            runner = create_rsl_rl_runner(vec, agent, log_dir=log_dir)
            if args.mode == "train-stage":
                use_cached_stage_logger(runner)
                from isaaclab.utils.io import dump_yaml

                dump_yaml(str(scratch / "task.yaml"), cfg)
                dump_yaml(str(scratch / "agent.yaml"), agent)
                write_json(scratch / "deployment_contract.json", deployment_contract(args, model))
                if args.resume_snapshot:
                    runner.load(
                        str(args.resume_snapshot),
                        load_cfg={"actor": True, "critic": True, "optimizer": True, "iteration": True},
                        map_location=agent.device,
                    )
                    runner.current_learning_iteration += 1
                    if runner.current_learning_iteration != args.recovery["completed_ppo_updates"]:
                        raise RuntimeError("Snapshot iteration changed during recovery")
                    runner.alg.learning_rate = runner.alg.optimizer.param_groups[0]["lr"]
                elif args.checkpoint is not None:
                    load_training_checkpoint(runner, args.checkpoint, agent.device)
                standing_policy = None
                if IS_PREP and args.stage_index >= CONTINUATION_STAGE:
                    standing_policy = prep_stand_policy_metadata()
                    stand_actor = load_stand_policy(runner.alg.actor, standing_policy, agent.device)
                    runner.alg.act = prep_policy_with_stand(env, runner.alg.act, stand_actor)
                exploration_range = agent.actor.distribution_cfg.std_range
                if args.stage_index >= 2 and not args.resume_snapshot:
                    # Keep the inherited actor and Adam state, projecting only exploration into the new range.
                    with torch.no_grad():
                        runner.alg.actor.distribution.std_param.clamp_(*exploration_range)
                updates_before = runner.current_learning_iteration
                metadata = {
                    "iterations": args.iterations,
                    "speed": args.speed,
                    "stage_index": args.stage_index,
                    "training_stages": STAGES if args.stage_index >= CONTINUATION_STAGE else INITIAL_STAGES,
                    "ppo_updates_before_stage": updates_before,
                    "completed_ppo_updates_total": updates_before,
                    "learning_rate_at_stage_start": runner.alg.learning_rate,
                    "exploration_std_range": exploration_range,
                    "standing_policy": standing_policy,
                    "training_goal_x_m": cfg.mission_finish_x,
                    "ramped_prep_motion": cfg.ramped_prep_motion,
                    "prep_stance_stop": cfg.prep_stance_stop,
                    "stair_entry_slowdown": cfg.stair_entry_slowdown,
                    "stair_swing_assist": cfg.stair_swing_assist,
                    "stair_swing_controller": "terrain-aware foot placement" if cfg.stair_swing_assist else None,
                    "stair_tripod_support": cfg.stair_tripod_support,
                    "stair_balance_hold": cfg.stair_balance_hold,
                    "entropy_coef": agent.algorithm.entropy_coef,
                    "inherited_state": ["actor", "critic", "action_std", "optimizer", "iteration"]
                    if args.checkpoint is not None
                    else [],
                    "payload_kg": args.payload_kg,
                    "riser_m": RISERS_M[-1],
                    "tread_m": TREAD_M,
                    "num_risers": NUM_RISERS,
                    "seed": args.seed,
                    "backend": "isaacsim_physx",
                    "task_revision": TASK_REVISION,
                    "workflow": WORKFLOW,
                    "actor_id": "ground_walk" if IS_PREP else "stair_walk",
                    "preparation_mode": "learned rise after passive/gain ramp" if IS_PREP else "level walking run-in",
                    "stand_up_qualified": False,
                    "actor_normalizer": "disabled, matching GitHub",
                    "actor_initialization": actor_initialization_description(),
                    "standing_spawn_height_m": SPAWN_BASE_HEIGHT_M,
                    "base_height_m": BASE_HEIGHT_M,
                    "solver_joint_effort_limit_nm": cfg.scene.robot.actuators["legs"].joint_effort_limit,
                    "training_riser_heights_m": cfg.mission_risers,
                    "flight_drift_bounds_m_rad": None,
                    "close_approach_probability": cfg.close_approach_probability,
                    "prep_belly_intermediate_probabilities": cfg.prep_reset_mix
                    if IS_PREP
                    else None,
                    "passive_pose_rad": args.passive_pose_rad,
                    "passive_base_height_m": args.passive_base_height_m,
                    "passive_initialization_provenance": passive_provenance(args),
                    "critic_height_offset_m": cfg.observations.critic.height_scan.params.get("offset", 0.5),
                    "lower_landing_m": args.lower_landing_m,
                    "width_m": WIDTH_M,
                    "first_landing_m": UPPER_LANDING_M,
                    "flight_count": 2,
                    "rear_clearance_m": REAR_CLEARANCE_M,
                    "actuator_delay_ms": args.actuator_delay_ms,
                    "actuator_delay_provenance": delay_provenance(args),
                    "lower_landing_survey_verified": False,
                    "training_seed": args.seed,
                    "evaluation_seeds": args.eval_seeds,
                    "provenance": provenance(),
                    "model_sha256": {
                        str(p.relative_to(WORKSPACE)): hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in [Path(model["source_urdf"]), *sorted(Path(cfg.scene.robot.spawn.usd_dir).rglob("*"))]
                        if p.is_file() and p.suffix in {".urdf", ".usd", ".usda", ".usdc", ".stl", ".obj"}
                    },
                    "actor_observations": 45,
                    "critic_observations": env.observation_manager.group_obs_dim["critic"][0],
                    "legacy_ros93_adapter_compatible": False,
                }
                if args.profile == "mission":
                    metadata.update(
                        profile=args.profile,
                        device=args.device,
                        num_envs=args.num_envs,
                        rollout_steps=agent.num_steps_per_env,
                        learning_epochs=agent.algorithm.num_learning_epochs,
                        initial_max_level=cfg.scene.terrain.max_init_terrain_level,
                        warm_start=str(args.checkpoint) if args.checkpoint is not None else None,
                    )
                metadata["model_directory"] = cfg.scene.robot.spawn.usd_dir
                if args.resume_snapshot:
                    metadata["recovery"] = args.recovery
                metadata.update(status="running", requested_iterations=args.iterations, iterations=0)
                write_json(scratch / "train.json", metadata)
                print("Starting PPO; learned stability is not a startup prerequisite.", flush=True)
                runner.learn(num_learning_iterations=args.iterations, init_at_random_ep_len=False)
                metadata.update(
                    status="completed",
                    iterations=args.iterations,
                    completed_ppo_updates_total=updates_before + args.iterations,
                )
                runner.save(str(scratch / "policy.pt"), infos=metadata)
                write_json(scratch / "train.json", metadata)
                saved = torch.load(scratch / "policy.pt", map_location="cpu", weights_only=True)
                validate_checkpoint(saved)
            else:
                runner.load(
                    str(args.checkpoint),
                    load_cfg={"actor": True},
                    map_location=agent.device,
                )
                policy = runner.get_inference_policy(device=agent.device)
                if IS_PREP:
                    standing_policy = completed_checkpoint_metadata(args.checkpoint).get("standing_policy")
                    if standing_policy is not None:
                        stand_actor = load_stand_policy(runner.alg.actor, standing_policy, agent.device)
                        policy = prep_policy_with_stand(env, policy, stand_actor)
                if args.mode == "record":
                    record_ascent(vec, policy, args)
                else:
                    report = evaluate(vec, policy, args)
                    if args.mode == "eval":
                        write_json(scratch / "evaluation.json", report)
        finally:
            trace = getattr(env, "_physics_trace", None)
            if trace is not None:
                trace.close()
            env.close()


def training_status(state, command, log_path, progress, pid=None):
    """Persist the current background job without polling its training progress."""
    write_json(
        RUNTIME / "training-status.json",
        {
            "workflow": WORKFLOW,
            "state": state,
            "reported_utc": datetime.now(UTC).isoformat(),
            "mode": command[3],
            "speed_command_m_s": float(command[command.index("--speed") + 1])
            if "--speed" in command else STAGES[int(command[command.index("--stage-index") + 1])][0],
            "log": str(log_path),
            "progress": progress,
            "pid": pid,
        },
    )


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


def monitor_job(command, log_path, next_report_at):
    """Write subprocess output and report progress every ten minutes."""
    print(f"Starting {command[3]}: {log_path}", flush=True)
    with log_path.open("w", encoding="utf-8") as log:
        with subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT) as child:
            training_status("running", command, log_path, "Starting job", child.pid)
            try:
                while True:
                    try:
                        status = child.wait(timeout=max(0, next_report_at - time.monotonic()))
                        break
                    except subprocess.TimeoutExpired:
                        tail = log_tail(log_path)
                        iterations = re.findall(r"Learning iteration[^\r\n]*", tail, re.IGNORECASE)
                        progress = iterations[-1] if iterations else (tail.splitlines() or ["waiting for startup"])[-1]
                        progress = re.sub(r"\x1b\[[0-9;]*m", "", progress).strip()
                        print(f"{log_path}: {progress.strip()}", flush=True)
                        training_status("running", command, log_path, progress, child.pid)
                        notify_training(f"{WORKFLOW} / {log_path.parent.name}: {progress[:240]}")
                        next_report_at += 600
            except KeyboardInterrupt:
                child.terminate()
                training_status("interrupted", command, log_path, "Interrupted by operator", child.pid)
                notify_training(f"{WORKFLOW}: interrupted by operator")
                raise
    if status != 0:
        training_status("failed", command, log_path, f"Job exited with status {status}")
        notify_training(f"{WORKFLOW}: job failed ({status}). See {log_path}")
        raise RuntimeError(f"Process exited with status {status}. See {log_path}")
    training_status("stage_completed", command, log_path, "Job completed")
    return next_report_at


def train_suite(args):
    """Smoke, train the requested curriculum segment, then evaluate the newest actor."""
    indices = scheduled_stages(args.checkpoint)
    target_updates = sum(stage[1] for stage in STAGES[:indices.stop])
    total_updates = (
        completed_checkpoint_metadata(args.checkpoint)["completed_ppo_updates_total"] if args.checkpoint else 0
    )
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
    root = args.output or ROOT / "runs" / f"{WORKFLOW}-{stamp}"
    root.mkdir(parents=True, exist_ok=False)
    worker = [sys.executable, "-B", str(Path(__file__).resolve())]
    common = [
        "--device", args.device, "--num-envs", str(args.num_envs), "--lower-landing-m", str(args.lower_landing_m),
        "--actuator-delay-ms", *(str(x) for x in args.actuator_delay_ms),
    ]
    if IS_PREP:
        common.extend(["--passive-pose-rad", *(str(q) for q in args.passive_pose_rad)])
        common.extend(["--passive-base-height-m", str(args.passive_base_height_m)])
    stages = [
        {"stage_index": index, "speed_m_s": STAGES[index][0], "updates": STAGES[index][1], "status": "pending"}
        for index in indices
    ]
    if args.resume_snapshot:
        recovered = args.recovery["completed_ppo_updates"]
        stages[0]["updates"] -= recovered - total_updates
        stages[0]["recovery"] = args.recovery
        total_updates = recovered
    manifest = {
        "task_revision": TASK_REVISION,
        "workflow": WORKFLOW,
        "status": "running",
        "target_speed_m_s": TARGET_SPEED,
        "required_ppo_updates": target_updates,
        "completed_ppo_updates_total": total_updates,
        "initial_checkpoint": str(args.checkpoint) if args.checkpoint else None,
        "evaluation_attempts": len(args.eval_seeds),
        "stages": stages,
        "deployment_ready": False,
    }
    write_json(root / "schedule.json", manifest)
    next_report_at = time.monotonic() + 600
    try:
        next_report_at = monitor_job(
            [*worker, "smoke", *common, "--speed", str(TARGET_SPEED), "--seed", str(args.seed),
             "--output", str(root / "smoke")],
            root / "smoke.log", next_report_at,
        )
        checkpoint = args.checkpoint
        for stage in stages:
            index = stage["stage_index"]
            output = root / f"stage-{index + 1:02d}"
            output.mkdir(exist_ok=False)
            stage.update(
                status="running", output=str(output), parent_checkpoint=str(checkpoint) if checkpoint else None
            )
            write_json(root / "schedule.json", manifest)
            warm_start = ["--checkpoint", str(checkpoint)] if checkpoint else []
            if "recovery" in stage:
                warm_start.extend(["--resume-snapshot", str(args.resume_snapshot)])
            next_report_at = monitor_job(
                [*worker, "train-stage", *common, "--stage-index", str(index), "--seed", str(args.seed),
                 "--output", str(output), *warm_start],
                output / "train.log", next_report_at,
            )
            checkpoint = output / "policy.pt"
            completed = completed_checkpoint_metadata(checkpoint)
            total_updates += stage["updates"]
            if completed["stage_index"] != index or completed["completed_ppo_updates_total"] != total_updates:
                raise RuntimeError(f"Checkpoint has the wrong cumulative PPO update count: {checkpoint}")
            stage.update(status="completed", checkpoint=str(checkpoint), completed_ppo_updates_total=total_updates)
            manifest["completed_ppo_updates_total"] = total_updates
            write_json(root / "schedule.json", manifest)

        if total_updates != target_updates:
            raise RuntimeError(f"Expected {target_updates} completed PPO updates, got {total_updates}")
        manifest.update(status="evaluating", final_checkpoint=str(checkpoint))
        write_json(root / "schedule.json", manifest)
        evaluations = []
        digest = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
        for seed in args.eval_seeds:
            target = root / f"eval-seed-{seed}"
            next_report_at = monitor_job(
                [*worker, "eval", *common, "--seed", str(seed), "--speed", str(TARGET_SPEED),
                 "--checkpoint", str(checkpoint), "--episodes", "1", "--gait-metrics",
                 "--output", str(target)],
                root / f"eval-seed-{seed}.log", next_report_at,
            )
            report_path = target / "evaluation.json"
            report = json.loads(report_path.read_text(encoding="utf-8"))
            if report["attempts"] != 1 or report["seed"] != seed or report["command_m_s"] != TARGET_SPEED:
                raise RuntimeError(f"Expected one full-size held-out attempt in {report_path}")
            evaluations.append({"report": str(report_path), **report["episodes"][0]})
        if hashlib.sha256(checkpoint.read_bytes()).hexdigest() != digest:
            raise RuntimeError("Evaluation changed the final checkpoint")
        successful = [attempt for attempt in evaluations if attempt["workflow_completed"]]
        result = {
            "task_revision": TASK_REVISION, "checkpoint": str(checkpoint), "checkpoint_sha256": digest,
            "workflow": WORKFLOW, "command_m_s": TARGET_SPEED, "attempts": len(evaluations),
            "successes": len(successful), "completed_ppo_updates": total_updates, "episodes": evaluations,
        }
        for key in ("approach_mean_vx_m_s", "flight_mean_vx_m_s"):
            for label, rows in (("all", evaluations), ("successful", successful)):
                speeds = [row[key] for row in rows if row[key] is not None]
                result[f"{label}_{key}"] = sum(speeds) / len(speeds) if speeds else None
        write_json(root / "evaluation.json", result)
        manifest.update(status="completed", final_report=str(root / "evaluation.json"))
    except BaseException:
        manifest["status"] = "interrupted_or_failed"
        write_json(root / "schedule.json", manifest)
        raise
    write_json(root / "schedule.json", manifest)
    message = f"{WORKFLOW}: {total_updates:,} PPO updates. Final evaluation: {len(successful)}/{len(evaluations)}."
    notify_training(message)
    print(f"{message} Results: {root}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode",
        choices=(
            "check",
            "smoke",
            "train",
            "train-stage",
            "eval",
            "demo",
            "record",
        ),
    )
    parser.add_argument("--profile", choices=("mission",), default="mission")
    parser.add_argument("--payload-kg", type=float, default=0.0)
    parser.add_argument(
        "--speed",
        type=float,
        help="Evaluation, demo, or smoke cruise command in m/s. The training curriculum sets its own commands.",
    )
    parser.add_argument("--num-envs", type=int)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument(
        "--resume-snapshot", type=Path, help="Resume an interrupted stage with --checkpoint as parent."
    )
    parser.add_argument("--episodes", type=int, default=10)
    parser.add_argument(
        "--seed", type=int, help="Training seed defaults to 42; evaluation defaults to held-out seed 43."
    )
    parser.add_argument("--stage-index", type=int, choices=range(len(STAGES)), default=0, help=argparse.SUPPRESS)
    parser.add_argument(
        "--physics-trace", action="store_true", help="Save full physics-rate evaluation telemetry on explicit runs."
    )
    parser.add_argument("--eval-seeds", type=int, nargs="+", default=list(range(43, 53)))
    parser.add_argument(
        "--lower-landing-m",
        type=float,
        default=LOWER_LANDING_M,
        help="Lower platform length; default 4.0 m from the operator's approximate 4–5 m estimate.",
    )
    parser.add_argument(
        "--passive-pose-rad",
        type=float,
        nargs=12,
        metavar="Q",
        default=list(PASSIVE_POS_RAD),
        help="Belly-down FR/FL/RR/RL ABAD/HIP/KNEE pose; default is the recorded baseline projected onto model limits.",
    )
    parser.add_argument(
        "--passive-base-height-m",
        type=float,
        default=PASSIVE_BASE_HEIGHT_M,
        help="Belly-down base height; default 0.052969455719 m, the operator-selected raw CSV minimum.",
    )
    parser.add_argument(
        "--actuator-delay-ms",
        type=float,
        nargs=2,
        metavar=("MIN", "MAX"),
        default=list(ACTUATOR_DELAY_MS),
        help="Target delay range, milliseconds; default 0–0 matches GitHub D1 with no added target delay.",
    )
    parser.add_argument(
        "--sensor-fault-trial",
        choices=("none",),
        default="none",
    )
    parser.add_argument(
        "--gait-metrics",
        action="store_true",
        help="Measure foot support and body motion during evaluation.",
    )
    parser.add_argument(
        "--keep-incomplete-video",
        action="store_true",
        help="Keep the last clip if no recorded attempt finishes.",
    )
    args = parser.parse_args()
    verify_common_assets()
    args.seed = (43 if args.mode == "eval" else SEED) if args.seed is None else args.seed
    if not math.isfinite(args.lower_landing_m) or args.lower_landing_m < 3.0:
        parser.error("The initial pose and walking run-in require a lower platform of at least 3.0 m")
    if IS_PREP and (
        args.passive_pose_rad is None
        or not all(math.isfinite(q) for q in args.passive_pose_rad)
        or args.passive_base_height_m is None
        or not math.isfinite(args.passive_base_height_m)
        or not 0 < args.passive_base_height_m < BASE_HEIGHT_M
    ):
        parser.error(
            "stair_prep requires --passive-pose-rad Q[12] and --passive-base-height-m from the belly-down pose"
        )
    if args.passive_pose_rad is not None:
        for i, q in enumerate(args.passive_pose_rad):
            if not (-0.4887, -1.1519, -2.723)[i % 3] <= q <= (0.4887, 2.967, -0.602)[i % 3]:
                parser.error(f"Passive joint {JOINT_NAMES[i]} is outside the D1 model limit")
    if (
        args.actuator_delay_ms is None
        or not all(math.isfinite(x) and 0 <= x <= 1000 for x in args.actuator_delay_ms)
        or args.actuator_delay_ms[0] > args.actuator_delay_ms[1]
    ):
        parser.error("Invalid --actuator-delay-ms MIN MAX (require 0 <= MIN <= MAX <= 1000)")
    args.iterations = STAGES[args.stage_index][1] if args.mode == "train-stage" else ITERATIONS
    if args.mode in {"train", "train-stage"} and (
        len(args.eval_seeds) != 10 or len(set(args.eval_seeds)) != 10 or args.seed in args.eval_seeds
    ):
        parser.error("Use exactly ten distinct held-out --eval-seeds, excluding the training seed")

    if not (ROBOT_LAB / "robot_lab/__init__.py").is_file():
        parser.error(f"Clean Robot Lab source snapshot is missing at {ROBOT_LAB}")
    sys.path.insert(0, str(ROBOT_LAB))
    os.chdir(ROOT)
    runtime_paths = {
        "TMPDIR": "tmp",
        "XDG_CACHE_HOME": "cache",
        "XDG_CONFIG_HOME": "config",
        "XDG_DATA_HOME": "data",
    }
    for env_var, name in runtime_paths.items():
        target = RUNTIME / name
        target.mkdir(parents=True, exist_ok=True)
        os.environ[env_var] = str(target)

    for env_var, name in {
        "CUDA_CACHE_PATH": "cuda",
        "WARP_CACHE_PATH": "warp",
        "NUMBA_CACHE_DIR": "numba",
        "TORCH_HOME": "torch",
        "MPLCONFIGDIR": "matplotlib",
    }.items():
        os.environ[env_var] = str(RUNTIME / "cache" / name)
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

    import torch

    if args.device == "auto":
        args.device = "cuda:0" if torch.cuda.is_available() else "cpu"
    if args.device.startswith("cuda") and not torch.cuda.is_available():
        parser.error("No CUDA device is available. Use --device cpu for headless PhysX.")
    if args.device == "cpu":
        physx_source = WORKSPACE / ".upstream/IsaacLab/source/isaaclab_physx"
        if physx_source.is_dir():
            sys.path.insert(0, str(physx_source))
    if args.num_envs is None:
        args.num_envs = 128 if args.device.startswith("cuda") else 16
    if args.num_envs < 2 or args.episodes < 1:
        parser.error("--num-envs must be at least 2 and --episodes must be positive")
    if args.payload_kg != 0:
        parser.error("The workspace D1 model is configured for zero added payload")
    if args.mode in {"eval", "demo", "record"}:
        if args.checkpoint is None or not args.checkpoint.is_file():
            parser.error("Evaluation, demo, and recording require an existing --checkpoint")
        metadata = checkpoint_artifact(args.checkpoint, "train.json")
        if metadata.is_file():
            settings = json.loads(metadata.read_text(encoding="utf-8"))
            args.speed = settings["speed"] if args.speed is None else args.speed
            args.profile = args.profile or settings.get("profile")
    if args.checkpoint is not None:
        args.checkpoint = args.checkpoint.resolve(strict=True)
    if args.mode in {"train", "train-stage"} and args.speed is not None:
        parser.error("The curriculum sets all training speeds")
    args.speed = STAGES[args.stage_index][0] if args.mode == "train-stage" else (
        TARGET_SPEED if args.speed is None else args.speed
    )
    if not math.isfinite(args.speed) or not 0 < args.speed <= 0.6:
        parser.error("--speed must be in (0, 0.60] m/s")
    if args.output is not None:
        args.output = args.output.resolve()
    if args.output is not None and not args.output.is_relative_to(ROOT):
        parser.error("--output must be inside this workspace")
    try:
        if args.checkpoint:
            completed_checkpoint_metadata(args.checkpoint)
        if args.mode == "train":
            scheduled_stages(args.checkpoint)
        elif args.mode == "train-stage" and args.stage_index != next(iter(scheduled_stages(args.checkpoint))):
            raise ValueError("A training stage must start from its immediate predecessor in this workflow")
        if args.resume_snapshot:
            if args.mode not in {"train", "train-stage"}:
                raise ValueError("Only training can resume an intermediate snapshot")
            args.resume_snapshot = args.resume_snapshot.resolve(strict=True)
            index = scheduled_stages(args.checkpoint).start
            args.recovery = verify_snapshot(args, index)
            if args.mode == "train-stage":
                args.iterations = sum(stage[1] for stage in STAGES[:index + 1]) - args.recovery["completed_ppo_updates"]
    except (ValueError, KeyError, OSError) as error:
        parser.error(str(error))
    if args.mode == "train":
        train_suite(args)
    else:
        args.output = args.output or RUNTIME / args.mode
        run_task(args)


if __name__ == "__main__":
    main()
