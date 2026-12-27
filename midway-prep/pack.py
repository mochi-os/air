"""pack.py: the game's files: land.json (heights, tiles), ground-*.jpg, cover-*.png, lagoon.jpg, water.png, waves.png, trees.bin, coastline.json"""
import numpy as np,json,base64,time
from PIL import Image
from scipy import ndimage as nd
from skimage import measure
O='out/'; T0=time.time(); say=lambda *v:print('%4.0fs'%(time.time()-T0),*v,flush=True)
l=np.load('land.npz'); p=np.load('paint.npz'); X0,Z0=-3000,1450; H,W=l['height'].shape; h=l['height']; srgb=lambda v:np.where(v<=.0031308,v*12.92,1.055*np.clip(v,1e-9,1)**(1/2.4)-.055)
def varints(a):   # each row less the row's one before, zigzag, sevens; a nought is followed by how many more follow it
    d=np.diff(a.astype(int),axis=1,prepend=0).ravel(); z=np.where(d<0,-2*d-1,2*d); o=bytearray(); i=0
    def put(v):
        while v>127: o.append(v&127|128); v>>=7
        o.append(v)
    put(a.shape[1])
    while i<z.size:
        v=int(z[i]); put(v); i+=1
        if v==0:
            j=i
            while j<z.size and z[j]==0: j+=1
            put(j-i); i=j
    return base64.b64encode(bytes(o)).decode()
fields=[]; S=8; soft=nd.uniform_filter(h,5)*(~l['pave'])+h*l['pave']; polys=[]
for name,x0,z0,x1,z1 in(('sand',-2992,1488,776,4312),('eastern',1784,1616,4344,3224)):
    xs=np.arange(x0,x1+1,S); zs=np.arange(z0,z1+1,S); a=soft[np.clip(zs-Z0,0,H-1)][:,np.clip(xs-X0,0,W-1)]; a=np.clip(a,-1.5,60); cm=np.round(a*100).astype(int); level=nd.maximum_filter(l['pave'],17)[np.clip(zs-Z0,0,H-1)][:,np.clip(xs-X0,0,W-1)]&(cm>0); cm[level]=500; near=nd.binary_dilation(cm>0,iterations=2); cm[~near]=-150
    fields.append(dict(name=name,x=int(x0),z=int(z0),step=S,heights=varints(cm),shape=cm.shape)); say(name,cm.shape,'nodes on land',(cm>0).sum(),'text',len(fields[-1]['heights']),'top',cm.max()/100)
    c=measure.find_contours(np.pad(cm/100.,1,constant_values=-1.5),.3); 
    for q in c:
        q=(q-1)*S; q=np.stack([q[:,1]+x0,q[:,0]+z0],-1); q=measure.approximate_polygon(q,1.2); ar=abs(np.sum(q[:-1,0]*q[1:,1]-q[1:,0]*q[:-1,1]))/2
        if ar>20000: polys.append(np.round(q[:-1],1).tolist()); say('  shore',len(polys[-1]),'points',round(ar/1e4,1),'ha')
json.dump(dict(origin=[28.2334,-177.3668],polygons=polys),open(O+'coastline.json','w'),separators=(',',':'))
land=dict(tiles=[dict(ground='ground-sand.ktx2',cover='cover-sand.png',x=-3072,z=1024,size=4096),dict(ground='ground-eastern.ktx2',cover='cover-eastern.png',x=1024,z=1024,size=4096)],scale=.6)
# colour: the beach's pixels carried out under the water so no blue lies on the sand
rgb=p['rgb'].astype('f4'); dry=l['dry']; inner=nd.binary_erosion(dry,iterations=7); i=nd.distance_transform_edt(~inner,return_distances=False,return_indices=True); rgb=np.where(inner[...,None],rgb,rgb[tuple(i)]); blur=nd.gaussian_filter(rgb,(3,3,0)); rgb=np.where(inner[...,None],rgb,blur)
out=nd.distance_transform_edt(~dry); inland=nd.distance_transform_edt(dry); wet=np.clip(1-h/.55,0,1)*np.clip(l['beach']/255.,0,1); rgb*=(1-.42*wet)[...,None]   # sand the sea has just left is darker
ndvi=p['ndvi'].astype('f4'); can=p['canopy'].astype('f4'); lum=rgb.mean(-1); sat=(rgb.max(-1)-rgb.min(-1))/np.maximum(rgb.max(-1),.01)
grass=np.clip((ndvi-.28)/.3,0,1); sand=np.clip((lum-.22)/.12,0,1)*(1-grass); paved=np.clip((.32-ndvi)/.1,0,1)*(1-sand)*np.clip((.24-sat)/.08,0,1); paved=np.maximum(nd.gaussian_filter(paved,2),l['pave']*np.clip((.45-ndvi)/.1,0,1)); wood=np.clip((nd.uniform_filter(np.clip(can,0,12),7)-2)/3,0,1)*np.clip((ndvi-.45)/.15,0,1)
def lay(a,x,z,size,step,order=1):
    n=size//step; o=np.zeros((n,n)+a.shape[2:],'f4'); b=a[:H//step*step,:W//step*step]; b=b.reshape(H//step,step,W//step,step,*a.shape[2:]).mean((1,3)) if step>1 else b
    gx=(X0-x)//step; gz=(Z0-z)//step; sx=max(0,-gx); sz=max(0,-gz); dx=max(0,gx); dz=max(0,gz); m=b[sz:sz+n-dz,sx:sx+n-dx]; o[dz:dz+m.shape[0],dx:dx+m.shape[1]]=m; return o
for name,x,step in(('sand',-3072,1),('eastern',1024,2)):
    a=lay(rgb,x,1024,4096,step); m=a.sum(-1)==0; a[m]=np.median(rgb[dry],0); Image.fromarray((srgb(np.clip(a/.6,0,1))*255+.5).astype('u1')).save(O+f'ground-{name}.jpg',quality=88,subsampling=0)
    c=lay(np.stack([sand,np.maximum(grass,0)*(1-wood),paved],-1),x,1024,4096,2 if step==1 else 4); Image.fromarray((np.clip(c,0,1)*255).astype('u1')).save(O+f'cover-{name}.png'); say('tile',name)
# trees: each crown's top in the survey, where the satellite still sees green
top=nd.gaussian_filter(can,.9); peak=(nd.maximum_filter(top,5)==top)&(top>2.6)&dry; green=nd.uniform_filter(ndvi,7); dark=nd.uniform_filter(p['rgb'].astype('f4').mean(-1),7); peak&=(green>.5)&(dark<.115); z,x=np.nonzero(peak); ht=nd.maximum_filter(can,3)[z,x]; ok=ht<28; z,x,ht=z[ok],x[ok],ht[ok]; say('trees',z.size,'heights',np.percentile(ht,[5,25,50,75,95]).round(1))
from scipy.spatial import cKDTree
t=cKDTree(np.stack([x,z],-1)); order=np.argsort(-ht); live=np.ones(z.size,bool)
for k in order:
    if live[k]:
        for q in t.query_ball_point([x[k],z[k]],1.6+.11*ht[k]):
            if q!=k and live[q] and ht[q]<=ht[k]: live[q]=False
x,z,ht=x[live],z[live],ht[live]; t=cKDTree(np.stack([x,z],-1)); near=t.query(np.stack([x,z],-1),4)[0][:,1:].mean(1); rad=np.clip(near*.62,1.4,.34*ht+1.6); say('kept',x.size,'crown',np.percentile(rad,[5,50,95]).round(1))
# what a jet meets of them: each crown four fifths as tall as its tree, over the points of the ground's grid it covers, clear of the pavement
clear=nd.distance_transform_edt(~l['pave'])
for f in fields:
    n=f.pop('shape'); g=np.zeros(n,int); gx=(x+X0+.5-f['x'])/S; gz=(z+Z0+.5-f['z'])/S
    for a,b,q,r,u,v in zip(gx,gz,ht,rad/S,x,z):
        top=int(100*(max(h[v,u],0)+.8*q))
        for i in range(max(0,int(np.ceil(b-max(r,.5)))),min(n[0],int(b+max(r,.5))+1)):
            for j in range(max(0,int(np.ceil(a-max(r,.5)))),min(n[1],int(a+max(r,.5))+1)):
                if clear[min(H-1,max(0,f['z']+i*S-Z0)),min(W-1,max(0,f['x']+j*S-X0))]>16: g[i,j]=max(g[i,j],top)
    if g.any(): f['crowns']=varints(g); say('crowns',f['name'],(g>0).sum(),'top',g.max()/100,'text',len(f['crowns']))
land['fields']=fields; json.dump(land,open(O+'land.json','w'),separators=(',',':'))
rec=np.zeros(x.size,dtype=[('x','<u2'),('z','<u2'),('h','u1'),('r','u1')]); rec['x']=np.round((x+X0+.5+3072)*8); rec['z']=np.round((z+Z0+.5-1024)*8) ; rec['h']=np.clip(ht*8,0,255); rec['r']=np.clip(rad*24,0,255); rec.sort(order=['z']); rec.tofile(O+'trees.bin')
# the sea
a=np.load('sea1.npz'); b=np.load('sea2.npz'); Image.fromarray((srgb(np.clip(a['excess'].astype('f4')/.7,0,1))*255+.5).astype('u1')).save(O+'lagoon.jpg',quality=90,subsampling=0)
seen=a['nir'].astype('f4'); far=np.median(seen[:200]); seen=np.nan_to_num(np.clip((seen-far-.012)/.10,0,1)); hole=nd.binary_dilation(a['surf'],iterations=1); seen=np.where(hole,np.maximum(seen,.8*(np.nan_to_num(a['nir'])<0)),0); seen=nd.gaussian_filter(seen,1)[::1]; seen=seen.reshape(1536,2,1536,2).mean((1,3)); shore=b['shore']; seen*=np.clip((shore-24)/30,0,1)
old=np.asarray(Image.open('shelter.png').convert('L')).astype('f4')/255; n=old.shape[0]; ax=(-6144+8*(np.arange(1536)+.5)+6000)/12000*n-.5; g=np.meshgrid(ax,ax,indexing='ij'); calm=nd.map_coordinates(old,g,order=1,mode='constant'); say('calm of old size',n)
wade=np.clip(1-shore/26,0,1)*(~b['land']); water=np.stack([calm,np.clip(b['depth']/25.5,0,1),np.clip(seen,0,1)],-1); calm=np.maximum(calm,.8*np.clip(1-shore/120,0,1)); Image.fromarray((calm*255+.5).astype('u1')).save(O+'calm.png',optimize=True)
P=11.0; ph=b['time']*2*np.pi/P; use=nd.binary_dilation(seen>.02,iterations=12)|(shore<90); use=nd.gaussian_filter(use.astype('f4'),2); w=np.stack([.5+.5*np.cos(ph)*use,.5+.5*np.sin(ph)*use,np.maximum(np.clip(seen,0,1)**.7,.4*wade)],-1); Image.fromarray((np.clip(w,0,1)*255+.5).astype('u1')).save(O+'surf.png',optimize=True)
v=np.stack([seen,calm*.5,np.clip(b['depth']/12,0,1)],-1); Image.fromarray((np.clip(v,0,1)*255).astype('u1')).save('water-look.png')
