# -*- coding: utf-8 -*-
"""Cut artwork with the REAL Shell85 helmet unfold data and masks.

This is the real-shape counterpart of the synthetic ``examples/production_atlas.py``
fixture: it uses the published original helmet assets under ``helmet_atlas/``
(``atlas_specs.json`` = original 展开数据.json, 40 real masks + 40 guide SVGs,
20 连图数据 fields, 16 预览数据 views) and executes the original reference atlas
script ``workflow/reference/atlas/出图_非对称.py`` (export/groupmap/previewmap/
接缝过渡) on a newly generated neutral artwork.  No original private artwork,
prompt, weight or viewer is used; the model archive is not needed to cut.

Default (new neutral test artwork, handy for checking the pipeline)::

    python examples/helmet_cut_demo.py --out examples/out/helmet_cut_demo --designs 1
    python examples/helmet_cut_demo.py --designs 1 2 3 4 5   # all five, ~2.5 min

Use your own artwork: put 2000x1600 PNG masters in a folder and pass
``--art-dir``.  For design N the names are ``hrN.png`` (shell right),
``hlN.png`` (shell left), ``vrN.png`` (visor right), ``vlN.png`` (visor left).
For the mirrored design 01 only the two right masters are required; the left
ones are generated as horizontal mirrors when missing.  Designs 02-05 need all
four files::

    python examples/helmet_cut_demo.py --art-dir my-art\\design_01 --designs 1 --out examples/out/my_design_01
    python examples/helmet_cut_demo.py --art-dir my-art --designs 1 2 3 4 5 --out examples/out/my_art

Outputs (gitignored default dir): full original-format delivery tree for the
selected designs (raw/transparent 40 real-shaped panels each, per-piece cutline
SVGs, board SVG/DXF, proof + bleed PDFs, layered design SVG, assembly previews,
single-design zip; full zip when all five designs were built) and
``helmet_cut_demo_report.json``.  Committed compact examples live in
``helmet_atlas/real_cut_demo/``.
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
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
ATLAS = ROOT / "helmet_atlas"
ORIGINAL_SCRIPT = ROOT / "workflow" / "reference" / "atlas" / "出图_非对称.py"
W, H = 2000, 1600


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def make_neutral_master(i: int, *, visor: bool) -> Image.Image:
    """Deterministic newly generated abstract 2000x1600 artwork (not private art)."""
    yy, xx = np.mgrid[0:H, 0:W]
    a = np.zeros((H, W, 3), np.uint8)
    if visor:
        a[..., 0] = (35 + i * 22 + xx * 150 // W) % 256
        a[..., 1] = (105 + i * 14 + yy * 90 // H) % 256
        a[..., 2] = (125 + i * 17 + (W - xx) * 95 // W) % 256
    else:
        a[..., 0] = (40 + i * 25 + xx * 120 // W) % 256
        a[..., 1] = (90 + i * 18 + yy * 110 // H) % 256
        a[..., 2] = (120 + i * 12 + (xx + yy) * 70 // (W + H)) % 256
    im = Image.fromarray(a, "RGB")
    d = ImageDraw.Draw(im)
    for k in range(7):
        cx = (k * 337 + i * 111 + (37 if visor else 0)) % W
        cy = (k * 251 + i * 77 + (29 if visor else 0)) % H
        r = 130 + 38 * k
        col = (245, 225, 190) if k % 2 == 0 else (225, 240, 235)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=10)
        if k % 2 == 0:
            d.line((cx - r, cy, cx + r, cy), fill=col, width=6)
            d.line((cx, cy - r, cx, cy + r), fill=col, width=6)
    return im


def _check_master(path: Path) -> None:
    try:
        with Image.open(path) as im:
            if im.size != (W, H):
                raise SystemExit(f"{path}: expected a {W}x{H} PNG master, got {im.width}x{im.height}")
    except OSError as exc:
        raise SystemExit(f"{path}: cannot read PNG master ({exc})")


def _copy_user_masters(art_dir: Path, comp: Path, designs: list[int]) -> list[str]:
    """Copy --art-dir masters; for mirrored design 01 auto-mirror missing left."""
    if not art_dir.is_dir():
        raise SystemExit(f"--art-dir does not exist or is not a directory: {art_dir}")
    auto_mirrored: list[str] = []
    expected: list[str] = []
    for i in designs:
        for g, visor in (("h", False), ("v", True)):
            right = art_dir / f"{g}r{i}.png"
            left = art_dir / f"{g}l{i}.png"
            expected += [right.name, left.name]
            if not right.is_file():
                raise SystemExit(f"missing master {right} in --art-dir {art_dir}; expected names: {', '.join(expected)}")
            _check_master(right)
            shutil.copy2(right, comp / f"{g}r{i}.png")
            if left.is_file():
                _check_master(left)
                shutil.copy2(left, comp / f"{g}l{i}.png")
            elif i == 1:
                # Design 01 is the mirrored design: left = horizontal mirror of right.
                with Image.open(right) as im:
                    ImageOps.mirror(im.convert("RGB")).save(comp / f"{g}l{i}.png")
                auto_mirrored.append(f"{g}l1.png")
            else:
                raise SystemExit(
                    f"missing master {left} in --art-dir {art_dir}; design {i} is not mirrored, so it needs "
                    f"{g}r{i}.png and {g}l{i}.png (right and left masters)"
                )
    return auto_mirrored


def prepare_workspace(out: Path, designs: list[int], art_dir: Path | None = None) -> tuple[Path, list[str]]:
    run = out / "run"
    if run.exists():
        shutil.rmtree(run)
    comp = run / "review" / "artwork_series" / "composition_src"
    comp.mkdir(parents=True)
    shutil.copy2(ATLAS / "atlas_specs.json", run / "atlas_specs.json")
    for sub in ("templates", "连图数据", "预览数据"):
        shutil.copytree(ATLAS / sub, run / sub)
    auto_mirrored: list[str] = []
    if art_dir is not None:
        auto_mirrored = _copy_user_masters(art_dir, comp, designs)
    else:
        for i in designs:
            for g, visor in (("h", False), ("v", True)):
                for side in ("r", "l"):
                    make_neutral_master(i, visor=visor).save(comp / f"{g}{side}{i}.png", compress_level=3)
    return run, auto_mirrored


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(HERE / "out" / "helmet_cut_demo"), help="output dir (default examples/out/helmet_cut_demo, gitignored)")
    ap.add_argument("--designs", nargs="+", type=int, default=[1], choices=[1, 2, 3, 4, 5], help="which designs to build, 1-5 (default: 1)")
    ap.add_argument("--art-dir", default=None,
                    help="use your own 2000x1600 PNG masters instead of the neutral test pattern: "
                         "hrN.png/hlN.png/vrN.png/vlN.png (shell right/left, visor right/left). "
                         "Design 01 is mirrored: only hr1.png and vr1.png are required, left is auto-mirrored. "
                         "Designs 02-05 need all four files each.")
    ap.add_argument("--python", default=sys.executable, help="python executable for the original script subprocess")
    args = ap.parse_args(argv)
    out = Path(args.out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    spec = json.loads((ATLAS / "atlas_specs.json").read_text(encoding="utf-8-sig"))
    t0 = time.time()
    designs = sorted(set(args.designs))
    art_dir = Path(args.art_dir).expanduser().resolve() if args.art_dir else None
    run, auto_mirrored = prepare_workspace(out, designs, art_dir)
    # Build with the ORIGINAL reference entry point, pointed at the real assets.
    code = (
        "import importlib.util, json, sys\n"
        f"p = {str(ORIGINAL_SCRIPT)!r}\n"
        "spec = importlib.util.spec_from_file_location('real_helmet_atlas', p)\n"
        "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
        f"for i in {designs!r}:\n"
        "    d = m.make(i); m.validate(d); z = m.package(d); print('BUILT', d.name, z.name, flush=True)\n"
        f"if {designs!r} == [1, 2, 3, 4, 5]:\n"
        "    print('FULLZIP', m.package_all().name, flush=True)\n"
    )
    env = {**os.environ, "HELMET_ATLAS_DIR": str(run), "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    proc = subprocess.run([args.python, "-B", "-X", "utf8", "-c", code], cwd=str(run), env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    (out / "build.log").write_text((proc.stdout or "") + ("\n[stderr]\n" + proc.stderr if proc.stderr else ""), encoding="utf-8")
    if proc.returncode != 0:
        print(proc.stdout[-1200:]); print(proc.stderr[-1200:], file=sys.stderr)
        raise SystemExit(f"original atlas script failed with exit {proc.returncode}; see {out / 'build.log'}")
    deliveries = run / "review" / "artwork_series" / "deliveries"
    built = []
    for i in designs:
        d = deliveries / f"{i:02d}_design_{i:02d}"
        hs = sorted((d / "主壳" / "透明分片").glob("*.png")); vs = sorted((d / "帽檐" / "透明分片").glob("*.png"))
        raw = sorted((d / "主壳" / "原色分片").glob("*.png")) + sorted((d / "帽檐" / "原色分片").glob("*.png"))
        svgs = sorted((d / "主壳" / "刀线").glob("*.svg")) + sorted((d / "帽檐" / "刀线").glob("*.svg"))
        pdfs = sorted((d / "主壳").glob("*.pdf")) + sorted((d / "帽檐").glob("*.pdf"))
        if not (len(hs) == 24 and len(vs) == 16 and len(raw) == 40 and len(svgs) == 40 and len(pdfs) == 4):
            raise SystemExit(f"design {i}: unexpected real-cut counts H={len(hs)} V={len(vs)} raw={len(raw)} svg={len(svgs)} pdf={len(pdfs)}")
        built.append({"design": d.name, "H_transparent": len(hs), "V_transparent": len(vs), "raw_panels": len(raw), "per_piece_svg": len(svgs), "pdfs": len(pdfs), "zip": (deliveries / f"{d.name}_打样.zip").is_file()})
    report = {
        "schema": "helmet-real-cut-demo-report/1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "source": "helmet_atlas (real Shell85 model/unfold data, real masks/guides, real 连图数据/预览数据)",
        "geometry_kind": "real_helmet_shell85",
        "spec_sha256": sha256(ATLAS / "atlas_specs.json"),
        "templates": len(list((ATLAS / "templates").glob("*"))),
        "boards": {k: {"width_mm": v["wh"][0], "height_mm": v["wh"][1], "slots": len(v["slots"])} for k, v in spec["boards"].items()},
        "designs": built,
        "seconds": round(time.time() - t0, 1),
        "work_dir": str(run),
        "artwork_source": ("user-supplied masters via --art-dir" if art_dir is not None else "new neutral procedural test artwork"),
        "artwork": ("user-supplied artwork via --art-dir (not the neutral test pattern)" if art_dir is not None else "new neutral procedural test artwork (not original private art)"),
        "auto_mirrored_left_for_design_01": auto_mirrored,
        "original_script": "workflow/reference/atlas/出图_非对称.py",
    }
    (out / "helmet_cut_demo_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[done] real Shell85 cut: {len(built)} design(s), H24+V16=40 real-shaped panels each, {report['seconds']} s -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
