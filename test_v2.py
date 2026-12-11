import unittest,tempfile,threading,subprocess,zipfile,tarfile,os,json
from pathlib import Path
from decimal import Decimal
from PIL import Image
import engines as e
from converter_core import executable,Cancelled

class V2Tests(unittest.TestCase):
    def setUp(self): self.tmp=tempfile.TemporaryDirectory(); self.p=Path(self.tmp.name)
    def tearDown(self): self.tmp.cleanup()
    def convert(self,kind,src,ext,**opts):
        target=self.p/('out.'+ext); note=e.batch_convert(kind,src,target,ext,**opts); self.assertTrue(note.startswith('Converted')); self.assertTrue(target.is_file()); return target
    def test_numbers_and_text(self):
        self.assertEqual(e.number_convert('255',10,16),'FF'); self.assertEqual(e.number_convert('-FF',16,2),'-11111111'); self.assertEqual(e.number_convert('ZZ',36,10),'1295')
        for a,b in [('Base64 encode','Base64 decode'),('Hex encode','Hex decode'),('URL encode','URL decode')]: self.assertEqual(e.text_transform(e.text_transform('Hola 世界 ñ',a),b),'Hola 世界 ñ')
        self.assertEqual(e.text_transform('abc','SHA-256'),'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')
    def test_text_file(self):
        src=self.p/'in.txt'; src.write_text('ñ\r\n',encoding='cp1252',newline=''); dst=self.convert('Text files',src,'utf-8',source_encoding='cp1252'); self.assertEqual(dst.read_bytes(),'ñ\r\n'.encode())
    def test_currency(self):
        rates=e.parse_rates(b'<root><Cube time="2026-12-09"><Cube currency="USD" rate="1.2"/><Cube currency="GBP" rate="0.8"/></Cube></root>'); self.assertEqual(e.currency('120','USD','GBP',rates),Decimal(80)); self.assertEqual(e.currency('10','A','B',manual='2.5'),Decimal(25))
    def test_archive_roundtrip(self):
        src=self.p/'in.zip'
        with zipfile.ZipFile(src,'w') as z: z.writestr('folder/a.txt','hello'); z.writestr('b.bin',b'\x00\x01')
        dst=self.convert('Archives',src,'tar.gz'); dst2=self.p/'round.zip'; e.batch_convert('Archives',dst,dst2,'zip');
        with zipfile.ZipFile(dst2) as z: self.assertEqual(z.read('folder/a.txt'),b'hello'); self.assertEqual(z.read('b.bin'),b'\x00\x01')
    def test_archive_unsafe(self):
        src=self.p/'evil.zip'
        with zipfile.ZipFile(src,'w') as z: z.writestr('../outside','no')
        with self.assertRaises(ValueError): self.convert('Archives',src,'tar')
        self.assertFalse((self.p/'out.tar').exists())
    def test_single_archive(self):
        import gzip
        src=self.p/'file.txt.gz'
        with gzip.open(src,'wb') as f: f.write(b'abc')
        dst=self.convert('Archives',src,'xz'); import lzma
        with lzma.open(dst,'rb') as f: self.assertEqual(f.read(),b'abc')
    def test_image_compression_and_identification(self):
        src=self.p/'image.png'; Image.new('RGBA',(200,100),'red').save(src); dst=self.convert('Image compression',src,'webp',maxdim=50)
        with Image.open(dst) as im: self.assertEqual(im.size,(50,25))
        self.assertEqual(e.identify(src)['detected'],'PNG'); self.assertEqual(e.identify(dst)['detected'],'WEBP')
    def test_protection(self):
        src=self.p/'file.txt'; src.write_text('original'); self.assertTrue(e.batch_convert('Text files',src,src,'utf-8',overwrite=True).startswith('Skipped')); stop=threading.Event(); stop.set()
        with self.assertRaises(Cancelled): e.batch_convert('Text files',src,self.p/'cancel.txt','utf-8',stop=stop)
        self.assertEqual(src.read_text(),'original'); self.assertFalse((self.p/'cancel.txt').exists())
    def test_3d(self):
        import trimesh
        src=self.p/'mesh.stl'; trimesh.creation.box().export(src)
        for ext in ['glb','ply','obj','off']:
            dst=self.convert('3D models',src,ext); self.assertFalse(trimesh.load(dst,force='scene').is_empty)
    @unittest.skipUnless(executable('pandoc'),'Pandoc missing')
    def test_pandoc(self):
        src=self.p/'test.md'; src.write_text('# Hello\n\nWorld',encoding='utf-8'); dst=self.convert('Documents',src,'docx'); self.assertTrue(zipfile.is_zipfile(dst)); self.assertEqual(e.identify(dst)['detected'],'DOCX family')
    @unittest.skipUnless(e.office_exe(),'LibreOffice missing')
    def test_office_pdf(self):
        src=self.p/'text.txt'; src.write_text('Test document',encoding='utf-8'); dst=self.convert('Documents',src,'pdf'); self.assertEqual(e.identify(dst)['detected'],'PDF'); txt=self.p/'extracted.txt'; e.batch_convert('Documents',dst,txt,'txt'); self.assertIn('Test document',txt.read_text())
    @unittest.skipUnless(executable('ffmpeg'),'FFmpeg missing')
    def test_audio_video_metadata(self):
        ff=executable('ffmpeg'); src=self.p/'video.mp4'; subprocess.run([ff,'-v','error','-y','-f','lavfi','-i','testsrc2=size=160x120:rate=25','-f','lavfi','-i','sine=frequency=500:sample_rate=44100','-t','0.5','-c:v','libx264','-c:a','aac',str(src)],check=True)
        for ext in ['mp3','wav','flac','opus','m4a']:
            dst=self.convert('Audio',src,ext); subprocess.run([ff,'-v','error','-i',str(dst),'-f','null','-'],check=True)
        dst=self.convert('Video compression',src,'mp4',maxdim=60); self.assertIn('media',e.identify(dst)); meta=self.p/'meta.mp4'; e.edit_metadata(src,meta,{'title':'Test title'},True,False,threading.Event()); self.assertTrue(meta.is_file())
        if not executable('exiftool'): self.assertEqual(e.identify(meta)['media']['format']['tags']['title'],'Test title')

if __name__=='__main__': unittest.main(verbosity=2)
