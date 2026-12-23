# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Exercised on a neutral public fixture by examples/production_movable.py and tests/test_production_movable.py;
# private artwork, prompt text and model weights are not shipped.
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
# -*- coding: utf-8 -*-
"""Build movable-element assets: inpainted base plates, 15 transparent background layers,
per-element masks, metadata JSON and QA contact sheets.

Inputs (private workspace or a HELMET_WORKSPACE fixture):
  - review/artwork_series/composition_src/hr{1..5}.png   right-side masters (2000x1600)
  - masks/0i/element_0j_mask.png                       final refined masks
  - work/fill/sd_comp_0i_<tag>.png                       SD1.5 local-repaint base composites

Outputs (work/staging/movable/):
  - 底图/, 透明图层/, 蒙版/, 数据/图层清单.json, 数据/质量核验.json, 预览/透明图层总览.jpg
  - QA sheets under work/qa_images/ and work/staging/验收证据/

Reference-only: theme and element names are generic labels (design_0i / element_0j);
set HELMET_WORKSPACE to the private workspace root. Source masters and masks are
not published in this repository.

``HELMET_MOVABLE_DIR`` optionally redirects the per-run ``masks/`` + ``work/``
directory (the default is this script's directory).  ``03_SD局部重绘.py`` may
have produced the fill composites with either its real SD1.5 backend or its
deterministic CPU baseline; this script consumes the same PNG contract and
records the backend reported in ``work/fill/sd_report.json``.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
_DEFAULT_ROOT = HERE.parents[2] if len(HERE.parents) > 2 else HERE.parent
ROOT = Path(os.environ.get("HELMET_WORKSPACE") or _DEFAULT_ROOT).resolve()
DATA_DIR = Path(os.environ.get("HELMET_MOVABLE_DIR") or HERE).resolve()
SRC_DIR = ROOT / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series" / "composition_src"
WORK = DATA_DIR / "work"
SD = WORK / "fill"
STAGE = WORK / "staging" / "movable"
AUDIT = WORK / "qa_images"
EVID = WORK / "staging" / "验收证据"
W, H = 2000, 1600
# Private theme/element names are intentionally not published: generic labels only.
NAMES = {i: f"design_{i:02d}" for i in range(1, 6)}
TITLES = {i: [f"element_{j:02d}" for j in range(1, 4)] for i in range(1, 6)}
# 底图选用的 SD 生成批次与该款局部编辑区外扩像素（03/04 为解决残影扩大）
FINAL = {
    1: dict(tag="v2", dilate=10),
    2: dict(tag="v2", dilate=10),
    3: dict(tag="v4", dilate=45),
    4: dict(tag="v3", dilate=24),
    5: dict(tag="v3", dilate=10),
}
# 图层叠放次序：由底到顶（背景层之上）
# Bottom-to-top stacking order per design, expressed with generic element labels
# (keeps the original geometric ordering without publishing the private names).
ORDER = {
    1: ["element_01", "element_02", "element_03"],
    2: ["element_03", "element_01", "element_02"],
    3: ["element_03", "element_02", "element_01"],
    4: ["element_03", "element_02", "element_01"],
    5: ["element_03", "element_01", "element_02"],
}
ALPHA_D0, ALPHA_SPAN = 0.5, 1.5


def ui_font(size: int):
    """Best-effort label font: Windows/Linux system fonts, then Pillow's default."""
    candidates = []
    override = os.environ.get("HELMET_FONT", "").strip()
    if override:
        candidates.append(override)
    candidates += [
        "C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/arial.ttf", "DejaVuSans.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load_mask(i: int, title: str) -> np.ndarray:
    return (np.array(Image.open(DATA_DIR / "masks" / f"{i:02d}" / f"{title}_mask.png").convert("L")) > 128).astype(np.uint8)


def layer_alpha(mask: np.ndarray) -> np.ndarray:
    dist = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5)
    a = np.clip((dist - ALPHA_D0) / ALPHA_SPAN, 0.0, 1.0)
    a = a * a * (3.0 - 2.0 * a)
    return (a * 255.0 + 0.5).astype(np.uint8)


def composite_layers(base: np.ndarray, layers: list[tuple[Image.Image, int, int]]) -> np.ndarray:
    out = Image.fromarray(base, "RGB").convert("RGBA")
    for im, x, y in layers:
        out.alpha_composite(im, (x, y))
    return np.array(out.convert("RGB"))


def main() -> None:
    for d in [STAGE / "底图", STAGE / "透明图层", STAGE / "蒙版", STAGE / "数据", STAGE / "预览", EVID]:
        d.mkdir(parents=True, exist_ok=True)
    fill_report = {}
    try:
        fill_report = json.loads((SD / "sd_report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    fill_backend = fill_report.get("backend", "unknown")
    fill_label = {"sd": "SD1.5 局部重绘", "deterministic": "确定性 CPU 填充（非学习基线）"}.get(fill_backend, "局部补全")
    manifest = {"schema": "helmet-movable-assets/1", "generated": "2026-12-22", "canvas": [W, H],
                "rights_note": "右侧主图母图（01 左右镜像同图）；每款 3 个可动元素",
                "fill_backend": fill_backend, "designs": []}
    quality = {"schema": "helmet-movable-quality/1", "constraints": {
        "local_edit_only": "最终底图仅在 dilate(元素蒙版, N px) 内变化；区域外与原图像素逐位一致",
        "layer_source": "透明图层 RGB/alpha 直接取自原始 hr 母图与最终蒙版，不重绘元素本体",
        "element_alpha": f"a = smoothstep(clip((dist(mask)-{ALPHA_D0})/{ALPHA_SPAN},0,1))；外侧为 0",
        "image_size": [W, H]}, "designs": {}}

    # 透明图层总览（15 个，棋盘底）
    TW, TH = 360, 240
    font = ui_font(18)
    sheet = Image.new("RGB", (TW * 5, (TH + 28) * 3), "#222")
    dr = ImageDraw.Draw(sheet)

    for i in range(1, 6):
        sid = f"{i:02d}"
        sname = f"{sid}_{NAMES[i]}"
        orig_path = SRC_DIR / f"hr{i}.png"
        orig = np.array(Image.open(orig_path).convert("RGB"))
        cfg = FINAL[i]
        tag, dilate = cfg["tag"], cfg["dilate"]
        base = np.array(Image.open(SD / f"sd_comp_{sid}_{tag}.png").convert("RGB"))
        assert base.shape == (H, W, 3) and orig.shape == (H, W, 3)

        # 蒙版与编辑区
        masks = {t: load_mask(i, t) for t in TITLES[i]}
        union = np.zeros((H, W), np.uint8)
        for m in masks.values():
            union |= m
        edit = cv2.dilate(union, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * dilate + 1, 2 * dilate + 1)))
        outside_changed = int(np.any(base != orig, axis=2)[~edit.astype(bool)].sum())
        assert outside_changed == 0, f"{sid} 编辑区外被改动 {outside_changed} 像素"
        changed = np.any(base != orig, axis=2)
        union_unchanged = int((union.astype(bool) & ~changed).sum())
        alpha = cv2.GaussianBlur(edit.astype(np.float32), (0, 0), 1.0)  # 仅用于检查连续羽化，不参与保存
        ys, xs = np.where(edit > 0)

        # 保存底图 PNG 与蒙版
        base_rel = f"底图/{sname}_补全底图.png"
        base_path = STAGE / base_rel
        Image.fromarray(base, "RGB").save(base_path, compress_level=4, dpi=(300, 300))
        mask_dir = STAGE / "蒙版" / sname
        mask_dir.mkdir(parents=True, exist_ok=True)
        mask_meta = {}
        for t in TITLES[i]:
            mp = mask_dir / f"{t}_mask.png"
            Image.fromarray((masks[t] * 255).astype(np.uint8), "L").save(mp, optimize=True)
            mask_meta[t] = {"file": str(mp.relative_to(STAGE)).replace("\\", "/"), "area_px": int(masks[t].sum()),
                            "bbox_xyxy": [int(np.where(masks[t])[1].min()), int(np.where(masks[t])[0].min()),
                                          int(np.where(masks[t])[1].max()) + 1, int(np.where(masks[t])[0].max()) + 1]}

        # 逐元素生成透明图层
        layers_meta = []
        layer_objs = {}
        opaque = np.zeros((H, W), bool)
        for z, title in enumerate(ORDER[i]):
            mask = masks[title]
            alpha_u8 = layer_alpha(mask)
            opaque |= (alpha_u8 >= 255)
            ay, ax = np.where(alpha_u8 > 0)
            x0, x1 = int(ax.min()), int(ax.max()) + 1
            y0, y1 = int(ay.min()), int(ay.max()) + 1
            rgba = np.dstack([orig[y0:y1, x0:x1], alpha_u8[y0:y1, x0:x1]])
            im = Image.fromarray(rgba, "RGBA")
            rel = f"透明图层/{sname}/{title}.png"
            p = STAGE / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            im.save(p, optimize=True, compress_level=6, dpi=(300, 300))
            center_px = [(x0 + x1) / 2.0, (y0 + y1) / 2.0]
            el_idx = int(title.rsplit("_", 1)[1])
            rec = {
                "id": f"{sid}-{el_idx:02d}", "index": el_idx, "title": title, "z": z,
                "file": rel, "size_px": [x1 - x0, y1 - y0], "crop_xyxy": [x0, y0, x1, y1],
                "center_px": center_px, "center_norm": [center_px[0] / W, center_px[1] / H],
                "bbox_xyxy": [int(np.where(mask)[1].min()), int(np.where(mask)[0].min()),
                              int(np.where(mask)[1].max()) + 1, int(np.where(mask)[0].max()) + 1],
                "mask_area_px": int(mask.sum()),
                "default": {"x": center_px[0] / W, "y": center_px[1] / H, "scale": 1.0, "rot": 0.0, "visible": True},
            }
            layers_meta.append(rec)
            layer_objs[title] = (im, x0, y0)
            # 透明总览
            tile = Image.new("RGB", (TW, TH), "#aab0b8"); dd = ImageDraw.Draw(tile)
            for yy in range(0, TH, 16):
                for xx in range(0, TW, 16):
                    if (xx // 16 + yy // 16) % 2 == 0:
                        dd.rectangle([xx, yy, xx + 15, yy + 15], fill="#e1e5e9")
            thumb = im.copy(); thumb.thumbnail((TW - 8, TH - 8), Image.Resampling.LANCZOS)
            tile.paste(thumb, ((TW - thumb.width) // 2, (TH - thumb.height) // 2), thumb)
            sheet.paste(tile, ((i - 1) * TW, z * (TH + 28) + 28))
            dr.text(((i - 1) * TW + 5, z * (TH + 28) + 4), f"{i:02d} {title}  {im.width}x{im.height}", font=font, fill="white")

        # 默认布局还原核验
        recon = composite_layers(base, [layer_objs[t] for t in ORDER[i]])
        diff = np.abs(recon.astype(np.int16) - orig.astype(np.int16)).astype(np.uint8)
        maxdiff = diff.max(axis=2)
        union_b = union.astype(bool)
        # 还原的三条硬约束：
        # 1) 蒙版外不叠加任何图层：recon 必须与 base 逐像素相同；
        # 2) 图层 alpha=255 的实心区域：recon 必须与原图逐像素相同；
        # 3) 唯一允许的差异是元素边缘 1~2px 羽化带，以及补洞外扩环（属于底图补充的背景）。
        eroded = cv2.erode(union, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))).astype(bool)
        outside_union_vs_base = int(np.any(recon != base, axis=2)[~union_b].sum())
        interior_vs_orig = int(np.any(recon != orig, axis=2)[opaque].sum())
        assert outside_union_vs_base == 0, f"{sid} 蒙版外叠层改变了底图 {outside_union_vs_base}"
        assert interior_vs_orig == 0, f"{sid} 图层实心区还原与原图不一致 {interior_vs_orig}"
        inside_diff = diff[union_b]
        mse = float((diff.astype(np.float32) ** 2).mean())
        psnr = float(10 * np.log10(255.0 ** 2 / max(mse, 1e-9)))
        recon_stats = {
            "mae_rgb_all": round(float(diff.mean()), 4), "rmse_rgb_all": round(float(np.sqrt(mse)), 4), "psnr_db_all": round(psnr, 2),
            "max_abs_diff": int(maxdiff.max()),
            "mae_rgb_inside_union": round(float(inside_diff.mean()), 4),
            "pixels_diff_gt10": int((maxdiff > 10).sum()), "pixels_diff_gt20": int((maxdiff > 20).sum()),
            "pixels_diff_gt20_inside_union": int((maxdiff[union_b] > 20).sum()),
            "outside_union_vs_base_changed": outside_union_vs_base,
            "opaque_px": int(opaque.sum()), "opaque_px_changed_vs_orig": interior_vs_orig,
            "note": "默认布局下，蒙版外=底图；图层 alpha=255 的实心区=原图；差异仅在 1~2px 羽化边与局部补洞外扩环（底图背景）。",
        }

        dmeta = {
            "id": sid, "name": NAMES[i], "folder": sname, "source_master": str(orig_path.relative_to(ROOT)).replace("\\", "/"),
            "source_sha256": sha256(orig_path), "base": {"file": base_rel, "sha256": sha256(base_path), "dilate_px": dilate,
                                                         "edit_region_px": int(edit.sum()), "changed_px": int(changed.sum()),
                                                         "element_mask_px_unchanged": union_unchanged,
                                                         "edit_bbox_xyxy": [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]},
            "mask_files": mask_meta, "layer_order": ORDER[i], "layers": layers_meta,
            "sd": {"tag": tag, "backend": fill_backend},
        }
        manifest["designs"].append(dmeta)

        # 质量指标
        per_layer = {}
        for title, m in masks.items():
            ys_, xs_ = np.where(m > 0)
            per_layer[title] = {"area_px": int(m.sum()), "coverage_pct": round(float(m.mean() * 100), 3),
                                "bbox_xyxy": [int(xs_.min()), int(ys_.min()), int(xs_.max()) + 1, int(ys_.max()) + 1]}
        quality["designs"][sid] = {
            "name": NAMES[i], "source": str(orig_path.relative_to(ROOT)).replace("\\", "/"), "source_sha256": sha256(orig_path),
            "base_sha256": sha256(base_path), "sd_tag": tag, "dilate_px": dilate,
            "fill_backend": fill_backend,
            "union_px": int(union.sum()), "edit_region_px": int(edit.sum()),
            "changed_px_total": int(changed.sum()), "changed_outside_edit_px": outside_changed,
            "element_mask_px_unchanged": union_unchanged, "element_masks": per_layer,
            "reconstruction_at_default": recon_stats,
            "layer_sizes": {l["title"]: l["size_px"] for l in layers_meta},
        }
        print(f"[{sid}] {NAMES[i]} base={base_path.stat().st_size/1e6:.2f}MB edit={int(edit.sum())} outside_changed={outside_changed} "
              f"mask_unchanged={union_unchanged} recon_mae={recon_stats['mae_rgb_all']} gt20={recon_stats['pixels_diff_gt20']} "
              f"interior_changed={interior_vs_orig}", flush=True)

        # 最终底图对比：原图 / 补全底图 / 编辑区（红）
        sh = (900, 720)
        ov = orig.astype(np.float32); red = np.array([255, 40, 40], dtype=np.float32)
        ov[edit > 0] = ov[edit > 0] * .55 + red * .45
        qa = Image.new("RGB", (sh[0] * 3 + 16, sh[1] + 36), "#1c1c1c"); qdr = ImageDraw.Draw(qa)
        for k, (im, lab) in enumerate([(Image.fromarray(orig), "原图 hr" + str(i)), (Image.fromarray(base), f"补全底图（{fill_label}）"),
                                       (Image.fromarray(ov.astype(np.uint8)), f"局部编辑区（外扩 {dilate}px）")]):
            qa.paste(im.resize(sh, Image.Resampling.LANCZOS), (k * (sh[0] + 8), 34))
            qdr.text((k * (sh[0] + 8) + 6, 4), f"{sid} {NAMES[i]} · {lab}", font=ui_font(22), fill="white")
        qa.save(EVID / f"底图_原图_补全_编辑区_{sid}.jpg", quality=92)

        # 还原比对：原图 / 底图 / 底图+30图层默认布局 / 差异x8
        sh2 = (700, 560)
        dshow = np.clip(maxdiff.astype(np.float32) * 8, 0, 255).astype(np.uint8)
        dshow = np.dstack([dshow, dshow, dshow])
        qa2 = Image.new("RGB", (sh2[0] * 4 + 24, sh2[1] + 36), "#1c1c1c"); qdr2 = ImageDraw.Draw(qa2)
        for k, (im, lab) in enumerate([(Image.fromarray(orig), "原图"), (Image.fromarray(base), "补全底图"),
                                       (Image.fromarray(recon), "底图 + 默认图层"), (Image.fromarray(dshow), "还原差异 ×8（仅边缘羽化）")]):
            qa2.paste(im.resize(sh2, Image.Resampling.LANCZOS), (k * (sh2[0] + 8), 34))
            qdr2.text((k * (sh2[0] + 8) + 6, 4), f"{sid} {NAMES[i]} · {lab}", font=ui_font(21), fill="white")
        qa2.save(EVID / f"还原比对_{sid}.jpg", quality=92)

    # 透明图层总览
    for p in [STAGE / "预览" / "透明图层总览.jpg", EVID / "透明图层总览.jpg"]:
        sheet.save(p, quality=93)

    (STAGE / "数据" / "图层清单.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (STAGE / "数据" / "质量核验.json").write_text(json.dumps(quality, ensure_ascii=False, indent=2), encoding="utf-8")
    (WORK / "assets_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (WORK / "assets_quality.json").write_text(json.dumps(quality, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[done] assets generated", flush=True)


if __name__ == "__main__":
    main()
