# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# It expects a private asset workspace / config and is not exercised by tests or the CI template.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""Playwright reference check: viewer + embedded movable workbench linkage + old-viewer comparison.

Reference-only.  Set ``HELMET_WORKSPACE`` to the private workspace root and
optionally ``HELMET_TEST_ROOT`` (viewer build folder), ``HELMET_TEST_QA``
(screens/report output), ``HELMET_OLD_VIEWER`` (baseline viewer HTML), and
``HELMET_CHROME`` (Chromium/Chrome binary; otherwise Playwright's bundled
browser is used).  Theme labels are generic ``design_0i``.
"""
from __future__ import annotations
import json, os, sys, time, re
from pathlib import Path
from playwright.sync_api import sync_playwright

WORKSPACE = Path(os.environ.get("HELMET_WORKSPACE", Path(__file__).resolve().parents[3]))
HERE = WORKSPACE / "ops" / "movable_ops"
TEST_ROOT = Path(os.environ.get("HELMET_TEST_ROOT", str(HERE / "work" / "staging")))
OUT = Path(os.environ.get("HELMET_TEST_QA", str(HERE / "work" / "qa")))
SCREENS = OUT / "screens"
SCREENS.mkdir(parents=True, exist_ok=True)
NEW_URL = (TEST_ROOT / "五款非对称头盔_三维查看器.html").as_uri()
OLD_VIEWER = Path(os.environ.get(
    "HELMET_OLD_VIEWER",
    str(WORKSPACE / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series"
        / "deliveries" / "三维查看器" / "五款非对称头盔_三维查看器.html"),
))
OLD_URL = OLD_VIEWER.as_uri()
CHROME = os.environ.get("HELMET_CHROME", "").strip() or None
NAMES = {f"{i:02d}": f"design_{i:02d}" for i in range(1, 6)}


def launch_kwargs():
    kw = {"headless": True, "args": ["--force-color-profile=srgb", "--disable-features=Translate"]}
    if CHROME:
        kw["executable_path"] = CHROME
    return kw


report = {'checks': [], 'console_errors': [], 'page_errors': [], 'viewer': {}, 'workbench': {}}
def ok(name, cond, detail=''):
    report['checks'].append({'name': name, 'ok': bool(cond), 'detail': str(detail)})
    print(('PASS ' if cond else 'FAIL ') + name + (' :: ' + str(detail) if detail else ''), flush=True)
def wait_new_ready(page, timeout=60000):
    page.wait_for_function("window.__HELMET_VIEWER__ && window.__HELMET_VIEWER__.isReady() && window.__HELMET_VIEWER__.getStatus().startsWith('已载入')", timeout=timeout)
def wait_design(page, sid, timeout=60000):
    page.wait_for_function(f"window.__HELMET_VIEWER__ && window.__HELMET_VIEWER__.getDesign() === '{sid}' && window.__HELMET_VIEWER__.getStatus().startsWith('已载入')", timeout=timeout)
def get_frame(page, timeout=30000):
    end = time.time() + timeout / 1000
    while time.time() < end:
        f = None
        try:
            el = page.query_selector('#workbenchFrame'); f = el.content_frame() if el else None
        except Exception:
            f = None
        if f:
            try:
                if f.evaluate("!!(window.__WB__ && window.__WB__.getState())"):
                    return f
            except Exception:
                pass
        page.wait_for_timeout(250)
    raise TimeoutError('workbench frame not ready')

with sync_playwright() as p:
    browser = p.chromium.launch(**launch_kwargs())
    ctx = browser.new_context(viewport={'width': 1500, 'height': 950}, accept_downloads=True)

    # ---------- 旧版顶视截图（仅作前后对比） ----------
    p_old = ctx.new_page()
    p_old.on('pageerror', lambda e: report['page_errors'].append('old:' + str(e)))
    p_old.goto(OLD_URL, wait_until='load', timeout=120000)
    p_old.wait_for_function("document.getElementById('designStatus').textContent.startsWith('已载入')", timeout=60000)
    p_old.wait_for_timeout(1000)
    for sid in ['01', '02', '03', '04', '05']:
        p_old.select_option('#designSelect', sid)
        p_old.wait_for_function(f"document.getElementById('designSelect').value === '{sid}' && document.getElementById('designStatus').textContent.startsWith('已载入')", timeout=60000)
        p_old.wait_for_timeout(700)
        p_old.click('#views button[data-v="T"]'); p_old.wait_for_timeout(700)
        p_old.locator('#space').screenshot(path=str(SCREENS / f'旧查看器_{sid}_顶视.png'))
    p_old.close()

    # ---------- 新版主流程 ----------
    page = ctx.new_page()
    page.on('console', lambda m: report['console_errors'].append(m.text) if m.type == 'error' else None)
    page.on('pageerror', lambda e: report['page_errors'].append('new:' + str(e)))
    page.goto(NEW_URL + '?design=01', wait_until='load', timeout=120000)
    wait_new_ready(page, 90000)
    st = page.evaluate("({d:__HELMET_VIEWER__.getDesign(),ready:__HELMET_VIEWER__.isReady(),fb:__HELMET_VIEWER__.isFallback(),status:__HELMET_VIEWER__.getStatus(),busyHidden:document.getElementById('busy').hidden})")
    report['viewer']['initial'] = st
    ok('新版查看器 WebGL 就绪（非兼容预览）', st['ready'] and not st['fb'] and st['busyHidden'], st)
    ok('旧“构图编辑”已隐藏，新“movable_workbench”按钮可见', not page.locator('#openElementEditor').is_visible() and page.locator('#openWorkbench').is_visible())
    ok('帮助文案含中缝优化与工作台入口', '中缝' in page.locator('#help').inner_text() and 'movable_workbench' in page.locator('#help').inner_text())
    page.screenshot(path=str(SCREENS / '查看器_01_装配.png'), full_page=False)

    # 五款切换 + 主壳/帽檐/装配模式 + 顶视截图
    for sid in ['02', '03', '04', '05']:
        page.select_option('#designSelect', sid); wait_design(page, sid, 90000); page.wait_for_timeout(600)
        info = page.evaluate("({status:__HELMET_VIEWER__.getStatus(), busyHidden:document.getElementById('busy').hidden})")
        ok(f'查看器切换到 {sid} {NAMES[sid]}', info['busyHidden'] and sid in info['status'], info['status'])
        page.screenshot(path=str(SCREENS / f'查看器_{sid}_装配.png'), full_page=False)
        page.click('#views button[data-v="T"]'); page.wait_for_timeout(650)
        page.locator('#space').screenshot(path=str(SCREENS / f'查看器_{sid}_顶视.png'))
    # 模式回归：回到 02，测主壳/帽檐切换与显隐/分区纯色/复位/选片
    page.select_option('#designSelect', '02'); wait_design(page, '02'); page.wait_for_timeout(500)
    page.click('#modes button[data-m="H"]'); page.wait_for_timeout(500)
    page.click('#modes button[data-m="V"]'); page.wait_for_timeout(500)
    page.click('#modes button[data-m="A"]'); page.wait_for_timeout(500)
    page.click('#hide'); page.wait_for_timeout(300); page.click('#hide'); page.wait_for_timeout(300)
    page.click('#colors'); page.wait_for_timeout(300); page.click('#colors'); page.wait_for_timeout(300)
    page.click('#reset'); page.wait_for_timeout(300)
    page.select_option('#pieces', 'H03R'); page.wait_for_timeout(600)
    sel = page.evaluate("({sel:__HELMET_VIEWER__.getSelected(),title:document.getElementById('title').innerText,present:document.getElementById('present').innerText,status:__HELMET_VIEWER__.getStatus()})")
    ok('查看器原有模式/显隐/选片功能仍可用', sel['sel'] == 'H03R' and 'H03R' in sel['present'] and '右后顶' in sel['title'], sel)
    page.screenshot(path=str(SCREENS / '查看器_02_选片回归.png'), full_page=False)

    # ---------- 查看器 <-> 可动工作台联动 ----------
    page.select_option('#designSelect', '01'); wait_design(page, '01'); page.wait_for_timeout(500)
    page.click('#openWorkbench'); page.wait_for_timeout(1500)
    ok('点击后全屏工作台浮层打开', page.locator('#workbenchOverlay').is_visible())
    frame = get_frame(page, 30000)
    frame.wait_for_function("window.__WB__ && window.__WB__.getState() && document.getElementById('badge').textContent.includes('3/3 图层')", timeout=60000)
    frame.wait_for_timeout(900)
    fs = frame.evaluate('window.__WB__.getState()')
    report['workbench']['opened_from_01'] = {'current': fs['current'], 'url': frame.url}
    ok('工作台在查看器内载入，并自动定位到当前款 01', fs['current'] == '01', fs['current'])
    ok('工作台画布已渲染（iframe 尺寸正常）', frame.evaluate("(()=>{const r=document.getElementById('stage').getBoundingClientRect();return r.width>300&&r.height>200})()"))
    page.screenshot(path=str(SCREENS / '查看器_内嵌工作台_01.png'), full_page=False)
    # 在工作台内切到 03
    frame.click('.tab[data-style="03"]')
    frame.wait_for_function("window.__WB__.getState().current === '03' && document.getElementById('status').textContent.startsWith('已载入')", timeout=30000)
    frame.wait_for_timeout(700)
    page.screenshot(path=str(SCREENS / '查看器_内嵌工作台_03.png'), full_page=False)
    # 在工作台内隐藏一个图层，然后点击“在三维查看器中查看此款”
    frame.locator('.layerRow[data-layer-id="03-02"] .eye').click(); frame.wait_for_timeout(250)
    ok('内嵌工作台可单独显隐图层', not [l for l in frame.evaluate('window.__WB__.getState()')['layers'] if l['id'] == '03-02'][0]['visible'])
    page.click('#wbBack')
    page.wait_for_function("document.getElementById('workbenchOverlay').hidden === true", timeout=15000)
    page.wait_for_function("window.__HELMET_VIEWER__.getDesign() === '03' && window.__HELMET_VIEWER__.getStatus().startsWith('已载入')", timeout=60000)
    page.wait_for_timeout(700)
    v3 = page.evaluate("({d:__HELMET_VIEWER__.getDesign(),status:__HELMET_VIEWER__.getStatus(),open:!document.getElementById('workbenchOverlay').hidden})")
    report['viewer']['after_workbench_switch'] = v3
    ok('工作台改款后点“返回三维查看器”：浮层关闭且查看器切到 03', v3['d'] == '03' and not v3['open'], v3)
    page.screenshot(path=str(SCREENS / '查看器_03_由工作台回切.png'), full_page=False)
    # 再次打开，应自动定位 03
    page.click('#openWorkbench'); page.wait_for_timeout(1200)
    frame = get_frame(page, 20000)
    frame.wait_for_function("window.__WB__.getState().current === '03'", timeout=20000)
    ok('再次打开工作台自动定位当前款 03', frame.evaluate('window.__WB__.getState().current') == '03')
    page.keyboard.press('Escape'); page.wait_for_timeout(400)
    ok('Esc 可关闭工作台浮层', page.locator('#workbenchOverlay').is_hidden())
    page.wait_for_timeout(300)

    # 目录直达 ?design=04
    page.goto(NEW_URL + '?design=04', wait_until='load', timeout=120000)
    wait_new_ready(page, 90000); wait_design(page, '04', 60000)
    ok('支持 ?design=04 直达定位', page.evaluate('window.__HELMET_VIEWER__.getDesign()') == '04')
    page.wait_for_timeout(700); page.locator('#space').screenshot(path=str(SCREENS / '查看器_04_直达顶视.png'))

    # 响应式检查（查看器）
    for w, h, label in [(1366, 768, '1366x768'), (1024, 640, '1024x640')]:
        page.set_viewport_size({'width': w, 'height': h}); page.wait_for_timeout(600)
        dims = page.evaluate("({sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth,sh:document.documentElement.scrollHeight,ch:document.documentElement.clientHeight,space:document.getElementById('space').getBoundingClientRect().toJSON(),stage:document.getElementById('gl').getBoundingClientRect().toJSON()})")
        ok(f'查看器 {label} 无整页滚动/溢出且三维画布可见', dims['sw'] <= dims['cw'] + 1 and dims['sh'] <= dims['ch'] + 1 and dims['stage']['width'] > 300 and dims['stage']['height'] > 200, f"space={dims['space']} gl={dims['stage']}")
        page.screenshot(path=str(SCREENS / f'查看器_{label}.png'), full_page=False)
    page.set_viewport_size({'width': 1500, 'height': 950}); page.wait_for_timeout(500)

    ok('无 pageerror', len(report['page_errors']) == 0, report['page_errors'][:3])
    ok('无 console.error', len(report['console_errors']) == 0, report['console_errors'][:3])
    report['final'] = page.evaluate("({d:__HELMET_VIEWER__.getDesign(),ready:__HELMET_VIEWER__.isReady(),fb:__HELMET_VIEWER__.isFallback()})")
    browser.close()

(OUT / 'viewer_ui_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
fails = [c for c in report['checks'] if not c['ok']]
print(f"\n=== {len(report['checks'])-len(fails)}/{len(report['checks'])} PASS, {len(fails)} FAIL ===", flush=True)
sys.exit(1 if fails else 0)
