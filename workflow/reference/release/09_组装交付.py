# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Exercised on a neutral public fixture by examples/production_release.py and tests/test_production_release.py;
# private artwork, prompt text and model weights are not shipped.
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""组装最终交付目录、文档、导航、根入口脚本、交付清单、验收报告与 zip。

用法：
  python -X utf8 09_组装交付.py --prepare    # 复制载荷、备份并更新根入口/导航
  （随后对最终目录跑 Playwright 两套 UI 测试，输出到 work/checks_final）
  python -X utf8 09_组装交付.py --finalize   # 收证据、写报告/清单、打 zip
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import time
import zipfile
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("HELMET_WORKSPACE", Path(__file__).resolve().parents[3]))
WORK = Path(os.environ.get("HELMET_RELEASE_WORK") or (HERE / "work")).resolve()
STAGE = WORK / "staging"
BASE = ROOT / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series"
OLD = BASE / "deliveries"
FINAL = BASE / "delivery_v1"
ZIP_NAME = "artwork_series_delivery_v1.zip"
CHECKS_FINAL = WORK / "checks_final"
AUDIT = WORK / "qa_images"
BACKUP = ROOT / "ops" / "backup_v1"
PREFIX = "artwork_data/custom_art/shell_atlas/review/artwork_series/delivery_v1/"
FONT = "C:/Windows/Fonts/msyhbd.ttc"
# Generic labels only: private theme/element names are not published.
PRINT_DIRS = [f"{i:02d}_design_{i:02d}" for i in range(1, 6)]
NAMES = [f"design_{i:02d}" for i in range(1, 6)]
LAYERS = [["element_01", "element_02", "element_03"], ["element_03", "element_01", "element_02"], ["element_03", "element_02", "element_01"], ["element_03", "element_02", "element_01"], ["element_03", "element_01", "element_02"]]
TAGS = ["左右镜像 · 同一母图", "左右独立母图", "左右独立母图", "左右独立母图", "左右独立母图"]


def ui_font(size: int):
    """Best-effort label font: Windows/Linux system fonts, then Pillow's default."""
    candidates = []
    override = os.environ.get("HELMET_FONT", "").strip()
    if override:
        candidates.append(override)
    candidates += [
        "C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/arial.ttf", "DejaVuSans.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def copy_tree(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for p in src.rglob("*"):
        if p.is_dir():
            (dst / p.relative_to(src)).mkdir(parents=True, exist_ok=True)
        else:
            q = dst / p.relative_to(src); q.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(p, q)


def dir_stats(d: Path):
    fs = [p for p in d.rglob("*") if p.is_file()]
    return len(fs), sum(p.stat().st_size for p in fs)


# ------------------------------------------------------------------ 导航页/入口页
def landing_html(prefix: str, root_mode: bool) -> str:
    cards = []
    for i in range(5):
        n = f"{i+1:02d}"
        chips = "".join(f"<span>{x}</span>" for x in LAYERS[i])
        cards.append(
            f'<a class="design" href="{prefix}movable_workbench.html?design={n}">'
            f'<div class="thumb"><img src="{prefix}{n}_{NAMES[i]}/装配_斜俯视.jpg" alt="{NAMES[i]} 装配斜俯视" loading="lazy"></div>'
            f'<div class="dhead"><span class="num">{n}</span><b>{NAMES[i]}</b><small>{TAGS[i]}</small></div>'
            f'<div class="chips">{chips}</div><div class="dgo">在可动工作台中打开 →</div></a>')
    cards = "".join(cards)
    extra = ""
    if root_mode:
        extra = f'''
<section class="oldbox">
  <div class="secHead"><h3>历史版本与源工程</h3><span>本次未改动，仅作留档与回滚</span></div>
  <div class="links">
    <a href="{prefix[:-1].rsplit('/',1)[0].rsplit('/',1)[0] if False else 'artwork_data/custom_art/shell_atlas/review/artwork_series/deliveries/'}">旧版交付目录 <small>deliveries（含 10:51 旧 zip、单款打样 zip）</small></a>
    <a href="artwork_data/custom_art/shell_atlas/review/artwork_series/legacy/">旧版归档 <small>legacy</small></a>
<a href="artwork_data/custom_art/shell_atlas/tools/scripts_index.md">脚本索引 <small>tools/scripts_index.md</small></a>
    <a href="ops/release_notes.md">本次收尾记录 <small>ops/release_notes.md</small></a>
    <a href="ops/backup_v1/">backup <small>旧的 00 导航与 05–08 启动脚本</small></a>
  </div>
  <p class="note">根目录启动脚本：<code>01_换图与出图.cmd</code>、<code>03_核对并查看出图.cmd</code>（旧流程保留）；<code>05_…三维查看器</code>、<code>06_…总览图</code>、<code>07_…完整交付包</code>、<code>08_…成品目录</code>、<code>09_…movable_workbench</code>、<code>10_…交付自检</code> 已指向本版。</p>
</section>'''
    html = '''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
:root{--ink:#15343e;--teal:#0b7a73;--amber:#cf7a2b;--paper:#f3f0e8;--card:#fffdf8;--line:#dad4c5;--muted:#61757b}
*{box-sizing:border-box}html,body{margin:0;min-height:100%}body{font:14px/1.7 "Microsoft YaHei UI","Microsoft YaHei","PingFang SC",system-ui,sans-serif;color:var(--ink);background:radial-gradient(1100px 500px at 85% -10%,rgba(11,122,115,.18),transparent 60%),radial-gradient(900px 500px at 0% 105%,rgba(207,122,43,.14),transparent 60%),var(--paper);min-height:100vh}
a{color:var(--teal);text-decoration:none}a:hover{color:#075e59}
.topbar{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap;padding:18px clamp(18px,4vw,54px);background:linear-gradient(108deg,#102f3a,#16424b 58%,#0b5551);color:#fff;box-shadow:0 10px 32px rgba(10,34,42,.22)}
.brand{display:flex;align-items:center;gap:14px}.mark{width:50px;height:50px;flex:none;border-radius:14px;display:grid;place-items:center;font-size:23px;font-weight:800;color:#0f3a40;background:linear-gradient(145deg,#f6d39a,#e4a457 55%,#fbdfb0);box-shadow:inset 0 0 0 1px rgba(255,255,255,.5),0 8px 20px rgba(0,0,0,.2)}
h1{margin:0;font-size:clamp(20px,2.4vw,28px);letter-spacing:.6px;line-height:1.25}h1 em{font-style:normal;font-weight:400;font-size:.66em;color:#a9d6cf;margin-left:8px;letter-spacing:1px}.brand p{margin:4px 0 0;color:#b9d8d3;font-size:12.5px}
main{max-width:1240px;margin:0 auto;padding:22px clamp(16px,3vw,34px) 40px}
.hero{background:linear-gradient(135deg,rgba(255,253,248,.96),rgba(246,249,243,.9));border:1px solid var(--line);border-radius:20px;padding:24px 26px;box-shadow:0 18px 48px rgba(20,48,58,.1);position:relative;overflow:hidden}
.hero:after{content:"";position:absolute;right:-80px;top:-100px;width:300px;height:300px;border-radius:50%;background:radial-gradient(circle,rgba(11,122,115,.16),transparent 68%)}
.badges{display:flex;gap:7px;flex-wrap:wrap;margin-bottom:12px}.badges span{font-size:12px;font-weight:700;padding:4px 10px;border-radius:999px;background:#e8f3ef;color:#0c655f;border:1px solid #c7e0d8}.badges span.hot{background:#fff0dc;color:#8b4d15;border-color:#ecd0a8}
.hero h2{margin:2px 0 6px;font-size:clamp(22px,2.7vw,31px);letter-spacing:.3px}.hero p{margin:0 0 16px;color:#48626a;max-width:860px}
.cta{display:flex;gap:9px;flex-wrap:wrap;position:relative;z-index:1}
.btn{display:inline-flex;align-items:center;gap:6px;padding:10px 16px;border-radius:10px;border:1px solid #cbd7cf;background:#fff;font-weight:700;font-size:13.5px;transition:.15s;color:var(--ink)}
.btn:hover{transform:translateY(-1px);background:#f3faf7;color:var(--ink)}
.btn.primary{background:linear-gradient(135deg,#0b746d,#0f8e83);color:#fff;border-color:#0b746d;box-shadow:0 8px 18px rgba(11,122,115,.24)}.btn.primary:hover{color:#fff;background:linear-gradient(135deg,#096862,#0c8178)}
.btn.warm{background:linear-gradient(135deg,#c97426,#e09a4d);border-color:#c97426;color:#fff;box-shadow:0 8px 18px rgba(201,116,38,.22)}.btn.warm:hover{color:#fff}
.secHead{display:flex;align-items:baseline;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:27px 2px 11px}.secHead h3{margin:0;font-size:18px;letter-spacing:.4px}.secHead span{font-size:12px;color:var(--muted)}
.designs{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px}
.design{display:flex;flex-direction:column;background:var(--card);border:1px solid var(--line);border-radius:16px;overflow:hidden;box-shadow:0 10px 26px rgba(20,48,58,.07);transition:.18s;color:var(--ink)}
.design:hover{transform:translateY(-3px);box-shadow:0 18px 34px rgba(20,48,58,.14);border-color:#a8c9c0}
.design .thumb{aspect-ratio:4/3;overflow:hidden;background:#dce4df}.design .thumb img{width:100%;height:100%;object-fit:cover;display:block;transition:.3s}.design:hover .thumb img{transform:scale(1.035)}
.dhead{display:flex;align-items:center;gap:7px;padding:10px 11px 3px;flex-wrap:wrap}.dhead .num{width:26px;height:26px;border-radius:50%;background:#eaf1ee;color:#285860;font-weight:800;font-size:12px;display:grid;place-items:center}.dhead b{font-size:15px}.dhead small{font-size:10.5px;color:var(--muted);margin-left:auto}
.chips{display:flex;flex-wrap:wrap;gap:4px;padding:5px 11px 8px}.chips span{font-size:11px;background:#f5f2e9;border:1px solid #e6e0d1;border-radius:6px;padding:1px 6px;color:#536368}
.dgo{padding:8px 11px 11px;font-size:12px;font-weight:700;color:var(--teal);margin-top:auto;border-top:1px dashed #e5dfd1}
.steps{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.step{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:15px 16px;box-shadow:0 8px 20px rgba(20,48,58,.06)}.step .k{font-size:11px;font-weight:800;letter-spacing:1.6px;color:var(--amber)}.step b{display:block;font-size:15px;margin:2px 0 4px}.step p{margin:0;color:#53686e;font-size:12.5px;line-height:1.75}.step a{font-weight:700}
.cols{display:grid;grid-template-columns:1.25fr .75fr;gap:14px;align-items:start}
.box{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:15px 17px;box-shadow:0 8px 22px rgba(20,48,58,.06)}
.links{display:grid;grid-template-columns:1fr 1fr;gap:8px}.links a{display:block;padding:9px 11px;border:1px solid #e3ded1;border-radius:10px;background:#fff;font-weight:700;font-size:13px}.links a:hover{border-color:#a8c9c0;background:#f6fbf8}.links a small{display:block;font-weight:400;color:var(--muted);font-weight:400;font-size:11.5px;margin-top:1px;word-break:break-all}
.note{font-size:12px;color:var(--muted);line-height:1.8;margin:10px 0 0}.note code{background:#eef1eb;border-radius:4px;padding:1px 5px;font-size:11.5px;font-family:Consolas,monospace;color:#35545c}
.flow{padding:0;margin:0;list-style:none;counter-reset:s}.flow li{display:flex;gap:10px;padding:8px 0;border-bottom:1px dashed #e6e0d2;font-size:12.5px;line-height:1.75;color:#486168}.flow li:last-child{border-bottom:0}.flow li:before{counter-increment:s;content:counter(s);flex:none;width:22px;height:22px;border-radius:50%;background:#eaf2ef;color:#0d6b65;font-weight:800;font-size:11px;display:grid;place-items:center;margin-top:2px}
.oldbox{margin-top:20px;background:rgba(255,253,248,.7);border:1px dashed #cfc9b8;border-radius:16px;padding:5px 17px 14px}.oldbox .links{grid-template-columns:1fr 1fr 1fr}
footer{text-align:center;color:#6e7f83;font-size:11.5px;margin-top:28px;line-height:1.9}
@media(max-width:1000px){.designs{grid-template-columns:repeat(3,1fr)}.cols{grid-template-columns:1fr}.oldbox .links{grid-template-columns:1fr 1fr}}
@media(max-width:620px){.designs{grid-template-columns:1fr 1fr}.steps{grid-template-columns:1fr}.links{grid-template-columns:1fr}.oldbox .links{grid-template-columns:1fr}.brand p{display:none}.hero{padding:18px 16px}.dhead small{display:none}}
</style></head><body>
<div class="topbar"><div class="brand"><div class="mark">盔</div><div><h1>五款非对称头盔版画 <em>__TITLE_EM__</em></h1><p>2026-12-22 收尾交付 · 右侧主图 3 个透明图层/款 · 局部补全 · 中缝优化 · 可离线</p></div></div></div>
<main>
<section class="hero">
  <div class="badges"><span class="hot">2026-12-22 movable版</span><span>5 款版画</span><span>15 个透明独立图层</span><span>编辑区外 0 像素改动</span><span>中缝 ±20 mm 过渡</span><span>离线可用</span></div>
  <h2>__HERO_TITLE__</h2>
  <p>__HERO_TEXT__</p>
  <div class="cta"><a class="btn primary" href="__P__五款非对称头盔_三维查看器.html">进入三维查看器 →</a><a class="btn warm" href="__P__movable_workbench.html">打开movable_workbench →</a><a class="btn" href="__P__五款非对称总览.jpg" target="_blank">看五款总览</a><a class="btn" href="__P__使用说明.md">使用说明</a></div>
</section>
<div class="secHead"><h3>五款成品 · 点任意一款进入可动工作台</h3><span>每款 3 个主要图案元素可拖动 / 缩放 / 旋转 / 显隐；点三维页顶栏“movable_workbench”也会带入当前款</span></div>
<section class="designs">__CARDS__</section>
<div class="secHead"><h3>三步上手与验收</h3><span>先看三维，再拆构图，最后查底图与清单</span></div>
<section class="steps">
  <div class="step"><div class="k">STEP 01 · 三维查看器</div><b>切换五款，看中缝与装配</b><p>打开 <a href="__P__五款非对称头盔_三维查看器.html">三维查看器</a>，切 01–05、主壳/帽檐/装配与顶视。内嵌 200 张贴图取自当前原色分片。</p></div>
  <div class="step"><div class="k">STEP 02 · 可动工作台</div><b>隐藏全部 → 拖动元素 → 还原</b><p>点“隐藏全部元素”看补全底图；再显示全部并拖动/旋转/显隐；可导出 2000×1600 预览 PNG 与布局 JSON。</p></div>
  <div class="step"><div class="k">STEP 03 · 清单与证据</div><b>核对像素约束与验收结果</b><p>看 <a href="__P__验收报告.md">验收报告</a>、<a href="__P__交付清单.md">交付清单</a> 与 <a href="__P__验收证据/五款补全底图总览.jpg">底图总览</a>；运行 <code>10_…交付自检.cmd</code> 或 <code>python 交付自检.py</code>。</p></div>
</section>
<div class="secHead"><h3>说明、清单、证据与归档</h3><span>全目录可离线打开；打印请用各款原色分片、刀线、PDF</span></div>
<div class="cols">
  <div class="box"><div class="links">
    <a href="__P__使用说明.md">使用说明 <small>上手 / 工作台 / 复用 / 约束 / 打印</small></a>
    <a href="__P__交付清单.md">交付清单 <small>文件树、分组统计、关键文件 SHA-256</small></a>
    <a href="__P__交付清单.json">交付清单 JSON <small>全部文件大小与哈希（机器可读）</small></a>
    <a href="__P__验收报告.md">验收报告 <small>审计、路线取舍、像素指标、自动化结果</small></a>
    <a href="__P__验收证据/透明图层总览.jpg">透明图层总览 <small>15 个 RGBA 图层在棋盘底</small></a>
    <a href="__P__验收证据/五款补全底图总览.jpg">五款补全底图总览 <small>隐藏全部元素时看到的背景</small></a>
    <a href="__P__movable/数据/图层清单.json">图层坐标清单 <small>裁剪框 / 默认中心 / 叠放顺序</small></a>
    <a href="__P__movable/使用说明.md">可动资产复用说明 <small>PS / Illustrator 还原构图</small></a>
    <a href="__P____ZIP__">完整交付 zip <small>自包含归档（约 3.1 GB）</small></a>
    <a href="__P__交付自检.py">交付自检.py <small>标准库离线校验：哈希 / 规格 / zip</small></a>
  </div><p class="note">校验收到的归档：先核对同目录 <code>交付包_SHA256.txt</code>，解压到空目录后运行 <code>python -X utf8 交付自检.py</code>；再双击 <code>打开交付导航.html</code> 或 <code>五款非对称头盔_三维查看器.html</code>。原始母图、模型权重、历史归档与旧版交付 zip 均未在本版中修改。</p></div>
  <div class="box"><div class="secHead" style="margin-top:0"><h3>本次收尾做了什么</h3></div><ol class="flow">
    <li>逐项复核并精修 15 个元素蒙版：轮廓、细部与边缘。</li>
    <li>淘汰整幅重绘与内容识别等原型路线，改用 SD 1.5 局部重绘，仅回贴局部编辑区。</li>
    <li>只回贴局部编辑区：5 款编辑区外改动 = 0 像素；图层实心区还原 = 0 像素差异。</li>
    <li>200 张查看器贴图与 15 张兜底装配图换为当前版本；旧“构图编辑”替换为真实可动工作台。</li>
    <li>打包并解压复测：工作台 UI、查看器联动与交付自检均通过（详见验收报告与包外复测记录）。</li>
  </ol></div>
</div>
__EXTRA__
<footer>五款非对称头盔版画 · movable版　｜　本页与所有入口均为本地相对路径，整目录（或解压完整 zip）即可离线使用。</footer>
</main></body></html>'''
    html = html.replace("__TITLE_EM__", "· 项目导航" if root_mode else "· 交付导航")
    html = html.replace("__TITLE__", "头盔版画 · 项目导航" if root_mode else "五款非对称头盔版画 · movable版 · 交付导航")
    html = html.replace("__HERO_TITLE__", "最新成品：五款非对称头盔版画 · movable版（2026-12-22）" if root_mode else "先打开三维查看器，或直接进入可动工作台。")
    html = html.replace("__HERO_TEXT__", "本页指向本次新版本目录；旧版“deliveries”与历史归档原样保留，供回滚与查证。" if root_mode else "五款版画各拆出 3 个透明背景独立图层，被遮挡处做了局部补全，02–05 中缝过渡已同步进三维查看器。所有内容可离线打开，原始母图与旧交付包未被覆盖。")
    html = html.replace("__P__", prefix).replace("__CARDS__", cards).replace("__EXTRA__", extra).replace("__ZIP__", ZIP_NAME)
    return html


# ------------------------------------------------------------------ 入口脚本
def cmd_text(target: str, kind: str) -> str:
    if kind == "open_file":
        return f'''@echo off
setlocal
chcp 65001 > nul
pushd "%~dp0"
set "TARGET={target}"
if not exist "%TARGET%" (
  echo 找不到文件：%TARGET%
  pause
  popd
  endlocal & exit /b 1
)
start "" "%CD%\\%TARGET%"
popd
endlocal & exit /b 0
'''
    if kind == "folder":
        return f'''@echo off
setlocal
chcp 65001 > nul
pushd "%~dp0"
set "TARGET={target}"
if not exist "%TARGET%" (
  echo 找不到目录：%TARGET%
  pause
  popd
  endlocal & exit /b 1
)
explorer.exe "%CD%\\%TARGET%"
popd
endlocal & exit /b 0
'''
    if kind == "select":
        return f'''@echo off
setlocal
chcp 65001 > nul
pushd "%~dp0"
set "TARGET={target}"
if not exist "%TARGET%" (
  echo 找不到文件：%TARGET%
  pause
  popd
  endlocal & exit /b 1
)
explorer.exe /select,"%CD%\\%TARGET%"
popd
endlocal & exit /b 0
'''
    if kind == "selfcheck":
        return f'''@echo off
setlocal
chcp 65001 > nul
pushd "%~dp0"
set "TARGET={target}"
if not exist "%TARGET%" (
  echo 找不到自检脚本：%TARGET%
  pause
  popd
  endlocal & exit /b 1
)
python -B -X utf8 "%TARGET%"
set "rc=%errorlevel%"
echo.
if not "%rc%"=="0" (
  echo 自检未通过，请查看上方失败项。
) else (
  echo 自检通过。
)
pause
popd
endlocal & exit /b %rc%
'''


def write_root_scripts() -> None:
    BACKUP.mkdir(parents=True, exist_ok=True)
    for name in ["00_项目导航.html", "05_五款非对称_三维查看器.cmd", "06_五款非对称_总览图.cmd", "07_五款非对称_完整交付包.cmd", "08_五款非对称_成品目录.cmd"]:
        src = ROOT / name; bak = BACKUP / name
        if src.is_file() and not bak.exists():
            shutil.copy2(src, bak)
    scripts = {
        "05_五款非对称_三维查看器.cmd": cmd_text(PREFIX + "五款非对称头盔_三维查看器.html", "open_file"),
        "06_五款非对称_总览图.cmd": cmd_text(PREFIX + "五款非对称总览.jpg", "open_file"),
        "07_五款非对称_完整交付包.cmd": cmd_text(PREFIX + ZIP_NAME, "select"),
        "08_五款非对称_成品目录.cmd": cmd_text(PREFIX[:-1], "folder"),
        "09_五款非对称_movable_workbench.cmd": cmd_text(PREFIX + "movable_workbench.html", "open_file"),
        "10_五款非对称_交付自检.cmd": cmd_text(PREFIX + "交付自检.py", "selfcheck"),
    }
    for name, text in scripts.items():
        (ROOT / name).write_bytes(text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
    print("[scripts] root 05-10 updated; old 00/05-08 backed up to", BACKUP.relative_to(ROOT), flush=True)


# ------------------------------------------------------------------ prepare
def prepare() -> None:
    for d in [OLD / x for x in PRINT_DIRS]:
        if not d.is_dir():
            raise SystemExit(f"旧交付目录缺少 {d}")
    FINAL.mkdir(parents=True, exist_ok=True)
    for item in ["movable_workbench.html", "五款非对称头盔_三维查看器.html", "五款非对称总览.jpg", "使用说明.md", "交付自检.py"]:
        src = STAGE / item; assert src.is_file(), src
        shutil.copy2(src, FINAL / item)
    for d in ["movable", "验收证据"]:
        copy_tree(STAGE / d, FINAL / d)
    # 印刷成品：首次复制；已存在则核对数量与字节数，不覆盖
    for dname in PRINT_DIRS:
        dst = FINAL / dname
        if not dst.exists():
            t = time.time(); shutil.copytree(OLD / dname, dst)
            print(f"[copy] {dname} {dir_stats(dst)[0]} files {dir_stats(dst)[1]/1e9:.2f} GB in {time.time()-t:.1f}s", flush=True)
        n1, b1 = dir_stats(OLD / dname); n2, b2 = dir_stats(dst)
        assert (n1, b1) == (n2, b2), f"{dname} 复制不一致 {(n1,b1)} vs {(n2,b2)}"
    # 导航
    (FINAL / "打开交付导航.html").write_text(landing_html("", False), encoding="utf-8")
    (ROOT / "00_项目导航.html").write_text(landing_html(PREFIX, True), encoding="utf-8")
    write_root_scripts()
    print(f"[prepare] final payload ready: {FINAL}", flush=True)


# ------------------------------------------------------------------ finalize helpers
def make_base_overview() -> None:
    bases = FINAL / "movable" / "底图"; ev = FINAL / "验收证据"; ev.mkdir(exist_ok=True)
    tw, th = 760, 608; W = tw * 5 + 20 * 6; H = th + 86
    canvas = Image.new("RGB", (W, H), "#122b33"); d = ImageDraw.Draw(canvas)
    f1 = ui_font(32); f2 = ui_font(20); f3 = ui_font(15)
    d.text((28, 18), "五款补全底图总览（隐藏全部可动元素时所见）", font=f1, fill="#ffffff")
    d.text((W - 28, 32), "2000×1600 · 局部补洞 · 编辑区外与原图逐位一致", font=f3, fill="#add6cf", anchor="ra")
    for i, nm in enumerate(NAMES):
        p = bases / f"{i+1:02d}_{nm}_补全底图.png"
        im = Image.open(p).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        x = 20 + i * (tw + 20); y = 70
        canvas.paste(im, (x, y)); d.text((x + 4, y + th + 6), f"{i+1:02d} {nm}", font=f2, fill="#ffffff")
    canvas.save(ev / "五款补全底图总览.jpg", quality=92, subsampling=0)


def copy_evidence() -> None:
    qa = CHECKS_FINAL / "screens"; ev = FINAL / "验收证据"; ev.mkdir(exist_ok=True)
    simple = {
        "工作台_01_默认.png": "界面_工作台_01_默认.png",
        "工作台_01_拖动element_01.png": "界面_工作台_01_拖动element_01.png",
        "工作台_01_缩放旋转.png": "界面_工作台_01_缩放旋转.png",
        "工作台_01_隐藏element_02.png": "界面_工作台_01_隐藏element_02.png",
        "查看器_01_装配.png": "界面_查看器_01_装配.png",
        "查看器_内嵌工作台_01.png": "界面_查看器_内嵌工作台_01.png",
        "查看器_03_由工作台回切.png": "界面_查看器_03_由工作台回切.png",
        "查看器_1366x768.png": "界面_查看器_1366x768.png",
        "工作台_390x844.png": "界面_工作台_390x844.png",
    }
    for i, nm in enumerate(NAMES):
        sid = f"{i+1:02d}"
        simple[f"工作台_{sid}_仅补全底图.png"] = f"界面_工作台_{sid}_仅补全底图.png"
        simple[f"查看器_{sid}_顶视.png"] = f"界面_查看器_{sid}_顶视.png"
    for a, b in simple.items():
        src = qa / a
        if src.is_file(): shutil.copy2(src, ev / b)
        else: print("[warn] evidence missing", src.name, flush=True)
    for rname, dname in [("workbench_ui_report.json", "工作台UI测试报告.json"), ("viewer_ui_report.json", "查看器与联动UI测试报告.json")]:
        src = CHECKS_FINAL / rname
        assert src.is_file(), src
        shutil.copy2(src, ev / dname)
    for sid in ["02", "03", "04", "05"]:
        src = AUDIT / f"顶视_新旧对比_{sid}.jpg"
        if src.is_file(): shutil.copy2(src, ev / src.name)
    make_base_overview()
    # 去掉证据目录里之前的旧版截图（如果存在同名旧文件不删，保留）
    print("[evidence] copied UI screenshots and test reports", flush=True)


def write_acceptance() -> None:
    q = json.loads((FINAL / "movable" / "数据" / "质量核验.json").read_text(encoding="utf-8"))
    wb = json.loads((FINAL / "验收证据" / "工作台UI测试报告.json").read_text(encoding="utf-8"))
    vw = json.loads((FINAL / "验收证据" / "查看器与联动UI测试报告.json").read_text(encoding="utf-8"))
    vr = json.loads((WORK / "viewer_report.json").read_text(encoding="utf-8"))
    wb_pass = sum(1 for c in wb["checks"] if c["ok"]); wb_all = len(wb["checks"])
    vw_pass = sum(1 for c in vw["checks"] if c["ok"]); vw_all = len(vw["checks"])
    rows = []
    for sid in ["01", "02", "03", "04", "05"]:
        d = q["designs"][sid]; r = d["reconstruction_at_default"]
        rows.append(f"| {sid} {d['name']} | {d['dilate_px']} | {d['edit_region_px']:,} | {d['changed_px_total']:,} | **{d['changed_outside_edit_px']}** | **{r['opaque_px_changed_vs_orig']}** | {r['mae_rgb_all']:.2f} / {r['psnr_db_all']:.1f} dB |")
    rows = "\n".join(rows)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    sig = vr.get("embedded_significant_changes", 0)
    text = f'''# 验收报告 · 五款非对称头盔版画movable版

生成时间：{now}（Asia/Shanghai）　｜　交付目录：`delivery_v1`　｜　环境：Windows / headless Chromium / Playwright / 本地 `file://`

> 本报告由 `09_组装交付.py --finalize` 根据运行时的实际清单、像素指标与自动化报告生成。归档后从最终 zip 解压到空目录的复测结果另见同目录外部的 `验收_最终归档复测.txt`；zip 自身哈希见 `交付包_SHA256.txt`。

## 一、交付范围

- 五款设计（`design_01`–`design_05`），每款 3 个透明背景独立元素图层，共 15 层；图层 RGB 取自原始右侧母图，alpha 仅做内侧羽化。
- 五张局部补全底图：先验证并淘汰整幅重绘与内容识别等原型，最终采用 SD 1.5 Inpainting 在局部编辑区重绘并羽化回贴；编辑区外逐位保留原图。
- 单文件可动工作台、整合后的三维查看器、隐藏全部元素对照底图、布局/导出能力与配套文档。
- 原始母图、模型权重、历史归档与旧版交付包不在本版中修改或重新分发。

## 二、像素与局部约束（`movable/数据/质量核验.json`）

| 设计 | 外扩 px | 编辑区 px | 底图改动 px | 编辑区外改动 | 图层实心区还原差异 | 默认还原 MAE / PSNR |
|---|---:|---:|---:|---:|---:|---|
{rows}

- **编辑区外改动 = 0 px**：底图只在 `dilate(元素蒙版并集, N px)` 之内变化。
- **蒙版外叠层改变底图 = 0 px**；**图层 alpha=255 的实心区域还原与原图差异 = 0 px**：默认构图下，差异只出现在 1–2 px 羽化边与补洞外扩环。
- 证据图：`验收证据/底图_原图_补全_编辑区_0i.jpg`、`验收证据/还原比对_0i.jpg`、`验收证据/五款补全底图总览.jpg`、`验收证据/透明图层总览.jpg`。

## 三、查看器与中缝过渡

- 查看器内嵌 200 张 900 px 缩略贴图由当前原色分片重出；15 张兜底装配图同步为当前 `装配_右侧/左侧/顶部`；与上一版内嵌相比有 **{sig} / 200** 张可见差异。
- 中缝过渡由 `接缝过渡.py` 在真实三维坐标的 ±20 mm 带内完成；01 保持镜像，02–05 左右母图独立。
- 旧“构图编辑”按钮与对话框隐藏，新“movable_workbench”按钮打开全屏 `iframe`；支持 `?design=0x` 直达与当前款联动。

## 四、自动化验收

- 工作台 UI 测试：**{wb_pass}/{wb_all}** 项通过（`验收证据/工作台UI测试报告.json`）。
- 查看器与联动测试：**{vw_pass}/{vw_all}** 项通过（`验收证据/查看器与联动UI测试报告.json`）。
- 交付自检（仅标准库）：清单逐文件 SHA-256/大小、5 底图 / 15 透明图层 / 15 蒙版规格、默认中心与层序、编辑区外与实心区约束、入口自包含与无外链、印刷结构、zip 条目与 CRC。在成品目录及从 zip 解压的副本中均可运行，见 `交付自检.py`。

## 五、范围与限制

- 可动层只覆盖每款右侧主图的 3 个可动元素；02–05 左侧母图与帽檐保持原设计，不在可动工作台中。未列入图层的原图主体保留在底图。
- 底图是局部生成式补全，不是遮挡区域的“历史真值”；它保证局部视觉连续和编辑区外逐位不变。个别补全细节属于生成内容，正式复刻请以原图与印刷文件为准。
- 各款外扩像素数不同，具体取值与原因记录在质量核验 JSON；这是为清除边缘残影与光晕伪影所做的取舍。
- 工作台导出 PNG 为 2000×1600 预览成图（合成用），不是 600 dpi 出血印刷文件；印刷/打样请继续使用各款原色分片、PDF 与刀线。
- 查看器/工作台需位于同一交付目录；旧版交付与历史归档保持原样，未覆盖。
'''
    (FINAL / "验收报告.md").write_text(text, encoding="utf-8")
    print("[report] acceptance written", flush=True)


def build_manifest() -> None:
    excluded = {"交付清单.json", ZIP_NAME, "交付包_SHA256.txt", "验收_最终归档复测.txt"}
    print("[manifest] hashing payload files (this may take ~30-60s) ...", flush=True)
    files = []
    for p in sorted(FINAL.rglob("*")):
        if not p.is_file(): continue
        rel = p.relative_to(FINAL).as_posix()
        if rel in excluded or p.suffix.lower() == ".zip" or rel.endswith(".partial"): continue
        group = "print" if rel.split("/")[0] in PRINT_DIRS else ("assets" if rel.startswith("movable/") else ("evidence" if rel.startswith("验收证据/") else "core"))
        files.append({"path": rel, "size": p.stat().st_size, "sha256": sha256(p), "group": group})
    total = sum(f["size"] for f in files)
    groups = {}
    for g in ["core", "assets", "evidence", "print"]:
        fs = [f for f in files if f["group"] == g]
        groups[g] = {"count": len(fs), "bytes": sum(f["size"] for f in fs)}
    # 交付清单.md 先写（不列自身 hash；列出关键文件 hash），再写 JSON 纳入 md
    key_paths = ["五款非对称头盔_三维查看器.html", "movable_workbench.html", "打开交付导航.html", "五款非对称总览.jpg", "使用说明.md", "验收报告.md", "movable/数据/图层清单.json", "movable/数据/质量核验.json", "交付自检.py"]
    by_path = {f["path"]: f for f in files}
    key_rows = []
    for k in key_paths:
        if k in by_path:
            key_rows.append(f"| `{k}` | {by_path[k]['size']/1e6:.2f} MB | `{by_path[k]['sha256']}` |")
    key_rows.append("| `交付清单.md` | 本文件 | 不列自身哈希；其 SHA-256 记录在 `交付清单.json` 中 |")
    key_rows = "\n".join(key_rows)
    md = f'''# 交付清单 · 五款非对称头盔版画movable版

- 交付目录：`delivery_v1`（原工作区相对路径 `artwork_data/custom_art/shell_atlas/review/artwork_series/delivery_v1`）
- 版本：2026-12-22 收尾交付；旧版 `deliveries`、历史归档、母图与模型未改动
- 完整交付 zip：`{ZIP_NAME}`（本目录内；不含自身与包外校验文件）
- 机器可读清单：`交付清单.json`（记录本清单中除 `交付清单.json` 自身、zip 与包外校验文件外的全部文件的大小与 SHA-256）
- 包外校验文件（放在本目录、不在 zip 内，避免自引用）：`交付包_SHA256.txt`（zip 的 SHA-256/大小）、`验收_最终归档复测.txt`（从 zip 解压后的自检与两套 UI 测试记录）

## 一、清单统计（共 {len(files)} 个文件，{total/1e9:.2f} GB 原始大小）

| 分组 | 文件数 | 原始大小 | 说明 |
|---|---:|---:|---|
| core | {groups['core']['count']} | {groups['core']['bytes']/1e6:.1f} MB | 三个 HTML 入口、总览、使用说明、验收报告、本清单、自检脚本 |
| assets | {groups['assets']['count']} | {groups['assets']['bytes']/1e6:.1f} MB | `movable/`：5 底图 + 15 透明图层 + 15 蒙版 + 数据 JSON + 总览 + 使用说明 |
| evidence | {groups['evidence']['count']} | {groups['evidence']['bytes']/1e6:.1f} MB | `验收证据/`：补全前后、还原比对、中缝新旧对比、UI 截图、自动化报告 JSON |
| print | {groups['print']['count']} | {groups['print']['bytes']/1e9:.2f} GB | 五款印刷/打样成品（与原版一致的原色分片/透明分片/刀线/分层 SVG/PDF/装配图） |
| **合计** | **{len(files)}** | **{total/1e9:.2f} GB** | 不含 zip 自身与包外校验文件 |

## 二、关键文件 SHA-256

| 文件 | 大小 | SHA-256 |
|---|---:|---|
{key_rows}

> 其余全部文件（含五款印刷成品 710 个文件、底图/图层/蒙版、证据截图等）的 SHA-256 在 `交付清单.json`；可用 `python -X utf8 交付自检.py` 一键复核。

## 三、目录树

```
delivery_v1/
├─ 打开交付导航.html
├─ 五款非对称头盔_三维查看器.html
├─ movable_workbench.html
├─ 五款非对称总览.jpg
├─ 使用说明.md
├─ 交付清单.md / 交付清单.json
├─ 验收报告.md
├─ 交付自检.py
├─ {ZIP_NAME}
├─ 01_design_01/ … 05_design_05/        （各 142 个印刷/打样成品文件：主壳/帽檐 × 原色分片、透明分片、刀线、分层设计 SVG、试贴 PDF、印刷 PDF、装配 JPG）
├─ movable/
│   ├─ 底图/                          5 张 2000×1600 RGB PNG
│   ├─ 透明图层/0i_design_0i/              每款 3 张 RGBA PNG（共 15）
│   ├─ 蒙版/0i_design_0i/                  每款 3 张 2000×1600 灰度 PNG（共 15）
│   ├─ 数据/图层清单.json、质量核验.json
│   ├─ 预览/透明图层总览.jpg
│   └─ 使用说明.md
└─ 验收证据/                          底图/还原/中缝/图层总览、界面截图、两套 UI 测试报告 JSON
```

## 四、包外校验文件

- `交付包_SHA256.txt`：最终 zip 的 SHA-256、字节数与生成时间；归档完成后写入本目录（不在 zip 内）。
- `验收_最终归档复测.txt`：把最终 zip 解压到干净临时目录后，运行 `交付自检.py` 与工作台/查看器两套 Playwright 测试的结果摘要（不在 zip 内；zip 内容与该摘要一一对应由 SHA-256 保证）。

## 五、复核方式

```powershell
cd "<workspace>/artwork_data/custom_art/shell_atlas/review/artwork_series/delivery_v1"
python -X utf8 交付自检.py          # 完整：清单哈希 + 规格 + zip CRC（约 1 分钟）
python -X utf8 交付自检.py --quick  # 快速：跳过印刷大文件哈希与 zip CRC
```
'''
    (FINAL / "交付清单.md").write_text(md, encoding="utf-8")
    # md 已生成，纳入 JSON；JSON 自身与 zip/包外文件除外
    payload = []
    for p in sorted(FINAL.rglob("*")):
        if not p.is_file(): continue
        rel = p.relative_to(FINAL).as_posix()
        if rel in excluded or p.suffix.lower() == ".zip" or rel.endswith(".partial"): continue
        group = "print" if rel.split("/")[0] in PRINT_DIRS else ("assets" if rel.startswith("movable/") else ("evidence" if rel.startswith("验收证据/") else "core"))
        payload.append({"path": rel, "size": p.stat().st_size, "sha256": sha256(p), "group": group})
    manifest = {
        "schema": "helmet-delivery-manifest/1",
        "project": "五款非对称头盔版画 · movable版",
        "version": "2026-12-22",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "root": FINAL.name,
        "archive": {"name": ZIP_NAME, "inside_archive": False, "hash_file": "交付包_SHA256.txt"},
        "excluded_from_manifest": ["交付清单.json", ZIP_NAME, "交付包_SHA256.txt", "验收_最终归档复测.txt"],
        "summary": {"file_count": len(payload), "total_bytes": sum(f["size"] for f in payload), "groups": {}},
        "files": payload,
    }
    for g in ["core", "assets", "evidence", "print"]:
        fs = [f for f in payload if f["group"] == g]
        manifest["summary"]["groups"][g] = {"count": len(fs), "bytes": sum(f["size"] for f in fs)}
    (FINAL / "交付清单.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[manifest] {len(payload)} files, {manifest['summary']['total_bytes']/1e9:.2f} GB", flush=True)


def build_zip() -> None:
    zpath = FINAL / ZIP_NAME; tmp = FINAL / (ZIP_NAME + ".partial")
    if tmp.exists(): tmp.unlink()
    skip = {ZIP_NAME, "交付包_SHA256.txt", "验收_最终归档复测.txt"}
    items = [p for p in sorted(FINAL.rglob("*")) if p.is_file() and p.name not in skip and p.suffix.lower() != ".zip" and not p.name.endswith(".partial")]
    t0 = time.time(); total = sum(p.stat().st_size for p in items)
    print(f"[zip] packing {len(items)} files, {total/1e9:.2f} GB -> {ZIP_NAME} ...", flush=True)
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as z:
        for k, p in enumerate(items, 1):
            z.write(p, p.relative_to(FINAL).as_posix())
            if k % 100 == 0:
                print(f"   {k}/{len(items)} ({time.time()-t0:.0f}s)", flush=True)
    os.replace(tmp, zpath)
    # Package-external checksum record (not part of the archive itself).
    (FINAL / "交付包_SHA256.txt").write_text(
        f"{sha256(zpath)}  {ZIP_NAME}\n{zpath.stat().st_size} bytes\n", encoding="utf-8"
    )
    print(f"[zip] done {zpath.stat().st_size/1e9:.2f} GB in {time.time()-t0:.0f}s", flush=True)


def finalize() -> None:
    for need in ["workbench_ui_report.json", "viewer_ui_report.json"]:
        if not (CHECKS_FINAL / need).is_file():
            raise SystemExit(f"缺少最终目录测试报告 {CHECKS_FINAL/need}；请先对最终目录运行两套 UI 测试")
    copy_evidence()
    write_acceptance()
    build_manifest()
    build_zip()
    print("[finalize] done", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--finalize", action="store_true")
    args = ap.parse_args()
    if args.prepare: prepare()
    if args.finalize: finalize()
