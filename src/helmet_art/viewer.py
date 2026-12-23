"""Build a single-file, offline neutral 3D preview host from equirectangular textures.

The front end lives in ``web/viewer_host/`` (``template.html``, ``app.css`` and
``app.js``).  This builder embeds every design's 2:1 equirectangular texture as
a downsized JPEG data URI (at most 1400 px wide), inlines the stylesheet and the
native JavaScript, and appends the full MITNC-1.0 license as an HTML comment, so
a single ``viewer.html`` can be opened directly via ``file://`` with no server,
CDN, web font, image host or network access.

Public API
----------
``build_viewer(designs, out_html, *, workbench_href="workbench.html",
title="可动要素 3D 预览") -> dict``

``designs`` is a non-empty sequence of mappings::

    {"id": "01", "name": "Sunrise Ridge", "texture": Path | bytes}

``texture`` is a 2:1 equirectangular rollout (PNG / JPEG, opaque RGB expected).
The centre column ``u = 0.5`` is mapped to the front centre seam of a neutral
ellipsoid shell.  Non-2:1 inputs are accepted but reported in ``warnings`` and
stretched over the shell; the intended input is strictly 2:1.

The generated page talks to a sibling ``workbench.html`` (built by
:func:`helmet_art.workbench.build_workbench` with ``viewer_href="viewer.html"``)
through the ``movable-workbench:*`` postMessage protocol used by
``web/workbench/app.js``.  Keep both HTML files in the same output directory.
"""

from __future__ import annotations

import base64
import html as _html
import io
import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from PIL import Image, UnidentifiedImageError

DEFAULT_TITLE = "可动要素 3D 预览"
_SHELL_SUFFIX = "（中性壳面）"
_MAX_TEXTURE_WIDTH = 1400
_JPEG_QUALITY = 86
_TEMPLATE_TOKENS = (
    "__VIEWER_HEADING__",
    "/*__VIEWER_CSS__*/",
    "/*__VIEWER_DATA__*/",
    "/*__VIEWER_JS__*/",
)
_EMPTY_LICENSE_NOTICE = (
    "\n<!-- Copyright (c) 2026 blyatgu. Licensed under MITNC-1.0 "
    "(LicenseRef-MITNC-1.0, MIT + NO CLAUDE); see the repository LICENSE. -->\n"
)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _data_uri(raw: bytes, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")


def _read_texture(value: Any, design_id: str) -> bytes:
    """Return the raw bytes for a texture given as a path, bytes or bytearray."""
    if isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
        if not raw:
            raise ValueError(f"design {design_id}: texture bytes are empty")
        return raw
    if isinstance(value, (str, Path)):
        path = Path(value)
        if not path.is_file():
            raise FileNotFoundError(f"design {design_id}: texture file not found: {path}")
        raw = path.read_bytes()
        if not raw:
            raise ValueError(f"design {design_id}: texture file is empty: {path}")
        return raw
    raise TypeError(
        f"design {design_id}: texture must be a path or bytes, got {type(value).__name__}"
    )


def _encode_texture(raw: bytes, design_id: str) -> dict[str, Any]:
    """Downsample to <=1400 px wide JPEG; return payload, size and source aspect."""
    try:
        with Image.open(io.BytesIO(raw)) as im:
            im.load()
            source_size = (int(im.width), int(im.height))
            rgb = im.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError(f"design {design_id}: texture is not a readable image ({exc})") from exc
    if source_size[0] < 2 or source_size[1] < 1:
        raise ValueError(f"design {design_id}: texture is too small: {source_size}")
    if rgb.width > _MAX_TEXTURE_WIDTH:
        new_h = max(1, round(rgb.height * _MAX_TEXTURE_WIDTH / rgb.width))
        rgb = rgb.resize((_MAX_TEXTURE_WIDTH, new_h), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    rgb.save(
        buf,
        "JPEG",
        quality=_JPEG_QUALITY,
        optimize=True,
        subsampling=1,
        progressive=False,
    )
    payload = buf.getvalue()
    return {
        "payload": payload,
        "width": int(rgb.width),
        "height": int(rgb.height),
        "source_size": source_size,
        "aspect": round(source_size[0] / source_size[1], 4),
    }


def _json_for_script(obj: Any) -> str:
    """Serialise JSON for an inline <script> block without HTML/script breakout."""
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    # Close-tag safe: no literal "<" survives, so names containing "</script>" or
    # "<img onerror=...>" can never become markup.  JSON.parse handles \uXXXX.
    text = text.replace("</", "<\\/")
    text = text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    text = text.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return text


def _license_comment(web_dir: Path | None = None) -> tuple[str, bool]:
    """Return ``(html_comment, is_full_license)`` for the embedded notice.

    Reads the repository LICENSE (same approach as :mod:`helmet_art.workbench`):
    the repo root is ``Path(__file__).resolve().parents[2]``; when a custom
    template directory is used we also look at its parent (``web/`` -> repo root)
    and at the template directory itself.
    """
    candidates: list[Path] = []
    if web_dir is not None:
        candidates += [web_dir.parents[1] / "LICENSE", web_dir.parent / "LICENSE", web_dir / "LICENSE"]
    candidates.append(Path(__file__).resolve().parents[2] / "LICENSE")
    seen: set[Path] = set()
    for candidate in candidates:
        try:
            key = candidate.resolve()
        except OSError:
            continue
        if key in seen:
            continue
        seen.add(key)
        if candidate.is_file():
            text = candidate.read_text(encoding="utf-8").strip().replace("--", "- -")
            if text:
                return f"\n<!--\n{text}\n-->\n", True
    return _EMPTY_LICENSE_NOTICE, False


# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------
def build_viewer(
    designs: Sequence[Mapping[str, Any]],
    out_html: str | Path,
    *,
    workbench_href: str = "workbench.html",
    title: str = DEFAULT_TITLE,
    template_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Build the self-contained neutral-shell viewer HTML and return build stats.

    Parameters
    ----------
    designs:
        Non-empty sequence of ``{"id", "name", "texture"}`` mappings.  ``id``
        values must be unique; ``texture`` is a 2:1 equirectangular rollout given
        as a path or raw image bytes.  Textures are downsampled to at most
        1400 px wide and embedded as JPEG data URIs.
    out_html:
        Output HTML path.  Parent directories are created.
    workbench_href:
        Relative URL of the sibling workbench page opened inside the iframe
        overlay (``?embed=1&design=<id>`` is appended at runtime).  Default
        ``"workbench.html"``; keep it in the same directory as the viewer.
    title:
        Page heading.  “（中性壳面）” is appended unless the title already
        mentions “中性壳面”; the default yields “可动要素 3D 预览（中性壳面）”.
    template_dir:
        Optional override for ``web/viewer_host`` (used by tests / custom
        themes).  Defaults to the repository's ``web/viewer_host`` directory.

    Returns
    -------
    dict
        ``output``, ``bytes``, ``designs`` (count), ``title``,
        ``workbench_href``, ``texture_bytes``, ``items`` (per-design metadata),
        ``license_embedded`` (True when the full LICENSE text was inlined) and
        ``warnings``.
    """
    if isinstance(designs, (str, bytes, Mapping)) or not isinstance(designs, Sequence):
        raise TypeError("designs must be a non-empty sequence of mappings")
    if len(designs) == 0:
        raise ValueError("designs must contain at least one design")

    out = Path(out_html)
    web = (
        Path(template_dir).resolve()
        if template_dir is not None
        else Path(__file__).resolve().parents[2] / "web" / "viewer_host"
    )
    tpl_path = web / "template.html"
    css_path = web / "app.css"
    js_path = web / "app.js"
    for required in (tpl_path, css_path, js_path):
        if not required.is_file():
            raise FileNotFoundError(f"viewer template asset missing: {required}")
    tpl = tpl_path.read_text(encoding="utf-8")
    css = css_path.read_text(encoding="utf-8")
    js = js_path.read_text(encoding="utf-8")
    if "</script" in js.lower():
        raise ValueError("app.js must not contain a closing script tag")
    if "</style" in css.lower():
        raise ValueError("app.css must not contain a closing style tag")
    for token in _TEMPLATE_TOKENS:
        if token not in tpl:
            raise ValueError(f"template.html is missing the {token} placeholder")

    workbench_href = str(workbench_href or "workbench.html").strip() or "workbench.html"
    title_text = str(title or "").strip() or DEFAULT_TITLE
    heading = title_text if "中性壳面" in title_text else title_text + _SHELL_SUFFIX

    warnings: list[str] = []
    items: list[dict[str, Any]] = []
    designs_out: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    total_texture_bytes = 0
    for index, design in enumerate(designs):
        if not isinstance(design, Mapping):
            raise TypeError(f"designs[{index}] must be a mapping, got {type(design).__name__}")
        if "id" not in design:
            raise ValueError(f"designs[{index}] is missing 'id'")
        if "texture" not in design:
            raise ValueError(f"designs[{index}] ({design.get('id')!r}) is missing 'texture'")
        sid = str(design["id"]).strip()
        if not sid:
            raise ValueError(f"designs[{index}] has an empty 'id'")
        if sid in seen_ids:
            raise ValueError(f"duplicate design id: {sid!r}")
        seen_ids.add(sid)
        raw_name = design.get("name")
        name = str(raw_name) if raw_name not in (None, "") else sid
        raw = _read_texture(design["texture"], sid)
        enc = _encode_texture(raw, sid)
        if abs(enc["aspect"] - 2.0) > 0.02:
            msg = (
                f"design {sid}: texture aspect {enc['aspect']:.3f} is not 2:1; "
                "an equirectangular 2:1 rollout is expected and the shell mapping will stretch it"
            )
            warnings.append(msg)
            print(f"[viewer] warning: {msg}", flush=True)
        uri = _data_uri(enc["payload"], "image/jpeg")
        total_texture_bytes += len(enc["payload"])
        designs_out.append(
            {
                "id": sid,
                "name": name,
                "texture": uri,
                "width": enc["width"],
                "height": enc["height"],
                "sourceWidth": enc["source_size"][0],
                "sourceHeight": enc["source_size"][1],
            }
        )
        items.append(
            {
                "id": sid,
                "name": name,
                "width": enc["width"],
                "height": enc["height"],
                "source_size": list(enc["source_size"]),
                "texture_bytes": len(enc["payload"]),
                "aspect": enc["aspect"],
            }
        )

    payload = {
        "app": "helmet-art-viewer",
        "version": "1",
        "title": heading,
        "workbenchHref": workbench_href,
        "license": "LicenseRef-MITNC-1.0",
        "designs": designs_out,
    }
    data_js = "window.__VIEWER_DATA__ = " + _json_for_script(payload) + ";\n"
    mapping = {
        "__VIEWER_HEADING__": _html.escape(heading, quote=True),
        "/*__VIEWER_CSS__*/": css,
        "/*__VIEWER_DATA__*/": data_js,
        "/*__VIEWER_JS__*/": js,
    }
    pattern = re.compile("|".join(re.escape(token) for token in _TEMPLATE_TOKENS))
    html = pattern.sub(lambda m: mapping[m.group(0)], tpl)

    # A single-file viewer is itself a redistributable copy of the Work: embed the
    # full license (copyright + permission + Section 2 NO CLAUDE EXCLUSION) right
    # after the doctype, exactly like the workbench builder does.
    notice, license_embedded = _license_comment(web)
    doctype = "<!doctype html>"
    if html.lower().startswith(doctype):
        html = html[: len(doctype)] + notice + html[len(doctype):]
    else:
        html = notice + html

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8", newline="\n")
    size = out.stat().st_size
    info: dict[str, Any] = {
        "output": str(out),
        "bytes": size,
        "designs": len(designs_out),
        "title": heading,
        "workbench_href": workbench_href,
        "texture_bytes": total_texture_bytes,
        "items": items,
        "license_embedded": license_embedded,
        "warnings": warnings,
    }
    print(
        f"[viewer] {out.name}: {size / 1e6:.2f} MB, {len(designs_out)} designs "
        f"({total_texture_bytes / 1e3:.0f} kB embedded JPEG), workbench={workbench_href}",
        flush=True,
    )
    return info


__all__ = ["DEFAULT_TITLE", "build_viewer"]
