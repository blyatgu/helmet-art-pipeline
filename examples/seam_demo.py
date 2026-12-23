"""Synthetic visual demonstration of the C1 seam blend.

Creates two contrasting procedural textures (warm sunburst on the right, cool
ripples on the left), joins them with a hard seam, then blends only the pixels
inside a 20 mm band using :func:`helmet_art.seam.blend_pair`.  No external images
or fonts are used.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from helmet_art.seam import BAND_MM, blend_pair

W, H = 560, 448
BAND_MM_DEMO = 20.0
# Texture width covers 40 mm: x=0 at the seam, x=40 mm at the outer edge.
TEXTURE_WIDTH_MM = 40.0


def _font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _lerp(a: tuple[int, int, int], b: tuple[int, int, int], t: np.ndarray) -> np.ndarray:
    aa = np.array(a, dtype=np.float32)
    bb = np.array(b, dtype=np.float32)
    return aa[None, None, :] * (1 - t[..., None]) + bb[None, None, :] * t[..., None]


def _make_right() -> np.ndarray:
    """Warm sunburst: bright at the seam, coral toward the outer edge."""

    u = np.broadcast_to(np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :], (H, W))  # 0 at seam
    v = np.broadcast_to(np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None], (H, W))
    img = _lerp((255, 221, 143), (204, 73, 66), u)
    img = img * (1 - 0.18 * v[..., None]) + np.array([255, 183, 105], dtype=np.float32)[None, None, :] * 0.18 * v[..., None]
    # Sunburst rays radiating from a point just inside the right half.
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    cx, cy = W * 0.11, H * 0.52
    dx = xx - cx
    dy = (yy - cy) * (W / H)
    ang = np.arctan2(dy, dx)
    dist = np.sqrt(dx * dx + dy * dy) / W
    rays = (np.sin(ang * 20 + dist * 7) > 0.25).astype(np.float32)
    mask = np.clip(1.0 - dist * 2.6, 0, 1) * rays
    img = img + mask[..., None] * np.array([35, 30, 12], dtype=np.float32)
    # Soft sun disc near the seam.
    disc = np.clip(1.0 - np.sqrt((dx * 0.9) ** 2 + dy ** 2) / (W * 0.23), 0, 1)
    img = img * (1 - 0.75 * disc[..., None]) + np.array([255, 243, 190], dtype=np.float32) * (0.75 * disc[..., None])
    # Small warm dots.
    rng = np.random.default_rng(7)
    for _ in range(120):
        px, py = rng.uniform(0, W), rng.uniform(0, H)
        r = rng.uniform(2, 6)
        yy0, yy1 = max(0, int(py - 3 * r)), min(H, int(py + 3 * r) + 1)
        xx0, xx1 = max(0, int(px - 3 * r)), min(W, int(px + 3 * r) + 1)
        Y, X = np.mgrid[yy0:yy1, xx0:xx1]
        a = np.clip(1 - np.sqrt((X - px) ** 2 + (Y - py) ** 2) / r, 0, 1) * 0.5
        img[yy0:yy1, xx0:xx1] = img[yy0:yy1, xx0:xx1] * (1 - a[..., None]) + np.array(
            [255, 245, 208], dtype=np.float32
        ) * a[..., None]
    return np.clip(img + 0.5, 0, 255).astype(np.uint8)


def _make_left() -> np.ndarray:
    """Cool ripples: mint at the seam, deep teal toward the outer edge.

    The left piece is stored in its own orientation with the seam at its last
    column.  On screen the left half is placed as-is (outer edge at the far
    left, seam at its right edge) next to R (seam at its left edge), so the two
    seam columns are adjacent.
    """

    u = np.broadcast_to(np.linspace(1.0, 0.0, W, dtype=np.float32)[None, :], (H, W))
    v = np.broadcast_to(np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None], (H, W))
    img = _lerp((156, 232, 219), (14, 66, 94), u)
    img = img * (0.86 + 0.14 * (1 - v[..., None])) + np.array([36, 79, 102], dtype=np.float32)[None, None, :] * (
        0.14 * v[..., None]
    )
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    # Concentric ripples around a point just inside the left half (near the seam side later).
    cx, cy = W * 0.86, H * 0.44
    dx = xx - cx
    dy = (yy - cy) * (W / H)
    dist = np.sqrt(dx * dx + dy * dy)
    rings = (np.sin(dist / 27.0) > 0.15).astype(np.float32) * np.clip(1 - dist / (W * 0.62), 0, 1)
    img = img + rings[..., None] * np.array([52, 90, 64], dtype=np.float32)
    # Violet aurora-like diagonal ribbon.
    ribbon = np.exp(-(((yy / H - 0.72) - 0.12 * np.sin(xx / W * 5.0)) / 0.085) ** 2)
    ribbon *= np.clip((xx / W - 0.15) * 3, 0, 1)
    img = img * (1 - 0.42 * ribbon[..., None]) + np.array([128, 109, 207], dtype=np.float32) * (0.42 * ribbon[..., None])
    rng = np.random.default_rng(8)
    for _ in range(90):
        px, py = rng.uniform(0, W), rng.uniform(0, H)
        r = rng.uniform(1.2, 3.8)
        yy0, yy1 = max(0, int(py - 3 * r)), min(H, int(py + 3 * r) + 1)
        xx0, xx1 = max(0, int(px - 3 * r)), min(W, int(px + 3 * r) + 1)
        Y, X = np.mgrid[yy0:yy1, xx0:xx1]
        a = np.clip(1 - np.sqrt((X - px) ** 2 + (Y - py) ** 2) / r, 0, 1) * 0.7
        img[yy0:yy1, xx0:xx1] = img[yy0:yy1, xx0:xx1] * (1 - a[..., None]) + np.array(
            [206, 245, 238], dtype=np.float32
        ) * a[..., None]
    return np.clip(img + 0.5, 0, 255).astype(np.uint8)


def build_seam_demo(out_dir: str | Path) -> dict:
    """Write before/after PNGs, a labelled comparison JPEG and metrics."""

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    right = _make_right()
    left = _make_left()
    x_mm = np.linspace(0.0, TEXTURE_WIDTH_MM, W, dtype=np.float32)
    # x map is constant down each column; repeat for transform calls.
    x_map = np.broadcast_to(x_mm[None, :], (H, W)).astype(np.float32)

    right_after, left_after, changed = blend_pair(right, left, x_map, BAND_MM_DEMO)
    # Display convention: L is stored with its seam at the right edge and R
    # with its seam at the left edge; placing L | R makes the seam columns
    # adjacent (the blend is centred on that boundary).
    before = np.concatenate([left, right], axis=1)
    after = np.concatenate([left_after, right_after], axis=1)
    Image.fromarray(before).save(out / "before_hard_seam.png")
    Image.fromarray(after).save(out / "after_c1_blend.png")

    # Seam continuity metrics: L's own seam edge is its last column and it is
    # adjacent to R's column 0 in the L | R display.
    seam_before = np.abs(left[:, -1, :].astype(np.float32) - right[:, 0, :].astype(np.float32))
    seam_after = np.abs(left_after[:, -1, :].astype(np.float32) - right_after[:, 0, :].astype(np.float32))
    x_cols = x_mm
    in_band = x_cols <= BAND_MM_DEMO
    right_diff = np.abs(right_after.astype(np.int16) - right.astype(np.int16)).max(axis=2)
    left_diff = np.abs(left_after.astype(np.int16) - left.astype(np.int16)).max(axis=2)
    right_outside_cols = ~in_band          # R: x grows from seam at col 0
    left_outside_cols = x_cols < (TEXTURE_WIDTH_MM - BAND_MM_DEMO)  # L's own x is reversed
    metrics = {
        "band_mm": BAND_MM_DEMO,
        "texture_width_mm": TEXTURE_WIDTH_MM,
        "size_px": [W, H],
        "changed": bool(changed),
        "seam_abs_diff_before": {"mean": round(float(seam_before.mean()), 3), "max": int(seam_before.max())},
        "seam_abs_diff_after": {"mean": round(float(seam_after.mean()), 3), "max": int(seam_after.max())},
        "right_pixels_changed_outside_band": int((right_diff[:, right_outside_cols] > 0).sum()),
        "left_pixels_changed_outside_band": int((left_diff[:, left_outside_cols] > 0).sum()),
        "weight_at_seam": 0.5,
        "weight_at_band_edge": 0.0,
    }
    (out / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Labelled comparison sheet.
    pad = 24
    header = 128
    footer = 76
    gap = 20
    cw, ch = pad * 2 + 2 * (W * 2) + gap, header + H + footer
    sheet = Image.new("RGB", (cw, ch), "#132b33")
    d = ImageDraw.Draw(sheet)
    f_title, f_label, f_small = _font(34), _font(24), _font(18)
    d.text((pad, 16), "Seam blend: real-space C1 mirror transition", font=f_title, fill="#f7f2e6")
    d.text((pad, 62), f"Procedural textures | lateral span {TEXTURE_WIDTH_MM:.0f} mm per side | band = {BAND_MM_DEMO:.0f} mm | left piece in own orientation, seam at right edge",
           font=f_small, fill="#a9cfc7")
    for idx, (img, title, sub) in enumerate([
        (before, "BEFORE - hard seam", "two artworks meet at one column; adjacent-pixel jump is obvious"),
        (after, "AFTER - 20 mm C1 mirror blend", "w(0)=0.5, w(20 mm)=0, zero slope at both ends"),
    ]):
        x0 = pad + idx * (W * 2 + gap)
        d.text((x0, 92), title, font=f_label, fill="#ffdf9d" if idx == 0 else "#a8f1c3")
        sheet.paste(Image.fromarray(img), (x0, header))
        d.text((x0, header + H + 12), sub, font=f_small, fill="#c0d9d3")
        # Mark seam and band edges with thin dashed guide lines.
        sx = x0 + W
        for y in range(header, header + H, 14):
            d.line((sx, y, sx, min(y + 7, header + H)), fill="#ffffff", width=2)
        if idx == 1:
            band_px = W * BAND_MM_DEMO / TEXTURE_WIDTH_MM
            for bx in (sx - band_px, sx + band_px):
                for y in range(header, header + H, 14):
                    d.line((bx, y, bx, min(y + 7, header + H)), fill="#ffd27d", width=2)
    d.text((pad, ch - 38), "White dashed line = x=0 seam.  Amber dashed lines = +/-20 mm band edges.  Pixels outside the band are unchanged.",
           font=f_small, fill="#8fb6b0")
    sheet.save(out / "compare.jpg", "JPEG", quality=93, subsampling=0, optimize=True)
    return metrics


if __name__ == "__main__":  # pragma: no cover
    import sys

    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "demo" / "seam"
    print(json.dumps(build_seam_demo(target), ensure_ascii=False, indent=2))
