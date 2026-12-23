"""Stage 4a — local background completion with a strict edit-region contract.

The original production route used a locally hosted Stable Diffusion 1.5
Inpainting model (and evaluated LaMa / MOSS); model weight files are not
redistributed here.  This module implements both the real adopted route and
redistributable fallbacks:

* **real SD 1.5 route**: ``SD15InpaintProvider`` (and ``load_sd15_pipeline``)
  lazily imports ``torch`` + ``diffusers``, loads a caller-supplied local
  Stable Diffusion 1.5 Inpainting model directory (``HELMET_SD_MODEL`` /
  ``--sd-model``), and runs the original pre/post-processing: downsample to
  1024x816, light mask dilation, DPM Solver 32 steps / CFG 7.5 / fixed seed
  with an explicit prompt + negative prompt, upsample, then inward-only
  feathering and outside-E enforcement.  Weight files and third-party model
  licenses are the caller's responsibility; the checked-in demo uses this
  route with newly authored neutral prompts in ``examples/demo_prompts.json``;
* **no-weight fallbacks** (when ``provider=None``): first-party multi-scale
  harmonic diffusion by default (pyramid coarse fill + masked smoothing) plus
  directional gap diffusion and OpenCV Telea / Navier-Stokes; also a generic
  ``provider=callable(original, edit_mask) -> RGB`` hook (e.g. an authorised
  LaMa/SD adapter; see ``workflow/reference/movable/03_SD局部重绘.py``);
* contract: only pixels inside the dilated element-union edit region ``E`` may
  differ from the original.  A ``feather_px`` alpha ramp is applied *inside*
  ``E`` only, and ``base[~E] = original[~E]`` is enforced unconditionally.

Every route is genuinely run on the rendered original (not a second background
render); the report's ``provider``/``backend`` field states which backend ran.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from typing import Any

import cv2
import numpy as np
from PIL import Image

RGBProvider = Callable[[np.ndarray, np.ndarray], np.ndarray]
SD_PIPELINE_CACHE: dict[tuple[str, str, str], Any] = {}


def edit_alpha(edit_mask: np.ndarray, feather_px: float = 7.0) -> np.ndarray:
    """Return the inward-only feather alpha in ``[0, 1]`` over the edit region."""

    edit = np.asarray(edit_mask).astype(bool)
    if edit.ndim != 2:
        raise ValueError(f"edit_mask must be 2-D, got {edit.shape}")
    if feather_px < 0:
        raise ValueError("feather_px must be >= 0")
    dist = cv2.distanceTransform(edit.astype(np.uint8), cv2.DIST_L2, 5)
    if feather_px == 0:
        return edit.astype(np.float32)
    a = np.clip((dist - 1.0) / float(feather_px), 0.0, 1.0)
    a = a * a * (3.0 - 2.0 * a)
    a *= edit.astype(np.float32)
    return a.astype(np.float32)


def opencv_provider(method: str = "telea", radius: int = 5) -> RGBProvider:
    """Build a classical OpenCV inpainting provider (no learned weights)."""

    flag = cv2.INPAINT_TELEA if method == "telea" else cv2.INPAINT_NS

    def _fill(original: np.ndarray, mask: np.ndarray) -> np.ndarray:
        m = (np.asarray(mask).astype(bool).astype(np.uint8)) * 255
        return cv2.inpaint(np.ascontiguousarray(original, dtype=np.uint8), m, int(radius), flag)

    return _fill


def _fill_runs(orig: np.ndarray, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Fill masked runs along rows by linear interpolation between boundaries."""

    h, w = mask.shape
    filled = orig.astype(np.float32).copy()
    dist_to_boundary = np.zeros((h, w), dtype=np.float32)
    for y in range(h):
        if not mask[y].any():
            continue
        row = mask[y]
        edges = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
        starts = np.where(edges == 1)[0]
        ends = np.where(edges == -1)[0]
        for a, b in zip(starts, ends):
            left = orig[y, a - 1].astype(np.float32) if a > 0 else None
            right = orig[y, b].astype(np.float32) if b < w else None
            if left is None and right is None:
                continue
            if left is None:
                left = right
            if right is None:
                right = left
            n = int(b - a)
            t = (np.arange(1, n + 1, dtype=np.float32) / (n + 1))[:, None]
            filled[y, a:b] = left[None, :] * (1.0 - t) + right[None, :] * t
            dist_to_boundary[y, a:b] = np.minimum(np.arange(1, n + 1), np.arange(n, 0, -1))
    return filled, dist_to_boundary


def directional_provider(blur_sigma: float = 5.0) -> RGBProvider:
    """First-party classical inpainting: horizontal + vertical gap diffusion.

    Flat-colour / gradient artworks have strong row/column structure, so
    extending both directions independently and blending by inverse distance to
    the nearest known pixel gives clean local fills without learned weights.
    The filled area is smoothed *inside the mask only*, then the caller feathers
    it inward.  This is a deterministic, redistributable completion algorithm;
    it is not a generative model.
    """

    def _fill(original: np.ndarray, mask: np.ndarray) -> np.ndarray:
        m = np.asarray(mask).astype(bool)
        h, w = m.shape
        if not m.any():
            return original.copy()
        h_fill, dh = _fill_runs(original, m)
        v_fill_t, dv_t = _fill_runs(np.transpose(original, (1, 0, 2)), np.transpose(m))
        v_fill = np.transpose(v_fill_t, (1, 0, 2))
        dv = np.transpose(dv_t)
        eps = 0.5
        w_h = 1.0 / (dh + eps)
        w_v = 1.0 / (dv + eps)
        blended = (h_fill * w_h[..., None] + v_fill * w_v[..., None]) / (w_h + w_v)[..., None]
        if blur_sigma > 0:
            smooth = cv2.GaussianBlur(blended, (0, 0), float(blur_sigma))
            # Stronger smoothing near the middle of wide holes, tiny at boundaries.
            dist = cv2.distanceTransform(m.astype(np.uint8), cv2.DIST_L2, 5)
            mix = np.clip(dist / max(float(blur_sigma) * 2.0, 1.0), 0.0, 1.0)[..., None]
            blended = blended * (1.0 - mix) + smooth * mix
        out = original.copy()
        out[m] = np.clip(blended[m] + 0.5, 0, 255).astype(np.uint8)
        return out

    _fill.__name__ = "directional_diffusion"
    return _fill


def harmonic_provider(levels: int = 7, iterations: int = 24, smooth_sigma: float = 1.2) -> RGBProvider:
    """First-party multi-scale harmonic diffusion inpainting.

    A coarse-to-fine pyramid fills masked regions with a smooth field that
    matches the surrounding boundary colours: build Gaussian pyramids of the
    image and mask, seed the coarsest hole with the known mean, then at each
    finer level upsample the fill, pin known pixels to the original values and
    relax masked pixels with repeated masked blur passes.  No streaks are
    propagated from individual boundary pixels; the result reads as soft
    gradient fill and is ideal for the flat/gradient synthetic demo artwork.
    """

    def _fill(original: np.ndarray, mask: np.ndarray) -> np.ndarray:
        m0 = np.asarray(mask).astype(bool)
        if not m0.any():
            return original.copy()
        imgs = [original.astype(np.float32)]
        masks = [m0]
        for _ in range(int(levels)):
            im, mm = imgs[-1], masks[-1]
            if min(im.shape[:2]) < 24:
                break
            imgs.append(cv2.pyrDown(im))
            down = cv2.pyrDown(mm.astype(np.float32))
            masks.append(down > 0.15)
        at_coarsest = imgs[-1]
        fill = at_coarsest.copy()
        mm = masks[-1]
        if mm.any():
            known = fill[~mm]
            fill[mm] = known.mean(axis=0) if len(known) else fill.mean(axis=(0, 1))
        for lev in range(len(imgs) - 2, -1, -1):
            target = imgs[lev]
            mm = masks[lev]
            cur = cv2.pyrUp(fill, dstsize=(target.shape[1], target.shape[0]))
            cur[~mm] = target[~mm]
            for _ in range(int(iterations)):
                blurred = cv2.GaussianBlur(cur, (0, 0), float(smooth_sigma))
                cur[mm] = blurred[mm]
            fill = cur
        out = original.copy()
        out[m0] = np.clip(fill[m0] + 0.5, 0, 255).astype(np.uint8)
        return out

    _fill.__name__ = "harmonic_diffusion"
    return _fill


def load_sd15_pipeline(model_dir: str, *, device: str = "cuda", scheduler: str = "dpm") -> Any:
    """Load a local Stable Diffusion 1.5 Inpainting pipeline (weights are NOT bundled).

    Requires ``torch`` + ``diffusers`` and a local diffusers-format model directory
    supplied by the user (``HELMET_SD_MODEL``).  The pipeline is cached per process.
    """

    from pathlib import Path

    model_path = Path(model_dir).expanduser()
    if not model_path.is_dir():
        raise RuntimeError(
            f"Stable Diffusion 1.5 Inpainting model directory not found: {model_path}. "
            "Pass an authorized local diffusers model directory via --sd-model / HELMET_SD_MODEL; weights are not redistributed."
        )
    key = (str(model_path.resolve()), str(device), str(scheduler))
    if key in SD_PIPELINE_CACHE:
        return SD_PIPELINE_CACHE[key]
    try:
        torch = importlib.import_module("torch")
        diffusers = importlib.import_module("diffusers")
    except Exception as exc:  # pragma: no cover - optional heavyweight runtime
        raise RuntimeError(
            "Real SD 1.5 local inpainting requires compatible 'torch' and 'diffusers' installed in your environment "
            "(with a torch-compatible NumPy); install them separately and supply authorized weights."
        ) from exc
    dtype = torch.float16 if str(device).startswith("cuda") else torch.float32
    pipe = diffusers.StableDiffusionInpaintPipeline.from_pretrained(
        str(model_path),
        torch_dtype=dtype,
        use_safetensors=True,
        safety_checker=None,
        requires_safety_checker=False,
        local_files_only=True,
    )
    if scheduler == "dpm":
        try:
            pipe.scheduler = diffusers.DPMSolverMultistepScheduler.from_config(pipe.scheduler.config)
        except Exception:
            pass
    elif scheduler == "ddim":
        try:
            pipe.scheduler = diffusers.DDIMScheduler.from_config(pipe.scheduler.config)
        except Exception:
            pass
    pipe = pipe.to(device)
    pipe.set_progress_bar_config(disable=True)
    try:
        pipe.enable_vae_slicing()
    except Exception:
        pass
    SD_PIPELINE_CACHE[key] = pipe
    return pipe


class SD15InpaintProvider:
    """Real local Stable Diffusion 1.5 Inpainting provider (same route as original step 03).

    The provider performs the original pre/post-processing:
      1. downscale the original + edit region ``E`` to ``width x height`` (1024x816);
      2. lightly dilate the downscaled mask (default 5x5 ellipse = 2 px);
      3. call the local ``StableDiffusionInpaintPipeline`` (DPM Solver, 32 steps, CFG 7.5,
         fixed seed) with prompt / negative prompt;
      4. upsample the generated 1024x816 image back to the source size.

    :func:`local_inpaint` then applies the original inward-only feather
    ``smoothstep((dist(E)-1)/7)`` and forces ``base[~E] = original[~E]``.

    Weights (e.g. Stable Diffusion 1.5 Inpainting, CreativeML OpenRAIL-M) are
    supplied by the caller and never redistributed by this repository.  Prompt
    text is always passed explicitly (for the neutral public demo it comes from
    ``examples/demo_prompts.json``).  A fake pipeline object may be injected via
    ``pipeline=`` for dependency-free unit tests.
    """

    provider_name = "sd15-inpaint"

    def __init__(
        self,
        *,
        model_dir: str | None = None,
        prompt: str = "",
        negative_prompt: str = "",
        seed: int = 20261222,
        steps: int = 32,
        guidance_scale: float = 7.5,
        width: int = 1024,
        height: int = 816,
        device: str = "cuda",
        scheduler: str = "dpm",
        pipeline: Any = None,
        generator: Any = None,
        mask_dilate_px: int = 2,
    ) -> None:
        if not str(prompt).strip():
            raise ValueError("SD15InpaintProvider requires a non-empty prompt (supply public neutral demo prompts or your own authorized prompts)")
        self.model_dir = str(model_dir) if model_dir else None
        self.prompt = str(prompt)
        self.negative_prompt = str(negative_prompt)
        self.seed = int(seed)
        self.steps = int(steps)
        self.guidance_scale = float(guidance_scale)
        self.width = int(width)
        self.height = int(height)
        self.device = str(device)
        self.scheduler = str(scheduler)
        self._pipeline = pipeline
        self._generator = generator
        self.mask_dilate_px = int(mask_dilate_px)

    def __call__(self, original: np.ndarray, edit_mask: np.ndarray) -> np.ndarray:
        orig = np.asarray(original)
        if orig.ndim != 3 or orig.shape[2] != 3 or orig.dtype != np.uint8:
            raise ValueError(f"original must be HxWx3 uint8 RGB, got {orig.shape} {orig.dtype}")
        edit = np.asarray(edit_mask).astype(bool)
        if edit.shape != orig.shape[:2]:
            raise ValueError(f"edit_mask shape {edit.shape} != original {orig.shape[:2]}")
        h, w = orig.shape[:2]
        small_img = Image.fromarray(orig, "RGB").resize((self.width, self.height), Image.Resampling.LANCZOS)
        raw_small = np.asarray(
            Image.fromarray((edit.astype(np.uint8) * 255), "L").resize((self.width, self.height), Image.Resampling.BILINEAR)
        )
        small_mask = raw_small > 8
        k = max(0, self.mask_dilate_px)
        if k:
            small_mask = cv2.dilate(
                small_mask.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1))
            ).astype(bool)
        mask_img = Image.fromarray((small_mask.astype(np.uint8) * 255), "L")
        if self._pipeline is not None:
            kwargs = dict(
                prompt=self.prompt,
                negative_prompt=self.negative_prompt,
                image=small_img,
                mask_image=mask_img,
                width=self.width,
                height=self.height,
                num_inference_steps=self.steps,
                guidance_scale=self.guidance_scale,
                generator=self._generator,
                num_images_per_prompt=1,
            )
            result = self._pipeline(**kwargs)
            raw_out = result.images[0] if hasattr(result, "images") else result[0]
        else:
            if not self.model_dir:
                raise RuntimeError("SD15InpaintProvider needs model_dir or HELMET_SD_MODEL; weights are not redistributed")
            torch = importlib.import_module("torch")
            pipe = load_sd15_pipeline(self.model_dir, device=self.device, scheduler=self.scheduler)
            gen_device = "cuda" if str(self.device).startswith("cuda") else "cpu"
            gen = torch.Generator(device=gen_device).manual_seed(self.seed)
            with torch.inference_mode():
                out = pipe(prompt=self.prompt, negative_prompt=self.negative_prompt, image=small_img,
                           mask_image=mask_img, width=self.width, height=self.height,
                           num_inference_steps=self.steps, guidance_scale=self.guidance_scale,
                           generator=gen, num_images_per_prompt=1)
            raw_out = out.images[0]
        up = raw_out.convert("RGB").resize((w, h), Image.Resampling.LANCZOS)
        return np.ascontiguousarray(np.asarray(up, dtype=np.uint8))


def local_inpaint(
    original: np.ndarray,
    edit_mask: np.ndarray,
    *,
    provider: RGBProvider | None = None,
    method: str = "harmonic",
    radius: int = 5,
    feather_px: float = 7.0,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Complete the masked region locally and feather it inside the edit region.

    Parameters
    ----------
    original:
        Source RGB uint8 ``(H, W, 3)``.
    edit_mask:
        Boolean/uint8 2-D edit region ``E`` (typically
        ``dilate(union(element masks), N)``).
    provider:
        Optional callable ``(original_rgb, edit_mask_bool) -> RGB`` that returns
        a fully filled image (values outside the mask may be ignored).  When
        ``None``, the first-party harmonic-diffusion provider is used.  Pass an
        :class:`SD15InpaintProvider` for the real local SD 1.5 route.
    method, radius:
        Provider selection when ``provider is None``: ``"harmonic"`` (default),
        ``"directional"``, or OpenCV ``"telea"`` / ``"ns"``; ``radius`` applies
        to the OpenCV providers.
    feather_px:
        Width of the inward-only feathered blend (pixels).  With 7 the result
        follows the production formula ``smoothstep((dist(E)-1)/7)``.

    Returns
    -------
    base, report
        Completed RGB uint8 image; ``report`` records provider/method, edit and
        changed pixel counts, outside-region violations (always 0) and provider
        timing.  ``base`` is forced equal to ``original`` everywhere outside
        ``E``.
    """

    orig = np.asarray(original)
    if orig.ndim != 3 or orig.shape[2] != 3 or orig.dtype != np.uint8:
        raise ValueError(f"original must be HxWx3 uint8 RGB, got {orig.shape} {orig.dtype}")
    edit = np.asarray(edit_mask).astype(bool)
    if edit.shape != orig.shape[:2]:
        raise ValueError(f"edit_mask shape {edit.shape} != original {orig.shape[:2]}")
    if provider is None and method not in {"harmonic", "directional", "telea", "ns"}:
        raise ValueError("method must be 'harmonic', 'directional', 'telea' or 'ns'")
    if not edit.any():
        return orig.copy(), {
            "provider": "none", "edit_region_px": 0, "changed_inside_edit_px": 0,
            "changed_outside_edit_px": 0, "feather_px": float(feather_px),
        }
    if provider is None:
        if method == "harmonic":
            provider = harmonic_provider()
            provider_name = "harmonic_diffusion"
        elif method == "directional":
            provider = directional_provider()
            provider_name = "directional_diffusion"
        elif method in {"telea", "ns"}:
            provider = opencv_provider(method, radius)
            provider_name = f"opencv-{method}"
        else:
            raise ValueError("method must be 'harmonic', 'directional', 'telea' or 'ns'")
    else:
        provider_name = getattr(provider, "provider_name", getattr(provider, "__name__", type(provider).__name__))
    filled = np.asarray(provider(orig.copy(), edit.copy()))
    if filled.shape != orig.shape or filled.dtype != np.uint8:
        raise ValueError(f"provider must return uint8 RGB {(orig.shape)}; got {filled.shape} {filled.dtype}")
    alpha = edit_alpha(edit, feather_px)[..., None]
    base = np.rint(orig.astype(np.float32) * (1.0 - alpha) + filled.astype(np.float32) * alpha)
    base = np.clip(base, 0, 255).astype(np.uint8)
    base[~edit] = orig[~edit]
    changed = np.any(base != orig, axis=2)
    outside = int((changed & ~edit).sum())
    if outside:
        raise RuntimeError(f"local_inpaint violated edit contract: {outside} px changed outside edit region")
    report = {
        "provider": provider_name,
        "method": method if provider is None else provider_name,
        "radius": int(radius),
        "feather_px": float(feather_px),
        "edit_region_px": int(edit.sum()),
        "changed_inside_edit_px": int((changed & edit).sum()),
        "changed_outside_edit_px": outside,
        "max_abs_diff": int(np.abs(base.astype(np.int16) - orig.astype(np.int16)).max()),
        "note": "provider=None uses first-party classical harmonic diffusion (no weights); SD15InpaintProvider executes real local Stable Diffusion 1.5 inpainting with caller-supplied weights and explicit prompts; custom providers are also accepted.",
    }
    return base, report
