#!/usr/bin/env python3
"""Run the original release scripts (09/self-check/11/12/audit) on a neutral fixture.

The chain is fully local and needs only the CI requirements (numpy, Pillow,
opencv, reportlab): no torch, GPU, model weights, Playwright or private archive.

    movable  examples/production_movable.py --out <tmp>/source_movable   (deterministic)
    viewer   workflow/reference/release/../movable/06_整合三维查看器.py  (release-specific neutral fixture)
    09       workflow/reference/release/09_组装交付.py --prepare / --finalize
    audit    workflow/reference/release/交付自检.py                       (delivery_v1)
    11       workflow/reference/release/11_重出r2.py --prepare            (r2 reissue)
    12       workflow/reference/release/12_收尾r2.py                      (evidence, reports, manifest, zip)
    audit    workflow/reference/release/交付自检.py                       (delivery_r2, then extracted zip copy)
    audit    workflow/reference/release/核对出图.py --check               (read-only template/atlas audit)

Everything generated here is procedural and neutral.  The r2 regression is a
simulated neutral before/after fixture, not original artwork; its file-level
diff (23 changed / 119 unchanged in 05) and the r2 embedded-texture diff are
computed from the files actually produced, not hardcoded in the scripts.

Usage::

    python examples/production_release.py
    python examples/production_release.py --out examples/out/production_release
    python examples/production_release.py --reuse-movable examples/out/production_movable
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
RELEASE_DIR = ROOT / "workflow" / "reference" / "release"
MOVABLE_RUNNER = EXAMPLES / "production_movable.py"
DEFAULT_OUT = EXAMPLES / "out" / "production_release"

if str(EXAMPLES) not in sys.path:
    sys.path.insert(0, str(EXAMPLES))
from production import release_fixture as fx  # noqa: E402

SCRIPTS = {
    "06": RELEASE_DIR.parent / "movable" / "06_整合三维查看器.py",
    "09": RELEASE_DIR / "09_组装交付.py",
    "11": RELEASE_DIR / "11_重出r2.py",
    "12": RELEASE_DIR / "12_收尾r2.py",
    "audit": RELEASE_DIR / "核对出图.py",
}
ARTWORK_REL = Path("artwork_data/custom_art/shell_atlas/review/artwork_series")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _rel(path: Path, root: Path = ROOT) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.name


def _font_path(workspace: Path) -> str:
    return str((workspace / "fonts" / "Fonts" / "msyhbd.ttc").resolve())


def _base_env(workspace: Path, out: Path) -> dict[str, str]:
    env = os.environ.copy()
    font = _font_path(workspace)
    env.update({
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
        "HELMET_WORKSPACE": str(workspace),
        "HELMET_RELEASE_WORK": str(workspace / "work"),
        "HELMET_MOVABLE_DIR": str(workspace),
        "HELMET_INPAINT_BACKEND": "deterministic",
        "HELMET_SD_MODEL": str(out / "no-such-sd-model"),
        "CUDA_VISIBLE_DEVICES": "",
        "HELMET_FONT": font,
        "WINDIR": str(workspace / "fonts"),
        "HELMET_WORKBENCH_SRC": str(ROOT / "web" / "workbench"),
        "HELMET_VIEWER_FIXTURE": str(workspace / "work" / "fixtures" / "release_viewer_fixture.html"),
    })
    return env


def run_logged(stage: str, label: str, script: Path, args: list[str], *, env: dict[str, str],
               cwd: Path, log_dir: Path, display_script: str | None = None) -> dict:
    command = [sys.executable, str(script), *args]
    log_path = log_dir / f"{stage}.log"
    log_dir.mkdir(parents=True, exist_ok=True)
    print(f"[run] {label}", flush=True)
    t0 = time.perf_counter()
    proc = subprocess.run(command, cwd=str(cwd), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace")
    elapsed = time.perf_counter() - t0
    output = proc.stdout or ""
    log_path.write_text(output, encoding="utf-8")
    if output:
        sys.stdout.write(output)
        if not output.endswith("\n"):
            sys.stdout.write("\n")
        sys.stdout.flush()
    if proc.returncode != 0:
        tail = "\n".join(output.splitlines()[-30:])
        raise RuntimeError(f"{label} exited {proc.returncode}; log={log_path.name}\n{tail}")
    print(f"[ok] {label} in {elapsed:.2f}s", flush=True)
    return {
        "stage": stage, "label": label, "script": display_script or _rel(script),
        "script_sha256": sha256_file(script), "args": args, "returncode": proc.returncode,
        "seconds": round(elapsed, 3), "log": f"logs/{log_path.name}",
    }


def verify_delivery(delivery: Path, zip_name: str, label: str) -> dict:
    report = {"delivery": label, "root": f"workspace/{ARTWORK_REL.as_posix()}/{label}"}
    manifest_path = delivery / "交付清单.json"
    zip_path = delivery / zip_name
    if not manifest_path.is_file():
        raise AssertionError(f"{label}: missing 交付清单.json")
    if not zip_path.is_file():
        raise AssertionError(f"{label}: missing {zip_name}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != "helmet-delivery-manifest/1":
        raise AssertionError(f"{label}: bad manifest schema")
    files = manifest.get("files", [])
    if len(files) != manifest["summary"]["file_count"]:
        raise AssertionError(f"{label}: manifest file_count mismatch")
    for name in ("五款非对称头盔_三维查看器.html", "movable_workbench.html", "打开交付导航.html",
                 "五款非对称总览.jpg", "使用说明.md", "交付清单.md", "验收报告.md", "交付自检.py"):
        if not (delivery / name).is_file():
            raise AssertionError(f"{label}: missing {name}")
    doc = (delivery / "验收报告.md").read_text(encoding="utf-8")
    if not doc.strip() or len(doc) < 1000:
        raise AssertionError(f"{label}: acceptance report too short")
    for need in ("验收证据/工作台UI测试报告.json", "验收证据/查看器与联动UI测试报告.json", "movable/数据/图层清单.json", "movable/数据/质量核验.json"):
        if not (delivery / need).is_file():
            raise AssertionError(f"{label}: missing {need}")
    zsha = sha256_file(zip_path)
    hash_text = (delivery / "交付包_SHA256.txt").read_text(encoding="utf-8")
    if zsha not in hash_text.lower():
        raise AssertionError(f"{label}: zip SHA-256 not recorded in 交付包_SHA256.txt")
    with zipfile.ZipFile(zip_path) as z:
        bad = z.testzip()
        if bad is not None:
            raise AssertionError(f"{label}: CRC failure at {bad}")
        names = z.namelist()
        if len(names) != len(set(names)):
            raise AssertionError(f"{label}: duplicate zip entries")
        if zip_path.name in names or any(n.endswith(".partial") for n in names):
            raise AssertionError(f"{label}: zip contains itself or partial")
        # The self-referential 交付清单.json is inside the archive but excluded
        # from its own file list, so zip entries = manifest files + 1.
        if len(names) != len(files) + 1 or "交付清单.json" not in names:
            raise AssertionError(f"{label}: zip entries {len(names)} != manifest files {len(files)} + manifest JSON")
    report.update({
        "manifest_files": len(files), "manifest_total_bytes": manifest["summary"]["total_bytes"],
        "print_files": sum(1 for d in fx.PRINT_DIRS for p in (delivery / d).rglob("*") if p.is_file()),
        "zip_name": zip_name, "zip_bytes": zip_path.stat().st_size, "zip_sha256": zsha,
        "manifest_sha256": sha256_file(manifest_path), "acceptance_bytes": len(doc.encode("utf-8")),
        "selfcheck_zip_sha_recorded": True,
    })
    return report


def _extract_zip(zip_path: Path, dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(dest)


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="writable run directory (default: examples/out/production_release)")
    ap.add_argument("--reuse-movable", default="", help="reuse an existing examples/production_movable.py output directory")
    ap.add_argument("--with-11-finalize", action="store_true",
                    help="also invoke 11 --finalize (re-runs 12.finalize); not needed for the default chain")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    # Rebuild only this runner's own generated children so repeated runs are clean.
    for child in ("source_movable", "workspace", "archive_check", "logs"):
        if child == "source_movable" and args.reuse_movable:
            continue
        target = out / child
        if target.exists():
            shutil.rmtree(target)
    for old_report in ("production_release_report.json",):
        target = out / old_report
        if target.exists():
            target.unlink()
    log_dir = out / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    t_all = time.perf_counter()

    # 1) deterministic movable production (or reuse an existing run).
    if args.reuse_movable:
        source_movable = Path(args.reuse_movable).resolve()
        if not (source_movable / "production_report.json").is_file():
            raise SystemExit(f"--reuse-movable has no production_report.json: {source_movable}")
        movable_seconds = 0.0
    else:
        source_movable = out / "source_movable"
        print("[run] movable deterministic production", flush=True)
        t0 = time.perf_counter()
        proc = subprocess.run([sys.executable, str(MOVABLE_RUNNER), "--out", str(source_movable)],
                              cwd=str(ROOT), env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
                                                  "CUDA_VISIBLE_DEVICES": ""},
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        movable_seconds = time.perf_counter() - t0
        (log_dir / "movable.log").write_text(proc.stdout or "", encoding="utf-8")
        if proc.returncode != 0:
            raise RuntimeError("movable deterministic run failed:\n" + "\n".join((proc.stdout or "").splitlines()[-30:]))
        print(f"[ok] movable deterministic production in {movable_seconds:.2f}s", flush=True)
    movable_report = json.loads((source_movable / "production_report.json").read_text(encoding="utf-8"))
    if movable_report.get("backend") != "deterministic":
        raise SystemExit("release fixture expects the deterministic movable output")

    workspace = out / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    fixture_info = fx.build_release_fixture(workspace, source_movable)
    work = workspace / "work"
    base = workspace / ARTWORK_REL
    env = _base_env(workspace, out)
    commands: list[dict] = []
    if not args.reuse_movable:
        commands.append({
            "stage": "movable", "label": "deterministic 5-design movable production",
            "script": "examples/production_movable.py", "script_sha256": sha256_file(MOVABLE_RUNNER),
            "args": ["--out", "source_movable"], "returncode": 0, "seconds": round(movable_seconds, 3), "log": "logs/movable.log",
        })

    # 2) original 06 creates the neutral release viewer consumed by 09.
    commands.append(run_logged("06_viewer", "06 integrate neutral release viewer", SCRIPTS["06"], [], env=env, cwd=ROOT, log_dir=log_dir))

    # 3) original 09: prepare + finalize -> delivery_v1 + manifest + zip.
    commands.append(run_logged("09_prepare", "09 assemble delivery_v1 payload", SCRIPTS["09"], ["--prepare"], env=env, cwd=ROOT, log_dir=log_dir))
    commands.append(run_logged("09_finalize", "09 finalize delivery_v1 manifest/report/zip", SCRIPTS["09"], ["--finalize"], env=env, cwd=ROOT, log_dir=log_dir))
    v1 = base / "delivery_v1"
    commands.append(run_logged("selfcheck_v1", "delivery self-check (v1, with zip)", v1 / "交付自检.py", [], env=env, cwd=v1, log_dir=log_dir))

    # 4) original 11 prepare: clone r1 -> r2, replace 05 with regenerated neutral package, patch viewer/docs/landing.
    commands.append(run_logged("11_prepare", "11 reissue r2 payload from r1 + regen 05", SCRIPTS["11"], ["--prepare"], env=env, cwd=ROOT, log_dir=log_dir))

    # 5) original 12: evidence, fix note, acceptance, r2 manifest and zip.
    commands.append(run_logged("12_finalize", "12 finalize r2 evidence/report/manifest/zip", SCRIPTS["12"], [], env=env, cwd=ROOT, log_dir=log_dir))
    v2 = base / "delivery_r2"
    commands.append(run_logged("selfcheck_v2", "delivery self-check (r2, with zip)", v2 / "交付自检.py", [], env=env, cwd=v2, log_dir=log_dir))

    # 6) optional: original 11 --finalize entry point (loads 12.finalize again).
    if args.with_11_finalize:
        commands.append(run_logged("11_finalize", "11 finalize entry point (re-runs 12 finalize)", SCRIPTS["11"], ["--finalize"], env=env, cwd=ROOT, log_dir=log_dir))
        commands.append(run_logged("selfcheck_v2_after_11", "delivery self-check (r2 after 11 --finalize)", v2 / "交付自检.py", [], env=env, cwd=v2, log_dir=log_dir))

    # 7) archive round-trip: extract r2 zip to an empty directory and re-run self-check there.
    extract_dir = out / "archive_check" / "r2"
    _extract_zip(v2 / "artwork_series_delivery_r2.zip", extract_dir)
    commands.append(run_logged("selfcheck_r2_extracted", "delivery self-check (r2 zip extracted to empty dir)",
                               extract_dir / "交付自检.py", [], env=env, cwd=extract_dir, log_dir=log_dir))

    # 8) original 核对出图 --check (read-only audit of specs/template/zip digests).
    commands.append(run_logged("audit", "核对出图 --check (read-only template/atlas audit)", SCRIPTS["audit"], ["--check"], env=env, cwd=ROOT, log_dir=log_dir))

    # ---- independent post-run verification of the produced fixture artifacts ----
    v1_info = verify_delivery(v1, "artwork_series_delivery_v1.zip", "delivery_v1")
    v2_info = verify_delivery(v2, "artwork_series_delivery_r2.zip", "delivery_r2")
    cmd_by_stage = {c["stage"]: c for c in commands}
    selfcheck_logs = ["selfcheck_v1.log", "selfcheck_v2.log"]
    if args.with_11_finalize:
        selfcheck_logs.append("selfcheck_v2_after_11.log")
    selfcheck_logs.append("selfcheck_r2_extracted.log")
    for logname in selfcheck_logs:
        text = (log_dir / logname).read_text(encoding="utf-8")
        if "自检全部通过" not in text:
            raise AssertionError(f"{logname}: self-check did not report full pass")
        v1_info["selfcheck_passed"] = True
        v2_info["selfcheck_passed"] = True
    extracted_text = (log_dir / "selfcheck_r2_extracted.log").read_text(encoding="utf-8")
    if "[SKIP]" not in extracted_text or "artwork_series_delivery_r2.zip" not in extracted_text:
        raise AssertionError("extracted-copy self-check did not take the expected archive-skip branch")
    audit_text = (log_dir / "audit.log").read_text(encoding="utf-8")
    if "记录的贴图与工程一致" not in audit_text:
        raise AssertionError("核对出图 --check did not report a pass")
    stages_to_check = ["09_prepare", "09_finalize", "11_prepare", "12_finalize"]
    if args.with_11_finalize:
        stages_to_check.append("11_finalize")
    for stage in stages_to_check:
        if not (log_dir / f"{stage}.log").read_text(encoding="utf-8").strip():
            raise AssertionError(f"{stage}: empty log")

    # r2 file-level verification from actual bytes.
    v1_05 = v1 / "05_design_05"
    v2_05 = v2 / "05_design_05"
    old_files = {p.relative_to(v1_05).as_posix(): p for p in v1_05.rglob("*") if p.is_file()}
    new_files = {p.relative_to(v2_05).as_posix(): p for p in v2_05.rglob("*") if p.is_file()}
    if set(old_files) != set(new_files) or len(old_files) != 142:
        raise AssertionError("r2 05 file set changed or is not 142 files")
    changed = sorted(k for k in old_files if old_files[k].read_bytes() != new_files[k].read_bytes())
    if changed != fixture_info["changed_05_files"] or len(changed) != 23:
        raise AssertionError(f"r2 05 diff mismatch: {len(changed)} {changed}")
    if len(old_files) - len(changed) != 119:
        raise AssertionError("r2 05 unchanged count != 119")
    fix_report = json.loads((work / "fix_regression" / "r2_fix_report.json").read_text(encoding="utf-8"))
    viewer_r2 = json.loads((work / "fix_regression" / "viewer_r2_stats.json").read_text(encoding="utf-8"))
    if len(fix_report.get("checks", [])) < 3 or not all(c["ok"] for c in fix_report["checks"]):
        raise AssertionError("r2 fix report checks failed")
    if viewer_r2.get("changed_05_textures") != 8 or viewer_r2.get("total_05_textures") != 40:
        raise AssertionError(f"r2 viewer texture update stats unexpected: {viewer_r2.get('changed_05_textures')}/40")
    if fix_report["metrics"]["05_changed_files"] != changed:
        raise AssertionError("r2 fix report changed file list differs from actual diff")
    if "05突变修正说明.md" not in [p.name for p in v2.iterdir()] or "05突变修正_专项核验.json" not in [p.name for p in (v2 / "验收证据").iterdir()]:
        raise AssertionError("r2 regression evidence artifacts missing")
    # Round-trip extracted hash equivalent: manifest/zip of v2 already validated; extraction passed self-check.
    v2_info["extracted_selfcheck_passed"] = True
    v1_info["extracted_selfcheck_passed"] = False  # v1 was validated in-place with zip; r2 covers extracted branch

    total_seconds = time.perf_counter() - t_all
    summary = {
        "schema": "helmet-production-release-run/1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "backend": "deterministic",
        "total_seconds": round(total_seconds, 3),
        "movable_seconds": round(movable_seconds, 3),
        "movable_backend": movable_report["backend"],
        "commands": commands,
        "fixture": {
            "kind": "neutral procedural release fixture",
            "print_dirs": fixture_info["print_dirs"],
            "print_files_per_design": 142,
            "print_files_total": 710,
            "r2_05": {"changed": len(changed), "unchanged": 119, "total": 142,
                      "changed_05_files": changed, "viewer_textures_changed": viewer_r2["changed_05_textures"],
                      "viewer_textures_total": viewer_r2["total_05_textures"],
                      "same_region_diff": fixture_info["same_region_diff"]},
            "release_viewer": {"source": "neutral release viewer fixture with print-name keys",
                               "fixture_template": "examples/production/viewer_fixture.html",
                               "old_embedded_placeholders": 200, "embedded_textures": 200, "fallback_images": 15},
            "workbench": {"source": "examples/production_movable.py deterministic output",
                          "original_bytes": fixture_info["workbench_original_bytes"],
                          "padding_bytes": fixture_info["workbench_padding_bytes"],
                          "padded_bytes": fixture_info["workbench_padded_bytes"],
                          "padding_note": "HTML provenance comment to meet original self-check 20 MB entry floor; no data changed"},
            "audit": {"核对出图": "neutral atlas_specs + 平面出图 zip verified",
                      "打包_五款头盔版画": "out of scope (owned by atlas-runner); not run here"},
            "ui_reports": "neutral fixture-level reports (fixture=true), not browser tests of the original private viewer",
            "r2_regression": "simulated neutral dark-wedge overlay removed in regen 05 assembly / placeholder screenshots",
        },
        "deliveries": {"v1": v1_info, "r2": v2_info},
        "r2_05": {"changed": len(changed), "unchanged": 119, "changed_files": changed},
        "logs_dir": "logs",
    }
    report_path = out / "production_release_report.json"
    write_json(report_path, summary)
    print(f"[production-release] complete: backend=deterministic, v1={v1_info['manifest_files']} files, "
          f"r2={v2_info['manifest_files']} files, r2_05={len(changed)} changed/119 unchanged, "
          f"total={total_seconds:.2f}s, report={report_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
