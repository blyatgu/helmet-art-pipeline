"""Regression tests for the best-effort public-release guard."""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_guard():
    path = ROOT / "scripts" / "check_public_release.py"
    spec = importlib.util.spec_from_file_location("public_release_guard", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class ReleaseGuardTests(unittest.TestCase):
    def test_guard_scans_itself_and_detects_synthetic_probes(self) -> None:
        guard = _load_guard()
        guard_path = ROOT / "scripts" / "check_public_release.py"
        guard_src = guard_path.read_text(encoding="utf-8")
        # The guard must not need to exempt itself: its rules must contain no
        # private literals or values that trigger its own patterns.
        self.assertEqual(guard._scan_text("scripts/check_public_release.py", guard_src), [])

        # Synthetic probes are assembled at runtime so this test file itself
        # does not contain a complete probe token/path/address.
        probes = [
            ("github-token", "gh" + "p_" + "A" * 24),
            ("github-fine-grained-pat", "github" + "_pat_" + "B" * 24),
            ("gitlab-pat", "gl" + "pat-" + "E" * 24),
            ("google-api-key", "AI" + "za" + "C" * 35),
            ("npm-token", "np" + "m_" + "F" * 36),
            ("pypi-token", "py" + "pi-" + "G" * 55),
            ("huggingface-token", "hf" + "_" + "H" * 24),
            ("bearer-token", "Bearer " + "I" * 24),
            (
                "jwt-like-token",
                "eyJ" + "hbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" + "."
                + "eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIn0" + "."
                + "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c",
            ),
            ("generic-secret-assignment", 'api_key="' + "J" * 12 + '"'),
            ("aws-access-key-id", "AK" + "IA" + "D" * 16),
            ("private-key-block", "-----BEGIN " + "PRIVATE KEY-----"),
            ("email-like string", "person" + "@" + "example.com"),
            ("China-mobile-like digit sequence", "138" + "0013" + "8000"),
            ("18-digit ID-like sequence", "110105" + "19491231" + "123X"),
            ("private IPv4 address", "192." + "168.1.20"),
            ("windows-user-profile", "C:" + "\\Users\\" + "someone\\file.txt"),
            ("posix-home-user", "/" + "home/" + "someone/file"),
            ("posix-root-or-mount", "/" + "root/" + ".ssh/config"),
            ("tilde-path", "~/" + ".ssh/id_ed25519"),
            ("windows-env-profile", "%" + "USERPROFILE%" + "\\file"),
            ("UNC/network path", "\\\\" + "server\\" + "share\\file"),
            ("env-secret-assignment", "AWS_SECRET_ACCESS_KEY=" + "E" * 24),
            ("database-url-credentials", "postgres" + "://user:" + "secretpw@host/db"),
            ("absolute Windows path", "D:" + "\\project\\file.txt"),
        ]
        for expected, probe in probes:
            errors = guard._scan_text("probe.txt", probe)
            self.assertTrue(
                any(expected in err for err in errors),
                f"guard did not flag synthetic probe for {expected!r}: {errors}",
            )
        broken = guard._scan_html_links("probe.html", '<a href="missing-local-page.html">x</a>', ROOT)
        self.assertTrue(any("broken local HTML link" in err for err in broken), broken)

    def test_pii_inside_hex_digests_is_not_flagged_but_standalone_is(self) -> None:
        guard = _load_guard()
        # A SHA-256 digest that happens to contain a phone-like 11-digit run.
        digest = "147" + "89260613" + "abcdef0123456789" * 3
        self.assertGreaterEqual(len(digest), 32)
        self.assertEqual(guard._scan_text("report.json", f'"manifest_sha256": "{digest}"'), [])
        self.assertEqual(guard._scan_text("sums.txt", f"{digest}  delivery_manifest.json"), [])
        # The same run outside a digest is still reported (redacted).
        standalone = "1" + "47" + "89260613"
        errors = guard._scan_text("notes.txt", f"contact: {standalone}")
        self.assertTrue(any("China-mobile-like" in err for err in errors), errors)


if __name__ == "__main__":
    unittest.main()
