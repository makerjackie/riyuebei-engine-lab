# SPDX-License-Identifier: MIT
"""A little gull courier crossing the promenade. All artwork is procedural."""

import itertools
from math import cos, pi, sin, sqrt

from PIL import Image, ImageDraw

_INK = "#211f43"
_TILE = 16
_LEAPS = ((106, 183, 146, 130, 36), (220, 296, 130, 146, 36), (332, 407, 146, 138, 39))


def _ease(v):
    v = max(0.0, min(1.0, v))
    return v * v * (3 - 2 * v)


def _travel(t):
    # Constant running speed between a short push-off and the final coast.
    u = max(0.0, min(1.0, (t - 0.095) / 0.905))
    ramp = 0.09
    if u < ramp:
        u = u * u / (2 * ramp)
    elif u > 1 - ramp:
        u = 1 - ramp - (1 - u) ** 2 / (2 * ramp)
    else:
        u -= ramp / 2
    return 27 + 422 * u / (1 - ramp)


def _floor(i):
    if i in (8, 9, 15, 16, 22, 23):
        return None
    if 10 <= i < 15:
        return 130
    return 138 if i >= 24 else 146


def _pose(x):
    for a, b, start, end, height in _LEAPS:
        if a < x < b:
            u = (x - a) / (b - a)
            return round(start + (end - start) * u - 4 * height * u * (1 - u)), u
    return _floor(int(x // _TILE)), None


def _sky(d, cam, t):
    # Small, flat colour steps keep the horizon crisp on a small display.
    stops = (
        (0, (74, 68, 141)),
        (27, (143, 99, 169)),
        (54, (230, 125, 153)),
        (77, (255, 169, 124)),
        (100, (255, 224, 151)),
    )
    for (ya, ca), (yb, cb) in itertools.pairwise(stops):
        for y in range(ya, yb):
            k = ((y - ya) // 3 * 3) / (yb - ya)
            d.line((0, y, 319, y), tuple(round(a + (b - a) * k) for a, b in zip(ca, cb)))
    sun = 78 - round(cam * 0.025)
    for r, colour in ((24, "#ffab83"), (20, "#ffbd80"), (16, "#fff3b2")):
        d.ellipse((sun - r, 73 - r, sun + r, 73 + r), fill=colour)
    for i, (cx, cy, length) in enumerate(
        ((15, 29, 67), (102, 44, 55), (193, 18, 83), (304, 37, 51), (53, 67, 28), (123, 12, 25))
    ):
        x = cx - round(cam * 0.04 + t * (8 + i % 3 * 3))
        for j in range(5):
            left = x + j * length // 6
            w = length * (3 + j % 2) // 9
            h = max(1, length * (1, 3, 5, 2, 1)[j] // 32)
            d.rectangle((left, cy - h, left + w, cy), "#e591ac" if cy < 40 else "#fca998")
            d.rectangle((left + 3, cy - h - 1, left + w - 3, cy - h), "#ffb79f")
        d.line((x - 6, cy + 1, x + length + 7, cy + 1), "#ffce9b")
        d.line((x + 6, cy + 4, x + length // 2, cy + 4), "#ffb795")
    # Two receding ridgelines, then a distant city with lit windows.
    for j, colour in enumerate(("#ca738e", "#96638b")):
        for x in range(0, 320, 2):
            u = x + cam * (0.045 + 0.025 * j)
            y = round(85 + 5 * j - 5 * cos(u / 23 + j) - 3 * sin(u / 9) - 1.5 * cos(u / 4))
            d.line((x, y, x + 1, y), colour)
            d.rectangle((x, y + 1, x + 1, 100), colour)
    for i in range(56):
        x = 7 * i - round(cam * 0.10)
        if 55 < i * 7 < 106:
            continue
        y = 98 - (i * 17 % 11) - (9 if i % 9 == 4 else 0)
        d.rectangle((x, y, x + 5, 99), "#735784")
        d.line((x + 5, y, x + 5, 98), "#a7648c")
        for k in range(y + 2, 98, 4):
            d.point((x + 2, k), "#ffc793")
    for i in range(5):
        x = round(127 + i * 12 - t * 28 - cam * 0.05)
        y = 27 + (i * 7 % 13) + round(sin(t * 5 + i) * 2)
        flap = round(1.7 * sin(t * 22 + i * 1.3))
        d.line([(x - 3, y - flap), (x - 1, y), (x, y + 1), (x + 1, y), (x + 3, y - flap)], "#4b3d70")
    return sun


def _bay(d, cam, t, sun):
    d.rectangle((0, 99, 319, 179), "#4e5387")
    for y, colour in (
        (99, "#ac749b"),
        (104, "#936e9f"),
        (113, "#6e6198"),
        (127, "#545a91"),
        (143, "#3a4b7b"),
        (159, "#2e3a68"),
    ):
        d.rectangle((0, y, 319, 179), colour)
    for i in range(184):
        y = 100 + (i * 43 % 79)
        x = round((i * 113 + 4 * sin(i + t * 12) - cam * 0.16) % 342) - 12
        d.line((x, y, x + 2 + i % 11, y), ("#f4a497", "#7e82b0", "#455381")[i % 3])
    for y in range(100, 176, 2):
        x = round(sun + (y - 100) / 12 + 5 * sin(1.5 * y + t * 14))
        r = round(7 + 0.16 * (y - 100) + 5 * sin(2.2 * y - t * 10))
        d.line((x - r, y, x + r, y), "#ffad79")
        if y % 6:
            d.line((x - r // 2, y, x + r // 2, y), "#ffdf95")
    # Low bridge and its cable fan, seen behind the island.
    p = 125 - round(cam * 0.13)
    for x in range(p - 180, p + 91, 15):
        d.rectangle((x, 96, x + 1, 102), "#53426b")
        d.point((x, 94), "#ffde9c")
    for side in (-1, 1):
        for j in (1, 2, 3):
            d.line((p, 73 + j * 3, p + side * (42 - j * 9), 95), "#ffe0b9")
    d.rectangle((p - 1, 73, p + 1, 96), "#694f77")
    d.line((p - 1, 73, p - 1, 95), "#ffd9ad")
    d.rectangle((0, 95, p + 100, 97), "#59446e")
    d.line((0, 95, p + 100, 95), "#ffbe90")
    for i, (bx, by) in enumerate(((42, 117), (113, 108), (348, 119))):
        x = round(bx - cam * 0.19 + t * 5)
        y = by + round(0.7 * sin(t * 13 + i))
        d.polygon([(x - 7, y), (x + 8, y), (x + 4, y + 3), (x - 4, y + 3)], fill="#352f56")
        d.line((x, y - 13, x, y), "#52436c")
        d.polygon([(x + 1, y - 12), (x + 1, y - 2), (x + 6, y - 2)], fill="#ffe2ae")
        d.line((x - 4, y + 5, x + 5, y + 5), "#db94a7")


def _shell(d, cx, bottom, width, height, side):
    # Each scanline has an outer lip, a luminous glass slot and a curved face.
    for j in range(height):
        u = j / height
        radius = max(1, round(width * 0.5 * sqrt(max(0, 1 - (1 - 1.83 * u) ** 2))))
        y = bottom - height + j
        x = cx + round((0.5 - u) * width * 0.09 * side)

        def band(a, b, colour, x=x, y=y):
            d.line((x + side * a, y, x + side * b, y), colour)

        band(-radius - 1, radius + 1, "#5a4474")
        band(-radius, radius, "#fff2d4")
        a = -radius + max(1, round(radius * 0.13))
        b = a + max(1, round(radius * 0.28))
        band(a, b, "#533d70")
        if b - a >= 3 and j % 4:
            band(a + 1, b - 1, "#ffbd70" if u > 0.34 else "#ae7895")
        for k, colour in ((0.17, "#ffdfc9"), (0.49, "#edc8cd"), (0.71, "#ceafd1"), (0.9, "#a798c6")):
            band(round(b + (radius - b) * k), radius, colour)
        for offset in range(b + 3 + ((j // 2) % 7), radius - 1, 7):
            d.point((x + side * offset, y), "#c391b5")
        if u > 0.78:
            band(b + 1, b + 2, "#ffdf9e")


def _theatre(d, cam, t):
    x = 246 - round(cam * 0.14)
    _shell(d, x - 59, 96, 36, 42, -1)
    _shell(d, x, 96, 72, 64, 1)
    d.polygon(
        [
            (x - 89, 99),
            (x - 79, 93),
            (x - 45, 93),
            (x - 34, 90),
            (x + 28, 90),
            (x + 55, 96),
            (x + 64, 103),
            (x - 89, 103),
        ],
        fill="#50446f",
    )
    d.line(
        [(x - 89, 99), (x - 79, 93), (x - 45, 93), (x - 34, 90), (x + 28, 90), (x + 55, 96)],
        "#fff0b1",
        width=2,
    )
    for i in range(-79, 53, 5):
        d.rectangle((x + i, 97, x + i + 2, 100), "#ffbe75" if i % 3 else "#fff3b2")
    d.rectangle((x - 96, 102, x + 65, 105), "#392f59")
    d.line((x - 93, 102, x + 62, 102), "#de8794")
    for i in range(48):
        y = 107 + i % 14
        px = x - 75 + (i * 13) % 120 + round(3 * sin(i * 5 + t * 11))
        d.line((px, y, px + 3 + i % 6, y), "#e0909b" if i % 4 else "#ffbe85")


def _tile(d, x, y, row, i, shine):
    base = ("#344268", "#304060", "#344665")[(i + row) % 3]
    d.rectangle((x, y, x + 15, y + 15), _INK)
    d.rectangle((x + 1, y + 1, x + 14, y + 13), base)
    d.line((x + 1, y + 1, x + 14, y + 1), "#56608a")
    d.line((x + 1, y + 1, x + 1, y + 12), "#46547c")
    d.line((x + 3, y + 11, x + 7, y + 11), "#293555")
    if row == 0:
        d.rectangle((x, y, x + 15, y + 5), "#217281")
        d.rectangle((x, y, x + 15, y + 2), "#42b8a0")
        d.line((x, y, x + 15, y), "#a5efb1")
        d.line((x + 2, y + 3, x + 9, y + 3), "#35968b")
        d.line((x + 14, y + 1, x + 14, y + 4), "#257480")
        if i % 3 == 0:
            d.rectangle((x + 5, y + 8, x + 10, y + 11), _INK)
            d.rectangle((x + 6, y + 9, x + 9, y + 10), "#ffbb6e")
    elif (i + row) % 4 == 1:
        d.polygon([(x + 8, y + 3), (x + 12, y + 7), (x + 8, y + 11), (x + 4, y + 7)], "#485881")
        d.rectangle((x + 7, y + 6, x + 9, y + 8), "#253054")
    if shine:
        d.rectangle((x, y, x + 15, y + 15), outline="#b1ffe0")


def _promenade(d, cam, t):
    for i in range(cam // 16, (cam + 319) // 16 + 1):
        top = _floor(i)
        if top is None:
            continue
        x = i * 16 - cam
        for row in (3, 2, 1, 0):
            age = t - 0.011 * (i - 8) + 0.014 * row
            if age < -0.04:
                continue
            y = top + row * 16 + round(54 * (1 - _ease((age + 0.04) / 0.04)))
            if y >= 180:
                continue
            _tile(d, x, y, row, i, 0 <= age < 0.014)
            if row or age < 0.005:
                continue
            if i % 4 == 2:
                for j in (-4, -2, 1, 4):
                    d.line((x + 7, y - 1, x + 7 + j, y - 7 + abs(j)), "#236974")
                d.line((x + 8, y - 1, x + 11, y - 5), "#62d195")
            if i in (0, 6, 13, 19, 26, 32, 38):
                d.rectangle((x + 6, y - 18, x + 7, y - 1), "#333151")
                d.rectangle((x + 3, y - 23, x + 10, y - 16), _INK)
                d.rectangle((x + 4, y - 22, x + 9, y - 18), "#ff9955")
                d.rectangle((x + 5, y - 21, x + 8, y - 19), "#fff2ab")
                d.line((x + 2, y - 23, x + 11, y - 23), "#273254")


def _pearls(d, px, cam, t):
    for a, b, *_ in _LEAPS:
        for j in (-1, 0, 1):
            wx = (a + b) // 2 + 19 * j
            x, y = wx - cam, _pose(wx)[0] - 13
            age = px - wx
            if not -6 < x < 326 or age > 23:
                continue
            if age >= -5:
                for k in range(5):
                    r = 3 + (age + 5) * 0.39
                    u = k * 2 * pi / 5
                    sx, sy = x + round(r * cos(u)), y + round(r * sin(u) - r * 0.45)
                    d.line((sx, sy, sx + int(age < 12), sy), "#fff9cc")
                continue
            y += round(sin(t * 17 + j))
            d.ellipse((x - 4, y - 4, x + 4, y + 4), fill="#ffba4c", outline="#a4554e")
            d.ellipse((x - 2, y - 3, x + 2, y + 1), "#ffef9f")
            d.rectangle((x - 2, y - 2, x, y), "#fffdeb")


def _courier(d, x, foot, world, air, t):
    # A white harbour gull in a turquoise jacket, with a trailing coral scarf.
    stride = world * pi / 11
    running = 0.105 < t < 0.985
    bob = round(2 * abs(sin(stride))) if running else round(0.5 + 0.5 * sin(t * 12))
    lift = 0 if air is not None else bob
    y = foot - 1 - lift

    def box(l, top, r, bottom, colour):
        d.rectangle((x + l, y + top, x + r, y + bottom), colour)

    def path(points, colour, width=1):
        d.line([(x + a, y + b) for a, b in points], colour, width=width)

    if air is None:
        d.ellipse((x - 9, foot, x + 9, foot + 2), "#1b636b")
    for side in (-1, 1):
        if air is not None:
            dx = side * 7
            dy = -4 if side < 0 else -2
        elif running:
            dx = round(side * 6 * cos(stride))
            dy = lift - round(4 * max(0, side * sin(stride)))
        else:
            dx, dy = side * 3, lift
        leg = [(side * 2, -6), (dx, dy - 2)]
        path(leg, _INK, 4)
        path(leg, "#f6a149", 2)
        box(dx - 2, dy - 2, dx + 4, dy, _INK)
        box(dx - 1, dy - 2, dx + 3, dy - 1, "#ec674a" if side == 1 else "#ae4745")
    box(-6, -14, 5, -6, _INK)
    box(-4, -6, 3, -5, _INK)
    box(-5, -13, 4, -7, "#147b91")
    box(-3, -11, 4, -7, "#39ced1")
    box(2, -11, 3, -8, "#f2fff0")
    wing = -13 if air is not None else -9 + round(sin(stride) * 2) if running else -9
    path([(-2, -11), (-8, wing)], _INK, 6)
    path([(-2, -11), (-8, wing)], "#cee2ed", 4)
    path([(-2, -12), (-7, wing - 1)], "#fff9da", 2)
    tail = round(2 * sin(t * 32))
    scarf = [(-3, -14), (-10, -16), (-15, -14 + tail), (-21, -17 - tail)]
    path(scarf, _INK, 5)
    path(scarf, "#f4514f", 3)
    box(-6, -23, 6, -15, _INK)
    box(-4, -25, 4, -23, _INK)
    box(-5, -22, 5, -16, "#dbe6f2")
    box(-3, -23, 5, -17, "#fffde8")
    box(2, -21, 3, -19, _INK)
    box(-1, -18, 1, -18, "#f58d72")
    box(6, -20, 10, -17, _INK)
    box(6, -19, 10, -18, "#ffc442")
    box(11, -18, 11, -18, _INK)
    box(-6, -25, 4, -22, _INK)
    box(-4, -27, 2, -26, _INK)
    box(-5, -24, 3, -23, "#e84451")
    box(-3, -26, 1, -24, "#ff7857")
    box(1, -23, 7, -22, _INK)
    box(1, -23, 6, -23, "#fc6549")
    box(-6, -15, 4, -13, _INK)
    box(-5, -15, 3, -14, "#ff564a")
    box(-5, -15, -2, -15, "#ffaf74")


def draw_pixel(t):
    """Return the RGB 640 × 360 frame at normalized presentation time t."""
    t = max(0.0, min(1.0, float(t)))
    world = _travel(t)
    lead = max(0, world - 75)
    cam = round(lead * lead / 200 if lead < 100 else lead - 50)
    px = round(world) - cam
    foot, air = _pose(world)
    frame = Image.new("RGB", (320, 180), _INK)
    d = ImageDraw.Draw(frame)
    sun = _sky(d, cam, t)
    _bay(d, cam, t, sun)
    _theatre(d, cam, t)
    _promenade(d, cam, t)
    _pearls(d, world, cam, t)
    _courier(d, px, foot, world, air, t)
    return frame.resize((640, 360), Image.Resampling.NEAREST)
