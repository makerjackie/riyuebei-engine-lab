# SPDX-License-Identifier: MIT
"""Tiny deterministic PNGs, no renderer. Run from tools/ with python -m unittest test_check_frames."""
import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

if __package__:
    from . import check_frames as q
else:
    import check_frames as q

cv, np = q.cv, q.np


def job(first, end, engine="godot", shot="bay"):
    return dict(engine=engine, shot=shot, first=first, end=end)


def scene():
    # Asymmetric landmarks distributed across all the alignment windows.
    image = np.full((180, 320, 3), (62, 86, 104), np.uint8)
    rng = np.random.default_rng(45)
    for _ in range(60):
        x, y = int(rng.integers(8, 300)), int(rng.integers(11, 165))
        color = tuple(int(i) for i in rng.integers(15, 190, 3))
        cv.rectangle(image, (x, y), (x + int(rng.integers(6, 25)), y + 11), color, -1)
    return image


class FrameAudit(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "影像"
        self.root.mkdir()
        self.assertEqual(q.SIZE, (1280, 720))
        size = patch.object(q, "SIZE", (320, 180))
        size.start()
        self.addCleanup(size.stop)
        self.image = scene()

    def put(self, index, image, engine="godot", compression=1):
        folder = self.root / engine / "bay"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{index:05d}.png"
        if isinstance(image, bytes):
            path.write_bytes(image)
        else:
            ok, data = cv.imencode(".png", image, [cv.IMWRITE_PNG_COMPRESSION, compression])
            self.assertTrue(ok)
            path.write_bytes(data.tobytes())
        return path

    def test_chunk_boundary_duplicate_and_temporal_reset(self):
        self.put(7, self.image, compression=8)
        self.put(8, self.image)
        self.put(9, self.image)
        self.put(11, self.image)  # no comparison through missing frame 10
        self.put(14, self.image)  # no comparison over unrequested range
        result = q.audit(self.root, [job(8, 12), job(7, 8), job(8, 10), job(14, 15)])
        self.assertEqual((result["requested"], result["decoded"]), (6, 5))
        self.assertEqual(result["errors"], 3)
        self.assertEqual([(x["kind"], x["first"], x["end"]) for x in result["issues"]],
                         [("duplicate", 8, 10), ("missing", 10, 11)])

    def test_invalid_png_and_template_colors(self):
        good = self.put(1, self.image)
        self.put(2, b"")
        self.put(3, good.read_bytes()[:-8])
        self.put(4, self.image[:91])
        self.put(5, self.image.astype(np.uint16) * 257)
        self.put(6, np.full_like(self.image, 3))
        self.put(7, np.full_like(self.image, 252))
        pink = self.image.copy()
        pink[:24, :24] = (255, 0, 255)
        self.put(8, pink)
        self.put(9, np.full_like(self.image, (34, 80, 254)))  # sunset
        result = q.audit(self.root, [job(0, 10)])
        self.assertEqual(result["counts"], dict(missing=1, corrupt=2, size=1, bit_depth=1,
                                                black=1, white=1, magenta=1))
        self.assertEqual(result["errors"], 8)

    def test_rgba_and_thumbnail_collision(self):
        rgba = cv.cvtColor(self.image, cv.COLOR_BGR2BGRA)
        self.put(0, rgba)
        rgba[:, :, 3] = 0  # Same display RGB, even with a different matte.
        self.put(1, rgba)
        rgba[0, 0, 0] += 1  # Subpixel change lost at quarter resolution.
        self.put(2, rgba)
        self.assertEqual(q.audit(self.root, [job(0, 3)])["counts"], {"duplicate": 1})

    def test_freeze_and_relative_jump(self):
        for i in range(5):
            image = self.image.copy()
            image[:4, :4] += i
            self.put(i, image)
        image[:60] += 40  # ~13 DN mean: below absolute cut, above rolling baseline
        self.put(5, image)
        report = q.audit(self.root, [job(0, 6)])
        self.assertEqual(report["status"], "review")
        self.assertEqual(report["counts"], {"near_freeze": 4, "jump": 1})
        self.assertEqual(report["issues"][0]["first"], 1)
        self.assertEqual(report["issues"][1]["first"], 5)

    def test_exposure_alignment_and_unknown(self):
        dark = cv.convertScaleAbs(self.image, alpha=.48, beta=14)
        shifted = cv.warpAffine(dark, np.float32([[1, 0, 10], [0, 1, -6]]), q.SIZE)
        for i in (1, 2, 3):
            self.put(i, self.image)
            self.put(i, dark if i == 1 else shifted, "unity")
        report = q.audit(self.root, [job(0, 4), job(1, 5, "unity")], align=True)
        rows = report["alignment"]
        self.assertEqual([r["frame"] for r in rows], [1, 2, 3])
        self.assertEqual([r["status"] for r in rows], ["ok", "review", "review"])
        self.assertAlmostEqual(rows[1]["dx_px"], 10, delta=1.5)
        self.assertAlmostEqual(rows[1]["dy_px"], -6, delta=1.5)
        flat = q.edge_map(np.full_like(dark, 52))
        self.assertEqual(q.alignment(flat, flat)["status"], "unknown")

    def test_alignment_sparse_overlap(self):
        jobs = [job(0, 2), job(3, 9), job(12, 15), job(1, 5, "three"), job(7, 9, "three"),
                job(12, 14, "three"), job(15, 18, "three")]
        result = q.audit(self.root, jobs, align=True)
        self.assertEqual([r["frame"] for r in result["alignment"]], [1, 3, 4, 7, 8, 12, 13])
        self.assertEqual(result["alignment_counts"], {"unknown": 7})

    def test_cli_flat_strict_and_source_preservation(self):
        self.assertEqual(cv.getNumThreads(), 1)
        input_file = self.root / "jobs.json"
        output = self.root / "out" / "report.json"
        input_file.write_text(json.dumps([job(0, 2)]), encoding="utf-8-sig")
        original = self.put(0, self.image, "")
        before = original.read_bytes()
        second = self.put(1, self.image + 1, "")
        args = [str(self.root), "--list", str(input_file), "--report", str(output), "--flat"]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(q.main(args), 0)
            self.assertEqual(json.loads(output.read_bytes())["status"], "ok")
            self.put(1, self.image + 46, "")
            self.assertEqual(q.main(args), 0)
            self.assertEqual(q.main(args + ["--strict"]), 1)
            second.unlink()
            self.assertEqual(q.main(args), 1)
            self.assertEqual(json.loads(output.read_bytes())["counts"], {"missing": 1})
        for forbidden in (input_file, original):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exit_code:
                q.main(args + ["--report", str(forbidden)])
            self.assertEqual(exit_code.exception.code, 2)
        self.assertEqual(original.read_bytes(), before)

    def test_job_constraints(self):
        for jobs in ([], {}, [None], [job(0, 0)], [job(0, True)], [job(-1, 1)],
                     [job(0, 1, shot="../hidden")], [job(0, 2, engine="unsupported")],
                     [job(0, 1), job(1, 2, "three")]):
            with self.subTest(jobs=jobs), self.assertRaises(ValueError):
                q.intervals(jobs, flat=True)


if __name__ == "__main__":
    unittest.main()
