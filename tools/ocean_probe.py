# SPDX-License-Identifier: MIT
"""A descriptive spatial measurement for 1080p coast frame 135. No quality score."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

# Centre of frame, below the quay. The 50 m water depth contour crosses y ~918.
BANDS = {"quaySide": (828, 884), "transition": (890, 946), "foreground": (1000, 1056)}


def measure(path):
    with Image.open(path) as image:
        if image.size != (1920, 1080):
            raise ValueError(f"Expected 1920x1080, got {image.size}")
        gray = np.asarray(image.convert("L"), dtype=np.float32)
    result = {}
    for name, (start, stop) in BANDS.items():
        crop = gray[start:stop, 320:1600]
        # Horizontal neighbours suppress the strong horizontal silhouette of the reflections.
        result[name] = round(float(np.abs(np.diff(crop, axis=1)).mean()), 4)
    return {"pngSHA256": hashlib.sha256(path.read_bytes()).hexdigest(), "meanAbsDx": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames", nargs="+", type=Path, help=".../PRESET/00135.png")
    args = parser.parse_args()
    if any(f.name != "00135.png" for f in args.frames):
        parser.error("Use coast frame 00135.png")
    names = [f.parent.name for f in args.frames]
    if len(set(names)) != len(names):
        parser.error("Use distinct preset folder names")
    print(json.dumps({n: measure(f) for n, f in zip(names, args.frames)}, indent=2))
