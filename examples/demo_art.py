"""Generate three original synthetic artworks for the runnable demo.

Everything in this module is drawn procedurally with Pillow/NumPy.  No third-party
artwork, fonts, product photos, logos or model weights are used.  The scenes are
purposefully simple retro-travel-poster compositions with three clearly separable
opaque elements each, so the movable-layer pipeline can be demonstrated without
redistributing the private source artwork of the original project.

Each returned design dict contains:
    id, slug, name, title_zh, palette,
    original (H,W,3 uint8 RGB complete artwork),
    layers: [{"title", "index", "z", "mask"}]  (ascending z)

The drawing code composites the element layers over an internal canvas
scaffold (`base` local variable) only to render the complete original artwork.
That scaffold is **not returned and never used as the completed base**: the
pipeline derives the base by running real local inpainting on the original
with the element masks (see ``inpaint.py``).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

W, H = 2000, 1600
SS = 2  # supersampling factor for anti-aliased vector shapes

RGB = tuple[int, int, int]
RGBA = tuple[int, int, int, int]


# --------------------------------------------------------------------------- #
# Drawing helpers
# --------------------------------------------------------------------------- #
def hex_rgb(value: str) -> RGB:
    value = value.lstrip("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


def with_alpha(color: RGB, alpha: int = 255) -> RGBA:
    return (color[0], color[1], color[2], alpha)


def vertical_gradient(stops: Sequence[tuple[float, str]], height: int = H, width: int = W) -> np.ndarray:
    """Interpolate a vertical RGB gradient from ``(position 0..1, hex color)`` stops."""

    stops = sorted((float(p), hex_rgb(c)) for p, c in stops)
    ys = np.linspace(0.0, 1.0, height, dtype=np.float32)
    out = np.zeros((height, width, 3), dtype=np.float32)
    for i, y in enumerate(ys):
        left = stops[0]
        right = stops[-1]
        for a, b in zip(stops, stops[1:]):
            if a[0] <= y <= b[0]:
                left, right = a, b
                break
        if right[0] <= left[0]:
            color = np.array(left[1], dtype=np.float32)
        else:
            t = (float(y) - left[0]) / (right[0] - left[0])
            t = t * t * (3.0 - 2.0 * t)  # gentle ease at stops
            color = np.array(left[1], dtype=np.float32) * (1 - t) + np.array(right[1], dtype=np.float32) * t
        out[i, :, :] = color
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


class Painter:
    """Draw at logical 2000x1600 coordinates on a 2x supersampled RGBA canvas."""

    def __init__(self, width: int = W, height: int = H):
        self.w, self.h = width, height
        self.im = Image.new("RGBA", (width * SS, height * SS), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def _p(self, pts: Sequence[Sequence[float]]) -> list[tuple[int, int]]:
        return [(int(round(x * SS)), int(round(y * SS))) for x, y in pts]

    def _b(self, box: Sequence[float]) -> list[int]:
        return [int(round(v * SS)) for v in box]

    def poly(self, pts: Sequence[Sequence[float]], fill: RGBA | RGB) -> None:
        self.d.polygon(self._p(pts), fill=fill)

    def rect(self, box: Sequence[float], fill: RGBA | RGB) -> None:
        self.d.rectangle(self._b(box), fill=fill)

    def rrect(self, box: Sequence[float], radius: float, fill: RGBA | RGB, outline: RGBA | RGB | None = None,
              width: float = 0) -> None:
        self.d.rounded_rectangle(self._b(box), radius=int(round(radius * SS)), fill=fill, outline=outline,
                                 width=int(round(width * SS)) if width else 0)

    def ellipse(self, box: Sequence[float], fill: RGBA | RGB, outline: RGBA | RGB | None = None,
                width: float = 0) -> None:
        self.d.ellipse(self._b(box), fill=fill, outline=outline, width=int(round(width * SS)) if width else 0)

    def circle(self, cx: float, cy: float, r: float, fill: RGBA | RGB, outline: RGBA | RGB | None = None,
               width: float = 0) -> None:
        self.ellipse((cx - r, cy - r, cx + r, cy + r), fill, outline=outline, width=width)

    def line(self, pts: Sequence[Sequence[float]], fill: RGBA | RGB, width: float = 4.0) -> None:
        self.d.line(self._p(pts), fill=fill, width=max(1, int(round(width * SS))), joint="curve")

    def arc(self, box: Sequence[float], start: float, end: float, fill: RGBA | RGB, width: float = 4.0) -> None:
        self.d.arc(self._b(box), start=start, end=end, fill=fill, width=max(1, int(round(width * SS))))

    def pie(self, box: Sequence[float], start: float, end: float, fill: RGBA | RGB) -> None:
        self.d.pieslice(self._b(box), start=start, end=end, fill=fill)

    def polygon_curve(self, top: Sequence[tuple[float, float]], bottom: Sequence[tuple[float, float]],
                      fill: RGBA | RGB) -> None:
        self.poly(list(top) + list(reversed(bottom)), fill)

    def finish(self) -> np.ndarray:
        """Downsample with premultiplied alpha; returns HxWx4 uint8."""

        arr = np.asarray(self.im, dtype=np.float32) / 255.0
        alpha = arr[..., 3]
        premult = arr[..., :3] * alpha[..., None]

        def resize_plane(plane: np.ndarray) -> np.ndarray:
            return np.asarray(
                Image.fromarray(plane.astype(np.float32), mode="F").resize((self.w, self.h), Image.Resampling.LANCZOS)
            )

        a_small = np.clip(resize_plane(alpha), 0.0, 1.0)
        rgb_small = np.stack([np.clip(resize_plane(premult[..., c]), 0.0, 1.0) for c in range(3)], axis=-1)
        rgb = np.where(a_small[..., None] > 1e-4, rgb_small / np.maximum(a_small[..., None], 1e-4), 0.0)
        out = np.dstack([np.clip(rgb * 255.0 + 0.5, 0, 255), np.clip(a_small * 255.0 + 0.5, 0, 255)]).astype(np.uint8)
        return out


def composite(base: np.ndarray, layers: Sequence[np.ndarray]) -> np.ndarray:
    out = Image.fromarray(base, "RGB").convert("RGBA")
    for layer in layers:
        out = Image.alpha_composite(out, Image.fromarray(layer, "RGBA"))
    return np.asarray(out.convert("RGB")).copy()


def add_static(base: np.ndarray, painter: Painter) -> np.ndarray:
    rgba = painter.finish()
    out = Image.alpha_composite(Image.fromarray(base, "RGB").convert("RGBA"), Image.fromarray(rgba, "RGBA"))
    return np.asarray(out.convert("RGB")).copy()


def _circle_points(cx: float, cy: float, r: float, n: int = 48) -> list[tuple[float, float]]:
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


# --------------------------------------------------------------------------- #
# 01 · Sunrise Ridge / 晨曦山脊
# --------------------------------------------------------------------------- #
def build_sunrise_ridge() -> dict[str, Any]:
    palette = {
        "ink": "#1b2a3d", "sky_top": "#1d2d54", "sky_mid": "#754b78", "sky_low": "#f17d68",
        "sky_glow": "#ffd18c", "sun": "#ffe6a0", "coral": "#d95d48", "cream": "#f6e6c4",
        "teal": "#207873", "plum": "#5a3f69", "olive": "#34483f", "gold": "#e6b15f",
    }
    sky = vertical_gradient([
        (0.00, "#17254b"), (0.22, "#3b3866"), (0.42, "#8d4e78"), (0.56, "#ef7868"),
        (0.66, "#ffba77"), (0.78, "#ffe2a3"), (1.00, "#f4c582"),
    ])
    base = sky.copy()
    st = Painter()

    # Soft poster-style cloud bands.
    for cx, cy, ww, hh, col in [
        (330, 640, 420, 46, "#f3a28c"), (520, 670, 300, 34, "#f8bd97"), (1640, 690, 460, 52, "#f6b28f"),
        (1760, 650, 280, 30, "#fbd0a0"), (850, 575, 330, 30, "#d87886"), (1130, 610, 240, 24, "#f4a085"),
    ]:
        st.rrect((cx - ww / 2, cy - hh / 2, cx + ww / 2, cy + hh / 2), hh / 2, hex_rgb(col))
        st.circle(cx + ww * 0.22, cy - hh * 0.35, hh * 0.9, hex_rgb(col))
        st.circle(cx - ww * 0.15, cy - hh * 0.28, hh * 0.75, hex_rgb(col))

    # Distant birds.
    for bx, by, s in [(880, 470, 14), (930, 445, 10), (1005, 460, 12), (1230, 500, 9)]:
        st.line([(bx - s, by), (bx, by - s * 0.55), (bx + s, by)], hex_rgb("#322b4d"), 4)

    # Far, mid and near mountain ranges.
    st.poly([(0, 980), (130, 850), (260, 880), (420, 730), (560, 850), (690, 790), (860, 905), (1010, 810),
             (1210, 930), (1420, 790), (1580, 880), (1770, 820), (1900, 910), (2000, 870), (2000, 1100), (0, 1100)],
            hex_rgb("#8d587e"))
    st.poly([(330, 790), (400, 745), (460, 800), (420, 790), (400, 805), (372, 795)], hex_rgb("#f2b59d"))
    st.poly([(1370, 838), (1420, 790), (1478, 836), (1440, 822), (1418, 844), (1395, 825)], hex_rgb("#f2b59d"))
    st.poly([(0, 1010), (190, 900), (380, 940), (520, 850), (690, 965), (860, 900), (1030, 1000), (1180, 930),
             (1340, 1000), (1530, 910), (1710, 970), (1850, 890), (2000, 950), (2000, 1180), (0, 1180)], hex_rgb("#5b4069"))
    # Stylised snow caps.
    for pts in [
        [(159, 918), (190, 900), (214, 916), (198, 915), (186, 925), (172, 916)],
        [(494, 882), (520, 850), (552, 884), (533, 879), (518, 894), (504, 878)],
        [(1505, 930), (1530, 910), (1564, 934), (1542, 926), (1525, 942), (1512, 928)],
    ]:
        st.poly(pts, hex_rgb("#c9909d"))

    # Rolling meadow bands.
    st.poly([(0, 1110), (250, 1050), (480, 1090), (720, 1030), (980, 1085), (1260, 1020), (1530, 1080),
             (1770, 1030), (2000, 1075), (2000, 1600), (0, 1600)], hex_rgb("#2d413d"))
    st.poly([(0, 1180), (260, 1140), (560, 1200), (820, 1130), (1090, 1170), (1370, 1100), (1630, 1190),
             (1880, 1130), (2000, 1160), (2000, 1600), (0, 1600)], hex_rgb("#3b5342"))
    st.poly([(0, 1300), (320, 1270), (610, 1330), (880, 1280), (1150, 1340), (1430, 1270), (1760, 1340),
             (2000, 1300), (2000, 1600), (0, 1600)], hex_rgb("#243b36"))
    # Warm sunset streaks on the grass.
    for pts, col in [
        ([(0, 1420), (290, 1370), (560, 1430), (830, 1390), (830, 1425), (560, 1470), (285, 1415), (0, 1465)], "#8a7547"),
        ([(1180, 1430), (1480, 1385), (1740, 1430), (2000, 1395), (2000, 1440), (1745, 1478), (1480, 1430), (1180, 1475)], "#756542"),
        ([(300, 1500), (550, 1480), (820, 1530), (820, 1555), (550, 1508), (300, 1530)], "#586144"),
    ]:
        st.poly(pts, hex_rgb(col))

    # Winding road down the valley.
    left = [(935, 1600), (890, 1510), (860, 1430), (870, 1350), (930, 1280), (950, 1220), (930, 1170), (960, 1120), (990, 1085)]
    right = [(1015, 1600), (1050, 1510), (1140, 1430), (1180, 1350), (1110, 1280), (1075, 1220), (1035, 1170), (1045, 1120), (1020, 1085)]
    st.poly(left + list(reversed(right)), hex_rgb("#e8bd7e"))
    st.poly([(949, 1600), (918, 1515), (900, 1435), (905, 1352), (959, 1286), (977, 1222), (954, 1165), (976, 1120), (1004, 1088),
             (1012, 1088), (984, 1122), (968, 1165), (996, 1228), (975, 1284), (926, 1352), (924, 1432), (948, 1512), (985, 1600)],
            hex_rgb("#c58e5b"))
    # Dashed centre line, diminishing into the distance.
    for y0, y1, x0, x1, w in [(1550, 1530, 980, 980, 7), (1490, 1470, 962, 972, 6), (1428, 1410, 943, 950, 5),
                              (1368, 1345, 938, 947, 4), (1305, 1288, 952, 960, 3.5), (1245, 1230, 976, 982, 3)]:
        st.line([(x0, y0), (x1, y1)], hex_rgb("#fff0c7"), w)

    # Pine silhouettes on both flanks.
    def pine(x: float, y: float, h: float, col: str = "#162d31") -> None:
        c = hex_rgb(col)
        st.rect((x - h * 0.035, y - h * 0.18, x + h * 0.035, y), c)
        for k in range(4):
            top = y - h + k * h * 0.17
            half = h * (0.18 + k * 0.055)
            bottom = y - h * 0.20 - (3 - k) * h * 0.08 + h * 0.15
            st.poly([(x, top), (x - half, bottom), (x + half, bottom)], c)

    for x, y, h, col in [(80, 1390, 360, "#132a2f"), (170, 1450, 430, "#102328"), (255, 1350, 280, "#1a3536"),
                         (1875, 1430, 430, "#102328"), (1945, 1490, 490, "#0e2025"), (1775, 1360, 300, "#163033"),
                         (790, 1135, 130, "#1b3336"), (835, 1120, 115, "#1b3336"), (1245, 1125, 125, "#1b3336"),
                         (1290, 1110, 105, "#1b3336")]:
        pine(x, y, h, col)

    # Rustic fence in the midground.
    for i in range(7):
        x = 1480 + i * 62
        y = 1165 + (i % 2) * 6
        st.line([(x, y + 90), (x, y)], hex_rgb("#24332f"), 9)
        st.circle(x, y, 6, hex_rgb("#24332f"))
    st.line([(1475, 1185), (1860, 1195)], hex_rgb("#24332f"), 8)
    st.line([(1475, 1220), (1860, 1230)], hex_rgb("#24332f"), 8)

    # Wildflowers and grass tufts.
    rng = np.random.default_rng(101)
    for _ in range(180):
        x = float(rng.uniform(0, W))
        y = float(rng.uniform(1210, H - 10))
        if 900 < x < 1120 and y > 1300:
            continue
        col = rng.choice(["#f1c26d", "#f08e6d", "#f7e3b8", "#a8c17a", "#d5a252"])
        if rng.random() < 0.55:
            st.line([(x, y), (x + rng.uniform(-10, 10), y - rng.uniform(14, 34))], hex_rgb("#4f6846"), 3)
        else:
            r = float(rng.uniform(3, 7))
            st.circle(x, y, r, hex_rgb(str(col)))
            st.circle(x - r * 0.25, y - r * 0.2, r * 0.35, hex_rgb("#fff4d0"))

    base = add_static(base, st)

    # Movable element 01: sun with concentric halo.
    sun = Painter()
    sun.circle(1440, 520, 222, hex_rgb("#f7a45e"))
    sun.circle(1440, 520, 190, hex_rgb("#ffc476"))
    sun.circle(1440, 520, 158, hex_rgb("#ffe09a"))
    sun.circle(1440, 520, 136, hex_rgb("#fff1be"))
    sun.circle(1415, 492, 74, hex_rgb("#fff8db"))
    for ang in range(0, 360, 30):
        a = math.radians(ang)
        r0, r1 = 232, 262
        sun.line([(1440 + r0 * math.cos(a), 520 + r0 * math.sin(a)),
                  (1440 + r1 * math.cos(a), 520 + r1 * math.sin(a))], hex_rgb("#ffcf88"), 7)

    # Movable element 02: striped hot-air balloon.
    bal = Painter()
    cx, cy = 520, 520
    bal.poly([(cx - 92, 620), (cx + 92, 620), (cx + 34, 708), (cx - 34, 708)], hex_rgb("#b9483d"))
    bal.ellipse((cx - 145, cy - 172, cx + 145, cy + 168), hex_rgb("#d95d48"))
    bal.ellipse((cx - 122, cy - 160, cx + 122, cy + 160), hex_rgb("#f0c777"))
    bal.ellipse((cx - 96, cy - 158, cx + 96, cy + 160), hex_rgb("#1f7773"))
    bal.ellipse((cx - 55, cy - 158, cx + 55, cy + 160), hex_rgb("#f7e6c3"))
    bal.poly([(cx - 140, 600), (cx + 140, 600), (cx + 92, 665), (cx - 92, 665)], hex_rgb("#d95d48"))
    bal.poly([(cx - 92, 665), (cx + 92, 665), (cx + 34, 708), (cx - 34, 708)], hex_rgb("#1f7773"))
    bal.line([(cx - 50, 708), (cx - 34, 767)], hex_rgb("#4c302c"), 5)
    bal.line([(cx + 50, 708), (cx + 34, 767)], hex_rgb("#4c302c"), 5)
    bal.line([(cx - 20, 708), (cx - 20, 760)], hex_rgb("#4c302c"), 5)
    bal.line([(cx + 20, 708), (cx + 20, 760)], hex_rgb("#4c302c"), 5)
    bal.rrect((cx - 48, 760, cx + 48, 825), 12, hex_rgb("#6f4534"))
    bal.rrect((cx - 48, 760, cx + 48, 775), 7, hex_rgb("#e9bd7e"))
    bal.line([(cx - 48, 792), (cx + 48, 792)], hex_rgb("#4a2b25"), 4)
    # Small pennant.
    bal.line([(cx, cy - 172), (cx, cy - 224)], hex_rgb("#5c3a32"), 6)
    bal.poly([(cx, cy - 224), (cx + 56, cy - 207), (cx, cy - 190)], hex_rgb("#f4d78c"))

    # Movable element 03: retro camper van.
    van = Painter()
    vx, vy = 1165, 1285  # logical centre anchor; box drawn in local offsets
    def vp(pts: Sequence[Sequence[float]]) -> list[tuple[float, float]]:
        return [(vx + x, vy + y) for x, y in pts]
    # Ground shadow.
    van.ellipse((vx - 238, vy + 104, vx + 232, vy + 158), hex_rgb("#172c2c"))
    # Main body silhouette.
    van.poly(vp([(-212, 70), (-220, -52), (-180, -108), (-30, -118), (98, -118), (152, -66), (212, -38),
                 (226, 22), (218, 78)]), hex_rgb("#f4e3be"))
    # Roof rack and luggage.
    van.line(vp([(-160, -118), (-64, -118)]), hex_rgb("#314440"), 8)
    van.line(vp([(-160, -140), (-160, -116)]), hex_rgb("#314440"), 7)
    van.line(vp([(-64, -140), (-64, -116)]), hex_rgb("#314440"), 7)
    van.rrect((vx - 137, vy - 176, vx - 58, vy - 124), 14, hex_rgb("#e06950"))
    van.rrect((vx - 48, vy - 164, vx + 24, vy - 124), 12, hex_rgb("#1e7772"))
    van.line(vp([(-118, -160), (-118, -128)]), hex_rgb("#f6e6c4"), 6)
    # Two-tone side stripe.
    van.poly(vp([(-218, 16), (224, 16), (219, 59), (-216, 59)]), hex_rgb("#1f7b76"))
    van.poly(vp([(-218, 60), (219, 60), (218, 74), (-214, 74)]), hex_rgb("#e6b05f"))
    # Windshield and side windows.
    van.poly(vp([(120, -61), (168, -44), (196, -10), (128, -10)]), hex_rgb("#20394d"))
    van.poly(vp([(131, -56), (160, -43), (150, -16), (128, -16)]), hex_rgb("#f4c77d"))
    van.poly(vp([(-36, -98), (60, -98), (60, -28), (-36, -28)]), hex_rgb("#20394d"))
    van.poly(vp([(-28, -90), (12, -90), (12, -34), (-28, -34)]), hex_rgb("#e9b878"))
    van.line(vp([(19, -90), (19, -34)]), hex_rgb("#f4e3be"), 8)
    van.poly(vp([(72, -98), (120, -98), (146, -60), (146, -28), (72, -28)]), hex_rgb("#20394d"))
    van.poly(vp([(80, -90), (110, -90), (128, -62), (128, -34), (80, -34)]), hex_rgb("#efc384"))
    van.line(vp([(133, -85), (139, -22)]), hex_rgb("#f4e3be"), 8)
    # Door, handle, roof rack rails and awning bar.
    van.line(vp([(64, -22), (64, 78)]), hex_rgb("#c3a778"), 5)
    van.rrect((vx + 24, vy - 10, vx + 52, vy + 2), 4, hex_rgb("#69513a"))
    # Front bumper/light and rear light.
    van.rrect((vx + 176, vy + 40, vx + 230, vy + 78), 12, hex_rgb("#334541"))
    van.circle(vx + 206, vy + 28, 17, hex_rgb("#ffe08a"))
    van.circle(vx + 206, vy + 28, 9, hex_rgb("#fff6cf"))
    van.rrect((vx - 226, vy + 22, vx - 208, vy + 64), 6, hex_rgb("#d65445"))
    # Wheels, hubs and fenders.
    for wx in (-128, 150):
        van.circle(vx + wx, vy + 86, 58, hex_rgb("#1a272d"))
        van.circle(vx + wx, vy + 86, 47, hex_rgb("#263338"))
        van.circle(vx + wx, vy + 86, 27, hex_rgb("#f1ddb6"))
        van.circle(vx + wx, vy + 86, 12, hex_rgb("#1a272d"))
        van.arc((vx + wx - 67, vy + 19, vx + wx + 67, vy + 153), 180, 360, hex_rgb("#d9c69d"), 10)
    # Surf board on the roof, tied down with straps.
    van.rrect((vx - 96, vy - 190, vx + 50, vy - 166), 12, hex_rgb("#f0c578"))
    van.line(vp([(-29, -188), (-29, -166)]), hex_rgb("#d95d48"), 7)
    van.line(vp([(14, -188), (14, -166)]), hex_rgb("#d95d48"), 7)

    # Finishing: composite the three element layers over the completed backdrop.
    layers = [("01", "Morning Sun", sun.finish()), ("02", "Hot-air Balloon", bal.finish()),
              ("03", "Retro Camper Van", van.finish())]
    orig = composite(base, [arr for _, _, arr in layers])
    layer_specs = []
    for z, (idx, title, arr) in enumerate(layers):
        mask = arr[..., 3] > 0
        layer_specs.append({"index": int(idx), "title": title, "z": z, "mask": mask})
    return {
        "id": "01", "slug": "sunrise_ridge", "name": "Sunrise Ridge", "title_zh": "晨曦山脊",
        "tagline": "A warm retro sunrise over layered mountains, a striped balloon and a camper van.",
        "palette": palette, "original": orig, "layers": layer_specs,
        "dilate_px": 10,
        "notes": "Neutral procedural demo; base is derived by running the configured local inpainting provider on the original with the element masks (provider recorded in pipeline_report.json; not an independent background render).",
    }


# --------------------------------------------------------------------------- #
# 02 · Moon Harbor / 月夜港湾
# --------------------------------------------------------------------------- #
def build_moon_harbor() -> dict[str, Any]:
    palette = {
        "ink": "#071726", "sky_top": "#06152f", "sky_mid": "#12345a", "sky_low": "#356978",
        "teal": "#2b7a82", "foam": "#9ed4cb", "moon": "#f8e9ba", "coral": "#cf574a",
        "cream": "#f4e8cd", "navy": "#0b2d49",
    }
    base = vertical_gradient([
        (0.00, "#050f27"), (0.24, "#0b2142"), (0.48, "#173f60"), (0.62, "#2e6475"),
        (0.67, "#4b858a"), (0.72, "#2a5f72"), (0.82, "#0c344d"), (1.00, "#061b2c"),
    ]).copy()
    st = Painter()

    # Stars: tiny dots, occasional cross sparkle.
    rng = np.random.default_rng(202)
    for _ in range(230):
        x = float(rng.uniform(0, W))
        y = float(rng.uniform(0, 790)) ** 1.0
        if y > 610 and rng.random() < 0.6:
            continue
        r = float(rng.choice([1.6, 2.0, 2.6, 3.4, 4.8]))
        col = rng.choice(["#f9e8ba", "#c9e8e6", "#8fc5d4", "#fff7df"])
        st.circle(x, y, r, hex_rgb(str(col)))
        if r >= 4.5:
            st.line([(x - 11, y), (x + 11, y)], hex_rgb("#fff2c8"), 2.5)
            st.line([(x, y - 11), (x, y + 11)], hex_rgb("#fff2c8"), 2.5)
    # A few constellation-like connections.
    for pts in [[(260, 230), (330, 190), (405, 245), (480, 200)], [(1330, 205), (1400, 160), (1470, 205), (1540, 170)]]:
        st.line(pts, hex_rgb("#5d8da2"), 2.2)
    # Thin cloud strips near horizon.
    for cx, cy, ww, hh, col in [(430, 720, 360, 30, "#3b6b7d"), (1620, 740, 420, 32, "#3a6a7c"),
                                (960, 690, 300, 24, "#2f6075"), (1220, 760, 260, 24, "#3c6c7d")]:
        st.rrect((cx - ww / 2, cy - hh / 2, cx + ww / 2, cy + hh / 2), hh / 2, hex_rgb(col))

    # Distant headland silhouettes.
    st.poly([(0, 960), (150, 878), (300, 912), (430, 885), (610, 920), (780, 900), (980, 930), (1220, 905),
             (1490, 920), (1700, 895), (1860, 920), (2000, 890), (2000, 1040), (0, 1040)], hex_rgb("#0c2639"))
    # Far shore town, left side: little roofs and warm windows.
    town = [(28, 905, 50, 76), (84, 880, 38, 100), (128, 915, 48, 62), (180, 892, 34, 86), (220, 918, 56, 58),
            (282, 900, 36, 78), (322, 922, 44, 54), (368, 906, 30, 72)]
    for x, y, w, h in town:
        st.rect((x, y, x + w, 1000), hex_rgb("#0a2235"))
        if x % 3 == 0:
            st.poly([(x - 5, y), (x + w / 2, y - 24), (x + w + 5, y)], hex_rgb("#0a2235"))
        for row in range(int(h // 22)):
            for col_i in range(2):
                if rng.random() < 0.58:
                    wx = x + 9 + col_i * (w / 2)
                    wy = y + 13 + row * 20
                    st.rect((wx, wy, wx + 6, wy + 8), hex_rgb("#f5bd6a"))
    # Tiny far lighthouse on the headland.
    st.rect((1672, 876, 1682, 920), hex_rgb("#d7c9ae"))
    st.rect((1674, 890, 1680, 900), hex_rgb("#cf574a"))
    st.circle(1677, 874, 7, hex_rgb("#ffe09a"))

    # Water and wave texture from the horizon downward.
    st.rect((0, 1000, W, H), hex_rgb("#0b3049"))
    for y, col in [(1010, "#123d55"), (1060, "#0e374f"), (1120, "#0c3149"), (1200, "#0a2b41"),
                   (1310, "#082439"), (1440, "#071f32"), (1540, "#061a2a")]:
        st.rect((0, y, W, y + 50), hex_rgb(col))
    # Wave dashes with a deterministic, perspective-like growing toward the viewer.
    for _ in range(260):
        y = float(rng.uniform(1008, 1592))
        depth = (y - 1000) / 600.0
        x = float(rng.uniform(-20, W + 20))
        length = float(rng.uniform(24, 70) * (0.45 + depth * 1.25))
        thick = float(rng.uniform(2.2, 4.6) * (0.5 + depth * 0.8))
        col = rng.choice(["#1f6072", "#2c7b84", "#3b8d91", "#83bbb6", "#184b61"])
        st.line([(x, y), (x + length * 0.55, y - 3 - depth * 4), (x + length, y)], hex_rgb(str(col)), thick)
    # Moon-path reflection on the water (static; it is part of the harbour backdrop).
    for i in range(18):
        y = 1012 + i * 24 + (i * i) * 0.5
        half = 22 + i * 8
        cx = 1460 + (i % 3 - 1) * 8
        st.rrect((cx - half, y, cx + half, y + (4 + i * 0.45)), 5, hex_rgb("#a7c4bf" if i < 8 else "#4e9798"))

    # Rocky lighthouse cliff (static landform).
    st.poly([(300, 1080), (360, 1005), (452, 982), (540, 986), (612, 1004), (690, 1042), (755, 1118), (710, 1180),
             (560, 1210), (410, 1195), (320, 1140)], hex_rgb("#112a36"))
    st.poly([(342, 1040), (396, 1000), (452, 982), (520, 988), (560, 1010), (512, 1038), (438, 1052), (386, 1080)],
            hex_rgb("#1b3a44"))
    st.poly([(380, 1100), (450, 1054), (540, 1058), (610, 1100), (650, 1160), (520, 1176), (430, 1150)],
            hex_rgb("#183440"))
    # Foamy waterline around the rocks.
    for pts in [
        [(298, 1092), (340, 1110), (390, 1098), (446, 1124), (492, 1106)],
        [(560, 1218), (628, 1198), (692, 1212), (758, 1170), (790, 1138)],
        [(360, 1172), (412, 1198), (470, 1190), (520, 1210)],
    ]:
        st.line(pts, hex_rgb("#8cc4c2"), 5)

    # Foreground rocks / reeds on the right, and a couple of mooring posts.
    st.poly([(1690, 1300), (1760, 1250), (1840, 1244), (1930, 1276), (2000, 1242), (2000, 1600), (1610, 1600),
             (1630, 1440)], hex_rgb("#071c2c"))
    for i, (x, y, h) in enumerate([(1812, 1258, 260), (1850, 1268, 330), (1888, 1252, 280), (1920, 1266, 300)]):
        for j in range(3):
            sway = (j - 1) * 26 + (i % 2) * 10
            st.line([(x + j * 7, y), (x + sway, y - h * 0.62), (x + sway * 1.5, y - h)], hex_rgb("#102f34" if i % 2 else "#0b252c"), 7)
            st.rrect((x + sway * 1.5 - 13, y - h - 20, x + sway * 1.5 + 13, y - h + 28), 13, hex_rgb("#5a4a32"))
    for x, y, h in [(160, 1320, 120), (230, 1340, 160), (300, 1330, 100)]:
        st.rrect((x - 9, y - h, x + 9, y + 90), 8, hex_rgb("#2d3c3b"))
        st.rrect((x - 10, y - h, x + 10, y - h + 14), 6, hex_rgb("#b78a57"))

    base = add_static(base, st)

    # Movable element 01: luminous moon with craters and a soft graphic halo.
    moon = Painter()
    mx, my = 1450, 365
    moon.circle(mx, my, 245, hex_rgb("#23485f"))
    moon.circle(mx, my, 208, hex_rgb("#2e5c6f"))
    moon.circle(mx, my, 172, hex_rgb("#447d85"))
    moon.circle(mx, my, 140, hex_rgb("#f5e4b1"))
    moon.circle(mx - 16, my - 12, 126, hex_rgb("#fbf0cb"))
    for cx, cy, r, col in [(mx - 52, my - 38, 27, "#e7d39e"), (mx + 38, my - 52, 17, "#ecd9a8"),
                           (mx + 55, my + 33, 30, "#e3cd98"), (mx - 35, my + 58, 19, "#e9d7a4"),
                           (mx - 76, my + 22, 11, "#e9d6a2"), (mx + 10, my + 78, 9, "#e6d09a"),
                           (mx + 78, my - 12, 8, "#e8d39f")]:
        moon.circle(cx, cy, r, hex_rgb(col))
        moon.circle(cx - r * 0.22, cy - r * 0.25, r * 0.58, hex_rgb("#f0e0b1"))
    # Thin drifting cloud bars in front of the lower moon.
    moon.rrect((mx - 205, my + 94, mx - 28, my + 124), 15, hex_rgb("#356a7e"))
    moon.rrect((mx + 52, my + 122, mx + 214, my + 150), 13, hex_rgb("#3f7386"))

    # Movable element 02: lighthouse on the cliff.
    lh = Painter()
    # Shadow / base plinth.
    lh.rrect((435, 982, 604, 1012), 8, hex_rgb("#243f48"))
    # Tapered tower with red bands.
    lh.poly([(470, 1010), (489, 694), (553, 694), (572, 1010)], hex_rgb("#f3e7cd"))
    lh.poly([(470, 1010), (472, 962), (570, 962), (572, 1010)], hex_rgb("#cc574c"))
    lh.poly([(476, 880), (478, 830), (565, 830), (566, 880)], hex_rgb("#cc574c"))
    lh.poly([(483, 760), (484, 732), (559, 732), (560, 760)], hex_rgb("#cc574c"))
    # Subtle side shade to give the tower volume.
    lh.poly([(537, 1010), (540, 694), (553, 694), (572, 1010)], hex_rgb("#d9c9ab"))
    # Door and windows.
    lh.rrect((500, 950, 540, 1010), 15, hex_rgb("#3c302b"))
    lh.rrect((505, 963, 535, 1010), 11, hex_rgb("#6a4c36"))
    lh.circle(520, 889, 10, hex_rgb("#2d4953"))
    lh.circle(520, 889, 6, hex_rgb("#ffdc8d"))
    lh.rrect((511, 800, 529, 838), 8, hex_rgb("#2d4953"))
    lh.rrect((514, 804, 526, 834), 5, hex_rgb("#ffdc8d"))
    # Gallery deck and lantern room.
    lh.rrect((460, 686, 582, 706), 8, hex_rgb("#203a44"))
    lh.rrect((477, 660, 565, 692), 5, hex_rgb("#243e48"))
    lh.rrect((488, 626, 554, 662), 5, hex_rgb("#ffda82"))
    lh.rect((498, 626, 505, 662), hex_rgb("#3a322e"))
    lh.rect((524, 626, 531, 662), hex_rgb("#3a322e"))
    lh.rect((545, 626, 551, 662), hex_rgb("#3a322e"))
    # Roof dome and finial.
    lh.poly([(480, 630), (521, 586), (562, 630)], hex_rgb("#c44e45"))
    lh.rrect((514, 570, 528, 590), 5, hex_rgb("#203a44"))
    lh.circle(521, 566, 8, hex_rgb("#e8bf68"))
    # Railing posts.
    for x in (466, 488, 510, 532, 554, 576):
        lh.line([(x, 686), (x, 674)], hex_rgb("#203a44"), 4)
    lh.line([(466, 676), (576, 676)], hex_rgb("#203a44"), 4)
    # Light beams rendered as crisp geometry.
    lh.poly([(470, 632), (95, 560), (95, 618), (468, 652)], hex_rgb("#f8d57f"))
    lh.poly([(572, 632), (940, 560), (940, 618), (574, 652)], hex_rgb("#f8d57f"))
    lh.rrect((466, 628, 576, 640), 5, hex_rgb("#ffe5a1"))

    # Movable element 03: little red sailboat.
    boat = Painter()
    bx, by = 1210, 1145
    # Waterline / wake.
    boat.ellipse((bx - 215, by + 54, bx + 220, by + 96), hex_rgb("#123e55"))
    for px, py, ww in [(-190, 80, 110), (120, 84, 125), (-116, 104, 86), (62, 108, 96), (186, 118, 54)]:
        boat.line([(bx + px, by + py), (bx + px + ww * 0.5, by + py - 4), (bx + px + ww, by + py)], hex_rgb("#70b0ae"), 5)
    # Hull.
    boat.poly([(bx - 182, by + 30), (bx + 196, by + 30), (bx + 148, by + 84), (bx - 140, by + 84)], hex_rgb("#cc5549"))
    boat.poly([(bx - 182, by + 30), (bx + 196, by + 30), (bx + 188, by + 45), (bx - 174, by + 45)], hex_rgb("#f3dfbf"))
    boat.line([(bx - 168, by + 62), (bx + 172, by + 62)], hex_rgb("#8a3c37"), 4)
    # Mast and boom.
    boat.line([(bx + 10, by + 36), (bx + 10, by - 280)], hex_rgb("#4b302a"), 9)
    boat.line([(bx + 10, by - 28), (bx + 154, by - 40)], hex_rgb("#4b302a"), 7)
    # Main sail: warm cream with a coral panel and fold lines.
    boat.poly([(bx + 18, by - 280), (bx + 18, by - 34), (bx + 156, by - 44)], hex_rgb("#f4e4c1"))
    boat.poly([(bx + 18, by - 280), (bx + 78, by - 170), (bx + 18, by - 114)], hex_rgb("#e9c780"))
    boat.line([(bx + 18, by - 246), (bx + 142, by - 54)], hex_rgb("#d3bb8a"), 4)
    boat.line([(bx + 18, by - 198), (bx + 151, by - 56)], hex_rgb("#d3bb8a"), 3)
    boat.line([(bx + 18, by - 150), (bx + 91, by - 94)], hex_rgb("#d3bb8a"), 3)
    # Jib: coral sail in front (to the left).
    boat.poly([(bx + 2, by - 250), (bx + 2, by - 38), (bx - 150, by - 36)], hex_rgb("#dc6a54"))
    boat.poly([(bx + 2, by - 250), (bx - 78, by - 118), (bx + 2, by - 82)], hex_rgb("#f0b37a"))
    boat.line([(bx + 2, by - 226), (bx - 134, by - 40)], hex_rgb("#b84d43"), 3)
    boat.line([(bx + 2, by - 170), (bx - 56, by - 92)], hex_rgb("#b84d43"), 3)
    # Pennant and small details.
    boat.poly([(bx + 10, by - 280), (bx + 68, by - 260), (bx + 10, by - 242)], hex_rgb("#f5cf78"))
    boat.circle(bx - 106, by + 48, 8, hex_rgb("#ffe29a"))
    boat.circle(bx + 108, by + 48, 8, hex_rgb("#ffe29a"))

    layers = [("01", "Full Moon", moon.finish()), ("02", "Cliff Lighthouse", lh.finish()),
              ("03", "Red Sailboat", boat.finish())]
    orig = composite(base, [arr for _, _, arr in layers])
    layer_specs = []
    for z, (idx, title, arr) in enumerate(layers):
        layer_specs.append({"index": int(idx), "title": title, "z": z, "mask": arr[..., 3] > 0})
    return {
        "id": "02", "slug": "moon_harbor", "name": "Moon Harbor", "title_zh": "月夜港湾",
        "tagline": "An indigo bay with a cratered moon, a beacon lighthouse and a small red sailboat.",
        "palette": palette, "original": orig, "layers": layer_specs, "dilate_px": 10,
        "notes": "Neutral procedural demo; base is derived by running the configured local inpainting provider on the original with the element masks (provider recorded in pipeline_report.json; not an independent background render).",
    }


# --------------------------------------------------------------------------- #
# 03 · Aurora Lake / 极光湖畔
# --------------------------------------------------------------------------- #
def build_aurora_lake() -> dict[str, Any]:
    palette = {
        "ink": "#061a25", "sky_top": "#061a2f", "sky_mid": "#0e3d50", "sky_low": "#317f7a",
        "aurora": "#61e3b0", "aurora_light": "#b9f5c0", "violet": "#7a69c7",
        "snow": "#d7ebe2", "lake": "#0c3d50", "warm": "#ffd27a", "wood": "#8a5038",
    }
    base = vertical_gradient([
        (0.00, "#05142b"), (0.20, "#0a2941"), (0.42, "#0e4554"), (0.55, "#1f6a6d"),
        (0.64, "#368f86"), (0.70, "#2a6c76"), (0.76, "#0d3c53"), (1.00, "#061f31"),
    ]).copy()
    st = Painter()

    rng = np.random.default_rng(303)
    # Stars in the upper sky.
    for _ in range(260):
        x = float(rng.uniform(0, W))
        y = float(rng.uniform(0, 700))
        r = float(rng.choice([1.4, 1.9, 2.5, 3.4]))
        col = rng.choice(["#f6edcf", "#c8ece8", "#9bddd5", "#ffffff"])
        st.circle(x, y, r, hex_rgb(str(col)))
    for x, y in [(214, 190), (880, 140), (1660, 180), (1810, 330)]:
        st.line([(x - 10, y), (x + 10, y)], hex_rgb("#fff4d2"), 2.4)
        st.line([(x, y - 10), (x, y + 10)], hex_rgb("#fff4d2"), 2.4)

    # Far snow mountains across the horizon.
    far = [(0, 980), (160, 820), (300, 900), (470, 690), (620, 860), (790, 760), (930, 890), (1100, 720),
           (1290, 880), (1480, 720), (1650, 860), (1820, 800), (2000, 910), (2000, 1030), (0, 1030)]
    st.poly(far, hex_rgb("#1b4b5c"))
    # Snowcaps on the far peaks.
    for pts in [
        [(372, 792), (470, 690), (545, 770), (504, 762), (470, 790), (438, 762), (410, 782)],
        [(1040, 790), (1100, 720), (1178, 786), (1136, 775), (1102, 808), (1072, 780)],
        [(1416, 786), (1480, 720), (1558, 790), (1515, 778), (1482, 806), (1450, 782)],
    ]:
        st.poly(pts, hex_rgb("#a8d5ca"))
    # Mid mountains with cooler/darker ridges.
    st.poly([(0, 1020), (240, 880), (450, 990), (690, 850), (950, 1000), (1240, 880), (1500, 1000),
             (1750, 890), (2000, 1000), (2000, 1110), (0, 1110)], hex_rgb("#123d4e"))
    for pts in [
        [(446, 994), (530, 930), (590, 978), (558, 967), (530, 996), (504, 970)],
        [(1175, 950), (1240, 880), (1318, 934), (1280, 924), (1242, 952), (1210, 924)],
    ]:
        st.poly(pts, hex_rgb("#4f8f98"))

    # Pine-lined shoreline: dark tree band.
    st.poly([(0, 1020), (140, 980), (300, 1000), (480, 970), (700, 1000), (940, 982), (1200, 1000),
             (1450, 980), (1700, 1000), (1880, 976), (2000, 996), (2000, 1140), (0, 1140)], hex_rgb("#082a37"))
    # Pines on left and right.
    def pine(x: float, y: float, h: float, col: str) -> None:
        c = hex_rgb(col)
        st.rect((x - h * 0.035, y - h * 0.22, x + h * 0.035, y + 8), c)
        for k in range(4):
            top = y - h + k * h * 0.19
            half = h * (0.17 + k * 0.06)
            bottom = y - h * 0.25 - (3 - k) * h * 0.12 + h * 0.20
            st.poly([(x, top), (x - half, bottom), (x + half, bottom)], c)

    for x, y, h, col in [(54, 1090, 420, "#06212c"), (136, 1082, 350, "#082733"), (214, 1098, 480, "#051d28"),
                         (300, 1086, 300, "#0a2b36"), (1930, 1110, 420, "#051d28"), (1840, 1100, 330, "#082733"),
                         (1760, 1104, 260, "#0a2b36"), (710, 1050, 170, "#0a2b36"), (780, 1040, 130, "#0c303a"),
                         (1620, 1050, 160, "#0a2b36"), (1680, 1042, 125, "#0c303a")]:
        pine(x, y, h, col)

    # Lake surface with horizontal reflections.
    st.rect((0, 1090, W, H), hex_rgb("#0c3b51"))
    for y, col in [(1110, "#0d4057"), (1170, "#0e455b"), (1250, "#0b394f"), (1350, "#0a3248"),
                   (1470, "#082b3f"), (1560, "#072538")]:
        st.rect((0, y, W, y + 64), hex_rgb(col))
    # Snowy near bank left and right edges framing the lake.
    st.poly([(0, 1040), (150, 1020), (310, 1048), (430, 1110), (390, 1170), (210, 1190), (0, 1160)], hex_rgb("#b7d8cf"))
    st.poly([(0, 1080), (170, 1060), (290, 1080), (380, 1120), (330, 1150), (150, 1160), (0, 1130)], hex_rgb("#e6f1e9"))
    st.poly([(1690, 1030), (1850, 1008), (2000, 1042), (2000, 1180), (1740, 1170), (1640, 1110)], hex_rgb("#b7d8cf"))
    st.poly([(1780, 1050), (1920, 1030), (2000, 1060), (2000, 1140), (1800, 1148), (1700, 1100)], hex_rgb("#e6f1e9"))
    # Reeds at the left foreground edge.
    for i in range(11):
        x = 70 + i * 26 + (i % 3) * 8
        top = 1300 - (i % 5) * 55 - (i * 7)
        st.line([(x, 1490), (x + (i % 3 - 1) * 22, top + 130), (x + (i % 3 - 1) * 38, top)], hex_rgb("#0a2a33" if i % 2 else "#123e43"), 7)
        st.rrect((x + (i % 3 - 1) * 38 - 12, top - 20, x + (i % 3 - 1) * 38 + 12, top + 38), 12, hex_rgb("#6a5036"))
    # Reflection ribbons over the lake (soft teal strokes).
    for _ in range(130):
        y = float(rng.uniform(1140, 1590))
        depth = (y - 1090) / 510.0
        x = float(rng.uniform(0, W))
        ww = float(rng.uniform(40, 160) * (0.4 + depth))
        hh = float(rng.uniform(3, 7) * (0.6 + depth * 0.6))
        col = rng.choice(["#1e6272", "#2a7e82", "#174b61", "#5ca6a1", "#443f78"])
        st.rrect((x - ww / 2, y, x + ww / 2, y + hh), hh / 2, hex_rgb(str(col)))
    # Snowy bank under the cabin area (static).
    st.poly([(1240, 1130), (1330, 1080), (1480, 1056), (1640, 1066), (1700, 1100), (1750, 1160), (1640, 1190),
             (1420, 1190), (1290, 1178)], hex_rgb("#cfe5dc"))
    st.poly([(1270, 1138), (1370, 1094), (1490, 1076), (1620, 1086), (1680, 1124), (1640, 1160), (1420, 1162),
             (1310, 1154)], hex_rgb("#eef5ee"))

    base = add_static(base, st)

    # Movable element 01: stylised aurora ribbons (fully opaque poster shapes).
    aur = Painter()
    def ribbon(top_pts: Sequence[tuple[float, float]], bottom_pts: Sequence[tuple[float, float]], fill: str) -> None:
        aur.polygon_curve(top_pts, bottom_pts, hex_rgb(fill))

    # Outer dark-teal glow silhouettes.
    ribbon([(330, 564), (520, 432), (720, 352), (940, 356), (1150, 438), (1370, 472), (1580, 396), (1820, 320)],
           [(1820, 502), (1580, 584), (1370, 650), (1150, 608), (940, 526), (720, 510), (520, 584), (330, 688)], "#1c7f7e")
    # Main luminous curtains.
    ribbon([(400, 562), (560, 448), (728, 380), (916, 380), (1094, 464), (1300, 486), (1516, 398), (1740, 318)],
           [(1740, 428), (1516, 504), (1300, 566), (1094, 548), (916, 468), (728, 472), (560, 542), (400, 644)], "#57d8ac")
    ribbon([(520, 560), (650, 470), (788, 422), (906, 418), (1020, 490), (1170, 502), (1320, 444), (1440, 406)],
           [(1440, 476), (1320, 516), (1170, 566), (1020, 556), (906, 490), (788, 480), (650, 538), (520, 626)], "#9ff2ba")
    # Upper violet accent ribbon.
    aur.poly([(720, 312), (890, 282), (1080, 312), (1260, 300), (1430, 258), (1430, 296), (1260, 350),
              (1080, 372), (890, 336), (720, 364)], hex_rgb("#7a69c7"))
    aur.poly([(780, 318), (910, 298), (1050, 322), (1210, 308), (1310, 284), (1310, 302), (1210, 334),
              (1050, 348), (910, 322), (780, 342)], hex_rgb("#b7a6ef"))
    # Hanging light shafts (tapered vertical streamers).
    for x, top, length, col, w in [(552, 490, 180, "#75e8ba", 16), (718, 440, 240, "#a5f4bd", 20), (832, 430, 176, "#57d8ac", 14),
                                   (1000, 470, 205, "#9ff2ba", 18), (1128, 512, 155, "#4ccda4", 13), (1332, 470, 140, "#c7f6ce", 14),
                                   (1520, 436, 120, "#86ebc2", 12), (1640, 400, 105, "#5bd5ab", 10)]:
        aur.poly([(x - w / 2, top), (x + w / 2, top), (x + w * 0.25, top + length * 0.62), (x, top + length), (x - w * 0.25, top + length * 0.62)], hex_rgb(col))
    # A few bright specks inside the curtain.
    for _ in range(42):
        x = float(rng.uniform(430, 1700))
        y = float(rng.uniform(350, 590))
        aur.circle(x, y, float(rng.uniform(2, 4.5)), hex_rgb(str(rng.choice(["#e6ffe9", "#b9f5c0", "#7a69c7"]))))

    # Movable element 02: warm log cabin by the shore.
    cab = Painter()
    cx, cy = 1470, 1080
    # Ground shadow.
    cab.ellipse((cx - 214, cy + 104, cx + 220, cy + 156), hex_rgb("#698e8c"))
    # Stone foundation.
    cab.rrect((cx - 162, cy + 86, cx + 164, cy + 120), 10, hex_rgb("#53636a"))
    for sx in range(-140, 150, 44):
        cab.rrect((cx + sx, cy + 92, cx + sx + 32, cy + 112), 6, hex_rgb("#738087"))
    # Log walls (stacked rounded bars).
    wall_cols = ["#874c36", "#9b5a3f", "#8d5038", "#a16043", "#92543a", "#9c5d40"]
    for row, yy in enumerate(range(-44, 88, 23)):
        cab.rrect((cx - 156, cy + yy - 9, cx + 156, cy + yy + 12), 10, hex_rgb(wall_cols[row % len(wall_cols)]))
        cab.line([(cx - 146, cy + yy - 2), (cx + 146, cy + yy - 2)], hex_rgb("#b67453"), 3)
    # Interlocking log ends on corners.
    for yy in range(-44, 88, 23):
        cab.circle(cx - 156, cy + yy + 2, 11, hex_rgb("#b87954"))
        cab.circle(cx + 156, cy + yy + 2, 11, hex_rgb("#b87954"))
        cab.circle(cx - 156, cy + yy + 2, 5, hex_rgb("#6e3e2e"))
        cab.circle(cx + 156, cy + yy + 2, 5, hex_rgb("#6e3e2e"))
    # Roof: big triangle base, snow cap.
    cab.poly([(cx - 204, cy - 44), (cx, cy - 188), (cx + 204, cy - 44)], hex_rgb("#3e2e3a"))
    cab.poly([(cx - 204, cy - 44), (cx, cy - 188), (cx + 79, cy - 125), (cx - 70, cy - 92)], hex_rgb("#f1efe2"))
    cab.poly([(cx - 204, cy - 44), (cx - 150, cy - 44), (cx - 70, cy - 92), (cx - 112, cy - 78)], hex_rgb("#c6dfd8"))
    cab.poly([(cx, cy - 188), (cx + 204, cy - 44), (cx + 128, cy - 44), (cx + 74, cy - 98)], hex_rgb("#d7e9e1"))
    # Snow clumps on roof edge.
    cab.rrect((cx - 209, cy - 54, cx + 209, cy - 36), 10, hex_rgb("#eef5ee"))
    # Chimney and stylised smoke puffs.
    cab.rrect((cx + 92, cy - 160, cx + 132, cy - 92), 8, hex_rgb("#6d4c42"))
    cab.rrect((cx + 86, cy - 166, cx + 138, cy - 148), 8, hex_rgb("#f1efe2"))
    for px, py, r in [(150, -200, 20), (172, -240, 27), (160, -285, 34), (182, -330, 38), (160, -375, 30)]:
        cab.circle(cx + px, cy + py, r, hex_rgb("#9ac2bc"))
        cab.circle(cx + px - r * 0.2, cy + py - r * 0.18, r * 0.62, hex_rgb("#c6ded6"))
    # Warm windows.
    for wx in (-122, 54):
        cab.rrect((cx + wx - 10, cy - 14, cx + wx + 72, cy + 52), 10, hex_rgb("#3a2b2c"))
        cab.rrect((cx + wx - 2, cy - 6, cx + wx + 64, cy + 44), 7, hex_rgb("#ffd176"))
        cab.line([(cx + wx + 31, cy - 6), (cx + wx + 31, cy + 44)], hex_rgb("#8c5a3d"), 7)
        cab.line([(cx + wx - 2, cy + 19), (cx + wx + 64, cy + 19)], hex_rgb("#8c5a3d"), 7)
        # Warm glow lines inside.
        cab.line([(cx + wx + 12, cy + 32), (cx + wx + 24, cy + 8)], hex_rgb("#fff1b7"), 4)
    # Door with a wreath.
    cab.rrect((cx - 34, cy + 10, cx + 34, cy + 88), 8, hex_rgb("#3e2b2a"))
    cab.rrect((cx - 28, cy + 16, cx + 28, cy + 88), 6, hex_rgb("#7a4a32"))
    cab.circle(cx, cy + 36, 16, hex_rgb("#2f6b52"))
    cab.circle(cx, cy + 36, 9, hex_rgb("#7a4a32"))
    for ang in range(0, 360, 45):
        a = math.radians(ang)
        cab.circle(cx + 15 * math.cos(a), cy + 36 + 15 * math.sin(a), 3.6, hex_rgb("#d95d48"))
    cab.circle(cx + 22, cy + 66, 4.2, hex_rgb("#ffd176"))
    # Porch lamp.
    cab.line([(cx + 84, cy + 4), (cx + 84, cy + 26)], hex_rgb("#3e2b2a"), 4)
    cab.rrect((cx + 75, cy + 24, cx + 93, cy + 48), 7, hex_rgb("#ffda82"))
    cab.rrect((cx + 73, cy + 22, cx + 95, cy + 30), 4, hex_rgb("#3e2b2a"))
    # Snow drift at the door step.
    cab.ellipse((cx - 80, cy + 82, cx + 80, cy + 118), hex_rgb("#eef5ee"))

    # Movable element 03: red canoe in the foreground.
    can = Painter()
    kx, ky = 900, 1375
    can.ellipse((kx - 270, ky + 24, kx + 280, ky + 112), hex_rgb("#082c41"))
    for px, py, ww in [(-255, 62, 140), (110, 68, 160), (-184, 92, 112), (28, 102, 130), (195, 108, 80)]:
        can.line([(kx + px, ky + py), (kx + px + ww * 0.5, ky + py - 4), (kx + px + ww, ky + py)], hex_rgb("#3d8a8e"), 5)
    # Hull shape: long open canoe with upturned ends.
    hull = [(kx - 270, ky - 24), (kx - 210, ky + 22), (kx - 150, ky + 48), (kx + 150, ky + 48), (kx + 220, ky + 16),
            (kx + 278, ky - 34), (kx + 244, ky + 28), (kx + 172, ky + 72), (kx + 112, ky + 88), (kx - 112, ky + 88),
            (kx - 174, ky + 70), (kx - 236, ky + 26)]
    can.poly(hull, hex_rgb("#c94e43"))
    # Cream rim and inner dark opening.
    inner = [(kx - 238, ky - 16), (kx - 184, ky + 18), (kx - 132, ky + 36), (kx + 132, ky + 36), (kx + 190, ky + 10),
             (kx + 240, ky - 22), (kx + 192, ky + 2), (kx + 138, ky + 20), (kx - 138, ky + 20), (kx - 188, ky + 4)]
    can.poly(inner, hex_rgb("#58362f"))
    can.line([(kx - 262, ky - 8), (kx - 210, ky + 34), (kx - 110, ky + 72), (kx + 110, ky + 72), (kx + 178, ky + 58),
              (kx + 246, ky + 14), (kx + 272, ky - 18)], hex_rgb("#f2dfbb"), 9)
    can.line([(kx - 220, ky + 52), (kx - 122, ky + 82), (kx + 122, ky + 82), (kx + 190, ky + 60)], hex_rgb("#e28a63"), 4)
    # Two wooden thwarts.
    can.rrect((kx - 122, ky + 16, kx - 96, ky + 34), 4, hex_rgb("#c89b62"))
    can.rrect((kx + 48, ky + 16, kx + 74, ky + 34), 4, hex_rgb("#c89b62"))
    # Paddle resting across the gunwales.
    can.line([(kx - 212, ky - 2), (kx + 162, ky + 32)], hex_rgb("#c99358"), 10)
    can.poly([(kx + 160, ky + 24), (kx + 258, ky + 8), (kx + 312, ky + 26), (kx + 290, ky + 56), (kx + 244, ky + 54), (kx + 158, ky + 42)], hex_rgb("#e6b778"))
    can.line([(kx + 178, ky + 32), (kx + 276, ky + 32)], hex_rgb("#b7814c"), 4)
    can.circle(kx - 215, ky + 8, 5, hex_rgb("#f6dfb2"))
    # Bow rope curl.
    can.arc((kx - 312, ky - 18, kx - 250, ky + 34), 40, 300, hex_rgb("#f2dfbb"), 6)

    layers = [("01", "Aurora Curtains", aur.finish()), ("02", "Warm Log Cabin", cab.finish()),
              ("03", "Red Canoe", can.finish())]
    orig = composite(base, [arr for _, _, arr in layers])
    layer_specs = []
    for z, (idx, title, arr) in enumerate(layers):
        layer_specs.append({"index": int(idx), "title": title, "z": z, "mask": arr[..., 3] > 0})
    return {
        "id": "03", "slug": "aurora_lake", "name": "Aurora Lake", "title_zh": "极光湖畔",
        "tagline": "Green-violet aurora ribbons over a mountain lake, with a snow-capped cabin and red canoe.",
        "palette": palette, "original": orig, "layers": layer_specs, "dilate_px": 10,
        "notes": "Neutral procedural demo; base is derived by running the configured local inpainting provider on the original with the element masks (provider recorded in pipeline_report.json; not an independent background render).",
    }


def build_demo_artworks() -> list[dict[str, Any]]:
    """Build all three synthetic demo designs in deterministic order."""

    return [build_sunrise_ridge(), build_moon_harbor(), build_aurora_lake()]
