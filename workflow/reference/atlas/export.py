# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Runs on the neutral fixture via examples/production_atlas.py (HELMET_WORKSPACE=<work root>).
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""从同一组毫米坐标与所有贴图生成平面文件。运行环境需要 Pillow 和 reportlab。"""
from pathlib import Path
import os,sys,json,math,csv,io,tempfile,hashlib,time
from PIL import Image,ImageDraw,ImageChops,ImageOps
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase import pdfmetrics
from reportlab import rl_config
rl_config.useA85=0
P=Path(__file__).resolve().parent
# Optional neutral workspace: HELMET_WORKSPACE points at the directory holding
# atlas_specs.json, 连图数据/, 预览数据/, templates/ and review/... .  When it
# is unset the original relative layout is kept (P = tools dir, ROOT = parent).
# Composition / legacy scripts keep HELMET_WORKSPACE at the project root and
# point HELMET_ATLAS_DIR at the atlas asset directory (…/shell_atlas) so both
# conventions can share these modules.
_WORKSPACE=os.environ.get('HELMET_WORKSPACE')
_ATLAS_DIR=os.environ.get('HELMET_ATLAS_DIR')
if _ATLAS_DIR:
 ROOT=Path(_ATLAS_DIR).resolve();DATA=ROOT
elif _WORKSPACE:
 ROOT=Path(_WORKSPACE).resolve();DATA=ROOT
else:
 ROOT=P.parent;DATA=P
cfg=json.loads((DATA/'atlas_specs.json').read_text(encoding='utf8'))
pieces=cfg['pieces']
pad=cfg['pad']
dpi=cfg['dpi']
ink='#183039';gray='#4c6268';gold='#b35926';sea='#007468'
boards=cfg['boards']
def fonts():
 if {'MS','MB'}<=set(pdfmetrics.getRegisteredFontNames()):return
 folder=Path(os.getenv('WINDIR','C:/Windows'))/'Fonts'
 for tag,n in [('MS','msyh.ttc'),('MB','msyhbd.ttc')]:
  f=folder/n
  if not f.exists():f=folder/'simhei.ttf'
  if f.exists():
   try:
    pdfmetrics.registerFont(TTFont(tag,str(f),subfontIndex=0));continue
   except Exception:
    pass  # font file present but unusable -> fall through to the CID font
  # Portable fallback shipped with ReportLab (no font file bundled or downloaded):
  # STSong-Light is a built-in Adobe CID font with simplified-Chinese glyphs.
  # Register it under the same MS/MB aliases so the PDF drawing code is unchanged.
  from reportlab.pdfbase.cidfonts import UnicodeCIDFont
  alias=UnicodeCIDFont('STSong-Light');alias.name=tag;alias.fontName=tag
  pdfmetrics.registerFont(alias)
def original(k,art_dir=None):
 m=pieces[k];src=(art_dir or ROOT/'贴图')/(k+'.png')
 im=Image.open(src);im.load()
 if im.size!=tuple(m['px']):
  raise ValueError(k+' 画布尺寸不符，请使用换图窗口自动适配。目标尺寸为 '+' × '.join(map(str,m['px']))+' 像素。')
 if im.mode not in ('RGB','RGBA'):im=im.convert('RGBA')
 return im
def xy(m,x,y,a,kind='outline'):
 return [(x+(m['wh'][1]-v if a else u),y+(u if a else v)) for u,v in m[kind]]
def svg_path(q):
 return 'M'+' L'.join(f'{x:.5f},{y:.5f}' for x,y in q)+' Z'
def svg_file(folder,file,sizes,slots):
 w,h=sizes
 body=[f'<svg xmlns="http://www.w3.org/2000/svg" version="1.1" width="{w:.5f}mm" height="{h:.5f}mm" viewBox="0 0 {w:.5f} {h:.5f}">','<title>头盔分片 / 实尺寸裁切线</title>','<g id="CutContour" fill="none" stroke="#ff00ff" stroke-width="0.10" stroke-linejoin="round">']
 for k,x,y,a in slots:body.append(f'<path id="{k}" d="{svg_path(xy(pieces[k],x,y,a))}"/>')
 body+=['</g>','</svg>']
 (folder/file).write_text('\n'.join(body),encoding='utf8')
def emit_vectors(folder,parts=pieces,panels=boards,templates=True):
 vec=folder/'刀线';vec.mkdir(exist_ok=True)
 for k,m in parts.items():
  svg_file(vec,k+'.svg',m['wh'],[(k,0,0,0)])
  if not templates:continue
  w,h=m['wh'];w+=4;h+=4
  s=[f'<svg width="{w:.5f}mm" height="{h:.5f}mm" viewBox="0 0 {w:.5f} {h:.5f}" xmlns="http://www.w3.org/2000/svg">','<title>'+k+' / 洋红裁切线 · 绿色安全线 · 橙色出血线</title>']
  for id,kind,col in [('Bleed','bleed','#e76f09'),('CutContour','outline','#f00087'),('Safe','safety','#008768')]:
   dash=' stroke-dasharray="1.3 .8"' if kind!='outline' else ''
   s.append(f'<path id="{id}" fill="none" stroke="{col}" stroke-width=".12"{dash} d="{svg_path(xy(m,2,2,0,kind))}"/>')
  s.append('</svg>')
  (ROOT/'templates'/(k+'_辅助线.svg')).write_text('\n'.join(s),encoding='utf8')
 for g,b in panels.items():
  w,h=b['wh'];name=g+'_'+b['title']+'_刀线'
  svg_file(folder,name+'.svg',b['wh'],b['slots'])
  # 仅写闭合轮廓，CAD 原点在版面左下角
  dxf=['0','SECTION','2','HEADER','9','$ACADVER','1','AC1015','9','$INSUNITS','70','4','9','$MEASUREMENT','70','1','0','ENDSEC','0','SECTION','2','ENTITIES']
  for k,x,y,a in b['slots']:
   q=xy(pieces[k],x,y,a)
   dxf+=['0','LWPOLYLINE','100','AcDbEntity','8',k,'100','AcDbPolyline','90',str(len(q)),'70','1']
   for u,v in q:dxf+=['10',f'{u:.5f}','20',f'{h-v:.5f}']
  dxf+=['0','ENDSEC','0','EOF','']
  (folder/(name+'.dxf')).write_text(chr(10).join(dxf),encoding='ascii')
def clip_pngs(folder,parts=pieces,art_dir=None):
 part=folder/'透明分片';part.mkdir(exist_ok=True)
 for k,m in parts.items():
  im=original(k,art_dir).convert('RGBA')
  mask=Image.open(ROOT/'templates'/(k+'_蒙版.png')).convert('L')
  im.putalpha(ImageChops.multiply(im.getchannel('A'),mask))
  im.save(part/(k+'.png'),dpi=(dpi,dpi),compress_level=4)
def chart_info(folder,parts=pieces,art_dir=None):
 with open(folder/'尺寸与变形.csv','w',encoding='utf-8-sig',newline='') as f:
  table=csv.writer(f)
  table.writerow(['编号','位置','默认花纹','裁切宽_mm','裁切高_mm','平面周长_mm','平面面积_mm²','原面覆盖_mm²','局部伸缩P95_%','展开峰值_%','装配P95_%','装配峰值_%','图像宽_px','图像高_px','出血_mm','SHA256'])
  for k,m in parts.items():
   row=[*m['wh'],m['perim'],m['flat_area'],m['cover'],m['p95'],m['peak'],m['fit95'],m['fitpeak']]
   sha=hashlib.sha256(((art_dir or ROOT/'贴图')/(k+'.png')).read_bytes()).hexdigest()
   table.writerow([k,m['name'],m['pattern'],*[f'{v:.4f}' for v in row],*m['px'],pad,sha])
def sheet(path,g,test,panels=boards,art_dir=None):
 b=panels[g];W,H=b['wh'];big=g=='H'
 if test:fonts()
 c=canvas.Canvas(str(path),pagesize=(W*mm,H*mm),pageCompression=1,invariant=1)
 c.setTitle(b['title']+(' / 实尺寸试贴纸样' if test else ' / 2 mm 出血印刷稿'))
 c.setAuthor('头盔分片')
 def pt(x,y):return x*mm,(H-y)*mm
 def word(x,y,t,size=9,co=ink,bold=False,anchor='l'):
  c.setFillColor(HexColor(co));c.setFont('MB' if bold else 'MS',size)
  {'l':c.drawString,'c':c.drawCentredString,'r':c.drawRightString}[anchor](*pt(x,y),t)
 def rule(x,y,a,d,co=gray,wt=.2):
  c.setStrokeColor(HexColor(co));c.setLineWidth(wt*mm);c.line(*pt(x,y),*pt(a,d))
 def pathof(q):
  p=c.beginPath();p.moveTo(*pt(*q[0]))
  for v in q[1:]:p.lineTo(*pt(*v))
  p.close();return p
 if test:
  word(14,14,b['title']+'  /  试贴纸样',25,ink,True)
  word(14,22,f'{W} × {H} mm    ·    1∶1    ·    {len(b["slots"])} 片    ·    按实际大小输出，关闭适应页面',12)
  word(W*.47,14,'左栏为佩戴者右侧  R     /     右栏为佩戴者左侧  L',12,sea,True,'c')
  word(W*.47,22,'沿黑色实线剪裁，先核对安装孔与外壳边缘。',11,gray,False,'c')
  x=W-116
  word(x+50,12,'100 mm    /    打印校准',12,ink,True,'c')
  rule(x,20,x+100,20,ink,.3)
  for j in range(11):
   rule(x+10*j,20,x+10*j,20-(4 if j%5==0 else 2),ink,.3)
  rule(14,27,W-14,27,'#87a4a5',.24)
  c.setDash(2.3*mm,2*mm)
  rule(W*.5,32,W*.5,H-10,'#a8babc',.16)
  c.setDash()
 for k,x,y,a in b['slots']:
  m=pieces[k];w,h=m['wh']
  if test:
   p=pathof(xy(m,x,y,a))
   c.setStrokeColor(HexColor('#111d22'));c.setLineWidth(.19*mm);c.setLineJoin(1)
   c.drawPath(p,stroke=1,fill=0)
   ax,ay=m['anchor'];small=min(w,h)<21
   if small:
    word(x+ax,y+ay+1.12,k,8.2 if w<30 else 9.4,ink,True,'c')
   elif h<35 or w<85:
    word(x+ax,y+ay+1.1,k,12,ink,True,'c')
   else:
    word(x+ax,y+ay-1.4,k,16,ink,True,'c')
    word(x+ax,y+ay+4.2,m['name'],10.2,gray,False,'c')
  else:
   c.saveState()
   c.clipPath(pathof(xy(m,x,y,a,'bleed')),stroke=0,fill=0)
   im=original(k,art_dir)
   c.drawImage(ImageReader(im),(x-2)*mm,(H-y-h-2)*mm,(w+4)*mm,(h+4)*mm,mask='auto')
   c.restoreState()
 c.showPage();c.save()
def design_sheet(folder,panels=boards,art_dir=None):
 import base64
 for g,b in panels.items():
  W,H=b['wh']
  definitions=[];layers=[[],[],[],[],[]]
  for k,x,y,a in b['slots']:
   m=pieces[k];h,w=m['wh'][1]+4,m['wh'][0]+4
   img=base64.b64encode(((art_dir or ROOT/'贴图')/(k+'.png')).read_bytes()).decode('ascii')
   bleed=svg_path(xy(m,x,y,a,'bleed'));cut=svg_path(xy(m,x,y,a));safe=svg_path(xy(m,x,y,a,'safety'))
   definitions.append(f'<clipPath id="clip_{k}" clipPathUnits="userSpaceOnUse"><path d="{bleed}"/></clipPath>')
   layers[0].append(f'<g id="print_{k}" inkscape:label="{k} {m["name"]}" clip-path="url(#clip_{k})"><image id="art_{k}" x="{x-2}" y="{y-2}" width="{w:.6f}" height="{h:.6f}" preserveAspectRatio="none" xlink:href="data:image/png;base64,{img}"/></g>')
   layers[1].append(f'<path id="bleed_{k}" d="{bleed}" stroke="#ee8116" stroke-width="0.19" fill="none" stroke-dasharray="1.2 0.8"/>')
   layers[2].append(f'<path id="safe_{k}" d="{safe}" stroke="#ffffff" stroke-width="0.22" fill="none" stroke-dasharray="1.2 0.8"/>')
   layers[3].append(f'<path id="cut_{k}" d="{cut}" stroke="#ff00ff" stroke-width="0.19" stroke-linejoin="round" fill="none"/>')
   cx=x+m['anchor'][0];cy=y+m['anchor'][1]
   layers[4].append(f'<text id="label_{k}" x="{cx:.4f}" y="{cy+1.15:.4f}" font-family="Arial,sans-serif" font-weight="bold" font-size="3.1" stroke="#142d3a" stroke-width=".36" paint-order="stroke" fill="white" text-anchor="middle">{k}</text>')
  head=f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}">'
  doc=[head,'<title>'+b['title']+' / 分层设计模板</title>','<defs>',*definitions,'</defs>']
  for i,(id,t) in enumerate([('Artwork','图案与出血'),('Bleed','出血线 2 mm'),('Safe','内缩 2 mm 安全线'),('CutContour','刀线'),('Labels','编号')]):
   doc.append(f'<g id="{id}" inkscape:groupmode="layer" inkscape:label="{t}">')
   doc+=layers[i];doc.append('</g>')
  doc.append('</svg>')
  (folder/(g+'_'+b['title']+'_分层设计.svg')).write_text(chr(10).join(doc),encoding='utf8')
def manufacturer(temp):
 import zipfile
 info=temp/'00_打样说明.txt'
 info.write_text("""头盔分片　｜　试贴与出图
版本 右侧母版镜像　·　H24 + V16　｜　单位 mm

 这套图案用于辨认各片。打样确认前请仅作纸样或材料试贴，不作为最终图案量产。
请先核对打印比例、头盔实物与厂商对贴膜材料和胶层的要求。

一　同一组用同一张画板
主壳 H 共 24 片，画板宽 740 mm、高 505 mm。
帽檐 V 共 16 片，画板宽 440 mm、高 285 mm。
左栏 R 为佩戴者右侧，右栏 L 为左侧。刀线以右侧为母版，左侧已镜像。按编号分侧贴，图案面朝外，切勿再次翻转整板。
两个画板均按 1∶1 输出。使用“实际大小”或 100% 打印，关闭适应页面、无边距放大和镜像。
先打印带编号的试贴纸样，核对右上角 100 mm 线段。该线只校验输出比例，还需在实盔上检查贴合。

二　区分印刷稿和裁切路径
“印刷出血2mm.pdf”为无片号图层的彩色印刷稿，刀线外各扩 2 mm。贴图以 RGB 输出，打样时按设备和膜材做色彩转换。
“刀线.svg”和“刀线.dxf”为同一板位的两种格式，选用一种。裁切文件中不含校准线和标记，沿路径中心切。
SVG 为洋红色闭合路径，组名 CutContour。颜色与组名用于区分，按切割软件要求设置专色或刀具。
DXF 使用毫米，原点在画板左下角，Y 轴向上。每片一条闭合多段线，图层名为片号。
导入 CAD 时保留原点。印刷和刀线共同排版或旋转，禁止分别缩放或对齐内容包围框。
最终贴膜轮廓以刀线为准。不要按出血外缘裁切。片间最小净距主壳约 8.0 mm，帽檐约 10.9 mm。

三　实物核对
原 STL 没有单位声明。按毫米解释时，对称主壳宽约 268.4 mm、长约 404.6 mm、高约 293.1 mm。原扫描最大宽约 275.5 mm，左右存在差异，勿按外接宽度比缩放整张图。
先在两侧干放 H01、H04、H02、H08 和 V04 纸样，核对冠顶弧线、眼窗、侧面紧固件和三角风孔，再做同材质试贴。
H08R 和 H08L 连续覆盖侧腰，长圆区域不留空、不加刀，两侧圆形紧固件须保持露出。H01 与 H02、H04 的最近边界距离分别约 0.77 mm、0.78 mm。确认贴片能留缝，避免拉伸跨过棱线。曲率紧的部位应由现场试贴决定调整量。
帽檐按自然、未受力状态展开。装配态仅供定位，先在自由态试贴 V04、V05 和 V08。顶座、长孔、卡槽、后排气、护颏格栅、下缘和后部铭牌等均需保留。
不得遮挡必要标识、活动件、通风和视野。请勿在盔体上直接下刀。实际边缘、胶层与扫描不一致时先暂停该片并修样。""",encoding='utf-8-sig')
 package=temp/'厂家打样_当前贴图.zip'
 with zipfile.ZipFile(package,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
  for path in sorted(temp.iterdir()):
   if path.is_file() and path!=package:z.write(path,path.name)
  for key in ['01_装配与禁贴区.png','02_展开伸缩热图.png','03_安装孔与间隙.png','05_右侧母版与镜像核验.jpg']:
   if (ROOT/key).is_file():z.write(ROOT/key,'定位与核验/'+key)
 with zipfile.ZipFile(package)as z:
  if z.testzip() is not None:raise RuntimeError('打样文件压缩校验失败。')
def refresh_web(root=ROOT):
 import base64
 web=root/'04_三维换图预览.html'
 if not web.is_file():return False
 # 只替换网页内嵌的贴图缩略图。网格、相机和原始 PNG 均保持不变
 src=web.read_text(encoding='utf8')
 pos=src.index(', raw={',src.index('const db='))+len(', raw=')
 data,used=json.JSONDecoder().raw_decode(src[pos:])
 if set(data)!=set(pieces)|{'H','V'}:raise ValueError('预览页片号与工程不一致。')
 for k in pieces:
  with original(k) as im:
   im.thumbnail((1580,1000),Image.Resampling.LANCZOS)
   buf=io.BytesIO();im.save(buf,format='PNG')
   data[k]['img']='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode('ascii')
 nxt=src[:pos]+json.dumps(data,separators=(',',':'))+src[pos+used:]
 if nxt!=src:
  with tempfile.TemporaryDirectory(dir=root,prefix='预览更新_') as work:
   f=Path(work)/web.name;f.write_text(nxt,encoding='utf8')
   os.replace(f,web)
 return True
def run(update=print,folder=None,mode='all'):
 folder=Path(folder or ROOT/'平面出图')
 folder.mkdir(exist_ok=True,parents=True)
 for k in pieces:
  with original(k) as im:pass
 with tempfile.TemporaryDirectory(dir=folder,prefix='正在生成_') as tmp:
  temp=Path(tmp)
  update('正在准备闭合刀线和毫米尺寸表…')
  emit_vectors(temp);chart_info(temp)
  for g,b in boards.items():
   for test,last in [(True,'试贴纸样'),(False,'印刷出血2mm')]:
    title=g+'_'+b['title']+'_'+last+'.pdf'
    update('正在导出 '+title)
    sheet(temp/title,g,test)
  update('正在生成透明分片…')
  clip_pngs(temp)
  update("正在核对厂家打样压缩包…")
  manufacturer(temp)
  update('正在生成可编辑的分层 SVG…')
  design_sheet(temp)
  files=[f for f in temp.rglob('*') if f.is_file()]
  for f in files:
   dest=folder/f.relative_to(temp)
   dest.parent.mkdir(parents=True,exist_ok=True)
   os.replace(f,dest)
 update('正在同步离线三维预览…')
 try:refresh_web()
 except Exception as e:raise RuntimeError('平面文件已输出，离线网页未更新。'+str(e)) from e
 update('全部完成，已输出 '+str(len(files))+' 份文件。')
 return folder
if __name__=='__main__':run()
