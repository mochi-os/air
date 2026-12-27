"""grid.py: the lidar on a 1 m grid of the game's chart: ground (class 2 mean), top (highest return), light (mean intensity), hits; x -3000..4400, z 1450..4350"""
import laspy,glob,sys,numpy as np
from pyproj import Transformer,CRS
X0,X1,Z0,Z1=-3000,4400,1450,4350; W,H=X1-X0,Z1-Z0
local="+proj=aeqd +lat_0=28.2334 +lon_0=-177.3668 +datum=WGS84 +units=m +no_defs"
n=np.zeros(W*H,'f4'); top=np.full(W*H,-99,'f4'); gs=np.zeros(W*H,'f4'); gn=np.zeros(W*H,'f4'); it=np.zeros(W*H,'f4'); low=np.full(W*H,999,'f4'); total=0
for f in sorted(glob.glob('lidar/*.laz')):
    with laspy.open(f) as r:
        h=r.header
        if total==0:
            crs=h.parse_crs(); print(crs and crs.to_string()[:80], h.point_format.id, h.version); t=Transformer.from_crs((crs.sub_crs_list[0] if crs and crs.is_compound else crs) or CRS('EPSG:6634'),local,always_xy=True)
        print(f[-12:],h.point_count,h.mins.round(1),h.maxs.round(1),flush=True)
        for p in r.chunk_iterator(1_500_000):
            if total==0: print('classes',np.unique(np.asarray(p.classification),return_counts=True),'returns',np.unique(np.asarray(p.return_number),return_counts=True))
            total+=len(p); e,nn=t.transform(np.asarray(p.x),np.asarray(p.y)); z=np.asarray(p.z,dtype='f4'); i=((-nn-Z0)//1).astype('i8'); j=((e-X0)//1).astype('i8')
            ok=(i>=0)&(i<H)&(j>=0)&(j<W)&(z>-5)&(z<80)&~np.isin(np.asarray(p.classification),(7,18)); k=i[ok]*W+j[ok]; z=z[ok]; c=np.asarray(p.classification)[ok]; q=np.asarray(p.intensity,dtype='f4')[ok]
            np.add.at(n,k,1); np.maximum.at(top,k,z); np.minimum.at(low,k,z); np.add.at(it,k,q); g=c==2; np.add.at(gs,k[g],z[g]); np.add.at(gn,k[g],1)
a=dict(hits=n,top=top,low=low,ground=np.where(gn>0,gs/np.maximum(gn,1),np.nan).astype('f4'),light=(it/np.maximum(n,1)).astype('f4'))
np.savez_compressed('grid.npz',**{k:v.reshape(H,W) for k,v in a.items()}); print(total,'points; cells hit %.0f%%'%(100*(n>0).mean()),'ground percentiles',np.nanpercentile(a['ground'],[1,10,50,90,99,99.9]),'top',np.percentile(top[top>-50],[50,90,99,99.9,100]))
