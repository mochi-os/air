"""detail.py: the ground close up, one texture: sand's grain in red, grass in green, old asphalt in blue, each about a half and even over its tile (Poly Haven, CC0)"""
import numpy as np
from PIL import Image
from scipy import ndimage as nd
def one(names,spread):
    o=0
    for n,w in names: a=np.asarray(Image.open(f'detail/{n}.jpg').convert('RGB').resize((1024,1024),Image.LANCZOS)).astype('f4')/255; a=(a**2.2)@[.25,.65,.10]; a=np.log(a+.01); a-=nd.gaussian_filter(a,170,mode='wrap')*.85; o=o+w*(a-a.mean())/a.std()
    return np.clip(.5+spread*o/np.std(o),0,1)
o=np.stack([one([('coast_sand_01',.6),('gravelly_sand',.8)],.11),one([('forrest_ground_01',1),('aerial_grass_rock',.5)],.16),one([('aerial_asphalt_01',1),('asphalt_04',.6)],.12)],-1)
Image.fromarray((o*255+.5).astype('u1')).save('out/ground-detail.jpg',quality=88,subsampling=0); print(o.mean((0,1)),o.std((0,1)))
