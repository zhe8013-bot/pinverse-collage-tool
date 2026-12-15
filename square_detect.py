"""Optional photo rectangle suggestions; no RGB reconstruction is performed."""
import numpy as np
from scipy import ndimage as nd


def edge_signals(a):
    # Responses 1 and 3 px across a line handle both hard cuts and resampled JPEG edges.
    weak = np.abs(a[:,1:]-a[:,:-1]).max(2)
    wide = np.abs(a[:,3:]-a[:,:-3]).max(2)
    edge = np.minimum(1,weak/60).astype('float32')
    edge[:,1:-1] = .52*edge[:,1:-1]+.48*np.minimum(1,wide/90)
    edge = np.pad(edge,((0,0),(1,0)))
    smooth = nd.uniform_filter1d(edge, max(9,round(min(edge.shape)*.073)), axis=0)
    amp = smooth.max(0)
    candidates = (amp==nd.maximum_filter1d(amp,9)) & (amp>.34)
    line = np.flatnonzero(candidates)
    if len(line)>100:
        line = np.sort(line[np.argsort(-amp[line])[:100]])
    return np.pad(edge.cumsum(0),((1,0),(0,0))), line


def square_candidates(rgb):
    """Generate from opposing edges plus one perpendicular seed, then validate all 4 sides."""
    h,w = rgb.shape[:2]
    signed = rgb.astype('int16')
    vx = edge_signals(signed)
    vy = edge_signals(signed.transpose((1,0,2)))
    u = min(w,h)
    candidates=[]
    for flip, ((v,xs),(y,ys)) in enumerate(((vx,vy),(vy,vx))):
        H = v.shape[0]-1
        for i,x in enumerate(xs):
            for r in xs[i+1:]:
                side = r-x
                if not .076*u <= side <= .42*u:
                    continue
                cross = (y[r]-y[x])/side
                good = ys[cross[ys]>.42]
                if not len(good): continue
                radius = max(3,int(.034*side))
                for line in good:
                    for delta in (side,-side):
                        other = line+delta
                        if not radius<other<H-radius: continue
                        a = other-radius
                        other = a+int(cross[a:other+radius+1].argmax())
                        t,b = sorted((line,other))
                        edges = np.array([(v[b,x]-v[t,x])/(b-t),(v[b,r]-v[t,r])/(b-t),cross[t],cross[b]])
                        if edges.min()<.13 or np.sort(edges)[1]<.32 or edges.mean()<.545: continue
                        box = (t,x,b,r) if flip else (x,t,r,b)
                        candidates.append((float(edges.mean()+.2*edges.min()), tuple(map(int,box))))
    used = np.zeros((h,w),bool)
    output=[]
    # A complete photo has calm paper immediately outside most of its boundary.
    # This penalizes small, high-contrast squares nested inside a larger photograph.
    ranked = []
    for score,(x,t,r,b) in set(candidates):
        d = min(6,x-1,t-1,w-r-2,h-b-2)
        if d < 1: continue
        outer = np.concatenate([signed[t:b,x-d],signed[t:b,r+d],signed[t-d,x:r],signed[b+d,x:r]])
        calm = (np.abs(np.diff(outer,axis=0)).max(1)<16).mean()
        if calm < .76: continue
        ranked.append((score+.61*calm+.2*(r-x)/u,(x,t,r,b)))
    for _,(x,t,r,b) in sorted(ranked,reverse=True):
        if used[t:b,x:r].mean()>.06: continue
        patch=rgb[t:b,x:r]
        # Avoid calling neat line-art, dark text or flat frame rectangles photos.
        bins=(patch[::2,::2].reshape(-1,3).astype(np.int32)//16)@[256,16,1]
        freq=np.bincount(bins)
        p=freq[freq>0]/len(bins)
        if -(p*np.log(p)).sum()<2.44: continue
        used[t:b,x:r]=True
        output.append([x,t,r-x,b-t])
    return sorted(output,key=lambda b:(b[1],b[0]))
