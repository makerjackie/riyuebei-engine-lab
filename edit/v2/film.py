"""The 720p edit reads four 30 Hz lossless RGB rolls in presentation order."""

import argparse
import json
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


def region(cut, t):
    z, x, y = cut.get("zoom", (1, 0.5, 0.5))
    if "zoom" in cut and cut["shot"] != "skyline":
        z = 1 + (z - 1) * ease((t - 0.1) / 0.42)
    # Continuous, shared source coordinates avoid visible steps on a slow push-in.
    w, h = W / z, H / z
    left = min(W - w, max(0, W * x - w / 2))
    top = min(H - h, max(0, H * y - h / 2))
    d = 2 / z
    return np.array([[d, 0, left + (d - 1) / 2], [0, d, top + (d - 1) / 2]], dtype=np.float64)


def panel(src, crop):
    if crop[0, 0] == 2:
        return cv2.resize(src, (640, 360), interpolation=cv2.INTER_AREA)
    # Filter sub-pixel details before minification while leaving near-1:1 crops sharp.
    sigma = 0.42 * np.sqrt(crop[0, 0] ** 2 - 1)
    if sigma > 0.25:
        src = cv2.GaussianBlur(src, (5, 5), sigma)
    return cv2.warpAffine(
        src, crop, (640, 360), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE
    )


class Graphics:
    def __init__(self, path):
        self.path = str(path)

    @lru_cache(maxsize=64)
    def font(self, size, weight):
        f = ImageFont.truetype(self.path, size)
        f.set_variation_by_axes([weight])
        return f

    def text(self, draw, xy, text, size, colour=WHITE, weight=670, align="lm"):
        font = self.font(size, weight)
        box = draw.textbbox(xy, text, font=font, anchor=align)
        if min(box[:2]) < 0 or box[2] > W or box[3] > H:
            raise ValueError((text, box))
        draw.text(xy, text, font=font, fill=colour, anchor=align)
        return box

    def badge(self, d, x, y, text, right=False, *, opaque=False):
        f = self.font(34, 750)
        w = round(f.getlength(text)) + 38
        if right:
            x -= w
        d.rounded_rectangle((x, y, x + w, y + 50), radius=9, fill=INK if opaque else (9, 16, 23, 215))
        d.rounded_rectangle((x + 10, y + 12, x + 14, y + 38), radius=2, fill=ACCENT)
        self.text(d, (x + 23, y + 23), text, 34, weight=750)

    def plate(self, cut, tables):
        layout = cut["layout"]
        im = Image.new("RGBA", (W, H), INK if layout in ("facts", "web") else (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        if layout == "quad":
            d.rectangle((639, 0, 640, H), fill=INK)
            d.rectangle((0, 359, W, 360), fill=INK)
            for i, name in enumerate(NAMES):
                row, col = divmod(i, 2)
                y = 266 if cut["shot"] in ("skyline", "dusk", "bay") else 42
                self.badge(d, 21 + 640 * col, 360 * row + y, name)
            label = cut["label"]
            if cut.get("credits"):
                label = "开源  /  makerjackie/riyuebei-engine-lab"
                d.rectangle((0, 684, W, H), fill=INK)
                self.text(
                    d,
                    (640, 700),
                    "© MakerJackie   ·   地图 © OpenStreetMap contributors / OpenMapTiles   ·   建筑 CMAB v7   ·   AI 配音",
                    21,
                    MUTED,
                    550,
                    "mm",
                )
            w = int(self.font(32, 700).getlength(label) / 2) + 23
            d.rounded_rectangle((640 - w, 332, 640 + w, 388), 12, fill=INK)
            self.text(d, (640, 358), label, 32, ACCENT, 700, "mm")
        elif layout == "wipe":
            a, b = cut["pair"]
            before = cut.get("before")
            self.badge(d, 37, 608 if cut["shot"] == "skyline" else 31, "UE5  ·  上版手写海水" if before else NAMES[a], opaque=True)
            self.badge(
                d,
                W - 37,
                608 if cut["shot"] == "skyline" else 31,
                "UE5  ·  原生海洋" if before else NAMES[b],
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
                d.line((493, y + 51, 1225, y + 51), fill="#34434e", width=1)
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
                d.line((49, y - 48, 1230, y - 48), fill="#34434e", width=1)
                for k, (x, name) in enumerate(zip(columns, row)):
                    size = 40 if k == 0 else 38
                    while self.font(size, 710).getlength(name) > [334, 305, 286][k]:
                        size -= 1
                    if size < 29:
                        raise ValueError("Shorten cell " + name)
                    self.text(d, (x, y - 1), name, size, ACCENT if k == (2 if cut["table"] == 1 else 1) else WHITE, 710)
            d.line((49, 589, 1230, 589), fill="#34434e")
            for j, line in enumerate(table["notes"]):
                self.text(d, (50, 623 + 41 * j), line, 32, MUTED, 540)
        rgba = np.array(im)
        return rgba[:, :, :3][:, :, ::-1].copy(), rgba[:, :, 3].copy()


def composite(sources, cut, position, plate):
    ink, mask = plate
    if cut["layout"] == "web":
        frame = ink.copy()
        frame[125:449, 49:448] = cv2.resize(sources[0][:, 215:1102], (399, 324), interpolation=cv2.INTER_AREA)
        return frame
    if cut["layout"] == "facts":
        frame = ink.copy()
        for i, src in enumerate(sources):
            y = 158 + 108 * i
            frame[y : y + 95, 49:218] = cv2.resize(src, (169, 95), interpolation=cv2.INTER_AREA)
        return frame
    if cut["layout"] == "wipe":
        f = (
            0.5
            + 0.34 * ease((position - 0.03) / 0.23)
            - 0.71 * ease((position - 0.30) / 0.40)
            + 0.37 * ease((position - 0.73) / 0.235)
        )
        split = round(f * W)
        frame = sources[0].copy()
        frame[:, split:] = sources[1][:, split:]
        cv2.line(frame, (split, 0), (split, H), (11, 23, 30), 6)
        cv2.line(frame, (split, 0), (split, H), (245, 248, 255), 3)
        cv2.circle(frame, (split, 360), 12, (245, 248, 255), -1, cv2.LINE_AA)
        cv2.circle(frame, (split, 360), 6, (30, 33, 29), -1, cv2.LINE_AA)
    else:
        frame = np.empty((H, W, 3), np.uint8)
        crop = region(cut, position)
        for i, src in enumerate(sources):
            y, x = 360 * (i // 2), 640 * (i % 2)
            frame[y : y + 360, x : x + 640] = panel(src, crop)
    # Only the badge backings are translucent, so limit blending to those pixels.
    cv2.copyTo(ink, cv2.compare(mask, 255, cv2.CMP_EQ), frame)
    coords = cv2.findNonZero(cv2.inRange(mask, 1, 254))
    if coords is not None:
        x, y = coords.reshape(-1, 2).T
        weight = mask[y, x, None].astype(np.float32) / 255
        frame[y, x] = frame[y, x] * (1 - weight) + ink[y, x] * weight
    return frame


def frames(args, cuts, tables):
    titles = Graphics(args.font)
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
                pics.append(sheet[y : y + H, x : x + W])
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
                # Always walk from the beginning. A Matroska keyframe seek
                # may land on a different presentation index in a paired roll.
                for _ in range(cut["start"]):
                    if not cap.grab():
                        raise ValueError("Short roll " + str(f))
                reels.append(cap)
            for i in range(n):
                pics = []
                for cap in reels:
                    ok, img = cap.read()
                    if (
                        not ok
                        or img.shape != (H, W, 3)
                        or abs(cap.get(cv2.CAP_PROP_POS_FRAMES) - cut["start"] - i - 1) > 0.01
                    ):
                        raise ValueError(f"Lost sync at {cut['at'] + i}")
                    pics.append(img)
                yield composite(pics, cut, i / (n - 1), plate)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("tracks", "font", "tables", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--boards", type=Path)
    group.add_argument("--rolls", type=Path)
    p.add_argument("--mix", type=Path)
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
        "1280x720",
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
            enc.stdin.write(frame.tobytes())
        enc.stdin.close()
        if enc.wait():
            raise RuntimeError("ffmpeg failed")


if __name__ == "__main__":
    main()
