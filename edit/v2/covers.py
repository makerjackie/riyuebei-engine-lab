# SPDX-License-Identifier: MIT
"""Typeset three cover sets with the credited in-engine WebP sheets.

python edit/v2/covers.py --media renders/review/media/native --font local/SC.ttf --out local/covers
The previous version's coast.webp goes under media/previous or in --previous-coast.
"""

import argparse
import json
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

NAMES = ("Three.js", "Unity", "UE5", "Godot")
INK, PAPER, ORANGE, SILVER = "#0e151c", "#fffdfa", "#ffb874", "#c4d2dd"
SCENE, CREDIT = "珠海大剧院 · 同机位实机画面", "MakerJackie"
REPO = "https://github.com/makerjackie/riyuebei-engine-lab"
W, H, SEAM = 1280, 720, 4


@dataclass(frozen=True)
class Layout:
    name: str
    shot: str
    width: int
    height: int
    margin_x: int
    margin_y: int
    title_height: int
    title_size: int
    name_size: int
    # Common horizontal subject centre in the 1280 x 720 camera frame.
    focus: int
    top: int = 0

    @property
    def vertical(self):
        return self.height > self.width

    @property
    def cell(self):
        return (
            (self.width - SEAM) // 2 - self.margin_x,
            (self.height - self.title_height) // 2 - self.margin_y,
        )

    @property
    def window(self):
        # Source bounds apply to all four engines. No per-engine scaling or grading.
        w, h = self.cell
        sw = min(W, round(H * w / h))
        sh = min(H, round(W * h / w))
        x = min(max(0, self.focus - sw // 2), W - sw)
        y = min(self.top, H - sh)
        return x, y, x + sw, y + sh


# The matte on standard keeps the skyline peaks inside a centred 16:9
# listing crop (y=135..945). Tall anticipates a 3:4 crop (y=240..1680).
LAYOUTS = (
    Layout("wide", "bay", 1920, 1080, 0, 0, 198, 118, 68, 794, 29),
    Layout("standard", "skyline", 1440, 1080, 28, 80, 154, 111, 57, 686),
    Layout("portrait", "dusk", 1080, 1440, 0, 0, 384, 128, 57, 612),
    Layout("tall", "skyline", 1080, 1920, 18, 144, 410, 146, 59, 686),
)


class Lettering:
    def __init__(self, path):
        self.path = str(path)

    @lru_cache(maxsize=40)
    def font(self, size, weight):
        font = ImageFont.truetype(self.path, size)
        font.set_variation_by_axes([weight])
        return font

    def line(self, text, size, colour=PAPER, weight=900):
        # Centre on ink bounds, including the descender of Three.js.
        font = self.font(size, weight)
        left, top, right, bottom = font.getbbox(text)
        label = Image.new("RGBA", (right - left + 8, bottom - top + 8))
        ImageDraw.Draw(label).text((4 - left, 4 - top), text, fill=colour, font=font)
        return label.crop(label.getbbox())


def center(page, label, x, y):
    left, top = round(x - label.width / 2), round(y - label.height / 2)
    if min(left, top) < 0 or left + label.width > page.width or top + label.height > page.height:
        raise ValueError("Text outside the target rectangle. Check SC.ttf and layout.")
    page.paste(label, (left, top), label)


def byline(page, lettering, text, y, size):
    label = lettering.line(text, size, SILVER, 660)
    half = label.width // 2 + size
    mid = page.width // 2
    length = min(4 * size, mid - half - 30)
    if length > 0:
        pen = ImageDraw.Draw(page)
        pen.line((mid - half - length, y, mid - half, y), fill="#586875", width=2)
        pen.line((mid + half, y, mid + half + length, y), fill="#586875", width=2)
    center(page, label, mid, y)


def title(page, layout, lettering):
    w, h = page.size
    panel = Image.new("RGB", (w, layout.title_height), INK)
    first = lettering.line("同一座日月贝", layout.title_size)
    second = lettering.line(
        "四引擎实测", round(layout.title_size * (1.18 if layout.vertical else 1.04)), ORANGE
    )
    # Wide and portrait are full bleed. The other two formats carry the
    # source outside the title so the central listing crop stays uncluttered.
    reserve = 0 if layout.margin_y else (62 if layout.vertical else 46)
    cy = (panel.height - reserve) // 2
    if layout.vertical:
        gap = 20 if layout.margin_y else 17
        top = cy - (first.height + gap + second.height) // 2
        center(panel, first, w // 2, top + first.height / 2)
        center(panel, second, w // 2, top + first.height + gap + second.height / 2)
    else:
        gap = round(layout.title_size * 0.52)
        length = first.width + second.width + gap
        if length > min(w - 100, 1400):
            raise ValueError("Wide headline outside the central crop")
        left = (w - length) // 2
        center(panel, first, left + first.width / 2, cy)
        center(panel, second, w - left - second.width / 2, cy)
    if layout.margin_y:
        size = 39 if layout.vertical else 31
        byline(page, lettering, SCENE, layout.margin_y // 2, size)
        byline(page, lettering, CREDIT, h - layout.margin_y // 2, size)
    else:
        byline(
            panel,
            lettering,
            "同机位实机画面 · " + CREDIT,
            panel.height - reserve // 2 - 6,
            32 if layout.vertical else 29,
        )
    page.paste(panel, (0, (h - panel.height) // 2))


def engine_label(cell, text, lower, layout, lettering):
    # Inward labels avoid platform badges and bottom playback overlays.
    size = layout.name_size
    label = lettering.line(text, size, weight=820)
    w, h = label.width + round(size * 0.93), round(size * 1.27)
    x = round(cell.width * 0.43 - w / 2)
    if layout.vertical:
        # In narrow cuts the high point of the sun shell is right of centre.
        x = round(cell.width * 0.063)
    margin = round(size * 0.23)
    y = margin if lower else cell.height - margin - h
    pen = ImageDraw.Draw(cell, "RGBA")
    pen.rounded_rectangle((x, y, x + w, y + h), radius=round(size * 0.15), fill=(8, 15, 22, 225))
    rule = max(4, round(size * 0.086))
    start = x + round(size * 0.22)
    pen.rounded_rectangle((start, y + h // 4, start + rule, y + h * 3 // 4), radius=rule // 2, fill=ORANGE)
    center(cell, label, x + w / 2 + round(size * 0.085), y + h / 2)


def read_atlas(path):
    with Image.open(path) as source:
        if source.size != (2 * W, 2 * H) or getattr(source, "is_animated", False):
            raise ValueError(f"Expected a static 2560x1440 engine atlas: {path}")
        return source.convert("RGB")


def compose(media, layout, lettering):
    page = Image.new("RGB", (layout.width, layout.height), INK)
    sheet = read_atlas(media / (layout.shot + ".webp"))
    cw, ch = layout.cell
    for i, text in enumerate(NAMES):
        row, col = divmod(i, 2)
        left, top = W * col, H * row
        frame = sheet.crop((left, top, left + W, top + H))
        cell = frame.crop(layout.window).resize((cw, ch), Image.Resampling.LANCZOS)
        engine_label(cell, text, row, layout, lettering)
        page.paste(
            cell, (layout.margin_x + col * (cw + SEAM), layout.margin_y + row * (ch + layout.title_height))
        )
    title(page, layout, lettering)
    return page


def ue_coast(path):
    return read_atlas(path).crop((0, H, W, H * 2))


def ocean_cover(old, new, lettering, width):
    """Both halves use the same near-shore window, including the gold reflection."""
    height, horizon, rule = 1080, 348, 6
    page = Image.new("RGB", (width, height), "#f4eddf")
    dark, teal = "#092333", "#006958"
    mid = width // 2
    pen = ImageDraw.Draw(page)
    kicker = lettering.line("珠海日月贝  /  原生海洋同帧对照", 40, dark, 700)
    credit = lettering.line(CREDIT, 40, dark, 800)
    inset = (width - 1280) // 2
    center(page, kicker, inset + kicker.width / 2, 64)
    center(page, credit, width - inset - credit.width / 2, 64)
    pen.line((inset, 109, width - inset, 109), fill="#afa99a", width=3)
    first = lettering.line("UE5 海面", 160, dark)
    second = lettering.line("怎么调？", 160, teal)
    # The full-width question mark has extra right sidebearing.
    center(page, first, mid - (second.width + 45) / 2, 222)
    center(page, second, mid + (first.width + 45) / 2, 222)
    cell_w, cell_h = mid - rule // 2, height - horizon
    src_h = 324
    src_w = round(cell_w * src_h / cell_h)
    x = 300 - src_w // 2
    window = (x, H - src_h, x + src_w, H)
    for i, (frame, name) in enumerate(((old, "三版 · 调整前"), (new, "四版 · 调整后"))):
        cell = frame.crop(window).resize((cell_w, cell_h), Image.Resampling.LANCZOS)
        page.paste(cell, (i * (mid + rule // 2), horizon))
        label = lettering.line(name, 64, PAPER, 840)
        cx, cy = mid // 2 + i * mid, horizon + 88
        half = label.width // 2 + 32
        pen.rectangle((cx - half, cy - 54, cx + half, cy + 54), fill=dark)
        center(page, label, cx, cy)
    return page


def zip_sizes():
    source = Path(__file__).resolve().parents[2] / "docs/v3-measurements.json"
    record = json.loads(source.read_text("utf8"))
    return tuple(record[key]["zipBytes"] / 1_000_000 for key in ("previous", "unreal"))


def package_cover(old, lettering, width):
    """Use the measured third-edition player scene, not the fourth-edition retake."""
    height = 1080
    src_w = round(H * width / height)
    left = W - src_w
    page = old.crop((left, 0, W, H)).resize((width, height), Image.Resampling.LANCZOS)
    # A colour wash only behind the type leaves the right-hand shell in daylight.
    mask = Image.new("L", (width, 1))
    mask.putdata([round(246 * min(1, max(0, (0.79 - x / width) / 0.39))) for x in range(width)])
    page.paste(INK, (0, 0, width, height), mask.resize((width, height)))
    pen = ImageDraw.Draw(page)
    inset = 195 if width == 1920 else 82
    old_mb, new_mb = zip_sizes()
    def line(text, size, y, color=PAPER, weight=900):
        label = lettering.line(text, size, color, weight)
        center(page, label, inset + label.width / 2, y)
    line("珠海日月贝  /  二版与三版", 44, 206, SILVER, 710)
    line("UE5 试玩包", 118, 347)
    line(f"−{old_mb - new_mb:.2f} MB", 161 if width == 1920 else 135, 516, ORANGE)
    # Both ZIP bars start at zero and share one scale.
    size = 645 if width == 1920 else 550
    for y, name, mb, color in ((680, "二版", old_mb, PAPER), (795, "三版", new_mb, ORANGE)):
        line(f"{name}    {mb:.2f} MB", 49, y, color, 760)
        pen.rectangle((inset, y + 42, inset + round(size * mb / old_mb), y + 57), fill=color)
    line(f"完整 ZIP 实测   /   {CREDIT}", 37, 917, SILVER, 660)
    return page


def write_jpeg(page, name, description, out):
    meta = Image.Exif()
    meta[270] = f"Riyuebei - {description} - {REPO}"
    meta[315] = CREDIT
    meta[33432] = (
        "Engine captures CC BY 4.0 MakerJackie. Map data and attribution: "
        + REPO
        + "/blob/main/docs/credits.md"
    )
    for quality in range(95, 74, -2):
        buffer = BytesIO()
        page.save(buffer, format="JPEG", quality=quality, optimize=True, subsampling=0, exif=meta)
        if buffer.tell() <= 490 * 1024:
            break
    path = out / (name + ".jpg")
    path.write_bytes(buffer.getvalue())
    with Image.open(path) as check:
        check.load()
        if check.size != page.size:
            raise ValueError(f"Dimension mismatch: {path}")
    print(path.name, page.size, description, f"q={quality}", f"{buffer.tell()} bytes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media", type=Path, required=True, help="Native WebP atlas directory")
    parser.add_argument("--previous-coast", type=Path, help="Third edition's aligned coast.webp atlas")
    parser.add_argument("--font", type=Path, required=True, help="Noto Sans SC variable TTF")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    previous = args.previous_coast or args.media.parent / "previous/coast.webp"
    old = ue_coast(previous)
    new = ue_coast(args.media / "coast.webp")
    args.out.mkdir(parents=True, exist_ok=True)
    lettering = Lettering(args.font)
    for layout in LAYOUTS:
        detail = f"v4 {layout.shot} {layout.window} - " + ", ".join(NAMES)
        write_jpeg(compose(args.media, layout, lettering), layout.name, detail, args.out)
    for name, width in (("wide", 1920), ("standard", 1440)):
        ocean = ocean_cover(old, new, lettering, width)
        write_jpeg(ocean, "ocean-" + name, "UE5 coast, v3 left vs v4 right", args.out)
        package = package_cover(old, lettering, width)
        write_jpeg(package, "size-" + name, "UE5 coast v3, v2 and v3 ZIP measurements", args.out)


if __name__ == "__main__":
    main()
