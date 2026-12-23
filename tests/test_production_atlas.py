# -*- coding: utf-8 -*-
"""Production test for the reference atlas chain on a neutral, redistributable fixture.

The test drives ``examples/production_atlas.py`` in a subprocess, which in turn
runs the **original** reference entry script ``workflow/reference/atlas/出图_非对称.py``
(and through it ``export.py`` / ``groupmap.py`` / ``previewmap.py`` / ``接缝过渡.py``)
on a freshly generated neutral workspace, then exercises ``batchsave.py`` and
``subset.py``.  Everything happens under a temporary directory outside the
repository.

What is verified here (not just "files exist"):

* the original scripts really executed from the repository (argv, exit code,
  stdout of all five designs, no copied scripts in the work dir);
* 24 H + 16 V raw/alpha pieces per design at the spec pixel sizes, with the
  transparent pieces produced from the original alpha-mask code path;
* real SVG cut lines, AC1015 mm DXF polylines, ReportLab PDFs (page count,
  MediaBox, embedded images, decompressed drawing/text operators), assembly
  previews painted from the rendered pieces, per-design and full zips;
* the C1 seam blend is reproduced from the pre-seam render of the original
  ``Painter`` + the original ``接缝过渡.apply_to_art``: designs 01 stay
  byte-identical, designs 02-05 match the closed-form blend, pixels outside
  the 20 mm band stay byte-identical, and at the seam the independent left /
  right artwork is replaced by matching averages;
* the portable ReportLab CID font fallback works when no system CJK font is
  available (simulated through an empty ``WINDIR``);
* outputs contain only the neutral workspace layout and no absolute/private
  paths.  If the environment variable ``HELMET_ATLAS_LEGACY_TOKENS`` points to
  a newline-separated deny list (kept outside the public tree), those tokens
  are additionally asserted absent from outputs and from the new sources.
"""

from __future__ import annotations

import importlib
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
ENTRY = ROOT / "examples" / "production_atlas.py"
FIXTURE = ROOT / "examples" / "production" / "atlas_fixture.py"
ATLAS = ROOT / "workflow" / "reference" / "atlas"
CORE = ATLAS / "出图_非对称.py"
NEW_SOURCES = (ENTRY, FIXTURE, Path(__file__).resolve())

DESIGN_DIR = {i: f"{i:02d}_design_{i:02d}" for i in range(1, 6)}
TITLE = {"H": "主壳", "V": "帽檐"}
N_PIECES = {"H": 24, "V": 16}
N_PAIRS = {"H": 12, "V": 8}
PREVIEW_NAMES = ["装配_右侧.jpg", "装配_左侧.jpg", "装配_斜俯视.jpg", "装配_顶部.jpg", "装配_帽檐.jpg"]
PREVIEW_VIEWS = {"装配_右侧.jpg": "R", "装配_左侧.jpg": "L", "装配_斜俯视.jpg": "E",
                 "装配_顶部.jpg": "B", "装配_帽檐.jpg": "V"}

PAGE_RX = re.compile(rb"/Type\s*/Page\b")
MEDIABOX_RX = re.compile(rb"/MediaBox\s*\[\s*([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)\s*\]")
DRIVE_PATH_RX = re.compile(r"(?<![A-Za-z0-9+.-])[A-Za-z]:[\\/]")
UNC_PATH_RX = re.compile(r"\\\\[A-Za-z0-9_.-]+\\[A-Za-z0-9_.$-]+")
MM_PER_PT = 25.4 / 72.0


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def _pdf_page_count(data):
    n = len(PAGE_RX.findall(data))
    if n:
        return n
    m = re.search(rb"/Type\s*/Pages\b(?:(?!endobj).)*?/Count\s+(\d+)", data, re.S)
    return int(m.group(1)) if m else 0


def _pdf_streams(data):
    """Yield every Flate-compressed stream payload that can be inflated."""
    for m in re.finditer(rb"(?<!end)stream\r?\n", data):
        start = m.end()
        end = data.find(b"endstream", start)
        if end < 0:
            continue
        raw = data[start:end]
        try:
            yield zlib.decompressobj().decompress(raw)
        except zlib.error:
            continue


def _pdf_page_content(data):
    """Return the page content stream (the one starting with the initial cm)."""
    for d in _pdf_streams(data):
        if d.startswith(b"1 0 0 1 0 0 cm"):
            return d
    return None


def _zip_info(path):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        bad = z.testzip()
    return names, bad


def _legacy_tokens():
    """Optional out-of-band deny list (never stored in the public tree)."""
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


# ---------------------------------------------------------------------------
# tests
# ---------------------------------------------------------------------------
class ProductionAtlasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="helmet_atlas_test_")
        cls.tmp = Path(cls._tmp.name)
        cls.work = cls.tmp / "work"
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        t0 = time.perf_counter()
        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(ENTRY), "--work", str(cls.work)],
            cwd=str(ROOT), env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=240)
        cls.wall = time.perf_counter() - t0
        cls.stdout, cls.stderr = proc.stdout, proc.stderr
        if proc.returncode != 0:
            raise AssertionError(
                "examples/production_atlas.py failed with exit code %s\n--- stdout ---\n%s\n--- stderr ---\n%s"
                % (proc.returncode, proc.stdout[-4000:], proc.stderr[-4000:]))
        cls.summary = json.loads((cls.work / "production_atlas_summary.json").read_text(encoding="utf-8"))
        cls.manifest = json.loads((cls.work / "fixture_manifest.json").read_text(encoding="utf-8"))
        cls.spec = json.loads((cls.work / "atlas_specs.json").read_text(encoding="utf-8"))
        cls.deliveries = cls.work / "review" / "artwork_series" / "deliveries"
        cls._old_ws = os.environ.get("HELMET_WORKSPACE")
        cls._mods = None
        cls._cv2 = None

    @classmethod
    def tearDownClass(cls):
        if cls._old_ws is None:
            os.environ.pop("HELMET_WORKSPACE", None)
        else:
            os.environ["HELMET_WORKSPACE"] = cls._old_ws
        if str(ATLAS) in sys.path:
            sys.path.remove(str(ATLAS))
        for name in ("export", "groupmap", "previewmap", "batchsave", "subset", "接缝过渡"):
            sys.modules.pop(name, None)
        cls._tmp.cleanup()

    # -- helpers ---------------------------------------------------------
    def _design_dir(self, i):
        return self.deliveries / DESIGN_DIR[i]

    def _raw_path(self, i, g, k):
        return self._design_dir(i) / TITLE[g] / "原色分片" / (k + ".png")

    def _load_raw(self, i, g, k):
        p = self._raw_path(i, g, k)
        with Image.open(p) as im:
            mode = im.mode
            arr = np.asarray(im.convert("RGBA"))
        return mode, arr

    def _load_original(self):
        """Import the original atlas modules against the finished fixture."""
        if self._mods is not None:
            return self._mods
        os.environ["HELMET_WORKSPACE"] = str(self.work)
        if str(ATLAS) not in sys.path:
            sys.path.insert(0, str(ATLAS))
        sys.dont_write_bytecode = True
        mods = {name: importlib.import_module(name)
                for name in ("export", "groupmap", "previewmap", "batchsave", "subset", "接缝过渡")}
        import cv2
        self._cv2 = cv2
        self._mods = mods
        return mods

    def _pre_art(self, mods, design):
        """Re-render one design exactly as 出图_非对称.side_pieces does, before seam."""
        export, groupmap = mods["export"], mods["groupmap"]
        art = {}
        for g in ("H", "V"):
            for side in ("R", "L"):
                keys = [k for k in export.pieces if k.startswith(g) and k.endswith(side)]
                src = (self.work / "review" / "artwork_series" / "composition_src"
                       / f"{g.lower()}{side.lower()}{design}.png")
                with Image.open(src) as src_im:
                    im = src_im.convert("RGB")
                layout = groupmap.Layout(keys, mode="auto")
                painter = groupmap.Painter(layout, im)
                for k in keys:
                    art[k] = np.asarray(painter.render(k).convert("RGBA"))
        return art

    # -- 01 entry / original execution -----------------------------------
    def test_01_original_scripts_really_executed(self):
        self.assertEqual(len(self.summary["commands"]), 1)
        cmd = self.summary["commands"][0]
        self.assertEqual(cmd["name"], "出图_非对称.py")
        self.assertEqual(cmd["returncode"], 0)
        self.assertEqual(cmd["script"], "workflow/reference/atlas/出图_非对称.py")
        self.assertEqual(Path(cmd["argv"][-1]).resolve(), CORE.resolve())
        self.assertTrue(CORE.is_file())
        self.assertEqual(cmd["env"]["HELMET_WORKSPACE"], "<work>")
        self.assertGreater(cmd["seconds"], 0.1)
        self.assertLess(cmd["seconds"], 90.0)
        self.assertEqual(cmd["stderr"].strip(), "")
        # The original entry script printed the per-design completion after its own
        # validate()/package() ran, and the final all-design bundle.
        out = cmd["stdout"]
        for i in range(1, 6):
            self.assertIn(f"{DESIGN_DIR[i]} 完成 {DESIGN_DIR[i]}_打样.zip", out)
        self.assertIn("完整包通过", out)
        self.assertTrue(out.rstrip().endswith("五款非对称版画_完整交付.zip"))
        # C1 seam only for 02-05 (H and V): 4 designs x 2 parts = 8 log lines, 3 pairs/6 pieces.
        seam_lines = [ln for ln in out.splitlines() if "中缝过渡" in ln]
        self.assertEqual(len(seam_lines), 8, seam_lines)
        self.assertTrue(all("20 mm：3 对 / 6 片" in ln for ln in seam_lines), seam_lines)
        first_seam = out.index("中缝过渡")
        self.assertLess(out.index("01_design_01 完成"), first_seam)
        self.assertGreater(out.index("02_design_02 完成"), first_seam)
        # The scripts are executed from the repository, not copied into the work dir.
        self.assertEqual(list(self.work.rglob("*.py")), [])
        # The original entry script no longer imports PyMuPDF (AGPL, not in requirements).
        core_src = CORE.read_text(encoding="utf-8")
        self.assertNotIn("import fitz", core_src)
        self.assertNotIn("PyMuPDF", core_src)
        self.assertIn("def pdf_pages", core_src)
        for marker in ("from export import", "from groupmap import", "import previewmap", "import 接缝过渡 as seam"):
            self.assertIn(marker, core_src)
        # Extras recorded in the JSON summary were produced by the original modules.
        ex = self.summary["extras"]
        self.assertIsNotNone(ex)
        self.assertEqual(ex["batchsave"]["script"], "workflow/reference/atlas/batchsave.py")
        self.assertEqual(ex["subset_selected"]["script"], "workflow/reference/atlas/subset.py::selected")
        self.assertIn("subset.py::template", ex["subset_template"]["script"])

    def test_02_fixture_is_neutral_and_complete(self):
        spec, manifest = self.spec, self.manifest
        self.assertEqual(spec["unit"], "mm")
        self.assertEqual(spec["pad"], 2)
        self.assertEqual(spec["dpi"], 120)
        expected_keys = ([f"H{j:02d}{s}" for j in range(1, 13) for s in "RL"]
                         + [f"V{j:02d}{s}" for j in range(1, 9) for s in "RL"])
        self.assertEqual(set(spec["pieces"]), set(expected_keys))
        self.assertEqual(len(spec["pieces"]), 40)
        self.assertEqual(set(spec["boards"]), {"H", "V"})
        # every piece: padded canvas, inset ordering bleed < outline < safety in mm,
        # px = round((wh + 2*pad) * dpi / 25.4), neutral name/pattern only.
        for k, m in spec["pieces"].items():
            w, h = m["wh"]
            self.assertGreater(w, 10)
            self.assertGreater(h, 10)
            self.assertEqual(m["code"], k)
            self.assertEqual(m["px"], [round((w + 2 * spec["pad"]) * spec["dpi"] / 25.4),
                                       round((h + 2 * spec["pad"]) * spec["dpi"] / 25.4)])
            span = w + 2 * spec["pad"], h + 2 * spec["pad"]
            for kind in ("bleed", "outline", "safety"):
                pts = np.asarray(m[kind], float)
                self.assertGreaterEqual(len(pts), 20, (k, kind))
                self.assertGreaterEqual(pts[:, 0].min(), 0.0)
                self.assertGreaterEqual(pts[:, 1].min(), 0.0)
                self.assertLessEqual(pts[:, 0].max(), span[0])
                self.assertLessEqual(pts[:, 1].max(), span[1])
            bb = {kind: (min(p[0] for p in m[kind]), min(p[1] for p in m[kind]),
                         max(p[0] for p in m[kind]), max(p[1] for p in m[kind]))
                  for kind in ("bleed", "outline", "safety")}
            self.assertLess(bb["bleed"][0], bb["outline"][0])
            self.assertLess(bb["bleed"][1], bb["outline"][1])
            self.assertLess(bb["outline"][0], bb["safety"][0])
            self.assertLess(bb["outline"][1], bb["safety"][1])
            self.assertGreater(m["flat_area"], 100.0)
            self.assertGreater(m["perim"], 40.0)
            self.assertGreater(m["anchor"][0], 0.0)
            self.assertIn("中性", m["name"])
            self.assertEqual(m["pattern"], "中性渐变")
        # boards: all 40 pieces placed once each, footprints inside the board.
        seen = []
        for g, b in spec["boards"].items():
            self.assertEqual(b["title"], TITLE[g])
            self.assertEqual(len(b["slots"]), N_PIECES[g])
            for k, x, y, a in b["slots"]:
                self.assertIn(k, spec["pieces"])
                self.assertEqual(a, 0)
                w, h = spec["pieces"][k]["wh"]
                self.assertGreaterEqual(x, 0.0)
                self.assertGreaterEqual(y, 0.0)
                self.assertLessEqual(x + w + 2 * spec["pad"], b["wh"][0] + 1e-6, k)
                self.assertLessEqual(y + h + 2 * spec["pad"], b["wh"][1] + 1e-6, k)
                seen.append(k)
        self.assertEqual(sorted(seen), sorted(expected_keys))
        # 20 masters: design 01 left = mirror(right) exactly; 02-05 independent warm/cool.
        comp = self.work / "review" / "artwork_series" / "composition_src"
        for g in ("h", "v"):
            with Image.open(comp / f"{g}r1.png") as im:
                r1 = np.asarray(im.convert("RGB"))
                self.assertEqual(im.size, (1280, 800))
            with Image.open(comp / f"{g}l1.png") as im:
                l1 = np.asarray(im.convert("RGB"))
            self.assertTrue(np.array_equal(l1, r1[:, ::-1]), f"design 01 {g} left master is not the mirror")
            for i in range(2, 6):
                with Image.open(comp / f"{g}r{i}.png") as im:
                    ri = np.asarray(im.convert("RGB"))
                with Image.open(comp / f"{g}l{i}.png") as im:
                    li = np.asarray(im.convert("RGB"))
                self.assertGreater(_mean_abs(ri, li[:, ::-1]), 20.0, f"design {i:02d} {g}: masters not independent")
        # preview tags cover every rendered piece in the views the entry script uses.
        pv = self.work / "预览数据"
        all_keys = set(expected_keys)
        covered = set()
        for view in "RLEBV":
            with Image.open(pv / f"{view}.jpg") as im:
                self.assertEqual(im.size, (840, 560))
                self.assertEqual(im.mode, "RGB")
            with np.load(pv / f"{view}.npz", allow_pickle=False) as f:
                tags = {k: f[k] for k in f.files}
            self.assertTrue(tags)
            for k, arr in tags.items():
                self.assertEqual(arr.dtype, np.uint16)
                self.assertEqual(arr.shape[1], 4)
                self.assertTrue(np.all(arr[:, 0] < 840) and np.all(arr[:, 1] < 560))
                covered.add(k)
            if view == "R":
                self.assertEqual(set(tags), {k for k in expected_keys if k[0] == "H" and k[-1] == "R"}
                                 | {k for k in expected_keys if k[0] == "V" and k[-1] == "R"})
            if view == "L":
                self.assertEqual(set(tags), {k for k in expected_keys if k[0] == "H" and k[-1] == "L"}
                                 | {k for k in expected_keys if k[0] == "V" and k[-1] == "L"})
            if view in ("E", "B"):
                self.assertEqual(set(tags), {k for k in expected_keys if k[0] == "H"})
            if view == "V":
                self.assertEqual(set(tags), {k for k in expected_keys if k[0] == "V"})
        self.assertEqual(covered, all_keys)
        # fixture geometry: the seam band really intersects some (and only some) pairs
        self.assertEqual(manifest["seam_expected_blended_pairs"]["H"], ["H01", "H02", "H07"])
        self.assertEqual(manifest["seam_expected_blended_pairs"]["V"], ["V01", "V02", "V05"])
        # 40 alpha masks + 40 neutral textures + 20 grids exist
        self.assertEqual(len(list((self.work / "templates").glob("*_蒙版.png"))), 40)
        self.assertEqual(len(list((self.work / "贴图").glob("*.png"))), 40)
        self.assertEqual(len(list((self.work / "连图数据").glob("*.npz"))), 20)

    # -- 03 raster pieces -------------------------------------------------
    def test_03_piece_pngs_match_spec_and_masks(self):
        spec = self.spec
        blended_pairs = self.manifest["seam_expected_blended_pairs"]
        for i in range(1, 6):
            d = self._design_dir(i)
            for g in ("H", "V"):
                keys = sorted(k for k in spec["pieces"] if k.startswith(g))
                raw_dir = d / TITLE[g] / "原色分片"
                trans_dir = d / TITLE[g] / "透明分片"
                self.assertEqual({p.name for p in raw_dir.glob("*.png")}, {k + ".png" for k in keys})
                self.assertEqual({p.name for p in trans_dir.glob("*.png")}, {k + ".png" for k in keys})
                self.assertEqual(len(keys), N_PIECES[g])
                blended_keys = {base + side for base in blended_pairs[g] for side in "RL"}
                for k in keys:
                    px = tuple(spec["pieces"][k]["px"])
                    with Image.open(raw_dir / (k + ".png")) as im:
                        self.assertEqual(im.size, px, k)
                        self.assertAlmostEqual(im.info["dpi"][0], spec["dpi"], delta=0.1)
                        raw_mode = im.mode
                        raw = np.asarray(im.convert("RGBA"))
                    # Original code: pre-seam renders are RGB; seam.save_changed writes the
                    # blended pairs as RGBA.  Design 01 is never blended.
                    expected_mode = "RGBA" if (i != 1 and k in blended_keys) else "RGB"
                    self.assertEqual(raw_mode, expected_mode, (i, k))
                    self.assertTrue(np.all(raw[..., 3] == 255))
                    with Image.open(trans_dir / (k + ".png")) as im:
                        self.assertEqual(im.mode, "RGBA", k)
                        self.assertEqual(im.size, px, k)
                        self.assertAlmostEqual(im.info["dpi"][0], spec["dpi"], delta=0.1)
                        trans = np.asarray(im)
                    with Image.open(self.work / "templates" / (k + "_蒙版.png")) as im:
                        mask = np.asarray(im.convert("L"))
                    self.assertEqual(mask.shape, (px[1], px[0]))
                    self.assertTrue(set(np.unique(mask)) <= {0, 255}, k)
                    # transparent piece = raw RGB with alpha = 255 * mask (export.clip_pngs)
                    self.assertTrue(np.array_equal(trans[..., 3], mask), k)
                    self.assertTrue(np.array_equal(trans[..., :3], raw[..., :3]), k)
                    opaque = int((mask > 0).sum())
                    self.assertGreater(opaque, 0.45 * mask.size, k)
                    self.assertLess(opaque, 0.99 * mask.size, k)

    # -- 04 vectors --------------------------------------------------------
    def test_04_vectors_svg_dxf_are_real(self):
        spec = self.spec
        for i in range(1, 6):
            d = self._design_dir(i)
            for g in ("H", "V"):
                n = N_PIECES[g]
                keys = [k for k in spec["pieces"] if k.startswith(g)]
                f = d / TITLE[g]
                board = spec["boards"][g]
                W, H = board["wh"]
                slots = {k: (x, y) for k, x, y, _a in board["slots"]}
                # board cut SVG
                svg = (f / f"{g}_{TITLE[g]}_刀线.svg").read_text(encoding="utf-8")
                self.assertIn('<g id="CutContour" fill="none" stroke="#ff00ff"', svg)
                self.assertIn(f'width="{W:.5f}mm" height="{H:.5f}mm" viewBox="0 0 {W:.5f} {H:.5f}"', svg)
                ids = re.findall(r'<path id="([HV]\d\d[RL])" d="M', svg)
                self.assertEqual(sorted(ids), sorted(keys))
                self.assertEqual(len(ids), n)
                # per-piece cut SVG: outline mm coordinates, same polygon as the spec
                for k in keys:
                    s = (f / "刀线" / (k + ".svg")).read_text(encoding="utf-8")
                    m = spec["pieces"][k]
                    self.assertIn(f'width="{m["wh"][0]:.5f}mm" height="{m["wh"][1]:.5f}mm"', s)
                    pairs = re.findall(r"(-?[\d.]+),(-?[\d.]+)", s.split('d="M', 1)[1].split('"', 1)[0])
                    self.assertEqual(len(pairs), len(m["outline"]), k)
                    first = (float(pairs[0][0]), float(pairs[0][1]))
                    self.assertAlmostEqual(first[0], m["outline"][0][0], places=4)
                    self.assertAlmostEqual(first[1], m["outline"][0][1], places=4)
                    pts = np.asarray(pairs, float)
                    self.assertGreaterEqual(pts[:, 0].min(), 0.0)
                    self.assertGreaterEqual(pts[:, 1].min(), 0.0)
                    self.assertLessEqual(pts[:, 0].max(), m["wh"][0])
                    self.assertLessEqual(pts[:, 1].max(), m["wh"][1])
                # board cut DXF: AC1015, mm ($INSUNITS=4), one closed LWPOLYLINE per piece,
                # layer = piece code, coordinates = slot + outline with Y flipped.
                dxf = (f / f"{g}_{TITLE[g]}_刀线.dxf").read_text(encoding="ascii")
                lines = dxf.split("\n")
                self.assertEqual(lines[:4], ["0", "SECTION", "2", "HEADER"])
                self.assertEqual(dxf.count("LWPOLYLINE"), n)
                self.assertIn("$INSUNITS\n70\n4\n", dxf)
                self.assertIn("$ACADVER\n1\nAC1015\n", dxf)
                self.assertTrue(dxf.rstrip().endswith("EOF"))
                blocks = dxf.split("0\nLWPOLYLINE\n")[1:]
                self.assertEqual(len(blocks), n)
                layers = set()
                for block in blocks:
                    b = block.split("0\nENDSEC")[0]
                    layer = re.search(r"\n8\n([^\n]+)\n", b).group(1)
                    layers.add(layer)
                    self.assertIn(layer, slots)
                    closed = re.search(r"70\n(\d+)\n", b).group(1)
                    self.assertEqual(closed, "1")
                    count = int(re.search(r"90\n(\d+)\n", b).group(1))
                    xs = [float(v) for v in re.findall(r"\n10\n(-?[\d.]+)\n", b)]
                    ys = [float(v) for v in re.findall(r"\n20\n(-?[\d.]+)\n", b)]
                    self.assertEqual(count, len(xs))
                    self.assertEqual(count, len(ys))
                    m = spec["pieces"][layer]
                    self.assertEqual(count, len(m["outline"]))
                    sx, sy = slots[layer]
                    self.assertAlmostEqual(xs[0], sx + m["outline"][0][0], places=3)
                    self.assertAlmostEqual(ys[0], H - (sy + m["outline"][0][1]), places=3)
                    self.assertGreaterEqual(min(xs), 0.0)
                    self.assertLessEqual(max(xs), W)
                    self.assertGreaterEqual(min(ys), 0.0)
                    self.assertLessEqual(max(ys), H)
                self.assertEqual(layers, set(keys))
                # layered design SVG: one clipped embedded artwork per piece, 5 layers
                design_svg = (f / f"{g}_{TITLE[g]}_分层设计.svg").read_text(encoding="utf-8")
                self.assertEqual(design_svg.count('<g id="print_'), n)
                self.assertEqual(design_svg.count("<clipPath id=\"clip_"), n)
                self.assertEqual(design_svg.count("<image id=\"art_"), n)
                for layer in ("Artwork", "Bleed", "Safe", "CutContour", "Labels"):
                    self.assertIn(f'<g id="{layer}" inkscape:groupmode="layer"', design_svg)
                # source PNGs are really embedded (base64 payload longer than the raw file * 4/3)
                k0 = keys[0]
                raw_bytes = (f / "原色分片" / (k0 + ".png")).read_bytes()
                import base64
                self.assertIn(base64.b64encode(raw_bytes).decode("ascii"), design_svg)

    # -- 05 PDFs -----------------------------------------------------------
    def test_05_pdfs_are_real_reportlab_output(self):
        spec = self.spec
        total = 0
        for i in range(1, 6):
            d = self._design_dir(i)
            for g in ("H", "V"):
                n = N_PIECES[g]
                f = d / TITLE[g]
                W, H = spec["boards"][g]["wh"]
                expect_mm = (W * 72.0 / 25.4, H * 72.0 / 25.4)
                test_pdf = f / f"{g}_{TITLE[g]}_实尺寸试贴纸样.pdf"
                print_pdf = f / f"{g}_{TITLE[g]}_印刷出血2mm.pdf"
                self.assertTrue(test_pdf.is_file() and print_pdf.is_file())
                for path, kind in ((test_pdf, "proof"), (print_pdf, "print")):
                    total += 1
                    data = path.read_bytes()
                    self.assertTrue(data.startswith(b"%PDF-1."), path.name)
                    self.assertIn(b"%%EOF", data[-2048:], path.name)
                    self.assertEqual(_pdf_page_count(data), 1, path.name)
                    box = MEDIABOX_RX.search(data)
                    self.assertIsNotNone(box)
                    got = [float(v) for v in box.groups()]
                    self.assertAlmostEqual(got[2], expect_mm[0], delta=0.2, msg=path.name)
                    self.assertAlmostEqual(got[3], expect_mm[1], delta=0.2, msg=path.name)
                    self.assertGreater(len(data), 20000, path.name)
                    content = _pdf_page_content(data)
                    self.assertIsNotNone(content, path.name)
                    self.assertGreaterEqual(int(content.count(b" m")), n, path.name)
                    self.assertGreater(int(content.count(b" l")), 10 * n, path.name)
                    if kind == "proof":
                        # vector paper proof: text + cut paths, no embedded raster
                        self.assertEqual(int(data.count(b"/Subtype /Image")), 0, path.name)
                        self.assertGreaterEqual(int(content.count(b" Tj")), 15, path.name)
                        self.assertEqual(int(content.count(b" Do")), 0, path.name)
                        self.assertGreater(int(data.count(b"/Type /Font")), 0, path.name)
                    else:
                        # print sheet: one clipped image draw per piece, text drawn as paths
                        self.assertGreaterEqual(int(data.count(b"/Subtype /Image")), n, path.name)
                        self.assertEqual(int(content.count(b" Do")), n, path.name)
                        self.assertEqual(int(content.count(b" Tj")), 0, path.name)
                        self.assertGreater(len(data), len(test_pdf.read_bytes()), path.name)
        self.assertEqual(total, 20)
        self.assertEqual(self.summary["artifacts"]["counts"]["pdf"], 20)
        self.assertTrue(all(p["pages"] == 1 for p in self.summary["artifacts"]["pdfs"]))

    # -- 06 assembly previews ---------------------------------------------
    def test_06_assembly_previews_paint_artwork(self):
        pv = self.work / "预览数据"
        for i in range(1, 6):
            d = self._design_dir(i)
            got = sorted(p.name for p in d.glob("装配_*.jpg"))
            self.assertEqual(sorted(PREVIEW_NAMES), got)
            for name in PREVIEW_NAMES:
                with Image.open(d / name) as im:
                    self.assertEqual(im.mode, "RGB")
                    self.assertEqual(im.size, (840, 560))
                    arr = np.asarray(im).astype("i4")
                with Image.open(pv / (PREVIEW_VIEWS[name] + ".jpg")) as im:
                    base = np.asarray(im.convert("RGB")).astype("i4")
                # the preview is the neutral base with the rendered pieces painted on top
                changed = int((np.abs(arr - base).max(axis=2) > 2).sum())
                self.assertGreater(changed, 20000, (i, name))
                self.assertLess(changed, 840 * 560, (i, name))
            # left and right views show different sides of the artwork
            with Image.open(d / "装配_右侧.jpg") as a, Image.open(d / "装配_左侧.jpg") as b:
                ra, rb = np.asarray(a).astype("i4"), np.asarray(b).astype("i4")
                self.assertGreater(_mean_abs(ra, rb), 0.3)
                self.assertGreater(int(np.abs(ra - rb).max()), 20)
        # designs differ from each other (not a single cached image)
        first = [np.asarray(Image.open(self._design_dir(i) / "装配_斜俯视.jpg")) for i in (1, 2)]
        self.assertGreater(_mean_abs(first[0], first[1]), 1.0)
        self.assertGreater(int(np.abs(first[0].astype("i4") - first[1].astype("i4")).max()), 20)

    # -- 07 zips -----------------------------------------------------------
    def test_07_zips_and_manifest_consistent(self):
        expected_top = set(DESIGN_DIR.values()) | {f"{DESIGN_DIR[i]}_打样.zip" for i in range(1, 6)} \
            | {"五款非对称版画_完整交付.zip"}
        self.assertEqual({p.name for p in self.deliveries.iterdir()}, expected_top)
        full = self.deliveries / "五款非对称版画_完整交付.zip"
        names, bad = _zip_info(full)
        self.assertIsNone(bad)
        self.assertEqual(len(names), len(set(names)))
        expected_names = set()
        per_design_files = {}
        for i in range(1, 6):
            d = self._design_dir(i)
            files = sorted(p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file())
            per_design_files[i] = files
            expected_names |= {f"{DESIGN_DIR[i]}/{f}" for f in files}
            zpath = self.deliveries / f"{DESIGN_DIR[i]}_打样.zip"
            znames, zbad = _zip_info(zpath)
            self.assertIsNone(zbad, zpath.name)
            self.assertEqual(sorted(znames), files, zpath.name)
            self.assertEqual(len(znames), len(set(znames)))
        self.assertEqual(set(names), expected_names)
        self.assertEqual(len(names), 710)
        # 716 files in deliveries: 710 loose + 5 per-design zips + 1 full zip
        loose = sum(len(v) for v in per_design_files.values())
        self.assertEqual(loose + 6, 716)
        counts = self.summary["artifacts"]["counts"]
        self.assertEqual(counts["raw_png"], 200)
        self.assertEqual(counts["transparent_png"], 200)
        self.assertEqual(counts["cut_svg"], 200)
        self.assertEqual(counts["pdf"], 20)
        self.assertEqual(counts["preview_jpg"], 25)
        self.assertEqual(counts["designs"], 5)
        self.assertTrue(self.summary["artifacts"]["full_zip"]["ok"])

    # -- 08 extras ---------------------------------------------------------
    def test_08_batchsave_and_subset_extras(self):
        ex = self.summary["extras"]
        bs = ex["batchsave"]
        self.assertTrue(bs["textures_changed"] and bs["restored_to_initial_digest"] and bs["latest_matches_backup"])
        backup = self.work / bs["backup"]
        record = json.loads((backup / "保存记录.json").read_text(encoding="utf-8"))
        self.assertEqual(record["操作"], "fixture roundtrip")
        self.assertEqual(record["片号"], bs["keys"])
        self.assertEqual(record["写入前"], bs["record_write_before"])
        self.assertEqual(record["写入后"], bs["record_write_after"])
        for k in bs["keys"]:
            self.assertTrue((backup / (k + ".png")).is_file())
            self.assertNotEqual(bs["record_write_before"][k], bs["record_write_after"][k])
        # restored to the original neutral textures; the restore itself is recorded as a new backup
        import hashlib
        for k in bs["keys"]:
            digest = hashlib.sha256((self.work / "贴图" / (k + ".png")).read_bytes()).hexdigest()
            self.assertEqual(digest, bs["record_write_before"][k])
        restore_backup = self.work / bs["restore_backup"]
        self.assertTrue(restore_backup.is_dir())
        self.assertNotEqual(restore_backup, backup)
        restored_record = json.loads((restore_backup / "保存记录.json").read_text(encoding="utf-8"))
        self.assertEqual(restored_record["写入前"], bs["record_write_after"])
        self.assertEqual(restored_record["写入后"], bs["record_write_before"])
        self.assertTrue(bs["restore_backup"].startswith("换图备份/"))
        self.assertTrue(bs["backup"].startswith("换图备份/"))

        # subset.selected: selected-piece sheets + vectors + zip built by subset.py
        ss = ex["subset_selected"]
        sel = self.work / ss["output"]
        self.assertTrue(ss["output"].startswith("review/artwork_series/extras/selected/"))
        self.assertEqual(set(ss["keys"]), {"H01R", "H02R", "V01R", "V05R"})
        for name in ("00_选片打样说明.txt", "尺寸与变形.csv", "厂家打样_仅所选.zip",
                     "H_主壳_刀线.svg", "H_主壳_刀线.dxf", "H_主壳_分层设计.svg",
                     "H_主壳_试贴纸样.pdf", "H_主壳_印刷出血2mm.pdf",
                     "V_帽檐_刀线.svg", "V_帽檐_刀线.dxf", "V_帽檐_分层设计.svg",
                     "V_帽檐_试贴纸样.pdf", "V_帽檐_印刷出血2mm.pdf"):
            self.assertTrue((sel / name).is_file(), name)
        for k in ("H01R", "H02R", "V01R", "V05R"):
            self.assertTrue((sel / "含出血贴图" / (k + ".png")).is_file())
            self.assertTrue((sel / "透明分片" / (k + ".png")).is_file())
            self.assertTrue((sel / "刀线" / (k + ".svg")).is_file())
        csv_lines = (sel / "尺寸与变形.csv").read_text(encoding="utf-8-sig").strip().splitlines()
        self.assertEqual(len(csv_lines), 1 + 4)
        self.assertIn("SHA256", csv_lines[0])
        snames, sbad = _zip_info(sel / "厂家打样_仅所选.zip")
        self.assertIsNone(sbad)
        self.assertEqual(len(snames), 10)
        self.assertEqual(sorted(snames), sorted([
            "00_选片打样说明.txt", "尺寸与变形.csv",
            "H_主壳_试贴纸样.pdf", "H_主壳_印刷出血2mm.pdf", "H_主壳_刀线.svg", "H_主壳_刀线.dxf",
            "V_帽檐_试贴纸样.pdf", "V_帽檐_印刷出血2mm.pdf", "V_帽檐_刀线.svg", "V_帽檐_刀线.dxf"]))
        for pdf in sorted(sel.glob("*.pdf")):
            data = pdf.read_bytes()
            self.assertTrue(data.startswith(b"%PDF-"))
            self.assertEqual(_pdf_page_count(data), 1, pdf.name)
            self.assertGreater(len(data), 15000, pdf.name)
        with Image.open(sel / "含出血贴图" / "H01R.png") as im:
            self.assertEqual(im.size, tuple(self.spec["pieces"]["H01R"]["px"]))
        with Image.open(sel / "透明分片" / "H01R.png") as im:
            self.assertEqual(im.mode, "RGBA")
            self.assertEqual(im.size, tuple(self.spec["pieces"]["H01R"]["px"]))

        # subset.template + batchsave.recipe/reopen round-trip
        st = ex["subset_template"]
        tpl = self.work / st["output"]
        self.assertTrue(st["output"].startswith("review/artwork_series/extras/templates/"))
        self.assertEqual(set(st["files"]), {"00_绘制与回填.txt", "恢复选片.zip", "连图参考层.png", "连图参考层.svg"})
        self.assertGreater(st["files"]["连图参考层.png"], 5000)
        self.assertIn("<g id=\"Artwork\">", (tpl / "连图参考层.svg").read_text(encoding="utf-8"))
        redo = st["reopen"]
        self.assertEqual(redo["keys"], ss["keys"])
        self.assertEqual(redo["mode"], "auto")
        self.assertFalse(redo["has_image"])
        self.assertEqual(redo["angle"], "R")
        self.assertEqual((redo["pose"]["zoom"], redo["pose"]["x"], redo["pose"]["y"], redo["pose"]["degrees"]),
                         (1.0, 0.5, 0.5, 0.0))

    # -- 09 C1 seam under the original algorithm ---------------------------
    def test_09_seam_c1_under_original_algorithm(self):
        mods = self._load_original()
        seam, groupmap, export = mods["接缝过渡"], mods["groupmap"], mods["export"]
        cv2 = self._cv2
        band, alpha = seam.BAND_MM, seam.ENABLED_DESIGNS
        self.assertEqual(band, 20.0)
        self.assertEqual(alpha, {2, 3, 4, 5})
        self.assertEqual(len(seam.pairs_for("H")), 12)
        self.assertEqual(len(seam.pairs_for("V")), 8)

        # (a) the original weight function is the C1 smoothstep: w(0)=0.5, w(band)=0, w'(0)=w'(band)=0.
        x = np.linspace(0.0, band, 4001, dtype="f4")
        w = seam._weight(x, band)
        t = x.astype("f8") / band
        analytic = 0.5 * (1.0 - (3.0 * t * t - 2.0 * t * t * t))
        self.assertLess(float(np.abs(w.astype("f8") - analytic).max()), 1e-6)

        def w_at(v):
            return float(seam._weight(np.array([v], dtype="f4"), band)[0])

        self.assertAlmostEqual(w_at(0.0), 0.5, places=6)
        self.assertEqual(w_at(band), 0.0)
        self.assertTrue(np.all(np.diff(w) <= 1e-7))
        eps = 1e-3
        for edge in (0.0, band):
            left = (w_at(edge) - w_at(edge - eps)) / eps
            right = (w_at(edge + eps) - w_at(edge)) / eps
            self.assertAlmostEqual(left, right, places=3)
            self.assertAlmostEqual(left, 0.0, places=3)   # derivative vanishes at the seam

        expected_blended = self.manifest["seam_expected_blended_pairs"]
        stats = {"changed": {}, "checked": 0}
        for design in (1, 2, 3, 4, 5):
            pre = self._pre_art(mods, design)
            self.assertEqual(set(pre), set(export.pieces))
            for g in ("H", "V"):
                computed_blended = []
                for kR, kL in seam.pairs_for(g):
                    h, wd = pre[kR].shape[:2]
                    gx = groupmap.fields(kR)[0][..., 0]           # real 3D x in mm from groupmap
                    xR = cv2.resize(gx.astype("f4"), (wd, h), interpolation=cv2.INTER_LINEAR)
                    self.assertGreater(float(xR.min()), 0.0, kR)
                    self.assertLess(float(xR.max()), 200.0, kR)
                    has_band = bool(float(xR.min()) < band)
                    if has_band:
                        computed_blended.append(kR[:-1])
                    _, postR = self._load_raw(design, g, kR)
                    _, postL = self._load_raw(design, g, kL)

                    # (b) original apply_to_art on a private copy must reproduce the delivered PNGs
                    trial = {kR: pre[kR].copy(), kL: pre[kL].copy()}
                    changed = seam.apply_to_art(trial, g, design)
                    self.assertEqual(changed, [kR] if (design != 1 and has_band) else [], (design, kR))
                    self.assertTrue(np.array_equal(trial[kR], postR), (design, kR))
                    self.assertTrue(np.array_equal(trial[kL], postL), (design, kR))
                    stats["checked"] += 1

                    if design == 1:
                        # 01 is mirror-symmetric: no blend at all, pixels byte-identical to pre-seam
                        self.assertTrue(np.array_equal(postR, pre[kR]), kR)
                        self.assertTrue(np.array_equal(postL, pre[kL]), kL)
                        # ... and the two sides remain mirror images of each other
                        mirrorL = pre[kL][:, ::-1, :]
                        gap = np.abs(pre[kR].astype("i4") - mirrorL.astype("i4"))
                        self.assertLessEqual(float(gap.mean()), 4.0, (kR, "mirror mean"))
                        self.assertLessEqual(int(gap.max()), 20, (kR, "mirror max"))
                        continue

                    # (c) independent closed-form reproduction of the blend (02-05 only)
                    Rf, Lf = pre[kR].astype("f4"), pre[kL].astype("f4")
                    Lm = Lf[:, ::-1, :]
                    wt = seam._weight(xR, band)[..., None].astype("f4")
                    Rn = np.clip(Rf + wt * (Lm - Rf) + 0.5, 0, 255).astype("u1")
                    Ln = np.clip(Lm + wt * (Rf - Lm) + 0.5, 0, 255).astype("u1")[:, ::-1, :]
                    self.assertTrue(np.array_equal(postR, Rn), (design, kR))
                    self.assertTrue(np.array_equal(postL, Ln), (design, kR))

                    # designs 02-05: pixels outside the 20 mm band are byte-identical on both sides.
                    # The weight grid is computed on the R template; the L template is its mirror,
                    # so the L piece sees the same weights with columns reversed.
                    outside = xR >= band
                    outsideL = xR[:, ::-1] >= band
                    inside = xR < band
                    insideL = xR[:, ::-1] < band
                    self.assertGreater(int(outside.sum()), 0, kR)
                    self.assertTrue(np.array_equal(postR[outside], pre[kR][outside]), (design, kR))
                    self.assertTrue(np.array_equal(postL[outsideL], pre[kL][outsideL]), (design, kR))
                    if not has_band:
                        self.assertTrue(np.array_equal(postR, pre[kR]), (design, kR))
                        self.assertTrue(np.array_equal(postL, pre[kL]), (design, kR))
                        continue
                    # inside the band the blend really changes both sides
                    self.assertGreater(int(inside.sum()), 0, kR)
                    self.assertGreater(int(insideL.sum()), 0, kR)
                    self.assertFalse(np.array_equal(postR[inside], pre[kR][inside]), (design, kR))
                    self.assertFalse(np.array_equal(postL[insideL], pre[kL][insideL]), (design, kR))
                    # (d) observable C1 seam: R output and the mirrored L output (same world point)
                    #     differ strongly before blending and agree near x=0 after blending;
                    #     outside the band the hard seam is deliberately kept.
                    mirrorL_post = postL[:, ::-1, :]
                    mirrorL_pre = pre[kL][:, ::-1, :]
                    gap_pre = np.abs(pre[kR].astype("i4") - mirrorL_pre.astype("i4"))
                    gap_post = np.abs(postR.astype("i4") - mirrorL_post.astype("i4"))
                    far = xR >= band
                    self.assertAlmostEqual(float(gap_pre[far].mean()), float(gap_post[far].mean()), places=6)
                    self.assertGreater(float(gap_post[far].mean()), 20.0, (design, kR))
                    self.assertTrue(np.array_equal(gap_pre[far], gap_post[far]), (design, kR))
                    near = xR < 2.0
                    if near.any():
                        pre_mean = float(gap_pre[near].mean())
                        post_mean = float(gap_post[near].mean())
                        self.assertGreater(pre_mean, 20.0, (design, kR, "pre-seam seam gap"))
                        self.assertLess(post_mean, 0.1 * pre_mean, (design, kR, "blended seam gap"))
                        self.assertLessEqual(int(gap_post[near].max()), 12, (design, kR, "blended seam max"))
                        stats["changed"][f"{design}/{kR}"] = {
                            "x_min_mm": round(float(xR.min()), 3),
                            "pre_gap_mean": round(pre_mean, 2),
                            "post_gap_mean": round(post_mean, 2),
                            "post_gap_max": int(gap_post[near].max()),
                            "band_fraction": round(float(inside.mean()), 4),
                        }
                self.assertEqual(computed_blended, expected_blended[g], f"design {design} {g}")
        self.assertEqual(stats["checked"], 100)            # 5 designs x (12 + 8) pairs
        # pairs with pixels at x < 2 mm: per design H01/H07 and V01/V05 -> 4 designs x 4 = 16
        self.assertEqual(len(stats["changed"]), 16)
        # The manifest and stdout agree with the computed blended set.
        self.assertEqual(expected_blended, {"H": ["H01", "H02", "H07"], "V": ["V01", "V02", "V05"]})

    # -- 10 portable CID font fallback ------------------------------------
    def test_10_portable_cid_font_fallback(self):
        empty_fonts = self.tmp / "no_system_fonts"
        empty_fonts.mkdir(exist_ok=True)
        probe_pdf = self.tmp / "cid_font_probe.pdf"
        code = (
            "import json, sys\n"
            "from pathlib import Path\n"
            "atlas, out = Path(sys.argv[1]), Path(sys.argv[2])\n"
            "sys.path.insert(0, str(atlas))\n"
            "import export\n"
            "export.fonts()\n"
            "from reportlab.pdfbase import pdfmetrics\n"
            "names = sorted(n for n in pdfmetrics.getRegisteredFontNames() if n in ('MS', 'MB'))\n"
            "if names != ['MB', 'MS']:\n"
            "    raise SystemExit('font aliases not registered: %r' % (names,))\n"
            "export.fonts()\n"
            "export.sheet(str(out), 'H', True)\n"
            "print(json.dumps({'registered': names}))\n"
        )
        env = dict(os.environ)
        env["HELMET_WORKSPACE"] = str(self.work)
        env["WINDIR"] = str(empty_fonts)          # simulate a machine without msyh/simhei
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", code, str(ATLAS), str(probe_pdf)],
                              cwd=str(ROOT), env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(json.loads(proc.stdout.strip().splitlines()[-1])["registered"], ["MB", "MS"])
        self.assertTrue(probe_pdf.is_file())
        data = probe_pdf.read_bytes()
        self.assertTrue(data.startswith(b"%PDF-"))
        self.assertEqual(_pdf_page_count(data), 1)
        self.assertIn(b"/STSong-Light", data)              # ReportLab built-in CID font used
        self.assertIn(b"/Subtype /Type0", data)
        self.assertNotIn(b"/FontFile2", data)              # no TrueType file was embedded
        content = _pdf_page_content(data)
        self.assertIsNotNone(content)
        self.assertGreaterEqual(int(content.count(b" Tj")), 15)
        self.assertGreater(int(content.count(b" m")), 24)
        self.assertGreaterEqual(int(content.count(b" Tf")), 10)
        # the fallback PDF draws all 24 H pieces as real cut paths
        self.assertGreaterEqual(int(content.count(b"h\n")), 24)

    # -- 11 neutral layout / legacy tokens --------------------------------
    def test_11_no_legacy_paths_or_tokens(self):
        tokens = _legacy_tokens()
        # new public sources must not carry absolute drive paths or the private deny list
        for src in NEW_SOURCES:
            text = src.read_text(encoding="utf-8")
            self.assertIsNone(DRIVE_PATH_RX.search(text), f"{src.name}: absolute drive path in new source")
            for tok in tokens:
                self.assertNotIn(tok, text, f"{src.name}: legacy token in new source")
        # exact neutral layout of the deliveries tree
        expected_top = set(DESIGN_DIR.values()) | {f"{DESIGN_DIR[i]}_打样.zip" for i in range(1, 6)} \
            | {"五款非对称版画_完整交付.zip"}
        self.assertEqual({p.name for p in self.deliveries.iterdir()}, expected_top)
        texts = []
        for i in range(1, 6):
            d = self._design_dir(i)
            self.assertEqual({p.name for p in d.iterdir()},
                             {"主壳", "帽檐", "打样说明.txt"} | set(PREVIEW_NAMES))
            for g in ("H", "V"):
                n = N_PIECES[g]
                f = d / TITLE[g]
                keys = sorted(k for k in self.spec["pieces"] if k.startswith(g))
                self.assertEqual({p.name for p in f.iterdir()}, {
                    "原色分片", "透明分片", "刀线", "分片说明.txt",
                    "R侧连图母图.png", "L侧连图母图.png",
                    f"{g}_{TITLE[g]}_刀线.svg", f"{g}_{TITLE[g]}_刀线.dxf",
                    f"{g}_{TITLE[g]}_分层设计.svg",
                    f"{g}_{TITLE[g]}_实尺寸试贴纸样.pdf", f"{g}_{TITLE[g]}_印刷出血2mm.pdf"})
                self.assertEqual({p.name for p in (f / "原色分片").iterdir()}, {k + ".png" for k in keys})
                self.assertEqual({p.name for p in (f / "透明分片").iterdir()}, {k + ".png" for k in keys})
                self.assertEqual({p.name for p in (f / "刀线").iterdir()}, {k + ".svg" for k in keys})
                self.assertEqual(len(keys), n)
                for name in ("分片说明.txt",):
                    texts.append((f / name, (f / name).read_text(encoding="utf-8")))
                for name in (f"{g}_{TITLE[g]}_刀线.svg", f"{g}_{TITLE[g]}_刀线.dxf",
                             f"{g}_{TITLE[g]}_分层设计.svg"):
                    texts.append((f / name, (f / name).read_text(encoding="utf-8")))
            texts.append((d / "打样说明.txt", (d / "打样说明.txt").read_text(encoding="utf-8-sig")))
            self.assertEqual({p.name for p in d.iterdir() if p.suffix == ".pdf"}, set())
        # text outputs + zip entry names: no absolute/private paths, only the neutral vocabulary
        forbidden_substrings = [str(ROOT), str(ROOT).replace("\\", "/"), str(self.work),
                                str(self.work).replace("\\", "/"), "HELMET_WORKSPACE",
                                "AppData", "USERPROFILE", "/Users/", "/home/", "私有归档", "file://"]
        for path, text in texts:
            self.assertIsNone(DRIVE_PATH_RX.search(text), f"{path.name}: absolute drive path")
            self.assertIsNone(UNC_PATH_RX.search(text), f"{path.name}: UNC path")
            for bad in forbidden_substrings:
                self.assertNotIn(bad, text, f"{path.name}: leaked path marker {bad!r}")
            for tok in tokens:
                self.assertNotIn(tok, text, f"{path.name}: legacy token")
        for zname, zbad in [(f"{DESIGN_DIR[i]}_打样.zip", None) for i in range(1, 6)] + [("五款非对称版画_完整交付.zip", None)]:
            names, bad = _zip_info(self.deliveries / zname)
            self.assertIsNone(bad)
            for n in names:
                self.assertNotIn("..", n)
                self.assertIsNone(DRIVE_PATH_RX.search(n), (zname, n))
                for bad_marker in forbidden_substrings:
                    self.assertNotIn(bad_marker, n, (zname, n))
                for tok in tokens:
                    self.assertNotIn(tok, n, (zname, n))
        # extras paths recorded in the summary are all neutral relative paths
        ex = self.summary["extras"]
        rels = [ex["batchsave"]["backup"], ex["batchsave"]["restore_backup"],
                ex["subset_selected"]["output"], ex["subset_selected"]["zip"]["path"],
                ex["subset_template"]["output"]]
        allowed_prefix = ("换图备份/", "review/artwork_series/extras/")
        for rel in rels:
            self.assertFalse(Path(rel).is_absolute(), rel)
            self.assertNotIn("..", Path(rel).parts, rel)
            self.assertTrue(rel.startswith(allowed_prefix), rel)
            for tok in tokens:
                self.assertNotIn(tok, rel)
        # summary itself contains no legacy token or repository absolute path
        raw = (self.work / "production_atlas_summary.json").read_text(encoding="utf-8")
        self.assertNotIn(str(ROOT), raw)
        for tok in tokens:
            self.assertNotIn(tok, raw)

    # -- 12 runtime budget --------------------------------------------------
    def test_12_runtime_budget(self):
        timings = self.summary["timings_seconds"]
        self.assertLess(timings["total"], 90.0, timings)
        self.assertLess(timings["core"], 60.0, timings)
        self.assertLess(self.wall, 90.0, f"entry wall time {self.wall:.1f}s")
        self.assertEqual(self.summary["checks"]["core_exit_zero"], True)
        self.assertEqual(self.summary["checks"]["designs"], 5)
        self.assertEqual(self.summary["checks"]["raw_png"], 200)
        self.assertEqual(self.summary["checks"]["transparent_png"], 200)
        self.assertEqual(self.summary["checks"]["pdf"], 20)
        self.assertTrue(self.summary["checks"]["pdf_all_valid_single_page"])
        self.assertTrue(self.summary["checks"]["full_zip_ok"])
        self.assertTrue(self.summary["checks"]["design_zips_ok"])


if __name__ == "__main__":
    unittest.main()
