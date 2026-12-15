"""拼图拆层：本机矩形换图位、透明扣除与 PNG 图层导出。"""
import queue
import shutil
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageChops, ImageFilter, ImageTk

import app_service as service


BG = '#f4f4ef'
PANEL = '#fbfbf8'
INK = '#20271f'
SECONDARY = '#4e5549'
GOOD = '#1b623f'
PREVIEW = '#232925'
HIGHLIGHT = '#5ee298'
STICKER_INK = '#ffce8d'
FONT = ('Microsoft YaHei UI', 10)
FILES = [('图片', '*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff'), ('所有文件', '*.*')]
TABS = {'原图 / 框选':'original', '透明底图':'background', '白槽预览':'template', '照片蒙版':'mask'}


def to_pixels(x,y,rect,size):
    """Invert displayed preview coordinates into the full-resolution half-open grid."""
    a,b,w,h=rect
    return (max(0,min(size[0],round((x-a)*size[0]/w))),
            max(0,min(size[1],round((y-b)*size[1]/h))))


class Application:
    def __init__(self,window):
        self.window=window
        window.title('拼个宇宙 · 图片拆层')
        window.configure(bg=BG)
        window.geometry(f'1180x{min(790,window.winfo_screenheight()-55)}')
        window.minsize(800,640)
        window.protocol('WM_DELETE_WINDOW',self.close)
        self.tmp=tempfile.TemporaryDirectory(prefix='scrapbook-peel-')
        self.work=Path(self.tmp.name)
        self.events=queue.Queue()
        self.serial=0
        self.image=self.path=self.result=self.doc=None
        self.output_images={}
        self.boxes=[]
        self.stickers=[]
        self.history=[]
        self.sticker_overlay=None
        self.trace_on=False
        self.trace=[]
        self.pressed=self.active=None
        self.photo=self.draw_timer=None
        self.fit=(0,0,1,1)
        self.busy=False
        self.status=tk.StringVar(value='就绪 · 本地处理，原图不会上传')
        self.info=tk.StringVar(value='打开一张图片开始')
        self.view=tk.StringVar(value='原图 / 框选')
        self.setup()
        self.window.after(80,self.drain)

    def setup(self):
        theme=ttk.Style(self.window)
        theme.theme_use('clam')
        theme.configure('.',font=FONT)
        theme.configure('Peel.TButton',padding=(9,6),background='#ecefe8',foreground=INK,borderwidth=0)
        theme.map('Peel.TButton',background=[('disabled','#f0f0ea'),('active','#dce9da')])
        theme.configure('Go.TButton',padding=(12,7),background=GOOD,foreground='white',borderwidth=0)
        theme.map('Go.TButton',background=[('disabled','#e1e6de'),('active','#2b8056')],
                  foreground=[('disabled','#737d71')])
        theme.configure('TCombobox',padding=5)
        banner=tk.Frame(self.window,bg=BG,padx=22,pady=10)
        banner.pack(fill='x')
        tk.Label(banner,text='拼个宇宙  /  本地拆层',font=(FONT[0],19,'bold'),bg=BG,fg=INK,anchor='w').pack(side='left')
        tk.Label(banner,text='OFFLINE  ·  PNG 图层 / ORA',font=(FONT[0],10),bg=BG,fg=GOOD).pack(side='right')
        stage=tk.Frame(self.window,bg=BG,padx=21,pady=4)
        stage.pack(fill='both',expand=True)
        rail=tk.Frame(stage,bg=PANEL,padx=14,pady=12,width=226)
        rail.pack(side='left',fill='y')
        pane=tk.Frame(stage,bg=PREVIEW)
        pane.pack(side='left',fill='both',expand=True,padx=(14,0))
        self.canvas=tk.Canvas(pane,bg=PREVIEW,bd=0,highlightthickness=0,cursor='crosshair')
        self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Configure>',lambda _: self.schedule_draw())
        self.canvas.bind('<ButtonPress-1>',self.start_rect)
        self.canvas.bind('<B1-Motion>',self.drag_rect)
        self.canvas.bind('<ButtonRelease-1>',self.end_rect)
        self.canvas.bind('<Button-3>',self.remove_rect)
        self.canvas.bind('<Button-2>',self.remove_rect)
        tabs=tk.Frame(pane,bg='#303832')
        tabs.pack(fill='x',side='bottom')
        self.tab_buttons={}
        for text in TABS:
            b=ttk.Radiobutton(tabs,text=text,variable=self.view,value=text,command=self.draw)
            b.pack(side='left',padx=7,pady=6)
            self.tab_buttons[text]=b
        def label(s,muted=False):
            tk.Label(rail,text=s,bg=PANEL,fg=SECONDARY if muted else INK,
                     font=(FONT[0],9) if muted else (FONT[0],11,'bold'),anchor='w',
                     justify='left',wraplength=186).pack(fill='x',pady=(8,4))
        def button(text,cmd,accent=False):
            b=ttk.Button(rail,text=text,command=cmd,style='Go.TButton' if accent else 'Peel.TButton')
            b.pack(fill='x',pady=3)
            return b
        label('1   选择图片')
        self.open_btn=button('打开图片…',self.open_dialog)
        label('2   照片和贴纸')
        self.detect_btn=button('找整张照片',self.auto)
        self.sticker_btn=button('找贴纸轮廓',self.auto_stickers)
        self.trace_btn=button('手绘贴纸轮廓',self.toggle_trace)
        self.undo_btn=button('撤销',self.undo)
        self.clear_btn=button('清空选区',self.clear)
        label('左键拖框补照片；右键点框或轮廓删除。',True)
        label('3   预览并保存')
        self.run_btn=button('生成预览',self.generate,True)
        self.export_btn=button('导出 PNG 图层包…',self.export_zip)
        self.ora_btn=button('导出可编辑 .ora…',self.export_ora)
        self.background_btn=button('仅保存透明底图…',self.export_background)
        self.bar=ttk.Progressbar(rail,mode='indeterminate',length=180)
        self.bar.pack(fill='x',pady=(12,4))
        tk.Label(rail,textvariable=self.info,bg=PANEL,fg=SECONDARY,font=(FONT[0],9),wraplength=189,
                 justify='left',anchor='w').pack(fill='x',pady=(4,6))
        tk.Label(self.window,textvariable=self.status,bg=BG,fg=SECONDARY,font=(FONT[0],9),
                 anchor='w',padx=22,pady=8).pack(fill='x')
        self.window.bind('<Control-o>',lambda _:self.open_dialog())
        self.window.bind('<Control-z>',lambda _:self.undo())
        self.refresh()

    def refresh(self):
        current=self.image is not None
        has_parts=bool(self.boxes or self.stickers)
        for btn,on in [(self.open_btn,True),(self.detect_btn,current),(self.sticker_btn,current),(self.trace_btn,current),
                       (self.undo_btn,current and bool(self.history)),
                       (self.clear_btn,current and has_parts),
                       (self.run_btn,current and has_parts),
                       (self.export_btn,self.result is not None),
                       (self.ora_btn,self.result is not None),(self.background_btn,self.result is not None)]:
            btn.configure(state=('normal' if on and not self.busy else 'disabled'))
        for text,button in self.tab_buttons.items():
            button.configure(state='normal' if text=='原图 / 框选' or self.result else 'disabled')

    def async_job(self,command,done,status):
        if self.busy:return
        self.busy=True
        self.status.set(status)
        self.bar.start(14)
        self.refresh()
        def work():
            try:
                self.events.put((done,command(),None))
            except Exception as error:
                text=str(error) or '程序检查未通过。请确认选择了正确样图，或切换为通用框选。'
                self.events.put((done,None,text))
        threading.Thread(target=work,daemon=True).start()

    def drain(self):
        try:
            done,value,error=self.events.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy=False
            self.bar.stop()
            self.refresh()
            if error:
                self.status.set('处理未完成 · 请检查提示')
                messagebox.showerror('处理未完成',error,parent=self.window)
            else:
                done(value)
        self.window.after(80,self.drain)

    def discard_result(self):
        # Saving always points to current state; stale previews cannot be exported.
        if self.result:
            shutil.rmtree(self.result,ignore_errors=True)
        self.result=self.doc=None
        self.output_images.clear()
        self.view.set('原图 / 框选')
        self.refresh()

    def open_dialog(self):
        if self.busy:return
        path=filedialog.askopenfilename(title='选择拼贴图',filetypes=FILES,parent=self.window)
        if path:self.open_image(path)

    def open_image(self,path):
        def loaded(data):
            self.path=Path(path)
            self.image=data
            self.boxes.clear()
            self.stickers.clear()
            self.history.clear()
            self.trace_on=False
            self.trace_btn.configure(text='手绘贴纸轮廓')
            self.discard_result()
            self.status.set('可先找整张照片和贴纸轮廓，再手动核对。')
            self.describe()
            self.draw()
        self.async_job(lambda:service.read_display(path),loaded,'正在读取图片…')

    def describe(self):
        if not self.image:return
        if self.doc:
            self.info.set(f"{self.image.width} × {self.image.height} px\n{len(self.doc['slots'])} 个照片槽 · {len(self.doc['layers'])} 个图层")
        else:
            self.info.set(f'{self.image.width} × {self.image.height} px\n{len(self.boxes)} 个照片位 · {len(self.stickers)} 个贴纸')

    def schedule_draw(self):
        if self.draw_timer is not None:self.window.after_cancel(self.draw_timer)
        self.draw_timer=self.window.after(28,self.draw)

    def draw(self):
        if self.draw_timer is not None:
            self.window.after_cancel(self.draw_timer)
            self.draw_timer=None
        self.canvas.delete('all')
        a,b=max(1,self.canvas.winfo_width()),max(1,self.canvas.winfo_height())
        kind=TABS[self.view.get()]
        im=self.image if kind=='original' else self.output_images.get(kind)
        if not im:
            self.canvas.create_text(a//2,b//2,text='打开一张拼贴图，开始拆层',fill='#d4ddcf',font=(FONT[0],14))
            return
        scale=max(.01,min((a-14)/im.width,(b-14)/im.height,1.0))
        w,h=max(1,round(im.width*scale)),max(1,round(im.height*scale))
        x,y=(a-w)//2,(b-h)//2
        self.fit=x,y,w,h
        rendered=im.resize((w,h),Image.Resampling.LANCZOS)
        if kind=='background' and 'A' in rendered.getbands():
            from PIL import ImageDraw
            board=Image.new('RGBA',(w,h),'#bfc6be')
            checker=ImageDraw.Draw(board)
            for yy in range(0,h,12):
                for xx in range((yy//12)%2*12,w,24):
                    checker.rectangle((xx,yy,xx+11,yy+11),fill='#e3e7e1')
            board.alpha_composite(rendered)
            rendered=board
        self.photo=ImageTk.PhotoImage(rendered)
        self.canvas.create_image(x,y,image=self.photo,anchor='nw')
        if self.editable():
            self.draw_boxes()

    def draw_boxes(self):
        self.canvas.delete('boxes')
        x,y,w,h=self.fit
        sx,sy=w/self.image.width,h/self.image.height
        for i,(a,b,c,d) in enumerate(self.boxes,1):
            x0,y0,x1,y1=x+a*sx,y+b*sy,x+c*sx,y+d*sy
            self.canvas.create_rectangle(x0,y0,x1,y1,outline=HIGHLIGHT,width=2,tags='boxes')
            self.canvas.create_rectangle(x0,y0,x0+23,y0+19,fill=GOOD,outline='',tags='boxes')
            self.canvas.create_text(x0+11,y0+9,text=i,fill='white',font=(FONT[0],9),tags='boxes')
        if self.stickers:
            overlay=Image.new('RGBA',(w,h))
            labels=[]
            for i,row in enumerate(self.stickers,1):
                bx,by,bw,bh=row['bbox']
                mask=Image.fromarray(row['alpha']).resize((max(1,round(bw*sx)),max(1,round(bh*sy))),Image.Resampling.BILINEAR)
                mask=mask.point(lambda a:255 if a>=28 else 0)
                pad=Image.new('L',(mask.width+4,mask.height+4))
                pad.paste(mask,(2,2))
                edge=ImageChops.subtract(pad.filter(ImageFilter.MaxFilter(3)),pad.filter(ImageFilter.MinFilter(3)))
                tint=Image.new('RGBA',edge.size,STICKER_INK)
                tint.putalpha(edge)
                overlay.alpha_composite(tint,(round(bx*sx)-2,round(by*sy)-2))
                labels.append((x+(bx+bw/2)*sx,max(y+10,y+by*sy-11),i))
            self.sticker_overlay=ImageTk.PhotoImage(overlay)
            self.canvas.create_image(x,y,image=self.sticker_overlay,anchor='nw',tags='boxes')
            for cx,cy,i in labels:
                self.canvas.create_text(cx+1,cy+1,text=str(i),fill='#2a1812',font=(FONT[0],11,'bold'),tags='boxes')
                self.canvas.create_text(cx,cy,text=str(i),fill=STICKER_INK,font=(FONT[0],11,'bold'),tags='boxes')

    def editable(self):
        return self.image is not None and self.view.get()=='原图 / 框选'

    def point(self,evt):
        return to_pixels(evt.x,evt.y,self.fit,self.image.size)

    def start_rect(self,evt):
        x,y,w,h=self.fit
        if not self.editable() or self.busy or not(x<=evt.x<=x+w and y<=evt.y<=y+h):return
        self.pressed=self.point(evt)
        if self.trace_on:
            self.trace=[self.pressed]
            self.active=self.canvas.create_line(evt.x,evt.y,evt.x+1,evt.y,fill=STICKER_INK,width=2)
        else:
            self.active=self.canvas.create_rectangle(evt.x,evt.y,evt.x,evt.y,outline=HIGHLIGHT,width=2,dash=(4,2))

    def drag_rect(self,evt):
        if self.active is None:return
        x,y,w,h=self.fit
        a,b=self.pressed
        if self.trace_on:
            pt=self.point(evt)
            if self.trace[-1]!=pt and len(self.trace)<3000:
                self.trace.append(pt)
                screen=[v for px,py in self.trace for v in
                        (x+w*px/self.image.width,y+h*py/self.image.height)]
                if len(screen)>=4:self.canvas.coords(self.active,*screen)
            return
        self.canvas.coords(self.active,x+w*a/self.image.width,y+h*b/self.image.height,
                           min(x+w,max(x,evt.x)),min(y+h,max(y,evt.y)))

    def end_rect(self,evt):
        if self.active is None:return
        self.canvas.delete(self.active)
        self.active=None
        if self.trace_on:
            from PIL import ImageDraw
            import numpy as np
            self.pressed=None
            pts=self.trace+[self.point(evt)]
            self.trace=[]
            if len(set(pts))<4 or len(self.stickers)>=32:return
            xs,ys=zip(*pts)
            x,y=min(xs),min(ys)
            r,b=min(self.image.width,max(xs)+1),min(self.image.height,max(ys)+1)
            if min(r-x,b-y)<4:return
            cut=Image.new('L',(r-x,b-y))
            ImageDraw.Draw(cut).polygon([(a-x,b-y) for a,b in pts],fill=255)
            if not cut.getbbox():return
            self.remember()
            self.stickers.append({'bbox':[x,y,r-x,b-y],'alpha':np.array(cut),'name':'手绘贴纸','confirmed':True})
            self.boxes_changed()
            return
        a,b=self.pressed
        c,d=self.point(evt)
        box=(min(a,c),min(b,d),max(a,c),max(b,d))
        self.pressed=None
        if box[2]-box[0]<4 or box[3]-box[1]<4:return
        if len(self.boxes)>=64 or box in self.boxes:
            self.status.set('照片框最多 64 个，不能重复同一个框。')
            self.window.bell()
            return
        self.remember()
        self.boxes.append(box)
        self.boxes_changed()

    def remember(self):
        self.history=(self.history+[(list(self.boxes),list(self.stickers))])[-15:]

    def remove_rect(self,evt):
        if not self.editable() or self.busy:return
        x,y=self.point(evt)
        sx=self.fit[2]/self.image.width
        sy=self.fit[3]/self.image.height
        for i in range(len(self.stickers)-1,-1,-1):
            row=self.stickers[i]
            bx,by,bw,bh=row['bbox']
            hit=(bx<=x<bx+bw and by<=y<by+bh and row['alpha'][y-by,x-bx]>=28)
            number=(abs((x-bx-bw/2)*sx)<=9 and abs(y*sy-max(10,by*sy-11))<=9)
            if hit or number:
                self.remember()
                del self.stickers[i]
                self.boxes_changed()
                return
        for i in range(len(self.boxes)-1,-1,-1):
            a,b,c,d=self.boxes[i]
            if a<=x<c and b<=y<d:
                self.remember()
                del self.boxes[i]
                self.boxes_changed()
                return

    def boxes_changed(self):
        self.discard_result()
        self.describe()
        self.draw_boxes()
        self.status.set(f'{len(self.boxes)} 个照片位 · {len(self.stickers)} 个贴纸 · 生成前核对')

    def undo(self):
        if self.busy or not self.history:return
        self.boxes,self.stickers=self.history.pop()
        self.boxes_changed()
        self.draw()

    def clear(self):
        if self.busy or not(self.boxes or self.stickers):return
        self.remember()
        self.boxes.clear()
        self.stickers.clear()
        self.boxes_changed()
        self.draw()

    def auto(self):
        if self.busy or self.image is None:return
        if self.boxes and not messagebox.askyesno('替换框选？','会替换当前的照片框，不影响贴纸轮廓。',parent=self.window):
            return
        def received(boxes):
            if not boxes:
                self.status.set('没找到足够可靠的整张照片。请手动拖框。')
                return
            self.remember()
            self.boxes=list(boxes)
            self.boxes_changed()
            self.draw()
            self.status.set(f'{len(boxes)} 个整张照片候选 · 请核对大小和重叠位置。')
        self.async_job(lambda:service.propose(self.image),received,'正在检查完整照片边界…')

    def auto_stickers(self):
        if self.busy or self.image is None:return
        def received(rows):
            self.remember()
            manual=[p for p in self.stickers if p.get('confirmed')]
            rows=list(rows)[:32-len(manual)]
            self.stickers=manual+rows
            self.boxes_changed()
            self.draw()
            self.status.set(f'{len(rows)} 个贴纸轮廓候选 · 保留 {len(manual)} 个手绘选区。右键删除误选。')
        self.async_job(lambda:service.stickers(self.image,list(self.boxes)),received,'正在提取贴纸轮廓…')

    def toggle_trace(self):
        if self.busy or not self.image:return
        self.trace_on=not self.trace_on
        self.view.set('原图 / 框选')
        self.trace_btn.configure(text='返回照片框选' if self.trace_on else '手绘贴纸轮廓')
        self.draw()
        self.status.set('按住左键顺着贴纸描一圈，松开闭合。适合补选实色贴纸。' if self.trace_on else '照片框选模式 · 左键拖动。')

    def generate(self):
        if self.busy or self.image is None:return
        self.serial+=1
        dest=self.work/f'result-{self.serial}'
        boxes=self.boxes.copy()
        stickers=self.stickers.copy()
        pending=sum(not item.get('confirmed',False) for item in stickers)
        if pending:
            decision=messagebox.askyesnocancel(
                '确认贴纸候选',
                f'{pending} 个自动贴纸候选。确定轮廓不包含照片片段或误选文字？\n\n'
                '是：导出候选。否：只导出手绘贴纸和照片位。取消：回去用右键删除误选。',
                parent=self.window)
            if decision is None:return
            if not decision:
                stickers=[item for item in stickers if item.get('confirmed',False)]
        if not boxes and not stickers:
            self.status.set('没有确认的可导出选区。')
            return
        image=self.image
        def run():
            from manual_core import extract
            result=extract(image,dest,boxes,stickers=stickers,allow_overlap=True)
            previews={}
            for kind in ('background','template','mask'):
                with Image.open(dest/(kind+'.png')) as im:
                    previews[kind]=im.copy()
            return result,previews
        def ready(data):
            if self.result:
                shutil.rmtree(self.result,ignore_errors=True)
            self.doc,self.output_images=data
            self.result=dest
            self.view.set('白槽预览')
            self.refresh()
            self.describe()
            self.draw()
            self.status.set('完成 · 切换「透明底图」检查照片边缘；确认后再导出。')
        self.async_job(run,ready,'正在分离贴纸并生成可替换照片位…')

    def save(self,title,ext,write):
        if self.busy or not self.result:return
        name=filedialog.asksaveasfilename(title=title,defaultextension=ext,
                  initialfile='可编辑模板'+ext,filetypes=[(ext[1:].upper(),'*'+ext)],parent=self.window)
        if not name:return
        target=Path(name).resolve()
        if target==self.path.resolve():
            messagebox.showerror('请选择新路径','不能覆盖原始输入。',parent=self.window)
            return
        self.async_job(lambda:write(self.result,target),
                       lambda _:self.status.set(f'已保存 · {target}'),'正在保存导出文件…')

    def export_zip(self):
        self.save('导出 PNG 图层包','.zip',service.save_zip)

    def export_ora(self):
        self.save('导出 OpenRaster 图层','.ora',service.save_ora)

    def export_background(self):
        self.save('保存原尺寸透明底图','.png',service.save_background)

    def close(self):
        if self.busy:
            self.status.set('这一步还在处理；完成后再退出。')
            return
        self.tmp.cleanup()
        self.window.destroy()


if __name__=='__main__':
    root=tk.Tk()
    Application(root)
    root.mainloop()
