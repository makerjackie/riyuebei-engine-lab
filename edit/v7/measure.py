# SPDX-License-Identifier: MIT
"""Inspect local recordings at the 10 ms resolution used by voice.py."""

import argparse
import itertools
import subprocess
from pathlib import Path

import numpy as np

RATE = 48_000
WINDOW = RATE // 100


def read(path):
    if not path.is_file():
        raise FileNotFoundError(path)
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-protocol_whitelist",
            "file,pipe",
            "-i",
            str(path.resolve()),
            "-map",
            "0:a:0",
            "-ar",
            str(RATE),
            "-ac",
            "1",
            "-f",
            "f32le",
            "-",
        ]
    )
    return np.frombuffer(raw, "<f4")


def levels(x):
    n = len(x) // WINDOW
    if n < 1 or not np.all(np.isfinite(x)):
        raise ValueError("Expected at least 10 ms of finite samples")
    return np.sqrt(np.mean(x[: n * WINDOW].reshape(n, WINDOW) ** 2, axis=1))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clips", nargs="+", type=Path)
    for path in parser.parse_args().clips:
        samples = read(path)
        rms = levels(samples)
        print(
            path.name,
            f"{len(samples) / RATE:.3f} s",
            "RMS quantiles",
            np.quantile(rms, [0.15, 0.45, 0.75, 0.9]),
        )
        indices = np.flatnonzero(rms > np.quantile(rms, 0.75) * 0.135)
        print(
            "Pauses (s)",
            ", ".join(f"{b / 100:g}–{e / 100:g}" for b, e in itertools.pairwise(indices) if e - b >= 11),
        )


if __name__ == "__main__":
    main()
