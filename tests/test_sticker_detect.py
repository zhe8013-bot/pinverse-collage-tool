"""Deterministic synthetic checks; does not contain the user's example images."""
import unittest

import numpy as np
from PIL import Image, ImageDraw

from sticker_detect import propose_stickers


def protect(hit, point):
    x,y,w,h=hit['bbox']
    a,b=point
    return x<=a<x+w and y<=b<y+h and hit['alpha'][b-y,a-x]>0


class StickerProposalsTest(unittest.TestCase):
    def test_outline_and_negative_spaces_are_not_a_box(self):
        src=Image.new('RGB',(640,640),(19,23,27))
        d=ImageDraw.Draw(src)
        ink=(193,196,199)
        d.ellipse((50,218,198,291),outline=ink,width=5)
        d.ellipse((194,218,324,291),outline=ink,width=5)
        for x in (120,258):
            d.line([(195,252),((195+x)//2,310),(x,350)],fill=ink,width=6)
        hits=propose_stickers(src)
        self.assertEqual(len(hits),1)
        hit=hits[0];alpha=hit['alpha']
        self.assertEqual(alpha.dtype,np.uint8)
        self.assertEqual(alpha.shape,(hit['bbox'][3],hit['bbox'][2]))
        self.assertTrue(protect(hit,(195,253)))
        self.assertFalse(protect(hit,(122,253)))
        self.assertFalse(protect(hit,(255,253)))
        self.assertLess(np.count_nonzero(alpha)/alpha.size,.27)
        self.assertTrue(np.array_equal(alpha,propose_stickers(src)[0]['alpha']))

    def test_photo_polygon_suppresses_interior_highlight(self):
        src=Image.new('RGB',(600,620),(19,23,27))
        d=ImageDraw.Draw(src)
        d.rectangle((240,120,515,420),fill=(67,51,96))
        d.ellipse((321,206,410,303),fill=(244,245,247))
        hit=propose_stickers(src)
        self.assertTrue(any(protect(c,(370,258)) for c in hit))
        polygon={'bbox':[239,119,278,304],
                 'polygon':[[239,119],[515,125],[511,420],[240,422]]}
        self.assertFalse(any(protect(c,(370,258)) for c in propose_stickers(src,[polygon])))

    def test_rotated_line_art_keeps_separate_interior_strokes(self):
        src=Image.new('RGB',(820,820),(16,20,24))
        d=ImageDraw.Draw(src)
        t=np.deg2rad(18.0); c,s=np.cos(t),np.sin(t)
        def pts(values):
            return [(round(453+c*x-s*y),round(475+s*x+c*y)) for x,y in values]
        ink=(98,106,114)
        d.line(pts([(-106,-104),(106,-104),(106,104),(-106,104),(-106,-104)]),fill=ink,width=4)
        d.line(pts([(-40,-32),(-12,-47),(5,-30),(-39,21),(8,21)]),fill=ink,width=4)
        d.line(pts([(23,-34),(44,-47),(44,21),(24,21),(63,21)]),fill=ink,width=4)
        d.line(pts([(-54,59),(-32,51),(-19,63),(4,65),(18,51),(38,57),(55,61)]),fill=ink,width=4)
        hits=propose_stickers(src)
        combined=[hit for hit in hits if all(protect(hit,q) for q in pts([(0,104),(-106,0),(44,-17)]))]
        self.assertEqual(len(combined),1)
        self.assertFalse(protect(combined[0],pts([(0,42)])[0]))

    def test_flat_background_not_a_sticker(self):
        self.assertEqual(propose_stickers(Image.new('RGB',(240,230),(135,141,170))),[])
        with self.assertRaises(ValueError):
            propose_stickers(Image.new('RGB',(240,230)),limit=0)


if __name__=='__main__':
    unittest.main()
