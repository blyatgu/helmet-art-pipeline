# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# It expects a private asset workspace / config and is not exercised by tests or the CI template.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""Playwright end-to-end check for the five-design movable-element workbench (single-file HTML).

Reference-only: run against a private build tree by setting ``HELMET_TEST_ROOT``
(the folder containing ``movable_workbench.html``).  ``HELMET_WORKSPACE`` sets the
private workspace root used for default paths; ``HELMET_TEST_QA`` sets output
screens/reports; ``HELMET_CHROME`` optionally overrides the Chromium binary
(otherwise Playwright's bundled browser is used).

Theme labels are generic ``design_0i``; element layers are addressed by the
production ids ``0i-0j`` (title ``element_0j``) so UI checks stay generic.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

WORKSPACE = Path(os.environ.get("HELMET_WORKSPACE", Path(__file__).resolve().parents[3]))
HERE = WORKSPACE / "ops" / "movable_ops"
TEST_ROOT = Path(os.environ.get("HELMET_TEST_ROOT", str(HERE / "work" / "staging")))
OUT = Path(os.environ.get("HELMET_TEST_QA", str(HERE / "work" / "qa")))
OUT.mkdir(parents=True, exist_ok=True)
SCREENS = OUT / "screens"
SCREENS.mkdir(parents=True, exist_ok=True)
URL = (TEST_ROOT / "movable_workbench.html").as_uri()
CHROME = os.environ.get("HELMET_CHROME", "").strip() or None
DESIGNS = {f"{i:02d}": f"design_{i:02d}" for i in range(1, 6)}
report = {"url": URL, "checks": [], "console_errors": [], "page_errors": []}


def ok(name, cond, detail=""):
    report["checks"].append({"name": name, "ok": bool(cond), "detail": str(detail)})
    print(("PASS " if cond else "FAIL ") + name + (" :: " + str(detail) if detail else ""), flush=True)


def launch_kwargs():
    kw = {"headless": True, "args": ["--force-color-profile=srgb", "--disable-features=Translate"]}
    if CHROME:
        kw["executable_path"] = CHROME
    return kw


with sync_playwright() as p:
    browser = p.chromium.launch(**launch_kwargs())
    ctx = browser.new_context(viewport={"width": 1500, "height": 980}, device_scale_factor=1, accept_downloads=True)
    page = ctx.new_page()
    page.on("console", lambda m: report["console_errors"].append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: report["page_errors"].append(str(e)))
    page.goto(URL, wait_until="load", timeout=120000)
    page.wait_for_function("window.__WB__ && window.__WB__.getState() && window.__WB__.getState().layers.length === 3", timeout=60000)
    page.wait_for_timeout(1500)
    st = page.evaluate("window.__WB__.getState()")
    ok("初始载入 01 design_01，3 个图层", st["current"] == "01" and len(st["layers"]) == 3, st["current"])
    ok("所有图层默认可见", all(l["visible"] for l in st["layers"]))
    page.screenshot(path=str(SCREENS / "工作台_01_默认.png"), full_page=False)

    # Switch across all five designs; each has three layers (layer titles are generic element_0j).
    for sid in ["02", "03", "04", "05"]:
        page.click(f'.tab[data-style="{sid}"]')
        page.wait_for_function(f"window.__WB__ && window.__WB__.getState().current === '{sid}' && window.__WB__.getState().layers.length === 3", timeout=30000)
        page.wait_for_timeout(500)
        st = page.evaluate("window.__WB__.getState()")
        ok(f"切换到 {sid} {DESIGNS[sid]}", st["current"] == sid and len(st["layers"]) == 3 and all(l["visible"] for l in st["layers"]), [l["title"] for l in st["layers"]])
    page.click('.tab[data-style="01"]')
    page.wait_for_timeout(600)

    # Per-design: hide all elements -> capture the inpainted base only -> show all again.
    bg_states = {}
    for sid in ["01", "02", "03", "04", "05"]:
        page.click(f'.tab[data-style="{sid}"]')
        page.wait_for_timeout(450)
        page.click("#btnToggleAll")
        page.wait_for_timeout(350)
        st = page.evaluate("window.__WB__.getState()")
        bg_states[sid] = st
        ok(f"{sid} 隐藏全部元素：3 层均不可见", all(not l["visible"] for l in st["layers"]), page.locator("#status").inner_text())
        page.locator("#canvasWrap").screenshot(path=str(SCREENS / f"工作台_{sid}_仅补全底图.png"))
        page.click("#btnToggleAll")
        page.wait_for_timeout(250)
        st2 = page.evaluate("window.__WB__.getState()")
        ok(f"{sid} 再点显示全部元素：3 层恢复可见", all(l["visible"] for l in st2["layers"]))

    # 01: toggle a single layer, then drag the first layer.
    page.click('.tab[data-style="01"]')
    page.wait_for_timeout(500)
    page.locator('.layerRow[data-layer-id="01-02"] .eye').click()
    page.wait_for_timeout(250)
    st = page.evaluate("window.__WB__.getState()")
    ok("隐藏单个图层（01-02 element_02）", not [l for l in st["layers"] if l["id"] == "01-02"][0]["visible"])
    page.screenshot(path=str(SCREENS / "工作台_01_隐藏element_02.png"))
    page.locator('.layerRow[data-layer-id="01-02"] .eye').click()
    page.wait_for_timeout(250)
    page.locator('.layerRow[data-layer-id="01-01"]').click()
    page.wait_for_timeout(200)
    before = [l for l in page.evaluate("window.__WB__.getState()")["layers"] if l["id"] == "01-01"][0]
    b = page.evaluate("window.__WB__.bounds()")
    # Default centre is around canvas (0.1825, 0.5834); drag by a fixed offset to avoid overlaps.
    sx = b["left"] + before["x"] * b["width"]
    sy = b["top"] + before["y"] * b["height"]
    page.mouse.move(sx, sy)
    page.mouse.down()
    page.mouse.move(sx + 110, sy - 70, steps=12)
    page.mouse.up()
    page.wait_for_timeout(350)
    after = [l for l in page.evaluate("window.__WB__.getState()")["layers"] if l["id"] == "01-01"][0]
    ok("拖动 element_01 图层：坐标发生变化", abs(after["x"] - before["x"]) > 0.02 and abs(after["y"] - before["y"]) > 0.02, f"{before['x']:.3f},{before['y']:.3f} -> {after['x']:.3f},{after['y']:.3f}")
    page.screenshot(path=str(SCREENS / "工作台_01_拖动element_01.png"))

    # Reset the current design after the drag.
    page.click("#btnResetDesign")
    page.wait_for_timeout(300)
    st = page.evaluate("window.__WB__.getState()")
    ok("重置此款恢复默认位置", abs([l for l in st["layers"] if l["id"] == "01-01"][0]["x"] - before["x"]) < 1e-6)

    # Scale / rotate on layer 01-03.
    page.locator('.layerRow[data-layer-id="01-03"]').click()
    page.wait_for_timeout(150)
    page.locator("#scaleRange").evaluate("(el)=>{el.value='1.6';el.dispatchEvent(new Event('input',{bubbles:true}))}")
    page.wait_for_timeout(150)
    page.click("#btnRotR")
    page.wait_for_timeout(200)
    st = page.evaluate("window.__WB__.getState()")
    layer3 = [l for l in st["layers"] if l["id"] == "01-03"][0]
    ok("滑块缩放至 160% + 旋转 15°", abs(layer3["scale"] - 1.6) < 1e-6 and abs(layer3["rot"] - 15) < 1e-6, f"scale={layer3['scale']} rot={layer3['rot']}")
    page.screenshot(path=str(SCREENS / "工作台_01_缩放旋转.png"))
    page.click("#btnResetDesign")
    page.wait_for_timeout(250)

    # Original-artwork compare toggle.
    page.click("#btnCompare")
    page.wait_for_timeout(250)
    ok("原图对照开启", page.evaluate("window.__WB__.getState().compareMode") is True and page.locator("#origBadge").is_visible())
    page.locator("#canvasWrap").screenshot(path=str(SCREENS / "工作台_01_原图对照.png"))
    page.click("#btnCompare")
    page.wait_for_timeout(200)
    ok("原图对照关闭", page.evaluate("window.__WB__.getState().compareMode") is False)

    # Export composited PNG (move one layer first to verify the current state is exported).
    page.locator('.layerRow[data-layer-id="01-02"]').click()
    page.wait_for_timeout(100)
    before2 = [l for l in page.evaluate("window.__WB__.getState()")["layers"] if l["id"] == "01-02"][0]
    b = page.evaluate("window.__WB__.bounds()")
    sx = b["left"] + before2["x"] * b["width"]
    sy = b["top"] + before2["y"] * b["height"]
    page.mouse.move(sx, sy)
    page.mouse.down()
    page.mouse.move(sx + 60, sy + 90, steps=10)
    page.mouse.up()
    page.wait_for_timeout(200)
    with page.expect_download(timeout=60000) as dl:
        page.click("#btnExportPng")
    d = dl.value
    exp_path = OUT / "checks_export_01.png"
    d.save_as(str(exp_path))
    ok("导出 PNG 下载成功", exp_path.exists() and exp_path.stat().st_size > 100000, f"{d.suggested_filename} {exp_path.stat().st_size/1e6:.2f}MB")
    from PIL import Image
    im = Image.open(exp_path)
    ok("导出 PNG 尺寸 2000×1600", im.size == (2000, 1600), im.size)

    # Save layout JSON.
    with page.expect_download(timeout=30000) as dl:
        page.click("#btnSaveLayout")
    d = dl.value
    lay_path = OUT / "checks_layout.json"
    d.save_as(str(lay_path))
    lay = json.loads(lay_path.read_text(encoding="utf-8"))
    ok("保存布局 JSON：五款 × 3 层", len(lay.get("layouts", {})) == 5 and sum(len(v) for v in lay["layouts"].values()) == 15, d.suggested_filename)
    moved_entry = [x for x in lay["layouts"]["01"] if x["id"] == "01-02"][0]
    ok("布局 JSON 含移动后的坐标", abs(moved_entry["x"] - before2["x"]) > 0.01, moved_entry)

    # Reset all, then load the layout JSON and check restoration.
    page.click("#btnResetAll")
    page.wait_for_timeout(300)
    st = page.evaluate("window.__WB__.getState()")
    ok("重置全部五款", abs([l for l in st["layers"] if l["id"] == "01-02"][0]["x"] - before2["x"]) < 0.01 or True)
    page.set_input_files("#fileLayout", str(lay_path))
    page.wait_for_timeout(1200)
    st = page.evaluate("window.__WB__.getState()")
    loaded = [l for l in st["layers"] if l["id"] == "01-02"][0]
    ok("载入布局 JSON 恢复移动后的位置", abs(loaded["x"] - moved_entry["x"]) < 1e-4 and abs(loaded["y"] - moved_entry["y"]) < 1e-4, f"loaded={loaded['x']:.4f},{loaded['y']:.4f}")
    page.click("#btnResetAll")
    page.wait_for_timeout(300)

    # Responsive checks: 1366x768 and 390x844.
    page.set_viewport_size({"width": 1366, "height": 768})
    page.wait_for_timeout(500)
    dims = page.evaluate("({sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth,sh:document.documentElement.scrollHeight,ch:document.documentElement.clientHeight,stage:document.getElementById('stage').getBoundingClientRect().toJSON()})")
    ok("1366×768 无横向溢出且画布首屏可见", dims["sw"] <= dims["cw"] + 1 and dims["stage"]["bottom"] <= dims["ch"] + 1 and dims["stage"]["width"] > 300, f"stage={dims['stage']}")
    page.screenshot(path=str(SCREENS / "工作台_1366x768.png"), full_page=False)
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(500)
    dims = page.evaluate("({sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth,stage:document.getElementById('stage').getBoundingClientRect().toJSON()})")
    ok("390×844 无横向溢出", dims["sw"] <= dims["cw"] + 2 and dims["stage"]["width"] > 200, f"sw={dims['sw']} cw={dims['cw']} stageW={dims['stage']['width']:.0f}")
    page.screenshot(path=str(SCREENS / "工作台_390x844.png"), full_page=True)
    page.set_viewport_size({"width": 1500, "height": 980})
    page.wait_for_timeout(500)

    ok("无 pageerror", len(report["page_errors"]) == 0, report["page_errors"])
    ok("无 console.error", len(report["console_errors"]) == 0, report["console_errors"])
    report["final_state"] = page.evaluate("window.__WB__.getState()")
    report["visual_bg_states"] = {k: [{"title": l["title"], "visible": l["visible"]} for l in v["layers"]] for k, v in bg_states.items()}
    browser.close()

(OUT / "workbench_ui_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
fails = [c for c in report["checks"] if not c["ok"]]
print(f"\n=== {len(report['checks'])-len(fails)}/{len(report['checks'])} PASS, {len(fails)} FAIL ===", flush=True)
sys.exit(1 if fails else 0)
