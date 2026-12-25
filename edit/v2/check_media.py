"""Check the encoded screening independently of the edit pass."""

import argparse
import json
from contextlib import ExitStack
from pathlib import Path
import subprocess as sp
import cv2
import numpy as np
from atlas import ORDER, check_web_size, probe
from film import EDL, H, W, plan, roll_height

cv2.setNumThreads(1)


def reader(handles, path):
    stream = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    handles.callback(stream.release)
    if not stream.isOpened():
        raise RuntimeError(path)
    return stream


def sample(cap, frame):
    while int(cap.get(cv2.CAP_PROP_POS_FRAMES)) < frame:
        if not cap.grab():
            raise ValueError("Short roll")
    ok, img = cap.read()
    if not ok or int(cap.get(cv2.CAP_PROP_POS_FRAMES)) != frame + 1:
        raise ValueError(f"Cannot read frame {frame}")
    return img


def reference(img, height):
    if img.shape != (height, height * 16 // 9, 3):
        raise ValueError(f"Expected {height}p reference roll, got {img.shape}")
    # Independent resampler. Web pictures remain 720p per quadrant.
    return img if height == H else cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA)


def atlas(rolls, folder, manifest, version, height=H):
    for shot in manifest["shots"]:
        s, n = shot["id"], shot["frames"]
        path = folder / "media" / version
        file = path / f"{s}.mp4"
        check_web_size(file)
        probe(file, 2560, 1440, n)
        still = cv2.imread(str(path / f"{s}.webp"))
        if still is None or still.shape != (1440, 2560, 3):
            raise ValueError(s)
        errors = []
        with ExitStack() as stack:
            mosaic = reader(stack, file)
            src = [reader(stack, rolls / version / e / f"{s}.mkv") for e in ORDER]
            for frame in [0, n // 2, n - 1]:
                sheet = sample(mosaic, frame)
                for i, cap in enumerate(src):
                    y, x = (i // 2) * 720, (i % 2) * 1280
                    original = reference(sample(cap, frame), roll_height(version, height))
                    for board in [sheet, still] if frame == n // 2 else [sheet]:
                        crop = board[y : y + 720, x : x + 1280]
                        # Allow for YUV conversion and compression. This is a check
                        # for wrong quadrants or shots, not proof of pixel identity.
                        err = float(np.mean(cv2.absdiff(original, crop)))
                        if err > 10:
                            raise ValueError((version, s, frame, ORDER[i], err))
                        errors.append(err)
            if mosaic.grab():
                raise ValueError("Extra frames")
        print(version, s, "panels", len(errors), "max MAE", round(max(errors), 3), flush=True)


def ocean(rolls, folder, tracks, height=H):
    n = next(len(t["frames"]) for t in tracks["shots"] if t["id"] == "coast")
    path = folder / "ocean.mp4"
    check_web_size(path)
    probe(path, 2560, 720, n)
    worst = 0
    with ExitStack() as stack:
        pair = reader(stack, path)
        sources = [reader(stack, rolls / v / "unreal/coast.mkv") for v in ("previous", "native")]
        for i in range(n):
            frame = sample(pair, i)
            for j, cap in enumerate(sources):
                original = reference(sample(cap, i), height)
                pane = frame[:, 1280 * j : 1280 * (j + 1)]
                err = float(cv2.absdiff(original, pane).mean())
                if err > 10:
                    raise ValueError(("ocean", i, j, err))
                worst = max(worst, err)
        if any(stream.grab() for stream in [pair, *sources]):
            raise ValueError("Extra frames")
    print("ocean", n, "panels", 2 * n, "max MAE", round(worst, 3))


def film(folder, tracks, height=H):
    path = folder / "film.mp4"
    probe(path, height * 16 // 9, height, EDL["end"])
    meta = json.loads(sp.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)]))
    audio = [s for s in meta["streams"] if s["codec_type"] == "audio"]
    if len(audio) != 1 or audio[0]["channels"] != 2 or audio[0]["sample_rate"] != "48000":
        raise ValueError("Expected stereo 48 kHz")
    if abs(float(audio[0]["duration"]) - EDL["end"] / 30) > 0.0334:
        raise ValueError("Audio length")
    sp.run(
        ["ffmpeg", "-v", "error", "-xerror", "-i", str(path), "-map", "0:a", "-f", "null", "-"], check=True
    )
    with ExitStack() as stack:
        video = reader(stack, path)
        last = None
        for cut, n, _ in plan(tracks):
            prev = None
            changes = []
            for i in range(cut["at"], cut["at"] + n):
                img = sample(video, i)
                if last is not None and np.array_equal(last, img):
                    raise ValueError(f"Repeated image {i}")
                last = img
                gray = cv2.cvtColor(
                    cv2.resize(img, (320, 180), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY
                )
                if gray.std() < 4 or not 5 < gray.mean() < 250:
                    raise ValueError(f"Exposure {i}")
                if prev is not None:
                    changes.append(float(cv2.absdiff(prev, gray).mean()))
                prev = gray
            print(cut["at"], cut["layout"], cut["shot"], n, "max change", round(max(changes), 3))
        if video.grab():
            raise ValueError("Extra frames")
    print("OK", EDL["end"], "frames", audio[0]["duration"], "seconds of stereo")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("mode", choices=["film", "base", "native", "ocean"])
    p.add_argument("--rolls", type=Path)
    p.add_argument("--height", type=int, choices=(720, 1080), default=H,
                   help="Film and native/previous roll height. Base rolls and web panes remain 720p.")
    p.add_argument("--tracks", type=Path, default=Path("stage/shots.json"))
    p.add_argument("--manifest", type=Path, default=Path("web/v2/data.json"))
    args = p.parse_args()
    if args.mode == "film":
        film(args.folder, json.loads(args.tracks.read_text("utf8")), args.height)
    else:
        if args.rolls is None:
            p.error("Provide --rolls")
        if args.mode == "ocean":
            ocean(args.rolls, args.folder, json.loads(args.tracks.read_text("utf8")), args.height)
        else:
            atlas(args.rolls, args.folder, json.loads(args.manifest.read_text("utf8")), args.mode, args.height)
