from __future__ import annotations

import json
import re
import hashlib
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from test_movable import make_case  # noqa: E402

from helmet_art.movable import build_movable_assets  # noqa: E402
from helmet_art.workbench import build_workbench  # noqa: E402


def extract_wb_data(html: str) -> dict:
    marker = "window.__WB_DATA__ = "
    start = html.index(marker) + len(marker)
    end = html.index(";\n", start)
    return json.loads(html[start:end].replace("<\\/", "</"))


class WorkbenchBuildTests(unittest.TestCase):
    def test_demo_default_output_isolation_and_guards(self) -> None:
        spec = importlib.util.spec_from_file_location("build_demo_output_safety", ROOT / "examples" / "build_demo.py")
        self.assertIsNotNone(spec and spec.loader)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        canonical = (ROOT / "examples" / "demo").resolve()
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            # No --out: real-SD builds the canonical demo; no-weight fallback goes
            # to an isolated, gitignored directory instead of overwriting it.
            self.assertEqual(mod.resolve_output_dir(None, use_sd=False, home=home), (home / "out" / "demo_harmonic").resolve())
            self.assertEqual(mod.resolve_output_dir(None, use_sd=True, home=home), (home / "demo").resolve())
            self.assertNotEqual(mod.resolve_output_dir(None, use_sd=False, home=home), mod.resolve_output_dir(None, use_sd=True, home=home))
            custom = Path(td) / "custom"
            self.assertEqual(mod.resolve_output_dir(str(custom), use_sd=False, home=home), custom.resolve())
            # Explicitly targeting the checked-in demo with the fallback is refused,
            # including when a relocated HELMET_DEMO_HOME is in effect.
            with self.assertRaises(SystemExit):
                mod.resolve_output_dir(str(canonical), use_sd=False, home=home)
            self.assertEqual(mod.resolve_output_dir(str(canonical), use_sd=True, home=home).resolve(), canonical)

    def test_harmonic_no_out_default_isolated_and_canonical_demo_untouched(self) -> None:
        canonical = ROOT / "examples" / "demo"
        wb_before = hashlib.sha256((canonical / "workbench.html").read_bytes()).hexdigest()
        idx_before = hashlib.sha256((canonical / "index.html").read_bytes()).hexdigest()
        docs_before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT / "docs" / "assets").glob("demo-*.jpg")}
        with tempfile.TemporaryDirectory() as td:
            env = {k: v for k, v in os.environ.items() if not k.startswith("HELMET_")}
            env.update({"HELMET_DEMO_HOME": td, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"})
            # Explicitly targeting the checked-in demo with the fallback fails fast.
            refused = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(ROOT / "examples" / "build_demo.py"), "--inpaint", "harmonic", "--out", str(canonical)],
                cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40,
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn("refusing to overwrite the checked-in real-SD demo", refused.stderr + refused.stdout)
            # No --out + harmonic (README quick-start path) uses the isolated default.
            proc = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(ROOT / "examples" / "build_demo.py"), "--inpaint", "harmonic"],
                cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
            )
            self.assertEqual(proc.returncode, 0, (proc.stdout[-1000:] + proc.stderr[-1000:]))
            out = Path(td) / "out" / "demo_harmonic"
            self.assertTrue((out / "workbench.html").is_file(), proc.stdout[-800:])
            self.assertFalse((Path(td) / "demo").exists())
            wb = (out / "workbench.html").read_text(encoding="utf-8")
            self.assertIn("CPU 调和扩散回退（非 SD）", wb)
            self.assertNotIn("底图由本地 SD 1.5 局部补全", wb)
            rep = json.loads((out / "pipeline_report.json").read_text(encoding="utf-8"))
            self.assertEqual(rep["stages"]["04_inpaint"]["provider"], "harmonic_diffusion")
            self.assertIn("not an SD/LaMa model output", rep["fixture_note"])
        # Checked-in real-SD demo, docs previews and generated assets are untouched.
        self.assertEqual(hashlib.sha256((canonical / "workbench.html").read_bytes()).hexdigest(), wb_before)
        self.assertEqual(hashlib.sha256((canonical / "index.html").read_bytes()).hexdigest(), idx_before)
        docs_after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT / "docs" / "assets").glob("demo-*.jpg")}
        self.assertEqual(docs_after, docs_before)

    def test_build_from_custom_assets(self) -> None:
        design, _, _ = make_case()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            manifest, _ = build_movable_assets([design], out / "assets", canvas=(240, 180))
            info = build_workbench(out / "assets" / "data" / "manifest.json", out / "workbench.html", demo=True)
            html = (out / "workbench.html").read_text(encoding="utf-8")
            self.assertTrue(html.startswith("<!doctype html>"))
            self.assertIn('id="stage"', html)
            self.assertNotIn("/*__APP_CSS__*/", html)
            self.assertNotIn("/*__APP_JS__*/", html)
            self.assertIn("MIT + NO CLAUDE License (MITNC-1.0)", html)
            self.assertIn("Copyright (c) 2026 blyatgu", html)
            # Default demo badge is provider-neutral; generator callers must
            # pass demo_note matching the real base-image provider.
            self.assertIn("合成示例 · 程序化绘制", html)
            self.assertNotIn("底图非" + " AI 补全", html)
            self.assertEqual(info["designs"], 1)
            self.assertEqual(info["layers"], 2)
            wb = extract_wb_data(html)
            self.assertEqual(wb["canvas"], [240, 180])
            self.assertTrue(wb["demo"])
            self.assertEqual(wb["demoNote"], "合成示例 · 程序化绘制")
            self.assertEqual(len(wb["designs"]), 1)
            d = wb["designs"][0]
            self.assertEqual(d["name"], "Test Scene")
            self.assertTrue(d["baseSrc"].startswith("data:image/png;base64,"))
            self.assertTrue(d["origSrc"].startswith("data:image/jpeg;base64,"))
            self.assertEqual([l["title"] for l in d["layers"]], ["Orange Orb", "Blue Block"])
            self.assertEqual([l["z"] for l in d["layers"]], [0, 1])
            for layer in d["layers"]:
                self.assertTrue(layer["src"].startswith("data:image/png;base64,"))
                self.assertTrue(layer["thumb"].startswith("data:image/png;base64,"))
            # No external resources in a built demo (all images are data URIs).
            self.assertIsNone(re.search(r'(?:src|href)=["\']https?://', html))

    def test_missing_original_fails_clearly(self) -> None:
        design, _, _ = make_case()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            build_movable_assets([design], out / "assets", canvas=(240, 180), write_original=False)
            with self.assertRaises(ValueError) as ctx:
                build_workbench(out / "assets" / "data" / "manifest.json", out / "wb.html")
            self.assertIn("original_file", str(ctx.exception))


class CheckedInDemoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.demo = ROOT / "examples" / "demo"

    def test_demo_files_exist(self) -> None:
        for rel in [
            "workbench.html",
            "viewer.html",
            "index.html",
            "LICENSE",
            "pipeline_report.json",
            "release_report.json",
            "assets/data/manifest.json",
            "assets/data/quality.json",
            "assets/preview/transparent_layers_overview.jpg",
            "seam/compare.jpg",
            "seam/metrics.json",
            "preview/demo_overview.jpg",
            "preview/inpaint_overview.jpg",
            "preview/atlas_overview.jpg",
            "preview/masters_overview.jpg",
        ]:
            self.assertTrue((self.demo / rel).is_file(), rel)

    def test_demo_manifest_quality_and_constraints(self) -> None:
        manifest = json.loads((self.demo / "assets/data/manifest.json").read_text(encoding="utf-8"))
        quality = json.loads((self.demo / "assets/data/quality.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["canvas"], [2000, 1600])
        self.assertEqual(len(manifest["designs"]), 3)
        self.assertEqual([d["id"] for d in manifest["designs"]], ["01", "02", "03"])
        total_layers = 0
        for d in manifest["designs"]:
            self.assertEqual(len(d["layers"]), 3)
            total_layers += len(d["layers"])
            q = quality["designs"][d["id"]]
            self.assertEqual(q["changed_outside_edit_px"], 0)
            self.assertEqual(q["reconstruction_at_default"]["outside_union_vs_base_changed"], 0)
            self.assertEqual(q["reconstruction_at_default"]["opaque_px_changed_vs_orig"], 0)
            self.assertEqual(q["changed_outside_edit_px"], 0)
            self.assertEqual(len(q["element_masks"]), 3)
            for layer in d["layers"]:
                self.assertTrue((self.demo / "assets" / layer["file"]).is_file())
                self.assertTrue((self.demo / "assets" / d["mask_files"][layer["id"]]).is_file())
                self.assertEqual(layer["default"]["scale"], 1.0)
                self.assertAlmostEqual(layer["default"]["x"], layer["center_norm"][0], places=8)
        self.assertEqual(total_layers, 9)
        # All alpha layers carry transparency and solid interiors.
        from PIL import Image
        import numpy as np

        for d in manifest["designs"]:
            for layer in d["layers"]:
                with Image.open(self.demo / "assets" / layer["file"]) as im:
                    self.assertEqual(im.mode, "RGBA")
                    self.assertEqual(im.size, tuple(layer["size_px"]))
                    a = np.asarray(im)[..., 3]
                    self.assertTrue(np.any(a == 0))
                    self.assertTrue(np.any(a == 255))

    def test_demo_workbench_embeds_three_designs(self) -> None:
        html_path = self.demo / "workbench.html"
        html = html_path.read_text(encoding="utf-8")
        self.assertLess(html_path.stat().st_size, 8 * 1024 * 1024)
        wb = extract_wb_data(html)
        self.assertEqual(wb["canvas"], [2000, 1600])
        self.assertEqual(len(wb["designs"]), 3)
        self.assertEqual([d["id"] for d in wb["designs"]], ["01", "02", "03"])
        self.assertEqual(sum(len(d["layers"]) for d in wb["designs"]), 9)
        self.assertEqual(wb["viewerHref"], "viewer.html")
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertNotIn("五款", html)
        # Standalone copies must carry the copyright/permission/exclusion notice.
        self.assertIn("MIT + NO CLAUDE License (MITNC-1.0)", html)
        self.assertIn("NO CLAUDE EXCLUSION", html)
        self.assertIn("Copyright (c) 2026 blyatgu", html)
        self.assertIn("合成示例 · 程序化绘制 · 底图由本地 SD 1.5 局部补全", html)
        self.assertNotIn("底图非" + " AI 补全", html)
        self.assertEqual(wb["demoNote"], "合成示例 · 程序化绘制 · 底图由本地 SD 1.5 局部补全")
        # Checked-in demo bases are produced by the real local SD 1.5 Inpainting
        # route (weights external, public neutral demo prompts); the harmonic
        # fallback is only for no-weight rebuilds such as CI.
        pipe = json.loads((self.demo / "pipeline_report.json").read_text(encoding="utf-8"))
        stage = pipe["stages"]["04_inpaint"]
        self.assertEqual(stage["provider"], "sd15-inpaint")
        self.assertEqual(stage["total_changed_outside_edit_px"], 0)
        for sid in ("01", "02", "03"):
            rec = stage["designs"][sid]
            self.assertEqual(rec["backend"], "sd15-inpaint")
            self.assertEqual(rec["provider"], "sd15-inpaint")
            self.assertEqual(rec["changed_outside_edit_px"], 0)
            self.assertEqual(rec["prompt_file"], "examples/demo_prompts.json")
            self.assertTrue(rec.get("prompt_sha256"))
            self.assertEqual(rec["width"], 1024)
            self.assertEqual(rec["height"], 816)
            self.assertEqual(rec["steps"], 32)
        prompts = json.loads((ROOT / "examples" / "demo_prompts.json").read_text(encoding="utf-8"))
        self.assertEqual(prompts["schema"], "helmet-demo-prompts/1")
        self.assertEqual(set(prompts["prompts"]), {"01", "02", "03"})
        self.assertEqual(set(prompts["neg"]), {"01", "02", "03"})
        self.assertIn("NOT the private project", prompts["note"])
        # Checked-in user-visible text, report, manifest notes and badge must all
        # agree with the actual provider (real local SD 1.5 Inpainting), never
        # the old misleading classical/non-AI wording checked below.
        self.assertIn("sd15-inpaint", pipe["fixture_note"])
        self.assertIn("Stable Diffusion 1.5 Inpainting", pipe["fixture_note"])
        self.assertNotIn("not SD/" + "LaMa", pipe["fixture_note"])
        index = (self.demo / "index.html").read_text(encoding="utf-8")
        for false_claim in ("不是 SD/LaMa " + "模型输出", "经典调和" + "扩散算法", "底图非" + " AI 补全"):
            self.assertNotIn(false_claim, index, f"index.html still contains stale claim: {false_claim}")
            self.assertNotIn(false_claim, html, f"workbench.html still contains stale claim: {false_claim}")
            self.assertNotIn(false_claim, pipe["fixture_note"], f"fixture_note still contains stale claim: {false_claim}")
        self.assertIn("Stable Diffusion 1.5 Inpainting", index)
        self.assertIn("examples/demo_prompts.json", index)
        manifest = json.loads((self.demo / "assets/data/manifest.json").read_text(encoding="utf-8"))
        for d in manifest["designs"]:
            self.assertIn("sd15-inpaint", d["notes"])
            self.assertNotIn("harmonic", d["notes"].lower())
            self.assertIn("not an independent background render", d["notes"])
        # Template/default badge itself must not hardcode a provider claim.
        self.assertNotIn("底图非" + " AI 补全", (ROOT / "web" / "workbench" / "template.html").read_text(encoding="utf-8"))
        self.assertNotIn("底图非" + " AI 补全", (ROOT / "examples" / "demo" / "index.html").read_text(encoding="utf-8"))

    def test_seam_metrics(self) -> None:
        m = json.loads((self.demo / "seam/metrics.json").read_text(encoding="utf-8"))
        self.assertTrue(m["changed"])
        self.assertEqual(m["seam_abs_diff_before"]["max"] > 50, True)
        self.assertEqual(m["seam_abs_diff_after"]["max"], 0)
        self.assertEqual(m["seam_abs_diff_after"]["mean"], 0.0)
        self.assertEqual(m["right_pixels_changed_outside_band"], 0)
        self.assertEqual(m["left_pixels_changed_outside_band"], 0)
        self.assertEqual(m["weight_at_seam"], 0.5)
        self.assertEqual(m["weight_at_band_edge"], 0.0)

    def test_landing_counts_and_element_names_match_manifest(self) -> None:
        manifest = json.loads((self.demo / "assets/data/manifest.json").read_text(encoding="utf-8"))
        index = (self.demo / "index.html").read_text(encoding="utf-8")
        demo_doc = (ROOT / "docs" / "demo.md").read_text(encoding="utf-8")
        titles = [layer["title"] for d in manifest["designs"] for layer in d["layers"]]
        self.assertEqual(len(titles), 9)
        total_layers = sum(len(d["layers"]) for d in manifest["designs"])
        self.assertEqual(total_layers, 9)
        self.assertIn(f"{total_layers} 个透明图层", index)
        self.assertIn(f"{total_layers} 层", index)
        self.assertNotIn("15 个透明图层", index)
        self.assertNotIn("15 层", index)
        for title in titles:
            self.assertIn(title, index)
            self.assertIn(title, demo_doc)
        for stale in ("Hot Air Balloon", "Sun Disc", "Aurora Ribbons", "Lakeside Cabin"):
            self.assertNotIn(stale, demo_doc)
            self.assertNotIn(stale, index)
        # Published scope: 02-05 originals are authorized public; 01/prompt/weights stay private.
        # The page footer and linked docs must not contradict the cover/asset scope.
        self.assertIn("包含作者授权公开的 02–05 原成品封面/预览", index)
        self.assertNotIn("不含原项目美术/第三方素材/权重/私有数据", index)
        # Cover/real preview images must show the whole helmet: no fixed-height cover,
        # no object-fit:cover cropping; aspect-ratio + contain is used instead.
        self.assertIn("aspect-ratio:1180/1040", index)
        self.assertIn("object-fit:contain", index)
        self.assertNotIn("object-fit:cover", index)
        self.assertNotIn("height:165px", index)
        stale_scope = {
            "helmet_atlas/README.md": ["原五款贴图不公开", "Tk 界面和旧预览未随仓库提供"],
            "helmet_atlas/docs/切割流程_从模型到头盔形状贴纸.md": ["原五款作品的美术、主题和 prompt 没有公开", "没有公开：原五款美术", "原桌面换图 GUI、`.cmd` 和旧预览没公开"],
            "helmet_atlas/docs/先读我_换图与打样.md": ["原桌面界面未公开"],
            "helmet_atlas/docs/多片连图_使用说明.md": ["未随公开仓库发布的桌面工具", "原图形界面的多片取景交互没有公开实现"],
            "docs/workflow.md": ["真实几何/模板/印刷品不公开", "无法公开的输入：原五款美术", "读取私有 UV/分片规格"],
            "docs/case-study.md": ["最终公开版因此不附带任何真实输出", "原数据未公开", "不含原查看器/真实几何", "公开仓库只保留通用方法、可运行核心、原创合成示例与技术参考脚本"],
            "workflow/reference/README.md": ["真实头盔 UV/贴图/旧查看器/旧成品数据不在仓库内", "五款主题名、15 个元素名、历史主题/旧原型名称、构图 brief"],
            "docs/demo.md": ["原作品、第三方素材和权重不包含在内"],
        }
        for rel, bad_phrases in stale_scope.items():
            doc = (ROOT / rel).read_text(encoding="utf-8")
            for bad in bad_phrases:
                self.assertNotIn(bad, doc, f"{rel} still contains stale scope text: {bad}")
        # Optional private deny-list: forbidden terms are supplied from a file outside
        # the repository (HELMET_PRIVATE_DENY_TERMS_FILE). No forbidden term or reversible
        # encoding of it is stored in this public file; default public runs skip this check.
        private_terms_file = os.environ.get("HELMET_PRIVATE_DENY_TERMS_FILE", "").strip()
        if private_terms_file and Path(private_terms_file).is_file():
            terms = [line.strip() for line in Path(private_terms_file).read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]
            for pattern in ("*.md", "*.py", "*.txt", "*.json", "*.html"):
                for p in ROOT.rglob(pattern):
                    if any(part in {".git", "work", "out"} for part in p.parts):
                        continue
                    text = p.read_text(encoding="utf-8", errors="ignore")
                    for term in terms:
                        self.assertNotIn(term, text, f"private deny-list term found in {p}")
        # The reference Tkinter exchange/export GUI source is public; docs must say so
        # (what is missing is the original .cmd wrapper, workspace/textures and previews).
        self.assertTrue((ROOT / "workflow" / "reference" / "atlas" / "studio.py").is_file())
        for rel in (
            "helmet_atlas/README.md",
            "helmet_atlas/docs/先读我_换图与打样.md",
            "helmet_atlas/docs/多片连图_使用说明.md",
            "helmet_atlas/docs/切割流程_从模型到头盔形状贴纸.md",
        ):
            self.assertIn("workflow/reference/atlas/studio.py", (ROOT / rel).read_text(encoding="utf-8"), rel)
        self.assertIn("真实头盔模型、展开/UV、模板、映射数据已按作者授权公开", (ROOT / "workflow/reference/README.md").read_text(encoding="utf-8"))
        self.assertIn("02–05 主题名已按作者授权公开", (ROOT / "workflow/reference/README.md").read_text(encoding="utf-8"))
        self.assertIn("02–05 原成品与预览", (ROOT / "docs/case-study.md").read_text(encoding="utf-8"))
        self.assertIn("真实头盔模型/几何/模板/展开数据已公开", (ROOT / "docs/case-study.md").read_text(encoding="utf-8"))
        # helmet_atlas/README must state its working-directory convention and give
        # a repo-root-copyable 7z command (no bare relative `model/...`).
        helmet_readme = (ROOT / "helmet_atlas/README.md").read_text(encoding="utf-8")
        self.assertIn("命令约定", helmet_readme)
        self.assertIn("仓库根目录", helmet_readme)
        self.assertIn("7z x helmet_atlas/model/helmet_shell85_assembly_unfold.blend.7z", helmet_readme)
        self.assertNotIn("7z x model/", helmet_readme)
        self.assertIn("仓库根目录", (ROOT / "helmet_atlas/docs/切割流程_从模型到头盔形状贴纸.md").read_text(encoding="utf-8"))
        # README onboarding accuracy: per-design master rules (01 needs only hr1/vr1 and is
        # mirrored; 02-05 need four files), browser test prerequisites, and a non-destructive
        # SD rebuild output directory.
        zh_readme = (ROOT / "README.md").read_text(encoding="utf-8")
        en_readme = (ROOT / "README.en.md").read_text(encoding="utf-8")
        for readme in (zh_readme, en_readme):
            self.assertIn("--out examples/out/demo_sd", readme)
            self.assertIn("python -m pip install -r requirements-dev.txt", readme)
            self.assertIn("CHROME_PATH", readme)
            self.assertIn("16", readme)
            self.assertNotIn('python examples/build_demo.py --inpaint sd --sd-model "$env:HELMET_SD_MODEL"   #', readme)
        self.assertIn("01 是镜像款", zh_readme)
        self.assertIn("02–05 左右独立", zh_readme)
        self.assertNotIn("每款 4 张 2000×1600", zh_readme)
        self.assertNotIn("放大到 01–05", zh_readme)
        self.assertIn("design 01 is mirrored", en_readme)
        self.assertIn("designs 02–05 have independent sides", en_readme)
        self.assertNotIn("four 2000×1600 PNGs per design", en_readme)
        self.assertIn("--out examples/out/demo_sd", (ROOT / "docs/demo.md").read_text(encoding="utf-8"))
        # helmet_atlas/README: plain exchange steps, reference GUI entry only; texture
        # refresh reloads existing images (does not generate/download) and says where baselines come from.
        self.assertIn("不会生成或下载 PNG", helmet_readme)
        self.assertIn("原色分片", helmet_readme)
        self.assertIn("刷新全部贴图.py", helmet_readme)
        for audit_word in ("smoke", "不能照抄", "只作历史资料", "导入/构造"):
            self.assertNotIn(audit_word, helmet_readme)

    def test_docs_preview_images_match_current_demo_previews(self) -> None:
        pairs = [
            ("docs/assets/demo-masters.jpg", "examples/demo/preview/masters_overview.jpg"),
            ("docs/assets/demo-atlas.jpg", "examples/demo/preview/atlas_overview.jpg"),
            ("docs/assets/demo-inpaint.jpg", "examples/demo/preview/inpaint_overview.jpg"),
            ("docs/assets/demo-overview.jpg", "examples/demo/preview/demo_overview.jpg"),
            ("docs/assets/demo-layers.jpg", "examples/demo/assets/preview/transparent_layers_overview.jpg"),
            ("docs/assets/seam-compare.jpg", "examples/demo/seam/compare.jpg"),
        ]
        for doc_rel, demo_rel in pairs:
            doc_path, demo_path = ROOT / doc_rel, ROOT / demo_rel
            self.assertTrue(doc_path.is_file(), doc_rel)
            self.assertEqual(
                hashlib.sha256(doc_path.read_bytes()).hexdigest(),
                hashlib.sha256(demo_path.read_bytes()).hexdigest(),
                f"{doc_rel} is stale; rebuild with python examples/build_demo.py",
            )

    def test_pyproject_declares_runtime_dependencies(self) -> None:
        req_lines = [
            line.strip() for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        req_names = {re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)", line).group(1).lower() for line in req_lines}
        project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        block = re.search(r"(?ms)^dependencies\s*=\s*\[(.*?)^\]", project)
        self.assertIsNotNone(block, "pyproject.toml has no [project] dependencies block")
        proj_names = {name.lower() for name in re.findall(r'"([A-Za-z0-9][A-Za-z0-9._-]*)', block.group(1))}
        self.assertEqual(proj_names, req_names)
        self.assertIn("reportlab", proj_names)  # imported unconditionally via helmet_art.__init__ -> atlas
        # Package metadata must match the public release tag/Release v1.1.0.
        version_match = re.search(r'(?m)^version\s*=\s*"([^"]+)"', project)
        self.assertIsNotNone(version_match, "pyproject.toml has no [project] version")
        import helmet_art
        self.assertEqual(version_match.group(1), "1.1.0")
        self.assertEqual(helmet_art.__version__, "1.1.0")
        self.assertEqual("v" + version_match.group(1), "v1.1.0")

if __name__ == "__main__":
    unittest.main()
