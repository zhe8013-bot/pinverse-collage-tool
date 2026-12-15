"""Local light-sticker proposals: native tight masks, not OCR or hidden artwork recovery."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd

from manual_core import read_rgb

_NEIGHBORS=np.ones((3,3),bool)


def _photo_mask(shape, boxes):
    h,w=shape
    im=Image.new('1',(w,h))
    draw=ImageDraw.Draw(im)
    for entry in boxes:
        if isinstance(entry,dict):
            if entry.get('polygon') is not None:
                poly=np.asarray(entry['polygon'],float)
                if poly.ndim!=2 or poly.shape[1]!=2 or len(poly)<3 or not np.isfinite(poly).all():
                    raise ValueError('照片轮廓须由至少三个有效坐标组成。')
                draw.polygon([tuple(p) for p in poly],fill=1)
                continue
            x,y,a,b=entry['bbox'];x1,y1=x+a,y+b
        else:
            x,y,x1,y1=entry
        if not 0<=x<x1<=w or not 0<=y<y1<=h:
            raise ValueError('照片候选坐标超出画布。')
        draw.rectangle((x,y,x1-1,y1-1),fill=1)
    return np.asarray(im,dtype=bool)


def _clean_core(mask, n=3):
    labels,_=nd.label(mask,_NEIGHBORS)
    supported=np.bincount(labels.ravel())>=n
    supported[0]=False
    return supported[labels]


def _photo_strip(mask,photo,lo,span,s):
    if not photo.any():
        return mask, np.zeros_like(mask)
    outer=nd.maximum_filter(photo,size=max(3,2*round(.018*s)+1))
    inner=nd.minimum_filter(photo,size=max(3,2*round(.019*s)+1))
    extent=nd.minimum_filter(photo,size=max(3,2*round(.043*s)+1))
    bright=(lo>182)&(span<29)
    # Permit a drawing to cross a border, but not a random isolated highlight inside.
    crossing=nd.binary_propagation(mask&~photo,_NEIGHBORS,mask=mask&(~photo|(bright&~extent)))
    return mask&(~inner|crossing),outer&~inner


def _stroke_holes(group, light):
    """Keep opaque sticker interiors, but never fill the negative space of grey linework."""
    closed=nd.binary_fill_holes(group)
    cavities=closed&~group
    if not cavities.any():
        return group
    labels,_=nd.label(cavities,_NEIGHBORS)
    counts=np.bincount(labels.ravel())
    out=group.copy()
    for i,sl in enumerate(nd.find_objects(labels),1):
        if counts[i]>min(650,.15*group.sum()):
            continue
        ys,xs=sl
        ext=np.s_[max(0,ys.start-2):ys.stop+2,max(0,xs.start-2):xs.stop+2]
        hole=(labels[ext]==i)
        rim=nd.binary_dilation(hole,iterations=2)&group[ext]
        if rim.any() and np.median(light[ext][rim])>=177:
            out[ext]|=hole
    return out


def _pack(mask, score, halo=None):
    if not mask.any():
        return None
    y,x=nd.find_objects(mask,max_label=1)[0]
    a=np.where(mask[y,x],255,0).astype(np.uint8)
    if halo is not None:
        weak=mask[y,x]&halo[y,x]
        a[weak]=152
    return float(score),(x.start,y.start,a.shape[1],a.shape[0]),a


def _sticker_blocks(lo,span,photo,s):
    """Detect a flat title band and compact opaque stickers before line grouping."""
    for mode in ('band','white'):
        base=((lo>=156)&(lo<=223)&(span<17)&~photo) if mode=='band' else ((lo>208)&(span<23))
        labels,_=nd.label(nd.binary_closing(base,_NEIGHBORS),_NEIGHBORS)
        n=np.bincount(labels.ravel())
        for i,(ys,xs) in enumerate(nd.find_objects(labels),1):
            h,w=ys.stop-ys.start,xs.stop-xs.start
            if n[i]<.00108*s*s:
                continue
            u=labels[ys,xs]==i
            if mode=='band':
                if not (4.1<w/h<15 and .10*s<w<.60*s and .012*s<h<.098*s):
                    continue
                wide=u.sum(1)>.73*w
                a=np.flatnonzero(np.diff(np.r_[False,wide,False])).reshape(-1,2)
                if not len(a):
                    continue
                t,b=max(a,key=lambda p:p[1]-p[0]);y0,y1=t+ys.start,b+ys.start
                if y1-y0<.016*s or (u[t:b].sum(1)>.63*w).mean()<.78:
                    continue
                votes=u[t:b].mean(0)
                xx=np.flatnonzero(votes>.56)
                if len(xx)<.75*w:
                    continue
                xs=slice(xs.start+xx[0],xs.start+xx[-1]+1)
                plate=lo[y0:y1,xs]; chrom=span[y0:y1,xs]
                lit=(plate>=max(215,np.percentile(plate,62)+23))&(chrom<26)
                labels_text,_=nd.label(lit,_NEIGHBORS)
                sizes=np.bincount(labels_text.ravel())[1:]
                if not .038<lit.mean()<.49 or ((sizes>8)&(sizes<.18*lit.size)).sum()<4:
                    continue
                mask=np.zeros_like(base)
                in_band=((plate>=153)&(chrom<24))|lit
                # Solid bands may contain much darker graphic marks.
                mask[y0:y1,xs]=nd.binary_fill_holes(nd.binary_closing(in_band,_NEIGHBORS,border_value=1))
                yield _pack(mask,.96)
                # Bright outline below a wide plaque; remove long straight
                # frame runs if a photo starts immediately below the plaque.
                sl=np.s_[max(0,y1-round(.011*s)):y1+round(.07*s),xs.start:xs.stop]
                bright=(lo[sl]>205)&(span[sl]<23)&~photo[sl]
                ridge=nd.binary_opening(bright,np.ones((1,max(7,round(.043*s))),bool))
                bright&=~ridge
                la,_=nd.label(bright,_NEIGHBORS); counts=np.bincount(la.ravel())
                for j,(y,x) in enumerate(nd.find_objects(la),1):
                    bh,bw=y.stop-y.start,x.stop-x.start
                    if .026*s<bh<.072*s and .012*s<bw<.055*s and .09<counts[j]/(bh*bw)<.43:
                        dart=np.zeros_like(base)
                        dart[sl]=la==j
                        yield _pack(dart,.87)
                continue
            if not (.040*s<h<.135*s and .023*s<w<.124*s and .27<n[i]/(h*w)<.78):
                continue
            if photo[ys,xs][u].mean()>.66 or np.median(lo[ys,xs][u])<234:
                continue
            yx=np.s_[max(0,ys.start-2):ys.stop+2,max(0,xs.start-2):xs.stop+2]
            local=(labels[yx]==i)
            local|=nd.binary_dilation(local,iterations=2)&(lo[yx]>147)&(span[yx]<40)
            mask=np.zeros_like(base);mask[yx]=_stroke_holes(local,lo[yx])
            yield _pack(mask,.85)


def _plaque_and_pin(lo,span,diff,photo,s):
    """Find a solid bright badge or a wide flat plaque; group adjacent short text."""
    base=(lo>168)&(span<22)&~photo
    labels,_=nd.label(nd.binary_closing(base,_NEIGHBORS),_NEIGHBORS)
    n=np.bincount(labels.ravel())
    for i,win in enumerate(nd.find_objects(labels),1):
        if n[i]<max(90,.0005*s*s):
            continue
        y,x=win;h,w=y.stop-y.start,x.stop-x.start
        component=labels[win]==i
        if not .021*s<h<.066*s or n[i]/(h*w)<.62:
            continue
        plaque=(4.1<w/h<15 and .10*s<w<.60*s)
        pin=(.78<w/h<1.23 and np.median(lo[win][component])>211)
        if not (plaque or pin):
            continue
        group=np.zeros_like(base); group[win]=nd.binary_fill_holes(component)
        if plaque:
            yield _pack(group,.93)
            continue
        # White location labels can straddle a gradient. Require letter-sized
        # components in one or two neighboring rows rather than a high sky band.
        q=np.s_[max(0,y.start-round(.007*s)):y.stop+round(.011*s),
                 min(x.stop+round(.008*s),lo.shape[1]):x.stop+round(.16*s)]
        text=(diff[q]>20)&(lo[q]>122)&(span[q]<58)&~photo[q]
        nlab,_=nd.label(text,_NEIGHBORS);sizes=np.bincount(nlab.ravel())
        selected=np.zeros_like(text)
        for j,(yy,xx) in enumerate(nd.find_objects(nlab),1):
            a,b=xx.stop-xx.start,yy.stop-yy.start
            if 5<=sizes[j] and a<.041*s and .004*s<b<.026*s:
                selected[yy,xx]|=nlab[yy,xx]==j
        if np.count_nonzero(selected)<max(15,.000055*s*s):
            continue
        group[q] |= selected
        yield _pack(group,.91)


def _slanted_rim(lo,span,diff,photo,s):
    """Vote for four paired near-orthogonal straight ridges; keep only actual ink."""
    h,w=lo.shape
    observed=(lo>46)&(diff>16)&(span<24+.22*lo)&~photo
    narrow=observed&(nd.uniform_filter(observed.astype(np.float32),size=max(5,round(s*.006)))<.78)
    yy,xx=np.nonzero(narrow)
    if len(xx)<.002*s*s:
        return None
    if len(xx)>250_000:
        ii=np.linspace(0,len(xx)-1,250_000,dtype=int);xx,yy=xx[ii],yy[ii]
    hit=nd.maximum_filter(narrow,size=max(3,2*round(.002*s)+1))
    binw=max(2.,s/400); frac=np.linspace(.025,.975,65)
    best=None
    for angle in (*range(10,34),*range(-33,-9)):
        t=np.deg2rad(angle);c,d=np.cos(t),np.sin(t)
        uv=(c*xx+d*yy,-d*xx+c*yy)
        candidates=[]
        for coords in uv:
            li=np.rint(coords/binw).astype(int)
            offset=int(li.min())
            vote=np.bincount(li-offset)
            peaks=np.flatnonzero((vote==nd.maximum_filter1d(vote,7))&(vote>max(20,round(.075*s))))
            pos=sorted(((k+offset)*binw for k in sorted(peaks,key=lambda j:-vote[j])[:11]))
            candidates.append([(a,b) for j,a in enumerate(pos) for b in pos[j+1:] if .10*s<(b-a)<.32*s])
        for u0,u1 in candidates[0]:
            for v0,v1 in candidates[1]:
                a,b=u1-u0,v1-v0
                us=np.r_[np.full_like(frac,u0),np.full_like(frac,u1),u0+a*frac,u0+a*frac]
                vs=np.r_[v0+b*frac,v0+b*frac,np.full_like(frac,v0),np.full_like(frac,v1)]
                x=np.rint(c*us-d*vs).astype(int);y=np.rint(d*us+c*vs).astype(int)
                if x.min()<1 or y.min()<1 or x.max()>=w or y.max()>=h or photo[y,x].mean()>.12:
                    continue
                q=hit[y,x].reshape(4,-1).mean(1)
                if q.min()<.37 or np.sort(q)[1]<.64 or q.mean()<.73:
                    continue
                check=float(q.mean()+.10*q.min())
                if best is None or check>best[0]:
                    best=check,c,d,u0,u1,v0,v1
    if best is None:
        return None
    score,c,d,u0,u1,v0,v1=best
    y,x=np.ogrid[:h,:w];u=c*x+d*y;v=-d*x+c*y
    ridge=np.minimum.reduce([abs(u-u0),abs(u-u1),abs(v-v0),abs(v-v1)])
    border=(ridge<.0035*s)&(u>u0-.005*s)&(u<u1+.005*s)&(v>v0-.007*s)&(v<v1+.004*s)
    inner=(u>u0+.009*s)&(u<u1-.008*s)&(v>v0+.020*s)&(v<v1-.007*s)
    loops=(u>u0+.014*s)&(u<u1-.012*s)&(v>v0-.023*s)&(v<v0+.019*s)
    # Restore nothing: grab only observed light pixels. Isolated scenery
    # texture inside the border is rejected by support size and neutrality.
    interior=_clean_core(narrow&inner&(span<17+.15*lo), max(13,round(.000021*s*s)))
    loop=_clean_core(narrow&loops&(lo>63)&(span<14+.18*lo),max(14,round(.000035*s*s)))
    if interior.sum()<.00045*s*s:
        return None
    mask=(narrow&border)|interior|loop
    # The narrow vote excludes dense stripe centres. Re-include contiguous
    # original evidence across those tiny pinholes in the accepted mask.
    mask |= nd.binary_dilation(mask,iterations=1)&observed
    return _pack(mask,min(.98,.82+.17*score))


def _group_captions(items,s,lo,span,diff):
    small=[(j,(x,y,w,h)) for j,(_, (x,y,w,h),_) in enumerate(items)
           if .008*s<=h<.028*s and w<.049*s]
    used=set(); out=[]
    for i,(x,y,w,h) in small:
        if i in used:
            continue
        base=y+h/2
        row=[(k,q) for k,q in small if k not in used and abs(q[1]+q[3]/2-base)<.008*s]
        row.sort(key=lambda item:item[1][0])
        group=[]
        for hit in row:
            if group and hit[1][0]-sum(group[-1][1][::2])>.092*s:
                if len(group)>=3: break
                group=[]
            group.append(hit)
        if len(group)<3: continue
        ids=[k for k,_ in group]; used.update(ids)
        left=min(items[k][1][0] for k in ids);top=min(items[k][1][1] for k in ids)
        right=max(items[k][1][0]+items[k][1][2] for k in ids)
        bottom=max(items[k][1][1]+items[k][1][3] for k in ids)
        a=np.zeros((bottom-top,right-left),np.uint8)
        for k in ids:
            _,(lx,ly,w,h),alpha=items[k]
            r=a[ly-top:ly-top+h,lx-left:lx-left+w]
            np.maximum(r,alpha,out=r)
        if len(ids)>=5 and right-left>.19*s:
            # The small flourishes in a letter row need not satisfy the main
            # sticker-area threshold. Still demand source contrast and keep gaps.
            y0=max(0,top-round(.005*s));y1=min(lo.shape[0],bottom+round(.005*s))
            thin=(lo[y0:y1]>86)&(span[y0:y1]<27)&(diff[y0:y1]>23)
            components,_=nd.label(thin,_NEIGHBORS)
            counts=np.bincount(components.ravel())
            extras=[]
            for j,(ys,xs) in enumerate(nd.find_objects(components),1):
                if 4<=counts[j]<.00039*s*s and abs((ys.start+ys.stop)/2+y0-base)<.010*s:
                    extras.append((xs.start,xs.stop,j))
            use=[]
            for l,r,j in extras: # only the contiguous sequence along the established baseline
                if r>=left-.112*s and l<=right+.112*s: use.append(j)
            for _ in range(2):
                ext=[(l,r,j) for l,r,j in extras if j in use]
                if not ext: break
                l2=min([left]+[p[0] for p in ext]);r2=max([right]+[p[1] for p in ext])
                use=[j for l,r,j in extras if r>=l2-.096*s and l<=r2+.096*s]
            ext=[(l,r) for l,r,j in extras if j in use]
            if ext:
                l2=min(left,min(v[0] for v in ext));r2=max(right,max(v[1] for v in ext))
                merged=np.where(np.isin(components[:,l2:r2],use),221,0).astype(np.uint8)
                np.maximum(merged[top-y0:bottom-y0,left-l2:right-l2],a,
                           out=merged[top-y0:bottom-y0,left-l2:right-l2])
                left,top,a=l2,y0,merged
        out.append((.88,(left,top,a.shape[1],a.shape[0]),a))
    return [p for j,p in enumerate(items) if j not in used]+out


def _overlap(a,b):
    ax,ay,aw,ah=a;bx,by,bw,bh=b
    return max(0,min(ax+aw,bx+bw)-max(ax,bx))*max(0,min(ay+ah,by+bh)-max(ay,by))/max(1,min(aw*ah,bw*bh))


def propose_stickers(source, photo_boxes=(), *, limit=24):
    """Return {bbox:[x,y,w,h], alpha:uint8 crop, score:float, name:str} proposals.

    Photo rectangles are native half-open x0,y0,x1,y1; optional dicts can carry
    bbox x,y,w,h or a polygon. Detections are review-only. White/grey positives
    can include decorative text and linework; partial or subtle marks can be missed.
    """
    rgb=read_rgb(source)
    if not isinstance(limit,int) or isinstance(limit,bool) or not 1<=limit<=64:
        raise ValueError('最多可显示 1 至 64 个贴纸候选。')
    H,W=rgb.shape[:2]
    if min(H,W)<48:
        return []
    photo=_photo_mask((H,W),photo_boxes)
    # Analyse at a bounded scale. Report tight native bounds and native pixels.
    factor=min(1.,1600/max(H,W))
    w,h=round(W*factor),round(H*factor)
    if factor<1:
        image=np.asarray(Image.fromarray(rgb).resize((w,h),Image.Resampling.LANCZOS))
        photo=np.asarray(Image.fromarray(photo).resize((w,h),Image.Resampling.NEAREST))
    else:
        image=rgb
    s=min(h,w)
    lo=image.min(2).astype(np.int16)
    span=image.max(2).astype(np.int16)-lo
    base=nd.grey_opening(lo,size=max(5,2*round(.005*s)+1))
    diff=lo-base
    neutral=(span<19+.18*lo)
    strict=(lo>62)&(diff>22)&neutral
    plates=(lo>171)&(span<28)
    # Thin line art over a tinted background has moderate chroma at its edges.
    core=_clean_core(strict|plates, max(3,round(4*(s/1200)**2)))
    core,boundary=_photo_strip(core,photo,lo,span,s)
    if not core.any():
        return []
    support=(diff>9)&(lo>38)&(span<28+.19*lo)
    support|=(lo>154)&(span<33)&(diff>6)
    support &= nd.maximum_filter(core,size=max(3,2*round(s*.0017)+1))
    pixels=core|support
    # Group proximate parts of a single motif without filling the gaps.
    joined=nd.maximum_filter(core,size=(max(3,2*round(.0050*s)+1),max(5,2*round(.010*s)+1)))
    clusters,_=nd.label(joined,_NEIGHBORS)
    ranking=[]
    for i,win in enumerate(nd.find_objects(clusters),1):
        if win is None:
            continue
        group=(clusters[win]==i)&pixels[win]
        n=int(group.sum())
        if n<max(28,.000042*s*s):
            continue
        ys,xs=nd.find_objects(group,max_label=1)[0]
        a,b=xs.stop-xs.start,ys.stop-ys.start
        if a<.012*s or b<.011*s or a>.87*w or b>.36*h:
            continue
        box=np.s_[win[0].start+ys.start:win[0].start+ys.stop,win[1].start+xs.start:win[1].start+xs.stop]
        group=group[ys,xs]
        density=n/(a*b)
        inside=float(photo[box][group].mean())
        edge=float(boundary[box][group].mean())
        if inside>.72 or (edge>.63 and max(a,b)>.13*s):
            continue
        # Rectangular photo frames and irregular heaps of photographic highlights
        # should not outrank cohesive local ornament marks.
        ys0,xs0=np.nonzero(group)
        on_border=((ys0<.045*b)|(ys0>.955*b)|(xs0<.045*a)|(xs0>.955*a)).mean()
        if (a>.12*s and b>.12*s and on_border>.72) or (density>.82 and max(a,b)>.30*s and min(a,b)>.10*s):
            continue
        if density<.019:
            continue
        t=float(np.median(diff[box][group]))
        if t<15 and density<.19:
            continue
        ink=lo[box][group]
        comp,_=nd.label(group,_NEIGHBORS)
        freq=np.bincount(comp.ravel())[1:]
        coherence=float(np.sort(freq)[-7:].sum()/n)
        score=.26*min(1,n/(.0014*s*s))+.19*min(1,t/64)+.23*coherence
        score+=.18*min(1,np.quantile(ink,.8)/190)+.14*min(1,density/.13)
        score-=.21*inside+.20*edge
        if score<.67:
            continue
        if (box[1].start<4 or box[0].start<4 or w-box[1].stop<4 or h-box[0].stop<4):
            continue
        if inside>.025 and max(a,b)<.14*s:
            # Recheck connected bright ink after masks touch photo edges.
            local=(group)&(lo[box]>147)&(span[box]<40)
            if local.any() and local.sum()>.52*group.sum():
                lab,_=nd.label(local,_NEIGHBORS);sz=np.bincount(lab.ravel())
                proper=(sz[lab]>max(7,.0028*group.sum()))&(lab>0)
                group=proper|(nd.binary_dilation(proper,iterations=1)&group&(span[box]<43))
        fitted=_stroke_holes(group,lo[box])
        alpha=np.zeros((b,a),np.uint8)
        # Straight alpha is an estimate of the detected shape, NOT recovered original ink.
        alpha[fitted]=255
        halo=group&~core[box]&((lo[box]<150)|(diff[box]<31))
        alpha[halo]=np.rint(np.clip(diff[box][halo]*5,40,238)).astype(np.uint8)
        ranking.append((float(score),(box[1].start,box[0].start,a,b),alpha))
    ranked=_group_captions(ranking,s,lo,span,diff)
    extras=list(_sticker_blocks(lo,span,photo,s))+list(_plaque_and_pin(lo,span,diff,photo,s))
    angled=_slanted_rim(lo,span,diff,photo,s)
    if angled is not None:
        extras.append(angled)
    ranking=[]
    for candidate in sorted(extras+ranked,key=lambda item:-item[0]):
        if all(_overlap(candidate[1],r[1])<.65 for r in ranking):
            ranking.append(candidate)
    ranking=ranking[:limit]
    out=[]
    for score,(x,y,a,b),alpha in sorted(ranking,key=lambda r:(r[1][1],r[1][0])):
        x0,y0,x1,y1=round(x*W/w),round(y*H/h),round((x+a)*W/w),round((y+b)*H/h)
        if factor<1:
            native=np.asarray(Image.fromarray(alpha).resize((x1-x0,y1-y0),Image.Resampling.BILINEAR)).copy()
            crop=rgb[y0:y1,x0:x1]; local=crop.min(2); chroma=crop.max(2)-local
            native[(native<214)&((local<24)|(chroma>72))]=0
            alpha=native
        if not alpha.any():
            continue
        ys,xs=nd.find_objects(alpha>0,max_label=1)[0]
        out.append(dict(bbox=[x0+xs.start,y0+ys.start,xs.stop-xs.start,ys.stop-ys.start],
                        alpha=alpha[ys,xs],score=round(score,3),name=f'贴纸候选 {len(out)+1}'))
    return out


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('input',type=Path)
    cli.add_argument('-o','--out',type=Path,required=True)
    cli.add_argument('--photos',type=Path,help='JSON list of native half-open rectangles or photo proposal dicts')
    args=cli.parse_args()
    try:
        boxes=json.loads(args.photos.read_text(encoding='utf8')) if args.photos else []
        hits=propose_stickers(args.input,boxes)
        if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
            raise ValueError('请选择新的输出目录或一个空目录。')
        args.out.mkdir(parents=True,exist_ok=True)
        for i,row in enumerate(hits,1):
            fname=f'mask-{i:02d}.png'
            Image.fromarray(row.pop('alpha')).save(args.out/fname)
            row['mask']=fname
        (args.out/'manifest.json').write_text(json.dumps(hits,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    except (ValueError,OSError,TypeError,KeyError) as exc:
        cli.error(str(exc))
    print(f'{len(hits)} sticker candidates (review required)')
