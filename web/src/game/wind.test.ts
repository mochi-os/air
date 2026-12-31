// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it, vi } from 'vitest'
import { aim, GRAVITY, length, MUZZLE } from './pipper'
import { FRAGMENT, GUST, OCTAVES, ROLLING } from './ocean'
import { DAY, NIGHT } from './moon'
import { MISSILES } from './missiles'
import { seeker_break, seeker_sight, seeker_steer } from './seeker'
import { FRAME } from './radar'
import { amplitudes, bands, CASCADES, rough, ROUGH, TRADES } from './spectrum'
import { EVOLVE } from './waves'

// The sea and the clouds follow the weather's wind: the wind sea and its foam
// travel downwind, the long swell crosses them from the north-west, and the
// cloud streets lie along the wind and drift down it. engine.ts cannot be
// imported (WebGL at module scope), so the shader's own expressions are run
// from their source, with GLSL's vec2 standing in as {x, y}.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(
  process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)),
  'utf8'
)

type V = { x: number; y: number }
const DEGREE = Math.PI / 180
const vec2 = (x: number, y: number): V => ({ x, y })
// The compass bearing a world xz vector points toward: x east, z south.
const bearing = (v: V) => (Math.atan2(v.x, -v.y) / DEGREE + 360) % 360
// How far apart two bearings are, 0 to 180.
const apart = (a: number, b: number) => Math.abs(((a - b + 540) % 360) - 180)
const toward = (degrees: number) => vec2(Math.sin(degrees * DEGREE), -Math.cos(degrees * DEGREE))

// lift cuts one top-level function out of the source: from its head to the
// next line that starts at column 0 (the bodies are tab-indented), keeping
// that line when it is the function's own closing brace.
function lift(name: string): string {
  const start = ((at: number) => (at >= 0 ? at : source.search(new RegExp(`\\n(?:const|let) ${name}=`)) + 1))(source.indexOf(`function ${name}(`)) // a function, or a scratch record declared on a line of its own
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  if (!end) return rest
  const cut = end.index + 1
  return rest.startsWith('\n}', cut) ? rest.slice(0, cut + 2) : rest.slice(0, cut)
}

// The text of a const string, from its opening backtick to the next `;.
function block(name: string): string {
  const start = source.indexOf(`const ${name}=\``)
  expect(start, `${name} in engine.ts`).toBeGreaterThan(0)
  return source.slice(start, source.indexOf('`;', start))
}

// The weather the jet flies in, and the wind the sea and the clouds are set to.
const weather = new Function(
  'CLOUDS', 'cfg', 'DEV_MODE', 'D2R', 'WORLD_WRAP', 'cheat', 'MULTIPLAYER', 'match_wind', 'month', 'TRADES',
  `${lift('weather')}\nreturn weather;`
)({}, { clouds: 'none' }, false, DEGREE, 250000, () => false, false, () => null, () => 3, TRADES) as () => { wind: { x: number; z: number }; month: number }
function applied(wind: { x: number; z: number }, before: V) {
  const downwind = { value: { ...before, set(x: number, y: number) { this.x = x; this.y = y } } }
  const atmosphere_uniforms = { u_mean_square: { value: { set() {} } } }
  let raised = 0
  new Function('weather', 'downwind', 'atmosphere_uniforms', 'apply_waves', `${lift('apply_wind')}\napply_wind();`)(() => ({ wind }), downwind, atmosphere_uniforms, () => raised++)
  expect(raised, 'the waves are raised by it').toBe(1)
  return vec2(downwind.value.x, downwind.value.y)
}
const trades = (() => { const w = weather().wind; return applied(w, vec2(0, 1)) })()

// The ocean material as the engine makes it, and its fragment shader.
const ocean = source.slice(source.indexOf('const ocean_mat'), source.indexOf('wake:WAKE })', source.indexOf('const ocean_mat')))
const fragment = FRAGMENT({ shadow: '', atmosphere: '', sky: '', clock: '', wake: '' })

// The sea that wind raises: how much of its height runs along each wavevector, from the amplitudes the waves are drawn from.
const SIZE = 128
const table = amplitudes({ speed: 12.9, direction: Math.atan2(trades.y, trades.x), fetch: 200000 }, 1, SIZE)
function running(low: number, high: number): { along: V; share: (degrees: number) => number } {
  const parts: { v: V; energy: number }[] = []
  for (let c = 0; c < CASCADES.length; c++)
    for (let y = 0; y < SIZE; y++)
      for (let x = 0; x < SIZE; x++) {
        const v = vec2(((x - SIZE / 2) * 2 * Math.PI) / CASCADES[c], ((y - SIZE / 2) * 2 * Math.PI) / CASCADES[c])
        const k = Math.hypot(v.x, v.y)
        if (k < low || k >= high) continue
        const o = (y * SIZE * CASCADES.length + c * SIZE + x) * 4
        parts.push({ v, energy: table[o] ** 2 + table[o + 1] ** 2 })
      }
  const total = parts.reduce((sum, p) => sum + p.energy, 0)
  const along = parts.reduce((sum, p) => vec2(sum.x + (p.v.x * p.energy) / Math.hypot(p.v.x, p.v.y), sum.y + (p.v.y * p.energy) / Math.hypot(p.v.x, p.v.y)), vec2(0, 0))
  return { along, share: (degrees) => parts.reduce((sum, p) => sum + (apart(bearing(p.v), bearing(along)) < degrees ? p.energy : 0), 0) / total }
}

describe('the wind the sea and the clouds follow', () => {
  it("is the weather's own, from 070 toward 250, as a unit vector", () => {
    expect(bearing(trades)).toBeCloseTo(250, 6)
    expect(Math.hypot(trades.x, trades.y)).toBeCloseTo(1, 9)
  })

  it('starts on the trades before the weather has been read', () => {
    const m = /^const downwind=(\{[^\n;]*\});/m.exec(source)
    expect(m, 'downwind in engine.ts').not.toBeNull()
    const start = new Function('THREE', `return ${m![1]};`)({ Vector2: class { constructor(public x: number, public y: number) {} } })
    expect(bearing(start.value)).toBeCloseTo(250, 6)
  })

  it('turns with any wind, and holds its line in a calm', () => {
    const north = applied({ x: 0, z: 9 }, trades)
    expect(bearing(north)).toBeCloseTo(180, 6)
    expect(applied({ x: 0.05, z: 0 }, trades)).toEqual(trades)
  })

  it('is set when a mission starts and when the page boots', () => {
    expect(lift('start_mission')).toMatch(/apply_time_of_day\(cfg\.tod\); apply_effects\(\); apply_wind\(\);/)
    expect(source).toMatch(/\/\/ =+ boot\napply_time_of_day\(cfg\.tod\); apply_effects\(\); apply_size\(\); apply_wind\(\);/)
  })

  it('is one uniform, shared by the sea and every cloud material', () => {
    expect(ocean).toMatch(/u_downwind:downwind,/)
    expect(source).toMatch(/const cloud_field_uniforms=\{[^\n]*uDownwind:downwind,/)
    expect(source).toMatch(/uniform vec2 uGate,uDownwind,uDrift,uChart,uCurve;/)
  })
})

describe('the waves', () => {
  it('travel the way their wavevector points', () => {
    // h0 e^(i(k.x - wt)): the phase stands still where k.x grows as wt
    expect(EVOLVE(SIZE)).toMatch(/vec2 h=cmul\(h0\.xy,vec2\(e\.x,-e\.y\)\)\+cmul\(h0\.zw,e\);/)
  })

  it('run downwind, most of them within 45 degrees of it', () => {
    const chop = running((2 * Math.PI) / 100, (2 * Math.PI) / 10)
    expect(apart(bearing(chop.along), 250)).toBeLessThan(8)
    expect(chop.share(45)).toBeGreaterThan(0.6)
  })

  it('cross with the long swell from the north-west', () => {
    const swell = running((2 * Math.PI) / 420, (2 * Math.PI) / 280)
    const from = (bearing(swell.along) + 180) % 360
    expect(from).toBeGreaterThan(292.5)
    expect(from).toBeLessThan(337.5)
    expect(swell.share(30)).toBeGreaterThan(0.8)
    expect(apart(bearing(swell.along), 250)).toBeGreaterThan(100)
    expect(apart(bearing(swell.along), 250)).toBeLessThan(130)
  })

  it('turn with the wind, the slopes a pixel cannot show with them', () => {
    const wind = (degrees: number) => ({ speed: 12.9, direction: Math.atan2(toward(degrees).y, toward(degrees).x), fetch: 200000 })
    const last = ROUGH.count * 4 - 4
    const east = rough(wind(90)), south = rough(wind(180))
    expect(east[last] / south[last]).toBeCloseTo(1, 1) // along the wind, whichever way that lies
    expect(bands(SIZE)).toHaveLength(CASCADES.length)
  })
})

describe("the sea's frame", () => {
  it('lays the bubbles and the gusts in the wind\'s own axes, the gusts long along it', () => {
    expect(fragment).toMatch(/vec2 windward=winded\(v_flat\), blown=\(windward\+u_gust_laid\)\/vec2\(52000\.0,17000\.0\);/)
    expect(fragment).toMatch(/lay=\(windward\+u_foam_laid\)\/38\.0/)
    expect(GUST[0]).toBeGreaterThan(2 * GUST[1])
  })

  it('lays every pattern from the eye, where the disc stands on it', () => {
    const laid = (x: number, z: number, chart: V, time = 0) => {
      const place = () => ({ x: 0, y: 0, set(x: number, y: number) { this.x = x; this.y = y } })
      const uniforms = { u_laid: { value: CASCADES.map(place) }, u_octave_laid: { value: OCTAVES.map(() => ({ x: 0, y: 0, z: 0, w: 0, set(x: number, y: number, z: number, w: number) { Object.assign(this, { x, y, z, w }) } })) }, u_wander_laid: { value: place() }, u_foam_laid: { value: place() }, u_gust_laid: { value: place() }, u_time: { value: time }, u_size: { value: 256 } }
      new Function('ocean_mat', 'ocean', 'homeward_into', '_sea_place', 'downwind', 'CASCADES', 'OCTAVES', 'ROLLING', 'FOAM_TILE', 'GUST', 'waves', 'SEA_PERIOD', `${lift('sea_lay')}\nsea_lay();`)(
        { uniforms }, { position: { x, z } }, (p: { x: number; z: number }) => ({ x: p.x + chart.x, z: p.z + chart.y }), {}, { value: trades }, CASCADES, OCTAVES, ROLLING, 38, GUST, { wind: { speed: 12.9 } }, 131072)
      return uniforms
    }
    // a wave at a place on the sea is the same whichever way the eye and the frame's shift share it out
    const near = laid(10, -20, vec2(0, 0)), far = laid(10 - 5e6, -20 + 3e6, vec2(5e6, -3e6))
    CASCADES.forEach((length, c) => {
      expect(far.u_laid.value[c].x).toBeCloseTo(near.u_laid.value[c].x, 6)
      expect(far.u_laid.value[c].y).toBeCloseTo(near.u_laid.value[c].y, 6)
      expect(far.u_laid.value[c].x).toBeGreaterThanOrEqual(0)
      expect(far.u_laid.value[c].x).toBeLessThan(length)
    })
    // the far sea's waves lie where their tiles and their cells put them, and run downwind to meet themselves where the clock wraps
    const whole = (v: number) => Math.abs(v - Math.round(v))
    const later = laid(10, -20, vec2(0, 0), 100), wrapped = laid(10, -20, vec2(0, 0), 131072), ahead = laid(10 + trades.x * 7, -20 + trades.y * 7, vec2(0, 0))
    OCTAVES.forEach(({ length, turn, speed }, n) => {
      const here = near.u_octave_laid.value[n], there = far.u_octave_laid.value[n], on = ahead.u_octave_laid.value[n], then = later.u_octave_laid.value[n], end = wrapped.u_octave_laid.value[n]
      expect(whole(there.x - here.x) + whole(there.y - here.y)).toBeLessThan(1e-6)
      expect(whole((there.z - here.z) / ROLLING.cells) + whole((there.w - here.w) / ROLLING.cells)).toBeLessThan(1e-6)
      expect(whole(end.x - here.x) + whole(end.y - here.y)).toBeLessThan(1e-6)
      expect(whole(on.x - here.x - (7 * Math.cos(turn)) / length)).toBeLessThan(1e-6)
      expect(whole(on.y - here.y - (7 * Math.sin(turn)) / length)).toBeLessThan(1e-6)
      expect(whole(here.x - then.x - (100 * speed * Math.cos(turn)) / length)).toBeLessThan(0.001) // the pattern moves on, so the eye falls back over it
      expect([then.z, then.w]).toEqual([here.z, here.w]) // through cells that stand still
    })
    // and the bubbles lie as the shader reads them: along the wind and across it
    const step = laid(10 + trades.x * 3, -20 + trades.y * 3, vec2(0, 0))
    const fold = (v: number) => ((v % 38) + 38) % 38
    expect(fold(step.u_foam_laid.value.x - near.u_foam_laid.value.x)).toBeCloseTo(3, 6)
    expect(Math.abs(Math.sin(((step.u_foam_laid.value.y - near.u_foam_laid.value.y) / 38) * Math.PI))).toBeLessThan(1e-6)
    expect(source).toMatch(/ocean\.onBeforeRender=sea_lay;/)
    // the gusts run downwind at the wind's speed, and meet themselves where the sea's clock wraps
    const past = (time: number) => laid(10, -20, vec2(0, 0), time).u_gust_laid.value
    const run = (((past(0).x - past(100).x) % GUST[0]) + GUST[0]) % GUST[0]
    expect(run / 100).toBeGreaterThan(12.9 - 0.2)
    expect(run / 100).toBeLessThan(12.9 + 0.2)
    expect(past(100).y).toBeCloseTo(past(0).y, 6)
    expect(Math.abs(Math.sin(((past(131072).x - past(0).x) / GUST[0]) * Math.PI))).toBeLessThan(1e-6)
  })
})

describe('the clouds', () => {
  const field = block('CLOUD_FIELD')

  it('lay their streets along the wind', () => {
    expect(field).toMatch(/vec4 cellfield\(vec2 xz\)\{ xz-=uDrift; vec2 q=vec2\(dot\(xz,uDownwind\)\*0\.62, dot\(xz,vec2\(-uDownwind\.y,uDownwind\.x\)\)\);/)
  })

  it('comb a stratus deck along the wind', () => {
    expect(field).toMatch(/vec2 combed=vec2\(dot\(sp\.xz,uDownwind\)\*0\.32, dot\(sp\.xz,vec2\(-uDownwind\.y,uDownwind\.x\)\)\);/)
  })

  it('drift whole on the wind at their bases: the cells, what fills them, their towers and the rain beneath', () => {
    expect(field).toMatch(/float cumulus\([\s\S]*?vec3 sp=p-vec3\(uDrift\.x,uTime\*0\.8,uDrift\.y\);[\s\S]*?float deck\([\s\S]*?vec3 sp=p-vec3\(uDrift\.x,0\.0,uDrift\.y\);/)
    expect(field).toMatch(/vec3\(\(p\.xz-uDrift\)\*0\.75e-4, 0\.71\)/)
    expect(field).toMatch(/texture\(tNoise,\(p-vec3\(uDrift\.x,-uTime\*2\.0,uDrift\.y\)\)\*1\.6667e-4\)/)
    const u = { uTime: { value: 0 }, uDrift: { value: { x: 0, y: 0, set(x: number, y: number) { this.x = x; this.y = y } } } }
    const asked: number[] = []
    const carry = new Function('cloud_field_uniforms', 'flight_drift', 'CLOUDS', 'cfg', 'CLOUD_SPAN', `${lift('cloud_carry')}\nreturn cloud_carry;`)(
      u, (base: number) => { asked.push(base); return { x: -16, z: 6 } }, { cumulus: { base: 600 } }, { clouds: 'cumulus' }, 2097152) as (time: number) => void
    carry(100)
    expect([u.uTime.value, u.uDrift.value.x, u.uDrift.value.y, asked[0]]).toEqual([100, -1600, 600, 600])
    carry(200000) // past the span the field is laid on, folded back into it
    expect(Math.abs(u.uDrift.value.x)).toBeLessThanOrEqual(2097152 / 2)
  })

  it('keep no fixed direction of their own', () => {
    expect(field).not.toMatch(/0\.958|0\.286|uTime\*8\./)
  })
})

type W = { x: number; y: number; z: number }
const still: W = { x: 0, y: 0, z: 0 }
const gale: W = { x: -30, y: 0, z: 12 } // a strong wind, the way the air moves
const plus = (a: W, b: W): W => ({ x: a.x + b.x, y: a.y + b.y, z: a.z + b.z })
const minus = (a: W, b: W): W => ({ x: a.x - b.x, y: a.y - b.y, z: a.z - b.z })
const scale = (a: W, k: number): W => ({ x: a.x * k, y: a.y * k, z: a.z * k })
const size = (a: W) => Math.hypot(a.x, a.y, a.z)
// The jet a weapon leaves: at 3,000 m, its nose along x, flying 250 m/s through the air given.
const jet = (wind: W) => ({ pos: { x: 0, y: 3000, z: 0 }, fwd: { x: 1, y: 0, z: 0 }, speed: size(plus({ x: 250, y: 0, z: 0 }, wind)), velx: 250 + wind.x, vely: wind.y, velz: wind.z })
const airflow = (wind: W) => new Function('flight_wind', `${lift('airflow')}\nreturn airflow;`)(() => wind)

describe("a match's wind", () => {
  it("is the server's, which the welcome carries; none from a server that predates it", () => {
    const blown = (welcome: unknown) => new Function('net', `${lift('match_wind')}\nreturn match_wind();`)({ welcome })
    expect(blown({ spawn: { wind: [-12.1, 0, 4.4] } })).toEqual({ x: -12.1, y: 0, z: 4.4 })
    expect(blown({ spawn: {} })).toBeNull()
  })

  it('is the weather a match draws and records; single player keeps its own', () => {
    const weathered = (multiplayer: boolean, blown: unknown) =>
      new Function('CLOUDS', 'cfg', 'DEV_MODE', 'D2R', 'WORLD_WRAP', 'cheat', 'MULTIPLAYER', 'match_wind', 'month', 'TRADES', `${lift('weather')}\nreturn weather().wind;`)(
        {}, { clouds: 'none' }, false, DEGREE, 250000, () => false, multiplayer, () => blown, () => 3, TRADES)
    const trades = weathered(false, null)
    expect(weathered(true, { x: 1, y: 0, z: 2 })).toEqual({ x: 1, y: 0, z: 2 })
    expect(weathered(false, { x: 1, y: 0, z: 2 })).toEqual(trades)
    expect(weathered(true, null)).toEqual(trades) // the sea a match from an older server always drew
  })

  it("is the air a match's core flies, as the server's does", () => {
    const world = (blown: unknown, spawn: unknown) => JSON.parse(JSON.stringify(new Function('MULTIPLAYER', 'net', 'own_aircraft', 'cheat', 'WORLD_WRAP', 'match_wind', `${lift('match_month')}\n${lift('flight_world')}\nreturn flight_world();`)(
      true, { welcome: { seed: 7, spawn }, wrap: 250000, geometry: { sea: 3 } }, () => 'fa18c', () => false, 250000, () => blown)))
    const match = world({ x: 1, y: 0, z: 2 }, { month: 9 }).environment
    expect(match.wind).toEqual({ x: 1, y: 0, z: 2 })
    expect(match.month).toBe(9)
    const older = world(null, {}).environment
    expect(older.wind).toBeUndefined() // still air, as the older server flies
    expect(older.month).toBe(0) // and no month's winds over it
  })

  it("blows the month of the hour's own moment aloft in single player, and none under the dev wind", () => {
    const moment = (preset: string) => new Function('tod_preset', 'TOD', 'MOON_DAY', 'MOON_NIGHT', `${lift('month')}\nreturn month();`)(
      preset, { day: 'day', night: 'night' }, DAY, NIGHT)
    expect([moment('day'), moment('night')]).toEqual([3, 9]) // the server's own two (air.go spring, autumn)
    expect(weather().month).toBe(3)
    const calm = new Function('CLOUDS', 'cfg', 'DEV_MODE', 'D2R', 'cheat', 'MULTIPLAYER', 'match_wind', 'month', 'location', 'TRADES', `${lift('weather')}\nreturn weather();`)(
      {}, { clouds: 'none' }, true, DEGREE, () => false, false, () => null, () => 3, { search: '?wind=0' }, TRADES)
    expect(calm.month).toBe(0)
    expect(Math.hypot(calm.wind.x, calm.wind.z)).toBe(0)
  })

  it('turns the sea once the core binds to the match', () => {
    expect(source).toMatch(/\n\t\tif\(MULTIPLAYER\) apply_wind\(\);/)
  })
})

describe('the weapons fly through the air', () => {
  it("leave the rail at the jet's speed through the air along the nose, the wind carrying them", () => {
    for (const wind of [still, gale]) {
      const a = airflow(wind)(jet(wind))
      expect(a.speed).toBeCloseTo(250, 9)
      expect(a.wind).toEqual(wind)
      const missiles = [{ active: false, mesh: { visible: false } } as Record<string, number | object | boolean>]
      const dressed: unknown[][] = []
      const shooter = jet(wind)
      const launch = new Function('THREE', 'missiles', 'local_offset', 'wrap_axis', 'airflow', 'dress_round', 'ownship', `const round_words=()=>undefined, round_record=()=>(${JSON.stringify(MISSILES['9m'])}), missile_reach=()=>Infinity;\n${lift('launch_missile')}\nreturn launch_missile;`)(
        THREE, missiles, () => ({ x: 0, y: 3000, z: 0 }), (v: number) => v, airflow(wind), (...a: unknown[]) => dressed.push(a), shooter)
      expect(launch(shooter, null)).toBe(true)
      expect(dressed).toEqual([[missiles[0].mesh, '9m', shooter, undefined]]) // drawn as the 9M's own model, or as the round his stations carry
      const m = missiles[0] as unknown as { vx: number; vy: number; vz: number }
      expect(m.vx - wind.x).toBeCloseTo(280, 9)
      expect(m.vz - wind.z).toBeCloseTo(0, 9)
    }
  })

  it("leave the AMRAAM's rail and ejector the same way, as the server's departure", () => {
    const departure = (wind: W, eject: boolean) => new Function('flight_wind', 'sequence', 'departed', 'stores_eject',
      `${lift('airflow')} ${lift('amraam_departure')}\nreturn amraam_departure;`)(() => wind, () => ({ amraams: ['120c'] }), () => 0, () => eject)
    const climbing = (wind: W) => ({ ...jet(wind), fwd: { x: Math.cos(0.3), y: Math.sin(0.3), z: 0 } })
    for (const eject of [false, true]) {
      const calm = departure(still, eject)(climbing(still)).velocity
      const blown = departure(gale, eject)(climbing(gale)).velocity
      expect(size(minus(minus(blown, gale), calm))).toBeLessThan(1e-9)
    }
    const ejected = departure(still, true)(climbing(still)).velocity
    expect(ejected.y).toBeCloseTo(265 * Math.sin(0.3) - 8, 9) // 15 m/s along the nose and 8 m/s down
  })

  it('shed tracers, flares, smoke and wreckage that drift with the wind, slowing through the air', () => {
    const ballistic = new Function('smoke', 'round_length', `${lift('update_pool_ballistic')} return update_pool_ballistic;`)
    const pool = (velocity: W) => ({ activeList: [0], active: [1], px: [0], py: [3000], pz: [0], vx: [velocity.x], vy: [velocity.y], vz: [velocity.z], life: [9], ttl: [9], pos: [0], seed: [1.3] })
    for (const [name, drag, round, smoky] of [['tracer', 0, true, false], ['flare', 0.985, false, false], ['smoke', 0.96, false, true], ['wreckage', 0.998, false, false]] as const) {
      const run = (wind: W) => {
        const p = pool(plus({ x: 900, y: 40, z: -30 }, wind))
        const step = ballistic(smoky ? p : null, (y: number) => 2600 * Math.exp(Math.max(y, 0) / 8500))
        for (let k = 0; k < 120; k++) step(p, 1 / 60, 9.8, drag, round, wind)
        return p
      }
      const calm = run(still), blown = run(gale)
      expect(blown.px[0] - calm.px[0], name).toBeCloseTo(gale.x * 2, 6)
      expect(blown.pz[0] - calm.pz[0], name).toBeCloseTo(gale.z * 2, 6)
      expect(blown.vx[0] - gale.x, name).toBeCloseTo(calm.vx[0], 6)
    }
  })

  type Estimate = { position: W; velocity: W }
  const handed = { position: { x: 30250, y: 3000, z: 0 }, velocity: { x: -250, y: 0, z: 0 } } // what the brain's radar handed its round: not where we are
  const rail = (aim: Estimate | null, hunting = false) => {
    const missiles = [{ active: false, mesh: { visible: false }, life: -3 } as Record<string, unknown>] // a pool slot a spent 9M left
    let launched: W | null = null, estimate: Estimate | null = null, seeker: boolean | null = null, boresight: boolean | null = null
    const dressed: unknown[][] = []
    const bandit = { ...jet(gale), amraam: 2, msl: 2 }
    new Function('missiles', 'has_enemy', 'MULTIPLAYER', 'local_offset', 'airflow', 'round_launch', 'update_rails', 'bandit_remaining', 'bandit', 'ownship', 'WORLD_WRAP', 'dress_round', 'aim', 'hunting',
      `const sequence=()=>({ amraams:['120c5'] }), departed=()=>0, stores_eject=()=>false, store_position=()=>null, round_words=()=>undefined, round_record=()=>({ name:'120c' });\n${lift('amraam_departure')}\n${lift('launch_bandit_round')}\nlaunch_bandit_round(aim,hunting);`)(
      missiles, true, false, () => ({ x: 0, y: 3000, z: 0 }), airflow(gale), (_slot: number, _at: W, velocity: W, given: Estimate, estimated: boolean, hunted?: boolean) => { launched = velocity; estimate = given; seeker = !estimated; boresight = hunted ?? false }, () => {}, () => 2, bandit,
      { pos: { x: 30000, y: 3000, z: 0 }, velx: -250, vely: 0, velz: 0 }, 0, (...a: unknown[]) => dressed.push(a), aim, hunting)
    return { missiles, launched: launched as W | null, estimate: estimate as Estimate | null, seeker, boresight: boresight as boolean | null, dressed, bandit }
  }
  it('count each launch on the bandit, which the RWR hears rise under its lock (#257)', () => {
    expect((rail(handed).bandit as { launched?: number }).launched).toBe(1)
  })
  it("start the bandit's round with its time ahead of it, whatever the pool slot held (#302)", () => {
    expect(rail(handed).missiles[0].life).toBe(Infinity) // its battery is its core's, read back from its first step
  })
  it("leave the bandit's rail the same way", () => {
    const { missiles, launched, dressed } = rail(handed)
    expect(size(minus(minus(launched!, gale), { x: 280, y: 0, z: 0 }))).toBeLessThan(1e-9)
    expect(dressed.map(([mesh, kind, , entry]) => [mesh, kind, entry])).toEqual([[missiles[0].mesh, '120c', '120c5']]) // drawn as the round of its class he carries there
  })
  it("hand the bandit's round what its brain's radar handed it, and nothing with its seeker live when it had nothing (#266)", () => {
    // the STT's look, a lock on memory's echo, or the search track on a jammer: the client adds nothing of its own, and never where we are
    const { estimate, seeker } = rail(handed)
    expect(estimate).toEqual(handed)
    expect(seeker).toBe(false)
    const maddog = rail(null)
    expect(maddog.estimate).toBe(null)
    expect(maddog.seeker).toBe(true)
  })
  // #558: a VISUAL shot the bandit fires after nothing hunts only the circle
  // about its boresight on the server; launched with its seeker merely live,
  // the client's copy searched its whole cone for the pilot.
  it("hunt only its boresight when the bandit's round left after nothing, as the server's does", () => {
    const hunted = rail(null, true)
    expect(hunted.estimate).toBe(null)
    expect(hunted.boresight).toBe(true)
    expect(rail(null).boresight).toBe(false) // a round its brain sent with its seeker live searches as it always has
    expect(rail(handed, true).boresight).toBe(false) // one handed an estimate flies to it: the circle is for a shot after nothing
  })
  it("read from the core's bandit_aim whether the round hunts its boresight, and its estimate only when it has one", async () => {
    const g = globalThis as unknown as { Go?: unknown; air_flight?: unknown }
    let answer = 2
    g.Go = class { importObject = {}; run() { return new Promise<void>(() => {}) } }
    g.air_flight = {
      bandit_step: () => 4, // a round left the rail this step
      bandit_aim: (given: Uint8Array) => {
        if (answer === 1) new Float64Array(given.buffer).set([1, 2, 3, 4, 5, 6])
        return answer
      },
    }
    // flight.ts read through a stand-in core: nothing of its assets or the page is fetched
    vi.doMock('../assets/flight.wasm?url', () => ({ default: 'flight.wasm' }))
    vi.doMock('../assets/wasm_exec.js?url', () => ({ default: 'wasm_exec.js' }))
    vi.doMock('./preload', () => ({ asset: async () => new Uint8Array() }))
    vi.doMock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))
    const instantiate = vi.spyOn(WebAssembly, 'instantiate').mockResolvedValue({ instance: {} } as never)
    try {
      const { flight_load, bandit_step } = await import('./flight')
      await flight_load()
      expect(bandit_step(0)).toMatchObject({ launch: true, aim: null, hunting: true })
      answer = 0
      expect(bandit_step(0)).toMatchObject({ launch: true, aim: null, hunting: false })
      answer = 1
      expect(bandit_step(0)).toMatchObject({ launch: true, aim: { position: { x: 1, y: 2, z: 3 }, velocity: { x: 4, y: 5, z: 6 } }, hunting: false })
    } finally {
      instantiate.mockRestore()
      vi.doUnmock('../assets/flight.wasm?url')
      vi.doUnmock('../assets/wasm_exec.js?url')
      vi.doUnmock('./preload')
      vi.doUnmock('@mochi/web')
      delete g.Go
      delete g.air_flight
    }
  })
  it("read the aim of the step that launched, from the core's bandit_aim", () => {
    expect(source).toMatch(/if\(one\.launch\)\{ aimed=one\.aim; hunted=one\.hunting; \} \}/)
    expect(source).toMatch(/if\(loosed\) launch_bandit_round\(aimed,hunted\);/)
    const world = fileURLToPath(new URL('../../../../../world/wasm/bandit.go', import.meta.url))
    if (existsSync(world)) expect(readFileSync(world, 'utf8')).toMatch(/"bandit_aim": +guard\(bandit_aim\),/)
  })
  it("read the bandit's fed lock from the bit its core sets", () => {
    const bridge = readFileSync(fileURLToPath(new URL('./flight.ts', import.meta.url)), 'utf8')
    const bit = Number(/\n\s+fed: \(flags & (\d+)\) !== 0,/.exec(bridge)?.[1])
    expect(bit).toBe(512)
    const world = fileURLToPath(new URL('../../../../../world/wasm/bandit.go', import.meta.url))
    if (existsSync(world)) expect(readFileSync(world, 'utf8')).toMatch(new RegExp(`if bandit\\.Fed\\(\\) \\{\\n\\t\\tflags \\|= ${bit} `)) // where the world tree is beside this one
  })

  it("judge the BVR start's separation as the server does: the round off the rail, in still air", () => {
    // round_ladder's own parameters, so the call is read against the function it calls
    expect(readFileSync(fileURLToPath(new URL('./flight.ts', import.meta.url)), 'utf8')).toMatch(/export function round_ladder\(\s*shooter: Aimed,\s*target: Aimed,\s*store: string,\s*still = false[^)]*\)/)
    let passed: unknown[] = []
    new Function('round_ladder', `let bvr_apart=0;\n${lift('bvr_separation')}\nbvr_separation();`)((...given: unknown[]) => { passed = given; return { max: 80000 } })
    expect(passed.length).toBe(4)
    expect(passed[2]).toBe('120c') // the round every match is set up for
    expect(passed[3]).toBe(true) // still air
    const shooter = passed[0] as { velocity: { x: number; y: number; z: number } }
    expect(shooter.velocity).toEqual({ x: 302, y: 0, z: 0 }) // the block's 272 m/s and the rail's push
    const world = fileURLToPath(new URL('../../../../../world/games/air/air.go', import.meta.url))
    if (existsSync(world)) expect(readFileSync(world, 'utf8')).toMatch(/func rail\(nose flight\.Vec3, speed float64\) flight\.Vec3 \{\n\treturn nose\.Normalize\(\)\.Scale\(speed \+ 30\)/) // the server's rail, which its separation flies
  })

  it("puts the BVR start the server's commit buffer beyond head-on Rmax: two miles, just outside the round's reach", () => {
    const apart = new Function('round_ladder', `let bvr_apart=0;\n${lift('bvr_separation')}\nreturn bvr_separation();`)(() => ({ max: 80000 })) as number
    expect(apart - 80000).toBe(3704)
    const world = fileURLToPath(new URL('../../../../../world/games/air/air.go', import.meta.url))
    if (existsSync(world)) expect(Number(/\n\tcommit\s+=\s+([\d.]+)/.exec(readFileSync(world, 'utf8'))?.[1])).toBe(apart - 80000) // the server's own, where the world tree is beside this one
  })

  it('keeps no BVR separation before the core can derive one', () => {
    const ladder = { z: null as { max: number } | null }
    const separation = new Function('round_ladder', `let bvr_apart=0;\n${lift('bvr_separation')}\nreturn bvr_separation;`)(() => ladder.z) as () => number
    expect(separation()).toBe(0) // the core has not booted
    ladder.z = { max: 80000 }
    expect(separation()).toBe(83704)
    ladder.z = { max: 70000 }
    expect(separation()).toBe(83704) // derived once, then kept
  })

  it('hand the frame\'s wind to every pool the weapons shed into', () => {
    const frame = lift('visuals')
    expect(frame).toMatch(/const air=flight_wind\(ownship\.pos\.x,ownship\.pos\.y,ownship\.pos\.z\);/)
    for (const call of ['tracers,dt,9.8,0,true,air', 'flares,dt,9.8,0.985,false,air', 'smoke,dt,-0.5,0.96,false,air', 'debris,dt,9.8,0.998,false,air'])
      expect(frame, call).toContain(`update_pool_ballistic(${call})`)
  })

  it('offer a seeker the chaff cloud where the wind has carried it since it bloomed', () => {
    const drifted = new Function('flight_wind', 'sim_time', `${lift('drifted')}\nreturn drifted;`)(() => gale, 11.5)
    expect(drifted({ bloom: { x: 100, y: 2000, z: 50 }, chaffed: 10 })).toEqual({ x: 100 + 1.5 * gale.x, y: 2000, z: 50 + 1.5 * gale.z })
    // to a round's time: the rounds step after the frame, behind its clock
    expect(
      drifted({ bloom: { x: 100, y: 2000, z: 50 }, chaffed: 10 }, 0.5)
    ).toEqual({ x: 100 + gale.x, y: 2000, z: 50 + gale.z })
  })

  it('are drawn pointing into the air they fly through', () => {
    expect(lift('step_missiles')).toContain('m.mesh.position.set(m.px,m.py,m.pz); round_steer(m,w);')
    expect(lift('step_guided')).toContain('round_steer(m,flight_wind(m.px,m.py,m.pz));')
    const steer = new Function('THREE', `${lift('_round_axis')}${lift('round_turn')}${lift('round_steer')}\nreturn round_steer;`)(THREE)
    const m = { shot: 1, vx: 300 + gale.x, vy: gale.y, vz: 400 + gale.z, mesh: { quaternion: new THREE.Quaternion() } }
    steer(m, gale)
    expect(new THREE.Vector3(1, 0, 0).applyQuaternion(m.mesh.quaternion).distanceTo(new THREE.Vector3(0.6, 0, 0.8))).toBeLessThan(1e-9)
    expect(lift('draw_darts').match(/_v\.set\(d\.velocity\[0\]-w\.x,d\.velocity\[1\]-w\.y,d\.velocity\[2\]-w\.z\)/g)).toHaveLength(2)
  })
})

// One step of the 9M as engine.ts flies it, from a state set through the air: in a wind it must do to
// the round's velocity through the air exactly what it does in still air.
describe("the heater's step through the air", () => {
  const flies = new Function('THREE', 'seeker_sight', 'seeker_break', 'seeker_steer', 'Math',
    `let blowing={ x:0, y:0, z:0 }, sim_time=10, crash_t=0, bandit_acc=0;
     const flight_wind=()=>blowing, flight_debt=()=>0, missiles=[], ownship={ pos:{ x:0, y:0, z:0 } }, bandit={ group:{ visible:true } };
     const MULTIPLAYER=false, DEV_MODE=false, has_enemy=false, wrap_axis=(v)=>v, wrap_distance=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y,a.z-b.z);
     const step_guided=()=>{}, hulk_of=()=>null, splash=()=>{}, round_smoke=()=>{}, decoy_lure=(p)=>({ x:p.x, y:p.y-30, z:p.z }), sunk=(x,y,z)=>y<=0, wreck_round=()=>{};   // a flat test world: the frame's level is the sea
     const round_steer=()=>{};   // the round's turn is "are drawn pointing into the air they fly through"
     ${lift('ahead')}
     ${lift('stood')}
     ${lift('flare_takes')}
     ${lift('near_pass')}
     ${lift('burst_felt')}
     ${lift('seeing')}
     ${lift('step_missiles').replace(/ as any/g, '')}
     return { missiles, step_missiles, blow:(w)=>{ blowing=w; } };`)
  type Round = { vx: number; vy: number; vz: number; active: boolean; loose: boolean }
  const tick = (wind: W, state: { round: W; target: W; at: W; burn: number; loose?: boolean; blind?: number }) => {
    const world = flies(THREE, seeker_sight, seeker_break, seeker_steer, Object.assign(Object.create(Math), { random: () => 0.1 })) // the second look comes up good
    world.blow(wind)
    const target = { pos: state.at, velx: state.target.x + wind.x, vely: state.target.y + wind.y, velz: state.target.z + wind.z, fwd: scale(state.target, 1 / size(state.target)), speed: size(state.target), group: { visible: true } }
    const m = { active: true, kind: '9m', record: MISSILES['9m'], mesh: { visible: true, position: new THREE.Vector3(), quaternion: new THREE.Quaternion() }, px: 0, py: 3000, pz: 0,
      vx: state.round.x + wind.x, vy: state.round.y + wind.y, vz: state.round.z + wind.z, life: 10, flew: 2, target, burn: state.burn, loose: state.loose ?? false,
      blind: state.blind ?? 0, lx: state.at.x, ly: state.at.y - 30, lz: state.at.z, window: true, rejected: 0, least: 1e9, smoke_acc: 0, enemy: false }
    world.missiles.push(m)
    world.step_missiles(1 / 60)
    return { through: { x: m.vx - wind.x, y: m.vy - wind.y, z: m.vz - wind.z }, active: m.active, loose: m.loose } as unknown as { through: W } & Round
  }
  const lean = (degrees: number, speed: number) => ({ x: speed * Math.cos(degrees * DEGREE), y: 0, z: speed * Math.sin(degrees * DEGREE) })
  const across: W = { x: 0, y: 0, z: 34 }, along: W = { x: 34, y: 0, z: 0 } // the wind at 3,000 m of the server's trades, across the round's way and along it
  for (const [name, state, within, wind] of [
    ['boosting after a crossing target', { round: { x: 600, y: 0, z: 0 }, target: { x: 0, y: 0, z: 200 }, at: { x: 800, y: 3000, z: 150 }, burn: 1 }, 1e-9, across],
    ['slow, its turn at the limit', { round: { x: 200, y: 0, z: 0 }, target: { x: 0, y: 0, z: -250 }, at: { x: 800, y: 3000, z: 250 }, burn: 0 }, 1e-9, along],
    ['coasting loose', { round: { x: 500, y: 0, z: 0 }, target: { x: 200, y: 0, z: 0 }, at: { x: 800, y: 3000, z: 0 }, burn: 0, loose: true }, 1e-9, across],
    ['chasing a flare', { round: { x: 500, y: 0, z: 0 }, target: { x: 200, y: 0, z: 0 }, at: { x: 800, y: 3000, z: 300 }, burn: 0, blind: 1 }, 0.01, across], // the flare drifts before the seeker looks, the round after: a few millimetres a second apart
    ['slower than him, but not by enough to fall away', { round: lean(-35, 275), target: { x: 200, y: 0, z: 0 }, at: { x: 800, y: 3000, z: 0 }, burn: 0 }, 1e-9, along],
    ["at the gimbal's edge", { round: { x: 500, y: 0, z: 0 }, target: { x: 200, y: 0, z: 0 }, at: { x: 800 * Math.cos(39 * DEGREE), y: 3000, z: -800 * Math.sin(39 * DEGREE) }, burn: 0 }, 1e-9, across],
    ['its second look after the flare', { round: { x: 500, y: 0, z: 0 }, target: { x: 200, y: 0, z: 0 }, at: { x: 3000 * Math.cos(39 * DEGREE), y: 3000, z: -3000 * Math.sin(39 * DEGREE) }, burn: 0, blind: 0.5 / 60 }, 0.01, across], // the flare hangs in the air: it moves with the wind before the seeker looks
  ] as const) {
    it(`does in a wind what it does in still air: ${name}`, () => {
      const calm = tick(still, state), blown = tick(wind, state)
      expect(size(minus(blown.through, calm.through))).toBeLessThan(within)
      expect(blown.active).toBe(calm.active)
      expect(blown.loose).toBe(calm.loose)
    })
  }
  it('takes the jet back on its second look and flies at him as a round that had tracked him all along', () => {
    const step = (blind: number) => {
      const world = flies(
        THREE,
        seeker_sight,
        seeker_break,
        seeker_steer,
        Object.assign(Object.create(Math), { random: () => 0.1 })
      ) // the second look comes up good
      const target = {
        pos: { x: 800, y: 3000, z: 150 },
        velx: 200,
        vely: 0,
        velz: 0,
        fwd: { x: 1, y: 0, z: 0 },
        speed: 200,
        group: { visible: true },
      }
      const m = {
        active: true,
        kind: '9m',
        record: MISSILES['9m'],
        mesh: {
          visible: true,
          position: new THREE.Vector3(),
          quaternion: new THREE.Quaternion(),
        },
        px: 0,
        py: 3000,
        pz: 0,
        vx: 500,
        vy: 0,
        vz: 0,
        life: 10,
        flew: 2,
        target,
        burn: 0,
        loose: false,
        blind,
        lx: -200,
        ly: 2950,
        lz: 0,
        window: true,
        rejected: 0,
        least: 1e9,
        smoke_acc: 0,
        enemy: false,
      } // the flare burns out behind the round, which has flown past it
      world.missiles.push(m)
      world.step_missiles(1 / 60)
      return m
    }
    const decoyed = step(0.5 / 60),
      tracked = step(0)
    expect(decoyed.rejected).toBe(1)
    expect(decoyed.loose).toBe(false)
    expect(decoyed.active).toBe(true)
    expect([decoyed.vx, decoyed.vy, decoyed.vz]).toEqual([
      tracked.vx,
      tracked.vy,
      tracked.vz,
    ])
  })
})

// The rounds step after both jets have flown the whole frame, each on its own
// accumulator, so a jet stands ahead of a round's step by the debt the round
// carries less his own. Read where he stands, the 9M's fuse and seeker and the
// AMRAAM's core saw him a tick ahead at 60 fps and two on a 30 fps frame's
// first step: 4 m of a 250 m/s jet against a 12 m fuse.
describe('the rounds read the jets at their own time', () => {
  it('steps each round from as far behind the frame as its accumulator leaves it', () => {
    const behind: number[] = []
    const run = new Function(
      'step_missiles',
      `let missile_acc=0, missile_due=0;\n${lift('update_missiles')}\nreturn update_missiles;`
    )((_dt: number, b: number) => behind.push(b))
    run(2.5 / 60)
    expect(behind).toHaveLength(2)
    expect(behind[0]).toBeCloseTo(2.5 / 60, 12) // the frame's first step starts two and a half ticks back
    expect(behind[1]).toBeCloseTo(1.5 / 60, 12)
  })

  // One 9M step against the bandit: in lockstep, the jet where the round is in
  // time; as the frame runs it, the jet a tick on and the round a tick behind.
  const heater = new Function(
    'THREE',
    'seeker_sight',
    'seeker_break',
    'seeker_steer',
    `let sim_time=10, crash_t=0, bandit_acc=0;
     const NINE=${JSON.stringify(MISSILES['9m'])}, flight_wind=()=>({ x:0, y:0, z:0 }), flight_debt=()=>0, missiles=[], ownship={ pos:{ x:0, y:0, z:0 } };
     const bandit={ group:{ visible:true }, fwd:{ x:0, y:0, z:-1 }, speed:250, velx:0, vely:0, velz:-250, pos:{ x:0, y:0, z:0 } };
     const MULTIPLAYER=false, DEV_MODE=false, has_enemy=false;
     const step_guided=()=>{}, hulk_of=()=>null, splash=()=>{}, round_smoke=()=>{}, decoy_lure=(p)=>({ x:p.x, y:p.y-30, z:p.z }), sunk=(x,y,z)=>y<=0, wreck_round=()=>{};   // a flat test world: the frame's level is the sea
     const round_steer=()=>{};   // the round's turn is "are drawn pointing into the air they fly through"
     ${lift('ahead')}
     ${lift('stood')}
     ${lift('flare_takes')}
     ${lift('near_pass')}
     ${lift('burst_felt')}
     ${lift('seeing')}
     ${lift('step_missiles').replace(/ as any/g, '')}
     return (at, round, behind)=>{ bandit.pos={ ...at };
       const m={ active:true, kind:'9m', record:NINE, mesh:{ visible:true, position:new THREE.Vector3(), quaternion:new THREE.Quaternion() }, px:0, py:3000, pz:0,
         vx:round.x, vy:round.y, vz:round.z, life:10, flew:2, target:bandit, burn:1, loose:false, blind:0, window:false, rejected:0, least:1e9, smoke_acc:0, enemy:false };
       missiles.length=0; missiles.push(m); step_missiles(1/60, behind); return m; };`
  )(THREE, seeker_sight, seeker_break, seeker_steer)
  const ticked = (p: W) => ({ x: p.x, y: p.y, z: p.z - 250 / 60 }) // the jet a tick on, crossing at 250 m/s
  it("steers a 9M at the jet as he stood at the round's time", () => {
    const at = { x: 1500, y: 3000, z: 300 },
      round = { x: 600, y: 0, z: 0 }
    const lockstep = heater(at, round, 0),
      framed = heater(ticked(at), round, 1 / 60)
    expect(lockstep.active).toBe(true)
    expect(
      Math.abs(framed.vx - lockstep.vx) +
        Math.abs(framed.vy - lockstep.vy) +
        Math.abs(framed.vz - lockstep.vz)
    ).toBeLessThan(1e-9)
  })
  it("fuses a 9M on the jet as he stood at the round's time", () => {
    const at = { x: 6, y: 3000, z: 8 },
      round = { x: 600, y: 0, z: 0 } // the true miss 5.1 m; a tick ahead it read 1.2 m
    const lockstep = heater(at, round, 0),
      framed = heater(ticked(at), round, 1 / 60)
    expect(lockstep.active).toBe(false)
    expect(lockstep.burst).toBeCloseTo(5.08, 2)
    expect(framed.active).toBe(false)
    expect(framed.burst).toBeCloseTo(lockstep.burst, 9)
  })
  // The 9M closes 10-15 m a step against a 12 m fuse: one that will fly on
  // nearer holds its fire for the step that brings it nearest, wherever its
  // steps fall. Burst in the first step inside the fuse, a round flying dead at
  // the jet went off up to 12 m short, beyond the 5.5 m that kills.
  it('holds a 9M that is still closing for its closest approach', () => {
    const round = { x: 800, y: 0, z: -250 } // flying dead at him, 13.3 m nearer each step
    for (let ahead = 1; ahead <= 25; ahead++) {
      const m = heater({ x: ahead, y: 3000, z: 0 }, round, 0)
      expect(m.active, `${ahead} m ahead`).toBe(ahead > 800 / 60)
      if (!m.active) expect(m.burst, `${ahead} m ahead`).toBeCloseTo(0, 9)
    }
  })

  // The AMRAAM's core is handed the jet at the round's own time and flies him
  // on across the step itself (round.go Advance): handed where he stands, he
  // was flown a tick too far.
  const radar = new Function(
    'THREE',
    'RADAR_FRAME',
    `let sim_time=10, crash_t=0, bandit_acc=0, debt=0, bandit_locked=true, bandit_fed=true, has_enemy=true, own_kills=0, battle_tick=0, next=null, radar_stamp=10;
     const MULTIPLAYER=false, remotes=new Map(), TWELVE=${JSON.stringify(MISSILES['120c'])}, burner=(st)=>st.reheat??0;
     const RADAR={ silent:()=>false, stt:7, time:50, tracks:[{ id:7, x:5000, y:3000, z:0, vx:-250, vy:0, vz:0, at:50 }] };   // painted this frame where he stands
     const ownship={ pos:{ x:0, y:3000, z:0 }, velx:250, vely:0, velz:0, fwd:{ x:1, y:0, z:0 }, up:{ x:0, y:1, z:0 }, right:{ x:0, y:0, z:1 } };
     const bandit={ pos:{ x:5000, y:3000, z:0 }, velx:-250, vely:0, velz:0, fwd:{ x:-1, y:0, z:0 }, up:{ x:0, y:1, z:0 }, right:{ x:0, y:0, z:-1 }, speed:250, group:{ visible:true } };
     const search_target=()=>null, flight_debt=()=>debt, flight_wind=()=>({ x:0, y:0, z:0 }), cheat=()=>false, jammer_loud=()=>false, round_smoke=()=>{};
     const round_steer=()=>{};   // the round's turn is "are drawn pointing into the air they fly through"
     const handed=[], blasts=[], booms=[];
     let distracted=0, hit_flash=0;
     const audio_hit=()=>{}, jet_sparks=()=>{};
     const round_step=(_slot,_dt,support,truth,beacon)=>{ handed.push({ support, truth, beacon }); return next; };
     const stores_laden=()=>0, round_drop=()=>{}, round_distract=()=>{ distracted++; return false; }, post_round=()=>{}, crash_ownship=()=>{}, jet_destroy=()=>{}, splash=()=>{}, sunk=(x,y,z)=>y<=0;
     const playback=null, TANKER_HULK=29, jets_other=()=>[bandit];
     const explosion_at=(x,y,z)=>booms.push({ x, y, z }), wreck_round=()=>{}, battle_aim=(st)=>({ position:{ ...st.pos } });
     const battle_blast=(target,burst)=>{ blasts.push({ target, burst }); return { judged:0, spot:null, mask:0, kill:false, impacts:[] }; };
     ${lift('drifted')}
     ${lift('ahead')}
     ${lift('stood')}
     ${lift('filed')}
     ${lift('radar_target')}
     ${lift('hulk_of')}
     ${lift('foes')}
     ${lift('hunted')}
     ${lift('burst_felt')}
     ${lift('step_guided')}
     return { ownship, bandit, handed, blasts, booms, RADAR, distracted:()=>distracted, feed:(fed)=>{ bandit_fed=fed; }, enemy:(on)=>{ has_enemy=on; }, fly:(enemy, behind, own, state)=>{ debt=own; next=state;
       const m={ active:true, kind:'120c', record:TWELVE, enemy, target:enemy?null:bandit, track:7, slot:0, smoke_acc:0, mesh:{ visible:true, position:new THREE.Vector3(), quaternion:new THREE.Quaternion() } };
       step_guided(m, 1/60, behind); return m; },
       hunt:(m, state)=>{ debt=0; next=state; m=m??{ active:true, kind:'120c', record:TWELVE, enemy:false, target:null, track:null, hunting:true, slot:0, smoke_acc:0, px:0, py:3000, pz:0, vx:800, vy:0, vz:0, mesh:{ visible:true, position:new THREE.Vector3(), quaternion:new THREE.Quaternion() } };   // a VISUAL shot after nothing (#307)
       step_guided(m, 1/60, 0); return m; } };`
  )
  const flying = {
    alive: true,
    phase: 0,
    x: 1000,
    y: 3000,
    z: 0,
    vx: 800,
    vy: 0,
    vz: 0,
    range: 4000,
    stale: 0,
    time: 2,
    life: 40,
    fused: false,
    mach: 2.4,
    least: 4000,
    struck: { x: 0, y: 0, z: 0 },
  }
  it("hands an AMRAAM's core the bandit as he stood at the round's time", () => {
    const world = radar(THREE, FRAME)
    world.fly(false, 1 / 60, 0, flying) // the bandit flew the tick before the round stepped; his own debt is none
    expect(world.handed[0].truth.position.x).toBeCloseTo(5000 + 250 / 60, 9)
    expect(world.handed[0].support.position.x).toBeCloseTo(5000 + 250 / 60, 9) // the datalink's estimate is of him at the same time
  })
  it("supports an AMRAAM with what the radar's trackfile holds of the bandit, not where he is", () => {
    const world = radar(THREE, FRAME)
    // last painted 2 s ago flying west along z=0; he has turned 600 m north since
    world.RADAR.tracks[0] = { id: 7, x: 5500, y: 3000, z: 0, vx: -250, vy: 0, vz: 0, at: 48 }
    world.bandit.pos.z = 600
    world.fly(false, 1 / 60, 0, flying)
    expect(world.handed[0].truth.position.z).toBe(600)
    expect(world.handed[0].support.position.z).toBe(0)
    expect(world.handed[0].support.position.x).toBeCloseTo(5000 + 250 / 60, 9) // the file carried on its two seconds, to the round's time
  })
  it("carries no miss for an AMRAAM whose seeker has not yet measured one (#305)", () => {
    expect(radar(THREE, FRAME).fly(false, 1 / 60, 0, { ...flying, least: 0 }).least).toBeUndefined() // the core's 0 is "never measured", which the recording read as a direct hit
    expect(radar(THREE, FRAME).fly(false, 1 / 60, 0, flying).least).toBe(4000)
  })
  it("reads an AMRAAM's time left back from its core, so a spent round is known spent (#302)", () => {
    for (const life of [40, 0, -3]) expect(radar(THREE, FRAME).fly(false, 1 / 60, 0, { ...flying, life }).life).toBe(life)
  })
  it('supports nothing once the trackfile has missed a scan frame', () => {
    const world = radar(THREE, FRAME)
    world.RADAR.tracks[0].at = 50 - FRAME - 0.1
    world.fly(false, 1 / 60, 0, flying)
    expect(world.handed[0].truth).not.toBeNull()
    expect(world.handed[0].support).toBeNull()
  })
  it("supports the bandit's AMRAAM only while his lock is fed", () => {
    const world = radar(THREE, FRAME)
    world.feed(false) // his STT coasts on memory: the notch or our jammer starves it
    world.fly(true, 1 / 60, 0, flying)
    expect(world.handed[0].truth).not.toBeNull()
    expect(world.handed[0].support).toBeNull()
    world.feed(true)
    world.fly(true, 1 / 60, 0, flying)
    expect(world.handed[1].support).toEqual(world.handed[1].truth)
  })
  it("hands the bandit's AMRAAM the pilot as he stood at the round's time, his own debt counted", () => {
    const world = radar(THREE, FRAME)
    world.fly(true, 1 / 60, 0.002, flying) // the pilot's core stepped to within 2 ms of the frame's clock
    expect(world.handed[0].truth.position.x).toBeCloseTo(
      -250 * (1 / 60 - 0.002),
      9
    )
  })
  it("judges an AMRAAM's burst against the jet as he stood as it burst", () => {
    const world = radar(THREE, FRAME)
    world.fly(false, 1 / 60, 0, {
      ...flying,
      fused: true,
      x: 4990,
      y: 3005,
      z: 0,
      struck: { x: 4995.8, y: 3000, z: 0 },
    })
    expect(world.blasts).toHaveLength(1)
    // the burst 5.8 m short of him and 5 m above, kept from where he stands now
    expect(world.blasts[0].burst).toEqual({
      x: 4990 - 4995.8 + 5000,
      y: 3005,
      z: 0,
    })
    expect(world.booms[0]).toEqual(world.blasts[0].burst)
  })
  it('shows a VISUAL round after nothing the bandit as it hunts, and makes it his once its own seeker takes him (#307)', () => {
    const world = radar(THREE, FRAME)
    Object.assign(world.bandit, { jamming: true, chaffed: 9.5, bloom: { x: 5000, y: 3000, z: 0 } }) // radiating, and a bloom half a second old
    const m = world.hunt(null, { ...flying, searching: true })
    expect(world.handed[0].truth.position.x).toBe(5000) // shown him: the core decides whether he is in its circle
    expect(world.handed[0].support).toBeNull()
    expect(world.handed[0].beacon, 'his jamming draws no round that has not taken him').toBe(false)
    expect(world.distracted(), 'nor can his chaff seduce it').toBe(0)
    expect([m.target, m.hunting], 'the core has not taken him: not his round yet').toEqual([null, true])
    world.hunt(m, { ...flying, searching: false })
    expect([m.target, m.hunting], "its seeker took him: the round is his").toEqual([world.bandit, false])
    world.hunt(m, { ...flying, searching: false })
    expect(world.handed[2].beacon, 'his jamming draws it from then, as it does a round fired after him').toBe(true)
    expect(world.distracted()).toBe(1)
  })
  it('judges a hunting round that bursts on the bandit against him (#307)', () => {
    const world = radar(THREE, FRAME)
    const m = world.hunt(null, { ...flying, searching: false, fused: true, x: 4990, y: 3005, z: 0, struck: { x: 4995.8, y: 3000, z: 0 } }) // the core fuses only on a jet its seeker took
    expect(m.target).toBe(world.bandit)
    expect(world.blasts).toHaveLength(1)
    expect(world.blasts[0].target).toBe(0)
  })
  it('judges a hunting round the core fuses while still searching against the jet it was shown, and makes it his', () => {
    const world = radar(THREE, FRAME)
    const m = world.hunt(null, { ...flying, searching: true, fused: true, x: 4990, y: 3005, z: 0, struck: { x: 4995.8, y: 3000, z: 0 } }) // fused on its truth before its seeker took him
    expect([m.target, m.hunting]).toEqual([world.bandit, false])
    expect(world.blasts).toHaveLength(1)
    expect(world.blasts[0]).toEqual({ target: 0, burst: { x: 4990 - 4995.8 + 5000, y: 3005, z: 0 } })
  })
  it("never makes the bandit's own round his, whatever a pooled slot left (#307)", () => {
    const world = radar(THREE, FRAME)
    const m = world.hunt({ active: true, kind: '120c', record: MISSILES['120c'], enemy: true, target: null, track: null, hunting: true, slot: 0, smoke_acc: 0, mesh: { visible: true, position: new THREE.Vector3(), quaternion: new THREE.Quaternion() } }, { ...flying, searching: false })
    expect(world.handed[0].truth.position.x).toBe(0) // it chases us
    expect(m.target).toBeNull()
  })
  it('shows a round after no one nothing when it is not hunting', () => {
    const world = radar(THREE, FRAME)
    const m = world.hunt({ active: true, kind: '120c', record: MISSILES['120c'], enemy: false, target: null, track: null, hunting: false, slot: 0, smoke_acc: 0, mesh: { visible: true, position: new THREE.Vector3(), quaternion: new THREE.Quaternion() } }, { ...flying, searching: false })
    expect(world.handed[0].truth).toBeNull()
    expect(m.target).toBeNull()
    world.enemy(false) // the bandit destroyed: a hunting round has nothing to find in his wreck
    world.hunt(null, { ...flying, searching: true })
    expect(world.handed[1].truth).toBeNull()
  })
  // launched is what launch_amraam hands the round's core for a shot after
  // the given target and track: whether it hunts its boresight.
  const launched = (target: object | null, track: number | null) => {
    const calls: unknown[][] = []
    new Function(
      'calls',
      'target',
      'track',
      `const missiles=[{ active:false, mesh:{ visible:false } }];
       const local_offset=()=>({ x:0, y:3000, z:0 }), amraam_departure=()=>({ name:null, velocity:{ x:300, y:0, z:0 } }), store_position=()=>null, dress_round=()=>{}, round_words=()=>undefined, round_record=()=>({ name:'120c' });
       const filed=(id)=>id===7?{ position:{ x:20000, y:3000, z:0 }, velocity:{ x:-250, y:0, z:0 } }:null, sighted=()=>null, search_target=()=>null;
       const round_launch=(...args)=>calls.push(args);
       ${lift('launch_amraam')}
       launch_amraam({}, target, track);`
    )(calls, target, track)
    return calls[0][5]
  }
  it('hunts its boresight only when fired after nothing: no jet in the circle and no trackfile (#307)', () => {
    expect(launched(null, null)).toBe(true)
    expect(launched({}, null), 'a VISUAL shot after a jet in the circle searches its whole cone').toBe(false)
    expect(launched(null, 7), 'a shot on a trackfile flies its datalink').toBe(false)
  })
})

// burstcheck.py reads the bandit's fused rounds out of the dev log by whose
// they were; the radar round's entries never said, so the probe could not see
// the AMRAAM that killed the pilot.
describe("the radar round's dev log", () => {
  it('says whose round it was, as the heater log does', () => {
    const shelf = { dev_missiles: [] as Record<string, unknown>[] }
    const post = new Function(
      'sim_time',
      'DEV_MODE',
      'dev_global',
      `${lift('post_round').replace(/ as any/g, '')}\nreturn post_round;`
    )(10, true, shelf)
    const round = {
      record: MISSILES['120c'],
      flew: 2,
      phase: 2,
      mach: 2,
      least: 4.2,
      took: 0,
      killed: true,
      mask: 1,
      burst: 4.2,
      judged: 4.2,
    }
    post({ ...round, enemy: true }, 'fuse')
    post({ ...round, enemy: false }, 'fuse')
    expect(shelf.dev_missiles.map((m) => [m.kind, m.enemy])).toEqual([
      ['120c', true],
      ['120c', false],
    ])
  })
})

describe("the director gunsight's solution", () => {
  it('lands the burst on the target in a wind, worked through the air at the muzzle', () => {
    // The rounds fly the air at the muzzle (battle.Fly), so the director is handed the jet's and the
    // target's velocities through it; the burst is then flown as the core flies it.
    const muzzle = { x: 0, y: 3000, z: 0 }, start = { x: 700, y: 3010, z: 80 }
    const miss = (wind: W, subtract: boolean) => {
      const own = plus({ x: 250, y: 0, z: 0 }, wind), drift = plus({ x: 200, y: 0, z: 60 }, wind)
      const bore = aim(muzzle, subtract ? minus(own, wind) : own, start, subtract ? minus(drift, wind) : drift, 3000)
      let p = { ...muzzle }, v = plus(scale(bore, MUZZLE), own), closest = Infinity
      const dt = 1 / 480
      for (let t = 0; t < 3; t += dt) {
        const through = minus(v, wind), s = size(through)
        v = plus(wind, scale(through, 1 / (1 + (s * dt) / length(p.y))))
        v.y -= GRAVITY * dt
        p = plus(p, scale(v, dt))
        closest = Math.min(closest, size(minus(p, plus(start, scale(drift, t + dt)))))
      }
      return closest
    }
    const calm = miss(still, true) // the director's own error, which the wind must not add to
    expect(calm).toBeLessThan(1)
    expect(Math.abs(miss(gale, true) - calm)).toBeLessThan(0.01)
    expect(miss(gale, false) - calm).toBeGreaterThan(0.3) // over the ground, the wind the rounds are carried by moves the burst off him: two thirds of a metre at 700 m in this gale
    expect(source).toMatch(/const mw=flight_wind\(muz\.x,muz\.y,muz\.z\);\n\t\t\tconst solution=pipper_impact\(muz,gun_line\(ownship,_hud_round\),\{x:\(ownship\.velx\?\?ownship\.fwd\.x\*ownship\.speed\)-mw\.x,/)
    expect(source).toMatch(/\{x:\(boxed\.velx\?\?boxed\.fwd\.x\*boxed\.speed\)-mw\.x,y:\(boxed\.vely\?\?boxed\.fwd\.y\*boxed\.speed\)-mw\.y,z:\(boxed\.velz\?\?boxed\.fwd\.z\*boxed\.speed\)-mw\.z\}/)
  })
})

// A 9M out of time (#302): its power out at 20 s, the seeker and the fins die
// and the fuse goes safe, and it coasts on, falling, until its timed fuze blows
// it up its record's four seconds later, as the Sidewinder's does. It vanished in
// mid-air before, and so did one whose guidance gave up on a target it could
// not catch.
describe('a 9M out of time', () => {
  type Flown = { round: Record<string, unknown>; track: { y: number; loose: boolean }[]; booms: { x: number; y: number; z: number }[]; word: string }
  const sortie = new Function(
    'THREE',
    'seeker_sight',
    'seeker_break',
    'seeker_steer',
    `let sim_time=10, crash_t=0, bandit_acc=0;
     const NINE=${JSON.stringify(MISSILES['9m'])}, flight_wind=()=>({ x:0, y:0, z:0 }), flight_debt=()=>0, missiles=[], ownship={ pos:{ x:0, y:0, z:0 } }, booms=[];
     const bandit={ group:{ visible:true }, fwd:{ x:-1, y:0, z:0 }, speed:250, velx:-250, vely:0, velz:0, pos:{ x:600, y:3000, z:0 } };
     const MULTIPLAYER=false, DEV_MODE=false, has_enemy=false;
     const step_guided=()=>{}, hulk_of=()=>null, splash=()=>{}, round_smoke=()=>{}, decoy_lure=(p)=>({ x:p.x, y:p.y-30, z:p.z }), sunk=(x,y,z)=>y<=0, explosion_at=(x,y,z)=>booms.push({ x, y, z }), wreck_round=()=>{};
     const round_steer=()=>{};
     ${lift('ahead')}
     ${lift('stood')}
     ${lift('flare_takes')}
     ${lift('near_pass')}
     ${lift('burst_felt')}
     ${lift('seeing')}
     ${lift('seeker_word')}
     ${lift('step_missiles').replace(/ as any/g, '')}
     return (extra, seconds, target)=>{ if(target) Object.assign(bandit, target); booms.length=0;
       const round={ active:true, kind:'9m', record:NINE, mesh:{ visible:true, position:new THREE.Vector3(), quaternion:new THREE.Quaternion() }, px:0, py:3000, pz:0,
         vx:400, vy:0, vz:0, life:10, flew:2, target:null, burn:0, loose:false, blind:0, window:false, rejected:0, least:1e9, smoke_acc:0, enemy:false, ...extra };
       if(extra.target==="bandit") round.target=bandit;
       missiles.length=0; missiles.push(round); const track=[];
       for(let k=0;k<seconds*60&&round.active;k++){ sim_time+=1/60; step_missiles(1/60,0); track.push({ y:round.py, loose:round.loose }); }
       return { round, track, booms, word:seeker_word(round) }; };`
  )(THREE, seeker_sight, seeker_break, seeker_steer) as (extra: Record<string, unknown>, seconds: number, target?: Record<string, unknown>) => Flown
  it('coasts on, falling, and blows itself up four seconds after its time runs out', () => {
    const { round, track, booms } = sortie({ life: 0.5 }, 10)
    expect(round.active).toBe(false)
    expect(round.fate).toBe('destruct')
    expect(track.length).toBeGreaterThanOrEqual(Math.floor(4.5 * 60) - 1) // it flew its half second and then its four
    expect(track.length).toBeLessThanOrEqual(Math.ceil(4.5 * 60) + 1)
    expect(track[track.length - 2].loose).toBe(true)
    expect(track[track.length - 2].y).toBeLessThan(3000 - 50) // it fell as it coasted
    expect(booms).toEqual([{ x: round.px, y: round.py, z: round.pz }])
  })
  it('drops the flare it was chasing once spent: the weapon view calls it loose, not on a lure', () => {
    const { round, word } = sortie({ life: 0.1, blind: 10, lx: 2000, ly: 3000, lz: 0 }, 0.5)
    expect(round.active).toBe(true)
    expect(word).toBe('loose')
  })
  it('keeps its fuse safe once spent, passing through a jet without bursting', () => {
    const { round, booms } = sortie({ life: 0.1, target: 'bandit', flew: 2 }, 2)
    expect(round.fate).not.toBe('fuse')
    expect(round.active).toBe(true) // still coasting at two seconds: it passed him at about 0.9 s
    expect(booms).toEqual([])
  })
  it('coasts to its self-destruct when its guidance gives up on a jet it cannot catch', () => {
    const { round, track } = sortie({ target: 'bandit', vx: 290 }, 0.05, { pos: { x: 2000, y: 3000, z: 0 }, fwd: { x: 1, y: 0, z: 0 }, speed: 300, velx: 300 }) // he runs at 300 m/s, the round closes at 10
    expect(track.length).toBeGreaterThan(1) // the round flew on past its first step
    expect(round.active).toBe(true)
    expect(round.life).toBeLessThanOrEqual(0)
    expect(round.why).toBe('energy')
  })
})
