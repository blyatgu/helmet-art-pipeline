"""End-to-end tests for the original movable production scripts on a neutral fixture.

The default suite has no torch / diffusers / GPU / model-weight dependency: it
runs ``examples/production_movable.py`` with its deterministic CPU backend and
then independently checks the artifacts produced by the original scripts:

* stage 03: raw 1024x816 fills, 2000x1600 composites, zero pixels changed outside
  the dilated edit region, and the exact smoothstep feathered recomposition;
* stage 04: five base plates, 15 RGBA layers, masks, manifests, and the layer
  alpha / zero-outside / opaque-interior constraints;
* stage 05: single-file workbench built from the public ``web/workbench`` source,
  with all five designs and 15 embedded layers;
* stage 06: 200 rebuilt JPEG textures and 15 fallbacks in the integrated viewer,
  updated from the fixture's old placeholders, plus the workbench-overlay and
  ``?design`` / postMessage state-bridge markers.

The real local SD1.5 route is opt-in only (it needs a CUDA GPU and local
weights): set ``HELMET_TEST_REAL_SD=1`` and optionally ``HELMET_SD_MODEL`` to run
``RealSDProductionTest``.  Tests never download or redistribute weights.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "examples" / "production_movable.py"
MOVABLE_DIR = ROOT / "workflow" / "reference" / "movable"
SCRIPT_03 = MOVABLE_DIR / "03_SD局部重绘.py"
SCRIPT_04 = MOVABLE_DIR / "04_生成可动资产.py"
SCRIPT_05 = MOVABLE_DIR / "05_构建工作台.py"
SCRIPT_06 = MOVABLE_DIR / "06_整合三维查看器.py"
VIEWER_FIXTURE = ROOT / "examples" / "production" / "viewer_fixture.html"
WORKBENCH_SRC = ROOT / "web" / "workbench"

STYLES = ("01", "02", "03", "04", "05")
TITLES = ("element_01", "element_02", "element_03")
TAG_DILATE = {1: ("v2", 10), 2: ("v2", 10), 3: ("v4", 45), 4: ("v3", 24), 5: ("v3", 10)}
CANVAS = (2000, 1600)
SPECIAL_KEYS = ("02/shell/H02R.png", "02/shell/H02L.png")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def extract_block(html: str, marker: str, tail: str = ";\n") -> dict:
    start = html.index(marker) + len(marker)
    end = html.index(tail, start)
    return json.loads(html[start:end].replace("<\\/", "</"))


def decode_data_uri(uri: str) -> bytes:
    prefix, sep, payload = uri.partition(",")
    if not sep or not prefix.startswith("data:"):
        raise AssertionError("not a data URI")
    return base64.b64decode(payload)


def edit_region(workspace: Path, i: int, dilate: int) -> tuple[np.ndarray, np.ndarray]:
    """Recompute union/edited region from the fixture masks exactly like 03/04."""
    union = np.zeros((CANVAS[1], CANVAS[0]), np.uint8)
    for title in TITLES:
        mask = np.array(Image.open(workspace / "movable" / "masks" / f"{i:02d}" / f"{title}_mask.png").convert("L"))
        union |= (mask > 128).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * dilate + 1, 2 * dilate + 1))
    return union, cv2.dilate(union, kernel)


def original_art(workspace: Path, i: int) -> np.ndarray:
    path = (workspace / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series"
            / "composition_src" / f"hr{i}.png")
    return np.array(Image.open(path).convert("RGB"))


def expected_feathered_composite(workspace: Path, i: int, raw_path: Path, dilate: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Independent reimplementation of 03's upsample + smoothstep feather + composite."""
    orig = original_art(workspace, i)
    _union, edit = edit_region(workspace, i, dilate)
    raw = Image.open(raw_path).convert("RGB")
    up = np.array(raw.resize((CANVAS[0], CANVAS[1]), Image.Resampling.LANCZOS))
    dist = cv2.distanceTransform(edit, cv2.DIST_L2, 5)
    a = np.clip((dist - 1.0) / 7.0, 0, 1)
    a = a * a * (3 - 2 * a)
    a *= edit
    af = a.astype(np.float32)[..., None]
    comp = np.clip(orig.astype(np.float32) * (1 - af) + up.astype(np.float32) * af + 0.5, 0, 255).astype(np.uint8)
    comp[~edit.astype(bool)] = orig[~edit.astype(bool)]
    return comp, edit, orig


class ProductionMovablePipelineTest(unittest.TestCase):
    """Run the deterministic full chain once, then inspect its real artifacts."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = Path(tempfile.mkdtemp(prefix="helmet_prod_movable_"))
        cls.addClassCleanup(shutil.rmtree, str(cls.tmp), ignore_errors=True)
        cls.out = cls.tmp / "run"
        env = os.environ.copy()
        # Prove the default (deterministic) path does not need torch, a GPU or weights.
        env.pop("HELMET_INPAINT_BACKEND", None)
        env["HELMET_SD_MODEL"] = str(cls.tmp / "no-such-sd-model")
        env["CUDA_VISIBLE_DEVICES"] = ""
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        started = time.perf_counter()
        cls.proc = subprocess.run(
            [sys.executable, str(RUNNER), "--out", str(cls.out)],
            cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
        )
        cls.wall_seconds = time.perf_counter() - started
        cls.run_output = cls.proc.stdout or ""
        if cls.proc.returncode != 0:
            tail = "\n".join(cls.run_output.splitlines()[-40:])
            raise AssertionError(f"deterministic production run failed (exit {cls.proc.returncode}):\n{tail}")
        cls.report_path = cls.out / "production_report.json"
        cls.report = json.loads(cls.report_path.read_text(encoding="utf-8"))
        cls.movable_work = cls.out / "movable" / "work"
        cls.stage = cls.movable_work / "staging" / "movable"

    # ------------------------------------------------------------------ 03
    def test_03_fill_outputs_constraints_and_feather_formula(self) -> None:
        fill_dir = self.movable_work / "fill"
        report = json.loads((fill_dir / "sd_report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["schema"], "helmet-sd-fill-report/1")
        self.assertEqual(report["backend"], "deterministic")
        self.assertEqual(report["prompt_source"], "HELMET_PROMPTS_JSON")
        self.assertIsNone(report["model"])
        self.assertEqual(sorted(report["designs"]), list(STYLES))
        for i in range(1, 6):
            sid = f"{i:02d}"
            tag, dilate = TAG_DILATE[i]
            entry = report["designs"][sid]
            self.assertEqual(entry["name"], f"design_{sid}")
            self.assertEqual(entry["tag"], tag)
            self.assertEqual(entry["dilate_px"], dilate)
            self.assertEqual(entry["raw"], f"sd_{sid}_{tag}_1024x816_s20261222.png")
            self.assertEqual(entry["comp"], f"sd_comp_{sid}_{tag}.png")
            raw_path, comp_path = fill_dir / entry["raw"], fill_dir / entry["comp"]
            self.assertTrue(raw_path.is_file(), raw_path)
            self.assertTrue(comp_path.is_file(), comp_path)
            self.assertTrue((self.movable_work / "qa_images" / entry["qa_sheet"]).is_file())
            with Image.open(raw_path) as raw_im:
                self.assertEqual(raw_im.size, (1024, 816))
                self.assertEqual(raw_im.mode, "RGB")
            expected, edit, orig = expected_feathered_composite(self.out, i, raw_path, dilate)
            with Image.open(comp_path) as comp_im:
                self.assertEqual(comp_im.size, (2000, 1600))
                actual = np.array(comp_im.convert("RGB"))
            # Proves 03 really saved raw, upsampled, applied the smoothstep feather
            # and round-half-up blend, then restored original pixels outside edit.
            self.assertTrue(np.array_equal(actual, expected), f"{sid}: composite differs from feather formula")
            changed = np.any(actual != orig, axis=2)
            outside = int((changed & ~edit.astype(bool)).sum())
            self.assertEqual(outside, 0, f"{sid}: changed pixels outside edit")
            self.assertEqual(entry["outside_edit_changed_px"], 0)
            self.assertEqual(entry["changed_px"], int(changed.sum()))
            self.assertGreater(entry["changed_px"], 0, f"{sid}: fill made no change")
            self.assertTrue(np.array_equal(actual[~edit.astype(bool)], orig[~edit.astype(bool)]))
            # Deterministic backend must not masquerade as SD1.5 in QA / report.
            self.assertEqual(entry["peak_cuda_gib"], 0.0)
        self.assertNotIn("Traceback", self.run_output)

    # ------------------------------------------------------------------ 04
    def test_04_movable_assets_layers_alpha_and_constraints(self) -> None:
        manifest = json.loads((self.movable_work / "assets_manifest.json").read_text(encoding="utf-8"))
        quality = json.loads((self.movable_work / "assets_quality.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["schema"], "helmet-movable-assets/1")
        self.assertEqual(manifest["canvas"], list(CANVAS))
        self.assertEqual(manifest["fill_backend"], "deterministic")
        self.assertEqual(quality["schema"], "helmet-movable-quality/1")
        self.assertEqual([d["id"] for d in manifest["designs"]], list(STYLES))
        self.assertEqual([d["name"] for d in manifest["designs"]], [f"design_{s}" for s in STYLES])
        total_layers = 0
        for d in manifest["designs"]:
            sid = d["id"]
            i = int(sid)
            tag, dilate = TAG_DILATE[i]
            self.assertEqual(d["folder"], f"{sid}_design_{sid}")
            self.assertEqual(d["source_master"], f"artwork_data/custom_art/shell_atlas/review/artwork_series/composition_src/hr{i}.png")
            self.assertEqual(d["source_sha256"], sha256_file(self.out / d["source_master"]))
            self.assertEqual(d["layer_order"], [layer["title"] for layer in sorted(d["layers"], key=lambda x: x["z"])])
            self.assertEqual(sorted(d["layer_order"]), list(TITLES))
            self.assertEqual(d["sd"], {"tag": tag, "backend": "deterministic"})
            self.assertEqual(d["base"]["dilate_px"], dilate)
            self.assertEqual(d["base"]["changed_px"], self.report["stages"]["03"]["designs"][sid]["changed_px"])
            self.assertEqual(d["base"]["sha256"], sha256_file(self.stage / d["base"]["file"]))

            orig = original_art(self.out, i)
            base_path = self.stage / d["base"]["file"]
            self.assertTrue(base_path.is_file())
            with Image.open(base_path) as base_im:
                self.assertEqual(base_im.size, CANVAS)
                self.assertEqual(base_im.mode, "RGB")
                base = np.array(base_im.convert("RGB"))
            union, edit = edit_region(self.out, i, dilate)
            outside = int(np.any(base != orig, axis=2)[~edit.astype(bool)].sum())
            self.assertEqual(outside, 0, f"{sid}: base changed outside edit")
            self.assertGreater(int(np.any(base != orig, axis=2).sum()), 0)

            q = quality["designs"][sid]
            rec = q["reconstruction_at_default"]
            self.assertEqual(q["changed_outside_edit_px"], 0)
            self.assertEqual(q["base_sha256"], sha256_file(base_path))
            self.assertEqual(q["fill_backend"], "deterministic")
            self.assertEqual(rec["outside_union_vs_base_changed"], 0)
            self.assertEqual(rec["opaque_px_changed_vs_orig"], 0)
            self.assertGreater(rec["opaque_px"], 0)
            self.assertEqual(d["base"]["element_mask_px_unchanged"], 0)

            for layer in d["layers"]:
                total_layers += 1
                title = layer["title"]
                self.assertIn(title, TITLES)
                self.assertEqual(layer["id"], f"{sid}-{int(title.rsplit('_', 1)[1]):02d}")
                self.assertEqual(layer["default"]["scale"], 1.0)
                self.assertEqual(layer["default"]["rot"], 0.0)
                self.assertTrue(layer["default"]["visible"])
                self.assertEqual(layer["default"]["x"], layer["center_norm"][0])
                self.assertEqual(layer["default"]["y"], layer["center_norm"][1])
                layer_path = self.stage / layer["file"]
                self.assertTrue(layer_path.is_file(), layer_path)
                mask_path = self.stage / d["mask_files"][title]["file"]
                self.assertTrue(mask_path.is_file(), mask_path)
                mask = (np.array(Image.open(mask_path).convert("L")) > 128).astype(np.uint8)
                with Image.open(layer_path) as im:
                    self.assertEqual(im.mode, "RGBA")
                    self.assertEqual(list(im.size), list(layer["size_px"]))
                    rgba = np.array(im)
                x0, y0, x1, y1 = layer["crop_xyxy"]
                self.assertEqual((x1 - x0, y1 - y0), tuple(layer["size_px"]))
                # Alpha must be exactly the original inward-only smoothstep feather.
                dist = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
                a = np.clip((dist - 0.5) / 1.5, 0.0, 1.0)
                a = a * a * (3.0 - 2.0 * a)
                expected_alpha = (a * 255.0 + 0.5).astype(np.uint8)
                self.assertTrue(np.array_equal(rgba[..., 3], expected_alpha[y0:y1, x0:x1]),
                                f"{sid}/{title}: alpha differs from layer_alpha formula")
                self.assertTrue(np.array_equal(rgba[..., :3], orig[y0:y1, x0:x1]), f"{sid}/{title}: RGB not from original")
                self.assertTrue(np.any(rgba[..., 3] == 255))
                self.assertTrue(np.any(rgba[..., 3] == 0))
                self.assertTrue(np.all(rgba[..., 3][~mask[y0:y1, x0:x1].astype(bool)] == 0))
                # Mask file, manifest metadata and original region agree.
                self.assertEqual(d["mask_files"][title]["area_px"], int(mask.sum()))
                self.assertEqual(layer["mask_area_px"], int(mask.sum()))
                self.assertEqual(d["mask_files"][title]["bbox_xyxy"], layer["bbox_xyxy"])
        self.assertEqual(total_layers, 15)
        for rel in ("底图", "透明图层", "蒙版", "数据", "预览"):
            self.assertTrue((self.stage / rel).is_dir(), f"missing staging dir {rel}")
        evidence_dir = self.movable_work / "staging" / "验收证据"
        self.assertTrue(evidence_dir.is_dir())
        self.assertTrue((evidence_dir / "透明图层总览.jpg").is_file())
        self.assertTrue((self.stage / "预览" / "透明图层总览.jpg").is_file())
        for sid in STYLES:
            self.assertTrue((evidence_dir / f"底图_原图_补全_编辑区_{sid}.jpg").is_file())
            self.assertTrue((evidence_dir / f"还原比对_{sid}.jpg").is_file())

    # ------------------------------------------------------------------ prompts/fixture
    def test_fixture_prompts_and_names_are_generic(self) -> None:
        prompts = json.loads((self.out / "prompts.json").read_text(encoding="utf-8"))
        expected_keys = [str(i) for i in range(1, 6)]
        self.assertEqual(sorted(prompts["prompts"]), expected_keys)
        self.assertEqual(sorted(prompts["neg"]), expected_keys)
        source_03 = SCRIPT_03.read_text(encoding="utf-8")
        for key in expected_keys:
            text = prompts["prompts"][key]
            self.assertIsInstance(text, str)
            self.assertGreater(len(text.split()), 6)
            self.assertLess(len(text), 180)
            self.assertNotIn(text, source_03, "prompt text must not be hardcoded in the reference script")
        manifest = json.loads((self.movable_work / "assets_manifest.json").read_text(encoding="utf-8"))
        for d in manifest["designs"]:
            self.assertRegex(d["name"], r"^design_0[1-5]$")
            for layer in d["layers"]:
                self.assertRegex(layer["title"], r"^element_0[1-3]$")

    # ------------------------------------------------------------------ 05
    def test_05_workbench_is_real_single_file_build_from_public_source(self) -> None:
        path = self.movable_work / "staging" / "movable_workbench.html"
        html = path.read_text(encoding="utf-8")
        self.assertEqual(self.report["stages"]["05"]["bytes"], path.stat().st_size)
        self.assertEqual(self.report["stages"]["05"]["sha256"], sha256_file(path))
        self.assertTrue(html.startswith("<!doctype html>"))
        self.assertNotIn("/*__APP_CSS__*/", html)
        self.assertNotIn("/*__APP_JS__*/", html)
        self.assertIn('id="stage"', html)
        self.assertIn("window.__WB__ = {", html)
        self.assertIn("movable-workbench:switch-design", html)  # public app.js protocol
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        # The CSS/JS bodies must be the public web/workbench sources, not stubs.
        css = (WORKBENCH_SRC / "app.css").read_text(encoding="utf-8")
        js = (WORKBENCH_SRC / "app.js").read_text(encoding="utf-8")
        self.assertIn(css, html)
        self.assertIn(js, html)
        wb = extract_block(html, "window.__WB_DATA__ = ")
        self.assertEqual(wb["canvas"], list(CANVAS))
        self.assertEqual([d["id"] for d in wb["designs"]], list(STYLES))
        self.assertEqual([d["name"] for d in wb["designs"]], [f"design_{s}" for s in STYLES])
        manifest = json.loads((self.movable_work / "assets_manifest.json").read_text(encoding="utf-8"))
        total_layers = 0
        for d_wb, d_manifest in zip(wb["designs"], manifest["designs"]):
            self.assertEqual(d_wb["baseSrc"][:22], "data:image/png;base64,")
            self.assertEqual(d_wb["origSrc"][:23], "data:image/jpeg;base64,")
            self.assertEqual(decode_data_uri(d_wb["baseSrc"]), (self.stage / d_manifest["base"]["file"]).read_bytes())
            with Image.open(io.BytesIO(decode_data_uri(d_wb["origSrc"]))) as orig_im:
                self.assertEqual(orig_im.size, (1400, 1120))
                self.assertEqual(orig_im.format, "JPEG")
            self.assertEqual(len(d_wb["layers"]), 3)
            for l_wb, l_manifest in zip(d_wb["layers"], sorted(d_manifest["layers"], key=lambda x: x["z"])):
                total_layers += 1
                self.assertEqual(l_wb["id"], l_manifest["id"])
                self.assertEqual(l_wb["title"], l_manifest["title"])
                self.assertEqual(l_wb["z"], l_manifest["z"])
                self.assertEqual(l_wb["size_px"], l_manifest["size_px"])
                self.assertEqual(l_wb["default"], l_manifest["default"])
                self.assertEqual(l_wb["src"][:22], "data:image/png;base64,")
                self.assertEqual(l_wb["thumb"][:22], "data:image/png;base64,")
                self.assertEqual(decode_data_uri(l_wb["src"]), (self.stage / l_manifest["file"]).read_bytes())
                with Image.open(io.BytesIO(decode_data_uri(l_wb["thumb"]))) as thumb:
                    self.assertEqual(thumb.format, "PNG")
                    self.assertEqual(thumb.mode, "RGBA")
                    self.assertLessEqual(thumb.width, 110)
                    self.assertLessEqual(thumb.height, 90)
        self.assertEqual(total_layers, 15)

    # ------------------------------------------------------------------ 06
    def test_06_viewer_integration_rebuilds_textures_and_embeds_workbench(self) -> None:
        output = self.movable_work / "staging" / "五款非对称头盔_三维查看器.html"
        self.assertTrue(output.is_file())
        html = output.read_text(encoding="utf-8")
        old_html = VIEWER_FIXTURE.read_text(encoding="utf-8")
        report = json.loads((self.movable_work / "viewer_report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["source"], "viewer_fixture.html")
        self.assertEqual(report["source_kind"], "neutral-fixture")
        self.assertEqual(report["embedded_count"], 200)
        self.assertEqual(len(report["fallback_stats"]), 15)
        self.assertEqual(report["output_bytes"], output.stat().st_size)
        self.assertEqual(self.report["stages"]["06"]["sha256"], sha256_file(output))
        self.assertTrue(all("mae_vs_old" in row for row in report["fallback_stats"]))
        self.assertGreaterEqual(report["embedded_significant_changes"], 1)
        self.assertEqual(len(report["all_embedded_stats"]), 200)
        self.assertEqual(sum(1 for row in report["all_embedded_stats"] if row.get("shape_mismatch")), 198)

        old_emb = extract_block(old_html, "const embeddedAsymAssets=", ";\nconst fallbackAssets=")
        old_fb = extract_block(old_html, "const fallbackAssets=", ";\nconst largeElements=")
        new_emb = extract_block(html, "const embeddedAsymAssets=", ";\nconst fallbackAssets=")
        new_fb = extract_block(html, "const fallbackAssets=", ";\nconst largeElements=")
        self.assertEqual(len(old_emb), 200)
        self.assertEqual(len(new_emb), 200)
        self.assertEqual(list(new_emb), list(old_emb))
        self.assertEqual(set(new_fb), set(STYLES))
        self.assertEqual(set(new_fb["01"]), {"R", "L", "T"})
        for key, uri in new_emb.items():
            self.assertTrue(uri.startswith("data:image/jpeg;base64,"), key)
            raw = decode_data_uri(uri)
            self.assertTrue(raw.startswith(b"\xff\xd8\xff"), key)
        old_02 = old_emb["02/shell/H02R.png"]
        new_02 = new_emb["02/shell/H02R.png"]
        self.assertNotEqual(old_02, new_02)
        self.assertEqual(len(new_emb), sum(1 for _ in new_emb))

        # Independently compare embedded textures with the deliveries on disk.
        delivery_root = (self.out / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series" / "deliveries")

        def delivery_texture(style: str, kind: str, fname: str, w: int = 900, h: int = 360) -> np.ndarray:
            src = delivery_root / f"{style}_design_{style}" / kind / "原色分片" / fname
            with Image.open(src) as im:
                return np.array(im.convert("RGB").resize((w, h), Image.Resampling.LANCZOS)).astype(np.int16)

        def mae(a: np.ndarray, b: np.ndarray) -> float:
            self.assertEqual(a.shape, b.shape)
            return float(np.abs(a.astype(np.int16) - b.astype(np.int16)).mean())

        for key in ("02/shell/H02R.png", "02/shell/H02L.png", "01/shell/H01.png", "03/brim/V07.png", "05/brim/V20.png"):
            style, kind, fname = key.split("/")
            expected = delivery_texture(style, kind, fname)
            with Image.open(io.BytesIO(decode_data_uri(new_emb[key]))) as im:
                self.assertEqual(im.size, (900, 360), key)
                actual = np.array(im.convert("RGB")).astype(np.int16)
            self.assertLess(mae(actual, expected), 6.0, f"{key}: embedded JPEG is not the rebuilt delivery texture")
        # The two old 02 seam placeholders had the same shape, so the difference
        # against the rebuilt deliveries proves 06 really swapped in new bytes.
        for key in SPECIAL_KEYS:
            style, kind, fname = key.split("/")
            expected = delivery_texture(style, kind, fname)
            with Image.open(io.BytesIO(decode_data_uri(old_emb[key]))) as im:
                old_arr = np.array(im.convert("RGB")).astype(np.int16)
                self.assertEqual(im.size, (900, 360))
            with Image.open(io.BytesIO(decode_data_uri(new_emb[key]))) as im:
                new_arr = np.array(im.convert("RGB")).astype(np.int16)
            self.assertGreater(mae(old_arr, expected), 20.0, f"{key}: old placeholder unexpectedly matches delivery")
            self.assertLess(mae(new_arr, expected), 6.0)

        # 15 fallback images: real 900x793 images decoded from rebuilt data,
        # with non-placeholder content matching the delivery assembly images.
        for style in STYLES:
            for view, fname in (("R", "装配_右侧.jpg"), ("L", "装配_左侧.jpg"), ("T", "装配_顶部.jpg")):
                uri = new_fb[style][view]
                self.assertTrue(uri.startswith("data:image/jpeg;base64,"))
                self.assertTrue(old_fb[style][view].startswith("data:image/jpeg;base64,"))
                src = delivery_root / f"{style}_design_{style}" / fname
                with Image.open(src) as im:
                    expected = np.array(im.convert("RGB").resize((900, 793), Image.Resampling.LANCZOS)).astype(np.int16)
                with Image.open(io.BytesIO(decode_data_uri(uri))) as im:
                    self.assertEqual(im.size, (900, 793), f"{style}/{view}")
                    actual = np.array(im.convert("RGB")).astype(np.int16)
                self.assertLess(mae(actual, expected), 6.0, f"{style}/{view}: fallback was not rebuilt from deliveries")
        with Image.open(io.BytesIO(decode_data_uri(old_fb["04"]["R"]))) as im:
            old_four = np.array(im.convert("RGB").resize((900, 793), Image.Resampling.LANCZOS)).astype(np.int16)
        with Image.open(delivery_root / "04_design_04" / "装配_右侧.jpg") as im:
            expected_four = np.array(im.convert("RGB").resize((900, 793), Image.Resampling.LANCZOS)).astype(np.int16)
        self.assertGreater(mae(old_four, expected_four), 10.0)

        # Workbench overlay, old-editor hiding and the state bridge.
        self.assertIn("movable_workbench.html?embed=1&design=", html)
        self.assertIn("id=\"openWorkbench\"", html)
        self.assertIn("id=\"workbenchOverlay\"", html)
        self.assertIn("id=\"workbenchFrame\"", html)
        self.assertIn("movable-workbench:set-design", html)
        self.assertIn("movable-workbench:switch-design", html)
        self.assertIn("movable-workbench:request-return", html)
        self.assertIn("window.__HELMET_VIEWER__", html)
        self.assertIn("URLSearchParams(location.search).get('design')", html)
        self.assertIn("贴图已含中缝优化 · 可动工作台已接入", html)
        self.assertIn('aria-hidden="true" tabindex="-1">构图编辑</button>', html)
        self.assertNotIn('<button type="button" id="openElementEditor">构图编辑</button>', html)
        self.assertIn("#openElementEditor{display:none!important}", html)
        self.assertIn("dialog#elementEditor{display:none!important}", html)
        self.assertTrue((output.parent / "movable_workbench.html").is_file())
        self.assertTrue((self.movable_work / "staging" / "验收证据" / "中缝贴图更新对比_02.jpg").is_file())
        self.assertTrue(all(self.report["stages"]["06"]["markers"].values()))

    # ------------------------------------------------------------------ runner/static contract
    def test_runner_report_records_actual_original_scripts(self) -> None:
        self.assertEqual(self.proc.returncode, 0)
        self.assertLess(self.wall_seconds, 120.0, "deterministic pipeline is unexpectedly slow")
        r = self.report
        self.assertEqual(r["schema"], "helmet-production-movable-run/1")
        self.assertEqual(r["backend"], "deterministic")
        self.assertFalse(r["real_sd"])
        self.assertEqual(r["fixture"]["prompt_source"], "HELMET_PROMPTS_JSON")
        self.assertEqual(r["fixture"]["designs"], 5)
        self.assertEqual(r["fixture"]["elements_per_design"], 3)
        self.assertEqual([c["stage"] for c in r["commands"]], ["03", "03", "03", "04", "05", "06"])
        self.assertEqual([c["run"] for c in r["commands"]], ["v2", "v4", "v3", "main", "main", "main"])
        expected_scripts = {
            "03": "workflow/reference/movable/03_SD局部重绘.py",
            "04": "workflow/reference/movable/04_生成可动资产.py",
            "05": "workflow/reference/movable/05_构建工作台.py",
            "06": "workflow/reference/movable/06_整合三维查看器.py",
        }
        for cmd in r["commands"]:
            self.assertEqual(cmd["returncode"], 0)
            self.assertGreater(cmd["seconds"], 0.0)
            self.assertEqual(cmd["script"], expected_scripts[cmd["stage"]])
            script_path = ROOT / cmd["script"]
            self.assertTrue(script_path.is_file())
            self.assertEqual(cmd["script_sha256"], sha256_file(script_path))
            log_path = self.out / "logs" / cmd["log"]
            self.assertTrue(log_path.is_file(), log_path)
            log = log_path.read_text(encoding="utf-8")
            self.assertGreater(len(log.strip()), 0)
            self.assertNotIn("Traceback (most recent call last)", log)
            if cmd["stage"] == "03":
                self.assertIn("[backend] deterministic CPU fill", log)
                self.assertIn("[done]", log)
                self.assertIn("outside=0", log)
            elif cmd["stage"] == "04":
                self.assertIn("outside_changed=0", log)
                self.assertIn("interior_changed=0", log)
                self.assertIn("[done] assets generated", log)
            elif cmd["stage"] == "05":
                self.assertIn("[built] movable_workbench.html", log)
                self.assertIn("designs=5, layers=15", log)
            elif cmd["stage"] == "06":
                self.assertIn("[embedded] 200 textures rebuilt", log)
                self.assertIn("[fallback] updated 15 images", log)
                self.assertIn("embedded=200", log)
        # Logs from 03 groups actually cover all five designs.
        fill_logs = "\n".join((self.out / "logs" / c["log"]).read_text(encoding="utf-8") for c in r["commands"] if c["stage"] == "03")
        for sid in STYLES:
            self.assertIn(f"design_{sid}", fill_logs)
        self.assertEqual(len(r["stages"]["03"]["designs"]), 5)
        self.assertEqual(r["stages"]["03"]["backend"], "deterministic")
        self.assertIsNone(r["stages"]["03"]["model"])
        self.assertEqual(r["stages"]["04"]["designs"], 5)
        self.assertEqual(r["stages"]["04"]["layers"], 15)
        self.assertEqual(r["stages"]["05"]["designs"], 5)
        self.assertEqual(r["stages"]["05"]["layers"], 15)

    def test_default_backend_is_sd_and_missing_model_fails_clearly(self) -> None:
        empty_temp = self.tmp / "empty-system-temp"
        (empty_temp / "helmet_edit").mkdir(parents=True, exist_ok=True)
        work = self.tmp / "default-sd-check"
        work.mkdir()
        env = os.environ.copy()
        for key in ("HELMET_INPAINT_BACKEND", "HELMET_SD_MODEL"):
            env.pop(key, None)
        for key in ("TEMP", "TMP", "TMPDIR"):
            env[key] = str(empty_temp)
        env.update({
            "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
            "HELMET_WORKSPACE": str(work), "HELMET_MOVABLE_DIR": str(work / "movable"),
            "HELMET_PROMPTS_JSON": str(self.out / "prompts.json"),
        })
        proc = subprocess.run([sys.executable, str(SCRIPT_03), "--only", "1"], cwd=str(ROOT), env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        self.assertNotEqual(proc.returncode, 0, "default backend must try real SD rather than silently falling back")
        out = proc.stdout or ""
        self.assertIn("HELMET_SD_MODEL", out)
        self.assertIn("HELMET_INPAINT_BACKEND=deterministic", out)
        self.assertIn("local SD model not found", out)
        self.assertNotIn("Traceback (most recent call last)", out)


class OriginalScriptStructureTest(unittest.TestCase):
    """Guard against replacing the original scripts with no-op wrappers."""

    def test_03_keeps_real_sd_pipeline_and_adds_pluggable_backend(self) -> None:
        src = SCRIPT_03.read_text(encoding="utf-8")
        for needle in (
            "HELMET_SD_MODEL", "HELMET_INPAINT_BACKEND", "HELMET_PROMPTS_JSON", "HELMET_PROMPT_FILE",
            "StableDiffusionInpaintPipeline.from_pretrained", "DPMSolverMultistepScheduler",
            "torch.Generator(device=\"cuda\")", "out = pipe(", "deterministic_fill(",
            "cv2.distanceTransform(edit, cv2.DIST_L2, 5)", "a = a * a * (3 - 2 * a)",
            "comp[~edit.astype(bool)] = orig[~edit.astype(bool)]", "sd_report.json",
        ):
            self.assertIn(needle, src, f"03 lost {needle!r}")
        self.assertNotIn("import torch\n", src.split("def main()", 1)[0], "torch must be imported lazily inside the SD branch")

    def test_04_keeps_layer_alpha_compositing_and_quality_asserts(self) -> None:
        src = SCRIPT_04.read_text(encoding="utf-8")
        for needle in (
            "def layer_alpha", "cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5)",
            "def composite_layers", "Image.fromarray(rgba, \"RGBA\")", "assert outside_changed == 0",
            "assert interior_vs_orig == 0", "reconstruction_at_default",
            "透明图层总览.jpg", "图层清单.json", "质量核验.json",
        ):
            self.assertIn(needle, src, f"04 lost {needle!r}")

    def test_05_still_reads_public_workbench_template_css_js(self) -> None:
        src = SCRIPT_05.read_text(encoding="utf-8")
        for needle in (
            "HELMET_WORKBENCH_SRC", "resolve_source", "template.html", "app.css", "app.js",
            "/*__APP_CSS__*/", "/*__APP_JS__*/", "window.__WB_DATA__", "baseSrc", "origSrc",
            "image/png", "image/jpeg", "data_uri", "movable_workbench.html",
        ):
            self.assertIn(needle, src, f"05 lost {needle!r}")
        for name in ("template.html", "app.css", "app.js"):
            self.assertTrue((WORKBENCH_SRC / name).is_file(), f"public workbench source missing {name}")

    def test_06_still_replaces_data_blocks_and_injects_overlay_protocol(self) -> None:
        src = SCRIPT_06.read_text(encoding="utf-8")
        for needle in (
            "HELMET_VIEWER_FIXTURE", "embeddedAsymAssets", "fallbackAssets", "largeElements",
            "len(old_emb) == 200", "repl_once", "movable_workbench.html?embed=1&design=",
            "movable-workbench:set-design", "movable-workbench:switch-design",
            "movable-workbench:request-return", "window.__HELMET_VIEWER__",
            "new URLSearchParams(location.search).get('design')", "viewer_report.json",
        ):
            self.assertIn(needle, src, f"06 lost {needle!r}")


class ViewerFixtureTest(unittest.TestCase):
    """The checked-in neutral fixture is a redistributable placeholder, not old artwork."""

    def test_fixture_has_old_slots_markers_and_neutral_style(self) -> None:
        self.assertTrue(VIEWER_FIXTURE.is_file())
        html = VIEWER_FIXTURE.read_text(encoding="utf-8")
        self.assertIn("Neutral Viewer Fixture", html)
        self.assertIn("中性集成夹具", html)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertEqual(html.count("</style>"), 1)
        for marker in (
            '<span>主壳 24 片　帽檐 16 片　｜　五款方案 · 模型与贴图已内嵌 · 可离线使用</span>',
            '<button type="button" id="openElementEditor">构图编辑</button>',
            '<p class="guide">本页为单文件离线预览，内嵌 900 px 缩略贴图；成稿与印刷请使用交付包里的原色分片、PDF 与刀线。</p>',
            "applyAsymDesign('01');init();$('designSelect').onchange=e=>switchAsymDesign(e.target.value);\n</script></html>",
        ):
            self.assertEqual(html.count(marker), 1, f"fixture marker count != 1: {marker[:60]!r}")
        old_emb = extract_block(html, "const embeddedAsymAssets=", ";\nconst fallbackAssets=")
        old_fb = extract_block(html, "const fallbackAssets=", ";\nconst largeElements=")
        self.assertEqual(len(old_emb), 200)
        self.assertEqual(len(old_fb), 5)
        self.assertTrue(all(len(v) == 3 for v in old_fb.values()))
        for key in SPECIAL_KEYS:
            self.assertTrue(old_emb[key].startswith("data:image/jpeg;base64,"))
            with Image.open(io.BytesIO(decode_data_uri(old_emb[key]))) as im:
                self.assertEqual(im.size, (900, 360))
        for style in STYLES:
            for view in ("R", "L", "T"):
                with Image.open(io.BytesIO(decode_data_uri(old_fb[style][view]))) as im:
                    self.assertEqual(im.size, (900, 793))


@unittest.skipUnless(os.environ.get("HELMET_TEST_REAL_SD") == "1",
                     "real-SD end-to-end test is opt-in; set HELMET_TEST_REAL_SD=1 on a CUDA machine with local weights")
class RealSDProductionTest(unittest.TestCase):
    """Optional real-weight run of the same original scripts (about 3 minutes on the workstation)."""

    def test_real_sd_full_chain(self) -> None:
        model = Path(os.environ.get("HELMET_SD_MODEL") or (Path(tempfile.gettempdir()) / "helmet_edit" / "sd15-inpaint"))
        if not (model / "model_index.json").is_file():
            self.skipTest(f"local SD1.5 diffusers model not found at {model}")
        tmp = Path(tempfile.mkdtemp(prefix="helmet_prod_sd_"))
        self.addCleanup(shutil.rmtree, str(tmp), ignore_errors=True)
        out = tmp / "run"
        env = os.environ.copy()
        env["HELMET_SD_MODEL"] = str(model)
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        started = time.perf_counter()
        proc = subprocess.run([sys.executable, str(RUNNER), "--out", str(out), "--real-sd"],
                              cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, encoding="utf-8", errors="replace", timeout=1200)
        wall = time.perf_counter() - started
        if proc.returncode != 0:
            self.fail(f"real-SD production run failed (exit {proc.returncode}) after {wall:.1f} seconds\n"
                      + "\n".join((proc.stdout or "").splitlines()[-30:]))
        report = json.loads((out / "production_report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["backend"], "sd")
        self.assertTrue(report["real_sd"])
        self.assertEqual([c["stage"] for c in report["commands"]], ["03", "03", "03", "04", "05", "06"])
        self.assertTrue(all(c["returncode"] == 0 for c in report["commands"]))
        fill = report["stages"]["03"]
        self.assertEqual(fill["backend"], "sd")
        self.assertEqual(fill["prompt_source"], "HELMET_PROMPTS_JSON")
        self.assertTrue(fill["model"])
        self.assertTrue(Path(fill["model"]).is_dir())
        fill_dir = out / "movable" / "work" / "fill"
        for i in range(1, 6):
            sid = f"{i:02d}"
            tag, dilate = TAG_DILATE[i]
            entry = fill["designs"][sid]
            raw_path, comp_path = fill_dir / entry["raw"], fill_dir / entry["comp"]
            self.assertTrue(raw_path.is_file())
            self.assertTrue(comp_path.is_file())
            expected, edit, orig = expected_feathered_composite(out, i, raw_path, dilate)
            with Image.open(comp_path) as im:
                actual = np.array(im.convert("RGB"))
            self.assertTrue(np.array_equal(actual, expected), f"{sid}: real SD composite differs from feather formula")
            changed = np.any(actual != orig, axis=2)
            self.assertEqual(int((changed & ~edit.astype(bool)).sum()), 0)
            self.assertEqual(entry["outside_edit_changed_px"], 0)
            self.assertGreater(entry["changed_px"], 0)
            self.assertGreater(entry["peak_cuda_gib"], 0.0)
            self.assertEqual((raw_path.name, comp_path.name), (f"sd_{sid}_{tag}_1024x816_s20261222.png", f"sd_comp_{sid}_{tag}.png"))
        self.assertEqual(report["stages"]["04"]["fill_backend"], "sd")
        self.assertEqual(report["stages"]["04"]["layers"], 15)
        self.assertEqual(report["stages"]["05"]["designs"], 5)
        self.assertEqual(report["stages"]["06"]["embedded_count"], 200)
        self.assertTrue(all(report["stages"]["06"]["markers"].values()))


if __name__ == "__main__":
    unittest.main()
