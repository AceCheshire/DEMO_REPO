"""Upright, sealed bottle belted to D1. Passive horizontal liquid mode with two-way PhysX coupling."""
import math

CAPACITY_L = 3.0
RADIUS = .075
HEIGHT = CAPACITY_L * .001 / (math.pi * RADIUS**2)
BASE = .120
DRY_KG = .20
XI = 1.841
ZETA = .06
LIMIT = .045
PAIRS = 20
PROFILES = tuple((fill, locked) for fill in (.30, .50, .70) for locked in (True, False))


def parameters(fill, zeta=ZETA, *, capacity=CAPACITY_L, radius=RADIUS, dry=DRY_KG):
    """Linear first mode for an upright circular cylinder. Match rigid mass, first moment and rest inertia."""
    if not (.25 <= fill <= .85 and .01 <= zeta <= .25):
        raise ValueError("Outside the proposed partially filled model")
    height = capacity * .001 / (math.pi * radius**2)
    h = height * fill
    water = capacity * fill  # kg, density assumed 1000 kg/m^3
    u = XI * h / radius
    w = math.sqrt(9.81 * XI / radius * math.tanh(u))
    mode = water * 2 * math.tanh(u) / (u * (XI**2 - 1))
    z = h - 2 * radius / XI * math.tanh(u / 2)
    fixed = dry + water - mode
    center = (dry * height / 2 + water * h / 2 - mode * z) / fixed
    # Thin cylindrical sidewall for dry inertia. Subtract the numerical mode's own isotropic moments.
    inertia = mode * .4 * .018**2
    ix = dry * (.5 * radius**2 + height**2 / 12 + (height / 2 - center)**2)
    ix += water * (.25 * radius**2 + h**2 / 12 + (h / 2 - center)**2) - mode * (z - center)**2 - inertia
    iz = (dry + .5 * water) * radius**2 - inertia
    assert 0 < z < h and 0 < center < height and 0 < iz < 2 * ix
    return dict(fill=fill, water_kg=water, total_kg=dry + water, fixed_kg=fixed, modal_kg=mode,
                fixed_z=center, modal_z=z, depth=h, hz=w / (2 * math.pi), k=mode * w**2, c=2 * zeta * mode * w,
                fixed_inertia=(ix, ix, iz), modal_inertia=(inertia,) * 3)


def install(cfg, cases=None):
    import torch
    from isaaclab.assets import AssetBaseCfg, RigidObjectCfg
    from isaaclab.managers import EventTermCfg
    from isaaclab.sim.spawners.spawner_cfg import SpawnerCfg
    from isaaclab.sim.utils.prims import clone
    from isaaclab.utils.math import quat_apply

    cfg.episode_length_s = 65.
    cfg.scene.replicate_physics = False
    cfg.sim.physics.gpu_max_rigid_patch_count = 2**20

    @clone
    def spawn(target, config, *args, **kwargs):
        from isaaclab.sim.utils.stage import get_current_stage
        from pxr import Gf, UsdGeom, UsdPhysics
        stage = get_current_stage()
        base = stage.GetPrimAtPath(target.rsplit("/", 1)[0] + "/Robot/Geometry/BASE_LINK")
        assert base.HasAPI(UsdPhysics.RigidBodyAPI)
        mount = UsdGeom.Xform.Define(stage, target)
        cache = UsdGeom.XformCache()
        parent = cache.GetLocalToWorldTransform(mount.GetPrim().GetParent())
        mount.AddTransformOp().Set(cache.GetLocalToWorldTransform(base) * parent.GetInverse())
        for part in ("Shell", "Mode"):
            body = UsdGeom.Xform.Define(stage, target + "/" + part)
            body.AddTranslateOp().Set(Gf.Vec3d(0, 0, BASE))
            UsdPhysics.RigidBodyAPI.Apply(body.GetPrim()).CreateRigidBodyEnabledAttr(True)
        cylinder = UsdGeom.Cylinder.Define(stage, target + "/Shell/Bottle")
        cylinder.CreateAxisAttr("Z")
        cylinder.CreateRadiusAttr(RADIUS)
        cylinder.CreateHeightAttr(HEIGHT)
        cylinder.AddTranslateOp().Set(Gf.Vec3d(0, 0, HEIGHT / 2))
        cylinder.CreateDisplayColorAttr([Gf.Vec3f(.08, .57, .82)])
        UsdPhysics.CollisionAPI.Apply(cylinder.GetPrim()).CreateCollisionEnabledAttr(True)
        # The numerical liquid coordinate has explicit inertia and no separate contact shape.
        UsdPhysics.FixedJoint.Define(stage, target + "/Belt")
        UsdPhysics.Joint.Define(stage, target + "/Slosh")
        return mount.GetPrim()

    prefix = cfg.scene.robot.prim_path.rsplit("/", 1)[0] + "/BottleRig"
    cfg.scene.rig = AssetBaseCfg(prim_path=prefix, spawn=SpawnerCfg(func=spawn))
    cfg.scene.shell = RigidObjectCfg(prim_path=prefix + "/Shell", spawn=None)
    cfg.scene.mode_mass = RigidObjectCfg(prim_path=prefix + "/Mode", spawn=None)

    def bind(env, env_ids):
        from pxr import Gf, PhysxSchema, UsdPhysics
        stage = env.sim.stage
        offsets = []
        detached = []
        for i in range(env.num_envs):
            path = f"/World/envs/env_{i}"
            root = path + "/BottleRig"
            if cases is None:
                fill, locked = PROFILES[(i // PAIRS) % len(PROFILES)]
                spec = parameters(fill)
                radius, height, bare = RADIUS, HEIGHT, False
            else:
                case = cases[i]
                spec, locked, bare = case["spec"], case["locked"], case["bare"]
                radius = case["radius"]
                height = spec["depth"] / spec["fill"]
            detached.append(bare)
            z = spec["modal_z"]
            offsets.append(z)
            shell = stage.GetPrimAtPath(root + "/Shell")
            mode = stage.GetPrimAtPath(root + "/Mode")
            cylinder = stage.GetPrimAtPath(root + "/Shell/Bottle")
            cylinder.GetAttribute("radius").Set(radius)
            cylinder.GetAttribute("height").Set(height)
            cylinder.GetAttribute("xformOp:translate").Set(Gf.Vec3d(0, 0, height / 2))
            mode.GetAttribute("xformOp:translate").Set(Gf.Vec3d(0, 0, BASE + z))
            for body, name, center in ((shell, "fixed", spec["fixed_z"]), (mode, "modal", 0.)):
                mass = UsdPhysics.MassAPI.Apply(body)
                mass.CreateMassAttr(spec[name + "_kg"])
                mass.CreateCenterOfMassAttr(Gf.Vec3f(0, 0, center))
                mass.CreateDiagonalInertiaAttr(Gf.Vec3f(*spec[name + "_inertia"]))
                mass.CreatePrincipalAxesAttr(Gf.Quatf(1.))
            base = stage.GetPrimAtPath(path + "/Robot/Geometry/BASE_LINK")
            belt = UsdPhysics.FixedJoint.Get(stage, root + "/Belt")
            slide = UsdPhysics.Joint.Get(stage, root + "/Slosh")
            if bare:
                # Keep the scene tensor layout constant while isolating both dummy bodies from D1 and terrain.
                belt.CreateJointEnabledAttr(False)
                UsdPhysics.CollisionAPI(cylinder).CreateCollisionEnabledAttr(False)
                for body in (shell, mode):
                    PhysxSchema.PhysxRigidBodyAPI.Apply(body).CreateDisableGravityAttr(True)
            for joint, a, b, height in ((belt, base, shell, BASE), (slide, shell, mode, z)):
                assert a.HasAPI(UsdPhysics.RigidBodyAPI) and b.HasAPI(UsdPhysics.RigidBodyAPI)
                joint.CreateBody0Rel().SetTargets([a.GetPath()])
                joint.CreateBody1Rel().SetTargets([b.GetPath()])
                joint.CreateLocalPos0Attr(Gf.Vec3f(0, 0, height))
                joint.CreateLocalPos1Attr(Gf.Vec3f(0))
                joint.CreateExcludeFromArticulationAttr(True)
                joint.CreateCollisionEnabledAttr(False)
            for axis in ("transX", "transY", "transZ", "rotX", "rotY", "rotZ"):
                free = not locked and axis in ("transX", "transY")
                limit = UsdPhysics.LimitAPI.Apply(slide.GetPrim(), axis)
                travel = LIMIT * radius / RADIUS
                limit.CreateLowAttr(-travel if free else 1.)
                limit.CreateHighAttr(travel if free else -1.)
                if free:
                    drive = UsdPhysics.DriveAPI.Apply(slide.GetPrim(), axis)
                    drive.CreateTypeAttr("force")
                    drive.CreateStiffnessAttr(spec["k"])
                    drive.CreateDampingAttr(spec["c"])
                    drive.CreateTargetPositionAttr(0.)
                    drive.CreateTargetVelocityAttr(0.)
        env.mode_height = torch.tensor(offsets, device=env.device)
        env.dummy_rig = torch.tensor(detached, device=env.device)

    cfg.events.bind_belt = EventTermCfg(func=bind, mode="prestartup")
    reset_base = cfg.events.randomize_reset_base.func

    def reset(env, env_ids):
        reset_base(env, env_ids)
        ids = torch.arange(env.num_envs, device=env.device)
        if env_ids is not None:
            ids = ids[env_ids]
        pose = env.scene["robot"].data.root_link_pose_w.torch[ids]
        for name in ("shell", "mode_mass"):
            state = pose.new_zeros(len(ids), 13)
            state[:, :7] = pose
            local = pose.new_zeros(len(ids), 3)
            local[:, 2] = BASE if name == "shell" else BASE + env.mode_height[ids]
            local[:, 2] -= 5.0 * env.dummy_rig[ids]
            state[:, :3] += quat_apply(pose[:, 3:], local)
            env.scene[name].write_root_state_to_sim(state, env_ids=ids)

    cfg.events.randomize_reset_base.func = reset
