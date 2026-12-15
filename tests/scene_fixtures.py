"""Procedural collage QA fixture, contains no source image or coordinates."""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def make_case():
    rng = np.random.default_rng(1706)
    # Deliberately unequal, offset, mixed landscape and portrait cards.
    boxes = [(41,62,234,300),(304,79,557,263),(631,35,857,289),
             (66,368,262,577),(329,345,542,621),(637,388,855,582)]
    img = Image.new('RGB',(915,670),(34,47,72))
    for i,box in enumerate(boxes):
        x,y,b,d=box
        thumb = rng.integers(90,225,(13,16,3),dtype=np.uint8)
        img.paste(Image.fromarray(thumb).resize((b-x,d-y),Image.Resampling.BICUBIC),(x,y))
        drawn=ImageDraw.Draw(img)
        # Photo content contains squared artistic signage with a hard boundary,
        # strong texture, and over 35 px of calm outside on three sides.
        if i in (1,4):
            drawn.rectangle((x+11,y+11,b-12,d-11),fill=(186,171,162))
            inner=Image.fromarray(rng.integers(12,130,(10,10,3),dtype=np.uint8)).resize((95,95),Image.Resampling.BICUBIC)
            img.paste(inner,(x+28,y+49))
            drawn.ellipse((x+78,y+141,x+109,y+174),fill=(164,50,13))
        else:
            drawn.rounded_rectangle((x+30,y+27,b-40,d-48),15,outline=(225,221,176),width=4)
            drawn.line([(x+1,d-20),(x+32,y+60),(x+80,d-18),(b-1,y+32)],fill=(132,178,80),width=5)
    # Overlay runs across a **photo boundary**; not a second photo or a
    # rectangle crop. Build its alpha independently of extractor geometry.
    shaped=Image.new('L',img.size,0)
    draw=ImageDraw.Draw(shaped)
    draw.polygon([(579,150),(592,125),(612,114),(639,124),(653,140),(642,158),
                  (618,163),(618,178),(608,181),(598,167),(585,166)], fill=255)
    draw.ellipse((601,130,629,153), fill=0)
    shaped=shaped.filter(ImageFilter.GaussianBlur(.60))
    p=Image.new('RGB',img.size,(251,243,222))
    img.paste(p,(0,0),shaped)
    return img, boxes, np.asarray(shaped)


def make_negative():
    """Geometric outlines and type-like strokes alone are not photos."""
    im=Image.new('RGB',(800,600),(38,58,77));d=ImageDraw.Draw(im)
    for x,y in [(70,59),(391,104),(170,340)]:
        d.rounded_rectangle((x,y,x+195,y+214),20,outline=(173,180,188),width=3)
        for i in range(8):
            z=y+16+i*20
            d.line((x+20,z,x+66+i*7,z),fill=(168,170,195),width=2)
    for x,y in [(390,306),(631,433),(405,571)]:
        d.ellipse((x,y,x+51,y+18),outline=(226,221,202),width=4)
    return im,[]
