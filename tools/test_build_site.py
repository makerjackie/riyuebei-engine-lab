# SPDX-License-Identifier: MIT
"""Small synthetic fixtures. Run python3 -B -m unittest tools.test_build_site."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

if __package__:
    from . import build_site as site
else:
    import build_site as site


class PublicSite(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.review = self.root / "本地审核"
        self.output = self.root / "artifacts/site"
        for name in site.MEDIA:
            path = self.review / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"RIFF....WEBP" if name.endswith(".webp") else b"....ftypisom")
        for name in ("film.mp4", "index.html", "data.json", "press.json", "zh.vtt", "cover.webp", ".env"):
            (self.review / name).write_bytes(b"not public")

    def test_command_builds_only_public_viewer(self):
        run = subprocess.run(
            [sys.executable, "-B", site.__file__, self.review, self.output],
            check=True, capture_output=True, cwd=self.root,
        )
        report = json.loads(run.stdout)
        files = {p.relative_to(self.output).as_posix(): p.stat().st_size
                 for p in self.output.rglob("*") if p.is_file()}
        self.assertEqual(len(files), 31)
        self.assertEqual(report, {"files": files, "totalBytes": sum(files.values())})
        self.assertEqual(set(files), site.FILES)
        for name in site.UI:
            self.assertEqual((self.output / name).read_bytes(), (site.VIEWER / name).read_bytes())
        data = json.loads((self.output / "data.json").read_bytes())
        self.assertEqual(data["ocean"], "ocean.mp4")
        self.assertFalse(data.keys() & {"film", "captions", "title", "copy", "covers", "alternatives"})
        refs = {row[edition][kind] for row in data["shots"] for edition in site.EDITIONS
                for kind in ("image", "video")}
        self.assertEqual(refs | {data["ocean"]}, set(site.MEDIA))
        self.assertEqual((self.review / "data.json").read_bytes(), b"not public")

    def test_existing_empty_identical_changed_and_unrelated(self):
        self.output.mkdir(parents=True)
        sizes = site.build(self.review, self.output)
        self.assertEqual(site.build(self.review, self.output), sizes)
        item = self.output / "index.html"
        item.write_bytes(b"other project")
        with self.assertRaisesRegex(ValueError, "differs"):
            site.build(self.review, self.output)
        note = self.output / ".keep"
        note.write_bytes(b"keep")
        with self.assertRaisesRegex(ValueError, "unrelated"):
            site.build(self.review, self.output)
        self.assertEqual(note.read_bytes(), b"keep")
        self.assertEqual(item.read_bytes(), b"other project")

    def test_missing_empty_oversize_and_renamed_film(self):
        path = self.review / "ocean.mp4"
        path.unlink()
        with self.assertRaises(ValueError):
            site.build(self.review, self.output)
        for data in (b"", b"not a clip", b"....ftypisomhdlr" + bytes(8) + b"soun"):
            path.write_bytes(data)
            with self.assertRaises(ValueError):
                site.build(self.review, self.output)
        with path.open("wb") as f:
            f.truncate(24 * 1024**2)
        with self.assertRaisesRegex(ValueError, "24 MiB"):
            site.build(self.review, self.output)
        self.assertFalse(self.output.exists())

    def test_reject_links_and_overlapping_directories(self):
        with self.assertRaises(ValueError):
            site.build(self.review, self.review / "public")
        link = self.root / "redirect"
        link.symlink_to(self.review, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "Symlink"):
            site.build(self.review, link / "nested")
        path = self.review / "media/base/bay.webp"
        path.unlink()
        path.symlink_to(self.review / "media/native/bay.webp")
        with self.assertRaisesRegex(ValueError, "Symlink"):
            site.build(self.review, self.output)
        self.assertFalse(self.output.exists())

    def test_private_metadata_and_unsafe_manifest(self):
        path = self.review / "media/native/dusk.mp4"
        original = path.read_bytes()
        for metadata in (b"api_key=example", b"http://" + b".".join([b"10"] * 4), b"film.mp4"):
            path.write_bytes(original + metadata)
            with self.assertRaisesRegex(ValueError, "private content"):
                site.build(self.review, self.output)
        path.write_bytes(original)
        viewer = self.root / "viewer"
        viewer.mkdir()
        for name in site.UI:
            shutil.copyfile(site.VIEWER / name, viewer / name)
        data = json.loads((site.VIEWER / "data.json").read_bytes())
        with patch.object(site, "VIEWER", viewer):
            data["draft"] = "not for release"
            manifest = viewer / "data.json"
            manifest.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "manifest"):
                site.build(self.review, self.output)
            del data["draft"]
            data["tables"][0]["copy"] = "private draft"
            manifest.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "Private field"):
                site.build(self.review, self.output)
            del data["tables"][0]["copy"]
            data["shots"][0]["base"]["image"] = "../cover.webp"
            manifest.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "reference"):
                site.build(self.review, self.output)
        self.assertFalse(self.output.exists())

    def test_unexpected_output_is_never_installed(self):
        real_run = subprocess.run

        def write_extra(command, **options):
            real_run(command, **options)
            (command[-1] / "private.txt").write_text("not public")

        with patch.object(site.subprocess, "run", write_extra):
            with self.assertRaisesRegex(ValueError, "Unexpected"):
                site.build(self.review, self.output)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
