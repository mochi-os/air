// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What burns, smokes and bursts, drawn from pictures of simulated fire and
// smoke (tools/fire). A sheet is one simulation, frame by frame, and each frame
// says how much hides what is behind it, how it looks lit from each of six
// sides and how hot it glows. So a puff is lit by the sun where it now stands,
// by the sky, and by whatever burns beside it. A billow is one such picture in
// the air, facing the eye. All of them are drawn in one call, the furthest
// first: what they hide and what they give off are blended together, so that
// flames shine through thin smoke and are lost behind thick.
import * as THREE from 'three'
import { VEIL, air } from './trail'
import sheets from './billow.json'

export interface Sheet {
  first: number // its first frame's layer in the pictures
  frames: number
  tall: number // its height over its width
  foot: number // how far under its middle its burst began, of its height
  seconds: number // how long the simulation ran
}
export type Name = keyof typeof sheets
export const SHEETS: Record<Name, Sheet> = sheets
const NAMES = Object.keys(sheets) as Name[]

const WORDS = 20 // a billow's numbers: five vectors of four
const GLARE = -1, SPARK = -2 // drawn without a sheet: a light too bright for the eye, and a streak

// light is what all of them are lit by, set once a frame: the sun's or the
// moon's beam on a white thing facing it, the sky over it, the sea or land
// under it, and what burns beside it.
export const light = {
  uBeam: { value: new THREE.Color(1, 1, 1) },
  uSky: { value: new THREE.Color(0.3, 0.4, 0.55) },
  uGround: { value: new THREE.Color(0.08, 0.1, 0.14) },
}

const VERTEX = `
// Five of its own beside the position, normal and uv three declares (trail.ts): place and metres across; colour and how
// much hides; sheet, frame, turn and heat; the way to what burns beside it, as strong as it lights it, with how white
// that is; and what it stands along, or nothing for one turned any way, with a number of its own from 0 to 1. A spark's lamp is instead how far it streaks, and a
// glare's the least of the view it spans, and 1 where it is as much fainter as that has it larger.
attribute vec4 place, tint, show, lamp, axis;
uniform vec4 uSheet[${NAMES.length}];
uniform vec3 uSun;
uniform float uPixel;
varying vec2 vUv;
varying vec4 vTint, vShow;   // vShow: 0 a billow, 1 a glare, 2 a spark; heat; half its width, m; and its own seed
varying vec4 vLayer;         // two frames, the way from the first to the second, and height over width
varying vec3 vSun;
varying vec4 vLamp;
varying float vTorn;         // how far its outline is torn from the picture's
#include <fog_pars_vertex>
void main(){
	vec4 mvPosition=viewMatrix*vec4(place.xyz,1.0);
	float far=max(-mvPosition.z,0.01), least=2.2*far*uPixel, wide=max(place.w,least), kept=min(place.w/least,1.0);
	vTint=tint; vUv=position.xy+0.5; vLayer=vec4(0.0,0.0,0.0,1.0); vSun=vec3(0.0,0.0,1.0); vLamp=vec4(0.0); vTorn=dot(axis.xyz,axis.xyz)>0.0?0.02:0.035;
	vShow=vec4(0.0,show.w,0.5*wide,axis.w);
	vTint.a*=kept*kept;   // under a couple of pixels it would sparkle: held there, and as much fainter
	if(show.x<-1.5){
		vShow.x=2.0;
		vec4 tail=viewMatrix*vec4(place.xyz-lamp.xyz,1.0); vec2 run=mvPosition.xy-tail.xy*(far/max(-tail.z,0.01)); float reach=length(run);
		vec2 way=reach>1e-4?run/reach:vec2(0.0,1.0);
		mvPosition.xy+=way*((position.y-0.5)*reach+position.y*wide)+vec2(way.y,-way.x)*position.x*wide;
	} else if(show.x<-0.5){
		vShow.x=1.0; wide=max(wide,far*lamp.x); vShow.z=0.5*wide; float own=place.w/wide; vTint.a=tint.a*(lamp.y>0.5?own*own:1.0); mvPosition.xy+=position.xy*wide;   // a light the eye cannot take spans as much of the view as it does however far off it is
	} else {
		vec4 sheet=uSheet[int(show.x+0.5)];
		vec2 up=vec2(-sin(show.z),cos(show.z)); float high=wide*sheet.z;
		if(dot(axis.xyz,axis.xyz)>0.0){
			vec3 over=normalize((viewMatrix*vec4(axis.xyz,0.0)).xyz); vec2 seen=over.xy-over.z*mvPosition.xy/mvPosition.z; float lean=min(length(seen),1.0);   // as it lies across the way the eye looks
			mvPosition.xyz+=over*high*sheet.w;   // it stands on the place its burst began
			up=lean>1e-3?normalize(seen):vec2(0.0,1.0); high*=mix(1.0,lean,0.6);   // from its end, foreshortened
		}
		vec2 side=vec2(up.y,-up.x)*(fract(vShow.w*13.7)>0.5?1.0:-1.0);   // every other one is its picture's mirror image
		mvPosition.xy+=side*position.x*wide+up*position.y*high;
		float frame=clamp(show.y,0.0,sheet.y-0.001), whole=floor(frame);   // past its last frame, one that goes round is on its way to the first
		vLayer=vec4(sheet.x+whole,sheet.x+mod(whole+1.0,sheet.y),frame-whole,sheet.z);
		vec3 sun=(viewMatrix*vec4(uSun,0.0)).xyz, near=(viewMatrix*vec4(lamp.xyz,0.0)).xyz; float strong=length(near);
		vSun=vec3(dot(sun.xy,side),dot(sun.xy,up),sun.z);
		vLamp=vec4(strong>1e-4?vec3(dot(near.xy,side),dot(near.xy,up),near.z)/strong:vec3(0.0,0.0,1.0),strong); vTint.rgb=tint.rgb; vShow.w=vShow.w*0.5+(lamp.w>0.5?0.5:0.0);
	}
	gl_Position=projectionMatrix*mvPosition;
	#include <fog_vertex>
}`

const FRAGMENT = `
precision highp sampler2DArray;
uniform sampler2DArray tShape, tLight;   // lit from the right, the left and above, and how much hides; from under, before and behind, and how hot
uniform highp sampler3D tSmooth;   // the clouds' noise is all cells, and stands in a puff as dots
uniform vec3 uBeam, uSky, uGround;
uniform float uPixel;
varying vec2 vUv;
varying vec4 vTint, vShow, vLayer, vLamp;
varying vec3 vSun;
varying float vTorn;
#include <fog_pars_fragment>
${VEIL}
// lit is how much of a light it shows, by the way to it: each of the six sides as much as it faces it.
float lit(vec3 way,vec4 shape,vec4 rest){ vec3 share=way*way; return (way.x>0.0?shape.r:shape.g)*share.x+(way.y>0.0?shape.b:rest.r)*share.y+(way.z>0.0?rest.g:rest.b)*share.z; }
// fire is the light of burning fuel by how hot it is: dull red, orange, and yellow near white.
vec3 fire(float hot){ return vec3(6.0*pow(hot,2.1),2.5*pow(hot,2.5),0.6*pow(hot,3.6)); }
void main(){
	float far=1.0/gl_FragCoord.w, half_=vShow.z, hides, pass; vec3 shown;
	if(vShow.x>1.5){
		float across=1.0-abs(vUv.x*2.0-1.0); hides=vTint.a*across*smoothstep(0.0,0.5,vUv.y)*smoothstep(1.0,0.9,vUv.y); shown=vTint.rgb; pass=0.6*hides;
		if(hides<0.004) discard;
	} else if(vShow.x>0.5){
		float out_=length(vUv*2.0-1.0); if(out_>=1.0) discard;
		float glow=pow(1.0-out_,3.0)*0.55+0.45*exp(-28.0*out_*out_); hides=vTint.a*glow; shown=vTint.rgb*vShow.y; pass=0.0;   // added over what is behind it
	} else {
		vec2 at=vec2(vUv.x,1.0-vUv.y); float texel=2.0*half_/256.0, close=1.0-smoothstep(0.35,1.2,far*uPixel/texel), seed=vShow.w*9.7, thin=1.0-vTint.a; vec3 fine=vec3(0.0);
		vec3 torn=texture(tSmooth,vec3(at*vec2(1.0,vLayer.w)*0.42+seed,seed*0.37+(vLayer.x+vLayer.z)*0.004)).rgb-0.5;   // no two show the same outline, though they are of one picture
		at+=torn.xy*vTorn;
		if(close>0.0){ fine=texture(tSmooth,vec3(at*vec2(1.0,vLayer.w)*2.7+seed,seed+(vLayer.x+vLayer.z)*0.013)).rgb-0.5; at+=fine.xy*0.03*close; }   // nearer than its picture is sharp, finer billows are laid in it
		vec4 shape=mix(texture(tShape,vec3(at,vLayer.x)),texture(tShape,vec3(at,vLayer.y)),vLayer.z);
		float deep=-log(1.0-min(shape.a,0.985))*max(1.0+(3.2*torn.z+1.4*fine.z*close)*(0.25+thin),0.0);   // how much smoke the eye looks through: as it spreads there is less of it all over, so that its rim goes first and its middle last
		vec4 rest=mix(texture(tLight,vec3(at,vLayer.x)),texture(tLight,vec3(at,vLayer.y)),vLayer.z);
		float body=texture(tShape,vec3(at,vLayer.x),3.4).a; deep*=mix(smoothstep(0.08,0.75,body),1.0,clamp(3.0*rest.a*vShow.y,0.0,1.0)); 
		deep*=vTorn>0.03?1.0-smoothstep(0.30,0.47,length(at-0.5)+0.45*torn.x):smoothstep(0.0,0.2,min(min(at.x,1.0-at.x),at.y));   // smoke frays out at its rim over some way, which a picture a few hundred points across shows as a hard edge; burning fuel does not. One turned any way loses the corners of its picture, uneven all round, for smoke that filled them stands out as points
		hides=1.0-exp(-deep*vTint.a*vTint.a); hides*=smoothstep(0.0,0.12,vTint.a);
		if(hides<0.004) discard;
		float round_=0.25*(shape.r+shape.g+rest.g+rest.b);
		vec3 lights=uBeam*lit(vSun,shape,rest)+uSky*(0.55*shape.b+0.45*round_)+uGround*(0.6*rest.r+0.4*round_);
		if(vLamp.w>0.0) lights+=mix(vec3(1.0,0.36,0.08),vec3(1.0,0.93,0.82),step(0.5,vShow.w))*vLamp.w*lit(vLamp.xyz,shape,rest);
		float hot=-1.6*log(max(1.0-rest.a,0.004))*vShow.y; vec3 burning=fire(max(hot,0.0));
		pass=1.0-(1.0-hides)*exp(-0.8*dot(burning,vec3(0.25,0.4,0.2)));   // a flame hides what is behind it too: added to a bright sky it would be lost
		shown=(vTint.rgb*lights*hides+burning)/max(pass,1e-3); hides=pass;
		hides*=smoothstep(0.3*half_,1.2*half_,far);   // the eye inside it is not met by a wall
		hides*=smoothstep(-0.7*half_,0.5*half_,before(far)+0.35*half_);   // nor a surface in it by a line
		pass=hides;
	}
	float open=veil(far); if(vShow.x>1.5&&before(far)<0.0) open=0.0;
	if(vShow.x>0.5&&vShow.x<1.5) open*=smoothstep(-half_,0.0,before(far));   // a glare fades behind what stands before it: the ground it lies on cut it in two along a line
	gl_FragColor=vec4(shown,1.0);
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	gl_FragColor=vec4(gl_FragColor.rgb*hides*open,pass*open);
}`

const quad = () => {
  const geometry = new THREE.InstancedBufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute([-0.5, -0.5, 0, 0.5, -0.5, 0, 0.5, 0.5, 0, -0.5, 0.5, 0], 3))
  geometry.setIndex([0, 1, 2, 0, 2, 3])
  return geometry
}

export class Billows {
  readonly mesh: THREE.Mesh<THREE.InstancedBufferGeometry, THREE.ShaderMaterial>
  count = 0
  private readonly held: Float32Array // as they were added
  private readonly words: Float32Array // and in the order they are drawn
  private readonly order: Float64Array
  private readonly buffer: THREE.InstancedInterleavedBuffer

  constructor(readonly room: number) {
    this.held = new Float32Array(room * WORDS)
    this.words = new Float32Array(room * WORDS)
    this.order = new Float64Array(room)
    this.buffer = new THREE.InstancedInterleavedBuffer(this.words, WORDS, 1)
    this.buffer.setUsage(THREE.DynamicDrawUsage)
    const geometry = quad()
    ;['place', 'tint', 'show', 'lamp', 'axis'].forEach((name, k) => geometry.setAttribute(name, new THREE.InterleavedBufferAttribute(this.buffer, 4, k * 4)))
    geometry.instanceCount = 0
    const material = new THREE.ShaderMaterial({
      vertexShader: VERTEX,
      fragmentShader: FRAGMENT,
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide, // a mirrored one shows its back
      depthTest: false, // before() meets surfaces, softly
      fog: true,
      blending: THREE.CustomBlending,
      blendSrc: THREE.OneFactor,
      blendDst: THREE.OneMinusSrcAlphaFactor,
      uniforms: {
        ...THREE.UniformsUtils.clone(THREE.UniformsLib.fog),
        tShape: { value: null },
        tLight: { value: null },
        uSheet: { value: NAMES.map((n) => new THREE.Vector4(SHEETS[n].first, SHEETS[n].frames, SHEETS[n].tall, SHEETS[n].foot)) },
      },
    })
    Object.assign(material.uniforms, air, light)
    this.mesh = new THREE.Mesh(geometry, material)
    this.mesh.frustumCulled = false
    this.mesh.raycast = () => {}
    this.mesh.renderOrder = 3 // over the trails and the vapour
  }

  // dress hands it the pictures, once they are here: until then only what needs none is drawn.
  dress(shape: THREE.Texture, lights: THREE.Texture): void {
    this.mesh.material.uniforms.tShape.value = shape
    this.mesh.material.uniforms.tLight.value = lights
  }

  clear(): void {
    this.count = 0
  }

  private put(x: number, y: number, z: number, wide: number, r: number, g: number, b: number, hides: number, sheet: number, frame: number, turn: number, heat: number, lx: number, ly: number, lz: number, white: number, ax = 0, ay = 0, az = 0, own = 0): boolean {
    if (this.count >= this.room) return false
    const o = this.count++ * WORDS, w = this.held
    w[o] = x; w[o + 1] = y; w[o + 2] = z; w[o + 3] = wide
    w[o + 4] = r; w[o + 5] = g; w[o + 6] = b; w[o + 7] = hides
    w[o + 8] = sheet; w[o + 9] = frame; w[o + 10] = turn; w[o + 11] = heat
    w[o + 12] = lx; w[o + 13] = ly; w[o + 14] = lz; w[o + 15] = white
    w[o + 16] = ax; w[o + 17] = ay; w[o + 18] = az; w[o + 19] = own - Math.floor(own)
    return true
  }

  // add draws one billow this frame, so many metres across: turned so far, or standing on its place along an axis;
  // own is a number of its own, which must stay as it is while it lasts.
  add(x: number, y: number, z: number, wide: number, sheet: number, frame: number, turn: number, r: number, g: number, b: number, hides: number, heat: number, lx = 0, ly = 0, lz = 0, white = 0, ax = 0, ay = 0, az = 0, own = 0): boolean {
    return this.put(x, y, z, wide, r, g, b, hides, sheet, frame, turn % (2 * Math.PI), heat, lx, ly, lz, white, ax, ay, az, own)
  }

  // glare draws a light brighter than the eye can take: a glow so many metres
  // across, or so much of its range if that is more, added over what is behind it.
  // One that fades gives no more light for being drawn larger than it is.
  glare(x: number, y: number, z: number, wide: number, r: number, g: number, b: number, strong: number, least = 0, fades = false): boolean {
    return this.put(x, y, z, wide, r, g, b, Math.min(strong, 1), GLARE, 0, 0, Math.max(strong, 1), least, fades ? 1 : 0, 0, 0)
  }

  // streak draws something small and bright, or a chip of something, drawn out by so far behind it.
  streak(x: number, y: number, z: number, wide: number, dx: number, dy: number, dz: number, r: number, g: number, b: number, hides: number): boolean {
    return this.put(x, y, z, wide, r, g, b, hides, SPARK, 0, 0, 0, dx, dy, dz, 0)
  }

  // spark draws something small and burning, by how hot it is.
  spark(x: number, y: number, z: number, wide: number, dx: number, dy: number, dz: number, heat: number, hides: number): boolean {
    return this.streak(x, y, z, wide, dx, dy, dz, 6 * heat ** 1.5, 2.3 * heat ** 2.3, 0.6 * heat ** 3.6, hides)
  }

  // sort puts them in the order they are drawn from an eye, the furthest first.
  sort(eye: { x: number; y: number; z: number }, way: { x: number; y: number; z: number }): void {
    const n = this.count, w = this.held, order = this.order
    for (let k = 0, o = 0; k < n; k++, o += WORDS) {
      const near = w[o + 8] === GLARE ? 0.5 * w[o + 3] : 0 // a glare lies over the smoke it is in
      const deep = (w[o] - eye.x) * way.x + (w[o + 1] - eye.y) * way.y + (w[o + 2] - eye.z) * way.z - near
      order[k] = Math.round((400000 - Math.min(Math.max(deep, 0), 400000)) * 64) * this.room + k // in 16 mm steps, and which it is
    }
    order.subarray(0, n).sort()
    for (let k = 0; k < n; k++) {
      const from = (order[k] % this.room) * WORDS
      this.words.set(w.subarray(from, from + WORDS), k * WORDS)
    }
    this.buffer.clearUpdateRanges()
    if (n) this.buffer.addUpdateRange(0, n * WORDS)
    this.buffer.needsUpdate = true
    this.mesh.geometry.instanceCount = n
  }

  dispose(): void {
    this.mesh.geometry.dispose()
    this.mesh.material.dispose()
  }
}

// sheet_of is a sheet's number, as add takes it.
export const sheet_of = (name: Name): number => NAMES.indexOf(name)

// played is the frame of a sheet a billow shows at an age, its life through: a
// burst's frames were kept closer together at first, when it is quickest
// (tools/fire), and a flame's go round.
export function played(sheet: Sheet, through: number, paced = 1.6): number {
  return (sheet.frames - 1) * Math.pow(Math.min(Math.max(through, 0), 1), 1 / paced)
}
