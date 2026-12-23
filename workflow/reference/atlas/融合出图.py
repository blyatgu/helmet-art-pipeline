# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Runs on the neutral fixture via examples/production_extras.py (HELMET_WORKSPACE=<root>; HELMET_ATLAS_DIR=<shell>).
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""Original composite production entry: master -> pieces, vectors, PDFs, assembly previews, zips.

The old per-design visual notes are private; generic labels replace them here.
Set ``HELMET_WORKSPACE`` to the private workspace before use.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _d in (HERE.parent / "composition", HERE):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

from 融合预览 import *
import export as ex, zipfile, shutil
import re as _re

_PAGE=_re.compile(rb"/Type\s*/Page\b")
_BOX=_re.compile(rb"/MediaBox\s*\[\s*([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)\s*\]")
def pdf_page_count(data):
    """Stdlib-only page count for the ReportLab PDFs (PyMuPDF is not required)."""
    if not data.startswith(b"%PDF-"):raise ValueError("不是有效 PDF")
    n=len(_PAGE.findall(data))
    if n:return n
    m=_re.search(rb"/Type\s*/Pages\b(?:(?!endobj).)*?/Count\s+(\d+)",data,re.S)
    return int(m.group(1)) if m else 0
def pdf_mediabox_mm(data):
    m=_BOX.search(data)
    if not m:raise ValueError("PDF 缺少 MediaBox")
    return float(m.group(3))*25.4/72.0,float(m.group(4))*25.4/72.0

root = w.parent / "legacy" / "fusion_deliveries"
names = ["design_01", "design_02", "design_03", "design_04", "design_05"]
notes = [f"design_{i:02d} composite proof; see the private creative brief for visual direction." for i in range(1, 6)]
info = """每款以 2000 × 1600 像素右侧合成母图连片取景，主壳与帽檐单独映射、逐片左右镜像。母图含片外画面，落点请以装配图为准。SVG 按片分层，图案已合成。
试贴纸样按实际大小打印，量取 100 mm 标尺，实盔复核风道、安装孔、接缝和曲面回弹。主壳 740 × 505 mm，帽檐 440 × 285 mm。生产用出血 2 mm 的 PDF 配同名部件刀线，SVG 和 DXF 二选一，勿二次缩放。颜色和原素材清晰度需实物打样确认。
"""


def make(i):
    d = root / f"0{i}_{names[i-1]}"
    d.mkdir(parents=True, exist_ok=True)
    (d / "打样说明.txt").write_text(notes[i-1] + "\n" + info, encoding="utf-8-sig")
    art = {}
    for g, name, n in [("H", "主壳", 24), ("V", "帽檐", 16)]:
        folder = d / name
        raw = folder / "原色分片"
        raw.mkdir(parents=True, exist_ok=True)
        source = w / f"{g.lower()}{i}.png"
        shutil.copyfile(source, folder / "右侧连图母图.png")
        im = Image.open(source)
        parts = {k: v for k, v in pieces.items() if k.startswith(g)}
        keys = [k for k in parts if k.endswith("R")]
        layout = Layout(keys, mode="auto")
        paint = Painter(layout, im)
        pm.Board(layout, (2000, 1600), guide=True, labels=True).draw(im.convert("RGBA"), paint.place).save(folder / "右侧展开核对.png")
        for k in keys:
            a = paint.render(k)
            for key, b in [(k, a), (opposite(k), ImageOps.mirror(a))]:
                b.save(raw / (key + ".png"), dpi=(600, 600), compress_level=2)
                art[key] = np.asarray(b.convert("RGBA"))
        ex.clip_pngs(folder, parts=parts, art_dir=raw)
        ex.emit_vectors(folder, parts=parts, panels={g: ex.boards[g]}, templates=False)
        ex.design_sheet(folder, panels={g: ex.boards[g]}, art_dir=raw)
        for test, suffix in [(True, "实尺寸试贴纸样"), (False, "印刷出血2mm")]:
            f = folder / f"{g}_{name}_{suffix}.pdf"
            ex.sheet(f, g, test, art_dir=raw)
            _data = f.read_bytes()
            assert pdf_page_count(_data) == 1 and all(
                abs(a - b) <= .1 for a, b in zip(pdf_mediabox_mm(_data), ex.boards[g]["wh"])), f.name
        assert (folder / f"{g}_{name}_分层设计.svg").read_bytes().count(b'<g id="print_') == n
        for ext in ["svg", "dxf"]:
            f = folder / f"{g}_{name}_刀线.{ext}"
            assert f.read_bytes() == (ex.ROOT / "平面出图" / f.name).read_bytes()
        print(i, name, "已出图并核对", flush=True)
    for mode, label in zip("RLEBV", ["右侧", "左侧", "斜俯视", "顶部", "帽檐"]):
        view(art, mode).save(d / f"装配_{label}.jpg", quality=96, subsampling=0)
    print(i, "装配完成", flush=True)


if __name__ == "__main__":
    for i in sys.argv[1:]:
        make(int(i))
