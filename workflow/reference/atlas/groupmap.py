# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Runs on the neutral fixture via examples/production_atlas.py (HELMET_WORKSPACE=<work root>).
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""把同一张原图映射到多张实尺寸贴片。仅使用随包的坐标，无需启动 Blender。"""
from functools import lru_cache
from dataclasses import dataclass
import hashlib
import json
import math
import numpy as np
from PIL import Image
from export import DATA, pieces, pad
try:
    import cv2
except ImportError:
    cv2 = None

VIEWS = {'R':'右侧', 'L':'左侧', 'B':'后顶', 'E':'俯视', 'F':'正面', 'D':'底面', 'H':'壳顶', 'V':'帽檐'}
EYE = {'R':(1,.19,.5), 'L':(-1,.19,.5), 'B':(0,-1,.77), 'E':(0,0,1),
       'F':(0,1,.07), 'D':(0,0,-1), 'H':(0,.04,1), 'V':(0,.34,1)}
MODES = {'auto':'自动沿曲面', 'band':'两侧与后颈环绕', 'front':'两侧与护颏环绕',
         **{k:'按'+v+'视角对齐' for k,v in VIEWS.items()}}
GRID = DATA/'连图数据'
def opposite(k):
    return k[:3]+('L' if k.endswith('R') else 'R')

def unit(x):
    return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1e-10)

def axes(eye,preferred=None):
    d=unit(np.array(eye,float))
    if preferred is not None:
        right=np.array(preferred,float)
        right=right-d*(d@right)
    else:
        up=[0,0,1] if abs(d[2])<.999999 else [0,1,0]
        right=np.cross(up,d)
    right=unit(right)
    return np.array([right,np.cross(right,d),d])

@lru_cache(maxsize=20)
def _raw(key):
    f=GRID/(key+'.npz')
    with np.load(f,allow_pickle=False) as b:
        m=pieces[key+'R']
        stamp=hashlib.sha256(json.dumps(m['outline'],separators=(',',':')).encode()).hexdigest()[:16]
        if str(b['check'])!=stamp or not np.allclose(np.array(m['wh'])+2*pad,b['shape']):
            raise ValueError('裁切版与连图坐标版本不符，请使用同一工程中的「工具」目录。')
        g=np.cumsum(b['delta'],axis=1,dtype=np.int16).astype('f')/128
        mask=np.unpackbits(b['mask'])[:g.shape[0]*g.shape[1]].reshape(g.shape[:2]).astype(bool)
        fit=b['fit']
    return g,mask,fit

def fields(k,mounted=False):
    g,mask,fit=_raw(k[:3])
    j=(6 if k[0]=='V' and mounted=='V' else 3) if mounted else 0
    g=g[...,j:j+3]
    fit=fit[...,j:j+3].astype('f8')
    if k[-1]=='L':
        g=g[:,::-1]*np.array([-1,1,1],'f')
        mask=mask[:,::-1]
        fit[...,0]*=-1
    return g,mask,fit

def sample(a,uv):
    """按规格化边界坐标插值，模板外框的 0 和 1 分别对应两侧物理边界。"""
    h,w=a.shape[:2]
    p=np.clip(uv,0.,1.)*np.array([w-1,h-1],np.float32)
    x,y=np.minimum(p.astype('i4'),[w-2,h-2]).T
    u,v=(p-np.stack([x,y],1)).T
    u=u[:,None].astype('f');v=v[:,None].astype('f')
    return (a[y,x]*(1-u)+a[y,x+1]*u)*(1-v)+(a[y+1,x]*(1-u)+a[y+1,x+1]*u)*v

def make_frame(k,pts):
    """使用同一外层射线，针对本次选择找展开中心，避开球面投影的背极。"""
    pts=pts[:,0,:]
    avg=pts.mean(0)
    cap=unit(avg)
    if k=='V':
        # 保持帽檐前端朝上。只选一侧的直立翼尖时，使用该侧的观察方向。
        if abs(avg[0])>.69 and avg[2]<.67:
            return axes(cap)
        return axes(unit(cap+[0.,0.,.85]),[1,0,0])
    both=pts[:,0].min()<-.001 and pts[:,0].max()>.001
    if abs(avg[0])<.015 and abs(avg[1])<.13 and both:
        cap=np.array([0.,0.,1.])
    # 由平均方向向最远的边界适度偏转，减少偏远小片的拉伸。
    for step in range(9):
        cos=pts@cap
        edge=pts[cos<np.percentile(cos,3)+.0001].mean(0)
        if cos.min()>.32:break
        cap=unit(cap+(.24/(1+step*.25))*edge)
    if (pts@cap).min()<-.79:
        choices=np.array([[0.,0.,1.],[0,.15,.99],[0,-.15,.99],[0,-1,.24],[0,1,.24]])
        candidates=unit(choices)
        cap=candidates[np.argmax((pts@candidates.T).min(0))]
    if both and np.mean(pts[:,2])>.49:
        return axes(cap,[1,0,0])
    if not both and abs(cap[0])>.19:
        return axes(cap,[0,np.sign(cap[0]),0])
    return axes(cap) if abs(cap[2])<.875 else axes(cap,[1,0,0])

def _basis(x,y):
    return np.stack((x,y,x*x,x*y,y*y,x*x*x,x*x*y,x*y*y,y*y*y),-1)

def _deriv(x,y):
    i=np.ones_like(x);o=np.zeros_like(x)
    return np.stack([np.stack([i,o,2*x,y,o,3*x*x,2*x*y,y*y,o],-1),
                     np.stack([o,i,o,x,2*y,o,x*x,2*x*y,3*y*y],-1)],-2)

def adjust(A,tri):
    """全组共用光滑的三次校正。拟合局部长度，同时限制雅可比以防折叠。"""
    mean=A[:,0].mean(0)
    radius=max(34.,abs(A-mean).max())
    B=_basis(*((A-mean)/radius).transpose(2,0,1))
    length=np.linalg.norm(tri[:,1:]-tri[:,:1],axis=2)
    X=(B[:,1:]-B[:,:1])*radius/np.maximum(length[:,:,None],.01)
    X=X.reshape(-1,9)
    m=len(X)//2
    I=np.eye(9,2)
    base=X@I
    reg=np.diag([.012,.012,.025,.025,.025,.05,.05,.05,.05])*m
    proj=np.linalg.solve(X.T@X+reg,X.T)
    beta=I.copy()
    for _ in range(9):
        J=(X@beta).reshape(-1,2,2)
        u,_,vt=np.linalg.svd(J)
        goal=(u@vt).reshape(-1,2)
        beta=I+proj@(goal-base)
    u,v=np.meshgrid(np.linspace(-1.04,1.04,15),np.linspace(-1.04,1.04,15))
    test=_deriv(u.ravel(),v.ravel())
    # 对整个包围框限制单调性，连未选中的空隙也共用一套变换。
    while True:
        J=test@beta
        if np.min(np.linalg.eigvalsh((J+J.transpose(0,2,1))*.5))>.32 and np.max(np.linalg.norm(J,axis=2))<2.1:
            break
        beta=.82*beta+.18*I
    return mean,radius,beta

class Chart:
    def __init__(self,keys,mode):
        self.mode=mode
        self.component=keys[0][0]
        self.mounted=mode if mode in VIEWS else False
        if mode in VIEWS:
            self.frame=axes(EYE[mode])
            self.direction=self.frame[2]
            return
        self.center=np.array([0.,-12.,-17.] if self.component=='H' else [0.,60.,-68.])
        self.radii=np.array([133.,182.,151.] if self.component=='H' else [207.,218.,218.])
        tri=np.vstack([fields(k)[2] for k in keys])
        self.frame=make_frame(self.component,unit((tri-self.center)/self.radii))
        self.direction=self.frame[2]
        if mode=='auto':
            A=self.project(tri)
            self.avg,self.r,self.coef=adjust(A,tri)
    def project(self,p,side=1):
        dtype=p.dtype
        if self.mode in VIEWS:
            return p@self.frame[:2].T.astype(dtype)
        x,y,z=np.moveaxis((p-self.center.astype(dtype))/self.radii.astype(dtype),-1,0)
        if self.mode in ('band','front'):
            # 断点固定在前或后正中，不允许出血延伸跨过 ±π。
            ang=np.arctan2(x,-y) if self.mode=='band' else np.arctan2(-x,y)
            sign=side if self.mode=='band' else -side
            ang=np.where(ang*sign< -2.5,ang+sign*math.tau,ang)
            elev=np.arctan2(-z,np.hypot(x,y))
            return np.stack([ang*158.,elev*154.],-1)
        x,y,z=np.moveaxis(np.stack([x,y,z],-1)@self.frame.T.astype(dtype),-1,0)
        l=np.maximum(np.hypot(x,y),1e-8)
        t=np.arctan2(l,z)
        sc=t/l*(155. if self.component=='H' else 216.)
        return np.stack([x*sc,y*sc],-1)
    def __call__(self,p,k):
        a=self.project(p,1 if k[-1]=='R' else -1)
        if self.mode!='auto':return a
        b=(a-self.avg.astype(a.dtype))/self.r
        co=self.coef.astype(a.dtype)
        return (_basis(b[...,0],b[...,1])@co)*self.r+self.avg.astype(a.dtype)

def to_sheet(k,grid,pts):
    m=pieces[k]
    return sample(grid, (np.asarray(pts,'f')+pad)/(np.asarray(m['wh'],'f')+2*pad))

class Layout:
    def __init__(self,ids,mode='auto'):
        chosen=set(ids)
        if not chosen or not chosen<=set(pieces) or mode not in MODES:
            raise ValueError('请先选择有效的贴片和取图方式。')
        self.keys=tuple(k for k in pieces if k in chosen)
        self.mode=mode
        self.maps={}
        self.paths={}
        self.notes=[]
        self.charts={}
        self.offset={}
        self.counts={typ:sum(k[0]==typ for k in self.keys) for typ in 'HV'}
        mixed=all(self.counts.values())
        for typ,count in self.counts.items():
            if not count:continue
            members=[k for k in self.keys if k[0]==typ]
            local='auto' if mode in ('band','front') and typ=='V' else mode
            chart=Chart(members,local)
            self.charts[typ]=chart
            for k in members:
                g,_,_=fields(k,chart.mounted)
                m=chart(g,k).astype('f')
                if not np.all(np.isfinite(m)):
                    raise ValueError(k+' 坐标异常，请切换到自动沿曲面。')
                self.maps[k]=m
                self.paths[k]={t:to_sheet(k,m,pieces[k][t]) for t in ('outline','bleed','safety')}
                self.paths[k]['anchor']=to_sheet(k,m,[pieces[k]['anchor']])[0]
                self.offset[k]=np.zeros(2)
        if mixed and mode not in VIEWS:
            # 两个独立零件均分配独立区域。按指定视角时，走实际装配坐标，允许遮挡。
            a,b=self.bounds('H');c,d=self.bounds('V')
            self.translate('V',np.array([((a+b-c-d)*.5)[0],a[1]-d[1]-6]))
            self.notes.append('帽檐在上，主壳在下。跨零件衔接可选同一装配视角。')
        if mode in VIEWS:
            self.notes.append('以'+VIEWS[mode]+'对齐，投影可能让背面或遮挡处取到相同图案。')
        if mode in ('band','front'):
            self.notes.append('环绕适合侧腰和下缘，冠顶建议用自动沿曲面。')
        a,b=self.bounds()
        self.translate('',-a+.18)
        self.size=(b-a+.36).astype(float)
        self.shape=np.vstack([p['bleed'] for p in self.paths.values()]).astype(float)
        self.length=max(self.size)
    def bounds(self,typ=''):
        xy=np.vstack([p['bleed'] for k,p in self.paths.items() if k.startswith(typ)])
        return xy.min(0),xy.max(0)
    def translate(self,typ,v):
        for k in self.keys:
            if k.startswith(typ):
                self.maps[k]+=v
                self.offset[k]+=v
                for a in self.paths[k].values():a+=v
    def take(self,k,q):
        return to_sheet(k,self.maps[k],q)
    def world(self,k,p):
        return self.charts[k[0]](p,k)+self.offset[k]

@dataclass(frozen=True)
class Pose:
    zoom:float=1.
    x:float=.5
    y:float=.5
    degrees:float=0.
    mirror:bool=False
    contain:bool=False

class Place:
    """将整组图案的平移、缩放、旋转和镜像合成为唯一一个反向变换。"""
    def __init__(self,layout,source_size,pose=Pose()):
        self.pose=pose
        angle=math.radians(pose.degrees)
        c,s=math.cos(angle),math.sin(angle)
        self.rot=np.array([[c,-s],[s,c]])
        if pose.mirror:self.rot[0]*=-1
        corners=layout.shape@self.rot
        lo,hi=corners.min(0)-.16,corners.max(0)+.16
        wh=hi-lo
        if pose.contain:
            size=layout.size
            scale=min(size/(np.abs(self.rot)@source_size))
        else:
            scale=max(wh/source_size)
        self.scale=scale*pose.zoom
        self.canvas=np.asarray(source_size)*self.scale
        self.slip=self.canvas-wh
        self.matrix=self.rot/self.canvas
        if pose.contain:
            self.slip=np.maximum(self.canvas,wh)*1.75
            origin=layout.size*.5@self.rot-self.canvas*.5-self.slip*([pose.x-.5,pose.y-.5])
        else:
            origin=lo-self.slip*[pose.x,pose.y]
        self.origin=-origin/self.canvas
    def map(self,xy):return xy@self.matrix+self.origin
    def drag(self,delta):
        shift=np.asarray(delta)@self.rot
        new=np.array([self.pose.x,self.pose.y])-np.where(self.slip>.001,shift/np.maximum(self.slip,.001),0.)
        return np.clip(new,0.,1.)
    def guide_image(self,size,layout,source):
        A=np.diag(layout.size/size)@self.matrix*source.size
        dx,dy=self.origin*source.size
        return source.transform(size,Image.Transform.AFFINE,(A[0,0],A[1,0],dx,A[0,1],A[1,1],dy),Image.Resampling.BILINEAR,fillcolor=(0,0,0,0))

def preview_uv(uv,src):
    """用同一组图像坐标计算模型预览，透明区保留盔体底色。"""
    h,w=src.shape[:2]
    x,y=(uv*np.array([w,h],'f')).T
    valid=(x>=0)&(x<w)&(y>=0)&(y<h)
    c=src[np.clip(y.astype('i4'),0,h-1),np.clip(x.astype('i4'),0,w-1)].copy()
    c[~valid,3]=0
    return c

def stripgrid(grid,size,lines=192):
    # 精确对齐目标像素中心，按带插值以限制峰值内存
    w,h=size
    nx,ny=grid.shape[1]-1,grid.shape[0]-1
    x=(np.arange(w,dtype='f')+.5)*(nx/w)
    u=np.minimum(x.astype('i4'),nx-1)
    fx=(x-u).astype('f')[None,:,None]
    for start in range(0,h,lines):
        stop=min(h,start+lines)
        y=(np.arange(start,stop,dtype='f')+.5)*(ny/h)
        v=np.minimum(y.astype('i4'),ny-1)
        fy=(y-v).astype('f')[:,None,None]
        rows=grid[v[0]:v[-1]+2]
        a=rows[:,u]
        a+=(rows[:,u+1]-a)*fx
        idx=v-v[0]
        f=a[idx]
        f+=(a[idx+1]-f)*fy
        yield start,stop,np.ascontiguousarray(f)

def _fallback(arr,coords,transparent):
    x,y=coords.transpose(2,0,1)
    h,w=arr.shape[:2]
    valid=(x>=-.5)&(y>=-.5)&(x<w-.5)&(y<h-.5)
    x=np.clip(x,0,w-1);y=np.clip(y,0,h-1)
    i=x.astype('i4');j=y.astype('i4')
    ii=np.minimum(i+1,w-1);jj=np.minimum(j+1,h-1)
    fx=(x-i).astype('f')[...,None];fy=(y-j).astype('f')[...,None]
    result=(arr[j,i]*(1-fx)+arr[j,ii]*fx)*(1-fy)+(arr[jj,i]*(1-fx)+arr[jj,ii]*fx)*fy
    if transparent:result[~valid]=0
    return np.clip(result+.5,0,255).astype('u1')

class Painter:
    def __init__(self,layout,im,pose=Pose()):
        self.layout=layout
        self.place=Place(layout,im.size,pose)
        self.clear=pose.contain
        # 缩小特别大的原图时，先做抗混叠滤波。透明色在预乘空间进行插值。
        ratio=min(1.,self.place.scale*600/25.4*1.65,31000/max(im.size))
        if ratio<.95:
            im=im.resize(tuple(max(1,int(round(x*ratio)))for x in im.size),Image.Resampling.LANCZOS)
        if im.mode not in ('RGB','RGBA') or (self.clear and im.mode!='RGBA'):
            im=im.convert('RGBA')
        hasalpha=im.mode=='RGBA' and im.getextrema()[3][0]<255
        self.mode='RGBa' if hasalpha or self.clear else 'RGB'
        self.arr=np.ascontiguousarray(im.convert(self.mode))
        self.matrix=(self.place.matrix*im.size).astype('f')
        self.origin=(self.place.origin*im.size-.5).astype('f')
    def render(self,k,size=None):
        size=tuple(size or pieces[k]['px'])
        w,h=size
        grid=self.layout.maps[k]@self.matrix+self.origin
        out=np.empty((h,w,self.arr.shape[2]),'u1')
        for start,stop,xy in stripgrid(grid,size):
            if cv2 is not None:
                border=cv2.BORDER_CONSTANT if self.clear else cv2.BORDER_REPLICATE
                cv2.remap(self.arr,xy,None,cv2.INTER_CUBIC,dst=out[start:stop],borderMode=border)
            else:
                out[start:stop]=_fallback(self.arr,xy,self.clear)
        if self.mode=='RGBa':
            return Image.frombytes('RGBa',size,out.tobytes()).convert('RGBA')
        return Image.fromarray(out)
