import math, tempfile, threading, unittest, subprocess, sys
from pathlib import Path
from universal_converter import *

class Tests(unittest.TestCase):
    def test_units(self):
        cases=[(1,'Length','mi','km',1.609344),(32,'Temperature','°F','°C',0),(0,'Temperature','°C','K',273.15),(1,'Digital storage','GiB','MB',1073.741824),(1,'Volume','US gallon','L',3.785411784),(60,'Speed','mph','km/h',96.56064),(5,'Fuel economy','L/100 km','mpg (US)',47.0429166666666),(1,'Mass','lb','kg',.45359237)]
        for val,cat,a,b,expected in cases:
            with self.subTest(cat=cat): self.assertAlmostEqual(convert_units(val,cat,a,b),expected,places=8)
        with self.assertRaises(ValueError): convert_units(-1,'Temperature','K','°C')
        with self.assertRaises(ValueError): clean_ext('../png')
    def test_images(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); src=p/'source.png'; Image.new('RGBA',(41,27),(10,100,230,120)).save(src); original=src.read_bytes()
            for ext in ['jpg','webp','bmp','tiff','gif','ico']:
                with self.subTest(ext=ext):
                    out=p/('output.'+ext); self.assertEqual(convert_one('Image',src,out,ext,90,True,threading.Event()),'Converted')
                    with Image.open(out) as im: self.assertGreater(im.width,0)
            self.assertEqual(convert_one('Image',src,p/'output.jpg','jpg',90,True,threading.Event()),'Skipped (already exists)')
            self.assertEqual(convert_one('Image',src,src,'png',90,True,threading.Event(),overwrite=True),'Skipped (same as source)'); self.assertEqual(src.read_bytes(),original)
            gif=p/'animated.gif'; a=Image.new('RGB',(16,16),'red'); b=Image.new('RGB',(16,16),'blue'); a.save(gif,save_all=True,append_images=[b],duration=100,loop=0)
            out=p/'animated.webp'; convert_one('Image',gif,out,'webp',90,True,threading.Event())
            with Image.open(out) as im: self.assertEqual(im.n_frames,2)
            out=p/'still.png'; convert_one('Image',gif,out,'png',90,True,threading.Event())
            with Image.open(out) as im: self.assertEqual(getattr(im,'n_frames',1),1)
    @unittest.skipUnless(executable('ffmpeg'),'FFmpeg missing')
    def test_video(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); src=p/'source.mp4'; ff=executable('ffmpeg')
            subprocess.run([ff,'-v','error','-y','-f','lavfi','-i','testsrc2=size=160x120:rate=25','-f','lavfi','-i','sine=frequency=500:sample_rate=44100','-t','0.5','-c:v','libx264','-c:a','aac',str(src)],check=True)
            for ext in ['webm','avi','mkv','mov','mpg','gif','wmv','ogv','3gp','ts']:
                with self.subTest(ext=ext):
                    dst=p/('out.'+ext); self.assertEqual(convert_one('Video',src,dst,ext,80,True,threading.Event()),'Converted')
                    subprocess.run([ff,'-v','error','-i',str(dst),'-f','null','-'],check=True)
            stop=threading.Event(); stop.set()
            with self.assertRaises(Cancelled): convert_one('Video',src,p/'cancel.mkv','mkv',80,True,stop)
            self.assertFalse((p/'cancel.mkv').exists())
    def test_scan(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); (p/'a.HEIC').touch(); (p/'b.MP4').touch(); (p/'Converted').mkdir(); (p/'Converted'/'a.png').touch(); (p/'sub').mkdir(); (p/'sub'/'b.jpg').touch()
            self.assertEqual(len(scan(p,'Image',True,p/'Converted')),2); self.assertEqual(len(scan(p,'Video',True)),1)

if __name__=='__main__': unittest.main(verbosity=2)
