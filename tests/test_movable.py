from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helmet_art.movable import (  # noqa: E402
    QualityConstraintError,
    build_movable_assets,
    composite_layers,
    edit_region,
    layer_alpha,
)


def make_case(mutate_base_outside: bool = False) -> tuple[dict, np.ndarray, np.ndarray]:
    w, h = 240, 180
    rng = np.random.default_rng(42)
    yy = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    base = np.clip(
        np.array([45, 92, 110], dtype=np.float32) * (1 - yy) + np.array([225, 168, 105], dtype=np.float32) * yy,
        0,
        255,
    )
    # Add some structured background stripes so the base is not a flat fill.
    base[:, ::12, :] = np.clip(base[:, ::12, :] + 12, 0, 255)
    base = np.broadcast_to(base, (h, w, 3)).astype(np.uint8).copy()
    base_u8 = np.clip(base.astype(np.int16) + rng.integers(-2, 3, size=base.shape), 0, 255).astype(np.uint8)

    orange = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(orange)
    d.ellipse((30, 28, 112, 110), fill=(236, 91, 64, 255))
    d.ellipse((44, 40, 82, 78), fill=(255, 206, 118, 255))
    blue = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(blue)
    d.rounded_rectangle((145, 84, 218, 148), radius=10, fill=(25, 116, 142, 255))
    d.rectangle((158, 96, 204, 110), fill=(244, 226, 181, 255))

    orig = composite_layers(base_u8, [(orange, 0, 0), (blue, 0, 0)])
    masks = [np.asarray(orange)[..., 3] > 0, np.asarray(blue)[..., 3] > 0]
    base_for_build = base_u8.copy()
    if mutate_base_outside:
        base_for_build[0, 0] = np.clip(base_for_build[0, 0].astype(np.int16) + 40, 0, 255).astype(np.uint8)
    design = {
        "id": "01",
        "slug": "test_scene",
        "name": "Test Scene",
        "title_zh": "测试场景",
        "notes": "synthetic unit-test artwork",
        "original": orig,
        "base": base_for_build,
        "dilate_px": 6,
        "layers": [
            {"index": 1, "title": "Orange Orb", "z": 0, "mask": masks[0]},
            {"index": 2, "title": "Blue Block", "z": 1, "mask": masks[1]},
        ],
    }
    return design, orig, base_for_build


class LayerAlphaTests(unittest.TestCase):
    def test_alpha_is_inward_feather_only(self) -> None:
        mask = np.zeros((40, 40), dtype=np.uint8)
        mask[10:30, 10:30] = 1
        a = layer_alpha(mask)
        self.assertEqual(a.shape, mask.shape)
        self.assertEqual(a.dtype, np.uint8)
        self.assertTrue(np.all(a[~mask.astype(bool)] == 0))
        self.assertTrue(np.all(a[13:27, 13:27] == 255))  # > 2 px inside
        self.assertTrue(np.any((a[10:13, 10:30] > 0) & (a[10:13, 10:30] < 255)))
        self.assertEqual(int(a.max()), 255)

    def test_edit_region(self) -> None:
        masks = [np.zeros((20, 20), dtype=bool) for _ in range(2)]
        masks[0][10, 10] = True
        masks[1][10, 10] = True
        e0 = edit_region(masks, 0)
        self.assertEqual(int(e0.sum()), 1)
        e = edit_region(masks, 2)
        self.assertGreater(int(e.sum()), 1)
        self.assertTrue(e[10, 10])
        self.assertFalse(e[0, 0])


class BuildMovableAssetsTests(unittest.TestCase):
    def test_build_manifest_quality_and_files(self) -> None:
        design, orig, base = make_case()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "assets"
            manifest, quality = build_movable_assets([design], out, canvas=(240, 180), generated="2026-01-01")

            self.assertEqual(manifest["schema"], "helmet-movable-assets/1")
            self.assertEqual(manifest["generated"], "2026-01-01")
            self.assertEqual(manifest["canvas"], [240, 180])
            d = manifest["designs"][0]
            self.assertEqual(d["id"], "01")
            self.assertEqual(d["name"], "Test Scene")
            self.assertEqual(len(d["layers"]), 2)
            self.assertEqual([m["title"] for m in d["layers"]], ["Orange Orb", "Blue Block"])
            self.assertEqual([m["z"] for m in d["layers"]], [0, 1])
            self.assertEqual(d["layer_order"], ["Orange Orb", "Blue Block"])
            self.assertEqual(d["base"]["dilate_px"], 6)
            self.assertGreater(d["base"]["changed_px"], 0)
            self.assertEqual(d["base"]["element_mask_px_unchanged"], 0)
            self.assertEqual(quality["designs"]["01"]["changed_outside_edit_px"], 0)
            rec = quality["designs"]["01"]["reconstruction_at_default"]
            self.assertEqual(rec["outside_union_vs_base_changed"], 0)
            self.assertEqual(rec["opaque_px_changed_vs_orig"], 0)
            self.assertGreater(rec["opaque_px"], 0)

            # Original and base are saved and have the expected size.
            self.assertTrue((out / d["original_file"]).is_file())
            self.assertTrue((out / d["base"]["file"]).is_file())
            with Image.open(out / d["original_file"]) as im:
                self.assertEqual(im.size, (240, 180))
            # Base equals original outside the local edit region.
            union = np.zeros((180, 240), dtype=bool)
            for layer in design["layers"]:
                union |= layer["mask"]
            edit = edit_region([layer["mask"] for layer in design["layers"]], 6)
            base_saved = np.asarray(Image.open(out / d["base"]["file"]).convert("RGB"))
            orig_saved = np.asarray(Image.open(out / d["original_file"]).convert("RGB"))
            self.assertTrue(np.array_equal(base_saved[~edit], orig_saved[~edit]))

            # Layer PNGs are tightly cropped RGBA, masks exist and metadata match.
            for layer, meta in zip(design["layers"], d["layers"]):
                path = out / meta["file"]
                self.assertTrue(path.is_file())
                self.assertTrue((out / d["mask_files"][meta["id"]]).is_file())
                with Image.open(path) as im:
                    self.assertEqual(im.mode, "RGBA")
                    self.assertEqual(im.size, tuple(meta["size_px"]))
                    arr = np.asarray(im)
                x0, y0, x1, y1 = meta["crop_xyxy"]
                self.assertEqual((x1 - x0, y1 - y0), tuple(meta["size_px"]))
                self.assertEqual(int(arr[..., 3].max()), 255)
                self.assertTrue(np.any(arr[..., 3] > 0))
                self.assertTrue(np.all(arr[..., 3][~layer["mask"][y0:y1, x0:x1]] == 0))
                self.assertAlmostEqual(meta["default"]["x"], (x0 + x1) / 480.0, places=10)
                self.assertEqual(meta["default"]["scale"], 1.0)
            self.assertTrue((out / "preview" / "transparent_layers_overview.jpg").is_file())
            self.assertTrue((out / "data" / "manifest.json").is_file())
            self.assertTrue((out / "data" / "quality.json").is_file())
            loaded = json.loads((out / "data" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(loaded["designs"][0]["id"], "01")
            self.assertEqual(loaded["designs"][0]["title_zh"], "测试场景")

    def test_base_changed_outside_edit_raises(self) -> None:
        design, _, _ = make_case(mutate_base_outside=True)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(QualityConstraintError) as ctx:
                build_movable_assets([design], Path(tmp) / "assets", canvas=(240, 180))
            self.assertIn("outside the local edit region", str(ctx.exception))

    def test_invalid_inputs(self) -> None:
        design, _, _ = make_case()
        bad_id = dict(design, id="../escape")
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                build_movable_assets([bad_id], Path(tmp) / "assets", canvas=(240, 180))
            bad_layer = dict(design, layers=[design["layers"][0], dict(design["layers"][1], index=1)])
            with self.assertRaises(ValueError):
                build_movable_assets([bad_layer], Path(tmp) / "assets", canvas=(240, 180))
            empty = dict(design, layers=[{"index": 1, "title": "Empty", "mask": np.zeros((180, 240), dtype=bool)}])
            with self.assertRaises(ValueError):
                build_movable_assets([empty], Path(tmp) / "assets", canvas=(240, 180))
            with self.assertRaises(ValueError):
                build_movable_assets([design], Path(tmp) / "assets", canvas=(250, 180))

    def test_write_original_false(self) -> None:
        design, orig, _ = make_case()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "assets"
            manifest, _ = build_movable_assets([design], out, canvas=(240, 180), write_original=False)
            d = manifest["designs"][0]
            self.assertIsNone(d["original_file"])
            self.assertIsNone(d["original_sha256"])
            self.assertFalse((out / "original").exists() and any((out / "original").iterdir()))


if __name__ == "__main__":
    unittest.main()
