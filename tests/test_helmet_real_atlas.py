# -*- coding: utf-8 -*-
"""Integrity and end-to-end tests for the REAL Shell85 helmet atlas assets.

Covers the original helmet model record, real unfold/UV spec, real masks and
guides, 3D mapping data, checksums, and an actual cut of freshly generated
neutral artwork by the original reference atlas script on the real helmet
geometry (24 shell + 16 visor real-shaped panels, real board millimetres).
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parents[1]
ATLAS = ROOT / "helmet_atlas"
RUNNER = ROOT / "examples" / "helmet_cut_demo.py"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class RealHelmetAtlasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.spec = json.loads((ATLAS / "atlas_specs.json").read_text(encoding="utf-8-sig"))

    def test_real_assets_integrity_model_and_manifest(self) -> None:
        spec = self.spec
        self.assertEqual((spec["dpi"], spec["pad"], spec["unit"]), (600, 2, "mm"))
        self.assertEqual(len(spec["pieces"]), 40)
        self.assertEqual(len([k for k in spec["pieces"] if k.startswith("H")]), 24)
        self.assertEqual(len([k for k in spec["pieces"] if k.startswith("V")]), 16)
        self.assertEqual(spec["boards"]["H"]["wh"], [740, 505])
        self.assertEqual(spec["boards"]["V"]["wh"], [440, 285])
        self.assertEqual((len(spec["boards"]["H"]["slots"]), len(spec["boards"]["V"]["slots"])), (24, 16))
        # Real original 展开数据.json hash (not the neutral analytic fixture).
        self.assertEqual(sha256(ATLAS / "atlas_specs.json"), "cf3ff59cf0e53fdfaf57d2282e41b655abd512e583e3b10a84f3c74214763d1a")
        masks = sorted((ATLAS / "templates").glob("*_蒙版.png"))
        guides = sorted((ATLAS / "templates").glob("*_辅助线.svg"))
        self.assertEqual((len(masks), len(guides)), (40, 40))
        for k in ("H01R", "H02L", "V01R", "V08L"):
            with Image.open(ATLAS / "templates" / f"{k}_蒙版.png") as im:
                self.assertEqual(list(im.size), spec["pieces"][k]["px"])
                self.assertEqual(im.mode, "L")
                self.assertGreater(sum(1 for v in im.resize((64, 64)).getdata() if v > 127), 50)
        self.assertEqual(len(list((ATLAS / "连图数据").glob("*.npz"))), 20)
        self.assertEqual(len(list((ATLAS / "预览数据").glob("*.npz"))), 8)
        self.assertEqual(len(list((ATLAS / "预览数据").glob("*.jpg"))), 8)
        # Original helmet model: original blend is recorded in full; a lossless 7z copy is tracked.
        model_record = (ATLAS / "model" / "ORIGINAL_MODEL.txt").read_text(encoding="utf-8")
        self.assertIn("original_bytes: 108267585", model_record)
        self.assertIn("original_sha256: 5e147d3e5f4ed5f88fc8cb113a72ea3e6c53b365914bab9072d93a331978da9a", model_record)
        self.assertIn("packed_images: none", model_record)
        archive = ATLAS / "model" / "helmet_shell85_assembly_unfold.blend.7z"
        self.assertEqual(archive.stat().st_size, 76809730)
        self.assertEqual(sha256(archive), "4cb4e3aaf815878c3dfece7c15d9b51acd5d31a728cd173b5a340c76e7881053")
        self.assertEqual(archive.read_bytes()[:6], b"7z\xbc\xaf\x27\x1c")
        for name in ("从平铺网格导出刀线.py", "刷新全部贴图.py", "直接导出平面图.py", "使用说明.txt"):
            self.assertTrue((ATLAS / "blender_scripts" / name).is_file(), name)
        # SHA256SUMS covers every public file in helmet_atlas except itself, with matching hashes.
        manifest = ATLAS / "SHA256SUMS.txt"
        listed = {}
        for line in manifest.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            digest, rel = line.split("  ", 1)
            listed[rel] = digest
        actual = {p.relative_to(ATLAS).as_posix() for p in ATLAS.rglob("*") if p.is_file() and p != manifest}
        self.assertEqual(set(listed), actual)
        for rel in ("atlas_specs.json", "model/helmet_shell85_assembly_unfold.blend.7z", "templates/H01R_蒙版.png", "real_cut_demo/real_cut_report.json"):
            self.assertEqual(listed[rel], sha256(ATLAS / rel), rel)

    def test_real_helmet_geometry_is_not_a_synthetic_rectangular_fixture(self) -> None:
        spec = self.spec
        names = [v["name"] for v in spec["pieces"].values()]
        for expected in ("右冠侧主片", "左后顶", "右前檐", "左翼尖", "右护颏下角"):
            self.assertIn(expected, names)
        # Real curved panel outlines have hundreds of points and non-rectangular masks.
        for k in ("H01R", "H02L", "H08R", "V01R", "V04L"):
            p = spec["pieces"][k]
            self.assertGreater(len(p["outline"]), 100)
            self.assertGreater(len(p["bleed"]), 100)
            self.assertGreater(len(p["safety"]), 100)
            self.assertGreater(p["mesh"], 1000)
            self.assertGreater(p["area"], 500)
        # H01R outline covers a curved cap-side strip, not a rectangle: bbox aspect and point count differ.
        pts = spec["pieces"]["H01R"]["outline"]
        xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
        self.assertGreater(max(xs) - min(xs), 250)
        self.assertLess(max(ys) - min(ys), 120)
        self.assertGreater(len(set((round(x, 1), round(y, 1)) for x, y in pts)), 300)
        # Real board sheet SVG guides exist for every piece; masks have non-rectangular cut shapes.
        with Image.open(ATLAS / "templates" / "H01R_蒙版.png") as im:
            small = im.resize((160, 40))
            vals = list(small.getdata())
            self.assertTrue(any(v > 200 for v in vals) and any(v < 20 for v in vals))
        # Real-cut published demo report matches actual committed artefacts.
        rep = json.loads((ATLAS / "real_cut_demo" / "real_cut_report.json").read_text(encoding="utf-8"))
        self.assertEqual(rep["geometry_kind"] if "geometry_kind" in rep else "real_helmet_shell85", "real_helmet_shell85")
        self.assertEqual(rep["source"]["spec_sha256"], "cf3ff59cf0e53fdfaf57d2282e41b655abd512e583e3b10a84f3c74214763d1a")
        self.assertEqual(rep["demo_run"]["raw_panels"], 40)
        self.assertEqual(rep["demo_run"]["transparent_panels"], 40)
        self.assertEqual(len(list((ATLAS / "real_cut_demo" / "cutlines" / "per_piece").glob("*.svg"))), 40)
        for pdf in ("H_主壳_实尺寸试贴纸样.pdf", "V_帽檐_实尺寸试贴纸样.pdf"):
            b = (ATLAS / "real_cut_demo" / "pdf" / pdf).read_bytes()
            self.assertTrue(b.startswith(b"%PDF"))
            self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", b)), 1)
        for name in ("40片真实轮廓总览.jpg", "装配_右侧.jpg", "H01R_真实轮廓透明片.png"):
            self.assertTrue((ATLAS / "real_cut_demo" / "preview" / name).is_file(), name)
        for doc in ("README.md", "docs/切割流程_从模型到头盔形状贴纸.md", "docs/先读我_换图与打样.md", "docs/多片连图_使用说明.md", "docs/figures/01_装配与禁贴区.png", "docs/figures/02_展开伸缩热图.png"):
            self.assertTrue((ATLAS / doc).is_file(), doc)

    def test_original_script_cuts_neutral_art_on_real_helmet_shape(self) -> None:
        with tempfile.TemporaryDirectory(prefix="helmet_real_cut_test_") as td:
            out = Path(td) / "cut"
            proc = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(RUNNER), "--out", str(out), "--designs", "1"],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout[-1500:] + proc.stderr[-1500:])
            rep = json.loads((out / "helmet_cut_demo_report.json").read_text(encoding="utf-8"))
            self.assertEqual(rep["geometry_kind"], "real_helmet_shell85")
            self.assertEqual(rep["spec_sha256"], "cf3ff59cf0e53fdfaf57d2282e41b655abd512e583e3b10a84f3c74214763d1a")
            self.assertEqual(rep["boards"]["H"], {"width_mm": 740, "height_mm": 505, "slots": 24})
            self.assertEqual(rep["boards"]["V"], {"width_mm": 440, "height_mm": 285, "slots": 16})
            self.assertEqual(rep["designs"], [{"design": "01_design_01", "H_transparent": 24, "V_transparent": 16, "raw_panels": 40, "per_piece_svg": 40, "pdfs": 4, "zip": True}])
            d = out / "run" / "review" / "artwork_series" / "deliveries" / "01_design_01"
            # Real production output from the original script: 24 shell + 16 visor raw/transparent panels.
            self.assertEqual(len(list((d / "主壳" / "原色分片").glob("*.png"))), 24)
            self.assertEqual(len(list((d / "帽檐" / "原色分片").glob("*.png"))), 16)
            self.assertEqual(len(list((d / "主壳" / "透明分片").glob("*.png"))), 24)
            self.assertEqual(len(list((d / "帽檐" / "透明分片").glob("*.png"))), 16)
            self.assertEqual(len(list((d / "主壳" / "刀线").glob("*.svg"))), 24)
            self.assertEqual(len(list((d / "帽檐" / "刀线").glob("*.svg"))), 16)
            # 1:1 proof PDFs use the REAL board sizes in points (740x505 mm, 440x285 mm).
            for rel, mm in (("主壳/H_主壳_实尺寸试贴纸样.pdf", (740, 505)), ("帽檐/V_帽檐_实尺寸试贴纸样.pdf", (440, 285))):
                b = (d / rel).read_bytes()
                self.assertTrue(b.startswith(b"%PDF"))
                self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", b)), 1)
                mb = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([0-9.]+)\s+([0-9.]+)\s*\]", b)
                self.assertIsNotNone(mb, rel)
                x_pt, y_pt = float(mb.group(1)), float(mb.group(2))
                self.assertAlmostEqual(x_pt, mm[0] / 25.4 * 72, delta=0.2)
                self.assertAlmostEqual(y_pt, mm[1] / 25.4 * 72, delta=0.2)
            # Real cutline board SVG contains 24 or 16 closed outlines built from the real geometry.
            hsvg = (d / "主壳" / "H_主壳_刀线.svg").read_text(encoding="utf-8")
            vsvg = (d / "帽檐" / "V_帽檐_刀线.svg").read_text(encoding="utf-8")
            self.assertGreater(hsvg.count("<path"), 20)
            self.assertGreater(vsvg.count("<path"), 12)
            # Assembly previews come from the REAL white-model preview views (1180x1040 based).
            for name in ("装配_右侧.jpg", "装配_左侧.jpg", "装配_斜俯视.jpg", "装配_顶部.jpg", "装配_帽檐.jpg"):
                with Image.open(d / name) as im:
                    self.assertGreater(im.width, 500)
                    self.assertGreater(im.height, 400)
            self.assertTrue((out / "run" / "review" / "artwork_series" / "deliveries" / "01_design_01_打样.zip").is_file())

    def test_art_dir_uses_user_masters_and_mirrors_design01(self) -> None:
        """`--art-dir` must use the caller's PNGs, not regenerate the neutral pattern."""
        with tempfile.TemporaryDirectory(prefix="helmet_user_art_test_") as td:
            art = Path(td) / "my_art"
            art.mkdir()
            # 01 is the mirrored design: only the two right masters are supplied.
            hr = Image.new("RGB", (2000, 1600), (200, 35, 35))
            hd = ImageDraw.Draw(hr)
            for k in range(0, 2000, 200):
                hd.rectangle((k, 0, k + 79, 1600), fill=(250, 235, 120))
            hr.save(art / "hr1.png")
            vr = Image.new("RGB", (2000, 1600), (30, 130, 210))
            vd = ImageDraw.Draw(vr)
            for k in range(0, 1600, 160):
                vd.polygon([(0, k), (2000, k + 80), (2000, k + 120), (0, k + 40)], fill=(245, 245, 245))
            vr.save(art / "vr1.png")
            out = Path(td) / "cut"
            proc = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(RUNNER), "--out", str(out), "--designs", "1", "--art-dir", str(art)],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout[-1500:] + proc.stderr[-1500:])
            report = json.loads((out / "helmet_cut_demo_report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["artwork_source"], "user-supplied masters via --art-dir")
            self.assertEqual(report["auto_mirrored_left_for_design_01"], ["hl1.png", "vl1.png"])
            self.assertEqual(report["designs"][0]["H_transparent"], 24)
            self.assertEqual(report["designs"][0]["V_transparent"], 16)
            comp = out / "run" / "review" / "artwork_series" / "composition_src"
            # Right masters are byte-identical copies; left masters are real horizontal mirrors.
            self.assertEqual((comp / "hr1.png").read_bytes(), (art / "hr1.png").read_bytes())
            self.assertEqual((comp / "vr1.png").read_bytes(), (art / "vr1.png").read_bytes())
            with Image.open(art / "hr1.png") as src, Image.open(comp / "hl1.png") as got:
                self.assertEqual(got.convert("RGB").tobytes(), ImageOps.mirror(src.convert("RGB")).tobytes())
            with Image.open(art / "vr1.png") as src, Image.open(comp / "vl1.png") as got:
                self.assertEqual(got.convert("RGB").tobytes(), ImageOps.mirror(src.convert("RGB")).tobytes())
            # The cut panels visibly contain the user's red/yellow artwork, not the neutral test pattern.
            with Image.open(out / "run" / "review" / "artwork_series" / "deliveries" / "01_design_01" / "主壳" / "原色分片" / "H01R.png") as panel:
                r, g, b = panel.convert("RGB").resize((1, 1)).getpixel((0, 0))
            self.assertGreater(r, g + 25)
            self.assertGreater(r, b + 25)
            # Designs 02-05 are not mirrored; a missing left master must fail with a clear message.
            art2 = Path(td) / "only_right"
            art2.mkdir()
            Image.new("RGB", (2000, 1600), (60, 60, 180)).save(art2 / "hr2.png")
            bad = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(RUNNER), "--out", str(Path(td) / "bad"), "--designs", "2", "--art-dir", str(art2)],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
            )
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("missing master", bad.stderr + bad.stdout)
            self.assertIn("hl2.png", bad.stderr + bad.stdout)


if __name__ == "__main__":
    unittest.main()
