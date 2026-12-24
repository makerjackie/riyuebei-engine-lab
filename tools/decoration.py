"""Assemble the optional static detail pass. Do not edit the input archive."""
import argparse
from functools import lru_cache
import importlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np

from stage_from_tide import VERTEX

RANGES = {"harbour": 4100, "fixtures": 4200, "visitors": 4300}


@lru_cache(maxsize=6)
def _index(path, version):
    data = json.loads(path.read_text(encoding="utf-8"))
    return {item["id"]: item for item in data["meshes"]}


def read_mesh(stage, mesh_id):
    """Return independent, read-only arrays. No file remains mapped on Windows."""
    path = stage / "scene.json"
    item = _index(path, path.stat().st_mtime_ns)[mesh_id]
    with (stage / "scene.bin").open("rb") as f:
        f.seek(item["offset"])
        v = np.frombuffer(f.read(VERTEX.itemsize * item["vertices"]), VERTEX)
        tri = np.frombuffer(f.read(4 * item["indices"]), "<u4").reshape(-1, 3)
    if len(v) != item["vertices"] or tri.size != item["indices"] or tri.max() >= len(v):
        raise ValueError(f"invalid mesh {mesh_id}")
    return v, tri


def validated(positions, normals, uv, colours, faces, fx):
    p = np.asarray(positions, dtype="f")
    tris = np.asarray(faces)
    if (p.ndim != 2 or p.shape[1] != 3 or tris.ndim != 2 or tris.shape[1] != 3 or
            not np.issubdtype(tris.dtype, np.integer) or not tris.size or
            tris.min() < 0 or tris.max() >= len(p)):
        raise ValueError("invalid vertex or index array")
    tri = tris.astype("<u4", copy=False)
    a, b, c = p[tri].transpose(1, 0, 2)
    cross = np.cross(b - a, c - a)
    if normals is None:
        n = np.zeros_like(p)
        for t in tri.T:
            np.add.at(n, t, cross)
        n /= np.maximum(1.e-15, np.linalg.norm(n, axis=1)[:, None])
    else:
        n = np.asarray(normals, dtype="f")
    if n.shape != p.shape or not np.allclose(np.linalg.norm(n, axis=1), 1, atol=.003):
        raise ValueError("non-unit normal")
    dot = (cross * n[tri].sum(axis=1)).sum(axis=1)
    if (dot > 0).mean() < .7:
        raise ValueError("inverted winding on {:.1%} of faces".format((dot <= 0).mean()))
    v = np.zeros(len(p), VERTEX)
    v["p"], v["n"] = p, n
    if uv is not None:
        if np.shape(uv) != (len(p), 2):
            raise ValueError("invalid UVs")
        v["uv"] = uv
    if colours is None:
        v["rgb"][:, :3] = 255
    else:
        rgb = np.asarray(colours)
        if (rgb.shape != p.shape or not np.isfinite(rgb).all() or
                rgb.min() < 0 or rgb.max() > 255):
            raise ValueError("invalid colour")
        v["rgb"][:, :3] = np.rint(rgb)
    v["rgb"][:, 3] = fx
    if not all(np.isfinite(v[k]).all() for k in ("p", "n", "uv")):
        raise ValueError("non-finite attributes")
    return v, tri


def assemble(source, base, stage, modules):
    if base.resolve() == stage.resolve():
        raise ValueError("keep the undressed stage in a separate directory")
    spec = json.loads((base / "scene.json").read_text(encoding="utf-8"))
    meshes = spec["meshes"]
    used = {m["id"] for m in meshes}
    stage.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=stage) as name:
        tmp = Path(name)
        shutil.copyfile(base / "scene.bin", tmp / "scene.bin")
        shutil.copyfile(base / "scene.json", tmp / "scene.json")
        if (stage / "shots.json").is_file():
            shutil.copyfile(stage / "shots.json", tmp / "shots.json")
        shutil.copytree(base / "textures", tmp / "textures")
        with (tmp / "scene.bin").open("ab") as f:
            def add(id, label, positions, normals, uv, colours, faces, *, tint="ffffff",
                    fx=0, rough=.6, metal=.05, two=True, cast=True,
                    emission=(0., 0., 0.), texture=None):
                if id in used or not low <= id < low + 100:
                    raise ValueError(f"unexpected or repeated id {id}")
                if (len(bytes.fromhex(tint)) != 3 or not 0 <= rough <= 1 or
                        not 0 <= metal <= 1 or not 0 <= fx <= 255 or
                        len(emission) != 3 or min(emission) < 0 or not np.isfinite(emission).all()):
                    raise ValueError(f"bad material for {label}")
                v, tri = validated(positions, normals, uv, colours, faces, fx)
                tex = ""
                if texture is not None:
                    texture = Path(texture).resolve()
                    if texture.parent != (source / "Textures").resolve():
                        raise ValueError(f"texture outside source directory: {texture.name}")
                    tex = "textures/" + texture.name
                    shutil.copyfile(texture, tmp / tex)
                meshes.append(dict(id=id, label=label, offset=f.tell(), vertices=len(v),
                                   indices=tri.size, tint=tint, fx=fx, rough=rough,
                                   metal=metal, two=two, cast=cast, opacity=1., cutoff=0.,
                                   map=tex, repeat=False, emission=list(emission)))
                f.write(v.tobytes())
                f.write(tri.tobytes())
                used.add(id)

            for module in modules:
                low = RANGES[module]
                start = len(meshes)
                importlib.import_module(module).build(tmp, source, add)
                n = sum(m["indices"] // 3 for m in meshes[start:])
                print(f"{module}: {len(meshes)-start} batches, {n:,} triangles")
        (tmp / "scene.json").write_text(json.dumps(spec, ensure_ascii=False, allow_nan=False,
                                                   separators=(",", ":"))+"\n", encoding="utf-8")
        (stage / "textures").mkdir(exist_ok=True)
        for art in (tmp / "textures").iterdir():
            art.replace(stage / "textures" / art.name)
        for part in ("scene.bin", "scene.json"):
            (tmp / part).replace(stage / part)
    print(f'Total: {len(meshes)} batches, {sum(m["indices"] for m in meshes)//3:,} triangles')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--stage", type=Path, default=Path("stage"))
    parser.add_argument("--modules", choices=list(RANGES), nargs="+", default=list(RANGES))
    a = parser.parse_args()
    assemble(a.source, a.base, a.stage, a.modules)
