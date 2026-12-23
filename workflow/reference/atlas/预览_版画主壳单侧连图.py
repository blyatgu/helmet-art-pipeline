# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Runs on the neutral fixture via examples/production_extras.py (HELMET_WORKSPACE=<root>; HELMET_ATLAS_DIR=<shell>).
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""只在review内生成主壳单侧连图试稿，不改动正式贴图。"""
from pathlib import Path
import os
import argparse
import shutil
import sys
import zipfile

import numpy as np
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
WS = Path(os.environ.get("HELMET_WORKSPACE", Path(__file__).resolve().parents[3]))
CASE = WS / "artwork_data" / "custom_art" / "shell_atlas"
sys.path.insert(0, str(HERE))

from export import pieces, clip_pngs, sheet, boards, design_sheet
from groupmap import Layout, Painter, opposite
import previewmap
from previewmap import Board, viewfiles


DEFAULT_ART = CASE / "review" / "legacy_design_01_主壳单侧母图5比4.png"
DEFAULT_OUT = CASE / "review" / "legacy_design_01_主壳单侧连图试贴"


def save_side(out, keys, art, label):
    folder = out / label
    raw = folder / "片图原色"
    raw.mkdir(parents=True, exist_ok=True)
    for key in keys:
        art_for_piece = art[key]
        art_for_piece.save(raw / f"{key}.png", dpi=(600, 600), compress_level=4)
    clip_pngs(folder, parts={key: pieces[key] for key in keys}, art_dir=raw)
    return raw, folder


def main():
    parser = argparse.ArgumentParser(description="为一款母图生成主壳左右镜像试贴与厂家核对文件")
    parser.add_argument("--art", default=str(DEFAULT_ART), help="5:4 原始母图路径")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUT), help="独立试贴输出目录")
    args = parser.parse_args()
    art_path = Path(args.art)
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    ART = art_path
    if not ART.is_file():
        raise FileNotFoundError(ART)
    source = Image.open(ART).convert("RGB")
    if source.width * 4 != source.height * 5:
        raise ValueError(f"母图必须为 5:4，当前为 {source.width}×{source.height}。")
    right_keys = [key for key in pieces if key.startswith("H") and key.endswith("R")]
    left_keys = [key for key in pieces if key.startswith("H") and key.endswith("L")]
    right_layout = Layout(right_keys, mode="auto")
    right_painter = Painter(right_layout, source)
    right_art = {key: right_painter.render(key) for key in right_keys}
    left_art = {opposite(key): ImageOps.mirror(image) for key, image in right_art.items()}
    _, right_folder = save_side(out, right_keys, right_art, "右侧原稿")
    _, left_folder = save_side(out, left_keys, left_art, "左侧镜像")
    all_raw = out / "主壳24片原色贴图"
    all_raw.mkdir(parents=True, exist_ok=True)
    for key, image in {**right_art, **left_art}.items():
        image.save(all_raw / f"{key}.png", dpi=(600, 600), compress_level=4)
    Board(right_layout, (2200, 1760), guide=True, labels=True).draw(source.convert("RGBA"), right_painter.place).save(
        right_folder / "右侧原稿_展开核对.png"
    )
    left_layout = Layout(left_keys, mode="auto")
    left_painter = Painter(left_layout, ImageOps.mirror(source))
    Board(left_layout, (2200, 1760), guide=True, labels=True).draw(
        ImageOps.mirror(source).convert("RGBA"), left_painter.place
    ).save(left_folder / "左侧镜像_展开核对.png")

    overlays = {**right_art, **left_art}
    for view, keys in [("R", right_keys), ("L", left_keys), ("E", right_keys + left_keys), ("B", right_keys + left_keys)]:
        base, tags = viewfiles(view)
        pixels = base.copy()
        for key in keys:
            tag = tags.get(key)
            if tag is not None:
                previewmap._paint(pixels, base, tag, np.asarray(overlays[key].convert("RGBA")))
        Image.fromarray(pixels).save(out / f"模型预览_{view}.jpg", quality=94, subsampling=0)

    sheet(out / "H_主壳_实尺寸试贴纸样.pdf", "H", True, art_dir=all_raw)
    sheet(out / "H_主壳_印刷出血2mm.pdf", "H", False, art_dir=all_raw)
    design_sheet(out, panels={"H": boards["H"]}, art_dir=all_raw)
    for suffix in (".svg", ".dxf"):
        cut = CASE / "平面出图" / f"H_主壳_刀线{suffix}"
        if cut.is_file():
            shutil.copy2(cut, out / cut.name)
    shutil.copy2(ART, out / "主壳单侧母图5比4.png")
    (out / "说明.md").write_text(
        """# 主壳单侧连图试贴

本目录使用右侧 12 片 `H01R–H12R` 作为母版，并将每片水平镜像到左侧对应片 `H01L–H12L`。PNG、透明分片、展开核对、4 个模型预览角度以及 1:1 试贴页和 2 mm 出血印刷页均由项目现有映射与出图模块生成。

本目录与正式贴图分离，未改动 `贴图`、`换图备份` 或 Blender 工程。模型预览用于检查落点和整体连续性，不能代替实体试贴。提交厂家前仍需核对安装孔、边缘、排气和结构缝。
""",
        encoding="utf-8",
    )
    with zipfile.ZipFile(out / "主壳连图厂家核对包.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(out.rglob("*")):
            if path.is_file() and path.name != "主壳连图厂家核对包.zip":
                archive.write(path, path.relative_to(out))
    print(f"右侧主壳：{len(right_keys)}片，展开约 {right_layout.size[0]:.1f}×{right_layout.size[1]:.1f} mm")
    print(f"左侧镜像：{len(left_keys)}片，展开约 {left_layout.size[0]:.1f}×{left_layout.size[1]:.1f} mm")
    print(f"试稿输出：{out}")


if __name__ == "__main__":
    main()
