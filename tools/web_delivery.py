# SPDX-License-Identifier: MIT
"""Build the unchanged static Three.js player and a losslessly packed variant.

Run after tools/prepare.py and npm ci in three/. Requires Python 3.10+ and NumPy.
  python tools/web_delivery.py --out artifacts/web
  node three/delivery/benchmark.mjs artifacts/web artifacts/web/http.json 3 100
"""
import argparse
from gzip import compress
import json
from pathlib import Path
import re
import struct
from time import perf_counter

import numpy as np

import player_samples
import prepare

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "stage"
ADAPTER = ROOT / "three/delivery"


def pack(data):
    return compress(data, compresslevel=6, mtime=0)


def document(obj):
    return pack(json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode())


def encode(words):
    # Treat floats, packed colors and indices as opaque little-endian words.
    # Each channel has its own delta predictor, reset at each mesh boundary.
    diff = np.diff(words, axis=0, prepend=np.zeros_like(words[:1]))
    zigzag = (diff << 1) ^ (diff.view("<i4") >> 31).view("<u4")
    return np.ascontiguousarray(zigzag).view("u1").T.tobytes()


def geometry(layout, path, files, target_bytes=6 * 2**20):
    words = np.memmap(path, dtype="<u4", mode="r")
    chunks = []
    first = 0
    offset = 0
    payload = bytearray()
    for i, mesh in enumerate(layout["meshes"]):
        if mesh["offset"] != offset:
            raise ValueError("Expected contiguous v1 mesh records")
        n, count = mesh["vertices"], mesh["indices"]
        a = offset // 4
        b = a + 9 * n
        payload.extend(encode(words[a:b].reshape(n, 9)))
        payload.extend(encode(words[b:b+count].reshape(count, 1)))
        offset = (b + count) * 4
        if len(payload) >= target_bytes or i + 1 == len(layout["meshes"]):
            name = f"blocks/{len(chunks):03}.pack"
            files["stage/" + name] = pack(payload)
            chunks.append({"file": name, "first": first, "end": i + 1})
            first = i + 1
            payload.clear()
    if offset != words.nbytes:
        raise ValueError("Unexpected geometry size")
    return dict(layout, blocks=chunks, byteLength=offset)


def unpack_hdr(payload):
    # Read the v1 asset pack's Radiance RGBE, preserving all four integer channels.
    matched = re.match(rb"#\?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y (\d+) \+X (\d+)\n", payload)
    if not matched:
        raise ValueError("Unrecognised Radiance header")
    height, width = map(int, matched.groups())
    pos = matched.end()
    data = bytearray()
    sync = b"\x02\x02" + width.to_bytes(2, "big")
    for _ in range(height):
        if payload[pos:pos + 4] != sync:
            raise ValueError("Invalid RGBE row marker")
        pos += 4
        end = len(data) + width * 4
        while len(data) < end:
            length = payload[pos]
            pos += 1
            if length > 128:
                data.extend(payload[pos:pos + 1] * (length - 128))
                pos += 1
            elif length:
                data.extend(payload[pos:pos + length])
                pos += length
            else:
                raise ValueError("Empty RGBE run")
    if pos != len(payload):
        raise ValueError("Trailing bytes in HDR")
    return np.frombuffer(data, dtype="u1").reshape(height, 4, width)


def sky(path):
    channels = unpack_hdr(path.read_bytes())
    height, _, width = channels.shape
    if tuple(channels[0, :2, 0]) == (2, 2) and channels[0, 2, 0] < 128:
        raise ValueError("Ambiguous flat RGBE signature")
    delta = np.diff(channels, axis=2, prepend=np.zeros_like(channels[:, :, :1]))
    return pack(struct.pack("<II", width, height) + delta.transpose(1, 0, 2).tobytes())


def compact(original):
    files = {
        k: v for k, v in original.items()
        if not k.startswith("stage/") or k.startswith("stage/textures/") or k == "stage/ATTRIBUTION.md"
    }
    files["src/contract.base.js"] = files["src/contract.js"]
    files["src/contract.js"] = ADAPTER / "contract.js"
    files["src/inflate.js"] = ADAPTER / "inflate.js"
    files["engine/HDRLoader.base.js"] = files["engine/HDRLoader.js"]
    files["engine/HDRLoader.js"] = ADAPTER / "HDRLoader.js"
    files["README.txt"] += (
        "\n无损压缩版需要支持 DecompressionStream 的现代浏览器。"
        "请将 .pack 作为普通二进制文件提供。\n"
    ).encode()
    scene = json.loads((STAGE / "scene.json").read_text(encoding="utf-8"))
    layout = geometry(scene, STAGE / scene["data"], files)
    files["stage/scene.pack"] = document(layout)
    book = json.loads((STAGE / "shots.json").read_text(encoding="utf-8"))
    for shot in book["shots"]:
        files["stage/tracks/" + shot["id"] + ".pack"] = document(shot.pop("frames"))
    files["stage/shots.pack"] = document(book)
    for name in sorted({s["sky"] for s in book["shots"]}):
        files["stage/" + name + ".pack"] = sky(STAGE / name)
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="new directory for both complete ZIPs")
    out = parser.parse_args().out
    lock = json.loads((ROOT / "stage.lock.json").read_text(encoding="utf-8"))
    prepare.install(STAGE, lock, check=True)
    raw = player_samples.three_files()
    raw["LICENSE"] = ROOT / "LICENSE"
    raw.update({"stage/" + name: STAGE / name for name in [*lock["files"], "shots.json"]})
    out.mkdir(parents=True, exist_ok=False)
    report = {"stage": lock["version"], "compression": "ZIP DEFLATE level 6"}
    for variant in ("original", "compact"):
        dest = out / variant
        dest.mkdir()
        start = perf_counter()
        files = raw if variant == "original" else compact(raw)
        elapsed = perf_counter() - start
        row = player_samples.measure(dest, "three", files)
        row["transformSeconds"] = round(elapsed, 3)
        report[variant] = row
        print(variant, json.dumps(row), flush=True)
        (out / "sizes.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
