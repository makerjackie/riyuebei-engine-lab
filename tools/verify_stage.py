"""Geometry, renderer contract and camera checks. Needs NumPy, no GPU."""
import argparse
import json
import math
from pathlib import Path

import numpy as np

from prepare import ROOT

VERTEX = np.dtype([("p", "<3f"), ("n", "<3f"), ("uv", "<2f"), ("colour", "4u1")])


def ensure(value, message):
    if not value:
        raise ValueError(message)


def audit(stage):
    scene = json.loads((stage/"scene.json").read_text(encoding="utf-8"))
    tracks = json.loads((stage/"shots.json").read_text(encoding="utf-8"))
    ensure(scene["version"] == tracks["version"] == 1, "unsupported stage")
    ensure((tracks["width"], tracks["height"], tracks["fps"]) == (1280, 720, 30), "track format")
    ensure(scene["data"] == "scene.bin", "unexpected scene payload")
    count = 0
    for s in tracks["shots"]:
        key = s["id"]
        ensure(0 <= s["night"] <= 1 and s["fog"] > 0, key)
        ensure(abs(np.linalg.norm(s["sun"])-1) < .00001, f"solar direction {key}")
        ensure((stage/s["sky"]).is_file(), f"sky {key}")
        frames = s["frames"]
        eye = np.array([f["eye"] for f in frames], float)
        target = np.array([f["target"] for f in frames], float)
        forward = target-eye
        ensure(eye.shape[1] == 3 and np.isfinite(eye).all(), f"camera {key}")
        ensure(np.linalg.norm(forward[:,[0,2]], axis=1).min() > 1, f"vertical view {key}")
        ensure(eye[:,1].min() > -2.35, f"camera below water {key}")
        ensure(all(10 < f["vfov"] < 90 for f in frames), f"lens {key}")
        dt = np.diff([f["time"] for f in frames])
        ensure(np.max(np.abs(dt - 1/30)) < .000002, f"frame time {key}")
        ensure(np.max(np.linalg.norm(np.diff(eye, axis=0), axis=1)) < 1.6, f"jump cut {key}")
        count += len(frames)
    ensure(len(set(s["id"] for s in tracks["shots"])) == len(tracks["shots"]), "duplicate rail")
    maps, ids, vertex_total, faces = set(), set(), 0, 0
    apex = {1: -math.inf, 2: -math.inf}
    with (stage/"scene.bin").open("rb") as src:
        for m in scene["meshes"]:
            key = m["id"]
            ensure(key not in ids and key != 235, f"duplicate or excluded mesh {key}")
            ids.add(key)
            if m["map"]:
                ensure((stage/m["map"]).is_file(), f"material map {key}")
                maps.add(m["map"])
            ensure(len(bytes.fromhex(m["tint"])) == 3, f"tint {key}")
            ensure(all(math.isfinite(x) and x >= 0 for x in m["emission"]), f"light {key}")
            nv, ni = m["vertices"], m["indices"]
            ensure(src.tell() == m["offset"] and nv >= 3 and ni >= 3 and ni % 3 == 0, f"span {key}")
            v = np.fromfile(src, VERTEX, nv)
            tris = np.fromfile(src, "<u4", ni).reshape(-1, 3)
            ensure(len(v) == nv and tris.size == ni and tris.max() < nv, f"index {key}")
            ensure(all(np.isfinite(v[k]).all() for k in ("p", "n", "uv")), f"attribute {key}")
            lengths = np.linalg.norm(v["n"], axis=1)
            ensure(np.max(abs(lengths-1)) < .004, f"normals {key}")
            if key in (129, 131) or key >= 4100:
                a, b, c = v["p"][tris].transpose(1,0,2)
                N = v["n"][tris].sum(axis=1)
                dot = (np.cross(b-a,c-a)*N).sum(axis=1)
                ensure((dot > 0).mean() > .7, f"reversed faces {key}")
            if m["fx"] in apex:
                apex[m["fx"]] = max(apex[m["fx"]], float(v["p"][:,1].max()))
            vertex_total += nv
            faces += ni//3
        ensure(not src.read(1), "unreferenced bytes")
    ensure(all(abs(a-b) < 1.2 for a,b in zip(apex.values(), (90,60))), f"height {apex}")
    print(f"{len(ids)} components, {vertex_total:,} vertices, {faces:,} triangles, {len(maps)} maps")
    print(f"Sun / Moon extrema {apex[1]:.2f}m / {apex[2]:.2f}m")
    print(f"{len(tracks['shots'])} camera rails, {count:,} poses")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", type=Path, nargs="?", default=ROOT/"stage")
    audit(p.parse_args().stage)
