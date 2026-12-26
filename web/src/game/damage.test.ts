// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import ford from '../assets/ford.json'
import { chance, FLAME, FINISH, flames, GLOW, grid, HEAD, inside, PAINT, type Puff, type Region, roof, smoke, SMOKE, spray, stain, vents, worn } from './damage'

// a hull of three regions with a house on it and a small radar on that
const block = (x0: number, x1: number, z: number, bottom: number, top: number): Region['prisms'][0] => ({ outline: [[x0, -z], [x1, -z], [x1, z], [x0, z]], bottom, top })
const SHIP: Region[] = [
  { name: 'after', prisms: [block(-60, 0, 10, -8, 6)], holds: ['machinery'] },
  { name: 'fore', prisms: [block(0, 60, 10, -8, 6)], holds: ['magazine'] },
  { name: 'gallery', prisms: [block(-60, 60, 12, 6, 12)], holds: [] },
  { name: 'house', prisms: [block(-10, 10, 5, 12, 30)], holds: ['bridge'] },
  { name: 'radar', prisms: [block(9.8, 10.2, 1, 24, 26)], holds: ['radar'] },
]
const harm = (...fires: [number, number][]) => SHIP.map((_, i) => ({ wreck: fires[i]?.[0] ?? 0, fire: fires[i]?.[1] ?? 0, flooding: 0 }))
const g = grid(SHIP)!
const cell = (x: number, y: number, z: number) => {
  const [i, j, k] = [x, y, z].map((v, a) => Math.floor(((v - g.low[a]) / g.size[a]) * g.counts[a]))
  return i + g.counts[0] * (j + g.counts[1] * k)
}

describe('her regions in cells', () => {
  it('give each place the region it is in, a small one before the larger round it', () => {
    expect(g.cells[cell(-30, 0, 0)]).toBe(0)
    expect(g.cells[cell(30, 0, 0)]).toBe(1)
    expect(g.cells[cell(30, 9, 0)]).toBe(2)
    expect(g.cells[cell(0, 20, 0)]).toBe(3)
    expect(g.cells[cell(10, 25, 0)]).toBe(4)
    expect(g.cells[cell(50, 28, 0)]).toBe(-1)
  })

  it('reach a little past her skin, so that what stands on it lies in one', () => {
    expect(g.cells[cell(30, 0, 12)]).toBe(1)
    expect(g.cells[cell(-30, 13.5, 0)]).toBe(2)
  })

  it('are none for a ship without any', () => {
    expect(grid([])).toBeNull()
  })

  it("take a whole carrier's in a moment", () => {
    const regions = (ford as unknown as { regions?: Region[] }).regions
    if (!regions) return
    const began = performance.now()
    const made = grid(regions)!
    stain(made, regions.map(() => ({ wreck: 1, fire: 1, flooding: 0 })))
    expect(performance.now() - began).toBeLessThan(1500)
    expect(made.cells.length).toBeLessThan(400000)
    for (let i = 0; i < regions.length; i++) if (regions[i].prisms.length) expect(made.cells.includes(i), regions[i].name).toBe(true)
  })
})

describe('the picture her materials read', () => {
  it('is worn where she is hurt and nowhere else, and hot where she burns', () => {
    const p = stain(g, harm([0, 0], [0.8, 0], [0, 0], [0.4, 0.9]))
    expect(p[2 * cell(-40, 0, 0)]).toBe(0)
    expect(p[2 * cell(40, -2, 0)]).toBeGreaterThan(180)
    expect(p[2 * cell(40, -2, 0) + 1]).toBe(0)
    expect(p[2 * cell(0, 20, 0) + 1]).toBeGreaterThan(180)
  })

  it('has soot rise over what burns', () => {
    const p = stain(g, harm([0, 0], [1, 0]))
    expect(p[2 * cell(40, 11, 0)]).toBeGreaterThan(60) // the gallery over it, itself unhurt, two cells up and so past the softening between cells
    expect(p[2 * cell(40, 27, 0)]).toBe(0)
  })
})

describe('where her smoke comes out', () => {
  it('is the holes over what burns, on top of what stands there', () => {
    const v = vents(SHIP, harm([0.5, 0.6]), [[-30, 2, 3], [30, 0, 3]])
    expect(v).toHaveLength(1)
    expect(v[0]).toMatchObject({ region: 0, at: [-30, 12, 2] })
  })

  it('is her side for a fire under whole decks, over the water, and the top of one open to the sky', () => {
    const low = vents(SHIP, harm([0.5, 0.6]), [])
    expect(low.length).toBeGreaterThan(1)
    for (const s of low) {
      expect(Math.abs(s.at[2])).toBeCloseTo(10)
      expect(s.at[1]).toBeGreaterThanOrEqual(2)
    }
    const [house] = vents(SHIP, harm([0, 0], [0, 0], [0, 0], [0.5, 0.6]), [])
    expect(house.at[1]).toBe(30)
  })

  it('is nowhere on a ship that is not alight', () => {
    expect(vents(SHIP, harm([1, 0], [1, 0.01]), [[0, 0, 3]])).toEqual([])
  })

  it('finds the roof over a place', () => {
    expect(roof(SHIP, 0, 0)).toEqual({ region: 3, top: 30 })
    expect(roof(SHIP, 30, 0)).toEqual({ region: 2, top: 12 })
    expect(roof(SHIP, 0, 40)).toBeNull()
    expect(inside(SHIP[0].prisms[0].outline, -30, 9)).toBe(true)
    expect(inside(SHIP[0].prisms[0].outline, -30, 11)).toBe(false)
  })
})

describe('smoke and flame follow from the clock alone', () => {
  const source = { region: 0, at: [0, 12, 0] as [number, number, number], wide: 4 }
  const still = (_: number, at: [number, number, number]) => at
  const puffs = (time: number, lit = -Infinity, dark = Infinity, from: (t: number, at: [number, number, number]) => [number, number, number] | null = still) => {
    const out: Puff[] = []
    smoke(source, 5, 0.6, { lit, dark }, time, from, { x: 8, z: 0 }, 1, out)
    return out
  }

  it('the same at the same time, whenever it is asked', () => {
    expect(puffs(500)).toEqual(puffs(500))
    expect(puffs(500)).toHaveLength(100)
  })

  it('from when it was lit until the last billow after it was out has gone', () => {
    expect(puffs(500, 500.1)).toHaveLength(0)
    expect(puffs(510, 500).length).toBeGreaterThan(10)
    expect(puffs(510, 500).length).toBeLessThan(20)
    expect(puffs(520, -Infinity, 500).length).toBeGreaterThan(20)
    expect(puffs(500 + SMOKE + 1, -Infinity, 500)).toHaveLength(0)
  })

  it('rising, spreading and thinning down the wind', () => {
    const list = puffs(500)
    const old = list[0]
    const young = list[list.length - 2]
    expect(old.x).toBeGreaterThan(200)
    expect(old.y).toBeGreaterThan(young.y + 30)
    expect(old.wide).toBeGreaterThan(5 * young.wide)
    expect(old.alpha).toBeLessThan(0.1)
    expect(Math.max(...list.map((p) => p.alpha))).toBeLessThanOrEqual(1)
    expect(list.every((p) => p.alpha >= 0 && Number.isFinite(p.x + p.y + p.z + p.wide + p.shade))).toBe(true)
  })

  it('hangs together: each billow of a fire a metre wide reaches the next, on a ship at speed with the wind on her bow', () => {
    const list: Puff[] = []
    smoke({ ...source, wide: 1 }, 5, 0.6, { lit: -Infinity, dark: Infinity }, 500, (t, [x, y, z]) => [x + 15 * t, y, z], { x: -8, z: 0 }, 1, list)
    list.reverse() // the youngest first
    for (let i = 1; i < list.length; i++) expect(Math.abs(list[i].x - list[i - 1].x), `billow ${i}`).toBeLessThan(0.8 * (list[i].wide + list[i - 1].wide))
  })

  it('left behind a ship that steams on, and ending where the sea closed over the place', () => {
    const steaming = (t: number, [x, y, z]: [number, number, number]): [number, number, number] | null => (t > 490 ? null : [x + 10 * t, y, z])
    const list = puffs(500, -Infinity, Infinity, steaming)
    expect(list.length).toBeLessThan(90)
    expect(list.length).toBeGreaterThan(70)
    expect(Math.max(...list.map((p) => p.x))).toBeLessThan(5100)
    expect(Math.min(...list.map((p) => p.x))).toBeLessThan(4950) // let go when she was half a kilometre back, and only blown on since
  })

  it('and its flames are short, over the fire, and gone when it is', () => {
    const out: Puff[] = []
    flames(source, 5, 0.6, 500, [0, 12, 0], { x: 8, z: 0 }, 1, out)
    expect(out.length).toBeGreaterThan(4)
    for (const p of out) {
      expect(p.y).toBeGreaterThanOrEqual(12)
      expect(p.y).toBeLessThan(12 + 10 * FLAME * 2)
      expect(p.alpha).toBeLessThanOrEqual(1)
    }
  })

  it('and white water stands along her edge while she goes down', () => {
    const out: Puff[] = []
    spray([[0, 0, 10]], 5, 0, 500, 1, out)
    expect(out).toHaveLength(0)
    spray([[0, 0, 10]], 5, 1, 500, 1, out)
    expect(out.length).toBeGreaterThan(50)
    for (const p of out) expect(Math.hypot(p.x, p.z - 10)).toBeLessThan(5)
  })

  it('by chances spread evenly from 0 to 1', () => {
    const list = Array.from({ length: 4000 }, (_, i) => chance(i, 77))
    expect(list.reduce((a, b) => a + b) / 4000).toBeCloseTo(0.5, 1)
    expect(Math.min(...list)).toBeLessThan(0.01)
    expect(Math.max(...list)).toBeGreaterThan(0.99)
    expect(Math.max(...list)).toBeLessThan(1)
  })
})

describe('her materials', () => {
  it("take the damage where three's own standard shader has its paint, its finish and its glow", () => {
    const three = readFileSync(createRequire(import.meta.url).resolve('three').replace(/build\/.*$/, 'src/renderers/shaders/ShaderLib/meshphysical.glsl.js'), 'utf8')
    const made = worn(three)!
    expect(made).not.toBeNull()
    expect(made.indexOf(PAINT)).toBeGreaterThan(made.indexOf('#include <color_fragment>'))
    expect(made.indexOf(FINISH)).toBeGreaterThan(made.indexOf(PAINT))
    expect(made.indexOf(GLOW)).toBeGreaterThan(made.indexOf(FINISH))
    expect(made.indexOf(GLOW)).toBeLessThan(made.indexOf('#include <lights_fragment_begin>'))
    expect(made.startsWith(HEAD)).toBe(true)
  })

  it('and say so where a chunk they go by is gone', () => {
    expect(worn('void main(){}')).toBeNull()
  })
})

const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
describe('the engine', () => {
  it('has every material of both her models wear it, over the light they take', () => {
    const shaded = engine.match(/ship_shade_receive\(cloud_shadow_receive\(mm\)\);[^\n]*/g)!
    expect(shaded).toHaveLength(2)
    for (const line of shaded) expect(line).toContain('ship_harm_receive(mm);')
  })

  it("keeps each ship her own damage: a ship's record begins without any, and her materials read hers", () => {
    expect(engine.match(/state:null, harm:null, wounds:null, noted:null/g)).toHaveLength(2) // the first ship's and every other's
    expect(engine).toContain('own=hand.wounds??(hand.wounds=ship_harmed());')
  })
})
