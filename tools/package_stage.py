"""Publishers only: pack the allowlisted render inputs, with deterministic headers."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile

from prepare import ROOT, file_sha, validate_names


def build(stage, out, version):
    if not re.fullmatch(r"stage-v[0-9]+", version):
        raise ValueError("expected stage-vN")
    scene = json.loads((stage / "scene.json").read_text(encoding="utf-8"))
    shots = json.loads((stage / "shots.json").read_text(encoding="utf-8"))
    files = {"scene.bin", "scene.json"}
    files |= {m["map"] for m in scene["meshes"] if m["map"]}
    files |= {shot["sky"] for shot in shots["shots"]}
    files.add("ATTRIBUTION.md")
    validate_names(files)
    out.mkdir(parents=True, exist_ok=True)
    arc = out / (version + ".tar.xz")
    partial = arc.with_suffix(".part")
    manifest = {"version": version, "archive": arc.name,
                "url": "https://github.com/makerjackie/riyuebei-engine-lab/releases/download/"
                       f"{version}/{arc.name}", "files": {}}
    with tarfile.open(partial, "w:xz", preset=5, format=tarfile.USTAR_FORMAT) as tar:
        for rel in sorted(files):
            data = (ROOT / "docs" / "credits.md" if rel == "ATTRIBUTION.md" else stage / rel)
            if not data.is_file() or data.is_symlink():
                raise ValueError(rel)
            if rel == "ATTRIBUTION.md":
                content = data.read_text(encoding="utf-8").encode("utf-8")
                src = io.BytesIO(content)
                size = len(content)
                digest = hashlib.sha256(content).hexdigest()
            else:
                size = data.stat().st_size
                digest = file_sha(data)
                src = data.open("rb")
            info = tarfile.TarInfo(rel)
            info.size = size
            info.mode = 0o644
            manifest["files"][rel] = {"bytes": size, "sha256": digest}
            with src:
                tar.addfile(info, src)
            if size > 1024**2:
                print(f"{rel} {size:,} bytes", flush=True)
    partial.replace(arc)
    manifest.update(bytes=arc.stat().st_size, sha256=file_sha(arc))
    (out / "stage.lock.json").write_bytes((json.dumps(manifest, indent=2)+"\n").encode("utf-8"))
    print(f"{arc.name} {manifest['bytes']:,} bytes sha256 {manifest['sha256']}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stage", type=Path, default=ROOT / "stage")
    p.add_argument("--out", type=Path, default=ROOT / "artifacts")
    p.add_argument("--version", default="stage-v1")
    args = p.parse_args()
    build(args.stage, args.out, args.version)
