"""Durable job store and bounded parallel dispatcher. No Tk calls in workers."""
import sqlite3, json, threading, uuid, os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import converter_core as core
import engines as e
import v3_engine as v

BATCH_LOCK=threading.Lock()

def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
class Store:
    def __init__(self,path):
        self.path=Path(path); self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as c:
            c.execute('CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, created TEXT, updated TEXT, status TEXT, spec TEXT, message TEXT)')
    def connect(self): return sqlite3.connect(self.path,timeout=20)
    def add(self,specs):
        rows=[(uuid.uuid4().hex,now(),now(),'Queued',json.dumps(s),'') for s in specs]
        with self.connect() as c: c.executemany('INSERT INTO jobs VALUES (?,?,?,?,?,?)',rows)
        return [(r[0],s) for r,s in zip(rows,specs)]
    def set(self,id,status,message=''):
        with self.connect() as c: c.execute('UPDATE jobs SET status=?, message=?, updated=? WHERE id=?',(status,message,now(),id))
    def list(self):
        with self.connect() as c: return [(i,t,u,st,json.loads(s),m) for i,t,u,st,s,m in c.execute('SELECT * FROM jobs ORDER BY created DESC,rowid DESC')]
    def recover(self):
        with self.connect() as c: c.execute("UPDATE jobs SET status='Interrupted',message='Previous application exited before completion',updated=? WHERE status='Running'",(now(),))
    def retry(self,ids):
        selected=set(ids); jobs=[]
        with self.connect() as c:
            for i,_,_,st,s,_ in self.list():
                if i in selected and st in {'Queued','Interrupted','Cancelled','Failed'}:
                    # No overwrite on retries: a crash might have occurred after publication.
                    s['overwrite']=False; c.execute("UPDATE jobs SET status='Queued',spec=?,updated=? WHERE id=?",(json.dumps(s),now(),i)); jobs.append((i,s))
        return jobs
    def clear_finished(self):
        with self.connect() as c: c.execute("DELETE FROM jobs WHERE status IN ('Converted','Skipped','Failed','Cancelled')")

def pathkey(p): return os.path.normcase(str(Path(p).resolve()))
def plan(kind,files,folder,dest,ext,quality,overwrite,**opts):
    originals={pathkey(p) for p in files}; reserved=set(); output=[]
    for src in dict.fromkeys(Path(p).resolve() for p in files):
        rel=src.relative_to(folder) if folder and src.is_relative_to(folder) else Path(src.name)
        name=rel.name if kind=='Text files' else (e.archive_stem(rel) if kind=='Archives' else rel.stem)+'.'+ext
        target=dest/rel.parent/name; base=target; n=2
        while pathkey(target) in reserved or pathkey(target) in originals or (target.exists() and any(Path(p).exists() and os.path.samefile(p,target) for p in files)):
            target=base.with_name(f'{base.stem}_{n}{base.suffix}'); n+=1
        reserved.add(pathkey(target)); output.append(dict(kind=kind,src=str(src),target=str(target),ext=ext,quality=quality,overwrite=overwrite,**opts))
    return output

def execute(spec,stop):
    s=spec.copy(); kind=s.pop('kind'); src=Path(s.pop('src')); dst=Path(s.pop('target')); ext=s.pop('ext'); q=s.pop('quality'); over=s.pop('overwrite',False)
    if kind in {'Image','Video'}:
        codec=s.get('codec','Recommended')
        if kind=='Video' and codec=='Smart compatibility': codec=smart_codec(ext)
        return core.convert_one(kind,src,dst,ext,q,s.get('keep',True),stop,codec,s.get('audio',True),over)
    return e.batch_convert(kind,src,dst,ext,q,stop,over,**s)

def smart_codec(ext):
    # Prefer the curated compatible codec only if the installed FFmpeg exposes it.
    import subprocess
    codec=core.VIDEO.get(ext,(None,None,None))[1]
    if not codec: return 'Auto (FFmpeg defaults)'
    ff=core.executable('ffmpeg')
    if not ff: return 'Recommended'
    try:
        out=subprocess.check_output([ff,'-hide_banner','-encoders'],stderr=subprocess.STDOUT,timeout=10).decode(errors='replace')
        return 'Recommended' if any(len(line.split())>1 and line.split()[1]==codec for line in out.splitlines()) else 'Auto (FFmpeg defaults)'
    except (OSError,subprocess.SubprocessError): return 'Recommended'

def dispatch(store,jobs,workers,stop,events):
    counts={'Converted':0,'Skipped':0,'Failed':0,'Cancelled':0}
    # Preflight resumed job sets as well as new batches. Never allow one job to replace another input.
    def work(id,s):
        try:
            if stop.is_set(): raise core.Cancelled()
            if not safe[id]: raise ValueError('Output conflicts with a source or another job.')
            store.set(id,'Running'); msg=execute(s,stop); st='Converted' if msg.startswith('Converted') else 'Skipped'
        except core.Cancelled: st,msg='Cancelled','Cancelled before publication'
        except Exception as ex: st,msg='Failed',str(ex)
        store.set(id,st,msg); return st,f"{Path(s['src']).name} → {Path(s['target']).name}: {msg}"
    try:
        sources={pathkey(s['src']) for _,s in jobs}; seen=set(); safe={}
        for id,s in jobs:
            key=pathkey(s['target']); conflict=key in sources or key in seen
            if not conflict and Path(s['target']).exists():
                conflict=any(Path(p).exists() and os.path.samefile(p,s['target']) for p in sources)
            safe[id]=not conflict; seen.add(key)
        with ThreadPoolExecutor(max_workers=max(1,min(8,int(workers)))) as pool:
            futures=[pool.submit(work,id,s) for id,s in jobs]
            for i,f in enumerate(as_completed(futures),1):
                st,msg=f.result(); counts[st]+=1; events.put(('log',msg)); events.put(('progress',i,len(jobs)))
    except Exception as ex: events.put(('log','Queue error: '+str(ex)))
    finally: BATCH_LOCK.release(); events.put(('done',counts,stop.is_set()))
