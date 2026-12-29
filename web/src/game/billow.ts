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
import { LIFTED } from './bending'
import { NEARBY, VEIL, air } from './trail'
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

const WORDS = 21 // a billow's numbers: five vectors of four, and how high what is under it stands
const GLARE = -1, SPARK = -2, HAZE = -3, JET = -4 // drawn without a sheet: a light too bright for the eye, a streak, smoke too thin to have a shape, and water thrown up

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
attribute float under;   // how high the ground, the deck or the sea under it stands, far below where it is well clear of it
attribute vec4 place, tint, show, lamp, axis;
uniform vec4 uSheet[${NAMES.length}];
uniform vec3 uSun;
uniform float uPixel;
varying vec2 vUv;
varying vec4 vTint, vShow;   // vShow: 0 a billow, 1 a glare, 2 a spark, 3 haze, 4 a jet of water; heat; half its width, m; and its own seed
varying vec4 vLayer;         // two frames, the way from the first to the second, and height over width
varying vec3 vSun;
varying vec4 vLamp;
varying vec2 vLevel;         // how far below the eye it is, and how far below the eye what is under it stands
varying float vTorn;         // how far its outline is torn from the picture's
#include <fog_pars_vertex>
void main(){
	vec4 mvPosition=viewMatrix*vec4(place.xyz,1.0);
	float far=max(-mvPosition.z,0.01), least=2.2*far*uPixel, wide=max(place.w,least), kept=min(place.w/least,1.0);
	vTint=tint; vUv=position.xy+0.5; vLayer=vec4(0.0,0.0,0.0,1.0); vSun=vec3(0.0,0.0,1.0); vLamp=vec4(0.0); vTorn=dot(axis.xyz,axis.xyz)>0.0?0.02:0.035;
	vShow=vec4(0.0,show.w,0.5*wide,axis.w);
	vTint.a*=kept*kept;   // under a couple of pixels it would sparkle: held there, and as much fainter
	if(show.x<-3.5){
		vShow.x=4.0; vShow.y=show.y;
		vec3 foot=(viewMatrix*vec4(place.xyz-lamp.xyz,1.0)).xyz, run=mvPosition.xyz-foot; float reach=length(run);
		vec3 side=cross(run,mvPosition.xyz); side=length(side)>1e-4?normalize(side):vec3(1.0,0.0,0.0);
		wide*=mix(0.7,1.2,vUv.y); vLayer=vec4(vUv.x*wide,vUv.y*reach,0.0,1.0);
		mvPosition.xyz=foot+run*vUv.y+side*position.x*wide;
	} else if(show.x<-2.5){
		vShow.x=3.0; mvPosition.xy+=position.xy*wide;
	} else if(show.x<-1.5){
		vShow.x=2.0;
		vec4 tail=viewMatrix*vec4(place.xyz-lamp.xyz,1.0); vec2 run=mvPosition.xy-tail.xy*(far/max(-tail.z,0.01)); float reach=length(run);
		vec2 way=reach>1e-4?run/reach:vec2(0.0,1.0);
		mvPosition.xy+=way*((position.y-0.5)*reach+position.y*wide)+vec2(way.y,-way.x)*position.x*wide;
	} else if(show.x<-0.5){
		vShow.x=1.0; wide=max(wide,far*lamp.x); vShow.z=0.5*wide; vTint.a=tint.a*(lamp.y>0.5?place.w/wide:1.0); mvPosition.xy+=position.xy*wide;   // a light the eye cannot take spans as much of the view as it does however far off it is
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
	gl_Position=projectionMatrix*mvPosition; ${LIFTED('mvPosition')}
	vLevel=vec2(-dot(viewMatrix[1].xyz,mvPosition.xyz),cameraPosition.y-under);
	if(under>-1.0e8){   // it is tested against what the view has drawn as if so much nearer, by when the ground has taken all of it
		vec4 nearer=projectionMatrix*vec4(mvPosition.xy,mvPosition.z+min(0.75*vShow.z,-0.9*mvPosition.z),1.0); gl_Position.z=nearer.z/nearer.w*gl_Position.w; }
	${NEARBY}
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
varying vec2 vLevel;
varying float vTorn;
#include <fog_pars_fragment>
${VEIL}
// level_ is how many metres on from it, along the look, the ground under it lies: far past it where it is clear of any.
float level_(float far){ return vLevel.x>1.0e-3?min(far*(vLevel.y/vLevel.x-1.0),1.0e9):1.0e9; }
// lit is how much of a light it shows, by the way to it: each of the six sides as much as it faces it.
float lit(vec3 way,vec4 shape,vec4 rest){ vec3 share=way*way; return (way.x>0.0?shape.r:shape.g)*share.x+(way.y>0.0?shape.b:rest.r)*share.y+(way.z>0.0?rest.g:rest.b)*share.z; }
// fire is the light of burning fuel by how hot it is: dull red, orange, and yellow near white.
vec3 fire(float hot){ return vec3(6.0*pow(hot,2.1),2.5*pow(hot,2.5),0.6*pow(hot,3.6)); }
void main(){
	float far=1.0/gl_FragCoord.w, half_=vShow.z, hides, pass; vec3 shown;
	if(vShow.x>3.5){   // water thrown up: threads of it along the way it goes, torn into drops from its head down as it thins
		float across=vUv.x*2.0-1.0, seed=vShow.w*9.7, up=vUv.y;
		float thread=texture(tSmooth,vec3(vLayer.x*0.17+seed,vLayer.y*0.03-seed,seed*0.37)).b, drop=texture(tSmooth,vec3(vLayer.x*0.55+seed,vLayer.y*0.22-vShow.y*0.5,seed*0.61)).g, fine_=texture(tSmooth,vec3(vLayer.x*1.3-seed,vLayer.y*0.7+seed,seed*0.23)).b;
		float whole=0.46*thread+0.32*drop+0.22*fine_, torn=0.10+0.34*up*up+0.30*vShow.y+0.26*across*across;
		float round_=1.0-across*across, foot=mix(0.05,0.5,smoothstep(0.08,0.35,vShow.y));   // its foot is in the sea until the last of it is thrown, and then as ragged as its head
		hides=1.0-exp(-vTint.a*round_*round_*smoothstep(torn,torn+0.5,whole)*smoothstep(1.0,0.45,up)*smoothstep(0.0,foot,up));
		hides*=smoothstep(0.3*half_,1.2*half_,far)*smoothstep(-half_,0.3*half_,before(far)+0.35*half_);
		if(hides<0.002) discard;
		shown=vTint.rgb*(0.55*uBeam+0.45*uSky+0.2*uGround); pass=hides;
	} else if(vShow.x>2.5){   // thin smoke, soft all over and mottled, so that one lies in the next without a seam
		float out_=length(vUv*2.0-1.0), seed=vShow.w*9.7; if(out_>=1.0) discard;
		float mottled=1.0+1.8*(texture(tSmooth,vec3(vUv*0.45+seed,seed*0.37)).b-0.5)+1.2*(texture(tSmooth,vec3(vUv*1.3+seed,seed*0.61)).b-0.5);
		hides=1.0-exp(-vTint.a*exp(-2.77*out_*out_)*(1.0-pow(out_,6.0))*max(mottled,0.0));   // half as thick half way out
		hides*=smoothstep(0.3*half_,1.2*half_,far)*smoothstep(-0.7*half_,0.5*half_,before(far)+0.35*half_)*smoothstep(-0.75*half_,0.5*half_,level_(far));
		if(hides<0.001) discard;
		shown=vTint.rgb*(0.35*uBeam+0.4*uSky+0.25*uGround); pass=hides;   // about what a billow shows of each, all round
	} else if(vShow.x>1.5){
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
		deep*=vTorn>0.03?1.0-smoothstep(0.30,0.47,length(at-0.5)+0.45*torn.x):smoothstep(0.0,0.2,min(min(at.x,1.0-at.x),at.y))*smoothstep(0.0,0.18,1.0-at.y-0.12*max(torn.x+0.3,0.0));   // smoke frays out at its rim over some way, which a picture a few hundred points across shows as a hard edge; burning fuel does not. One turned any way loses the corners of its picture, uneven all round, for smoke that filled them stands out as points
		hides=1.0-exp(-deep*vTint.a*vTint.a); hides*=smoothstep(0.0,0.12,vTint.a);
		if(hides<0.004) discard;
		float round_=0.25*(shape.r+shape.g+rest.g+rest.b);
		vec3 lights=uBeam*lit(vSun,shape,rest)+uSky*(0.55*shape.b+0.45*round_)+uGround*(0.6*rest.r+0.4*round_);
		if(vLamp.w>0.0) lights+=mix(vec3(1.0,0.36,0.08),vec3(1.0,0.93,0.82),step(0.5,vShow.w))*vLamp.w*lit(vLamp.xyz,shape,rest);
		float hot=-1.6*log(max(1.0-rest.a,0.004))*vShow.y; vec3 burning=fire(max(hot,0.0));
		pass=1.0-(1.0-hides)*exp(-0.8*dot(burning,vec3(0.25,0.4,0.2)));   // a flame hides what is behind it too: added to a bright sky it would be lost
		shown=(vTint.rgb*lights*hides+burning)/max(pass,1e-3); hides=pass;
		hides*=smoothstep(0.3*half_,1.2*half_,far);   // the eye inside it is not met by a wall
		// Nor does a surface in it end it by a line. The ground it stands on takes it raggedly and over some way, since a row
		// of them seen from low down would each end along the one line; and all of it by three quarters of its half width
		// into the ground, where a pass with no depth to read cuts it (main, above).
		float room=before(far), level=level_(far), same=1.0-smoothstep(0.1,0.35,abs(room-level)/half_);
		hides*=mix(smoothstep(-0.7*half_,0.5*half_,room+0.35*half_),1.0,same)*smoothstep(-0.75*half_,-0.1*half_,level)*smoothstep(-0.75*half_,0.75*half_,level+(0.2+2.2*torn.y)*half_);
		pass=hides;
	}
	float open=veil(far); if(vShow.x>1.5&&vShow.x<2.5&&before(far)<0.0) open=0.0;
	if(vShow.x>0.5&&vShow.x<1.5) open*=smoothstep(-half_,0.0,before(far))*smoothstep(-0.75*half_,0.0,level_(far));   // a glare fades behind what stands before it: the ground it lies on cut it in two along a line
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
  // under is how high the ground, a deck or the sea stands at a place: what the smoke low over it meets.
  under: ((x: number, z: number, y: number) => number) | null = null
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
    geometry.setAttribute('under', new THREE.InterleavedBufferAttribute(this.buffer, 1, 20))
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
    w[o + 20] = this.under && sheet !== SPARK && sheet !== JET && wide > 0.5 ? this.under(x, z, y - wide) : -1e9
    return true
  }

  // add draws one billow this frame, so many metres across: turned so far, or standing on its place along an axis;
  // own is a number of its own, which must stay as it is while it lasts.
  add(x: number, y: number, z: number, wide: number, sheet: number, frame: number, turn: number, r: number, g: number, b: number, hides: number, heat: number, lx = 0, ly = 0, lz = 0, white = 0, ax = 0, ay = 0, az = 0, own = 0): boolean {
    return this.put(x, y, z, wide, r, g, b, hides, sheet, frame, turn % (2 * Math.PI), heat, lx, ly, lz, white, ax, ay, az, own)
  }

  // haze draws a puff of smoke too thin to have a shape: so thick in its middle, as an optical
  // depth, and half that half way out from it.
  haze(x: number, y: number, z: number, wide: number, r: number, g: number, b: number, thick: number, own: number): boolean {
    return this.put(x, y, z, wide, r, g, b, thick, HAZE, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, own)
  }

  // jet draws water thrown up, from its foot, so far from its head, to its head: so thick, as an
  // optical depth, and so much of its time gone, 0 to 1, as it is torn into drops.
  jet(x: number, y: number, z: number, dx: number, dy: number, dz: number, wide: number, r: number, g: number, b: number, thick: number, gone: number, own: number): boolean {
    return this.put(x, y, z, wide, r, g, b, thick, JET, gone, 0, 0, dx, dy, dz, 0, 0, 0, 0, own)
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
