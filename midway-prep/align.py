"""align.py: how far the open map's outlines stand from the survey: building edges and the runway against the lidar"""
import numpy as np,json
from PIL import Image,ImageDraw
from scipy import ndimage as nd
a=json.load(open('osm.json')); X0,Z0=-3000,1450
d=np.load('grid.npz'); n=d['hits']; top=d['top']; g=np.load('filled.npz'); H=np.where(top>-50,top,g['ground']); H=nd.median_filter(H,3)
edge=np.hypot(nd.sobel(H,0),nd.sobel(H,1)); edge=np.clip(edge,0,12)
S=2; W=(4400-X0)*S; 
def score(lines,arr,R=8):
    im=Image.new('L',((4400-X0),(4350-Z0)),0); dr=ImageDraw.Draw(im)
    for l in lines: dr.line([(p[0]-X0,p[1]-Z0) for p in l],fill=255)
    m=np.asarray(im)>0; ys,xs=np.nonzero(m); best=[]
    for dz in range(-R,R+1):
        for dx in range(-R,R+1): best.append((arr[ys+dz,xs+dx].mean(),dx,dz))
    best.sort(reverse=True); return best[:4],len(xs)
big=[b['points'] for b in a['buildings'] if (max(p[0] for p in b['points'])-min(p[0] for p in b['points']))>25]
print('buildings: lidar minus map, best shifts',score(big,edge))
L=(n==0).astype('f4'); r=a['runway']['points']; u=np.array(r[-1])-np.array(r[0]); u/=np.hypot(*u); v=np.array([-u[1],u[0]])
# the runway: where few returns come back (black asphalt); profile across it
c=np.array(r[0])+u*np.arange(1400,2300)[:,None]
prof=[]
for o in range(-45,46): p=c+v*o; prof.append(L[(p[:,1]-Z0).astype(int),(p[:,0]-X0).astype(int)].mean())
prof=np.array(prof); on=np.nonzero(prof>0.5)[0]-45; print('runway dark from',on.min(),'to',on.max(),'m of the mapped line; width',on.max()-on.min()+1,'v',v.round(2))
