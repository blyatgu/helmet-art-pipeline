from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helmet_art.seam import BAND_MM, blend_pair, seam_weight  # noqa: E402


class SeamWeightTests(unittest.TestCase):
    def test_endpoints_and_monotonicity(self) -> None:
        x = np.linspace(-10.0, 30.0, 4001, dtype=np.float32)
        w = seam_weight(x)
        self.assertEqual(float(w.min()), 0.0)
        self.assertEqual(float(w.max()), 0.5)
        self.assertEqual(float(seam_weight(0.0)), 0.5)
        self.assertEqual(float(seam_weight(-3.0)), 0.5)
        self.assertEqual(float(seam_weight(BAND_MM)), 0.0)
        self.assertEqual(float(seam_weight(BAND_MM + 5.0)), 0.0)
        inside = (x >= 0) & (x <= BAND_MM)
        self.assertTrue(np.all(np.diff(w[inside]) <= 1e-7))

    def test_c1_at_seam_and_band_edges(self) -> None:
        eps = 1e-3
        for edge in (0.0, BAND_MM):
            left_slope = (float(seam_weight(edge)) - float(seam_weight(edge - eps))) / eps
            right_slope = (float(seam_weight(edge + eps)) - float(seam_weight(edge))) / eps
            self.assertAlmostEqual(left_slope, right_slope, places=3)
            self.assertAlmostEqual(left_slope, 0.0, places=2)

    def test_invalid_band(self) -> None:
        with self.assertRaises(ValueError):
            seam_weight(1.0, band_mm=0.0)
        with self.assertRaises(ValueError):
            blend_pair(np.zeros((2, 2, 3), np.uint8), np.zeros((2, 2, 3), np.uint8), 0.0, band_mm=0.0)


class BlendPairTests(unittest.TestCase):
    def setUp(self) -> None:
        self.h, self.w = 32, 64
        rng = np.random.default_rng(1234)
        self.r = rng.integers(0, 256, size=(self.h, self.w, 4), dtype=np.uint8)
        self.l = rng.integers(0, 256, size=(self.h, self.w, 4), dtype=np.uint8)
        self.r[..., 3] = 255
        self.l[..., 3] = 255
        self.x = np.broadcast_to(np.linspace(0.0, 40.0, self.w, dtype=np.float32), (self.h, self.w))

    def test_outside_band_is_byte_identical(self) -> None:
        r_out, l_out, changed = blend_pair(self.r, self.l, self.x, BAND_MM)
        self.assertTrue(changed)
        # Right texture x grows from its seam edge (col 0).
        right_outside = self.x > BAND_MM
        # Left texture's own seam is its last column, so its x is reversed.
        left_outside = self.x < (40.0 - BAND_MM)
        self.assertTrue(np.array_equal(r_out[right_outside], self.r[right_outside]))
        self.assertTrue(np.array_equal(l_out[left_outside], self.l[left_outside]))
        self.assertTrue(np.any(r_out != self.r))
        self.assertTrue(np.any(l_out != self.l))

    def test_seam_convergence(self) -> None:
        r_out, l_out, _ = blend_pair(self.r, self.l, self.x, BAND_MM)
        # At x=0 the right first column and mirrored-left first column blend to the same value.
        self.assertTrue(np.array_equal(r_out[:, 0], l_out[:, -1]))
        mean = np.floor(
            (self.r[:, 0].astype(np.float32) + self.l[:, -1].astype(np.float32)) / 2.0 + 0.5
        ).astype(np.uint8)
        # Alpha is 255 on both; RGB average rounding is exact in this construction.
        self.assertTrue(np.array_equal(r_out[:, 0], mean))

    def test_alpha_is_preserved(self) -> None:
        r_out, l_out, _ = blend_pair(self.r, self.l, self.x, BAND_MM)
        self.assertTrue(np.all(r_out[..., 3] == 255))
        self.assertTrue(np.all(l_out[..., 3] == 255))

    def test_all_outside_band_is_noop(self) -> None:
        x = np.full((self.h, self.w), BAND_MM + 0.5, dtype=np.float32)
        r_copy, l_copy = self.r.copy(), self.l.copy()
        r_out, l_out, changed = blend_pair(self.r, self.l, x, BAND_MM)
        self.assertFalse(changed)
        self.assertTrue(np.array_equal(r_out, r_copy))
        self.assertTrue(np.array_equal(l_out, l_copy))
        self.assertTrue(np.array_equal(self.r, r_copy))  # inputs not mutated
        self.assertTrue(np.array_equal(self.l, l_copy))

    def test_single_channel_and_scalar_map(self) -> None:
        r = self.r[..., 0].copy()
        l = self.l[..., 0].copy()
        r_out, l_out, changed = blend_pair(r, l, 0.0, BAND_MM)
        self.assertTrue(changed)
        self.assertEqual(r_out.shape, r.shape)
        self.assertEqual(l_out.shape, l.shape)
        # At x=0 (constant map) every column uses the 0.5 weight.
        expected = np.floor(
            (self.r[..., 0].astype(np.float32) + self.l[..., ::-1, 0].astype(np.float32)) / 2 + 0.5
        ).astype(np.uint8)
        self.assertTrue(np.array_equal(r_out, expected))
        # A 1-D per-column x vector is equivalent to the same values as a full map.
        x_vec = np.linspace(0.0, 40.0, self.w, dtype=np.float32)
        r_vec, l_vec, changed_vec = blend_pair(r, l, x_vec, BAND_MM)
        self.assertTrue(changed_vec)
        x_full = np.broadcast_to(x_vec[None, :], (self.h, self.w))
        r_full, l_full, _ = blend_pair(r, l, x_full, BAND_MM)
        self.assertTrue(np.array_equal(r_vec, r_full))
        self.assertTrue(np.array_equal(l_vec, l_full))

    def test_float_input_remains_float(self) -> None:
        r = self.r[..., :3].astype(np.float32) / 255.0
        l = self.l[..., :3].astype(np.float32) / 255.0
        r_out, _, _ = blend_pair(r, l, self.x, BAND_MM)
        self.assertEqual(r_out.dtype, np.float32)
        self.assertTrue(float(r_out.min()) >= 0.0 and float(r_out.max()) <= 1.0)

    def test_shape_validation(self) -> None:
        with self.assertRaises(ValueError):
            blend_pair(self.r, self.l[:, :10], self.x, BAND_MM)
        with self.assertRaises(ValueError):
            blend_pair(self.r[0], self.l[0], self.x, BAND_MM)  # 1-D is not a texture
        with self.assertRaises(ValueError):
            blend_pair(self.r, self.l, np.linspace(0, 40, 3), BAND_MM)
        with self.assertRaises(ValueError):
            blend_pair(self.r, self.l, np.nan, BAND_MM)

    def test_unchanged_when_textures_symmetric(self) -> None:
        r = np.full((8, 16, 3), 77, dtype=np.uint8)
        l = r[:, ::-1].copy()
        x = np.broadcast_to(np.linspace(0, 30, 16, dtype=np.float32), (8, 16))
        r_out, l_out, changed = blend_pair(r, l, x)
        self.assertFalse(changed)
        self.assertTrue(np.array_equal(r_out, r))
        self.assertTrue(np.array_equal(l_out, l))


if __name__ == "__main__":
    unittest.main()
