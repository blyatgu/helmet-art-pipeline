# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Exercised on a neutral public fixture by examples/production_movable.py and tests/test_production_movable.py;
# private artwork, prompt text and model weights are not shipped.
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""把movable资产与工作台源码打包为单文件 HTML（数据、脚本、样式全部内嵌，可离线双击打开）。

The workbench front end is the public ``web/workbench`` source
(``template.html`` / ``app.css`` / ``app.js``).  ``HELMET_WORKBENCH_SRC`` can
override that directory, or a ``workbench_src`` folder may sit beside this
script.  ``HELMET_WORKSPACE`` / ``HELMET_MOVABLE_DIR`` point the builder at a
writable fixture workspace so the repository checkout is not modified.
"""
from __future__ import annotations

import base64
import io
import json
import os
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
_DEFAULT_ROOT = HERE.parents[2] if len(HERE.parents) > 2 else HERE.parent
ROOT = Path(os.environ.get("HELMET_WORKSPACE") or _DEFAULT_ROOT).resolve()
DATA_DIR = Path(os.environ.get("HELMET_MOVABLE_DIR") or HERE).resolve()
WORK = DATA_DIR / "work"
STAGE = WORK / "staging"
ASSETS = STAGE / "movable"


def resolve_source() -> Path:
    env = os.environ.get("HELMET_WORKBENCH_SRC", "").strip()
    if env:
        return Path(env).resolve()
    for candidate in (HERE / "workbench_src", DATA_DIR / "workbench_src", _DEFAULT_ROOT / "web" / "workbench"):
        if (candidate / "app.js").is_file():
            return candidate.resolve()
    return (_DEFAULT_ROOT / "web" / "workbench").resolve()


SRC = resolve_source()
SRC_MASTER = ROOT / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series" / "composition_src"
OUT = STAGE / "movable_workbench.html"


def data_uri(raw: bytes, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")


def main() -> None:
    missing = [name for name in ("template.html", "app.css", "app.js") if not (SRC / name).is_file()]
    if missing:
        raise SystemExit(
            f"workbench source {SRC} is missing {', '.join(missing)}; set HELMET_WORKBENCH_SRC to "
            "the public web/workbench directory (or place a workbench_src copy beside this script)."
        )
    manifest = json.loads((WORK / "assets_manifest.json").read_text(encoding="utf-8"))
    designs = []
    for d in manifest["designs"]:
        i = int(d["id"])
        base_raw = (ASSETS / d["base"]["file"]).read_bytes()
        orig = Image.open(SRC_MASTER / f"hr{i}.png").convert("RGB").resize((1400, 1120), Image.Resampling.LANCZOS)
        buf = io.BytesIO(); orig.save(buf, "JPEG", quality=86, optimize=True, subsampling=1)
        rec = {"id": d["id"], "name": d["name"], "baseSrc": data_uri(base_raw, "image/png"),
               "origSrc": data_uri(buf.getvalue(), "image/jpeg"), "layers": []}
        for l in sorted(d["layers"], key=lambda x: x["z"]):
            raw = (ASSETS / l["file"]).read_bytes()
            im = Image.open(io.BytesIO(raw)).convert("RGBA")
            im.thumbnail((110, 90), Image.Resampling.LANCZOS)
            tb = io.BytesIO(); im.save(tb, "PNG", optimize=True)
            rec["layers"].append({"id": l["id"], "index": l["index"], "title": l["title"], "z": l["z"],
                                  "size_px": l["size_px"], "src": data_uri(raw, "image/png"),
                                  "thumb": data_uri(tb.getvalue(), "image/png"), "default": l["default"]})
        designs.append(rec)
    wb = {"app": "movable_workbench", "version": "2026-12-22", "canvas": [2000, 1600],
          "note": "右侧主图 3 个主要图案元素为独立透明图层；底图为局部补全结果；全部图像内嵌。", "designs": designs}
    data_js = "window.__WB_DATA__ = " + json.dumps(wb, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + ";\n"
    css = (SRC / "app.css").read_text(encoding="utf-8")
    js = (SRC / "app.js").read_text(encoding="utf-8")
    tpl = (SRC / "template.html").read_text(encoding="utf-8")
    if "/*__APP_CSS__*/" not in tpl or "/*__APP_JS__*/" not in tpl:
        raise SystemExit(f"workbench template {SRC / 'template.html'} is missing /*__APP_CSS__*/ or /*__APP_JS__*/ placeholders")
    html = tpl.replace("/*__APP_CSS__*/", css).replace("/*__APP_JS__*/", data_js + js)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"[built] {OUT.name}: {OUT.stat().st_size/1e6:.2f} MB, designs={len(designs)}, layers={sum(len(d['layers']) for d in designs)}, src={SRC.name}", flush=True)


if __name__ == "__main__":
    main()
