"""Tests for the new runnable stages: compose, local inpainting, atlas, release."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helmet_art.atlas import build_atlas, half_textures, lateral_x_mm  # noqa: E402
from helmet_art.compose import build_masters, independent_left_master, mirror_master  # noqa: E402
from helmet_art.inpaint import SD15InpaintProvider, edit_alpha, harmonic_provider, local_inpaint  # noqa: E402
from helmet_art.release import (  # noqa: E402
    ReleaseError,
    build_release,
    exercise_release_workflow,
    promote_release,
    rollback_release,
    self_check,
    verify_archive,
)


def _design(i: int, w: int = 160, h: int = 128) -> dict:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[..., 0] = 40 + 140 * (xx / w) + 12 * i
    rgb[..., 1] = 70 + 110 * (yy / h)
    rgb[..., 2] = 120 - 70 * (xx / w) + 18 * i
    # A couple of unmistakable foreground shapes so left/right differ.
    yy0, xx0 = h // 4, w // 5
    rgb[yy0 : yy0 + h // 3, xx0 : xx0 + w // 5] = [245, 180 + 10 * i, 90]
    return {
        "id": f"{i:02d}",
        "slug": f"probe_{i}",
        "name": f"Probe {i}",
        "original": np.clip(rgb, 0, 255).astype(np.uint8),
        "layers": [],
    }


class ComposeTests(unittest.TestCase):
    def test_mirror_and_independent_variant(self) -> None:
        right = _design(1)["original"]
        self.assertTrue(np.array_equal(mirror_master(right), right[:, ::-1]))
        left = independent_left_master(right, 2)
        self.assertEqual(left.shape, right.shape)
        self.assertEqual(left.dtype, np.uint8)
        self.assertFalse(np.array_equal(left, mirror_master(right)))
        self.assertFalse(np.array_equal(left, right))
        # Deterministic.
        self.assertTrue(np.array_equal(left, independent_left_master(right, 2)))

    def test_build_masters(self) -> None:
        arts = [_design(1), _design(2), _design(3)]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "masters"
            manifest = build_masters(arts, out)
            self.assertEqual(len(manifest["designs"]), 3)
            self.assertEqual(manifest["schema"], "helmet-masters/1")
            self.assertTrue((out / "masters_overview.jpg").is_file())
            by_id = {d["id"]: d for d in manifest["designs"]}
            self.assertEqual(by_id["01"]["left_kind"], "mirror")
            self.assertEqual(by_id["02"]["left_kind"], "independent_variant")
            r1 = np.asarray(Image.open(out / by_id["01"]["right"]).convert("RGB"))
            l1 = np.asarray(Image.open(out / by_id["01"]["left"]).convert("RGB"))
            self.assertTrue(np.array_equal(l1, r1[:, ::-1]))
            r2 = np.asarray(Image.open(out / by_id["02"]["right"]).convert("RGB"))
            l2 = np.asarray(Image.open(out / by_id["02"]["left"]).convert("RGB"))
            self.assertFalse(np.array_equal(l2, r2[:, ::-1]))
            # 90-degree-style independent variant is not a simple mirror.
            self.assertFalse(np.array_equal(l2, l1))


class InpaintTests(unittest.TestCase):
    def test_contract_harmonic_and_custom_provider(self) -> None:
        h, w = 96, 128
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        orig = np.dstack([
            (50 + xx * 1.2), (90 + yy * 1.1), (150 - xx * 0.4 + yy * 0.2)
        ]).clip(0, 255).astype(np.uint8)
        mask = np.zeros((h, w), dtype=bool)
        mask[30:70, 40:90] = True
        base, rep = local_inpaint(orig, mask)
        self.assertEqual(base.shape, orig.shape)
        self.assertEqual(base.dtype, np.uint8)
        self.assertTrue(np.array_equal(base[~mask], orig[~mask]))
        self.assertGreater(int(np.any(base != orig, axis=2).sum()), 0)
        self.assertFalse(bool(np.any(base[~mask] != orig[~mask])))
        self.assertEqual(rep["changed_outside_edit_px"], 0)
        self.assertEqual(rep["edit_region_px"], int(mask.sum()))
        self.assertEqual(rep["provider"], "harmonic_diffusion")
        self.assertIn("method", rep)
        # Provider hook: fill with a flat colour; outside edit still untouched.
        flat = np.zeros_like(orig)
        flat[...] = (11, 22, 33)
        base2, rep2 = local_inpaint(orig, mask, provider=lambda o, m: flat.copy(), feather_px=0)
        self.assertTrue(np.array_equal(base2[~mask], orig[~mask]))
        self.assertTrue(np.array_equal(base2[mask], np.broadcast_to(np.array([11, 22, 33], np.uint8), base2[mask].shape)))
        self.assertEqual(rep2["changed_outside_edit_px"], 0)
        # Providers: ndarray, telea, directional smoke checks.
        for method in ("telea", "directional", "ns"):
            b, r = local_inpaint(orig, mask, method=method)
            self.assertEqual(r["changed_outside_edit_px"], 0)
            self.assertTrue(np.array_equal(b[~mask], orig[~mask]))
        self.assertTrue(np.array_equal(local_inpaint(orig, mask, provider=harmonic_provider())[0], base))
        # Real-route SD15 provider pre/post-processing with an injected pipeline
        # (no weights/torch needed): downsample 1024x816, dilate small mask,
        # call pipeline with explicit prompt/negative/scheduler params, upsample,
        # feather inside E, force outside=0.
        from PIL import Image as _Image

        class FakeSDResult:
            def __init__(self, image):
                self.images = [image]

        calls = []

        def fake_pipeline(**kwargs):
            calls.append(kwargs)
            size = (kwargs["width"], kwargs["height"])
            return FakeSDResult(_Image.new("RGB", size, (240, 230, 220)))

        sd = SD15InpaintProvider(
            prompt="neutral test background prompt", negative_prompt="text, watermark",
            seed=1234, steps=2, guidance_scale=7.5, width=64, height=48, pipeline=fake_pipeline,
        )
        sd_base, sd_rep = local_inpaint(orig, mask, provider=sd, feather_px=7.0)
        self.assertEqual(sd_rep["provider"], "sd15-inpaint")
        self.assertEqual(sd_rep["method"], "sd15-inpaint")
        self.assertEqual(sd_rep["changed_outside_edit_px"], 0)
        self.assertEqual(sd_rep["changed_inside_edit_px"] > 0, True)
        self.assertTrue(np.array_equal(sd_base[~mask], orig[~mask]))
        self.assertEqual(len(calls), 1)
        c = calls[0]
        self.assertEqual((c["width"], c["height"], c["num_inference_steps"], c["guidance_scale"]), (64, 48, 2, 7.5))
        self.assertEqual(c["prompt"], "neutral test background prompt")
        self.assertEqual(c["negative_prompt"], "text, watermark")
        self.assertEqual(c["image"].size, (64, 48))
        self.assertEqual(c["mask_image"].size, (64, 48))
        self.assertEqual(c["num_images_per_prompt"], 1)
        with self.assertRaises(ValueError):
            SD15InpaintProvider(prompt="   ")
        missing = SD15InpaintProvider(model_dir=str(Path(tempfile.gettempdir()) / "definitely_missing_sd_model_dir"), prompt="x", pipeline=None)
        with self.assertRaises(RuntimeError):
            missing(orig, mask)

    def test_alpha_and_input_validation(self) -> None:
        mask = np.zeros((40, 40), dtype=bool)
        mask[10:30, 10:30] = True
        a = edit_alpha(mask, 7.0)
        self.assertTrue(np.all(a[~mask] == 0))
        self.assertGreater(float(a[20, 20]), 0.99)
        self.assertTrue(np.all((a >= 0) & (a <= 1)))
        self.assertTrue(np.array_equal(edit_alpha(mask, 0.0), mask.astype(np.float32)))
        with self.assertRaises(ValueError):
            edit_alpha(mask, -1)
        orig = np.zeros((10, 10, 3), dtype=np.uint8)
        with self.assertRaises(ValueError):
            local_inpaint(orig, np.zeros((5, 5), dtype=bool))
        with self.assertRaises(ValueError):
            local_inpaint(orig, np.zeros((10, 10), dtype=bool), method="bogus")
        empty = np.zeros((10, 10), dtype=bool)
        base, rep = local_inpaint(orig, empty)
        self.assertTrue(np.array_equal(base, orig))
        self.assertEqual(rep["edit_region_px"], 0)


class AtlasTests(unittest.TestCase):
    def test_neutral_panels_seam_and_cutlines(self) -> None:
        arts = [dict(_design(1), name="Probe One", left_kind=None), dict(_design(2), name="Probe Two")]
        masters = []
        with tempfile.TemporaryDirectory() as tmp:
            mdir = Path(tmp) / "masters"
            mdir.mkdir()
            for i, art in enumerate(arts, start=1):
                right = art["original"]
                left = mirror_master(right) if i == 1 else independent_left_master(right, i)
                rp, lp = mdir / f"{i:02d}_R.png", mdir / f"{i:02d}_L.png"
                Image.fromarray(right).save(rp)
                Image.fromarray(left).save(lp)
                masters.append({"id": f"{i:02d}", "name": art["name"], "right": rp.name, "left": lp.name,
                                "left_kind": "mirror" if i == 1 else "independent_variant"})
            (mdir / "masters.json").write_text(json.dumps({"schema": "helmet-masters/1", "designs": masters}), encoding="utf-8")
            adir = Path(tmp) / "atlas"
            manifest = build_atlas(arts, mdir, adir, write_pdfs=False)
            self.assertEqual(len(manifest["designs"]), 2)
            d1, d2 = manifest["designs"]
            for d in (d1, d2):
                self.assertEqual(d["counts"]["H"], 24)
                self.assertEqual(d["counts"]["V"], 16)
                self.assertEqual(d["counts"]["total"], 40)
                self.assertEqual(len(d["pieces"]), 40)
                names = {p["name"] for p in d["pieces"]}
                self.assertEqual(len(names), 40)
                self.assertIn("H01R", names)
                self.assertIn("V08L", names)
                self.assertEqual(sum(1 for p in d["pieces"] if p["side"] == "R"), 20)
                self.assertEqual(sum(1 for p in d["pieces"] if p["side"] == "L"), 20)
                for p in d["pieces"]:
                    for key in ("raw", "transparent", "cut_svg", "cut_dxf"):
                        self.assertTrue((adir / d["id"] / p[key]).is_file(), p[key])
                    with Image.open(adir / d["id"] / p["raw"]) as im:
                        self.assertEqual(im.mode, "RGB")
                        self.assertEqual(list(im.size), p["size_px"])
                    with Image.open(adir / d["id"] / p["transparent"]) as im:
                        self.assertEqual(im.mode, "RGBA")
                        a = np.asarray(im)
                        self.assertTrue(np.any(a[..., 3] == 0))
                        self.assertTrue(np.any(a[..., 3] == 255))
                    svg = (adir / d["id"] / p["cut_svg"]).read_text(encoding="utf-8")
                    self.assertIn("<svg", svg)
                    self.assertIn("CutContour", svg)
                    dxf = (adir / d["id"] / p["cut_dxf"]).read_text(encoding="ascii")
                    self.assertIn("LWPOLYLINE", dxf)
                    self.assertIn("ENDSEC", dxf)
                self.assertIsNone(d["proof_H"])
                self.assertIsNone(d["proof_V"])
            self.assertEqual(d1["seam"]["status"], "skipped_mirrored")
            self.assertFalse(d1["seam"]["enabled"])
            self.assertEqual(d1["seam"]["changed_piece_count"], 0)
            self.assertEqual(d1["seam"]["seam_abs_diff_after"]["max"], 0)
            self.assertEqual(d2["seam"]["status"], "blended_c1")
            self.assertTrue(d2["seam"]["enabled"])
            self.assertEqual(d2["seam"]["changed_piece_count"], 16)
            self.assertEqual(sorted(d2["seam"]["changed_pair_bases"]), ["H01", "H04", "H07", "H10", "V01", "V03", "V05", "V07"])
            self.assertGreater(d2["seam"]["seam_abs_diff_before"]["max"], 0)
            self.assertEqual(d2["seam"]["seam_abs_diff_after"]["max"], 0)
            self.assertEqual(d2["seam"]["left_pixels_changed_outside_band"], 0)
            self.assertEqual(d2["seam"]["right_pixels_changed_outside_band"], 0)
            self.assertTrue((adir / "atlas_overview.jpg").is_file())
            self.assertTrue((adir / d2["id"] / "unwrap_after.jpg").is_file())
            # Non-seam pieces stay byte-identical.
            for p in d2["pieces"]:
                if p["col_from_seam"] > 0:
                    self.assertFalse(p["changed_by_seam"], p["name"])
            # physical mapping: full lateral span is 239.75 mm at 4 px/mm.
            self.assertAlmostEqual(float(lateral_x_mm()[0]), 0.0, places=4)
            self.assertAlmostEqual(float(lateral_x_mm()[-1]), 239.75, places=2)
            l_own, r_phys = half_textures(np.asarray(Image.open(mdir / "02_L.png")), np.asarray(Image.open(mdir / "02_R.png")))
            self.assertEqual(l_own.shape, (1536, 960, 3))
            self.assertEqual(r_phys.shape, (1536, 960, 3))

    def test_proof_pdfs_are_real_pdf(self) -> None:
        arts = [dict(_design(1), name="Probe One")]
        with tempfile.TemporaryDirectory() as tmp:
            mdir = Path(tmp) / "masters"
            mdir.mkdir()
            right = arts[0]["original"]
            Image.fromarray(right).save(mdir / "01_R.png")
            Image.fromarray(mirror_master(right)).save(mdir / "01_L.png")
            (mdir / "masters.json").write_text(json.dumps({"schema": "helmet-masters/1", "designs": [
                {"id": "01", "name": "Probe One", "right": "01_R.png", "left": "01_L.png", "left_kind": "mirror"}
            ]}), encoding="utf-8")
            adir = Path(tmp) / "atlas"
            manifest = build_atlas(arts, mdir, adir, write_pdfs=True)
            d = manifest["designs"][0]
            for key in ("proof_H", "proof_V"):
                p = adir / d["id"] / d[key]
                self.assertTrue(p.is_file())
                raw = p.read_bytes()
                self.assertTrue(raw.startswith(b"%PDF-"))
                self.assertGreater(len(raw), 5000)
                self.assertIn(b"%%EOF", raw)


class ReleaseTests(unittest.TestCase):
    def _payload(self, root: Path) -> Path:
        p = root / "payload"
        (p / "assets" / "nested").mkdir(parents=True)
        (p / "index.html").write_text("<h1>demo</h1>", encoding="utf-8")
        (p / "assets" / "nested" / "data.bin").write_bytes(bytes(range(256)) * 8)
        # These must be filtered from the release by the explicit listing.
        (p / "ignored.partial").write_text("partial", encoding="utf-8")
        (p / "old.zip").write_bytes(b"not a real archive")
        (p / "assets" / "skip.tmp").write_text("tmp", encoding="utf-8")
        return p

    def test_build_manifest_archive_and_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = self._payload(root)
            rel = build_release(payload, root / "release", name="probe-demo", version="1.0.0")
            self.assertTrue(rel["passed"])
            self.assertTrue(rel["self_check"]["passed"])
            self.assertTrue(rel["archive_verification"]["passed"])
            rdir = Path(rel["release_dir"])
            self.assertTrue((rdir / "delivery_manifest.json").is_file())
            self.assertTrue((rdir / "SHA256SUMS.txt").is_file())
            self.assertFalse((rdir / "ignored.partial").exists())
            self.assertFalse((rdir / "old.zip").exists())
            self.assertFalse((rdir / "assets" / "skip.tmp").exists())
            manifest = json.loads((rdir / "delivery_manifest.json").read_text(encoding="utf-8"))
            paths = {f["path"] for f in manifest["files"]}
            self.assertEqual(paths, {"index.html", "assets/nested/data.bin"})
            self.assertEqual(manifest["file_count"], 2)
            with zipfile.ZipFile(rel["archive"]["path"]) as zf:
                names = set(zf.namelist())
                self.assertEqual(names, paths | {"delivery_manifest.json", "SHA256SUMS.txt"})
                self.assertIsNone(zf.testzip())
                self.assertFalse(any(n.endswith((".zip", ".partial", ".tmp")) for n in names))
            # Tamper detection.
            (rdir / "index.html").write_text("<h1>DEMO</h1>", encoding="utf-8")  # same size, different bytes
            bad = self_check(rdir)
            self.assertFalse(bad["passed"])
            self.assertTrue(any("SHA-256 mismatch: index.html" in e for e in bad["errors"]))

    def test_archive_traversal_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            arc = Path(tmp) / "evil.zip"
            with zipfile.ZipFile(arc, "w") as zf:
                zf.writestr("../escape.txt", "x")
            with self.assertRaises(ReleaseError):
                verify_archive(arc)

    def test_promote_and_rollback_drill(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = self._payload(root)
            report = exercise_release_workflow(payload, root / "drill", name="probe-demo")
            self.assertTrue(report["passed"])
            self.assertTrue(report["baseline"]["archive_verified"])
            self.assertTrue(report["candidate"]["archive_verified"])
            self.assertEqual(report["live_after_promote"]["version"], "1.1.0")
            self.assertEqual(report["rollback"]["restored_version"], "1.0.0")
            self.assertTrue(report["rollback"]["passed"])
            self.assertEqual(report["baseline"]["entries"], 4)  # 2 payload files + manifest + checksums
            live = Path(report["live"])
            self.assertTrue(self_check(live)["passed"])
            self.assertEqual(json.loads((live / "delivery_manifest.json").read_text(encoding="utf-8"))["version"], "1.0.0")
            self.assertTrue((root / "drill" / "release" / "live_failed").is_dir())
            # Refuses a bad candidate and keeps live untouched.
            bad = root / "bad_candidate"
            shutil.copytree(live, bad)
            (bad / "index.html").write_text("broken", encoding="utf-8")
            with self.assertRaises(ReleaseError):
                promote_release(bad, live)
            self.assertTrue(self_check(live)["passed"])
            # Rollback without backup is a clear error.
            with self.assertRaises(ReleaseError):
                rollback_release(live, root / "nonexistent_backup")


if __name__ == "__main__":
    unittest.main()
