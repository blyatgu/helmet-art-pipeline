# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Runs on the neutral fixture via examples/production_atlas.py (HELMET_WORKSPACE=<work root>).
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""分片组的共用画布与模型预览。所有线条、片号和提示均只画在界面上。"""
from functools import lru_cache
from pathlib import Path
import math
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageOps,ImageChops,ImageFilter
import groupmap as gm
from export import DATA,pieces
from batchsave import texture

INK='#14323e'
@lru_cache(maxsize=12)
def _font(size):
    for p in ['C:/Windows/Fonts/arialbd.ttf','C:/Windows/Fonts/msyhbd.ttc']:
        if Path(p).exists():return ImageFont.truetype(p,size)
    return ImageFont.load_default()
def load(path):
    with Image.open(path) as im:return ImageOps.exif_transpose(im).convert('RGBA')

def miniature(im,sz=1550):
    w,h=im.size
    if max(w,h)<=sz:return im
    return im.resize((max(1,round(w*sz/max(w,h))),max(1,round(h*sz/max(w,h)))),Image.Resampling.LANCZOS)

@lru_cache(maxsize=42)
def loadsmall(path,stamp):
    return miniature(load(path))
def saved(k):
    return loadsmall(texture(k),texture(k).stat().st_mtime_ns)
@lru_cache(maxsize=5)
def viewfiles(key):
    path=DATA/'预览数据'
    with np.load(path/(key+'.npz'),allow_pickle=False) as f:
        data={k:tuple(f[k].T) for k in f.files}
    with Image.open(path/(key+'.jpg')) as im:base=np.array(im.convert('RGB'))
    return base,data

def hitcode(key,x,y):
    for k,(u,v,_,_) in viewfiles(key)[1].items():
        if ((abs(u.astype('i4')-x)<2)&(abs(v.astype('i4')-y)<2)).any():return k

def _paint(out,base,tag,img):
    x,y,u,v=tag
    if not len(x):return
    scaled=(np.column_stack([u,v]).astype('f')/65535)
    rgba=gm.preview_uv(scaled,np.asarray(img))
    bg=base[y,x].astype('f')
    _mix(out,x,y,bg,rgba)

def _mix(out,x,y,bg,rgba):
    op=rgba[:,3:4].astype('f')/255
    out[y,x]=np.clip(rgba[:,:3]*(.67+.35*bg[:,:1]/255)*op+bg*(1-op),0,255).astype('u1')

def preview(key,k,art,box):
    base,d=viewfiles(key)
    out=base.copy()
    for code,tag in d.items():_paint(out,base,tag,art if code==k else saved(code))
    im=Image.fromarray(out)
    im.thumbnail(box,Image.Resampling.LANCZOS)
    return im

class Live:
    def __init__(self,key,keys=(),layout=None,show=True):
        base,look=viewfiles(key)
        self.key=key
        self.layout=layout
        self.mark=show
        self.base=base
        self.out=base.copy()
        self.visible=set()
        current=set(keys)
        mask=np.zeros(base.shape[:2],'u1')
        coords=[];col=[];row=[]
        for k,tag in look.items():
            x,y,u,v=tag
            if k in current:
                self.visible.add(k)
                mask[y,x]=255
                if layout is not None:
                    uv=np.column_stack([u,v]).astype('f')/65535
                    coords.append(gm.sample(layout.maps[k],uv))
                    col.append(x);row.append(y)
                    continue
            _paint(self.out,base,tag,saved(k))
        self.coords=np.vstack(coords) if coords else None
        if self.coords is not None:
            self.x=np.concatenate(col);self.y=np.concatenate(row)
            self.bg=self.base[self.y,self.x].astype('f')
        self.selected=mask>0
        self.edge=None
        if show and current:
            image=Image.fromarray(mask)
            self.edge=ImageChops.subtract(image.filter(ImageFilter.MaxFilter(5)),image.filter(ImageFilter.MinFilter(3)))
    def draw(self,src=None,place=None,single=None):
        out=self.out.copy()
        if single is not None:
            k,im=single
            tag=viewfiles(self.key)[1].get(k)
            if tag is not None:_paint(out,self.base,tag,im)
        if self.coords is not None and place is not None:
            uv=self.coords@place.matrix.astype('f')+place.origin.astype('f')
            rgba=gm.preview_uv(uv,np.asarray(src))
            _mix(out,self.x,self.y,self.bg,rgba)
        if self.edge is not None and place is None and single is None:
            off=~self.selected
            out[off]=(.44*out[off]+.56*self.base[off]).astype('u1')
        im=Image.fromarray(out)
        if self.edge is not None:
            im.paste('#ffb74c',mask=self.edge)
        return im

def dashed(d,path,scale=1):
    # 以屏幕段长分配虚线，避免不同网格密度导致提示线忽长忽短
    if len(path)<2:return
    k=0.;on=True;stride=5*scale
    for p,q in zip(path,path[1:]+[path[0]]):
        a,b=p;c,e=q
        length=math.hypot(c-a,e-b)
        if length<=.01:continue
        u=0.
        while u+1e-7<length:
            v=min(length,u+stride-k)
            if on:
                segment=[(a+(c-a)*t/length,b+(e-b)*t/length)for t in (u,v)]
                d.line(segment,fill=INK,width=2*scale)
                d.line(segment,fill='#fffff6',width=scale)
            k+=v-u;u=v
            if k>stride-1e-7:k=0;on=not on

class Board:
    def __init__(self,layout,area,guide=True,labels=True):
        self.layout=layout
        sx=min(area[0]/layout.size[0],area[1]/layout.size[1])
        self.size=tuple(max(4,round(v*sx)) for v in layout.size)
        w,h=self.size
        ratio=2 if max(w,h)<1100 else 1
        W,H=self.hi=(w*ratio,h*ratio)
        factor=np.array([W,H])/layout.size
        self.mask=Image.new('L',(W,H),0)
        self.blank=Image.new('RGB',(W,H),'#f1f4f3')
        self.overlay=Image.new('RGBA',(W,H))
        m=ImageDraw.Draw(self.mask)
        b=ImageDraw.Draw(self.blank)
        d=ImageDraw.Draw(self.overlay)
        avoid=[]
        # 轮廓线及片号只供定位。合成出图不会调用这里。
        for k,a in layout.paths.items():
            line=[tuple(x)for x in a['outline']*factor]
            m.polygon(line,fill=255)
            b.polygon(line,fill='#'+pieces[k]['color'])
            d.line(line+[line[0]],fill=INK,width=2*ratio,joint='curve')
            d.line(line+[line[0]],fill='#f3f9ee',width=ratio,joint='curve')
            if guide:dashed(d,[tuple(x)for x in a['safety']*factor],ratio)
        if labels:
            sz=(11 if len(layout.keys)>14 else 12)*ratio
            font=_font(sz)
            for k,a in layout.paths.items():
                x,y=a['anchor']*factor
                halfx=font.getlength(k)*.5+4*ratio;halfy=sz*.75
                if W<2*halfx or H<2*halfy:continue
                x=max(halfx,min(x,W-halfx))
                for delta in [0,-halfy*2.25,halfy*2.25,halfy*4.5,-halfy*4.5]:
                    yy=max(halfy,min(y+delta,H-halfy))
                    if any(abs(yy-v)<halfy*2.1 and abs(x-u)<halfx*2.04 for u,v in avoid):continue
                    avoid.append((x,yy))
                    d.rounded_rectangle((x-halfx,yy-halfy,x+halfx,yy+halfy),radius=3*ratio,fill='#11343ce0')
                    d.text((x,yy),k,font=font,anchor='mm',fill='white')
                    break
        self.overlay=self.overlay.resize(self.size,Image.Resampling.LANCZOS)
        self.mask=self.mask.resize(self.size,Image.Resampling.LANCZOS)
        self.blank=self.blank.resize(self.size,Image.Resampling.LANCZOS)
        self.mix=self.mask.point(lambda n:round(50+n*(205/255)))
    def draw(self,src=None,pose=None):
        if src is None:result=self.blank.copy()
        else:
            raw=pose.guide_image(self.size,self.layout,src)
            result=Image.new('RGB',self.size,'#f6f8f7')
            result.paste(raw,mask=ImageChops.multiply(self.mix,raw.getchannel('A')))
        result.paste(self.overlay,mask=self.overlay.getchannel('A'))
        return result

def single_board(k,layer,guide,fit):
    m=pieces[k];size=layer.size
    mask=Image.new('L',size,0)
    def path(key):return [((x+2)*size[0]/(m['wh'][0]+4),(y+2)*size[1]/(m['wh'][1]+4)) for x,y in m[key]]
    ImageDraw.Draw(mask).polygon(path('outline'),fill=255)
    bmp=Image.new('RGB',size,'#ffffff')
    bmp.paste(layer,mask=ImageChops.multiply(mask,layer.getchannel('A')))
    pen=ImageDraw.Draw(bmp);p=path('outline');pen.line(p+[p[0]],fill=INK,width=2)
    if guide:dashed(pen,path('safety'),2)
    return bmp.resize(fit,Image.Resampling.LANCZOS)
