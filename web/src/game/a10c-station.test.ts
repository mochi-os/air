// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it, vi } from 'vitest'

import * as pages from './a10c-screens'
import * as pods from './pod'
import * as station from './a10c-station'
import { airframe } from './airframes'
import type { Points } from './cockpit'
import { CAUTIONS, type Canvas, type Caution, type Flight, type Game, type Pen, type Station, type Vector, type Wire } from './station'

// flight.ts asks it for one function, and the package needs a page
vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))


const D = Math.PI / 180, FOOT = 0.3048, MILE = 1852, PSI = 6.894757
const file = fileURLToPath(new URL('../assets/a10c-cockpit-new.json', import.meta.url))
const there = existsSync(file)
const points = (there ? JSON.parse(readFileSync(file, 'utf8')) : null) as Points & { cockpit: { screens: Record<string, unknown>; dials: Record<string, unknown> } }

const engine = { speed: 0.9, fan: 0.85, heat: 700, nozzle: 0, oil: 60 * PSI, flow: 0.4, thrust: 0.7, reheat: false }
// pointed is the jet's own line, so far nose up and right of north.
const pointed = (pitch: number, heading = 0) => {
  const c = Math.cos(pitch), s = Math.sin(pitch), e = Math.sin(heading), n = Math.cos(heading)
  return { forward: { x: c * e, y: s, z: -c * n }, right: { x: n, y: 0, z: e }, up: { x: -s * e, y: c, z: s * n } }
}

// flying is a jet at 5,000 ft over a flat ground going north, with a wingman, a
// pair of Sidewinders, two bombs and a Maverick.
function flying(more: Partial<Flight> = {}): Flight {
  const body = pointed(0)
  return {
    time: 100, clock: 43200, day: 20000, power: { battery: true, main: true }, lights: { instrument: 0.5, console: 0.5, warning: 1, night: false, test: false },
    body, head: body, path: body.forward, heading: 0, variation: 0, track: 0, pitch: 0, roll: 0, alpha: 3 * D, slip: 0, side: 0, position: { latitude: 0, longitude: 0, altitude: 1524 }, grounded: false,
    airspeed: 140, true: 150, groundspeed: 150, mach: 0.45, climb: 0, acceleration: 0, load: 1, most: 3, least: 0.8, altitude: 1524, pressure: 1013, sea: 1013, outside: 5, wind: { from: 0, speed: 0 }, radar: 1524, floor: 150, weight: 16000,
    engines: [engine, engine], throttles: [0.7, 0.7],
    fuel: { inside: 4900, capacity: 4989.5, outside: 0, flow: 0.8, joker: 1500, bingo: 1000, dump: false }, hydraulics: [1, 1], auxiliary: 0, cabin: 1500, stick: { right: 0, aft: 0, yaw: 0 }, trim: { pitch: 0, roll: 0, yaw: 0 }, steering: false, gear: 0, drive: () => 0,
    autopilot: { on: false, throttle: false, altitude: null, heading: null, speed: null }, director: null, mode: 'navigation', armed: true, weapon: null, zone: null,
    loads: [{ station: 3, fixture: 'lau117', name: 'agm65d', count: 1 }, { station: 4, fixture: '', name: 'mk82', count: 1 }, { station: 8, fixture: '', name: 'mk82', count: 1 }, { station: 9, fixture: '', name: '', count: 0 }, { station: 11, fixture: 'twin', name: '9m', count: 2 }],
    rounds: [], gun: 1174, shots: [], contacts: [{ name: 'two', type: '', toward: { x: 0.1, y: 0, z: -1 }, north: 2 * MILE, east: 400, altitude: 1500, heading: 0, speed: 150, range: 2 * MILE, closure: 0, kind: 'friend', source: 'link', chosen: false }], target: null, scan: null, cursor: null,
    threats: [], countermeasures: { chaff: 240, flares: 240, jamming: false }, route: [{ number: 0, name: 'BASE', north: 0, east: 0, altitude: null }, { number: 1, name: 'IP', north: 30 * MILE, east: 0, altitude: 600 }, { number: 2, name: '', north: 30 * MILE, east: 30 * MILE, altitude: null }],
    steer: { number: 1, name: 'IP', bearing: 0, range: 30 * MILE, time: 370, off: 0, altitude: 600 }, selected: { heading: 0.5, course: 1 }, beacon: { bearing: 0.2, range: 40 * MILE }, landing: null, radios: ['7', '305.00'], code: '4000', cautions: [], caution: false, alarm: '', own: null,
    ...more,
  }
}
const bare = flying({ path: null, radar: null, weapon: null, contacts: [], loads: [], route: [], steer: null, selected: { heading: 0, course: null }, beacon: null, radios: [], engines: [], throttles: [], hydraulics: [], code: '' })
const gun = flying({ mode: 'gun', weapon: { name: 'gun', station: 0, count: 1174, ready: true, toward: null, time: null }, body: pointed(-20 * D), path: pointed(-20 * D).forward, climb: -51 })
const bombing = flying({ mode: 'ground', weapon: { name: 'mk82', station: 4, count: 2, ready: true, toward: { x: 0, y: -0.6, z: -0.8 }, time: 12 } })

// WIRES are the game's as engine.ts pit_wiring has them: switches by their positions
// at the start, and buttons.
const SWITCHES = {
  master_arm: 1, gear_handle: 0, sensor_laser: 1, brake_skid: 0, brake_handle: 0, lights_landing: 1, lights_strobe: 1, lights_position: 0, lights_warning: 1, lights_console: 0.5, lights_instrument: 0.5, lights_flood: 0, lights_formation: 0, lights_test: 1,
  dispenser_mode: 1, jammer_mode: 0, battery: 0, generator_left: 0, generator_right: 0, fuel_probe: 1, sensor_inertial: 3, antenna_radio: 1, antenna_identification: 1, symbology_mode: 0, symbology_brightness: 0.8,
  auxiliary_power: 1, engine_crank: 1, seat_safety: 1, canopy_switch: 1, bleed_air: 2, flap: 0, throttle_speedbrake: 1, upfront_volume_1: 0.5, upfront_volume_2: 0.5, volume_weapon: 0.5, volume_navigation: 0.5, volume_warning: 0.5,
  fuel_external_wing: 1, fuel_external_centre: 1,
}
type Held = Record<keyof typeof SWITCHES, number>
interface Desk { game: Game; held: Held; done: string[] }
function desk(could = true): Desk {
  const held: Held = { ...SWITCHES }, done: string[] = []
  const wires: Record<string, Wire> = {}
  for (const name of Object.keys(SWITCHES) as (keyof Held)[]) wires[name] = { read: () => held[name], set: (v) => void (held[name] = v) }
  for (const name of ['fire_left', 'fire_right', 'extinguisher', 'gear_silence', 'master_caution', 'jettison_emergency', 'threat_offset', 'upfront_identify', 'trim_takeoff']) wires[name] = { read: () => 0, press: () => void done.push(name) }
  wires.canopy_jettison = { read: () => 0, pull: () => void done.push('canopy_jettison') }
  wires.trim_rudder = { read: () => 0.75, act: (way) => void done.push(`rudder ${way}`) }
  wires.standby_altimeter_set = { act: (way) => void done.push(`standby ${way}`) }
  const note = (what: string) => (...list: unknown[]) => void done.push([what, ...list].join(' ').trim())
  const game: Game = {
    type: 'a10c', wires, act: note('act'), enter: (what, value) => { done.push(`enter ${what} ${value}`); return could }, clear: note('clear'), hold: note('hold'), choose: note('choose'), select: note('select'), steer: note('steer'),
    ground: () => 0, language: () => 'english', say: note('say'), ring: note('ring'),
  }
  return { game, held, done }
}

const MAKER = 'ITENING' // the pod's name on standby, after its tall first letter
const own = () => station.kept(points)
const flat = () => 0
const lit = (f: Flight, mine = own(), down = false) => station.lit(f, mine, down, Object.keys(points.cockpit.lamps ?? {}))

// a canvas that checks each number it is handed and keeps the words
function canvas() {
  const words: string[] = [], held: Record<string, unknown> = {}
  const on = new Proxy(held, {
    get: (_, name: string) => name in held ? held[name] : (...list: unknown[]) => {
      for (const v of list.flat()) if (typeof v === 'number' && !Number.isFinite(v)) throw new Error(`${name}(${list})`)
      if (name === 'fillText') words.push(String(list[0]))
      if (name === 'measureText') return { width: 10 }
      if (name === 'createLinearGradient' || name === 'createRadialGradient') return { addColorStop: () => undefined }
    },
    set: (_, name: string, value) => { held[name] = value; return true },
  }) as unknown as Canvas
  return { on, words }
}
// a pen that does the same
function pen() {
  const words: string[] = [], fine = (...list: number[]) => { for (const v of list) expect(Number.isFinite(v)).toBe(true) }
  const on: Pen = { line: fine, path: (list) => fine(...list), ring: fine, dot: fine, text: (one, x, y, size, _, turn) => { fine(x, y, size, turn); words.push(one) } }
  return { on, words }
}

interface Sat extends Desk { s: Station; fly: (f: Flight) => void }
function sat(could = true): Sat {
  const d = desk(could), s = station.start(d.game, points)
  return { ...d, s, fly: (f) => s.step?.(f, 0.02) }
}

it('words every caution the game can name', () => {
  const known = new Set<Caution>([...Object.keys(station.LAMPS) as Caution[], ...station.SILENT])
  expect(CAUTIONS.filter((name) => !known.has(name))).toEqual([])
  expect(station.SILENT.filter((name) => station.LAMPS[name])).toEqual([])
})

describe('the gun', () => {
  const fall = (from: number, pitch: number) => {
    const body = pointed(pitch), f = flying({ position: { latitude: 0, longitude: 0, altitude: from }, body, path: body.forward, climb: 150 * Math.sin(pitch), groundspeed: 150 * Math.cos(pitch) })
    return station.struck(f, flat)
  }
  it('falls where the round’s own way through the air takes it', () => {
    const at = fall(1000, -20 * D)!
    // the same round stepped through the air a millisecond at a time, as the flight core slows one
    const { muzzle, drag } = airframe('a10c').gun!, step = 0.001, p = { x: 0, y: 1000 }, v = { x: (muzzle + 150) * Math.cos(20 * D), y: -(muzzle + 150) * Math.sin(20 * D) }
    let time = 0
    for (; p.y > 0; time += step) {
      const slow = Math.hypot(v.x, v.y) / (drag * Math.exp(1000 / 8500))
      v.x -= v.x * slow * step; v.y -= (v.y * slow + 9.80665) * step
      p.x += v.x * step; p.y += v.y * step
    }
    expect(at.range).toBeLessThan(1000 / Math.sin(20 * D))
    expect(at.range).toBeGreaterThan(1000 / Math.sin(22 * D))
    expect(Math.abs(at.range - Math.hypot(p.x, 1000)) / at.range).toBeLessThan(0.01)
    expect(Math.abs(at.time - time)).toBeLessThan(0.05)
  })
  it('has no place on the ground when it is fired level from high up, or upward', () => {
    expect(fall(9000, 0)).toBeNull()
    expect(fall(1000, 20 * D)).toBeNull()
  })
  it('asks for no ground the world has not', () => {
    expect(station.struck(gun, () => null)).toBeNull()
  })
})

it('turns one digit of a frequency and no other', () => {
  expect(station.stepped(135.1, 100000, 1, 4)).toBeCloseTo(235.1)
  expect(station.stepped(335.1, 100000, 1, 4)).toBeCloseTo(35.1)
  expect(station.stepped(139.9, 1000, 1)).toBeCloseTo(130.9)
  expect(station.stepped(130.9, 1000, -1)).toBeCloseTo(139.9)
  expect(station.stepped(305.075, 25, 1, 4)).toBeCloseTo(305)
  expect(station.stepped(305, 25, -1, 4)).toBeCloseTo(305.075)
})

describe.skipIf(!there)('the A-10C’s cockpit', () => {
  it('ties only controls it has, and lights only lamps it has', () => {
    const { s } = sat()
    expect(Object.keys(s.wires).filter((name) => !(name in points.joints))).toEqual([])
    const lamps = points.cockpit.lamps ?? {}
    expect(Object.values(station.LAMPS).filter((name) => !(name in lamps))).toEqual([])
    const worst = flying({ cautions: CAUTIONS.map((name) => ({ name, level: 'caution' })), caution: true, alarm: 'gear', steering: true, grounded: true, gear: 1, hydraulics: [0, 0], engines: [{ ...engine, heat: 900, speed: 0, oil: 0 }, { ...engine, heat: 900, speed: 0, oil: 0 }], fuel: { ...flying().fuel, inside: 100 }, drive: () => 1, threats: [{ name: 'a', letters: '10', bearing: 0, level: 'launch', airborne: false, place: null }] })
    const mine = own()
    for (const at of [0, 1, 2]) {
      for (const name of Object.keys(mine.switches)) mine.switches[name] = at
      mine.trimmed = true
      mine.oxygen = 0
      mine.starting.left = 1
      for (const main of [false, true]) for (const alpha of [3, 7.5, 12]) expect([...lit({ ...worst, alpha: alpha * D, power: { battery: true, main } }, mine, at > 0)].filter((name) => !(name in lamps))).toEqual([])
    }
    expect(lit(flying({ lights: { ...flying().lights, test: true } })).size).toBe(Object.keys(lamps).length)
    expect(lit(flying({ power: { battery: false, main: false } })).size).toBe(0)
  })

  it('is dark in a jet with nothing wrong', () => {
    expect([...lit(flying({ armed: false }))]).toEqual([])
    expect([...lit(flying())]).toEqual(['gun_ready'])
    expect([...lit(flying({ gear: 1, alpha: station.ONSPEED * D, armed: false }), own(), true)].sort()).toEqual(['approach_right', 'gear_left', 'gear_nose', 'gear_right'])
    const mine = own(), ready = (trim: Flight['trim']) => lit(flying({ grounded: true, trim }), mine).has('takeoff_trim')
    expect(ready({ pitch: 0, roll: 0, yaw: 0 })).toBe(false) // until its button is pressed
    mine.trimmed = true
    expect(ready({ pitch: 0, roll: 0, yaw: 0 })).toBe(true)
    for (const off of ['pitch', 'roll', 'yaw'] as const) expect(ready({ pitch: 0, roll: 0, yaw: 0, [off]: -0.1 }), off).toBe(false)
  })

  it('holds its gun with the gun arm switch at SAFE alone, which the engine asks before the trigger', () => {
    const { s } = sat()
    expect([0, 1, 2].map((at) => (s.wires.gun_arm.set!(at), s.safe!()))).toEqual([false, true, false])
    const engine = readFileSync(fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
    const line = /\n\t(if\(pit_station[^\n]*input\.guns=false;)/.exec(engine)?.[1] ?? ''
    const held = (safe?: boolean) => new Function('pit_station', `const input={ guns:true }; ${line} return input.guns;`)(safe === undefined ? null : { safe: () => safe }) as boolean
    expect([held(true), held(false), held()]).toEqual([false, true, true])
    expect(engine.indexOf(line)).toBeGreaterThan(engine.indexOf('\n\tinput.guns=hotas.trigger')) // after the trigger is read
  })

  it('draws on every glass it has, once, whatever the jet is doing', () => {
    const { s, fly } = sat()
    const glasses = [...Object.keys(points.cockpit.screens), ...Object.keys(points.cockpit.dials)].sort()
    expect(s.faces.map((face) => face.glass).sort()).toEqual(glasses)
    for (const face of s.faces) expect(Boolean(face.round), face.glass).toBe(face.glass in points.cockpit.dials)
    const air = flying({ mode: 'missile', weapon: { name: '9m', station: 11, count: 2, ready: true, toward: { x: 0, y: 0, z: -1 }, time: 5 } })
    for (const f of [flying(), bare, gun, bombing, air, { ...gun, shots: [{ toward: { x: 0, y: -0.01, z: -1 }, range: 0 }] }, flying({ head: pointed(1), landing: { across: 0.01, up: -0.01 } })]) {
      fly(f)
      for (let page = 0; page < 4; page++) {
        for (const side of ['left', 'right']) s.wires[`display_${side}_bottom_${page + 1}`].press?.()
        for (const face of s.faces) {
          const { on, words } = canvas()
          expect(Number.isFinite(face.bright?.(f) ?? 1)).toBe(true)
          face.draw(on, f)
          expect(words.join(' '), face.glass).not.toMatch(/NaN|undefined|null|Infinity/)
        }
      }
      for (const symbols of [s.symbols!, s.visor!]) {
        const { on, words } = pen()
        symbols.draw(on, f, 1)
        expect(words.join(' ')).not.toMatch(/NaN|undefined|null|Infinity/)
        expect(words.length).toBeGreaterThan(3)
      }
    }
  })

  it('shows a new frame’s state, not the last one’s', () => {
    const { s, fly } = sat(), face = s.faces.find((one) => one.glass === 'clock')!
    const read = (clock: number) => { const f = flying({ clock }), { on, words } = canvas(); fly(f); face.draw(on, f); return words.join() }
    expect(read(100)).not.toBe(read(5000))
  })

  it('goes dark without power', () => {
    const { s, fly } = sat(), f = flying({ power: { battery: true, main: false } })
    fly(f)
    for (const face of s.faces) if (!face.reflective) expect(face.bright?.(f), face.glass).toBe(0)
    const { on, words } = pen()
    s.symbols!.draw(on, f, 1)
    expect(words).toEqual([])
    expect(s.visor!.bright!(f)).toBe(0)
    s.wires.helmet_sight.set?.(0) // on its own battery
    expect(s.visor!.bright!(f)).toBe(1)
  })

  it('hides the helmet’s symbols while the pilot looks through a head-up display that shows its own', () => {
    const { s, fly } = sat(), at = (pitch: number, heading: number, more: Partial<Flight> = {}) => { const f = flying({ head: pointed(pitch * D, heading * D), ...more }); fly(f); return s.visor!.bright!(f) }
    expect([at(-7, 0), at(-14, 8), at(0, 0), at(-7, 12), at(-20, 0), at(-50, 5)]).toEqual([0, 0, 0, 0, 0, 0]) // the glass, close beside it, where the HUD view looks, and the panels under it
    expect([at(12, 0), at(-7, 25), at(-40, 60), at(-7, 180)]).toEqual([1, 1, 1, 1])
    expect([at(-27, 0, { body: pointed(-20 * D) }), at(-10, 0), at(-10, 0, { body: pointed(-20 * D) })]).toEqual([0, 0, 1]) // the glass goes with the jet
    s.wires.helmet_sight.set?.(0)
    expect(at(-7, 0, { power: { battery: true, main: false } })).toBe(1) // the glass is dark
  })
})

describe.skipIf(!there)('the switches', () => {
  it('put the game where each of their positions says, and show it again', () => {
    const { s, held, fly } = sat()
    fly(flying())
    const cases: [string, number, Partial<Held>][] = [
      ['external_wing', 0, { fuel_external_wing: 2 }], ['external_wing', 1, { fuel_external_wing: 1 }], ['external_body', 0, { fuel_external_centre: 2 }], ['external_body', 1, { fuel_external_centre: 1 }],
      ['master_arm', 2, { master_arm: 0 }], ['master_arm', 1, { master_arm: 1 }], ['master_arm', 0, { master_arm: 1 }], ['laser_arm', 2, { sensor_laser: 0 }], ['laser_arm', 0, { sensor_laser: 1 }], ['laser_arm', 1, { sensor_laser: 1 }],
      ['gear', 0, { gear_handle: 1 }], ['gear', 1, { gear_handle: 0 }], ['anti_skid', 0, { brake_skid: 1 }], ['anti_skid', 1, { brake_skid: 0 }], ['receiver_door', 1, { fuel_probe: 0 }], ['receiver_door', 0, { fuel_probe: 1 }], ['flaps', 2, { flap: 2 }],
      ['landing_light', 0, { lights_landing: 0 }], ['landing_light', 2, { lights_landing: 0 }], ['landing_light', 1, { lights_landing: 1 }], ['collision_lights', 1, { lights_strobe: 0 }], ['collision_lights', 0, { lights_strobe: 1 }],
      ['position_lights', 0, { lights_position: 1 }], ['position_lights', 1, { lights_position: 0 }], ['position_lights', 2, { lights_position: 1 }], ['dispenser_mode', 0, { dispenser_mode: 2 }], ['dispenser_mode', 1, { dispenser_mode: 2 }], ['dispenser_mode', 4, { dispenser_mode: 1 }], ['dispenser_jammer', 1, { jammer_mode: 3 }],
      ['battery', 0, { battery: 1 }], ['battery', 1, { battery: 0 }], ['generator_left', 0, { generator_left: 1 }], ['generator_right', 0, { generator_right: 1 }], ['auxiliary_power', 1, { auxiliary_power: 0 }], ['inertial_power', 0, { sensor_inertial: 0 }], ['inertial_power', 1, { sensor_inertial: 3 }],
      ['antenna_radio', 0, { antenna_radio: 2 }], ['antenna_radio', 2, { antenna_radio: 0 }], ['display_night', 0, { symbology_mode: 1 }], ['display_night', 1, { symbology_mode: 0 }], ['ejection_arm', 0, { seat_safety: 0 }], ['canopy_switch', 0, { canopy_switch: 2 }], ['canopy_switch', 2, { canopy_switch: 0 }], ['bleed_air', 0, { bleed_air: 0 }], ['bleed_air', 1, { bleed_air: 2 }],
    ]
    for (const [name, at, want] of cases) {
      s.wires[name].set?.(at)
      expect(held, `${name} ${at}`).toMatchObject(want)
      expect(s.wires[name].read?.(), `${name} ${at}`).toBe(at)
    }
  })

  it('raise and lower the seat, the bucket and the eye riding the game’s motor', () => {
    const d = desk(), s = station.start({ ...d.game, wires: { ...d.game.wires, seat_height: { read: () => 1, act: (way) => void d.done.push(`seat ${way}`) }, seat_bucket: { read: () => 0.4 } } }, points)
    s.wires.seat_adjust.act?.(1)
    s.wires.seat_adjust.act?.(-1)
    expect(d.done).toEqual(['seat 1', 'seat -1'])
    expect(s.wires.seat_adjust.read?.()).toBe(2) // thrown up while the motor runs that way
    expect(s.wires.seat_bucket.read?.()).toBe(0.4)
    // the names engine.ts stands the eye by (seat_rise), and a switch a click reaches (pit_new_click)
    const { seat_bucket: bucket, seat_adjust: lever } = points.joints
    expect(bucket).toMatchObject({ motion: 'slide', flown: true })
    expect(bucket.keys![bucket.keys!.length - 1][1]).toBeCloseTo(0.0635, 4)
    expect(lever.flown).toBeUndefined()
    expect(points.cockpit.around).toContain('seat_bucket')
    expect(Object.values(points.joints).filter((one) => one.parent === 'seat_bucket').length).toBe(5)
  })

  it('trim the rudders, and test the fire detectors while the button is held', () => {
    const { s, fly, done } = sat()
    fly(flying())
    s.wires.yaw_trim.act?.(1)
    expect([done, s.wires.yaw_trim.read?.()]).toEqual([['rudder 1'], 0.75])
    const burning = () => [...(s.lamps?.(flying({ armed: false })) ?? [])].sort()
    expect(burning()).toEqual([])
    s.wires.fire_test.press?.()
    expect(burning()).toEqual(['fire_auxiliary', 'fire_left', 'fire_right'])
    s.wires.fire_test.release?.()
    expect(burning()).toEqual([])
  })

  it('follow the game when a key moves it', () => {
    const { s, held } = sat()
    held.master_arm = 0
    expect(s.wires.master_arm.read?.()).toBe(2)
    held.dispenser_mode = 2
    expect(s.wires.dispenser_mode.read?.()).toBeLessThan(2)
    held.dispenser_mode = 1
    expect(s.wires.dispenser_mode.read?.()).toBe(2)
  })

  it('stand in a jet ready to fly where the model opens with them off', () => {
    const mine = own()
    for (const [name, at] of [['display_left_power', 2], ['helmet_sight', 2], ['dispenser_mode', 2], ['interface_unit', 1]] as const) {
      expect(points.joints[name], name).toBeTruthy()
      expect(mine.switches[name], name).toBe(at)
    }
    expect(mine.switches.master_arm).toBe(1)
  })

  it('move the hands’ controls with the jet’s', () => {
    const { s, fly } = sat()
    fly(flying({ stick: { right: 0.5, aft: -0.25, yaw: 0.75 }, throttles: [-0.1, 0.4] }))
    expect(['stick_roll', 'stick_pitch', 'pedal_right', 'throttle_left', 'throttle_right'].map((name) => s.wires[name].read?.())).toEqual([0.5, -0.25, 0.75, -0.1, 0.4])
  })

  it('press the game’s own buttons', () => {
    const { s, fly, done } = sat()
    fly(flying())
    for (const name of ['master_caution', 'gear_silence', 'emergency_jettison', 'threat_separate', 'takeoff_trim']) s.wires[name].press?.()
    s.wires.canopy_jettison.set?.(1)
    s.wires.fire_extinguisher.set?.(-1)
    s.wires.fire_extinguisher.set?.(0)
    s.wires.fire_left.set?.(1)
    s.wires.gear_auxiliary.set?.(1)
    s.wires.identify_position.set?.(2)
    s.wires.accelerometer_reset.act?.(1)
    s.wires.course_set.act?.(-1)
    s.wires.altimeter_pressure.act?.(1)
    expect(done).toEqual(['master_caution', 'gear_silence', 'jettison_emergency', 'threat_offset', 'trim_takeoff', 'canopy_jettison', 'extinguisher', 'fire_left', 'act gear.emergency', 'upfront_identify', 'clear', 'act course.left', 'standby 1'])
  })

  it('has the autopilot do what its switch says, and let go', () => {
    const { s, fly, done } = sat(), press = (f: Partial<Flight> = {}) => { fly(flying(f)); s.wires.autopilot_engage.press?.(); return done.splice(0) }
    expect(press()).toEqual(['hold barometric']) // ALT/HDG
    s.wires.autopilot_mode.set?.(2)
    expect(press()).toEqual(['hold attitude'])
    expect(press({ roll: 0.3 })).toEqual([]) // too much bank for it
    s.wires.autopilot_mode.set?.(0)
    expect(press({ roll: 0.3 })).toEqual(['hold attitude', 'hold barometric'])
    const on = { ...flying().autopilot, on: true }
    expect(press({ autopilot: on })).toEqual(['hold'])
    s.wires.attitude_control.set?.(0)
    expect(done.splice(0)).toEqual(['hold']) // its switch lets go too
    expect(press()).toEqual([])
    s.wires.attitude_control.set?.(1)
    s.wires.yaw_damper_left.set?.(0)
    done.splice(0)
    expect(press()).toEqual([])
  })

  it('starts an engine as its lever leaves OFF, one at a time, once the unit gives air', () => {
    const { fly, held } = sat(), still = { ...engine, speed: 0 }
    const at = (time: number, throttles: number[], speeds: number[], auxiliary = 1) => { fly(flying({ time, grounded: true, throttles, engines: speeds.map((speed) => ({ ...still, speed })), auxiliary })); return held.engine_crank }
    expect(at(10, [-0.1, -0.1], [0, 0])).toBe(1)
    expect(at(11, [0, 0], [0, 0], 0.5)).toBe(1) // no air yet
    expect(at(12, [0, 0], [0, 0])).toBe(0)
    expect(at(30, [0, 0], [0.6, 0])).toBe(2)
    expect(at(60, [0, 0], [0.6, 0.6])).toBe(1)
    held.engine_crank = 0 // the pilot's own key
    expect(at(61, [0, 0], [0.6, 0.6])).toBe(0)
    held.engine_crank = 1
    expect(at(70, [0, 0], [0.6, 0])).toBe(1) // one that dies is not cranked by itself
  })

  it('gives up on an engine that will not run', () => {
    const { s, fly, held } = sat(), dead = [{ ...engine, speed: 0 }, engine]
    fly(flying({ time: 10, engines: dead, throttles: [0, 0.7], auxiliary: 1 }))
    fly(flying({ time: 12, engines: dead, throttles: [0, 0.7], auxiliary: 1 }))
    expect(held.engine_crank).toBe(0)
    fly(flying({ time: 200, engines: dead, throttles: [0, 0.7], auxiliary: 1 }))
    expect(held.engine_crank).toBe(1)
    s.wires.engine_operate_left.set?.(2) // held at IGN
    fly(flying({ time: 202, engines: dead, throttles: [0, 0.7], auxiliary: 1 }))
    expect(held.engine_crank).toBe(0)
  })

  it('goes round the modes, and to the air one when it is held', () => {
    const { s, fly, done } = sat()
    const push = (f: Flight, long = 0.1) => { fly(f); s.wires.master_mode.press?.(); fly({ ...f, time: f.time + long }); s.wires.master_mode.release?.(); return done.splice(0) }
    expect(push(flying())).toEqual(['select gun'])
    expect(push(gun)).toEqual(['act mode.ground'])
    expect(push(bombing)).toEqual([]) // from one of the bombs' to the other: the game stays where it is
    expect(push(bombing)).toEqual(['act mode.ground'])
    expect(push(flying(), 0.8)).toEqual(['select 9m'])
    expect(push(flying({ loads: [] }), 0.8)).toEqual(['select gun'])
    expect(push({ ...gun, loads: [] })).toEqual(['act mode.air']) // it was the air's, whose next is NAV
  })

  it('turns the radios’ knobs a digit at a time, and keeps a number the game will not have', () => {
    const { s, fly, done } = sat()
    fly(flying({ radios: ['135.10', '305.00'] }))
    s.wires.multiband_units.act?.(1)
    s.wires.ultra_fractions.act?.(1)
    s.wires.ultra_hundreds.set?.(0)
    expect(done).toEqual(['enter radio_one 136.1', 'enter radio_two 305.025', 'enter radio_two 205'])
    const refused = sat(false), mine = refused.s
    refused.fly(flying({ radios: ['135.10', '305.00'] }))
    mine.wires.multiband_tens.act?.(1)
    mine.wires.multiband_tens.act?.(1)
    expect(refused.done).toEqual(['enter radio_one 145.1', 'enter radio_one 155.1'])
  })

  it('steps the beacon’s and the landing system’s channels', () => {
    const { s, done } = sat(), { fly } = sat()
    fly(flying())
    s.step?.(flying(), 0.02)
    s.wires.beacon_mode.set?.(2)
    s.wires.beacon_units.act?.(1)
    s.wires.beacon_tens.act?.(1)
    s.wires.landing_frequency.act?.(-1)
    expect(done).toEqual(['enter beacon 74', 'enter beacon 75', 'enter beacon 85', 'enter landing 10'])
  })

  it('starts with the beacon’s set off, and turns it on with its switch, on the channel dialled meanwhile', () => {
    const { s, fly, done } = sat(), f = flying(), face = s.faces.find((one) => one.glass === 'beacon')!
    const shown = () => { const { on, words } = canvas(); fly(f); face.draw(on, f); return words.join('') }
    expect(s.wires.beacon_mode.read?.()).toBe(0)
    fly(f)
    s.wires.beacon_units.act?.(1)
    expect(done).toEqual([])
    expect(shown()).toBe('')
    const own = station.kept(points)
    own.source = 'beacon'
    expect(station.needles(f, own).course.range).toBe(null)
    own.switches.beacon_mode = 2
    expect(station.needles(f, own).course.range).toBe(40 * MILE)
    s.wires.beacon_mode.set?.(2)
    s.wires.beacon_mode.set?.(1) // still on: nothing more to enter
    expect(done).toEqual(['enter beacon 75'])
    expect(s.wires.beacon_mode.read?.()).toBe(1)
    expect(shown()).toContain('075X')
  })

  it('sets the transponder’s code a wheel at a time', () => {
    const { s, fly, done } = sat()
    fly(flying({ code: '4321' }))
    expect(s.wires.identify_third_hundreds.read?.()).toBeCloseTo(3 / 7)
    s.wires.identify_third_units.set?.(1)
    expect(done).toEqual(['enter code 4327'])
  })
})

describe.skipIf(!there)('the up-front panel', () => {
  const typing = (more: Partial<Flight> = {}) => {
    const d = sat()
    d.fly(flying(more))
    return { ...d, keys: (...names: string[]) => { for (const name of names) d.s.wires[`up_front_${name}`].press?.(); return d.done.splice(0) } }
  }
  it('types a number and enters it', () => {
    const { keys } = typing()
    expect(keys('2', 'enter')).toEqual(['steer 2'])
    expect(keys('9', 'enter')).toEqual([]) // no such steerpoint
    expect(keys('clear', '5', '0', '0', 'alert')).toEqual([`enter floor ${500 * FOOT}`])
    expect(keys('2', '5', '1', '0', '0', '0', 'com_2')).toEqual(['enter radio_two 251'])
  })
  it('writes letters, and does its keys’ second work', () => {
    const { s, keys } = typing(), shown = () => { const { on, words } = canvas(); s.faces.find((face) => face.glass === 'control_display')!.draw(on, flying()); return words.join(' ') }
    keys('letter', '2', '2')
    s.step?.(flying({ time: 100.02 }), 0.02)
    expect(shown()).toContain('E')
    keys('letter', 'clear', 'function', '7')
    expect(s.wires.steer_source.read?.()).toBe(0)
    keys('function', 'space')
    expect(s.wires.unit_page.read?.()).toBe(3)
  })
  it('counts down from what was typed', () => {
    const { s, keys, fly } = typing(), left = (time: number) => { const f = flying({ time }); fly(f); const { on, words } = pen(); s.symbols!.draw(on, f, 1); return words.join(' ') }
    keys('1', '3', '0', 'hack')
    expect(left(130)).toContain('01:00')
    keys('hack')
    expect(left(131)).not.toContain('00:59')
  })
  it('does nothing without power', () => {
    const { keys } = typing({ power: { battery: true, main: false } })
    expect(keys('2', 'enter', 'mark')).toEqual([])
  })
})

describe.skipIf(!there)('the state behind the displays', () => {
  it('names the mode the game and the cockpit are in together', () => {
    const mine = own()
    expect([flying(), gun, bombing].map((f) => station.mode(f, mine))).toEqual(['NAV', 'GUNS', 'CCIP'])
    mine.delivery = 'CCRP'
    mine.air = true
    expect([flying({ mode: 'missile' }), gun, bombing].map((f) => station.mode(f, mine))).toEqual(['AIR', 'AIR', 'CCRP'])
  })

  it('reads magnetic where the jet’s compass does', () => {
    const f = flying({ heading: 1, variation: 0.2, steer: { ...flying().steer!, bearing: 1.5 } }), mine = own()
    expect(station.glass(f, mine, flat).heading).toBeCloseTo(0.8)
    expect(station.glass(f, mine, flat).steer?.bearing).toBeCloseTo(1.3)
    expect(station.needles(f, mine).heading).toBeCloseTo(0.8)
    expect(station.needles(f, mine).steer).toBeCloseTo(1.3)
    expect(station.needles(f, mine).course.set).toBeCloseTo(0.8)
  })

  it('names a launcher by its rockets, and aims them as rockets', () => {
    const with_rockets = (name: string) => flying({ ...bombing, weapon: { ...bombing.weapon!, name, station: 2, count: 7, toward: { x: 0, y: -0.6, z: -0.8 } }, loads: [{ station: 2, fixture: 'pylon', name, count: 7 }] })
    for (const [name, shown] of [['lau131', 'M151'], ['lau131-apkws', 'AGR-20A']]) {
      expect(station.picture(with_rockets(name), own()).stores.find((one) => one.station === 2)).toMatchObject({ name: shown, use: 'rocket' })
      expect(station.glass(with_rockets(name), own(), flat).rocket).toBe(true)
    }
    expect(station.glass(bombing, own(), flat).rocket).toBe(false)
  })

  it('counts to a bomb’s release over the place steered to', () => {
    const mine = own(), toward: Vector = { x: 0, y: -0.6, z: -0.8 }
    mine.delivery = 'CCRP'
    const at = (range: number, bearing = 0) => station.glass({ ...bombing, weapon: { ...bombing.weapon!, toward }, steer: { ...flying().steer!, range, bearing } }, mine, flat).release!
    const thrown = (1524 / 0.6) * 0.8
    expect(at(thrown).time).toBeCloseTo(0)
    expect(at(thrown + 1500).time).toBeCloseTo(10)
    expect(at(thrown + 1500, 0.1).off).toBeCloseTo(0.1)
  })

  it('calls a store ready once the master arm is on, but never a Maverick, which cannot leave its rail yet', () => {
    const shown = (armed: boolean) => Object.fromEntries(station.picture(flying({ armed }), own()).stores.filter((one) => one.use).map((one) => [one.station, one.status]))
    expect(shown(true)).toMatchObject({ 3: '', 4: 'RDY', 8: 'RDY' })
    expect(Object.values(shown(false)).every((status) => status === '')).toBe(true)
  })
  it('marks a station whose rack a hit has jammed, armed or not, and no other', () => {
    const shown = (armed: boolean) => Object.fromEntries(station.picture(flying({ armed, loads: flying().loads.map((one) => (one.station === 4 ? { ...one, jammed: true } : one)) }), own()).stores.filter((one) => one.use).map((one) => [one.station, one.status]))
    expect(shown(true)).toMatchObject({ 4: 'HUNG', 8: 'RDY' })
    expect(shown(false)).toMatchObject({ 4: 'HUNG', 8: '' })
  })
  it('counts the targeting pod working only where one hangs and its switch is on, and names it on its station', () => {
    const pod = flying({ loads: [{ station: 10, fixture: 'litening', name: '', count: 0 }] }), mine = own()
    mine.switches.targeting_pod = 1
    expect([station.picture(pod, mine).working.TGP, station.picture(flying(), mine).working.TGP]).toEqual([true, false])
    expect(station.picture(pod, mine).stores.find((one) => one.station === 10)).toMatchObject({ rack: 'AAQ-28', name: '', use: '' })
    const page = (f: Flight) => { const { on, words } = canvas(); pages.draw(on, 'right', mine.displays, station.picture(f, mine)); return words }
    expect([page(pod).includes(MAKER), page(flying()).includes(MAKER), page(flying()).includes('TGP OFF')]).toEqual([true, false, true])
    mine.switches.targeting_pod = 0
    expect(station.picture(pod, mine).working.TGP).toBe(false)
    expect([page(pod).includes(MAKER), page(pod).includes('TGP OFF')]).toEqual([false, true])
  })
  it('warms a Maverick for three minutes, or has done before a start in the air', () => {
    const air = own(), ground = own(), f = flying({ grounded: true }), status = (mine: station.Own) => station.picture(f, mine).missile!.status
    station.pass(flying(), air, 0.02)
    station.pass(f, ground, 0.02)
    expect([status(air), status(ground)]).toEqual(['RDY', 'ALIGN'])
    for (let k = 0; k < 190; k++) station.pass(f, ground, 1)
    expect(status(ground)).toBe('RDY')
    station.pass({ ...f, power: { battery: true, main: false } }, ground, 1)
    expect(status(ground)).toBe('OFF')
  })

  it('splits the fuel as its selector says, and keeps the sum', () => {
    const mine = own(), f = flying({ fuel: { ...flying().fuel, inside: 3500 } })
    const at = (display: number) => { mine.switches.fuel_display = display; return station.measured(f, mine) }
    expect(at(0).left + at(0).right).toBeCloseTo(3500)
    expect(at(1).left + at(1).right + at(2).left + at(2).right).toBeCloseTo(3500)
    expect(at(4).right).toBe(0)
    for (const display of [0, 1, 2, 3, 4]) expect(at(display).total).toBe(3500)
  })

  it('marks a place, keeps it as the jet goes on, and steers to it', () => {
    const { game, done } = desk(), mine = own(), f = flying()
    expect(station.perform(game, mine, f, 'mark')).toBe(true)
    expect(station.perform(game, mine, f, 'steer 51')).toBe(true)
    expect(done).toEqual([]) // the game's own steering is left alone
    const later = flying({ position: { ...f.position, latitude: 0.1 } }), to = station.steering(later, mine)!
    expect(to.name).toBe('MARK A')
    expect(Math.abs(to.bearing)).toBeCloseTo(Math.PI)
    expect(to.range).toBeCloseTo(0.1 * D * 6371008.8)
    expect(station.perform(game, mine, f, 'steer 2')).toBe(true)
    expect(done).toEqual(['steer 2'])
    expect(mine.mark).toBeNull()
  })

  it('chooses what hangs on a station the stores page is asked for', () => {
    const { game, done } = desk(), mine = own(), f = flying(), d = mine.displays
    d.left.pages[0] = 'DSMS'
    d.left.chosen = 0
    const ask = pages.press(d, station.picture(f, mine), 'left', 'left', 2)
    expect(ask).toBe('station 4')
    expect(station.perform(game, mine, f, ask)).toBe(true)
    expect(station.perform(game, mine, f, 'station 9')).toBe(false) // empty
    expect(done).toEqual(['select mk82'])
  })
})

describe.skipIf(!there)('the targeting pod', () => {
  const LOAD = { station: 10, fixture: 'litening', name: '', count: 0 }
  const TARGET = { x: 0, y: 0, z: -8000 }
  const about = (x: number, z: number) => ({ id: 7, position: { x, y: 0, z }, velocity: { x: 0, y: 0, z: 0 }, size: 4 })
  // aboard is a jet with the pod under its right wing at 1,524 m over level ground, going
  // north; fly carries it on, and the pod after it as the game does.
  function aboard(more: Partial<Flight> = {}, things: pods.Thing[] = []) {
    const d = desk(), state = pods.fresh(), steer: { at: Vector | null } = { at: { ...TARGET } }
    const world: pods.World = { things, clear: () => true, meet: (from, toward) => (toward.y < 0 ? { x: from.x - (toward.x / toward.y) * from.y, y: 0, z: from.z - (toward.z / toward.y) * from.y } : null) }
    const picture = { picture: true } as unknown as HTMLCanvasElement
    d.game.pod = { state, world, picture, ready: () => true, fix: (place) => ({ x: place.x, z: place.z, elevation: place.y }), steer: () => steer.at }
    const trigger = { pulled: false }
    d.game.wires = { ...d.game.wires, stick_trigger: { read: () => (trigger.pulled ? 1 : 0) } }
    const s = station.start(d.game, points)
    let f = flying({ loads: [LOAD], ...more })
    const fly = (seconds = 0.05, change: Partial<Flight> = {}) => {
      for (let k = 0; k < Math.max(1, Math.round(seconds / 0.05)); k++) {
        f = { ...f, ...change, time: f.time + 0.05 }
        s.step?.(f, 0.05)
        const asked = s.pod?.()
        if (asked) pods.step(state, asked.sight, { position: { x: 0, y: f.position.altitude, z: 0 }, ...f.body, ...asked }, world, 0.05)
      }
    }
    const push = (name: string, way = 1) => { s.wires[name].set?.(way); s.wires[name].set?.(0) }
    const page = (side: 'left' | 'right' = 'right') => { const { on, words } = canvas(); s.faces.find((face) => face.glass === `display_${side}`)!.draw(on, f); return words }
    const tap = (edge: string, number: number) => s.wires[`display_right_${edge}_${number}`].press?.()
    fly(3)
    return { ...d, s, state, steer, trigger, fly, push, page, tap }
  }
  // sat at the pod's page: the coolie pushed right, to the display that opens on it
  function seated(more: Partial<Flight> = {}, things: pods.Thing[] = []) {
    const one = aboard(more, things)
    one.push('coolie_lateral')
    one.fly()
    return one
  }
  const below = (state: pods.Pod) => Math.asin(-state.look!.y)

  it('is asked for as it hangs, with its head turned in on the wheels and its laser as its switch has it', () => {
    const { s, fly } = aboard()
    expect(s.pod!()).toMatchObject({ switch: 'on', shut: false, laden: false, laser: 'safe', trigger: false, shown: true })
    expect(s.pod!()!.sight.middle[2]).toBeGreaterThan(4) // under the right wing
    fly(0.05, { loads: [LOAD, { station: 9, fixture: 'ter9a', name: '', count: 0 }] })
    expect(s.pod!()!.laden).toBe(true)
    const lasers = [0, 1, 2].map((at) => (s.wires.laser_arm.set!(at), s.pod!()!.laser))
    expect(lasers).toEqual(['training', 'safe', 'armed'])
    fly(0.05, { gear: 1 })
    expect(s.pod!()).toMatchObject({ shut: true, laser: 'armed' })
    fly(0.05, { gear: 1, grounded: true })
    expect(s.pod!()).toMatchObject({ shut: true, laser: 'safe' })
    s.wires.targeting_pod.set!(0)
    expect(s.pod!()!.switch).toBe('off')
    fly(0.05, { loads: [{ ...LOAD, jammed: true }] })
    expect(s.pod!()).toBeNull()
    fly(0.05, { loads: [] })
    expect(s.pod!()).toBeNull()
  })

  it('shows its picture while a lit display is on its page', () => {
    const { s } = aboard()
    const shown = () => s.pod!()!.shown
    expect(shown()).toBe(true)
    s.wires.display_right_bottom_2.press?.()
    expect(shown()).toBe(false)
    s.wires.display_right_bottom_1.press?.()
    s.wires.display_right_power.set!(0)
    expect(shown()).toBe(false)
  })

  it('runs already in a jet met in the air, and warms up on standby in one on the ground', () => {
    expect(aboard().state.power).toBe('operating')
    const { state, fly, page, tap } = aboard({ grounded: true, gear: 1 })
    expect(state.power).toBe('warming')
    expect(page()).toContain('NOT TIMED OUT')
    fly(28)
    expect(state.power).toBe('standby')
    expect(page()).toContain(MAKER)
    tap('top', 2)
    fly()
    expect([state.power, state.stowed]).toEqual(['operating', true])
    expect(page()).toContain('STOWED')
    fly(0.05, { grounded: false, gear: 0 })
    expect(pods.looks(state)).toBe(true)
  })

  it('looks down from the nose, then where the china hat held sends it, a mark of the pilot’s own too', () => {
    const { s, state, fly, steer, tap } = seated()
    expect(below(state)).toBeCloseTo(Math.atan(0.15), 3)
    const send = () => { s.wires.throttle_china.press!(-1); fly(0.7); s.wires.throttle_china.release!(); fly(2) }
    send()
    expect(state.place).toEqual(steer.at)
    expect(state.look!.z).toBeCloseTo(-8000 / Math.hypot(8000, 1524), 2)
    s.wires.unit_mk.press!() // here
    s.wires.steer_source.set!(1)
    fly(2, { position: { latitude: -0.05, longitude: 0, altitude: 1524 } }) // 5.6 km south of the mark
    expect(state.place!.z).toBeCloseTo((-0.05 * Math.PI * 6371008.8) / 180, -1)
    tap('top', 2)
    fly(2)
    expect(below(state)).toBeCloseTo(Math.atan(0.15), 3)
  })

  it('keeps to a place, the ground round it or a thing on it, by the hat and by the game’s keys', () => {
    const { s, state, push, fly } = seated({}, [about(5, -1524 / 0.15)])
    push('target_management_vertical', -1)
    expect(state.hold).toBe('place')
    push('target_management_vertical')
    expect(state.hold).toBe('point')
    push('target_management_vertical')
    expect(state.hold).toBe('area')
    expect(s.key!('acquire')).toBe(true)
    expect(state.hold).toBe('point')
    expect(s.wires.target_management_vertical.read!()).toBe(1) // seen to move
    fly(0.3)
    expect(s.wires.target_management_vertical.read!()).toBe(0)
    expect(s.key!('radar.undesignate')).toBe(true)
    expect(state.hold).toBe('place')
    const bare = seated()
    bare.push('target_management_vertical')
    expect(bare.state.hold).toBe('area') // nothing there to take
  })

  it('has the slew control only while its page has the hands’, and takes up what it held once let go', () => {
    const { s, state, push, fly } = seated()
    expect(s.slew!(1, 0)).toBe(true)
    expect([state.hold, state.push]).toEqual(['place', { x: 1, y: 0 }])
    s.slew!(0, 0)
    push('target_management_vertical')
    s.slew!(0, 1)
    fly()
    expect(state.hold).toBe('place')
    s.slew!(0, 0)
    expect(state.hold).toBe('area')
    s.slew!(1, 0)
    push('coolie_lateral', -1) // to the other display, the control still held
    expect(s.slew!(1, 0)).toBe(false)
    expect([state.push, state.hold]).toEqual([{ x: 0, y: 0 }, 'area'])
    expect(['acquire', 'radar.undesignate'].map((key) => s.key!(key))).toEqual([false, false])
  })

  it('leaves the game its keys with no pod to work, but for the hats that choose a display and scale its map', () => {
    const { s, fly } = sat()
    fly(flying())
    const took = (key: string) => s.key!(key)
    expect(['acquire', 'tdc.designate', 'radar.undesignate'].map(took)).toEqual([false, false, false])
    expect([took('range.up'), s.slew!(1, 1)]).toEqual([true, false]) // the map's, on the left
    expect([took('sensor.right'), took('range.up')]).toEqual([true, false]) // a pod's page without a pod
    expect([took('sensor.forward'), took('range.down')]).toEqual([true, false]) // the head-up display
    expect(took('fire')).toBe(false)
  })

  it('changes its field, its size and its camera from the throttle and the stick', () => {
    const { s, state, push, fly, page } = seated()
    const china = (seconds: number) => { s.wires.throttle_china.press!(1); fly(seconds); s.wires.throttle_china.release!() }
    china(0.1)
    expect(state.narrow).toBe(true)
    fly()
    expect(page()).toEqual(expect.arrayContaining(['NARO', '0Z', 'WHOT']))
    for (let k = 0; k < 12; k++) push('display_management_vertical')
    expect(state.zoom).toBe(pods.ZOOM)
    expect(page()).toContain('9Z')
    expect(s.key!('range.up')).toBe(true)
    expect(page()).toContain('8Z')
    const seen = [1, 2, 0].map((at) => { s.wires.throttle_boat.set!(at); fly(); return page().find((word) => ['CCD', 'BHOT', 'WHOT'].includes(word)) })
    expect(seen).toEqual(['CCD', 'BHOT', 'WHOT'])
  })

  it('fires its laser by the nosewheel button, and by the trigger where that has nothing else to fire', () => {
    const { s, trigger, state, fly, tap } = seated()
    const pull = (on: boolean) => void (trigger.pulled = on)
    s.wires.laser_arm.set!(2)
    s.wires.nosewheel_steering.press!()
    fly()
    expect([state.laser.firing, s.wires.nosewheel_steering.read!()]).toEqual([true, 1])
    s.wires.nosewheel_steering.release!()
    fly()
    expect(state.laser.firing).toBe(false)
    const by = (change: Partial<Flight>) => { pull(true); fly(0.05, change); const { firing } = state.laser; pull(false); fly(0.05, change); return firing }
    expect(by({ mode: 'navigation' })).toBe(true)
    expect(by({ mode: 'ground', weapon: { name: 'mk82', station: 4, count: 2, ready: true, toward: null, time: null } })).toBe(true)
    expect(by({ mode: 'ground', weapon: { name: 'gun', station: 0, count: 1174, ready: true, toward: null, time: null } })).toBe(false)
    expect(by({ mode: 'missile', weapon: null })).toBe(false)
    // latched, a press starts it and the next stops it
    fly(0.05, { mode: 'navigation' })
    tap('top', 1)
    tap('right', 3)
    pull(true); fly(); pull(false); fly()
    expect(state.laser.firing).toBe(true)
    pull(true); fly(); pull(false); fly()
    expect(state.laser.firing).toBe(false)
    // against aircraft only once its control page allows it
    tap('top', 4)
    pull(true); fly()
    expect(state.laser.firing).toBe(false)
    tap('top', 1)
    tap('right', 2)
    fly()
    expect(state.laser.firing).toBe(true)
  })

  it('takes a code typed on the unit, and its picture’s level by hand', () => {
    const { s, state, fly, page, tap } = seated()
    const type = (code: string) => { for (const digit of code) s.wires[`unit_${digit}`].press?.() }
    tap('top', 1)
    type('1921')
    tap('left', 3)
    fly()
    expect([state.laser.code, page().includes('INPUT ERROR')]).toEqual([pods.CODE, true])
    s.wires.unit_clr.press?.()
    s.wires.unit_clr.press?.()
    type('1511')
    tap('left', 3)
    fly()
    expect([state.laser.code, page().includes('INPUT ERROR'), page().includes('1511')]).toEqual([1511, false, true])
    tap('right', 5)
    expect([state.gain, state.level].every((value) => value !== null)).toBe(true)
    tap('top', 1)
    const before = state.gain!
    tap('left', 1)
    expect(state.gain! - before).toBeCloseTo(1 / 7)
    for (let k = 0; k < 12; k++) tap('left', 2)
    expect(state.gain).toBe(0)
    fly()
    expect(page()).toContain('1G')
    tap('left', 3)
    tap('left', 2)
    expect(state.level).toBeLessThan(before)
    tap('top', 1)
    tap('right', 5)
    expect([state.gain, state.level]).toEqual([null, null])
  })

  it('marks the place under its cross', () => {
    const { s, push, fly } = seated()
    push('target_management_lateral')
    s.wires.steer_source.set!(1)
    fly()
    const { on, words } = pen()
    s.symbols!.draw(on, flying({ loads: [LOAD] }), 1)
    expect(words.some((word) => word.startsWith('51/MARK A'))).toBe(true)
  })

  it('looks for aircraft in its other mode, where nothing marks the head-up display', () => {
    const { state, push, tap, fly, s, page } = seated({}, [])
    const drawn = () => { const { on, words } = pen(); s.symbols!.draw(on, flying({ loads: [LOAD] }), 1); return words }
    s.wires.laser_arm.set!(0)
    fly()
    expect([drawn().includes('TL'), page().includes('TL')]).toEqual([true, true])
    tap('top', 4)
    fly(1)
    expect(below(state)).toBeCloseTo(Math.atan(0.041), 3)
    expect(drawn().includes('TL')).toBe(false)
    s.slew!(0, 1)
    fly()
    s.slew!(0, 0)
    expect(state.hold).toBe('rates')
    expect(page()).toEqual(expect.arrayContaining(['RATES', 'TRNG', 'OFF']))
    push('target_management_vertical')
    expect(state.hold).toBe('rates') // no area to hold in the sky
  })

  it('lays its picture first and everything else over it, and none while the jet is in the way', () => {
    const order = (change: Partial<pods.Pod>) => {
      const mine = own(), f = flying({ loads: [LOAD] }), calls: string[] = []
      mine.displays.pod.mode = 'ground'
      const state: pods.Pod = { ...pods.fresh(), power: 'operating', stowed: false, look: { x: 0, y: -0.6, z: -0.8 }, crown: { x: 0, y: 0.8, z: -0.6 }, field: 0.07, ...change }
      const game = { pod: { state, world: {} as pods.World, picture: { it: true } as unknown as HTMLCanvasElement, ready: () => true, fix: () => ({ x: 0, z: 0, elevation: 0 }), steer: () => null } }
      const { on } = canvas(), spy = new Proxy(on, { get: (all, name: string) => { if (['drawImage', 'fillText', 'stroke', 'fill', 'fillRect'].includes(name)) calls.push(name); return Reflect.get(all, name) as unknown }, set: (all, name, value) => Reflect.set(all, name, value) })
      pages.draw(spy, 'right', mine.displays, station.picture(f, mine, null, station.pointing(game, mine, f)))
      return calls
    }
    const calls = order({}), first = calls.indexOf('drawImage')
    expect(first).toBeGreaterThanOrEqual(0)
    expect(calls.slice(0, first).some((name) => name === 'fillText' || name === 'stroke')).toBe(false)
    expect(calls.slice(first).filter((name) => name === 'fillText').length).toBeGreaterThan(5)
    expect(order({ masked: true })).not.toContain('drawImage')
    expect(order({ stowed: true })).not.toContain('drawImage')
  })
})
