# -*- coding: utf-8 -*-
"""Tests for the renamed public companion-pattern drawing framework.

The historical visual recipe is private and externalised; the public repository
ships only the data-driven framework plus a newly authored neutral example spec
(``examples/neutral_pattern_spec.json``).  These tests prove the framework runs
out of the box with that public spec, exercises all op types, writes only under
the requested output directory, and rejects an explicitly invalid spec.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK = ROOT / "workflow" / "reference" / "atlas" / "伴生纹样通用绘制框架.py"
NEUTRAL_SPEC = ROOT / "examples" / "neutral_pattern_spec.json"


class PatternFrameworkTests(unittest.TestCase):
    def test_public_neutral_spec_runs_out_of_box(self) -> None:
        self.assertTrue(FRAMEWORK.is_file())
        # The public framework replaces the old drawn-recipe generator; no
        # legacy-named generator (or unrelated generic replacement) is shipped.
        self.assertEqual(sorted(p.name for p in FRAMEWORK.parent.glob("绘制*.py")), [])
        self.assertFalse((FRAMEWORK.parent / "通用伴生纹样示例.py").exists())
        spec = json.loads(NEUTRAL_SPEC.read_text(encoding="utf-8"))
        self.assertEqual(spec["schema"], "helmet-pattern-spec/1")
        self.assertEqual(len(spec["styles"]), 1)
        self.assertEqual(spec["styles"][0]["id"], "neutral_demo")
        self.assertEqual(spec["styles"][0]["output"], "neutral_demo/pattern.png")
        self.assertEqual({op["op"] for op in spec["styles"][0]["ops"]},
                         {"polygon", "ellipse", "arc", "line", "curve", "star", "flower", "texture"})
        # Only neutral slate-grey hex values are allowed in the public example.
        text = NEUTRAL_SPEC.read_text(encoding="utf-8").lower()
        for hex_value in ("#f5f5f4", "#3f4a56", "#8a99a8", "#c9d2db"):
            self.assertIn(hex_value, text)
        self.assertIn("not the private project", text)

        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "patterns"
            env = dict(**__import__("os").environ)
            env.pop("HELMET_PATTERN_SPEC_JSON", None)
            env.pop("HELMET_PATTERN_OUTPUT_DIR", None)
            env.pop("HELMET_WORKSPACE", None)
            proc = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(FRAMEWORK), "--output-dir", str(out)],
                cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr[-800:])
            png = out / "neutral_demo" / "pattern.png"
            self.assertTrue(png.is_file(), proc.stdout + proc.stderr)
            data = png.read_bytes()
            self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
            # 160x120 IHDR big-endian dimensions at bytes 16..24
            self.assertEqual(int.from_bytes(data[16:20], "big"), 160)
            self.assertEqual(int.from_bytes(data[20:24], "big"), 120)
            self.assertGreater(len(data), 1000)
            self.assertIn("public neutral example", proc.stdout)
            # Re-run is bit-deterministic.
            out2 = Path(td) / "patterns2"
            proc2 = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(FRAMEWORK), "--spec", str(NEUTRAL_SPEC), "--output-dir", str(out2)],
                cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
            )
            self.assertEqual(proc2.returncode, 0, proc2.stderr[-500:])
            self.assertEqual(hashlib.sha256(data).hexdigest(), hashlib.sha256((out2 / "neutral_demo" / "pattern.png").read_bytes()).hexdigest())

    def test_explicit_missing_or_invalid_spec_exits_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "should_not_exist"
            missing = Path(td) / "no_such_spec.json"
            proc = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(FRAMEWORK), "--spec", str(missing), "--output-dir", str(out)],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("pattern spec error", proc.stderr)
            self.assertIn("not found", proc.stderr)
            self.assertFalse(out.exists(), "invalid spec must not create output")
            bad = Path(td) / "bad_spec.json"
            bad.write_text(json.dumps({"schema": "wrong", "canvas": {}, "styles": []}), encoding="utf-8")
            proc2 = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(FRAMEWORK), "--spec", str(bad), "--output-dir", str(out)],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
            )
            self.assertNotEqual(proc2.returncode, 0)
            self.assertIn("schema", proc2.stderr)
            self.assertFalse(out.exists(), "invalid spec must not create output")


if __name__ == "__main__":
    unittest.main()
