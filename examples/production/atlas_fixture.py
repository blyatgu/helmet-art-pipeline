# -*- coding: utf-8 -*-
"""Neutral, redistributable fixture for the reference atlas production chain.

The reference scripts under ``workflow/reference/atlas/`` are the original
production sources.  They expect a private asset workspace containing:

* ``atlas_specs.json`` - 40 cut pieces (H24 main shell + V16 visor) and two
  board layouts (``dpi`` / ``pad`` / ``unit`` / ``pieces`` / ``boards``);
* ``连图数据/<H01..H12|V01..V08>.npz`` - per-piece 3D position fields used by
  ``groupmap.py`` to project every template pixel onto the master artwork
  (the "grid" produced from the real UV unwrap in production);
* ``预览数据/<R|L|E|B|V>.npz|jpg`` - screen tags for the assembly previews;
* ``templates/<piece>_蒙版.png`` - alpha masks used by ``export.clip_pngs``;
* ``review/artwork_series/composition_src/{h,v}{l,r}{1..5}.png`` - five designs
  of left/right master artwork (design 01 is mirror-symmetric).

This module builds all of those files from **new neutral geometry only**: an
analytic upper-shell sector and a visor band on two ellipsoids, simple rounded
rectangles as cut contours and procedurally generated abstract masters.  No
coordinate, name, colour recipe, theme or image from the private archive is
used.  The numbers are deliberately small (DPI 120) so the full production
chain runs in seconds under unittest.

Output layout (single ``work`` root, passed to the scripts via
``HELMET_WORKSPACE``)::

    <work>/atlas_specs.json
    <work>/连图数据/*.npz
    <work>/预览数据/*.npz, *.jpg
    <work>/templates/*_蒙版.png
    <work>/review/artwork_series/composition_src/*.png
    <work>/fixture_manifest.json          (generator metadata, not read by scripts)

Run standalone::

    python examples/production/atlas_fixture.py --work <dir>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

PAD = 2                 # mm, template padding on every side (same as production)
DPI = 120               # fixture resolution: lower than 600 dpi for CI speed
MASTER_SIZE = (1280, 800)
PREVIEW_SIZE = (840, 560)
DESIGNS = (1, 2, 3, 4, 5)
BAND_MM = 20.0          # same seam band as 接缝过渡.py
GRID_PER_MM = 2.25      # 连图数据 sampling density (production uses ~2.5 px/mm)

# ---------------------------------------------------------------------------
# Neutral geometry: two ellipsoid sectors, one for the main shell and one for
# the visor.  The ellipsoid centres/radii match the constants in groupmap.Chart
# (they are part of the original projection maths).  Each piece is a (theta,
# phi) patch; the template's long axis walks along theta so R pieces end at the
# centre seam (theta -> 89.4 deg, x -> ~0 mm).
# ---------------------------------------------------------------------------
H_CENTER = np.array([0.0, -12.0, -17.0])
H_RADII = np.array([133.0, 182.0, 151.0])
H_PHI = [(12.0, 40.0), (40.0, 70.0)]
H_THETA = [(72.0, 89.4), (54.0, 72.0), (24.0, 40.0), (10.0, 24.0), (-4.0, 10.0), (-18.0, -4.0)]
H_WIDTHS = [42.0, 46.0, 50.0, 54.0, 58.0, 62.0]
H_HEIGHTS = [40.0, 46.0]

V_CENTER = np.array([0.0, 60.0, -68.0])
V_RADII = np.array([207.0, 218.0, 218.0])
V_PHI = [(18.0, 40.0), (40.0, 60.0)]
V_THETA = [(76.0, 89.4), (58.0, 76.0), (38.0, 58.0), (18.0, 38.0)]
V_WIDTHS = [42.0, 46.0, 50.0, 54.0]
V_HEIGHTS = [26.0, 30.0]

# Board sizes follow the production note hard-coded in export.manufacturer()
# (740 x 505 mm / 440 x 285 mm).  The slot grid below is a new neutral layout
# that keeps every piece clear of the title block and the 100 mm ruler.
BOARDS = {
    "H": {"title": "主壳", "wh": [740.0, 505.0]},
    "V": {"title": "帽檐", "wh": [440.0, 285.0]},
}


def _piece_defs():
    """Return the 40 neutral piece definitions in stable order."""
    defs = []
    for j in range(1, 13):
        r, c = divmod(j - 1, 6)
        defs.append(dict(key=f"H{j:02d}", kind="H", row=r, col=c,
                         phi=H_PHI[r], theta=H_THETA[c],
                         w=H_WIDTHS[c], h=H_HEIGHTS[r],
                         center=H_CENTER, radii=H_RADII))
    for j in range(1, 9):
        r, c = divmod(j - 1, 4)
        defs.append(dict(key=f"V{j:02d}", kind="V", row=r, col=c,
                         phi=V_PHI[r], theta=V_THETA[c],
                         w=V_WIDTHS[c], h=V_HEIGHTS[r],
                         center=V_CENTER, radii=V_RADII))
    return defs


def _surface(center, radii, theta_deg, phi_deg):
    """3D point on the neutral ellipsoid sector, mm."""
    th = np.radians(np.asarray(theta_deg, dtype=np.float64))
    ph = np.radians(np.asarray(phi_deg, dtype=np.float64))
    return center + radii * np.stack(
        [np.sin(ph) * np.cos(th), np.sin(ph) * np.sin(th), np.cos(ph)], axis=-1)


def _rounded_rect(w, h, inset, radius, segments=7):
    """Closed rounded rectangle inside the padded canvas (mm), as [[x, y], ...]."""
    x0, y0 = inset, inset
    x1, y1 = w + 2 * PAD - inset, h + 2 * PAD - inset
    r = max(0.1, min(radius, (x1 - x0) * 0.5 - 0.01, (y1 - y0) * 0.5 - 0.01))
    pts = []
    for cx, cy, a0 in [(x1 - r, y0 + r, -90.0), (x1 - r, y1 - r, 0.0),
                       (x0 + r, y1 - r, 90.0), (x0 + r, y0 + r, 180.0)]:
        for i in range(segments + 1):
            a = math.radians(a0 + 90.0 * i / segments)
            pts.append([round(cx + r * math.cos(a), 5), round(cy + r * math.sin(a), 5)])
    return pts


def _poly_metrics(poly):
    """Area (shoelace) and perimeter of a closed polygon."""
    area = 0.0
    perim = 0.0
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        area += x0 * y1 - x1 * y0
        perim += math.hypot(x1 - x0, y1 - y0)
    return abs(area) * 0.5, perim


def _px(wh, dpi):
    return [int(round((wh[0] + 2 * PAD) * dpi / 25.4)),
            int(round((wh[1] + 2 * PAD) * dpi / 25.4))]


def _piece_spec(d, dpi):
    """Build one ``pieces`` entry with the same field set as the original spec."""
    w, h = d["w"], d["h"]
    outline = _rounded_rect(w, h, inset=4.0, radius=3.0)
    bleed = _rounded_rect(w, h, inset=2.0, radius=5.0)
    safety = _rounded_rect(w, h, inset=6.0, radius=1.5)
    flat_area, perim = _poly_metrics(outline)
    # previewmap.Board prepends '#' itself, so the spec stores bare hex here
    # (same convention as the original spec).
    color = "2f6f73" if d["kind"] == "H" else "a8582f"
    anchor = [round((w + 2 * PAD) / 2.0, 5), round((h + 2 * PAD) / 2.0, 5)]
    return {
        "code": d["key"] + "R",
        "name": f"中性分片 {d['key']}",
        "wh": [w, h],
        "area": round(flat_area * 1.02, 4),
        "flat_area": round(flat_area, 4),
        "perim": round(perim, 4),
        "anchor": anchor,
        "p95": 1.03, "peak": 1.18,
        "fit95": 1.04, "fitpeak": 1.22,
        "raw95": 1.03, "rawpeak": 1.18, "rawmount": 1.22,
        "mesh": 1200, "border": len(outline), "maxshift": 0.02,
        "cover": round(flat_area * 0.995, 4),
        "source": d["key"] + "R",
        "color": color,
        "pattern": "中性渐变",
        "px": _px([w, h], dpi),
        "outline": outline,
        "bleed": bleed,
        "safety": safety,
    }


def _board_specs(defs, pieces):
    """New neutral slot layout: R block and L block side by side, clear of the header."""
    slots = {"H": [], "V": []}

    def add_row(kind, keys, x0, y, gap):
        xs = x0
        for k in keys:
            w, h = pieces[k]["wh"]
            slots[kind].append([k, round(xs, 3), float(y), 0])
            xs += w + 2 * PAD + gap

    # H block: 6 columns per row, R block left / L block right, two rows each.
    add_row("H", [f"H{j:02d}R" for j in range(1, 7)], 14, 72, 3)
    add_row("H", [f"H{j:02d}R" for j in range(7, 13)], 14, 142, 3)
    add_row("H", [f"H{j:02d}L" for j in range(1, 7)], 375, 282, 3)
    add_row("H", [f"H{j:02d}L" for j in range(7, 13)], 375, 352, 3)
    # V block: 4 columns per row, R rows above L rows, centred horizontally.
    add_row("V", [f"V{j:02d}R" for j in range(1, 5)], 80, 62, 24)
    add_row("V", [f"V{j:02d}R" for j in range(5, 9)], 80, 102, 24)
    add_row("V", [f"V{j:02d}L" for j in range(1, 5)], 80, 160, 24)
    add_row("V", [f"V{j:02d}L" for j in range(5, 9)], 80, 200, 24)
    boards = {}
    for kind, b in BOARDS.items():
        boards[kind] = {"title": b["title"], "wh": list(b["wh"]), "slots": slots[kind]}
    return boards


# ---------------------------------------------------------------------------
# 连图数据: per-piece 3D position field + fit triangles
# ---------------------------------------------------------------------------
def _grid_dims(d):
    return (max(12, int(round((d["h"] + 2 * PAD) * GRID_PER_MM))),
            max(12, int(round((d["w"] + 2 * PAD) * GRID_PER_MM))))


def _position_grid(d):
    """(gh, gw, 3) actual 3D positions for every template sample of one R piece."""
    gh, gw = _grid_dims(d)
    theta = np.linspace(d["theta"][0], d["theta"][1], gw)      # left -> right (towards seam)
    phi = np.linspace(d["phi"][0], d["phi"][1], gh)            # top -> bottom
    th, ph = np.meshgrid(theta, phi)
    p = _surface(d["center"], d["radii"], th, ph)
    return p.astype(np.float64)


def _fit_triangles(d, n_theta=9, n_phi=7):
    """(N, 3, channels) triangles sampled from the same surface for groupmap.adjust."""
    theta = np.linspace(d["theta"][0], d["theta"][1], n_theta)
    phi = np.linspace(d["phi"][0], d["phi"][1], n_phi)
    th, ph = np.meshgrid(theta, phi)
    p = _surface(d["center"], d["radii"], th, ph)              # (n_phi, n_theta, 3)
    tris = []
    for i in range(n_phi - 1):
        for j in range(n_theta - 1):
            tris.append([p[i, j], p[i, j + 1], p[i + 1, j]])
            tris.append([p[i, j + 1], p[i + 1, j + 1], p[i + 1, j]])
    a = np.asarray(tris, dtype=np.float32)
    sets = 3 if d["kind"] == "V" else 2      # V grids carry 9 channels (3 coordinate sets)
    return np.concatenate([a] * sets, axis=-1)


def _outline_mask(d, pieces_entry, out_px):
    """Binary coverage mask of the cut outline, drawn on the padded canvas grid."""
    gh, gw = _grid_dims(d)
    w, h = d["w"], d["h"]
    img = Image.new("L", (gw, gh), 0)
    pts = [(x / (w + 2 * PAD) * gw, y / (h + 2 * PAD) * gh)
           for x, y in pieces_entry["outline"]]
    ImageDraw.Draw(img).polygon(pts, fill=255)
    return np.asarray(img) > 0


def _write_grid(work, d, pieces_entry, pieces):
    """Write 连图数据/<key>.npz using the schema checked by groupmap._raw."""
    key = d["key"]
    p = _position_grid(d)
    gh, gw = p.shape[:2]
    scale = np.rint(p * 128.0).astype(np.int32)
    # groupmap reconstructs the field as cumsum(delta, axis=1) / 128, so the
    # first column must hold the absolute value rather than a difference.
    delta = np.diff(scale, axis=1, prepend=np.zeros_like(scale[:, :1, :])).astype(np.int16)
    mask = _outline_mask(d, pieces_entry, None)
    packed = np.packbits(mask.astype(np.uint8).ravel())
    fit = _fit_triangles(d)
    sets = 3 if d["kind"] == "V" else 2
    delta = np.concatenate([delta] * sets, axis=-1)
    outline = pieces[key + "R"]["outline"]
    stamp = hashlib.sha256(json.dumps(outline, separators=(",", ":")).encode()).hexdigest()[:16]
    shape = np.array(pieces[key + "R"]["wh"]) + 2 * PAD
    path = work / "连图数据" / (key + ".npz")
    np.savez_compressed(path, delta=delta, shape=shape.astype(np.float64),
                        mask=packed, fit=fit, check=np.array(stamp))
    return {
        "key": key,
        "grid": [gw, gh],
        "triangles": int(fit.shape[0]),
        "channels": int(delta.shape[-1]),
        "x_mm_min": round(float(p[..., 0].min()), 3),
        "x_mm_max": round(float(p[..., 0].max()), 3),
        "in_seam_band": bool(float(p[..., 0].min()) < BAND_MM),
    }


def _write_template_mask(work, d, pieces_entry):
    """templates/<piece>_蒙版.png for all 40 pieces (binary alpha mask, full canvas)."""
    w, h = d["w"], d["h"]
    W_px, H_px = pieces_entry["px"]
    for side in ("R", "L"):
        k = d["key"] + side
        img = Image.new("L", (W_px, H_px), 0)
        pts = [(x / (w + 2 * PAD) * W_px, y / (h + 2 * PAD) * H_px)
               for x, y in pieces_entry["outline"]]
        ImageDraw.Draw(img).polygon(pts, fill=255)
        img.save(work / "templates" / (k + "_蒙版.png"))


def _write_textures(work, pieces):
    """Neutral full-canvas textures in 贴图/ (input for batchsave/subset/exports)."""
    folder = work / "贴图"
    folder.mkdir(parents=True, exist_ok=True)
    for k, m in pieces.items():
        W, H = m["px"]
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        u = xx / max(1, W - 1)
        v = yy / max(1, H - 1)
        if k[0] == "H":
            c0 = np.array([42, 92, 96], np.float32)
            c1 = np.array([176, 208, 196], np.float32)
        else:
            c0 = np.array([126, 68, 44], np.float32)
            c1 = np.array([236, 190, 132], np.float32)
        t = np.clip(0.72 * u + 0.28 * v, 0, 1)
        img = c0[None, None, :] * (1 - t[..., None]) + c1[None, None, :] * t[..., None]
        band = 0.5 + 0.5 * np.cos(2 * math.pi * (2.0 * u + 0.35 * (1 if k[1:3] in ("01", "07") else 2)))
        img = img + (10.0 * band)[..., None] * np.array([1.0, 0.9, 0.8], np.float32)[None, None, :]
        Image.fromarray(np.clip(img + 0.5, 0, 255).astype(np.uint8), "RGB").save(
            folder / (k + ".png"), compress_level=6)
    return len(pieces)


# ---------------------------------------------------------------------------
# Neutral master artwork (5 designs x 2 sides x H/V)
# ---------------------------------------------------------------------------
_WARM = ((226, 148, 74), (138, 52, 46), (252, 216, 152), (64, 34, 46))
_COOL = ((36, 122, 130), (24, 46, 96), (150, 222, 208), (14, 34, 56))


def _master_pixels(design, side, kind):
    """Smooth abstract procedural artwork; warm right side, cool left side."""
    W, H = MASTER_SIZE
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = xx / (W - 1)
    v = yy / (H - 1)
    c0, c1, c2, c3 = (np.array(c, dtype=np.float32) for c in (_WARM if side == "R" else _COOL))
    phase = 0.55 * design + (2.3 if kind == "V" else 0.0)
    if side == "L":
        phase += 1.7
    # soft diagonal colour field
    t = np.clip(0.55 * u + 0.45 * v + 0.18 * np.sin(2 * math.pi * (0.7 * u + 0.3 * v) + phase), 0, 1)
    img = c0[None, None, :] * (1 - t[..., None]) + c1[None, None, :] * t[..., None]
    # soft concentric ripples around an off-centre point
    cx = (0.34 + 0.07 * design) % 1.0
    cy = (0.42 + 0.05 * design) % 1.0
    if kind == "V":
        cy = (cy + 0.16) % 1.0
    d = np.hypot(u - cx, v - cy)
    rings = 0.5 + 0.5 * np.cos(d * 34.0 - 1.3 * phase)
    env = np.exp(-(d / 0.42) ** 2)
    img = img + (c2 - c0)[None, None, :] * (0.34 * rings * env)[..., None]
    # broad waves, stronger on one side of the canvas
    wav = 0.5 + 0.5 * np.cos(2 * math.pi * (2.1 * v + 0.8 * u + 0.12 * design) + phase)
    wave_env = 0.5 + 0.5 * np.cos(2 * math.pi * (0.9 * u - 0.25 * design))
    img = img + (c3 - c0)[None, None, :] * (0.24 * (wav - 0.5) * wave_env)[..., None]
    # a second soft highlight blob
    cx2 = (0.72 - 0.06 * design) % 1.0
    cy2 = (0.66 - 0.04 * design) % 1.0
    d2 = np.hypot(u - cx2, v - cy2)
    img = img + (c2 - c1)[None, None, :] * (0.30 * np.exp(-(d2 / 0.16) ** 2))[..., None]
    return np.clip(img + 0.5, 0, 255).astype(np.uint8)


def _write_masters(work):
    """Write the 20 neutral master images (design 01 is mirror-symmetric)."""
    src = work / "review" / "artwork_series" / "composition_src"
    src.mkdir(parents=True, exist_ok=True)
    written = {}
    for i in DESIGNS:
        for kind in ("H", "V"):
            right = _master_pixels(i, "R", kind)
            left = right[:, ::-1].copy() if i == 1 else _master_pixels(i, "L", kind)
            for side, arr in (("R", right), ("L", left)):
                name = f"{kind.lower()}{side.lower()}{i}.png"
                Image.fromarray(arr, "RGB").save(src / name, compress_level=6)
                written[name] = {"size": list(MASTER_SIZE), "sha256": hashlib.sha256(arr.tobytes()).hexdigest()[:16]}
    return written


# ---------------------------------------------------------------------------
# 预览数据: neutral preview backgrounds + screen tags
# ---------------------------------------------------------------------------
def _preview_base(key):
    W, H = PREVIEW_SIZE
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = xx / (W - 1)
    v = yy / (H - 1)
    tint = {"R": (22, 40, 48), "L": (22, 40, 48), "E": (26, 44, 46),
            "B": (24, 38, 50), "V": (32, 40, 42)}[key]
    img = np.array(tint, dtype=np.float32)[None, None, :] + np.zeros((H, W, 3), np.float32)
    glow = np.exp(-(((u - 0.5) / 0.42) ** 2 + ((v - 0.48) / 0.44) ** 2))
    img = img + glow[..., None] * np.array([26, 40, 42], dtype=np.float32)[None, None, :]
    shell = np.exp(-((((u - 0.5) / 0.34) ** 2 + ((v - 0.5) / 0.36) ** 2) ** 2))
    img = img + shell[..., None] * np.array([16, 24, 26], dtype=np.float32)[None, None, :]
    d = np.hypot(u - 0.5, (v - 0.5) * 1.2)
    img = img + (7.0 * np.cos(d * 42.0))[..., None] * np.array([1.0, 0.9, 0.8], dtype=np.float32)[None, None, :]
    vig = 1.0 - 0.35 * ((u - 0.5) ** 2 + (v - 0.5) ** 2)
    img = img * vig[..., None]
    return np.clip(img + 0.5, 0, 255).astype(np.uint8)


def _cell_region(x0, y0, c, r, cell_w, cell_h, gap_x, gap_y, pad_x, pad_y):
    return (int(round(x0 + c * (cell_w + gap_x) + pad_x)),
            int(round(y0 + r * (cell_h + gap_y) + pad_y)),
            int(round(cell_w - 2 * pad_x)), int(round(cell_h - 2 * pad_y)))


def _view_slots():
    """(piece key, pixel region) for every preview view; all art pieces are covered."""
    r_slots, l_slots = [], []
    for idx in range(12):                       # H*R / H*L: 4 x 3 cells on the dome
        r, c = divmod(idx, 4)
        reg = _cell_region(160, 40, c, r, 128, 92, 6, 6, 12, 10)
        l_slots.append((f"H{idx + 1:02d}L", reg))
        r_slots.append((f"H{idx + 1:02d}R", reg))
    for idx in range(8):                        # V*R / V*L: 4 x 2 cells on the visor band
        r, c = divmod(idx, 4)
        reg = _cell_region(130, 376, c, r, 136, 68, 6, 6, 12, 8)
        l_slots.append((f"V{idx + 1:02d}L", reg))
        r_slots.append((f"V{idx + 1:02d}R", reg))
    h_all = [f"H{j:02d}R" for j in range(1, 13)] + [f"H{j:02d}L" for j in range(1, 13)]
    v_all = [f"V{j:02d}R" for j in range(1, 9)] + [f"V{j:02d}L" for j in range(1, 9)]
    e_slots = []
    for idx in range(24):                       # all H: 6 x 4 cells
        r, c = divmod(idx, 6)
        e_slots.append((h_all[idx], _cell_region(110, 60, c, r, 104, 100, 8, 7, 9, 18)))
    b_slots = []
    for idx in range(24):                       # all H: 4 x 6 cells
        r, c = divmod(idx, 4)
        b_slots.append((h_all[idx], _cell_region(160, 70, c, r, 136, 68, 6, 6, 14, 11)))
    v_slots = []
    for idx in range(16):                       # all V: 4 x 4 cells
        r, c = divmod(idx, 4)
        v_slots.append((v_all[idx], _cell_region(120, 70, c, r, 150, 100, 6, 6, 13, 11)))
    return {"R": r_slots, "L": l_slots, "E": e_slots, "B": b_slots, "V": v_slots}


def _write_previews(work):
    """Write 预览数据/<view>.npz (uint16 x,y,u,v) and <view>.jpg backgrounds."""
    folder = work / "预览数据"
    folder.mkdir(parents=True, exist_ok=True)
    W, H = PREVIEW_SIZE
    slots = _view_slots()
    bases = {k: _preview_base(k) for k in ("R", "E", "B", "V")}
    bases["L"] = bases["R"][:, ::-1].copy()
    info = {}
    for key, items in slots.items():
        Image.fromarray(bases[key], "RGB").save(folder / (key + ".jpg"), "JPEG", quality=90)
        tags = {}
        count = 0
        for piece, (x0, y0, rw, rh) in items:
            xs = np.arange(x0, x0 + rw, 2)
            ys = np.arange(y0, y0 + rh, 2)
            xx, yy = np.meshgrid(xs, ys)
            u = np.rint((xx - x0 + 0.5) / rw * 65535.0).astype(np.uint16)
            v = np.rint((yy - y0 + 0.5) / rh * 65535.0).astype(np.uint16)
            # One row per screen sample: x, y, u, v (previewmap.viewfiles does f[k].T).
            tags[piece] = np.stack([xx.astype(np.uint16).ravel(), yy.astype(np.uint16).ravel(),
                                    u.ravel(), v.ravel()], axis=1)
            count += tags[piece].shape[1]
        np.savez_compressed(folder / (key + ".npz"), **tags)
        info[key] = {"pieces": len(items), "samples": int(count), "base": list(PREVIEW_SIZE)}
    return info


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def build_workspace(work, dpi=DPI, write_masters=True):
    """Create the complete neutral fixture under ``work``; return its manifest."""
    work = Path(work).resolve()
    for sub in ("连图数据", "预览数据", "templates",
                "review/artwork_series/composition_src"):
        (work / sub).mkdir(parents=True, exist_ok=True)

    defs = _piece_defs()
    pieces = {}
    for d in defs:
        entry = _piece_spec(d, dpi)
        pieces[d["key"] + "R"] = entry
        # The L side reuses the same template geometry; the original code maps
        # it onto the mirrored side of the shell (see groupmap.fields).
        pieces[d["key"] + "L"] = dict(entry, code=d["key"] + "L", source=d["key"] + "L")
    boards = _board_specs(defs, pieces)
    spec = {"dpi": int(dpi), "pad": PAD, "unit": "mm", "pieces": pieces, "boards": boards}
    (work / "atlas_specs.json").write_text(json.dumps(spec, ensure_ascii=False, separators=(",", ":")),
                                           encoding="utf-8")

    grids = []
    for d in defs:
        key = d["key"]
        grids.append(_write_grid(work, d, pieces[key + "R"], pieces))
        _write_template_mask(work, d, pieces[key + "R"])
    # Examples/production_extras.py replaces the procedural masters with the
    # ones produced by the original composition scripts, so it skips this step.
    masters = _write_masters(work) if write_masters else {}
    previews = _write_previews(work)
    textures = _write_textures(work, pieces)

    pairs = {k: sorted(g["key"] for g in grids if g["key"].startswith(k)) for k in ("H", "V")}
    blendable = {k: [g["key"] for g in grids if g["key"].startswith(k) and g["in_seam_band"]]
                 for k in ("H", "V")}
    manifest = {
        "generator": "examples/production/atlas_fixture.py",
        "note": "neutral procedural fixture; not private artwork, geometry or data",
        "workspace": str(work),
        "dpi": int(dpi),
        "pad": PAD,
        "unit": "mm",
        "band_mm": BAND_MM,
        "piece_counts": {"H": 12, "V": 8, "total": 40},
        "image_counts": {"H": 24, "V": 16, "total": 40},
        "boards": {k: {"title": v["title"], "wh": v["wh"], "slots": len(v["slots"])}
                   for k, v in boards.items()},
        "pieces_px": {k: pieces[k]["px"] for k in pieces},
        "grids": grids,
        "seam_expected_blended_pairs": blendable,
        "seam_expected_unchanged_pairs": {k: [p for p in pairs[k] if p not in blendable[k]]
                                          for k in ("H", "V")},
        "masters": masters,
        "textures": textures,
        "designs": list(DESIGNS),
        "previews": previews,
        "files_written": int(len(list(work.rglob("*")))),
    }
    (work / "fixture_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main(argv=None):
    ap = argparse.ArgumentParser(description="Generate the neutral atlas fixture workspace.")
    ap.add_argument("--work", default=None, help="target workspace (default: a new temp directory)")
    ap.add_argument("--dpi", type=int, default=DPI)
    args = ap.parse_args(argv)
    work = Path(args.work).resolve() if args.work else Path(tempfile.mkdtemp(prefix="helmet_atlas_fixture_"))
    manifest = build_workspace(work, dpi=args.dpi)
    print(f"fixture ready: {work}")
    print(f"  pieces: {manifest['piece_counts']['total']} ({manifest['image_counts']['total']} images)")
    print(f"  masters: {len(manifest['masters'])}, previews: {len(manifest['previews'])}, dpi: {manifest['dpi']}")
    print(f"  seam-adjacent pairs: H {manifest['seam_expected_blended_pairs']['H']}, "
          f"V {manifest['seam_expected_blended_pairs']['V']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
