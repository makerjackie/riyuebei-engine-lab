# SPDX-License-Identifier: MIT
"""Write SRT/VTT and optionally align user-supplied recordings into a mono WAV."""

import argparse
import itertools
import wave
from pathlib import Path

import numpy as np
from measure import RATE, WINDOW, levels, read
from timeline import PLAN, load, subtitles


def enhance(x):
    rms = levels(x)
    active = np.flatnonzero(rms > np.quantile(rms, 0.75) * 0.15)
    mask = np.ones(len(rms))
    for a, b in itertools.pairwise(active):
        if b - a < 29:
            continue
        for i in range(a, b):
            mask[i] = 1 - 0.65 * min(1, max(0, min(i - a - 4, b - i - 5)) / 6)
    loud = rms[rms > 0.023]
    if not len(loud):
        raise ValueError("No voiced windows detected. Check recording level.")
    voice = x.copy()
    voice *= np.interp(np.arange(len(x)) / WINDOW, np.arange(len(rms)), mask)
    voice *= 0.136 / np.sqrt(np.mean(loud**2))
    return np.tanh(1.28 * voice) * 0.965


def combine(data, clips):
    starts = data["starts"]
    if len(starts) != len(clips):
        raise ValueError(f"Expected {len(starts)} recordings")
    track = np.zeros(round(data["end"] * RATE), np.float32)
    for start, end, clip in zip(starts, starts[1:] + [data["end"]], clips):
        first = round(start * RATE)
        speech = read(clip)
        if first + len(speech) > round(end * RATE):
            raise ValueError(f"{clip.name} runs past {end:g} s")
        track[first : first + len(speech)] = enhance(speech)
    return track


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=PLAN)
    parser.add_argument("--output", type=Path, required=True, help="new folder")
    parser.add_argument("--clips", type=Path, nargs="+", help="one local recording per start time")
    args = parser.parse_args()
    data = load(args.plan)
    track = combine(data, args.clips) if args.clips else None
    args.output.mkdir(parents=True, exist_ok=False)
    for ext in ("srt", "vtt"):
        (args.output / f"subs.{ext}").write_text(subtitles(data, vtt=ext == "vtt"), encoding="utf-8")
    if track is not None:
        with wave.open(str(args.output / "speech.wav"), "wb") as f:
            f.setparams((1, 2, RATE, len(track), "NONE", "NONE"))
            f.writeframes((track * 32760).astype("<i2").tobytes())


if __name__ == "__main__":
    main()
