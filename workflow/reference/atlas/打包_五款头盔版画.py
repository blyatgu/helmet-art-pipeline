# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Runs on the neutral fixture via examples/production_extras.py (HELMET_WORKSPACE=<root>; HELMET_ATLAS_DIR=<shell>).
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""Original historical package builder: per-design vendor zips and full delivery zip.

Reads a delivery tree from the private workspace or the neutral fixture
(``HELMET_WORKSPACE`` = project root; the legacy tree lives under
``artwork_data/custom_art/shell_atlas/review/artwork_series/legacy/legacy_delivery``).
Design folders follow ``0i_design_0i`` / ``0i_legacy_design_0i`` naming in the
public reference.  PDF checks use the standard library only.
"""
from pathlib import Path
import io
import os
import re
import shutil
import sys
import zipfile

from PIL import Image

WS = Path(os.environ.get("HELMET_WORKSPACE", Path(__file__).resolve().parents[3]))
ROOT = (WS / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series" / "legacy"
        / "legacy_delivery")
STYLE_DIRS = sorted(p for p in ROOT.iterdir() if p.is_dir() and p.name[:2] in {"01", "02", "03", "04", "05"} and p.name[2:3] == "_")
if len(STYLE_DIRS) != 5:
    raise RuntimeError(f"预期五款设计，实际找到 {len(STYLE_DIRS)} 款。")


_PAGE = re.compile(rb"/Type\s*/Page\b")
_BOX = re.compile(rb"/MediaBox\s*\[\s*([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)\s*\]")


def pdf_layout(data):
    """Stdlib-only PDF page count + MediaBox in mm (no PyMuPDF import)."""
    if not data.startswith(b"%PDF-"):
        raise RuntimeError("不是有效 PDF。")
    pages = len(_PAGE.findall(data))
    if not pages:
        m = re.search(rb"/Type\s*/Pages\b(?:(?!endobj).)*?/Count\s+(\d+)", data, re.S)
        pages = int(m.group(1)) if m else 0
    m = _BOX.search(data)
    if not m:
        raise RuntimeError("PDF 缺少 MediaBox。")
    return pages, (float(m.group(3)) * 25.4 / 72.0, float(m.group(4)) * 25.4 / 72.0)


def write_path(out_zip, arcname, path):
    with path.open("rb") as src, out_zip.open(arcname, "w", force_zip64=True) as dst:
        shutil.copyfileobj(src, dst, 1024 * 1024)


def write_nested_main(out_zip, style):
    main = style / "主壳"
    package = main / "主壳连图厂家核对包.zip"
    if not package.is_file():
        raise FileNotFoundError(package)
    with zipfile.ZipFile(package) as nested:
        for info in sorted(nested.infolist(), key=lambda x: x.filename):
            if info.is_dir():
                continue
            arcname = f"主壳/{info.filename}"
            with nested.open(info) as src, out_zip.open(arcname, "w", force_zip64=True) as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)


def refresh_main_package(style):
    main = style / "主壳"
    target = main / "主壳连图厂家核对包.zip"
    temp = target.with_name(target.name + ".partial")
    if temp.exists():
        temp.unlink()
    with zipfile.ZipFile(target) as source, zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as out:
        refreshed_files = {"主壳母图_原生1280x1024.png", "H_主壳_分层设计.svg", "说明.md"}
        for info in sorted(source.infolist(), key=lambda x: x.filename):
            if info.is_dir() or info.filename in refreshed_files:
                continue
            with source.open(info) as src, out.open(info.filename, "w", force_zip64=True) as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
        for filename in sorted(refreshed_files):
            file = main / filename
            if not file.is_file():
                raise FileNotFoundError(file)
            write_path(out, filename, file)
    os.replace(temp, target)


def build_style(style, target):
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as out:
        write_nested_main(out, style)
        visor = style / "帽檐"
        for file in sorted(visor.rglob("*")):
            if file.is_file():
                write_path(out, file.relative_to(style).as_posix(), file)
        for name in ["local_generation_params.json", "readme.txt"]:
            file = style / name
            write_path(out, name, file)
            prompt = ROOT / "prompts" / f"{style.name[:2]}_{style.name[3:]}.txt"
        if prompt.is_file():
                write_path(out, f"prompts/{prompt.name}", prompt)


def validate_style(path, style_name):
    with zipfile.ZipFile(path) as archive:
        damaged = archive.testzip()
        if damaged:
            raise RuntimeError(f"{path.name} 内文件校验失败：{damaged}")
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise RuntimeError(f"{style_name} 的厂家包存在重名条目。")
        h = [n for n in names if "主壳24片原色贴图/" in n and Path(n).name.startswith("H") and n.endswith(".png")]
        v = [n for n in names if "帽檐16片原色贴图/" in n and Path(n).name.startswith("V") and n.endswith(".png")]
        hc = [n for n in names if "/透明分片/" in n and Path(n).name.startswith("H") and n.endswith(".png")]
        vc = [n for n in names if "/透明分片/" in n and Path(n).name.startswith("V") and n.endswith(".png")]
        if (len(h), len(v), len(hc), len(vc)) != (24, 16, 24, 16):
            raise RuntimeError(f"{style_name} 片数不匹配，主壳 {len(h)}，帽檐 {len(v)}，透明主壳 {len(hc)}，透明帽檐 {len(vc)}。")
        if any("RealESRGAN" in n or "超分实验" in n for n in names):
            raise RuntimeError(f"{style_name} 的厂家包混入实验文件。")
        for layer_name, expected_count, marker in [("主壳/H_主壳_分层设计.svg", 24, b'<g id="print_H'), ("帽檐/V_帽檐_分层设计.svg", 16, b'<g id="print_V')]:
            if layer_name not in names:
                raise RuntimeError(f"{style_name} 缺少可编辑图层：{layer_name}")
            data = archive.read(layer_name)
            if data.count(marker) != expected_count:
                raise RuntimeError(f"{style_name} 分层图数量异常：{layer_name}")
        for name, expected in [("主壳/H_主壳_实尺寸试贴纸样.pdf", (740, 505)), ("主壳/H_主壳_印刷出血2mm.pdf", (740, 505)), ("帽檐/V_帽檐_实尺寸试贴纸样.pdf", (440, 285)), ("帽檐/V_帽檐_印刷出血2mm.pdf", (440, 285))]:
            data = archive.read(name)
            pages, mm = pdf_layout(data)
            if pages != 1 or any(abs(a - b) > 0.2 for a, b in zip(mm, expected)):
                raise RuntimeError(f"{style_name} PDF 版面异常：{name} {mm}。")
        data = archive.read("主壳/主壳母图_原生1280x1024.png")
        with Image.open(io.BytesIO(data)) as im:
            if im.size != (1280, 1024):
                raise RuntimeError(f"{style_name} 原生主壳母图规格异常：{im.size}")
        return len(names), path.stat().st_size


def atomic_archive(target, builder):
    temp = target.with_name(target.name + ".partial")
    if temp.exists():
        temp.unlink()
    builder(temp)
    os.replace(temp, target)


def main():
    style_archives = []
    for style in STYLE_DIRS:
        refresh_main_package(style)
        target = ROOT / f"{style.name}_厂家套装.zip"
        atomic_archive(target, lambda tmp, d=style: build_style(d, tmp))
        count, size = validate_style(target, style.name)
        print(f"{style.name} 已验证，{count} 项，{size/1024/1024:.1f} MB。", flush=True)
        style_archives.append((style, target))

    full = ROOT / "artwork_series_完整交付.zip"

    def build_full(temp):
        with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as out:
            for style, package in style_archives:
                with zipfile.ZipFile(package) as source:
                    for info in sorted(source.infolist(), key=lambda x: x.filename):
                        if info.is_dir():
                            continue
                        arcname = f"{style.name}/{info.filename}"
                        with source.open(info) as src, out.open(arcname, "w", force_zip64=True) as dst:
                            shutil.copyfileobj(src, dst, 1024 * 1024)
            for name in ["交付说明.md", "素材来源与设计方向.md", "五款版画总览.jpg"]:
                write_path(out, name, ROOT / name)
            # Original indentation put this loop after the ``with`` block, so any
            # prompt file made the full archive fail with "ZIP archive already
            # closed".  Keep the intended behaviour: prompts ride inside the zip.
            for file in sorted((ROOT / "prompts").glob("*.txt")):
                write_path(out, f"prompts/{file.name}", file)

    atomic_archive(full, build_full)
    with zipfile.ZipFile(full) as archive:
        damaged = archive.testzip()
        if damaged:
            raise RuntimeError(f"完整交付包校验失败：{damaged}")
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise RuntimeError("完整交付压缩包存在重名条目。")
        if sum(any(n.startswith(f"{s.name}/") for n in names) for s in STYLE_DIRS) != 5:
            raise RuntimeError("完整交付压缩包未包含全部五套。")
        if any("RealESRGAN" in n or "超分实验" in n for n in names):
            raise RuntimeError("完整交付包混入了实验稿。")
    print(f"完整包已验证，{full.stat().st_size/1024/1024:.1f} MB。", flush=True)


if __name__ == "__main__":
    main()
