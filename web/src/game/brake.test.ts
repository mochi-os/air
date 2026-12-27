// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import ts from 'typescript'
import { describe, expect, it } from 'vitest'
import { airframe } from './airframes'
import * as cockpit from './cockpit'

// A remote jet's speed brake is animated from the target the wire carries,
// eased at the actuator's own travel (2.5 s stowed to full, the flight
// core's Rate.Brake) so a wingman's panel opens at the pace the ownship's
// does. engine.ts cannot be imported (WebGL at module scope).
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
// the detailed cockpit's points file: each control's joint, and the dials
const points = JSON.parse(readFileSync(fileURLToPath(new URL('../assets/fa18c-cockpit.json', import.meta.url)), 'utf8')) as cockpit.Points & {
  cockpit: { dials: Record<string, { centre: number[]; radius: number }> }
}

// The cockpit's controls tied to the game (#308): pit_wiring() gives each joint the game has a state for its wire,
// read every frame to fly the control and set by a click (pit_new_click). They are lifted together, from PitWire to
// pit_new_wheel, their types stripped, and run against a scope that hands every name they reach a stand-in,
// cockpit.ts stepping the controls.
// a stand-in that answers every property and every call with itself
const loose: unknown = new Proxy(function () {}, { get: (_t, k) => (k === Symbol.toPrimitive ? () => 0 : loose), apply: () => loose })
interface Wire { read?: () => number; set?: (v: number) => void }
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
// clicks one control through its wire, d +1 the right button and -1 the left, its sense +1: a cockpit with no meshes
function click(scope: Record<string, unknown>, name: string, d: number): boolean {
  const rests: Record<string, number> = {}
  for (const c of Object.values(points.joints)) if (c.drive) rests[c.drive] = c.rest ?? rests[c.drive] ?? 0
  const f = { root: new THREE.Object3D(), points, posed: [], values: { ...rests }, rests, held: null, sense: { [name]: 1 } }
  return pit(scope).click(f, { name, x: 0, y: 0, radius: 1, depth: 1, world: new THREE.Vector3() }, d)
}

describe('the remote speed brake', () => {
  it("opens at the actuator's pace", () => {
    const line = /st\.speedbrake\+=THREE\.MathUtils\.clamp\(\(st\.speedbrakeTarget\?\?0\)-st\.speedbrake,-([\d.]+)\*dt,([\d.]+)\*dt\);/.exec(source)
    expect(line).not.toBeNull()
    expect(Number(line?.[1])).toBeCloseTo(0.4, 5)
    expect(Number(line?.[2])).toBeCloseTo(0.4, 5)
  })
})

// The ANTI SKID switch (NATOPS 2.10.3.2, #114). ON, touchdown protection holds
// the pedals off from touchdown until the wheels spin up past 50 kt, or for
// 3 s if they do not, and does nothing below 10 kt. OFF, the sample says so and
// the flight core blows the main tyres under braking at speed (gear.go).
// Carrier operations fly it OFF (NATOPS 8.2.3).
const bridge = readFileSync(fileURLToPath(new URL('./flight.ts', import.meta.url)), 'utf8')
const wire = readFileSync(fileURLToPath(new URL('./net.ts', import.meta.url)), 'utf8')
const protection = /\nlet pulled=false;[^\n]*\nlet antiskid=true;\nfunction guarded\(\)\{[^\n]*\nlet spun=[^\n]*\nfunction brakes_held\(\)\{[^\n]*\n[^\n]*\n[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
const pressfn = /\nfunction pit_press\(action,direction\)\{ const d=[\s\S]*?\n\t\} \}\n/.exec(source)?.[0] ?? ''
const KT = 1 / 1.94384

// roll feeds brakes_held a run of [time, grounded, knots, touchdown] frames
// with the switch and the brake handle as given, and returns whether each
// frame held the pedals.
function roll(frames: [number, boolean, number, number][], on = true, handle = 'norm'): boolean[] {
  if (!protection) throw new Error('the anti-skid block not found in engine.ts')
  return new Function('frames', 'on', 'handle', `let sim_time=0, parking=false; const ownship={ speed:0, grounded:false }, landing={ at:-Infinity }, fed=()=>true; ${protection}
    antiskid=on; pulled=handle==="emerg"; parking=handle==="park";
    return frames.map(([t,grounded,knots,at])=>{ sim_time=t; ownship.grounded=grounded; ownship.speed=knots; landing.at=at; return brakes_held(); });`)(
    frames.map(([t, grounded, knots, at]) => [t, grounded, knots * KT, at]), on, handle) as boolean[]
}

describe('the ANTI SKID switch', () => {
  it('holds the pedals for 3 s after a touchdown the wheels do not spin up from', () => {
    expect(roll([[9, false, 45, -Infinity], [10, true, 45, 10], [12.9, true, 40, 10], [13.1, true, 38, 10]])).toEqual([false, true, true, false])
  })

  it('lets the pedals go the moment the wheels pass 50 kt, and keeps them free as the jet slows', () => {
    expect(roll([[9, false, 130, -Infinity], [10, true, 130, 10], [11, true, 45, 10], [12, true, 30, 10]])).toEqual([false, false, false, false])
  })

  it('protects each touchdown afresh after a bounce', () => {
    expect(roll([[10, true, 60, 10], [10.5, false, 48, 10], [11, true, 45, 11]])).toEqual([false, false, true])
  })

  it('does nothing below 10 kt, in the air, or with the switch OFF', () => {
    expect(roll([[10, true, 8, 10]])).toEqual([false])
    expect(roll([[10, false, 45, 9]])).toEqual([false])
    expect(roll([[10, true, 45, 10], [11, true, 40, 10]], false)).toEqual([false, false])
  })

  it('works on the normal brakes only: EMERG and PARK run without it (2.10.3.3)', () => {
    expect(roll([[10, true, 45, 10]], true, 'emerg')).toEqual([false])
    expect(roll([[10, true, 45, 10]], true, 'park')).toEqual([false])
  })

  it('lets a jet that lands on its lift brake at once, however slowly it comes down', () => {
    const down = /\n(\tif\(\(ownship\.lifted\?\.converted\?\?0\)>0\) spun=landing\.at;)[^\n]*\n\tconst withheld=brakes_held\(\);/.exec(source)?.[1]
    expect(down).toBeTruthy()
    const held = (converted: number | null) => new Function('converted', `let sim_time=10.5, parking=false; const ownship={ speed:${40 * KT}, grounded:true, lifted:converted===null?null:{ converted } }, landing={ at:10 }, fed=()=>true; ${protection}
      ${down}
      return brakes_held();`)(converted) as boolean
    expect(held(1)).toBe(false)
    expect(held(0)).toBe(true) // its lift shut, it lands as any jet
    expect(held(null)).toBe(true)
  })

  it('holds the pedals only, never the parking brake, and watches the spin-up every frame', () => {
    expect(source).toMatch(/\n\tconst withheld=brakes_held\(\);[^\n]*\n\tinput\.brake=brakes_step\(keys\.has\(key_of\("brake\.wheel"\)\)&&!withheld,dt\);/)
    // read_input calls the module's held() for the trim switches: a local of that
    // name shadows it for the whole function and kills the frame loop at its first read
    const reader = /\nfunction read_input\(dt\)\{[\s\S]*?\n\}\n/.exec(source)?.[0] ?? ''
    expect(reader).toMatch(/held\("trim\.up"\)/)
    expect(reader).not.toMatch(/\b(?:const|let|var) held\b/)
  })

  it('spawns OFF for a cat shot and every recovery, ON from the field and in the air', () => {
    const line = /\n\tantiskid=st!=="carrier"&&st!=="deck"&&!recovery_start\(\);[^\n]*\n/.exec(source)?.[0] ?? ''
    const recovery = /\nfunction recovery_start\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe('')
    expect(recovery).not.toBe('')
    const spawn = (st: string) => new Function('st', `let antiskid=null; const mission_start=()=>st; ${recovery} ${line} return antiskid;`)(st) as boolean
    expect(['carrier', 'deck', 'groove', 'case1', 'case2', 'case3'].map(spawn)).toEqual([false, false, false, false, false, false]) // the parked deck and the groove carrier operations too (#133)
    expect(['runway', 'apron', 'final', 'air', 'joust'].map(spawn)).toEqual([true, true, true, true, true])
  })

  it('is wired to the cockpit\'s switch, ON then OFF, and a click throws it', () => {
    expect(points.joints.brake_skid.positions).toBe(2)
    const scope: Record<string, unknown> = { antiskid: true }, w = pit(scope).wires.brake_skid
    expect(w.read!()).toBe(0)
    for (const [d, on] of [[1, false], [1, true], [-1, false], [-1, true]] as [number, boolean][]) {
      expect(click(scope, 'brake_skid', d)).toBe(true)
      expect(scope.antiskid, `${d}`).toBe(on) // either button throws it
      expect(w.read!()).toBe(on ? 0 : 1)
    }
    if (!pressfn) throw new Error('pit_press not found in engine.ts')
    const press = new Function('on', `let antiskid=on; ${pressfn} pit_press("antiskid",1); return antiskid;`)
    expect(press(true)).toBe(false)
    expect(press(false)).toBe(true)
  })

  it('reaches the flight core as bypass, flag bit 2048, in both samples', () => {
    expect(source).toMatch(/\n\t\tbypass:!guarded\(\), [^\n]*gear:handle_down\(ownship\),/)
    expect(source).toMatch(/brake:input\.brake, bypass:!guarded\(\), [^\n]*trim:/)
    expect(bridge).toMatch(/\n {2}bypass: boolean/)
    expect(bridge).toMatch(/\n {4}\(controls\.bypass \? 2048 : 0\) \|\n/)
    expect(wire).toMatch(/\n {2}bypass: boolean/)
  })
})

// The brakes' hydraulics (NATOPS 2.7.1, 2.7.4, 2.10.3.3, #13). The normal
// brakes need HYD 2, the right engine's pump; EMERG and PARK run on HYD 2B or,
// without it, on the brake accumulator, whose gas charge makes each application
// cost more the fuller it is: 1/p rises by 1/80,000 an application.
const hydraulics = /\nconst ACCUMULATOR=[^\n]*\nlet brake_accumulator=[^\n]*\nlet drawn=[^\n]*\nfunction hydraulic\(\)\{[^\n]*\nfunction brakes_step\(pedals,dt\)\{[^\n]*\n[^\n]*\n[^\n]*\n[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
type Step = [boolean, string, boolean, number]   // pedals, handle, HYD 2 up, seconds
// run feeds brakes_step a run of steps and returns what each braked and the
// accumulator's pressure after it.
function run(steps: Step[], start?: number): { braked: boolean[]; psi: number[] } {
  if (!hydraulics) throw new Error('the brake hydraulics not found in engine.ts')
  return new Function('steps', 'start', `let pulled=false, parking=false; const ownship={ gauges:{ spoolR:0.5 } }, airframe=()=>({}); ${hydraulics}
    if(start!==undefined) brake_accumulator=start;
    const braked=[], psi=[];
    for(const [pedals,handle,pump,dt] of steps){ pulled=handle==="emerg"; parking=handle==="park"; ownship.gauges.spoolR=pump?0.5:0; braked.push(brakes_step(pedals,dt)); psi.push(brake_accumulator); }
    return { braked, psi };`)(steps, start) as { braked: boolean[]; psi: number[] }
}
// presses: n presses and releases of the pedals in EMERG without HYD 2
const presses = (n: number): Step[] => Array.from({ length: n }, () => [[true, 'emerg', false, 0.1], [false, 'emerg', false, 0.1]] as Step[]).flat()

describe('the brake hydraulics', () => {
  it('brake on HYD 2 alone at NORM, and not at all without it', () => {
    expect(run([[true, 'norm', true, 0.1], [true, 'norm', false, 0.1]])).toEqual({ braked: [true, false], psi: [3000, 3000] })
  })

  it('run EMERG and PARK on HYD 2B while the pump turns, drawing nothing', () => {
    expect(run([[true, 'emerg', true, 0.1], [false, 'park', true, 0.1]])).toEqual({ braked: [true, true], psi: [3000, 3000] })
  })

  it('draw one application a press from the accumulator without HYD 2, however long it is held', () => {
    const { braked, psi } = run([[true, 'emerg', false, 0.1], [true, 'emerg', false, 0.1], [false, 'emerg', false, 0.1], [true, 'emerg', false, 0.1]])
    expect(braked).toEqual([true, true, false, true])
    expect(psi[0]).toBeCloseTo(3000 / (1 + 3000 / 80000), 6)
    expect(psi[1]).toBe(psi[0])
    expect(psi[3]).toBeCloseTo(psi[0] / (1 + psi[0] / 80000), 6)
  })

  it('give about fourteen applications down to the 2,000 psi redline and five more to BRK ACCUM, where it is empty', () => {
    const { braked, psi } = run(presses(21))
    const after = psi.filter((_, i) => i % 2 === 0)   // the pressure after each press
    expect(after[12]).toBeGreaterThan(2000)
    expect(after[13]).toBeLessThan(2000)
    expect(after.slice(14, 19).every((p) => p > 1750)).toBe(true)   // five full applications past the redline
    expect(after[19]).toBe(1750)
    expect(braked.filter((_, i) => i % 2 === 0)).toEqual([...Array(20).fill(true), false])   // the twenty-first finds it empty
  })

  it('hold the parking brake on its one application', () => {
    const { braked, psi } = run([[false, 'park', false, 0.1], [false, 'park', false, 5], [true, 'park', false, 0.1]])
    expect(braked).toEqual([true, true, true])
    expect(new Set(psi).size).toBe(1)
    expect(psi[0]).toBeLessThan(3000)
  })

  it('keep an EMERG application going on the accumulator when HYD 2 goes in the middle of it', () => {
    const { braked, psi } = run([[true, 'emerg', true, 0.1], [true, 'emerg', false, 0.1], [true, 'emerg', false, 0.1]])
    expect(braked).toEqual([true, true, true])
    expect(psi[0]).toBe(3000)
    expect(psi[1]).toBeLessThan(3000)
    expect(psi[2]).toBe(psi[1])
  })

  it('recharge from HYD 2 at 20 psi a second, to full and no further', () => {
    expect(run([[false, 'norm', true, 10]], 2000).psi).toEqual([2200])
    expect(run([[false, 'norm', true, 100]], 2000).psi).toEqual([3000])
    expect(run([[false, 'norm', false, 100]], 2000).psi).toEqual([2000])
  })

  it('read HYD 2 from the right engine, as the gauges do', () => {
    const up = (aircraft: string, spoolL: number, spoolR: number) =>
      new Function('airframe', 'ownship', `${hydraulics} return hydraulic();`)(airframe, { aircraft, gauges: { spoolL, spoolR } }) as boolean
    expect([up('fa18c', 0, 0.5), up('fa18c', 0.5, 0)]).toEqual([true, false])
    expect([up('a10c', 0, 0.5), up('a10c', 0.5, 0)]).toEqual([false, true]) // its left engine's system works its brakes
    expect(source).toMatch(/spoolL:gL, spoolR:gR,/)
  })

  it('refill a fresh jet, and raise BRK ACCUM on the left DDI at 1,750 psi', () => {
    expect(source).toMatch(/\n\tbrake_accumulator=ACCUMULATOR\.full; drawn=false;/)
    const line = /\n\tif\(brake_accumulator<=ACCUMULATOR\.empty\) captions\.push\("BRK ACCUM"\);[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe('')
    const raised = (psi: number) => new Function('psi', `const ACCUMULATOR={ empty:1750 }, brake_accumulator=psi, captions=[]; ${line}
      return captions;`)(psi) as string[]
    expect(raised(1750)).toEqual(['BRK ACCUM'])
    expect(raised(1751)).toEqual([])
  })
})

// The emergency/parking brake handle (NATOPS 2.10.3.3, 2.10.3.4): out to its
// detent is EMERG, out and turned is PARK. A click steps it, the key toggles PARK.
describe('the emergency/parking brake handle', () => {
  const handle = (d: number, at: string) => {
    if (!pressfn) throw new Error('pit_press not found in engine.ts')
    return new Function('d', 'at', `let parking=at==="park", pulled=at==="emerg"; const THREE={MathUtils:{clamp:(v,lo,hi)=>Math.min(hi,Math.max(lo,v))}};
      ${pressfn} pit_press("brake.parking",d); return parking&&pulled?"both":parking?"park":pulled?"emerg":"norm";`)(d, at) as string
  }

  it('steps out NORM, EMERG, PARK on the right button and back in on the left, without wrapping', () => {
    expect([handle(1, 'norm'), handle(1, 'emerg'), handle(1, 'park')]).toEqual(['emerg', 'park', 'park'])
    expect([handle(-1, 'park'), handle(-1, 'emerg'), handle(-1, 'norm')]).toEqual(['emerg', 'norm', 'norm'])
  })

  it('toggles PARK on the key, from EMERG too', () => {
    expect([handle(0, 'norm'), handle(0, 'park'), handle(0, 'emerg')]).toEqual(['park', 'norm', 'park'])
  })

  // The cockpit's handle is two joints, brake_handle drawn out to its detent and brake_handle_twist turned on it:
  // each reads the brake's state, and a click on either ring steps the whole handle (#338): out NORM, EMERG, PARK
  // on the right button, back in on the left, which releases it.
  it('draws the handle out for EMERG and PARK and turns it for PARK alone', () => {
    const at = (s: Record<string, unknown>) => (s.parking && s.pulled ? 'both' : s.parking ? 'park' : s.pulled ? 'emerg' : 'norm')
    const state = (from: string) => ({ parking: from === 'park', pulled: from === 'emerg' })
    const shown = (from: string) => { const w = pit(state(from)).wires; return [w.brake_handle.read!(), w.brake_handle_twist.read!()] }
    expect([shown('norm'), shown('emerg'), shown('park')]).toEqual([[0, 0], [1, 0], [1, 1]]) // STOWED, OUT; and turned
    expect(points.joints.brake_handle_twist).toMatchObject({ parent: 'brake_handle', positions: 3 }) // EMERG, PARK, and past PARK to release
    const clicked = (name: string, from: string, d: number) => { const s: Record<string, unknown> = state(from); click(s, name, d); return at(s) }
    expect([clicked('brake_handle', 'norm', 1), clicked('brake_handle', 'emerg', 1), clicked('brake_handle', 'park', 1)]).toEqual(['emerg', 'park', 'park']) // stepped out NORM, EMERG, PARK on the right button, held at PARK
    expect([clicked('brake_handle', 'park', -1), clicked('brake_handle', 'emerg', -1), clicked('brake_handle', 'norm', -1)]).toEqual(['emerg', 'norm', 'norm']) // and back in on the left
    expect([clicked('brake_handle_twist', 'emerg', 1), clicked('brake_handle_twist', 'park', -1), clicked('brake_handle_twist', 'park', 1)]).toEqual(['park', 'emerg', 'park']) // the twist's ring works the handle as the handle's does
  })
})

// The brake accumulator pressure gauge (FO-5 item 33): psi x1000, 3 straight up
// and 45 degrees a thousand, redrawn whenever the pressure moves.
describe('the brake pressure gauge', () => {
  const draw = /\nfunction brake_draw\(b, psi\)\{[\s\S]*?\n\tb\.psi=Math\.round\(psi\); b\.tex\.needsUpdate=true; \}\n/.exec(source)?.[0] ?? ''
  const context = /\nfunction face_context\(f\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
  // the needle: the last stroke drawn, from its tail through the pivot to its tip
  const needle = (psi: number) => {
    if (!draw || !context) throw new Error('brake_draw or face_context not found in engine.ts')
    return new Function('psi', `const D2R=Math.PI/180, THREE={MathUtils:{clamp:(v,lo,hi)=>Math.min(hi,Math.max(lo,v))}}; const moves=[], lines=[];
      const x=new Proxy({}, { get:(o,k)=>k==="lineTo"?((a,b)=>lines.push([a,b])):k==="moveTo"?((a,b)=>moves.push([a,b])):()=>{}, set:()=>true });
      const b={ canvas:{ getContext:()=>x }, tex:{}, scale:1 }; ${context} ${draw} brake_draw(b,psi); return { tail:moves[moves.length-1], tip:lines[lines.length-1], psi:b.psi };`)(psi) as { tail: [number, number]; tip: [number, number]; psi: number }
  }

  it('points up at 3,000 psi, 45 degrees a thousand either side, and stops at the dial ends', () => {
    const at = (psi: number) => { const { tail, tip } = needle(psi); return Math.round(Math.atan2(tip[0] - tail[0], tail[1] - tip[1]) * 180 / Math.PI) }
    expect([at(3000), at(2000), at(4000), at(1750)]).toEqual([0, -45, 45, -56])
    expect(at(500)).toBe(at(1000))
    expect(needle(2891.6).psi).toBe(2892)
  })

  it('is laid on the cockpit\'s brake pressure dial, lit as its gauges, and redrawn as the accumulator moves', () => {
    const line = /\n\t\{ const f=dial\("brake_pressure",128,gauge_material\);[^\n]*\n/.exec(source)?.[0] ?? '' // in pit_faces, where the cockpit's dials are laid
    expect(line).not.toBe('')
    const laid = (has: boolean) => new Function('has', `const u={}, drawn=[], brake_accumulator=2891.6, gauge_material=()=>"gauge", brake_draw=(b,psi)=>drawn.push([b,psi]);
      const dial=(name,size,material)=>has?{ name, size, material:material() }:null; ${line} return { u, drawn };`)(has) as { u: { brake?: Record<string, unknown> }; drawn: unknown[][] }
    const { u, drawn } = laid(true)
    expect(u.brake).toEqual({ name: 'brake_pressure', size: 128, material: 'gauge', psi: null })
    expect(drawn).toEqual([[u.brake, 2891.6]]) // drawn as it is laid
    expect(laid(false)).toEqual({ u: {}, drawn: [] }) // nothing on a cockpit with no such dial
    expect(points.cockpit.dials.brake_pressure.radius).toBeGreaterThan(0)
    expect(source).toMatch(/\n\tif\(bk&&bk\.psi!==Math\.round\(brake_accumulator\)\) brake_draw\(bk,brake_accumulator\);/)
  })
})
