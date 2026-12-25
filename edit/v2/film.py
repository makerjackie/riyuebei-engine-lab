"""Compose a 720p or 1080p film directly from 30 Hz lossless RGB rolls."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from functools import lru_cache
from pathlib import Path
import subprocess as sp

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from atlas import ORDER, TRACKS

cv2.setNumThreads(1)
HERE = Path(__file__).parent
EDL = json.loads((HERE / "cut.json").read_text("utf8"))
NAMES = ("Three.js", "Unity", "UE5", "Godot")
ACCENT = "#ffb874"
INK = "#0e151c"
MUTED = "#b7c6d2"
WHITE = "#fffdfa"
W, H = 1280, 720


def roll_height(version, height):
    # The historical skyline is the sole 720p exception in the 1080p film.
    return H if version == "base" else height


def plan(tracks):
    if (tracks["width"], tracks["height"], tracks["fps"], EDL["fps"]) != (W, H, 30, 30):
        raise ValueError("Expected 1280x720, 30 Hz")
    lengths = {s["id"]: len(s["frames"]) for s in tracks["shots"]}
    cuts = EDL["cuts"]
    if cuts[0]["at"] != 0:
        raise ValueError("Missing opening")
    for cut, nxt in zip(cuts, cuts[1:] + [{"at": EDL["end"]}]):
        n = nxt["at"] - cut["at"]
        if cut["shot"] not in TRACKS or n < 1 or not 0 <= cut["start"] <= lengths[cut["shot"]] - n:
            raise ValueError(cut)
        if cut["layout"] == "wipe":
            left, right = cut["pair"]
            if (left == right) != bool(cut.get("before")):
                raise ValueError(cut)
            sources = [(cut.get("before", "native"), left), ("native", right)]
        elif cut["layout"] == "web":
            sources = [("native", ORDER.index("three"))]
        elif cut["layout"] in ("quad", "facts"):
            sources = [(cut.get("version", "native"), i) for i in range(4)]
        else:
            raise ValueError(cut)
        yield cut, n, sources


def ease(v):
    u = max(0, min(1, v))
    return u * u * (3 - 2 * u)


def region(cut, t, source_height=H, height=H):
    z, x, y = cut.get("zoom", (1, 0.5, 0.5))
    if "zoom" in cut and cut["shot"] != "skyline":
        z = 1 + (z - 1) * ease((t - 0.1) / 0.42)
    # Continuous, shared source coordinates avoid visible steps on a slow push-in.
    sw, sh = source_height * 16 // 9, source_height
    w, h = sw / z, sh / z
    left = min(sw - w, max(0, sw * x - w / 2))
    top = min(sh - h, max(0, sh * y - h / 2))
    d = 2 * sh / (height * z)
    return np.array([[d, 0, left + (d - 1) / 2], [0, d, top + (d - 1) / 2]], dtype=np.float64)


def panel(src, crop, size):
    step = crop[0, 0]
    if step == 2:
        return cv2.resize(src, size, interpolation=cv2.INTER_AREA)
    # Filter sub-pixel details before minification while leaving near-1:1 crops sharp.
    sigma = 0.42 * np.sqrt(max(0, step**2 - 1))
    if sigma > 0.25:
        # Only filter the visible region plus both kernels' support.
        x, y = crop[:, 2]
        left, top = max(0, int(x) - 5), max(0, int(y) - 5)
        right, bottom = int(x + size[0] * step) + 6, int(y + size[1] * step) + 6
        src = cv2.GaussianBlur(src[top:bottom, left:right], (5, 5), sigma)
        crop = crop.copy()
        crop[:, 2] -= (left, top)
    return cv2.warpAffine(
        src, crop, size, flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE
    )


class Plate:
    """Precompute the opaque mask and sparse alpha values once per cut."""

    def __init__(self, ink, mask):
        self.ink = ink
        self.opaque = cv2.compare(mask, 255, cv2.CMP_EQ)
        self.y, self.x = np.nonzero(cv2.inRange(mask, 1, 254))
        alpha = mask[self.y, self.x, None].astype(np.float32) / 255
        self.rgb = ink[self.y, self.x] * alpha
        self.remaining = 1 - alpha

    def apply(self, frame):
        cv2.copyTo(self.ink, self.opaque, frame)
        if self.x.size:
            frame[self.y, self.x] = frame[self.y, self.x] * self.remaining + self.rgb
        return frame


class Graphics:
    def __init__(self, path, height=H):
        self.path = str(path)
        self.size = height * 16 // 9, height
        self.scale = height / H

    def xy(self, *coordinates):
        return tuple(round(v * self.scale) for v in coordinates)

    @lru_cache(maxsize=64)
    def font(self, size, weight):
        f = ImageFont.truetype(self.path, round(size * self.scale))
        f.set_variation_by_axes([weight])
        return f

    def text(self, draw, xy, text, size, colour=WHITE, weight=670, align="lm"):
        font = self.font(size, weight)
        xy = self.xy(*xy)
        box = draw.textbbox(xy, text, font=font, anchor=align)
        if min(box[:2]) < 0 or box[2] > self.size[0] or box[3] > self.size[1]:
            raise ValueError((text, box))
        draw.text(xy, text, font=font, fill=colour, anchor=align)
        return box

    def badge(self, d, x, y, text, right=False, *, opaque=False):
        f = self.font(34, 750)
        w = round(f.getlength(text) / self.scale) + 38
        if right:
            x -= w
        d.rounded_rectangle(self.xy(x, y, x + w, y + 50), round(9 * self.scale),
                            fill=INK if opaque else (9, 16, 23, 215))
        d.rounded_rectangle(self.xy(x + 10, y + 12, x + 14, y + 38), round(2 * self.scale), fill=ACCENT)
        self.text(d, (x + 23, y + 23), text, 34, weight=750)

    def plate(self, cut, tables):
        layout = cut["layout"]
        im = Image.new("RGBA", self.size, INK if layout in ("facts", "web") else (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        if layout == "quad":
            d.rectangle(self.xy(639, 0, 640, H), fill=INK)
            d.rectangle(self.xy(0, 359, W, 360), fill=INK)
            for i, name in enumerate(NAMES):
                row, col = divmod(i, 2)
                y = 266 if cut["shot"] in ("skyline", "dusk", "bay") else 42
                self.badge(d, 21 + 640 * col, 360 * row + y, name)
            label = cut["label"]
            if cut.get("credits"):
                label = "拖动对比  /  riyuebei.makerjackie.com"
                d.rectangle(self.xy(0, 684, W, H), fill=INK)
                self.text(
                    d,
                    (640, 700),
                    "© MakerJackie   ·   地图 © OpenStreetMap contributors / OpenMapTiles   ·   建筑 CMAB v7   ·   AI 配音",
                    21,
                    MUTED,
                    550,
                    "mm",
                )
            w = int(self.font(32, 700).getlength(label) / (2 * self.scale)) + 23
            d.rounded_rectangle(self.xy(640 - w, 332, 640 + w, 388), round(12 * self.scale), fill=INK)
            self.text(d, (640, 358), label, 32, ACCENT, 700, "mm")
        elif layout == "wipe":
            a, b = cut["pair"]
            before = cut.get("before")
            self.badge(d, 37, 608 if cut["shot"] == "skyline" else 31,
                       "UE5 Water  ·  三版设置" if before else NAMES[a], opaque=True)
            self.badge(
                d,
                W - 37,
                608 if cut["shot"] == "skyline" else 31,
                "UE5 Water  ·  四版调校" if before else NAMES[b],
                right=True,
                opaque=True,
            )
        elif layout == "web":
            table = tables[cut["table"]]
            self.text(d, (48, 62), table["title"], 48, weight=800)
            self.text(d, (1220, 62), table["key"], 28, ACCENT, 680, "rm")
            self.badge(d, 49, 471, "Three.js  ·  落日海湾")
            for j, row in enumerate([table["head"], *table["rows"]]):
                y = 155 + 107 * j
                for k, (x, value) in enumerate(zip((493, 918, 1225), row)):
                    self.text(d, (x, y), value, 31 if not j else 38,
                              MUTED if not j else ACCENT if k == 2 else WHITE,
                              650, "lm" if k == 0 else "rm")
                d.line(self.xy(493, y + 51, 1225, y + 51), fill="#34434e", width=round(self.scale))
            for j, line in enumerate(table["notes"]):
                self.text(d, (49, 601 + 47 * j), line, 32, MUTED, 540)
        else:
            table = tables[cut["table"]]
            self.text(d, (50, 57), table["title"], 51, weight=800)
            self.text(d, (1220, 58), table["key"], 28, ACCENT, 680, "rm")
            columns = [255, 610, 940]
            for x, name in zip(columns, table["head"]):
                self.text(d, (x, 130), name, 29, MUTED, 550)
            for j, row in enumerate(table["rows"]):
                y = 205 + 108 * j
                d.line(self.xy(49, y - 48, 1230, y - 48), fill="#34434e", width=round(self.scale))
                for k, (x, name) in enumerate(zip(columns, row)):
                    size = 40 if k == 0 else 38
                    while self.font(size, 710).getlength(name) > [334, 305, 286][k] * self.scale:
                        size -= 1
                    if size < 29:
                        raise ValueError("Shorten cell " + name)
                    self.text(d, (x, y - 1), name, size, ACCENT if k == (2 if cut["table"] == 1 else 1) else WHITE, 710)
            d.line(self.xy(49, 589, 1230, 589), fill="#34434e", width=round(self.scale))
            for j, line in enumerate(table["notes"]):
                self.text(d, (50, 623 + 41 * j), line, 32, MUTED, 540)
        rgba = np.array(im)
        return Plate(rgba[:, :, :3][:, :, ::-1].copy(), rgba[:, :, 3].copy())


def composite(sources, cut, position, plate, pool=None):
    ink = plate.ink
    h, w = ink.shape[:2]
    scale = h / H
    if cut["layout"] == "web":
        frame = ink.copy()
        sy = sources[0].shape[0] / H
        src = sources[0][:, round(215 * sy):round(1102 * sy)]
        x, y, right, bottom = (round(v * scale) for v in (49, 125, 448, 449))
        cv2.resize(src, (right - x, bottom - y), dst=frame[y:bottom, x:right], interpolation=cv2.INTER_AREA)
        return frame
    if cut["layout"] == "facts":
        frame = ink.copy()
        for i, src in enumerate(sources):
            y = round((158 + 108 * i) * scale)
            x, tw, th = (round(v * scale) for v in (49, 169, 95))
            cv2.resize(src, (tw, th), dst=frame[y:y + th, x:x + tw], interpolation=cv2.INTER_AREA)
        return frame
    frame = np.empty_like(ink)
    if cut["layout"] == "wipe":
        f = (
            0.5
            + 0.34 * ease((position - 0.03) / 0.23)
            - 0.71 * ease((position - 0.30) / 0.40)
            + 0.37 * ease((position - 0.73) / 0.235)
        )
        split = round(f * w)
        frame[:, :split] = sources[0][:, :split]
        frame[:, split:] = sources[1][:, split:]
        cv2.line(frame, (split, 0), (split, h), (11, 23, 30), round(6 * scale))
        cv2.line(frame, (split, 0), (split, h), (245, 248, 255), round(3 * scale))
        cv2.circle(frame, (split, h // 2), round(12 * scale), (245, 248, 255), -1, cv2.LINE_AA)
        cv2.circle(frame, (split, h // 2), round(6 * scale), (30, 33, 29), -1, cv2.LINE_AA)
    else:
        crop = region(cut, position, sources[0].shape[0], h)
        pw, ph = w // 2, h // 2

        def render(src):
            return panel(src, crop, (pw, ph))

        panels = pool.map(render, sources) if pool else map(render, sources)
        for i, picture in enumerate(panels):
            y, x = ph * (i // 2), pw * (i % 2)
            frame[y:y + ph, x:x + pw] = picture
    return plate.apply(frame)


def frames(args, cuts, tables):
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        yield from edit(args, cuts, tables, pool)


def edit(args, cuts, tables, pool):
    titles = Graphics(args.font, args.height)
    for k, (cut, n, sources) in enumerate(cuts):
        plate = titles.plate(cut, tables)
        print(k, cut["at"], cut["layout"], cut["shot"], cut["start"], n, flush=True)
        if args.boards:
            pics = []
            for version, idx in sources:
                sheet = cv2.imread(str(args.boards / version / (cut["shot"] + ".webp")))
                if sheet is None or sheet.shape != (1440, 2560, 3):
                    raise ValueError(cut)
                y, x = (idx // 2) * H, (idx % 2) * W
                pic = sheet[y : y + H, x : x + W]
                if args.height != H and cut["layout"] == "wipe":
                    # Layout previews only. Real wipes require matching native rolls.
                    pic = cv2.resize(pic, titles.size, interpolation=cv2.INTER_CUBIC)
                pics.append(pic)
            yield composite(pics, cut, 0.64, plate)
            continue
        with ExitStack() as resources:
            reels = []
            for version, idx in sources:
                f = args.rolls / version / ORDER[idx] / (cut["shot"] + ".mkv")
                cap = cv2.VideoCapture(str(f), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
                resources.callback(cap.release)
                if not cap.isOpened() or abs(cap.get(cv2.CAP_PROP_FPS) - 30) > 0.001:
                    raise ValueError(f)
                height = roll_height(version, args.height)
                expected = (height, height * 16 // 9, 3)
                reels.append((cap, f, expected))

            # Walk from zero to avoid an ambiguous keyframe seek. Each worker
            # owns one decoder at a time. map returns the original engine order.
            def advance(reel):
                cap, f, _ = reel
                for _ in range(cut["start"]):
                    if not cap.grab():
                        raise ValueError("Short roll " + str(f))

            def read(reel):
                cap, f, expected = reel
                ok, img = cap.read()
                if not ok or img.shape != expected:
                    raise ValueError(f"Expected {expected} at frame {cut['start'] + i} of {f}")
                if abs(cap.get(cv2.CAP_PROP_POS_FRAMES) - cut["start"] - i - 1) > 0.01:
                    raise ValueError(f"Lost sync at {cut['at'] + i} of {f}")
                return img

            list(pool.map(advance, reels))
            for i in range(n):
                pics = list(pool.map(read, reels))
                yield composite(pics, cut, i / (n - 1), plate, pool)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("tracks", "font", "tables", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--boards", type=Path)
    group.add_argument("--rolls", type=Path)
    p.add_argument("--mix", type=Path)
    p.add_argument("--height", type=int, choices=(720, 1080), default=H)
    p.add_argument("--workers", type=int, choices=range(1, 5), default=4,
                   help="Parallel source reads and quadrant transforms. Encoder threads are separate.")
    args = p.parse_args()
    cuts = list(plan(json.loads(args.tracks.read_text("utf8"))))
    tables = json.loads(args.tables.read_text("utf8"))
    if args.boards:
        args.output.mkdir(parents=True, exist_ok=True)
        for i, frame in enumerate(frames(args, cuts, tables)):
            cv2.imwrite(str(args.output / f"{i:02}.jpg"), frame)
        return
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{args.height * 16 // 9}x{args.height}",
        "-r",
        "30",
        "-i",
        "-",
    ]
    if args.mix:
        cmd += ["-i", str(args.mix), "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    cmd += [
        "-filter_threads",
        "1",
        "-vf",
        "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p",
        "-c:v",
        "libx264",
        "-threads",
        "4",
        "-preset",
        "fast",
        "-crf",
        "16",
        "-g",
        "45",
        "-color_primaries",
        "bt709",
        "-colorspace",
        "bt709",
        "-color_trc",
        "bt709",
        "-movflags",
        "+faststart",
        str(args.output),
    ]
    with sp.Popen(cmd, stdin=sp.PIPE) as enc:
        for frame in frames(args, cuts, tables):
            enc.stdin.write(memoryview(frame).cast("B"))
        enc.stdin.close()
        if enc.wait():
            raise RuntimeError("ffmpeg failed")


if __name__ == "__main__":
    main()
