from pathlib import Path
from collections import Counter,defaultdict
import bpy
root=Path(bpy.data.filepath).parent/'平面出图'/'网格另存'
root.mkdir(parents=True,exist_ok=True)
def ordered(obj):
 # 从真实边界拓扑取唯一闭合环，允许改动坐标和版位，拒绝破损或多圈网格
 counts=Counter(key for f in obj.data.polygons for key in f.edge_keys)
 adj=defaultdict(list)
 for (a,b),cnt in counts.items():
  if cnt==1:adj[a].append(b);adj[b].append(a)
 if not adj or any(len(v)!=2 for v in adj.values()):raise ValueError(obj.name+' 的网格边界不完整')
 ids=[min(adj)];seen=set(ids)
 while len(ids)<len(adj):
  nxt=[i for i in adj[ids[-1]] if i not in seen]
  if not nxt:raise ValueError(obj.name+' 不是单一闭合环')
  ids.append(nxt[0]);seen.add(nxt[0])
 if ids[0] not in adj[ids[-1]]:raise ValueError(obj.name+' 未闭合')
 return [obj.matrix_world@obj.data.vertices[i].co for i in ids]
for s in bpy.data.scenes:
 if '图板代号' not in s:continue
 g=s['图板代号'];W=s['画板宽_mm'];H=s['画板高_mm']
 svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}"><g fill="none" stroke="#ff00ff" stroke-width="0.1" stroke-linejoin="round">']
 for obj in sorted(s.objects,key=lambda o:o.name):
  if '裁切码' not in obj:continue
  seq=ordered(obj)
  path='M '+' L '.join('%.5f %.5f'%(W/2+p.x*1000,H/2-p.y*1000)for p in seq)+' Z'
  svg.append('<path id="'+obj['裁切码']+'" d="'+path+'"/>')
 svg.append('</g></svg>')
 (root/(g+'_网格刀线.svg')).write_text(chr(10).join(svg),encoding='utf8')
 print(g,'闭合轮廓数',len(svg)-2)
if not bpy.app.background:bpy.ops.wm.path_open(filepath=str(root))
