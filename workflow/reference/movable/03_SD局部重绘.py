# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Exercised on a neutral public fixture by examples/production_movable.py and tests/test_production_movable.py;
# private artwork, prompt text and model weights are not shipped.
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""SD1.5 inpainting 试验/生产脚本：整幅降采样重绘带内纹理，再回贴原分辨率底图（只改编辑区）。

Two backends are supported through ``HELMET_INPAINT_BACKEND``:

* ``sd`` (default): the original local diffusers SD1.5 inpainting pipeline.  The
  model directory comes from ``HELMET_SD_MODEL`` (default: the original
  workstation's system-temp ``helmet_edit/sd15-inpaint`` layout); weights are
  never bundled with this repository.
* ``deterministic``: a non-learned OpenCV Telea fill on CPU.  It feeds the very
  same raw-save / upsample / feather-composite / QA code below, so the full
  script can run in CI without torch, a GPU or model weights.

Prompts are supplied only by the caller through ``HELMET_PROMPTS_JSON`` or
``HELMET_PROMPT_FILE``; the repository ships no creative prompt text.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
import gc
from pathlib import Path

HERE = Path(__file__).resolve().parent
_DEFAULT_ROOT = HERE.parents[2] if len(HERE.parents) > 2 else HERE.parent
ROOT = Path(os.environ.get("HELMET_WORKSPACE") or _DEFAULT_ROOT).resolve()
# Per-run data/output directory: masks/ and work/ live here.  Defaults to the
# script directory (the original layout); a runner can point it at a writable
# fixture workspace so the repository checkout stays clean.
DATA_DIR = Path(os.environ.get("HELMET_MOVABLE_DIR") or HERE).resolve()
TMP = Path(tempfile.gettempdir()) / "helmet_edit"
for p in (TMP / "pydeps", TMP / "sd15_pydeps"):
    if p.exists(): sys.path.insert(0, str(p))
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

SD_DIR = Path(os.environ.get("HELMET_SD_MODEL") or (TMP / "sd15-inpaint"))
SRC_DIR = ROOT / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series" / "composition_src"
MASK_DIR = DATA_DIR / "masks"
WORK = DATA_DIR / "work"
# Private theme/element names and all creative prompt text are intentionally NOT
# published in this reference copy.  Use generic labels for your own masks, and
# supply your own prompts through HELMET_PROMPTS_JSON (see main()).
NAMES = {i: f"design_{i:02d}" for i in range(1, 6)}
TITLES = {i: [f"element_{j:02d}" for j in range(1, 4)] for i in range(1, 6)}


def load_private_prompts() -> tuple[dict[int, str], dict[int, str]]:
    """Load prompts from a private JSON file outside this repository.

    Preferred format (``HELMET_PROMPTS_JSON``)::

        {"prompts": {"1": "...", ..., "5": "..."},
         "neg":     {"1": "...", ..., "5": "..."}}

    Fallback (``HELMET_PROMPT_FILE``): a single plain-text prompt applied to
    every design, with empty negative prompts.  Creative prompt text is private
    production content and is not shipped here.
    """

    path_text = os.environ.get("HELMET_PROMPTS_JSON", "").strip()
    if path_text:
        payload = json.loads(Path(path_text).read_text(encoding="utf-8"))
        prompts = {int(k): str(v) for k, v in payload.get("prompts", {}).items()}
        if not prompts:
            raise SystemExit("HELMET_PROMPTS_JSON does not contain a non-empty 'prompts' mapping.")
        negatives = {int(k): str(v) for k, v in payload.get("neg", {}).items()}
        for i in range(1, 6):
            negatives.setdefault(i, "")
        return prompts, negatives
    prompt_file = os.environ.get("HELMET_PROMPT_FILE", "").strip()
    if prompt_file:
        text = Path(prompt_file).read_text(encoding="utf-8").strip()
        if not text:
            raise SystemExit("HELMET_PROMPT_FILE points to an empty file.")
        return {i: text for i in range(1, 6)}, {i: "" for i in range(1, 6)}
    raise SystemExit(
        "Creative prompts are not published; set HELMET_PROMPTS_JSON "
        "({\"prompts\": {\"1\": \"...\"}, \"neg\": {\"1\": \"...\"}}) or "
        "HELMET_PROMPT_FILE (single plain-text prompt applied to every design)."
    )


def ui_font(size: int):
    """Best-effort label font: Windows/Linux system fonts, then Pillow's default."""
    candidates = []
    override = os.environ.get("HELMET_FONT", "").strip()
    if override:
        candidates.append(override)
    candidates += [
        "C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/arial.ttf", "DejaVuSans.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def deterministic_fill(small_img: np.ndarray, small_mask: np.ndarray) -> Image.Image:
    """Non-learned CPU baseline: fill masked pixels from their neighbourhood (Telea).

    This is deliberately not an AI model and is reported as backend
    ``deterministic``.  It only produces the candidate image that is handed to
    the unchanged upsample / feather / composite / QA code path.
    """
    mask = np.where(small_mask > 0, 255, 0).astype(np.uint8)
    filled = cv2.inpaint(np.ascontiguousarray(small_img), mask, 3, cv2.INPAINT_TELEA)
    return Image.fromarray(filled, "RGB")


def build_edit_mask(i, dilate=10):
    union = np.zeros((1600, 2000), np.uint8)
    for t in TITLES[i]:
        union |= (np.array(Image.open(MASK_DIR / f"{i:02d}" / f"{t}_mask.png").convert("L")) > 128).astype(np.uint8)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * dilate + 1, 2 * dilate + 1))
    return union, cv2.dilate(union, k)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", type=int, default=[1])
    ap.add_argument("--width", type=int, default=1024)
    ap.add_argument("--height", type=int, default=816)
    ap.add_argument("--steps", type=int, default=32)
    ap.add_argument("--cfg", type=float, default=7.5)
    ap.add_argument("--seed", type=int, default=20261222)
    ap.add_argument("--dilate", type=int, default=10)
    ap.add_argument("--dilate-map", default="", help="按款覆盖外扩像素，如 3:45")
    ap.add_argument("--tag", default="whole")
    ap.add_argument("--scheduler", default="dpm")
    args = ap.parse_args()
    backend = (os.environ.get("HELMET_INPAINT_BACKEND", "sd").strip().lower() or "sd")
    if backend not in {"sd", "deterministic"}:
        raise SystemExit(
            f"[backend] unsupported HELMET_INPAINT_BACKEND={backend!r}; use 'sd' (real diffusers SD1.5) "
            "or 'deterministic' (CPU non-learned fill)."
        )
    PROMPTS, NEG = load_private_prompts()
    outdir = WORK / "fill"; outdir.mkdir(parents=True, exist_ok=True)
    checks_dir = WORK / "qa_images"; checks_dir.mkdir(parents=True, exist_ok=True)

    torch = None
    pipe = None
    if backend == "sd":
        if not (SD_DIR / "model_index.json").is_file():
            raise SystemExit(
                f"[sd] local SD model not found at {SD_DIR}; set HELMET_SD_MODEL to a local "
                "diffusers directory, or set HELMET_INPAINT_BACKEND=deterministic for the CPU baseline."
            )
        try:
            import torch
            from diffusers import StableDiffusionInpaintPipeline, DPMSolverMultistepScheduler, DDIMScheduler  # noqa: F401
        except Exception as exc:
            raise SystemExit(
                f"[sd] cannot import torch/diffusers ({type(exc).__name__}: {exc}); install the real-SD "
                "dependencies, or set HELMET_INPAINT_BACKEND=deterministic for the CPU baseline."
            )
        t0 = time.time()
        pipe = StableDiffusionInpaintPipeline.from_pretrained(
            str(SD_DIR), torch_dtype=torch.float16, use_safetensors=True,
            safety_checker=None, requires_safety_checker=False, local_files_only=True,
        )
        if args.scheduler == "dpm":
            try:
                pipe.scheduler = DPMSolverMultistepScheduler.from_config(pipe.scheduler.config)
            except Exception as e:
                print('[sched] DPM failed, keep default:', e, flush=True)
        pipe = pipe.to("cuda")
        pipe.set_progress_bar_config(disable=True)
        # 校验 CLIP 77 token 上限（含 BOS/EOS）
        for i in args.only:
            for label, txt in (("prompt", PROMPTS[i]), ("negative", NEG[i])):
                ids = pipe.tokenizer(txt, truncation=False, add_special_tokens=True).input_ids
                print(f"[tokens] {i:02d} {label}={len(ids)}/77", flush=True)
        try:
            pipe.enable_vae_slicing()
        except Exception:
            pass
        print(f'[model] loaded {time.time()-t0:.1f}s mem={torch.cuda.memory_allocated()/2**30:.2f}GiB', flush=True)
    else:
        print(f"[backend] deterministic CPU fill (OpenCV Telea); model not loaded; requested steps/cfg are recorded but not used", flush=True)
    font = ui_font(22)

    dil_map = {int(a): int(b) for a, b in (kv.split(":") for kv in args.dilate_map.split(",") if kv)}
    prompt_env = "HELMET_PROMPTS_JSON" if os.environ.get("HELMET_PROMPTS_JSON", "").strip() else "HELMET_PROMPT_FILE"
    report = {
        "schema": "helmet-sd-fill-report/1",
        "backend": backend,
        "model": str(SD_DIR) if backend == "sd" else None,
        "prompt_source": prompt_env,
        "requested": {"width": args.width, "height": args.height, "steps": args.steps, "cfg": args.cfg, "seed": args.seed,
                      "tag": args.tag, "scheduler": args.scheduler if backend == "sd" else None},
        "canvas": [2000, 1600],
        "method": ("local diffusers SD1.5 inpainting, float16 on CUDA" if backend == "sd"
                   else "non-learned CPU baseline: cv2.inpaint Telea (radius 3) at the reduced working size"),
        "feather": {"upsample": "LANCZOS to 2000x1600",
                    "alpha": "smoothstep(clip((distanceTransform(edit)-1)/7,0,1)) * edit",
                    "composite": "round(orig*(1-a)+up*a), outside edit = orig"},
        "designs": {},
    }
    # A batch may be split across several invocations (for example one tag /
    # dilation group at a time).  Merge compatible earlier results so
    # work/fill/sd_report.json eventually describes every design.
    report_path = outdir / "sd_report.json"
    try:
        previous = json.loads(report_path.read_text(encoding="utf-8"))
        same_run = (
            previous.get("schema") == report["schema"]
            and previous.get("backend") == backend
            and previous.get("model") == report["model"]
            and all(previous.get("requested", {}).get(k) == report["requested"][k]
                    for k in ("width", "height", "steps", "cfg", "seed", "scheduler"))
        )
        if same_run and isinstance(previous.get("designs"), dict):
            report["designs"].update(previous["designs"])
    except (OSError, ValueError):
        pass
    for i in args.only:
        t1 = time.time()
        orig = np.array(Image.open(SRC_DIR / f"hr{i}.png").convert("RGB"))
        dd = dil_map.get(i, args.dilate)
        union, edit = build_edit_mask(i, dd)
        # downscale input and mask; dilate mask slightly after downscale to keep coverage
        small_img = np.array(Image.fromarray(orig).resize((args.width, args.height), Image.Resampling.LANCZOS))
        small_mask = np.array(Image.fromarray((edit * 255).astype(np.uint8)).resize((args.width, args.height), Image.Resampling.BILINEAR)) > 8
        # dilate 3 px at small scale to cover boundary fringes
        small_mask = cv2.dilate(small_mask.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))) * 255
        mask = Image.fromarray(small_mask.astype(np.uint8), "L")
        gen = None
        if backend == "sd":
            gen = torch.Generator(device="cuda").manual_seed(args.seed + i)
            with torch.inference_mode():
                out = pipe(prompt=PROMPTS[i], negative_prompt=NEG[i], image=Image.fromarray(small_img), mask_image=mask,
                           width=args.width, height=args.height, num_inference_steps=args.steps,
                           guidance_scale=args.cfg, generator=gen, num_images_per_prompt=1).images[0]
        else:
            out = deterministic_fill(small_img, small_mask)
        raw_path = outdir / f"sd_{i:02d}_{args.tag}_{args.width}x{args.height}_s{args.seed}.png"
        out.save(raw_path)
        # upsample generated image and composite locally with feather inside edit region
        up = np.array(out.convert("RGB").resize((2000, 1600), Image.Resampling.LANCZOS))
        dist = cv2.distanceTransform(edit, cv2.DIST_L2, 5)
        a = np.clip((dist - 1.0) / 7.0, 0, 1); a = a * a * (3 - 2 * a); a *= edit
        af = a.astype(np.float32)[..., None]
        comp = np.clip(orig.astype(np.float32) * (1 - af) + up.astype(np.float32) * af + 0.5, 0, 255).astype(np.uint8)
        comp[~edit.astype(bool)] = orig[~edit.astype(bool)]
        comp_path = outdir / f"sd_comp_{i:02d}_{args.tag}.png"
        Image.fromarray(comp).save(comp_path, compress_level=3)
        changed = np.any(comp != orig, axis=2)
        outside = int((changed & ~edit.astype(bool)).sum())
        changed_px = int(changed.sum())
        if outside:
            raise RuntimeError(f"{i:02d} composite changed {outside} px outside the edit mask")
        peak = float(torch.cuda.max_memory_allocated() / 2**30) if backend == "sd" else 0.0
        entry = {
            "name": NAMES[i], "tag": args.tag, "dilate_px": dd, "seed": args.seed + i,
            "raw": raw_path.name, "comp": comp_path.name,
            "raw_size": [args.width, args.height], "comp_size": [2000, 1600],
            "element_union_px": int(union.sum()), "edit_region_px": int(edit.astype(bool).sum()),
            "changed_px": changed_px, "outside_edit_changed_px": outside,
            "peak_cuda_gib": round(peak, 3), "seconds": round(time.time() - t1, 2),
        }
        report["designs"][f"{i:02d}"] = entry
        print(f'[{i:02d}] {NAMES[i]} [{backend}] {time.time()-t1:.1f}s changed={changed_px} outside={outside} peak={peak:.2f}GiB raw={raw_path.name}', flush=True)
        # QA sheet: orig / SD raw / composite
        sh = (900, 720)
        sheet = Image.new("RGB", (sh[0] * 3 + 16, sh[1] + 36), "#1c1c1c"); dr = ImageDraw.Draw(sheet)
        raw_label = "SD 重绘输出（1024×816）" if backend == "sd" else "确定性填充输出（1024×816）"
        for k, (im, lab) in enumerate([(Image.fromarray(orig), "原图"), (out.convert("RGB"), raw_label), (Image.fromarray(comp), "局部合成后底图")]):
            sheet.paste(im.resize(sh, Image.Resampling.LANCZOS), (k * (sh[0] + 8), 34)); dr.text((k * (sh[0] + 8) + 6, 4), f"{i:02d} {NAMES[i]} · {lab}", font=font, fill="white")
        sheet.save(checks_dir / f"SD补全对比_{i:02d}_{args.tag}.jpg", quality=93)
        entry["qa_sheet"] = f"SD补全对比_{i:02d}_{args.tag}.jpg"
        if backend == "sd":
            del out, up, comp, gen
            torch.cuda.empty_cache(); gc.collect()
        else:
            del out, up, comp
    report["completed_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if backend == "sd":
        del pipe
        torch.cuda.empty_cache()
    print('[done]', flush=True)


if __name__ == "__main__":
    main()
