"""V3 optional engines and safe single-output utilities."""
from pathlib import Path
import os, tempfile, shutil, threading, json, subprocess, re, math, sys
from urllib.request import urlopen, Request
import converter_core as core
import engines as e
from converter_core import Cancelled, run_command

VERSION='3.0.0'
DATA=Path(os.environ.get('UNIVERSAL_CONVERTER_DATA',Path.home()/'.universal_converter'))

def check_stop(stop):
    if stop.is_set(): raise Cancelled()

def publish(sources,target,stop,writer,overwrite=False):
    if not sources or not str(target).strip() or any(not str(p).strip() for p in sources): raise ValueError('Select source and output.')
    sources=[Path(p).resolve(strict=True) for p in sources]; target=Path(target).resolve()
    if not all(p.is_file() for p in sources) or target.is_dir(): raise ValueError('Input and output must be files.')
    if any(p==target or (target.exists() and os.path.samefile(p,target)) for p in sources): raise ValueError('Output cannot replace an input.')
    if target.exists() and not overwrite: raise FileExistsError(target)
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.uc3-',dir=target.parent) as td:
        part=Path(td)/('result'+target.suffix)
        check_stop(stop); writer(sources,part); check_stop(stop)
        if not part.is_file() or not part.stat().st_size: raise ValueError('No valid output produced.')
        if overwrite: os.replace(part,target)
        else: os.link(part,target)  # exclusive publication; never clobber a concurrent output
    return f'Converted: {target}'

def page_indices(spec,n):
    if not spec.strip(): return list(range(n))
    out=[]
    for token in spec.split(','):
        m=re.fullmatch(r'\s*(\d+)(?:\s*-\s*(\d+))?\s*',token)
        if not m: raise ValueError('Use page ranges like 1-3,5.')
        a,b=int(m[1]),int(m[2] or m[1]);
        if not 1<=a<=b<=n: raise ValueError('Page range outside document.')
        out.extend(range(a-1,b))
        if len(out)>100000: raise ValueError('Too many pages requested.')
    return out

def pdf_tool(operation,sources,target,stop,pages='',password='',new_password='',language='eng',overwrite=False):
    from pypdf import PdfReader, PdfWriter
    if Path(target).suffix.lower()!='.pdf': raise ValueError('Output must have a .pdf extension.')
    def write(srcs,dst):
        writer=PdfWriter()
        if operation=='OCR searchable PDF':
            import fitz
            if len(srcs)!=1: raise ValueError('OCR requires one PDF or image.')
            tess=core.executable('tesseract')
            if not tess and os.name=='nt':
                p=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Tesseract-OCR'/'tesseract.exe'; tess=str(p) if p.is_file() else None
            if not tess: raise RuntimeError('Tesseract OCR is required.')
            if not re.fullmatch(r'[A-Za-z0-9_+-]+',language): raise ValueError('Invalid OCR language.')
            with tempfile.TemporaryDirectory() as td:
                td=Path(td)
                with fitz.open(srcs[0]) as doc:
                    if doc.needs_pass and not doc.authenticate(password): raise ValueError('Incorrect PDF password.')
                    for i in page_indices(pages,len(doc)):
                        check_stop(stop); p=doc[i]; pix=p.get_pixmap(dpi=200,alpha=False)
                        img=td/'page.png'; pix.save(str(img)); base=td/f'page{i}'
                        run_command([tess,img,base,'-l',language,'pdf'],stop)
                        writer.append(str(base)+'.pdf')
                writer.write(dst)
            return
        if operation!='Merge PDFs' and len(srcs)!=1: raise ValueError('Choose exactly one PDF.')
        for source in srcs:
            reader=PdfReader(source)
            if reader.is_encrypted and not reader.decrypt(password): raise ValueError('Incorrect PDF password.')
            for i in page_indices(pages if operation=='Extract page range' else '',len(reader.pages)):
                check_stop(stop); writer.add_page(reader.pages[i])
        if operation=='Encrypt PDF':
            if not new_password: raise ValueError('Enter an output password.')
            writer.encrypt(new_password,algorithm='AES-256')
        elif operation not in {'Merge PDFs','Extract page range','Decrypt PDF'}: raise ValueError('Unknown PDF operation.')
        writer.write(dst)
    return publish(sources,target,stop,write,overwrite)

def split_pdf(source,folder,stop,pages='',password=''):
    from pypdf import PdfReader, PdfWriter
    src=Path(source).resolve(strict=True); folder=Path(folder).resolve(); folder.mkdir(parents=True,exist_ok=True)
    r=PdfReader(src)
    if r.is_encrypted and not r.decrypt(password): raise ValueError('Incorrect PDF password.')
    indices=page_indices(pages,len(r.pages)); outputs=[folder/f'{src.stem}_page_{i+1:04d}.pdf' for i in indices]
    if len(set(outputs))!=len(outputs) or any(p.exists() or p==src for p in outputs): raise ValueError('Duplicate pages or existing split outputs.')
    # Stage all pages first; remove newly published pages on error.
    created=[]
    with tempfile.TemporaryDirectory(dir=folder) as td:
        try:
            for i,p in zip(indices,outputs):
                check_stop(stop); w=PdfWriter(); w.add_page(r.pages[i]); w.write(Path(td)/p.name)
            for p in outputs:
                check_stop(stop); os.link(Path(td)/p.name,p); created.append(p)
        except BaseException:
            for p in created: p.unlink(missing_ok=True)
            raise
    return f'Converted: {len(outputs)} individual pages in {folder}'

# Native libarchive streams untrusted entries; never invoke extract-all.
_old_unpack=e.unpack_archive; _old_archive=e.archives; _old_type=e.archive_type

def archive_type(path):
    for suffix in ('7z','rar'):
        if path.name.lower().endswith('.'+suffix): return suffix
    return _old_type(path)

def unpack_archive(src,root,stop):
    if archive_type(src) not in {'7z','rar'}: return _old_unpack(src,root,stop)
    import native_archive
    native_archive.read(src,root,stop,e.safe_member,check_stop,e.MAX_ARCHIVE_BYTES,e.MAX_ARCHIVE_ENTRIES)

def archives(src,dst,ext,stop):
    if ext!='7z': return _old_archive(src,dst,ext,stop)
    import native_archive
    with tempfile.TemporaryDirectory() as td:
        root=Path(td); unpack_archive(src,root,stop); native_archive.write7z(root,dst,stop,check_stop)

_old_models=e.models

def models(src,dst,ext,stop):
    if src.suffix.lower() not in {'.fbx','.blend'} and ext not in {'fbx','blend'}: return _old_models(src,dst,ext,stop)
    blender=core.executable('blender')
    if not blender and os.name=='nt':
        candidates=sorted((Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Blender Foundation').glob('Blender */blender.exe'),reverse=True); blender=str(candidates[0]) if candidates else None
    if not blender: raise RuntimeError('Blender 4.x+ required for FBX/BLEND.')
    script=Path(__file__).with_name('blender_bridge.py')
    run_command([blender,'--background','--factory-startup','--disable-autoexec','--python-exit-code','1','--python',script,'--',src,dst],stop)

def install_extensions():
    e.archive_type=archive_type; e.unpack_archive=unpack_archive; e.archives=archives; e.models=models
    for name in ('7z','rar'): e.INPUTS['Archives'].add(name)
    if '7z' not in e.FORMATS['Archives']: e.FORMATS['Archives'].append('7z')
    e.INPUTS['3D models'].update({'fbx','blend'})
    for x in ('fbx','blend'):
        if x not in e.FORMATS['3D models']: e.FORMATS['3D models'].append(x)

def target_compress(src,target,limit,stop,overwrite=False):
    src=Path(src); ext=Path(target).suffix.lower(); limit=int(limit)
    if limit<1024: raise ValueError('Target must be at least 1 KiB.')
    def write(srcs,dst):
        source=srcs[0]
        if ext in {'.jpg','.jpeg','.webp'}:
            from PIL import Image,ImageOps
            with Image.open(source) as raw:
                im=ImageOps.exif_transpose(raw).convert('RGBA')
                if ext!='.webp':
                    bg=Image.new('RGB',im.size,'white'); bg.paste(im,mask=im.getchannel('A')); im=bg
                # Try multiple scales; binary search is best effort, final byte check is strict.
                for _ in range(12):
                    lo,hi=5,95; best=None
                    while lo<=hi:
                        check_stop(stop); q=(lo+hi)//2; im.save(dst,format='WEBP' if ext=='.webp' else 'JPEG',quality=q)
                        if dst.stat().st_size<=limit: best=dst.read_bytes(); lo=q+1
                        else: hi=q-1
                    if best is not None: dst.write_bytes(best); return
                    if min(im.size)<=1: break
                    im=im.resize(tuple(max(1,int(v*.75)) for v in im.size),Image.Resampling.LANCZOS)
            raise ValueError('Target size not achievable.')
        if ext not in {'.mp4','.webm'}: raise ValueError('Choose JPG, WEBP, MP4 or WEBM.')
        ff=e.need('ffmpeg'); probe=e.need('ffprobe')
        data=json.loads(subprocess.check_output([probe,'-v','error','-show_format','-show_streams','-of','json',str(source)],timeout=30)); duration=float(data['format']['duration'])
        if not math.isfinite(duration) or duration<=0: raise ValueError('Invalid video duration.')
        audio=any(s['codec_type']=='audio' for s in data['streams']); total=limit*8/duration; ab=min(96000,int(total*.22)) if audio else 0
        bitrate=int(total*.92-ab)
        if bitrate<10000 or (audio and ab<8000): raise ValueError('Target too small for video duration.')
        codec='libx264' if ext=='.mp4' else 'libvpx-vp9'; ac='aac' if ext=='.mp4' else 'libopus'
        for attempt in range(5):
            check_stop(stop); args=[ff,'-v','error','-nostdin','-y','-i',source,'-map','0:v:0','-c:v',codec,'-b:v',str(bitrate),'-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2','-pix_fmt','yuv420p']
            args+=['-map','0:a:0?','-c:a',ac,'-b:a',str(ab)] if audio else ['-an']
            run_command(args+[dst],stop)
            size=dst.stat().st_size
            if size<=limit: return
            bitrate=int(bitrate*min(.85,limit/size*.9))
            if bitrate<10000: break
        raise ValueError('Encoder could not meet target; increase size or reduce duration/resolution.')
    return publish([src],target,stop,write,overwrite)

def preview(path,stop):
    from PIL import Image,ImageOps
    path=Path(path).resolve(strict=True)
    try:
        try:
            from pillow_heif import register_heif_opener
            register_heif_opener()
        except ImportError: pass
        with Image.open(path) as im: result=ImageOps.exif_transpose(im).convert('RGB'); result.thumbnail((720,420)); return result
    except (OSError,ValueError): pass
    if path.suffix.lower()=='.pdf':
        import fitz
        with fitz.open(path) as doc:
            pix=doc[0].get_pixmap(matrix=fitz.Matrix(.8,.8),alpha=False); im=Image.frombytes('RGB',(pix.width,pix.height),pix.samples); im.thumbnail((720,420)); return im
    with tempfile.TemporaryDirectory() as td:
        dst=Path(td)/'frame.png'; run_command([e.need('ffmpeg'),'-v','error','-nostdin','-i',path,'-frames:v','1','-vf',r'scale=min(720\,iw):min(420\,ih):force_original_aspect_ratio=decrease',dst],stop)
        with Image.open(dst) as im: return im.copy()

def check_release(repo,current=VERSION):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo): raise ValueError('Enter GitHub owner/repository.')
    with urlopen(Request('https://api.github.com/repos/'+repo+'/releases/latest',headers={'User-Agent':'UniversalConverter/3','Accept':'application/vnd.github+json'}),timeout=10) as response:
        data=json.loads(response.read(1024*1024))
    def version(s):
        m=re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)',s)
        if not m: raise ValueError('Release must use a stable semantic version tag.')
        return tuple(map(int,m.groups()))
    tag=data['tag_name']; return ('Update available' if version(tag)>version(current) else 'Up to date')+f' | {tag}\nhttps://github.com/{repo}/releases/latest'

def video_preview_frames(path,stop,seconds=8):
    """Bounded, silent animated video preview; decode up to 48 frames."""
    from PIL import Image
    source=Path(path).resolve(strict=True)
    with tempfile.TemporaryDirectory() as td:
        out=Path(td)/'frame-%04d.jpg'; run_command([e.need('ffmpeg'),'-v','error','-nostdin','-i',source,'-t',str(max(1,min(8,int(seconds)))),'-an','-vf',r'fps=6,scale=min(640\,iw):min(360\,ih):force_original_aspect_ratio=decrease','-frames:v','48','-q:v','5',out],stop)
        frames=[]
        for p in sorted(Path(td).glob('frame-*.jpg')):
            check_stop(stop)
            with Image.open(p) as im: frames.append(im.copy())
        if not frames: raise ValueError('No video frames produced.')
        return frames
