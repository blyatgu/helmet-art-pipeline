"""Stage 2/3 — neutral panel atlas, cutlines, print proof sheets and seam blending.

The private project's helmet UV atlas, real panel outlines, DXF/SVG cut data and
600 dpi print templates are proprietary and are not redistributed.  This module
is the runnable neutral fixture for the same stage boundary:

* each design's right/left masters are cropped to half-shell textures
  (``960x1536``): left half in its own orientation with the seam at its right
  edge, right half with the seam at its left edge;
* lateral position maps linearly to ``0..80 mm`` from the seam (4 px/mm);
* main shell ``H``: 12 panels per side (3 cols x 4 rows) = 24;
  visor ``V``: 8 panels per side (2 cols x 4 rows) = 16 -> 40 panels/design;
* real-space C1 seam blending is applied across the paired pieces for designs
  02+ (01 is mirrored and skipped), using ±20 mm; pixels outside the band and
  pieces not touching the seam remain byte-identical;
* every panel gets an RGB piece, a rounded RGBA transparent piece, an SVG and
  DXF cutline, and both sides are packed into 1:1 mm proof-sheet PDFs.

The geometry is deliberately a *neutral 2D fixture*: rectangular panel grids,
not a claim about a real helmet's surfaces.  The original UV/print scripts are
under ``workflow/reference/atlas/`` for auditability and are reference-only.
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.units import mm as MM
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as pdf_canvas

from .seam import BAND_MM, blend_pair

HALF_W, HALF_H = 960, 1536
H_COLS, H_ROWS = 3, 4          # 12 per side -> 24
V_COLS, V_ROWS = 2, 4          # 8 per side -> 16
PX_PER_MM = 4.0
SPAN_MM = (HALF_W - 1) / PX_PER_MM  # 239.75/4 = 59.9375? replaced below
# Lateral span from seam to outer edge covered by a half texture.  With 4 px/mm
# and 960 px the physical half-width is 240 mm; the seam band is 20 mm of it.
SPAN_MM = (HALF_W - 1) / PX_PER_MM  # 239.75 mm
BAND_MM = 20.0
PANEL_DPI = int(round(PX_PER_MM * 25.4))
INSET_PX = 4
RADIUS_PX = 18
PROOF_GAP_MM = 4.0
PROOF_MARGIN_MM = 12.0


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _rgb(arr: np.ndarray) -> Image.Image:
    return Image.fromarray(np.ascontiguousarray(arr, dtype=np.uint8), "RGB")


def _font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def half_textures(left_master: np.ndarray, right_master: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return ``(L_own, R)`` half-shell textures, both ``HALF_W x HALF_H``.

    ``L_own`` uses the left master's left half as-is (seam at its right column);
    ``R`` uses the right master's right half (seam at its left column).
    """

    lm = np.asarray(left_master)
    rm = np.asarray(right_master)
    if lm.ndim != 3 or rm.ndim != 3 or lm.shape[2] != 3 or rm.shape[2] != 3:
        raise ValueError("left/right masters must be HxWx3 RGB")
    if lm.shape != rm.shape:
        raise ValueError(f"left/right master shape mismatch: {lm.shape} != {rm.shape}")
    w = lm.shape[1]
    l_own = cv2.resize(np.ascontiguousarray(lm[:, : w // 2]), (HALF_W, HALF_H), interpolation=cv2.INTER_AREA)
    r_phys = cv2.resize(np.ascontiguousarray(rm[:, w // 2 :]), (HALF_W, HALF_H), interpolation=cv2.INTER_AREA)
    return l_own, r_phys


def lateral_x_mm() -> np.ndarray:
    """Physical x (mm from the seam) for each column of a half texture."""

    return (np.arange(HALF_W, dtype=np.float32) / float(HALF_W - 1) * SPAN_MM).astype(np.float32)


def _rounded_rect_points(w: int, h: int, inset: int = INSET_PX, radius: int = RADIUS_PX, steps: int = 6) -> list[tuple[float, float]]:
    """Clockwise rounded-rectangle outline in pixel coordinates."""

    x0, y0, x1, y1 = inset, inset, w - inset - 1, h - inset - 1
    r = min(radius, (x1 - x0) / 2.0, (y1 - y0) / 2.0)
    pts: list[tuple[float, float]] = []
    for cx, cy, start in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(steps + 1):
            a = math.radians(start + 90.0 * i / steps)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _piece_mask(w: int, h: int) -> np.ndarray:
    ss = 4
    im = Image.new("L", (w * ss, h * ss), 0)
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = INSET_PX * ss, INSET_PX * ss, (w - INSET_PX) * ss - 1, (h - INSET_PX) * ss - 1
    d.rounded_rectangle((x0, y0, x1, y1), radius=RADIUS_PX * ss, fill=255)
    return np.asarray(im.resize((w, h), Image.Resampling.LANCZOS))


def _svg_cutline(path: Path, name: str, pts: list[tuple[float, float]], w: int, h: int) -> None:
    wm, hm = w / PX_PER_MM, h / PX_PER_MM
    q = [(x / PX_PER_MM, y / PX_PER_MM) for x, y in pts]
    d = "M" + " L".join(f"{x:.3f},{y:.3f}" for x, y in q) + " Z"
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" version="1.1" width="{wm:.3f}mm" height="{hm:.3f}mm" '
        f'viewBox="0 0 {wm:.3f} {hm:.3f}">\n'
        f"<title>{name} cutline - neutral fixture (4 px/mm)</title>\n"
        '<g id="CutContour" fill="none" stroke="#ff00a0" stroke-width="0.25" stroke-linejoin="round">\n'
        f'<path id="{name}" d="{d}"/>\n</g>\n</svg>\n'
    )
    path.write_text(svg, encoding="utf-8")


def _dxf_cutline(path: Path, name: str, pts: list[tuple[float, float]], w: int, h: int) -> None:
    hm = h / PX_PER_MM
    q = [(x / PX_PER_MM, hm - y / PX_PER_MM) for x, y in pts]
    lines = [
        "0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1015",
        "9", "$INSUNITS", "70", "4", "9", "$MEASUREMENT", "70", "1",
        "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES",
        "0", "LWPOLYLINE", "100", "AcDbEntity", "8", "CUT", "100", "AcDbPolyline",
        "90", str(len(q)), "70", "1",
    ]
    for x, y in q:
        lines += ["10", f"{x:.4f}", "20", f"{y:.4f}"]
    lines += ["0", "ENDSEC", "0", "EOF", ""]
    path.write_text("\n".join(lines), encoding="ascii")


def _split_halves(
    l_own: np.ndarray,
    r_phys: np.ndarray,
    l_after: np.ndarray,
    r_after: np.ndarray,
    group: str,
    cols: int,
    rows: int,
    x_mm: np.ndarray,
    out_root: Path,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Split left/right halves into named pieces and write raw/transparent/cut files."""

    name_prefix = {"H": "H", "V": "V"}[group]
    cell_w, cell_h = HALF_W // cols, HALF_H // rows
    mask = _piece_mask(cell_w, cell_h)
    pts = _rounded_rect_points(cell_w, cell_h)
    changed_names: list[str] = []
    pieces: list[dict[str, Any]] = []
    for side, key in (("R", "R"), ("L", "L")):
        for r in range(rows):
            for j in range(cols):
                k = r * cols + j + 1
                name = f"{name_prefix}{k:02d}{side}"
                if side == "R":
                    raw_before = r_phys[r * cell_h : (r + 1) * cell_h, j * cell_w : (j + 1) * cell_w]
                    raw = r_after[r * cell_h : (r + 1) * cell_h, j * cell_w : (j + 1) * cell_w]
                else:
                    c0 = (cols - 1 - j) * cell_w
                    raw_before = l_own[r * cell_h : (r + 1) * cell_h, c0 : c0 + cell_w]
                    raw = l_after[r * cell_h : (r + 1) * cell_h, c0 : c0 + cell_w]
                raw = np.ascontiguousarray(raw, dtype=np.uint8)
                raw_p = out_root / "pieces" / group / f"{name}.png"
                raw_p.parent.mkdir(parents=True, exist_ok=True)
                _rgb(raw).save(raw_p, compress_level=6, dpi=(PANEL_DPI, PANEL_DPI))

                rgba = np.dstack([raw, mask])
                rgba_p = out_root / "transparent" / group / f"{name}.png"
                rgba_p.parent.mkdir(parents=True, exist_ok=True)
                Image.fromarray(rgba, "RGBA").save(rgba_p, compress_level=6, optimize=True, dpi=(PANEL_DPI, PANEL_DPI))

                cut_dir = out_root / "cutlines" / group
                cut_dir.mkdir(parents=True, exist_ok=True)
                _svg_cutline(cut_dir / f"{name}.svg", name, pts, cell_w, cell_h)
                _dxf_cutline(cut_dir / f"{name}.dxf", name, pts, cell_w, cell_h)

                xr = (float(x_mm[j * cell_w]), float(x_mm[(j + 1) * cell_w - 1]))
                changed = not np.array_equal(raw, raw_before)
                if changed:
                    changed_names.append(name)
                pieces.append(
                    {
                        "name": name,
                        "side": side,
                        "group": group,
                        "row": r,
                        "col_from_seam": j,
                        "physical_x_mm": [round(xr[0], 3), round(xr[1], 3)],
                        "size_px": [cell_w, cell_h],
                        "size_mm": [round(cell_w / PX_PER_MM, 3), round(cell_h / PX_PER_MM, 3)],
                        "raw": raw_p.relative_to(out_root).as_posix(),
                        "transparent": rgba_p.relative_to(out_root).as_posix(),
                        "cut_svg": (cut_dir / f"{name}.svg").relative_to(out_root).as_posix(),
                        "cut_dxf": (cut_dir / f"{name}.dxf").relative_to(out_root).as_posix(),
                        "changed_by_seam": changed,
                        "sha256": _sha256(raw_p),
                    }
                )
    return pieces, changed_names


def _proof_sheet_pdf(pieces: list[dict[str, Any]], out_root: Path, out_path: Path, group: str, cols_on_page: int, title: str) -> None:
    """Place raw pieces 1:1 in mm on a custom proof page with vector cutlines."""

    if not pieces:
        return
    w_mm, h_mm = pieces[0]["size_mm"]
    rows_on_page = math.ceil(len(pieces) / cols_on_page)
    page_w = PROOF_MARGIN_MM * 2 + cols_on_page * w_mm + (cols_on_page - 1) * PROOF_GAP_MM
    page_h = PROOF_MARGIN_MM * 2 + rows_on_page * h_mm + (rows_on_page - 1) * PROOF_GAP_MM + 10.0
    out_path.parent.mkdir(parents=True, exist_ok=True)
    c = pdf_canvas.Canvas(str(out_path), pagesize=(page_w * MM, page_h * MM))
    c.setTitle(title)
    c.setAuthor("Helmet Art Pipeline (neutral fixture)")
    c.setSubject("Neutral proof sheet, 4 px/mm fixture; not real helmet geometry")
    c.setFillColorRGB(0.10, 0.16, 0.18)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(PROOF_MARGIN_MM * MM, (page_h - 8.0) * MM, title)
    cell_w, cell_h = pieces[0]["size_px"]
    pts_mm = [(x / PX_PER_MM, y / PX_PER_MM) for x, y in _rounded_rect_points(cell_w, cell_h)]
    for idx, p in enumerate(pieces):
        r, col = divmod(idx, cols_on_page)
        x = PROOF_MARGIN_MM + col * (w_mm + PROOF_GAP_MM)
        y_top = page_h - 12.0 - r * (h_mm + PROOF_GAP_MM)
        y = y_top - h_mm
        with Image.open(out_root / p["raw"]) as im:
            c.drawImage(ImageReader(im.convert("RGB")), x * MM, y * MM, width=w_mm * MM, height=h_mm * MM)
        c.setStrokeColorRGB(0.95, 0.05, 0.45)
        c.setLineWidth(0.3)
        path = c.beginPath()
        for k, (px, py) in enumerate(pts_mm):
            dx, dy = x + px, y + (h_mm - py)
            if k == 0:
                path.moveTo(dx * MM, dy * MM)
            else:
                path.lineTo(dx * MM, dy * MM)
        path.close()
        c.drawPath(path, stroke=1, fill=0)
        c.setFillColorRGB(0.25, 0.33, 0.35)
        c.setFont("Helvetica", 5.5)
        c.drawString(x * MM, (y - 3.2) * MM, f"{p['name']}  {w_mm:.0f}x{h_mm:.0f} mm  x={p['physical_x_mm'][0]:.1f}-{p['physical_x_mm'][1]:.1f} mm")
    c.showPage()
    c.save()


def _overview(designs: list[dict[str, Any]], out_dir: Path) -> Path:
    """Comparison sheet: before/after seam unwrap per design."""

    tw, th, gap, margin = 760, 608, 18, 22
    title_h, label_h = 48, 28
    width = margin * 2 + tw * 2 + gap
    height = title_h + len(designs) * (label_h + th + gap) + 20
    sheet = Image.new("RGB", (width, height), "#142a32")
    d = ImageDraw.Draw(sheet)
    f_t, f_l = _font(25), _font(17)
    d.text((margin, 12), "Stage 2/3 - neutral atlas seam: before (hard) vs after (C1 band 20 mm), unwrap L | R", font=f_t, fill="#f4efe4")
    for row, rec in enumerate(designs):
        y = title_h + row * (label_h + th + gap)
        d.text((margin, y + 2), f'{rec["id"]} {rec["name"]} - seam "{rec["seam"]["status"]}" - changed pairs: {", ".join(rec["seam"]["changed_pair_bases"]) or "none"}', font=f_l, fill="#a8d8cf")
        for col, key in enumerate(("unwrap_before", "unwrap_after")):
            with Image.open(out_dir / rec["id"] / rec[key]) as im:
                t = im.convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
            x = margin + col * (tw + gap)
            sheet.paste(t, (x, y + label_h))
            d.rectangle((x, y + label_h, x + tw - 1, y + label_h + th - 1), outline="#31545d", width=1)
    out = out_dir / "atlas_overview.jpg"
    sheet.save(out, "JPEG", quality=91, subsampling=1, optimize=True)
    return out


def build_atlas(
    artworks: list[dict[str, Any]],
    masters_dir: str | Path,
    out_dir: str | Path,
    *,
    band_mm: float = BAND_MM,
    write_pdfs: bool = True,
) -> dict[str, Any]:
    """Build panels, cutlines, proof PDFs and seam QA for every design."""

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    masters = json.loads((Path(masters_dir) / "masters.json").read_text(encoding="utf-8"))
    by_id = {d["id"]: d for d in artworks}
    x_mm = lateral_x_mm()
    x_full = np.broadcast_to(x_mm[None, :], (HALF_H, HALF_W)).astype(np.float32)
    records: list[dict[str, Any]] = []
    for mrec in masters["designs"]:
        sid = mrec["id"]
        art = by_id.get(sid)
        if art is None:
            raise KeyError(f"no artwork metadata for {sid}")
        design_out = out / sid
        if design_out.exists():
            shutil.rmtree(design_out)
        design_out.mkdir(parents=True)
        left = np.asarray(Image.open(Path(masters_dir) / mrec["left"]).convert("RGB"))
        right = np.asarray(Image.open(Path(masters_dir) / mrec["right"]).convert("RGB"))
        l_own, r_phys = half_textures(left, right)
        seam_enabled = mrec["left_kind"] != "mirror"
        if seam_enabled:
            r_after, l_after, changed = blend_pair(r_phys, l_own, x_full, band_mm)
        else:
            r_after, l_after, changed = r_phys.copy(), l_own.copy(), False
        before = np.concatenate([l_own, r_phys], axis=1)
        after = np.concatenate([l_after, r_after], axis=1)
        _rgb(before).save(design_out / "unwrap_before.png", compress_level=6)
        _rgb(after).save(design_out / "unwrap_after.png", compress_level=6, optimize=True)
        _rgb(before).save(design_out / "unwrap_before.jpg", quality=93, subsampling=0)
        _rgb(after).save(design_out / "unwrap_after.jpg", quality=93, subsampling=0)
        seam_before = np.abs(l_own[:, -1].astype(np.int16) - r_phys[:, 0].astype(np.int16))
        seam_after = np.abs(l_after[:, -1].astype(np.int16) - r_after[:, 0].astype(np.int16))
        out_band_cols = x_mm > band_mm
        r_changed_outside = int(np.any(r_after != r_phys, axis=2)[:, out_band_cols].sum())
        # Physical distance for L own column c is x_mm[W-1-c].
        l_out_mask = np.zeros((HALF_H, HALF_W), dtype=bool)
        l_out_mask[:, ::-1] = out_band_cols[None, :]
        l_changed_outside = int(np.any(l_after != l_own, axis=2)[l_out_mask].sum())
        if l_changed_outside or r_changed_outside:
            raise RuntimeError(f"{sid}: seam blend changed pixels outside band: L={l_changed_outside}, R={r_changed_outside}")

        h_pieces, h_changed = _split_halves(l_own, r_phys, l_after, r_after, "H", H_COLS, H_ROWS, x_mm, design_out)
        v_pieces, v_changed = _split_halves(l_own, r_phys, l_after, r_after, "V", V_COLS, V_ROWS, x_mm, design_out)
        if write_pdfs:
            _proof_sheet_pdf(h_pieces, design_out, design_out / "proof_H.pdf", "H", 6,
                             f"{sid} {art['name']} - H proof (24 panels) - neutral fixture 4 px/mm")
            _proof_sheet_pdf(v_pieces, design_out, design_out / "proof_V.pdf", "V", 4,
                             f"{sid} {art['name']} - V proof (16 panels) - neutral fixture 4 px/mm")

        # Same control-point helper for both groups; use the first piece's pixel size.
        cutline_ok = all((design_out / p["cut_svg"]).is_file() and (design_out / p["cut_dxf"]).is_file() for p in h_pieces + v_pieces)
        if not cutline_ok:
            raise RuntimeError(f"{sid}: cutline outputs missing")
        changed_bases = sorted({c[:-1] for c in h_changed + v_changed})
        rec = {
            "id": sid,
            "name": art["name"],
            "masters": mrec,
            "seam": {
                "enabled": seam_enabled,
                "status": "blended_c1" if seam_enabled else "skipped_mirrored",
                "band_mm": band_mm,
                "span_mm": round(SPAN_MM, 4),
                "px_per_mm": PX_PER_MM,
                "seam_abs_diff_before": {"mean": round(float(seam_before.mean()), 3), "max": int(seam_before.max())},
                "seam_abs_diff_after": {"mean": round(float(seam_after.mean()), 3), "max": int(seam_after.max())},
                "changed": bool(changed),
                "changed_pair_bases": changed_bases,
                "changed_piece_count": len(h_changed) + len(v_changed),
                "left_pixels_changed_outside_band": l_changed_outside,
                "right_pixels_changed_outside_band": r_changed_outside,
            },
            "counts": {"H": len(h_pieces), "V": len(v_pieces), "total": len(h_pieces) + len(v_pieces),
                       "H_each_side": H_COLS * H_ROWS, "V_each_side": V_COLS * V_ROWS},
            "unwrap_before": "unwrap_before.jpg",
            "unwrap_after": "unwrap_after.jpg",
            "unwrap_before_png": "unwrap_before.png",
            "unwrap_after_png": "unwrap_after.png",
            "proof_H": "proof_H.pdf" if write_pdfs else None,
            "proof_V": "proof_V.pdf" if write_pdfs else None,
            "pieces": h_pieces + v_pieces,
        }
        (design_out / "atlas.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        records.append(rec)
        print(
            f"[atlas] {sid} {art['name']}: H 24 + V 16, seam={rec['seam']['status']} "
            f"changed_pieces={rec['seam']['changed_piece_count']}, seam max {rec['seam']['seam_abs_diff_before']['max']} -> {rec['seam']['seam_abs_diff_after']['max']}",
            flush=True,
        )
    _overview(records, out)
    manifest = {
        "schema": "helmet-atlas/1",
        "fixture": "neutral 2D half-shell panels; not real helmet UV/geometry; 4 px/mm; 80 mm lateral span",
        "designs": records,
    }
    (out / "atlas.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return manifest
