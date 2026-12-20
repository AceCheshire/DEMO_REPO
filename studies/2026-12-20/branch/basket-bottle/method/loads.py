"""Physical payloads shared by the two load experiments. Units are metres, kilograms and seconds."""
import torch
from isaaclab.utils.math import matrix_from_quat, quat_apply, quat_apply_inverse

OFFSETS = [(0., .06), (0., -.06), (.08, .06), (.08, -.06), (-.08, .06), (-.08, -.06)]


def install(cfg, plan):
    """Compose independent rigid objects in the source environment before PhysX replication."""
    stair = plan.get("stage") == "stair"
    cfg.episode_length_s = 65. if stair else 55.
    cfg.walk_alpha, cfg.walk_lift = 1.0, 0.0
    parent = cfg.commands.base_velocity.class_type

    class Lane(parent):
        def _update_command(self):
            super()._update_command()
            x = self._env.scene["robot"].data.root_link_pos_w.torch[:, 0] - self._env.scene.env_origins[:, 0]
            # Restore the nominal command well ahead of the original transfer gate.
            cap = plan["speed"] + (.50 - plan["speed"]) * ((x + 4.) / 1.).clamp(0, 1)
            self.vel_command_b[:, 0] = self.vel_command_b[:, 0].minimum(cap)

    if not stair:
        cfg.commands.base_velocity.class_type = Lane
    if not plan["bottles"]:
        return
    cfg.scene.replicate_physics = False
    cfg.sim.physics.gpu_max_rigid_patch_count = 2**20
    from isaaclab.assets import RigidObjectCfg

    n = plan["bottles"]
    mass = (plan["mass"] - .20) / n
    layout = [(x, 0., mass) for x in ((0.,) if n == 1 else (-.060, .060))]
    from isaaclab.assets import AssetBaseCfg
    from isaaclab.sim.spawners.spawner_cfg import SpawnerCfg
    from isaaclab.sim.utils.prims import clone

    @clone
    def spawn(target, config, *args, **kwargs):
        import cargo
        from isaaclab.sim.utils.stage import get_current_stage
        assert cargo.MOUNT_MASS == .20
        stage = get_current_stage()
        base = target.rsplit("/", 1)[0] + "/Robot/Geometry/BASE_LINK"
        cargo.attach(stage, base, target, bottles=layout, height_scale=plan.get("height_scale", 1.))
        if stair:
            from pxr import PhysxSchema
            for i in range(n):
                bottle = stage.GetPrimAtPath(target + f"/Bottle_{i:02d}")
                PhysxSchema.PhysxContactReportAPI.Apply(bottle).CreateThresholdAttr(0.)
        print("Cargo attached", base, target, layout, flush=True)
        return stage.GetPrimAtPath(target)

    prefix = cfg.scene.robot.prim_path.rsplit("/", 1)[0] + "/Cargo/"
    cfg.scene.carrier = AssetBaseCfg(prim_path=prefix[:-1], spawn=SpawnerCfg(func=spawn))
    for key in ["Basket"] + [f"Bottle_{i:02d}" for i in range(n)]:
        setattr(cfg.scene, key, RigidObjectCfg(prim_path=prefix + key, spawn=None))
    if stair:
        from isaaclab.sensors import ContactSensorCfg
        landing = cfg.terminations.landing_reached.func

        def settled_landing(env, risers, feet):
            cmd = env.command_manager.get_term("base_velocity")
            return landing(env, risers, feet) & (cmd.stop_time >= 1.50)

        cfg.terminations.landing_reached.func = settled_landing
        for i in range(n):
            sensor = ContactSensorCfg(prim_path=prefix + f"Bottle_{i:02d}", update_period=cfg.sim.dt,
                                      filter_prim_paths_expr=["/World/ground/terrain/mesh"])
            setattr(cfg.scene, f"bottle_contact_{i}", sensor)
    from isaaclab.managers import EventTermCfg

    def bind_mounts(env, env_ids):
        # A relationship to a sibling can point to the template robot after USD cloning.
        # Resolve each mount before the very first PhysX step.
        from pxr import UsdGeom, UsdPhysics
        stage = env.sim.stage
        cache = UsdGeom.XformCache()
        for index in range(env.num_envs):
            path = f"/World/envs/env_{index}"
            base = stage.GetPrimAtPath(path + "/Robot/Geometry/BASE_LINK")
            basket = stage.GetPrimAtPath(path + "/Cargo/Basket")
            joint = UsdPhysics.FixedJoint.Get(stage, path + "/Cargo/Mount")
            assert base and basket and joint
            for j in range(n):
                cap = stage.GetPrimAtPath(path + f"/Cargo/Bottle_{j:02d}/Cap")
                height = cap.GetAttribute("xformOp:translate").Get()[2] + cap.GetAttribute("height").Get() / 2
                assert abs(height - .24 * plan.get("height_scale", 1.)) < 1e-6
            for prim, rel in ((base, joint.GetBody0Rel()), (basket, joint.GetBody1Rel())):
                rel.SetTargets([prim.GetPath()])
                assert rel.GetTargets() == [prim.GetPath()]
            anchor = cache.GetLocalToWorldTransform(base).Transform(joint.GetLocalPos0Attr().Get())
            assert (anchor - cache.GetLocalToWorldTransform(basket).ExtractTranslation()).GetLength() < .0001
        print("Verified local bottle mounts", env.num_envs, flush=True)

    cfg.events.bind_mounts = EventTermCfg(func=bind_mounts, mode="prestartup")
    original_reset = cfg.events.randomize_reset_base.func

    def reset(env, env_ids):
        import cargo
        original_reset(env, env_ids)
        ids = torch.arange(env.num_envs, device=env.device)
        if env_ids is not None:
            ids = ids[env_ids]
        pose = env.scene["robot"].data.root_link_pose_w.torch[ids]
        shift = torch.stack(((ids % 2 * 2 - 1) * .035, (ids // 2 % 2 * 2 - 1) * .030), 1)
        for i, name in enumerate(["Basket"] + [f"Bottle_{j:02d}" for j in range(n)]):
            state = pose.new_zeros(len(ids), 13)
            rel = pose.new_zeros(len(ids), 3)
            rel[:, 2] = cargo.TOP
            if i:
                rel[:, 2] += .001
                rel[:, 0] = layout[i - 1][0]
                rel[:, :2] += shift * plan.get("shift", 1.)
                if env.cfg.mission_training:
                    # An empty-basket group, isolated below the terrain. No hidden restoring force.
                    rel[ids % 5 == 0, 2] = -4.
            state[:, :3] = pose[:, :3] + quat_apply(pose[:, 3:], rel)
            state[:, 3:7] = pose[:, 3:]
            env.scene[name].write_root_state_to_sim(state, env_ids=ids)

    cfg.events.randomize_reset_base.func = reset


def parallel_axis(displacement):
    col = displacement.unsqueeze(2)
    return (col.square().sum(1, keepdim=True) * torch.eye(3, device=col.device)
            - col @ col.transpose(1, 2))


class Payload:
    def __init__(self, env, plan):
        self.plan, self.env = plan, env
        robot = env.scene["robot"]
        self.data = robot.data
        self.ids = torch.arange(env.num_envs, device=env.device)
        self.bottles = [env.scene[f"Bottle_{i:02d}"].data for i in range(plan["bottles"])]
        self.base = robot.body_names.index("BASE_LINK")
        self.initial_mass = self.data.body_mass.torch[:, self.base].clone().view(-1, 1)
        self.initial_pose = self.data.body_com_pose_b.torch[:, self.base].clone().view(-1, 7)
        self.initial_inertia = self.data.body_inertia.torch[:, self.base].clone().view(-1, 3, 3)
        if self.bottles:
            objects = [env.scene["Basket"].data] + self.bottles
            self.objects = objects
            mass = sum(x.body_mass.torch.reshape(-1) for x in objects)
            assert mass.shape == (env.num_envs,) and (mass - plan["mass"]).abs().max() < .001, mass
        self.set_load(training=False)

    def set_load(self, training):
        self.enabled = torch.ones_like(self.ids, dtype=torch.bool) if not training else self.ids % 5 != 0
        self.mass = self.enabled.float() * self.plan["mass"]
        if self.bottles:
            self.mass[~self.enabled] = .20
            return
        robot = self.env.scene["robot"]
        ids = self.ids % 20 if self.plan.get("stage") == "stair" and not training else self.ids
        offsets = self.initial_pose.new_tensor(OFFSETS)[ids % len(OFFSETS)]
        offsets *= self.plan.get("shift", 1.)
        if training:
            offsets[self.ids % 5 <= 1] = 0.
        self.offset = torch.cat((offsets, torch.full_like(offsets[:, :1], .18)), 1)
        # Equivalent rigid box (0.16 x 0.10 x 0.08). Transform its full inertia into the new COM frame.
        m, added = self.initial_mass, self.mass[:, None]
        pose = self.initial_pose.clone()
        com = pose[:, :3].clone()
        pose[:, :3] = (com * m + self.offset * added) / (m + added)
        rot = matrix_from_quat(pose[:, 3:])
        dims = pose.new_tensor([.16, .10, .08]).square()
        box = torch.diag((dims.sum() - dims) / 12)
        inertia = rot @ self.initial_inertia @ rot.transpose(1, 2)
        inertia += m[:, :, None] * parallel_axis(com - pose[:, :3])
        inertia += added[:, :, None] * (box + parallel_axis(self.offset - pose[:, :3]))
        # PhysX stores diagonal inertia in the principal axes.
        values, vectors = torch.linalg.eigh(inertia)
        vectors[:, :, 2] *= torch.linalg.det(vectors)[:, None].sign()
        from isaaclab.utils.math import quat_from_matrix
        pose[:, 3:] = quat_from_matrix(vectors)
        moments = torch.diag_embed(values)
        assert values.min() > 0
        pose[~self.enabled] = self.initial_pose[~self.enabled]
        moments[~self.enabled] = self.initial_inertia[~self.enabled]
        robot.set_masses_index(masses=(m + added).contiguous(), body_ids=[self.base])
        robot.set_coms_index(coms=pose[:, None].contiguous(), body_ids=[self.base])
        robot.set_inertias_index(inertias=moments.reshape(-1, 1, 9).contiguous(), body_ids=[self.base])
        assert (self.data.body_mass.torch[:, self.base].flatten() - (m + added).flatten()).abs().max() < .001
        assert (self.data.body_com_pose_b.torch[:, self.base, :3] - pose[:, :3]).abs().max() < .0001

    def sample(self):
        # Simulator state supplies supervision and diagnostics only.
        if not self.bottles:
            return (torch.cat((self.mass[:, None], self.offset[:, :2] * self.mass[:, None] * 10,
                               self.offset[:, :2] * 0), 1), self.mass * 0, self.mass < 0)
        basket = self.objects[0]
        q = basket.root_link_quat_w.torch
        positions, velocities, risks, lost = [], [], [], []
        for obj in self.bottles:
            diff = obj.root_com_pos_w.torch - basket.root_link_pos_w.torch
            pos = quat_apply_inverse(q, diff)
            vel = quat_apply_inverse(q, obj.root_com_lin_vel_w.torch - basket.root_link_lin_vel_w.torch
                                     - torch.linalg.cross(basket.root_link_ang_vel_w.torch, diff))
            up = quat_apply(obj.root_link_quat_w.torch, pos.new_tensor([0., 0., 1.]).expand_as(pos))
            tilt = 1 - quat_apply_inverse(q, up)[:, 2]
            positions.append(pos[:, :2])
            velocities.append(vel[:, :2])
            risks.append(vel[:, :2].square().sum(1).clamp_max(1) + tilt.clamp_min(0)
                         + ((pos[:, :2].abs() - pos.new_tensor([.100, .045])).clamp_min(0) * 10).sum(1))
            lost.append((pos[:, 0].abs() > .18) | (pos[:, 1].abs() > .106) | (pos[:, 2] < -.01))
        pos = torch.stack(positions).mean(0)
        vel = torch.stack(velocities).mean(0)
        truth = torch.cat((self.mass[:, None], pos * 10 * (self.mass[:, None] - .20),
                           vel.clamp(-2, 2) * self.enabled[:, None]), 1)
        return truth, torch.stack(risks).amax(0) * self.enabled, torch.stack(lost).any(0) & self.enabled

    def check(self):
        truth, risk, lost = self.sample()
        assert torch.isfinite(truth).all() and torch.isfinite(risk).all()
        if self.bottles:
            pose = self.data.root_link_pose_w.torch
            basket = self.objects[0]
            offset = quat_apply_inverse(pose[:, 3:], basket.root_link_pos_w.torch - pose[:, :3])
            assert (offset - offset.new_tensor([0., 0., .110])).abs().max() < .005, offset[0]
            assert not lost.any(), "Cargo outside carrier at reset"
        return dict(min_mass=float(self.mass.min()), max_mass=float(self.mass.max()), bottles=len(self.bottles),
                    bottle_height_m=.24 * self.plan.get("height_scale", 1.) if self.bottles else None,
                    mean_truth=truth.mean(0).tolist(), lost_at_reset=int(lost.sum()))
