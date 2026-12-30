// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { WebGLProperties } from 'three/src/renderers/webgl/WebGLProperties.js'
import { WebGLTextures } from 'three/src/renderers/webgl/WebGLTextures.js'
import { describe, expect, it } from 'vitest'

// The cloud raymarch's stride schedule, taken from the shader source in
// engine.ts (WebGL at module scope, so it is read as text) and stepped here.
// Opacity accumulates stride by stride, so the stride boundaries are where the
// march quantises a cloud. If they sit at the same distances every frame, the
// temporal accumulation averages the jittered samples inside each stride but
// never the boundaries themselves, and on a cloud base seen edge-on those
// fixed shells show as horizontal stripes.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')

const clamp = (v: number, a: number, b: number) => Math.min(Math.max(v, a), b)
const mix = (a: number, b: number, t: number) => a + (b - a) * t
const smoothstep = (a: number, b: number, x: number) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t) }
const glsl = (expression: string) => new Function('t', 'jitter', 'clamp', 'max', `return ${expression}`) as (t: number, jitter: number, c: typeof clamp, m: typeof Math.max) => number

const stride = source.match(/float dt=(clamp\(t\*[\d.]+,[\d.]+,[\d.]+\));/)
const first = source.match(/if\(fresh\)\{ dt\*=(max\(jitter,[\d.]+\)); fresh=false; \}/)
const steps = source.match(/for\(int i=0;i<(\d+);i\+\+\)\{ if\(t>t1\|\|tr<0\.03\) break;/)
const far = source.match(/float cfar=([\d.]+);/)

// The stride boundaries of one ray entering the cloud slab at t0, for one frame's jitter.
function boundaries(t0: number, jitter: number): number[] {
  const length = glsl(stride![1]), fraction = first ? glsl(first[1]) : () => 1
  const out: number[] = []
  let t = t0
  for (let i = 0; i < Number(steps![1]); i++) {
    let dt = length(t, jitter, clamp, Math.max)
    if (i === 0) dt *= fraction(t, jitter, clamp, Math.max)
    t += dt
    out.push(t)
  }
  return out
}

const JITTER = Array.from({ length: 10 }, (_, i) => 0.05 + i * 0.1) // the per-frame rotation sweeps jitter across [0,1)

describe('the cloud march stride schedule', () => {
  it('is found in the shader', () => {
    expect(stride, 'stride expression').not.toBeNull()
    expect(steps, 'step loop').not.toBeNull()
    expect(far, 'far cutoff').not.toBeNull()
  })

  it('moves every stride boundary across its stride as the jitter rotates', () => {
    for (const t0 of [0, 2500, 12000]) {   // inside the slab, a cloud base above the jet, a distant tower
      const frames = JITTER.map((jitter) => boundaries(t0, jitter))
      for (const k of [3, 15, 40]) {
        const at = frames.map((b) => b[k])
        const local = glsl(stride![1])(Math.min(...at), 0.5, clamp, Math.max)
        expect((Math.max(...at) - Math.min(...at)) / local, `boundary ${k} from ${t0} m`).toBeGreaterThan(0.8)
      }
    }
  })

  it('still reaches the far cutoff from inside the slab at every jitter', () => {
    for (const jitter of JITTER) {
      const b = boundaries(0, jitter)
      expect(b[b.length - 1], `jitter ${jitter}`).toBeGreaterThan(Number(far![1]))
    }
  })
})

describe('the short steps by a cloud', () => {
  const spare = source.match(/bool spare=crisp&&float\((\d+)-i\)>long_steps\(t,t1\); if\(spare&&fine>0\.0\) dt=(clamp\(t\*[\d.]+,mix\([\d.]+,[\d.]+,smoothstep\([\d.]+,[\d.]+,t\)\),dt\*[\d.]+\))/)
  const crisp = source.match(/if\(crisp\) dt=(clamp\(t\*[\d.]+,[\d.]+,[\d.]+\));/)
  const long = source.match(/float long_steps\(float t, float end\)\{ return ([^;]+); \}/)

  // How far one ray gets when it meets a cloud at every step, the most it can spend: taken again wherever a long
  // step finds one, and short from there on, while there are steps to spare.
  function reached(t0: number, end: number): number {
    const length = glsl(crisp![1]), short = new Function('t', 'dt', 'clamp', 'mix', 'smoothstep', `return ${spare![2]}`) as (t: number, dt: number, c: typeof clamp, m: typeof mix, s: typeof smoothstep) => number
    const left = new Function('t', 'end', 'clamp', 'max', 'log', `return ${long![1]}`) as (t: number, end: number, c: typeof clamp, m: typeof Math.max, l: typeof Math.log) => number
    let t = t0, fine = false
    for (let i = 0; i < Number(steps![1]) && t <= end; i++) {
      const free = Number(spare![1]) - i > left(t, end, clamp, Math.max, Math.log)
      let dt = length(t, 0.5, clamp, Math.max)
      if (free && fine) dt = short(t, dt, clamp, mix, smoothstep)
      if (i === 0) dt *= 0.05
      if (free && !fine) { fine = true; continue }
      t += dt
      if (i % 4 === 3) fine = false // out of the cloud and into the next
    }
    return t
  }

  it('leave enough to reach what lies behind it', () => {
    expect(steps && spare && crisp && long, 'the steps, the spare ones and the long ones left').toBeTruthy()
    for (const t0 of [0, 300, 1048, 2500, 12000, 40000]) for (const end of [5000, 30000, Number(far![1])]) if (end > t0) expect(reached(t0, end), `from ${t0} m to ${end} m`).toBeGreaterThanOrEqual(end)
  })
})

describe("a flight link's cloud type", () => {
  it('is flown where there is one, and cumulus where there is not', () => {
    const line = /const cloudq=devq\.get\("clouds"\);[^\n]*?;(?= )/.exec(source)![0]
    const types = Object.fromEntries([...source.match(/\nconst CLOUDS=\{[^]*?\n\};/)![0].matchAll(/^\t(\w+): *\{/gm)].map((m) => [m[1], {}]))
    const flown = (link: string) => new Function('devq', 'cfg', 'CLOUDS', `${line} return cfg.clouds`)(new URLSearchParams(link), { clouds: 'high_stratus' }, types)
    expect(['clouds=none', 'clouds=low_stratus', 'clouds=clear', 'clouds=', ''].map(flown)).toEqual(['none', 'low_stratus', 'cumulus', 'cumulus', 'high_stratus'])
  })
})

describe('the history a cloud pixel keeps', () => {
  // The accumulation's own line for its opacity, run on numbers: the history left of `hist` where the marches about it answer `cur`, all alike.
  const line = /if\(!alone\)\{ vec4 (off=[^;]*;) (hist=cur\+[^;]*;) \}/.exec(source)!
  const kept = (hist: number, cur: number, close: number, met = 1, lost = 0) =>
    new Function('hist', 'cur', 'close', 'met', 'lost', `const smoothstep=(a,b,x)=>{ const t=Math.min(Math.max((x-a)/(b-a),0),1); return t*t*(3-2*t); }, mix=(a,b,t)=>a+(b-a)*t, max=Math.max, abs=Math.abs, sqrt=Math.sqrt, vec4=(x)=>x, mn=cur, mx=cur;
      const ${line[1].replace(/hist\.a/g, 'hist')} ${line[2]} return hist`)(hist, cur, close, met, lost) as number

  it('outlasts a frame whose marches all miss a thin wisp far off', () => {
    for (const opacity of [0.1, 0.3, 0.5]) expect((1 - kept(1 - opacity, 1, 4000)) / opacity, `${opacity}`).toBeGreaterThan(0.6)
  })
  it('goes at once where solid cloud has cleared or cloud has come before clear sky', () => {
    expect(1 - kept(0, 1, 4000)).toBeLessThan(0.02)
    expect(kept(1, 0, 4000)).toBeLessThan(0.02)
  })
  it('goes at once too where no march about the pixel meets cloud, or only near cloud: a cloud that has moved on leaves no copies', () => {
    for (const opacity of [0.1, 0.3, 0.5]) {
      expect(1 - kept(1 - opacity, 1, 1e9, 0), `${opacity}`).toBeLessThan(0.02)
      expect(1 - kept(1 - opacity, 1, 700), `${opacity}`).toBeLessThan(0.02)
    }
    expect(source).toMatch(/if\(met<=0\.0&&!alone\)\{[^\n]*\n[^\n]*\n[^\n]*met\+=1\.0; inverse\+=1\.0\/\(reach\*100000\.0\);/)
  })
  it('is dropped, thin cloud or not, where fog about the eye has just cleared, for its picture is the fog and not the cloud beyond', () => {
    for (const opacity of [0.1, 0.3, 0.5]) expect(1 - kept(1 - opacity, 1, 4000, 1, 1), `${opacity}`).toBeLessThan(0.02)
    const text = /, lost=(smoothstep\([^=]*\)), t=mix/.exec(source)![1], lost = (fog: number, left: number) => new Function('smoothstep', 'max', 'fog', 'left', `return ${text}`)(smoothstep, Math.max, fog, left) as number
    const solid = (distance: number) => 100 / Math.max(distance, 120)   // what the march answers for thick cloud at a distance (amove)
    expect([lost(solid(50), solid(4000)), lost(solid(50), solid(100)), lost(solid(4000), solid(4000))], 'cleared, still in it, never in it').toEqual([1, 0, 0])
    expect(lost(solid(50), solid(400)), 'on to cloud close by').toBe(1)
    expect(lost(0.05 * solid(50), 0), 'a thin wisp come and gone').toBeLessThan(0.05)
    expect(source).toMatch(/size_rt\(\); march_turn\(\);/)
  })
  it('is none where a jet close by hid the cloud a frame ago, or hides it now: it leaves no outline in the cloud behind it', () => {
    const text = /bool other\(float was,float here,float t\)\{ float nearer=min\(was,here\); return ([^;]*); \}/.exec(source)![1]
    const other = (was: number, here: number, cloud: number) => new Function('min', 'max', 'was', 'here', 't', 'nearer', `return ${text}`)(Math.min, Math.max, was, here, cloud, Math.min(was, here)) as boolean
    expect([other(22, 9000, 4000), other(22, 130000, 4000)], 'the jet gone from before it').toEqual([true, true])
    expect([other(9000, 22, 30000), other(130000, 22, 30000)], 'the jet come before it').toEqual([true, true])
    expect([other(22, 23, 30000), other(9000, 9100, 4000), other(20000, 130000, 30000)], 'the same jet, the same sea, the horizon').toEqual([false, false, false])
    expect(other(22, 9000, 10), 'cloud between the eye and the jet').toBe(false)
    expect(source).toContain('if(whole<0.05) w=0.0; else if(whole<0.999) hist=kept/whole;')
    expect(source).toMatch(/const past=rt_past; rt_past=rt; rt=past; acc_mat\.uniforms\.tPast\.value=rt_past\.depthTexture; acc_mat\.uniforms\.uPast\.value=past_drawn\?1:0; past_drawn=true;/)
    expect(source).toMatch(/t\.depthTexture\.needsUpdate=true; \} past_drawn=false;/)
  })
  it('is looked for at one distance, that of the cloud the marches about the pixel met', () => {
    expect(source).toContain('if(reach.r>0.0){ close=min(close,100.0/max(reach.b,1.0e-4)); float k=agree*exp(-0.6*dot(off,off))*(reach.g+0.001); met+=k; inverse+=k*reach.a*0.01; }')
    expect(source).toContain('float t=met>0.0?met/max(inverse,met*1.0e-5):30000.0;')
  })
})

describe('the depth pictures the clouds are marched against', () => {
  // Each frame's depth picture is read by the next, so one may be read before
  // it is drawn at a new size: laid at its old one then, the card refused it,
  // and every other frame had no clouds.
  it('both take the frame\'s size as soon as it changes', () => {
    const body = /\nfunction size_rt\(\)\{[\s\S]*?\n(?=const fs_scene)/.exec(source)![0]
    const size = new Function('THREE', `let _buf={ x:640, y:360 }, side=2, cloud_stride=2, rt=null, rt_past=null, rt_march=null, rt_was=null, past_drawn=true; const rt_hist=[null,null], cloud_side=()=>side, frame_size=()=>{}, hist_resize=()=>{};
      ${body}
      return (x,y,cells=2)=>{ _buf={ x, y }; side=cells; size_rt(); return cells===2?[rt,rt_past].map(t=>[t.width,t.height,t.depthTexture.image.width,t.depthTexture.image.height]):[rt_march,rt_was].map(t=>[t.width,t.height]); };`)(THREE)
    expect(size(640, 360)).toEqual([[640, 360, 640, 360], [640, 360, 640, 360]])
    expect(size(800, 450)).toEqual([[800, 450, 800, 450], [800, 450, 800, 450]])
    expect(size(800, 450, 3)).toEqual([[267, 150], [267, 150]]) // the marches too, where only the cells change, by the Effects setting
  })
  // three itself keeps the card's pictures here, over a card that notes how large each was made.
  it('are made again at every size, however few frames came between two', () => {
    type Picture = { size?: number[] }
    let bound: Picture = {}
    const gl = new Proxy({}, { get: (_, name) => (/^create/.test(String(name)) ? () => ({}) : /^[A-Z]/.test(String(name)) ? String(name) : () => {}) })
    const state = { activeTexture() {}, bindTexture: (_: unknown, t: Picture) => { bound = t ?? {} }, unbindTexture() {}, bindFramebuffer() {}, texStorage2D: (...a: number[]) => { bound.size = a.slice(3) }, texImage2D: (...a: number[]) => { bound.size = a.slice(3, 5) } }
    const properties = new (WebGLProperties as unknown as new () => { get(o: object): Record<string, Picture | undefined> })()
    const textures = new (WebGLTextures as unknown as new (...a: unknown[]) => { setupRenderTarget(t: object): void; setTexture2D(t: object, slot: number): void })(
      gl, { has: () => false, get: () => null }, state, properties, { isWebGL2: true, maxTextureSize: 16384, drawBuffers: true }, { convert: () => 1 }, { memory: { textures: 0 } })
    const lift = (name: string) => new RegExp(`\\nfunction ${name}\\(\\)\\{[\\s\\S]*?\\n(?=\\S)`).exec(source)![0]
    const { size, turn } = new Function('THREE', `let _buf={ x:640, y:360 }, cloud_stride=2, rt=null, rt_past=null, rt_march=null, rt_was=null, past_drawn=true; const rt_hist=[null,null], cloud_side=()=>2, frame_size=()=>{}, hist_resize=()=>{};
      const acc_mat={ uniforms:{ tWas:{}, tPast:{}, uPast:{} } };
      ${lift('size_rt')}${lift('march_turn')}
      return { size:(x,y)=>{ _buf={ x, y }; size_rt(); }, turn:()=>{ march_turn(); return { rt, past:acc_mat.uniforms.tPast.value }; } };`)(THREE) as { size: (x: number, y: number) => void; turn: () => { rt: THREE.WebGLRenderTarget; past: THREE.Texture } }
    const frame = () => {
      const { rt, past } = turn()
      if (!properties.get(rt).__webglFramebuffer) textures.setupRenderTarget(rt)
      textures.setTexture2D(past, 1) // read, whether or not it holds anything yet
      expect(properties.get(rt.depthTexture).__webglTexture!.size, 'the depth of the size of what is drawn').toEqual([rt.width, rt.height])
    }
    for (const [width, height, frames] of [[640, 360, 3], [800, 450, 1], [640, 360, 2], [576, 324, 1], [512, 288, 1], [576, 324, 4], [640, 360, 0], [800, 450, 3]]) {
      size(width, height)
      for (let k = 0; k < frames; k++) frame()
    }
  })
})

describe('the cloud about the eye', () => {
  const relief = /relief=(mix\(0\.78,[^;]*off\));/.exec(source)![1], off = /off=(smoothstep\([^;]*?\)), relief=/.exec(source)![1]
  const shade = (ts: number, carve: number, bulge: number) => new Function('smoothstep', 'mix', 'ts', 'carve', 'bulge', `const off=${off}; return ${relief}`)(smoothstep, mix, ts, carve, bulge) as number

  it('takes no light or shade from the hollows between the billows, which the same cloud shows from further off', () => {
    for (const ts of [0, 30, 80]) expect(shade(ts, 0.9, 0.2)).toBeCloseTo(shade(ts, 0.1, 0.8), 6)
    expect(shade(900, 0.1, 0.8) / shade(900, 0.9, 0.2)).toBeGreaterThan(3)
  })
  it('counts as near, however thin, where thick cloud stands behind it', () => {
    expect(source).toContain('anear+=tr*a/max(ts,1.0); amove+=tr*a/max(ts,120.0);')
    expect(source).toContain('oDepth=vec4(clamp(tmean/100000.0,0.0,1.0), clamp(aw,0.0,1.0), aw>1.0e-4?100.0*anear/aw:0.0, aw>1.0e-4?100.0*amove/aw:0.0);')
    const close = Number(/if\(\(close<(\d+)\.0\|\|gone<900\.0\)&&!alone\)/.exec(source)![1]), wisp = 0.3
    expect(1 / (wisp / 30 + (1 - wisp) / 2000), 'by the inverse of its distance').toBeLessThan(close / 2)
    expect(wisp * 30 + (1 - wisp) * 2000, 'by its distance it would not').toBeGreaterThan(close)
  })
})

describe('the cloud map', () => {
  // hop's own lines, run on numbers: what it says of a height q along a level way, with a wide block `room` blocks from the nearest cloud.
  const body = /vec2 hop\(vec3 q, vec3 way\)\{([\s\S]*?)\n\t\t\/\//.exec(source)![1]
  it('is not asked about what lies beyond it, which the march works out for itself', () => {
    expect(body).toMatch(/if\(max\(off\.x,off\.y\)>=uWide\.z\) return vec2\(1\.0,/)
    expect(body, 'nor the close blocks past their own reach').toMatch(/if\(max\(off\.x,off\.y\)<uClose\.z\)\{/)
  })

  // cloud_map_frame run frame by frame, its passes counted in place of being drawn.
  const lift = (name: string) => new RegExp(`^function ${name}\\([^\\n]*\\{[\\s\\S]*?\\}\\n(?=\\S|\\n)`, 'm').exec(source)![0]
  const vector = (...at: number[]) => ({ x: at[0], y: at[1] ?? 0, z: at[2] ?? 0, set(x: number, y: number, z = 0) { this.x = x; this.y = y; this.z = z }, toArray() { return [this.x, this.y, this.z] } })
  function map() {
    const number = (value: number) => ({ value }), pass = { scene: {}, uniforms: { uCentre: { value: vector(0) }, uBlock: { value: { set() {} } }, uAlong: { value: { set() {} } }, tFrom: number(0) } }
    const u = { uBase: number(600), uTop: number(2400), uHigh: number(5000), uCoverage: number(0.42), uDensity: number(1), uDark: number(0.45), uTime: number(4000), uGate: { value: vector(0.22, 0.5) }, uDownwind: { value: vector(-1, 0) }, uClear: { value: vector(8360, 9330) }, uMerge: { value: vector(0, 0) },
      uChart: { value: { x: 0, y: 0 } }, uDrift: { value: { x: 0, y: 0 } }, uClose: { value: vector(0, 0, 0) }, uWide: { value: vector(0, 0, 0) }, uLight: { value: vector(0, 0, 0) }, tClose: number(0), tWide: number(0), tLight: number(0) }
    const camera = { position: { x: 5000, y: 1500, z: -7000 } }, sun = vector(0, 0.87, 0.5), drawn = { passes: 0 }
    const targets = (n: number) => Array.from({ length: n }, () => ({ texture: {} }))
    const volumes = [{ across: 128, up: 128, layers: 40, stages: 4, texture: 'tClose', box: 'uClose', points: [4, 4], targets: targets(3) }, { across: 800, up: 256, layers: 20, stages: 4, texture: 'tWide', box: 'uWide', points: [4, 2], targets: targets(3) }, { across: 64, up: 64, layers: 80, stages: 1, texture: 'tLight', box: 'uLight', points: null, targets: targets(2) }].map((v) => ({ ...v, step: 0, x: 0, z: 0, begun: 0, laid: 0 }))
    const frame = new Function('cloud_field_uniforms', 'camera', 'sun_dir', 'cloud_map', 'renderer', 'cloud_find', 'cloud_room', 'cloud_shade', 'fs_cam', 'CLOUD_ROOM', `let cloud_map_from=null; const cloud_map_last={ time:0, x:0, z:0 };\n${lift('cloud_lay')}\n${lift('cloud_map_forget')}\n${lift('cloud_map_frame')}\nreturn cloud_map_frame`)(
      u, camera, sun, volumes, { getRenderTarget: () => null, setRenderTarget() {}, render: () => { drawn.passes++ } }, pass, pass, pass, null, 7) as () => void
    const reach = () => [u.uClose, u.uWide, u.uLight].map((box) => box.value.z)
    return { u, camera, sun, drawn, frame, reach }
  }

  it('is laid within twenty frames of the weather being set, about the eye, and then kept up a layer of each volume a frame', () => {
    const { u, camera, drawn, frame, reach } = map()
    frame()
    expect(reach(), 'nothing to go by yet').toEqual([0, 0, 0])
    for (let k = 1; k < 20; k++) frame()
    expect(Math.min(...reach())).toBeGreaterThan(7000)
    expect(u.uWide.value.z, 'as far as cumulus is drawn').toBeGreaterThan(Number(far![1]))
    for (const [box, across] of [[u.uClose, 128], [u.uWide, 800], [u.uLight, 64]] as const) expect(Math.max(Math.abs(box.value.x - camera.position.x), Math.abs(box.value.y - camera.position.z))).toBeLessThanOrEqual(across / 2)
    const before = drawn.passes
    for (let k = 0; k < 60; k++) { u.uTime.value += 1 / 60; frame() }
    expect(drawn.passes - before).toBe(180)
  })

  it('is dropped at once when what the clouds are made from changes, and not as the chart settles', () => {
    const changes: [string, (m: ReturnType<typeof map>) => void, boolean][] = [
      ['the cover', (m) => { m.u.uCoverage.value = 0.5 }, true], ['the wind', (m) => { m.u.uDownwind.value.y = 0.1 }, true], ['the sun', (m) => { m.sun.y = 0.5 }, true], ['the clock put back', (m) => { m.u.uTime.value = 0 }, true],
      ['a new frame of reference', (m) => { m.u.uClear.value.x += 20 }, false], ['a minute flown', (m) => { m.camera.position.x += 15000 }, false]]
    for (const [name, change, dropped] of changes) {
      const m = map(); for (let k = 0; k < 40; k++) m.frame()
      change(m); m.frame()
      expect(m.reach().every((v) => v === 0), name).toBe(dropped)
    }
  })

  it('keeps up with the eye at a few frames a second, and is about it again within thirty frames of a jump', () => {
    const { u, camera, frame, reach } = map(), off = () => [u.uClose, u.uWide, u.uLight].map((box) => Math.max(Math.abs(box.value.x - camera.position.x), Math.abs(box.value.y - camera.position.z)) / box.value.z)
    for (let k = 0; k < 20; k++) frame()
    for (let k = 0; k < 400; k++) { u.uTime.value += 1 / 6; camera.position.x += 600 / 6; frame(); expect(Math.max(...off()), `frame ${k}`).toBeLessThan(0.6) }
    camera.position.z += 40000
    for (let k = 0; k < 30; k++) frame()
    expect(Math.max(...off())).toBeLessThan(0.5)
    expect(Math.min(...reach())).toBeGreaterThan(0)
  })

  it('keeps up with compressed time, in which the clouds billow faster', () => {
    const { u, frame, reach } = map()
    for (let k = 0; k < 20; k++) frame()
    for (let k = 0; k < 600; k++) { u.uTime.value += 16 / 30; frame(); expect(Math.min(...reach()), `frame ${k}`).toBeGreaterThan(0) }
  })
})

describe('the pixels each frame marches', () => {
  // cloud_cell run for a view of w by h, giving the view pixel each of the march's own pixels stands for.
  const text = [/^const CLOUD_CELLS=[^\n]*/m, /^const CLOUD_LARGE=[^\n]*/m, /^function cloud_cell\(frame\)\{[\s\S]*?\}\n(?=function)/m].map((r) => r.exec(source)![0]).join('\n')
  function marched(frame: number, w: number, h: number, side: number) {
    const held = (n: number) => ({ value: { at: new Array<number>(n).fill(0), set(...v: number[]) { this.at = v } } })
    const march = { uJitter: { value: 0 }, uAt: held(4) }, history = { uCell: held(3) }
    const size = { width: Math.ceil(w / side), height: Math.ceil(h / side) }
    new Function('rt', 'rt_march', 'cloud_mat', 'acc_mat', 'frame', `${text}\ncloud_stride=${side}; cloud_cell(frame)`)({ width: w, height: h }, size, { uniforms: march }, { uniforms: history }, frame)
    const [sx, sy, ox, oy] = march.uAt.value.at, [x, y, told] = history.uCell.value.at
    expect(told, 'the cell the history is told of').toBe(side)
    const pixels: number[][] = []
    for (let j = 0; j < size.height; j++) for (let i = 0; i < size.width; i++) {
      const at = [(((i + 0.5) / size.width) * sx + ox) * w, (((j + 0.5) / size.height) * sy + oy) * h]
      expect(at[0], 'the pixel the history takes it for').toBeCloseTo(i * side + x + 0.5, 6)
      expect(at[1]).toBeCloseTo(j * side + y + 0.5, 6)
      if (at[0] < w && at[1] < h) pixels.push(at.map((v) => Math.floor(v)))
    }
    return pixels
  }

  it('are every pixel of the view once in as many frames as a cell has, at an odd size too', () => {
    for (const side of [2, 3, 4]) for (const [w, h] of [[8, 6], [7, 5]]) for (const start of [1, 6]) {
      const seen = Array.from({ length: side * side }, (_, k) => k).flatMap((k) => marched(start + k, w, h, side)).map(([x, y]) => y * w + x)
      expect(seen.sort((a, b) => a - b)).toEqual(Array.from({ length: w * h }, (_, i) => i))
    }
  })

  it('are fewer in a large picture, and under the two lower Effects settings', () => {
    const side = (w: number, h: number, quality?: number) => new Function('cfg', `${/^const CLOUD_LARGE=[^\n]*/m.exec(source)![0]}\nreturn cloud_side(${w},${h})`)({ effects_quality: quality }) as number
    expect([0, 1, 2, 3, undefined].map((q) => side(3840, 1882, q))).toEqual([4, 4, 3, 3, 3])
    expect([0, 1, 2, 3, undefined].map((q) => side(1920, 1080, q))).toEqual([3, 3, 2, 2, 2])
  })
})
