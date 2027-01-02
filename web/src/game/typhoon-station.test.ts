// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import type { Points } from './cockpit'
import * as combiner from './combiner'
import * as formats from './formats'
import * as indicators from './indicators'
import { CAUTIONS, type Canvas, type Face, type Flight, type Game, type Pen, type Wire } from './station'
import * as station from './typhoon-station'

const file = ['typhoon-cockpit', 'typhoon-cockpit-new'].map((name) => fileURLToPath(new URL(`../assets/${name}.json`, import.meta.url))).find(existsSync) // -new while it is being made
const built = file ? (JSON.parse(readFileSync(file, 'utf8')) as Points) : null
const D = Math.PI / 180

// KEYS are the keys that are little screens. bare is a cockpit of nothing but the
// controls and glasses this module asks for by name.
const KEYS = [
  ...formats.DISPLAYS.flatMap((display) => [...['left', 'right'].flatMap((side) => [1, 2, 3, 4, 5, 6].map((n) => `display_${display}_${side}_${n}`)), ...[1, 2, 3, 4, 5].map((n) => `display_${display}_foot_${n}`)]),
  ...Array.from({ length: 12 }, (_, k) => `entry_${k + 1}`), ...[1, 2, 3, 4, 5].map((n) => `head_${n}`), ...['left', 'right'].flatMap((side) => [1, 2, 3].map((n) => `head_${side}_${n}`)), 'standby_left', 'standby_right',
]
const corners = [[0, 0.01, 0], [0, 0.01, 0.01], [0, 0, 0.01], [0, 0, 0]]
const LAMPS = ['attention_left', 'attention_left_clear', 'attention_right', 'attention_right_clear', 'gear_nose', 'gear_left', 'gear_right', 'master_arm', 'mode_standby', 'mode_takeoff', 'mode_navigation', 'mode_air', 'mode_landing', 'parachute', 'ladder', 'sensor_1', 'sensor_3', 'sensor_4', 'standby_key', 'emergency_jettison', 'selective_jettison', 'recover', 'display_change_left', 'display_change_across', 'display_change_right']
const knob = { motion: 'rotate', smooth: true, rest: 0.6 }, press = { motion: 'slide', momentary: true }, two = { motion: 'rotate', positions: 2, rest: 0 }
const bare = {
  joints: {
    ...Object.fromEntries([...KEYS, ...Object.keys(indicators.SYSTEMS), ...Array.from({ length: 10 }, (_, k) => `keypad_${k}`), 'keypad_clear', 'keypad_enter', 'keypad_command', 'keypad_swap', 'autopilot', 'heading', 'track', 'altitude', 'climb', 'attack', 'approach'].map((name) => [name, press])),
    ...Object.fromEntries(['symbol_brightness', 'keypad_brightness', 'engine_contrast', ...formats.DISPLAYS.flatMap((display) => [`display_${display}_brightness`, `display_${display}_contrast`])].map((name) => [name, knob])),
    ...Object.fromEntries([...formats.DISPLAYS.map((display) => `display_${display}_power`), 'head_power'].map((name) => [name, { ...two, rest: 1 }])),
    ...Object.fromEntries(['selective_jettison_mode', 'emergency_gear', 'emergency_gear_handle', 'intake_heat', 'exterior_light'].map((name) => [name, two])),
  },
  cockpit: { eye: [5, 1.2, 0], lamps: Object.fromEntries(LAMPS.map((name) => [name, {}])) },
} as unknown as Points
const points = structuredClone(built ?? bare)
{
  const screens = ((points.cockpit as { screens?: Record<string, unknown> }).screens ??= {})
  for (const name of [...formats.DISPLAYS.map((display) => `display_${display}`), ...Object.keys(indicators.SCREENS), ...KEYS]) screens[name] ??= corners
}

const last = <T>(list: T[]) => list[list.length - 1]

// ---- the jet ----

function flying(more: Partial<Flight> = {}): Flight {
  const level = { forward: { x: 0, y: 0, z: -1 }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: 1, z: 0 } }
  const target = { name: 'one', type: '', toward: { x: 0.1, y: 0.02, z: -0.995 }, north: 40000, east: 4000, altitude: 7000, heading: Math.PI, speed: 250, range: 40300, closure: 450, kind: 'hostile', source: 'radar', chosen: true } as const
  const load = (at: number, name: string) => ({ station: at, fixture: '', name, count: name ? 1 : 0 })
  return {
    time: 100, clock: 43200, day: 20000, power: { battery: true, main: true }, lights: { instrument: 0.5, console: 0.5, warning: 1, night: false, test: false },
    body: level, head: level, path: { x: 0, y: 0, z: -1 }, heading: 0, variation: -2 * D, track: 0, pitch: 0, roll: 0, alpha: 3 * D, slip: 0, side: 0, position: { latitude: 56, longitude: -4, altitude: 6000 }, grounded: false,
    airspeed: 200, true: 270, groundspeed: 270, mach: 0.85, climb: 0, acceleration: 0, load: 1, most: 5.1, least: 0.4, altitude: 6000, pressure: 1013, sea: 1013, outside: -24, wind: { from: 1, speed: 9 }, radar: null, floor: 150, weight: 16000,
    engines: [0, 1].map(() => ({ speed: 0.9, fan: 0.85, heat: 700, nozzle: 0.2, oil: 300, flow: 0.5, thrust: 0.7, reheat: false })), throttles: [0.8, 0.8],
    fuel: { inside: 4500, capacity: 4990, outside: 1200, flow: 1, joker: 2000, bingo: 1500, dump: false }, hydraulics: [1, 1], auxiliary: 0, cabin: 2000, stick: { right: 0, aft: 0, yaw: 0 }, trim: { pitch: 0, roll: 0, yaw: 0 }, steering: false,
    gear: 0, drive: () => 0, autopilot: { on: false, throttle: false, altitude: null, heading: null, speed: null }, director: null, mode: 'missile', armed: true,
    weapon: { name: 'meteor', station: 9, count: 4, ready: true, toward: { x: 0.1, y: 0.02, z: -0.995 }, time: 40 }, zone: { least: 3000, sure: 45000, most: 90000 },
    loads: [load(1, 'asraam'), load(2, 'asraam'), load(5, 'tank'), load(6, 'tank'), load(9, 'meteor'), load(10, 'meteor'), load(11, 'meteor'), load(12, 'meteor')],
    rounds: [], gun: 150, shots: [], target,
    contacts: [target, { ...target, name: 'two', range: 62000, north: 58000, east: -22000, kind: 'unknown', chosen: false, source: 'link' }, { ...target, name: 'warm', range: 30000, north: 25000, east: 16000, kind: 'unknown', chosen: false, source: 'infrared' }, { ...target, name: 'friend', kind: 'friend', range: 9000, north: -9000, east: 0, chosen: false }],
    scan: { on: true, mode: 'track', half: 60 * D, middle: 0, elevation: 0, bars: 4, sweep: 15 * D, tilt: 1 * D, range: 80000 }, cursor: { bearing: 0.2, range: 50000 }, threats: [{ name: 'x', letters: '29', bearing: 0.3, level: 'lock', airborne: true, place: null }],
    countermeasures: { chaff: 60, flares: 32, jamming: false }, route: [1, 2, 3].map((number) => ({ number, name: `WPT ${number}`, north: 20000 * number, east: 9000 * (number - 2), altitude: null })),
    steer: { number: 2, name: 'WPT 2', bearing: 0, range: 40000, time: 145, off: 300, altitude: 5000 }, selected: { heading: null, course: null }, beacon: null, landing: null, radios: ['124.000', '243.000'], code: '7077',
    cautions: [], caution: false, alarm: '', own: null,
    ...more,
  } as Flight
}
const still = { speed: 0, fan: 0, heat: 0, nozzle: 0, oil: 0, flow: 0, thrust: 0, reheat: false }
const STATES: Record<string, Partial<Flight>> = {
  flying: {},
  landing: { gear: 1, landing: { across: 0.01, up: -0.02 }, radar: 180, mode: 'navigation', airspeed: 66, beacon: { bearing: 0, range: 9000 } },
  parked: { path: null, airspeed: 0, true: 0, groundspeed: 0, mach: 0, altitude: 0, radar: 0, grounded: true, gear: 1, engines: [still, still], fuel: { inside: 0, capacity: 0, outside: 0, flow: 0, joker: 0, bingo: 0, dump: true }, hydraulics: [], loads: [], contacts: [], target: null, weapon: null, zone: null, scan: null, cursor: null, threats: [], route: [], steer: null, radios: [], mode: 'navigation', armed: false },
  broken: { cautions: CAUTIONS.map((name) => ({ name, level: name.includes('fire') ? 'warning' : 'caution' })), hydraulics: [0, 0.3], cabin: 5000, alarm: 'missile', caution: true },
  wild: { pitch: Math.PI / 2, roll: Math.PI, load: 14, altitude: 24000, heading: -7, body: { forward: { x: 0, y: 1, z: 0 }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: 0, z: 1 } }, path: { x: 0, y: 1, z: 0 }, zone: { least: 0, sure: 0, most: 0 } },
} as Record<string, Partial<Flight>>

// SWITCHES are the game's as engine.ts pit_wiring has them, by their positions at the start.
const SWITCHES: Record<string, number> = {
  master_arm: 1, gear_handle: 0, fuel_dump: 1, fuel_probe: 1, fuel_external_wing: 1, lights_landing: 1, lights_strobe: 1, lights_position: 0, lights_formation: 0, lights_instrument: 0.5, lights_console: 0.5, lights_flood: 0, lights_test: 1, battery: 0, generator_left: 0, generator_right: 0,
  auxiliary_power: 1, engine_crank: 1, sensor_radar: 2, sensor_infrared: 2, jammer_mode: 0, seat_safety: 1, brake_handle_twist: 0, throttle_lights: 1, throttle_speedbrake: 1, stick_weapon: 1, stick_trigger: 0, seat_bucket: 0.25, ice_engine: 1, radar_altimeter_set: 0.3,
  upfront_channel_1: 1, upfront_channel_2: 2, upfront_volume_1: 0.5, upfront_volume_2: 0.5, volume_weapon: 0.5, volume_warning: 0.5, volume_navigation: 0.5,
}
// seat is a cockpit at a game whose every wire remembers what was done to it.
function seat(more: Partial<Flight> = {}, taken = true) {
  const held = { ...SWITCHES }, done: string[] = [], secured: Record<string, number> = { fire_left: 0, fire_right: 0 }, wires: Record<string, Wire> = {}
  for (const name of Object.keys(held)) wires[name] = { read: () => held[name], set: (v) => { held[name] = v; done.push(`${name} ${v}`) } }
  for (const name of Object.keys(secured)) wires[name] = { read: () => secured[name], press: () => { secured[name] = 1 - secured[name]; done.push(name) } }
  held.parachute_handle = 0
  wires.parachute_handle = { read: () => held.parachute_handle, press: () => { if (held.parachute_handle < 2) held.parachute_handle = 1 - held.parachute_handle } }
  for (const name of ['master_caution', 'extinguisher', 'upfront_identify', 'jettison_emergency', 'flight_reset']) wires[name] = { press: () => void done.push(name) }
  for (const name of ['seat_height', 'standby_altimeter_set']) wires[name] = { act: (way) => void done.push(`${name} by ${way}`) }
  wires.gear_handle.pull = () => void done.push('gear_handle pulled')
  wires.canopy_jettison = { read: () => 0, pull: () => void done.push('canopy_jettison pulled') }
  const note = (what: string) => (...list: unknown[]) => void done.push([what, ...list].join(' ').trim())
  const game: Game = {
    type: 'typhoon', wires, act: note('act'), enter: (what, value) => { done.push(`enter ${what} ${Math.round(value * 1000) / 1000}`); return taken }, clear: note('clear'), hold: note('hold'), choose: note('choose'), select: note('select'), steer: note('steer'),
    ground: () => 0, language: () => 'english', say: note('say'), ring: note('ring'),
  }
  const own = station.kept(points)
  let now = flying(more)
  const mine = station.wired(game, own, points, () => now, () => station.picture(now, own, wires))
  const passes = () => station.pass(game, own, now)
  passes()
  done.length = 0
  return {
    game, held, done, own, wires: mine,
    press: (...names: string[]) => names.forEach((name) => mine[name].press!()),
    ask: (...asked: string[]) => asked.forEach((one) => station.perform(game, own, now, one)),
    fly: (next: Partial<Flight>) => { now = flying(next); passes() },
    picture: () => station.picture(now, own, wires), sight: () => station.sight(now, own),
    lit: () => station.lit(now, own, wires, LAMPS),
  }
}

// drawn is what is written on a sheet, after checking that every number handed to the
// canvas is one and that it is left as it was found.
function drawn(name: string, draw: (on: Canvas) => void): string[] {
  const said: string[] = [], state: Record<string, unknown> = {}
  let depth = 0
  const canvas = new Proxy(state, {
    get: (target, what: string) => what in target ? target[what] : what === 'measureText' ? (words: string) => ({ width: words.length * 10 }) : (...list: unknown[]) => {
      if (list.some((v) => typeof v === 'number' && !Number.isFinite(v))) throw new Error(`${name}: ${what}(${list})`)
      if (what === 'fillText') said.push(String(list[0]))
      depth += what === 'save' ? 1 : what === 'restore' ? -1 : 0
    },
    set: (target, what: string, value) => ((target[what] = value), true),
  })
  draw(canvas as unknown as Canvas)
  expect(depth, name).toBe(0)
  return said
}

describe('what the displays read', () => {
  it('words every caution, each its own way, short enough for its lamp', () => {
    const words = CAUTIONS.map((name) => station.CAUTIONS[name][1])
    expect(new Set(words).size).toBe(words.length)
    for (const one of words) expect(one.length, one).toBeLessThanOrEqual(8)
  })
  it('loses no fuel among the tanks, and empties the wings first', () => {
    const at = seat(), all = (one: formats.State['fuel']) => one.forward + one.rear + one.wings[0] + one.wings[1] + one.outside[0] + one.outside[1]
    for (const inside of [4990, 4500, 3600, 1200, 0]) {
      at.fly({ fuel: { ...flying().fuel, inside } })
      expect(all(at.picture().fuel)).toBeCloseTo(inside + 1200)
    }
    at.fly({ fuel: { ...flying().fuel, inside: 3000 } })
    expect(at.picture().fuel.wings).toEqual([0, 0])
    expect(at.picture().fuel.outside).toEqual([600, 600])
  })
  it('has the targeting pod on its station, which holds no store, and nothing on an empty one', () => {
    const held = (fixture: string) => seat({ loads: [...flying().loads, { station: 13, fixture, name: '', count: 0 }] }).picture().rounds.filter((one) => one.station === 13)
    expect([held('litening'), held('pylon'), held('')]).toEqual([[{ station: 13, name: 'LDP', count: 1 }], [], []])
  })
  it('gives each track a letter it keeps until it has been lost a minute', () => {
    const at = seat(), called = (name: string) => at.picture().contacts.find((one) => one.name === name)?.letter
    const [one, two] = [called('one'), called('two')]
    expect(new Set(at.picture().contacts.map((each) => each.letter)).size).toBe(4)
    at.fly({ time: 130, contacts: [flying().contacts[1]] })
    at.fly({ time: 150 })
    expect([called('one'), called('two')]).toEqual([one, two])
    at.fly({ time: 260, contacts: [flying().contacts[1]] })
    expect(called('two')).toBe('A')
  })
  it('numbers the chosen track first and then the nearest that is no friend, and gives a warm one no distance', () => {
    const at = seat(), by = Object.fromEntries(at.picture().contacts.map((one) => [one.name, one]))
    expect([by.one.chosen, by.warm.chosen, by.two.chosen, by.friend.chosen]).toEqual([1, 2, 3, 0])
    expect([by.warm.ranged, by.warm.infrared, by.two.link, by.one.radar]).toEqual([false, true, true, true])
    at.ask('link')
    expect(at.picture().contacts.map((one) => one.name)).toEqual(['one', 'warm', 'friend'])
  })
  it('lays the radar’s cursor where the attack picture has that bearing and range, unless a hand is on a display', () => {
    const at = seat()
    formats.show(at.own.formats, 'middle', 'attack')
    const track = flying().target!, on = (bearing: number, range: number) => { at.fly({ cursor: { bearing, range } }); return at.picture() }
    const s = on(Math.atan2(track.east, track.north), Math.hypot(track.east, track.north))
    expect(at.own.formats.shown[s.cursor!.display]).toBe('attack')
    expect(formats.touch(at.own.formats, s)).toBe('one')
    at.own.pointer = { display: 'left', x: 5, y: 6 }
    expect(at.picture().cursor).toEqual({ display: 'left', x: 5, y: 6 })
  })
})

describe('the phases of flight', () => {
  it('follow the jet from the start of its engines to the end of its landing', () => {
    const at = seat(STATES.parked), phases: string[] = [at.own.formats.phase], ground = { grounded: true, gear: 1, mode: 'navigation', groundspeed: 0 } as const
    for (const more of [{ ...ground }, { ...ground, groundspeed: 90 }, { gear: 1, mode: 'navigation' }, { mode: 'navigation' }, {}, { mode: 'navigation' }, { mode: 'navigation', gear: 0.3 }, { ...ground, groundspeed: 60 }, { ...ground, groundspeed: 2 }] as Partial<Flight>[]) {
      at.fly(more)
      phases.push(at.own.formats.phase)
    }
    expect(phases).toEqual(['standby', 'takeoff', 'takeoff', 'takeoff', 'navigation', 'air', 'navigation', 'landing', 'landing', 'takeoff'])
  })
  it('begin where the jet does', () => {
    expect(seat().own.formats.phase).toBe('air')
    expect(seat({ mode: 'navigation' }).own.formats.phase).toBe('navigation')
    expect(seat(STATES.landing).own.formats.phase).toBe('landing')
  })
  it('are taken up by their keys, with the weapons that go with them', () => {
    const at = seat({ mode: 'navigation' })
    at.press('mode_air')
    expect(at.own.formats.phase).toBe('air')
    expect(at.done).toEqual(['select meteor'])
    at.fly({})
    at.press('mode_navigation')
    expect(at.done).toEqual(['select meteor', 'act mode.air'])
    expect(at.lit().has('mode_navigation')).toBe(true)
    expect(at.lit().has('mode_air')).toBe(false)
  })
})

describe('the warnings', () => {
  it('light the lamps until seen, and again for the next, whichever engine', () => {
    const at = seat(), fire = (...names: ('engine_fire_left' | 'engine_fire_right')[]) => at.fly({ caution: true, cautions: names.map((name) => ({ name, level: 'warning' })) })
    expect(at.lit().has('attention_left_clear')).toBe(true)
    fire('engine_fire_left')
    expect([at.lit().has('attention_left'), at.lit().has('attention_left_clear')]).toEqual([true, false])
    at.press('warning_reset')
    expect(at.done).toContain('master_caution')
    expect(at.lit().has('attention_left')).toBe(false)
    fire('engine_fire_left', 'engine_fire_right')
    expect(at.lit().has('attention_left')).toBe(true)
    at.press('warning_reset')
    fire()
    expect(at.lit().has('attention_left_clear')).toBe(true)
    fire('engine_fire_left')
    expect(at.lit().has('attention_left')).toBe(true) // back again, it is news again
    expect(at.own.messages.filter((one) => one === 'L FIRE')).toHaveLength(2)
  })
  it('light nothing without power, and everything in the test', () => {
    const at = seat()
    at.fly({ power: { battery: false, main: false } })
    expect(at.lit().size).toBe(0)
    at.fly({ lights: { ...flying().lights, test: true } })
    expect(at.lit().size).toBe(LAMPS.length)
    at.press('crew_test')
    expect(at.done).toEqual(['lights_test 0'])
  })
})

describe('the keys and switches', () => {
  it('ask of the game what the displays ask of the jet', () => {
    const at = seat()
    at.ask('velocity', 'scan', 'weapon:ASRAAM', 'weapon:AIM-120C', 'weapon:Paveway IV', 'jam', 'silent', 'waypoint:next', 'waypoint:last', 'infrared', 'pressure:1013', 'swap')
    expect(at.done).toEqual(['act radar.mode', 'act radar.width', 'select asraam', 'select 120c', 'select paveway4', 'jammer_mode 4', 'sensor_radar 1', 'steer 3', 'steer 1', 'sensor_infrared 0', 'enter pressure 1013', 'enter radio_one 243', 'enter radio_two 124'])
  })
  it('lead the autopilot', () => {
    const at = seat({ heading: 0.5 })
    at.press('autopilot', 'heading', 'altitude', 'track')
    expect(at.done).toEqual(['hold attitude', 'enter heading 0.5', 'hold select', 'hold barometric', 'hold coupled'])
    at.done.length = 0
    at.press('attack')
    const on = { on: true, throttle: false, altitude: null, heading: 0, speed: null }
    at.fly({ autopilot: on })
    expect(at.done).toEqual(['hold select', `enter heading ${Math.round(Math.atan2(4000, 40000) * 1000) / 1000}`])
    at.fly({ autopilot: on, target: null })
    expect(at.own.follow).toBeNull()
    expect(last(at.own.messages)).toBe('TARGET LOST')
    at.press('approach')
    expect(last(at.own.messages)).toBe('NO LANDING BEAM')
  })
  it('set what is typed on the glareshield, in the jet’s units, and say so when it cannot be', () => {
    const at = seat()
    at.ask('speed:350', 'height:20000', 'low:500', 'joker:1800', 'waypoint:3', 'waypoint:9')
    expect(at.done).toEqual([`enter speed ${Math.round(350 * 0.514444 * 1000) / 1000}`, 'enter altitude 6096', 'enter floor 152.4', 'steer 3'])
    expect(at.picture().fuel.joker).toBe(1800)
    expect(last(at.own.messages)).toMatch(/ NOT SET$/)
    const no = seat({}, false)
    no.ask('speed:900')
    expect(last(no.own.messages)).toMatch(/ NOT SET$/)
  })
  it('stand as the game’s switches do, however theirs run', () => {
    const at = seat(), { wires: w } = at
    for (const [name, on] of [['battery', 1], ['generator_left', 1], ['auxiliary_power', 0], ['fuel_dump', 0], ['refuel_probe', 0], ['landing_light', 1], ['engine_shut_left', 0], ['parking_brake', 0]] as const) expect(w[name].read!(), name).toBe(on)
    w.battery.set!(0)
    w.refuel_probe.set!(1)
    w.parking_brake.set!(1)
    w.landing_light.set!(2)
    w.engine_shut_left.set!(1)
    expect(at.done).toEqual(['battery 1', 'fuel_probe 0', 'brake_handle_twist 1', 'lights_landing 0', 'fire_left', 'extinguisher'])
    expect([w.battery.read!(), w.refuel_probe.read!(), w.parking_brake.read!(), w.light_landing.read!(), w.engine_shut_left.read!()]).toEqual([0, 1, 1, 2, 1])
  })
  it.runIf(built)('raise and lower the seat with a switch thrown while its motor runs', () => {
    const at = seat(), motor = { aim: 0, lift: 0 }, { seat_bucket: rails, seat_height: thrown } = points.joints
    expect([rails.motion, rails.flown, thrown.flown, thrown.springs]).toEqual(['slide', true, undefined, [0, 2]]) // the game moves the seat, a click the switch
    expect(rails.axis![1]).toBeGreaterThan(0.9)
    expect(Object.values(points.joints).filter((one) => one.parent === 'seat_bucket').length).toBeGreaterThan(3) // its handle and levers ride it
    Object.assign(at.game.wires, { seat_height: { read: () => Math.sign(motor.aim - motor.lift), act: (way: number) => void (motor.aim += way) }, seat_bucket: { read: () => motor.lift } })
    const stands = () => [at.wires.seat_height.read!(), at.wires.seat_bucket.read!()]
    expect(stands()).toEqual([1, 0])
    at.wires.seat_height.act!(1)
    expect(stands()).toEqual([2, 0])
    motor.lift = 1
    expect(stands()).toEqual([1, 1])
    at.wires.seat_height.act!(-1)
    expect(stands()).toEqual([0, 1])
  })
  it('start the right engine and then the left, once the auxiliary power unit is up', () => {
    const at = seat(STATES.parked), engines = (left: number, right: number) => [left, right].map((speed) => ({ ...still, speed }))
    at.wires.engine_start_left.set!(0)
    expect(at.done).toEqual(['auxiliary_power 0'])
    at.fly({ ...STATES.parked, auxiliary: 0.5 })
    expect(at.held.engine_crank).toBe(1)
    at.fly({ ...STATES.parked, auxiliary: 1 })
    expect(at.held.engine_crank).toBe(2)
    at.fly({ ...STATES.parked, auxiliary: 1, engines: engines(0, 0.65) })
    expect(at.held.engine_crank).toBe(0)
    at.fly({ ...STATES.parked, auxiliary: 1, engines: engines(0.65, 0.65) })
    expect(at.held.engine_crank).toBe(1)
    expect(at.wires.engine_start_left.read!()).toBe(1)
  })
  it('drop nothing until armed, and the tanks alone in part', () => {
    const at = seat({ armed: false })
    at.press('selective_jettison')
    expect(at.done).toEqual([])
    at.fly({})
    at.press('selective_jettison')
    at.wires.selective_jettison_mode.set!(1)
    at.press('selective_jettison', 'emergency_jettison')
    expect(at.done).toEqual(['act jettison.tanks', 'jettison_emergency', 'jettison_emergency'])
  })
  it('call the braking parachute out by its handle, its key lit until it is gone', () => {
    const at = seat(), key = () => [at.held.parachute_handle, at.lit().has('parachute')]
    expect(key()).toEqual([0, false])
    at.press('parachute')
    expect([...key(), last(at.own.messages)]).toEqual([1, true, 'PARACHUTE ARMED'])
    at.press('parachute')
    expect(key()).toEqual([0, false])
    at.fly({ grounded: true, gear: 1, mode: 'navigation', groundspeed: 70 })
    const said = at.own.messages.length
    at.press('parachute')
    expect([...key(), at.own.messages.length]).toEqual([1, true, said])
    at.held.parachute_handle = 2 // the core has let it go
    at.press('parachute')
    expect([...key(), last(at.own.messages)]).toEqual([2, false, 'PARACHUTE USED'])
  })
  it('defend the jet against a missile by themselves, unless told not to', () => {
    const at = seat(), attacked = (time: number) => at.fly({ time, alarm: 'missile' })
    attacked(101)
    attacked(101.5)
    attacked(103)
    expect(at.done.filter((one) => one === 'act dispense')).toHaveLength(2)
    at.ask('programme')
    attacked(110)
    expect(at.done.filter((one) => one === 'act dispense')).toHaveLength(2)
  })
  it.runIf(built)('carry each control the model has, but those that do nothing in the game', () => {
    const at = seat(), idle: string[] = []
    for (const [name, joint] of Object.entries(points.joints)) if (!joint.flown && !name.endsWith('_guard') && !(name in at.wires)) idle.push(name)
    expect(idle.sort()).toEqual([...station.IDLE].sort())
    for (const name of station.IDLE) expect(points.joints[name], name).toBeDefined()
  })
})

describe('the head-up display', () => {
  const pen = () => {
    const said: string[] = [], sound = (...list: number[]) => { if (!list.every(Number.isFinite)) throw new Error(String(list)) }
    return { said, pen: { line: sound, path: (all: number[]) => sound(...all), ring: sound, dot: sound, text: (what: string, x: number, y: number) => { sound(x, y); said.push(what) } } as unknown as Pen }
  }
  it('draws in any state', () => {
    for (const more of Object.values(STATES)) {
      const at = seat(more), on = pen()
      combiner.draw(on.pen, at.sight(), flying(more).body)
      for (const what of on.said) expect(what).not.toMatch(/NaN|undefined|Infinity|null/)
    }
  })
  it('says how a target lies, and how likely a shot is to hit', () => {
    const s = seat().sight(), one = s.contacts.find((each) => each.chosen === 1)!
    expect(s.rounds).toEqual({ medium: 4, short: 2, gun: 150 })
    expect(seat({ mode: 'navigation' }).sight().rounds).toBeNull()
    expect(Math.abs(one.aspect) / D).toBeGreaterThan(170) // coming at the jet
    expect(s.weapon!.chance).toBeCloseTo(0.9)
    const chance = (range: number) => seat({ target: { ...flying().target!, range } }).sight().weapon!.chance
    expect([chance(2000), chance(95000)]).toEqual([0, 0])
    expect(chance(80000)!).toBeLessThan(chance(50000)!)
  })
  it('goes on counting what is left once the last short range missile has gone', () => {
    const on = pen(), loads = flying().loads.map((one) => (one.name === 'asraam' ? { ...one, name: '', count: 0 } : one)), more = { loads, weapon: { name: '', station: 0, count: 0, ready: false, toward: null, time: null } }
    const s = seat(more).sight()
    expect([s.weapon, s.rounds]).toEqual([null, { medium: 4, short: 0, gun: 150 }])
    combiner.draw(on.pen, s, flying(more).body)
    expect(on.said).toEqual(expect.arrayContaining(['MRAAM 4', 'S 0', 'G 150']))
    expect(on.said).not.toContain('SHOOT')
  })
  it('points the way down the beam: up to a jet under it, left to one on its right', () => {
    const way = (across: number, up: number) => seat({ ...STATES.landing, landing: { across, up } }).sight().approach!
    expect(way(0, 0).y).toBeCloseTo(Math.sin(-3 * D))
    expect(way(0, -0.02).y).toBeGreaterThan(way(0, 0).y)
    expect(way(0.02, 0).x).toBeLessThan(way(0, 0).x)
    expect(seat().sight().approach).toBeNull()
  })
})

describe('the screens', () => {
  const faces = (more: Partial<Flight> = {}) => {
    const { game } = seat(more), made = station.start(game, points)
    made.step!(flying(more), 0.1)
    return { game, made, by: Object.fromEntries(made.faces.map((face) => [face.glass, face])) as Record<string, Face> }
  }
  it('each draw in any state', () => {
    for (const [name, more] of Object.entries(STATES)) for (const face of faces(more).made.faces) for (const what of drawn(`${name} ${face.glass}`, (on) => face.draw(on, flying(more)))) expect(what, `${name} ${face.glass}`).not.toMatch(/NaN|undefined|Infinity|null/)
  })
  it('cover every glass once, and the small ones share sheets without touching', () => {
    const { made } = faces(), glasses = made.faces.flatMap((face) => face.parts?.map((part) => part.glass) ?? [face.glass])
    expect(new Set(glasses).size).toBe(glasses.length)
    expect([...glasses].sort()).toEqual(Object.keys((points.cockpit as { screens?: Record<string, unknown> }).screens!).sort())
    for (const { glass, width, height, parts } of made.faces) for (const [k, one] of (parts ?? []).entries()) {
      expect(one.x + one.width <= width && one.y + one.height <= height, `${glass} ${one.glass}`).toBe(true)
      for (const other of parts!.slice(0, k)) expect(one.x >= other.x + other.width || other.x >= one.x + one.width || one.y >= other.y + other.height || other.y >= one.y + one.height, `${one.glass} ${other.glass}`).toBe(true)
    }
  })
  it('letter the keys beside a display with what they do on its page', () => {
    const { by } = faces(), said = drawn('keys', (on) => by.display_left_keys.draw(on, flying()))
    expect(said).toEqual(expect.arrayContaining(['TWS', 'SCAN', 'DCLT']))
    expect(said.length).toBeGreaterThan(10)
  })
  it('go dark as their switch or their knobs are turned', () => {
    const { made, by } = faces(), f = flying(), face = by.display_left
    expect(face.bright!(f)).toBeGreaterThan(0.8)
    made.wires.display_left_power?.set?.(0)
    expect(face.bright!(f)).toBe(0)
    expect(by.display_left_keys.bright!(f)).toBe(0)
    expect(face.bright!(flying({ power: { battery: true, main: false } }))).toBe(0)
    expect(by.warnings.bright!(flying({ power: { battery: true, main: false } }))).toBeGreaterThan(0)
    expect(made.symbols!.bright!(f)).toBeGreaterThan(0.8)
    made.wires.sensor_3?.press?.()
    if (made.wires.sensor_3) expect(made.symbols!.bright!(f)).toBe(0)
  })
  it('show the helmet’s symbols only away from the head-up display', () => {
    const { made } = faces(), turned = (degrees: number) => flying({ head: { forward: { x: Math.sin(degrees * D), y: 0, z: -Math.cos(degrees * D) }, right: { x: Math.cos(degrees * D), y: 0, z: Math.sin(degrees * D) }, up: { x: 0, y: 1, z: 0 } } })
    expect(made.visor!.bright!(turned(10))).toBe(0)
    expect(made.visor!.bright!(turned(40))).toBe(1)
  })
  it('show none of them over the instruments', () => {
    const { made } = faces(), lowered = (degrees: number) => flying({ head: { forward: { x: 0, y: -Math.sin(degrees * D), z: -Math.cos(degrees * D) }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: Math.cos(degrees * D), z: -Math.sin(degrees * D) } } })
    for (const degrees of [25, 40, 60]) expect(made.visor!.bright!(lowered(degrees)), `${degrees}`).toBe(0)
  })
  it('draw the cursor under the hand', () => {
    const { made, by } = faces()
    for (const [x, y] of [[90, 110], [512, 512], [960, 900]]) {
      const { touch, draw } = by.display_left, ends: number[][] = [], place = { left: 0, top: 0, scale: 1 }
      const on = new Proxy({} as Record<string, unknown>, {
        get: (kept, name: string) => name in kept ? kept[name] : (across: number, down: number) => {
          if (name === 'translate') { place.left += place.scale * across; place.top += place.scale * down }
          if (name === 'scale') place.scale *= across
          if (name === 'save') kept.saved = [...((kept.saved as object[]) ?? []), { ...place }]
          if (name === 'restore') Object.assign(place, (kept.saved as object[]).pop())
          if (name === 'moveTo' || name === 'lineTo') ends.push([place.left + place.scale * across, place.top + place.scale * down])
        },
      })
      touch!(x, y, 'down', 1)
      made.step!(flying(), 0.1)
      draw(on as unknown as Parameters<typeof draw>[0], flying())
      const cross = ends.slice(-8) // drawn last: four strokes about the hand
      expect(cross.reduce((sum, end) => sum + end[0], 0) / 8, `${x} across`).toBeCloseTo(x, 3)
      expect(cross.reduce((sum, end) => sum + end[1], 0) / 8, `${y} down`).toBeCloseTo(y, 3)
    }
  })
  it('choose the track a hand touches', () => {
    const { game, made, by } = faces(), chosen: string[] = []
    game.choose = (name) => void chosen.push(name)
    const attack = formats.DISPLAYS.find((display) => drawn(display, (on) => by[`display_${display}`].draw(on, flying())).includes('ATTACK')) ?? null
    made.step!(flying(), 0.1)
    for (let y = 0; y < 1024 && !chosen.length; y += 24) for (let x = 0; x < 1024; x += 24) for (const display of attack ? [attack] : formats.DISPLAYS) by[`display_${display}`].touch!(x, y, 'down', 1)
    expect(chosen.length).toBeGreaterThan(0)
    for (const name of chosen) expect(['one', 'two', 'warm', 'friend']).toContain(name)
  })
})
