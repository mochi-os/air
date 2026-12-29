// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { Billows } from './billow'
import { type Mark, Trail } from './trail'

const WORDS = 16
const mark = (x: number, extra: Partial<Mark> = {}): Mark => ({ middle: { x, y: 9500, z: 0 }, half: { x: 0, y: 0, z: 0.5 }, way: { x: 1, y: 0, z: 0 }, wind: { x: 0, y: 0, z: 8 }, port: 1, starboard: 1, life: 300, ...extra })
const words = (t: Trail) => (t.mesh.geometry.getAttribute('fromMiddle') as THREE.InterleavedBufferAttribute).data
// closes: a strip reads the mark before it, its own two and the one after
const closes = (w: ArrayLike<number>) => { const slot = (k: number) => Array.from(w).slice(k * WORDS, (k + 1) * WORDS); expect([slot(0), slot(9), slot(10)]).toEqual([slot(8), slot(1), slot(2)]) }
const contrail = (room = 2048) => new Trail('contrail', new THREE.Color(1, 1, 1), room, 0.15, 0.4)

// The shader's own rules, read as script: whether it draws nothing between two marks, and where along its life one starts to go.
const says = (t: Trail, name: string) => new RegExp(`${name}\\([^)]*\\)\\{ return (.*); \\}`).exec(t.material.vertexShader)![1]
const parted = (t: Trail) => { const one = t.mark(1), two = t.mark(); return new Function('gap', 'wait', 'uWait', `return ${says(t, 'parted').replace('length(two.xyz-one.xyz)', 'gap').replace('two.w-one.w', 'wait')}`)(Math.hypot(two.middle.x - one.middle.x, two.middle.y - one.middle.y, two.middle.z - one.middle.z), two.time - one.time, t.material.uniforms.uWait.value) as boolean }
const ragged = (t: Trail) => new Function('along', 'uSeed', `const { sin }=Math; return ${says(t, 'ragged')}`)(t.mark().along, t.material.uniforms.uSeed.value) as number

describe("a trail's marks", () => {
  it('has the newest follow the jet until its time is up, and stay where it then was', () => {
    const t = contrail()
    for (let k = 0; k <= 60; k++) t.lay(k / 60, mark(250 * (k / 60)))
    expect(t.marks).toBe(7) // one every 0.15 s
    expect(t.mark().middle.x).toBeCloseTo(250, 6) // the newest at the jet
    expect(t.mark(1).middle.x).toBeLessThan(250)
    expect(t.mark(1).middle.x).toBeGreaterThan(250 * (1 - 0.25))
    expect(t.mark(1).along - t.mark(2).along).toBeCloseTo(t.mark(1).middle.x - t.mark(2).middle.x, 6) // measured along the way flown
    expect(t.mesh.geometry.instanceCount).toBe(7)
    expect(t.end).toBeCloseTo(301, 6)
  })

  it('writes over the oldest once it is full, and keeps the last again before the first and the first two past the last, where the ring closes', () => {
    const t = contrail(8)
    for (let k = 0; k < 20; k++) t.lay(k * 0.16, mark(k * 40))
    expect(t.marks).toBe(8)
    const w = words(t).array
    closes(w)
    expect(Array.from({ length: 8 }, (_, k) => t.mark(k).middle.x)).toEqual([19, 18, 17, 16, 15, 14, 13, 12].map((k) => k * 40))
  })

  it('draws nothing across a jump, nor across a time it was not left', () => {
    const t = contrail()
    t.lay(0, mark(0)); t.lay(0.16, mark(40)); expect(parted(t)).toBe(false)
    t.lay(0.31, mark(5000)); expect(parted(t)).toBe(true) // the jet was placed
    t.lay(0.46, mark(5040)); expect(parted(t)).toBe(false)
    t.lay(3, mark(5300)); expect(parted(t)).toBe(true)
  })

  it('goes in patches: neighbours go together, and marks a kilometre apart do not', () => {
    const t = contrail(), starts: number[] = []
    for (let k = 0; k < 400; k++) { t.lay(k * 0.16, mark(k * 37.5)); starts.push(ragged(t)) }
    for (let k = 1; k < 400; k++) expect(Math.abs(starts[k] - starts[k - 1])).toBeLessThan(0.1)
    expect(Math.max(...starts) - Math.min(...starts)).toBeGreaterThan(0.7)
  })

  it('keeps how strong each of its sides is, and the shader reads the two apart', () => {
    const t = contrail()
    for (const [port, starboard] of [[0, 0], [1, 0], [0, 1], [1, 1], [0.5, 0.25], [0.999, 0.999], [0.0004, 1]]) {
      t.lay(0, mark(0, { port, starboard }))
      const word = words(t).array[WORDS + 15], [one, two] = /vec2\((.*),(fract.*)\); \}/.exec(t.material.vertexShader)!.slice(1)
      const read = new Function('both', `const { floor }=Math, fract=(x)=>x-floor(x); return [${one}, ${two}]`)(word) as number[]
      for (const [k, strength] of [port, starboard].entries()) { expect(Math.abs(read[k] - strength)).toBeLessThan(0.0006); expect([t.mark().port, t.mark().starboard][k]).toBeCloseTo(read[k], 9) }
    }
  })

  it("hangs a motor's smoke as long as the motor's own, whatever wind it drifts on, and ends where the motor did", () => {
    const t = new Trail('motor', new THREE.Color(1, 1, 1), 64, 0.04), left = { half: { x: 1, y: 0, z: 0 }, port: 0.4, starboard: 0, life: 12 }
    for (let k = 0; k <= 50; k++) t.lay(k * 0.041, mark(k * 24, left))
    expect(t.marks).toBe(51)
    expect(t.end).toBeGreaterThanOrEqual(2 + 12)
    t.lay(2.06, { ...t.mark(), middle: { x: 1206, y: 9500, z: 0 }, port: 0 })
    expect(t.mark().port).toBe(0)
  })

  // A ship's missile climbs from rest: its marks, a step apart, lay within centimetres of each other and the wind strung them out sideways.
  it('leaves the marks of a round just lit so far apart that the strips between them do not turn over each other', () => {
    const size = 2.6, wind = 13, now = 5, t = new Trail('motor', new THREE.Color(1, 1, 1), 64, 0.04, undefined, 0, 2 * size)
    for (let k = 0; k <= 60; k++) { t.lay(k / 60, mark(0, { middle: { x: 0, y: 75 * (k / 60) ** 2, z: 0 }, wind: { x: wind, y: 0, z: 0 }, life: 85 })); if (k === 0) t.begun = -Infinity }
    const stand = Array.from({ length: t.marks }, (_, k) => t.mark(t.marks - 1 - k)).map((m) => ({ x: m.middle.x + wind * (now - m.time), y: m.middle.y }))
    const runs = stand.slice(1).map((s, k) => ({ x: s.x - stand[k].x, y: s.y - stand[k].y })), half = 0.5 * size * 5
    expect(runs.length).toBeGreaterThan(8)
    for (const [k, run] of runs.slice(1, -1).entries()) { // the last still follows the round
      const turn = Math.atan2(run.y, run.x) - Math.atan2(runs[k].y, runs[k].x)
      expect(half * Math.abs(turn)).toBeLessThan(Math.min(Math.hypot(run.x, run.y), Math.hypot(runs[k].x, runs[k].y)))
    }
  })

  it('gives a round that has not moved yet a way, without which its first strip is not drawn', () => {
    const t = new Trail('motor', new THREE.Color(1, 1, 1), 8, 0.04)
    t.lay(0, { ...mark(0), way: { x: 0, y: 0, z: 0 } })
    expect(t.mark().way).toEqual({ x: 0, y: 1, z: 0 })
  })

  it('leaves a mark at least every third of a second, however slowly its round goes', () => {
    const t = new Trail('motor', new THREE.Color(1, 1, 1), 64, 0.04, undefined, 0, 5)
    for (let k = 0; k <= 120; k++) t.lay(k / 60, mark(k / 60))
    for (let k = 0; k < t.marks - 1; k++) expect(t.mark(k).time - t.mark(k + 1).time).toBeLessThan(0.34)
    expect(t.marks).toBeGreaterThan(5)
  })

  it('is carried whole into another frame, and cleared whole', () => {
    const t = contrail(8)
    for (let k = 0; k < 11; k++) t.lay(k * 0.16, mark(k * 40))
    t.carry((p) => { p.x += 4000 }, (p) => { const { x, z } = p; p.x = -z; p.z = x })
    expect(t.mark().middle).toEqual({ x: 4400, y: 9500, z: 0 })
    expect(t.mark(3).middle.x).toBe(4280)
    expect(t.mark().way).toEqual({ x: -0, y: 0, z: 1 })
    expect(t.mark().wind.x).toBe(-8)
    const w = words(t).array
    closes(w)
    t.clear()
    expect([t.marks, t.mesh.geometry.instanceCount, t.end]).toEqual([0, 0, -Infinity])
    t.lay(9, mark(0)); expect(t.marks).toBe(1)
  })

  it('sends the card what changed, and all of it once many changes have waited', () => {
    const t = contrail(), sent = () => words(t).updateRanges.map((r) => [r.start / WORDS, r.count / WORDS])
    t.lay(0, mark(0)); expect(sent()).toEqual([[1, 1], [2049, 1]])
    t.lay(0.15, mark(40)); expect(sent()).toEqual([[1, 1], [2049, 1], [2, 1], [2050, 1]])
    for (let k = 2; k < 500; k++) t.lay(k * 0.16, mark(k * 40)) // out of sight, never drawn
    expect(sent()).toEqual([[0, 2051]])
    words(t).clearUpdateRanges(); t.carry(() => {}, () => {}); t.lay(90, mark(9999))
    expect(sent()).toEqual([[0, 2051]]) // a whole one is not cut down to the mark after it
  })
})

// The shaders' own function, read as script.
function spread(kind: 'contrail' | 'line') {
  const text = new Trail(kind, new THREE.Color(), 2, 1).material.vertexShader
  const body = /void spread\([^)]*\)\{([\s\S]*?)\n\}/.exec(text)![1].replace(/\/\/[^\n]*/g, '').replace(/float /g, 'let ')
  return new Function('age', 'life', 'ragged', 'out_', `const { exp, min, max }=Math, clamp=(x,a,b)=>min(b,max(a,x)); let width, thick, sink, apart; ${body}; return { width, thick, sink, apart }`) as (age: number, life: number, ragged: number, out_: number) => { width: number; thick: number; sink: number; apart: number }
}

describe('how a mark looks at an age', () => {
  const contrail = spread('contrail'), line = spread('line')
  it('a contrail is clear air for the first 30-70 m, a metre wide at first and tens of metres old', () => {
    expect(contrail(0.14, 300, 0.5, 0.5).thick).toBe(0)
    expect(contrail(0.35, 300, 0.5, 0.5).thick).toBeGreaterThan(1)
    expect(contrail(0, 300, 0.5, 0.5).width).toBeCloseTo(1.2, 6)
    expect(contrail(10, 300, 0.5, 0.5).width).toBeGreaterThan(10)
    expect(contrail(200, 300, 0.5, 0.5).width).toBeLessThan(80)
    for (let age = 1; age < 300; age++) expect(contrail(age, 300, 0.5, 0.5).width).toBeGreaterThan(contrail(age - 1, 300, 0.5, 0.5).width)
  })

  it('it sinks in the wake for the first half minute and then holds, and is gone by its life, sooner in some patches', () => {
    expect(contrail(15, 300, 0.5, 0.5).sink).toBeGreaterThan(20)
    expect(contrail(290, 300, 0.5, 0.5).sink - contrail(90, 300, 0.5, 0.5).sink).toBeLessThan(0.2)
    expect(contrail(300, 300, 1, 0.5).thick).toBe(0)
    expect(contrail(200, 300, 0, 0.5).thick).toBeLessThan(contrail(200, 300, 1, 0.5).thick)
  })

  it("a fighter's two lines roll into one within a couple of spans, a tanker's far behind it", () => {
    expect(contrail(2, 300, 0.5, 0.5).apart).toBeLessThan(0.02)
    expect(contrail(2, 300, 0.5, 9.4).apart).toBeGreaterThan(0.8)
    expect(contrail(60, 300, 0.5, 9.4).apart).toBeLessThan(0.01)
  })

  it("a wingtip's line is thin, keeps its place on the wing and fades out over its life", () => {
    expect(line(0, 2, 0.5, 6).width).toBeLessThan(0.2)
    expect(line(2, 2, 0.5, 6).width).toBeLessThan(1.3)
    expect(line(1, 2, 0.5, 6).apart).toBe(1)
    for (let age = 0.05; age <= 2; age += 0.05) expect(line(age, 2, 0.5, 6).thick).toBeLessThan(line(age - 0.05, 2, 0.5, 6).thick)
    expect(line(2, 2, 0.5, 6).thick).toBe(0)
  })
})

describe('the strips', () => {
  it('read no more attributes than every card has: sixteen, with the three that three declares whether or not they are read', () => {
    for (const kind of ['contrail', 'line'] as const) {
      const t = new Trail(kind, new THREE.Color(), 2, 1), names = [...t.material.vertexShader.matchAll(/^attribute vec\d ([^;]*);/gm)].flatMap((m) => m[1].split(', '))
      expect(names.length + 3).toBeLessThanOrEqual(16)
      expect(names.filter((name) => !t.mesh.geometry.getAttribute(name))).toEqual([]) // each is there to read
      expect(Object.keys(t.mesh.geometry.attributes).filter((name) => name !== 'position' && !names.includes(name))).toEqual([])
    }
  })

  it("are drawn one side's and then the other's, so that neither lies in patches over the other, and write no depth", () => {
    const t = contrail(), g = t.mesh.geometry, corner = g.getAttribute('position'), index = g.getIndex()!
    expect(g.groups.map((p) => [p.start, p.count])).toEqual([[0, 6], [6, 6]])
    for (const [k, p] of g.groups.entries()) for (let i = p.start; i < p.start + p.count; i++) expect(corner.getX(index.getX(i))).toBe(k ? 1 : -1)
    expect([t.material.depthWrite, t.material.transparent, t.mesh.frustumCulled]).toEqual([false, true, false])
  })

  // The view begins 3 m off. A thin trail passing the eye has not faded there, and ended along a straight line.
  it('and every puff are drawn right up to the eye, before all that stands where the view begins', () => {
    const camera = new THREE.PerspectiveCamera(60, 2, 3, 130000)
    for (const material of [new Trail('thread', new THREE.Color(), 2, 1).material, new Billows(1).mesh.material]) {
      const rule = /gl_Position\.z=(max\(.*\));\n\s*#include <fog_vertex>/.exec(material.vertexShader)![1]
      const shown = (off: number) => { const p = new THREE.Vector4(0, 0, -off, 1).applyMatrix4(camera.projectionMatrix); return new Function('gl_Position', 'max', `return ${rule}`)(p, Math.max) / p.w as number }
      for (const off of [0.3, 1, 2.9]) expect(shown(off)).toBeCloseTo(-0.9999, 9)
      for (const off of [3.1, 50, 100000]) expect(shown(off)).toBeCloseTo(new THREE.Vector3(0, 0, -off).applyMatrix4(camera.projectionMatrix).z, 9)
      expect(shown(3.01)).toBeGreaterThan(shown(2.9))
    }
  })

  it('end just before the eye where they run on behind it, along themselves', () => {
    const slid = /slid=(.*?);/.exec(new Trail('thread', new THREE.Color(), 2, 1).material.vertexShader)![1]
    const share = new Function('ahead', 'beyond', `return ${slid}`) as (ahead: number, beyond: number) => number
    expect(-2 + share(-2, 4) * 6).toBeCloseTo(0.3, 9)
    expect([share(4, -2), share(4, 10), share(-8, -2)]).toEqual([0, 0, 0]) // before the eye already, or all behind it
  })

  it('go before they reach the eye where they are to be clear of it, and are whole further off', () => {
    const fade = /if\(uClear>0\.0\) share\*=(.*?);\n/.exec(new Trail('thread', new THREE.Color(), 2, 1).material.fragmentShader)![1]
    const share = new Function('uClear', 'far', `const smoothstep=(a,b,x)=>{ const t=Math.min(1,Math.max(0,(x-a)/(b-a))); return t*t*(3-2*t); }, length=(v)=>v, vNear=far; return ${fade}`) as (clear: number, far: number) => number
    expect([1, 4, 8, 50].map((far) => +share(8, far).toFixed(2))).toEqual([0, 0.32, 1, 1])
    expect(new Trail('thread', new THREE.Color(), 2, 1).material.uniforms.uClear.value).toBe(0)
    expect(new Trail('thread', new THREE.Color(), 2, 1, 0.5, 8).material.uniforms.uClear.value).toBe(8)
  })

  it('run on past the marks they meet at, each going as the next comes, so that together they are one smoke', () => {
    const shader = new Trail('thread', new THREE.Color(), 2, 1).material.fragmentShader
    const [start, end, ends, part] = [/vec2 ends=vec2\((.*?),(.*?)\), steep/, /\n\tends=(.*?);/, /float part=(.*?);/].flatMap((line) => line.exec(shader)!.slice(1))
    const step = (low: number, high: number, x: number) => THREE.MathUtils.smoothstep(x, low, high)
    // how round its ends are, the reach of one in pixels, and how much of each end's reach a pixel takes
    const share = (past: { x: number; y: number }, round = 1, pixels = 1, steep = { x: 1, y: 1 }) => {
      const vPart = { ...past, z: round, w: pixels }
      const run = (code: string, more: Record<string, unknown> = {}) => new Function('vPart', 'smoothstep', 'mix', 'max', 'vec2', ...Object.keys(more), `return ${code}`)(vPart, step, THREE.MathUtils.lerp, Math.max, (x: number) => x, ...Object.values(more)) as number
      const [x, y] = [start, end].map((code, k) => run(ends, { ends: run(code), steep: k ? steep.y : steep.x }))
      return run(part, { ends: { x, y } })
    }
    const marks = [-20, 0, 5, 30], reach = [3, 2, 4, 1] // m along the trail, and how far the strips run on at each
    for (let at = -8; at <= 24; at += 0.5) {
      const strips = [0, 1, 2].map((k) => share({ x: (at - marks[k]) / reach[k], y: (at - marks[k + 1]) / reach[k + 1] }))
      expect(strips[0] + strips[1] + strips[2]).toBeCloseTo(1, 9)
    }
    // Square across, by the pixel: the first strip is short for its width and bends at the mark, so that it runs out of its
    // reach too soon by 40 in 100, and the second too late by 20. Each still begins a pixel before the mark or ends one after.
    for (let at = -1; at <= 1; at += 0.25) {
      const first = share({ x: 50, y: 1 - 1.4 * (1 - at) }, 0, 1, { x: 1.4, y: 1.4 }), second = share({ x: -1 + 0.8 * (at + 1), y: -50 }, 0, 1, { x: 0.8, y: 0.8 })
      expect(first + second).toBeCloseTo(1, 9)
    }
  })
})

describe("a motor's smoke", () => {
  // Its first mark once followed the round for a step, as the newest does: the trail then began ten metres on, at a square end.
  it('starts from nothing where it is lit, widest there, and settles to the size of its motor', () => {
    const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
    const code = /\nfunction round_smoke\([^]*?\n(?=\S)/.exec(engine)![0]
    const clock = { now: 5 }, round: { smoke?: Trail } = {}
    const lay = new Function(
      'Trail', 'clock',
      `const MOTORS={}, SMOKE_EVERY=.04, smoke_light=null, trails=new Set(), air_scene={ add(){} }, presenting=true, trail_wind=()=>({ x:0, y:0, z:0 }), fires={}; ${code.replace(/sim_time/g, 'clock.now')} return round_smoke;`
    )(Trail, clock) as (round: object, burning: boolean, ...at: unknown[]) => void
    const motor = { size: 1, thick: 0.4, life: 12, flame: 2, room: 64 }
    for (let i = 0; i <= 60; i++) { clock.now = 5 + i / 60; lay(round, true, 1.7 + (200 * i) / 60, 0, 0, 200, 0, 0, motor) }
    const w = words(round.smoke!).array, marks = Array.from({ length: 20 }, (_, k) => w.subarray((k + 1) * WORDS, (k + 2) * WORDS))
    expect(marks[0][0]).toBeCloseTo(0, 6)
    expect(Math.floor(marks[0][15])).toBe(0) // no smoke at its very start
    expect(marks[1][0]).toBeGreaterThan(5)
    expect(Math.floor(marks[1][15])).toBeGreaterThan(0)
    expect(marks[1][4]).toBeGreaterThan(1.7)
    expect(marks[6][4]).toBeLessThan(1.2)
    expect(marks[19][4]).toBeCloseTo(1, 2)
  })

  // Laid at the round's own steps alone, it ended up to 15 m short of the flame, by as much as the picture was past the last step.
  it('ends at the tail in every picture, in slow motion and where a picture takes more than one step', () => {
    const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
    const lift = (name: string) => new RegExp(`\\nfunction ${name}\\([^]*?\\n(?:\\}|(?=\\S))`).exec(engine)![0]
    const fly = (rate: number, frame: number) =>
      new Function('Trail', 'rate', 'frame', `
        let sim_time=5, presenting=true, missile_acc=0, missile_time=0; const MULTIPLAYER=false, playback=null, compression=rate, bandit=null, at=()=>({ x:0, y:0, z:0, copy(){} }), ownship={ group:{ position:at() } }, presented=at;
        const MOTORS={ missile:{ size:1, thick:.42, life:12, flame:2, room:320 } }, SMOKE_EVERY=.04, MOTOR_EXIT={}, smoke_light=null, trails=new Set(), air_scene={ add(){} }, trail_wind=at, darts_pool=[], fox3_pool=[], falling=[], bombs=new Map(), round_kinds={}, round_judge=()=>{}, audio_motor=()=>{}, _nose_heard={ set(){ return this; }, applyQuaternion(){ return this; } };
        const m={ active:true, motor:true, px:0, py:0, pz:0, vx:900, vy:0, vz:0, mesh:{ userData:{}, position:{ x:0, y:0, z:0, set(x,y,z){ this.x=x; this.y=y; this.z=z; } } } }, missiles=[m];
        ${lift('round_smoke')} ${lift('smoke_follow')} ${lift('rounds_frame')} ${lift('slowed')} ${lift('smooth_poses')} ${lift('update_missiles')}
        function step_missiles(h){ m.px+=m.vx*h; m.mesh.position.set(m.px,0,0); round_smoke(m,true,m.px,0,0,m.vx,0,0); }
        const gaps=[]; for(let k=0;k<90;k++){ let left=frame*rate; while(left>1e-9){ const h=Math.min(left,1/60); left-=h; presenting=left<=1e-9; sim_time+=h; update_missiles(h); }
          presenting=true; smooth_poses(); rounds_frame(); if(m.smoke) gaps.push(m.mesh.position.x-m.smoke.mark().middle.x); }
        return gaps;`)(Trail, rate, frame) as number[]
    for (const [rate, frame] of [[0.25, 1 / 60], [0.25, 1 / 144], [1, 1 / 60], [1, 1 / 50], [1, 1 / 144], [4, 1 / 60]]) {
      const gaps = fly(rate, frame)
      expect(gaps.length, `${rate}x`).toBeGreaterThan(40)
      for (const gap of gaps) expect(gap, `${rate}x at ${Math.round(1 / frame)} a second`).toBeCloseTo(1.7, 1)
    }
  })
})
