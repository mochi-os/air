"""stand.py: which mapped buildings stand today, where the lidar has each, and how high: into buildings.npz's text, buildings.json"""
import numpy as np,json
from PIL import Image,ImageDraw
from scipy import ndimage as nd
a=json.load(open('osm.json')); X0,Z0=-3000,1450
c=np.load('colour1.npz'); g=np.load('grid.npz'); l=np.load('land.npz'); o=json.load(open('data/midway_osm.json'))
lum=sum(c[k].astype('f4') for k in('red','green','blue'))/3; ndvi=(c['nir'].astype('f4')-c['red'])/(c['nir']+c['red']+.01); top=np.where(g['top']>-50,g['top']-1.8-l['raw'],np.nan); fill=np.nan_to_num(top,nan=0)
names={}
from pyproj import Transformer
T=Transformer.from_crs(4326,"+proj=aeqd +lat_0=28.2334 +lon_0=-177.3668 +datum=WGS84 +units=m +no_defs",always_xy=True)
for e in o['elements']:
    t=e.get('tags',{})
    if 'building' in t or 'aeroway' in t or 'man_made' in t or 'amenity' in t:
        q=e.get('geometry') or []; 
        if q: x,y=T.transform([p['lon'] for p in q],[p['lat'] for p in q]); names[(round(np.mean(x)),round(-np.mean(y)))]={k:v for k,v in t.items() if k in('name','building','aeroway','man_made','amenity','height','building:levels')}
def mask(q,dx,dz,grow=0):
    q=np.array(q)+[dx,dz]; x0,z0=np.floor(q.min(0)).astype(int)-14; x1,z1=np.ceil(q.max(0)).astype(int)+14; im=Image.new('L',(x1-x0,z1-z0)); ImageDraw.Draw(im).polygon([(p[0]-x0,p[1]-z0) for p in q],fill=1); return np.asarray(im)>0,(slice(z0-Z0,z1-Z0),slice(x0-X0,x1-X0))
out=[]
for i,b in enumerate(a['buildings']):
    q=b['points']; cx,cz=np.mean(q,0); best=None
    for dx in range(-14,15,2):
        for dz in range(-10,11,2):
            m,s=mask(q,dx,dz)
            if m.sum()<4: continue
            r=nd.binary_dilation(m,iterations=4)&~nd.binary_dilation(m,iterations=1); h=fill[s]; v=np.clip(h[m],0,9).mean()-np.clip(h[r],0,9).mean()-.03*np.hypot(dx-6,dz-1)
            if best is None or v>best[0]: best=(v,dx,dz)
    if best is None: continue
    v,dx,dz=best; m,s=mask(q,dx,dz); r=nd.binary_dilation(m,iterations=12)&~nd.binary_dilation(m,iterations=6); h=top[s][m]; h=h[np.isfinite(h)]
    e=nd.binary_erosion(m,iterations=2); e=e if e.sum()>8 else m; near=min(names,key=lambda k:np.hypot(k[0]-cx,k[1]-cz)); nm=names[near] if np.hypot(near[0]-cx,near[1]-cz)<8 else {}
    L=lum[s][e].mean(); Lr=np.median(lum[s][r]); out.append(dict(i=i,dx=dx,dz=dz,edge=round(float(v),1),h=[round(float(x),1) for x in np.percentile(h,[25,50,95])] if h.size else None,light=round(float(L),2),ring=round(float(Lr),2),ndvi=round(float(ndvi[s][e].mean()),2),area=int(m.sum()),tags=nm))
json.dump(out,open('stand.json','w'))
for b in out: print(b['i'],(b['dx'],b['dz']),'edge',b['edge'],'h',b['h'],'light',b['light'],'/',b['ring'],'ndvi',b['ndvi'],'m2',b['area'],b['tags'].get('name',''),b['tags'].get('building',''))
