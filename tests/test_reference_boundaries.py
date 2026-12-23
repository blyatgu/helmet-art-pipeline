# -*- coding: utf-8 -*-
"""Boundary checks for the few reference scripts that cannot run end-to-end in CI.

Most original scripts are executed on neutral fixtures by production_atlas /
production_movable / production_release / production_extras.  The remaining
reference-only pieces are gated on private model prompts, a private feedback
screenshot, Blender or an interactive Tk GUI.  These tests pin their honest
fail-closed behaviour and portability boundaries:

* prompt-gated original scripts (03, MOSS background, legacy MOSS) must exit
  non-zero with a clear message before touching models when no private prompt
  environment/file is supplied (the public demo uses its own neutral prompts);
* the private-screenshot regression script must refuse to run without its
  private fixture instead of falling back to a fake comparison;
* the superseded LaMa-stage script (requires external weights) still exposes
  its CLI, and the two Blender reference files compile under the unified
  MITNC-1.0 first-party licence;
* no reference script imports PyMuPDF (AGPL/commercial) any more.
"""

from __future__ import annotations

import os
import py_compile
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "workflow" / "reference"


def _clean_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("HELMET_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _run(rel: str, args: list[str] | None = None, timeout: int = 40) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(REF / rel), *(args or [])],
        cwd=str(ROOT), env=_clean_env(), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout,
    )


class ReferenceBoundaryTests(unittest.TestCase):
    def test_prompt_gated_scripts_fail_closed_without_private_prompts(self) -> None:
        cases = [
            ("movable/03_SD局部重绘.py", "Creative prompts are not published"),
            ("generation/生成背景_MOSS.py", "Creative prompts are not published"),
            ("generation/生成_legacy_design_01头盔版画.py", "Creative prompts are not published"),
        ]
        for rel, marker in cases:
            with self.subTest(rel=rel):
                proc = _run(rel)
                self.assertNotEqual(proc.returncode, 0, proc.stdout[-400:])
                self.assertIn(marker, proc.stderr)
                self.assertTrue("HELMET_PROMPT" in proc.stderr)

    def test_private_screenshot_regression_refuses_without_fixture(self) -> None:
        proc = _run("tests/test_issue05_fix.py")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("HELMET_FEEDBACK_SCREENSHOT is not set", proc.stderr)
        self.assertIn("private feedback screenshot", proc.stderr)

    def test_lama_stage_cli_blender_compile_and_no_pymupdf_in_reference(self) -> None:
        # Superseded LaMa route needs external weights, but its CLI is intact.
        proc = _run("movable/02_局部补全.py", ["--help"], timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
        self.assertIn("--only", proc.stdout)
        self.assertIn("--feather", proc.stdout)

        # Blender add-on / MCP client are first-party MITNC-1.0 and syntax-clean.
        with tempfile.TemporaryDirectory() as td:
            for name in ("helmet_pic_addon.py", "blender_mcp_call.py"):
                src = REF / "blender" / name
                py_compile.compile(str(src), cfile=str(Path(td) / (name + "c")), doraise=True)
            addon = (REF / "blender" / "helmet_pic_addon.py").read_text(encoding="utf-8")
            self.assertIn("licensed under MITNC-1.0", addon)
            self.assertNotIn("GPL-3.0-or-later", addon)
            self.assertIn('"author": "blyatgu"', addon)

        # No reference script imports PyMuPDF any more (stdlib PDF checks only).
        offenders = []
        for p in sorted(REF.rglob("*.py")):
            text = p.read_text(encoding="utf-8", errors="replace")
            for line in text.splitlines():
                stripped = line.strip()
                if stripped.startswith(("import fitz", "from fitz")):
                    offenders.append(p.relative_to(ROOT).as_posix())
        self.assertEqual(offenders, [], "unexpected PyMuPDF imports in reference scripts")


if __name__ == "__main__":
    unittest.main()
