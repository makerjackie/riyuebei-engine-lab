"""Bake small groups of visitors into the shared, static island.

Optional authoring pass. Input is an existing set of CC0 tevy.dev character
archives and their original images. No game, engine or animation runtime is
needed to assemble the posed meshes. Run directly for a read-only placement
audit, or call build(stage, source, add) from the shared dressing pipeline.
"""
from dataclasses import dataclass
import json
import math
from pathlib import Path
import struct

import numpy as np

KINDS = ("walker", "elder", "hiker")
PAVING = (129, 131, 133, 218, 220, 221)
MIN_EYE = 28.0
# Garment multipliers in sqrt-linear vertex colour. Preserve the original
# albedo texture for exposed skin, shoes and accessories.
CLOTH = np.array([
    [239, 183, 138], [139, 200, 214], [219, 223, 207], [158, 170, 224],
    [169, 214, 163], [239, 146, 125], [200, 166, 207], [251, 244, 230],
], dtype=np.float32)

# Anchor on the pavement and allow a small search for an unobstructed patch.
# Guests use metres relative to the group centre and degrees east of north,
# followed by role, action, clip fraction, standing height and coat colour.
GROUPS = (
    ("Portico east", 18.9, 73.1, 4.0, (
        (-.62, -.28, 107, "elder",  "talk",        .38, 1.73, 1),
        ( .67,  .20, 261, "walker", "idle",        .63, 1.65, 5),
    )),
    ("Ticket hall", 1.4, 77.1, 4.5, (
        (-.41,  .29,  18, "hiker",  "look_around", .19, 1.81, 0),
        ( .66, -.20, 354, "walker", "idle",        .28, 1.68, 3),
    )),
    ("Reading the roof", -12.4, 78.8, 5.2, (
        ( .00,  .00,  13, "elder",  "look_around", .62, 1.69, 6),
    )),
    ("After the show", -23.1, 88.6, 5.5, (
        (-.78, -.38, 130, "walker", "talk",        .31, 1.72, 7),
        ( .73, -.45, 246, "hiker",  "idle",        .77, 1.78, 1),
        ( .18,  .91, 332, "elder",  "idle",        .43, 1.75, 4),
    )),
    ("West arcade", -39.6, 79.3, 6.0, (
        (-.35, -.62, 145, "elder",  "idle",        .07, 1.66, 7),
        ( .38,  .61, 347, "hiker",  "talk",        .71, 1.82, 5),
    )),
    ("East forecourt", 38.3, 83.4, 5.0, (
        (-.74,  .08,  78, "hiker",  "talk",        .22, 1.77, 4),
        ( .68, -.14, 291, "walker", "idle",        .81, 1.67, 0),
    )),
    ("Garden overlook", -34.2, 104.4, 6.5, (
        (-.66, -.25,  25, "walker", "look_around", .73, 1.63, 1),
        ( .64,  .18,  54, "elder",  "idle",        .53, 1.78, 0),
    )),
    ("Arcade bend", 62.0, 96.4, 7.0, (
        ( .00,  .00, 319, "hiker",  "look_around", .46, 1.85, 3),
    )),
    ("By the shops", 81.5, 162.8, 9.0, (
        (-.19,  .69,  26, "walker", "talk",        .63, 1.66, 6),
        ( .28, -.65, 185, "elder",  "idle",        .91, 1.69, 2),
    )),
    ("Western sunset", -128.0, 54.0, 14.0, (
        (-.33, -.62, 297, "hiker",  "idle",        .11, 1.83, 7),
        ( .06,  .53, 286, "walker", "look_around", .39, 1.69, 4),
    )),
)


@dataclass
class Pose:
    kind: str
    vertices: np.ndarray
    normals: np.ndarray
    uv: np.ndarray
    rgb: np.ndarray
    faces: np.ndarray
    radius: float
    planted: float


class Costume:
    """One neutral mesh, two index lists and packed affine skinning frames."""

    def __init__(self, source, kind):
        self.kind = kind
        self.image = source / "Textures" / f"Person_{kind}.jpg"
        if not self.image.is_file():
            raise FileNotFoundError(self.image)
        buf = memoryview((source / "Visitors" / f"{kind}.bytes").read_bytes())
        size, = struct.unpack_from("<I", buf)
        meta = json.loads(bytes(buf[4:4 + size]))
        offset = 4 + size

        def take(dtype, *dims):
            nonlocal offset
            out = np.frombuffer(buf, dtype, math.prod(dims), offset).reshape(dims)
            offset += out.nbytes
            return out

        n, joints = meta["vertices"], meta["joints"]
        if meta["kind"] != kind or not 0 < n <= 65536:
            raise ValueError(f"invalid visitor header for {kind}")
        self.pos = take("<f4", n, 3)
        self.nrm = take("<f4", n, 3)
        self.uv = take("<u2", n, 2).astype("f") / 65535
        self.uv[:, 1] = 1 - self.uv[:, 1]
        self.bind = take("u1", n, 4)
        w = take("u1", n, 4).astype("f")
        if self.bind.max() >= joints or np.any(w.sum(axis=1) == 0):
            raise ValueError(f"invalid skin weights for {kind}")
        self.weights = w / w.sum(axis=1, keepdims=True)
        self.cloth = take("u1", n).astype("f") / 255
        self.lists = [take("<u2", meta[k] // 3, 3) for k in ("count", "distant")]
        if any(t.max() >= n for t in self.lists):
            raise ValueError(f"bad visitor indices for {kind}")
        self.clips = {c["key"]: c for c in meta["clips"]}
        frames = sum(c["count"] for c in meta["clips"])
        self.tape = take("<i2", frames, joints, 3, 4)
        if offset != len(buf):
            raise ValueError(f"unexpected visitor format for {kind}")
        self.starts = self.clip_offsets()
        reference, _ = self.skin(self.starts["idle"])
        self.height = np.ptp(reference[:, 1])
        if not 1.35 < self.height < 2.20:
            raise ValueError(f"check scale for {kind}: {self.height:.3f}m")

    def clip_offsets(self):
        # Some archives pack named takes in directory order, others in
        # source order. Only the talk / wave edit point differs. Prefer the
        # explicit base frame unless the directory order fits a harder cut.
        written = {}
        start = 0
        for name, row in self.clips.items():
            written[name] = start
            start += row["count"]
        indexed = {key: clip["base"] for key, clip in self.clips.items()}

        def edit_strength(layout):
            return sum(np.mean(np.abs(self.tape[i].astype("f") - self.tape[i - 1]))
                       for i in layout.values() if i)

        return max((indexed, written), key=edit_strength)

    def skin(self, frame):
        # Each 3x4 matrix already includes inverse bind and root scale.
        # Blend in model space before the single rigid turn into stage space.
        joints = self.tape[frame].astype("f") * .0001
        m = np.einsum("ij,ijkl->ikl", self.weights, joints[self.bind])
        pos = np.einsum("ijk,ik->ij", m[:, :, :3], self.pos) + m[:, :, 3]
        nrm = np.einsum("ijk,ik->ij", m[:, :, :3], self.nrm)
        nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-8)
        return pos, nrm

    def pose(self, bearing, action, fraction, height, colour, distant):
        frame = self.starts[action] + int(self.clips[action]["count"] * fraction)
        points, normals = self.skin(frame)
        # The authoring archive faces +Z. A half turn maps it to local
        # north (-Z) without reflecting handedness or inverting triangles.
        a = math.radians(bearing)
        c, s = math.cos(a), math.sin(a)
        turn = np.array([[-c, 0, -s], [0, 1, 0], [s, 0, -c]], dtype="f")
        points = points @ turn * (height / self.height)
        normals = normals @ turn
        faces = self.lists[int(distant)]
        used, remapped = np.unique(faces.ravel(), return_inverse=True)
        p = points[used]
        p[:, 1] -= p[:, 1].min()
        shoes = p[p[:, 1] < .105]
        p[:, (0, 2)] -= (np.min(shoes[:, (0, 2)], axis=0) + np.max(shoes[:, (0, 2)], axis=0)) * .5
        radius = float(np.linalg.norm(p[:, (0, 2)], axis=1).max()) + .055
        # Verify support on both sides of the pose's median foot axis.
        lateral = p[:, 0] * c + p[:, 2] * s
        gap = max(p[lateral < 0, 1].min(), p[lateral >= 0, 1].min())
        if gap > .045 or radius > .89 or not 1.45 < p[:, 1].max() < 2.0:
            raise ValueError(f"inspect {self.kind}/{action} frame {frame}: radius={radius:.3f}, gap={gap:.3f}")
        coat = self.cloth[used, None].copy()
        coat[p[:, 1] > height * .81] = 0
        rgb = 255 - coat * (255 - CLOTH[colour])
        rgb *= (.8 + .2 * np.clip(p[:, 1:2] / .18, 0, 1))
        return Pose(self.kind, p, normals[used], self.uv[used],
                    np.rint(rgb).astype("u1"), remapped.reshape(-1, 3), radius, float(gap))


def cross(a, b):
    """Scalar exterior product of vectors on the XZ plane."""
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def intersects_disk(triangles, point, r):
    """Both vertical wall segments and horizontal caps block a visitor."""
    if not len(triangles):
        return False
    a = triangles - point
    b = np.roll(a, -1, axis=1)
    edge = b - a
    turns = cross(a, b)
    wraps = (turns.min(axis=1) >= 0) | (turns.max(axis=1) <= 0)
    if np.any(wraps & (np.abs(turns.sum(axis=1)) > 1e-10)):
        return True
    den = np.maximum(np.sum(edge * edge, axis=-1), 1e-12)
    t = np.clip(-np.sum(a * edge, axis=-1) / den, 0, 1)
    closest = a + t[..., None] * edge
    return bool(np.any(np.sum(closest * closest, axis=-1) <= r * r))


class Patch:
    """Small, transient query around each intended pedestrian group."""

    def __init__(self, group):
        self.name, x, z, self.search, self.members = group
        self.at = np.array([x, z])
        self.extent = self.search + 2.4
        self.parts = []

    def prepare(self):
        if not self.parts:
            raise ValueError(f"no geometry around {self.name}")
        tris = np.concatenate([t for _, _, t in self.parts]).astype("d")
        tag = np.concatenate([np.full(len(t), mid) for mid, _, t in self.parts])
        self.traffic = np.concatenate([np.full(len(t), fx in (7, 10)) for _, fx, t in self.parts])
        self.parts.clear()
        self.xz = tris[:, :, (0, 2)]
        self.y = tris[:, :, 1]
        self.lo, self.hi = self.xz.min(axis=1), self.xz.max(axis=1)
        self.bottom = self.y.min(axis=1)
        self.top = self.y.max(axis=1)
        self.walk = np.isin(tag, PAVING) & (np.abs(self.top) < .24)
        self.walk &= np.abs(cross(self.xz[:, 1] - self.xz[:, 0], self.xz[:, 2] - self.xz[:, 0])) > 1e-8

    def ground(self, near, centre, footprint):
        # Cast vertical rays under the entire stance, including the toe and
        # heel extremes. Require nearly flat supported stone on both sides.
        floor = near & self.walk
        if not np.any(floor):
            return None
        tri, y = self.xz[floor], self.y[floor]
        a, b = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
        offset = centre + footprint[:, None] - tri[:, 0]
        det = cross(a, b)
        u, v = cross(offset, b) / det, cross(a, offset) / det
        inside = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1.000001)
        if not inside.any(axis=1).all():
            return None
        h = y[:, 0] + u * (y[:, 1] - y[:, 0]) + v * (y[:, 2] - y[:, 0])
        heights = np.where(inside, h, -np.inf).max(axis=1)
        if np.ptp(heights) > .006:
            return None
        return float(np.max(heights))

    def clear(self, point, pose):
        r = .21 if pose is None else max(.39, pose.radius)
        near = np.all((self.lo <= point + r) & (self.hi >= point - r), axis=1)
        shoe = np.array([[0., 0.], [.22, 0.], [-.22, 0.], [0., .22], [0., -.22]])
        if pose is not None:
            feet = pose.vertices[pose.vertices[:, 1] < .055][:, (0, 2)]
            shoe = np.vstack((shoe, feet[np.argmin(feet, axis=0)], feet[np.argmax(feet, axis=0)]))
        height = self.ground(near, point, shoe)
        if height is None:
            return None
        # Check every material, including glass, foliage cards and rails.
        blocking = near & (self.top > height + .012) & (self.bottom < height + 2.16)
        blocking |= near & self.traffic & (self.top > height - .055)
        if intersects_disk(self.xz[blocking], point, r):
            return None
        return height

    def candidates(self):
        # Search outwards without random state or a grid of identical offsets.
        for k in range(int((self.search / .33) ** 2) + 1):
            a = k * 2.39996322973
            yield self.at + math.sqrt(k) * .33 * np.array([math.cos(a), math.sin(a)])

    def settle(self, poses, eyes, occupied):
        for anchor in self.candidates():
            if any(np.linalg.norm(anchor - placed) < 4.3 for placed in occupied):
                continue
            if len(poses) > 1 and self.clear(anchor, None) is None:
                continue
            result = []
            for spec, pose in zip(self.members, poses):
                loc = anchor + spec[:2]
                if any(np.linalg.norm(loc - t[[0, 2]]) < p.radius + pose.radius for p, t, _ in result):
                    break
                y = self.clear(loc, pose)
                if y is None:
                    break
                # Check the exact point-to-cylinder distance in 3D. A high
                # aircraft can legitimately pass directly over the arcade.
                radial = np.linalg.norm(eyes[:, (0, 2)] - loc, axis=1) - pose.radius
                vertical = np.maximum(y - eyes[:, 1], eyes[:, 1] - y - pose.vertices[:, 1].max())
                distance = np.min(np.hypot(np.maximum(0, radial), np.maximum(0, vertical)))
                if distance < MIN_EYE:
                    break
                result.append((pose, np.array([loc[0], y, loc[1]], dtype="f"), distance))
            else:
                occupied.append(anchor)
                return result
        return []


def survey(stage):
    """Read nearby triangles once and retain only the small clearance queries."""
    from decoration import read_mesh

    patches = [Patch(group) for group in GROUPS]
    centres = np.asarray([area.at for area in patches])
    sizes = np.asarray([area.extent for area in patches])[:, None]
    low, high = centres - sizes, centres + sizes
    manifest = json.loads((stage / "scene.json").read_bytes())
    for mesh in manifest["meshes"]:
        mid = mesh["id"]
        if 4300 <= mid <= 4399 or mesh["indices"] == 0:
            continue
        vertices, indices = read_mesh(stage, mid)
        pos = vertices["p"]
        lo, hi = pos.min(axis=0), pos.max(axis=0)
        if lo[1] > 2.5 or hi[1] < -.35:
            continue
        active = np.flatnonzero(np.all((lo[[0, 2]] <= high) & (hi[[0, 2]] >= low), axis=1))
        if len(active) == 0:
            continue
        for offset in range(0, len(indices), 65536):
            tris = pos[indices[offset:offset + 65536]]
            a, b = tris.min(axis=1), tris.max(axis=1)
            near = (a[:, 1] < 2.5) & (b[:, 1] > -.35)
            for i in active:
                keep = near & (a[:, 0] < high[i, 0]) & (b[:, 0] > low[i, 0])
                keep &= (a[:, 2] < high[i, 1]) & (b[:, 2] > low[i, 1])
                if keep.any():
                    patches[i].parts.append((mid, mesh["fx"], tris[keep]))
    return patches


def build(stage, source, add):
    catalog = json.loads((stage / "shots.json").read_bytes())
    eyes = np.array([f["eye"] for take in catalog["shots"] for f in take["frames"]])
    cast = {name: Costume(source, name) for name in KINDS}
    accepted = []
    occupied = []
    for patch in survey(stage):
        if not patch.parts:
            print(f"Visitors: {patch.name} outside available stage")
            continue
        patch.prepare()
        # Choose the level once by world location. No camera-dependent LOD
        # swap, time-varying animation or view-facing billboard enters the pack.
        distant = patch.name in ("By the shops", "Western sunset")
        poses = [cast[actor].pose(az, motion, phase, h, dye, distant)
                 for _, _, az, actor, motion, phase, h, dye in patch.members]
        settled = patch.settle(poses, eyes, occupied)
        if settled:
            accepted.extend(settled)
            points = " ".join(f"{p.kind}({v[0]:.2f},{v[1]:.3f},{v[2]:.2f})" for p, v, _ in settled)
            print(f"Visitors: {patch.name}  {points}")
        else:
            print(f"Visitors: {patch.name} skipped, no safe group footprint")
    count = sum(len(m.faces) for m, _, _ in accepted)
    if len(accepted) < 14 or not 100000 <= count <= 160000:
        raise ValueError(f"review visitor placement: {len(accepted)} people, {count} triangles")
    print(f"Visitors: {len(accepted)} grounded, {count} triangles, "
          f"min eye clearance {min(d for _, _, d in accepted):.2f}m, "
          f"max sole offset {max(m.planted for m, _, _ in accepted) * 1000:.1f}mm")
    for i, name in enumerate(KINDS):
        group = [(p, place) for p, place, _ in accepted if p.kind == name]
        if not group:
            continue
        starts = np.cumsum([0] + [len(p.vertices) for p, _ in group[:-1]])
        faces = np.vstack([p.faces + base for (p, _), base in zip(group, starts)])
        add(4300 + i, f"Promenade {name}", np.vstack([p.vertices + place for p, place in group]),
            np.vstack([p.normals for p, _ in group]), np.vstack([p.uv for p, _ in group]),
            np.vstack([p.rgb for p, _ in group]), faces, tint="ffffff", fx=0, rough=.79, metal=0.,
            two=True, cast=True, texture=cast[name].image)


if __name__ == "__main__":
    import argparse

    def check(mid, label, positions, normals, uv, colours, faces, **material):
        if not (np.isfinite(positions).all() and np.isfinite(normals).all() and np.isfinite(uv).all()):
            raise ValueError(f"{label} has non-finite data")
        if not np.allclose(np.linalg.norm(normals, axis=1), 1, atol=.001):
            raise ValueError(f"{label} has degenerate normals")
        if faces.min() < 0 or faces.max() >= len(positions):
            raise ValueError(f"{label} has invalid indices")
        a, b, c = positions[faces].transpose((1, 0, 2))
        face = np.cross(b - a, c - a)
        outward = (face * normals[faces].mean(axis=1)).sum(axis=1)
        ratio = (outward > 0).mean()
        print(f"{mid} {label}: {len(faces)} triangles, {ratio:.2%} consistent normals, {material['texture'].name}")
        if ratio < .70:
            raise ValueError(f"check winding for {label}")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    build(args.stage, args.source, check)
