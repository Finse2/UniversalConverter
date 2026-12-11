"""Universal Converter V3 desktop application. V2 tools remain available."""
from v2_ui import *
import v2_ui as old
import v3_engine as v
import job_queue as jobs
import plugin_api
from tkinter import simpledialog
from PIL import ImageTk
import webbrowser
try:
    from tkinterdnd2 import TkinterDnD,DND_FILES
    Root=tk.Tk
except ImportError:
    Root=tk.Tk; DND_FILES=None
APP='Universal Converter 3.0'; core.APP=old.APP=APP
v.install_extensions()

class ParallelMixin:
    def __init__(self,parent,kind,store):
        super().__init__(parent,kind); self.store=store; self.workers=tk.IntVar(value=2)
        if kind in {'Archives','3D models'}:
            out=next(w for w in self.winfo_children() if isinstance(w,ttk.LabelFrame) and 'Output' in w.cget('text')); out.grid_slaves(row=3)[0].configure(text=('RAR import / 7z read & write require native libarchive. No encrypted archives or links.' if kind=='Archives' else 'FBX / BLEND require Blender 4.x+. Other formats use Trimesh; material/scene preservation varies.'))
        actions=self.startbtn.master
        ttk.Label(actions,text='Workers:').pack(side='left',padx=(8,0)); ttk.Spinbox(actions,from_=1,to=8,width=3,textvariable=self.workers).pack(side='left')
        ttk.Button(actions,text='Queue only',command=lambda:self.start(True)).pack(side='left',padx=4)
        if kind=='Video':
            for w in self.winfo_children():
                for child in w.winfo_children():
                    for c in child.winfo_children():
                        if isinstance(c,ttk.Combobox) and str(c.cget('textvariable'))==str(self.codec): c.configure(values=['Smart compatibility','Recommended','Auto (FFmpeg defaults)']); self.codec.set('Smart compatibility')
        if DND_FILES and hasattr(self,'drop_target_register'):
            self.drop_target_register(DND_FILES); self.dnd_bind('<<Drop>>',self.drop)
            self.log.drop_target_register(DND_FILES); self.log.dnd_bind('<<Drop>>',self.drop); self.source.set('Drop files or a folder here, or use Choose files/folder')
    def drop(self,event):
        if self.running: return
        paths=[Path(p) for p in self.tk.splitlist(event.data)]
        if len(paths)==1 and paths[0].is_dir():
            self.folder=paths[0]; self.files=[]; self.source.set(str(self.folder)); self.dest.set(str(self.folder/'Converted'))
        elif paths and all(p.is_file() for p in paths):
            self.folder=None; self.files=paths; self.source.set(f'{len(paths)} dropped files'); self.dest.set(str(paths[0].parent/'Converted'))
        else: messagebox.showerror(APP,'Drop one folder or one or more files.')
    def start(self,queue_only=False):
        if self.running: return
        try:
            ext=core.clean_ext(self.ext.get()) if self.kind in {'Image','Video'} else self.ext.get(); q=int(self.quality.get()); workers=int(self.workers.get())
            if not 1<=workers<=8 or not 1<=q<=100: raise ValueError('Workers 1–8, quality 1–100.')
            if not self.dest.get().strip(): raise ValueError('Choose output folder.')
            folder=self.folder.resolve() if self.folder else None; dest=Path(self.dest.get()).resolve(); opts={}
            if self.kind in {'Image','Video'}:
                files=core.scan(folder,self.kind,self.rec.get(),dest) if folder else self.files[:]; opts=dict(keep=self.keep.get(),codec=self.codec.get(),audio=self.audio.get())
            else:
                if ext not in e.FORMATS[self.kind]: raise ValueError('Unsupported output format.')
                maxdim=int(self.maxdim.get())
                if not 0<=maxdim<=8192 or (self.kind=='Video compression' and maxdim==1): raise ValueError('Invalid maximum dimension.')
                files=sorted(p for p in (folder.rglob('*') if self.rec.get() else folder.iterdir()) if p.is_file() and p.suffix.lower().lstrip('.') in e.INPUTS[self.kind] and not(dest!=folder and dest in p.resolve().parents)) if folder else self.files[:]
                opts=dict(maxdim=maxdim,encoder=self.encoder.get(),fallback=self.fallback.get(),source_encoding=self.source_encoding.get())
            if not files: raise ValueError('No matching files.')
            specs=jobs.plan(self.kind,files,folder,dest,ext,q,self.over.get(),**opts)
            if queue_only:
                self.store.add(specs); self.append(f'Queued {len(specs)} jobs. Open Queue & history to run them.'); return
            if not jobs.BATCH_LOCK.acquire(blocking=False): raise ValueError('Another batch is active. Use Queue only to save jobs for later.')
            try: queued=self.store.add(specs)
            except BaseException: jobs.BATCH_LOCK.release(); raise
        except Exception as ex: messagebox.showerror(APP,str(ex)); return
        self.stop.clear(); self.running=True; self.startbtn.configure(state='disabled'); self.cancelbtn.configure(state='normal'); self.bfiles.configure(state='disabled'); self.bfolder.configure(state='disabled'); self.progress.configure(maximum=len(queued),value=0); self.status.set(f'0 / {len(queued)}'); self.append(f'--- {len(queued)} jobs / {workers} workers ---')
        threading.Thread(target=jobs.dispatch,args=(self.store,queued,workers,self.stop,self.events),daemon=True).start()
class ParallelMedia(ParallelMixin,MediaTab): pass
class ParallelBatch(ParallelMixin,BatchTab): pass

class QueueTab(ToolFrame):
    def __init__(self,p,store):
        super().__init__(p,'Queue & history'); self.store=store; self.stop=threading.Event(); self.running=False; self.events=queue.Queue(); self.workers=self.entry('Parallel workers','2'); self.tree=ttk.Treeview(self,columns=('status','source','target'),show='headings',selectmode='extended',height=11)
        for c,w in [('status',100),('source',220),('target',230)]: self.tree.heading(c,text=c.title()); self.tree.column(c,width=w)
        self.tree.grid(row=self.r,column=0,columnspan=3,sticky='nsew'); self.rowconfigure(self.r,weight=1); self.r+=1
        self.button('Refresh history',self.refresh); self.button('Run / retry selected jobs',self.run); self.button('Cancel queue run',self.stop.set); self.button('Clear finished history',self.clear); self.output(); self.refresh(); self.after(150,self.poll)
        self.tree.bind('<<TreeviewSelect>>',self.details)
    def refresh(self):
        selected=set(self.tree.selection()); self.tree.delete(*self.tree.get_children())
        for i,_,_,st,s,m in self.store.list(): self.tree.insert('', 'end',iid=i,values=(st,Path(s['src']).name,Path(s['target']).name))
        self.tree.selection_set([i for i in selected if self.tree.exists(i)])
    def details(self,*_):
        selected=set(self.tree.selection())
        self.show('\n\n'.join(f'{st} | {s["src"]}\n→ {s["target"]}\n{m}' for i,_,_,st,s,m in self.store.list() if i in selected))
    def clear(self):
        if not jobs.BATCH_LOCK.locked() and messagebox.askyesno(APP,'Remove completed, failed and cancelled history? Files will not be deleted.'):
            self.store.clear_finished(); self.refresh()
    def run(self):
        if self.running: return
        try:
            n=int(self.workers.get());
            if not 1<=n<=8: raise ValueError('Workers must be 1–8.')
            if not jobs.BATCH_LOCK.acquire(False): raise ValueError('Another batch is active.')
            try:
                selected=self.store.retry(self.tree.selection());
                if not selected: raise ValueError('Select queued, interrupted, cancelled or failed jobs.')
            except BaseException: jobs.BATCH_LOCK.release(); raise
            self.stop.clear(); self.running=True; self.show('Running selected jobs…'); threading.Thread(target=jobs.dispatch,args=(self.store,selected,n,self.stop,self.events),daemon=True).start()
        except Exception as ex: self.show(str(ex))
    def poll(self):
        try:
            while True:
                event=self.events.get_nowait()
                if event[0]=='log': self.result.insert('end',event[1]+'\n')
                elif event[0]=='done': self.running=False; self.refresh(); self.result.insert('end',str(event[1])+'\n')
        except queue.Empty: pass
        self.after(150,self.poll)

class PDFTab(ToolFrame):
    def __init__(self,p):
        super().__init__(p,'PDF tools'); self.stop=threading.Event(); self.sources=[]; self.operation=self.entry('Operation','Merge PDFs',['Merge PDFs','Extract page range','Split into individual pages','Encrypt PDF','Decrypt PDF','OCR searchable PDF']); self.source=self.entry('Input files (in merge order)'); self.button('Select PDF(s) / OCR image',self.pick); self.target=self.entry('Output file / split folder'); self.button('Choose output',self.pickout); self.pagespec=self.entry('Page range (optional)',''); self.password=self.secret('Input password'); self.newpassword=self.secret('New password'); self.language=self.entry('OCR languages','eng'); self.button('Run',self.run); self.button('Cancel',self.stop.set); self.output()
    def secret(self,label):
        var=tk.StringVar(); ttk.Label(self,text=label).grid(row=self.r,column=0,sticky='w'); ttk.Entry(self,textvariable=var,show='•').grid(row=self.r,column=1,columnspan=2,sticky='ew'); self.r+=1; return var
    def pick(self):
        f=filedialog.askopenfilenames();
        if f: self.sources=list(f); self.source.set(' | '.join(f))
    def pickout(self):
        f=filedialog.askdirectory() if self.operation.get()=='Split into individual pages' else filedialog.asksaveasfilename(defaultextension='.pdf');
        if f: self.target.set(f)
    def run(self):
        if getattr(self,'running',False): return
        src=[s.strip() for s in self.source.get().split(' | ') if s.strip()]; dst=self.target.get().strip(); op=self.operation.get(); pages=self.pagespec.get(); pw=self.password.get(); new=self.newpassword.get(); lang=self.language.get(); self.stop.clear()
        if not src or not dst: self.show('Select source and output.'); return
        if op=='Split into individual pages':
            if len(src)!=1: self.show('Select one PDF.'); return
            self.async_run(lambda:v.split_pdf(src[0],dst,self.stop,pages,pw))
        else: self.async_run(lambda:v.pdf_tool(op,src,dst,self.stop,pages,pw,new,lang))
class TargetTab(ToolFrame):
    def __init__(self,p):
        super().__init__(p,'Target-size compression'); self.stop=threading.Event(); self.src=self.entry('Input file'); self.button('Select input',lambda:self.choose(self.src,False)); self.dst=self.entry('Output (.jpg/.webp/.mp4/.webm)'); self.button('Select output',lambda:self.choose(self.dst,True)); self.limit=self.entry('Maximum size (KiB)','1024'); self.button('Compress to size',self.run); self.button('Cancel',self.stop.set); self.output()
    def choose(self,var,save):
        f=filedialog.asksaveasfilename() if save else filedialog.askopenfilename()
        if f: var.set(f)
    def run(self):
        if getattr(self,'running',False): return
        a,b,n=self.src.get(),self.dst.get(),self.limit.get(); self.stop.clear(); self.async_run(lambda:v.target_compress(a,b,int(float(n)*1024),self.stop))
class PreviewTab(ToolFrame):
    def __init__(self,p):
        super().__init__(p,'Media preview'); self.stop=threading.Event(); self.src=self.entry('Image, video or PDF'); self.button('Choose file',self.pick); self.button('Preview first frame / page',self.run); self.button('Play silent video preview (up to 8s)',self.play); self.button('Stop preview',self.stop_play); self.picture=ttk.Label(self); self.picture.grid(row=self.r,column=0,columnspan=3,sticky='nsew'); self.rowconfigure(self.r,weight=1); self.r+=1; self.output()
    def stop_play(self):
        self.stop.set(); self.playing=False; self.generation=getattr(self,'generation',0)+1
    def play(self):
        if getattr(self,'running',False): return
        self.stop_play(); self.stop.clear(); self.running=True; self.show('Decoding short video preview…'); path=self.src.get(); q=queue.Queue()
        def work():
            try: q.put((True,v.video_preview_frames(path,self.stop)))
            except Exception as ex: q.put((False,str(ex)))
        def poll():
            try: ok,val=q.get_nowait()
            except queue.Empty: self.after(100,poll); return
            self.running=False
            if not ok: self.show('ERROR: '+val); return
            if self.stop.is_set(): return
            self.playing=True; generation=self.generation; self.show('Silent preview · 6 frames/s · up to 8 seconds')
            def frame(i):
                if not self.playing or self.stop.is_set() or generation!=self.generation: return
                if i>=len(val): self.playing=False; return
                self.photo=ImageTk.PhotoImage(val[i]); self.picture.configure(image=self.photo); self.after(167,lambda:frame(i+1))
            frame(0)
        threading.Thread(target=work,daemon=True).start(); self.after(100,poll)
    def pick(self):
        f=filedialog.askopenfilename();
        if f: self.src.set(f); self.run()
    def run(self):
        if getattr(self,'running',False): return
        self.stop_play(); self.stop.clear(); path=self.src.get(); self.running=True; q=queue.Queue(); self.show('Loading preview…')
        def work():
            try: q.put((True,v.preview(path,self.stop)))
            except Exception as ex: q.put((False,str(ex)))
        def poll():
            try: ok,x=q.get_nowait()
            except queue.Empty: self.after(100,poll); return
            self.running=False
            if ok: self.photo=ImageTk.PhotoImage(x); self.picture.configure(image=self.photo); self.show(f'{x.width} × {x.height} preview (first frame/page)')
            else: self.show('ERROR: '+x)
        threading.Thread(target=work,daemon=True).start(); self.after(100,poll)
class PluginTab(TargetTab):
    def __init__(self,p):
        ToolFrame.__init__(self,p,'Trusted local plugins'); self.stop=threading.Event(); self.module=None; self.plugin=self.entry('Plugin file'); self.button('Select and load trusted Python plugin',self.load); self.src=self.entry('Source file'); self.button('Select source',lambda:self.choose(self.src,False)); self.dst=self.entry('Output file'); self.button('Select output',lambda:self.choose(self.dst,True)); self.button('Run plugin',self.run); self.button('Cancel',self.stop.set); self.output(); self.show('Plugins execute arbitrary Python with your permissions. Load only code you trust. See plugins/example_uppercase.py.')
    def load(self):
        if getattr(self,'running',False): return
        f=filedialog.askopenfilename(filetypes=[('Python','*.py')]);
        if f and messagebox.askyesno(APP,'This plugin can execute arbitrary code. Load only if you trust its author. Continue?'):
            try: self.module=plugin_api.load(f); self.plugin.set(f); self.show('Loaded: '+getattr(self.module,'NAME',f))
            except Exception as ex: self.module=None; self.show(str(ex))
    def run(self):
        if getattr(self,'running',False): return
        if self.module is None: self.show('Load a trusted plugin first.'); return
        a,b,m=self.src.get(),self.dst.get(),self.module; self.stop.clear(); self.async_run(lambda:plugin_api.convert(m,a,b,self.stop))
class UpdateTab(ToolFrame):
    def __init__(self,p,settings):
        super().__init__(p,'Updates & preferences'); self.settings=settings; self.repo=self.entry('GitHub release repository',settings.get('repo','')); self.auto=tk.BooleanVar(value=settings.get('auto',False)); ttk.Checkbutton(self,text='Check for updates at startup (internet)',variable=self.auto).grid(row=self.r,column=1,sticky='w'); self.r+=1; self.button('Save settings',self.save); self.button('Check for update now',self.check); self.output(); self.show('No update server is configured by default. Choose a trusted release repository. Updates are never downloaded or installed automatically.');
        if self.auto.get() and self.repo.get(): self.after(500,self.check)
    def save(self):
        self.settings.update(repo=self.repo.get().strip(),auto=self.auto.get()); v.DATA.mkdir(parents=True,exist_ok=True); p=v.DATA/'settings.json'; tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(self.settings)); os.replace(tmp,p); self.show('Settings saved.')
    def check(self):
        repo=self.repo.get().strip(); self.async_run(lambda:v.check_release(repo))
class ExtendedEngines(EngineTab):
    def check(self):
        super().check(); self.result.insert('end','\n\nV3 optional engines:\n'+'\n'.join(f'{n}: {core.executable(n) or "not on PATH"}' for n in ('tesseract','blender','7z','7zz'))+'\n'+'\n'.join(f'{m}: '+('installed' if importlib.util.find_spec(m) else 'missing') for m in ['fitz','tkinterdnd2','cryptography'])+'\nNative libraries and actual hardware still require runtime verification.')
        try:
            import native_archive; native_archive.bind(); self.result.insert('end','\nNative libarchive: available')
        except Exception as ex: self.result.insert('end','\nNative libarchive: '+str(ex))

class App(Root):
    close=old.App.close; wait_close=old.App.wait_close
    def __init__(self):
        super().__init__(); global DND_FILES
        if DND_FILES:
            try: TkinterDnD._require(self)
            except Exception: DND_FILES=None
        self.title(APP); self.geometry('1240x850'); self.minsize(1000,720); self.store=jobs.Store(v.DATA/'jobs.sqlite3'); self.store.recover(); self.settings={}
        try: self.settings=json.loads((v.DATA/'settings.json').read_text())
        except (OSError,ValueError): pass
        style=ttk.Style(self); style.theme_use('clam'); style.configure('Heading.TLabel',font=('Segoe UI',18,'bold')); self.dark=tk.BooleanVar(value=self.settings.get('dark',True)); self.configure(bg='#10151f'); head=ttk.Frame(self,padding=(18,12)); head.pack(fill='x'); ttk.Label(head,text='Universal Converter',font=('Segoe UI',23,'bold')).pack(side='left'); ttk.Label(head,text='V3.0 / LOCAL PROCESSING').pack(side='right'); ttk.Checkbutton(head,text='Dark mode',variable=self.dark,command=self.theme).pack(side='right',padx=15)
        body=ttk.Frame(self,padding=(12,0,12,12)); body.pack(fill='both',expand=True); body.columnconfigure(1,weight=1); body.rowconfigure(0,weight=1); side=ttk.Frame(body); side.grid(row=0,column=0,sticky='ns',padx=(0,10)); self.menu=tk.Listbox(side,width=23,exportselection=False,font=('Segoe UI',11),activestyle='none',selectmode='browse'); self.menu.pack(side='left',fill='y'); sb=ttk.Scrollbar(side,command=self.menu.yview); sb.pack(side='right',fill='y'); self.menu.configure(yscrollcommand=sb.set); p=ttk.Frame(body); p.grid(row=0,column=1,sticky='nsew'); p.columnconfigure(0,weight=1); p.rowconfigure(0,weight=1)
        self.tools={}; entries=[('Images',ParallelMedia(p,'Image',self.store)),('Videos',ParallelMedia(p,'Video',self.store))]+[(name,ParallelBatch(p,kind,self.store)) for name,kind in [('Audio','Audio'),('Documents','Documents'),('3D models','3D models'),('Archives','Archives'),('Image compression','Image compression'),('Video compression','Video compression')]]+ [('Units',UnitTab(p)),('Number systems',NumberTab(p)),('Text transformations',TextTab(p)),('Text file encoding',ParallelBatch(p,'Text files',self.store)),('Currency',CurrencyTab(p)),('Metadata',MetadataTab(p)),('File identification',InspectTab(p)),('Engine status',ExtendedEngines(p)),('Queue & history',QueueTab(p,self.store)),('PDF tools',PDFTab(p)),('Target size',TargetTab(p)),('Media preview',PreviewTab(p)),('Plugins',PluginTab(p)),('Updates',UpdateTab(p,self.settings))]
        for name,w in entries: self.menu.insert('end',name); self.tools[name]=w; w.grid(row=0,column=0,sticky='nsew')
        def change(*_):
            if self.menu.curselection():
                w=self.tools[self.menu.get(self.menu.curselection()[0])]; w.tkraise()
                if isinstance(w,QueueTab): w.refresh()
        self.menu.bind('<<ListboxSelect>>',change); self.menu.selection_set(0); change(); self.protocol('WM_DELETE_WINDOW',self.close); self.theme(False)
    def theme(self,save=True):
        dark=self.dark.get(); bg,fg,field,accent=('#151b26','#e7edf7','#222c3c','#426ba5') if dark else ('#f4f6fa','#18202c','#ffffff','#b6d2fb'); style=ttk.Style(self); self.configure(bg=bg); style.configure('.',background=bg,foreground=fg,fieldbackground=field); style.configure('TButton',background=field,foreground=fg); style.configure('TEntry',fieldbackground=field,foreground=fg,insertcolor=fg); style.configure('TCombobox',fieldbackground=field,foreground=fg,arrowcolor=fg); style.configure('TSpinbox',fieldbackground=field,foreground=fg,arrowcolor=fg); style.configure('Treeview',background=field,fieldbackground=field,foreground=fg); style.configure('Treeview.Heading',background=bg,foreground=fg); style.configure('TLabelframe.Label',background=bg,foreground=fg); style.map('TCombobox',fieldbackground=[('readonly',field)],foreground=[('readonly',fg)]); style.map('TButton',background=[('active',accent)]); style.map('Treeview',background=[('selected',accent)]); self.option_add('*TCombobox*Listbox.background',field); self.option_add('*TCombobox*Listbox.foreground',fg)
        def walk(w):
            if isinstance(w,(tk.Text,tk.Listbox)): w.configure(bg=field,fg=fg,selectbackground=accent,selectforeground=fg,highlightbackground=bg,**({'insertbackground':fg} if isinstance(w,tk.Text) else {}))
            if isinstance(w,ttk.Label) and str(w.cget('foreground')) in {'#626a78','#a6b4c8'}: w.configure(foreground='#a6b4c8' if dark else '#626a78')
            for child in w.winfo_children(): walk(child)
        walk(self); self.settings['dark']=dark
        if save:
            try: v.DATA.mkdir(parents=True,exist_ok=True); p=v.DATA/'settings.json'; p.write_text(json.dumps(self.settings))
            except OSError as ex: messagebox.showerror(APP,str(ex))
if __name__=='__main__': App().mainloop()
