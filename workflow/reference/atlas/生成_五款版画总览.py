# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Runs on the neutral fixture via examples/production_extras.py (HELMET_WORKSPACE=<root>; HELMET_ATLAS_DIR=<shell>).
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""Historical iteration overview sheet generator (legacy_design_01..05).

Per-design titles and visual descriptions are private and replaced by generic
labels here; palette accents and layout numbers are kept from the original.
Set ``HELMET_WORKSPACE`` to the private workspace before running.
"""
from pathlib import Path
import os

from PIL import Image, ImageOps, ImageDraw, ImageFont

WS = Path(os.environ.get("HELMET_WORKSPACE", Path(__file__).resolve().parents[3]))
ROOT = (WS / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series" / "legacy"
        / "legacy_delivery")
STYLES = [
    ("01_legacy_design_01", "legacy iteration 01", "#d18a3d"),
    ("02_legacy_design_02", "legacy iteration 02", "#4977ad"),
    ("03_legacy_design_03", "legacy iteration 03", "#24aaa5"),
    ("04_legacy_design_04", "legacy iteration 04", "#d88e9e"),
    ("05_legacy_design_05", "legacy iteration 05", "#64745e"),
]
W, H = 2520, 2410
bg = "#f5f2eb"
ink = "#192a36"
muted = "#66757e"
stroke = "#ddd8ce"
canvas = Image.new("RGB", (W, H), bg)
d = ImageDraw.Draw(canvas)


def _pick_font():
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for name in ("msyh.ttc", "simhei.ttf", "NotoSansCJK-Regular.ttc", "wqy-zenhei.ttc"):
        p = fonts / name
        if p.exists():
            return str(p)
    return None


_FONT = _pick_font()
_HAS_CJK = _FONT is not None


def F(size):
    """System CJK font when available, otherwise Pillow's built-in default font."""
    if _FONT:
        try:
            return ImageFont.truetype(_FONT, size)
        except Exception:
            pass
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def T(cn, en):
    return cn if _HAS_CJK else en


font = F(74)
sub = F(28)
title = F(42)
small = F(21)
d.text((76, 38), "artwork_series", font=font, fill=ink)
d.text((82, 136), T("主壳 24 片 · 独立帽檐 16 片 · 连续母图映射 · 左右镜像 · 真实模型试贴核查",
                    "24 H pieces - independent 16 V pieces - continuous master mapping - mirrored left/right"),
       font=sub, fill=muted)
d.rounded_rectangle((78, 188, W - 78, 196), radius=4, fill="#d8923b")


def place(src, box, background="#ffffff"):
    x, y, w, h = box
    card = Image.new("RGB", (w, h), background)
    thumb = ImageOps.contain(src.convert("RGB"), (w - 8, h - 8), Image.Resampling.LANCZOS)
    card.paste(thumb, ((w - thumb.width) // 2, (h - thumb.height) // 2))
    canvas.paste(card, (x, y))


for i, (name, description, accent) in enumerate(STYLES):
    y = 218 + i * 420
    style = ROOT / name
    d.rounded_rectangle((64, y, W - 64, y + 396), radius=26, fill="#fffdfa", outline=stroke, width=2)
    d.rounded_rectangle((64, y, 78, y + 396), radius=6, fill=accent)
    d.text((106, y + 18), f"{i+1:02d}", font=small, fill=accent)
    d.text((154, y + 8), name[3:], font=title, fill=ink)
    d.text((158, y + 68), description, font=sub, fill=muted)
    art = Image.open(style / "主壳" / "主壳母图_原生1280x1024.png")
    side = Image.open(style / "主壳" / "模型预览_R.jpg")
    visor = Image.open(style / "帽檐" / "帽檐16片_装配视角预览.jpg")
    place(art, (110, y + 120, 430, 235))
    place(side, (575, y + 116, 1120, 245), "#f3f2ef")
    place(visor, (1750, y + 116, 680, 245), "#f3f2ef")
    d.text((110, y + 367), T("独立主壳母图", "independent main master"), font=small, fill=muted)
    d.text((575, y + 367), T("右侧头盔模型预览", "right-side model preview"), font=small, fill=muted)
    d.text((1750, y + 367), T("帽檐伴生纹样与装配预览", "visor pattern + assembly preview"), font=small, fill=muted)
d.text((82, H - 48), T("厂家印刷请使用每套文件夹内的 PDF 与配套刀线，并先核验 100 mm 打印校准标尺。",
                      "Use the PDFs and cut lines inside each folder; verify the 100 mm print scale first."), font=sub, fill=muted)
out = ROOT / "五款版画总览.jpg"
canvas.save(out, quality=94, subsampling=0)
print(out, canvas.size)
