import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import shoot


def options(**kw):
    return SimpleNamespace(
        **{
            "engine": None,
            "shot": None,
            "full": False,
            "frame": None,
            "stage": Path("test data"),
            "godot": "godot",
            "angle": None,
            "chrome": None,
            "ue": None,
            "shared_host": False,
        }
        | kw
    )


class ShotPlanTests(unittest.TestCase):
    def setUp(self):
        self.tracks = {
            "version": 1,
            "width": 1280,
            "height": 720,
            "fps": 30,
            "shots": [
                {"id": "bay", "frames": [0] * 300},
                {"id": "sail", "frames": [0] * 180},
            ],
        }

    def test_default(self):
        (only,) = list(shoot.plan(self.tracks, options()))
        self.assertEqual(
            only, {"engine": "three", "shot": "bay", "first": 150, "end": 151}
        )

    def test_match_all(self):
        plan = list(
            shoot.plan(self.tracks, options(engine=["all"], shot=["all"], full=True))
        )
        self.assertEqual(len(plan), 8)
        self.assertEqual(sum(x["end"] - x["first"] for x in plan), 1920)
        self.assertEqual({x["engine"] for x in plan}, set(shoot.ENGINES))
        for job in plan:
            cmd = shoot.command(job, Path("output space"), options())
            self.assertIn("output space", cmd)
            self.assertIn("test data", cmd)
            self.assertIn(str(job["end"]), cmd)

    def test_full_hd_preserves_tracks(self):
        args = options(height=1080, engine=["all"], preset="scene")
        for job in shoot.plan(self.tracks, args):
            cmd = shoot.command(job, Path("out"), args)
            self.assertEqual(job["first"], 150)
            if job["engine"] == "godot":
                self.assertLess(cmd.index("res://capture_fhd.gd"), cmd.index("--"))
            else:
                self.assertIn("1080", cmd)
            self.assertEqual("-Preset" in cmd, job["engine"] == "unreal")

    def test_outside(self):
        for kw in (
            {"frame": -1},
            {"frame": 180, "shot": ["all"]},
            {"engine": ["unknown"]},
            {"shot": ["all", "bay"]},
        ):
            with self.assertRaises(ValueError):
                list(shoot.plan(self.tracks, options(**kw)))

    def test_path(self):
        self.tracks["shots"][0]["id"] = "../bay"
        with self.assertRaises(ValueError):
            list(shoot.plan(self.tracks, options(shot=["all"])))

    def test_no_write_on_dry_run(self):
        with TemporaryDirectory() as d:
            stage = Path(d)
            (stage / "shots.json").write_text(json.dumps(self.tracks))
            output = stage / "output"
            self.assertEqual(
                shoot.main(["--stage", d, "--dry-run", "--output", str(output)]), 0
            )
            self.assertFalse(output.exists())

    def test_guard_existing(self):
        with TemporaryDirectory() as d:
            stage = Path(d)
            (stage / "shots.json").write_text(json.dumps(self.tracks))
            image = stage / "output" / "three" / "bay" / "00150.png"
            image.parent.mkdir(parents=True)
            image.write_bytes(b"keep me")
            self.assertEqual(
                shoot.main(["--stage", d, "--output", str(stage / "output")]), 1
            )
            self.assertEqual(image.read_bytes(), b"keep me")


if __name__ == "__main__":
    unittest.main()
