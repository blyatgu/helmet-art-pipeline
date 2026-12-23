"""Stage 1 — neutral asymmetric master composition.

The private project composed themed right and left masters from licensed source
artwork with scene-specific crops and masks.  Those creative inputs are not
published.  This module is the runnable, redistributable stand-in for that
stage: it takes procedurally rendered right-side scenes and produces a matching
left master:

* design 01 uses an exact horizontal mirror (the original 01 rule);
* designs 02+ get an independent recomposition (mirror + deterministic palette
  rotation/grading + a diagonal light sweep) so the two halves no longer share
  the same colour/content at the seam, and the C1 seam blend has real work to do.

It is intentionally a *neutral fixture*: no original artwork, source indices or
creative briefs are involved.  The original comp scripts are kept under
``workflow/reference/composition/`` for auditability; they require the private
source tiles and are reference-only.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

MIRRORED_DESIGNS = {"01"}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def mirror_master(right: np.ndarray) -> np.ndarray:
    """Design 01 rule: left master is the exact horizontal mirror."""

    return np.ascontiguousarray(right[:, ::-1].copy())


def independent_left_master(right: np.ndarray, design_index: int) -> np.ndarray:
    """Neutral fixture for 02+: a separate left composition derived from the scene.

    Steps: mirror, rotate hue and adjust saturation/value, then mix a shifted
    copy of the palette-rotated frame through a diagonal gradient mask.  The
    result is deterministic and clearly independent from the right master, but
    still belongs to the same synthetic scene family.
    """

    flipped = np.ascontiguousarray(right[:, ::-1])
    hsv = cv2.cvtColor(flipped, cv2.COLOR_RGB2HSV).astype(np.float32)
    hue_shift = {2: 14.0, 3: 33.0, 4: 46.0, 5: 24.0}.get(int(design_index), 22.0)
    hsv[..., 0] = (hsv[..., 0] + hue_shift) % 180.0
    hsv[..., 1] = np.clip(hsv[..., 1] * 0.93 + 8.0, 0.0, 255.0)
    hsv[..., 2] = np.clip(hsv[..., 2] * 0.94 + 6.0, 0.0, 255.0)
    graded = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB)
    h, w = graded.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    # Diagonal light sweep, stronger at upper-left.
    sweep = np.clip(1.0 - (xx / max(w - 1, 1) * 0.55 + yy / max(h - 1, 1) * 0.45), 0.0, 1.0) ** 1.5
    overlay = np.zeros((h, w, 3), dtype=np.float32)
    overlay[...] = (250, 214, 162) if design_index % 2 else (184, 228, 226)
    # A horizontal slow shift keeps the composition layout from being a pure
    # palette swap of the mirror; shift amount stays inside 12% of the frame.
    shift = int(round(w * (0.045 + 0.012 * (design_index % 3))))
    shifted = np.roll(graded, shift, axis=1)
    shifted[:, :shift] = graded[:, :shift]
    diag = np.clip((sweep * 0.42)[..., None], 0.0, 1.0)
    out = graded.astype(np.float32) * (1.0 - diag) + shifted.astype(np.float32) * diag
    out = out * (1.0 - 0.16 * sweep[..., None]) + overlay * (0.16 * sweep[..., None])
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def build_masters(artworks: list[dict[str, Any]], out_dir: str | Path) -> dict[str, Any]:
    """Compose left/right masters for each design and save them + a preview sheet."""

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    for idx, art in enumerate(artworks, start=1):
        sid = str(art["id"])
        name = str(art["name"])
        right = np.asarray(art["original"], dtype=np.uint8)
        if right.ndim != 3 or right.shape[2] != 3:
            raise ValueError(f"{sid}: original must be HxWx3 RGB, got {right.shape}")
        mirrored = sid in MIRRORED_DESIGNS
        left = mirror_master(right) if mirrored else independent_left_master(right, idx)
        rp = out / f"{sid}_{art.get('slug', 'design')}_R.png"
        lp = out / f"{sid}_{art.get('slug', 'design')}_L.png"
        Image.fromarray(right, "RGB").save(rp, compress_level=6)
        Image.fromarray(left, "RGB").save(lp, compress_level=6)
        records.append(
            {
                "id": sid,
                "name": name,
                "right": rp.name,
                "left": lp.name,
                "right_sha256": _sha256(rp),
                "left_sha256": _sha256(lp),
                "left_kind": "mirror" if mirrored else "independent_variant",
                "canvas": [int(right.shape[1]), int(right.shape[0])],
            }
        )
    manifest = {
        "schema": "helmet-masters/1",
        "fixture": "neutral procedural scenes; original artistic sources are not included",
        "designs": records,
    }
    (out / "masters.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _write_preview(records, out, out / "masters_overview.jpg")
    print(f"[masters] {len(records)} designs -> {out}")
    return manifest


def _write_preview(records: list[dict[str, Any]], root: Path, path: Path) -> None:
    tw, th, gap, margin = 470, 376, 20, 26
    title_h, label_h = 46, 28
    width = margin * 2 + tw * 2 + gap
    height = title_h + len(records) * (label_h + th + gap) + 24
    sheet = Image.new("RGB", (width, height), "#e8e2d7")
    draw = ImageDraw.Draw(sheet)
    f_title, f_label = _font(25), _font(17)
    draw.text((margin, 12), "Stage 1 - neutral asymmetric masters (right / left for each design)", font=f_title, fill="#1d2c31")
    for row, rec in enumerate(records):
        y = title_h + row * (label_h + th + gap)
        draw.text((margin, y + 2), f'{rec["id"]} {rec["name"]}   (left rule: {rec["left_kind"]})', font=f_label, fill="#465c61")
        for col, key in enumerate(("right", "left")):
            with Image.open(root / rec[key]) as im:
                thumb = im.convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
            x = margin + col * (tw + gap)
            sheet.paste(thumb, (x, y + label_h))
            draw.rectangle((x, y + label_h, x + tw - 1, y + label_h + th - 1), outline="#b6ada0", width=1)
    sheet.save(path, "JPEG", quality=90, subsampling=1, optimize=True)
