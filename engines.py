"""Additional conversion engines. All batch outputs are staged before publication."""
from __future__ import annotations
import base64, bz2, codecs, gzip, hashlib, json, lzma, math, os, re, shutil, stat, subprocess, tarfile, tempfile, threading, zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path, PurePosixPath
from urllib.request import urlopen
from xml.etree import ElementTree as ET
from converter_core import (Cancelled, executable, run_command, clean_ext, IMAGE_EXTS, VIDEO_EXTS, image_convert, video_convert)

FORMATS = {
 'Audio': 'mp3 wav flac aac m4a ogg opus wma aiff ac3 mka'.split(),
 'Documents': 'pdf docx odt rtf txt html md epub pptx odp xlsx ods csv'.split(),
 '3D models': 'glb stl ply obj off'.split(),
 'Archives': ['zip','tar','tar.gz','tar.bz2','tar.xz','gz','bz2','xz'],
 'Image compression': ['jpg','webp','avif','png'],
 'Video compression': ['mp4','mkv','webm'],
 'Text files': ['utf-8','utf-8-sig','utf-16','utf-16-le','utf-16-be','cp1252','iso-8859-1','ascii','shift_jis','gb18030'],
}
INPUTS = {
 'Audio': set('mp3 wav wave flac aac m4a ogg opus wma aiff aif ac3 mka mp2 amr au alac caf ape wv'.split()) | VIDEO_EXTS,
 'Documents': set('pdf doc docx odt rtf txt html htm md markdown epub ppt pptx odp xls xlsx ods csv tsv tex rst'.split()),
 '3D models': set('glb gltf stl ply obj off 3mf dae x3d'.split()),
 'Archives': set('zip tar gz tgz bz2 tbz2 xz txz'.split()),
 'Image compression': IMAGE_EXTS, 'Video compression': VIDEO_EXTS,
 'Text files': set('txt csv tsv log md html xml json yaml yml ini cfg py java c cpp h js css sql'.split()),
}
HARDWARE = {'CPU (recommended)':None,'NVIDIA NVENC':'h264_nvenc','Intel Quick Sync':'h264_qsv','AMD AMF':'h264_amf','Apple VideoToolbox':'h264_videotoolbox'}
AUDIO = {'mp3':('libmp3lame','mp3'),'wav':('pcm_s16le','wav'),'flac':('flac','flac'),'aac':('aac','adts'),'m4a':('aac','ipod'),'ogg':('libvorbis','ogg'),'opus':('libopus','opus'),'wma':('wmav2','asf'),'aiff':('pcm_s16be','aiff'),'ac3':('ac3','ac3'),'mka':('flac','matroska')}

def need(name):
    p=executable(name)
    if not p: raise RuntimeError(f'{name} not installed. See Setup_Windows.bat or README.md.')
    return p

def audio_convert(src,dst,ext,quality,stop):
    codec,mux=AUDIO[ext]; args=[need('ffmpeg'),'-v','error','-nostdin','-y','-i',src,'-map','0:a:0','-vn','-c:a',codec]
    if codec not in {'flac','pcm_s16le','pcm_s16be'}: args+=['-b:a',f'{max(32,round(quality*2.56))}k']
    run_command(args+['-f',mux,dst],stop)

def compress_video(src,dst,ext,quality,stop,encoder='CPU (recommended)',height=0, fallback=False):
    codec=HARDWARE[encoder]
    if codec and ext=='webm': raise ValueError('H.264 hardware encoding cannot be used with WebM. Select CPU.')
    vf=f'scale=-2:trunc(min(ih\\,{height})/2)*2' if height else 'pad=ceil(iw/2)*2:ceil(ih/2)*2'
    def go(c):
        c=c or ('libvpx-vp9' if ext=='webm' else 'libx264'); crf=str(round(42-quality*.28)); args=[need('ffmpeg'),'-v','error','-nostdin','-y','-i',src,'-map','0:v:0','-map','0:a:0?','-vf',vf,'-pix_fmt','yuv420p','-c:v',c]
        if c=='libx264': args+=['-crf',crf,'-preset','medium']
        elif c=='libvpx-vp9': args+=['-crf',crf,'-b:v','0','-cpu-used','4']
        else: args+=['-b:v',f'{max(150,quality*45)}k']
        args+=['-c:a','libopus' if ext=='webm' else 'aac','-b:a','128k']
        if ext=='mp4': args+=['-movflags','+faststart']
        run_command(args+[dst],stop)
    try: go(codec)
    except Cancelled: raise
    except RuntimeError:
        if not codec or not fallback: raise
        go(None)
        return 'Converted (hardware failed; CPU fallback)'
    return 'Converted'

def office_exe():
    found=executable('soffice') or executable('libreoffice')
    if found: return found
    for root in [os.environ.get('ProgramFiles'),os.environ.get('ProgramFiles(x86)')]:
        if root:
            p=Path(root)/'LibreOffice/program/soffice.exe'
            if p.exists(): return str(p)
    return None

PANDOC_IN={'md':'markdown','markdown':'markdown','html':'html','htm':'html','docx':'docx','odt':'odt','epub':'epub','rst':'rst','tex':'latex','txt':'markdown'}
PANDOC_OUT={'md':'markdown','html':'html','docx':'docx','odt':'odt','epub':'epub','rtf':'rtf','txt':'plain','pptx':'pptx'}
OFFICE_GROUPS=[set('doc docx odt rtf txt html htm'.split()),set('ppt pptx odp'.split()),set('xls xlsx ods csv tsv'.split())]
def documents(src,dst,ext,stop):
    s=src.suffix.lower().lstrip('.')
    if s=='pdf':
        if ext!='txt': raise ValueError('PDF input currently supports text extraction to TXT only; scanned PDF needs OCR.')
        from pypdf import PdfReader
        with dst.open('w',encoding='utf-8') as f:
            for page in PdfReader(src).pages:
                if stop.is_set(): raise Cancelled()
                f.write((page.extract_text() or '')+'\n\n')
        return
    if s in PANDOC_IN and ext in PANDOC_OUT and (s in {'md','markdown','epub','rst','tex'} or ext in {'md','epub','pptx'}):
        run_command([need('pandoc'),'-f',PANDOC_IN[s],'-t',PANDOC_OUT[ext],'--standalone','-o',dst,src],stop); return
    if not any(s in g and (ext in g or ext=='pdf') for g in OFFICE_GROUPS):
        raise ValueError('Unsupported document pair. Convert within a document family, or use PDF/Markdown where supported.')
    office=office_exe()
    if not office: raise RuntimeError('LibreOffice is required for this conversion.')
    with tempfile.TemporaryDirectory() as td:
        profile=(Path(td)/'profile').as_uri(); out=Path(td)/'out'; out.mkdir()
        run_command([office,'-env:UserInstallation='+profile,'--headless','--convert-to',ext,'--outdir',out,src],stop)
        result=out/(src.stem+'.'+ext)
        if not result.is_file(): raise RuntimeError('LibreOffice did not produce the requested format.')
        shutil.copyfile(result,dst)

def models(src,dst,ext,stop):
    import trimesh
    scene=trimesh.load(str(src),force='scene',process=False)
    if stop.is_set(): raise Cancelled()
    # GLB retains scene geometry; other outputs combine transformed meshes.
    if ext=='glb': data=scene.export(file_type='glb')
    else:
        mesh=scene.to_geometry() if hasattr(scene,'to_geometry') else scene.dump(concatenate=True)
        if not isinstance(mesh,trimesh.Trimesh) or mesh.is_empty: raise ValueError('Input contains no triangle mesh.')
        if ext=='obj':
            # Single geometry file; deliberately omit sidecar textures/materials.
            from trimesh.exchange.obj import export_obj
            data=export_obj(mesh,include_texture=False,return_texture=False)
        else: data=mesh.export(file_type=ext)
    if isinstance(data,str): dst.write_text(data,encoding='utf-8')
    elif isinstance(data,bytes): dst.write_bytes(data)
    else: raise ValueError('This export requires multiple files; choose GLB instead.')

MAX_ARCHIVE_BYTES=4*1024**3; MAX_ARCHIVE_ENTRIES=100_000

def archive_type(path):
    n=path.name.lower()
    for suffix in ['tar.gz','tar.bz2','tar.xz','tgz','tbz2','txz','zip','tar','gz','bz2','xz']:
        if n.endswith('.'+suffix): return {'tgz':'tar.gz','tbz2':'tar.bz2','txz':'tar.xz'}.get(suffix,suffix)
    return None

def archive_stem(path):
    t=archive_type(path)
    if not t: return path.stem
    for a in ('tgz','tbz2','txz',t):
        if path.name.lower().endswith('.'+a): return path.name[:-(len(a)+1)]
    return path.stem

def safe_member(root,name):
    name=name.replace('\\','/'); p=PurePosixPath(name)
    if p.is_absolute() or not p.parts or any(x in {'..','.'} or any(ord(c)<32 or c in '<>:"|?*' for c in x) or x.endswith((' ','.')) or re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?',x) for x in p.parts): raise ValueError('Unsafe archive path: '+name)
    target=root.joinpath(*p.parts)
    if not target.resolve().is_relative_to(root.resolve()): raise ValueError('Unsafe archive path: '+name)
    return target

def copy_limited(source,dest,stop,budget):
    while True:
        if stop.is_set(): raise Cancelled()
        chunk=source.read(1024*1024)
        if not chunk: break
        budget[0]-=len(chunk)
        if budget[0]<0: raise ValueError('Archive exceeds 4 GiB expanded limit.')
        dest.write(chunk)

def unpack_archive(src,root,stop):
    kind=archive_type(src); budget=[MAX_ARCHIVE_BYTES]; seen=set()
    def write(name,stream=None):
        target=safe_member(root,name); key=str(target).casefold()
        if key in seen: raise ValueError('Duplicate archive entry: '+name)
        seen.add(key)
        if len(seen)>MAX_ARCHIVE_ENTRIES: raise ValueError('Too many archive entries.')
        if stop.is_set(): raise Cancelled()
        if stream is None: target.mkdir(parents=True,exist_ok=True)
        else:
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open('xb') as f: copy_limited(stream,f,stop,budget)
    if kind=='zip':
        with zipfile.ZipFile(src) as z:
            for m in z.infolist():
                mode=(m.external_attr>>16)&0xffff
                if stat.S_ISLNK(mode) or m.flag_bits&1: raise ValueError('Links/encrypted archives are unsupported.')
                if m.is_dir(): write(m.filename)
                else:
                    with z.open(m) as stream: write(m.filename,stream)
    elif kind and kind.startswith('tar'):
        with tarfile.open(src,'r:*') as t:
            for m in t:
                if m.isdir() and m.name in {'.','./'}: continue
                if m.isdir(): write(m.name)
                elif m.isfile():
                    with t.extractfile(m) as stream: write(m.name,stream)
                else: raise ValueError('Archive links and special files are unsupported.')
    elif kind in {'gz','bz2','xz'}:
        with {'gz':gzip.open,'bz2':bz2.open,'xz':lzma.open}[kind](src,'rb') as stream: write(archive_stem(src),stream)
    else: raise ValueError('Unsupported archive type.')

def archives(src,dst,ext,stop):
    with tempfile.TemporaryDirectory() as td:
        root=Path(td); unpack_archive(src,root,stop)
        files=sorted(root.rglob('*'))
        if ext=='zip':
            with zipfile.ZipFile(dst,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
                for p in files:
                    if stop.is_set(): raise Cancelled()
                    z.write(p,p.relative_to(root).as_posix())
        elif ext.startswith('tar'):
            mode={'tar':'w','tar.gz':'w:gz','tar.bz2':'w:bz2','tar.xz':'w:xz'}[ext]
            with tarfile.open(dst,mode) as t:
                for p in files:
                    if stop.is_set(): raise Cancelled()
                    t.add(p,arcname=p.relative_to(root).as_posix(),recursive=False)
        else:
            actual=[p for p in files if p.is_file()]
            if len(actual)!=1: raise ValueError('GZ/BZ2/XZ can contain only one file; use a TAR variant for multiple files.')
            with actual[0].open('rb') as a, {'gz':gzip.open,'bz2':bz2.open,'xz':lzma.open}[ext](dst,'wb') as b: copy_limited(a,b,stop,[MAX_ARCHIVE_BYTES])

def transcode(src,dst,source_encoding,target_encoding,stop):
    with src.open('r',encoding=source_encoding,errors='strict',newline='') as a,dst.open('w',encoding=target_encoding,errors='strict',newline='') as b:
        while True:
            if stop.is_set(): raise Cancelled()
            chunk=a.read(65536)
            if not chunk: break
            b.write(chunk)

def batch_convert(kind,src,target,ext,quality=80,stop=None,overwrite=False,**options):
    stop=stop or threading.Event(); src=Path(src).resolve(); target=Path(target).resolve()
    if src==target or (target.exists() and os.path.samefile(src,target)): return 'Skipped (same as source)'
    if target.exists() and not overwrite: return 'Skipped (already exists)'
    if stop.is_set(): raise Cancelled()
    if kind not in FORMATS or ext not in FORMATS[kind]: raise ValueError('Unsupported output format.')
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.converter-',dir=target.parent) as tmp:
        dst=Path(tmp)/('output.'+('txt' if kind=='Text files' else ext)); note='Converted'
        if kind=='Audio': audio_convert(src,dst,ext,quality,stop)
        elif kind=='Documents': documents(src,dst,ext,stop)
        elif kind=='3D models': models(src,dst,ext,stop)
        elif kind=='Archives': archives(src,dst,ext,stop)
        elif kind=='Image compression':
            from PIL import Image,ImageOps
            try:
                from pillow_heif import register_heif_opener
                register_heif_opener()
            except ImportError: pass
            with Image.open(src) as im:
                im=ImageOps.exif_transpose(im); maxdim=options.get('maxdim',0)
                if maxdim: im.thumbnail((maxdim,maxdim),Image.Resampling.LANCZOS)
                if ext=='jpg':
                    rgba=im.convert('RGBA'); bg=Image.new('RGB',rgba.size,'white'); bg.paste(rgba,mask=rgba.getchannel('A')); im=bg
                im.save(dst,format={'jpg':'JPEG','webp':'WEBP','avif':'AVIF','png':'PNG'}[ext],**({'optimize':True,'compress_level':9} if ext=='png' else {'quality':quality}))
        elif kind=='Video compression': note=compress_video(src,dst,ext,quality,stop,options.get('encoder','CPU (recommended)'),options.get('maxdim',0),options.get('fallback',False))
        elif kind=='Text files': transcode(src,dst,options.get('source_encoding','utf-8'),ext,stop)
        if stop.is_set(): raise Cancelled()
        if not dst.is_file() or (not dst.stat().st_size and kind not in {'Text files','Documents'}): raise RuntimeError('No valid output produced.')
        if target.exists() and not overwrite: return 'Skipped (already exists)'
        if overwrite: os.replace(dst,target)
        else:
            try: os.link(dst,target)
            except FileExistsError: return 'Skipped (already exists)' 
    if kind.endswith('compression'):
        old=src.stat().st_size; new=target.stat().st_size
        if old: note+=f' | {old:,} → {new:,} bytes ({(1-new/old)*100:+.1f}% saved)'
    return note

DIGITS='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
def number_convert(value,source,target):
    source=int(source); target=int(target)
    if not 2<=source<=36 or not 2<=target<=36: raise ValueError('Bases must be between 2 and 36.')
    value=value.strip().replace('_','')
    if len(value)>4096: raise ValueError('Input too long (4096 characters maximum).')
    n=int(value,source); sign='-' if n<0 else ''; n=abs(n); out=[]
    while n: n,r=divmod(n,target); out.append(DIGITS[r])
    return sign+(''.join(reversed(out)) or '0')

def text_transform(text,mode,encoding='utf-8'):
    if mode=='Base64 encode': return base64.b64encode(text.encode(encoding)).decode('ascii')
    if mode=='Base64 decode': return base64.b64decode(''.join(text.split()),validate=True).decode(encoding)
    if mode=='Hex encode': return text.encode(encoding).hex(' ')
    if mode=='Hex decode': return bytes.fromhex(text).decode(encoding)
    if mode=='URL encode':
        from urllib.parse import quote
        return quote(text,safe='',encoding=encoding)
    if mode=='URL decode':
        from urllib.parse import unquote
        return unquote(text,encoding=encoding,errors='strict')
    if mode=='SHA-256': return hashlib.sha256(text.encode(encoding)).hexdigest()
    raise ValueError('Unknown text operation.')

ECB_URL='https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml'
CACHE=Path(os.environ.get('LOCALAPPDATA') or Path.home()/'.cache')/'UniversalConverter'/'ecb_rates.json'
def parse_rates(data):
    root=ET.fromstring(data); rates={'EUR':'1'}; day=None
    for e in root.iter():
        if 'time' in e.attrib: day=e.attrib['time']
        if 'currency' in e.attrib and 'rate' in e.attrib:
            r=Decimal(e.attrib['rate'])
            if not r.is_finite() or r<=0: raise ValueError('Invalid rate.')
            rates[e.attrib['currency']]=str(r)
    if not day or len(rates)<2: raise ValueError('Invalid ECB response.')
    date.fromisoformat(day)
    return {'date':day,'rates':rates}
def refresh_rates():
    with urlopen(ECB_URL,timeout=12) as res: data=res.read(1024*1024+1)
    if len(data)>1024*1024: raise ValueError('Unexpected response size.')
    rates=parse_rates(data); CACHE.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=CACHE.parent,delete=False) as f:
        json.dump(rates,f); temp=Path(f.name)
    try: os.replace(temp,CACHE)
    finally: temp.unlink(missing_ok=True)
    return rates

def currency(value,source,target,rates=None,manual=None):
    n=Decimal(value)
    if not n.is_finite(): raise ValueError('Enter a finite amount.')
    if manual is not None:
        r=Decimal(manual)
        if not r.is_finite() or r<=0: raise ValueError('Rate must be positive.')
        return n*r
    if source==target: return n
    if not rates: raise ValueError('Refresh ECB rates or enter a manual rate.')
    return n/Decimal(rates['rates'][source])*Decimal(rates['rates'][target])

def identify(path):
    path=Path(path); result={'filename':path.name,'bytes':path.stat().st_size,'extension':path.suffix,'detected':'Unknown'}
    with path.open('rb') as f: head=f.read(64)
    if head.startswith(b'%PDF-'): result['detected']='PDF'
    elif head.startswith(b'\x1f\x8b'): result['detected']='GZIP'
    elif head.startswith(b'BZh'): result['detected']='BZIP2'
    elif head.startswith(b'\xfd7zXZ\x00'): result['detected']='XZ'
    elif head.startswith(b'7z\xbc\xaf\x27\x1c'): result['detected']='7-Zip'
    elif head.startswith(b'Rar!'): result['detected']='RAR'
    elif head.startswith(b'glTF'): result['detected']='GLB'
    elif zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            names=set(z.namelist()); result['detected']=next((label for prefix,label in [('word/','DOCX family'),('xl/','XLSX family'),('ppt/','PPTX family')] if any(n.startswith(prefix) for n in names)),'ZIP container')
    else:
        try:
            from PIL import Image
            try:
                from pillow_heif import register_heif_opener
                register_heif_opener()
            except ImportError: pass
            with Image.open(path) as im: result.update(detected=im.format,width=im.width,height=im.height,mode=im.mode,frames=getattr(im,'n_frames',1))
        except Exception: pass
    if result['detected']=='Unknown' and executable('ffprobe'):
        try:
            p=subprocess.run([executable('ffprobe'),'-v','error','-show_format','-show_streams','-of','json',str(path.resolve())],capture_output=True,timeout=12,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)); data=json.loads(p.stdout); result['detected']=data['format']['format_name']; result['media']=data
        except Exception: pass
    return result

def edit_metadata(src,target,fields,clear,overwrite,stop):
    src=Path(src).resolve(); target=Path(target).resolve()
    if src==target or (target.exists() and os.path.samefile(src,target)): raise ValueError('Choose a different output file.')
    if target.exists() and not overwrite: raise ValueError('Output already exists.')
    if target.suffix.lower()!=src.suffix.lower(): raise ValueError('Metadata output must have the same extension.')
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as td:
        dst=Path(td)/('output'+src.suffix); exif=executable('exiftool')
        if exif:
            shutil.copyfile(src,dst); args=[exif,'-overwrite_original']
            if clear: args+=['-all=']
            mapping={'title':'XMP-dc:Title','artist':'XMP-dc:Creator','comment':'XMP-dc:Description','copyright':'XMP-dc:Rights'}
            args += ['-'+mapping[k]+'='+v for k,v in fields.items() if v and k in mapping]
            if not clear and not any(fields.values()): raise ValueError('Enter metadata fields or select clear.')
            run_command(args+[dst],stop)
        elif src.suffix.lower().lstrip('.') in VIDEO_EXTS|INPUTS['Audio']:
            args=[need('ffmpeg'),'-v','error','-nostdin','-y','-i',src,'-map','0','-c','copy']
            if clear: args+=['-map_metadata','-1','-map_chapters','-1']
            for k,v in fields.items():
                if v: args+=['-metadata',k+'='+v]
            run_command(args+[dst],stop)
        else: raise RuntimeError('Install ExifTool to edit image/document metadata.')
        if stop.is_set(): raise Cancelled()
        if not dst.is_file() or dst.stat().st_size==0: raise RuntimeError('No metadata output.')
        if target.exists() and not overwrite: raise ValueError('Output already exists.')
        if overwrite: os.replace(dst,target)
        else:
            try: os.link(dst,target)
            except FileExistsError: return 'Skipped (already exists)' 
