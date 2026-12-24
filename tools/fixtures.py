# SPDX-License-Identifier: MIT
"""Static theatre fittings fitted to the v1 survey, in metres.

Everything here is generated from the final, right-handed island geometry.
The design approximates how the joints and lighting could be built. It is not
a claim to describe the electrical installation of the real building.
"""

import numpy as np

from decoration import read_mesh


UP = np.array([0.0, 1.0, 0.0])
WARM = (2.47, 1.87, 1.22)
PEARL = (1.68, 1.57, 1.30)
PROFILE = (1.62, 1.29, 0.94)
AMBER = (1.36, 0.89, 0.48)


def _length(v):
    return np.linalg.norm(v, axis=-1)


def _direction(v):
    length = _length(v)
    if np.any(length < 1e-7):
        raise ValueError("Zero-length architectural axis")
    return v / length[..., None]


def _dot(a, b):
    return np.sum(a * b, axis=-1, keepdims=True)


def _skin(stage, key):
    v, tri = read_mesh(stage, key)
    return v["p"].astype(float), v["n"].astype(float), v["uv"], tri


def _charts(stage, key):
    """Recover the separate, ordered quads of a gridded glass skin.

    A duplicated station can mean a change of curvature or the start of the
    other face of a shell. Use topology, not proximity, to find real breaks.
    """
    p, n, uv, tri = _skin(stage, key)
    width = int(np.flatnonzero(uv[:, 1] != uv[0, 1])[0])
    if width < 2 or len(p) % width:
        raise ValueError(f"Unexpected row packing in survey mesh {key}")
    counts = np.bincount(tri.min(axis=1) // width, minlength=len(p) // width)
    if np.any((counts != 0) & (counts != 2 * (width - 1))):
        raise ValueError(f"Partial span in survey mesh {key}")
    points = p.reshape(-1, width, 3)
    normals = n.reshape(points.shape)
    first = 0
    for end in np.flatnonzero(counts == 0) + 1:
        yield points[first:end], normals[first:end]
        first = end


class _Finish:
    """One draw per finish. Each quad has its own flat normal, no CSG."""

    def __init__(self, key, label, tint, rough, metal, emission=None):
        self.key = key
        self.label = label
        self.material = dict(tint=tint, rough=rough, metal=metal, two=False)
        if emission:
            self.material.update(fx=11, emission=emission, cast=False)
        self.blocks = []

    def sheets(self, quads):
        self.blocks.append(np.asarray(quads, dtype="f4").reshape(-1, 4, 3))

    def rail(self, start, end, normal, width, depth, mount=0.0, joint=0.0, caps=False):
        """Extrude a rectangular profile resting at 'mount' on a source edge.

        The local frame follows the actual slope of each span. 'joint' is the
        total length to remove at butt joints. All exposed faces are outward CCW.
        """
        a, b = np.broadcast_arrays(start, end)
        a, b = a.reshape(-1, 3), b.reshape(-1, 3)
        d = _direction(b - a)
        n = np.broadcast_to(normal, a.shape) if np.ndim(normal) == 1 else normal.reshape(-1, 3)
        side = _direction(np.cross(n, d))
        up = np.cross(d, side)
        half = side * (width / 2)
        a = a + d * (joint / 2) + up * mount
        b = b - d * (joint / 2) + up * mount
        rise = up * depth
        bottom = np.stack((a - half, b - half, b + half, a + half), axis=1)
        top = bottom + rise[:, None, :]
        self.sheets(top)
        self.sheets(np.stack((bottom[:, 0], bottom[:, 1], top[:, 1], top[:, 0]), 1))
        self.sheets(np.stack((top[:, 3], top[:, 2], bottom[:, 2], bottom[:, 3]), 1))
        if caps:
            self.sheets(bottom[:, ::-1])
            for i, j in [(1, 2), (3, 0)]:
                self.sheets(np.stack((top[:, i], bottom[:, i], bottom[:, j], top[:, j]), 1))

    def flush(self, add):
        if not self.blocks:
            return
        faces = np.concatenate(self.blocks)
        delta = faces[:, 1:] - faces[:, :1]
        normals = _direction(np.cross(delta[:, 0], delta[:, 1]))
        other = np.cross(delta[:, 1], delta[:, 2])
        if not np.isfinite(faces).all() or np.min(_dot(normals, other)) < 1e-7:
            raise ValueError(f"Invalid quad in {self.label}")
        idx = np.arange(4 * len(faces), dtype="u4").reshape(-1, 4)
        triangles = idx[:, (0, 1, 2, 0, 2, 3)].reshape(-1, 3)
        add(self.key, self.label, faces.reshape(-1, 3), np.repeat(normals, 4, axis=0),
            None, None, triangles, **self.material)
        self.blocks.clear()


def _gutter(stage, add):
    # Six-sided cap rails have a duplicate seam vertex on each ring. Select
    # the 222 mm roof cap and exclude the columns and inner limestone border.
    p, _, uv, _ = _skin(stage, 21)
    j = np.flatnonzero((uv[:, 0] == 0) & (uv[:, 1] == 0))
    j = j[j + 13 < len(p)]
    j = j[(abs(uv[j + 1, 0] - 1 / 6) < 1e-4) & (uv[j + 7, 1] == 1)]
    rings = p[j[:, None] + np.arange(14)].reshape(-1, 2, 7, 3)[:, :, :6]
    center = rings.mean(axis=2)
    radius = _length(rings[:, 0, 0] - center[:, 0])
    valid = (abs(radius - .111) < .0003) & (center[:, :, 1].min(axis=1) > 2.8)
    valid &= _length(center[:, 1] - center[:, 0]) > .105
    cap = rings[valid, :, 4:6].mean(axis=2)
    axis = _direction((cap - center[valid]).mean(axis=1))
    if not len(cap) or axis[:, 1].min() < .79:
        raise ValueError("Expected upward parapet channel")
    shoe = _Finish(4200, "Sedum roofs / recessed casings", "605951", .37, .62)
    strip = _Finish(4201, "Sedum roofs / opal edge lights", "f5e9d6", .39, .14, WARM)
    a, b = cap[:, 0], cap[:, 1]
    shoe.rail(a, b, axis, .154, .037, -.009, .004)
    strip.rail(a, b, axis, .117, .042, .024, .032, caps=True)
    shoe.flush(add)
    strip.flush(add)


def _lenses(stage, add):
    # The lens banks are real, individually aimed rectangles. Follow their
    # varying pitch and azimuth instead of placing lamps on a horizontal arc.
    p, n, _, _ = _skin(stage, 29)
    q = p.reshape(-1, 4, 3)
    normal = _direction(n.reshape(q.shape).mean(axis=1))
    start = q[:, 0]
    span = q[:, 1] - start
    tilt = q[:, 2] - start
    body = _Finish(4202, "Terrace projectors / heat sinks", "474e50", .39, .58)
    glass = _Finish(4203, "Terrace projectors / optics", "e7eceb", .22, .08, (3.4, 2.35, 1.3))
    for f in (.04, .96):
        a = start + span * f
        body.rail(a, a + tilt, normal, .042, .094, -.012, caps=True)
    for f in (.19, .5, .81):
        a = start + tilt * f
        body.rail(a, a + span, normal, .181, .046, -.006, .079, caps=True)
        for seg in range(3):
            b = a + span * (seg / 3)
            glass.rail(b, b + span / 3, normal, .128, .026, .038, .055, caps=True)
    body.flush(add)
    glass.flush(add)


def _shell_base(stage, add):
    case = _Finish(4204, "Shells / base shoes", "534d45", .43, .57)
    lens = _Finish(4205, "Shells / grazing lights", "eff3f7", .3, .16, PEARL)
    for key in (0, 10):
        p, _, uv, tri = _skin(stage, key)
        # Only triangle edges on the foundation. Never connect the two
        # distant halves across an opening, even if indices are consecutive.
        low = (p[:, 1] < p[:, 1].min() + .003) & (uv[:, 1] > 0)
        attached = tri[low[tri].sum(axis=1) == 2]
        a, b = p[attached[low[attached]].reshape(-1, 2)].transpose(1, 0, 2)
        upper = p[attached[~low[attached]]]
        outside = _direction(np.cross(UP, b - a))
        center = (p.min(axis=0) + p.max(axis=0)) / 2
        outside *= np.sign(_dot(a - center, outside))
        # At this height the skin leans out. Account for its local rake.
        rake = _dot(upper - a, outside) / (upper - a)[:, 1:2]
        out = _direction(outside - UP * rake)
        rise = (UP + outside * rake) * .253
        a, b = a + rise, b + rise
        case.rail(a, b, out, .244, .143, -.021, .008, caps=True)
        lens.rail(a, b, out, .093, .034, .117, .104, caps=True)
    case.flush(add)
    lens.flush(add)


def _link(stage, add):
    zinc = _Finish(4210, "Glass link / standing caps", "62696a", .39, .61)
    tube = _Finish(4211, "Glass link / luminous verges", "fff8df", .38, .12, WARM)
    bead = _Finish(4212, "Glass link / glazing beads", "afa893", .35, .67)
    for p, n in _charts(stage, 97):
        # Original normals face the gallery. Attach to the exterior only.
        n = -n
        if p.shape[1] != 17 or n[:, :, 1].min() < .35:
            raise ValueError("Unexpected link cross section")
        # The survey already has five primary seams at 1, 4, 8, 12 and 15.
        # The new secondary beads meet those along the ruled glass surface.
        minor = [2, 3, 5, 6, 7, 9, 10, 11, 13, 14]
        strips = p[:, minor]
        normal = n[:-1, minor] + n[1:, minor]
        zinc.rail(strips[:-1], strips[1:], normal, .041, .038, -.011)
        cross = p[2:-1:3, :]
        normals = n[2:-1:3, :-1] + n[2:-1:3, 1:]
        bead.rail(cross[:, :-1], cross[:, 1:], normals, .055, .056, -.012)
        for outer, near in ((0, 1), (-1, -2)):
            edge = .848 * p[:, outer] + .152 * p[:, near]
            face = n[:-1, outer] + n[1:, outer]
            zinc.rail(edge[:-1], edge[1:], face, .295, .134, -.026)
            tube.rail(edge[:-1], edge[1:], face, .182, .063, .102, .024, caps=True)
            # A slender metal return at the line of the structural opening.
            line = p[:, outer]
            bead.rail(line[:-1], line[1:], face, .119, .166, -.088)
    zinc.flush(add)
    tube.flush(add)
    bead.flush(add)


def _lanterns(stage, add):
    frame = _Finish(4220, "Lanterns / transoms and caps", "665e53", .37, .55)
    glow = _Finish(4221, "Lanterns / interior troughs", "f4e5c6", .37, .09, AMBER)
    bronze = _Finish(4222, "Lanterns / inner webs", "96704d", .36, .57)
    dark = _Finish(4223, "Lanterns / gallery shadow boxes", "35393e", .5, .38)
    for key in (8, 18):
        for p, n in _charts(stage, key):
            # Half-unit survey stations subdivide each full pane. Even at
            # the compound-curved top the bars stay on the sampled profile.
            front = p[:, ::2]
            axis = n[:-1, ::2] + n[1:, ::2]
            frame.rail(front[:-1], front[1:], axis, .068, .082, -.043)
            back = p[:, ::4]
            normal = n[:-1, ::4] + n[1:, ::4]
            bronze.rail(back[:-1], back[1:], normal, .132, .198, -.218, caps=True)
            hori = p[::2]
            axis = n[::2, :-1] + n[::2, 1:]
            frame.rail(hori[:, :-1], hori[:, 1:], axis, .063, .069, -.044)
            # The surveyed second skin sits several decimetres ahead of
            # the warm backing. Recess the trays and their lamps in this gap.
            floors = p[6:-1:8]
            axis = n[6:-1:8, :-1] + n[6:-1:8, 1:]
            direction = _direction(p[7::8] - p[5:-2:8])
            dark.rail(floors[:, :-1], floors[:, 1:], axis, .478, .249, -.324, caps=True)
            below = floors - direction * .153
            glow.rail(below[:, :-1], below[:, 1:], axis, .065, .036, -.088, .088, caps=True)
            above = floors + direction * .236
            bronze.rail(above[:, :-1], above[:, 1:], axis, .067, .11, -.153)
            # Tension diagonals in selected outer bays, visible in parallax.
            # Intermediate joints follow the glazing curvature.
            for k in (0, p.shape[1] - 5):
                j = np.arange(((len(p) - 1) // 4) * 4)
                x = 4 - abs((j % 8) - 4) + k
                y = 4 - abs(((j + 1) % 8) - 4) + k
                a, b = p[j, x], p[j + 1, y]
                axis = n[j, x] + n[j + 1, y]
                bronze.rail(a, b, axis, .058, .081, -.25, caps=True)
    frame.flush(add)
    glow.flush(add)
    bronze.flush(add)
    dark.flush(add)


def _spots(cells, frame, glass):
    """Install a trim ring, splayed reveal and diffusing face, in section."""
    centers = cells.mean(axis=1)
    across = _direction(cells[:, 1] - cells[:, 0])
    face = _direction(np.cross(across, cells[:, 2] - cells[:, 0]))
    face *= np.sign(-face[:, 1:2])
    tangent = np.cross(face, across)
    theta = np.arange(13) * (np.pi / 6)
    rim = (np.cos(theta)[None, :, None] * across[:, None, :]
           + np.sin(theta)[None, :, None] * tangent[:, None, :])

    def ring(batch, z0, r0, z1, r1):
        start = centers[:, None, :] + z0 * face[:, None, :] + r0 * rim
        end = centers[:, None, :] + z1 * face[:, None, :] + r1 * rim
        batch.sheets(np.stack((start[:, :-1], start[:, 1:], end[:, 1:], end[:, :-1]), 2))

    ring(frame, -.022, .146, .043, .146)
    ring(frame, .043, .146, .043, .115)
    ring(frame, .043, .115, .011, .095)
    ring(glass, .011, .095, .011, .006)


def _portico(stage, add):
    trim = _Finish(4230, "Portico / satin bronze", "ad9775", .36, .68)
    lamps = _Finish(4231, "Portico / downlights", "fff4db", .34, .18, WARM)
    channel = _Finish(4232, "Portico / anodised reveals", "383d42", .45, .46)
    glow = _Finish(4233, "Entrance / concealed guides", "ffeacc", .39, .09, PROFILE)
    for p, n in _charts(stage, 110):
        if p.shape != (26, 17, 3) or n[:, :, 1].max() > -.47:
            raise ValueError("Unexpected portico soffit")
        normals = n[:-1] + n[1:]
        channel.rail(p[:-1], p[1:], normals, .023, .028, -.009)
        equator = p[1::3]
        spans = n[1::3, :-1] + n[1::3, 1:]
        trim.rail(equator[:, :-1], equator[:, 1:], spans, .045, .043, -.009)
        # Recessed slots taper into the leading edge of the upswept canopy.
        for k in (1, 4, 12, 15):
            line = p[:, k]
            normal = normals[:, k]
            width = .241 if k in (1, 15) else .189
            channel.rail(line[:-1], line[1:], normal, width, .075, -.009)
            trim.rail(line[:-1], line[1:], normal, width - .036, .026, .059)
            glow.rail(line[:-1], line[1:], normal, .075, .021, .081, .025, caps=True)
        for row in (17, 24):
            edge = p[row]
            normal = n[row, :-1] + n[row, 1:]
            trim.rail(edge[:-1], edge[1:], normal, .137, .071, -.008)
            glow.rail(edge[:-1], edge[1:], normal, .077, .027, .059, .014, caps=True)
        j, k = np.meshgrid([2, 6, 10, 14, 18, 21], [2, 5, 7, 8, 10, 13])
        j, k = j.ravel(), k.ravel()
        _spots(np.stack((p[j, k], p[j, k + 1], p[j + 1, k], p[j + 1, k + 1]), 1),
               trim, lamps)

    # Even the short transoms and reveals below are fitted to real glass
    # spans. Never fill the middle (missing) panels of the main entrance.
    panes, n, _, _ = _skin(stage, 102)
    windows = panes.reshape(-1, 4, 3)
    face = _direction(n.reshape(windows.shape).mean(axis=1))
    face *= np.sign(face[:, 2:3])
    for height in (.19, 3.096):
        line = windows[:, :2].copy()
        line[:, :, 1] = height
        channel.rail(line[:, 0], line[:, 1], face, .092, .117, -.053, .016, caps=True)
        trim.rail(line[:, 0], line[:, 1], face, .043, .038, .061, .021, caps=True)
    for side in (0, 1):
        low = windows[:, side].copy()
        low[:, 1] = .256
        high = low.copy()
        high[:, 1] = 3.043
        keep = np.arange(len(low))
        if side == 1:
            # A single post per shared reveal, including each door jamb.
            keep = keep[np.r_[_length(windows[:-1, 1] - windows[1:, 0]) > .02, True]]
        trim.rail(low[keep], high[keep], face[keep], .063, .092, -.027, caps=True)
    header, n, _, _ = _skin(stage, 109)
    for i, j in ((4, 5), (24, 40)):
        axis = n[i] + n[j]
        channel.rail(header[i], header[j], axis, .104, .164, -.05, caps=True)
        trim.rail(header[i], header[j], axis, .085, .039, .106, caps=True)
        glow.rail(header[i], header[j], axis, .035, .019, .141, .09, caps=True)
    trim.flush(add)
    lamps.flush(add)
    channel.flush(add)
    glow.flush(add)


def _wings(stage, add):
    bronze = _Finish(4240, "Foyer wings / vertical fins", "94765b", .44, .46)
    shadow = _Finish(4241, "Foyer wings / reveal channels", "474941", .46, .54)
    warm = _Finish(4242, "Foyer wings / ceiling lines", "f6dfb9", .41, .12, AMBER)
    # The front and back glass lines are separate, almost four metres
    # apart. A second row of shallow brass fins belongs on the opaque back
    # wall and leaves the ticket counters clear.
    back, axis, _, _ = _skin(stage, 32)
    front, _, _, _ = _skin(stage, 33)
    cornice, normals, _, _ = _skin(stage, 44)
    for wing, (left, right) in enumerate(((28, 29), (70, 71))):
        i = wing * 4
        a, b = back[i:i + 2]
        facing = _direction(axis[i])
        bays = round(_length(b - a) / 1.5)
        stations = (np.arange(bays * 6) + .5) / (bays * 6)
        stations = stations[np.floor(stations * bays).astype(int) % 5 != 2]
        posts = a + stations[:, None] * (b - a)
        bronze.rail(posts + UP * .17, posts + UP * 4.12, facing, .064, .196, -.013, caps=True)
        # Shadow boxes run along the ceiling line behind the outer glass.
        samples = np.linspace(0, 1, bays + 1)[:, None]
        rail = front[i] + samples * (front[i + 1] - front[i]) + UP * 3.161
        shadow.rail(rail[:-1], rail[1:], facing, .159, .269, -.262, .009, caps=True)
        warm.rail(rail[:-1], rail[1:], facing, .039, .042, -.031, .185, caps=True)
        # Bottom drip, ventilated shadow gap and vertical capillary breaks
        # attach to the surveyed outer stone leaf. Do not cross the signs.
        start, end = cornice[left], cornice[right]
        facing = _direction(normals[left] + normals[right])
        top = start + samples * (end - start)
        low = top - UP * 4.103
        shadow.rail(low[:-1], low[1:], facing, .077, .037, -.01, .007)
        bronze.rail(low[:-1] + UP * .061, low[1:] + UP * .061, facing, .052, .059, -.01, .01)
        for offset in (.154, .221, .288):
            shadow.rail(low[:-1] + UP * offset, low[1:] + UP * offset, facing, .037, .049, -.011)
        shadow.rail(low[1:-1] + UP * .33, top[1:-1] - UP * .09, facing, .019, .021, -.009)
        bronze.rail(top[:-1] - UP * .049, top[1:] - UP * .049, facing, .081, .073, -.011)
    bronze.flush(add)
    shadow.flush(add)
    warm.flush(add)


def build(stage, source, add):
    """Append fixtures to a completed base stage. No other assets are read."""
    _gutter(stage, add)
    _lenses(stage, add)
    _shell_base(stage, add)
    _link(stage, add)
    _lanterns(stage, add)
    _portico(stage, add)
    _wings(stage, add)
