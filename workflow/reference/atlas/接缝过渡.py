# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# It expects a private asset workspace / config and is not exercised by tests or the CI template.
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""头盔正中的左右拼接过渡：在真实 3D 坐标的 |x|<=BAND_MM 内镜像交叉淡化。

02–05 款左右母图各自独立，直接贴到左右半盔时在 x=0 形成颜色/内容的硬切线。
本模块在**真实三维位置**（groupmap.fields 的 x，单位 mm）上给每对左右分片
计算权重，而不是在屏幕或母图上画一条带：
    w(x) = 0.5 * (1 - smoothstep(x / BAND_MM))   （x>=0；至带宽处为 0）
    右片新图 = (1-w)*R + w*mirror(L)
    左片新图 = mirror((1-w)*mirror(L) + w*R)
在 x=0 两侧都收敛到 (R+mirror(L))/2，且 w(0)=0.5、w'(0)=0，所以跨缝连续且
一阶平滑；带宽外保持原图。01 款本身左右同源镜像，直接跳过，不靠重采样改像素。

作用对象是分片贴图，不会改刀线/几何/母图；网格重出时自动重复同样的处理。
"""
from __future__ import annotations

import cv2
import numpy as np

from groupmap import fields

BAND_MM = 20.0
ENABLED_DESIGNS = {2, 3, 4, 5}


def _weight(x_mm: np.ndarray, band_mm: float) -> np.ndarray:
    """|x| 从 0 到 band_mm 的 C1 权重，x=0 为 0.5，band 处为 0。"""
    t = np.clip(x_mm.astype("f4") / band_mm, 0.0, 1.0)
    return 0.5 * (1.0 - (3.0 * t * t - 2.0 * t * t * t))


def pairs_for(g: str):
    count = 12 if g == "H" else 8
    return [(f"{g}{j:02d}R", f"{g}{j:02d}L") for j in range(1, count + 1)]


def apply_to_art(art: dict, g: str, design: int, band_mm: float = BAND_MM):
    """原地更新 art[k]（HxR/HxL 或 VxR/VxL）为过渡后的 RGBA uint8 数组。

    返回发生实际像素变化的键名列表。只处理与中缝带宽有交集的配对。
    """
    if design not in ENABLED_DESIGNS:
        return []
    changed = []
    for kR, kL in pairs_for(g):
        if kR not in art or kL not in art:
            continue
        R, L = art[kR], art[kL]
        if R.shape != L.shape:
            raise ValueError(f"{kR}/{kL} 尺寸不一致，不能做中缝交叉淡化")
        h, w = R.shape[:2]
        # 与 Painter.render 的 layout grid 同源；最近邻/双线插值到贴图像素。
        gx = fields(kR)[0][..., 0]
        xR = cv2.resize(gx.astype("f4"), (w, h), interpolation=cv2.INTER_LINEAR)
        if float(np.nanmin(xR)) >= band_mm:
            continue
        wgt = _weight(xR, band_mm)[..., None].astype("f4")
        Lm = L[:, ::-1, :]
        Rf = R.astype("f4")
        Lmf = Lm.astype("f4")
        # 右片向镜像左图过渡；左片对称向镜像右图过渡。
        Rn = Rf + wgt * (Lmf - Rf)
        Lmn = Lmf + wgt * (Rf - Lmf)
        Rn = np.clip(Rn + 0.5, 0, 255).astype("u1")
        Ln = np.clip(Lmn + 0.5, 0, 255).astype("u1")[:, ::-1, :]
        if not np.array_equal(Rn, R) or not np.array_equal(Ln, L):
            art[kR] = Rn
            art[kL] = np.ascontiguousarray(Ln)
            changed.append(kR)
    return changed


def save_changed(raw_dir, art: dict, changed: list, dpi=(600, 600)):
    from pathlib import Path
    from PIL import Image
    raw_dir = Path(raw_dir)
    for kR in changed:
        kL = kR[:-1] + "L"
        for k in (kR, kL):
            Image.fromarray(art[k], "RGBA").save(raw_dir / (k + ".png"), dpi=dpi, compress_level=2)
    return len(changed) * 2
