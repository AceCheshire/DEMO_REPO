"""Shared two-flight stair geometry and photo-based USD materials."""

from pathlib import Path

import numpy as np
import trimesh

TREAD_M = 0.315
WIDTH_M = 1.55
LOWER_LANDING_M = 4.0  # Conservative end of the operator's approximate 4–5 m estimate.
PASSIVE_BASE_HEIGHT_M = 0.052969455719  # Operator-selected minimum of the supplied raw CSV.
PASSIVE_RECORDED_POS_RAD = (
    -0.490658789873,
    1.09677815437,
    -2.71937608719,
    0.494652956724,
    1.08689808846,
    -2.72090196609,
    -0.48989585042,
    1.09872364998,
    -2.72013902664,
    0.477910071611,
    1.09834218025,
    -2.71746873856,
)
# Model initialization only: project the three out-of-limit ABAD readings; no encoder calibration is implied.
PASSIVE_POS_RAD = tuple(
    min(max(q, (-0.4887, -1.1519, -2.723)[i % 3]), (0.4887, 2.967, -0.602)[i % 3])
    for i, q in enumerate(PASSIVE_RECORDED_POS_RAD)
)
RISERS_M = (0.04, 0.07, 0.10, 0.13, 0.15)
NUM_RISERS = 14
FIRST_RISER_X = 0.0
LAST_RISER_X = FIRST_RISER_X + (NUM_RISERS - 1) * TREAD_M
REAR_EXTENT_M = 0.55
EDGE_CLEARANCE_M = 0.12
ODOMETRY_MARGIN_M = 0.08
REAR_CLEARANCE_M = REAR_EXTENT_M + EDGE_CLEARANCE_M + ODOMETRY_MARGIN_M
FINISH_X = LAST_RISER_X + REAR_CLEARANCE_M
UPPER_LANDING_M = 1.75
END_X = LAST_RISER_X + UPPER_LANDING_M  # End of the first landing, not the end of the mesh.
SECOND_FLIGHT_X = END_X
STAIR_END_X = SECOND_FLIGHT_X + NUM_RISERS * TREAD_M
RAIL_Y_M = WIDTH_M / 2 + 0.075
RAIL_WOOD_WIDTH_M = 0.08
RAIL_METAL_WIDTH_M = 0.038
PAYLOAD_SIZE_M = (0.24, 0.18, 0.10)
PAYLOAD_CENTER_M = (-0.03, 0.0, 0.143)


def stair_mesh(riser_m: float, lower_landing_m: float) -> trimesh.Trimesh:
    """Extrude a triangulated cross-section into one watertight collision mesh."""
    if not np.isfinite(lower_landing_m) or lower_landing_m <= REAR_CLEARANCE_M + 0.20:
        raise ValueError("Supply the measured lower landing length (>0.95 m for this spawn envelope)")
    if not np.isfinite(riser_m) or not 0 <= riser_m <= RISERS_M[-1]:
        raise ValueError("Riser height must be finite and between 0 and 0.15 m")
    edges = [start + i * TREAD_M for start in (FIRST_RISER_X, SECOND_FLIGHT_X) for i in range(NUM_RISERS)]
    start_x = FIRST_RISER_X - lower_landing_m
    vertices = [(start_x, -0.18), (start_x, 0.0)]
    faces = []
    left_bottom, left_top = 0, 1
    for step, right_x in enumerate([*edges, STAIR_END_X]):
        height = step * riser_m
        right_bottom = len(vertices)
        right_top = right_bottom + 1
        vertices.extend([(right_x, -0.18), (right_x, height)])
        faces.append((left_bottom, right_bottom, left_top))
        if step and riser_m:
            raised_left_top = len(vertices)
            vertices.append((edges[step - 1], height))
            faces.append((right_bottom, raised_left_top, left_top))
            left_top = raised_left_top
        faces.append((right_bottom, right_top, left_top))
        left_bottom, left_top = right_bottom, right_top
    mesh = trimesh.creation.extrude_triangulation(vertices, faces, WIDTH_M)
    # Local extrusion +Z becomes world -Y, and section +Y becomes world +Z.
    mesh.apply_transform(np.array([[1, 0, 0, 0], [0, 0, -1, WIDTH_M / 2], [0, 1, 0, 0], [0, 0, 0, 1]]))
    return trimesh.util.concatenate([mesh, *handrail_meshes(riser_m)])


def handrail_meshes(riser_m: float) -> list[trimesh.Trimesh]:
    """The rail is outside the clear 1.55 m width and is part of the PhysX collider."""
    meshes = []

    def beam(x0, z0, x1, z1, width, depth):
        dx, dz = x1 - x0, z1 - z0
        transform = trimesh.transformations.rotation_matrix(-np.arctan2(dz, dx), (0, 1, 0))
        transform[:3, 3] = ((x0 + x1) / 2, RAIL_Y_M, (z0 + z1) / 2)
        meshes.append(trimesh.creation.box((np.hypot(dx, dz), width, depth), transform=transform))

    first_top = NUM_RISERS * riser_m
    segments = (
        (FIRST_RISER_X, riser_m, LAST_RISER_X, first_top),
        (LAST_RISER_X, first_top, SECOND_FLIGHT_X, first_top + riser_m),
        (SECOND_FLIGHT_X, first_top + riser_m, STAIR_END_X - TREAD_M, 2 * first_top),
        (STAIR_END_X - TREAD_M, 2 * first_top, STAIR_END_X, 2 * first_top),
    )
    for i, (x0, z0, x1, z1) in enumerate(segments):
        beam(x0, z0 + 0.95, x1, z1 + 0.95, RAIL_WOOD_WIDTH_M, 0.06)
        for h in (0.28, 0.49, 0.70):
            beam(x0, z0 + h, x1, z1 + h, RAIL_METAL_WIDTH_M, 0.025)
        count = max(1, int(np.ceil((x1 - x0) / 1.0)))
        for f in np.linspace(0.0, 1.0, count + 1, endpoint=True)[int(i > 0):]:
            x, z = x0 + f * (x1 - x0), z0 + f * (z1 - z0)
            beam(x, z - 0.12, x, z + 0.95, RAIL_METAL_WIDTH_M, 0.045)
    return meshes


def apply_stair_materials(stage, path: str, photo: Path, column_centers, risers) -> dict:
    """Bind the original JPEG only on riser fronts using UVs that select a stone patch."""
    from pxr import Gf, Sdf, UsdGeom, UsdShade, Vt

    mesh = UsdGeom.Mesh.Get(stage, path)
    points = np.asarray(mesh.GetPointsAttr().Get())
    faces = np.asarray(mesh.GetFaceVertexIndicesAttr().Get()).reshape(-1, 3)
    triangles = points[faces]
    normal = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    dy = triangles[:, :, 1].mean(axis=1)
    centers = np.asarray(column_centers)
    local_y = dy - centers[np.abs(dy[:, None] - centers).argmin(axis=1)]
    dz = np.ptp(triangles[:, :, 2], axis=1)
    riser = (
        (normal[:, 0] < -1e-6) & (np.abs(normal[:, 1:]).max(axis=1) < 1e-6)
        & (np.abs(local_y) <= WIDTH_M / 2) & (triangles[:, :, 2].max(axis=1) > 0)
        & np.isclose(dz[:, None], [h for h in risers if h > 0], atol=1e-5).any(axis=1)
    )
    rail = np.abs(local_y - RAIL_Y_M) < RAIL_WOOD_WIDTH_M / 2 + 1e-5
    local_y_corners = triangles[:, :, 1] - dy[:, None] + local_y[:, None]
    wood = rail & (np.abs(local_y_corners - RAIL_Y_M).max(axis=1) > RAIL_METAL_WIDTH_M / 2 + 0.005)
    parent = path.rsplit("/", 1)[0]

    def surface(name, color, roughness, metallic=0.0):
        mat = UsdShade.Material.Define(stage, f"{parent}/{name}")
        shader = UsdShade.Shader.Define(stage, f"{parent}/{name}/Surface")
        shader.CreateIdAttr("UsdPreviewSurface")
        shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*color))
        shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(roughness)
        shader.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(metallic)
        mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
        return mat, shader

    stone, shader = surface("PhotoRisers", (0.43, 0.40, 0.37), 0.9)
    reader = UsdShade.Shader.Define(stage, f"{parent}/PhotoRisers/ReadUV")
    reader.CreateIdAttr("UsdPrimvarReader_float2")
    reader.CreateInput("varname", Sdf.ValueTypeNames.Token).Set("st")
    texture = UsdShade.Shader.Define(stage, f"{parent}/PhotoRisers/StairJPEG")
    texture.CreateIdAttr("UsdUVTexture")
    texture.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath(str(photo)))
    texture.CreateInput("sourceColorSpace", Sdf.ValueTypeNames.Token).Set("sRGB")
    texture.CreateInput("st", Sdf.ValueTypeNames.Float2).ConnectToSource(reader.ConnectableAPI(), "result")
    shader.GetInput("diffuseColor").ConnectToSource(texture.ConnectableAPI(), "rgb")

    # The unobstructed lower foreground riser in stair1.jpeg (1280 × 1706).
    u = (280 + (local_y_corners / WIDTH_M + 0.5).clip(0, 1) * 690) / 1280
    v = 1 - (1623 - (triangles[:, :, 2] - triangles[:, :, 2].min(axis=1)[:, None])
             / np.maximum(dz[:, None], 1e-6) * 72) / 1706
    uv = np.stack((u, v), axis=2).reshape(-1, 2).astype(np.float32)
    UsdGeom.PrimvarsAPI(mesh).CreatePrimvar(
        "st", Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.faceVarying
    ).Set(Vt.Vec2fArray.FromNumpy(uv))
    metal, _ = surface("RailMetal", (0.19, 0.20, 0.21), 0.45, 0.45)
    top, _ = surface("HandrailGrip", (0.11, 0.061, 0.038), 0.35)
    finish = UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim())
    for mat, mask in ((stone, riser), (metal, rail & ~wood), (top, wood)):
        indices = np.flatnonzero(mask).tolist()
        if indices:
            subset = finish.CreateMaterialBindSubset(mat.GetPrim().GetName(), indices, UsdGeom.Tokens.face)
            UsdShade.MaterialBindingAPI.Apply(subset.GetPrim()).Bind(mat)
    return {"textured_riser_triangles": int(riser.sum()), "rail_triangles": int(rail.sum())}

