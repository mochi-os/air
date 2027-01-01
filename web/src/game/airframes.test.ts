// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import * as THREE from 'three'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { arm, DEFAULT_CONFIG, rearm, seedStart, tag, untag } from '../lib/config'
import { absorb } from '../lib/config-persist'
import { BORE } from './a10c-hud'
import data from './airframes.json'
import { aboard, airframe, ashore, known, opens, signature, STANDARD, type Airframe } from './airframes'
import { parts, rounds as hang_rounds, type Carriage } from './hang'
import * as stores from './stores'

// The stores, gun and saved loadouts of an aircraft that is not the standard
// one: `bay` is made up, with a bay of two missiles, a bay of one, a wing
// station for a tank or a missile on either side, and no gun; `copy` is the
// F/A-18C under another name, which takes the general rules in place of the
// tables written out for it.
const sheets = (data as unknown as { aircraft: Record<string, Airframe> }).aircraft
const wing = (station: number) => ({
  fixtures: [
    { name: '' },
    { name: 'pylon', hardware: [`pylon${station}`], places: [{ tank: [`tank${station}`], '120c': [`120c${station}`] }] },
  ],
})
const BAY: Airframe = {
  released: false,
  seat: true,
  fuel: 12000,
  units: { fuel: 'lb', weight: 'lb', distance: 'nm' },
  gun: null,
  cartridges: 40,
  start: { altitude: 3000, speed: 90 },
  carrier: false,
  hook: false,
  refuel: 'probe',
  stores: {
    stations: [
      { fixtures: [{ name: 'bay', ejector: true, places: [{ '120c': ['120c1a'] }, { '120c': ['120c1b'] }] }] },
      { fixed: true, fixtures: [{ name: 'side', places: [{ '9m': ['9m2'] }] }] },
      wing(3),
      wing(4),
    ],
    heaters: [[2]],
    radars: [[1], [3, 4]],
    fits: {
      guns: {},
      fox2: { 2: { fixture: 'side', stores: ['9m'] } },
      open: { 1: { fixture: 'bay', stores: ['120c', '120c'] }, 2: { fixture: 'side', stores: ['9m'] } },
    },
    standard: { 2: { fixture: 'side', stores: ['9m'] } },
  },
  across: [0, 0, -3, 3],
  radar: { range: 150000, gimbal: 1, tilt: 1, beam: 0.05, sweep: 2 },
  signature: { beam: 0.8, nose: 0.6, tail: 0.1, still: 0.5 },
  echoes: { tank3: 1, tank4: 1, '120c3': 0.1, '120c4': 0.1, pylon3: 0.2, pylon4: 0.2 }, // the bays' own missiles add nothing
}
beforeAll(() => {
  sheets.bay = BAY
  sheets.copy = sheets[STANDARD]
})
afterAll(() => {
  delete sheets.bay
  delete sheets.copy
})
const FULL = { 1: { fixture: 'bay', stores: ['120c', '120c'] }, 2: { fixture: 'side', stores: ['9m'] }, 3: { fixture: 'pylon', stores: ['tank'] }, 4: { fixture: 'pylon', stores: ['120c'] } }

describe('an aircraft read by its own sheet', () => {
  it('is the standard one where the name is not known, an own key of the catalogue alone', () => {
    expect(airframe('unheard')).toBe(airframe(STANDARD))
    expect([known('toString'), known('bay'), known(3)]).toEqual([false, true, false])
  })

  it('has its own stations, and drops what they do not take', () => {
    const lo = stores.normalize({ ...FULL, 2: { fixture: 'side', stores: ['120c'] }, 9: { fixture: 'rail', stores: ['9m'] } }, 'bay')
    expect(Object.keys(lo)).toEqual(['1', '2', '3', '4'])
    expect(lo['2']).toEqual({ fixture: 'side', stores: [''] })
    expect(stores.normalize({}, 'bay')['1']).toEqual({ fixture: 'bay', stores: ['', ''] })
  })

  it('has a signature, as a tanker nobody flies has, larger than a fighter\'s; a kind not known has the standard aircraft\'s', () => {
    const tanker = signature('kc30a')
    expect(tanker).toEqual((data as unknown as { tankers: Record<string, unknown> }).tankers.kc30a)
    expect([signature('bay'), signature('nothing')]).toEqual([BAY.signature, sheets[STANDARD].signature])
    for (const side of ['beam', 'nose', 'tail', 'still'] as const) expect(tanker[side], side).toBeGreaterThan(0)
    expect(tanker.beam).toBeGreaterThan(signature(STANDARD).beam)
  })

  it('adds what it still carries outside to its signature, and nothing from its bays', () => {
    const jet: stores.Rails = { aircraft: 'bay', loadout: stores.normalize(FULL, 'bay') } // a tank on 3 and a missile on 4, on their pylons
    expect(stores.laden(jet)).toBeCloseTo(1.5, 9)
    jet.amraam = 1 // both of the bay's away: the pylon's is the last
    expect(stores.laden(jet)).toBeCloseTo(1.5, 9)
    jet.amraam = 0
    expect(stores.laden(jet)).toBeCloseTo(1.4, 9)
    jet.loadout = stores.normalize({ ...FULL, 3: { fixture: '', stores: [] } }, 'bay')
    expect(stores.laden(jet), 'the tank and its pylon gone').toBeCloseTo(0.2, 9)
    expect(stores.laden({ loadout: stores.standard() }), 'the standard aircraft\'s signature counts its stores').toBe(0)
  })

  it('fires, ejects and jettisons by its own stations', () => {
    const lo = stores.normalize(FULL, 'bay')
    expect(stores.rounds(lo, 'bay').map((r) => r.name)).toEqual(['9m2'])
    expect(stores.amraams(lo, 'bay')).toEqual(['120c1a', '120c1b', '120c4'])
    expect(['120c1a', '120c4'].map((name) => stores.eject(lo, name, 'bay'))).toEqual([true, false])
    expect([1, 2, 3, 4, 5].map((station) => stores.throws(station, 'bay'))).toEqual([true, false, true, true, false])
    expect(stores.jettison(lo, 2, 'rack', 'bay')).toEqual(lo) // a fixed station lets nothing go
    expect(stores.jettison(lo, 3, 'rack', 'bay')['3']).toEqual({ fixture: '', stores: [] })
    expect(stores.sequence({ aircraft: 'bay', loadout: lo }).amraams).toEqual(['120c1a', '120c1b', '120c4'])
    expect(stores.limits('bay')).toEqual({})
  })

  it('starts from the fits its bot flies and its own fuel, and stands bare as the server grants it', () => {
    const { presets, fuel, full, recovery } = stores.setup('bay')
    expect(presets.fox3).toEqual(stores.bots('open', 'bay'))
    expect(stores.rounds(presets.fox2, 'bay')).toHaveLength(1)
    expect([full, fuel.gun, recovery]).toEqual([26500, 26500, 10600])
    expect(stores.standard('bay')['2']).toEqual({ fixture: 'side', stores: ['9m'] })
    expect(stores.setup(STANDARD)).toEqual({ presets: stores.PRESETS, fuel: stores.FUEL, full: 10800, recovery: 4500 })
  })

  it('starts on the runway in place of a start aboard the carrier, where it does not work from her', () => {
    const hers = ['carrier', 'deck', 'groove', 'case1', 'case2', 'case3', 'landing'], ours = ['air', 'runway', 'apron', 'final', '']
    expect([hers.map(aboard), ours.map(aboard)]).toEqual([hers.map(() => true), ours.map(() => false)])
    expect([...hers, ...ours].map((start) => ashore(start, 'bay'))).toEqual([...hers.map(() => 'runway'), ...ours])
    expect([...hers, ...ours].map((start) => ashore(start, STANDARD))).toEqual([...hers, ...ours])
    expect(ashore('carrier')).toBe('carrier') // the standard aircraft's, unnamed
    sheets.run = { ...BAY, carrier: true } // one that lands on her without a hook: her takeoff run, or parked
    expect([...hers, ...ours].map((start) => ashore(start, 'run'))).toEqual(['carrier', 'deck', ...hers.slice(2).map(() => 'carrier'), ...ours])
    delete sheets.run
  })

  it('opens a flight no higher or faster than its own start, and one without limits where it is asked', () => {
    expect(opens('bay', 4572, 220)).toEqual({ altitude: 3000, speed: 90 })
    expect(opens('bay', 1524, 80)).toEqual({ altitude: 1524, speed: 80 })
    expect(opens(undefined, 12000, 300)).toEqual({ altitude: 12000, speed: 300 })
  })

  it('offers each station every slot it can hold, mixes hidden, each read back as itself', () => {
    for (const station of [1, 2, 3, 4])
      for (const choice of stores.outcomes(station, true, 'bay')) {
        expect(stores.normalize({ [station]: choice.slot }, 'bay')[String(station)]).toEqual(choice.slot)
        expect(stores.outcome(station, choice.slot, 'bay')).toBe(choice.id)
      }
    const bay = stores.outcomes(1, false, 'bay')
    expect(bay.filter((o) => !o.hidden).map((o) => o.id)).toEqual(['', 'bay:120c+120c'])
    expect(bay.filter((o) => o.hidden)).toHaveLength(2)
    expect(bay.map((o) => stores.family(o.id)).sort()).toEqual(['', 'missiles', 'missiles', 'missiles'])
  })

  it('covers by the general rules every slot the F/A-18C’s own table offers', () => {
    for (let station = 1; station <= 9; station++) {
      const general = new Set(stores.outcomes(station, true, 'copy').map((o) => JSON.stringify(o.slot)))
      for (const own of stores.outcomes(station, true)) expect(general, `station ${station} ${own.id}`).toContain(JSON.stringify(own.slot))
    }
  })
})

describe('the model of an aircraft that is not the standard one', () => {
  const carriage: Carriage = {
    aircraft: 'bay',
    parts: {
      '120c1a': { round: { part: 'arm_1a', kind: 'aim120c' }, parts: ['arm_1a'] },
      '120c1b': { round: { part: 'arm_1b', kind: 'aim120c' }, parts: ['arm_1b'] },
      pylon3: { parts: ['pylon_3'] },
      tank3: { parts: ['tank_3'] },
    },
  }
  it('hangs its stores on the parts its points file names', () => {
    const lo = stores.normalize(FULL, 'bay')
    expect(hang_rounds(1, lo['1'], carriage)).toEqual([{ name: '120c1a', part: 'arm_1a', kind: 'aim120c' }, { name: '120c1b', part: 'arm_1b', kind: 'aim120c' }])
    expect(parts(1, lo['1'], false, carriage)).toEqual(['arm_1a', 'arm_1b'])
    expect(parts(3, lo['3'], false, carriage)).toEqual(['pylon_3', 'tank_3'])
    expect(hang_rounds(4, lo['4'], carriage)).toEqual([]) // an entry its points file leaves out hangs nothing
  })
})

describe('the loadouts kept for each aircraft', () => {
  it('names the standard one’s by the start alone, as saves before there was another did', () => {
    expect([tag(STANDARD, 'bvr'), tag('bay', 'bvr')]).toEqual(['bvr', 'bay:bvr'])
    expect(untag('bvr')).toEqual({ kind: STANDARD, start: 'bvr' })
    expect(untag('bay:free')).toEqual({ kind: 'bay', start: 'free' })
    expect(['fa18c:bvr', 'gone:bvr', 'bay:toString', 'bay', '', 3, undefined].map(untag)).toEqual(Array(7).fill(null))
  })

  it('keeps each aircraft’s through a change to the other and back', () => {
    const hornet = { ...DEFAULT_CONFIG, fuel: 7000 }
    const other = rearm(hornet, true, 'free', 'bay')!
    expect([other.armed, other.fuel]).toEqual(['bay:free', 26500])
    expect(Object.keys(other.stores)).toEqual(['1', '2', '3', '4'])
    expect(rearm(other, true, 'free', 'bay')).toBeNull()
    const back = arm({ ...other, fuel: 9000 }, 'free')
    expect([back.armed, back.fuel, back.stores]).toEqual(['free', 7000, hornet.stores])
    expect(arm(back, 'free', 'bay').fuel).toBe(9000)
  })

  it('reads a save back with each loadout its own aircraft’s, and none of an aircraft it does not know', () => {
    const saved = { ...DEFAULT_CONFIG, stores: FULL, fuel: 9000, armed: 'bay:bvr', loadouts: { free: { stores: { 1: { fixture: 'rail', stores: ['9m'] } }, fuel: 5000, chaff: null }, 'bay:merge': { stores: FULL, fuel: -1, chaff: 4 }, 'gone:free': { stores: FULL, fuel: 1, chaff: null } } }
    const read = absorb(saved as never)
    expect([read.armed, read.stores]).toEqual(['bay:bvr', stores.normalize(FULL, 'bay')])
    expect(Object.keys(read.loadouts)).toEqual(['free', 'bay:merge'])
    expect(Object.keys(read.loadouts.free!.stores)).toHaveLength(9)
    expect(read.loadouts['bay:merge']).toEqual({ stores: stores.normalize(FULL, 'bay'), fuel: 26500, chaff: 4 }) // a fuel that is no load takes the preset's
  })

  it('seeds a start’s fuel from the aircraft’s own figures', () => {
    const config = { ...DEFAULT_CONFIG, stores: stores.setup('bay').presets.fox2 }
    expect(seedStart(config, 'runway', 'bay').fuel).toBe(26500)
    expect(seedStart(config, 'final', 'bay').fuel).toBe(10600)
    expect(seedStart(DEFAULT_CONFIG, 'final').fuel).toBe(4500)
  })
})

describe('the gun a jet carries', () => {
  const engine = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
  const lift = (name: string) => {
    const start = engine.indexOf(`\nfunction ${name}(`)
    expect(start, name).toBeGreaterThan(-1)
    const next = /\n(?:function|const|let|\/\/|if\()/.exec(engine.slice(start + 1))
    return engine.slice(start, start + 1 + (next?.index ?? engine.length))
  }
  const run = (gun: unknown, st: Record<string, unknown>, frames: { dt: number; held: boolean }[]) =>
    new Function('own', 'st', 'frames', 'stores_entries', 'THREE', 'world_up', `
      const airframe=()=>({ gun:own }), gun={}, tracers={ px:[],py:[],pz:[],vx:[],vy:[],vz:[],ttl:[],life:[],r:[],g:[],b:[],drag:[] }, cfg={ tracers:true }, ownship=null;
      let count=0; const pool_spawn=()=>count++, gun_port=()=>({ x:0, y:0, z:0 }), gun_trail=()=>{}, cheat=()=>false;
      ${/\nconst NO_GUN=[^\n]*\n/.exec(engine)?.[0] ?? ''} ${lift('cannon')} ${lift('gun_line')} ${lift('belt')} const _fire_line=new THREE.Vector3(); ${lift('fire_gun')}
      const full=belt(st); st.rounds=full;
      const fired=frames.map(f=>fire_gun(st,null,'k',f.dt,f.held)); return { full, fired, drag:tracers.drag, speed:Math.hypot(tracers.vx[0]||0,tracers.vy[0]||0,tracers.vz[0]||0), down:-(tracers.vy.reduce((a,b)=>a+b,0)/tracers.vx.reduce((a,b)=>a+b,0)) };`)(gun, st, frames, stores.entries, THREE, new THREE.Vector3(0, 1, 0)) as { full: number; fired: number[]; drag: number[]; speed: number; down: number }
  const jet = (more = {}) => ({ fwd: { x: 1, y: 0, z: 0 }, velx: 0, vely: 0, velz: 0, ...more })
  const pull = (n: number, dt = 0.1) => Array.from({ length: n }, () => ({ dt, held: true }))

  it('fires at its own rate and speed, from its own belt', () => {
    const hornet = run(airframe(STANDARD).gun, jet(), pull(3))
    expect([hornet.full, hornet.drag[0]]).toEqual([578, 2600])
    expect(hornet.fired.reduce((a, b) => a + b)).toBeGreaterThanOrEqual(29)
    expect(Math.abs(hornet.speed - 1050)).toBeLessThan(10)
    const slow = run({ rounds: 5, rate: 25, muzzle: 800, drag: 3000, door: 0, store: '' }, jet(), pull(20))
    expect(slow.fired.reduce((a, b) => a + b)).toBeLessThanOrEqual(6)
    expect(slow.fired.slice(-3)).toEqual([0, 0, 0]) // dry
    expect(slow.drag[0]).toBe(3000)
  })

  it('fires along its barrels, which the A-10C’s point below its nose, where its head-up display draws their cross', () => {
    const gun = airframe('a10c').gun!
    expect(gun.depression).toBe(BORE)
    expect(run(gun, jet(), pull(200)).down).toBeCloseTo(Math.tan(BORE), 3)
    expect(run({ ...gun, depression: undefined }, jet(), pull(200)).down).toBeCloseTo(0, 3)
    expect(run(gun, jet({ up: { x: 0, y: -1, z: 0 } }), pull(200)).down).toBeCloseTo(-Math.tan(BORE), 3) // on its back they point up
  })

  it('never fires on an aircraft without one', () => {
    expect(run(null, jet(), pull(5))).toMatchObject({ full: 0, fired: [0, 0, 0, 0, 0] })
  })

  it('waits for its door each time the trigger is pulled', () => {
    const gun = { rounds: 100, rate: 50, muzzle: 1000, drag: 2600, door: 0.25, store: '' }
    const { fired } = run(gun, jet(), [...pull(5), { dt: 0.1, held: false }, ...pull(4)])
    expect(fired.map((n) => n > 0)).toEqual([false, false, false, true, true, false, false, false, false, true])
  })

  it('has no rounds without the pod it comes in', () => {
    const gun = { rounds: 220, rate: 55, muzzle: 1000, drag: 2600, door: 0, store: 'tank3' }
    expect(run(gun, jet({ aircraft: 'bay', loadout: stores.normalize({}, 'bay') }), pull(1)).full).toBe(0)
    expect(run(gun, jet({ aircraft: 'bay', loadout: stores.normalize(FULL, 'bay') }), pull(1)).full).toBe(220)
  })
})
