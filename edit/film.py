# SPDX-License-Identifier: MIT
"""Reproduce the horizontal edit from captured reels. No interpolation or regrading."""

import os

for var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[var] = "1"
import argparse
import json
import subprocess as sp
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from typeset import NAMES, H, Lettering, W, ease

cv2.setNumThreads(1)
ROOT = Path(__file__).resolve().parents[1]
FPS = 30
MODES = {
    "guess": 4,
    "intro": 1,
    "flash": 1,
    "feature": 1,
    "cost": 1,
    "divide": 2,
    "four": 4,
    "decision": 1,
    "end": 1,
}


def validate(edl, tracks):
    for doc in (edl, tracks):
        if (doc["width"], doc["height"], doc["fps"]) != (W, H, FPS):
            raise ValueError("Unsupported film format")
    counts = {o["id"]: len(o["frames"]) for o in tracks["shots"]}
    cuts = edl["cuts"]
    if not cuts or cuts[0]["at"] != 0:
        raise ValueError("The first cut must be at 0")
    for index, cut in enumerate(cuts):
        end = cuts[index + 1]["at"] if index < len(cuts) - 1 else edl["end"]
        length = end - cut["at"]
        if length <= 0 or cut["first"] < 0 or length + cut["first"] > counts[cut["shot"]]:
            raise ValueError(f"Invalid shot interval at {index}")
        if not all(name in NAMES for name in cut["engines"]):
            raise ValueError("Unknown renderer")
        if MODES[cut["mode"]] != len(cut["engines"]) or len(set(cut["engines"])) != len(cut["engines"]):
            raise ValueError(f"Incorrect engine count in cut {index}")
        yield cut, length


def composite(plates, cut, pictures, i, length, total):
    split = None
    if len(pictures) == 4:
        frame = np.empty((H, W, 3), np.uint8)
        for j, img in enumerate(pictures):
            # Reserve a centre gutter without covering the tops of the shells.
            inset = 56 if cut["mode"] == "guess" else 39
            y, x = (360 + inset) * (j // 2), j % 2 * 640
            half = cv2.resize(img, (640, 360), interpolation=cv2.INTER_AREA)
            frame[y : y + 360 - inset, x : x + 640] = half[10 : 370 - inset]
        frame[360 - inset : 360 + inset] = (22, 19, 17)
    elif len(pictures) == 2:
        # Move the split over the same pixel coordinates, with holds at each extreme.
        pos = i / length
        fraction = (
            0.5
            + 0.31 * ease((pos - 0.045) / 0.256)
            - 0.62 * ease((pos - 0.37) / 0.265)
            + 0.31 * ease((pos - 0.71) / 0.25)
        )
        if cut["shot"] == "bay":
            # Pass the divider through the sun path at the left of the bay.
            fraction = (
                0.48
                + 0.19 * ease((pos - 0.09) / 0.14)
                - 0.60 * ease((pos - 0.25) / 0.32)
                + 0.43 * ease((pos - 0.69) / 0.27)
            )
        split = round(fraction * W)
        frame = pictures[0].copy()
        frame[:, split:] = pictures[1][:, split:]
    else:
        frame = pictures[0].copy()
    return plates.frame(cut, frame, i, length, total, split)


class Reel:
    def __init__(self, path, start):
        self.path = path
        self.stream = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
        if not self.stream.isOpened() or abs(self.stream.get(cv2.CAP_PROP_FPS) - FPS) > 0.001:
            raise ValueError(f"Invalid roll: {path}")
        if start and not self.stream.set(cv2.CAP_PROP_POS_FRAMES, start):
            raise ValueError(f"Seek failed: {path} frame {start}")
        self.index = start

    def read(self):
        valid, image = self.stream.read()
        if not valid or image.shape != (H, W, 3):
            raise ValueError(f"Missing or incorrect {self.path} frame {self.index}")
        self.index += 1
        if abs(self.stream.get(cv2.CAP_PROP_POS_FRAMES) - self.index) > 0.01:
            raise ValueError(f"Reel position mismatch: {self.path}, {self.index}")
        return image

    def close(self):
        self.stream.release()


def render_frames(args, edits, plates, total):
    for num, (cut, length) in enumerate(edits):
        print(f"{num + 1:02d}  {cut['at']:04d}  {cut['shot']}  {cut['mode']}  {length}", flush=True)
        with ExitStack() as resources:
            reels = []
            for engine in cut["engines"]:
                stream = Reel(args.rolls / engine / (cut["shot"] + ".mkv"), cut["first"])
                resources.callback(stream.close)
                reels.append(stream)
            for i in range(length):
                yield composite(plates, cut, [s.read() for s in reels], i, length, total)


def boards(args, edits, plates, total):
    # Still proofs are a separate, image-only operation. Never used for the film.
    args.boards.mkdir(parents=True, exist_ok=True)
    for num, (cut, length) in enumerate(edits):
        photos = []
        for engine in cut["engines"]:
            file = args.posters / engine / (cut["shot"] + ".webp")
            if not file.is_file():
                break
            image = cv2.imread(str(file))
            if image is None or image.shape != (H, W, 3):
                raise ValueError(f"Invalid poster {file}")
            photos.append(image)
        if len(photos) < len(cut["engines"]):
            print("Skipping missing test inputs", cut["shot"], num)
            continue
        times = [15, 130] if cut["mode"] == "guess" else [length // 2]
        for i in times:
            frame = composite(plates, cut, photos, i, length, total)
            path = args.boards / f"{num:02d}-{i:03d}.jpg"
            if not cv2.imwrite(str(path), frame, [cv2.IMWRITE_JPEG_QUALITY, 95]):
                raise OSError(path)


def encode(path, args, edits, plates, total):
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-threads",
        "1",
        "-filter_threads",
        "1",
        "-f",
        "rawvideo",
        "-pixel_format",
        "bgr24",
        "-video_size",
        "1280x720",
        "-framerate",
        str(FPS),
        "-i",
        "pipe:0",
    ]
    if args.mix:
        if not args.mix.is_file():
            raise ValueError("Missing sound mix")
        duration = float(
            sp.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "a:0",
                    "-show_entries",
                    "stream=duration",
                    "-of",
                    "csv=p=0",
                    str(args.mix),
                ]
            )
        )
        if duration < total / FPS - 0.01:
            raise ValueError("Sound mix too short")
        cmd += [
            "-i",
            str(args.mix),
            "-map",
            "0:v",
            "-map",
            "1:a:0",
            "-c:a",
            "aac",
            "-b:a",
            "224k",
            "-ar",
            "48000",
        ]
    else:
        cmd += ["-an"]
    cmd += [
        "-t",
        f"{total / FPS:.9f}",
        "-vf",
        "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "16",
        "-g",
        "60",
        "-profile:v",
        "high",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-colorspace",
        "bt709",
        "-threads",
        str(args.threads),
        "-movflags",
        "+faststart",
        "-map_metadata",
        "-1",
        str(path),
    ]
    with sp.Popen(cmd, stdin=sp.PIPE) as ff:
        try:
            for frame in render_frames(args, edits, plates, total):
                ff.stdin.write(memoryview(frame))
            ff.stdin.close()
            if ff.wait() != 0:
                raise RuntimeError("ffmpeg did not complete")
        except BaseException:
            ff.terminate()
            raise
    report = json.loads(
        sp.check_output(
            ["ffprobe", "-v", "error", "-count_packets", "-show_streams", "-of", "json", str(path)]
        )
    )
    streams = {x["codec_type"]: x for x in report["streams"]}
    video = streams["video"]
    if int(video["nb_read_packets"]) != total or video["avg_frame_rate"] != "30/1":
        raise ValueError("Incorrect frame count or timebase")
    if args.mix and abs(float(streams["audio"]["duration"]) - total / FPS) > 0.04:
        raise ValueError("Check audio duration")
    print(f"{total} frames, {path.stat().st_size:,} bytes", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rolls", type=Path, default=ROOT / "reels")
    parser.add_argument("--font", type=Path, required=True, help="Noto Sans SC variable TTF")
    parser.add_argument("--mix", type=Path, help="Optional stereo mix supplied by the filmmaker")
    parser.add_argument("--edl", type=Path, default=ROOT / "edit/cut.json")
    parser.add_argument("--tracks", type=Path, default=ROOT / "stage/shots.json")
    parser.add_argument("--threads", type=int, choices=range(1, 9), default=2)
    parser.add_argument(
        "--posters", type=Path, default=ROOT / "web/posters", help="Title-layout tests only"
    )
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--boards", type=Path, help="Directory for JPEG layout proofs only")
    target.add_argument("--output", type=Path, help="MP4 destination")
    args = parser.parse_args()
    edl = json.loads(args.edl.read_text(encoding="utf-8"))
    edits = list(validate(edl, json.loads(args.tracks.read_text(encoding="utf-8"))))
    plates = Lettering(args.font)
    if args.boards:
        boards(args, edits, plates, edl["end"])
        return
    if args.output.suffix.lower() != ".mp4":
        parser.error("Choose an .mp4 output path")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent) as d:
        tmp = Path(d) / "edit.mp4"
        encode(tmp, args, edits, plates, edl["end"])
        os.replace(tmp, args.output)


if __name__ == "__main__":
    main()
