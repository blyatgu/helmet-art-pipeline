# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Runs on the neutral fixture via examples/production_extras.py (HELMET_WORKSPACE=<root>; HELMET_ATLAS_DIR=<shell>).
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""Original compositing recipes for the asymmetric left/right master pairs.

The original per-design creative notes are private and have been replaced by
generic technical comments.  Coordinates, masks and blend parameters are kept.
Set ``HELMET_WORKSPACE`` to the private workspace before use.
"""
from 融合母图 import *
import shutil, json

old = w
w = old.parent / "composition_src"
w.mkdir(exist_ok=True)


def savepic(n, a):
    im = Image.fromarray(rgb(a))
    im.save(w / f"{n}.png", compress_level=2)
    im.resize((625, 500)).save(w / f"{n}.jpg", quality=94)


def make2():
    a = pic(324)[83:895]
    h = warp(a, 0, -2, 1.06)
    f = pic(322)[60:931]
    r, g, b = f.astype("f").transpose(2, 0, 1)
    m = poly(f, [36, 208, 91, 177, 163, 168, 200, 144, 214, 147, 215, 173, 291, 159, 355, 128, 399, 130, 433, 145, 442, 161, 417, 181, 387, 196, 351, 217, 262, 236, 195, 251, 151, 270, 72, 247])
    m *= sat((np.maximum(r, g) - b + 45) / 60)
    h = put(h, f, m, 25, -31, .43)
    # tone down the upper-right highlight and blend the secondary layer downward.
    h = h * .88 + np.array([0, 2, 8])
    capsule = pic(325)[120:880]
    h = mix(h, warp(capsule, 315, 184, .42), sat((X - 282) / 18) * sat((Y - 170) / 42))
    h = mix(h, warp(pic(316)[96:876], -15, 190, 1.14), sat((Y - 298) / 38) * .55)
    savepic("hl2", h)
    savepic("vl2", warp(pic(323)[130:890], -36, -45, 1.26))


def make3():
    a = pic(336)[:843]
    r = warp(a, 0, 4, 1.015)
    # keep left-side depth and title area clear of the foreground layer.
    face = pic(335)
    m = poly(face, [0, 1, 405, 0, 445, 71, 492, 161, 499, 234, 472, 284, 451, 318, 395, 327, 355, 367, 317, 384, 263, 391, 224, 372, 179, 364, 138, 342, 116, 328, 78, 334, 43, 326, 0, 310])
    f = warp(face, 19, -56, .67)
    ma = warp(m, 19, -48, .67, mask=True)
    ma *= sat((202 - Y) / 24)
    # colour grade toward the cool dusk palette while keeping warm highlights.
    cool = r * .77 + np.array([0, 0, 24])
    h = mix(cool, f, ma)
    bridge = pic(333)[136:2510, 128:2860]
    h = mix(h, warp(bridge, 0, -23, 1.02), sat((Y - 325) / 42) * .86)
    savepic("hl3", h)
    savepic("vl3", mix(warp(bridge, -25, -130, 1.25), warp(face, -50, -80, 1.15), sat((260 - X) / 100) * .50))


def make4():
    a = pic(352)
    h = warp(a, 0, -59, 1.07)
    # replace the masked region with the distant shoreline layer.
    sea = warp(pic(341), 76, -38, 1.02) * .87 + np.array([33, 39, 21])
    h = mix(h, sea, sat((X - 282) / 74) * sat((286 - Y) / 77))
    h = h * .88 + np.array([10, 20, 29])
    h = mix(h, warp(pic(343), -8, 42, 1.05) * .82 + [22, 38, 25], sat((Y - 304) / 33))
    # reuse the same source layer on the other side as foreground, without duplicating the right-side subject.
    flower = pic(310)
    r, g, b = flower.astype("f").transpose(2, 0, 1)
    m = poly(flower, [0, 216, 105, 169, 199, 210, 222, 284, 213, 324, 252, 379, 226, 423, 0, 440]) * sat((208 - g) / 24)
    h = put(h, flower, m, 558, 147, .80, flip=True)
    # reuse the same layer as a soft transition inside the background area.
    h = put(h, flower, poly(flower, [0, 175, 95, 155, 162, 169, 198, 202, 178, 250, 0, 260]), -38, 5, .44)
    # lower-left foreground detail anchors the composition.
    reef = pic(341)
    h = mix(h, warp(reef, 200, 266, .42), sat((Y - 298) / 18) * sat((366 - X) / 90))
    savepic("hl4", h)
    savepic("vl4", mix(warp(pic(343), 0, -56, 1.04), warp(flower, -25, -348, 1.86), sat((X - 180) / 75) * .73))


def make5():
    # right master: keep the base composition and blend one foreground layer.
    right = np.array(Image.open(old / "h5.png")).astype("f")
    f = pic(315)[:724]
    r, g, b = f.astype("f").transpose(2, 0, 1)
    m = poly(f, [91, 180, 98, 143, 120, 141, 162, 147, 171, 155, 198, 154, 205, 144, 246, 147, 271, 155, 293, 174, 308, 184, 300, 204, 276, 216, 251, 226, 234, 225, 224, 238, 189, 229, 171, 216, 149, 223, 141, 211, 144, 193, 119, 184])
    m *= sat((r + g - b - 20) / 45)
    right = put(right, f, m, 67, -13, .34)
    right = right * .90 + np.array([0, 2, 8])
    savepic("hr5", right)
    # left master: background layer, secondary layers, then a hard-edge overlay.
    orb = pic(313)[20:958]
    h = warp(orb, -18, -88, 1.02)
    earth = pic(314)[128:850]
    h = mix(h, warp(earth, 16, 204, 1.05), sat((Y - 276) / 38))
    # extend the dark background into the upper blank area; keep the base layer's brushwork.
    stars = pic(337)
    h = mix(h, warp(stars, -8, -100, 1.06) * .70, sat((75 - Y) / 55) * sat((210 - X) / 85))
    h = put(h, f, m, 9, 11, .46)
    # enlarge the foreground layer over the centre; the remaining layers sit beneath it.
    worker = pic(313)[90:850]
    wm = poly(worker, [130, 0, 420, 0, 485, 120, 470, 245, 418, 350, 335, 428, 250, 410, 166, 310, 110, 175])
    h = put(h, worker, wm, 24, 35, .58)
    h = h * .94 + np.array([0, 0, 4])
    savepic("hl5", h)
    # visor master keeps the same asymmetry using one source layer per side.
    cass = pic(330)[:812]
    savepic("vr5", warp(cass, 8, -5, 1.00))
    v = warp(stars, -3, -67, 1.12)
    v = put(v, f, poly(f, [60, 78, 210, 78, 210, 120, 192, 130, 164, 128, 153, 94, 57, 94, 65, 70, 385, 100, 400, 125, 372, 144, 360, 125, 350, 93, 350, 75, 370, 66, 385, 100, 390, 240, 370, 286, 310, 283, 298, 268, 324, 252, 390, 240, 100, 180, 145, 130, 260, 125, 325, 170, 310, 225, 180, 241, 90, 205]), 75, -10, .64)
    savepic("vl5", v)


for i in sys.argv[1:]:
    for p in "hv":
        shutil.copyfile(old / f"{p}{i}.png", w / f"{p}r{i}.png")
        if i == "1":
            shutil.copyfile(old / f"{p}{i}.png", w / f"{p}l{i}.png")
    if i != "1":
        {2: make2, 3: make3, 4: make4, 5: make5}[int(i)]()
