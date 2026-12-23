# Helmet Sticker Cutting & Art Pipeline

Turn one illustration into **40 stickers that fit a real helmet**: 24 shell panels and 16 visor panels. The pipeline unfolds the artwork along the helmet surface, cuts each panel with the real outline, blends the centre seam, and exports transparent layers, cutlines, 1:1 proof PDFs and assembly previews.

This repository includes the **original Shell85 helmet model and its real unfold/cutting data**, a ready-to-open browser demo, and a reusable Python implementation.

[中文](README.md) · License [MITNC-1.0](LICENSE) (source-available: use, modify and share freely; Anthropic use is not permitted; not an OSI-approved license)

## Cover: four original finished helmets — designs 02–05 (author-authorized)

<p align="center">
  <a href="original_results/README.md"><img src="original_results/preview/02_土星环下_装配_右侧.jpg" width="24%" alt="02 Saturn Ring finished"></a>
  <a href="original_results/README.md"><img src="original_results/preview/03_夜渡东京湾_装配_右侧.jpg" width="24%" alt="03 Tokyo Bay Night finished"></a>
  <a href="original_results/README.md"><img src="original_results/preview/04_花岸守望_装配_右侧.jpg" width="24%" alt="04 Flower Shore finished"></a>
  <a href="original_results/README.md"><img src="original_results/preview/05_群峰引航_装配_右侧.jpg" width="24%" alt="05 Mountain Peaks finished"></a>
</p>

<p align="center"><sub>02 Saturn Ring · 03 Tokyo Bay Night · 04 Flower Shore · 05 Mountain Peaks — the last four of the original five finished designs (01 is not uploaded)</sub></p>

The four single-design packages (about 460–660 MB each: 24 shell + 16 visor raw/transparent panels, cutlines, layered design, proof/bleed PDFs and five assembly previews) are attached to Release v1.1.0. Previews, file lists and SHA-256 are in [`original_results/README.md`](original_results/README.md) / [Release v1.1.0](https://github.com/blyatgu/helmet-art-pipeline/releases/tag/v1.1.0).

## See it first: the real helmet cut

**Live homepage:** https://blyatgu.github.io/helmet-art-pipeline/ — it opens with the **02–05 original finished covers**; below that come the real-helmet neutral cut images (40 panels, assembly preview, unfold heatmap) and algorithm notes, and the offline synthetic demo further down. You can also download or clone the repository and double-click `examples/demo/index.html` locally (self-contained and offline). **Clicking an `.html` file on the GitHub source page only shows its source; use the online link or open the downloaded files locally.**

- [`40片真实轮廓总览.jpg`](helmet_atlas/real_cut_demo/preview/40片真实轮廓总览.jpg): all 40 real panel outlines at once
- [`H_主壳_实尺寸试贴纸样.pdf`](helmet_atlas/real_cut_demo/pdf/H_主壳_实尺寸试贴纸样.pdf) / [`V_帽檐_实尺寸试贴纸样.pdf`](helmet_atlas/real_cut_demo/pdf/V_帽檐_实尺寸试贴纸样.pdf): 1:1 proof sheets
- [`装配_右侧.jpg`](helmet_atlas/real_cut_demo/preview/装配_右侧.jpg): neutral test artwork assembled on the real helmet

![40 real helmet-shaped panels](helmet_atlas/real_cut_demo/preview/40片真实轮廓总览.jpg)

> The artwork is a newly drawn neutral test pattern used to check shapes, cutlines and workflow; it is not one of the original five designs.

**Keep the two parts apart:**

- **Real helmet**: `helmet_atlas/` + `examples/helmet_cut_demo.py`, using the real model, real unfold data and real masks. The pictures above, the 1:1 PDFs and the [cutting-algorithm notes](helmet_atlas/docs/切分算法说明.md) all come from it.
- **Offline synthetic demo (not the real helmet)**: `examples/demo/viewer.html` (neutral ellipsoid 3D preview, not real helmet geometry) and `workbench.html` (9 movable transparent layers). Three original procedural scenes show layer editing, the workbench and packaging. The lower part of the online page and the local files open this demo.

## The original helmet model and cutting workflow

The original model, unfold data and templates live in [`helmet_atlas/`](helmet_atlas/README.md). They are first-party work by the project author and are published under MITNC-1.0.

- **Original model**: [`helmet_atlas/model/helmet_shell85_assembly_unfold.blend.7z`](helmet_atlas/model/helmet_shell85_assembly_unfold.blend.7z) — a Blender 5.2.2 LTS project with 148 objects, 6 scenes, 40 sticker panels and 3 embedded export scripts. You can also download the uncompressed `.blend` directly from [Release v1.1.0](https://github.com/blyatgu/helmet-art-pipeline/releases/tag/v1.1.0).
- **Cut data**: [`helmet_atlas/atlas_specs.json`](helmet_atlas/atlas_specs.json) stores the real millimetre outline, bleed, safety inset and board slot for every panel. Shell board 740×505 mm, visor board 440×285 mm, 600 dpi.
- **Masks and guides**: [`helmet_atlas/templates/`](helmet_atlas/templates/) holds 40 mask PNGs and 40 guide SVGs. White is the sticker area; orange is the 2 mm bleed, magenta the cutline, green the 2 mm safety inset.
- **3D mapping**: `连图数据/` (20 files) and `预览数据/` (mapping fields plus white-model previews) map flat artwork back onto the curved helmet and drive the assembly previews.
- **Process guide**: [`helmet_atlas/docs/切割流程_从模型到头盔形状贴纸.md`](helmet_atlas/docs/切割流程_从模型到头盔形状贴纸.md). **How panels are split and unfolded (algorithms)**: [`helmet_atlas/docs/切分算法说明.md`](helmet_atlas/docs/切分算法说明.md). The scripts that lived inside the original `.blend` are exported to [`helmet_atlas/blender_scripts/`](helmet_atlas/blender_scripts/).

The short version:

1. The shell is split into 40 sticker panels in Blender and unfolded to flat boards.
2. Each panel's unfolded outline, bleed and safety line are saved into `atlas_specs.json`, masks and guide SVGs.
3. Prepare left/right masters (all 2000×1600 PNGs): **designs 02–05 have independent sides and need four files each — `hr{N}.png`, `hl{N}.png`, `vr{N}.png`, `vl{N}.png`**; **design 01 is mirrored and normally needs only `hr1.png` and `vr1.png`** — the script mirrors the left side automatically (supply `hl1.png`/`vl1.png` only if you want to override it).
4. Run the original export script `workflow/reference/atlas/出图_非对称.py`. It frames each panel on the real curved surface, blends within 20 mm of the centre seam, clips with the real masks, and writes transparent panels, SVG/DXF cutlines, proof PDFs and assembly previews.

**Cut a neutral test artwork on the real helmet geometry:**

```powershell
python -m pip install -r requirements.txt
python examples/helmet_cut_demo.py --designs 1
```

About 30 seconds. Results go to `examples/out/helmet_cut_demo/`: 24 shell + 16 visor real-shaped panels, 40 per-panel cutline SVGs, board SVG/DXF, two 1:1 proof PDFs, five assembly previews and a zip. Use `--designs 1 2 3 4 5` for all five neutral designs (about 2.5 minutes). **This run cuts a newly generated neutral test pattern, not your artwork.**

**Use your own artwork:**

1. Prepare 2000×1600 PNG masters named by design number N:
   - `hr{N}.png` = shell right master, `vr{N}.png` = visor right master;
   - `hl{N}.png` = shell left master, `vl{N}.png` = visor left master;
   - **design 01 is mirrored**: put only `hr1.png` and `vr1.png` in the folder and the script creates the left masters by horizontal mirror; you can also supply `hl1.png`/`vl1.png` yourself;
   - **designs 02–05 have independent left/right images**: supply all four files for each design.
2. Point `--art-dir` at the folder and choose designs with `--designs`:

```powershell
# Design 01 only (folder contains hr1.png and vr1.png; left masters are mirrored)
python examples/helmet_cut_demo.py --art-dir 'my-art\design_01' --designs 1 --out examples/out/my_design_01

# All five designs (18 files: hr1/vr1 for 01 + four files each for 02–05; add hl1/vl1 to supply your own left images for 01)
python examples/helmet_cut_demo.py --art-dir 'my-art' --designs 1 2 3 4 5 --out examples/out/my_art
```

The output format is the same as the neutral run, under `--out`; `helmet_cut_demo_report.json` records `artwork_source` as user-supplied masters.

**Errors on route A:** with `--art-dir`, a missing master, a master that is not 2000×1600, or a missing left master for 02–05 fails immediately with a message naming the expected file. You can also call the original `出图_非对称.py` directly after arranging `helmet_atlas/atlas_specs.json`, `helmet_atlas/templates/`, `helmet_atlas/连图数据/`, `helmet_atlas/预览数据/` and the masters in a workspace as shown in section 6 of the process guide and setting `HELMET_ATLAS_DIR`; that script builds all five designs by default, while `--art-dir` is shorter for one or a few designs.

**Route B: paint one panel at a time (use each panel's `px`, not 2000×1600)**

Open `helmet_atlas/templates/<code>_辅助线.svg` from the repository: it is a 600 dpi, 1:1 millimetre single-panel canvas; its pixel size is the `px` of that panel in `helmet_atlas/atlas_specs.json`. For example, `H01R` is 345.88032×73.07683 mm = `px [8170, 1726]`; `V08L` is `px [618, 426]`. Paint at that pixel size and save it as `贴图/<code>.png` in your workspace (e.g. `my-panel-edit\贴图\H01R.png`), complete the 40 baseline textures, then re-export with `workflow/reference/atlas/export.py`. `export.py` checks that each texture equals **its own panel's px**, not 2000×1600. See section 6 of the process guide for baseline generation, copying and commands.
Before printing, check the 100 mm scale bar; the shell covers about 86% of the surface and the visor about 60%, with vents, mounting holes and structural ribs left open. Stretch, adhesive and material behaviour still need a physical sample fit.

## Offline demo and Python package

`examples/demo/` is the no-Python demo: three procedural scenes (Sunrise Ridge, Moon Harbor, Aurora Lake), each with three movable layers, nine in total.

**Download the offline demo package directly**: Release v1.1.0 asset `helmet-art-demo_1.1.0.zip` (**12,107,025 B**, sha256 `7c200e84bb6d6fa5ea226193bc4b2a99f11a251163d06d51b237735eb3add9f8`). Unzip and open `index.html`; it contains the synthetic demo, the real-helmet neutral cut previews and the 02–05 covers (`real/`, 7 images; cloning the repository works too).
 The base images were edited in place by a real local Stable Diffusion 1.5 Inpainting run; weights are not bundled and must be supplied by the caller. Without weights, a deterministic CPU harmonic-diffusion fallback uses the same constraint pipeline and is clearly labelled as non-SD.

![Neutral ellipsoid 3D preview linked to the workbench (not the real helmet)](docs/assets/demo-viewer.png)

The reusable code lives in [`src/helmet_art/`](src/helmet_art/): composition, UV panel cutting and cutlines, C1 seam blending, inpainting provider interface, transparent-layer constraints, workbench/viewer builders, release packaging and rollback. `examples/build_demo.py` rebuilds the whole demo in one command.

## What is where

| Looking for | Go to |
|---|---|
| Original helmet model, unfold data, masks, cut demo and process guide | [`helmet_atlas/`](helmet_atlas/README.md) |
| Original finished helmets 02–05 (previews + single-design packages) | [`original_results/`](original_results/README.md) |
| Cut a test or your own artwork on the real helmet shape | [`examples/helmet_cut_demo.py`](examples/helmet_cut_demo.py) |
| Ready-to-open offline workbench, 3D preview and demo pages | [`examples/demo/`](examples/demo/) |
| Reusable Python implementation | [`src/helmet_art/`](src/helmet_art/) |
| Rebuild scripts, staged production, release and rollback | [`examples/`](examples/) |
| Public counterparts of the original 38 scripts (logic kept; private themes and recipes replaced) | [`workflow/reference/`](workflow/reference/README.md) |
| Technical details, data formats, privacy and licensing | [`docs/`](docs/) |
| Automated tests | [`tests/`](tests/) |

All 38 original production and delivery scripts have public counterparts. The atlas, movable assets, workbench, viewer and release chains run on neutral test data and are covered by tests. **The finished results of designs 02–05 (original artwork, panels, PDFs and previews) are published under the author's authorization in [`original_results/`](original_results/README.md) and as Release assets**; design 01, original prompts, the old viewer, historical QA and model weights remain private.

## Run it yourself

Python 3.10+ is required. Base dependencies are in `requirements.txt` (numpy, Pillow, opencv-python-headless, reportlab). Browser tests also need `requirements-dev.txt` and Chrome/Chromium (set `CHROME_PATH` if it is not in the default location). **The real SD 1.5 rebuild additionally needs torch, diffusers and an NVIDIA CUDA GPU; everything else runs without them.**

```powershell
# 0) Base dependencies (enough for cutting, CPU rebuild and most tests)
python -m pip install -r requirements.txt

# 1) Real helmet-shape cut (about 30 s per design; output in examples/out/helmet_cut_demo)
python examples/helmet_cut_demo.py --designs 1

# 2) Rebuild the offline demo — default/recommended: no-weight CPU fallback (no torch/diffusers/GPU needed)
#    ~1 min; writes examples/out/demo_harmonic and never overwrites the committed examples/demo
python examples/build_demo.py --inpaint harmonic

# Optional: rebuild with real local SD 1.5 Inpainting (~65–70 s; NVIDIA CUDA GPU required)
# requirements.txt does NOT include torch/diffusers; install the optional runtime first
# (tested with Python 3.10 + torch 2.1.0+cu118, diffusers 0.30.3):
python -m pip install -r requirements-sd.txt
$env:HELMET_SD_MODEL = '<your local diffusers SD1.5-Inpainting directory>'
# writes examples/out/demo_sd; does not overwrite the committed examples/demo or docs/assets previews
python examples/build_demo.py --inpaint sd --sd-model "$env:HELMET_SD_MODEL" --out examples/out/demo_sd   # default --sd-device cuda; add --sd-device cpu for CPU
# Note: real-SD mode without --out writes back to examples/demo (and syncs docs/assets previews); keep --out above for a trial run.

# 3) Full test suite — 117 tests: 116 pass, 1 skipped by default (real-SD opt-in); about 6–6.5 min
# Browser UI tests (16) need Playwright + local Chrome/Chromium (set CHROME_PATH if non-default)
# Without them those tests are skipped (100 pass / 17 skip) and you will not reproduce the full result below
python -m pip install -r requirements-dev.txt
# $env:CHROME_PATH = "$env:ProgramFiles\Google\Chrome\Application\chrome.exe"   # if Chrome/Chromium is not found automatically
python -m unittest discover -s tests -v
```

You do not need to run anything just to view the existing demo. For measured results and coverage boundaries, see [docs/demo.md](docs/demo.md).

## License and scope

- Code, documentation, original demo artwork and the helmet model, unfold data, templates and cut demo in `helmet_atlas/` are licensed under [MITNC-1.0](LICENSE): you may read, modify, reuse and redistribute them, but not for Anthropic-related use. It is source-available and not an OSI-approved open-source license.
- The original `.blend` contains no packed artwork; it only references `//贴图/<panel>.png` relatively. **Finished designs 02–05 are published under the author's authorization in [`original_results/`](original_results/README.md) and Release assets**; design 01, private prompts, the old viewer, historical QA and model weights are not published. Blender, third-party libraries and SD weights keep their own licenses.
- The cut demo and 1:1 PDFs verify geometry and export on the real helmet shape. Physical fit, adhesive, material stretch and print results still need your own sample test.

## More docs

- [Documentation index](docs/README.md) (Chinese)
- [Real helmet assets and cutting overview](helmet_atlas/README.md)
- [From the 3D model to helmet-shaped stickers](helmet_atlas/docs/切割流程_从模型到头盔形状贴纸.md)
- [Panel splitting and unfolding algorithms](helmet_atlas/docs/切分算法说明.md) (Chinese)
- [Demo details, measured results and boundaries](docs/demo.md)
- [Seven-stage workflow](docs/workflow.md)
- [Data formats](docs/data-contracts.md)
- [Privacy and licensing](docs/privacy-and-licensing.md)
- [Original script mapping](workflow/reference/SOURCE_MAP.md)
