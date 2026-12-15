"""Procedural detector regression tests, no user photos or sample fingerprints."""
import unittest

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from photo_detect import _grid_refine, photo_candidates


def rectangle(row):
    x,y,w,h=row['bbox']
    return x,y,x+w,y+h


def intersection(a,b):
    return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))


def area(a):
    return (a[2]-a[0])*(a[3]-a[1])


def equivalent(a,b):
    same=intersection(a,b)
    return same/(area(a)+area(b)-same)>.90


def paste_texture(canvas,box,rng):
    x,y,r,b=box
    a=Image.fromarray(rng.integers(8,230,(8,8,3),dtype=np.uint8))
    canvas.paste(a.resize((r-x,b-y),Image.Resampling.BICUBIC),(x,y))


class PhotoDetectorTest(unittest.TestCase):
    def test_matted_and_overlapping_apertures(self):
        rng=np.random.default_rng(912)
        canvas=Image.new('RGB',(560,720),(49,77,122))
        back,right,front=(138,181,362,422),(318,66,495,282),(45,434,231,656)
        paste_texture(canvas,back,rng)
        for x,y,r,b in (right,front):
            ImageDraw.Draw(canvas).rectangle((x-11,y-11,r+10,b+10),fill='#f1ebe6')
            paste_texture(canvas,(x,y,r,b),rng)
        for canvas,references in [(canvas,[back,right,front]),
            (ImageOps.mirror(canvas),[(560-r,y,560-x,b) for x,y,r,b in (back,right,front)])]:
            got=photo_candidates(canvas)
            self.assertEqual(len(got),3)
            matches=[]
            for known in references:
                sel=[r for r in got if equivalent(rectangle(r),known)]
                self.assertEqual(len(sel),1)
                matches.append(sel[0])
            self.assertGreater(matches[0]['front_rank'],matches[1]['front_rank'])
            self.assertEqual(matches[0]['method'],'partly-covered')

    def test_regular_grid_corrects_whole_cell_and_does_not_promote_flat_logo(self):
        rng=np.random.default_rng(88)
        im=Image.new('RGB',(690,820),(233,234,226))
        keep=[]
        staged=[]
        for row in range(3):
            for col in range(3):
                x,y=90+174*col,140+166*row
                pos=(x,y,x+152,y+145)
                if (col,row)==(1,1):
                    ImageDraw.Draw(im).polygon([(x+52,y+49),(x+110,y+49),(x+83,y+115)],fill='#A6882C')
                    continue
                paste_texture(im,pos,rng)
                keep.append(pos)
                staged.append((.83,(x,y,x+152,y+(195 if (col,row)==(2,2) else 145)),'candidate'))
        staged.append((.78,(276,29,383,106),'banner'))
        got=_grid_refine(np.asarray(im),staged)
        self.assertEqual(len(got),8)
        self.assertEqual([row[1] for row in got],keep)

    def test_flat_paper_has_no_photos(self):
        self.assertEqual(photo_candidates(Image.new('RGB',(390,520),'#87aab8')),[])


if __name__=='__main__':
    unittest.main()
