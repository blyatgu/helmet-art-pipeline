"""Unit tests for the offline neutral-shell viewer builder.

Run with::

    python -m unittest tests.test_viewer_unit -v

The optional browser/protocol tests live in ``tests/test_viewer_ui.py`` and are
skipped automatically when Playwright or Chrome is unavailable.
"""

from __future__ import annotations

import base64
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from PIL import Image, ImageDraw  # noqa: E402

from helmet_art.viewer import build_viewer  # noqa: E402

LICENSE_PATH = ROOT / "LICENSE"
DEFAULT_HEADING = "可动要素 3D 预览（中性壳面）"
BADGE_TEXT = "合成示例 · 中性壳面预览（非真实头盔几何）"
HINT_TEXT = "拖动旋转 · 滚轮缩放"

# (top colour, bottom colour, centre-seam colour) -- warm seam so the shell's
# front-centre pixel can be asserted against the equirectangular u=0.5 column.
PALETTE_A = ((28, 62, 80), (222, 170, 102), (245, 190, 90))
PALETTE_B = ((20, 36, 74), (110, 70, 120), (250, 130, 90))
PALETTE_C = ((16, 80, 70), (190, 160, 90), (250, 170, 95))


def make_texture(path: str | Path, *, palette=PALETTE_A, size=(800, 400)) -> Path:
    """Draw a deterministic synthetic equirectangular rollout with a centre seam."""
    path = Path(path)
    w, h = size
    top, bottom, seam = palette
    im = Image.new("RGB", (w, h), top)
    draw = ImageDraw.Draw(im)
    for y in range(h):
        t = y / max(1, h - 1)
        col = tuple(int(round(top[i] * (1 - t) + bottom[i] * t)) for i in range(3))
        draw.line([(0, y), (w, y)], fill=col)
    # Different content on the left/right halves so rotating reveals new artwork.
    draw.rectangle([int(w * 0.06), int(h * 0.18), int(w * 0.30), int(h * 0.46)], fill=(250, 244, 226))
    draw.rectangle([int(w * 0.70), int(h * 0.18), int(w * 0.94), int(h * 0.46)], fill=(250, 244, 226))
    draw.rectangle([int(w * 0.42), int(h * 0.60), int(w * 0.58), int(h * 0.80)], fill=(18, 44, 56))
    # Bright vertical stripe exactly at x = W/2 == u 0.5 (the front centre seam).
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


def decode_data_uri(uri: str) -> bytes:
    prefix = "data:image/jpeg;base64,"
    assert uri.startswith(prefix), uri[:40]
    return base64.b64decode(uri[len(prefix):])


def license_text_for_embedding() -> str:
    return LICENSE_PATH.read_text(encoding="utf-8").strip().replace("--", "- -")


class ViewerBuildTests(unittest.TestCase):
    def _designs(self, tmp: Path) -> list[dict]:
        t1 = make_texture(tmp / "tex" / "01.png", palette=PALETTE_A, size=(800, 400))
        t2 = make_texture(tmp / "tex" / "02.png", palette=PALETTE_B, size=(1600, 800))
        t3 = make_texture(tmp / "tex" / "03.png", palette=PALETTE_C, size=(800, 400))
        # Exercise path, raw bytes and str inputs; 02 is >1400 wide so it is downscaled.
        return [
            {"id": "01", "name": "Sunrise Ridge", "texture": t1},
            {"id": "02", "name": "Moon Harbor", "texture": t2.read_bytes()},
            {"id": "03", "name": "Aurora Lake", "texture": str(t3)},
        ]

    def _assert_self_contained(self, html: str) -> None:
        for needle in ("http://", "https://", "//cdn", "//unpkg", "//fonts."):
            self.assertNotIn(needle, html)
        self.assertIsNone(re.search(r"<script[^>]*\bsrc\s*=", html, re.I), "external script")
        self.assertIsNone(re.search(r"<link\b", html, re.I), "external stylesheet/link")
        self.assertNotIn("@import", html)
        self.assertIsNone(re.search(r"url\(\s*['\"]?\s*(?:https?:)?//", html, re.I), "external CSS url()")
        self.assertIsNone(
            re.search(r"(?:src|href)\s*=\s*['\"]\s*(?:https?:)?//", html, re.I),
            "external src/href",
        )
        # The iframe src is assigned from the embedded data at runtime; no static URL.
        self.assertNotIn("<iframe id=\"wbFrame\" title=\"可动要素工作台（嵌入模式）\" allow=\"clipboard-write\" src", html)
        for token in ("__VIEWER_HEADING__", "/*__VIEWER_CSS__*/", "/*__VIEWER_DATA__*/", "/*__VIEWER_JS__*/"):
            self.assertNotIn(token, html)

    def test_build_embeds_three_textures_and_full_license(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = Path(tmp)
            out = tmpdir / "nested" / "site" / "viewer.html"
            info = build_viewer(self._designs(tmpdir), out)

            self.assertTrue(out.is_file())
            html = out.read_text(encoding="utf-8")
            self.assertEqual(info["output"], str(out))
            self.assertEqual(info["bytes"], out.stat().st_size)
            self.assertEqual(info["bytes"], len(html.encode("utf-8")))
            self.assertEqual(info["designs"], 3)
            self.assertEqual(info["title"], DEFAULT_HEADING)
            self.assertEqual(info["workbench_href"], "workbench.html")
            self.assertTrue(info["license_embedded"])
            self.assertEqual(info["warnings"], [])
            self.assertEqual([i["id"] for i in info["items"]], ["01", "02", "03"])
            self.assertEqual(info["texture_bytes"], sum(i["texture_bytes"] for i in info["items"]))
            self.assertLess(info["bytes"], 6 * 1024 * 1024)

            # --- header / license -------------------------------------------------
            self.assertTrue(html.startswith("<!doctype html>"))
            after_doctype = html[len("<!doctype html>"):]
            self.assertTrue(after_doctype.lstrip().startswith("<!--"), "license comment must follow doctype")
            html_tag_index = html.index("<html")
            head = html[:html_tag_index]
            full_license = license_text_for_embedding()
            self.assertIn("MIT + NO CLAUDE License (MITNC-1.0)", head)
            self.assertIn("Copyright (c) 2026 blyatgu", head)
            self.assertIn("NO CLAUDE EXCLUSION", head)
            self.assertIn("SPDX-License-Identifier: LicenseRef-MITNC-1.0", head)
            self.assertIn(full_license, html, "full LICENSE text must be embedded verbatim")
            self.assertLess(head.index("MIT + NO CLAUDE License"), html_tag_index)

            # --- required UI strings ---------------------------------------------
            for text in (
                DEFAULT_HEADING,
                BADGE_TEXT,
                "打开可动要素工作台",
                "返回三维查看器",
                HINT_TEXT,
                "MITNC-1.0",
                "source-available",
                "非 OSI",
                "仓库根",
                "中性壳面",
                "WebGL",
                "2D",
            ):
                self.assertIn(text, html, f"missing UI text: {text}")
            self.assertIn('id="btnOpenWorkbench"', html)
            self.assertIn('id="btnReturnViewer"', html)
            self.assertIn('id="wbOverlay"', html)
            self.assertIn('id="wbFrame"', html)
            self.assertIn('id="fallbackImg"', html)
            self.assertIn('id="designTabs"', html)

            # --- protocol strings present in the inline script --------------------
            for message in (
                "movable-workbench:set-design",
                "movable-workbench:request-return",
                "movable-workbench:switch-design",
                "movable-workbench:close",
            ):
                self.assertIn(message, html)

            # --- embedded data + textures ----------------------------------------
            self._assert_self_contained(html)
            self.assertEqual(html.count("<script"), 2)
            self.assertEqual(html.count("</script>"), 2)
            self.assertEqual(html.count("data:image/jpeg;base64,"), 3)
            data = extract_viewer_data(html)
            self.assertEqual(data["app"], "helmet-art-viewer")
            self.assertEqual(data["title"], DEFAULT_HEADING)
            self.assertEqual(data["workbenchHref"], "workbench.html")
            self.assertEqual(data["license"], "LicenseRef-MITNC-1.0")
            self.assertEqual([d["id"] for d in data["designs"]], ["01", "02", "03"])
            self.assertEqual(
                [d["name"] for d in data["designs"]],
                ["Sunrise Ridge", "Moon Harbor", "Aurora Lake"],
            )
            expected_sizes = [(800, 400), (1400, 700), (800, 400)]
            for index, (design, (w, h)) in enumerate(zip(data["designs"], expected_sizes)):
                raw = decode_data_uri(design["texture"])
                self.assertEqual(design["width"], w)
                self.assertEqual(design["height"], h)
                with Image.open(io.BytesIO(raw)) as im:
                    self.assertEqual(im.format, "JPEG")
                    self.assertEqual(im.mode, "RGB")
                    self.assertEqual(im.size, (w, h))
                    # Centre column still carries the warm seam after JPEG encoding.
                    centre = im.getpixel((w // 2, h // 2))
                    self.assertGreater(centre[0], 190)
                    self.assertGreater(centre[0] - centre[2], 60)
                self.assertEqual(len(raw), info["items"][index]["texture_bytes"])
                self.assertEqual(info["items"][index]["source_size"], [[800, 400], [1600, 800], [800, 400]][index])
                self.assertTrue(design["texture"].startswith("data:image/jpeg;base64,"))
            self.assertEqual(info["items"][1]["width"], 1400)
            self.assertEqual(info["items"][1]["height"], 700)
            self.assertAlmostEqual(info["items"][1]["aspect"], 2.0, places=3)
            # Raw template text is inlined rather than referenced.
            self.assertIn("font:", html)
            self.assertIn("function openWorkbench", html)

    def test_custom_title_href_escaping_and_script_safety(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = Path(tmp)
            t1 = make_texture(tmpdir / "a.png", palette=PALETTE_A)
            t2 = make_texture(tmpdir / "b.png", palette=PALETTE_B)
            t3 = make_texture(tmpdir / "c.png", palette=PALETTE_C)
            evil_name = 'Ridge <img src=x onerror="window.__xss=1"> & "Q"'
            evil_close = "</script><script>window.__xss=2</script>"
            tricky = "line\u2028sep\u2029q\\b's\"d"
            title = '预览 <b>测试</b> & "x"'
            href = 'nested/workbench.html?v=2&theme="paper"'
            out = tmpdir / "viewer.html"
            info = build_viewer(
                [
                    {"id": "01", "name": evil_name, "texture": t1},
                    {"id": "02", "name": evil_close, "texture": t2},
                    {"id": "03", "name": tricky, "texture": t3},
                ],
                out,
                workbench_href=href,
                title=title,
            )
            html = out.read_text(encoding="utf-8")
            expected_heading = title + "（中性壳面）"
            self.assertEqual(info["title"], expected_heading)
            data = extract_viewer_data(html)
            self.assertEqual(data["title"], expected_heading)
            self.assertEqual(data["workbenchHref"], href)
            self.assertEqual([d["name"] for d in data["designs"]], [evil_name, evil_close, tricky])

            # HTML-escaped title in <title>/<h1>; no raw markup injected.
            self.assertIn("&lt;b&gt;测试&lt;/b&gt;", html)
            self.assertNotIn("<b>测试</b>", html)
            self.assertNotIn("<img src=x", html)
            self.assertNotIn("<script>window.__xss", html)
            self.assertNotIn("</script><script>", html)
            # Only the two legitimate script blocks survive.
            self.assertEqual(html.count("<script"), 2)
            self.assertEqual(html.count("</script>"), 2)
            # U+2028/U+2029 are escaped inside the inline JSON (valid in JS strings).
            self.assertNotIn("\u2028", html)
            self.assertNotIn("\u2029", html)
            self.assertIn("\\u2028", html)
            self._assert_self_contained(html)

            # A title that already mentions 中性壳面 is not suffixed twice.
            out2 = tmpdir / "suffixed.html"
            info2 = build_viewer(
                [{"id": "01", "name": "One", "texture": t1}],
                out2,
                title="我的预览（中性壳面）",
            )
            self.assertEqual(info2["title"], "我的预览（中性壳面）")
            self.assertEqual(extract_viewer_data(out2.read_text(encoding="utf-8"))["title"], "我的预览（中性壳面）")
            self.assertIn("我的预览（中性壳面）", out2.read_text(encoding="utf-8"))

            out3 = tmpdir / "plain.html"
            info3 = build_viewer(
                [{"id": "01", "name": "One", "texture": t1}],
                out3,
                title="自定义预览",
            )
            self.assertEqual(info3["title"], "自定义预览（中性壳面）")

    def test_invalid_inputs_fail_clearly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = Path(tmp)
            tex = make_texture(tmpdir / "ok.png")
            out = tmpdir / "out.html"
            good = [{"id": "01", "name": "One", "texture": tex}]

            with self.assertRaises(ValueError) as ctx:
                build_viewer([], out)
            self.assertIn("at least one", str(ctx.exception))

            with self.assertRaises(TypeError):
                build_viewer({"id": "01", "name": "One", "texture": tex}, out)  # type: ignore[arg-type]

            with self.assertRaises(ValueError) as ctx:
                build_viewer([{"name": "No id", "texture": tex}], out)
            self.assertIn("id", str(ctx.exception))

            with self.assertRaises(ValueError) as ctx:
                build_viewer([{"id": "01", "name": "No texture"}], out)
            self.assertIn("texture", str(ctx.exception))

            with self.assertRaises(ValueError) as ctx:
                build_viewer([{"id": "  ", "name": "Blank", "texture": tex}], out)
            self.assertIn("empty", str(ctx.exception))

            with self.assertRaises(ValueError) as ctx:
                build_viewer(good + [{"id": "01", "name": "Dup", "texture": tex}], out)
            self.assertIn("duplicate", str(ctx.exception))

            missing = tmpdir / "missing.png"
            with self.assertRaises(FileNotFoundError) as ctx:
                build_viewer([{"id": "01", "name": "One", "texture": missing}], out)
            self.assertIn("design 01", str(ctx.exception))
            self.assertIn("missing.png", str(ctx.exception))

            with self.assertRaises(ValueError) as ctx:
                build_viewer([{"id": "01", "name": "One", "texture": b"not an image at all"}], out)
            self.assertIn("not a readable image", str(ctx.exception))

            with self.assertRaises(ValueError) as ctx:
                build_viewer([{"id": "01", "name": "One", "texture": b""}], out)
            self.assertIn("empty", str(ctx.exception))

            with self.assertRaises(TypeError) as ctx:
                build_viewer([{"id": "01", "name": "One", "texture": 123}], out)
            self.assertIn("path or bytes", str(ctx.exception))

            self.assertFalse(out.exists(), "failed builds must not leave a partial output")

    def test_non_two_to_one_texture_warns_but_still_builds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = Path(tmp)
            squareish = make_texture(tmpdir / "tall.png", palette=PALETTE_A, size=(900, 600))
            out = tmpdir / "viewer.html"
            info = build_viewer(
                [{"id": "01", "name": "Tall One", "texture": squareish}],
                out,
                workbench_href="wb.html",
            )
            self.assertTrue(out.is_file())
            self.assertEqual(info["designs"], 1)
            self.assertEqual(len(info["warnings"]), 1)
            self.assertIn("not 2:1", info["warnings"][0])
            self.assertIn("design 01", info["warnings"][0])
            self.assertAlmostEqual(info["items"][0]["aspect"], 1.5, places=3)
            self.assertEqual(info["workbench_href"], "wb.html")
            self.assertIn("not 2:1", info["warnings"][0])
            data = extract_viewer_data(out.read_text(encoding="utf-8"))
            self.assertEqual(data["workbenchHref"], "wb.html")
            self.assertEqual(len(data["designs"]), 1)
            with Image.open(io.BytesIO(decode_data_uri(data["designs"][0]["texture"]))) as im:
                self.assertEqual(im.size, (900, 600))

    def test_checked_in_template_assets_exist_and_are_plain_text(self) -> None:
        host = ROOT / "web" / "viewer_host"
        for name in ("template.html", "app.css", "app.js"):
            path = host / name
            self.assertTrue(path.is_file(), f"missing viewer host asset: {path}")
        js = (host / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("</script", js.lower())
        self.assertNotIn("http://", js)
        self.assertNotIn("https://", js)
        self.assertNotIn("http://", (host / "app.css").read_text(encoding="utf-8"))
        self.assertNotIn("https://", (host / "app.css").read_text(encoding="utf-8"))
        # No external libraries / frameworks in the host source.
        self.assertTrue(host.is_dir())


if __name__ == "__main__":
    unittest.main()
