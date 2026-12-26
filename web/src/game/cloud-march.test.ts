// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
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
const glsl = (expression: string) => new Function('t', 'ign', 'clamp', 'max', `return ${expression}`) as (t: number, ign: number, c: typeof clamp, m: typeof Math.max) => number

const stride = source.match(/float dt=(clamp\(t\*[\d.]+,[\d.]+,[\d.]+\));/)
const first = source.match(/if\(i==0\) dt\*=(max\(ign,[\d.]+\));/)
const steps = source.match(/for\(int i=0;i<\(was\?(\d+):\d+\);i\+\+\)\{ if\(t>t1\|\|tr<0\.03\) break;/) // the old clouds' steps, the fewer
const far = source.match(/float cfar=([\d.]+);/)

// The stride boundaries of one ray entering the cloud slab at t0, for one frame's jitter.
function boundaries(t0: number, ign: number): number[] {
  const length = glsl(stride![1]), fraction = first ? glsl(first[1]) : () => 1
  const out: number[] = []
  let t = t0
  for (let i = 0; i < Number(steps![1]); i++) {
    let dt = length(t, ign, clamp, Math.max)
    if (i === 0) dt *= fraction(t, ign, clamp, Math.max)
    t += dt
    out.push(t)
  }
  return out
}

const JITTER = Array.from({ length: 10 }, (_, i) => 0.05 + i * 0.1) // the per-frame rotation sweeps ign across [0,1)

describe('the cloud march stride schedule', () => {
  it('is found in the shader', () => {
    expect(stride, 'stride expression').not.toBeNull()
    expect(steps, 'step loop').not.toBeNull()
    expect(far, 'far cutoff').not.toBeNull()
  })

  it('moves every stride boundary across its stride as the jitter rotates', () => {
    for (const t0 of [0, 2500, 12000]) {   // inside the slab, a cloud base above the jet, a distant tower
      const frames = JITTER.map((ign) => boundaries(t0, ign))
      for (const k of [3, 15, 40]) {
        const at = frames.map((b) => b[k])
        const local = glsl(stride![1])(Math.min(...at), 0.5, clamp, Math.max)
        expect((Math.max(...at) - Math.min(...at)) / local, `boundary ${k} from ${t0} m`).toBeGreaterThan(0.8)
      }
    }
  })

  it('still reaches the far cutoff from inside the slab at every jitter', () => {
    for (const ign of JITTER) {
      const b = boundaries(0, ign)
      expect(b[b.length - 1], `ign ${ign}`).toBeGreaterThan(Number(far![1]))
    }
  })
})

describe('the short steps by a cloud', () => {
  const total = source.match(/for\(int i=0;i<\(was\?\d+:(\d+)\);i\+\+\)/)
  const spare = source.match(/bool spare=crisp&&float\((\d+)-i\)>long_steps\(t,t1\); if\(spare&&fine>0\.0\) dt=(clamp\(t\*[\d.]+,[\d.]+,dt\*[\d.]+\))/)
  const crisp = source.match(/if\(crisp\) dt=(clamp\(t\*[\d.]+,[\d.]+,[\d.]+\));/)
  const long = source.match(/float long_steps\(float t, float end\)\{ return ([^;]+); \}/)

  // How far one ray gets when it meets a cloud at every step, the most it can spend: taken again wherever a long
  // step finds one, and short from there on, while there are steps to spare.
  function reached(t0: number, end: number): number {
    const length = glsl(crisp![1]), short = new Function('t', 'dt', 'clamp', `return ${spare![2]}`) as (t: number, dt: number, c: typeof clamp) => number
    const left = new Function('t', 'end', 'clamp', 'max', 'log', `return ${long![1]}`) as (t: number, end: number, c: typeof clamp, m: typeof Math.max, l: typeof Math.log) => number
    let t = t0, fine = false
    for (let i = 0; i < Number(total![1]) && t <= end; i++) {
      const free = Number(spare![1]) - i > left(t, end, clamp, Math.max, Math.log)
      let dt = length(t, 0.5, clamp, Math.max)
      if (free && fine) dt = short(t, dt, clamp)
      if (i === 0) dt *= 0.05
      if (free && !fine) { fine = true; continue }
      t += dt
      if (i % 4 === 3) fine = false // out of the cloud and into the next
    }
    return t
  }

  it('leave enough to reach what lies behind it', () => {
    expect(total && spare && crisp && long, 'the steps, the spare ones and the long ones left').toBeTruthy()
    for (const t0 of [0, 300, 1048, 2500, 12000, 40000]) for (const end of [5000, 30000, Number(far![1])]) if (end > t0) expect(reached(t0, end), `from ${t0} m to ${end} m`).toBeGreaterThanOrEqual(end)
  })
})

describe('the history a cloud pixel keeps', () => {
  // The accumulation's own line for its opacity, run on numbers: the history left of `hist` where the marches about it answer `cur`, all alike.
  const line = /if\(!alone\)\{ vec4 (off=[^;]*;) (hist=cur\+[^;]*;) \}/.exec(source)!
  const kept = (hist: number, cur: number, close: number, met = 1) =>
    new Function('hist', 'cur', 'close', 'met', `const smoothstep=(a,b,x)=>{ const t=Math.min(Math.max((x-a)/(b-a),0),1); return t*t*(3-2*t); }, mix=(a,b,t)=>a+(b-a)*t, max=Math.max, abs=Math.abs, sqrt=Math.sqrt, vec4=(x)=>x, mn=cur, mx=cur;
      const ${line[1].replace(/hist\.a/g, 'hist')} ${line[2]} return hist`)(hist, cur, close, met) as number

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
    expect(source).toMatch(/if\(met<=0\.0&&!alone\)\{[^\n]*\n[^\n]*met\+=1\.0; inverse\+=1\.0\/\(reach\*100000\.0\);/)
  })
  it('is looked for at one distance, that of the cloud the marches about the pixel met', () => {
    expect(source).toContain('if(reach.r>0.0){ close=min(close,reach.r*100000.0); float k=agree*exp(-0.6*dot(off,off))*(reach.g+0.001); met+=k; inverse+=k/(reach.r*100000.0); }')
    expect(source).toContain('float t=met>0.0?met/inverse:30000.0;')
  })
})

describe('the pixels each frame marches', () => {
  // cloud_cell run for a view of w by h, giving the view pixel each of the march's own pixels stands for.
  const text = [/^const CLOUD_STRIDE=[^\n]*/m, /^function cloud_cell\(frame\)\{[\s\S]*?\}\n(?=function)/m].map((r) => r.exec(source)![0]).join('\n')
  function marched(frame: number, w: number, h: number) {
    const held = (n: number) => ({ value: { at: new Array<number>(n).fill(0), set(...v: number[]) { this.at = v } } })
    const march = { uJitter: { value: 0 }, uAt: held(4) }, history = { uCell: held(3) }
    const size = { width: Math.ceil(w / 2), height: Math.ceil(h / 2) }
    new Function('rt', 'rt_march', 'cloud_mat', 'acc_mat', 'frame', `${text}\ncloud_cell(frame)`)({ width: w, height: h }, size, { uniforms: march }, { uniforms: history }, frame)
    const [sx, sy, ox, oy] = march.uAt.value.at, [x, y, side] = history.uCell.value.at
    const pixels: number[][] = []
    for (let j = 0; j < size.height; j++) for (let i = 0; i < size.width; i++) {
      const at = [(((i + 0.5) / size.width) * sx + ox) * w, (((j + 0.5) / size.height) * sy + oy) * h]
      expect(at[0], 'the pixel the history takes it for').toBeCloseTo(i * side + x + 0.5, 6)
      expect(at[1]).toBeCloseTo(j * side + y + 0.5, 6)
      if (at[0] < w && at[1] < h) pixels.push(at.map((v) => Math.floor(v)))
    }
    return pixels
  }

  it('are every pixel of the view once in four frames, at an odd size too', () => {
    for (const [w, h] of [[8, 6], [7, 5]]) for (const start of [1, 6]) {
      const seen = [0, 1, 2, 3].flatMap((k) => marched(start + k, w, h)).map(([x, y]) => y * w + x)
      expect(seen.sort((a, b) => a - b)).toEqual(Array.from({ length: w * h }, (_, i) => i))
    }
  })
})
