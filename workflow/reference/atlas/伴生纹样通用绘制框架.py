# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, parameterised and renamed: drawing framework only; original visual recipe externalised to private HELMET_PATTERN_SPEC_JSON.
# This public copy contains generic drawing primitives and a data-driven op
# interpreter.  It contains no original palette values, coordinates, pattern
# recipes or output names; styles, palettes, ops and output names are read from
# the private JSON spec.  Part of Helmet Art Pipeline; licensed under MITNC-1.0.
"""Data-driven companion-pattern drawing framework (reference-only).

The archived production script hard-coded five visual recipes (palettes,
control points and drawing steps).  In this public copy only the reusable
framework is published: drawing primitives, a small op interpreter and the
save/CLI plumbing.  Every style, palette, drawing op and output name comes from
a JSON file referenced by ``HELMET_PATTERN_SPEC_JSON`` (or ``--spec``).  For an
out-of-the-box run with no explicit spec, the framework uses the public neutral
example ``examples/neutral_pattern_spec.json`` (fresh slate-grey geometry, not
the archived recipe).  No original visual recipe is built in; an explicitly
invalid/missing spec exits with a clear ``SystemExit`` and writes nothing.

Usage::

    python 伴生纹样通用绘制框架.py --output-dir /tmp/pattern_out
    HELMET_PATTERN_SPEC_JSON=/private/pattern_spec.json \
        python 伴生纹样通用绘制框架.py --output-dir /tmp/pattern_out
    python 伴生纹样通用绘制框架.py --spec examples/neutral_pattern_spec.json \
        --output-dir /tmp/pattern_out --only neutral_demo

``--output-dir`` defaults to ``$HELMET_PATTERN_OUTPUT_DIR`` if set, otherwise
``$HELMET_WORKSPACE/review/pattern_output`` when ``HELMET_WORKSPACE`` is set;
with neither set it writes to the gitignored ``<repo>/examples/out/pattern_output``.
Each style's relative output name comes from its ``output`` field in the spec.

Spec schema (``helmet-pattern-spec/1``)
--------------------------------------
Top level::

    {
      "schema": "helmet-pattern-spec/1",
      "canvas": {
        "width": 120, "height": 90, "scale": 2,
        "dpi": [96, 96], "resample": "LANCZOS", "optimize": true
      },
      "styles": [
        {
          "id": "example_style",
          "output": "example_style/pattern.png",
          "background": "paper",
          "palette": {"paper": "#f4f4f2", "ink": "#334155", "accent": [203, 213, 225]},
          "ops": [ ... ]
        }
      ]
    }

* ``width``/``height`` are the final (design) pixel size, ``scale`` multiplies
  design units while drawing on the work canvas (``width*scale`` by
  ``height*scale``); the finished image is resized back to ``width`` x
  ``height`` using ``resample`` (a Pillow ``Image.Resampling`` name) and saved
  as PNG with ``dpi`` and ``optimize``.  Every canvas field is required; no
  dimensions or DPI values are baked into this module.
* A colour is either a palette key (e.g. ``"ink"``), a literal ``"#rrggbb"``
  string, an ``[r, g, b]`` list or ``null`` (for ``fill``/``outline``).  A
  palette value may be a hex string or an ``[r, g, b]`` list.
* ``background`` names the background colour (palette key or literal).
* ``output`` is a relative path under the output directory; parent folders are
  created as needed.

Supported ops (all coordinates are design units; all colours are resolved
through the style palette)::

    {"op": "polygon", "points": [[x, y], ...], "fill": "ink",
     "outline": null, "width": 1}
    {"op": "ellipse", "box": [x0, y0, x1, y1], "fill": "ink",
     "outline": null, "width": 1}
    {"op": "line", "points": [[x, y], ...], "fill": "ink",
     "width": 2, "joint": "curve"}
    {"op": "curve", "p0": [x, y], "p1": [x, y], "p2": [x, y], "p3": [x, y],
     "fill": "ink", "width": 4, "n": 100}          # cubic Bezier sampled n+1 pts
    {"op": "star", "x": x, "y": y, "r": r, "fill": "ink"}
    {"op": "flower", "x": x, "y": y, "r": r, "petal": "accent",
     "center": "ink", "rot": 0}                     # 8 petals, rot in radians
    {"op": "arc", "box": [x0, y0, x1, y1], "start": 180, "end": 360,
     "fill": "ink", "width": 1}                     # Pillow arc, degrees
    {"op": "texture", "seed": 7, "colors": ["accent", "ink"], "count": 120,
     "margin": 6, "density": 0.5, "radii": [0.8, 1.2]}   # sparse random dots

Optional fields shown with their defaults: ``polygon.outline`` (null),
``polygon.width`` (1), ``ellipse.outline`` (null), ``ellipse.width`` (1),
``line.width`` (2), ``line.joint`` ("curve"), ``curve.width`` (4),
``curve.n`` (100), ``flower.rot`` (0).

``texture`` draws ``count`` candidate positions uniformly in
``[margin, width-margin] x [margin, height-margin]`` from a deduplicated RNG
stream seeded with ``seed``; but only ``density`` of them survive, each drawn as
a small ellipse with radius chosen from ``radii`` and colour from
``colors``.  The order of random calls and their parameters (count, margin,
density, radii, colours) all come from the spec.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw

SCHEMA = "helmet-pattern-spec/1"
SUPPORTED_OPS = {"polygon", "ellipse", "line", "curve", "star", "flower", "arc", "texture"}


class PatternSpecError(ValueError):
    """Raised when a private pattern spec is missing, malformed or unsupported."""


# ---------------------------------------------------------------------------
# Generic drawing primitives (design units -> work pixels via explicit scale)
# ---------------------------------------------------------------------------
def P(x, y, scale=1.0):
    """Scale a design-space point to work pixels."""
    return (round(x * scale), round(y * scale))


def make_bg(width, height, scale=1.0, color="#ffffff"):
    """Create the RGB work canvas (width*scale x height*scale)."""
    return Image.new("RGB", (round(width * scale), round(height * scale)), color)


def poly(d, pts, fill, outline=None, width=1, scale=1.0):
    """Draw a polygon; outline/width are only forwarded when outline is given."""
    pixels = [P(point[0], point[1], scale) for point in pts]
    if outline is None:
        d.polygon(pixels, fill=fill)
    else:
        d.polygon(pixels, fill=fill, outline=outline, width=max(1, round(width * scale)))


def ellipse(d, box, fill, outline=None, width=1, scale=1.0):
    """Draw an ellipse/box with the same rounding rules used by the primitives."""
    d.ellipse(tuple(round(v * scale) for v in box), fill=fill, outline=outline,
              width=round(width * scale))


def line(d, pts, fill, width=2, joint="curve", scale=1.0):
    """Draw a polyline using scaled points and stroke width."""
    d.line([P(point[0], point[1], scale) for point in pts], fill=fill,
           width=max(1, round(width * scale)), joint=joint)


def curve(d, p0, p1, p2, p3, fill, width=4, n=100, scale=1.0):
    """Cubic Bezier from four control points, sampled at n+1 points, then drawn."""
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    line(d, pts, fill, width=width, scale=scale)


def star(d, x, y, r, color, scale=1.0):
    """Draw a simple four-arm star with a small centre dot."""
    line(d, [(x - r, y), (x + r, y)], color, 1.5, scale=scale)
    line(d, [(x, y - r), (x, y + r)], color, 1.5, scale=scale)
    ellipse(d, (x - 2, y - 2, x + 2, y + 2), color, scale=scale)


def flower(d, x, y, r, petal, center, rot=0, scale=1.0):
    """Draw an 8-petal flower built from ellipses."""
    for i in range(8):
        a = rot + i * math.tau / 8
        cx = x + math.cos(a) * r * .62
        cy = y + math.sin(a) * r * .62
        ellipse(d, (cx - r * .27, cy - r * .48, cx + r * .27, cy + r * .48), petal, scale=scale)
    ellipse(d, (x - r * .2, y - r * .2, x + r * .2, y + r * .2), center, scale=scale)


def arc(d, box, start, end, fill, width=1, scale=1.0):
    """Draw a Pillow arc in design coordinates (angles in degrees)."""
    d.arc(tuple(round(v * scale) for v in box), start, end, fill=fill, width=round(width * scale))


def texture(image, seed, colors, count, margin, density, radii, width, height, scale=1.0):
    """Scatter small deterministic dots; all sampling parameters come from the caller."""
    random.seed(seed)
    d = ImageDraw.Draw(image)
    for _ in range(count):
        x = random.uniform(margin, width - margin)
        y = random.uniform(margin, height - margin)
        if random.random() < density:
            r = random.choice(radii)
            c = random.choice(colors)
            ellipse(d, (x - r, y - r, x + r, y + r), c, scale=scale)


# ---------------------------------------------------------------------------
# Spec loading, colour resolution and op interpretation
# ---------------------------------------------------------------------------
def _rgb(value):
    if isinstance(value, (list, tuple)) and len(value) == 3:
        return tuple(int(v) for v in value)
    return value


def resolve_color(value, palette):
    """Resolve a palette key, hex string, RGB list or None into a Pillow colour."""
    if value is None:
        return None
    if isinstance(value, str):
        if value in palette:
            return _rgb(palette[value])
        if value.startswith("#"):
            return value
        raise PatternSpecError(f"unknown colour variable {value!r}; define it in the style palette")
    if isinstance(value, (list, tuple)) and len(value) == 3:
        return tuple(int(v) for v in value)
    raise PatternSpecError(f"invalid colour value {value!r}")


def _num(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PatternSpecError(f"{label} must be a number")
    return value


def _seq(value, label, length=None):
    if not isinstance(value, (list, tuple)):
        raise PatternSpecError(f"{label} must be a list")
    if length is not None and len(value) != length:
        raise PatternSpecError(f"{label} must have length {length}")
    return value


def _point(value, label):
    seq = _seq(value, label, 2)
    return [_num(seq[0], label + "[0]"), _num(seq[1], label + "[1]")]


def _box(value, label):
    seq = _seq(value, label, 4)
    return [_num(v, label + f"[{i}]") for i, v in enumerate(seq)]


def validate_op(op, palette, index):
    label = f"ops[{index}]"
    if not isinstance(op, dict):
        raise PatternSpecError(f"{label} must be an object")
    kind = op.get("op")
    if kind not in SUPPORTED_OPS:
        raise PatternSpecError(f"{label}: unsupported op {kind!r}; supported: {sorted(SUPPORTED_OPS)}")
    if kind == "polygon":
        points = _seq(op.get("points"), label + ".points")
        if len(points) < 3:
            raise PatternSpecError(label + ".points needs at least 3 points")
        for i, point in enumerate(points):
            _point(point, label + f".points[{i}]")
        resolve_color(op.get("fill"), palette)
        if op.get("outline") is not None:
            resolve_color(op.get("outline"), palette)
        _num(op.get("width", 1), label + ".width")
    elif kind == "ellipse":
        _box(op.get("box"), label + ".box")
        resolve_color(op.get("fill"), palette)
        if op.get("outline") is not None:
            resolve_color(op.get("outline"), palette)
        _num(op.get("width", 1), label + ".width")
    elif kind == "line":
        points = _seq(op.get("points"), label + ".points")
        if len(points) < 2:
            raise PatternSpecError(label + ".points needs at least 2 points")
        for i, point in enumerate(points):
            _point(point, label + f".points[{i}]")
        resolve_color(op.get("fill"), palette)
        _num(op.get("width", 2), label + ".width")
    elif kind == "curve":
        for name in ("p0", "p1", "p2", "p3"):
            _point(op.get(name), label + "." + name)
        resolve_color(op.get("fill"), palette)
        _num(op.get("width", 4), label + ".width")
        if not isinstance(op.get("n", 100), int) or isinstance(op.get("n", 100), bool) or op.get("n", 100) < 1:
            raise PatternSpecError(label + ".n must be a positive integer")
    elif kind == "star":
        for name in ("x", "y", "r"):
            _num(op.get(name), label + "." + name)
        resolve_color(op.get("fill"), palette)
    elif kind == "flower":
        for name in ("x", "y", "r"):
            _num(op.get(name), label + "." + name)
        resolve_color(op.get("petal"), palette)
        resolve_color(op.get("center"), palette)
        _num(op.get("rot", 0), label + ".rot")
    elif kind == "arc":
        _box(op.get("box"), label + ".box")
        _num(op.get("start"), label + ".start")
        _num(op.get("end"), label + ".end")
        resolve_color(op.get("fill"), palette)
        _num(op.get("width", 1), label + ".width")
    elif kind == "texture":
        if not isinstance(op.get("seed"), int) or isinstance(op.get("seed"), bool):
            raise PatternSpecError(label + ".seed must be an integer")
        colors = _seq(op.get("colors"), label + ".colors")
        if not colors:
            raise PatternSpecError(label + ".colors must not be empty")
        for i, color in enumerate(colors):
            resolve_color(color, palette)
        if not isinstance(op.get("count"), int) or isinstance(op.get("count"), bool) or op.get("count") < 1:
            raise PatternSpecError(label + ".count must be a positive integer")
        _num(op.get("margin"), label + ".margin")
        density = _num(op.get("density"), label + ".density")
        if not 0 <= density <= 1:
            raise PatternSpecError(label + ".density must be between 0 and 1")
        radii = _seq(op.get("radii"), label + ".radii")
        if not radii:
            raise PatternSpecError(label + ".radii must not be empty")
        for i, radius in enumerate(radii):
            if _num(radius, label + f".radii[{i}]") < 0:
                raise PatternSpecError(label + ".radii entries must be non-negative")


def validate_spec(spec):
    if not isinstance(spec, dict):
        raise PatternSpecError("spec root must be a JSON object")
    if spec.get("schema") != SCHEMA:
        raise PatternSpecError(f"spec.schema must be {SCHEMA!r}")
    canvas = spec.get("canvas")
    if not isinstance(canvas, dict):
        raise PatternSpecError("spec.canvas must be an object")
    for key in ("width", "height", "scale"):
        if _num(canvas.get(key), "canvas." + key) <= 0:
            raise PatternSpecError("canvas." + key + " must be positive")
    dpi = _seq(canvas.get("dpi"), "canvas.dpi", 2)
    for i, value in enumerate(dpi):
        if _num(value, f"canvas.dpi[{i}]") <= 0:
            raise PatternSpecError("canvas.dpi entries must be positive")
    resample = canvas.get("resample", "LANCZOS")
    if not isinstance(resample, str) or not hasattr(Image.Resampling, resample):
        raise PatternSpecError(f"canvas.resample {resample!r} is not a Pillow Image.Resampling name")
    if not isinstance(canvas.get("optimize", True), bool):
        raise PatternSpecError("canvas.optimize must be a boolean")
    styles = spec.get("styles")
    if not isinstance(styles, list) or not styles:
        raise PatternSpecError("spec.styles must be a non-empty list")
    seen = set()
    for si, style in enumerate(styles):
        label = f"styles[{si}]"
        if not isinstance(style, dict):
            raise PatternSpecError(label + " must be an object")
        sid = style.get("id")
        if not isinstance(sid, str) or not sid:
            raise PatternSpecError(label + ".id must be a non-empty string")
        if sid in seen:
            raise PatternSpecError(f"duplicate style id {sid!r}")
        seen.add(sid)
        output = style.get("output")
        if not isinstance(output, str) or not output or Path(output).is_absolute() or ".." in Path(output).parts:
            raise PatternSpecError(label + ".output must be a relative path inside the output directory")
        palette = style.get("palette")
        if not isinstance(palette, dict):
            raise PatternSpecError(label + ".palette must be an object")
        for pkey, pval in palette.items():
            if isinstance(pval, str) and pval.startswith("#"):
                continue
            if isinstance(pval, (list, tuple)) and len(pval) == 3 and all(isinstance(v, int) and not isinstance(v, bool) for v in pval):
                continue
            raise PatternSpecError(f"{label}.palette[{pkey!r}] must be a #hex string or an [r,g,b] list")
        resolve_color(style.get("background"), palette)
        ops = style.get("ops")
        if not isinstance(ops, list) or not ops:
            raise PatternSpecError(label + ".ops must be a non-empty list")
        for oi, op in enumerate(ops):
            validate_op(op, palette, oi)


def load_spec(path_text):
    if not str(path_text).strip():
        raise PatternSpecError("HELMET_PATTERN_SPEC_JSON is not set; no default style is embedded in this framework")
    path = Path(path_text)
    if not path.is_file():
        raise PatternSpecError(f"pattern spec file not found: {path}")
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PatternSpecError(f"cannot parse pattern spec {path}: {exc}") from exc
    validate_spec(spec)
    return spec


def default_neutral_spec():
    """Repository-shipped public neutral demo spec (never the archived recipe)."""
    return Path(__file__).resolve().parents[3] / "examples" / "neutral_pattern_spec.json"


def apply_op(d, image, op, palette, canvas, scale):
    """Execute one validated op on the Pillow image/draw pair."""
    kind = op["op"]
    color = lambda value: resolve_color(value, palette)  # noqa: E731
    if kind == "polygon":
        poly(d, op["points"], color(op.get("fill")), outline=color(op.get("outline")),
             width=op.get("width", 1), scale=scale)
    elif kind == "ellipse":
        ellipse(d, op["box"], color(op.get("fill")), outline=color(op.get("outline")),
                width=op.get("width", 1), scale=scale)
    elif kind == "line":
        line(d, op["points"], color(op.get("fill")), width=op.get("width", 2),
             joint=op.get("joint", "curve"), scale=scale)
    elif kind == "curve":
        curve(d, op["p0"], op["p1"], op["p2"], op["p3"], color(op.get("fill")),
              width=op.get("width", 4), n=op.get("n", 100), scale=scale)
    elif kind == "star":
        star(d, op["x"], op["y"], op["r"], color(op.get("fill")), scale=scale)
    elif kind == "flower":
        flower(d, op["x"], op["y"], op["r"], color(op.get("petal")), color(op.get("center")),
               rot=op.get("rot", 0), scale=scale)
    elif kind == "arc":
        arc(d, op["box"], op["start"], op["end"], color(op.get("fill")),
            width=op.get("width", 1), scale=scale)
    elif kind == "texture":
        colors = [color(c) for c in op["colors"]]
        texture(image, op["seed"], colors, count=op["count"], margin=op["margin"],
                density=op["density"], radii=op["radii"], width=canvas["width"],
                height=canvas["height"], scale=scale)
    else:  # validated earlier; defensive only
        raise PatternSpecError(f"unsupported op {kind!r}")


def render_style(style, canvas, scale):
    """Compose one style on a fresh work canvas and return the resized image."""
    palette = style["palette"]
    bg = make_bg(canvas["width"], canvas["height"], scale, resolve_color(style["background"], palette))
    d = ImageDraw.Draw(bg)
    for op in style["ops"]:
        apply_op(d, bg, op, palette, canvas, scale)
    resample = getattr(Image.Resampling, canvas.get("resample", "LANCZOS"))
    return bg.resize((round(canvas["width"]), round(canvas["height"])), resample)


def save_image(image, path, dpi, optimize=True):
    """Save a rendered image as PNG with explicit DPI and optimization."""
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG", dpi=tuple(dpi), optimize=bool(optimize))


def render_all(spec, output_dir, only=None):
    """Render every selected style in spec order; return the written paths."""
    canvas = spec["canvas"]
    scale = canvas["scale"]
    styles = spec["styles"]
    if only:
        wanted = list(only)
        known = {style["id"] for style in styles}
        missing = [sid for sid in wanted if sid not in known]
        if missing:
            raise PatternSpecError(f"unknown style id(s) for --only: {missing}; available: {sorted(known)}")
        styles = [style for style in styles if style["id"] in set(wanted)]
    output_root = Path(output_dir)
    written = []
    for style in styles:
        image = render_style(style, canvas, scale)
        target = output_root / style["output"]
        save_image(image, target, canvas["dpi"], canvas.get("optimize", True))
        print(target)
        written.append(target)
    return written


def default_output_dir():
    explicit = os.environ.get("HELMET_PATTERN_OUTPUT_DIR")
    if explicit:
        return Path(explicit)
    workspace = os.environ.get("HELMET_WORKSPACE")
    if workspace:
        return Path(workspace) / "review" / "pattern_output"
    return Path(__file__).resolve().parents[3] / "examples" / "out" / "pattern_output"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Data-driven companion-pattern drawing framework")
    parser.add_argument("--spec", default=os.environ.get("HELMET_PATTERN_SPEC_JSON", ""),
                        help="pattern spec JSON; private spec via $HELMET_PATTERN_SPEC_JSON/--spec, otherwise the public neutral example is used")
    parser.add_argument("--output-dir", default="",
                        help="output root (default: $HELMET_PATTERN_OUTPUT_DIR, $HELMET_WORKSPACE/review/pattern_output, or <repo>/examples/out/pattern_output)")
    parser.add_argument("--only", nargs="*", default=None, help="render only these style ids")
    args = parser.parse_args(argv)
    try:
        spec_path = str(args.spec).strip()
        if not spec_path:
            neutral = default_neutral_spec()
            if not neutral.is_file():
                raise PatternSpecError(
                    "no spec supplied and the public neutral example is missing; pass --spec or "
                    "HELMET_PATTERN_SPEC_JSON pointing to a JSON spec using schema "
                    f"{SCHEMA} (see module docstring)."
                )
            spec_path = str(neutral)
            print(f"[pattern] no explicit spec; using public neutral example: {neutral}", flush=True)
        spec = load_spec(spec_path)
        out = args.output_dir or default_output_dir()
        render_all(spec, out, args.only)
    except PatternSpecError as exc:
        raise SystemExit(f"pattern spec error: {exc}") from exc
    except OSError as exc:
        raise SystemExit(f"pattern output error: {exc}") from exc


if __name__ == "__main__":
    main()
