"""Turn opaque artwork elements into movable transparent layers.

This module extracts the data-contract and quality-assurance part of the original
``04_生成可动资产.py``.  Given, for each design:

* the original RGB artwork,
* a locally completed RGB base (elements removed only inside a local edit region),
* one binary mask per movable element,

it produces:

* the completed base PNG,
* one tightly cropped RGBA layer per element (alpha feathered inward only),
* binary masks for reuse in Photoshop / Illustrator,
* a manifest with crop boxes, default positions and z-order,
* a quality report and hard assertions for the three pixel constraints below.

Hard constraints checked for every design
-----------------------------------------
1. ``changed_outside_edit_px == 0``: the completed base must equal the original
   everywhere outside ``dilate(union(masks), dilate_px)``.
2. ``outside_union_vs_base_changed == 0``: overlaying the layers at their default
   positions must not alter any pixel outside the union of element masks.
3. ``opaque_px_changed_vs_orig == 0``: every fully opaque layer pixel (alpha 255)
   must reproduce the original artwork exactly at its default position.

Only pixels in a 1-2 px feather edge and the locally completed backdrop may
differ after reconstruction.  The demo base is rendered separately as a stand-in
for a real inpainting model; the original project used local SD 1.5 inpainting
(see ``workflow/movable/03_SD局部重绘.py``).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ALPHA_D0 = 0.5
ALPHA_SPAN = 1.5
_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


class QualityConstraintError(RuntimeError):
    """Raised when generated layers or the completed base violate a hard constraint."""


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _safe_name(value: Any, field: str) -> str:
    text = str(value)
    if not _SAFE_NAME.match(text):
        raise ValueError(
            f"{field} must match {_SAFE_NAME.pattern!r} (ASCII letters, digits, '_' or '-'); "
            f"got {text!r}"
        )
    return text


def _load_rgb(value: Any, label: str) -> np.ndarray:
    if isinstance(value, Image.Image):
        im = value.convert("RGB")
    elif isinstance(value, np.ndarray):
        arr = value
        if arr.ndim != 3 or arr.shape[2] not in (3, 4):
            raise ValueError(f"{label}: expected HxWx3/4 array, got shape {arr.shape}")
        if arr.dtype != np.uint8:
            arr = np.clip(np.rint(arr), 0, 255).astype(np.uint8)
        if arr.shape[2] == 4:
            # Composite RGBA input on a neutral background; callers should normally pass RGB.
            a = arr[..., 3:4].astype(np.float32) / 255.0
            arr = np.clip(np.rint(arr[..., :3] * a + 255.0 * (1 - a)), 0, 255).astype(np.uint8)
        return np.ascontiguousarray(arr)
    else:
        im = Image.open(value)
        im.load()
        im = im.convert("RGB")
    arr = np.asarray(im)
    if arr.ndim != 3 or arr.shape[2] != 3:
        raise ValueError(f"{label}: expected RGB image, got shape {arr.shape}")
    return np.ascontiguousarray(arr)


def _load_mask(value: Any, shape: tuple[int, int], label: str) -> np.ndarray:
    if isinstance(value, Image.Image):
        im = value.convert("L")
    elif isinstance(value, np.ndarray):
        arr = value
        if arr.ndim == 3:
            arr = arr[..., 0]
        if arr.ndim != 2:
            raise ValueError(f"{label}: expected 2-D mask, got shape {arr.shape}")
        if arr.dtype == np.bool_:
            mask = arr.copy()
        else:
            # Accept 0/1 or 0..1 probability-like masks as well as 0/255 PNG masks.
            if float(np.nanmax(arr, initial=0.0)) <= 1.0:
                mask = arr > 0
            else:
                if arr.dtype != np.uint8:
                    arr = np.clip(np.rint(arr), 0, 255).astype(np.uint8)
                mask = arr > 127
    else:
        with Image.open(value) as im:
            arr = np.asarray(im.convert("L"))
            if arr.shape != shape:
                raise ValueError(f"{label}: mask shape {arr.shape} != artwork shape {shape}")
            mask = arr > 127
    if mask.shape != shape:
        raise ValueError(f"{label}: mask shape {mask.shape} != artwork shape {shape}")
    return mask.astype(bool)


def layer_alpha(
    mask: np.ndarray,
    d0: float = ALPHA_D0,
    span: float = ALPHA_SPAN,
) -> np.ndarray:
    """Feather a binary mask inwards and return an 8-bit alpha channel.

    ``a = smoothstep(clip((dist(mask) - d0) / span, 0, 1))``.  Pixels outside the
    mask get alpha 0, so a layer never paints outside its mask.  Pixels at least
    ``d0 + span`` (2 px by default) inside the mask are fully opaque.
    """

    m = np.asarray(mask)
    if m.ndim != 2:
        raise ValueError(f"mask must be 2-D, got shape {m.shape}")
    if m.dtype != np.uint8:
        m = (m > 0).astype(np.uint8)
    dist = cv2.distanceTransform(m, cv2.DIST_L2, 5)
    a = np.clip((dist - float(d0)) / float(span), 0.0, 1.0)
    a = a * a * (3.0 - 2.0 * a)
    return (a * 255.0 + 0.5).astype(np.uint8)


def edit_region(masks: Sequence[np.ndarray], dilate_px: int = 10) -> np.ndarray:
    """Return ``dilate(union(masks), dilate_px)`` as a boolean array."""

    if not masks:
        raise ValueError("at least one mask is required")
    if dilate_px < 0:
        raise ValueError("dilate_px must be >= 0")
    union = np.zeros(np.asarray(masks[0]).shape, dtype=np.uint8)
    for m in masks:
        union |= np.asarray(m).astype(bool).astype(np.uint8)
    if dilate_px == 0:
        return union.astype(bool)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * dilate_px + 1, 2 * dilate_px + 1))
    return cv2.dilate(union, kernel).astype(bool)


def composite_layers(
    base: np.ndarray | Image.Image,
    layers: Sequence[tuple[Image.Image, int, int]],
) -> np.ndarray:
    """Composite RGBA layers at integer positions over an RGB/RGBA base, return RGB."""

    if isinstance(base, Image.Image):
        out = base.convert("RGBA")
    else:
        out = Image.fromarray(np.asarray(base), "RGB").convert("RGBA")
    for im, x, y in layers:
        if im.mode != "RGBA":
            im = im.convert("RGBA")
        out.alpha_composite(im, (int(x), int(y)))
    return np.asarray(out.convert("RGB"))


def _font(size: int) -> ImageFont.ImageFont:
    """Best-effort small font that works on clean Linux/Windows machines."""

    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def _design_input(
    design: Mapping[str, Any],
    canvas: tuple[int, int] | None,
) -> tuple[str, str, str, np.ndarray, np.ndarray, list[dict[str, Any]]]:
    sid = _safe_name(design.get("id", ""), "design.id")
    slug = _safe_name(design.get("slug") or f"design_{sid}", "design.slug")
    name = str(design.get("name") or sid).strip() or sid
    original = _load_rgb(design["original"], f"{sid}.original")
    base = _load_rgb(design["base"], f"{sid}.base")
    if original.shape != base.shape:
        raise ValueError(f"{sid}: original {original.shape} and base {base.shape} differ")
    h, w = original.shape[:2]
    if canvas is not None and (w, h) != tuple(canvas):
        raise ValueError(f"{sid}: artwork is {w}x{h}, expected canvas {canvas[0]}x{canvas[1]}")
    raw_layers = design.get("layers")
    if not isinstance(raw_layers, Sequence) or isinstance(raw_layers, (str, bytes)) or not raw_layers:
        raise ValueError(f"{sid}: at least one layer is required")
    layers: list[dict[str, Any]] = []
    seen_index: set[int] = set()
    seen_title: set[str] = set()
    for pos, item in enumerate(raw_layers):
        if not isinstance(item, Mapping):
            raise TypeError(f"{sid}: layer #{pos} must be a mapping")
        title = str(item.get("title") or f"Element {pos + 1}").strip()
        if not title:
            title = f"Element {pos + 1}"
        if title in seen_title:
            raise ValueError(f"{sid}: duplicate layer title {title!r}")
        seen_title.add(title)
        idx = int(item.get("index", pos + 1))
        if idx < 1 or idx in seen_index:
            raise ValueError(f"{sid}: duplicate or invalid layer index {idx}")
        seen_index.add(idx)
        z = int(item.get("z", pos))
        if z < 0:
            raise ValueError(f"{sid}: layer z must be >= 0")
        mask = _load_mask(item["mask"], (h, w), f"{sid}.{title}.mask")
        if not mask.any():
            raise ValueError(f"{sid}.{title}: mask is empty")
        layers.append({"title": title, "index": idx, "z": z, "mask": mask})
    zs = [layer["z"] for layer in layers]
    if len(set(zs)) != len(zs):
        raise ValueError(f"{sid}: layer z values must be unique")
    layers.sort(key=lambda layer: layer["z"])
    # Normalise z to 0..n-1 while preserving order.
    for pos, layer in enumerate(layers):
        layer["z"] = pos
    return sid, slug, name, original, base, layers


def build_movable_assets(
    designs: Sequence[Mapping[str, Any]],
    out_dir: str | Path,
    *,
    canvas: tuple[int, int] | None = (2000, 1600),
    generated: str | None = None,
    write_original: bool = True,
    dpi: int = 300,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build the complete movable-asset bundle for one or more designs.

    Each design mapping has ``id``, ``slug``, ``name``, ``original``, ``base`` and
    ``layers``.  The first three are ASCII-safe identifiers; ``original``/``base``
    may be RGB arrays, PIL images or file paths; each layer is a mapping with
    ``title``, ``mask``, optional ``index`` and optional ``z`` (ascending order,
    ties disallowed).  ``mask`` may be a boolean/uint8 array or a file path.
    Images must all share ``canvas`` (pass ``canvas=None`` to accept any size).

    Returns ``(manifest, quality)``.  Files are laid out under ``out_dir``::

        original/<slug>.png            (unless write_original=False)
        base/<slug>_base.png
        layers/<id>/<id>-<index>.png
        masks/<id>/<id>-<index>_mask.png
        preview/transparent_layers_overview.jpg
        data/manifest.json
        data/quality.json
    """

    if not designs:
        raise ValueError("at least one design is required")
    out = Path(out_dir)
    for sub in ("original", "base", "layers", "masks", "data", "preview"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    stamp = generated or date.today().isoformat()

    manifest: dict[str, Any] = {
        "schema": "helmet-movable-assets/1",
        "generated": stamp,
        "canvas": list(canvas) if canvas is not None else None,
        "license_note": "First-party code and synthetic demo assets; see LICENSE and docs/privacy-and-licensing.md.",
        "designs": [],
    }
    quality: dict[str, Any] = {
        "schema": "helmet-movable-quality/1",
        "generated": stamp,
        "constraints": {
            "local_edit_only": "completed base equals original outside dilate(union(masks), dilate_px)",
            "layer_source": "layer RGB is copied from original pixels; no element pixels are repainted",
            "element_alpha": f"a = smoothstep(clip((dist(mask)-{ALPHA_D0})/{ALPHA_SPAN}, 0, 1)); 0 outside mask",
            "reconstruction": "default-position composite must preserve base outside the mask union and original in fully opaque areas",
            "image_size": list(canvas) if canvas is not None else None,
        },
        "designs": {},
    }
    seen_ids: set[str] = set()
    seen_slugs: set[str] = set()
    prepared: list[dict[str, Any]] = []
    for raw_design in designs:
        sid, slug, name, original, base, layers = _design_input(raw_design, canvas)
        if sid in seen_ids:
            raise ValueError(f"duplicate design id {sid!r}")
        if slug in seen_slugs:
            raise ValueError(f"duplicate design slug {slug!r}")
        seen_ids.add(sid)
        seen_slugs.add(slug)
        prepared.append(
            {"sid": sid, "slug": slug, "name": name, "original": original, "base": base, "layers": layers,
             "raw": raw_design}
        )

    for item in prepared:
        sid: str = item["sid"]
        slug: str = item["slug"]
        name: str = item["name"]
        original: np.ndarray = item["original"]
        base: np.ndarray = item["base"]
        layers: list[dict[str, Any]] = item["layers"]
        raw_design: Mapping[str, Any] = item["raw"]
        h, w = original.shape[:2]

        union = np.zeros((h, w), dtype=bool)
        for layer in layers:
            union |= layer["mask"]
        dilate_px = int(raw_design.get("dilate_px", raw_design.get("dilate", 10)))
        edit = edit_region([layer["mask"] for layer in layers], dilate_px)
        changed = np.any(base != original, axis=2)
        outside_changed = int((changed & ~edit).sum())
        if outside_changed:
            raise QualityConstraintError(
                f"{sid} {name}: completed base changes {outside_changed} px outside the local edit region"
            )
        union_unchanged = int((union & ~changed).sum())

        original_rel = f"original/{slug}.png"
        if write_original:
            Image.fromarray(original, "RGB").save(out / original_rel, compress_level=4, dpi=(dpi, dpi))

        base_rel = f"base/{slug}_base.png"
        base_path = out / base_rel
        Image.fromarray(base, "RGB").save(base_path, compress_level=4, dpi=(dpi, dpi))

        opaque = np.zeros((h, w), dtype=bool)
        layer_objs: list[tuple[Image.Image, int, int, int]] = []
        layers_meta: list[dict[str, Any]] = []
        mask_meta: dict[str, str] = {}
        ys_e, xs_e = np.where(edit)
        if len(ys_e) == 0:
            raise ValueError(f"{sid}: edit region is empty")

        for layer in layers:
            title = layer["title"]
            idx = int(layer["index"])
            z = int(layer["z"])
            mask = layer["mask"]
            layer_id = f"{sid}-{idx:02d}"
            if any(m["id"] == layer_id for m in layers_meta):
                raise ValueError(f"{sid}: duplicate layer id {layer_id}")
            alpha_u8 = layer_alpha(mask)
            opaque |= alpha_u8 >= 255
            ay, ax = np.where(alpha_u8 > 0)
            if len(ax) == 0:
                raise ValueError(f"{sid}.{title}: no layer pixels survive alpha feathering")
            x0, x1 = int(ax.min()), int(ax.max()) + 1
            y0, y1 = int(ay.min()), int(ay.max()) + 1
            rgba = np.dstack([original[y0:y1, x0:x1], alpha_u8[y0:y1, x0:x1]])
            im = Image.fromarray(rgba, "RGBA")
            rel = f"layers/{sid}/{layer_id}.png"
            layer_path = out / rel
            layer_path.parent.mkdir(parents=True, exist_ok=True)
            im.save(layer_path, compress_level=6, optimize=True, dpi=(dpi, dpi))
            mrel = f"masks/{sid}/{layer_id}_mask.png"
            mask_path = out / mrel
            mask_path.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray((mask.astype(np.uint8) * 255), "L").save(mask_path, optimize=True)
            mask_meta[layer_id] = mrel

            center_px = [(x0 + x1) / 2.0, (y0 + y1) / 2.0]
            my, mx = np.where(mask)
            layers_meta.append(
                {
                    "id": layer_id,
                    "index": idx,
                    "title": title,
                    "z": z,
                    "file": rel,
                    "size_px": [x1 - x0, y1 - y0],
                    "crop_xyxy": [x0, y0, x1, y1],
                    "center_px": center_px,
                    "center_norm": [center_px[0] / w, center_px[1] / h],
                    "bbox_xyxy": [int(mx.min()), int(my.min()), int(mx.max()) + 1, int(my.max()) + 1],
                    "mask_area_px": int(mask.sum()),
                    "default": {
                        "x": center_px[0] / w,
                        "y": center_px[1] / h,
                        "scale": 1.0,
                        "rot": 0.0,
                        "visible": True,
                    },
                }
            )
            layer_objs.append((im, x0, y0, z))

        # ``layers`` was sorted by z before the loop; sorting again keeps this
        # explicit and safe if that code changes later.
        ordered_objs = [
            (im, x0, y0)
            for im, x0, y0, _z in sorted(layer_objs, key=lambda tup: tup[3])
        ]
        recon = composite_layers(base, ordered_objs)
        diff = np.abs(recon.astype(np.int16) - original.astype(np.int16)).astype(np.uint8)
        maxdiff = diff.max(axis=2)
        # Hard constraints #2 and #3 (the first was checked above).
        outside_union_vs_base = int(np.any(recon != base, axis=2)[~union].sum())
        interior_vs_orig = int(np.any(recon != original, axis=2)[opaque].sum())
        problems = []
        if outside_union_vs_base:
            problems.append(f"outside_union_vs_base_changed={outside_union_vs_base}")
        if interior_vs_orig:
            problems.append(f"opaque_px_changed_vs_orig={interior_vs_orig}")
        if problems:
            raise QualityConstraintError(f"{sid} {name}: " + "; ".join(problems))
        mse = float((diff.astype(np.float32) ** 2).mean())
        psnr = float(10.0 * np.log10(255.0 ** 2 / max(mse, 1e-9)))
        union_b = union
        mse_u = float((diff.astype(np.float32) ** 2)[union_b].mean()) if union_b.any() else 0.0
        psnr_u = float(10.0 * np.log10(255.0 ** 2 / max(mse_u, 1e-9))) if mse_u > 0 else float("inf")
        recon_stats = {
            "mae_rgb_all": round(float(diff.mean()), 4),
            "rmse_rgb_all": round(float(np.sqrt(mse)), 4),
            "psnr_db_all": round(psnr, 2),
            "mae_rgb_inside_union": round(float(diff[union_b].mean()), 4) if union_b.any() else 0.0,
            "psnr_db_inside_union": round(psnr_u, 2),
            "max_abs_diff": int(maxdiff.max()),
            "pixels_diff_gt10": int((maxdiff > 10).sum()),
            "pixels_diff_gt20": int((maxdiff > 20).sum()),
            "outside_union_vs_base_changed": outside_union_vs_base,
            "opaque_px": int(opaque.sum()),
            "opaque_px_changed_vs_orig": interior_vs_orig,
            "note": "At default layout the mask exterior equals the base; opaque layer pixels equal the original. Differences are limited to the 1-2 px feather edge and the locally completed backdrop ring.",
        }
        orig_sha = _sha256(out / original_rel) if write_original else None
        manifest_design = {
            "id": sid,
            "slug": slug,
            "name": name,
            "original_file": original_rel if write_original else None,
            "original_sha256": orig_sha,
            "base": {
                "file": base_rel,
                "sha256": _sha256(base_path),
                "dilate_px": dilate_px,
                "edit_region_px": int(edit.sum()),
                "changed_px": int(changed.sum()),
                "element_mask_px_unchanged": union_unchanged,
                "edit_bbox_xyxy": [int(xs_e.min()), int(ys_e.min()), int(xs_e.max()) + 1, int(ys_e.max()) + 1],
            },
            "mask_files": mask_meta,
            "layer_order": [m["title"] for m in sorted(layers_meta, key=lambda m: m["z"])],
            "layers": layers_meta,
        }
        if "notes" in raw_design:
            manifest_design["notes"] = str(raw_design["notes"])
        for optional_key in ("title_zh", "tagline", "palette"):
            if optional_key in raw_design:
                manifest_design[optional_key] = raw_design[optional_key]
        manifest["designs"].append(manifest_design)

        per_layer = {}
        for layer, meta in zip(layers, layers_meta):
            per_layer[layer["title"]] = {
                "area_px": int(layer["mask"].sum()),
                "coverage_pct": round(float(layer["mask"].mean() * 100.0), 3),
                "bbox_xyxy": meta["bbox_xyxy"],
            }
        q = {
            "name": name,
            "slug": slug,
            "dilate_px": dilate_px,
            "union_px": int(union.sum()),
            "edit_region_px": int(edit.sum()),
            "changed_px_total": int(changed.sum()),
            "changed_outside_edit_px": outside_changed,
            "element_mask_px_unchanged": union_unchanged,
            "element_masks": per_layer,
            "reconstruction_at_default": recon_stats,
            "layer_sizes": {m["title"]: m["size_px"] for m in layers_meta},
        }
        quality["designs"][sid] = q
        print(
            f"[{sid}] {name}: {len(layers)} layers, edit={int(edit.sum())} px, "
            f"changed={int(changed.sum())} px, outside={outside_changed}, "
            f"recon MAE={recon_stats['mae_rgb_all']}, PSNR={recon_stats['psnr_db_all']} dB",
            flush=True,
        )

    manifest_path = out / "data" / "manifest.json"
    quality_path = out / "data" / "quality.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    quality_path.write_text(json.dumps(quality, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    render_layer_overview(manifest, out)
    return manifest, quality


def render_layer_overview(
    manifest: Mapping[str, Any],
    assets_root: str | Path,
    output_path: str | Path | None = None,
    *,
    tile_w: int = 320,
    tile_h: int = 240,
) -> Path:
    """Render a checkerboard overview of all transparent layers in the manifest."""

    root = Path(assets_root)
    out = Path(output_path) if output_path else root / "preview" / "transparent_layers_overview.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    designs = list(manifest.get("designs", []))
    if not designs:
        raise ValueError("manifest has no designs")
    max_layers = max(len(d["layers"]) for d in designs)
    title_h = 46
    label_h = 26
    gap = 12
    width = max(1, len(designs)) * tile_w + (len(designs) + 1) * gap
    height = title_h + max_layers * (tile_h + label_h) + (max_layers + 1) * gap
    sheet = Image.new("RGB", (width, height), "#18262c")
    draw = ImageDraw.Draw(sheet)
    title_font = _font(22)
    label_font = _font(15)
    draw.text((gap + 4, 12), "Transparent movable layers (checkerboard = transparency)", font=title_font, fill="#f6f3ea")

    for col, d in enumerate(designs):
        x = gap + col * (tile_w + gap)
        for row, meta in enumerate(sorted(d["layers"], key=lambda m: m["z"])):
            y = title_h + gap + row * (tile_h + label_h + gap)
            tile = Image.new("RGB", (tile_w, tile_h), "#aeb7b3")
            td = ImageDraw.Draw(tile)
            for yy in range(0, tile_h, 16):
                for xx in range(0, tile_w, 16):
                    if ((xx // 16) + (yy // 16)) % 2 == 0:
                        td.rectangle([xx, yy, xx + 15, yy + 15], fill="#e2e7e7")
            with Image.open(root / meta["file"]) as im:
                thumb = im.convert("RGBA")
                thumb.thumbnail((tile_w - 16, tile_h - 16), Image.Resampling.LANCZOS)
                tile.paste(thumb, ((tile_w - thumb.width) // 2, (tile_h - thumb.height) // 2), thumb)
            sheet.paste(tile, (x, y))
            draw.text((x + 3, y + tile_h + 4), f'{d["id"]} - {meta["title"]}  ({meta["size_px"][0]}x{meta["size_px"][1]})',
                      font=label_font, fill="#e8f1ee")
    sheet.save(out, "JPEG", quality=92, subsampling=0, optimize=True)
    return out
