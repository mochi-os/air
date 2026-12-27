"""fetch.py: the atoll's part of the clearest passes, four bands and the scene classes, into scenes/ID.npz"""
import json,os,sys,numpy as np,rasterio
from rasterio.windows import from_bounds
from concurrent.futures import ThreadPoolExecutor
os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR',AWS_NO_SIGN_REQUEST='YES',GDAL_HTTP_TIMEOUT='40',GDAL_HTTP_MAX_RETRY='3',CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif',GDAL_CACHEMAX='200')
from pyproj import Transformer
t=Transformer.from_crs("+proj=aeqd +lat_0=28.2334 +lon_0=-177.3668 +datum=WGS84 +units=m +no_defs",32601,always_xy=True)
c=[t.transform(x,y) for x in(-6400,6400) for y in(-6400,6400)]; b=(min(p[0] for p in c)//20*20,min(p[1] for p in c)//20*20,max(p[0] for p in c)//20*20+20,max(p[1] for p in c)//20*20+20)
def one(s):
    f=f"scenes/{s['id']}.npz"
    if os.path.exists(f): return s['id'],'had'
    o={}
    for k in('red','green','blue','nir','scl'):
        with rasterio.open('/vsicurl/'+s['assets'][k]) as r: o[k]=r.read(1,window=from_bounds(*b,r.transform))
    np.savez_compressed(f,bounds=np.array(b),**o); return s['id'],o['red'].shape,float((o['red']==0).mean())
S=json.load(open('scenes.json'))[:26]
with ThreadPoolExecutor(8) as e:
    for f in [e.submit(one,s) for s in S]:
        try: print(*f.result(),flush=True)
        except Exception as x: print('failed',str(x)[:150])
