"""Photo-mapped landing for D1. Geometry is in metres. The source JPEG remains unchanged."""

import math

import numpy as np

# Bottom-left UV convention, in pixels of stair1.jpeg. Sample only the photographed stone.
PATCH = {"Faces": (229, 72, 1081, 163), "Treads": (173, 216, 1050, 322), "Nosing": (222, 428, 1090, 444)}
COLORS = {
    "Trim": (0.040, 0.035, 0.040),
    "Steel": (0.26, 0.31, 0.36),
    "Wall": (0.81, 0.84, 0.83),
    "Wood": (0.16, 0.053, 0.027),
    "Stone": (0.32, 0.29, 0.28),
}


# The two clear lanes flank one 64 mm central stringer. Lane centre commands stay 1.55 m apart.
LANE = 1.55
HALF = 0.032
SLAB = LANE + HALF


def details(sign):
    """Return boxes relative to the top of flight one, with rotations around y."""
    run, rise = 0.315, 0.15
    length = math.hypot(13 * run, 13 * rise)
    slope = math.atan2(rise, run)
    for j in (0, 1):
        way = 1 - 2 * j
        y = LANE / 2 * sign
        z = j * rise - way * 6.5 * rise
        x = -6.5 * run
        for h, thick, material in [
            (0.0, 0.21, "Trim"),
            (0.34, 0.045, "Steel"),
            (0.59, 0.045, "Steel"),
            (0.81, 0.045, "Steel"),
            (0.96, 0.068, "Wood"),
        ]:
            yield material, (x, y, z + h), (length, 0.064, thick), -way * slope
        for i in (*range(0, 14, 2), 13):
            if j and not i:
                continue
            yield "Steel", (-i * run, y, j * rise - way * i * rise + 0.46), (0.045, 0.045, 1.0), 0
    yield "Steel", (0, LANE / 2 * sign, 1.035), (0.045, 0.045, 0.15), 0
    # Side walls meet the landing wall. No rail crosses the walkable landing.
    for side in (-1, 1):
        wall_y = (LANE / 2 + side * (SLAB + 0.04)) * sign
        yield "Wall", (-1.245, wall_y, 0.675), (6.33, 0.08, 5.95), 0
    yield "Wall", (1.79, 0.775 * sign, 0.4), (0.08, 3.48, 3.3), 0
    yield "Trim", (1.765, 0.775 * sign, 0.09), (0.032, 3.48, 0.18), 0


def decorate(original):
    def tile(difficulty, cfg):
        import trimesh

        meshes, base = original(difficulty, cfg)
        for _, xyz, dims, tilt in details(1 if difficulty < 0.5 else -1):
            box = trimesh.creation.box(extents=dims)
            box.apply_transform(trimesh.transformations.rotation_matrix(tilt, [0, 1, 0]))
            box.apply_translation(base + [13 * 0.315, 0, 14 * 0.15] + np.array(xyz))
            meshes.append(box)
        return [trimesh.util.concatenate(meshes)], base

    return tile


def materials(stage, task, env):
    from pxr import Gf, Sdf, UsdGeom, UsdShade, Vt

    mesh = UsdGeom.Mesh.Get(stage, "/World/ground/terrain/mesh")
    xyz = np.asarray(mesh.GetPointsAttr().Get())
    tri = xyz[np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)]
    size = np.ptp(tri, axis=1)
    dx, dy, dz = size.T
    norm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    front = np.isclose(dy, SLAB, atol=1e-5) & np.isclose(dz, 0.15, atol=1e-5) & (abs(norm[:, 0]) > 0.001)
    front &= (norm[:, 0] > 0) == (tri[:, :, 2].mean(1) > 2.1)
    landing = np.isclose(dy, 2 * SLAB) & (norm[:, 0] < -1.0) & (dz > 2)
    masks = {
        "Faces": front | landing,
        "Treads": (norm[:, 2] > 0.1) & (dz < 1e-5) & (dy > 1) & (dx > 0.3) & (tri[:, :, 2].mean(1) >= -0.001),
    }
    n = int(masks["Faces"].sum())
    assert n == 28 * 2 * 16, n
    uv = np.zeros((*tri.shape[:2], 2), dtype=np.float32)
    kind = np.full(len(tri), "Stone", dtype="<U8")
    # Classify decorative boxes by their common 12-face topology, using box bounds, not face orientation.
    # Isaac Lab appends a partial border after the boxes from the 16 tiles.
    nbox = 16 * (56 + len(list(details(1))))
    boxes = tri[: nbox * 12].reshape(nbox, 36, 3)
    dims = np.ptp(boxes, axis=1)
    x, y, z = np.round(dims, 3).T
    for mask, name in [
        ((y <= 0.08) | (x <= 0.05), "Steel"),
        ((x > 4.1) & (z > 2.10), "Trim"),
        ((x > 6) & (z > 5), "Wall"),
        ((x > 4.1) & (z > 2.0) & (z < 2.04), "Wood"),
        ((x < 0.1) & (y > 3.4), "Trim"),
        ((y > 3.4) & (z > 3), "Wall"),
        ((z == 0.04) & (boxes[:, :, 2].mean(1) > 3), "Wood"),
    ]:
        kind[: nbox * 12][mask.repeat(12)] = name
    for name, mask in masks.items():
        kind[mask] = name
        pts = tri[mask][:, :, [1, 2 if name == "Faces" else 0]]
        st = (pts - pts.min(1, keepdims=True)) / np.ptp(pts, axis=1)[:, None].clip(0.001)
        if name == "Faces":
            st[:, :, 1] = (st[:, :, 1] - 1) * (dz[mask, None] / 0.15) + 1
        x0, y0, x1, y1 = PATCH[name]
        uv[mask] = ((x0, y0) + st * (x1 - x0, y1 - y0)) / (1280, 1706)
    UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.faceVarying).Set(
        Vt.Vec2fArray.FromNumpy(uv.reshape(-1, 2))
    )
    counts = {}
    for name in np.unique(kind).tolist():
        path = "/World/ground/Photo" + name
        mat = UsdShade.Material.Define(stage, path)
        shader = UsdShade.Shader.Define(stage, path + "/Surface")
        shader.CreateIdAttr("UsdPreviewSurface")
        color = shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f)
        shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.38 if name in ("Wood", "Steel") else 0.72)
        if name in masks:
            reader = UsdShade.Shader.Define(stage, path + "/UV")
            reader.CreateIdAttr("UsdPrimvarReader_float2")
            reader.CreateInput("varname", Sdf.ValueTypeNames.Token).Set("st")
            tex = UsdShade.Shader.Define(stage, path + "/Map")
            tex.CreateIdAttr("UsdUVTexture")
            tex.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath(str(task.WORKSPACE / "stair1.jpeg")))
            tex.CreateInput("wrapT", Sdf.ValueTypeNames.Token).Set("repeat")
            tex.CreateInput("st", Sdf.ValueTypeNames.Float2).ConnectToSource(reader.ConnectableAPI(), "result")
            color.ConnectToSource(tex.ConnectableAPI(), "rgb")
        else:
            color.Set(Gf.Vec3f(*COLORS[name]))
        mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
        indices = np.flatnonzero(kind == name).tolist()
        subset = UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).CreateMaterialBindSubset(name, indices)
        UsdShade.MaterialBindingAPI.Apply(subset.GetPrim()).Bind(mat)
        counts[name] = len(indices)
    assert all(counts.get(k, 0) > 0 for k in ("Treads", "Faces", "Steel", "Wood", "Wall", "Trim")), counts
    return dict(textured_riser_triangles=n, triangles=counts, landing=[1.75, 2 * SLAB], mirrored=True,
                rail_center_m=LANE / 2, clear_m=SLAB - HALF)
