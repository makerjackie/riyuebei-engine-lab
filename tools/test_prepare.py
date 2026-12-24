"""Exercise local installation and failure cases without a network connection."""
import hashlib
from io import BytesIO
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest

import prepare


def meta(data):
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


class Fixture(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.path = self.root/"sample.tar.xz"
        self.dest = self.root/"scene"
        self.files = {"scene.bin": bytes(range(55)), "scene.json": b"{}",
                      "ATTRIBUTION.md": b"# test", "textures/test.png": b"demo"}
        self.lock = {"version":"mock", "files": {p: meta(d) for p,d in self.files.items()}}
        self.bundle()

    def bundle(self, extra=()):
        with tarfile.open(self.path, "w:xz", preset=0) as f:
            for name, data in list(self.files.items())+list(extra):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                f.addfile(info, BytesIO(data))
        self.lock.update(meta(self.path.read_bytes()))

    def test_repeat_repair_and_preserve(self):
        prepare.install(self.dest, self.lock, self.path)
        prepare.install(self.dest, self.lock, check=True)
        prepare.install(self.dest, self.lock)  # no re-download
        source = self.dest/"scene.bin"
        source.write_bytes(b"changed")
        other = self.dest/"my.txt"
        other.write_bytes(b"keep")
        with self.assertRaises(ValueError):
            prepare.install(self.dest, self.lock, self.path)
        self.assertEqual(source.read_bytes(), b"changed")
        prepare.install(self.dest, self.lock, self.path, repair=True)
        self.assertEqual(source.read_bytes(), self.files["scene.bin"])
        self.assertEqual(other.read_bytes(), b"keep")

    def test_archive_hash(self):
        self.path.write_bytes(b"short")
        with self.assertRaisesRegex(ValueError, "archive size"):
            prepare.install(self.dest, self.lock, self.path)
        self.assertFalse((self.dest/"scene.bin").exists())

    def test_unexpected_member(self):
        for name in ("scene.json", "../outside.txt", "/bad", "textures/other.png"):
            self.bundle([(name, b"other")])
            with self.assertRaisesRegex(ValueError, "unexpected archive member"):
                prepare.install(self.dest, self.lock, self.path)
            self.assertFalse((self.root/"outside.txt").exists())
            self.assertFalse((self.dest/"scene.bin").exists())

    def test_lock_paths(self):
        for name in ("sky/../a", "C:/a", "textures/x.jpg:Zone", "textures/Test.png"):
            with self.assertRaisesRegex(ValueError, "unexpected path"):
                prepare.validate_names(list(self.files)+[name])

    def test_camera_content(self):
        import json
        track = json.loads(prepare.tracks())
        self.assertEqual(sum(len(t["frames"]) for t in track["shots"]), 2100)
        self.assertEqual(track["fps"], 30)
        self.assertEqual(len(track["shots"]), 9)


if __name__ == "__main__":
    unittest.main()
