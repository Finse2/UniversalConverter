"""Minimal streaming libarchive binding for 7z/RAR. Never extracts paths itself."""
import ctypes as C, ctypes.util, os, stat
from pathlib import Path

def library():
    paths=[os.environ.get('LIBARCHIVE'),ctypes.util.find_library('archive')]
    if os.name=='nt':
        paths+=['archive.dll','libarchive-13.dll','libarchive.dll',r'C:\msys64\ucrt64\bin\libarchive-13.dll',r'C:\msys64\mingw64\bin\libarchive-13.dll']
    for p in paths:
        if p:
            try:
                if os.name=='nt' and Path(p).is_absolute():
                    with os.add_dll_directory(str(Path(p).parent)): return C.CDLL(p)
                return C.CDLL(p)
            except OSError: pass
    raise RuntimeError('Native libarchive not found. See README for installation and LIBARCHIVE environment variable.')

def bind():
    a=library(); P=C.c_void_p; I=C.c_int; S=C.c_char_p; W=C.c_wchar_p; N=C.c_size_t; L=C.c_int64; Z=C.c_ssize_t
    def fn(name,restype,*args):
        f=getattr(a,name); f.restype=restype; f.argtypes=list(args)
    fn('archive_error_string',S,P)
    fn('archive_read_new',P); fn('archive_read_support_filter_all',I,P); fn('archive_read_support_format_all',I,P); fn('archive_read_open_filename',I,P,S,N); fn('archive_read_open_filename_w',I,P,W,N)
    fn('archive_read_next_header',I,P,C.POINTER(P)); fn('archive_read_data',Z,P,P,N); fn('archive_read_free',I,P)
    fn('archive_entry_pathname_utf8',S,P); fn('archive_entry_pathname',S,P); fn('archive_entry_filetype',I,P); fn('archive_entry_hardlink',S,P); fn('archive_entry_symlink',S,P); fn('archive_entry_is_encrypted',I,P)
    fn('archive_write_new',P); fn('archive_write_set_format_7zip',I,P); fn('archive_write_open_filename',I,P,S); fn('archive_write_open_filename_w',I,P,W); fn('archive_write_header',I,P,P); fn('archive_write_data',Z,P,P,N); fn('archive_write_finish_entry',I,P); fn('archive_write_close',I,P); fn('archive_write_free',I,P)
    fn('archive_entry_new',P); fn('archive_entry_free',None,P); fn('archive_entry_set_pathname_utf8',None,P,S); fn('archive_entry_set_filetype',None,P,I); fn('archive_entry_set_perm',None,P,I); fn('archive_entry_set_size',None,P,L)
    return a

def verify(a,h,status):
    if status<0: raise ValueError((a.archive_error_string(h) or b'Libarchive operation failed').decode('utf-8','replace'))
    return status

def read(src,root,stop,safe_member,check_stop,max_bytes,max_entries):
    a=bind(); h=a.archive_read_new(); seen=set(); budget=max_bytes
    if not h: raise MemoryError('archive allocation failed')
    try:
        verify(a,h,a.archive_read_support_filter_all(h)); verify(a,h,a.archive_read_support_format_all(h)); verify(a,h,a.archive_read_open_filename_w(h,str(src),65536) if os.name=='nt' else a.archive_read_open_filename(h,os.fsencode(src),65536))
        entry=C.c_void_p(); buf=C.create_string_buffer(1024*1024)
        while True:
            check_stop(stop); rc=a.archive_read_next_header(h,C.byref(entry))
            if rc==1: break
            verify(a,h,rc)
            raw=a.archive_entry_pathname_utf8(entry) or a.archive_entry_pathname(entry)
            if not raw: raise ValueError('Missing archive entry name.')
            name=raw.decode('utf-8','strict'); target=safe_member(root,name); key=str(target).casefold()
            if key in seen or len(seen)>=max_entries: raise ValueError('Duplicate or too many archive entries.')
            seen.add(key)
            if a.archive_entry_hardlink(entry) or a.archive_entry_symlink(entry) or a.archive_entry_is_encrypted(entry)>0: raise ValueError('Links/encrypted archives are unsupported.')
            typ=a.archive_entry_filetype(entry)
            if typ==stat.S_IFDIR: target.mkdir(parents=True,exist_ok=True)
            elif typ==stat.S_IFREG:
                target.parent.mkdir(parents=True,exist_ok=True)
                with target.open('xb') as f:
                    while True:
                        check_stop(stop); n=verify(a,h,a.archive_read_data(h,buf,len(buf)))
                        if not n: break
                        budget-=n
                        if budget<0: raise ValueError('Archive exceeds expanded size limit.')
                        f.write(buf.raw[:n])
            else: raise ValueError('Archive links/special entries are unsupported.')
    finally: a.archive_read_free(h)

def write7z(root,dst,stop,check_stop):
    a=bind(); h=a.archive_write_new()
    if not h: raise MemoryError('archive allocation failed')
    try:
        verify(a,h,a.archive_write_set_format_7zip(h)); verify(a,h,a.archive_write_open_filename_w(h,str(dst)) if os.name=='nt' else a.archive_write_open_filename(h,os.fsencode(dst)))
        for p in sorted(root.rglob('*')):
            check_stop(stop); entry=a.archive_entry_new()
            if not entry: raise MemoryError('entry allocation failed')
            try:
                a.archive_entry_set_pathname_utf8(entry,p.relative_to(root).as_posix().encode()); a.archive_entry_set_filetype(entry,stat.S_IFDIR if p.is_dir() else stat.S_IFREG); a.archive_entry_set_perm(entry,0o755 if p.is_dir() else 0o644); a.archive_entry_set_size(entry,0 if p.is_dir() else p.stat().st_size)
                verify(a,h,a.archive_write_header(h,entry))
                if p.is_file():
                    with p.open('rb') as f:
                        while chunk:=f.read(1024*1024):
                            check_stop(stop); n=verify(a,h,a.archive_write_data(h,chunk,len(chunk)))
                            if n!=len(chunk): raise ValueError('Short archive write.')
                verify(a,h,a.archive_write_finish_entry(h))
            finally: a.archive_entry_free(entry)
        verify(a,h,a.archive_write_close(h))
    finally: a.archive_write_free(h)
