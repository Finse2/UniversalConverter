"""Universal Converter: offline image, video and physical-unit conversion."""
from __future__ import annotations
import math
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

APP = 'Universal Converter 1.0'
ROOT = Path(__import__('sys').executable).resolve().parent if getattr(__import__('sys'), 'frozen', False) else Path(__file__).resolve().parent
IMAGE_EXTS = set('jpg jpeg jpe jfif png apng bmp dib gif webp avif heic heif hif tiff tif ico cur svg svgz psd psb tga targa dds pcx ppm pgm pbm pnm pam xbm xpm jp2 j2k jpc jpx jxl exr hdr pic dpx cin cr2 cr3 crw nef nrw arw srf sr2 dng raf orf rw2 pef raw 3fr erf mos mrw x3f dcm dicom fits fts qoi miff otb wbmp wmf emf eps ai pdf icns'.split())
VIDEO_EXTS = set('mp4 m4v mov mkv webm avi mpg mpeg m2v m1v ts m2ts mts wmv asf flv f4v ogv ogg 3gp 3g2 vob rm rmvb divx dv mxf nut wtv mpegts m2p mod tod amv swf h264 h265 hevc av1 ivf y4m m4s mjpeg mjpg'.split())
IMAGE_FORMATS = 'png jpg webp heic avif gif apng tiff bmp ico jxl jp2 tga dds ppm pgm pbm pam pcx psd exr hdr dpx qoi icns pdf'.split()
# Explicit codecs for interoperable common containers. Auto delegates to the muxer.
VIDEO = {
 'mp4': ('mp4','libx264','aac'), 'mov': ('mov','libx264','aac'),
 'mkv': ('matroska','libx264','aac'), 'webm': ('webm','libvpx-vp9','libopus'),
 'avi': ('avi','mpeg4','libmp3lame'), 'm4v': ('mp4','libx264','aac'),
 'wmv': ('asf','wmv2','wmav2'), 'flv': ('flv','flv','aac'),
 'mpg': ('mpeg','mpeg2video','mp2'), 'mpeg': ('mpeg','mpeg2video','mp2'),
 'ts': ('mpegts','libx264','aac'), 'm2ts': ('mpegts','libx264','aac'),
 'ogv': ('ogg','libtheora','libvorbis'), '3gp': ('3gp','mpeg4','aac'),
 '3g2': ('3g2','mpeg4','aac'), 'vob': ('vob','mpeg2video','ac3'),
 'asf': ('asf','wmv2','wmav2'), 'nut': ('nut','libx264','aac'),
 'gif': ('gif','gif',None), 'apng': ('apng','apng',None),
 'mxf': ('mxf','mpeg2video','pcm_s16le'), 'ivf': ('ivf','libvpx-vp9',None),
 'h264': ('h264','libx264',None), 'hevc': ('hevc','libx265',None),
}
ALIASES = {'jpg':'JPEG','jpeg':'JPEG','jpe':'JPEG','jfif':'JPEG','tif':'TIFF','tiff':'TIFF','heif':'HEIC','j2k':'J2K','dib':'BMP'}
MULTI = {'gif','apng','webp','tiff','tif','pdf','miff','ico','icns'}
PIL_FORMATS = {'jpg':'JPEG','jpeg':'JPEG','png':'PNG','apng':'PNG','webp':'WEBP','gif':'GIF','bmp':'BMP','tif':'TIFF','tiff':'TIFF','ico':'ICO','heic':'HEIF','heif':'HEIF','avif':'AVIF','jp2':'JPEG2000','tga':'TGA','dds':'DDS','ppm':'PPM','pgm':'PPM','pbm':'PPM','pcx':'PCX','icns':'ICNS','pdf':'PDF','qoi':'QOI'}

# Scale to a category's base unit, offset in base units (temperature).
def units(*items):
    return {name: (factor, rest[0] if rest else 0) for name,factor,*rest in items}
UNITS = {
 'Length': units(('nm',1e-9),('µm',1e-6),('mm',.001),('cm',.01),('m',1),('km',1000),('in',.0254),('ft',.3048),('yd',.9144),('mi',1609.344),('nautical mile',1852),('AU',149597870700),('light year',9460730472580800)),
 'Mass': units(('µg',1e-9),('mg',1e-6),('g',.001),('kg',1),('tonne',1000),('oz',.028349523125),('lb',.45359237),('stone',6.35029318),('US ton',907.18474)),
 'Temperature': units(('°C',1,273.15),('°F',5/9,273.15-32*5/9),('K',1),('°R',5/9)),
 'Area': units(('mm²',1e-6),('cm²',1e-4),('m²',1),('km²',1e6),('in²',.0254**2),('ft²',.3048**2),('yd²',.9144**2),('acre',4046.8564224),('hectare',10000),('mi²',1609.344**2)),
 'Volume': units(('mL',.001),('L',1),('m³',1000),('cm³',.001),('US tsp',.00492892159375),('US tbsp',.01478676478125),('US fl oz',.0295735295625),('US cup',.2365882365),('US pint',.473176473),('US gallon',3.785411784),('UK gallon',4.54609),('ft³',28.316846592)),
 'Speed': units(('m/s',1),('km/h',1/3.6),('mph',.44704),('ft/s',.3048),('knot',1852/3600),('c',299792458)),
 'Time': units(('ns',1e-9),('µs',1e-6),('ms',.001),('s',1),('min',60),('h',3600),('day',86400),('week',604800),('Julian year',31557600)),
 'Pressure': units(('Pa',1),('kPa',1000),('MPa',1e6),('bar',100000),('mbar',100),('atm',101325),('Torr',101325/760),('psi',6894.757293168)),
 'Energy': units(('J',1),('kJ',1000),('MJ',1e6),('cal (thermochemical)',4.184),('kcal',4184),('Wh',3600),('kWh',3600000),('eV',1.602176634e-19),('BTU (IT)',1055.05585262)),
 'Power': units(('mW',.001),('W',1),('kW',1000),('MW',1e6),('GW',1e9),('hp (mechanical)',745.699871582),('PS (metric hp)',735.49875)),
 'Digital storage': units(('bit',1/8),('byte',1),('kB',1e3),('MB',1e6),('GB',1e9),('TB',1e12),('PB',1e15),('KiB',1024),('MiB',1024**2),('GiB',1024**3),('TiB',1024**4),('PiB',1024**5)),
 'Data rate': units(('bit/s',1),('kbit/s',1e3),('Mbit/s',1e6),('Gbit/s',1e9),('byte/s',8),('MB/s',8e6),('MiB/s',8*1024**2)),
 'Angle': units(('rad',1),('deg',math.pi/180),('grad',math.pi/200),('turn',2*math.pi),('arcmin',math.pi/10800),('arcsec',math.pi/648000)),
 'Frequency': units(('Hz',1),('kHz',1e3),('MHz',1e6),('GHz',1e9),('THz',1e12),('rpm',1/60)),
 'Force': units(('N',1),('kN',1e3),('dyne',1e-5),('lbf',4.4482216152605),('kgf',9.80665)),
 'Acceleration': units(('m/s²',1),('cm/s²',.01),('ft/s²',.3048),('standard g',9.80665)),
 'Electric charge': units(('C',1),('mC',.001),('µC',1e-6),('Ah',3600),('mAh',3.6),('elementary charge',1.602176634e-19)),
 'Voltage': units(('µV',1e-6),('mV',.001),('V',1),('kV',1000),('MV',1e6)),
 'Current': units(('µA',1e-6),('mA',.001),('A',1),('kA',1000)),
 'Resistance': units(('mΩ',.001),('Ω',1),('kΩ',1000),('MΩ',1e6),('GΩ',1e9)),
 'Density': units(('kg/m³',1),('g/cm³',1000),('g/L',1),('lb/ft³',.45359237/.3048**3)),
 'Fuel economy': units(('L/100 km',1),('km/L',1),('mpg (US)',1),('mpg (UK)',1)),
}
_ureg = None

def convert_units(value, category, source, target):
    value = float(value)
    if not math.isfinite(value): raise ValueError('Enter a finite number.')
    if category == 'Custom / compound (Pint)':
        global _ureg
        if _ureg is None:
            try: import pint
            except ImportError as e: raise ValueError('Install Pint: py -m pip install pint') from e
            _ureg = pint.UnitRegistry()
        result = float(_ureg.Quantity(value, source).to(target).magnitude)
    elif category == 'Fuel economy':
        if value <= 0: raise ValueError('Fuel economy must be positive.')
        factors = {'km/L':100, 'mpg (US)':235.214583333333, 'mpg (UK)':282.4809363318}
        base = value if source == 'L/100 km' else factors[source]/value
        result = base if target == 'L/100 km' else factors[target]/base
    else:
        a, b = UNITS[category][source]; c,d = UNITS[category][target]
        if category == 'Temperature' and value*a+b < -1e-10: raise ValueError('Temperature is below absolute zero.')
        result = (value*a+b-d)/c
    if not math.isfinite(result): raise ValueError('Result is outside the numeric range.')
    return result

def executable(name):
    for p in (ROOT / 'bin' / (name+'.exe'), ROOT / 'bin' / name):
        if p.is_file(): return str(p)
    return shutil.which(name)

def clean_ext(text):
    ext = text.strip().lower().lstrip('.')
    if not re.fullmatch(r'[a-z0-9]{1,16}', ext): raise ValueError('Enter a valid file extension, e.g. png or mp4.')
    return ext

class Cancelled(Exception): pass

def run_command(args, stop):
    if stop.is_set(): raise Cancelled()
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    # Use a temporary log file rather than unread pipes, avoiding deadlock.
    with tempfile.TemporaryFile() as log:
        p = subprocess.Popen([str(x) for x in args], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log, creationflags=flags)
        while p.poll() is None:
            if stop.wait(.15):
                p.terminate()
                try: p.wait(timeout=3)
                except subprocess.TimeoutExpired: p.kill(); p.wait()
                raise Cancelled()
        if stop.is_set(): raise Cancelled()
        if p.returncode:
            log.seek(0,2); log.seek(max(0,log.tell()-6000)); details=log.read().decode('utf-8','replace').strip()
            raise RuntimeError(details or f'Conversion engine exited with code {p.returncode}.')

def pillow_image(src, dst, ext, quality, keep_frames):
    from PIL import Image, ImageOps
    try:
        from pillow_heif import register_heif_opener
        register_heif_opener()
    except ImportError: pass
    fmt = PIL_FORMATS.get(ext)
    if not fmt: raise ValueError(f'Pillow cannot write {ext}; install ImageMagick.')
    with Image.open(src) as im:
        def prepare(frame):
            frame = ImageOps.exif_transpose(frame)
            if fmt in {'JPEG','PDF'}:
                rgba = frame.convert('RGBA'); white = Image.new('RGB',rgba.size,'white'); white.paste(rgba,mask=rgba.getchannel('A')); return white
            return frame.copy()
        frame = prepare(im)
        kw = {}
        if fmt in {'JPEG','WEBP','HEIF','AVIF'}: kw['quality'] = quality
        if keep_frames and ext in MULTI and getattr(im,'n_frames',1)>1 and fmt in {'GIF','PNG','WEBP','TIFF','PDF'}:
            frames=[]; durations=[im.info.get('duration',100)]; loop=im.info.get('loop',0)
            for i in range(1,im.n_frames):
                im.seek(i); frames.append(prepare(im)); durations.append(im.info.get('duration',100))
            kw.update(save_all=True,append_images=frames)
            if fmt in {'GIF','PNG','WEBP'}: kw.update(duration=durations,loop=loop)
        elif keep_frames and getattr(im,'n_frames',1)>1 and ext in MULTI:
            raise ValueError('This fallback cannot preserve multiple frames for that format.')
        if fmt == 'PNG' and ext == 'apng' and not kw.get('save_all'): kw['save_all']=True
        frame.save(dst,format=fmt,**kw)

def image_convert(src,dst,ext,quality,keep_frames,stop):
    magick=executable('magick'); errors=[]
    if magick:
        # Explicit output coder avoids ambiguous suffixes; source stays an absolute local path.
        source=str(src) if keep_frames and ext in MULTI else str(src)+'[0]'
        args=[magick,'-limit','memory','512MiB','-limit','map','1GiB',source,'-auto-orient']
        if keep_frames and ext in {'gif','apng','webp'}: args+=['-coalesce']
        if ext in {'jpg','jpeg','jpe','jfif'}: args+=['-background','white','-alpha','remove','-alpha','off']
        if ext in {'jpg','jpeg','jpe','jfif','webp','heic','heif','avif','jxl','jp2'}: args+=['-quality',str(quality)]
        args+=[ALIASES.get(ext,ext.upper())+':'+str(dst)]
        try: run_command(args,stop); return
        except Cancelled: raise
        except Exception as e: errors.append('ImageMagick: '+str(e))
    if stop.is_set(): raise Cancelled()
    try: pillow_image(src,dst,ext,quality,keep_frames); return
    except Exception as e: errors.append('Pillow: '+str(e))
    raise RuntimeError('\n'.join(errors))

def video_convert(src,dst,ext,quality,stop,codec='Recommended',audio=True):
    ff=executable('ffmpeg')
    if not ff: raise RuntimeError('FFmpeg not found. Run the setup instructions and reopen the application.')
    args=[ff,'-hide_banner','-loglevel','error','-nostdin','-y','-i',str(src),'-map','0:v:0']
    mux,v,a=VIDEO.get(ext,(None,None,None))
    if codec=='Auto (FFmpeg defaults)': v=a=None
    if audio and (a is not None or (v is None and ext not in {'gif','apng','ivf','h264','hevc'})): args+=['-map','0:a:0?']
    else: args+=['-an']
    if v:
        args+=['-c:v',v]
        if v in {'libx264','libx265','libvpx-vp9'}:
            crf=round(40-quality*.26); args+=['-crf',str(crf)]
            if v=='libvpx-vp9': args+=['-b:v','0','-deadline','good','-cpu-used','4']
            else: args+=['-preset','medium']
        elif v not in {'gif','apng'}: args+=['-q:v',str(max(2,round(16-quality*.14)))]
        if v in {'libx264','libx265','mpeg4','mpeg2video','wmv2','flv','libtheora','libvpx-vp9'}:
            args+=['-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2','-pix_fmt','yuv420p']
    if a and audio:
        args+=['-c:a',a]
        if not a.startswith('pcm'): args+=['-b:a','128k' if a in {'libopus','libvorbis'} else '192k']
    if ext in {'mp4','mov','m4v'}: args+=['-movflags','+faststart']
    if ext=='m2ts': args+=['-mpegts_m2ts_mode','1']
    if mux: args+=['-f',mux]
    args+=[str(dst)]
    run_command(args,stop)

def convert_one(kind,src,target,ext,quality,keep,stop,codec='Recommended',audio=True,overwrite=False):
    src=Path(src).resolve(); target=Path(target).resolve()
    if src==target or (target.exists() and os.path.samefile(src,target)): return 'Skipped (same as source)'
    if target.exists() and not overwrite: return 'Skipped (already exists)'
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.converter-',dir=target.parent) as tmp:
        part=Path(tmp)/('output.'+ext)
        if kind=='Image': image_convert(src,part,ext,quality,keep,stop)
        else: video_convert(src,part,ext,quality,stop,codec,audio)
        if stop.is_set(): raise Cancelled()
        if not part.is_file() or part.stat().st_size==0: raise RuntimeError('Engine did not produce a nonempty output file.')
        if target.exists() and not overwrite: return 'Skipped (already exists)'
        if overwrite: os.replace(part,target)
        else:
            try: os.link(part,target)
            except FileExistsError: return 'Skipped (already exists)' 
    return 'Converted'

def scan(folder,kind,recurse,exclude=None):
    folder=Path(folder).resolve(); allowed=IMAGE_EXTS if kind=='Image' else VIDEO_EXTS
    exclude=Path(exclude).resolve() if exclude else None
    candidates=folder.rglob('*') if recurse else folder.iterdir()
    return sorted(p for p in candidates if p.is_file() and p.suffix.lower().lstrip('.') in allowed and not (exclude and exclude!=folder and exclude in p.parents))

class MediaTab(ttk.Frame):
    def __init__(self,parent,kind):
        super().__init__(parent,padding=18); self.kind=kind; self.files=[]; self.folder=None; self.events=queue.Queue(); self.stop=threading.Event(); self.running=False
        self.columnconfigure(0,weight=1); self.rowconfigure(5,weight=1)
        self.source=tk.StringVar(value='No files selected'); self.dest=tk.StringVar(); self.ext=tk.StringVar(value='png' if kind=='Image' else 'mp4'); self.quality=tk.IntVar(value=90 if kind=='Image' else 80); self.rec=tk.BooleanVar(value=True); self.over=tk.BooleanVar(); self.keep=tk.BooleanVar(value=True); self.audio=tk.BooleanVar(value=True); self.codec=tk.StringVar(value='Recommended'); self.status=tk.StringVar(value='Ready')
        ttk.Label(self,text=f'{kind} conversion',style='Heading.TLabel').grid(row=0,column=0,sticky='w',pady=(0,12))
        src=ttk.LabelFrame(self,text='1   Input',padding=9); src.grid(row=1,column=0,sticky='ew',pady=4); src.columnconfigure(0,weight=1)
        ttk.Label(src,textvariable=self.source,wraplength=620).grid(row=0,column=0,columnspan=3,sticky='w')
        self.bfiles=ttk.Button(src,text='Choose files',command=self.pick_files); self.bfiles.grid(row=1,column=0,sticky='w',pady=4)
        self.bfolder=ttk.Button(src,text='Choose folder',command=self.pick_folder); self.bfolder.grid(row=1,column=1,padx=5)
        ttk.Checkbutton(src,text='Include subfolders',variable=self.rec).grid(row=1,column=2)
        out=ttk.LabelFrame(self,text='2   Output',padding=9); out.grid(row=2,column=0,sticky='ew',pady=4); out.columnconfigure(0,weight=1)
        ttk.Entry(out,textvariable=self.dest).grid(row=0,column=0,sticky='ew'); ttk.Button(out,text='Browse',command=self.pick_dest).grid(row=0,column=1,padx=(5,0))
        opts=ttk.Frame(out); opts.grid(row=1,column=0,columnspan=2,sticky='ew',pady=6)
        ttk.Label(opts,text='Format:').pack(side='left'); ttk.Combobox(opts,textvariable=self.ext,values=IMAGE_FORMATS if kind=='Image' else list(VIDEO),width=10).pack(side='left',padx=5)
        ttk.Label(opts,text='Quality:').pack(side='left',padx=(8,0)); ttk.Spinbox(opts,from_=1,to=100,textvariable=self.quality,width=5).pack(side='left',padx=5)
        ttk.Checkbutton(opts,text='Overwrite existing outputs',variable=self.over).pack(side='left',padx=8)
        opts2=ttk.Frame(out); opts2.grid(row=2,column=0,columnspan=2,sticky='w')
        if kind=='Image':
            ttk.Checkbutton(opts2,text='Preserve frames/pages when supported',variable=self.keep).pack(side='left')
            msg='Static formats use the first frame/page. Raster → SVG is not vector tracing.'
        else:
            ttk.Checkbutton(opts2,text='Keep first audio track',variable=self.audio).pack(side='left')
            ttk.Combobox(opts2,textvariable=self.codec,values=['Recommended','Auto (FFmpeg defaults)'],state='readonly',width=25).pack(side='left',padx=9)
            msg='Converts the first video stream; subtitles, extra tracks and attachments are not copied.'
        ttk.Label(out,text=msg,wraplength=650,foreground='#626a78').grid(row=3,column=0,columnspan=2,sticky='w',pady=(5,0))
        actions=ttk.Frame(self); actions.grid(row=3,column=0,sticky='ew',pady=8)
        self.startbtn=ttk.Button(actions,text='Convert',command=self.start); self.startbtn.pack(side='left')
        self.cancelbtn=ttk.Button(actions,text='Cancel',command=self.cancel,state='disabled'); self.cancelbtn.pack(side='left',padx=6)
        ttk.Button(actions,text='Open output folder',command=self.open_dest).pack(side='left')
        ttk.Label(actions,textvariable=self.status).pack(side='right')
        self.progress=ttk.Progressbar(self,mode='determinate'); self.progress.grid(row=4,column=0,sticky='ew',pady=(0,6))
        log=ttk.Frame(self); log.grid(row=5,column=0,sticky='nsew'); log.columnconfigure(0,weight=1); log.rowconfigure(0,weight=1)
        self.log=tk.Text(log,height=10,wrap='word',state='disabled',font=('Consolas',10)); self.log.grid(row=0,column=0,sticky='nsew'); sb=ttk.Scrollbar(log,command=self.log.yview); sb.grid(row=0,column=1,sticky='ns'); self.log.configure(yscrollcommand=sb.set)
        self.after(100,self.poll)
    def pick_files(self):
        chosen=filedialog.askopenfilenames(title='Choose input files')
        if chosen:
            self.files=[Path(x) for x in chosen]; self.folder=None; self.source.set(f'{len(chosen)} selected file(s)'); self.dest.set(str(self.files[0].parent/'Converted'))
    def pick_folder(self):
        folder=filedialog.askdirectory(title='Choose input folder')
        if folder:
            self.folder=Path(folder); self.files=[]; self.source.set(folder); self.dest.set(str(self.folder/'Converted'))
    def pick_dest(self):
        folder=filedialog.askdirectory(title='Choose output folder')
        if folder: self.dest.set(folder)
    def open_dest(self):
        p=Path(self.dest.get()) if self.dest.get().strip() else None
        if not p or not p.is_dir(): messagebox.showinfo(APP,'Output folder does not exist yet.'); return
        try:
            if os.name=='nt': os.startfile(str(p))
            else: subprocess.Popen(['open' if __import__('sys').platform=='darwin' else 'xdg-open',str(p)])
        except OSError as e: messagebox.showerror(APP,str(e))
    def append(self,text):
        self.log.configure(state='normal'); self.log.insert('end',text+'\n'); self.log.see('end'); self.log.configure(state='disabled')
    def start(self):
        if self.running: return
        try:
            ext=clean_ext(self.ext.get()); q=int(self.quality.get()); 
            if not 1<=q<=100: raise ValueError('Quality must be 1–100.')
            if not self.dest.get().strip(): raise ValueError('Select an output folder.')
            dest=Path(self.dest.get()).resolve(); folder=self.folder.resolve() if self.folder else None
            files=scan(folder,self.kind,self.rec.get(),dest) if folder else self.files[:]
            if not files: raise ValueError('No matching files found. You can manually select files with unusual extensions.')
            keep,codec,audio,overwrite=self.keep.get(),self.codec.get(),self.audio.get(),self.over.get()
        except Exception as e: messagebox.showerror(APP,str(e)); return
        self.stop.clear(); self.running=True; self.startbtn.configure(state='disabled'); self.cancelbtn.configure(state='normal'); self.bfiles.configure(state='disabled'); self.bfolder.configure(state='disabled'); self.progress.configure(maximum=len(files),value=0); self.status.set(f'0 / {len(files)}'); self.append(f'--- {self.kind}: {len(files)} file(s) → .{ext} ---')
        def worker():
            counts={'Converted':0,'Skipped':0,'Failed':0}; reserved=set(); originals={os.path.normcase(str(p.resolve())) for p in files}
            try:
                for i,src in enumerate(files,1):
                    if self.stop.is_set(): break
                    src=src.resolve(); rel=src.relative_to(folder) if folder and src.is_relative_to(folder) else Path(src.name)
                    target=dest/rel.with_suffix('.'+ext); base=target; n=2
                    # Protect against same-name inputs with differing source extensions.
                    while os.path.normcase(str(target.resolve())) in reserved or (os.path.normcase(str(target.resolve())) in originals and target.resolve()!=src):
                        target=base.with_name(f'{base.stem}_{n}{base.suffix}'); n+=1
                    reserved.add(os.path.normcase(str(target.resolve())))
                    self.events.put(('log',f'[{i}/{len(files)}] {src.name} → {target.name}'))
                    try:
                        msg=convert_one(self.kind,src,target,ext,q,keep,self.stop,codec,audio,overwrite); counts['Converted' if msg=='Converted' else 'Skipped']+=1; self.events.put(('log','  '+msg))
                    except Cancelled: break
                    except Exception as e: counts['Failed']+=1; self.events.put(('log','  ERROR: '+str(e)))
                    self.events.put(('progress',i,len(files)))
            finally: self.events.put(('done',counts,self.stop.is_set()))
        threading.Thread(target=worker,daemon=True).start()
    def cancel(self): self.stop.set(); self.status.set('Cancelling…')
    def poll(self):
        try:
            while True:
                event=self.events.get_nowait(); typ=event[0]
                if typ=='log': self.append(event[1])
                elif typ=='progress': self.progress.configure(value=event[1]); self.status.set(f'{event[1]} / {event[2]}')
                elif typ=='done':
                    self.running=False; self.startbtn.configure(state='normal'); self.cancelbtn.configure(state='disabled'); self.bfiles.configure(state='normal'); self.bfolder.configure(state='normal'); self.status.set('Cancelled' if event[2] else 'Finished'); self.append('--- '+', '.join(f'{v} {k.lower()}' for k,v in event[1].items())+' ---')
        except queue.Empty: pass
        self.after(100,self.poll)

class UnitTab(ttk.Frame):
    def __init__(self,parent):
        super().__init__(parent,padding=24); self.columnconfigure(1,weight=1)
        self.category=tk.StringVar(value='Length'); self.value=tk.StringVar(value='1'); self.src=tk.StringVar(); self.dst=tk.StringVar(); self.result=tk.StringVar(value=''); self.hint=tk.StringVar()
        ttk.Label(self,text='Unit conversion',style='Heading.TLabel').grid(row=0,column=0,columnspan=2,sticky='w',pady=(0,18))
        ttk.Label(self,text='Category').grid(row=1,column=0,sticky='w',pady=6)
        cat=ttk.Combobox(self,textvariable=self.category,values=list(UNITS)+['Custom / compound (Pint)'],state='readonly'); cat.grid(row=1,column=1,sticky='ew',pady=6); cat.bind('<<ComboboxSelected>>',self.change)
        ttk.Label(self,text='Value').grid(row=2,column=0,sticky='w',pady=6); ttk.Entry(self,textvariable=self.value).grid(row=2,column=1,sticky='ew')
        ttk.Label(self,text='From').grid(row=3,column=0,sticky='w',pady=6); self.a=ttk.Combobox(self,textvariable=self.src); self.a.grid(row=3,column=1,sticky='ew')
        ttk.Label(self,text='To').grid(row=4,column=0,sticky='w',pady=6); self.b=ttk.Combobox(self,textvariable=self.dst); self.b.grid(row=4,column=1,sticky='ew')
        tools=ttk.Frame(self); tools.grid(row=5,column=1,sticky='w',pady=12); ttk.Button(tools,text='Convert',command=self.calculate).pack(side='left'); ttk.Button(tools,text='Swap',command=self.swap).pack(side='left',padx=6); ttk.Button(tools,text='Copy result',command=self.copy).pack(side='left')
        ttk.Label(self,textvariable=self.result,font=('Segoe UI',22,'bold'),wraplength=650).grid(row=6,column=0,columnspan=2,sticky='w',pady=10)
        ttk.Label(self,textvariable=self.hint,wraplength=650,foreground='#626a78').grid(row=7,column=0,columnspan=2,sticky='w')
        self.value.trace_add('write',lambda *_:self.calculate()); self.a.bind('<<ComboboxSelected>>',lambda _:self.calculate()); self.b.bind('<<ComboboxSelected>>',lambda _:self.calculate()); self.bind_all('<Return>',self.enter,add='+'); self.change()
    def enter(self,event):
        if str(event.widget).startswith(str(self)): self.calculate()
    def change(self,*_):
        custom=self.category.get().startswith('Custom'); opts=list(UNITS.get(self.category.get(),{})); self.a.configure(values=opts,state='normal' if custom else 'readonly'); self.b.configure(values=opts,state='normal' if custom else 'readonly'); self.src.set('meter / second' if custom else opts[0]); self.dst.set('kilometer / hour' if custom else opts[1]); self.hint.set('Type any compatible Pint unit expression, e.g. kg / m^3 or lb / ft^3. Currency is not a fixed physical unit.' if custom else 'Fixed physical conversions. US and imperial units, and SI and IEC storage units, are distinguished.'); self.calculate()
    def calculate(self):
        try:
            s=self.value.get().strip().replace(',','.'); result=convert_units(s,self.category.get(),self.src.get(),self.dst.get()); self.number=format(result,'.12g'); self.result.set(f'{self.number} {self.dst.get()}')
        except Exception as e: self.number=''; self.result.set('Enter valid compatible units and a number.' if isinstance(e,ValueError) and not str(e) else str(e))
    def swap(self):
        a,b=self.src.get(),self.dst.get(); self.src.set(b); self.dst.set(a); self.calculate()
    def copy(self):
        if getattr(self,'number',''): self.clipboard_clear(); self.clipboard_append(self.number)

class App(tk.Tk):
    def __init__(self):
        super().__init__(); self.title(APP); self.geometry('850x650'); self.minsize(720,570)
        style=ttk.Style(self)
        if 'vista' in style.theme_names(): style.theme_use('vista')
        elif 'clam' in style.theme_names(): style.theme_use('clam')
        style.configure('Heading.TLabel',font=('Segoe UI',18,'bold')); style.configure('TNotebook.Tab',padding=(18,9))
        head=ttk.Frame(self,padding=(18,14)); head.pack(fill='x'); ttk.Label(head,text='Universal Converter',font=('Segoe UI',23,'bold')).pack(side='left'); ttk.Label(head,text='OFFLINE  /  v1.0',foreground='#626a78').pack(side='right')
        tabs=ttk.Notebook(self); tabs.pack(fill='both',expand=True,padx=12,pady=(0,8)); self.images=MediaTab(tabs,'Image'); self.videos=MediaTab(tabs,'Video'); tabs.add(self.images,text='Images'); tabs.add(self.videos,text='Videos'); tabs.add(UnitTab(tabs),text='Units')
        status=ttk.Frame(self,padding=(18,3)); status.pack(fill='x'); self.engines=tk.StringVar(); ttk.Label(status,textvariable=self.engines).pack(side='left'); ttk.Button(status,text='Check engines',command=self.check_engines).pack(side='right'); self.refresh(); self.protocol('WM_DELETE_WINDOW',self.close)
    def refresh(self):
        import importlib.util
        self.engines.set('  |  '.join(f'{name}: '+('OK' if found else 'missing') for name,found in [('ImageMagick',executable('magick')),('FFmpeg',executable('ffmpeg')),('HEIF',importlib.util.find_spec('pillow_heif')),('Pint',importlib.util.find_spec('pint'))]))
    def check_engines(self):
        self.refresh(); messagebox.showinfo(APP,self.engines.get()+'\n\nSee README.txt for installation. Engines can also be placed in the bin folder next to this script. Format support depends on installed codecs.')
    def close(self):
        if self.images.running or self.videos.running:
            if not messagebox.askyesno(APP,'Cancel active conversions and exit?'): return
            self.images.stop.set(); self.videos.stop.set(); self.after(150,self.wait_close)
        else: self.destroy()
    def wait_close(self):
        if self.images.running or self.videos.running: self.after(150,self.wait_close)
        else: self.destroy()

if __name__=='__main__': App().mainloop()
