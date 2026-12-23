"""End-to-end tests for the original release scripts on a neutral fixture.

The default test runs ``examples/production_release.py`` in a temporary
directory with only requirements.txt packages: deterministic movable output ->
original viewer integration 06 -> original 09 assembly/v1 zip -> original
delivery self-check -> original 11 r2 reissue -> original 12 r2 close-out ->
original self-check on r2 and on the extracted archive -> original 核对出图
read-only audit.  No GPU, torch, weights, Playwright or private files are used.

The r2 regression is explicitly a simulated neutral fixture (dark polygon
wedge in r1 assembly placeholders / screenshots, removed in the regenerated
package); all counts and hashes below are recomputed from the produced bytes.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "examples" / "production_release.py"
FIXTURE_BUILDER = ROOT / "examples" / "production" / "release_fixture.py"
RELEASE_DIR = ROOT / "workflow" / "reference" / "release"
SCRIPTS = {
    "06": ROOT / "workflow" / "reference" / "movable" / "06_整合三维查看器.py",
    "09": RELEASE_DIR / "09_组装交付.py",
    "11": RELEASE_DIR / "11_重出r2.py",
    "12": RELEASE_DIR / "12_收尾r2.py",
    "audit": RELEASE_DIR / "核对出图.py",
    "selfcheck": RELEASE_DIR / "交付自检.py",
}
ARTWORK_REL = Path("artwork_data/custom_art/shell_atlas/review/artwork_series")
EXPECTED_STAGES = [
    "movable", "06_viewer", "09_prepare", "09_finalize", "selfcheck_v1",
    "11_prepare", "12_finalize", "selfcheck_v2",
    "selfcheck_r2_extracted", "audit",
]
EXPECTED_CHANGED_05 = sorted(
    [f"主壳/原色分片/{n}" for n in ("H01L.png", "H01R.png", "H02L.png", "H02R.png", "H03L.png", "H04L.png", "H05L.png", "H08L.png")]
    + [f"主壳/透明分片/{n}" for n in ("H01L.png", "H01R.png", "H02L.png", "H02R.png", "H03L.png", "H04L.png", "H05L.png", "H08L.png")]
    + ["主壳/L侧连图母图.png", "主壳/H_主壳_分层设计.svg", "主壳/H_主壳_印刷出血2mm.pdf"]
    + ["装配_右侧.jpg", "装配_左侧.jpg", "装配_顶部.jpg", "装配_斜俯视.jpg"]
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def tree_hash(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): sha256_file(p) for p in sorted(root.rglob("*")) if p.is_file()}


def parse_viewer_data(html: str) -> tuple[dict, dict]:
    m_emb = re.search(r"const embeddedAsymAssets=(\{.*?\});\nconst fallbackAssets=", html, re.S)
    m_fb = re.search(r"const fallbackAssets=(\{.*?\});\nconst largeElements=", html, re.S)
    if not m_emb or not m_fb:
        raise AssertionError("viewer data blocks not found")
    return json.loads(m_emb.group(1).replace("<\\/", "</")), json.loads(m_fb.group(1).replace("<\\/", "</"))


class ProductionReleasePipelineTest(unittest.TestCase):
    """Run the full neutral release chain once and independently verify outputs."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = Path(tempfile.mkdtemp(prefix="helmet_prod_release_"))
        cls.addClassCleanup(shutil.rmtree, str(cls.tmp), ignore_errors=True)
        cls.out = cls.tmp / "run"
        env = os.environ.copy()
        env.pop("HELMET_INPAINT_BACKEND", None)
        env["HELMET_SD_MODEL"] = str(cls.tmp / "no-such-sd-model")
        env["CUDA_VISIBLE_DEVICES"] = ""
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        started = time.perf_counter()
        cls.proc = subprocess.run(
            [sys.executable, str(RUNNER), "--out", str(cls.out)],
            cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
        )
        cls.wall_seconds = time.perf_counter() - started
        cls.stdout = cls.proc.stdout or ""
        if cls.proc.returncode != 0:
            raise AssertionError("release production run failed (exit %d):\n%s" % (
                cls.proc.returncode, "\n".join(cls.stdout.splitlines()[-45:])))
        cls.report_path = cls.out / "production_release_report.json"
        cls.report = json.loads(cls.report_path.read_text(encoding="utf-8"))
        cls.ws = cls.out / "workspace"
        cls.work = cls.ws / "work"
        cls.base = cls.ws / ARTWORK_REL
        cls.v1 = cls.base / "delivery_v1"
        cls.v2 = cls.base / "delivery_r2"
        cls.logs = cls.out / "logs"

    def test_01_runner_report_and_original_scripts_execution(self) -> None:
        self.assertEqual(self.proc.returncode, 0)
        r = self.report
        self.assertEqual(r["schema"], "helmet-production-release-run/1")
        self.assertEqual(r["backend"], "deterministic")
        self.assertEqual(r["movable_backend"], "deterministic")
        self.assertEqual([c["stage"] for c in r["commands"]], EXPECTED_STAGES)
        self.assertLess(self.wall_seconds, 120.0, f"neutral release run unexpectedly slow: {self.wall_seconds:.1f}s")
        expected_refs = {
            "06_viewer": SCRIPTS["06"], "09_prepare": SCRIPTS["09"], "09_finalize": SCRIPTS["09"],
            "11_prepare": SCRIPTS["11"], "12_finalize": SCRIPTS["12"],
            "audit": SCRIPTS["audit"],
        }
        for cmd in r["commands"]:
            self.assertEqual(cmd["returncode"], 0, cmd["stage"])
            self.assertGreater(cmd["seconds"], 0.0, cmd["stage"])
            log_path = self.out / cmd["log"]
            self.assertTrue(log_path.is_file(), log_path)
            log = log_path.read_text(encoding="utf-8")
            self.assertGreater(len(log.strip()), 0, cmd["stage"])
            self.assertNotIn("Traceback (most recent call last)", log, cmd["stage"])
            if cmd["stage"] in expected_refs:
                path = expected_refs[cmd["stage"]]
                self.assertEqual(cmd["script"], path.relative_to(ROOT).as_posix())
                self.assertEqual(cmd["script_sha256"], sha256_file(path), cmd["stage"])
            elif cmd["stage"] == "movable":
                # It may be a reused source path under --reuse-movable; default is fresh.
                self.assertEqual(cmd["script"], "examples/production_movable.py")
                self.assertEqual(cmd["script_sha256"], sha256_file(ROOT / "examples" / "production_movable.py"))
            elif cmd["stage"].startswith("selfcheck"):
                self.assertEqual(cmd["script"], "交付自检.py")

        # stdout / log markers prove the actual original stages ran to completion.
        def log(stage: str) -> str:
            return (self.logs / f"{stage}.log").read_text(encoding="utf-8")

        self.assertIn("[production] complete: backend=deterministic", log("movable"))
        self.assertIn("[embedded] 200 textures rebuilt", log("06_viewer"))
        self.assertIn("embedded=200, significant_changed=2, fallback=15", log("06_viewer"))
        self.assertIn("[prepare] final payload ready", log("09_prepare"))
        self.assertIn("[scripts] root 05-10 updated", log("09_prepare"))
        fin = log("09_finalize")
        self.assertIn("[report] acceptance written", fin)
        self.assertIn("[manifest] ", fin)
        self.assertIn("[zip] done", fin)
        for stage in ("selfcheck_v1", "selfcheck_v2", "selfcheck_r2_extracted"):
            self.assertIn("自检全部通过", log(stage), stage)
        prep = log("11_prepare")
        self.assertIn("[copy] r2 base copied from r1, 05 replaced", prep)
        self.assertIn("[viewer] 05 textures updated 8/40 exact", prep)
        self.assertIn("[overview] rebuilt (1800, 2150)", prep)
        self.assertIn("[prepare] r2 ready", prep)
        fin12 = log("12_finalize")
        self.assertIn("[evidence] design_05 regression-fix evidence images generated", fin12)
        self.assertIn("[report] r2 acceptance written", fin12)
        self.assertIn("[manifest] 783 files", fin12)
        self.assertIn("[zip] done", fin12)
        self.assertIn("[finalize] r2 done", fin12)
        self.assertIn("整套打样包记录的贴图与工程一致", log("audit"))

    def test_02_delivery_v1_manifest_hashes_zip_and_selfcheck(self) -> None:
        v1 = self.v1
        zip_path = v1 / "artwork_series_delivery_v1.zip"
        self.assertTrue(zip_path.is_file())
        mf = json.loads((v1 / "交付清单.json").read_text(encoding="utf-8"))
        self.assertEqual(mf["schema"], "helmet-delivery-manifest/1")
        self.assertEqual(mf["root"], "delivery_v1")
        self.assertEqual(mf["archive"]["name"], "artwork_series_delivery_v1.zip")
        self.assertGreater(len(mf["files"]), 700)
        self.assertEqual(sum(1 for f in mf["files"] if f["group"] == "print"), 710)
        self.assertEqual(mf["summary"]["file_count"], len(mf["files"]))
        for rec in mf["files"]:
            p = v1 / rec["path"]
            self.assertTrue(p.is_file(), rec["path"])
            self.assertEqual(p.stat().st_size, rec["size"], rec["path"])
            self.assertEqual(sha256_file(p), rec["sha256"], rec["path"])
        # ZIP integrity, exact membership and package-external SHA record.
        with zipfile.ZipFile(zip_path) as z:
            self.assertIsNone(z.testzip())
            names = z.namelist()
            self.assertEqual(len(names), len(set(names)))
            self.assertEqual(set(names), {f["path"] for f in mf["files"]} | {"交付清单.json"})
        zsha = sha256_file(zip_path)
        hash_text = (v1 / "交付包_SHA256.txt").read_text(encoding="utf-8")
        self.assertIn(zsha, hash_text)
        self.assertIn(str(zip_path.stat().st_size), hash_text)
        self.assertEqual(self.report["deliveries"]["v1"]["zip_sha256"], zsha)
        self.assertEqual(self.report["deliveries"]["v1"]["manifest_files"], len(mf["files"]))
        # Original 09 stage produced every core artifact.
        for rel in ("打开交付导航.html", "五款非对称头盔_三维查看器.html", "movable_workbench.html",
                    "五款非对称总览.jpg", "使用说明.md", "验收报告.md", "交付自检.py",
                    "交付包_SHA256.txt"):
            self.assertTrue((v1 / rel).is_file() or (v1 / rel).is_dir(), rel)
        self.assertGreater((v1 / "五款非对称头盔_三维查看器.html").stat().st_size, 20_000_000)
        self.assertGreater((v1 / "movable_workbench.html").stat().st_size, 20_000_000)
        self.assertGreater((v1 / "验收报告.md").stat().st_size, 1000)
        self.assertIn("验收报告 · 五款非对称头盔版画movable版", (v1 / "验收报告.md").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(list((v1 / "验收证据").iterdir())), 15)
        for sid in ("01", "02", "03", "04", "05"):
            d = v1 / f"{sid}_design_{sid}"
            self.assertEqual(sum(1 for p in d.rglob("*") if p.is_file()), 142, sid)
            for sub in ("主壳/原色分片", "主壳/透明分片", "帽檐/原色分片", "帽檐/透明分片"):
                self.assertTrue((d / sub).is_dir())
            self.assertTrue((d / "装配_斜俯视.jpg").is_file())
        # V1 zip was not rewritten by r2: recorded hash in report matches disk.
        self.assertEqual(self.report["deliveries"]["v1"]["manifest_sha256"], sha256_file(v1 / "交付清单.json"))

    def test_03_delivery_r2_manifest_hashes_zip_and_extracted_selfcheck(self) -> None:
        v2 = self.v2
        zip_path = v2 / "artwork_series_delivery_r2.zip"
        self.assertTrue(zip_path.is_file())
        mf = json.loads((v2 / "交付清单.json").read_text(encoding="utf-8"))
        self.assertEqual(mf["schema"], "helmet-delivery-manifest/1")
        self.assertEqual(mf["root"], "delivery_r2")
        self.assertEqual(mf["archive"]["name"], "artwork_series_delivery_r2.zip")
        self.assertEqual(mf["revision"]["r1_kept"], "delivery_v1")
        self.assertEqual(mf["revision"]["orig_hl5_sha256"], sha256_file(self.base / "composition_src" / "hl5.png"))
        self.assertEqual(mf["summary"]["file_count"], len(mf["files"]))
        self.assertEqual(len(mf["files"]), 783)  # v1 771 + fix note + 5 fix evidence + r2-only extras
        for rec in mf["files"]:
            p = v2 / rec["path"]
            self.assertTrue(p.is_file(), rec["path"])
            self.assertEqual(p.stat().st_size, rec["size"], rec["path"])
            self.assertEqual(sha256_file(p), rec["sha256"], rec["path"])
        with zipfile.ZipFile(zip_path) as z:
            self.assertIsNone(z.testzip())
            names = z.namelist()
            self.assertEqual(len(names), len(set(names)))
            self.assertEqual(set(names), {f["path"] for f in mf["files"]} | {"交付清单.json"})
        zsha = sha256_file(zip_path)
        hash_text = (v2 / "交付包_SHA256.txt").read_text(encoding="utf-8")
        self.assertIn(zsha, hash_text)
        self.assertEqual(self.report["deliveries"]["r2"]["zip_sha256"], zsha)
        # Extracted archive is a complete r2 payload; its self-check took the
        # archive-skip branch and still verified every manifest hash.
        extracted = self.out / "archive_check" / "r2"
        self.assertTrue((extracted / "交付自检.py").is_file())
        self.assertFalse((extracted / "artwork_series_delivery_r2.zip").exists())
        self.assertEqual(sha256_file(extracted / "交付清单.json"), sha256_file(v2 / "交付清单.json"))
        self.assertEqual(sha256_file(extracted / "五款非对称头盔_三维查看器.html"), sha256_file(v2 / "五款非对称头盔_三维查看器.html"))
        self.assertIn("ZIP_NAME = \"artwork_series_delivery_r2.zip\"", (v2 / "交付自检.py").read_text(encoding="utf-8"))
        self.assertIn("ZIP_NAME = \"artwork_series_delivery_v1.zip\"", (self.v1 / "交付自检.py").read_text(encoding="utf-8"))
        # r2-specific original outputs.
        for rel in ("05突变修正说明.md", "验收报告.md", "交付清单.md", "打开交付导航.html"):
            self.assertTrue((v2 / rel).is_file(), rel)
            self.assertGreater((v2 / rel).stat().st_size, 1000, rel)
        for rel in ("05突变修正_专项核验.json", "05突变修正_查看器贴图更新.json",
                    "05修正_母图区域_前后对比.jpg", "05修正_装配左侧_前后对比.jpg",
                    "05修正_查看器贴图更新对比.jpg", "顶视_新旧对比_05.jpg",
                    "05修正_查看器左视_修正前.png", "05修正_查看器左视_修正后.png"):
            self.assertTrue((v2 / "验收证据" / rel).is_file(), rel)
        self.assertIn("r2", (v2 / "验收报告.md").read_text(encoding="utf-8").splitlines()[0])

    def test_04_r2_file_diff_embed_updates_and_fixture_consistency(self) -> None:
        v1_05, v2_05 = self.v1 / "05_design_05", self.v2 / "05_design_05"
        old = tree_hash(v1_05)
        new = tree_hash(v2_05)
        self.assertEqual(len(old), 142)
        self.assertEqual(set(old), set(new))
        changed = sorted(k for k in old if old[k] != new[k])
        self.assertEqual(changed, EXPECTED_CHANGED_05)
        self.assertEqual(len(changed), 23)
        self.assertEqual(len(old) - len(changed), 119)
        self.assertEqual(self.report["r2_05"]["changed"], 23)
        self.assertEqual(self.report["r2_05"]["unchanged"], 119)
        self.assertEqual(self.report["r2_05"]["changed_files"], changed)

        # Unchanged scope: other four designs, movable assets and workbench are
        # byte-identical between v1 and r2; 05 is the only regenerated print set.
        for sid in ("01", "02", "03", "04"):
            self.assertEqual(tree_hash(self.v1 / f"{sid}_design_{sid}"), tree_hash(self.v2 / f"{sid}_design_{sid}"), sid)
        self.assertEqual(tree_hash(self.v1 / "movable"), tree_hash(self.v2 / "movable"))
        self.assertEqual(sha256_file(self.v1 / "movable_workbench.html"), sha256_file(self.v2 / "movable_workbench.html"))
        self.assertNotEqual(sha256_file(self.v1 / "五款非对称总览.jpg"), sha256_file(self.v2 / "五款非对称总览.jpg"))
        self.assertNotEqual(sha256_file(self.base / "composition_src" / "hl5.png"),
                            sha256_file(self.work / "fix_regression_regen" / "regen_v2" / "hl5.png"))

        # Viewer embeds: exactly the 8 changed 05 raw main-shell textures moved;
        # 32 05 keys and all other designs stayed byte-identical; fallbacks 05 changed.
        e1, f1 = parse_viewer_data((self.v1 / "五款非对称头盔_三维查看器.html").read_text(encoding="utf-8"))
        e2, f2 = parse_viewer_data((self.v2 / "五款非对称头盔_三维查看器.html").read_text(encoding="utf-8"))
        self.assertEqual(len(e1), 200)
        self.assertEqual(len(e2), 200)
        self.assertEqual(set(e1), set(e2))
        diff_keys = sorted(k for k in e1 if e1[k] != e2[k])
        self.assertEqual(diff_keys, sorted(f"05/主壳/{n}" for n in (
            "H01L.png", "H01R.png", "H02L.png", "H02R.png", "H03L.png", "H04L.png", "H05L.png", "H08L.png")))
        self.assertTrue(all(k.startswith("05/主壳/") for k in diff_keys))
        vr = json.loads((self.work / "fix_regression" / "viewer_r2_stats.json").read_text(encoding="utf-8"))
        self.assertEqual(vr["changed_05_textures"], 8)
        self.assertEqual(vr["total_05_textures"], 40)
        self.assertEqual(vr["changed_05_textures"], len(diff_keys))
        for view in ("R", "L", "T"):
            self.assertNotEqual(f1["05"][view], f2["05"][view], view)
        for style in ("01", "02", "03", "04"):
            self.assertEqual(f1[style], f2[style])
        # The four keys the original 12 evidence sheet compares are present and differ.
        for name in ("H01L.png", "H02L.png", "H04L.png", "H08L.png"):
            key = f"05/主壳/{name}"
            with Image.open(io.BytesIO(base64.b64decode(e1[key].split(",", 1)[1]))) as a, \
                 Image.open(io.BytesIO(base64.b64decode(e2[key].split(",", 1)[1]))) as b:
                self.assertEqual(a.size, (900, 360))
                self.assertEqual(b.size, (900, 360))
                self.assertNotEqual(a.tobytes(), b.tobytes())

        fix_report = json.loads((self.work / "fix_regression" / "r2_fix_report.json").read_text(encoding="utf-8"))
        self.assertTrue(fix_report["fixture"])
        self.assertTrue(all(c["ok"] for c in fix_report["checks"]))
        self.assertEqual(fix_report["metrics"]["05_unchanged_files"], 119)
        self.assertEqual(sorted(fix_report["metrics"]["05_changed_files"]), EXPECTED_CHANGED_05)
        self.assertGreater(fix_report["metrics"]["same_region_diff"]["pixels_changed_gt12_pct"], 1.0)
        # r2 evidence copies were produced by the original 12 script.
        ev = self.v2 / "验收证据"
        self.assertEqual(json.loads((ev / "05突变修正_专项核验.json").read_text(encoding="utf-8"))["schema"],
                         "helmet-r2-fix-fixture-report/1")
        self.assertEqual(json.loads((ev / "05突变修正_查看器贴图更新.json").read_text(encoding="utf-8"))["changed_05_textures"], 8)
        # Document generated by 12 records the recomputed metrics.
        note = (self.v2 / "05突变修正说明.md").read_text(encoding="utf-8")
        self.assertIn(f"{fix_report['metrics']['same_region_diff']['pixels_changed_gt12_pct']}%", note)
        self.assertIn("H01L.png", note)

    def test_05_original_validations_are_not_bypassed(self) -> None:
        # 1) The original self-check catches a corrupted manifest hash in the
        # extracted archive (then restore the file and confirm it passes again).
        extracted = self.out / "archive_check" / "r2"
        victim = extracted / "使用说明.md"
        original = victim.read_bytes()
        try:
            # Same byte length, different content: specifically exercises the
            # SHA-256 check rather than the preceding file-size check.
            replacement = b" " if original[-1:] != b" " else b"\n"
            victim.write_bytes(original[:-1] + replacement)
            env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
            proc = subprocess.run([sys.executable, str(extracted / "交付自检.py")], cwd=str(extracted), env=env,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                  encoding="utf-8", errors="replace", timeout=60)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("自检失败", proc.stdout)
            self.assertIn("SHA-256 与清单不符", proc.stdout)
        finally:
            victim.write_bytes(original)
        ok = subprocess.run([sys.executable, str(extracted / "交付自检.py")], cwd=str(extracted), env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", timeout=60)
        self.assertEqual(ok.returncode, 0)
        self.assertIn("自检全部通过", ok.stdout)

        # 2) 核对出图 --check fails when the audit fixture is inconsistent.
        atlas = self.ws / "artwork_data" / "custom_art" / "shell_atlas"
        audit_copy = self.tmp / "audit_broken"
        if audit_copy.exists():
            shutil.rmtree(audit_copy)
        (audit_copy / "artwork_data" / "custom_art").mkdir(parents=True)
        shutil.copytree(atlas, audit_copy / "artwork_data" / "custom_art" / "shell_atlas")
        board = audit_copy / "artwork_data" / "custom_art" / "shell_atlas" / "平面出图" / "B1_中性板_刀线.svg"
        board.write_bytes(board.read_bytes() + b"tampered")
        env = os.environ.copy()
        env.update({"HELMET_WORKSPACE": str(audit_copy), "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
        proc = subprocess.run([sys.executable, str(SCRIPTS["audit"]), "--check"], cwd=str(ROOT), env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                              encoding="utf-8", errors="replace", timeout=30)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("与打样包中的文件不同", proc.stdout)

    def test_06_report_and_fixture_hygiene(self) -> None:
        r = self.report
        # Report is shareable: no absolute workspace/user paths or private archive tokens.
        text = self.report_path.read_text(encoding="utf-8")
        self.assertNotIn(str(self.tmp), text)
        self.assertNotIn(str(ROOT), text)
        self.assertNotIn("PRIVATE_ARCHIVE", text)
        self.assertNotIn("私有归档", text)
        self.assertEqual(r["fixture"]["print_files_per_design"], 142)
        self.assertEqual(r["fixture"]["print_files_total"], 710)
        self.assertEqual(r["fixture"]["r2_05"]["changed"], 23)
        self.assertEqual(r["fixture"]["r2_05"]["viewer_textures_changed"], 8)
        self.assertTrue(r["fixture"]["release_viewer"]["source"].startswith("neutral release viewer fixture"))
        self.assertIn("not browser tests", r["fixture"]["ui_reports"])
        self.assertIn("out of scope", r["fixture"]["audit"]["打包_五款头盔版画"])
        self.assertGreater(r["fixture"]["workbench"]["original_bytes"], 19_000_000)
        self.assertGreater(r["fixture"]["workbench"]["padded_bytes"], 20_000_000)
        self.assertGreater(r["fixture"]["workbench"]["padding_bytes"], 0)
        # Fixture names stay generic; no old artwork/theme strings appear.
        for p in (self.v2 / "交付清单.json", self.v2 / "验收报告.md", self.v2 / "使用说明.md", self.report_path):
            content = p.read_text(encoding="utf-8")
            for stale in ("Hot Air Balloon", "Sun Disc", "Aurora Ribbons", "Lakeside Cabin", "PRIVATE_ARCHIVE"):
                self.assertNotIn(stale, content, f"{stale!r} in {p.name}")
        mf = json.loads((self.v2 / "交付清单.json").read_text(encoding="utf-8"))
        for rec in mf["files"]:
            top = rec["path"].split("/")[0]
            if top.endswith("_design_" + top[:2]):
                self.assertRegex(top, r"^0[1-5]_design_0[1-5]$")
        self.assertTrue(str(self.out).startswith(str(self.tmp)))


class OriginalReleaseScriptsStructureTest(unittest.TestCase):
    """The original checks/algorithm markers remain present (no no-op wrappers)."""

    def test_09_keeps_manifest_and_zip_algorithm(self) -> None:
        src = SCRIPTS["09"].read_text(encoding="utf-8")
        for needle in ("HELMET_RELEASE_WORK", "def landing_html", "def prepare", "def copy_evidence",
                       "def write_acceptance", "def build_manifest", "def build_zip",
                       "helmet-delivery-manifest/1", "zipfile.ZIP_DEFLATED",
                       "交付包_SHA256.txt", "assert (n1, b1) == (n2, b2)"):
            self.assertIn(needle, src, needle)

    def test_11_keeps_reissue_viewer_patch_and_overview(self) -> None:
        src = SCRIPTS["11"].read_text(encoding="utf-8")
        for needle in ("HELMET_RELEASE_WORK", "def patch_viewer", "def prepare", "def patch_usage",
                       "changed_05_textures", "len(keys05) == 40", "shutil.copytree(V1, V2",
                       "生成_五款非对称总览.py", "ov.build()", "def r2_landing", "a.finalize"):
            self.assertIn(needle, src, needle)

    def test_12_keeps_evidence_manifest_and_r2_acceptance(self) -> None:
        src = SCRIPTS["12"].read_text(encoding="utf-8")
        for needle in ("def make_evidence", "05修正_母图区域_前后对比.jpg", "def write_fix_note",
                       "def build_manifest_r2", "def write_acceptance_r2", "def finalize",
                       "r2_fix_report.json", "changed_05_textures", "R.asm.build_zip()"):
            self.assertIn(needle, src, needle)

    def test_selfcheck_keeps_core_validations_and_audit_keeps_zip_hash_checks(self) -> None:
        sc = SCRIPTS["selfcheck"].read_text(encoding="utf-8")
        for needle in ("helmet-delivery-manifest/1", "SHA-256 与清单不符", "png_info", "z.testzip()",
                       "透明图层应为 8-bit RGBA PNG", "编辑区外", "印刷/打样成品结构", "自检全部通过",
                       "ZIP_NAME = \"artwork_series_delivery_v1.zip\""):
            self.assertIn(needle, sc, needle)
        audit = SCRIPTS["audit"].read_text(encoding="utf-8")
        for needle in ("HELMET_WORKSPACE", "def check(folder)", "尺寸与变形.csv", "厂家打样_当前贴图.zip",
                       "zipfile.BadZipFile", "--check"):
            self.assertIn(needle, audit, needle)
        fixture = FIXTURE_BUILDER.read_text(encoding="utf-8")
        for needle in ("build_release_fixture", "build_release_viewer_fixture_html", "142", "23",
                       "r2_fix_report", "neutral"):
            self.assertIn(needle, fixture, needle)


if __name__ == "__main__":
    unittest.main()
