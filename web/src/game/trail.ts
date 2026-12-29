// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The trails left in the air: a jet's contrails, where the air is cold enough,
// in humid air the thin lines off its wingtips and its flaps' edges (vapour.ts
// decides when), and the smoke of a rocket motor. A trail is a ring of marks, one each side of
// the jet at a time, each keeping the air it was left in, the wind it drifts
// with and how strong it was. A mark is written once: the chip works out from
// its age where it has drifted, how far it has spread and how much is left.
// Between two marks lies a strip that faces the eye, on which each pixel walks
// through the round trail behind it, so that it is as thick as it is deep, and
// has its lumps in the same places from every side.
import * as THREE from 'three'
import { LIFTED } from './bending'

export interface Place {
  x: number
  y: number
  z: number
}

// Mark is what a jet leaves at one moment.
export interface Mark {
  middle: Place // between its two sides
  half: Place // from there to the starboard one, m
  way: Place // the way it flies through the air, a unit long
  wind: Place // the air's own velocity, m/s
  port: number // how strong each side's is, 0..1
  starboard: number
  life: number // seconds until nothing is left
}

const WORDS = 16 // a mark's numbers: four vectors of four
const JUMP = 400 // m between two marks past which the jet was placed, not flown
const STEPS = 1024 // how finely a side's strength is kept

// kept is how strong a mark's two sides are in one number: port in whole steps,
// starboard in the half past them.
const kept = (port: number, starboard: number) => Math.round(STEPS * THREE.MathUtils.clamp(port, 0, 1)) + 0.5 * THREE.MathUtils.clamp(starboard, 0, 1)

// waited is how long after a mark the next is taken as no longer of the same
// run, in a trail of one every so many seconds.
const waited = (every: number) => 3 * every + 0.5

// What every trail and all vapour is drawn with, set once a frame.
export const air = {
  uTime: { value: 0 },
  uSun: { value: new THREE.Vector3(0, 1, 0) }, // towards the sun, in the world
  uPixel: { value: 0.001 }, // a pixel's width a metre off
  tNoise: { value: null as THREE.Texture | null }, // the clouds' own noise (build_cloud_noise)
  tSmooth: { value: null as THREE.Texture | null }, // and three that wander smoothly, with none of its cells
  // The depth of what the pass draws (vapour_held), and a pixel of it, across
  // and up, with its camera's near and far planes: 0 where it has none.
  tSurface: { value: null as THREE.Texture | null },
  uSurface: { value: new THREE.Vector4() },
  uBare: { value: 0 }, // 1 where the pass draws onto no depth of its own, and what stands behind a surface is left out here
  // The clouds drawn before it: what they let through, how far off they
  // stand, and a pixel of them, across and up, with whether there are any.
  tVeil: { value: null as THREE.Texture | null },
  tVeiled: { value: null as THREE.Texture | null },
  uVeil: { value: new THREE.Vector3() },
}

// VEIL reads what stands before a thing in the view: how many metres on from it
// a surface lies, far past it where the pass has none to read, and how much of
// it shows through the clouds, all of it where they stand behind.
export const VEIL = `
uniform highp sampler2D tSurface;
uniform vec4 uSurface;
uniform float uBare;
float before(float far){
	if(uSurface.z<=0.0) return 1.0e9;
	float d=texture2D(tSurface,gl_FragCoord.xy*uSurface.xy).x;
	return uSurface.z*uSurface.w/(uSurface.w-d*(uSurface.w-uSurface.z))-far;
}
uniform sampler2D tVeil, tVeiled;
uniform vec3 uVeil;
float veil(float far){
	if(uVeil.z<0.5) return 1.0;
	vec2 at=gl_FragCoord.xy*uVeil.xy;
	float open=texture2D(tVeil,at).a, stands=texture2D(tVeiled,at).x*100000.0;
	if(open>0.996||stands<1.0) return 1.0;
	float share=1.0-smoothstep(0.75,1.15,far/stands);   // a cloud beyond it hides none of it, one before it as much as it hides of the rest
	if(stands<500.0){   // in cloud, which hides more of it the further off it is: how far one sees there is read over the pixels round about, each being only a guess at it
		float sum=stands, met=1.0;
		for(int k=0;k<8;k++){ float turn=float(k)*2.4+0.7, reach=texture2D(tVeiled,at+(1.6+float(k))*vec2(cos(turn),sin(turn))*uVeil.xy).x*100000.0; if(reach>=1.0){ sum+=min(reach,900.0); met+=1.0; } }
		stands=sum/met; share=mix(exp(-uVeil.z*far/stands),1.0-smoothstep(0.75,1.15,far/stands),smoothstep(150.0,450.0,stands)); }
	return mix(open,1.0,share);
}`

// NEARBY draws a thing right up to the eye: nearer than the view begins, it would be cut along a line, and what is
// thinner than that is deep has not faded there. It ends a vertex shader.
export const NEARBY = 'gl_Position.z=max(gl_Position.z,-0.9999*gl_Position.w);'
const ROUNDED = '0.12,0.35' // the sines of the angles it is seen at between which its strips' ends go from round to square
const DEEPEST = '12.0' // how many times as thick as from the side it is taken to be, seen along it
const INSIDE = '0.9,3.0' // how far from the eye, in its half widths, it goes from nothing to all there
const LEAST = '0.3' // m before the eye that a strip on its way past it ends

// SPREAD is how a mark looks at an age: its width across, how thick it is (the
// optical depth through its middle), how far it has sunk, and how much of the
// way apart its two sides, out_ metres from its middle, still are.
const MOTOR = `
void spread(float age,float life,float ragged,float out_,out float width,out float thick,out float sink,out float apart){
	width=out_*(0.5+2.0*(1.0-exp(-age/0.35))+2.6*(1.0-exp(-age/5.0))+0.16*min(age,60.0));
	float going=life*(0.15+0.6*ragged);
	float left=clamp(1.0-(age-going)/max(life-going,0.01),0.0,1.0);
	thick=clamp(age/0.03,0.0,1.0)*left*(0.75+2.6*exp(-age/2.5));
	sink=0.0;
	apart=0.0;
}`
const SPREAD = {
  contrail: `
void spread(float age,float life,float ragged,float out_,out float width,out float thick,out float sink,out float apart){
	width=1.2+8.0*(1.0-exp(-age/3.0))+0.4*min(age,100.0)+0.2*max(age-100.0,0.0);
	float gap=clamp((age-0.15)/0.2,0.0,1.0);
	float going=life*(0.55+0.3*ragged);
	float left=clamp(1.0-(age-going)/max(life-going,0.01),0.0,1.0);
	thick=gap*left*(1.0+2.2*exp(-age/90.0));
	sink=37.0*(1.0-exp(-age/15.0));
	apart=exp(-age/(0.5+1.2*max(out_-1.0,0.0)));   // a fighter's two lines roll into one within a couple of spans, a tanker's over a mile or two
}`,
  line: `
void spread(float age,float life,float ragged,float out_,out float width,out float thick,out float sink,out float apart){
	width=0.16+0.5*(1.0-exp(-age/0.35))+0.25*age;
	float left=clamp(1.0-age/max(life,0.01),0.0,1.0);
	thick=1.6*left*left*(0.75+0.5*ragged);
	sink=2.0*age;
	apart=1.0;
}`,
  // One line of smoke, not two: out_ is how large the motor is, 1 a fighter's
  // missile. The jet's own rush spreads it at once, the air it stirred up after
  // that, and it goes in patches.
  motor: MOTOR,
  thread: MOTOR, // what is a metre or two wide, a flare's or a burnt piece's: its lumps are as much smaller, and there from the first
}
export type Kind = keyof typeof SPREAD

// CLOUDY is what a kind that grows into a cloud has of its lumps: the seconds
// over which they come, and then over which it tears; how long its large and its
// small ones are along it and across, m; how small on the screen each is let go;
// the reach of its winding, m, and how much of its width that is, soon and late.
const CLOUDY = {
  contrail: { old: '4.0,70.0', torn: '50.0,260.0', wide: '640.0', across: '400.0', fine: '170.0', round: '95.0', large: '18.0,60.0', small: '4.0,15.0', wind: '3100.0', sway: '0.35+1.1' },
  motor: { old: '-0.3,1.6', torn: '3.0,20.0', wide: '48.0', across: '24.0', fine: '20.0', round: '8.0', large: '1.8,6.0', small: '0.6,2.2', wind: '260.0', sway: '0.15+0.9' },
  thread: { old: '-0.4,0.7', torn: '1.0,6.0', wide: '24.0', across: '13.0', fine: '7.0', round: '4.2', large: '1.0,3.5', small: '0.25,1.0', wind: '110.0', sway: '0.25+1.1' },
}
// begins is whether a kind's trail starts as thick as it goes on: a contrail thins out at its ends.
const begins = (kind: Kind) => kind === 'motor' || kind === 'thread'
const cloudy = (kind: Kind) => (kind === 'line' ? null : CLOUDY[kind])
const REACH = (kind: Kind) => (kind === 'line' ? '1.25' : '1.6') // how far past its edge its lumps may stand, in its half widths

const VERTEX = (kind: Kind) => `
// Sixteen attributes at most, three of them the position, normal and uv three declares in every shader: Chrome counts
// those not read too, and draws nothing with a seventeenth. The position is a corner of the strip: which side of the
// jet's, which end of it and which edge.
attribute vec4 fromMiddle, fromHalf, fromWay, fromWind;            // the mark it starts at
attribute vec4 toMiddle, toHalf, toWay, toWind;                    // the one it ends at
attribute vec4 beforeMiddle, beforeWind, afterMiddle, afterWind;   // and those either side of the two
uniform float uTime, uPixel, uSeed, uWait;
uniform vec3 uSun;
uniform highp sampler3D tNoise;
varying float vAlong, vAcross, vRadius, vThick, vAge, vGraze, vSeed, vCalm, vPixel;
varying vec3 vNear;      // from the eye to its middle
varying vec4 vPart;      // how far past the marks it starts and ends at, in the reach of each one's rounding; how round its ends are; and that reach in pixels
varying vec4 vTurn;      // the strip's two ways across, side to side and towards the eye, each as so much level and so much up
varying vec2 vLight;     // how far each faces the sun
#include <fog_pars_vertex>
${SPREAD[kind]}
// ragged is where along its life a mark starts to go, drifting along the trail: moist and dry air lie in patches.
float ragged(float along){ return 0.5+0.25*sin(along/150.0+uSeed*6.2831853)+0.25*sin(along/330.0+uSeed*16.9646); }
// rounded is how much of the way from square to round the strips' ends at a mark are, by how nearly along the trail it is seen.
float rounded(vec3 at,vec3 way){ vec3 look=cameraPosition-at; return 1.0-smoothstep(${ROUNDED},length(cross(way,look))/max(length(look)*length(way),1e-4)); }
// parted is whether the jet was placed between two marks, or left none for a while.
bool parted(vec4 one,vec4 two){ return length(two.xyz-one.xyz)>${JUMP}.0||two.w-one.w>uWait; }
// strong is how strong a mark's two sides are (kept).
vec2 strong(float both){ return vec2(floor(both)/${STEPS}.0,fract(both)*2.0); }
// stand is where a mark's side has got to by now: blown by the wind it was left in, rolled in towards the other and sunk
// in the wake; and how far it has swayed from there, as wide as it then is.
vec3 stand(vec4 middle,vec3 wind,vec3 half_,float reach,vec3 along,float width,float sink,float apart,out vec4 swayed){
	swayed=vec4(0.0);
${
  cloudy(kind)
    ? `	vec3 sway=textureLod(tNoise,vec3(reach/${cloudy(kind)!.wind},uSeed+position.x*0.21,(uTime-middle.w)*0.0006),0.0).gba-0.5, level=normalize(vec3(along.z,0.0,-along.x)+vec3(1e-5,0.0,0.0)), up=cross(along,level);   // its two halves wind about each other, never evenly
	swayed=vec4((level*sway.y+(up.y<0.0?-up:up)*sway.x)*width*(${cloudy(kind)!.sway}*smoothstep(${cloudy(kind)!.old},uTime-middle.w)),sway.z);`
    : ''
}
	return middle.xyz+wind*(uTime-middle.w)+half_*apart*position.x-vec3(0.0,sink,0.0);
}
void main(){
	bool end=position.y>0.5;
	vec4 middle=end?toMiddle:fromMiddle, half_=end?toHalf:fromHalf, way=end?toWay:fromWay, wind=end?toWind:fromWind;
	vec4 off=end?fromMiddle:toMiddle, offHalf=end?fromHalf:toHalf, offWay=end?fromWay:toWay, offWind=end?fromWind:toWind;   // the other end
	vec4 next=end?afterMiddle:beforeMiddle, nextWind=end?afterWind:beforeWind;   // and the mark past this one
	float age=uTime-middle.w, width, thick, sink, apart, w, t, k, a; vec4 sway, aside;
	vec2 from=strong(fromWind.w), to=strong(toWind.w), self=end?to:from;
	spread(age,half_.w,ragged(way.w),length(half_.xyz),width,thick,sink,apart);
	thick*=position.x<0.0?self.x:self.y;
	float gone=max(uTime-fromMiddle.w-fromHalf.w,uTime-toMiddle.w-toHalf.w);
	bool none=parted(fromMiddle,toMiddle)||toMiddle.w<fromMiddle.w||gone>0.0||max(from.x+from.y,to.x+to.y)<=0.0;   // across a jump, from the newest round to the oldest, or with nothing left
	vec3 at=stand(middle,wind.xyz,half_.xyz,way.w,normalize(way.xyz),width,sink,apart,sway);
	// It runs from mark to mark as they now stand, not as the jet flew: seen nearly along it, a degree or two of sinking
	// and drift turns it right across the view. Each mark is turned midway between the strips that meet at it, and to its
	// swaying only where it is a few pixels wide: a strip wider than it is long, turned to that, would fold over itself.
	float fine=1.0-smoothstep(1.5,5.0,0.5*width/(length(cameraPosition-at)*uPixel));
	spread(uTime-off.w,offHalf.w,ragged(offWay.w),length(offHalf.xyz),w,t,k,a);
	vec3 one=stand(off,offWind.xyz,offHalf.xyz,offWay.w,normalize(offWay.xyz),w,k,a,aside), two=at+sway.xyz*fine, other=one+aside.xyz; one+=aside.xyz*fine;
	float broad=0.5*w*(1.0+1.1*smoothstep(${cloudy(kind)?.old ?? '4.0,70.0'},uTime-off.w)*aside.w);   // how wide it is there
	if((end?next.w>=middle.w:next.w<=middle.w&&!parted(beforeMiddle,fromMiddle))&&abs(next.w-middle.w)<3.0*(toMiddle.w-fromMiddle.w)+0.5&&length(next.xyz-middle.xyz)<3.0*length(toMiddle.xyz-fromMiddle.xyz)+30.0){
		spread(uTime-next.w,half_.w,ragged(way.w),length(half_.xyz),w,t,k,a);
		two=stand(next,nextWind.xyz,half_.xyz,2.0*way.w-offWay.w,normalize(way.xyz),w,k,a,aside); two+=aside.xyz*fine; }
	vec3 along=end?two-one:one-two; along=length(along)<0.01?normalize(way.xyz):normalize(along);
	at+=sway.xyz;
	float ahead=-(viewMatrix*vec4(at,1.0)).z, beyond=-(viewMatrix*vec4(other,1.0)).z, slid=ahead<${LEAST}&&beyond>${LEAST}?(${LEAST}-ahead)/(beyond-ahead):0.0;   // an end behind the eye is brought before it, along the strip
	float round_=rounded(at,way.xyz), beside=max(rounded(other,offWay.xyz),1e-3);
	at=mix(at,other,slid);
	if(beyond<${LEAST}&&ahead>${LEAST}) other=mix(other,at,(${LEAST}-beyond)/(ahead-beyond));
	vec3 level=normalize(vec3(along.z,0.0,-along.x)+vec3(1e-5,0.0,0.0)), up=cross(along,level);
	up*=up.y<0.0?-1.0:1.0;
	float old=smoothstep(${cloudy(kind)?.old ?? '4.0,70.0'},age);
	width*=1.0+1.1*old*sway.w;
	vec3 look=cameraPosition-at; float far=length(look);
	vec3 side=cross(along,look); float across=length(side); side=across<1e-4?level:side/across;
	// Seen nearly along it, it winds to and fro over itself, and strips that meet mark to mark would show their folds:
	// there each lies square by itself, and runs on past its marks as far as it is wide, going as the next one comes.
	vec3 run=end?at-other:other-at, eye=cameraPosition-0.5*(at+other), own=cross(run,eye); float turned=length(own)/max(length(run)*length(eye),1e-4);
	if(length(own)>1e-5){ own=normalize(own-look*dot(own,look)/max(far*far,1e-6)); side=normalize(mix(dot(side,own)<0.0?-side:side,own,round_)+own*1e-4); }
	vec3 on=cross(side,look)/max(far,1e-4); on*=dot(on,run)<0.0?-1.0:1.0;
	vec3 toward=cross(side,along);
	float least=far*uPixel*1.8; vRadius=0.5*width;
	if(width<least){ thick*=width/least; width=least; vRadius=0.5*least; }   // under a pixel and a half it would break into dots: held there, and as much thinner
	vGraze=far/max(across,1e-3); vCalm=1.0/(1.0+0.10*(vGraze-1.0)*(vGraze-1.0)); vPixel=far*uPixel*min(vGraze,30.0); vGraze=mix(min(vGraze,4.0),min(1.0/max(turned,1e-3),${DEEPEST}),round_);   // seen along it, its lumps close up into teeth
	// Strips that meet pass from one to the other over a pixel either side of the mark at least: over less, a pixel its
	// edges share between them, as they are smoothed, is weighed for each where the other is, and shows the gap.
	vec3 seen=(viewMatrix*vec4(at,1.0)).xyz, edge=mat3(viewMatrix)*side, onward=mat3(viewMatrix)*on; float before_=max(-seen.z,${LEAST});
	vec2 lies=edge.xy+seen.xy*edge.z/before_, goes=onward.xy+seen.xy*onward.z/before_;   // its end and the way past it, as the picture has them: off the middle of it a pixel is fewer metres than straight ahead
	float pixel=before_*uPixel*length(lies)/max(abs(lies.x*goes.y-lies.y*goes.x),0.1*length(lies));
	float past=ahead<${LEAST}?1e-3*vRadius:max(vRadius*round_,pixel), there=beyond<${LEAST}?1e-3*vRadius:max(beside*max(broad,0.5*least),length(cameraPosition-other)*uPixel);   // none past the end before the eye
	float deep=abs((viewMatrix*vec4(on,0.0)).z)*past, kept_=min(1.0,(max(ahead,${LEAST})-0.1)/max(deep,1e-6)), reach=turned*length(run)+past*kept_;   // nor any of it behind the eye
	vPart=vec4(end?vec2(reach/there,kept_):vec2(-kept_,-reach/there),round_,past/pixel);
	vAlong=mix(way.w,offWay.w,slid); vAcross=position.z*${REACH(kind)}; vThick=thick; vAge=mix(age,uTime-off.w,slid); vSeed=uSeed+position.x*0.37;
	vTurn=vec4(dot(side,level),dot(side,up),dot(toward,level),dot(toward,up));
	vLight=vec2(dot(side,uSun),dot(toward,uSun));
	vNear=at-cameraPosition;
	vec3 mvAt=at+side*vRadius*vAcross+on*(end?past:-past)*kept_;
	vec4 mvPosition=viewMatrix*vec4(mvAt,1.0);
	gl_Position=projectionMatrix*mvPosition; ${LIFTED('mvPosition')}
	if(none) gl_Position=vec4(2.0,2.0,2.0,1.0);
	${NEARBY}
	#include <fog_vertex>
}`

const FRAGMENT = (kind: Kind) => `
uniform highp sampler3D tNoise;
uniform vec3 uColour, uShade;
uniform float uPixel, uClear;
varying float vAlong, vAcross, vRadius, vThick, vAge, vGraze, vSeed, vCalm, vPixel;
varying vec3 vNear;
varying vec4 vPart;
varying vec4 vTurn;
varying vec2 vLight;
#include <fog_pars_fragment>
${VEIL}
void main(){
	float x=vAcross*vRadius, reach=${REACH(kind)}*vRadius, room=reach*reach-x*x;
	// Its share where it meets the strips either side of it, one in all. Square across, it passes to them over the two
	// pixels about the mark, counted in pixels from its own end: one short for its width whose ends lie askew has them
	// nearer each other on one side than the other, and by its length alone the shares would not come to one.
	vec2 ends=vec2(vPart.x+1.0,1.0-vPart.y), steep=vec2(length(vec2(dFdx(vPart.x),dFdy(vPart.x))),length(vec2(dFdx(vPart.y),dFdy(vPart.y))));
	ends=mix(ends/max(steep*vPart.w,vec2(1e-6)),ends,smoothstep(0.0,0.1,vPart.z));
	float part=smoothstep(0.0,2.0,ends.x)+smoothstep(0.0,2.0,ends.y)-1.0;
	if(vThick<0.003||room<=0.0||part<=0.0) discard;
	float deep=sqrt(room), step_=2.0*deep/${cloudy(kind) ? '7.0' : '3.0'}, pixel=vPixel;   // the metres along it under a pixel
${
  cloudy(kind)
    ? `	float old=smoothstep(${cloudy(kind)!.old},vAge), torn=smoothstep(${cloudy(kind)!.torn},vAge);
	float large=(1.0-smoothstep(${cloudy(kind)!.large},pixel))*vCalm, small=(1.0-smoothstep(${cloudy(kind)!.small},pixel))*vCalm;   // lumps finer than the pixels are left out, or they would sparkle`
    : `	float small=1.0-smoothstep(0.6,2.5,pixel);`
}
${
  begins(kind)
    ? `	float begun=smoothstep(0.0,3.0,vAlong/vRadius); begun*=begun;   // it thickens from where it was lit over some three times its half width: any quicker, so thick a smoke looks cut off square`
    : ''
}
	float through=1.0, sunlit=0.0;
	for(int k=0;k<${cloudy(kind) ? '7' : '3'};k++){
		float z=deep-step_*(float(k)+0.5);
		vec2 round_=x*vTurn.xy+z*vTurn.zw;
		float edge=length(vec2(x,z))/vRadius, sun=(x*vLight.x+z*vLight.y)/vRadius;
${
  cloudy(kind)
    ? `		vec4 wide=texture(tNoise,vec3(vAlong/${cloudy(kind)!.wide},round_/${cloudy(kind)!.across}+vSeed)), fine=texture(tNoise,vec3(vAlong/${cloudy(kind)!.fine},round_/${cloudy(kind)!.round}+vSeed*1.7+vAge*0.0015));
		float lump=(wide.g*0.6+wide.b*0.4-0.5)*large, curl=(fine.r*0.35+fine.g*0.35+fine.b*0.3-0.52)*small;
		float body=1.0-edge+old*(1.5*lump+1.1*curl)-0.35*torn*(1.0-0.6*lump);
		float dense=smoothstep(0.0,mix(0.9,0.55,old),body)*(1.0+old*2.0*curl);
		float lit=exp(-1.25*max(sqrt(max(1.0-edge*edge+sun*sun,0.0))-sun,0.0))*(1.0+1.3*old*(curl+lump));   // by how much of it lies between here and the sun`
    : `		vec4 fine=texture(tNoise,vec3(vAlong/19.0,round_/6.0+vSeed));
		float curl=(fine.g*0.5+fine.b*0.5-0.5)*small;
		float dense=smoothstep(0.0,0.9,1.0-edge+0.7*curl)*(1.0+1.6*curl);
		float lit=exp(-0.4*max(sqrt(max(1.0-edge*edge+sun*sun,0.0))-sun,0.0));`
}
		float taken=1.0-exp(-vThick*${begins(kind) ? 'begun*' : ''}max(dense,0.0)*step_/vRadius*vGraze*part);
		sunlit+=through*taken*lit; through*=1.0-taken;
	}
	float alpha=1.0-through; if(alpha<0.004) discard;
	float far=1.0/gl_FragCoord.w, share=smoothstep(${INSIDE},length(vNear)/vRadius);   // the eye inside it is not met by a wall, nor by a sheet hung across the view
	if(uClear>0.0) share*=smoothstep(0.2*uClear,uClear,length(vNear));
	share*=smoothstep(-vRadius,vRadius,before(far));   // nor a surface in it by a line
	float thin=vRadius/(far*uPixel);   // its radius in pixels: far off its edge is spread over one, or it would lie in steps
	share*=mix(clamp(0.5+0.8*thin-abs(x)/(far*uPixel),0.0,1.0),1.0,smoothstep(1.5,5.0,thin));
	gl_FragColor=vec4(uColour*mix(uShade,vec3(1.0),clamp(1.15*sunlit/alpha,0.0,1.0)),alpha*share*veil(far));
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
}`

// trail_material draws one jet's trail of a kind in a colour, shared by all, with
// a mark every so many seconds.
function trail_material(kind: Kind, colour: THREE.Color, every: number, seed: number, clear: number): THREE.ShaderMaterial {
  const material = new THREE.ShaderMaterial({
    vertexShader: VERTEX(kind),
    fragmentShader: FRAGMENT(kind),
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    fog: true,
    uniforms: {
      ...THREE.UniformsUtils.clone(THREE.UniformsLib.fog),
      uShade: { value: new THREE.Color(0.34, 0.42, 0.56) }, // what its far side has of the light, from the sky
      uSeed: { value: seed },
      uWait: { value: waited(every) },
      uClear: { value: clear },
    },
  })
  Object.assign(material.uniforms, air, { uColour: { value: colour } })
  return material
}

function strips(): THREE.InstancedBufferGeometry {
  const corner: number[] = [], index: number[] = []
  for (const side of [-1, 1]) {
    const base = corner.length / 3
    for (const end of [0, 1]) for (const edge of [-1, 1]) corner.push(side, end, edge)
    index.push(base, base + 1, base + 2, base + 1, base + 3, base + 2)
  }
  const geometry = new THREE.InstancedBufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(corner, 3)) // not places: the shader stands the corners by the marks
  geometry.setIndex(index)
  geometry.addGroup(0, 6, 0) // all of one side's strips and then all of the other's: drawn mark by mark, each side's next strip would lie in patches over the other's last
  geometry.addGroup(6, 6, 1)
  return geometry
}

export class Trail {
  readonly mesh: THREE.Mesh<THREE.InstancedBufferGeometry, THREE.ShaderMaterial[]>
  readonly material: THREE.ShaderMaterial
  marks = 0 // written so far, to the ring's room
  newest = -1 // the one the jet is still at
  begun = -Infinity // when it was begun
  last = -Infinity // and when any was last written
  end = -Infinity // when the last of them is gone
  open = false // whether its jet is still leaving it
  private readonly words: Float32Array
  private readonly buffer: THREE.InstancedInterleavedBuffer

  // room is how many marks it holds, one every so many seconds; clear is how far
  // off, m, it is all there: nearer it goes, to nothing at a fifth of that. What
  // the eye's own jet leaves ahead of the eye passes it too fast to be seen.
  // apart is how far, m, the newest goes from the one before it until another is
  // left, for as long as the two are still taken as of one trail: marks a slow
  // round leaves closer than its smoke is wide are strung out by the wind, and
  // the strips between them turn over each other like the ribs of a fan.
  constructor(kind: Kind, colour: THREE.Color, readonly room: number, readonly every: number, seed = Math.random(), clear = 0, readonly apart = 0) {
    this.words = new Float32Array((room + 3) * WORDS) // a strip reads four marks in a row: the last is kept again before the first, and the first two past the last, where the ring closes
    this.empty()
    this.buffer = new THREE.InstancedInterleavedBuffer(this.words, WORDS, 1)
    this.buffer.setUsage(THREE.DynamicDrawUsage)
    const geometry = strips()
    ;['Middle', 'Half', 'Way', 'Wind'].forEach((name, k) => {
      const from = (mark: string, at: number) => geometry.setAttribute(mark + name, new THREE.InterleavedBufferAttribute(this.buffer, 4, at * WORDS + k * 4))
      from('from', 1)
      from('to', 2)
      if (name === 'Middle' || name === 'Wind') { from('before', 0); from('after', 3) }
    })
    geometry.instanceCount = 0
    this.material = trail_material(kind, colour, every, seed, clear)
    this.mesh = new THREE.Mesh(geometry, [this.material, this.material])
    this.mesh.frustumCulled = false
    this.mesh.raycast = () => {}
    this.mesh.renderOrder = kind === 'contrail' ? 0 : 1 // under the vapour on the jets
  }

  // lay leaves a mark: the newest follows the jet until its time is up, and
  // stays where it then was.
  lay(time: number, mark: Mark): void {
    const w = this.words, was = this.newest
    let k = was
    const since = time - this.begun
    if (this.marks === 0 || (since >= this.every && (since >= 0.5 * waited(this.every) || this.gone() >= this.apart))) {
      k = (was + 1) % this.room
      this.newest = k
      this.begun = time
      if (this.marks < this.room) this.marks++
    }
    const before = (((k - 1 + this.room) % this.room) + 1) * WORDS, o = (k + 1) * WORDS, m = mark.middle
    const gap = this.marks > 1 ? Math.hypot(m.x - w[before], m.y - w[before + 1], m.z - w[before + 2]) : 0
    const along = (this.marks > 1 ? w[before + 11] : 0) + Math.min(gap, JUMP)
    const still = !mark.way.x && !mark.way.y && !mark.way.z // a round not yet moving: no way at all would leave its first strip undrawn, and the smoke cut off square
    w.set([m.x, m.y, m.z, time, mark.half.x, mark.half.y, mark.half.z, mark.life, mark.way.x, still ? 1 : mark.way.y, mark.way.z, along, mark.wind.x, mark.wind.y, mark.wind.z, kept(mark.port, mark.starboard)], o)
    this.last = time
    this.end = Math.max(this.end, time + mark.life)
    this.send(k + 1)
    const again = k === this.room - 1 ? 0 : k < 2 ? this.room + 1 + k : -1
    if (again >= 0) {
      w.copyWithin(again * WORDS, o, o + WORDS)
      this.send(again)
    }
    this.mesh.geometry.instanceCount = this.marks
  }

  // gone is how far the newest has got from the one before it.
  private gone(): number {
    if (this.marks < 2) return Infinity
    const one = this.mark(1).middle, two = this.mark().middle
    return Math.hypot(two.x - one.x, two.y - one.y, two.z - one.z)
  }

  // empty has every mark one left long ago.
  private empty(): void {
    for (let k = 3; k < this.words.length; k += WORDS) this.words[k] = -1e9
  }

  // send has a mark written to the card with the next picture drawn of it, or
  // all of them where many have waited: a trail out of sight is not drawn.
  private send(k: number): void {
    const waiting = this.buffer.updateRanges
    if (waiting.length === 1 && waiting[0].count === this.words.length) return
    if (waiting.length < 32) this.buffer.addUpdateRange(k * WORDS, WORDS)
    else this.whole()
    this.buffer.needsUpdate = true
  }

  private whole(): void {
    this.buffer.clearUpdateRanges()
    this.buffer.addUpdateRange(0, this.words.length)
    this.buffer.needsUpdate = true
  }

  // clear takes every mark away.
  clear(): void {
    this.marks = 0
    this.newest = -1
    this.begun = this.last = this.end = -Infinity
    this.open = false
    this.empty()
    this.mesh.geometry.instanceCount = 0
    this.whole()
  }

  // each hands every mark to be moved: a place, and the ways and winds to turn.
  carry(moved: (p: Place) => void, turned: (p: Place) => void): void {
    const w = this.words, p = { x: 0, y: 0, z: 0 }
    for (let k = 0; k < this.room + 3; k++)
      for (const [part, act] of [[0, moved], [4, turned], [8, turned], [12, turned]] as const) {
        const o = k * WORDS + part
        p.x = w[o]; p.y = w[o + 1]; p.z = w[o + 2]
        act(p)
        w[o] = p.x; w[o + 1] = p.y; w[o + 2] = p.z
      }
    this.whole()
  }

  // mark reads one back: the newest, or one so many before it.
  mark(back = 0): Mark & { time: number; along: number } {
    const o = (((this.newest - back + 2 * this.room) % this.room) + 1) * WORDS, w = this.words
    const place = (k: number) => ({ x: w[o + k], y: w[o + k + 1], z: w[o + k + 2] })
    return { middle: place(0), time: w[o + 3], half: place(4), life: w[o + 7], way: place(8), along: w[o + 11], wind: place(12), port: Math.floor(w[o + 15]) / STEPS, starboard: 2 * (w[o + 15] % 1) }
  }

  dispose(): void {
    this.mesh.geometry.dispose()
    this.material.dispose()
  }
}
