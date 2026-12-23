# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Runs on the neutral fixture via examples/production_extras.py (HELMET_WORKSPACE=<root>; HELMET_ATLAS_DIR=<shell>).
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""Original asymmetric-mapping view renderer; reads private masters and writes preview JPGs."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_ATLAS = HERE.parent / "atlas"
if str(_ATLAS) not in sys.path:
    sys.path.insert(0, str(_ATLAS))

from 融合预览 import *
from groupmap import fields
import cv2 as cv
from 融合母图 import pic

work = w.parent / "composition_src"


def base_color(i, g, xyz):
    x, y, z = xyz.transpose(2, 0, 1)
    u = (x * .0021 + y * .0018 + .5)
    v = (-z * .0023 + .50 + y * .0005)
    if i == 2:
        source = pic(337).astype("f") * .48
        low = pic(323)[200:720].astype("f") * .35 + [1, 4, 8]
        t = np.clip((35 - z) / 60, 0, 1)[..., None] if g == "H" else np.zeros_like(z[..., None])
        return cv.remap(source, (u * source.shape[1]).astype("f"), (v * source.shape[0]).astype("f"), cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT_101) * (1 - t) + cv.remap(low, (u * low.shape[1]).astype("f"), (v * low.shape[0]).astype("f"), cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT_101) * t
    if i == 3:
        source = pic(333)[180:2480, 140:2820].astype("f")
        v = np.clip((112 - z) / 210, 0, .98)
        return cv.remap(source, (u * source.shape[1]).astype("f"), (v * source.shape[0]).astype("f"), cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT_101) * [.86, .83, 1]
    if i == 4:
        source = pic(342).astype("f")
        v = np.clip((120 - z) / 210, 0, .99)
        return cv.remap(source, (u * source.shape[1]).astype("f"), (v * source.shape[0]).astype("f"), cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT_101) * [.86, .94, 1] + [28, 31, 13]
    source = pic(337).astype("f") * .58 + [0, 0, 1]
    t = np.clip((-z - 20) / 125, 0, .86) if g == "H" else np.zeros_like(z)
    earth = pic(314)[128:850].astype("f") * .52
    return cv.remap(source, (u * source.shape[1]).astype("f"), (v * source.shape[0]).astype("f"), cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT_101) * (1 - t[..., None]) + cv.remap(earth, (u * earth.shape[1]).astype("f"), (v * earth.shape[0]).astype("f"), cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT_101) * t[..., None]


def render_asym(i, scale=.27, save=None):
    art = {}
    parts_by = {}
    for g in "HV":
        keys = [k for k in pieces if k.startswith(g) and k.endswith("R")]
        layout = Layout(keys, mode="auto")
        for side in "rl":
            im = Image.open(work / f"{g.lower()}{side}{i}.png").convert("RGB")
            painter = Painter(layout, im)
            for k in keys:
                sz = tuple(max(2, round(x * scale)) for x in pieces[k]["px"])
                a = painter.render(k, sz)
                key = k if side == "r" else opposite(k)
                if side == "l":
                    a = ImageOps.mirror(a)
                if i != 1:
                    xyz = cv.resize(fields(key)[0], sz, interpolation=cv.INTER_LINEAR)
                    weight = np.clip((abs(xyz[:, :, 0]) - 6) / 25, 0, 1)
                    weight = weight * weight * (3 - 2 * weight)
                    a = Image.fromarray(np.clip(np.asarray(a) * weight[..., None] + base_color(i, g, xyz) * (1 - weight[..., None]), 0, 255).astype("u1"))
                if save:
                    d = save / ("主壳" if g == "H" else "帽檐") / "原色分片"
                    d.mkdir(parents=True, exist_ok=True)
                    a.save(d / (key + ".png"), dpi=(600, 600), compress_level=2)
                art[key] = np.asarray(a.convert("RGBA"))
    return art


def main():
    for j in sys.argv[1:]:
        i = int(j)
        art = render_asym(i)
        for m in "RLEBV":
            view(art, m).save(work / f"{m}{i}.jpg", quality=96, subsampling=0)
        a = Image.new("RGB", (1660, 510), "#f5f3ed")
        for j, m in enumerate("RLBV"):
            im = Image.open(work / f"{m}{i}.jpg").crop((65, 35, 1115, 990))
            im.thumbnail((415, 465))
            a.paste(im, (j * 415, (510 - im.height) // 2))
        a.save(work / f"t{i}.jpg", quality=95)


if __name__ == "__main__":
    main()
