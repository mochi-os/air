"""mend.py: the lagoon's picture with the few specks no satellite pass filled (black, ringed by bed) filled from round them"""
import numpy as np
from PIL import Image
a=np.asarray(Image.open('out/lagoon.jpg').convert('RGB')).astype(np.float32); g=a.max(2); dark=g<26
seen=np.zeros(dark.shape,bool); hole=np.zeros(dark.shape,bool); n=0
for y,x in zip(*np.nonzero(dark)):
    if seen[y,x]: continue
    todo=[(y,x)]; seen[y,x]=True; part=[]
    while todo:
        p=todo.pop(); part.append(p)
        for q in((p[0]+1,p[1]),(p[0]-1,p[1]),(p[0],p[1]+1),(p[0],p[1]-1)):
            if 0<=q[0]<g.shape[0] and 0<=q[1]<g.shape[1] and dark[q] and not seen[q]: seen[q]=True; todo.append(q)
    if len(part)<900:
        ys=[p[0] for p in part]; xs=[p[1] for p in part]; y0,y1,x0,x1=max(0,min(ys)-4),max(ys)+5,max(0,min(xs)-4),max(xs)+5
        if np.median(g[y0:y1,x0:x1][~dark[y0:y1,x0:x1]])>50: n+=1; print(len(part),min(xs),min(ys)); hole[tuple(np.array(part).T)]=True
for _ in range(3):
    h=hole.copy(); h[1:]|=hole[:-1]; h[:-1]|=hole[1:]; h[:,1:]|=hole[:,:-1]; h[:,:-1]|=hole[:,1:]; hole=h
ys,xs=np.nonzero(hole)
if len(ys):
    known=~hole
    while not known.all():   # from the rim inward
        s=np.zeros_like(a); c=np.zeros(g.shape,np.float32)
        for dy,dx in((1,0),(-1,0),(0,1),(0,-1)):
            k=np.roll(known,(dy,dx),(0,1)); s+=np.roll(a,(dy,dx),(0,1))*k[...,None]; c+=k
        new=~known&(c>0); a[new]=s[new]/c[new][:,None]; known=known|new
    for _ in range(40):
        s=sum(np.roll(a,d,(0,1)) for d in((1,0),(-1,0),(0,1),(0,-1)))/4; a[hole]=s[hole]
    Image.fromarray(a.round().clip(0,255).astype(np.uint8)).save('out/lagoon.jpg',quality=93,subsampling=0)
print(n,'filled')
