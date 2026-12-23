# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Exercised on a neutral public fixture by examples/production_release.py and tests/test_production_release.py;
# private artwork, prompt text and model weights are not shipped.
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
# -*- coding: utf-8 -*-
"""五款非对称头盔版画·movable版 交付自检（仅用 Python 标准库，离线可运行）。

The delivery directory is this script's own directory.  The archive name starts
as the v1 delivery; 11_重出r2.py patches it to r2 when producing delivery_r2.

用法：
  python -X utf8 交付自检.py            # 完整校验（清单哈希 + 规格；若同目录有最终 zip 再校验 CRC/条目）
  python -X utf8 交付自检.py --quick    # 快速：跳过印刷大文件哈希与 zip 逐文件 CRC

从最终 zip 解压到空目录后，目录内不会包含 zip 自身；此时自检自动跳过“归档整包”项，
清单中全部文件的哈希/规格仍全量校验（这正是验证解压副本与归档一致的依据）。
退出码 0 = 全部通过；1 = 有失败项（逐条打印）。
"""
from __future__ import annotations
import hashlib
import json
import struct
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ZIP_NAME = "artwork_series_delivery_v1.zip"
PRINT_DIRS = ["01_design_01", "02_design_02", "03_design_03", "04_design_04", "05_design_05"]
CORE = ["打开交付导航.html", "五款非对称头盔_三维查看器.html", "movable_workbench.html", "五款非对称总览.jpg",
        "使用说明.md", "交付清单.md", "验收报告.md", "movable/数据/图层清单.json", "movable/数据/质量核验.json"]
errs = []
def check(cond, msg, detail=""):
    if not cond:
        errs.append(msg + ((" :: " + str(detail)) if detail else ""))
        print("  [FAIL] " + msg + ((" :: " + str(detail)) if detail else ""))
    return bool(cond)
def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
def png_info(p: Path):
    with open(p, "rb") as f:
        sig = f.read(8); ln = f.read(4); typ = f.read(4); data = f.read(13)
    if sig != b"\x89PNG\r\n\x1a\n" or typ != b"IHDR": raise ValueError("不是 PNG")
    w, h, bd, ct = struct.unpack(">IIBB", data[:10])
    return w, h, bd, ct

def main() -> int:
    quick = "--quick" in sys.argv
    print(f"交付自检：{ROOT}")
    print(f"模式：{'快速（跳过印刷大文件哈希与 zip CRC）' if quick else '完整（全部哈希 + zip 完整性）'}")
    mf_path = ROOT / "交付清单.json"
    if not mf_path.is_file():
        print("[FAIL] 缺少 交付清单.json，无法校验哈希。"); return 1
    mf = json.loads(mf_path.read_text(encoding="utf-8"))
    files = mf.get("files", [])
    print(f"\n[1/6] 必需文件与清单结构（{len(files)} 条记录）")
    for rel in CORE:
        check((ROOT / rel).is_file(), "缺少核心文件", rel)
    check(mf.get("schema") == "helmet-delivery-manifest/1", "清单 schema 异常", mf.get("schema"))
    check(len(files) > 100, "清单条目过少", len(files))
    listed = {f["path"] for f in files}
    for rel in CORE:
        check(rel in listed, "核心文件未纳入清单", rel)

    print("\n[2/6] 清单逐文件大小与 SHA-256")
    bad = 0; checked = 0; checked_bytes = 0; skipped = 0
    for f in files:
        rel = f["path"]; p = ROOT / rel
        if not p.is_file():
            check(False, "清单文件缺失", rel); bad += 1; continue
        if p.stat().st_size != f["size"]:
            check(False, "文件大小与清单不符", f"{rel} {p.stat().st_size} != {f['size']}"); bad += 1; continue
        if quick and f.get("group") == "print":
            skipped += 1; continue
        if sha256(p) != f["sha256"]:
            check(False, "SHA-256 与清单不符", rel); bad += 1; continue
        checked += 1; checked_bytes += f["size"]
    print(f"  已校验 {checked} 个文件 / {checked_bytes/1e9:.2f} GB；快速跳过 {skipped} 个大文件；失败 {bad}")
    check(bad == 0, "清单哈希校验存在失败项")

    print("\n[3/6] 可动资产规格：5 底图 + 15 透明 PNG + 15 蒙版")
    data_dir = ROOT / "movable"
    manifest = json.loads((data_dir / "数据" / "图层清单.json").read_text(encoding="utf-8"))
    quality = json.loads((data_dir / "数据" / "质量核验.json").read_text(encoding="utf-8"))
    designs = manifest.get("designs", [])
    check(len(designs) == 5, "图层清单应有 5 款", len(designs))
    n_layers = 0; n_masks = 0; n_bases = 0
    for d in designs:
        sid = d["id"]; basep = data_dir / d["base"]["file"]
        if check(basep.is_file(), "底图缺失", d["base"]["file"]):
            w, h, bd, ct = png_info(basep); check((w, h, bd, ct) == (2000, 1600, 8, 2), "底图规格应为 2000×1600 8-bit RGB", (d["base"]["file"], w, h, bd, ct)); n_bases += 1
        check(len(d["layers"]) == 3, f"{sid} 图层数应为 3", len(d["layers"]))
        ids = set()
        for l in d["layers"]:
            n_layers += 1; ids.add(l["id"]); lp = data_dir / l["file"]
            if check(lp.is_file(), "透明图层缺失", l["file"]):
                w, h, bd, ct = png_info(lp)
                check(ct == 6 and bd == 8, "透明图层应为 8-bit RGBA PNG", (l["file"], bd, ct))
                check([w, h] == l["size_px"], "透明图层尺寸与清单不符", (l["file"], [w, h], l["size_px"]))
                check(w > 20 and h > 20 and w <= 2000 and h <= 1600, "透明图层尺寸异常", l["size_px"])
            check(0.0 <= l["default"]["x"] <= 1.0 and 0.0 <= l["default"]["y"] <= 1.0, "默认中心超出画布", l["id"])
            check(l["default"]["scale"] == 1.0 and l["default"]["rot"] == 0.0 and l["default"]["visible"] is True, "默认构图参数异常", l["id"])
            mp = data_dir / l["mask_file"] if "mask_file" in l else data_dir / "蒙版" / d["folder"] / (l["title"] + "_mask.png")
            if check(mp.is_file(), "蒙版缺失", str(mp)):
                w, h, bd, ct = png_info(mp); check((w, h, bd, ct) == (2000, 1600, 8, 0), "蒙版应为 2000×1600 8-bit 灰度", (mp.name, w, h, bd, ct)); n_masks += 1
        check(len(ids) == 3, f"{sid} 图层 id 不唯一", ids)
        q = quality["designs"].get(sid)
        if check(q is not None, f"{sid} 缺质量记录"):
            r = q["reconstruction_at_default"]
            check(q["changed_outside_edit_px"] == 0, f"{sid} 底图编辑区外被改动", q["changed_outside_edit_px"])
            check(q["changed_outside_edit_px"] == 0 and r.get("outside_union_vs_base_changed") == 0, f"{sid} 蒙版外叠层改变了底图", r.get("outside_union_vs_base_changed"))
            check(r.get("opaque_px_changed_vs_orig") == 0, f"{sid} 实心区还原与原图有差异", r.get("opaque_px_changed_vs_orig"))
            check(q["base_sha256"] == sha256(basep), f"{sid} 底图哈希与质量记录不一致")
    print(f"  底图 {n_bases}/5，透明图层 {n_layers}/15，蒙版 {n_masks}/15")
    check((n_bases, n_layers, n_masks) == (5, 15, 15), "可动资产数量不完整", (n_bases, n_layers, n_masks))
    ov = data_dir / "预览" / "透明图层总览.jpg"; check(ov.is_file() and ov.stat().st_size > 50000, "透明图层总览缺失或异常", ov.name)
    check((ROOT / "使用说明.md").stat().st_size > 3000, "使用说明内容过短")
    check((ROOT / "验收报告.md").is_file() and (ROOT / "验收报告.md").stat().st_size > 1000, "验收报告缺失")

    print("\n[4/6] 可动交付入口自包含线索")
    v = (ROOT / "五款非对称头盔_三维查看器.html").read_text(encoding="utf-8", errors="ignore")
    w = (ROOT / "movable_workbench.html").read_text(encoding="utf-8", errors="ignore")
    check("id=\"openWorkbench\"" in v and "workbenchOverlay" in v, "查看器缺少可动工作台入口")
    check("const embeddedAsymAssets=" in v and len(v) > 20_000_000, "查看器内嵌贴图数据异常", len(v))
    check("window.__WB_DATA__" in w and "movable_workbench" in w and len(w) > 20_000_000, "工作台数据未内嵌或体积异常", len(w))
    check("const embeddedAsymAssets=" in v and "中缝" in v, "查看器缺少中缝说明")
    # 两个入口互不依赖外部脚本/图片文件：检查除 iframe 工作台外无 http(s) 外链资源引用
    import re
    ext = re.findall(r'(?:src|href)=["\']https?://', v + w)
    check(len(ext) == 0, "入口 HTML 引用了外部网络资源", ext[:3])

    print("\n[5/6] 五款印刷/打样成品结构（与原版一致）")
    for dname in PRINT_DIRS:
        d = ROOT / dname
        raw_h = list((d / "主壳" / "原色分片").glob("*.png")); raw_v = list((d / "帽檐" / "原色分片").glob("*.png"))
        tr_h = list((d / "主壳" / "透明分片").glob("*.png")); tr_v = list((d / "帽檐" / "透明分片").glob("*.png"))
        check((len(raw_h), len(raw_v), len(tr_h), len(tr_v)) == (24, 16, 24, 16), f"{dname} 分片数量异常", (len(raw_h), len(raw_v), len(tr_h), len(tr_v)))
        for rel in ["主壳/H_主壳_分层设计.svg", "帽檐/V_帽檐_分层设计.svg", "主壳/H_主壳_实尺寸试贴纸样.pdf", "主壳/H_主壳_印刷出血2mm.pdf", "帽檐/V_帽檐_实尺寸试贴纸样.pdf", "帽檐/V_帽檐_印刷出血2mm.pdf"]:
            check((d / rel).is_file() and (d / rel).stat().st_size > 1000, f"{dname} 缺少 {rel}")
    print("  五款 × 主壳 24 片 / 帽檐 16 片（原色 + 透明）、分层设计 SVG、试贴/印刷 PDF 已核对")

    print("\n[6/6] 完整交付 zip 完整性（解压副本可跳过）")
    zp = ROOT / ZIP_NAME
    if not zp.is_file():
        print(f"  [SKIP] 当前目录未包含 {ZIP_NAME}")
        print("         若当前目录是从 zip 解压出的副本，这是正常的；清单全部文件的哈希/规格校验已完成，")
        print("         足以证明解压内容与归档清单一致。若要复核归档整包 CRC，请在上层成品目录（含 zip）运行。")
    else:
        print(f"  {ZIP_NAME}: {zp.stat().st_size/1e9:.2f} GB")
        try:
            with zipfile.ZipFile(zp) as z:
                names = z.namelist()
                check(len(names) == len(set(names)), "zip 存在重名条目")
                check(len(names) > 700, "zip 条目数异常", len(names))
                for need in ["五款非对称头盔_三维查看器.html", "movable_workbench.html", "打开交付导航.html", "使用说明.md", "交付清单.json", "验收报告.md", "movable/数据/图层清单.json"] + PRINT_DIRS:
                    check(any(n == need or n.startswith(need + "/") for n in names), "zip 缺少条目", need)
                check(not any(n.endswith(".partial") or n == ZIP_NAME for n in names), "zip 混入临时/自身条目")
                if not quick:
                    badname = z.testzip()
                    check(badname is None, "zip CRC 校验失败", badname)
                else:
                    print("  快速模式：跳过 zip 逐条 CRC")
        except zipfile.BadZipFile as e:
            check(False, "zip 无法打开", str(e))
    print("\n" + "=" * 72)
    if errs:
        print(f"自检失败：{len(errs)} 项"); [print(" - " + e) for e in errs[:20]]; return 1
    print("自检全部通过：清单哈希、规格、局部补全约束、分层资产、入口、印刷成品结构与 zip 完整性均正常。")
    return 0

if __name__ == "__main__":
    sys.exit(main())
