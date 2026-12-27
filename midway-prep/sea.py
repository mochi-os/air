"""sea.py: the lagoon from the satellite and the depth survey: what the bed gives back over the deep sea's own (4 m), its depth, the waves' arrival over the reef and where they break (8 m)"""
import numpy as np,rasterio,time
from PIL import Image
from scipy import ndimage as nd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from pyproj import Transformer
T0=time.time(); say=lambda *v:print('%4.0fs'%(time.time()-T0),*v,flush=True)
D='data/'; N=3072; HALF=6144; s=np.load('stack.npz'); l=np.load('land.npz'); ax=-HALF+4*(np.arange(N)+.5); X,Z=np.meshgrid(ax,ax)
shift=np.load('colour1.npz')['shift']; at=lambda b,o=1:nd.map_coordinates(np.nan_to_num(b,nan=-1),[(Z-shift[1]+HALF)/4-.5,(X-shift[0]+HALF)/4-.5],order=o,mode='nearest',output='f4')
hole=nd.binary_dilation(at(np.isnan(s['nir']).astype('f4'))>.02,iterations=5); B=np.stack([at(s[k]) for k in('red','green','blue')],-1); nir=at(s['nir'])
dry=np.zeros((N,N),bool); H,W=l['dry'].shape; j,i=((ax+3000)//1).astype(int),((ax-1450)//1).astype(int); ok=np.ix_((i>=0)&(i<H),(j>=0)&(j<W)); dry[ok]=l['dry'][np.ix_(i[(i>=0)&(i<H)],j[(j>=0)&(j<W)])]
near=nd.binary_dilation(dry,iterations=1); far_nir=np.median(nir[(np.hypot(X,Z)>8000)]); surf=(nir>far_nir+.022)&~near; surf=nd.binary_dilation(surf,iterations=2)|hole; say('surf share',surf.mean().round(4))
deep=np.median(B[np.hypot(X,Z)>7800],0); say('deep reflectance',deep.round(4))
def heal(a,bad):
    i=nd.distance_transform_edt(bad,return_distances=False,return_indices=True); v=a[tuple(i)]
    for k in(10,4,2):
        w=nd.gaussian_filter(v,(k,k,0) if a.ndim==3 else k); v=np.where(bad[...,None] if a.ndim==3 else bad,w,a if k>99 else np.where(bad[...,None] if a.ndim==3 else bad,w,a))
    return v
under=np.zeros((N,N),bool); under[ok]=l['piles'][np.ix_(i[(i>=0)&(i<H)],j[(j>=0)&(j<W)])]; bad=surf|near|under; C=heal(B,bad); C=C+.7*(C-nd.gaussian_filter(C,(1.5,1.5,0)))*(~nd.binary_dilation(bad,iterations=3))[...,None]; excess=np.clip(C-deep,0,.7)
# far out nothing of the bed shows: the passes' own haze and glint fade away
r=np.maximum(np.abs(X),np.abs(Z)); quiet=nd.gaussian_filter(excess.sum(-1),6); excess=np.clip(excess-.0025,0,None)*(np.clip((quiet-.010)/.03,0,1)*np.clip((HALF-60-r)/500,0,1))[...,None]
with rasterio.open(D+'midway_bathy_4m.tif') as q: raw=q.read(1); tr=q.transform
t=Transformer.from_crs("+proj=aeqd +lat_0=28.2334 +lon_0=-177.3668 +datum=WGS84 +units=m +no_defs",32601,always_xy=True); E,Nn=t.transform(X,-Z); c,rr=~tr*(E,Nn); v=raw[np.clip(rr.astype(int),0,raw.shape[0]-1),np.clip(c.astype(int),0,raw.shape[1]-1)].astype('f4'); inside=(rr>=0)&(rr<raw.shape[0])&(c>=0)&(c<raw.shape[1]); good=inside&(v>0)&(v<200)
q=good&~bad; 
for lo,hi in((2,4),(4,8),(8,12),(12,16),(16,22),(22,30)):
    m=q&(v>=lo)&(v<hi); say('raw',lo,hi,m.sum(),'excess 75th',np.percentile(excess[m],75,axis=0).round(4))
np.savez_compressed('sea1.npz',excess=excess.astype('f2'),raw=v,good=good,dry=dry,surf=surf,bad=bad,deep=deep,nir=nir.astype('f2'))
Image.fromarray((np.clip(excess*1.8,0,1)**(1/2.2)*255).astype('u1')).resize((1536,1536),Image.LANCZOS).save('sea-colour.png')
