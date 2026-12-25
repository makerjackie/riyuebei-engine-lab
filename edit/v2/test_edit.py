"""Run in the edit environment. No renders or audio files required."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock
import unittest
import numpy as np
from atlas import MAX_WEB_BYTES, ORDER, TRACKS, check_web_size
from check_media import reference
from film import EDL, H, W, Plate, composite, plan, region, roll_height

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def load(filename):
    return json.loads(filename.read_text("utf8"))


class Edit(unittest.TestCase):
    def setUp(self):
        self.data = load(ROOT / "web/v2/data.json")
        self.takes = self.data["shots"]
        self.tracks = dict(
            fps=30, width=W, height=H, shots=[dict(id=s["id"], frames=range(s["frames"])) for s in self.takes]
        )

    def test_timeline(self):
        self.assertEqual(tuple(s["id"] for s in self.takes), TRACKS)
        self.assertEqual(sum(s["frames"] for s in self.takes) * len(ORDER), 5880)
        self.assertEqual(ORDER, ("three", "unity", "unreal", "godot"))
        cuts = list(plan(self.tracks))
        self.assertEqual(sum(n for _, n, _ in cuts), 2786)
        self.assertEqual(cuts[0][0]["layout"], "quad")
        self.assertEqual(cuts[0][2], [("native", i) for i in range(4)])
        self.assertEqual(cuts[3][2], [("previous", 2), ("native", 2)])
        self.assertEqual(cuts[7][0]["start"], cuts[8][0]["start"])
        self.assertEqual(cuts[7][1], cuts[8][1])
        self.assertEqual([c["table"] for c, _, _ in cuts if c["layout"] == "facts"], [0, 1, 2])
        for cut, n, sources in cuts:
            if cut["layout"] == "web":
                self.assertEqual(sources, [("native", 0)])
                continue
            if cut["layout"] != "wipe":
                self.assertEqual([i for _, i in sources], list(range(4)))
            for height in (H, 1080):
                src_h = roll_height(sources[0][0], height)
                src_w = src_h * 16 // 9
                for f in range(n):
                    matrix = region(cut, f / (n - 1), src_h, height)
                    self.assertEqual(matrix[0, 0], matrix[1, 1])
                    self.assertTrue((matrix[:, 2] >= -0.5).all())
                    x, y = matrix @ [height * 8 // 9 - 1, height // 2 - 1, 1]
                    self.assertLessEqual(x, src_w - 0.5)
                    self.assertLessEqual(y, src_h - 0.5)

    def test_skyline(self):
        # The historical shot is 720p, but the same point on both rolls
        # must hit exactly the same output pixel centre.
        cuts = list(plan(self.tracks))
        before, after = cuts[1][0], cuts[2][0]
        self.assertEqual(roll_height("base", 1080), H)
        self.assertEqual(roll_height("previous", 1080), 1080)
        for point in ([0, 0, 1], [479, 269, 1], [959, 539, 1]):
            a = region(before, 0, H, 1080) @ point
            b = region(after, 0, 1080, 1080) @ point
            np.testing.assert_allclose((a + 0.5) / H, (b + 0.5) / 1080)

    def test_assignment(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            for height in (H, 1080):
                scale = height / H
                w = height * 16 // 9
                plate = Plate(np.zeros((height, w, 3), np.uint8), np.zeros((height, w), np.uint8))
                for cut, _, sources in plan(self.tracks):
                    sh = roll_height(sources[0][0], height)
                    pics = [np.full((sh, sh * 16 // 9, 3), i * 50 + 50, np.uint8) for _, i in sources]
                    picture = composite(pics, cut, 0.63, plate, pool)
                    self.assertEqual(picture.shape, (height, w, 3))
                    self.assertTrue(picture.flags.c_contiguous)
                    if cut["layout"] == "quad":
                        pos = [(180, 320), (180, 960), (540, 320), (540, 960)]
                    elif cut["layout"] == "web":
                        pos = [(231, 222)]
                    elif cut["layout"] == "facts":
                        pos = [(200 + j * 108, 130) for j in range(4)]
                    else:
                        pos = [(100, 10), (100, 1270)]
                    got = [int(picture[round(y * scale), round(x * scale), 0]) for y, x in pos]
                    self.assertEqual(got, [i * 50 + 50 for _, i in sources])

    def test_web(self):
        blank = np.zeros((1080, 1920, 3), np.uint8)
        self.assertEqual(reference(blank, 1080).shape, (H, W, 3))
        with self.assertRaises(ValueError):
            reference(blank[:H, :W], 1080)
        path = Mock()
        path.stat.return_value.st_size = MAX_WEB_BYTES - 1
        self.assertEqual(check_web_size(path), MAX_WEB_BYTES - 1)
        path.stat.return_value.st_size = MAX_WEB_BYTES
        with self.assertRaises(ValueError):
            check_web_size(path)

    def test_numbers(self):
        tables = load(HERE / "tables.json")
        by_id = {t.get("id"): t for t in self.data["tables"]}
        first, players, tools = by_id["setup"], by_id["downloads"], by_id["tools"]
        for a, b in zip(tables[0]["rows"], first["rows"][1:], strict=True):
            self.assertEqual(a[1], b[2])
            self.assertTrue(b[3].endswith(a[2]))
        for a, b in zip(tables[1]["rows"], players["rows"][1:], strict=True):
            self.assertEqual(a[1:], [b[2], b[1]])
            self.assertAlmostEqual(float(b[1].split()[0]) * 0.08, float(b[3].split()[0]), delta=0.051)
        for a, b in zip(tables[2]["rows"], tools["rows"][1:5], strict=True):
            self.assertEqual(a[1], b[1])
        web = next(t["rows"][1:] for t in self.data["delivery"] if t.get("id") == "first-load")
        self.assertEqual(tables[3]["rows"][0][1:], tables[1]["rows"][0][1:])
        self.assertEqual(tables[3]["rows"][1][1:], [row[1] for row in web])
        self.assertEqual(tables[3]["rows"][2][1:], [row[2] for row in web])
        starts = [t for t, _, _ in load(HERE / "voice.json")]
        self.assertEqual(sorted(set(starts)), starts)
        self.assertLess(starts[-1], EDL["end"] / EDL["fps"])


if __name__ == "__main__":
    unittest.main()
