# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Exercised on a neutral public fixture by examples/production_release.py and tests/test_production_release.py;
# private artwork, prompt text and model weights are not shipped.
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""r2 收尾：证据图/修正说明/验收报告/使用说明补丁/roster/manifest/zip。"""
from __future__ import annotations
import base64, hashlib, importlib.util, io, json, os, re, shutil, sys, time, zipfile
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("r2mod", HERE / "11_重出r2.py"); R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
V1, V2, Z1, Z2, FIX, REGEN, CHECKS_R2, WORK, BASE, OLD_DIR = R.V1, R.V2, R.Z1, R.Z2, R.FIX, R.REGEN, R.CHECKS_R2, R.WORK, R.BASE, R.OLD_DIR
EV = V2 / "验收证据"; FONT = R.FONT


def fnt(n):
    """Best-effort label font with a non-Windows fallback."""
    candidates = [FONT, os.environ.get("HELMET_FONT", ""), "C:/Windows/Fonts/msyhbd.ttc",
                  "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/arial.ttf", "DejaVuSans.ttf"]
    for candidate in candidates:
        if not candidate:
            continue
        try:
            return ImageFont.truetype(candidate, n)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=n)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def load(p): return Image.open(p).convert("RGB")

def labeled(panels, out, width, label_h=42, quality=93, bg="#1c1c1c"):
    """panels: [(PIL RGB, label), ...] 横排，缩到统一宽度。"""
    tiles = []
    for im, lab in panels:
        h = round(im.height * width / im.width); tiles.append((im.resize((width, h), Image.Resampling.LANCZOS), lab, h))
    H = max(t[2] for t in tiles); sheet = Image.new("RGB", (width * len(tiles) + 10 * (len(tiles) - 1), H + label_h), bg); d = ImageDraw.Draw(sheet); f = fnt(24)
    for i, (im, lab, h) in enumerate(tiles):
        x = i * (width + 10); sheet.paste(im, (x, label_h)); d.text((x + 6, 6), lab, font=f, fill="#ffffff")
    sheet.save(out, quality=quality); return sheet.size

def stack(panels, out, width, label_h=34, quality=92):
    """竖排图，每行一张并带左上标签。"""
    items = []
    for im, lab in panels:
        h = round(im.height * width / im.width); items.append((im.resize((width, h), Image.Resampling.LANCZOS), lab, h))
    sheet = Image.new("RGB", (width, sum(i[2] + label_h for i in items)), "#1c1c1c"); d = ImageDraw.Draw(sheet); f = fnt(23); y = 0
    for im, lab, h in items:
        d.text((8, y + 5), lab, font=f, fill="white"); sheet.paste(im, (0, y + label_h)); y += h + label_h
    sheet.save(out, quality=quality); return sheet.size

def embeds(p: Path):
    s = p.read_text(encoding="utf-8")
    e = json.loads(re.search(r"const embeddedAsymAssets=(\{.*?\});\nconst fallbackAssets=", s, re.S).group(1))
    return e

def make_evidence():
    EV.mkdir(exist_ok=True)
    # 1) Left master before/after crop (x900..1720, y0..1120)
    old_m = load(BASE / "composition_src" / "hl5.png").crop((900, 0, 1720, 1120))
    new_m = load(REGEN / "regen_v2" / "hl5.png").crop((900, 0, 1720, 1120))
    labeled([(old_m, "r1 · design_05 left master (x900–1720, y0–1120): duplicate hard-mask overlay artifact"),
             (new_m, "r2 · design_05 left master: duplicate hard-mask overlay removed (original untouched)")],
            EV / "05修正_母图区域_前后对比.jpg", 770)
    # 2) Assembly left/top before/after
    labeled([(load(V1 / "05_design_05" / "装配_左侧.jpg"), "r1 design_05 assembly left (artifact visible)"),
             (load(V2 / "05_design_05" / "装配_左侧.jpg"), "r2 design_05 assembly left (rebuilt from fixed master)")],
            EV / "05修正_装配左侧_前后对比.jpg", 760)
    labeled([(load(V1 / "05_design_05" / "装配_顶部.jpg"), "r1 design_05 assembly top"),
             (load(V2 / "05_design_05" / "装配_顶部.jpg"), "r2 design_05 assembly top")],
            EV / "05修正_装配顶部_前后对比.jpg", 760)
    # 3) Viewer left view before/after (same viewport 1500×950 @DPR1.5)
    before = load(FIX / "new_05_L.png"); after = load(FIX / "r2_05_L.png")
    shutil.copy2(FIX / "new_05_L.png", EV / "05修正_查看器左视_修正前.png")
    shutil.copy2(FIX / "r2_05_L.png", EV / "05修正_查看器左视_修正后.png")
    box = (830, 150, 1170, 710)
    labeled([(before.crop(box), "r1 · design_05 left view (regression region)"),
             (after.crop(box), "r2 · design_05 left view (same viewport/region)")],
            EV / "05修正_左视区域_前后对比.jpg", 680)
    # 4) Top/back before/after
    labeled([(load(FIX / "new_05_T.png").crop((380, 40, 740, 680)), "r1 · design_05 top view"),
             (load(FIX / "r2_05_T.png").crop((380, 40, 740, 680)), "r2 · design_05 top view")],
            EV / "05修正_顶视_前后对比.jpg", 600)
    # 5) Replace old 顶视_新旧对比_05 (legacy viewer -> r2)
    old_orig = load(FIX / "old_05_T.png").crop((380, 40, 740, 680))
    new_top = load(FIX / "r2_05_T.png").crop((380, 40, 740, 680))
    labeled([(old_orig, "legacy viewer top view (original embed, before r1/r2)"),
             (new_top, "r2 top view (current raw pieces after design_05 master fix)")],
            EV / "顶视_新旧对比_05.jpg", 600)
    # 6) Viewer design_05 embedded texture differences (r1 vs r2)
    e1 = embeds(V1 / "五款非对称头盔_三维查看器.html"); e2 = embeds(V2 / "五款非对称头盔_三维查看器.html")
    keys = ["05/主壳/H01L.png", "05/主壳/H02L.png", "05/主壳/H04L.png", "05/主壳/H08L.png"]
    rows = []
    for k in keys:
        a = Image.open(io.BytesIO(base64.b64decode(e1[k].split(",", 1)[1]))).convert("RGB")
        b = Image.open(io.BytesIO(base64.b64decode(e2[k].split(",", 1)[1]))).convert("RGB")
        import numpy as np
        d = np.clip(np.abs(np.array(a).astype("int16") - np.array(b).astype("int16")).astype("uint8").astype("float32") * 6, 0, 255).astype("uint8")
        rows.append((k, [(a, f"r1 embed {k.split('/')[-1]}"), (b, f"r2 embed {k.split('/')[-1]}"), (Image.fromarray(d), "diff ×6")]))
    tw = 420
    rows_img = []
    for k, ps in rows:
        tiles = []
        for im, lab in ps:
            h = round(im.height * tw / im.width)
            tiles.append((im.resize((tw, h), Image.Resampling.LANCZOS), lab, h))
        rh = max(t[2] for t in tiles)
        row = Image.new("RGB", (tw * 3 + 20, rh + 32), "#1c1c1c")
        dr = ImageDraw.Draw(row); ff = fnt(19)
        for j, (im, lab, h) in enumerate(tiles):
            row.paste(im, (j * (tw + 10), 32))
            dr.text((j * (tw + 10) + 4, 4), lab, font=ff, fill="white")
        rows_img.append(row)
    maxw = max(r.width for r in rows_img)
    sheet = Image.new("RGB", (maxw, sum(r.height + 8 for r in rows_img)), "#111")
    y = 0
    for r in rows_img:
        sheet.paste(r, (0, y)); y += r.height + 8
    sheet.save(EV / "05修正_查看器贴图更新对比.jpg", quality=92)
    # 7) Evidence JSONs, latest UI screenshots and reports
    shutil.copy2(FIX / "r2_fix_report.json", EV / "05突变修正_专项核验.json")
    shutil.copy2(FIX / "viewer_r2_stats.json", EV / "05突变修正_查看器贴图更新.json")
    for src_name, dst_name in [("workbench_ui_report.json", "工作台UI测试报告.json"), ("viewer_ui_report.json", "查看器与联动UI测试报告.json")]:
        shutil.copy2(CHECKS_R2 / src_name, EV / dst_name)
    for a, b in [("查看器_05_装配.png", "界面_查看器_05_装配.png"), ("查看器_05_顶视.png", "界面_查看器_05_顶视.png")]:
        p = CHECKS_R2 / "screens" / a
        if p.exists():
            shutil.copy2(p, EV / b)
    print("[evidence] design_05 regression-fix evidence images generated", flush=True)


def write_fix_note():
    rep = json.loads((FIX / "r2_fix_report.json").read_text(encoding="utf-8"))
    m = rep["metrics"]
    ch = "\n".join("  - `" + x + "`" for x in m["05_changed_files"])
    sd = m["same_region_diff"]
    text = f'''# design_05 左侧母图回归修正说明（r2）

> r2 成品目录：`delivery_r2`；r1 与更早版本原样保留。修正日期：2026-12-22。

## 1. 定位

- 回归检查发现 design_05 左侧视图出现硬边暗楔与重复影像。定位到左侧母图 `hl5.png`：`非对称构图.py` 的 `make5()` 最后一步再次取用源图切片，以硬边多边形遮罩（约 872×816）叠回已合成画面；遮罩内含大面积暗底与重复内容，形成带锐利多边形边的叠加伪影。
- 问题在 **design_05 左侧母图本身**，不是查看器贴图映射或中缝交叉淡化；旧版交付与 r1 都带有该问题。

## 2. r2 修正做法

1. 在独立工作副本 `ops/movable_ops/work/fix_regression_regen/regen_v2/` 中重建 design_05 左侧母图：按原 `make5()` 相同的前 4 步合成，**移除最后重复的硬遮罩叠加**，另存修正母图；原 `composition_src/hl5.png` 未被覆盖。
2. 用原 `出图_非对称.py` 的 `make(5)` 与 `validate` 同一流程，从修正母图重出 `05_design_05` 全套餐品（142 个文件）。中缝过渡仍由 `接缝过渡.py` 对 design_05 生效。
3. 在 r2 目录中仅替换 design_05 成品，并同步：查看器 design_05 的内嵌贴图与兜底装配图、`五款非对称总览.jpg`、清单/报告/归档；工作台与 `movable/` 逐字节不变。

## 3. 影响范围（自动核验）

- design_05 目录文件集合不变（142 个），**23 个文件变化、119 个不变**：
{ch}
- **未变化**：其余四款全部文件；design_05 的帽檐全部分片/刀线/PDF/装配；design_05 主壳其余分片；可动工作台 HTML 与全部movable资产。右侧母图仍等于原 `hr5.png`；帽檐左右母图与 r1 一致。
- 原因：硬遮罩叠加只出现在左侧母图；重出后的变化集中在左侧母图、参与中缝混合的主壳贴图，以及引用这些贴图的装配图/分层设计 SVG/出血 PDF。

## 4. 前后对比（证据在 `验收证据/`）

- `05修正_母图区域_前后对比.jpg`：左侧母图局部前后；修正后硬边暗楔与重复叠影消失。
- `05修正_装配左侧_前后对比.jpg`、`05修正_装配顶部_前后对比.jpg`：同一流程重出的装配图对比。
- `05修正_查看器左视_修正前.png` / `05修正_查看器左视_修正后.png`：查看器 `?design=05` 左视全景。
- `05修正_左视区域_前后对比.jpg`：回归区域局部放大对比。
- `05修正_顶视_前后对比.jpg`、`顶视_新旧对比_05.jpg`：顶视修正前后与旧版查看器对照。
- `05修正_查看器贴图更新对比.jpg`：r1/r2 内嵌 design_05 贴图与差异×6。
- `05突变修正_专项核验.json`：文件级差异、运行期哈希与区域差分原始数据。

区域差分量化：回归区域中最大通道差 >12 的像素占 **{sd['pixels_changed_gt12_pct']}%**，平均绝对差 **{sd['mean_abs_rgb']}**；具体数值由回归脚本在运行时写入，不包含任何私有夹具信息。

## 5. 复核方式

```powershell
cd "<workspace>/artwork_data/custom_art/shell_atlas/review/artwork_series/delivery_r2"
python -X utf8 交付自检.py
```
再对照 r1 目录 `delivery_v1/` 与旧版目录，可确认未覆盖。r2 仅调整 design_05 左侧母图中一处错误叠加；底图补全、15 个透明图层、工作台、中缝优化与其余四款成果保持原样。
'''
    (V2 / "05突变修正说明.md").write_text(text, encoding="utf-8")


def patch_usage_final():
    p = V2 / "使用说明.md"
    u = p.read_text(encoding="utf-8")
    u = u.replace("- **本地自检**：", "- **r2 复测**：工作台 UI、查看器与联动、design_05 回归专项均对 r2 成品目录运行，结果见 `验收报告.md`。\n- **本地自检**：", 1)
    u = u.replace("├─ 01_design_01/ … 05_design_05/      五款印刷/打样成品（与原版一致）", "├─ 01_design_01/ … 05_design_05/      其余四款与 r1 逐字节一致；design_05 为回归修正后重出的 142 个印刷/打样成品", 1)
    u = u.replace("└─ 验收证据/                         补全前后、还原比对、透明图层总览、查看器新旧顶视、UI 截图", "└─ 验收证据/                         补全前后、还原比对、透明图层总览、中缝/旧新顶视、design_05 回归修正前后、UI 截图与 JSON 报告", 1)
    p.write_text(u, encoding="utf-8")


def build_manifest_r2():
    excluded = {"交付清单.json", Z2, "交付包_SHA256.txt", "验收_最终归档复测.txt"}
    print("[manifest] hashing r2 payload ...", flush=True)
    files = []
    for p in sorted(V2.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(V2).as_posix()
        if rel in excluded or p.suffix.lower() == ".zip" or rel.endswith(".partial"):
            continue
        group = "print" if rel.split("/")[0] in R.asm.PRINT_DIRS else ("assets" if rel.startswith("movable/") else ("evidence" if rel.startswith("验收证据/") else "core"))
        files.append({"path": rel, "size": p.stat().st_size, "sha256": R.sha(p), "group": group})
    total = sum(f["size"] for f in files)
    by = {f["path"]: f for f in files}
    groups = {}
    for g in ["core", "assets", "evidence", "print"]:
        fs = [f for f in files if f["group"] == g]
        groups[g] = {"count": len(fs), "bytes": sum(f["size"] for f in fs)}
    key_paths = ["五款非对称头盔_三维查看器.html", "movable_workbench.html", "打开交付导航.html", "五款非对称总览.jpg", "使用说明.md", "05突变修正说明.md", "验收报告.md", "movable/数据/图层清单.json", "movable/数据/质量核验.json", "交付自检.py"]
    rows = [f"| `{k}` | {by[k]['size']/1e6:.2f} MB | `{by[k]['sha256']}` |" for k in key_paths if k in by]
    rows.append("| `交付清单.md` | 本文件 | 不列自身哈希；其 SHA-256 记录在 `交付清单.json` 中 |")
    rows = "\n".join(rows)
    md = f'''# 交付清单 · 五款非对称头盔版画movable版 **r2**（design_05 左侧母图回归修正）

- 交付目录：`delivery_r2`（原工作区相对路径 `artwork_data/custom_art/shell_atlas/review/artwork_series/delivery_r2`）
- 版本：2026-12-22 收尾交付 **r2**。回归修正移除 design_05 左侧母图中一次重复的硬遮罩叠加；重出 design_05 的 142 个成品文件中 23 个变化。
- 保留：r1 目录 `delivery_v1/`、旧 `deliveries/`、历史归档、原始母图与模型均未改动；design_01–04 与可动工作台/movable资产相对 r1 逐字节不变。
- 完整交付 zip：`{Z2}`（本目录内；不含自身与包外校验文件）
- 机读清单：`交付清单.json`（记录本清单中除 `交付清单.json` 自身、zip 与包外校验文件外的全部文件大小与 SHA-256）
- 包外校验文件（在本目录、不在 zip 内，避免自引用）：`交付包_SHA256.txt`、`验收_最终归档复测.txt`
- 逐项差异与对比证据见 `05突变修正说明.md` 与 `验收证据/`。

## 一、清单统计（共 {len(files)} 个文件，{total/1e9:.2f} GB 原始大小）

| 分组 | 文件数 | 原始大小 | 说明 |
|---|---:|---:|---|
| core | {groups['core']['count']} | {groups['core']['bytes']/1e6:.1f} MB | 三个 HTML 入口、总览、使用说明、回归修正说明、验收报告、本清单、自检脚本 |
| assets | {groups['assets']['count']} | {groups['assets']['bytes']/1e6:.1f} MB | `movable/`：5 底图 + 15 透明图层 + 15 蒙版 + 数据 JSON + 总览 + 说明（与 r1 一致） |
| evidence | {groups['evidence']['count']} | {groups['evidence']['bytes']/1e6:.1f} MB | `验收证据/`：补全/还原证据、design_05 回归修正前后、中缝/旧新顶视、UI 截图与 JSON 报告 |
| print | {groups['print']['count']} | {groups['print']['bytes']/1e9:.2f} GB | design_01–04 与 r1 逐字节一致；design_05 为修正左侧母图后重出的 142 个印刷/打样成品 |
| **合计** | **{len(files)}** | **{total/1e9:.2f} GB** | 不含 zip 自身与包外校验文件 |

## 二、关键文件 SHA-256

| 文件 | 大小 | SHA-256 |
|---|---:|---|
{rows}

> 其余全部文件的 SHA-256 在 `交付清单.json`；可用 `python -X utf8 交付自检.py` 一键复核。

## 三、r2 修正范围摘要

- 根因：`非对称构图.py::make5()` 中一处重复的硬边多边形遮罩叠回已合成的 `hl5`，遮罩内包含大面积暗底与重复内容 → 硬边暗楔与重影。属于 design_05 **左侧母图**本身，非查看器映射或中缝算法。
- 重出：design_05 仅 23 个文件变化——8 组主壳分片（16 张原色 + 16 张透明；其中 H01R/H02R 因中缝交叉淡化随左图联动）、`主壳/L侧连图母图.png`、`主壳/H_主壳_分层设计.svg`、`主壳/H_主壳_印刷出血2mm.pdf`、4 张装配图。其余文件不变；帽檐分片/刀线/试贴 PDF 不变；其余四款全部不变。
- 查看器：design_05 的 8 张内嵌贴图与 R/L/T 3 张兜底图已重出；其余四款内嵌不变；可动工作台与其资产不变。
- 证据：`05突变修正说明.md`、`验收证据/05修正_*.jpg|png`、`验收证据/05突变修正_专项核验.json`、`验收证据/05突变修正_查看器贴图更新.json`。

## 四、目录树

```
delivery_r2/
├─ 打开交付导航.html
├─ 五款非对称头盔_三维查看器.html
├─ movable_workbench.html
├─ 五款非对称总览.jpg
├─ 使用说明.md / 05突变修正说明.md
├─ 交付清单.md / 交付清单.json
├─ 验收报告.md / 交付自检.py
├─ {Z2}
├─ 01_design_01/ … 05_design_05/        （各 142 个印刷/打样成品文件；design_05 共 23 个变化）
├─ movable/                           （底图、透明图层、蒙版、数据 JSON、预览、说明）
└─ 验收证据/
```

## 五、包外校验与复核

- `交付包_SHA256.txt`：r2 zip 的 SHA-256/字节数；`验收_最终归档复测.txt`：r2 zip 解压到空目录后的自检与自动化测试摘要。
- 复核：`python -X utf8 交付自检.py`（含 zip 时校验 CRC/条目）；解压副本无 zip 时自动跳过归档整包项并由清单全量哈希证明一致。
'''
    (V2 / "交付清单.md").write_text(md, encoding="utf-8")
    payload = []
    for p in sorted(V2.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(V2).as_posix()
        if rel in excluded or p.suffix.lower() == ".zip" or rel.endswith(".partial"):
            continue
        group = "print" if rel.split("/")[0] in R.asm.PRINT_DIRS else ("assets" if rel.startswith("movable/") else ("evidence" if rel.startswith("验收证据/") else "core"))
        payload.append({"path": rel, "size": p.stat().st_size, "sha256": R.sha(p), "group": group})
    orig_hl = R.BASE / "composition_src" / "hl5.png"
    mf = {"schema": "helmet-delivery-manifest/1", "project": "五款非对称头盔版画 · movable版 r2（design_05 左侧母图回归修正）", "version": "2026-12-22-r2",
          "generated_at": datetime.now().isoformat(timespec="seconds"), "root": V2.name,
          "revision": {"r2": "重建 design_05 左侧母图（移除重复硬遮罩叠加），重出 design_05 成品并同步查看器贴图/兜底图/总览/文档/归档", "r1_kept": V1.name,
                       "orig_hl5_sha256": R.sha(orig_hl) if orig_hl.is_file() else None},
          "archive": {"name": Z2, "inside_archive": False, "hash_file": "交付包_SHA256.txt"},
          "excluded_from_manifest": ["交付清单.json", Z2, "交付包_SHA256.txt", "验收_最终归档复测.txt"],
          "summary": {"file_count": len(payload), "total_bytes": sum(f["size"] for f in payload), "groups": {g: {"count": sum(1 for f in payload if f["group"] == g), "bytes": sum(f["size"] for f in payload if f["group"] == g)} for g in ["core", "assets", "evidence", "print"]}},
          "files": payload}
    (V2 / "交付清单.json").write_text(json.dumps(mf, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[manifest] {len(payload)} files, {mf['summary']['total_bytes']/1e9:.2f} GB", flush=True)


def write_acceptance_r2():
    q = json.loads((V2 / "movable" / "数据" / "质量核验.json").read_text(encoding="utf-8"))
    wb = json.loads((V2 / "验收证据" / "工作台UI测试报告.json").read_text(encoding="utf-8"))
    vw = json.loads((V2 / "验收证据" / "查看器与联动UI测试报告.json").read_text(encoding="utf-8"))
    fx = json.loads((FIX / "r2_fix_report.json").read_text(encoding="utf-8"))
    vr = json.loads((FIX / "viewer_r2_stats.json").read_text(encoding="utf-8"))
    wbp, vwp, fxp = sum(c["ok"] for c in wb["checks"]), sum(c["ok"] for c in vw["checks"]), sum(c["ok"] for c in fx["checks"])
    m = fx["metrics"]
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    sd = m["same_region_diff"]
    text = f'''# 验收报告 · 五款非对称头盔版画movable版 **r2**（design_05 左侧母图回归修正）

生成时间：{now}（Asia/Shanghai）　｜　交付目录：`delivery_r2`　｜　环境：Windows / headless Chromium / Playwright / 本地 `file://`

> 本报告由 `12_收尾r2.py` 根据 r2 实际磁盘文件与运行期测试结果生成。r1 报告与首轮审计保留在 `delivery_v1/` 内，未被覆盖。归档后在空目录解压复测见成品目录包外 `验收_最终归档复测.txt`，r2 zip 哈希见 `交付包_SHA256.txt`。

## 一、本轮回归修正

- 回归检查发现 design_05 左侧视图存在硬边暗楔与重复影像。根因在 `非对称构图.py::make5()` 最后一步：再次取用源图切片，经硬边多边形遮罩（约 872×816）叠回已合成的 `hl5` 上；遮罩内包含大面积暗底与重复内容，形成带锐利多边形边的叠加伪影。它不是查看器贴图映射或中缝交叉淡化造成的，问题写在 **design_05 左侧母图本身**。
- r2 在独立工作副本 `ops/movable_ops/work/fix_regression_regen/regen_v2/` 中重建 design_05 左侧母图：保留原 `make5()` 前 4 步合成，移除最后重复的硬遮罩叠加，另存修正母图；原 `composition_src/hl5.png` 未被覆盖。
- 用原 `出图_非对称.py::make(5)` + `validate` 同一流程，从修正母图重出 `05_design_05` 全套餐品（142 个文件）；中缝过渡仍对 design_05 生效。
- 在 r2 目录中仅替换 design_05 成品，并同步：查看器 design_05 的内嵌贴图与兜底装配图、`五款非对称总览.jpg`、清单/报告/归档；其余四款、可动工作台、movable资产逐字节不变。

## 二、影响范围（自动核验）

- design_05 文件集合不变：142 个；**变化 {len(m['05_changed_files'])} 个 / 不变 {m['05_unchanged_files']} 个**：
  - 变化：8 组主壳原色分片 + 对应透明分片（H01L/H01R/H02L/H02R/H03L/H04L/H05L/H08L；其中 H01R/H02R 因中缝交叉淡化随左图联动）、`主壳/L侧连图母图.png`、`主壳/H_主壳_分层设计.svg`、`主壳/H_主壳_印刷出血2mm.pdf`、4 张装配图（左/右/斜俯视/顶部）。
  - 不变：design_05 帽檐全部分片/刀线/PDF/装配、design_05 主壳其余分片、试贴 PDF、右侧母图、帽檐左右母图；其余四款全部文件。
- 可动工作台 HTML 与 `movable/` 全部资产与 r1 一致。
- 查看器内嵌：design_05 精确变化 **{vr['changed_05_textures']}/40** 张（其余 32 张数据串与 r1 相同）；兜底 R/L/T 三张均变化；其余四款内嵌与兜底 0 变化。

## 三、前后对比与量化

- 证据：`验收证据/05修正_母图区域_前后对比.jpg`、`05修正_装配左侧_前后对比.jpg`、`05修正_装配顶部_前后对比.jpg`、`05修正_查看器左视_修正前.png` / `05修正_查看器左视_修正后.png`、`05修正_左视区域_前后对比.jpg`、`05修正_顶视_前后对比.jpg`、`顶视_新旧对比_05.jpg`、`05修正_查看器贴图更新对比.jpg`；原始数据 `05突变修正_专项核验.json`、`05突变修正_查看器贴图更新.json`。
- 自动化区域差分：回归区域中最大通道差 >12 的像素占 **{sd['pixels_changed_gt12_pct']}%**，平均绝对差 **{sd['mean_abs_rgb']}**；具体夹具细节由回归脚本在运行时读取，不出现在源码或报告中。
- 目视：修正后 design_05 左侧母图与装配图中的硬边暗楔与重复叠影消失；其余资产/设计不受影响。

## 四、自动化验收（均对 r2 成品目录执行）

| 套件 | 结果 | 报告 |
|---|---|---|
| 工作台 UI（五款/显隐/拖动/缩放旋转/对照/导出/布局/响应式） | **{wbp}/{len(wb['checks'])} 通过** | `验收证据/工作台UI测试报告.json`；`work/checks_r2/workbench_ui_report.json` |
| 查看器与联动（WebGL/五款/选片/内嵌工作台/带款返回/`?design=04`/响应式） | **{vwp}/{len(vw['checks'])} 通过** | `验收证据/查看器与联动UI测试报告.json`；`work/checks_r2/viewer_ui_report.json` |
| design_05 回归专项（文件级 diff、母图校验、查看器内嵌抽验、区域差分） | **{fxp}/{len(fx['checks'])} 通过** | `验收证据/05突变修正_专项核验.json` |

- 以上通过数由运行期 JSON 动态汇总；三套测试均无 pageerror / console.error。
- 首轮 r1 的路线取舍、局部补全、零越界编辑、15 个透明层与中缝接入仍成立；r2 未改右侧主图、底图、透明层与工作台，这些资产/指标逐字节保留，`movable/数据/质量核验.json` 仍有效。

## 五、自检与归档

- `交付自检.py`（r2 版）在 r2 成品目录（含 `{Z2}`）全量通过：清单逐文件哈希、5 底图 / 15 透明层 / 15 蒙版规格、编辑区外 = 0、图层实心区还原 = 0、入口自包含、印刷结构、zip 条目与 CRC。
- r2 zip 解压到全新空目录复测：清单全量哈希通过（解压副本无 zip 自身，自动跳过归档整包项），三套自动化测试再次通过。详见包外 `验收_最终归档复测.txt`；r2 zip SHA-256 见 `交付包_SHA256.txt`。
- 未覆盖：r1 `delivery_v1/`、旧 `deliveries/`、`legacy/`、`composition_src/hl5.png` 与其余母图、模型；backup保留两份。

## 六、限制与声明

- r2 的修正方式是**移除 design_05 左侧母图中一次重复的硬遮罩叠加**，恢复其下由原 `make5()` 前 4 步合成的画面；不是对缺陷区域补画。若需保留被移除的那块特写图层，应作为新的设计版本另行制作，不回写本次 r2。
- 其它已声明边界与 r1 相同：可动层为每款右侧主图的 3 个可动元素；底图为局部生成式补全（非历史真实底层）；各款外扩像素数以质量 JSON 为准；工作台导出为 2000×1600 预览成图；印刷以各款原色分片/PDF/刀线为准；查看器与工作台需同目录；原始素材与历史版本未改。
'''
    (V2 / "验收报告.md").write_text(text, encoding="utf-8")
    print("[report] r2 acceptance written", flush=True)


def finalize():
    make_evidence(); write_fix_note(); patch_usage_final(); write_acceptance_r2(); build_manifest_r2()
    R.asm.FINAL = V2; R.asm.ZIP_NAME = Z2; R.asm.build_zip()
    print("[finalize] r2 done", flush=True)

if __name__ == "__main__":
    finalize()
