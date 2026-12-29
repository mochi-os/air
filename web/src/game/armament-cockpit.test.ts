// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import * as armament from './armament'
import * as countermeasures from './countermeasures'
import * as communication from './communication'
import * as identification from './identification'
import * as mids from './mids'
import * as stores from './stores'
import * as delivery from './delivery'
import * as jdam from './jdam'
import * as THREE from 'three'
import ts from 'typescript'
import { fit, fly, press as work, release, step, type Fitted, type Points } from './cockpit'
import { KEY_DEFAULTS } from './keys'

// The cockpit's side of the master arm panel (G5: #7, #109): what a spawn finds,
// the MASTER ARM switch and what it holds, the A/A master mode button, the
// selective and emergency jettison controls, the fire extinguisher and the
// STORES page's ARM status. engine.ts cannot be imported (WebGL at module
// scope), so its functions are lifted as text and run around the real modules,
// with stand-ins for the jet.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = source.indexOf(`function ${name}(`)
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}
function line(name: string): string {
  const m = new RegExp(`\\n(?:const|let) ${name}=[^\\n]*\\n`).exec(source)
  if (!m) throw new Error(`${name} not found in engine.ts`)
  return m[0]
}
const press = /\nfunction pit_press\(action,direction\)\{ const d=[\s\S]*?\n\t\} \}\n/.exec(source)?.[0] ?? ''
// the panels' state and how a spawn leaves it, as the engine declares them
const panels = /\nconst CODES=[\s\S]*?\nfunction arm_sense\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
const modules = { armament, countermeasures, communication, identification, mids, stores, delivery, jdam }
interface Jet { grounded?: boolean; handle?: number; gear?: number; rounds?: number; missiles?: number; amraams?: number; master?: string; pushed?: boolean[]; aircraft?: string; book?: { stores: { station: number; lateral: number }[] }; fixed?: number[] }
// cockpit runs a body against the panels in a jet flying clean with the gear up, armed as an air start leaves it
function cockpit<T>(body: string, o: Jet = {}): T {
  for (const [name, text] of [['pit_press', press], ['the panels', panels]]) if (!text) throw new Error(name + ' not found in engine.ts')
  return new Function('o', ...Object.keys(modules), `const SHIP={ channels:[305000,262500,275800,318500], icls:11 }, secured=o.pushed||[false,false], D2R=Math.PI/180;
    let sim_time=0, glance=0, master=o.master||"nav", playback=null, apu_accumulator=0.4, isolate_clicked=3, taping="off", ufc_dirty=false, ddi_dirty=false, recalled=0;
    const ownship={ gearTarget:o.handle??1, gear:o.gear??1, rounds:o.rounds??578, msl:o.missiles??2, amraam:o.amraams??4, failures:[7], loadout:{}, aircraft:o.aircraft }, on_ground=()=>!!o.grounded;
    const said=[], notice=(t)=>said.push(t), translate=(t)=>t, dropped=[], EMERGENCY_KEEPS={ a10c:[1,11] }, stores_catalog=()=>o.book, stores_throws=(station)=>!(o.fixed||[]).includes(station), jettison_stations=(stations,what)=>{ dropped.push([stations,what]); return true; }, ddi_recall=()=>{ recalled++; };
    ${line('EMERGENCY_HOLD')} ${line('EMERGENCY_PAIRS')} ${line('emergency')} ${lift('handle_down')} ${panels} ${lift('ddi_family')} ${lift('set_master')} ${lift('gun_acquisition')} const RADAR={ auto:false, acm:'bst' }; ${line('air_weapon')} ${lift('air_press')} ${lift('ground_press')} ${lift('next_master')} ${lift('jettison_press')} ${lift('emergency_steps')} ${lift('emergency_update')} ${press}
    systems_fresh(!o.grounded); ${body}`)(o, ...Object.values(modules)) as T
}

// The detailed cockpit (#308) as the engine works it: cockpit.ts fits the points file's joints, each a node under its
// parent at rest, and engine.ts's pit_wiring, pit_new_click and pit_new_wire, their types stripped, tie each control
// to the game, in a scope that hands every name they reach the test's state, the real armament and countermeasures,
// or a stand-in answering everything.
const points = JSON.parse(readFileSync(fileURLToPath(new URL('../assets/fa18c-cockpit.json', import.meta.url)), 'utf8')) as Points
const loose: unknown = new Proxy(function () {}, { get: (_t, k) => (k === Symbol.toPrimitive ? () => 0 : loose), apply: () => loose })
const legend = (joint: string) => points.cockpit.legends.filter((l) => l.joint === joint).map((l) => l.text)
function wired(scope: Record<string, unknown>) {
  const root = new THREE.Group(), nodes = new Map<string, THREE.Object3D>()
  const node = (name: string): THREE.Object3D => {
    const made = nodes.get(name)
    if (made) return made
    const o = new THREE.Object3D(); o.name = name; nodes.set(name, o)
    const parent = points.joints[name]?.parent
    ;(parent ? node(parent) : root).add(o)
    return o
  }
  for (const name of Object.keys(points.joints)) node(name)
  const f = fit(root, points, () => new THREE.MeshBasicMaterial())
  const text = ts.transpileModule(['pit_wiring', 'pit_new_wire', 'pit_new_spring', 'pit_answering', 'pit_new_click'].map(lift).join('\n'), { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText
  Object.assign(scope, { pit_wires: null, pit_answers: new WeakMap(), pit_wire_lists: new WeakMap(), pit_work: work, pit_let: release, pit_step: step, setTimeout: (fn: () => void) => fn(), armament, countermeasures }, { ...scope })
  const world = new Proxy(scope as Record<string | symbol, unknown>, {
    has: (t, k) => k in t || !(k in globalThis),
    get: (t, k) => (k in t ? t[k] : k === Symbol.unscopables ? undefined : loose),
    set: (t, k, v) => { t[k] = v; return true },
  })
  const engine = new Function('world', `with(world){ ${text}\n return { click:pit_new_click, wire:pit_new_wire }; }`)(world)
  return {
    f,
    click: (name: string, d: number) => engine.click(f, { name, x: 0, y: 0, radius: 1, depth: 1, world: new THREE.Vector3() }, d) as boolean,
    frame: () => { fly(f, engine.wire(f, {})); return f },
  }
}
// drawn: a control's drive as the cockpit was flown; turned: how far its node stands turned about its own axis
const drawn = (f: Fitted, name: string) => f.values[points.joints[name].drive!]
const turned = (f: Fitted, name: string) => { const q = f.nodes.get(name)!.quaternion, axis = new THREE.Vector3().fromArray(points.joints[name].axis!).normalize(); return 2 * Math.atan2(new THREE.Vector3(q.x, q.y, q.z).dot(axis), q.w) }

describe('what a spawn finds', () => {
  interface Found { arm: boolean; select: string; stations: number[]; discharged: boolean; dispenser: string; jammer: string; receiver: boolean; one: [boolean, unknown, number]; two: [boolean, unknown, number, number]; landing: number; codes: unknown; held: boolean; terminal: boolean; flag: boolean; failures: number[]; accumulator: number; clicks: number[]; taping: string }
  const found = (o: Jet) => cockpit<Found>(`arms.stations=[5]; arms.discharged=true; extinguish_flag=true; systems_fresh(!o.grounded);
    return { arm:arms.arm, select:arms.select, stations:arms.stations, discharged:arms.discharged, dispenser:suite.dispenser, jammer:suite.jammer, receiver:suite.receiver.power,
      one:[uhf.one.on,uhf.one.channel,communication.selected(uhf.one)], two:[uhf.two.on,uhf.two.channel,communication.selected(uhf.two),uhf.two.stored], landing:uhf.panel.channel,
      codes:squawk.transponder.codes, held:squawk.held, terminal:terminal.on, flag:extinguish_flag, failures:ownship.failures, accumulator:apu_accumulator, clicks:[isolate_clicked,emergency_clicked], taping };`, o)
  it('is armed, dispensing and listening in the air', () => {
    expect(found({})).toMatchObject({ arm: true, select: 'safe', stations: [], discharged: false, dispenser: 'on', jammer: 'receive', receiver: true })
  })
  it('is safe, with the dispenser and the jammer off, on the wheels', () => {
    expect(found({ grounded: true })).toMatchObject({ arm: false, dispenser: 'off', jammer: 'off', receiver: true })
  })
  it('has both radios on, comm 1 on the ship\'s first preset and comm 2 on its second, and the ILS selector on the ship\'s channel', () => {
    expect(found({})).toMatchObject({ one: [true, 1, 305000], two: [true, 2, 262500, 262500], landing: 11 })
  })
  it('has the IFF on with the mission\'s codes and its mode 4 keys, and the Link 16 terminal on', () => {
    expect(found({})).toMatchObject({ codes: { one: '11', two: '0000', three: '1200' }, held: true, terminal: true })
  })
  it('starts again with no extinguisher press pending, no station failed, a charged APU accumulator and the recorder at AUTO', () => {
    expect(found({})).toMatchObject({ flag: false, failures: [], accumulator: 1, clicks: [-Infinity, -Infinity], taping: 'automatic' })
  })
  it('is how every flight starts: by where it starts, and armed on a respawn into a match', () => {
    expect(source).toMatch(/\n\tsystems_fresh\(!wheels\);/)
    expect(source).toMatch(/\nfunction on_wheels\(st\)\{ return st==="carrier"\|\|st==="deck"\|\|st==="runway"\|\|st==="apron"; \}/) // safe on the wheels at every ground start, the parked ones too (#133)
    expect(source).toMatch(/update_rails\(ownship, ownship\.msl\); systems_fresh\(true\); Object\.assign\(hmd,helmet\.fresh\(true,hmd\.error,hmd\.direction\)\); \}/) // a fresh jet's helmet too, aligned
  })
})

describe('the MASTER ARM switch', () => {
  it('goes up to ARM and down to SAFE, and changes over on its key', () => {
    expect(cockpit('const r=[arms.arm]; pit_press("arm",-1); r.push(arms.arm); pit_press("arm",-1); r.push(arms.arm); pit_press("arm",1); r.push(arms.arm); pit_press("arm",0); r.push(arms.arm); pit_press("arm",0); r.push(arms.arm); return r;'))
      .toEqual([true, false, false, true, false, true])
  })
  it('unboxes SIM going to ARM, by its key or a click, and keeps it going to SAFE (#22)', () => {
    expect(cockpit('arms.arm=false; arms.sim=true; const r=[]; pit_press("arm",1); r.push(arms.sim); arms.arm=false; arms.sim=true; pit_press("arm",0); r.push(arms.sim); arms.sim=true; pit_press("arm",-1); r.push(arms.sim); return r;'))
      .toEqual([false, false, true]) // up, changed over to ARM, then down to SAFE
    const arms = armament.fresh(false), pit = wired({ arms })
    arms.sim = true
    pit.click('master_arm', 1)
    expect([arms.arm, arms.sim]).toEqual([true, false]) // a click throws it to ARM
  })
  it('has a key, U, for the views without the panel', () => {
    expect(KEY_DEFAULTS.arm).toBe('KeyU')
    expect(source).toMatch(/if\(ch===key_of\("arm"\)\) pit_press\("arm",0\);/)
  })
  it('holds the gun: the trigger fires only at ARM', () => {
    expect(source).toMatch(/\n\tinput\.guns=hotas\.trigger&&\(master==="gun"\|\|surfaced\(\)&&delivery\.gunnery\(sms_delivery\)!==""\)&&arms\.arm&&fed\(3,"b"\);/) // GUN, or A/G with GUN boxed (aiming.test.ts)
  })
  // trigger_missile's own closing brace stands alone, so the lift stops short of it
  const fired = (arm: boolean, master: string, down = false, match = false) => new Function('arm', 'master', 'down', 'match', `let fired="", missile_flag=false; const said=[], arms={ arm }, mc=()=>({ one:true, two:true }), notice=(t)=>said.push(t), translate=(t)=>t, weapons_hold=false, ownship={ launching:false, gear:1, msl:2 }, MULTIPLAYER=match, has_enemy=false;
    const bay_holds=()=>false, heater_next=()=>"", trigger_amraam=()=>{ fired="amraam"; }, launch_missile=()=>{ fired="sidewinder"; return true; }, cheat=()=>false, audio_launch=()=>{}, update_rails=()=>{}, seeker_now={ quarry:null }, lost=()=>down; ${lift('trigger_missile')}
} trigger_missile(); return match ? [fired, said, missile_flag, ownship.msl] : [fired, said];`)(arm, master, down, match) as [string, string[]]
  it("in a match, raises the heater's trigger edge and leaves the round to the server's word (#280)", () => {
    expect(fired(true, '9m', false, true)).toEqual(['', [], true, 2])
  })
  it('fires nothing from the wreck, with any weapon (#272)', () => {
    expect(fired(true, '9m', true)).toEqual(['', []]); expect(fired(true, '120c', true)).toEqual(['', []])
  })
  it('holds the missiles on their rails at SAFE, and says why', () => {
    expect(fired(true, '9m')).toEqual(['sidewinder', []]); expect(fired(true, '120c')).toEqual(['amraam', []])
    expect(fired(false, '9m')).toEqual(['', ['MASTER ARM SAFE']]); expect(fired(false, '120c')).toEqual(['', ['MASTER ARM SAFE']])
  })
  it('says nothing for the trigger pulled in the navigation or A/G master mode, neither of which selects a weapon here', () => {
    expect(fired(false, 'nav')).toEqual(['', []])
    expect(fired(false, 'ag')).toEqual(['', []]); expect(fired(true, 'ag')).toEqual(['', []])
  })
})

describe('the A/A master mode button', () => {
  const mode = (o: Jet, body = 'pit_press("mode.air",0); return master;') => cockpit<string>(body, o)
  it('enters A/A from NAV on the gun, the weapon a flight starts with selected there', () => {
    expect(mode({})).toBe('gun')
  })
  it('enters it on the first weapon aboard when that one is spent: a Sidewinder, then an AMRAAM', () => {
    expect(mode({ rounds: 0 })).toBe('9m')
    expect(mode({ rounds: 0, missiles: 0 })).toBe('120c')
    expect(mode({ rounds: 0, missiles: 0, amraams: 0 })).toBe('gun') // nothing aboard: the gun, empty
  })
  it('returns to the weapon last selected in A/A, if it is still aboard', () => {
    expect(mode({}, 'set_master("120c"); set_master("nav"); pit_press("mode.air",0); return master;')).toBe('120c')
    expect(mode({ amraams: 0 }, 'set_master("120c"); set_master("nav"); pit_press("mode.air",0); return master;')).toBe('9m')
    expect(mode({}, 'set_master("9m"); set_master("nav"); pit_press("mode.air",0); return master;')).toBe('9m')
  })
  it('deselects A/A when pressed in it, which is NAV', () => {
    expect(mode({ master: '9m' })).toBe('nav')
    expect(mode({}, 'pit_press("mode.air",0); pit_press("mode.air",0); return master;')).toBe('nav')
  })
  it('recalls the displays for the mode it changes to', () => {
    expect(cockpit('pit_press("mode.air",0); const a=recalled; pit_press("mode.air",0); return [a,recalled];')).toEqual([1, 2])
  })
})

describe('the A/G master mode button', () => {
  it('selects the A/G master mode from NAV or A/A, and deselects it when pressed in it, which is NAV (2.13.2)', () => {
    expect(cockpit('pit_press("mode.ground",0); return master;')).toBe('ag')
    expect(cockpit('pit_press("mode.ground",0); return master;', { master: '9m' })).toBe('ag')
    expect(cockpit('pit_press("mode.ground",0); pit_press("mode.ground",0); return master;')).toBe('nav')
  })
  it('opens on the stores page and the radar with the HSI between them, and on NAV\'s layout with air-to-ground closed', () => {
    const shown = (surface: boolean, master: string) =>
      new Function('SURFACE', 'master', `let ddi_dirty=false; const ddi_state={}; ${line('ddi_sets')} ${lift('ddi_family')} ${lift('ddi_recall')} ddi_recall(); return ["left","center","right"].map((d)=>ddi_state[d].page);`)(surface, master)
    expect(shown(true, 'ag')).toEqual(['sms', 'hsi', 'rdr'])
    expect([shown(false, 'ag'), shown(false, 'nav'), shown(true, 'nav')]).toEqual(Array(3).fill(['chklst', 'hsi', 'fuel']))
  })
  it('recalls A/G\'s own displays, which keep their own selections', () => {
    expect(cockpit('pit_press("mode.ground",0); return [recalled,ddi_family()];')).toEqual([1, 'ag'])
    expect(cockpit('pit_press("mode.ground",0); return ddi_family();', { master: '120c' })).toBe('ag')
  })
  it('leaves the A/A weapon to return to: the A/A button enters A/A from A/G on it', () => {
    expect(cockpit('set_master("120c"); pit_press("mode.ground",0); const a=[master,air_weapon]; pit_press("mode.air",0); return [...a,master];')).toEqual(['ag', '120c', '120c'])
  })
  it('gives the stick\'s weapon select A/A from A/G, as from NAV', () => {
    expect(cockpit('pit_press("mode.ground",0); return next_master();')).toBe('gun')
  })
})

describe('the selective jettison controls', () => {
  it('turn the SELECT JETT knob a position a click, clockwise on a right click', () => {
    expect(cockpit('const r=[arms.select]; pit_press("jettison.select",1); r.push(arms.select); pit_press("jettison.select",-1); pit_press("jettison.select",-1); r.push(arms.select); pit_press("jettison.select",0); r.push(arms.select); return r;'))
      .toEqual(['safe', 'right', 'left', 'safe'])
  })
  it('light and put out a station\'s select button by its station number', () => {
    expect(cockpit('pit_press("jettison.station.5",0); pit_press("jettison.station.8",0); const a=[...arms.stations]; pit_press("jettison.station.5",0); pit_press("jettison.station.4",0); return [a,arms.stations];')).toEqual([[5, 8], [8]])
  })
  const jett = (setup: string, o: Jet = {}) => cockpit<{ dropped: [number[], string][]; said: string[] }>(`${setup} pit_press("jettison.release",0); return { dropped, said };`, o)
  it('drop the selected stations\' stores, or their racks, with the JETT button', () => {
    expect(jett('arms.select="stores"; arms.stations=[7,3];')).toEqual({ dropped: [[[3, 7], 'stores']], said: [] })
    expect(jett('arms.select="rack"; arms.stations=[5];')).toEqual({ dropped: [[[5], 'rack']], said: [] })
    expect(jett('arms.select="left"; arms.stations=[5];').dropped).toEqual([[[4], 'stores']])
  })
  it('drop nothing at SAFE or with no station selected, and say nothing', () => {
    expect(jett('arms.stations=[5];')).toEqual({ dropped: [], said: [] })
    expect(jett('arms.select="stores";')).toEqual({ dropped: [], said: [] })
  })
  it('refuse with MASTER ARM at SAFE, and say so', () => {
    expect(jett('arms.arm=false; arms.select="stores"; arms.stations=[5];')).toEqual({ dropped: [], said: ['MASTER ARM SAFE'] })
  })
  it('refuse on the wheels, with the gear handle down or a gear not up and locked, and say so', () => {
    const set = 'arms.arm=true; arms.select="stores"; arms.stations=[5];'
    expect(jett(set, { grounded: true })).toEqual({ dropped: [], said: ['JETTISON: GEAR'] })
    expect(jett(set, { handle: 0 })).toEqual({ dropped: [], said: ['JETTISON: GEAR'] })
    expect(jett(set, { gear: 0.5 })).toEqual({ dropped: [], said: ['JETTISON: GEAR'] })
  })
  it('have the JETT button in the knob: a click on it releases, and turns the knob no position (#145)', () => {
    expect(legend('jettison_select_button')).toEqual(['JETT'])
    expect(points.joints.jettison_select_button.axis).toEqual(points.joints.jettison_select.axis) // in the knob's centre, pushed along its axis
    expect(points.joints.jettison_select_button.momentary).toBe(true)
    const pressed: string[] = [], arms = armament.fresh(true)
    const pit = wired({ arms, pit_press: (action: string, d: number) => pressed.push(`${action} ${d}`) })
    for (const d of [1, -1]) pit.click('jettison_select_button', d)
    expect([pressed, arms.select]).toEqual([['jettison.release 0', 'jettison.release 0'], 'safe'])
  })
  it('keep the tanks key behind MASTER ARM too', () => {
    expect(source).toMatch(/if\(ch===key_of\("jettison\.tanks"\)\)\{[^\n]*\n\t\t\tif\(!arms\.arm\) notice\(translate\("MASTER ARM SAFE"\)\);[^\n]*\n\t\t\telse if\(on_ground\(\)\|\|handle_down\(ownship\)\) notice\(translate\("JETTISON: GEAR"\)\);/)
  })
})

describe('the emergency jettison button', () => {
  // a click cannot be held, so it holds the button for the whole sequence: the three pairs, 0.3 s apart
  const clicked = (frames: number, hold = '') => cockpit<[number[], string][]>(`${hold} sim_time=10; glance=10; pit_press("jettison.emergency",0);
    for(let k=0;k<${frames};k++){ emergency_update(0.05, glance-emergency_clicked<EMERGENCY_HOLD); sim_time+=0.05; glance+=0.05; } return dropped;`)
  it('releases the outboard pair, the inboard pair and the centreline with their racks from one click', () => {
    expect(clicked(40)).toEqual([[[2, 8], 'rack'], [[3, 7], 'rack'], [[5], 'rack']])
  })
  it('releases them a pair at a time, not all at once', () => {
    expect(clicked(1)).toEqual([[[2, 8], 'rack']])
  })
  it("clears another jet's own stations from one click, the outermost first, each with the one across from it", () => {
    const pylons = [-5.83, -4.75, -3.66, -1.68, -0.58, 0, 0.58, 1.68, 3.66, 4.75, 5.83], book = { stores: pylons.map((lateral, k) => ({ station: k + 1, lateral })) }
    const click = 'sim_time=10; glance=10; pit_press("jettison.emergency",0); for(let k=0;k<40;k++){ emergency_update(0.05, glance-emergency_clicked<EMERGENCY_HOLD); sim_time+=0.05; glance+=0.05; } return dropped;'
    expect(cockpit(click, { aircraft: 'a10c', book })).toEqual([[2, 10], [3, 9], [4, 8], [5, 7], [6]].map((pair) => [pair, 'rack']))
    expect(cockpit(click, { aircraft: 'f22', book: { stores: [{ station: 4, lateral: 0.5 }, { station: 9, lateral: -3 }, { station: 10, lateral: 3 }, { station: 10, lateral: 2.9 }] }, fixed: [4] })).toEqual([[[9, 10], 'rack']])
  })
  it('needs no MASTER ARM', () => {
    expect(clicked(40, 'arms.arm=false;')).toHaveLength(3)
  })
  it('is held by its key or by a click, each frame', () => {
    expect(source).toMatch(/\n\temergency_update\(dt\/world_rate\(\), keys\.has\(key_of\("jettison\.emergency"\)\)\|\|glance-emergency_clicked<EMERGENCY_HOLD\);/)
  })
})

describe('the FIRE EXTGH pushbutton', () => {
  const pushed = (o: Jet, presses = 1) => cockpit<{ flag: boolean; discharged: boolean; flags: boolean[] }>(`const flags=[]; for(let k=0;k<${presses};k++){ pit_press("extinguisher",0); flags.push(extinguish_flag); extinguish_flag=false; }
    return { flag:flags[0], discharged:arms.discharged, flags };`, o)
  it('discharges the bottle with READY on: a fire light pushed in', () => {
    expect(pushed({ pushed: [true, false] })).toMatchObject({ flag: true, discharged: true })
    expect(pushed({ pushed: [false, true] })).toMatchObject({ flag: true, discharged: true })
  })
  it('does nothing without READY', () => {
    expect(pushed({})).toMatchObject({ flag: false, discharged: false })
  })
  it('discharges once: there is one bottle', () => {
    expect(pushed({ pushed: [true, false] }, 3).flags).toEqual([true, false, false])
  })
  it('reaches the damage model: alone as its third bit, in a match as the sample\'s extinguish flag, sent once', () => {
    expect(source).toMatch(/battle_progress\(ownship\.throttle,battle_tick\+\+,battle_reset,\(secured\[0\]\?1:0\)\|\(secured\[1\]\?2:0\)\|\(extinguish_flag\?4:0\)\); battle_reset=false; extinguish_flag=false;/)
    expect(source).toMatch(/eject:eject_flag, solo:solo_flag, extinguish:extinguish_flag, /)
    expect(source).toMatch(/if\(sequence>0\)\{ flare_flag=false; solo_flag=false; chaff_flag=false; missile_flag=false; fox3_flag=false; fox3_visual=false; fox3_track=-1; extinguish_flag=false; onspeed_owed=false; reset_owed=false; bomb_owed=null; \}/) // the eject is held until the server's word (midair.test.ts)
  })
})

// The STORES page (#109): the ARM status, and FAIL at a station whose store tore away.
describe('the STORES page', () => {
  const page = (o: Jet & { failures?: number[]; arm?: boolean; sim?: boolean } = {}) => cockpit<[string, number, number][]>(`arms.arm=o.arm??true; ownship.failures=o.failures||[]; const hud_sms=0;
    const stores_rounds=stores.rounds, stores_amraams=stores.amraams, stores_entries=stores.entries, sequence=stores.sequence, departed=stores.departed, text=[];
    const SURFACE=false, stores_hardware=stores.hardware, stores_ordnance=stores.ORDNANCE, stores_mnemonic=stores.mnemonic, stores_captive=stores.captive, stores_carried=stores.carried;
    const x=new Proxy({}, { get:(t,k)=>k==="fillText"?(s,px,py)=>text.push([String(s),px,py]):()=>{}, set:()=>true });
    ${lift('sms_label')} ${lift('sms_ground')} ${lift('arm_status')} ${lift('ddi_sms')}
    ${o.sim ? 'arms.sim=true;' : ''} ddi_sms(x,"left"); return text;`, o)
  const status = (o: Parameters<typeof page>[0]) => page(o).filter((t) => t[0] === 'ARM' || t[0] === 'SAFE' || t[0] === 'SIM')
  it('reads ARM with the ARM conditions met: MASTER ARM at ARM, off the wheels, the gear handle up', () => {
    expect(status({})).toEqual([['ARM', 256, 66]])
  })
  it('reads SAFE with the switch at SAFE, on the wheels, or with the gear handle down', () => {
    expect(status({ arm: false })).toEqual([['SAFE', 256, 66]])
    expect(status({ grounded: true, arm: true })).toEqual([['SAFE', 256, 66]])
    expect(status({ handle: 0 })).toEqual([['SAFE', 256, 66]])
  })
  it('reads SIM with SIM boxed (#22)', () => {
    expect(status({ arm: false, sim: true })).toEqual([['SIM', 256, 66]])
  })
  it('writes FAIL at a station whose store tore away, and nowhere else', () => {
    expect(page({}).filter((t) => t[0] === 'FAIL')).toEqual([])
    expect(page({ failures: [3] }).filter((t) => t[0] === 'FAIL')).toEqual([['FAIL', 160, 362]])
    expect(page({ failures: [3, 8] }).filter((t) => t[0] === 'FAIL').map((t) => t[1])).toEqual([160, 400])
  })
  it('is told which station it was when a rack lets go under load', () => {
    expect(source).toMatch(/jettison_stations\(\[station\],"rack"\); ownship\.torn=true; \(ownship\.failures\|\|\(ownship\.failures=\[\]\)\)\.push\(station\); \}/)
  })
})

// The STORES page's A/G format (#20, developers): in A/G master mode, and in NAV with an A/G weapon aboard, the
// weapons aboard on the top row, the selected one's program options down the left and its program data, STEP, UFC and
// SIM on the right, TONE and PROG at the bottom, and the wingform with each A/G station's mnemonic, count and status
// (the DCS F/A-18C guide, figure 160).
describe('the STORES page in A/G', () => {
  const STRIKE = { 1: { fixture: 'rail', stores: ['9m'] }, 2: { fixture: 'pylon', stores: ['blu111'] }, 3: { fixture: 'pylon', stores: ['blu111'] },
    7: { fixture: 'pylon', stores: ['blu111'] }, 8: { fixture: 'pylon', stores: ['blu111'] }, 9: { fixture: 'rail', stores: ['9m'] } }
  interface Drawn { text: [string, number, number][]; inks: [string, string][]; boxes: number[][]; lines: number[][]; state: delivery.Delivery; kit: jdam.Kit; ufc: string; pressed: boolean[]; probe: unknown }
  type Page = Jet & { surface?: boolean; loadout?: unknown; presses?: number[]; arm?: boolean; setup?: string; hold?: boolean; computer?: boolean }
  const page = (o: Page = {}) => cockpit<Drawn>(`arms.arm=o.arm??true; ownship.failures=[]; ownship.loadout=stores.normalize(o.loadout); const hud_sms=0;
    const weapons_hold=!!o.hold, mc=()=>({ one:true, two:o.computer??true });
    const SURFACE=o.surface??true, stores_rounds=stores.rounds, stores_amraams=stores.amraams, stores_entries=stores.entries, stores_hardware=stores.hardware, stores_ordnance=stores.ORDNANCE, stores_mnemonic=stores.mnemonic, stores_captive=stores.captive, stores_carried=stores.carried, stores_stocked=stores.stocked, stores_rockets=stores.rockets, sequence=stores.sequence, departed=stores.departed;
    const text=[], inks=[], boxes=[], lines=[], ufc={ func:"", entry:"", error:false, option:-1, letter:"", back:"", half:null, after:null }, ufc_update=()=>{}, sms_delivery=delivery.fresh(), sms_guided=jdam.fresh();
    let aiming=null, probe=null; const aiming_lib={ steered:()=>true }, nav={ designation:null, decimal:false, precise:false, units:{ waypoint:"feet" } };
    const navigate={ coordinates:(p)=>({ latitude:p.x, longitude:p.z }), angle:(v,letters)=>letters[0]+v, measure:(m)=>Math.round(m/0.3048)+" FT" };
    const x={ fillText:(s,px,py)=>{ text.push([String(s),px,py]); inks.push([String(s),x.fillStyle]); }, strokeRect:(...r)=>boxes.push(r), moveTo:(...p)=>lines.push(p), lineTo:(...p)=>lines.push(p), measureText:(s)=>({ width:String(s).length*10 }),
      save(){}, restore(){}, beginPath(){}, closePath(){}, stroke(){}, fill(){} };
    const bays_of=()=>({ barred:()=>false });
    ${lift('sms_label')} ${lift('sms_ground')} ${lift('sms_ready')} ${lift('release_ready')} ${lift('arm_status')} ${lift('ddi_sms_ground')} ${lift('rocket_format')} ${lift('sms_press')} ${lift('ufc_bomb_page')} ${lift('ufc_bomb_close')} ${lift('ground_sync')} ${lift('ddi_legend')} ${lift('ddi_sms')}
    ${['guided_ready', 'guided_salvo', 'guided_mode', 'guided_cue', 'guided_rows', 'guided_crossed', 'guided_format', 'guided_display', 'guided_press', 'guided_power'].map(lift).join(' ')}
    ${o.setup ?? ''}
    const pressed=(o.presses||[]).map(pb=>sms_press(pb));
    ddi_sms(x,"left"); return { text, inks, boxes, lines, state:sms_delivery, kit:sms_guided, ufc:ufc.func, pressed, probe };`, { master: 'ag', loadout: STRIKE, ...o })
  const at = (d: Drawn, px: number, py: number) => d.text.filter((t) => t[1] === px && t[2] === py).map((t) => t[0])
  const has = (d: Drawn, s: string) => d.text.some((t) => t[0] === s)
  it('shows the A/G format in A/G master mode: the weapon on the top row, each bomb at its station, ARM under the wingform', () => {
    const d = page()
    expect(at(d, 96, 30)).toEqual(['82LD'])
    expect(has(d, 'SMS')).toBe(false)
    for (const [px, py] of [[112, 352], [160, 362], [352, 362], [400, 352]]) {
      expect(at(d, px, py)).toEqual(['82LD'])
      expect(at(d, px, py + 18)).toEqual(['1'])
      expect(at(d, px, py + 34)).toEqual(['STBY'])
    }
    expect(at(d, 64, 342)).toEqual(['9M'])
    expect(at(d, 256, 446)).toEqual(['ARM'])
    expect(at(d, 256, 88)).toEqual(['578'])
  })
  it('counts a pair on a BRU-33 as two, and a pod by the rockets left in it, an emptied one at 0', () => {
    const d = page({ loadout: { 2: { fixture: 'bru33', stores: ['blu111', 'blu111'] }, 3: { fixture: 'bru33', stores: ['lau61', ''] }, 8: { fixture: 'bru33', stores: ['lau61', 'lau61'] } } })
    const shown = ([px, py]: number[], on = d) => [...at(on, px, py), ...at(on, px, py + 18), ...at(on, px, py + 34)]
    expect(shown([112, 352])).toEqual(['82LD', '2', 'STBY'])
    expect(shown([160, 362])).toEqual(['61S', '19', 'STBY'])
    expect(shown([400, 352])).toEqual(['61S', '38', 'STBY'])
    expect([at(d, 96, 30), at(d, 176, 30)]).toEqual([['82LD'], ['61S']])
    const fired = page({ loadout: { 2: { fixture: 'bru33', stores: ['lau61', 'lau61'], spent: [4, 3] }, 8: { fixture: 'bru33', stores: ['lau61', ''], spent: [19, 0] } }, presses: [6] })
    expect(shown([112, 352], fired)).toEqual(['61S', '31', 'SEL'])
    expect(shown([400, 352], fired)).toEqual(['61S', '0', 'RDY']) // the kind is still aboard
    const spent = page({ loadout: { 3: { fixture: 'pylon', stores: ['blu111'] }, 8: { fixture: 'bru33', stores: ['lau61', ''], spent: [19, 0] } } })
    expect([shown([400, 352], spent), at(spent, 96, 30), at(spent, 176, 30)]).toEqual([['61S', '0'], ['82LD'], []]) // the last of them: no weapon to select
  })
  // The rockets (the guide's rockets page): aimed as the gun is, one a press or two
  const PODS = { 2: { fixture: 'bru33', stores: ['lau61', ''] }, 8: { fixture: 'bru33', stores: ['lau61', ''] } }
  const buttons = (d: Drawn) => ({ left: [96, 176, 256, 336, 416].map((py) => at(d, 10, py)[0] ?? ''), right: [96, 176, 256, 336].map((py) => at(d, 502, py)[0] ?? ''), program: at(d, 96, 482) })
  it('gives rockets CCIP and MAN, SGL and SAL, and no programs or fuzing', () => {
    const d = page({ loadout: PODS, presses: [6] })
    expect([d.pressed, at(d, 96, 60)]).toEqual([[true], ['RDY']])
    expect(buttons(d)).toEqual({ left: ['CCIP', 'MAN', 'SGL', 'SAL', ''], right: ['GUN', '', 'STEP', ''], program: [] })
    expect([at(d, 96, 112), at(d, 96, 126)]).toEqual([['MODE CCIP'], []])
    expect([[4, 82, 52, 28], [4, 162, 42, 28], [4, 242, 42, 28], [4, 322, 42, 28]].map((box) => d.boxes.some((b) => JSON.stringify(b) === JSON.stringify(box)))).toEqual([true, false, true, false])
    const refused = page({ loadout: PODS, presses: [6, 1, 20] })
    expect([refused.pressed, refused.state.program]).toEqual([[true, false, false], d.state.program])
  })
  it('sets rockets to MAN, with UFC and their reticle, and back to CCIP, which takes the reticle off the UFC', () => {
    const manual = page({ loadout: PODS, presses: [6, 4] })
    expect(delivery.current(manual.state)!.mode).toBe('manual')
    expect(buttons(manual).right).toEqual(['GUN', '', 'STEP', 'UFC'])
    expect([at(manual, 96, 112), at(manual, 96, 126)]).toEqual([['MODE MAN'], ['RTCL 0']])
    expect(manual.boxes).toContainEqual([4, 162, 42, 28])
    expect(page({ loadout: PODS, presses: [6, 4, 14] }).ufc).toBe('bomb')
    const back = page({ loadout: PODS, presses: [6, 4, 14, 5] })
    expect([delivery.current(back.state)!.mode, back.ufc]).toEqual(['ccip', ''])
    expect(page({ loadout: PODS, presses: [6, 14] })).toMatchObject({ pressed: [true, false], ufc: '' })
  })
  it('fires two a press on SAL, with no STEP, and offers neither with one pod', () => {
    const d = page({ loadout: PODS, presses: [6, 2] })
    expect([delivery.current(d.state)!.quantity, buttons(d).right]).toEqual([2, ['GUN', '', '', '']])
    expect([d.boxes.some((b) => b[0] === 4 && b[1] === 242), d.boxes.some((b) => b[0] === 4 && b[1] === 322)]).toEqual([false, true])
    expect(page({ loadout: PODS, presses: [6, 2, 13] }).pressed).toEqual([true, true, false])
    expect(delivery.current(page({ loadout: PODS, presses: [6, 2, 3] }).state)!.quantity).toBe(1)
    const one = page({ loadout: { 2: PODS[2] }, presses: [6, 2, 3] })
    expect([one.pressed, buttons(one)]).toEqual([[true, false, false], { left: ['CCIP', 'MAN', '', '', ''], right: ['GUN', '', '', ''], program: [] }])
  })
  // The Maverick, the HARM and the Harpoon are only carried so far: selected, stepped and crossed out, with nothing to set and never ready
  describe.each([['lau117', 'agm65e', 'MAV', 75, 117], ['lau118', 'agm88', 'HARM', 70, 122], ['pylon', 'agm84d', 'HPD', 75, 117]] as const)('a missile on the %s', (fixture, missile, legend, west, east) => {
    const MAVERICKS = Object.fromEntries([2, 3, 7, 8].map((station) => [station, { fixture, stores: [missile] }]))
    it('is selected, crossed out and never ready, with STEP and no programs, fuzing or UFC', () => {
      const d = page({ loadout: MAVERICKS, presses: [6] })
      expect([d.pressed, at(d, 96, 30), has(d, 'RDY')]).toEqual([[true], [legend], false])
      expect(buttons(d)).toEqual({ left: ['', '', '', '', ''], right: ['GUN', '', 'STEP', ''], program: [] })
      expect(at(d, 96, 112)).toEqual([]) // no program data
      expect(d.lines).toEqual(expect.arrayContaining([[west, 16], [east, 44], [east, 16], [west, 44]])) // the X through its option
      expect([[112, 352], [400, 352], [160, 362], [352, 362]].map(([px, py]) => [...at(d, px, py), ...at(d, px, py + 18), ...at(d, px, py + 34)])).toEqual([[legend, '1', 'SEL'], [legend, '1', 'STBY'], [legend, '1', 'STBY'], [legend, '1', 'STBY']])
      const refused = page({ loadout: MAVERICKS, presses: [6, 1, 2, 3, 4, 5, 14, 20] })
      expect([refused.pressed, refused.ufc]).toEqual([[true, false, false, false, false, false, false, false], ''])
      expect(at(page({ loadout: MAVERICKS, presses: [6, 13] }), 400, 386)).toEqual(['SEL'])
    })
    it('takes a bomb\'s program off the UFC when it is selected after it', () => {
      const mixed = { 2: { fixture: 'pylon', stores: ['blu111'] }, 8: { fixture, stores: [missile] } }
      expect(page({ loadout: mixed, presses: [6, 14] }).ufc).toBe('bomb')
      expect(page({ loadout: mixed, presses: [6, 14, 7] })).toMatchObject({ pressed: [true, true, true], ufc: '' })
    })
  })
  it("keeps the F-16's HARM its own name, its options and its RDY, which the F/A-18C's has not", () => {
    const d = page({ aircraft: 'f16c52', loadout: {}, setup: "ownship.loadout=stores.normalize({ 3: { fixture: 'launcher', stores: ['agm88'] } }, 'f16c52');", presses: [6, 5] })
    const plain = page({ presses: [6] })
    expect([d.pressed, at(d, 96, 30), d.state.option]).toEqual([[true, true], ['AG88'], 'mode'])
    const closed = page({ aircraft: 'f16c52', loadout: {}, setup: "ownship.loadout=stores.normalize({ 3: { fixture: 'launcher', stores: ['agm88'] } }, 'f16c52');", presses: [6] })
    expect([buttons(closed).left, has(closed, 'RDY')]).toEqual([buttons(plain).left, true])
    expect(buttons(closed).left[0]).not.toBe('')
  })
  it('draws the master arm status in the page\'s own green, whatever fill the last station left: the starboard tip spent', () => {
    const d = page({ missiles: 1 })
    expect(at(d, 448, 342)).toEqual(['—']) // station 9, the last the wingform draws, its round gone
    expect(d.inks[d.text.findIndex((t) => t[1] === 448 && t[2] === 342)]).toEqual(['—', 'rgba(57,224,122,0.4)']) // dimmed
    expect(d.inks.filter((t) => t[0] === 'ARM')).toEqual([['ARM', '#39e07a']])
  })
  it('shows it in NAV with an A/G weapon aboard, where the programs are set before the run', () => {
    expect(at(page({ master: 'nav' }), 96, 30)).toEqual(['82LD'])
  })
  it('keeps the A/A format in an A/A master mode, in NAV with no A/G weapon, and for anyone but a developer', () => {
    for (const o of [{ master: '9m' }, { master: 'nav', loadout: { 1: { fixture: 'rail', stores: ['9m'] } } }, { surface: false }]) {
      const d = page(o)
      expect(has(d, 'SMS'), JSON.stringify(o)).toBe(true)
      expect(at(d, 96, 30)).toEqual([])
    }
    expect(at(page({ surface: false }), 112, 352)).toEqual(['82LD']) // the A/A format names the bomb at its station too
    expect(page({ surface: false, presses: [6] }).state.selected).toBe('') // and has no options
  })
  it('writes FLIR at the station of the targeting pod in either format, and PYL at a bare pylon there', () => {
    for (const surface of [false, true])
      for (const [fixture, stores, word] of [['litening', [], 'FLIR'], ['pylon', [''], 'PYL']] as const) {
        const d = page({ surface, loadout: { 2: { fixture: 'pylon', stores: ['blu111'] }, 5: { fixture, stores } } })
        expect(d.text.filter((t) => t[1] === 256 && ['FLIR', 'PYL'].includes(t[0])).map((t) => t[0]), `${surface} ${fixture}`).toEqual([word])
        expect(has(d, 'FLIR')).toBe(word === 'FLIR')
      }
  })
  it('selects the weapon: boxed, RDY below it, its program options and data, SEL at the station releasing next and RDY at the rest', () => {
    const d = page({ presses: [6] })
    expect(d.pressed).toEqual([true])
    expect(d.boxes).toContainEqual([96 - 20 - 6, 16, 52, 28])
    expect(at(d, 96, 60)).toEqual(['RDY'])
    expect([at(d, 10, 96), at(d, 10, 176), at(d, 10, 256), at(d, 10, 336)]).toEqual([['MODE'], ['MFUZ'], ['EFUZ'], []])
    expect([112, 126, 140, 154, 168, 182, 196, 210].map((py) => at(d, 96, py)[0])).toEqual(['PROG 1', 'MODE CCIP', 'MFUZ NOSE', 'EFUZ INST', 'DRAG FF', 'QTY 1', 'MULT 1', 'INT 100'])
    expect([at(d, 96, 482), at(d, 502, 336), at(d, 502, 256)]).toEqual([['PROG'], ['UFC'], ['STEP']]) // PB20, PB14 and PB13
    expect([at(d, 502, 96), at(d, 502, 176), at(d, 502, 416)]).toEqual([['GUN'], [], []]) // GUN at PB11 unboxed, nothing at PB12, and no SIM at ARM
    expect(d.boxes).not.toContainEqual([466, 82, 42, 28])
    expect([at(d, 112, 386), at(d, 400, 386), at(d, 160, 396), at(d, 352, 396)]).toEqual([['SEL'], ['RDY'], ['RDY'], ['RDY']])
    expect(d.boxes).toContainEqual([112 - 24, 338, 48, 19])
  })
  it('marks a jammed rack\'s station HUNG, its count kept and the release gone to the other wing; and crosses the weapon out with no other station of it', () => {
    const pair = { fixture: 'bru33', stores: ['blu111', 'blu111'] }, stuck = { ...pair, jammed: true }
    const d = page({ loadout: { 2: stuck, 8: pair }, presses: [6] })
    expect([[112, 352], [112, 370], [112, 386], [400, 386], [96, 60]].map(([px, py]) => at(d, px, py))).toEqual([['82LD'], ['2'], ['HUNG'], ['SEL'], ['RDY']])
    const only = page({ loadout: { 2: stuck }, presses: [6] })
    expect([only.state.selected, at(only, 112, 386), at(only, 96, 60)]).toEqual(['blu111', ['HUNG'], []])
    expect(only.lines).toContainEqual([96 - 26, 16])
  })
  it('crosses the weapon out, RDY nowhere, without a release condition: SAFE, NAV, or a program that cannot release', () => {
    for (const o of [{ arm: false }, { master: 'nav' }, { setup: 'delivery.select(sms_delivery,ownship.loadout,"blu111"); Object.assign(delivery.current(sms_delivery),{ mechanical:"off", electronic:"off" });' }]) {
      const d = page({ presses: o.setup ? [] : [6], ...o })
      expect(d.state.selected, JSON.stringify(o)).toBe('blu111')
      expect(has(d, 'RDY'), JSON.stringify(o)).toBe(false)
      expect(d.lines, JSON.stringify(o)).toContainEqual([96 - 26, 16])
      expect(at(d, 400, 386)).toEqual(['STBY'])
    }
    expect(at(page({ arm: false }), 256, 446)).toEqual(['SAFE'])
  })
  it('reads RDY only when the release would let the weapon go: not during a joust hold, nor with MC 2 down', () => {
    expect(at(page({ presses: [6] }), 96, 60), 'CONTROL').toEqual(['RDY'])
    for (const o of [{ hold: true }, { computer: false }]) {
      const d = page({ presses: [6], ...o })
      expect(d.state.selected, JSON.stringify(o)).toBe('blu111')
      expect(has(d, 'RDY'), JSON.stringify(o)).toBe(false)
    }
  })
  it('crosses out PROG while the program cannot release', () => {
    const lines = (setup: string) => page({ setup: 'delivery.select(sms_delivery,ownship.loadout,"blu111"); ' + setup }).lines
    expect(lines('Object.assign(delivery.current(sms_delivery),{ quantity:1, multiple:2 });')).toContainEqual([94, 105])
    expect(lines('')).not.toContainEqual([94, 105])
  })
  it('turns an option\'s pushbutton into its choices, the current one boxed, and a choice sets it', () => {
    const open = page({ presses: [6, 4] })
    expect([at(open, 10, 96), at(open, 10, 176), at(open, 10, 256), at(open, 10, 336)]).toEqual([['OFF'], ['NOSE'], ['TAIL'], ['NT']])
    expect(open.boxes).toContainEqual([4, 162, 52, 28])
    const set = page({ presses: [6, 4, 2] })
    expect(set.state.programs.blu111[0].mechanical).toBe('both')
    expect(at(set, 96, 140)).toEqual(['MFUZ NT'])
    expect(at(set, 10, 176)).toEqual(['MFUZ'])
  })
  it('offers EFUZ its five choices down the left, VT for the proximity sensor second', () => {
    const open = page({ presses: [6, 3] })
    expect([96, 176, 256, 336, 416].map((py) => at(open, 10, py))).toEqual([['OFF'], ['VT'], ['INST'], ['DLY1'], ['DLY2']])
    const set = page({ presses: [6, 3, 4] })
    expect(set.state.programs.blu111[0].electronic).toBe('proximity')
    expect(at(set, 96, 154)).toEqual(['EFUZ VT'])
  })
  it('steps the program with PROG and the station with STEP', () => {
    expect(at(page({ presses: [6, 20] }), 96, 112)).toEqual(['PROG 2'])
    const stepped = page({ presses: [6, 13] })
    expect([at(stepped, 112, 386), at(stepped, 400, 386)]).toEqual([['RDY'], ['SEL']])
  })
  it('offers no STEP with the weapon on one station', () => {
    const d = page({ loadout: { 3: { fixture: 'pylon', stores: ['blu111'] } }, presses: [6, 13] })
    expect(at(d, 502, 256)).toEqual([])
    expect(d.pressed).toEqual([true, false])
  })
  it('brings the program up on the UFC and takes it off again, only with a weapon selected', () => {
    expect(page({ presses: [6, 14] }).ufc).toBe('bomb')
    expect(page({ presses: [6, 14, 14] }).ufc).toBe('')
    expect(page({ presses: [6, 14, 6] }).ufc).toBe('') // the weapon unselected takes its program off the UFC
    const none = page({ presses: [14] })
    expect(none.ufc).toBe('')
    expect(none.pressed).toEqual([false])
  })
  it('unselects the weapon with its option pressed again, and offers nothing without one', () => {
    const d = page({ presses: [6, 6] })
    expect(d.state.selected).toBe('')
    expect(at(d, 10, 96)).toEqual([])
    expect([at(d, 96, 482), at(d, 502, 336)]).toEqual([[], []])
  })
  // The gun (#21, the DCS guide's A/G gun): GUN at PB11, the A/G weapon with nothing else selected and HOT GUN beside one
  it('boxes GUN at PB11, the gun the A/G weapon with nothing selected: its CCIP and MAN down the left, UFC, and its mode and reticle', () => {
    const d = page({ presses: [11] })
    expect(d.pressed).toEqual([true])
    expect(delivery.gunnery(d.state)).toBe('priority')
    expect(d.boxes).toContainEqual([466, 82, 42, 28])
    expect([at(d, 10, 96), at(d, 10, 176), at(d, 502, 336)]).toEqual([['CCIP'], ['MAN'], ['UFC']])
    expect(d.boxes).toContainEqual([4, 82, 52, 28]) // CCIP boxed
    expect([at(d, 96, 112), at(d, 96, 126), at(d, 96, 140)]).toEqual([['GUN'], ['MODE CCIP'], []])
    const manual = page({ presses: [11, 4] })
    expect(manual.state.gun.mode).toBe('manual')
    expect([at(manual, 96, 126), at(manual, 96, 140)]).toEqual([['MODE MAN'], ['RTCL 0']])
    expect(manual.boxes).toContainEqual([4, 162, 42, 28]) // MAN boxed
    expect(page({ presses: [11, 4, 5] }).state.gun.mode).toBe('ccip')
    expect(page({ presses: [11, 3] }).pressed).toEqual([true, false])
    expect(delivery.gunnery(page({ presses: [11, 11] }).state)).toBe('')
  })
  it('brings the gun up on the UFC as the A/G weapon, and takes it off when the gun is unboxed', () => {
    expect(page({ presses: [11, 14] }).ufc).toBe('bomb')
    expect(page({ presses: [11, 14, 11] }).ufc).toBe('')
    expect(page({ presses: [11, 6, 14, 6] }).ufc).toBe('bomb') // the weapon unselected, the gun the A/G weapon again
  })
  it('writes HOT GUN with GUN boxed beside a weapon selected, whose options keep the left pushbuttons', () => {
    const d = page({ presses: [6, 11] })
    expect(delivery.gunnery(d.state)).toBe('hot')
    expect(at(d, 96, 238)).toEqual(['HOT GUN'])
    expect(at(d, 96, 126)).toEqual(['MODE CCIP'])
    const open = page({ presses: [6, 11, 5] })
    expect([open.state.option, open.state.gun.mode]).toEqual(['mode', 'ccip'])
    expect(at(page({ presses: [6] }), 96, 238)).toEqual([])
  })
  it('reads XXX for the gun with no rounds left', () => {
    expect(at(page({ rounds: 0 }), 256, 88)).toEqual(['XXX'])
  })
  // SIM (#22): offered at SAFE, the page as if armed, and SIM in place of the master arm status
  it('offers SIM at SAFE, boxed by its press, and reads RDY with SIM in place of SAFE', () => {
    const safe = page({ arm: false, presses: [6] })
    expect(at(safe, 502, 416)).toEqual(['SIM'])
    expect(safe.boxes).not.toContainEqual([466, 402, 42, 28])
    expect(has(safe, 'RDY')).toBe(false)
    const sim = page({ arm: false, presses: [6, 15] })
    expect(sim.pressed).toEqual([true, true])
    expect(sim.boxes).toContainEqual([466, 402, 42, 28]) // boxed
    expect(at(sim, 96, 60)).toEqual(['RDY'])
    expect([at(sim, 112, 386), at(sim, 400, 386)]).toEqual([['SEL'], ['RDY']])
    expect(at(sim, 256, 446)).toEqual(['SIM'])
    expect(page({ arm: false, presses: [6, 15, 15] }).boxes).not.toContainEqual([466, 402, 42, 28]) // and unboxed again
    const armed = page({ presses: [15] })
    expect(armed.pressed).toEqual([false]) // not offered at ARM
    expect(at(armed, 256, 446)).toEqual(['ARM'])
  })
  // The air-to-ground weapon key (#22), two weapons aboard to step between
  it('enters A/G on the air-to-ground weapon key, keeping the weapon selected there, then steps to the next aboard and round, for developers', () => {
    const keyed = (o: { master?: string; selected?: string; surface?: boolean; aboard?: string[] }, presses: number) => cockpit<[string, string][]>(`ownship.loadout=stores.normalize(${JSON.stringify(STRIKE)});
      const real=delivery;
      { const SURFACE=o.surface??true, sms_delivery=real.fresh(), loadout=()=>({});
        const delivery={ ...real, weapons:()=>o.aboard??['blu111','mk83'], select:(s,lo,k)=>{ s.selected=s.selected===k?'':k; return true; } };
        sms_delivery.selected=o.selected??'';
        const ship_search=()=>{};
        ${lift('ground_select')}
        const r=[]; for(let k=0;k<${presses};k++){ ground_select(); r.push([master,sms_delivery.selected]); } return r; }`, { ...o, master: o.master ?? 'nav' } as Jet)
    expect(keyed({}, 3)).toEqual([['ag', 'blu111'], ['ag', 'mk83'], ['ag', 'blu111']]) // the first aboard, then round the top row
    expect(keyed({ master: '9m', selected: 'mk83' }, 2)).toEqual([['ag', 'mk83'], ['ag', 'blu111']]) // A/G entered on the weapon selected there
    expect(keyed({ aboard: ['blu111'] }, 2)).toEqual([['ag', 'blu111'], ['ag', 'blu111']]) // one weapon stays selected
    expect(keyed({ aboard: [] }, 1)).toEqual([['ag', '']])
    expect(keyed({ surface: false }, 1)).toEqual([['nav', '']]) // for developers only
  })
  it('steps TONE through TONE1, TONE2 and unboxed', () => {
    const tone = (presses: number[]) => { const d = page({ presses }); return [d.text.filter((t) => t[1] === 176 && t[2] === 482).map((t) => t[0])[0], d.state.tone, d.boxes.some((b) => b[1] === 468 && b[0] < 176 && b[0] + b[2] > 176)] }
    expect(tone([])).toEqual(['TONE', '', false])
    expect(tone([19])).toEqual(['TONE1', 'one', true])
    expect(tone([19, 19])).toEqual(['TONE2', 'two', true])
    expect(tone([19, 19, 19])).toEqual(['TONE', '', false])
  })
  it('starts each flight with no weapon selected and the programs as they come', () => {
    expect(source).toMatch(/\n\ttimer_reset\(\);[^\n]*\n\tObject\.assign\(sms_delivery,delivery\.fresh\(\)\);/)
  })

  // A GPS weapon (jdam.ts; the DCS guide's GPS weapon SMS format and JDAM display format): a GBU-38 on stations 2 and
  // 8 beside a plain bomb on 3, selected and powered at the clock's zero.
  const GUIDED = { 2: { fixture: 'pylon', stores: ['gbu38'] }, 3: { fixture: 'pylon', stores: ['blu111'] }, 8: { fixture: 'pylon', stores: ['gbu38'] } }
  const guided = (o: Page = {}) => page({ loadout: GUIDED, ...o, setup: `delivery.select(sms_delivery,ownship.loadout,"gbu38"); jdam.power(sms_guided,"gbu38",0); ${o.setup ?? ''}` })
  const rows = (d: Drawn) => d.text.filter((t) => t[1] === 96 && t[2] >= 112 && t[2] <= 200).map((t) => t[0])
  const boxed = (d: Drawn, left: number, y: number) => d.boxes.some((b) => b[0] === left && b[1] === y - 14)
  const TARGET = 'sim_time=200; jdam.toggle(sms_guided,2); nav.designation={ x:10, z:20, elevation:30.48, stage:"tgt" };'
  it('shows a GPS weapon its own format: its mode, EFUZ and ERASE JDAM down the left, JDAM DSPLY and STEP on the right, its alignment and TIMING, every station in standby', () => {
    const d = guided()
    expect([at(d, 96, 30), at(d, 176, 30)]).toEqual([['J-82'], ['82LD']])
    expect([at(d, 10, 96), at(d, 10, 256), at(d, 10, 416), at(d, 502, 96), at(d, 502, 256)]).toEqual([['PP'], ['EFUZ'], ['ERASE JDAM'], ['JDAM DSPLY'], ['STEP']])
    expect(['GUN', 'PROG', 'UFC', 'MODE', 'MFUZ', 'DRAG', 'RDY', 'SEL'].filter((s) => has(d, s))).toEqual([])
    expect(rows(d)).toEqual(['J-82 PP1', 'EFUZ INST', 'STA2 STBY', 'ALN QUAL 10 UNST', 'TIMING 10:00'])
    expect([at(d, 112, 386), at(d, 400, 386), at(d, 160, 396)]).toEqual([['STBY'], ['STBY'], ['STBY']]) // stations 2 and 8, and the plain bomb on 3
    expect(at(d, 256, 446)).toEqual(['ARM'])
  })
  it('reads RDY at the priority station and under the weapon once the warm-up is complete and the station has a target, TIMING gone', () => {
    const d = guided({ setup: TARGET })
    expect(rows(d)).toEqual(['J-82 TOO', 'EFUZ INST', 'STA2 RDY', 'ALN QUAL 01 GOOD'])
    expect([at(d, 96, 60), at(d, 112, 386), at(d, 400, 386)]).toEqual([['RDY'], ['RDY'], ['STBY']])
    expect(rows(guided({ setup: TARGET.replace('200', '149') }))[2]).toBe('STA2 STBY') // still warming up
    expect(rows(guided({ setup: 'sim_time=200;' }))[2]).toBe('STA2 STBY') // PP1 not entered
    expect(rows(guided({ setup: TARGET, arm: false }))[2]).toBe('STA2 STBY') // SAFE
  })
  it('writes the range status the aiming worked out under the data', () => {
    expect(rows(guided({ setup: `${TARGET} aiming={ mode:"gps", auto:{ go:30, command:0 } };` })).pop()).toBe('30 TMR')
    expect(rows(guided({ setup: `${TARGET} aiming={ mode:"gps", auto:{ go:0.2, command:0 } };` })).pop()).toBe('IN ZONE')
  })
  it('changes the priority station between PP and TOO on pushbutton 5, and no other station', () => {
    const d = guided({ presses: [5] })
    expect([d.pressed, at(d, 10, 96), d.kit.modes]).toEqual([[true], ['TOO'], { 2: 'too' }])
    expect(rows(d)[0]).toBe('J-82 TOO')
    expect(guided({ presses: [5, 5] }).kit.modes).toEqual({ 2: 'pp' })
  })
  it('turns EFUZ into OFF, INST and VT1 on pushbuttons 5, 3 and 2, the current one boxed, and a choice sets it', () => {
    const open = guided({ presses: [3] })
    expect([at(open, 10, 96), at(open, 10, 256), at(open, 10, 336), at(open, 10, 416)]).toEqual([['OFF'], ['INST'], ['VT1'], []])
    expect([boxed(open, 4, 96), boxed(open, 4, 256), boxed(open, 4, 336)]).toEqual([false, true, false])
    const chosen = guided({ presses: [3, 2] })
    expect([chosen.pressed, delivery.current(chosen.state)!.electronic, rows(chosen)[1], at(chosen, 10, 256)]).toEqual([[true, true], 'proximity', 'EFUZ VT1', ['EFUZ']])
    expect(guided({ presses: [3, 4] }).pressed).toEqual([true, false]) // no choice on pushbutton 4
  })
  it('erases every mission with ERASE JDAM, boxed five seconds, and has no program to step or to enter', () => {
    const d = guided({ setup: 'jdam.place(sms_guided,0,1,2); jdam.raise(sms_guided,0,3); sim_time=50;', presses: [1] })
    expect([d.pressed, d.kit.missions.some((m) => jdam.valid(m)), d.kit.erased, boxed(d, 4, 416)]).toEqual([[true], false, 50, true])
    expect(guided({ presses: [20, 14, 4] }).pressed).toEqual([false, false, false])
    expect(guided({ presses: [14] }).ufc).toBe('')
  })
  it('steps the priority station with STEP, selects the plain bomb beside it, and unselects itself', () => {
    expect(guided({ presses: [13] }).state.station).toBe(8)
    expect(guided({ presses: [7] }).state.selected).toBe('blu111')
    expect(guided({ presses: [6] }).state.selected).toBe('')
  })
  it('brings up the JDAM display format on pushbutton 11: MSN, QTY, the release type left of the quantity, and back again', () => {
    const d = guided({ presses: [11] })
    expect([d.kit.display, at(d, 502, 96), boxed(d, 502 - 100 - 6, 96), at(d, 10, 176), at(d, 502, 416)]).toEqual([true, ['JDAM DSPLY'], true, ['MSN'], ['QTY']])
    expect(rows(d)).toEqual(['J-82 PP1', 'STA2 STBY', 'MAN QTY 1'])
    expect(['J-82', '82LD', 'ARM', 'STEP', 'EFUZ'].filter((s) => at(d, 96, 30).includes(s) || at(d, 256, 446).includes(s) || at(d, 502, 256).includes(s) || at(d, 10, 256).includes(s))).toEqual([]) // none of the stores format
    expect(guided({ presses: [11, 6] }).pressed).toEqual([true, false]) // no weapon options on it
    expect(guided({ presses: [11, 11] }).kit.display).toBe(false)
    expect(rows(guided({ setup: TARGET, presses: [11] }))[1]).toBe('STA2 RDY')
  })
  it('boxes the stations carrying the weapon for the quantity on pushbuttons 11 to 14, RTN back', () => {
    const d = guided({ presses: [11, 15] })
    expect([d.kit.page, at(d, 502, 96), at(d, 502, 176), at(d, 502, 256), at(d, 502, 336), at(d, 502, 416)]).toEqual(['quantity', ['STA2'], [], [], ['STA8'], ['RTN']])
    expect(rows(d)).toEqual(['J-82 PP1', 'QTY 1'])
    const two = guided({ presses: [11, 15, 14, 11] })
    expect([two.pressed, two.kit.quantity, rows(two)[1], boxed(two, 502 - 40 - 6, 96), boxed(two, 502 - 40 - 6, 336)]).toEqual([[true, true, true, true], [8, 2], 'QTY 2', true, true])
    expect(guided({ presses: [11, 15, 12] }).pressed[2]).toBe(false) // station 3 carries a plain bomb
    const back = guided({ presses: [11, 15, 14, 15] })
    expect([back.kit.page, rows(back)[2]]).toEqual(['', 'MAN QTY 2'])
  })
  it('shows the six missions on the mission page, one not entered crossed out and the priority station\'s boxed, and assigns one pressed', () => {
    const d = guided({ presses: [11, 4] })
    expect([d.kit.page, at(d, 10, 176), boxed(d, 4, 176)]).toEqual(['mission', ['MSN'], true])
    expect([96, 176, 256, 336, 416].map((px) => at(d, px, 30)[0]).concat(at(d, 502, 96))).toEqual(['PP1', 'PP2', 'PP3', 'PP4', 'PP5', 'PP6'])
    const plain = guided({ presses: [11] }).lines.length // the lines the page draws with no legend crossed out
    expect(d.lines.length - plain).toBe(6 * 4) // each crossed out
    expect([boxed(d, 96 - 15 - 6, 30), at(d, 502, 336), rows(d)]).toEqual([true, ['TGT UFC'], ['J-82 PP1', 'TGT']])
    const entered = guided({ setup: 'jdam.place(sms_guided,1,10,20); jdam.raise(sms_guided,1,30.48);', presses: [11, 4, 7] })
    expect([entered.pressed[2], entered.kit.assigned, entered.lines.length - plain, boxed(entered, 176 - 15 - 6, 30)]).toEqual([true, { 2: 1 }, 5 * 4, true])
    expect(rows(entered)).toEqual(['J-82 PP2', 'TGT', 'N10', 'E20', 'ELEV 100 FT'])
    expect(guided({ presses: [11, 4, 4] }).kit.page).toBe('')
  })
  it('brings the mission\'s target up on the UFC with TGT UFC, boxed, and takes it off again', () => {
    const d = guided({ presses: [11, 4, 14] })
    expect([d.ufc, boxed(d, 502 - 70 - 6, 336)]).toEqual(['mission', true])
    expect(guided({ presses: [11, 4, 14, 14] }).ufc).toBe('')
  })
  it('keeps the GPS weapons\' power on the weapon selected, frame by frame, and takes a mission\'s entries off the UFC when its page goes', () => {
    const d = page({ loadout: GUIDED, setup: `sim_time=40; sms_press(6); guided_power(); const on=[sms_guided.powered,sms_guided.since]; sim_time=70; guided_power(); const kept=sms_guided.since;
      sms_press(11); sms_press(4); sms_press(14); guided_power(); const up=ufc.func; sms_press(4); guided_power(); const off=ufc.func;
      sms_press(11); sms_press(7); guided_power(); probe=[on, kept, up, off, sms_guided.powered, sms_delivery.selected];` })
    expect(d.probe).toEqual([['gbu38', 40], 40, 'mission', '', '', 'blu111'])
  })
  it('shows a TOO station the designated target\'s data, with no missions to choose or enter', () => {
    const d = guided({ setup: TARGET, presses: [11, 4] })
    expect(rows(d)).toEqual(['J-82 TOO', 'TGT', 'N10', 'E20', 'ELEV 100 FT'])
    expect([at(d, 96, 30), at(d, 502, 336), d.lines.length - guided({ presses: [11] }).lines.length]).toEqual([[], [], 0])
    expect(guided({ setup: TARGET, presses: [11, 4, 6, 14] }).pressed.slice(2)).toEqual([false, false])
    expect(rows(guided({ setup: 'jdam.toggle(sms_guided,2);', presses: [11, 4] }))).toEqual(['J-82 TOO', 'TGT']) // nothing designated
  })
})

// The master arm panel, the station select buttons, the SELECT JETT knob and the RWR control indicator in the detailed
// cockpit (FO-5 items 12, 17, 20, 35 and 36): what the engine lights them from, and how a click reaches each control.
describe('the armament and defence panels in the cockpit', () => {
  // faces_shown: what the panels show, as lamps_update reads it each frame
  const shown = (o: { essential?: boolean; testing?: boolean; master?: string; pushed?: boolean[] }, body: string) => new Function('o', 'armament', 'countermeasures', `const secured=o.pushed||[false,false], sim_time=10, lamps_testing=!!o.testing, master=o.master||"nav", buses={ essential:o.essential??true };
    const arms=armament.fresh(true), suite=countermeasures.fresh(true);
    ${lift('faces_shown')}
    ${body}`)(o, armament, countermeasures)
  it('shows the panels\' own state: the switches, the A/A mode, the extinguisher\'s lights, the stations pressed, the RWR\'s lights', () => {
    expect(shown({ master: '9m', pushed: [true, false] }, 'arms.stations=[5]; suite.receiver.limit=true; return faces_shown();')).toEqual({
      power: true, test: false, arm: true, air: true, ground: false, ready: true, discharged: false, stations: [5], dispenser: 'on', jammer: 'receive',
      indicator: { power: true, limit: true, offset: false, special: false, fail: false } })
    expect(shown({ essential: false, testing: true }, 'arms.discharged=true; return faces_shown();')).toMatchObject({ power: false, test: true, air: false, ready: false, discharged: true })
    expect(shown({ master: 'ag' }, 'return faces_shown();')).toMatchObject({ air: false, ground: true }) // the A/G light, and not A/A's
  })
  it('lights the push lights, the station buttons and the indicator\'s lights from it each frame with the lamps', () => {
    const block = /\n\t\{ const s=faces_shown\(\), ind=s\.indicator;[^\n]*\n[^\n]*\n[^\n]*\n[^\n]*\}\n/.exec(source)?.[0] ?? '' // in lamps_update
    expect(block).not.toBe('')
    const lit = new Function(`const lit={}, PIT_STATIONS=${/\nconst PIT_STATIONS=(\{[^\n]*\});/.exec(source)?.[1] ?? '{}'};
      const faces_shown=()=>({ air:true, ground:false, ready:true, discharged:false, stations:[5,8], indicator:{ fail:false, offset:true, special:false, limit:true, power:true } });
      ${block} return lit;`)() as Record<string, boolean>
    expect(lit).toEqual({ mode_air: true, mode_ground: false, extinguisher_ready: true, extinguisher_discharged: false, jettison_station_centre: true, jettison_station_left_inboard: false,
      jettison_station_right_inboard: false, jettison_station_left_outboard: false, jettison_station_right_outboard: true, threat_fail: false, threat_offset_enable: true, threat_special_enable: false, threat_limit: true, threat_on: true })
    const lamps = new Set([...Object.keys(points.cockpit.lamps ?? {}), ...points.cockpit.legends.map((l) => l.lamp).filter(Boolean)])
    for (const name of Object.keys(lit)) expect(lamps.has(name), name).toBe(true) // each a lens or a lit legend of the cockpit's
    expect(source).toMatch(/\n\t\tpower_step\(out\);[^\n]*\n\tlamps_update\(out\);\n/) // every frame, in update_gauges
  })
  it('draws the SELECT JETT knob at the position the game holds, a click turning it a position, clockwise on the right button', () => {
    const arms = armament.fresh(true), pit = wired({ arms })
    expect(armament.SELECT.map((select) => { arms.select = select; return drawn(pit.frame(), 'jettison_select') })).toEqual([0, 1, 2, 3, 4]) // L FUS MSL, SAFE, R FUS MSL, RACK/LCHR, STORES
    expect(turned(pit.frame(), 'jettison_select')).toBeCloseTo(points.joints.jettison_select.keys![4][1], 9)
    arms.select = 'safe'
    expect([1, 1, -1, -1, -1].map((d) => { pit.click('jettison_select', d); return arms.select })).toEqual(['right', 'rack', 'right', 'safe', 'left'])
    expect(points.joints.jettison_select.axis![1]).toBeGreaterThan(0) // its axis out of the panel, toward the pilot
    expect(points.joints.jettison_select.keys!.every(([, angle], k, all) => k === 0 || angle < all[k - 1][1])).toBe(true) // so each detent clockwise of the one before, as he sees it
  })
  it('sends a click on each of the panels\' controls to it', () => {
    const pressed: string[] = [], arms = armament.fresh(true), suite = countermeasures.fresh(true)
    const pit = wired({ arms, suite, sim_time: 10, pit_press: (action: string, d: number) => pressed.push(`${action} ${d}`) })
    pit.click('master_arm', 1)
    expect(arms.arm).toBe(false) // to SAFE
    for (const joint of ['mode_air', 'mode_ground', 'extinguisher', 'jettison_emergency']) pit.click(joint, -1)
    expect(pressed).toEqual(['mode.air 0', 'mode.ground 0', 'extinguisher 0', 'jettison.emergency 0'])
    pit.click('jettison_station_centre', -1); pit.click('jettison_station_right_outboard', 1)
    expect(arms.stations).toEqual([5, 8])
    pit.click('threat_offset', -1); pit.click('threat_display', -1)
    expect(countermeasures.indicator(suite.receiver, 10)).toMatchObject({ offset: true, limit: true })
    expect(legend('threat_offset')).toContain('OFFSET')
  })
  // pit_click: a click in the cockpit view, its ring or the display's picture under the pointer
  const clicked = (o: { ring?: string; playback?: boolean; button?: number; hit?: boolean }) => new Function('o', `let ddi_dirty=false; const running=true, playback=!!o.playback, HW=800, HH=600, cockpit_cam={};
    const calls=[], pit_new={ fitted:{} }, pit_reach=()=>o.ring?{ name:o.ring }:null, pit_new_click=(f,r,d)=>calls.push([r.name,d]);
    const screen={ mesh:{}, display:"left" }, ownship={ group:{ userData:{ screens:[screen] } } };
    const _click_at={ set:()=>_click_at }, _click_ray={ setFromCamera:()=>{}, intersectObjects:(list)=>o.hit?[{ object:list[0], uv:{ x:0.5, y:0.5 } }]:[] };
    const button_of=()=>0, ddi_state={ left:{ menu:"", page:"rdr" } }, rdr_face=()=>true, grid_face=()=>true, screens_update=()=>calls.push(["screen"]);
    ${lift('pit_click')}
    pit_click({ clientX:400, clientY:300, button:o.button??0 }); return calls;`)(o) as unknown[][]
  it('sends a click at a control\'s ring to it, right +1, left -1 and middle 0, before a display\'s picture', () => {
    expect([2, 0, 1].map((button) => clicked({ ring: 'master_arm', button, hit: true })[0])).toEqual([['master_arm', 1], ['master_arm', -1], ['master_arm', 0]])
    expect(clicked({ ring: 'master_arm', hit: true })).toHaveLength(1) // the picture behind it is not asked
    expect(clicked({ hit: true })).toEqual([['screen']]) // the TDC on the attack format
  })
  it('sends nothing for a click off every control and every picture, nor a replay\'s to its controls', () => {
    expect(clicked({})).toEqual([])
    expect(clicked({ hit: true, button: 2 })).toEqual([]) // past the rings only the left button answers
    expect(clicked({ ring: 'master_arm', playback: true })).toEqual([])
  })
})
