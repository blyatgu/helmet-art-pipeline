# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Runs on the neutral fixture via examples/production_extras.py (HELMET_WORKSPACE=<project root>,
# HELMET_ATLAS_DIR=<project>/artwork_data/custom_art/shell_atlas).
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""Original composite acceptance checks and packaging helpers.

Checks piece counts, mirroring, alpha/mask equality, PDF image counts, zip
integrity and builds the overview sheet.  Per-design private notes are replaced
by generic labels in the companion module.  PDF checks use only the standard
library and the 32% check preview is built with Pillow, so no PyMuPDF is needed.
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _d in (HERE.parent / "atlas", HERE):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

from 融合出图 import *
from PIL import ImageChops


def check(d):
    for g, name, n in [("H", "主壳", 24), ("V", "帽檐", 16)]:
        folder = d / name
        for sub in ["透明分片", "原色分片"]:
            files = list((folder / sub).glob("*.png"))
            assert len(files) == n
            for f in files:
                im = Image.open(f)
                assert im.size == tuple(pieces[f.stem]["px"])
                if sub == "原色分片" and f.stem.endswith("R"):
                    assert not ImageChops.difference(im, ImageOps.mirror(Image.open(f.with_name(opposite(f.stem) + ".png")))).getbbox()
                if sub == "透明分片":
                    assert not ImageChops.difference(im.getchannel("A"), Image.open(ex.ROOT / "templates" / (f.stem + "_蒙版.png")).convert("L")).getbbox()
        # Stdlib-only PDF checks (no PyMuPDF): the fusion print sheets embed one
        # RGB image per piece and use the real board size as MediaBox.
        data = next(folder.glob("*印刷*.pdf")).read_bytes()
        images = data.count(b"/Subtype /Image")
        assert pdf_page_count(data) == 1, f"{d.name}/{g} 印刷 PDF 页数异常"
        assert images == n, f"{d.name}/{g} 印刷 PDF 图像数 {images} != {n}"
        box = pdf_mediabox_mm(data)
        assert all(abs(a - b) <= .1 for a, b in zip(box, ex.boards[g]["wh"])), f"{d.name}/{g} PDF 版面 {box}"
        # 32% check preview built with Pillow from the delivered raw pieces on the
        # board layout (the old version rasterised the PDF page through fitz).
        _check_preview(d, g, folder, w / f"{d.name[:2]}{g}.png")
        print(d.name, "分片、镜像、透明蒙版与印刷图像数通过", flush=True)


def _check_preview(d, g, folder, out_path):
    b = ex.boards[g]
    W, H = b["wh"]
    scale = .32 * 72.0 / 25.4                 # px per mm at the old 0.32 PDF zoom
    canvas = Image.new("RGB", (max(1, round(W * scale)), max(1, round(H * scale))), "white")
    for k, x, y, a in b["slots"]:
        im = Image.open(folder / "原色分片" / (k + ".png")).convert("RGB")
        fw, fh = (pieces[k]["wh"][0] + 4) * scale, (pieces[k]["wh"][1] + 4) * scale
        im = im.resize((max(1, round(fw)), max(1, round(fh))), Image.Resampling.LANCZOS)
        canvas.paste(im, (round(x * scale), round(y * scale)))
    canvas.save(out_path)


def _font_path(bold=False):
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    names = (("msyhbd.ttc", "simhei.ttf", "NotoSansCJK-Bold.ttc", "NotoSansCJK-Regular.ttc", "wqy-zenhei.ttc")
             if bold else
             ("msyh.ttc", "simhei.ttf", "NotoSansCJK-Regular.ttc", "NotoSansCJK-Bold.ttc", "wqy-zenhei.ttc"))
    for name in names:
        p = fonts / name
        if p.exists():
            return str(p)
    return None


_CJK_FONT = _font_path(False)
_CJK_FONT_BOLD = _font_path(True) or _CJK_FONT
_HAS_CJK = _CJK_FONT is not None


def T(cn, en):
    return cn if _HAS_CJK else en


def F(size, bold=False):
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


def pack(path, files, parent):
    with zipfile.ZipFile(path, "w", allowZip64=True) as z:
        for f in files:
            if f.is_file():
                z.write(f, f.relative_to(parent))
    with zipfile.ZipFile(path) as z:
        assert len(z.namelist()) == len(set(z.namelist())) and z.testzip() == None
        print(path.name, len(z.namelist()), "项校验通过", flush=True)


def catalog():
    a = Image.new("RGB", (1940, 2560), "#f5f3ed")
    draw = ImageDraw.Draw(a)

    def title(x, y, t, s, bold=False, color="#20262a"):
        draw.text((x, y), t, font=F(s, bold), fill=color)

    title(48, 21, "artwork_series", 54, True)
    title(1388, 47, T("主壳 24 片    /    帽檐 16 片    /    左右镜像",
                      "24 H pieces  /  16 V pieces  /  mirrored left-right"), 25)
    for i, d in enumerate(dirs):
        y = 112 + i * 486
        draw.line((50, y, 1890, y), fill="#b1aca1", width=2)
        title(50, y + 13, d.name.replace("_", "   "), 35, True)
        title(476, y + 21, notes[i], 24)
        for f, x, size, box in [("主壳/右侧连图母图.png", 46, (490, 392), None), ("装配_右侧.jpg", 555, (530, 401), (53, 141, 1120, 950)), ("装配_顶部.jpg", 1104, (292, 403), (250, 0, 930, 1040)), ("装配_帽檐.jpg", 1412, (477, 403), (137, 130, 1043, 864))]:
            im = Image.open(d / f)
            if box:
                im = im.crop(box)
            im.thumbnail(size, Image.Resampling.LANCZOS)
            a.paste(im, (x + (size[0] - im.width) // 2, y + 71 + (406 - im.height) // 2))
    a.save(root / "五款融合总览.jpg", quality=96, subsampling=0)
    a.resize((970, 1280)).save(w / "check.jpg", quality=94)


dirs = [root / f"0{i}_{name}" for i, name in enumerate(names, 1)]

if __name__ == "__main__":
    for j in sys.argv[1:]:
        if j == "all":
            catalog()
            (root / "先读我.txt").write_text(info + "\n" + "\n".join(d.name + "  " + note for d, note in zip(dirs, notes)) + "\n使用工程里的多片连图.cmd 可重新导入右侧连图母图。原图权利归原作者，商业使用前请确认授权。", encoding="utf-8-sig")
            pack(root / "五款融合_完整交付.zip", [f for f in sorted(root.rglob("*")) if f.suffix != ".zip"], root)
        else:
            d = dirs[int(j) - 1]
            assert (d / "装配_帽檐.jpg").is_file()
            if (d / "装配_正面.jpg").exists():
                (d / "装配_正面.jpg").rename(d / "装配_斜俯视.jpg")
            check(d)
            pack(root / (d.name + "_打样.zip"), sorted(d.rglob("*")), d)
