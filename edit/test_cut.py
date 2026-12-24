# SPDX-License-Identifier: MIT
"""Validate the edit against actual shot lengths without requiring an editor or any footage."""

import copy
import json
import unittest

import film
import numpy as np


class Plates:
    def frame(self, cut, frame, i, length, total, split):
        self.split = split
        return frame


class CutTests(unittest.TestCase):
    def setUp(self):
        self.edl = json.loads((film.ROOT / "edit/cut.json").read_text(encoding="utf8"))
        self.tracks = json.loads(
            (film.ROOT / "stage/shots.json").read_text(encoding="utf8")
        )
        self.cuts = list(film.validate(self.edl, self.tracks))

    def test_complete(self):
        self.assertEqual(sum(n for cut, n in self.cuts), 2570)
        self.assertEqual(len(self.cuts), 20)
        self.assertEqual(
            {cut["shot"] for cut, _ in self.cuts},
            {x["id"] for x in self.tracks["shots"]},
        )
        self.assertEqual(
            self.cuts[0][0]["engines"], ["unity", "three", "unreal", "godot"]
        )
        self.assertEqual(sum(cut["mode"] == "divide" for cut, _ in self.cuts), 2)

    def test_reject_bad_cuts(self):
        for field, value in (
            ("first", -1),
            ("first", 260),
            ("at", 1),
            ("engines", ["three"] * 4),
        ):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                doc = copy.deepcopy(self.edl)
                doc["cuts"][0][field] = value
                list(film.validate(doc, self.tracks))

    def test_divider_keeps_pixels_in_place(self):
        p = Plates()
        a = np.full((720, 1280, 3), 19, np.uint8)
        a[:, :, 1] = np.arange(1280, dtype=np.uint8)
        b = 255 - a
        for cut, n in self.cuts:
            if cut["mode"] != "divide":
                continue
            for i in (0, n // 4, n // 2, 3 * n // 4, n - 1):
                out = film.composite(p, cut, [a, b], i, n, self.edl["end"])
                self.assertTrue(0 < p.split < 1280)
                np.testing.assert_array_equal(out[:, : p.split], a[:, : p.split])
                np.testing.assert_array_equal(out[:, p.split :], b[:, p.split :])

    def test_all_quadrants_filled(self):
        p = Plates()
        images = [np.full((720, 1280, 3), i * 50, np.uint8) for i in range(1, 5)]
        for cut, n in self.cuts:
            if cut["mode"] not in {"guess", "four"}:
                continue
            out = film.composite(p, cut, images, 0, n, self.edl["end"])
            for i, (x, y) in enumerate([(0, 0), (1279, 0), (0, 719), (1279, 719)]):
                self.assertEqual(out[y, x, 0], (i + 1) * 50)
            self.assertTrue(np.all(out[359:361] == (22, 19, 17)))


if __name__ == "__main__":
    unittest.main()
