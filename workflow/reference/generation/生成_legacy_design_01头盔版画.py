# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# It expects a private asset workspace / config and is not exercised by tests or the CI template.
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""Generate one legacy_design_01 poster image with a local MOSS-Image-SFT model.

Reference-only prototype, superseded by the reviewed pipeline.  The original
creative prompt is NOT published in this repository and must be supplied from
outside the repository via one of::

    --prompt-file /path/to/prompt.txt     # per-run override
    HELMET_PROMPT_FILE=/path/to/prompt.txt # single plain-text prompt
    HELMET_PROMPTS_JSON=/path/to/prompts.json  # {"prompts": {"1": "..."}} design 1

If none is provided the script exits with a clear SystemExit message.  Other
configuration::

    MOSS_IMAGE_MODEL    local MOSS-Image-SFT model directory
    MOSS_IMAGE_REPO     MOSS-Image repository root (added to sys.path)
    HELMET_WORKSPACE    private workspace root (defaults to the repo root)
    HELMET_OUTPUT_DIR   default output directory (workspace review)
"""
from pathlib import Path
import argparse
import json
import os
import sys
import time
from datetime import datetime

WS = Path(os.environ.get("HELMET_WORKSPACE", Path(__file__).resolve().parents[3]))
REPO = Path(os.environ.get("MOSS_IMAGE_REPO", "<path-to-MOSS-Image>"))
MODEL = Path(os.environ.get("MOSS_IMAGE_MODEL", "<path-to-MOSS-Image-SFT>"))
OUT_DIR = Path(os.environ.get("HELMET_OUTPUT_DIR", str(WS / "artwork_data" / "custom_art" / "shell_atlas" / "review")))


def load_private_prompt(prompt_file=None):
    """Load creative prompt text from private configuration outside the repo."""
    if prompt_file:
        text = Path(prompt_file).read_text(encoding="utf-8").strip()
        if not text:
            raise SystemExit("--prompt-file points to an empty file.")
        return text
    env_file = os.environ.get("HELMET_PROMPT_FILE", "").strip()
    if env_file:
        text = Path(env_file).read_text(encoding="utf-8").strip()
        if not text:
            raise SystemExit("HELMET_PROMPT_FILE points to an empty file.")
        return text
    json_path = os.environ.get("HELMET_PROMPTS_JSON", "").strip()
    if json_path:
        payload = json.loads(Path(json_path).read_text(encoding="utf-8"))
        raw = payload.get("prompts", {}) if isinstance(payload, dict) else {}
        for key in ("1", 1, "01", "design_01", "legacy_design_01"):
            if key in raw and str(raw[key]).strip():
                return str(raw[key])
        raise SystemExit("HELMET_PROMPTS_JSON has no prompt for design 1 (expected key '1' or '01').")
    raise SystemExit(
        "Creative prompts are not published in this repository. "
        "Pass --prompt-file, or set HELMET_PROMPT_FILE (single prompt) or "
        "HELMET_PROMPTS_JSON ({\"prompts\": {\"1\": \"...\"}}) from a private file outside the repo."
    )


def main():
    parser = argparse.ArgumentParser(description="使用本地 MOSS-Image-SFT 生成 legacy_design_01 版画（reference-only）")
    parser.add_argument("--output", default=None, help="输出 PNG 的完整路径，不填则按时间生成新文件名")
    parser.add_argument("--prompt-file", default=None, help="UTF-8 英文提示词文件，传入后替代环境变量中的提示词")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=1024)
    parser.add_argument("--steps", type=int, default=22)
    parser.add_argument("--seed", type=int, default=372822)
    args = parser.parse_args()
    # Validate/load the private prompt before importing heavy model dependencies,
    # so an unconfigured checkout gets the clear SystemExit message immediately.
    prompt = load_private_prompt(args.prompt_file)
    sys.path.insert(0, str(REPO))
    import torch
    import inference_runtime as runtime
    from gradio_app import is_model_bundle

    output = Path(args.output) if args.output else OUT_DIR / f"legacy_design_01_本地生成_{datetime.now():%Y%m%d_%H%M%S}.png"
    if not is_model_bundle(MODEL):
        raise RuntimeError(f"本地模型包不完整：{MODEL}")
    if output.exists():
        raise FileExistsError(f"为避免覆盖，输出文件已存在：{output}")
    print("加载本地 MOSS-Image-SFT，采用顺序卸载以适配 16 GiB 显存。", flush=True)
    started = time.time()
    pipe = runtime.load_pipeline(str(MODEL), local_files_only=True)
    runtime.configure_pipeline(pipe, offload="sequential")
    runtime.set_scheduler(pipe, 5.0)
    print(f"模型就绪，用时 {time.time() - started:.1f} 秒。", flush=True)
    generator = torch.Generator("cpu").manual_seed(args.seed)
    started = time.time()
    image = pipe(
        prompt=prompt,
        negative_prompt="",
        width=args.width,
        height=args.height,
        num_inference_steps=args.steps,
        guidance_scale=3.0,
        generator=generator,
        uncond_skip_layers=(22,),
        num_images_per_prompt=1,
    ).images[0]
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output)
    print(f"完成：{output}（{image.width}×{image.height}），推理 {time.time() - started:.1f} 秒。", flush=True)
    print(f"峰值显存 {torch.cuda.max_memory_allocated() / 1024**3:.2f} GiB。", flush=True)
    metadata = {
        "model": str(MODEL),
        "width": image.width,
        "height": image.height,
        "steps": args.steps,
        "seed": args.seed,
        "offload": "sequential",
        "prompt": prompt,
        "output": str(output),
    }
    output.with_suffix(".json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    pipe.remove_all_hooks()
    del pipe
    torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
