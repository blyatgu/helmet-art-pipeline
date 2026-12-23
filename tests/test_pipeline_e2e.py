"""End-to-end rebuild of the complete offline demo in a fresh temp directory."""

from __future__ import annotations

import hashlib
import html as html_mod
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
from helmet_art.release import self_check, verify_archive  # noqa: E402


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class FullPipelineE2ETest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="helmet_pipeline_e2e_")
        cls.out = Path(cls._tmp.name) / "demo"
        cls.proc = subprocess.run(
            [sys.executable, "-X", "utf8", str(ROOT / "examples" / "build_demo.py"), "--out", str(cls.out), "--inpaint", "harmonic"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def _json(self, rel: str) -> dict:
        return json.loads((self.out / rel).read_text(encoding="utf-8"))

    def test_build_succeeds_and_reports_match_artifacts(self) -> None:
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr[-3000:])
        pipe = self._json("pipeline_report.json")
        rel = self._json("release_report.json")
        self.assertEqual(pipe["schema"], "helmet-pipeline-report/1")
        st = pipe["stages"]
        self.assertEqual(st["01_compose"]["designs"], 3)
        self.assertEqual(st["01_compose"]["rules"], {"01": "mirror", "02": "independent_variant", "03": "independent_variant"})
        atlas = st["02_atlas_03_seam"]
        self.assertEqual(atlas["total_counts"], {"raw": 120, "transparent": 120, "svg": 120, "dxf": 120, "proof_pdfs": 6})
        by_id = {d["id"]: d for d in atlas["designs"]}
        self.assertEqual(by_id["01"]["seam"]["status"], "skipped_mirrored")
        self.assertEqual(by_id["01"]["seam"]["changed_piece_count"], 0)
        for sid in ("02", "03"):
            s = by_id[sid]["seam"]
            self.assertEqual(s["status"], "blended_c1")
            self.assertGreater(s["seam_abs_diff_before"]["max"], 0)
            self.assertEqual(s["seam_abs_diff_after"]["max"], 0)
            self.assertEqual(s["seam_abs_diff_after"]["mean"], 0.0)
            self.assertEqual(s["changed_piece_count"], 16)
            self.assertEqual(s["changed_pair_bases"], ["H01", "H04", "H07", "H10", "V01", "V03", "V05", "V07"])
            self.assertEqual(s["left_pixels_changed_outside_band"], 0)
            self.assertEqual(s["right_pixels_changed_outside_band"], 0)
        inp = st["04_inpaint"]
        self.assertEqual(inp["provider"], "harmonic_diffusion")
        self.assertEqual(inp["total_changed_outside_edit_px"], 0)
        self.assertEqual(set(inp["designs"]), {"01", "02", "03"})
        for sid, rec in inp["designs"].items():
            self.assertEqual(rec["provider"], "harmonic_diffusion")
            self.assertEqual(rec["changed_outside_edit_px"], 0)
            self.assertGreater(rec["changed_inside_edit_px"], 0)
            self.assertGreater(rec["edit_region_px"], 0)
            self.assertNotEqual(rec["max_abs_diff"], 0)
        q = self._json("assets/data/quality.json")
        st_m = st["04_movable"]["designs"]
        for sid in ("01", "02", "03"):
            d = st_m[sid]
            self.assertEqual(d["layers"], 3)
            self.assertEqual(d["changed_outside_edit_px"], 0)
            self.assertEqual(d["opaque_px_changed_vs_orig"], 0)
            self.assertEqual(d["outside_union_vs_base_changed"], 0)
            rawq = q["designs"][sid]
            self.assertEqual(rawq["changed_outside_edit_px"], 0)
            self.assertEqual(rawq["reconstruction_at_default"]["opaque_px_changed_vs_orig"], 0)
        wb = st["05_workbench"]
        self.assertEqual((wb["designs"], wb["layers"]), (3, 9))
        self.assertEqual(wb["bytes"], (self.out / "workbench.html").stat().st_size)
        self.assertEqual(wb["sha256"], _sha(self.out / "workbench.html"))
        vw = st["06_viewer"]
        self.assertEqual(vw["designs"], 3)
        self.assertEqual(vw["bytes"], (self.out / "viewer.html").stat().st_size)
        self.assertEqual(vw["sha256"], _sha(self.out / "viewer.html"))
        self.assertEqual(rel["baseline"]["version"], "1.0.0")
        self.assertEqual(rel["candidate"]["version"], "1.1.0")
        self.assertTrue(rel["baseline"]["archive_verified"])
        self.assertTrue(rel["candidate"]["archive_verified"])
        self.assertTrue(rel["promote_v1_passed"])
        self.assertTrue(rel["promote_v2_passed"])
        self.assertEqual(rel["live_after_promote"], {"passed": True, "version": "1.1.0"})
        self.assertTrue(rel["rollback"]["passed"])
        self.assertEqual(rel["rollback"]["restored_version"], "1.0.0")
        self.assertTrue(rel["passed"])
        self.assertEqual(st["07_release"]["passed"], True)
        # Workbench / viewer are self-contained and license-bearing.
        wb_html = (self.out / "workbench.html").read_text(encoding="utf-8")
        # The no-weight E2E run must label its CPU fallback truthfully and
        # never reuse the checked-in real-SD demo's badge or old false claims.
        self.assertIn("合成示例 · 程序化绘制 · CPU 调和扩散回退（非 SD）", wb_html)
        self.assertNotIn("底图非" + " AI 补全", wb_html)
        self.assertIn('"demoNote":"合成示例 · 程序化绘制 · CPU 调和扩散回退（非 SD）"', wb_html)
        index_html = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn("CPU 多尺度调和扩散回退", index_html)
        self.assertNotIn("经典调和" + "扩散算法", index_html)
        self.assertNotIn("底图非" + " AI 补全", index_html)
        self.assertIn("harmonic_diffusion", pipe["fixture_note"])
        self.assertIn("not an SD/LaMa model output", pipe["fixture_note"])
        self.assertIn("MIT + NO CLAUDE License (MITNC-1.0)", wb_html)
        self.assertIn('"viewerHref":"viewer.html"', wb_html)
        self.assertNotIn("https://", wb_html)
        vw_html = (self.out / "viewer.html").read_text(encoding="utf-8")
        self.assertIn("合成示例 · 中性壳面预览（非真实头盔几何）", vw_html)
        self.assertNotIn("https://", vw_html)
        self.assertNotIn("http://", vw_html)
        self.assertNotIn("五款", wb_html)
        self.assertNotIn("五款", vw_html)
        index_html = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn("9 个透明图层", index_html)
        self.assertIn("9 层", index_html)
        self.assertNotIn("15 个透明图层", index_html)
        self.assertNotIn("15 层", index_html)
        # Every local src/href on the landing page (real/ cover + preview images,
        # demo pages, previews, license) must exist in the built package.
        local_refs = [
            html_mod.unescape(ref).split("#", 1)[0].split("?", 1)[0]
            for ref in re.findall(r'(?:src|href)="([^"]+)"', index_html)
            if not html_mod.unescape(ref).startswith(("#", "http://", "https://", "mailto:", "data:", "javascript:"))
        ]
        self.assertTrue(any(ref.startswith("real/cover_02_saturn.jpg") for ref in local_refs))
        for ref in local_refs:
            if ref:
                self.assertTrue((self.out / ref).is_file(), f"landing local reference missing: {ref}")

    def test_full_stage_artifacts_exist_on_disk(self) -> None:
        if self.proc.returncode != 0:
            self.skipTest("build failed; diagnostic covered by test_build_succeeds")
        stages = self.out / "work" / "stages"
        for sid in ("01", "02", "03"):
            design = stages / "02_atlas" / sid
            for group, count in (("H", 24), ("V", 16)):
                raw = sorted((design / "pieces" / group).glob("*.png"))
                alpha = sorted((design / "transparent" / group).glob("*.png"))
                svg = sorted((design / "cutlines" / group).glob("*.svg"))
                dxf = sorted((design / "cutlines" / group).glob("*.dxf"))
                self.assertEqual((len(raw), len(alpha), len(svg), len(dxf)), (count, count, count, count), (sid, group))
                with Image.open(raw[0]) as im:
                    self.assertEqual(im.mode, "RGB")
                with Image.open(alpha[0]) as im:
                    self.assertEqual(im.mode, "RGBA")
                self.assertIn("CutContour", svg[0].read_text(encoding="utf-8"))
                self.assertIn("LWPOLYLINE", dxf[0].read_text(encoding="ascii"))
            for pdf in ("proof_H.pdf", "proof_V.pdf"):
                raw = (design / pdf).read_bytes()
                self.assertTrue(raw.startswith(b"%PDF-"))
                self.assertGreater(len(raw), 5000)
                self.assertIn(b"%%EOF", raw[-2048:])
            self.assertTrue((design / "atlas.json").is_file())
            self.assertTrue((design / "unwrap_before.jpg").is_file())
            self.assertTrue((design / "unwrap_after.jpg").is_file())
            self.assertTrue((stages / "04_inpaint" / f"{sid}_{['sunrise_ridge','moon_harbor','aurora_lake'][int(sid)-1]}_base.png").is_file())
        # Master files.
        masters = json.loads((stages / "01_masters" / "masters.json").read_text(encoding="utf-8"))
        self.assertEqual(len(masters["designs"]), 3)
        for rec in masters["designs"]:
            self.assertTrue((stages / "01_masters" / rec["left"]).is_file())
            self.assertTrue((stages / "01_masters" / rec["right"]).is_file())
        # Release archives exist, are clean, and verify from scratch.
        work = self.out / "work" / "release_work" / "release"
        for fn in ("helmet-art-demo_1.0.0.zip", "helmet-art-demo_1.1.0.zip"):
            arc = work / fn
            self.assertTrue(arc.is_file(), fn)
            check = verify_archive(arc)
            self.assertTrue(check["passed"], check)
            with zipfile.ZipFile(arc) as zf:
                names = zf.namelist()
                self.assertFalse(any(n.endswith((".zip", ".partial", ".tmp")) for n in names))
                self.assertIn("index.html", names)
                self.assertIn("workbench.html", names)
                self.assertIn("viewer.html", names)
                self.assertIn("LICENSE", names)
                self.assertIn("delivery_manifest.json", names)
                self.assertIn("SHA256SUMS.txt", names)
                for asset in ("real/cover_02_saturn.jpg", "real/cover_05_peaks.jpg", "real/40片真实轮廓总览.jpg", "real/02_展开伸缩热图.png"):
                    self.assertIn(asset, names)
        live = work / "live"
        self.assertTrue(self_check(live)["passed"])
        live_manifest = json.loads((live / "delivery_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(live_manifest["version"], "1.0.0")
        self.assertTrue((work / "live_failed").is_dir())
        failed_manifest = json.loads((work / "live_failed" / "delivery_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(failed_manifest["version"], "1.1.0")
        # The live offline package contains every landing-page image and lists it in its manifest.
        from examples.build_demo import _validate_landing_refs
        live_refs = _validate_landing_refs(live / "index.html", live)
        self.assertTrue(any(ref.startswith("real/cover_02_saturn.jpg") for ref in live_refs))
        live_paths = {f["path"] for f in live_manifest["files"]}
        for asset in ("real/cover_02_saturn.jpg", "real/装配_右侧.jpg", "real/40片真实轮廓总览.jpg", "real/02_展开伸缩热图.png"):
            self.assertIn(asset, live_paths)


if __name__ == "__main__":
    unittest.main()
