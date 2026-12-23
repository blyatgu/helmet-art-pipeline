# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Runs on the neutral fixture via examples/production_extras.py (HELMET_WORKSPACE=<root>; HELMET_ATLAS_DIR=<shell>).
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""Original preview renderer for composite masters; writes preview JPGs only."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_ATLAS = HERE.parent / "atlas"
if str(_ATLAS) not in sys.path:
    sys.path.insert(0, str(_ATLAS))

import numpy as np
import previewmap as pm
from PIL import Image, ImageDraw, ImageFont, ImageOps
from groupmap import Layout, Painter, opposite
from export import pieces

WS = Path(os.environ.get("HELMET_WORKSPACE", Path(__file__).resolve().parents[3]))
CASE_ROOT = WS / "artwork_data" / "custom_art" / "shell_atlas" / "review"
CASE = CASE_ROOT / "artwork_series"
w = CASE / "merge_workshop"


def render(h, v):
    art = {}
    for prefix, im in zip("HV", [h, v]):
        keys = [k for k in pieces if k.startswith(prefix) and k.endswith("R")]
        paint = Painter(Layout(keys, mode="auto"), im)
        for k in keys:
            a = paint.render(k, tuple(int(x * .27) for x in pieces[k]["px"])).convert("RGBA")
            art[k] = np.array(a)
            art[opposite(k)] = art[k][:, ::-1].copy()
    return art


def view(art, m):
    b, d = pm.viewfiles(m)
    o = b.copy()
    for k, t in d.items():
        pm._paint(o, b, t, art[k])
    return Image.fromarray(o)


if __name__ == "__main__":
    for i in sys.argv[1:]:
        if i == "0":
            h = Image.new("RGB", (2000, 1600))
            d = ImageDraw.Draw(h)
            for y in range(0, 400, 25):
                for x in range(0, 500, 25):
                    d.rectangle((4 * x, 4 * y, 4 * x + 99, 4 * y + 99), (50 + x // 3, 50 + y // 3, 100 + 80 * ((x + y) // 25 % 2)))
                    d.multiline_text((4 * x + 15, 4 * y + 10), f"{x}\n{y}", font=pm._font(34))
            v = h
        else:
            h, v = [Image.open(w / f"{p}{i}.png") for p in "hv"]
        art = render(h, v)
        for m in "RBV":
            a = view(art, m)
            a.save(w / f"{m}{i}.jpg", quality=95)
            if i == "0":
                a.resize((800, 705)).save(w / f"{m}g.jpg", quality=94)
        a = Image.new("RGB", (1600, 540), "#f4f2ef")
        for j, t in enumerate([h, *[Image.open(w / f"{m}{i}.jpg").crop((110, 65, 1070, 965)) for m in "RB"]]):
            t.thumbnail((530, 530))
            a.paste(t, (j * 533, (540 - t.height) // 2))
        a.save(w / f"t{i}.jpg", quality=94)
