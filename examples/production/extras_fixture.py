# -*- coding: utf-8 -*-
"""Neutral fixture for the *extended* atlas / composition scripts.

``examples/production_atlas.py`` already proves the core chain
(``出图_非对称.py`` + export/groupmap/previewmap/接缝过渡/batchsave/subset).
This module builds on the same neutral atlas workspace and adds only what the
remaining original scripts expect, from **new neutral procedural artwork**:

* ``source_art/neutral/neutral_<id>_sample.png`` - abstract sources for every
  integer id referenced by ``composition/融合母图.py`` / ``非对称构图.py``
  (the ids are discovered by scanning the scripts with ``pic(<int>)``; sizes
  are the minimum needed by their slices, e.g. id 333 is cropped to
  2510x2860, id 342 to 1700x2030, id 310 needs the 1900x2040 inpaint region).
* two neutral 5:4 / full-composition stand-ins for ``pic("<name>")`` lookups
  written as ``review/legacy_design_neutral_<name>.png``;
* five 1600x1280 neutral 5:4 masters for ``预览_版画主壳单侧连图.py`` and five
  1280x1024 neutral visor masters for ``生成_五款版画帽檐套装.py``;
* fifteen neutral 2000x1600 raw masks for ``movable/01_整理蒙版.py``
  (including a refined ``_full`` mask and the design_04 repair candidate);
* neutral text / manifest stubs so the legacy package builder has the
  ``readme.txt``, ``local_generation_params.json``, ``交付说明.md`` and
  ``素材来源与设计方向.md`` files it validates.

Nothing here copies private coordinates, names, colours or images.

Layout::

    <root>/                                                HELMET_WORKSPACE for composition/legacy scripts
      artwork_data/custom_art/shell_atlas/                 HELMET_ATLAS_DIR (and HELMET_WORKSPACE for atlas scripts)
        atlas_specs.json, 连图数据/, 预览数据/, templates/, 贴图/,
        source_art/neutral/*.png
        review/legacy_design_neutral_*.png
        review/artwork_series/{merge_workshop,composition_src,deliveries,legacy/...}/
        平面出图/                                           (cut lines shared by 融合出图 / 预览_)
      neutral_assets/{main_masters,visor_masters}/
      movable_data/{masks_raw,masks,work}/                 HELMET_MOVABLE_DIR for 01_整理蒙版.py
      production_extras_summary.json                       (written by examples/production_extras.py)

Run standalone::

    python examples/production/extras_fixture.py --root <dir>
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import atlas_fixture  # noqa: E402

ATLAS_REL = Path("artwork_data") / "custom_art" / "shell_atlas"

# All integer ids passed to pic() by the original composition scripts.
SOURCE_IDS = (309, 310, 311, 312, 313, 314, 315, 316, 320, 321, 322, 323, 324, 325,
              330, 331, 333, 335, 336, 337, 341, 342, 343, 351, 352)
# Minimum source sizes required by the fixed slices in the original recipes.
SOURCE_SIZES = {
    310: (1900, 2010),   # inpaint region [1786:1900, 1742:2004]
    333: (2510, 2860),   # crop [136:2510, 128:2860]
    341: (1590, 640),    # crop [830:1590, :] (columns are free)
    342: (1700, 2030),   # crop [600:1700, 990:2030]
}
DEFAULT_SOURCE_SIZE = (960, 640)     # rows >= 958 are needed by [20:958]; columns are free

STR_SOURCES = ("主壳单侧母图5比4", "完整构图稿")
MAIN_MASTER_SIZE = (1280, 1600)      # (height, width) 5:4, as required by 预览_版画主壳单侧连图.py
VISOR_MASTER_SIZE = (1024, 1280)     # (height, width), as required by 生成_五款版画帽檐套装.py


# ---------------------------------------------------------------------------
# neutral procedural artwork (no private palette / geometry / motifs)
# ---------------------------------------------------------------------------
def _abstract(seed, h, w, style=0):
    """Deterministic abstract gradient + soft blobs + waves; neutral, no text."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = xx / max(1, w - 1)
    v = yy / max(1, h - 1)
    aspect = w / max(1, h)
    base = rng.uniform(35, 185, 3).astype(np.float32)
    c1 = rng.uniform(25, 235, 3).astype(np.float32)
    c2 = rng.uniform(70, 250, 3).astype(np.float32)
    c3 = rng.uniform(20, 120, 3).astype(np.float32)
    if style == 1:      # cooler, visor-like
        base = base * [0.55, 0.85, 1.0]
        c1 = c1 * [0.55, 0.9, 1.0]
    elif style == 2:    # warmer main master
        base = base * [1.0, 0.8, 0.6]
        c1 = c1 * [1.0, 0.82, 0.62]
    ang = rng.uniform(0, math.tau)
    phase = rng.uniform(0, math.tau)
    t = 0.5 + 0.5 * np.sin(math.tau * (math.cos(ang) * u + math.sin(ang) * v) * rng.uniform(0.7, 1.8) + phase)
    img = base[None, None, :] + (c1 - base)[None, None, :] * t[..., None]
    # two soft radial blobs
    for k in range(2):
        cx, cy = rng.uniform(0.15, 0.85), rng.uniform(0.15, 0.85)
        rad = rng.uniform(0.14, 0.34)
        d = np.hypot((u - cx) * aspect, v - cy)
        blob = np.exp(-(d / rad) ** 2)
        img = img + (c2 if k == 0 else c3)[None, None, :] * (0.42 * blob)[..., None]
    # concentric ripples
    cx, cy = rng.uniform(0.3, 0.7), rng.uniform(0.3, 0.7)
    d = np.hypot((u - cx) * aspect, v - cy)
    rings = 0.5 + 0.5 * np.cos(d * rng.uniform(22, 46) + phase)
    img = img + (c2 - c3)[None, None, :] * (0.28 * rings * np.exp(-(d / 0.55) ** 2))[..., None]
    # broad waves
    wav = 0.5 + 0.5 * np.cos(math.tau * (rng.uniform(1.2, 3.0) * v + rng.uniform(0.4, 1.6) * u) + phase)
    img = img + (c3 - base)[None, None, :] * (0.22 * (wav - 0.5))[..., None]
    if style in (1, 2):
        img = img * 0.92 + np.array([18, 24, 30], np.float32)[None, None, :] * 0.08
    return np.clip(img + 0.5, 0, 255).astype(np.uint8)


def _save_png(path, arr):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr, "RGB").save(path, compress_level=2)


def _render(seed, h, w, style=0):
    """Render the abstract art at half resolution and upscale (fast, still smooth)."""
    hs, ws = max(2, h // 2), max(2, w // 2)
    arr = _abstract(seed, hs, ws, style)
    if (hs, ws) != (h, w):
        arr = np.asarray(Image.fromarray(arr, "RGB").resize((w, h), Image.Resampling.BICUBIC))
    return arr


def write_sources(root):
    """Create the neutral pic() sources and the legacy main/visor masters."""
    root = Path(root).resolve()
    shell = root / ATLAS_REL
    src_dir = shell / "source_art" / "neutral"
    review = shell / "review"
    files = {}
    for n in SOURCE_IDS:
        h, w = SOURCE_SIZES.get(n, DEFAULT_SOURCE_SIZE)
        path = src_dir / f"neutral_{n}_sample.png"
        _save_png(path, _render(1000 + n * 7, h, w))
        files[str(path.relative_to(root))] = [w, h]
    # pic(str) lookups: LEGACY_ROOT = <shell>/review ; default glob legacy_design_*{name}.png
    a = _render(7001, 1280, 1600, style=2)               # 5:4 single-side main master
    _save_png(review / "legacy_design_neutral_主壳单侧母图5比4.png", a)
    files["artwork_data/custom_art/shell_atlas/review/legacy_design_neutral_主壳单侧母图5比4.png"] = [1600, 1280]
    f = _render(7002, 1000, 1100, style=2)               # "complete composition" stand-in
    _save_png(review / "legacy_design_neutral_完整构图稿.png", f)
    files["artwork_data/custom_art/shell_atlas/review/legacy_design_neutral_完整构图稿.png"] = [1100, 1000]
    # five main-shell 5:4 masters and five visor masters for the legacy package tree
    main_dir = root / "neutral_assets" / "main_masters"
    visor_dir = root / "neutral_assets" / "visor_masters"
    for i in range(1, 6):
        _save_png(main_dir / f"main_{i}.png", _render(7100 + i * 11, *MAIN_MASTER_SIZE, style=2))
        _save_png(visor_dir / f"visor_{i}.png", _render(7200 + i * 13, *VISOR_MASTER_SIZE, style=1))
        for p in (main_dir / f"main_{i}.png", visor_dir / f"visor_{i}.png"):
            files[str(p.relative_to(root))] = list(_png_size(p))
    # neutral text / manifest stubs consumed by 打包_五款头盔版画.py (ROOT = legacy_delivery)
    legacy = shell / "review" / "artwork_series" / "legacy" / "legacy_delivery"
    legacy.mkdir(parents=True, exist_ok=True)
    (legacy / "交付说明.md").write_text(
        "# 中性版本交付说明\n\n本目录由公开仓库的中性 fixture 生成，用于验证重打包流程；不含任何原作品素材。\n", encoding="utf-8")
    (legacy / "素材来源与设计方向.md").write_text(
        "# 素材来源与设计方向\n\n全部画面为程序化生成的抽象渐变与几何，无第三方素材、无原项目主题或元素。\n", encoding="utf-8")
    (legacy / "prompts").mkdir(exist_ok=True)
    for i in range(1, 6):
        # matches ROOT/prompts/<style[:2]>_<style[3:]>.txt used by 打包_五款头盔版画.py
        (legacy / "prompts" / f"0{i}_legacy_design_0{i}.txt").write_text(
            f"Neutral procedural fixture prompt placeholder for design_{i:02d}.\n", encoding="utf-8")
    return files


def _png_size(path):
    with Image.open(path) as im:
        return im.size


def style_extra_files(root, i):
    """Per-style stubs that the legacy package builder validates after 预览_ ran."""
    root = Path(root).resolve()
    legacy = root / ATLAS_REL / "review" / "artwork_series" / "legacy" / "legacy_delivery"
    style = legacy / f"0{i}_legacy_design_0{i}"
    main = style / "主壳"
    main.mkdir(parents=True, exist_ok=True)
    # native 1280x1024 main master (downscaled from the neutral 5:4 master used by 预览_)
    with Image.open(root / "neutral_assets" / "main_masters" / f"main_{i}.png") as im:
        im.convert("RGB").resize((1280, 1024), Image.Resampling.LANCZOS).save(
            main / "主壳母图_原生1280x1024.png", compress_level=4)
    (style / "readme.txt").write_text(
        f"中性样式 design_{i:02d}：全部画面为程序化生成，用于验证打包与总览流程。\n", encoding="utf-8")
    (style / "local_generation_params.json").write_text(json.dumps(
        {"style": f"design_{i:02d}", "source": "neutral procedural fixture", "seed": 7100 + i * 11},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return style


# ---------------------------------------------------------------------------
# movable/01_整理蒙版.py raw masks
# ---------------------------------------------------------------------------
def write_movable_masks(root):
    """15 neutral 2000x1600 raw masks (+ one refined full mask and one repair candidate)."""
    root = Path(root).resolve()
    raw = root / "movable_data" / "masks_raw"
    info = {}
    yy, xx = np.mgrid[0:1600, 0:2000].astype(np.float32)
    u = xx / 1999.0
    v = yy / 1599.0
    for i in range(1, 6):
        for j in range(1, 4):
            sid, title = f"0{i}", f"element_0{j}"
            cx = 0.22 + 0.14 * ((i + j) % 4)
            cy = 0.28 + 0.1 * ((i * 2 + j) % 5)
            rx = 0.11 + 0.025 * ((i + j) % 3)
            ry = 0.17 + 0.03 * ((i * 2 + j) % 3)
            if (i + j) % 2:
                m = ((u - cx) ** 2 / rx ** 2 + (v - cy) ** 2 / ry ** 2) < 1.0
            else:
                m = ((np.abs(u - cx) < rx) & (np.abs(v - cy) < ry)
                     & (np.abs(np.sin((u - cx) * 30 + (v - cy) * 12)) > 0.15))
            img = (m.astype(np.uint8) * 255)
            p = raw / sid / f"{title}_mask.png"
            p.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(img, "L").save(p, optimize=True)
            info[f"{sid}/{title}"] = {"shape": [2000, 1600], "area": int(m.sum())}
    # design_04 / element_01: noisy raw mask + a "SAM multi-point" candidate with a
    # small secondary component and an internal hole (largest component + hole fill).
    sid = "04"
    raw_ok = (((u - 0.3) ** 2 / 0.16 ** 2 + (v - 0.48) ** 2 / 0.26 ** 2) < 1.0) & (
        np.abs(np.sin(u * 40 + v * 9)) > 0.2)
    Image.fromarray((raw_ok * 255).astype(np.uint8), "L").save(raw / sid / "element_01_mask.png", optimize=True)
    big = (((u - 0.34) ** 2 / 0.20 ** 2 + (v - 0.5) ** 2 / 0.30 ** 2) < 1.0)
    small = (((u - 0.78) ** 2 / 0.035 ** 2 + (v - 0.32) ** 2 / 0.06 ** 2) < 1.0)
    hole = (((u - 0.34) ** 2 / 0.06 ** 2 + (v - 0.48) ** 2 / 0.09 ** 2) < 1.0)
    cand = (big | small) & ~hole
    Image.fromarray((cand * 255).astype(np.uint8), "L").save(raw / sid / "element_01_sam_full.png", optimize=True)
    info["04/element_01"]["candidate"] = {"shape": [2000, 1600], "area": int(cand.sum()),
                                         "note": "largest component + internal hole filled + 3x3 close"}
    # a refined full mask for design_02/element_02 (exercises the *_full.png branch)
    full = (((u - 0.55) ** 2 / 0.2 ** 2 + (v - 0.45) ** 2 / 0.25 ** 2) < 1.0)
    Image.fromarray((full * 255).astype(np.uint8), "L").save(raw / "02" / "element_02_full.png", optimize=True)
    info["02/element_02"]["full"] = {"shape": [2000, 1600], "area": int(full.sum())}
    return info


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------
def build_project(root, dpi=atlas_fixture.DPI, with_masks=True):
    """Build the complete neutral extended workspace under ``root``."""
    root = Path(root).resolve()
    shell = root / ATLAS_REL
    shell.mkdir(parents=True, exist_ok=True)
    # The original composition scripts below produce the 20 real masters in
    # review/artwork_series/composition_src, so the procedural atlas masters are
    # not needed (and skipping them keeps the extra fixture fast).
    manifest = atlas_fixture.build_workspace(shell, dpi=dpi, write_masters=False)
    for rel in ("review/artwork_series/merge_workshop",
                "review/artwork_series/legacy/fusion_deliveries",
                "review/artwork_series/legacy/legacy_delivery"):
        (shell / rel).mkdir(parents=True, exist_ok=True)
    sources = write_sources(root)
    masks = write_movable_masks(root) if with_masks else {}
    manifest.update({
        "generator": "examples/production/extras_fixture.py",
        "project_root": str(root),
        "shell_atlas": str(shell),
        "source_images": sources,
        "movable_masks": masks,
        "main_masters": [f"neutral_assets/main_masters/main_{i}.png" for i in range(1, 6)],
        "visor_masters": [f"neutral_assets/visor_masters/visor_{i}.png" for i in range(1, 6)],
    })
    (root / "extras_fixture_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main(argv=None):
    ap = argparse.ArgumentParser(description="Generate the neutral extended atlas/composition fixture.")
    ap.add_argument("--root", default=None, help="project workspace root (default: a new temp directory)")
    args = ap.parse_args(argv)
    import tempfile
    root = Path(args.root).resolve() if args.root else Path(tempfile.mkdtemp(prefix="helmet_extras_fixture_"))
    m = build_project(root)
    print("extended fixture ready:", root)
    print("  shell_atlas:", m["shell_atlas"])
    print("  pic() sources:", len(m["source_images"]), "| movable raw masks:", len(m["movable_masks"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
