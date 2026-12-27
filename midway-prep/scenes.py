"""scenes.py: which Sentinel-2 passes of Midway since mid 2024 are clear"""
import json,urllib.request
q=dict(collections=["sentinel-2-l2a"],bbox=[-177.43,28.18,-177.31,28.29],datetime="2024-06-01T00:00:00Z/2026-12-26T00:00:00Z",limit=100,query={"eo:cloud_cover":{"lt":25}},sortby=[{"field":"properties.eo:cloud_cover","direction":"asc"}])
r=json.load(urllib.request.urlopen(urllib.request.Request("https://earth-search.aws.element84.com/v1/search",json.dumps(q).encode(),{"Content-Type":"application/json"}),timeout=40))
o=[dict(id=f['id'],cloud=f['properties']['eo:cloud_cover'],sun=f['properties'].get('view:sun_elevation'),offset=f['properties'].get('earthsearch:boa_offset_applied'),assets={k:f['assets'][k]['href'] for k in('red','green','blue','nir','scl')}) for f in r['features'] if '1RDM' in f['id'] or f['properties'].get('grid:code')=='MGRS-1RDM']
json.dump(o,open('scenes.json','w')); print(len(r['features']),len(o)); [print(s['id'],round(s['cloud'],1),s['sun'] and round(s['sun']),s['offset']) for s in o[:12]]; print(o and o[0]['assets']['red'])
