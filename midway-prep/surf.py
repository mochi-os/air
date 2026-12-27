"""surf.py: depth with its holes filled, when each wave reaches each place, and where it breaks: sea2.npz, at 8 m"""
import numpy as np,time
from PIL import Image
from scipy import ndimage as nd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
T0=time.time(); say=lambda *v:print('%4.0fs'%(time.time()-T0),*v,flush=True)
z=np.load('sea1.npz'); ex=z['excess'].astype('f4'); dry=z['dry']; good=z['good']&~z['bad']; raw=z['raw']; N=3072; HALF=6144; ax=-HALF+4*(np.arange(N)+.5); X,Z=np.meshgrid(ax,ax)
f=lambda a:np.stack([np.ones(a.shape[:-1]),*(np.log(a[...,k]+.002) for k in range(3)),np.log(a[...,2]+.002)-np.log(a[...,1]+.002),np.log(a[...,1]+.002)**2],-1)
q=np.nonzero(good.ravel()&(ex.sum(-1).ravel()>.02))[0][::37]; F=f(ex.reshape(-1,3)[q]); y=raw.ravel()[q]*.5; w,*_=np.linalg.lstsq(F,np.log(y+.5),rcond=None); say('depth from colour: error m',np.abs(np.exp(F@w)-.5-y).mean().round(2),'of',y.mean().round(1))
guess=np.clip(np.exp(f(ex)@w)-.5,.3,45); bright=ex.sum(-1)>.02; guess=np.where(bright,guess,45); hole=~good; i=nd.distance_transform_edt(hole,return_indices=True); far=i[0]; edge=raw*.5; edge=np.where(good,edge,guess); near=nd.gaussian_filter(np.where(hole,0,edge),8)/np.maximum(nd.gaussian_filter((~hole).astype('f4'),8),1e-3); k=np.exp(-far/8); d=np.where(hole,np.where(far<24,near*k+guess*(1-k),guess),edge)
# the reef's crest stands awash: where the surf breaks white in every pass
surf=z['surf']&~nd.binary_dilation(dry,iterations=4); d=np.where(surf,np.minimum(d,1.4),d); out=nd.distance_transform_edt(~dry); d=np.where(out<12,np.minimum(d,.3+.28*out),d); d=nd.gaussian_filter(d,1.2); d[dry]=0; r=np.hypot(X,Z)
D=d.reshape(N//2,2,N//2,2).mean((1,3)); land=dry.reshape(N//2,2,N//2,2).mean((1,3))>.5; S=surf.reshape(N//2,2,N//2,2).mean((1,3)); n=N//2; a8=-HALF+8*(np.arange(n)+.5); X8,Z8=np.meshgrid(a8,a8)
# open sea: what deep water reaches from outside; the waves run in from it, each place reached as soon as the shoaling lets them
deepw=D>18; lab,_=nd.label(deepw); outside=lab==lab[5,5]; outside|=np.isin(lab,np.unique(np.r_[lab[0],lab[-1],lab[:,0],lab[:,-1]]))&(lab>0)
speed=np.sqrt(9.81*np.clip(D,.5,18)); speed[land]=0
def reach(source,speed):
    free=(speed>0)&~source; idx=-np.ones((n,n),int); idx[free]=np.arange(free.sum()); m=free.sum(); R=[];C=[];V=[]
    steps=[(0,1),(1,0),(1,1),(1,-1),(1,2),(2,1),(1,-2),(2,-1)]
    first=np.full(m,np.inf)
    for dy,dx in steps:
        A=(slice(0,n-dy),slice(max(0,-dx),n-max(0,dx))); Bq=(slice(dy,n),slice(max(0,dx),n+min(0,dx))); t=8*np.hypot(dx,dy)*.5*(1/np.maximum(speed[A],1e-3)+1/np.maximum(speed[Bq],1e-3)); ia,ib=idx[A],idx[Bq]; e=(ia>=0)&(ib>=0); R.append(ia[e]);C.append(ib[e]);V.append(t[e])
        for p,o,sl in((ia,source[Bq],A),(ib,source[A],Bq)): e=(p>=0)&o; np.minimum.at(first,p[e],t[e])
    k=np.nonzero(np.isfinite(first))[0]; R.append(np.full(k.size,m));C.append(k);V.append(first[k]+1e-3); G=coo_matrix((np.concatenate(V),(np.concatenate(R),np.concatenate(C))),shape=(m+1,m+1)).tocsr(); t=dijkstra(G,directed=False,indices=m)[:m]; o=np.zeros((n,n)); o[free]=np.where(np.isfinite(t),t,0); return o
T=reach(outside,speed); T=nd.gaussian_filter(T,1.2); say('arrival s',np.percentile(T[~land&~outside],[50,95,100]).round(0))
# energy left: a wave loses it over the shallows it has crossed; a breaker stands where the depth falls below its height
H0=1.9; cost=np.where(D<2.6,.020*(2.6-D)**1.2,0)+1e-5; loss=reach(outside,1/np.maximum(cost,1e-5)*(~land)); loss=nd.gaussian_filter(loss,1); energy=np.exp(-loss*1.0); energy[outside]=1
height=H0*energy; breaks=np.clip((height/np.maximum(D,.25)-.62)/.5,0,1)*np.clip(height/.5,0,1); breaks[land]=0; breaks=np.maximum(breaks,0); say('breaking share',(breaks>.2).mean().round(4),'surf in the passes covered',(breaks[S>.5]>.15).mean().round(2))
# inside: the lagoon's own small waves on its beaches
lagoon=~outside&~land&(energy<.35); shore=nd.distance_transform_edt(~land)*8
calm=np.clip(1-energy*1.0,0,1)*(~outside); calm=nd.gaussian_filter(calm.astype('f4'),1.5)
np.savez_compressed('sea2.npz',depth=D.astype('f4'),time=T.astype('f4'),breaks=breaks.astype('f4'),calm=calm.astype('f4'),energy=energy.astype('f4'),shore=shore.astype('f4'),land=land)
def p(a,lo,hi): return (np.clip((a-lo)/(hi-lo),0,1)*255).astype('u1')
o=np.concatenate([np.concatenate([p(D,0,15),p(np.sin(T*2*np.pi/11),-1,1)],1),np.concatenate([p(breaks,0,1),p(calm,0,1)],1)]); Image.fromarray(o).resize((1536,1536),Image.LANCZOS).save('surf.png'); Image.fromarray(np.stack([p(breaks,0,1),p(np.cos(T*2*np.pi/11),-1,1),p(D,0,8)],-1)[1050:1450,350:1150]).resize((1600,800),Image.NEAREST).save('surf-near.png')
