"""Bounded simplification of rectilinear contours, never diagonal shortcuts."""
import math

def area(p):return abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(p,p[1:]+p[:1])))/2

def spans(p):return [max(q[k] for q in p)-min(q[k] for q in p) for k in [0,1]]

def clean(p):
    p=[v for i,v in enumerate(p) if v!=p[i-1]]
    while True:
        q=[v for i,v in enumerate(p) if (v[0]-p[i-1][0])*(p[(i+1)%len(p)][1]-v[1])!=(v[1]-p[i-1][1])*(p[(i+1)%len(p)][0]-v[0])]
        if len(q)==len(p):return q
        p=q
        if len(p)<4:return p

def valid(p):
    n=len(p)
    if n<4 or len({tuple(v) for v in p})<n:return False
    edges=list(zip(p,p[1:]+p[:1]))
    if any((a[0]!=b[0] and a[1]!=b[1]) or a==b for a,b in edges):return False
    for i,(a,b) in enumerate(edges):
        for j in range(i+2,n):
            if i==0 and j==n-1:continue
            c,d=edges[j]
            if max(min(a[0],b[0]),min(c[0],d[0]))<=min(max(a[0],b[0]),max(c[0],d[0])) and max(min(a[1],b[1]),min(c[1],d[1]))<=min(max(a[1],b[1]),max(c[1],d[1])):return False
    return True

def simplify(p,maximum=128,tolerance=.005,minimum_edges=(0,0)):
    if len(minimum_edges)!=2 or any(not math.isfinite(v) or v<0 for v in minimum_edges):raise ValueError('Invalid minimum contour edge')
    if len(p)<=maximum:
        return p,{'applied':False,'original_vertices':len(p),'vertices':len(p),'maximum':maximum,'maximum_relative_error':tolerance,'area_relative_error':0,'axis_relative_errors':[0,0],'steps':[],'original_polygon':p,'polygon':p}
    original=[list(v) for v in p];p=clean(original);initial_area=area(original);initial_spans=spans(original);history=[]
    envelope=lambda q:[min(v[k] for v in q) for k in [0,1]]+[max(v[k] for v in q) for k in [0,1]]
    original_envelope=envelope(original)
    if not valid(p):raise ValueError('Invalid orthogonal source contour')
    def short_edges(poly):
        return sum(abs(b[k]-a[k])<minimum_edges[k]-1e-12 for a,b in zip(poly,poly[1:]+poly[:1]) for k in [0,1] if a[k]!=b[k])
    while len(p)>maximum or short_edges(p):
        choices=[]
        for i in range(len(p)):
            q=p[i:]+p[:i];a,b,c=q[:3];previous=q[-1];following=q[3]
            corner=[previous[0],following[1]] if previous[0]==a[0] else [following[0],previous[1]]
            candidate=clean([corner]+q[3:])
            if len(candidate)<4:continue
            # Source room cells still refer to the original pixel envelope.
            # Preserve its origin and extents exactly; avoid negative metric
            # room coordinates from deleting a one-pixel extremum.
            if envelope(candidate)!=original_envelope:continue
            errors=[abs(area(candidate)/initial_area-1)]+[abs(v/w-1) for v,w in zip(spans(candidate),initial_spans)]
            if max(errors)>tolerance+1e-12:continue
            choices.append((short_edges(candidate),abs(area(candidate)-area(p)),i,candidate,errors))
        choices.sort(key=lambda v:(v[0],v[1],v[2]))
        chosen=next((v for v in choices if valid(v[3])),None)
        if chosen is None:raise ValueError('Footprint simplification exceeds 0.5% area/axis limits or changes topology')
        _,_,i,p,errors=chosen;history.append({'removed_at':i,'vertices':len(p),'relative_errors':errors})
    return p,{'applied':len(original)>maximum,'original_vertices':len(original),'vertices':len(p),'maximum':maximum,'minimum_edges':list(minimum_edges),'maximum_relative_error':tolerance,'area_relative_error':abs(area(p)/initial_area-1),'axis_relative_errors':[abs(a/b-1) for a,b in zip(spans(p),initial_spans)],'steps':history,'original_polygon':original,'polygon':p}
