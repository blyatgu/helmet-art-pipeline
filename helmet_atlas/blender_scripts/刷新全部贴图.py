import bpy
from pathlib import Path
root=Path(bpy.data.filepath).parent
pics=[im for im in bpy.data.images if im.filepath.replace(chr(92),'/').startswith('//贴图/')]
for im in pics:im.reload()
for a in bpy.context.screen.areas:a.tag_redraw()
def message(self,context):self.layout.label(text='已重新读取 '+str(len(pics))+' 张贴图。')
if not bpy.app.background:bpy.context.window_manager.popup_menu(message,title='头盔贴纸')
print('已刷新',len(pics),'张贴图')
