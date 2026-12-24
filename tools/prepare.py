"""Fetch and verify an immutable scene snapshot. Python 3.10+, standard library."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tarfile
from tempfile import TemporaryDirectory
from urllib.request import urlopen

import shots

ROOT = Path(__file__).resolve().parents[1]
FILES = re.compile(r"scene\.(?:bin|json)|ATTRIBUTION\.md|sky/[a-z0-9_-]+\.hdr|textures/[a-zA-Z0-9_-]+\.(?:jpg|png)")


def validate_names(files):
    seen = set()
    for name in files:
        if not FILES.fullmatch(name) or name.casefold() in seen:
            raise ValueError(f"unexpected path in manifest: {name!r}")
        seen.add(name.casefold())
    if not {"scene.bin", "scene.json", "attribution.md"} <= seen:
        raise ValueError("incomplete manifest")


def file_sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for data in iter(lambda: f.read(2**20), b""):
            h.update(data)
    return h.hexdigest()


def valid(path, entry):
    return (path.is_file() and not path.is_symlink() and path.stat().st_size == entry["bytes"]
            and file_sha(path) == entry["sha256"])


def tracks():
    return (json.dumps(shots.create(), separators=(",", ":")) + "\n").encode()


def issues(folder, lock):
    return [name for name, spec in lock["files"].items() if not valid(folder/name, spec)]


def fetch(remote, dest, size):
    print(f"Downloading {remote} ({size/1e6:.1f} MB)", flush=True)
    if not remote.startswith("https://github.com/makerjackie/riyuebei-engine-lab/releases/download/"):
        raise ValueError("unexpected release host")
    with urlopen(remote, timeout=120) as response, dest.open("xb") as f:
        if not response.geturl().startswith("https://"):
            raise ValueError("insecure redirect")
        for data in iter(lambda: response.read(2**20), b""):
            if f.tell()+len(data) > size:
                raise ValueError("oversized archive")
            f.write(data)


def extract(arc, dest, lock):
    if not valid(arc, lock):
        raise ValueError("wrong archive size or SHA-256")
    remaining = set(lock["files"])
    with tarfile.open(arc, "r:xz") as tar:
        for member in tar:
            name = member.name
            if (name not in remaining or not member.isfile() or
                    member.size != lock["files"][name]["bytes"]):
                raise ValueError(f"unexpected archive member: {name!r}")
            target = dest/name
            target.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as src, target.open("xb") as out:
                shutil.copyfileobj(src, out, length=2**20)
            remaining.remove(name)
    if remaining or issues(dest, lock):
        raise ValueError("missing files or wrong per-file SHA-256")


def install(stage, lock, archive=None, check=False, repair=False):
    validate_names(lock["files"])
    if stage.is_symlink() or any((stage/k).is_symlink() for k in ("sky", "textures")):
        raise ValueError("do not install through a directory link")
    bad = issues(stage, lock)
    rails_file = stage/"shots.json"
    rail_data = tracks()
    if check:
        if rails_file.is_symlink() or not rails_file.is_file() or rails_file.read_bytes() != rail_data:
            bad.append("shots.json")
        if bad:
            raise ValueError(f"{len(bad)} missing or changed files: {bad[:4]}")
    else:
        edited = [k for k in bad if os.path.lexists(stage/k)]
        if edited and not repair:
            raise ValueError(f"changed files {edited[:4]}. Save your work before using --repair")
        stage.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=stage) as name:
            work = Path(name)
            if bad:
                if archive is None:
                    archive = work/"stage.tar.xz"
                    fetch(lock["url"], archive, lock["bytes"])
                extract(archive, work, lock)
                for path in bad:
                    target = stage/path
                    target.parent.mkdir(exist_ok=True)
                    (work/path).replace(target)
            if rails_file.is_symlink():
                raise ValueError("unexpected link to camera track")
            (work/"shots.json").write_bytes(rail_data)
            (work/"shots.json").replace(rails_file)
    print(f"Verified {lock['version']}, {len(lock['files'])} files, {len(shots.RAILS)} camera rails")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, help="existing copy of the release archive")
    p.add_argument("--stage", type=Path, default=ROOT/"stage")
    p.add_argument("--lock", type=Path, default=ROOT/"stage.lock.json")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="offline, read-only verification")
    group.add_argument("--repair", action="store_true", help="replace only files listed in the lock")
    a = p.parse_args()
    install(a.stage, json.loads(a.lock.read_text(encoding="utf-8")), a.archive, a.check, a.repair)
