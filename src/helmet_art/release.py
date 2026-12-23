"""Stage 6 — runnable release packaging, self-check, archive verification and rollback.

This is the runnable, redistributable equivalent of the private project's
one-off delivery scripts (``09_组装交付.py``, ``11_重出r2.py``,
``12_收尾r2.py``, ``交付自检.py``; kept reference-only under
``workflow/reference/release/``).

Design rules learned from the original packaging incident:

* never build an archive by walking the destination directory that contains the
  archive itself — take an explicit, filtered file list first;
* exclude ``*.zip`` / ``*.partial`` / temporary files; write to a temp archive
  and replace atomically only after ``testzip()`` and entry-set checks pass;
* a delivery manifest records size + SHA-256 of every file; ``SHA256SUMS.txt``
  is a conventional companion; a self-check re-hashes the tree and an extracted
  archive copy;
* promotion is transactional: the previous live release is moved to a backup
  first, the candidate is promoted, verified, and restored on failure; an
  explicit rollback swaps the backup back in and verifies it.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

MANIFEST_NAME = "delivery_manifest.json"
SUMS_NAME = "SHA256SUMS.txt"
SKIP_NAMES = {".DS_Store", "Thumbs.db", "__pycache__", ".git"}
SKIP_SUFFIXES = {".zip", ".partial", ".tmp", ".pyc", ".pyo"}
ZIP_TIMESTAMP = (2026, 12, 22, 0, 0, 0)


class ReleaseError(RuntimeError):
    """Raised when packaging, verification or rollback fails."""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _included_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if any(part in SKIP_NAMES for part in rel.parts):
            continue
        if p.is_symlink():
            raise ReleaseError(f"symlink not allowed in release: {rel.as_posix()}")
        if p.is_file() and p.suffix.lower() not in SKIP_SUFFIXES:
            files.append(p)
    return files


def _copy_payload(source_dir: Path, dest_dir: Path) -> None:
    dest_dir.mkdir(parents=True, exist_ok=False)
    for src in _included_files(source_dir):
        rel = src.relative_to(source_dir)
        dst = dest_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def build_release(
    source_dir: str | Path,
    dest_dir: str | Path,
    *,
    name: str = "helmet-art-demo",
    version: str = "1.0.0",
    archive_path: str | Path | None = None,
) -> dict[str, Any]:
    """Copy filtered payload, write manifest/checksums, build and verify a zip."""

    source = Path(source_dir).resolve()
    dest = Path(dest_dir).resolve()
    if dest.exists():
        raise ReleaseError(f"release destination already exists: {dest}")
    if not source.is_dir():
        raise ReleaseError(f"source payload directory missing: {source}")
    _copy_payload(source, dest)
    files: list[dict[str, Any]] = []
    for p in sorted(dest.rglob("*")):
        if not p.is_file() or p.name in {MANIFEST_NAME, SUMS_NAME}:
            continue
        rel = p.relative_to(dest).as_posix()
        top = rel.split("/", 1)[0]
        files.append(
            {
                "path": rel,
                "size": p.stat().st_size,
                "sha256": sha256_file(p),
                "group": top if "/" in rel else "root",
            }
        )
    manifest = {
        "schema": "helmet-delivery-manifest/1",
        "name": name,
        "version": version,
        "generated": "2026-12-22",
        "note": "Synthetic demo release; first-party code/docs/demo assets only. MITNC-1.0 (source-available, not OSI).",
        "file_count": len(files),
        "total_bytes": sum(f["size"] for f in files),
        "files": files,
    }
    (dest / MANIFEST_NAME).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    sum_paths = [f["path"] for f in files] + [MANIFEST_NAME]
    sums = []
    for rel in sorted(sum_paths):
        sums.append(f"{sha256_file(dest / rel)}  {rel}")
    (dest / SUMS_NAME).write_text("\n".join(sums) + "\n", encoding="utf-8")
    report = self_check(dest)
    if not report["passed"]:
        raise ReleaseError("fresh release failed self-check: " + "; ".join(report["errors"][:5]))

    arc = Path(archive_path).resolve() if archive_path else dest.parent / f"{name}_{version}.zip"
    arc.parent.mkdir(parents=True, exist_ok=True)
    if arc.exists():
        raise ReleaseError(f"archive already exists: {arc}")
    tmp = arc.with_suffix(arc.suffix + ".partial")
    # Explicit list first: the archive and its .partial never enter the entry set.
    entries = _included_files(dest) + [dest / MANIFEST_NAME, dest / SUMS_NAME]
    rel_names = sorted({p.relative_to(dest).as_posix() for p in entries})
    if any(n.endswith((".zip", ".partial")) for n in rel_names):
        raise ReleaseError("archive/partial entry leaked into release entry list")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as zf:
            for rel in rel_names:
                info = zipfile.ZipInfo(rel, date_time=ZIP_TIMESTAMP)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                with open(dest / rel, "rb") as fh:
                    zf.writestr(info, fh.read())
        with zipfile.ZipFile(tmp) as zf:
            bad = zf.testzip()
            if bad is not None:
                raise ReleaseError(f"zip CRC failure at {bad}")
            names = zf.namelist()
            if len(names) != len(set(names)):
                raise ReleaseError("zip contains duplicate entry names")
            if sorted(names) != rel_names:
                raise ReleaseError("zip entry set differs from explicit file list")
        os.replace(tmp, arc)
    finally:
        if tmp.exists():
            tmp.unlink()
    extracted = verify_archive(arc)
    return {
        "name": name,
        "version": version,
        "release_dir": str(dest),
        "manifest_sha256": sha256_file(dest / MANIFEST_NAME),
        "self_check": report,
        "archive": {
            "path": str(arc),
            "file": arc.name,
            "bytes": arc.stat().st_size,
            "sha256": sha256_file(arc),
            "entries": len(rel_names),
        },
        "archive_verification": extracted,
        "passed": bool(report["passed"] and extracted["passed"]),
    }


def self_check(root_dir: str | Path) -> dict[str, Any]:
    """Re-hash a release directory against its manifest and SHA256SUMS."""

    root = Path(root_dir).resolve()
    errors: list[str] = []
    manifest_path = root / MANIFEST_NAME
    if not manifest_path.is_file():
        return {"root": str(root), "passed": False, "errors": [f"{MANIFEST_NAME} missing"], "checked_files": 0, "checked_bytes": 0}
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"root": str(root), "passed": False, "errors": [f"manifest unreadable: {exc}"], "checked_files": 0, "checked_bytes": 0}
    if manifest.get("schema") != "helmet-delivery-manifest/1":
        errors.append(f"unexpected manifest schema: {manifest.get('schema')!r}")
    entries = manifest.get("files") or []
    listed = set()
    checked_bytes = 0
    for item in entries:
        rel = str(item.get("path", ""))
        listed.add(rel)
        p = root / rel
        if not p.is_file():
            errors.append(f"missing file: {rel}")
            continue
        size = p.stat().st_size
        checked_bytes += size
        if size != item.get("size"):
            errors.append(f"size mismatch: {rel} ({size} != {item.get('size')})")
        elif sha256_file(p) != item.get("sha256"):
            errors.append(f"SHA-256 mismatch: {rel}")
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    allowed_extra = {MANIFEST_NAME, SUMS_NAME}
    extras = sorted(actual - listed - allowed_extra)
    if extras:
        errors.append(f"unlisted file(s) in release: {extras[:5]}")
    if len(entries) != manifest.get("file_count"):
        errors.append("file_count does not match manifest entries")
    if sum(int(i.get("size", 0)) for i in entries) != manifest.get("total_bytes"):
        errors.append("total_bytes does not match manifest entries")
    sums_path = root / SUMS_NAME
    if not sums_path.is_file():
        errors.append(f"{SUMS_NAME} missing")
    else:
        seen = set()
        for line in sums_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            parts = line.split("  ", 1)
            if len(parts) != 2:
                errors.append(f"malformed {SUMS_NAME} line")
                continue
            digest, rel = parts
            seen.add(rel)
            fp = root / rel
            if not fp.is_file():
                errors.append(f"{SUMS_NAME} references missing file: {rel}")
            elif sha256_file(fp) != digest:
                errors.append(f"{SUMS_NAME} digest mismatch: {rel}")
        if seen != listed | {MANIFEST_NAME}:
            errors.append(f"{SUMS_NAME} set differs from manifest + {MANIFEST_NAME}")
    return {
        "root": str(root),
        "passed": not errors,
        "errors": errors,
        "checked_files": len(entries) - len([e for e in errors if e.startswith("missing file")]),
        "checked_bytes": checked_bytes,
        "manifest_sha256": sha256_file(manifest_path),
    }


def verify_archive(archive: str | Path, extract_dir: str | Path | None = None) -> dict[str, Any]:
    """Safely extract a release archive to a fresh directory and self-check it."""

    arc = Path(archive).resolve()
    own_tmp = extract_dir is None
    if own_tmp:
        target = Path(tempfile.mkdtemp(prefix="helmet_release_extract_"))
    else:
        target = Path(extract_dir).resolve()
        if target.exists():
            raise ReleaseError(f"extract directory must not exist: {target}")
        target.mkdir(parents=True)
    try:
        with zipfile.ZipFile(arc) as zf:
            bad = zf.testzip()
            if bad is not None:
                raise ReleaseError(f"archive CRC failure at {bad}")
            names = zf.namelist()
            if len(names) != len(set(names)):
                raise ReleaseError("archive contains duplicate names")
            for name in names:
                pp = PurePosixPath(name)
                if pp.is_absolute() or ".." in pp.parts or "\\" in name:
                    raise ReleaseError(f"unsafe archive entry: {name!r}")
            zf.extractall(target)
        report = self_check(target)
        return {"archive": str(arc), "archive_sha256": sha256_file(arc), "passed": report["passed"], "self_check": report}
    finally:
        if own_tmp:
            shutil.rmtree(target, ignore_errors=True)


def promote_release(candidate_dir: str | Path, live_dir: str | Path, backup_dir: str | Path | None = None) -> dict[str, Any]:
    """Transactionally promote a candidate directory to the live slot.

    Existing live content is moved to ``backup_dir`` first.  If promotion or
    post-promotion self-check fails, the backup is restored.
    """

    candidate = Path(candidate_dir).resolve()
    live = Path(live_dir).resolve()
    backup = Path(backup_dir).resolve() if backup_dir else live.with_name(live.name + "_previous")
    pre = self_check(candidate)
    if not pre["passed"]:
        raise ReleaseError("candidate is not self-consistent: " + "; ".join(pre["errors"][:5]))
    if backup.exists():
        raise ReleaseError(f"backup slot already exists: {backup}")
    had_live = live.exists()
    if had_live:
        backup.parent.mkdir(parents=True, exist_ok=True)
        os.replace(live, backup)
    try:
        live.parent.mkdir(parents=True, exist_ok=True)
        os.replace(candidate, live)
        post = self_check(live)
        if not post["passed"]:
            raise ReleaseError("promoted release failed self-check: " + "; ".join(post["errors"][:5]))
    except Exception:
        if live.exists():
            shutil.rmtree(live, ignore_errors=True)
        if had_live and backup.exists():
            os.replace(backup, live)
        raise
    return {"passed": True, "live": str(live), "backup": str(backup) if had_live else None, "self_check": post}


def rollback_release(live_dir: str | Path, backup_dir: str | Path) -> dict[str, Any]:
    """Restore the backup as live and verify it; keep the bad live aside in a failed slot."""

    live = Path(live_dir).resolve()
    backup = Path(backup_dir).resolve()
    if not backup.is_dir():
        raise ReleaseError(f"backup not found: {backup}")
    pre = self_check(backup)
    if not pre["passed"]:
        raise ReleaseError("backup is not self-consistent; refusing rollback")
    failed_slot = live.with_name(live.name + "_failed")
    if failed_slot.exists():
        shutil.rmtree(failed_slot)
    if live.exists():
        os.replace(live, failed_slot)
    os.replace(backup, live)
    report = self_check(live)
    return {"passed": bool(report["passed"]), "live": str(live), "failed_slot": str(failed_slot) if failed_slot.exists() else None, "self_check": report}


def exercise_release_workflow(
    payload_dir: str | Path,
    work_dir: str | Path,
    *,
    name: str = "helmet-art-demo",
    version_baseline: str = "1.0.0",
    version_candidate: str = "1.1.0",
) -> dict[str, Any]:
    """End-to-end packaging drill: build v1, promote, build v2, promote, rollback to v1."""

    src = Path(payload_dir).resolve()
    work = Path(work_dir).resolve()
    work.mkdir(parents=True, exist_ok=True)
    release_work = work / "release"
    if release_work.exists():
        shutil.rmtree(release_work)
    release_work.mkdir(parents=True)
    v1 = build_release(src, release_work / "build_v1", name=name, version=version_baseline, archive_path=release_work / f"{name}_{version_baseline}.zip")
    live = release_work / "live"
    previous = release_work / "previous"
    p1 = promote_release(release_work / "build_v1", live)
    v2 = build_release(src, release_work / "build_v2", name=name, version=version_candidate, archive_path=release_work / f"{name}_{version_candidate}.zip")
    p2 = promote_release(release_work / "build_v2", live, previous)
    live_after_promote = self_check(live)
    version_after_promote = json.loads((live / MANIFEST_NAME).read_text(encoding="utf-8"))["version"]
    rolled = rollback_release(live, previous)
    live_after_rollback = self_check(live)
    restored_version = json.loads((live / MANIFEST_NAME).read_text(encoding="utf-8"))["version"]
    return {
        "schema": "helmet-release-drill/1",
        "name": name,
        "baseline": {"version": version_baseline, "archive_bytes": v1["archive"]["bytes"], "archive_sha256": v1["archive"]["sha256"],
                     "entries": v1["archive"]["entries"], "archive_verified": v1["archive_verification"]["passed"],
                     "manifest_sha256": v1["manifest_sha256"]},
        "candidate": {"version": version_candidate, "archive_bytes": v2["archive"]["bytes"], "archive_sha256": v2["archive"]["sha256"],
                      "entries": v2["archive"]["entries"], "archive_verified": v2["archive_verification"]["passed"],
                      "manifest_sha256": v2["manifest_sha256"]},
        "promote_v1_passed": p1["passed"],
        "promote_v2_passed": p2["passed"],
        "live_after_promote": {"passed": live_after_promote["passed"], "version": version_after_promote},
        "rollback": {"passed": rolled["passed"], "live_after_rollback_passed": live_after_rollback["passed"],
                     "restored_version": restored_version,
                     "failed_slot_present": (release_work / "live_failed").is_dir()},
        "passed": bool(v1["passed"] and v2["passed"] and p1["passed"] and p2["passed"] and rolled["passed"]
                       and live_after_rollback["passed"]
                       and restored_version == version_baseline and version_after_promote == version_candidate),
        "live": str(live),
        "archive_baseline": v1["archive"]["path"],
        "archive_candidate": v2["archive"]["path"],
    }
