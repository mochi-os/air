"""town.py: Midway's buildings as they stand today, into out/pmdy.json: the mapped outlines moved to where the 2010 survey found them, their heights from it, what is gone since left out"""
import json,math
a=json.load(open('osm.json')); old=a['buildings']; out=[]
def add(n,wall,height,ridge=None,roof='flat',colour='#d8d3c4',top='#9a9a94',shift=(6.5,1),**more):
    p=[[round(x+shift[0],1),round(z+shift[1],1)] for x,z in old[n]['points']]; p=p[:-1] if p[0]==p[-1] else p
    b=dict(points=p,wall=wall,roof=roof,height=height,colour=colour,top=top,**more)
    if ridge: b['ridge']=ridge
    out.append(b); return b
def box(points,wall,height,**more): b=dict(points=[[round(x,1),round(z,1)] for x,z in points],wall=wall,roof='flat',height=height,colour='#b9b7ae',top='#8f8f89'); b.update(more); out.append(b)
for n in(39,5,1,4,2,6,3,16,17): add(n,'house',3.6,6.6,'hip','#e9e6da','#7f827d')
add(41,'house',3.6,6.6,'hip','#efece2','#7f827d'); add(19,'house',2.6,3.6,'hip','#e4e0d2','#77756f'); add(20,'house',2.6,3.7,'hip','#e4e0d2','#77756f')
add(40,'barracks',9.3,colour='#dcd6c4',top='#d9d9d4'); add(90,'barracks',9.5,colour='#d6cfba',top='#8f8f8a')
add(7,'block',3.2,4.8,'hip','#ddd7c6','#a3a39d'); add(45,'block',8.3,colour='#d2ccba',top='#96968f',dark=False); add(43,'block',3.8,colour='#d8d2c0',top='#a9a79f'); add(57,'block',4.2,colour='#d9d5c8',top='#d3d3cd')
add(50,'clad',5.6,colour='#c9c9c2',top='#dadad5'); b=add(51,'clad',4.8,colour='#bfc0ba',top='#b4b4ae'); p=b['points']; cx=sum(q[0] for q in p)/len(p); cz=sum(q[1] for q in p)/len(p)
i=max(range(len(p)),key=lambda k:math.dist(p[k],p[(k+1)%len(p)])); u=[(p[(i+1)%len(p)][k]-p[i][k])/math.dist(p[i],p[(i+1)%len(p)]) for k in(0,1)]
rect=lambda c,u,l,w:[[c[0]+u[0]*s*l/2-u[1]*t*w/2,c[1]+u[1]*s*l/2+u[0]*t*w/2] for s,t in((-1,-1),(1,-1),(1,1),(-1,1))]
box(rect((cx,cz),u,66,9),'clad',2.6,base=4.8,colour='#aeb0aa',top='#a4a49e')
add(56,'concrete',11.5,colour='#a9a69a',top='#8b8a84',dark=True); add(68,'clad',11.1,colour='#c4c5be',top='#a2a29c'); add(55,'block',4.6,colour='#cfc9b8',top='#8f8f88'); add(64,'clad',4.0,colour='#cfcfc8',top='#dcdcd7')
add(15,'clad',4.4,7.4,'gable','#c2c4bd','#c3c3bd'); add(28,'clad',3.6,4.6,'gable','#d5d5ce','#dbdbd6'); add(21,'house',4.0,5.8,'hip','#c9d3d3','#8b8d88'); add(22,'house',3.2,4.6,'hip','#dcd5c2','#7a6f62')
add(23,'cable',7.0,9.4,'hip','#a7a194','#4f4a44',dark=True)
for n in(46,47,48): add(n,'tank',12.4,shift=(7.5,2),colour='#e6e6e1',top='#dededa',dark=True)
add(69,'clad',4.6,7.2,'gable','#cfcabd','#b9b9b3')
for n in(88,89): add(n,'canopy',5.2,colour='#b9b9b4',top='#a9a9a3',shift=(4,2),dark=True)
add(70,'clad',7.0,9.8,'gable','#d7d8d3','#c9cac5',doors=True); add(32,'concrete',6.8,colour='#9b9789',top='#7d7b70',dark=True); add(18,'block',5.0,colour='#d0cab9',top='#a8a8a1')
add(58,'block',4.4,colour='#b9b4a5',top='#83827b',dark=True); add(78,'clad',5.5,colour='#c9c9c2',top='#b8b8b2',dark=True)
for n,s in((10,(6.5,1)),(11,(-4,0)),(13,(-6,0)),(14,(6,2)),(31,(6.5,1))): add(n,'house',2.8,3.6,'gable','#e6e2d6','#d6d6d0',shift=s)
add(8,'block',3.0,3.6,'gable','#dcd8cb','#a9a9a3'); add(9,'screen',3.3,shift=(4,0),colour='#cfd4cc',top='#c9cec6',dark=True); add(60,'screen',2.8,colour='#59615a',top='#4b534c',dark=True); add(12,'block',4.1,colour='#d5cfbe',top='#8e8e87')
add(37,'concrete',2.9,colour='#8d897c',top='#7a776a',dark=True); add(38,'concrete',3.0,colour='#a19d90',top='#7f7c70',dark=True); add(49,'block',5.0,colour='#b3ad9d',top='#6f6d66',dark=True)
for n in(71,72): add(n,'clad',3.4,colour='#b9bab4',top='#aeaea8',dark=True)
# the hangar: two tall bays with doors along their outer sides, and the shops between
add(0,'hangar',17.5,colour='#c3c1b6',top='#8d8d88',shift=(8,2)); add(36,'hangar',17.5,colour='#c3c1b6',top='#8d8d88',shift=(8,2)); add(81,'block',10.4,colour='#bdb9ac',top='#85857f',shift=(8,2),dark=True)
add(63,'ruin',14.6,colour='#7d6a58',top='#6a5a4c',shift=(-4,-2),dark=True)
# the power plant's exhausts
p=out[[i for i,b in enumerate(out) if b['wall']=='clad' and b['height']==11.1][0]]['points']; cx=sum(q[0] for q in p)/len(p); cz=sum(q[1] for q in p)/len(p)
ring=lambda x,z,r,n=12:[[x+r*math.cos(2*math.pi*k/n),z+r*math.sin(2*math.pi*k/n)] for k in range(n)]
for k in(-7,0,7): box(ring(cx+k*.9,cz+k*.4,.45),'tank',4.2,base=11.1,colour='#6f6a63',top='#3b3936',dark=True)
# piers, breakwaters and quays: a line, its width, its top and what holds it up
line=lambda points,width,top,on:dict(points=points,width=width,top=top,on=on)
a['piers']=[line([[-396,1741],[-221,1552]],10,3.0,'piles'),line([[-216,1547],[-171,1504]],2.6,3.0,'piles'),line([[-244,1787],[-94,1639]],13,2.8,'piles'),*[line([[x-4.5,z-4.5],[x+4.5,z+4.5]],10,3.2,'piles') for x,z in((-210,1564),(-234,1587),(-270,1619),(-317,1671))],line([[-174,1507],[-168,1501]],8,3.4,'piles'),
 line([[318,2043],[375,2139]],9,2.2,'piles'),line([[474,2048],[474,2074]],3,1.0,'piles'),line([[487,2048],[487,2070]],3,1.0,'piles'),line([[501,2048],[501,2062]],3,1.0,'piles'),line([[470,2051],[504,2051]],4,1.2,'piles'),
 line([[584,2046],[670,2341]],8,2.2,'wall'),line([[553,2513],[606,2469]],8,2.2,'wall'),line([[-20,2045],[588,2045]],10,2.0,'wall'),line([[-20,2047],[-128,2310]],10,2.0,'wall'),line([[-148,2352],[-220,2541]],10,2.0,'wall'),line([[-218,2543],[-33,2622],[406,2622],[557,2516]],10,1.9,'wall'),line([[559,2514],[676,2815]],7,1.8,'wall')]
a['buildings']=out; json.dump(a,open('out/pmdy.json','w'),separators=(',',':')); print(len(out),'buildings',len(a['piers']),'piers')
