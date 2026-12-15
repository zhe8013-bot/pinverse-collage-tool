"""Offline rectangular photo removal: transparent holes and independent white slots."""
import argparse
import json
from numbers import Integral
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageOps

MAX_PIXELS = 16_000_000
MAX_SLOTS = 64


def _dimensions(w, h):
    if min(w, h) < 2 or w*h > MAX_PIXELS:
        raise ValueError(f"图片最小为 2 × 2，最多 {MAX_PIXELS:,} 像素。")


def _opaque(image):
    _dimensions(*image.size)
    if 'A' in image.getbands() or 'a' in image.getbands() or 'transparency' in image.info:
        if image.convert('RGBA').getchannel('A').getextrema() != (255, 255):
            raise ValueError('请先把透明原图贴到已知底色，再打开处理。')
    return np.asarray(ImageOps.exif_transpose(image).convert('RGB'))


def read_rgb(source):
    """Read the same EXIF-oriented RGB pixel coordinates used by the selection canvas."""
    if isinstance(source, np.ndarray):
        if source.dtype != np.uint8 or source.ndim != 3 or source.shape[2] != 3:
            raise ValueError('数组须为 H × W × 3 的 uint8 RGB。')
        _dimensions(source.shape[1], source.shape[0])
        return source
    if isinstance(source, Image.Image):
        return _opaque(source)
    with Image.open(source) as image:
        return _opaque(image)


def selection(shape, boxes, *, allow_overlap=False, allow_empty=False):
    h, w = shape
    if not isinstance(boxes, (list, tuple)) or not (0 if allow_empty else 1) <= len(boxes) <= MAX_SLOTS:
        raise ValueError(f'请框选 1 到 {MAX_SLOTS} 个照片区域。')
    mask = np.zeros((h, w), dtype=bool)
    clean = []
    for i, box in enumerate(boxes, 1):
        if (not isinstance(box, (tuple, list)) or len(box) != 4
                or any(isinstance(v,(bool,np.bool_)) or not isinstance(v, Integral) for v in box)):
            raise ValueError(f'第 {i} 个框需要四个整数像素坐标。')
        x0, y0, x1, y1 = map(int, box)
        if not (0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h):
            raise ValueError(f'第 {i} 个框超出图片范围，或没有面积。')
        region = mask[y0:y1, x0:x1]
        if not allow_overlap and region.any():
            raise ValueError(f'第 {i} 个框与其他照片框重叠。')
        region[:] = True
        clean.append((x0,y0,x1,y1))
    return clean, mask


def extract(source, out, boxes, *, stickers=(), allow_overlap=False):
    """Create a single editable white slot for each half-open rectangle (x0,y0,x1,y1)."""
    root=Path(out)
    if root.is_symlink() or (root.exists() and (not root.is_dir() or any(root.iterdir()))):
        raise ValueError('请选择新的输出目录或一个空目录。')
    rgb=read_rgb(source)
    h,w=rgb.shape[:2]
    boxes,mask=selection((h,w),boxes,allow_overlap=allow_overlap,allow_empty=bool(stickers))
    if len(stickers)>32:
        raise ValueError('贴纸最多 32 个。')
    foreground=[]
    for i,row in enumerate(stickers,1):
        bx=row.get('bbox')
        if (not isinstance(bx,(tuple,list)) or len(bx)!=4
                or any(isinstance(v,(bool,np.bool_)) or not isinstance(v,Integral) for v in bx)):
            raise ValueError(f'贴纸 {i} 的边界无效。')
        x,y,u,v=map(int,bx)
        a=np.asarray(row.get('alpha'))
        if (not(0<=x<x+u<=w and 0<=y<y+v<=h) or a.shape!=(v,u)
                or a.dtype!=np.uint8 or not a.any()):
            raise ValueError(f'贴纸 {i} 的形状无效。')
        foreground.append((x,y,u,v,a))

    background=np.zeros((h,w,4),dtype=np.uint8)
    background[:,:,:3]=rgb
    background[:,:,3]=255
    background[mask]=0
    for x,y,u,v,a in foreground:
        background[y:y+v,x:x+u][a>0]=0
    root.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix='.manual-',dir=root.parent) as staging:
        dest=Path(staging)
        (dest/'layers').mkdir()
        (dest/'masks').mkdir()
        def png(im,name):
            im.save(dest/name,'PNG')
        back=Image.fromarray(background)
        png(back,'background.png')
        layers=[dict(name='透明底图',file='background.png',kind='background',bbox=[0,0,w,h],z=0)]
        slots=[]
        for i,(x0,y0,x1,y1) in enumerate(boxes,1):
            bbox=[x0,y0,x1-x0,y1-y0]
            file=f'layers/slot-{i:02d}.png'
            mask_name=f'masks/slot-{i:02d}.png'
            png(Image.new('RGBA',bbox[2:],'white'),file)
            png(Image.new('L',bbox[2:],255),mask_name)
            layers.append(dict(id=i,name=f'Photo {i:02d}',kind='slot',z=20+i/100,file=file,bbox=bbox))
            slots.append(dict(id=i,file=file,mask=mask_name,bbox=bbox,confidence='manual'))
        template=back.copy()
        for x0,y0,x1,y1 in boxes:
            template.paste('white',(x0,y0,x1,y1))
        for i,(x,y,u,v,a) in enumerate(foreground,1):
            patch=np.zeros((v,u,4),dtype=np.uint8)
            patch[:,:,:3]=rgb[y:y+v,x:x+u]
            patch[:,:,3]=a
            patch[a==0]=0
            layer=Image.fromarray(patch)
            file=f'layers/sticker-{i:02d}.png'
            png(layer,file)
            template.alpha_composite(layer,(x,y))
            layers.append(dict(id=i,name=f'贴纸 {i:02d}',kind='sticker',z=30,file=file,bbox=[x,y,u,v],
                               confidence='reviewed visible-mask estimate'))
        png(template.convert('RGB') if template.getchannel('A').getextrema()==(255,255) else template,'template.png')
        png(Image.fromarray(mask.astype(np.uint8)*255),'mask.png')
        doc=dict(format='peel-portable-v5',scene='manual',mode='guided',
                 canvas=[w,h],layers=layers,slots=slots,background='background.png',
                 photo_holes='mask.png',background_alpha='transparent-inside-rectangles',
                 provenance='Original oriented RGB retained byte-for-byte outside reviewed photo boxes and sticker masks. '
                 'Photo boxes and chosen sticker silhouettes are transparent in the background. '
                 'No pixels are reconstructed; source content outside the selections is not removed.')
        (dest/'manifest.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        if root.exists():
            root.rmdir()  # only succeeds for an empty directory; does not remove user files
        dest.rename(root)
    return doc


if __name__ == '__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('input',type=Path)
    cli.add_argument('-o','--out',type=Path,required=True)
    cli.add_argument('--rect',type=int,nargs=4,action='append',required=True,metavar=('X0','Y0','X1','Y1'))
    args=cli.parse_args()
    try:
        m=extract(args.input,args.out,args.rect)
    except (OSError,ValueError,Image.DecompressionBombError) as exc:
        cli.error(str(exc))
    print(f"Created {len(m['slots'])} white photo slots in {args.out}")
