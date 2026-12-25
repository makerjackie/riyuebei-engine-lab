# SPDX-License-Identifier: MIT
"""Build only the public viewer. Run python3 tools/build_site.py path/to/review artifacts/site."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
VIEWER = ROOT / "web/v2"
REVIEW = ROOT / "edit/v2/review.py"
UI = ("index.html", "shell.svg", "viewer.css", "viewer.mjs", "atlas.mjs")
SHOTS = ("coast", "bay", "skyline", "sail", "plaza", "dusk")
EDITIONS = ("base", "native")
MEDIA = ("ocean.mp4",) + tuple(
    f"media/{edition}/{shot}.{ext}"
    for edition in EDITIONS for shot in SHOTS for ext in ("webp", "mp4")
)
FILES = {*MEDIA, *UI, "data.json"}
LIMIT = 24 * 1024**2

# Catch accidental references in text and printable media metadata. Do not log the match.
PRIVATE = re.compile(
    rb"film\.mp4|press\.json|zh\.vtt|file://|/Users/|[A-Z]:\\Users\\"
    rb"|localhost|\.(?:local|lan|internal)\b|\[(?:::1|f[cd][0-9a-f]{2}:|fe80:)"
    rb"|(?<!\d)(?:(?:10|127)\.\d{1,3}|169\.254|192\.168|172\.(?:1[6-9]|2\d|3[01]))(?:\.\d{1,3}){2}\b"
    rb"|-----BEGIN [A-Z ]*PRIVATE KEY|github_pat_|gh[pousr]_[a-z0-9]{20,}|sk-[a-z0-9_-]{20,}"
    rb"|AKIA[A-Z0-9]{16}|bearer\s+\S+|(?:token|secret|password|api[_-]?key)[\"']?\s*[:=]",
    re.I,
)


def checked(path):
    """Check links before resolving, including broken links and intermediate directories."""
    path = path.absolute()
    for part in (*reversed(path.parents), path):
        if part.is_symlink():
            # macOS exposes its system temporary directories through these aliases.
            if (sys.platform == "darwin" and str(part) in ("/var", "/tmp")
                    and part.readlink() == Path("private") / part.name):
                continue
            raise ValueError(f"Symlink not allowed: {part}")
    return path.resolve()


def read_file(path):
    path = checked(path)
    if not path.is_file() or not 0 < path.stat().st_size < LIMIT:
        raise ValueError(f"Required regular file must be nonempty and below 24 MiB: {path}")
    with path.open("rb") as stream:
        content = stream.read(LIMIT)
    if not 0 < len(content) < LIMIT:
        raise ValueError(f"File size changed during build: {path}")
    if path.suffix == ".webp" and not (content.startswith(b"RIFF") and content[8:12] == b"WEBP"):
        raise ValueError(f"Invalid WebP header: {path}")
    if path.suffix == ".mp4" and (content[4:8] != b"ftyp" or b"hdlr" + bytes(8) + b"soun" in content):
        raise ValueError(f"Expected a silent MP4 atlas: {path}")
    if path.suffix in (".mp4", ".webp"):
        strings = (match[0] for match in re.finditer(rb"[ -~]{8,}", content))
    else:
        strings = (content,)
    if any(PRIVATE.search(s) for s in strings):
        raise ValueError(f"Possible private content in {path.name}")
    return content


def public_fields(row):
    private = {"film", "filmFrames", "filmNote", "chapters", "captions", "title", "copy", "covers", "alternatives"}
    if row.keys() & private:
        raise ValueError("Private field in public manifest")
    return row


def check_manifest(data, *, generated):
    public = {"shots", "production", "prompts", "rows", "tables", "capture", "delivery", "notes", "ocean"}
    if generated and (data.keys() - public or data.get("ocean") != "ocean.mp4"):
        raise ValueError("Unexpected public manifest fields or missing ocean clip")
    if sorted(s["id"] for s in data["shots"]) != sorted(SHOTS):
        raise ValueError("Expected all six public shots exactly once")
    for shot in data["shots"]:
        if shot.keys() - {"id", "name", "frames", "first", "posterFrame", "hint", *EDITIONS}:
            raise ValueError("Unexpected shot fields")
        for edition in EDITIONS:
            stem = f"media/{edition}/{shot['id']}"
            expected = {"image": stem + ".webp"}
            if generated:
                expected["video"] = stem + ".mp4"
            if shot[edition] != expected:
                raise ValueError(f"Unexpected media reference for {stem}")


def check_tree(folder):
    remaining = FILES | {"media", "media/base", "media/native"}
    for entry in folder.rglob("*"):
        name = entry.relative_to(folder).as_posix()
        if entry.is_symlink() or name not in remaining or (name in FILES and not entry.is_file()):
            raise ValueError("Unexpected or unrelated files. Choose a new directory.")
        remaining.remove(name)
    if remaining:
        raise ValueError("Incomplete site directory. Choose a new directory.")


def build(review, output):
    review, output = checked(review), checked(output)
    if review == output or review in output.parents or output in review.parents:
        raise ValueError("Keep review and public folders separate")
    existing = output.exists() and any(output.iterdir())
    if existing:
        check_tree(output)

    manifest = checked(VIEWER / "data.json")
    check_manifest(json.loads(manifest.read_text("utf8")), generated=False)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "site"
        for name in (*MEDIA, *UI):
            source = review if name in MEDIA else VIEWER
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(read_file(source / name))
        subprocess.run([sys.executable, "-B", checked(REVIEW), manifest, stage], check=True)
        check_tree(stage)
        data = json.loads(read_file(stage / "data.json"), object_hook=public_fields)
        check_manifest(data, generated=True)
        sizes = {name: (stage / name).stat().st_size for name in sorted(FILES)}
        if existing:
            for name in sizes:
                old = output / name
                if old.stat().st_size != sizes[name] or old.read_bytes() != (stage / name).read_bytes():
                    raise ValueError(f"Existing {name} differs. Choose a new directory.")
        else:
            # A same-filesystem rename cannot overwrite a populated directory.
            stage.rename(output)
    return sizes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        sizes = build(args.review, args.output)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    print(json.dumps({"files": sizes, "totalBytes": sum(sizes.values())}, indent=2))


if __name__ == "__main__":
    main()
