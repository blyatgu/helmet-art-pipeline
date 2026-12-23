"""C1-continuous mirror blending across a helmet's centre seam.

The original project maps two independent artworks onto the left and right halves
of a helmet shell.  A hard colour/content break appears at the seam (``x = 0``).
This module keeps the blend in *real-world millimetres* rather than working in a
2D image-paint band: for every texel of a right-side piece the caller supplies its
3D ``x`` coordinate (mm from the centreline).  On the right half ``x`` is
non-negative: texels with ``0 <= x <= band_mm`` are blended, everything with
``x >= band_mm`` stays byte-for-byte unchanged.  As in the production reference,
``x <= 0`` is clamped to zero and therefore receives ``w = 0.5``; callers should
pass non-negative right-side coordinates (the left piece is handled by mirroring
its own coordinates, not by negative ``x`` values).

Formula for the right-side piece (``R``) and the mirrored left-side piece
(``mirror(L)``), with ``t = clip(x / band_mm, 0, 1)``::

    w(x) = 0.5 * (1 - (3t^2 - 2t^3))
    R'   = (1 - w) * R + w * mirror(L)
    L'   = mirror((1 - w) * mirror(L) + w * R)

At ``x = 0`` both sides converge to the same average and the first derivative is
zero, so the seam is continuous and smooth in 3D space.  Texels with ``x >= band``
have ``w = 0``.  As in the production implementation, ``x`` is clamped at zero for
negative values, which gives ``w = 0.5`` there; pass only right-half coordinates
for a right-side texture.

This is a pure array API.  It does not depend on the proprietary helmet mesh or
UV atlas used by the original project.
"""

from __future__ import annotations

from typing import Any

import numpy as np

BAND_MM = 20.0


def seam_weight(x_mm: np.ndarray | float, band_mm: float = BAND_MM) -> np.ndarray:
    """Return the blend weight in ``[0, 0.5]`` for seam distance ``x_mm``.

    ``x_mm`` is measured on the right-hand side from the centre seam.  Values
    ``<= 0`` receive ``0.5``; values ``>= band_mm`` receive ``0``.
    """

    if band_mm <= 0:
        raise ValueError("band_mm must be positive")
    x = np.asarray(x_mm, dtype=np.float32)
    t = np.clip(x / float(band_mm), 0.0, 1.0)
    return (0.5 * (1.0 - (3.0 * t * t - 2.0 * t * t * t))).astype(np.float32)


def _as_xmap(x_right_mm: Any, shape: tuple[int, int]) -> np.ndarray:
    """Broadcast a scalar / per-column vector / full map to ``shape``."""

    x = np.asarray(x_right_mm, dtype=np.float32)
    if x.ndim == 0:
        return np.full(shape, float(x), dtype=np.float32)
    if x.ndim == 1:
        if x.shape[0] != shape[1]:
            raise ValueError(
                f"1-D x map must have one value per column ({shape[1]}), got {x.shape[0]}"
            )
        return np.broadcast_to(x[None, :], shape).astype(np.float32, copy=True)
    if x.shape != shape:
        try:
            return np.broadcast_to(x, shape).astype(np.float32, copy=True)
        except ValueError as exc:  # pragma: no cover - error path
            raise ValueError(
                f"x_right_mm with shape {x.shape} does not broadcast to texture shape {shape}"
            ) from exc
    return x


def blend_pair(
    right: np.ndarray,
    left: np.ndarray,
    x_right_mm: np.ndarray | float,
    band_mm: float = BAND_MM,
) -> tuple[np.ndarray, np.ndarray, bool]:
    """Blend one right/left texture pair across the seam.

    Parameters
    ----------
    right, left:
        ``(H, W)``, ``(H, W, C)`` uint8 or float arrays.  Both must have the same
        shape.  Multi-channel input is blended channel-by-channel (including alpha),
        exactly like the production RGBA textures.
    x_right_mm:
        Real-world distance of each right-texture texel from the seam, in mm.  A
        scalar, a 1-D per-column vector, or a full ``(H, W)`` map is accepted.
    band_mm:
        Half-width of the blend band.  Defaults to the production value of 20 mm.

    Returns
    -------
    right_out, left_out, changed
        New arrays (same dtype as the inputs) and whether either output differs.
        Inputs are never modified.  If every right texel is outside the band, the
        inputs are returned as copies with ``changed=False``.
    """

    r = np.asarray(right)
    l = np.asarray(left)
    if not np.isfinite(band_mm) or float(band_mm) <= 0:
        raise ValueError("band_mm must be a positive finite number")
    if r.shape != l.shape:
        raise ValueError(f"right/left shape mismatch: {r.shape} != {l.shape}")
    if r.ndim not in (2, 3):
        raise ValueError(f"expected 2-D or 3-D textures, got shape {r.shape}")
    if not (np.issubdtype(r.dtype, np.integer) or np.issubdtype(r.dtype, np.floating)):
        raise TypeError(f"unsupported dtype: {r.dtype}")
    if r.size == 0:
        return r.copy(), l.copy(), False
    h, w = r.shape[:2]
    xmap = _as_xmap(x_right_mm, (h, w))
    if not np.all(np.isfinite(xmap)):
        raise ValueError("x_right_mm must contain only finite values")
    if float(np.nanmin(xmap)) >= band_mm:
        return r.copy(), l.copy(), False

    wgt = seam_weight(xmap, band_mm)
    if r.ndim == 3:
        wgt = wgt[..., None]

    l_mirror = l[:, ::-1, ...]
    rf = r.astype(np.float32)
    lf = l.astype(np.float32)
    lm = l_mirror.astype(np.float32)

    r_new = rf + wgt * (lm - rf)
    lm_new = lm + wgt * (rf - lm)
    # Left-side piece lives back in its own (unmirrored) layout.
    l_new = lm_new[:, ::-1, ...]

    if np.issubdtype(r.dtype, np.integer):
        info = np.iinfo(r.dtype)
        out_r = np.clip(r_new + 0.5, info.min, info.max).astype(r.dtype)
        out_l = np.clip(l_new + 0.5, info.min, info.max).astype(l.dtype)
    else:
        out_r = r_new.astype(r.dtype)
        out_l = l_new.astype(l.dtype)
    changed = bool(not np.array_equal(out_r, r) or not np.array_equal(out_l, l))
    return out_r, out_l, changed
