"""Runnable tests use procedural images only, no personal sample files."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree.ElementTree import fromstring
from zipfile import ZipFile
import io

import numpy as np
from PIL import Image

from app_service import read_display, save_ora, save_zip, save_background, propose, overlaps
from manual_core import extract


class WorkflowTests(unittest.TestCase):
    def test_layout_goldens(self):
        with TemporaryDirectory() as d:
            d=Path(d)
            input=d/'图片输入.jpg'
            im=Image.new('RGB',(240,200),(110,140,172))
            im.paste((180,45,80),(90,62,172,136))
            im.save(input)
            image=read_display(input)
            out=d/'output'
            doc=extract(image,out,[(90,62,172,136)])
            self.assertEqual(doc['canvas'],[240,200])
            self.assertEqual(len(doc['slots']),1)
            self.assertEqual(doc['slots'][0]['bbox'],[90,62,82,74])
            preview=np.array(Image.open(out/'template.png'))
            self.assertTrue((preview[62:136,90:172]==255).all())
            original=np.array(image)
            self.assertTrue((preview[:50]==original[:50]).all())
            back=np.asarray(Image.open(out/'background.png'))
            self.assertFalse(back[62:136,90:172].any())
            self.assertTrue(np.array_equal(back[:50,:,:3],original[:50]))
            save_background(out,d/'底板.png')
            self.assertTrue(np.array_equal(np.asarray(Image.open(d/'底板.png')),back))
            with (out/'do-not-export.jpg').open('wb') as f:
                f.write(b'never packaged')
            save_zip(out,d/'图层.zip')
            with ZipFile(d/'图层.zip') as z:
                self.assertIsNone(z.testzip())
                self.assertIn('manifest.json',z.namelist())
                self.assertNotIn('do-not-export.jpg',z.namelist())
                self.assertNotIn(input.name,z.namelist())
                self.assertEqual(json.loads(z.read('manifest.json')),doc)
            save_ora(out,d/'设计.ora')
            with ZipFile(d/'设计.ora') as z:
                self.assertEqual(z.infolist()[0].filename,'mimetype')
                self.assertEqual(z.read('mimetype'),b'image/openraster')
                self.assertEqual(z.infolist()[0].compress_type,0)
                stack=fromstring(z.read('stack.xml'))
                canvas=Image.new('RGBA',(240,200))
                for layer in reversed(list(stack.find('stack'))):
                    png=Image.open(io.BytesIO(z.read(layer.get('src')))).convert('RGBA')
                    canvas.alpha_composite(png,(int(layer.get('x')),int(layer.get('y'))))
                self.assertTrue(np.array_equal(np.asarray(canvas.convert('RGB')),preview))

    def test_square_detection(self):
        rng=np.random.default_rng(2048)
        pixels=np.zeros((440,320,3),dtype='uint8')
        pixels[:]=[95,151,200]
        for x,y in [(57,68),(178,270)]:
            mini=Image.fromarray(rng.integers(16,182,(10,10,3),dtype=np.uint8))
            box=np.array(mini.resize((85,85),Image.Resampling.BICUBIC))
            box[:,2::3,0]//=2
            pixels[y:y+85,x:x+85]=box
        found=propose(Image.fromarray(pixels))
        self.assertEqual(len(found),2)
        # Detection is returned in inferred stacking order, which need not be raster order.
        top,bottom=sorted(found,key=lambda b:b[1])
        self.assertTrue(overlaps(top,(57,68,142,153)))
        self.assertTrue(overlaps(bottom,(178,270,263,355)))

    def test_opaque_boundaries(self):
        with TemporaryDirectory() as d:
            png=Path(d)/'rgba.png'
            Image.new('RGBA',(100,100),(20,30,40,127)).save(png)
            with self.assertRaisesRegex(ValueError,'不透明'):
                read_display(png)


if __name__=='__main__':
    unittest.main()
