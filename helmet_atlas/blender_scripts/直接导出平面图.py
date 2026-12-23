from pathlib import Path
import bpy,subprocess,os,shutil
root=Path(bpy.data.filepath).parent
python=shutil.which('python') or shutil.which('py')
if not python:raise RuntimeError('请安装 Python 并按说明配置 Pillow 和 reportlab。')
for pic in bpy.data.images:
 if pic.filepath.replace(chr(92),'/').startswith('//贴图/'):pic.reload()
res=subprocess.run([python,'-X','utf8',str(root/'工具'/'export.py')],cwd=root,capture_output=True,encoding='utf8',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
if res.returncode:raise RuntimeError(res.stderr or res.stdout)
print(res.stdout)
def message(self,context):self.layout.label(text='已从磁盘贴图输出 主壳、帽檐两套图板与透明分片。')
if not bpy.app.background:
 bpy.context.window_manager.popup_menu(message,title='出图完成')
 bpy.ops.wm.path_open(filepath=str(root/'平面出图'))
