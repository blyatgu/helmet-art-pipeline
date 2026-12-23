# -*- coding: utf-8 -*-
"""Production test for the *extended* original composition / atlas scripts.

``tests/test_production_atlas.py`` covers the core atlas chain.  This module
runs ``examples/production_extras.py`` in a subprocess on a fresh neutral
workspace (temporary directory outside the repository) and checks that the
remaining non-GUI / non-model original scripts really execute and produce
valid artefacts:

* composition: ``融合母图.py`` + ``非对称构图.py`` build 20 neutral 2000x1600
  masters from procedural source art whose integer ids are discovered with
  ``ast`` from the original ``pic(...)`` calls;
* the core ``出图_非对称.py`` consumes those composed masters (masters copied
  into the delivery are byte-identical to the composed ones);
* ``生成_五款非对称总览.py`` renders the 1800x2150 asymmetric overview (with a
  portable CJK -> ASCII font fallback);
* ``融合预览.py`` / ``融合出图.py`` / ``融合核验.py`` render the composite
  previews, mirror-symmetric deliveries, acceptance checks (stdlib PDF checks,
  Pillow check previews, no PyMuPDF), catalog and full zip;
* ``预览_版画主壳单侧连图.py`` x5, ``生成_五款版画帽檐套装.py`` x5,
  ``生成_五款版画总览.py`` and ``打包_五款头盔版画.py`` build the historical
  single-side / visor packages and validate the five vendor zips + full zip;
* ``movable/01_整理蒙版.py`` normalises 15 neutral raw masks (including the
  largest-component + internal-hole repair branch) without writing into the
  repository;
* ``studio.py`` imports and its pure ``crop()`` helper works without a display;
  the Tk construction is reported as ``ok`` or ``skipped: <reason>``;
* forcing an empty ``WINDIR`` proves the overview font fallback works;
* outputs contain only neutral relative paths / no legacy tokens (an optional
  external deny list can be supplied through ``HELMET_ATLAS_LEGACY_TOKENS``).

Budget: the entry takes about 55 s and this module stays under 90 s wall time.
Only runtime dependencies from ``requirements.txt`` are used; no torch, GPU,
Playwright or PyMuPDF.
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
import zlib
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "examples" / "production_extras.py"
FIXTURE = ROOT / "examples" / "production" / "extras_fixture.py"
ATLAS = ROOT / "workflow" / "reference" / "atlas"
COMP = ROOT / "workflow" / "reference" / "composition"
MOVABLE = ROOT / "workflow" / "reference" / "movable"
SHELL_REL = Path("artwork_data") / "custom_art" / "shell_atlas"
NEW_SOURCES = (ENTRY, FIXTURE, Path(__file__).resolve())

EXECUTED_SCRIPTS = {
    "workflow/reference/composition/融合母图.py",
    "workflow/reference/composition/非对称构图.py",
    "workflow/reference/composition/融合预览.py",
    "workflow/reference/composition/融合核验.py",
    "workflow/reference/atlas/出图_非对称.py",
    "workflow/reference/atlas/生成_五款非对称总览.py",
    "workflow/reference/atlas/融合出图.py",
    "workflow/reference/atlas/预览_版画主壳单侧连图.py",
    "workflow/reference/atlas/生成_五款版画帽檐套装.py",
    "workflow/reference/atlas/生成_五款版画总览.py",
    "workflow/reference/atlas/打包_五款头盔版画.py",
    "workflow/reference/movable/01_整理蒙版.py",
    "workflow/reference/atlas/studio.py",
}
EXTRA_SCRIPTS = EXECUTED_SCRIPTS | {"workflow/reference/composition/非对称映射.py"}
FITZ_IMPORT_RX = re.compile(r"^\s*(?:import|from)\s+[^\n#]*\bfitz\b", re.M)
PAGE_RX = re.compile(rb"/Type\s*/Page\b")
MEDIABOX_RX = re.compile(rb"/MediaBox\s*\[\s*([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)\s*\]")
DRIVE_PATH_RX = re.compile(r"(?<![A-Za-z0-9+.-])[A-Za-z]:[\\/]")
UNC_PATH_RX = re.compile(r"\\\\[A-Za-z0-9_.-]+\\[A-Za-z0-9_.$-]+")
MM_PER_PT = 25.4 / 72.0
FORBIDDEN_WORDS = ("RealESRGAN", "超分实验")


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _pdf_info(path):
    data = Path(path).read_bytes()
    info = {"bytes": len(data), "header": data[:8].decode("ascii", "replace"),
            "pages": len(PAGE_RX.findall(data))}
    assert data.startswith(b"%PDF-"), f"not a PDF: {path}"
    assert b"%%EOF" in data[-2048:], f"PDF has no %%EOF: {path}"
    if info["pages"] == 0:
        m = re.search(rb"/Type\s*/Pages\b(?:(?!endobj).)*?/Count\s+(\d+)", data, re.S)
        info["pages"] = int(m.group(1)) if m else 0
    box = MEDIABOX_RX.search(data)
    if box:
        info["mediabox_mm"] = [round(float(v) * MM_PER_PT, 2) for v in box.groups()]
    info["images"] = data.count(b"/Subtype /Image")
    return info


def _zip_check(path):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        bad = z.testzip()
    return names, bad


def _legacy_tokens():
    path = os.environ.get("HELMET_ATLAS_LEGACY_TOKENS")
    if not path:
        return []
    p = Path(path)
    if not p.is_file():
        return []
    return [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")]


def _mean_abs(a, b):
    return float(np.abs(a.astype("i4") - b.astype("i4")).mean())


def _pic_refs():
    """AST-scan the original composition scripts for pic(<int>) / pic("name")."""
    ids, names = set(), set()
    for script in (COMP / "融合母图.py", COMP / "非对称构图.py", COMP / "非对称映射.py"):
        tree = ast.parse(script.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "pic" and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, int):
                    ids.add(arg.value)
                elif isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    names.add(arg.value)
    return ids, names


class ProductionExtrasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="helmet_extras_test_")
        cls.tmp = Path(cls._tmp.name)
        cls.root = cls.tmp / "project"
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        for key in ("HELMET_WORKSPACE", "HELMET_ATLAS_DIR", "HELMET_MOVABLE_DIR"):
            env.pop(key, None)
        t0 = time.perf_counter()
        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(ENTRY), "--root", str(cls.root)],
            cwd=str(ROOT), env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=240)
        cls.wall = time.perf_counter() - t0
        cls.entry_stdout, cls.entry_stderr = proc.stdout, proc.stderr
        if proc.returncode != 0:
            raise AssertionError(
                "examples/production_extras.py failed with exit code %s\n--- stdout ---\n%s\n--- stderr ---\n%s"
                % (proc.returncode, proc.stdout[-5000:], proc.stderr[-6000:]))
        cls.summary = json.loads((cls.root / "production_extras_summary.json").read_text(encoding="utf-8"))
        cls.manifest = json.loads((cls.root / "extras_fixture_manifest.json").read_text(encoding="utf-8"))
        cls.shell = cls.root / SHELL_REL
        cls.series = cls.shell / "review" / "artwork_series"
        cls.deliveries = cls.series / "deliveries"
        cls.composition = cls.series / "composition_src"
        cls.merge = cls.series / "merge_workshop"
        cls.legacy = cls.series / "legacy" / "legacy_delivery"
        cls.fusion = cls.series / "legacy" / "fusion_deliveries"
        cls.movable = cls.root / "movable_data"
        cls.report = json.loads((cls.movable / "work" / "蒙版整理报告.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _env(self, kind):
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        for key in ("HELMET_WORKSPACE", "HELMET_ATLAS_DIR", "HELMET_MOVABLE_DIR"):
            env.pop(key, None)
        if kind == "atlas":
            env["HELMET_WORKSPACE"] = str(self.shell)
        elif kind == "project":
            env["HELMET_WORKSPACE"] = str(self.root)
            env["HELMET_ATLAS_DIR"] = str(self.shell)
        return env

    def _by_stage(self, stage):
        return [c for c in self.summary["commands"] if c["stage"] == stage]

    # -- 01 execution -----------------------------------------------------
    def test_01_original_scripts_really_executed(self):
        cmds = self.summary["commands"]
        self.assertEqual(len(cmds), 21, [(c["name"], c["stage"]) for c in cmds])
        self.assertEqual({c["script"] for c in cmds}, EXECUTED_SCRIPTS)
        for c in cmds:
            self.assertEqual(c["returncode"], 0, c["name"])
            self.assertGreater(c["seconds"], 0.05, c["name"])
            self.assertLess(c["seconds"], 40.0, c["name"])
            self.assertEqual(c["argv"][1:4], ["-B", "-X", "utf8"], c["name"])
            script = Path(c["argv"][4]) if c["script"] != "workflow/reference/atlas/studio.py" else ATLAS / "studio.py"
            self.assertTrue(script.is_absolute(), c["name"])
            self.assertEqual(script.resolve(), (ROOT / c["script"]).resolve(), c["name"])
            self.assertTrue(script.is_file())
            self.assertEqual(c["stderr"].strip(), "", c["name"])
        counts = {}
        for c in cmds:
            counts[c["script"]] = counts.get(c["script"], 0) + 1
        self.assertEqual(counts["workflow/reference/composition/融合母图.py"], 1)
        self.assertEqual(counts["workflow/reference/composition/非对称构图.py"], 1)
        self.assertEqual(counts["workflow/reference/atlas/出图_非对称.py"], 1)
        self.assertEqual(counts["workflow/reference/atlas/生成_五款非对称总览.py"], 1)
        self.assertEqual(counts["workflow/reference/composition/融合预览.py"], 1)
        self.assertEqual(counts["workflow/reference/atlas/融合出图.py"], 1)
        self.assertEqual(counts["workflow/reference/composition/融合核验.py"], 1)
        self.assertEqual(counts["workflow/reference/atlas/预览_版画主壳单侧连图.py"], 5)
        self.assertEqual(counts["workflow/reference/atlas/生成_五款版画帽檐套装.py"], 5)
        self.assertEqual(counts["workflow/reference/atlas/生成_五款版画总览.py"], 1)
        self.assertEqual(counts["workflow/reference/atlas/打包_五款头盔版画.py"], 1)
        self.assertEqual(counts["workflow/reference/movable/01_整理蒙版.py"], 1)
        self.assertEqual(counts["workflow/reference/atlas/studio.py"], 1)
        # scripts run from the repository; the work root has no copied .py files
        self.assertEqual(list(self.root.rglob("*.py")), [])
        # original stdout markers
        core = self._by_stage("core")[0]["stdout"]
        for i in range(1, 6):
            self.assertIn(f"0{i}_design_0{i} 完成 0{i}_design_0{i}_打样.zip", core)
        self.assertIn("完整包通过", core)
        self.assertEqual(core.count("中缝过渡 20 mm：3 对 / 6 片"), 8)
        accept = self._by_stage("fusion-acceptance")[0]["stdout"]
        self.assertEqual(accept.count("分片、镜像、透明蒙版与印刷图像数通过"), 2)
        self.assertIn("01_design_01_打样.zip 140 项校验通过", accept)
        self.assertIn("五款融合_完整交付.zip 702 项校验通过", accept)
        pack = self._by_stage("legacy-package")[0]["stdout"]
        self.assertEqual(pack.count("已验证，145 项"), 5, pack)
        self.assertIn("完整包已验证", pack)
        for c in self._by_stage("legacy-main"):
            self.assertIn("右侧主壳：12片", c["stdout"])
            self.assertIn("试稿输出：", c["stdout"])
        for c in self._by_stage("legacy-visor"):
            self.assertIn("帽檐完成", c["stdout"])
            self.assertIn(" 16 ", c["stdout"])
        masks = self._by_stage("movable-masks")[0]["stdout"]
        self.assertIn("04 element_01", masks)
        self.assertEqual(masks.count(" area="), 15)
        # env overrides recorded: atlas scripts use the shell dir, legacy/composition use project root + atlas dir
        by_name = {c["name"]: c for c in cmds}
        self.assertEqual(by_name["出图_非对称.py"]["env"], {"HELMET_WORKSPACE": "<root>/artwork_data/custom_art/shell_atlas"})
        self.assertEqual(by_name["融合母图.py 1..5"]["env"], {
            "HELMET_WORKSPACE": "<root>", "HELMET_ATLAS_DIR": "<root>/artwork_data/custom_art/shell_atlas"})
        self.assertEqual(by_name["01_整理蒙版.py"]["env"], {
            "HELMET_WORKSPACE": "<root>", "HELMET_ATLAS_DIR": "<root>/artwork_data/custom_art/shell_atlas",
            "HELMET_MOVABLE_DIR": "<root>/movable_data"})
        # PyMuPDF is not imported by any executed script
        for rel in EXTRA_SCRIPTS:
            src = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIsNone(FITZ_IMPORT_RX.search(src), f"{rel} still imports fitz")
        self.assertTrue(self.summary["checks"]["no_fitz_import"])

    # -- 02 composition ---------------------------------------------------
    def test_02_neutral_composition_sources_and_masters(self):
        ids, names = _pic_refs()
        self.assertEqual(len(ids), 25)
        self.assertEqual(names, {"主壳单侧母图5比4", "完整构图稿"})
        src_dir = self.shell / "source_art" / "neutral"
        found = {p.name for p in src_dir.glob("*.png")}
        for n in ids:
            self.assertIn(f"neutral_{n}_sample.png", found)
        self.assertEqual(len(found), 25)
        # the fixture sized the large sources to the fixed slices used by the original recipes
        for n, (w, h) in {333: (2860, 2510), 310: (2010, 1900), 342: (2030, 1700), 341: (640, 1590)}.items():
            with Image.open(src_dir / f"neutral_{n}_sample.png") as im:
                self.assertEqual(im.size, (w, h), n)
        for name in names:
            p = self.shell / "review" / f"legacy_design_neutral_{name}.png"
            self.assertTrue(p.is_file(), p)
            self.assertEqual(p.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
        # 10 merge masters, 20 final L/R masters, all 2000x1600 RGB
        comp = self.summary["composition"]
        self.assertEqual(len(comp["merge_masters"]), 10)
        self.assertEqual(len(comp["final_masters"]), 20)
        for p in "hv":
            for i in range(1, 6):
                with Image.open(self.merge / f"{p}{i}.png") as im:
                    self.assertEqual((im.size, im.mode), ((2000, 1600), "RGB"))
                self.assertTrue((self.merge / f"{p}{i}.jpg").is_file())
        for g in "hv":
            for side in "rl":
                for i in range(1, 6):
                    p = self.composition / f"{g}{side}{i}.png"
                    with Image.open(p) as im:
                        self.assertEqual((im.size, im.mode), ((2000, 1600), "RGB"))
                    self.assertGreater(p.stat().st_size, 200_000)
        # the composed masters are real procedural artwork (not blank / not identical)
        arrs = {}
        for p in ("h1", "v1", "h2", "v2"):
            with Image.open(self.merge / f"{p}.png") as im:
                arrs[p] = np.asarray(im.convert("RGB")).astype("i4")
            self.assertGreater(float(arrs[p].std()), 15.0, p)
        self.assertGreater(_mean_abs(arrs["h1"], arrs["h2"]), 5.0)
        self.assertGreater(_mean_abs(arrs["v1"], arrs["v2"]), 5.0)
        # design 01: same symmetric master copied to both sides; 02-05 independent L/R
        for g in "hv":
            self.assertEqual((self.composition / f"{g}r1.png").read_bytes(),
                             (self.composition / f"{g}l1.png").read_bytes())
            for i in range(2, 6):
                with Image.open(self.composition / f"{g}r{i}.png") as a, Image.open(self.composition / f"{g}l{i}.png") as b:
                    self.assertGreater(_mean_abs(np.asarray(a), np.asarray(b)), 5.0, f"{g}{i}")

    # -- 03 core on composed masters --------------------------------------
    def test_03_core_deliveries_consumed_composed_masters(self):
        counts = self.summary["core"]["counts"]
        self.assertEqual(counts["designs"], 5)
        self.assertEqual(counts["raw_png"], 200)
        self.assertEqual(counts["transparent_png"], 200)
        self.assertEqual(counts["pdf"], 20)
        self.assertEqual(counts["delivery_files"], 716)
        self.assertTrue(self.summary["core"]["full_zip"]["ok"])
        self.assertEqual(self.summary["core"]["full_zip"]["entries"], 710)
        self.assertEqual(len(self.summary["core"]["cutlines"]), 4)
        # the R/L master copied into each delivery is exactly the composed master
        for i in range(1, 6):
            d = self.deliveries / f"0{i}_design_0{i}"
            for g, title in (("h", "主壳"), ("v", "帽檐")):
                for side, suffix in (("r", "R"), ("l", "L")):
                    shipped = d / title / f"{suffix}侧连图母图.png"
                    self.assertEqual(shipped.read_bytes(), (self.composition / f"{g}{side}{i}.png").read_bytes(),
                                     f"{d.name}/{title}/{suffix}")
        # real pieces / PDFs from the core run on composed masters
        d2 = self.deliveries / "02_design_02"
        raw = d2 / "主壳" / "原色分片"
        with Image.open(raw / "H01R.png") as im:
            self.assertEqual(im.size, tuple(self.manifest["pieces_px"]["H01R"]))
            self.assertEqual(im.mode, "RGBA")          # seam-blended pair saved by 接缝过渡
            h01r = np.asarray(im.convert("RGBA"))
        with Image.open(raw / "H03R.png") as im:
            self.assertEqual(im.mode, "RGB")           # outside the 20 mm band -> unchanged
        with Image.open(d2 / "主壳" / "透明分片" / "H01R.png") as im:
            self.assertEqual(im.mode, "RGBA")
            self.assertEqual(im.size, tuple(self.manifest["pieces_px"]["H01R"]))
        with Image.open(self.deliveries / "01_design_01" / "主壳" / "原色分片" / "H01R.png") as im:
            self.assertEqual(im.mode, "RGB")           # 01 never blended
        # real ReportLab PDFs: MediaBox = board mm, page count, images/text operators
        for g, title, n, wh in (("H", "主壳", 24, (740, 505)), ("V", "帽檐", 16, (440, 285))):
            for suffix, kind in (("实尺寸试贴纸样", "proof"), ("印刷出血2mm", "print")):
                info = _pdf_info(d2 / title / f"{g}_{title}_{suffix}.pdf")
                self.assertEqual(info["pages"], 1)
                self.assertLess(abs(info["mediabox_mm"][2] - wh[0]), 0.2)
                self.assertLess(abs(info["mediabox_mm"][3] - wh[1]), 0.2)
                if kind == "print":
                    self.assertGreaterEqual(info["images"], n)
                else:
                    self.assertEqual(info["images"], 0)
        # asymmetric overview in deliveries
        with Image.open(self.deliveries / "五款非对称总览.jpg") as im:
            self.assertEqual((im.size, im.mode), ((1800, 2150), "RGB"))
            self.assertGreater(float(np.asarray(im).std()), 15.0)
        self.assertEqual(self.summary["asym_overview"]["path"],
                         "artwork_data/custom_art/shell_atlas/review/artwork_series/deliveries/五款非对称总览.jpg")
        self.assertGreater(self.summary["asym_overview"]["bytes"], 50000)

    # -- 04 fusion chain ---------------------------------------------------
    def test_04_fusion_previews_deliveries_and_acceptance(self):
        # 融合预览.py: checkerboard (0) + five designs; R/B/V 840x560, t 1600x540
        for m in "RBV":
            for i in range(0, 6):
                with Image.open(self.merge / f"{m}{i}.jpg") as im:
                    self.assertEqual(im.size, (840, 560), f"{m}{i}.jpg")
            with Image.open(self.merge / f"{m}g.jpg") as im:
                self.assertEqual(im.size, (800, 705), f"{m}g.jpg")
        for i in range(0, 6):
            with Image.open(self.merge / f"t{i}.jpg") as im:
                self.assertEqual(im.size, (1600, 540), f"t{i}.jpg")
        # 融合出图.py: five mirror-symmetric deliveries
        self.assertEqual(sorted(p.name for p in self.fusion.iterdir() if p.is_dir()),
                         [f"0{i}_design_0{i}" for i in range(1, 6)])
        for i in range(1, 6):
            d = self.fusion / f"0{i}_design_0{i}"
            self.assertEqual(sorted(p.name for p in d.glob("装配_*.jpg")), sorted(
                ["装配_右侧.jpg", "装配_左侧.jpg", "装配_斜俯视.jpg", "装配_顶部.jpg", "装配_帽檐.jpg"]))
            for g, title, n in (("H", "主壳", 24), ("V", "帽檐", 16)):
                f = d / title
                raw = sorted((f / "原色分片").glob("*.png"))
                trans = sorted((f / "透明分片").glob("*.png"))
                self.assertEqual(len(raw), n)
                self.assertEqual(len(trans), n)
                self.assertEqual(sorted(p.name for p in f.glob("*.pdf")),
                                 sorted([f"{g}_{title}_实尺寸试贴纸样.pdf", f"{g}_{title}_印刷出血2mm.pdf"]))
                for pdf in f.glob("*.pdf"):
                    info = _pdf_info(pdf)
                    self.assertEqual(info["pages"], 1)
                    self.assertLess(abs(info["mediabox_mm"][2] - self.manifest["boards"][g]["wh"][0]), 0.2)
                print_pdf = f / f"{g}_{title}_印刷出血2mm.pdf"
                self.assertEqual(print_pdf.read_bytes().count(b"/Subtype /Image"), n)
                self.assertTrue((f / f"{g}_{title}_分层设计.svg").is_file())
                with Image.open(f / "右侧展开核对.png") as im:
                    self.assertEqual(im.mode, "RGB")
                    # Board(layout, (2000, 1600)) fits the layout into that area
                    self.assertLessEqual(im.size[0], 2000)
                    self.assertLessEqual(im.size[1], 1600)
                    self.assertGreaterEqual(max(im.size), 900)
                # raw pieces: R master mirrored exactly to L
                for k in (("H01R", "H08R") if g == "H" else ("V01R", "V08R")):
                    kR, kL = k, k[:-1] + "L"
                    with Image.open(f / "原色分片" / f"{kR}.png") as a, Image.open(f / "原色分片" / f"{kL}.png") as b:
                        ra, rb = np.asarray(a.convert("RGB")), np.asarray(b.convert("RGB"))
                    self.assertEqual(ra.shape, rb.shape)
                    self.assertTrue(np.array_equal(ra[:, ::-1], rb), f"{d.name}/{kR} mirror")
        # 融合核验.py: check previews (Pillow fallback), catalog, zips
        for name, size in (("01H.png", (671, 458)), ("01V.png", (399, 259))):
            with Image.open(self.merge / name) as im:
                self.assertEqual(im.size, size, name)
                self.assertEqual(im.mode, "RGB")
                self.assertGreater(float(np.asarray(im).std()), 5.0)
        with Image.open(self.merge / "check.jpg") as im:
            self.assertEqual(im.size, (970, 1280))
        catalog = self.fusion / "五款融合总览.jpg"
        with Image.open(catalog) as im:
            self.assertEqual((im.size, im.mode), ((1940, 2560), "RGB"))
            self.assertGreater(float(np.asarray(im).std()), 15.0)
        self.assertTrue((self.fusion / "先读我.txt").is_file())
        names, bad = _zip_check(self.fusion / "01_design_01_打样.zip")
        self.assertIsNone(bad)
        self.assertEqual(len(names), 140)
        names, bad = _zip_check(self.fusion / "五款融合_完整交付.zip")
        self.assertIsNone(bad)
        self.assertEqual(len(names), 702)
        self.assertEqual(len(set(names)), 702)
        # the full zip is packed after the catalog: 700 delivery files + catalog + 先读我.txt
        self.assertIn("五款融合总览.jpg", names)
        self.assertIn("先读我.txt", names)
        self.assertEqual(len(names), 700 + 2)
        self.assertEqual(self.summary["fusion"]["totals"]["files"], 700)
        self.assertEqual(self.summary["fusion"]["zips"]["五款融合_完整交付.zip"]["entries"], 702)
        self.assertEqual(self.summary["fusion"]["zips"]["01_design_01_打样.zip"]["entries"], 140)

    # -- 05 legacy chain ---------------------------------------------------
    def test_05_legacy_preview_visor_overview_and_package(self):
        self.assertEqual(sorted(p.name for p in self.legacy.iterdir() if p.is_dir()),
                         [f"0{i}_legacy_design_0{i}" for i in range(1, 6)] + ["prompts"])
        for i in range(1, 6):
            style = self.legacy / f"0{i}_legacy_design_0{i}"
            main, visor = style / "主壳", style / "帽檐"
            with Image.open(main / "主壳母图_原生1280x1024.png") as im:
                self.assertEqual(im.size, (1280, 1024))
            # 预览_版画主壳单侧连图.py copies the exact 5:4 art it was given
            expected_art = (self.shell / "review" / "legacy_design_neutral_主壳单侧母图5比4.png") if i == 1 \
                else (self.root / "neutral_assets" / "main_masters" / f"main_{i}.png")
            self.assertEqual((main / "主壳单侧母图5比4.png").read_bytes(), expected_art.read_bytes())
            self.assertEqual((main / "主壳母图_原生1280x1024.png").read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            self.assertTrue((main / "主壳连图厂家核对包.zip").is_file())
            for name in ("H_主壳_分层设计.svg", "H_主壳_实尺寸试贴纸样.pdf", "H_主壳_印刷出血2mm.pdf",
                         "说明.md", "模型预览_R.jpg", "模型预览_L.jpg", "模型预览_E.jpg", "模型预览_B.jpg"):
                self.assertTrue((main / name).is_file(), f"{style.name}/主壳/{name}")
            self.assertEqual((main / "H_主壳_分层设计.svg").read_text(encoding="utf-8").count('<g id="print_H'), 24)
            # 生成_五款版画帽檐套装.py
            self.assertEqual(len(list((visor / "帽檐16片原色贴图").glob("V*.png"))), 16)
            self.assertEqual(len(list((visor / "透明分片").glob("V*.png"))), 16)
            self.assertEqual((visor / "帽檐母图.png").read_bytes(),
                             (self.root / "neutral_assets" / "visor_masters" / f"visor_{i}.png").read_bytes())
            self.assertTrue((visor / "帽檐说明.txt").is_file())
            self.assertTrue((visor / "帽檐16片_装配视角预览.jpg").is_file())
            for suffix in ("实尺寸试贴纸样", "印刷出血2mm"):
                info = _pdf_info(visor / f"V_帽檐_{suffix}.pdf")
                self.assertEqual(info["pages"], 1)
                self.assertLess(abs(info["mediabox_mm"][2] - 440.0), 0.2)
                self.assertLess(abs(info["mediabox_mm"][3] - 285.0), 0.2)
            # 打包_五款头盔版画.py: 145 entries per vendor zip, real checks
            vz = self.legacy / f"0{i}_legacy_design_0{i}_厂家套装.zip"
            names, bad = _zip_check(vz)
            self.assertIsNone(bad, vz.name)
            self.assertEqual(len(names), 145, vz.name)
            self.assertEqual(len(set(names)), 145)
            nset = set(names)
            for required in ("主壳/H_主壳_分层设计.svg", "帽檐/V_帽檐_分层设计.svg",
                             "主壳/H_主壳_实尺寸试贴纸样.pdf", "主壳/H_主壳_印刷出血2mm.pdf",
                             "帽檐/V_帽檐_实尺寸试贴纸样.pdf", "帽檐/V_帽檐_印刷出血2mm.pdf",
                             "主壳/主壳母图_原生1280x1024.png", "readme.txt", "local_generation_params.json",
                             f"prompts/0{i}_legacy_design_0{i}.txt"):
                self.assertIn(required, nset, vz.name)
            self.assertEqual(sum(1 for n in names if "主壳24片原色贴图/" in n and n.endswith(".png")), 24)
            self.assertEqual(sum(1 for n in names if "帽檐16片原色贴图/" in n and n.endswith(".png")), 16)
            self.assertEqual(sum(1 for n in names if "/透明分片/" in n and n.endswith(".png")), 40)
            with zipfile.ZipFile(vz) as z:
                self.assertEqual(z.read("主壳/H_主壳_分层设计.svg").count(b'<g id="print_H'), 24)
                self.assertEqual(z.read("帽檐/V_帽檐_分层设计.svg").count(b'<g id="print_V'), 16)
                for name, wh, n in (("主壳/H_主壳_印刷出血2mm.pdf", (740, 505), 24),
                                    ("帽檐/V_帽檐_印刷出血2mm.pdf", (440, 285), 16)):
                    data = z.read(name)
                    self.assertEqual(data.count(b"/Subtype /Image"), n, name)
                    box = MEDIABOX_RX.search(data)
                    self.assertLess(abs(float(box.group(3)) * MM_PER_PT - wh[0]), 0.2)
                    self.assertLess(abs(float(box.group(4)) * MM_PER_PT - wh[1]), 0.2)
                self.assertEqual(json.loads(z.read("local_generation_params.json"))["style"], f"design_{i:02d}")
            for forbidden in FORBIDDEN_WORDS:
                self.assertFalse(any(forbidden in n for n in names))
        # full delivery zip: 5*145 + 5 prompts + 3 root docs = 733
        full = self.legacy / "artwork_series_完整交付.zip"
        names, bad = _zip_check(full)
        self.assertIsNone(bad)
        self.assertEqual(len(names), 733)
        self.assertEqual(len(set(names)), 733)
        for i in range(1, 6):
            self.assertEqual(sum(1 for n in names if n.startswith(f"0{i}_legacy_design_0{i}/")), 145)
        self.assertEqual(sorted(n for n in names if n.startswith("prompts/")),
                         [f"prompts/0{i}_legacy_design_0{i}.txt" for i in range(1, 6)])
        for required in ("交付说明.md", "素材来源与设计方向.md", "五款版画总览.jpg"):
            self.assertIn(required, names)
        self.assertEqual(self.summary["legacy"]["full_zip"]["entries"], 733)
        self.assertEqual(self.summary["legacy"]["full_zip"]["expected_entries"], 733)
        # 生成_五款版画总览.py
        with Image.open(self.legacy / "五款版画总览.jpg") as im:
            self.assertEqual((im.size, im.mode), ((2520, 2410), "RGB"))
            self.assertGreater(float(np.asarray(im).std()), 15.0)
        self.assertEqual(self.summary["legacy"]["overview"]["bytes"], (self.legacy / "五款版画总览.jpg").stat().st_size)
        # no leftover temporary archives
        self.assertEqual(list(self.legacy.rglob("*.partial")), [])
        self.assertEqual(list(self.fusion.rglob("*.partial")), [])

    # -- 06 movable 01 -----------------------------------------------------
    def test_06_movable_01_normalises_neutral_masks(self):
        self.assertEqual(len(self.report), 15)
        self.assertEqual(self.summary["movable"]["masks"], 15)
        for i in range(1, 6):
            for j in range(1, 4):
                key = f"0{i}/element_0{j}"
                p = self.movable / "masks" / f"0{i}" / f"element_0{j}_mask.png"
                with Image.open(p) as im:
                    self.assertEqual((im.size, im.mode), ((2000, 1600), "L"))
                    arr = np.asarray(im)
                self.assertEqual(set(np.unique(arr)), {0, 255})
                area = int((arr > 0).sum())
                entry = self.report[key]
                self.assertEqual(entry["area_px"], area, key)
                self.assertEqual(entry["source_shape"], [1600, 2000], key)
                self.assertAlmostEqual(entry["coverage"], round(area / (2000 * 1600), 6), places=6)
                ys, xs = np.where(arr > 0)
                self.assertEqual(entry["bbox_xyxy_exclusive"], [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1])
                self.assertTrue(entry["source"].startswith("masks_raw/"), entry["source"])
                self.assertEqual(entry["components"][0], max(entry["components"]))
                if key not in ("04/element_01", "02/element_02"):
                    self.assertNotIn("method", entry, f"{key} should be the plain raw-mask branch")
        # design_04/element_01: SAM candidate -> largest component + internal hole fill + close
        m04 = self.report["04/element_01"]
        self.assertIn("SAM multi-point full-body candidate", m04["method"])
        self.assertIn("largest component", m04["method"])
        self.assertIn("fill internal holes", m04["method"])
        self.assertEqual(len(m04["components"]), 1)
        self.assertEqual(m04["area_px"], m04["components"][0])
        # design_02/element_02: refined *_full.png branch
        m02 = self.report["02/element_02"]
        self.assertIn("refined full mask", m02["method"])
        self.assertEqual(m02["source"], "masks_raw/02/element_02_full.png")
        qa = self.movable / "work" / "qa_images" / "design_04_element_01_mask_review.jpg"
        with Image.open(qa) as im:
            self.assertGreater(im.size[0], 500)
            self.assertGreater(im.size[1], 300)
        self.assertGreater(qa.stat().st_size, 5000)
        self.assertEqual(len(list((self.movable / "masks_raw").rglob("*.png"))), 17)   # 15 raw + 1 full + 1 candidate
        # 01_整理蒙版.py wrote nothing into the repository (HELMET_MOVABLE_DIR redirect)
        for rel in ("masks", "masks_raw", "work"):
            self.assertFalse((MOVABLE / rel).exists(), f"repository movable/{rel} was written")
        self.assertEqual(self.summary["movable"]["repair_04_01"]["components"], [m04["area_px"]])

    # -- 07 studio smoke ---------------------------------------------------
    def test_07_studio_smoke_and_script_compilation(self):
        for rel in EXTRA_SCRIPTS:
            src = (ROOT / rel).read_text(encoding="utf-8")
            compile(src, rel, "exec")
        studio_src = (ATLAS / "studio.py").read_text(encoding="utf-8")
        # optional Tk import so pure helpers stay importable on headless Python builds
        self.assertIn("except Exception:  # headless CI", studio_src)
        self.assertIn("tk=ttk=filedialog=messagebox=None", studio_src)
        self.assertIn("if __name__=='__main__':", studio_src)
        st = self.summary["studio"]
        self.assertTrue(st["imported"])
        self.assertTrue(st["crop_ok"])
        self.assertIn("gui", st)
        if st["gui"] == "ok":
            self.assertTrue(st.get("tk_available"))
            self.assertGreater(st["gui_seconds"], 0.0)
            self.assertLess(st["gui_seconds"], 30.0)
        else:
            self.assertTrue(st["gui"].startswith("skipped:"), st["gui"])
            self.assertTrue(any(k in st["gui"] for k in ("tkinter unavailable", "TclError", "display", "no display")),
                            st["gui"])
        self.assertEqual(self.summary["checks"]["studio_gui"], st["gui"])
        self.assertTrue(self.summary["checks"]["studio_import_crop"])
        # the smoke never enters the blocking mainloop; it destroys the Tk root
        self.assertIn("root.destroy()", (ENTRY).read_text(encoding="utf-8"))
        self.assertNotIn("studio.main", (ENTRY).read_text(encoding="utf-8"))
        # GUI entry point remains guarded by __main__
        main_idx = studio_src.rindex("if __name__=='__main__':")
        self.assertIn("tk.Tk()", studio_src[main_idx:])
        self.assertEqual(studio_src[:main_idx].count("root.mainloop()"), 0)

    # -- 08 font fallback --------------------------------------------------
    def test_08_overview_font_fallback_without_system_cjk_fonts(self):
        empty = self.tmp / "no_fonts"
        empty.mkdir(exist_ok=True)
        targets = [
            (ATLAS / "生成_五款非对称总览.py", self._env("atlas"), self.deliveries / "五款非对称总览.jpg", (1800, 2150)),
            (ATLAS / "生成_五款版画总览.py", self._env("project"), self.legacy / "五款版画总览.jpg", (2520, 2410)),
        ]
        for script, env, out, size in targets:
            self.assertTrue(out.is_file(), out)
            original = out.read_bytes()
            env2 = dict(env)
            env2["WINDIR"] = str(empty)             # simulate a machine without msyh/simhei/Noto
            proc = subprocess.run([sys.executable, "-B", "-X", "utf8", str(script)], cwd=str(ROOT), env=env2,
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
            try:
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                data = out.read_bytes()
                self.assertTrue(data.startswith(b"\xff\xd8\xff"), script.name)
                with Image.open(out) as im:
                    self.assertEqual((im.size, im.mode), (size, "RGB"))
                    self.assertGreater(float(np.asarray(im).std()), 10.0)
                self.assertGreater(len(data), 30000, script.name)
            finally:
                out.write_bytes(original)          # restore the main-run overview for other checks
        # the fallback is not allowed to download or bundle a font
        for rel in ("workflow/reference/atlas/生成_五款非对称总览.py", "workflow/reference/atlas/生成_五款版画总览.py",
                    "workflow/reference/composition/融合核验.py"):
            src = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("ImageFont.load_default", src)

    # -- 09 neutral / no legacy tokens -------------------------------------
    def test_09_no_legacy_tokens_or_private_paths(self):
        tokens = _legacy_tokens()
        for src in NEW_SOURCES:
            text = src.read_text(encoding="utf-8")
            self.assertIsNone(DRIVE_PATH_RX.search(text), f"{src.name}: drive path in new source")
            for tok in tokens:
                self.assertNotIn(tok, text, f"{src.name}: legacy token in new source")
        # edited reference scripts: no drive paths except the generic Windows system-font location
        for rel in sorted(EXTRA_SCRIPTS):
            text = (ROOT / rel).read_text(encoding="utf-8")
            stripped = re.sub(r"C:[/\\]Windows", "<win>", text)
            self.assertIsNone(DRIVE_PATH_RX.search(stripped), f"{rel}: absolute drive path")
            for tok in tokens:
                self.assertNotIn(tok, text, f"{rel}: legacy token in reference script")
        forbidden = [str(ROOT), str(ROOT).replace("\\", "/"), str(self.root), str(self.root).replace("\\", "/"),
                     "HELMET_WORKSPACE", "AppData", "USERPROFILE", "/Users/", "/home/", "file://"]
        text_files = []
        for base in (self.legacy, self.fusion, self.movable / "work"):
            for p in base.rglob("*"):
                if p.is_file() and p.suffix.lower() in {".txt", ".md", ".json", ".csv", ".svg", ".dxf"}:
                    text_files.append(p)
        self.assertGreater(len(text_files), 40)
        for p in text_files:
            text = p.read_text(encoding="utf-8", errors="replace")
            rel = p.relative_to(self.root).as_posix()
            self.assertIsNone(DRIVE_PATH_RX.search(text), f"{rel}: drive path")
            self.assertIsNone(UNC_PATH_RX.search(text), f"{rel}: UNC path")
            for bad in forbidden:
                self.assertNotIn(bad, text, f"{rel}: leaked {bad!r}")
            for tok in tokens:
                self.assertNotIn(tok, text, f"{rel}: legacy token {tok!r}")
        # zip entry names: relative, unique, no legacy tokens / experiment markers
        zips = list(self.legacy.glob("*.zip")) + list(self.fusion.glob("*.zip"))
        self.assertEqual(len(zips), 8)      # 5 legacy vendor + 1 legacy full + 1 fusion single + 1 fusion full
        for zp in zips:
            names, bad = _zip_check(zp)
            self.assertIsNone(bad, zp.name)
            for n in names:
                self.assertNotIn("..", n)
                self.assertFalse(Path(n).is_absolute())
                self.assertIsNone(DRIVE_PATH_RX.search(n), f"{zp.name}:{n}")
                for tok in tokens:
                    self.assertNotIn(tok, n)
                for word in FORBIDDEN_WORDS:
                    self.assertNotIn(word, n)
        # no private prompt content: prompt placeholders are neutral and short
        prompts = list((self.legacy / "prompts").glob("*.txt"))
        self.assertEqual(len(prompts), 5)
        for p in prompts:
            self.assertIn("Neutral procedural fixture prompt placeholder", p.read_text(encoding="utf-8"))
        # the copied sources and masters under the work root are all neutral PNG/JPG/JSON/text
        self.assertEqual(list(self.root.rglob("*.py")), [])
        self.assertEqual([p for p in self.root.rglob("*.partial")], [])
        # the fixture manifest itself contains only procedural metadata (no old tokens)
        raw = (self.root / "extras_fixture_manifest.json").read_text(encoding="utf-8")
        for tok in tokens:
            self.assertNotIn(tok, raw)

    # -- 10 runtime --------------------------------------------------------
    def test_10_runtime_budget(self):
        t = self.summary["timings_seconds"]
        self.assertLess(t["total"], 90.0, t)
        self.assertLess(self.wall, 90.0, f"entry wall {self.wall:.1f}s")
        self.assertLess(t["fixture"], 20.0, t)
        self.assertLess(t["composition"], 25.0, t)
        self.assertLess(t["core"], 30.0, t)
        self.assertLess(t["fusion"], 25.0, t)
        self.assertLess(t["legacy"], 35.0, t)
        self.assertLess(t["movable"], 15.0, t)
        self.assertLessEqual(sum(v for k, v in t.items() if k != "total"), t["total"] + 0.5)
        checks = self.summary["checks"]
        self.assertTrue(checks["commands_all_zero"])
        self.assertEqual(checks["commands"], 21)
        self.assertEqual(checks["composition_masters"], 20)
        self.assertEqual(checks["core_delivery_files"], 716)
        self.assertEqual(checks["core_raw_png"], 200)
        self.assertEqual(checks["core_pdf"], 20)
        self.assertEqual(checks["fusion_deliveries"], 5)
        self.assertEqual(checks["fusion_full_zip"], 702)
        self.assertEqual(checks["legacy_vendor_zips"], 5)
        self.assertEqual(checks["legacy_full_zip"], 733)
        self.assertEqual(checks["movable_masks"], 15)
        self.assertTrue(checks["studio_import_crop"])
        self.assertTrue(checks["no_fitz_import"])
        self.assertIsNone(checks["asym_mapping"])
        self.assertIsNone(self.summary["asym_mapping"])
    # -- 11 optional asymmetric mapping (design 1, added outside the entry) --
    def test_11_asymmetric_mapping_design_01(self):
        script = COMP / "非对称映射.py"
        proc = subprocess.run([sys.executable, "-B", "-X", "utf8", str(script), "1"], cwd=str(ROOT),
                              env=self._env("project"), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        for m in "RLEBV":
            p = self.composition / f"{m}1.jpg"
            self.assertTrue(p.is_file(), p)
            with Image.open(p) as im:
                self.assertEqual((im.size, im.mode), ((840, 560), "RGB"), p.name)
            self.assertGreater(p.stat().st_size, 10000)
        with Image.open(self.composition / "t1.jpg") as im:
            self.assertEqual(im.size, (1660, 510))
        # i=1 does not use the base-colour map; the four painted designs were exercised manually
        # via `--with-mapping` (see the task report) because they add ~8 s to the entry run.


if __name__ == "__main__":
    unittest.main()
