# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Runs on the neutral fixture via examples/production_extras.py (HELMET_WORKSPACE=<root>; HELMET_ATLAS_DIR=<shell>).
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""Normalise raw SAM masks into the 15 reproducible final element masks (3 per design).

Input:
  masks_raw/<design index>/element_0j_mask.png   raw SAM masks (3 per design)
Optional refinements:
  masks_raw/<design index>/element_0j_full.png   refined/full masks from the private run log
  masks_raw/04/element_01_sam_full.png           multi-point candidate used for one
                                                 design_04/element_01 repair (largest
                                                 component + internal hole fill + 3x3 close)

Output:
  masks/<design index>/element_0j_mask.png       2000x1600, 8-bit, 0/255
  work/蒙版整理报告.json, work/qa_images/...

Theme/element names are generic labels; adapt FILENAMES or the JOBS mapping when
reusing on your own private assets.  Set ``HELMET_WORKSPACE`` to the workspace
root so the review contact sheet can find the private source master.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
_DEFAULT_ROOT = HERE.parents[2] if len(HERE.parents) > 2 else HERE.parent
WS = Path(os.environ.get("HELMET_WORKSPACE") or _DEFAULT_ROOT).resolve()
DATA_DIR = Path(os.environ.get("HELMET_MOVABLE_DIR") or HERE).resolve()
RAW = DATA_DIR / "masks_raw"
OUT = DATA_DIR / "masks"
WORK = DATA_DIR / "work"
W, H = 2000, 1600

JOBS = [
    ("01", "design_01", ["element_01", "element_02", "element_03"]),
    ("02", "design_02", ["element_01", "element_02", "element_03"]),
    ("03", "design_03", ["element_01", "element_02", "element_03"]),
    ("04", "design_04", ["element_01", "element_02", "element_03"]),
    ("05", "design_05", ["element_01", "element_02", "element_03"]),
]


def fill_internal_holes(mask: np.ndarray) -> tuple[np.ndarray, int]:
    """只填不接触画布边界的内部孔洞（4 邻域）。返回填充像素数。"""
    inv = (1 - mask).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(inv, 4)
    filled = 0
    out = mask.copy()
    for j in range(1, n):
        x, y, w, h, area = [int(v) for v in stats[j]]
        if x > 0 and y > 0 and x + w < mask.shape[1] and y + h < mask.shape[0]:
            out[lab == j] = 1
            filled += area
    return out, filled


def largest_component(mask: np.ndarray) -> np.ndarray:
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
    if n <= 1:
        return mask
    keep = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return (lab == keep).astype(np.uint8)


def main() -> None:
    (WORK / "qa_images").mkdir(parents=True, exist_ok=True)
    report = {}
    for sid, sname, titles in JOBS:
        outdir = OUT / sid
        outdir.mkdir(parents=True, exist_ok=True)
        for title in titles:
            raw = RAW / sid / (title + "_mask.png")
            m = (np.array(Image.open(raw).convert("L")) > 128).astype(np.uint8)
            info = {"source": raw.relative_to(DATA_DIR).as_posix(), "source_shape": list(m.shape)}
            # Refinement pass: prefer the full/refined mask when present.  Per-element
            # notes from the private production log are intentionally not reproduced.
            full = RAW / sid / (title + "_full.png")
            if full.exists():
                m = (np.array(Image.open(full).convert("L")) > 128).astype(np.uint8)
                info.update(source=full.relative_to(DATA_DIR).as_posix(),
                            method="refined full mask (multi-point candidate / manual correction)")
            elif sid == "04" and title == "element_01":
                sam = RAW / sid / "element_01_sam_full.png"
                m = (np.array(Image.open(sam).convert("L")) > 128).astype(np.uint8)
                before_area = int(m.sum())
                m = largest_component(m)
                m, filled = fill_internal_holes(m)
                # close narrow 1-2 px gaps left along attachment boundaries
                m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
                info.update(method="SAM multi-point full-body candidate + largest component + fill internal holes + 3x3 close",
                            sam_area=before_area, filled_holes_px=int(filled))
            ys, xs = np.where(m > 0)
            bbox = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
            dst = outdir / (title + "_mask.png")
            Image.fromarray((m * 255).astype(np.uint8), "L").save(dst, optimize=True)
            n, _, stats, _ = cv2.connectedComponentsWithStats(m, 8)
            comps = sorted([int(stats[j, cv2.CC_STAT_AREA]) for j in range(1, n)], reverse=True)
            report[f"{sid}/{title}"] = dict(info, area_px=int(m.sum()), coverage=round(float(m.mean()), 6),
                                             bbox_xyxy_exclusive=bbox, components=comps)
            print(f"{sid} {title}: area={int(m.sum())} bbox={bbox} comps={len(comps)}", flush=True)
    (WORK / "蒙版整理报告.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    # design_04 / element_01 review contact sheet: source / old mask / new mask
    src = np.array(Image.open(WS / "artwork_data" / "custom_art" / "shell_atlas" /
                              "review" / "artwork_series" / "composition_src" / "hr4.png").convert("RGB"))
    old = (np.array(Image.open(RAW / "04" / "element_01_mask.png").convert("L")) > 128)
    new = (np.array(Image.open(OUT / "04" / "element_01_mask.png").convert("L")) > 128)
    x0, y0, x1, y1 = 660, 380, 1140, 1100
    crop = Image.fromarray(src[y0:y1, x0:x1])
    tiles = [crop]
    for m in (old, new):
        a = m[y0:y1, x0:x1].astype(np.float32)[..., None] * 0.48
        ov = (src[y0:y1, x0:x1].astype(np.float32) * (1 - a) + np.array([255, 40, 40], dtype=np.float32) * a).astype(np.uint8)
        tiles.append(Image.fromarray(ov))
    sheet = Image.new("RGB", (sum(t.width for t in tiles) + 16, tiles[0].height), "#222")
    x = 0
    for t in tiles:
        sheet.paste(t, (x, 0))
        x += t.width + 8
    sheet.save(WORK / "qa_images" / "design_04_element_01_mask_review.jpg", quality=92)


if __name__ == "__main__":
    main()
