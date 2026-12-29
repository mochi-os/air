// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What a jet's own flow condenses in humid air, drawn on the jet (vapour.ts
// decides when and how strongly; what it leaves behind it is trail.ts's).
// Near Mach 1 it flies in a cloud that ends sharply on the shock behind it and
// thins forward to nothing, with a cap over its canopy and a sheet on each
// wing; a hard pull lays white sheets over the wings, torn off behind them;
// and at high alpha a rope winds back along each strake's vortex until the
// vortex bursts, and what is left of it blows away in rags.
// The clouds and sheets are one volume: a stack of slices facing the eye
// through the sphere they lie in, each pixel reading the density at its own
// place, so it has no edge but its own; each slice is tested against the
// jet's depth, so the jet shows through the cloud it flies in, from outside or
// from the cockpit. The ropes are tubes.
// Places are in the drawn jet's frame (x nose, y up, z starboard), from its
// points file (vapour): where the vortices leave it, its canopy at stations
// along it, its axis, and the wing's upper surface at spans.
import * as THREE from 'three'
import { LIFTED } from './bending'
import { air, VEIL } from './trail'

export interface Points {
  lex: number[] // where the starboard strake's vortex starts
  root: number[] // the wing root's trailing edge, where it leaves the airframe
  tip: number[]
  flap: number[]
  axis: number // the height the transonic cloud wraps
  canopy: number[][] // from its tail forward: x, the glass's top, its half width, its lowest edge
  wing: number[][] // out along it: z, the leading edge's x, the trailing edge's, its highest point
}

export const GLASS = 10 // the canopy's stations the volume reads
export const SPANS = 6 // and the wing's, evenly out along it
export const SLICES = 56 // across the sphere: a quarter of a metre apart over the wings, half over the biggest cloud

const VOLUME_VERTEX = `
attribute vec2 corner;
attribute float slice;
uniform vec3 uEye, uForward, uRight, uUp;   // the camera drawing this pass, in the jet's frame
uniform vec3 uCentre;                       // the sphere the volume lies in, in the jet's frame
uniform float uRadius, uNear;
varying vec3 vBody;
varying float vStep, vAlong;
#include <fog_pars_vertex>
void main(){
	vec3 toward=uCentre-uEye; float along=dot(toward,uForward);
	float first=max(uNear,along-uRadius), last=along+uRadius;
	float t=mix(last,first,slice);   // far to near: the slices are drawn back to front
	float off=t-along, reach=1.02*sqrt(max(uRadius*uRadius-off*off,0.0))*step(first,last);
	vec3 p=uEye+uForward*t+(toward-uForward*along)+(uRight*corner.x+uUp*corner.y)*reach;   // each slice a square over the sphere's section, square to the view
	vBody=p; vStep=max(last-first,0.0)/${SLICES - 1}.0; vAlong=t;
	vec4 mvPosition=modelViewMatrix*vec4(p,1.0);
	gl_Position=projectionMatrix*mvPosition; ${LIFTED('mvPosition')}
	#include <fog_vertex>
}`

const VOLUME_FRAGMENT = `
uniform vec4 uStrength;   // the transonic cloud, the canopy's cap, the transonic sheets on the wings and the film a pull lays over them
uniform vec3 uCone;       // the transonic cloud: its shock's x on the axis, its length from there forward, and its radius
uniform float uShock;     // the wing's own shock, as a share of its chord
uniform float uCanopy;    // the middle of the cap
uniform vec4 uGlass[${GLASS}];   // the canopy at stations from its tail forward (Points canopy)
uniform vec4 uWing[${SPANS}];    // the wing at spans out from its root: the leading edge's x, the trailing edge's, its highest point
uniform vec2 uSpan;       // how far out its first and last stand
uniform float uAxis;
uniform vec3 uSun, uColour;
uniform float uFlow;      // seconds the air has flowed over it
uniform highp sampler3D tNoise;
varying vec3 vBody;
varying float vStep, vAlong;
#include <fog_pars_fragment>
${VEIL}
vec3 glass(float x){   // the canopy at x: its top, half width and lowest edge, read between its stations and held past its ends
	vec4 a=uGlass[0];
	if(x<=a.x) return a.yzw;
	for(int k=1;k<${GLASS};k++){ vec4 b=uGlass[k]; if(x<=b.x) return mix(a.yzw,b.yzw,(x-a.x)/max(b.x-a.x,1e-4)); a=b; }
	return a.yzw; }
vec4 eddies(vec3 p){ return texture(tNoise,vec3((p.x+uFlow*26.0)/15.0,p.y/8.0+0.31,p.z/8.0+0.17)); }   // drawn out along the flow and carried aft with it
vec4 streaks(vec3 p){ vec2 q=vec2(p.y-uAxis,p.z), way=q/max(length(q),0.6); return texture(tNoise,vec3((p.x+uFlow*26.0)/21.0,way*0.30+q/34.0+0.4)); }   // and in the cloud round the body out from it, as the air opens round it
bool clear(vec3 p,float r){   // where nothing can stand, whatever the eddies
	if(uStrength.x>0.0&&p.x>uCone.x-0.8&&p.x<uCone.x+uCone.y+0.8&&r<1.45*uCone.z) return false;
	if(uStrength.y>0.0&&abs(p.x-uCanopy)<1.5&&abs(p.z)<1.4) return false;
	if(uStrength.z+uStrength.w>0.0){ float z=abs(p.z), h=p.y-mix(uWing[0].z,uWing[${SPANS - 1}].z,clamp((z-uSpan.x)/(uSpan.y-uSpan.x),0.0,1.0)); if(h>-0.7&&h<1.6&&z>uSpan.x-0.8&&z<uSpan.y+0.6&&p.x<uWing[0].x+0.4) return false; }
	return true; }
float density(vec3 p,vec4 n,vec4 m,vec3 g){   // how much water stands at p, per metre
	float sigma=0.0, rough=n.g*0.45+n.b*0.35+n.a*0.2-0.5, ray=(m.r-0.65)*1.1+(m.g-0.5)*0.45+(m.b-0.5)*0.25;
	if(uStrength.x>0.0){   // the transonic cloud: a bell opening aft from behind the canopy to the shock, where it ends
		float r=length(vec2(p.y-uAxis,p.z)), rim=r/uCone.z;
		float u=(p.x-uCone.x-0.12*uCone.z*rim*rim+1.1*(m.r-0.65))/uCone.y;   // the shock bulges aft on the axis, and is never quite still
		if(u>-0.1&&u<1.0){
			float open=uCone.z*sqrt(max(1.0-u,0.0))*(1.0+1.1*ray), edge=r/max(open,0.05);
			float dense=smoothstep(-0.012,0.02,u)*(0.16+1.1*exp(-5.5*max(u,0.0)));   // thick on the shock, a veil ahead of it
			sigma+=0.62*uStrength.x*dense*smoothstep(0.0,0.75,1.0-edge+0.35*rough)*(0.15+smoothstep(-0.30,0.34,ray+0.4*rough+0.22-0.5*u))*(1.0-smoothstep(0.55,1.0,u)); } }
	if(uStrength.y>0.0){   // the cap over the canopy: a skin of cloud lying on the glass behind the pilot's head, ending on a shock of its own
		float across=clamp(p.z/max(g.y,0.05),-1.0,1.0), h=p.y-(g.z+(g.x-g.z)*sqrt(1.0-across*across)), d=(p.x-uCanopy)/0.95;
		float lift=0.08+0.33*uStrength.y*(1.0-smoothstep(-0.45,0.9,d))*(1.0-0.5*(1.0-smoothstep(-1.0,-0.4,d)))+0.20*rough;   // a hump, highest over the glass's back
		sigma+=7.0*uStrength.y*smoothstep(-0.12,0.02,h)*(1.0-smoothstep(0.35*lift,1.25*lift,h))*smoothstep(-1.0,-0.74+0.4*rough,d-0.3*h)*(1.0-smoothstep(0.1,1.0,d-0.7*rough))*(1.0-smoothstep(0.7,1.25,abs(p.z)/max(g.y,0.05))); }
	if(uStrength.z+uStrength.w>0.0){ float z=abs(p.z), k=(z-uSpan.x)/(uSpan.y-uSpan.x)*${SPANS - 1}.0;   // over the wings
		if(k>-0.6&&k<${SPANS - 1}.35){ float at=clamp(k,0.0,${SPANS - 1}.0); int i=int(min(floor(at),${SPANS - 2}.0)); vec3 w=mix(uWing[i].xyz,uWing[i+1].xyz,at-float(i));
			float c=(w.x-p.x)/max(w.x-w.y,0.1), h=p.y-w.z+0.35*max(c-0.35,0.0)*max(c-0.35,0.0), span=smoothstep(-0.6,0.1,k)*(1.0-smoothstep(${SPANS - 1}.0-0.5,${SPANS - 1}.3,k-1.2*rough));
			if(c>-0.05&&c<1.9&&h>-0.5&&h<1.6){
				float film=uStrength.w*smoothstep(-0.02,0.1,c)*(1.0-smoothstep(0.45,1.45,c-1.7*rough)), deep=0.16+0.42*smoothstep(0.0,0.9,c)+0.5*rough;   // torn off behind the wing
				float sheet=uStrength.z*smoothstep(0.02,max(uShock-0.15,0.1),c)*(1.0-smoothstep(uShock-0.03,uShock+0.03,c+0.25*rough));
				float over=smoothstep(-0.45,-0.05,h);
				sigma+=span*over*(5.0*film*(1.0-smoothstep(0.2*deep,1.5*deep,h))*(1.0+1.8*rough)+4.0*sheet*(1.0-smoothstep(0.05,0.42+0.4*rough,h))); } } }
	return sigma; }
void main(){
	vec3 p=vBody; float r=length(vec2(p.y-uAxis,p.z));
	if(clear(p,r)) discard;
	bool under=p.x>uGlass[0].x-0.1&&p.x<uGlass[${GLASS - 1}].x+0.1&&p.y>uAxis&&abs(p.z)<1.5;
	vec3 g=under||uStrength.y>0.0&&abs(p.x-uCanopy)<1.5?glass(p.x):vec3(0.0); vec4 n=eddies(p), m=uStrength.x>0.0?streaks(p):vec4(0.5);
	float sigma=density(p,n,m,g);
	if(sigma<=0.0) discard;
	if(under){   // none inside the canopy, nor in the cockpit under it: the pilot looks out through clear air
		float above=max(p.y-g.z,0.0)/max(g.x+0.06-g.z,0.05), inside=above*above+pow(p.z/(g.y+0.06),2.0);
		sigma*=smoothstep(1.0,1.15,inside);
	}
	float slab=vStep;   // the slice stands for the air from it to the next one back, or to the skin where that comes first: whole slices alone meet the skin in steps
	float room=before(vAlong);
	if(room>-0.05) slab=min(max(room,0.0),vStep); else if(uBare>0.5) discard;   // a surface well before a slice that is drawn hides nothing: glass, or a jet's edge in part of a pixel
	float alpha=1.0-exp(-sigma*slab);
	if(alpha<0.012) discard;   // a slice fainter than a few 8-bit steps: many of them blended round each colour channel apart, and tint the cloud's thin edge
	vec4 sunward=uStrength.x>0.0?mix(eddies(p+uSun*0.55),streaks(p+uSun*0.8)-m+n,0.6):eddies(p+uSun*0.55);   // lit where there is less of it towards the sun than here
	float relief=(n.g-sunward.g)*0.45+(n.b-sunward.b)*0.35, out_=dot(normalize(vec3(0.0,p.y-uAxis,p.z)+vec3(0.0,1e-4,0.0)),uSun);
	float light=clamp(0.80+0.14*out_+0.75*relief,0.5,1.06);
	gl_FragColor=vec4(uColour*mix(vec3(0.62,0.70,0.82),vec3(1.0),light),alpha*veil(1.0/gl_FragCoord.w));
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
}`

// slices is the volume's stack: SLICES squares, the farthest first, whose
// corners the vertex shader places each pass.
export function slices(): THREE.BufferGeometry {
  const corner: number[] = [], slice: number[] = [], index: number[] = []
  for (let k = 0; k < SLICES; k++) {
    const base = k * 4
    for (const [x, y] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
      corner.push(x, y)
      slice.push(k / (SLICES - 1))
    }
    index.push(base, base + 1, base + 2, base, base + 2, base + 3)
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(new Array(SLICES * 12).fill(0), 3)) // placed by the shader, not from here
  geometry.setAttribute('corner', new THREE.Float32BufferAttribute(corner, 2))
  geometry.setAttribute('slice', new THREE.Float32BufferAttribute(slice, 1))
  geometry.setIndex(index)
  return geometry
}

// spans reads a wing at even steps out along it, however its stations lie.
export function spans(wing: number[][]): THREE.Vector4[] {
  const inner = wing[0][0], outer = wing[wing.length - 1][0]
  return Array.from({ length: SPANS }, (_, i) => {
    const z = inner + ((outer - inner) * i) / (SPANS - 1)
    let k = 1
    while (k < wing.length - 1 && z > wing[k][0]) k++
    const a = wing[k - 1], b = wing[k], f = (z - a[0]) / (b[0] - a[0])
    return new THREE.Vector4(a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f, a[3] + (b[3] - a[3]) * f, 0)
  })
}

export function volume_material(at: Points): THREE.ShaderMaterial {
  const material = new THREE.ShaderMaterial({
    vertexShader: VOLUME_VERTEX,
    fragmentShader: VOLUME_FRAGMENT,
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    fog: true,
    uniforms: {
      ...THREE.UniformsUtils.clone(THREE.UniformsLib.fog),
      uEye: { value: new THREE.Vector3() }, uForward: { value: new THREE.Vector3() }, uRight: { value: new THREE.Vector3() }, uUp: { value: new THREE.Vector3() },
      uCentre: { value: new THREE.Vector3() }, uRadius: { value: 1 }, uNear: { value: 0.1 },
      uStrength: { value: new THREE.Vector4() }, uCone: { value: new THREE.Vector3(0, 1, 1) }, uShock: { value: 0.7 }, uCanopy: { value: 0 },
      uGlass: { value: at.canopy.map(([x, top, half, sill]) => new THREE.Vector4(x, top, half, sill)) },
      uWing: { value: spans(at.wing) }, uSpan: { value: new THREE.Vector2(at.wing[0][0], at.wing[at.wing.length - 1][0]) },
      uAxis: { value: at.axis }, uSun: { value: new THREE.Vector3(0, 1, 0) }, uColour: { value: new THREE.Color(1, 1, 1) }, uFlow: { value: 0 },
    },
  })
  Object.assign(material.uniforms, { tNoise: air.tNoise, tSurface: air.tSurface, uSurface: air.uSurface, uBare: air.uBare, tVeil: air.tVeil, tVeiled: air.tVeiled, uVeil: air.uVeil })
  return material
}

export interface Sphere {
  x: number
  y: number
  z: number
  radius: number
}

// top is the canopy's top at x, read between its stations and held past its
// ends, as the volume's glass() reads it.
export function top(x: number, rows: number[][]): number {
  if (x <= rows[0][0]) return rows[0][1]
  for (let k = 1; k < rows.length; k++) {
    const a = rows[k - 1], b = rows[k]
    if (x <= b[0]) return a[1] + ((b[1] - a[1]) * (x - a[0])) / Math.max(b[0] - a[0], 1e-4)
  }
  return rows[rows.length - 1][1]
}

function round(a: Sphere, b: Sphere): Sphere { // the smallest sphere round both
  const gap = Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z)
  if (gap + b.radius <= a.radius) return a
  if (gap + a.radius <= b.radius) return b
  const radius = (gap + a.radius + b.radius) / 2, k = (radius - a.radius) / gap
  return { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k, z: a.z + (b.z - a.z) * k, radius }
}

// bounds is the sphere the volume lies in, in the jet's frame: round what
// shows of the transonic cloud, the canopy's cap and the sheets on the wings,
// tight, so its slices lie close.
export function bounds(strength: { x: number; y: number; z: number; w: number }, cone: { x: number; y: number; z: number }, canopy: number, at: Points): Sphere {
  const parts: Sphere[] = []
  if (strength.x > 0) parts.push({ x: cone.x + 0.42 * cone.y, y: at.axis, z: 0, radius: Math.hypot(0.42 * cone.y + 0.6, 1.2 * cone.z) })
  if (strength.y > 0) parts.push({ x: canopy, y: top(canopy, at.canopy) - 0.1, z: 0, radius: 1.45 })
  if (strength.z + strength.w > 0) {
    const lead = Math.max(...at.wing.map((w) => w[1])), trail = Math.min(...at.wing.map((w) => w[2] - 0.9 * (w[1] - w[2]))), outer = at.wing[at.wing.length - 1][0] + 0.5
    parts.push({ x: (lead + trail) / 2, y: at.axis + 0.4, z: 0, radius: Math.hypot((lead - trail) / 2, outer) * 0.92 + 0.6 })
  }
  return parts.length ? parts.reduce(round) : { x: 0, y: 0, z: 0, radius: 0.1 }
}

// The ropes. Each strake's vortex starts at its apex and runs aft over the
// wing root and a little outboard, climbing away from the airframe at half the
// alpha - the relative wind, turned down by the wing's downwash - and behind
// the airframe it lies where the jet left it, so that a turn bends it.
export interface Core {
  x: number // where it leaves the airframe, at the wing root's trailing edge
  spread: number // how far outboard it runs per metre aft
  tail: number // how far behind the airframe it fades out
}
export const core = (at: Points): Core => ({ x: at.root[0], spread: 0.09, tail: 26 })
export const RAGS = 9 // m past its burst that its vapour takes to blow away
export const ROWS = 64 // along each rope, half a metre apart
const ROUND = 10 // points round each

export interface Row {
  x: number
  y: number
  z: number
  width: number
  alpha: number
  burst: number // how far it has burst there, 0..1
}

const smooth = (x: number, low: number, high: number) => { const t = Math.min(1, Math.max(0, (x - low) / (high - low))); return t * t * (3 - 2 * t) }

// burst is where a core bursts at this alpha, x in the jet's frame: over the
// LEX-wing junction at 35°, at the wing root's trailing edge at 25°, and ever
// further behind the jet below that.
export function burst(alpha: number, lex: Core): number {
  const a = Math.min(alpha, 35)
  return a >= 25 ? (lex.x * (35 - a)) / 10 : lex.x - 0.5 * (25 - a) * (25 - a)
}

// Swing is how a jet turns, in its own frame, radians a second for each metre
// a second it flies: how the air it has left lies behind it.
export interface Swing {
  pitch: number // nose up
  yaw: number // nose to starboard
  roll: number // starboard wing down
}

// row lays one row of a rope, back metres aft of its apex: side 1 starboard,
// -1 port; k how strongly it shows, climb its rise per metre aft, at the x it
// bursts at.
export function row(r: Row, back: number, side: number, k: number, climb: number, at: number, apex: { x: number; y: number; z: number }, lex: Core, swing: Swing): Row {
  const length = apex.x - lex.x, x = apex.x - back, past = Math.max(0, at - x), t = Math.min(1, back / length), left = Math.max(0, back - length)
  const y = apex.y + climb * back, z = side * (apex.z + lex.spread * back), turn = swing.roll * left
  r.x = x
  r.y = y * Math.cos(turn) + z * Math.sin(turn) + 0.5 * swing.pitch * left * left
  r.z = z * Math.cos(turn) - y * Math.sin(turn) - 0.5 * swing.yaw * left * left
  r.burst = smooth(past, 0, 3)
  r.width = (0.14 + 0.5 * (1 - (1 - t) * (1 - t))) * (1 + 2.6 * (1 - Math.exp(-past / 3.5))) // thin at the apex, tight to its burst, and wide past it
  r.alpha = Math.min(1, 1.25 * k) * smooth(back, 0, 0.9) * Math.exp(-(past / RAGS) * (past / RAGS)) * (1 - smooth(back, length + 0.25 * lex.tail, length + lex.tail))
  return r
}

export function rows(into: Row[], side: number, k: number, climb: number, at: number, apex: { x: number; y: number; z: number }, lex: Core, swing: Swing): number {
  const length = Math.min(apex.x - lex.x + lex.tail, Math.max(0, apex.x - at) + 2 * RAGS)
  for (let i = 0; i < ROWS; i++) row(into[i], (length * i) / (ROWS - 1), side, k, climb, at, apex, lex, swing)
  return ROWS
}

const ROPE_VERTEX = `
attribute vec4 state;   // how dense, how far burst, how far aft along it, and how wide
attribute vec2 turn;    // the way round it
varying vec4 vState;
varying vec2 vRound;
varying vec3 vNormal;
varying vec3 vView;
varying vec3 vBody;
#include <fog_pars_vertex>
void main(){
	vState=state; vRound=turn; vBody=position;
	vec4 mvPosition=modelViewMatrix*vec4(position,1.0);
	vNormal=normalize(normalMatrix*normal); vView=normalize(-mvPosition.xyz);
	gl_Position=projectionMatrix*mvPosition; ${LIFTED('mvPosition')}
	#include <fog_vertex>
}`
const ROPE_FRAGMENT = `
uniform vec3 uColour, uSun;
uniform float uFlow, uPixel;
uniform highp sampler3D tNoise;
varying vec4 vState;
varying vec2 vRound;
varying vec3 vNormal;
varying vec3 vView;
varying vec3 vBody;
#include <fog_pars_fragment>
${VEIL}
void main(){
	if(uBare>0.5&&before(1.0/gl_FragCoord.w)<0.0) discard;
	vec3 normal=normalize(vNormal);
	float facing=abs(dot(normal,normalize(vView)));   // thick through its middle, clear at its outline: round from any side
	vec4 slow=texture(tNoise,vec3((vState.z-uFlow*24.0)/46.0,0.2,0.7));   // how tight it is wound wanders along it
	float wound=vState.z*0.9+5.0*(slow.r+slow.g)-uFlow*17.0, c=cos(wound), s=sin(wound); vec2 a=vec2(c*vRound.x-s*vRound.y,s*vRound.x+c*vRound.y);   // it turns about itself as it goes aft
	vec4 n=texture(tNoise,vec3((vState.z-uFlow*30.0)/13.0,a*0.045+0.4)), m=texture(tNoise,vec3((vBody.x+uFlow*22.0)/14.0,vBody.yz/7.0+0.2));
	float graze=length(vec2(dFdx(vState.z),dFdy(vState.z)))*gl_FragCoord.w/uPixel, calm=1.0/(1.0+0.5*max(graze-1.0,0.0)*max(graze-1.0,0.0));   // seen along it, its lumps close up into beads
	float rough=(n.g*0.45+n.b*0.35+n.a*0.2-0.5)*calm, torn=m.r*0.5+m.g*0.3+m.b*0.2-0.55, strand=0.5+0.5*(a.x*a.x-a.y*a.y);
	float rope=(0.75+0.5*strand*(0.4+slow.b))*(1.0+1.5*rough), rags=1.5*mix(0.45,smoothstep(-0.16,0.20,torn+0.12*(1.0-vState.y)),calm);
	float body=clamp(facing*1.12-0.12+1.3*(1.0-facing)*mix(rough,torn*calm,vState.y),0.0,1.0);   // its outline frays
	float alpha=1.0-exp(-2.4*vState.x*body*body*body*mix(rope,rags,vState.y));
	if(alpha<0.006) discard;
	float light=clamp(0.86+0.16*dot(normal,uSun)+0.5*mix(rough,torn*calm,vState.y),0.55,1.05);
	gl_FragColor=vec4(uColour*mix(vec3(0.62,0.70,0.82),vec3(1.0),light),alpha*veil(1.0/gl_FragCoord.w));
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
}`

export function rope_material(): THREE.ShaderMaterial {
  const material = new THREE.ShaderMaterial({
    vertexShader: ROPE_VERTEX,
    fragmentShader: ROPE_FRAGMENT,
    transparent: true,
    depthWrite: false,
    fog: true,
    uniforms: { ...THREE.UniformsUtils.clone(THREE.UniformsLib.fog), uColour: { value: new THREE.Color(1, 1, 1) }, uSun: { value: new THREE.Vector3(0, 1, 0) }, uFlow: { value: 0 } },
  })
  Object.assign(material.uniforms, { uPixel: air.uPixel, tNoise: air.tNoise, tSurface: air.tSurface, uSurface: air.uSurface, uBare: air.uBare, tVeil: air.tVeil, tVeiled: air.tVeiled, uVeil: air.uVeil })
  return material
}

// rope is a tube of ROWS rings, a ring of ROUND points and its first again.
export function rope(material: THREE.ShaderMaterial): THREE.Mesh<THREE.BufferGeometry, THREE.ShaderMaterial> {
  const n = ROUND + 1, count = ROWS * n, index: number[] = [], turn = new Float32Array(count * 2)
  for (let i = 0; i < ROWS; i++)
    for (let j = 0; j < n; j++) {
      const q = (j / ROUND) * Math.PI * 2, a = i * n + j
      turn[a * 2] = Math.cos(q)
      turn[a * 2 + 1] = Math.sin(q)
      if (i < ROWS - 1 && j < ROUND) index.push(a, a + 1, a + n, a + 1, a + n + 1, a + n)
    }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(count * 3), 3))
  geometry.setAttribute('normal', new THREE.BufferAttribute(new Float32Array(count * 3), 3))
  geometry.setAttribute('state', new THREE.BufferAttribute(new Float32Array(count * 4), 4))
  geometry.setAttribute('turn', new THREE.BufferAttribute(turn, 2))
  geometry.setIndex(index)
  geometry.setDrawRange(0, 0)
  const mesh = new THREE.Mesh(geometry, material)
  mesh.frustumCulled = false
  mesh.visible = false
  mesh.renderOrder = 2
  mesh.raycast = () => {}
  return mesh
}

// fill writes a rope's rows into its tube: a ring round each row, square to
// the rope and as wide as the row, carried from row to row without twisting.
// eye is the camera in the rows' frame and pixel a pixel's width a metre off,
// so a rope far away keeps a pixel and a half and dims rather than breaking
// into dots. Where two rows stand on one point a row takes its neighbour's way.
export function fill(mesh: THREE.Mesh, list: Row[], count: number, eye: { x: number; y: number; z: number }, pixel: number): void {
  const { position, normal, state } = mesh.geometry.attributes as Record<string, THREE.BufferAttribute>
  const pos = position.array as Float32Array, nor = normal.array as Float32Array, sta = state.array as Float32Array, n = ROUND + 1
  let tx = 1, ty = 0, tz = 0, ux = 0, uy = 1, uz = 0, aft = 0 // along the rope, the ring's reference, carried along, and how far
  for (let i = 0; i < count; i++) {
    const r = list[i], a = list[Math.max(0, i - 1)], b = list[Math.min(count - 1, i + 1)]
    const dx = b.x - a.x, dy = b.y - a.y, dz = b.z - a.z, dl = Math.hypot(dx, dy, dz)
    if (dl > 1e-4) { tx = dx / dl; ty = dy / dl; tz = dz / dl }
    aft += Math.hypot(r.x - a.x, r.y - a.y, r.z - a.z)
    let d = ux * tx + uy * ty + uz * tz, px = ux - d * tx, py = uy - d * ty, pz = uz - d * tz, pl = Math.hypot(px, py, pz) // the reference, brought square to the rope here
    if (pl < 1e-3) {
      const k = Math.abs(tx) < 0.9 ? [1, 0, 0] : [0, 1, 0]
      d = k[0] * tx + k[1] * ty + k[2] * tz
      px = k[0] - d * tx; py = k[1] - d * ty; pz = k[2] - d * tz; pl = Math.hypot(px, py, pz)
    }
    ux = px / pl; uy = py / pl; uz = pz / pl
    const vx = ty * uz - tz * uy, vy = tz * ux - tx * uz, vz = tx * uy - ty * ux // the ring's other axis
    const least = Math.hypot(eye.x - r.x, eye.y - r.y, eye.z - r.z) * pixel * 1.5
    let width = r.width, alpha = r.alpha
    if (width < least) { alpha *= width / least; width = least }
    for (let j = 0; j < n; j++) {
      const q = (j / ROUND) * Math.PI * 2, c = Math.cos(q), s = Math.sin(q), ox = ux * c + vx * s, oy = uy * c + vy * s, oz = uz * c + vz * s, o = i * n + j
      pos[o * 3] = r.x + (ox * width) / 2; pos[o * 3 + 1] = r.y + (oy * width) / 2; pos[o * 3 + 2] = r.z + (oz * width) / 2
      nor[o * 3] = ox; nor[o * 3 + 1] = oy; nor[o * 3 + 2] = oz
      sta[o * 4] = alpha; sta[o * 4 + 1] = r.burst; sta[o * 4 + 2] = aft; sta[o * 4 + 3] = width
    }
  }
  position.needsUpdate = normal.needsUpdate = state.needsUpdate = true
  mesh.geometry.setDrawRange(0, Math.max(0, count - 1) * ROUND * 6)
  mesh.visible = count > 1
}
