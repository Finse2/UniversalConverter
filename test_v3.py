import unittest, tempfile, threading, queue, zipfile, shutil, os, json
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
from pypdf import PdfReader,PdfWriter
import converter_core as core, engines as e, v3_engine as v, job_queue as j, plugin_api, native_archive

class V3Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.p=Path(self.tmp.name); self.stop=threading.Event()
    def tearDown(self): self.tmp.cleanup()
    def pdf(self,name='a.pdf',n=3):
        w=PdfWriter()
        for _ in range(n): w.add_blank_page(100,100)
        p=self.p/name; w.write(p); return p
    def test_pdf_merge_extract_split(self):
        a=self.pdf(); b=self.pdf('b.pdf',2); c=self.p/'merged.pdf'
        v.pdf_tool('Merge PDFs',[a,b],c,self.stop); self.assertEqual(len(PdfReader(c).pages),5)
        d=self.p/'range.pdf'; v.pdf_tool('Extract page range',[c],d,self.stop,'2-3,5'); self.assertEqual(len(PdfReader(d).pages),3)
        out=self.p/'split'; v.split_pdf(c,out,self.stop,'1-2'); self.assertEqual(len(list(out.glob('*.pdf'))),2)
        with self.assertRaises(ValueError): v.split_pdf(c,out,self.stop,'1-2')
    def test_pdf_password(self):
        a=self.pdf(); b=self.p/'locked.pdf'; c=self.p/'unlocked.pdf'; v.pdf_tool('Encrypt PDF',[a],b,self.stop,new_password='test secret'); self.assertTrue(PdfReader(b).is_encrypted)
        with self.assertRaises(ValueError): v.pdf_tool('Decrypt PDF',[b],c,self.stop,password='bad')
        self.assertFalse(c.exists()); v.pdf_tool('Decrypt PDF',[b],c,self.stop,password='test secret'); self.assertEqual(len(PdfReader(c).pages),3)
    @unittest.skipUnless(shutil.which('tesseract'),'Tesseract unavailable')
    def test_pdf_ocr(self):
        from PIL import ImageFont
        im=Image.new('RGB',(1400,450),'white'); d=ImageDraw.Draw(im); font=ImageFont.load_default(size=85); d.text((40,80),'UNIVERSAL CONVERTER',font=font,fill='black'); p=self.p/'scan.pdf'; im.save(p,'PDF',resolution=200)
        out=self.p/'ocr.pdf'; v.pdf_tool('OCR searchable PDF',[p],out,self.stop); self.assertIn('UNIVERSAL',PdfReader(out).pages[0].extract_text().upper())
    def test_page_range_validation(self):
        for x in ('0','3-1','1,6','abc','1-2-3'):
            with self.assertRaises(ValueError): v.page_indices(x,5)
    def test_native_7z_roundtrip(self):
        try: native_archive.bind()
        except (RuntimeError,AttributeError) as ex: self.skipTest(str(ex))
        v.install_extensions(); a=self.p/'a.zip'; b=self.p/'b.7z'; c=self.p/'c.zip'
        with zipfile.ZipFile(a,'w') as z: z.writestr('folder/a.txt','hello'); z.writestr('é.txt','hi')
        e.batch_convert('Archives',a,b,'7z',stop=self.stop); e.batch_convert('Archives',b,c,'zip',stop=self.stop)
        with zipfile.ZipFile(c) as z: self.assertEqual(z.read('folder/a.txt'),b'hello'); self.assertEqual(z.read('é.txt'),b'hi')
    def test_native_7z_expansion_limit(self):
        try: native_archive.bind()
        except (RuntimeError,AttributeError) as ex: self.skipTest(str(ex))
        root=self.p/'input'; root.mkdir(); (root/'file').write_bytes(b'x'*4096); a=self.p/'a.7z'; native_archive.write7z(root,a,self.stop,v.check_stop); out=self.p/'out'; out.mkdir()
        with self.assertRaises(ValueError): native_archive.read(a,out,self.stop,e.safe_member,v.check_stop,100,10)
    def test_target_image_and_preview(self):
        src=self.p/'noise.png'; Image.effect_noise((900,700),80).convert('RGB').save(src); dst=self.p/'small.jpg'; v.target_compress(src,dst,20000,self.stop); self.assertLessEqual(dst.stat().st_size,20000); im=v.preview(dst,self.stop); self.assertLessEqual(im.width,720)
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg unavailable')
    def test_target_video_preview_codec(self):
        src=self.p/'video.mp4'; core.run_command([shutil.which('ffmpeg'),'-v','error','-f','lavfi','-i','testsrc2=size=160x120:rate=15','-t','2','-c:v','libx264',src],self.stop)
        dst=self.p/'small.mp4'; v.target_compress(src,dst,70000,self.stop); self.assertLessEqual(dst.stat().st_size,70000); self.assertEqual(v.preview(dst,self.stop).width,160); self.assertGreater(len(v.video_preview_frames(dst,self.stop,1)),1); self.assertIn(j.smart_codec('mp4'),['Recommended','Auto (FFmpeg defaults)'])
    def test_queue_parallel_and_history(self):
        inputs=[]
        for n in range(5):
            p=self.p/f'{n}.png'; Image.new('RGB',(40,40),(n,0,0)).save(p); inputs.append(p)
        s=j.Store(self.p/'jobs.db'); items=s.add(j.plan('Image',inputs,None,self.p/'out','jpg',80,False)); events=queue.Queue(); self.assertTrue(j.BATCH_LOCK.acquire(False)); j.dispatch(s,items,3,self.stop,events); self.assertTrue(all(x[3]=='Converted' for x in s.list())); self.assertEqual(len(list((self.p/'out').glob('*.jpg'))),5)
        s.set(items[0][0],'Running'); s2=j.Store(self.p/'jobs.db'); s2.recover(); self.assertEqual([x[3] for x in s2.list() if x[0]==items[0][0]],['Interrupted']); retry=s2.retry([items[0][0]]); self.assertFalse(retry[0][1]['overwrite']); self.assertTrue(j.BATCH_LOCK.acquire(False)); j.dispatch(s2,retry,2,self.stop,events); self.assertIn('Skipped',[x[3] for x in s2.list()])
    def test_queue_cancellation_and_collision(self):
        a=self.p/'x.png'; b=self.p/'x.jpg'; Image.new('RGB',(10,10)).save(a); Image.new('RGB',(10,10)).save(b); before=b.read_bytes(); specs=j.plan('Image',[a,b],None,self.p,'jpg',80,True); self.assertEqual(len({s['target'] for s in specs}),2); self.assertNotIn(str(b),[s['target'] for s in specs]); s=j.Store(self.p/'q.db'); items=s.add(specs); self.stop.set(); self.assertTrue(j.BATCH_LOCK.acquire(False)); j.dispatch(s,items,2,self.stop,queue.Queue()); self.assertTrue(all(x[3]=='Cancelled' for x in s.list())); self.assertEqual(b.read_bytes(),before)
    def test_plugin_and_source_protection(self):
        src=self.p/'a.txt'; src.write_text('hello'); dst=self.p/'out.txt'; m=plugin_api.load(Path(__file__).parent/'plugins/example_uppercase.py'); plugin_api.convert(m,src,dst,self.stop); self.assertEqual(dst.read_text(),'HELLO'); self.assertEqual(src.read_text(),'hello')
        with self.assertRaises(ValueError): plugin_api.convert(m,src,src,self.stop)
        with self.assertRaises(FileExistsError): plugin_api.convert(m,src,dst,self.stop)
    def test_update_check_mock(self):
        import io
        with patch.object(v,'urlopen',return_value=io.BytesIO(b'{"tag_name":"v3.1.0"}')): self.assertIn('Update available',v.check_release('owner/project'))
        with self.assertRaises(ValueError): v.check_release('https://bad')
    def test_cancelled_output(self):
        a=self.pdf(); out=self.p/'b.pdf'; self.stop.set()
        with self.assertRaises(core.Cancelled): v.pdf_tool('Merge PDFs',[a],out,self.stop)
        self.assertFalse(out.exists())

if __name__=='__main__': unittest.main()
