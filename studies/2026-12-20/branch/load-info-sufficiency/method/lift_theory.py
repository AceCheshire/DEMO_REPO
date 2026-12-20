"""First-unloading test. Signed necessary conditions and independent force witnesses at rest.

A common decision here specifies the first unloaded foot. Each hidden state may use a
different continuous reaction at the other feet. Failure even with that freedom is
stronger than failure of one feedback controller. No restriction on future gait choice.
"""

import argparse
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import numpy as np
from scipy.linalg import expm
from scipy.optimize import brentq, linprog, root
from scipy.spatial.transform import Rotation

HERE = Path(__file__).resolve().parent
WS = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "A_load"))
import bottle  # noqa: E402

NAMES = ("FR", "FL", "RR", "RL")
GRAV = np.array([0.0, 0.0, -9.81])
SPEC = bottle.parameters(0.40, capacity=2.0, radius=0.065, dry=0.15)
W0 = 2 * np.pi * SPEC["hz"]
M = SPEC["modal_kg"]
K, C = SPEC["k"], SPEC["c"]
URDF = WS / "model/edu_description/urdf/edu.urdf"
ROBOT = ET.parse(URDF)
MU = 0.80
RADIUS = 0.0357  # nominal vertical contact offset checked against the supplied foot meshes
AXES = np.eye(3)


def xyz(e):
    return np.fromstring(e.get("xyz"), sep=" ")


def inv(f, p, R):
    r = (f - p) @ R
    off = np.array([-0.097399, 0.097412, -0.09740, 0.097412])
    x, y, z = (r - np.array([[i * 0.17449, j * 0.062, 0] for i in [1, -1] for j in [-1, 1]])).T
    d = np.sqrt(y**2 + z**2 - off**2)
    a = np.arctan2(z, y) - np.arctan2(-d, off)
    k = -np.arccos((x**2 + d**2 - 0.2**2 - 0.21366**2) / (0.4 * 0.21366))
    h = np.arctan2(-x, d) - np.arctan2(0.21366 * np.sin(k), 0.2 + 0.21366 * np.cos(k))
    return np.stack((a, h, k), axis=1)


def skew(x):
    return np.cross(x, AXES).T


class Stance:
    def __init__(self, p, R, q, contacts=None):
        self.p, self.R, self.q = np.array(p), R, np.array(q).reshape(4, 3)
        com, mass, centers, joints, axes, bounds = [], [], [], [], [], []

        def add(name, x, mat):
            e = ROBOT.find(f"./link[@name='{name}']/inertial")
            mass.append(float(e.find("mass").get("value")))
            com.append(x + mat @ xyz(e.find("origin")))

        add("BASE_LINK", p, R)
        for i, leg in enumerate(NAMES):
            x, mat = np.array(p), R.copy()
            for j, label in enumerate(["ABAD", "HIP", "KNEE", "FOOT"]):
                joint = ROBOT.find(f"./joint[@name='{leg}_{label}_JOINT']")
                x = x + mat @ xyz(joint.find("origin"))
                if j < 3:
                    axis = xyz(joint.find("axis"))
                    joints.append(x)
                    axes.append(mat @ axis)
                    bounds.append([float(joint.find("limit").get(s)) for s in ("lower", "upper")])
                    mat = mat @ Rotation.from_rotvec(self.q[i, j] * axis).as_matrix()
                add(joint.find("child").get("link"), x, mat)
            centers.append(x)
        self.centers = np.array(centers)
        self.contacts = self.centers - [0, 0, RADIUS] if contacts is None else contacts
        self.mass, self.com = np.array(mass), np.array(com)
        self.normal = R[:, 2]
        self.lateral = R[:, 1]
        self.mode_origin = p + self.normal * (bottle.BASE + SPEC["modal_z"])
        self.q_eq = R.T @ GRAV / W0**2
        self.q_eq[2] = 0
        self.bottle_cg = p + self.normal * (bottle.BASE + SPEC["fixed_z"])
        self.center = self.contacts.mean(0)
        self.jac = np.zeros((12, 12))
        self.weight = np.zeros(12)
        self.bounds = np.array(bounds)
        for a, (j, u) in enumerate(zip(joints, axes)):
            i = a // 3
            self.jac[a, i * 3 : i * 3 + 3] = np.cross(u, self.contacts[i] - j)
            idx = 1 + 4 * i + a % 3
            end = 1 + 4 * (i + 1)
            self.weight[a] = (np.cross(u, self.com[idx:end] - j) @ GRAV) @ self.mass[idx:end]
        # Each remaining triple has an edge which is a diagonal of the original quadrangle.
        line = []
        for i in range(4):
            a, b = sorted({0, 1, 2, 3} - {i, 3 - i})
            origin = self.contacts[a]
            unit = self.contacts[b] - origin
            unit /= np.linalg.norm(unit)
            cross = np.cross(unit, self.contacts[3 - i] - origin)
            sign = np.sign(cross[2])
            line.append([*np.cross(self.center - origin, sign * unit) * -1, *(sign * unit)])
        self.line = np.array(line)
        self.min_arm = np.array(
            [self.line[i] @ np.vstack([AXES, skew(self.contacts[3 - i] - self.center)]) for i in range(4)]
        )

    def wrench(self, q=0.0, v=0.0):
        # External force and moment on D1 plus the fixed part, if the carrier is instantaneously still.
        mpos = self.mode_origin + self.R @ self.q_eq + q * self.lateral
        load = M * GRAV + self.lateral * (K * q + C * v)
        f = self.mass[:, None] * GRAV
        dry = SPEC["fixed_kg"] * GRAV
        torque = np.sum(np.cross(self.com - self.center, f), 0)
        torque += np.cross(self.bottle_cg - self.center, dry) + np.cross(mpos - self.center, load)
        return np.r_[f.sum(0) + dry + load, torque]

    def harmonic(self, amplitude=0.020):
        e = self.wrench()
        dc = -self.line @ e
        cos = -self.line @ (self.wrench(amplitude) - e)
        sin = -self.line @ (self.wrench(0, -amplitude * W0) - e)
        r = np.hypot(cos, sin)
        arm = self.min_arm[:, 2] - MU * np.linalg.norm(self.min_arm[:, :2], axis=1)
        assert min(arm) > 0
        return dict(
            dc=dc,
            cos=cos,
            sin=sin,
            radius=r,
            worst=dc - r,
            arm=arm,
            critical=max(0.0, -np.max(dc - r)),
            witness=(np.arctan2(sin, cos) + np.pi) % (2 * np.pi),
        )

    def forces(self, skip, q=0.0, v=0.0, mu=MU, min_load=0.0, motors=True, align=False):
        # 12-sided inscribed friction cone. Witnesses apply to the full Coulomb cone as well.
        A = np.vstack([np.tile(AXES, 4), np.hstack([skew(p - self.center) for p in self.contacts])])
        b = -self.wrench(q, v)
        t = np.arange(12) * np.pi / 6
        if align:
            assert skip >= 0
            # Put one vertex at the extremal friction ray of the non-diagonal support.
            u = -self.min_arm[skip, :2]
            t += np.arctan2(u[1], u[0]) + np.pi / 12
        cone = np.stack([np.cos(t), np.sin(t), t * 0 - np.cos(np.pi / 12) * mu], axis=1)
        G = np.kron(np.eye(4), cone)
        h = np.zeros(len(G))
        if motors:
            lo, hi = np.clip(20 * (self.bounds - self.q.reshape(-1, 1)), -33.5, 33.5).T
            G = np.vstack([G, -self.jac, self.jac])
            h = np.r_[h, hi + self.weight, -lo - self.weight]
        G = np.column_stack([G, np.zeros(len(G))])
        bounds = []
        for i in range(4):
            if i == skip:
                bounds += [(0.0, 0.0)] * 3
                continue
            g = np.zeros(13)
            g[12], g[3 * i + 2] = 1.0, -1.0
            bounds += [(None, None)] * 2 + [(0.0, None)]
            G, h = np.vstack([G, g]), np.r_[h, 0.0]
        result = linprog(
            np.r_[np.zeros(12), -1],
            G,
            h,
            np.column_stack([A, np.zeros(6)]),
            b,
            bounds + [(min_load, None)],
            method="highs",
        )
        if not result.success:
            if result.status != 2:
                raise ValueError(result.message)
            return None
        f = result.x[:12]
        tau = -self.jac @ f - self.weight
        err = abs(A @ f - b).max()
        assert err < 1e-6 and (G @ result.x - h).max() < 1e-6
        return dict(
            force=f.reshape(4, 3), tau=tau, min_load=result.x[-1], residual=err, target=self.q.reshape(-1) + tau / 20
        )


def pose(bias=(0.0, 0.0), level=6, height=0.302, pitch=0.36, width=0.175, depth=0.12, rise=0.15):
    level = np.array([1, 1, 0, 0]) + level
    xyz = np.stack(
        [(level - 1) * 0.315 + depth, np.array([-1, 1, -1, 1]) * width, np.clip(level, 0, 14) * rise + RADIUS], axis=1
    )
    p = xyz.mean(0) + [*bias, height]
    R = Rotation.from_euler("y", -pitch * (xyz[0, 2] - xyz[2, 2]) / 0.15).as_matrix()
    d = Stance(p, R, inv(xyz, p, R))
    assert np.max(np.abs(d.centers - xyz)) < 1e-8
    return d


def balanced(**options):
    sol = root(lambda b: pose(b, **options).harmonic()["dc"][:2], [0.0, 0.0])
    assert sol.success and max(abs(sol.fun)) < 1e-7
    return sol.x, pose(sol.x, **options)


def observation_radius(row, observations, error, amplitude):
    """Exact support function of a disc clipped by measurement strips, in two dimensions."""
    unit = row / np.linalg.norm(row)
    candidates = [amplitude * unit, unit * 0]
    planes = np.vstack([observations, -observations])
    for i, n in enumerate(planes):
        center = error * n / (n @ n)
        r2 = amplitude**2 - center @ center
        if r2 >= -1e-14:
            t = np.sqrt(max(0.0, r2)) * np.array([-n[1], n[0]]) / np.linalg.norm(n)
            candidates.extend([center + t, center - t])
        for other in planes[:i]:
            B = np.array([n, other])
            if abs(np.linalg.det(B)) > 1e-10:
                candidates.append(np.linalg.solve(B, [error, error]))
    points = np.array(candidates)
    inside = np.linalg.norm(points, axis=1) <= amplitude + 1e-10
    inside &= (points @ planes.T <= error + 1e-10).all(1)
    best = np.argmax(np.where(inside, points @ row, -np.inf))
    assert inside[best]
    return float(row @ points[best]), points[best]


def uncertainty(d, amplitude, samples, bound, interval=0.020, latency=0.0):
    # State coordinates (q, v/omega) at the beginning of the observation history.
    A = np.array([[0, W0], [-W0, -C / M]])
    t = max(0, samples - 1) * interval + latency
    response = d.harmonic(1.0)
    a = np.array([response["cos"][0], -response["sin"][0]])
    row = a @ expm(A * t)
    observations = np.array([np.array([K, C * W0]) @ expm(A * (i * interval)) for i in range(samples)]).reshape(-1, 2)
    rho, vector = observation_radius(row, observations, bound, amplitude)
    return dict(
        samples=samples,
        noise_N=bound,
        interval=interval,
        latency=latency,
        duration=t,
        no_sensor_Nm=amplitude * np.linalg.norm(row),
        unresolved_Nm=rho,
        half_difference_m=vector,
        measurements_N=observations @ vector,
        row=row,
        O=observations,
    )


def enclosure(d, skip, radius, sides=16):
    # The circumscribed regular polygon contains the whole admissible disk.  The
    # required wrench is affine. Convex combinations of witnesses prove inclusion.
    angles = (np.arange(sides) + 0.5) * (2 * np.pi / sides)
    scale = radius / np.cos(np.pi / sides)
    cert = [d.forces(skip, scale * np.cos(t), scale * W0 * np.sin(t)) for t in angles]
    if not all(cert):
        return None
    return dict(
        min_force=min(x["min_load"] for x in cert),
        max_tau=max(abs(x["tau"]).max() for x in cert),
        residual=max(x["residual"] for x in cert),
        witnesses=cert,
    )


def record_model(d, amplitude=0.020):
    coeff = d.harmonic(amplitude)
    # Equality check of the affine calculation, independent wrench arithmetic for the skipped foot.
    for t in np.linspace(0.0, np.pi * 2, 53):
        w = d.wrench(amplitude * np.cos(t), -amplitude * W0 * np.sin(t))
        prediction = coeff["dc"] + coeff["cos"] * np.cos(t) + coeff["sin"] * np.sin(t)
        assert np.max(abs(prediction + d.line @ w)) < 1e-10
    for i in range(4):
        for j in range(4):
            if j != 3 - i and j != i:
                assert abs(d.line[i] @ np.vstack([AXES, skew(d.contacts[j] - d.center)])).max() < 1e-10
    return dict(
        q=d.q,
        p=d.p,
        R=d.R,
        points=d.contacts,
        q_eq=d.q_eq,
        coeff=coeff,
        model_id="D1_EDU",
        mass=d.mass.sum(),
        equilibrium_nm=d.line @ d.wrench(),
    )


def analysis():
    b, d = balanced()
    amplitude = 0.020
    nominal = record_model(d)
    assert min(d.q.ravel() - d.bounds[:, 0]) > 0 and min(d.bounds[:, 1] - d.q.ravel()) > 0
    assert abs(d.mass.sum() - 15.18616174) < 0.00001
    phase = d.harmonic(amplitude)
    assert np.ptp(phase["radius"]) < 1e-10
    assert np.allclose(phase["cos"], phase["cos"][0] * np.array([1.0, -1.0, 1.0, -1.0]))
    assert np.allclose(phase["sin"], phase["sin"][0] * np.array([1.0, -1.0, 1.0, -1.0]))
    pairs = []
    for amp in [0.0, 0.005, 0.010, 0.015, 0.020, 0.025, 0.030, 0.035, 0.038]:
        witness = [[d.forces(i, s * amp) for i in range(4)] for s in (-1, 1)]
        if amp:
            assert [[w is not None for w in h] for h in witness] == [
                [False, True, False, True],
                [True, False, True, False],
            ]
        radius = d.harmonic(amp)["critical"]
        shift = brentq(lambda off: max(pose(b + [0.0, off]).harmonic(amp)["worst"]), 0.0, 0.035) if amp else 0.0
        pairs.append(
            dict(
                amp=amp,
                witness=witness,
                radius=radius,
                shift=shift,
                min_load=min(w["min_load"] for row in witness for w in row if w),
            )
        )
    shifts = []
    for j in [0, 2, 4, 6, 7, 8, 10, 12, 15, 20, 25]:
        m = pose(b + [0.0, j / 1000])
        robust = m.harmonic(amplitude)["worst"]
        outer = enclosure(m, 0, amplitude) if j >= 6 else None
        shifts.append(dict(mm=j, worst=robust, min_N=None if outer is None else outer["min_force"]))
    robust = enclosure(pose(b + [0.0, 0.020]), 0, amplitude)
    assert robust["min_force"] > 5
    floor = enclosure(d, -1, amplitude)
    assert floor["min_force"] > 5
    table = [
        uncertainty(d, amplitude, k, eps)
        for k in [0, 1, 2, 3, 6, 11, 21]
        for eps in [0.0, 0.02, 0.10, 0.25, 0.5, 1.0, 2.0]
    ]
    assert uncertainty(d, amplitude, 2, 0.0)["unresolved_Nm"] < 1e-8
    # Independent dense angular sweep as an implementation check only.
    direction = np.linspace(0.0, 2 * np.pi, 131073)
    vec = np.stack([np.cos(direction), np.sin(direction)])
    for row in table:
        scale = np.full(len(direction), amplitude)
        if row["samples"]:
            if row["noise_N"] == 0:
                continue
            scale = np.minimum(scale, row["noise_N"] / np.maximum(abs(row["O"] @ vec).max(0), 1e-14))
        delta = row["unresolved_Nm"] - (row["row"] @ vec * scale).max()
        assert -0.0000001 < delta < 0.0001, delta
    sample = [
        uncertainty(d, amplitude, 2, 0.10, interval=i)
        for i in [0.0025, 0.005, 0.010, 0.020, 0.05, 0.08, np.pi / (W0 * np.sqrt(1 - bottle.ZETA**2))]
    ]
    # Static contact-location ambiguity. Nonvertical forces are allowed.
    weight = -d.wrench()[2]
    r_crit = nominal["coeff"]["critical"] / (weight * np.hypot(1.0, MU))
    # Observing the correct sign of the required moment suffices for the point-contact sign test.
    # In a split disk the separating line goes through the origin. Test a circumscribed
    # polygon for each half, with both neutral endpoints included (allow degenerate contacts).
    c, s = phase["cos"][0], phase["sin"][0]
    theta = np.arctan2(s, c)
    halves = []
    for foot, mid in [(0, theta), (1, theta + np.pi)]:
        points = np.linspace(mid - np.pi / 2, mid + np.pi / 2, 17)
        vertices = np.stack([np.cos(points), -np.sin(points)], 1) * amplitude
        # Consecutive tangent-line intersections, plus diameter endpoints.
        corners = (vertices[:-1] + vertices[1:]) / (2 * np.cos(np.pi / 32) ** 2)
        v = np.vstack([vertices[:1], corners, vertices[-1:]])
        cert = [d.forces(foot, a, W0 * u) for a, u in v]
        assert all(cert)
        halves.append(dict(foot=foot, state=v, certificates=cert))
    return dict(
        nominal=nominal,
        bias=b,
        pairs=pairs,
        shifts=shifts,
        four_feet=floor,
        shifted_20mm=robust,
        split_halves=halves,
        histories=table,
        spacing=sample,
        contact_radius_m=r_crit,
        gravity_N=weight,
        spec=SPEC,
        amplitude=amplitude,
        friction=MU,
        deployment_ready=False,
    )


def sensitivity():
    b, d = balanced()
    grid = np.arange(-20.0, 20.5, 1.0)
    records = []
    for y in grid:
        row = []
        for x in grid:
            obj = pose(b + [x / 1000, y / 1000])
            h = obj.harmonic(0.020)
            row.append(np.r_[h["dc"][:2], h["cos"][:2], h["sin"][:2]])
        records.append(row)
    data = np.stack(records)
    # Opposite choices have equal coefficients with reversed signs.
    region = []
    for amp in [0.005, 0.010, 0.015, 0.020, 0.025, 0.030, 0.035]:
        radius = np.hypot(data[:, :, 2:4], data[:, :, 4:6]) * amp / 0.020
        margin = (radius - abs(data[:, :, :2])).min(2)
        region.append(
            dict(
                amplitude=amp,
                grid=int((margin > 1e-8).sum()),
                n=margin.size,
                allowance_025=int((margin > 0.25).sum()),
                allowance_050=int((margin > 0.50).sum()),
            )
        )
    source = []
    for rise in [0.0, 0.05, 0.10, 0.15]:
        for width in [0.16, 0.175, 0.19]:
            b0, obj = balanced(rise=rise, width=width)
            phase = obj.harmonic(0.020)
            arm = phase["arm"].min()
            witness = obj.forces(0, 0.020)
            source.append(
                dict(
                    rise=rise,
                    width=width,
                    bias=b0,
                    critical=phase["critical"],
                    arm=arm,
                    margin_N=witness["min_load"],
                    max_tau=abs(witness["tau"]).max(),
                )
            )
    positive = []
    for amp in [0.02, 0.03]:
        h = d.harmonic(amp)
        # An absolute bound for every Coulomb cone reaction under ideal point contacts.
        upper = h["cos"][0] / h["arm"][0]
        at = d.forces(0, amp)
        assert at["min_load"] < upper
        cutoff = brentq(lambda dy: pose(b + [0.0, dy]).harmonic(amp)["worst"][0] - 5 * h["arm"][0], 0.0, 0.03)
        common = enclosure(pose(b + [0.0, 0.020]), 0, amp)
        assert common["min_force"] > 5
        positive.append(
            dict(amp=amp, min_N=at["min_load"], upper_N=upper, shift_lower_m=cutoff, shifted_enclosure=common)
        )
    spacing = [
        uncertainty(d, 0.020, k, e, latency=t)
        for k in [1, 2, 6]
        for e in [0.0, 0.1, 0.5]
        for t in [0.0, 0.02, 0.04, 0.08, 0.12, 0.16]
    ]
    return dict(
        axis_mm=grid,
        coefficients=data,
        prevalence=region,
        poses=source,
        nominal=positive,
        spacing=spacing,
        deployment_ready=False,
    )


def plain(obj):
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return obj.item()


FLOW = np.array([[0.0, W0], [-W0, -C / M]])
HALF_PERIOD = np.pi / np.sqrt(W0**2 - (C / (2 * M)) ** 2)


def interval(d, duration, amplitude=0.030, foot=0):
    """Best possible minimum projected support moment over an entire fixed-stance interval."""
    h = d.harmonic(1.0)
    a = np.array([h["cos"][foot], -h["sin"][foot]])
    b = a @ expm(FLOW * duration)
    u = b - a
    t = np.clip(-(a @ u) / (u @ u), 0, 1) if duration else 0.0
    normal = a + t * u
    norm = np.linalg.norm(normal)
    unit = normal / max(norm, 1e-15)
    margin = amplitude * norm if duration < HALF_PERIOD else 0.0
    impulse = a @ np.linalg.solve(FLOW, expm(FLOW * duration) - np.eye(2))
    lower = amplitude * np.linalg.norm(impulse)
    return dict(
        seconds=duration,
        amplitude=amplitude,
        margin_Nm=margin,
        maximum_minimum_N=margin / h["arm"][foot],
        optimal_m=unit * amplitude,
        phase_deg=np.degrees(np.arctan2(-unit[1], unit[0])),
        impulse_bound_Nms=lower,
        endpoints=np.stack([a, b]),
        fraction=t,
        normal=normal,
        critical_amplitude_m=(5 * h["arm"][foot] / norm if duration < HALF_PERIOD else None),
    )


def cap_certificate(d, foot, amplitude, force, sides=32):
    # A circumscribed regular polygon intersected with the necessary half-space.
    # Its corner witnesses prove the entire included cap by linearity and convexity.
    h = d.harmonic(1.0)
    row = np.array([h["cos"][foot], -h["sin"][foot]])
    rhs = force * h["arm"][foot] - h["dc"][foot]
    a = (np.arange(sides) + 0.5) * 2 * np.pi / sides
    ring = np.stack([np.cos(a), np.sin(a)], 1) * amplitude / np.cos(np.pi / sides)
    poly = []
    for p, r in zip(ring, np.roll(ring, -1, axis=0), strict=True):
        dp, dr = row @ p - rhs, row @ r - rhs
        if dp >= 0:
            poly.append(p)
        if min(dp, dr) < 0 < max(dp, dr):
            poly.append(p + dp / (dp - dr) * (r - p))
    assert len(poly) > 2
    witnesses = [d.forces(foot, u, W0 * v, align=True) for u, v in poly]
    assert all(witnesses)
    error, torque, cone, drive = [], [], [], []
    for (q, v), w in zip(poly, witnesses, strict=True):
        f = w["force"]
        # Independent recomputation from positions, with no LP matrices reused.
        net = np.r_[f.sum(0), np.cross(d.contacts - d.center, f).sum(0)] + d.wrench(q, W0 * v)
        error.append(abs(net).max())
        cone.append((np.linalg.norm(f[:, :2], axis=1) - MU * f[:, 2]).max())
        torque.append(abs(w["tau"]).max())
        drive.append(min((w["target"] - d.bounds[:, 0]).min(), (d.bounds[:, 1] - w["target"]).min()))
        assert np.all(abs(f[foot]) < 1e-8)
        assert min(np.delete(f[:, 2], foot)) >= force - 1e-7
    assert max(error) < 1e-7 and max(cone) < 1e-7 and max(torque) <= 33.5 and min(drive) >= -1e-7
    return dict(
        foot=foot,
        row=row,
        rhs=rhs,
        vertices=poly,
        lp=witnesses,
        max_residual=max(error),
        max_torque=max(torque),
        max_cone_excess=max(cone),
        min_position_margin=min(drive),
    )


def finite_time():
    _, d = balanced()
    phase = d.harmonic(0.030)
    assert np.ptp(phase["arm"]) < 1e-10 and abs(phase["dc"]).max() < 1e-10
    proof = [cap_certificate(d, i, 0.030, 5.0) for i in range(4)]
    tstar = brentq(lambda t: interval(d, t)["maximum_minimum_N"] - 5.0, 0.0, HALF_PERIOD, xtol=1e-13)
    record = interval(d, tstar)
    # Independent endpoint and energy checks on the analytic maximizer.
    interval_rows = [interval(d, t / 1000) for t in range(0, 201, 2)]
    test = [interval(d, 0.080), record, interval(d, 0.100)]
    for row in test:
        traj = np.array([expm(FLOW * t) @ row["optimal_m"] for t in np.linspace(0.0, row["seconds"], 301)])
        actual = traj @ row["endpoints"][0]
        assert np.linalg.norm(traj, axis=1).max() <= 0.03000000001
        assert abs(actual.min() - row["margin_Nm"]) < 1e-8
    assert test[0]["maximum_minimum_N"] > 5 > test[2]["maximum_minimum_N"]
    # The two opposite initial states need disjoint sets of foot choices.
    fixed = test[0]["optimal_m"]
    twins = []
    for sign in [-1, 1]:
        initial = sign * fixed
        times = np.arange(0.0, 0.081, 0.005)
        z = np.array([expm(FLOW * t) @ initial for t in times])
        S = np.stack([p["row"] for p in proof]) @ z.T
        independent = [int(i) for i in np.flatnonzero(S.min(1) >= 5 * phase["arm"])]
        witnesses = [d.forces(independent[0], q, W0 * v, align=True) for q, v in z]
        assert min(w["min_load"] for w in witnesses) > 5.0
        twins.append(dict(state=initial, feet=independent, trajectory=z, support_Nm=S, witnesses=witnesses))
    assert set(twins[0]["feet"]).isdisjoint(twins[1]["feet"])
    return dict(
        half_period=HALF_PERIOD,
        critical_duration=record,
        sweep=interval_rows,
        force_N=5.0,
        time_cases=test,
        support_caps=proof,
        opposite=twins,
        deployment_ready=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="New subdirectory of runs for the analytic certificates")
    parser.add_argument("--field", action="store_true", help="Run the sensitivity and geometry sweep")
    parser.add_argument("--duration", action="store_true", help="Record the finite-duration proof and LP vertices")
    args = parser.parse_args()
    raw = analysis()
    print("Exclusion thresholds (N m, COP uncertainty m)", raw["nominal"]["coeff"]["critical"], raw["contact_radius_m"])
    print("Lateral shift bound (m)", raw["pairs"][4]["shift"])
    print("Worst load for 20 mm shift", raw["shifted_20mm"]["min_force"])
    print([(r["samples"], round(r["unresolved_Nm"], 6)) for r in raw["histories"] if r["noise_N"] == 0.10])
    if args.output:
        assert args.output.replace("-", "").isalnum()
        folder = HERE / "runs" / args.output
        folder.mkdir()
        (folder / "certificate.json").write_text(json.dumps(raw, default=plain, indent=2, allow_nan=False))
        if args.field:
            curves = sensitivity()
            (folder / "sensitivity.json").write_text(json.dumps(curves, default=plain, allow_nan=False))
        if args.duration:
            duration = finite_time()
            (folder / "duration.json").write_text(json.dumps(duration, default=plain, allow_nan=False))
