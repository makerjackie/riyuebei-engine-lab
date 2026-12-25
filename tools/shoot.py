# SPDX-License-Identifier: MIT
"""One CLI for the four existing camera adapters. Python 3.10+, standard library.

No builds, downloads or package installs. Prepare each selected engine first.
The default run exports just the midpoint of one shot in the browser.
"""

import argparse
import json
import os
import re
import struct
import subprocess as sp
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINES = ("three", "godot", "unity", "unreal")


def select(choices, keys):
    allowed = list(keys)
    if "all" in choices:
        if len(choices) > 1:
            raise ValueError('Specify either "all" or a list of individual keys')
        return allowed
    if any(key not in allowed for key in choices):
        raise ValueError(f"Unknown key. Choose from {allowed}")
    return list(dict.fromkeys(choices))


def plan(tracks, args):
    if (tracks["version"], tracks["width"], tracks["height"], tracks["fps"]) != (1, 1280, 720, 30):
        raise ValueError("Expected a 720p30 v1 track file")
    sizes = {}
    for shot in tracks["shots"]:
        name = shot["id"]
        if not re.fullmatch("[a-z0-9_-]+", name) or name in sizes or not shot["frames"]:
            raise ValueError(f"Invalid track {name}")
        sizes[name] = len(shot["frames"])
    for engine in select(args.engine or ["three"], ENGINES):
        for name in select(args.shot or ["bay"], sizes):
            n = sizes[name]
            first = args.frame if args.frame is not None else n // 2
            if first < 0 or first >= n:
                raise ValueError(f"Invalid frame {first}. {name} contains {n} frames")
            yield {
                "engine": engine,
                "shot": name,
                "first": 0 if args.full else first,
                "end": n if args.full else first + 1,
            }


def command(job, folder, args):
    engine, shot = job["engine"], job["shot"]
    first, end = str(job["first"]), str(job["end"])
    stage, out = str(args.stage), str(folder)
    hd = getattr(args, "height", 720) == 1080
    if engine == "three":
        cmd = [
            "node",
            str(ROOT / "three/render.mjs"),
            "--stage",
            stage,
            "--shot",
            shot,
            "--start",
            first,
            "--end",
            end,
            "--samples",
            "4",
            "--out",
            out,
        ]
        if args.angle:
            cmd.extend(["--angle", args.angle])
        if args.chrome:
            cmd.extend(["--chrome", str(args.chrome)])
        return cmd + (["--height", "1080"] if hd else [])
    if engine == "godot":
        return [
            args.godot,
            "--path",
            str(ROOT / "godot"),
            "--rendering-method",
            "forward_plus",
            "--rendering-driver",
            "vulkan",
            "--audio-driver",
            "Dummy",
            "--disable-vsync",
            "--fixed-fps",
            "30",
            "--quit-after",
            str(job["end"] - job["first"] + 280),
            *(["--script", "res://capture_fhd.gd"] if hd else []),
            "--",
            "--stage",
            stage,
            "--shot",
            shot,
            "--first",
            first,
            "--end",
            end,
            "--out",
            out,
            "--warmup",
            "18",
        ]
    common = ["-Stage", stage, "-Shot", shot, "-First", first, "-End", end, "-OutputDir", out]
    if hd:
        common += ["-Height", "1080"]
    pwsh = ["pwsh", "-NoProfile", "-NonInteractive", "-File"]
    if engine == "unity":
        return pwsh + [str(ROOT / "unity/Capture.ps1"), "-Scale", "2"] + common
    cmd = pwsh + [str(ROOT / "unreal/Run.ps1"), "Capture", "-Warmup", "48"] + common
    if getattr(args, "preset", None):
        cmd.extend(["-Preset", args.preset])
    if args.ue:
        cmd.extend(["-Engine", str(args.ue)])
    if args.shared_host:
        cmd.append("-SharedHost")
    return cmd


def validate_files(folder, job, height=720):
    for n in range(job["first"], job["end"]):
        path = folder / f"{n:05d}.png"
        with path.open("rb") as f:
            header = f.read(25)
            f.seek(-12, 2)
            iend = f.read(12)
        if (
            header[:8] != b"\x89PNG\r\n\x1a\n"
            or header[12:16] != b"IHDR"
            or header[16:] != struct.pack(">IIB", height * 16 // 9, height, 8)
            or iend != b"\x00\x00\x00\x00IEND\xaeB\x60\x82"
        ):
            raise ValueError(f"Expected a complete 8-bit {height}p PNG: {path}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", action="append", choices=(*ENGINES, "all"))
    parser.add_argument("--shot", action="append", help="default: bay. Repeat or select all")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--frame", type=int, help="absolute zero-based frame number (default: middle)")
    group.add_argument("--full", action="store_true", help="capture complete track(s)")
    parser.add_argument("--stage", type=Path, default=ROOT / "stage")
    parser.add_argument("--output", type=Path, default=ROOT / "renders")
    parser.add_argument("--height", type=int, choices=(720, 1080), default=720)
    parser.add_argument("--preset", help="UE only: test key in unreal/Config/OceanTests.json")
    parser.add_argument("--angle", choices=["vulkan"])
    parser.add_argument("--chrome", type=Path)
    parser.add_argument("--godot", default=os.environ.get("GODOT_BIN", "godot"))
    parser.add_argument("--ue", type=Path, help="Unreal Engine installation path, or set UE_ROOT")
    parser.add_argument("--shared-host", action="store_true", help="UE only: pass -Multiprocess")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--replace", action="store_true", help="allow replacing the requested frame numbers"
    )
    args = parser.parse_args(argv)
    args.stage = args.stage.resolve()
    args.output = args.output.resolve()
    try:
        jobs = list(plan(json.loads((args.stage / "shots.json").read_text(encoding="utf-8")), args))
        if not jobs:
            raise ValueError("No camera jobs")
        inputs = []
        for job in jobs:
            folder = args.output / job["engine"] / job["shot"]
            cmd = command(job, folder, args)
            print(json.dumps(cmd, ensure_ascii=False), flush=True)
            inputs.append((job, folder, cmd))
            if not args.dry_run and not args.replace:
                for n in range(job["first"], job["end"]):
                    if (folder / f"{n:05d}.png").exists():
                        raise FileExistsError(
                            f"Existing output in {folder}. Choose a new --output or use --replace"
                        )
        if args.dry_run:
            print(f"{len(jobs)} jobs, {sum(j['end'] - j['first'] for j in jobs)} frames")
            return 0
        args.output.mkdir(parents=True, exist_ok=True)
        manifest = args.output / "jobs.json"
        if manifest.exists() and not args.replace:
            raise FileExistsError("This batch already has a jobs.json. Use a new --output or --replace")
        manifest.write_text(json.dumps(jobs, indent=2) + "\n", encoding="utf-8")
        for job, folder, cmd in inputs:
            folder.mkdir(parents=True, exist_ok=True)
            log = folder / f"{job['first']}-{job['end']}.txt"
            print(f"{job['engine']}/{job['shot']}: {log}", flush=True)
            with log.open("wb") as handle:
                sp.run(cmd, cwd=ROOT, check=True, stdout=handle, stderr=sp.STDOUT)
            validate_files(folder, job, args.height)
        print(
            f'Complete. Full image QA: python tools/check_frames.py "{args.output}" --list "{manifest}" --report "{args.output / "audit.json"}" --height {args.height} --align'
        )
    except (OSError, KeyError, ValueError, sp.CalledProcessError) as e:
        print(f"Capture stopped: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
