// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
// The FFT sea's GPU half: the initial amplitudes (spectrum.ts) evolved to this
// moment, transformed to the sea by an inverse FFT, every frame. The four
// cascades lie side by side in one strip of float targets, so each step is one
// draw for all of them:
//
//   evolve  h(k,t) and the seven fields derived from it, packed two complex
//           fields to a target pair: (Dx + i Dz, h + i Jxz) and
//           (Sx + i Sz, Jxx + i Jzz), since the inverse transform of a + i b,
//           for a and b the spectra of real fields, is a(x) + i b(x)
//   fft     a Stockham radix-2 pass per stage, along x and then along z,
//           in natural order so there is no bit reversal
//   finish  per cascade: the sign the centred spectrum leaves, out to two
//           mipmapped half-float textures the sea samples - displacement
//           (Dx, h, Dz, Jxz) and derivatives (Sx, Sz, Jxx, Jzz)
//   foam    what the breaking crests have laid, over the longest tile
//
// The horizontal displacement is choppiness times -i k/|k| h with the sign that
// sharpens crests and flattens troughs, as a Gerstner wave does.
import * as THREE from 'three'
import { prepared } from './prepared'
import { CASCADES, omega, sea, type Wind } from './spectrum'

const CHOPPY = 1.2
// REPEAT is the seconds after which the FFT sea repeats exactly: each wave's
// frequency is rounded to whole cycles in it (the dispersion's repeat time), so
// its clock wraps there without a seam and its phases stay small enough for a
// float however long the world has run - which time compression makes days.
// It divides the sea's own period (engine.ts SEA_PERIOD), which the clock handed
// to update has already been wrapped by.
export const REPEAT = 1024

const VERTEX = `void main(){ gl_Position=vec4(position.xy,0.0,1.0); }`

const COMMON = `precision highp float; precision highp int;
vec2 cmul(vec2 a, vec2 b){ return vec2(a.x*b.x-a.y*b.y, a.x*b.y+a.y*b.x); }
vec2 muli(vec2 a){ return vec2(-a.y,a.x); }`

export const EVOLVE = (size: number) => `${COMMON}
uniform sampler2D u_amplitudes; uniform float u_time, u_choppy; uniform vec4 u_lengths;
layout(location=0) out vec4 o_first; layout(location=1) out vec4 o_second;
void main(){
	ivec2 p=ivec2(gl_FragCoord.xy); int c=p.x/${size}; int x=p.x-c*${size};
	float L=u_lengths[c];
	vec2 k=vec2(float(x-${size / 2}),float(p.y-${size / 2}))*(6.2831853/L); float kl=length(k);
	if(kl<1.0e-6){ o_first=vec4(0.0); o_second=vec4(0.0); return; }
	vec4 h0=texelFetch(u_amplitudes,p,0);
	float w=sqrt(9.81*kl+7.4e-5*kl*kl*kl); w=floor(w*${REPEAT / (2 * Math.PI)}+0.5)*${(2 * Math.PI) / REPEAT};   // whole cycles in REPEAT s
	float phase=w*u_time; vec2 e=vec2(cos(phase),sin(phase));
	vec2 h=cmul(h0.xy,vec2(e.x,-e.y))+cmul(h0.zw,e);   // travels along +k
	vec2 ih=muli(h); float ik=1.0/kl;
	vec2 dx=ih*(u_choppy*k.x*ik), dz=ih*(u_choppy*k.y*ik);
	vec2 jxx=h*(-u_choppy*k.x*k.x*ik), jzz=h*(-u_choppy*k.y*k.y*ik), jxz=h*(-u_choppy*k.x*k.y*ik);
	vec2 sx=ih*k.x, sz=ih*k.y;
	o_first=vec4(dx+muli(dz), h+muli(jxz));
	o_second=vec4(sx+muli(sz), jxx+muli(jzz)); }`

export const FFT = (size: number) => `${COMMON}
uniform sampler2D u_first, u_second; uniform int u_stage, u_axis;
layout(location=0) out vec4 o_first; layout(location=1) out vec4 o_second;
void main(){
	ivec2 p=ivec2(gl_FragCoord.xy); int base=(p.x/${size})*${size};
	int o=u_axis==0?p.x-base:p.y; int span=1<<u_stage;
	int block=o/(2*span); int q=o-block*2*span; int r=q/span; int m=q-r*span; int j=block*span+m;
	ivec2 p0=u_axis==0?ivec2(base+j,p.y):ivec2(p.x,j);
	ivec2 p1=u_axis==0?ivec2(base+j+${size / 2},p.y):ivec2(p.x,j+${size / 2});
	float angle=3.14159265358979*float(m)/float(span); vec2 w=vec2(cos(angle),sin(angle));   // inverse transform: +2 pi m / (2 span)
	vec4 a0=texelFetch(u_first,p0,0), a1=texelFetch(u_first,p1,0), b0=texelFetch(u_second,p0,0), b1=texelFetch(u_second,p1,0);
	vec4 ta=vec4(cmul(a1.xy,w),cmul(a1.zw,w)), tb=vec4(cmul(b1.xy,w),cmul(b1.zw,w));
	float s=r==0?1.0:-1.0;
	o_first=a0+s*ta; o_second=b0+s*tb; }`

const FINISH = (size: number) => `${COMMON}
uniform sampler2D u_first, u_second; uniform int u_cascade;
layout(location=0) out vec4 o_displacement; layout(location=1) out vec4 o_derivative;
void main(){
	ivec2 p=ivec2(gl_FragCoord.xy); ivec2 s=ivec2(p.x+u_cascade*${size},p.y);
	float flip=((p.x+p.y)&1)==0?1.0:-1.0;   // the spectrum is stored centred: (-1)^(x+z)
	vec4 a=texelFetch(u_first,s,0)*flip, b=texelFetch(u_second,s,0)*flip;
	o_displacement=vec4(a.x,a.z,a.y,a.w);   // Dx, h, Dz, Jxz
	o_derivative=b; }` // Sx, Sz, Jxx, Jzz

// The foam breaking waves leave, over the first cascade's tile: where the two longest cascades squeeze the
// surface together past u_break it breaks and lays foam, which stays with its water as the crest runs on
// and thins over u_life seconds. The surface's squeeze is a gaussian of the spectrum's own slope variance,
// so the threshold is set from the share of the sea a wind of this speed keeps breaking (BREAKING).
const FOAM_SIZE = 1024
const RUN = 8 // s of sea run before the first is drawn
const STEPS = 24 // in how many steps
const SMOOTH = 97 // the second cascade is read at the mip this many texels a side, whatever the grid: 2.7 m, what a breaking crest is long
const LIFE = 3.8 // s: a patch's fall to a third, from the 2-5 s of whitecaps filmed at sea
const FOAM = `${COMMON}
uniform sampler2D u_was, u_displacement0, u_displacement1, u_derivative0, u_derivative1; uniform float u_step, u_break, u_soft, u_life, u_repeat, u_level;
layout(location=0) out vec4 o_foam;
void main(){
	vec2 uv=gl_FragCoord.xy/${FOAM_SIZE}.0;
	vec4 d=textureLod(u_derivative0,uv,0.0)+textureLod(u_derivative1,uv*u_repeat,u_level);
	float jxz=textureLod(u_displacement0,uv,0.0).w+textureLod(u_displacement1,uv*u_repeat,u_level).w;
	float j=(1.0+d.z)*(1.0+d.w)-jxz*jxz;
	float fresh=smoothstep(u_break,u_break-u_soft,j);
	vec4 was=texelFetch(u_was,ivec2(gl_FragCoord.xy),0);
	float foam=max(was.r*exp(-u_step/u_life),fresh), under=max(was.g*exp(-u_step/(u_life*2.5)),fresh);   // g: the bubbles beneath, which outlast the foam and pale the water
	o_foam=vec4(foam,under,fresh,1.0); }`

// The share of the sea whose surface is breaking at a moment under a wind (m/s): it grows as the whitecaps
// Monahan and O'Muircheartaigh (1980) counted, 3.84e-6 U^3.41 of the sea, at 0.13 of them, and no further than
// a 27 kt wind takes it, past which the caps run together into sheets. Their own count, 2.4 per cent of the
// sea in a 25 kt wind, crowds the view behind an aircraft and its symbology: a few caps read as wind enough.
export const BREAKING = (speed: number) =>
  Math.min(0.13 * 3.84e-6 * Math.pow(speed, 3.41), 0.004)
// The deviations above the mean of a gaussian that a share p of it lies past (Abramowitz and Stegun 26.2.23).
function quantile(p: number): number {
  const t = Math.sqrt(-2 * Math.log(Math.min(Math.max(p, 1e-12), 0.5)))
  return (
    t -
    (2.515517 + 0.802853 * t + 0.010328 * t * t) /
      (1 + 1.432788 * t + 0.189269 * t * t + 0.001308 * t * t * t)
  )
}

// Water is the sea's surface where something floats: how far the waves have carried it, m east, up and south, and
// how it leans, metres of rise to a metre east and south.
export interface Water {
  east: number
  height: number
  south: number
  leans: [number, number]
}

// floating is the sea at one place of the chart as EVOLVE and the transform have it, for what floats there, at any
// moment: the waves are added up once by the rate they run at, whole cycles in REPEAT, which leaves a few hundred turns
// to a moment. reach is how far it bears on the water, m from its middle: waves short beside that pass under it unfelt.
export function floating(
  table: Float32Array,
  size: number,
  x: number,
  z: number,
  reach: number
): (time: number) => Water {
  const rates = new Map<number, Float64Array>() // by cycles: the cosine's and the sine's share of each of the five
  for (let c = 0; c < 2; c++) // the third tile's are ripples to anything that floats
    for (let j = 0; j < size; j++)
      for (let i = 0; i < size; i++) {
        const o = (j * size * CASCADES.length + c * size + i) * 4
        if (!table[o] && !table[o + 1]) continue
        const unit = (2 * Math.PI) / CASCADES[c]
        const kx = (i - size / 2) * unit,
          kz = (j - size / 2) * unit
        const k = Math.hypot(kx, kz)
        const felt = 2 * Math.exp(-0.5 * (k * reach) ** 2) // each is paired with its opposite's conjugate
        if (k < 1e-6 || felt < 1e-3) continue
        const cycles = Math.floor((omega(k) * REPEAT) / (2 * Math.PI) + 0.5)
        const cos = Math.cos(kx * x + kz * z),
          sin = Math.sin(kx * x + kz * z)
        const a = felt * (table[o] * cos - table[o + 1] * sin),
          b = felt * (table[o] * sin + table[o + 1] * cos)
        let sum = rates.get(cycles)
        if (!sum) rates.set(cycles, (sum = new Float64Array(10)))
        sum[0] += a
        sum[1] += b
        ;[(CHOPPY * kx) / k, (CHOPPY * kz) / k, kx, kz].forEach((by, n) => {
          sum[2 + 2 * n] -= by * b
          sum[3 + 2 * n] += by * a
        })
      }
  return (time) => {
    const all = [0, 0, 0, 0, 0]
    for (const [cycles, sum] of rates) {
      const turn = (2 * Math.PI * cycles * time) / REPEAT,
        cos = Math.cos(turn),
        sin = Math.sin(turn)
      for (let n = 0; n < 5; n++) all[n] += sum[2 * n] * cos + sum[2 * n + 1] * sin
    }
    return { height: all[0], east: all[1], south: all[2], leans: [all[3], all[4]] }
  }
}

export class Waves {
  private foams: THREE.WebGLRenderTarget[] = []
  private readonly foaming: THREE.ShaderMaterial
  readonly displacement: THREE.Texture[] = []
  readonly derivative: THREE.Texture[] = []
  private readonly table: Float32Array<ArrayBuffer>
  private readonly amplitudes: THREE.DataTexture
  private readonly ping: THREE.WebGLMultipleRenderTargets
  private readonly pong: THREE.WebGLMultipleRenderTargets
  private readonly outputs: THREE.WebGLMultipleRenderTargets[] = []
  private readonly evolve: THREE.ShaderMaterial
  private readonly fft: THREE.ShaderMaterial
  private readonly finish: THREE.ShaderMaterial
  private last: number | null = null
  private readonly quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2))
  private readonly room = new THREE.Scene()
  private readonly camera = new THREE.Camera()

  constructor(
    readonly wind: Wind,
    seed: number,
    readonly size: number
  ) {
    const width = size * CASCADES.length
    const { table, slopes: held } = prepared('waves', [wind, seed, size], () => sea(wind, seed, size))
    this.table = table
    this.amplitudes = new THREE.DataTexture(
      this.table,
      width,
      size,
      THREE.RGBAFormat,
      THREE.FloatType
    )
    this.amplitudes.minFilter = this.amplitudes.magFilter = THREE.NearestFilter
    this.amplitudes.needsUpdate = true
    const strip = () =>
      new THREE.WebGLMultipleRenderTargets(width, size, 2, {
        type: THREE.HalfFloatType,
        depthBuffer: false,
        minFilter: THREE.NearestFilter,
        magFilter: THREE.NearestFilter,
      })
    this.ping = strip()
    this.pong = strip()
    for (let c = 0; c < CASCADES.length; c++) {
      const out = new THREE.WebGLMultipleRenderTargets(size, size, 2, {
        type: THREE.HalfFloatType,
        depthBuffer: false,
        generateMipmaps: true,
        minFilter: THREE.LinearMipmapLinearFilter,
        magFilter: THREE.LinearFilter,
        wrapS: THREE.RepeatWrapping,
        wrapT: THREE.RepeatWrapping,
      })
      for (const t of out.texture) {
        t.generateMipmaps = true
        t.minFilter = THREE.LinearMipmapLinearFilter
        t.magFilter = THREE.LinearFilter
        t.wrapS = t.wrapT = THREE.RepeatWrapping
        t.anisotropy = 2 // the sea's account of the slopes a pixel cannot show assumes this filter
      }
      this.outputs.push(out)
      this.displacement.push(out.texture[0])
      this.derivative.push(out.texture[1])
    }
    const material = (
      fragmentShader: string,
      uniforms: Record<string, THREE.IUniform>
    ) =>
      new THREE.ShaderMaterial({
        vertexShader: VERTEX,
        fragmentShader,
        uniforms,
        glslVersion: THREE.GLSL3,
        depthTest: false,
        depthWrite: false,
      })
    this.evolve = material(EVOLVE(size), {
      u_amplitudes: { value: this.amplitudes },
      u_time: { value: 0 },
      u_choppy: { value: CHOPPY },
      u_lengths: {
        value: new THREE.Vector4(...CASCADES),
      },
    })
    this.fft = material(FFT(size), {
      u_first: { value: null },
      u_second: { value: null },
      u_stage: { value: 0 },
      u_axis: { value: 0 },
    })
    this.finish = material(FINISH(size), {
      u_first: { value: null },
      u_second: { value: null },
      u_cascade: { value: 0 },
    })
    const squeeze =
      CHOPPY * Math.sqrt(held[0] + (size > 128 ? 0.55 : 0.5) * held[1]) // what the reads' smoothing leaves of the two cascades, set so that each grid's cover is the same
    this.foams = [0, 1].map(
      () =>
        new THREE.WebGLRenderTarget(FOAM_SIZE, FOAM_SIZE, {
          type: THREE.HalfFloatType,
          depthBuffer: false,
          generateMipmaps: true,
          minFilter: THREE.LinearMipmapLinearFilter,
          magFilter: THREE.LinearFilter,
          wrapS: THREE.RepeatWrapping,
          wrapT: THREE.RepeatWrapping,
          anisotropy: 2,
        })
    )
    this.foaming = material(FOAM, {
      u_was: { value: null },
      u_displacement0: { value: this.displacement[0] },
      u_displacement1: { value: this.displacement[1] },
      u_derivative0: { value: this.derivative[0] },
      u_derivative1: { value: this.derivative[1] },
      u_step: { value: 0 },
      u_life: { value: LIFE },
      u_repeat: { value: CASCADES[0] / CASCADES[1] },
      u_level: { value: Math.log2(size / SMOOTH) },
      u_break: { value: 1 - squeeze * quantile(BREAKING(wind.speed)) },
      u_soft: { value: squeeze * 0.9 },
    })
    this.quad.frustumCulled = false
    this.room.add(this.quad)
  }

  private pass(
    renderer: THREE.WebGLRenderer,
    material: THREE.ShaderMaterial,
    target: THREE.WebGLRenderTarget | THREE.WebGLMultipleRenderTargets
  ) {
    this.quad.material = material
    renderer.setRenderTarget(target)
    renderer.render(this.room, this.camera)
  }

  // The foam as last laid, over the first cascade's tile.
  get breakers(): THREE.Texture {
    return this.foams[0].texture
  }

  // The water at a place of the chart, for what floats there.
  floating(x: number, z: number, reach: number): (time: number) => Water {
    return floating(this.table, this.size, x, z, reach)
  }

  dispose() {
    for (const target of [this.ping, this.pong, ...this.outputs, ...this.foams])
      target.dispose()
    for (const material of [this.evolve, this.fft, this.finish, this.foaming])
      material.dispose()
    this.amplitudes.dispose()
    this.quad.geometry.dispose()
  }

  // The sea at time t, s, into the cascades' textures.
  update(renderer: THREE.WebGLRenderer, time: number) {
    if (time === this.last) return
    if (this.last === null)
      for (let k = 0; k < STEPS; k++)
        this.step(renderer, time - RUN * (1 - k / STEPS), k === 0) // the foam a first sea already has
    this.step(renderer, time, false)
  }

  private step(renderer: THREE.WebGLRenderer, time: number, first: boolean) {
    const passed =
      first || this.last === null ? 1e3 : Math.abs(time - this.last)
    this.last = time
    const was = renderer.getRenderTarget(),
      clear = renderer.autoClear
    renderer.autoClear = false // every pass writes every texel of its target: a clear first is bandwidth for nothing
    this.evolve.uniforms.u_time.value = ((time % REPEAT) + REPEAT) % REPEAT
    this.pass(renderer, this.evolve, this.ping)
    let from = this.ping,
      to = this.pong
    const stages = Math.log2(this.size)
    for (let axis = 0; axis < 2; axis++)
      for (let stage = 0; stage < stages; stage++) {
        this.fft.uniforms.u_first.value = from.texture[0]
        this.fft.uniforms.u_second.value = from.texture[1]
        this.fft.uniforms.u_stage.value = stage
        this.fft.uniforms.u_axis.value = axis
        this.pass(renderer, this.fft, to)
        ;[from, to] = [to, from]
      }
    this.finish.uniforms.u_first.value = from.texture[0]
    this.finish.uniforms.u_second.value = from.texture[1]
    for (let c = 0; c < CASCADES.length; c++) {
      this.finish.uniforms.u_cascade.value = c
      this.pass(renderer, this.finish, this.outputs[c])
    }
    this.foaming.uniforms.u_was.value = this.foams[0].texture
    this.foaming.uniforms.u_step.value = Math.min(passed, 1e3)
    this.pass(renderer, this.foaming, this.foams[1])
    this.foams.reverse()
    renderer.setRenderTarget(was)
    renderer.autoClear = clear
  }
}
