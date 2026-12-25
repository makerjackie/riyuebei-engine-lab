"""Build a single synchronous stream per shot, with no time interpolation."""

import argparse
import json
from pathlib import Path
import subprocess as sp
from PIL import Image

MAX_WEB_BYTES = 24 * 1024 * 1024
ORDER = ("three", "unity", "unreal", "godot")
TRACKS = ("bay", "skyline", "coast", "sail", "plaza", "dusk")


def probe(file, w, h, count):
    raw = sp.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-count_packets",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,r_frame_rate,nb_read_packets,start_time",
            "-of",
            "json",
            str(file),
        ]
    )
    stream = json.loads(raw)["streams"][0]
    # Some lossless Matroska streams report a misleading start_time after
    # probing. Test the actual presentation timestamps in display order.
    frames = sp.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "packet=pts_time",
            "-of",
            "csv=p=0",
            str(file),
        ]
    )
    stamps = [float(v) for v in frames.splitlines()]
    if len(stamps) != count or any(abs(t - i / 30) > 0.00051 for i, t in enumerate(sorted(stamps))):
        raise ValueError(f"Non-contiguous frame clock {file}")
    if (stream["width"], stream["height"], stream["r_frame_rate"], int(stream["nb_read_packets"])) != (
        w,
        h,
        "30/1",
        count,
    ):
        raise ValueError(f"Incompatible stream {file} {stream}")


def check_web_size(file):
    size = file.stat().st_size
    if not 0 < size < MAX_WEB_BYTES:
        raise ValueError(f"Web MP4 must be smaller than 24 MiB: {file} ({size} bytes)")
    return size


def build(source, folder, shot, frames, *, ocean=False, height=720):
    if height not in (720, 1080):
        raise ValueError("Expected a 720p or 1080p source")
    if ocean:
        files = [source / version / "unreal/coast.mkv" for version in ("previous", "native")]
        layout = "[t0][t1]hstack=inputs=2:shortest=1"
    else:
        files = [source / name / (shot + ".mkv") for name in ORDER]
        layout = "[t0][t1][t2][t3]xstack=inputs=4:layout=0_0|1280_0|0_720|1280_720:shortest=1"
    folder.mkdir(parents=True, exist_ok=True)
    args = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-xerror", "-filter_complex_threads", "2"]
    inputs = []
    for i, path in enumerate(files):
        probe(path, height * 16 // 9, height, frames)
        args.extend(["-threads", "1", "-i", str(path)])
        # Downsample each camera in RGB, so the scaler never sees an adjacent pane.
        resize = ",scale=1280:720:flags=lanczos+accurate_rnd,format=bgr24" if height == 1080 else ""
        inputs.append(f"[{i}:v]settb=1/30,setpts=N{resize}[t{i}]")
    # All 8-bit RGB frames are combined before any chroma subsampling.
    graph = ";".join(
        inputs
        + [
            layout + ",split=2[full][still]",
            "[full]scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p[v]",
            f"[still]select=eq(n\\,{frames // 2}),format=bgr24[p]",
        ]
    )
    tmp = folder / (shot + ".tmp.mp4")
    poster = folder / (shot + ".tmp.png")
    args.extend(
        [
            "-filter_complex",
            graph,
            "-map",
            "[v]",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-threads",
            "4",
            "-crf",
            "16",
            "-maxrate:v",
            "15500k",
            "-bufsize:v",
            "21000k",
            "-g",
            "15",
            "-color_range",
            "tv",
            "-color_primaries",
            "bt709",
            "-colorspace",
            "bt709",
            "-color_trc",
            "bt709",
            "-movflags",
            "+faststart",
            "-fps_mode",
            "passthrough",
            str(tmp),
            "-map",
            "[p]",
            "-frames:v",
            "1",
            "-c:v",
            "png",
            "-threads",
            "1",
            "-update",
            "1",
            str(poster),
        ]
    )
    sp.run(args, check=True)
    probe(tmp, 2560, 720 if ocean else 1440, frames)
    size = check_web_size(tmp)
    if not ocean:
        with Image.open(poster) as still:
            still.save(folder / (shot + ".webp"), quality=94, method=5)
    poster.unlink()
    tmp.replace(folder / (shot + ".mp4"))
    print(folder, shot, frames, size, "bytes", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="One directory of four lossless RGB rolls")
    parser.add_argument("out", type=Path)
    parser.add_argument("--tracks", type=Path, default=Path("stage/shots.json"))
    parser.add_argument("--height", type=int, choices=(720, 1080), default=720,
                        help="Source roll height. Each web pane stays 1280x720.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--shot", choices=TRACKS, action="append")
    mode.add_argument("--ocean", action="store_true", help="Compare previous and native UE coast from rolls root")
    args = parser.parse_args()
    lengths = {t["id"]: len(t["frames"]) for t in json.loads(args.tracks.read_text("utf8"))["shots"]}
    if args.ocean:
        build(args.source, args.out, "ocean", lengths["coast"], ocean=True, height=args.height)
    else:
        for shot in args.shot or TRACKS:
            build(args.source, args.out, shot, lengths[shot], height=args.height)
