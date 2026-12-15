"""Synthetic test suite. python -m unittest -v test_manual_core.py"""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

from manual_core import extract, read_rgb, selection


def digests(directory):
    return {str(x.relative_to(directory)): sha256(x.read_bytes()).digest()
            for x in directory.rglob('*') if x.is_file()}


class ManualCoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        yy,xx=np.mgrid[:300,:420]
        self.paper=np.rint(np.stack([54+.23*xx+.18*yy,107+.17*xx+.08*yy,142+.08*xx+.16*yy],-1)).astype(np.uint8)
        self.boxes=[(53,36,176,167),(176,66,297,160),(320,228,420,300)]
        _,self.mask=selection(self.paper.shape[:2],self.boxes)

    def pixels(self, folder, name):
        with Image.open(folder/name) as im:
            self.assertFalse(im.info)
            return np.array(im)

    def test_privacy_and_composition(self):
        src=self.paper.copy()
        src[self.mask]=[250, 0, 126]
        rng=np.random.default_rng(22)
        changed=src.copy()
        changed[self.mask]=rng.integers(0,256,(self.mask.sum(),3),dtype=np.uint8)
        a=self.root/'test1'; b=self.root/'test2'
        m=extract(src,a,self.boxes)
        extract(changed,b,self.boxes)
        self.assertEqual(digests(a),digests(b))
        self.assertEqual(m['canvas'],[420,300])
        base=self.pixels(a,'background.png')
        template=self.pixels(a,'template.png')
        self.assertTrue(np.array_equal(self.pixels(a,'mask.png')>0,self.mask))
        self.assertTrue(np.array_equal(base[~self.mask,:3],src[~self.mask]))
        self.assertTrue(np.array_equal(template[~self.mask],src[~self.mask]))
        self.assertTrue(np.all(template[self.mask]==255))
        self.assertTrue(np.all(base[~self.mask,3]==255))
        self.assertTrue(np.all(base[self.mask]==0))
        canvas=Image.new('RGBA',(420,300))
        for item in sorted(m['layers'],key=lambda item:item['z']):
            arr=Image.fromarray(self.pixels(a,item['file'])).convert('RGBA')
            x,y,w,h=item['bbox']
            self.assertEqual(arr.size,(w,h))
            canvas.alpha_composite(arr,(x,y))
        self.assertTrue(np.array_equal(np.array(canvas.convert('RGB')),template))

    def test_full_canvas_selection_creates_a_truly_empty_background(self):
        src=np.full((53,97,3),[8,52,134],dtype=np.uint8)
        out=self.root/'whole-canvas'
        out.mkdir()
        extract(src,out,[(0,0,97,53)])
        self.assertFalse(self.pixels(out,'background.png').any())
        self.assertTrue(np.all(self.pixels(out,'template.png')==255))

    def test_validates_invalid_input(self):
        for boxes in ([],[(22,22,2,2)], [(0,0,421,50)],
                      [(0,0,10,10),(9,9,30,30)],[(False,0,10,20)],[(0,0,9.8,10)]):
            with self.subTest(boxes=boxes),self.assertRaises(ValueError):
                extract(self.paper,self.root/'bad',boxes)
            self.assertFalse((self.root/'bad').exists())
        with self.assertRaises(ValueError):
            extract(np.zeros((3,2),np.uint8),self.root/'dimension',[(0,0,1,1)])
        with self.assertRaises(ValueError):
            extract(Image.new('RGBA',(20,20)),self.root/'alpha',[(0,0,1,1)])
        with self.assertRaises(ValueError):
            extract(Image.new('RGB',(5000,4000)),self.root/'large',[(0,0,1,1)])
        out=self.root/'existing';out.mkdir()
        (out/'keep').write_text('original',encoding='utf8')
        with self.assertRaises(ValueError):
            extract(self.paper,out,self.boxes)
        self.assertEqual((out/'keep').read_text(encoding='utf8'),'original')

    def test_exif_coordinate_alignment(self):
        path=self.root/'rotated.png'
        image=Image.fromarray(self.paper[:12,:20])
        exif=image.getexif(); exif[274]=6
        image.save(path,exif=exif)
        self.assertTrue(np.array_equal(read_rgb(path),np.rot90(np.asarray(image),k=3)))
        out=self.root/'rotated-result'
        doc=extract(path,out,[(1,2,7,13)])
        self.assertEqual(doc['canvas'],[12,20])
        self.assertEqual(doc['slots'][0]['bbox'],[1,2,6,11])


if __name__=='__main__':
    unittest.main()
