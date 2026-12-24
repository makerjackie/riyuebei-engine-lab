"""Moored fishing fleet and ferry wharf in the northern inlet.

An art-directed reconstruction, not live vessel data. There is no motion,
screen alignment or camera-dependent mesh. All four engines draw these hulls.
"""
import json
from math import cos, pi, radians, sin
from random import Random

import numpy as np

WATER = -2.35

# Material keys share an atlas-free draw batch. All colours below are wood,
# paint, metal and rubber tones in the stage's square-root vertex encoding.
PAINT, BLACK, WIRE, LAMP, RUBBLE, QUAY, PORT_LAMP = range(7)
FINISH = (
    ("Fishing fleet / planking and cabin", .61, .07, (0., 0., 0.)),
    ("Fishing fleet / windows and tyres", .32, .24, (0., 0., 0.)),
    ("Fishing fleet / spars, ropes, antennae", .47, .27, (0., 0., 0.)),
    ("Fishing fleet / running lights", .42, .02, (2.9, 1.88, 1.3)),
    ("Breakwater / armour stone", .89, .02, (0., 0., 0.)),
    ("Passenger pier / precast quay", .72, .05, (0., 0., 0.)),
    ("Passenger pier / apron lighting", .38, .11, (2.7, 1.92, 1.41)),
)


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def basis(v):
    w = unit(v)
    a = unit(np.cross(w, [0., 1., 0.] if abs(w[1]) < .93 else [1., 0., 0.]))
    return a, np.cross(w, a)


class Yard:
    """Build pieces in vessel-local axes (forward, up, starboard)."""

    def __init__(self, add):
        self.add = add
        self.parts = [[] for _ in FINISH]
        self.place(0., 0., 0., 90.)

    def place(self, x, y, z, course, scale=(1., 1., 1.)):
        a = radians(course)
        self.origin = np.array([x, y, z])
        self.rotation = np.array(((sin(a), 0., -cos(a)), (0., 1., 0.),
                                  (cos(a), 0., sin(a)))) * np.asarray(scale)[:, None]

    def face(self, key, color, points):
        self.parts[key].append((self.origin + np.asarray(points) @ self.rotation, color))

    def box(self, key, color, centre, extent, top=1.):
        x, y, z = (s * .5 for s in extent)
        ring = np.array([[-x, 0, -z], [-x, 0, z], [x, 0, z], [x, 0, -z]])
        upper = centre + ring*top + [0, y, 0]
        lower = centre + ring - [0, y, 0]
        self.face(key, color, upper)
        self.face(key, color, lower[::-1])
        for i in range(4):
            self.face(key, color, [lower[i-1], lower[i], upper[i], upper[i-1]])

    def rod(self, key, color, a, b, radius=.035, sides=5, cap=False, end=1.):
        a, b = np.asarray(a), np.asarray(b)
        u, v = basis(b-a)
        t = np.arange(sides)*2*pi/sides
        delta = radius * (np.cos(t)[:, None]*u + np.sin(t)[:, None]*v)
        for i in range(sides):
            self.face(key, color, [a+delta[i-1], a+delta[i], b+delta[i]*end, b+delta[i-1]*end])
        if cap:
            self.face(key, color, a+delta[::-1])
            self.face(key, color, b+delta*end)

    def tyre(self, centre, r=.208):
        # The opening of each suspended fender is a real hole.
        angle = np.arange(9)*2*pi/9
        ray = np.column_stack((np.cos(angle), np.sin(angle), angle*0))
        ring = np.array([centre + ray * (r + .071*cos(p)) + [0, 0, .071*sin(p)]
                         for p in np.arange(5)*2*pi/5])
        for i in range(9):
            for j in range(5):
                self.face(BLACK, (22, 25, 27),
                          [ring[j-1, i-1], ring[j-1, i], ring[j, i], ring[j, i-1]])

    def flush(self):
        for i, batch in enumerate(self.parts):
            if not batch:
                continue
            n = np.array([len(points) for points, _ in batch])
            p = np.vstack([points for points, _ in batch])
            # Triangulate each separate convex face as a fan.
            heads = n.cumsum() - n
            indices = np.repeat(heads, n - 2)
            ii = np.arange(len(indices)) + 1 - np.repeat((n - 2).cumsum() - (n - 2), n - 2)
            faces = np.column_stack((indices, indices + ii, indices + ii + 1))
            color = np.repeat(np.array([c for _, c in batch]), n, axis=0)
            name, rough, metal, lamp = FINISH[i]
            fx = 11 if i in (LAMP, PORT_LAMP) else 0
            self.add(4100+i, name, p, None, None, color, faces, fx=fx, emission=lamp,
                     rough=rough, metal=metal, two=True, cast=not fx)


def vessel(yard, rng, trawler):
    skin = rng.choice([(31, 70, 83), (66, 63, 57), (27, 49, 63), (64, 81, 86),
                       (33, 74, 104), (40, 99, 99), (71, 50, 45)])
    stripe = rng.choice([(145, 53, 32), (154, 60, 35), (157, 92, 34), (45, 111, 144)])
    bone = rng.choice([(195, 188, 163), (194, 189, 176), (152, 167, 164), (166, 153, 137)])
    glass = (22, 41, 46)
    steel = (81, 86, 83)
    rope = (60, 56, 48)
    cover = rng.choice([(40, 113, 136), (41, 72, 86), (60, 102, 121), (59, 100, 90)])
    deck = rng.choice([(105, 81, 59), (114, 97, 75), (107, 95, 86)])
    # Transom to stem. Sheer and flare are functions of station rather than
    # a symmetric lens. The same water plane cuts each boat below its boot stripe.
    stations = np.array([[-6.33, 1.33, 1.66], [-4.9, 1.2, 1.94], [-1, 1.16, 2.02],
                         [2.4, 1.32, 1.93], [4.48, 1.62, 1.5], [5.78, 1.93, .94],
                         [6.83, 2.31, .055]])
    layers = []
    for level, breadth, tip in ((-1.38,.58,.8), (.19,.9,.93), (.31,.935,.94),
                                (.77,.995,.99), (.87,1.,1.), (.934,1.027,1.), (1.,1.027,1.)):
        x, h, b = stations.T
        p = np.column_stack([x*tip, h*level, b*breadth])
        ring = np.vstack([p[::-1] * [1, 1, -1], p])
        layers.append(ring)
    for bottom, top, c in zip(layers, layers[1:], ((70, 43, 32), stripe, skin, bone, skin, deck)):
        for i in range(len(top)):
            yard.face(PAINT, c, [bottom[i-1], bottom[i], top[i], top[i-1]])
    rim = layers[-1]
    lower = rim*[.99, .90, .91]
    for i in range(len(rim)):
        yard.face(PAINT, (75, 69, 61), [rim[i-1], rim[i], lower[i], lower[i-1]])
    for i in range(6):
        yard.face(PAINT, deck, [lower[i], lower[i+1], lower[-2-i], lower[-1-i]])
    if not trawler:
        for x in (-4.7, -2.55, -.4, 1.75, 3.9):
            yard.box(PAINT, bone, (x, 1.27+.052*max(0., x-1)**2, 0), (.44, .14, 3.39))
        yard.box(PAINT, cover, (-3.28, 1.42, 0), (1.45, .49, 2.4), .84)
        yard.box(BLACK, glass, (-6.41, 1.26, 0), (.7, 1.1, .57), .76)
        for side in (-1, 1):
            yard.rod(WIRE, bone, (-1, 1.4, side*1.76), (3.34, 1.44, side*1.75), .078)
        return

    # Work deck, flared wheelhouse, pilot windows and overhanging visor.
    yard.box(PAINT, bone, (.2, 1.66, 0), (4.18, 1.2, 3.02), .93)
    yard.box(PAINT, stripe, (.22, 2.24, 0), (4.51, .124, 3.24))
    yard.box(BLACK, glass, (.43, 2.72, 0), (3.61, .9, 2.63), 1.062)
    yard.box(PAINT, bone, (.42, 3.22, 0), (4.5, .19, 3.32), .98)
    yard.box(PAINT, cover, (.38, 3.33, 0), (4.59, .065, 3.39))
    yard.box(PAINT, cover, (-4.02, 1.39, 0), (2.94, .66, 2.21), .73)
    yard.box(BLACK, glass, (-1.31, 3.62, .75), (.37, 1.04, .38))
    for side in (-1, 1):
        for x in (-1.414, -.56, .41, 1.34, 2.27):
            yard.rod(PAINT, bone, (x, 2.25, side*1.32), (x, 3.17, side*1.42), .069, 4)
        for z in (.46, 1.29):
            yard.rod(PAINT, bone, (2.24, 2.25, side*z), (2.364, 3.17, side*z), .066, 4)
        for x in (-3.92, -1.32, 1.28, 3.32):
            width = (2.116 if x < 2 else 1.889)*side
            yard.tyre((x, .75 if x < 2 else .97, width))
            yard.rod(WIRE, rope, (x, .89, width), (x-.21, 1.44, side*1.78), .027, 4)
        yard.rod(WIRE, steel, (-1.7, 1.17, side*1.16), (-5.72, 4.56, side*2.83), .092)
        yard.rod(WIRE, rope, (-5.72, 4.56, side*2.83), (-5.62, 1.22, side*1.25), .034, 4)
        yard.rod(WIRE, rope, (-5.72, 4.56, side*2.83), (-1., 6.54, 0), .026, 4)
        yard.rod(WIRE, rope, (4.88, 1.73, side*1.19), (-1., 6.54, 0), .031, 4)
        yard.rod(WIRE, steel, (3.57, 1.5, side*1.6), (3.57, 1.99, side*1.6), .039)
        yard.rod(WIRE, bone, (3.57, 1.99, side*1.6), (6.87, 2.8, 0), .039)
        yard.box(LAMP, (255, 247, 211), (.37, 3.5, side*1.52), (.19, .195, .166))
    yard.rod(WIRE, bone, (-1, 3.33, 0), (-1, 6.83, 0), .098, 7, True, .52)
    yard.rod(WIRE, bone, (1, 3.35, .64), (.81, 5.26, .64), .026)
    yard.rod(WIRE, bone, (-1., 5.44, -1.33), (-1., 5.44, 1.33), .052)
    yard.rod(WIRE, steel, (.82, 3.33, 0), (.82, 3.89, 0), .083)
    yard.rod(PAINT, bone, (.82, 3.88, 0), (.82, 4.09, 0), .31, 9, True)
    yard.rod(LAMP, (250, 212, 166), (-1, 6.8, 0), (-1, 7.053, 0), .115, 6, True)
    if rng.random() < .64:
        yard.box(LAMP, (235, 210, 140), (2.265, 2.74, -.48), (.105, .54, .72))


def quay(yard, rng):
    """Ferry apron and armoured wall. Align with the sampled coast break points."""
    # The coarse tile includes a few disconnected pixels where fingers sit.
    # Place the connectors over them, spanning from the west pier to the east.
    sand = (128, 128, 119)
    dark = (48, 53, 52)
    light = (173, 172, 158)
    glass = (35, 63, 71)
    white = (211, 211, 193)
    blue = (60, 91, 107)
    yard.place(-560, 0, -594, 98.)
    # Main berthing apron, front edge and the continuation of the approach.
    yard.box(QUAY, dark, (18, -2.18, -2), (290, 4.1, 57))
    yard.box(QUAY, sand, (18, .16, -2), (291, .63, 58))
    yard.box(QUAY, light, (-49, .28, 5), (73, .8, 57))
    yard.box(QUAY, light, (70, .46, 27), (189, .29, .45))
    for u in range(-116, 151, 10):
        yard.box(QUAY, dark, (u, -1.25, 26.6), (1.4, 3.35, 1.33), .87)
        yard.box(QUAY, (164, 119, 55), (u, .77, 25.6), (.6, .71, .65))
    # A lightly folded roof shelters the entrance and an open boarding arcade.
    for xc, length, y in ((-48, 36, 6.9), (-8, 39, 9.2), (31, 37, 7.6), (67, 31, 5.4)):
        yard.box(QUAY, glass, (xc, y/2, -4), (length, y, 20))
        yard.box(QUAY, white, (xc, y+.12, -4), (length+2, .68, 23))
        yard.box(QUAY, light, (xc, y*.55, -4), (length+.2, .65, 20.32))
        for x in np.arange(xc-length*.5, xc+length*.5, 6):
            yard.box(QUAY, light, (x, y/2, 6.3), (.53, y, .54))
            yard.box(PORT_LAMP, white, (x, y-1, 6.59), (.48, .33, .6))
    yard.box(QUAY, white, (49, 4.85, 16), (185, .41, 6))
    for x in range(-38, 140, 9):
        yard.box(QUAY, light, (x, 2.6, 16), (.42, 4.54, .42))
    # Arm of the harbour, parapet, tidal staining, blocks at the high-water mark.
    yard.place(-424, 0, -567.5, 99.)
    yard.box(QUAY, dark, (190, -1.92, 0), (386, 4.1, 15.1))
    yard.box(QUAY, sand, (190, .25, 0), (386, .63, 15.25))
    yard.box(QUAY, light, (190, .87, 6.9), (386, .81, 1.2))
    yard.box(QUAY, dark, (190, -1.43, -39.4), (389, 3.64, 5.6))
    yard.box(QUAY, light, (190, .56, -39.4), (389, .45, 5.8))
    for x in range(15, 390, 40):
        yard.box(QUAY, dark, (x, -2.2, -21.9), (4.4, 4.9, 33.7))
        yard.box(QUAY, sand, (x, .54, -21.9), (4.6, .47, 34.3))
    for x in range(6, 382, 22):
        yard.rod(QUAY, light, (x, .49, 4.7), (x, 6.1, 4.7), .14, 6, True, .52)
        yard.box(PORT_LAMP, white, (x, 6.14, 4.7), (.46, .38, .65))
    for x in np.arange(-3, 386, 1.4):
        for lateral in (8.3, 10.47, 12.41):
            shade = rng.uniform(59, 102)
            size = rng.uniform(1.65, 2.88)
            yard.box(RUBBLE, (shade*1.03, shade, shade*.926),
                     (x+rng.uniform(-.7, .7), 3.56-lateral*.51+rng.uniform(-.56, .18), lateral),
                     (size*1.16, size, size), rng.uniform(.48, .91))
    # Small navigation beacon on the head of the wall.
    yard.rod(QUAY, dark, (381, -4, .1), (381, .83, .1), 9, 14, True)
    yard.rod(QUAY, white, (381, .79, .1), (381, 9.27, .1), 2.24, 12, True, .59)
    for y in (3.6, 7.55):
        yard.rod(QUAY, (145, 55, 42), (381, y-.9, .1), (381, y+.2, .1), 2.75-y*.1, 12, True, .89)
    yard.rod(PORT_LAMP, white, (381, 9.27, .1), (381, 10.62, .1), 1.22, 9, True)
    yard.rod(QUAY, (133, 60, 42), (381, 10.61, .1), (381, 11.49, .1), 1.57, 9, True, .12)

    # Inter-island passenger ferries, twin pontoons, blue belt and a shaded deck.
    for j in range(8):
        yard.place(-433+39.27*j, WATER, -589+6.26*j, 354, (.88+.06*(j % 3), 1, 1))
        for side in (-1, 1):
            yard.box(PAINT, blue, (0, .12, side*2.67), (22.6, 1.45, 2.31))
        yard.box(PAINT, white, (0, 1.08, 0), (23, 1.27, 7.84), .987)
        yard.box(PAINT, glass, (-1, 2.45, 0), (18.95, 1.46, 7.19), .88)
        yard.box(PAINT, white, (-1, 3.22, 0), (18.31, .4, 7.24))
        yard.box(PAINT, blue if j % 3 else (156, 64, 32), (1.4, 3.58, 0), (9.81, .42, 5.94))
        yard.box(PAINT, white, (4.91, 4.15, 0), (4.23, 1.33, 5.46), .76)
        yard.box(BLACK, glass, (6.66, 4.29, 0), (.75, .69, 4.54))
        yard.rod(WIRE, white, (2.43, 3.67, 0), (2.43, 6.77, 0), .102)


def anchorages(stage, rng):
    from decoration import read_mesh
    # Use a collision query against the complete undressed set. Even a hull
    # partly intersecting a pier or a path would be obvious in a high pass.
    from embreex.rtcore_scene import EmbreeScene
    from embreex.mesh_construction import TriangleMesh
    ground = EmbreeScene()
    geometry = []
    for m in json.loads((stage/"scene.json").read_text(encoding="utf-8"))["meshes"]:
        points, indices = read_mesh(stage, m["id"])
        p = points["p"]
        if (p[:, 1].max() < WATER - .22 or p[:, 0].min() > 430 or p[:, 0].max() < -640
                or p[:, 2].min() > 380 or p[:, 2].max() < -447):
            continue
        geometry.append(TriangleMesh(ground, np.ascontiguousarray(p),
                                     np.ascontiguousarray(indices, dtype="i4")))
    rails = json.loads((stage/"shots.json").read_text(encoding="utf-8"))["shots"]
    cameras = np.asarray([t["eye"] for rail in rails for t in rail["frames"]])
    ring = np.arange(12) * 2*pi/12
    offsets = np.array([(0, 44, 0)] + [(r*sin(a), 44, r*cos(a)) for r in (5, 12) for a in ring],
                       dtype="f")
    vertical = np.tile(np.array((0, -1, 0), dtype="f"), (len(offsets), 1))
    result = []

    def place(x, z, angle, large=True):
        # Keep clear of the navigation channel and other moorings.
        if abs(-z+.17*x+5.) < 29 or any((x-r[0])**2 + (z-r[1])**2 < 32**2 for r in result):
            return False
        if np.linalg.norm(cameras - (x, WATER+2., z), axis=1).min() < 41:
            return False
        starts = offsets + np.array((x, 0, z), dtype="f")
        d = ground.run(starts, vertical, dists=np.full(len(vertical), 50., "f"), query="DISTANCE")
        if np.any(d < 44.-WATER+.24):
            return False
        result.append((x, z, angle, large))
        return True

    for x, z, angle in ((-216,-102,129), (-271,326,188), (236,-173,308),
                        (212,61,146), (-108,-377,148), (-159,-417,156), (28,-392,164)):
        place(x, z, angle)
    for count, x, z, w, h, angle in ((6,-270,161,91,48,101), (9,-327,54,75,74,143),
                                     (12,-493,102,93,147,155), (7,-288,-162,60,99,127),
                                     (9,-486,-218,115,116,145)):
        for _ in range(520):
            px = x + rng.uniform(-w, w)
            pz = z + rng.uniform(-h, h)
            if not (-594 < px < -189 and -308 < pz < 241):
                continue
            if place(px, pz, angle+rng.uniform(-15, 18), rng.random() > .29):
                count -= 1
                if count == 0:
                    break
    return result


def build(stage, source, add):
    yard = Yard(add)
    fleet = anchorages(stage, Random(96121))
    rng = Random(20261225)
    for x, z, angle, large in fleet:
        size = rng.uniform(.86, 1.32) if large else rng.uniform(.46, .64)
        yard.place(x, WATER, z, angle, (size, size*.94, size*rng.uniform(.85, 1.07)))
        vessel(yard, rng, large)
    trawlers = sum(r[-1] for r in fleet)
    print(f"Anchorage: {trawlers} trawlers, {len(fleet)-trawlers} sampans")
    quay(yard, Random(73022))
    yard.flush()
