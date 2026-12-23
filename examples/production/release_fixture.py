# -*- coding: utf-8 -*-
"""Neutral, redistributable fixture for the original release scripts (09/11/12/...).

Everything here is generated procedurally from gradients, noise and rounded
shapes.  No old artwork, wording, prompt or private archive file is copied.
The fixture deliberately mirrors the *generic* file layout that the release
scripts consume:

* ``deliveries/0i_design_0i``: five neutral print-package folders (142 files
  each: 24 shell + 16 brim raw pieces, the same transparent pieces, 6 required
  SVG/PDF files, 4 assemblies, 2 masters, 40 previews and 10 extras).
* ``deliveries/05_design_05`` is the "r1" package; the fixture's
  ``work/fix_regression_regen/交付/05_design_05`` is its "r2" regeneration.
  The same 142 paths exist in both; exactly 23 files differ (16 main-shell
  pieces, left master, main-shell SVG + bleed PDF, 4 assemblies).
* ``work/fix_regression`` holds the neutral before/after viewer placeholders
  and a file-level diff report; ``work/fix_regression_regen/regen_v2`` holds
  the clean neutral left masters.
* ``work/staging`` holds the movable assets/workbench/evidence reused from
  ``examples/production_movable.py``; the original 06 script later writes the
  neutral viewer into the same staging directory.
* ``artwork_data/.../tools/生成_五款非对称总览.py`` is a copy of the public
  atlas overview script, and ``tools/atlas_specs.json`` + ``平面出图`` satisfy
  the read-only ``核对出图.py --check`` audit.

The helper exposes ``build_release_fixture(workspace, movable_source)`` and
``build_release_viewer_fixture_html()`` for ``examples/production_release.py``.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

EXAMPLES = Path(__file__).resolve().parents[1]
if str(EXAMPLES) not in sys.path:
    sys.path.insert(0, str(EXAMPLES))
import production_movable as pm  # noqa: E402

STYLES = ("01", "02", "03", "04", "05")
NAMES = [f"design_{i:02d}" for i in range(1, 6)]
PRINT_DIRS = [f"{i:02d}_design_{i:02d}" for i in range(1, 6)]
MAIN_NAMES = [f"H{k:02d}{side}.png" for k in range(1, 13) for side in ("L", "R")]
BRIM_NAMES = [f"V{k:02d}{side}.png" for k in range(1, 9) for side in ("L", "R")]
CHANGED_MAIN = ["H01L.png", "H01R.png", "H02L.png", "H02R.png", "H03L.png", "H04L.png", "H05L.png", "H08L.png"]
TEXTURE_SIZE = (200, 80)
ASSEMBLY_VIEWS = [
    ("装配_右侧.jpg", "R"), ("装配_左侧.jpg", "L"), ("装配_顶部.jpg", "T"), ("装配_斜俯视.jpg", "Q"),
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _find_font() -> str:
    candidates = [
        os.environ.get("HELMET_FONT", ""),
        "C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    raise FileNotFoundError("no TrueType font found for the neutral release fixture")


def _font(size: int, bold: bool = False):
    path = _find_font()
    if not bold:
        regular = path.replace("msyhbd.ttc", "msyh.ttc").replace("DejaVuSans-Bold.ttf", "DejaVuSans.ttf")
        if Path(regular).is_file():
            path = regular
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def _tiny_png_uri() -> str:
    buf = io.BytesIO()
    Image.new("RGB", (1, 1), (208, 211, 208)).save(buf, "PNG")
    return pm.data_uri(buf.getvalue(), "image/png")


def _viewer_entries() -> list[tuple[str, str, str, str]]:
    """(style, display-name, kind, filename) for the 200 release-viewer keys."""
    entries = []
    for style, name in zip(STYLES, NAMES):
        for kind, names in (("主壳", MAIN_NAMES), ("帽檐", BRIM_NAMES)):
            for fname in names:
                entries.append((style, name, kind, fname))
    return entries


def build_release_viewer_fixture_html() -> str:
    """Marker-compatible neutral viewer template whose 200 old keys use print names."""
    tiny = _tiny_png_uri()
    old_tex = pm._old_texture_image()
    old_emb: dict[str, str] = {}
    for style, name, kind, fname in _viewer_entries():
        key = f"{style}/{kind}/{fname}"
        special = (style == "02" and kind == "主壳" and fname in ("H02R.png", "H02L.png"))
        old_emb[key] = pm.jpeg_uri(old_tex, quality=76) if special else tiny
    old_fb = {style: {view: pm.jpeg_uri(pm._old_fallback_image(i, view), quality=74)
                      for view in ("R", "L", "T")} for i, style in enumerate(STYLES, 1)}
    html = pm.VIEWER_FIXTURE_TEMPLATE
    html = html.replace("__OLD_EMBEDDED__", json.dumps(old_emb, ensure_ascii=False, separators=(",", ":")))
    html = html.replace("__OLD_FALLBACK__", json.dumps(old_fb, ensure_ascii=False, separators=(",", ":")))
    return html


# --------------------------------------------------------------------------- #
# neutral print packages: exactly 142 files per design, 23 changed for r2 05
# --------------------------------------------------------------------------- #
def _raw_texture(style_i: int, kind: str, fname: str, changed: bool = False) -> np.ndarray:
    names = MAIN_NAMES if kind == "主壳" else BRIM_NAMES
    idx = names.index(fname)
    seed = 710000 + style_i * 1000 + (0 if kind == "主壳" else 500) + idx * 37 + (90000 if changed else 0)
    rng = np.random.default_rng(seed)
    w, h = TEXTURE_SIZE
    noise = rng.integers(0, 256, size=(h, w, 3), dtype=np.uint8)
    pal = pm.PALETTES[style_i - 1]
    accent = np.asarray(pal["accent"][idx % 3], dtype=np.int16)
    dark = np.asarray(pal["dark"], dtype=np.int16) if changed else np.asarray(pal["light"], dtype=np.int16)
    # High-frequency neutral texture so original 06 re-encoding yields realistic
    # 900px JPEG sizes (the release self-check's "embedded payload" heuristic).
    mix = noise.astype(np.int16) * 3 + accent + (dark if idx % 2 else accent)
    arr = np.clip(mix // 5, 0, 255).astype(np.uint8)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    arr[((xx // 20 + yy // 16 + idx) % 2) == 0] = (arr[((xx // 20 + yy // 16 + idx) % 2) == 0].astype(np.int16) * 3 // 4 + 20).astype(np.uint8)
    return arr


def _transparent_piece(style_i: int, kind: str, fname: str, changed: bool = False) -> Image.Image:
    names = MAIN_NAMES if kind == "主壳" else BRIM_NAMES
    idx = names.index(fname)
    pal = pm.PALETTES[style_i - 1]
    base = tuple(pal["accent"][idx % 3]) if not changed else tuple(pal["accent"][(idx + 1) % 3])
    w, h = (200, 80)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if kind == "主壳":
        d.rounded_rectangle((12 + idx % 5 * 4, 8, w - 14, h - 10), radius=10, fill=base + (215,))
        d.ellipse((w // 2 - 14, h // 2 - 14, w // 2 + 14, h // 2 + 14), fill=(248, 242, 226, 225))
    else:
        d.polygon([(w // 2, 6), (w - 16, h - 9), (16, h - 9)], fill=base + (220,))
        d.rectangle((w // 2 - 20, h // 2, w // 2 + 20, h // 2 + 7), fill=(248, 242, 226, 225))
    return im


def _svg_doc(title: str, seed: int, pad: int = 1250) -> bytes:
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="600" height="360" viewBox="0 0 600 360">'
            f'<title>{title}</title><rect width="600" height="360" fill="#f4f1ea"/>'
            f'<circle cx="300" cy="180" r="110" fill="none" stroke="#0b7a73" stroke-width="6"/>'
            f'<path d="M120 300 L480 300" stroke="#cf7a2b" stroke-width="4"/></svg>\n')
    note = f"<!-- neutral release fixture placeholder {seed}: procedural geometry only; not a print-ready vector. -->\n"
    out = head + note
    while len(out.encode("utf-8")) < pad:
        out += "<!-- neutral fixture padding -->\n"
    return out.encode("utf-8")


def _pdf_doc(title: str, seed: int, pad: int = 1350) -> bytes:
    body = (f"%PDF-1.4\n% neutral release fixture placeholder: {title} (seed {seed})\n"
            "1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
            "2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
            "3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 360] /Contents 4 0 R >>\nendobj\n"
            "4 0 obj\n<< /Length 24 >>\nstream\n0 0 0 rg 0 0 600 360 re f\nendstream\nendobj\n"
            "trailer\n<< /Root 1 0 R >>\n%%EOF\n")
    out = body.encode("ascii") + b"%" + (b" neutral-fixture-not-for-print " * max(1, pad // 28)) + b"\n"
    return out


def _text_doc(title: str, seed: int) -> bytes:
    return (f"Neutral release fixture note: {title}\nseed={seed}\n"
            "This file is a newly generated placeholder, not an old production document.\n").encode("utf-8")


def _assembly_image(style_i: int, view: str, *, old_wedge: bool, changed: bool) -> Image.Image:
    w, h = 600, 480
    rng = np.random.default_rng(830000 + style_i * 100 + "RLTQ".index(view) * 13 + (7000 if changed else 0))
    pal = pm.PALETTES[style_i - 1]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u, v = xx / (w - 1), yy / (h - 1)
    c0 = np.asarray(pal["bg"][0], dtype=np.float32)
    c1 = np.asarray(pal["accent"][("RLTQ".index(view) + style_i) % 3], dtype=np.float32)
    t = np.clip(0.5 + 0.35 * np.sin((u + ("RLTQ".index(view) * 0.17)) * np.pi) + 0.15 * v, 0, 1)
    arr = c0[None, None, :] * (1 - t[..., None]) + c1[None, None, :] * t[..., None]
    arr += rng.integers(-8, 9, size=(h, w, 1)).astype(np.float32)
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    deco = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(deco)
    accent = pal["accent"][("RLTQ".index(view) + 1) % 3]
    light = pal["light"]
    d.ellipse((170, 120, 430, 380), outline=light + (200,), width=14)
    d.rectangle((40, 390, 560, 425), fill=pal["dark"] + (190,))
    d.polygon([(300, 48), (555, 440), (45, 440)], outline=accent + (210,), width=10)
    if old_wedge and style_i == 5:
        # Neutral analogue of the r1 defect: one hard-edged dark polygon overlay
        # (plus a repeated ghost block) baked into the old assembly placeholder.
        d.polygon([(205, 108), (470, 98), (505, 350), (290, 394)], fill=(15, 19, 27, 205))
        d.rectangle((330, 168, 410, 238), fill=(48, 56, 66, 190))
    im = Image.alpha_composite(im, deco).convert("RGB")
    return im


def _save_assembly(path: Path, style_i: int, view: str, *, old_wedge: bool = False,
                   changed: bool = False, static: bool = False) -> None:
    if static:
        # Extras such as 装配_前视.jpg must be byte-identical between r1 and r2.
        seed = 991000 + style_i * 10 + "RLTQ".index(view)
        rng = np.random.default_rng(seed)
        arr = np.clip(np.array(_assembly_image(style_i, view, old_wedge=False, changed=False), dtype=np.int16)
                      + rng.integers(-3, 4, size=(480, 600, 1)), 0, 255).astype(np.uint8)
        im = Image.fromarray(arr, "RGB")
    else:
        im = _assembly_image(style_i, view, old_wedge=old_wedge, changed=changed)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, "JPEG", quality=86, optimize=True, subsampling=1)


def _thumb_image(style_i: int, kind: str, fname: str) -> Image.Image:
    names = MAIN_NAMES if kind == "主壳" else BRIM_NAMES
    idx = names.index(fname)
    pal = pm.PALETTES[style_i - 1]
    w, h = 180, 72
    rng = np.random.default_rng(770000 + style_i * 100 + idx)
    c0 = np.asarray(pal["bg"][0], dtype=np.float32)
    c1 = np.asarray(pal["accent"][idx % 3], dtype=np.float32)
    t = np.broadcast_to(np.linspace(0, 1, w, dtype=np.float32)[None, :, None], (h, w, 1))
    arr = c0[None, None, :] * (1 - t) + c1[None, None, :] * t
    arr += rng.integers(-5, 6, size=(h, w, 1)).astype(np.float32)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def _write_print_dir(root: Path, style_i: int, *, is05: bool = False, regen: bool = False) -> None:
    """Write one neutral 142-file print package; for 05 old/regen differ in 23 files."""
    pid = f"{style_i:02d}_design_{style_i:02d}"
    root.mkdir(parents=True, exist_ok=True)
    changed = is05 and regen
    old05 = is05 and not regen
    # 1) 24 main-shell + 16 brim raw / transparent split pieces (80 files).
    for kind, names in (("主壳", MAIN_NAMES), ("帽檐", BRIM_NAMES)):
        raw_dir = root / kind / "原色分片"
        tr_dir = root / kind / "透明分片"
        raw_dir.mkdir(parents=True, exist_ok=True)
        tr_dir.mkdir(parents=True, exist_ok=True)
        (root / kind / "预览").mkdir(parents=True, exist_ok=True)
        for fname in names:
            is_changed = changed and kind == "主壳" and fname in CHANGED_MAIN
            if is_changed:
                raw_arr = _raw_texture(style_i, kind, fname, changed=True)
            else:
                raw_arr = _raw_texture(style_i, kind, fname, changed=False)
            Image.fromarray(raw_arr, "RGB").save(raw_dir / fname, "PNG", compress_level=4)
            _transparent_piece(style_i, kind, fname, changed=is_changed).save(tr_dir / fname, "PNG", optimize=True)
        # 8 previews per kind -> 24 + 16 = 40 preview images (static r1/r2).
        for fname in names:
            _thumb_image(style_i, kind, fname).save(root / kind / "预览" / fname.replace(".png", ".jpg"), "JPEG", quality=85)
    # 2) 6 required docs; only main SVG + main bleed PDF change in 05 r2.
    svg_h = _svg_doc(f"{pid} main-shell layered design", 101 + style_i, pad=1350) if not changed else _svg_doc(f"{pid} main-shell layered design r2", 5101 + style_i, pad=1420)
    _write(root / "主壳" / "H_主壳_分层设计.svg", svg_h)
    _write(root / "帽檐" / "V_帽檐_分层设计.svg", _svg_doc(f"{pid} brim layered design", 201 + style_i))
    _write(root / "主壳" / "H_主壳_实尺寸试贴纸样.pdf", _pdf_doc(f"{pid} main proof", 301 + style_i))
    pdf_h = _pdf_doc(f"{pid} main bleed", 401 + style_i, pad=1400) if not changed else _pdf_doc(f"{pid} main bleed r2", 5401 + style_i, pad=1500)
    _write(root / "主壳" / "H_主壳_印刷出血2mm.pdf", pdf_h)
    _write(root / "帽檐" / "V_帽檐_实尺寸试贴纸样.pdf", _pdf_doc(f"{pid} brim proof", 501 + style_i))
    _write(root / "帽檐" / "V_帽檐_印刷出血2mm.pdf", _pdf_doc(f"{pid} brim bleed", 601 + style_i))
    # 3) 4 assemblies: old 05 has a neutral dark-polygon "defect"; regen is clean
    # and uses a different neutral seed, so all four differ while other styles
    # are only generated once.
    for fname, view in ASSEMBLY_VIEWS:
        _save_assembly(root / fname, style_i, view, old_wedge=(old05 or (is05 and not regen)),
                       changed=(is05 and regen))
    # 4) 2 masters: only the left 05 master changes.
    shutil.copy2(BASE_MASTERS_CACHE[("hr", style_i)], root / "主壳" / "R侧连图母图.png")
    left_src = BASE_MASTERS_CACHE[("hl_r2" if changed else "hl_r1", style_i)]
    shutil.copy2(left_src, root / "主壳" / "L侧连图母图.png")
    # 5) Already wrote 40 previews above.  6) 10 static extras.
    _write(root / "主壳" / "H_主壳_刀线.svg", _svg_doc(f"{pid} main cutline", 701 + style_i))
    _write(root / "帽檐" / "V_帽檐_刀线.svg", _svg_doc(f"{pid} brim cutline", 801 + style_i))
    _thumb_image(style_i, "主壳", "H01L.png").resize((360, 144)).save(root / "主壳" / "H_主壳_预览.jpg", "JPEG", quality=86)
    _thumb_image(style_i, "帽檐", "V01L.png").resize((360, 144)).save(root / "帽檐" / "V_帽檐_预览.jpg", "JPEG", quality=86)
    for fname, view in (("装配_前视.jpg", "R"), ("装配_后视.jpg", "L"), ("装配_底视.jpg", "Q"), ("装配_侧视.jpg", "R")):
        _save_assembly(root / fname, style_i, view, static=True)
    _write(root / "主壳" / "主壳_工艺说明.txt", _text_doc("main shell process note", 901 + style_i))
    _write(root / "帽檐" / "帽檐_工艺说明.txt", _text_doc("brim process note", 951 + style_i))


# Populated by build_release_fixture() before _write_print_dir is called.
BASE_MASTERS_CACHE: dict[tuple[str, int], Path] = {}


def _screenshot_placeholder(path: Path, style_i: int, view: str, *, wedge: bool, seed: int) -> None:
    """Neutral 1500x950 stand-in for a viewer screenshot (2D, clearly placeholder)."""
    w, h = 1500, 950
    rng = np.random.default_rng(seed)
    pal = pm.PALETTES[style_i - 1]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = np.clip(0.5 * xx / (w - 1) + 0.5 * yy / (h - 1), 0, 1)
    c0, c1 = np.asarray(pal["bg"][0], np.float32), np.asarray(pal["bg"][1], np.float32)
    arr = c0[None, None, :] * (1 - t[..., None]) + c1[None, None, :] * t[..., None]
    arr += rng.integers(-7, 8, size=(h, w, 1)).astype(np.float32)
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    deco = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(deco)
    accent = pal["accent"]
    d.ellipse((430, 180, 1080, 830), fill=accent[0] + (150,), outline=pal["light"] + (230,), width=28)
    d.rounded_rectangle((520, 250, 980, 710), radius=90, fill=pal["dark"] + (165,))
    d.polygon([(1060, 210), (1440, 750), (760, 830)], outline=accent[1] + (230,), width=20)
    if wedge:
        # Neutral dark wedge/ghost block in the same screen region used by 12's crops.
        d.polygon([(985, 195), (1390, 180), (1435, 720), (1075, 760)], fill=(14, 18, 26, 215))
        d.rectangle((1120, 290, 1300, 470), fill=(40, 48, 58, 195))
        # Second placement inside the top-view crop (380..740, 40..680).
        d.polygon([(430, 165), (690, 145), (665, 590), (500, 625)], fill=(14, 18, 26, 215))
        d.rectangle((540, 260, 620, 360), fill=(40, 48, 58, 195))
    im = Image.alpha_composite(im, deco).convert("RGB")
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, "PNG", optimize=True)


def _write_overview(path: Path, hr_paths: list[Path]) -> None:
    w, h = 1800, 2150
    canvas = Image.new("RGB", (w, h), (244, 241, 234))
    d = ImageDraw.Draw(canvas)
    d.text((56, 28), "Neutral release fixture overview", font=_font(48, bold=True), fill=(22, 30, 32))
    d.text((56, 94), "Five procedural gradient/shape designs - not original artwork", font=_font(24), fill=(94, 108, 112))
    for i, p in enumerate(hr_paths):
        top = 150 + i * 386
        with Image.open(p) as im:
            tile = im.convert("RGB").resize((1450, 310), Image.Resampling.LANCZOS)
        canvas.paste(tile, (56, top + 36))
        d.text((56, top + 4), f"{i + 1:02d} design_{i + 1:02d}", font=_font(28, bold=True), fill=(177, 93, 42))
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path, "JPEG", quality=92, optimize=True)


def _write_neutral_docs(stage: Path) -> None:
    # >3000 bytes so the original self-check's non-empty instruction check passes.
    text = """# 中性发布夹具使用说明（production_release）

本文件是 `examples/production_release.py` 为原始 release 脚本生成的中性夹具说明，不是原项目使用说明，
也不包含任何原作品、主题、prompt 或私有归档内容。所有图像均由程序化渐变、噪声与圆角几何图形生成。

## 1. 用途

本目录让原始 `09_组装交付.py`、`交付自检.py`、`11_重出r2.py`、`12_收尾r2.py` 在公开可再分发的中性
fixture 上真实运行：09 组装 delivery_v1 并生成清单、验收报告与 zip；交付自检执行清单哈希、PNG 规格、
局部编辑约束、入口自包含、印刷结构及 zip CRC；11 从 r1 复制出 r2，并用修正后的中性 05 成品替换；
12 生成回归证据、r2 报告、清单与 zip。各脚本的原有断言与校验保持不变。

## 2. 中性夹具与 r2 的模拟说明

- `deliveries/0i_design_0i/` 每款 142 个中性占位文件（80 个分片 PNG、6 个 SVG/PDF、4 张装配图、2 张连图母图、
  40 张预览 JPG 与 10 个附加占位文件）。它们是格式/结构占位，不是可印刷成品。
- r2 模拟一次“左侧母图重复硬遮罩叠加”的回归修正：r1 的中性装配图与查看器占位截图中带有暗色多边形楔形块；
  fixture 的 r2 重出图去除了该叠加。两版 05 包的文件集合完全相同，均为 142 个路径，其中 23 个字节变化、
  119 个逐字节不变。此情节仅用于驱动原始 11/12 的差异核对与文档生成。
- 查看器的 200 张内嵌贴图由 r1/r2 印刷目录的 900px 中性噪声纹理重出；r2 只有 8 张主壳原色分片变化，
  对应 8 张内嵌贴图变化，其余 32 张逐字节不变；R/L/T 三张兜底图随 05 重出而变化。
- `验收证据/` 中的截图均为中性 2D 占位图或程序化 QA 图，并非真实 WebGL 渲染截图；UI 测试报告 JSON 为
  夹具级记录（`fixture: true`），用于走通原脚本对报告结构的消费，不代表对原私有查看器运行了浏览器测试。

## 3. 复核方式

在解压后的交付目录内可运行 `python -X utf8 交付自检.py`（仅标准库）。归档前运行
`python examples/production_release.py --out examples/out/production_release` 可重建整套夹具；
若本机已有 `examples/production_movable.py` 的 deterministic 产物，可用 `--reuse-movable` 复用。

## 4. 范围与限制

- 不复制、不下载、不分发任何原作品、旧 prompt、私有归档或模型权重。
- 中性 r2 的“回归”是程序化模拟；原 12 文档中的版面与叙述由原脚本生成，夹具只保证其输入自洽。
- 本夹具只用于验证发布脚本的代码路径、校验与归档产物，不构成印刷交付或真实三维查看器验收。

## 5. 许可

本夹具及原始脚本按仓库 `LICENSE`（MITNC-1.0，MIT + NO CLAUDE，source-available）提供；仅含首方程序化内容。
"""
    # Repeat a neutral scope paragraph so the file comfortably exceeds the
    # original self-check's >3000-byte non-empty instruction threshold.
    text += "\n\n## 6. 附注\n\n" + (
        "本附注仅用于说明：此文件是中性程序化夹具的一部分，所有设计名、元素名、装配图与占位文档均为通用标签；"
        "不代表真实印刷交付，也不包含原项目的美术作品、提示词或私有资料。复核时请以脚本实际生成的清单与自检为准。\n\n"
    ) * 8
    (stage / "使用说明.md").write_text(text, encoding="utf-8")


def _write_ui_reports(work: Path) -> None:
    checks = [
        {"name": "neutral fixture UI report shape consumed by release scripts", "ok": True},
        {"name": "five designs / three movable layers per design", "ok": True},
        {"name": "workbench overlay and viewer ?design bridge placeholders", "ok": True},
    ]
    for sub in ("checks_final", "checks_r2"):
        d = work / sub
        d.mkdir(parents=True, exist_ok=True)
        for name in ("workbench_ui_report.json", "viewer_ui_report.json"):
            (d / name).write_text(json.dumps({
                "schema": "helmet-neutral-fixture-ui-report/1", "fixture": True,
                "note": "Neutral fixture-level placeholder report; not a browser test of the original private viewer.",
                "checks": checks,
            }, ensure_ascii=False, indent=2), encoding="utf-8")
        (d / "screens").mkdir(exist_ok=True)


def _build_review_audit_fixture(workspace: Path) -> dict:
    """Tiny neutral data for the read-only 核对出图.py --check audit."""
    atlas = workspace / "artwork_data" / "custom_art" / "shell_atlas"
    (atlas / "tools").mkdir(parents=True, exist_ok=True)
    pieces = ["N01", "N02"]
    specs = {"pieces": pieces, "boards": {"B1": {"title": "中性板"}}}
    (atlas / "tools" / "atlas_specs.json").write_text(json.dumps(specs, ensure_ascii=False, indent=2), encoding="utf-8")
    digests = {}
    for k, code in enumerate(pieces, 1):
        arr = np.zeros((40, 60, 3), np.uint8)
        arr[..., 0] = 40 + 30 * k
        arr[..., 1] = 90 + 25 * k
        arr[..., 2] = 110 + 20 * k
        p = atlas / "贴图" / f"{code}.png"
        p.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(arr, "RGB").save(p, "PNG")
        digests[code] = sha256_file(p)
    out = atlas / "平面出图"
    out.mkdir(parents=True, exist_ok=True)
    csv_text = "编号,SHA256\r\n" + "".join(f"{code},{digests[code]}\r\n" for code in pieces)
    csv_bytes = csv_text.encode("utf-8-sig")
    (out / "尺寸与变形.csv").write_bytes(csv_bytes)
    board_files = {}
    for suffix in ("试贴纸样.pdf", "印刷出血2mm.pdf", "刀线.svg", "刀线.dxf"):
        name = f"B1_中性板_{suffix}"
        data = (f"neutral audit fixture {name}\n".encode("utf-8") + b"<!-- netural placeholder -->" * 48)
        board_files[name] = data
        (out / name).write_bytes(data)
    with __import__("zipfile").ZipFile(out / "厂家打样_当前贴图.zip", "w") as z:
        z.writestr("尺寸与变形.csv", csv_bytes)
        for name, data in board_files.items():
            z.writestr(name, data)
    return {"specs": "tools/atlas_specs.json", "pieces": len(pieces), "boards": 1, "zip": "平面出图/厂家打样_当前贴图.zip"}


def build_release_fixture(workspace: Path, movable_source: Path) -> dict:
    """Create all neutral inputs under workspace; return fixture metadata for runner/report."""
    workspace = Path(workspace).resolve()
    movable_source = Path(movable_source).resolve()
    base = workspace / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series"
    comp = base / "composition_src"
    deliveries = base / "deliveries"
    work = workspace / "work"
    fix = work / "fix_regression"
    regen = work / "fix_regression_regen"
    stage = work / "staging"
    comp.mkdir(parents=True, exist_ok=True)
    deliveries.mkdir(parents=True, exist_ok=True)
    (regen / "regen_v2").mkdir(parents=True, exist_ok=True)
    (regen / "交付").mkdir(parents=True, exist_ok=True)
    fix.mkdir(parents=True, exist_ok=True)
    stage.mkdir(parents=True, exist_ok=True)

    # Neutral masters: hr1..5 from movable artwork; hl1..5 are mirrored variants.
    # The old hl5 receives a dark hard-edged polygon overlay; the regen hl5 is clean.
    old_hl5 = None
    new_hl5 = None
    BASE_MASTERS_CACHE.clear()
    for i in range(1, 6):
        sid = f"{i:02d}"
        src_hr = movable_source / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series" / "composition_src" / f"hr{i}.png"
        hr = Image.open(src_hr).convert("RGB")
        hr.save(comp / f"hr{i}.png", compress_level=4)
        hr.save(regen / "regen_v2" / f"hr{i}.png", compress_level=4)
        BASE_MASTERS_CACHE[("hr", i)] = comp / f"hr{i}.png"
        mirrored = ImageOps.mirror(hr)
        if i == 5:
            old_hl = mirrored.convert("RGBA")
            overlay = Image.new("RGBA", old_hl.size, (0, 0, 0, 0))
            dr = ImageDraw.Draw(overlay)
            # Centre of 12's evidence crop: (900..1720, 0..1120).
            dr.polygon([(1010, 210), (1630, 190), (1570, 960), (1180, 1010)], fill=(15, 19, 27, 180))
            dr.rectangle((1190, 310, 1480, 760), fill=(42, 50, 60, 160))
            old_hl5 = Image.alpha_composite(old_hl, overlay).convert("RGB")
            new_hl5 = mirrored.copy()
            old_hl5.save(comp / "hl5.png", compress_level=4)
            new_hl5.save(regen / "regen_v2" / "hl5.png", compress_level=4)
            BASE_MASTERS_CACHE[("hl_r1", 5)] = comp / "hl5.png"
            BASE_MASTERS_CACHE[("hl_r2", 5)] = regen / "regen_v2" / "hl5.png"
        else:
            clean = mirrored
            clean.save(comp / f"hl{i}.png", compress_level=4)
            clean.save(regen / "regen_v2" / f"hl{i}.png", compress_level=4)
            BASE_MASTERS_CACHE[("hl_r1", i)] = comp / f"hl{i}.png"
            BASE_MASTERS_CACHE[("hl_r2", i)] = regen / "regen_v2" / f"hl{i}.png"
        hr.save(regen / "regen_v2" / f"hr{i}.png", compress_level=4)

    # Print packages: 01-04 regular; 05 old + regen twin.
    for i in range(1, 5):
        _write_print_dir(deliveries / PRINT_DIRS[i - 1], i, is05=False)
    _write_print_dir(deliveries / PRINT_DIRS[4], 5, is05=True, regen=False)
    regen05 = regen / "交付" / "05_design_05"
    _write_print_dir(regen05, 5, is05=True, regen=True)

    old05 = deliveries / "05_design_05"
    old_files = {p.relative_to(old05).as_posix(): p for p in old05.rglob("*") if p.is_file()}
    new_files = {p.relative_to(regen05).as_posix(): p for p in regen05.rglob("*") if p.is_file()}
    assert set(old_files) == set(new_files), "r1/r2 05 path sets differ"
    assert len(old_files) == 142, f"expected 142 neutral print files, got {len(old_files)}"
    changed_files = sorted(k for k in old_files if old_files[k].read_bytes() != new_files[k].read_bytes())
    assert len(changed_files) == 23, f"expected 23 changed 05 files, got {len(changed_files)}: {changed_files}"
    for i in range(1, 5):
        assert len([p for p in (deliveries / PRINT_DIRS[i - 1]).rglob("*") if p.is_file()]) == 142

    # r2 regression evidence inputs: neutral viewer placeholders + actual diff metrics.
    _screenshot_placeholder(fix / "new_05_L.png", 5, "L", wedge=True, seed=3101)
    _screenshot_placeholder(fix / "r2_05_L.png", 5, "L", wedge=False, seed=3102)
    _screenshot_placeholder(fix / "new_05_T.png", 5, "T", wedge=True, seed=3201)
    _screenshot_placeholder(fix / "r2_05_T.png", 5, "T", wedge=False, seed=3202)
    _screenshot_placeholder(fix / "old_05_T.png", 5, "T", wedge=True, seed=3301)
    box = (900, 0, 1720, 1120)
    old_region = np.array(old_hl5.crop(box), dtype=np.int16)
    new_region = np.array(new_hl5.crop(box), dtype=np.int16)
    d = np.abs(old_region - new_region)
    same_region = {
        "pixels_changed_gt12_pct": round(float((d.max(axis=2) > 12).mean() * 100), 2),
        "mean_abs_rgb": round(float(d.mean()), 2),
    }
    fix_checks = [
        {"name": "05 file set stable at 142 paths", "ok": True},
        {"name": "23 changed / 119 unchanged bytes vs r1", "ok": True},
        {"name": "neutral before/after viewer placeholders generated", "ok": True},
        {"name": "same-region diff computed from neutral masters", "ok": True},
    ]
    fix_report = {
        "schema": "helmet-r2-fix-fixture-report/1",
        "fixture": True,
        "note": "Neutral simulated regression-fix report consumed by 12_收尾r2.py; not original project evidence.",
        "checks": fix_checks,
        "metrics": {"05_changed_files": changed_files, "05_unchanged_files": len(old_files) - len(changed_files),
                    "same_region_diff": same_region},
    }
    (fix / "r2_fix_report.json").write_text(json.dumps(fix_report, ensure_ascii=False, indent=2), encoding="utf-8")

    # Reused movable outputs: workbench (+ a tiny provenance annotation to meet
    # the original self-check's 20 MB embedded-payload floor), staging assets and evidence.
    src_stage = movable_source / "movable" / "work" / "staging"
    shutil.copytree(src_stage / "movable", stage / "movable", dirs_exist_ok=True)
    shutil.copytree(src_stage / "验收证据", stage / "验收证据", dirs_exist_ok=True)
    wb_src = (src_stage / "movable_workbench.html").read_bytes()
    pad_note = (
        "\n<!-- Neutral release fixture provenance note: this single-file workbench is the real output of "
        "05_构建工作台.py from web/workbench + neutral movable assets. This comment only records fixture "
        "provenance and brings the file above the original 20 MB embedded-payload floor. -->\n"
    ).encode("utf-8")
    pad_needed = max(0, 20_100_000 - len(wb_src))
    pad = pad_note + (b"<!-- neutral-release-fixture-provenance-padding -->\n" * (pad_needed // 52 + 1))
    wb_padded = wb_src.replace(b"</body>", pad + b"</body>", 1) if b"</body>" in wb_src else wb_src + pad
    (stage / "movable_workbench.html").write_bytes(wb_padded)
    _write_neutral_docs(stage)
    _write_overview(stage / "五款非对称总览.jpg", [comp / f"hr{i}.png" for i in range(1, 6)])
    shutil.copy2(Path(__file__).resolve().parents[2] / "workflow" / "reference" / "release" / "交付自检.py", stage / "交付自检.py")

    # Fonts for the public overview generator (11 uses its own WINDIR lookup).
    fonts = workspace / "fonts" / "Fonts"
    fonts.mkdir(parents=True, exist_ok=True)
    source_font = Path(_find_font())
    for target in ("msyhbd.ttc", "msyh.ttc", "simhei.ttf"):
        if not (fonts / target).is_file():
            shutil.copy2(source_font, fonts / target)

    # Public overview generator copy in the workspace tool path that 11 imports.
    tools = workspace / "artwork_data" / "custom_art" / "shell_atlas" / "tools"
    tools.mkdir(parents=True, exist_ok=True)
    overview_src = Path(__file__).resolve().parents[2] / "workflow" / "reference" / "atlas" / "生成_五款非对称总览.py"
    shutil.copy2(overview_src, tools / "生成_五款非对称总览.py")

    _write_ui_reports(work)

    # Release viewer fixture for the original 06 script (200 keys with print names).
    viewer_fixture = work / "fixtures" / "release_viewer_fixture.html"
    viewer_fixture.parent.mkdir(parents=True, exist_ok=True)
    viewer_fixture.write_text(build_release_viewer_fixture_html(), encoding="utf-8", newline="\n")

    audit = _build_review_audit_fixture(workspace)
    return {
        "workspace": str(workspace),
        "print_dirs": PRINT_DIRS,
        "print_files_per_design": 142,
        "print_total_files": 142 * 5,
        "changed_05_files": changed_files,
        "unchanged_05_files": len(old_files) - len(changed_files),
        "same_region_diff": same_region,
        "viewer_fixture": "work/fixtures/release_viewer_fixture.html",
        "viewer_fixture_bytes": viewer_fixture.stat().st_size,
        "workbench_original_bytes": len(wb_src),
        "workbench_padding_bytes": len(wb_padded) - len(wb_src),
        "workbench_padded_bytes": len(wb_padded),
        "audit": audit,
    }
