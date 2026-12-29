// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import type { Points } from './cockpit'
import { CAUTIONS, type Canvas, type Flight, type Game, type Pen, type Station, type Wire } from './station'
import { known } from './su57-letters'
import * as station from './su57-station'
import { NAMELESS, name as called, row } from './su57-names'

const D = Math.PI / 180
const file = fileURLToPath(new URL('../assets/su57-cockpit.json', import.meta.url))
const there = existsSync(file)
const points = (there ? JSON.parse(readFileSync(file, 'utf8')) : { joints: {}, cockpit: {} }) as Points & { cockpit: { screens: Record<string, unknown> } }

// flying is a jet at 6 km going true north where a compass reads 10 degrees more, with
// a target 20 km ahead and its missiles aboard.
function flying(more: Partial<Flight> = {}): Flight {
  const level = { forward: { x: 0, y: 0, z: -1 }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: 1, z: 0 } }
  const target = { name: 'one', type: '', toward: { x: 0.1, y: 0, z: -1 }, north: 20000, east: 2000, altitude: 6000, heading: Math.PI, speed: 250, range: 20100, closure: 480, kind: 'hostile', source: 'radar', chosen: true } as const
  const far = { ...target, name: 'two', range: 40000, north: 40000, chosen: false }
  return {
    time: 100, clock: 43200, day: 20000, power: { battery: true, main: true }, lights: { instrument: 0.5, console: 0.5, warning: 1, night: false, test: false },
    body: level, head: level, path: { x: 0, y: -0.05, z: -1 }, heading: 0, variation: -10 * D, track: 2 * D, pitch: 0, roll: 0, alpha: 3 * D, slip: 0, side: 0, position: { latitude: 0, longitude: 0, altitude: 6000 }, grounded: false,
    airspeed: 180, true: 250, groundspeed: 240, mach: 0.78, climb: 0, acceleration: 0, load: 1, most: 3, least: 0.8, altitude: 6000, pressure: 1013, sea: 1013, outside: -24, wind: { from: 0, speed: 0 }, radar: null, floor: 200, weight: 26000,
    engines: [0, 1].map(() => ({ speed: 0.9, fan: 0.85, heat: 700, nozzle: 0.2, oil: 300, flow: 0.8, thrust: 0.7, reheat: false })), throttles: [0.7, 0.7],
    fuel: { inside: 6000, capacity: 10300, outside: 0, flow: 1.6, joker: 3000, bingo: 2000, dump: false }, hydraulics: [1, 1], auxiliary: 0, cabin: 2400, stick: { right: 0, aft: 0, yaw: 0 }, trim: { pitch: 0, roll: 0, yaw: 0 }, steering: false,
    gear: 0, drive: (name) => (name === 'bay.main.forward' ? 0.5 : 0),
    autopilot: { on: false, throttle: false, altitude: null, heading: null, speed: null }, director: null, mode: 'missile', armed: true,
    weapon: { name: 'r77m', station: 2, count: 4, ready: true, toward: { x: 0.1, y: 0, z: -1 }, time: 40 }, zone: { least: 3000, sure: 28000, most: 62000 },
    loads: [{ station: 1, fixture: '', name: 'r74m2', count: 1 }, { station: 2, fixture: '', name: 'r77m', count: 1 }, { station: 3, fixture: '', name: 'r77m', count: 1 }, { station: 4, fixture: '', name: '', count: 0 }],
    rounds: [], gun: 150, shots: [], contacts: [target, far, { ...target, name: 'friend', kind: 'friend', range: 900, chosen: false }], target,
    scan: { on: true, mode: 'track', half: 60 * D, middle: 0, elevation: 0, bars: 4, sweep: 5 * D, tilt: 1 * D, range: 160000 }, cursor: null, threats: [{ name: 'x', letters: '18', bearing: 0.3, level: 'lock', airborne: true, place: null }],
    countermeasures: { chaff: 60, flares: 30, jamming: false }, route: [1, 2, 3].map((number) => ({ number, name: '', north: 30000 * number, east: 0, altitude: null })),
    steer: { number: 2, name: '', bearing: 0, range: 60000, time: null, off: 0, altitude: 5000 }, selected: { heading: 0.5, course: 1 }, beacon: null, landing: null, radios: ['124.000', '243.000'], code: '7077', cautions: [], caution: false, alarm: '', own: null,
    ...more,
  }
}

// SWITCHES are the game's as engine.ts pit_wiring has them, by their positions at the start.
const SWITCHES = {
  master_arm: 1, gear_handle: 0, fuel_dump: 1, fuel_probe: 1, lights_landing: 1, battery: 0, generator_left: 0, generator_right: 0, auxiliary_power: 1, engine_crank: 1, sensor_radar: 2, sensor_infrared: 2, jammer_mode: 3, canopy_switch: 1, lights_mode: 1, lights_test: 1,
  lights_warning: 1, lights_instrument: 0.5, lights_flood: 0, lights_console: 0.5, lights_position: 0, symbology_brightness: 1, upfront_brightness: 1, display_left_brightness: 0.8, display_right_brightness: 0.8, upfront_volume_1: 0.5, upfront_volume_2: 0.5,
  stick_trim_longitudinal: 0, throttle_speedbrake: 1, throttle_dispense: 1, stick_weapon: 1, seat_height: 0, seat_bucket: 0.25,
}
type Held = Record<keyof typeof SWITCHES, number>
interface Desk { game: Game; held: Held; done: string[]; refuse: { now: boolean } }
function desk(): Desk {
  const held: Held = { ...SWITCHES }, done: string[] = [], refuse = { now: false }, secured = { fire_left: 0, fire_right: 0 }
  const wires: Record<string, Wire> = {}
  for (const name of Object.keys(SWITCHES) as (keyof Held)[]) wires[name] = { read: () => held[name], set: (v) => void (held[name] = v) }
  for (const name of ['fire_left', 'fire_right'] as const) wires[name] = { read: () => secured[name], press: () => { secured[name] = 1 - secured[name]; done.push(name) } }
  for (const name of ['master_caution', 'extinguisher', 'upfront_identify']) wires[name] = { press: () => void done.push(name) }
  wires.canopy_jettison = { read: () => 0, pull: () => void done.push('canopy_jettison') }
  const note = (what: string) => (...list: unknown[]) => void done.push([what, ...list].join(' ').trim())
  const game: Game = {
    type: 'su57', wires, act: note('act'), enter: (what, value) => { done.push(`enter ${what} ${value}`); return !refuse.now }, clear: note('clear'), hold: note('hold'), choose: note('choose'), select: note('select'), steer: note('steer'),
    ground: () => 0, language: () => 'russian', say: note('say'), ring: note('ring'),
  }
  return { game, held, done, refuse }
}
// seat is a cockpit started and shown one frame.
function seat(f = flying()) {
  const at = desk(), own = station.kept(points)
  let now: Flight = f
  const wires = station.wired(at.game, own, () => now)
  return { ...at, own, wires, press: (...names: string[]) => names.forEach((name) => wires[name].press!()), fly: (more: Partial<Flight>) => void (now = flying(more)) }
}

describe('the words', () => {
  it('has every caution in both languages, in letters it can write', () => {
    for (const name of CAUTIONS) for (const words of station.CAUTIONS[name]) expect(known(words) && words !== '', `${name}: ${words}`).toBe(true)
  })
})

describe('what the screens read', () => {
  const own = station.kept(points)
  it('turns everything that has a direction onto the compass alike', () => {
    const s = station.picture(flying(), own, 'ru'), bearing = Math.atan2(s.contacts[0].east, s.contacts[0].north)
    expect(s.heading).toBeCloseTo(10 * D)
    expect(bearing - s.heading).toBeCloseTo(Math.atan2(2000, 20000)) // off the nose as in the world
    expect(s.steer!.bearing - s.heading).toBeCloseTo(0)
    expect(s.track - s.heading).toBeCloseTo(2 * D)
    expect(s.contacts[0].heading - s.heading).toBeCloseTo(Math.PI)
  })
  it('has no time to a waypoint the jet does not near', () => expect(station.picture(flying(), own, 'ru').steer!.time).toBe(Infinity))
  it('counts what hangs, a rail left empty as none, and all the fuel', () => {
    const s = station.picture(flying({ fuel: { ...flying().fuel, outside: 500 } }), own, 'ru')
    expect(s.rounds.map((one) => `${one.station} ${one.name}`)).toEqual(['1 r74m2', '2 r77m', '3 r77m'])
    expect(s.fuel.left).toBe(6500)
    expect(s.bays['main.forward']).toBe(0.5)
  })
  it('holds the wheels to their own limit', () => {
    expect(station.picture(flying({ gear: 1 }), own, 'ru').limit * 3.6).toBeCloseTo(500)
    expect(station.picture(flying(), own, 'ru').limit * 3.6).toBeCloseTo(1400)
  })
  it('offers a missile for the surface as the game would let it go, and no other weapon so', () => {
    const offered = (name: string, ready: boolean) => station.picture(flying({ mode: 'ground', weapon: { ...flying().weapon!, name, ready } }), own, 'ru').launch
    expect([offered('kh58', true), offered('kh69', true), offered('kh58', false), offered('gun', true)]).toEqual([true, true, false, false])
    expect(station.picture(flying(), own, 'ru').launch).toBe(false) // an R-77M has its zone
  })
  it('names the panel six modes from the game four', () => {
    const weapon = (name: string) => ({ ...flying().weapon!, name }), mode = (more: Partial<Flight>, last = own.mode) => station.fighting(flying(more), { ...own, mode: last })
    expect(mode({})).toBe('far_air')
    expect(mode({}, 'intercept')).toBe('intercept')
    expect(mode({ weapon: weapon('r74m2') })).toBe('near_air')
    expect(mode({ mode: 'gun', weapon: weapon('gun') })).toBe('near_air')
    expect(mode({ mode: 'ground', weapon: weapon('kh69') })).toBe('far_surface')
    expect(mode({ mode: 'ground' }, 'near_surface')).toBe('near_surface')
    expect(mode({ mode: 'navigation' }, 'far_air')).toBe('navigation')
  })
  it('lays the path, the target and the seeker on the world, and nothing behind', () => {
    const s = station.sight(flying(), own)
    expect(s.path!.y).toBeCloseTo(-0.05)
    expect(s.target!.x).toBeCloseTo(0.1)
    expect(station.sight(flying({ target: { ...flying().target!, toward: { x: 0, y: 0, z: 1 } }, path: null }), own)).toMatchObject({ target: null, path: null, phase: null })
  })
  it('knows a take-off from a landing', () => {
    const mine = station.kept(points), phase = (more: Partial<Flight>) => (station.pass(flying(more), mine, 0.02), station.sight(flying(more), mine).phase)
    expect(phase({ gear: 1, grounded: true, groundspeed: 0 })).toBe('takeoff')
    expect(phase({ gear: 1, grounded: true, groundspeed: 70 })).toBe('takeoff')
    expect(phase({ gear: 0.5 })).toBe('takeoff')
    expect(phase({ gear: 0 })).toBe(null)
    expect(phase({ gear: 1 })).toBe('landing')
    expect(phase({ gear: 1, grounded: true, groundspeed: 60 })).toBe('landing')
  })
})

describe('the lamps', () => {
  const all = ['annunciator_1', 'annunciator_2', 'annunciator_3', 'annunciator_4', 'failure', 'fire_left', 'fire_right', 'gear_lamp']
  const lit = (more: Partial<Flight>) => [...station.lit(flying(more), all)].join(' ')
  const says = (name: Flight['cautions'][number]['name']): Partial<Flight> => ({ cautions: [{ name, level: 'caution' }] })
  it('lights each for its own fault', () => {
    expect(lit({})).toBe('')
    expect(lit(says('fuel_low'))).toBe('annunciator_1')
    expect(lit({ hydraulics: [1, 0.2] })).toBe('annunciator_2')
    expect(lit(says('generator_right'))).toBe('annunciator_3')
    expect(lit(says('engine_fire_right'))).toBe('annunciator_4 fire_right')
    expect(lit({ caution: true })).toBe('failure')
    expect(lit({ gear: 0.5 })).toBe('gear_lamp')
  })
  it('lights all in the test and none without power', () => {
    expect(lit({ lights: { ...flying().lights, test: true } }).split(' ')).toHaveLength(all.length)
    expect(lit({ caution: true, power: { battery: false, main: false } })).toBe('')
  })
})

describe('the pad', () => {
  it('types a frequency, a height and a waypoint', () => {
    const at = seat()
    at.press('radio', 'digit_1', 'digit_2', 'digit_4', 'digit_5', 'enter')
    expect(at.done).toEqual(['enter radio_one 124.5'])
    expect(at.own.entry).toBe(null)
    at.press('select_right_3', 'digit_1', 'digit_5', 'digit_0', 'digit_0', 'enter', 'select_left_3', 'digit_3', 'enter')
    expect(at.done.slice(1)).toEqual(['enter altitude 1500', 'steer 3'])
  })
  it('keeps what cannot be, marked wrong, until the next digit', () => {
    const at = seat()
    at.press('select_left_3', 'digit_9', 'enter')
    expect(at.own.entry).toEqual({ place: 'waypoint', digits: '9', wrong: true })
    at.press('digit_2')
    expect(at.own.entry).toEqual({ place: 'waypoint', digits: '2', wrong: false })
    at.press('radio', 'digit_1', 'digit_2', 'enter') // two digits are no frequency
    expect([at.own.entry!.wrong, at.done]).toEqual([true, []])
    at.refuse.now = true
    at.press('digit_1', 'digit_2', 'digit_4', 'enter')
    expect([at.own.entry!.wrong, at.done]).toEqual([true, ['enter radio_one 124']])
  })
  it('corrects, clears and lets go, and resets the caution with nothing typed', () => {
    const at = seat()
    at.press('radio', 'digit_1', 'digit_2', 'correct')
    expect(at.own.entry!.digits).toBe('1')
    at.press('clear')
    expect(at.own.entry!.digits).toBe('')
    at.press('reset')
    expect([at.own.entry, at.done]).toEqual([null, []])
    at.press('reset')
    expect(at.done).toEqual(['master_caution'])
  })
  it('turns the transponder round by its three keys', () => {
    const at = seat()
    at.press('console_b_8', 'console_b_7', 'console_b_6')
    expect(at.done).toEqual(['enter code 77', 'enter code 7177', 'enter code 7000'])
  })
})

describe('the modes', () => {
  it('takes the weapon each is for', () => {
    const at = seat()
    at.press('mode_near_air', 'mode_far_air', 'side_nvd', 'mode_far_surface', 'mode_navigation')
    expect(at.done).toEqual(['select r74m2', 'select r77m', 'select r77m', 'act mode.ground', 'act mode.air'])
    at.fly({ mode: 'ground', loads: [{ station: 2, fixture: '', name: 'kh58', count: 1 }] })
    at.done.length = 0
    at.press('mode_near_surface', 'mode_navigation', 'mode_near_air')
    expect(at.done).toEqual(['select kh58', 'act mode.ground', 'select gun'])
  })
  it('steps through the targets, the waypoints and the weapons', () => {
    const at = seat()
    at.press('designate', 'digit_1', 'select_right_2')
    expect(at.done).toEqual(['choose two', 'steer 3', 'select gun'])
  })
})

describe('the switches', () => {
  it('runs each the way its legends lie', () => {
    const { wires, held } = seat()
    const throws = (name: string, value: number, theirs: keyof Held, is: number) => {
      wires[name].set!(value)
      expect([held[theirs], wires[name].read!()], name).toEqual([is, value])
    }
    throws('gear', 0, 'gear_handle', 1) // down
    throws('gear', 1, 'gear_handle', 0)
    throws('fuel_dump', 1, 'fuel_dump', 0)
    throws('probe', 1, 'fuel_probe', 0)
    throws('console_a_5', 1, 'master_arm', 0)
    throws('side_2_1', 0, 'battery', 1)
    throws('side_2_3', 0, 'generator_right', 1)
    throws('side_2_8', 1, 'auxiliary_power', 0)
    throws('port_console_5', 1, 'engine_crank', 2)
    throws('jamming', 0, 'jammer_mode', 0)
    throws('jamming', 1, 'jammer_mode', 3)
    throws('emission_missile', 0, 'sensor_radar', 1) // silent
    throws('emission_missile', 1, 'sensor_radar', 2)
    throws('emission_optical', 1, 'sensor_infrared', 0) // searching
    throws('emission_optical', 0, 'sensor_infrared', 2)
    throws('headlights', 2, 'lights_landing', 0)
    throws('headlights', 1, 'lights_landing', 1)
    throws('headlights', 0, 'lights_landing', 0)
  })
  it('calls the braking parachutes out by one button and lets them go by the other', () => {
    const at = seat(), wires = at.game.wires as Record<string, Wire>, pressed = (stands: number, name: string) => {
      let count = 0
      wires.parachute_handle = { read: () => stands, press: () => void count++ }
      station.wired(at.game, at.own, () => flying())[name].press!()
      return count
    }
    expect([0, 1, 2].map((stands) => pressed(stands, 'parachute_deploy'))).toEqual([1, 0, 0]) // in, called for, gone
    expect([0, 1, 2].map((stands) => pressed(stands, 'parachute_release'))).toEqual([0, 1, 0])
  })
  it('runs the seat up and down by its switch, which stands thrown while the motor runs', () => {
    const at = seat(), wires = at.game.wires as Record<string, Wire>, runs: number[] = []
    wires.seat_height = { read: () => at.held.seat_height, act: (way) => void runs.push(way) }
    const made = station.wired(at.game, at.own, () => flying())
    made.seat_height.act!(1)
    made.seat_height.act!(-1)
    expect(runs).toEqual([1, -1])
    expect([-1, 0, 1].map((way) => { at.held.seat_height = way; return made.seat_height.read!() })).toEqual([0, 1, 2])
    expect(made.seat_bucket.read!()).toBe(0.25)
  })
  it('shuts an engine down and lets its bottle go with one key, and opens it again without', () => {
    const at = seat()
    at.press('fire_left', 'fire_left')
    expect(at.done).toEqual(['fire_left', 'extinguisher', 'fire_left'])
  })
  it('runs the pedals while their switch is thrown', () => {
    const own = station.kept({ joints: { pedals: { positions: 3, rest: 1 } } } as unknown as Points)
    station.pass(flying(), own, 1)
    expect(own.feet).toBe(0)
    own.switches.pedals = 2
    for (let k = 0; k < 10; k++) station.pass(flying(), own, 1)
    expect(own.feet).toBe(1)
  })
})

// a canvas and a pen that check each number they are handed
function canvas(): Canvas {
  const held: Record<string, unknown> = {}
  return new Proxy(held, {
    get: (_, name: string) => (name in held ? held[name] : (...list: unknown[]) => { for (const v of list.flat()) if (typeof v === 'number') expect(Number.isFinite(v), `${name}(${list})`).toBe(true) }),
    set: (_, name: string, value) => ((held[name] = value), true),
  }) as unknown as Canvas
}

describe.skipIf(!there)('with its points file', () => {
  const begin = (f = flying()): { at: Desk; made: Station; f: Flight } => {
    const at = desk(), made = station.start(at.game, points)
    made.step!(f, 0.02)
    return { at, made, f }
  }
  it('has a joint for each wire and a glass for each face', () => {
    const { made } = begin()
    expect(Object.keys(made.wires).filter((name) => !points.joints[name])).toEqual([])
    expect(made.faces.map((face) => face.glass).filter((glass) => !points.cockpit.screens[glass])).toEqual([])
    expect(Object.keys(points.cockpit.screens).filter((glass) => !made.faces.some((face) => face.glass === glass))).toEqual([])
  })
  it('gives each reading a value its joint can take', () => {
    const { made } = begin()
    for (const [name, wire] of Object.entries(made.wires)) {
      if (!wire.read) continue
      const keys = points.joints[name].keys!, value = wire.read()
      expect(value >= keys[0][0] && value <= keys[keys.length - 1][0], `${name} reads ${value}`).toBe(true)
    }
  })
  it("stands the seat on rails the engine lifts the eye by, with all that rides it", () => {
    const { seat_bucket: bucket, seat_height: lever } = points.joints as unknown as Record<string, { motion: string; axis: number[]; drive: string; flown?: boolean; keys: number[][]; positions?: number; springs?: number[] }>
    expect(bucket).toMatchObject({ motion: 'slide', drive: 'cockpit.seat_bucket', flown: true }) // what engine.ts reads in seat_rise
    expect(bucket.axis[1]).toBeGreaterThan(0.9)
    const low = bucket.keys[0], high = bucket.keys[bucket.keys.length - 1]
    expect([low[0], high[0]]).toEqual([-1, 1])
    expect(high[1]).toBeGreaterThan(0.03)
    expect(low[1]).toBeCloseTo(-high[1], 6)
    expect([lever.positions, lever.springs, lever.flown]).toEqual([3, [0, 2], undefined])
    expect(Object.entries(points.joints).filter(([, one]) => (one as { parent?: string }).parent === 'seat_bucket').map(([name]) => name).sort()).toEqual(['eject', 'harness_lock', 'oxygen_emergency', 'seat_height'])
  })
  it('lights the lamps the file names', () => {
    const { made, f } = begin()
    expect([...made.lamps!({ ...f, lights: { ...f.lights, test: true } })].sort()).toEqual(Object.keys(points.cockpit.lamps ?? {}).sort())
  })
  it('holds each guard over a switch by the field the engine reads', () => {
    const guards = Object.entries(points.joints).filter(([name]) => name.endsWith('_guard'))
    expect(guards.length).toBeGreaterThan(5)
    for (const [name, joint] of guards) expect([joint.holds?.drive, joint.holds?.value], name).toEqual([`cockpit.${name.slice(0, -6)}`, 0])
  })
  it('draws everything, in flight, on the ground and while typing, and goes dark without power', () => {
    for (const f of [flying(), flying({ grounded: true, gear: 1, target: null, weapon: null, zone: null, scan: null, contacts: [], steer: null, route: [], path: null, radios: [] })]) {
      const { made } = begin(f)
      for (const press of ['radio', 'digit_1', 'digit_2', 'digit_3', 'digit_4']) made.wires[press].press!()
      const lines: number[][] = [], pen = { path: (line: readonly number[]) => void lines.push([...line]) } as unknown as Pen
      for (const face of made.faces) face.draw(canvas(), f)
      made.symbols!.draw(pen, f, 1)
      expect(lines.length).toBeGreaterThan(20)
      expect(lines.flat().every(Number.isFinite)).toBe(true)
    }
    const { made } = begin(), dark = flying({ power: { battery: false, main: false } }), battery = flying({ power: { battery: true, main: false } })
    const on = (f: Flight) => made.faces.filter((face) => face.bright && face.bright(f) > 0).map((face) => face.glass)
    expect(on(dark)).toEqual([])
    expect(on(battery).sort()).toEqual(['console_code', 'pillar_window', 'upfront_screen'])
    expect(on(flying())).toHaveLength(made.faces.length - 1) // the dial is lit from without
  })
  it("works the large screens' keys", () => {
    const { at, made } = begin()
    made.wires.display_left_bottom_3.press!()
    expect(at.done).toEqual(['choose two'])
  })

  it('names each control the pointer can rest on, or says it has none', () => {
    const grips = Object.keys((points.cockpit as unknown as { grips: Record<string, unknown> }).grips), none = (control: string) => NAMELESS.includes(control) || NAMELESS.includes(row(control))
    expect(grips.length).toBeGreaterThan(200)
    expect(grips.filter((control) => !called(control) === !none(control))).toEqual([]) // one or the other, never both
  })
})
