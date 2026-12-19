"""Tests for the checker: python -m unittest discover tests (from the repository's folder)."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import audiflo_open_mark as om  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.join(HERE, "..", "samples", "audiflo_sample.mp3")
FFMPEG = shutil.which("ffmpeg") is not None


class KeyTest(unittest.TestCase):
    """The key is the one AudiFlo's app marks with: a checker making other patterns would find nothing."""

    def test_same_key_as_the_app(self):
        guide, patterns, signs = om.key()
        self.assertEqual(guide.shape, (om.BLOCK,))
        self.assertEqual(patterns.shape, (om.LENGTH, om.BLOCK))
        self.assertAlmostEqual(guide[1], 7.74560599618504e-05, places=15)
        self.assertAlmostEqual(guide[2], -0.00029470132967182697, places=15)
        self.assertAlmostEqual(patterns[5][100], 0.05502580477384404, places=14)
        self.assertEqual("".join("+" if s > 0 else "-" for s in signs), "+--++-+-+-+++-++++-++--+++-+----")

    def test_patterns_are_unit_length_and_unlike_each_other(self):
        guide, patterns, _ = om.key()
        self.assertAlmostEqual(float(guide @ guide), 1.0, places=9)
        for p in patterns:
            self.assertAlmostEqual(float(p @ p), 1.0, places=9)
            self.assertLess(abs(float(p @ guide)), 0.1)


class UnmarkedTest(unittest.TestCase):
    def test_silence_noise_and_tones_are_not_found(self):
        rng = np.random.default_rng(1)
        t = np.arange(om.RATE * 60) / om.RATE
        for name, x in [
            ("silence", np.zeros(om.RATE * 60)),
            ("white noise", rng.normal(0, 0.1, om.RATE * 60)),
            ("a tone in the band", 0.3 * np.sin(2 * np.pi * 5500 * t)),
            ("tones and noise", 0.2 * np.sin(2 * np.pi * 220 * t) + rng.normal(0, 0.02, len(t))),
        ]:
            self.assertLess(om.score(x), 4.5, name)

    def test_too_short_to_tell(self):
        self.assertEqual(om.score(np.zeros(100)), 0.0)


@unittest.skipUnless(FFMPEG and os.path.exists(SAMPLE), "needs ffmpeg and samples/audiflo_sample.mp3")
class SampleTest(unittest.TestCase):
    """A minute exported by AudiFlo's desktop app."""

    def test_found_in_the_sample(self):
        self.assertGreaterEqual(om.score(om.decode(SAMPLE)), om.FOUND)

    def test_found_after_re_encoding_and_in_a_30_second_piece(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "again.m4a")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", SAMPLE, "-ss", "10", "-t", "30", "-c:a", "aac",
                            "-b:a", "64k", out], check=True)
            self.assertGreaterEqual(om.score(om.decode(out)), om.FOUND)

    def test_the_command_says_found(self):
        r = subprocess.run([sys.executable, os.path.join(HERE, "..", "audiflo_open_mark.py"), SAMPLE],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("open mark found", r.stdout)


if __name__ == "__main__":
    unittest.main()
