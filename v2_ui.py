"""Universal Converter V2 desktop application."""
from converter_core import *
import converter_core as core
import engines as e
import json, sys, importlib.util
APP='Universal Converter 2.0'
core.APP=APP

class BatchTab(MediaTab):
    """Reuse V1 file picker, queue, cancellation and progress UI."""
    def __init__(self,parent,kind):
        super().__init__(parent,kind)
        self.ext.set(e.FORMATS[kind][0]); self.source_encoding=tk.StringVar(value='utf-8'); self.maxdim=tk.IntVar(value=0); self.encoder=tk.StringVar(value='CPU (recommended)'); self.fallback=tk.BooleanVar(value=True)
        out=next(w for w in self.winfo_children() if isinstance(w,ttk.LabelFrame) and 'Output' in w.cget('text'))
        opts=out.grid_slaves(row=1)[0]
        for w in opts.winfo_children():
            if isinstance(w,ttk.Combobox): w.configure(values=e.FORMATS[kind],state='readonly',width=14)
            if kind not in {'Audio','Image compression','Video compression'} and (isinstance(w,ttk.Spinbox) or isinstance(w,ttk.Label) and w.cget('text')=='Quality:'): w.destroy()
        opts2=out.grid_slaves(row=2)[0]
        for w in opts2.winfo_children(): w.destroy()
        hints={'Audio':'Extract audio from video or convert the first audio stream. Quality sets lossy bitrate.','Documents':'LibreOffice / Pandoc / pypdf. Only compatible document pairs; PDF input → TXT (no OCR).','3D models':'GLB preserves supported scene data; other exports flatten meshes. OBJ omits texture sidecars.','Archives':'ZIP/TAR and single-file GZ/BZ2/XZ. Rejects unsafe paths, links and archives over 4 GiB expanded.','Image compression':'First frame only. PNG compression is lossless unless resized. JPEG uses a white background.','Video compression':'Quality controls CPU CRF or hardware bitrate. First video/audio streams only. Output may grow.','Text files':'Strict transcoding; choose the original encoding. Original filename extension is retained.'}
        out.grid_slaves(row=3)[0].configure(text=hints[kind])
        if kind in {'Image compression','Video compression'}:
            ttk.Label(opts2,text='Max pixels (0 = original):').pack(side='left'); ttk.Spinbox(opts2,from_=0,to=8192,increment=240,textvariable=self.maxdim,width=6).pack(side='left',padx=4)
        if kind=='Video compression':
            ttk.Combobox(opts2,textvariable=self.encoder,values=list(e.HARDWARE),state='readonly',width=23).pack(side='left',padx=4); ttk.Checkbutton(opts2,text='CPU fallback',variable=self.fallback).pack(side='left')
        if kind=='Text files':
            ttk.Label(opts2,text='Source encoding:').pack(side='left'); ttk.Combobox(opts2,textvariable=self.source_encoding,values=e.FORMATS[kind],width=16).pack(side='left',padx=4)
    def start(self):
        if self.running: return
        try:
            ext=self.ext.get(); q=int(self.quality.get()); maxdim=int(self.maxdim.get()); overwrite=self.over.get()
            if ext not in e.FORMATS[self.kind] or not 1<=q<=100 or not 0<=maxdim<=8192 or (self.kind=='Video compression' and maxdim==1): raise ValueError('Check format, quality and dimensions.')
            if not self.dest.get().strip(): raise ValueError('Choose output folder.')
            dest=Path(self.dest.get()).resolve(); folder=self.folder.resolve() if self.folder else None
            files=sorted(p for p in (folder.rglob('*') if self.rec.get() else folder.iterdir()) if p.is_file() and p.suffix.lower().lstrip('.') in e.INPUTS[self.kind] and not(dest!=folder and dest in p.resolve().parents)) if folder else self.files[:]
            if not files: raise ValueError('No matching files.')
            options=dict(maxdim=maxdim,encoder=self.encoder.get(),fallback=self.fallback.get(),source_encoding=self.source_encoding.get())
        except Exception as ex: messagebox.showerror(APP,str(ex)); return
        self.stop.clear(); self.running=True; self.startbtn.configure(state='disabled'); self.cancelbtn.configure(state='normal'); self.bfiles.configure(state='disabled'); self.bfolder.configure(state='disabled'); self.progress.configure(maximum=len(files),value=0); self.status.set(f'0 / {len(files)}')
        self.append(f'--- {self.kind}: {len(files)} file(s) ---')
        def worker():
            counts={'Converted':0,'Skipped':0,'Failed':0}; reserved=set(); originals={os.path.normcase(str(p.resolve())) for p in files}
            try:
                for i,src in enumerate(files,1):
                    if self.stop.is_set(): break
                    src=src.resolve(); rel=src.relative_to(folder) if folder and src.is_relative_to(folder) else Path(src.name)
                    name=rel.name if self.kind=='Text files' else (e.archive_stem(rel) if self.kind=='Archives' else rel.stem)+'.'+ext
                    target=dest/rel.parent/name; base=target; n=2
                    while os.path.normcase(str(target.resolve())) in reserved or (os.path.normcase(str(target.resolve())) in originals and target.resolve()!=src):
                        target=base.with_name(f'{base.stem}_{n}{base.suffix}'); n+=1
                    reserved.add(os.path.normcase(str(target.resolve())))
                    self.events.put(('log',f'[{i}/{len(files)}] {src.name} → {target.name}'))
                    try:
                        msg=e.batch_convert(self.kind,src,target,ext,q,self.stop,overwrite,**options); counts['Converted' if msg.startswith('Converted') else 'Skipped']+=1; self.events.put(('log','  '+msg))
                    except Cancelled: break
                    except Exception as ex: counts['Failed']+=1; self.events.put(('log','  ERROR: '+str(ex)))
                    self.events.put(('progress',i,len(files)))
            finally: self.events.put(('done',counts,self.stop.is_set()))
        threading.Thread(target=worker,daemon=True).start()

class ToolFrame(ttk.Frame):
    def __init__(self,parent,title):
        super().__init__(parent,padding=18); self.columnconfigure(1,weight=1); self.r=1
        ttk.Label(self,text=title,style='Heading.TLabel').grid(row=0,column=0,columnspan=3,sticky='w',pady=(0,12))
    def entry(self,label,value='',choices=None):
        v=tk.StringVar(value=value); ttk.Label(self,text=label).grid(row=self.r,column=0,sticky='w',padx=(0,12),pady=4)
        w=ttk.Combobox(self,textvariable=v,values=choices) if choices else ttk.Entry(self,textvariable=v); w.grid(row=self.r,column=1,columnspan=2,sticky='ew',pady=4); self.r+=1; return v
    def button(self,label,cmd):
        ttk.Button(self,text=label,command=cmd).grid(row=self.r,column=1,sticky='w',pady=6); self.r+=1
    def output(self):
        self.result=tk.Text(self,height=10,wrap='word',font=('Consolas',11)); self.result.grid(row=self.r,column=0,columnspan=3,sticky='nsew',pady=5); self.rowconfigure(self.r,weight=1); self.r+=1
        self.button('Copy output',lambda:(self.clipboard_clear(),self.clipboard_append(self.result.get('1.0','end-1c'))))
    def show(self,value): self.result.delete('1.0','end'); self.result.insert('1.0',str(value))
    def calculate(self,fn):
        try: self.show(fn())
        except Exception as ex: self.show('ERROR: '+str(ex))
    def async_run(self,fn):
        if getattr(self,'running',False): return
        self.running=True; self.show('Working…'); q=queue.Queue()
        def work():
            try: q.put((True,fn()))
            except Exception as ex: q.put((False,str(ex)))
        def poll():
            try: ok,val=q.get_nowait()
            except queue.Empty: self.after(100,poll); return
            self.running=False; self.show(val if ok else 'ERROR: '+val)
        threading.Thread(target=work,daemon=True).start(); self.after(100,poll)

class NumberTab(ToolFrame):
    def __init__(self,p):
        super().__init__(p,'Number systems'); self.value=self.entry('Integer','255'); self.a=self.entry('From base','10',[str(n) for n in range(2,37)]); self.b=self.entry('To base','16',[str(n) for n in range(2,37)]); self.button('Convert',lambda:self.calculate(lambda:e.number_convert(self.value.get(),self.a.get(),self.b.get()))); self.output()
class TextTab(ToolFrame):
    def __init__(self,p):
        super().__init__(p,'Text transformations'); self.mode=self.entry('Operation','Base64 encode',['Base64 encode','Base64 decode','Hex encode','Hex decode','URL encode','URL decode','SHA-256']); self.encoding=self.entry('Encoding','utf-8',e.FORMATS['Text files']); self.input=tk.Text(self,height=7,wrap='word'); self.input.grid(row=self.r,column=0,columnspan=3,sticky='ew'); self.r+=1; self.button('Transform',lambda:self.calculate(lambda:e.text_transform(self.input.get('1.0','end-1c'),self.mode.get(),self.encoding.get()))); self.output()
class CurrencyTab(ToolFrame):
    def __init__(self,p):
        super().__init__(p,'Currency conversion'); self.amount=self.entry('Amount','100'); codes=['EUR','USD','GBP','JPY','CHF','CAD','AUD','CNY','INR','SEK','NOK','PLN','NZD','KRW','BRL','MXN','ZAR']; self.a=self.entry('From','EUR',codes); self.b=self.entry('To','USD',codes); self.manual=self.entry('Manual rate (optional)',''); self.button('Convert using cached or manual rate',self.convert); self.button('Refresh ECB reference rates (internet)',lambda:self.async_run(self.refresh)); self.output(); self.show('Manual rate = target units per one source unit. ECB rates are dated daily reference rates, not live trading quotes. No network request until Refresh is clicked.')
    def refresh(self):
        data=e.refresh_rates(); return f"Saved ECB rates dated {data['date']}. Supported: "+', '.join(sorted(data['rates']))
    def convert(self):
        def calc():
            manual=self.manual.get().strip(); data=None if manual else (json.loads(e.CACHE.read_text()) if e.CACHE.is_file() else None); a=self.a.get().upper().strip(); b=self.b.get().upper().strip(); val=e.currency(self.amount.get(),a,b,data,manual or None); return f'{val:.12g} {b}\n'+('Manual rate' if manual else ('ECB reference date: '+data['date'] if data else 'Same currency'))
        self.calculate(calc)
class InspectTab(ToolFrame):
    def __init__(self,p):
        super().__init__(p,'File format identification'); self.path=self.entry('File'); self.button('Choose file',self.pick); self.button('Inspect',self.inspect); self.output()
    def pick(self):
        f=filedialog.askopenfilename();
        if f: self.path.set(f)
    def inspect(self):
        p=self.path.get(); self.async_run(lambda:json.dumps(e.identify(p),indent=2,ensure_ascii=False))
class MetadataTab(ToolFrame):
    def __init__(self,p):
        super().__init__(p,'Metadata editor'); self.src=self.entry('Source file'); self.button('Choose source',self.pick); self.dst=self.entry('Output copy'); self.button('Choose output',self.pickout); self.fields={k:self.entry(k.title()) for k in ['title','artist','comment','copyright']}; self.clear=tk.BooleanVar(); self.over=tk.BooleanVar(); self.stop=threading.Event()
        ttk.Checkbutton(self,text='Remove existing metadata (engine-dependent)',variable=self.clear).grid(row=self.r,column=1,sticky='w'); self.r+=1; ttk.Checkbutton(self,text='Overwrite existing output',variable=self.over).grid(row=self.r,column=1,sticky='w'); self.r+=1; self.button('Save edited copy',self.save); self.button('Cancel',self.stop.set); self.output()
    def pick(self):
        f=filedialog.askopenfilename();
        if f: self.src.set(f); p=Path(f); self.dst.set(str(p.with_name(p.stem+'_metadata'+p.suffix)))
    def pickout(self):
        f=filedialog.asksaveasfilename(defaultextension=Path(self.src.get()).suffix)
        if f: self.dst.set(f)
    def save(self):
        if getattr(self,'running',False): return
        self.stop.clear(); a,b=self.src.get(),self.dst.get(); fields={k:v.get() for k,v in self.fields.items()}; clear,over=self.clear.get(),self.over.get(); self.async_run(lambda:(e.edit_metadata(a,b,fields,clear,over,self.stop),'Saved: '+b)[1])
class EngineTab(ToolFrame):
    def __init__(self,p):
        super().__init__(p,'Conversion engines'); self.button('Check installed engines',self.check); self.button('List FFmpeg hardware encoders',self.hw); self.output(); self.check()
    def check(self):
        self.show('\n'.join(f'{name}: {path or "NOT INSTALLED"}' for name,path in [('FFmpeg',executable('ffmpeg')),('FFprobe',executable('ffprobe')),('ImageMagick',executable('magick')),('LibreOffice',e.office_exe()),('Pandoc',executable('pandoc')),('ExifTool',executable('exiftool'))])+ '\n\n'+ '\n'.join(f'{m}: '+('installed' if importlib.util.find_spec(m) else 'missing') for m in ['PIL','pillow_heif','pint','trimesh','numpy','pypdf']))
    def hw(self):
        def work():
            out=subprocess.check_output([e.need('ffmpeg'),'-hide_banner','-encoders'],stderr=subprocess.STDOUT,timeout=10).decode('utf-8','replace'); return '\n'.join(line for line in out.splitlines() if any(v and v in line for v in e.HARDWARE.values()))+'\n\nListed encoders are compiled into FFmpeg; actual availability requires compatible hardware and drivers.'
        self.async_run(work)

class App(tk.Tk):
    def __init__(self):
        super().__init__(); self.title(APP); self.geometry('1120x770'); self.minsize(900,690); style=ttk.Style(self)
        if 'vista' in style.theme_names(): style.theme_use('vista')
        elif 'clam' in style.theme_names(): style.theme_use('clam')
        style.configure('Heading.TLabel',font=('Segoe UI',18,'bold')); style.configure('TNotebook.Tab',padding=(12,8)); head=ttk.Frame(self,padding=(18,12)); head.pack(fill='x'); ttk.Label(head,text='Universal Converter',font=('Segoe UI',23,'bold')).pack(side='left'); ttk.Label(head,text='V2.0  /  LOCAL PROCESSING').pack(side='right')
        body=ttk.Frame(self,padding=(12,0,12,12)); body.pack(fill='both',expand=True); body.columnconfigure(1,weight=1); body.rowconfigure(0,weight=1)
        menu=tk.Listbox(body,width=23,exportselection=False,font=('Segoe UI',11),activestyle='none',selectmode='browse'); menu.grid(row=0,column=0,sticky='ns',padx=(0,10)); self.pages=ttk.Frame(body); self.pages.grid(row=0,column=1,sticky='nsew'); self.pages.columnconfigure(0,weight=1); self.pages.rowconfigure(0,weight=1)
        self.tools={}; p=self.pages
        entries=[('Images',MediaTab(p,'Image')),('Videos',MediaTab(p,'Video')),('Audio',BatchTab(p,'Audio')),('Documents',BatchTab(p,'Documents')),('3D models',BatchTab(p,'3D models')),('Archives',BatchTab(p,'Archives')),('Image compression',BatchTab(p,'Image compression')),('Video compression',BatchTab(p,'Video compression')),('Units',UnitTab(p)),('Number systems',NumberTab(p)),('Text transformations',TextTab(p)),('Text file encoding',BatchTab(p,'Text files')),('Currency',CurrencyTab(p)),('Metadata',MetadataTab(p)),('File identification',InspectTab(p)),('Engine status',EngineTab(p))]
        for name,widget in entries: menu.insert('end',name); self.tools[name]=widget; widget.grid(row=0,column=0,sticky='nsew')
        def change(*_):
            if menu.curselection(): self.tools[menu.get(menu.curselection()[0])].tkraise()
        menu.bind('<<ListboxSelect>>',change); menu.selection_set(0); change(); self.protocol('WM_DELETE_WINDOW',self.close)
    def close(self):
        active=[w for w in self.tools.values() if getattr(w,'running',False)]
        if not active: self.destroy(); return
        if messagebox.askyesno(APP,'Cancel active conversions and exit? Other active requests will finish or time out.'):
            for w in active:
                if hasattr(w,'stop'): w.stop.set()
            self.wait_close()
    def wait_close(self):
        if any(getattr(w,'running',False) for w in self.tools.values()): self.after(150,self.wait_close)
        else: self.destroy()
if __name__=='__main__': App().mainloop()
