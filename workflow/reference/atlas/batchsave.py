# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# It expects a private asset workspace / config and is not exercised by tests or the CI template.
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""同一批贴图先暂存并验收，成组备份后提交。"""
import datetime
import hashlib
import json
import math
import os
from dataclasses import asdict
from pathlib import Path
import shutil
import tempfile
import zipfile
from PIL import Image,ImageOps
from export import ROOT,pieces,dpi
from groupmap import MODES,opposite,Pose,Painter

def texture(k):
    if k not in pieces:raise ValueError('无效的贴片编号。')
    return ROOT/'贴图'/(k+'.png')

def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as stream:
        for block in iter(lambda:stream.read(1<<20),b''):h.update(block)
    return h.hexdigest()

def save_batch(keys,produce,note,update=lambda s:None):
    keys=tuple(keys)
    if not keys or len(set(keys))!=len(keys) or not set(keys)<=set(pieces):
        raise ValueError('本次选择有误，请重新选择贴片。')
    stamp=datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    backup=ROOT/'换图备份'/stamp
    initial={k:digest(texture(k)) for k in keys}
    with tempfile.TemporaryDirectory(dir=ROOT/'贴图',prefix='正在准备_') as folder:
        stage=Path(folder)
        for idx,k in enumerate(keys,1):
            update('正在生成 '+k+'   '+str(idx)+' / '+str(len(keys)))
            im=produce(k,stage)
            dest=stage/(k+'.png')
            if isinstance(im,Path):
                shutil.copy2(im,dest)
            elif im.size==tuple(pieces[k]['px']):
                im.save(dest,dpi=(dpi,dpi),compress_level=3)
            else:
                raise ValueError(k+' 的像素尺寸与模板不符，原图保持不变。')
            del im
            with Image.open(dest) as f:
                if f.size!=tuple(pieces[k]['px']) or f.format!='PNG':raise ValueError('图片检查未通过，原图已保留。')
                f.verify()
        update('正在备份 '+str(len(keys))+' 片并写入贴图目录…')
        if any(initial[k]!=digest(texture(k)) for k in keys):
            raise RuntimeError('处理期间其他程序改动了贴图。已保留外部修改，请重新打开工程后再试。')
        backup.mkdir(exist_ok=False,parents=True)
        for k in keys:shutil.copy2(texture(k),backup/(k+'.png'))
        applied=[]
        try:
            for k in keys:
                os.replace(stage/(k+'.png'),texture(k))
                applied.append(k)
            data={'时间':stamp,'操作':note,'片号':keys,'写入前':initial,'写入后':{k:digest(texture(k)) for k in keys}}
            (backup/'保存记录.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
        except Exception as exc:
            failed=[]
            for k in reversed(applied):
                try:
                    temp=stage/(k+'.png')
                    shutil.copy2(backup/temp.name,temp)
                    os.replace(temp,texture(k))
                except Exception:failed.append(k)
            if failed:
                raise RuntimeError('请从 '+str(backup)+' 恢复 '+', '.join(failed)) from exc
            raise RuntimeError('写入失败，已恢复本批贴图。请检查图片是否被占用。') from exc
    return backup

def save_group(layout,im,pose,mirror=False,update=lambda s:None):
    keys=layout.keys
    if mirror and any(opposite(k) in keys for k in keys):
        raise ValueError('已同时选中左右对应片。请直接保存所选，或只选一侧后镜像。')
    painter=Painter(layout,im,pose)
    def produce(k,stage):
        if k in keys:return painter.render(k)
        with Image.open(stage/(opposite(k)+'.png')) as src:return ImageOps.mirror(src)
    full=keys+tuple(opposite(k) for k in keys) if mirror else keys
    return save_batch(full,produce,'多片连图'+('并镜像' if mirror else ''),update)

def duplicate(keys,update=lambda s:None):
    keys=tuple(keys)
    if any(opposite(k) in keys for k in keys):raise ValueError('镜像到对侧时请先取消另一侧的对应片。')
    def produce(k,folder):
        with Image.open(texture(opposite(k))) as src:return ImageOps.mirror(src)
    return save_batch([opposite(k) for k in keys],produce,'将现有贴图镜像到对侧',update)

def latest():
    root=ROOT/'换图备份'
    for f in sorted(root.glob('*/保存记录.json'),reverse=True):
        try:
            record=json.loads(f.read_text(encoding='utf8'))
            if set(record['片号'])<=set(pieces) and record['片号']:return f.parent,record
        except (KeyError,TypeError,ValueError,OSError):continue
    return None,None

def restore(folder,record,update=lambda s:None):
    keys=record['片号']
    for k in keys:
        if digest(texture(k))!=record['写入后'][k]:
            raise ValueError(k+' 保存后又有改动。已保留现有文件，原图仍在 '+str(folder))
        if digest(folder/(k+'.png'))!=record['写入前'][k]:raise ValueError('备份文件不完整，已保留现有贴图。')
    return save_batch(keys,lambda k,_:folder/(k+'.png'),'恢复 '+record['时间'],update)

def recipe(path,layout,im,pose,angle):
    # 方案可随附无损原图。外部绘图模板只保存选片与视角。
    data={'版本':1,'片号':layout.keys,'映射':layout.mode,'位置':asdict(pose),'预览':angle,'仅选片':im is None}
    p=Path(path)
    if p.suffix.lower()!='.zip':raise ValueError('方案请使用 .zip 扩展名。')
    with tempfile.TemporaryDirectory(dir=p.parent,prefix='方案暂存_') as d:
        f=Path(d)/'plan.zip'
        with zipfile.ZipFile(f,'w',zipfile.ZIP_STORED) as arc:
            arc.writestr('连图方案.json',json.dumps(data,ensure_ascii=False,indent=2).encode('utf8'))
            if im is not None:
                with arc.open('原图.png','w') as output:im.save(output,format='PNG',compress_level=3)
        os.replace(f,p)

def reopen(path):
    from groupmap import VIEWS
    with zipfile.ZipFile(path) as arc:
        if arc.getinfo('连图方案.json').file_size>64000:raise ValueError('方案记录异常。')
        data=json.loads(arc.read('连图方案.json').decode('utf8'))
        keys=data['片号']
        mode=data['映射']
        if data['版本']!=1 or not keys or not set(keys)<=set(pieces) or mode not in MODES or data['预览'] not in VIEWS:
            raise ValueError('请选用本版本导出的连图方案。')
        pose=Pose(**data['位置'])
        if not (0<=pose.x<=1 and 0<=pose.y<=1 and .05<=pose.zoom<=20 and math.isfinite(pose.degrees)):
            raise ValueError('方案的裁切参数不正确。')
        if data.get('仅选片'):im=None
        else:
            with arc.open('原图.png') as f, Image.open(f) as src:im=src.convert('RGBA')
    return keys,mode,im,pose,data['预览']
