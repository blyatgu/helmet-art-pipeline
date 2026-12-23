# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Runs on the neutral fixture via examples/production_extras.py (HELMET_WORKSPACE=<root>; HELMET_ATLAS_DIR=<shell>).
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""生成最新五款非对称版画的总览图。

数据来源（均为当前有效方案）：
  composition_src / hl1..5.png、hr1..5.png           主壳左右母图（2000×1600）
  deliveries / 0i_* / 装配_左侧.jpg、右侧    主壳装配对照（1180×1040）
输出：deliveries / 五款非对称总览.jpg（1800×2150）

重新生成前不改动任何交付件；JPEG 通过临时文件原子替换。
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import os
import tempfile

# HELMET_WORKSPACE may point at a neutral workspace root that already contains
# review/artwork_series (the convention used by 出图_非对称.py).  Without it
# the original relative layout is kept.
ROOT = Path(os.environ.get("HELMET_WORKSPACE", Path(__file__).resolve().parents[1]))
BASE = ROOT / "review" / "artwork_series"
DELIVERY = BASE / "deliveries"
MASTERS = BASE / "composition_src"

NAMES = ["design_01", "design_02", "design_03", "design_04", "design_05"]
SIZES = (1800, 2150)

BG = (244, 241, 234)
INK = (22, 30, 32)
ORANGE = (177, 93, 42)
GREY = (94, 108, 112)
LINE = (186, 178, 162)


def _pick_font(bold=False):
    """Return (path, is_cjk); only fonts with Chinese glyphs are considered."""
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    names = (("msyhbd.ttc", "simhei.ttf", "NotoSansCJK-Bold.ttc", "NotoSansCJK-Regular.ttc", "wqy-zenhei.ttc")
             if bold else
             ("msyh.ttc", "simhei.ttf", "NotoSansCJK-Regular.ttc", "NotoSansCJK-Bold.ttc", "wqy-zenhei.ttc"))
    for name in names:
        path = fonts / name
        if path.exists():
            return str(path)
    return None


_CJK_FONT = _pick_font(False)
_CJK_FONT_BOLD = _pick_font(True) or _CJK_FONT
_HAS_CJK = _CJK_FONT is not None


def T(cn, en):
    """Chinese label when a system CJK font exists, short English label otherwise."""
    return cn if _HAS_CJK else en


def font(size, bold=False):
    # Portability fallback: no font is bundled or downloaded.  Without a system
    # CJK font the sheet uses Pillow's built-in default font and ASCII labels.
    path = _CJK_FONT_BOLD if bold else _CJK_FONT
    if path:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            pass
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def fitted(image, width, height):
    """等比例缩小到不超过 width×height，返回居中放置所需的新图与偏移。"""
    image = image.convert("RGB")
    ratio = min(width / image.width, height / image.height)
    size = (max(1, round(image.width * ratio)), max(1, round(image.height * ratio)))
    return image.resize(size, Image.Resampling.LANCZOS), (width - size[0]) // 2, (height - size[1]) // 2


def rounded_mask(size, radius=10):
    mask = Image.new("L", (size[0] * 2, size[1] * 2), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), radius * 2, fill=255)
    return mask.resize(size, Image.Resampling.LANCZOS)


def build():
    width, height = SIZES
    canvas = Image.new("RGB", SIZES, BG)
    draw = ImageDraw.Draw(canvas)

    draw.text((56, 32), T("五款非对称头盔版画", "Five neutral asymmetric designs"), font=font(56, True), fill=INK)
    draw.text((width - 56, 64), T("01 保持镜像　/　02–05 独立左右母图",
                                  "01 mirrored / 02-05 independent left & right masters"),
              font=font(26), fill=GREY, anchor="ra")
    draw.line((56, 118, width - 56, 118), fill=LINE, width=2)

    margin = 56
    gap = 28
    column = (width - 2 * margin - 3 * gap) // 4
    columns = [margin + i * (column + gap) for i in range(4)]
    labels = [T("左侧母图", "left master"), T("右侧母图", "right master"),
              T("左侧装配", "left assembly"), T("右侧装配", "right assembly")]
    row_step = 396
    image_height = 286
    label_font = font(24)
    number_font = font(40, True)
    name_font = font(34, True)
    tag_font = font(24)
    footer_font = font(20)

    for row, (i, name) in enumerate(zip(range(1, 6), NAMES)):
        top = 130 + row * row_step
        folder = DELIVERY / f"{i:02d}_{name}"
        sources = [
            MASTERS / f"hl{i}.png",
            MASTERS / f"hr{i}.png",
            folder / "装配_左侧.jpg",
            folder / "装配_右侧.jpg",
        ]
        draw.text((margin, top), f"{i:02d}", font=number_font, fill=ORANGE)
        number_width = draw.textlength(f"{i:02d}", font=number_font)
        draw.text((margin + number_width + 22, top + 3), name, font=name_font, fill=INK)
        draw.text(
            (width - margin, top + 12),
            T("左右镜像 · 同一母图", "mirrored - same master") if i == 1 else T("左右独立母图", "independent masters"),
            font=tag_font,
            fill=GREY,
            anchor="ra",
        )

        for col, (label, source) in enumerate(zip(labels, sources)):
            left = columns[col]
            draw.text((left + column // 2, top + 54), label, font=label_font, fill=GREY, anchor="ma")
            if not source.is_file():
                raise FileNotFoundError(source)
            with Image.open(source) as source_image:
                tile, off_x, off_y = fitted(source_image, column, image_height)
            x, y = left + off_x, top + 88 + off_y
            mask = rounded_mask(tile.size)
            canvas.paste(tile, (x, y), mask)

        line_y = top + 88 + image_height + 10
        draw.line((margin, line_y, width - margin, line_y), fill=LINE, width=1)

    footer = T("主壳 24 片 · 帽檐 16 片　｜　母图与装配图仅作对照，实尺寸打印请用各款刀线、PDF，先核对 100 mm 标尺。",
               "24 H + 16 V pieces | masters and assemblies are for reference only; print the 1:1 cut lines and PDFs.")
    draw.text((margin, height - 42), footer, font=footer_font, fill=GREY)
    return canvas


def main():
    canvas = build()
    out = DELIVERY / "五款非对称总览.jpg"
    with tempfile.TemporaryDirectory(dir=DELIVERY, prefix="__总览_") as temp:
        path = Path(temp) / times_name()
        canvas.save(path, "JPEG", quality=94, subsampling=0, optimize=True)
        with Image.open(path) as check:
            check.load()
            if check.size != SIZES:
                raise RuntimeError("总览图尺寸异常")
        os.replace(path, out)
    print(f"已生成 {out} {canvas.size[0]}×{canvas.size[1]}")


def times_name():
    return "五款非对称总览.jpg"


if __name__ == "__main__":
    main()
