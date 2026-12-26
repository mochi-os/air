// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import { beforeAll, describe, expect, it } from 'vitest'
import { PRESETS, entries, fitting, fixtures, mask, masked, normalize, options, outcomes, places, resolve, spent, type Fitment } from './stores'

// A store fire as single player meets it: gun rounds into the bandit's battle
// hulk through the built wasm under node, the battle output's word 63 naming
// the rounds whose motors burn on its rails, and the fire going out when the
// client's rack mask says the round has left. The core is a build product
// (assets/flight.wasm, untracked), so without one the suite is skipped.
const assets = fileURLToPath(new URL('../assets/', import.meta.url))
const built = existsSync(assets + 'flight.wasm') && existsSync(assets + 'wasm_exec.js')
interface Core {
  init(world: string): string
  level(x: number, y: number, z: number, dx: number, dz: number, speed: number, fuel: number): string
  catalog(aircraft: string): string
  stores(mask: number, fitting?: string, spent?: string): string
  cruise(altitude: number, mach: number): [number, number]
  hulk(index: number, aircraft: string, stores: number, fitting?: string): boolean
  racks(index: number, stores: number, fitting?: string): boolean
  volley(input: Uint8Array, output: Uint8Array): number
  fly(input: Uint8Array, output: Uint8Array): number
  progress(input: Uint8Array, output: Uint8Array): unknown
  bomb_drop(entry: string, number: number, mechanical: string, electronic: string, drag: string): boolean | string
  bomb_fall(dt: number, output: Uint8Array): number | string
  bomb_harm(input: Uint8Array, output: Uint8Array): number | string
}
let core: Core
const input = new Float64Array(32), out = new Float64Array(65)
const sent = new Uint8Array(input.buffer), read = new Uint8Array(out.buffer)
const BANDIT = { x: 0, y: 4000, z: 0 }

// burst fires two rounds from 250 m dead astern of the hulk, both jets flying
// north at 200 m/s, and steps the battle one frame.
function burst(tick: number) {
  input.fill(0)
  input.set([0, BANDIT.x, BANDIT.y, BANDIT.z + 250, 0, 0, -1, 0, 1, 0, 1, 0, 0, 0, 0, -200, 2, tick])
  core.volley(sent, read)
  step(tick)
}

// step flies the rounds in the air one frame against the hulk, then runs the
// damage cascade with the fire drill's word, and leaves the cascade's words in
// out.
function step(tick: number, reset = false, bandit = BANDIT, drill = 0, ground = 0) {
  input.fill(0)
  input.set([1 / 60, 0, 1, bandit.x, bandit.y, bandit.z, 1, 0, 0, 0, 0, 0, -200, -1, ground])
  core.fly(sent, read)
  input.fill(0)
  input.set([0.8, tick, reset ? 1 : 0, drill])
  core.progress(sent, read)
}

describe.skipIf(!built)('a store fire in the battle core', () => {
  beforeAll(async () => {
    const require = createRequire(import.meta.url)
    require(assets + 'wasm_exec.js')
    const g = globalThis as unknown as { Go: new () => { importObject: WebAssembly.Imports; run(instance: WebAssembly.Instance): Promise<void> }; air_flight?: Core }
    const go = new g.Go()
    const { instance } = await WebAssembly.instantiate(readFileSync(assets + 'flight.wasm'), go.importObject)
    void go.run(instance)
    for (let k = 0; k < 500 && !g.air_flight; k++) await new Promise((r) => setTimeout(r, 10))
    core = g.air_flight as Core
  }, 30000)

  it('names the burning round on the bandit, and puts the fire out when the round leaves', () => {
    const book = resolve(JSON.parse(core.catalog('fa18c')) as { stores: Fitment[]; points: number; default: string[]; internal: number; empty: number })
    const rack = mask(PRESETS.fox2, 0, book), fitted = fitting(PRESETS.fox2, book).join(',')
    let tick = 1, lit: string[] = []
    for (let attempt = 0; attempt < 40 && !lit.length; attempt++) {
      step(tick++, true) // a fresh hulk each attempt: a kill ends the attempt
      core.hulk(0, 'fa18c', rack, fitted)
      for (let frame = 0; frame < 60 && !lit.length && !out[9]; frame++) {
        burst(tick++)
        lit = masked(out[63], PRESETS.fox2, book)
      }
    }
    expect(lit.length).toBeGreaterThan(0)
    for (const name of lit) expect(name).toMatch(/^(9m|120c)/) // only a round on a rail burns there
    expect(out[62]).toBe(0) // no ownship model, no ownship fires
    // The bursts every frame leave a quarter of a second of rounds still
    // inbound, and one may yet light another round on a loaded rail: let them
    // land before asking what burns.
    for (let k = 0; k < 30; k++) step(tick++)
    const burning = masked(out[63], PRESETS.fox2, book)
    expect(burning).toEqual(expect.arrayContaining(lit))
    for (let k = 0; k < 30; k++) step(tick++)
    expect(masked(out[63], PRESETS.fox2, book)).toEqual(burning) // the motor burns on while the round is carried
    const gone = burning.reduce((m, name) => m - 2 ** book.stores[book.index.get(name)!].bit, rack)
    core.racks(0, gone, fitted)
    step(tick++)
    expect(out[63]).toBe(0) // the round has left the rail: nothing burns there
  }, 60000)

  // The ownship's engine fire feeds on its throttle and dies to the pilot's
  // drill (word 3: 1 port secured, 2 starboard, 4 the extinguisher). Neither
  // reached the cascade: progress cleared its output in the buffer it had read
  // its input into, so every fire starved at a zero throttle and the bottle
  // never fired.
  it("feeds the ownship's engine fire on the throttle and puts it out with the drill", () => {
    core.init(JSON.stringify({ aircraft: 'fa18c', environment: { seed: 1 }, world: { sea: 3 } }))
    core.level(0, 3000, 0, 0, -1, 200, 3000)
    let tick = 100000, alight = false
    for (let attempt = 0; attempt < 40 && !alight; attempt++) {
      step(tick++, true)
      for (let frame = 0; frame < 60 && !alight && !out[3]; frame++) {
        input.fill(0)
        input.set([1, 0, 3000, 250, 0, 0, -1, 0, 1, 0, 1, 0, 0, 0, 0, -200, 2, tick]) // the bandit's guns, from 250 m astern of us
        core.volley(sent, read)
        step(tick++)
        alight = out[0] > 0 || out[1] > 0
      }
    }
    expect(alight).toBe(true)
    const bay = out[0] > 0 ? 0 : 1, lit = out[bay]
    for (let k = 0; k < 30; k++) step(tick++)
    expect(out[bay]).toBeGreaterThan(lit) // fed at 0.8 throttle, it grows
    step(tick++, false, BANDIT, (bay === 0 ? 1 : 2) | 4) // that engine secured and the bottle into its bay
    expect(out[bay]).toBe(0)
  }, 60000)

  // fly says how many of each side's rounds are still in the air after the
  // step, the ownship's (word 31) and the bandit's (word 32): a joust the pilot
  // has lost waits on his, and gun rounds are the one thing he left flying that
  // the engine cannot see.
  // bomb_harm (#33) judges the burst bomb_fall leaves as the server judges a
  // match's: the bandit in its blast dies, the pilot's kill (words 4 and 7), the
  // pilot's jet far off is untouched (word 3 -1), and the burst spreads until it
  // is spent, its count the last word, where flight_bomb_harm reads it.
  it("kills the bandit in a bomb's blast and spreads the burst until it is spent", () => {
    core.init(JSON.stringify({ aircraft: 'fa18c', environment: { seed: 1 }, world: { sea: 3 } }))
    const book = resolve(JSON.parse(core.catalog('fa18c')) as { stores: Fitment[]; points: number; default: string[]; internal: number; empty: number })
    const strike = normalize({ '2': { fixture: 'pylon', stores: ['blu111'] } })
    core.stores(mask(strike, 0, book), fitting(strike, book).join(','))
    core.level(0, 300, 0, 0, -1, 200, 3000)
    step(1, true) // nothing left falling or spreading from the cases above
    expect(core.bomb_drop('blu1112', 1, 'off', 'instant', 'free')).toBe(true)
    const fell = new Float64Array(1 + 64 * 9), told = new Uint8Array(fell.buffer)
    let burst: { x: number; y: number; z: number } | null = null
    for (let frame = 0; frame < 60 * 20 && !burst; frame++) {
      core.bomb_fall(1 / 60, told)
      if (fell[0] === 1 && fell[8] === 1) burst = { x: fell[2], y: fell[3], z: fell[4] }
    }
    expect(burst).not.toBeNull()
    expect(fell[9]).toBe(0) // it met the sea, not a jet in the air (#44)
    core.hulk(0, 'fa18c', 0)
    const harm = () => {
      input.fill(0)
      input.set([1 / 60, 0, 1, burst!.x, burst!.y + 12, burst!.z, 1, 0, 0, 0, 0, 0, 0])
      core.bomb_harm(sent, read)
    }
    harm()
    expect([out[0], out[3], out[4], out[7], out[33]]).toEqual([0, -1, 1, 0, 1])
    expect(out[8]).toBeGreaterThan(0) // where the blast met the bandit, in its body frame
    for (let frame = 0; frame < 60 * 12 && out[33] > 0; frame++) harm()
    expect(out[33]).toBe(0)
  }, 60000)

  // EFUZ VT (delivery.ts 'proximity') through the built core: the bomb bursts
  // in the air, its own DSU-33's height over the sea (14 to 26 ft), where an
  // impact fuze meets it.
  it('bursts a bomb fuzed for proximity in the air over the sea', () => {
    core.init(JSON.stringify({ aircraft: 'fa18c', environment: { seed: 1 }, world: { sea: 3 } }))
    const book = resolve(JSON.parse(core.catalog('fa18c')) as { stores: Fitment[]; points: number; default: string[]; internal: number; empty: number })
    const strike = normalize({ '2': { fixture: 'pylon', stores: ['blu111'] }, '8': { fixture: 'pylon', stores: ['blu111'] } })
    core.stores(mask(strike, 0, book), fitting(strike, book).join(','))
    core.level(0, 300, 0, 0, -1, 200, 3000)
    step(1, true)
    const fell = new Float64Array(1 + 64 * 9), told = new Uint8Array(fell.buffer)
    const fall = (station: number, electronic: string) => {
      expect(core.bomb_drop(`blu111${station}`, station, 'off', electronic, 'free')).toBe(true)
      for (let frame = 0; frame < 60 * 20; frame++) {
        core.bomb_fall(1 / 60, told)
        if (fell[0] === 1 && fell[8] !== 0) return { fate: fell[8], height: fell[3], aloft: fell[9] }
      }
      return null
    }
    const struck = fall(2, 'instant')!, sensed = fall(8, 'proximity')!
    expect([struck.fate, struck.aloft, sensed.fate, sensed.aloft]).toEqual([1, 0, 1, 1])
    expect(sensed.height - struck.height).toBeGreaterThan(14 * 0.3048 - 0.05)
    expect(sensed.height - struck.height).toBeLessThan(26 * 0.3048 + 0.05)
  }, 60000)

  it("counts each side's rounds still in the air", () => {
    const fly = () => {
      input.fill(0)
      input.set([1 / 60, 1, 1, BANDIT.x, BANDIT.y, BANDIT.z, 1, 0, 0, 0, 0, 0, -200])
      core.fly(sent, read)
    }
    const volley = (shooter: number, z: number, tick: number) => {
      input.fill(0)
      input.set([shooter, 0, 3000, z, 0, 0, 1, 0, 1, 0, 1, 0, 0, 0, 0, 200, 2, tick]) // fired north, away from the bandit
      core.volley(sent, read)
    }
    for (let k = 0; k < 600; k++) fly() // whatever the cases above left flying comes down
    expect([out[31], out[32]]).toEqual([0, 0])
    volley(0, 5000, 200000)
    fly()
    expect([out[31], out[32]]).toEqual([2, 0])
    volley(1, 9000, 200001)
    fly()
    expect([out[31], out[32]]).toEqual([2, 2])
    for (let k = 0; k < 600; k++) fly()
    expect([out[31], out[32]]).toEqual([0, 0])
  }, 60000)

  // Word 60 is how long since the pilot last damaged the bandit, -1 if he never
  // has: the client credits the bandit's fall to him inside the minute a
  // match's server gives its killer.
  it('says how long since the pilot last damaged the bandit', () => {
    let tick = 300000
    step(tick++, true)
    core.hulk(0, 'fa18c', 0)
    step(tick++)
    expect(out[60], 'never damaged').toBe(-1)
    for (let frame = 0; frame < 120 && out[60] < 0; frame++) burst(tick++)
    expect(out[60]).toBeGreaterThanOrEqual(0)
    for (let k = 0; k < 120; k++) step(tick++) // every round of the bursts has landed or gone by
    const settled = out[60]
    for (let k = 0; k < 60; k++) step(tick++)
    expect(out[60] - settled, 'a second of the cascade').toBeCloseTo(1, 6)
    expect(out[60]).toBeGreaterThanOrEqual(2)
    step(tick++, true)
    core.hulk(0, 'fa18c', 0)
    step(tick++)
    expect(out[60], 'a fresh bandit').toBe(-1)
  }, 60000)

  // progress writes nine words for each of six hulks into its 64, and the 24
  // past them, free flight's drones and tanker, answer to wounds instead: a used
  // hulk that indexed off the buffer faulted the core, and the client read the
  // last frame's fires and kills.
  it('rigs the six hulks the progress words hold and the 24 it reports apart, and steps all it rigs', () => {
    const rigged = Array.from({ length: 32 }, (_, i) => core.hulk(i, 'fa18c', 0))
    expect(rigged).toEqual([...Array(30).fill(true), false, false])
    input.fill(0)
    input.set([0.8, 50000, 0, 0])
    expect(core.progress(sent, read)).toBeFalsy() // a fault would come back as its message
    step(50001, true)
    core.hulk(0, 'fa18c', 0)
  })

  // In a mission open to air-to-ground (words 18 of volley and 14 of fly) a
  // round lives long enough for a jet to fly into its own, and strikes the jet
  // that fired it once clear of its gun; progress says how long since each jet
  // last hurt itself, the ownship's at 61 and the bandit's at 64.
  describe('a mission open to air-to-ground', () => {
    // flush flies every round still in the air down, long-lived ones included
    const flush = (tick: number) => {
      for (let k = 0; k < 2700; k++) {
        input.fill(0)
        input.set([1 / 60, 1, 0])
        core.fly(sent, read)
      }
      step(tick, true)
      core.hulk(0, 'fa18c', 0)
      step(tick + 1)
    }
    // fire sweeps bursts from 1,600 m astern of a jet up through the drop the
    // rounds take on the way, so that some arrive, at least a second old: sixteen
    // rounds a frame, since from there its wings are thin plates seen edge-on
    const fire = (shooter: number, jet: { x: number; y: number; z: number }, ground: number, tick: number) => {
      for (let frame = 0; frame < 60; frame++) {
        const e = frame * 0.0004
        input.fill(0)
        input.set([shooter, jet.x, jet.y, jet.z + 1600, 0, Math.sin(e), -Math.cos(e), 0, Math.cos(e), Math.sin(e), 1, 0, 0, 0, 0, -200, 16, tick + frame, ground])
        core.volley(sent, read)
        step(tick + frame, false, BANDIT, 0, ground)
      }
      for (let k = 0; k < 180; k++) step(tick + 60 + k, false, BANDIT, 0, ground) // the last of them arrive
    }

    beforeAll(() => {
      core.init(JSON.stringify({ aircraft: 'fa18c', environment: { seed: 1 }, world: { sea: 3 } }))
      core.level(0, 3000, 0, 0, -1, 200, 3000)
    })

    it("lets the bandit's own rounds strike it, and says so apart from the pilot's", () => {
      flush(400000)
      fire(1, BANDIT, 1, 400010)
      expect(out[64], "the bandit's own").toBeGreaterThanOrEqual(0)
      expect(out[60], "not the pilot's").toBe(-1)
      expect(out[61], 'the pilot untouched').toBe(-1)
      flush(410000)
      fire(1, BANDIT, 0, 410010)
      expect(out[64], 'any other mission').toBe(-1)
    }, 120000)

    it("lets the pilot's own rounds strike him", () => {
      const pilot = { x: 0, y: 3000, z: 0 }
      flush(420000)
      fire(0, pilot, 1, 420010)
      expect(out[61], 'his own').toBeGreaterThanOrEqual(0)
      expect(out[64], 'the bandit untouched').toBe(-1)
      flush(430000)
      fire(0, pilot, 0, 430010)
      expect(out[61], 'any other mission').toBe(-1)
    }, 120000)

    // Word 27 is the closest the pilot's burst came to the bandit when it
    // missed, -1 when nothing came near: the bandit's own rounds going by are
    // not his miss.
    it("measures the pilot's near misses, never the bandit's own rounds going by", () => {
      const passing = (shooter: number, tick: number) => {
        flush(tick)
        input.fill(0)
        input.set([shooter, 25, BANDIT.y, BANDIT.z + 1600, 0, 0, -1, 0, 1, 0, 1, 0, 0, 0, 0, -200, 2, tick + 10, 1]) // 25 m wide of it
        core.volley(sent, read)
        let nearest = -1
        for (let k = 0; k < 180; k++) {
          input.fill(0)
          input.set([1 / 60, 1, 1, BANDIT.x, BANDIT.y, BANDIT.z, 1, 0, 0, 0, 0, 0, -200, tick + 10, 1])
          core.fly(sent, read)
          if (out[27] >= 0) nearest = out[27]
        }
        return nearest
      }
      expect(passing(0, 460000), "the pilot's").toBeGreaterThanOrEqual(0)
      expect(passing(1, 470000), "the bandit's own").toBe(-1)
    }, 120000)

    it('keeps its rounds in the air past the four seconds of any other', () => {
      flush(440000)
      for (const ground of [0, 1]) {
        input.fill(0)
        input.set([0, 0, 3000, 5000, 0, 0, 1, 0, 1, 0, 1, 0, 0, 0, 0, 200, 2, 440010 + ground, ground]) // fired north, away from both jets
        core.volley(sent, read)
      }
      for (let k = 0; k < 300; k++) {
        input.fill(0)
        input.set([1 / 60, 1, 0])
        core.fly(sent, read)
      }
      expect(out[31], 'five seconds on').toBe(2)
      flush(450000)
    }, 120000)
  })

  // The client names every store a slot can hang as the core does, on the
  // station the core puts it: a name the core cannot place hangs nothing, and
  // a bomb the core cannot resolve never leaves its rack. Every slot a station
  // can legally hold is walked, each fixture it takes and each store each
  // point accepts, not only what the setup offers: the setup offers no bomb.
  it("names every store a slot can hang as the core's catalogue does", () => {
    const book = resolve(JSON.parse(core.catalog('fa18c')) as { stores: Fitment[]; points: number; default: string[]; internal: number; empty: number })
    const named = new Set<string>()
    for (let station = 1; station <= 9; station++)
      for (const fixture of fixtures(station)) {
        let slots: string[][] = [[]]
        for (let point = 0; point < places(station, fixture); point++)
          slots = slots.flatMap((held) => options(station, fixture, undefined, point).map((store) => [...held, store]))
        for (const stores of slots)
          for (const name of entries(station, { fixture, stores })) {
            const row = book.index.get(name)
            expect(row, `station ${station} ${fixture} [${stores.join(', ')}]: ${name}`).toBeDefined()
            expect(book.stores[row!].station, name).toBe(station)
            named.add(name)
          }
      }
    for (let station = 1; station <= 9; station++)
      for (const o of outcomes(station))
        for (const name of entries(station, o.slot)) expect(named, `the setup's ${o.id} on station ${station}: ${name}`).toContain(name)
    expect([...named].filter((name) => name.startsWith('blu111')).sort(), 'a bomb on each wing pylon, and a pair on its twin rack').toEqual(['2', '3', '7', '8'].flatMap((n) => [`blu111${n}`, `blu111${n}c`, `blu111${n}d`]))
    expect(named, 'the outboard pylons').toContain('pylon2')
    expect(named).toContain('pylon8')
    expect(named.size, 'distinct entries').toBeGreaterThanOrEqual(48)
    expect(book.default).toEqual(['9m1', '9m9'])
  })

  // The mask attaches only what the fitting hangs: tanks set by their bits
  // alone hang nothing on the bare jet, and the same bits with the fitting
  // that hangs them cost the cruise its drag and weight.
  it('hangs the stores the fitting names, and only those', () => {
    const book = resolve(JSON.parse(core.catalog('fa18c')) as { stores: Fitment[]; points: number; default: string[]; internal: number; empty: number })
    const tanked = { ...PRESETS.gun, 3: { fixture: 'pylon', stores: ['tank'] }, 5: { fixture: 'pylon', stores: ['tank'] }, 7: { fixture: 'pylon', stores: ['tank'] } }
    const flow = (bits: number, fitted?: number[]) => {
      core.init(JSON.stringify({ aircraft: 'fa18c', environment: { seed: 1 }, world: { sea: 3 } }))
      core.level(0, 6000, 0, 0, -1, 200, 3000)
      core.stores(bits, fitted?.join(','))
      return core.cruise(6000, 0.8)[0]
    }
    const clean = flow(mask(PRESETS.gun, 0, book))
    expect(clean).toBeGreaterThan(0)
    expect(flow(mask(tanked, 0, book)), 'the bits alone').toBe(clean)
    expect(flow(mask(tanked, 0, book), fitting(tanked, book)), 'the bits with their fitting').toBeGreaterThan(clean * 1.05)
    const wrong = fitting(tanked, book).map((kind) => (kind < 0 ? kind : 99))
    expect(flow(mask(tanked, 0, book), wrong), 'a fitting naming stores the airframe has not got').toBe(clean)
    expect(flow(mask(tanked, 0, book), [...fitting(tanked, book), -1]), 'a fitting for more points than the airframe has').toBe(clean)
  })

  it('takes the rockets a pod has fired off the jet\'s weight, and all of them back with a full one', () => {
    const book = resolve(JSON.parse(core.catalog('fa18c')) as { stores: Fitment[]; points: number; default: string[]; internal: number; empty: number })
    const pods = (gone: number[]) => normalize({ 2: { fixture: 'bru33', stores: ['lau61', 'lau61'], spent: gone.slice(0, 2) }, 8: { fixture: 'bru33', stores: ['lau61', 'lau61'], spent: gone.slice(2) } })
    core.init(JSON.stringify({ aircraft: 'fa18c', environment: { seed: 1 }, world: { sea: 3 } }))
    core.level(0, 6000, 0, 0, -1, 200, 3000)
    const flow = (gone: number[], named = true) => {
      const load = pods(gone)
      core.stores(mask(load, 0, book), fitting(load, book).join(','), named ? spent(load, book).join(',') : undefined)
      return core.cruise(6000, 0.7)[0]
    }
    const full = flow([0, 0, 0, 0]), some = flow([19, 0, 19, 0]), empty = flow([19, 19, 19, 19])
    expect(empty).toBeGreaterThan(0)
    expect(some).toBeLessThan(full * 0.998)
    expect(empty).toBeLessThan(some * 0.998)
    expect(flow([19, 19, 19, 19], false), 'a call naming none').toBe(full)
    expect(core.bomb_drop('lau612c', 1, 'nose', 'off', 'free'), 'the client\'s name for the entry').toBe(true)
  })

  // A round burns where the fitting hangs one: the bandit's hulk carries the
  // fit its rig hands it, and the ownship's geometry follows a refit made in
  // flight, so a round on a wing rail, not only a wingtip's, can catch fire.
  it("lights the rounds a jet's fitting hangs, beyond its wingtips", () => {
    const book = resolve(JSON.parse(core.catalog('fa18c')) as { stores: Fitment[]; points: number; default: string[]; internal: number; empty: number })
    const tips = new Set(['9m1', '9m9'])
    const rack = mask(PRESETS.fox2, 0, book), fitted = fitting(PRESETS.fox2, book).join(',')
    let tick = 600000
    const bandit = (rig: () => void) => {
      let wing: string[] = []
      for (let attempt = 0; attempt < 120 && !wing.length; attempt++) {
        step(tick++, true)
        rig()
        for (let frame = 0; frame < 60 && !wing.length && !out[9]; frame++) {
          burst(tick++)
          wing = masked(out[63], PRESETS.fox2, book).filter((name) => !tips.has(name))
        }
      }
      return wing
    }
    expect(bandit(() => core.hulk(0, 'fa18c', rack, fitted)).length, "the bandit's wing rounds, rigged fitted").toBeGreaterThan(0)
    expect(bandit(() => { core.hulk(0, 'fa18c', rack); core.racks(0, rack, fitted) }).length, "the bandit's wing rounds, refitted on its racks").toBeGreaterThan(0)
    core.init(JSON.stringify({ aircraft: 'fa18c', environment: { seed: 1 }, world: { sea: 3 } }))
    core.level(0, 3000, 0, 1, 0, 200, 3000) // flying east, side-on to the bursts from the south, as the hulk sits
    const bare = normalize({ 1: { fixture: 'rail', stores: ['9m'] }, 9: { fixture: 'rail', stores: ['9m'] } })
    core.stores(mask(bare, 0, book), fitting(bare, book).join(','))
    const fire = () => {
      input.fill(0)
      input.set([1, 0, 3000, 250, 0, 0, -1, 0, 1, 0, 1, 0, 0, 0, 0, -200, 2, tick]) // the bandit's guns, from 250 m off our beam
      core.volley(sent, read)
      step(tick++)
    }
    fire() // the bare jet's geometry is built
    core.stores(rack, fitted)
    let own: string[] = []
    for (let attempt = 0; attempt < 120 && !own.length; attempt++) {
      step(tick++, true)
      for (let frame = 0; frame < 60 && !own.length && !out[3]; frame++) {
        fire()
        own = masked(out[62], PRESETS.fox2, book).filter((name) => !tips.has(name))
      }
    }

    expect(own.length, "the ownship's wing rounds, refitted in flight").toBeGreaterThan(0)
  }, 120000)
})
