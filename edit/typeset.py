# SPDX-License-Identifier: MIT
"""Typography and timing for a 1280 x 720 editorial cut. Colours are sRGB."""

from functools import lru_cache
from math import cos, pi
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

NAMES = {"unity": "Unity", "unreal": "UE5", "three": "Three.js", "godot": "Godot"}
META = {
    "unity": "6.3   /   URP",
    "unreal": "5.9   /   LUMEN",
    "three": "R188   /   WEBGL 2",
    "godot": "4.8   /   FORWARD+",
}
ORDER = ["three", "godot", "unity", "unreal"]
WHITE = (252, 250, 245)
SOFT = (222, 224, 228)
INK = (17, 19, 22)
ORANGE = (255, 154, 90)
ORANGE_BGR = ORANGE[::-1]
W, H = 1280, 720


def clamp(t):
    return min(1.0, max(0.0, t))


def ease(t):
    return 0.5 - 0.5 * cos(pi * clamp(t))


class Lettering:
    def __init__(self, fontfile):
        self.fontfile = Path(fontfile)
        self.font = lru_cache(maxsize=42)(self._font)
        self.letters = lru_cache(maxsize=150)(self._letters)
        self._bottom = 1.0 - 0.87 * np.linspace(0, 1, 340, dtype=np.float32) ** 1.35
        self._top = 1.0 - 0.40 * np.linspace(1, 0, 146, dtype=np.float32) ** 1.65

    def _font(self, size, weight):
        font = ImageFont.truetype(str(self.fontfile), size)
        font.set_variation_by_axes([weight])
        return font

    def _letters(self, text, size, weight):
        # Only glyph coverage is cached. Each plate is composited onto the
        # original moving frames, never onto the previous output frame.
        font = self.font(size * 2, weight)
        x, y, right, bottom = font.getbbox(text)
        canvas = Image.new("L", (right - x + 4, bottom - y + 4))
        ImageDraw.Draw(canvas).text((2 - x, 2 - y), text, font=font, fill=255)
        bounds = canvas.getbbox()
        if not bounds:
            raise ValueError("empty text")
        glyph = canvas.crop(bounds)
        width = round(glyph.width / 2)
        height = round(glyph.height / 2)
        return (
            np.asarray(glyph.resize((width, height), Image.Resampling.LANCZOS), dtype=np.float32)[
                :, :, None
            ]
            / 255.0
        )

    def text(self, text, x, y, size, weight=600, colour=WHITE, anchor="l", opacity=1, shadow=False):
        if not text or opacity <= 0:
            return
        glyph = self.letters(text, size, weight)
        h, w, _ = glyph.shape
        if anchor == "r":
            x -= w
        elif anchor == "c":
            x -= w / 2
        x, y = round(x), round(y)
        if x < 0 or x + w > W or y < 0 or y + h > H:
            raise ValueError(f"Title outside frame: {text} {x} {y} {w} {h}")
        if shadow:
            self._paint(x, y + 2, (0, 0, 0), opacity * 0.55 * glyph)
        self._paint(x, y, colour, glyph if opacity == 1 else glyph * opacity)

    def _paint(self, x, y, colour, mask):
        region = self.image[y : y + mask.shape[0], x : x + mask.shape[1]]
        region[:] = region * (1 - mask) + np.asarray(colour[::-1], np.float32) * mask

    def panel(self, x, y, w, h, colour=INK, alpha=1):
        tile = self.image[y : y + h, x : x + w]
        if alpha == 1:
            tile[:] = colour[::-1]
        elif alpha > 0:
            bias = np.full_like(tile, colour[::-1])
            cv2.addWeighted(tile, 1 - alpha, bias, alpha, 0, dst=tile)

    def fade(self, start, values):
        block = self.image[start : start + len(values)]
        block[:] = block * values[:, None, None]

    def title(self, cut, t, length):
        entrance = 1 - (1 - clamp((t + 1) / 11)) ** 3
        offset = int(12 * (1 - entrance))
        mode = cut["mode"]
        if mode == "divide":
            entrance *= ease((length * 0.53 - t) / 16)
            if entrance <= 0:
                return
            self.fade(H - len(self._bottom), 1.0 - (1.0 - self._bottom) * entrance)
        else:
            self.fade(H - len(self._bottom), self._bottom)
        engine = cut["engines"][0]
        heading = cut["title"]
        caption = cut["caption"]
        if mode in ("intro", "decision"):
            size = 59 if mode == "intro" else 53
            self.panel(92, 482, 62, 5, ORANGE)
            self.text(heading, 91, 506 + offset, size, 800, opacity=entrance, shadow=True)
            self.text(caption, 94, 593 + offset, 31, 540, WHITE, opacity=entrance, shadow=True)
        elif mode == "feature":
            self.panel(93, 472, 7, 66, ORANGE)
            self.text(NAMES[engine], 120, 472 + offset, 68, 825, opacity=entrance, shadow=True)
            self.text(heading, 93, 565 + offset, 44, 680, WHITE, opacity=entrance, shadow=True)
            self.text(caption, 1187, 583 + offset, 26, 570, SOFT, "r", entrance, True)
        elif mode == "cost":
            self.text(heading, 91, 503 + offset, 49, 740, opacity=entrance, shadow=True)
            self.text(caption, 93, 586 + offset, 33, 550, SOFT, opacity=entrance, shadow=True)
        elif mode == "divide":
            self.text(heading, W // 2, 507 + offset, 45, 720, WHITE, "c", entrance, True)
            self.text(caption, W // 2, 585 + offset, 30, 540, SOFT, "c", entrance, True)

    def tag(self, engine, x=50, y=38, small=False, side="l"):
        size = 24 if small else 28
        label = NAMES[engine]
        w = self.letters(label, size, 750).shape[1] + 42
        if side == "r":
            x -= w
        self.panel(x, y, w, 50, INK, 0.84)
        self.panel(x, y, 4, 50, ORANGE)
        h = self.letters(label, size, 750).shape[0]
        self.text(label, x + 22, y + (50 - h) // 2, size, 750)

    def corner(self):
        self.panel(1069, 38, 161, 40, INK, 0.75)
        self.panel(1087, 54, 8, 8, ORANGE)
        self.text("实机逐帧录制", 1106, 49, 18, 570, WHITE)

    def stack(self, cut, t):
        intro = cut["mode"] == "guess"
        reveal = not intro or t >= 107
        self.panel(638, 0, 4, H, INK)

        for i, engine in enumerate(cut["engines"]):
            x = (i % 2) * 640 + 48
            y = H - 94 if i > 1 else (222 if intro else 241)
            text = ("ABCD"[i] + "   " if intro else "") + (NAMES[engine] if reveal else "")
            if not reveal:
                text = text.strip()
            width = self.letters(text, 28, 750).shape[1] + 36
            hit = reveal and intro and engine == "unreal"
            self.panel(x, y, width, 48, ORANGE if hit else INK, 1 if hit else 0.81)
            self.text(
                text,
                x + 18,
                y + (48 - self.letters(text, 28, 750).shape[0]) // 2,
                28,
                750,
                INK if hit else WHITE,
            )
            if hit:
                cv2.rectangle(
                    self.image,
                    ((i % 2) * 640 + 3, (i // 2) * 416 + 3),
                    ((i % 2 + 1) * 640 - 4, (i // 2) * 416 + 300),
                    ORANGE_BGR,
                    5,
                )
        if intro:
            letter = "ABCD"[cut["engines"].index("unreal")]
            phrase = f"答案是 {letter}  ·  Unreal Engine 5" if reveal else cut["title"]
            label = cut["caption"]
            self.panel(0, 304, W, 112, INK, 1)
            self.text(label, 640, 318, 19, 560, ORANGE, "c")
            self.text(phrase, 640, 352, 45, 800, WHITE, "c")
        else:
            self.panel(0, 321, W, 78, INK, 1)
            self.text(cut["title"], 640, 339, 39, 720, WHITE, "c")

    def credits(self, cut, t, length):
        value = ease(t / 16)
        self.panel(0, 0, W, H, (10, 14, 21), 0.62 + 0.13 * value)
        self.panel(597, 174, 86, 5, ORANGE)
        self.text("珠海日月贝   /   四引擎实机对比", 640, 205, 22, 540, SOFT, "c")
        self.text(cut["title"], 640, 262, 63, 830, WHITE, "c", value)
        self.text(cut["caption"], 640, 371, 32, 670, ORANGE, "c", value)
        self.text(
            "固定时间步逐帧导出，画质取决于本次实现。未测试游戏帧率。",
            640,
            474,
            21,
            510,
            WHITE,
            "c",
            value,
        )
        self.text(
            "MakerJackie   ·   © OpenStreetMap contributors / OpenFreeMap / OpenMapTiles",
            640,
            593,
            17,
            500,
            SOFT,
            "c",
        )
        self.text(
            "CMAB v7 – Zhang, Zhao & Long  ·  Terrain Tiles  ·  Poly Haven  ·  tevy.dev",
            640,
            625,
            17,
            500,
            SOFT,
            "c",
        )
        if length - t <= 15:
            self.panel(0, 0, W, H, (0, 0, 0), 1 - ease((length - t - 1) / 14))

    def frame(self, cut, image, t, length, total, split=None):
        self.image = image
        mode = cut["mode"]
        engine = cut["engines"][0]
        if mode in ("guess", "four"):
            self.stack(cut, t)
        elif mode == "end":
            self.credits(cut, t, length)
        elif mode == "flash":
            self.corner()
            self.tag(engine)
            self.fade(H - len(self._bottom), self._bottom)
            self.text("同一条运镜，四种渲染", 640, 568, 42, 680, WHITE, "c", shadow=True)
        elif mode == "divide":
            self.panel(split - 1, 0, 2, 457, WHITE, 0.88)
            lower = 0.88 * (1.0 - ease((length * 0.53 - t) / 16))
            self.panel(split - 1, 457, 2, H - 457, WHITE, lower)
            self.tag(engine)
            self.tag(cut["engines"][1], 1230, 38, False, "r")
            self.title(cut, t, length)
        else:
            self.corner()
            if mode in ("feature", "cost"):
                self.fade(0, self._top)
                index = ORDER.index(engine) + 1
                label = f"0{index}   /   " + (META[engine] if mode == "feature" else NAMES[engine])
                self.panel(47, 38, self.letters(label, 23, 690).shape[1] + 40, 45, INK, 0.71)
                self.panel(47, 38, 4, 45, ORANGE)
                self.text(label, 69, 49, 23, 690, shadow=True)
            else:
                self.tag(engine)
            self.title(cut, t, length)
        if mode != "end":
            self.panel(0, H - 3, round(W * (cut["at"] + t + 1) / total), 3, ORANGE)
        return image
