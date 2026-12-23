# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# It expects a private asset workspace / config and is not exercised by tests or the CI template.
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""Generate whole-background plates with a local MOSS-Image-SFT model.

Original production note
------------------------
MOSS-Image-SFT is a text-to-image model (it accepts no image / mask / inpaint
condition), so this route generated whole background plates only.  A separate
masking step was responsible for keeping untouched pixels from the original
right-side masters.  That route was later dropped in favour of local SD 1.5
inpainting, but the reference script is preserved here.

Reference-only / external configuration
---------------------------------------
The creative prompts are NOT published in this repository.  Provide them from
outside the repository before running::

    HELMET_PROMPTS_JSON=/path/to/private_prompts.json
        JSON: {"prompts": {"1": "...", "2": "...", "3": "...",
                           "4": "...", "5": "..."}}
        (keys may be 1..5 or 01..05; one prompt per design)

    HELMET_PROMPT_FILE=/path/to/prompt.txt
        A single UTF-8 prompt applied to every selected design.

Other environment variables::

    HELMET_WORKSPACE  private workspace root (defaults to the repo root)
    MOSS_IMAGE_REPO   MOSS-Image repository added to sys.path
    MOSS_IMAGE_MODEL  local MOSS-Image-SFT model directory

Without HELMET_PROMPTS_JSON / HELMET_PROMPT_FILE the script exits with a clear
SystemExit message.  The MOSS venv interpreter is chosen by the cmd wrapper's
MOSS_IMAGE_PYTHON variable; this module itself only needs the repo/model paths.
"""
import argparse
import gc
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

WS = Path(os.environ.get("HELMET_WORKSPACE", Path(__file__).resolve().parents[3]))
CASE = WS / "artwork_data" / "custom_art" / "shell_atlas"
REPO = Path(os.environ.get("MOSS_IMAGE_REPO", "<path-to-MOSS-Image>"))
MODEL = Path(os.environ.get("MOSS_IMAGE_MODEL", "<path-to-MOSS-Image-SFT>"))
WB = CASE / "review" / "artwork_series" / "movable_workbench"
RAW = WB / "MOSS背景" / "原始生成"
META = WB / "MOSS背景" / "prompt记录.json"

# One job per design; prompts are filled at runtime from private configuration.
JOBS = [
    dict(id="01", name="design_01", seed=22101),
    dict(id="02", name="design_02", seed=22102),
    dict(id="03", name="design_03", seed=22103),
    dict(id="04", name="design_04", seed=22104),
    dict(id="05", name="design_05", seed=22105),
]


def load_private_prompts():
    """Return ``(prompt_map, single_prompt)`` from private environment config.

    ``prompt_map`` is keyed by integer design id (1..5) and contains per-design
    prompts.  ``single_prompt`` is a non-empty string when HELMET_PROMPT_FILE is
    used.  Exactly one of them is non-None.  Raises SystemExit with instructions
    when neither variable is configured or the configured value is unusable.
    """
    json_path = os.environ.get("HELMET_PROMPTS_JSON", "").strip()
    if json_path:
        payload = json.loads(Path(json_path).read_text(encoding="utf-8"))
        raw_map = payload.get("prompts", {}) if isinstance(payload, dict) else {}
        prompts = {}
        for k, v in raw_map.items():
            key = int(k) if str(k).strip().isdigit() else str(k)
            prompts[key] = str(v)
        if not prompts:
            raise SystemExit(
                "HELMET_PROMPTS_JSON does not contain a non-empty 'prompts' mapping; "
                "expected e.g. {\"prompts\": {\"1\": \"...\", ...}}."
            )
        return prompts, None
    prompt_file = os.environ.get("HELMET_PROMPT_FILE", "").strip()
    if prompt_file:
        single = Path(prompt_file).read_text(encoding="utf-8").strip()
        if not single:
            raise SystemExit("HELMET_PROMPT_FILE points to an empty file.")
        return None, single
    raise SystemExit(
        "Creative prompts are not published in this repository. "
        "Set HELMET_PROMPTS_JSON (preferred: {\"prompts\": {\"1\": \"...\", ...}}) "
        "or HELMET_PROMPT_FILE (single prompt for every selected design); "
        "both are read from outside the repository. See the module docstring."
    )


def prompt_for(job, prompts, single):
    if single is not None:
        return single
    wanted = (int(job["id"]), f"{int(job['id']):02d}")
    for key in wanted:
        if key in prompts and str(prompts[key]).strip():
            return prompts[key]
    raise SystemExit(
        f"No private prompt for design {job['id']} in HELMET_PROMPTS_JSON; "
        "provide keys 1..5 (or 01..05)."
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--width", type=int, default=1024)
    ap.add_argument("--height", type=int, default=816)
    ap.add_argument("--steps", type=int, default=24)
    ap.add_argument("--cfg", type=float, default=3.0)
    ap.add_argument("--shift", type=float, default=5.0)
    ap.add_argument("--offload", default="sequential", choices=["sequential", "hybrid"])
    ap.add_argument("--skip-layers", default="22")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()
    prompts, single_prompt = load_private_prompts()
    if args.width % 16 or args.height % 16:
        raise SystemExit("MOSS 宽高必须是 16 的倍数")
    jobs = [j for j in JOBS if not args.only or j["id"] in args.only]
    todo = [j for j in jobs if args.overwrite or not (RAW / f"背景_{j['id']}_{j['name']}.png").exists()]
    print(f"[plan] {len(todo)}/{len(jobs)} 张待生成；{args.width}x{args.height}，{args.steps} 步，cfg={args.cfg}，seed 固定，offload={args.offload}", flush=True)
    if not todo:
        return
    sys.path.insert(0, str(REPO))
    import torch
    import inference_runtime as ir

    free0, total0 = torch.cuda.mem_get_info()
    print(f"[gpu] {torch.cuda.get_device_name(0)} free={free0 / 1024**3:.2f}GiB/{total0 / 1024**3:.2f}GiB torch={torch.__version__}", flush=True)
    t0 = time.perf_counter()
    pipe = ir.load_pipeline(str(MODEL), local_files_only=True)
    ir.configure_pipeline(pipe, offload=args.offload)
    ir.set_scheduler(pipe, args.shift)
    print(f"[load] {time.perf_counter() - t0:.1f}s，峰值已分配显存 {torch.cuda.max_memory_allocated() / 1024**3:.2f} GiB", flush=True)
    skip = tuple(int(x) for x in args.skip_layers.split(",") if x.strip())
    records = []
    RAW.mkdir(parents=True, exist_ok=True)
    for j in todo:
        prompt = prompt_for(j, prompts, single_prompt)
        out = RAW / f"背景_{j['id']}_{j['name']}.png"
        gen = torch.Generator("cpu").manual_seed(j["seed"])
        print(f"[gen] {j['id']} {j['name']} seed={j['seed']} -> {out.name}", flush=True)
        tg = time.perf_counter()
        image = pipe(
            prompt=prompt,
            negative_prompt="",
            width=args.width,
            height=args.height,
            num_inference_steps=args.steps,
            guidance_scale=args.cfg,
            generator=gen,
            uncond_skip_layers=skip,
            num_images_per_prompt=1,
        ).images[0]
        image.save(out)
        rec = dict(id=j["id"], name=j["name"], file=out.relative_to(WB).as_posix(),
                   width=args.width, height=args.height, steps=args.steps, cfg=args.cfg,
                   shift=args.shift, seed=j["seed"], offload=args.offload,
                   negative_prompt="", uncond_skip_layers=list(skip), prompt=prompt,
                   elapsed_s=round(time.perf_counter() - tg, 1),
                   peak_allocated_gib=round(torch.cuda.max_memory_allocated() / 1024**3, 2))
        records.append(rec)
        META.write_text(json.dumps({"engine": "MOSS-Image-SFT", "capability": "text-to-image only (no image/mask condition input)",
                                    "records": records}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[saved] {out.name} {image.size} {out.stat().st_size} bytes，用时 {rec['elapsed_s']}s，峰值 {rec['peak_allocated_gib']} GiB", flush=True)
    print(f"[done] 全部完成 {time.perf_counter() - t0:.1f}s", flush=True)
    pipe.remove_all_hooks()
    del pipe
    gc.collect()
    torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
