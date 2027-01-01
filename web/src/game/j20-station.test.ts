// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import { airframe } from './airframes'
import type { Points } from './cockpit'
import { lit, start, TURNED, wired } from './j20-station'
import * as screens from './j20screens'
import { span } from './legends'
import { blank } from './seat'
import { lettered, type Flight, type Game, type Pen, type Wire } from './station'

const read = (name: string) => fileURLToPath(new URL(name, import.meta.url))
const file = read('../assets/j20-cockpit.json')
const points = existsSync(file) ? (JSON.parse(readFileSync(file, 'utf8')) as Points) : null
const engine = readFileSync(read('./engine.ts'), 'utf8')

const flying = (more: Partial<Flight> = {}): Flight => ({ ...blank(), gear: 0, power: { battery: true, main: true }, ...more })

// desk is a game whose every wire remembers where it was put and what was done to it.
function desk(held: Record<string, number> = {}) {
  const done: string[] = []
  const wires = new Proxy({} as Record<string, Wire>, {
    get: (_, name: string): Wire => ({ read: () => held[name] ?? 0, set: (v) => { held[name] = v; done.push(`${name} ${v}`) }, press: () => void done.push(name), pull: () => void done.push(`${name} pulled`), act: (way) => void done.push(`${name} by ${way}`) }),
  })
  const note = (what: string) => (...words: unknown[]) => void done.push([what, ...words].join(' ').trim())
  const game = {
    type: 'j20', wires, act: note('act'), hold: note('hold'), language: () => 'chinese',
    clear: note('clear'), choose: note('choose'), select: note('select'), steer: note('steer'),
    enter: (what: string, value: number) => { done.push(`enter ${what} ${value}`); return true },
  } as unknown as Game
  return { game, held, done }
}

describe('the J-20’s controls', () => {
  it('are tied to the game’s own by names it has', () => {
    const asked = new Set<string>()
    const wires = new Proxy({} as Record<string, Wire>, { get: (_, name: string) => { asked.add(name); return {} } })
    wired({ ...desk().game, wires }, () => null)
    const from = engine.indexOf('function pit_wiring()'), wiring = engine.slice(from, engine.indexOf('pit_wires=w; return w; }', from))
    const missing = [...asked].filter((name) => !wiring.includes(`w.${name}=`) && !['upfront_emission', 'upfront_volume_1', 'threat_power', 'fire_left', 'fire_right'].includes(name))
    expect(asked.size).toBeGreaterThan(60)
    expect(missing).toEqual([])
  })

  it('stand on the model, each turned switch with a place for each of its positions', () => {
    if (!points) return
    const wires = wired(desk().game, () => null)
    expect(Object.keys(wires).filter((name) => !points.joints[name])).toEqual([])
    for (const [name, order] of Object.entries(TURNED)) expect((points.joints[name] as { positions?: number }).positions, name).toBe(order.length)
  })

  it('show what the game holds and put it where they are thrown', () => {
    const { game, held } = desk({ master_arm: 1, battery: 0, jammer_mode: 4 }), wires = wired(game, () => null)
    expect([wires.master_arm.read!(), wires.battery.read!(), wires.jammer_mode.read!()]).toEqual([0, 2, 3])
    wires.master_arm.set!(1)
    wires.battery.set!(0)
    wires.bleed_air.set!(3)
    wires.fuel_wing.set!(0)
    expect(held).toMatchObject({ master_arm: 0, battery: 2, bleed_air: 0, fuel_external_wing: 2 })
  })

  it('hold the weapon bays’ doors shut, leave them to the rounds, or hold them open', () => {
    const { game, held } = desk({ doors: 1 }), wires = wired({ ...game, doors: game.wires.doors }, () => null)
    expect(wires.bay_doors.read!()).toBe(1)
    wires.bay_doors.set!(2)
    expect([held.doors, wires.bay_doors.read!()]).toEqual([2, 2])
    const from = engine.indexOf('function station_begin()')
    expect(engine.slice(from, engine.indexOf('pit_wires=pit_station.wires', from))).toContain('doors:{ read:()=>1+bay_order, set:v=>{ bay_order=v-1; } }')
  })

  it('call the braking parachutes out by their handle, and let them go by it or by their key', () => {
    const { game, held, done } = desk(), wires = wired(game, () => null)
    const thrown = (at: number, act: () => void) => {
      held.parachute_handle = at
      done.length = 0
      act()
      return done.length
    }
    expect([0, 1, 2].map((at) => { held.parachute_handle = at; return wires.parachute_handle.read!() })).toEqual([1, 0, 0]) // stowed, called for, gone
    expect([0, 1, 2].map((at) => thrown(at, () => wires.parachute_handle.set!(0)))).toEqual([1, 0, 0])
    expect([0, 1, 2].map((at) => thrown(at, () => wires.parachute_handle.set!(1)))).toEqual([0, 1, 0])
    expect([0, 1, 2].map((at) => thrown(at, () => wires.parachute_release.press!()))).toEqual([0, 1, 0])
    if (points) expect((points.joints.parachute_handle as { positions?: number }).positions).toBe(2)
  })

  it('park on the brake handle, throw the canopy off its guarded switch, and test the lamps by a push', () => {
    const { game, held, done } = desk(), wires = wired(game, () => null)
    expect(wires.brake_parking.read!()).toBe(1)
    wires.brake_parking.set!(0)
    expect(wires.brake_parking.read!()).toBe(0)
    wires.brake_parking.set!(1)
    expect(held.brake_handle).toBe(0)
    done.length = 0
    wires.canopy_jettison.set!(0)
    wires.canopy_jettison.set!(1)
    wires.lights_test.press!()
    wires.seat_height.set!(2)
    wires.seat_height.set!(1)
    expect(done).toEqual(['canopy_jettison pulled', 'lights_test 0', 'seat_height by 1'])
  })

  it('move the seat, and the eye with it, by its switch', () => {
    const { game, held, done } = desk({ seat_bucket: 0.4 }), wires = wired(game, () => null)
    expect([wires.seat_bucket.read!(), wires.seat_height.read!()]).toEqual([0.4, 1])
    held.seat_height = -1 // the motor runs it down
    expect(wires.seat_height.read!()).toBe(0)
    wires.seat_height.act!(1)
    expect(done).toEqual(['seat_height by 1'])
    if (!points) return
    const { keys, drive, flown, parent } = points.joints.seat_bucket as { keys?: number[][]; drive?: string; flown?: boolean; parent?: string } // what the engine's seat_rise reads
    expect({ drive, flown, parent }).toEqual({ drive: 'cockpit.seat_bucket', flown: true, parent: 'fixed' })
    expect(keys!.map(([at]) => at)).toEqual([-1, 1])
    expect(keys![1][1]).toBeGreaterThan(0.02)
    expect(keys![0][1]).toBe(-keys![1][1])
    for (const name of ['seat_ejection', 'seat_safety']) expect((points.joints[name] as { parent?: string }).parent, name).toBe('seat_bucket')
    expect(points.cockpit.legends!.filter(({ text }) => ['SAFE', 'ARMED'].includes(text)).filter(({ joint }) => joint === 'seat_bucket').length).toBe(2)
  })

  it('leave a mode for navigation by its own button, and do nothing there already', () => {
    let flight: Flight | null = null
    const { game, done } = desk(), wires = wired(game, () => flight)
    wires.mode_navigation.press!()
    for (const mode of ['navigation', 'ground', 'missile', 'gun'] as const) {
      flight = flying({ mode })
      wires.mode_navigation.press!()
    }
    expect(done).toEqual(['act mode.ground', 'act mode.air', 'act mode.air'])
  })

  it('take the autopilot up and let it go', () => {
    const { game, done } = desk(), station = start(game, points ?? ({ joints: {}, cockpit: {} } as unknown as Points)), flight = flying()
    station.step!(flight, 0.02)
    station.wires.upfront_autopilot.press!()
    flight.autopilot.on = true
    station.wires.upfront_autopilot.press!()
    expect(done).toEqual(['hold attitude', 'hold'])
  })
})

describe('the J-20’s legends', () => {
  it('are in characters the panels’ face has, in either language', () => {
    if (!points) return
    for (const language of ['chinese', 'english'] as const) {
      const words = lettered(points.cockpit.legends, language).filter((legend) => !legend.strokes) // a mark brings its own lines
      expect(words.length).toBeGreaterThan(200)
      for (const { text } of words) expect(span(text), text).toBeGreaterThan(0)
    }
  })
})

describe('the J-20’s lamps', () => {
  const ALL = ['auxiliary_ready', 'display_fault', 'display_ready', 'extinguisher', 'fire_left', 'fire_right', 'gear_left', 'gear_nose', 'gear_right', 'gear_warning', 'master_caution', 'threat_power', 'warning_bay', 'warning_missile', 'warning_probe', 'warning_terrain']
  const on = (more: Partial<Flight> = {}, wires?: Record<string, Wire>) => [...lit(flying(more), ALL, wires)]

  it('are those the model has', () => {
    if (points) expect(Object.keys(points.cockpit.lamps!).sort()).toEqual(ALL)
  })

  it('are all dark without power and all lit by the test', () => {
    expect(on({ power: { battery: false, main: false } })).toEqual([])
    expect(on({ lights: { ...blank().lights, test: true } })).toEqual(ALL)
  })

  it('show the legs down, moving, and one that will not lock', () => {
    const legs = (more: Partial<Flight>) => on(more).filter((name) => name.startsWith('gear'))
    expect(legs({ gear: 0 })).toEqual([])
    expect(legs({ gear: 0.5 })).toEqual(['gear_warning'])
    expect(legs({ gear: 1 })).toEqual(['gear_left', 'gear_nose', 'gear_right'])
    expect(legs({ gear: 1, cautions: [{ name: 'gear_left', level: 'caution' }] })).toEqual(['gear_nose', 'gear_right', 'gear_warning'])
  })

  it('show a bay or the probe open, and a missile coming', () => {
    expect(on({ drive: (name) => (name === 'bay.left.door' ? 0.4 : 0) })).toContain('warning_bay')
    expect(on({ drive: (name) => (name === 'probe' ? 1 : 0) })).toContain('warning_probe')
    expect(on({ alarm: 'missile' })).toContain('warning_missile')
    expect(on()).toEqual(['display_ready', 'threat_power'])
  })

  it('have the extinguisher ready once an engine is cut off', () => {
    expect(on({}, { fire_right: { read: () => 1 } })).toContain('extinguisher')
  })
})

// IDLE are the controls that only move: the game has nothing they could work.
const IDLE = [
  'cipher_mode', 'countermeasure_jettison', 'defog', 'display_centre_contrast', 'display_centre_gain', 'display_centre_symbology', 'environment_mode',
  'environment_temperature_cabin', 'flight_gain', 'flight_test', 'fuel_feed', 'ice_canopy', 'ice_pitot', 'lights_refuel', 'nosewheel', 'oxygen_concentrator', 'oxygen_flow',
  'page_checklist', 'page_datalink', 'page_optical', 'page_recorder', 'pedal_adjust_knob', 'static_source', 'stick_event', 'suit_valve_test',
  'throttle_communication_longitudinal', 'throttle_friction', 'volume_intercom', 'windshield',
]

describe('the J-20’s displays, head-up display and helmet', () => {
  const made = () => start(desk().game, points ?? ({ joints: {}, cockpit: {} } as unknown as Points))

  it('draw on the four glasses the model carries, and on no other', () => {
    if (!points) return
    const glasses = (points.cockpit as unknown as { screens: Record<string, number[][]> }).screens
    expect(made().faces.map((face) => face.glass).sort()).toEqual(Object.keys(glasses).sort())
  })

  it('give each glass dots in its own proportion, so a letter is square on it', () => {
    if (!points) return
    const glasses = (points.cockpit as unknown as { screens: Record<string, number[][]> }).screens
    const apart = (a: number[], b: number[]) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2])
    for (const face of made().faces) {
      const corners = glasses[face.glass]
      const shape = apart(corners[0], corners[1]) / apart(corners[0], corners[3])
      expect(face.width / face.height, face.glass).toBeCloseTo(shape, 2)
    }
  })

  it('carry both a head-up display and a helmet, this jet having the two', () => {
    const station = made()
    expect(station.symbols).toBeTruthy()
    expect(station.visor).toBeTruthy()
  })

  it('darken every display without power, and keep only the standby one on the battery', () => {
    const station = made()
    const bright = (more: Partial<Flight>) => station.faces.map((face) => [face.glass, face.bright!(flying(more))] as const)
    for (const [glass, level] of bright({ power: { battery: false, main: false } })) expect(level, glass).toBe(0)
    const standing = new Map(bright({ power: { battery: true, main: false } }))
    expect(standing.get('standby_flight')).toBeGreaterThan(0)
    expect(standing.get('display_wide')).toBe(0)
    expect(standing.get('display_centre')).toBe(0)
  })

  it('blank the visor through the combiner, and with the helmet itself called out', () => {
    const station = made()
    const ahead = { forward: { x: 0, y: 0, z: -1 }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: 1, z: 0 } }
    const aside = { forward: { x: 1, y: 0, z: 0 }, right: { x: 0, y: 0, z: 1 }, up: { x: 0, y: 1, z: 0 } }
    const down = { forward: { x: 0, y: -Math.sin(0.314), z: -Math.cos(0.314) }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: Math.cos(0.314), z: -Math.sin(0.314) } }
    expect(station.visor!.bright!(flying({ body: ahead, head: ahead }))).toBe(0) // the combiner writes it instead
    expect(station.visor!.bright!(flying({ body: ahead, head: down }))).toBe(0) // 18 degrees down, as the view rests: over the panel
    expect(station.visor!.bright!(flying({ body: ahead, head: aside }))).toBe(1)
    expect(station.visor!.bright!(flying({ body: ahead, head: aside, cautions: [{ name: 'helmet', level: 'caution' }] }))).toBe(0)
  })

  it('are told of no gun, which this jet has not, where the game falls back to one with nothing loaded', () => {
    const mode = engine.match(/f\.mode=(master===[^;]+);/)![1], given = engine.match(/if\((master==="gun"[^{]*)\)\{ const boxed=hud_target\(\)/)![1]
    const told = (master: string, kind: string) => [new Function('master', 'own', `return ${mode}`)(master, airframe(kind)), !!new Function('master', 'airframe', 'kind', `return ${given}`)(master, airframe, kind)]
    expect([told('gun', 'j20'), told('gun', 'fa18c')]).toEqual([['missile', false], ['gun', true]])
    expect([told('9m', 'j20'), told('nav', 'j20'), told('ag', 'fa18c')]).toEqual([['missile', false], ['navigation', false], ['ground', false]])
  })

  it('puts a page on the window its switch names, by the keys either side of the wide display', () => {
    const view = screens.fresh(), { wires } = start(desk().game, points ?? ({ joints: {}, cockpit: {} } as unknown as Points), view)
    const shown = (name: string) => { wires[name].press!(); return view.windows }
    expect(wires.display_select.read!()).toBe(1)
    expect(shown('page_engine')).toEqual(['situation', 'engine', 'radar'])
    wires.display_select.set!(2)
    expect(shown('page_stores')).toEqual(['situation', 'engine', 'stores'])
    wires.display_select.set!(0)
    expect(shown('page_fuel')).toEqual(['fuel', 'engine', 'stores'])
    expect(shown('page_stores')).toEqual(['stores', 'engine', 'fuel']) // the two change places
    expect(['page_radar', 'page_electronic', 'page_system', 'page_situation', 'page_map'].map((name) => shown(name)[0])).toEqual(['radar', 'defence', 'system', 'situation', 'situation'])
    expect([view.north, shown('page_situation')[0], view.north]).toEqual([true, 'situation', false]) // the map stands north up
  })

  it('dims every display for the night, and darkens the head-up display and the helmet by their own switches', () => {
    const station = made(), flight = flying(), levels = () => station.faces.map((face) => face.bright!(flight)), day = levels()
    station.wires.display_night.set!(1)
    levels().forEach((level, k) => expect(level, station.faces[k].glass).toBeCloseTo(day[k] * 0.4))
    expect(Math.min(...day)).toBeGreaterThan(0)

    const strokes = () => {
      let count = 0
      station.symbols!.draw(new Proxy({} as Pen, { get: () => () => { count++ } }), flight, 1)
      return count
    }
    expect(strokes()).toBeGreaterThan(0)
    station.wires.symbology_mode.set!(0)
    expect(strokes()).toBe(0)

    const ahead = { forward: { x: 0, y: 0, z: -1 }, right: { x: 1, y: 0, z: 0 }, up: { x: 0, y: 1, z: 0 } }
    const aside = flying({ body: ahead, head: { forward: { x: 1, y: 0, z: 0 }, right: { x: 0, y: 0, z: 1 }, up: { x: 0, y: 1, z: 0 } } })
    expect(station.visor!.bright!(aside)).toBe(1)
    station.wires.helmet_power.set!(0)
    expect(station.visor!.bright!(aside)).toBe(0)
  })

  it('takes up a close fight by one key: the heat-seekers where it has them, and the radar onto whoever is ahead', () => {
    const { game, done } = desk(), station = start(game, points ?? ({ joints: {}, cockpit: {} } as unknown as Points))
    const pressed = (more: Partial<Flight>) => {
      done.length = 0
      station.step!(flying(more), 0.02)
      station.wires.mode_dogfight.press!()
      return [...done]
    }
    const aboard = (name: string, count: number) => [{ name, count }] as unknown as Flight['loads']
    expect(pressed({ mode: 'navigation', loads: aboard('pl10', 2) })).toEqual(['select pl10', 'act acquire'])
    expect(pressed({ mode: 'navigation', loads: aboard('pl15', 4) })).toEqual(['act mode.air', 'act acquire'])
    expect(pressed({ mode: 'missile', loads: aboard('pl10', 0) })).toEqual(['act acquire'])
  })

  it('leaves no control of the model without a use but those the game has nothing for', () => {
    if (!points) return
    const wires = start(desk().game, points).wires, idle = Object.keys(points.cockpit.grips!).filter((name) => !wires[name] && !name.endsWith('_guard'))
    expect(idle.sort()).toEqual(IDLE)
  })

  it('works its twenty keys and its six up-front keys through the game', () => {
    const { game, done } = desk()
    const station = start(game, points ?? ({ joints: {}, cockpit: {} } as unknown as Points))
    station.step!(flying(), 0.02)
    for (let number = 1; number <= 20; number++) expect(station.wires[`display_centre_button_${number}`], `key ${number}`).toBeTruthy()
    for (let number = 1; number <= 6; number++) expect(station.wires[`upfront_option_${number}`], `option ${number}`).toBeTruthy()
    station.wires.display_centre_button_15.press!() // the jammer
    expect(done).toContain('jammer_mode 4')
    done.length = 0
    station.wires.display_centre_button_10.press!() // the load since it was cleared
    expect(station.wires.upfront_key_enter).toBeTruthy()
  })
})
