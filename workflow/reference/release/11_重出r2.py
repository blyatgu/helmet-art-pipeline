# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Exercised on a neutral public fixture by examples/production_release.py and tests/test_production_release.py;
# private artwork, prompt text and model weights are not shipped.
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""r2：修正 design_05 左侧母图叠加伪影，重出该款成品并组装 r2 交付版（保留 r1 与旧版不动）。

用法：
  python -X utf8 11_重出r2.py --prepare     # 从 r1 复制出 r2、替换 05、重嵌查看器 05 贴图/总览/文档/入口
  （然后对 r2 目录运行两套 UI 测试与 test_issue05_fix.py，输出到 work/checks_r2 与 work/fix_regression）
  python -X utf8 11_重出r2.py --finalize    # 收证据、写 r2 报告/清单/说明、构建 r2 zip
"""
from __future__ import annotations
import argparse, base64, hashlib, io, json, os, re, shutil, sys, time
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent; ROOT = Path(os.environ.get("HELMET_WORKSPACE", Path(__file__).resolve().parents[3]))
WORK = Path(os.environ.get("HELMET_RELEASE_WORK") or (HERE / "work")).resolve(); STAGE = WORK / "staging"
BASE = ROOT / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series"
V1 = BASE / "delivery_v1"
V2 = BASE / "delivery_r2"
Z1 = "artwork_series_delivery_v1.zip"
Z2 = "artwork_series_delivery_r2.zip"
PREFIX2 = "artwork_data/custom_art/shell_atlas/review/artwork_series/delivery_r2/"
OLD_DIR = BASE / "deliveries"
FIX = WORK / "fix_regression"; REGEN = WORK / "fix_regression_regen"; CHECKS_R2 = WORK / "checks_r2"
BACKUP_R1 = ROOT / "ops" / "backup_r1"
FONT = os.environ.get("HELMET_FONT") or "C:/Windows/Fonts/msyhbd.ttc"
NAMES = [f"design_{i:02d}" for i in range(1, 6)]
import importlib.util
spec = importlib.util.spec_from_file_location("asm9", HERE / "09_组装交付.py"); asm = importlib.util.module_from_spec(spec); spec.loader.exec_module(asm)


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def tree_hashes(d: Path):
    return {p.relative_to(d).as_posix(): sha(p) for p in sorted(d.rglob("*")) if p.is_file()}


def jpeg_b64(im: Image.Image, quality=90) -> str:
    buf = io.BytesIO(); im.convert("RGB").save(buf, "JPEG", quality=quality, optimize=True, subsampling=1)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def patch_viewer() -> dict:
    """在 r1 成品查看器内嵌数据上，只重出 05 款的 40 张贴图与 3 张兜底装配图；保留接入代码不动。"""
    s = (V1 / "五款非对称头盔_三维查看器.html").read_text(encoding="utf-8")
    m_emb = re.search(r"const embeddedAsymAssets=(\{.*?\});\nconst fallbackAssets=", s, re.S); old_emb = json.loads(m_emb.group(1))
    m_fb = re.search(r"const fallbackAssets=(\{.*?\});\nconst largeElements=", s, re.S); old_fb = json.loads(m_fb.group(1))
    new_emb = dict(old_emb); stats = []
    d05 = V2 / "05_design_05"; masters = REGEN / "regen_v2"
    keys05 = [k for k in old_emb if k.startswith("05/")]
    assert len(keys05) == 40, len(keys05)
    for key in keys05:
        _, kind, fname = key.split("/")
        src = d05 / kind / "原色分片" / fname
        im = Image.open(src).convert("RGB"); w = 900; h = max(1, round(im.height * w / im.width)); small = im.resize((w, h), Image.Resampling.LANCZOS)
        buf = io.BytesIO(); small.save(buf, "JPEG", quality=90, optimize=True, subsampling=1); uri = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        exact_changed = (uri != old_emb[key]); new_emb[key] = uri
        old_im = Image.open(io.BytesIO(base64.b64decode(old_emb[key].split(",", 1)[1]))).convert("RGB")
        # 旧内嵌 JPEG 解码 vs 新母图重采样：未变贴图也会有 JPEG 重编码误差(≈0.5–1)，仅用于幅度参考；是否改动以精确数据串为准。
        rec = {"key": key, "changed_exact": exact_changed}
        if old_im.size == small.size:
            rec["mae_vs_old_jpeg"] = round(float(np_abs(old_im, small).mean()), 3)
        stats.append(rec)
    new_fb = {k: dict(v) for k, v in old_fb.items()}; fb_stats = []
    for view, fname in [("R", "装配_右侧.jpg"), ("L", "装配_左侧.jpg"), ("T", "装配_顶部.jpg")]:
        im = Image.open(d05 / fname).convert("RGB").resize((900, 793), Image.Resampling.LANCZOS)
        buf = io.BytesIO(); im.save(buf, "JPEG", quality=88, optimize=True, subsampling=1); new_fb["05"][view] = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        old_im = Image.open(io.BytesIO(base64.b64decode(old_fb["05"][view].split(",", 1)[1]))).convert("RGB")
        d = np_abs(old_im, im); fb_stats.append({"view": view, "file": fname, "mae_vs_r1": round(float(d.mean()), 2), "pixels_gt20": int((d.max(2) > 20).sum())})
    emb_json = json.dumps(new_emb, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    fb_json = json.dumps(new_fb, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    # 从后往前替换
    s = s[:m_fb.start(1)] + fb_json + s[m_fb.end(1):]
    m_emb = re.search(r"const embeddedAsymAssets=(\{.*?\});\nconst fallbackAssets=", s, re.S)
    s = s[:m_emb.start(1)] + emb_json + s[m_emb.end(1):]
    old_h = "贴图已含中缝优化 · 可动工作台已接入 · 可离线使用</span>"
    assert s.count(old_h) == 1
    s = s.replace(old_h, "贴图已含中缝优化 · 可动工作台已接入 · r2 05母图修正 · 可离线使用</span>", 1)
    old_help = "成稿与印刷请使用交付包里的原色分片、PDF 与刀线。</p>"
    assert s.count(old_help) == 1
    s = s.replace(old_help, "r2：design_05 贴图与兜底装配图已按“design_05 左侧母图回归修正”重出，其余四款内嵌保持 r1 不变；成稿与印刷请使用交付包里的原色分片、PDF 与刀线。</p>", 1)
    (V2 / "五款非对称头盔_三维查看器.html").write_text(s, encoding="utf-8")
    changed = sum(1 for x in stats if x.get("changed_exact"))
    rep = {"changed_05_textures": changed, "total_05_textures": 40, "note": "changed_exact=内嵌数据串与 r1 不同；8 张对应 05 改动原色分片（H01L/H01R/H02L/H02R/H03L/H04L/H05L/H08L），其余 32 张逐字节相同。mae_vs_old_jpeg 含 JPEG 重编码基线误差。", "stats": stats, "fallback_05": fb_stats,
           "source": "v2 05_design_05/原色分片 + 装配_右侧/左侧/顶部.jpg"}
    (FIX / "viewer_r2_stats.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[viewer] 05 textures updated {changed}/40 exact; fallback mae {[(x['view'], x['mae_vs_r1']) for x in fb_stats]}", flush=True)
    return rep


def np_abs(a: Image.Image, b: Image.Image):
    import numpy as np
    return np.abs(np.array(a).astype("int16") - np.array(b).astype("int16")).astype("uint8")


def patch_usage():
    u = (V1 / "使用说明.md").read_text(encoding="utf-8")
    u = u.replace("delivery_v1", "delivery_r2")
    u = u.replace("artwork_series_delivery_v1.zip", "artwork_series_delivery_r2.zip")
    u = u.replace("> 版本：2026-12-22 收尾交付（`delivery_r2`）",
                  "> 版本：2026-12-22 收尾交付 **r2**（`delivery_r2`；r2 修正 design_05 左侧母图叠加伪影，r1 与旧版保留）")
    r2sec = """
---

## 0. r2 修订（2026-12-22 晚 · design_05 左侧母图回归修正）

回归检查在 design_05 左侧视图中发现一处硬边叠加伪影。定位确认问题不在三维查看器贴图映射，也不在中缝交叉淡化，而是 **design_05 左侧母图 `hl5.png` 的合成步骤**：`非对称构图.py` 的 `make5()` 最后一步把同一源图的一块区域用硬边多边形遮罩（`wm`）叠回已合成画面；遮罩内含大面积暗底与重复内容，导致锐利多边形暗楔和重影。

r2 的处理：

- 在独立工作副本中重建 design_05 左侧母图，移除该步重复硬遮罩叠加（保留其下连续的前序合成图层），另存为 `ops/movable_ops/work/fix_regression_regen/regen_v2/hl5.png`，**未覆盖** `composition_src/hl5.png`。
- 用修正母图经原 `出图_非对称.py` 的同一流程重出 `05_design_05` 全套餐品（142 个文件：主壳 24 片/帽檐 16 片的原色与透明分片、刀线、分层 SVG、试贴/印刷 PDF、装配图、左右母图）。
- 仅 23 个文件变化：design_05 的 8 组主壳分片（16 个原色+16 个透明，其中含中缝过渡联动）、`L侧连图母图.png`、`主壳/H_主壳_分层设计.svg`、`主壳/H_主壳_印刷出血2mm.pdf`、4 张装配图；刀线/矢量 PDF/帽檐分片/design_05 右侧母图与其余四款所有成品逐字节不变。
- 同步重出：查看器中 design_05 款的 40 张 900px 内嵌贴图与 R/L/T 3 张兜底装配图、`五款非对称总览.jpg`、r2 清单/报告/归档。可动工作台（基于 design_05 右侧主图）与 `movable/` 无需变化。
- 证据：`验收证据/05修正_母图区域_前后对比.jpg`、`05修正_装配左侧_前后对比.jpg`、`05修正_查看器左视_修正前.png` / `05修正_查看器左视_修正后.png`、`05修正_顶视_前后对比.jpg`、`验收报告.md`；r1 目录 `delivery_v1/` 原样保留。

仍适用的下文说明：文中未标 r2 的旧目录名，除历史对比语境外，均以本 r2 目录为准；根入口 `05–10` 已指向 r2。
"""
    u = u.replace("\n---\n\n## 1. 先做这一步", r2sec + "\n---\n\n## 1. 先做这一步", 1)
    u = u.replace("3D 顶视截图与更新对比图见 `验收证据/`。",
                  "3D 顶视截图与更新对比图见 `验收证据/`。**r2**：design_05 的 40 张贴图与 3 张兜底图已按修正后的 design_05 成品重出；其余四款内嵌不变。", 1)
    u = u.replace("已备份到 `ops/backup_v1/` 后更新为指向本版。旧交付目录",
                  "先备份到 `ops/backup_r1/`，再由 r2 更新指向本版（更早的原始backup仍在 `backup_v1/`）。旧交付目录", 1)
    u = u.replace("验收报告.md / 交付自检.py", "05突变修正说明.md / 验收报告.md / 交付自检.py", 1)
    u = u.replace("- **本地自检**：", "- **r2 专项**：修正前后 05 左视/顶视/母图/装配对比、查看器 05 贴图差异与文件级 diff 见 `验收报告.md` 与 `05突变修正说明.md`；r2 归档解压后再跑自检与全部 UI 测试。\n- **本地自检**：", 1)
    (V2 / "使用说明.md").write_text(u, encoding="utf-8")


def r2_landing(prefix: str, root_mode: bool) -> str:
    globals_asm = asm; globals_asm.FINAL = V2; globals_asm.ZIP_NAME = Z2; globals_asm.PREFIX = PREFIX2
    html = globals_asm.landing_html(prefix, root_mode)
    # 标题与徽章
    html = html.replace("2026-12-22 收尾交付 · 右侧主图 3 个透明图层/款 · 局部补全 · 中缝优化 · 可离线",
                        "r2 · 2026-12-22 · design_05 左侧母图回归修正 · 右侧可动图层/局部补全/中缝优化 · 可离线")
    html = html.replace('<span class="hot">2026-12-22 movable版</span>', '<span class="hot">r2 · design_05 左侧母图回归修正</span><span>2026-12-22</span>', 1)
    old_hero = "五款版画各拆出 3 个透明背景独立图层，被遮挡处做了局部补全，02–05 中缝过渡已同步进三维查看器。所有内容可离线打开，原始母图与旧交付包未被覆盖。" if not root_mode else "本页指向本次新版本目录；旧版“deliveries”与历史归档原样保留，供回滚与查证。"
    new_hero = old_hero + " <b>r2 回归修正：</b>移除 design_05 左侧母图中一次重复的硬遮罩叠加，重出 design_05 的印刷分片、PDF、装配图、三维贴图与总览；其余四款与 design_05 右侧不变，r1 目录保留。"
    assert old_hero in html, "hero text not found"
    html = html.replace(old_hero, new_hero, 1)
    html = html.replace("本次收尾做了什么</h3>", "r2 修正了什么</h3>", 1)
    old_li = "<li>逐项复核并精修 15 个元素蒙版：轮廓、细部与边缘。</li>"
    assert old_li in html
    html = html.replace(old_li, "<li><b>r2：</b>重建 design_05 左侧母图，移除重复的硬遮罩叠加；用原流程重出 design_05 全部 142 个文件，仅 23 个文件变化，其余设计与 design_05 右侧不变。</li>" + old_li, 1)
    # 在说明/清单区加入回归修正说明链接
    anchor = f'<a href="{prefix}验收报告.md">验收报告'
    assert anchor in html
    html = html.replace(anchor, f'<a href="{prefix}05突变修正说明.md">05 回归修正说明 <small>根因 / 去叠加重建 / 影响文件 / 前后对比</small></a>\n    {anchor}', 1)
    if root_mode:
        old_a = '<a href="artwork_data/custom_art/shell_atlas/review/artwork_series/deliveries/">旧版交付目录'
        assert old_a in html
        html = html.replace(old_a, '<a href="' + PREFIX2.replace('_r2/', '/') + '">r1 上一版交付目录 <small>回归修正前的movable版（原样保留）</small></a>\n    ' + old_a, 1)
        old_rec = '<a href="ops/release_notes.md">本次收尾记录 <small>ops/release_notes.md</small></a>'
        assert old_rec in html
        html = html.replace(old_rec, '<a href="ops/regression_notes.md">r2 修正记录 <small>ops/regression_notes.md</small></a><a href="ops/release_notes.md">首次收尾记录 <small>ops/release_notes.md</small></a>', 1)
    return html


def prepare():
    if V2.exists(): shutil.rmtree(V2)
    t = time.time()
    shutil.copytree(V1, V2, ignore=shutil.ignore_patterns("*.zip", "交付包_SHA256.txt", "验收_最终归档复测.txt", "交付清单.json", "验收报告.md", "交付清单.md"))
    # 替换 05
    shutil.rmtree(V2 / "05_design_05"); shutil.copytree(REGEN / "交付" / "05_design_05", V2 / "05_design_05")
    print(f"[copy] r2 base copied from r1, 05 replaced ({time.time()-t:.1f}s)", flush=True)
    patch_viewer()
    # 总览
    spec_o = importlib.util.spec_from_file_location("ov", ROOT / "artwork_data" / "custom_art" / "shell_atlas" / "tools" / "生成_五款非对称总览.py")
    ov = importlib.util.module_from_spec(spec_o); spec_o.loader.exec_module(ov)
    ov.BASE = BASE; ov.DELIVERY = V2; ov.MASTERS = REGEN / "regen_v2"
    canvas = ov.build(); (V2 / "五款非对称总览.jpg").write_bytes(b""); canvas.save(V2 / "五款非对称总览.jpg", "JPEG", quality=94, subsampling=0, optimize=True)
    print(f"[overview] rebuilt {canvas.size}", flush=True)
    # 自检脚本 r2 化
    sc = (V1 / "交付自检.py").read_text(encoding="utf-8")
    sc = sc.replace("artwork_series_delivery_v1.zip", Z2)
    (V2 / "交付自检.py").write_text(sc, encoding="utf-8")
    patch_usage()
    # 备份 r1 入口并更新根入口 / 导航
    BACKUP_R1.mkdir(parents=True, exist_ok=True)
    for nm in ["00_项目导航.html"] + [f"{i:02d}_" + s for i, s in [(5, "五款非对称_三维查看器"), (6, "五款非对称_总览图"), (7, "五款非对称_完整交付包"), (8, "五款非对称_成品目录"), (9, "五款非对称_movable_workbench"), (10, "五款非对称_交付自检")]]:
        pass
    names = ["00_项目导航.html", "05_五款非对称_三维查看器.cmd", "06_五款非对称_总览图.cmd", "07_五款非对称_完整交付包.cmd", "08_五款非对称_成品目录.cmd", "09_五款非对称_movable_workbench.cmd", "10_五款非对称_交付自检.cmd"]
    for nm in names:
        src = ROOT / nm
        if src.is_file() and not (BACKUP_R1 / nm).exists(): shutil.copy2(src, BACKUP_R1 / nm)
    (V2 / "打开交付导航.html").write_text(r2_landing("", False), encoding="utf-8")
    (ROOT / "00_项目导航.html").write_text(r2_landing(PREFIX2, True), encoding="utf-8")
    asm.FINAL = V2; asm.ZIP_NAME = Z2; asm.PREFIX = PREFIX2; asm.BACKUP = BACKUP_R1
    asm.write_root_scripts()
    print(f"[prepare] r2 ready: {V2}", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--prepare", action="store_true"); ap.add_argument("--finalize", action="store_true"); a = ap.parse_args()
    if a.prepare: prepare()
    if a.finalize:
        import importlib.util
        spec2 = importlib.util.spec_from_file_location("fin12", HERE / "12_收尾r2.py"); fin = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(fin); fin.finalize()
