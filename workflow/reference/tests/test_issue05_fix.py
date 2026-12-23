# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# It expects a private asset workspace / config and is not exercised by tests or the CI template.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""Reference regression check for the design_05 left-master overlay fix.

This is the privacy-reviewed form of the original r2 regression script.  It
compares a private feedback screenshot against the before/after rendered left
view with SIFT, checks the file-level diff between the r1 and r2 delivery trees,
and verifies the viewer's embedded textures/fallback images.

Required environment::

    HELMET_FEEDBACK_SCREENSHOT   path to the private feedback image used only for
                                 the SIFT comparison.  It is read in place and
                                 never copied into the repository; the source
                                 does not store its original path or object hash.
                                 If unset/invalid the script exits with a clear
                                 message (skip/error) instead of guessing.

Optional environment::

    HELMET_WORKSPACE             private workspace root (default: repo root)
    HELMET_TEST_ROOT             r2 delivery tree under test
    HELMET_TEST_QA               QA output directory
    HELMET_CHROME                Chromium/Chrome executable (else Playwright bundled)
    HELMET_ORIG_HL5_SHA256       expected SHA-256 of the untouched original left master;
                                 when unset the current runtime hash is only recorded.

Outputs: ``work/fix_regression/r2_fix_report.json`` and ``r2_05_{R,L,T,B}.png``.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

WORKSPACE = Path(os.environ.get("HELMET_WORKSPACE", Path(__file__).resolve().parents[3]))
HERE = WORKSPACE / "ops" / "movable_ops"
WORK = HERE / "work"
FIX = WORK / "fix_regression"
BASE = WORKSPACE / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series"
V1 = BASE / "delivery_v1"
V2 = Path(os.environ.get("HELMET_TEST_ROOT", str(BASE / "delivery_r2")))
CHECKS_OUT = Path(os.environ.get("HELMET_TEST_QA", str(WORK / "checks_r2")))
CHROME = os.environ.get("HELMET_CHROME", "").strip() or None
EXPECTED_ORIG_HL5_SHA256 = os.environ.get("HELMET_ORIG_HL5_SHA256", "").strip()

# The original script contained a hard-coded user-profile attachment path to the
# private screenshot; it was removed completely.  Read the fixture only from env.
FEEDBACK = os.environ.get("HELMET_FEEDBACK_SCREENSHOT", "").strip()
if not FEEDBACK:
    raise SystemExit(
        "HELMET_FEEDBACK_SCREENSHOT is not set. This regression check needs a private "
        "feedback screenshot for the SIFT comparison; skipping. Set it to the image path "
        "(read at runtime, not stored) to run."
    )
FEEDBACK_PATH = Path(FEEDBACK)
if not FEEDBACK_PATH.is_file():
    raise SystemExit("HELMET_FEEDBACK_SCREENSHOT does not point to an existing image file; skipping.")

# Heavy optional dependencies are imported only after the privacy fixture is known
# to be configured; an unset environment therefore exits with the clear message
# above even in a bare standard-library interpreter.
import cv2
import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

CHECKS_OUT.mkdir(parents=True, exist_ok=True)
FIX.mkdir(parents=True, exist_ok=True)
report = {"checks": [], "metrics": {}}
D05 = "05_design_05"
OTHER_DESIGNS = ["01_design_01", "02_design_02", "03_design_03", "04_design_04"]


def ok(name, cond, detail=""):
    report["checks"].append({"name": name, "ok": bool(cond), "detail": str(detail)})
    print(("PASS " if cond else "FAIL ") + name + (" :: " + str(detail) if detail else ""), flush=True)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tree(d: Path):
    return {p.relative_to(d).as_posix(): sha(p) for p in sorted(d.rglob("*")) if p.is_file()}


# ---------- 1. File-level impact scope (r1 -> r2) ----------
a = tree(V1 / D05)
b = tree(V2 / D05)
changed = sorted(k for k in a if a.get(k) != b.get(k))
added = sorted(set(b) - set(a))
removed = sorted(set(a) - set(b))
expected = sorted([
    "主壳/H_主壳_分层设计.svg", "主壳/H_主壳_印刷出血2mm.pdf", "主壳/L侧连图母图.png",
    *[f"主壳/原色分片/H{j:02d}{s}.png" for j in (1, 2, 3, 4, 5, 8) for s in ("L",)],
    *[f"主壳/原色分片/H{j:02d}{s}.png" for j in (1, 2) for s in ("R",)],
    *[f"主壳/透明分片/H{j:02d}{s}.png" for j in (1, 2, 3, 4, 5, 8) for s in ("L",)],
    *[f"主壳/透明分片/H{j:02d}{s}.png" for j in (1, 2) for s in ("R",)],
    "装配_右侧.jpg", "装配_左侧.jpg", "装配_斜俯视.jpg", "装配_顶部.jpg",
])
ok("design_05 目录文件集合不变（142 个，无增删）", not added and not removed and len(a) == 142 == len(b), f"added={added} removed={removed}")
ok("design_05 仅 23 个文件变化且与预期完全一致", changed == expected, f"changed={len(changed)}")
report["metrics"]["05_changed_files"] = changed
report["metrics"]["05_unchanged_files"] = len(a) - len(changed)
report["metrics"]["05_changed_by_area"] = {
    "主壳原色分片": sum(1 for x in changed if x.startswith("主壳/原色分片/")),
    "主壳透明分片": sum(1 for x in changed if x.startswith("主壳/透明分片/")),
    "帽檐全部": sum(1 for x in changed if x.startswith("帽檐/")),
    "装配图": sum(1 for x in changed if x.startswith("装配_")),
    "母图/分层/PDF": sum(1 for x in changed if x in ("主壳/H_主壳_分层设计.svg", "主壳/H_主壳_印刷出血2mm.pdf", "主壳/L侧连图母图.png")),
}
ok("帽檐分片/装配/矢量均未变化", report["metrics"]["05_changed_by_area"]["帽檐全部"] == 0)
for other in OTHER_DESIGNS:
    ok(f"{other} 与 r1 逐字节一致", tree(V1 / other) == tree(V2 / other))
ok("可动工作台 HTML 与 r1 逐字节一致", sha(V1 / "movable_workbench.html") == sha(V2 / "movable_workbench.html"))
ok("movable/ 全部资产与 r1 一致", tree(V1 / "movable") == tree(V2 / "movable"))

# Master-image checks
fixed = WORK / "fix_regression_regen" / "regen_v2" / "hl5.png"
orig_hl = BASE / "composition_src" / "hl5.png"
orig_hr = BASE / "composition_src" / "hr5.png"
ok("r2 design_05 左母图=修正母图，且不同于原 hl5", sha(V2 / D05 / "主壳" / "L侧连图母图.png") == sha(fixed) and sha(fixed) != sha(orig_hl))
ok("r2 design_05 主壳右母图仍=原 hr5（未动）", sha(V2 / D05 / "主壳" / "R侧连图母图.png") == sha(orig_hr))
ok("r2 design_05 帽檐左右母图与 r1 一致", sha(V2 / D05 / "帽檐" / "L侧连图母图.png") == sha(V1 / D05 / "帽檐" / "L侧连图母图.png") and sha(V2 / D05 / "帽檐" / "R侧连图母图.png") == sha(V1 / D05 / "帽檐" / "R侧连图母图.png"))
if EXPECTED_ORIG_HL5_SHA256:
    ok("原始 hl5.png 未被改动（哈希仍为期望值）", sha(orig_hl) == EXPECTED_ORIG_HL5_SHA256, sha(orig_hl)[:16])
else:
    # No private object hash is stored in the public source; accept an expected
    # value from env, otherwise record the current runtime hash only.
    report["checks"].append({"name": "原始 hl5.png 哈希（未设置 HELMET_ORIG_HL5_SHA256，仅记录当前值）", "ok": True, "detail": sha(orig_hl)[:16]})
    print("PASS 原始 hl5.png 哈希（未设置 HELMET_ORIG_HL5_SHA256，仅记录当前值）:: " + sha(orig_hl)[:16], flush=True)
report["metrics"]["hashes"] = {"orig_hl5": sha(orig_hl), "fixed_hl5": sha(fixed), "r2_HL_master": sha(V2 / D05 / "主壳" / "L侧连图母图.png"), "orig_hr5": sha(orig_hr)}


# ---------- 2. Viewer embedded data ----------
def embeds(p: Path):
    s = p.read_text(encoding="utf-8")
    import re
    e = re.search(r"const embeddedAsymAssets=(\{.*?\});\nconst fallbackAssets=", s, re.S).group(1)
    e = json.loads(e)
    f = re.search(r"const fallbackAssets=(\{.*?\});\nconst largeElements=", s, re.S).group(1)
    f = json.loads(f)
    return e, f


e1, f1 = embeds(V1 / "五款非对称头盔_三维查看器.html")
e2, f2 = embeds(V2 / "五款非对称头盔_三维查看器.html")
ch05 = [k for k in e1 if k.startswith("05/") and e1[k] != e2[k]]
other_e = [k for k in e1 if not k.startswith("05/") and e1[k] != e2[k]]
fb05 = [v for v in f1["05"] if f1["05"][v] != f2["05"][v]]
other_f = [k for k in f1 if k != "05" and f1[k] != f2[k]]
ok("查看器 05 内嵌贴图已更新（40 张中 8 张改动，对应 8 张改动原色分片）", sorted(ch05) == sorted(["05/主壳/H01L.png", "05/主壳/H01R.png", "05/主壳/H02L.png", "05/主壳/H02R.png", "05/主壳/H03L.png", "05/主壳/H04L.png", "05/主壳/H05L.png", "05/主壳/H08L.png"]), f"changed={len(ch05)}/40")
ok("查看器 01–04 内嵌贴图与兜底图均未变", not other_e and not other_f, f"other_emb={len(other_e)} other_fb={len(other_f)}")
ok("查看器 05 兜底装配图 R/L/T 已更新", sorted(fb05) == ["L", "R", "T"], fb05)

import base64
import io

for key in ["05/主壳/H01L.png", "05/主壳/H03L.png", "05/主壳/H08L.png"]:
    kind = key.split("/")[1]
    fn = key.split("/")[2]
    im = Image.open(io.BytesIO(base64.b64decode(e2[key].split(",", 1)[1]))).convert("RGB")
    src = Image.open(V2 / D05 / kind / "原色分片" / fn).convert("RGB")
    w = 900
    h = max(1, round(src.height * w / src.width))
    ref = src.resize((w, h), Image.Resampling.LANCZOS)
    mae = float(np.abs(np.array(im).astype("int16") - np.array(ref).astype("int16")).mean())
    ok(f"内嵌 {key} 与 r2 成品贴图一致", mae < 6.0, f"MAE={mae:.2f}")
report["metrics"]["viewer"] = {"changed_05_textures": len(ch05), "changed_05_fallback": sorted(fb05), "other_styles_changed": len(other_e) + len(other_f)}

# ---------- 3. Playwright regression render + SIFT comparison against the private fixture ----------
errs = []
with sync_playwright() as p:
    launch_kwargs = {"headless": True, "args": ["--force-color-profile=srgb"]}
    if CHROME:
        launch_kwargs["executable_path"] = CHROME
    br = p.chromium.launch(**launch_kwargs)
    ctx = br.new_context(viewport={"width": 1500, "height": 950}, device_scale_factor=1.5)
    page = ctx.new_page()
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.goto((V2 / "五款非对称头盔_三维查看器.html").as_uri() + "?design=05", wait_until="load", timeout=120000)
    page.wait_for_function("window.__HELMET_VIEWER__ && __HELMET_VIEWER__.isReady() && __HELMET_VIEWER__.getDesign()==='05'", timeout=90000)
    page.wait_for_timeout(800)
    for v in ["R", "L", "T", "B"]:
        page.click(f'#views button[data-v="{v}"]')
        page.wait_for_timeout(500)
        page.locator("#space").screenshot(path=str(FIX / f"r2_05_{v}.png"))
    st = page.evaluate("({d:__HELMET_VIEWER__.getDesign(),ready:__HELMET_VIEWER__.isReady(),fb:__HELMET_VIEWER__.isFallback(),status:__HELMET_VIEWER__.getStatus()})")
    br.close()
ok("r2 查看器 ?design=05 WebGL 就绪且状态正确", st["d"] == "05" and st["ready"] and not st["fb"], st)
ok("r2 查看器无 pageerror/console.error", not errs, errs[:2])


def sift_match(user, target):
    sift = cv2.SIFT_create(nfeatures=5000, contrastThreshold=0.008)
    ku, du = sift.detectAndCompute(user, None)
    kt, dt = sift.detectAndCompute(target, None)
    bf = cv2.BFMatcher(cv2.NORM_L2)
    ms = bf.knnMatch(du, dt, k=2)
    good = [m for m, n in ms if m.distance < 0.75 * n.distance]
    src = np.float32([ku[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([kt[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
    quad = cv2.perspectiveTransform(np.float32([[0, 0], [204, 0], [204, 401], [0, 401]]).reshape(-1, 1, 2), H).reshape(-1, 2)
    return len(good), int(mask.sum()) if mask is not None else 0, quad, H


g = lambda p: cv2.cvtColor(np.array(Image.open(p).convert("RGB")), cv2.COLOR_RGB2GRAY)
fixture = g(FEEDBACK_PATH)
before_img = Image.open(FIX / "new_05_L.png").convert("RGB")
after_img = Image.open(FIX / "r2_05_L.png").convert("RGB")
gb, ib, quad_b, Hb = sift_match(fixture, g(FIX / "new_05_L.png"))
ga, ia, quad_a, Ha = sift_match(fixture, g(FIX / "r2_05_L.png"))
x0, y0 = np.maximum([0, 0], np.floor(quad_b.min(0)).astype(int))
x1, y1 = np.minimum(before_img.size, np.ceil(quad_b.max(0)).astype(int) + 1)
region_b = np.array(before_img.crop((x0, y0, x1, y1))).astype("int16")
region_a = np.array(after_img.crop((x0, y0, x1, y1))).astype("int16")
md = np.abs(region_b - region_a).max(2)
mae = float(np.abs(region_b - region_a).mean())
frac_changed = float((md > 12).mean())
report["metrics"]["sift_before"] = {"good": gb, "inliers": ib, "bbox": np.round(quad_b, 1).tolist()}
report["metrics"]["sift_after"] = {"good": ga, "inliers": ia, "bbox": np.round(quad_a, 1).tolist()}
report["metrics"]["same_region_diff"] = {"bbox_xyxy": [int(x0), int(y0), int(x1), int(y1)], "mean_abs_rgb": round(mae, 2), "pixels_changed_gt12_pct": round(frac_changed * 100, 1)}
ok("修正前回归夹具在 r1 左视中强匹配（定位可信）", ib >= 80, f"inliers={ib}, good={gb}")
ok("修正后同一回归夹具在 r2 左视中匹配显著下降（问题区域已改）", ia <= ib - 25, f"{ib} -> {ia} inliers (Δ={ib - ia})")
ok("修正前后该区域实际像素显著改变", frac_changed >= 0.08 and mae >= 5.0, f"changed>12: {frac_changed*100:.1f}%, MAE={mae:.1f}")
(FIX / "r2_fix_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
fails = [c for c in report["checks"] if not c["ok"]]
print(f"\n=== {len(report['checks'])-len(fails)}/{len(report['checks'])} PASS, {len(fails)} FAIL ===", flush=True)
sys.exit(1 if fails else 0)
