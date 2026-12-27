// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import ts from 'typescript'
import { describe, expect, it } from 'vitest'
import * as armament from './armament'
import * as navigate from './navigation'

// The cockpit's controls tied to the game (#308): engine.ts pit_wiring() gives each joint of the cockpit's points
// file that the game has a state or an action for its wire, read every frame to fly the control and set, pressed,
// pulled or acted on by a click. engine.ts cannot be imported (WebGL at module scope), so pit_wiring is lifted as
// text, its types stripped, and run against a scope that hands every name it reaches a stand-in.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const points = JSON.parse(readFileSync(fileURLToPath(new URL('../assets/fa18c-cockpit.json', import.meta.url)), 'utf8')) as {
  joints: Record<string, { drive?: string; positions?: number; smooth?: boolean; holds?: { drive: string; value: number }; motion?: string; parent?: string; keys?: number[][] }>
  cockpit: { grips: Record<string, unknown> }
}
interface Wire { read?: () => number; set?: (v: number) => void; press?: () => void; pull?: () => void; act?: (d: number) => void }

// a stand-in that answers every property and every call with itself
const loose: unknown = new Proxy(function () {}, { get: (_t, k) => (k === Symbol.toPrimitive ? () => 0 : loose), apply: () => loose })
function wiring(scope: Record<string, unknown>): Record<string, Wire> {
  const start = source.indexOf('\nfunction pit_wiring(){')
  const end = source.indexOf('\n\tpit_wires=w; return w; }\n', start)
  expect(start, 'pit_wiring in engine.ts').toBeGreaterThan(0)
  expect(end, 'pit_wiring ends in engine.ts').toBeGreaterThan(start)
  const text = ts.transpileModule(source.slice(start, end + '\n\tpit_wires=w; return w; }\n'.length), { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText
  scope.pit_wires = null   // the scope itself, so what the wires set the test reads
  const world = new Proxy(scope as Record<string | symbol, unknown>, {
    has: (t, k) => k in t || !(k in globalThis),   // every free name the function reaches is the scope's
    get: (t, k) => (k in t ? t[k] : k === Symbol.unscopables ? undefined : loose),   // with() asks for unscopables first: none
    set: (t, k, v) => { t[k] = v; return true },
  })
  return new Function('world', `with(world){ ${text}\n return pit_wiring(); }`)(world) as Record<string, Wire>
}

describe('the cockpit\'s wiring to the game (#308)', () => {
  const wires = wiring({})
  it('ties only controls the points file carries, each with a drive, and over 200 of them', () => {
    const names = Object.keys(wires)
    expect(names.length).toBeGreaterThan(200)
    expect(names.filter((n) => !points.joints[n])).toEqual(['parachute_handle']) // the braking parachute's, on the jets that have one
    expect(names.filter((n) => points.joints[n] && !points.joints[n].drive)).toEqual([])
  })
})

// The spin recovery panel (NATOPS 2.8.2.6.1, FO-5): the spin recovery switch, RCVY or NORM under its guard, and IR
// COOL, ORIDE, NORM or OFF, read from and set into the game's own switches.
describe('the spin recovery panel\'s switches (#141, #324)', () => {
  it('reads and sets the spin recovery switch, RCVY first, and redraws the DDIs', () => {
    const scope: Record<string, unknown> = { spin_switch: 'norm', ddi_dirty: false }
    const w = wiring(scope).spin_recovery
    expect(w.read!()).toBe(1)
    w.set!(0)
    expect(scope.spin_switch).toBe('rcvy')
    expect(scope.ddi_dirty).toBe(true)
    expect(w.read!()).toBe(0)
    expect(points.joints.spin_recovery.positions).toBe(2)
  })
  it('closes the guard over NORM only', () => {
    expect(points.joints.spin_recovery_guard.holds).toEqual({ drive: points.joints.spin_recovery.drive, value: 1 })
  })
  it('reads and sets IR COOL across its three positions', () => {
    const scope: Record<string, unknown> = { ir_cool: 'norm' }
    const w = wiring(scope).seeker_cooling
    expect(w.read!()).toBe(1)
    w.set!(0); expect(scope.ir_cool).toBe('oride')
    w.set!(2); expect(scope.ir_cool).toBe('off')
    expect(points.joints.seeker_cooling.positions).toBe(3)
  })
})

// The INS knob and the heading and course set switches by the AMPCD (24.1.6.1, 24.1.6.2).
describe('the INS knob and the set switches', () => {
  it('turns the INS knob through the suite\'s positions, OFF to TEST, and redraws the DDIs', () => {
    const nav = { ins: { knob: 'nav' } }, scope: Record<string, unknown> = { nav, navigate, ddi_dirty: false }
    const w = wiring(scope).sensor_inertial
    expect(w.read!()).toBe(navigate.KNOB.indexOf('nav'))
    w.set!(0)
    expect(nav.ins.knob).toBe(navigate.KNOB[0])
    expect(scope.ddi_dirty).toBe(true)
  })
  it('sets the heading and the course from their switches\' outer positions, the right one clockwise, and nothing at the centre', () => {
    const pressed: unknown[][] = [], scope = { set_press: (...a: unknown[]) => pressed.push(a) }
    const wires = wiring(scope)
    for (const name of ['heading_set', 'course_set']) { expect(points.joints[name].positions).toBe(3); wires[name].set!(1) }
    wires.heading_set.set!(2); wires.heading_set.set!(0); wires.course_set.set!(2)
    expect(pressed).toEqual([['heading', 1], ['heading', -1], ['course', 1]])
  })
})

// The left console's switches (FO-5): each wire's positions in the order its joint's detents run, from the
// switch's top, each read from and set into the game state it works.
describe('the left console\'s switches', () => {
  const panel = { relay: 'off', guard: 'off', antenna: 'auto', volume: { weapon: 0.5, receiver: 0.5, tacan: 0.5 } }
  const squawk = { master: 'normal', alert: 'off', crypto: 'normal', antenna: 'both' }
  const scope: Record<string, unknown> = { uhf: { panel }, squawk, taping: 'off', taping_source: 'left' }
  const wires = wiring(scope)
  const SWITCHES: [string, () => unknown, string[]][] = [
    ['radio_relay', () => panel.relay, ['cipher', 'off', 'plain']], ['radio_guard', () => panel.guard, ['one', 'off', 'two']],
    ['antenna_radio', () => panel.antenna, ['upper', 'auto', 'lower']], ['antenna_identification', () => squawk.antenna, ['upper', 'both', 'lower']],
    ['identification_master', () => squawk.master, ['emergency', 'normal']], ['identification_mode', () => squawk.alert, ['audible', 'display', 'off']],
    ['identification_keys', () => squawk.crypto, ['hold', 'normal', 'zero']], ['recorder_mode', () => scope.taping, ['manual', 'off', 'automatic']],
  ]
  it('throw each switch through its positions, as many as its joint\'s detents', () => {
    for (const [name, state, order] of SWITCHES) {
      expect(points.joints[name].positions, name).toBe(order.length)
      order.forEach((position, i) => { wires[name].set!(i); expect(state(), name).toBe(position); expect(wires[name].read!(), name).toBe(i) })
    }
  })
  it('turn the RWR and WPN volume knobs with the levels the warning and the Sidewinder tone sound at', () => {
    wires.volume_warning.set!(0.2); wires.volume_weapon.set!(0.8)
    expect(panel.volume).toEqual({ weapon: 0.8, receiver: 0.2, tacan: 0.5 })
    expect([wires.volume_warning.read!(), wires.volume_weapon.read!()]).toEqual([0.2, 0.8])
  })
})

// The UFC's comm channel selectors (2.13.5.12): a knob a click turns, 1 to 20, M and G, pulled by the middle button.
describe('the comm channel selector knobs', () => {
  it('turn the channel and pull the radio up on the scratchpad, on each side of the UFC', () => {
    const one = { channel: 5 }, two = { channel: 'G' as number | string }, pulled: unknown[][] = []
    const scope: Record<string, unknown> = { uhf: { one, two }, ufc_dirty: false, comm_knob: (...a: unknown[]) => pulled.push(a) }
    const wires = wiring(scope)
    expect([wires.upfront_channel_1.read!(), wires.upfront_channel_2.read!()]).toEqual([4, 21])
    wires.upfront_channel_1.set!(19); expect(one.channel).toBe(20)
    wires.upfront_channel_1.set!(20); expect(one.channel).toBe('M')
    expect(scope.ufc_dirty).toBe(true)
    wires.upfront_channel_1.pull!(); wires.upfront_channel_2.pull!()
    expect(pulled).toEqual([['one', 0], ['two', 0]])
  })
})

// HYD ISOL on the MC/HYD ISOL panel: ORIDE while held, NORM (2.4.2.2).
describe('the hydraulic isolate switch', () => {
  it('shows ORIDE while the game holds it, and is held to ORIDE by its press', () => {
    let held = false
    const pressed: unknown[][] = [], scope = { isolate_held: () => held, pit_press: (...a: unknown[]) => pressed.push(a) }
    const w = wiring(scope).hydraulic_isolate
    expect(w.read!()).toBe(1)
    w.set!(1); expect(pressed).toEqual([])
    w.set!(0); expect(pressed).toEqual([['hydraulic.isolate', 0]])
    held = true; expect(w.read!()).toBe(0)
  })
})

// The UFC's keypad, option selects and function keys (2.13.5): each a pushbutton pressing its key.
describe('the UFC\'s pushbuttons', () => {
  it('press their own key: the digits, CLR and ENT, the five option selects and the function row', () => {
    const pressed: string[] = [], wires = wiring({ ufc_press: (k: string) => pressed.push(k) })
    const keys: [string, string][] = [...'0123456789'].map((k) => [`upfront_key_${k}`, k] as [string, string])
    keys.push(['upfront_key_clear', 'clr'], ['upfront_key_enter', 'ent'])
    for (let k = 1; k <= 5; k++) keys.push([`upfront_option_${k}`, `opt${k - 1}`])
    keys.push(['upfront_autopilot', 'ap'], ['upfront_identification', 'iff'], ['upfront_navigation', 'tcn'], ['upfront_landing', 'ils'], ['upfront_link', 'dl'], ['upfront_beacon', 'bcn'], ['upfront_power', 'onoff'], ['upfront_identify', 'ip'], ['upfront_emission', 'emcon'])
    for (const [name] of keys) { expect(points.joints[name], name).toBeDefined(); wires[name].press!() }
    expect(pressed).toEqual(keys.map(([, k]) => k))
  })
})

// The TACAN volume knob on the communication panel: the navigation aid's volume, smooth from OFF to full (#146).
describe('the TCN volume knob (#146)', () => {
  it('turns the TACAN\'s own volume, and nothing else', () => {
    const volume = { tacan: 0.4, weapon: 0.3, receiver: 0.2 }
    const w = wiring({ uhf: { panel: { volume } } }).volume_navigation
    expect(w.read!()).toBe(0.4)
    w.set!(0.9)
    expect(volume).toEqual({ tacan: 0.9, weapon: 0.3, receiver: 0.2 })
    expect(points.joints.volume_navigation.smooth).toBe(true)
  })
})

// The SELECT JETT knob and the canopy jettison handle (#144, #145).
describe('the jettison controls (#144, #145)', () => {
  it('turns the SELECT JETT knob through the armament\'s five positions', () => {
    const arms = { select: 'safe' }
    const w = wiring({ arms, armament }).jettison_select
    expect(points.joints.jettison_select.positions).toBe(armament.SELECT.length)
    expect(w.read!()).toBe(armament.SELECT.indexOf('safe'))
    w.set!(armament.SELECT.indexOf('stores'))
    expect(arms.select).toBe('stores')
  })
  it('pulls the canopy jettison handle with the middle button alone, and shows it pulled once the canopy has gone', () => {
    const pressed: unknown[][] = []
    const scope: Record<string, unknown> = { canopy_gone: false, pit_press: (...a: unknown[]) => pressed.push(a) }
    const w = wiring(scope).canopy_jettison
    expect(w.set).toBeUndefined()
    expect(w.act).toBeUndefined()
    expect(w.read!()).toBe(0)
    w.pull!()
    expect(pressed).toEqual([['canopy.jettison', 0]])
    scope.canopy_gone = true
    expect(w.read!()).toBe(1)
  })
})

describe('the spin recovery switch and IR COOL in the flight core (#141)', () => {
  const bridge = readFileSync(fileURLToPath(new URL('./flight.ts', import.meta.url)), 'utf8'), wire = readFileSync(fileURLToPath(new URL('./net.ts', import.meta.url)), 'utf8')
  it('reach the core as spin, flag bit 131072, and the server as spin and uncooled in every sample', () => {
    expect(bridge).toMatch(/\n {2}spin: boolean/)
    expect(bridge).toMatch(/\n {4}\(controls\.spin \? 131072 : 0\)/)
    expect(wire).toMatch(/\n {2}spin: boolean/); expect(wire).toMatch(/\n {2}uncooled: boolean/)
    expect(source).toMatch(/spin:spin_switch==="rcvy", transfer:/) // the core's own controls
    expect(source).toMatch(/spin:spin_switch==="rcvy", uncooled:uncooled\(\), wing:/) // and the server's sample
  })
  it('start each flight at NORM', () => {
    expect(source).toMatch(/ir_cool="norm"; spin_switch="norm";/)
  })
})

describe('the wing fold handle in the flight core (NATOPS 2.11)', () => {
  const bridge = readFileSync(fileURLToPath(new URL('./flight.ts', import.meta.url)), 'utf8'), wire = readFileSync(fileURLToPath(new URL('./net.ts', import.meta.url)), 'utf8')
  it('reaches the core as unlocked, flag bit 1048576, and the server as unlocked in every sample, from the handle out of LOCK', () => {
    expect(bridge).toMatch(/\n {2}unlocked: boolean/)
    expect(bridge).toMatch(/\n {4}\(controls\.unlocked \? 1048576 : 0\)/)
    expect(wire).toMatch(/\n {2}unlocked: boolean/)
    expect(source).toMatch(/flap:flap_select, unlocked:fold_handle!=="lock",/) // the core's own controls
    expect(source).toMatch(/retract:bar_switch==="retract"&&!!ownship\.grounded, unlocked:fold_handle!=="lock",/) // and the server's sample
  })
})

// Controls the old cockpit drew from the game (#331): each reads where the game holds it, so a key, a click or a
// replay all show on the switch.
describe('the controls drawn from the game\'s state', () => {
  it('hold FIRE TEST out at TEST A or B while the test runs, and at NORM after', () => {
    const at = (fire_test: { at: number; loop: number }) => wiring({ glance: 10, fire_test }).fire_test.read!()
    expect([at({ at: 8, loop: 1 }), at({ at: 8, loop: -1 }), at({ at: 5, loop: 1 }), at({ at: -Infinity, loop: 0 })]).toEqual([2, 0, 1, 1]) // B, A, NORM past the 4 s, NORM
  })

  it('sink the ATC button a quarter second after a press, by its key or a click', () => {
    const hotas = { atc: 9.9 }, pressed: unknown[][] = []
    const w = wiring({ glance: 10, hotas, pit_press: (a: string, k: number) => { pressed.push([a, k]) } }).throttle_automatic
    expect(w.read!()).toBe(1)
    hotas.atc = 9.7
    expect(w.read!()).toBe(0)
    w.press!()
    expect([hotas.atc, w.read!(), pressed]).toEqual([10, 1, [['atc', 0]]])
  })

  it('hold each FIRE light in while its engine is secured', () => {
    const secured = [true, false], pressed: number[] = []
    const w = wiring({ secured, fire_press: (s: number) => { pressed.push(s) } })
    expect([w.fire_left.read!(), w.fire_right.read!()]).toEqual([1, 0])
    w.fire_right.press!()
    expect(pressed).toEqual([1])

    expect([w.fire_left_pole.read!(), w.fire_right_pole.read!()]).toEqual([1, 0]) // the barber pole shown while the light is in (NATOPS 2.14.4)
    for (const side of ['left', 'right']) expect(points.joints[`fire_${side}_pole`], side).toMatchObject({ motion: 'show', parent: `fire_${side}`, keys: [[0, 0], [1, 1]] }) // riding the light, shown at 1
    expect(Object.keys(points.cockpit.grips)).not.toContain('fire_left_pole') // a flag, not a control: no ring
  })

  it('draw the attitude indicator\'s knob out while it is caged', () => {
    const caged = { now: true }, w = wiring({ sari_caged: () => caged.now }).standby_attitude_cage
    expect(w.read!()).toBe(1)
    caged.now = false
    expect(w.read!()).toBe(0)
  })
})
