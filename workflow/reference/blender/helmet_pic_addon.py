# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Helmet Picture Projector Blender add-on (first-party original work).
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (MIT + NO CLAUDE;
# source-available, not OSI-approved) like all other first-party files in this
# repository; see the repository LICENSE file.
bl_info = {
    "name": "头盔贴图投影器 (Helmet Picture Projector)",
    "author": "blyatgu",
    "version": (1, 0, 0),
    "blender": (4, 2, 0),
    "location": "3D 视图 > 侧栏(N) > 头盔贴图",
    "description": "把一张图投影到选中的面上，可自由缩放/伸缩/偏移/旋转，并同时查看 UV 的变化",
    "category": "UV",
}

import math

import bpy
import bmesh
import numpy as np
from mathutils import Vector

BASE_UV = 'PIC_BASE'   # 原始平面投影（0..1），只建一次，供"复位/重新缩放"使用
LIVE_UV = 'PIC_LIVE'   # 实时变形的结果，材质实际使用的 UV 层
MAT_NAME = 'PIC_MAT'
SENT = -1.0            # 非选区的哨兵 UV，用来标记哪些 loop 属于投影区

_PATCH_FACES = None    # 投影面的面索引（numpy 数组），供编辑模式下实时更新使用


# --------------------------------------------------------------------------- #
# 基础工具
# --------------------------------------------------------------------------- #
def _uv_read(layer, arr):
    try:
        layer.uv.foreach_get('vector', arr)
    except Exception:
        layer.data.foreach_get('uv', arr)


def _uv_write(layer, arr):
    try:
        layer.uv.foreach_set('vector', arr)
    except Exception:
        layer.data.foreach_set('uv', arr)


def _xform(u, v, su, sv, ou, ov, ca, sa):
    """以 UV 中心 (0.5,0.5) 为基准做缩放 + 旋转 + 偏移"""
    x = (u - 0.5) * su
    y = (v - 0.5) * sv
    return (0.5 + x * ca - y * sa + ou, 0.5 + x * sa + y * ca + ov)


def _live_ready(context):
    obj = context.active_object
    if obj is None or obj.type != 'MESH':
        return None
    me = obj.data
    if me.uv_layers.get(BASE_UV) is None or me.uv_layers.get(LIVE_UV) is None:
        return None
    return obj


def _set_shading_material(context):
    """把 3D 视图切到"材质预览"，否则 Solid 模式根本不显示贴图。"""
    screen = getattr(context, 'screen', None)
    if screen is None:
        return
    for area in screen.areas:
        if area.type == 'VIEW_3D':
            try:
                area.spaces.active.shading.type = 'MATERIAL'
                area.tag_redraw()
            except Exception:
                pass


def apply_live(context):
    """把 PIC_BASE 按当前滑杆参数变换后写入 PIC_LIVE（3D 视图与 UV 编辑器都会同步刷新）"""
    obj = _live_ready(context)
    if obj is None:
        return
    me = obj.data
    p = context.scene.pic_proj
    rot = math.radians(p.rot)
    su, sv, ou, ov, ca, sa = p.su, p.sv, p.ou, p.ov, math.cos(rot), math.sin(rot)

    if context.mode == 'EDIT_MESH':
        bm = bmesh.from_edit_mesh(me)
        b0 = bm.loops.layers.uv.get(BASE_UV)
        l0 = bm.loops.layers.uv.get(LIVE_UV)
        if b0 is None or l0 is None:
            return
        if _PATCH_FACES is not None:
            bm.faces.ensure_lookup_table()
            for fi in _PATCH_FACES:
                f = bm.faces[int(fi)]
                for lp in f.loops:
                    u, v = lp[b0].uv
                    lp[l0].uv = _xform(u, v, su, sv, ou, ov, ca, sa)
        else:
            for f in bm.faces:
                for lp in f.loops:
                    u, v = lp[b0].uv
                    if u < -0.5 and v < -0.5:
                        continue
                    lp[l0].uv = _xform(u, v, su, sv, ou, ov, ca, sa)
        bmesh.update_edit_mesh(me)
        return

    # 物体模式：numpy 整层读写，任意面数都很快
    lb = me.uv_layers[BASE_UV]
    ll = me.uv_layers[LIVE_UV]
    n = len(me.loops)
    if n == 0:
        return
    buf = np.empty(n * 2, dtype=np.float32)
    _uv_read(lb, buf)
    a = buf.reshape(-1, 2)
    m = ~((a[:, 0] < -0.5) & (a[:, 1] < -0.5))
    x = (a[m, 0] - 0.5) * su
    y = (a[m, 1] - 0.5) * sv
    out = np.empty((x.size, 2), dtype=np.float32)
    out[:, 0] = 0.5 + x * ca - y * sa + ou
    out[:, 1] = 0.5 + x * sa + y * ca + ov
    a[m] = out
    _uv_write(ll, a.ravel())
    me.update()


# --------------------------------------------------------------------------- #
# 材质
# --------------------------------------------------------------------------- #
def _pin_other_materials(me, keep_uv='UVMap'):
    """其它材质原本用"活动 UV 层"，一旦我们把活动层切到 PIC_LIVE，它们就会取错 UV。
    这里给它们的贴图节点显式接上 UVMap 节点。"""
    for mat in me.materials:
        if mat is None or mat.name == MAT_NAME or not mat.use_nodes:
            continue
        nt = mat.node_tree
        for nd in nt.nodes:
            if nd.type != 'TEX_IMAGE':
                continue
            if any(lk.from_node.bl_idname == 'ShaderNodeUVMap'
                   for lk in nd.inputs['Vector'].links):
                continue
            uvn = nt.nodes.new('ShaderNodeUVMap')
            uvn.uv_map = keep_uv
            uvn.location = (nd.location.x - 220, nd.location.y)
            nt.links.new(uvn.outputs['UV'], nd.inputs['Vector'])


def _get_mat():
    mat = bpy.data.materials.get(MAT_NAME)
    if mat is None:
        mat = bpy.data.materials.new(MAT_NAME)
    mat.use_nodes = True
    nt = mat.node_tree
    if not nt.nodes.get('PIC_TEX'):
        nt.nodes.clear()
        uvn = nt.nodes.new('ShaderNodeUVMap')
        uvn.uv_map = LIVE_UV
        uvn.name = 'PIC_UVMAP'
        uvn.location = (-800, 0)
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.name = 'PIC_TEX'
        tex.extension = 'EXTEND'
        tex.location = (-520, 0)
        bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.location = (-160, 0)
        try:
            bsdf.inputs['Roughness'].default_value = 0.6
        except Exception:
            pass
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        out.location = (200, 0)
        nt.links.new(uvn.outputs['UV'], tex.inputs['Vector'])
        nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
        nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return mat


def _set_mat_image(img):
    mat = bpy.data.materials.get(MAT_NAME)
    if mat and mat.node_tree:
        nd = mat.node_tree.nodes.get('PIC_TEX')
        if nd:
            nd.image = img


def _find_slot(me, mat):
    for i, m in enumerate(me.materials):
        if m is mat:
            return i
    me.materials.append(mat)
    return len(me.materials) - 1


# --------------------------------------------------------------------------- #
# 属性
# --------------------------------------------------------------------------- #
def _on_change(self, context):
    try:
        apply_live(context)
    except Exception as e:            # noqa: BLE001
        print('[头盔贴图] 更新失败:', e)


def _on_image(self, context):
    _set_mat_image(self.image)
    _set_shading_material(context)
    if context.screen:
        for area in context.screen.areas:
            if area.type == 'IMAGE_EDITOR':
                try:
                    area.spaces.active.image = self.image
                except Exception:
                    pass


class PIC_Props(bpy.types.PropertyGroup):
    image: bpy.props.PointerProperty(
        name='图片', type=bpy.types.Image, update=_on_image)
    basis: bpy.props.EnumProperty(
        name='投影方向',
        items=[('NORMAL', '选区平均法线', '顺着选中面朝外的方向投影，最正'),
               ('VIEW', '当前视角', '按 3D 视图当前看过去的方向投影')],
        default='NORMAL')
    su: bpy.props.FloatProperty(name='横向缩放 U', default=1.0, soft_min=0.05, soft_max=6.0,
                                update=_on_change)
    sv: bpy.props.FloatProperty(name='纵向伸缩 V', default=1.0, soft_min=0.05, soft_max=6.0,
                                update=_on_change)
    ou: bpy.props.FloatProperty(name='横向偏移 U', default=0.0, soft_min=-2.0, soft_max=2.0,
                                update=_on_change)
    ov: bpy.props.FloatProperty(name='纵向偏移 V', default=0.0, soft_min=-2.0, soft_max=2.0,
                                update=_on_change)
    rot: bpy.props.FloatProperty(name='旋转 (度)', default=0.0, soft_min=-180.0, soft_max=180.0,
                                 update=_on_change)
    has_base: bpy.props.BoolProperty(default=False)
    face_count: bpy.props.IntProperty(default=0)


# --------------------------------------------------------------------------- #
# 算子
# --------------------------------------------------------------------------- #
class PIC_OT_project(bpy.types.Operator):
    bl_idname = 'pic.project'
    bl_label = '投影到选中面'
    bl_description = '把图片按当前方向投影到选中的面上（会新建 PIC_BASE / PIC_LIVE 两个 UV 层）'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        o = context.active_object
        return bool(o and o.type == 'MESH')

    def execute(self, context):
        global _PATCH_FACES
        obj = context.active_object
        me = obj.data
        p = context.scene.pic_proj

        # 视角基底要在退出编辑模式前取
        view_mat = None
        if p.basis == 'VIEW' and context.region_data is not None:
            view_mat = context.region_data.view_rotation.to_matrix().copy()

        prev_edit = context.mode == 'EDIT_MESH'
        if prev_edit:
            bpy.ops.object.mode_set(mode='OBJECT')

        npoly = len(me.polygons)
        nloops = len(me.loops)
        if npoly == 0 or nloops == 0:
            if prev_edit:
                bpy.ops.object.mode_set(mode='EDIT')
            return {'CANCELLED'}

        fsel = np.empty(npoly, dtype=bool)
        me.polygons.foreach_get('select', fsel)
        lt = np.empty(npoly, dtype=np.int32)
        me.polygons.foreach_get('loop_total', lt)
        lm = fsel[np.repeat(np.arange(npoly, dtype=np.int32), lt)]
        if not lm.any():
            if prev_edit:
                bpy.ops.object.mode_set(mode='EDIT')
            self.report({'WARNING'}, '没有选中任何面')
            return {'CANCELLED'}

        # 投影基底
        if view_mat is not None:
            Rm = view_mat
        else:
            fn = np.empty(npoly * 3, dtype=np.float32)
            me.polygons.foreach_get('normal', fn)
            nrm = fn.reshape(-1, 3)[fsel].mean(axis=0)
            ln = float(np.linalg.norm(nrm))
            nrm = nrm / ln if ln > 1e-9 else np.array([0.0, 0.0, 1.0], dtype=np.float32)
            Rm = Vector(tuple(float(x) for x in nrm)).to_track_quat('Z', 'Y').to_matrix()
        right = np.array(tuple(Rm @ Vector((1.0, 0.0, 0.0))), dtype=np.float32)
        up = np.array(tuple(Rm @ Vector((0.0, 1.0, 0.0))), dtype=np.float32)

        lv = np.empty(nloops, dtype=np.int32)
        me.loops.foreach_get('vertex_index', lv)
        co = np.empty(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get('co', co)
        P = co.reshape(-1, 3)[lv]
        A = np.stack([P @ right, P @ up], axis=1)

        a = A[lm]
        u0, u1 = float(a[:, 0].min()), float(a[:, 0].max())
        v0, v1 = float(a[:, 1].min()), float(a[:, 1].max())
        du = max(u1 - u0, 1e-9)
        dv = max(v1 - v0, 1e-9)

        base = np.full((nloops, 2), SENT, dtype=np.float32)
        base[lm, 0] = (A[lm, 0] - u0) / du
        base[lm, 1] = (A[lm, 1] - v0) / dv

        lb = me.uv_layers.get(BASE_UV)
        if lb is None:
            lb = me.uv_layers.new(name=BASE_UV)
        ll = me.uv_layers.get(LIVE_UV)
        if ll is None:
            ll = me.uv_layers.new(name=LIVE_UV)
        _uv_write(lb, base.ravel())
        _uv_write(ll, base.ravel())

        try:                                     # 顺手把选区 UV 选中，方便原生 G/S/R
            sel = np.zeros(nloops, dtype=np.int32)
            sel[lm] = 1
            ll.data.foreach_set('select', sel)
        except Exception:
            pass

        mat = _get_mat()
        _set_mat_image(p.image)
        slot = _find_slot(me, mat)
        mi = np.empty(npoly, dtype=np.int32)
        me.polygons.foreach_get('material_index', mi)
        mi[fsel] = slot
        me.polygons.foreach_set('material_index', mi)

        me.uv_layers.active = ll
        ll.active_render = True
        _pin_other_materials(me)
        me.update()

        _PATCH_FACES = np.nonzero(fsel)[0].astype(np.int32)
        p.has_base = True
        p.face_count = int(fsel.sum())

        _set_shading_material(context)

        if prev_edit:
            bpy.ops.object.mode_set(mode='EDIT')
        apply_live(context)

        for area in context.screen.areas if context.screen else []:
            area.tag_redraw()
        self.report({'INFO'}, '已投影 %d 个面' % int(fsel.sum()))
        return {'FINISHED'}


class PIC_OT_reset(bpy.types.Operator):
    bl_idname = 'pic.reset'
    bl_label = '复位贴图'
    bl_description = '把缩放/偏移/旋转恢复到投影时的原始状态'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        p = context.scene.pic_proj
        p.su = p.sv = 1.0
        p.ou = p.ov = p.rot = 0.0
        apply_live(context)
        return {'FINISHED'}


class PIC_OT_clear(bpy.types.Operator):
    bl_idname = 'pic.clear'
    bl_label = '清除贴图'
    bl_description = '移除贴图材质槽与 PIC_BASE / PIC_LIVE 两个 UV 层'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        global _PATCH_FACES
        obj = context.active_object
        if obj is None or obj.type != 'MESH':
            return {'CANCELLED'}
        me = obj.data
        mat = bpy.data.materials.get(MAT_NAME)
        if mat is not None:
            idx = _find_slot_index(me, mat)
            if idx is not None:
                mi = np.empty(len(me.polygons), dtype=np.int32)
                me.polygons.foreach_get('material_index', mi)
                mi[mi == idx] = 0
                me.polygons.foreach_set('material_index', mi)
                me.materials.pop(index=idx)
        for name in (LIVE_UV, BASE_UV):
            lay = me.uv_layers.get(name)
            if lay is not None:
                me.uv_layers.remove(lay)
        if me.uv_layers.get('UVMap'):
            me.uv_layers.active = me.uv_layers['UVMap']
        _PATCH_FACES = None
        context.scene.pic_proj.has_base = False
        me.update()
        return {'FINISHED'}


def _find_slot_index(me, mat):
    for i, m in enumerate(me.materials):
        if m is mat:
            return i
    return None


class PIC_OT_uv_editor(bpy.types.Operator):
    bl_idname = 'pic.uv_editor'
    bl_label = '打开 UV 编辑器'
    bl_description = '切分出一个 UV 编辑器并显示贴图，方便观察 UV 变化'
    bl_options = {'REGISTER'}

    def execute(self, context):
        img = context.scene.pic_proj.image
        for area in context.screen.areas:
            if area.type == 'IMAGE_EDITOR':
                _setup_uv_area(area, img)
                return {'FINISHED'}
        target = None
        for area in context.screen.areas:
            if area.type == 'VIEW_3D' and area.width > 600:
                target = area
                break
        if target is None:
            self.report({'WARNING'}, '没找到可以切分的 3D 视图')
            return {'CANCELLED'}
        before = {a.as_pointer() for a in context.screen.areas}
        with context.temp_override(window=context.window, screen=context.screen, area=target):
            bpy.ops.screen.area_split(direction='VERTICAL', factor=0.62)
        for area in context.screen.areas:
            if area.as_pointer() not in before:
                area.type = 'IMAGE_EDITOR'
                _setup_uv_area(area, img)
        return {'FINISHED'}


def _setup_uv_area(area, img):
    try:
        sp = area.spaces.active
        sp.mode = 'UV'
        if img is not None:
            sp.image = img
    except Exception as e:               # noqa: BLE001
        print('[头盔贴图] 设置 UV 编辑器失败:', e)


# --------------------------------------------------------------------------- #
# 直接在 3D 视图里拖拽
# --------------------------------------------------------------------------- #
class PIC_OT_drag(bpy.types.Operator):
    bl_idname = 'pic.drag'
    bl_label = '在视图里拖拽贴图'
    bl_description = ('在 3D 视图里按住左键拖动 = 移动图片；'
                      'Shift+拖 = 等比缩放，Ctrl+拖 = 旋转，Alt+拖 = 横向/纵向伸缩；'
                      '滚轮 = 缩放；Esc / 右键 = 取消')
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return (_live_ready(context) is not None
                and context.area is not None and context.area.type == 'VIEW_3D')

    def invoke(self, context, event):
        if not _live_ready(context):
            self.report({'WARNING'}, '请先点"投影到选中面"')
            return {'CANCELLED'}
        self.p = context.scene.pic_proj
        self.area = context.area
        # 面板按钮触发时 context.region 是侧栏，不是 3D 视图；
        # 这里改用 3D 视图(WINDOW 区域)的绝对坐标做基准，避免区域歧义。
        self.win = next((r for r in context.area.regions if r.type == 'WINDOW'),
                        context.region)
        self.start = (event.mouse_x - self.win.x, event.mouse_y - self.win.y)
        self.init = (self.p.ou, self.p.ov, self.p.su, self.p.sv, self.p.rot)
        self.ref = self.init
        self._was_edit = context.mode == 'EDIT_MESH'
        self._obj = context.active_object
        if self._was_edit:                     # 编辑模式逐 loop 更新太慢，拖拽时切到物体模式
            bpy.ops.object.mode_set(mode='OBJECT')
        _set_shading_material(context)
        context.window_manager.modal_handler_add(self)
        try:
            context.window.cursor_set('SCROLL_XY')
        except Exception:
            pass
        self._header(context)
        return {'RUNNING_MODAL'}

    def _header(self, context):
        if self.area:
            self.area.header_text_set(
                '拖动=移动   Shift+拖=缩放   Ctrl+拖=旋转   Alt+拖=伸缩   滚轮=缩放   Esc=取消')

    def _end(self, context, cancel):
        p = self.p
        if cancel:
            p.ou, p.ov, p.su, p.sv, p.rot = self.init
            apply_live(context)
        if self._was_edit and self._obj is not None:
            try:
                context.view_layer.objects.active = self._obj
                bpy.ops.object.mode_set(mode='EDIT')
            except Exception:
                pass
        try:
            context.window.cursor_set('DEFAULT')
        except Exception:
            pass
        if self.area:
            self.area.header_text_set(None)
        return {'CANCELLED'} if cancel else {'FINISHED'}

    def modal(self, context, event):
        p = self.p
        w = max(self.win.width, 1)
        h = max(self.win.height, 1)

        if event.type == 'MOUSEMOVE':
            dx = (event.mouse_x - self.win.x) - self.start[0]
            dy = (event.mouse_y - self.win.y) - self.start[1]
            if event.shift:                     # 等比缩放
                f = max(0.02, 1.0 + (dx - dy) / h)
                p.su = self.ref[2] * f
                p.sv = self.ref[3] * f
            elif event.ctrl:                    # 旋转
                p.rot = self.ref[4] + dx * 0.4
            elif event.alt:                     # 横向/纵向分别伸缩
                p.su = max(0.02, self.ref[2] * (1.0 + dx / w))
                p.sv = max(0.02, self.ref[3] * (1.0 - dy / h))
            else:                               # 平移
                p.ou = self.ref[0] + dx / w
                p.ov = self.ref[1] - dy / h
            if self.area:
                self.area.tag_redraw()
            return {'RUNNING_MODAL'}

        if event.type in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            f = 1.1 if event.type == 'WHEELUPMOUSE' else 1.0 / 1.1
            p.su = max(0.02, p.su * f)
            p.sv = max(0.02, p.sv * f)
            self.ref = (p.ou, p.ov, p.su, p.sv, p.rot)
            if self.area:
                self.area.tag_redraw()
            return {'RUNNING_MODAL'}

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            self.start = (event.mouse_x - self.win.x, event.mouse_y - self.win.y)
            self.ref = (p.ou, p.ov, p.su, p.sv, p.rot)
            return {'RUNNING_MODAL'}
        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            return self._end(context, False)
        if event.type in {'ESC', 'RIGHTMOUSE'}:
            return self._end(context, True)
        return {'RUNNING_MODAL'}


# --------------------------------------------------------------------------- #
# 面板
# --------------------------------------------------------------------------- #
class PIC_PT_panel(bpy.types.Panel):
    bl_label = '头盔贴图'
    bl_idname = 'PIC_PT_panel'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = '头盔贴图'

    def draw(self, context):
        p = context.scene.pic_proj
        lay = self.layout
        lay.use_property_split = False

        lay.prop(p, 'image', text='')
        lay.prop(p, 'basis')

        row = lay.row()
        row.scale_y = 1.5
        row.operator('pic.project', icon='UV', text='投影到选中面')

        row = lay.row()
        row.scale_y = 1.6
        row.operator('pic.drag', text='✥ 在视图里拖拽贴图')

        if not p.has_base:
            lay.label(text='先在编辑模式选好面，再点「投影到选中面」', icon='INFO')
            return

        lay.label(text='已投影 %d 个面' % p.face_count)

        box = lay.box()
        box.label(text='贴图调整（实时）', icon='IMAGE_DATA')
        box.prop(p, 'su')
        box.prop(p, 'sv')
        box.prop(p, 'ou')
        box.prop(p, 'ov')
        box.prop(p, 'rot')

        row = lay.row(align=True)
        row.operator('pic.reset', icon='LOOP_BACK')
        row.operator('pic.uv_editor', icon='SEQ_SPLITVIEW')
        lay.operator('pic.clear', icon='TRASH')

        if context.mode == 'EDIT_MESH':
            lay.label(text='编辑模式下大选区会略卡', icon='ERROR')
            lay.label(text='拖滑杆建议切到 Object 模式')


classes = (
    PIC_Props,
    PIC_OT_project,
    PIC_OT_drag,
    PIC_OT_reset,
    PIC_OT_clear,
    PIC_OT_uv_editor,
    PIC_PT_panel,
)


def _ctx_menu_draw(self, context):
    """在 3D 视图右键菜单里也放一个入口，免得找不到侧栏。"""
    p = getattr(context.scene, 'pic_proj', None)
    if p is not None and p.has_base:
        self.layout.separator()
        self.layout.operator('pic.drag', text='拖拽贴图（头盔贴图）')


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.pic_proj = bpy.props.PointerProperty(type=PIC_Props)
    try:
        bpy.types.VIEW3D_MT_object_context_menu.append(_ctx_menu_draw)
    except Exception as e:            # noqa: BLE001
        print('[头盔贴图] 注册右键菜单失败:', e)


def unregister():
    try:
        bpy.types.VIEW3D_MT_object_context_menu.remove(_ctx_menu_draw)
    except Exception:
        pass
    if hasattr(bpy.types.Scene, 'pic_proj'):
        del bpy.types.Scene.pic_proj
    for c in reversed(classes):
        bpy.utils.unregister_class(c)


if __name__ == '__main__':
    register()
