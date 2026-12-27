// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readdirSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import ts from 'typescript'
import { describe, expect, it } from 'vitest'
import * as cockpit from './cockpit'
import * as countermeasures from './countermeasures'

// The pit's flap position lights (NATOPS 2.8.4.3): HALF and FULL are green
// for the switch in that position below 250 kt; FLAPS is amber for HALF or
// FULL selected above 250 kt, or any flap off; none of them reads flap
// position. engine.ts cannot be imported (WebGL at module scope), so the flap
// lines of lamps_update are read as text and stepped against stand-ins.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
// the detailed cockpit's points file: each control's joint and grip, the lamps and the legends, the dials
const points = JSON.parse(readFileSync(fileURLToPath(new URL('../assets/fa18c-cockpit.json', import.meta.url)), 'utf8')) as cockpit.Points & {
  cockpit: { lamps: Record<string, cockpit.Lamp>; dials: Record<string, { centre: number[]; radius: number }> }
}
const block = /\n\t\{ const slow=\(out\[STATE\.cas\]\|\|0\)\*1\.944<250[\s\S]*?lit\.flaps=[^\n]*\n/.exec(source)?.[0] ?? ''

interface Case { flap: number; kt: number; jam?: number; hyd?: [number, number] }
// Returns the names of the flap lights on for a switch position, an airspeed
// (knots calibrated) and the leading-edge flap jam word.
function lit(c: Case): string[] {
  if (!block) throw new Error('flap lamp block not found in engine.ts')
  const run = new Function('c', `const STATE={cas:0, jam:1}, out=[c.kt/1.944, 0,0,0,0,0, c.jam||0];
    const lit={}, ownship={ gauges:{ hyd1:(c.hyd??[2.83,2.83])[0], hyd2:(c.hyd??[2.83,2.83])[1] } };
    const flap_select=c.flap; ${block}
    return [["half","flap_half"],["full","flap_full"],["flaps","flaps"]].filter(([,k])=>lit[k]).map(([n])=>n);`)
  return run(c) as string[]
}

// Each light the game drives is a lamp of the cockpit's points file, lit under its own legend: the lamp's lens and
// the legend's middle a fraction of a millimetre apart, in its joint's frame.
const LEGENDS: Record<string, string> = {
  gear_nose: 'NOSE', gear_left: 'LEFT', gear_right: 'RIGHT', flap_half: 'HALF', flap_full: 'FULL', flaps: 'FLAPS',
  speed_brake: 'SPD BRK', launch_bar_advisory: 'L BAR', advisory_transmit: 'XMIT', advisory_receive: 'REC', advisory_standby: 'STBY', go: 'GO',
  dispenser_advisory: 'DISP', threat_interceptor: 'AI', recorder_on: 'RCDR ON', bleed_left: 'L BLEED', bleed_right: 'R BLEED', hook_light: 'HOOK',
  caution_seat: 'CK SEAT', caution_accumulator: 'APU ACC', caution_battery: 'BATT SW', caution_generator_tie: 'GEN TIE', caution_fuel: 'FUEL LO',
  caution_electronics: 'FCES', caution_generator_left: 'L GEN', caution_generator_right: 'R GEN', auxiliary_ready: 'READY', lock: 'LOCK', shoot: 'SHOOT',
}
const legend = (lamp: string) => {
  const l = points.cockpit.lamps[lamp], near = points.cockpit.legends.filter((g) => g.joint === l.joint).map((g) => ({ text: g.text, d: Math.hypot(g.at[0] - l.at[0], g.at[1] - l.at[1], g.at[2] - l.at[2]) })).sort((a, b) => a.d - b.d)[0]
  return near && near.d < 0.001 ? near.text : null
}

describe('the flap position lights', () => {
  it('show HALF or FULL in green for the switch below 250 kt', () => {
    expect(lit({ flap: 1, kt: 150 })).toEqual(['half'])
    expect(lit({ flap: 2, kt: 150 })).toEqual(['full'])
    expect(lit({ flap: 0, kt: 150 })).toEqual([])
  })

  it('light NOSE, LEFT, RIGHT, HALF and FULL green and FLAPS amber on the cockpit\'s lamps, each under its legend and facing the pilot (FO-5 item 21)', () => {
    for (const [name, colour] of [['gear_nose', 'green'], ['gear_left', 'green'], ['gear_right', 'green'], ['flap_half', 'green'], ['flap_full', 'green'], ['flaps', 'amber']]) {
      const lamp = points.cockpit.lamps[name]
      expect(lamp?.colour, name).toBe(colour)
      expect(legend(name), name).toBe(LEGENDS[name])
      expect(lamp.normal[0], `${name} faces aft`).toBeLessThan(-0.5)
      expect(source, name).toMatch(new RegExp(`\\blit\\.${name}=`)) // and lamps_update drives it by that name
    }
  })

  it('show amber FLAPS for flaps without hydraulic pressure (2.8.4.3), and not while either system has it', () => {
    expect(lit({ flap: 0, kt: 150, hyd: [0, 0] })).toEqual(['flaps'])
    expect(lit({ flap: 1, kt: 150, hyd: [0, 0] })).toEqual(['half', 'flaps'])
    expect([lit({ flap: 1, kt: 150, hyd: [2.83, 0] }), lit({ flap: 1, kt: 150, hyd: [0, 2.83] })]).toEqual([['half'], ['half']])
  })

  it('show amber FLAPS instead once the switch is out of AUTO above 250 kt', () => {
    expect(lit({ flap: 1, kt: 260 })).toEqual(['flaps'])
    expect(lit({ flap: 2, kt: 300 })).toEqual(['flaps'])
    expect(lit({ flap: 0, kt: 300 })).toEqual([])
  })

  it('show amber FLAPS for a flap off at any speed, beside the green', () => {
    expect(lit({ flap: 1, kt: 150, jam: 1 })).toEqual(['half', 'flaps'])
    expect(lit({ flap: 0, kt: 400, jam: 1 })).toEqual(['flaps'])
  })
})

// The glareshield panels (NATOPS 2.14.1, 2.17.2, foldout FO-5 items 4-10):
// FIRE, MASTER CAUTION and the left panel port of the HUD, the right panel,
// APU FIRE and FIRE starboard. The drivable lamps are stepped from the
// updater's own lines. The left panel's amber lens reads ASPJ OH, which no
// fault in the game lights.
// jammer: the ECM knob's position; painted: a radar has the jet locked or a missile is guiding; tested: seconds since
// the knob came to BIT; dispensed: seconds since a programme ran; contacts: what
// the RWR holds, each a lock or a search paint, a missile's seeker or not, heard that long ago; receiver: its POWER.
interface Panel { speedbrake?: number; bar?: number; target?: number; extend?: boolean; jammer?: string; painted?: boolean; engaged?: boolean; glance?: number; tested?: number; dispensed?: number; contacts?: { locked?: boolean; missile?: boolean; age?: number }[]; receiver?: boolean; playback?: boolean; alarm?: { lock: boolean; missile: boolean; engaged?: boolean }; radiating?: boolean; lit?: boolean; ac?: boolean; master?: string; taping?: string }
// the lamps the lines drive, by the names the tests below use
const GLARESHIELD: [string, string][] = [['spdbrk', 'speed_brake'], ['lbar', 'launch_bar_advisory'], ['xmit', 'advisory_transmit'], ['rec', 'advisory_receive'], ['stby', 'advisory_standby'], ['go', 'go'], ['disp', 'dispenser_advisory'], ['ai', 'threat_interceptor'], ['rcdr', 'recorder_on']]
function panel(p: Panel): string[] {
  const block = /\n\tlit\.speed_brake=[\s\S]*?\n\tlit\.recorder_on=recording\(\);[^\n]*\n/.exec(source)?.[0] ?? ''
  const recording = /\nfunction recording\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const alarm = /\nfunction rwr_alarm\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const lit = /\nfunction dispenser_lit\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const ai = /\nfunction rwr_ai\(\)\{[\s\S]*?\?1:0; \}\n/.exec(source)?.[0] ?? ''
  const flash = /\nfunction rwr_flash\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const jam = /\nfunction jammer_lamps\(\)\{[^\n]*\n[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!block || !recording || !alarm || !lit || !ai || !flash || !jam) throw new Error('glareshield panel block not found in engine.ts')
  const run = new Function('p', 'countermeasures', 'names', `const STATE={speedbrake:0}, out=[p.speedbrake||0], ownship={bar:p.bar||0, barTarget:p.target??p.bar??0}, bar_switch=p.extend?"extend":"retract", sim_time=100, ASPJ_TEST=20;
    const suite=countermeasures.fresh(true); suite.jammer=p.jammer||"off"; suite.tested=100-(p.tested??0); if(p.dispensed!==undefined) suite.dispensed=100-p.dispensed; suite.receiver.power=p.receiver??true;
    const RWR={ time:100, contacts:(p.contacts||[]).map(c=>({ locked:!!c.locked, missile:!!c.missile, at:100-(c.age||0) })), locked:()=>!!p.painted, warned:()=>false, engaging:()=>!!p.engaged }, glance=p.glance??0;
    const buses={ ac:p.ac??true }, fed=()=>true, master=p.master||"nav", taping=p.taping||"automatic"; ${recording}
    const playback=p.playback?{}:null, playback_alarm=p.alarm??null, playback_dispensing=!!p.lit, playback_radiating=p.radiating??null, camera_test_good=()=>false; ${alarm}${lit}${ai}${flash}${jam}
    const lit={}; ${block}
    return names.filter(([,k])=>lit[k]).map(([n])=>n);`)
  return run(p, countermeasures, GLARESHIELD) as string[]
}

describe('the glareshield panels', () => {
  it('light each of their lamps under its own legend, and drive them by those names', () => {
    for (const [, name] of GLARESHIELD) {
      expect(legend(name), name).toBe(LEGENDS[name])
      expect(source, name).toMatch(new RegExp(`\\blit\\.${name}=`))
    }
    expect([points.cockpit.lamps.speed_brake.colour, points.cockpit.lamps.launch_bar_advisory.colour, points.cockpit.lamps.threat_interceptor.colour]).toEqual(['green', 'green', 'red'])
  })

  it('light the green L BAR from the switch: out at RETRACT while the bar is still down, and on at EXTEND before it moves and after the springs raise it (2.10.4)', () => {
    expect(panel({ bar: 1, target: 0 })).toEqual([])
    expect(panel({ bar: 0.02, target: 1, extend: true })).toEqual(['lbar']) // on as the bar starts down
    expect(panel({ bar: 0, target: 0, extend: true })).toEqual(['lbar']) // off the bow with the switch left at EXTEND, which on this jet it does not leave by itself
  })

  it('light SPD BRK off the stop and L BAR extended', () => {
    expect(panel({})).toEqual([])
    expect(panel({ speedbrake: 0.5 })).toEqual(['spdbrk'])
    expect(panel({ bar: 1, extend: true })).toEqual(['lbar'])
  })

  it('show the jammer by the ECM knob: STBY, REC at REC and at XMIT, and XMIT while it radiates', () => {
    expect(panel({ jammer: 'off' })).toEqual([])
    expect(panel({ jammer: 'standby' })).toEqual(['stby'])
    expect(panel({ jammer: 'receive' })).toEqual(['rec'])
    expect(panel({ jammer: 'receive', painted: true })).toEqual(['rec']) // receiving only: it never radiates there
    expect(panel({ jammer: 'transmit' })).toEqual(['rec'])
    expect(panel({ jammer: 'transmit', painted: true })).toEqual(['xmit'])
    expect(panel({ jammer: 'transmit', painted: true, ac: false })).toEqual([])
  })
  it('light GO once the knob\'s test at BIT has run, and nothing while it runs; NO GO has no failure to show', () => {
    expect(panel({ jammer: 'test', tested: 5 })).toEqual([])
    expect(panel({ jammer: 'test', tested: 21 })).toEqual(['go'])
    expect(panel({ jammer: 'test', tested: 21, ac: false })).toEqual([])
    expect(source).toMatch(/\nconst ASPJ_TEST=avionics\.UNITS\.find\(u=>u\.key==="aspj"\)\.seconds;/) // the BIT display's own time for it
  })
  it('light DISP for a second after a dispenser programme runs', () => {
    expect(panel({ dispensed: 0.5 })).toEqual(['disp']); expect(panel({ dispensed: 1.5 })).toEqual([]); expect(panel({})).toEqual([])
  })
  it('light DISP in a replay as the recording had it, not by the replaying jet\'s own dispenser', () => {
    expect(panel({ playback: true, lit: true })).toEqual(['disp'])
    expect(panel({ playback: true, lit: false, dispensed: 0.5 })).toEqual([])
  })
  it('light RCDR ON while the recorder runs: at MAN, or at AUTO out of the navigation master mode, on ac power', () => {
    expect(panel({ taping: 'manual' })).toEqual(['rcdr']); expect(panel({ taping: 'automatic' })).toEqual([]); expect(panel({ taping: 'automatic', master: '9m' })).toEqual(['rcdr'])
    expect(panel({ taping: 'off', master: '9m' })).toEqual([]); expect(panel({ taping: 'manual', ac: false })).toEqual([])
  })

  // The lights are the jammer's cockpit indication: the radar attack format
  // carries no JAM ARM or XMIT text, and a monochrome DDI no amber.
  it('are the jammer\'s indication, with nothing about it on the radar page', () => {
    const start = source.indexOf('function ddi_rdr('), end = source.indexOf('\nfunction ', start + 1)
    expect(start).toBeGreaterThan(0)
    const page = source.slice(start, end)
    expect(page).not.toMatch(/JAM ARM|"XMIT"|jammer_/)
    expect(page).not.toMatch(/#ffc14d/)
  })

  it('light AI for an air intercept radar locked on, as the RWR hears it, and not for a search paint or a missile', () => {
    expect(panel({ contacts: [{ locked: true }] })).toEqual(['ai'])
    expect(panel({ contacts: [{}, {}] })).toEqual([]); expect(panel({ contacts: [{ locked: true, missile: true }] })).toEqual([])
    expect(panel({ contacts: [{ locked: true, age: 1 }] })).toEqual([]) // a lock no longer heard
    expect(panel({ contacts: [{ locked: true }], receiver: false })).toEqual([]); expect(panel({ contacts: [{ locked: true }], ac: false })).toEqual([])
  })
  // A threat engaging us (#241): his STT guiding a round at us, or a round's own seeker. The light flashes.
  it('flash AI for a threat engaging us, lit and dark with the RWR\'s flash, the lock beside it or not', () => {
    expect(panel({ engaged: true, contacts: [{ locked: true }], glance: 0 })).toEqual(['ai'])
    expect(panel({ engaged: true, contacts: [{ locked: true }], glance: 0.5 })).toEqual([])
    expect(panel({ engaged: true, glance: 0 })).toEqual(['ai']) // a seeker on us with the shooter's lock gone
    expect(panel({ engaged: true, glance: 0, receiver: false })).toEqual([])
    expect(panel({ playback: true, alarm: { lock: true, missile: true, engaged: true }, glance: 0.5 })).toEqual([]) // a replay flashes it too
  })

  it('light AI and XMIT in a replay of a recording that carries the lock warning but no contacts', () => {
    const lock = { lock: true, missile: false }
    expect(panel({ playback: true, alarm: lock })).toEqual(['ai'])
    expect(panel({ playback: true, alarm: lock, jammer: 'transmit' })).toEqual(['xmit', 'ai'])
    expect(panel({ playback: true, alarm: { lock: false, missile: true }, jammer: 'transmit' })).toEqual(['xmit']) // a missile's seeker: XMIT, not AI
    expect(panel({ alarm: lock, jammer: 'transmit' })).toEqual(['rec']) // left over once the replay has ended: the live set decides
  })
  it('light XMIT in a replay as the recording says the set radiated, where it says (#221)', () => {
    const lock = { lock: true, missile: false }
    expect(panel({ playback: true, alarm: lock, jammer: 'transmit', radiating: false })).toEqual(['rec', 'ai']) // locked on, the set silent
    expect(panel({ playback: true, jammer: 'transmit', radiating: true })).toEqual(['xmit']) // radiating through its hold with nothing locked on
    expect(panel({ playback: true, jammer: 'receive', radiating: false })).toEqual(['rec'])
  })
})

// The HOOK light (NATOPS 2.10.5.1): on while the hook is in transit, out at the
// selected position, on while the hook rests on the deck short of the down
// proximity switch, and any time the hook disagrees with the handle.
interface Hook { hook: number; target: number; grounded?: boolean }
function hooklit(h: Hook): boolean {
  const line = /\n\tlit\.hook_light=[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!line) throw new Error('HOOK lamp line not found in engine.ts')
  const run = new Function('h', `const ownship={hook:h.hook, hookTarget:h.target, grounded:!!h.grounded};
    const lit={}; ${line}
    return !!lit.hook_light;`)
  return run(h) as boolean
}

// The cockpit's controls tied to the game (#308): pit_wiring() gives each joint of
// the points file the game has a state or an action for its wire, worked by a
// click through pit_new_click. They are lifted together, from PitWire to
// pit_new_wheel, their types stripped, and run against a scope that hands every
// name they reach a stand-in, cockpit.ts stepping the controls.
// a stand-in that answers every property and every call with itself
const loose: unknown = new Proxy(function () {}, { get: (_t, k) => (k === Symbol.toPrimitive ? () => 0 : loose), apply: () => loose })
interface Wire { read?: () => number; set?: (v: number) => void; press?: () => void; pull?: () => void; act?: (d: number) => void }
interface Wiring { wires: Record<string, Wire>; click: (f: unknown, r: unknown, d: number) => boolean }
function pit(scope: Record<string, unknown>): Wiring {
  const start = source.indexOf('\ntype PitWire=')
  const end = source.indexOf('\nif(DEV_MODE) (dev_global as any).dev_pitclick=', start)
  expect(start, 'PitWire in engine.ts').toBeGreaterThan(0)
  expect(end, 'pit_new_wheel ends in engine.ts').toBeGreaterThan(start)
  const text = ts.transpileModule(source.slice(start, end), { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText
  const given = { pit_step: cockpit.step, pit_turn: cockpit.turn, pit_work: cockpit.press, pit_let: cockpit.release, pit_roll: cockpit.wheel, setTimeout: (f: () => void) => f() }   // a click's spring lets go at once
  for (const [k, v] of Object.entries(given)) if (!(k in scope)) scope[k] = v
  const world = new Proxy(scope as Record<string | symbol, unknown>, {
    has: (t, k) => k in t || !(k in globalThis),   // every free name the functions reach is the scope's
    get: (t, k) => (k in t ? t[k] : k === Symbol.unscopables ? undefined : loose),   // with() asks for unscopables first: none
    set: (t, k, v) => { t[k] = v; return true },
  })
  return new Function('world', `with(world){ ${text}\n return { wires:pit_wiring(), click:pit_new_click }; }`)(world) as Wiring
}
// clicks one control through its wire, d +1 the right button, -1 the left: a cockpit with no meshes, each drive at its rest
function click(scope: Record<string, unknown>, name: string, d: number): boolean {
  const rests: Record<string, number> = {}
  for (const c of Object.values(points.joints)) if (c.drive) rests[c.drive] = c.rest ?? rests[c.drive] ?? 0
  const f = { root: new THREE.Object3D(), points, posed: [], values: { ...rests }, rests, held: null, sense: {} }
  return pit(scope).click(f, { name, x: 0, y: 0, radius: 1, depth: 1, world: new THREE.Vector3() }, d)
}

describe('the HOOK light', () => {
  it('is out with the hook up and latched, or fully down in the air', () => {
    expect(hooklit({ hook: 0, target: 0 })).toBe(false)
    expect(hooklit({ hook: 1, target: 1 })).toBe(false)
    expect(hooklit({ hook: 0, target: 0, grounded: true })).toBe(false)
  })

  it('is on while the hook travels either way', () => {
    expect(hooklit({ hook: 0.5, target: 1 })).toBe(true)
    expect(hooklit({ hook: 0.5, target: 0 })).toBe(true)
    expect(hooklit({ hook: 0.5, target: 0, grounded: true })).toBe(true)
  })

  it('stays on with the hook down on deck, resting short of the down switch', () => {
    expect(hooklit({ hook: 1, target: 1, grounded: true })).toBe(true)
  })

  it('is the cockpit\'s red HOOK lamp, and the handle reads the selection so the light means disagreement', () => {
    expect([points.cockpit.lamps.hook_light.colour, legend('hook_light')]).toEqual(['red', 'HOOK'])
    const handle = (hook: number, hookTarget: number) => pit({ ownship: { hook, hookTarget } }).wires.hook_handle.read!()
    expect([handle(0, 1), handle(1, 0), handle(1, 1)]).toEqual([1, 0, 1]) // UP, DOWN: where it was put, not where the hook is
  })
})

// The caution lights panel (FO-5 item 46): FUEL LO on the feed-tank hardware
// caution, L GEN and R GEN when their generator drops off the line but neither
// in a dual failure (NATOPS 2.5.1.1), FCES with any FCS caution (2.8.4.5.1).
interface Cautions { low?: boolean; spoolL?: number; spoolR?: number; harmL?: number; harmR?: number; jam?: number[]; seat?: boolean; accumulator?: boolean; tie?: boolean; ac?: boolean }
const generators = [/\nconst _generators=[^\n]*\n/, /\nfunction generators\(out\)\{[^\n]*\n/, /\nfunction turning\(out,e\)\{[^\n]*\n/].map((re) => re.exec(source)?.[0] ?? '').join('') + 'const electrics={ switches:[true,true], tie:true };'
const fcs = /\nconst FCS_CHANNELS=[^\n]*\nfunction fcs_jammed\(words\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
// The DDI side of the generators (NATOPS 2.5.1.1): cautions_update's L GEN and R
// GEN captions and its battery state, from the core's spools and harm.
function gencaptions(c: Cautions): { captions: string[]; battery: boolean } {
  const lines = /\n\tconst \[genL,genR\]=core\?generators\(core\):GENERATING[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!lines || !generators) throw new Error('generator captions not found in engine.ts')
  return new Function('c', `const STATE={engine:0, engine_harm:4}, THREE={MathUtils:{clamp:(v,lo,hi)=>Math.min(hi,Math.max(lo,v))}}; ${generators}
    const core=[c.spoolL??0.7, 0, c.spoolR??0.7, 0, c.harmL||0, c.harmR||0], captions=[], buses={ ac:generators(core).some(Boolean) }, fed=()=>true; ${lines} return { captions, battery };`)(c) as { captions: string[]; battery: boolean }
}
// the caution lamps by the names the tests below use
const CAUTIONS: [string, string][] = [['fuello', 'caution_fuel'], ['genL', 'caution_generator_left'], ['genR', 'caution_generator_right'], ['fces', 'caution_electronics'], ['battsw', 'caution_battery'], ['ckseat', 'caution_seat'], ['apuacc', 'caution_accumulator'], ['gentie', 'caution_generator_tie']]
function cautionlit(c: Cautions): string[] {
  const block = /\n\t\/\/ the caution lights panel \(#13\)[\s\S]*?lit\.caution_electronics=fcs_jammed\(out\);\n/.exec(source)?.[0] ?? ''
  if (!block || !generators || !fcs) throw new Error('caution panel block not found in engine.ts')
  const run = new Function('c', 'names', `const FUELLO=726, STATE={engine:0, engine_harm:4, jam:6}, THREE={MathUtils:{clamp:(v,lo,hi)=>Math.min(hi,Math.max(lo,v))}}; ${generators}
    ${fcs} const out=[c.spoolL??0.7, 0, c.spoolR??0.7, 0, c.harmL||0, c.harmR||0, 0,0,0,0,0,0,0,0]; for(const ch of c.jam||[]) out[6+ch]=1;
    const ownship={group:{userData:{}}}, cfg={view:'cockpit'}, EMERGENCY_LIGHT=0.5, buses={ ac:c.ac??true, essential:true }, fed=()=>true, battery_switch=()=>false, check_seat=()=>!!c.seat, accumulator_low=()=>!!c.accumulator, ground_power=()=>false; let unpowered=false; electrics.tie=c.tie??true;
    const lit={}, fuel_low=()=>!!c.low; ${block}
    return names.filter(([,k])=>lit[k]).map(([n])=>n);`)
  return run(c, CAUTIONS) as string[]
}

describe('the caution lights panel', () => {
  it('raises the L GEN or R GEN caution on the DDI with its light, neither in a dual failure, which is the battery (2.5.1.1)', () => {
    expect(gencaptions({})).toEqual({ captions: [], battery: false })
    expect(gencaptions({ spoolL: 0 })).toEqual({ captions: ['L GEN'], battery: false })
    expect(gencaptions({ harmR: 1 })).toEqual({ captions: ['R GEN'], battery: false })
    expect(gencaptions({ spoolL: 0, spoolR: 0 })).toEqual({ captions: [], battery: true })
  })

  it('lights FUEL LO with the FUEL LO state, the feed tanks\' or a fuel low BIT\'s (fuel_low)', () => {
    expect(cautionlit({ low: true })).toEqual(['fuello'])
  })

  it('is dark with FUEL LO out, both engines turning and no jam', () => {
    expect(cautionlit({})).toEqual([])
  })

  it('lights CK SEAT on its condition (2.15.3.5.1, #112)', () => {
    expect(cautionlit({ seat: true })).toEqual(['ckseat'])
  })
  it('lights APU ACC with the APU accumulator low (2.4.2.2)', () => {
    expect(cautionlit({ accumulator: true })).toEqual(['apuacc'])
  })
  it('lights GEN TIE with the bus tie open, and not in a dual generator failure (2.5.1.1)', () => {
    expect(cautionlit({ tie: false })).toEqual(['gentie'])
    expect(cautionlit({ tie: false, ac: false })).toEqual([])
  })

  it('lights the generator whose engine has stopped or died, and neither when both have', () => {
    expect(cautionlit({ spoolL: 0 })).toEqual(['genL'])
    expect(cautionlit({ harmR: 1 })).toEqual(['genR'])
    expect(cautionlit({ spoolL: 0, spoolR: 0 })).toEqual([])
  })

  it('lights FCES for a jammed flight control, and not for a jammed speedbrake, which is not the FCS\'s (2.8.4.5.1, 2.8.4.8)', () => {
    for (const channel of [0, 1, 2, 3, 4, 5]) expect(cautionlit({ jam: [channel] }), String(channel)).toEqual(['fces'])
    expect(cautionlit({ jam: [6] })).toEqual([]) // the speedbrake
    expect(cautionlit({ jam: [7] })).toEqual([]) // reserved
  })

  it('raises the DDI FCS caution on the same flight control channels', () => {
    const line = /\n\tif\(core\)\{ if\(fcs_jams\(core\)>buttons\.jams\) push\("FCS"\);/.exec(source)?.[0] ?? ''
    const jams = /\nfunction fcs_jams\(words\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe(''); expect(jams).not.toBe('')
    const raised = (channels: number[], reset = 0, restricted = 1) => new Function('channels', 'reset', 'restricted', `const STATE={ jam:0 }, buttons={ jams:reset }; ${fcs} ${jams} const core=[0,0,0,0,0,0,0,0], rows=[], push=(k)=>rows.push(k); for(const c of channels) core[c]=restricted; ${line} } return rows;`)(channels, reset, restricted) as string[]
    expect([raised([4]), raised([6])]).toEqual([['FCS'], []])
    expect([raised([4], 0, 0.3), raised([4], 0, 0.15)]).toEqual([['FCS'], []]) // a channel restricted past a fifth is failed
    expect([raised([4], 1), raised([4, 5], 1)]).toEqual([[], ['FCS']]) // FCS RESET takes it off with the failure standing, and another failure brings it back (2.8.4.5.2)
  })

  it('lights each of its nine lights amber under its own legend, FCS HOT among them dark', () => {
    for (const [, name] of CAUTIONS) {
      expect([points.cockpit.lamps[name]?.colour, legend(name)], name).toEqual(['amber', LEGENDS[name]])
      expect(source, name).toMatch(new RegExp(`\\blit\\.${name}=`))
    }
    expect(Object.keys(points.cockpit.lamps).filter((n) => n.startsWith('caution_')).sort()).toEqual([...CAUTIONS.map(([, n]) => n), 'caution_computer'].sort())
    expect(source).not.toMatch(/\blit\.caution_computer=/) // FCS HOT: NATOPS gives its meaning (2.8.2.7.1) and no condition for it
  })
})

// The canopy bow lights (FO-5 item 1): LOCK while the radar holds a single
// target track, SHOOT whenever the HUD draws its SHOOT cue, so the bow light
// flashes exactly as the cue does.
function bowlit(stt: number | null, shoot: boolean, mode = 'day', instrument = 0.22): string[] {
  const line = /\n\tlit\.lock=[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!line) throw new Error('bow light line not found in engine.ts')
  const run = new Function('stt', 'shoot', 'mode', 'instrument', `const RADAR={stt}, hud_shoot=shoot, lighting={ mode, instrument };
    const lit={}; ${line}
    return ["lock","shoot"].filter((k)=>lit[k]);`)
  return run(stt, shoot, mode, instrument) as string[]
}

describe('the LOCK and SHOOT lights', () => {
  it('keep the strobe SHOOT light dark with the instrument lights up at night (2.6.2.4)', () => {
    expect(bowlit(7, true, 'nite', 0.62)).toEqual(['lock'])
    expect(bowlit(7, true, 'nite', 0)).toEqual(['lock', 'shoot']) // INST PNL off
    expect(bowlit(7, true, 'day', 0.22)).toEqual(['lock', 'shoot']) // the day wash is not the lights on
  })

  it('follow the single target track and the drawn SHOOT cue', () => {
    expect(bowlit(null, false)).toEqual([])
    expect(bowlit(7, false)).toEqual(['lock'])
    expect(bowlit(7, true)).toEqual(['lock', 'shoot'])
    expect(bowlit(null, true)).toEqual(['shoot'])
  })

  it('take the SHOOT word from every HUD site that draws it, reset each frame', () => {
    expect(source).toMatch(/hud_cue=""; hud_shoot=false;/)
    expect(source.match(/hud_shoot=true/g)?.length).toBe(5) // the AMRAAM cue and the Sidewinder cue, each on the HUD or the helmet, and the gun director
    expect(source).toMatch(/hctx\.fillText\("SHOOT",at\[0\],at\[1\]\); hud_shoot=true; \}/) // the AMRAAM's on the HUD, kept on its field (#243)
    expect(source).toMatch(/hctx\.fillText\("SHOOT",at\[0\],at\[1\]-26\*hud_scale\(\)\); hud_shoot=true; \}/)
    expect(source).toMatch(/hctx\.fillText\("SHOOT",word\[0\],word\[1\]\); hud_shoot=true; \}/) // the Sidewinder's on the HUD, kept on its field (#243)
    expect(source).toMatch(/hctx\.fillText\("SHOOT",at\[0\],at\[1\]-r-16\); hud_shoot=true; \}/)
  })

  it('sit on the canopy bow, riding the canopy, LOCK over SHOOT', () => {
    const { lock, shoot } = points.cockpit.lamps
    expect([lock.colour, legend('lock'), shoot.colour, legend('shoot')]).toEqual(['green', 'LOCK', 'green', 'SHOOT'])
    expect([lock.joint, shoot.joint]).toEqual(['canopy_gone', 'canopy_gone']) // the frame that leaves with a jettisoned canopy
    expect(points.joints.canopy_gone.parent).toBe('canopy_frame')
    expect(lock.at[1] - shoot.at[1]).toBeGreaterThan(0.01) // in the bow's own frame, upright as the cockpit's
    expect(source).toMatch(/\n\tlit\.lock=RADAR\.stt!=null; lit\.shoot=/) // the lamps lamps_update drives by those names
  })
})

// The emergency instrument light (NATOPS 2.6.2.8): on with both generators off
// the line, when the integral lighting goes dark, so the standby instruments
// stay readable at night. No cockpit control.
interface Power { spoolL?: number; spoolR?: number; view?: string; essential?: boolean; cart?: boolean }
function emergency(p: Power): { unpowered: boolean; intensity: number } {
  const block = /\n\t\{ const \[genL,genR\]=generators\(out\);[\s\S]*?EMERGENCY_LIGHT:0; \}[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!block || !generators) throw new Error('generator block not found in engine.ts')
  const run = new Function('p', `const STATE={engine:0, engine_harm:4}, THREE={MathUtils:{clamp:(v,lo,hi)=>Math.min(hi,Math.max(lo,v))}}; ${generators}
    const out=[p.spoolL??0.7, 0, p.spoolR??0.7, 0, 0, 0];
    const ownship={group:{userData:{emergency:{intensity:0}}}}, cfg={view:p.view||'cockpit'}, EMERGENCY_LIGHT=0.5, buses={ essential:p.essential??true }, fed=()=>true, ground_power=()=>!!p.cart; let unpowered=false;
    const lit={}; ${block}
    return { unpowered, intensity:ownship.group.userData.emergency.intensity };`)
  return run(p) as { unpowered: boolean; intensity: number }
}
interface Lights { mode: string; instrument: number; consoles: number; flood: number; chart: number; warn: number }
function lights(tod: string, lights: boolean, unpowered: boolean, turned?: Record<string, number>): Lights {
  const state = /\nconst lighting=\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const fn = /\nfunction lighting_set\(\)\{[\s\S]*?lighting\.warn=[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!state || !fn) throw new Error('lighting_set not found in engine.ts')
  const knob = /\nconst knobs=\{[^\n]*\nfunction knob_level\(k\)\{[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!knob) throw new Error('knob_level not found in engine.ts')
  const run = new Function('tod', 'lights', 'unpowered', 'turned', `const cfg={tod}, ownship={lights}; ${knob} Object.assign(knobs,turned||{}); ${state} ${fn} lighting_set(); return { ...lighting };`)
  return run(tod, lights, unpowered, turned) as Lights
}
function backlight(tod: string, on: boolean, unpowered: boolean): number {
  return lights(tod, on, unpowered).instrument
}

describe('the emergency instrument light', () => {
  it('stays off with either generator on the line', () => {
    expect(emergency({})).toEqual({ unpowered: false, intensity: 0 })
    expect(emergency({ spoolL: 0 })).toEqual({ unpowered: false, intensity: 0 })
  })

  it('comes on with both off, in the cockpit view only', () => {
    expect(emergency({ spoolL: 0, spoolR: 0 })).toEqual({ unpowered: true, intensity: 0.5 })
    expect(emergency({ spoolL: 0, spoolR: 0, view: 'hud' })).toEqual({ unpowered: true, intensity: 0 })
  })

  it("stays off with both off on the ground power cart's power, which keeps the integral lighting (#133)", () => {
    expect(emergency({ spoolL: 0, spoolR: 0, cart: true })).toEqual({ unpowered: false, intensity: 0 })
  })

  it('takes the integral backlight down with the generators', () => {
    expect(backlight('day', false, false)).toBe(0.22)
    expect(backlight('night', true, false)).toBe(0.62)
    expect(backlight('night', true, true)).toBe(0)
  })

  it('is a white spot on the ownship layer aimed at the standby cluster, reported by the probe', () => {
    const light = /\n\t\{ \/\/ The emergency instrument light[\s\S]*?u\.emergency=emergency; \} \}\n/.exec(source)?.[0] ?? ''
    expect(light).not.toBe('')
    const root = new THREE.Group(), u: { emergency?: THREE.SpotLight } = {}
    new Function('THREE', 'dials', 'root', 'u', `const LAYER_OWN=1; ${light}`)(THREE, points.cockpit.dials, root, u)
    const e = u.emergency!, middle = new THREE.Vector3()
    for (const n of ['standby_airspeed', 'standby_altimeter', 'standby_climb', 'standby_attitude']) middle.add(new THREE.Vector3(...points.cockpit.dials[n].centre).multiplyScalar(0.25))
    expect([e.color.getHex(), e.intensity, e.distance, e.angle, e.layers.mask]).toEqual([0xffffff, 0, 0.9, 0.55, 1 << 1]) // off until the generators are (lamps_update)
    e.target.position.toArray().forEach((v, k) => expect(v).toBeCloseTo(middle.getComponent(k), 9)) // aimed at the cluster's middle
    e.position.toArray().forEach((v, k) => expect(v).toBeCloseTo(middle.getComponent(k) + [-0.2, 0.21, 0.23][k], 9)) // from above, outboard and aft of it
    expect(e.parent).toBe(root); expect(e.target.parent).toBe(root)
    expect(source).toMatch(/emergency:u\.emergency\?u\.emergency\.intensity:null, backlight:lighting\.instrument, lighting:\{ \.\.\.lighting \},/)
  })
})

// The gear handle light and the landing gear aural (NATOPS 2.10.1.4): the red
// light in the handle is on in transit; on for 15 s it brings the tone; under
// the wheels warning it flashes with the beep; and the warning tone silence
// button latches the tone off until its condition clears.
interface Handle { ext: number; t: number; lit?: number; wheels?: boolean; up?: boolean; harm?: number[] }
function handle(c: Handle): { light: number; lit: number; greens: number[] } {
  const block = /\n\t\{ const locked=\[0,1,2\]\.map[\s\S]*?lit\.gear_right=locked\[2\]; \}\n/.exec(source)?.[0] ?? ''
  const collapse = /\nconst GEAR_COLLAPSE=[^\n]*\n/.exec(source)?.[0] ?? ''
  const down = /\nfunction handle_down\(st\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!block || !collapse || !down) throw new Error('gear handle light block not found in engine.ts')
  const run = new Function('c', `const ext=c.ext, sim_time=c.t, glance=c.t, wheels_warning=()=>!!c.wheels; let handle_lit=c.lit??-1; ${collapse} ${down}
    const STATE={ gear_harm:0 }, out=c.harm??[0,0,0], ownship={ gearTarget:c.up?1:0 }, buses={ essential:true };
    const lit={}; ${block}
    return { light:+!!lit.gear_warning, lit:handle_lit, greens:[+!!lit.gear_nose,+!!lit.gear_left,+!!lit.gear_right] };`)
  return run(c) as { light: number; lit: number; greens: number[] }
}
function tone(lit: number, t: number, wheels: boolean, silenced: boolean): { tone: boolean; silenced: boolean } {
  const fn = /\nfunction gear_tone\(\)\{[\s\S]*?return due&&!tone_silenced; \}\n/.exec(source)?.[0] ?? ''
  if (!fn) throw new Error('gear_tone not found in engine.ts')
  const run = new Function('lit', 't', 'wheels', 'silenced', `const handle_lit=lit, sim_time=t, wheels_warning=()=>wheels; let tone_silenced=silenced;
    ${fn} const tone=gear_tone(); return { tone, silenced:tone_silenced };`)
  return run(lit, t, wheels, silenced) as { tone: boolean; silenced: boolean }
}

describe('the gear handle light and tone', () => {
  it('lights the handle in transit and remembers when it came on', () => {
    expect(handle({ ext: 0.5, t: 10 })).toMatchObject({ light: 1, lit: 10 })
    expect(handle({ ext: 0.5, t: 12, lit: 10 })).toMatchObject({ light: 1, lit: 10 })
    expect(handle({ ext: 1, t: 15, lit: 10 })).toMatchObject({ light: 0, lit: -1, greens: [1, 1, 1] })
  })

  it('keeps it on with UP selected until the gear is up', () => {
    expect(handle({ ext: 0.5, t: 10, up: true })).toMatchObject({ light: 1, greens: [0, 0, 0] })
    expect(handle({ ext: 0.01, t: 20, up: true, lit: 10 })).toMatchObject({ light: 0, lit: -1 })
  })

  it('gives each leg its own green, and keeps the handle light on while a folded strut is not down and locked (2.10.1.4, 2.10.1.5)', () => {
    expect(handle({ ext: 1, t: 10, harm: [0, 0.8, 0] })).toEqual({ light: 1, lit: 10, greens: [1, 0, 1] })
    expect(handle({ ext: 1, t: 10, harm: [0.75, 0, 0] }).greens).toEqual([0, 1, 1])
    expect(handle({ ext: 1, t: 10, harm: [0, 0, 0.71] }).greens).toEqual([1, 1, 0])
    expect(handle({ ext: 1, t: 10, harm: [0.69, 0.69, 0.69] })).toEqual({ light: 0, lit: -1, greens: [1, 1, 1] }) // damaged, still standing
  })

  it('carries the handle light on the handle as it moves, and leaves the silence button on the panel', () => {
    const lamp = points.cockpit.lamps.gear_warning
    expect(lamp.colour).toBe('red')
    const chain = (name: string): string[] => { const p = points.joints[name]?.parent; return p ? [name, ...chain(p)] : [name] }
    expect(chain(lamp.joint)).toEqual(['gear_handle_pull', 'gear_handle_twist', 'gear_handle', 'fixed']) // pulled, turned and thrown with it
    expect(chain('gear_silence')).toEqual(['gear_silence', 'fixed'])
    expect(source).toMatch(/\blit\.gear_warning=/)
  })

  it('flashes the handle with the beep under the wheels warning', () => {
    expect(handle({ ext: 0, t: 0.2, wheels: true, up: true }).light).toBe(1)
    expect(handle({ ext: 0, t: 0.8, wheels: true, up: true }).light).toBe(0)
    expect(handle({ ext: 0, t: 0.2, up: true }).light).toBe(0)
  })

  it('sounds the tone once the light has been on 15 s, or under the wheels warning', () => {
    expect(tone(10, 24.9, false, false).tone).toBe(false)
    expect(tone(10, 25, false, false).tone).toBe(true)
    expect(tone(-1, 25, true, false).tone).toBe(true)
  })

  it('holds the tone off once silenced, and lets the latch go when the condition clears', () => {
    expect(tone(10, 25, false, true)).toEqual({ tone: false, silenced: true })
    expect(tone(-1, 25, false, true)).toEqual({ tone: false, silenced: false })
  })

  it('drives the horn from the tone, resets on a spawn and offers the button to the dev hook', () => {
    expect(source).toMatch(/\n\t\taudio_horn\(gear_tone\(\)\|\|lamps_testing\);/)
    expect(source).toMatch(/\n\thandle_lit=-1; tone_silenced=false;/)
    expect(source).toMatch(/dev_silence=function\(\)\{ tone_silence\(\); return tone_silenced; \};/)
  })
})

// The MASTER CAUTION light and the warning tone silence button as click
// targets (#20): the light's press is one function the key and the click
// share (NATOPS 2.17.2.1), and the button next to the gear handle has a key
// and a joint of its own in the cockpit.
function caution_press(lit: boolean): { lamp: boolean; restacked: number; dirty: boolean } {
  const fn = /\nfunction caution_press\(\)\{[^\n]*\}\n/.exec(source)?.[0] ?? ''
  if (!fn) throw new Error('caution_press not found in engine.ts')
  const run = new Function('lit', `let caution_lamp=lit, caution_slots=['a'], advisory_slots=['b'], ddi_dirty=false, restacked=0; const cautions_restack=(s)=>{ restacked++; return s; };
    ${fn} caution_press(); return { lamp:caution_lamp, restacked, dirty:ddi_dirty };`)
  return run(lit) as { lamp: boolean; restacked: number; dirty: boolean }
}

describe('the MASTER CAUTION and silence button clicks', () => {
  it('clear the lit light, and pack the slots when it is out', () => {
    expect(caution_press(true)).toEqual({ lamp: false, restacked: 0, dirty: false })
    expect(caution_press(false)).toEqual({ lamp: false, restacked: 2, dirty: true }) // the cautions and the advisory line both
  })

  it('share the press between the key and the click, and count silence presses', () => {
    expect(source).toMatch(/if\(ch===key_of\("caution\.reset"\)\) caution_press\(\);/)
    expect(source).toMatch(/if\(ch===key_of\("tone\.silence"\)\) tone_silence\(\);/)
    expect(source).toMatch(/function tone_silence\(\)\{ tone_silenced=true; tone_presses\+\+; \}/)
    for (const [name, fn] of [['master_caution', 'caution_press'], ['gear_silence', 'tone_silence']]) for (const d of [1, -1]) {
      let pressed = 0
      expect(click({ [fn]: () => { pressed++ } }, name, d), `${name} ${d}`).toBe(true)
      expect(pressed, `${name} ${d}`).toBe(1)
    }
  })

  it('are the cockpit\'s own pushbuttons, the silence button bound to Shift+G with a settings label', () => {
    expect([points.joints.master_caution.momentary, points.joints.gear_silence.momentary]).toEqual([true, true])
    expect(points.cockpit.lamps.master_caution).toMatchObject({ joint: 'master_caution', colour: 'amber' }) // the light is the button
    const keys = readFileSync(fileURLToPath(new URL('./keys.ts', import.meta.url)), 'utf8')
    expect(keys).toMatch(/'tone\.silence': 'Shift\+KeyG'/)
    const settings = readFileSync(fileURLToPath(new URL('../components/SettingsDialog.tsx', import.meta.url)), 'utf8')
    expect(settings.match(/id: 'tone\.silence',\s*label: msg`Silence gear tone`,\s*group: 'systems'/g)?.length).toBe(1) // one row, which both tabs draw
    expect(/const BUTTONS = new Set\(\[[^\]]*'tone\.silence',/.test(settings)).toBe(true)
  })
})

// pit_new_light run whole against stand-ins: the inks of the legends' lighting groups and the glows of the lamps'
// colours, as pit_new_attach makes them, lit and dimmed for the frame
function lit_frame(c: { warn?: number; knobs?: Record<string, number>; tod?: string; unpowered?: boolean } = {}): { inks: Record<string, number>; glows: Record<string, number>; indexer: Record<string, number> } {
  const light = /\nfunction pit_new_light\(\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''
  const colours = /\nconst PIT_LAMPS=[^\n]*\n/.exec(source)?.[0] ?? ''
  const knob = /\nconst knobs=\{[^\n]*\nfunction knob_level\(k\)\{[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
  const state = /\nconst lighting=\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const fn = /\nfunction lighting_set\(\)\{[\s\S]*?lighting\.warn=[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!light || !colours || !knob || !state || !fn) throw new Error('pit_new_light, PIT_LAMPS or the interior lights not found in engine.ts')
  return new Function('THREE', 'c', 'shine', `const cfg={ tod:c.tod??"day" }, unpowered=!!c.unpowered, pit_values={}; ${knob} Object.assign(knobs,c.knobs||{}); ${state} ${fn} lighting_set(); if(c.warn!==undefined) lighting.warn=c.warn; ${colours}
    const glass=(k,indexer)=>{ const m=new THREE.MeshBasicMaterial(); m.userData.colour=k; m.userData.indexer=indexer; return m; };   // as pit_new_attach's glow makes them: one a colour, and the approach indexer's apart
    const inks=new Map(["panel","console","caution","placard","stencil"].map((g)=>[g,new THREE.MeshStandardMaterial()])), glows=new Map([...Object.keys(PIT_LAMPS).map((k)=>[k,glass(k,false)]),...Object.keys(PIT_LAMPS).map((k)=>["indexer:"+k,glass(k,true)])]);
    const pit_new={ fitted:{ lamps:new Map(), lit:new Map(), points:{ cockpit:{ lamps:{} } } }, faces:true, inks, glows }, ownship={ group:{ userData:{ pitnew:[{}] } } }, buses={ essential:true }, pit_shine=shine, pit_lamps={}, lamps_testing=false, pit_station=null;
    const sun=new THREE.DirectionalLight(), pit_sun=new THREE.DirectionalLight(), sun_dir=new THREE.Vector3(0,1,0), cockpit_cam=new THREE.PerspectiveCamera(), renderer={ shadowMap:{ needsUpdate:false } }, pit_shade=()=>{};   // the cockpit's own sun, which shades it in every preset
    ${light} pit_new_light();
    const hex=(indexer)=>Object.fromEntries([...glows].filter(([k])=>k.startsWith("indexer:")===indexer).map(([k,m])=>[k.replace("indexer:",""),m.color.getHex()]));
    return { inks:Object.fromEntries([...inks].map(([g,m])=>[g,m.emissiveIntensity])), glows:hex(false), indexer:hex(true) };`)(THREE, c, cockpit.shine) as { inks: Record<string, number>; glows: Record<string, number>; indexer: Record<string, number> }
}

// NATOPS 2.13.8.8: the HUD video camera's BIT button lights GO green for a good test, both lights dark otherwise
describe('the HUD video camera\'s lights', () => {
  const good = /\nfunction camera_test_good\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const at = (since: number) => new Function('sim_time', 'camera_test', `${good} return camera_test_good();`)(100 + since, 100) as boolean

  it('show GO from a second after the push for five, and dark before any', () => {
    expect(good).not.toBe('')
    expect([0, 0.9, 1, 5.9, 6].map(at)).toEqual([false, false, true, true, false])
    expect(new Function('sim_time', 'camera_test', `${good} return camera_test_good();`)(3, -Infinity)).toBe(false)
    expect(source).toMatch(/\n\tlit\.video_go=camera_test_good\(\);/)
    expect(source).toMatch(/radalt_on=true; radalt_test=-Infinity; camera_test=-Infinity;/) // a new flight starts without one
  })

  it('are round lenses on the cockpit, GO green over NO GO amber, beside their words', () => {
    const { video_go: go, video_no_go: no } = points.cockpit.lamps
    expect([go.colour, go.round, no.colour, no.round]).toEqual(['green', true, 'amber', true])
    expect(go.at[1]).toBeGreaterThan(no.at[1])
    expect(points.joints.camera_test.momentary).toBe(true)
  })
})

// The interior lights panel (NATOPS 2.6.2): MODE, INST PNL, CONSOLES, FLOOD,
// CHART and WARN/CAUT as the game sets them from the time of day, the lights
// key and the generators, driving the cockpit's knobs and dimming the lenses.
describe('the interior lights panel', () => {
  it('sets DAY with a dim instrument wash and everything else off by day', () => {
    expect(lights('day', false, false)).toEqual({ mode: 'day', instrument: 0.22, consoles: 0, flood: 0, chart: 0, warn: 1 })
    expect(lights('day', true, false).flood).toBe(0)
  })

  it('sets NITE at night, dims the lenses, and brings the panel, consoles and floods up, whatever the exterior lights master', () => {
    expect(lights('night', false, false)).toEqual({ mode: 'nite', instrument: 0.62, consoles: 1, flood: 1, chart: 1, warn: 0.55 })
    expect(lights('night', true, false)).toEqual(lights('night', false, false))
    expect(lights('day', true, false)).toEqual(lights('day', false, false))
  })

  it('lights the dials from INST PNL and each group of legends from its own knob', () => {
    const material = /\nfunction gauge_material\(tex\)\{[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? '', backlight = /\nfunction instrument_backlight\(\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''
    expect(material).not.toBe(''); expect(backlight).not.toBe('')
    const dial = (instrument: number) => new Function('THREE', 'instrument', `let backlight_state=""; const instrument_mats=[], lighting={ instrument:0.22, warn:1 }, lighting_set=()=>{ lighting.instrument=instrument; };
      ${material} ${backlight} const m=gauge_material(null), made=m.emissiveIntensity; instrument_backlight(); return [made, m.emissiveIntensity, instrument_mats.includes(m)];`)(THREE, instrument) as [number, number, boolean]
    expect(dial(0.62)).toEqual([0.22, 0.62, true]) // made at the level, and turned with INST PNL
    expect(lit_frame({ tod: 'night', knobs: { instrument: 0.5, consoles: 0.25, warn: 1 } }).inks).toEqual({ panel: 0.3, console: 0.15, caution: 0.6, placard: 0, stencil: 0 }) // a placard's and a yellow handle's lettering painted on, lit by no knob
    expect(lit_frame({ tod: 'night', knobs: { instrument: 1, consoles: 1, warn: 1 } }).inks.placard).toBe(0)
    expect(lit_frame({ tod: 'day' }).inks).toEqual({ panel: 0.6 * 0.22, console: 0, caution: 0.6, placard: 0, stencil: 0 }) // the pre-flight's levels by day
  })

  // The panels' integral lighting goes with both generators (2.6.2.8): lighting_set takes INST PNL and CONSOLES to 0,
  // and the legends are that lighting as the dials are. Every legend of the cockpit is in the panel group, but the
  // placards' lettering (details.py) and the yellow handles' black, which no lamp lights.
  it('takes the legends\' lighting down with the generators, as the dials\'', () => {
    expect([...new Set(points.cockpit.legends.map((l) => l.group))].filter((g) => g !== 'placard' && g !== 'stencil')).toEqual(['panel'])
    expect([...new Set(points.cockpit.legends.filter((l) => l.group === 'stencil').map((l) => l.joint))].sort()).toEqual(['brake_handle_twist', 'canopy_jettison', 'seat_override'])
    expect(source).toMatch(/color:group==="stencil"\?0x16181a:0xe6e6e0,/) // black on their yellow
    const dark = lit_frame({ tod: 'night', unpowered: true }).inks
    expect([dark.panel, dark.console, dark.caution]).toEqual([0, 0, 0]) // the caution panel's legends too, whatever WARN/CAUT reads
  })

  it('loses the integral lighting, the consoles and the floods with both generators', () => {
    const dark = lights('night', true, true)
    expect([dark.instrument, dark.consoles, dark.flood]).toEqual([0, 0, 0])
  })

  it('dims every warning, caution and advisory light by its colour with WARN/CAUT and NITE (2.6.2.1, 2.17.2.2)', () => {
    const colours = new Function(`${/\nconst PIT_LAMPS=[^\n]*\n/.exec(source)?.[0] ?? ''} return PIT_LAMPS;`)() as Record<string, number>
    const lighting = [...Object.values(points.cockpit.lamps).map((l) => l.colour), ...points.cockpit.legends.filter((l) => l.lamp).map((l) => l.colour ?? 'white')]
    // a glow for every colour the lamps and push lights' legends of any cockpit here light in, and white, a legend's where it names none (cockpit.ts fit): one the engine has no colour for lights black
    const assets = new URL('../assets/', import.meta.url)
    const others = readdirSync(assets).filter((f) => /cockpit.*\.json$/.test(f)).flatMap((f) => {
      const { lamps = {}, legends = [] } = (JSON.parse(readFileSync(new URL(f, assets), 'utf8')) as Partial<typeof points>).cockpit ?? {}
      return [...Object.values(lamps), ...legends.filter((l) => l.lamp)].map((l) => l.colour ?? 'white')
    })
    for (const colour of new Set([...lighting, ...others, 'white'])) expect(colour in colours || /^#[0-9a-f]{6}$/.test(colour), colour).toBe(true)
    const dimmed = lit_frame({ warn: 0.55 }).glows
    for (const [k, hex] of Object.entries(colours)) expect(dimmed[k], k).toBe(new THREE.Color(hex).multiplyScalar(0.55).getHex())
    expect(lit_frame({ warn: 1 }).glows).toEqual(colours)
    expect(lit_frame({ tod: 'night', knobs: { warn: 0 } }).glows.red).toBe(new THREE.Color(colours.red).multiplyScalar(0.2).getHex()) // NITE's floor at WARN/CAUT's stop
    expect(lit_frame({ warn: 0.55 }).indexer.green).toBe(new THREE.Color(colours.green).multiplyScalar(1).getHex()) // the approach indexer not by WARN/CAUT
  })

  // The AOA indexer knob on the HUD control panel dims the approach indexer's three lights alone (2.13.4.8.7): pit_new_attach
  // gives its lamps a glow of their own, apart from the warning lights of the same colours.
  it('dims the approach indexer by its own knob, apart from the warning lights of its colours', () => {
    const colours = new Function(`${/\nconst PIT_LAMPS=[^\n]*\n/.exec(source)?.[0] ?? ''} return PIT_LAMPS;`)() as Record<string, number>
    const r = lit_frame({ warn: 0.55, knobs: { indexer: 0.4 } })
    for (const k of ['green', 'amber', 'red']) expect([r.indexer[k], r.glows[k]], k).toEqual([new THREE.Color(colours[k]).multiplyScalar(0.4).getHex(), new THREE.Color(colours[k]).multiplyScalar(0.55).getHex()])
    const made = /\n\tconst glow=\(colour,lamp\)=>\{[^\n]*\n[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(made).not.toBe('')
    const glow = new Function('THREE', `${/\nconst PIT_LAMPS=[^\n]*\n/.exec(source)?.[0] ?? ''} const pit_new={ glows:new Map() }; ${made} return glow;`)(THREE) as (colour: string, lamp: string) => THREE.MeshBasicMaterial
    const lenses = ['indexer_slow', 'indexer_centre', 'indexer_fast'].filter((n) => points.cockpit.lamps[n])
    expect(lenses.length).toBe(3)
    const centre = glow(points.cockpit.lamps.indexer_centre.colour, 'indexer_centre')
    expect(glow(points.cockpit.lamps.indexer_centre.colour, 'indexer_centre')).toBe(centre) // one glow a colour, every lamp of it sharing it
    expect(glow(points.cockpit.lamps.indexer_centre.colour, 'gear_nose')).not.toBe(centre)
    expect(centre.userData).toEqual({ colour: points.cockpit.lamps.indexer_centre.colour, indexer: true })
  })

  it('drives the panel\'s four knobs from where they are turned, lit or not, and its LT TEST switch, and the floods and chart light from the levels', () => {
    const knob = /\nconst knobs=\{[^\n]*\nfunction knob_level\(k\)\{[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
    for (const [joint, k] of [['lights_instrument', 'instrument'], ['lights_console', 'consoles'], ['lights_flood', 'flood'], ['lights_chart', 'chart'], ['lights_warning', 'warn']]) {
      const levels = new Function(`const cfg={ tod:"night" }; ${knob} return { knobs, knob_level };`)() as { knobs: Record<string, number | null>; knob_level: (k: string) => number }
      const w = pit({ ...levels }).wires[joint]
      expect(w.read!(), joint).toBe(levels.knob_level(k)) // the pre-flight's level until turned
      w.set!(0.3)
      expect([levels.knobs[k], w.read!()], joint).toEqual([0.3, 0.3])
      expect(points.joints[joint].smooth, joint).toBe(true)
    }
    expect(lights('night', false, false, { flood: 0, chart: 0.4 })).toMatchObject({ flood: 0, chart: 0.4 }) // the chart light on its own knob, the floods off
    const state = /\nconst lighting=\{[^\n]*\n/.exec(source)?.[0] ?? '', set = /\nfunction lighting_set\(\)\{[\s\S]*?lighting\.warn=[^\n]*\n/.exec(source)?.[0] ?? ''
    const panel = new Function(`const cfg={ tod:"day" }, unpowered=false; ${knob} ${state} ${set} return { knobs, lighting, lighting_set };`)() as { knobs: Record<string, number | null>; lighting: Lights; lighting_set: () => void }
    const mode = pit({ ...panel }).wires.lights_mode
    expect([mode.read!(), points.joints.lights_mode.positions]).toEqual([1, 2]) // NORM by day, as the pre-flight leaves it
    mode.set!(0); panel.lighting_set()
    expect([panel.lighting.mode, panel.lighting.warn, mode.read!()]).toEqual(['nite', 0.7, 0]) // NVG: NITE's dim range (the game has no goggles)
    mode.set!(1); panel.lighting_set()
    expect([panel.lighting.mode, panel.lighting.warn]).toEqual(['day', 1])
    expect(source).toMatch(/\tchart_light\.intensity=pit\?0\.05\*lighting\.chart:0;/)
    expect(source).toMatch(/for\(const l of console_lights\) l\.intensity=pit\?0\.06\*Math\.max\(lighting\.consoles,lighting\.flood\):0;/)
    expect(source).toMatch(/cockpit_flood\.intensity=pit\?0\.12\*lighting\.flood:0;/)
  })
})

// The FIRE warning/extinguisher lights as pushbuttons (NATOPS 2.14.4): a click
// on one, or its key, shuts off that engine's fuel at the feed tank, and
// pushed again restores it.
describe('the FIRE lights as pushbuttons', () => {
  it('shut off and restore an engine\'s fuel, each light its own engine, as the keys do', () => {
    const fn = /\nfunction fire_press\(side\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(fn).not.toBe('')
    const pushes = (sides: number[]) => new Function('sides', `const secured=[false,false]; ${fn} const seen=[]; for(const s of sides){ fire_press(s); seen.push([...secured]); } return seen;`)(sides) as boolean[][]
    expect(pushes([0, 1, 0])).toEqual([[true, false], [true, true], [false, true]])
    expect(source).toMatch(/if\(ch===key_of\("secure\.port"\)\) fire_press\(0\);/)
    expect(source).toMatch(/if\(ch===key_of\("secure\.starboard"\)\) fire_press\(1\);/)
  })

  it('take a click on either FIRE light, each its own engine, but not in a replay', () => {
    for (const [name, side] of [['fire_left', 0], ['fire_right', 1]] as [string, number][]) {
      const pressed: number[] = []
      expect(click({ fire_press: (s: number) => { pressed.push(s) } }, name, 1)).toBe(true)
      expect(pressed, name).toEqual([side])
      expect(points.cockpit.lamps[name]).toMatchObject({ joint: name, colour: 'red' }) // the light is the button
    }
    expect(source).toMatch(/if\(!playback\)\{ const r=pit_reach\(f,e\.clientX,e\.clientY\);/) // a replay's controls are the recording's
  })
})

// The lights test (NATOPS 2.6.2.11): the LT TEST switch, spring-loaded off,
// lights every warning, caution and advisory light while it is held, and only
// with AC power on the aircraft. lamps_update and pit_new_light are run whole
// against stand-ins, one frame per call, on a cockpit fitted with every lamp of
// the points file and every push light's lit legends.
describe('the lights test', () => {
  const update = /\nfunction lamps_update\(out\)\{[\s\S]*?\n(?=\/\/ Radar altimeter)/.exec(source)?.[0] ?? ''
  const test = /\nfunction lights_switch\(\)\{[^\n]*\nfunction lights_test\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const light = /\nfunction pit_new_light\(\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''
  const stations = /\nconst PIT_STATIONS=[^\n]*\n/.exec(source)?.[0] ?? ''
  const down = /\nfunction handle_down\(st\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const alarm = /\nfunction rwr_alarm\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const disp = /\nfunction dispenser_lit\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  const jam = /\nfunction jammer_lamps\(\)\{[^\n]*\n[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
  // every light of the fitted cockpit: its lamps' glows and its push lights' lit legends (cockpit.ts fit)
  const lamps = Object.keys(points.cockpit.lamps), legends = [...new Set(points.cockpit.legends.filter((l) => l.lamp).map((l) => l.lamp!))]
  const rests: Record<string, number> = {}
  for (const c of Object.values(points.joints)) if (c.drive) rests[c.drive] = c.rest ?? rests[c.drive] ?? 0
  interface Light { on: boolean; writes: number }
  interface Rig { frame(held: boolean): Record<string, Light> }
  const rig = (c: { unpowered?: boolean; playback?: boolean; caution?: boolean; clicked?: number; fire?: boolean; essential?: boolean; batt?: boolean; seat?: boolean; spin?: string; ready?: boolean } = {}): Rig => {
    for (const [name, text] of [['lamps_update', update], ['lights_test', test], ['pit_new_light', light], ['PIT_STATIONS', stations], ['handle_down', down], ['rwr_alarm', alarm], ['dispenser_lit', disp], ['jammer_lamps', jam]]) if (!text) throw new Error(name + ' not found in engine.ts')
    return new Function('c', 'countermeasures', 'shine', 'wired', 'points', 'lamps', 'legends', 'rests', `let lamps_testing=false, unpowered=!!c.unpowered, handle_lit=-1, lights_clicked=c.clicked??-Infinity; const playback=c.playback?{}:null, playback_alarm=null, playback_dispensing=false, playback_radiating=null;
      const keys=new Set(), key_of=(a)=>a==="lights.test"?"Shift+KeyL":"None", held=(a)=>keys.has(key_of(a));
      ${test}${stations}${down}${alarm}${disp}${jam}
      const glow=()=>{ const m={ writes:0, userData:{} }; let shown=false; Object.defineProperty(m,"visible",{ get:()=>shown, set:(v)=>{ shown=v; m.writes++; } }); return m; };
      const f={ points, lamps:new Map(lamps.map((n)=>[n,glow()])), lit:new Map(legends.map((n)=>[n,glow()])), values:{ ...rests } };
      const pit_new={ fitted:f, faces:true, inks:new Map(), glows:new Map() }, pit_shine=shine, pit_wired=wired, pit_lamps={}, pit_values={}, pit_station=null;
      const STATE={extension:0,speedbrake:1,cas:2,jam:3,gear_harm:12}, out=[], own_burn=[0,0], own_burning=false, caution_lamp=!!c.caution, suite=countermeasures.fresh(false), ASPJ_TEST=20, recording=()=>false, accumulator_low=()=>false, electrics={ tie:true }, apu_ready=()=>!!c.ready, ground_power=()=>false, camera_test_good=()=>false;
      const faces_shown=()=>({ air:false, ground:false, ready:false, discharged:false, stations:[], indicator:{ fail:false, offset:false, special:false, limit:false, power:false } });
      const RWR={contacts:[], time:0, locked:()=>false, warned:()=>false, engaging:()=>false}, rwr_ai=()=>0, rwr_flash=()=>true, fuel_low=()=>false, fcs_jammed=()=>false, generators=()=>unpowered?[false,false]:[true,true], EMERGENCY_LIGHT=1, cfg={view:"cockpit",tod:"day"}, RADAR={stt:null}, hud_shoot=false, lighting={ mode:"day", instrument:0.22, warn:1 };
      const buses={ ac:!unpowered, essential:c.essential??true }, fed=()=>true, battery_switch=()=>!!c.batt, check_seat=()=>!!c.seat, fire_testing=()=>!!c.fire, cabin_feet=null, clock_elapsed=()=>0;
      const wheels_warning=()=>false, sim_time=0, glance=0, GEAR_COLLAPSE=0.7, flap_select=0, spin_switch=c.spin||"norm";
      const bar_switch="retract", ownship={ group:{ userData:{ pitnew:[{}] } }, gearTarget:1, barTarget:0, hook:0, hookTarget:0, grounded:false, gauges:undefined };
      const sun={ color:{}, intensity:1, visible:true }, pit_sun={ color:{ copy:()=>{} }, intensity:0, visible:false }, pit_shade=()=>{}, cockpit_cam={ position:{} }, sun_dir={}, renderer={ shadowMap:{ needsUpdate:false } };   // the cockpit's own sun, which shades it in every preset
      ${update}${light}
      return { frame(down){ if(down) keys.add("Shift+KeyL"); else keys.clear(); ownship.gauges={ hyd1:2.83, hyd2:2.83 }; lamps_update(out); ownship.gauges=undefined; pit_new_light();
        const r={}; for(const [n,m] of [...f.lamps,...f.lit]) r[n]={ on:m.visible, writes:m.writes }; return r; } };`)(c, countermeasures, cockpit.shine, cockpit.wired, points, lamps, legends, rests) as Rig
  }
  const lit = (r: Record<string, Light>) => Object.keys(r).filter((n) => r[n].on).sort()

  it('lights every light while held, those no condition drives and the push lights\' legends too', () => {
    const r = rig().frame(true)
    expect(lit(r)).toEqual(Object.keys(r).sort())
    expect(Object.keys(r).length).toBe(lamps.length + legends.length)
    expect(Object.keys(r).length).toBeGreaterThan(55)
  })

  it('lights the three FIRE lights and both BLEEDs through a fire and bleed air test, and BATT SW, CK SEAT and SPN RCVY on their conditions (2.14.5, 2.5.3.3)', () => {
    expect(lit(rig({ fire: true }).frame(false))).toEqual(['bleed_left', 'bleed_right', 'fire_auxiliary', 'fire_left', 'fire_right'])
    expect(lit(rig({ batt: true }).frame(false))).toEqual(['caution_battery'])
    expect(lit(rig({ seat: true }).frame(false))).toEqual(['caution_seat'])
    expect(lit(rig({ spin: 'rcvy' }).frame(false))).toEqual(['spin_recovery_light']) // SPN RCVY with the SPIN switch at RCVY (#141, 2.8.5.6)
    expect(lit(rig({ ready: true }).frame(false))).toEqual(['auxiliary_ready']) // the APU's READY with it up to speed (#133, 2.4.2)
  })

  it('lights nothing with the essential bus dead, the test and the latched MASTER CAUTION included (#116)', () => {
    expect(lit(rig({ essential: false, caution: true, fire: true }).frame(true))).toEqual([])
  })

  it('holds a driven light on through the test rather than putting it out and back each frame', () => {
    const r = rig()
    r.frame(true)
    r.frame(true)
    expect(r.frame(true).caution_fuel.writes).toBe(1)
  })

  it('puts out what no condition drives on release, and leaves the rest to their conditions', () => {
    const r = rig({ caution: true })
    r.frame(true)
    expect(lit(r.frame(false))).toEqual(['master_caution'])
  })

  it('does nothing without AC power, or in a replay', () => {
    expect(lit(rig({ unpowered: true }).frame(true))).toEqual([])
    expect(lit(rig({ playback: true }).frame(true))).toEqual([])
    expect(lit(rig().frame(false))).toEqual([])
    expect(lit(rig({ unpowered: true, clicked: -1 }).frame(false))).toEqual([])
  })

  it('runs two seconds from a click on the switch, which a click cannot hold', () => {
    const r = rig({ clicked: -1.9 }).frame(false) // sim_time 0: clicked 1.9 s ago
    expect(lit(r)).toEqual(Object.keys(r).sort())
    expect(lit(rig({ clicked: -2 }).frame(false))).toEqual([])
    expect(lit(rig({ playback: true, clicked: -1 }).frame(false))).toEqual([])
  })

  it('shows TEST on the cockpit\'s LT TEST switch while the test runs, a click putting it there, and starts a fresh jet at OFF', () => {
    const scope: Record<string, unknown> = { lights_switch: () => false, lights_clicked: -Infinity, glance: 7 }, w = pit(scope).wires.lights_test
    expect(w.read!()).toBe(1) // TEST, OFF
    scope.lights_switch = () => true
    expect(w.read!()).toBe(0)
    scope.lights_switch = () => false
    expect(click(scope, 'lights_test', 1)).toBe(true)
    expect(scope.lights_clicked).toBe(7) // held two seconds of the pilot's time, as a hand would
    expect(points.joints.lights_test).toMatchObject({ positions: 2, rest: 1, springs: [0] })
    expect(source).toMatch(/\n\tlights_clicked=-Infinity;[^\n]*\n\texterior\.landing=/)
  })

  it('is held on Shift+L, beside the lights key, and offered in the Keys and Buttons tabs', () => {
    const keys = readFileSync(fileURLToPath(new URL('./keys.ts', import.meta.url)), 'utf8')
    expect(keys).toMatch(/'lights\.test': 'Shift\+KeyL'/)
    const settings = readFileSync(fileURLToPath(new URL('../components/SettingsDialog.tsx', import.meta.url)), 'utf8')
    expect(settings.match(/id: 'lights\.test',\s*label: msg`Lights test`,\s*group: 'systems'/g)?.length).toBe(1) // one row, which both tabs draw
    expect(/const BUTTONS = new Set\(\[[^\]]*'lights\.test',/.test(settings)).toBe(true)
  })
})

// The hydraulic pressure indicator (FO-5 item 47, NATOPS 2.7.1): HYD 1 and HYD 2
// on their own pointers, each from its own engine's pump (#150), drawn on a dial
// of the cockpit as either pressure moves.
describe('the hydraulic pressure indicator', () => {
  it('reads HYD 1 off the left engine and HYD 2 off the right, each on its own', () => {
    const expression = /\n\t\thyd1:(gL>0\.03\?2\.83:0), hyd2:(gR>0\.03\?2\.83:0),/.exec(source)
    expect(expression).not.toBeNull()
    const read = (gL: number, gR: number) => new Function('gL', 'gR', `return [${expression![1]}, ${expression![2]}];`)(gL, gR) as number[]
    expect([read(0.6, 0.6), read(0, 0.6), read(0.6, 0), read(0, 0)]).toEqual([[2.83, 2.83], [0, 2.83], [2.83, 0], [0, 0]])
  })
  it('draws a pointer for each, labelled 1 and 2, turned from its zero by its own gauge, and redraws as either moves', () => {
    const lift = (name: string) => { const start = source.indexOf(`function ${name}(`); expect(start, name).toBeGreaterThan(0); const rest = source.slice(start); return rest.slice(0, (/\n(?=\S)/.exec(rest.slice(1))?.index ?? rest.length) + 1) }
    const sizes = /\nconst STANDBY_C=[^\n]*\n/.exec(source)?.[0] ?? '', rates = /\nconst HYD_ZERO=[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(sizes).not.toBe(''); expect(rates).not.toBe('')
    const face = (one: number, two: number) => new Function('one', 'two', `${sizes} ${rates} const rotate=[], text=[]; let updated=false;
      const x=new Proxy({}, { get:(t,k)=>k==='rotate'?(a)=>rotate.push(a):k==='fillText'?(s)=>text.push(String(s)):()=>{}, set:()=>true });
      ${lift('face_context')} ${lift('face_start')} ${lift('face_needle')} ${lift('face_tick')} ${lift('face_label')} ${ts.transpileModule(lift('hyd_face'), { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText}
      const f={ canvas:{ getContext:()=>x }, scale:1, tex:{ set needsUpdate(v){ updated=v; } } }; hyd_face(f,one,two); return { rotate, text, updated, zero:HYD_ZERO };`)(one, two) as { rotate: number[]; text: string[]; updated: boolean; zero: number }
    const d = face(2.83, 1)
    expect(d.rotate.map((a) => +a.toFixed(6))).toEqual([d.zero + 1, d.zero + 2.83].map((a) => +a.toFixed(6))) // HYD 2's pointer, then HYD 1's over it
    expect(d.zero).toBeCloseTo(-0.75 * Math.PI, 9) // 0 psi at the lower left
    expect(d.text).toEqual(expect.arrayContaining(['HYD', 'PSI X 1000', '1', '2', '0', '5']))
    expect(d.updated).toBe(true)
    expect(source).toMatch(/\{ const f=dial\("hydraulic_pressure",256,gauge_material\); if\(f\) u\.hydraulic=\{ \.\.\.f, one:null, two:null \}; \}/)
    const block = /\n\t\{ const h=ownship\.group\.userData\.hydraulic,[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(block, "pit_new_light's hydraulic gauge").not.toBe('')
    const drawn: number[][] = []
    const frame = new Function('ownship', 'hyd_face', block) as (o: unknown, d: (f: unknown, one: number, two: number) => void) => void
    const h = { one: null, two: null }
    for (let i = 0; i < 100; i++) frame({ group: { userData: { hydraulic: h } }, gauges: { hyd1: 2.83 - i * 1e-5, hyd2: 2.83 } }, (_, one, two) => drawn.push([one, two]))
    expect(drawn).toEqual([[2.83, 2.83]]) // drawn once: a needle's change under a pixel draws nothing
    frame({ group: { userData: { hydraulic: h } }, gauges: { hyd1: 0, hyd2: 2.83 } }, (_, one, two) => drawn.push([one, two]))
    expect(drawn).toEqual([[2.83, 2.83], [0, 2.83]])
  })
})

// The E/U BATT voltmeter (NATOPS 2.5.3.2, #333) on the ELEC panel: E's needle and U's, each its own battery's
// volts, drawn on a dial of the cockpit as either moves.
describe('the E/U BATT voltmeter', () => {
  it('draws E\'s needle on the left half and U\'s on the right, each turned by its battery\'s volts, and redraws as either moves', () => {
    const lift = (name: string) => { const start = source.indexOf(`function ${name}(`); expect(start, name).toBeGreaterThan(0); const rest = source.slice(start); return rest.slice(0, (/\n(?=\S)/.exec(rest.slice(1))?.index ?? rest.length) + 1) }
    const sizes = /\nconst STANDBY_C=[^\n]*\n/.exec(source)?.[0] ?? '', scale = /\nconst VOLT_TOP=[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(sizes).not.toBe(''); expect(scale).not.toBe('')
    const face = (e: number, u: number) => new Function('THREE', 'e', 'u', `const D2R=Math.PI/180; ${sizes} ${scale} const rotate=[], text=[]; let updated=false;
      const x=new Proxy({}, { get:(t,k)=>k==='rotate'?(a)=>rotate.push(a):k==='fillText'?(s)=>text.push(String(s)):()=>{}, set:()=>true });
      ${['face_context', 'face_start', 'face_needle', 'face_tick', 'face_label', 'volt_step', 'volt_turn', 'volt_face'].map(lift).join('\n')}
      const f={ canvas:{ getContext:()=>x }, scale:1, tex:{ set needsUpdate(v){ updated=v; } } }; volt_face(f,e,u); return { rotate, text, updated };`)(THREE, e, u) as { rotate: number[]; text: string[]; updated: boolean }
    const d = face(28, 16), deg = (a: number) => +(a * 180 / Math.PI).toFixed(6)
    expect(d.rotate.map(deg)).toEqual([-(35 + 1 / 9 * 110), 145].map((a) => +a.toFixed(6))) // E at 28 V, a division below 30; U at 16 V, its stop
    expect(d.text).toEqual(expect.arrayContaining(['BATT', 'E', 'U', '20', '30']))
    expect(d.updated).toBe(true)
    expect(face(24, 24).rotate.map(deg)).toEqual([-(35 + 3 / 9 * 110), 35 + 3 / 9 * 110].map((a) => +a.toFixed(6))) // mirror images at one voltage
    expect(source).toMatch(/\{ const f=dial\("battery",256,gauge_material\); if\(f\) u\.battery=\{ \.\.\.f, e:null, u:null \}; \}/)
    expect(points.cockpit.dials.battery, 'the voltmeter\'s dial in the points file').toBeDefined()
  })

  it('redraws as a needle moves something seen, not every frame a draining battery takes a hundred-thousandth of a volt off', () => {
    const block = /\n\t\{ const b=ownship\.group\.userData\.battery,[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(block, "pit_new_light's voltmeter").not.toBe('')
    const drawn: number[][] = []
    const frame = new Function('ownship', 'volt_face', block) as (o: unknown, d: (f: unknown, e: number, u: number) => void) => void
    const b = { e: null, u: null }
    const at = (e: number, u?: number) => frame({ group: { userData: { battery: b } }, gauges: { voltsE: e, voltsU: u } }, (_, de, du) => drawn.push([de, du]))
    for (let i = 0; i < 300; i++) at(24 - i * 1e-5, 28) // E carrying the bus, 1/600 of its 3.5 V a second at 60 frames a second
    expect(drawn).toEqual([[24, 28]])
    at(23.9, 28)
    at(23.9)
    expect(drawn).toEqual([[24, 28], [23.9, 28], [23.9, 16]]) // U off (no reading): its stop
  })
})
