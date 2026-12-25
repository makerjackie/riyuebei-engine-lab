# SPDX-License-Identifier: MIT
"""Frame and subtitle clocks shared by the two command-line tools."""

import json
from pathlib import Path

PLAN = Path(__file__).with_name("plan.json")
FPS = 30
TRACKS = {"bay": 300, "skyline": 240, "coast": 270, "sail": 180, "plaza": 210, "dusk": 270}


def load(path=PLAN):
    data = json.loads(path.read_text(encoding="utf-8"))
    total = data["end"]
    if not 0 < total <= 3600:
        raise ValueError("Invalid duration")
    for times in (
        [row[0] for row in data["scene"]],
        [row[0] for row in data["captions"]],
        data["starts"],
    ):
        if not times or times[0] != 0 or any(b <= a for a, b in zip(times, times[1:] + [total])):
            raise ValueError("Each clock must start at zero and increase up to the end")
    for i, (_, track, _, scale, x, y, mode) in enumerate(data["scene"]):
        if track not in TRACKS or mode not in (0, 7, 8, 9, 10, 11, 12):
            raise ValueError(f"Unknown track or layout at scene {i}")
        if not (1 <= scale <= 8 and 0 <= x <= 1 and 0 <= y <= 1):
            raise ValueError(f"Invalid crop at scene {i}")
        first, stop = bounds(data, i)
        if stop - first < 2:
            raise ValueError(f"Too few frames at scene {i}")
    previous = 0
    for start, end, quadrant in data["zooms"]:
        if not (previous <= start < end <= total and quadrant in range(4)):
            raise ValueError("Invalid or overlapping focus interval")
        previous = end
    return data


def bounds(data, i):
    scenes = data["scene"]
    end = scenes[i + 1][0] if i + 1 < len(scenes) else data["end"]
    return round(scenes[i][0] * FPS), round(end * FPS)


def source_position(i, u):
    # The second skyline cut uses only the first 48% of the shared atlas.
    return u * 0.48 if i == 3 else u


def caption_at(data, frame):
    return next(text for start, text in reversed(data["captions"]) if start <= frame / FPS)


def subtitles(data, *, vtt):
    def stamp(t):
        seconds, ms = divmod(round(t * 1000), 1000)
        hours, rest = divmod(seconds, 3600)
        return f"{hours:02}:{rest // 60:02}:{rest % 60:02}{'.' if vtt else ','}{ms:03}"

    parts = ["WEBVTT"] if vtt else []
    cues = data["captions"]
    for (start, text), (end, _) in zip(cues, cues[1:] + [[data["end"], ""]]):
        if text:
            prefix = "" if vtt else f"{len(parts) + 1}\n"
            parts.append(f"{prefix}{stamp(start)} --> {stamp(end)}\n{text}")
    return "\n\n".join(parts) + "\n"
