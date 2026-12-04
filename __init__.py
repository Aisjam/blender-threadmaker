# SPDX-License-Identifier: GPL-3.0-or-later
"""ThreadMaker: connected helical topology for cylindrical face bands."""
import math
from collections import Counter, defaultdict
import heapq
from bisect import bisect_left,bisect_right
import bpy
import bmesh
from mathutils import Vector
from bpy.props import FloatProperty, IntProperty, EnumProperty, BoolProperty

bl_info = {
    "name": "ThreadMaker", "author": "Aisjam", "version": (0, 4, 0),
    "blender": (4, 2, 0), "location": "Mesh Edit Mode > Mesh > ThreadMaker",
    "description": "Create connected helical thread geometry in cylindrical face bands",
    "category": "Mesh",
}
TAU = 2 * math.pi

def mean(vs):
    return sum((v.co for v in vs), Vector((0,0,0))) / len(vs)

def boundary_loops(faces):
    counts = Counter(e for f in faces for e in f.edges)
    edges = [e for e,n in counts.items() if n == 1]
    if any(n > 2 for n in counts.values()):
        raise ValueError("Selected region contains non-manifold edges.")
    adj = {}
    for e in edges:
        a,b=e.verts
        adj.setdefault(a,[]).append(b); adj.setdefault(b,[]).append(a)
    if not adj or any(len(ns)!=2 for ns in adj.values()):
        raise ValueError("Select one complete cylindrical face band with two closed boundaries.")
    remaining=set(adj); loops=[]
    while remaining:
        first=next(iter(remaining)); loop=[first]; prev=None; cur=first
        while True:
            nxt=next(n for n in adj[cur] if n!=prev)
            if nxt==first: break
            if nxt in loop: raise ValueError("Boundary loop is not simple.")
            loop.append(nxt); prev,cur=cur,nxt
        remaining.difference_update(loop); loops.append(loop)
    if len(loops)!=2 or len(loops[0])!=len(loops[1]) or len(loops[0])<8:
        raise ValueError("Use two circular boundary loops with equal vertex counts (at least 8).")
    # Also reject disconnected islands within the selected band.
    selected=set(faces); visited={faces[0]}; pending=[faces[0]]
    while pending:
        for e in pending.pop().edges:
            for f in e.link_faces:
                if f in selected and f not in visited:
                    visited.add(f); pending.append(f)
    if len(visited)!=len(selected):
        raise ValueError("Select one connected face band at a time.")
    return loops, set(edges)

def region_from_edges(bm):
    cuts={e for e in bm.edges if e.select and not e.hide}
    if not cuts: raise ValueError("Select two complete circular edge loops.")
    adj=Counter(v for e in cuts for v in e.verts)
    if any(n!=2 for n in adj.values()):
        raise ValueError("Edge mode requires exactly two closed edge loops.")
    remaining={f for e in cuts for f in e.link_faces if not f.hide}
    checked=set(); candidates=[]
    while remaining:
        seed=remaining.pop()
        if seed in checked: continue
        region={seed}; queue=[seed]
        while queue:
            f=queue.pop()
            for e in f.edges:
                if e in cuts: continue
                for g in e.link_faces:
                    if not g.hide and g not in region:
                        region.add(g); queue.append(g)
        checked.update(region);remaining.difference_update(region)
        try:
            fit=cylinder_fit(list(region))
            if fit[-1]==cuts:candidates.append(list(region))
        except ValueError:
            pass
    if len(candidates)!=1:
        raise ValueError("Could not isolate one circular band between the selected loops. Try Face Select.")
    return candidates[0]

def cylinder_fit(faces):
    loops,boundary=boundary_loops(faces)
    c0,c1=map(mean,loops)
    axis=c1-c0; h=axis.length
    if h<1e-7: raise ValueError("Selected band has no height.")
    axis.normalize()
    if axis[max(range(3),key=lambda i:abs(axis[i]))] < 0:
        loops.reverse(); c0,c1=c1,c0; axis=-axis
    # Choose seam from an existing vertex; support rotated local axes.
    seam=min(loops[0],key=lambda v:v.index)
    u=seam.co-c0; u-=axis*u.dot(axis)
    if u.length < 1e-7: raise ValueError("Could not fit cylinder radius.")
    u.normalize(); v=axis.cross(u).normalized()
    def polar(vert,center):
        p=vert.co-center
        return math.atan2(p.dot(v),p.dot(u))%TAU, math.hypot(p.dot(u),p.dot(v)),p.dot(axis)
    low=sorted(loops[0],key=lambda t: (polar(t,c0)[0]+1e-7)%TAU)
    angles=[polar(t,c0)[0] for t in low]
    angles=[0.0 if a>TAU-1e-6 or a<1e-6 else a for a in angles]
    if angles[0]!=0: raise ValueError("Unable to order circular boundary.")
    high=[]; unused=set(loops[1])
    for a in angles:
        t=min(unused,key=lambda k:abs(math.remainder(polar(k,c1)[0]-a,TAU)))
        if abs(math.remainder(polar(t,c1)[0]-a,TAU))>0.015:
            raise ValueError("The two circular loops must have matching angular vertex positions.")
        high.append(t); unused.remove(t)
    r=[]
    for lp,center in ((low,c0),(high,c1)):
        pp=[polar(t,center) for t in lp]; radius=sum(p[1] for p in pp)/len(pp)
        if radius<1e-7 or any(abs(p[1]-radius)>max(radius*.015,1e-7) or abs(p[2])>max(h*.005,1e-7) for p in pp):
            raise ValueError("Boundary loops must be planar and circular. Apply object scale first.")
        r.append(radius)
    # Verify all band vertices lie on the interpolated cylindrical/conical surface.
    for t in {t for f in faces for t in f.verts}:
        a=t.co-c0; z=a.dot(axis); radial=(a-axis*z).length
        expected=r[0]+(r[1]-r[0])*z/h
        if z<-h*.005 or z>h*1.005 or abs(radial-expected)>max(expected*.025,1e-7):
            raise ValueError("Selection must be a cylindrical or gently tapered circular band.")
    score=0
    for f in faces:
        a=f.calc_center_median()-c0; rad=a-axis*a.dot(axis)
        if rad.length: score+=f.normal.dot(rad.normalized())*f.calc_area()
    if abs(score)<1e-12: raise ValueError("Cannot determine face-normal direction.")
    return low,high,angles,c0,axis,u,v,h,r,int(score>0)*2-1,boundary

def clip(poly, level, keep_above, phase):
    result=[]
    for a,b in zip(poly,poly[1:]+poly[:1]):
        va=phase(a)-level; vb=phase(b)-level
        ina=va>=-1e-10 if keep_above else va<=1e-10
        inb=vb>=-1e-10 if keep_above else vb<=1e-10
        if ina: result.append(a)
        if ina!=inb and abs(va-vb)>1e-14:
            t=va/(va-vb)
            result.append((a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t))
    clean=[]
    for p in result:
        if not clean or abs(p[0]-clean[-1][0])>1e-9 or abs(p[1]-clean[-1][1])>1e-9: clean.append(p)
    if len(clean)>1 and abs(clean[0][0]-clean[-1][0])<1e-9 and abs(clean[0][1]-clean[-1][1])<1e-9: clean.pop()
    return clean

def thread_profile(width, taper, bevel=0.0, segments=3):
    """Build the cross-section in pitch/depth space, before any axial runout.

    Bevel trims a fraction of the adjacent profile edges; quadratic corner
    segments then join the two tangent points. No mesh bevel is used.
    """
    a=(1-width)*.5; b=a+width*taper*.5; c=1-b; d=1-a
    sharp=[(0.,0.),(a,0.),(b,1.),(c,1.),(d,0.),(1.,0.)]
    if bevel<=0:
        return sharp
    profile=[sharp[0]]
    trim=min(bevel,.45)
    for i in range(1,len(sharp)-1):
        prev,cur,nxt=sharp[i-1:i+2]
        start=tuple(cur[j]+trim*(prev[j]-cur[j]) for j in range(2))
        end=tuple(cur[j]+trim*(nxt[j]-cur[j]) for j in range(2))
        for k in range(segments+1):
            t=k/segments
            profile.append(tuple((1-t)**2*start[j]+2*t*(1-t)*cur[j]+t*t*end[j] for j in range(2)))
    profile.append(sharp[-1])
    return profile

def profile_height(profile,q):
    q=q%1.
    for (x0,y0),(x1,y1) in zip(profile,profile[1:]):
        if q<=x1:
            return y0+(y1-y0)*(q-x0)/(x1-x0)
    return 0.

def smoothstep(t):
    t=max(0.,min(1.,t))
    return t*t*(3-2*t)

def quad_end_patches(coords,params,faces,selected,point,boundary,phase,shape,m,run,h):
    """Pair odd-sided cells through the face dual graph, splitting only
    internal edges. Convert local affected cells into quads using alternating
    centre fans; inset-ring templates handle collinear boundary vertices.
    Original boundary edges and unaffected helical quads stay untouched.
    """
    edge_faces=defaultdict(list)
    for fi,face in enumerate(faces):
        for a,b in zip(face,face[1:]+face[:1]):
            edge_faces[tuple(sorted((a,b)))].append(fi)
    adj=[[] for _ in faces]
    for edge,inc in edge_faces.items():
        if len(inc)==2:
            a,b=inc;adj[a].append((b,edge));adj[b].append((a,edge))
    def local_phase(a,b):
        x,z=params[a];y,w=params[b]
        y=x+math.remainder(y-x,TAU)
        return phase((x,z)),phase((y,w))
    def crossing_cost(edge):
        a,b=edge;z=(params[a][1]+params[b][1])*.5
        if z<=m+run or z>=h-m-run:return 1
        q0,q1=local_phase(a,b);mid=(q0+q1)*.5
        # If an odd end requires a route across the band, follow the valley
        # helical strip rather than crossing crest and flank edge flows.
        return 1000 if abs(q0-q1)<1e-6 else 5+int(50*shape(mid))
    costs={e:crossing_cost(e) for e,inc in edge_faces.items() if len(inc)==2}
    odd={i for i,f in enumerate(faces) if len(f)%2}
    splits=set()
    if len(odd)%2:raise ValueError("Quad transition has an odd boundary count.")
    # Prefer pairing directly within the end patches over cutting into regular strips.
    while odd:
        start=min(odd);targets=odd-{start}
        heap=[(0,start)];dist={start:0};prev={};end=None
        while heap:
            cost,v=heapq.heappop(heap)
            if cost!=dist.get(v):continue
            if v in targets:end=v;break
            for w,e in adj[v]:
                weight=(1 if len(faces[w])!=4 else 5)+costs[e]
                nc=cost+weight
                if nc<dist.get(w,float('inf')):
                    dist[w]=nc;prev[w]=(v,e);heapq.heappush(heap,(nc,w))
        if end is None:raise ValueError("Could not pair all quad transition boundaries.")
        cur=end
        while cur!=start:
            cur,e=prev[cur]
            if e in splits:splits.remove(e)
            else:splits.add(e)
        odd.remove(start);odd.remove(end)
    if splits & boundary:raise ValueError("Quad conversion would alter the original boundary.")
    def uv(ids):
        a0=params[ids[0]][0]
        return [(a0+math.remainder(params[i][0]-a0,TAU),params[i][1]) for i in ids]
    def new(p):
        idx=len(coords);params.append((p[0]%TAU,p[1]));coords.append(point(p));return idx
    def avg(xys):return (sum(p[0] for p in xys)/len(xys),sum(p[1] for p in xys)/len(xys))
    mid={}
    for e in sorted(splits):
        mid[e]=new(avg(uv(list(e))))
    result=[];flags=[]
    def append(f,sel):
        result.append(f);flags.append(sel)
    # Measure collinearity in locally scaled unwrapped coordinates.
    def corner_quality(poly):
        pts=uv(poly)
        ax=(max(p[0] for p in pts)-min(p[0] for p in pts)) or 1
        az=(max(p[1] for p in pts)-min(p[1] for p in pts)) or 1
        xy=[(x/ax,z/az) for x,z in pts];scores=[]
        for a,b,c in zip(xy[-1:]+xy[:-1],xy,xy[1:]+xy[:1]):
            u=(a[0]-b[0],a[1]-b[1]);v=(c[0]-b[0],c[1]-b[1])
            den=math.hypot(*u)*math.hypot(*v)
            scores.append(abs(u[0]*v[1]-u[1]*v[0])/den if den>1e-14 else 0)
        return min(scores)
    for f,sel in zip(faces,selected):
        expanded=[]
        for a,b in zip(f,f[1:]+f[:1]):
            expanded.append(a)
            e=tuple(sorted((a,b)))
            if e in mid:expanded.append(mid[e])
        # For parity routes through ordinary quads, use a clean strip split
        # instead of creating a star or an inset patch along the entire helix.
        if len(f)==4:
            em=[mid.get(tuple(sorted((a,b)))) for a,b in zip(f,f[1:]+f[:1])]
            es=[i for i,x in enumerate(em) if x is not None]
            if len(es)==2 and (es[1]-es[0])==2:
                j=es[0];a,b,c,d=[f[(j+k)%4] for k in range(4)]
                x,y=em[j],em[(j+2)%4]
                append([a,x,y,d],sel);append([x,b,c,y],sel);continue
            if len(es)==4:
                ci=new(avg(uv(f)))
                for j in range(4):append([f[j],em[j],ci,em[(j-1)%4]],sel)
                continue
        count=len(expanded)
        if count%2:raise ValueError("Quad transition parity failed.")
        if count==4 and (len(f)==4 or corner_quality(expanded)>1e-5):
            append(expanded,sel);continue
        center=avg(uv(expanded))
        # One centre vertex, choose alternating spokes for the best corners.
        ci=new(center)
        def fan(ids,offset):
            n=len(ids)
            return [[ids[j%n],ids[(j+1)%n],ids[(j+2)%n],ci] for j in range(offset,offset+n,2)]
        options=[fan(expanded,k) for k in (0,1)]
        best=max(options,key=lambda qs:min(corner_quality(q) for q in qs))
        if count>4 and min(corner_quality(q) for q in best)>1e-5:
            for q in best:append(q,sel)
        else:
            # Inset ring avoids a 180-degree corner on an edge that was split.
            # This is local, and does not propagate subdivision outside the cell.
            # Alternate inner points are placed around a small convex ring rather
            # than duplicating collinear vertices on the original polygon.
            xy=uv(expanded);cx,cz=center
            sx=max(abs(x-cx) for x,z in xy);sz=max(abs(z-cz) for x,z in xy)
            ring=[]
            # Preserve angular ordering and use a small homothetic inset.
            # Nudge each inner point toward the mid-angle of its neighbours.
            for j,(x,z) in enumerate(xy):
                a=xy[j-1];b=xy[(j+1)%count]
                tx=.75*x+.125*(a[0]+b[0]);tz=.75*z+.125*(a[1]+b[1])
                ring.append(new((cx+.48*(tx-cx),cz+.48*(tz-cz))))
            for j in range(count):
                k=(j+1)%count;append([expanded[j],expanded[k],ring[k],ring[j]],sel)
            if count==4:
                append(ring,sel)
                # ci unused: remove it in final compact pass.
            else:
                options=[fan(ring,k) for k in (0,1)]
                best=max(options,key=lambda qs:min(corner_quality(q) for q in qs))
                for q in best:append(q,sel)
    # Compact unused centre points while keeping existing boundary indices.
    used={v for f in result for v in f}
    remap={old:new for new,old in enumerate(sorted(used))}
    coords=[coords[i] for i in sorted(used)]
    result=[[remap[i] for i in f] for f in result]
    counts=Counter(tuple(sorted((a,b))) for f in result for a,b in zip(f,f[1:]+f[:1]))
    if any(len(f)!=4 or len(set(f))!=4 for f in result) or {e for e,n in counts.items() if n==1}!=boundary or any(n>2 for n in counts.values()):
        raise ValueError("Quad runout failed topology validation.")
    return coords,result,flags

def dissolve_inactive_runout(coords,params,faces,selected,fit,depth,m,run,threshold):
    """Remove redundant zero-relief edges in the end zones only.
    Keep original rim vertices and the cylinder's angular columns.
    """
    low,high,angles,c0,axis,u,v,h,rs,normal_dir,_=fit
    n=len(low);base_count=2*n
    tol=max(abs(depth)*threshold, max(rs)*1e-6)
    def radial_error(i):
        p=coords[i]-c0;z=p.dot(axis)
        return abs((p-axis*z).length-(rs[0]+(rs[1]-rs[0])*z/h))
    def at_end(i):
        z=params[i][1];return z<=m+run+1e-7*h or z>=h-m-run-1e-7*h
    inactive=[radial_error(i)<=tol and at_end(i) for i in range(len(coords))]
    bm=bmesh.new()
    try:
        ids=bm.verts.layers.int.new("threadmaker_source")
        flag=bm.faces.layers.int.new("threadmaker_selected")
        vs=[bm.verts.new(co) for co in coords]
        for i,v in enumerate(vs):v[ids]=i
        for fs,sel in zip(faces,selected):
            f=bm.faces.new([vs[i] for i in fs])
            f[flag]=int(sel and not all(inactive[i] for i in fs))
        bm.normal_update()
        def flat(f):
            return not f[flag] and all(inactive[v[ids]] for v in f.verts)
        cuts=[]
        for e in bm.edges:
            if len(e.link_faces)!=2:continue
            a,b=[v[ids] for v in e.verts]
            if (a<base_count and b<base_count) or not(inactive[a] and inactive[b]):continue
            if abs(math.remainder(params[a][0]-params[b][0],TAU))<1e-6:continue
            if all(flat(f) for f in e.link_faces):cuts.append(e)
        if cuts:
            bmesh.ops.dissolve_edges(bm,edges=cuts,use_verts=False,use_face_split=False)
        # Delete only redundant degree-two vertices on the same original
        # angular column; never alter the two input boundary rings.
        dissolve=[]
        for v in bm.verts:
            i=v[ids]
            if i<base_count or not inactive[i] or len(v.link_edges)!=2:continue
            a,b=[e.other_vert(v) for e in v.link_edges]
            ai,bi=a[ids],b[ids]
            if not(inactive[ai] and inactive[bi]):continue
            if max(abs(math.remainder(params[j][0]-params[i][0],TAU)) for j in (ai,bi))>1e-6:continue
            if (a.co-v.co).dot(b.co-v.co)>=0:continue
            if any(f[flag] for f in v.link_faces):continue
            dissolve.append(v)
        if dissolve:
            bmesh.ops.dissolve_verts(bm,verts=dissolve,use_face_split=False,use_boundary_tear=False)
        # Some snapped cells may have produced unused vertices.
        for v in list(bm.verts):
            if not v.link_edges and v[ids]>=base_count:bm.verts.remove(v)
        ordered=sorted(bm.verts,key=lambda v:v[ids])
        if [v[ids] for v in ordered[:base_count]]!=list(range(base_count)):
            raise ValueError("Runout cleanup changed the original cylinder rims.")
        idx={v:i for i,v in enumerate(ordered)}
        out=[v.co.copy() for v in ordered]
        fs=[[idx[v] for v in f.verts] for f in bm.faces]
        sel=[bool(f[flag]) for f in bm.faces]
        return out,fs,sel
    finally:
        bm.free()

def make_plan(fit, turns, width, taper, depth, margin, runout, starts, handed, direction, cut_only, pitch_override=None, bevel=0., bevel_segments=3, quad_runout=True, runout_mode="DEPTH", runout_samples=0, snap_runout=False, snap_threshold=.025):
    low,high,angles,c0,axis,u,v,h,rs,normal_dir,boundary=fit
    n=len(low)
    # Reserve a small planar transition band at both ends, keeping all original boundary verts.
    m=h*margin
    active=h-2*m
    pitch=active/turns if pitch_override is None else pitch_override
    turns=math.ceil(active/pitch-1e-9)
    if turns>48: raise ValueError("Pitch too small: more than 48 ridges in the selected band.")
    run=min(runout*pitch,active*.5)
    # Even at zero runout use a very small transition to ensure boundary is flush.
    run=max(run,active*1e-5)
    profile=thread_profile(width,taper,0. if cut_only else bevel,bevel_segments)
    breaks=[p[0] for p in profile]
    handed_sign=1 if handed=="RIGHT" else -1
    def phase(p): return (p[1]-m)/pitch-handed_sign*starts*p[0]/TAU
    def shape(q): return profile_height(profile,q)
    s=normal_dir if direction=="AUTO" else (1 if direction=="OUT" else -1)
    if not cut_only and depth>=min(rs)*.95: raise ValueError("Thread depth is too large for this radius.")
    # Use normalized z coordinates for robust welding on small or large models.
    coords=[]; keys={}; faces=[]; selected=[]; params=[]
    # indices 0..2n-1 are pre-existing boundary vertices
    coords.extend([t.co.copy() for t in low+high])
    params.extend([(a,0.) for a in angles]+[(a,h) for a in angles])
    def point(p):
        theta,z=p;at=theta%TAU
        t=min((z-m)/run,(h-m-z)/run)
        f=smoothstep(t);q=phase((at,z))
        # Width narrowing is evaluated in phase space, with a nonzero floor.
        # A short depth fade in Width mode keeps both boundary rings flush.
        if runout_mode!="DEPTH" and not cut_only:
            factor=.25+.75*f
            q=((q%1.)-.5)/factor+.5
            value=shape(q) if 0<=q<=1 else 0.
            if runout_mode=="WIDTH":f=smoothstep(t*4.)
        else:value=shape(q)
        delta=0 if cut_only else depth*s*value*f
        if snap_runout and not cut_only and (z<=m+run or z>=h-m-run) and abs(delta)<=depth*snap_threshold:
            delta=0.
        r=rs[0]+(rs[1]-rs[0])*z/h+delta
        return c0+axis*z+(u*math.cos(at)+v*math.sin(at))*r
    def vid(p):
        theta,z=p
        if snap_runout and not cut_only and (abs(z-m)<h*1e-8 or abs(z-(h-m))<h*1e-8):
            # Snap intersections on the end rings to the closest original
            # radial column, instead of introducing extra angular vertices.
            theta=min(angles+[TAU],key=lambda a:abs(a-theta))
        at=theta%TAU
        if at<1e-6 or TAU-at<1e-6: at=0.0
        k=(round(at*1e6),round(z/h*1e6))
        for dx in (-1,0,1):
            for dy in (-1,0,1):
                near=(k[0]+dx,k[1]+dy)
                if near in keys:
                    return keys[near]
        idx=len(coords);keys[k]=idx
        params.append((at,z));coords.append(point((at,z)))
        return idx
    def add_face(ids, chosen):
        ids=list(dict.fromkeys(ids))
        if len(ids)<3:return
        if normal_dir<0: ids.reverse()
        faces.append(ids);selected.append(chosen)
    if quad_runout or snap_runout:
        # No horizontal cuts in the default path. Existing helical strips
        # carry the fade; optional samples are confined to the end regions.
        levels=[m,h-m]
        if runout_samples and not cut_only:
            for j in range(1,runout_samples+1):
                t=j/runout_samples
                levels.extend([m+run*t,h-m-run*t])
        levels=sorted(set(levels))
    else:
        levels=sorted(set([m,m+run,h-m-run,h-m]))
        if bevel>0 and not cut_only and run>active*1e-4:
            levels=sorted(set(levels+[m+run/3,m+2*run/3,h-m-run/3,h-m-2*run/3]))
    if runout_mode!="DEPTH" and not cut_only:
        # Keep samples along narrowed crest and flank profiles, including
        # a midpoint that preserves a visible crest at short widths.
        breaks=sorted(set(breaks+[.5]+[.5+(x-.5)*.25 for x in breaks]+[.5+(x-.5)*.625 for x in breaks]))

    # Estimate maximum subdivisions before mutating BMesh.
    if n*(turns+starts+4)*len(breaks)*5>450000:
        raise ValueError("Thread selection would be too dense. Reduce turns or cylinder segments.")
    for i in range(n):
        t0=angles[i];t1=angles[i+1] if i+1<n else TAU
        bot=[];top=[]
        for z0,z1 in zip(levels,levels[1:]):
            if z1-z0<h*1e-10:continue
            quad=[(t0,z0),(t1,z0),(t1,z1),(t0,z1)]
            qmin=min(map(phase,quad));qmax=max(map(phase,quad))
            for j in range(math.floor(qmin)-1,math.ceil(qmax)+1):
                for k in range(len(breaks)-1):
                    lo=j+breaks[k];hi=j+breaks[k+1]
                    if hi<qmin-1e-10 or lo>qmax+1e-10:continue
                    p=clip(clip(quad,lo,True,phase),hi,False,phase)
                    if len(p)<3:continue
                    area=sum(A[0]*B[1]-B[0]*A[1] for A,B in zip(p,p[1:]+p[:1]))
                    if area<h*1e-12:continue
                    ids=[vid(x) for x in p]
                    mid=(breaks[k]+breaks[k+1])/2
                    add_face(ids,shape(mid)>1e-6 if cut_only else shape(mid)>.99999)
                    for xy,ix in zip(p,ids):
                        if abs(xy[1]-m)<h*1e-8:bot.append((xy[0],ix))
                        if abs(xy[1]-(h-m))<h*1e-8:top.append((xy[0],ix))
        j=(i+1)%n
        bot=list(dict.fromkeys(ix for _,ix in sorted(bot)))
        top=list(dict.fromkeys(ix for _,ix in sorted(top)))
        if len(bot)<2 or len(top)<2:raise ValueError("Unable to construct end transitions.")
        add_face([i,j]+bot[::-1],False)
        add_face(top+[n+j,n+i],False)
    if snap_runout and not cut_only:
        # Snapping can collapse a narrow boundary cell onto a single
        # angular column. Remove these zero-width cells and conform every
        # surviving column edge to its neighbours, avoiding T-junctions.
        columns=defaultdict(list)
        for ix,(ang,z) in enumerate(params):
            columns[round(ang,6)].append((z,ix))
        for items in columns.values():items.sort()
        fs=[];flags=[]
        for f,flag in zip(faces,selected):
            a0=params[f[0]][0]
            xy=[(a0+math.remainder(params[i][0]-a0,TAU),params[i][1]) for i in f]
            area=abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(xy,xy[1:]+xy[:1])))
            if area<h*1e-12:continue
            out=[]
            for a,b in zip(f,f[1:]+f[:1]):
                out.append(a)
                x,z=params[a];y,w=params[b]
                if abs(math.remainder(x-y,TAU))<1e-7:
                    items=columns[round(x,6)]
                    l=bisect_right(items,(min(z,w)+h*1e-7,float("inf")))
                    r=bisect_left(items,(max(z,w)-h*1e-7,-1))
                    between=items[l:r]
                    if z>w:between.reverse()
                    out.extend(i for t,i in between)
            out=list(dict.fromkeys(out))
            if len(out)>=3:fs.append(out);flags.append(flag)
        faces,selected=fs,flags
    # Topology check: every generated edge must be paired except original boundary rings.
    edge_counts=Counter(tuple(sorted((a,b))) for f in faces for a,b in zip(f,f[1:]+f[:1]))
    expected={tuple(sorted((i,(i+1)%n))) for i in range(n)}|{tuple(sorted((n+i,n+(i+1)%n))) for i in range(n)}
    actual={edge for edge,cnt in edge_counts.items() if cnt==1}
    if actual!=expected or any(c>2 for c in edge_counts.values()):
        raise ValueError("Generated topology did not pass seam/boundary validation. Try a different turn count or margin.")
    if snap_runout and not cut_only:
        coords,faces,selected=dissolve_inactive_runout(coords,params,faces,selected,fit,depth,m,run,snap_threshold)
        counts=Counter(tuple(sorted((a,b))) for f in faces for a,b in zip(f,f[1:]+f[:1]))
        if {e for e,cnt in counts.items() if cnt==1}!=expected or any(cnt>2 for cnt in counts.values()):
            raise ValueError("Snapped runout did not pass boundary validation. Reduce the snap threshold or use Quad Runout.")
    elif quad_runout:
        coords,faces,selected=quad_end_patches(coords,params,faces,selected,point,expected,phase,shape,m,run,h)
    return coords,faces,selected,pitch

def make_cap_plan(fit,pitch,width,taper,depth,margin,starts,handed,bevel,bevel_segments,clearance,wall,relief,invert):
    """Closed annular sleeve. Same phase/profile as the male thread, plus
    radial clearance; the entry end opens to the male's full crest envelope.
    The matching profile stays full-depth elsewhere so the male's runout
    cannot create a locking pocket while the two parts move axially.
    """
    low,high,angles,c0,axis,u,v,h,rs,normal_dir,_=fit
    if clearance<=0 or wall<=0:
        raise ValueError("Cap offset and wall thickness must be positive.")
    if abs(rs[0]-rs[1])>max(clearance*.25,min(rs)*.001):
        raise ValueError("Cap generation requires a cylindrical band (not a tapered neck).")
    n=len(angles); m=h*margin; sign=1 if handed=='RIGHT' else -1
    profile=thread_profile(width,taper,bevel,bevel_segments)
    breaks=[p[0] for p in profile]
    relief_len=min(relief*pitch,h*.8)
    # Keep a minimum open-end transition.
    relief_len=max(relief_len,h*1e-5)
    zrel=h-relief_len if invert else relief_len
    levels=sorted(set([0.,h,zrel]+([h-relief_len/3,h-2*relief_len/3] if invert else [relief_len/3,2*relief_len/3])))
    coords=[]; faces=[]; keys={}; pos=[]
    def phase(p): return (p[1]-m)/pitch-sign*starts*p[0]/TAU
    def vertex(p):
        theta,z=p;at=theta%TAU
        if at<1e-6 or TAU-at<1e-6:at=0.
        key=(round(at*1e6),round(z/h*1e6))
        for dx in (-1,0,1):
            for dy in (-1,0,1):
                k=(key[0]+dx,key[1]+dy)
                if k in keys:return keys[k]
        t=(h-z)/relief_len if invert else z/relief_len
        blend=smoothstep(t)
        # Radius at the entrance = full crest radius; smooth into groove.
        q=profile_height(profile,phase((at,z)))
        r=max(rs)+clearance+depth*(1.-blend*(1.-q))
        idx=len(coords);keys[key]=idx;pos.append((at,z))
        coords.append(c0+axis*z+(u*math.cos(at)+v*math.sin(at))*r)
        return idx
    for i in range(n):
        t0=angles[i];t1=angles[i+1] if i+1<n else TAU
        for z0,z1 in zip(levels,levels[1:]):
            if z1-z0<h*1e-10:continue
            quad=[(t0,z0),(t1,z0),(t1,z1),(t0,z1)]
            qmin=min(map(phase,quad));qmax=max(map(phase,quad))
            for j in range(math.floor(qmin)-1,math.ceil(qmax)+1):
                for k in range(len(breaks)-1):
                    lo=j+breaks[k];hi=j+breaks[k+1]
                    if hi<qmin-1e-10 or lo>qmax+1e-10:continue
                    p=clip(clip(quad,lo,True,phase),hi,False,phase)
                    if len(p)<3:continue
                    area=sum(A[0]*B[1]-B[0]*A[1] for A,B in zip(p,p[1:]+p[:1]))
                    if area<h*1e-12:continue
                    ids=list(dict.fromkeys(vertex(x) for x in p))
                    if len(ids)>=3:faces.append(ids[::-1])
    # Match every inner boundary vertex with an outer one; independently
    # generated rings avoid T-junctions at the annular end faces.
    radius=max(rs)+depth+clearance+wall
    # Use a common angular ring at both ends so the exterior is cylindrical.
    # Boundary vertices vary by phase; merge all angles, then bridge each
    # inner edge to a subset of the common outer ring using a polygon.
    bot=sorted((i for i,p in enumerate(pos) if abs(p[1])<h*1e-7),key=lambda i:pos[i][0])
    top=sorted((i for i,p in enumerate(pos) if abs(p[1]-h)<h*1e-7),key=lambda i:pos[i][0])
    if len(bot)<n or len(top)<n:raise ValueError("Cap boundary generation failed.")
    theta=sorted(set(round(pos[i][0],6) for i in bot+top))
    ob=[];ot=[]
    for z,ring in [(0.,ob),(h,ot)]:
        for a in theta:
            ring.append(len(coords));coords.append(c0+axis*z+(u*math.cos(a)+v*math.sin(a))*radius)
    for i in range(len(theta)):
        j=(i+1)%len(theta)
        faces.append([ob[i],ob[j],ot[j],ot[i]])
    def bridge(inner,outer,upper):
        loc={a:i for i,a in enumerate(theta)}
        for k,i in enumerate(inner):
            j=inner[(k+1)%len(inner)]
            a=loc[round(pos[i][0],6)];b=loc[round(pos[j][0],6)]
            seq=[outer[a]]
            while a!=b:
                a=(a+1)%len(outer);seq.append(outer[a])
            f=([i,j]+seq[::-1])
            # Bottom faces are oriented towards -axis, top towards +axis.
            if upper:f.reverse()
            faces.append(f)
    bridge(bot,ob,False);bridge(top,ot,True)
    counts=Counter(tuple(sorted((a,b))) for f in faces for a,b in zip(f,f[1:]+f[:1]))
    if any(c!=2 for c in counts.values()):raise ValueError("Cap topology did not pass watertightness validation.")
    return coords,faces

class MESH_OT_threadmaker(bpy.types.Operator):
    """Replace a selected cylindrical face band with connected helical topology"""
    bl_idname="mesh.threadmaker"
    bl_label="ThreadMaker"
    bl_options={'REGISTER','UNDO'}
    turns: IntProperty(name="Ridges",description="Number of ridge pitches across active band (lead = pitch × starts)",default=3,min=1,max=48)
    pitch_mode: EnumProperty(name="Pitch Mode",items=[("COUNT","Fit Ridges","Fit an integer number of pitches to the band"),("DISTANCE","Exact Pitch","Specify a distance in scene units")],default="COUNT")
    pitch_distance: FloatProperty(name="Pitch",description="Axial spacing between ridges in scene units",default=.002,min=1e-7,subtype="DISTANCE",unit="LENGTH")
    depth_mode: EnumProperty(name="Depth Mode",items=[("RELATIVE","Relative","Fraction of cylinder radius"),("DISTANCE","Distance","Specify radial depth in scene units")],default="RELATIVE")
    depth_distance: FloatProperty(name="Radial Depth",description="Absolute radial depth in scene units",default=.0008,min=0,subtype="DISTANCE",unit="LENGTH")
    width: FloatProperty(name="Thread Width",description="Base width as a fraction of pitch",default=.55,min=.1,max=.9,subtype='FACTOR')
    depth: FloatProperty(name="Depth",description="Radial depth as fraction of average cylinder radius",default=.10,min=0,max=.8,subtype='FACTOR')
    taper: FloatProperty(name="Flank Taper",description="Fraction of base width devoted to both tapered flanks",default=.5,min=.01,max=.98,subtype='FACTOR')
    bevel: FloatProperty(name="Profile Bevel",description="Round the four profile corners before applying the runout (fraction of adjacent profile segments)",default=0.,min=0.,max=.45,subtype='FACTOR')
    bevel_segments: IntProperty(name="Bevel Segments",description="Number of subdivisions per rounded profile corner",default=3,min=1,max=8)
    generate_cap: BoolProperty(name="Generate Cap Thread",description="Create a matching watertight internal threaded sleeve as a separate loose mesh island",default=False)
    cap_offset: FloatProperty(name="Cap Offset",description="Radial clearance between the male thread and the cap bore",default=.00025,min=1e-7,subtype='DISTANCE',unit='LENGTH')
    cap_wall: FloatProperty(name="Cap Wall",description="Sleeve wall thickness beyond the male crest",default=.0015,min=1e-7,subtype='DISTANCE',unit='LENGTH')
    cap_relief: FloatProperty(name="Base Relief",description="Open-end transition length in pitch units; clears the complete male crest",default=.5,min=.05,max=3.)
    invert_base: BoolProperty(name="Invert Base Direction",description="Move the cap's entry relief to the opposite end of the thread axis",default=False)
    margin: FloatProperty(name="End Margin",description="Unthreaded fraction of full band height at each end",default=.06,min=.01,max=.3,subtype='FACTOR')
    runout: FloatProperty(name="Runout",description="Ramp length at each end in pitch units",default=.4,min=0,max=2)
    topology: EnumProperty(name="Runout Topology",items=[("SNAP","Snapped","Snap end intersections to the original cylinder columns and dissolve inactive edges"),("QUAD","Quad Runout","Use local quad transition patches"),("LEGACY","Legacy","Previous mixed topology with horizontal runout cuts")],default="SNAP")
    snap_threshold: FloatProperty(name="Snap Threshold",description="Flatten and dissolve relief below this fraction of thread depth, only within the end zones",default=.025,min=0.,max=.25,subtype="FACTOR")
    quad_runout: BoolProperty(name="Quad Runout",description="Compatibility with earlier ThreadMaker operator calls",default=True,options={"HIDDEN"})
    runout_mode: EnumProperty(name="Runout Mode",items=[("DEPTH","Depth","Fade the radial profile without narrowing"),("WIDTH","Width","Narrow the profile with a short final depth fade"),("COMBINED","Combined","Narrow and fade the profile")],default="DEPTH")
    runout_samples: IntProperty(name="Runout Samples",description="Extra axial samples inside the runout only (0 uses the helical strip samples)",default=0,min=0,max=4)
    starts: IntProperty(name="Starts",description="Number of independent helical starts",default=1,min=1,max=4)
    handed: EnumProperty(name="Handedness",items=[('RIGHT','Right-handed',''),('LEFT','Left-handed','')],default='RIGHT')
    direction: EnumProperty(name="Thread Direction",items=[('AUTO','Surface Normal','Follow original faces'),('OUT','External','Raise radially outward'),('IN','Internal','Raise radially inward')],default='AUTO')
    cut_only: BoolProperty(name="Cut Only",description="Create helical face strips without raising them; leave the thread band selected for manual modelling",default=False)
    smooth: BoolProperty(name="Smooth Faces",description="Smooth-shade generated faces",default=True)
    @classmethod
    def poll(cls,context):
        return context.mode=='EDIT_MESH' and context.edit_object is not None and context.edit_object.type=='MESH'
    def draw(self,context):
        l=self.layout;l.prop(self,'pitch_mode');l.prop(self,'turns' if self.pitch_mode=='COUNT' else 'pitch_distance');l.prop(self,'starts');l.prop(self,'handed')
        l.prop(self,'width');l.prop(self,'cut_only')
        col=l.column();col.enabled=not self.cut_only;col.prop(self,'depth_mode');col.prop(self,'depth' if self.depth_mode=='RELATIVE' else 'depth_distance');col.prop(self,'taper');col.prop(self,'bevel',slider=True);
        if self.bevel>0:col.prop(self,'bevel_segments')
        col.prop(self,'direction');col.prop(self,'runout')
        l.prop(self,'topology');col.prop(self,'runout_mode')
        if self.topology!='LEGACY':col.prop(self,'runout_samples')
        if self.topology=='SNAP':col.prop(self,'snap_threshold',slider=True)
        l.prop(self,'margin');l.prop(self,'smooth')
        l.label(text="Ridges = pitch intervals, not turns per start.",icon="INFO")
        l.separator()
        cap=l.column();cap.enabled=not self.cut_only;cap.prop(self,'generate_cap')
        if self.generate_cap:
            cap.prop(self,'cap_offset');cap.prop(self,'cap_wall');cap.prop(self,'cap_relief');cap.prop(self,'invert_base')
            cap.label(text="Cap is a selected loose mesh part.",icon='INFO')
    def execute(self,context):
        obj=context.edit_object
        if obj is None:return {'CANCELLED'}
        if max(obj.scale)-min(obj.scale)>1e-5 or min(obj.scale)<=0:
            self.report({'ERROR'},'Apply non-uniform or negative object scale first.');return {'CANCELLED'}
        bm=bmesh.from_edit_mesh(obj.data);bm.normal_update();bm.verts.index_update()
        selection=[f for f in bm.faces if f.select and not f.hide]
        try:
            if not context.tool_settings.mesh_select_mode[2]:
                selection=region_from_edges(bm)
            if not selection:
                raise ValueError("Select all side faces of a cylindrical band or two circular edge loops.")
            fit=cylinder_fit(selection)
            low,high,*_=fit
            scale=obj.matrix_world.to_scale()
            if max(scale)-min(scale)>1e-5 or min(scale)<=0:
                raise ValueError("Apply non-uniform object or parent scale first.")
            depth=self.depth*sum(fit[8])/2 if self.depth_mode=="RELATIVE" else self.depth_distance/scale[0]
            pitch_override=self.pitch_distance/scale[0] if self.pitch_mode=="DISTANCE" else None
            topology=self.topology
            if self.properties.is_property_set("quad_runout") and not self.properties.is_property_set("topology"):
                topology="QUAD" if self.quad_runout else "LEGACY"
            coords,newfaces,chosen,pitch=make_plan(fit,self.turns,self.width,self.taper,depth,self.margin,self.runout,self.starts,self.handed,self.direction,self.cut_only,pitch_override,self.bevel,self.bevel_segments,topology=="QUAD",self.runout_mode,self.runout_samples,topology=="SNAP",self.snap_threshold)
            cap_plan=None
            if self.generate_cap and not self.cut_only:
                sign=fit[9] if self.direction=="AUTO" else (1 if self.direction=="OUT" else -1)
                if sign<0: raise ValueError("Generate Cap Thread requires an outward/external source thread.")
                if depth<=0:raise ValueError("Generate Cap Thread requires nonzero thread depth.")
                cap_plan=make_cap_plan(fit,pitch,self.width,self.taper,depth,self.margin,self.starts,self.handed,self.bevel,self.bevel_segments,self.cap_offset/scale[0],self.cap_wall/scale[0],self.cap_relief,self.invert_base)
        except ValueError as e:
            self.report({'ERROR'},str(e));return {'CANCELLED'}
        old_edges={e for f in selection for e in f.edges};old_verts={v for f in selection for v in f.verts}
        boundary=fit[-1]
        mat=Counter(f.material_index for f in selection).most_common(1)[0][0]
        for f in bm.faces:f.select_set(False)
        bmesh.ops.delete(bm,geom=selection,context='FACES_ONLY')
        for edge in old_edges:
            if edge.is_valid and edge not in boundary and not edge.link_faces:bm.edges.remove(edge)
        keep=set(low+high)
        for vert in old_verts:
            if vert.is_valid and vert not in keep and not vert.link_edges:bm.verts.remove(vert)
        vv=low+high+[bm.verts.new(p) for p in coords[len(low)+len(high):]]
        for ids,sel in zip(newfaces,chosen):
            f=bm.faces.new([vv[i] for i in ids]);f.material_index=mat;f.smooth=self.smooth
            if sel and cap_plan is None:f.select_set(True)
        if cap_plan:
            cap_coords,cap_faces=cap_plan
            cap_verts=[bm.verts.new(p) for p in cap_coords]
            for ids in cap_faces:
                f=bm.faces.new([cap_verts[i] for i in ids]);f.material_index=mat;f.smooth=self.smooth;f.select_set(True)
        bm.normal_update()
        context.tool_settings.mesh_select_mode=(False,False,True)
        bm.select_mode={'FACE'}
        bm.select_flush_mode()
        bmesh.update_edit_mesh(obj.data,loop_triangles=True,destructive=True)
        self.report({'INFO'},f'ThreadMaker: {len(newfaces)} thread faces · pitch {pitch:.5g} local units.'+(' Cap selected; P > Selection to separate.' if cap_plan else ' Re-unwrap UVs as needed.'))
        return {'FINISHED'}

def menu(self,context):
    self.layout.operator(MESH_OT_threadmaker.bl_idname,icon='MOD_SCREW')

def register():
    bpy.utils.register_class(MESH_OT_threadmaker)
    bpy.types.VIEW3D_MT_edit_mesh.append(menu)
    bpy.types.VIEW3D_MT_edit_mesh_context_menu.append(menu)

def unregister():
    bpy.types.VIEW3D_MT_edit_mesh_context_menu.remove(menu)
    bpy.types.VIEW3D_MT_edit_mesh.remove(menu)
    bpy.utils.unregister_class(MESH_OT_threadmaker)

if __name__=='__main__':register()
