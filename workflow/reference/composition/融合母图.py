# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Runs on the neutral fixture via examples/production_extras.py (HELMET_WORKSPACE=<root>; HELMET_ATLAS_DIR=<shell>).
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""Original composite-master builder (2000x1600 working grid).

Reads private source artwork from ``<HELMET_WORKSPACE>/artwork_data/custom_art/shell_atlas/source_art``
and/or the legacy workspace root, then writes per-design right/left masters into the
private ``merge_workshop`` folder.  Numeric source ids and layout parameters are kept
from the original production script; set ``HELMET_WORKSPACE`` to your private
workspace and adapt the ``legacy_design_*`` lookup names when reusing it.
"""
from pathlib import Path
import os
import cv2 as c, numpy as np, sys
from PIL import Image

WS = Path(os.environ.get("HELMET_WORKSPACE", Path(__file__).resolve().parents[3]))
LEGACY_ROOT = WS / "artwork_data" / "custom_art" / "shell_atlas" / "review"
CASE = LEGACY_ROOT / "artwork_series"
w = CASE / "merge_workshop"
S = 4
Y, X = np.mgrid[:400 * S, :500 * S].astype("f") / S


def sat(x):
    return np.clip(x, 0, 1)


def rgb(x):
    return np.clip(x, 0, 255).astype("uint8")


def pic(n):
    if isinstance(n, int):
        f = next((WS / "artwork_data" / "custom_art" / "shell_atlas" / "source_art").glob(f"*/*_{n}_*"))
    else:
        pattern = os.environ.get("HELMET_LEGACY_ART_GLOB", "legacy_design_*{name}.png")
        f = next(LEGACY_ROOT.glob(pattern.format(name=n)))
    a = np.array(Image.open(f).convert("RGB"))
    if a.shape[0] == 2400 and a.shape[1] == 1080:
        a = a[710:1690]
    return a


def warp(a, x=0, y=0, z=1, r=0, flip=False, width=500, mask=False):
    t = c.getRotationMatrix2D((0, 0), r, z * S * width / a.shape[1])
    if flip:
        t[:, 0] *= -1
    t[:, 2] = [x * S, y * S]
    return c.warpAffine(a, t, (500 * S, 400 * S), flags=c.INTER_CUBIC,
                        borderMode=c.BORDER_CONSTANT if mask else c.BORDER_REFLECT_101).astype("f")


def poly(a, pts, b=.55, width=500):
    m = np.zeros(a.shape[:2], "uint8")
    q = a.shape[1] / width
    c.fillPoly(m, [np.rint(np.reshape(pts, (-1, 2)) * q).astype("i4")], 255, lineType=c.LINE_AA)
    return blur(m.astype("f") / 255, b * q)


def blur(a, b):
    return c.GaussianBlur(a, (0, 0), b)


def mix(a, b, m):
    return a + (b - a) * sat(m)[:, :, None]


def put(a, im, m, *args, **kw):
    return mix(a, warp(im, *args, **kw), warp(m, *args, mask=True, **kw))


def save(i, a, v):
    for p, b in zip("hv", [a, v]):
        im = Image.fromarray(rgb(b))
        im.save(w / f"{p}{i}.png", compress_level=2)
        im.resize((625, 500)).save(w / f"{p}{i}.jpg", quality=94)


def one():
    # design_01: single master mirrored left/right; lower foreground band blended in.
    a = pic("主壳单侧母图5比4")
    h = warp(a)
    f = pic("完整构图稿")
    flowers = warp(f, -30, -5, .84, width=750)
    h = mix(h, flowers, sat((Y - 306 + 12 * np.sin(X / 45)) / 9))
    j = pic(331)
    r, g, b = j.astype("f").transpose(2, 0, 1)
    m = sat((b - r + 83) / 60)
    j = mix(np.zeros_like(j, dtype="f") + [12, 43, 55], np.array([255, 243, 197]), sat((g - 50) / 175))
    h = put(h, j, m * sat((370 - np.indices(m.shape)[0] / 2.16) / 90), 183, -1, .15)
    h = mix(h, warp(a), sat((Y - 108) / 26) * sat((212 - Y) / 12))
    h = c.remap(h, (X + 46 * sat((195 - Y) / 70) * np.exp(-((X - 280) / 125) ** 2)).astype("f") * S,
                Y * S, c.INTER_CUBIC, borderMode=c.BORDER_REFLECT)
    v = warp(f, -260, -504, 1.4, width=750)
    v = mix(v, warp(f, -120, -103, 1.93, width=750), sat((145 - Y + .21 * X) / 8))
    save(1, h, v)


def two():
    # design_02: independent left/right masters; foreground mask built from several regions.
    a = pic(321)[73:867]
    sky = warp(a, 0, 0, 1.02)
    f = pic(320)[92:887]
    r, g, b = f.astype("f").transpose(2, 0, 1)
    m = poly(f, [0, 195, 21, 201, 29, 169, 30, 146, 43, 128, 41, 112, 77, 106, 87, 110, 88, 146, 102, 155, 103, 197, 116, 181, 116, 166, 152, 166, 158, 191, 165, 223, 190, 215, 206, 173, 214, 143, 222, 122, 230, 113, 232, 86, 248, 77, 283, 109, 311, 126, 324, 179, 357, 217, 415, 201, 456, 169, 456, 205, 500, 194, 500, 390, 0, 390])
    m = np.maximum(m * sat((np.maximum(r, g) - 18) / 13), poly(f, [0, 200, 87, 225, 136, 233, 167, 229, 188, 224, 209, 202, 273, 180, 338, 221, 368, 237, 456, 211, 500, 204, 500, 390, 0, 390]))
    m = np.maximum(m, poly(f, [22, 199, 34, 156, 55, 137, 52, 116, 78, 114, 87, 149, 100, 162, 97, 208, 123, 191, 122, 176, 145, 174, 156, 203, 151, 253, 35, 249]))
    m = np.maximum(m, poly(f, [195, 226, 222, 169, 235, 99, 260, 120, 277, 134, 284, 165, 303, 157, 323, 200, 327, 227]))
    xx = (X - 85) / .88
    yy = (Y - 78) / .88
    xx = (xx * 2.16).astype("f")
    yy = (yy * 2.16).astype("f")
    ext = c.remap(f, ((85 - X) * 2.05).astype("f"),
                  ((Y - 78 + np.maximum(0, 85 - X) * .61) * 2.16 / .88).astype("f"),
                  c.INTER_CUBIC, borderMode=c.BORDER_REFLECT)
    h = mix(sky, ext, sat((Y - 254 + .32 * (85 - X) + 2 * np.sin(X / 6)) / 1.7) * sat((88 - X) / 2))
    h = mix(h, c.remap(f, xx, yy, c.INTER_CUBIC), c.remap(m, xx, yy, c.INTER_LINEAR))
    h = mix(h, warp(f[520:795, 285:630], 0, 209, .48),
            sat((Y - 235 - .41 * X + 3 * np.sin(X / 9)) / 2) * sat((113 - X) / 38))
    v = warp(a, -8, -92, 1.1)
    save(2, h, v)


def three():
    # design_03: wide background crop plus foreground layer; visor uses a shifted crop.
    bg = pic(333)[136:2510, 128:2860]
    h = warp(bg, 0, -21, 1.02)
    a = pic(309)
    r, g, b = a.astype("f").transpose(2, 0, 1)
    m = poly(a, [46, 370, 63, 349, 67, 327, 73, 319, 72, 312, 86, 276, 104, 254, 129, 238, 147, 221, 148, 211, 164, 211, 176, 207, 191, 202, 200, 194, 216, 198, 211, 177, 202, 178, 197, 155, 208, 141, 232, 117, 255, 107, 279, 104, 310, 112, 340, 132, 361, 159, 367, 174, 368, 192, 362, 211, 344, 237, 331, 243, 324, 256, 314, 270, 312, 287, 305, 289, 278, 264, 279, 285, 289, 310, 285, 328, 278, 335, 302, 393, 46, 393])
    disk = warp(a, 19, -38, .64)
    h = mix(h, disk, sat((140 - np.hypot(X - 181, Y - 110)) / 9) * sat((222 - Y) / 85) * .84)
    h = put(h, a, m, 19, -38, .64)
    h = mix(h, warp(bg, 0, -21, 1.02), sat((Y - 141) / 78))
    v = warp(bg, -8, -124, 1.3)
    v = mix(v, warp(a, -55, -86, 1.48), sat((110 - Y + .19 * X) / 78) * .74)
    save(3, h, v)


def four():
    # design_04: background plate, foreground layer and two local inpaint repairs.
    a = pic(310)
    b = pic(351)
    sea = pic(342)
    h = warp(sea[600:1700, 990:2030], 0, -237, 1.01)
    h = mix(h, warp(pic(341), 0, -67, 1.1) * .84 + [44, 62, 60], sat((Y - 42) / 80))
    h = mix(h, np.array([251, 231, 207]), .32 + 0 * X)
    t = poly(b, [103, 380, 157, 364, 190, 311, 179, 297, 181, 245, 196, 242, 198, 230, 213, 229, 216, 248, 235, 242, 232, 137, 239, 126, 238, 114, 249, 104, 260, 114, 263, 136, 271, 143, 266, 152, 268, 290, 313, 308, 322, 344, 395, 385, 300, 391, 170, 393])
    r, g, bl = b.astype("f").transpose(2, 0, 1)
    t *= sat((g - r + 83) / 32)
    t *= sat((383 - np.indices(t.shape)[0] / 6) / 27)
    t *= poly(b, [175, 45, 274, 43, 299, 307, 317, 349, 318, 366, 280, 377, 165, 382, 168, 299])
    h = put(h, b, t, 192, 32, .26)
    r, g, bl = a.astype("f").transpose(2, 0, 1)
    m = poly(a, [220, 368, 226, 327, 231, 302, 237, 283, 243, 278, 240, 267, 247, 242, 254, 232, 259, 232, 270, 244, 282, 234, 287, 240, 291, 273, 287, 284, 292, 279, 307, 274, 298, 258, 302, 240, 310, 224, 325, 220, 339, 224, 345, 235, 351, 257, 340, 272, 365, 283, 366, 306, 361, 320, 376, 354, 402, 373, 404, 423, 301, 450, 174, 444])
    m = np.maximum(m, poly(a, [0, 350, 192, 370, 233, 399, 331, 405, 397, 379, 411, 362, 444, 358, 470, 349, 500, 360, 500, 471, 0, 471]))
    m = np.maximum(m, poly(a, [0, 216, 106, 169, 203, 220, 227, 326, 226, 362, 272, 386, 261, 428, 0, 470]) * sat((205 - g) / 25))
    q = a.copy()
    q[1786:1900, 1742:2004] = c.inpaint(q[1786:1900, 1742:2004], (bl[1786:1900, 1742:2004] - r[1786:1900, 1742:2004] > 32).astype("uint8"), 5, c.INPAINT_TELEA)
    q = c.inpaint(q, ((bl - r > 23) & (np.indices(r.shape)[0] > 1786) & (np.indices(r.shape)[0] < 1900) & (np.indices(r.shape)[1] > 1740) & (np.indices(r.shape)[1] < 2004)).astype("uint8"), 8, c.INPAINT_TELEA)
    xx = (X + 41) / .78
    yy = (Y + 66) / .78
    xx -= np.maximum(0, xx - 389) * .655
    yy -= np.maximum(0, yy - 419) * .28
    h = mix(h, c.remap(q, (xx * 6).astype("f"), (yy * 6).astype("f"), c.INTER_CUBIC),
            c.remap(m, (xx * 6).astype("f"), (yy * 6).astype("f"), c.INTER_LINEAR))
    h = mix(h, warp(pic(341)[830:1590, :], 0, 278, 1.22) * .94 + [18, 34, 27],
            sat((Y - 292 + X * .012 + 5 * np.sin(X / 37)) / 11))
    h = put(h, a, poly(a, [0, 186, 137, 179, 211, 242, 222, 309, 191, 336, 0, 370]) * sat((205 - g) / 25),
            547, 134, .76, flip=True)
    v = warp(a, 5, -435, 2.34)
    v = mix(v, warp(pic(341), -100, -180, 1.45), sat((X - 320) / 90))
    save(4, h, v)


def five():
    # design_05: left master uses two source layers plus a hard-edge put(); the
    # final `put(h, a, m, 24, 57, .43)` below is the step that caused the r2
    # regression when its mask still contained large dark/duplicated areas.
    f = pic(311)[81:895]
    s = pic(337)
    a = pic(312)
    h = warp(f, 0, 20, 1.04)
    h = mix(h, warp(s, 0, 0, 1) * .5, sat((20 - Y) / 4))
    h = mix(h, warp(f, 90, 0, 1), sat((27 - np.hypot(X - 200, Y - 84)) / 6))
    h = c.remap(h, (X + np.minimum(1, X / 238) * 43 - np.maximum(X - 325, 0) * .18).astype("f") * S,
                Y * S, c.INTER_CUBIC, borderMode=c.BORDER_REFLECT)
    star = warp(s, -10, -110, 1.06)
    h += np.maximum(star - 28, 0) * sat((200 - Y) / 82)[:, :, None] * .45
    m = poly(a, [100, 349, 100, 331, 120, 305, 160, 285, 187, 263, 225, 245, 245, 222, 256, 201, 276, 193, 285, 133, 293, 99, 306, 93, 323, 99, 332, 80, 348, 69, 371, 68, 391, 71, 398, 83, 396, 101, 386, 120, 375, 127, 401, 151, 419, 167, 453, 184, 468, 181, 494, 184, 490, 198, 463, 206, 437, 204, 396, 193, 373, 184, 354, 213, 357, 231, 343, 253, 342, 282, 333, 290, 312, 314, 278, 339, 252, 342, 203, 363, 196, 356, 202, 343, 220, 326, 254, 311, 275, 292, 282, 266, 247, 282, 207, 301, 167, 312, 106, 350])
    h = put(h, a, m, 24, 57, .43)
    h = mix(h, warp(f, -23, 32, .7), sat((17 - np.hypot(X - 111, Y - 75)) / 4))
    v = warp(s, -5, -70, 1.08)
    v = mix(v, warp(f, -86, -125, 1.55), sat((Y - 85 + .27 * X) / 48))
    save(5, h, v)


if __name__ == "__main__":
    for i in sys.argv[1:]:
        [one, two, three, four, five][int(i) - 1]()
