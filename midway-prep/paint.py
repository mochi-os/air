"""paint.py: the ground's colour at 1 m, what covers it at 2 m, and the trees, from the satellite's colours and the lidar's detail"""
import numpy as np
from PIL import Image
from scipy import ndimage as nd
X0,Z0=-3000,1450; g=np.load('grid.npz'); l=np.load('land.npz'); c=np.load('colour1.npz'); s=np.load('stack.npz'); dx,dz=c['shift']; H,W=l['height'].shape
xs=np.arange(W)+X0+.5; zs=np.arange(H)+Z0+.5; zz,xx=np.meshgrid((zs-dz+6144)/4-.5,(xs-dx+6144)/4-.5,indexing='ij')
def fine(b): b=np.nan_to_num(b,nan=.1); b=np.clip(b+.9*(b-nd.gaussian_filter(b,1.6)),b*.6,b*1.6); return nd.map_coordinates(b,[zz,xx],order=3,mode='nearest',output='f4')
R,G,B,N=[np.clip(fine(s[k]),.004,1) for k in('red','green','blue','nir')]; ndvi=(N-R)/(N+R+.01)
hit=g['hits']>0; canopy=np.load('filled.npz')['canopy']; canopy=np.where(np.isfinite(l['raw']),np.clip(np.where(g['top']>-50,g['top'],-9)-1.8-l['raw'],0,40),0)
light=np.where(hit,g['light'],0); wgt=lambda k:nd.gaussian_filter(light,k)/np.maximum(nd.gaussian_filter(hit.astype('f4'),k),.02); near,far=wgt(1.1),wgt(9); detail=np.clip(near/np.maximum(far,2),.55,1.6); woods=nd.uniform_filter((canopy>2.5).astype('f4'),9)
strength=np.where(nd.gaussian_filter(hit.astype('f4'),2)<.12,0,.75)*(1-np.clip(woods*2,0,1)); k=1+(detail-1)*strength
np.savez_compressed('paint.npz',rgb=np.stack([R*k,G*k,B*k],-1).astype('f2'),ndvi=ndvi.astype('f2'),canopy=canopy.astype('f2'))
v=(canopy>4)&l['dry']; print('ndvi under the 2010 canopy',np.percentile(ndvi[v],[5,25,50,75,95]).round(2),'red',np.percentile(R[v],[5,25,50,75,95]).round(3)); q=l['dry']&(canopy<.5); print('open ground ndvi',np.percentile(ndvi[q],[5,25,50,75,95]).round(2),'red',np.percentile(R[q],[5,25,50,75,95]).round(3))
im=lambda a,k=1.6:(np.clip(a*k,0,1)**(1/2.2)*255).astype('u1'); I=im(np.stack([R*k,G*k,B*k],-1)); I[~l['dry']]=(20,60,90)
Image.fromarray(I[50:2850,:3750]).resize((1875,1400),Image.LANCZOS).save('paint.png'); Image.fromarray(I[350:1250,2050:3050]).save('paint-town.png'); Image.fromarray(I[1500:2650,300:2750]).resize((1840,864),Image.LANCZOS).save('paint-field.png')
