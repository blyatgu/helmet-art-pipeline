# -*- coding: utf-8 -*-
# REFERENCE ONLY - original production script, redacted and parameterised for publication.
# Runs on the neutral fixture via examples/production_extras.py (HELMET_WORKSPACE=<root>; HELMET_ATLAS_DIR=<shell>).
# The runnable source-available implementation lives in src/helmet_art/ and examples/.
# Part of Helmet Art Pipeline; licensed under MITNC-1.0 (see LICENSE).
"""贴片换图与出图。单片使用原展开画布，多片共用按曲面位置计算的画布。

Module import is safe without tkinter or a display: the optional Tk import falls
back to ``None`` so the pure helpers (e.g. ``crop``) can be smoke-tested; ``Studio``
and the Tk main loop only run when tkinter/display are available.
"""
try:
 import tkinter as tk
 from tkinter import ttk,filedialog,messagebox
except Exception:  # headless CI / Python built without Tk: pure helpers stay importable
 tk=ttk=filedialog=messagebox=None
import queue,threading,os,sys
from dataclasses import replace
from pathlib import Path
import numpy as np
from PIL import Image,ImageOps,ImageTk
import export
import subset
from export import pieces,ROOT,P
import batchsave as batch
from batchsave import texture
from groupmap import Layout,Place,Pose,MODES,VIEWS,opposite
from previewmap import Live,Board,load,miniature,hitcode,single_board,viewfiles,loadsmall
INK='#143340';SEA='#00766a';SUB='#506b70';STONE='#e9eeec';PAPER='#f6f8f6'
WHITE='#ffffff';DARK='#112f39';SOFT='#e0f1ec';RED='#a94227';ACC='#f9bd65'
FAMILY='Microsoft YaHei UI'
def crop(im,size,zoom,dx,dy,quality=False):
    w,h=size;i,j=im.size
    fac=max(w/i,h/j)*zoom
    tw=w/fac;th=h/fac
    x=(i-tw)*dx;y=(j-th)*dy
    box=(max(0,x),max(0,y),min(i,x+tw),min(j,y+th))
    return im.resize((w,h),Image.Resampling.LANCZOS if quality else Image.Resampling.BILINEAR,box=box)

def store_image(k,im):
    result=batch.save_batch([k],lambda key,stage:im,'单片换图')
    loadsmall.cache_clear()
    return result

def panel(root,bg=PAPER):
    return tk.Frame(root,bg=bg,highlightthickness=0,borderwidth=0)
def text(root,t,sz=10,co=INK,bold=False,bg=None):
    return tk.Label(root,text=t,anchor='w',font=(FAMILY,sz,'bold' if bold else 'normal'),
                    bg=bg or root.cget('bg'),fg=co,borderwidth=0,highlightthickness=0)
def btn(root,t,fn,base=WHITE,co=INK,pad=10,sz=10,py=7):
    return tk.Button(root,text=t,command=fn,bg=base,fg=co,activebackground='#bfe5da',activeforeground=INK,
                     relief='flat',borderwidth=0,highlightthickness=0,padx=pad,pady=py,cursor='hand2',
                     font=(FAMILY,sz,'bold'),disabledforeground='#859896')
def check(root,t,val,fn):
    return tk.Checkbutton(root,text=t,variable=val,command=fn,font=(FAMILY,9),highlightthickness=0,
                          borderwidth=0,bg=root.cget('bg'),fg=SUB,activebackground=root.cget('bg'),cursor='hand2')
def canvas(parent,bg,cursor):
    return tk.Canvas(parent,width=220,height=185,background=bg,cursor=cursor,borderwidth=0,highlightthickness=0)

def state(button,on):
    button.config(fg=WHITE if on else SUB,bg=SEA if on else PAPER)
def row(unit,padx=3,pady=4):
    unit.pack(side='left',padx=padx,pady=pady)
    return unit
def tail(unit,padx=4,pady=4):
    unit.pack(side='right',padx=padx,pady=pady)
    return unit

class Studio:
    def __init__(self,window):
        self.root=r=window
        self.k='H08R';self.key='R';self.group='H';self.multi=False
        self.lock=False;self.dirty=False;self.pending=None;self.jobs=queue.Queue()
        self.original=None;self.quick=None;self.z=1.;self.dx=self.dy=.5;self.hit=None;self.camera_hit=None
        self.selected=set();self.anchor=None;self.items=[];self.pose=Pose();self.mode='auto'
        self.guide=tk.BooleanVar(value=True);self.labels=tk.BooleanVar(value=True);self.marker=tk.BooleanVar(value=False)
        self.layout=None;self.board=None;self.board_key=None;self.live=None
        self.magnify=1.;self.centerview=np.array([.5,.5])
        self.source_name='';self.notice=''
        r.title('头盔贴纸   ·   换图与出图')
        r.configure(bg=STONE)
        r.geometry(f'{min(1510,r.winfo_screenwidth()-64)}x{min(920,r.winfo_screenheight()-100)}')
        r.minsize(976,616)
        r.protocol('WM_DELETE_WINDOW',self.close)
        # 使用独立的模式按钮，普通单击即可增删一片，切换主壳和帽檐时保留已勾选项。
        top=panel(r,DARK);top.pack(fill='x')
        row(text(top,'头盔贴纸',16,WHITE,True),(20,16),13)
        row(text(top,'换图与出图',10,'#b3cfcf'),(0,22),8)
        self.singlebtn=row(btn(top,'单片换图',lambda:self.set_multi(False),DARK,WHITE,17,11),1)
        self.multibtn=row(btn(top,'多片连图',lambda:self.set_multi(True),DARK,WHITE,17,11),1)
        for i,(s,cmd) in enumerate([('出图目录',lambda:self.open(ROOT/'平面出图')),
                                    ('禁贴区',lambda:self.open(ROOT/'01_装配与禁贴区.png')),('使用说明',self.help)]):
            tail(btn(top,s,cmd,'#274953','#f5faf8',11,9),(2,16 if not i else 2))
        self.bar=panel(r,WHITE);self.bar.pack(side='bottom',fill='x')
        self.go=tail(btn(self.bar,'保存并生成全部文件',self.run,SEA,WHITE,18,11,9),(5,15),10)
        self.savebtn=tail(btn(self.bar,'只保存这片',self.save_click,SOFT,SEA,13,10,9))
        self.onlybtn=btn(self.bar,'仅导出所选',lambda:self.independent(False),DARK,WHITE,12,10,9)
        self.backbtn=tail(btn(self.bar,'撤销上次保存',self.undo,PAPER,SUB,10,9,10))
        self.hint=text(self.bar,'',9,SUB);self.hint.config(justify='left',wraplength=515)
        self.hint.pack(side='left',padx=(15,4),pady=6,fill='both',expand=1)
        self.hint.bind('<Configure>',lambda e:self.hint.configure(wraplength=max(140,e.width-10)))
        side=panel(r,WHITE);side.pack(side='left',fill='y',padx=(10,0),pady=10)
        self.side=side
        self.side_title=text(side,'选择贴片',11,INK,True);self.side_title.pack(fill='x',padx=11,pady=(11,2))
        self.side_help=text(side,'R 右侧  ·  L 左侧',9,SUB)
        self.side_help.pack(fill='x',padx=10,pady=(2,5))
        self.buttons={};tabs=panel(side,WHITE);tabs.pack(fill='x',padx=7,pady=3)
        for g,t in [('H','主壳 24'),('V','帽檐 16')]:
            b=btn(tabs,t,lambda g=g:self.tab(g),WHITE,INK,3,9,6)
            b.pack(side='left',expand=1,fill='x',padx=1);self.buttons[g]=b
        self.shortcuts=panel(side,WHITE)
        self.select_btn={}
        for code,name in [('R','右侧'),('L','左侧'),('*','全选'),('-','清空')]:
            b=btn(self.shortcuts,name,lambda value=code:self.selectset(value),PAPER,SUB,4,9,4)
            b.pack(side='left',expand=1,fill='x',padx=1);self.select_btn[code]=b
        self.reload=btn(side,'重读当前贴图',self.reload_saved,WHITE,SUB,5,9,5)
        self.reload.pack(side='bottom',fill='x',padx=8,pady=(3,6))
        self.sync=btn(side,'保存并镜像到对侧',self.mirror_other,SOFT,SEA,7,9,7)
        self.sync.pack(side='bottom',fill='x',padx=8,pady=3)
        self.pickbox=lst=panel(side,WHITE);lst.pack(fill='both',expand=1,padx=7,pady=5)
        self.pick=tk.Listbox(lst,width=22,height=6,relief='flat',borderwidth=0,highlightthickness=0,
                             activestyle='none',selectbackground=SEA,selectforeground=WHITE,exportselection=0,
                             font=(FAMILY,10),fg=INK,background=WHITE,cursor='hand2')
        scrollbar=tk.Scrollbar(lst,orient='vertical',command=self.pick.yview)
        self.pick.config(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right',fill='y');self.pick.pack(fill='both',expand=1)
        self.pick.bind('<Button-1>',self.listclick)
        self.pick.bind('<B1-Motion>',lambda e:'break')
        self.pick.bind('<ButtonRelease-1>',lambda e:'break')
        for cmd in ['<space>','<Return>']:
            self.pick.bind(cmd,self.keyclick)
        for cmd,d in [('<Up>',-1),('<Down>',1)]:
            self.pick.bind(cmd,lambda e,step=d:self.keymove(step))
        self.pick.bind('<Control-a>',self.selectall)
        self.pick.bind('<Control-A>',self.selectall)
        main=panel(r,STONE);main.pack(side='left',expand=1,fill='both',padx=10,pady=10)
        tools=panel(main,WHITE);tools.pack(side='top',fill='x',pady=(0,2))
        self.imgbtn=tail(btn(tools,'选择图片',self.choose,SEA,WHITE,16,10,8),(5,12),8)
        self.recipes=panel(tools,WHITE)
        self.samplebtn=row(btn(self.recipes,'试用示例',self.example,SOFT,SEA,8,9),2,2)
        row(btn(self.recipes,'打开方案',self.from_plan,PAPER,SUB,7,9),2,2)
        self.saveplan=row(btn(self.recipes,'存方案',self.to_plan,PAPER,SUB,7,9),2,2)
        self.templatebtn=row(btn(self.recipes,'导出模板',lambda:self.independent(True),PAPER,SUB,7,9),2,2)
        self.title=row(text(tools,'',12,INK,True),(14,4),10)
        self.size=row(text(tools,'',9,SUB),6)
        self.foot=panel(main,WHITE);self.foot.pack(side='bottom',fill='x',pady=(2,0))
        self.editrow=panel(self.foot,WHITE);self.editrow.pack(side='bottom',fill='x',padx=7,pady=(4,6))
        bar=self.editrow
        for i,(t,fn) in enumerate([('−',lambda:self.zoom(1/1.12)),('+',lambda:self.zoom(1.12))]):
            row(btn(bar,t,fn,STONE,INK,11,11,5),2)
            if i==0:self.zoomlabel=row(text(bar,'100%',9,SUB),4)
        self.centerbtn=row(btn(bar,'居中',self.reset,PAPER,INK,8,9),3)
        row(btn(bar,'旋转 90°',self.rotate,PAPER,INK,8,9),2)
        row(btn(bar,'镜像',self.flip,PAPER,INK,8,9),2)
        self.addtools=panel(bar,WHITE)
        self.fitbtn=row(btn(self.addtools,'完整图',self.fit_toggle,SOFT,SEA,8,9),2)
        self.turnleft=row(btn(self.addtools,'−1°',lambda:self.spin(-1),PAPER,INK,6,9),(6,2))
        self.turnval=row(text(self.addtools,'0°',9,SUB),3)
        self.turnright=row(btn(self.addtools,'+1°',lambda:self.spin(1),PAPER,INK,6,9),2)
        tail(check(bar,'2 mm 安全线',self.guide,self.schedule),5)
        self.numcheck=check(bar,'片号',self.labels,self.schedule)
        self.mapping=panel(self.foot,PAPER)
        row(text(self.mapping,'取图方式',9,SUB,True),(12,6),6)
        self.mapmenu=ttk.Combobox(self.mapping,width=18,state='readonly',font=(FAMILY,10),values=list(MODES.values()))
        self.mapmenu.current(0);row(self.mapmenu,3,6)
        self.mapmenu.bind('<<ComboboxSelected>>',self.change_mode)
        self.mapmenu.bind('<MouseWheel>',lambda e:'break')
        self.board_note=row(text(self.mapping,'',9,SUB),9,6)
        self.mapview=tail(btn(self.mapping,'用右侧预览视角',self.from_view,WHITE,SEA,8,9,5),8,4)
        columns=panel(main,STONE);columns.pack(expand=True,fill='both')
        columns.rowconfigure(0,weight=1)
        columns.columnconfigure(0,weight=1,uniform='half');columns.columnconfigure(1,weight=1,uniform='half')
        left=panel(columns,WHITE);left.grid(column=0,row=0,padx=(0,1),sticky='nsew')
        back='#f4f5f2'
        right=panel(columns,back);right.grid(column=1,row=0,padx=(1,0),sticky='nsew')
        self.arrange=text(left,'裁切预览',10,INK,True);self.arrange.pack(fill='x',padx=12,pady=(10,4))
        self.meta=text(left,'',9,SUB)
        self.meta.pack(fill='x',side='bottom',padx=12,pady=(6,10))
        self.art=canvas(left,WHITE,'fleur');self.art.pack(expand=1,fill='both')
        line=panel(right,back);line.pack(fill='x',padx=8,pady=(7,0))
        self.cam_title=row(text(line,'模型预览',10,INK,True),4,2)
        self.showmarks=check(line,'标出已选',self.marker,self.refresh)
        tail(btn(line,'复位',self.resetcam,WHITE,SUB,7,9,4),2,0)
        self.viewbar=views=panel(right,back);views.pack(side='bottom',pady=(0,9))
        self.views={}
        for i,(key,t) in enumerate(VIEWS.items()):
            button=btn(views,t,lambda key=key:self.angle(key),WHITE,SUB,11,9,5)
            self.views[key]=button;button.grid(row=i//4,column=i%4,padx=2,pady=2,sticky='ew')
        self.cam=canvas(right,back,'hand2');self.cam.pack(expand=1,fill='both')
        self.cam.bind('<ButtonPress-1>',self.campress);self.cam.bind('<B1-Motion>',self.cammove)
        self.cam.bind('<ButtonRelease-1>',self.camrelease);self.cam.bind('<MouseWheel>',self.camwheel)
        self.art.bind('<ButtonPress-1>',self.press);self.art.bind('<B1-Motion>',self.drag)
        self.art.bind('<ButtonRelease-1>',lambda e:setattr(self,'hit',None))
        self.art.bind('<MouseWheel>',lambda e:self.zoom(1.09 if e.delta>0 else 1/1.09))
        self.art.bind('<Shift-MouseWheel>',lambda e:self.spin(1 if e.delta>0 else -1))
        self.art.bind('<Configure>',self.schedule);self.cam.bind('<Configure>',self.schedule)
        r.bind('<Control-o>',lambda e:self.choose());r.bind('<Control-s>',lambda e:self.save_click())
        r.bind('<Control-z>',lambda e:self.undo());r.bind('<F1>',lambda e:self.help())
        self.build_mode()
        self.switch('H08R');self.poll()

    def status(self,t,err=False):
        self.notice=t;self.hint.config(text=t,fg=RED if err else SUB)

    def open(self,path):
        try:os.startfile(path)
        except OSError:self.status('文件无法打开，请检查工程目录。',True)

    def help(self):
        helpfile=ROOT/'多片连图_使用说明.txt'
        if helpfile.is_file():self.open(helpfile)
        else:self.open(ROOT/'先读我_换图与打样.txt')

    def build_mode(self):
        for b,on in [(self.singlebtn,not self.multi),(self.multibtn,self.multi)]:
            b.config(fg=DARK if on else '#d1e5e5',bg=ACC if on else '#274953')
        if self.multi:
            self.shortcuts.pack(fill='x',padx=6,pady=4,before=self.pickbox)
            self.recipes.pack(side='right',padx=3,pady=3,before=self.title)
            self.addtools.pack(side='left',padx=1,pady=1)
            self.numcheck.pack(side='right',padx=4)
            self.showmarks.pack(side='right',padx=4)
            self.onlybtn.pack(side='right',padx=4,pady=4,before=self.savebtn)
            self.mapping.pack(fill='x',side='top')
        else:
            for w in (self.shortcuts,self.recipes,self.addtools,self.numcheck,self.showmarks,self.mapping,self.onlybtn):w.pack_forget()
        self.side_title.config(text='点击增减贴片' if self.multi else '选择贴片')
        self.side_help.config(text='Shift 连选  ·  切栏保留选择' if self.multi else 'R 右侧   L 左侧  ·  Ctrl 多选')
        self.arrange.config(text='同图取景   /   拖动图案，滚轮缩放' if self.multi else '单片裁切   /   拖动图案，滚轮缩放')
        self.reload.config(text='退出本次连图' if self.multi else '重读当前贴图')
        self.imgbtn.config(text='选择一张图' if self.multi else '选择图片')
        self.centerbtn.config(text='重置' if self.multi else '居中')
        self.live=None;self.board=None;self.board_key=None;self.layout=None
        self.cam_title.config(text='模型预览   /   点选增减' if self.multi else '模型预览   /   点选切换')

    def controls(self):
        n=len(self.selected)
        show=self.multi
        self.go.config(state='disabled' if self.lock or (show and not n) else 'normal',text='处理中…' if self.lock else '保存并生成全部文件')
        for button in (self.onlybtn,self.templatebtn):
            button.config(state='disabled' if self.lock or not n else 'normal')
        self.savebtn.config(text=('保存所选 '+str(n)+' 片') if show else '只保存这片',
                            state='disabled' if self.lock or (show and (not n or self.original is None)) else 'normal')
        conflict=any(opposite(k)in self.selected for k in self.selected)
        self.sync.config(state='disabled' if self.lock or (show and (conflict or not n)) else 'normal',
                         text='已包含左右对应片' if show and conflict else ('整组镜像到对侧' if show else '保存并镜像到对侧'))
        self.saveplan.config(state='disabled' if self.lock or not n or self.original is None else 'normal')
        self.backbtn.config(state='disabled' if self.lock else 'normal')
        self.mapmenu.config(state='disabled' if self.lock else 'readonly')
        if show:
            self.title.config(text=f'已选 {n} 片')
            self.size.config(text='主壳 '+str(sum(k[0]=='H' for k in self.selected))+'   帽檐 '+str(sum(k[0]=='V' for k in self.selected)))
            self.fitbtn.config(text='铺满' if self.pose.contain else '完整图')
            self.mapview.config(text='按当前视角取图',state='normal' if self.key not in 'HV' or not any(k[0]!=self.key for k in self.selected)else 'disabled')
        for code,b in self.buttons.items():
            title='主壳' if code=='H' else '帽檐'
            total=24 if code=='H' else 16
            ct=sum(k[0]==code for k in self.selected)
            b.config(text=title+' '+(f'{ct}/{total}' if show else str(total)))
            state(b,code==self.group)

    def guard(self):
        if self.lock:return False
        if not self.dirty:return True
        if self.multi:
            if not self.selected:
                return messagebox.askyesno('清除取景','当前未勾选贴片。放弃这次取景调整吗？',parent=self.root)
            textline='要将本次取景写入工程的 '+str(len(self.selected))+' 片贴图吗？\n选「否」保留工程原图，已单独导出的文件和方案仍会保留。'
        else:textline='保存对 '+self.k+' 的修改吗？'
        ok=messagebox.askyesnocancel('有改动尚未保存',textline,parent=self.root,default=messagebox.CANCEL)
        if ok is None:return False
        if ok:return self.save()
        return True

    def close(self):
        if self.lock:self.status('正在处理贴图，请等待完成后再关闭。');return
        if self.guard():self.root.destroy()

    def set_multi(self,on):
        if self.multi==on:return True
        if not self.guard():return False
        self.dirty=False;self.multi=on;self.hit=None;self.board=None;self.original=None;self.quick=None
        self.mode='auto';self.mapmenu.current(0);self.pose=Pose();self.source_name=''
        self.build_mode()
        if on:
            self.group=self.k[0];self.anchor=self.k
            self.set_selection({self.k},self.k,True)
            self.status('点击片号或模型增减贴片，再选一张图。可跨主壳和帽檐选片。')
        else:
            self.selected.clear()
            self.switch(self.k,True)
        return True

    def reload_saved(self):
        if self.multi:self.set_multi(False)
        else:self.switch(self.k)

    def tab(self,g):
        if self.lock:return
        if not self.multi:self.switch(g+'01R');return
        self.group=g;self.anchor=None;self.focuslist(False);self.controls()
        self.angle('V' if g=='V' else 'R')
        self.status('当前栏可勾选'+('主壳' if g=='H' else '帽檐')+'。切换栏目不会取消其他勾选。')

    def focuslist(self,see=True):
        new=[k for k in pieces if k[0]==self.group]
        change=new!=self.items
        pos=self.pick.yview()[0] if self.items and not change else 0.
        self.items=new
        self.pick.delete(0,'end')
        for i,k in enumerate(new):
            on=self.multi and k in self.selected
            self.pick.insert('end',(('  ✓  ' if on else '  □  ')if self.multi else '  ')+k+'   '+pieces[k]['name'])
            if on:self.pick.itemconfig(i,bg=SOFT,fg=SEA)
        self.pick.selection_clear(0,'end')
        if self.k in new:
            i=new.index(self.k);self.pick.activate(i)
            if not self.multi:self.pick.selection_set(i)
        if not change:self.pick.yview_moveto(pos)
        if see and self.k in new:self.pick.see(new.index(self.k))

    def listclick(self,e):
        if self.lock:return 'break'
        self.pick.focus_set()
        idx=self.pick.nearest(e.y)
        box=self.pick.bbox(idx)
        if box is not None and box[1]<=e.y<box[1]+box[3]:self.choose_piece(self.items[idx],e.state)
        return 'break'

    def keyclick(self,e):
        self.choose_piece(self.items[self.pick.index('active')],e.state)
        return 'break'

    def keymove(self,d):
        i=max(0,min(len(self.items)-1,self.pick.index('active')+d))
        if not self.multi:self.switch(self.items[i])
        else:
            self.pick.activate(i);self.pick.see(i)
            self.pick.selection_clear(0,'end');self.pick.selection_set(i)
        return 'break'

    def selectall(self,event=None):
        if not self.multi and not self.set_multi(True):return 'break'
        self.selectset('*');return 'break'

    def selectset(self,op):
        if self.lock:return
        if op=='-':
            self.anchor=None
            self.set_selection(set(),self.k,True)
            self.status('已清空两栏选择。可继续勾选，当前原图仍会保留。')
            return
        add={k for k in self.items if op=='*' or k[-1]==op}
        self.set_selection({k for k in self.selected if k[0]!=self.group}|add,next(k for k in self.items if k in add),True)
        self.angle('V' if self.group=='V' else ('E' if op=='*' else op))
        self.anchor=None
        self.status('右侧、左侧和全选只重设当前栏。清空会清除两栏的选择。')

    def choose_piece(self,k,modifiers=0,fromcam=False):
        if self.lock:return
        if not self.multi and modifiers&5 and not self.set_multi(True):return
        if not self.multi:
            if k!=self.k:self.switch(k,fromcam)
            return
        other=self.selected.copy()
        if modifiers&1 and self.anchor and self.anchor[0]==k[0]:
            keys=[i for i in pieces if i[0]==k[0]]
            a,b=sorted([keys.index(k),keys.index(self.anchor)])
            other.update(keys[a:b+1])
        else:
            other.symmetric_difference_update([k]);self.anchor=k
        self.group=k[0]
        self.set_selection(other,k,fromcam)
        if not fromcam:
            if k in other and not self.enough(k,self.key):self.angle(self.best(k))
            elif other and not any(self.enough(i,self.key) for i in other):
                self.angle(self.best(next(i for i in pieces if i in other)))

    def set_selection(self,keys,active=None,see=True):
        if self.lock:return
        if active is not None:self.k=active
        self.selected=set(keys)
        if self.mode in ('H','V') and any(k[0]!=self.mode for k in self.selected):
            self.mode='auto';self.mapmenu.current(0)
        if self.mode in ('band','front') and not any(k[0]=='H' for k in self.selected):
            self.mode='auto';self.mapmenu.current(0)
        self.focuslist(see)
        self.layout=None;self.board_key=None;self.board=None;self.live=None;self.hit=None
        if self.original is not None:self.dirty=True
        self.controls();self.schedule()

    def enough(self,k,key):
        return len(viewfiles(key)[1].get(k,([],))[0])>120

    def best(self,k):
        if k[0]=='V' and k[1:3] not in ('06','07','08'):return 'V'
        if k[0]=='H' and k[1:3] in ('03','06','07'):return 'B'
        if k[0]=='H' and k[1:3] in ('04','05'):return 'H'
        return k[-1]

    def switch(self,k,keep=False):
        if self.multi:
            self.choose_piece(k,fromcam=keep);return
        if not self.guard():self.focuslist();return
        try:im=load(texture(k))
        except Exception as e:messagebox.showerror('无法打开贴图',str(e),parent=self.root);return
        self.k=k;self.group=k[0];self.focuslist()
        m=pieces[k];self.title.config(text=k+'   '+m['name'])
        self.size.config(text='%.1f × %.1f mm    ·    %d × %d px'%(*m['wh'],*m['px']))
        self.set_source(im,False,k+'.png')
        if not keep:
            best=self.best(k)
            if k not in viewfiles(best)[1]:best=max(VIEWS,key=lambda z:len(viewfiles(z)[1].get(k,([],))[0]))
            self.angle(best)
        self.status('单击选片，Ctrl 加单击可进入多片连图。右图滚轮可放大查看接缝。')

    def refresh(self):
        self.live=None;self.schedule()

    def angle(self,key):
        self.key=key
        for k,b in self.views.items():state(b,key==k)
        self.controls();self.live=None;self.resetcam()

    def resetcam(self):
        self.magnify=1.;self.centerview=np.array([.5,.5])
        self.camera_hit=None
        self.schedule()

    def camera_info(self):
        w=max(20,self.cam.winfo_width());h=max(20,self.cam.winfo_height())
        scale=min((w-10)/1180,(h-10)/1040)*self.magnify
        full=np.array([1180,1040])*scale
        center=np.array([w,h])*.5
        lim=np.minimum(.5,center/full)
        self.centerview=np.clip(self.centerview,lim,1-lim)
        origin=center-self.centerview*full
        return w,h,full,origin

    def campress(self,e):self.camera_hit=(e.x,e.y,self.centerview.copy())
    def cammove(self,e):
        if self.camera_hit is None:return
        x,y,c=self.camera_hit
        if abs(e.x-x)+abs(e.y-y)<4:return
        self.centerview=c-np.array([e.x-x,e.y-y])/self.camera_info()[2]
        self.schedule()
    def camrelease(self,e):
        if self.camera_hit is None:return
        x,y,c=self.camera_hit;self.camera_hit=None
        if abs(e.x-x)+abs(e.y-y)<5:self.hitpiece(e)
    def camwheel(self,e):
        pt=np.array([e.x,e.y])
        w,h,f,o=self.camera_info();ratio=(pt-o)/f
        self.magnify=max(1.,min(7.,self.magnify*(1.22 if e.delta>0 else 1/1.22)))
        self.centerview=ratio-(pt-[w*.5,h*.5])/self.camera_info()[2]
        self.schedule()
    def hitpiece(self,e):
        if self.lock:return
        w,h,f,o=self.camera_info()
        x,y=((np.array([e.x,e.y])-o)/f)*[1180,1040]
        k=hitcode(self.key,round(x),round(y))
        if k:self.choose_piece(k,getattr(e,'state',0),True)

    def change_mode(self,event=None,mode=None):
        if self.lock:return
        value=mode or list(MODES)[self.mapmenu.current()]
        if value in ('H','V') and any(k[0]!=value for k in self.selected):
            self.mapmenu.current(list(MODES).index(self.mode))
            self.status('单独零件视角只适用于该零件。混选时可用右侧、左侧、俯视、后顶等装配视角。',True)
            return
        if value in ('band','front') and not any(k[0]=='H' for k in self.selected):
            self.mapmenu.current(list(MODES).index(self.mode))
            self.status('环绕取图用于主壳侧面。帽檐请使用自动沿曲面或帽檐视角。',True)
            return
        self.mode=value;self.mapmenu.current(list(MODES).index(value))
        self.layout=None;self.board=None;self.board_key=None;self.live=None
        if self.original is not None:self.dirty=True
        if value in VIEWS:
            self.angle(value)
            self.status('取图方向已固定为'+VIEWS[value]+'。切换模型预览角度不会改变图案。')
        else:self.status('画布按实际片位排列，片间露出的部分保持留空。')
        self.schedule()

    def from_view(self):
        self.change_mode(mode=self.key)

    def set_source(self,im,edit=True,name=''):
        if im.mode!='RGBA':im=im.convert('RGBA')
        self.original=im;self.quick=miniature(im,2300)
        self.source_name=name;self.hit=None;self.live=None
        self.z=1.;self.dx=self.dy=.5;self.pose=Pose()
        self.dirty=edit;self.controls();self.schedule()

    def choose(self):
        if self.lock:return
        p=filedialog.askopenfilename(parent=self.root,title='选择多片共用的原图' if self.multi else '选择 '+self.k+' 图片',
            filetypes=[('常用图片','*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff'),('全部文件','*.*')])
        if not p:return
        try:im=load(p)
        except Exception as e:messagebox.showerror('无法打开图片',str(e),parent=self.root);return
        if not self.guard():return
        self.set_source(im,True,Path(p).name)
        self.status('整组选片共用这张图。拖动调整位置，滚轮缩放，Shift 加滚轮微调角度。' if self.multi else '拖动调整位置，滚轮缩放。保存时会备份原图。')

    def example(self):
        if self.lock or not self.guard():return
        if len(self.selected)<2:
            self.group='H'
            self.mode='auto';self.mapmenu.current(0)
            self.set_selection({'H08R','H09R','H10R','H11R'},'H08R')
            self.angle('R')
        self.set_source(load(P/'连图示例.png'),True,'连图示例.png')
        self.status('已试放示例。放大右侧模型检查弧线和分片接缝。点击保存后才会写入贴图。')

    def to_plan(self):
        if self.lock or not self.selected or self.original is None:return
        path=filedialog.asksaveasfilename(title='保存连图方案（含原图与取景参数）',parent=self.root,
                    initialdir=str(ROOT),initialfile='多片连图_'+self.ensure_layout().keys[0]+'.zip',
                    defaultextension='.zip',filetypes=[('连图方案','*.zip')])
        if not path:return
        try:
            batch.recipe(path,self.ensure_layout(),self.original,self.pose,self.key)
            self.status('方案已存，包含原图和取景参数。需要应用到贴片时请保存所选。')
        except Exception as exc:messagebox.showerror('保存方案失败',str(exc),parent=self.root)

    def from_plan(self):
        if self.lock:return
        path=filedialog.askopenfilename(title='打开连图方案',parent=self.root,initialdir=str(ROOT),filetypes=[('连图方案','*.zip')])
        if not path:return
        try:keys,mode,img,pose,angle=batch.reopen(path)
        except Exception as exc:messagebox.showerror('打开方案失败','此处只读取“存方案”生成的 ZIP。\n'+str(exc),parent=self.root);return
        if not self.guard():return
        self.group=keys[0][0];self.anchor=keys[0]
        self.mode=mode;self.mapmenu.current(list(MODES).index(mode))
        self.set_selection(keys,keys[0])
        if img is None:
            self.original=self.quick=None;self.source_name='';self.dirty=False
            self.status('已还原模板对应的选片和取图方式。请载入画好的整张图，默认居中铺满。')
        else:
            self.set_source(img,True,Path(path).name)
            self.status('已还原选择、原图和取景参数。点击保存后应用到贴片。')
        self.pose=pose;self.angle(angle);self.controls()

    def fit_toggle(self):
        if self.lock or self.original is None:return
        self.pose=replace(self.pose,contain=not self.pose.contain,zoom=1.,x=.5,y=.5)
        self.dirty=True;self.controls();self.schedule()
        self.status('完整图模式允许透明留白，贴片之间的空隙仍会裁掉相应图案。' if self.pose.contain else '等比铺满整个选择及出血范围。')

    def spin(self,degrees):
        if self.lock or not self.multi or self.original is None:return 'break'
        self.pose=replace(self.pose,degrees=(self.pose.degrees+degrees+180)%360-180)
        self.dirty=True;self.schedule()
        return 'break'

    def rotate(self):
        if self.lock or self.original is None:return
        if self.multi:self.spin(90)
        else:self.set_source(self.original.transpose(Image.Transpose.ROTATE_270),True,self.source_name)

    def flip(self):
        if self.lock or self.original is None:return
        if self.multi:
            self.pose=replace(self.pose,mirror=not self.pose.mirror)
            self.dirty=True;self.schedule()
        else:self.set_source(ImageOps.mirror(self.original),True,self.source_name)

    def reset(self):
        if self.lock or self.original is None:return
        self.pose=Pose();self.z=1.;self.dx=self.dy=.5;self.dirty=True;self.controls();self.schedule()

    def zoom(self,factor):
        if self.lock or self.original is None:return
        if self.multi:
            self.pose=replace(self.pose,zoom=min(12.,max(.25 if self.pose.contain else 1.,self.pose.zoom*factor)))
        else:self.z=min(8,max(1,self.z*factor))
        self.dirty=True;self.schedule()

    def press(self,e):
        if self.lock or self.original is None:return
        self.hit=(e.x,e.y,self.dx,self.dy,self.pose)

    def drag(self,e):
        if self.lock or self.hit is None or not hasattr(self,'fit'):return
        x,y,ox,oy,initial=self.hit
        w,h=self.fit
        if self.multi:
            if self.layout is None:return
            t=Place(self.layout,self.original.size,initial)
            dx,dy=t.drag(np.array([e.x-x,e.y-y])*self.layout.size/self.fit)
            self.pose=replace(initial,x=float(dx),y=float(dy))
        else:
            u,v=self.quick.size;s=max(w/u,h/v)*self.z
            self.dx=min(1,max(0,ox-(e.x-x)/max(1,u*s-w))) if u*s>w+1 else .5
            self.dy=min(1,max(0,oy-(e.y-y)/max(1,v*s-h))) if v*s>h+1 else .5
        self.dirty=True;self.schedule()

    def ensure_layout(self):
        if self.multi and self.selected and self.layout is None:
            self.layout=Layout(self.selected,self.mode)
        return self.layout

    def schedule(self,e=None):
        if self.pending is None:self.pending=self.root.after(25,self.draw)

    def draw(self):
        self.pending=None
        try:self.paint()
        except Exception as exc:
            import traceback
            traceback.print_exc()
            self.status('预览未完成，请检查工具与贴图文件。'+str(exc),True)

    def paint(self):
        cw=max(48,self.art.winfo_width());ch=max(48,self.art.winfo_height())
        w2=max(40,self.cam.winfo_width());h2=max(40,self.cam.winfo_height())
        area=(cw-24,ch-20)
        self.art.delete('all')
        self.zoomlabel.config(text=str(round(100*(self.pose.zoom if self.multi else self.z)))+'%')
        layer=None;place=None;bmp=None
        if not self.multi:
            if self.original is None:return
            m=pieces[self.k];w,h=m['px']
            fac=min(area[0]/w,area[1]/h)
            self.fit=(max(3,round(w*fac)),max(3,round(h*fac)))
            layer=crop(self.quick,tuple(2*j for j in self.fit),self.z,self.dx,self.dy)
            bmp=single_board(self.k,layer,self.guide.get(),self.fit)
            self.meta.config(text='原尺寸输出   ·   600 dpi   ·   四周含 2 mm 出血')
        else:
            self.turnval.config(text=f'{self.pose.degrees:g}°')
            if self.selected:
                layout=self.ensure_layout()
                key=(area,self.guide.get(),self.labels.get())
                if self.board is None or self.board_key!=key:
                    self.board=Board(layout,area,self.guide.get(),self.labels.get());self.board_key=key
                self.fit=self.board.size
                if self.original is not None:
                    place=Place(layout,self.original.size,self.pose)
                    pp=25.4/place.scale
                    desc='完整图' if self.pose.contain else '等比铺满'
                    self.meta.config(text=f'{desc}   ·   原图 {self.original.width} × {self.original.height} px   ·   约 {pp:.0f} ppi')
                else:self.meta.config(text='彩色区域为已选片。选择一张原图后统一取景。')
                bmp=self.board.draw(self.quick,place)
                hint=layout.notes[0] if layout.notes else '图案按相邻位置衔接，浅色间隙不印在成品上。'
                self.board_note.config(text=hint)
            else:
                self.art.create_text(cw/2,ch/2,text='在左栏或模型上点击贴片\n选中后将在这里显示连图区域',justify='center',
                                     font=(FAMILY,11),fill=SUB)
                self.meta.config(text='已清空选择。' if self.original is None else '原图已保留。')
                self.board_note.config(text='先选择贴片，再调整整体取景。')
        if bmp is not None:
            self.pic=ImageTk.PhotoImage(bmp)
            self.art.create_image(cw//2,ch//2,image=self.pic)
        if self.live is None:
            self.live=Live(self.key,self.selected if self.multi else [self.k],self.layout if place is not None else None,
                           show=self.multi and (self.marker.get() or self.original is None))
        if self.multi and (self.live.layout is None)!=(place is None):
            self.live=Live(self.key,self.selected,self.layout if place is not None else None,self.marker.get() or self.original is None)
        shot=self.live.draw(self.quick,place,(self.k,layer) if layer is not None else None)
        w,h,f,o=self.camera_info()
        # 从原预览只裁当前可见窗口，放大查看接缝时不会申请整张巨幅画布
        a=np.maximum(0,np.rint(o)).astype(int)
        z=np.minimum([w,h],np.rint(o+f)).astype(int)
        box=np.concatenate([np.clip(-o/f,0,1)*shot.size,np.clip(([w,h]-o)/f,0,1)*shot.size])
        scaled=shot.resize(tuple(np.maximum(z-a,1)),Image.Resampling.LANCZOS,box=tuple(box))
        self.pic2=ImageTk.PhotoImage(scaled)
        self.cam.delete('all');self.cam.create_image(int(a[0]),int(a[1]),image=self.pic2,anchor='nw')
        if self.multi and self.selected and not self.live.visible:
            self.cam.create_text(w2*.5,16,text='当前视角看不到已选片，请切换视角',fill=RED,font=(FAMILY,9))

    def after_save(self,restore=False):
        self.dirty=False;loadsmall.cache_clear();self.live=None
        if restore and self.multi:
            self.original=None;self.quick=None;self.pose=Pose();self.source_name=''
        if not self.multi:
            self.set_source(load(texture(self.k)),False,self.k+'.png')
        self.controls();self.schedule()

    def save(self):
        if self.lock:return False
        if not self.dirty:return True
        try:
            if self.multi:
                if not self.selected or self.original is None:return False
                self.root.configure(cursor='watch');self.root.update_idletasks()
                batch.save_group(self.ensure_layout(),self.original,self.pose)
                msg='已保存 '+str(len(self.selected))+' 片。'
            else:
                im=crop(self.original,pieces[self.k]['px'],self.z,self.dx,self.dy,True)
                store_image(self.k,im);msg='已保存 '+self.k+'。'
            self.after_save();self.status(msg+'上一版已备份。需要印刷时请重新出图。')
            return True
        except Exception as exc:
            messagebox.showerror('保存失败',str(exc),parent=self.root);return False
        finally:self.root.configure(cursor='')

    def save_click(self):
        if self.lock:return
        if not self.multi:return self.save()
        if not self.dirty:
            self.status('当前贴图没有新的改动。需要印刷时可直接生成全部文件。');return
        self.begin()

    def mirror_other(self):
        if self.lock:return
        if self.multi:
            if any(opposite(k) in self.selected for k in self.selected):
                self.status('请仅选一侧做镜像。已选左右两片时，可直接保存所选。',True);return
            if not self.selected:return
            self.begin(mirror=True)
        else:
            try:
                if self.dirty:
                    im=crop(self.original,pieces[self.k]['px'],self.z,self.dx,self.dy,True)
                    batch.save_batch([self.k,opposite(self.k)],lambda k,stage:im if k==self.k else ImageOps.mirror(im),'单片换图并镜像')
                else:batch.duplicate([self.k])
                self.after_save()
                self.status('已把 '+self.k+' 镜像到 '+opposite(self.k)+'，上版已备份。')
            except Exception as exc:messagebox.showerror('镜像失败',str(exc),parent=self.root)

    def undo(self):
        if self.lock:return
        folder,record=batch.latest()
        if not record:
            self.status('没有新版保存记录。旧版备份仍可在“换图备份”里找到。');return
        msg='恢复上次保存前的 '+str(len(record['片号']))+' 片吗？\n'+'、'.join(record['片号'])
        if self.dirty:msg+='\n当前未保存的取景将会放弃。'
        if not messagebox.askyesno('恢复一整批贴图',msg,parent=self.root):return
        self.begin(restore=(folder,record))

    def run(self):
        if self.lock:return
        if not self.multi and not self.save():return
        self.begin(emit=True)

    def independent(self,template=False):
        if self.lock or not self.multi or not self.selected:return
        try:layout=self.ensure_layout()
        except Exception as e:self.status('无法准备取图。'+str(e),True);return
        im=self.original;pose=self.pose;angle=self.key
        self.lock=True;self.controls()
        self.status('正在准备独立文件，工程贴图保持不变。')
        def update(s):self.jobs.put(('msg',s))
        def task():
            try:
                if template:
                    folder=subset.template(layout,angle,update)
                    note='已导出公共画布参考层。请按目录内的说明绘图和回填。'
                else:
                    folder=subset.selected(layout,im,pose,update)
                    note='已单独导出 '+str(len(layout.keys))+' 片。工程贴图与整套文件保持不变。'
                self.jobs.put(('done',(note,False,False,folder)))
            except Exception as exc:self.jobs.put(('fail',(str(exc),False,False,False)))
        threading.Thread(target=task,daemon=True).start()

    def begin(self,emit=False,mirror=False,restore=None):
        if self.lock:return
        active=self.multi and self.dirty and not restore
        if active and (not self.selected or self.original is None):
            self.status('请先勾选要应用图片的贴片。',True);return
        try:layout=self.ensure_layout() if active else None
        except Exception as e:self.status('无法准备取图。'+str(e),True);return
        keys=tuple(k for k in pieces if k in self.selected)
        pose=self.pose;im=self.original
        self.lock=True;self.controls();self.status('正在准备图像…')
        def update(s):self.jobs.put(('msg',s))
        def task():
            changed=False
            try:
                if restore:
                    batch.restore(*restore,update=update);changed=True
                    msg='已恢复上次保存前的贴图，重新出图后可同步到印刷稿。'
                elif active:
                    batch.save_group(layout,im,pose,mirror,update);changed=True
                    msg='已保存 '+str(len(keys)*(2 if mirror else 1))+' 片并整组备份。可继续调整，或生成全部文件。'
                elif mirror:
                    batch.duplicate(keys,update);changed=True
                    msg='已将选中片的现有贴图镜像到另一侧，旧图已备份。'
                else:msg='贴图没有新改动。'
                if emit:
                    export.run(update)
                    msg='平面文件和离线预览已更新。重新打开网页或在 Blender 中刷新贴图。'
                self.jobs.put(('done',(msg,changed,bool(restore),emit)))
            except Exception as exc:
                msg=('贴图已保存，但出图未完成。' if changed else '')+str(exc)
                self.jobs.put(('fail',(msg,changed,bool(restore),False)))
        threading.Thread(target=task,daemon=True).start()

    def poll(self):
        while not self.jobs.empty():
            action,data=self.jobs.get()
            if action=='msg':self.status(data);continue
            msg,changed,restore,emit=data
            self.lock=False
            if changed:self.after_save(restore)
            self.controls();self.status(msg,action=='fail')
            if action=='fail':messagebox.showerror('处理未完成',msg,parent=self.root)
            elif emit:self.open(emit if isinstance(emit,Path) else ROOT/'平面出图')
        self.root.after(100,self.poll)

if __name__=='__main__':
    root=tk.Tk()
    try:
        obj=Studio(root)
        if '--multi' in sys.argv or '--example' in sys.argv:
            obj.set_multi(True)
            obj.selectset('-')
            obj.status('在片号列表或右侧模型上点选多片，选择一张图。也可点击「试用示例」。')
        if '--example' in sys.argv:obj.example()
        root.mainloop()
    except Exception as e:
        messagebox.showerror('工作台启动失败',str(e))
        raise
