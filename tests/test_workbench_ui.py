"""Optional browser smoke test for the checked-in offline workbench.

Skipped automatically unless Playwright and a Chromium/Chrome binary are
available.  Set ``CHROME_PATH`` to choose a browser explicitly.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO_HTML = ROOT / "examples" / "demo" / "workbench.html"

try:
    from playwright.sync_api import sync_playwright

    PLAYWRIGHT_ERROR = None
except Exception as exc:  # pragma: no cover - optional dependency
    sync_playwright = None
    PLAYWRIGHT_ERROR = str(exc)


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


@unittest.skipUnless(sync_playwright is not None, f"Playwright unavailable: {PLAYWRIGHT_ERROR}")
class WorkbenchBrowserSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._pw = sync_playwright().start()
        executable = _find_browser()
        launch_kwargs: dict = {"headless": True, "args": ["--no-sandbox", "--disable-gpu"]}
        if executable:
            launch_kwargs["executable_path"] = executable
        try:
            cls.browser = cls._pw.chromium.launch(**launch_kwargs)
        except Exception as exc:  # pragma: no cover - browser not installed
            cls._pw.stop()
            raise unittest.SkipTest(f"No usable Chromium/Chrome for Playwright: {exc}")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.browser.close()
        cls._pw.stop()

    def setUp(self) -> None:
        self.page = self.browser.new_page(viewport={"width": 1440, "height": 1000})
        self.errors: list[str] = []
        self.page.on("pageerror", lambda err: self.errors.append(f"pageerror: {err}"))
        self.page.on(
            "console",
            lambda msg: self.errors.append(f"console: {msg.text}") if msg.type == "error" else None,
        )
        self.page.goto(DEMO_HTML.as_uri())
        self.page.wait_for_function(
            "window.__WB__ && window.__WB__.getState() && window.__WB__.getState().layers.length === 3",
            timeout=30000,
        )
        time.sleep(0.5)

    def tearDown(self) -> None:
        self.page.close()
        self.assertEqual(self.errors, [], "browser reported errors")

    def state(self) -> dict:
        return self.page.evaluate("window.__WB__.getState()")

    def test_initial_state_and_controls(self) -> None:
        st = self.state()
        self.assertEqual(st["current"], "01")
        self.assertEqual(st["selectedId"], "01-03")  # topmost layer, z=2
        self.assertEqual(st["compareMode"], False)
        self.assertEqual(len(st["layers"]), 3)
        self.assertTrue(all(layer["visible"] for layer in st["layers"]))
        self.assertEqual(self.page.locator(".tab").count(), 3)
        self.assertEqual(self.page.locator(".layerRow").count(), 3)
        self.assertEqual(self.page.locator(".tab.active .nm").inner_text(), "Sunrise Ridge")
        # The demo now ships a neutral 3D host: the standalone workbench exposes
        # its viewer button and links to viewer.html.
        self.assertTrue(self.page.locator("#btnViewer").is_visible())
        self.assertIn("三维查看器", self.page.locator("#btnViewer").inner_text())
        self.assertTrue(self.page.locator("#demoNote").is_visible())
        self.assertIn("合成示例", self.page.locator("#demoNote").inner_text())
        self.assertIn("Sunrise Ridge", self.page.locator("#badge").inner_text())
        # No horizontal overflow at desktop viewport.
        overflow = self.page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        self.assertLessEqual(overflow, 1)

    def test_switch_designs_and_single_layer_visibility(self) -> None:
        for sid, name, top_id in [("02", "Moon Harbor", "02-03"), ("03", "Aurora Lake", "03-03"), ("01", "Sunrise Ridge", "01-03")]:
            self.page.locator(f'.tab[data-style="{sid}"]').click()
            self.page.wait_for_function(f"window.__WB__.getState().current === '{sid}'")
            time.sleep(0.35)
            st = self.state()
            self.assertEqual(st["current"], sid)
            self.assertEqual(st["selectedId"], top_id)
            self.assertEqual(len(st["layers"]), 3)
            self.assertEqual(self.page.locator(".tab.active .nm").inner_text(), name)
            self.assertIn(name, self.page.locator("#badge").inner_text())
        # Toggle the eye of the selected top layer off and on again.
        selected = self.state()["selectedId"]
        self.page.locator(f'.eye[data-eye="{selected}"]').click()
        time.sleep(0.2)
        vis = {l["id"]: l["visible"] for l in self.state()["layers"]}
        self.assertFalse(vis[selected])
        self.assertTrue(all(vis[k] for k in vis if k != selected))
        self.page.locator(f'.eye[data-eye="{selected}"]').click()
        time.sleep(0.2)
        vis = {l["id"]: l["visible"] for l in self.state()["layers"]}
        self.assertTrue(all(vis.values()))

    def test_toggle_all_compare_drag_scale_rotate(self) -> None:
        # Hide all / show all.
        self.page.locator("#btnToggleAll").click()
        time.sleep(0.2)
        self.assertTrue(all(not l["visible"] for l in self.state()["layers"]))
        self.assertEqual(self.page.locator("#btnToggleAll").inner_text(), "显示全部元素")
        self.page.locator("#btnToggleAll").click()
        time.sleep(0.2)
        self.assertTrue(all(l["visible"] for l in self.state()["layers"]))
        self.assertEqual(self.page.locator("#btnToggleAll").inner_text(), "隐藏全部元素")

        # Original compare mode.
        self.page.locator("#btnCompare").click()
        time.sleep(0.2)
        self.assertTrue(self.state()["compareMode"])
        self.assertEqual(self.page.locator("#btnCompare").get_attribute("aria-pressed"), "true")
        self.page.locator("#btnCompare").click()
        time.sleep(0.2)
        self.assertFalse(self.state()["compareMode"])

        # Drag the selected top layer by a known pixel delta on the stage.
        before = next(l for l in self.state()["layers"] if l["id"] == self.state()["selectedId"])
        box = self.page.locator("#stage").bounding_box()
        self.assertIsNotNone(box)
        cx = box["x"] + before["x"] * box["width"]
        cy = box["y"] + before["y"] * box["height"]
        self.page.mouse.move(cx, cy)
        self.page.mouse.down()
        self.page.mouse.move(cx - 40, cy + 22, steps=6)
        self.page.mouse.up()
        time.sleep(0.3)
        after = next(l for l in self.state()["layers"] if l["id"] == self.state()["selectedId"])
        self.assertLess(after["x"], before["x"])
        self.assertGreater(after["y"], before["y"])
        self.assertAlmostEqual(
            after["x"] - before["x"], -40.0 / box["width"], delta=0.02
        )

        # Scale, rotate, reset.
        self._set_range("#scaleRange", "1.5")
        self._set_range("#rotRange", "20")
        time.sleep(0.2)
        st = next(l for l in self.state()["layers"] if l["id"] == self.state()["selectedId"])
        self.assertAlmostEqual(st["scale"], 1.5, places=2)
        self.assertAlmostEqual(st["rot"], 20.0, places=1)
        self.page.locator("#btnResetDesign").click()
        time.sleep(0.2)
        reset = next(l for l in self.state()["layers"] if l["id"] == self.state()["selectedId"])
        self.assertAlmostEqual(reset["scale"], 1.0, places=2)
        self.assertAlmostEqual(reset["rot"], 0.0, places=1)

    def test_export_png_and_layout_roundtrip(self) -> None:
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = Path(tmp)
            with self.page.expect_download(timeout=30000) as dl:
                self.page.locator("#btnExportPng").click()
            export = dl.value
            self.assertEqual(export.suggested_filename, "01_Sunrise Ridge_可动合成_2000x1600.png")
            exported = tmpdir / "export.png"
            export.save_as(str(exported))
            with Image.open(exported) as im:
                self.assertEqual(im.size, (2000, 1600))
                self.assertEqual(im.mode, "RGBA")
                self.assertEqual(im.getchannel("A").getextrema(), (255, 255))

            # Move the top layer so the saved layout differs from defaults.
            st = self.state()
            top = next(l for l in st["layers"] if l["id"] == st["selectedId"])
            self._set_range("#scaleRange", "1.25")
            time.sleep(0.2)
            with self.page.expect_download(timeout=30000) as dl2:
                self.page.locator("#btnSaveLayout").click()
            layout_path = tmpdir / "layout.json"
            dl2.value.save_as(str(layout_path))
            layout = json.loads(layout_path.read_text(encoding="utf-8"))
            self.assertEqual(layout["currentDesign"], "01")
            self.assertEqual(sorted(layout["layouts"]), ["01", "02", "03"])
            self.assertEqual(sum(len(v) for v in layout["layouts"].values()), 9)
            saved = next(l for l in layout["layouts"]["01"] if l["id"] == top["id"])
            self.assertAlmostEqual(saved["scale"], 1.25, places=2)

            # Load a modified layout and check it is applied.
            layout["layouts"]["02"][0]["x"] = 0.4
            layout["layouts"]["02"][0]["y"] = 0.45
            layout["layouts"]["02"][0]["visible"] = False
            layout["currentDesign"] = "02"
            modified = tmpdir / "modified.json"
            modified.write_text(json.dumps(layout), encoding="utf-8")
            self.page.locator("#fileLayout").set_input_files(str(modified))
            self.page.wait_for_function("window.__WB__.getState().current === '02'")
            time.sleep(0.4)
            st2 = self.state()
            first = st2["layers"][0]
            self.assertAlmostEqual(first["x"], 0.4, places=4)
            self.assertAlmostEqual(first["y"], 0.45, places=4)
            self.assertFalse(first["visible"])

    def test_mobile_viewport_has_no_horizontal_overflow(self) -> None:
        page = self.browser.new_page(viewport={"width": 390, "height": 844})
        try:
            page.goto(DEMO_HTML.as_uri())
            page.wait_for_function(
                "window.__WB__ && window.__WB__.getState() && window.__WB__.getState().layers.length === 3",
                timeout=30000,
            )
            time.sleep(0.4)
            overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            self.assertLessEqual(overflow, 1)
            self.assertTrue(page.locator("#stage").is_visible())
            self.assertEqual(page.locator(".tab").count(), 3)
        finally:
            page.close()

    def _set_range(self, selector: str, value: str) -> None:
        self.page.locator(selector).evaluate(
            "(el, v) => { el.value = v; el.dispatchEvent(new Event('input', {bubbles: true})); }",
            value,
        )


if __name__ == "__main__":
    unittest.main()
