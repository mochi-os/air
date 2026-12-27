// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { Trail } from './trail'

// Contrails: where the air is cold enough a running engine leaves a trail
// (trail.ts draws it). The band follows the core's standard atmosphere and
// each engine's power; the trail outlives the jet that laid it. engine.ts
// cannot be imported (WebGL at module scope), so the functions are lifted out
// of the source and run against stand-ins.
const source = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')

// lift cuts one top-level function out of the source: from its head to the
// next line that starts at column 0 (the bodies are tab-indented).
function lift(name: string): string {
  const start = ((at: number) => (at >= 0 ? at : source.search(new RegExp(`\\n(?:const|let) ${name}=`)) + 1))(source.indexOf(`function ${name}(`)) // a function, or a scratch record declared on a line of its own
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}

const FEET = 0.3048
const air = new Function(`${lift('contrail_air')}\nreturn contrail_air;`)() as (y: number) => number
const band = new Function(`${lift('contrail_air')}\n${lift('contrail_band')}\nreturn contrail_band;`)() as (
  y: number, spool: number, reheat: number, time: number, seed: number) => { strength: number; life: number }

describe('the air', () => {
  it('is the standard atmosphere the core flies: 15 °C at the sea, -40 near 28,000 ft, isothermal above the tropopause', () => {
    expect(air(0)).toBeCloseTo(15, 6)
    expect(air(8462)).toBeCloseTo(-40, 1)
    expect(air(11000)).toBeCloseTo(-56.5, 6)
    expect(air(15000)).toBeCloseTo(-56.5, 6)
    expect(air(-50)).toBeCloseTo(15, 6)
  })
})

describe('the band', () => {
  it('forms nothing at the BVR block and a full trail at military power well inside the band', () => {
    expect(band(20000 * FEET, 1, 0, 0, 0).strength).toBe(0)
    expect(band(9500, 1, 0, 0, 0)).toEqual({ strength: 1, life: 300 })
  })

  it('needs colder air in burner: a jet that trails at military power inside the lower band thins in reheat', () => {
    const mil = band(9500, 1, 0, 0, 0).strength
    const burner = band(9500, 1, 1, 0, 0).strength
    expect(mil).toBe(1)
    expect(burner).toBeCloseTo(0.6875, 6) // threshold -44 against -46.75
    expect(band(8900, 1, 1, 0, 0).strength).toBe(0) // and nothing at all where military power still trails
    expect(band(8900, 1, 0, 0, 0).strength).toBeGreaterThan(0)
  })

  it('follows the engine: nothing from a dead one, a thin trail at idle', () => {
    expect(band(9500, 0, 0, 0, 0).strength).toBe(0)
    expect(band(9500, 0.3, 0, 0, 0).strength).toBeCloseTo(0.4, 6)
    expect(band(9500, 0.6, 0, 0, 0).strength).toBe(1)
  })

  it('comes and goes in the marginal band as the air along the track varies', () => {
    const seen = Array.from({ length: 80 }, (_, i) => band(8680, 1, 0, i * 0.25, 0.3).strength)
    expect(Math.min(...seen)).toBe(0)
    expect(Math.max(...seen)).toBeGreaterThan(0.7)
    expect(band(8700, 1, 0, 0, 0).strength).toBeCloseTo(0.3875, 6)
    // well inside the band the same pockets change nothing
    expect(Math.min(...Array.from({ length: 80 }, (_, i) => band(9800, 1, 0, i * 0.25, 0.3).strength))).toBe(1)
  })

  it("lasts five minutes anywhere the jet can reach: the dry air is above Midway's subtropical tropopause near 16 km, not ISA's 11 km", () => {
    expect(band(9500, 1, 0, 0, 0).life).toBe(300)
    expect(band(11000, 1, 0, 0, 0).life).toBe(300) // the ISA tropopause is a temperature convention, not this sky's humidity
    expect(band(41500 * FEET, 1, 0, 0, 0).life).toBe(300) // a burner climb tops out here and trails like it did at 33,000 ft
    expect(band(16000, 1, 0, 0, 0).life).toBe(155)
    expect(band(16500, 1, 0, 0, 0).life).toBe(10)
    expect(band(16500, 1, 0, 0, 0).strength).toBe(1) // cold enough: it still forms
  })
})

type Place = { x: number; y: number; z: number }
interface Jet { pos: Place; fwd: Place; velx: number; vely: number; velz: number; group: { visible: boolean }; spools?: number[]; reheats?: number[]; thrust?: number; reheat?: number; tanker?: boolean; pockets?: number[]; trails?: { contrail?: Trail } }
const jet = (y: number, extra: Partial<Jet> = {}): Jet => ({ pos: { x: 0, y, z: 0 }, fwd: { x: 1, y: 0, z: 0 }, velx: 200, vely: 0, velz: 0, group: { visible: true }, ...extra })
const nozzle = { x: -9.3, y: -0.37, z: 0.48 }, exit = { x: -4, y: -2, z: 9.4 }, wind = { x: 0, y: 0, z: 12 }
const HELD = ['trails', 'trail_of', 'trail_wind', '_trail_way', 'trail_lay', 'trails_age', 'CONTRAIL_ROOM', 'contrail_light', 'contrail_air', 'contrail_band', '_engines', 'contrail_engines', 'contrail_effects']

describe('every jet, every frame', () => {
  interface World { own: Jet; scene: THREE.Scene; trails: Set<{ owner: Jet; trail: Trail }>; run(): void; clock(t: number): void; crash(t: number): void; present(on: boolean): void }
  function world(own: Jet, bandit: Jet, remotes = new Map<number, Jet>()): World {
    const scene = new THREE.Scene()
    const made = new Function('THREE', 'Trail', 'ownship', 'bandit', 'remotes', 'air_scene', 'presented', 'body_offset', 'flight_wind', 'nozzle_at', 'TANKER_EXIT',
      `let sim_time=0, crash_t=0, presenting=true; const jets_all=()=>[...new Set([ownship,bandit,...remotes.values()])];\n${HELD.map(lift).join('\n')}
      return { trails, run:contrail_effects, clock:t=>{ sim_time=t; }, crash:t=>{ crash_t=t; }, present:on=>{ presenting=on; } };`)(
      THREE, Trail, own, bandit, remotes, scene, (st: Jet) => st.pos,
      (st: Jet, x: number, y: number, z: number, out: THREE.Vector3) => out.set(st.pos.x + x, st.pos.y + y, st.pos.z + z), () => wind, () => nozzle, exit) as Omit<World, 'own' | 'scene'>
    return { ...made, own, scene }
  }
  // fly steps the world for seconds of it, each jet given moving along x.
  function fly(w: World, from: number, seconds: number, jets = [w.own]) {
    for (let k = 1; k <= Math.round(seconds * 60); k++) { for (const j of jets) j.pos.x += j.velx / 60; w.clock(from + k / 60); w.run() }
    return from + seconds
  }
  const high = (extra: Partial<Jet> = {}) => jet(9800, { spools: [1, 1], reheats: [0, 0], ...extra })
  const low = (extra: Partial<Jet> = {}) => jet(3000, { spools: [1, 1], reheats: [0, 0], ...extra })

  it('leaves a mark every 0.15 s behind a jet inside the band, and none behind one below it', () => {
    const own = high(), bandit = low(), w = world(own, bandit)
    fly(w, 0, 3)
    const trail = own.trails!.contrail!
    expect(trail.marks).toBeGreaterThanOrEqual(19)
    expect(trail.marks).toBeLessThanOrEqual(21)
    expect([trail.mesh.visible, trail.mesh.parent]).toEqual([true, w.scene])
    expect(bandit.trails).toBeUndefined()
  })

  it('stands midway between the nozzles, half their distance to starboard, along the path through the air and in its wind', () => {
    const own = high(), w = world(own, low())
    fly(w, 0, 1)
    const { middle, half, way, wind: left, life } = own.trails!.contrail!.mark()
    expect([middle.x - own.pos.x, middle.y - own.pos.y, middle.z, half.x, half.y, half.z].map((n) => +n.toFixed(2))).toEqual([-9.3, -0.37, 0, 0, 0, 0.48])
    const across = Math.hypot(200, 12)
    expect([way.x, way.y, way.z].map((n) => +n.toFixed(4))).toEqual([200 / across, 0, -12 / across].map((n) => +n.toFixed(4)))
    expect([left.x, left.z, life]).toEqual([0, 12, 300])
  })

  it('reads each engine on its own: one shut down leaves one side of it', () => {
    const own = high({ spools: [1, 0] }), w = world(own, low())
    fly(w, 0, 1)
    const { port, starboard } = own.trails!.contrail!.mark()
    expect([port, starboard]).toEqual([1, 0])
  })

  it('trails the bandit and the remotes while they are shown, and skips a remote whose pose says it is dead', () => {
    const own = low(), bandit = high(), shown = jet(9800, { thrust: 0.9, reheat: 0 }), dead = jet(9800, { thrust: 0.9, reheat: 0, group: { visible: false } }) // a remote carries one pair from its pose
    fly(world(own, bandit, new Map([[1, shown], [2, dead]])), 0, 1)
    expect(bandit.trails!.contrail!.marks).toBeGreaterThan(4)
    expect(shown.trails!.contrail!.marks).toBeGreaterThan(4)
    expect([dead.trails, own.trails]).toEqual([undefined, undefined])
  })

  it("trails a tanker, at a cruise's power and from its own engines", () => {
    const tanker = jet(9800, { tanker: true })
    fly(world(low(), low(), new Map([[9, tanker]])), 0, 1)
    const { port, half } = tanker.trails!.contrail!.mark()
    expect([port, +half.z.toFixed(3)]).toEqual([1, 9.4])
  })

  it('stops when the ownship crashes but keeps the trail it left until its last mark is gone', () => {
    const own = high(), w = world(own, low())
    let t = fly(w, 0, 2)
    const trail = own.trails!.contrail!, laid = trail.marks
    w.crash(3)
    t = fly(w, t, 1)
    expect([trail.marks, trail.mesh.visible]).toEqual([laid, true])
    w.clock(301.5); w.run(); expect(trail.mesh.visible).toBe(true)
    w.clock(302.5); w.run(); expect(trail.mesh.visible).toBe(false)
    expect([w.trails.size, trail.mesh.parent]).toEqual([1, w.scene]) // kept for its next trail
  })

  it('closes a trail that stops with one last mark of no strength, then leaves nothing until the air is cold again', () => {
    const own = high(), w = world(own, low())
    let t = fly(w, 0, 1)
    const trail = own.trails!.contrail!
    own.pos.y = 3000
    t = fly(w, t, 1 / 60)
    const laid = trail.marks
    expect([trail.mark().port, trail.mark().starboard, trail.open]).toEqual([0, 0, false])
    t = fly(w, t, 2)
    expect(trail.marks).toBe(laid)
    own.pos.y = 9800
    fly(w, t, 1)
    expect(trail.marks).toBeGreaterThan(laid + 4)
    expect(own.trails!.contrail).toBe(trail)
  })

  it('leaves a mark only as one falls due while no frame is drawn', () => {
    const own = high(), w = world(own, low())
    const t = fly(w, 0, 1), trail = own.trails!.contrail!, at = trail.mark().time
    w.present(false)
    fly(w, t, 0.05); expect(trail.mark().time).toBe(at)
    fly(w, t + 0.05, 0.3); expect(trail.mark().time).toBeGreaterThan(at)
  })

  it('lets a trail outlive a remote that left, and lets go of it once it is gone', () => {
    const gone = jet(9800, { thrust: 0.9 }), remotes = new Map([[1, gone]]), w = world(low(), low(), remotes)
    let t = fly(w, 0, 1)
    const trail = gone.trails!.contrail!
    remotes.delete(1)
    t = fly(w, t, 1)
    expect([trail.mesh.visible, w.trails.size]).toEqual([true, 1])
    w.clock(t + 301); w.run()
    expect([w.trails.size, trail.mesh.parent]).toEqual([0, null])
  })
})

describe('the wiring', () => {
  it('runs the contrails after the gun effects each world step', () => {
    expect(source).toMatch(/\n\tif\(presenting\) gun_effects\(framed\);[^\n]*\n\tcontrail_effects\(\);/)
  })

  it('reads each engine\'s achieved power beside its reheat for the ownship and the bandit', () => {
    expect(source).toMatch(/\township\.spools=own_spools; own_spools\[0\]=out\[STATE\.engine\]\*\(1-Math\.min\(1,out\[STATE\.engine_harm\]\|\|0\)\); own_spools\[1\]=out\[STATE\.engine\+2\]\*\(1-Math\.min\(1,out\[STATE\.engine_harm\+1\]\|\|0\)\);/)
    expect(source.match(/bandit\.spools=\[w\[STATE\.engine\],w\[STATE\.engine\+2\]\]; bandit\.reheats=\[w\[STATE\.engine\+1\],w\[STATE\.engine\+3\]\];/g)).toHaveLength(2)
  })

  it('starts at the same nozzles the burner cones sit on', () => {
    expect(source).toMatch(/\nconst nozzle=\(\(\[x,y,z\]\)=>\(\{ x, y, z \}\)\)\(fa18c_points\.points\.nozzles\.right\.exit\);/)
    expect(source).toMatch(/ab\.position\.set\(nozzle\.x,nozzle\.y,side\*nozzle\.z\)/)
  })

  it('is lit by the time of day', () => {
    expect(source).toMatch(/contrail_light\.setHex\(p\.sunCol\)\.lerp\(new THREE\.Color\(0xffffff\),0\.5\)\.multiplyScalar\(Math\.pow\(ratio,1\/2\.2\)\);/)
  })

  it('shows the ownship\'s trail to the dev probe', () => {
    expect(source).toMatch(/contrail:ownship\.trails\?\.contrail&&sim_time<ownship\.trails\.contrail\.end\?ownship\.trails\.contrail\.marks:0,/)
  })
})
