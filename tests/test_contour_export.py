import io,json,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import fromstring
from zipfile import ZipFile

import numpy as np
from PIL import Image
from app_service import save_ora, save_zip
from manual_core import extract


class ContourExport(unittest.TestCase):
    def test_overlapping_photo_slots_and_nonrectangular_sticker(self):
        rgb=np.random.default_rng(30).integers(0,256,(150,180,3),dtype=np.uint8)
        box_a=(10,50,85,140)
        box_b=(59,35,165,119)
        x,y,w,h=50,20,26,30
        yy,xx=np.ogrid[:h,:w]
        alpha=np.where(((xx-13)/11)**2+((yy-15)/13)**2<1,255,0).astype('uint8')
        alpha[yy[:,0]==11,10:17]=128
        with TemporaryDirectory() as q:
            p=Path(q)
            doc=extract(rgb,p/'out',[box_a,box_b],allow_overlap=True,
                        stickers=[dict(bbox=[x,y,w,h],alpha=alpha)])
            self.assertEqual([r['kind'] for r in doc['layers']],['background','slot','slot','sticker'])
            background=np.asarray(Image.open(p/'out'/'background.png'))
            photo=np.asarray(Image.open(p/'out'/'mask.png'))>0
            remove=photo.copy()
            remove[y:y+h,x:x+w]|=alpha>0
            self.assertFalse(background[remove].any())
            np.testing.assert_array_equal(background[~remove,:3],rgb[~remove])
            raw=Image.open(p/'out'/'layers'/'sticker-01.png')
            a=np.asarray(raw)
            np.testing.assert_array_equal(a[:,:,3],alpha)
            self.assertFalse(a[alpha==0].any())
            np.testing.assert_array_equal(a[alpha>0,:3],rgb[y:y+h,x:x+w][alpha>0])
            save_ora(p/'out',p/'test.ora')
            with ZipFile(p/'test.ora') as z:
                tree=fromstring(z.read('stack.xml')).find('stack')
                flat=Image.new('RGBA',(180,150))
                for row in reversed(list(tree)):
                    layer=Image.open(io.BytesIO(z.read(row.get('src')))).convert('RGBA')
                    flat.alpha_composite(layer,(int(row.get('x')),int(row.get('y'))))
                with Image.open(io.BytesIO(z.read('mergedimage.png'))) as merged:
                    np.testing.assert_array_equal(np.asarray(merged.convert('RGBA')),np.asarray(flat))
            save_zip(p/'out',p/'test.zip')
            with ZipFile(p/'test.zip') as z:
                self.assertEqual(json.loads(z.read('manifest.json'))['layers'][-1]['kind'],'sticker')
