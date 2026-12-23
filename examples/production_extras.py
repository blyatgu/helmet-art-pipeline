# -*- coding: utf-8 -*-
"""One-click proof run of the *extended* original composition / atlas scripts.

``examples/production_atlas.py`` covers the core atlas chain.  This entry runs
the remaining non-GUI, non-model original scripts on a freshly generated
neutral fixture:

1. ``composition/融合母图.py`` and ``composition/非对称构图.py`` build the 20
   neutral 2000x1600 masters from procedural source art (``pic(<int>)`` ids are
   discovered by scanning the scripts; no private source image is used);
2. the **core** ``atlas/出图_非对称.py`` then runs on those composed masters;
3. ``atlas/生成_五款非对称总览.py`` renders the asymmetric overview sheet;
4. ``composition/融合预览.py`` / ``atlas/融合出图.py`` / ``composition/融合核验.py``
   render the composite previews, the legacy "fusion" deliveries and run the
   original acceptance checks + catalog + full zip (stdlib PDF checks + Pillow
   check previews; PyMuPDF is not imported);
5. ``atlas/预览_版画主壳单侧连图.py`` (x5), ``atlas/生成_五款版画帽檐套装.py``
   (x5), ``atlas/生成_五款版画总览.py`` and ``atlas/打包_五款头盔版画.py`` build
   and validate the historical single-side / visor packages and the five
   vendor zips + full delivery zip;
6. ``movable/01_整理蒙版.py`` normalises the 15 neutral raw masks;
7. ``atlas/studio.py`` is smoke-tested without opening the GUI main loop:
   module import + pure ``crop()`` helper always, and an optional withdraw+init+
   destroy Tk construction that is reported as ``skipped: <reason>`` on
   headless machines.

Everything is written under ``--root`` (or a new temporary directory); the
repository is not modified.  Only runtime dependencies in ``requirements.txt``
are required (numpy / Pillow / opencv / ReportLab); no torch, GPU, Playwright,
PyMuPDF or network access is used.

Usage::

    python examples/production_extras.py
    python examples/production_extras.py --root ./_extras_run
    python examples/production_extras.py --root ./_extras_run --overwrite --with-mapping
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
EXAMPLES = REPO_ROOT / "examples"
ATLAS_DIR = REPO_ROOT / "workflow" / "reference" / "atlas"
COMP_DIR = REPO_ROOT / "workflow" / "reference" / "composition"
MOVABLE_DIR = REPO_ROOT / "workflow" / "reference" / "movable"
for _p in (EXAMPLES, EXAMPLES / "production"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import atlas_fixture  # noqa: E402
import extras_fixture  # noqa: E402
import production_atlas  # noqa: E402

ATLAS_REL = extras_fixture.ATLAS_REL
FITZ_IMPORT_RX = re.compile(r"^\s*(?:import|from)\s+[^\n#]*\bfitz\b", re.M)
STUDIO_SMOKE = r"""
import sys, time, json
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
res = {"imported": False, "crop_ok": False, "tk_available": False, "gui": "not attempted"}
import studio
res["imported"] = True
from PIL import Image
out = studio.crop(Image.new("RGB", (400, 300), (10, 20, 30)), (100, 80), 1.2, 0.5, 0.5)
res["crop_ok"] = out.size == (100, 80) and out.mode == "RGB" and out.getpixel((30, 30)) == (10, 20, 30)
res["tk_available"] = studio.tk is not None
if studio.tk is not None:
    try:
        root = studio.tk.Tk(); root.withdraw()
        t = time.time(); app = studio.Studio(root); root.update_idletasks(); root.update()
        res["gui"] = "ok"; res["gui_seconds"] = round(time.time() - t, 2)
        root.destroy()
    except Exception as exc:
        res["gui"] = "skipped: " + type(exc).__name__ + ": " + str(exc)[:160]
else:
    res["gui"] = "skipped: tkinter unavailable"
print(json.dumps(res, ensure_ascii=False))
"""


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _env(root, shell, kind):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    for key in ("HELMET_WORKSPACE", "HELMET_ATLAS_DIR", "HELMET_MOVABLE_DIR"):
        env.pop(key, None)
    if kind == "atlas":
        env["HELMET_WORKSPACE"] = str(shell)
    elif kind == "project":
        env["HELMET_WORKSPACE"] = str(root)
        env["HELMET_ATLAS_DIR"] = str(shell)
    elif kind == "movable":
        env["HELMET_WORKSPACE"] = str(root)
        env["HELMET_ATLAS_DIR"] = str(shell)
        env["HELMET_MOVABLE_DIR"] = str(root / "movable_data")
    else:
        raise ValueError(kind)
    return env


def _rel(path, base):
    try:
        return Path(path).resolve().relative_to(Path(base).resolve()).as_posix()
    except ValueError:
        return str(path)


def _zip_check(path):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        bad = z.testzip()
    return {"bytes": Path(path).stat().st_size, "entries": len(names), "unique": len(set(names)),
            "testzip": bad, "ok": bad is None and len(names) == len(set(names))}


def _run(commands, stage, name, script, args, env, root, timeout=300):
    script = Path(script).resolve()
    argv = [sys.executable, "-B", "-X", "utf8", str(script)] + [str(a) for a in args]
    overrides = {k: env[k] for k in ("HELMET_WORKSPACE", "HELMET_ATLAS_DIR", "HELMET_MOVABLE_DIR") if k in env}
    t0 = time.perf_counter()
    proc = subprocess.run(argv, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)
    def norm(p):
        s = str(p)
        if s == str(root):
            return "<root>"
        if s.startswith(str(root) + os.sep) or s.startswith(str(root) + "/"):
            return "<root>/" + _rel(s, root)
        return s
    rec = {"stage": stage, "name": name, "script": _rel(script, REPO_ROOT),
           "argv": [norm(a) for a in argv],
           "env": {k: norm(v) for k, v in overrides.items()},
           "returncode": proc.returncode, "seconds": round(time.perf_counter() - t0, 3),
           "stdout": proc.stdout, "stderr": proc.stderr}
    commands.append(rec)
    if proc.returncode != 0:
        raise RuntimeError(f"{name} failed with exit code {proc.returncode}\n--- stdout ---\n{proc.stdout[-3000:]}\n--- stderr ---\n{proc.stderr[-4000:]}")
    if proc.stderr.strip():
        rec["stderr_nonempty"] = True
    return rec


def _studio_smoke(commands, env, root):
    argv = [sys.executable, "-B", "-X", "utf8", "-c", STUDIO_SMOKE, str(ATLAS_DIR)]
    t0 = time.perf_counter()
    proc = subprocess.run(argv, cwd=str(REPO_ROOT), env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120)
    rec = {"stage": "studio", "name": "studio.py smoke", "script": "workflow/reference/atlas/studio.py",
           "argv": argv[:-2] + ["<inline studio import/crop/Tk smoke>", str(ATLAS_DIR)],
           "env": {"HELMET_WORKSPACE": "<root>/artwork_data/custom_art/shell_atlas"}, "returncode": proc.returncode,
           "seconds": round(time.perf_counter() - t0, 3), "stdout": proc.stdout, "stderr": proc.stderr}
    commands.append(rec)
    if proc.returncode != 0:
        raise RuntimeError("studio smoke failed:\n" + proc.stdout + proc.stderr)
    lines = [ln for ln in proc.stdout.strip().splitlines() if ln.strip()]
    result = json.loads(lines[-1])
    if not result.get("imported") or not result.get("crop_ok"):
        raise AssertionError(f"studio smoke: import/crop failed: {result}")
    return result


# ---------------------------------------------------------------------------
# verification helpers
# ---------------------------------------------------------------------------
def _verify_composition(root, shell):
    mw = shell / "review" / "artwork_series" / "merge_workshop"
    cs = shell / "review" / "artwork_series" / "composition_src"
    merge_masters = {}
    for p in "hv":
        for i in range(1, 6):
            path = mw / f"{p}{i}.png"
            if not path.is_file():
                raise AssertionError(f"missing composed master {path}")
            with __import__("PIL.Image", fromlist=["Image"]).open(path) as im:
                if im.size != (2000, 1600) or im.mode != "RGB":
                    raise AssertionError(f"{path.name}: unexpected {im.size} {im.mode}")
            merge_masters[f"{p}{i}.png"] = {"bytes": path.stat().st_size, "size": [2000, 1600]}
    masters = {}
    for g in "hv":
        for side in "rl":
            for i in range(1, 6):
                path = cs / f"{g}{side}{i}.png"
                if not path.is_file():
                    raise AssertionError(f"missing final master {path}")
                with __import__("PIL.Image", fromlist=["Image"]).open(path) as im:
                    if im.size != (2000, 1600) or im.mode != "RGB":
                        raise AssertionError(f"{path.name}: unexpected {im.size} {im.mode}")
                masters[path.name] = {"bytes": path.stat().st_size, "size": [2000, 1600]}
    # design 01 uses one symmetric master for both sides (copied); 02-05 are independent.
    for g in "hv":
        if (cs / f"{g}r1.png").read_bytes() != (cs / f"{g}l1.png").read_bytes():
            raise AssertionError(f"design 01 {g}: left/right masters should be the same symmetric master")
    return {"merge_masters": merge_masters, "final_masters": masters,
            "merge_workshop": _rel(mw, root), "composition_src": _rel(cs, root)}


def _verify_fusion(root, shell):
    mw = shell / "review" / "artwork_series" / "merge_workshop"
    fd = shell / "review" / "artwork_series" / "legacy" / "fusion_deliveries"
    from PIL import Image
    with Image.open(mw / "R0.jpg") as im:
        if im.size != (840, 560):
            raise AssertionError(f"融合预览 R0.jpg size {im.size}")
    for i in range(1, 6):
        for m in "RBV":
            with Image.open(mw / f"{m}{i}.jpg") as im:
                if im.size != (840, 560):
                    raise AssertionError(f"融合预览 {m}{i}.jpg size {im.size}")
        with Image.open(mw / f"t{i}.jpg") as im:
            if im.size != (1600, 540):
                raise AssertionError(f"融合预览 t{i}.jpg size {im.size}")
    dirs = {}
    for i in range(1, 6):
        d = fd / f"0{i}_design_0{i}"
        if not d.is_dir():
            raise AssertionError(f"missing fusion delivery {d}")
        entry = {"files": 0, "bytes": 0}
        for g, title, n in (("H", "主壳", 24), ("V", "帽檐", 16)):
            folder = d / title
            raw = sorted((folder / "原色分片").glob("*.png"))
            trans = sorted((folder / "透明分片").glob("*.png"))
            pdfs = sorted(folder.glob("*.pdf"))
            if not (len(raw) == len(trans) == n and len(pdfs) == 2):
                raise AssertionError(f"{d.name}/{title}: raw {len(raw)} trans {len(trans)} pdf {len(pdfs)}")
            for pdf in pdfs:
                data = pdf.read_bytes()
                if not data.startswith(b"%PDF-") or production_atlas._pdf_info(pdf)["pages"] != 1:
                    raise AssertionError(f"fusion PDF invalid: {pdf}")
            print_pdf = next(p for p in pdfs if "印刷" in p.name)
            if print_pdf.read_bytes().count(b"/Subtype /Image") != n:
                raise AssertionError(f"{d.name}/{title}: print PDF image count != {n}")
            if not (folder / f"{g}_{title}_分层设计.svg").is_file():
                raise AssertionError(f"{d.name}/{title}: layered SVG missing")
            if not (folder / "右侧连图母图.png").is_file() or not (folder / "右侧展开核对.png").is_file():
                raise AssertionError(f"{d.name}/{title}: master / board check image missing")
            entry[f"{g}_raw"] = len(raw)
            entry[f"{g}_transparent"] = len(trans)
            entry[f"{g}_pdf"] = len(pdfs)
        previews = sorted(d.glob("装配_*.jpg"))
        if len(previews) != 5:
            raise AssertionError(f"{d.name}: assembly previews {len(previews)} != 5")
        d_files = [p for p in d.rglob("*") if p.is_file()]
        entry["files"] = len(d_files)
        entry["bytes"] = sum(p.stat().st_size for p in d_files)
        dirs[d.name] = entry
    catalog = fd / "五款融合总览.jpg"
    with Image.open(catalog) as im:
        if im.size != (1940, 2560):
            raise AssertionError(f"五款融合总览.jpg size {im.size}")
    if not (fd / "先读我.txt").is_file():
        raise AssertionError("先读我.txt missing")
    single = fd / "01_design_01_打样.zip"
    full = fd / "五款融合_完整交付.zip"
    z1 = _zip_check(single)
    z2 = _zip_check(full)
    if not z1["ok"] or z1["entries"] != 140:
        raise AssertionError(f"fusion single zip: {z1}")
    if not z2["ok"] or z2["entries"] != 702:
        raise AssertionError(f"fusion full zip: {z2}")
    if not (mw / "01H.png").is_file() or not (mw / "01V.png").is_file():
        raise AssertionError("融合核验 check previews 01H/01V missing")
    if not (mw / "check.jpg").is_file():
        raise AssertionError("融合核验 catalog check.jpg missing")
    fusion_zips = {}
    for p in sorted(fd.glob("*.zip")):
        fusion_zips[p.name] = dict(_zip_check(p), path=_rel(p, root))
    return {"deliveries": dirs, "catalog": {"path": _rel(catalog, root), "size": [1940, 2560],
                                            "bytes": catalog.stat().st_size},
            "check_previews": [_rel(mw / "01H.png", root), _rel(mw / "01V.png", root), _rel(mw / "check.jpg", root)],
            "zips": fusion_zips, "totals": {"files": sum(v["files"] for v in dirs.values()),
                                            "bytes": sum(v["bytes"] for v in dirs.values())}}


def _verify_legacy(root, shell):
    from PIL import Image
    ld = shell / "review" / "artwork_series" / "legacy" / "legacy_delivery"
    styles = {}
    for i in range(1, 6):
        style = ld / f"0{i}_legacy_design_0{i}"
        main, visor = style / "主壳", style / "帽檐"
        if not style.is_dir() or not main.is_dir() or not visor.is_dir():
            raise AssertionError(f"legacy style {style} incomplete")
        with Image.open(main / "主壳母图_原生1280x1024.png") as im:
            if im.size != (1280, 1024):
                raise AssertionError(f"{style.name}: native main master {im.size}")
        for name in ("主壳连图厂家核对包.zip", "H_主壳_分层设计.svg", "说明.md", "模型预览_R.jpg",
                     "H_主壳_实尺寸试贴纸样.pdf", "H_主壳_印刷出血2mm.pdf"):
            if not (main / name).is_file():
                raise AssertionError(f"{style.name}/主壳 missing {name}")
        for name in ("帽檐16片_装配视角预览.jpg", "V_帽檐_分层设计.svg", "V_帽檐_实尺寸试贴纸样.pdf",
                     "V_帽檐_印刷出血2mm.pdf", "帽檐母图.png"):
            if not (visor / name).is_file():
                raise AssertionError(f"{style.name}/帽檐 missing {name}")
        v_raw = sorted((visor / "帽檐16片原色贴图").glob("V*.png"))
        v_trans = sorted((visor / "透明分片").glob("V*.png"))
        if len(v_raw) != 16 or len(v_trans) != 16:
            raise AssertionError(f"{style.name}/帽檐: {len(v_raw)} raw, {len(v_trans)} transparent")
        files = [p for p in style.rglob("*") if p.is_file()]
        styles[style.name] = {"files": len(files), "bytes": sum(p.stat().st_size for p in files),
                              "main_package_bytes": (main / "主壳连图厂家核对包.zip").stat().st_size,
                              "visor_raw": len(v_raw), "visor_transparent": len(v_trans)}
    vendor = {}
    for i in range(1, 6):
        p = ld / f"0{i}_legacy_design_0{i}_厂家套装.zip"
        info = _zip_check(p)
        if not info["ok"] or info["entries"] != 145:
            raise AssertionError(f"vendor zip {p.name}: {info}")
        with zipfile.ZipFile(p) as z:
            names = set(z.namelist())
            for required in ("主壳/H_主壳_分层设计.svg", "帽檐/V_帽檐_分层设计.svg",
                             f"prompts/0{i}_legacy_design_0{i}.txt", "readme.txt",
                             "local_generation_params.json", "主壳/主壳母图_原生1280x1024.png"):
                if required not in names:
                    raise AssertionError(f"{p.name}: missing {required}")
            if z.read("主壳/H_主壳_分层设计.svg").count(b'<g id="print_H') != 24:
                raise AssertionError(f"{p.name}: H layer count")
            if z.read("帽檐/V_帽檐_分层设计.svg").count(b'<g id="print_V') != 16:
                raise AssertionError(f"{p.name}: V layer count")
            if not any(n.startswith("主壳/主壳24片原色贴图/H") for n in names) or \
                    sum(1 for n in names if "主壳24片原色贴图/" in n and n.endswith(".png")) != 24:
                raise AssertionError(f"{p.name}: H raw piece count")
        vendor[p.name] = dict(info, path=_rel(p, root))
    full = ld / "artwork_series_完整交付.zip"
    zf = _zip_check(full)
    with zipfile.ZipFile(full) as z:
        names = z.namelist()
    for i in range(1, 6):
        if sum(1 for n in names if n.startswith(f"0{i}_legacy_design_0{i}/")) != 145:
            raise AssertionError(f"legacy full zip: design {i} not 145 entries")
    if sum(1 for n in names if n.startswith("prompts/")) != 5:
        raise AssertionError("legacy full zip: prompts count != 5")
    for required in ("交付说明.md", "素材来源与设计方向.md", "五款版画总览.jpg"):
        if required not in names:
            raise AssertionError(f"legacy full zip: missing {required}")
    if len(names) != 5 * 145 + 5 + 3 or len(names) != len(set(names)) or zf["testzip"] is not None:
        raise AssertionError(f"legacy full zip entries {len(names)} / {zf}")
    overview = ld / "五款版画总览.jpg"
    with Image.open(overview) as im:
        if im.size != (2520, 2410):
            raise AssertionError(f"五款版画总览.jpg size {im.size}")
    return {"styles": styles, "vendor_zips": vendor,
            "full_zip": dict(zf, path=_rel(full, root), expected_entries=5 * 145 + 5 + 3),
            "overview": {"path": _rel(overview, root), "size": [2520, 2410], "bytes": overview.stat().st_size},
            "totals": {"files": len([p for p in ld.rglob("*") if p.is_file()]),
                       "bytes": sum(p.stat().st_size for p in ld.rglob("*") if p.is_file())}}


def _verify_movable(root, manifest):
    from PIL import Image
    data_dir = root / "movable_data"
    report_path = data_dir / "work" / "蒙版整理报告.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if len(report) != 15:
        raise AssertionError(f"01 report entries {len(report)} != 15")
    for i in range(1, 6):
        for j in range(1, 4):
            key = f"0{i}/element_0{j}"
            p = data_dir / "masks" / f"0{i}" / f"element_0{j}_mask.png"
            if not p.is_file() or key not in report:
                raise AssertionError(f"01 missing mask/report {key}")
            with Image.open(p) as im:
                if im.size != (2000, 1600) or im.mode != "L":
                    raise AssertionError(f"01 {key}: {im.size} {im.mode}")
                import numpy as np
                arr = np.asarray(im)
                if set(np.unique(arr)) - {0, 255}:
                    raise AssertionError(f"01 {key}: mask is not binary")
                area = int((arr > 0).sum())
                if area != report[key]["area_px"]:
                    raise AssertionError(f"01 {key}: report area mismatch")
                if abs(report[key]["coverage"] - round(area / (2000 * 1600), 6)) > 1e-6:
                    raise AssertionError(f"01 {key}: coverage mismatch")
    m04 = report["04/element_01"]
    if "SAM multi-point" not in m04.get("method", "") or len(m04.get("components", [])) != 1:
        raise AssertionError(f"01 04/element_01 repair branch not exercised: {m04.get('method')} {m04.get('components')}")
    if "refined full mask" not in report["02/element_02"].get("method", ""):
        raise AssertionError("01 02/element_02 refined-full branch not exercised")
    qa = data_dir / "work" / "qa_images" / "design_04_element_01_mask_review.jpg"
    if not qa.is_file() or qa.stat().st_size < 5000:
        raise AssertionError("01 QA contact sheet missing")
    return {"report": _rel(report_path, root), "masks": 15,
            "repair_04_01": {"method": m04["method"], "area": m04["area_px"], "components": m04["components"]},
            "refined_02_02": {"method": report["02/element_02"]["method"], "area": report["02/element_02"]["area_px"]},
            "qa_sheet": {"path": _rel(qa, root), "bytes": qa.stat().st_size},
            "totals": {"files": len([p for p in data_dir.rglob("*") if p.is_file()]),
                       "bytes": sum(p.stat().st_size for p in data_dir.rglob("*") if p.is_file())}}


def _verify_cutlines(shell):
    folder = shell / "平面出图"
    names = sorted(p.name for p in folder.glob("*"))
    expected = ["H_主壳_刀线.dxf", "H_主壳_刀线.svg", "V_帽檐_刀线.dxf", "V_帽檐_刀线.svg"]
    if names != expected:
        raise AssertionError(f"平面出图 cut lines: {names}")
    return {n: (folder / n).stat().st_size for n in names}


def _prepare_cutlines(shell):
    """Expose the core board cut lines under <shell>/平面出图 (read by 融合出图 / 预览_)."""
    dst = shell / "平面出图"
    dst.mkdir(exist_ok=True)
    src = shell / "review" / "artwork_series" / "deliveries" / "01_design_01"
    for rel in ("主壳/H_主壳_刀线.svg", "主壳/H_主壳_刀线.dxf",
                "帽檐/V_帽檐_刀线.svg", "帽檐/V_帽檐_刀线.dxf"):
        shutil.copy2(src / rel, dst / Path(rel).name)


def _check_no_fitz():
    scripts = [ATLAS_DIR / "融合出图.py", COMP_DIR / "融合核验.py", ATLAS_DIR / "打包_五款头盔版画.py",
               ATLAS_DIR / "出图_非对称.py", ATLAS_DIR / "studio.py", COMP_DIR / "融合预览.py"]
    bad = {}
    for p in scripts:
        text = p.read_text(encoding="utf-8")
        hits = [ln.strip() for ln in text.splitlines() if FITZ_IMPORT_RX.search(ln)]
        if hits:
            bad[p.name] = hits
    if bad:
        raise AssertionError(f"PyMuPDF/fitz still imported: {bad}")
    return True


# ---------------------------------------------------------------------------
# main pipeline
# ---------------------------------------------------------------------------
def run_pipeline(root, dpi=atlas_fixture.DPI, with_mapping=False, timeout=300):
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    shell = root / ATLAS_REL
    commands = []
    timings = {}
    t_all = time.perf_counter()
    env_atlas = _env(root, shell, "atlas")
    env_proj = _env(root, shell, "project")
    env_mov = _env(root, shell, "movable")

    print(f"[1/9] extended neutral fixture -> {root}", flush=True)
    t0 = time.perf_counter()
    manifest = extras_fixture.build_project(root, dpi=dpi)
    timings["fixture"] = round(time.perf_counter() - t0, 3)
    print(f"      atlas fixture + {len(manifest['source_images'])} pic() sources + "
          f"{len(manifest['movable_masks'])} raw masks ({timings['fixture']} s)", flush=True)

    print("[2/9] original composition chain: 融合母图.py 1..5 -> 非对称构图.py 1..5", flush=True)
    t0 = time.perf_counter()
    _run(commands, "composition", "融合母图.py 1..5", COMP_DIR / "融合母图.py", ["1", "2", "3", "4", "5"], env_proj, root, timeout)
    _run(commands, "composition", "非对称构图.py 1..5", COMP_DIR / "非对称构图.py", ["1", "2", "3", "4", "5"], env_proj, root, timeout)
    timings["composition"] = round(time.perf_counter() - t0, 3)
    composition = _verify_composition(root, shell)
    print(f"      10 merge masters + 20 L/R masters (2000x1600) ({timings['composition']} s)", flush=True)

    print("[3/9] original core 出图_非对称.py on the composed masters", flush=True)
    rec = _run(commands, "core", "出图_非对称.py", ATLAS_DIR / "出图_非对称.py", [], env_atlas, root, timeout)
    timings["core"] = rec["seconds"]
    for line in rec["stdout"].splitlines():
        print("      | " + line, flush=True)
    _prepare_cutlines(shell)
    cutlines = _verify_cutlines(shell)
    core = production_atlas.collect_artifacts(shell, manifest)
    print(f"      core deliveries: {core['counts']} ({timings['core']} s)", flush=True)

    print("[4/9] 生成_五款非对称总览.py", flush=True)
    out = shell / "review" / "artwork_series" / "deliveries" / "五款非对称总览.jpg"
    t0 = time.perf_counter()
    _run(commands, "atlas-overview", "生成_五款非对称总览.py", ATLAS_DIR / "生成_五款非对称总览.py", [], env_atlas, root, timeout)
    from PIL import Image
    with Image.open(out) as im:
        if im.size != (1800, 2150) or im.mode != "RGB":
            raise AssertionError(f"五款非对称总览.jpg: {im.size} {im.mode}")
    asym_overview = {"path": _rel(out, root), "size": [1800, 2150], "bytes": out.stat().st_size}
    timings["asym_overview"] = round(time.perf_counter() - t0, 3)
    print(f"      {asym_overview['path']} {asym_overview['bytes']} bytes ({timings['asym_overview']} s)", flush=True)

    print("[5/9] 融合预览.py 0..5 -> 融合出图.py 1..5 -> 融合核验.py 1 all", flush=True)
    t0 = time.perf_counter()
    _run(commands, "fusion-preview", "融合预览.py 0..5", COMP_DIR / "融合预览.py", ["0", "1", "2", "3", "4", "5"], env_proj, root, timeout)
    _run(commands, "fusion-delivery", "融合出图.py 1..5", ATLAS_DIR / "融合出图.py", ["1", "2", "3", "4", "5"], env_proj, root, timeout)
    chk = _run(commands, "fusion-acceptance", "融合核验.py 1 all", COMP_DIR / "融合核验.py", ["1", "all"], env_proj, root, timeout)
    for line in chk["stdout"].splitlines():
        print("      | " + line, flush=True)
    fusion = _verify_fusion(root, shell)
    timings["fusion"] = round(time.perf_counter() - t0, 3)
    print(f"      fusion deliveries {fusion['totals']['files']} files / {fusion['totals']['bytes'] / 1e6:.1f} MB, "
          f"full zip {fusion['zips']['五款融合_完整交付.zip']['entries']} entries ({timings['fusion']} s)", flush=True)

    print("[6/9] legacy chain: 预览_版画主壳单侧连图.py x5 -> 生成_五款版画帽檐套装.py x5 -> 总览 -> 打包", flush=True)
    t0 = time.perf_counter()
    legacy = shell / "review" / "artwork_series" / "legacy" / "legacy_delivery"
    main_masters = [shell / "review" / "legacy_design_neutral_主壳单侧母图5比4.png"] + [
        root / "neutral_assets" / "main_masters" / f"main_{i}.png" for i in range(2, 6)]
    for i, art in enumerate(main_masters, 1):
        _run(commands, "legacy-main", f"预览_版画主壳单侧连图.py #{i}", ATLAS_DIR / "预览_版画主壳单侧连图.py",
             ["--art", art, "--output-dir", legacy / f"0{i}_legacy_design_0{i}" / "主壳"], env_proj, root, timeout)
        _run(commands, "legacy-visor", f"生成_五款版画帽檐套装.py #{i}", ATLAS_DIR / "生成_五款版画帽檐套装.py",
             ["--art", root / "neutral_assets" / "visor_masters" / f"visor_{i}.png",
              "--output-dir", legacy / f"0{i}_legacy_design_0{i}"], env_proj, root, timeout)
        extras_fixture.style_extra_files(root, i)
    _run(commands, "legacy-overview", "生成_五款版画总览.py", ATLAS_DIR / "生成_五款版画总览.py", [], env_proj, root, timeout)
    pack = _run(commands, "legacy-package", "打包_五款头盔版画.py", ATLAS_DIR / "打包_五款头盔版画.py", [], env_proj, root, timeout)
    for line in pack["stdout"].splitlines():
        print("      | " + line, flush=True)
    legacy_info = _verify_legacy(root, shell)
    timings["legacy"] = round(time.perf_counter() - t0, 3)
    print(f"      legacy styles {legacy_info['styles'] and len(legacy_info['styles'])}, "
          f"full zip {legacy_info['full_zip']['entries']} entries / {legacy_info['full_zip']['bytes'] / 1e6:.1f} MB "
          f"({timings['legacy']} s)", flush=True)

    print("[7/9] movable/01_整理蒙版.py (15 neutral raw masks)", flush=True)
    t0 = time.perf_counter()
    _run(commands, "movable-masks", "01_整理蒙版.py", MOVABLE_DIR / "01_整理蒙版.py", [], env_mov, root, timeout)
    movable = _verify_movable(root, manifest)
    timings["movable"] = round(time.perf_counter() - t0, 3)
    print(f"      04/element_01: {movable['repair_04_01']['method'][:60]}... ({timings['movable']} s)", flush=True)

    mapping = None
    if with_mapping:
        print("[8/9] optional 非对称映射.py 1..5", flush=True)
        t0 = time.perf_counter()
        _run(commands, "asym-mapping", "非对称映射.py 1..5", COMP_DIR / "非对称映射.py", ["1", "2", "3", "4", "5"], env_proj, root, timeout)
        cs = shell / "review" / "artwork_series" / "composition_src"
        produced = sorted(p.name for p in cs.glob("*.jpg"))
        expected = sorted([f"{m}{i}.jpg" for i in range(1, 6) for m in "RLEBV"] + [f"t{i}.jpg" for i in range(1, 6)])
        # composition_src already holds hl2..vl5 / hr5 / vr5 preview JPGs from 非对称构图.py
        missing = sorted(set(expected) - set(produced))
        if missing:
            raise AssertionError(f"非对称映射 outputs missing: {missing}")
        mapping = {"outputs": expected, "count": len(expected),
                   "other_jpg_in_dir": sorted(set(produced) - set(expected))}
        timings["asym_mapping"] = round(time.perf_counter() - t0, 3)
        print(f"      {len(expected)} previews ({timings['asym_mapping']} s)", flush=True)
    else:
        print("[8/9] optional 非对称映射.py skipped (pass --with-mapping to run it)", flush=True)

    print("[9/9] studio.py smoke + verification + summary", flush=True)
    studio = _studio_smoke(commands, env_atlas, root)
    print(f"      studio: imported={studio['imported']} crop_ok={studio['crop_ok']} gui={studio['gui']}", flush=True)
    no_fitz = _check_no_fitz()
    timings["total"] = round(time.perf_counter() - t_all, 3)

    checks = {
        "commands": len(commands),
        "commands_all_zero": all(c["returncode"] == 0 for c in commands),
        "composition_masters": len(composition["final_masters"]),
        "core_delivery_files": core["counts"]["delivery_files"],
        "core_raw_png": core["counts"]["raw_png"],
        "core_pdf": core["counts"]["pdf"],
        "asym_overview": asym_overview["bytes"] > 50000,
        "fusion_deliveries": len(fusion["deliveries"]),
        "fusion_full_zip": fusion["zips"]["五款融合_完整交付.zip"]["entries"],
        "legacy_vendor_zips": len(legacy_info["vendor_zips"]),
        "legacy_full_zip": legacy_info["full_zip"]["entries"],
        "legacy_overview": legacy_info["overview"]["bytes"] > 50000,
        "movable_masks": movable["masks"],
        "studio_import_crop": bool(studio["imported"] and studio["crop_ok"]),
        "studio_gui": studio["gui"],
        "no_fitz_import": bool(no_fitz),
        "asym_mapping": mapping["count"] if mapping else None,
    }
    summary = {
        "schema": "production_extras_summary/1",
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "python": sys.version.split()[0],
        "root": str(root),
        "shell_atlas": str(shell),
        "fixture": {
            "source_images": len(manifest["source_images"]),
            "movable_raw_masks": len(manifest["movable_masks"]),
            "pic_ids": list(extras_fixture.SOURCE_IDS),
            "main_masters": manifest["main_masters"],
            "visor_masters": manifest["visor_masters"],
        },
        "commands": commands,
        "composition": composition,
        "core": {"counts": core["counts"], "full_zip": core["full_zip"],
                 "pdf_count": len(core["pdfs"]), "cutlines": cutlines},
        "asym_overview": asym_overview,
        "fusion": fusion,
        "legacy": legacy_info,
        "movable": movable,
        "studio": studio,
        "asym_mapping": mapping,
        "limitations": {
            "studio_mainloop": "Tk event loop is not entered; Studio is constructed (withdraw/update/destroy) only when a display is available.",
            "models": "generation scripts needing MOSS/SD weights and prompts are out of scope for this fixture.",
            "release": "release scripts (09/11/12, delivery self-check, reconciliation) are covered by other fixtures, not here.",
        },
        "timings_seconds": timings,
        "checks": checks,
    }
    out = root / "production_extras_summary.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"      summary: {out}", flush=True)
    print(f"done in {timings['total']} s: " + ", ".join(f"{k} {v}" for k, v in timings.items() if k != "total"), flush=True)
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=None, help="project workspace directory (default: a new temporary directory)")
    ap.add_argument("--dpi", type=int, default=atlas_fixture.DPI)
    ap.add_argument("--with-mapping", action="store_true", help="also run composition/非对称映射.py 1..5 (about 8 s)")
    ap.add_argument("--overwrite", action="store_true", help="clear an existing non-empty --root first")
    ap.add_argument("--timeout", type=int, default=300, help="per-command timeout in seconds")
    args = ap.parse_args(argv)
    if args.root:
        root = Path(args.root).resolve()
        if root.exists() and any(root.iterdir()):
            if not args.overwrite:
                ap.error(f"--root is not empty: {root} (pass --overwrite to clear it)")
            shutil.rmtree(root)
    else:
        root = Path(tempfile.mkdtemp(prefix="helmet_extras_run_"))
    summary = run_pipeline(root, dpi=args.dpi, with_mapping=args.with_mapping, timeout=args.timeout)
    return 0 if summary["checks"]["commands_all_zero"] else 1


if __name__ == "__main__":
    sys.exit(main())
