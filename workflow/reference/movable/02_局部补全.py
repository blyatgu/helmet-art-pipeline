# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# It expects a private asset workspace / config and is not exercised by tests or the CI template.
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""局部补全底图：只改元素蒙版外扩带内的像素，其余像素逐位保留原图。

路线：LaMa（big-lama.pt TorchScript，205,803,670 字节）；需要支持 CUDA 的本地 GPU（reference-only，权重不随仓库提供）。
  - 输入：composition_src/hr{1..5}.png（右侧主图母图）。
  - 待补区域 E = dilate(union(三个元素蒙版), dilate_px)。
  - 羽化：a = smoothstep(clamp((dist_inside(E)-1)/feather_px, 0, 1))，E 外 a=0。
  - 输出：base = orig*(1-a) + LaMa(orig, E)*a；E 外强制等于 orig。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TMP = Path(os.environ["TEMP"]) / "helmet_edit"
sys.path.insert(0, str(TMP / "pydeps"))

import cv2
import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont

SRC_DIR = ROOT / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series" / "composition_src"
MODEL = TMP / "big-lama-full.pt"
EXPECTED_MODEL_SIZE = 205803670
# Private theme and element names are not published; generic labels are used in
# this reference copy. The original workspace masks are named after the private
# element titles, so adapt these labels when running on your own assets.
NAMES = {i: f"design_{i:02d}" for i in range(1, 6)}
TITLES = {i: [f"element_{j:02d}" for j in range(1, 4)] for i in range(1, 6)}


def load_masks(i: int) -> tuple[np.ndarray, dict]:
    parts = []
    for title in TITLES[i]:
        p = HERE / "masks" / f"{i:02d}" / f"{title}_mask.png"
        m = (np.array(Image.open(p).convert("L")) > 128).astype(np.uint8)
        parts.append(m)
    union = np.zeros((1600, 2000), np.uint8)
    for m in parts:
        union |= m
    return union, {t: int(m.sum()) for t, m in zip(TITLES[i], parts)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", type=int, default=[1, 2, 3, 4, 5])
    ap.add_argument("--dilate", type=int, default=10, help="局部补洞向外扩的像素半径")
    ap.add_argument("--feather", type=int, default=7, help="边界羽化宽度（像素，只向 E 内侧）")
    ap.add_argument("--save-raw", action="store_true", default=True)
    args = ap.parse_args()

    assert MODEL.exists() and MODEL.stat().st_size == EXPECTED_MODEL_SIZE, f"LaMa 权重不完整：{MODEL}"
    out_dir = HERE / "work" / "bases"; out_dir.mkdir(parents=True, exist_ok=True)
    raw_dir = HERE / "work" / "lama"; raw_dir.mkdir(parents=True, exist_ok=True)
    checks_dir = HERE / "work" / "qa_images"; checks_dir.mkdir(parents=True, exist_ok=True)
    font = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 22)

    t_load = time.time()
    model = torch.jit.load(str(MODEL), map_location="cuda")
    model.eval()
    print(f"[model] loaded in {time.time()-t_load:.1f}s, cuda={torch.cuda.get_device_name(0)}", flush=True)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * args.dilate + 1, 2 * args.dilate + 1))
    report = {}
    for i in args.only:
        t0 = time.time()
        src = SRC_DIR / f"hr{i}.png"
        orig = np.array(Image.open(src).convert("RGB"))
        assert orig.shape == (1600, 2000, 3), orig.shape
        union, counts = load_masks(i)
        edit = cv2.dilate(union, kernel)
        # LaMa 输入：RGB float [0,1] NCHW；mask float N1HW（>0 为待补）
        img_t = torch.from_numpy(orig.astype(np.float32) / 255.0).permute(2, 0, 1).unsqueeze(0).cuda()
        mask_t = torch.from_numpy(edit.astype(np.float32))[None, None].cuda()
        torch.cuda.reset_peak_memory_stats()
        with torch.inference_mode():
            res = model(img_t, mask_t)
        if isinstance(res, (tuple, list)):
            res = res[0]
        raw = (res[0].permute(1, 2, 0).detach().cpu().numpy() * 255.0).clip(0, 255).astype(np.uint8)
        peak = torch.cuda.max_memory_allocated() / 1024 ** 3
        assert raw.shape == orig.shape, raw.shape
        Image.fromarray(raw).save(raw_dir / f"lama_raw_{i:02d}.png", compress_level=3)
        Image.fromarray((edit * 255).astype(np.uint8), "L").save(raw_dir / f"edit_mask_{i:02d}.png", optimize=True)

        # 仅 E 内侧羽化：E 外严格 a=0；dist=1 的边界像素也取 0，避免改到 E 外紧邻像素。
        dist = cv2.distanceTransform(edit, cv2.DIST_L2, 5)
        a = np.clip((dist - 1.0) / float(args.feather), 0.0, 1.0)
        a = a * a * (3.0 - 2.0 * a)
        a *= edit  # 双重保险
        af = a.astype(np.float32)[..., None]
        base_f = orig.astype(np.float32) * (1.0 - af) + raw.astype(np.float32) * af
        base = np.clip(base_f + 0.5, 0, 255).astype(np.uint8)
        base[~edit.astype(bool)] = orig[~edit.astype(bool)]
        base_path = out_dir / f"base_{i:02d}.png"
        Image.fromarray(base).save(base_path, compress_level=3)

        changed = np.any(base != orig, axis=2)
        outside_changed = int((changed & ~edit.astype(bool)).sum())
        diff = np.abs(base.astype(np.int16) - orig.astype(np.int16)).astype(np.uint8)
        Image.fromarray(np.clip(diff.max(axis=2).astype(np.float32) * 6, 0, 255).astype(np.uint8), "L").save(
            raw_dir / f"diff_x6_{i:02d}.jpg", quality=88)
        rec = dict(design=i, name=NAMES[i], source=str(src.relative_to(ROOT)).replace("\\", "/"),
                   source_size=list(orig.shape[1::-1]), dilate_px=args.dilate, feather_px=args.feather,
                   element_areas=counts, union_px=int(union.sum()), edit_region_px=int(edit.sum()),
                   changed_px=int(changed.sum()), changed_outside_edit_region=outside_changed,
                   changed_in_edit_region=int((changed & edit.astype(bool)).sum()),
                   peak_vram_gib=round(peak, 2), seconds=round(time.time() - t0, 1))
        report[f"{i:02d}_{NAMES[i]}"] = rec
        print(f"[{i:02d}] {NAMES[i]} done {rec['seconds']}s peak={peak:.2f}GiB changed={changed.sum()} "
              f"outside={outside_changed} total_edit={edit.sum()}", flush=True)

        # QA 对比图：原图 / 补全底图 / 编辑区（缩小到 900x720）
        sh = (900, 720)
        a_im = Image.fromarray(orig).resize(sh, Image.Resampling.LANCZOS)
        b_im = Image.fromarray(base).resize(sh, Image.Resampling.LANCZOS)
        overlay = orig.copy().astype(np.float32)
        red = np.array([255, 40, 40], dtype=np.float32)
        overlay[edit > 0] = overlay[edit > 0] * .55 + red * .45
        c_im = Image.fromarray(overlay.astype(np.uint8)).resize(sh, Image.Resampling.LANCZOS)
        sheet = Image.new("RGB", (sh[0] * 3 + 16, sh[1] + 36), "#1c1c1c")
        dr = ImageDraw.Draw(sheet)
        for k, (im, lab) in enumerate([(a_im, "原图 hr" + str(i)), (b_im, "补全底图（仅局部补洞）"), (c_im, "局部补洞范围（红）")]):
            sheet.paste(im, (k * (sh[0] + 8), 34))
            dr.text((k * (sh[0] + 8) + 6, 4), f"{i:02d} {NAMES[i]} · {lab}", font=font, fill="white")
        sheet.save(checks_dir / f"补全对比_{i:02d}.jpg", quality=92)
        del img_t, mask_t, res, raw, base_f
        torch.cuda.empty_cache()

    (HERE / "work" / "补全报告.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[done]", flush=True)


if __name__ == "__main__":
    main()
