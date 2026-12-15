"""Offline desktop workflow adapter. Nothing in this module needs Tk."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageOps

LIMIT = 12_000_000


def read_display(path):
    """One EXIF orientation policy for selection, preview, detection and processing."""
    with Image.open(path) as im:
        if im.width*im.height > LIMIT or min(im.size) < 96:
            raise ValueError('图片短边需至少 96 像素，总像素不得超过 1200 万。')
        if ('A' in im.getbands() or 'transparency' in im.info) and im.convert('RGBA').getextrema()[3][0] != 255:
            raise ValueError('目前仅支持不透明的图片。请先将透明图片贴到底色上保存。')
        return ImageOps.exif_transpose(im).convert('RGB')


def propose(im):
    # Ordered half-open full-photo candidates; close overlaps are intentional.
    from photo_detect import photo_candidates
    rows=sorted(photo_candidates(im),key=lambda row:-row.get('front_rank',0))
    return [(x,y,x+w,y+h) for row in rows for x,y,w,h in [row['bbox']]]


def stickers(im,boxes):
    from sticker_detect import propose_stickers
    return propose_stickers(im,photo_boxes=boxes,limit=20)


def overlaps(a,b):
    return max(a[0],b[0])<min(a[2],b[2]) and max(a[1],b[1])<min(a[3],b[3])


def saved_files(root):
    """Explicit generated-path allowlist; independent of uploaded names and paths."""
    root=Path(root)
    result=[]
    for path in sorted(root.rglob('*')):
        if not path.is_file() or path.is_symlink():
            continue
        rel=path.relative_to(root)
        if len(rel.parts)==1 and (path.suffix=='.png' or path.name=='manifest.json'):
            result.append(rel)
        elif rel.parts[0] in ('layers','masks','inferred') and path.suffix=='.png':
            result.append(rel)
    if not {'background.png','template.png','mask.png','manifest.json'} <= {p.as_posix() for p in result}:
        raise ValueError('还没有完整的处理结果。')
    return result


def save_zip(root,dest):
    dest=Path(dest)
    root=Path(root)
    paths=saved_files(root)
    dest.parent.mkdir(exist_ok=True,parents=True)
    # Write then replace after success; a failed write cannot leave a broken bundle.
    with TemporaryDirectory(prefix='.peel-save-',dir=dest.parent) as d:
        tmp=Path(d)/'result.zip'
        with ZipFile(tmp,'w',ZIP_DEFLATED,compresslevel=2) as out:
            for rel in paths:
                out.write(root/rel,rel.as_posix())
        tmp.replace(dest)


def save_ora(root,dest):
    """Write the standard zipped PNG OpenRaster layer tree without adding sources."""
    import io
    from xml.etree.ElementTree import Element, SubElement, tostring
    root,dest=Path(root),Path(dest)
    allowed={p.as_posix() for p in saved_files(root)}
    doc=json.loads((root/'manifest.json').read_text(encoding='utf-8'))
    w,h=doc['canvas']
    image=Element('image',{'w':str(w),'h':str(h),'name':'拼个宇宙','version':'0.0.3'})
    stack=SubElement(image,'stack')
    layers=sorted(doc['layers'],key=lambda p:p['z'],reverse=False)[::-1]
    dest.parent.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(prefix='.peel-save-',dir=dest.parent) as d:
        tmp=Path(d)/'result.ora'
        with ZipFile(tmp,'w',ZIP_DEFLATED,compresslevel=2) as z:
            z.writestr('mimetype','image/openraster',compress_type=0)
            for index,item in enumerate(layers):
                if item['file'] not in allowed:
                    raise ValueError('图层文件缺失或路径无效。')
                name=f'data/layer{index:02d}.png'
                z.write(root/item['file'],name)
                x,y,_,_=item['bbox']
                SubElement(stack,'layer',{'name':item['name'],'src':name,'x':str(x),'y':str(y),
                         'opacity':'1.0','visibility':'visible','composite-op':'svg:src-over'})
            z.writestr('stack.xml',tostring(image,encoding='utf-8',xml_declaration=True))
            z.write(root/'template.png','mergedimage.png')
            with Image.open(root/'template.png') as original:
                original.thumbnail((256,256))
                thumb=io.BytesIO()
                original.save(thumb,'PNG')
                z.writestr('Thumbnails/thumbnail.png',thumb.getvalue())
        tmp.replace(dest)


def save_background(root,dest):
    root,dest=Path(root),Path(dest)
    saved_files(root)
    dest.parent.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(prefix='.peel-save-',dir=dest.parent) as d:
        tmp=Path(d)/'background.png'
        tmp.write_bytes((root/'background.png').read_bytes())
        tmp.replace(dest)
