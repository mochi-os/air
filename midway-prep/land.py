"""land.py: Midway's ground from the lidar, today's shore from the satellite: heights on a 1 m chart (land.npz) x -3000..4400, z 1450..4350"""
import numpy as np,json,time
from PIL import Image,ImageDraw
from scipy import ndimage as nd
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import cg
a=json.load(open('osm.json')); X0,X1,Z0,Z1=-3000,4400,1450,4350; W,H=X1-X0,Z1-Z0; SEA=1.8; PAVED=5.0
T=time.time(); say=lambda *v:print('%4.0fs'%(time.time()-T),*v,flush=True)
g=np.load('grid.npz'); s=np.load('stack.npz'); xs=np.arange(X0,X1)+.5; zs=np.arange(Z0,Z1)+.5
def sample(b,dx=0,dz=0,order=1): zz,xx=np.meshgrid((zs-dz+6144)/4-.5,(xs-dx+6144)/4-.5,indexing='ij'); return nd.map_coordinates(b,[zz,xx],order=order,mode='nearest',output='f4')
nir=np.nan_to_num(s['nir'],nan=.05); red=np.nan_to_num(s['red'],nan=.1); green=np.nan_to_num(s['green'],nan=.1); blue=np.nan_to_num(s['blue'],nan=.1)
# the satellite against the lidar's own near-infrared light, over Sand Island: its shift in metres
light=np.where(g['hits']>0,g['light'],np.nan); ok=np.isfinite(light); L=nd.gaussian_filter(np.where(ok,light,0),5)/np.maximum(nd.gaussian_filter(ok.astype('f4'),5),1e-3); land0=nd.binary_erosion(np.isfinite(g['ground'])|(g['top']>4),iterations=2); land0=nd.uniform_filter(land0.astype('f4'),25)>.6
sub=(slice(100,2700,6),slice(100,3600,6)); m=land0[sub]; best=[]
for dz in range(-12,13,2):
    for dx in range(-12,13,2):
        v=sample(nir,dx,dz)[sub][m] if False else nd.map_coordinates(nir,[((zs[sub[0]]-dz+6144)/4-.5)[:,None]*np.ones(xs[sub[1]].size),((xs[sub[1]]-dx+6144)/4-.5)[None]*np.ones((zs[sub[0]].size,1))],order=1)[m]
        best.append((np.corrcoef(v,L[sub][m])[0,1],dx,dz))
best.sort(reverse=True); say('satellite to lidar',[(round(float(c),3),dx,dz) for c,dx,dz in best[:3]]); dx,dz=best[0][1:]
R=dict(nir=sample(nir,dx,dz),red=sample(red,dx,dz),green=sample(green,dx,dz),blue=sample(blue,dx,dz))
np.savez_compressed('colour1.npz',shift=np.array([dx,dz]),**{k:v.astype('f2') for k,v in R.items()})
water=(R['green']-R['nir'])/(R['green']+R['nir']+1e-3)>.12; dry=~water; lab,n=nd.label(dry); size=nd.sum(dry,lab,range(1,n+1)); dry=np.isin(lab,1+np.nonzero(size>100000)[0]); dry=nd.binary_fill_holes(dry); dry=nd.gaussian_filter(dry.astype('f4'),2.5)>.5   # ponds are land here
# a pier on piles has water under it: its strip is what lies beside it (town.py's piers)
piles=Image.new('L',(W,H),0); d=ImageDraw.Draw(piles)
for p in json.load(open('out/pmdy.json'))['piers']:
    if p['on']!='piles': continue
    for q,r in zip(p['points'],p['points'][1:]):
        d.line([(q[0]-X0,q[1]-Z0),(r[0]-X0,r[1]-Z0)],fill=1,width=int(p['width']+34))
        for e in(q,r): t=p['width']/2+17; d.ellipse([e[0]-X0-t,e[1]-Z0-t,e[0]-X0+t,e[1]-Z0+t],fill=1)
piles=np.asarray(piles)>0; beside=nd.distance_transform_edt(piles,return_distances=False,return_indices=True); under=dry; dry=dry[tuple(beside)]; piles&=~dry; say('land taken from under piers m2',np.count_nonzero(under&~dry))
# ground: the lidar's, its holes and what stands on it (buildings, tanks) filled from round them
G=g['ground'].copy(); G[piles]=np.nan; foot=Image.new('L',(W,H),0); d=ImageDraw.Draw(foot)
for b in a['buildings']: d.polygon([(p[0]+6.5-X0,p[1]+1-Z0) for p in b['points']],fill=1)
foot=nd.binary_dilation(np.asarray(foot)>0,iterations=5); open_=nd.minimum_filter(np.where(np.isfinite(G),G,np.where(g['low']<90,g['low'],99)),9); tall=np.isfinite(G)&(G-open_>2.2); G[foot|tall]=np.nan
# what still stands flat-topped with walls on most sides is a roof the survey called ground
F=np.where(np.isfinite(G),G,open_); low60=nd.minimum_filter(nd.median_filter(F[::3,::3],3),23); up60=np.repeat(np.repeat(low60,3,0),3,1)[:H,:W]; high=np.pad(np.isfinite(G)[:up60.shape[0],:up60.shape[1]]&(F[:up60.shape[0],:up60.shape[1]]-up60>2.2),((0,H-up60.shape[0]),(0,W-up60.shape[1]))); lab,n=nd.label(high); drop=F-nd.minimum_filter(F,7)
for i,o in enumerate(nd.find_objects(lab),1):
    m=lab[o]==i
    if not 60<m.sum()<12000: continue
    rim=m&~nd.binary_erosion(m); steep=(drop[o][rim]>1.8).mean()
    if steep>.55: grow=tuple(slice(max(q.start-4,0),q.stop+4) for q in o); G[grow][nd.binary_dilation(lab[grow]==i,iterations=4)]=np.nan
ok=np.isfinite(G); w=nd.gaussian_filter(ok.astype('f4'),1.5); f=np.where(ok,G,0); near=nd.distance_transform_edt(~ok,return_distances=False,return_indices=True); full=G[tuple(near)]; hole=~ok; sm=full.copy()
for k in(24,12,6,3): v=nd.gaussian_filter(sm,k); sm=np.where(hole,v,full)
full=nd.gaussian_filter(sm,1.2)-SEA; say('ground')
# today's shore: height held to a beach's slope near it, a wall's where the ground is not sand
inland=nd.distance_transform_edt(dry); out=nd.distance_transform_edt(~dry); sand=nd.gaussian_filter(((R['red']>.27)&dry).astype('f4'),8); bright=np.clip(sand/np.maximum(nd.gaussian_filter(dry.astype('f4'),8),.05)*1.6,0,1); idx=nd.distance_transform_edt(~dry,return_distances=False,return_indices=True); beach=bright[tuple(idx)]
rise=.085*beach+.75*(1-beach); h=np.where(dry,np.minimum(full,.05+rise*inland),0); h=np.where(dry,np.maximum(h,np.minimum(.05*inland,1.3)),h)
fall=.07*beach+.6*(1-beach); h=np.where(dry,h,-np.minimum(fall*out+.05,4)); say('shore')
# the pavement's own level, met from every side: the lift between it (fixed) and the shore (none), as a membrane would hang
pave=Image.new('L',(W,H),0); d=ImageDraw.Draw(pave); P=lambda p:(p[0]-X0,p[1]-Z0)
def strip(p,q,w):
    d.line([P(p),P(q)],fill=1,width=int(w)); 
    for e in(p,q): d.ellipse([P(e)[0]-w/2,P(e)[1]-w/2,P(e)[0]+w/2,P(e)[1]+w/2],fill=1)
r=a['runway']['points']; u=np.array(r[-1])-np.array(r[0]); u/=np.hypot(*u); strip(tuple(np.array(r[0])-u*45),tuple(np.array(r[-1])+u*45),70+16)
for t in a['taxiways']+a['stopways']:
    for p,q in zip(t['points'],t['points'][1:]): strip(p,q,t['width']+14)
for p in a['aprons']: d.polygon([P(q) for q in p['points']],fill=1)
pave=np.asarray(pave)>0; pave_soft=nd.binary_dilation(pave,iterations=4)
S=8; hh,ww=H//S,W//S; block=lambda v:v[:hh*S,:ww*S].reshape(hh,S,ww,S)
pc=block(pave_soft.astype('f4')).mean((1,3))>.3; sc=block(dry.astype('f4')).mean((1,3))<.5; need=block(PAVED-full).mean((1,3)); fixed=pc|sc; val=np.where(pc,need,0.); free=~fixed; ix=-np.ones((hh,ww),int); ix[free]=np.arange(free.sum()); rows,cols,data=[],[],[]; b=np.zeros(free.sum()); diag=np.zeros(free.sum()); k=np.nonzero(free); me=ix[k]
for dy,dx_ in((0,1),(1,0),(0,-1),(-1,0)):
    y=np.clip(k[0]+dy,0,hh-1); x=np.clip(k[1]+dx_,0,ww-1); diag+=1; f_=free[y,x]; rows+=me[f_].tolist(); cols+=ix[y,x][f_].tolist(); np.add.at(b,me[~f_],val[y,x][~f_])
M_=coo_matrix((-np.ones(len(rows)),(rows,cols)),shape=(free.sum(),)*2).tocsr(); from scipy.sparse import diags
q,info=cg(diags(diag)+M_,b,rtol=1e-5,maxiter=4000); lift=val.copy(); lift[free]=q; say('lift',info,lift[free].min().round(2),lift.max().round(2))
Lf=nd.zoom(lift,S,order=1,grid_mode=True,mode='nearest'); Lf=np.pad(Lf,((0,H-Lf.shape[0]),(0,W-Lf.shape[1])),mode='edge'); Lf=nd.gaussian_filter(Lf,5)
up=np.where(dry,np.clip(h,0,None)+Lf*np.clip(inland/12,0,1),h); d_p=nd.distance_transform_edt(~pave); k=np.clip(1-(d_p-6)/22,0,1); k=k*k*(3-2*k); up=np.where(dry,up*(1-k)+PAVED*k,up); up=np.where(pave,PAVED,up)
np.savez_compressed('land.npz',height=up.astype('f4'),dry=dry,pave=pave,beach=(beach*255).astype('u1'),raw=full.astype('f4'),piles=piles); say('heights on land',np.percentile(up[dry],[0,1,10,50,90,99,100]).round(2),'pavement off the land by',np.count_nonzero(pave&~dry))
def ramp(v,lo,hi): t=np.clip((v-lo)/(hi-lo),0,1); return np.stack([np.interp(t,[0,.25,.5,.75,1],c) for c in([0,0,60,255,255],[0,120,200,220,40],[120,255,80,0,0])],-1)
gx,gz=np.gradient(up); sh=np.clip(.75-(gx+gz)*2.2,.2,1.3)[...,None]; Image.fromarray(np.clip(ramp(up,-2,14)*sh,0,255).astype('u1')).resize((1850,725),Image.BOX).save('land.png')
