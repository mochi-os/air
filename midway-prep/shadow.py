"""shadow.py: what stands tall today: the low winter sun's shadows against the high summer sun's, from the satellite passes"""
import numpy as np,json
from PIL import Image,ImageDraw
from scipy import ndimage as nd
from pyproj import Transformer
t=Transformer.from_crs("+proj=aeqd +lat_0=28.2334 +lon_0=-177.3668 +datum=WGS84 +units=m +no_defs",32601,always_xy=True)
a=json.load(open('osm.json')); S=json.load(open('scenes.json'))
def group(f,bad=('20261122','20241018','20260620')):
    o=[]
    for s in S[:26]:
        if f(s['sun']) and not any(b in s['id'] for b in bad):
            z=np.load(f"scenes/{s['id']}.npz"); v=(z['red'].astype('f4')+z['green']+z['blue'])/30000; o.append(v)
    print(len(o)); return np.median(np.stack(o),0),z['bounds']
w,b=group(lambda e:e<43); u,_=group(lambda e:e>60)
def view(name,x0,z0,x1,z1,s):
    xs=np.arange(x0,x1,1/s); zs=np.arange(z0,z1,1/s); X,Z=np.meshgrid(xs,zs); E,N=t.transform(X+4,-(Z+4)); q=[(b[3]-N)/10-.5,(E-b[0])/10-.5]; W=nd.map_coordinates(w,q,order=3); U=nd.map_coordinates(u,q,order=3); r=W/U; r/=np.median(r)
    im=Image.fromarray(np.clip((r-.45)/.9*255,0,255).astype('u1')).convert('RGB'); d=ImageDraw.Draw(im); f=lambda p:((p[0]+6.5-x0)*s,(p[1]+1-z0)*s)
    for i,k in enumerate(a['buildings']): 
        p=[f(v) for v in k['points']]; d.line(p,fill=(255,60,0)); d.text(p[0],str(i),fill=(255,255,0))
    im.save(name)
view('shadow.png',-1900,1650,-100,3400,1)
