// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import ford from '../assets/ford.json'
import { chance, CLOUD, cloud, crowd, FINISH, flames, GLOW, GRAIN, grain, grid, HEAD, inside, PAINT, type Puff, type Region, roof, smoke, SMOKE, spray, stain, veil, vents, worn, BREADTH } from './damage'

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
const ZHUHAI = fileURLToPath(new URL('../assets/type055.json', import.meta.url))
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

  it('reach as far past a bow that narrows to nothing, whose tip holds no middle of a cell', () => {
    const hull = grid([{ name: 'bow', prisms: [{ outline: [[0, -10], [60, -10], [90, -0.2], [90, 0.2], [60, 10], [0, 10]], bottom: -4, top: 8 }], holds: [] }])!
    const at = (x: number, y: number, z: number) => [x, y, z].map((v, a) => Math.floor(((v - hull.low[a]) / hull.size[a]) * hull.counts[a])).reduce((sum, v, a) => sum + v * [1, hull.counts[0], hull.counts[0] * hull.counts[1]][a], 0)
    expect(hull.counts[2] % 2).toBe(0) // no row of cells' middles along her middle line
    expect(hull.cells[at(94, 2, 0.1)]).toBe(0)
    const p = stain(hull, [{ wreck: 1, fire: 0, flooding: 0 }])
    expect(p[2 * at(89.8, 2, 0.1)]).toBe(255)
  })

  it('never take a cell from the one its middle is in, where two meet on a slant', () => {
    const pair: Region[] = [
      { name: 'after', prisms: [{ outline: [[-60, -10], [20, -10], [30, 10], [-60, 10]], bottom: -8, top: 6 }], holds: [] },
      { name: 'fore', prisms: [{ outline: [[20, -10], [60, -10], [60, 10], [30, 10]], bottom: -8, top: 6 }], holds: [] },
    ]
    const made = grid(pair)!
    const [nx, ny, nz] = made.counts
    let shared = 0
    for (let z = 0; z < nz; z++)
      for (let x = 0; x < nx; x++) {
        const middle = [made.low[0] + ((x + 0.5) * made.size[0]) / nx, made.low[2] + ((z + 0.5) * made.size[2]) / nz]
        const mine = pair.findIndex((r) => inside(r.prisms[0].outline, middle[0], middle[1]))
        if (mine < 0) continue
        if (Math.abs(middle[0] - 25 - middle[1] / 2) < 1) shared++
        expect(made.cells[x + nx * (Math.floor(ny / 2) + ny * z)]).toBe(mine)
      }
    expect(shared).toBeGreaterThan(3) // cells the line between them runs through
  })

  it.skipIf(!existsSync(ZHUHAI))("hold the tip of the Zhuhai's bow, which burns as black as the rest of her", () => {
    const regions = (JSON.parse(readFileSync(ZHUHAI, 'utf8')) as { regions: Region[] }).regions
    const made = grid(regions)!
    const p = stain(made, regions.map(() => ({ wreck: 0.9, fire: 0, flooding: 0 })))
    const worn_at = (x: number, y: number) => p[2 * [x, y, 0.1].map((v, a) => Math.floor(((v - made.low[a]) / made.size[a]) * made.counts[a])).reduce((sum, v, a) => sum + v * [1, made.counts[0], made.counts[0] * made.counts[1]][a], 0)] / 255
    const tip = Math.max(...regions.flatMap((r) => r.prisms.flatMap((q) => q.outline.map(([x]) => x))))
    for (const x of [tip - 3, tip - 1, tip]) expect(worn_at(x, 9), `${x}`).toBeGreaterThan(0.8)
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
    for (const detail of [1, 0.8, 0.6, 0.4]) {
      list.length = 0
      smoke({ ...source, wide: 1 }, 5, 0.6, { lit: -Infinity, dark: Infinity }, 500, (t, [x, y, z]) => [x + 15 * t, y, z], { x: -8, z: 0 }, detail, list)
      list.reverse() // the youngest first
      for (let i = 1; i < list.length; i++) expect(Math.abs(list[i].x - list[i - 1].x), `billow ${i} at detail ${detail}`).toBeLessThan((BREADTH / 2) * (list[i].wide + list[i - 1].wide))
    }
  })

  it('no wider than its flames where it leaves them, and lit by them only at its foot', () => {
    const big = { ...source, wide: 12 }
    const out: Puff[] = []
    smoke(big, 5, 0.6, { lit: -Infinity, dark: Infinity }, 500, still, { x: 8, z: 0 }, 1, out)
    const young = out[out.length - 1]
    expect(young.glow).toBeGreaterThan(0.3) // the newest: still in the fire's light
    expect(young.wide).toBeLessThan(1.3 * big.wide)
  })

  it('left behind a ship that steams on, and ending where the sea closed over the place', () => {
    const steaming = (t: number, [x, y, z]: [number, number, number]): [number, number, number] | null => (t > 490 ? null : [x + 10 * t, y, z])
    const list = puffs(500, -Infinity, Infinity, steaming)
    expect(list.length).toBeLessThan(90)
    expect(list.length).toBeGreaterThan(70)
    expect(Math.max(...list.map((p) => p.x))).toBeLessThan(5100)
    expect(Math.min(...list.map((p) => p.x))).toBeLessThan(4950) // let go when she was half a kilometre back, and only blown on since
  })

  it('each keeps a number of its own while it lasts, and says how much of its time is over', () => {
    const [then, now] = [puffs(500), puffs(501)]
    const same = now.filter((p) => then.some((q) => q.seed === p.seed && p.gone > q.gone && Math.abs(p.gone - q.gone - 1 / SMOKE) < 1e-9))
    expect(same.length).toBeGreaterThan(90)
    for (const p of now) expect(p.gone >= 0 && p.gone <= 1).toBe(true)
  })

  it('and its flames are short, over the fire, and gone when it is', () => {
    const out: Puff[] = []
    flames(source, 5, 0.6, 500, [0, 12, 0], { x: 8, z: 0 }, 1, out)
    expect(out.length).toBeGreaterThan(4)
    for (const p of out) {
      expect(Math.hypot(p.x, p.y - 12, p.z)).toBeLessThan(source.wide) // standing on it, whatever the wind, which it leans on
      expect(p.wind).toEqual({ x: 8, z: 0 })
      expect(p.alpha >= 0 && p.alpha <= 1 && p.gone >= 0 && p.gone <= 1).toBe(true)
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

  it('and hides a lamp behind it, not one before it or beside it', () => {
    const puff = (x: number, z: number, alpha = 0.9): Puff => ({ x, y: 10, z, wide: 20, shade: 0, glow: 0, alpha, spin: 0, seed: 0, gone: 0 })
    const eye: [number, number, number] = [0, 10, 0]
    expect(veil([], eye, [500, 10, 0])).toBe(1)
    expect(veil([puff(300, 0)], eye, [500, 10, 0])).toBeCloseTo(0.1)
    expect(veil([puff(300, 0), puff(320, 0), puff(340, 0)], eye, [500, 10, 0])).toBe(0)
    expect(veil([puff(300, 0)], eye, [200, 10, 0])).toBe(1)
    expect(veil([puff(-300, 0)], eye, [500, 10, 0])).toBe(1)
    expect(veil([puff(300, 10 * BREADTH + 1)], eye, [500, 10, 0])).toBe(1)
    const edge = veil([puff(300, 7.5 * BREADTH)], eye, [500, 10, 0])
    expect(edge).toBeGreaterThan(0.1)
    expect(edge).toBeLessThan(1)
  })

  it('and thins out each fire where many burn, the same billows staying, with no jump as one more catches', () => {
    const many = (n: number) => {
      const out: Puff[] = []
      smoke(source, 5, 0.6, { lit: -Infinity, dark: Infinity }, 500, still, { x: 8, z: 0 }, 1, out, n)
      return out
    }
    const places = new Set(many(1).map((p) => `${p.x} ${p.y}`))
    expect(many(1)).toEqual(puffs(500))
    expect(many(25).length).toBeLessThan(45)
    expect(many(25).length).toBeGreaterThan(20)
    expect(many(25).every((p) => places.has(`${p.x} ${p.y}`))).toBe(true)
    const [before, after] = [many(6), many(6.05)].map((list) => new Map(list.map((p) => [p.x, p.alpha])))
    for (const [x, alpha] of before) expect(Math.abs(alpha - (after.get(x) ?? 0))).toBeLessThan(0.05)
    const burning = { lit: 0, dark: Infinity }
    expect(crowd([], 100)).toBe(1)
    expect(crowd([burning, null, undefined], 100)).toBe(1)
    expect(crowd([burning, burning, { lit: 90, dark: Infinity }], 100)).toBeCloseTo(2.5)
    expect(crowd([burning, burning, { lit: 0, dark: 70 }], 100)).toBeCloseTo(2.5)
  })

  it('and a region that goes up at one blow leaves one dark cloud, that climbs, rolls out over its stem, hangs together and goes', () => {
    const thrown = (time: number, charge = 3000, detail = 1) => {
      const out: Puff[] = []
      cloud({ since: 500, at: [0, 19, 0], charge }, 5, time, [0, 19, 0], { x: 8, z: 0 }, detail, out)
      return out
    }
    const top = (list: Puff[]) => Math.max(...list.map((p) => p.y + p.wide / 2))
    expect(thrown(499.9)).toHaveLength(0)
    expect(thrown(500 + CLOUD)).toHaveLength(0)
    expect(thrown(530)).toEqual(thrown(530))
    expect(thrown(500.1).every((p) => p.glow > 0.8 && Math.hypot(p.x, p.y - 19, p.z) < 60)).toBe(true)
    const list = thrown(530)
    expect(top(list)).toBeGreaterThan(300)
    expect(top(list)).toBeLessThan(450)
    expect(top(thrown(530, 250)) / top(list)).toBeCloseTo(Math.cbrt(250 / 3000), 0)
    expect(Math.max(...list.map((p) => p.shade))).toBeLessThan(0.25) // soot, where the burst's own smoke had paled to the sky by then
    expect(Math.max(...list.map((p) => p.shade)) / Math.min(...list.map((p) => p.shade))).toBeGreaterThan(2) // and not all one tone
    const middle = list.reduce((sum, p) => sum + p.x, 0) / list.length
    const across = (low: number, high: number) => Math.max(...list.filter((p) => p.y >= low && p.y < high).map((p) => Math.hypot(p.x - middle, p.z) + p.wide / 2))
    expect(across(220, 500)).toBeGreaterThan(1.4 * across(0, 150))
    for (const p of list) expect(Math.min(...list.filter((q) => q !== p).map((q) => Math.hypot(p.x - q.x, p.y - q.y, p.z - q.z) - (p.wide + q.wide) / 2))).toBeLessThan(0)
    expect(Math.max(...thrown(500 + CLOUD - 1).map((p) => p.alpha))).toBeLessThan(0.05)
    expect(thrown(530, 3000, 0.4)).toHaveLength(60)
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

  // The driver took half a second and more to make each of her programs, a third of it over the chances worked out in them.
  it('draw their chances from a block made ahead, and work none out', () => {
    expect(HEAD).toContain(`texture(harm_grain,(floor(p)+f*f*(3.0-2.0*f)+0.5)/${GRAIN}.0).r`)
    expect(HEAD).not.toMatch(/uvec3|>>/)
    expect(engine).toMatch(/new THREE\.Data3DTexture\(harm_grain\(\),HARM_GRAIN,HARM_GRAIN,HARM_GRAIN\)/)
    expect(engine).toMatch(/harm_chances\.wrapS=harm_chances\.wrapT=harm_chances\.wrapR=THREE\.RepeatWrapping/)
    expect(engine).toMatch(/function ship_harmed\(\)\{ return \{[^\n]* harm_grain:\{value:harm_chances\}/)
    const made = grain(), count = new Array<number>(8).fill(0)
    expect(made).toHaveLength(GRAIN ** 3)
    for (const v of made) count[v >> 5]++
    for (const n of count) expect(n / made.length).toBeCloseTo(1 / 8, 2) // even, and no neighbour told from the last
    let along = 0
    for (let i = 1; i < made.length; i++) along += (made[i] - 127.5) * (made[i - 1] - 127.5)
    expect(Math.abs(along / made.length / 5419)).toBeLessThan(0.02)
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

  it('draws her lamps after the smoke, dimmed by it', () => {
    expect(engine).toContain('ols_follow(); lamps_shared(); const fittings=carrier_rig.children.filter(o=>!had.has(o)); if(hand!==home) return fittings;')
    expect(engine).toContain('if(running) ships_each(b=>lamps_veil(b,harm_billows,')
  })

  it("dims a burning ship's lamps a few at a time, and gives them all their light back when the smoke has gone", () => {
    const lines = engine.slice(engine.indexOf('const LAMPS_A_FRAME'), engine.indexOf('const night_lights=[]'))
    const lamp = (count: number) => {
      const shares = new Array<number>(count).fill(1)
      return { visible: true, matrixWorld: null, shares, geometry: { attributes: { position: { count }, color: { getX: (i: number) => shares[i], setXYZ: (i: number, v: number) => void (shares[i] = v), needsUpdate: false } } } }
    }
    const [a, b, dark] = [lamp(50), lamp(20), lamp(10)]
    dark.visible = false
    const lens = { material: { opacity: 1 }, geometry: a.geometry, matrixWorld: null }
    let share = 0.25
    const run = new Function('THREE', 'harm_veil', 'ship_lights', 'carrier_ols', `${lines}; return lamps_veil`)(
      { Vector3: class { fromBufferAttribute() { return this } applyMatrix4() { return this } } }, () => share,
      [{ sets: { white: [a], red: [dark] } }, { sets: { green: [b] } }], { datumPts: lens, wavePts: lens, ballPts: lens },
    ) as (ship: object, puffs: object[], eye: object) => void
    const ship = { harm: { vents: [{}] } }
    run(ship, [], {})
    expect(lens.material.opacity).toBe(1)
    run(ship, [{}], {})
    expect(lens.material.opacity).toBe(0.25)
    expect(a.shares.filter((v) => v === 0.25)).toHaveLength(30)
    run(ship, [{}], {})
    run(ship, [{}], {})
    expect([...a.shares, ...b.shares].every((v) => v === 0.25)).toBe(true)
    expect(dark.shares.every((v) => v === 1)).toBe(true)
    share = 0.5
    run(ship, [], {})
    expect(lens.material.opacity).toBe(1)
    expect([...a.shares, ...b.shares].every((v) => v === 1)).toBe(true)
  })

  it('gives a magazine that goes up a fireball and her own cloud, let go where it stood in her', () => {
    const lift = (name: string) => engine.slice(engine.indexOf(`function ${name}(`), engine.indexOf('\nfunction ', engine.indexOf(`function ${name}(`)))
    const blow = (state: object | null) =>
      new Function(
        'state',
        `const SHIP={ regions:${JSON.stringify(SHIP)} }, CARRIER={ height:19 }, hand={ under:false, state }, bursts=[], carrier_time=77;
        const ship_point_at=([x,y,z])=>({ x:x+1000, y, z }), explosion_at=(...a)=>bursts.push(a);
        ${lift('ship_blown')}
        ship_blown(1); ship_blown(4); return bursts;`
      )(state) as unknown[]
    const state = { clouds: [] as object[] }
    expect(blow(state)).toEqual([[1030, 19, 0, 'air', 3000, {}, true], [1010, 26, 0, 'air', 250, {}, true]]) // full of fuel, standing still, and heard as a ship's
    expect(state.clouds).toEqual([{ since: 77, at: [30, 19, 0], charge: 3000 }, { since: 77, at: [10, 26, 0], charge: 250 }])
    expect(() => blow(null)).not.toThrow()
    expect(engine).toContain('clouds:last?.clouds??[]')
    expect(engine).toContain('if(at) harm_cloud(k,b.number,time,at,wind,detail,harm_billows);')
  })

  it("keeps each ship her own damage: a ship's record begins without any, and her materials read hers", () => {
    expect(engine.match(/state:null, harm:null, wounds:null, noted:null/g)).toHaveLength(2) // the first ship's and every other's
    expect(engine).toContain('own=hand.wounds??(hand.wounds=ship_harmed());')
  })
})
