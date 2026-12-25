"""Run in the edit environment. No renders or audio files required."""

import json
from pathlib import Path
import unittest
import numpy as np
from atlas import ORDER, TRACKS
from film import EDL, H, W, composite, plan, region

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
            for f in range(n):
                matrix = region(cut, f / (n - 1))
                self.assertEqual(matrix[0, 0], matrix[1, 1])
                self.assertTrue((matrix[:, 2] >= 0).all())
                x, y = matrix @ [639, 359, 1]
                self.assertLessEqual(x, W - 1)
                self.assertLessEqual(y, H - 1)

    def test_assignment(self):
        pictures = [np.full((H, W, 3), i * 50 + 50, np.uint8) for i in range(4)]
        plate = np.zeros_like(pictures[0]), np.zeros((H, W), np.uint8)
        for cut, _, sources in plan(self.tracks):
            picture = composite([pictures[i] for _, i in sources], cut, 0.63, plate)
            if cut["layout"] == "quad":
                pos = [(180, 320), (180, 960), (540, 320), (540, 960)]
            elif cut["layout"] == "web":
                pos = [(231, 222)]
            elif cut["layout"] == "facts":
                pos = [(200 + j * 108, 130) for j in range(4)]
            else:
                pos = [(100, 10), (100, 1270)]
            self.assertEqual([int(picture[y, x, 0]) for y, x in pos], [i * 50 + 50 for _, i in sources])

    def test_numbers(self):
        tables = load(HERE / "tables.json")
        first, _, _, players, _, tools = self.data["tables"]
        for a, b in zip(tables[0]["rows"], first["rows"][1:], strict=True):
            self.assertEqual(a[1], b[2])
            self.assertTrue(b[3].endswith(a[2]))
        for a, b in zip(tables[1]["rows"], players["rows"][1:], strict=True):
            self.assertEqual(a[1:], [b[2], b[1]])
            self.assertAlmostEqual(float(b[1].split()[0]) * 0.08, float(b[3].split()[0]), delta=0.051)
        for a, b in zip(tables[2]["rows"], tools["rows"][1:5], strict=True):
            self.assertEqual(a[1], b[1])
        web = self.data["delivery"][0]["rows"][1:]
        self.assertEqual(tables[3]["rows"][0][1:], tables[1]["rows"][0][1:])
        self.assertEqual(tables[3]["rows"][1][1:], [row[1] for row in web])
        self.assertEqual(tables[3]["rows"][2][1:], [row[2] for row in web])
        starts = [t for t, _, _ in load(HERE / "voice.json")]
        self.assertEqual(sorted(set(starts)), starts)
        self.assertLess(starts[-1], EDL["end"] / EDL["fps"])


if __name__ == "__main__":
    unittest.main()
