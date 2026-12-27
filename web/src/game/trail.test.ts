// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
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
})
