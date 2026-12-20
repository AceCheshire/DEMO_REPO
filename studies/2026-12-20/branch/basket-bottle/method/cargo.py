"""Compose a basket fixed to BASE_LINK and one free bottle. The smoke check only edits an in-memory stage."""
from pathlib import Path
from math import isfinite

from pxr import Gf, Usd, UsdGeom, UsdPhysics, UsdShade

# Simulation assumptions in metres and kg. The basket is an open, rigid collision proxy with a raised rim.
LENGTH, WIDTH, THICKNESS = 0.360, 0.212, 0.012
RIM_HEIGHT, GAUGE, TOP = 0.035, 0.008, 0.110
MOUNT_MASS, RADIUS = 0.20, 0.041
# Each item is (longitudinal offset, lateral offset, sealed mass) in the basket frame.
BOTTLE_MASSES = (.30, .80, 1.30, 1.80)
DEFAULT = ((0., 0., BOTTLE_MASSES[-1]),)


def _body(stage, path, location, mass):
    body = UsdGeom.Xform.Define(stage, path)
    body.AddTranslateOp().Set(Gf.Vec3d(*location))
    prim = body.GetPrim()
    UsdPhysics.RigidBodyAPI.Apply(prim).CreateRigidBodyEnabledAttr(True)
    UsdPhysics.MassAPI.Apply(prim).CreateMassAttr(mass)
    return prim


def _material(stage, path, friction):
    material = UsdShade.Material.Define(stage, path)
    physics = UsdPhysics.MaterialAPI.Apply(material.GetPrim())
    physics.CreateStaticFrictionAttr(friction)
    physics.CreateDynamicFrictionAttr(0.8 * friction)
    physics.CreateRestitutionAttr(0.05)
    return material


def _contact(shape, material, color):
    prim = shape.GetPrim()
    UsdPhysics.CollisionAPI.Apply(prim).CreateCollisionEnabledAttr(True)
    UsdShade.MaterialBindingAPI.Apply(prim).Bind(material, materialPurpose="physics")
    shape.CreateDisplayColorAttr([Gf.Vec3f(*color)])


def attach(stage, base_path, cargo_path, bottles=DEFAULT, rim_height=RIM_HEIGHT, basket_mu=0.55, shell_mu=0.35,
           height_scale=1.):
    """Call once per template before cloning. cargo_path must be a new sibling of the robot root."""
    base = stage.GetPrimAtPath(base_path)
    if not base or not base.HasAPI(UsdPhysics.RigidBodyAPI) or base.GetName() != "BASE_LINK":
        raise ValueError("Expected the D1 rigid BASE_LINK")
    if UsdGeom.GetStageUpAxis(stage) != "Z" or UsdGeom.GetStageMetersPerUnit(stage) != 1:
        raise ValueError("Use Z-up metres")
    if stage.GetPrimAtPath(cargo_path) or not 0 <= rim_height <= 0.08 or not (0 < basket_mu <= 2 and 0 < shell_mu <= 2):
        raise ValueError("Invalid cargo path or contact settings")
    bottles = tuple(bottles)
    if len(bottles) > 1:
        raise ValueError('Use one free bottle or the empty-carrier control')
    if not .5 <= height_scale <= 1.:
        raise ValueError("Expected 12 to 24 cm bottle height")
    for x, y, mass in bottles:
        if not all(map(isfinite, (x, y, mass))) or mass <= 0:
            raise ValueError("Invalid bottle")
        if abs(x) + RADIUS >= LENGTH / 2 or abs(y) + RADIUS >= WIDTH / 2:
            raise ValueError("Bottle overlaps an edge")
    cargo = UsdGeom.Xform.Define(stage, cargo_path)
    cache = UsdGeom.XformCache()
    parent = cargo.GetPrim().GetParent()
    base_frame = cache.GetLocalToWorldTransform(base) * cache.GetLocalToWorldTransform(parent).GetInverse()
    cargo.AddTransformOp().Set(base_frame)
    basket_material = _material(stage, cargo_path + "/BasketMaterial", basket_mu)
    shell = _material(stage, cargo_path + "/Plastic", shell_mu)
    basket = cargo_path + "/Basket"
    mount = _body(stage, basket, (0, 0, TOP), MOUNT_MASS)
    joint = UsdPhysics.FixedJoint.Define(stage, cargo_path + "/Mount")
    joint.CreateBody0Rel().SetTargets([base.GetPath()])
    joint.CreateBody1Rel().SetTargets([mount.GetPath()])
    joint.CreateLocalPos0Attr(Gf.Vec3f(0, 0, TOP))
    joint.CreateLocalPos1Attr(Gf.Vec3f(0))
    joint.CreateExcludeFromArticulationAttr(True)
    joint.CreateCollisionEnabledAttr(False)

    def piece(name, pos, size):
        shape = UsdGeom.Cube.Define(stage, basket + "/" + name)
        shape.CreateSizeAttr(1)
        shape.AddTranslateOp().Set(Gf.Vec3d(*pos))
        shape.AddScaleOp().Set(Gf.Vec3f(*size))
        _contact(shape, basket_material, (0.04, 0.31, 0.32))

    piece("Base", (0, 0, -THICKNESS / 2), (LENGTH + 2 * GAUGE, WIDTH + 2 * GAUGE, THICKNESS))
    if rim_height:
        for sign, end, side in ((1, "Front", "Left"), (-1, "Back", "Right")):
            piece(end, (sign * (LENGTH + GAUGE) / 2, 0, rim_height / 2), (GAUGE, WIDTH + 2 * GAUGE, rim_height))
            piece(side, (0, sign * (WIDTH + GAUGE) / 2, rim_height / 2), (LENGTH, GAUGE, rim_height))

    paths = []
    for i, (x, y, mass) in enumerate(bottles):
        path = cargo_path + f"/Bottle_{i:02d}"
        paths.append(path)
        # Compound body, one millimetre above the basket base. No joint, anchor or controller for the bottle.
        _body(stage, path, (x, y, TOP + 0.001), mass)
        for label, radius, height, z, color in (
            ("Body", RADIUS, 0.190, 0.095, (0.11, 0.47, 0.83)),
            ("Neck", 0.019, 0.035, 0.2075, (0.13, 0.59, 0.88)),
            ("Cap", 0.021, 0.015, 0.2325, (0.94, 0.43, 0.08)),
        ):
            shape = UsdGeom.Cylinder.Define(stage, path + "/" + label)
            shape.CreateAxisAttr("Z")
            shape.CreateRadiusAttr(radius)
            shape.CreateHeightAttr(height * height_scale)
            shape.AddTranslateOp().Set(Gf.Vec3d(0, 0, z * height_scale))
            _contact(shape, shell, color)
    return basket, paths


def check(mass=DEFAULT[0][2]):
    root = Path(__file__).resolve().parents[2]
    asset = root / ".runtime/model/local-d1-4cbe5917db7f/edu/edu.usda"
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageUpAxis(stage, "Z")
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    robot = UsdGeom.Xform.Define(stage, "/World/D1")
    robot.GetPrim().GetReferences().AddReference(str(asset))
    robot.AddTranslateOp().Set(Gf.Vec3d(1.0, 2.0, 0.053))
    base = "/World/D1/Geometry/BASE_LINK"
    path = "/World/Cargo"
    basket, bottles = attach(stage, base, path, bottles=((0., 0., mass),))
    prims = list(Usd.PrimRange(stage.GetPrimAtPath(path)))
    bodies = [p for p in prims if p.HasAPI(UsdPhysics.RigidBodyAPI)]
    joints = [UsdPhysics.Joint(p) for p in prims if p.IsA(UsdPhysics.Joint)]
    assert len(joints) == 1 and len(bodies) == 2 and len(bottles) == 1
    assert list(map(str, joints[0].GetBody0Rel().GetTargets())) == [base]
    assert list(map(str, joints[0].GetBody1Rel().GetTargets())) == [basket]
    assert sum(p.HasAPI(UsdPhysics.CollisionAPI) for p in prims) == 8
    for prim, expected in ((basket, MOUNT_MASS), (bottles[0], mass)):
        assert abs(UsdPhysics.MassAPI(stage.GetPrimAtPath(prim)).GetMassAttr().Get() - expected) < 1e-6
    cache = UsdGeom.XformCache()
    anchor = cache.GetLocalToWorldTransform(stage.GetPrimAtPath(base)).Transform(Gf.Vec3d(0, 0, TOP))
    assert (anchor - cache.GetLocalToWorldTransform(stage.GetPrimAtPath(basket)).ExtractTranslation()).GetLength() < 1e-6
    print(f"USD OK · one free bottle {mass:.2f} kg · total {mass + MOUNT_MASS:.2f} kg · 8 colliders")


if __name__ == "__main__":
    for value in BOTTLE_MASSES:
        check(value)
