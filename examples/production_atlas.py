# -*- coding: utf-8 -*-
"""One-click proof run of the reference atlas production chain on a neutral fixture.

What it does
------------
1. Generates a fresh neutral workspace with ``examples/production/atlas_fixture.py``
   (40 cut pieces H24+V16, 3D position fields, preview tags, masks, 20 master
   images; DPI 120 so the run stays fast).
2. Runs the **original reference entry script**
   ``workflow/reference/atlas/出图_非对称.py`` as a subprocess with
   ``HELMET_WORKSPACE=<work>``.  That script itself imports and executes the
   original ``export.py`` / ``groupmap.py`` / ``previewmap.py`` /
   ``接缝过渡.py`` code: per-piece rendering through the real UV grid, C1 seam
   blending for designs 02-05, alpha masks, SVG/DXF cut lines, ReportLab
   PDFs, layered SVG, assembly previews and the per-design/full zip.
3. Runs the original ``batchsave.py`` (backup -> replace -> latest -> restore)
   and ``subset.py`` (selected-piece export + shared drawing template ->
   ``batchsave.recipe`` -> ``batchsave.reopen``) against the same workspace.
4. Checks the produced files and writes a JSON summary, default
   ``<work>/production_atlas_summary.json``.

Nothing is written inside the repository: all outputs live under ``--work``
(or a new temporary directory).  Only runtime dependencies are used
(numpy / Pillow / opencv / ReportLab); PyMuPDF is intentionally not imported.

Usage
-----
    python examples/production_atlas.py
    python examples/production_atlas.py --work ./_atlas_run
    python examples/production_atlas.py --work ./_atlas_run --overwrite --core-only
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parents[1]
ATLAS_DIR = REPO_ROOT / "workflow" / "reference" / "atlas"
FIXTURE_DIR = REPO_ROOT / "examples" / "production"
CORE_SCRIPT = ATLAS_DIR / "出图_非对称.py"

if str(FIXTURE_DIR) not in sys.path:
    sys.path.insert(0, str(FIXTURE_DIR))
import atlas_fixture  # noqa: E402

PAGE_RX = re.compile(rb"/Type\s*/Page\b")
COUNT_RX = re.compile(rb"/Type\s*/Pages\b(?:(?!endobj).)*?/Count\s+(\d+)", re.S)
MEDIABOX_RX = re.compile(rb"/MediaBox\s*\[\s*([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)\s*\]")
MM_PER_PT = 25.4 / 72.0
EXPECTED_PER_DESIGN = {"H": 24, "V": 16}
BOARD_TITLES = {"H": "主壳", "V": "帽檐"}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _rel(path, work):
    try:
        return Path(path).resolve().relative_to(Path(work).resolve()).as_posix()
    except ValueError:
        return str(path)


def _pdf_info(path):
    """Pure-stdlib PDF checks (the reference scripts no longer import PyMuPDF)."""
    data = Path(path).read_bytes()
    info = {"path": None, "bytes": len(data), "header": data[:8].decode("ascii", "replace"),
            "pages": len(PAGE_RX.findall(data))}
    if not data.startswith(b"%PDF-"):
        raise AssertionError(f"not a PDF: {path}")
    if b"%%EOF" not in data[-1024:]:
        raise AssertionError(f"PDF has no %%EOF trailer: {path}")
    if info["pages"] == 0:
        m = COUNT_RX.search(data)
        info["pages"] = int(m.group(1)) if m else 0
    box = MEDIABOX_RX.search(data)
    if box:
        info["mediabox_mm"] = [round(float(v) * MM_PER_PT, 2) for v in box.groups()]
    info["images"] = data.count(b"/Subtype /Image")
    info["fonts"] = data.count(b"/Type /Font")
    info["has_cid_font"] = b"/STSong-Light" in data
    return info


def _zip_check(path):
    with zipfile.ZipFile(path) as z:
        bad = z.testzip()
        names = z.namelist()
    return {"bytes": Path(path).stat().st_size, "entries": len(names),
            "unique": len(set(names)), "testzip": bad, "ok": bad is None and len(names) == len(set(names))}


# ---------------------------------------------------------------------------
# step 2: original 出图_非对称.py in a clean subprocess
# ---------------------------------------------------------------------------
def run_core(work, timeout=300):
    env = dict(os.environ)
    env["HELMET_WORKSPACE"] = str(work)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    argv = [sys.executable, "-X", "utf8", "-B", str(CORE_SCRIPT)]
    t0 = time.perf_counter()
    proc = subprocess.run(argv, cwd=str(REPO_ROOT), env=env, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout)
    seconds = time.perf_counter() - t0
    return {
        "name": "出图_非对称.py",
        "script": _rel(CORE_SCRIPT, REPO_ROOT) if CORE_SCRIPT.is_relative_to(REPO_ROOT) else str(CORE_SCRIPT),
        "argv": argv,
        "cwd": ".",
        "env": {"HELMET_WORKSPACE": "<work>", "PYTHONDONTWRITEBYTECODE": "1"},
        "returncode": proc.returncode,
        "seconds": round(seconds, 3),
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


# ---------------------------------------------------------------------------
# step 3: original batchsave.py / subset.py on the same workspace
# ---------------------------------------------------------------------------
def run_extras(work):
    """Exercise batchsave backup/restore and subset selected/template export."""
    work = Path(work).resolve()
    os.environ["HELMET_WORKSPACE"] = str(work)
    sys.dont_write_bytecode = True
    if str(ATLAS_DIR) not in sys.path:
        sys.path.insert(0, str(ATLAS_DIR))
    import numpy as np
    from PIL import Image
    import batchsave
    import export
    import groupmap
    import subset

    result = {}
    t0 = time.perf_counter()

    # --- batchsave: save_batch -> latest -> restore (backup, atomic replace, digest) ---
    keys = ["H01R", "V05R"]
    initial = {k: batchsave.digest(batchsave.texture(k)) for k in keys}

    def produce(k, stage):
        W, H = export.pieces[k]["px"]
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        arr = np.zeros((H, W, 3), np.uint8)
        arr[..., 0] = np.clip(40 + 170 * xx / max(1, W - 1), 0, 255).astype(np.uint8)
        arr[..., 1] = np.clip(190 - 130 * yy / max(1, H - 1), 0, 255).astype(np.uint8)
        arr[..., 2] = 120
        return Image.fromarray(arr, "RGB")

    backup = batchsave.save_batch(keys, produce, "fixture roundtrip")
    changed = {k: batchsave.digest(batchsave.texture(k)) for k in keys}
    latest_folder, record = batchsave.latest()
    restored = batchsave.restore(latest_folder, record)
    final = {k: batchsave.digest(batchsave.texture(k)) for k in keys}
    result["batchsave"] = {
        "script": "workflow/reference/atlas/batchsave.py",
        "keys": keys,
        "backup": _rel(backup, work),
        "latest_matches_backup": Path(latest_folder).resolve() == Path(backup).resolve(),
        "record_note": record["操作"],
        "record_keys": list(record["片号"]),
        "record_write_before": record["写入前"],
        "record_write_after": record["写入后"],
        "textures_changed": all(initial[k] != changed[k] for k in keys),
        "restore_backup": _rel(restored, work),
        "restored_to_initial_digest": all(final[k] == initial[k] for k in keys),
    }
    if not result["batchsave"]["latest_matches_backup"] or not result["batchsave"]["textures_changed"] \
            or not result["batchsave"]["restored_to_initial_digest"]:
        raise AssertionError("batchsave roundtrip check failed")

    # --- subset.selected: selected-piece sheets, vectors, transparent pieces, zip ---
    sel_keys = ["H01R", "H02R", "V01R", "V05R"]
    layout = groupmap.Layout(sel_keys, mode="auto")
    master = work / "review" / "artwork_series" / "composition_src" / "hr2.png"
    with Image.open(master) as src:
        image = src.convert("RGB")
    parent = work / "review" / "artwork_series" / "extras" / "selected"
    dest = subset.selected(layout, image, groupmap.Pose(), parent=parent)
    sel_files = sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file())
    pack = dest / "厂家打样_仅所选.zip"
    sel_zip = _zip_check(pack)
    sel_pdfs = {}
    for pdf in sorted(dest.glob("*.pdf")):
        info = _pdf_info(pdf)
        sel_pdfs[pdf.name] = {"bytes": info["bytes"], "pages": info["pages"],
                              "mediabox_mm": info.get("mediabox_mm")}
    result["subset_selected"] = {
        "script": "workflow/reference/atlas/subset.py::selected",
        "keys": list(layout.keys),
        "output": _rel(dest, work),
        "files": len(sel_files),
        "file_names": sel_files,
        "zip": dict(sel_zip, path=_rel(pack, work)),
        "pdfs": sel_pdfs,
    }
    if not sel_zip["ok"] or len(sel_pdfs) != 4 or any(p["pages"] != 1 for p in sel_pdfs.values()):
        raise AssertionError("subset.selected check failed")

    # --- subset.template -> batchsave.recipe -> batchsave.reopen ---
    tpl_parent = work / "review" / "artwork_series" / "extras" / "templates"
    tpl = subset.template(layout, "R", parent=tpl_parent)
    tpl_files = {p.name: p.stat().st_size for p in sorted(tpl.iterdir()) if p.is_file()}
    reopen = batchsave.reopen(tpl / "恢复选片.zip")
    reopened = {
        "keys": list(reopen[0]),
        "mode": reopen[1],
        "has_image": reopen[2] is not None,
        "pose": reopen[3].__dict__ if hasattr(reopen[3], "__dict__") else {
            "zoom": reopen[3].zoom, "x": reopen[3].x, "y": reopen[3].y,
            "degrees": reopen[3].degrees, "mirror": reopen[3].mirror, "contain": reopen[3].contain},
        "angle": reopen[4],
    }
    result["subset_template"] = {
        "script": "workflow/reference/atlas/subset.py::template + batchsave.recipe/reopen",
        "keys": list(layout.keys),
        "output": _rel(tpl, work),
        "files": tpl_files,
        "reopen": reopened,
    }
    if reopened["keys"] != list(layout.keys) or reopened["mode"] != "auto" or reopened["angle"] != "R":
        raise AssertionError("subset.template / batchsave.reopen check failed")
    result["seconds"] = round(time.perf_counter() - t0, 3)
    return result


# ---------------------------------------------------------------------------
# step 4: collect and verify deliverables
# ---------------------------------------------------------------------------
def collect_artifacts(work, manifest):
    work = Path(work).resolve()
    out = work / "review" / "artwork_series" / "deliveries"
    designs = sorted(p for p in out.iterdir() if p.is_dir())
    per_design = {}
    total_files = 0
    total_bytes = 0
    all_pdfs = []
    all_jsons = {}
    for d in designs:
        name = d.name
        entry = {"dir": _rel(d, work)}
        d_files = [p for p in d.rglob("*") if p.is_file()]
        entry["files"] = len(d_files)
        entry["bytes"] = sum(p.stat().st_size for p in d_files)
        total_files += entry["files"]
        total_bytes += entry["bytes"]
        for g in ("H", "V"):
            n = EXPECTED_PER_DESIGN[g]
            title = BOARD_TITLES[g]
            f = d / title
            raw = sorted((f / "原色分片").glob("*.png"))
            trans = sorted((f / "透明分片").glob("*.png"))
            cuts = sorted((f / "刀线").glob("*.svg"))
            board_svg = f / f"{g}_{title}_刀线.svg"
            board_dxf = f / f"{g}_{title}_刀线.dxf"
            design_svg = f / f"{g}_{title}_分层设计.svg"
            pdfs = sorted(f.glob("*.pdf"))
            masters = sorted(f.glob("*侧连图母图.png"))
            if not (len(raw) == len(trans) == len(cuts) == n):
                raise AssertionError(f"{name}/{title}: expected {n} raw/trans/cut files, got "
                                     f"{len(raw)}/{len(trans)}/{len(cuts)}")
            if not (board_svg.is_file() and board_dxf.is_file() and design_svg.is_file()):
                raise AssertionError(f"{name}/{title}: board vectors or layered SVG missing")
            if len(pdfs) != 2:
                raise AssertionError(f"{name}/{title}: expected 2 PDFs, got {len(pdfs)}")
            if len(masters) != 2:
                raise AssertionError(f"{name}/{title}: expected 2 copied masters, got {len(masters)}")
            svg_text = design_svg.read_text(encoding="utf-8")
            if svg_text.count('<g id="print_') != n:
                raise AssertionError(f"{name}/{title}: layered SVG has wrong print layer count")
            dxf_text = board_dxf.read_text(encoding="ascii")
            if dxf_text.count("LWPOLYLINE") != n or "AC1015" not in dxf_text:
                raise AssertionError(f"{name}/{title}: DXF is not the expected AC1015 mm cut file")
            board_svg_text = board_svg.read_text(encoding="utf-8")
            if '<g id="CutContour"' not in board_svg_text or board_svg_text.count("<path ") != n:
                raise AssertionError(f"{name}/{title}: board SVG cut paths missing")
            pdf_infos = []
            for pdf in pdfs:
                info = _pdf_info(pdf)
                info["path"] = _rel(pdf, work)
                info["name"] = pdf.name
                if info["pages"] != 1:
                    raise AssertionError(f"{name}/{title}: PDF {pdf.name} has {info['pages']} pages")
                expected_mm = manifest["boards"][g]["wh"]
                got = info.get("mediabox_mm")
                if not got or abs(got[2] - expected_mm[0]) > 0.05 or abs(got[3] - expected_mm[1]) > 0.05:
                    raise AssertionError(f"{name}/{title}: PDF {pdf.name} MediaBox {got} != board {expected_mm} mm")
                # ReportLab may add extra image objects for soft masks when a
                # blended RGBA piece is embedded, so require at least n images.
                if "印刷" in pdf.name and info["images"] < n:
                    raise AssertionError(f"{name}/{title}: print PDF embeds {info['images']} images, expected >= {n}")
                pdf_infos.append({k: info[k] for k in ("name", "bytes", "header", "pages", "mediabox_mm",
                                                       "images", "fonts", "has_cid_font")})
                all_pdfs.append(info)
            entry[g] = {
                "raw_png": len(raw), "transparent_png": len(trans), "cut_svg": len(cuts),
                "board_svg": _rel(board_svg, work), "board_dxf": _rel(board_dxf, work),
                "layered_svg": _rel(design_svg, work), "layered_print_layers": n,
                "dxf_polylines": n, "pdfs": pdf_infos, "masters": len(masters),
            }
        previews = sorted(d.glob("装配_*.jpg"))
        note = d / "打样说明.txt"
        if len(previews) != 5 or not note.is_file():
            raise AssertionError(f"{name}: expected 5 assembly previews and 打样说明.txt")
        entry["previews"] = [p.name for p in previews]
        entry["note"] = note.name
        zpath = out / f"{name}_打样.zip"
        zinfo = _zip_check(zpath) if zpath.is_file() else None
        if not zinfo or not zinfo["ok"] or zinfo["entries"] != entry["files"]:
            raise AssertionError(f"{name}: design zip missing/mismatched: {zinfo} vs {entry['files']} files")
        entry["zip"] = dict(zinfo, path=_rel(zpath, work))
        per_design[name] = entry

    if [d.name for d in designs] != [f"{i:02d}_design_{i:02d}" for i in range(1, 6)]:
        raise AssertionError(f"unexpected design directories: {[d.name for d in designs]}")

    full = out / "五款非对称版画_完整交付.zip"
    full_info = _zip_check(full)
    expected_names = set()
    for d in designs:
        for p in d.rglob("*"):
            if p.is_file():
                expected_names.add(p.relative_to(out).as_posix())
    with zipfile.ZipFile(full) as z:
        got_names = set(z.namelist())
    if not full_info["ok"] or got_names != expected_names:
        raise AssertionError("full delivery zip does not match the per-design files")
    full_info["path"] = _rel(full, work)

    return {
        "designs": per_design,
        "counts": {
            "designs": len(designs),
            "raw_png": sum(v[g]["raw_png"] for v in per_design.values() for g in ("H", "V")),
            "transparent_png": sum(v[g]["transparent_png"] for v in per_design.values() for g in ("H", "V")),
            "cut_svg": sum(v[g]["cut_svg"] for v in per_design.values() for g in ("H", "V")),
            "board_svg": 10, "board_dxf": 10, "layered_svg": 10, "pdf": len(all_pdfs),
            "preview_jpg": 25, "design_zip": 5, "full_zip": 1,
            "delivery_files": total_files + 6,
            "delivery_bytes": total_bytes + sum((out / f).stat().st_size for f in os.listdir(out) if f.endswith(".zip")),
        },
        "pdfs": [{k: p[k] for k in ("path", "name", "bytes", "header", "pages", "mediabox_mm",
                                    "images", "fonts", "has_cid_font")} for p in all_pdfs],
        "full_zip": full_info,
    }


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def run_pipeline(work, dpi=atlas_fixture.DPI, extras=True, timeout=300):
    work = Path(work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    timings = {}
    t_all = time.perf_counter()
    print(f"[1/4] neutral fixture -> {work}", flush=True)
    t0 = time.perf_counter()
    manifest = atlas_fixture.build_workspace(work, dpi=dpi)
    timings["fixture"] = round(time.perf_counter() - t0, 3)
    print(f"      {manifest['piece_counts']['total']} pieces, {len(manifest['masters'])} masters, "
          f"{manifest['files_written']} files, dpi={manifest['dpi']} ({timings['fixture']} s)", flush=True)

    print("[2/4] original 出图_非对称.py (subprocess, HELMET_WORKSPACE=<work>)", flush=True)
    core = run_core(work, timeout=timeout)
    timings["core"] = core["seconds"]
    for line in core["stdout"].splitlines():
        print("      | " + line, flush=True)
    if core["returncode"] != 0:
        sys.stderr.write(core["stderr"])
        raise RuntimeError(f"出图_非对称.py failed with exit code {core['returncode']}")
    if core["stderr"].strip():
        print("      stderr: " + core["stderr"].strip()[:2000], flush=True)

    extras_info = None
    if extras:
        print("[3/4] original batchsave.py / subset.py against the same workspace", flush=True)
        extras_info = run_extras(work)
        timings["extras"] = extras_info["seconds"]
        bs, ss, st = extras_info["batchsave"], extras_info["subset_selected"], extras_info["subset_template"]
        print(f"      batchsave: backup {bs['backup']} -> changed={bs['textures_changed']} -> "
              f"restore={bs['restored_to_initial_digest']} ({timings['extras']} s for all extras)", flush=True)
        print(f"      subset.selected: {ss['files']} files, zip {ss['zip']['entries']} entries; "
              f"subset.template: {sorted(st['files'])}", flush=True)
    else:
        print("[3/4] extras skipped (--core-only)", flush=True)

    print("[4/4] verify + summary", flush=True)
    t0 = time.perf_counter()
    artifacts = collect_artifacts(work, manifest)
    timings["verify"] = round(time.perf_counter() - t0, 3)
    timings["total"] = round(time.perf_counter() - t_all, 3)

    summary = {
        "schema": "production_atlas_summary/1",
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "python": sys.version.split()[0],
        "workspace": str(work),
        "repo": {"root": ".", "atlas_scripts": "workflow/reference/atlas", "fixture": "examples/production/atlas_fixture.py"},
        "fixture": {k: manifest[k] for k in ("dpi", "pad", "unit", "band_mm", "piece_counts", "image_counts",
                                             "boards", "seam_expected_blended_pairs",
                                             "seam_expected_unchanged_pairs", "designs", "textures")},
        "commands": [core],
        "extras": extras_info,
        "artifacts": artifacts,
        "timings_seconds": timings,
        "checks": {
            "core_exit_zero": core["returncode"] == 0,
            "designs": artifacts["counts"]["designs"],
            "raw_png": artifacts["counts"]["raw_png"],
            "transparent_png": artifacts["counts"]["transparent_png"],
            "pdf": artifacts["counts"]["pdf"],
            "pdf_all_valid_single_page": all(p["pages"] == 1 and p["header"].startswith("%PDF-")
                                             for p in artifacts["pdfs"]),
            "full_zip_ok": artifacts["full_zip"]["ok"],
            "design_zips_ok": all(d["zip"]["ok"] for d in artifacts["designs"].values()),
            "extras_ok": bool(extras_info) if extras else None,
        },
    }
    out = work / "production_atlas_summary.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"      artifacts: {artifacts['counts']}", flush=True)
    print(f"      summary: {out}", flush=True)
    print(f"done in {timings['total']} s (fixture {timings['fixture']} + core {timings['core']} + "
          f"extras {timings.get('extras', 0)} + verify {timings['verify']})", flush=True)
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", default=None, help="workspace directory (default: a new temporary directory)")
    ap.add_argument("--dpi", type=int, default=atlas_fixture.DPI, help="fixture DPI (default 120)")
    ap.add_argument("--core-only", action="store_true", help="skip the batchsave/subset extras")
    ap.add_argument("--overwrite", action="store_true", help="clear an existing non-empty --work directory first")
    ap.add_argument("--timeout", type=int, default=300, help="timeout for the core subprocess, seconds")
    args = ap.parse_args(argv)
    if args.work:
        work = Path(args.work).resolve()
        if work.exists() and any(work.iterdir()):
            if not args.overwrite:
                ap.error(f"--work is not empty: {work} (pass --overwrite to clear it)")
            shutil.rmtree(work)
    else:
        work = Path(tempfile.mkdtemp(prefix="helmet_atlas_run_"))
    summary = run_pipeline(work, dpi=args.dpi, extras=not args.core_only, timeout=args.timeout)
    return 0 if summary["checks"]["core_exit_zero"] else 1


if __name__ == "__main__":
    sys.exit(main())
