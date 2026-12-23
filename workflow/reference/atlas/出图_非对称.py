# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Runs on the neutral fixture via examples/production_atlas.py (HELMET_WORKSPACE=<work root>).
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
from pathlib import Path
import sys,shutil,zipfile,os,re
import numpy as np
from PIL import Image
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from export import pieces,clip_pngs,emit_vectors,design_sheet,sheet,boards,ROOT,dpi
from groupmap import Layout,Painter,opposite
import previewmap
import 接缝过渡 as seam
WORK=ROOT/'review'/'artwork_series'/'composition_src'
OUT=ROOT/'review'/'artwork_series'/'deliveries'
# Theme names and per-design visual notes are private creative direction and are
# intentionally replaced by generic labels in this public reference copy.
NAMES=['design_01','design_02','design_03','design_04','design_05']
NOTES=[f'Design {i:02d} production proof; see the private creative brief for visual direction.' for i in range(1,6)]
INFO='''同一工程的 H24 主壳与 V16 帽檐刀线。01 款保持左右镜像，02–05 款采用独立左右母图和独立分片取景。主壳约 85% 覆盖，帽檐独立设计。PDF 按 1:1 打印，先核对 100 mm 标尺。正式贴合前在实体头盔上复核风道、安装孔、接缝和曲面回弹。
 中缝优化：02–05 款在真实三维位置距左右中缝 20 mm 内做 C1 连续的镜像交叉淡化（主壳与帽檐同步），让左右两幅画在盔顶正中平滑过渡；01 款本身同源镜像，保持原样。刀线、分片尺寸与打样比例未改。'''
def side_pieces(g,side,im,folder,art):
 keys=[k for k in pieces if k.startswith(g) and k.endswith(side)]
 layout=Layout(keys,mode='auto'); painter=Painter(layout,im)
 raw=folder/'原色分片';raw.mkdir(parents=True,exist_ok=True)
 for k in keys:
  a=painter.render(k)
  a.save(raw/(k+'.png'),dpi=(dpi,dpi),compress_level=2);art[k]=np.asarray(a.convert('RGBA'))
 return layout

def make(i):
 d=OUT/f'{i:02d}_{NAMES[i-1]}';d.mkdir(parents=True,exist_ok=True)
 (d/'打样说明.txt').write_text(NOTES[i-1]+'\n'+INFO,encoding='utf-8-sig')
 art={}
 for g,gn in [('H','主壳'),('V','帽檐')]:
  folder=d/gn; folder.mkdir(exist_ok=True)
  for side in 'RL':
   src=WORK/f'{g.lower()}{"r" if side=="R" else "l"}{i}.png'
   if not src.exists(): src=WORK/f'{g.lower()}{side.lower()}{i}.png'
   im=Image.open(src).convert('RGB');shutil.copy2(src,folder/f'{side}侧连图母图.png')
   lay=side_pieces(g,side,im,folder,art)
   lay=Layout([k for k in pieces if k.startswith(g) and k.endswith(side)],mode='auto')
   # 展开核对图按单侧母图绘制
   Painter(lay,im)
  # 中缝过渡：按真实三维位置给两侧贴图做对称交叉淡化（01 款镜像不处理）。
  changed=seam.apply_to_art(art,g,i)
  raw=folder/'原色分片'
  seam.save_changed(raw,art,changed,dpi=(dpi,dpi))
  if changed:
   print(f'  {g} 中缝过渡 {seam.BAND_MM:g} mm：{len(changed)} 对 / {len(changed)*2} 片',flush=True)
  # 透明分片由共用蒙版生成（在过渡后的原色分片上裁）
  clip_pngs(folder,parts={k:pieces[k] for k in pieces if k.startswith(g)},art_dir=raw)
  # 独立刀线和可编辑分层
  emit_vectors(folder,parts={k:v for k,v in pieces.items() if k.startswith(g)},panels={g:boards[g]},templates=False)
  # 分层设计需要所有部件原图，已在原色分片中
  design_sheet(folder,panels={g:boards[g]},art_dir=folder/'原色分片')
  for test,suf in [(True,'实尺寸试贴纸样'),(False,'印刷出血2mm')]: sheet(folder/f'{g}_{gn}_{suf}.pdf',g,test,art_dir=folder/'原色分片')
  # 右侧母图与左侧母图已经保留，分片数量由两侧合计校验
  per_side=len([k for k in pieces if k.startswith(g) and k.endswith('R')])
  (folder/'分片说明.txt').write_text(f'{g}部件左右各{per_side}片，共{per_side*2}片；01 左右镜像，02–05 左右母图独立取景。\n',encoding='utf-8')
 # renders
 for mode,label in zip('RLEBV',['右侧','左侧','斜俯视','顶部','帽檐']):
  base,tags=previewmap.viewfiles(mode); pix=base.copy()
  for k,t in tags.items():
   if k in art: previewmap._paint(pix,base,t,art[k])
  Image.fromarray(pix).save(d/f'装配_{label}.jpg',quality=96,subsampling=0)
 return d

_PAGE=re.compile(rb'/Type\s*/Page\b');_COUNT=re.compile(rb'/Type\s*/Pages\b(?:(?!endobj).)*?/Count\s+(\d+)',re.S)
def pdf_pages(path):
 # Lightweight stdlib-only page check: read the real PDF bytes and count the
 # page objects ReportLab writes (no third-party PDF library is imported).
 data=Path(path).read_bytes()
 if not data.startswith(b'%PDF-'):raise ValueError('不是有效 PDF：'+str(path))
 n=len(_PAGE.findall(data))
 if n:return n
 m=_COUNT.search(data)
 if m:return int(m.group(1))
 raise ValueError('无法读取 PDF 页数：'+str(path))

def validate(d):
 for g,gn,n in [('H','主壳',24),('V','帽檐',16)]:
  f=d/gn
  raws=list((f/'原色分片').glob('*.png')); trans=list((f/'透明分片').glob('*.png'))
  assert len(raws)==n and len(trans)==n,(d,g,len(raws),len(trans))
  assert (f/f'{g}_{gn}_分层设计.svg').read_bytes().count(b'<g id="print_')==n
  for pdf in f.glob('*印刷*.pdf'):
   assert pdf_pages(pdf)==1,(pdf,pdf_pages(pdf))
 return True

def package(d):
 z=OUT/(d.name+'_打样.zip');tmp=z.with_suffix('.partial')
 with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as a:
  for f in sorted(d.rglob('*')):
   if f.is_file():a.write(f,f.relative_to(d).as_posix())
 os.replace(tmp,z)
 with zipfile.ZipFile(z) as a: assert a.testzip() is None and len(a.namelist())==len(set(a.namelist()))
 return z
def package_all():
 full=OUT/'五款非对称版画_完整交付.zip';tmp=full.with_suffix('.partial')
 # 先列出非 zip、非 .partial 的文件；.partial 是正在写入的本包临时文件，不能把自己打进包里。
 files=[f for f in sorted(OUT.rglob('*')) if f.is_file() and f.suffix.lower() not in {'.zip','.partial'}]
 with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as a:
  for f in files:a.write(f,f.relative_to(OUT).as_posix())
 os.replace(tmp,full)
 with zipfile.ZipFile(full) as a:assert a.testzip() is None and len(a.namelist())==len(set(a.namelist()))
 return full
if __name__=='__main__':
 if '--zip-only' in sys.argv:
  print('完整包通过',package_all(),flush=True);raise SystemExit(0)
 for i in range(1,6):
  d=make(i);validate(d);print(d.name,'完成',package(d).name,flush=True)
 print('完整包通过',package_all(),flush=True)
