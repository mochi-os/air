"""stack.py: the passes registered to one another and to the lidar, their clear-sky middle at 4 m a pixel over x,z -6144..6144, into stack.npz (reflectance: red green blue nir)"""
import numpy as np,glob
from scipy import ndimage as nd
from pyproj import Transformer
from concurrent.futures import ThreadPoolExecutor
t=Transformer.from_crs("+proj=aeqd +lat_0=28.2334 +lon_0=-177.3668 +datum=WGS84 +units=m +no_defs",32601,always_xy=True)
N=3072; ax=-6144+4*(np.arange(N)+.5); X,Z=np.meshgrid(ax,ax); E,Nn=t.transform(X,-Z)
F=[np.load(f) for f in sorted(glob.glob('scenes/*.npz'))]; names=[f.split('/')[-1][:20] for f in sorted(glob.glob('scenes/*.npz'))]
b=F[0]['bounds']; col=((E-b[0])/10-.5).astype('f4'); row=((b[3]-Nn)/10-.5).astype('f4')
D=[{k:np.clip(f[k].astype('f4')/10000,0,1.5) for k in('red','green','blue','nir')} for f in F]
# register: near-infrared of the land against the first pass, upsampled phase correlation about the islands
sl=(slice(740,1120),slice(330,1100)); win=np.outer(np.hanning(380),np.hanning(770))
def shift(a,r):
    A=np.fft.fft2((a-a.mean())*win); B=np.fft.fft2((r-r.mean())*win); c=np.fft.fftshift(np.fft.ifft2(A*np.conj(B)/(np.abs(A*B)+1e-9)**.6).real); i=np.unravel_index(c.argmax(),c.shape); p=c[i[0]-1:i[0]+2,i[1]-1:i[1]+2]
    f=lambda l,m,h:(l-h)/(2*(l-2*m+h)); return i[0]-c.shape[0]//2+f(p[0,1],p[1,1],p[2,1]),i[1]-c.shape[1]//2+f(p[1,0],p[1,1],p[1,2])
ref=np.clip(D[0]['nir'][sl],0,.5); S=np.array([shift(np.clip(d['nir'][sl],0,.5),ref) for d in D]); print('shifts, 10 m pixels: spread',S.std(0).round(2)); keep=np.abs(S).max(1)<1.5
# cloud per pass: far whiter than the middle of them all
blue=np.stack([nd.shift(d['blue'],-s,order=1,mode='nearest') for d,s in zip(D,S)]); mid=np.median(blue[keep],0)
out={}
def clear(k): return nd.zoom((nd.gaussian_filter((np.abs(blue[k]-mid)>.035+.25*mid).astype('f4'),3)<.12).astype('f4'),1,order=0)
C=[clear(k) for k in range(len(D))]; print('clear share',[round(float(c.mean()),2) for c in C])
for band in('red','green','blue','nir'):
    def one(k): s=S[k]; v=nd.map_coordinates(nd.spline_filter(D[k][band]),[row+s[0],col+s[1]],order=3,prefilter=False,mode='nearest',output='f4'); c=nd.map_coordinates(C[k],[row,col],order=0); v[c<.5]=np.nan; return v
    with ThreadPoolExecutor(4) as e: V=np.stack(list(e.map(one,[k for k in range(len(D)) if keep[k]])))
    # each pass brought to the middle's brightness over the land and shallows, then the mean of the middle half
    m=np.nanmedian(V,0); g=np.array([np.nanmedian((v/m)[1000:2600,600:2700]) for v in V]); V/=g[:,None,None]; lo,hi=np.nanpercentile(V[:, :, :],[25,75],axis=0) if False else (None,None)
    V.sort(0); n=np.isfinite(V).sum(0); a=(n*.25).astype(int); z=np.maximum(n-a,a+1); cs=np.concatenate([np.zeros((1,)+V.shape[1:],'f4'),np.nancumsum(V,0,dtype='f4')]); I=lambda i:np.take_along_axis(cs,i[None],0)[0]; out[band]=((I(np.minimum(z,V.shape[0]))-I(a))/np.maximum(z-a,1)).astype('f4'); print(band,'gain',g.round(2).tolist()[:6],flush=True)
np.savez_compressed('stack.npz',**out)
from PIL import Image
r=np.stack([out[k] for k in('red','green','blue')],-1); im=(np.clip(r*2.6,0,1)**(1/2.0)*255).astype('u1'); Image.fromarray(im).save('stack.png'); Image.fromarray(im[1880:2650,770:1770]).resize((2000,1540),3).save('stack-sand.png')
