# SPDX-License-Identifier: MIT
"""Pack lossless camera rolls and build the optional media for the comparison page.

No application code is fetched. Requires ffmpeg and ffprobe on PATH, Python 3.10+.
Use check_frames.py on the original PNG files before discarding them.
"""

import argparse
import json
import os
import shutil
import subprocess as sp
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
ENGINES = ("three", "godot", "unity", "unreal")


def read_shots(file):
    spec = json.loads(file.read_text(encoding="utf-8"))
    if (spec["width"], spec["height"], spec["fps"]) != (1280, 720, 30):
        raise ValueError("This exporter expects the 720p30 camera tracks")
    shots = {}
    for shot in spec["shots"]:
        name = shot["id"]
        if not name.isascii() or not name.isalnum() or name in shots or not shot["frames"]:
            raise ValueError("Invalid camera track")
        shots[name] = len(shot["frames"])
    return shots


def input_args(src, engine, shot, count, packed, still=False):
    if packed:
        file = src / engine / f"{shot}.mkv"
        if not file.is_file():
            raise FileNotFoundError(file)
        if still:
            return ["-i", str(file), "-vf", f"select=eq(n\\,{count // 2})"]
        return ["-i", str(file)]
    path = src / engine / shot
    if still:
        return ["-i", str(path / f"{count // 2:05d}.png")]
    for n in range(count):
        if not (path / f"{n:05d}.png").is_file():
            raise FileNotFoundError(path / f"{n:05d}.png")
    return ["-framerate", "30", "-start_number", "0", "-i", str(path / "%05d.png")]


def probe(path, frames, mode, height=720):
    out = sp.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-count_packets",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=nb_read_packets,width,height,r_frame_rate,pix_fmt,codec_name",
            "-of",
            "json",
            str(path),
        ]
    )
    stream = json.loads(out)["streams"][0]
    if (stream["width"], stream["height"], int(stream["nb_read_packets"])) != (height * 16 // 9, height, frames):
        raise ValueError(f"Incomplete output {path}: {stream}")
    if mode != "posters":
        expected = "gbrp" if mode == "pack" else "yuv420p"
        if (stream["codec_name"], stream["pix_fmt"], stream["r_frame_rate"]) != (
            "h264",
            expected,
            "30/1",
        ):
            raise ValueError(f"Unexpected format {path}: {stream}")


def export(mode, src, dest, engine, shot, count, packed, threads, skip, height=720):
    """All outputs are replace-on-success. Partial work stays outside the gallery."""
    ext = {"pack": "mkv", "posters": "webp", "motion": "mp4"}[mode]
    target = dest / engine / f"{shot}.{ext}"
    if mode == "pack" and packed:
        raise ValueError("Cannot pack an existing roll")
    total = 1 if mode == "posters" else count
    if skip and target.is_file():
        probe(target, total, mode, height)
        print("Verified existing", target, flush=True)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-nostdin",
        "-xerror",
        "-filter_threads",
        "1",
        "-threads",
        str(threads),
    ]
    cmd += input_args(src, engine, shot, count, packed, mode == "posters")
    cmd += ["-map", "0:v:0", "-an", "-map_metadata", "-1", "-frames:v", str(total)]
    use_cli = mode == "posters" and shutil.which("cwebp")
    if mode == "pack":
        # No RGB to YUV conversion in the editing intermediate.
        cmd += [
            "-c:v",
            "libx264rgb",
            "-pix_fmt",
            "bgr24",
            "-crf",
            "0",
            "-preset",
            "ultrafast",
            "-g",
            "30",
        ]
    elif use_cli:
        cmd += ["-c:v", "png", "-pix_fmt", "rgb24"]
    elif mode == "posters":
        cmd += ["-c:v", "libwebp", "-quality", "94", "-compression_level", "5"]
    else:
        cmd += [
            "-vf",
            "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "16",
            "-profile:v",
            "high",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-g",
            "15",
            "-keyint_min",
            "15",
            "-sc_threshold",
            "0",
            "-movflags",
            "+faststart",
        ]
    with TemporaryDirectory(dir=target.parent) as staging:
        tmp = Path(staging) / target.name
        image = Path(staging) / "still.png" if use_cli else tmp
        sp.run(cmd + ["-threads", str(threads), str(image)], check=True)
        if use_cli:
            sp.run(
                ["cwebp", "-quiet", "-q", "94", "-m", "5", "-sharp_yuv", str(image), "-o", str(tmp)],
                check=True,
            )
        probe(tmp, total, mode, height)
        os.replace(tmp, target)
    print(f"{target}  {total} frames  {target.stat().st_size:,} B", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("pack", "posters", "motion"))
    parser.add_argument("src", type=Path, help="input root with per-engine directories")
    parser.add_argument("dest", type=Path, help="output root for this mode")
    parser.add_argument("--tracks", type=Path, default=ROOT / "stage" / "shots.json")
    parser.add_argument("--engine", choices=ENGINES, action="append")
    parser.add_argument("--shot", action="append")
    parser.add_argument("--height", type=int, choices=(720, 1080), default=720)
    parser.add_argument("--packed", action="store_true", help="read lossless .mkv rolls instead of PNGs")
    parser.add_argument("--threads", type=int, choices=range(1, 9), default=2)
    parser.add_argument(
        "--skip", action="store_true", help="skip existing files after checking counts and format"
    )
    args = parser.parse_args()
    if not all(shutil.which(p) for p in ("ffmpeg", "ffprobe")):
        parser.error(
            "Install ffmpeg with libx264, libx264rgb and ffprobe. For posters use cwebp or libwebp"
        )
    shots = read_shots(args.tracks)
    if set(args.shot or ()) - shots.keys():
        parser.error("Unknown shot")
    for engine in args.engine or ENGINES:
        for name in args.shot or shots:
            export(
                args.mode,
                args.src,
                args.dest,
                engine,
                name,
                shots[name],
                args.packed,
                args.threads,
                args.skip,
                args.height,
            )


if __name__ == "__main__":
    main()
