# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Exercised on a neutral public fixture by examples/production_movable.py and tests/test_production_movable.py;
# private artwork, prompt text and model weights are not shipped.
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
# -*- coding: utf-8 -*-
"""整合新版三维查看器：

1. 将旧查看器内嵌的 200 张 900px 分片贴图替换为当前「原色分片」（02–05 已做中缝过渡）缩略图；
2. 将旧 2D 兜底装配图 R/L/T 同步为当前 装配_右侧/左侧/顶部；
3. 隐藏旧的“构图编辑”（假 SVG 图标示意图），接入真实“movable_workbench”全屏浮层；
4. 支持 ?design=0x 直接定位，暴露 window.__HELMET_VIEWER__ 供验收脚本读取状态。

旧查看器文件只读不改；输出到 work/staging/五款非对称头盔_三维查看器.html。

For a public, redistributable end-to-end check, set ``HELMET_VIEWER_FIXTURE``
to a neutral fixture HTML (see ``examples/production/viewer_fixture.html``).
The fixture only supplies the original viewer's embedding markers, the 200
texture keys and the 15 fallback placeholders; everything below still reads
real ``deliveries/`` textures, re-encodes them, updates both data blocks,
patches the integration UI and writes the final offline HTML and report.
``HELMET_WORKSPACE`` / ``HELMET_MOVABLE_DIR`` relocate inputs and outputs.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
import numpy as np

HERE = Path(__file__).resolve().parent
_DEFAULT_ROOT = HERE.parents[2] if len(HERE.parents) > 2 else HERE.parent
ROOT = Path(os.environ.get("HELMET_WORKSPACE") or _DEFAULT_ROOT).resolve()
DATA_DIR = Path(os.environ.get("HELMET_MOVABLE_DIR") or HERE).resolve()
WORK = DATA_DIR / "work"
STAGE = WORK / "staging"
OLD_DIR = ROOT / "artwork_data" / "custom_art" / "shell_atlas" / "review" / "artwork_series" / "deliveries"
OLD_HTML = Path(os.environ.get("HELMET_VIEWER_FIXTURE") or (OLD_DIR / "三维查看器" / "五款非对称头盔_三维查看器.html")).resolve()
OUT = STAGE / "五款非对称头盔_三维查看器.html"
AUDIT = WORK / "qa_images"
EVID = STAGE / "验收证据"
NAMES = {"01": "design_01", "02": "design_02", "03": "design_03", "04": "design_04", "05": "design_05"}


def ui_font(size: int):
    """Best-effort label font: Windows/Linux system fonts, then Pillow's default."""
    candidates = []
    override = os.environ.get("HELMET_FONT", "").strip()
    if override:
        candidates.append(override)
    candidates += [
        "C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/arial.ttf", "DejaVuSans.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return path.name


def data_uri(raw: bytes, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")


def jpeg_bytes(im: Image.Image, quality=88) -> bytes:
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "JPEG", quality=quality, optimize=True, subsampling=1)
    return buf.getvalue()


def main() -> None:
    EVID.mkdir(parents=True, exist_ok=True); AUDIT.mkdir(parents=True, exist_ok=True)
    if not OLD_HTML.is_file():
        raise SystemExit(
            f"viewer source HTML not found: {OLD_HTML}; set HELMET_VIEWER_FIXTURE to "
            "examples/production/viewer_fixture.html (or another compatible viewer)."
        )
    s = OLD_HTML.read_text(encoding="utf-8")

    # ---------- 1. 解析旧嵌入并重新生成 ----------
    m_emb = re.search(r"const embeddedAsymAssets=(\{.*?\});\nconst fallbackAssets=", s, re.S)
    assert m_emb, "找不到 embeddedAsymAssets"
    old_emb = json.loads(m_emb.group(1))
    assert len(old_emb) == 200, len(old_emb)
    new_emb = {}
    stats = []
    old_imgs = {}
    new_imgs = {}
    for key, old_val in old_emb.items():
        style = key[:2]; pieces = key.split("/")
        kind, fname = pieces[1], pieces[2]
        src = OLD_DIR / f"{style}_{NAMES[style]}" / kind / "原色分片" / fname
        im = Image.open(src).convert("RGB")
        w = 900; h = max(1, round(im.height * w / im.width))
        small = im.resize((w, h), Image.Resampling.LANCZOS)
        raw = jpeg_bytes(small, quality=90)
        new_emb[key] = data_uri(raw, "image/jpeg")
        # 与旧嵌入对比（仅统计，不参与输出）
        old_im = Image.open(io.BytesIO(base64.b64decode(old_val.split(",", 1)[1]))).convert("RGB")
        old_arr = np.array(old_im).astype(np.int16); new_arr = np.array(small).astype(np.int16)
        if old_arr.shape == new_arr.shape:
            diff = np.abs(old_arr - new_arr).astype(np.uint8)
            md = diff.max(axis=2)
            stats.append({"key": key, "sha1": __import__("hashlib").sha1(raw).hexdigest()[:12], "size": [w, h],
                          "old_size": [old_im.width, old_im.height], "mae": round(float(diff.mean()), 3),
                          "pixels_gt20": int((md > 20).sum()), "pixels_gt50": int((md > 50).sum())})
        else:
            stats.append({"key": key, "size": [w, h], "old_size": [old_im.width, old_im.height], "shape_mismatch": True})
        if style == "02" and fname in ("H02R.png", "H02L.png"):
            old_imgs[fname] = old_im; new_imgs[fname] = small
    sig = sorted([x for x in stats if x.get("mae", 0) > 1.5 or x.get("pixels_gt20", 0) > 2000], key=lambda x: -(x.get("mae", 0)))
    print(f"[embedded] 200 textures rebuilt; significant diffs vs old: {len(sig)}", flush=True)
    for x in sig[:30]:
        print("   ", x["key"], "mae", x.get("mae"), "px>20", x.get("pixels_gt20"), flush=True)

    # 中缝更新对比图（02 H02R/H02L）
    panels = []
    for fname in ("H02R.png", "H02L.png"):
        a = old_imgs[fname]; b = new_imgs[fname]
        d = np.abs(np.array(a).astype(np.int16) - np.array(b).astype(np.int16)).astype(np.uint8)
        d = np.clip(d.astype(np.float32) * 6, 0, 255).astype(np.uint8)
        panels += [(a, f"旧内嵌 {fname}"), (b, "新内嵌（当前原色分片 900px）"), (Image.fromarray(d), "差异 ×6（主要在中缝侧）")]
    pw = 840; ph = 0
    rows = []
    for im, lab in panels:
        hh = round(im.height * pw / im.width); rows.append((im.resize((pw, hh), Image.Resampling.LANCZOS), lab, hh)); ph = max(ph, hh)
    sheet = Image.new("RGB", (pw * 2 + 12, (ph + 30) * 3), "#1c1c1c"); dr = ImageDraw.Draw(sheet); f = ui_font(20)
    for i, (im, lab, hh) in enumerate(rows):
        col = 0 if i < 3 else 1; row = i % 3
        x = col * (pw + 12); y = row * (ph + 30)
        sheet.paste(im, (x, y + 28)); dr.text((x + 6, y + 3), lab, font=f, fill="white")
    sheet.save(EVID / "中缝贴图更新对比_02.jpg", quality=93)

    # ---------- 2. 兜底装配图 R/L/T 更新 ----------
    m_fb = re.search(r"const fallbackAssets=(\{.*?\});\nconst largeElements=", s, re.S)
    assert m_fb, "找不到 fallbackAssets"
    old_fb = json.loads(m_fb.group(1))
    new_fb = {}; fb_stats = []
    for style in NAMES:
        d = OLD_DIR / f"{style}_{NAMES[style]}"
        new_fb[style] = {}
        for view, fname in [("R", "装配_右侧.jpg"), ("L", "装配_左侧.jpg"), ("T", "装配_顶部.jpg")]:
            im = Image.open(d / fname).convert("RGB").resize((900, 793), Image.Resampling.LANCZOS)
            raw = jpeg_bytes(im, quality=88)
            new_fb[style][view] = data_uri(raw, "image/jpeg")
            old_im = Image.open(io.BytesIO(base64.b64decode(old_fb[style][view].split(",", 1)[1]))).convert("RGB")
            if old_im.size == im.size:
                mae = float(np.abs(np.array(old_im).astype(np.int16) - np.array(im).astype(np.int16)).mean())
                fb_stats.append({"style": style, "view": view, "source": fname, "mae_vs_old": round(mae, 2)})
    print("[fallback] updated 15 images:", [(x["style"], x["view"], x["mae_vs_old"]) for x in fb_stats], flush=True)

    # ---------- 3. 替换数据段 ----------
    emb_json = json.dumps(new_emb, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    fb_json = json.dumps(new_fb, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    # 从后往前替换，避免偏移错乱
    s = s[:m_fb.start(1)] + fb_json + s[m_fb.end(1):]
    # 重新定位 embedded（位于 fallback 前，不受影响）
    m_emb = re.search(r"const embeddedAsymAssets=(\{.*?\});\nconst fallbackAssets=", s, re.S)
    s = s[:m_emb.start(1)] + emb_json + s[m_emb.end(1):]

    # ---------- 4. 文案/入口/样式/脚本注入 ----------
    def repl_once(old, new, label):
        nonlocal s
        assert s.count(old) == 1, f"{label} 匹配到 {s.count(old)} 次"
        s = s.replace(old, new, 1)

    repl_once("<span>主壳 24 片　帽檐 16 片　｜　五款方案 · 模型与贴图已内嵌 · 可离线使用</span>",
              "<span>主壳 24 片　帽檐 16 片　｜　贴图已含中缝优化 · 可动工作台已接入 · 可离线使用</span>", "header span")
    repl_once('<button type="button" id="openElementEditor">构图编辑</button>',
              '<button type="button" id="openElementEditor" aria-hidden="true" tabindex="-1">构图编辑</button><button type="button" id="openWorkbench" title="打开真实透明图层工作台：显隐 / 拖动 / 旋转 / 导出">movable_workbench</button>', "workbench button")
    repl_once('<p class="guide">本页为单文件离线预览，内嵌 900 px 缩略贴图；成稿与印刷请使用交付包里的原色分片、PDF 与刀线。</p>',
              '<p class="guide">本页为三维离线预览：内嵌的 900 px 缩略贴图取自当前原色分片，02–05 款已包含中缝过渡（主壳/帽檐在距中缝 ±20 mm 内做 C1 镜像交叉淡化，01 款左右镜像保持原样）。成稿与印刷请使用交付包里的原色分片、PDF 与刀线。</p>'
              '<p class="guide">“movable_workbench”在同一交付目录的 <code>movable_workbench.html</code>；顶部按钮会在本页内全屏打开，完成构图后可一键带回当前款的三维视图。每款 3 个独立透明图层取自右侧主图母图；未列入图层的原图主体保留在底图中。</p>', "help text")

    extra_css = r"""
/* ===== 2026-12-22 收尾：movable_workbench接入（旧构图示意按钮与对话框隐藏保留兼容） ===== */
#openElementEditor{display:none!important}
dialog#elementEditor{display:none!important}
#openWorkbench{margin-left:auto;color:#fff;border:1px solid #0b6d66;background:linear-gradient(135deg,#0b746d,#0f8e83);font-weight:700;padding:7px 14px;border-radius:8px;box-shadow:0 5px 14px rgba(11,122,115,.22);cursor:pointer}
#openWorkbench:hover{background:linear-gradient(135deg,#096862,#0c8178);color:#fff}
#workbenchOverlay{position:fixed;inset:0;z-index:99999;display:flex;flex-direction:column;background:#eef2ef}
#workbenchOverlay[hidden]{display:none!important}
.wbTop{flex:none;display:flex;align-items:center;justify-content:space-between;gap:12px;padding:8px 14px;background:linear-gradient(108deg,#112f3a,#16424b 58%,#0c5a56);color:#fff;box-shadow:0 6px 18px rgba(10,34,42,.22)}
.wbTop .wbT{font-size:14.5px;font-weight:800;letter-spacing:.5px;white-space:nowrap}
.wbTop .wbS{font-size:12px;color:#b9d8d3;margin-left:12px}
.wbTop .wbBtns{display:flex;align-items:center;gap:7px;flex:none}
.wbTop button{font:inherit;font-size:12.5px;font-weight:700;color:#12313e;background:#fffdf8;border:1px solid #cfe0db;border-radius:8px;padding:6px 12px;cursor:pointer;white-space:nowrap}
.wbTop button:hover{background:#e6f5ef}
#workbenchFrame{flex:1 1 0;width:100%;min-height:0;border:0;display:block;background:#f3f0e8}
body.wbOpen{overflow:hidden!important}
@media(max-width:760px){.wbTop .wbS{display:none}.wbTop{padding:6px 9px}.wbTop .wbT{font-size:12.5px}.wbTop button{padding:5px 8px;font-size:11.5px}}
"""
    repl_once("</style>", extra_css + "\n</style>", "style end")

    # 旧脚本尾部：支持 ?design=0x；保留原逻辑
    old_tail = "applyAsymDesign('01');init();$('designSelect').onchange=e=>switchAsymDesign(e.target.value);\n</script></html>"
    new_tail = """applyAsymDesign('01');
init().then(function(){try{var q=new URLSearchParams(location.search).get('design');if(q&&designNames[q]&&q!=='01'){$('designSelect').value=q;switchAsymDesign(q);}}catch(e){}});
$('designSelect').onchange=e=>switchAsymDesign(e.target.value);
</script>
<div id="workbenchOverlay" hidden role="dialog" aria-modal="true" aria-label="movable_workbench">
  <div class="wbTop"><div><span class="wbT">movable_workbench</span><span class="wbS">右侧主图 · 每款 3 个透明背景独立图层 · 拖动 / 缩放 / 旋转 / 显隐</span></div><div class="wbBtns"><button type="button" id="wbBack" title="把工作台当前选中的款号带回三维视图">返回三维查看器</button><button type="button" id="wbClose" title="关闭浮层，不切换当前款">关闭工作台</button></div></div>
  <iframe id="workbenchFrame" title="movable_workbench" src="about:blank"></iframe>
</div>
<script>
(function(){
  'use strict';
  var $=function(id){return document.getElementById(id)};
  var overlay=$('workbenchOverlay'), frame=$('workbenchFrame'), opener=$('openWorkbench');
  window.__HELMET_VIEWER__={
    getDesign:function(){return $('designSelect').value},
    isReady:function(){return typeof ready!=='undefined'&&!!ready},
    isFallback:function(){return typeof fallbackMode!=='undefined'&&!!fallbackMode},
    getStatus:function(){return $('designStatus').textContent},
    getSelected:function(){try{return sel}catch(e){return null}},
    isWorkbenchOpen:function(){return !overlay.hidden},
    getError:function(){return $('busy').hidden?null:$('busy').textContent}
  };
  function postDesign(){
    try{ if(frame.contentWindow) frame.contentWindow.postMessage({type:'movable-workbench:set-design',style:$('designSelect').value},'*'); }catch(e){}
  }
  function openWorkbench(){
    overlay.hidden=false; document.body.classList.add('wbOpen');
    if(frame.dataset.loaded!=='1'){
      frame.dataset.loaded='0';
      frame.addEventListener('load',function onload(){
        frame.removeEventListener('load',onload); frame.dataset.loaded='1'; postDesign();
      });
      frame.src='movable_workbench.html?embed=1&design='+encodeURIComponent($('designSelect').value);
    }else{ postDesign(); }
    setTimeout(function(){try{$('wbClose').focus()}catch(e){}},30);
  }
  function closeWorkbench(){
    if(overlay.hidden) return;
    overlay.hidden=true; document.body.classList.remove('wbOpen');
    try{opener.focus()}catch(e){}
  }
  opener.addEventListener('click',openWorkbench);
  $('wbClose').addEventListener('click',closeWorkbench);
  $('wbBack').addEventListener('click',function(){
    // 把工作台当前选中的款号带回三维视图；若 iframe 尚未就绪则直接关闭
    if(!overlay.hidden && frame.dataset.loaded==='1'){
      try{ frame.contentWindow.postMessage({type:'movable-workbench:request-return'},'*'); return; }catch(e){}
    }
    closeWorkbench();
  });
  document.addEventListener('keydown',function(e){if(e.key==='Escape'&&!overlay.hidden){e.preventDefault();closeWorkbench();}});
  window.addEventListener('message',function(e){
    var m=e.data; if(!m||typeof m!=='object') return;
    if(m.type==='movable-workbench:switch-design'&&/^0[1-5]$/.test(String(m.style||''))){
      var ds=$('designSelect'); ds.value=m.style;
      try{ switchAsymDesign(m.style); }catch(err){ console.error(err); }
      setTimeout(closeWorkbench,80);
    }else if(m.type==='movable-workbench:close'){ closeWorkbench(); }
  });
})();
</script></html>"""
    repl_once(old_tail, new_tail, "script tail")

    OUT.write_text(s, encoding="utf-8")
    report = {"source": display_path(OLD_HTML), "source_kind": "neutral-fixture" if os.environ.get("HELMET_VIEWER_FIXTURE") else "legacy-viewer",
              "output": display_path(OUT),
              "output_bytes": OUT.stat().st_size, "embedded_count": len(new_emb),
              "embedded_significant_changes": len(sig), "embedded_changes": sig, "fallback_stats": fb_stats,
              "all_embedded_stats": stats}
    (WORK / "viewer_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[built] {OUT.name}: {OUT.stat().st_size/1e6:.2f} MB, embedded={len(new_emb)}, significant_changed={len(sig)}, fallback={len(fb_stats)}", flush=True)


if __name__ == "__main__":
    main()
