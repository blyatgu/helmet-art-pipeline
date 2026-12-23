"""Optional headless-browser tests for the offline neutral-shell viewer.

Covers the built ``viewer.html`` (built into a temporary directory from synthetic
2:1 textures): WebGL rendering, drag/wheel/keyboard limits, design tabs,
equirectangular front-centre seam, the workbench iframe overlay and its
``movable-workbench:*`` postMessage protocol (both a deterministic stub and the
real checked-in ``examples/demo/workbench.html``), forced 2D fallback, escaping
of hostile design names, device-pixel-ratio canvas sizing and the mobile layout.

Skipped automatically unless Playwright and a Chromium/Chrome binary are
available.  Set ``CHROME_PATH`` to choose a browser explicitly.  WebGL is
attempted with software SwiftShader flags; when WebGL is unavailable the tests
accept the documented 2D fallback (and one test forces it deterministically).
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from PIL import Image, ImageDraw  # noqa: E402

from helmet_art.viewer import build_viewer  # noqa: E402

try:
    from playwright.sync_api import sync_playwright

    PLAYWRIGHT_ERROR = None
except Exception as exc:  # pragma: no cover - optional dependency
    sync_playwright = None
    PLAYWRIGHT_ERROR = str(exc)

DEMO_WORKBENCH = ROOT / "examples" / "demo" / "workbench.html"

PALETTE_A = ((28, 62, 80), (222, 170, 102), (245, 190, 90))
PALETTE_B = ((20, 36, 74), (110, 70, 120), (250, 130, 90))
PALETTE_C = ((16, 80, 70), (190, 160, 90), (250, 170, 95))

DISABLE_WEBGL_JS = """(() => {
  const orig = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function (type) {
    if (String(type).indexOf('webgl') !== -1 || type === 'experimental-webgl') return null;
    return orig.apply(this, arguments);
  };
})();"""

SHADER_FAIL_JS = """(() => {
  if (window.WebGLRenderingContext) {
    WebGLRenderingContext.prototype.getShaderParameter = function () { return false; };
  }
})();"""

PIXEL_JS = """() => {
  const c = document.getElementById('gl');
  const t = document.createElement('canvas');
  t.width = c.width; t.height = c.height;
  const g = t.getContext('2d');
  g.drawImage(c, 0, 0);
  const d = g.getImageData(0, 0, t.width, t.height).data;
  let opaque = 0, sumR = 0, sumG = 0, sumB = 0;
  for (let i = 0; i < d.length; i += 4) {
    if (d[i + 3] > 16) { opaque++; sumR += d[i]; sumG += d[i + 1]; sumB += d[i + 2]; }
  }
  const ci = (Math.floor(t.height / 2) * t.width + Math.floor(t.width / 2)) * 4;
  return {
    width: t.width, height: t.height, opaque,
    center: [d[ci], d[ci + 1], d[ci + 2], d[ci + 3]],
    avg: [sumR / Math.max(1, opaque), sumG / Math.max(1, opaque), sumB / Math.max(1, opaque)]
  };
}"""

HASH_JS = """() => {
  const c = document.getElementById('gl');
  const u = c.toDataURL('image/png');
  let h = 0;
  for (let i = 0; i < u.length; i++) h = (h * 31 + u.charCodeAt(i)) >>> 0;
  return u.length + ':' + h;
}"""

CANVAS_RECT_JS = """() => {
  const c = document.getElementById('gl');
  const r = c.getBoundingClientRect();
  return { cw: c.width, ch: c.height, rw: r.width, rh: r.height, dpr: window.devicePixelRatio };
}"""

STUB_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Stub Workbench</title>
<style>
  html,body{margin:0;background:#f3f0e8;color:#17343f;font:14px/1.7 system-ui,sans-serif}
  main{padding:22px}
  h1{font-size:18px;margin:0 0 6px}
  button{font:inherit;padding:8px 12px;border-radius:8px;border:1px solid #b9cfc8;background:#fffdf8;cursor:pointer;margin:4px 6px 4px 0}
  code{background:#e9ece6;padding:1px 5px;border-radius:4px;word-break:break-all}
</style>
</head>
<body>
<main>
  <h1>STUB 工作台（协议夹具，不是真实工作台）</h1>
  <p>当前款：<b id="stubCur">—</b></p>
  <p>收到宿主消息：<code id="stubMsgs">[]</code></p>
  <button type="button" id="stubSwitch">模拟工作台切到 02</button>
  <button type="button" id="stubClose">模拟工作台请求关闭</button>
</main>
<script>
(function () {
  window.__msgs = [];
  window.__cur = null;
  const msgsEl = document.getElementById('stubMsgs');
  window.addEventListener('message', function (e) {
    const m = e.data;
    if (!m || typeof m !== 'object' || typeof m.type !== 'string') return;
    if (m.type === 'movable-workbench:set-design') {
      window.__cur = String(m.style == null ? '' : m.style);
      document.getElementById('stubCur').textContent = window.__cur;
    }
    window.__msgs.push(m.type + (m.style ? ':' + m.style : ''));
    msgsEl.textContent = JSON.stringify(window.__msgs);
    if (m.type === 'movable-workbench:request-return') {
      window.parent.postMessage({ type: 'movable-workbench:switch-design', style: '03' }, '*');
    }
  });
  document.getElementById('stubSwitch').addEventListener('click', function () {
    window.parent.postMessage({ type: 'movable-workbench:switch-design', style: '02' }, '*');
  });
  document.getElementById('stubClose').addEventListener('click', function () {
    window.parent.postMessage({ type: 'movable-workbench:close' }, '*');
  });
})();
</script>
</body>
</html>
"""


def _find_browser() -> str | None:
    env = os.environ.get("CHROME_PATH")
    candidates = [env] if env else []
    for env_name, rel_paths in (
        ("ProgramFiles", ["Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe"]),
        ("ProgramFiles(x86)", ["Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe"]),
    ):
        base = os.environ.get(env_name)
        if base:
            candidates += [str(Path(base) / rel) for rel in rel_paths]
    candidates += [
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ]
    for cmd in ("google-chrome", "chromium", "chromium-browser", "chrome", "msedge"):
        found = shutil.which(cmd)
        if found:
            candidates.append(found)
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def make_texture(path: str | Path, palette, size=(800, 400)) -> Path:
    """Deterministic synthetic 2:1 rollout: gradient + left/right blocks + seam at u=0.5."""
    path = Path(path)
    w, h = size
    top, bottom, seam = palette
    im = Image.new("RGB", (w, h), top)
    draw = ImageDraw.Draw(im)
    for y in range(h):
        t = y / max(1, h - 1)
        col = tuple(int(round(top[i] * (1 - t) + bottom[i] * t)) for i in range(3))
        draw.line([(0, y), (w, y)], fill=col)
    draw.rectangle([int(w * 0.06), int(h * 0.18), int(w * 0.30), int(h * 0.46)], fill=(250, 244, 226))
    draw.rectangle([int(w * 0.70), int(h * 0.18), int(w * 0.94), int(h * 0.46)], fill=(250, 244, 226))
    draw.rectangle([int(w * 0.42), int(h * 0.60), int(w * 0.58), int(h * 0.80)], fill=(18, 44, 56))
    half = max(3, w // 100)
    draw.rectangle([w // 2 - half, 0, w // 2 + half - 1, h], fill=seam)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, "PNG")
    return path


def extract_viewer_data(html: str) -> dict:
    marker = "window.__VIEWER_DATA__ = "
    start = html.index(marker) + len(marker)
    end = html.index(";\n", start)
    return json.loads(html[start:end])


@unittest.skipUnless(sync_playwright is not None, f"Playwright unavailable: {PLAYWRIGHT_ERROR}")
class ViewerBrowserTests(unittest.TestCase):
    XSS_NAME_1 = 'Ridge <img src=x onerror="window.__xss=1"> & "Q"'
    XSS_NAME_2 = "</script><script>window.__xss=2</script>"
    XSS_TITLE = '预览 <b>测试</b> & "x"'

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls._tmp.name)
        cls.site = cls.tmp / "site"
        cls.site.mkdir(parents=True)
        texdir = cls.tmp / "tex"
        t1 = make_texture(texdir / "01.png", PALETTE_A, (800, 400))
        t2 = make_texture(texdir / "02.png", PALETTE_B, (1600, 800))
        t3 = make_texture(texdir / "03.png", PALETTE_C, (800, 400))
        cls.designs = [
            {"id": "01", "name": "Sunrise Ridge", "texture": t1},
            {"id": "02", "name": "Moon Harbor", "texture": t2.read_bytes()},
            {"id": "03", "name": "Aurora Lake", "texture": t3},
        ]
        cls.info = build_viewer(cls.designs, cls.site / "viewer.html", workbench_href="workbench.html")
        cls.viewer_data = extract_viewer_data((cls.site / "viewer.html").read_text(encoding="utf-8"))
        (cls.site / "stub.html").write_text(STUB_HTML, encoding="utf-8")
        # Same viewer wired to the deterministic protocol stub.
        build_viewer(cls.designs, cls.site / "viewer_stub.html", workbench_href="stub.html")
        # Real checked-in workbench: copy next to the temp viewer (same directory).
        cls.has_real_workbench = DEMO_WORKBENCH.is_file()
        if cls.has_real_workbench:
            shutil.copy2(DEMO_WORKBENCH, cls.site / "workbench.html")
        else:
            (cls.site / "workbench.html").write_text(STUB_HTML, encoding="utf-8")
        # Hostile names/title build (uses the stub so no dependency on demo markup).
        build_viewer(
            [
                {"id": "01", "name": cls.XSS_NAME_1, "texture": t1},
                {"id": "02", "name": cls.XSS_NAME_2, "texture": t2},
                {"id": "03", "name": "Normal", "texture": t3},
            ],
            cls.site / "xss.html",
            workbench_href="stub.html",
            title=cls.XSS_TITLE,
        )

        cls._pw = sync_playwright().start()
        executable = _find_browser()
        launch_kwargs: dict = {
            "headless": True,
            "args": [
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--enable-unsafe-swiftshader",
                "--use-angle=swiftshader",
                "--ignore-gpu-blocklist",
            ],
        }
        if executable:
            launch_kwargs["executable_path"] = executable
        try:
            cls.browser = cls._pw.chromium.launch(**launch_kwargs)
        except Exception as exc:  # pragma: no cover - browser not installed
            cls._pw.stop()
            cls._tmp.cleanup()
            raise unittest.SkipTest(f"No usable Chromium/Chrome for Playwright: {exc}")

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            cls.browser.close()
        finally:
            cls._pw.stop()
            cls._tmp.cleanup()

    def setUp(self) -> None:
        self._pages: list = []
        self.errors: list[str] = []
        self.requests: list[str] = []

    def tearDown(self) -> None:
        for page in self._pages:
            try:
                page.close()
            except Exception:
                pass
        self.assertEqual(self.errors, [], "browser reported errors")

    # ------------------------------------------------------------------ helpers
    def _new_page(self, viewport=None, dpr=None, init_script=None):
        kwargs: dict = {"viewport": viewport or {"width": 1440, "height": 1000}}
        if dpr is not None:
            kwargs["device_scale_factor"] = dpr
        page = self.browser.new_page(**kwargs)
        self._pages.append(page)
        if init_script:
            page.add_init_script(init_script)
        page.on("pageerror", lambda err: self.errors.append(f"pageerror: {err}"))
        page.on(
            "console",
            lambda msg: self.errors.append(f"console: {msg.text}") if msg.type == "error" else None,
        )
        page.on("request", lambda req: self.requests.append(req.url))
        return page

    def _goto(self, page, name: str = "viewer.html", query: str = ""):
        page.goto((self.site / name).as_uri() + query)
        page.wait_for_function("() => window.__VIEWER__ && window.__VIEWER__.isReady()", timeout=30000)
        return page

    def _state(self, page) -> dict:
        return page.evaluate("window.__VIEWER__.getState()")

    def _tab(self, page, sid: str) -> None:
        page.locator(f'.tab[data-style="{sid}"]').click()

    def _wait_switch(self, page, sid: str, timeout: int = 15000) -> None:
        page.wait_for_function(
            f"() => window.__VIEWER__.isReady() && window.__VIEWER__.getState().current === {json.dumps(sid)}",
            timeout=timeout,
        )

    def _wait_until(self, fn, timeout: float = 10.0, what: str = "condition"):
        deadline = time.time() + timeout
        last = None
        while time.time() < deadline:
            try:
                last = fn()
                if last:
                    return last
            except Exception as exc:  # page/frame may be mid-navigation
                last = exc
            time.sleep(0.05)
        self.fail(f"timed out waiting for {what} (last={last!r})")

    def _frame(self, page, needle: str = "workbench.html", timeout: float = 25.0):
        def find():
            for frame in page.frames:
                if frame is not page.main_frame and needle in frame.url:
                    return frame
            return None

        return self._wait_until(find, timeout, f"iframe containing {needle!r}")

    def _open_overlay(self, page) -> None:
        page.locator("#btnOpenWorkbench").click()
        page.wait_for_function("() => window.__VIEWER__.getState().overlayOpen === true", timeout=10000)
        page.wait_for_selector("#wbOverlay:not([hidden])", state="visible", timeout=10000)
        # The loading veil is hidden 260 ms after the iframe's load event.
        self._wait_until(lambda: page.locator("#wbLoading").is_hidden(), 10.0, "workbench loading veil hidden")

    def _stub_msgs(self, page) -> list:
        raw = page.frame_locator("#wbFrame").locator("#stubMsgs").inner_text(timeout=10000)
        return json.loads(raw)

    def _wait_stub_msgs(self, page, expected: list, timeout: float = 12.0) -> None:
        def check():
            try:
                if self._stub_msgs(page) == expected:
                    return True
            except Exception:
                return False
            return False

        self._wait_until(check, timeout, f"stub messages == {expected}")

    def _assert_no_overflow(self, page) -> None:
        overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        self.assertLessEqual(overflow, 1, f"horizontal overflow: {overflow}px")

    def _assert_mode_pixels(self, page, expect_mode: str | None = None) -> dict:
        """Mode-agnostic module check: WebGL pixels + seam vs. 2D fallback image."""
        st = self._state(page)
        self.assertIn(st["mode"], ("webgl", "2d"))
        self.assertEqual(page.evaluate("window.__VIEWER__.mode"), st["mode"])
        self.assertIs(page.evaluate("window.__VIEWER__.ready"), True)
        self.assertIs(page.evaluate("window.__VIEWER__.isReady()"), True)
        if expect_mode is not None:
            self.assertEqual(st["mode"], expect_mode)
        if st["mode"] == "webgl":
            self.assertTrue(page.locator("#gl").is_visible())
            self.assertFalse(page.locator("#fallbackWrap").is_visible())
            self.assertTrue(page.locator("#hintPill").is_visible())
            px = page.evaluate(PIXEL_JS)
            self.assertGreater(px["opaque"], 5000, f"WebGL canvas looks empty: {px}")
            self.assertGreaterEqual(px["width"], 300)
            self.assertGreaterEqual(px["height"], 200)
            # The front-centre pixel is the warm seam at u=0.5 (litness preserved hue).
            self.assertEqual(px["center"][3], 255)
            self.assertGreater(px["center"][0], 190, f"front-centre seam not warm: {px['center']}")
            self.assertGreater(px["center"][0] - px["center"][2], 55, f"front-centre seam not amber: {px['center']}")
            self.assertEqual(page.locator("#modeText").inner_text(), "WebGL · 中性壳面")
        else:
            self.assertTrue(page.locator("#fallbackWrap").is_visible())
            self.assertTrue(page.locator("#fallbackImg").is_visible())
            self.assertFalse(page.locator("#gl").is_visible())
            self.assertFalse(page.locator("#hintPill").is_visible())
            self.assertEqual(
                page.evaluate("document.getElementById('fallbackImg').getAttribute('src')"),
                self.viewer_data["designs"][int(st["current"]) - 1]["texture"],
            )
            self.assertEqual(page.locator("#modeText").inner_text(), "2D 回退 · 展开图")
        return st

    def _webgl_available(self) -> bool:
        probe = self._new_page()
        probe.goto("about:blank")
        return bool(
            probe.evaluate(
                "(() => { try { return !!document.createElement('canvas').getContext('webgl'); } catch (e) { return false; } })()"
            )
        )

    # ------------------------------------------------------------------- tests
    def test_initial_load_desktop_shell_and_tabs(self) -> None:
        page = self._new_page()
        self._goto(page)
        st = self._assert_mode_pixels(page)
        self.assertEqual(st["current"], "01")
        self.assertFalse(st["overlayOpen"])
        self.assertTrue(st["ready"])
        self.assertEqual(st["designIds"], ["01", "02", "03"])
        self.assertEqual((st["yaw"], st["pitch"], st["zoom"]), (0, 0, 1))
        self.assertEqual(page.locator(".tab").count(), 3)
        self.assertEqual(page.locator(".tab.active").get_attribute("data-style"), "01")
        self.assertIn("Sunrise Ridge", page.locator(".tab.active").inner_text())
        self.assertEqual(page.locator("#viewerTitle").inner_text(), "可动要素 3D 预览（中性壳面）")
        self.assertIn("可动要素 3D 预览（中性壳面）", page.title())
        self.assertEqual(page.locator("#demoNote").inner_text(), "合成示例 · 中性壳面预览（非真实头盔几何）")
        open_btn = page.locator("#btnOpenWorkbench")
        self.assertTrue(open_btn.is_visible())
        self.assertIn("打开可动要素工作台", open_btn.inner_text())
        self.assertIn("拖动旋转 · 滚轮缩放", page.content())
        self.assertEqual(page.locator("#curName").inner_text(), "Sunrise Ridge")
        self.assertEqual(page.locator("#stageName").inner_text(), "Sunrise Ridge")
        status = page.locator("#status").inner_text()
        self.assertIn("就绪", status)
        self.assertIn("Sunrise Ridge", status)
        self.assertEqual(page.locator("#texMeta").inner_text(), "800×400 · JPEG · 2:1")
        self.assertEqual(page.locator("#texThumb").get_attribute("src"), self.viewer_data["designs"][0]["texture"])
        self.assertEqual(page.locator("#curId").inner_text(), "01")
        body_text = page.locator("body").inner_text()
        for text in ("yaw ±75°", "pitch ±40°", "u=0.5", "中性壳面", "非真实头盔几何", "打开可动要素工作台"):
            self.assertIn(text, body_text)
        footer = page.locator("footer.foot").inner_text()
        for text in ("MITNC-1.0", "source-available", "非 OSI", "仓库根", "LICENSE", "Anthropic"):
            self.assertIn(text, footer)
        self.assertEqual(page.evaluate("window.__VIEWER__.designs.length"), 3)
        self.assertEqual(
            page.evaluate("window.__VIEWER__.designs.map(d => d.name)"),
            ["Sunrise Ridge", "Moon Harbor", "Aurora Lake"],
        )
        self.assertEqual(
            page.evaluate("window.__VIEWER__.designs[0].texture"),
            self.viewer_data["designs"][0]["texture"],
        )
        self._assert_no_overflow(page)
        # Nothing is fetched over the network: file:// documents + inline data only.
        remote = [u for u in self.requests if u.startswith(("http://", "https://"))]
        self.assertEqual(remote, [], f"external network requests: {remote}")
        self.assertEqual(self.errors, [])

    def test_switch_designs_updates_tabs_texture_and_validates_id(self) -> None:
        page = self._new_page()
        self._goto(page)
        mode = self._state(page)["mode"]
        before = page.evaluate(HASH_JS) if mode == "webgl" else None

        self._tab(page, "02")
        self._wait_switch(page, "02")
        st = self._assert_mode_pixels(page, expect_mode=mode)
        self.assertEqual(st["current"], "02")
        self.assertEqual(page.locator(".tab").count(), 3)
        self.assertEqual(page.locator(".tab.active").get_attribute("data-style"), "02")
        self.assertEqual(page.locator(".tab.active .nm").inner_text(), "Moon Harbor")
        self.assertEqual(page.locator("#curName").inner_text(), "Moon Harbor")
        self.assertEqual(page.locator("#stageName").inner_text(), "Moon Harbor")
        status = page.locator("#status").inner_text()
        self.assertIn("就绪", status)
        self.assertIn("Moon Harbor", status)
        self.assertEqual(page.locator("#texMeta").inner_text(), "1400×700 · JPEG · 2:1")
        self.assertEqual(page.locator("#texThumb").get_attribute("src"), self.viewer_data["designs"][1]["texture"])
        if mode == "webgl":
            after = page.evaluate(HASH_JS)
            self.assertNotEqual(before, after, "canvas did not change after switching design")
            self.assertEqual(page.evaluate("window.__VIEWER__.getState().frames") > 0, True)

        # Programmatic API switches and resolves once the new texture is applied.
        self.assertIs(page.evaluate("window.__VIEWER__.switchDesign('03')"), True)
        st = self._assert_mode_pixels(page, expect_mode=mode)
        self.assertEqual(st["current"], "03")
        self.assertEqual(page.locator(".tab.active").get_attribute("data-style"), "03")
        self.assertEqual(page.locator("#curName").inner_text(), "Aurora Lake")
        self.assertEqual(page.locator("#texMeta").inner_text(), "800×400 · JPEG · 2:1")

        # Unknown ids are rejected without changing state.
        self.assertIs(page.evaluate("window.__VIEWER__.switchDesign('99')"), False)
        self.assertEqual(self._state(page)["current"], "03")
        self.assertIs(page.evaluate("window.__VIEWER__.switchDesign(null)"), False)
        self.assertEqual(self._state(page)["current"], "03")

        # Re-clicking the active tab is a no-op; arrow keys roam the tablist.
        self._tab(page, "03")
        time.sleep(0.2)
        self.assertEqual(self._state(page)["current"], "03")
        page.locator('.tab[data-style="03"]').focus()
        page.keyboard.press("ArrowLeft")
        self._wait_switch(page, "02")
        self.assertEqual(page.locator(".tab.active").get_attribute("data-style"), "02")
        page.keyboard.press("ArrowRight")
        self._wait_switch(page, "03")
        self.assertEqual(page.locator(".tab.active").get_attribute("data-style"), "03")
        self._assert_mode_pixels(page, expect_mode=mode)
        self._assert_no_overflow(page)
        self.assertEqual(self.errors, [])

    def test_webgl_drag_wheel_keyboard_and_limits(self) -> None:
        page = self._new_page()
        self._goto(page)
        st = self._state(page)
        if st["mode"] != "webgl":
            # 2D fallback: view controls stay disabled, pointer/wheel cannot change the view.
            self.assertTrue(page.locator("#btnZoomIn").is_disabled())
            self.assertTrue(page.locator("#btnZoomOut").is_disabled())
            self.assertTrue(page.locator("#btnResetView").is_disabled())
            box = page.locator("#viewportWrap").bounding_box()
            cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            page.mouse.move(cx, cy)
            page.mouse.down()
            page.mouse.move(cx + 120, cy + 60, steps=4)
            page.mouse.up()
            page.mouse.wheel(0, -400)
            time.sleep(0.3)
            st2 = self._state(page)
            self.assertEqual((st2["yaw"], st2["pitch"], st2["zoom"]), (0, 0, 1))
            self.assertEqual(self.errors, [])
            return

        box = page.locator("#gl").bounding_box()
        self.assertIsNotNone(box)
        cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

        # Small drag: yaw += dx * 0.36, pitch += dy * 0.28.
        page.mouse.move(cx, cy)
        page.mouse.down()
        page.mouse.move(cx + 100, cy + 50, steps=5)
        page.mouse.up()
        time.sleep(0.25)
        st = self._state(page)
        self.assertAlmostEqual(st["yaw"], 36.0, delta=2.5)
        self.assertAlmostEqual(st["pitch"], 14.0, delta=2.0)
        self.assertEqual(st["zoom"], 1)
        readout = page.locator("#viewReadout").inner_text()
        self.assertIn("yaw 36°", readout)
        self.assertIn("pitch 14°", readout)
        self.assertIn("缩放 100%", readout)

        # Big drag clamps to yaw +75 / pitch +40 and yaw -75 / pitch -40.
        page.mouse.move(cx, cy)
        page.mouse.down()
        page.mouse.move(cx + 900, cy + 900, steps=6)
        page.mouse.up()
        time.sleep(0.25)
        st = self._state(page)
        self.assertEqual(st["yaw"], 75)
        self.assertEqual(st["pitch"], 40)
        self.assertIn("yaw 75°", page.locator("#viewReadout").inner_text())
        self.assertIn("pitch 40°", page.locator("#viewReadout").inner_text())
        page.mouse.move(cx, cy)
        page.mouse.down()
        page.mouse.move(cx - 1500, cy - 1500, steps=6)
        page.mouse.up()
        time.sleep(0.25)
        st = self._state(page)
        self.assertEqual(st["yaw"], -75)
        self.assertEqual(st["pitch"], -40)

        # Reset returns to the front centre seam at 100% and re-renders.
        frames_before = st["frames"]
        page.locator("#btnResetView").click()
        time.sleep(0.25)
        st = self._state(page)
        self.assertEqual((st["yaw"], st["pitch"], st["zoom"]), (0, 0, 1))
        self.assertGreater(st["frames"], frames_before)
        readout = page.locator("#viewReadout").inner_text()
        self.assertIn("yaw 0°", readout)
        self.assertIn("pitch 0°", readout)
        self.assertIn("缩放 100%", readout)
        self.assertEqual(page.locator("#zoomOut").inner_text(), "100%")

        # Wheel zoom: in, out and both clamps.
        page.mouse.move(cx, cy)
        page.mouse.wheel(0, -600)
        time.sleep(0.35)
        st = self._state(page)
        self.assertGreater(st["zoom"], 1.3)
        self.assertLessEqual(st["zoom"], 2.4)
        self.assertEqual(page.locator("#zoomOut").inner_text(), f"{round(st['zoom'] * 100)}%")
        self.assertIn(f"缩放 {round(st['zoom'] * 100)}%", page.locator("#viewReadout").inner_text())
        page.mouse.wheel(0, -8000)
        time.sleep(0.35)
        self.assertEqual(self._state(page)["zoom"], 2.4)
        page.mouse.wheel(0, 12000)
        time.sleep(0.35)
        self.assertEqual(self._state(page)["zoom"], 0.6)
        page.locator("#btnResetView").click()
        time.sleep(0.2)
        self.assertEqual(self._state(page)["zoom"], 1)

        # Zoom buttons.
        page.locator("#btnZoomIn").click()
        time.sleep(0.25)
        self.assertAlmostEqual(self._state(page)["zoom"], 1.16, places=2)
        page.locator("#btnZoomOut").click()
        time.sleep(0.25)
        self.assertAlmostEqual(self._state(page)["zoom"], 1.0, places=2)

        # Keyboard: arrows rotate, + zooms, Home resets.
        page.locator("#gl").focus()
        page.keyboard.press("ArrowRight")
        page.keyboard.press("ArrowRight")
        page.keyboard.press("ArrowUp")
        time.sleep(0.25)
        st = self._state(page)
        self.assertEqual(st["yaw"], 12)
        self.assertEqual(st["pitch"], 6)
        page.keyboard.press("=")
        time.sleep(0.2)
        self.assertAlmostEqual(self._state(page)["zoom"], 1.12, places=2)
        page.keyboard.press("Home")
        time.sleep(0.25)
        st = self._state(page)
        self.assertEqual((st["yaw"], st["pitch"], st["zoom"]), (0, 0, 1))

        # The shell is still rendered after all the interaction.
        px = page.evaluate(PIXEL_JS)
        self.assertGreater(px["opaque"], 5000)
        self.assertGreater(px["center"][0] - px["center"][2], 55)
        self.assertEqual(self.errors, [])

    def test_stub_protocol_set_design_request_return_and_reopen(self) -> None:
        page = self._new_page()
        self._goto(page, "viewer_stub.html")
        self._open_overlay(page)
        self.assertTrue(page.locator("#wbOverlay").is_visible())
        self.assertEqual(page.evaluate("document.activeElement && document.activeElement.id"), "btnReturnViewer")
        self.assertEqual(page.locator("#wbFrame").get_attribute("src"), "stub.html?embed=1&design=01")
        st = self._state(page)
        self.assertTrue(st["overlayOpen"])
        self.assertEqual(st["overlayUrl"], "stub.html?embed=1&design=01")
        self._wait_stub_msgs(page, ["movable-workbench:set-design:01"])
        self.assertEqual(page.frame_locator("#wbFrame").locator("#stubCur").inner_text(), "01")
        self.assertIn("01 Sunrise Ridge", page.locator("#overlaySub").inner_text())
        self.assertFalse(page.evaluate("document.body.classList.contains('overlay-open')") is False)

        # Changing the host design while the overlay is open sends set-design and keeps the overlay.
        page.evaluate("window.__VIEWER__.switchDesign('02')")
        self._wait_switch(page, "02")
        self._wait_stub_msgs(page, ["movable-workbench:set-design:01", "movable-workbench:set-design:02"])
        st = self._state(page)
        self.assertTrue(st["overlayOpen"])
        self.assertTrue(page.locator("#wbOverlay").is_visible())
        self.assertEqual(page.frame_locator("#wbFrame").locator("#stubCur").inner_text(), "02")
        self.assertIn("02 Moon Harbor", page.locator("#overlaySub").inner_text())
        self.assertEqual(page.locator("#wbFrame").get_attribute("src"), "stub.html?embed=1&design=01")
        self.assertEqual(page.locator(".tab.active").get_attribute("data-style"), "02")

        # "返回三维查看器" -> request-return -> stub answers switch-design 03 -> host updates + closes.
        page.locator("#btnReturnViewer").click()
        page.wait_for_function(
            "() => window.__VIEWER__.getState().overlayOpen === false && window.__VIEWER__.getState().current === '03'",
            timeout=10000,
        )
        self._wait_switch(page, "03")
        time.sleep(0.3)
        self.assertTrue(page.locator("#wbOverlay").is_hidden())
        self.assertFalse(self._state(page)["overlayOpen"])
        self.assertEqual(page.locator(".tab.active").get_attribute("data-style"), "03")
        self.assertEqual(page.locator("#curName").inner_text(), "Aurora Lake")
        self.assertEqual(page.evaluate("document.activeElement && document.activeElement.id"), "btnOpenWorkbench")
        expected_msgs = [
            "movable-workbench:set-design:01",
            "movable-workbench:set-design:02",
            "movable-workbench:request-return",
        ]
        self._wait_stub_msgs(page, expected_msgs)
        time.sleep(0.3)
        self.assertEqual(
            self._stub_msgs(page),
            expected_msgs,
            "host must not echo set-design after the workbench-driven switch closed the overlay",
        )
        self._assert_mode_pixels(page)

        # Reopen: a fresh iframe load at the current design sends exactly one set-design(03).
        self._open_overlay(page)
        self.assertEqual(page.locator("#wbFrame").get_attribute("src"), "stub.html?embed=1&design=03")
        self._wait_stub_msgs(page, ["movable-workbench:set-design:03"])
        self.assertEqual(page.frame_locator("#wbFrame").locator("#stubCur").inner_text(), "03")
        self.assertIn("03 Aurora Lake", page.locator("#overlaySub").inner_text())
        page.keyboard.press("Escape")
        self._wait_until(lambda: page.locator("#wbOverlay").is_hidden(), 5, "overlay closed after Esc")
        time.sleep(0.2)
        self.assertFalse(self._state(page)["overlayOpen"])
        self.assertEqual(page.evaluate("document.activeElement && document.activeElement.id"), "btnOpenWorkbench")
        self.assertEqual(self.errors, [])

    def test_stub_close_paths_focus_and_escape(self) -> None:
        page = self._new_page()
        self._goto(page, "viewer_stub.html")

        # 1) Workbench-initiated switch-design closes the overlay and updates the design.
        self._open_overlay(page)
        self._wait_stub_msgs(page, ["movable-workbench:set-design:01"])
        page.frame_locator("#wbFrame").locator("#stubSwitch").click()
        page.wait_for_function(
            "() => window.__VIEWER__.getState().overlayOpen === false && window.__VIEWER__.getState().current === '02'",
            timeout=10000,
        )
        self._wait_switch(page, "02")
        time.sleep(0.3)
        self.assertTrue(page.locator("#wbOverlay").is_hidden())
        self.assertEqual(page.locator(".tab.active").get_attribute("data-style"), "02")
        self.assertEqual(page.evaluate("document.activeElement && document.activeElement.id"), "btnOpenWorkbench")
        self.assertEqual(self._stub_msgs(page), ["movable-workbench:set-design:01"])
        self.assertFalse(page.evaluate("document.body.classList.contains('overlay-open')"))

        # 2) Workbench-initiated close keeps the current design.
        self._open_overlay(page)
        self._wait_stub_msgs(page, ["movable-workbench:set-design:02"])
        page.frame_locator("#wbFrame").locator("#stubClose").click()
        self._wait_until(lambda: page.locator("#wbOverlay").is_hidden(), 5, "overlay closed by workbench close")
        time.sleep(0.25)
        self.assertEqual(self._state(page)["current"], "02")
        self.assertFalse(self._state(page)["overlayOpen"])
        self.assertEqual(page.evaluate("document.activeElement && document.activeElement.id"), "btnOpenWorkbench")
        self.assertEqual(self._stub_msgs(page), ["movable-workbench:set-design:02"])
        self._assert_mode_pixels(page)

        # 3) Escape closes the overlay, keeps the design, restores focus.
        self._open_overlay(page)
        self._wait_stub_msgs(page, ["movable-workbench:set-design:02"])
        self.assertEqual(page.evaluate("document.activeElement && document.activeElement.id"), "btnReturnViewer")
        page.keyboard.press("Escape")
        self._wait_until(lambda: page.locator("#wbOverlay").is_hidden(), 5, "overlay closed by Escape")
        time.sleep(0.25)
        self.assertEqual(self._state(page)["current"], "02")
        self.assertFalse(self._state(page)["overlayOpen"])
        self.assertEqual(page.evaluate("document.activeElement && document.activeElement.id"), "btnOpenWorkbench")
        self.assertFalse(page.evaluate("document.body.classList.contains('overlay-open')"))

        # 4) Header close button closes the overlay and restores focus.
        self._open_overlay(page)
        self._wait_stub_msgs(page, ["movable-workbench:set-design:02"])
        page.locator("#btnCloseOverlay").click()
        self._wait_until(lambda: page.locator("#wbOverlay").is_hidden(), 5, "overlay closed by close button")
        time.sleep(0.25)
        self.assertEqual(self._state(page)["current"], "02")
        self.assertEqual(page.evaluate("document.activeElement && document.activeElement.id"), "btnOpenWorkbench")
        self.assertTrue(page.locator("#wbOverlay").is_hidden())

        # 5) A switch-design message while closed still updates the design (overlay stays closed).
        page.evaluate("window.postMessage({type: 'movable-workbench:switch-design', style: '03'}, '*')")
        self._wait_switch(page, "03")
        time.sleep(0.2)
        self.assertTrue(page.locator("#wbOverlay").is_hidden())
        self.assertFalse(self._state(page)["overlayOpen"])
        self.assertEqual(page.locator(".tab.active").get_attribute("data-style"), "03")
        self._assert_mode_pixels(page)
        self.assertEqual(self.errors, [])

    def test_real_workbench_embedded_protocol(self) -> None:
        if not self.has_real_workbench:
            self.skipTest("examples/demo/workbench.html is not available for the real-workbench integration")
        page = self._new_page()
        self._goto(page)  # viewer.html -> workbench.html (copied next to it)
        self.assertEqual(self._state(page)["current"], "01")

        self._open_overlay(page)
        self.assertEqual(page.locator("#wbFrame").get_attribute("src"), "workbench.html?embed=1&design=01")
        fr = self._frame(page, "workbench.html")
        fr.wait_for_function("() => window.__WB__ && window.__WB__.getState()", timeout=30000)
        self._wait_until(lambda: fr.evaluate("window.__WB__.getState().current") == "01", 10, "workbench initial design 01")
        emb = fr.evaluate(
            """() => ({
                embedded: document.body.classList.contains('embedded'),
                top: getComputedStyle(document.querySelector('.top')).display,
                tabs: document.querySelectorAll('.tab').length,
                layers: document.querySelectorAll('.layerRow').length,
                stageVisible: !!document.querySelector('.stagePanel') && document.querySelector('.stagePanel').getBoundingClientRect().width > 100,
                panelVisible: !!document.querySelector('.panel') && document.querySelector('.panel').getBoundingClientRect().width > 100,
                viewerBtn: !!document.getElementById('btnViewer')
            })"""
        )
        self.assertTrue(emb["embedded"])
        self.assertEqual(emb["top"], "none", "embedded workbench must hide its top bar")
        self.assertEqual(emb["tabs"], 3)
        self.assertEqual(emb["layers"], 3)
        self.assertTrue(emb["stageVisible"])
        self.assertTrue(emb["panelVisible"])
        self.assertTrue(emb["viewerBtn"])

        # Pick 02 inside the real workbench, then click the host's "返回三维查看器".
        fr.locator('.tab[data-style="02"]').click()
        self._wait_until(lambda: fr.evaluate("window.__WB__.getState().current") == "02", 10, "workbench design 02")
        time.sleep(0.4)
        fr.evaluate(
            "window.__hostMsgs = []; window.addEventListener('message', e => { if (e.data && typeof e.data.type === 'string') window.__hostMsgs.push(e.data.type + (e.data.style ? ':' + e.data.style : '')); });"
        )
        page.locator("#btnReturnViewer").click()
        page.wait_for_function(
            "() => window.__VIEWER__.getState().overlayOpen === false && window.__VIEWER__.getState().current === '02'",
            timeout=15000,
        )
        self._wait_switch(page, "02")
        time.sleep(0.35)
        self.assertTrue(page.locator("#wbOverlay").is_hidden())
        self.assertEqual(page.locator(".tab.active").get_attribute("data-style"), "02")
        self.assertEqual(page.locator("#curName").inner_text(), "Moon Harbor")
        self.assertEqual(page.evaluate("document.activeElement && document.activeElement.id"), "btnOpenWorkbench")
        self.assertEqual(
            fr.evaluate("window.__hostMsgs"),
            ["movable-workbench:request-return"],
            "return button must send request-return and must not echo set-design after the workbench-driven switch",
        )
        self._assert_mode_pixels(page)

        # Reopen at 02, then change host design while open -> set-design -> real workbench follows.
        self._open_overlay(page)
        self.assertEqual(page.locator("#wbFrame").get_attribute("src"), "workbench.html?embed=1&design=02")
        fr = self._frame(page, "workbench.html")
        fr.wait_for_function("() => window.__WB__ && window.__WB__.getState().current === '02'", timeout=30000)
        fr.evaluate(
            "window.__hostMsgs = []; window.addEventListener('message', e => { if (e.data && typeof e.data.type === 'string') window.__hostMsgs.push(e.data.type + (e.data.style ? ':' + e.data.style : '')); });"
        )
        page.evaluate("window.__VIEWER__.switchDesign('03')")
        self._wait_switch(page, "03")
        self._wait_until(lambda: fr.evaluate("window.__WB__.getState().current") == "03", 10, "workbench follows host switch to 03")
        time.sleep(0.4)
        self.assertTrue(page.locator("#wbOverlay").is_visible())
        self.assertEqual(fr.evaluate("window.__hostMsgs"), ["movable-workbench:set-design:03"])
        self.assertEqual(fr.evaluate("document.querySelector('.tab.active .nm').textContent"), "Aurora Lake")
        self.assertIn("03 Aurora Lake", page.locator("#overlaySub").inner_text())
        self.assertEqual(page.locator(".tab.active").get_attribute("data-style"), "03")

        # Workbench's own (hidden) viewer button: switch-design + close after 120 ms, no host echo.
        fr.locator('.tab[data-style="01"]').click()
        self._wait_until(lambda: fr.evaluate("window.__WB__.getState().current") == "01", 10, "workbench design 01")
        time.sleep(0.4)
        fr.evaluate("window.__hostMsgs.length = 0")
        fr.evaluate("document.getElementById('btnViewer').click()")
        page.wait_for_function(
            "() => window.__VIEWER__.getState().overlayOpen === false && window.__VIEWER__.getState().current === '01'",
            timeout=15000,
        )
        self._wait_switch(page, "01")
        time.sleep(0.5)  # let the workbench's delayed 'close' message arrive too
        self.assertTrue(page.locator("#wbOverlay").is_hidden())
        self.assertFalse(self._state(page)["overlayOpen"])
        self.assertEqual(page.locator(".tab.active").get_attribute("data-style"), "01")
        self.assertEqual(page.evaluate("document.activeElement && document.activeElement.id"), "btnOpenWorkbench")
        self.assertEqual(
            fr.evaluate("window.__hostMsgs"),
            [],
            "workbench-driven switch must not be echoed back as set-design",
        )
        self._assert_mode_pixels(page)

        # Mobile: overlay + iframe fill the viewport; embedded workbench has no horizontal overflow.
        self._open_overlay(page)
        page.set_viewport_size({"width": 390, "height": 844})
        time.sleep(0.5)
        fr = self._frame(page, "workbench.html")
        fr.wait_for_function("() => window.__WB__ && window.__WB__.getState() && window.__WB__.getState().current === '01'", timeout=30000)
        time.sleep(0.4)
        self._assert_no_overflow(page)
        overlay = page.locator("#wbOverlay").bounding_box()
        iframe = page.locator("#wbFrame").bounding_box()
        body = page.locator("#overlayBody").bounding_box()
        self.assertAlmostEqual(overlay["x"], 0, delta=1)
        self.assertAlmostEqual(overlay["y"], 0, delta=1)
        self.assertAlmostEqual(overlay["width"], 390, delta=1)
        self.assertAlmostEqual(overlay["height"], 844, delta=1)
        self.assertAlmostEqual(iframe["width"], 390, delta=1.5)
        self.assertAlmostEqual(iframe["y"], body["y"], delta=1.5)
        self.assertAlmostEqual(iframe["y"] + iframe["height"], 844, delta=1.5)
        self.assertAlmostEqual(body["y"] + body["height"], 844, delta=1.5)
        self.assertGreater(iframe["height"], 500, "iframe should fill the overlay body")
        self.assertLessEqual(fr.evaluate("document.documentElement.scrollWidth - window.innerWidth"), 1)
        self.assertEqual(fr.evaluate("getComputedStyle(document.querySelector('.top')).display"), "none")
        self.assertEqual(fr.evaluate("document.querySelectorAll('.tab').length"), 3)
        page.keyboard.press("Escape")
        self._wait_until(lambda: page.locator("#wbOverlay").is_hidden(), 5, "overlay closed after mobile Esc")
        time.sleep(0.25)
        self._assert_no_overflow(page)
        self.assertEqual(self.errors, [])

    def test_forced_2d_fallback_keeps_ui_and_protocol(self) -> None:
        page = self._new_page(init_script=DISABLE_WEBGL_JS)
        self._goto(page, "viewer_stub.html")
        st = self._assert_mode_pixels(page, expect_mode="2d")
        self.assertEqual(st["fallbackReason"], "unavailable")
        self.assertIn("2D 回退", page.locator("#status").inner_text())
        self.assertIn("Sunrise Ridge", page.locator("#status").inner_text())
        self.assertIn("WebGL 不可用", page.locator("#fallbackNote").inner_text())
        self.assertTrue(page.locator("#btnZoomIn").is_disabled())
        self.assertTrue(page.locator("#btnZoomOut").is_disabled())
        self.assertTrue(page.locator("#btnResetView").is_disabled())
        self.assertEqual(page.locator("#zoomOut").inner_text(), "100%")

        # Drag / wheel do nothing in 2D mode.
        box = page.locator("#viewportWrap").bounding_box()
        cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        page.mouse.move(cx, cy)
        page.mouse.down()
        page.mouse.move(cx + 120, cy + 60, steps=4)
        page.mouse.up()
        page.mouse.wheel(0, -500)
        time.sleep(0.3)
        st2 = self._state(page)
        self.assertEqual((st2["yaw"], st2["pitch"], st2["zoom"]), (0, 0, 1))

        # Tabs still switch the texture image.
        self._tab(page, "02")
        self._wait_switch(page, "02")
        self._assert_mode_pixels(page, expect_mode="2d")
        self.assertEqual(page.locator(".tab.active").get_attribute("data-style"), "02")
        self.assertIn("Moon Harbor", page.locator("#status").inner_text())
        self.assertEqual(page.locator("#curName").inner_text(), "Moon Harbor")

        # Overlay + protocol still work in the fallback.
        self._open_overlay(page)
        self._wait_stub_msgs(page, ["movable-workbench:set-design:02"])
        page.locator("#btnReturnViewer").click()
        page.wait_for_function(
            "() => window.__VIEWER__.getState().overlayOpen === false && window.__VIEWER__.getState().current === '03'",
            timeout=10000,
        )
        self._wait_switch(page, "03")
        time.sleep(0.3)
        self.assertTrue(page.locator("#wbOverlay").is_hidden())
        self.assertEqual(page.locator(".tab.active").get_attribute("data-style"), "03")
        self.assertEqual(page.evaluate("document.activeElement && document.activeElement.id"), "btnOpenWorkbench")
        self._assert_mode_pixels(page, expect_mode="2d")
        self.assertEqual(self.errors, [])

    def test_shader_failure_falls_back_to_2d(self) -> None:
        webgl = self._webgl_available()
        page = self._new_page(init_script=SHADER_FAIL_JS)
        self._goto(page, "viewer_stub.html")
        st = self._assert_mode_pixels(page, expect_mode="2d")
        self.assertEqual(st["mode"], "2d")
        if webgl:
            self.assertEqual(st["fallbackReason"], "shader", "patched shader compile should be reported as reason=shader")
        else:
            self.assertIn(st["fallbackReason"], ("unavailable", "context-exception", "context-lost", "shader"))
        self.assertIn("2D 回退", page.locator("#status").inner_text())
        self.assertIn("WebGL", page.locator("#fallbackNote").inner_text())
        # Switching and the overlay still work after a shader compile failure.
        self._tab(page, "02")
        self._wait_switch(page, "02")
        self._assert_mode_pixels(page, expect_mode="2d")
        self._open_overlay(page)
        self._wait_stub_msgs(page, ["movable-workbench:set-design:02"])
        page.keyboard.press("Escape")
        self._wait_until(lambda: page.locator("#wbOverlay").is_hidden(), 5, "overlay closed after Esc")
        time.sleep(0.2)
        self.assertEqual(self._state(page)["current"], "02")
        self.assertEqual(page.evaluate("document.activeElement && document.activeElement.id"), "btnOpenWorkbench")
        self.assertEqual(self.errors, [])

    def test_mobile_390_layout_and_overlay_fill(self) -> None:
        page = self._new_page(viewport={"width": 390, "height": 844})
        self._goto(page, "viewer_stub.html")
        st = self._assert_mode_pixels(page)
        self.assertIn(st["mode"], ("webgl", "2d"))
        self._assert_no_overflow(page)
        self.assertEqual(page.locator(".tab").count(), 3)
        self.assertTrue(page.locator("#btnOpenWorkbench").is_visible())
        self.assertTrue(page.locator("#stagePanel").is_visible())
        self.assertTrue(page.locator("#hintPill").is_visible() if st["mode"] == "webgl" else page.locator("#fallbackNote").is_visible())
        stage = page.locator("#stagePanel").bounding_box()
        self.assertLessEqual(stage["x"] + stage["width"], 390 + 1)
        self.assertGreaterEqual(stage["width"], 340)

        self._open_overlay(page)
        self._wait_stub_msgs(page, ["movable-workbench:set-design:01"])
        self.assertTrue(page.locator("#wbOverlay").is_visible())
        overlay = page.locator("#wbOverlay").bounding_box()
        iframe = page.locator("#wbFrame").bounding_box()
        body = page.locator("#overlayBody").bounding_box()
        self.assertAlmostEqual(overlay["x"], 0, delta=1)
        self.assertAlmostEqual(overlay["y"], 0, delta=1)
        self.assertAlmostEqual(overlay["width"], 390, delta=1)
        self.assertAlmostEqual(overlay["height"], 844, delta=1)
        self.assertAlmostEqual(iframe["x"], 0, delta=1.5)
        self.assertAlmostEqual(iframe["width"], 390, delta=1.5)
        self.assertAlmostEqual(iframe["y"], body["y"], delta=1.5)
        self.assertAlmostEqual(iframe["y"] + iframe["height"], 844, delta=1.5)
        self.assertGreater(iframe["height"], 600, "iframe should fill the remaining available area")
        self.assertLessEqual(
            page.evaluate("(() => { const o = document.getElementById('wbOverlay'); return o.scrollWidth - o.clientWidth; })()"),
            1,
        )
        self._assert_no_overflow(page)
        self.assertTrue(page.locator("#btnReturnViewer").is_visible())
        self.assertTrue(page.locator("#btnCloseOverlay").is_visible())

        page.locator("#btnReturnViewer").click()
        page.wait_for_function(
            "() => window.__VIEWER__.getState().overlayOpen === false && window.__VIEWER__.getState().current === '03'",
            timeout=10000,
        )
        self._wait_switch(page, "03")
        time.sleep(0.3)
        self.assertTrue(page.locator("#wbOverlay").is_hidden())
        self.assertEqual(page.evaluate("document.activeElement && document.activeElement.id"), "btnOpenWorkbench")
        self._assert_no_overflow(page)
        self._assert_mode_pixels(page)
        self.assertEqual(self.errors, [])

    def test_device_pixel_ratio_and_resize(self) -> None:
        page = self._new_page(viewport={"width": 1440, "height": 1000}, dpr=2)
        self._goto(page)
        if self._state(page)["mode"] != "webgl":
            self.skipTest("WebGL is unavailable; the DPR canvas check only applies to the WebGL path")
        # Canvas backing-store resize is driven asynchronously (rAF/ResizeObserver);
        # wait for the real geometry instead of assuming a fixed sleep is enough.
        page.wait_for_function(
            """(dpr) => {
              const c = document.getElementById('gl');
              if (!c) return false;
              const r = c.getBoundingClientRect();
              return r.width > 0 && r.height > 0
                && Math.abs(c.width - r.width * dpr) <= 2
                && Math.abs(c.height - r.height * dpr) <= 2;
            }""",
            arg=2,
            timeout=10000,
        )
        info = page.evaluate(CANVAS_RECT_JS)
        self.assertEqual(info["dpr"], 2)
        self.assertAlmostEqual(info["cw"], info["rw"] * 2, delta=2)
        self.assertAlmostEqual(info["ch"], info["rh"] * 2, delta=2)
        self.assertGreater(info["cw"], 1000)
        self.assertGreater(info["ch"], 500)

        page.set_viewport_size({"width": 1100, "height": 900})
        page.wait_for_function(
            """(dpr) => {
              const c = document.getElementById('gl');
              if (!c) return false;
              const r = c.getBoundingClientRect();
              return r.width > 0 && r.height > 0
                && Math.abs(c.width - r.width * dpr) <= 2
                && Math.abs(c.height - r.height * dpr) <= 2;
            }""",
            arg=2,
            timeout=10000,
        )
        time.sleep(0.2)
        info2 = page.evaluate(CANVAS_RECT_JS)
        self.assertAlmostEqual(info2["cw"], info2["rw"] * 2, delta=2)
        self.assertAlmostEqual(info2["ch"], info2["rh"] * 2, delta=2)
        self.assertLess(info2["cw"], info["cw"], "canvas backing store should follow the resized CSS box")
        self._assert_mode_pixels(page)
        self._assert_no_overflow(page)
        self.assertEqual(self.errors, [])

    def test_xss_names_rendered_as_text(self) -> None:
        page = self._new_page()
        self._goto(page, "xss.html")
        self.assertEqual(page.locator("#viewerTitle").inner_text(), self.XSS_TITLE + "（中性壳面）")
        names = page.locator(".tab .nm").all_inner_texts()
        self.assertEqual(names, [self.XSS_NAME_1, self.XSS_NAME_2, "Normal"])
        self.assertIsNone(page.evaluate("window.__xss === undefined ? null : window.__xss"))
        self.assertEqual(page.locator("img[src='x'], img[onerror]").count(), 0)
        self.assertEqual(page.locator("script").count(), 2)
        self.assertEqual(page.locator("#stageName").inner_text(), self.XSS_NAME_1)
        self.assertEqual(page.locator("#curName").inner_text(), self.XSS_NAME_1)
        self.assertEqual(page.locator("#curName").evaluate("el => el.children.length"), 0)
        self.assertIn("Ridge <img src=x", page.locator("#stageName").inner_text())
        self.assertEqual(page.locator("#texThumb").get_attribute("alt"), "方案 01 " + self.XSS_NAME_1 + " 的 2:1 展开纹理")

        self._tab(page, "02")
        self._wait_switch(page, "02")
        self.assertEqual(page.locator("#stageName").inner_text(), self.XSS_NAME_2)
        self.assertEqual(page.locator("#curName").inner_text(), self.XSS_NAME_2)
        self.assertEqual(page.locator("#curName").evaluate("el => el.children.length"), 0)
        self.assertIsNone(page.evaluate("window.__xss === undefined ? null : window.__xss"))
        self.assertIn(self.XSS_NAME_2, page.locator("#status").inner_text())
        self.assertEqual(page.locator("img[src='x'], img[onerror]").count(), 0)
        self.assertEqual(page.locator("script").count(), 2)
        self._assert_no_overflow(page)

        # Even with hostile names, the overlay protocol works (stub workbench).
        self._open_overlay(page)
        self._wait_stub_msgs(page, ["movable-workbench:set-design:02"])
        page.keyboard.press("Escape")
        self._wait_until(lambda: page.locator("#wbOverlay").is_hidden(), 5, "overlay closed after Esc")
        time.sleep(0.2)
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
