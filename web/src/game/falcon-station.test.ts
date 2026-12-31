// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import type { Points } from './cockpit'
import * as pages from './falcon-screens'
import * as station from './falcon-station'
import * as pods from './pod'
import { CAUTIONS, SCANS, type Canvas, type Caution, type Flight, type Game, type Station, type Wire } from './station'

const D = Math.PI / 180, MILE = 1852
const file = fileURLToPath(new URL('../assets/f16-cockpit.json', import.meta.url))
const there = existsSync(file)
const points = (there ? JSON.parse(readFileSync(file, 'utf8')) : null) as Points & { cockpit: { screens: Record<string, unknown>; dials: Record<string, unknown> } }

// flying is a jet at 20,000 ft going north with a wingman, a target and its missiles.
function flying(more: Partial<Flight> = {}): Flight {
  const level = { forward: { x: 0, y: 0, z: -1 }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: 1, z: 0 } }
  const target = { name: 'one', type: '', toward: { x: 0.1, y: 0, z: -1 }, north: 20 * MILE, east: 2 * MILE, altitude: 6000, heading: Math.PI, speed: 250, range: 20.1 * MILE, closure: 480, kind: 'hostile', source: 'radar', chosen: true } as const
  return {
    time: 100, clock: 43200, day: 20000, power: { battery: true, main: true }, lights: { instrument: 0.5, console: 0.5, warning: 1, night: false, test: false },
    body: level, head: level, path: level.forward, heading: 0, variation: 0, track: 0, pitch: 0, roll: 0, alpha: 3 * D, slip: 0, side: 0, position: { latitude: 0, longitude: 0, altitude: 6096 }, grounded: false,
    airspeed: 180, true: 250, groundspeed: 240, mach: 0.78, climb: 0, acceleration: 0, load: 1, most: 3, least: 0.8, altitude: 6096, pressure: 1013, sea: 1013, outside: -24, wind: { from: 0, speed: 0 }, radar: 6000, floor: 150, weight: 12000,
    engines: [{ speed: 0.9, fan: 0.85, heat: 700, nozzle: 0.2, oil: 300, flow: 0.8, thrust: 0.7, reheat: false }], throttles: [0.7],
    fuel: { inside: 3000, capacity: 3200, outside: 0, flow: 0.8, joker: 1500, bingo: 1000, dump: false }, hydraulics: [1, 1], auxiliary: 0, cabin: 2400, stick: { right: 0, aft: 0, yaw: 0 }, trim: { pitch: 0, roll: 0, yaw: 0 }, steering: false, gear: 0, drive: () => 0,
    autopilot: { on: false, throttle: false, altitude: null, heading: null, speed: null }, director: null, mode: 'missile', armed: true,
    weapon: { name: '120c', station: 1, count: 2, ready: true, toward: null, time: 40 }, zone: { least: 2 * MILE, sure: 12 * MILE, most: 25 * MILE },
    loads: [{ station: 1, fixture: 'rail', name: '120c', count: 1 }, { station: 2, fixture: 'rail', name: '9x', count: 1 }, { station: 8, fixture: 'rail', name: '9x', count: 0 }, { station: 9, fixture: 'rail', name: '120c', count: 1 }, { station: 11, fixture: 'sniper', name: '', count: 0 }],
    rounds: [], gun: 510, shots: [], contacts: [target], target, scan: { on: true, mode: 'track', half: 30 * D, middle: 0, elevation: 0, bars: 4, sweep: 5 * D, tilt: 1 * D, range: 40 * MILE }, cursor: { bearing: 0, range: 20 * MILE },
    threats: [], countermeasures: { chaff: 60, flares: 30, jamming: false }, route: [{ number: 1, name: '', north: 0, east: 0, altitude: null }, { number: 2, name: '', north: 30 * MILE, east: 0, altitude: 6000 }, { number: 3, name: '', north: 30 * MILE, east: 30 * MILE, altitude: null }],
    steer: { number: 2, name: '', bearing: 0, range: 30 * MILE, time: 230, off: 0, altitude: 6000 }, selected: { heading: 0.5, course: 1 }, beacon: { bearing: 0.2, range: 40 * MILE }, landing: null, radios: ['7', '124.80'], code: '4000', cautions: [], caution: false, alarm: '', own: null,
    ...more,
  }
}

// WIRES are the game's as engine.ts pit_wiring has them: switches by their positions
// at the start, and buttons.
const SWITCHES = {
  master_arm: 1, gear_handle: 0, hook_handle: 0, sensor_laser: 1, brake_skid: 0, brake_handle: 0, brake_handle_twist: 0, lights_landing: 1, lights_strobe: 1, lights_position: 0, lights_warning: 1, lights_console: 0.5, lights_instrument: 0.5, lights_flood: 0,
  lights_formation: 0, lights_test: 1, dispenser_mode: 1, jammer_mode: 0, battery: 0, generator_left: 0, generator_right: 0, fuel_probe: 1, sensor_radar: 2, sensor_inertial: 3, antenna_radio: 1, antenna_identification: 1, symbology_mode: 0, symbology_brightness: 0.8,
  auxiliary_power: 1, engine_crank: 1, seat_safety: 1, canopy_switch: 1, stick_paddle: 0,
}
type Held = Record<keyof typeof SWITCHES, number>
interface Desk { game: Game; held: Held; done: string[] }
function desk(type = 'f16c52'): Desk {
  const held: Held = { ...SWITCHES }, done: string[] = []
  const wires: Record<string, Wire> = {}
  for (const name of Object.keys(SWITCHES) as (keyof Held)[]) wires[name] = { read: () => held[name], set: (v) => void (held[name] = v) }
  for (const name of ['fire_left', 'gear_silence', 'master_caution', 'jettison_emergency', 'threat_power', 'threat_test', 'threat_offset', 'upfront_identify']) wires[name] = { read: () => 0, press: () => void done.push(name) }
  const note = (what: string) => (...list: unknown[]) => void done.push([what, ...list].join(' ').trim())
  const game: Game = {
    type, wires, act: note('act'), enter: (what, value) => { done.push(`enter ${what} ${value}`); return true }, clear: note('clear'), hold: note('hold'), choose: note('choose'), select: note('select'), steer: note('steer'),
    ground: () => 0, language: () => 'english', say: note('say'), ring: note('ring'),
  }
  return { game, held, done }
}

const own = (hunter?: boolean) => station.kept(points, hunter)
const lit = (f: Flight, mine = own(), down = false) => station.lit(f, mine, down, Object.keys(points.cockpit.lamps ?? {}))

// a canvas that checks each number it is handed and keeps the words
function canvas() {
  const words: string[] = [], held: Record<string, unknown> = {}
  const on = new Proxy(held, {
    get: (_, name: string) => name in held ? held[name] : (...list: unknown[]) => {
      for (const v of list.flat()) if (typeof v === 'number') expect(Number.isFinite(v), `${name}(${list})`).toBe(true)
      if (name === 'fillText') words.push(String(list[0]))
    },
    set: (_, name: string, value) => { held[name] = value; return true },
  }) as unknown as Canvas
  return { on, words }
}

// sat is a cockpit the pilot sits in, flown a frame at a time.
interface Sat extends Desk { s: Station; fly: (f: Flight) => void }
function sat(type?: string): Sat {
  const d = desk(type), s = station.start(d.game, points)
  return { ...d, s, fly: (f) => s.step?.(f, 0.02) }
}

it('words every caution and every scan the game can name', () => {
  const known = new Set<Caution>([...Object.keys(station.LAMPS) as Caution[], ...station.SILENT])
  expect(CAUTIONS.filter((name) => !known.has(name))).toEqual([])
  expect(station.SILENT.filter((name) => station.LAMPS[name])).toEqual([])
  expect(SCANS.map((name) => station.SCANNED[name]).every(Boolean)).toBe(true)
})

describe.skipIf(!there)('the F-16’s cockpit', () => {
  it('ties only controls it has, and lights only lamps it has', () => {
    const { s } = sat()
    expect(Object.keys(s.wires).filter((name) => !(name in points.joints))).toEqual([])
    const lamps = points.cockpit.lamps ?? {}
    expect(Object.values(station.LAMPS).filter((name) => !(name in lamps))).toEqual([])
    const worst = flying({ cautions: CAUTIONS.map((name) => ({ name, level: 'caution' })), caution: true, alarm: 'gear', steering: true, power: { battery: true, main: true }, hydraulics: [0, 0], fuel: { ...flying().fuel, inside: 100 }, cabin: 9000, drive: () => 1, threats: [{ name: 'a', letters: '10', bearing: 0, level: 'launch', airborne: false, place: null }] })
    for (const down of [false, true]) for (const main of [false, true]) expect([...lit({ ...worst, power: { battery: true, main } }, own(), down)].filter((name) => !(name in lamps))).toEqual([])
    expect(lit(flying({ lights: { ...flying().lights, test: true } })).size).toBe(Object.keys(lamps).length)
    expect(lit(flying({ power: { battery: false, main: false } })).size).toBe(0)
  })

  it('draws on every glass it has, once, whatever the jet is doing', () => {
    const { s, fly } = sat()
    const glasses = [...Object.keys(points.cockpit.screens), ...Object.keys(points.cockpit.dials)].sort()
    expect(s.faces.map((face) => face.glass).sort()).toEqual(glasses)
    for (const face of s.faces) expect(Boolean(face.round), face.glass).toBe(face.glass in points.cockpit.dials)
    const bare = flying({ path: null, radar: null, weapon: null, zone: null, target: null, contacts: [], loads: [], scan: null, cursor: null, route: [], steer: null, selected: { heading: 0, course: null }, beacon: null, radios: [], engines: [], throttles: [], hydraulics: [] })
    const plain = { line: () => undefined, path: () => undefined, ring: () => undefined, dot: () => undefined, text: (words: string) => expect(words).not.toMatch(/NaN|undefined|null/) }
    for (const f of [flying(), bare, flying({ mode: 'gun', weapon: { name: 'gun', station: 0, count: 510, ready: true, toward: { x: 0, y: 0, z: -1 }, time: null }, shots: [{ toward: { x: 0, y: -0.01, z: -1 }, range: 0 }] })]) {
      fly(f)
      for (const face of s.faces) {
        const { on, words } = canvas()
        expect(Number.isFinite(face.bright?.(f) ?? 1)).toBe(true)
        face.draw(on, f)
        expect(words.join(' '), face.glass).not.toMatch(/NaN|undefined|null|Infinity/)
      }
      s.symbols?.draw(plain, f, 1)
    }
  })

  it('shows a new frame’s state, not the last one’s', () => {
    const { s, fly } = sat(), face = s.faces.find((one) => one.glass === 'compass')!
    const read = (heading: number) => { const f = flying({ heading }), { on, words } = canvas(); fly(f); face.draw(on, f); return words.join() }
    expect(read(0)).not.toBe(read(Math.PI))
  })
})

describe.skipIf(!there)('the switches', () => {
  it('put the game where each of their positions says, and show it again', () => {
    const { s, held, fly } = sat()
    fly(flying())
    const cases: [string, number, Partial<Held>][] = [
      ['master_arm', 2, { master_arm: 0 }], ['master_arm', 1, { master_arm: 1 }], ['master_arm', 0, { master_arm: 1 }],
      ['gear', 0, { gear_handle: 1 }], ['gear', 1, { gear_handle: 0 }], ['hook', 0, { hook_handle: 1 }], ['laser_arm', 1, { sensor_laser: 0 }], ['refuel_door', 1, { fuel_probe: 0 }],
      ['brake_parking', 0, { brake_skid: 1 }], ['brake_parking', 1, { brake_skid: 0 }], ['brake_parking', 2, { brake_handle_twist: 1 }],
      ['light_landing', 0, { lights_landing: 0 }], ['light_landing', 2, { lights_landing: 0 }], ['light_landing', 1, { lights_landing: 1 }], ['light_beacon', 1, { lights_strobe: 0 }],
      ['light_wing', 2, { lights_position: 1 }], ['light_wing', 0, { lights_position: 0.3 }], ['light_wing', 1, { lights_position: 0 }],
      ['dispenser_mode', 0, { dispenser_mode: 2 }], ['dispenser_mode', 1, { dispenser_mode: 2 }], ['dispenser_mode', 4, { dispenser_mode: 1 }],
      ['power_main', 0, { battery: 1, generator_left: 1, generator_right: 1 }], ['power_main', 1, { battery: 0, generator_left: 1 }], ['power_main', 2, { battery: 0, generator_left: 0, generator_right: 0 }],
      ['sensor_radar', 0, { sensor_radar: 1 }], ['sensor_radar', 1, { sensor_radar: 2 }], ['power_inertial', 1, { sensor_inertial: 2 }], ['power_inertial', 3, { sensor_inertial: 3 }],
      ['antenna_radio', 0, { antenna_radio: 2 }], ['antenna_radio', 2, { antenna_radio: 0 }], ['head_light', 0, { symbology_mode: 1 }], ['head_light', 2, { symbology_mode: 0 }], ['ejection_arm', 0, { seat_safety: 0 }],
    ]
    for (const [name, at, want] of cases) {
      s.wires[name].set?.(at)
      expect(held, `${name} ${at}`).toMatchObject(want)
      expect(s.wires[name].read?.(), `${name} ${at}`).toBe(at)
    }
  })

  it('follow the game when a key moves it', () => {
    const { s, held } = sat()
    held.master_arm = 0
    expect(s.wires.master_arm.read?.()).toBe(2)
    held.dispenser_mode = 2
    expect(s.wires.dispenser_mode.read?.()).toBeLessThan(2)
    held.dispenser_mode = 1
    expect(s.wires.dispenser_mode.read?.()).toBe(2)
    held.lights_landing = 0
    expect(s.wires.light_landing.read?.()).not.toBe(1)
  })

  it('darkens the wing lights with their master off, and brings them back', () => {
    const { s, held } = sat()
    s.wires.light_master.set?.(1)
    s.wires.light_wing.set?.(2)
    s.wires.light_master.set?.(0)
    expect(held.lights_position).toBe(0)
    expect(s.wires.light_wing.read?.()).toBe(2)
    s.wires.light_master.set?.(1)
    expect(held.lights_position).toBe(1)
  })

  it('keeps what the game does not have', () => {
    const { s } = sat()
    s.wires.fuel_select.set?.(3)
    expect(s.wires.fuel_select.read?.()).toBe(3)
  })

  it('runs the seat along its rails, and what is fixed to it', () => {
    const d = desk(), ways: number[] = []
    const motor: Record<string, Wire> = { seat_height: { read: () => -1, act: (way) => void ways.push(way) }, seat_bucket: { read: () => 0.4 } }
    const { wires } = station.start({ ...d.game, wires: { ...d.game.wires, ...motor } }, points)
    expect(wires.seat_bucket.read?.()).toBe(0.4)
    expect(wires.seat_height.read?.()).toBe(0)
    wires.seat_height.act?.(1)
    for (const at of [0, 1, 2]) wires.seat_height.set?.(at)
    expect(ways).toEqual([1, -1, 1])
    const { seat_bucket: bucket, seat_height: lever } = points.joints
    expect(bucket.keys?.map(([at]) => at)).toEqual([-1, 0, 1]) // the engine's travel, and the last key its rise
    expect(bucket.keys?.[2][1]).toBeCloseTo(0.0635)
    expect(lever.positions).toBe(3)
    for (const name of ['ejection_arm', 'chute_manual']) expect(points.joints[name].parent, name).toBe('seat_bucket')
    expect(points.joints.ejection_arm.keys?.[1][1], 'armed, its LOCKED is turned from the pilot').toBeGreaterThan(Math.PI / 2)
  })

  it('moves the hands’ controls with the jet’s', () => {
    const { s, fly } = sat()
    const at = (f: Partial<Flight>, name: string) => { fly(flying(f)); return s.wires[name].read?.() }
    expect(at({ stick: { right: 0.5, aft: -0.25, yaw: 0.75 } }, 'stick_roll')).toBe(0.5)
    expect(s.wires.stick_pitch.read?.()).toBe(-0.25)
    expect(s.wires.pedal_right.read?.()).toBe(0.75)
    expect(at({ throttles: [-0.1] }, 'throttle')).toBe(-0.1)
    expect(at({ throttles: [0] }, 'throttle')).toBe(0)
    expect(at({ throttles: [1] }, 'throttle')).toBe(0.75)
    expect(at({ throttles: [2] }, 'throttle')).toBe(1)
  })

  it('holds the manual pitch override while its switch is held, and shows the key holding it', () => {
    const { s, held, done } = sat()
    expect(s.wires.pitch_override.read?.()).toBe(1)
    s.wires.pitch_override.set?.(0)
    s.wires.pitch_override.set?.(1)
    expect(done).toEqual(['act override 1', 'act override -1'])
    held.stick_paddle = 1
    expect(s.wires.pitch_override.read?.()).toBe(0)
  })

  it('asks the autopilot for what the two switches say, and falls off with it', () => {
    const { s, fly, done } = sat()
    fly(flying({ time: 10 }))
    s.wires.autopilot_roll.set?.(2)
    expect(done).toEqual([]) // nothing while the pitch switch is off
    s.wires.autopilot_pitch.set?.(2)
    expect(done.splice(0)).toEqual(['hold', 'hold select', 'hold barometric'])
    s.wires.autopilot_roll.set?.(0)
    expect(done.splice(0)).toEqual(['hold', 'hold coupled', 'hold barometric'])
    s.wires.autopilot_pitch.set?.(0)
    expect(done.splice(0)).toEqual(['hold', 'hold coupled'])
    const on = { ...flying().autopilot, on: true }
    fly(flying({ time: 20, autopilot: on }))
    expect(s.wires.autopilot_pitch.read?.()).toBe(0)
    fly(flying({ time: 21 }))
    expect(s.wires.autopilot_pitch.read?.()).toBe(1)
  })

  it('starts the engine: the unit first, the crank once there is air, and lets both go', () => {
    const { s, fly, held } = sat(), still = { ...flying().engines[0], speed: 0 }
    fly(flying({ time: 10, engines: [still] }))
    s.wires.starter.set?.(2)
    expect(held).toMatchObject({ auxiliary_power: 0, engine_crank: 1 })
    fly(flying({ time: 20, engines: [still], auxiliary: 0.6 }))
    expect(held.engine_crank).toBe(1) // no air yet
    fly(flying({ time: 26, engines: [still], auxiliary: 1 }))
    expect(held.engine_crank).toBe(0)
    fly(flying({ time: 50, engines: [{ ...still, speed: 0.6 }] }))
    expect(held).toMatchObject({ auxiliary_power: 1, engine_crank: 1 })
    expect(s.wires.starter.read?.()).toBe(1)
    s.wires.starter.set?.(0)
    held.auxiliary_power = 1 // the unit would not start
    fly(flying({ time: 60, engines: [still] }))
    expect(s.wires.starter.read?.()).toBe(1)
  })
})

describe.skipIf(!there)('the displays’ keys', () => {
  it('ask the game', () => {
    const { game, done } = desk(), mine = own()
    const ask = (words: string, f = flying()) => { const could = station.perform(game, mine, f, words); return [could, ...done.splice(0)] }
    expect(ask('radar width')).toEqual([true, 'act radar.width'])
    expect(ask('weapon gun')).toEqual([true, 'select gun'])
    expect(ask('weapon A-9X')).toEqual([true, 'select 9x'])
    expect(ask('weapon GBU12')).toEqual([false])
    expect(ask('steer next')).toEqual([true, 'steer 3'])
    expect(ask('steer previous')).toEqual([true, 'steer 1'])
    expect(ask('steer next', flying({ steer: { ...flying().steer!, number: 3 } }))).toEqual([true, 'steer 1'])
    expect(ask('steer 2')).toEqual([true, 'steer 2'])
    expect(ask('steer 9')).toEqual([false])
    expect(ask('steer next', flying({ route: [], steer: null }))).toEqual([false])
    expect(ask('floor 500')).toEqual([true, 'enter floor 152.4'])
    expect(ask('code 1200')).toEqual([true, 'enter code 1200'])
    expect(ask('radio 2 243.00')).toEqual([true, 'enter radio_two 243'])
    expect(ask('mode AG')).toEqual([true, 'act mode.ground'])
    expect(ask('mode MSL', flying({ mode: 'navigation' }))).toEqual([true, 'act mode.air'])
    expect(ask('mode MSL', flying({ mode: 'gun' }))).toEqual([true, 'select 120c'])
    expect(ask('jettison')).toEqual([true, 'act jettison.tanks'])
    expect(ask('emitter site')).toEqual([true])
    expect(mine.emitter).toBe('site')
    expect(ask('')).toEqual([true])
  })

  it('types a height and enters it', () => {
    const { s, fly, done } = sat()
    fly(flying())
    for (const key of ['digit_2', 'digit_5', 'digit_0', 'enter']) // ALOW, then 50 feet
      s.wires[key].press?.()
    expect(done.length).toBe(1)
    expect(done[0]).toMatch(/^enter floor 15\.24/)
  })

  it('open the page each is lettered with, and the shield’s own button identifies', () => {
    const words: Record<string, string> = {}
    for (const l of (points.cockpit as unknown as { legends: { text: string; joint: string }[] }).legends) words[l.joint] = (words[l.joint] ?? '') + l.text
    const { s, fly, done } = sat(), opened: string[] = []
    fly(flying())
    for (const topic of ['ALOW', 'STPT', 'CRUS', 'TIME', 'COM1', 'COM2', 'IFF', 'LIST'] as const) {
      const keys = Object.keys(words).filter((joint) => joint !== 'fixed' && words[joint].startsWith(topic))
      expect(keys, topic).toHaveLength(1)
      const d = pages.fresh()
      pages.strike(d, station.picture(flying(), own()), keys[0])
      expect(d.entry.topic, keys[0]).toBe(topic)
      expect(s.wires[keys[0]].press, keys[0]).toBeTruthy()
      opened.push(keys[0])
    }
    for (const key of [opened[6], 'digit_1', 'digit_2', 'digit_0', 'digit_0', 'enter']) s.wires[key].press?.()
    expect(done.splice(0)).toEqual(['enter code 1200'])
    s.wires.identify_key.press?.()
    expect(done).toEqual(['upfront_identify'])
  })

  it('light each display by its own four rockers, and a new flight as at first', () => {
    // a display as it shows: how bright, and all that is drawn on it, each thing as strongly as it is
    const shown = (s: Station, side: string) => {
      const face = s.faces.find((one) => one.glass === `display_${side}`)!, said: unknown[] = [], held: Record<string, unknown> = { globalAlpha: 1 }, stack: unknown[] = []
      face.draw(new Proxy(held, {
        get: (_, name: string) => name in held ? held[name] : (...list: unknown[]) => {
          if (name === 'save') stack.push(held.globalAlpha)
          else if (name === 'restore') held.globalAlpha = stack.pop()
          else said.push([name, held.globalAlpha, held.fillStyle, held.strokeStyle, ...list])
        },
      }) as unknown as Canvas, f)
      return JSON.stringify([face.bright?.(f), said])
    }
    const f = flying(), { s, fly } = sat(), fresh = sat()
    fly(f)
    fresh.fly(f)
    s.wires.display_right_bottom_1.press?.() // SWAP: the radar's page to the right, for its gain
    for (const side of ['left', 'right']) {
      const other = side === 'left' ? 'right' : 'left'
      if (side === 'left') s.wires.display_right_bottom_1.press?.() // and back to the left
      for (const name of ['bright', 'symbol', 'contrast', 'gain']) {
        const wire = s.wires[`display_${side}_${name}`], before = [shown(s, side), shown(s, other)]
        for (const way of [-1, 0, -1, 0]) wire.set?.(way)
        expect(shown(s, side), `${side} ${name}`).not.toBe(before[0])
        expect(shown(s, other), `${side} ${name}`).toBe(before[1])
        for (const way of [1, 0, 1, 0]) wire.set?.(way)
        expect([shown(s, side), shown(s, other)], `${side} ${name}`).toEqual(before)
        wire.set?.(-1) // left down for the next flight to find
      }
      if (side === 'left') s.wires.display_right_bottom_1.press?.()
    }
    const next = sat()
    next.fly(f)
    for (const side of ['left', 'right']) expect(shown(next.s, side)).toBe(shown(fresh.s, side))
  })

  it('do nothing without power', () => {
    const { s, fly, done } = sat()
    fly(flying({ power: { battery: true, main: false } }))
    for (const name of Object.keys(s.wires)) if (/^(display_(left|right)_(top|right|bottom|left)|digit|mode_|radio_first|enter)/.test(name)) s.wires[name].press?.()
    expect(done).toEqual([])
  })

  it('offers the targeting system’s page only to a jet that carries its pod', () => {
    const offered = (hunter?: boolean) => { const d = own(hunter).displays; return [...d.left.pages, ...d.right.pages] }
    expect(offered(true)).toContain('HAD')
    expect(offered()).not.toContain('HAD')
  })
})

describe.skipIf(!there)('the state behind the displays', () => {
  it('reads magnetic where the jet’s compass does', () => {
    const f = flying({ heading: 1, variation: 0.2, steer: { ...flying().steer!, bearing: 1.5 } }), mine = own()
    expect(station.glass(f, mine).heading).toBeCloseTo(0.8)
    expect(station.glass(f, mine).steer?.bearing).toBeCloseTo(1.3)
    expect(station.needles(f, mine).heading).toBeCloseTo(0.8)
    expect(station.needles(f, mine).course.set).toBeCloseTo(0.8)
  })

  it('writes the speed the switch asks for', () => {
    const mine = own(), f = flying()
    expect([0, 1, 2].map((at) => { mine.switches.head_speed = at; const g = station.glass(f, mine); return [g.reading, g.airspeed] })).toEqual([['G', 240], ['T', 250], ['C', 180]])
  })

  it('hides the radar height unless its altimeter is on', () => {
    const mine = own()
    expect([0, 1, 2].map((at) => { mine.switches.sensor_altimeter = at; return station.glass(flying(), mine).radar })).toEqual([null, null, 6000])
  })

  it('has the head-up display’s own switches choose what it shows', () => {
    const mine = own(), low = flying({ radar: 200 }), shown = (name: string, at: number, f = flying()) => { mine.switches[name] = at; return station.glass(f, mine).shown! }
    expect([0, 1, 2].map((at) => shown('head_altitude', at).ground)).toEqual([false, false, true])
    expect([0, 1, 2].map((at) => shown('head_altitude', at, low).ground)).toEqual([true, false, true])
    expect(shown('head_scales', 0).scales).toBe(0)
    expect(shown('head_marker', 1).marker).toBe(1)
    expect(shown('head_reticle', 0).reticle).toBeNull()
    expect(shown('head_reticle', 1).reticle).toBeGreaterThan(0)
    expect(shown('head_test', 1).test).toBe(true)
    mine.switches.head_data = 1
    expect(station.glass(flying({ cautions: [{ name: 'inertial', level: 'caution' }, { name: 'helmet', level: 'caution' }, { name: 'antiskid', level: 'caution' }] }), mine).entry).toEqual(['FAULTS', 'AVIONICS FAULT', 'ANTI SKID'])
    mine.switches.head_data = 2
    expect(station.glass(flying(), mine).entry!.length).toBe(5)
  })

  it('counts what the stations carry, and an empty rail as nothing', () => {
    const { stores } = station.picture(flying(), own())
    expect(stores.find((one) => one.station === 1)).toEqual({ station: 1, launcher: 'MRL', name: '120C', count: 1, use: 'air' })
    expect(stores.find((one) => one.station === 8)).toMatchObject({ launcher: 'MRL', count: 0, use: '' })
  })

  it('takes a bomb against the ground, and a missile against a jet', () => {
    const { game, done } = desk(), mine = own()
    const loads = [{ station: 3, fixture: 'pylon', name: 'blu111', count: 1 }, { station: 4, fixture: 'pylon', name: 'tank', count: 1 }, { station: 7, fixture: 'pylon', name: 'blu117', count: 1 }, { station: 9, fixture: 'rail', name: '120c', count: 1 }]
    const toward = { x: 0, y: -0.2, z: -0.98 }, idle = flying({ mode: 'ground', loads, weapon: null }), chosen = flying({ mode: 'ground', loads, weapon: { name: 'blu117', station: 7, count: 1, ready: false, toward, time: 9 } })
    expect(station.picture(idle, mine).stores.map((one) => [one.launcher, one.use])).toEqual([['MAU', 'ground'], ['', ''], ['MAU', 'ground'], ['MRL', 'air']])
    station.tend(game, mine, idle)
    expect(done.splice(0)).toEqual(['select blu111']) // the first, with none chosen
    station.tend(game, mine, chosen)
    station.tend(game, mine, flying({ loads }))
    station.tend(game, mine, flying({ mode: 'ground', weapon: null }))
    expect(done).toEqual([]) // one chosen already, another mode, and no bomb aboard
    expect(station.perform(game, mine, chosen, 'weapon BLU111')).toBe(true)
    expect(station.perform(game, mine, flying({ mode: 'gun', loads }), 'mode MSL')).toBe(true)
    expect(done.splice(0)).toEqual(['select blu111', 'select 120c'])
    expect(station.perform(game, mine, flying({ mode: 'gun', loads: loads.slice(0, 3) }), 'mode MSL')).toBe(false)
    expect(station.glass(chosen, mine).aim).toEqual(toward)
    expect(station.glass(flying({ weapon: { ...chosen.weapon!, name: '9x' } }), mine).aim).toBeNull()
  })

  it('steps through the cluster bombs by their names on the stores page', () => {
    const { game, done } = desk(), mine = own(), loads = [{ station: 3, fixture: 'pylon', name: 'cbu87', count: 1 }, { station: 7, fixture: 'pylon', name: 'cbu105', count: 1 }]
    const toward = { x: 0, y: -0.2, z: -0.98 }, chosen = flying({ mode: 'ground', loads, weapon: { name: 'cbu87', station: 3, count: 1, ready: true, toward, time: 9 } })
    expect(station.picture(chosen, mine).stores.map((one) => [one.launcher, one.name, one.use])).toEqual([['MAU', 'CB87', 'ground'], ['MAU', 'CB105', 'ground']])
    expect(station.perform(game, mine, chosen, 'weapon CB105')).toBe(true)
    expect(done).toEqual(['select cbu105'])
    expect(station.glass(chosen, mine)).toMatchObject({ aim: toward, weapon: { name: 'CB87', count: 1 } })
  })

  it('takes a HARM against the ground, from its own launcher, and marks no fall for it', () => {
    const { game, done } = desk(), mine = own()
    const loads = [{ station: 3, fixture: 'launcher', name: 'agm88', count: 0 }, { station: 7, fixture: 'launcher', name: 'agm88', count: 1 }]
    const idle = flying({ mode: 'ground', loads, weapon: null }), chosen = flying({ mode: 'ground', loads, weapon: { name: 'agm88', station: 7, count: 1, ready: true, toward: null, time: null } as Flight['weapon'] })
    expect(station.picture(idle, mine).stores.map((one) => [one.launcher, one.name, one.use])).toEqual([['LAU118', pages.HARM, ''], ['LAU118', pages.HARM, 'ground']])
    station.tend(game, mine, idle)
    expect(station.perform(game, mine, idle, `weapon ${pages.HARM}`)).toBe(true)
    expect(done.splice(0)).toEqual(['select agm88', 'select agm88'])
    expect(station.picture(chosen, mine)).toMatchObject({ mode: 'AG', weapon: pages.HARM, station: 7 })
    expect(station.glass(chosen, mine)).toMatchObject({ aim: null, weapon: { name: pages.HARM, count: 1 } })
  })

  it('shares the fuel out without losing any', () => {
    const mine = own(), f = flying({ fuel: { ...flying().fuel, inside: 3200, outside: 2000 }, loads: [{ station: 4, fixture: 'pylon', name: 'tank', count: 1 }, { station: 6, fixture: 'pylon', name: 'tank', count: 1 }] })
    const at = (select: number) => { mine.switches.fuel_select = select; return station.measured(f, mine) }
    const wings = at(3), body = at(1), out = at(4)
    expect(body.forward + body.aft + wings.forward + wings.aft).toBeCloseTo(3200)
    expect(out.forward + out.aft).toBeCloseTo(2000)
    expect(at(5)).toMatchObject({ forward: 0, aft: 0 })
    expect(body.total).toBe(5200)
  })

  it('breathes the oxygen, and runs the emergency unit when the generator is lost in the air', () => {
    const mine = own(), dead = flying({ power: { battery: true, main: false } })
    station.pass(flying(), mine, 60)
    expect(mine.oxygen).toBeLessThan(5)
    expect(mine.running).toBe(false)
    station.pass(dead, mine, 60)
    expect(mine.running).toBe(true)
    expect(mine.emergency).toBeCloseTo(0.9)
    station.pass(dead, mine, 6000)
    station.pass(dead, mine, 1)
    expect(mine.running).toBe(false)
    const parked = own()
    station.pass(flying({ power: { battery: true, main: false }, grounded: true }), parked, 60)
    expect(parked.running).toBe(false)
  })
})

describe.skipIf(!there)('the lamps', () => {
  it('are dark on a healthy jet', () => {
    const mine = own()
    mine.switches.sensor_altimeter = 2
    mine.switches.system_warning = 1
    const on = lit(flying(), mine)
    expect([...on].filter((name) => /^caution|fire|engine|hydraulic|oil|electrics|oxygen|flight_control|canopy|wheel|gear|approach|master/.test(name))).toEqual([])
  })

  it('light the master caution for each new one, until it is pressed or they go out', () => {
    const mine = own(), hurt = flying({ cautions: [{ name: 'engine_left', level: 'caution' }] })
    const shown = (f: Flight) => station.heed(mine, lit(f, mine)).has('master_caution')
    expect(shown(flying())).toBe(false)
    expect(lit(hurt, mine).has('caution_engine_fault')).toBe(true)
    expect(shown(hurt)).toBe(true)
    expect(shown(hurt)).toBe(true)
    mine.alert = false // pressed
    expect(shown(hurt)).toBe(false)
    expect(shown(flying({ cautions: [...hurt.cautions, { name: 'antiskid', level: 'caution' }] }))).toBe(true)
    expect(shown(flying())).toBe(false)
  })

  it('put the master caution out by its button, with the game’s own', () => {
    const d = sat(), hurt = flying({ cautions: [{ name: 'engine_left', level: 'caution' }] })
    d.fly(hurt)
    expect([...d.s.lamps!(hurt)]).toContain('master_caution')
    d.s.wires.master_caution_reset.press!()
    expect(d.done.join()).toContain('master_caution')
    expect([...d.s.lamps!(hurt)]).not.toContain('master_caution')
  })

  it('start with the stores switch set for what hangs on the jet', () => {
    const tanks = flying({ loads: [{ station: 4, fixture: 'pylon', name: 'tank', count: 1 }] })
    for (const f of [flying({ loads: [] }), tanks]) {
      const d = sat()
      d.fly(f)
      expect([...d.s.lamps!(f)]).not.toContain('caution_stores_config')
    }
  })

  it('show the legs down, the handle red while they move, and the approach', () => {
    const moving = lit(flying({ gear: 0.5 }), own(), true)
    expect(moving.has('gear_handle')).toBe(true)
    expect(moving.has('wheel_nose')).toBe(false)
    const at = (alpha: number) => [...lit(flying({ gear: 1, alpha: alpha * D }), own(), true)].filter((name) => name.startsWith('approach')).sort()
    expect(at(13)).toEqual(['approach_right'])
    expect(at(16)).toEqual(['approach_slow'])
    expect(at(9)).toEqual(['approach_fast'])
    const down = lit(flying({ gear: 1, cautions: [{ name: 'gear_left', level: 'caution' }] }), own(), true)
    expect([down.has('gear_handle'), down.has('wheel_nose'), down.has('wheel_left')]).toEqual([false, true, false])
  })

  it('show the refuelling door open, the boom latched while it gives fuel, and its letting go', () => {
    const mine = own(), names = ['refuel_ready', 'refuel_latched', 'refuel_disconnect']
    let time = 100, inside = 2000
    // fly flies on for some seconds with the door so far open, gaining so much fuel a second, and gives the lamps lit
    const fly = (seconds: number, rate: number, door = 1, more: Partial<Flight> = {}) => {
      let f = flying()
      for (let t = 0; t < seconds; t += 1 / 60) {
        time += 1 / 60
        inside += rate / 60
        f = flying({ time, fuel: { ...f.fuel, inside }, drive: (name) => (name === 'receptacle' ? door : 0), ...more })
        station.fill(f, mine)
      }
      return names.filter((name) => lit(f, mine).has(name)).map((name) => name.slice(7))
    }
    expect(fly(2, -0.8, 0)).toEqual([])
    expect(fly(2, 20, 0.5)).toEqual([]) // the door still opening
    expect(fly(2, -0.8)).toEqual(['ready'])
    expect(fly(5, 20)).toEqual(['latched'])
    expect(fly(2.5, -0.8)).toEqual(['disconnect'])
    expect(fly(3, -0.8)).toEqual(['ready'])
    expect(fly(2, 0.5)).toEqual(['ready']) // a match's correction
    inside += 1000 // made ready again
    expect(fly(2, -0.8)).toEqual(['ready'])
    expect(fly(5, 20)).toEqual(['latched'])
    expect(fly(0.1, 0, 0)).toEqual([]) // and nothing of it is kept when the door shuts
    expect(fly(1, 0)).toEqual(['ready'])
    expect(fly(3, 20, 1, { grounded: true })).toEqual(['ready']) // fuelled on the ground
    time = 0 // a new flight
    expect(fly(1, -0.8)).toEqual(['ready'])
    expect(names.filter((name) => lit(flying({ steering: true }), own()).has(name))).toEqual(['refuel_latched'])
  })

  it('warn of a launch only with the receiver on', () => {
    const f = flying({ time: 100, threats: [{ name: 'a', letters: '10', bearing: 0, level: 'launch', airborne: false, place: null }] }), mine = own()
    mine.switches.system_warning = 1
    expect(lit(f, mine).has('threat_launch')).toBe(true)
    mine.switches.system_warning = 0
    expect(lit(f, mine).has('threat_launch')).toBe(false)
  })
})

describe.skipIf(!there)('the targeting pod', () => {
  // A level sea with a lorry on it 6 km ahead, seen from 6,096 m. The game's half is
  // the shared pod itself (pod.ts), stepped as the engine steps it.
  const lorry = { id: 7, position: { x: 0, y: 2, z: -6000 }, velocity: { x: 0, y: 0, z: 0 }, size: 4 }
  const world: pods.World = {
    meet: (from, toward) => (toward.y < 0 ? { x: from.x - (toward.x * from.y) / toward.y, y: 0, z: from.z - (toward.z * from.y) / toward.y } : null),
    clear: () => true, things: [lorry],
  }
  const eye = { x: 0, y: 6096, z: 0 }, PICTURE = {} as HTMLCanvasElement
  interface Rig extends Desk { s: Station; state: pods.Pod; go: (more?: Partial<Flight>, seconds?: number) => void; page: () => string[]; place: { at: { x: number; y: number; z: number } | null } }
  function rig(type = 'f16c52', loads = flying().loads): Rig {
    const d = desk(type), state = pods.fresh(), place = { at: { x: 0, y: 0, z: -6000 } as Rig['place']['at'] }
    d.game.pod = { state, world, picture: PICTURE, ready: () => true, fix: (at) => ({ x: at.x, z: at.z, elevation: at.y }), steer: () => place.at }
    // the engine hands a cockpit's own actions back to it as the keys they are
    const act = d.game.act, s: Station = station.start({ ...d.game, act: (action, way) => { if (!s.key?.(action)) act(action, way) } }, points)
    let now = 0, f = flying({ mode: 'ground', weapon: null, loads })
    const face = s.faces.find((one) => one.glass === 'display_left')!
    const go = (more: Partial<Flight> = {}, seconds = 0.1) => {
      for (let i = 0; i < Math.round(seconds / 0.05); i++) {
        now += 0.05
        f = { ...f, ...more, time: now }
        s.step?.(f, 0.05)
        face.draw(canvas().on, f)
        const asked = s.pod?.()
        if (asked) pods.step(state, asked.sight, { position: eye, forward: f.body.forward, up: f.body.up, right: f.body.right, ...asked }, world, 0.05)
      }
    }
    const page = () => { go({}, 0.05); const { on, words } = canvas(); face.draw(on, f); return words } // the displays read each frame once
    go()
    state.warmth = pods.WARM
    s.wires.display_left_bottom_3.press!() // its page, beside the radar's
    go({}, 3)
    return { ...d, s, state, go, page, place }
  }
  const tap = (r: Rig, name: string, way = 1) => { const w = r.s.wires[name]; if (w.press) w.press(way); else { w.set!(way); w.set!(0) } }

  it('is asked for by either jet that carries one, from where that one hangs, with its switch on', () => {
    for (const type of ['f16c52', 'f16c52plus']) {
      const r = rig(type), asked = r.s.pod!()!
      expect(asked).toMatchObject({ switch: 'on', shut: false, laden: false, laser: 'safe', trigger: false, shown: true })
      expect(asked.sight.fields.infrared).toEqual({ wide: 4, narrow: 1 })
      expect([r.state.power, pods.looks(r.state)]).toEqual(['operating', true])
      r.s.wires.sensor_right.set!(0)
      r.go()
      expect(r.state.power).toBe('off')
      expect(r.page()).toContain('OFF')
    }
    expect(rig('f16c52', flying().loads.slice(0, 4)).s.pod!()).toBeNull()
    expect(rig('f16c52', [...flying().loads, { station: 4, fixture: 'pylon', name: 'tank', count: 1 }]).s.pod!()?.laden).toBe(true)
  })

  it('draws no picture for a page nobody sees', () => {
    const r = rig()
    tap(r, 'display_left_bottom_2') // the radar's page
    r.go({}, 1)
    expect(r.s.pod!()!.shown).toBe(false)
  })

  it('turns its head in on the ground and with the gear down', () => {
    const r = rig()
    r.go({ gear: 1 })
    expect([r.s.pod!()!.shut, pods.looks(r.state)]).toEqual([true, false])
    r.go({ gear: 0, grounded: true })
    expect(r.s.pod!()!.shut).toBe(true)
  })

  it('looks at the steerpoint, and against aircraft at the target', () => {
    const r = rig()
    expect(r.state.place).toMatchObject({ x: 0, z: -6000 })
    expect(r.page()).toEqual(expect.arrayContaining(['A-G', 'WIDE', 'WHOT', 'IR']))
    r.go({ mode: 'missile' }, 3)
    const { toward } = flying().target!, long = Math.hypot(toward.x, toward.y, toward.z)
    expect(r.state.look!.x).toBeCloseTo(toward.x / long)
    expect(r.page()).toContain('A-A')
    r.go({ mode: 'ground' }, 3)
    expect(r.page()).toContain('A-G')
    tap(r, 'display_left_top_1')
    r.go()
    expect(r.page()).toContain('A-A')
    r.place.at = null
    tap(r, 'display_left_top_1')
    r.go({}, 3)
    expect(r.state.look!.z).toBeCloseTo(-1) // with nothing to steer to, where the jet goes
  })

  it('is slewed by the cursor only while its page has the controls, and holds what it held again after', () => {
    const r = rig()
    expect(r.s.slew!(1, 0)).toBe(true)
    r.go({}, 0.5)
    expect(r.state.hold).toBe('place')
    expect(r.state.place!.x).toBeGreaterThan(50)
    expect(r.page().some((words) => words.includes('INR'))).toBe(true)
    r.s.slew!(0, 0)
    const { x } = r.state.place!
    r.go({}, 0.5)
    expect(r.state.place!.x).toBeCloseTo(x)

    expect(r.s.key!('sensor.left')).toBe(true) // pushed toward the page that has the controls: the area
    expect(r.state.hold).toBe('area')
    r.s.slew!(-1, 0)
    r.go({}, 0.3)
    expect(r.state.hold).toBe('place')
    r.s.slew!(0, 0)
    expect(r.state.hold).toBe('area')
    expect(r.state.place!.x).toBeLessThan(x)

    r.s.slew!(1, 0)
    tap(r, 'display_management_vertical')
    expect(r.s.slew!(1, 0)).toBe(false)
    expect(r.state.push).toEqual({ x: 0, y: 0 })
    expect(r.state.hold).toBe('area')
  })

  it('takes the keys that lock and let go while its page has the controls, and leaves the radar them otherwise', () => {
    const r = rig()
    for (const action of ['acquire', 'tdc.designate', 'sensor.forward']) {
      expect(r.s.key!(action), action).toBe(true)
      expect([r.state.hold, r.state.held]).toEqual(['point', 7])
      expect(r.page().some((words) => words.includes('POINT'))).toBe(true)
      expect(r.s.key!('radar.undesignate')).toBe(true)
      expect(r.state.hold).toBe('slave')
      r.go()
    }
    r.place.at = { x: 3000, y: 0, z: -6000 }
    r.go({}, 3)
    expect(r.s.key!('acquire')).toBe(true) // nothing there to track but the ground
    expect(r.state.hold).toBe('area')
    expect(r.s.key!('sensor.right')).toBe(true) // the other display has the controls now
    for (const action of ['acquire', 'tdc.designate', 'sensor.forward', 'radar.undesignate', 'sensor.aft', 'range.up', 'range.down']) expect(r.s.key!(action), action).toBe(false)
    expect(r.state.hold).toBe('area')
    r.go({ scan: { ...flying().scan!, mode: 'close' } })
    expect([r.s.key!('sensor.left'), r.s.key!('sensor.right')]).toEqual([false, false]) // a dogfight's are the radar's
  })

  it('has the target switch, the expand button and the display’s own buttons', () => {
    const r = rig()
    tap(r, 'target_management_vertical')
    expect(r.state.hold).toBe('point')
    tap(r, 'target_management_vertical', -1)
    expect(r.state.hold).toBe('slave')
    expect(r.done.filter((one) => one.startsWith('act'))).toEqual([])
    tap(r, 'expand')
    expect(r.state.narrow).toBe(true)
    tap(r, 'display_left_top_3')
    expect(r.state.narrow).toBe(false)
    const cameras = [0, 1, 2].map(() => { tap(r, 'display_left_right_1'); return r.page().find((words) => ['WHOT', 'BHOT', 'TV'].includes(words)) })
    expect(cameras).toEqual(['BHOT', 'TV', 'WHOT'])
    tap(r, 'display_management_vertical')
    tap(r, 'target_management_vertical')
    expect(r.done).toContain('act acquire') // the radar's again
    tap(r, 'expand')
    expect(r.state.narrow).toBe(false)
  })

  it('zooms by the range keys, and leaves them to the radar’s page where its own arrows ask', () => {
    const r = rig()
    for (let i = 0; i < 7; i++) expect(r.s.key!('range.down')).toBe(true)
    expect(r.state.zoom).toBe(pods.ZOOM)
    for (let i = 0; i < 7; i++) r.s.key!('range.up')
    expect(r.state.zoom).toBe(1)
    tap(r, 'display_management_vertical')
    tap(r, 'display_right_bottom_2'); tap(r, 'display_right_left_1') // the radar's page on the right display, from its menu
    tap(r, 'display_management_vertical')
    r.done.length = 0
    tap(r, 'display_right_left_1')
    expect(r.done).toEqual(['act range.up'])
    expect(r.state.zoom).toBe(1)
  })

  it('sets its own gain until it is set by hand, the rocker its contrast and the arrows its level', () => {
    const r = rig()
    const gain = () => [r.state.gain, r.state.level].map((one) => one === null ? null : Math.round(one * pages.NINE * 10) / 10)
    tap(r, 'display_left_gain')
    expect(gain()).toEqual([null, null])
    tap(r, 'display_left_left_3')
    expect(gain()).toEqual([4.5, 4.5])
    tap(r, 'display_left_gain'); tap(r, 'display_left_left_5')
    expect(gain()).toEqual([5.5, 3.5])
    for (let i = 0; i < 9; i++) { tap(r, 'display_left_gain'); tap(r, 'display_left_left_5') }
    expect(gain()).toEqual([9, 0])
    tap(r, 'display_left_left_3')
    expect(gain()).toEqual([null, null])
  })

  it('ranges with its laser: the switch at ARM, the trigger, off the ground and not with the gun', () => {
    const r = rig()
    const trigger = { now: 0 }
    r.s.wires.trigger = { read: () => trigger.now }
    r.go()
    expect(r.page().some((words) => /^T \d/.test(words))).toBe(true)
    trigger.now = 1
    r.go()
    expect(r.state.laser.firing).toBe(false)
    r.s.wires.laser_arm.set!(1)
    r.go()
    expect([r.state.laser.firing, r.state.measured]).toEqual([true, true])
    expect(r.page().some((words) => /^L \d/.test(words))).toBe(true)
    r.go({ weapon: { name: 'gun', station: 0, count: 510, ready: false, toward: null, time: null } })
    expect(r.state.laser.firing).toBe(false)
    r.go({ weapon: null, grounded: true })
    expect(r.s.pod!()!.laser).toBe('safe')
  })
})
