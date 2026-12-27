"""pavement.py: how far each place lies inside the airfield's pavement (OpenStreetMap), 1.25 m texels, 10 m either way about the middle grey"""
import numpy as np,json
from PIL import Image,ImageDraw
from scipy import ndimage as nd
a=json.load(open('osm.json')); X,Z,N,S=-2760.,2200.,2048,2560.; F=4; k=N*F/S/2
im=Image.new('L',(N*F//2,N*F//2),0); d=ImageDraw.Draw(im); P=lambda p:((p[0]-X)*k,(p[1]-Z)*k)
def strip(p,q,w):
    p,q=np.array(p),np.array(q); u=(q-p)/max(np.hypot(*(q-p)),1e-6); n=np.array([-u[1],u[0]])*w/2; d.polygon([P(p+n),P(q+n),P(q-n),P(p-n)],fill=255)
def disc(p,r): x,y=P(p); d.ellipse([x-r*k,y-r*k,x+r*k,y+r*k],fill=255)
for t in a['taxiways']:
    for p,q in zip(t['points'],t['points'][1:]): strip(p,q,t['width']); disc(q,t['width']/2)
    disc(t['points'][0],t['width']/2)
for p in a['aprons']: d.polygon([P(q) for q in p['points']],fill=255)
m=np.asarray(im)>127; sd=(nd.distance_transform_edt(m)-nd.distance_transform_edt(~m))/k; sd=sd.reshape(N,F//2,N,F//2).mean((1,3))
Image.fromarray(np.clip(127.5+sd*12.75,0,255).round().astype('u1')).save('out/pavement.png',optimize=True); print(sd.max(),(sd>0).sum()*1.5625/1e4,'ha')
