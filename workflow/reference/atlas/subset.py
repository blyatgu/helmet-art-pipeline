# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# It expects a private asset workspace / config and is not exercised by tests or the CI template.
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""所选片的独立出图与共用取图模板。所有写入都在新建的批次目录中完成。"""
from datetime import datetime
from pathlib import Path
import math
import os
import shutil
import tempfile
import zipfile
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import export
from export import ROOT, pieces, boards, dpi
from batchsave import texture, recipe
from groupmap import MODES, Painter, Place, Pose

def _output(parent, layout, build):
    parent.mkdir(parents=True,exist_ok=True)
    stamp=datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    target=parent/(stamp+'_'+layout.keys[0]+'_'+str(len(layout.keys))+'片')
    # 先在临时子目录内完成全部文件，最后整批移入唯一的正式目录。
    with tempfile.TemporaryDirectory(dir=parent,prefix='正在准备_') as tmp:
        part=Path(tmp)/'成品'
        part.mkdir()
        build(part)
        part.rename(target)
    return target

def _pack(dest, panels):
    items=['00_选片打样说明.txt','尺寸与变形.csv']
    for g,b in panels.items():
        items.extend(g+'_'+b['title']+'_'+name for name in
                      ('试贴纸样.pdf','印刷出血2mm.pdf','刀线.svg','刀线.dxf'))
    path=dest/'厂家打样_仅所选.zip'
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as pack:
        for name in items:pack.write(dest/name,name)
    with zipfile.ZipFile(path) as pack:
        if pack.testzip() is not None:raise RuntimeError('所选片的打样包校验未通过。')

def selected(layout, image, pose, update=lambda t:None, parent=None):
    """取景未保存时直接使用当前预览，没有新原图时使用所选片磁盘上的版本。"""
    keys=layout.keys
    parts={k:pieces[k] for k in keys}
    panels={g:dict(b,slots=[s for s in b['slots'] if s[0] in parts])
            for g,b in boards.items() if layout.counts[g]}
    def build(dest):
        art=dest/'含出血贴图'
        art.mkdir()
        paint=Painter(layout,image,pose) if image is not None else None
        for i,k in enumerate(keys,1):
            update(f'正在准备所选片 {i} / {len(keys)}    {k}')
            path=art/(k+'.png')
            if paint is None:shutil.copy2(texture(k),path)
            else:
                with paint.render(k) as out:out.save(path,dpi=(dpi,dpi),compress_level=3)
            with Image.open(path) as ready:
                if ready.size!=tuple(pieces[k]['px']):raise ValueError(k+' 的画布与刀线模板不匹配。')
                ready.verify()
        update('正在生成所选片的纸样、印刷图和刀线…')
        export.emit_vectors(dest,parts,panels,templates=False)
        export.chart_info(dest,parts,art)
        note=['头盔贴纸  /  选片打样','本批共 '+str(len(keys))+' 片。保留原版位、原尺寸与 2 mm 出血。']
        for g,b in panels.items():
            name=g+'_'+b['title']
            for test,last in [(True,'试贴纸样'),(False,'印刷出血2mm')]:
                export.sheet(dest/(name+'_'+last+'.pdf'),g,test,panels,art)
            w,h=b['wh']
            note+=['',f'{name}    {w} × {h} mm    {len(b["slots"])} 片','、'.join(s[0] for s in b['slots'])]
        note+=['','R 为佩戴者右侧，L 为左侧。只制作上述片号，图板的其余位置保留为空白。',
               '先按 100% 输出纸样，关闭适应页面。用右上角 100 mm 标尺核对比例，并在实盔上干放检查。',
               '印刷用带 2 mm 出血的 PDF。沿闭合刀线中心切割，SVG 和 DXF 二选一。DXF 单位为 mm，原点在画板左下。',
               '图案和刀线必须用同一画板原点和比例。需要节省材料时可按片成对移动图案和刀线，切勿单独缩放或自动居中。',
               '施工时保留紧固件、风口、棱线及结构缝。请勿直接在头盔上用刀。请先进行材料试贴，再确认生产。']
        (dest/'00_选片打样说明.txt').write_text('\n'.join(note),encoding='utf-8-sig')
        update('正在生成透明分片和分层 SVG…')
        export.clip_pngs(dest,parts,art)
        export.design_sheet(dest,panels,art)
        update('正在核验本批打样包…')
        _pack(dest,panels)
    return _output(parent or ROOT/'平面出图'/'仅所选',layout,build)

def guide_size(layout):
    # 将模板放在整组原图的像素空间。给超长幅图像保留比例并限制内存峰值。
    wh=layout.size
    factor=min(dpi/25.4,10000/max(wh),math.sqrt(35e6/np.prod(wh)))
    return tuple(max(2,round(t*factor)) for t in wh)

def template(layout, angle, update=lambda t:None, parent=None):
    """输出外部绘图用的公共画布。实物刀线始终取自原来的毫米模板。"""
    def build(dest):
        update('正在按曲面位置生成整组绘图参考层…')
        w,h=size=guide_size(layout)
        place=Place(layout,size,Pose())
        coords={k:{tag:place.map(value)*size for tag,value in path.items()}
                for k,path in layout.paths.items()}
        png=Image.new('RGBA',size,(255,255,255,0))
        pen=ImageDraw.Draw(png)
        scale=min(2.,max(.45,max(w,h)/4000.))
        stroke=max(2,round(3.3*scale))
        label=max(16,round(36*scale))
        path=Path(os.getenv('WINDIR','C:/Windows'))/'Fonts'/'arialbd.ttf'
        font=ImageFont.truetype(str(path),label) if path.exists() else ImageFont.load_default()
        svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
             '<title>共用取景参考 · 隐藏辅助线后按原画布导出 · 不用于裁切</title>',
             '<g id="Artwork"></g>']
        for name,key,color in [('Bleed','bleed','#f48b15'),('Visible','outline','#d10062'),('Safe','safety','#008170')]:
            svg.append(f'<g id="{name}" fill="none" stroke="{color}" stroke-width="{stroke}" stroke-linejoin="round">')
            for k,p in coords.items():
                q=p[key]
                svg.append(f'<path id="{name}_{k}" d="{export.svg_path(q)}"/>')
                line=[tuple(pt) for pt in q]
                pen.line(line+[line[0]],fill=color,width=stroke,joint='curve')
            svg.append('</g>')
        svg.append(f'<g id="Labels" font-family="Arial,sans-serif" font-size="{label}" fill="#0d3344" font-weight="bold" text-anchor="middle">')
        for k,p in coords.items():
            x,y=p['anchor']
            x=min(w*.985,max(w*.015,x))
            y=min(h*.98,max(h*.02,y))
            svg.append(f'<text id="label_{k}" x="{x:.3f}" y="{y+label*.32:.3f}">{k}</text>')
            pen.text((x,y),k,font=font,fill='#0d3344',anchor='mm',stroke_width=max(1,stroke//2),stroke_fill='white')
        svg+=['</g>','</svg>']
        (dest/'连图参考层.svg').write_text('\n'.join(svg),encoding='utf8')
        png.save(dest/'连图参考层.png',compress_level=4)
        png.close()
        recipe(dest/'恢复选片.zip',layout,None,Pose(),angle)
        lines=['共用取景模板  /  外部绘图参考','',
            '取图方式    '+MODES[layout.mode],f'原图画布    {w} × {h} px','片号    '+'、'.join(layout.keys),'',
            '1. 在绘图软件中打开透明 PNG，或打开 SVG 使用其中的辅助线组。在参考层下方绘制一张连续的图。',
            '2. 洋红线是装贴后可见的外形，橙线是出血外缘，绿色线是安全线。背景延伸到橙线外，文字、五官等重要内容放在绿线内。',
            '3. 隐藏全部参考线及片号，保留整个画布及四周空白，按原尺寸导出一张 PNG。不要按图案边缘自动裁边。',
            '4. 从「多片连图」的「打开方案」载入同目录的「恢复选片.zip」。再点「选择一张图」载入刚导出的 PNG，维持默认铺满、100%、居中。',
            '5. 检查模型后再导出所选或保存。模板使用曲面取图坐标，不能直接当作实物刀线。生产只用出图目录中的刀线和印刷稿。',
            '此模板只记录片号和取图方式，与之前打开的原图、位移、缩放或旋转无关。']
        (dest/'00_绘制与回填.txt').write_text('\n'.join(lines),encoding='utf-8-sig')
    return _output(parent or ROOT/'连图模板',layout,build)

