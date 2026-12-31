// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import ts from 'typescript'
import { describe, expect, it } from 'vitest'
import * as armament from './armament'
import * as cockpit from './cockpit'
import { Cover, Shroud } from './cover'

// The AOA indexer's flash rule (NATOPS 2.12.10): the symbols flash with the
// hook up and the hook bypass switch in CARRIER, hold steady in FIELD, and the
// solenoid lets FIELD go the moment the hook is lowered. engine.ts cannot be
// imported (WebGL at module scope), so the indexer lines that end update_gauges
// are read as text and stepped against stand-ins, as the voice test does.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
// the detailed cockpit's points file: each control's joint and grip, the lamps, the displays' glass and the dials
const points = JSON.parse(readFileSync(fileURLToPath(new URL('../assets/fa18c-cockpit.json', import.meta.url)), 'utf8')) as cockpit.Points & {
  cockpit: { screens: Record<string, number[][]>; dials: Record<string, { centre: number[]; radius: number }> }
}
// The match ends on the line that also closes update_gauges, so its last brace
// is dropped to leave just the indexer's lines.
const block = (/\n\tconst glow=buses\.ac&&knob_level\("indexer"\)[\s\S]*?\n\tapproach_lights\(testing\?null:bands\); \}\n/.exec(source)?.[0] ?? '').replace(/ \}\n$/, '\n')

// alpha in degrees; extension the gear's, 1 down and locked; knob the HUD panel's AOA indexer knob;
// testing the lights test (lamps_testing)
interface Moment { hook?: number; bypass?: 'carrier' | 'field'; time?: number; essential?: boolean; ac?: boolean; alpha?: number; extension?: number; grounded?: boolean; knob?: number; testing?: boolean }
// lit: the three cockpit lamps the lines drive, SLOW, the donut and FAST; bands: what they hand the approach lights
interface Result { lit: boolean[]; bypass: string; bands: { slow: boolean; donut: boolean; fast: boolean } | null; lamps: string[] }
// Steps the lines once per moment, by default on speed with the gear down and
// flying, the hook down, and returns the lamps, where the switch ended up and
// the bands the approach lights were given.
function indexer(moments: Moment[], at = 8.1): Result[] {
  if (!block) throw new Error('indexer lines not found in engine.ts')
  const run = new Function('moments', 'at', `const D2R=Math.PI/180, STATE={alpha:0, extension:1}, INDEXER_TEST="", ownship={hook:1,grounded:false}, onspeed=()=>at;
    let glance=0, hook_bypass="carrier", buses={}, knob=1, lamps_testing=false, given, pit_lamps={};
    const knob_level=(k)=>k==="indexer"?knob:NaN, approach_lights=(b)=>{ given=b; };
    return moments.map((m)=>{ const out=[(m.alpha??8.1)*D2R, m.extension??1]; pit_lamps={}; given=undefined;
      ownship.hook=m.hook??1; ownship.grounded=!!m.grounded; hook_bypass=m.bypass??"carrier"; glance=m.time??0;
      buses={ essential:m.essential??true, ac:m.ac??true }; knob=m.knob??1; lamps_testing=!!m.testing;
      ${block}
      return { lit:[pit_lamps.indexer_slow, pit_lamps.indexer_centre, pit_lamps.indexer_fast], bypass:hook_bypass, bands:given, lamps:Object.keys(pit_lamps) }; });`)
  return run(moments, at) as Result[]
}
const on = (t: number) => Math.floor(t * 3) % 2 === 1 // the flash's lit half
const dark = (t: number) => Math.floor(t * 3) % 2 === 0
// the donut, which the flash tests watch
const donut = (m: Moment) => indexer([m])[0].lit[1]

// The lights test lights all three symbols whatever the jet is doing (NATOPS
// 2.6.2.11): the lines run with the gear up on deck.
function testing(on: boolean): boolean[] {
  return indexer([{ testing: on, grounded: true, extension: 0 }])[0].lit
}

describe('the AOA indexer under the lights test', () => {
  it('lights all three symbols while the test is on, and none on deck with the gear up otherwise', () => {
    expect(testing(true)).toEqual([true, true, true])
    expect(testing(false)).toEqual([false, false, false])
  })
})

// The indexer on the detailed cockpit (#308): its three symbols are lamps of the
// cockpit's points file, which pit_new_light shows from pit_lamps by name.
describe('the AOA indexer on the cockpit', () => {
  it('lights its symbols on the cockpit\'s own lamps, the green SLOW chevron over the amber donut over the red FAST chevron', () => {
    const lamps = points.cockpit.lamps!, names = ['indexer_slow', 'indexer_centre', 'indexer_fast']
    expect(indexer([{ alpha: 12 }])[0].lamps).toEqual(names) // the names the lines drive, and no others
    expect(names.map((n) => lamps[n]?.colour)).toEqual(['green', 'amber', 'red'])
    expect(names.map((n) => lamps[n].joint)).toEqual(['fixed', 'fixed', 'fixed'])
    expect(lamps.indexer_slow.at[1]).toBeGreaterThan(lamps.indexer_centre.at[1])
    expect(lamps.indexer_centre.at[1]).toBeGreaterThan(lamps.indexer_fast.at[1])
  })

  it('stays dark without ac power, and with its knob at OFF', () => {
    expect(indexer([{ alpha: 9 }])[0].lit).toEqual([true, true, false])
    expect(indexer([{ alpha: 9, ac: false }])[0].lit).toEqual([false, false, false])
    expect(indexer([{ alpha: 9, knob: 0 }])[0].lit).toEqual([false, false, false])
    expect(indexer([{ alpha: 9, knob: 0, testing: true }])[0].lit).toEqual([false, false, false]) // the test lights it only where it can light
  })
})

describe('the AOA indexer flash', () => {
  it('flashes with the hook up in CARRIER', () => {
    const t1 = [0.1, 0.4].find(on) as number, t0 = [0.1, 0.4].find(dark) as number
    expect(donut({ hook: 0, bypass: 'carrier', time: t1 })).toBe(true)
    expect(donut({ hook: 0, bypass: 'carrier', time: t0 })).toBe(false)
  })

  it('holds steady with the hook up in FIELD, and with the hook down', () => {
    const t0 = [0.1, 0.4].find(dark) as number
    expect(donut({ hook: 0, bypass: 'field', time: t0 })).toBe(true)
    expect(donut({ hook: 1, bypass: 'carrier', time: t0 })).toBe(true)
  })

  it('drops FIELD back to CARRIER when the aircraft\'s power is removed (2.12.10, #116)', () => {
    const [dead] = indexer([{ hook: 0, bypass: 'field', time: 0.1, essential: false }])
    expect(dead.bypass).toBe('carrier')
  })

  it('drops FIELD back to CARRIER when the hook comes down', () => {
    const [up, down] = indexer([{ hook: 0, bypass: 'field', time: 0.1 }, { hook: 1, bypass: 'field', time: 0.2 }])
    expect(up.bypass).toBe('field')
    expect(down.bypass).toBe('carrier')
  })
})

// NATOPS figure 2-19 (aircraft 161520 and up): five indications, each a set
// of symbols fully lit or dark - SLOW 9.3-90° top chevron, SLIGHTLY SLOW
// 8.8-9.3° chevron and donut, ON SPEED 7.4-8.8° donut, SLIGHTLY FAST 6.9-7.4°
// donut and bottom chevron, FAST 0-6.9° bottom chevron.
const lit = (alpha: number) => indexer([{ alpha }])[0].lit.map(Number)

describe('the AOA indexer bands', () => {
  it('shows the five indications of figure 2-19, each lamp fully lit or dark', () => {
    expect(lit(12)).toEqual([1, 0, 0]) // SLOW
    expect(lit(9)).toEqual([1, 1, 0]) // SLIGHTLY SLOW
    expect(lit(8.1)).toEqual([0, 1, 0]) // ON SPEED
    expect(lit(7.5)).toEqual([0, 1, 0])
    expect(lit(8.7)).toEqual([0, 1, 0])
    expect(lit(7.1)).toEqual([0, 1, 1]) // SLIGHTLY FAST
    expect(lit(5)).toEqual([0, 0, 1]) // FAST
  })

  it('changes indication at the figure\'s band edges', () => {
    expect(lit(9.29)).toEqual([1, 1, 0])
    expect(lit(9.3)).toEqual([1, 0, 0])
    expect(lit(8.79)).toEqual([0, 1, 0])
    expect(lit(8.8)).toEqual([1, 1, 0])
    expect(lit(7.39)).toEqual([0, 1, 1])
    expect(lit(7.4)).toEqual([0, 1, 0])
    expect(lit(6.89)).toEqual([0, 0, 1])
    expect(lit(6.9)).toEqual([0, 1, 1])
  })
})

// The nose strut's approach lights (NATOPS 2.6.1.6): the indexer's lines hand
// their bands to approach_lights, which lights the strut's green, amber and red
// lenses from them, dimmed with the warning lights, dark without ac power or
// bands. Both read from engine.ts as text.
const approach = /\nfunction approach_lights\(bands\)\{[\s\S]*?emissiveIntensity=[^\n]*\n/.exec(source)?.[0] ?? ''
// the bands with the indexer's knob at OFF, which the approach lights do not follow
function bands(alpha: number, flying = true, extension = 1): { slow: boolean; donut: boolean; fast: boolean } | null {
  return indexer([{ alpha, grounded: !flying, extension, knob: 0 }])[0].bands
}
function lenses(given: unknown, ac: boolean, warn: number): number[] {
  if (!approach) throw new Error('approach_lights not found in engine.ts')
  const lamps = { green: { emissiveIntensity: 9 }, amber: { emissiveIntensity: 9 }, red: { emissiveIntensity: 9 } }
  new Function('given', 'ownship', 'buses', 'lighting', `${approach} approach_lights(given);`)(given, { group: { userData: { gearLamps: lamps } } }, { ac }, { warn })
  return [lamps.green.emissiveIntensity, lamps.amber.emissiveIntensity, lamps.red.emissiveIntensity]
}

describe('the approach lights on the nose strut', () => {
  it('stand about the on-speed angle of the jet that wears them', () => {
    const seen = (alpha: number) => { const b = indexer([{ alpha }], 12.3)[0].bands!; return [b.slow, b.donut, b.fast] }
    expect([14, 13.2, 12.3, 11.5, 10].map(seen)).toEqual([[true, false, false], [true, true, false], [false, true, false], [false, true, true], [false, false, true]])
    expect(source).toMatch(/\nfunction onspeed\(\)\{ return airframe\(own_aircraft\(\)\)\.approach\?\.alpha\?\?ONSPEED; \}/)
  })

  it('take the indexer\'s bands whatever its knob, green for slow, amber on speed and red for fast', () => {
    expect(lenses(bands(12), true, 1)).toEqual([3, 0, 0])
    expect(lenses(bands(9), true, 1)).toEqual([3, 3, 0])
    expect(lenses(bands(8.1), true, 1)).toEqual([0, 3, 0])
    expect(lenses(bands(7.1), true, 1)).toEqual([0, 3, 3])
    expect(lenses(bands(5), true, 1)).toEqual([0, 0, 3])
  })

  it('stay dark on the ground, with the gear not down and locked, without ac power and with no bands', () => {
    expect(lenses(bands(8.1, false), true, 1)).toEqual([0, 0, 0])
    expect(lenses(bands(8.1, true, 0.5), true, 1)).toEqual([0, 0, 0])
    expect(lenses(bands(8.1), false, 1)).toEqual([0, 0, 0])
    expect(lenses(null, true, 1)).toEqual([0, 0, 0])
  })

  it('dim with the warning and caution lights', () => {
    expect(lenses(bands(8.1), true, 0.2)).toEqual([0, 0.6000000000000001, 0])
  })

  it('are left out of the formation strips\' glow and lit as lamps of their own', () => {
    expect(source).toMatch(/const lamps=\{\}; e\.traverse\(o=>\{ const kind=o\.name==="lamp_gear_nose"\?"landing":\/\^lamp_approach_\(green\|amber\|red\)\$\//)
    expect(source).toMatch(/if\(!pool\|\|Object\.values\(lamps\)\.includes\(mm\)\) return;/)
    expect(source).toMatch(/const lens=ownship\.group\.userData\.gearLamps\?\.landing; if\(lens\) lens\.emissiveIntensity=land\?3:0;/)
  })
})

// The cockpit's controls tied to the game (#308): pit_wiring() gives each joint of
// the points file the game has a state or an action for its wire, read every
// frame to fly the control (pit_new_wire) and set, pressed, pulled or acted on by
// a click (pit_new_click) or the wheel (pit_new_wheel). They are lifted together,
// from PitWire to pit_new_wheel, their types stripped, and run against a scope
// that hands every name they reach a stand-in, cockpit.ts stepping the controls.
// a stand-in that answers every property and every call with itself
const loose: unknown = new Proxy(function () {}, { get: (_t, k) => (k === Symbol.toPrimitive ? () => 0 : loose), apply: () => loose })
interface Wire { read?: () => number; set?: (v: number) => void; press?: () => void; pull?: () => void; act?: (d: number) => void }
type Fitted = ReturnType<typeof fitted>
type Ring = ReturnType<typeof ring>
interface Answer { ring: string; turn: string; pull: string | null }
interface Wiring { wires: Record<string, Wire>; click: (f: Fitted, r: Ring, d: number) => boolean; wheel: (f: Fitted, r: Ring, n: number) => boolean; wire: (f: Fitted, values: Record<string, number>) => Record<string, number>; answering: (f: Fitted) => Map<string, Answer>; pick: (f: Fitted, x: number, y: number) => Ring | null; reach: (f: Fitted, x: number, y: number) => Ring | null }
// the wiring's slice of engine.ts, transpiled once for the file: every click builds its own scope over it
let wiring: string | undefined
function pit(scope: Record<string, unknown>): Wiring {
  if (wiring === undefined) {
    const start = source.indexOf('\ntype PitWire=')
    const end = source.indexOf('\nif(DEV_MODE) (dev_global as any).dev_pitclick=', start)
    expect(start, 'PitWire in engine.ts').toBeGreaterThan(0)
    expect(end, 'pit_new_wheel ends in engine.ts').toBeGreaterThan(start)
    wiring = ts.transpileModule(source.slice(start, end), { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText
  }
  const text = wiring
  const given = { pit_step: cockpit.step, pit_turn: cockpit.turn, pit_work: cockpit.press, pit_let: cockpit.release, pit_roll: cockpit.wheel, setTimeout: (f: () => void) => f(), pointer: { worked: null } }   // a click's spring lets go at once
  for (const [k, v] of Object.entries(given)) if (!(k in scope)) scope[k] = v
  const world = new Proxy(scope as Record<string | symbol, unknown>, {
    has: (t, k) => k in t || !(k in globalThis),   // every free name the functions reach is the scope's
    get: (t, k) => (k in t ? t[k] : k === Symbol.unscopables ? undefined : loose),   // with() asks for unscopables first: none
    set: (t, k, v) => { t[k] = v; return true },
  })
  return new Function('world', `with(world){ ${text}\n return { wires:pit_wiring(), click:pit_new_click, wheel:pit_new_wheel, wire:pit_new_wire, answering:pit_answering, pick:pit_pick, reach:pit_reach }; }`)(world) as Wiring
}
// a fitted cockpit with no meshes: the points file's joints, each drive at its rest, and the senses given
function fitted(values: Record<string, number> = {}, sense: Record<string, number> = {}) {
  const rests: Record<string, number> = {}
  for (const c of Object.values(points.joints)) if (c.drive) rests[c.drive] = c.rest ?? rests[c.drive] ?? 0
  return { root: new THREE.Object3D(), points, posed: [], nodes: new Map(), meshes: [], around: new Set(points.cockpit.around ?? []), legends: new Map(), lamps: new Map(), lit: new Map(), values: { ...rests, ...values }, rests, held: null as string | null, sense }
}
// the ring a click finds on a control
const ring = (name: string) => ({ name, x: 0, y: 0, radius: 1, depth: 1, world: new THREE.Vector3() })
// clicks one control through its wire, d +1 the right button, -1 the left, 0 the middle
const click = (scope: Record<string, unknown>, name: string, d: number, f = fitted()) => pit(scope).click(f, ring(name), d)

describe('the hook bypass wiring', () => {
  it('has a key, a settings label and a wire that reads and throws the cockpit\'s switch, FIELD then CARRIER', () => {
    const keys = readFileSync(fileURLToPath(new URL('./keys.ts', import.meta.url)), 'utf8')
    expect(keys).toMatch(/'hook\.bypass': 'Shift\+KeyH'/)
    const settings = readFileSync(fileURLToPath(new URL('../components/SettingsDialog.tsx', import.meta.url)), 'utf8')
    expect(settings.match(/id: 'hook\.bypass',\s*label: msg`Hook bypass`,\s*group: 'landing'/g)?.length).toBe(1) // one row, which both tabs draw
    expect(/const BUTTONS = new Set\(\[[^\]]*'hook\.bypass',/.test(settings)).toBe(true)
    expect(source).toMatch(/if\(ch===key_of\("hook\.bypass"\)\) pit_press\("hook\.bypass",0\);/)
    expect(source).toMatch(/case "hook\.bypass": hook_bypass=hook_bypass==="field"\?"carrier":"field"; break;/)
    const scope: Record<string, unknown> = { hook_bypass: 'carrier' }, w = pit(scope).wires.hook_bypass
    expect([w.read!(), (scope.hook_bypass = 'field', w.read!())]).toEqual([1, 0])
    expect(points.joints.hook_bypass.positions).toBe(2)
    for (const [from, d, to] of [['carrier', 1, 'field'], ['field', -1, 'carrier'], ['carrier', -1, 'field']]) {
      scope.hook_bypass = from
      expect(click(scope, 'hook_bypass', d as number), `${from} ${d}`).toBe(true)
      expect(scope.hook_bypass, `${from} ${d}`).toBe(to)
    }
  })
})

// The cockpit's switches show the game's state (#18, #308): each control's wire
// reads its position from what the game holds, every frame, so a key, a replay or
// a spawn moves it as a click does. The detailed cockpit is the player's alone.
interface Panel { position: number; formation: number; strobe: string; landing: boolean }
// The exterior lights panel's state and the STROBE switch's positions, aft to forward, as engine.ts declares them.
const strobe = JSON.parse(/\nconst STROBE=(\[[^\n]*\]);/.exec(source)?.[1] ?? 'null') as string[] | null
const panel = new Function(`return ${/\nconst exterior=(\{[^\n]*\});/.exec(source)?.[1] ?? 'null'};`)() as Panel | null
// what a control's wire reads with the game's state as given
const read = (name: string, scope: Record<string, unknown>) => pit(scope).wires[name].read!()

describe('the state-driven switches', () => {
  it('bind a wire that reads its state to each switch, and the parking brake to both of its joints', () => {
    const wires = pit({}).wires
    for (const name of ['canopy_switch', 'wing_fold', 'wing_fold_pull', 'brake_handle', 'brake_handle_twist', 'fuel_probe', 'altitude_source', 'symbology_reject', 'lights_landing', 'lights_strobe',
      'lights_formation', 'lights_position', 'fuel_dump', 'sensor_radar', 'sensor_infrared', 'sensor_laser', 'sensor_tracker', 'launch_bar_switch', 'flap', 'hook_bypass', 'hook_handle', 'gear_handle', 'lights_test']) {
      expect(points.joints[name]?.drive, name).toBe(`cockpit.${name}`)
      expect(typeof wires[name]?.read, name).toBe('function')
      expect(typeof (wires[name].set ?? wires[name].act), name).toBe('function') // and a click moves the game, not the switch alone
    }
  })

  it('read the canopy, fold, launch bar and probe switches from their state', () => {
    // the canopy switch, OPEN, HOLD and CLOSE: OPEN while the canopy rises, CLOSE while it lowers, and HOLD
    // once it stops either way, both springing back (NATOPS 2.15.1.1.1)
    const canopy = (ownship: object, cranked = false) => read('canopy_switch', { ownship, cranked })
    expect(canopy({ canopyTarget: 1, canopy: 0.3 })).toBe(0)
    expect(canopy({ canopyTarget: 1, canopy: 1 })).toBe(1)
    expect(canopy({ canopyTarget: 0, canopy: 0.3 })).toBe(2)
    expect(canopy({ canopyTarget: 0, canopy: 0 })).toBe(1)
    expect(canopy({})).toBe(1)
    expect(canopy({ canopyTarget: 1, canopy: 0.3 }, true)).toBe(1) // the hand crank moves the canopy and leaves the switch at HOLD (#113)
    // the fold handle turns SPREAD, HOLD, FOLD; LOCK is SPREAD pushed in (wing_fold_pull)
    expect(['fold', 'hold', 'spread', 'lock'].map((fold_handle) => read('wing_fold', { fold_handle }))).toEqual([2, 1, 0, 0])
    expect(['fold', 'hold', 'spread', 'lock'].map((fold_handle) => read('wing_fold_pull', { fold_handle }))).toEqual([1, 1, 1, 0])
    expect(read('launch_bar_switch', { bar_switch: 'extend', ownship: { barTarget: 0 } })).toBe(1) // the lever is its switch (#127)...
    expect(read('launch_bar_switch', { bar_switch: 'retract', ownship: { barTarget: 1 } })).toBe(0) // ...not where its bar happens to be
    // the PROBE switch runs EXTEND, RETRACT, EMERG EXTD (FO-5)
    expect(read('fuel_probe', { ownship: { probeTarget: 1 } })).toBe(0)
    expect(read('fuel_probe', { ownship: { probeTarget: 0 } })).toBe(1)
  })

  it('read the exterior lights panel, each control from its own setting, apart from the master switch', () => {
    const own = (exterior: Partial<Panel>, lights = false) => ({ exterior: { ...panel, ...exterior }, ownship: { lights } })
    expect(read('lights_landing', own({ landing: true }))).toBe(0) // ON, OFF
    expect(read('lights_landing', own({ landing: false }))).toBe(1)
    // STROBE: BRT, OFF in the middle, DIM (2.6.1.4)
    expect(['bright', 'off', 'dim'].map((strobe) => read('lights_strobe', own({ strobe })))).toEqual([0, 1, 2])
    expect(read('lights_formation', own({ formation: 0.75 }))).toBe(0.75)
    expect(read('lights_position', own({ position: 0.25 }))).toBe(0.25)
    // the master switch on the throttle moves none of the panel's controls
    expect(read('lights_landing', own({ landing: false }, true))).toBe(1)
    expect([read('throttle_lights', own({}, true)), read('throttle_lights', own({}, false))]).toEqual([1, 0])
  })

  it('read the brake handle, the altitude switch and the DUMP switch from their state', () => {
    const handle = (parking: boolean, pulled: boolean) => [read('brake_handle', { parking, pulled }), read('brake_handle_twist', { parking, pulled })]
    expect([handle(false, false), handle(false, true), handle(true, false)]).toEqual([[0, 0], [1, 0], [1, 1]]) // NORM, EMERG out, PARK out and turned
    expect([read('altitude_source', { alt_radar: true }), read('altitude_source', { alt_radar: false })]).toEqual([1, 0]) // BARO, RDR
    expect([read('fuel_dump', { fuel_dump: true }), read('fuel_dump', { fuel_dump: false })]).toEqual([0, 1]) // ON, OFF
  })

  it('set the REJ switch to NORM, REJ 1 and REJ 2 from the declutter level', () => {
    expect([0, 1, 2].map((declutter) => read('symbology_reject', { declutter }))).toEqual([0, 1, 2])
  })

  it('set the RADAR knob to STBY under radar silence and OPR otherwise', () => {
    expect(read('sensor_radar', { RADAR: { sil: true } })).toBe(1) // OFF, STBY, OPR, EMERG
    expect(read('sensor_radar', { RADAR: { sil: false } })).toBe(2)
    const RADAR = { sil: false }, w = pit({ RADAR }).wires.sensor_radar
    expect([0, 1, 2, 3].map((v) => (w.set!(v), RADAR.sil))).toEqual([true, true, false, false]) // silent at STBY, and at OFF, which the game does not model
  })

  // The sensor panel's air-to-ground switches (FO-5): FLIR ON, STBY, OFF; LTD/R
  // ARM, SAFE; LST/NFLR ON, OFF. Held by the game, for the targeting pod to read.
  it('hold the FLIR, LTD/R and LST/NFLR switches, and leave them OFF, SAFE and OFF at each new flight', () => {
    const names = ['sensor_infrared', 'sensor_laser', 'sensor_tracker']
    const sensors = { infrared: 'standby', laser: 'arm', tracker: 'on' }
    expect(names.map((name) => read(name, { sensors }))).toEqual([1, 0, 0])
    const w = pit({ sensors }).wires
    w.sensor_infrared.set!(0); w.sensor_laser.set!(1); w.sensor_tracker.set!(1)
    expect(sensors).toEqual({ infrared: 'on', laser: 'safe', tracker: 'off' })
    const scope = { sensors: { infrared: 'off', laser: 'safe', tracker: 'off' } }
    expect(click(scope, 'sensor_tracker', -1)).toBe(true)
    expect(scope.sensors.tracker, 'a click throws the game\'s switch').toBe('on')
    const rest = new Function(`return ${/\nconst SENSORS=(\{[^\n]*\});/.exec(source)?.[1] ?? 'null'};`)() as typeof sensors | null
    expect(names.map((name) => read(name, { sensors: { ...rest } }))).toEqual(names.map((name) => points.joints[name].rest)) // where the model rests them
    const reset = source.slice(source.indexOf('\nfunction reset_ownship(){'), source.indexOf('\n}\n', source.indexOf('\nfunction reset_ownship(){')))
    expect(reset).toContain('\n\tObject.assign(sensors,SENSORS);   //') // every single-player start and respawn
  })

  it('draw the RAID/FLIR FOV button in for a moment when it is pressed', () => {
    const hotas = { raid: -Infinity }, scope = { hotas, glance: 10 }
    expect(read('throttle_raid', scope)).toBe(0)
    pit(scope).wires.throttle_raid.press!()
    expect(hotas.raid).toBe(10)
    expect(read('throttle_raid', scope)).toBe(1)
    expect(read('throttle_raid', { hotas, glance: 10.3 })).toBe(0)
    const asked: unknown[] = [], flir = {}, pod = {}
    pit({ hotas, glance: 10, pit_station: null, flir, pod, flir_lib: { field: (...a: unknown[]) => asked.push(a) } }).wires.throttle_raid.press!()
    expect(asked).toEqual([[flir, pod]]) // the targeting pod's field
  })

  // The FLAP switch (NATOPS 2.8.2.2.1) stands where the pilot put it, whatever the
  // gear is doing.
  it('set the FLAP switch lever to AUTO, HALF and FULL from the selection', () => {
    for (const ownship of [{ gearTarget: 1, grounded: false }, { gearTarget: 0, grounded: false }, { gearTarget: 0, grounded: true }])
      expect([0, 1, 2].map((flap_select) => read('flap', { flap_select, ownship })), JSON.stringify(ownship)).toEqual([0, 1, 2])
    const scope: Record<string, unknown> = { flap_select: 0, flap_armed: 0, sim_time: 10 }, w = pit(scope).wires.flap
    w.set!(1)
    expect([scope.flap_select, scope.flap_armed]).toEqual([1, 14]) // the selection armed, as the key arms it
    scope.flap_armed = 0; w.set!(1)
    expect(scope.flap_armed).toBe(0) // no selection, no arming
  })

  it('spring the DUMP switch back to OFF when BINGO comes on, and end the dump at FUEL LO (NATOPS 2.2.7)', () => {
    const line = /\n\tif\(fuel_dump&&\(bingo_low\(\)\|\|fuel_low\(\)\)\) fuel_dump=false;/.exec(source)?.[0] ?? ''
    expect(line).not.toBe('')
    const run = new Function('fuel_dump', 'bingo_low', 'fuel_low', `${line} return fuel_dump;`)
    expect(run(true, () => false, () => false)).toBe(true)
    expect(run(true, () => true, () => false)).toBe(false)
    expect(run(true, () => false, () => true)).toBe(false)
    expect(run(false, () => false, () => false)).toBe(false)
  })

  it('fly every wired control to the game\'s state each frame, one held under a click keeping its own, and report the reads from the probe', () => {
    const scope: Record<string, unknown> = { hook_bypass: 'field', declutter: 2, spin_switch: 'norm' }, p = pit(scope), f = fitted()
    const values = p.wire(f, { 'cockpit.throttle_left': 0.5 })
    expect(values['cockpit.throttle_left']).toBe(0.5) // the flight's own, beside them
    expect([values['cockpit.hook_bypass'], values['cockpit.symbology_reject'], values['cockpit.spin_recovery']]).toEqual([0, 2, 1])
    expect(values['cockpit.spin_recovery_guard']).toBeUndefined() // the guard left where it is over a switch at NORM
    f.held = 'cockpit.symbology_reject'
    expect(p.wire(f, {})['cockpit.symbology_reject']).toBeUndefined() // held: left where the hand has it
    scope.spin_switch = 'rcvy' // a key moved the switch under its guard (#324)
    expect(p.wire(fitted(), {})['cockpit.spin_recovery_guard']).toBe(1) // which stands open over it
    // one record refilled every frame (pit_values): nothing a frame set outlives what set it
    const again = fitted(), record: Record<string, number> = {}
    p.wire(again, record)
    expect([record['cockpit.symbology_reject'], record['cockpit.spin_recovery_guard']]).toEqual([2, 1])
    again.held = 'cockpit.symbology_reject'; scope.spin_switch = 'norm'
    p.wire(again, record)
    expect([record['cockpit.symbology_reject'], record['cockpit.spin_recovery_guard']]).toEqual([undefined, undefined]) // held, and the guard the hand's again
    again.held = null
    expect(p.wire(again, record)['cockpit.symbology_reject']).toBe(2) // read again once let go
    const flown = fitted({ 'cockpit.spin_recovery_guard': 0.4 })
    expect([cockpit.fly(flown, { 'cockpit.spin_recovery_guard': undefined }), flown.values['cockpit.spin_recovery_guard']]).toEqual([false, 0.4]) // an undefined drive is passed by
    expect(source).toMatch(/\n\t\tif\(pit_fly\(pit_new\.fitted,pit_new_wire\(pit_new\.fitted,v\)\)\) pit_new\.pose\+\+; \} \}/) // every frame the pit is lit
    expect(source).toMatch(/read:Object\.fromEntries\(Object\.entries\(wires\)\.filter\(\(\[,w\]\)=>w\.read\)\.map\(\(\[n,w\]\)=>\[n,w\.read\(\)\]\)\)/)
  })
})

// The switches are click targets (#19): a stationary press on a switch's mesh, or
// within a few pixels of its origin, fires the same action as its key through
// pit_press, the right button up, forward or clockwise and the left the other way.
// pit_press is lifted from engine.ts and run against stand-ins for the state it works.
const pressfn = /\nfunction pit_press\(action,direction\)\{ const d=[\s\S]*?\n\t\} \}\n/.exec(source)?.[0] ?? ''
const indexfn = /\nfunction index_step\(index,direction\)\{[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
const crankfn = /\nfunction canopy_crank\(d\)\{[^\n]*\n[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
const footingfn = /\nfunction footing_speed\(\)\{[^\n]*\n[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
const saritrim = /\nconst SARI_TRIM=[^\n]*\n/.exec(source)?.[0] ?? ''
const handlefn = /\nfunction handle_down\(st\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
const foldfn = /\nconst FOLD_HANDLE=[^\n]*\nlet fold_handle="lock";\nfunction fold_set\(handle\)\{[^\n]*\n(?:\/\/[^\n]*\n)*function fold_turn\(d\)\{[^\n]*\n[^\n]*\n[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
interface Pit {
  squish?: number; speed?: number; deck?: number; ground?: boolean; canopyTarget?: number; foldTarget?: number; gearTarget?: number; hookTarget?: number
  probeTarget?: number; lights?: boolean; parking?: boolean; alt_radar?: boolean; declutter?: number; fuel_dump?: boolean; sil?: boolean
  hook_bypass?: string; flap_select?: number; flaps?: boolean; peak_g?: number; index?: number; on?: boolean; bingo?: boolean; fuellow?: boolean
  exterior?: Partial<Panel>; handle?: string; fold?: number; gone?: boolean; essential?: boolean; armed?: boolean; canopy?: number; trim?: number; cranked?: boolean
}
interface Pressed {
  ownship: { canopyTarget: number; foldTarget: number; gearTarget: number; hookTarget: number; probeTarget: number; lights: boolean }
  parking: boolean; alt_radar: boolean; declutter: number; fuel_dump: boolean; hook_bypass: string; flap_select: number; flap_armed: number; sil: boolean; notices: string[]; masters: string[]; peak_g: number; index: number; on: boolean; greet: boolean; test: number; camera: number
  exterior: Panel; clicked: number; handle: string; sari: number; trim: number; pulled: number; gone: boolean; cranked: boolean; armed: boolean
}
function press(action: string, direction: number, state: Pit = {}): Pressed {
  if (!pressfn || !foldfn || !saritrim || !handlefn || !footingfn) throw new Error('pit_press, the fold handle, the gear handle\'s reading, the standby attitude indicator\'s trim or footing_speed not found in engine.ts')
  const run = new Function('action', 'direction', 'state', 'panel', 'STROBE', `
    const way=state.deck??0, over=state.speed??0;   // the ship's way along x, and the jet's speed over her deck: its speed over the sea is the two together
    const flight_footing=(x,y,z)=>x===1&&y===2&&z===3?{ x:way, y:0, z:0 }:{ x:0, y:0, z:0 };   // the deck's velocity, where the jet stands
    const exterior={ ...panel, ...state.exterior }, ownship={ squish:state.squish??1, speed:Math.abs(way+over), velx:way+over, vely:0, velz:0, pos:{ x:1, y:2, z:3 }, canopy:state.canopy??0, canopyTarget:state.canopyTarget??0, foldTarget:state.foldTarget??0, gearTarget:state.gearTarget??0, hookTarget:state.hookTarget??0, probeTarget:state.probeTarget??0, lights:!!state.lights, grounded:state.ground??true };
    let canopy_gone=!!state.gone, cranked=!!state.cranked, seat_armed=state.armed??true; const buses={ essential:state.essential??true };
    let gear_emergency=!!state.emergency, parking=!!state.parking, alt_radar=!!state.alt_radar, declutter=state.declutter??0, fuel_dump=!!state.fuel_dump, hook_bypass=state.hook_bypass??"carrier", flap_select=state.flap_select??0, flap_armed=0, peak_g=state.peak_g??1, law_index=state.index??200, radalt_on=state.on??true, radalt_test=-Infinity, radalt_greet=false, camera_test=-Infinity, lights_clicked=-Infinity, sari_clicked=-Infinity, sari_trim=state.trim??0, sari_pulled=-Infinity;
    const D2R=Math.PI/180; ${saritrim}
    const THREE={MathUtils:{clamp:(v,lo,hi)=>Math.min(hi,Math.max(lo,v))}}, RADAR={ sil:!!state.sil }, bingo_low=()=>!!state.bingo, fuel_low=()=>!!state.fuellow, sim_time=10, glance=10, notices=[], notice=(t)=>notices.push(t), translate=(t)=>t, on_ground=()=>state.ground??true, masters=[], set_master=(m)=>masters.push(m), flap_lever=()=>state.flaps??true;
    ${handlefn} ${pressfn} ${indexfn} ${foldfn} ${crankfn} ${footingfn}
    fold_handle=state.handle??"lock"; ownship.fold=state.fold??0;
    pit_press(action, direction);
    return { ownship, parking, alt_radar, declutter, fuel_dump, hook_bypass, flap_select, flap_armed, sil:RADAR.sil, notices, masters, peak_g, index:law_index, on:radalt_on, greet:radalt_greet, test:radalt_test, camera:camera_test, exterior, clicked:lights_clicked, handle:fold_handle, sari:sari_clicked, trim:sari_trim, pulled:sari_pulled, gone:canopy_gone, cranked, armed:seat_armed };`)
  return run(action, direction, state, panel, strobe) as Pressed
}

// pit_click lifted, the click's ring and its work given: what reached pit_new_click and whether the displays' pictures were cast at
function pit_click(e: { button: number; clientX?: number; clientY?: number }, found: boolean, playback = false): { worked: unknown[][]; cast: number } {
  const text = /\nfunction pit_click\(e\)\{[\s\S]*?screens_update\(\); \} \}\n/.exec(source)?.[0] ?? ''
  expect(text, 'pit_click in engine.ts').not.toBe('')
  return new Function('e', 'found', 'playback', `const running=true, HW=1280, HH=760, cockpit_cam={}, f={}, pit_new={ fitted:f }, worked=[]; let cast=0;
    const pit_reach=(fitted,x,y)=>found&&fitted===f&&x===e.clientX&&y===e.clientY?{ name:"ring" }:null;
    const pit_new_click=(fitted,r,d)=>{ worked.push([fitted===f,r.name,d]); return true; };
    const _click_at={ set:()=>({}) }, _click_ray={ setFromCamera:()=>{ cast++; }, intersectObjects:()=>[] }, ownship={ group:{ userData:{ screens:[{ mesh:{} }] } } };
    ${text} pit_click(e); return { worked, cast };`)(e, found, playback) as { worked: unknown[][]; cast: number }
}

describe('the clickable switches', () => {
  // A handle or knob built as nested joints on one grip (the gear handle turned and pulled, the brake handle drawn and
  // turned, the attitude indicator's knob on its cage), or a part with no wire of its own on another's (the canopy
  // crank's handle), is one family: whichever member's ring the pointer finds, the left and right buttons turn it and
  // the middle button pulls it, through the members the cockpit's controls go by (#330, #338).
  it('gives every member of a family on one grip the same turn and pull, whichever ring the pointer finds', () => {
    const f = fitted(), p = pit({}), a = p.answering(f)
    const families: [string[], string, string | null][] = [
      [['gear_handle', 'gear_handle_twist', 'gear_handle_pull'], 'gear_handle', 'gear_handle'], // UP and DN, the emergency extension pulled
      [['brake_handle', 'brake_handle_twist'], 'brake_handle', null], // stepped out to EMERG and turned to PARK by its handle's own wire
      [['standby_attitude_cage', 'standby_attitude_knob'], 'standby_attitude_knob', 'standby_attitude_knob'], // trimmed, pulled to cage
      [['radar_altimeter_test', 'radar_altimeter_set'], 'radar_altimeter_set', 'radar_altimeter_set'], // the index set, pushed for the test
      [['bleed_air_pull', 'bleed_air'], 'bleed_air', null], // turned; its pull (AUG) not modelled
      [['upfront_channel_pull_1', 'upfront_channel_1'], 'upfront_channel_1', 'upfront_channel_1'], // turned, pulled to show the frequency by its own wire
      [['canopy_crank', 'canopy_crank_handle'], 'canopy_crank', null], // the crank turned by its handle
      [['master_arm'], 'master_arm', null],
    ]
    for (const [members, turn, pull] of families) for (const m of members) expect(a.get(m), m).toEqual({ ring: turn, turn, pull })
    expect(p.answering(f)).toBe(a) // found once a cockpit
    const pointed = (name: string | null) => pit({ cockpit_cam: {}, HW: 1, HH: 1, pit_point: () => (name ? { ...ring(name), x: 7 } : null) }).pick(f, 0, 0)
    expect([pointed('gear_handle_pull'), pointed('gear_handle_twist'), pointed('brake_handle'), pointed('standby_attitude_cage'), pointed('master_arm'), pointed(null)].map((r) => r && [r.name, r.x])).toEqual([['gear_handle', 7], ['gear_handle', 7], ['brake_handle', 7], ['standby_attitude_knob', 7], ['master_arm', 7], null])
    expect([pointed('gear_handle_pull'), pointed('master_arm')].map((r) => (r as { grip?: string } | null)?.grip)).toEqual(['gear_handle_pull', undefined]) // a member's ring keeps its grip, which the pointer's ring follows (pointer_draw)
    // the brake handle: a right click on either ring steps it out to EMERG, a second to PARK, and the middle one does nothing
    for (const name of ['brake_handle', 'brake_handle_twist']) {
      const once = { parking: false, pulled: false }, twice = { parking: false, pulled: false }, middle = { parking: false, pulled: false }
      click(once, name, 1)
      click(twice, name, 1); click(twice, name, 1)
      expect(click(middle, name, 0), name).toBe(true)
      expect([once, twice, middle].map(({ parking, pulled }) => ({ parking, pulled })), name).toEqual([{ parking: false, pulled: true }, { parking: true, pulled: false }, { parking: false, pulled: false }])
    }
    // the crank's handle turns the crank, and the channel knob's middle click pulls it to show the frequency
    const cranked: unknown[][] = []
    click({ pit_press: (a: string, k: number) => { cranked.push([a, k]) } }, 'canopy_crank_handle', 1)
    expect(cranked).toEqual([['canopy.crank', 1]])
    const shown: unknown[][] = []
    click({ comm_knob: (r: string, k: number) => { shown.push([r, k]) } }, 'upfront_channel_1', 0)
    expect(shown.length).toBe(1)
    // so the right and left buttons raise and lower the gear, and the middle one alone pulls the emergency extension
    const gear = (d: number, down: boolean) => { const pressed: unknown[][] = []; click({ handle_down: () => down, pit_press: (a: string, k: number) => { pressed.push([a, k]) } }, 'gear_handle', d); return pressed }
    expect([gear(1, true), gear(-1, false), gear(0, true)]).toEqual([[['gear', 1]], [['gear', -1]], [['gear.emergency', 0]]])
  })

  it('tie each control a click works through the game to the action its key fires', () => {
    // [joint, button (+1 right, -1 left, 0 middle), the game's state, the pit_press calls the click makes, the
    // cockpit's drives where the game does not read them]; each control's sense +1, the right button toward its
    // next position
    const handle_down = (st: { gearTarget?: number }) => (st.gearTarget ?? 1) < 0.5
    const table: [string, number, Record<string, unknown>, unknown[][], Record<string, number>?][] = [
      ['canopy_switch', 1, { ownship: {}, cranked: false }, [['canopy', -1]]], // HOLD to CLOSE
      ['canopy_switch', -1, { ownship: {}, cranked: false }, [['canopy', 1]]], // and to OPEN
      ['canopy_jettison', 0, { canopy_gone: false }, [['canopy.jettison', 0]]], // pulled by the middle button (#113)
      ['canopy_jettison', 1, { canopy_gone: false }, []], // and only touched by the others
      ['canopy_crank', 1, {}, [['canopy.crank', 1]]],
      ['gear_handle', -1, { ownship: { gearTarget: 1 }, handle_down }, [['gear', -1]]], // UP to DN
      ['gear_handle', 1, { ownship: { gearTarget: 0 }, handle_down }, [['gear', 1]]], // DN to UP
      ['gear_handle', 0, { ownship: { gearTarget: 0 }, handle_down }, [['gear.emergency', 0]]], // turned and pulled (2.10.1.6)
      ['hook_handle', 1, { ownship: { hookTarget: 0 } }, [['hook', 0]]],
      ['wing_fold', -1, { fold_handle: 'spread' }, [['fold', -1]]],
      ['wing_fold_pull', 1, { fold_handle: 'lock' }, [['fold', -1]]], // out of LOCK
      ['fuel_dump', 1, { fuel_dump: false }, [['dump', 0]]], // OFF to ON, through the gate the key passes
      ['standby_altimeter_set', 1, {}, [['baro', 1]]],
      ['standby_altimeter_set', -1, {}, [['baro', -1]]],
      ['radar_altimeter_set', 1, {}, [['index', 1]]],
      ['radar_altimeter_test', -1, {}, [['index', -1]]], // its family's knob turned, whichever ring the pointer found (#338)
      ['radar_altimeter_test', 0, {}, [['radalt.test', 0]]], // and pushed for the test by the middle button
      ['standby_attitude_knob', -1, {}, [['sari.trim', -1]]],
      ['standby_attitude_test', 1, {}, [['sari.test', 0]]],
      ['standby_attitude_cage', 1, { sari_caged: () => false }, [['sari.trim', 1]]], // its family's knob trimmed, whichever ring the pointer found (#338)
      ['standby_attitude_cage', 0, { sari_caged: () => false }, [['sari.cage', 0]]], // and pulled out to cage by the middle button
      ['mode_air', 1, {}, [['mode.air', 0]]], ['mode_ground', -1, {}, [['mode.ground', 0]]], ['extinguisher', 1, {}, [['extinguisher', 0]]],
      ['jettison_emergency', 1, {}, [['jettison.emergency', 0]]], ['jettison_select_button', 1, {}, [['jettison.release', 0]]],
      ['trim_takeoff', 1, {}, [['trim.takeoff', 0]]], ['flight_reset', 1, {}, [['fcs.reset', 0]]], ['dispenser_remote', 1, {}, [['dispense', 0]]], ['throttle_automatic', 1, {}, [['atc', 0]]],
      ['hydraulic_isolate', -1, { isolate_held: () => false }, [['hydraulic.isolate', 0]]], // NORM to ORIDE, held as a hand would
      ['generator_tie', 1, { glance: 10, tie_flicked: -Infinity, TIE_HOLD: 0.4 }, [['generator.tie', 0]]], // NORM to RESET, sprung back
    ]
    for (const [name, d, state, calls, values] of table) {
      const pressed: unknown[][] = []
      expect(click({ ...state, pit_press: (a: string, k: number) => { pressed.push([a, k]) } }, name, d, fitted(values, { [name]: 1 })), `${name} ${d}`).toBe(true)
      expect(pressed, `${name} ${d}`).toEqual(calls)
    }
  })

  it('route the right button to the switches and keep the context menu closed', () => {
    expect(source).toMatch(/stage\.addEventListener\("contextmenu",e=>e\.preventDefault\(\)/)
    // the middle button too: a stationary press, a handle's pull (#58, #113)
    expect(source).toMatch(/if\(e\.button===2\|\|e\.button===1\)\{ right_press=\(cfg\.view==="cockpit"&&running\)\?\{ x:e\.clientX, y:e\.clientY \}:null; e\.preventDefault\(\); return; \}/)
    expect(source).toMatch(/if\(e\.button===2\|\|e\.button===1\)\{ const r=right_press; right_press=null; if\(r&&Math\.abs\(e\.clientX-r\.x\)\+Math\.abs\(e\.clientY-r\.y\)<6\) pit_click\(e\); return; \}/)
    // the right button +1, the left -1 and the middle 0, to the control whose ring holds the pointer
    for (const [button, d] of [[2, 1], [0, -1], [1, 0]]) expect(pit_click({ button, clientX: 300, clientY: 200 }, true).worked, `button ${button}`).toEqual([[true, 'ring', d]])
    expect(pit_click({ button: 2, clientX: 300, clientY: 200 }, true, true).worked).toEqual([]) // a replay's controls are the recording's
  })

  it('send every clickable key through pit_press so a click and its key share one gate', () => {
    for (const [action, direction] of [['canopy', 0], ['fold', 0], ['probe', 0], ['altitude', 0], ['reject', 0], ['hook', 0], ['brake.parking', 0], ['gear', 0], ['hook.bypass', 0], ['dump', 0]] as [string, number][])
      expect(source, action).toMatch(new RegExp(`if\\(ch===key_of\\("${action.replace('.', '\\.')}"\\)\\) pit_press\\("${action.replace('.', '\\.')}",${direction}\\);`))
    expect(source).toMatch(/if\(ch===key_of\("lights"\)\) pit_press\("lights",0\);/)
    expect(source).toMatch(/if\(ch===key_of\("radar\.silent"\)\) pit_press\("radar",0\);/)
    expect(source).toMatch(/if\(ch===key_of\("flaps\.extend"\)\) pit_press\("flaps",-1\);/)
    expect(source).toMatch(/if\(ch===key_of\("flaps\.retract"\)\) pit_press\("flaps",1\);/)
    expect(source).toMatch(/if\(ch===key_of\("option\.hud"\)\)\{ if\(cfg\.view==="hud"\)\{ if\(!playback\) pit_press\("reject",0\); \} else set_view\("hud",source\); \}/) // the HUD view's minor option (#260)
    expect(source).toMatch(/if\(ch===key_of\("option\.cockpit"\)\)\{ if\(cfg\.view==="cockpit"\)\{ if\(!playback\) pit_press\("reject",0\); \} else set_view\("cockpit",source\); \}/)
  })

  it('open the canopy on a right click and close it on a left, on the ground only', () => {
    expect(press('canopy', 1).ownship.canopyTarget).toBe(1)
    expect(press('canopy', -1, { canopyTarget: 1 }).ownship.canopyTarget).toBe(0)
    expect(press('canopy', 0, { canopyTarget: 1 }).ownship.canopyTarget).toBe(0)
    const airborne = press('canopy', 1, { squish: 0, speed: 200 })
    expect(airborne.ownship.canopyTarget).toBe(0)
    expect(airborne.notices).toEqual(['CANOPY LOCKED'])
  })

  // The canopy's emergency controls (#113, NATOPS 2.15.1.1.3, 2.15.1.2): the
  // switch runs on the essential bus and drives nothing once the canopy is gone;
  // the jettison handle fires only on a pull, a middle click or its key, never a
  // left or right click; the hand crank steps it without power, clockwise (the
  // right button) closed, on the ground only.
  it('needs the essential bus for the canopy switch, and leaves it nothing to drive once the canopy is gone', () => {
    expect(press('canopy', 1, { essential: false }).ownship.canopyTarget).toBe(0)
    expect(press('canopy', 1, { gone: true }).ownship.canopyTarget).toBe(0)
    expect(press('canopy', 1).cranked).toBe(false)
  })

  it('jettisons the canopy on a pull of its handle and on nothing else', () => {
    expect(press('canopy.jettison', 0).gone).toBe(true)
    expect(press('canopy.jettison', 1).gone).toBe(false)
    expect(press('canopy.jettison', -1).gone).toBe(false)
  })

  it('cranks the canopy a step a click without power, clockwise closed, on the ground only', () => {
    expect(crankfn).not.toBe('')
    const open = press('canopy.crank', -1, { essential: false })
    expect(open.ownship.canopyTarget).toBeCloseTo(0.05)
    expect(open.cranked).toBe(true)
    expect(press('canopy.crank', 1, { canopy: 0.5, canopyTarget: 0.5 }).ownship.canopyTarget).toBeCloseTo(0.45) // from where the canopy stands, clockwise toward closed
    expect(press('canopy.crank', 1, { canopy: 0.5, canopyTarget: 1 }).ownship.canopyTarget).toBeCloseTo(0.45) // the first turn after the switch drove it: from where it stands, not the switch's aim
    expect(press('canopy.crank', 1, { canopy: 0.5, canopyTarget: 0.45, cranked: true }).ownship.canopyTarget).toBeCloseTo(0.4) // a turn made before the canopy caught up adds to the last (#339)
    expect(press('canopy.crank', -1, { canopy: 0.98, canopyTarget: 1, cranked: true }).ownship.canopyTarget).toBe(1) // held at the stop
    const airborne = press('canopy.crank', -1, { squish: 0, speed: 200 })
    expect(airborne.ownship.canopyTarget).toBe(0)
    expect(airborne.notices).toEqual(['CANOPY LOCKED'])
    expect(press('canopy.crank', -1, { gone: true }).ownship.canopyTarget).toBe(0)
  })

  it('turns the seat between SAFE and ARMED on either button (#112, 2.15.3.5)', () => {
    expect(press('seat', 1).armed).toBe(false)
    expect(press('seat', -1, { armed: false }).armed).toBe(true)
  })

  it('work the wing fold handle through FOLD, HOLD, SPREAD and LOCK, a left click counterclockwise and a right clockwise and in', () => {
    // the wing fold handle (2.11.1): the left button counterclockwise, out of LOCK first, the right clockwise and then in
    const turn = (handle: string, d: number, fold = 0) => { const r = press('fold', d, { handle, fold }); return [r.handle, r.ownship.foldTarget] }
    expect([turn('lock', -1), turn('spread', -1), turn('hold', -1, 0.4), turn('fold', -1, 1)]).toEqual([['spread', 0], ['hold', 0], ['fold', 1], ['fold', 1]])
    expect([turn('fold', 1, 1), turn('hold', 1, 0.4), turn('spread', 1), turn('lock', 1)]).toEqual([['hold', 1], ['spread', 0], ['lock', 0], ['lock', 0]])
    expect(turn('hold', -1, 0.4)[0]).toBe('fold')
    expect(turn('fold', 1, 0.6)).toEqual(['hold', 0.6]) // HOLD stops the wings where they are
    expect(turn('spread', 1, 0.3)).toEqual(['spread', 0]) // no LOCK until the wings are fully spread
    // the key's cycle: LOCK to FOLD, FOLD or HOLD to SPREAD, SPREAD to LOCK once spread
    expect([turn('lock', 0), turn('fold', 0, 1), turn('hold', 0, 0.5), turn('spread', 0), turn('spread', 0, 0.5)]).toEqual([['fold', 1], ['spread', 0], ['spread', 0], ['lock', 0], ['spread', 0]])
    expect(press('fold', -1, { speed: 20 }).notices).toEqual(['WINGS LOCKED'])
    expect(press('fold', -1, { speed: 20 }).handle).toBe('lock')
  })

  // Taxi speeds are over the deck: a ship under way carries a jet on it at her
  // own way, up to 30 kt (15.4 m/s), and on a calm day she makes 28 kt (14.4 m/s)
  // for the wind over her deck.
  it('open the canopy, crank it and fold the wings on the deck of a ship under way, judging taxi speed over her deck', () => {
    expect(press('canopy', 1, { deck: 15.4 }).ownship.canopyTarget).toBe(1) // chocked on her deck at her top speed
    expect(press('canopy', 1, { deck: 14.4, speed: 1 }).ownship.canopyTarget).toBe(1) // taxiing forward at a walk on a calm day
    expect(press('canopy.crank', -1, { deck: 15.4 }).ownship.canopyTarget).toBeCloseTo(0.05)
    expect(press('fold', -1, { deck: 15.4 }).handle).toBe('spread')
    expect(press('canopy', 1, { deck: 2.6, speed: 15 }).notices).toEqual(['CANOPY LOCKED']) // past taxi speed over her deck
    expect(press('fold', -1, { deck: 2.6, speed: 15 }).notices).toEqual(['WINGS LOCKED'])
  })

  it('step the reject switch down to REJ 2 and up to NORM without wrapping, and cycle it from the key', () => {
    expect(press('reject', -1, { declutter: 0 }).declutter).toBe(1)
    expect(press('reject', -1, { declutter: 2 }).declutter).toBe(2)
    expect(press('reject', 1, { declutter: 1 }).declutter).toBe(0)
    expect(press('reject', 1, { declutter: 0 }).declutter).toBe(0)
    expect(press('reject', 0, { declutter: 2 }).declutter).toBe(0)
  })

  it('turn the RADAR knob clockwise to OPR and back to STBY', () => {
    expect(press('radar', 1, { sil: true }).sil).toBe(false)
    expect(press('radar', -1, { sil: false }).sil).toBe(true)
    expect(press('radar', 0, { sil: false }).sil).toBe(true)
  })

  it('raise and lower the gear handle only once airborne', () => {
    expect(press('gear', 1, { ground: false }).ownship.gearTarget).toBe(1)
    expect(press('gear', -1, { ground: false, gearTarget: 1 }).ownship.gearTarget).toBe(0)
    expect(press('gear', 1, { ground: true }).ownship.gearTarget).toBe(0)
  })

  it('turn the radar altimeter\'s index knob a notch, the right button clockwise to raise it (NATOPS 2.12.5.4.1)', () => {
    expect(press('index', 1, { index: 200 }).index).toBe(250)
    expect(press('index', -1, { index: 200 }).index).toBe(150)
    expect(press('index', 1, { index: 40 }).index).toBe(50)
  })

  // NATOPS 2.12.5.4.1: turning the knob clockwise applies power to the set, further
  // clockwise raises the index; fully anticlockwise it is off. Pushing it runs the BIT.
  it('power the radar altimeter with its knob: off past index 0, on again clockwise with the familiarisation whoop on the ground', () => {
    expect(press('index', -1, { index: 10 })).toMatchObject({ index: 0, on: true })
    expect(press('index', -1, { index: 0 })).toMatchObject({ index: 0, on: false })
    expect(press('index', 1, { index: 0, on: false })).toMatchObject({ index: 0, on: true, greet: true })
    expect(press('index', 1, { index: 0, on: false, ground: false })).toMatchObject({ on: true, greet: false })
    expect(press('index', -1, { index: 0, on: false })).toMatchObject({ on: false })
  })

  it('run the BIT on a push, only with the set powered', () => {
    expect(press('radalt.test', 0).test).toBe(10)
    expect(press('radalt.test', 0, { on: false }).test).toBe(-Infinity)
  })

  it('start the HUD video camera\'s test with its BIT button (NATOPS 2.13.8.8)', () => {
    expect(press('camera.test', 0).camera).toBe(10)
    expect(press('radalt.test', 0).camera).toBe(-Infinity) // and with no other
    expect(source).toMatch(/w\.camera_test=action\("camera\.test"\);/)
  })

  it('clear peak g when the reject switch moves into a reject position, and not on the way back to NORM (NATOPS 2.13.4.8.11 item 8)', () => {
    expect(press('reject', -1, { declutter: 0, peak_g: 6.2 }).peak_g).toBe(1) // NORM to REJ 1
    expect(press('reject', -1, { declutter: 1, peak_g: 6.2 }).peak_g).toBe(1) // REJ 1 to REJ 2
    expect(press('reject', 1, { declutter: 1, peak_g: 6.2 }).peak_g).toBe(6.2) // REJ 1 to NORM
    expect(press('reject', 0, { declutter: 2, peak_g: 6.2 }).peak_g).toBe(6.2) // the key's cycle from REJ 2 wraps to NORM
  })

  it('enter the NAV master mode when the gear handle is lowered, and only then (NATOPS 2.13.2)', () => {
    expect(press('gear', -1, { ground: false, gearTarget: 1 }).masters).toEqual(['nav'])
    expect(press('gear', 0, { ground: false, gearTarget: 1 }).masters).toEqual(['nav'])
    expect(press('gear', 1, { ground: false, gearTarget: 0 }).masters).toEqual([]) // raising it leaves the mode alone
    expect(press('gear', -1, { ground: false, gearTarget: 0 }).masters).toEqual([]) // already down
    expect(press('gear', -1, { ground: true, gearTarget: 1 }).masters).toEqual([]) // the handle does not move on deck
  })

  it('move the flap lever one notch, FULL at the bottom, and arm the selection', () => {
    const down = press('flaps', -1, { flap_select: 0 })
    expect(down.flap_select).toBe(1)
    expect(down.flap_armed).toBe(14)
    expect(press('flaps', -1, { flap_select: 2 }).flap_select).toBe(2)
    expect(press('flaps', 1, { flap_select: 1 }).flap_select).toBe(0)
    expect(press('flaps', 1, { flap_select: 0 }).flap_select).toBe(0)
    expect(press('flaps', -1, { flaps: false })).toMatchObject({ flap_select: 0, flap_armed: 0 }) // an aircraft without one
  })

  it('toggle the two-position controls on either button', () => {
    for (const d of [1, -1]) {
      expect(press('probe', d).ownship.probeTarget).toBe(1)
      expect(press('altitude', d).alt_radar).toBe(true)
      expect(press('lights', d).ownship.lights).toBe(true)
      expect(press('landing', d, { exterior: { landing: false } }).exterior.landing).toBe(true)
      expect(press('dump', d).fuel_dump).toBe(true)
      expect(press('hook.bypass', d).hook_bypass).toBe('field')
      expect(press('hook', d).ownship.hookTarget).toBe(1)
    }
  })

  it('set the exterior lights panel apart from the master switch (NATOPS 2.6.1)', () => {
    // STROBE: the right button forward toward BRT, the left aft toward DIM, stopping at each end
    const step = (from: string, d: number) => press('strobe', d, { exterior: { strobe: from } }).exterior.strobe
    expect([step('bright', -1), step('off', -1), step('dim', -1)]).toEqual(['off', 'dim', 'dim'])
    expect([step('dim', 1), step('off', 1), step('bright', 1)]).toEqual(['off', 'bright', 'bright'])
    // the knobs: a quarter of the way a click, clockwise brighter, between OFF and BRT
    for (const knob of ['position', 'formation'] as const) {
      const turn = (from: number, d: number) => press(knob, d, { exterior: { [knob]: from } }).exterior[knob]
      expect([turn(1, -1), turn(0.25, -1), turn(0, -1), turn(0.75, 1), turn(1, 1)], knob).toEqual([0.75, 0, 0, 1, 1])
    }
    // none of the panel's controls moves the master switch, nor the master the panel
    expect(press('landing', -1, { exterior: { landing: true } }).exterior.landing).toBe(false)
    const on = press('landing', 1, { lights: true, exterior: { landing: false } })
    expect([on.ownship.lights, on.exterior.landing]).toEqual([true, true])
    expect(press('lights', 1, { exterior: { landing: false, strobe: 'dim' } }).exterior).toEqual({ ...panel, landing: false, strobe: 'dim' })
    expect(panel).toEqual({ position: 1, formation: 1, strobe: 'bright', landing: false }) // BRT on both knobs and the strobes as the jet comes
    expect(strobe).toEqual(['dim', 'off', 'bright'])
  })

  it('put the LT TEST switch to TEST on a click, from which it springs back', () => {
    expect(press('lights.test', 1).clicked).toBe(10) // the click's time on the pilot's clock
    expect(press('lights.test', -1).clicked).toBe(10)
    expect(press('sari.test', 0).sari).toBe(10) // the standby attitude indicator's TEST switch too
  })

  // NATOPS 25.2.4.2 items 2 and 3: the pull to cage knob turns the miniature airplane over +5° to -10° of
  // pitch, and pulled it cages the gyro, held two seconds from a click as TEST is.
  it('turn the standby attitude indicator\'s miniature airplane a degree a click, and pull its knob to cage', () => {
    expect(press('sari.trim', 1).trim).toBe(1) // right, clockwise: up
    expect(press('sari.trim', -1).trim).toBe(-1)
    expect(press('sari.trim', 1, { trim: 5 }).trim).toBe(5) // its stops
    expect(press('sari.trim', -1, { trim: -10 }).trim).toBe(-10)
    expect(press('sari.trim', -1, { trim: 5 }).trim).toBe(4)
    expect(press('sari.cage', 0).pulled).toBe(10) // the click's time on the pilot's clock
    expect(press('sari.trim', 1).pulled).toBe(-Infinity)
  })

  it('hold the DUMP switch ON only with BINGO and FUEL LO off, and let it go OFF any time (NATOPS 2.2.7)', () => {
    expect(press('dump', 1, { bingo: true }).fuel_dump).toBe(false)
    expect(press('dump', 1, { fuellow: true }).fuel_dump).toBe(false)
    expect(press('dump', 1, { fuel_dump: true, fuellow: true }).fuel_dump).toBe(false)
    expect(press('dump', 1, { fuel_dump: true }).fuel_dump).toBe(false)
  })
})

// The cockpit pointer (#105): the mouse is the pilot's hand on the panel, so the
// pointer shows while it moves, and a ring marks what a click there would work.
describe('the cockpit pointer', () => {
  const top = (name: string) => {
    const start = source.indexOf(`function ${name}(`)
    expect(start, name).toBeGreaterThan(0)
    const rest = source.slice(start)
    const end = /\n(?=\S)/.exec(rest.slice(1))
    return end ? rest.slice(0, end.index + 1) : rest
  }

  it('shows in the cockpit and instrument views for two seconds after the mouse moves, and nowhere else', () => {
    const shown = (view: string, ago: number) => new Function('view', 'ago', `
      const POINTER_IDLE=2, cfg={ view }, performance={ now:()=>100000 }, pointer={ moved:100-ago };
      ${top('pointer_moving')} ${top('pointer_shown')} return pointer_shown();`)(view, ago) as boolean
    expect(shown('cockpit', 0.5)).toBe(true)
    expect(shown('cockpit', 1.9)).toBe(true)
    expect(shown('cockpit', 2.1)).toBe(false) // still: it hides again
    expect(shown('ddi', 0.5)).toBe(true) // the instrument view's bezels are clicked too
    expect(shown('ddi', 2.1)).toBe(false) // and it hides there when still, as on entering the flight
    for (const view of ['hud', 'chase', 'flypast', 'weapon', 'map']) expect(shown(view, 0.5), view).toBe(false)
  })

  // The pointer over the stage: hidden on the loading screen unless the mouse moves, and in flight unless it moves
  // where the mouse does something.
  it('hides the pointer on the loading screen unless the mouse moves, and in flight, and shows it where the mouse works', () => {
    const hidden = (o: { running?: boolean; paused?: boolean; loading?: boolean; playback?: boolean; moving?: boolean; shown?: boolean; typing?: boolean }) =>
      new Function('o', `
        class HTMLInputElement {}
        const running=o.running??true, game_paused=!!o.paused, loading=!!o.loading, playback=!!o.playback, PANEL_POINT=false;
        const pointer_moving=()=>!!o.moving, pointer_shown=()=>!!o.shown, document={ activeElement:o.typing?new HTMLInputElement():null };
        ${top('pointer_hidden')} return pointer_hidden();`)(o) as boolean
    expect(hidden({})).toBe(true) // in flight, the mouse still
    expect(hidden({ moving: true })).toBe(true) // and moving in a view where the mouse steers nothing
    expect(hidden({ loading: true })).toBe(true) // the loading screen, the mouse still
    expect(hidden({ loading: true, moving: true })).toBe(false) // shown while the mouse moves over it
    expect(hidden({ loading: true, playback: true })).toBe(true) // a replay's loading screen too
    expect(hidden({ loading: true, playback: true, moving: true })).toBe(false)
    expect(hidden({ loading: true, typing: true })).toBe(true) // a focused input left behind holds nothing up there
    expect(hidden({ shown: true })).toBe(false) // the cockpit or instrument view while the mouse moves
    expect(hidden({ playback: true })).toBe(false) // a replay's timeline is clicked
    expect(hidden({ paused: true })).toBe(false) // the Esc menu
    expect(hidden({ typing: true })).toBe(false) // the chat's input
    expect(hidden({ running: false })).toBe(false) // the menu
  })

  it('applies the rule every frame before the loading screen returns, and opens the flight with the pointer still', () => {
    const rule = source.indexOf('\tstage.style.cursor=pointer_hidden()?"none":"";')
    expect(rule).toBeGreaterThan(0)
    expect(source.indexOf('\tif(running && loading){')).toBeGreaterThan(rule) // the loading screen's frames return early, after the rule
    expect(source.match(/stage\.style\.cursor=/g)).toHaveLength(1)
    expect(source).toMatch(/if\(!warm_step\(\)\)\{ draw_loading\(\); __raf=requestAnimationFrame\(frame\); return; \}\n\t+loading=false; pacing\.reset\(\); pointer\.moved=-Infinity;/)
    expect(source).toMatch(/loading=true; loading=!assets_ready\(\); loading_t0=performance\.now\(\); pointer\.moved=-Infinity;/)
    const route = readFileSync(fileURLToPath(new URL('../routes/_game.tsx', import.meta.url)), 'utf8')
    expect(route).toContain("<Loading mode={join ? 'match' : 'flight'} />") // the loading page while the game's code loads
    const page = readFileSync(fileURLToPath(new URL('../components/Loading.tsx', import.meta.url)), 'utf8')
    expect(page).toContain("!moving && !failure && 'cursor-none'") // hides the pointer unless it moves, never over a failure's button
    expect(page).toContain('onPointerMove={moved}')
    expect(page).toContain('timer.current = window.setTimeout(() => setMoving(false), IDLE)') // and again once it has been still for IDLE
    expect(page).toContain('export const IDLE = 2000') // POINTER_IDLE's two seconds
  })

  it('hears the pointer on the stage, and rings its target after the HUD', () => {
    expect(source).toMatch(/if\(running\)\{ draw_hud\(\); pointer_draw\(\);/)
    expect(source).toMatch(/stage\.addEventListener\("pointermove",pointer_seen,\{ signal \}\);/)
    expect(source).toMatch(/stage\.addEventListener\("pointerdown",pointer_seen,\{ signal \}\);/)
  })

  // decl lifts a top-level const declaration, to the next line that starts in column one.
  const decl = (prefix: string) => {
    const start = source.indexOf(prefix)
    expect(start, prefix).toBeGreaterThan(0)
    const rest = source.slice(start)
    const end = /\n(?=\S)/.exec(rest.slice(1))
    return end ? rest.slice(0, end.index + 2) : rest
  }
  // The cockpit's model as built (fa18c-cockpit.glb): its nodes' transforms read from the GLB's JSON, each control's
  // joint a node of its name, so a grip's centre lands where the model stands it, in the cockpit's frame (x forward,
  // y up, z right, metres), which the points file's glass and dials share.
  const glb = readFileSync(fileURLToPath(new URL('../assets/fa18c-cockpit.glb', import.meta.url)))
  const gltf = JSON.parse(glb.subarray(20, 20 + glb.readUInt32LE(12)).toString('utf8')) as { nodes: { name?: string; children?: number[]; translation?: number[]; rotation?: number[]; scale?: number[]; matrix?: number[] }[] }
  const parents = new Map<number, number>()
  gltf.nodes.forEach((n, i) => (n.children ?? []).forEach((c) => parents.set(c, i)))
  const matrix = (i: number | undefined): THREE.Matrix4 => {
    if (i === undefined) return new THREE.Matrix4()
    const n = gltf.nodes[i], m = n.matrix ? new THREE.Matrix4().fromArray(n.matrix) : new THREE.Matrix4().compose(new THREE.Vector3(...(n.translation ?? [0, 0, 0])), new THREE.Quaternion(...(n.rotation ?? [0, 0, 0, 1])), new THREE.Vector3(...(n.scale ?? [1, 1, 1])))
    return matrix(parents.get(i)).multiply(m)
  }
  const grip = (name: string) => {
    const node = gltf.nodes.findIndex((n) => n.name === (points.cockpit.grips[name].on ?? name)) // the joint whose frame the grip rides
    expect(node, `${name}'s node`).toBeGreaterThanOrEqual(0)
    return new THREE.Vector3(...points.cockpit.grips[name].centre).applyMatrix4(matrix(node))
  }

  // DDI pushbutton numbers by display (NATOPS 2.13.4.1): PB1 to PB5 up the left edge, PB6 to PB10 along the top,
  // PB11 to PB15 down the right and PB16 to PB20 back along the bottom, each display's joints display_<side>_button_<pb>
  it('presses the pushbutton beside each legend', () => {
    const button_of = new Function(`${top('button_of')} return button_of;`)() as (x: number, y: number) => number
    for (const [side, display] of [['left', 'left'], ['right', 'right'], ['centre', 'center']]) {
      const sums = new Map<number, [number, number, number]>()
      for (let x = 2; x < 512; x += 4) for (let y = 2; y < 512; y += 4) {
        const pb = button_of(x, y), sum = sums.get(pb) ?? [0, 0, 0]
        if (pb) sums.set(pb, [sum[0] + x, sum[1] + y, sum[2] + 1])
      }
      expect(sums.size, side).toBe(20)
      // each legend's edge of the glass, and where along it the legend reads: across from the left, down from the top
      const sides = { left: [] as number[][], top: [] as number[][], right: [] as number[][], bottom: [] as number[][] }
      for (const [pb, [x, y, n]] of sums) {
        const [u, v] = [x / n, y / n]
        if (u < 56) sides.left.push([pb, v]); else if (v < 56) sides.top.push([pb, u]); else if (u > 456) sides.right.push([pb, v]); else sides.bottom.push([pb, u])
      }
      // each button's grip on the glass, its top left the origin: u across to the right, v down, both 0 to 1 on the glass
      const [tl, tr, , bl] = points.cockpit.screens[`display_${side}`].map((p) => new THREE.Vector3(...p))
      const across = tr.clone().sub(tl), down = bl.clone().sub(tl)
      const on = (pb: number) => { const p = grip(`display_${side}_button_${pb}`).sub(tl); return [p.dot(across) / across.lengthSq(), p.dot(down) / down.lengthSq()] }
      const outside = { left: ([u]: number[]) => u < 0, top: ([, v]: number[]) => v < 0, right: ([u]: number[]) => u > 1, bottom: ([, v]: number[]) => v > 1 }
      const along = { left: ([, v]: number[]) => v, top: ([u]: number[]) => u, right: ([, v]: number[]) => v, bottom: ([u]: number[]) => u }
      for (const edge of ['left', 'top', 'right', 'bottom'] as const) {
        const legends = sides[edge]
        expect(legends.length, `${side} ${edge}`).toBe(5)
        for (const [pb] of legends) expect(outside[edge](on(pb)), `${side} ${pb} beside the ${edge} edge`).toBe(true)
        const byLegend = [...legends].sort((a, b) => a[1] - b[1]).map((l) => l[0])
        const byCap = [...legends].sort((a, b) => along[edge](on(a[0])) - along[edge](on(b[0]))).map((l) => l[0])
        expect(byCap, `${side} ${edge}`).toEqual(byLegend)
      }
      // and the button pressed is the display's own of that number
      for (let pb = 1; pb <= 20; pb++) {
        const pressed: unknown[][] = []
        click({ ddi_press: (d: string, k: number) => { pressed.push([d, k]); return false } }, `display_${side}_button_${pb}`, -1)
        expect(pressed, `${side} ${pb}`).toEqual([[display, pb]])
      }
    }
  })

  // The ring is the grip's (cockpit.ts rings): a sphere of its size's radius on the grip's centre, seen as a circle,
  // drawn no smaller than MARK_SMALLEST css px so a far one stays in sight.
  it('rings every control round, at its centre, in one of three standard sizes', () => {
    const sizes = points.cockpit.sizes
    expect(Object.keys(sizes)).toEqual(['small', 'medium', 'large'])
    expect(sizes.small.radius).toBeLessThan(sizes.medium.radius)
    expect(sizes.medium.radius).toBeLessThan(sizes.large.radius)
    for (const [name, g] of Object.entries(points.cockpit.grips)) { // each grip in the smallest size that holds it
      const size = g.radius <= sizes.small.bound! ? 'small' : g.radius <= sizes.medium.bound! ? 'medium' : 'large'
      expect(g.size, name).toBe(size)
    }
    const draw = (found: { x: number; y: number; radius: number } | null, view = 'cockpit') => {
      const drawn: number[][] = []
      const hctx = { save() {}, restore() {}, setTransform() {}, beginPath() {}, stroke() {}, arc: (...a: number[]) => drawn.push(a) }
      const pointer = { x: 400, y: 300, screen: null as number[] | null, seen: [NaN, NaN, NaN, NaN, NaN, NaN], mark: null }
      new Function('hctx', 'pointer', 'found', 'view', `const running=true, game_paused=false, playback=null, pit_module=null, devicePixelRatio=1, HW=1280, HH=760, cfg={ view }, pit_new={ fitted:{}, pose:0 }, head_az=0, head_el=0, view_zoom=1;
        const pointer_shown=()=>true, pit_pick=(f,x,y)=>f===pit_new.fitted&&x===pointer.x&&y===pointer.y?found:null;
        ${decl('const MARK_SMALLEST=')}${top('pointer_draw')} pointer_draw();`)(hctx, pointer, found, view)
      return { drawn: drawn.map((a) => a.slice(0, 3)), screen: pointer.screen }
    }
    expect(draw({ x: 420, y: 310, radius: 12 })).toEqual({ drawn: [[420, 310, 12]], screen: [420, 310, 12] }) // drawn round, at the ring's size
    expect(draw({ x: 420, y: 310, radius: 2 })).toEqual({ drawn: [[420, 310, 6]], screen: [420, 310, 6] }) // a far one stays in sight
    expect(draw(null)).toEqual({ drawn: [], screen: null }) // no control under the pointer
    expect(draw({ x: 420, y: 310, radius: 12 }, 'hud')).toEqual({ drawn: [], screen: null })
 
    // the sight lines are cast once for a pointer, head and zoom, and again when any of them moves; a move of the
    // cockpit's pose alone (the stick, a lever) carries the marked ring with its grip, casting none (#23)
    const picks = (found: Record<string, unknown> | null, follows: boolean | boolean[]) => new Function('found', 'follows', `const running=true, game_paused=false, playback=null, pit_module=null, devicePixelRatio=1, HW=1280, HH=760, cfg={ view:"cockpit" }, pit_new={ fitted:{}, pose:0 }, cockpit_cam={}, hctx={ save(){}, restore(){}, setTransform(){}, beginPath(){}, stroke(){}, arc(){} };
      let head_az=0, head_el=0, view_zoom=1, n=0; const followed=[], pointer={ x:400, y:300, screen:null, seen:[NaN,NaN,NaN,NaN,NaN,NaN], mark:null }, pointer_shown=()=>true;
      const pit_pick=()=>{ n++; return found&&{ ...found }; }, pit_follow=(f,camera,width,height,grip)=>{ followed.push([f===pit_new.fitted, camera===cockpit_cam, width, height, grip]); return (Array.isArray(follows)?follows[followed.length-1]:follows)?{ x:3, y:4, radius:7, name:grip }:null; };
      ${decl('const MARK_SMALLEST=')}${top('pointer_draw')}
      const seen=[], screens=[]; const frame=(f)=>{ f(); pointer_draw(); seen.push(n); screens.push(pointer.screen); };
      frame(()=>{}); frame(()=>{}); frame(()=>{ pointer.x=401; }); frame(()=>{ head_az=0.1; }); frame(()=>{ head_el=0.1; }); frame(()=>{ view_zoom=2; });
      frame(()=>{ pit_new.pose++; }); const carried=pointer.mark&&{ ...pointer.mark }; frame(()=>{});
      if(Array.isArray(follows)) for(let i=1;i<follows.length;i++) frame(()=>{ pit_new.pose++; });
      frame(()=>{ pointer.x=402; });
      return { seen, followed, carried, screens:screens.slice(5) };`)(found, follows)
    const gear = { x: 1, y: 2, radius: 9, name: 'gear_handle', grip: 'gear_handle_pull' } // a family's member (pit_pick): the ring its grip's
    expect(picks(gear, true)).toEqual({
      seen: [1, 1, 2, 3, 4, 5, 5, 5, 6], // the pose's move casts nothing, the pointer's again
      followed: [[true, true, 1280, 760, 'gear_handle_pull']], // the grip followed once, through the cockpit's camera
      carried: { x: 3, y: 4, radius: 7, name: 'gear_handle', grip: 'gear_handle_pull' }, // where its grip went, still the family's
      screens: [[1, 2, 9], [3, 4, 7], [3, 4, 7], [1, 2, 9]],
    })
    expect(picks({ x: 1, y: 2, radius: 9, name: 'master_arm' }, true).followed).toEqual([[true, true, 1280, 760, 'master_arm']]) // a lone control, by its own name
    const gone = picks(gear, false) // its grip gone behind the camera: no ring
    expect([gone.carried, gone.screens]).toEqual([null, [[1, 2, 9], null, null, [1, 2, 9]]])
    const back = picks(gear, [false, true]) // its grip out of sight for a frame, then back: the ring comes back with it
    expect(back.followed.map((f: unknown[]) => f[4])).toEqual(['gear_handle_pull', 'gear_handle_pull'])
    expect(back.screens).toEqual([[1, 2, 9], null, null, [3, 4, 7], [1, 2, 9]])
    expect(picks(null, true).followed).toEqual([]) // no ring, nothing to follow
  })

  // A two-position switch throws its lever past its own ring, so the pointer that clicked it holds no ring after.
  it('answers a second click from the same place after a switch has thrown out of its ring', () => {
    const f = fitted()
    const hand = (grip = 'fuel_dump') => {
      const scope: Record<string, unknown> = { cockpit_cam: {}, HW: 1280, HH: 760, head_az: 0, head_el: 0, view_zoom: 1 }
      scope.found = { ...ring(grip), x: 400, y: 300 }
      scope.pit_point = () => scope.found
      scope.pit_follow = (_f: unknown, _camera: unknown, _width: number, _height: number, name: string) => ({ ...ring(name), x: name === 'gear_handle' ? 900 : 412, y: 300 })
      const p = pit(scope)
      const first = p.reach(f, 400, 300)
      scope.found = null // thrown: its ring no longer holds the pointer
      return { scope, p, first }
    }
    const { p, first } = hand()
    expect(first).toMatchObject({ name: 'fuel_dump', x: 400 })
    for (let k = 0; k < 3; k++) expect(p.reach(f, 400, 300)).toMatchObject({ name: 'fuel_dump', x: 412 }) // and a third, each noted in turn; its ring is where the lever went
    expect(p.pick(f, 402, 301)).toMatchObject({ name: 'fuel_dump', x: 412 }) // a hand strays a little, and the ring drawn agrees
    expect(p.pick(f, 404, 300)).toBeNull() // the pointer moved on
    for (const [name, value] of [['head_az', 0.1], ['head_el', 0.1], ['view_zoom', 2]] as const) {
      const moved = hand()
      moved.scope[name] = value
      expect(moved.p.pick(f, 400, 300), name).toBeNull()
    }
    const guard = hand('spin_recovery_guard')
    guard.scope.found = { ...ring('spin_recovery'), x: 401, y: 300 } // lifted off the switch under it, whose ring holds the pointer
    expect(guard.p.reach(f, 400, 300)).toMatchObject({ name: 'spin_recovery', x: 401 })
    const handle = hand('gear_handle_pull') // a family's member: followed by its own grip, worked as the family
    expect(handle.p.reach(f, 400, 300)).toMatchObject({ name: 'gear_handle', grip: 'gear_handle_pull', x: 412 })
    const looked = hand()
    looked.scope.pointer = { worked: null } // a control the pointer only rested on
    expect(looked.p.pick(f, 400, 300)).toBeNull()
    expect(source).toMatch(/pit_new_wheel\(pit_new\.fitted,pit_reach\(pit_new\.fitted,e\.clientX,e\.clientY\)/) // the wheel throws a switch too
  })

  it('drags the cockpit with the pointer on both axes, what it grabbed staying under it at any zoom', () => {
    const handler = /stage\.addEventListener\("pointermove",e=>\{ if\(pit_hand\)\{ station_move\(e\); return; \}\n\tif\(!dragging\) return;[\s\S]*?\}, \{ signal \}\);/.exec(source)?.[0].replace('if(pit_hand){ station_move(e); return; }', '') ?? ''
    const compose = /camera\.quaternion\.copy\(ownship\.q\)\.multiply\(_headq\.setFromAxisAngle\(_yaxis,head_az\)\)\.multiply\(_pitq\.setFromAxisAngle\(_zaxis,head_el\+PIT_REST\+pit_glance\(\)\)\)\.multiply\(CAMFIX\);/.exec(source)?.[0] ?? ''
    expect(handler, 'the drag handler').not.toBe('')
    expect(compose, 'the cockpit camera').not.toBe('')
    // the point at the middle of the view, seen through the cockpit camera as update_camera turns it, before and
    // after a drag: how many pixels it moves, on a 1280 by 761 view, at the cockpit's 58 degrees over the zoom, the eyes' glance below the head
    const drag = (zoom: number, el = 0) => new Function('THREE', 'zoom', 'el', `const D2R=Math.PI/180, HW=1280, HH=761; ${decl('const PIT_REST=')}${decl('const _headq=')}${decl('const CAMFIX=')}${decl('const PIT_GLANCE=')}${decl('function pit_glance(')}
      let dragging=true, head_drag=true, drag_x=640, drag_y=380, press_moved=0, head_az=0, head_el=el*D2R, cam_az=0, cam_el=0, move=null, gaze=1, view_zoom=zoom, pit_module=null;
      const latch=()=>{}, ownship={ q:new THREE.Quaternion() }, stage={ addEventListener:(type, f)=>{ move=f; } }, signal=null;
      const camera=new THREE.PerspectiveCamera(58/zoom, HW/HH, 0.01, 10), cockpit_cam=camera;
      ${handler}
      ${compose} camera.updateMatrixWorld(true);
      const grabbed=camera.getWorldDirection(new THREE.Vector3());
      const seen=()=>{ ${compose} camera.updateMatrixWorld(true); const p=grabbed.clone().project(camera); return [p.x*HW/2, -p.y*HH/2]; };
      return (dx, dy)=>{ const before=seen(); move({ clientX:drag_x+dx, clientY:drag_y+dy }); const after=seen(); return [after[0]-before[0], after[1]-before[1]]; };`)(THREE, zoom, el) as (dx: number, dy: number) => [number, number]
    expect(drag(1, 50)(20, 0)[0], 'looking up 33°, the eyes still glancing down').toBeCloseTo(20, 0)
    for (const zoom of [1, 4]) {
      const right = drag(zoom)(20, 0) // the pointer 20 px right: the point it grabbed goes with it
      expect(right[0], `${zoom}x right`).toBeCloseTo(20, 0)
      expect(Math.abs(right[1]), `${zoom}x right`).toBeLessThan(1)
      const down = drag(zoom)(0, 20) // and 20 px down
      expect(down[1], `${zoom}x down`).toBeCloseTo(20, 0)
      expect(Math.abs(down[0]), `${zoom}x down`).toBeLessThan(1)
    }
  })

  it('looks for the target as a click does, and a click reaches a display\'s picture only past the rings', () => {
    expect(top('pointer_draw')).toMatch(/const m=pit_pick\(pit_new\.fitted,pointer\.x,pointer\.y\); pointer\.mark=m; pointer\.held=m&&\{ name:m\.name, grip:m\.grip \}; \}\n\telse if\(s\[5\]!==pit_new\.pose\)\{[^\n]*\n[^\n]*\n\tconst r=pointer\.mark; if\(!r\) return;/)
    expect(top('pit_click')).toMatch(/const r=pit_reach\(f,e\.clientX,e\.clientY\);/) // f: pit_new.fitted
    expect(pit_click({ button: 0, clientX: 300, clientY: 200 }, true)).toEqual({ worked: [[true, 'ring', -1]], cast: 0 }) // the ring's control, and no picture under it
    expect(pit_click({ button: 0, clientX: 300, clientY: 200 }, false)).toEqual({ worked: [], cast: 1 }) // the TDC on the attack format and the grid (#30)
    expect(pit_click({ button: 2, clientX: 300, clientY: 200 }, false)).toEqual({ worked: [], cast: 0 }) // which the left button alone works
  })

  // NATOPS 2.12.4, 2.12.5.4.1 and figure 25-1: the altimeter's baro set knob, the height indicator's knob and its
  // push to test, and the attitude indicator's pull to cage knob and TEST switch sit on the panel outside their
  // dials. A click there works them and the pointer rings them; a dial works nothing, no ring reaching its centre.
  it('works and rings the standby instruments\' knobs where the model stands them, outside their dials', () => {
    const dials = points.cockpit.dials
    const knobs: [string, string, number, unknown[][], Record<string, number>?][] = [
      ['standby_altimeter_set', 'standby_altimeter', 1, [['baro', 1]]],
      ['radar_altimeter_set', 'radar_altitude', -1, [['index', -1]]],
      ['radar_altimeter_test', 'radar_altitude', 0, [['radalt.test', 0]]], // pushed for the test by the middle button, its knob's family (#338)
      ['standby_attitude_knob', 'standby_attitude', 1, [['sari.trim', 1]]],
      ['standby_attitude_cage', 'standby_attitude', 0, [['sari.cage', 0]]], // pulled to cage by the middle button
      ['standby_attitude_test', 'standby_attitude', -1, [['sari.test', 0]]],
    ]
    for (const [name, dial, d, calls, values] of knobs) {
      const centre = new THREE.Vector3(...dials[dial].centre)
      expect(grip(name).distanceTo(centre), `${name} outside its dial`).toBeGreaterThan(dials[dial].radius)
      expect(points.cockpit.grips[name].size, `${name} ringed small`).toBe('small')
      const pressed: unknown[][] = []
      click({ pit_press: (a: string, k: number) => { pressed.push([a, k]) }, sari_caged: () => false }, name, d, fitted(values, { [name]: 1 }))
      expect(pressed, name).toEqual(calls)
    }
    for (const [name, dial] of Object.entries(dials)) for (const [control, g] of Object.entries(points.cockpit.grips))
      expect(grip(control).distanceTo(new THREE.Vector3(...dial.centre)), `${control}'s ring over ${name}'s centre`).toBeGreaterThan(points.cockpit.sizes[g.size].radius)
    for (const fn of ['pit_click', 'pointer_draw']) expect(top(fn), fn).not.toMatch(/userData\.standby|userData\.radalt|u\.standby|u\.radalt|\.alt\.mesh|\.adi\.mesh/)
  })
})

// A click on a two-position control throws it to its other position whichever
// button it comes from (#122), so neither is a dead click at a stop; one of three
// or more steps a detent, the right button toward its next position by its sense
// (#308) and the left back, held at its stops. pit_new_click works the wired ones
// through their wires, cockpit.ts step moving them, against stand-ins for the
// state they set; the travel-only controls' state is lifted from engine.ts.
const travel = [/\nconst TRAVEL=\{[^\n]*\n[^\n]*\n/, /\nconst TRAVEL_REST=[^\n]*\n/, /\nconst thrown=\{\};[^\n]*\nfunction travel_at\([^\n]*\nfunction travel_press\([^\n]*\n/]
  .map((re) => re.exec(source)?.[0] ?? '')
const travelled = () => {
  if (!travel.every(Boolean)) throw new Error('the travel-only controls not found in engine.ts')
  return new Function(`const THREE={MathUtils:{clamp:(v,lo,hi)=>Math.min(hi,Math.max(lo,v))}}; ${travel.join('')} return { thrown, travel_at };`)() as { thrown: Record<string, number>; travel_at: (k: string) => number }
}
// Each wired two-position control, the game's state it sets, and where the game keeps it.
const FLIPPED: [string, () => Record<string, unknown>, (s: Record<string, unknown>) => unknown][] = [
  ['launch_bar_switch', () => ({ bar_switch: 'retract' }), (s) => s.bar_switch],
  ['recorder_source', () => ({ taping_source: 'hud' }), (s) => s.taping_source],
  ['spin_recovery', () => ({ spin_switch: 'norm' }), (s) => s.spin_switch],
  ['master_arm', () => ({ arms: { arm: false, sim: false }, armament }), (s) => (s.arms as { arm: boolean }).arm],
  ['landing_source', () => ({ uhf: { panel: { landing: 'ufc' } } }), (s) => (s.uhf as { panel: { landing: string } }).panel.landing],
  ['identification_master', () => ({ squawk: { master: 'normal' } }), (s) => (s.squawk as { master: string }).master],
  ['altitude_source', () => ({ alt_radar: false }), (s) => s.alt_radar],
  ['brake_skid', () => ({ antiskid: true }), (s) => s.antiskid],
  ['lights_landing', () => ({ exterior: { landing: false } }), (s) => (s.exterior as { landing: boolean }).landing],
  ['fuel_wing', () => ({ wing_inhibit: false }), (s) => s.wing_inhibit],
  ['generator_left', () => ({ electrics: { switches: [true, true] } }), (s) => (s.electrics as { switches: boolean[] }).switches.join()],
  ['symbology_mode', () => ({ hud_panel: { range: 'day' } }), (s) => (s.hud_panel as { range: string }).range],
  ['seat_safety', () => ({ seat_armed: true }), (s) => s.seat_armed],
  ['throttle_lights', () => ({ ownship: { lights: false } }), (s) => (s.ownship as { lights: boolean }).lights],
  ['auxiliary_power', () => ({ ...travelled() }), (s) => (s.travel_at as (k: string) => number)('apu')],
  ['avionics_cooling', () => ({ ...travelled() }), (s) => (s.travel_at as (k: string) => number)('avcool')],
]
// clicks: where the game holds the control before the first click and after each, -1 the left button and +1 the right.
function clicks(name: string, state: Record<string, unknown>, where: (s: Record<string, unknown>) => unknown, buttons: number[], sense = 1): unknown[] {
  const p = pit(state), f = fitted({}, { [name]: sense }), seen = [where(state)]
  for (const d of buttons) { expect(p.click(f, ring(name), d), `${name} ${d}`).toBe(true); seen.push(where(state)) }
  return seen
}

describe('the two-position controls (#122)', () => {
  it('are every control of two positions in the cockpit, whatever its kind, flipped by either button through its wire', () => {
    let two = 0
    for (const [name, c] of Object.entries(points.joints)) {
      if (!c.drive || c.smooth || c.momentary || c.flown) continue
      const n = c.positions ?? 2
      if (n === 2) { two++; expect([cockpit.step(c, 0, -1), cockpit.step(c, 1, 1), cockpit.step(c, 0, 1), cockpit.step(c, 1, -1)], name).toEqual([1, 0, 1, 0]) }
      else expect([cockpit.step(c, 0, -1), cockpit.step(c, n - 1, 1)], name).toEqual([0, n - 1]) // held at its stops
    }
    expect(two).toBeGreaterThan(50)
    expect(source).toMatch(/if\(w\?\.read&&w\.set\)\{ w\.set\(pit_step\(c,w\.read\(\),d\*\(f\.sense\[r\.name\]\?\?1\)\)\); return true; \}/) // the game moved from where it stands, not from where the cockpit last showed it
  })

  it('flip on either button, there and back', () => {
    for (const [name, state, where] of FLIPPED) {
      expect(points.joints[name].positions, name).toBe(2)
      const [rest, ...after] = clicks(name, state(), where, [-1, -1, 1, 1])
      const other = after[0]
      expect(other, name).not.toEqual(rest)
      expect(after, name).toEqual([other, rest, other, rest])
    }
  })

  it('leave a control of three or more positions stepping by button, the right toward its next position by its sense and the left back', () => {
    expect(points.joints.engine_crank.positions).toBe(3)
    const crank = (buttons: number[], sense: number) => clicks('engine_crank', { ...travelled() }, (s) => (s.travel_at as (k: string) => number)('crank'), buttons, sense)
    expect(crank([1, 1, -1, -1, -1], 1)).toEqual([1, 2, 2, 1, 0, 0]) // ENG CRANK: from its rest, against both stops
    expect(crank([1, 1, -1, -1, -1], -1)).toEqual([1, 0, 0, 1, 2, 2]) // its positions running the other way
  })
})

// A switch that springs back and that the game does not read (the HDG and CRS switches beside the AMPCD, its four
// rockers) is moved by a notch of the wheel as by a click: a position toward the notch by its sense, the game told
// where, and let go back to its rest.
describe('the sprung switches the game does not read, under the wheel', () => {
  const SPRUNG = ['heading_set', 'course_set', 'display_centre_range', 'display_centre_symbology', 'display_centre_gain', 'display_centre_contrast']
  it('are centred and sprung both ways', () => {
    for (const name of SPRUNG) expect(points.joints[name], name).toMatchObject({ positions: 3, rest: 1, springs: [0, 2] })
  })

  it('slew the heading and the course a click a notch, away clockwise by the switch\'s sense, and spring back', () => {
    for (const [name, which] of [['heading_set', 'heading'], ['course_set', 'course']]) {
      const drive = points.joints[name].drive!
      for (const [n, sense, d] of [[1, 1, 1], [-2, 1, -1], [1, -1, -1]]) {
        const slewed: unknown[][] = [], thrown: number[] = []
        const f = fitted({}, { [name]: sense })
        const scope = { set_press: (...a: unknown[]) => slewed.push(a), setTimeout: (go: () => void) => { thrown.push(f.values[drive]); go() } }
        expect(pit(scope).wheel(f, ring(name), n), `${name} ${n}`).toBe(true)
        expect(slewed, `${name} ${n} ${sense}`).toEqual([[which, d]])
        expect(thrown, `${name} ${n} ${sense}`).toEqual([d > 0 ? 2 : 0]) // posed thrown until its spring lets go
        expect([f.values[drive], f.held], `${name} ${n}`).toEqual([1, null])
      }
    }
  })

  it('press the AMPCD\'s rockers, the wired ones setting the display, and spring every one back', () => {
    const displays = { center: { mode: 'day' } }, pressed: unknown[][] = []
    const scope = { displays, display_press: (...a: unknown[]) => pressed.push(a) }
    const f = fitted({}, { display_centre_range: -1, display_centre_contrast: -1 })
    expect(pit(scope).wheel(f, ring('display_centre_range'), 1)).toBe(true) // to its first position: the NGT end pressed in, the night range
    expect(displays.center.mode).toBe('night')
    expect(pit(scope).wheel(f, ring('display_centre_contrast'), 1)).toBe(true) // away: its upper end, more contrast
    expect(pressed).toEqual([['center', 'contrast', 1]])
    for (const name of ['display_centre_symbology', 'display_centre_gain']) expect(pit(scope).wheel(f, ring(name), 1), name).toBe(true)
    for (const name of SPRUNG) expect(f.values[points.joints[name].drive!], name).toBe(1)
    expect(f.held).toBe(null)
  })
})

// The seat's bucket (2.15.3.12, #336): its position switch runs the motor a
// second a click, up with the right button and down with the left, held at the
// travel's ends; the switch stands thrown while the motor runs; the bucket's
// joint reads where the motor has it; and the eye rides the bucket, coming to
// rest once at each new height for the HUD to be fitted afresh.
const seat = source.slice(source.indexOf('\nconst SEAT_RATE='), source.indexOf('\n// check_seat:'))
function motor(scope: { lift: number; aim: number; fit: number }) {
  if (!seat.includes('function seat_move(')) throw new Error('seat_move not found in engine.ts')
  const text = ts.transpileModule(seat, { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText
  return new Function('PIT_NEW_POINTS', 'state', `${text}
    seat_lift=state.lift; seat_aim=state.aim; seat_fit=state.fit;
    return { move:(g,dt)=>{ const r=seat_move(g,dt); state.lift=seat_lift; return r; }, rise:seat_rise, rate:SEAT_RATE, run:SEAT_RUN };`)(points, scope) as { move: (g: { userData: Record<string, { x: number; y: number }> }, dt: number) => boolean; rise: () => number; rate: number; run: number }
}

describe('the seat\'s height', () => {
  it('runs the bucket a second\'s travel a click, up with the right button, down with the left, held at its ends', () => {
    const scope: Record<string, unknown> = { seat_lift: 0, seat_aim: 0 }, w = pit(scope).wires
    const { rate, run } = motor({ lift: 0, aim: 0, fit: 0 })
    expect(rate * run).toBeGreaterThan(0)
    scope.SEAT_RATE = rate
    scope.SEAT_RUN = run
    w.seat_height.act!(1)
    expect(scope.seat_aim).toBeCloseTo(rate * run)
    expect(w.seat_height.read!()).toBe(1) // thrown up while the motor runs
    scope.seat_lift = scope.seat_aim
    expect(w.seat_height.read!()).toBe(0) // and back to the middle at rest
    w.seat_height.act!(-1)
    expect(scope.seat_aim).toBeCloseTo(0)
    expect(w.seat_height.read!()).toBe(-1)
    scope.seat_lift = 0.9
    w.seat_height.act!(1)
    expect(scope.seat_aim).toBe(1)
    scope.seat_lift = -0.95
    w.seat_height.act!(-1)
    expect(scope.seat_aim).toBe(-1)
    scope.seat_lift = 0.4
    expect(w.seat_bucket.read!()).toBe(0.4)
    expect(points.joints.seat_bucket.flown).toBe(true)
    expect(points.joints.seat_bucket.drive).toBe('cockpit.seat_bucket')
  })

  it('moves the bucket at the motor\'s rate toward its aim and stands the eye on it, at rest once at each new height', () => {
    const state = { lift: 0, aim: 1, fit: 0 }, m = motor(state)
    const rise = m.rise()
    const keys = points.joints.seat_bucket.keys!
    expect(rise).toBeCloseTo(keys[keys.length - 1][1])
    expect(rise).toBeGreaterThan(0.07)
    const g = { userData: { design: { x: 5, y: 1.25 }, eye: { x: 5, y: 1.25 } } }
    expect(m.move(g, 1)).toBe(false) // under way
    expect(state.lift).toBeCloseTo(m.rate)
    expect(g.userData.eye.y).toBeCloseTo(1.25 + m.rate * rise)
    for (let i = 0; i < 10; i++) m.move(g, 1)
    expect(state.lift).toBe(1) // held at the top
    expect(g.userData.eye.y).toBeCloseTo(1.25 + rise)
    expect(g.userData.design.y).toBe(1.25) // the design eye kept
    const rest = { lift: 1, aim: 1, fit: 0 }, n = motor(rest)
    expect(n.move(g, 0.1)).toBe(true) // come to rest where the HUD was not fitted from
    const fitted = { lift: 1, aim: 1, fit: 1 }
    expect(motor(fitted).move(g, 0.1)).toBe(false) // and not again once fitted there
    expect(source).toMatch(/if\(seat_move\(ownship\.group,[^\n]*?\)\)\{ seat_fit=seat_lift; pit_hud\(\); \} seat_clock=glance;/) // the HUD refitted where the seat stops
    expect(source).toMatch(/g\.userData\.design=\{ \.\.\.g\.userData\.eye \}/) // the design eye kept beside the eye
    expect(source.match(/seat_lift=seat_aim=SEAT_START;/g)?.length).toBe(2) // a new life starts with the bucket where a flight does
  })

  // A flight starts with the bucket at the middle of its travel, the eye on the design eye, from where the
  // glareshield leaves the FIRE and MASTER CAUTION lights in sight (the user's choice, 2026-12-24). The HUD is
  // fitted from there as the cockpit loads (pit_faces), so the seat asks for no other fitting.
  it('starts a flight with the bucket at its middle, the eye on the design eye', () => {
    const text = ts.transpileModule(seat, { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText
    const start = new Function('PIT_NEW_POINTS', `${text}
      const g={ userData:{ design:{ x:5, y:1.25 }, eye:{ x:5, y:1.25 } } }, stopped=seat_move(g,0);
      return { lift:seat_lift, aim:seat_aim, eye:g.userData.eye.y, design:g.userData.design.y, stopped, rise:seat_rise() };`)(points) as Record<string, number | boolean>
    expect(start.lift).toBe(0)
    expect(start.aim).toBe(start.lift) // at rest
    expect(start.eye).toBe(1.25) // the design eye
    expect(start.design).toBe(1.25)
    expect(start.stopped).toBe(false) // where the HUD was fitted from
  })

  // The cockpit pass runs the seat's motor after the camera is placed, so the camera stands the eye on the seat
  // itself: the first frame after the cockpit loaded, at the design eye, was drawn a third of the rise low.
  it('places the cockpit camera from the eye standing on the seat where it is, before the cockpit pass first runs it', () => {
    const text = ts.transpileModule(seat, { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText
    const stood = new Function('PIT_NEW_POINTS', `${text}
      const g={ userData:{ design:{ x:5, y:1.25 }, eye:{ x:5, y:1.25 } } }; seat_lift=1/3; seat_stand(g);
      return { eye:g.userData.eye.y, rise:seat_rise(), lift:seat_lift };`)(points) as Record<string, number>
    expect(stood.eye).toBeCloseTo(1.25 + stood.lift * stood.rise)
    expect(stood.eye).toBeGreaterThan(1.25 + 0.02)
    expect(source).toMatch(/\n\telse if\(cfg\.view==="cockpit"\)\{ seat_stand\(ownship\.group\);[^\n]*\n\t\tconst at=ownship\.group\.userData\.eye\|\|DESIGN_EYE;/)
  })

  // The jet is readied to be drawn from its seat before the cockpit view first shows it, not on that view's first
  // frame, which compiling its programs, using each once and uploading its images stopped for seconds (#22). Its
  // cockpit's attaching marks it; it is readied once, on the first frame flown outside that view with its exterior
  // loaded and its lights made, before the frame's passes. Its glass and glows (pit_glazing_attach) are laid with it.
  it('readies the jet for the cockpit view once, on its first frame flown outside it with its lights made', () => {
    expect(source).toMatch(/\n\tg\.userData\.pitnew=\[root\]; layer_own_group\(g\); airframe_show\(g,true\);\n\tpit_faces\(\); pit_glazing_attach\(g\); pit_new\.warm=true; \}\n/)
    expect(source).toMatch(/\n\tpit_ready\(pit\); if\(pit\) pit_new_pose\(\);\n\tcamera\.layers\.set\(0\); if\(!pit\) camera\.layers\.enable\(LAYER_OWN\);\n/) // before the world's passes
    const start = source.indexOf('\nfunction pit_ready('), lit = source.indexOf('\nfunction pit_lit(')
    expect(start).toBeGreaterThan(0)
    expect(lit).toBeGreaterThan(start)
    const text = ts.transpileModule(source.slice(start, source.indexOf('\n// ', lit)), { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText
    type State = { pit?: boolean; running?: boolean; exterior?: boolean; flood?: boolean; gun?: boolean; warm?: boolean; linking?: unknown[] }
    const ready = (o: State, frames = 1) => {
      const pit_new = { warm: o.warm ?? true, linking: o.linking ?? [] }, calls: string[] = []
      const ownship = { group: { userData: o.exterior === false ? {} : { exterior: {} } }, gun: o.gun === false ? undefined : {} }
      const drawn = [{ maps: ['paint', 'panel'] }, { maps: ['panel'] }], renderer = { initTexture: (t: string) => calls.push(`upload ${t}`) }
      for (let i = 0; i < frames; i++)
        new Function('pit_new', 'running', 'ownship', 'cockpit_flood', 'pit_warm', 'pit_link', 'material_images', 'renderer', `${text}; pit_ready(${!!o.pit});`)(
          pit_new, o.running ?? true, ownship, o.flood === false ? null : {}, () => { calls.push('warm'); return new Set(drawn) }, () => calls.push('link'),
          (m: { maps: string[] }) => new Set(m.maps), renderer)
      return { calls, warm: pit_new.warm }
    }
    expect(ready({}, 3)).toEqual({ calls: ['warm', 'upload paint', 'upload panel', 'upload panel'], warm: false }) // once, and the images of what it draws uploaded
    for (const o of [{ pit: true }, { running: false }, { exterior: false }, { flood: false }, { gun: false }, { warm: false }] as State[])
      expect(ready(o).calls, JSON.stringify(o)).toEqual([]) // in the view, paused, its exterior loading, its lights not made, or done
    expect(ready({ warm: false, linking: [{}] }).calls).toEqual(['link']) // its programs used as they finish linking
    expect(ready({ warm: false, linking: [] }).calls).toEqual([])
  })

  // Each pass of the cockpit view's first frames is compiled as it will draw the jet: three keys a program by the
  // lights it gathers (a target scene's, then again the compiled object's, each on the camera's layers), the clipping
  // planes the last render took and the render target, and compiles every material under the object it is handed,
  // shown or not. The jet is shown as the cockpit view shows it, and only the meshes a pass draws are compiled.
  it('compiles each pass of the cockpit view as it draws the jet, under its lights, planes and target', () => {
    const start = source.indexOf('\nconst pit_blank='), seen = source.indexOf('\nfunction airframe_seen(')
    expect(start).toBeGreaterThan(0)
    expect(seen).toBeGreaterThan(0)
    const text = ['\nconst pit_blank=', '\nfunction airframe_seen(', '\nfunction seat_lamps('].map((head) => { const at = source.indexOf(head); return source.slice(at, head === '\nconst pit_blank=' ? source.indexOf('\n// pit_link', at) : source.indexOf('\n// ', at + 1)) }).join('\n')
    const code = ts.transpileModule(text, { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText
    const OWN = 1, MIRROR = 2
    const warm = (o: { shadows: boolean; mirrors: boolean; clouds: boolean }) => {
      const scene = new THREE.Scene(), sun = new THREE.DirectionalLight(), pit_sun = new THREE.DirectionalLight(), sky = new THREE.HemisphereLight()
      for (const l of [sun, pit_sun, sky]) l.layers.enableAll()
      pit_sun.visible = false
      const flood = new THREE.PointLight(), gunlight = new THREE.PointLight(), emergency = new THREE.SpotLight()
      flood.layers.set(OWN); gunlight.layers.set(OWN); emergency.layers.enableAll()
      flood.visible = gunlight.visible = false // out of the scene but from the seat (seat_lamps)
      const reflected = new THREE.Group(); reflected.visible = false // the seat's glass, laid among the airframe
      const mesh = (name: string, layers: number[], material: THREE.Material | THREE.Material[]) => { const m = new THREE.Mesh(new THREE.BoxGeometry(), material); m.name = name; m.layers.disableAll(); for (const l of layers) m.layers.enable(l); return m }
      const image = () => { const t = new THREE.Texture({ width: 1, height: 1 } as unknown as HTMLImageElement); t.needsUpdate = true; return t } // each with an image to upload
      const map = image(), emissive = image(), shared = image(), rough = image(), hot = image()
      const exterior = new THREE.MeshStandardMaterial({ map }), stand = new THREE.MeshStandardMaterial({ map: rough }), pane = new THREE.MeshStandardMaterial(), burner = new THREE.MeshStandardMaterial({ map: hot })
      const panel = new THREE.MeshStandardMaterial({ emissiveMap: emissive }), seat = new THREE.MeshBasicMaterial({ map: shared }), lod = new THREE.MeshStandardMaterial(), world = new THREE.MeshStandardMaterial()
      const glass = new THREE.MeshStandardMaterial(), live = new THREE.ShaderMaterial(), glow = new THREE.MeshBasicMaterial()
      pane.userData.pane = true
      const g = new THREE.Group(), body = new THREE.Group(), root = new THREE.Group(), before = new THREE.Group(), after = new THREE.Group()
      const wing = mesh('wing', [OWN, MIRROR], exterior), nose = mesh('nose', [OWN, MIRROR], stand), canopy = mesh('canopy', [OWN, MIRROR], pane), flame = mesh('burner', [OWN, MIRROR], burner)
      nose.userData.simple = true; flame.visible = false // the simple stand-in the cockpit replaces; a part the jet hides
      const face = mesh('mirror_face', [OWN, MIRROR], glass)
      body.add(wing, nose, canopy, flame, mesh('distant', [0], lod))
      g.add(flood, gunlight, body, root)
      const lamp = mesh('lamp', [OWN, MIRROR], glow), box = new THREE.Group()
      lamp.visible = box.visible = false // a lamp shown as it lights, in a group hidden too
      box.add(lamp)
      root.add(emergency, mesh('panel', [OWN, MIRROR], [panel, seat]), mesh('pedestal', [OWN], seat), face, box)
      g.userData = { player: true, exterior: { object: body, airframe: [wing, nose, canopy] }, pitnew: [root, reflected] }
      scene.add(sun, pit_sun, sky, before, g, mesh('ground', [0], world), after)
      g.visible = root.visible = false // the HUD view: the jet and its cockpit hidden, its stand-ins and panes shown
      const cockpit_cam = new THREE.PerspectiveCamera(), glare_view = new THREE.Camera(), piece = new THREE.PerspectiveCamera()
      cockpit_cam.layers.set(OWN); piece.layers.set(0)
      const sharp = { mask: new THREE.Scene(), copy: new THREE.Scene(), lift: new THREE.Scene() }, marker = new THREE.MeshBasicMaterial(), copier = new THREE.ShaderMaterial(), raiser = new THREE.ShaderMaterial()
      const cover = new Cover(), shroud = new Shroud(), meter = { name: 'meter' } // the eye's meter's target (eye_view)
      sharp.lift.add(new THREE.Mesh(new THREE.PlaneGeometry(), raiser))
      sharp.mask.add(new THREE.Mesh(new THREE.PlaneGeometry(), marker)); sharp.copy.add(new THREE.Mesh(new THREE.PlaneGeometry(), copier))
      const jets = [{ name: 'jet0' }, { name: 'jet1' }], held = { name: 'held' }, given = [new THREE.Plane()], log: string[] = [], uploaded: unknown[] = []
      const programs: { name: string }[] = [{ name: 'old' }]
      const mirror = { pieces: o.mirrors ? [{}, {}] : [], piece, jets }
      type Pass = { scene: string; camera: unknown; layers: number; into: unknown; planes: number; lights: THREE.Light[]; materials: THREE.Material[]; suns: boolean[]; shown: boolean[]; standing: boolean }
      const passes: Pass[] = []
      let into: unknown = held, planes = -1
      const renderer = {
        clippingPlanes: given, autoClear: true, info: { programs },
        getRenderTarget: () => into, setRenderTarget: (t: unknown) => { into = t },
        render: (s: THREE.Scene, camera: THREE.Camera) => { expect(s.children.length).toBe(0); expect(renderer.autoClear).toBe(false); expect(camera).toBeTruthy(); planes = renderer.clippingPlanes.length },
        compile: (object: THREE.Object3D, camera: THREE.Camera, target: THREE.Object3D | null) => {
          const lights: THREE.Light[] = [], materials: THREE.Material[] = [], scope = target ?? object
          const gather = (x: THREE.Object3D) => x.traverseVisible((l) => { if ((l as THREE.Light).isLight && l.layers.test(camera.layers)) lights.push(l as THREE.Light) })
          gather(scope)
          if (scope !== object) gather(object)
          object.traverse((x) => { const m = (x as THREE.Mesh).material; if (m) materials.push(...[m].flat()) })
          passes.push({ scene: object === sharp.mask ? 'mask' : object === sharp.copy ? 'copy' : object === sharp.lift ? 'lift' : object === cover.scene ? 'cover' : object === shroud.quad ? 'shroud' : target === scene ? 'jet' : '?', camera, layers: camera.layers.mask, into, planes, lights, materials, suns: [sun.visible, pit_sun.visible], shown: [g.visible, root.visible, body.visible, wing.visible, nose.visible, canopy.visible], standing: scene.children.includes(g) })
          programs.push({ name: `made${passes.length}` })
          return new Set(materials)
        },
      }
      const pit_new = { root, linking: [] as unknown[] }
      const made = new Function('THREE', 'renderer', 'scene', 'ownship', 'pit_new', 'cockpit_cam', 'glare_view', 'sun', 'pit_sun', 'cfg', 'MIRRORS_OFF', 'mirror_live', 'mirror', 'mirror_targets', 'LAYER_MIRROR', 'mirror_face_material', 'sharp_stand', 'sharp', 'eye_view', 'cockpit_flood', 'chart_light', 'console_lights', 'cover', 'shroud', 'cloud_active',
        `${code}; return { drawn: pit_warm(), material_images };`)(THREE, renderer, scene, { group: g, gun: { light: gunlight } }, pit_new, cockpit_cam, glare_view, sun, pit_sun, { shadows: o.shadows, effects_quality: 2, view: 'hud' }, false,
        (view: string, effects: number) => { log.push(`live ${view} ${effects}`); return true }, mirror, () => log.push('targets'), MIRROR,
        (on: boolean) => { log.push(`faces ${on}`); face.material = on ? live : glass }, () => log.push(`stand ${passes.length}`), sharp, () => meter, flood, null, null, cover, shroud, () => o.clouds) as { drawn: Set<THREE.Material>; material_images: (m: THREE.Material) => Set<THREE.Texture> }
      for (const m of made.drawn) uploaded.push(...made.material_images(m)) // as its caller uploads them
      return { passes, log, renderer, held, given, scene, g, root, body, wing, nose, canopy, flame, lamp, glow, sun, pit_sun, sky, flood, reflected, gunlight, emergency, face, glass, live, exterior, panel, seat, marker, copier, raiser, cover, pedestal: root.getObjectByName('pedestal') as THREE.Mesh, cockpit_cam, glare_view, piece, jets, programs, pit_new, uploaded, meter, drawn: made.drawn, textures: [map, emissive, shared] }
    }
    for (const shadows of [true, false]) for (const mirrors of [true, false]) {
      const clouds = shadows !== mirrors, w = warm({ shadows, mirrors, clouds }), label = `shadows ${shadows} mirrors ${mirrors}`
      const jet = w.passes.filter((p) => p.scene === 'jet'), sharp = w.passes.filter((p) => p.scene !== 'jet')
      expect(w.passes.map((p) => p.scene), label).toEqual([...(mirrors ? ['jet', 'jet', 'jet', 'jet', 'jet'] : ['jet', 'jet']), 'mask', 'copy', 'lift', 'cover', ...(clouds ? ['cover', 'shroud'] : [])])
      for (const p of w.passes) {
        expect(new Set(p.lights).size, label).toBe(p.lights.length) // each light counted once
        expect(p.shown, label).toEqual([true, true, true, true, false, false]) // shown as the cockpit view shows it: its cockpit, not the stand-in or the pane
        expect(p.standing, label).toBe(false) // out of the scene's children, or its lights would count twice
      }
      if (mirrors) for (const [k, p] of jet.slice(0, 2).entries()) {
        expect([p.camera, p.layers, p.into, p.planes], label).toEqual([w.piece, 1 << MIRROR, w.jets[0], 1]) // the mirrors' camera on their layer, into their target, cut by one plane
        expect(new Set(p.materials), label).toEqual(new Set([w.exterior, w.panel, w.seat, w.glow, k === 0 ? w.glass : w.live])) // the meshes it can draw, the faces glass, then live
        expect(new Set(p.lights), label).toEqual(new Set([w.sun, w.sky, w.emergency])) // the world's sun before the cockpit's swaps in
      }
      const pits = jet.slice(mirrors ? 2 : 0, -1) // the faces live, then their glass, which the view shows until its first reflection stands
      expect(pits.length, label).toBe(mirrors ? 2 : 1)
      for (const [k, pit] of pits.entries()) {
        expect([pit.camera, pit.into, pit.planes], label).toEqual([w.cockpit_cam, null, 0]) // keyed as the canvas, as frame_target is; no planes
        expect(new Set(pit.materials), label).toEqual(new Set([w.exterior, w.panel, w.seat, w.glow, mirrors && k === 0 ? w.live : w.glass])) // the cockpit's every mesh, its lamps unlit too; never a part the jet hides, the distant stage or the world
      }
      const meter = jet[jet.length - 1] // and into the eye's meter (eye_meter), the faces under their glass
      expect([meter.camera, meter.into, meter.planes], label).toEqual([w.cockpit_cam, w.meter, 0])
      expect(new Set(meter.materials), label).toEqual(new Set([w.exterior, w.panel, w.seat, w.glow, w.glass]))
      for (const pit of [...pits, meter]) {
        expect(pit.suns, label).toEqual([false, true]) // the cockpit's own sun, whatever the shadows setting (pit_new_light)
        expect(new Set(pit.lights), label).toEqual(new Set([w.pit_sun, w.sky, w.flood, w.gunlight, w.emergency]))
      }
      expect(sharp.slice(0, 3).map((p) => [p.camera, p.into, p.planes, p.materials]), label).toEqual([[w.cockpit_cam, null, 0, [w.marker]], [w.glare_view, null, 0, [w.copier]], [w.glare_view, null, 0, [w.raiser]]]) // sharp_pass's stencil and copy, and sharp_lift's
      expect([sharp[3].camera, sharp[3].into, sharp[3].materials.map((m) => m.name)], label).toEqual([w.cockpit_cam, null, ['cover', 'cover', 'cover']])
      if (clouds) expect(sharp.slice(4).map((p) => [p.camera, p.into, p.materials.length]), label).toEqual([[w.cockpit_cam, w.meter, 3], [w.glare_view, w.meter, 1]]) // the outline the clouds stop at and its narrowing (cover_shroud), into a target, which keys their programs apart from the canvas's
      expect(w.cover.scene.children.map((c) => (c as THREE.Mesh).geometry), label).toEqual([w.wing, w.pedestal, w.face].map((o) => o.geometry)) // the solid parts' stand-ins (cover_ready): not the panel, which wears two finishes, nor what the jet hides
      expect(w.log, label).toEqual(mirrors ? ['live cockpit 2', 'targets', 'faces true', 'faces false', `stand 5`, 'faces false'] : ['live cockpit 2', 'stand 2'])
      expect([w.scene.children.indexOf(w.g), w.g.visible, w.root.visible, w.body.visible, w.wing.visible, w.nose.visible, w.canopy.visible, w.flame.visible, w.sun.visible, w.pit_sun.visible, w.face.material], label)
        .toEqual([4, false, false, true, true, true, true, false, true, false, w.glass]) // all put back
      expect([w.lamp.visible, w.flood.visible, w.gunlight.visible, w.reflected.visible], label).toEqual([false, false, false, false])
      expect([w.renderer.getRenderTarget(), w.renderer.clippingPlanes, w.renderer.autoClear], label).toEqual([w.held, w.given, true])
      expect(w.pit_new.linking.map((p) => (p as { name: string }).name), label).toEqual(w.programs.slice(1).map((p) => p.name)) // the programs it made, to be used once
      expect(w.drawn, label).toEqual(new Set(w.passes.flatMap((p) => p.materials))) // the materials its passes draw
      expect(new Set(w.uploaded), label).toEqual(new Set(w.textures)) // the images of what it draws, not of what it hides
    }
  })

  // The images uploaded before the first frame draws are those three would upload: a material's maps and its
  // uniforms' textures, once each has its image (a texture's version counts its updates); never a render target's,
  // which three allocates as it draws into it, nor an image still decoding.
  it('lists the images a material draws that three uploads', () => {
    const start = source.indexOf('\nfunction material_images(')
    expect(start).toBeGreaterThan(0)
    const text = ts.transpileModule(source.slice(start, source.indexOf('\n// ', start + 1)), { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText
    const images = new Function(`${text}; return material_images;`)() as (m: object) => Set<THREE.Texture>
    const image = (picture: object = { width: 1, height: 1 }) => { const t = new THREE.Texture(picture as HTMLImageElement); t.needsUpdate = true; return t }
    const map = image(), emissive = image(), uniform = image(), decoding = image({ width: 1, height: 1, complete: false }), decoded = image({ width: 1, height: 1, complete: true })
    const empty = new THREE.Texture({ width: 1, height: 1 } as unknown as HTMLImageElement), target = new THREE.WebGLRenderTarget(1, 1).texture // an image never flagged for upload, which three leaves alone
    target.needsUpdate = true
    const standard = new THREE.MeshStandardMaterial({ map, emissiveMap: emissive, roughnessMap: empty, normalMap: decoding, aoMap: decoded })
    expect(images(standard)).toEqual(new Set([map, emissive, decoded]))
    const shader = new THREE.ShaderMaterial({ uniforms: { u_map: { value: uniform }, u_target: { value: target }, u_scale: { value: 2 }, u_none: { value: null } } })
    expect(images(shader)).toEqual(new Set([uniform]))
  })

  // Each program the warm made is used once as it finishes linking, before a frame draws with it: its first use
  // reads back its link log and uniforms, calls that wait on every command before them.
  it('uses each program that readied the jet once, as it finishes linking', () => {
    const start = source.indexOf('\nfunction pit_link(')
    expect(start).toBeGreaterThan(0)
    const text = ts.transpileModule(source.slice(start, source.indexOf('\n// ', start + 1)), { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText
    const used: string[] = []
    const program = (name: string, ready: boolean) => ({ name, isReady: () => ready, getUniforms: () => used.push(`${name} uniforms`), getAttributes: () => used.push(`${name} attributes`) })
    const linked = program('linked', true), linking = program('linking', false), gone = program('gone', true)
    const pit_new = { linking: [linked, linking, gone] }
    new Function('renderer', 'pit_new', `${text}; pit_link();`)({ info: { programs: [linked, linking] } }, pit_new)
    expect(used).toEqual(['linked uniforms', 'linked attributes']) // the linked one used; the one the renderer let go passed over
    expect(pit_new.linking).toEqual([linking]) // the one still linking kept for a later frame
  })

  // From the top of the bucket's travel the eye stands above the combiner's top, and from the bottom the housing
  // cuts the glass above the eye: a field taken from there is negative, the symbols' scale with it, and the HUD's
  // arcs throw. The window is the build's (cockpit.window, a row each for eyes up the seat's travel), read between
  // its rows and held past its ends; pit_hud casts no sight line of its own, which stopped the cockpit view's first
  // frame for seconds (#22).
  it('keeps the HUD\'s field the design eye\'s, its window following the seat', () => {
    const start = source.indexOf('\nfunction pit_hud(){')
    const text = ts.transpileModule(source.slice(start, source.indexOf('\n// ', start + 1)), { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText
    const cockpit = (points as unknown as { cockpit: { eye: number[]; combiner: number[][][]; window: { rise: number; floor: number; side: number }[] } }).cockpit
    const rows = cockpit.window, [x, y] = cockpit.eye
    const fit = (rise: number, given: unknown = points) => {
      const group = new THREE.Group(), root = new THREE.Group(); group.add(root)
      group.userData = { design: { x, y }, eye: { x, y: y + rise } }
      new Function('THREE', 'ownship', 'PIT_NEW_POINTS', 'pit_new', `const D2R=Math.PI/180; ${text}; pit_hud();`)(THREE, { group }, given, { root })
      return group.userData as { glass: { hw: number; field: { top: number; floor: number; side: number } }; outline: number[][] }
    }
    expect(start).toBeGreaterThan(0)
    const floor = (u: { outline: number[][] }) => Math.min(...u.outline.map((p) => p[1])), side = (u: { outline: number[][] }) => Math.max(...u.outline.map((p) => Math.abs(p[0])))
    const middle = fit(0), at = rows.findIndex((r) => r.rise === 0)
    expect(at).toBeGreaterThan(0)
    expect(floor(middle)).toBeCloseTo(rows[at].floor, 6) // the design eye's row
    expect(side(middle)).toBeCloseTo(rows[at].side, 6)
    expect(rows[at].side).toBeLessThan(middle.glass.hw) // the frame cuts the glass's sides there
    for (const r of rows) {
      const u = fit(r.rise)
      expect(floor(u), `${r.rise}`).toBeCloseTo(r.floor, 6) // each row's own
      expect(side(u), `${r.rise}`).toBeCloseTo(r.side, 6)
    }
    const a = rows[at - 1], b = rows[at], half = fit((a.rise + b.rise) / 2)
    expect(floor(half)).toBeCloseTo((a.floor + b.floor) / 2, 6) // read between the rows
    expect(side(half)).toBeCloseTo((a.side + b.side) / 2, 6)
    expect(floor(fit(rows[0].rise - 0.05))).toBeCloseTo(rows[0].floor, 6) // and held past the travel's ends
    expect(side(fit(rows[0].rise - 0.05))).toBeCloseTo(rows[0].side, 6)
    expect(side(fit(rows[0].rise))).toBeLessThan(side(middle) - 0.003) // from lower down the frame cuts more of the glass's sides
    const housed = JSON.parse(JSON.stringify(points)) // the glass shows to its foot from every height: a housing that hid more of it from lower down
    housed.cockpit.window.forEach((r: { floor: number }, k: number) => { r.floor += 0.01 * Math.max(0, at - k) })
    expect(floor(fit(rows[0].rise, housed))).toBeCloseTo(rows[0].floor + 0.01 * at, 6)
    expect(floor(fit((a.rise + b.rise) / 2, housed))).toBeCloseTo((a.floor + b.floor) / 2 + 0.005, 6)
    for (const lift of [rows[0].rise, rows[at + 2].rise, rows[rows.length - 1].rise])
      for (const k of ['top', 'floor', 'side'] as const) {
        expect(middle.glass.field[k]).toBeGreaterThan(0)
        expect(fit(lift).glass.field[k], `${lift} ${k}`).toBeCloseTo(middle.glass.field[k], 6) // the scale the design eye's at every height
      }
    const bare = JSON.parse(JSON.stringify(points)); delete bare.cockpit.window
    expect(fit(0, bare).glass).toBeUndefined() // a cockpit without the build's window: no fit
  })
})

// The flight's first frame is readied behind the loading screen, once every asset is in: its programs made in each
// of its passes with their compiles and links held back, then each loading frame spends WARM_BUDGET compiling,
// linking and using them one at a time, then uploading their images. Left to the first frame, the work held the
// game for 6-13 s on the loading screen; issued at once, the links ran one after another all the same and their
// first use waited 3.6 s for all of them.
describe('the flight\'s first frame, readied behind the loading screen', () => {
  const heads = ['\n// ', '\nfunction ', '\nconst ', '\nif(']
  const lift = (name: string) => {
    const start = source.indexOf(`\nfunction ${name}(`)
    expect(start, name).toBeGreaterThan(0)
    const end = Math.min(...heads.map((h) => { const at = source.indexOf(h, start + 1); return at < 0 ? Infinity : at }))
    return ts.transpileModule(source.slice(start, end), { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText
  }
  const budget = Number(/\nconst WARM_BUDGET=(\d+);/.exec(source)?.[1])
  const fresh = () => ({ begun: false, core: true, programs: [] as unknown[], images: [] as unknown[], made: 0, pictures: 0 })

  it('holds back the compiles, links and shader deletions of the programs it makes, and issues each program\'s at its first use in three\'s order', () => {
    class Context { log: string[] = []
      compileShader(s: string) { this.log.push(`compile ${s}`) }
      attachShader(p: string, s: string) { this.log.push(`attach ${p} ${s}`) }
      linkProgram(p: string) { this.log.push(`link ${p}`) }
      deleteShader(s: string) { this.log.push(`delete ${s}`) } }
    type Program = { program: string; getUniforms: () => unknown; getAttributes: () => unknown; isReady: () => unknown; destroy: () => unknown }
    const gl = new Context(), programs: Program[] = []
    const build = (n: number) => { // as three's WebGLShader and WebGLProgram make one
      gl.compileShader(`v${n}`); gl.compileShader(`f${n}`); gl.attachShader(`p${n}`, `v${n}`); gl.attachShader(`p${n}`, `f${n}`); gl.linkProgram(`p${n}`); gl.deleteShader(`v${n}`); gl.deleteShader(`f${n}`)
      const program = { program: `p${n}`, getUniforms() { gl.log.push(`uniforms p${n}`); return `u${n}` }, getAttributes() { gl.log.push(`attributes p${n}`) }, isReady() { gl.log.push(`ready p${n}`); return true }, destroy() { gl.log.push(`destroy p${n}`) } }
      programs.push(program); return program
    }
    programs.push({ program: 'old', getUniforms: () => 0, getAttributes: () => 0, isReady: () => true, destroy: () => 0 })
    const renderer = { getContext: () => gl, info: { programs } }
    const hold = new Function('renderer', `${lift('warm_hold')}; return warm_hold;`)(renderer) as (make: () => void) => Program[]
    const made = hold(() => { build(1); build(2); build(3); gl.deleteShader('loose') })
    expect(made.map((p) => p.program)).toEqual(['p1', 'p2', 'p3']) // those it made, not those before
    expect(gl.log).toEqual(['attach p1 v1', 'attach p1 f1', 'attach p2 v2', 'attach p2 f2', 'attach p3 v3', 'attach p3 f3', 'delete loose']) // nothing compiled, linked or deleted of theirs
    for (const k of ['compileShader', 'attachShader', 'linkProgram', 'deleteShader']) expect(Object.prototype.hasOwnProperty.call(gl, k), k).toBe(false) // the context as it was
    gl.log = []
    expect(made[0].getUniforms()).toBe('u1')
    made[0].getAttributes()
    expect(gl.log).toEqual(['compile v1', 'compile f1', 'link p1', 'delete v1', 'delete f1', 'uniforms p1', 'attributes p1']) // issued once, before its first use
    gl.log = []
    made[1].isReady()
    expect(gl.log).toEqual(['compile v2', 'compile f2', 'link p2', 'delete v2', 'delete f2', 'ready p2']) // or its readiness asked
    gl.log = []
    made[2].destroy(); made[0].destroy()
    expect(gl.log).toEqual(['delete v3', 'delete f3', 'destroy p3', 'destroy p1']) // let go of unused, its shaders go with it
    const own = function (this: Context, p: string) { this.log.push(`own link ${p}`) } // a context whose method is its own
    ;(gl as unknown as Record<string, unknown>).linkProgram = own
    expect(() => hold(() => { build(4); throw new Error('pass') })).toThrow('pass')
    expect((gl as unknown as Record<string, unknown>).linkProgram).toBe(own)
    expect(Object.prototype.hasOwnProperty.call(gl, 'compileShader')).toBe(false)
    gl.log = []
    programs.find((p) => p.program === 'p4')?.getUniforms()
    expect(gl.log).toEqual(['compile v4', 'compile f4', 'own link p4', 'delete v4', 'delete f4', 'uniforms p4']) // one made before a throw is issued at its use all the same
  })

  it('has the flight core made while the driver links the first of the programs, once, and none of it twice', () => {
    const log: string[] = []
    const program = (name: string) => ({ isReady: () => log.push(`${name} begun`), getUniforms: () => log.push(`${name} used`), getAttributes: () => 0 })
    const live = [program('a'), program('b'), program('c')], warm = { ...fresh(), core: false }
    const run = (made: string, fails = false) => {
      log.length = 0
      Object.assign(warm, { core: false, programs: [program('gone'), ...live] })
      return new Function('performance', 'renderer', 'warm', 'WARM_BUDGET', 'WARM_LEAD', 'flight_made', 'flight_ahead', 'console', `${lift('warm_step')}; warm_step(); warm_step(); return warm.core;`)(
        { now: () => 0 }, { info: { programs: live }, getContext: () => ({ isContextLost: () => false }) }, warm, 8, 3, made,
        () => { log.push('core'); if (fails) throw new Error('no core') }, { error: () => log.push('said') })
    }
    expect(run('')).toBe(true)
    expect(log).toEqual(['a begun', 'b begun', 'core', 'a used', 'b used', 'c used']) // as many as the lead, the one let go of among them
    run('this world')
    expect(log).toEqual(['core', 'a used', 'b used', 'c used'])
    run('', true)
    expect(log).toEqual(['a begun', 'b begun', 'core', 'said', 'a used', 'b used', 'c used']) // one that fails is made again at the first live frame, whose failure is told
  })

  it('makes the flight core ahead of a single player\'s flight alone, and afresh at the first live frame only where its world has changed', () => {
    const run = (steps: (e: Record<string, (...a: unknown[]) => unknown>, world: Record<string, unknown>) => void, o: object = {}) => {
      const log: unknown[] = [], world: Record<string, unknown> = { world: 'the map', month: 6 }, set = { MULTIPLAYER: false, playback: null, airports: [{}], ready: true, fails: false, ...o }
      const e = new Function('log', 'flight_world', 'set', `const { MULTIPLAYER, playback, airports }=set, flight_ready=()=>set.ready, theatre={ frame:{ latitude:28, longitude:-177 } };
        const flight_reframe=()=>log.push("frame"), flight_init=(w)=>{ log.push(w.month); return !set.fails; };
        let flight_made=""; ${lift('flight_ahead')} ${lift('flight_begin')} return { flight_ahead, flight_begin };`)(log, () => ({ ...world }), set) as Record<string, (...a: unknown[]) => unknown>
      steps(e, world)
      return log
    }
    expect(run((e) => { e.flight_ahead(); e.flight_ahead(); log_of(e.flight_begin()) })).toEqual(['frame', 6, 'frame']) // the engine's frame each time, whoever left it another
    expect(run((e, world) => { e.flight_ahead(); world.month = 7; e.flight_begin() })).toEqual(['frame', 6, 'frame', 7])
    expect(run((e) => { e.flight_ahead(); e.flight_begin(); e.flight_begin() })).toEqual(['frame', 6, 'frame', 'frame', 6]) // the next life's is its own
    for (const o of [{ MULTIPLAYER: true }, { playback: {} }, { airports: [] }, { ready: false }]) expect(run((e) => e.flight_ahead(), o), JSON.stringify(o)).toEqual([])
    const answers: unknown[] = []
    run((e) => { e.flight_ahead(); answers.push(e.flight_begin()) }, { fails: true })
    expect(answers).toEqual([false])
    function log_of(ready: unknown) { expect(ready).toBe(true) }
  })

  it('spends a loading frame\'s budget on the programs one at a time, one past the budget, then on the images', () => {
    let now = 0, lost = false
    const used: string[] = []
    const program = (name: string, ms: number) => ({ name, getUniforms: () => { used.push(`${name} uniforms`); now += ms }, getAttributes: () => used.push(`${name} attributes`) })
    const live: unknown[] = []
    const renderer = { info: { programs: live }, getContext: () => ({ isContextLost: () => lost }), initTexture: (t: { name: string; ms: number }) => { used.push(`upload ${t.name}`); now += t.ms } }
    const warm = fresh()
    const step = new Function('performance', 'renderer', 'warm', 'WARM_BUDGET', `${lift('warm_step')}; return warm_step;`)({ now: () => now }, renderer, warm, budget) as () => boolean
    const a = program('a', budget * 0.4), b = program('b', budget * 0.4), c = program('c', budget * 0.4), d = program('d', budget * 5), gone = program('gone', 0), e = program('e', 1)
    live.push(a, b, c, d, e)
    warm.programs = [a, b, c, gone, d, e]
    warm.images = [{ name: 'paint', ms: budget * 2 }, { name: 'panel', ms: 1 }]
    expect(step()).toBe(false)
    expect(used).toEqual(['a uniforms', 'a attributes', 'b uniforms', 'b attributes', 'c uniforms', 'c attributes']) // the third past the budget, and no more
    used.length = 0
    expect(step()).toBe(false)
    expect(used).toEqual(['d uniforms', 'd attributes']) // one let go of passed over; one however long it takes
    used.length = 0
    expect(step()).toBe(false)
    expect(used).toEqual(['e uniforms', 'e attributes', 'upload paint']) // the images once the programs are done
    used.length = 0
    expect(step()).toBe(true)
    expect(used).toEqual(['upload panel'])
    used.length = 0
    expect(step()).toBe(true) // nothing left
    expect(used).toEqual([])
    warm.programs = [program('h', budget), program('i', 1)]; live.push(...warm.programs)
    expect(step()).toBe(false) // programs left with no images to follow
    expect(step()).toBe(true)
    used.length = 0
    warm.programs = [program('f', 1), program('g', 1)]; live.push(...warm.programs)
    lost = true
    expect(step()).toBe(true) // a lost context links nothing
    expect(used).toEqual([])
  })

  it('makes the programs of every pass the world draws in the first frame, from the eye on its layers', () => {
    const OWN = Number(/\nconst LAYER_OWN=(\d+);/.exec(source)?.[1]), PLUME = Number(/\nconst LAYER_PLUME=(\d+);/.exec(source)?.[1]), PIT = 5
    const passes = (o: { view: string; map?: boolean; clouds?: string; mirrors?: boolean }) => {
      const scene = new THREE.Scene(), sun = new THREE.DirectionalLight()
      sun.layers.enableAll()
      const mesh = (name: string, layer: number, visible = true) => { const m = new THREE.Mesh(new THREE.BoxGeometry(), new THREE.MeshBasicMaterial()); m.name = name; m.layers.set(layer); m.visible = visible; return m }
      const hidden = new THREE.Group(); hidden.visible = false; hidden.add(mesh('under hidden', 0))
      scene.add(sun, mesh('world', 0), mesh('hidden', 0, false), mesh('jet', OWN), mesh('plume', PLUME), mesh('cockpit', PIT), hidden)
      const camera = new THREE.PerspectiveCamera(); camera.layers.set(7)
      const pit_blank = new THREE.Scene(), frame_target = { name: 'frame' }, eye = { name: 'eye' }, held = { name: 'held' }, planes = [new THREE.Plane()], log: string[] = []
      const fs_scene = new THREE.Scene(), acc_scene = new THREE.Scene(), hist_scene = new THREE.Scene(), comp_scene = new THREE.Scene(), fs_cam = new THREE.Camera(), rt = { name: 'depth' }, rt_march = { name: 'march' }, rt_hist = [{ name: 'history' }], woods = { cover: new THREE.Scene() }
      woods.cover.add(mesh('leaves', 0))
      const [cloud_find, cloud_room, cloud_shade] = ['find', 'room', 'shade'].map((name) => { const s = new THREE.Scene(); s.add(mesh(name, 0)); return { scene: s } }), cloud_map = ['close', 'wide', 'light'].map((name) => ({ targets: [{ name: `${name} shown` }, { name }] }))
      for (const [s, name] of [[fs_scene, 'march'], [acc_scene, 'history'], [hist_scene, 'resized'], [comp_scene, 'blend']] as const) s.add(mesh(name, 0))
      const air_scene = new THREE.Scene(), air = new THREE.Group(); air.add(mesh('air', 0))
      const wreckage = new THREE.Group(); wreckage.add(mesh('wreckage', 0))
      const reflector = new THREE.Group(); reflector.add(mesh('reflector', 0))
      const shimmer = new THREE.Scene(); shimmer.add(mesh('shimmer', 0))
      const copy = new THREE.Scene(), glare_view = new THREE.Camera(); copy.add(mesh('frame', 0))
      const picture = new THREE.Group(); picture.add(mesh('picture', 0))
      const mirror = { pieces: o.mirrors ? [{}] : [], camera: new THREE.PerspectiveCamera(), world: { name: 'mirror world' }, out: { name: 'mirror out' } }, mirror_copy_scene = new THREE.Scene()
      mirror_copy_scene.add(mesh('copy', 0))
      mirror.camera.layers.set(PIT)
      type Pass = { into: unknown; view: unknown; layers: number; planes: number; clear: boolean; meshes: string[]; lights: number }
      const made: Pass[] = []
      let into: unknown = held, cut = -1
      const renderer = {
        clippingPlanes: planes, autoClear: true,
        getRenderTarget: () => into, setRenderTarget: (t: unknown) => { into = t },
        render: (s: THREE.Scene) => { expect(s).toBe(pit_blank); cut = renderer.clippingPlanes.length },
        compile: (object: THREE.Object3D, view: THREE.Camera, lit: THREE.Object3D | null) => {
          const meshes: string[] = [], materials: THREE.Material[] = []
          let lights = 0
          const gather = (x: THREE.Object3D) => x.traverseVisible((l) => { if ((l as THREE.Light).isLight && l.layers.test(view.layers)) lights++ })
          if (lit) gather(lit)
          if (lit !== object) gather(object)
          object.traverse((x) => { const m = x as THREE.Mesh; if (m.isMesh) { meshes.push(m.name); materials.push(m.material as THREE.Material) } })
          made.push({ into, view, layers: view.layers.mask, planes: cut, clear: renderer.autoClear, meshes, lights })
          return new Set(materials)
        },
      }
      const drawn = new Set<THREE.Material>()
      new Function('renderer', 'scene', 'camera', 'cfg', 'LAYER_OWN', 'LAYER_PLUME', 'pit_blank', 'frame_target', 'cloud_active', 'size_rt', 'woods', 'rt', 'fs_scene', 'fs_cam', 'rt_march', 'acc_scene', 'hist_scene', 'rt_hist', 'comp_scene', 'MIRRORS_OFF', 'mirror_live', 'mirror', 'mirror_targets', 'mirror_copy_scene', 'CLOUDS', 'cloud_find', 'cloud_room', 'cloud_shade', 'cloud_map', 'air_scene', 'air_samples', 'wreckage', 'reflectors', 'shimmer', 'sharp', 'glare_view', 'shade', 'eye_view',
        `${lift('warm_pass')}; ${lift('mirror_ready')}; ${lift('warm_programs')}; return warm_programs;`)(
        renderer, scene, camera, { view: o.view, effects_quality: 2, clouds: o.clouds }, OWN, PLUME, pit_blank, frame_target, () => !!o.clouds, () => log.push('size'), woods, rt, fs_scene, fs_cam, rt_march, acc_scene, hist_scene, rt_hist, comp_scene, false,
        (view: string) => { log.push(`live ${view}`); return true }, mirror, () => log.push('targets'), mirror_copy_scene, { cumulus: { flat: 0 }, stratus: { flat: 1 } }, cloud_find, cloud_room, cloud_shade, cloud_map, air_scene, () => air, { samples: () => wreckage }, { samples: () => reflector }, { scene: shimmer }, { copy }, glare_view, { samples: () => picture }, () => eye)(drawn)
      return { glare_view, made, log, drawn, camera, renderer, held, planes, frame_target, eye, fs_cam, rt, rt_march, rt_hist, mirror }
    }
    const hud = passes({ view: 'hud' })
    expect(hud.made.map((p) => [p.into, p.view, p.layers, p.planes, p.clear, p.meshes, p.lights])).toEqual([
      [hud.frame_target, hud.camera, 1 | (1 << OWN), 0, false, ['world', 'jet'], 1], // onto the screen on the eye's layers, what it shows, the sun gathered once
      [hud.frame_target, hud.camera, 1 | (1 << OWN), 0, false, ['wreckage'], 1], // what a kill would leave, under the same sun
      [hud.frame_target, hud.camera, 1 | (1 << OWN), 0, false, ['reflector'], 1], // and a ship's floating decoy
      [hud.frame_target, hud.camera, 1 | (1 << OWN), 0, false, ['shimmer'], 0], // the hot air over a ship's funnels, which no lamp lights
      [null, hud.glare_view, 1, 0, false, ['frame'], 0], // the frame drawn up onto the canvas, once the governor makes it the coarser (frame_raise)
      [hud.eye, hud.fs_cam, 1, 0, false, ['picture'], 0], // the pictures of how far the light reaches
      [hud.frame_target, hud.camera, 1 | (1 << OWN), 0, false, ['air'], 0]]) // and what hangs in the air over it, which no lamp lights
    expect(hud.drawn.size).toBe(8)
    expect([hud.camera.layers.mask, hud.renderer.getRenderTarget(), hud.renderer.clippingPlanes, hud.renderer.autoClear]).toEqual([1 << 7, hud.held, hud.planes, true]) // all put back
    const pit = passes({ view: 'cockpit', mirrors: true })
    expect(pit.made.map((p) => [p.into, p.view, p.layers, p.meshes])).toEqual([
      [pit.frame_target, pit.camera, 1, ['world']], // the jet left to the cockpit's own passes (pit_warm)
      [pit.frame_target, pit.camera, 1, ['wreckage']],
      [pit.frame_target, pit.camera, 1, ['reflector']],
      [pit.frame_target, pit.camera, 1, ['shimmer']],
      [null, pit.glare_view, 1, ['frame']],
      [pit.eye, pit.fs_cam, 1, ['picture']],
      [pit.frame_target, pit.camera, 1, ['air']],
      [pit.mirror.world, pit.mirror.camera, 1, ['world']], // and the mirrors' world
      [pit.mirror.world, pit.mirror.camera, 1, ['wreckage']], // with a kill in it
      [pit.mirror.world, pit.mirror.camera, 1, ['air']]])
    expect(pit.log).toEqual(['live cockpit', 'targets'])
    expect(passes({ view: 'cockpit', mirrors: false }).made).toHaveLength(7)
    expect(passes({ view: 'map', mirrors: true }).made.map((p) => p.layers)).toEqual([0, 0, 0, 0, 1, 1, 0].map((flat) => (flat ? 1 : 1 | (1 << OWN)))) // the map shows the jet, and no mirrors
    const cloudy = passes({ view: 'cockpit', mirrors: true, clouds: 'stratus' })
    expect(cloudy.made.slice(12).map((p) => [p.into, p.view, p.meshes[0], p.lights])).toEqual([
      [{ name: 'mirror out' }, cloudy.fs_cam, 'copy', 0], ...['world', 'wreckage', 'air'].map((name) => [cloudy.mirror.world, cloudy.mirror.camera, name, expect.any(Number)])]) // the mirrors' world laid under their clouds
    const clouds = passes({ view: 'hud', clouds: 'stratus' })
    expect(clouds.made.slice(7).map((p) => [p.into, p.view, p.meshes, p.lights])).toEqual([
      [clouds.rt, clouds.camera, ['leaves'], 0], // the trees' leaves, in the depth the clouds stop at
      [clouds.rt_march, clouds.fs_cam, ['march'], 0], [clouds.rt_hist[0], clouds.fs_cam, ['history'], 0], [clouds.rt_hist[0], clouds.fs_cam, ['resized'], 0], [clouds.frame_target, clouds.fs_cam, ['blend'], 0]]) // the clouds' march, history, what takes the history to another size, and blend
    expect(clouds.log).toEqual(['size'])
    const cumulus = passes({ view: 'hud', clouds: 'cumulus' })
    expect(cumulus.made.slice(7).map((p) => [(p.into as { name: string }).name, p.meshes[0]])).toEqual([['close', 'find'], ['close', 'room'], ['light', 'shade'], ['depth', 'leaves'], ['march', 'march'], ['history', 'history'], ['history', 'resized'], ['frame', 'blend']]) // and, of cumulus, what lays the cloud map
  })

  it('readies the first frame as it will be drawn, and lists the images of what it draws', () => {
    const log: string[] = [], ahead: string[][] = [], warm = fresh()
    const material = (name: string) => ({ name })
    const run = (o: { pit: boolean; lit: boolean }) => {
      log.length = 0
      const pit_new = { warm: o.pit }
      warm.core = true
      new Function('load_ahead', 'tanker_alone', 'tanker_fetch', 'tanker_built', 'home', 'ship_own', 'warm', 'update_aircraft_lights', 'gun_rig', 'ownship', 'update_camera', 'warm_hold', 'warm_programs', 'pit_new', 'pit_lit', 'pit_warm', 'material_images', `${lift('warm_begin')}; warm_begin();`)(
        (urls: string[]) => ahead.push(urls), () => o.pit, o.lit ? null : {}, { 'kc30a.glb': 'kc30a.glb' }, { loading: !o.lit, SHIP: { url: 'ship.glb' } }, () => o.pit, warm, () => log.push('lights'), (o: unknown) => log.push(`gun ${o === 'ownship'}`), 'ownship', (dt: number) => log.push(`camera ${dt}`),
        (make: () => void) => { log.push('hold'); make(); log.push('held'); return ['p1', 'p2'] },
        (drawn: Set<unknown>) => { log.push('world'); drawn.add(material('sea')); drawn.add(material('deck')) },
        pit_new, () => o.lit, () => { log.push('pit'); return new Set([material('panel')]) },
        (m: { name: string }) => new Set(m.name === 'sea' ? ['ripples'] : m.name === 'deck' ? ['deck', 'ripples'] : ['panel']))
      return pit_new
    }
    expect(run({ pit: true, lit: true }).warm).toBe(false)
    expect(log).toEqual(['gun true', 'lights', 'camera 0', 'hold', 'world', 'pit', 'held']) // the gun and the lights made, and the eye placed, before any program
    expect([warm.begun, warm.programs, warm.images, warm.made, warm.pictures]).toEqual([true, ['p1', 'p2'], ['ripples', 'deck', 'panel'], 2, 3]) // each image once, and how many of each the bar counts against
    expect(run({ pit: true, lit: false }).warm).toBe(true) // the cockpit left for pit_ready once its lights are made
    expect(log).not.toContain('pit')
    run({ pit: false, lit: true })
    expect(log).not.toContain('pit')
    expect(ahead).toEqual([['kc30a.glb', 'ship.glb'], [], []]) // what the flight will ask for first, where it has not been
    expect(warm.core).toBe(false) // for warm_step to have it made
    expect(warm.images).toEqual(['ripples', 'deck'])
    const readied = new Function('warm', `${lift('warm_readied')}; return warm_readied();`)
    expect(readied({ made: 0, programs: [], pictures: 0, images: [] })).toEqual({ programs: 1, images: 1 }) // nothing to make
    expect(readied({ made: 8, programs: [1, 2], pictures: 4, images: [1, 2, 3] })).toEqual({ programs: 0.75, images: 0.25 })
  })

  it('opens the flight on the step the readying finishes in, dialling the server once it begins', () => {
    expect(source).toMatch(/\n\t\tif\(warm\.begun\|\|assets_ready\(\)\)\{\n\t\t\tif\(!warm\.begun\)\{ try\{ warm_begin\(\); \}\n\t\t\t\tcatch\(e\)\{ console\.error\([^\n]*\); warm\.programs=\[\]; warm\.images=\[\]; \}[^\n]*\n\t\t\t\tif\(MULTIPLAYER && !net\) net_connect\(\); \}[^\n]*\n\t\t\tif\(!warm_step\(\)\)\{ draw_loading\(\); __raf=requestAnimationFrame\(frame\); return; \}\n\t\t\tloading=false;/)
    expect(source).toMatch(/loading=true; loading=!assets_ready\(\); loading_t0=performance\.now\(\); pointer\.moved=-Infinity; warm\.begun=false; load_top=0; load_from=null;/) // each mission readies its own, its bar from empty and its downloads counted from its own first frame
  })

  it('has what the gates begin at the first look at them begun as part of the loading, not of the flight', () => {
    // as part of the flight, it would wait for a flight that waits for it: a start behind the tanker never opened
    const line = /\n\t(loading=[^\n]*?) loading_t0=/.exec(source)?.[1]
    const begun: unknown[] = []
    const look = (ready: boolean) => new Function('begun', `let loading=false; const assets_ready=()=>{ begun.push(loading); return ${ready}; }; ${line} return loading;`)(begun)
    expect([look(false), look(true)]).toEqual([true, false])
    expect(begun).toEqual([true, true])
  })

  // The loading page's state as the engine tells it: the bar, each change once
  const weights = /\nconst LOAD_WEIGHTS=(\{[^\n]*\});/.exec(source)?.[1]
  const page = () => new Function('warm', 'load_progress', 'load_parts', 'onLoading', `const LOAD_WEIGHTS=${weights}; ${lift('load_failed')}; ${lift('load_report')}; ${lift('warm_readied')}; ${lift('load_percent')}; ${lift('draw_loading')}; return { draw_loading, load_report };`)

  it("fills the loading page's bar forward only, from empty at its first report, by the work then left", () => {
    expect(weights).toBe('{ fetch:100, gates:35, begin:5, programs:40, images:10, frame:10 }') // the shares the figures below are worked from
    const fly = (bytes: { received: number; total: number }, gates: boolean[], steps: (draw: () => void, warm: ReturnType<typeof fresh>) => void) => {
      const told: unknown[] = []
      const warm = fresh()
      const { draw_loading } = page()(warm, () => bytes, () => ({ ...gates }), (state: unknown) => told.push(state))
      steps(draw_loading, warm)
      return told.map((state) => (state as { progress: number }).progress)
    }
    // the menu fetched everything before Fly, two gates open by the first report: the downloads weigh nothing, nor those gates
    const gates = [true, true, false, false, false]
    expect(fly({ received: 100, total: 100 }, gates, (draw, warm) => {
      draw()
      gates[2] = true; draw(); draw() // a frame with nothing new tells the page nothing
      gates[3] = gates[4] = true; draw()
      Object.assign(warm, { begun: true, made: 4, programs: [1, 2, 3, 4], pictures: 2, images: ['a', 'b'] }); draw() // the gathering done
      warm.programs = [1, 2]; draw()
      warm.programs = []; draw()
      warm.images = ['b']; draw() // the last image goes with the flight's opening, and the first frame's share is never shown
    })).toEqual([0, 11, 35, 40, 60, 80, 85])
    // nothing fetched at the first report: the downloads weigh as much as the rest
    const cold = { received: 0, total: 100 }
    expect(fly(cold, [true, true, true, true, true], (draw, warm) => {
      draw()
      cold.received = 50; draw()
      cold.total = 200; draw() // a download begun since grows what is to come: the bar holds
      cold.received = 100; draw() // half of all there is to come, not all of what there was
      cold.received = 150; draw()
      cold.received = 200; draw()
      Object.assign(warm, { begun: true, made: 4, programs: [1, 2, 3, 4], pictures: 0, images: [] }); draw()
      warm.programs = []; draw()
    })).toEqual([0, 30, 45, 60, 69, 93])
  })

  it('tells the page which download failed first, and fails the load in place of a notice and a timed exit', () => {
    const told: unknown[] = []
    const run = new Function('onLoading', `let load_failure=null; ${lift('load_failed')}; ${lift('load_report')}; load_failed("carrier", new Error("404 carrier.glb")); load_failed("aircraft", "lost"); load_report({ failure:load_failure }); load_report({ failure:load_failure }); load_report(null); return load_failure;`)
    expect(run((state: unknown) => told.push(state))).toEqual({ part: 'carrier', detail: '404 carrier.glb' })
    expect(told).toEqual([{ failure: { part: 'carrier', detail: '404 carrier.glb' } }, null])
    expect(source).toContain('for(const kind of new Set([jet_kind(own_aircraft()), ...(bandit_flown()?[jet_kind(cfg.opponent)]:[])])) init_external_model(kind).catch(e=>load_failed("aircraft",e));')
    expect(source).toContain('init_carrier_model(home).catch(e=>load_failed("carrier",e));')
    expect(source).toContain('load_failed("map",error);')
    // the frame's gate: the flight core's own failure, or every download stalled, and nothing flies behind the page
    expect(source).toContain('const failure=load_failure||(flight_failure()?{ part:"core", detail:flight_failure() }:null);')
    expect(source).toMatch(/if\(failure \|\| lp\.idle>20000\)\{ loading=false; running=false;[^\n]*\n[^\n]*\n\t+load_report\(\{ failure:failure\|\|\{ part:"stalled", detail:"" \} \}\); \}/)
    expect(source).toContain('if(running && !loading && !flight_open()){ __raf=requestAnimationFrame(frame); return; }') // loaded, or every asset already in: the page goes once there is a picture
    expect(source).not.toContain('translate("LOADING FAILED")')
  })

  // The page went as the first picture was asked for, which the graphics card took a second and more to finish: the game hung as it opened.
  it("goes when the graphics card has finished the flight's first picture, and nothing is drawn after that until then", () => {
    const flight = (made: unknown = {}) => {
      const said: unknown[] = [], held = { done: false, now: 100, resets: 0 }
      const gl = { SYNC_GPU_COMMANDS_COMPLETE: 1, TIMEOUT_EXPIRED: 2, fenceSync: () => made, flush() {}, deleteSync() {}, clientWaitSync: () => (held.done ? 3 : 2) }
      const make = new Function('renderer', 'performance', 'pacing', 'load_report', `let running=true, loading=true; ${/\nconst OPENING=[^\n]*/.exec(source)![0]}
        ${lift('flight_open')}; ${lift('flight_drawn')}
        return { frame(){ if(!flight_open()) return false; flight_drawn(); return true; }, load(on){ loading=on; }, phase:()=>opening.phase };`)
      return { ...make({ getContext: () => gl }, { now: () => held.now }, { reset: () => held.resets++ }, (state: unknown) => said.push(state)), said, held }
    }
    const f = flight()
    f.load(false)
    expect([f.frame(), f.said.length]).toEqual([true, 0]) // the first picture, behind the page
    expect([f.frame(), f.frame(), f.said.length]).toEqual([false, false, 0])
    f.held.done = true
    expect([f.frame(), f.said, f.held.resets]).toEqual([true, [null], 1]) // finished: the page goes, and the wait is no slow frame
    expect([f.frame(), f.phase(), f.held.resets]).toEqual([true, 'open', 1])
    const stuck = flight()
    stuck.load(false)
    stuck.frame()
    stuck.held.now += 4999
    expect([stuck.frame(), stuck.said.length]).toEqual([false, 0])
    stuck.held.now += 2
    expect([stuck.frame(), stuck.said.length]).toEqual([true, 1]) // and in the end though it never says
    const lost = flight(null)
    lost.load(false)
    expect([lost.frame(), lost.frame(), lost.said.length]).toEqual([true, true, 1]) // no context to ask
    expect(source).toContain('if(running&&!loading&&opening.phase==="open"){ if(!views_asked)') // no model on its way is begun ahead of it
    expect(source).toContain('load_from=null; if(loading) opening.phase="first";')
  })
})
