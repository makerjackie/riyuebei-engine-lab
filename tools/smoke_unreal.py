# SPDX-License-Identifier: MIT
"""Verify a local Win64 Shipping ZIP produced by unreal/Package.ps1 -SkipSmoke.

Run in a noninteractive Windows session with Python 3.10+ and Pillow:
  python tools/smoke_unreal.py packages/unreal --reference work/final --out packages/ue-proof

Keep the original archive/ tree and measurement.json. Supply a fresh --out.
The optional reference is <root>/unreal/bay/00150.png. Temporal rendering
can change the pixels, so the RGB difference is reported without a threshold.
"""

import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter
from zipfile import ZipFile

import smoke_players as smoke
from prepare import file_sha


def inventory(root):
    return {p.relative_to(root).as_posix(): file_sha(p) for p in root.rglob("*") if p.is_file()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="output directory of Package.ps1")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--cores", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--warmup", type=int, default=48, help="Fixed frames before capture, 1 to 240")
    parser.add_argument("--timeout", type=int, default=240, help="player timeout in seconds")
    args = parser.parse_args()
    if not 1 <= args.warmup <= 240:
        parser.error("Expected 1 to 240 warmup frames")
    if args.timeout <= 0:
        parser.error("Timeout must be positive")
    package = args.package.resolve()
    out = args.out.resolve()
    player = out / "extracted"
    frames = out / "unreal" / "bay"
    if out.is_relative_to(package / "archive"):
        parser.error("Do not write inside the original archive tree")
    out.mkdir(parents=True, exist_ok=False)
    report = {
        "target": "PearlLab Win64 Shipping",
        "compression": ".NET ZIP Optimal",
        "status": "pending",
        "shot": "bay",
        "frame": 150,
        "cores": args.cores,
        "warmup": args.warmup,
        "timing": "one extraction including CRC, separate SHA-256 verification",
    }

    def save():
        tmp = out / "report.json.tmp"
        tmp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        tmp.replace(out / "report.json")

    @contextmanager
    def step(name):
        report["step"] = name
        save()
        start = perf_counter()
        try:
            yield
        finally:
            report[name + "Seconds"] = round(perf_counter() - start, 3)
            save()

    try:
        with step("preflight"):
            smoke.require_background()
            recorded = json.loads((package / "measurement.json").read_text(encoding="utf-8-sig"))
            archive = package / "PearlLab-Win64-Shipping.zip"
            report.update(zipBytes=archive.stat().st_size, sha256=file_sha(archive))
            if report["zipBytes"] != recorded["zipBytes"] or report["sha256"] != recorded["sha256"].lower():
                raise ValueError("Shipping ZIP differs from measurement.json")
            roots = [
                p.parent
                for p in (package / "archive").rglob("PearlLab.exe")
                if (p.parent / "PearlLab/Content/Paks").is_dir()
            ]
            if len(roots) != 1:
                raise ValueError("Expected one original Shipping player in archive/")
            original = inventory(roots[0])
            (out / "files.json").write_text(
                json.dumps(original, sort_keys=True, indent=2) + "\n", encoding="utf-8"
            )
        with step("extract"):
            with ZipFile(archive) as z:
                z.extractall(player)
        with step("verify"):
            actual = inventory(player)
            report["playerFiles"] = len(actual)
            report["playerBytes"] = sum((player / name).stat().st_size for name in actual)
            if actual != original:
                report["mismatches"] = sorted(
                    k for k in original.keys() | actual.keys() if original.get(k) != actual.get(k)
                )
                raise ValueError("Extracted files differ from the packaged player")
            report["verifiedFiles"] = len(actual)
            if any(report[key] != recorded[key] for key in ("playerBytes", "playerFiles")):
                raise ValueError("Player size or count differs from measurement.json")
            for name in ("PearlLab.exe", "stage/scene.json", "stage/shots.json"):
                if name not in actual:
                    raise ValueError(f"Missing player file: {name}")
            report["shotsSha256"] = actual["stage/shots.json"]
            report["notices"] = {name: name in actual for name in ("LICENSE", "credits.md")}
        frames.mkdir(parents=True)
        # Only the extracted launcher and its own cooked content and stage.
        # No editor, -PearlStage override or dependency on the source tree.
        with step("smoke"):
            smoke.run(
                [
                    player / "PearlLab.exe",
                    "-unattended",
                    "-NoCrashDialog",
                    "-NoSplash",
                    "-NoSound",
                    "-NoSteam",
                    "-NoAnalytics",
                    "-NoLoadingScreen",
                    "-NoMovie",
                    "-NoVSync",
                    "-RenderOffscreen",
                    "-Multiprocess",
                    f"-corelimit={args.cores}",
                    "-windowed",
                    "-ForceRes",
                    "-ResX=1280",
                    "-ResY=720",
                    "-dx12",
                    "-SM6",
                    "-PearlShot=bay",
                    "-PearlFirst=150",
                    "-PearlEnd=151",
                    f"-PearlWarmup={args.warmup}",
                    f"-PearlOut={frames}",
                ],
                player,
                out / "console.log",
                args.timeout,
            )
        with step("decode"):
            if list(frames.glob("*.png")) != [frames / smoke.PNG]:
                raise ValueError("Expected exactly bay/00150.png from the extracted launcher")
            image = smoke.pixels(frames / smoke.PNG)
            report.update(size=list(image.size), rgbSha256=hashlib.sha256(image.tobytes()).hexdigest())
            report["smoke"] = "decoded 1280x720, exposure and shader checks passed"
        if args.reference:
            with step("compare"):
                reference = smoke.pixels(args.reference / "unreal/bay" / smoke.PNG)
                report["comparison"] = smoke.compare(image, reference)
                report["comparisonPolicy"] = "informational, temporal history may differ"
        report.update(status="ok", step="complete")
    except Exception as exc:
        report.update(status="failed", error=f"{type(exc).__name__}: {exc}")
    finally:
        save()
    print(json.dumps(report, indent=2))
    return int(report["status"] != "ok")


if __name__ == "__main__":
    sys.exit(main())
