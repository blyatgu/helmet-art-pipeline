#!/usr/bin/env python3
"""Run the original movable -> workbench -> viewer production scripts on a neutral fixture.

The four reference scripts under ``workflow/reference/movable/`` are executed
as subprocesses, in order, against a freshly generated workspace:

    03_SD局部重绘.py      fill every element region (SD1.5 or deterministic CPU baseline)
    04_生成可动资产.py     masks, base plates, 15 RGBA layers, manifest and QA sheets
    05_构建工作台.py       single-file offline workbench from the public web/workbench source
    06_整合三维查看器.py   rebuild 200 textures + 15 fallbacks and inject the workbench overlay

Default backend is ``deterministic`` (OpenCV Telea on CPU, no torch/GPU/weights);
pass ``--real-sd`` to use the local diffusers SD1.5 inpainting weights.  All
artwork here is new, neutral and procedural (five abstract gradient/shape
designs); nothing is copied from the original private collection.  Prompts are
generic background descriptions written to ``prompts.json`` in the run
workspace and loaded by stage 03 only from HELMET_PROMPTS_JSON.

Examples::

    python examples/production_movable.py
    python examples/production_movable.py --out examples/out/production_movable_sd --real-sd
    python examples/production_movable.py --emit-viewer-fixture examples/production/viewer_fixture.html

The default output directory (``examples/out/production_movable``) is gitignored.
No weights, generated images or logs are added to the repository.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "workflow" / "reference" / "movable"
WORKBENCH_SRC = ROOT / "web" / "workbench"
DEFAULT_OUT = ROOT / "examples" / "out" / "production_movable"
DEFAULT_VIEWER_FIXTURE = ROOT / "examples" / "production" / "viewer_fixture.html"
SCRIPT_NAMES = {
    "03": "03_SD局部重绘.py",
    "04": "04_生成可动资产.py",
    "05": "05_构建工作台.py",
    "06": "06_整合三维查看器.py",
}

CANVAS = (2000, 1600)
TEX_SIZE = (200, 80)
STYLES = ("01", "02", "03", "04", "05")
TITLES = ("element_01", "element_02", "element_03")
# Mirrors FINAL in 04_生成可动资产.py (tag + dilate px).  Stage 03 is called in
# three groups so each design receives the tag and dilation its consumer expects.
TAG_DILATE = {1: ("v2", 10), 2: ("v2", 10), 3: ("v4", 45), 4: ("v3", 24), 5: ("v3", 10)}
FILL_GROUPS = ((1, 2), (3,), (4, 5))
DEFAULT_SEED = 20261222

# Five deliberately generic, newly written prompts for neutral abstract
# backgrounds.  They are written to <out>/prompts.json and never embedded in 03.
PROMPTS = {
    "1": "minimal abstract background, soft sea glass teal blending into warm ivory, subtle paper grain",
    "2": "calm abstract backdrop, muted lavender fading into pale peach, soft geometric light, gentle grain",
    "3": "neutral abstract background, sage green fading into pale sand, soft diagonal light bands",
    "4": "modern abstract backdrop, dusty coral blending into cream, quiet paper texture, minimal",
    "5": "soft abstract background, slate blue fading into mint, gentle concentric light, minimal",
}
NEGATIVES = {str(i): "" for i in range(1, 6)}


# --------------------------------------------------------------------------- #
# generic helpers
# --------------------------------------------------------------------------- #
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def data_uri(raw: bytes, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")


def jpeg_uri(image: Image.Image, quality: int = 82) -> str:
    buf = io.BytesIO()
    image.convert("RGB").save(buf, "JPEG", quality=quality, optimize=True)
    return data_uri(buf.getvalue(), "image/jpeg")


def _relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


# --------------------------------------------------------------------------- #
# 1. neutral procedural artwork fixture: 5 designs x 3 movable shapes
# --------------------------------------------------------------------------- #
# Each palette stays abstract: two background colours, three foreground accent
# colours, one light and one dark pattern colour.  No real-world subject is drawn.
PALETTES = [
    {"bg": ((27, 67, 78), (230, 205, 164)),
     "accent": ((232, 106, 78), (245, 196, 92), (77, 171, 164)),
     "light": (250, 239, 214), "dark": (22, 44, 56)},
    {"bg": ((65, 52, 92), (244, 190, 174)),
     "accent": ((244, 162, 97), (107, 179, 190), (176, 132, 194)),
     "light": (255, 236, 205), "dark": (46, 34, 66)},
    {"bg": ((28, 80, 78), (195, 229, 212)),
     "accent": ((242, 140, 97), (244, 213, 132), (73, 143, 168)),
     "light": (251, 243, 214), "dark": (20, 51, 55)},
    {"bg": ((80, 48, 68), (255, 186, 150)),
     "accent": ((246, 175, 77), (157, 198, 204), (230, 118, 105)),
     "light": (255, 241, 217), "dark": (51, 32, 46)},
    {"bg": ((39, 64, 88), (183, 215, 225)),
     "accent": ((230, 111, 81), (240, 210, 140), (86, 160, 150)),
     "light": (250, 242, 221), "dark": (24, 39, 55)},
]

LAYOUTS = [
    [("circle", (280, 390, 800, 910)), ("rounded", (900, 250, 1390, 740)), ("diamond", (1400, 850, 1800, 1250))],
    [("rounded", (260, 300, 740, 780)), ("diamond", (890, 430, 1370, 910)), ("circle", (1410, 750, 1850, 1190))],
    [("diamond", (300, 520, 780, 1000)), ("circle", (890, 260, 1360, 730)), ("rounded", (1390, 840, 1830, 1280))],
    [("circle", (250, 350, 770, 870)), ("rounded", (890, 760, 1370, 1240)), ("diamond", (1390, 300, 1840, 750))],
    [("rounded", (290, 260, 770, 740)), ("diamond", (900, 380, 1370, 850)), ("circle", (1400, 800, 1830, 1230))],
]


def _linear_gradient(c0: tuple[int, int, int], c1: tuple[int, int, int], w: int, h: int) -> np.ndarray:
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :, None]
    t = 0.62 * yy + 0.38 * xx
    return np.asarray(c0, dtype=np.float32) * (1.0 - t) + np.asarray(c1, dtype=np.float32) * t


def _element_pattern(kind: str, base: tuple[int, int, int], hi: tuple[int, int, int],
                     x0: int, x1: int, y0: int, y1: int, i: int, j: int) -> np.ndarray:
    """Deterministic geometric fill for one foreground shape (RGB uint8 crop)."""
    h, w = y1 - y0, x1 - x0
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = (xx - (w - 1) / 2.0) / (w / 2.0)
    v = (yy - (h - 1) / 2.0) / (h / 2.0)
    base_f = np.asarray(base, dtype=np.float32)
    hi_f = np.asarray(hi, dtype=np.float32)
    if kind == "circle":
        r = np.sqrt(u * u + v * v)
        t = np.clip((r - 0.12) / 0.88, 0.0, 1.0)
        rgb = base_f[None, None, :] * (1.0 - 0.58 * t[..., None]) + hi_f[None, None, :] * (0.58 * t[..., None])
        ring = (r > 0.57) & (r < 0.68)
        rgb[ring] = base_f * 0.38 + hi_f * 0.62
        core = r < 0.24
        rgb[core] = base_f * 0.22 + hi_f * 0.78
    elif kind == "rounded":
        stripes = ((xx + yy * 0.85 + (i + j) * 13.0) // 38.0).astype(np.int32) % 2 == 0
        rgb = np.where(stripes[..., None], hi_f[None, None, :], base_f[None, None, :]).astype(np.float32)
        shade = 1.0 - 0.16 * (yy / max(1.0, h - 1.0))
        rgb *= shade[..., None]
        band = np.abs(v) < 0.11
        rgb[band] = base_f * 0.35 + hi_f * 0.65
    else:  # diamond
        d = np.abs(u) + np.abs(v)
        t = np.clip((v + 1.0) / 2.0, 0.0, 1.0)
        rgb = base_f[None, None, :] * (1.0 - 0.5 * t[..., None]) + hi_f[None, None, :] * (0.5 * t[..., None])
        inner = d < 0.58
        rgb[inner] = base_f * 0.34 + hi_f * 0.66
        core = d < 0.29
        rgb[core] = base_f * 0.62 + hi_f * 0.38
    return np.clip(rgb, 0, 255).astype(np.uint8)


def build_artwork(i: int) -> tuple[np.ndarray, list[np.ndarray]]:
    """Return (2000x1600 RGB complete artwork, three 0/255 element masks)."""
    w, h = CANVAS
    pal = PALETTES[i - 1]
    bg = _linear_gradient(pal["bg"][0], pal["bg"][1], w, h)
    arr = np.clip(bg, 0, 255).astype(np.uint8)
    layer = Image.fromarray(arr, "RGB").convert("RGBA")
    over = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(over)
    accents = pal["accent"]
    # Soft concentric outlines and a translucent diagonal ribbon keep the
    # background structured while staying strictly decorative.
    for k in range(5):
        radius = 190 + 78 * k + i * 19
        cx = 80 + ((k * 431 + i * 127) % (w + 220)) - 110
        cy = 120 + ((k * 263 + i * 83) % (h + 160)) - 80
        dr.ellipse((cx - radius, cy - radius, cx + radius, cy + radius),
                   outline=accents[(k + i) % 3] + (56 + 10 * (k % 2),), width=10 + 4 * (k % 3))
    for k in range(3):
        off = 180 + k * 280 + i * 77
        dr.polygon([(0, 1500 - off), (w, 640 - off), (w, 720 - off), (0, 1580 - off)],
                   fill=pal["light"] + (18,))
    layer = Image.alpha_composite(layer, over).convert("RGB")
    arr_i = np.array(layer).astype(np.int16)
    grain = np.random.default_rng(4200 + i).integers(-3, 4, size=(h, w, 1), dtype=np.int16)
    arr = np.clip(arr_i + grain, 0, 255).astype(np.uint8)

    masks: list[np.ndarray] = []
    for j, (kind, box) in enumerate(LAYOUTS[i - 1]):
        m_img = Image.new("L", (w, h), 0)
        md = ImageDraw.Draw(m_img)
        x0, y0, x1, y1 = box
        if kind == "circle":
            md.ellipse(box, fill=255)
        elif kind == "rounded":
            md.rounded_rectangle(box, radius=64, fill=255)
        else:
            cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
            md.polygon([(cx, y0), (x1, cy), (cx, y1), (x0, cy)], fill=255)
        mask = np.array(m_img) > 127
        ys, xs = np.where(mask)
        bx0, bx1 = int(xs.min()), int(xs.max()) + 1
        by0, by1 = int(ys.min()), int(ys.max()) + 1
        base = accents[j % 3]
        hi = pal["light"] if j % 2 == 0 else pal["dark"]
        rgb = _element_pattern(kind, base, hi, bx0, bx1, by0, by1, i, j)
        sub = arr[by0:by1, bx0:bx1]
        sub[mask[by0:by1, bx0:bx1]] = rgb[mask[by0:by1, bx0:bx1]]
        masks.append((mask * 255).astype(np.uint8))
    return arr, masks


def build_artwork_fixture(workspace: Path) -> None:
    src = workspace / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series" / "composition_src"
    mask_root = workspace / "movable" / "masks"
    src.mkdir(parents=True, exist_ok=True)
    for i in range(1, 6):
        rgb, masks = build_artwork(i)
        Image.fromarray(rgb, "RGB").save(src / f"hr{i}.png", compress_level=4)
        mdir = mask_root / f"{i:02d}"
        mdir.mkdir(parents=True, exist_ok=True)
        for j, mask in enumerate(masks, 1):
            Image.fromarray(mask, "L").save(mdir / f"element_{j:02d}_mask.png", optimize=True)


# --------------------------------------------------------------------------- #
# 2. neutral texture/fallback deliveries consumed by 06_整合三维查看器.py
# --------------------------------------------------------------------------- #
def _texture_names(kind: str) -> list[str]:
    if kind == "shell":
        return [f"H{k:02d}.png" for k in range(1, 19)] + ["H02R.png", "H02L.png"]
    return [f"V{k:02d}.png" for k in range(1, 21)]


def texture_keys() -> list[str]:
    return [f"{style}/{kind}/{fname}" for style in STYLES for kind in ("shell", "brim") for fname in _texture_names(kind)]


def delivery_dir(workspace: Path, style: str) -> Path:
    return (workspace / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series"
            / "deliveries" / f"{style}_design_{style}")


def _texture_rgb(i: int, kind: str, j: int) -> np.ndarray:
    w, h = TEX_SIZE
    pal = PALETTES[i - 1]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    yy *= 1.0 / max(1, h - 1)
    xx *= 1.0 / max(1, w - 1)
    if kind == "shell":
        c0 = np.asarray(pal["bg"][1], dtype=np.float32)
        c1 = np.asarray(pal["accent"][j % 3], dtype=np.float32)
        t = np.clip(xx * 0.62 + yy * 0.38, 0.0, 1.0)
        arr = c0[None, None, :] * (1.0 - t[..., None]) + c1[None, None, :] * t[..., None]
        stripe = ((xx * (w - 1) + yy * (h - 1) * 0.55 + (j % 5) * 9.0).astype(np.int32) // 14) % 2 == 0
        light = np.asarray(pal["light"], dtype=np.float32)
        arr = arr * (1.0 - 0.14 * stripe[..., None]) + light[None, None, :] * (0.14 * stripe[..., None])
        cx = 22 + (j * 29) % max(1, w - 44)
        cy = h * 0.5
        rad = 10.0 + (j % 4) * 3.0
        dist = np.sqrt((xx * (w - 1) - cx) ** 2 + (yy * (h - 1) - cy) ** 2)
        arr[dist < rad] = np.asarray(pal["bg"][0], dtype=np.float32) * 0.55 + light * 0.45
        arr[(dist >= rad) & (dist < rad + 3.0)] = light
    else:
        c0 = np.asarray(pal["accent"][(j + 1) % 3], dtype=np.float32)
        c1 = np.asarray(pal["dark"], dtype=np.float32)
        t = np.clip(yy * 0.8 + xx * 0.2, 0.0, 1.0)
        arr = c0[None, None, :] * (1.0 - t[..., None]) + c1[None, None, :] * t[..., None]
        y0 = int(round(h * (0.22 + 0.52 * ((j % 5) / 5.0))))
        arr[max(0, y0 - 3):min(h, y0 + 4), :, :] = np.asarray(pal["light"], dtype=np.float32)
        xpos = int(round(w * (0.12 + 0.68 * (((j * 7) % 11) / 10.0))))
        arr[:, max(0, xpos - 2):min(w, xpos + 3), :] = np.asarray(pal["accent"][0], dtype=np.float32)
    wave = 6.0 * np.sin((xx * (w - 1) * 0.7 + yy * (h - 1) * 1.3 + j * 3.0) * 0.35)
    arr += wave[..., None]
    return np.clip(arr, 0, 255).astype(np.uint8)


def _assembly_rgb(i: int, view: str) -> np.ndarray:
    w, h = 300, 264
    pal = PALETTES[i - 1]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = xx / max(1, w - 1)
    v = yy / max(1, h - 1)
    if view == "R":
        c0, c1, t = pal["bg"][0], pal["accent"][0], 0.55 * u + 0.45 * v
    elif view == "L":
        c0, c1, t = pal["accent"][1], pal["bg"][1], 0.45 * u + 0.55 * (1.0 - v)
    else:
        c0, c1, t = pal["bg"][1], pal["accent"][2], 0.35 * u + 0.65 * (1.0 - v)
    arr = np.asarray(c0, dtype=np.float32)[None, None, :] * (1.0 - t[..., None]) + np.asarray(c1, dtype=np.float32)[None, None, :] * t[..., None]
    light = np.asarray(pal["light"], dtype=np.float32)
    dark = np.asarray(pal["dark"], dtype=np.float32)
    if view == "R":
        arr[:, int(w * 0.14):int(w * 0.24)] = light * 0.82
        arr[int(h * 0.58):int(h * 0.72), int(w * 0.32):int(w * 0.88)] = dark * 0.82
    elif view == "L":
        arr[int(h * 0.14):int(h * 0.24), :] = light * 0.82
        arr[int(h * 0.46):int(h * 0.7), int(w * 0.16):int(w * 0.48)] = dark * 0.82
    else:
        arr[int(h * 0.42):int(h * 0.5), :] = light * 0.82
        arr[int(h * 0.56):int(h * 0.72), int(w * 0.36):int(w * 0.64)] = dark * 0.82
    return np.clip(arr, 0, 255).astype(np.uint8)


def build_deliveries(workspace: Path) -> None:
    for sidx, style in enumerate(STYLES, 1):
        base_dir = delivery_dir(workspace, style)
        for kind in ("shell", "brim"):
            piece_dir = base_dir / kind / "原色分片"
            piece_dir.mkdir(parents=True, exist_ok=True)
            for j, fname in enumerate(_texture_names(kind)):
                Image.fromarray(_texture_rgb(sidx, kind, j), "RGB").save(piece_dir / fname, compress_level=4)
        base_dir.mkdir(parents=True, exist_ok=True)
        for view, fname in (("R", "装配_右侧.jpg"), ("L", "装配_左侧.jpg"), ("T", "装配_顶部.jpg")):
            Image.fromarray(_assembly_rgb(sidx, view), "RGB").save(base_dir / fname, "JPEG", quality=90, optimize=True)


# --------------------------------------------------------------------------- #
# 3. neutral viewer fixture (old placeholders + marker-compatible shell)
# --------------------------------------------------------------------------- #
def _old_texture_image() -> Image.Image:
    """Neutral 900x360 old placeholder for the two 02 seam keys; matches new shape."""
    w, h = 900, 360
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / (w - 1), yy / (h - 1)
    c0, c1 = np.asarray((148, 160, 158), np.float32), np.asarray((60, 78, 86), np.float32)
    t = np.clip(0.6 * u + 0.4 * v, 0.0, 1.0)
    arr = c0[None, None, :] * (1.0 - t[..., None]) + c1[None, None, :] * t[..., None]
    grid = (((xx + yy * 0.5).astype(np.int32) // 52) % 2) == 0
    arr[grid] *= 0.84
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def _old_fallback_image(i: int, view: str) -> Image.Image:
    """Neutral 900x793 old placeholder for the 15 R/L/T fallback slots."""
    w, h = 900, 793
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / (w - 1), yy / (h - 1)
    c0 = np.asarray((176 + 4 * (i % 3), 182 + 3 * (i % 2), 176), np.float32)
    c1 = np.asarray((96 + 5 * (i % 2), 110 + 4 * (i % 3), 118), np.float32)
    t = np.clip((0.55 * v + 0.25 * u + 0.1 * i) % 1.0, 0.0, 1.0)
    arr = c0[None, None, :] * (1.0 - t[..., None]) + c1[None, None, :] * t[..., None]
    if view == "R":
        arr[int(h * 0.55):int(h * 0.62), :] *= 0.68
    elif view == "L":
        arr[:, int(w * 0.24):int(w * 0.28)] *= 0.68
    else:
        arr[int(h * 0.3):int(h * 0.35), :] *= 0.68
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


VIEWER_FIXTURE_TEMPLATE = r"""<!--
Neutral viewer fixture for the Helmet Art Pipeline integration test.
Copyright (c) 2026 blyatgu. Licensed under MITNC-1.0 (MIT + NO CLAUDE License);
see LICENSE. Contains only new procedural placeholder gradients, no original artwork.
-->
<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>中性查看器夹具 · Helmet Art Pipeline</title>
<style>
:root{--ink:#173138;--muted:#5b7074;--line:#d4dfdb;--card:#fffdf8;--accent:#0b7a73}
*{box-sizing:border-box}
body{margin:0;font-family:"Segoe UI","Microsoft YaHei",system-ui,sans-serif;color:var(--ink);background:#eef2ef}
button,select{font:inherit}
.topbar{display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:12px 20px;color:#fff;background:linear-gradient(108deg,#112f3a,#16424b 58%,#0c5a56);box-shadow:0 6px 18px rgba(10,34,42,.18)}
.topbar .brand{font-size:17px;font-weight:800;letter-spacing:.4px;white-space:nowrap}
.topbar>span{font-size:12.5px;color:#c9e1dc}
.pick{display:flex;align-items:center;gap:6px;font-size:12.5px;color:#dcebe7;margin-left:auto}
.pick select{border:1px solid #8fb4ae;border-radius:7px;padding:5px 8px;background:#fffdf8;color:#173138}
.topbar button{font-size:12.5px;font-weight:700;color:#12313e;background:#fffdf8;border:1px solid #cfe0db;border-radius:8px;padding:6px 12px;cursor:pointer}
.topbar button:hover{background:#e6f5ef}
main{max-width:1220px;margin:0 auto;padding:22px 20px;display:grid;grid-template-columns:minmax(0,1.35fr) minmax(260px,.65fr);gap:18px}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px;box-shadow:0 8px 24px rgba(23,49,56,.06);min-width:0}
.cardHead{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:12px}
.card h1,.card h2{font-size:16px;margin:0}
.card h2{margin-bottom:10px}
#designStatus{font-size:12.5px;color:var(--accent);font-weight:700}
.preview{display:flex;align-items:center;justify-content:center;min-height:250px;background:#e4eae6;border-radius:12px;overflow:hidden;padding:12px}
#texturePreview{display:block;max-width:100%;max-height:360px;border-radius:8px;box-shadow:0 4px 14px rgba(23,49,56,.15);background:#d7dfdc}
.strip{display:flex;flex-wrap:wrap;gap:7px;margin-top:12px;min-height:40px}
.strip img{width:76px;height:38px;object-fit:cover;border-radius:6px;border:1px solid #ccd9d4;background:#dde6e2}
.card p{font-size:12.5px;line-height:1.7;color:var(--muted);margin:12px 0 0}
#fallbackPreview{display:block;width:100%;border-radius:10px;background:#dde6e2}
.guidebox{max-width:1220px;margin:0 auto;padding:0 20px 24px}
.guide{font-size:12px;color:var(--muted);line-height:1.75;margin:6px 0;padding:10px 14px;background:#fffdf8;border:1px dashed var(--line);border-radius:10px}
.fixtureNote{max-width:1220px;margin:0 auto;padding:0 20px 10px;font-size:12px;color:#7a6650}
dialog{border:1px solid var(--line);border-radius:12px;padding:20px;max-width:420px}
@media(max-width:820px){main{grid-template-columns:1fr}.pick{margin-left:0}}
</style>
</head>
<body>
<header class="topbar">
  <div class="brand">Neutral Viewer Fixture</div>
  <span>主壳 24 片　帽檐 16 片　｜　五款方案 · 模型与贴图已内嵌 · 可离线使用</span>
  <label class="pick">方案
    <select id="designSelect" aria-label="选择方案">
      <option value="01">01 design_01</option><option value="02">02 design_02</option><option value="03">03 design_03</option><option value="04">04 design_04</option><option value="05">05 design_05</option>
    </select>
  </label>
  <button type="button" id="openElementEditor">构图编辑</button>
  <span id="busy" hidden></span>
</header>
<div class="fixtureNote">中性集成夹具：仅用程序化抽象贴图占位，不是原三维查看器，也没有真实三维模型；用于验证 06 的贴图替换、工作台浮层与状态桥。</div>
<main>
  <section class="card" aria-label="贴图预览">
    <div class="cardHead"><h1>当前款内嵌贴图（900 px 缩略）</h1><span id="designStatus" role="status">夹具待载入</span></div>
    <div class="preview"><img id="texturePreview" alt="当前款首张内嵌贴图"></div>
    <div id="textureStrip" class="strip" aria-label="当前款贴图缩略条"></div>
    <p>上方预览与缩略条直接读取 <code>embeddedAsymAssets</code>；06 运行后应显示重新编码自 deliveries 的彩色抽象贴图，而不是夹具里旧的灰色占位图。</p>
  </section>
  <aside class="card" aria-label="兜底视图">
    <h2>兜底视图 R（夹具占位）</h2>
    <img id="fallbackPreview" alt="当前款 R 兜底图">
    <p>读取 <code>fallbackAssets</code> 的 R 项；06 会用 deliveries 中的装配图替换夹具旧占位。L/T 同样保留在数据中供兼容旧逻辑。</p>
  </aside>
</main>
<section class="guidebox">
  <p class="guide">本页为单文件离线预览，内嵌 900 px 缩略贴图；成稿与印刷请使用交付包里的原色分片、PDF 与刀线。</p>
</section>
<dialog id="elementEditor"><p>构图编辑的夹具占位；实际工作台由 06 注入的 movable_workbench 浮层提供。</p></dialog>
<script>
const embeddedAsymAssets=__OLD_EMBEDDED__;
const fallbackAssets=__OLD_FALLBACK__;
const largeElements=["element_01","element_02","element_03"];
var designNames={"01":"design_01","02":"design_02","03":"design_03","04":"design_04","05":"design_05"};
var ready=false;
var fallbackMode=false;
var sel=null;
var currentAsymDesign="01";
function $(id){return document.getElementById(id);}
function _keysForStyle(id){return Object.keys(embeddedAsymAssets).filter(function(k){return k.indexOf(id+"/")===0;});}
function _renderStrip(id){
  var strip=$("textureStrip");if(!strip)return;strip.innerHTML="";
  _keysForStyle(id).slice(0,10).forEach(function(k){
    var im=document.createElement("img");im.src=embeddedAsymAssets[k];im.alt=k;im.title=k;strip.appendChild(im);
  });
}
function applyAsymDesign(id){
  if(!designNames[id])id="01";
  currentAsymDesign=id;
  var ds=$("designSelect");if(ds)ds.value=id;
  var keys=_keysForStyle(id);
  var tex=$("texturePreview");if(tex)tex.src=keys.length?embeddedAsymAssets[keys[0]]:"";
  var fb=$("fallbackPreview");var map=fallbackAssets[id]||{};if(fb)fb.src=map.R||"";
  _renderStrip(id);
  sel={design:id,element:largeElements[0]};
  var st=$("designStatus");if(st)st.textContent="就绪 · "+id+" "+designNames[id]+" · 内嵌贴图 "+keys.length+" 张 · 2D 夹具预览";
}
function switchAsymDesign(id){
  if(!designNames[id])return;
  var ds=$("designSelect");if(ds)ds.value=id;
  applyAsymDesign(id);
}
function init(){
  ready=true;fallbackMode=false;
  return Promise.resolve(true);
}
applyAsymDesign('01');init();$('designSelect').onchange=e=>switchAsymDesign(e.target.value);
</script></html>"""


def build_viewer_fixture_html() -> str:
    tiny_buf = io.BytesIO()
    Image.new("RGB", (1, 1), (208, 212, 208)).save(tiny_buf, "PNG")
    tiny_uri = data_uri(tiny_buf.getvalue(), "image/png")
    special = {"02/shell/H02R.png", "02/shell/H02L.png"}
    old_tex = _old_texture_image()
    old_emb = {key: (jpeg_uri(old_tex, quality=76) if key in special else tiny_uri) for key in texture_keys()}
    old_fb = {style: {view: jpeg_uri(_old_fallback_image(sidx, view), quality=74)
                      for view in ("R", "L", "T")} for sidx, style in enumerate(STYLES, 1)}
    emb_json = json.dumps(old_emb, ensure_ascii=False, separators=(",", ":"))
    fb_json = json.dumps(old_fb, ensure_ascii=False, separators=(",", ":"))
    return VIEWER_FIXTURE_TEMPLATE.replace("__OLD_EMBEDDED__", emb_json).replace("__OLD_FALLBACK__", fb_json)


def emit_viewer_fixture(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_viewer_fixture_html(), encoding="utf-8", newline="\n")
    print(f"[fixture] wrote {path} ({path.stat().st_size / 1024:.1f} KiB; 200 old texture slots, 15 fallback slots)")


# --------------------------------------------------------------------------- #
# 4. run the four original scripts and independently verify their outputs
# --------------------------------------------------------------------------- #
def _run_logged(label: str, args: list[str], env: dict[str, str], log_path: Path, script: str, stage: str, run: str) -> dict:
    command = [sys.executable, str(SCRIPTS_DIR / script), *args]
    print(f"[run] {label}", flush=True)
    t0 = time.perf_counter()
    proc = subprocess.run(command, cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace")
    elapsed = time.perf_counter() - t0
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(proc.stdout or "", encoding="utf-8")
    if proc.stdout:
        sys.stdout.write(proc.stdout)
        if not proc.stdout.endswith("\n"):
            sys.stdout.write("\n")
        sys.stdout.flush()
    if proc.returncode != 0:
        tail = "\n".join((proc.stdout or "").splitlines()[-25:])
        raise RuntimeError(f"{label} failed with exit code {proc.returncode}; log: {log_path}\n{tail}")
    print(f"[ok] {label} in {elapsed:.2f}s", flush=True)
    return {
        "stage": stage, "run": run,
        "script": f"workflow/reference/movable/{script}",
        "script_sha256": sha256_file(SCRIPTS_DIR / script),
        "args": args, "returncode": proc.returncode,
        "seconds": round(elapsed, 3), "log": log_path.name,
    }


def _edit_region(workspace: Path, i: int, dilate: int) -> tuple[np.ndarray, np.ndarray]:
    union = np.zeros((CANVAS[1], CANVAS[0]), np.uint8)
    for title in TITLES:
        mask = np.array(Image.open(workspace / "movable" / "masks" / f"{i:02d}" / f"{title}_mask.png").convert("L"))
        union |= (mask > 128).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * dilate + 1, 2 * dilate + 1))
    return union.astype(bool), cv2.dilate(union, kernel).astype(bool)


def _verify_fill(workspace: Path, backend: str) -> dict:
    fill = workspace / "movable" / "work" / "fill"
    report = json.loads((fill / "sd_report.json").read_text(encoding="utf-8"))
    if report.get("backend") != backend:
        raise AssertionError(f"03 report backend {report.get('backend')!r} != expected {backend!r}")
    src = (workspace / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series" / "composition_src")
    designs = {}
    for i in range(1, 6):
        sid = f"{i:02d}"
        tag, dilate = TAG_DILATE[i]
        entry = report["designs"][sid]
        raw_path, comp_path = fill / entry["raw"], fill / entry["comp"]
        if not raw_path.is_file() or not comp_path.is_file():
            raise AssertionError(f"{sid}: missing raw/comp artifacts")
        orig = np.array(Image.open(src / f"hr{i}.png").convert("RGB"))
        comp = np.array(Image.open(comp_path).convert("RGB"))
        raw_im = Image.open(raw_path)
        if orig.shape != (CANVAS[1], CANVAS[0], 3) or comp.shape != orig.shape or raw_im.size != (1024, 816):
            raise AssertionError(f"{sid}: unexpected image sizes raw={raw_im.size} comp={comp.shape}")
        _union, edit = _edit_region(workspace, i, dilate)
        changed = np.any(comp != orig, axis=2)
        outside = int((changed & ~edit).sum())
        if outside != 0 or entry["outside_edit_changed_px"] != 0:
            raise AssertionError(f"{sid}: {outside} changed pixels outside edit")
        if int(changed.sum()) == 0 or int(changed.sum()) != entry["changed_px"]:
            raise AssertionError(f"{sid}: changed_px mismatch or empty change")
        designs[sid] = {"tag": tag, "dilate_px": dilate, "raw": entry["raw"], "comp": entry["comp"],
                        "raw_size": list(raw_im.size), "comp_size": [comp.shape[1], comp.shape[0]],
                        "changed_px": int(changed.sum()), "outside_edit_changed_px": outside,
                        "peak_cuda_gib": entry.get("peak_cuda_gib", 0.0), "fill_seconds": entry.get("seconds"),
                        "raw_sha256": sha256_file(raw_path), "comp_sha256": sha256_file(comp_path)}
    return {"report": "movable/work/fill/sd_report.json", "backend": backend, "model": report.get("model"),
            "prompt_source": report.get("prompt_source"), "designs": designs}


def _verify_assets(workspace: Path, backend: str) -> dict:
    stage = workspace / "movable" / "work" / "staging" / "movable"
    manifest = json.loads((workspace / "movable" / "work" / "assets_manifest.json").read_text(encoding="utf-8"))
    quality = json.loads((workspace / "movable" / "work" / "assets_quality.json").read_text(encoding="utf-8"))
    if manifest.get("fill_backend") != backend:
        raise AssertionError(f"04 manifest fill_backend {manifest.get('fill_backend')!r} != {backend!r}")
    if [d["id"] for d in manifest["designs"]] != list(STYLES) or len(manifest["designs"]) != 5:
        raise AssertionError("04 manifest does not contain five designs")
    total_layers = 0
    designs = {}
    for d in manifest["designs"]:
        i = int(d["id"])
        sid = f"{i:02d}"
        orig_path = workspace / d["source_master"]
        base_path = stage / d["base"]["file"]
        if not orig_path.is_file() or not base_path.is_file():
            raise AssertionError(f"{sid}: missing original or base")
        if len(d["layers"]) != 3 or sorted(layer["title"] for layer in d["layers"]) != sorted(TITLES):
            raise AssertionError(f"{sid}: expected exactly element_01..03 layers")
        if [layer["z"] for layer in d["layers"]] != [0, 1, 2] or d["layer_order"] != [layer["title"] for layer in sorted(d["layers"], key=lambda x: x["z"])]:
            raise AssertionError(f"{sid}: layer stacking metadata unexpected")
        orig = np.array(Image.open(orig_path).convert("RGB"))
        base = np.array(Image.open(base_path).convert("RGB"))
        if orig.shape != (CANVAS[1], CANVAS[0], 3) or base.shape != orig.shape:
            raise AssertionError(f"{sid}: unexpected artwork/base dimensions")
        _union, edit = _edit_region(workspace, i, d["base"]["dilate_px"])
        outside = int(np.any(base != orig, axis=2)[~edit].sum())
        if outside != 0:
            raise AssertionError(f"{sid}: saved base changes {outside} px outside edit")
        q = quality["designs"][sid]
        rec = q["reconstruction_at_default"]
        for key in ("changed_outside_edit_px",):
            if q[key] != 0:
                raise AssertionError(f"{sid}: quality {key}={q[key]}")
        for key in ("outside_union_vs_base_changed", "opaque_px_changed_vs_orig"):
            if rec[key] != 0:
                raise AssertionError(f"{sid}: reconstruction {key}={rec[key]}")
        for layer in d["layers"]:
            total_layers += 1
            layer_path = stage / layer["file"]
            with Image.open(layer_path) as im:
                if im.mode != "RGBA" or list(im.size) != list(layer["size_px"]):
                    raise AssertionError(f"{sid}/{layer['id']}: bad RGBA layer {im.mode} {im.size}")
            if not (stage / d["mask_files"][layer["title"]]["file"]).is_file():
                raise AssertionError(f"{sid}/{layer['id']}: mask file missing")
        designs[sid] = {"name": d["name"], "layers": [layer["title"] for layer in d["layers"]],
                        "dilate_px": d["base"]["dilate_px"], "changed_px": d["base"]["changed_px"],
                        "outside_edit_changed_px": outside, "opaque_px": rec["opaque_px"],
                        "max_abs_diff": rec["max_abs_diff"], "mask_px_unchanged": d["base"]["element_mask_px_unchanged"]}
    if total_layers != 15:
        raise AssertionError(f"expected 15 transparent layers, got {total_layers}")
    for rel in ("底图", "透明图层", "蒙版", "数据", "预览"):
        if not (stage / rel).is_dir():
            raise AssertionError(f"staging missing directory: {rel}")
    return {"manifest": "movable/work/assets_manifest.json", "quality": "movable/work/assets_quality.json",
            "designs": 5, "layers": total_layers, "fill_backend": manifest["fill_backend"], "per_design": designs}


def _embed_js_data(html: str, marker: str, end_marker: str = ";\n") -> dict:
    start = html.index(marker) + len(marker)
    end = html.index(end_marker, start)
    return json.loads(html[start:end].replace("<\\/", "</"))


def _verify_workbench(workspace: Path) -> dict:
    path = workspace / "movable" / "work" / "staging" / "movable_workbench.html"
    html = path.read_text(encoding="utf-8")
    if "/*__APP_CSS__*/" in html or "/*__APP_JS__*/" in html:
        raise AssertionError("05 left template placeholders unresolved")
    for marker in ('id="stage"', "window.__WB_DATA__ = ", "window.__WB__ = "):
        if marker not in html:
            raise AssertionError(f"05 output missing marker {marker!r}")
    if re.search(r'(?:src|href)\s*=\s*["\']https?://', html) or "http://" in html or "https://" in html:
        raise AssertionError("05 output contains external HTTP references")
    wb = _embed_js_data(html, "window.__WB_DATA__ = ")
    if len(wb.get("designs", [])) != 5 or sum(len(d["layers"]) for d in wb["designs"]) != 15:
        raise AssertionError("05 embedded data does not contain 5 designs / 15 layers")
    for d in wb["designs"]:
        if len(d["layers"]) != 3 or not d["baseSrc"].startswith("data:image/png;base64,") or not d["origSrc"].startswith("data:image/jpeg;base64,"):
            raise AssertionError(f"05 bad embedded record for {d.get('id')}")
        for layer in d["layers"]:
            if not layer["src"].startswith("data:image/png;base64,") or not layer["thumb"].startswith("data:image/png;base64,"):
                raise AssertionError(f"05 layer {layer.get('id')} is not an embedded PNG")
    return {"html": "movable/work/staging/movable_workbench.html", "bytes": path.stat().st_size,
            "designs": len(wb["designs"]), "layers": sum(len(d["layers"]) for d in wb["designs"]),
            "embedded_image_slots": 5 + 5 + 15 + 15, "sha256": sha256_file(path),
            "workbench_source": "web/workbench/{template.html,app.css,app.js}"}


def _verify_viewer(workspace: Path, fixture: Path) -> dict:
    work = workspace / "movable" / "work"
    output = work / "staging" / "五款非对称头盔_三维查看器.html"
    html = output.read_text(encoding="utf-8")
    report = json.loads((work / "viewer_report.json").read_text(encoding="utf-8"))
    if report.get("embedded_count") != 200 or len(report.get("fallback_stats", [])) != 15:
        raise AssertionError("06 report does not show 200 embedded textures + 15 fallbacks")
    m_emb = re.search(r"const embeddedAsymAssets=(\{.*?\});\nconst fallbackAssets=", html, re.S)
    m_fb = re.search(r"const fallbackAssets=(\{.*?\});\nconst largeElements=", html, re.S)
    if not m_emb or not m_fb:
        raise AssertionError("06 output lost embeddedAsymAssets/fallbackAssets data blocks")
    emb = json.loads(m_emb.group(1).replace("<\\/", "</"))
    fb = json.loads(m_fb.group(1).replace("<\\/", "</"))
    if len(emb) != 200 or not all(v.startswith("data:image/jpeg;base64,") for v in emb.values()):
        raise AssertionError("06 embedded map is not 200 JPEG data URIs")
    if sorted(emb) != sorted(texture_keys()):
        raise AssertionError("06 embedded key set differs from deliveries")
    if len(fb) != 5 or any(set(fb[s]) != {"R", "L", "T"} for s in STYLES):
        raise AssertionError("06 fallback map is not 5x3")
    with Image.open(io.BytesIO(base64.b64decode(emb["02/shell/H02R.png"].split(",", 1)[1]))) as im:
        h02r_size = list(im.size)
    if h02r_size != [900, 360]:
        raise AssertionError(f"06 H02R resized size {h02r_size} != [900, 360]")
    markers = {
        "workbench_overlay": 'id="workbenchOverlay"' in html,
        "workbench_iframe": 'id="workbenchFrame"' in html,
        "open_workbench_button": 'id="openWorkbench"' in html,
        "old_editor_hidden": 'id="openElementEditor" aria-hidden="true" tabindex="-1"' in html and "#openElementEditor{display:none!important}" in html,
        "iframe_src_query": "movable_workbench.html?embed=1&design=" in html,
        "set_design_message": "movable-workbench:set-design" in html,
        "switch_design_message": "movable-workbench:switch-design" in html,
        "request_return_message": "movable-workbench:request-return" in html,
        "state_bridge": "window.__HELMET_VIEWER__" in html,
        "design_query": "new URLSearchParams(location.search).get('design')" in html,
        "header_updated": "贴图已含中缝优化" in html,
        "old_guide_replaced": "本页为单文件离线预览，内嵌 900 px 缩略贴图" not in html,
        "workbench_sibling_exists": (output.parent / "movable_workbench.html").is_file(),
    }
    missing = [name for name, ok in markers.items() if not ok]
    if missing:
        raise AssertionError(f"06 output missing integration markers: {missing}")
    return {"html": "movable/work/staging/五款非对称头盔_三维查看器.html", "bytes": output.stat().st_size,
            "sha256": sha256_file(output), "report": "movable/work/viewer_report.json",
            "source": report.get("source"), "source_kind": report.get("source_kind"),
            "fixture_bytes": fixture.stat().st_size, "embedded_count": len(emb), "fallback_count": 15,
            "fallback_stats": len(report.get("fallback_stats", [])),
            "significant_embedded_changes": report.get("embedded_significant_changes"),
            "h02r_size": h02r_size, "markers": markers}


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="writable run workspace (default: examples/out/production_movable)")
    ap.add_argument("--real-sd", action="store_true", help="use the real local diffusers SD1.5 backend (slow; requires GPU + weights)")
    ap.add_argument("--sd-model", default="", help="local diffusers model directory (default: 03's HELMET_SD_MODEL / system-temp default)")
    ap.add_argument("--steps", type=int, default=32, help="SD inference steps (recorded for the deterministic backend; not used)")
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED, help="base seed (design i uses seed+i)")
    ap.add_argument("--viewer-fixture", default=str(DEFAULT_VIEWER_FIXTURE), help="neutral viewer fixture HTML for stage 06")
    ap.add_argument("--emit-viewer-fixture", metavar="PATH", default="", help="regenerate the neutral viewer fixture HTML at PATH and exit")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.emit_viewer_fixture:
        emit_viewer_fixture(Path(args.emit_viewer_fixture).resolve())
        return 0

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    out = Path(args.out).resolve()
    fixture = Path(args.viewer_fixture).resolve()
    backend = "sd" if args.real_sd else "deterministic"
    missing_scripts = [name for name in SCRIPT_NAMES.values() if not (SCRIPTS_DIR / name).is_file()]
    if missing_scripts:
        raise SystemExit(f"missing reference scripts: {missing_scripts}")
    if not fixture.is_file():
        raise SystemExit(f"neutral viewer fixture not found: {fixture}; regenerate with --emit-viewer-fixture")
    for name in ("template.html", "app.css", "app.js"):
        if not (WORKBENCH_SRC / name).is_file():
            raise SystemExit(f"public workbench source missing: {WORKBENCH_SRC / name}")

    out.mkdir(parents=True, exist_ok=True)
    movable = out / "movable"
    logs = out / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    prompts_path = out / "prompts.json"
    _write_json(prompts_path, {"prompts": PROMPTS, "neg": NEGATIVES})

    print(f"[production] backend={backend} workspace={out}", flush=True)
    t0 = time.perf_counter()
    build_artwork_fixture(out)
    t_art = time.perf_counter() - t0
    print(f"[fixture] 5 neutral artworks + 15 masks in {t_art:.2f}s", flush=True)
    t1 = time.perf_counter()
    build_deliveries(out)
    t_deliv = time.perf_counter() - t1
    print(f"[fixture] 200 neutral textures + 15 assemblies in {t_deliv:.2f}s", flush=True)

    env = os.environ.copy()
    env.update({
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
        "HELMET_WORKSPACE": str(out),
        "HELMET_MOVABLE_DIR": str(movable),
        "HELMET_PROMPTS_JSON": str(prompts_path),
        "HELMET_INPAINT_BACKEND": backend,
        "HELMET_WORKBENCH_SRC": str(WORKBENCH_SRC),
        "HELMET_VIEWER_FIXTURE": str(fixture),
    })
    if args.sd_model:
        env["HELMET_SD_MODEL"] = str(Path(args.sd_model).resolve())

    commands: list[dict] = []
    # A new runner invocation starts with a clean 03 report; stage 03 itself then
    # merges its three tag/dilation groups into the same report.
    stale_fill_report = movable / "work" / "fill" / "sd_report.json"
    if stale_fill_report.exists():
        stale_fill_report.unlink()
    # --- 03: three invocations reproduce the tag/dilation groups 04 expects ---
    for designs in FILL_GROUPS:
        tag = TAG_DILATE[designs[0]][0]
        assert all(TAG_DILATE[i][0] == tag for i in designs)
        dilate_map = ",".join(f"{i}:{TAG_DILATE[i][1]}" for i in designs)
        cmd_args = ["--only", *[str(i) for i in designs], "--tag", tag, "--dilate-map", dilate_map,
                    "--steps", str(args.steps), "--seed", str(args.seed), "--width", "1024", "--height", "816"]
        commands.append(_run_logged(f"03 fill tag={tag} designs={list(designs)}", cmd_args, env,
                                    logs / f"03_{tag}.log", SCRIPT_NAMES["03"], "03", tag))
    commands.append(_run_logged("04 build movable assets", [], env, logs / "04.log", SCRIPT_NAMES["04"], "04", "main"))
    commands.append(_run_logged("05 build offline workbench", [], env, logs / "05.log", SCRIPT_NAMES["05"], "05", "main"))
    commands.append(_run_logged("06 integrate viewer", [], env, logs / "06.log", SCRIPT_NAMES["06"], "06", "main"))

    evidence = {
        "fill": _verify_fill(out, backend),
        "assets": _verify_assets(out, backend),
        "workbench": _verify_workbench(out),
        "viewer": _verify_viewer(out, fixture),
    }
    total_seconds = time.perf_counter() - t0
    summary = {
        "schema": "helmet-production-movable-run/1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "backend": backend,
        "real_sd": bool(args.real_sd),
        "workspace": str(out),
        "python": sys.version.split()[0],
        "total_seconds": round(total_seconds, 3),
        "fixture_seconds": {"artwork_and_masks": round(t_art, 3), "deliveries": round(t_deliv, 3)},
        "fixture": {
            "artwork": "new neutral procedural gradients + abstract geometric elements",
            "designs": 5, "elements_per_design": 3, "canvas": list(CANVAS),
            "prompt_file": "prompts.json", "prompt_source": "HELMET_PROMPTS_JSON",
            "prompts_neutral": True,
            "viewer_fixture": _relative(fixture), "viewer_fixture_bytes": fixture.stat().st_size,
            "viewer_fixture_note": "minimal 2D marker-compatible placeholder; old embedded/fallback images are neutral placeholders, not historical assets",
        },
        "commands": commands,
        "stages": {
            "03": evidence["fill"],
            "04": evidence["assets"],
            "05": evidence["workbench"],
            "06": evidence["viewer"],
        },
    }
    report_path = out / "production_report.json"
    _write_json(report_path, summary)
    print(f"[production] complete: backend={backend}, 5 designs, 15 layers, 200 textures, 15 fallbacks, "
          f"total={total_seconds:.2f}s, report={report_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
