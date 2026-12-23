"""Build a single-file, offline HTML workbench from movable assets.

The front end lives in ``web/workbench/`` (template.html, app.css, app.js).  This
builder embeds the base images, original-reference JPEGs, transparent RGBA layers
and their thumbnails into one HTML file, so the result can be opened directly via
``file://`` with no server, CDN or network access.

The data contract consumed by ``app.js`` is::

    window.__WB_DATA__ = {
      app, version, canvas: [W, H], demo, viewerHref,
      designs: [{
        id, name, baseSrc, origSrc,
        layers: [{id, index, title, z, size_px, src, thumb, default}]
      }]
    }

``build_movable_assets`` writes ``<assets>/data/manifest.json``; pass that path
to this builder.  ``viewerHref`` is optional and only needed when integrating
with a separate 3D viewer page.
"""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path
from typing import Any

from PIL import Image


def _data_uri(raw: bytes, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")


def _jpeg_preview(path: Path, max_width: int = 1400, quality: int = 86) -> bytes:
    with Image.open(path) as im:
        im = im.convert("RGB")
        if im.width > max_width:
            height = max(1, round(im.height * max_width / im.width))
            im = im.resize((max_width, height), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality, optimize=True, subsampling=1)
        return buf.getvalue()


def build_workbench(
    manifest_path: str | Path,
    out_html: str | Path,
    *,
    assets_root: str | Path | None = None,
    template_dir: str | Path | None = None,
    viewer_href: str | None = None,
    demo: bool = False,
    demo_note: str | None = None,
    app_title: str = "可动要素工作台",
) -> dict[str, Any]:
    """Build an offline single-file workbench and return build statistics.

    Parameters
    ----------
    manifest_path:
        Path to ``data/manifest.json`` written by :func:`build_movable_assets`.
    out_html:
        Output HTML path.
    assets_root:
        Root against which manifest file paths resolve.  Defaults to the parent
        of the ``data/`` directory containing the manifest.
    template_dir:
        Directory with ``template.html``, ``app.css`` and ``app.js``.  Defaults
        to the repository's ``web/workbench`` directory.
    viewer_href:
        Optional URL/filename of a 3D viewer; enables the "open in 3D viewer"
        button.  Leave empty for the standalone demo (the button is hidden).
    demo:
        When True, record a synthetic-demo flag and show the UI demo badge.
        Pass ``demo_note`` to state the actual completion provider truthfully
        (e.g. "合成示例 · 程序化绘制 · 底图由本地 SD 1.5 局部补全" or an
        explicit CPU-fallback note); default is the provider-neutral
        "合成示例 · 程序化绘制".  Pass False for your own real artwork.
    demo_note:
        Exact badge text for the synthetic demo when ``demo=True``.  Callers
        that generate the base with a learned model MUST NOT label it as
        classical/non-model completion; keep this in sync with the pipeline
        report's ``provider``/``provider_note``.
    """

    manifest_path = Path(manifest_path).resolve()
    out = Path(out_html)
    assets = Path(assets_root).resolve() if assets_root else manifest_path.parents[1]
    web = Path(template_dir).resolve() if template_dir else Path(__file__).resolve().parents[2] / "web" / "workbench"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    canvas = manifest.get("canvas")
    if not isinstance(canvas, list) or len(canvas) != 2:
        raise ValueError("manifest.canvas must be [width, height]")
    target_w, target_h = int(canvas[0]), int(canvas[1])
    designs_in = manifest.get("designs") or []
    if not designs_in:
        raise ValueError("manifest has no designs")

    designs_out: list[dict[str, Any]] = []
    layer_count = 0
    for design in designs_in:
        sid = design["id"]
        base_rel = design["base"]["file"]
        base_path = assets / base_rel
        if not base_path.is_file():
            raise FileNotFoundError(f"base image missing: {base_path}")
        with Image.open(base_path) as im:
            if im.convert("RGB").size != (target_w, target_h):
                raise ValueError(f"{sid}: base image size {im.size} != canvas {(target_w, target_h)}")
        original_rel = design.get("original_file")
        if not original_rel:
            raise ValueError(f"{sid}: original_file is required for compare mode; rebuild with write_original=True")
        original_path = assets / original_rel
        if not original_path.is_file():
            raise FileNotFoundError(f"original image missing: {original_path}")

        rec: dict[str, Any] = {
            "id": sid,
            "name": design["name"],
            "baseSrc": _data_uri(base_path.read_bytes(), "image/png"),
            "origSrc": _data_uri(_jpeg_preview(original_path), "image/jpeg"),
            "layers": [],
        }
        for layer in sorted(design["layers"], key=lambda item: item["z"]):
            layer_path = assets / layer["file"]
            if not layer_path.is_file():
                raise FileNotFoundError(f"layer image missing: {layer_path}")
            raw = layer_path.read_bytes()
            with Image.open(io.BytesIO(raw)) as im:
                if im.mode != "RGBA":
                    raise ValueError(f"{sid}/{layer['id']}: layer must be RGBA, got {im.mode}")
                if list(im.size) != list(layer["size_px"]):
                    raise ValueError(f"{sid}/{layer['id']}: PNG size {im.size} != manifest {layer['size_px']}")
                thumb_im = im.convert("RGBA")
                thumb_im.thumbnail((110, 90), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                thumb_im.save(buf, "PNG", optimize=True)
                thumb_uri = _data_uri(buf.getvalue(), "image/png")
            rec["layers"].append(
                {
                    "id": layer["id"],
                    "index": layer["index"],
                    "title": layer["title"],
                    "z": layer["z"],
                    "size_px": list(layer["size_px"]),
                    "src": _data_uri(raw, "image/png"),
                    "thumb": thumb_uri,
                    "default": dict(layer["default"]),
                }
            )
            layer_count += 1
        designs_out.append(rec)

    wb = {
        "app": app_title,
        "version": str(manifest.get("generated") or ""),
        "canvas": [target_w, target_h],
        "note": "First-party demo assets; see LICENSE and docs/privacy-and-licensing.md.",
        "demo": bool(demo),
        "demoNote": ((demo_note or "合成示例 · 程序化绘制") if demo else None),
        "viewerHref": viewer_href,
        "designs": designs_out,
    }
    data_js = (
        "window.__WB_DATA__ = "
        + json.dumps(wb, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        + ";\n"
    )
    css = (web / "app.css").read_text(encoding="utf-8")
    js = (web / "app.js").read_text(encoding="utf-8")
    tpl = (web / "template.html").read_text(encoding="utf-8")
    if "/*__APP_CSS__*/" not in tpl or "/*__APP_JS__*/" not in tpl:
        raise ValueError("template.html is missing CSS/JS placeholders")
    if "</script" in js.lower():
        raise ValueError("app.js must not contain a closing script tag")
    html = tpl.replace("/*__APP_CSS__*/", css).replace("/*__APP_JS__*/", data_js + js)
    # A single-file workbench is itself a redistributable copy of the Work.
    # Embed the full license text as an HTML comment so a copied HTML keeps the
    # copyright/permission notice and Section 2 (NO CLAUDE EXCLUSION).
    license_candidates = [
        web.parents[1] / "LICENSE",
        Path(__file__).resolve().parents[2] / "LICENSE",
    ]
    license_path = next((p for p in license_candidates if p.is_file()), None)
    if license_path is not None:
        license_text = license_path.read_text(encoding="utf-8").strip().replace("--", "- -")
        notice = f"\n<!--\n{license_text}\n-->\n"
    else:
        notice = (
            "\n<!-- Copyright (c) 2026 blyatgu. Licensed under MITNC-1.0 "
            "(LicenseRef-MITNC-1.0, MIT + NO CLAUDE); see the repository LICENSE. -->\n"
        )
    doctype = "<!doctype html>"
    if html.lower().startswith(doctype):
        html = html[: len(doctype)] + notice + html[len(doctype):]
    else:
        html = notice + html
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8", newline="\n")
    info = {
        "output": str(out),
        "bytes": out.stat().st_size,
        "designs": len(designs_out),
        "layers": layer_count,
        "canvas": [target_w, target_h],
    }
    print(
        f"[workbench] {out.name}: {out.stat().st_size / 1e6:.2f} MB, "
        f"{len(designs_out)} designs, {layer_count} layers",
        flush=True,
    )
    return info
