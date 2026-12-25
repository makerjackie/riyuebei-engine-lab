"""Edit an existing licensed bed and thirteen spoken clips. No audio is bundled."""

import argparse
import json
import re
import subprocess as sp
from pathlib import Path

import numpy as np


RATE = 48000
HERE = Path(__file__).resolve().parent


def decode(path, filters="anull"):
    samples = sp.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-threads",
            "1",
            "-i",
            str(path),
            "-filter_threads",
            "1",
            "-af",
            filters,
            "-ar",
            str(RATE),
            "-ac",
            "2",
            "-f",
            "f32le",
            "-",
        ]
    )
    return np.frombuffer(samples, dtype="<f4").reshape(-1, 2).copy()


def timestamp(t):
    sec, ms = divmod(round(t * 1000), 1000)
    return f"{sec // 3600:02}:{sec // 60 % 60:02}:{sec % 60:02}.{ms:03}"


def mix(bed, folder, output, original_takes=False):
    plan = json.loads((HERE / "voice.json").read_text("utf8"))
    duration = json.loads((HERE / "cut.json").read_text("utf8"))["end"] * (RATE // 30)
    stereo = decode(bed)[:duration]
    if len(stereo) != duration:
        raise ValueError("The supplied recording is too short")
    speech, envelope = np.zeros_like(stereo), np.zeros(duration, dtype="f")
    cues, last = ["WEBVTT\n"], 0
    for i, (start, tempo, line) in enumerate(plan, 1):
        voice = decode(folder / f"{i}.dat", f"highpass=f=72,atempo={tempo}")
        block = RATE // 100
        rms = np.sqrt(np.mean(voice[: len(voice) // block * block].reshape(-1, block * 2) ** 2, axis=1))
        active = np.flatnonzero(rms > 0.011)
        # Allow short leading consonants and the decay of each question.
        lo, hi = max(0, active[0] - 8) * block, min(len(voice), (active[-1] + 12) * block)
        voice = voice[lo:hi]
        level = np.sqrt(np.mean(rms[active] ** 2))
        voice *= 0.133 / level
        voice[:480] *= np.linspace(0, 1, 480)[:, None]
        voice[-960:] *= np.linspace(1, 0, 960)[:, None]
        a = round(start * RATE)
        b = a + len(voice)
        if a < last or b > duration:
            raise ValueError(f"Dialogue collision: {i}, previous ends at {last / RATE:.3f}")
        last = b
        speech[a:b] = voice
        head, tail = max(0, a - 9600), min(duration, b + 20160)
        weight = np.interp(np.arange(head, tail), [head, a, b, tail], [0, 1, 1, 0])
        envelope[head:tail] = np.maximum(envelope[head:tail], weight)
        # Use the measured silences for the two halves of a long subtitle.
        mid = len(line) / 2
        cuts = [m.end() for m in re.finditer("[，。？]", line) if m.end() < len(line)]
        split = min(cuts, key=lambda t: abs(t - mid)) if cuts and len(line) > 21 else 0
        # Exact phrase boundaries, measured in the supplied takes. Other takes
        # may have a different cadence, so only use these within their duration.
        anchors = {
            3: [(11.39, "四边"), (12.94, "先看")],
            4: [(17.64, "左边"), (19.82, "右边"), (21.64, "再看岸边")],
            5: [(26.385, "看阳光"), (28.09, "是连成")],
            8: [(52.34, "贝壳"), (54.03, "里面")],
        }
        if original_takes and i in anchors:
            bounds = [(0, 0)] + [(t - start, line.index(words)) for t, words in anchors[i]]
            bounds.append((len(voice) / RATE, len(line)))
            rows = [(t, u, line[lhs:rhs]) for (t, lhs), (u, rhs) in zip(bounds, bounds[1:])]
            if any(u <= t or not words for t, u, words in rows):
                raise ValueError(f"Check timings for take {i}")
        elif split:
            gaps = np.where(np.diff(active) > 13)[0]
            ideal = split / len(line)
            points = (active[gaps] + active[gaps + 1]) * 0.005 - lo / RATE
            time = len(voice) / RATE
            points = [p for p in points if 0.25 < p / time < 0.75]
            pivot = min(points, key=lambda t: abs(t / time - ideal)) if points else ideal * time
            rows = [(0, pivot, line[:split]), (pivot, time, line[split:])]
        else:
            rows = [(0, len(voice) / RATE, line)]
        for x, y, words in rows:
            cues.append(f"{timestamp(start + x)} --> {timestamp(start + y)}\n{words.rstrip('，。')}\n")
        print(i, round(a / RATE, 3), round(b / RATE, 3), round(float(level), 4))
    data = stereo * (0.53 - 0.35 * envelope[:, None]) + speech
    output.parent.mkdir(exist_ok=True, parents=True)
    sp.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "f32le",
            "-ar",
            str(RATE),
            "-ac",
            "2",
            "-i",
            "-",
            "-filter_threads",
            "1",
            "-af",
            "aresample=192000,alimiter=limit=.80:level=0:attack=4:release=90:latency=1,"
            f"aresample={RATE},atrim=end_sample={duration}",
            "-c:a",
            "pcm_s24le",
            str(output),
        ],
        input=data.astype("<f4").tobytes(),
        check=True,
    )
    output.with_suffix(".vtt").write_text("\n".join(cues), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bed", "folder", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument(
        "--original-takes", action="store_true", help="Use the original production dialogue marks"
    )
    args = parser.parse_args()
    mix(args.bed, args.folder, args.output, args.original_takes)
