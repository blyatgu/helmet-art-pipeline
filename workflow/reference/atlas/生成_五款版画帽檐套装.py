# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Runs on the neutral fixture via examples/production_extras.py (HELMET_WORKSPACE=<root>; HELMET_ATLAS_DIR=<shell>).
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""Generate an independent 16-piece visor package from one 1280x1024 visor master."""
from pathlib import Path
import argparse, sys, json, shutil
import numpy as np
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from export import pieces, boards, clip_pngs, sheet, emit_vectors, design_sheet, pad, dpi
from groupmap import Layout, Painter, opposite
from previewmap import Board, viewfiles
import previewmap


def generate(source, out):
    source = Path(source)
    out = Path(out) / "帽檐"
    out.mkdir(parents=True, exist_ok=True)
    im = Image.open(source).convert("RGB")
    if im.size != (1280, 1024):
        raise ValueError(f"母图规格错误 {im.size}")
    right = [k for k in pieces if k.startswith("V") and k.endswith("R")]
    left = [k for k in pieces if k.startswith("V") and k.endswith("L")]
    layout = Layout(right, mode="auto")
    painter = Painter(layout, im)
    art = {k: painter.render(k) for k in right}
    raw = out / "帽檐16片原色贴图"
    raw.mkdir(exist_ok=True)
    for k, a in art.items():
        a.save(raw / (k + ".png"), dpi=(dpi, dpi), compress_level=4)
    for k, a in list(art.items()):
        art[opposite(k)] = ImageOps.mirror(a)
    for k in left:
        art[k].save(raw / (k + ".png"), dpi=(dpi, dpi), compress_level=4)
    clip_pngs(out, parts={k: pieces[k] for k in right + left}, art_dir=raw)
    sheet(out / "V_帽檐_实尺寸试贴纸样.pdf", "V", True, art_dir=raw)
    sheet(out / "V_帽檐_印刷出血2mm.pdf", "V", False, art_dir=raw)
    emit_vectors(out, parts={k: pieces[k] for k in right + left}, panels={"V": boards["V"]}, templates=False)
    design_sheet(out, panels={"V": boards["V"]}, art_dir=raw)
    for mode in ["V"]:
        base, tags = viewfiles(mode)
        pix = base.copy()
        for k in right + left:
            if tags.get(k) is not None:
                previewmap._paint(pix, base, tags[k], np.asarray(art[k].convert("RGBA")))
        Image.fromarray(pix).save(out / "帽檐16片_装配视角预览.jpg", quality=95, subsampling=0)
    shutil.copy2(source, out / "帽檐母图.png")
    with open(out / "帽檐说明.txt", "w", encoding="utf-8-sig") as f:
        f.write("帽檐为独立设计和独立刀线，按V01R–V08R及其镜像V01L–V08L共16片展开。\n主壳与帽檐分别打印及裁切。PDF按1:1毫米版面，打印需选择实际大小，先校验右上角100 mm标尺。刀线和印刷稿不要分别缩放。此为模型试贴设计，正式贴合前请在实盔上核对安装孔、风道、结构边缘和材料伸缩。\n")
    print("帽檐完成", source.name, len(right + left), out)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--art", required=True)
    p.add_argument("--output-dir", required=True)
    a = p.parse_args()
    generate(a.art, a.output_dir)
