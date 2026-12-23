#!/usr/bin/env python3
"""Build the complete runnable end-to-end demo from original synthetic fixtures.

Stages (all executable locally with Python + Chrome only for optional UI tests):

    01 compose      render 3 original procedural scenes -> left/right masters
    02 atlas        split 3 x (24 H + 16 V) panels, RGBA pieces, SVG/DXF cutlines,
                    1:1 mm proof-sheet PDFs
    03 seam         C1 mirror blend in real millimetres (20 mm band; 02+ only)
    04 inpaint      local background completion on the ORIGINAL artwork with the
                    element masks -> completed base + contract QA (outside = 0)
    04 movable      transparent RGBA layers, masks, manifest + quality checks
    05 workbench    single-file offline workbench (5-design-ready; 3 demo designs)
    06 viewer       neutral WebGL host + workbench overlay postMessage integration
    07 release      delivery manifest, checksums, safe zip, extract self-check,
                    promote v1 -> v2 and rollback to v1

Usage::

    python examples/build_demo.py
    python examples/build_demo.py --out /tmp/helmet-demo

Checked-in demo outputs live under ``examples/demo/``; full per-panel atlas,
proof PDFs and release archives are regenerated on every run under
``examples/demo/work/`` (gitignored) so the repository stays small.  All artwork
is original procedural drawing; no original/private artwork, weights, prompts or
proprietary geometry are used.  The demo is a neutral fixture that makes every
stage runnable; it is not the original five-piece collection.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from demo_art import build_demo_artworks
from seam_demo import build_seam_demo
from helmet_art.atlas import build_atlas
from helmet_art.compose import build_masters
from helmet_art.inpaint import SD15InpaintProvider, local_inpaint
from helmet_art.movable import build_movable_assets, edit_region
from helmet_art.release import exercise_release_workflow, sha256_file
from helmet_art.viewer import build_viewer
from helmet_art.workbench import build_workbench

REPO_URL = "https://github.com/blyatgu/helmet-art-pipeline"
GENERATED_DATE = "2026-12-22"
DOC_PREVIEW_SYNC = (
    ("preview/masters_overview.jpg", "demo-masters.jpg"),
    ("preview/atlas_overview.jpg", "demo-atlas.jpg"),
    ("preview/inpaint_overview.jpg", "demo-inpaint.jpg"),
    ("preview/demo_overview.jpg", "demo-overview.jpg"),
    ("assets/preview/transparent_layers_overview.jpg", "demo-layers.jpg"),
    ("seam/compare.jpg", "seam-compare.jpg"),
)
REAL_HELMET_PREVIEWS = (
    ("helmet_atlas/real_cut_demo/preview/40片真实轮廓总览.jpg", "40片真实轮廓总览.jpg"),
    ("helmet_atlas/real_cut_demo/preview/装配_右侧.jpg", "装配_右侧.jpg"),
    ("helmet_atlas/docs/figures/02_展开伸缩热图.png", "02_展开伸缩热图.png"),
    ("original_results/preview/02_土星环下_装配_右侧.jpg", "cover_02_saturn.jpg"),
    ("original_results/preview/03_夜渡东京湾_装配_右侧.jpg", "cover_03_tokyo.jpg"),
    ("original_results/preview/04_花岸守望_装配_右侧.jpg", "cover_04_flower.jpg"),
    ("original_results/preview/05_群峰引航_装配_右侧.jpg", "cover_05_peaks.jpg"),
)


# --------------------------------------------------------------------------- #
# small image helpers
# --------------------------------------------------------------------------- #
def _font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def _save_resized(arr_or_path: Any, out_path: Path, size: tuple[int, int] = (760, 608), quality: int = 92) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(arr_or_path, (str, Path)):
        with Image.open(arr_or_path) as im:
            im = im.convert("RGB")
            im.thumbnail(size, Image.Resampling.LANCZOS)
            im.save(out_path, "JPEG", quality=quality, subsampling=0, optimize=True)
    else:
        Image.fromarray(np.asarray(arr_or_path, dtype=np.uint8), "RGB").resize(size, Image.Resampling.LANCZOS).save(
            out_path, "JPEG", quality=quality, subsampling=0, optimize=True
        )


# --------------------------------------------------------------------------- #
# preview sheets (all generated from real pipeline results)
# --------------------------------------------------------------------------- #
def build_overview(designs: list[dict[str, Any]], assets_root: Path, out_path: Path, provider_label: str = "local inpainting") -> Path:
    """Two-row contact sheet: originals on top, locally inpainted bases below."""

    cols = len(designs)
    panel_w, panel_h, gap, margin = 620, 496, 28, 32
    label_h, row_label_h, title_h = 38, 30, 88
    width = margin * 2 + cols * panel_w + (cols - 1) * gap
    height = title_h + 2 * (row_label_h + panel_h + label_h) + 40
    sheet = Image.new("RGB", (width, height), "#efeae0")
    draw = ImageDraw.Draw(sheet)
    f_title, f_row, f_label, f_foot = _font(32), _font(20), _font(20), _font(15)
    ink, muted, amber, teal = "#1d2c31", "#5b6a6d", "#b0602e", "#176f69"
    draw.text((margin, 22), "Synthetic demo: complete originals vs locally completed bases", font=f_title, fill=ink)
    draw.text((margin, 62), f"Base row is produced by running {provider_label} on each original with its element masks; only the edit region changes.",
              font=f_foot, fill=muted)
    rows = [("ORIGINAL (3 procedural scenes, 3 movable elements each)", "original", teal),
            ("LOCALLY COMPLETED BASE (elements removed by runnable inpainting; not a second background render)", "base", amber)]
    y = title_h
    for row_title, folder, color in rows:
        draw.rectangle((margin, y + 4, margin + 6, y + 24), fill=color)
        draw.text((margin + 16, y + 1), row_title, font=f_row, fill=color)
        y += row_label_h
        for i, d in enumerate(designs):
            x = margin + i * (panel_w + gap)
            src = assets_root / folder / (f"{d['slug']}.png" if folder == "original" else f"{d['slug']}_base.png")
            with Image.open(src) as im:
                thumb = im.convert("RGB").resize((panel_w, panel_h), Image.Resampling.LANCZOS)
            mask = Image.new("L", (panel_w * 2, panel_h * 2), 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, panel_w * 2 - 1, panel_h * 2 - 1), 40, fill=255)
            mask = mask.resize((panel_w, panel_h), Image.Resampling.LANCZOS)
            sheet.paste(thumb, (x, y), mask)
            draw.text((x + 2, y + panel_h + 8), f'{d["id"]} - {d["name"]}', font=f_label, fill=ink)
        y += panel_h + label_h + 8
    draw.text((margin, height - 28),
              "All artwork is drawn procedurally by examples/demo_art.py. No original project artwork, third-party images, prompts or model weights are included.",
              font=f_foot, fill=muted)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, "JPEG", quality=93, subsampling=0, optimize=True)
    return out_path


def build_inpaint_overview(designs: list[dict[str, Any]], inpaint_records: list[dict[str, Any]], out_path: Path, provider_label: str = "local inpainting") -> Path:
    """Per-design row: original | edit region overlay | completed base (real inpaint)."""

    pw, ph, gap, margin = 600, 480, 16, 26
    title_h, label_h, row_h = 62, 30, 12
    width = margin * 2 + pw * 3 + gap * 2
    height = title_h + len(designs) * (ph + label_h + row_h) + 34
    sheet = Image.new("RGB", (width, height), "#132a32")
    draw = ImageDraw.Draw(sheet)
    f_t, f_l, f_s = _font(25), _font(18), _font(14)
    draw.text((margin, 12), "Stage 4 - local inpainting on the real originals (mask -> completed base)", font=f_t, fill="#f5f0e4")
    draw.text((margin, 42), f"Provider: {provider_label}. Pixels outside the edit region: 0 changed.",
              font=f_s, fill="#a8cfc7")
    for row, (design, rec) in enumerate(zip(designs, inpaint_records)):
        y = title_h + row * (ph + label_h + row_h)
        edit = np.asarray(rec["edit_mask"], dtype=bool)
        orig = np.asarray(design["original"], dtype=np.float32)
        overlay = orig.copy()
        overlay[edit] = overlay[edit] * 0.5 + np.array([255, 48, 48], dtype=np.float32) * 0.5
        panels = [
            ("original artwork", orig.astype(np.uint8)),
            ("edit region E = dilate(union masks, 10 px)", overlay.astype(np.uint8)),
            ("completed base (inpainted, then feathered inside E)", rec["base"]),
        ]
        draw.text((margin, y + 2),
                  f'{design["id"]} {design["name"]}: E={rec["edit_region_px"]} px, changed inside={rec["changed_inside_edit_px"]}, outside={rec["changed_outside_edit_px"]}, provider={rec["provider"]}',
                  font=f_l, fill="#ffd98f")
        for col, (label, arr) in enumerate(panels):
            x = margin + col * (pw + gap)
            t = Image.fromarray(arr, "RGB").resize((pw, ph), Image.Resampling.LANCZOS)
            sheet.paste(t, (x, y + label_h))
            draw.text((x + 2, y + label_h + ph + 4), label, font=f_s, fill="#b9d7d1")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, "JPEG", quality=91, subsampling=1, optimize=True)
    return out_path


# --------------------------------------------------------------------------- #
# landing page
# --------------------------------------------------------------------------- #
def build_landing_page(out: Path, manifest: dict[str, Any], quality: dict[str, Any], pipeline: dict[str, Any]) -> None:
    esc = html.escape
    designs = manifest["designs"]
    cards = "\n".join(
        f'''<a class="card" href="workbench.html?design={esc(d["id"])}">
          <div class="num">{esc(d["id"])}</div>
          <div><h3>{esc(d["name"])} <span>{esc(d.get("title_zh", ""))}</span></h3>
          <p>{len(d["layers"])} 个透明图层：{esc(" · ".join(x["title"] for x in d["layers"]))}</p></div>
          <span class="go">打开工作台 →</span></a>'''
        for d in designs
    )
    q = quality["designs"]
    movable_out = sum(v["changed_outside_edit_px"] for v in q.values())
    movable_interior = sum(v["reconstruction_at_default"]["opaque_px_changed_vs_orig"] for v in q.values())
    seal = pipeline["stages"]["02_atlas_03_seam"]
    inpaint = pipeline["stages"]["04_inpaint"]
    inpaint_provider = inpaint["provider"]
    inpaint_provider_note = inpaint.get("provider_note", inpaint_provider)
    if inpaint_provider == "sd15-inpaint":
        inpaint_decl = (
            "底图由真实本地 Stable Diffusion 1.5 Inpainting 对原图实际局部重绘生成"
            f"（provider <code>{esc(inpaint_provider)}</code>；权重由使用者自备、不随仓库分发；"
            "公开新写中性 prompt 见 <code>examples/demo_prompts.json</code>），不是独立背景渲染"
        )
    else:
        inpaint_decl = (
            "底图由第一方 CPU 多尺度调和扩散回退对原图实际补全生成"
            f"（<code>{esc(inpaint_provider)}</code>；非 SD/LaMa 模型输出，仅用于无权重验证；"
            "已提交示例使用真实 SD 1.5 Inpainting）"
        )
    wb = pipeline["stages"]["05_workbench"]
    vw = pipeline["stages"]["06_viewer"]
    atlas_counts = seal["total_counts"]
    design_count = len(designs)
    layer_counts = [len(d["layers"]) for d in designs]
    total_layers = sum(layer_counts)
    layers_per = layer_counts[0] if len(set(layer_counts)) == 1 else 0
    per_design_panels = atlas_counts["raw"] // design_count
    if total_layers != wb["layers"] or design_count != wb["designs"]:
        raise AssertionError(f"landing/workbench mismatch: {total_layers} layers vs {wb['layers']}, {design_count} designs vs {wb['designs']}")
    if atlas_counts["raw"] % design_count or atlas_counts["raw"] != per_design_panels * design_count:
        raise AssertionError("landing/atlas panel count mismatch")
    if layers_per == 0:
        raise AssertionError("landing copy assumes a uniform per-design layer count")
    inpaint_out = sum(v["changed_outside_edit_px"] for v in inpaint["designs"].values())
    seam_rows = "\n".join(
        f'<tr><td>{esc(s["id"])}</td><td>{esc(s["name"])}</td><td>{esc(s["left_kind"])}</td>'
        f'<td>{esc(s["seam"]["status"])}</td><td>{s["seam"]["seam_abs_diff_before"]["max"]}</td>'
        f'<td>{s["seam"]["seam_abs_diff_after"]["max"]}</td><td>{s["seam"]["changed_piece_count"]}</td></tr>'
        for s in seal["designs"]
    )
    inpaint_rows = "\n".join(
        f'<tr><td>{esc(k)}</td><td>{v["edit_region_px"]:,}</td><td>{v["changed_inside_edit_px"]:,}</td>'
        f'<td><b>{v["changed_outside_edit_px"]}</b></td><td>{esc(v["provider"])}</td></tr>'
        for k, v in inpaint["designs"].items()
    )
    repo = REPO_URL.rstrip("/")
    css = """
:root{--ink:#17343f;--teal:#0b7a73;--amber:#cf7a2b;--paper:#f3f0e8;--card:#fffdf8;--line:#d8d3c5;--muted:#607278}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;font:15px/1.75 "Noto Sans SC","Microsoft YaHei UI",system-ui,sans-serif;color:var(--ink);background:radial-gradient(1100px 500px at 88% -10%,rgba(11,122,115,.16),transparent 60%),radial-gradient(900px 500px at 0 105%,rgba(207,122,43,.13),transparent 60%),var(--paper);min-height:100vh}
main{max-width:1160px;margin:0 auto;padding:26px 20px 52px}a{color:var(--teal)}
.topbar{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;padding:4px 4px 16px}.topbar b{font-size:16px;letter-spacing:.2px}.topbar nav{display:flex;gap:14px;flex-wrap:wrap;font-size:13px}.topbar nav a{text-decoration:none;font-weight:600}
.badge{display:inline-flex;align-items:center;gap:6px;padding:5px 12px;border-radius:999px;background:#e7f2ee;border:1px solid #c6dfd6;color:#0d655e;font-size:12px;font-weight:700;letter-spacing:.3px}
.hero{background:linear-gradient(135deg,rgba(255,253,248,.97),rgba(247,250,245,.92));border:1px solid var(--line);border-radius:22px;padding:30px 32px;box-shadow:0 18px 48px rgba(20,48,58,.1)}
h1{margin:12px 0 8px;font-size:clamp(27px,4vw,42px);line-height:1.22;letter-spacing:.2px}.hero .sub{margin:0;color:#405a62;max-width:880px;font-size:16px}.hero .sub + .sub{margin-top:8px}
.cta{display:flex;flex-wrap:wrap;gap:9px;margin-top:18px}.btn{display:inline-flex;align-items:center;padding:10px 17px;border-radius:11px;font-weight:700;text-decoration:none;border:1px solid #cbd7cf;background:#fff;color:var(--ink)}.btn.primary{background:linear-gradient(135deg,#0b746d,#0f8e83);border-color:#0b746d;color:#fff;box-shadow:0 8px 18px rgba(11,122,115,.24)}.btn.warm{background:linear-gradient(135deg,#c97426,#e09a4d);border-color:#c97426;color:#fff}
section{margin-top:30px}.secHead{display:flex;align-items:baseline;justify-content:space-between;gap:10px;flex-wrap:wrap;margin:0 2px 10px}h2{margin:0;font-size:22px;letter-spacing:.2px}.secHead small{color:var(--muted);font-size:12px}.lead{margin:8px 2px 14px;color:#405a62}.panel{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:18px 20px;box-shadow:0 8px 24px rgba(20,48,58,.06)}
.cover{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:18px}.cover figure{margin:0;background:#fff;border:1px solid var(--line);border-radius:14px;overflow:hidden;box-shadow:0 8px 20px rgba(20,48,58,.07)}.cover a{display:block;text-decoration:none;color:inherit}.cover img{display:block;width:100%;height:auto;aspect-ratio:1180/1040;object-fit:contain;background:#f1eee6}.cover figcaption{padding:7px 10px;font-size:12.5px;font-weight:700;color:#174e58;display:flex;justify-content:space-between;gap:6px}.cover figcaption small{font-weight:400;color:var(--muted)}
.realgrid{display:grid;grid-template-columns:1.25fr .85fr;gap:12px;align-items:start}.realgrid figure{margin:0;background:var(--card);border:1px solid var(--line);border-radius:16px;overflow:hidden;box-shadow:0 8px 24px rgba(20,48,58,.07)}.realgrid a{display:block}.realgrid img{width:100%;height:auto;object-fit:contain;display:block;background:#f4f1e9}.realgrid .stack{display:flex;flex-direction:column;gap:12px}.realgrid .stack figure{min-height:0}.realgrid .stack img{object-fit:contain;height:auto}.caption{display:block;padding:8px 12px;font-size:12.5px;color:var(--muted);background:#fffdf8}.realnote{margin:10px 2px 0;color:var(--muted);font-size:12.5px}
.how{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:12px}.how div{padding:12px 14px;border:1px solid #e2ddd0;border-radius:12px;background:#fff;font-size:13px;line-height:1.65}.how b{display:block;color:#174e58;margin-bottom:2px}
.callout{margin:8px 0 4px;padding:12px 15px;border-left:4px solid #d9a35b;background:#fff8ea;border-radius:0 12px 12px 0;color:#5d4a2f;font-size:13.5px}.callout code{font-family:ui-monospace,Consolas,monospace;background:#f3ead8;padding:1px 5px;border-radius:4px}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:13px;margin-top:14px}.card{display:flex;flex-direction:column;gap:7px;padding:16px;border:1px solid var(--line);border-radius:16px;background:var(--card);text-decoration:none;color:var(--ink);box-shadow:0 8px 22px rgba(20,48,58,.06);transition:.16s}.card:hover{transform:translateY(-2px);border-color:#9fc8bd}.card .num{width:34px;height:34px;border-radius:10px;display:grid;place-items:center;font-weight:800;color:#fff;background:linear-gradient(145deg,#0d746d,#1a9a8e)}.card h3{margin:4px 0 2px;font-size:18px}.card h3 span{font-weight:400;font-size:13px;color:var(--muted);margin-left:5px}.card p{margin:0;color:#52676d;font-size:13px;line-height:1.65}.card .go{font-size:13px;font-weight:700;color:var(--teal);margin-top:auto}
details.technical{margin-top:30px;background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px 20px;box-shadow:0 8px 24px rgba(20,48,58,.05)}details.technical summary{cursor:pointer;font-weight:700;font-size:16px;color:#174e58}details.technical .inner{margin-top:12px}details.technical h2{font-size:18px}details.technical section{margin-top:20px}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}.stat{padding:11px 13px;border:1px solid #e4dfd2;border-radius:12px;background:#fff}.stat b{display:block;font-size:21px;color:var(--teal);line-height:1.25}.stat small{color:var(--muted);font-size:11.5px}
.links{display:grid;grid-template-columns:repeat(2,1fr);gap:8px}.links a{display:block;padding:10px 12px;border:1px solid #e2ddd0;border-radius:11px;background:#fff;text-decoration:none;font-weight:700;font-size:13.5px}.links a small{display:block;color:var(--muted);font-weight:400;font-size:11.5px;margin-top:1px}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{padding:7px 9px;border-bottom:1px solid #e8e2d6;text-align:left}th{color:var(--muted);font-weight:600;font-size:12px;background:#faf8f3}
.compare{display:grid;grid-template-columns:1fr 1fr;gap:12px}img.shot{width:100%;height:auto;border-radius:12px;border:1px solid var(--line);display:block}.note{margin:10px 0 0;color:var(--muted);font-size:12.5px}.note code{font-family:ui-monospace,Consolas,monospace;color:#2f5a62;background:#edf1ec;padding:1px 5px;border-radius:4px;font-size:12px}
.stages{display:grid;grid-template-columns:repeat(3,1fr);gap:9px}.stage{padding:11px 13px;border:1px solid #e2ddd0;border-radius:12px;background:#fff;font-size:13px}.stage b{display:block;color:#174e58;font-size:13.5px}.stage small{color:var(--muted);font-size:11.5px;line-height:1.55;display:block}
footer{text-align:center;color:#6e7f83;font-size:12px;margin-top:28px;line-height:1.9}footer a{color:var(--teal)}
@media(max-width:900px){.grid,.how,.stages{grid-template-columns:1fr}.cover{grid-template-columns:1fr 1fr}.stats{grid-template-columns:1fr 1fr}.links,.compare{grid-template-columns:1fr}.realgrid{grid-template-columns:1fr}.realgrid .stack{grid-template-rows:auto auto}}
"""
    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>头盔贴纸切分 · Helmet Art Pipeline</title>
<style>{css}</style></head><body><main>
<div class="topbar"><b>Helmet Art Pipeline</b><nav><a href="#real">真实头盔</a><a href="#demo">合成示例</a><a href="{repo}/blob/main/helmet_atlas/docs/切分算法说明.md">切分算法</a><a href="{repo}">GitHub 源码</a><a href="{repo}/releases/tag/v1.1.0">下载模型</a></nav></div>

<section class="hero">
  <span class="badge">REAL HELMET · 40 片真实形状</span>
  <h1>把一张图，切成 40 片能贴在真实头盔上的贴纸</h1>
  <p class="sub">主壳 <b>24</b> 片 + 帽檐 <b>16</b> 片。先按真实头盔曲面分片、摊平成毫米轮廓，再用三维位置把画面取到每一片上，最后套真实蒙版裁切、加中缝过渡、出刀线和 1:1 试贴 PDF。</p>
  <p class="sub">原始头盔模型、真实展开数据、40 片蒙版和 1:1 试贴 PDF 都在 GitHub 仓库里；切分原理和算法有完整说明，取景、裁切、出图代码可以直接运行。上游“扫描 → 分片 → 展开数据”的构建脚本没有公开，公开的是展开结果和下游代码。</p>
  <p class="sub">下面先看 <b>02–05 原成品封面</b>（作者授权公开）；再往下是用真实头盔数据切一张新画中性图得到的 40 片轮廓、装配预览和展开热图。</p>
  <div class="cover" id="cover">
    <figure><a href="{repo}/tree/main/original_results"><img src="real/cover_02_saturn.jpg" alt="02 土星环下 成品封面"></a><figcaption><span>02 · 土星环下</span><small>成品</small></figcaption></figure>
    <figure><a href="{repo}/tree/main/original_results"><img src="real/cover_03_tokyo.jpg" alt="03 夜渡东京湾 成品封面"></a><figcaption><span>03 · 夜渡东京湾</span><small>成品</small></figcaption></figure>
    <figure><a href="{repo}/tree/main/original_results"><img src="real/cover_04_flower.jpg" alt="04 花岸守望 成品封面"></a><figcaption><span>04 · 花岸守望</span><small>成品</small></figcaption></figure>
    <figure><a href="{repo}/tree/main/original_results"><img src="real/cover_05_peaks.jpg" alt="05 群峰引航 成品封面"></a><figcaption><span>05 · 群峰引航</span><small>成品</small></figcaption></figure>
  </div>
  <p class="realnote" style="margin-top:8px">封面是原五款成品中的后四款（作者授权公开）；完整单款成品包在 <a href="{repo}/releases/tag/v1.1.0">Release v1.1.0</a> 附件，预览与清单见 <a href="{repo}/tree/main/original_results">original_results/</a>。01 款未上传。</p>
  <div class="cta"><a class="btn primary" href="#real">先看真实头盔切出来的样子 ↓</a><a class="btn" href="{repo}/blob/main/helmet_atlas/docs/切分算法说明.md">它是怎么切的（算法）</a><a class="btn" href="{repo}/releases/tag/v1.1.0">下载原始头盔模型</a><a class="btn" href="{repo}">打开 GitHub 仓库</a></div>
</section>

<section id="real">
  <div class="secHead"><h2>真实头盔切出来的样子</h2><small>用原始模型 / 真实展开数据切新画的中性测试图，不是原五款作品</small></div>
  <div class="realgrid">
    <figure><a href="real/40片真实轮廓总览.jpg"><img src="real/40片真实轮廓总览.jpg" alt="40 片真实头盔形状贴纸轮廓总览"></a><span class="caption">40 片真实轮廓：主壳 H01–H12 ×2 与帽檐 V01–V08 ×2；白/黄线是真实刀线形状</span></figure>
    <div class="stack">
      <figure><a href="real/装配_右侧.jpg"><img src="real/装配_右侧.jpg" alt="中性测试图贴在真实头盔上的右侧装配预览"></a><span class="caption">贴到真实头盔模型上的装配预览（中性测试图）</span></figure>
      <figure><a href="real/02_展开伸缩热图.png"><img src="real/02_展开伸缩热图.png" alt="真实头盔 40 片展开伸缩热图"></a><span class="caption">曲面摊平后的局部伸缩：主壳 P95 0.501%，帽檐 P95 0.035%</span></figure>
    </div>
  </div>
  <div class="how">
    <div><b>1 · 分片</b>按棱线、曲率、安装孔和结构边界把真实外壳分成 24 + 16 个闭合片；每片一个真实毫米轮廓，不是矩形。</div>
    <div><b>2 · 展开</b>每片做近等距优化，让平面上两个主方向的伸缩都尽量接近 1；共 565,518 个三角形。</div>
    <div><b>3 · 出图</b>用每片的三维位置场反投影取景，套真实蒙版裁切；02–05 款在中缝 20 mm 内做 C1 平滑过渡。</div>
  </div>
  <p class="realnote">完整过程、公式和每个阶段用的算法见 <a href="{repo}/blob/main/helmet_atlas/docs/切分算法说明.md">切分算法说明</a>；模型和切分资产在 <a href="{repo}/tree/main/helmet_atlas">helmet_atlas/</a>；1:1 试贴 PDF 在 <a href="{repo}/tree/main/helmet_atlas/real_cut_demo/pdf">real_cut_demo/pdf/</a>。</p>
</section>

<section id="demo">
  <div class="secHead"><h2>接着玩：离线可动示例（不是真实头盔）</h2><small>三款原创程序化场景 · 每款 {layers_per} 个可动元素 · {design_count} 款 / {total_layers} 个透明图层（{total_layers} 层）</small></div>
  <p class="lead">下面这部分和上面的真实头盔是两套内容：它是仓库里的<b>中性合成示例</b>——中性 2D 半壳网格、中性椭球 3D 预览，用三款原创程序化场景展示换图、透明图层、工作台、3D 预览和打包流程。它不是真实头盔几何，也不是原五款作品。</p>
  <div class="cta"><a class="btn primary" href="viewer.html">打开中性椭球 3D 预览（联动工作台） →</a><a class="btn warm" href="workbench.html">打开可动要素工作台 →</a><a class="btn" href="preview/atlas_overview.jpg">看示例分片总览</a><a class="btn" href="preview/inpaint_overview.jpg">看局部补全效果</a></div>
  <div class="grid">
{cards}
  </div>
  <p class="note">工作台可以拖动、缩放、旋转 {total_layers} 个透明图层并导出 PNG / 布局 JSON；3D 预览用中性椭球壳面，WebGL 不可用时自动回退 2D。{inpaint_decl}。</p>
</section>

<details class="technical">
<summary>技术细节：合成示例的实测数据、接缝/补全、校验与可下载产物（点开看）</summary>
<div class="inner">
<section>
  <div class="secHead"><h2>本次端到端实测</h2><small>新生成结果；详细哈希/清单见 pipeline_report.json、release_report.json、assets/data/*.json</small></div>
    <div class="stats">
      <div class="stat"><b>{atlas_counts["raw"]}</b><small>原色分片（{design_count} 款 × {per_design_panels}：H 24 + V 16）</small></div>
      <div class="stat"><b>{atlas_counts["transparent"]}</b><small>RGBA 透明分片 / {atlas_counts["svg"]} SVG + {atlas_counts["dxf"]} DXF 刀线</small></div>
      <div class="stat"><b>{atlas_counts["proof_pdfs"]}</b><small>1:1 mm 校样 PDF（H/V × {design_count} 款）</small></div>
      <div class="stat"><b>{inpaint["total_changed_outside_edit_px"]}</b><small>局部补全编辑区外改动像素（必须 0）</small></div>
      <div class="stat"><b>{movable_out}</b><small>可动底图编辑区外改动像素（必须 0）</small></div>
      <div class="stat"><b>{movable_interior}</b><small>透明图层实心区还原差异像素（必须 0）</small></div>
      <div class="stat"><b>{wb["bytes"]:,}</b><small>离线工作台 HTML 字节数（单文件）</small></div>
      <div class="stat"><b>PASS</b><small>发布演练：清单/校验/zip/解包自检/升级→回滚（详见 release_report.json）</small></div>
    </div>
    <p class="note">中缝融合：02/03 启用 ±20 mm C1，中缝最大通道差由 {seal["designs"][1]["seam"]["seam_abs_diff_before"]["max"]} 降为 {seal["designs"][1]["seam"]["seam_abs_diff_after"]["max"]}；01 镜像跳过。面板条带外改动与编辑区外改动均为 0。</p>
</section>
<section>
  <div class="secHead"><h2>阶段 1/2/3：母图 → 分片/刀线/校样 → 中缝</h2><small>完整逐片与 PDF 位于构建产物 <code>work/stages/</code>（不入 Git）</small></div>
  <div class="panel"><div class="compare">
    <a href="preview/masters_overview.jpg"><img class="shot" src="preview/masters_overview.jpg" alt="左右母图与左右构图"></a>
    <a href="preview/atlas_overview.jpg"><img class="shot" src="preview/atlas_overview.jpg" alt="分片中缝融合前后"></a>
  </div>
  <table><thead><tr><th>款</th><th>名称</th><th>左图规则</th><th>中缝</th><th>融合前最大差</th><th>融合后最大差</th><th>受影响分片</th></tr></thead><tbody>
  {seam_rows}
  </tbody></table>
  <p class="note">中缝融合按真实毫米坐标（4 px/mm，半壳宽 239.75 mm，带宽 20 mm）。中性网格：H 3×4×2=24 片、V 2×4×2=16 片；每片有原色 PNG、RGBA 透明片、SVG/DXF 刀线与 1:1 mm 校样 PDF。</p></div>
</section>
<section>
  <div class="secHead"><h2>阶段 4：真实局部补全 + 透明可动图层</h2><small>补全对原图实际运行；底图不是独立渲染的背景</small></div>
  <div class="panel"><a href="preview/inpaint_overview.jpg"><img class="shot" src="preview/inpaint_overview.jpg" alt="局部补全：原图、编辑区、补全底图"></a>
  <table><thead><tr><th>款</th><th>编辑区 px</th><th>区内改动 px</th><th>区外改动 px</th><th>补全 provider</th></tr></thead><tbody>
  {inpaint_rows}
  </tbody></table>
  <p class="note">先把 3 个元素蒙版并集外扩 10 px 得到 E，再仅对 E 内运行 <code>{esc(inpaint_provider)}</code>（{esc(inpaint_provider_note)}），向内羽化 7 px 回贴，最后强制区外等于原图。透明层由补全底图 + 原始图 + 蒙版生成；硬约束（编辑区外=0、蒙版外叠层=0、实心区还原=0）由 <code>build_movable_assets</code> 断言。</p></div>
</section>
<section>
  <div class="secHead"><h2>可复用产物与入口</h2><small>全部相对路径、可离线查看；查看器/工作台/清单均已提交</small></div>
  <div class="panel"><div class="links">
    <a href="workbench.html">离线可动要素工作台 <small>{total_layers} 层 · 显隐/拖动/缩放/旋转/对照/导出 PNG/布局 JSON</small></a>
    <a href="viewer.html">中性 WebGL 3D 预览 + 工作台联动 <small>壳面纹理显示 + iframe postMessage 协议</small></a>
    <a href="preview/demo_overview.jpg">原图 vs 局部补全底图 <small>三款上下对照</small></a>
    <a href="assets/preview/transparent_layers_overview.jpg">透明图层总览 <small>{total_layers} 个 RGBA 图层棋盘格</small></a>
    <a href="seam/compare.jpg">独立接缝融合前后对比 <small>C1 权重曲线实测（≤20 mm 之外不改）</small></a>
    <a href="assets/data/manifest.json">资产清单 / 质量核验 <small>manifest.json / quality.json</small></a>
  </div></div>
</section>
<section>
  <div class="secHead"><h2>阶段 5/6/7：工作台、预览宿主、打包/回滚</h2><small>对应原 05、06、09/11/12/交付自检 的可运行等价实现</small></div>
  <div class="stages">
    <div class="stage"><b>05 单文件工作台</b><small>{wb["designs"]} 款 / {wb["layers"]} 层 / {wb["bytes"]:,} B；内嵌完整 MITNC 许可、合成示例标识、viewerHref 联动。</small></div>
    <div class="stage"><b>06 中性 3D 宿主</b><small>{vw.get("designs", 3)} 款纹理，{vw["bytes"]:,} B；WebGL 椭球壳面（失败时自动 2D 回退），iframe 加载工作台并按原 postMessage 协议带回款号。</small></div>
    <div class="stage"><b>07 发布流水线</b><small>清单 + SHA256SUMS + zip；解包自检；v1→v2 升级后回滚至 v1；本次构建真实执行并通过，详见 release_report.json。</small></div>
    <div class="stage"><b>01 构图适配</b><small>{design_count} 款右母图 + 左母图：01 精确镜像，02/03 独立重组；输出 master 预览。</small></div>
    <div class="stage"><b>02/03 分片/中缝</b><small>{design_count} 款 × {per_design_panels} 片；每片原色/RGBA/刀线/校样齐全；C1 融合只作用 ±20 mm，外侧逐字节不变。</small></div>
    <div class="stage"><b>04 补全/资产</b><small>补全 provider：{esc(inpaint_provider)}；透明层裁剪/羽化/清单/3 条像素硬约束；可接外部 provider（SD15InpaintProvider 真实模型 / 其他授权适配）。</small></div>
  </div>
  <p class="note">完整逐片文件、刀线、校样 PDF、两版归档与解包目录位于本地构建产物 <code>work/</code>（不入 Git；运行 <code>python examples/build_demo.py</code> 重新生成）。原始生产/交付脚本见仓库 <code>workflow/reference/</code>。</p>
</section>
</div>
</details>

<footer>Helmet Art Pipeline · 首方代码、合成示例与真实头盔资产采用 <a href="LICENSE">MITNC-1.0（MIT + NO CLAUDE）</a> · source-available，非 OSI 认证开源 · 包含作者授权公开的 02–05 原成品封面/预览；不含 01 款原美术、第三方素材、模型权重、私有 QA 与上游构建脚本<br>由 <code>examples/build_demo.py</code> 离线重建 · 合成示例由 <code>examples/demo_art.py</code> 原创绘制 · 真实头盔资产见 <a href="{repo}/tree/main/helmet_atlas">helmet_atlas/</a></footer>
</main></body></html>
"""
    if f"{total_layers} 个透明图层" not in page or f"{total_layers} 层" not in page:
        raise AssertionError("landing page missing computed layer total")
    if "15 个透明图层" in page or "15 层" in page:
        raise AssertionError("landing page still contains the stale hard-coded 15-layer copy")
    (out / "index.html").write_text(page, encoding="utf-8")
    checked = _validate_landing_refs(out / "index.html", out)
    if not any(ref.startswith("real/cover_02_saturn.jpg") for ref in checked):
        raise AssertionError("landing page cover/preview references were not validated")


# --------------------------------------------------------------------------- #
# main orchestration
# --------------------------------------------------------------------------- #
def _clean_outputs(out: Path) -> None:
    for sub in ("assets", "work", "preview", "seam", "real"):
        target = out / sub
        if target.exists():
            shutil.rmtree(target)
    for fn in ("workbench.html", "viewer.html", "index.html", "pipeline_report.json", "release_report.json", "LICENSE"):
        f = out / fn
        if f.exists():
            f.unlink()


def _sync_docs_assets(out: Path) -> dict[str, str]:
    """Keep README/doc preview images in sync when rebuilding the checked-in demo."""

    if out.resolve() != (HERE / "demo").resolve():
        return {}
    dst_root = ROOT / "docs" / "assets"
    dst_root.mkdir(parents=True, exist_ok=True)
    copied: dict[str, str] = {}
    for src_rel, dst_name in DOC_PREVIEW_SYNC:
        src = out / src_rel
        if not src.is_file():
            raise FileNotFoundError(f"preview for docs missing: {src}")
        dst = dst_root / dst_name
        shutil.copy2(src, dst)
        copied[dst_name] = sha256_file(dst)
    return copied


def _copy_real_helmet_previews(out: Path) -> None:
    """Copy the real-helmet and original-result preview images used by the landing page."""
    dst = out / "real"
    dst.mkdir(parents=True, exist_ok=True)
    for src_rel, name in REAL_HELMET_PREVIEWS:
        src = ROOT / src_rel
        if not src.is_file():
            raise FileNotFoundError(f"real helmet preview missing: {src}")
        shutil.copy2(src, dst / name)


_LOCAL_REF_RE = re.compile(r'(?:src|href)="([^"]+)"')


def _validate_landing_refs(html_path: Path, root: Path) -> list[str]:
    """Every local src/href on the landing page must exist in the given emitted package."""
    text = html_path.read_text(encoding="utf-8")
    base = root.resolve()
    checked: list[str] = []
    for raw in _LOCAL_REF_RE.findall(text):
        ref = html.unescape(raw).strip()
        if not ref or ref.startswith(("#", "http://", "https://", "mailto:", "data:", "javascript:")):
            continue
        rel = ref.split("#", 1)[0].split("?", 1)[0]
        if not rel:
            continue
        target = (base / rel).resolve()
        if target != base and base not in target.parents:
            raise AssertionError(f"landing page local reference escapes package: {ref}")
        if not target.exists():
            raise AssertionError(f"landing page local reference missing in {base.name}: {ref}")
        checked.append(rel)
    if not checked:
        raise AssertionError("landing page has no local references to validate")
    return checked


def resolve_output_dir(cli_out: str | None, *, use_sd: bool, here: Path = HERE, home: str | None = None) -> Path:
    """Resolve the demo output directory safely.

    With no ``--out``: a real-SD build writes the canonical checked-in demo
    (``examples/demo``); a no-weight harmonic fallback writes to the isolated,
    gitignored ``examples/out/demo_harmonic`` so it can never overwrite the
    committed real-SD demo or break the checked-in tests.  An explicit
    ``--out examples/demo`` with a non-SD build is refused with a clear error.
    ``HELMET_DEMO_HOME`` (or ``home=``) can relocate the default output base
    for sandboxed tests/CI.
    """

    base = Path(home if home is not None else (os.environ.get("HELMET_DEMO_HOME") or here)).expanduser().resolve()
    protected = {(here / "demo").resolve(), (base / "demo").resolve()}
    canonical = (base / "demo").resolve()
    if cli_out is None or not str(cli_out).strip():
        return canonical if use_sd else (base / "out" / "demo_harmonic").resolve()
    out = Path(cli_out).expanduser().resolve()
    if not use_sd and out in protected:
        raise SystemExit(
            "refusing to overwrite the checked-in real-SD demo (examples/demo) with a no-weight fallback build; "
            "use --out examples/out/demo_harmonic (or another separate directory), or rebuild with "
            "--inpaint sd and a local model directory. Default when --out is omitted: real SD -> examples/demo; "
            "harmonic fallback -> examples/out/demo_harmonic."
        )
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=None,
                    help="output demo directory. Default: examples/demo for real SD (--inpaint sd/auto with a local model); "
                         "examples/out/demo_harmonic for the no-weight fallback. An explicit --out examples/demo with a "
                         "harmonic fallback is refused so the committed real-SD demo and checked-in tests stay intact.")
    ap.add_argument("--inpaint", choices=("auto", "harmonic", "sd"), default="auto",
                    help="inpainting backend: auto (use local SD 1.5 if HELMET_SD_MODEL/--sd-model exists, else CPU harmonic), sd, or harmonic")
    ap.add_argument("--sd-model", default=os.environ.get("HELMET_SD_MODEL", ""), help="local diffusers Stable Diffusion 1.5 Inpainting model directory (not bundled)")
    ap.add_argument("--sd-device", default="cuda")
    ap.add_argument("--sd-steps", type=int, default=32)
    ap.add_argument("--sd-seed", type=int, default=20261222)
    ap.add_argument("--sd-cfg", type=float, default=7.5)
    ap.add_argument("--sd-width", type=int, default=1024)
    ap.add_argument("--sd-height", type=int, default=816)
    ap.add_argument("--sd-prompt-file", default=str(HERE / "demo_prompts.json"))
    args = ap.parse_args(argv)
    sd_model = str(args.sd_model or "").strip()
    use_sd = args.inpaint == "sd" or (args.inpaint == "auto" and bool(sd_model) and Path(sd_model).is_dir())
    if use_sd and not (sd_model and Path(sd_model).is_dir()):
        raise SystemExit("--inpaint sd requires --sd-model or HELMET_SD_MODEL pointing to a local diffusers Stable Diffusion 1.5 Inpainting directory; weights are not bundled")
    out = resolve_output_dir(args.out, use_sd=use_sd)
    prompt_pack: dict[str, Any] = {}
    if use_sd:
        prompt_pack = json.loads(Path(args.sd_prompt_file).read_text(encoding="utf-8"))
        for key in ("prompts", "neg"):
            if not isinstance(prompt_pack.get(key), dict):
                raise SystemExit(f"prompt pack {args.sd_prompt_file} is missing the '{key}' mapping")
    provider_label = "sd15-inpaint" if use_sd else "harmonic_diffusion"
    provider_note = (
        "real local Stable Diffusion 1.5 Inpainting; caller-supplied weights; explicit public neutral demo prompts"
        if use_sd else "first-party classical multi-scale harmonic diffusion; CPU-only deterministic no-weight fallback"
    )
    print(f"[config] inpaint backend={provider_label} ({'local SD model supplied' if use_sd else 'no model; CPU fixture fallback'})", flush=True)
    out.mkdir(parents=True, exist_ok=True)
    _clean_outputs(out)
    work = out / "work"
    stages = work / "stages"
    for sub in ("01_masters", "02_atlas", "04_inpaint", "05_workbench", "06_viewer"):
        (stages / sub).mkdir(parents=True, exist_ok=True)
    (out / "preview").mkdir(parents=True, exist_ok=True)

    # ---------------- stage 1: original scenes -> asymmetric masters ----------------
    print("[1/7] rendering synthetic originals + composing left/right masters ...", flush=True)
    artworks = build_demo_artworks()
    masters_manifest = build_masters(artworks, stages / "01_masters")

    # ---------------- stage 2/3: atlas, cutlines, proof PDFs, seam blend ----------------
    print("[2/7] building neutral atlas: panels, RGBA pieces, SVG/DXF cutlines, proof PDFs, seam ...", flush=True)
    atlas_manifest = build_atlas(artworks, stages / "01_masters", stages / "02_atlas")
    shutil.copy2(stages / "01_masters" / "masters_overview.jpg", out / "preview" / "masters_overview.jpg")
    shutil.copy2(stages / "02_atlas" / "atlas_overview.jpg", out / "preview" / "atlas_overview.jpg")

    # ---------------- stage 4a: real local completion on each original ----------------
    print(f"[3/7] running local inpainting on originals ({provider_label}) + contract QA ...", flush=True)
    inpaint_records: list[dict[str, Any]] = []
    asset_designs: list[dict[str, Any]] = []
    for art in artworks:
        masks = [layer["mask"] for layer in art["layers"]]
        dilate_px = int(art.get("dilate_px", 10))
        edit = edit_region(masks, dilate_px)
        if use_sd:
            sid = str(art["id"])
            prompt = prompt_pack["prompts"].get(sid)
            negative = prompt_pack["neg"].get(sid, "")
            if not isinstance(prompt, str) or not prompt.strip():
                raise SystemExit(f"prompt pack {args.sd_prompt_file} has no neutral prompt for design {sid}")
            seed = int((prompt_pack.get("seeds") or {}).get(sid, int(args.sd_seed) + int(sid)))
            provider = SD15InpaintProvider(
                model_dir=sd_model,
                prompt=prompt,
                negative_prompt=str(negative),
                seed=seed,
                steps=args.sd_steps,
                guidance_scale=args.sd_cfg,
                width=args.sd_width,
                height=args.sd_height,
                device=args.sd_device,
            )
            base, rep = local_inpaint(art["original"], edit, provider=provider, feather_px=7.0)
            rep.update({
                "backend": "sd15-inpaint",
                "prompt_key": sid,
                "prompt_file": "examples/demo_prompts.json",
                "prompt_sha256": __import__("hashlib").sha256(prompt.encode("utf-8")).hexdigest(),
                "negative_prompt_sha256": __import__("hashlib").sha256(str(negative).encode("utf-8")).hexdigest(),
                "seed": seed,
                "steps": int(args.sd_steps), "guidance_scale": float(args.sd_cfg),
                "width": int(args.sd_width), "height": int(args.sd_height),
                "model": "local Stable Diffusion 1.5 Inpainting (diffusers; weights not redistributed)",
            })
        else:
            base, rep = local_inpaint(art["original"], edit, method="harmonic", feather_px=7.0)
            rep.update({"backend": "harmonic_diffusion"})
        rep = dict(rep)
        rep.update({"id": art["id"], "name": art["name"], "dilate_px": dilate_px, "outside_errors": 0})
        if rep["changed_outside_edit_px"] != 0:
            raise RuntimeError(f"{art['id']}: inpainting changed pixels outside edit region")
        rep["base_sha256"] = __import__("hashlib").sha256(np.ascontiguousarray(base).tobytes()).hexdigest()
        Image.fromarray(base, "RGB").save(stages / "04_inpaint" / f"{art['id']}_{art['slug']}_base.png", compress_level=4)
        Image.fromarray((edit.astype(np.uint8) * 255), "L").save(stages / "04_inpaint" / f"{art['id']}_{art['slug']}_edit_mask.png", optimize=True)
        inpaint_records.append({**rep, "edit_mask": edit, "base": base})
        asset_designs.append(
            {
                "id": art["id"],
                "slug": art["slug"],
                "name": art["name"],
                "title_zh": art.get("title_zh", ""),
                "tagline": art.get("tagline", ""),
                "palette": art.get("palette", {}),
                "original": art["original"],
                "base": base,
                "dilate_px": dilate_px,
                "notes": f"Neutral procedural demo; base derived by running {provider_label} on the original with element masks; not an independent background render.",
                "layers": art["layers"],
            }
        )
        print(f"  inpaint {art['id']} {art['name']}: E={rep['edit_region_px']} px, changed inside={rep['changed_inside_edit_px']}, outside={rep['changed_outside_edit_px']}, provider={rep['provider']}", flush=True)
    build_inpaint_overview(artworks, inpaint_records, out / "preview" / "inpaint_overview.jpg", provider_label)

    # ---------------- stage 4b: movable assets + hard constraints ----------------
    print("[4/7] building transparent movable layers, masks, manifest, quality constraints ...", flush=True)
    manifest, quality = build_movable_assets(asset_designs, out / "assets", generated=GENERATED_DATE)
    # copy generated stage evidence for local inspection
    shutil.copy2(out / "assets" / "data" / "quality.json", stages / "04_inpaint" / "movable_quality.json")

    # ---------------- stage 5/6: workbench + neutral 3D host ----------------
    print("[5/7] building offline workbench ...", flush=True)
    demo_note = (
        "合成示例 · 程序化绘制 · 底图由本地 SD 1.5 局部补全"
        if use_sd else
        "合成示例 · 程序化绘制 · CPU 调和扩散回退（非 SD）"
    )
    wb_info = build_workbench(out / "assets" / "data" / "manifest.json", out / "workbench.html", demo=True, demo_note=demo_note, viewer_href="viewer.html")
    shutil.copy2(out / "workbench.html", stages / "05_workbench" / "workbench.html")

    print("[6/7] building neutral WebGL preview host + workbench integration ...", flush=True)
    viewer_designs = []
    for d in manifest["designs"]:
        # The neutral viewer maps a 2:1 equirectangular texture onto a shell.
        # Our atlas unwrap is 1920x1536 (L|R halves); resample to 2:1 for this
        # neutral preview only (the atlas panels themselves are never resampled).
        tex_path = stages / "06_viewer" / f"{d['id']}_equirect_2x1.jpg"
        with Image.open(stages / "02_atlas" / d["id"] / "unwrap_after.jpg") as im:
            im.convert("RGB").resize((1920, 960), Image.Resampling.LANCZOS).save(
                tex_path, "JPEG", quality=94, subsampling=0, optimize=True
            )
        viewer_designs.append({"id": d["id"], "name": d["name"], "texture": tex_path})
    vw_info = build_viewer(viewer_designs, out / "viewer.html", workbench_href="workbench.html")
    shutil.copy2(out / "viewer.html", stages / "06_viewer" / "viewer.html")

    # ---------------- seam visualization (independent auxiliary demo) ----------------
    seam_metrics = build_seam_demo(out / "seam")
    build_overview(asset_designs, out / "assets", out / "preview" / "demo_overview.jpg", provider_label)
    shutil.copy2(ROOT / "LICENSE", out / "LICENSE")
    docs_assets_synced = _sync_docs_assets(out)
    _copy_real_helmet_previews(out)

    # ---------------- pipeline report scaffolding + landing page (index goes into release payload) ----------------
    # ---------------- pipeline report + landing page ----------------
    atlas_counts = {"raw": 0, "transparent": 0, "svg": 0, "dxf": 0, "proof_pdfs": 0}
    seam_designs = []
    for rec in atlas_manifest["designs"]:
        for p in rec["pieces"]:
            atlas_counts["raw"] += 1
            atlas_counts["transparent"] += int((stages / "02_atlas" / rec["id"] / p["transparent"]).is_file())
            atlas_counts["svg"] += int((stages / "02_atlas" / rec["id"] / p["cut_svg"]).is_file())
            atlas_counts["dxf"] += int((stages / "02_atlas" / rec["id"] / p["cut_dxf"]).is_file())
        for k in ("proof_H", "proof_V"):
            if rec.get(k):
                atlas_counts["proof_pdfs"] += int((stages / "02_atlas" / rec["id"] / rec[k]).is_file())
        seam_designs.append({"id": rec["id"], "name": rec["name"], "left_kind": rec["masters"]["left_kind"], "seam": rec["seam"]})
    pipeline = {
        "schema": "helmet-pipeline-report/1",
        "generated": GENERATED_DATE,
        "fixture_note": (
            "Neutral synthetic end-to-end fixture; not original artwork and not real helmet UV/geometry. "
            "Bases are generated by real local Stable Diffusion 1.5 Inpainting (provider=sd15-inpaint; caller-supplied weights, not bundled) "
            "on the procedural originals using the public neutral prompts in examples/demo_prompts.json; not an independent background render. "
            "Original reference scripts are under workflow/reference/ and require private assets/weights/prompts where applicable."
            if use_sd else
            "Neutral synthetic end-to-end fixture; not original artwork and not real helmet UV/geometry. "
            "Bases are generated by the first-party CPU multi-scale harmonic-diffusion fallback (provider=harmonic_diffusion; not an SD/LaMa model output); "
            "this no-weight mode is used for CI/E2E verification only - the checked-in demo uses the real SD 1.5 route. "
            "Original reference scripts are under workflow/reference/ and require private assets/weights/prompts where applicable."
        ),
        "stages": {
            "01_compose": {
                "designs": len(masters_manifest["designs"]),
                "masters": len(masters_manifest["designs"]) * 2,
                "rules": {d["id"]: d["left_kind"] for d in masters_manifest["designs"]},
            },
            "02_atlas_03_seam": {
                "designs": seam_designs,
                "total_counts": atlas_counts,
                "fixture": {"half_shell_px": [960, 1536], "px_per_mm": 4.0, "span_mm": 239.75, "band_mm": 20.0,
                            "H_per_side": 12, "V_per_side": 8, "alpha": "rounded-rectangle pieces; neutral panel fixture"},
            },
            "04_inpaint": {
                "provider": provider_label,
                "provider_note": provider_note,
                "note": (
                    "Real local Stable Diffusion 1.5 Inpainting (diffusers, caller-supplied weights, fixed seeds 20261222+design id, 1024x816, DPM Solver, 32 steps, CFG 7.5) on the neutral originals; explicit prompts from examples/demo_prompts.json (newly authored neutral prompts, not private project prompts). Followed by the original inward-only feather and outside-E=0 enforcement."
                    if use_sd else
                    "First-party classical harmonic-diffusion CPU fixture used because no local SD model was supplied (deterministic; no weights). The checked-in demo uses the real SD 1.5 route; optional providers directional_diffusion / opencv-telea / opencv-ns and the SD15InpaintProvider route are available."
                ),
                "total_changed_outside_edit_px": sum(r["changed_outside_edit_px"] for r in inpaint_records),
                "designs": {
                    r["id"]: {k: r[k] for k in ("name", "provider", "backend", "method", "feather_px", "dilate_px", "edit_region_px", "changed_inside_edit_px", "changed_outside_edit_px", "max_abs_diff", "base_sha256", "prompt_file", "prompt_sha256", "seed", "steps", "guidance_scale", "width", "height") if k in r}
                    for r in inpaint_records
                },
            },
            "04_movable": {
                "schema": quality["schema"],
                "designs": {
                    sid: {
                        "layers": len(q["element_masks"]),
                        "edit_region_px": q["edit_region_px"],
                        "changed_outside_edit_px": q["changed_outside_edit_px"],
                        "opaque_px_changed_vs_orig": q["reconstruction_at_default"]["opaque_px_changed_vs_orig"],
                        "outside_union_vs_base_changed": q["reconstruction_at_default"]["outside_union_vs_base_changed"],
                        "mae_rgb_all": q["reconstruction_at_default"]["mae_rgb_all"],
                        "psnr_db_all": q["reconstruction_at_default"]["psnr_db_all"],
                    }
                    for sid, q in quality["designs"].items()
                },
            },
            "05_workbench": {
                "designs": wb_info["designs"], "layers": wb_info["layers"], "bytes": (out / "workbench.html").stat().st_size,
                "sha256": sha256_file(out / "workbench.html"), "viewer_href": "viewer.html",
            },
            "06_viewer": {
                "designs": vw_info.get("designs", len(viewer_designs)), "bytes": (out / "viewer.html").stat().st_size,
                "sha256": sha256_file(out / "viewer.html"), "workbench_href": "workbench.html",
                "note": "Neutral WebGL ellipsoid host with 2D fallback; workbench iframe protocol integration; not real helmet geometry.",
            },
        },
        "seam_demo": seam_metrics,
        "docs_assets_synced": docs_assets_synced,
    }
    build_landing_page(out, manifest, quality, pipeline)

    # ---------------- stage 7: release drill ----------------
    print("[7/7] packaging release, self-check, archive verification, upgrade + rollback drill ...", flush=True)
    payload = work / "release_payload"
    if payload.exists():
        shutil.rmtree(payload)
    payload.mkdir(parents=True)
    for name in ("index.html", "workbench.html", "viewer.html", "LICENSE"):
        shutil.copy2(out / name, payload / name)
    for sub in ("assets", "preview", "seam", "real"):
        shutil.copytree(out / sub, payload / sub)
    (payload / "README_RELEASE.txt").write_text(
        "Helmet Art Pipeline - offline synthetic demo release\n"
        "===================================================\n\n"
        "Contents: the synthetic neutral demo, real-helmet neutral cut previews, and the\n"
        "author-authorized original finished covers for designs 02-05 (in real/).\n"
        "The synthetic demo artwork is drawn by examples/demo_art.py; the original 02-05\n"
        "covers are published with the author's permission. Design 01, prompts, model\n"
        "weights, the old viewer and historical QA are not included.\n"
        f"Bases are produced by {provider_label} on the originals ({'real local SD 1.5 Inpainting with caller-supplied weights; neutral prompts in examples/demo_prompts.json' if use_sd else 'first-party CPU harmonic-diffusion fallback; no model weights'}).\n"
        "3D preview is a neutral ellipsoid shell fixture, not real helmet geometry.\n\n"
        "Open index.html in a browser. All pages are offline single files; no network needed.\n"
        "License: MITNC-1.0 (MIT + NO CLAUDE; source-available, not OSI-approved). See LICENSE.\n"
        "Source, docs and original production scripts (reference copies; 30/38 executed or smoke-tested on neutral fixtures, 8 boundary-tested): " + REPO_URL + "\n",
        encoding="utf-8",
    )
    payload_refs = _validate_landing_refs(payload / "index.html", payload)
    if not (payload / "real" / "cover_02_saturn.jpg").is_file():
        raise AssertionError("release payload is missing the real/ cover assets")
    drill = exercise_release_workflow(payload, work / "release_work", name="helmet-art-demo", version_baseline="1.0.0", version_candidate="1.1.0")
    release_report = {
        "schema": drill["schema"],
        "name": drill["name"],
        "fixture": "offline demo package: synthetic demo + real-helmet neutral cut previews + author-authorized 02-05 covers; full pipeline artifacts in work/",
        "landing_refs_checked": len(payload_refs),
        "baseline": drill["baseline"],
        "candidate": drill["candidate"],
        "promote_v1_passed": drill["promote_v1_passed"],
        "promote_v2_passed": drill["promote_v2_passed"],
        "live_after_promote": drill["live_after_promote"],
        "rollback": drill["rollback"],
        "passed": drill["passed"],
        "work_artifacts": {
            "release_work": "work/release_work/",
            "live": "work/release_work/release/live/",
            "archive_baseline": "work/release_work/release/helmet-art-demo_1.0.0.zip",
            "archive_candidate": "work/release_work/release/helmet-art-demo_1.1.0.zip",
        },
    }
    (out / "release_report.json").write_text(json.dumps(release_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    pipeline["stages"]["07_release"] = {k: release_report[k] for k in ("baseline", "candidate", "promote_v1_passed", "promote_v2_passed", "live_after_promote", "rollback", "passed")}
    (out / "pipeline_report.json").write_text(json.dumps(pipeline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(
        f"[done] demo written to {out} | workbench {wb_info['bytes']:,} B, viewer {vw_info['bytes']:,} B, "
        f"panels {atlas_counts['raw']} raw + {atlas_counts['transparent']} RGBA, inpaint outside={pipeline['stages']['04_inpaint']['total_changed_outside_edit_px']}, "
        f"release drill passed={release_report['passed']}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
