# SPDX-License-Identifier: MIT
"""Cut the 720p film from six local, synchronized four-panel reels."""

import argparse
import json
import math
import os
import re
import subprocess as sp
from contextlib import ExitStack
from functools import cached_property, lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
from pixel import draw_pixel
from timeline import FPS, PLAN, TRACKS, bounds, caption_at, load, source_position

W, H, V = 1280, 720, 652
ink = "#0C1924"
paper = "#F9FBF7"
sky = "#AEBEC9"
amber = "#FFCF68"
mint = "#7BE3CE"
blue = "#86BCFF"
pink = "#FFAA93"
brands = ["Three.js", "Unity", "UE5", "Godot"]
versions = ["r188", "6.3 LTS", "5.9.0", "4.8"]
picks = [
    ("Three.js", "网页看模型", "拖动旋转 · 交互展示", mint),
    ("Unity", "手机跑酷", "安卓与 iOS · 跨平台", blue),
    ("Godot", "像素横版", "地图拼接 · 角色动画", pink),
    ("UE5", "写实漫游", "电脑端 · 动态光影", amber),
]

SAMPLES = [
    0.51,
    8.29,
    10.4,
    14.4,
    18.9,
    25.19,
    26.30,
    27.18,
    27.89,
    32,
    38.1,
    39.5,
    41.8,
    46.8,
    49.8,
    52,
    56,
    58,
    61.2,
    65.5,
    68.5,
    77.9,
    79.58,
    84.78,
    90.4,
    96.87,
    104,
    111.9,
    116.30,
]


class Reel:
    """Decode one 2×2 frame shared by all four panels."""

    def __init__(self, media, name):
        self.path = media / (name + ".mp4")
        self.c = cv2.VideoCapture(str(self.path))
        self.n = TRACKS[name]
        self.current = -1
        self.frame = None
        info = tuple(
            self.c.get(key)
            for key in (
                cv2.CAP_PROP_FRAME_WIDTH,
                cv2.CAP_PROP_FRAME_HEIGHT,
                cv2.CAP_PROP_FPS,
                cv2.CAP_PROP_FRAME_COUNT,
            )
        )
        if info != (2560, 1440, FPS, self.n):
            self.c.release()
            raise ValueError(f"Unexpected reel {self.path} (width, height, fps, frames) = {info}")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.c.release()

    def get(self, u):
        target = round((self.n - 1) * u)
        if target == self.current:
            return self.frame
        if target < self.current or target > self.current + 6:
            if not self.c.set(cv2.CAP_PROP_POS_FRAMES, target):
                raise ValueError(f"Cannot seek {self.path} to frame {target}")
            self.current = target - 1
        while self.current < target:
            if not self.c.grab():
                raise ValueError(f"Missing frame {self.current + 1} of {self.path}")
            self.current += 1
        ok, self.frame = self.c.retrieve()
        if not ok:
            raise ValueError(f"Cannot decode frame {target} of {self.path}")
        return self.frame


def ease(t):
    t = max(0, min(t, 1))
    return t * t * (3 - 2 * t)


def zoom(a, z, cx, cy):
    w, h = 1280 / z, 652 / z
    x = max(0, min(1280 - w, 1280 * cx - w / 2))
    y = max(0, min(720 - h, 720 * cy - h / 2))
    return cv2.warpAffine(
        a,
        np.float32([[w / 640, 0, x + 0.5], [0, h / 326, y + 0.5]]),
        (640, 326),
        flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_REPLICATE,
    )


def pointer(d, x, y):
    shape = [
        (x, y),
        (x + 2, y + 44),
        (x + 13, y + 33),
        (x + 22, y + 50),
        (x + 31, y + 45),
        (x + 22, y + 29),
        (x + 38, y + 27),
    ]
    d.polygon(shape, fill=paper, outline=ink, width=3)


def pano(v, v2, u):
    im = rgb(size(pane(v, 2), 800, 450))
    m = round(ease((u - 0.35) / 0.33) * 800)
    if m:
        b = rgb(size(pane(v2, 2), 800, 450))
        im.paste(b.crop((0, 0, m, 450)), (0, 0))
    d = ImageDraw.Draw(im)
    if m and m < 800:
        d.line((m, 0, m, 450), fill=amber, width=4)
    for x, y, i, j in ((25, 25, 1, 1), (775, 25, -1, 1), (25, 425, 1, -1), (775, 425, -1, -1)):
        d.line((x + i * 36, y, x, y, x, y + 32), fill=paper, width=3)
    d.line((112, 395, 688, 395), fill=sky, width=2)
    pos = 112 + int(576 * ease(u))
    d.line((112, 395, pos, 395), fill=amber, width=5)
    d.ellipse((pos - 8, 387, pos + 8, 403), fill=amber)
    return im


@lru_cache(maxsize=3)
def back(k):
    arr = np.zeros((720, 1280, 3), np.uint8)
    y, x = np.mgrid[:720, :1280]
    a = np.clip(1 - np.hypot((x - 960) / 1120, (y - 240) / 760), 0, 1)
    for i, col in enumerate([(12, 24, 34), (20, 49, 64), (47, 43, 60)][k]):
        arr[:, :, i] = [7, 18, 29][i] + col * a
    return Image.fromarray(arr)


def rr(d, b, r=10, c=ink, stroke=None, width=1):
    d.rounded_rectangle(b, r, c, outline=stroke, width=width)


def rgb(v):
    return Image.fromarray(cv2.cvtColor(v, cv2.COLOR_BGR2RGB))


def size(v, w, h):
    return cv2.resize(v, (w, h), interpolation=cv2.INTER_LINEAR)


def pane(v, idx):
    x = idx % 2 * 1280
    y = idx // 2 * 720
    return v[y : y + 720, x : x + 1280]


class Editor:
    def __init__(self, data, media, font_path, *, burn=True, ai_voice=False):
        self.data, self.media, self.font_path = data, media, font_path
        self.burn, self.ai_voice = burn, ai_voice
        self.font = lru_cache(maxsize=120)(self._font)

    def _font(self, size, w=710):
        f = ImageFont.truetype(str(self.font_path), size)
        try:
            axes = f.get_variation_axes()
        except OSError:
            return f
        if axes:
            values = [axis["default"] for axis in axes]
            for i, axis in enumerate(axes):
                if len(axes) == 1 or b"weight" in axis["name"].lower():
                    values[i] = max(axis["minimum"], min(axis["maximum"], w))
            f.set_variation_by_axes(values)
        return f

    def txt(self, d, x, y, t, n=25, c=paper, w=710, a="lm"):
        f = self.font(n, w)
        r = d.textbbox((x, y), t, font=f, anchor=a)
        if r[0] < 0 or r[2] > W or r[1] < 0 or r[3] > H:
            raise ValueError((r, t))
        d.text((x, y), t, fill=c, font=f, anchor=a)

    def label(self, d, x, y, k, chosen=False, detail=False, level=1):
        name = brands[k] if k != 2 or not chosen else "虚幻引擎 5"
        flag = "网页 3D 库" if k == 0 and detail else versions[k]
        n = round(25 + 11 * level) if chosen else 25
        n2 = round(18 + 5 * level) if chosen else 18
        w = int(self.font(n, 770).getlength(name))
        f = int(self.font(n2, 550).getlength(flag))
        rr(d, (x, y, x + 52 + w + f, y + n + 16), 9, amber if chosen else ink)
        self.txt(d, x + 13, y + (n + 16) / 2, name, n, ink if chosen else paper, 770)
        self.txt(d, x + w + 39, y + 1 + (n + 16) / 2, flag, n2, "#253338" if chosen else "#DFEBF1", 550)

    def sub(self, d, line):
        d.rectangle((0, V, 1279, 719), fill=ink)
        if not self.burn or not line:
            return
        n = 44
        while n > 18 and self.font(n, 735).getlength(line) > 1120:
            n -= 1
        f = self.font(n, 735)
        chunks = re.split(r"(Three[.]js|Godot|Unity|虚幻 5|相机轨道|岸线|接缝|水纹)", line)
        w = [f.getlength(item) for item in chunks]
        x = (W - sum(w)) / 2
        for j, it in enumerate(chunks):
            if it:
                self.txt(d, round(x), 680, it, n, amber if j % 2 else paper, 735)
            x += w[j]

    def quad(self, v, entry, t, u, line):
        _, _, _, z, cx, cy, _ = entry
        dst = Image.new("RGB", (W, H), ink)
        d = ImageDraw.Draw(dst)
        sel = -1
        q = 0
        for lo, hi, j in self.data["zooms"]:
            if lo <= t < hi:
                sel = j
                h = min(0.39, (hi - lo) * 0.36)
                q = min(
                    1 if any(e == lo for _, e, _ in self.data["zooms"]) else ease((t - lo) / h),
                    1 if any(s == hi for s, _, _ in self.data["zooms"]) else ease((hi - t) / h),
                )
                break
        detail = t < 24.5
        for k in range(4):
            if q >= 0.9999:
                break
            X = 640 * (k % 2)
            Y = 326 * (k // 2)
            p = pane(v, k)
            r = ease((u - 0.07) / 0.28) if z > 1 else 0
            a = (
                zoom(p, 1 + (z - 1) * r, 0.5 + (cx - 0.5) * r, 0.5 + (cy - 0.5) * r)
                if r > 0.005
                else size(p[34:686], 640, 326)
            )
            dst.paste(rgb(a), (X, Y))
            d.rectangle((X, Y, X + 639, Y + 325), outline="#101B22", width=1)
            self.label(d, X + 14, Y + 13, k, False, detail)
        if q > 0 and sel >= 0:
            k = sel
            w = round(640 * (1 + q))
            h = round(326 * (1 + q))
            x = (1280 - w) * (k % 2)
            y = (652 - h) * (k // 2)
            p = pane(v, k)
            r = ease((u - 0.07) / 0.28) if z > 1 else 0
            c = 1 + (z - 1) * r * (1 - 0.16 * q)
            if c <= 1.003:
                a = size(p[34:686], w, h)
            else:
                fw = 1280 / c
                fh = 652 / c
                sx = min(1280 - fw, max(0, 1280 * (0.5 + (cx - 0.5) * r) - fw / 2))
                sy = min(720 - fh, max(0, 720 * (0.5 + (cy - 0.5) * r) - fh / 2))
                a = cv2.warpAffine(
                    p,
                    np.float32([[fw / w, 0, sx + 0.5], [0, fh / h, sy + 0.5]]),
                    (w, h),
                    flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                    borderMode=cv2.BORDER_REPLICATE,
                )
            dst.paste(rgb(a), (x, y))
            if q < 0.96:
                d.rectangle((x, y, x + w - 1, y + h - 1), outline=amber, width=4)
            self.label(d, x + 14 + round(8 * q), y + 13 + round(6 * q), k, True, detail, q)
        if 17.60 <= t < 24.45:
            rr(d, (430, 265, 850, 332), 11, ink)
            self.txt(d, 640, 296, "珠海日月贝  ·  个人试做", 30, amber, 680, "mm")
        self.sub(d, line)
        return dst

    def render_web(self, v, u):
        im = Image.new("RGB", (800, 450), ink)
        d = ImageDraw.Draw(im)
        im.paste(rgb(size(pane(v, 0)[30:700], 800, 415)), (0, 35))
        d.rectangle([0, 0, 799, 35], fill="#D5E2E8")
        for j in range(3):
            d.ellipse((14 + j * 20, 12, 25 + j * 20, 23), fill=("#497982", "#74A6AD", "#8FB7BF")[j])
        d.text((400, 18), "珠海大剧院   /   三维展示", anchor="mm", fill=ink, font=self.font(17, 680))
        p = ease((u - 0.11) / 0.64)
        a = round(236 + 265 * p)
        b = round(260 - 50 * math.sin(p * math.pi))
        if 0.09 < u < 0.85:
            d.arc((222, 192, 605, 318), start=153, end=398, fill="#F0FFF9", width=3)
            d.ellipse((a - 14, b - 14, a + 14, b + 14), outline=mint, width=5)
        pointer(d, a, b)
        return im

    def render_mobile(self, v, u):
        im = rgb(size(pane(v, 1), 800, 450))
        d = ImageDraw.Draw(im)
        horizon = 280
        d.polygon([(326, horizon), (474, horizon), (735, 449), (65, 449)], fill="#344352")
        for side in (-1, 1):
            d.line((400 + side * 75, horizon, 400 + side * 339, 450), fill="#F6E5B4", width=6)
            for j in range(7):
                p = ((j + u * 13) % 7) / 7
                q = p**2
                x = 400 + side * (26 + 88 * q)
                y = horizon + q * 169
                d.line((x, y, x + side * (2 + q * 10), y + 3 + q * 16), fill="#FAF8E9", width=3)
        for j in range(7):
            p = ((j + u * 10) % 7) / 7
            q = p * p
            x = 400 + math.sin(2 * math.pi * (u * 1.65 + 0.065 * (1 - q))) * (40 + 125 * q)
            y = horizon + q * 170 - 6 - 22 * q
            a = 3 + 13 * q
            if q < 0.66:
                d.ellipse(
                    (x - a * 0.68, y - a, x + a * 0.68, y + a),
                    fill="#FFBB34",
                    outline="#FFF9BD",
                    width=2,
                )
        x = 400 + math.sin(2 * math.pi * u * 1.65) * 160
        ph = u * math.pi * 19
        h = max(0, math.sin(math.pi * 3 * u)) ** 7 * 41
        y = 368 + abs(math.sin(ph)) * 4 - h
        d.ellipse((x - 32, 411, x + 32, 424), fill="#223240")
        for s in [-1, 1]:
            w = math.sin(ph) * s
            d.line(
                [
                    (x + s * 5, y + 8),
                    (x + s * 9 + w * 7, y + 26 - w * 8),
                    (x + s * 12 + w * 6, y + 43 - abs(w) * 12),
                ],
                fill="#18263F",
                width=11,
                joint="curve",
            )
            d.line(
                [
                    (x + s * 10, y - 15),
                    (x + s * 19 - w * 2, y - 4),
                    (x + s * 22 + w * 6, y + 4 + w * 12),
                ],
                fill="#FF992C",
                width=8,
                joint="curve",
            )
        rr(d, (x - 14, y - 23, x + 14, y + 12), 7, "#FF642E", "#722B22", 2)
        rr(d, (x - 11, y - 15, x + 11, y + 8), 4, "#215265", paper, 1)
        d.ellipse((x - 15, y - 47, x + 15, y - 17), fill="#FEFCDE", outline=ink, width=3)
        rr(d, (x - 13, y - 42, x + 13, y - 31), 4, "#264452")
        rr(d, (27, 24, 160, 67), 18, ink)
        d.text((94, 45), str(round(40 + u * 116)) + " m", font=self.font(24), anchor="mm", fill=paper)
        for k in (58, 740):
            d.ellipse((k - 27, 342, k + 27, 396), fill=ink, outline=paper, width=2)
            d.text((k, 367), "‹" if k < 100 else "›", fill=paper, font=self.font(38), anchor="mm")
        return im

    def recommend(self, i, rs, t, u, line):
        k = i - 8
        brand, kind, desc, accent = picks[k]
        im = back(1 if k != 2 else 2).copy()
        d = ImageDraw.Draw(im)
        title = "应用示意" if k != 3 else "实机片段"
        self.txt(d, 58, 75, "我的选型建议", 26, sky, 650)
        self.txt(d, 1215, 75, f"{title}     /     0{k + 1}   —   04", 23, sky, 630, "rm")
        d.line((58, 111, 1220, 111), fill="#536570", width=1)
        x = round(56 - 22 * (1 - ease(t / 0.48)))
        self.txt(d, x, 220, kind, 47, paper, 750)
        self.txt(d, x, 316, brand, 68, accent, 820)
        d.rectangle([x, 380, x + round(92 * ease(t / 0.7)), 386], fill=accent)
        self.txt(d, x, 435, desc, 25, paper, 570)
        for n in range(4):
            xx = 59 + n * 72
            d.rounded_rectangle((xx, 541, xx + 61, 549), 4, fill=accent if n == k else "#567080")
        if k == 2:
            board = draw_pixel(u).resize((800, 450), Image.Resampling.NEAREST)
        else:
            v = rs[0].get(u)
            if k == 0:
                board = self.render_web(v, u)
            elif k == 1:
                board = self.render_mobile(v, u)
            else:
                board = pano(v, rs[1].get(u), u)
        y = 151 + round(12 * (1 - ease(t / 0.4)))
        rr(d, (414, y - 4, 1222, y + 454), 17, "#132530", accent, 2)
        imgmask = Image.new("L", (800, 450))
        ImageDraw.Draw(imgmask).rounded_rectangle((0, 0, 799, 449), 13, fill=255)
        im.paste(board, (418, y), imgmask)
        self.sub(d, line)
        return im

    @cached_property
    def end_thumbs(self):
        frames = []
        for k in (0, 1, 2, 3):
            if k == 2:
                img = draw_pixel(0.6)
            else:
                with Reel(self.media, ["skyline", "plaza", "", "dusk"][k]) as reel:
                    v = reel.get(0.68)
                img = (
                    self.render_web(v, 0.6)
                    if k == 0
                    else self.render_mobile(v, 0.6)
                    if k == 1
                    else rgb(pane(v, 2))
                )

            frames.append(ImageOps.fit(img, (214, 152), method=Image.Resampling.LANCZOS))
        return frames

    def summary(self, i, rs, t, u, line):
        im = back(1).copy()
        d = ImageDraw.Draw(im)
        end = i == 12
        self.txt(
            d, 56, 78, "同一座日月贝，四种做法" if end else "做不同的项目，怎么选？", 42, paper, 780
        )
        self.txt(d, 1220, 80, "个人建议   /   按项目选择", 23, mint, 630, "rm")
        v = rs[0].get(u)
        for k, (brand, kind, desc, c) in enumerate(picks):
            y = 156 + (k // 2) * 211
            x = 55 + (k % 2) * 590
            if not end:
                y += round(24 * (1 - ease((t - k * 0.12) / 0.45)))
            rr(d, (x, y, x + 568, y + 189), 15, "#122737", "#41606F", 1)
            thumb = pane(v, [0, 1, 3, 2][k])
            thumb = rgb(size(thumb[45:665, 208:1072], 214, 152))
            im.paste(self.end_thumbs[k] if end else thumb, (x + 18, y + 18))
            self.txt(d, x + 259, y + 66, kind, 32, paper, 660)
            if end or t > 3.28 + k * 0.36:
                self.txt(d, x + 259, y + 126, brand, 35, c, 800)
            else:
                for j in range(3):
                    z = x + 262 + j * 21
                    d.ellipse((z, 122 + y, z + 10, 132 + y), fill=c)
        if not end:
            self.sub(d, line)
        else:
            self.txt(
                d,
                640,
                616,
                "画面 © MakerJackie   ·   "
                + ("旁白由 AI 生成   ·   " if self.ai_voice else "")
                + "地图 © OpenStreetMap contributors / OpenMapTiles  (ODbL)",
                19,
                sky,
                520,
                "mm",
            )
            self.txt(
                d,
                640,
                654,
                "OpenFreeMap   ·   地形 Mapzen   ·   建筑改编自 CMAB v7  /  Yecheng Zhang, Huimin Zhao & Ying Long  (CC BY 4.0)",
                18,
                sky,
                520,
                "mm",
            )
        return im

    def shot(self, index, samples=None):
        entry = self.data["scene"][index]
        start, track, *_, mode = entry
        a, end = bounds(self.data, index)
        seq = range(a, end) if samples is None else [n for n in samples if a <= n < end]
        if not seq:
            return
        with ExitStack() as stack:
            reels = [] if mode == 10 else [stack.enter_context(Reel(self.media, track))]
            if mode == 11:
                reels.append(stack.enter_context(Reel(self.media, "dusk")))
            for n in seq:
                t = n / FPS
                u = (n - a) / (end - a - 1)
                line = caption_at(self.data, n)
                if mode == 0:
                    atlas = reels[0].get(source_position(index, u))
                    yield self.quad(atlas, entry, t, u, line)
                elif mode in (7, 12):
                    yield self.summary(mode, reels, t - start, u, line)
                else:
                    yield self.recommend(mode, reels, t - start, u, line)

    def board(self, path):
        samples = [round(s * FPS) for s in SAMPLES]
        canvas = Image.new("RGB", (1440, 202 * math.ceil(len(samples) / 4)), ink)
        n = 0
        for i in range(len(self.data["scene"])):
            for im in self.shot(i, samples):
                canvas.paste(
                    im.resize((360, 202), Image.Resampling.LANCZOS), (360 * (n % 4), 202 * (n // 4))
                )
                n += 1
        canvas.save(path, quality=92)

    def movie(self, path, audio=None, copy_audio=False):
        duration = self.data["end"]
        cmd = [
            "ffmpeg",
            "-v",
            "warning",
            "-nostdin",
            "-n",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{W}x{H}",
            "-r",
            str(FPS),
            "-i",
            "-",
        ]
        if audio:
            if not audio.is_file():
                raise FileNotFoundError(audio)
            cmd += ["-protocol_whitelist", "file,pipe", "-i", str(audio.resolve())]
        cmd += ["-map", "0:v:0"]
        if audio:
            cmd += ["-map", "1:a:0"]
            if copy_audio:
                stream = probe(audio, "a:0")
                if stream["codec_name"] != "aac" or abs(float(stream["duration"]) - duration) > 1 / FPS:
                    raise ValueError("Audio copy needs a complete AAC mix within one frame of the cut")
                cmd += ["-c:a", "copy"]
            else:
                cmd += [
                    "-af",
                    f"aresample=48000,apad,atrim=end_sample={round(duration * 48000)}",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                ]
        cmd += [
            "-map_metadata",
            "-1",
            "-map_chapters",
            "-1",
            "-vf",
            "scale=out_color_matrix=bt709,format=yuv420p",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-c:v",
            "libx264",
            "-threads",
            "3",
            "-preset",
            "veryfast",
            "-crf",
            "16",
            "-g",
            "45",
            "-movflags",
            "+faststart",
            str(path),
        ]
        frames = 0
        with sp.Popen(cmd, stdin=sp.PIPE) as proc:
            for i, entry in enumerate(self.data["scene"]):
                for image in self.shot(i):
                    proc.stdin.write(image.tobytes())
                    frames += 1
                print(entry[2], frames, flush=True)
        if proc.returncode:
            raise sp.CalledProcessError(proc.returncode, cmd)
        stream = probe(path, "v:0")
        if (
            frames != round(duration * FPS)
            or int(stream["nb_frames"]) != frames
            or (stream["width"], stream["height"], stream["avg_frame_rate"]) != (W, H, f"{FPS}/1")
        ):
            raise ValueError("Encoded video does not match the cut")
        if audio and abs(float(probe(path, "a:0")["duration"]) - duration) > 1 / FPS:
            raise ValueError("Audio and video durations differ")


def probe(path, selector):
    raw = sp.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file,pipe",
            "-select_streams",
            selector,
            "-show_entries",
            "stream=codec_name,width,height,avg_frame_rate,nb_frames,duration",
            "-of",
            "json",
            str(path.resolve()),
        ]
    )
    streams = json.loads(raw)["streams"]
    if not streams:
        raise ValueError(f"Missing {selector} in {path}")
    return streams[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--media", type=Path, required=True, help="folder containing six native atlas MP4s"
    )
    parser.add_argument("--font", type=Path, required=True, help="local CJK font")
    parser.add_argument("--plan", type=Path, default=PLAN)
    parser.add_argument("--audio", type=Path, help="optional local recording or final mix")
    parser.add_argument(
        "--copy-audio", action="store_true", help="remux a complete AAC mix without encoding"
    )
    parser.add_argument(
        "--ai-voice", action="store_true", help="credit an AI narration on the final card"
    )
    parser.add_argument("--no-burn", action="store_true", help="omit the burned-in subtitle layer")
    parser.add_argument("--board", action="store_true", help="make a JPEG sheet instead of a movie")
    parser.add_argument("--output", type=Path, required=True, help="new .mp4 or .jpg file")
    args = parser.parse_args()
    if args.output.suffix.lower() != (".jpg" if args.board else ".mp4"):
        parser.error("use .jpg for a board or .mp4 for a film")
    if args.copy_audio and not args.audio:
        parser.error("--copy-audio requires --audio")
    if not args.font.is_file():
        parser.error("provide a local font file")
    if args.output.exists() or args.output.is_symlink():
        parser.error("choose a new output file")
    cv2.setNumThreads(1)
    editor = Editor(
        load(args.plan), args.media, args.font, burn=not args.no_burn, ai_voice=args.ai_voice
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent) as tmp:
        path = Path(tmp) / args.output.name
        if args.board:
            editor.board(path)
        else:
            editor.movie(path, args.audio, args.copy_audio)
        # Publish only a complete result, without replacing an existing cut.
        os.link(path, args.output)


if __name__ == "__main__":
    main()
