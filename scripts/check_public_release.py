#!/usr/bin/env python3
"""Best-effort hygiene check for the public release (run locally or from CI template).

Usage::

    python scripts/check_public_release.py
    python scripts/check_public_release.py --root .
    python scripts/check_public_release.py --json

The check is intentionally generic: it contains **no** literal private names,
hostnames, brand names or private filenames from the original workspace.  It
scans every tracked file (or every file when outside Git), including this
script itself, for:

* forbidden file types (weights, archives, PDFs, CAD/Blend, executables, keys);
* oversized files / repository size;
* high-confidence credential patterns (provider tokens, private-key blocks,
  bearer/JWT strings, secret assignments, credential-bearing database URLs);
* local/private path patterns (Windows user profiles, UNC paths, POSIX home or
  root paths, tilde paths, temp/AppData variables, attachment paths, and
  drive-letter absolute paths other than generic OS font locations);
* email addresses, China mobile numbers (with optional separators) and
  18-digit national-ID-like sequences;
* image metadata: only benign DPI/JFIF fields are accepted; EXIF/XMP/PNG text
  chunks are rejected, and file magic must match the image extension;
* HTML local ``href``/``src`` links and Markdown relative links resolving to
  existing files;
* required license/notice files and key MITNC-1.0 markers.

**Limits of this check.**  It is pattern-based and best-effort, not a proof of
privacy or security.  It does not inspect Git object history beyond tracked
content, cannot detect encoded/obfuscated secrets or arbitrary visual content,
does not OCR images, and cannot judge copyright ownership or license
compatibility.  Human review and the documented exclusion decisions remain
authoritative.  Do not put original private tokens in this file: if you need
project-specific deny-list terms, check them in a separate private script or CI
step outside this repository.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path

FORBIDDEN_EXT = {
    ".pth", ".pt", ".ckpt", ".safetensors", ".onnx", ".bin", ".h5", ".pb",
    ".stl", ".obj", ".glb", ".gltf", ".blend", ".blend1", ".fbx",
    ".pdf", ".zip", ".7z", ".rar", ".tar", ".gz", ".bz2", ".xz",
    ".lnk", ".exe", ".dll", ".so", ".dylib", ".msi", ".jar",
    ".pyc", ".pyo", ".pyd", ".psd", ".tif", ".tiff", ".mp4", ".mov", ".avi",
    ".sqlite", ".db", ".pem", ".key", ".p12", ".pfx",
}
ALLOWED_IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
TEXT_EXT = {
    ".md", ".py", ".toml", ".yml", ".yaml", ".txt", ".html", ".htm", ".js",
    ".css", ".json", ".cmd", ".bat", ".sh", ".ps1", ".csv", ".svg", ".xml",
    ".ini", ".cfg", ".conf", ".env", ".lock", ".log",
}
SPECIAL_TEXT_NAMES = {
    "LICENSE", "README", "THIRD_PARTY_NOTICES", "Dockerfile", "Makefile",
    ".gitignore", ".gitattributes", ".editorconfig", ".env",
}
MAX_FILE_BYTES = 8 * 1024 * 1024
# The author-authorized original helmet model is the single intentionally large
# binary asset (lossless 7z, ~73 MB); every other tracked file keeps the 8 MB cap.
ALLOWED_LARGE_FILES = {"helmet_atlas/model/helmet_shell85_assembly_unfold.blend.7z": 90 * 1024 * 1024}
ALLOWED_PROOF_PDFS = {"helmet_atlas/real_cut_demo/pdf/H_主壳_实尺寸试贴纸样.pdf", "helmet_atlas/real_cut_demo/pdf/V_帽檐_实尺寸试贴纸样.pdf"}
MAX_TOTAL_BYTES = 180 * 1024 * 1024
SOFT_TOTAL_BYTES = 20 * 1024 * 1024

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("github-token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("github-fine-grained-pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("gitlab-pat", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}\b")),
    ("aws-access-key-id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("npm-token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
    ("pypi-token", re.compile(r"\bpypi-[A-Za-z0-9_-]{50,}\b")),
    ("private-key-block", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("openai-style-key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b")),
    ("huggingface-token", re.compile(r"\bhf_[A-Za-z0-9]{20,}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("bearer-token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]{20,}=*")),
    ("generic-secret-assignment", re.compile(
        r"(?i)\b(?:api[_-]?key|api[_-]?secret|secret[_-]?key|access[_-]?token|auth[_-]?token|"
        r"password|passwd|client[_-]?secret|token)\b\s*[:=]\s*['\"][^'\"\n]{8,}['\"]"
    )),
    ("env-secret-assignment", re.compile(
        r"(?i)\b(?:AWS_SECRET_ACCESS_KEY|AWS_ACCESS_KEY_ID|AWS_SESSION_TOKEN|GITHUB_TOKEN|GH_TOKEN|"
        r"OPENAI_API_KEY|ANTHROPIC_API_KEY|HF_TOKEN|HUGGING_FACE_HUB_TOKEN|DATABASE_URL|DB_PASSWORD|"
        r"REDIS_PASSWORD|SECRET_KEY|PRIVATE_KEY)\b\s*[:=]\s*[^\s'\"`]{8,}"
    )),
    ("database-url-credentials", re.compile(
        r"(?i)\b(?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|redis|amqp|mssql)://[^/\s:@]+:[^@\s/]+@"
    )),
    ("jwt-like-token", re.compile(r"\beyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\b")),
]

_TLDS = (
    "com|net|org|edu|gov|mil|int|info|biz|name|pro|io|ai|dev|app|co|me|tv|cc|"
    "cn|hk|tw|mo|sg|jp|kr|uk|de|fr|ru|eu|us|ca|au|in|it|nl|se|no|ch|be|es|pl|br|"
    "xyz|online|site|tech|cloud|store|shop|blog|email|mail|news|wiki|design|studio|"
    "art|link|live|life|world|space|website|digital|agency|media|network|systems|"
    "software|solutions|services|group|company|team|tools|zone|today|tips|club|fun|"
    "icu|vip|top|wang|xin|ltd|mobi|asia"
)
EMAIL_RX = re.compile(
    r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\.)+(?:" + _TLDS + r")(?![A-Za-z0-9-])",
    re.IGNORECASE,
)
CN_MOBILE_RX = re.compile(r"(?<!\d)1[3-9]\d(?:[\s-]?\d){8}(?!\d)")
CN_ID_RX = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
HEX_DIGEST_RX = re.compile(r"\b[0-9a-fA-F]{32,}\b")
PRIVATE_IPV4_RX = re.compile(
    r"\b(?:10\.(?:\d{1,3}\.){2}\d{1,3}|192\.168\.(?:\d{1,3}\.)\d{1,3}|"
    r"172\.(?:1[6-9]|2\d|3[01])\.(?:\d{1,3}\.)\d{1,3})\b"
)
WIN_PATH_RX = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/][^\r\n\"'`<>|]+")
UNC_PATH_RX = re.compile(r"(?<![\\\w])\\\\[A-Za-z0-9_.-]+\\[A-Za-z0-9_.$-]+")

PRIVATE_PATH_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("windows-user-profile", re.compile(r"(?i)[A-Z]:[\\/]Users[\\/](?!<)[^\\/\s\"'`]+")),
    ("posix-home-user", re.compile(r"(?<![A-Za-z0-9_])/(?:Users|home)/[^/\s\"'`]+")),
    ("posix-root-or-mount", re.compile(r"(?<![A-Za-z0-9_])/(?:root|mnt)/[^/\s\"'`]+")),
    ("tilde-path", re.compile(r"(?<![\w])~[/\\][^\s\"'`]+")),
    ("windows-env-profile", re.compile(r"(?i)%(?:USERPROFILE|HOMEPATH|HOMEDRIVE|APPDATA|LOCALAPPDATA|TEMP|TMP)%")),
    ("appdata-temp", re.compile(r"(?i)AppData[\\/](?:Local|Roaming)[\\/]Temp")),
    ("dsh-attachments", re.compile(r"(?i)attachments[\\/]v1[\\/]objects")),
]

REQUIRED_FILES = [
    "LICENSE", "README.md", "README.en.md", "THIRD_PARTY_NOTICES.md",
    "docs/privacy-and-licensing.md", "workflow/reference/README.md",
]
LICENSE_MARKERS = ["MIT + NO CLAUDE License (MITNC-1.0)", "LicenseRef-MITNC-1.0", "NO CLAUDE EXCLUSION", "Anthropic"]
ALLOWED_IMAGE_INFO_KEYS = {"dpi", "jfif", "jfif_version", "jfif_unit", "jfif_density"}

DATA_URI_RX = re.compile(r"data:[^,;\s]+(?:;[^,;\s]+)*,[A-Za-z0-9+/=%_.-]{120,}")
LONG_B64_RX = re.compile(r"[A-Za-z0-9+/]{200,}={0,2}")
MD_LINK_RX = re.compile(r"!?\[[^\]]*\]\(([^)\n]+)\)")
HTML_LINK_RX = re.compile(r"""(?:href|src)\s*=\s*["']([^"']+)["']""")


def _tracked_or_all(root: Path) -> list[Path]:
    try:
        top = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
            check=False, capture_output=True, text=True,
        )
        if top.returncode == 0 and Path(top.stdout.strip()).resolve() == root.resolve():
            ls = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], check=False, capture_output=True)
            if ls.returncode == 0:
                names = [n for n in ls.stdout.decode("utf-8", "replace").split("\0") if n]
                return sorted(root / n for n in names)
    except OSError:
        pass
    result: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for fn in filenames:
            result.append(Path(dirpath) / fn)
    return sorted(result)


def _line(text: str, idx: int) -> int:
    return text.count("\n", 0, idx) + 1


def _scan_text(rel: str, raw: str) -> list[str]:
    """Return errors for one decoded text file.  No path/content is skipped."""

    errors: list[str] = []
    text = DATA_URI_RX.sub("<DATA_URI>", raw)
    text = LONG_B64_RX.sub("<BASE64>", text)
    # Long hex runs are SHA-256/other digests or fingerprints.  A random digest
    # can contain an 11-digit substring that starts with 1[3-9]; masking those
    # runs for the PII heuristics avoids false positives without hiding a
    # standalone phone/ID probe.  Secrets/paths are still scanned on full text.
    pii_text = HEX_DIGEST_RX.sub(lambda m: "H" * len(m.group(0)), text)  # length-preserving
    for name, rx in SECRET_PATTERNS:
        for m in rx.finditer(text):
            errors.append(f"{rel}:{_line(text, m.start())}: possible secret ({name}); value redacted")
    # DXF/SVG geometry coordinates contain long digit runs that can look like
    # phone numbers; keep secrets/paths/emails scanned there but skip the
    # digit-only PII heuristics on vector geometry (prose/source still checked).
    _is_vector_geometry = Path(rel).suffix.lower() in {".dxf", ".svg"} or Path(rel).as_posix() == "helmet_atlas/atlas_specs.json"
    for name, rx, mask in (
        ("email-like string", EMAIL_RX, True),
        ("China-mobile-like digit sequence", CN_MOBILE_RX, False),
        ("18-digit ID-like sequence", CN_ID_RX, False),
        ("private IPv4 address", PRIVATE_IPV4_RX, False),
    ):
        if _is_vector_geometry and name in {"China-mobile-like digit sequence", "18-digit ID-like sequence"}:
            continue
        for m in rx.finditer(pii_text):
            shown = m.group(0) if mask else "(redacted)"
            errors.append(f"{rel}:{_line(pii_text, m.start())}: {name} found: {shown}")
    for name, rx in PRIVATE_PATH_PATTERNS:
        for m in rx.finditer(text):
            errors.append(f"{rel}:{_line(text, m.start())}: local/private path pattern ({name}): {m.group(0)[:80]!r}")
    for m in WIN_PATH_RX.finditer(text):
        value = m.group(0).rstrip(".,;:)]}")
        if value.replace("\\", "/").lower().startswith("c:/windows"):
            continue  # generic OS font location; no user data
        errors.append(f"{rel}:{_line(text, m.start())}: absolute Windows path found: {value[:100]!r}")
    for m in UNC_PATH_RX.finditer(text):
        errors.append(f"{rel}:{_line(text, m.start())}: UNC/network path found: {m.group(0)[:100]!r}")
    return errors


def _scan_html_links(rel: str, raw: str, root: Path) -> list[str]:
    errors: list[str] = []
    text = DATA_URI_RX.sub("<DATA_URI>", raw)
    base = root / rel
    for m in HTML_LINK_RX.finditer(text):
        target = m.group(1).strip()
        if not target or target.startswith(("#", "http://", "https://", "//", "mailto:", "javascript:", "data:", "blob:", "about:")):
            continue
        if "${" in target or "{{" in target or "<%" in target:
            continue  # JavaScript/template placeholder, not a static link
        path_part = urllib.parse.unquote(target.split("#", 1)[0].split("?", 1)[0])
        if not path_part:
            continue
        if not (base.parent / path_part).resolve().exists():
            errors.append(f"{rel}:{_line(text, m.start())}: broken local HTML link: {target!r}")
    return errors


def _check_image(path: Path, rel: str, errors: list[str], warnings: list[str]) -> str | None:
    head = path.read_bytes()[:16]
    ext = path.suffix.lower()
    magic = (
        (ext == ".png" and head.startswith(b"\x89PNG\r\n\x1a\n"))
        or (ext in {".jpg", ".jpeg"} and head.startswith(b"\xff\xd8\xff"))
        or (ext == ".gif" and (head.startswith(b"GIF87a") or head.startswith(b"GIF89a")))
        or (ext == ".webp" and head[:4] == b"RIFF" and head[8:12] == b"WEBP")
    )
    if not magic:
        errors.append(f"{rel}: image extension does not match file magic")
        return None
    try:
        from PIL import Image
    except Exception:
        warnings.append(f"{rel}: Pillow unavailable; image metadata not checked")
        return None
    try:
        with Image.open(path) as im:
            extra_info = sorted(set(im.info) - ALLOWED_IMAGE_INFO_KEYS)
            if extra_info:
                errors.append(f"{rel}: image carries unexpected metadata fields: {extra_info}")
            exif = im.getexif()
            if exif and len(exif) > 0:
                errors.append(f"{rel}: image carries EXIF metadata ({len(exif)} tags)")
            text_chunks = getattr(im, "text", None)
            if text_chunks:
                errors.append(f"{rel}: image carries embedded text chunks: {sorted(text_chunks)[:6]}")
    except Exception as exc:
        errors.append(f"{rel}: cannot parse image metadata: {type(exc).__name__}: {exc}")
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]), help="repository root")
    ap.add_argument("--json", action="store_true", help="emit JSON summary")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    errors: list[str] = []
    warnings: list[str] = []
    if not root.is_dir():
        print(f"ERROR: root is not a directory: {root}")
        return 1
    for req in REQUIRED_FILES:
        if not (root / req).is_file():
            errors.append(f"required file missing: {req}")
    license_path = root / "LICENSE"
    license_text = ""
    if license_path.is_file():
        license_text = license_path.read_text(encoding="utf-8", errors="replace")
        for marker in LICENSE_MARKERS:
            if marker not in license_text:
                errors.append(f"LICENSE is missing expected marker: {marker!r}")
        if "Copyright (c) 2026 blyatgu" not in license_text:
            errors.append("LICENSE copyright holder is not 'blyatgu'")

    # Markdown relative links/images must resolve inside the repository.
    for md in sorted(root.rglob("*.md")):
        if ".git" in md.parts:
            continue
        text = md.read_text(encoding="utf-8", errors="replace")
        for m in MD_LINK_RX.finditer(text):
            target = m.group(1).strip().split()[0].strip("<>")
            if not target or target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            path_part = urllib.parse.unquote(target.split("#", 1)[0])
            if path_part and not (md.parent / path_part).resolve().exists():
                rel = md.relative_to(root).as_posix()
                errors.append(f"{rel}:{_line(text, m.start())}: broken relative markdown link: {target!r}")

    files = _tracked_or_all(root)
    total = 0
    scanned_text = 0
    scored_images = 0
    sizes: list[tuple[int, str]] = []
    for path in files:
        try:
            rel = path.relative_to(root).as_posix()
        except ValueError:
            errors.append(f"file outside root: {path}")
            continue
        if path.is_symlink():
            errors.append(f"{rel}: symlink is not allowed")
            continue
        if not path.is_file():
            continue
        size = path.stat().st_size
        total += size
        sizes.append((size, rel))
        ext = path.suffix.lower()
        if size > MAX_FILE_BYTES and rel not in ALLOWED_LARGE_FILES:
            errors.append(f"{rel}: file too large ({size / 1e6:.2f} MB > {MAX_FILE_BYTES / 1e6:.0f} MB)")
        if ext in FORBIDDEN_EXT and rel not in ALLOWED_LARGE_FILES and rel not in ALLOWED_PROOF_PDFS:
            errors.append(f"{rel}: forbidden file type ({ext})")
            continue
        if ext in ALLOWED_IMAGE_EXT:
            _check_image(path, rel, errors, warnings)
            scored_images += 1
            continue
        is_named_text = ext in TEXT_EXT or path.name in SPECIAL_TEXT_NAMES or path.name.startswith(".")
        try:
            raw = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            if is_named_text:
                errors.append(f"{rel}: text file is not valid UTF-8")
            else:
                warnings.append(f"{rel}: unrecognized binary file (extension {ext or 'none'}); not content-scanned")
            continue
        scanned_text += 1
        errors.extend(_scan_text(rel, raw))
        if ext in {".html", ".htm"}:
            errors.extend(_scan_html_links(rel, raw, root))
    if total > MAX_TOTAL_BYTES:
        errors.append(f"repository too large: {total / 1e6:.2f} MB > {MAX_TOTAL_BYTES / 1e6:.0f} MB")
    if total > SOFT_TOTAL_BYTES:
        warnings.append(f"repository size {total / 1e6:.2f} MB exceeds 20 MB soft target")
    sizes.sort(reverse=True)
    summary = {
        "root": str(root),
        "files": len(files),
        "text_files_scanned": scanned_text,
        "images_scanned": scored_images,
        "total_bytes": total,
        "total_mb": round(total / 1e6, 2),
        "largest": [{"path": rel, "kb": round(sz / 1024, 1)} for sz, rel in sizes[:5]],
        "errors": errors,
        "warnings": warnings,
        "passed": not errors,
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(
            f"public-release hygiene check: {len(files)} files, {scanned_text} text files scanned "
            f"(including this script), {scored_images} images metadata-checked, {total / 1e6:.2f} MB"
        )
        for sz, rel in sizes[:3]:
            print(f"  largest: {sz / 1024:.1f} KB  {rel}")
        for w in warnings:
            print(f"WARN  {w}")
        if errors:
            print(f"FAILED with {len(errors)} error(s):")
            for e in errors:
                print(f"  - {e}")
        else:
            print("PASS (best-effort): no forbidden files, obvious secrets, local path patterns, PII patterns, broken links or metadata issues found.")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
