"""Suggest whole rectangular photographs using native line evidence, no image synthesis."""
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from square_detect import square_candidates

_CROSS=np.ones((3,3),dtype=bool)


def _rect(x,y,r,b):
    return [(int(x),int(y)),(int(r),int(y)),(int(r),int(b)),(int(x),int(b))]


def _overlap(a,b):
    return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))


def _area(a):
    return (a[2]-a[0])*(a[3]-a[1])


def _signals(img):
    """Peak trace score needs much more perpendicular than parallel contrast."""
    hard=np.minimum(1,np.abs(img[:,1:]-img[:,:-1]).max(2)/64.).astype('float32')
    wide=np.minimum(1,np.abs(img[:,3:]-img[:,:-3]).max(2)/110.).astype('float32')
    hard[:,1:-1] = .57*hard[:,1:-1]+.43*wide
    e=np.pad(hard,((0,0),(1,0)))
    # Mixed gradients in textured regions should not vote as strongly as a clean cut.
    orth=np.pad(np.minimum(1,np.abs(img[1:]-img[:-1]).max(2).astype('float32')/88.),((1,0),(0,0)))
    e*=1-.40*nd.uniform_filter(orth,(7,3))
    counts=np.cumsum(e,axis=0,dtype=np.float32)
    # Lines shorter than the smallest photo are still eligible if another side is partially hidden.
    baseline=nd.uniform_filter1d(e,max(11,round(min(e.shape)*.10)),axis=0).max(0)
    select=np.flatnonzero((baseline> .30)&(baseline==nd.maximum_filter1d(baseline,9)))
    if len(select)>102:
        select=select[np.argsort(baseline[select])[-102:]]
    return np.pad(counts,((1,0),(0,0))),np.sort(select)


def _rim(r,bright):
    x,y,r,b=r
    yy0,yy1=y+(b-y)//6,b-(b-y)//6
    xx0,xx1=x+(r-x)//6,r-(r-x)//6
    h,w=bright.shape
    d=max(4,min(12,round(.009*min(h,w))))
    slots=[bright[yy0:yy1,max(0,x-d):x],bright[yy0:yy1,r:r+d],
           bright[max(0,y-d):y,xx0:xx1],bright[b:b+d,xx0:xx1]]
    return np.mean([float(i.mean()) if i.size else 0 for i in slots])


def _holes(rgb):
    """Bright surround counts as a frame only with an enclosing, photograph-like aperture."""
    h,w=rgb.shape[:2];u=min(w,h)
    light=rgb.min(2)
    gray=np.ptp(rgb,axis=2)<44
    white=(light>209)&gray
    found=[]
    for threshold in (202,220):
        # Local holes bounded by ink may be interrupted by JPEG speckles.
        rim=nd.binary_closing((light>threshold)&gray,iterations=max(1,round(u*.0015)))
        tags,_=nd.label(~rim)
        count=np.bincount(tags.ravel())
        for i,k in enumerate(nd.find_objects(tags),1):
            if count[i]<.011*w*h or count[i]>.36*w*h:continue
            yy,xx=k;x,y,r,b=xx.start,yy.start,xx.stop,yy.stop
            if min(x,y,w-r,h-b)<=0 or not .54<(r-x)/(b-y)<1.85:continue
            density=count[i]/((r-x)*(b-y))
            flat=_rim((x,y,r,b),white)
            if density<.74 or flat<.57 or not _texture(rgb,(x,y,r,b)):continue
            found.append((.90+.055*density+.035*flat,(x,y,r,b),'framed-opening'))
    pick=[]
    for candidate in sorted(found,reverse=True):
        if not any(_overlap(candidate[1],a[1])>.82*min(_area(candidate[1]),_area(a[1])) for a in pick):
            pick.append(candidate)
    return pick


def _texture(rgb,box):
    x,y,r,b=box
    sample=rgb[y:b:3,x:r:3].reshape(-1,3).astype(np.int32)
    if len(sample)<32:return False
    idx=(sample//20)@[169,13,1]
    p=np.bincount(idx)/len(idx);p=p[p>0]
    return float(-np.dot(p,np.log(p)))>2.18


def _candidate_lines(rgb,strong):
    h,w=rgb.shape[:2];u=min(w,h)
    signed=rgb.astype(np.int16)
    vv,xs=_signals(signed)
    hh,ys=_signals(signed.transpose(1,0,2))
    valid_rows=ys[(ys>4)&(ys<h-4)]
    found=[]
    trim=max(2,round(u*.004))
    xs=xs[(xs>=trim)&(xs<w-trim)]
    xx=xs[:,None];rr=xs[None,:]
    span=np.maximum(1,rr-xx)
    large=(span>=.095*u)&(span<=.60*u)&(rr>xx)
    for i,y in enumerate(valid_rows):
        for b in valid_rows[i+1:]:
            height=b-y
            if height<.095*u:continue
            if height>.65*u:break
            vt=(vv[b-trim,xs]-vv[y+trim,xs])/max(1,height-2*trim)
            # Most of any complete photo supports each side; a single side can be occluded.
            upper=hh[:,y];lower=hh[:,b]
            a=(upper[rr-trim]-upper[xx+trim])/np.maximum(1,span-2*trim)
            d=(lower[rr-trim]-lower[xx+trim])/np.maximum(1,span-2*trim)
            c=vt[:,None];f=vt[None,:]
            weakest=np.minimum(np.minimum(a,d),np.minimum(c,f))
            strongest=np.maximum(np.maximum(a,d),np.maximum(c,f))
            total=a+d+c+f
            quality=(total-.43*weakest)/3.57
            yes=large&(span>=.54*height)&(span<1.9*height)&(weakest>.22)&(quality>.51)
            ii,jj=np.nonzero(yes)
            if not len(ii):continue
            order=np.argsort(quality[ii,jj])[-7:]
            for k in order:
                j,l=ii[k],jj[k]
                s=float(quality[j,l])
                box=(int(xs[j]),int(y),int(xs[l]),int(b))
                # Side length discourages inner windows; the bonus is bounded.
                x,yt,r,ba=box
                s+=.11*min(1,min(r-x,ba-yt)/(.28*u))
                found.append((s,box,'four-edge'))
    return found,vv,hh


def _full_plate(box,neutral):
    """Track a surrounding near-neutral mount away from the photo content."""
    x,y,r,b=box
    h,w=neutral.shape
    d=round(.105*min(w,h))
    left=max(0,x-d); right=min(w,r+d)
    top=max(0,y-d); bottom=min(h,b+d)
    midy=slice(y+(b-y)//6,b-(b-y)//6)
    midx=slice(x+(r-x)//6,r-(r-x)//6)
    def span(samples):
        if not len(samples):return 0
        # One-pixel JPEG holes do not terminate a continuous matte.
        good=nd.maximum_filter1d(samples,size=3)>.55
        stop=np.flatnonzero(~good)
        return int(stop[0]) if len(stop) else len(good)
    dx=span(neutral[midy,left:x].mean(0)[::-1])
    dr=span(neutral[midy,r:right].mean(0))
    dy=span(neutral[top:y,midx].mean(1)[::-1])
    db=span(neutral[b:bottom,midx].mean(1))
    return (x-dx,y-dy,r+dr,b+db)


def _choose(rgb,strong,edges,vv,hh):
    h,w=rgb.shape[:2];u=min(w,h)
    neutral=(rgb.min(2)>189)&(np.ptp(rgb,axis=2)<51)
    picked=strong.copy()
    available=np.ones((h,w),bool)
    pad=max(3,round(.004*u))
    def protect(box):
        x,y,r,b=box
        available[max(0,y-pad):b+pad,max(0,x-pad):r+pad]=False
    for _,box,_ in strong:
        protect(_full_plate(box,neutral))
    seen={}
    for score,box,method in edges:
        if any(_overlap(a,box)>.76*min(_area(a),_area(box)) for _,a,_ in strong):
            continue
        if score<.57:continue
        seen[box]=_rim(box,neutral)
    if not seen:
        return picked
    boxes=np.array(list(seen),int)
    rim=np.array(list(seen.values()),'float32')
    x,y,r,b=boxes.T
    alive=np.ones(len(boxes),bool)
    ey=np.diff(vv,axis=0)
    ex=np.diff(hh,axis=0)
    width,height=r-x,b-y
    trim=max(2,round(u*.004))
    for _ in range(max(1,20-len(picked))):
        # Build line integrals after masking known nearer layers. Nearby
        # photo outlines no longer masquerade as an edge for the next photo.
        vy=np.pad(np.cumsum(ey*available,axis=0,dtype=np.float32),((1,0),(0,0)))
        vx=np.pad(np.cumsum(ex*available.T,axis=0,dtype=np.float32),((1,0),(0,0)))
        cy=np.pad(np.cumsum(available,axis=0,dtype=np.int32),((1,0),(0,0)))
        cx=np.pad(np.cumsum(available.T,axis=0,dtype=np.int32),((1,0),(0,0)))
        def means(integral,counts,a,d,ids):
            n=counts[d,ids]-counts[a,ids]
            return (integral[d,ids]-integral[a,ids])/np.maximum(1,n),(n/(d-a))
        a,sa=means(vy,cy,y+trim,b-trim,x)
        c,sc=means(vy,cy,y+trim,b-trim,r)
        d,sd=means(vx,cx,x+trim,r-trim,y)
        e,se=means(vx,cx,x+trim,r-trim,b)
        sides=np.stack([a,c,d,e])
        chance=np.stack([sa,sc,sd,se])
        # A hidden corner can be inferred from the visible continuation of
        # both adjoining sides, but not from a completely unsupported side.
        weak=sides.min(0)
        good=(chance.min(0)>.21)&(weak>.245)&(np.sort(sides,axis=0)[1]>.38)
        score=sides.mean(0)+.18*weak+.11*rim+.14*np.minimum(1,np.minimum(width,height)/(.28*u))
        # Penalize spanning an independent long internal cut when the region
        # is already partly hidden. This blocks a merge across a gap whose far
        # edge happens to lie on another tile.
        for j in np.flatnonzero(good&alive&(chance.min(0)<.87)&(score>.68)):
            lw=max(20,int(.18*width[j])); lh=max(20,int(.18*height[j]))
            vxrange=np.arange(x[j]+lw,r[j]-lw)
            vyrange=np.arange(y[j]+lh,b[j]-lh)
            vxcount=cy[b[j]-trim,vxrange]-cy[y[j]+trim,vxrange]
            vycount=cx[r[j]-trim,vyrange]-cx[x[j]+trim,vyrange]
            px=(vy[b[j]-trim,vxrange]-vy[y[j]+trim,vxrange])/np.maximum(1,vxcount)
            py=(vx[r[j]-trim,vyrange]-vx[x[j]+trim,vyrange])/np.maximum(1,vycount)
            ex0=np.max(np.where(vxcount>.29*height[j],px,0),initial=0)
            ey0=np.max(np.where(vycount>.29*width[j],py,0),initial=0)
            score[j]-=.49*max(0,ex0-.58,ey0-.58)
        score[~(good&alive)]=0
        new=None
        for j in np.argsort(-score):
            if score[j]<.70:break
            box=tuple(map(int,boxes[j]))
            if not _texture(rgb,box):
                alive[j]=False
                continue
            if any(_overlap(a,box)>.37*min(_area(a),_area(box)) for _,a,_ in picked):
                alive[j]=False
                continue
            new=box
            tag='partly-covered' if chance[:,j].min()<.83 else 'four-edge'
            picked.append((float(score[j]),box,tag))
            protect(_full_plate(box,neutral) if rim[j]>.37 else box)
            alive[j]=False
            break
        if new is None:break
    return picked


def _grid_refine(rgb,picked):
    """Refine a repeated-cell layout only after six independent visual matches."""
    if len(picked)<6:return picked
    h,w=rgb.shape[:2]
    boxes=np.array([a for _,a,_ in picked])
    widths=boxes[:,2]-boxes[:,0]
    heights=boxes[:,3]-boxes[:,1]
    dims=np.stack([widths,heights],axis=1)
    alike=np.all(np.abs(np.log(dims[:,None]/dims[None,:]))<.18,axis=2)
    same=alike[np.argmax(alike.sum(1))]
    if same.sum()<6:return picked
    seeds=boxes[same]
    aw,ah=np.median(dims[same],axis=0)
    if not .68<aw/ah<1.53:return picked
    def groups(axis,cell):
        values=seeds[:,axis]
        groups=[]
        for j in np.argsort(values):
            if groups and values[j]-np.median(values[groups[-1]])<.17*cell:
                groups[-1].append(j)
            else:
                groups.append([j])
        groups=[g for g in groups if len(g)>=2]
        if not 3<=len(groups)<=8:return []
        origins=np.array([np.median(values[g]) for g in groups])
        gap=np.diff(origins)
        if gap.max()>1.40*gap.min() or gap.min()<.80*cell or gap.max()>1.66*cell:
            return []
        return [[int(round(np.median(seeds[g,i]))) for i in (axis,axis+2)] for g in groups]
    xx=groups(0,aw)
    yy=groups(1,ah)
    if not xx or not yy or same.sum()<.62*len(xx)*len(yy):return picked
    signed=rgb.astype(np.int16)
    v,_=_signals(signed)
    q,_=_signals(signed.transpose(1,0,2))
    result=[]
    for y,b in yy:
        for x,r in xx:
            box=(x,y,r,b)
            if not (0<x<r<w and 0<y<b<h) or not _texture(rgb,box):
                continue
            known=[(score,pos,method) for score,pos,method in picked
                   if _overlap(pos,box)>.70*_area(box) and _overlap(pos,box)>.45*_area(pos)]
            if not known:
                inset=max(4,round(.075*min(aw,ah)))
                # Don't mistake a flat picture drawn on the paper (e.g. a
                # sticker-only center cell) for a missing photographic tile.
                if not _texture(rgb,(x+inset,y+inset,r-inset,b-inset)):
                    continue
                core=signed[y+inset:b-inset,x+inset:r-inset]
                edge=np.concatenate([signed[y:b,max(0,x-inset)],signed[y:b,min(w-1,r+inset)],
                                     signed[max(0,y-inset),x:r],signed[min(h-1,b+inset),x:r]])
                plain=np.median(edge,axis=0)
                if (np.abs(core-plain).max(2)<20).mean()>.48:
                    continue
                # A lattice cell is still a proposal, not an invented photo.
                # Requiring three independently supported visible sides and
                # significant colour entropy rejects a flat sticker cell.
                def probe(prefix,start,end,axis):
                    d=max(4,round(.050*min(aw,ah)))
                    line=prefix[end,max(0,axis-d):axis+d+1]-prefix[start,max(0,axis-d):axis+d+1]
                    return float(line.max()/(end-start))
                trimx=max(4,round(.19*(r-x)))
                trimy=max(4,round(.19*(b-y)))
                scores=[probe(v,y+trimy,b-trimy,x),probe(v,y+trimy,b-trimy,r),
                        probe(q,x+trimx,r-trimx,y),probe(q,x+trimx,r-trimx,b)]
                if np.sort(scores)[1]<.32 or np.mean(scores)<.38:continue
            result.append(((max(t[0] for t in known) if known else .73),box,
                           'aligned-grid' if known else 'grid-photo-evidence'))
    return result if len(result)>=len(seeds)-1 else picked


def photo_candidates(source):
    """Return native rectilinear aperture hypotheses with a ranking score (not a probability)."""
    im=source if isinstance(source,Image.Image) else Image.fromarray(source)
    rgb=np.asarray(im.convert('RGB'))
    h,w=rgb.shape[:2]
    if min(w,h)<96:return []
    reduced=im.convert('RGB')
    reduced.thumbnail((1600,1600),Image.Resampling.LANCZOS)
    a=np.asarray(reduced)
    known=_holes(a)
    squares=square_candidates(a) if not known else []
    relative=np.array([min(r,b) for _,_,r,b in squares],float)
    calibrated=(len(relative)>=2 and relative.max()<1.58*relative.min())
    if calibrated:
        picked=[(.81,(x,y,x+ww,y+hh),'square-paper') for x,y,ww,hh in squares]
    else:
        edges,vv,hh=_candidate_lines(a,known)
        picked=_choose(a,known,edges,vv,hh)
    picked=_grid_refine(a,picked)
    sw,sh=w/reduced.width,h/reduced.height
    out=[]
    ranked=sorted(enumerate(picked,1),key=lambda l:(l[1][1][1],l[1][1][0]))
    for front_rank,(score,(x,y,r,b),reason) in ranked:
        x,y,r,b=round(x*sw),round(y*sh),round(r*sw),round(b*sh)
        out.append(dict(bbox=[x,y,r-x,b-y],polygon=_rect(x,y,r,b),
                        front_rank=front_rank,score=round(float(score/1.40),3),method=reason))
    return out
