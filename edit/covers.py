# SPDX-License-Identifier: MIT
"""Export publishing layouts from the real, aligned camera frames.

The order is the same as the film's opening. Does not use a generative image.
"""

import argparse
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

CREAM = "#fffaf0"
ORANGE = "#ff9153"
INK = "#101114"
DARK = (15, 16, 19, 230)
NAMES = ("unity", "three", "unreal", "godot")
LABEL = "Three.js    /    Unity    /    Godot    /    UE5"
ROOT = Path(__file__).resolve().parents[1]


class Artwork:
    def __init__(self, font, shots):
        self.font = font
        self.shots = shots
        self.family = lru_cache(maxsize=18)(self._family)

    def _family(self, size, weight):
        f = ImageFont.truetype(str(self.font), size)
        f.set_variation_by_axes([weight])
        return f

    def label(self, line, size, weight=900, fill=CREAM):
        face = self.family(size, weight)
        left, top, right, bottom = face.getbbox(line)
        layer = Image.new("RGBA", (right - left + 8, bottom - top + 8))
        ImageDraw.Draw(layer).text((4 - left, 4 - top), line, fill=fill, font=face)
        return layer.crop(layer.getbbox())

    def photo(self, engine, shot, size, pivot=(0.5, 0.5)):
        folder = self.shots / engine
        if (folder / shot).is_dir():
            source = folder / shot
            frames = sorted(source.glob("*.png"))
            number = len(frames) // 2
            file = source / f"{number:05d}.png"
        else:
            file = folder / f"{shot}.webp"
        with Image.open(file) as original:
            if original.size != (1280, 720):
                raise ValueError(f"Expected 1280 x 720, got {original.size}: {file}")
            return ImageOps.fit(original.convert("RGB"), size, Image.Resampling.LANCZOS, centering=pivot)

    def blind(self, width):
        height, block = 1080, 216
        wide, high = width // 2, (height - block) // 2
        out = Image.new("RGB", (width, height), INK)
        draw = ImageDraw.Draw(out, "RGBA")
        for i, engine in enumerate(NAMES):
            cell = self.photo(engine, "bay", (wide - 3, high), (0.55, 0.28))
            x = (i % 2) * (wide + 3)
            y = (i // 2) * (high + block)
            out.paste(cell, (x, y))
            # Keep each letter off the peak, sun and reflection path.
            # Leave room for an automatic 4:3 centre crop on widescreen covers.
            left = (wide - 135 if i % 2 == 0 else wide + 56) if width == 1920 else x + 47
            top = y + high - 117 if i < 2 else y + high - 154
            draw.rounded_rectangle((left, top, left + 79, top + 79), radius=7, fill=DARK)
            mark = self.label("ABCD"[i], 54, 880, CREAM)
            center(out, mark, (left + 40, top + 39))
        main = self.label("哪张是", 118, 900)
        sub = self.label("UE5", 142, 900, ORANGE)
        punct = self.label("?", 137, 900, CREAM)
        noteA = self.label("AI 重建珠海日月贝", 42, 810, ORANGE)
        noteB = self.label("四款引擎实机对比", 42, 700, CREAM)
        total = main.width + sub.width + punct.width + 28 + 13 + 112 + max(noteA.width, noteB.width)
        x, cy = (width - total) // 2, height // 2
        for part, gap in ((main, 28), (sub, 13), (punct, 55)):
            paste(out, part, (x, cy - part.height // 2))
            x += part.width + gap
        draw.rectangle((x, cy - 54, x + 2, cy + 54), fill="#57575b")
        paste(out, noteA, (x + 57, cy - 52))
        paste(out, noteB, (x + 57, cy + 12))
        return out

    def portrait(self, height):
        w = 1080
        out = Image.new("RGB", (w, height), INK)
        mid = height // 2
        band = 350 if height == 1440 else 414
        size = w, (height - band) // 2
        out.paste(self.photo("unity", "skyline", size, (0.57, 0.46)), (0, 0))
        out.paste(self.photo("unreal", "bay", size, (0.51, 0.33)), (0, mid + band // 2))
        head = self.label("AI 重建日月贝", 102, 900, CREAM)
        line = self.label("哪款引擎更真？", 119, 900, ORANGE)
        note = self.label(LABEL, 39, 620, "#e5e4de")
        center(out, head, (w // 2, mid - 98))
        center(out, line, (w // 2, mid + 24))
        center(out, note, (w // 2, mid + 131))
        for i, name in enumerate(("Unity", "UE5")):
            text = self.label(name, 32, 800)
            y = (mid - band // 2 - 82) if i == 0 else (mid + band // 2 + 30)
            draw = ImageDraw.Draw(out, "RGBA")
            draw.rectangle((47, y, 47 + text.width + 42, y + 54), fill=DARK)
            center(out, text, (68 + text.width // 2, y + 27))
        return out

    def hero(self):
        w, h = 1280, 720
        out = self.photo("unreal", "bay", (w, h))
        fade = Image.new("L", (w, h))
        draw = ImageDraw.Draw(fade)
        for y in range(340, h):
            draw.line((0, y, w, y), fill=round(226 * ((y - 340) / 380.0) ** 0.83))
        out.paste(Image.new("RGB", (w, h), INK), mask=fade)
        text1 = self.label("AI 重建日月贝", 86, 890)
        text2 = self.label("四引擎对比", 86, 890, ORANGE)
        x = (w - text1.width - text2.width - 44) // 2
        paste(out, text1, (x, 493))
        paste(out, text2, (x + text1.width + 44, 493))
        center(out, self.label(LABEL, 35, 650), (640, 625))
        return out


def paste(out, image, xy):
    if xy[0] < 0 or xy[1] < 0 or xy[0] + image.width > out.width or xy[1] + image.height > out.height:
        raise ValueError("Text does not fit this cover. Check font version.")
    out.paste(image, xy, image)


def center(out, image, xy):
    paste(out, image, (xy[0] - image.width // 2, xy[1] - image.height // 2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", type=Path, default=ROOT / "web/posters")
    parser.add_argument("--font", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    a = Artwork(args.font, args.images)
    for name, card in [
        ("guess-16x9", a.blind(1920)),
        ("guess-4x3", a.blind(1440)),
        ("phone-3x4", a.portrait(1440)),
        ("phone-9x16", a.portrait(1920)),
        ("sunset-16x9", a.hero()),
    ]:
        card.save(args.out / (name + ".jpg"), quality=94, subsampling=0, optimize=True)
        print(name, *card.size)


if __name__ == "__main__":
    main()
