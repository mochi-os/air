// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import type { Points } from './cockpit'
import * as station from './lightning-station'
import { fresh, SIZE } from './panorama'
import { CAUTIONS, type Canvas, type Flight, type Game, type Pen, type Station, type Wire } from './station'

const D = Math.PI / 180, MILE = 1852
const file = fileURLToPath(new URL('../assets/f35-cockpit-new.json', import.meta.url))
const there = existsSync(file)
const points = (there ? JSON.parse(readFileSync(file, 'utf8')) : null) as Points & { cockpit: { screens: Record<string, unknown>; lamps: Record<string, unknown> } }
const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')

// flying is a jet at 20,000 ft going north with a target ahead and four missiles.
function flying(more: Partial<Flight> = {}): Flight {
  const level = { forward: { x: 0, y: 0, z: -1 }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: 1, z: 0 } }
  const target = { name: 'one', type: '', toward: { x: 0.1, y: 0, z: -1 }, north: 20 * MILE, east: 2 * MILE, altitude: 6000, heading: Math.PI, speed: 250, range: 20.1 * MILE, closure: 480, kind: 'hostile', source: 'radar', chosen: true } as const
  return {
    time: 100, clock: 43200, day: 20000, power: { battery: true, main: true }, lights: { instrument: 0.5, console: 0.5, warning: 1, night: false, test: false },
    body: level, head: level, path: level.forward, heading: 0, variation: 0, track: 0, pitch: 0, roll: 0, alpha: 3 * D, slip: 0, side: 0, position: { latitude: 0, longitude: 0, altitude: 6096 }, grounded: false,
    airspeed: 180, true: 250, groundspeed: 240, mach: 0.78, climb: 0, acceleration: 0, load: 1, most: 3, least: 0.8, altitude: 6096, pressure: 1013, sea: 1013, outside: -24, wind: { from: 0, speed: 0 }, radar: null, floor: 150, weight: 18000,
    engines: [{ speed: 0.9, fan: 0.85, heat: 700, nozzle: 0.2, oil: 300, flow: 0.8, thrust: 0.7, reheat: false }], throttles: [0.7],
    fuel: { inside: 6000, capacity: 8278, outside: 0, flow: 0.8, joker: 1500, bingo: 1000, dump: false }, hydraulics: [1, 1], auxiliary: 0, cabin: 2400, stick: { right: 0, aft: 0, yaw: 0 }, trim: { pitch: 0, roll: 0, yaw: 0 }, steering: false, gear: 0, drive: () => 0,
    autopilot: { on: false, throttle: false, altitude: null, heading: null, speed: null }, director: null, mode: 'missile', armed: true,
    weapon: { name: '120c', station: 4, count: 2, ready: true, toward: null, time: 40 }, zone: { least: 2 * MILE, sure: 12 * MILE, most: 25 * MILE },
    loads: [{ station: 1, fixture: 'pylon', name: '9x', count: 1 }, { station: 4, fixture: '', name: '120c', count: 1 }, { station: 8, fixture: '', name: '120c', count: 1 }, { station: 11, fixture: 'pylon', name: '', count: 0 }],
    rounds: [], gun: 181, shots: [], contacts: [target], target, scan: { on: true, mode: 'track', half: 60 * D, middle: 0, elevation: 0, bars: 4, sweep: 5 * D, tilt: 1 * D, range: 40 * MILE }, cursor: { bearing: 0, range: 20 * MILE },
    threats: [], countermeasures: { chaff: 60, flares: 30, jamming: false }, route: [{ number: 1, name: '', north: 0, east: 0, altitude: null }, { number: 2, name: '', north: 30 * MILE, east: 0, altitude: 6000 }],
    steer: { number: 2, name: '', bearing: 0, range: 30 * MILE, time: 230, off: 0, altitude: 6000 }, selected: { heading: 0.5, course: 1 }, beacon: null, landing: null, radios: ['7', '124.80'], code: '4000', cautions: [], caution: false, alarm: '', own: null,
    ...more,
  }
}

// WIRES are the game's as engine.ts pit_wiring has them: switches by their positions
// at the start, and buttons.
const SWITCHES = {
  master_arm: 1, gear_handle: 0, hook_handle: 0, brake_handle: 0, brake_handle_twist: 0, lights_landing: 1, lights_strobe: 1, lights_position: 0, lights_formation: 0, lights_console: 0.5, lights_flood: 0.2, battery: 0, auxiliary_power: 1, engine_crank: 1,
  canopy_switch: 1, ice_engine: 1, identification_keys: 1, upfront_volume_1: 0.6, upfront_volume_2: 0.6, volume_weapon: 0.6, volume_warning: 0.6, seat_safety: 1, symbology_reject: 0,
}
type Held = Record<keyof typeof SWITCHES, number>
interface Desk { game: Game; held: Held; done: string[]; asked: Set<string> }
function desk(type = 'f35a'): Desk {
  const held: Held = { ...SWITCHES }, done: string[] = [], asked = new Set<string>(), given: Record<string, Wire> = {}
  for (const name of Object.keys(SWITCHES) as (keyof Held)[]) given[name] = { read: () => held[name], set: (v) => void (held[name] = v) }
  let cut = 0
  given.fire_left = { read: () => cut, press: () => { cut = 1 - cut; done.push('fire_left') } }
  for (const name of ['jettison_emergency', 'flight_reset']) given[name] = { press: () => void done.push(name) }
  given.trim_rudder = { read: () => 0.5, act: (way) => void done.push(`trim_rudder ${way}`) }
  const wires = new Proxy(given, { get: (all, name: string) => { asked.add(name); return all[name] } })
  const note = (what: string) => (...list: unknown[]) => void done.push([what, ...list].join(' ').trim())
  const game: Game = {
    type, wires, act: note('act'), enter: (what, value) => { done.push(`enter ${what} ${value}`); return true }, clear: note('clear'), hold: note('hold'), choose: note('choose'), select: note('select'), steer: note('steer'),
    ground: () => 0, language: () => 'english', say: note('say'), ring: note('ring'),
  }
  return { game, held, done, asked }
}

// a canvas and a pen that check each number they are handed and keep the words
function paper() {
  const words: string[] = [], held: Record<string, unknown> = {}
  const whole = (name: string, list: unknown[]) => { for (const v of list.flat()) if (typeof v === 'number') expect(Number.isFinite(v), `${name}(${list})`).toBe(true) }
  const on = new Proxy(held, {
    get: (_, name: string) => name in held ? held[name] : (...list: unknown[]) => { whole(name, list); if (name === 'fillText') words.push(String(list[0])) },
    set: (_, name: string, value) => { held[name] = value; return true },
  }) as unknown as Canvas
  const pen = new Proxy({}, { get: (_, name: string) => (...list: unknown[]) => { whole(name, list); if (name === 'text') words.push(String(list[0])) } }) as Pen
  return { on, pen, words }
}

interface Sat extends Desk { s: Station; fly: (f: Flight) => void }
function sat(type?: string): Sat {
  const d = desk(type), s = station.start(d.game, points)
  return { ...d, s, fly: (f) => s.step?.(f, 0.02) }
}
const lit = ({ s }: Sat, f: Flight) => [...(s.lamps?.(f) ?? [])].sort()

it('words every caution the game can name, one word once at its gravest', () => {
  expect(CAUTIONS.filter((name) => !station.WORDS[name])).toEqual([])
  const f = flying({ cautions: [{ name: 'engine_left', level: 'caution' }, { name: 'fuel_low', level: 'caution' }, { name: 'engine_right', level: 'warning' }] })
  expect(station.told(f)).toEqual([{ words: 'ENGINE', level: 'warning' }, { words: 'FUEL LOW', level: 'caution' }])
})

describe.skipIf(!there)('the F-35’s cockpit', () => {
  it('ties only controls it has, to switches the game has', () => {
    for (const type of ['f35a', 'f35c', 'f35b']) {
      const { s, asked } = sat(type)
      expect(Object.keys(s.wires).filter((name) => !(name in points.joints)), type).toEqual([])
      expect([...asked].filter((name) => !new RegExp(`\\bw\\.${name}=|\\["${name}"`).test(engine) && !/^upfront_volume_[12]$/.test(name)), type).toEqual([])
    }
  })

  it('leaves out what each jet has not', () => {
    const at = (type: string) => { const { s } = sat(type); return [s.hidden, s.wires.hook_button_gone.read?.(), s.wires.conversion_button_gone.read?.()] }
    expect(at('f35a')).toEqual([['conversion_button'], 0, 1])
    expect(at('f35c')).toEqual([['conversion_button'], 0, 1])
    expect(at('f35b')).toEqual([['hook_button'], 1, 0])
  })

  it('draws on every glass it has, once, whatever the jet is doing', () => {
    const { s, fly } = sat()
    expect(s.faces.map((face) => face.glass).sort()).toEqual(Object.keys(points.cockpit.screens).sort())
    const bare = flying({ path: null, weapon: null, zone: null, target: null, contacts: [], loads: [], scan: null, cursor: null, route: [], steer: null, radios: [], engines: [], throttles: [], hydraulics: [], mode: 'navigation' })
    const worst = flying({ cautions: CAUTIONS.map((name) => ({ name, level: 'warning' as const })), alarm: 'terrain', gear: 1, radar: 90 })
    const gun = flying({ mode: 'gun', weapon: { name: 'gun', station: 0, count: 181, ready: true, toward: { x: 0, y: 0, z: -1 }, time: 1 }, shots: [{ toward: { x: 0, y: -0.01, z: -1 }, range: 500 }] })
    for (const f of [flying(), bare, worst, gun]) {
      fly(f)
      const { on, pen, words } = paper()
      for (const face of s.faces) {
        expect(Number.isFinite(face.bright?.(f) ?? 1)).toBe(true)
        face.draw(on, f)
      }
      s.visor!.draw(pen, f, 1)
      expect(words.join(' ')).not.toMatch(/NaN|undefined|null|Infinity/)
    }
  })

  it('shows a new frame’s state, not the last one’s', () => {
    const { s, fly } = sat()
    for (const glass of ['display_left', 'standby']) {
      const face = s.faces.find((one) => one.glass === glass)!
      const read = (more: Partial<Flight>) => { const f = flying(more), { on, words } = paper(); fly(f); face.draw(on, f); return words.join() }
      expect(read({}), glass).not.toBe(read({ altitude: 1000, fuel: { ...flying().fuel, inside: 900 } }))
    }
  })

  it('lights its lamps', () => {
    const a = sat(), b = sat('f35b')
    expect(lit(a, flying())).toEqual([])
    a.held.hook_handle = b.held.hook_handle = 1
    expect(lit(a, flying())).toEqual(['hook_button'])
    expect(lit(b, flying())).toEqual(['conversion_button'])
    a.held.gear_handle = a.held.brake_handle_twist = 1
    expect(lit(a, flying({ gear: 0.5 }))).toEqual(['brake_applied', 'gear_handle', 'hook_button'])
    expect(lit(a, flying({ gear: 1 }))).toEqual(['brake_applied', 'hook_button'])
    expect(lit(a, flying({ lights: { ...flying().lights, test: true } }))).toEqual(Object.keys(points.cockpit.lamps).sort())
    expect(lit(a, flying({ power: { battery: false, main: false } }))).toEqual([])
  })
})

describe.skipIf(!there)('the switches', () => {
  it('put the game where each of their positions says, and show it again', () => {
    const { s, held, fly } = sat()
    fly(flying())
    const cases: [string, number, Partial<Held>][] = [
      ['master_arm', 2, { master_arm: 0 }], ['master_arm', 1, { master_arm: 1 }], ['master_arm', 0, { master_arm: 1 }], ['gear_handle', 1, { gear_handle: 1 }], ['gear_handle', 0, { gear_handle: 0 }],
      ['lights_landing', 1, { lights_landing: 0 }], ['lights_landing', 0, { lights_landing: 1 }], ['parking_brake', 1, { brake_handle_twist: 1 }], ['battery', 0, { battery: 1 }], ['battery', 1, { battery: 0 }],
      ['ice_engine', 1, { ice_engine: 0 }], ['ice_engine', 0, { ice_engine: 1 }], ['cipher_fill', 1, { identification_keys: 2 }], ['cipher_fill', 0, { identification_keys: 1 }],
      ['lights_position', 1, { lights_position: 1, lights_formation: 1, lights_strobe: 0 }], ['lights_position', 0, { lights_position: 0, lights_formation: 0, lights_strobe: 1 }],
      ['canopy_switch', 2, { canopy_switch: 0 }], ['canopy_switch', 0, { canopy_switch: 2 }], ['volume_voice', 0.3, { upfront_volume_1: 0.3, upfront_volume_2: 0.3 }], ['helmet_mode', 3, {}], ['display_mode', 1, {}], ['seat_safety', 0, { seat_safety: 0 }],
    ]
    for (const [name, at, want] of cases) {
      s.wires[name].set?.(at)
      expect(held, `${name} ${at}`).toMatchObject(want)
      expect(s.wires[name].read?.(), `${name} ${at}`).toBe(at)
    }
  })

  it('lets the parking brake off', () => {
    const { s, done, held } = sat()
    held.brake_handle = 1
    s.wires.parking_brake.set?.(0)
    expect(held.brake_handle).toBe(0)
    expect(done).toEqual([])
  })

  it('does what a push or a turn asks', () => {
    const { s, done } = sat()
    const after = (work: () => void) => { work(); return done.splice(0) }
    expect(after(() => s.wires.hook_button.press?.())).toEqual(['act hook'])
    expect(after(() => s.wires.conversion_button.press?.())).toEqual(['act hook'])
    expect(after(() => s.wires.gear_extension.set?.(1))).toEqual(['act gear.emergency'])
    expect(after(() => s.wires.jettison_emergency.set?.(1))).toEqual(['jettison_emergency'])
    expect(after(() => s.wires.jettison_emergency.set?.(0))).toEqual([])
    expect(after(() => { s.wires.trim_rudder.set?.(0); s.wires.trim_rudder.set?.(1); s.wires.trim_rudder.set?.(2) })).toEqual(['trim_rudder -1', 'trim_rudder 1'])
    expect(after(() => { s.wires.flight_reset.set?.(2); s.wires.flight_reset.set?.(1) })).toEqual(['flight_reset'])
    expect(after(() => s.wires.standby_button_1.press?.())).toEqual(['enter pressure 1013.25'])
    expect(after(() => s.wires.engine_start.set?.(1))).toEqual([]) // it stands there
    expect(after(() => s.wires.engine_start.set?.(0))).toEqual(['fire_left'])
    expect(s.wires.engine_start.read?.()).toBe(0)
    expect(after(() => s.wires.engine_start.set?.(1))).toEqual(['fire_left'])
  })

  it('moves the hands’ controls with the jet’s', () => {
    const { s, fly, held } = sat()
    const at = (f: Partial<Flight>, name: string) => { fly(flying(f)); return s.wires[name].read?.() }
    expect(at({ stick: { right: 0.5, aft: -0.25, yaw: 0.75 } }, 'stick_roll')).toBe(0.5)
    expect(s.wires.stick_pitch.read?.()).toBe(-0.25)
    expect(s.wires.pedal_right.read?.()).toBe(0.75)
    expect([-0.1, 0, 1, 2].map((lever) => at({ throttles: [lever] }, 'throttle'))).toEqual([0, 0, 0.75, 1])
    expect(at({ drive: (name) => (name === 'canopy' ? 0.5 : 0) }, 'canopy_frame')).toBe(0.5)
    s.wires.pedal_adjust_handle.set?.(-1)
    expect(s.wires.pedal_adjust.read?.()).toBeCloseTo(0.2)
    expect(held.master_arm).toBe(1)
  })

  it('starts the engine: the package first, the crank once it is up, and lets both go', () => {
    const { s, fly, held } = sat(), still = { ...flying().engines[0], speed: 0 }
    fly(flying({ time: 10, engines: [still] }))
    expect(held).toMatchObject({ auxiliary_power: 1, engine_crank: 1 })
    s.wires.power_package.set?.(2)
    expect(held).toMatchObject({ auxiliary_power: 0, engine_crank: 1 })
    fly(flying({ time: 20, engines: [still], auxiliary: 0.6 }))
    expect(s.wires.power_package.read?.()).toBe(2)
    expect(held.engine_crank).toBe(1) // not run up yet
    fly(flying({ time: 26, engines: [still], auxiliary: 1 }))
    expect(s.wires.power_package.read?.()).toBe(1)
    expect(held.engine_crank).toBe(0)
    fly(flying({ time: 50, engines: [{ ...still, speed: 0.6 }], auxiliary: 1 }))
    expect(held).toMatchObject({ auxiliary_power: 1, engine_crank: 1 })
    s.wires.engine_start.set?.(0)
    s.wires.power_package.set?.(2)
    fly(flying({ time: 60, engines: [still], auxiliary: 1 }))
    expect(held.engine_crank).toBe(1) // the engine's switch is off
  })
})

describe.skipIf(!there)('the large display', () => {
  it('asks the game for what is touched', () => {
    const { game, done, held } = desk()
    const ask = (wanted: string, f = flying()) => { station.ask(game, f, wanted); return done.splice(0) }
    expect(ask('weapon:GUN')).toEqual(['select gun'])
    expect(ask('weapon:AIM-9X')).toEqual(['select 9x'])
    expect(ask('weapon:AIM-120')).toEqual(['select 120c'])
    expect(ask('weapon:GBU31')).toEqual([])
    expect(ask('contact:one')).toEqual(['choose one'])
    expect(ask('dump')).toEqual(['act dump'])
    expect(ask('refuel')).toEqual(['act probe'])
    expect(ask('throttle')).toEqual(['act atc'])
    expect(ask('reset')).toEqual(['flight_reset'])
    expect(ask('autopilot')).toEqual(['hold attitude'])
    expect(ask('autopilot', flying({ autopilot: { ...flying().autopilot, on: true } }))).toEqual(['hold'])
    held.master_arm = 1
    ask('arm', flying({ armed: false }))
    expect(held.master_arm).toBe(0)
    ask('arm')
    expect(held.master_arm).toBe(1)
  })

  it('carries a finger to its own half, and the wheel to the range', () => {
    const { s, fly, done } = sat()
    fly(flying())
    const [left, right] = s.faces
    expect([left.width, left.height]).toEqual([SIZE.width, SIZE.height])
    left.touch?.(1130, 60, 'down', -1) // AP on the strip
    expect(done.splice(0)).toEqual(['hold attitude'])
    right.touch?.(1130, 60, 'down', -1)
    left.touch?.(1130, 60, 'up', -1)
    expect(done.splice(0)).toEqual([])
    left.touch?.(1200, 500, 'wheel', 1)
    expect(done.splice(0)).toEqual(['act range.up'])
    // the tactical page stands in the left half's second portal, its range's arrows at its right edge
    expect(fresh().pages[1]).toBe('TSD')
    left.touch?.(1280 - 50, 128 + 150, 'down', -1)
    expect(done.splice(0)).toEqual(['act range.up'])
    left.touch?.(1280 - 50, 128 + 270, 'down', -1)
    expect(done.splice(0)).toEqual(['act range.down'])
  })

  it('dims with its knob, and goes dark without power', () => {
    const { s, fly } = sat(), level = (f = flying()) => { fly(f); return s.faces[0].bright!(f) }
    expect(level()).toBe(1)
    s.wires.display_brightness.set?.(-1)
    expect(level()).toBeCloseTo(0.9)
    s.wires.display_mode.set?.(1)
    expect(level()).toBeLessThan(0.5)
    s.wires.display_mode.set?.(0)
    expect(level()).toBe(0)
    s.wires.display_mode.set?.(2)
    expect(level(flying({ power: { battery: true, main: false } }))).toBe(0)
    expect(s.faces[2].bright!(flying({ power: { battery: true, main: false } }))).toBe(1)
  })

  it('reads the surfaces, the fuel’s doors and the compass as the jet has them', () => {
    const drives: Record<string, number> = { 'trailing.left': 0.1, 'trailing.right': 0.2, 'stabilator.left': 0.3, 'stabilator.right': 0.4, 'rudder.left': 0.5, 'rudder.right': 0.6, slat: 0.7 }
    const made = station.picture(flying({ heading: 1, variation: 0.2, drive: (name) => drives[name] ?? 0 }))
    expect(made.surfaces).toEqual({ flaperon: [0.1, 0.2], tail: [0.3, 0.4], rudder: [0.5, 0.6], slat: 0.7 })
    expect(made.heading).toBeCloseTo(0.8)
    expect(made.steer!.bearing).toBeCloseTo(-0.2)
    expect(made.fuel.refuel).toBe(false)
    for (const door of ['receptacle', 'probe']) expect(station.picture(flying({ drive: (name) => (name === door ? 1 : 0) })).fuel.refuel).toBe(true)
    expect(made.rounds.map((one) => [one.station, one.name])).toEqual([[1, 'AIM-9X'], [4, 'AIM-120'], [8, 'AIM-120']])
  })
})

describe.skipIf(!there)('the helmet', () => {
  it('shows the world through the jet and back at each press of the view’s option key, or of the stick’s button', () => {
    const { s, fly, held } = sat()
    held.symbology_reject = 2 // left there by the last jet flown
    fly(flying())
    expect(s.through?.()).toBe(false)
    expect(held.symbology_reject).toBe(0)
    held.symbology_reject = 1
    fly(flying())
    expect([s.through?.(), held.symbology_reject]).toEqual([true, 0])
    fly(flying())
    expect(s.through?.()).toBe(true)
    held.symbology_reject = 1
    fly(flying())
    expect(s.through?.()).toBe(false)
    s.wires.stick_event.press?.()
    expect(s.through?.()).toBe(true)
  })

  it('goes blind with its own fault, its switch or the power', () => {
    const { s, fly } = sat(), sees = (f = flying()) => { fly(f); return [s.visor!.bright!(f) > 0, s.through?.()] }
    s.wires.stick_event.press?.()
    expect(sees()).toEqual([true, true])
    expect(sees(flying({ cautions: [{ name: 'helmet', level: 'caution' }] }))).toEqual([false, false])
    expect(sees(flying({ power: { battery: true, main: false } }))).toEqual([false, false])
    s.wires.helmet_mode.set?.(0)
    expect(sees()).toEqual([false, false])
  })

  it('writes what is gravest', () => {
    expect(station.sight(flying({ cautions: [{ name: 'fuel_low', level: 'caution' }] })).warning).toBe('')
    expect(station.sight(flying({ cautions: [{ name: 'engine_fire_left', level: 'warning' }] })).warning).toBe('ENGINE FIRE')
    expect(station.sight(flying({ alarm: 'terrain', cautions: [{ name: 'engine_fire_left', level: 'warning' }] })).warning).toBe('PULL UP')
  })
})
