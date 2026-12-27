// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { bounds, burst, core, fill, GLASS, type Points, RAGS, rope, rope_material, row, type Row, rows, ROWS, SLICES, slices, spans, SPANS, top, volume_material } from './condensation'

const POINTS = JSON.parse(readFileSync(fileURLToPath(new URL('../assets/fa18c.json', import.meta.url)), 'utf8')).points
const AT: Points = POINTS.vapour, EYE: number[] = POINTS.eye, D2R = Math.PI / 180
const CORE = core(AT), APEX = { x: AT.lex[0], y: AT.lex[1], z: AT.lex[2] }, STILL = { pitch: 0, yaw: 0, roll: 0 }, FAR = -60
const LENGTH = APEX.x - CORE.x
const blank = (): Row => ({ x: 0, y: 0, z: 0, width: 0, alpha: 0, burst: 0 })
const shader = volume_material(AT).fragmentShader

describe("the canopy's clear air", () => {
  it("reads the canopy's top between its stations and holds it past its ends", () => {
    expect(AT.canopy.length).toBe(GLASS)
    for (const [x, high] of AT.canopy) expect(top(x, AT.canopy)).toBeCloseTo(high, 6)
    const [a, b] = [AT.canopy[3], AT.canopy[4]]
    expect(top((a[0] + b[0]) / 2, AT.canopy)).toBeCloseTo((a[1] + b[1]) / 2, 6)
    expect(top(AT.canopy[0][0] - 1, AT.canopy)).toBe(AT.canopy[0][1])
    expect(top(AT.canopy[GLASS - 1][0] + 1, AT.canopy)).toBe(AT.canopy[GLASS - 1][1])
  })

  it("keeps the pilot's head, through its whole travel, inside it", () => {
    // as the volume's fragment writes it: none where a point lies inside the glass's arch, or under it
    expect(shader).toMatch(/above=max\(p\.y-g\.z,0\.0\)\/max\(g\.x\+0\.06-g\.z,0\.05\), inside=above\*above\+pow\(p\.z\/\(g\.y\+0\.06\),2\.0\);\n\t\tsigma\*=smoothstep\(1\.0,1\.15,inside\);/)
    const at = (x: number) => {
      let k = 1
      while (k < GLASS - 1 && x > AT.canopy[k][0]) k++
      const a = AT.canopy[k - 1], b = AT.canopy[k], f = Math.min(Math.max((x - a[0]) / (b[0] - a[0]), 0), 1)
      return a.map((v, i) => v + (b[i] - v) * f)
    }
    for (const dx of [-0.15, 0, 0.15]) for (const dy of [-0.1, 0, 0.1]) for (const dz of [-0.15, 0, 0.15]) {
      const x = EYE[0] + dx, y = EYE[1] + dy, z = EYE[2] + dz, [, high, half, sill] = at(x)
      expect(x).toBeGreaterThan(AT.canopy[0][0])
      expect(x).toBeLessThan(AT.canopy[GLASS - 1][0])
      expect(y).toBeGreaterThan(AT.axis)
      expect((Math.max(y - sill, 0) / Math.max(high + 0.06 - sill, 0.05)) ** 2 + (z / (half + 0.06)) ** 2).toBeLessThan(1)
    }
  })
})

describe('the volume', () => {
  const within = (s: { x: number; y: number; z: number; radius: number }, p: number[]) => Math.hypot(p[0] - s.x, p[1] - s.y, p[2] - s.z) <= s.radius + 1e-6
  it('lies in a sphere round what shows, at every Mach', () => {
    const lead = Math.max(...AT.wing.map((w) => w[1])), outer = AT.wing[AT.wing.length - 1]
    for (let edge = 0; edge <= 1.0001; edge += 0.05) {
      const cone = { x: 0.5 - 9 * edge, y: 2 + 10 * edge, z: 1.6 + 5.6 * edge }, canopy = EYE[0] - 0.55 - 0.5 * edge
      const cloud = [[cone.x, AT.axis, 0], [cone.x + 0.8 * cone.y, AT.axis, 0], [cone.x + 0.1 * cone.z, AT.axis + cone.z, 0], [cone.x + 0.1 * cone.z, AT.axis, -cone.z]]
      const cap = [[canopy - 0.9, top(canopy, AT.canopy) + 0.4, 0], [canopy + 0.9, top(canopy, AT.canopy), 0], [canopy, AT.canopy[4][3], 0.8]]
      const wing = [[lead, AT.wing[0][3], AT.wing[0][0]], [outer[2], outer[3] + 0.3, outer[0]], [outer[2], outer[3] + 0.3, -outer[0]]]
      const of = (x: number, y: number, z: number, w: number) => bounds({ x, y, z, w }, cone, canopy, AT)
      for (const p of cloud) expect(within(of(1, 0, 0, 0), p)).toBe(true)
      for (const p of cap) expect(within(of(0, 1, 0, 0), p)).toBe(true)
      for (const p of wing) { expect(within(of(0, 0, 1, 0), p)).toBe(true); expect(within(of(0, 0, 0, 1), p)).toBe(true) }
      for (const p of [...cloud, ...cap, ...wing]) expect(within(of(1, 1, 1, 1), p)).toBe(true)
    }
    expect(bounds({ x: 0, y: 1, z: 0, w: 0 }, { x: 0, y: 5, z: 5 }, EYE[0] - 0.55, AT).radius).toBeLessThan(1.8) // the canopy's alone: tight, so its slices lie close
  })

  it('is a stack of slices, farthest first', () => {
    const stack = slices(), slice = stack.getAttribute('slice'), index = stack.getIndex()!
    expect(index.count).toBe(SLICES * 6)
    const order = Array.from({ length: SLICES }, (_, k) => slice.getX(index.getX(k * 6)))
    expect([order[0], order[SLICES - 1]]).toEqual([0, 1])
    for (let k = 1; k < SLICES; k++) expect(order[k]).toBeGreaterThan(order[k - 1])
  })

  it('gives a slice only the air between it and the skin, so the cloud meets the skin without steps', () => {
    const text = /\tfloat slab=vStep;[^\n]*\n([\s\S]*?)\tfloat alpha=1\.0-exp\(-sigma\*slab\);/.exec(shader)![1].replace(/\/\/[^\n]*/g, '').replace('float room=before(vAlong)', 'const room=surface-vAlong').replace('discard', 'return 0')
    const run = new Function('vAlong', 'surface', 'vStep', 'uBare', `const { min, max }=Math; let slab=vStep; ${text}; return slab;`) as (along: number, surface: number, step: number, bare: number) => number
    for (let range = 11; range < 28; range += 0.037) {
      let sum = 0
      for (let k = 0; k < SLICES; k++) if (10 + k * 0.35 <= range) sum += run(10 + k * 0.35, range, 0.35, 0) // what the depth test lets through
      expect(sum).toBeCloseTo(range - 10, 3)
    }
    expect(run(20, 12, 0.35, 0)).toBe(0.35) // drawn past a surface well before it: glass
    expect(run(20, 12, 0.35, 1)).toBe(0) // but not where there is no depth to have tested it
  })

  it('reads a wing at even steps, however its stations lie', () => {
    const read = spans(AT.wing)
    expect(read).toHaveLength(SPANS)
    expect(read[0].toArray().slice(0, 3)).toEqual(AT.wing[0].slice(1))
    const last = read[SPANS - 1].toArray()
    for (const k of [0, 1, 2]) expect(last[k]).toBeCloseTo(AT.wing[AT.wing.length - 1][k + 1], 9)
    expect(spans([[1, 2, 0, 0.5], [2, 1, 0, 0.5], [6, -3, -4, 0.5]])[1].x).toBeCloseTo(1, 9) // a kinked one
  })
})

describe('the ropes', () => {
  it('run back from the strakes, climbing at half the alpha and outboard, and lie where a turning jet left them', () => {
    const climb = Math.tan(10 * D2R), flat = Array.from({ length: ROWS }, blank), turned = Array.from({ length: ROWS }, blank)
    for (const side of [1, -1]) {
      expect(rows(flat, side, 1, climb, FAR, APEX, CORE, STILL)).toBe(ROWS)
      rows(turned, side, 1, climb, FAR, APEX, CORE, { pitch: 0.0018, yaw: 0, roll: 0 })
      flat.forEach((r, i) => {
        const back = APEX.x - r.x
        expect(r.y).toBeCloseTo(APEX.y + climb * back, 9)
        expect(r.z).toBeCloseTo(side * (APEX.z + CORE.spread * back), 9)
        expect(turned[i].y - r.y).toBeCloseTo(0.0009 * Math.max(0, back - LENGTH) ** 2, 9) // straight over the airframe, and behind it above where the jet, pulling up, now points
      })
    }
    const rolled = row(blank(), LENGTH + 10, 1, 1, climb, FAR, APEX, CORE, { pitch: 0, yaw: 0, roll: 0.02 }), still = row(blank(), LENGTH + 10, 1, 1, climb, FAR, APEX, CORE, STILL)
    expect(rolled.y).toBeGreaterThan(still.y) // rolling right, it left the starboard one higher against the wing that has gone down since
    expect(Math.hypot(rolled.y, rolled.z)).toBeCloseTo(Math.hypot(still.y, still.z), 9)
  })

  it('widen and blow away past their burst, without a step', () => {
    const at = (back: number, where: number) => row(blank(), back, 1, 1, 0.2, where, APEX, CORE, STILL)
    const point = APEX.x // back to x 0
    expect(at(point + 4, 0).width).toBeGreaterThan(2 * at(point + 4, FAR).width)
    expect(at(point + 2 * RAGS, 0).alpha).toBeLessThan(0.03)
    expect([at(point, 0).burst, at(point + 3, 0).burst]).toEqual([0, 1])
    expect(at(0, 0).alpha).toBe(0) // growing in from the apex
    expect(at(LENGTH + CORE.tail, FAR).alpha).toBe(0)
    for (let back = 0.01; back < 40; back += 0.01) { const a = at(back - 0.01, 0), b = at(back, 0); expect(Math.abs(b.alpha - a.alpha)).toBeLessThan(0.03); expect(Math.abs(b.width - a.width)).toBeLessThan(0.02) }
  })

  it("burst over the LEX at 35 degrees, at the wing root's trailing edge at 25, and ever further behind the jet below that", () => {
    expect(burst(35, CORE)).toBeCloseTo(0, 9)
    expect(burst(45, CORE)).toBeCloseTo(0, 9)
    expect(burst(25, CORE)).toBeCloseTo(CORE.x, 9)
    expect(burst(24.999, CORE)).toBeCloseTo(CORE.x, 2)
    for (let a = 10; a < 40; a += 0.5) expect(burst(a + 0.5, CORE)).toBeGreaterThanOrEqual(burst(a, CORE))
  })

  const list = (places: number[][], width = 0.6): Row[] => places.map(([x, y, z]) => ({ x, y, z, width, alpha: 0.8, burst: 0 }))
  const ring = (mesh: THREE.Mesh, i: number, name: string) => { const a = mesh.geometry.getAttribute(name), n = a.count / ROWS; return Array.from({ length: n }, (_, j) => new THREE.Vector3(a.getX(i * n + j), a.getY(i * n + j), a.getZ(i * n + j))) }

  it('are round tubes, square to the rope and as wide as each row, their rings carried along without a twist', () => {
    const mesh = rope(rope_material()), places = list([[0, 0, 0], [0, 0, 0], [-2, 0, 0], [-4, 0.5, 0.3], [-5, 2, 1.2], [-5.4, 4, 2.6], [-5.5, 6, 4.2]]) // two on one point, then bending up and round
    fill(mesh, places, places.length, { x: -5.8, y: 12, z: 9 }, 0.00001)
    expect(mesh.visible).toBe(true)
    let start: THREE.Vector3 | null = null
    places.forEach((r, i) => {
      const a = places[Math.max(0, i - 1)], b = places[Math.min(places.length - 1, i + 1)], along = new THREE.Vector3(b.x - a.x, b.y - a.y, b.z - a.z)
      if (along.length() < 1e-4) along.set(1, 0, 0)
      along.normalize()
      const normals = ring(mesh, i, 'normal')
      ring(mesh, i, 'position').forEach((p, j) => {
        const out = p.sub(new THREE.Vector3(r.x, r.y, r.z))
        expect(out.length()).toBeCloseTo(0.3, 5)
        expect(Math.abs(out.dot(along))).toBeLessThan(1e-4)
        expect(normals[j].dot(out) / 0.3).toBeCloseTo(1, 5)
      })
      if (start) expect(start.dot(normals[0])).toBeGreaterThan(0.75)
      start = normals[0]
    })
  })

  it('hold a pixel and a half far off, dimmed as much, rather than breaking into dots', () => {
    const mesh = rope(rope_material()), places = list([[0, 0, 0], [-10, 0, 0], [-20, 0, 0]], 0.05), least = 5000 * 0.001 * 1.5
    fill(mesh, places, 3, { x: -10, y: 5000, z: 0 }, 0.001)
    expect(ring(mesh, 1, 'position')[0].distanceTo(new THREE.Vector3(-10, 0, 0))).toBeCloseTo(least / 2, 1)
    const state = mesh.geometry.getAttribute('state')
    expect(state.getX(state.count / ROWS)).toBeCloseTo((0.8 * 0.05) / least, 4)
  })
})
