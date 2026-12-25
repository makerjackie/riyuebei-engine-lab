# SPDX-License-Identifier: MIT
"""Offline edit checks with synthetic panels and samples. No codecs or recordings needed."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import story
import voice
from PIL import ImageFont
from timeline import FPS, TRACKS, bounds, caption_at, load, source_position, subtitles


class Edit(unittest.TestCase):
    def setUp(self):
        self.plan = load()
        story.cv2.setNumThreads(1)

    def test_shared_camera_clock(self):
        public = Path(__file__).resolve().parents[2] / "web/v2/data.json"
        shots = json.loads(public.read_text(encoding="utf-8"))["shots"]
        self.assertEqual({s["id"]: s["frames"] for s in shots}, TRACKS)
        self.assertEqual(len(self.plan["scene"]), 16)
        self.assertEqual(len(self.plan["zooms"]), 14)
        self.assertEqual(self.plan["starts"], [0, 24.9, 51.3, 80.6])
        frames = []
        for i in range(16):
            start, stop = bounds(self.plan, i)
            frames.extend(range(start, stop))
            self.assertEqual(source_position(i, 0), 0)
            self.assertEqual(source_position(i, 1), 0.48 if i == 3 else 1)
        self.assertEqual(frames, list(range(3537)))
        self.assertEqual(len(frames) / FPS, 117.9)

    def test_both_subtitle_clocks(self):
        srt = subtitles(self.plan, vtt=False)
        vtt = subtitles(self.plan, vtt=True)
        self.assertEqual(srt.count("-->"), 53)
        self.assertTrue(srt.startswith("1\n00:00:00,000 --> 00:00:02,670"))
        self.assertTrue(vtt.startswith("WEBVTT\n\n00:00:00.000 --> 00:00:02.670"))
        self.assertEqual(vtt.count("-->"), 53)
        self.assertEqual(caption_at(self.plan, 80), self.plan["captions"][0][1])
        self.assertEqual(caption_at(self.plan, 81), self.plan["captions"][1][1])
        self.assertEqual(caption_at(self.plan, 3536), "")

    def test_bad_zoom_rejected_before_encoding(self):
        with TemporaryDirectory() as tmp:
            bad = Path(tmp) / "invalid.json"
            self.plan["zooms"][1][0] = 0
            bad.write_text(json.dumps(self.plan), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "focus"):
                load(bad)

    def test_grid_focus_and_layouts(self):
        atlas = np.zeros((1440, 2560, 3), np.uint8)
        for k in range(4):
            story.pane(atlas, k)[:] = (15, 30, 60 + k)
        editor = story.Editor(self.plan, Path(), Path())
        editor.font = lambda n, _weight=710: ImageFont.load_default(size=n)
        with patch.object(story, "Reel") as reel:
            reel.return_value.__enter__.return_value.get.return_value = atlas
            (grid,) = editor.shot(0, [0])
            for k in range(4):
                self.assertEqual(
                    grid.getpixel((300 + 640 * (k % 2), 150 + 326 * (k // 2))), (60 + k, 30, 15)
                )
            for a, b, k in self.plan["zooms"]:
                t = (a + b) / 2
                detail = editor.quad(atlas, self.plan["scene"][0], t, 0.5, "")
                self.assertEqual(detail.getpixel((640, 360)), (60 + k, 30, 15))
            for i in range(10, 16):
                a, b = bounds(self.plan, i)
                (image,) = editor.shot(i, [(a + b) // 2])
                self.assertEqual((image.size, image.mode), ((1280, 720), "RGB"))

    def test_audio_mapping_without_encoding(self):
        # Exercise the actual FFmpeg argument builder with a one-frame stand-in.
        editor = story.Editor({"scene": [[0, "bay", "sample"]], "end": 1 / FPS}, Path(), Path())
        video = {"nb_frames": "1", "width": 1280, "height": 720, "avg_frame_rate": "30/1"}
        audio = {"codec_name": "aac", "duration": str(1 / FPS)}
        with (
            patch.object(editor, "shot", return_value=[np.zeros(1)]),
            patch.object(story.sp, "Popen") as run,
            patch.object(story, "probe", side_effect=lambda _, kind: audio if kind == "a:0" else video),
            patch("builtins.print"),
        ):
            run.return_value.__enter__.return_value.returncode = 0
            for clip, copy in ((None, False), (Path(__file__), False), (Path(__file__), True)):
                editor.movie(Path("unused.mp4"), clip, copy)
                command = run.call_args.args[0]
                self.assertIn("0:v:0", command)
                self.assertEqual("1:a:0" in command, bool(clip))
                if clip:
                    self.assertEqual(command[command.index("-c:a") + 1], "copy" if copy else "aac")

    def test_recording_slots_and_quiet_input(self):
        sequence = {"starts": [0, 0.03], "end": 0.06}
        voice_sample = np.full(960, 0.1, dtype=np.float32)
        with patch.object(voice, "read", return_value=voice_sample):
            track = voice.combine(sequence, [Path("a"), Path("b")])
            self.assertEqual(len(track), 2880)
            self.assertEqual(np.count_nonzero(track[960:1440]), 0)
            np.testing.assert_array_equal(track[:960], track[1440:2400])
            with self.assertRaisesRegex(ValueError, "runs past"):
                voice.combine({"starts": [0], "end": 0.01}, [Path("long")])
        with self.assertRaisesRegex(ValueError, "voiced"):
            voice.enhance(np.zeros_like(voice_sample))


if __name__ == "__main__":
    unittest.main()
