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
import { fit, fly, type Points } from './cockpit'
import { lacks } from './edge'
import { Radar } from './radar'

// Configuration is a state, so it lives on the bottom-right status stack where
// it can be read back; the centre banner keeps the events. Wing fold and the
// parking brake follow their handles with no in-motion state (NATOPS 2.11.1,
// 2.10.3.4), and the cockpit view gets the NATOPS cautions the jet shows.
// engine.ts cannot be imported (WebGL at module scope), so the status stack
// and the configuration cautions are read as text and run against a stand-in
// jet, as trim-law.test.ts does.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const catalogue = readFileSync(fileURLToPath(new URL('../components/GameCanvas.tsx', import.meta.url)), 'utf8')
const points = JSON.parse(readFileSync(fileURLToPath(new URL('../assets/fa18c-cockpit.json', import.meta.url)), 'utf8')) as Points

// The detailed cockpit (#308) flown a frame as the engine flies it: cockpit.ts fits the points file's joints, each a
// node under its parent at rest, and engine.ts's pit_wiring and pit_new_wire, their types stripped, read each wired
// control's drive from the game, in a scope that hands every name they reach the test's state or a stand-in answering
// everything.
const loose: unknown = new Proxy(function () {}, { get: (_t, k) => (k === Symbol.toPrimitive ? () => 0 : loose), apply: () => loose })
function frame(scope: Record<string, unknown>) {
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
  const lift = (name: string) => { const start = source.indexOf(`\nfunction ${name}(`); expect(start, name).toBeGreaterThan(0); const end = /\n(?=\S)/.exec(source.slice(start + 1)); return source.slice(start, end ? start + 1 + end.index + 1 : undefined) }
  const text = ts.transpileModule(lift('pit_wiring') + lift('pit_new_wire'), { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText
  scope.pit_wires = null
  scope.pit_wire_lists = new WeakMap()
  const world = new Proxy(scope as Record<string | symbol, unknown>, {
    has: (t, k) => k in t || !(k in globalThis),
    get: (t, k) => (k in t ? t[k] : k === Symbol.unscopables ? undefined : loose),
    set: (t, k, v) => { t[k] = v; return true },
  })
  const wire = new Function('world', `with(world){ ${text}\n return pit_new_wire; }`)(world)
  fly(f, wire(f, {}))
  return f
}

const stackCode = /\n\t\{ const rows=\[\]; {3}\/\/ bottom of the stack first\n[\s\S]*?\n\t\thud_stack\.right=stack_draw\(rows,HW-40,HH-52-raise\); \}\n/.exec(source)?.[0] ?? ''
const cautionCode = /\n\tif\(fold_handle!=="lock"\) push\("WING UNLK"\);[\s\S]*?push\("PROBE UNLK"\);/.exec(source)?.[0] ?? ''

const statusCode = /\nfunction radar_status\(\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''

interface Jet { group?: { userData: { exterior: { fixed: boolean } } }; hook?: number; lifted?: { converted: number }; gear?: number; speedbrake?: number; fold?: number; foldTarget?: number; canopy?: number; canopyTarget?: number; probe?: number; probeTarget?: number; gauges?: { rpmL: number; rpmR: number } }
interface World { kind?: string; engaged?: boolean; throttle?: boolean; dropped?: number; parachute?: boolean; hands?: boolean; jet?: Jet; handle?: string; parking?: boolean; gone?: boolean; dump?: boolean; secured?: [boolean, boolean]; sil?: boolean; acm?: string | null; jammer?: 'off' | 'armed' | 'loud'; declutter?: number; authentic?: boolean; ai?: 0 | 1 | 2; lit?: boolean; overlay?: 'full' | 'edge' | 'clean' | 'bare'; master?: string; radar?: (radar: Radar) => void }

// The rows the stack draws for a world, as [colour, text] with GR/AM as names.
function stack(world: World): string[] {
  if (!stackCode) throw new Error('status stack not found in engine.ts')
  const run = new Function('w', 'Radar', 'airframe', 'edge_lacks', `const kind=w.kind||"fa18c", other=w.kind||null, pit_station=w.hands===undefined?null:{ hands:()=>null }, station_work={ engaged:!!w.hands }, hold={ engaged:!!w.engaged }, atc_on=!!w.throttle, glance=100, atc_flash=w.dropped===undefined?-Infinity:glance-w.dropped, drogue_called=()=>!!w.parachute;
    const ownship={gear:1,hook:0,...w.jet}, authentic=!!w.authentic, furnished=!w.authentic&&!["clean","bare"].includes(w.overlay), GR="GR", AM="AM", STATE={datum:0,bank:1}, last_out=null, pitch_trim=()=>0, trim_manual=false, stab_cycle=0, flap_select=0;
    const parking=!!w.parking, fuel_dump=!!w.dump, secured=w.secured||[false,false], declutter=w.declutter||0, fold_handle=w.handle||"lock", master=w.master||"nav", D2R=Math.PI/180;
    const RADAR=Object.assign(new Radar(),{sil:!!w.sil, auto:!!w.acm, acm:w.acm||"bst"}), jammer_armed=()=>(w.jammer||"off")!=="off", jammer_loud=()=>w.jammer==="loud"; if(w.radar) w.radar(RADAR);
    const translate=t=>t, hud_stack={}, hctx={}, HW=0, HH=0, raise=0, rwr_ai=()=>w.ai||0, rwr_flash=()=>w.lit!==false; let drawn=[];
    const stack_draw=(rows)=>{ drawn=rows.map(([c,t])=>c+":"+t); return drawn; };
    ${/\nfunction trim_text\(pitch,roll\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''}
    ${statusCode}
    ${stackCode}
    return drawn;`) as (w: World, radar: typeof Radar, sheet: typeof airframe, missing: typeof lacks) => string[]
  return run(world, Radar, airframe, lacks)
}
// The configuration cautions raised for a jet.
function cautions(world: World): string[] {
  if (!cautionCode) throw new Error('configuration cautions not found in engine.ts')
  const run = new Function('w', `const ownship={...w.jet}, parking=!!w.parking, fold_handle=w.handle||"lock", canopy_gone=!!w.gone, rows=[]; const push=k=>rows.push(k);
    ${cautionCode}
    return rows;`) as (w: World) => string[]
  return run(world)
}

describe('wing fold and the parking brake follow their handles', () => {
  it('lights WINGS green from the handle leaving LOCK until it is back in', () => {
    for (const handle of ['fold', 'hold', 'spread']) expect(stack({ handle, jet: { fold: 0 } }), handle).toContain('GR:WINGS') // spread and not yet locked too
    expect(stack({ handle: 'lock', jet: { fold: 0 } }).some((row) => row.endsWith('WINGS'))).toBe(false)
  })

  it('spreads folded or held wings on the takeoff roll and locks them once spread, the way the handle would be worked', () => {
    const lines = /\n\tif\(st===ownship && \(fold_handle==="fold"\|\|fold_handle==="hold"\) && st\.speed>13\) fold_set\("spread"\);[^\n]*\n\tif\(st===ownship && fold_handle==="spread" && \(st\.fold\?\?0\)<=0\.001 && st\.speed>13\) fold_handle="lock";[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(lines).not.toBe('')
    const roll = (handle: string, fold: number, speed: number) => new Function('handle', 'fold', 'speed', `const ownship={ fold, speed, foldTarget:handle==="fold"?1:0 }, st=ownship; let fold_handle=handle;
      const fold_set=(h)=>{ fold_handle=h; ownship.foldTarget=h==="fold"?1:0; }; ${lines} return [fold_handle, ownship.foldTarget];`)(handle, fold, speed) as [string, number]
    expect(roll('fold', 1, 20)).toEqual(['spread', 0])
    expect(roll('hold', 0.5, 20)).toEqual(['spread', 0])
    expect(roll('spread', 0.3, 20)).toEqual(['spread', 0]) // still spreading
    expect(roll('spread', 0, 20)).toEqual(['lock', 0])
    expect(roll('fold', 1, 5)).toEqual(['fold', 1]) // taxiing
    expect(roll('spread', 0, 5)).toEqual(['spread', 0])
  })

  it('takes the handle from the wings in a replay, and a fresh jet\'s from its wings', () => {
    const replay = /\n\tfold_handle=ownship\.foldTarget>0\.5\?"fold":\(ownship\.fold\?\?0\)>0\.02\?"spread":"lock";[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(replay).not.toBe('')
    const handle = (foldTarget: number, fold: number) => new Function('foldTarget', 'fold', `const ownship={ foldTarget, fold }; let fold_handle=""; ${replay} return fold_handle;`)(foldTarget, fold) as string
    expect([handle(1, 0.3), handle(0, 0.3), handle(0, 0)]).toEqual(['fold', 'spread', 'lock'])
    expect(source).toMatch(/\n\texterior\.landing=[^\n]*\n\township\.foldTarget=ownship\.fold=st==="deck"\?1:0;[^\n]*\n\tfold_handle=\(ownship\.foldTarget\?\?0\)>0\.5\?"fold":"lock";[^\n]*\n\tadi_source=/) // folded on the deck spot, spread everywhere else (#133)
  })

  it('stands the handle out of the panel along its shaft while it is out of LOCK', () => {
    const joint = points.joints.wing_fold_pull, shaft = new THREE.Vector3().fromArray(joint.axis!).normalize()
    expect(joint.keys!.map(([at, out]) => [at, +out.toFixed(5)])).toEqual([[0, 0], [1, 0.01524]]) // 0.6 in out
    expect(points.joints.wing_fold.parent).toBe('wing_fold_pull') // the handle's turn rides it out
    for (const [handle, out] of [['lock', 0], ['spread', 1], ['hold', 1], ['fold', 1]] as [string, number][]) {
      const f = frame({ fold_handle: handle })
      expect(f.values[joint.drive!], handle).toBe(out)
      expect(f.nodes.get('wing_fold_pull')!.position.distanceTo(shaft.clone().multiplyScalar(0.01524 * out)), handle).toBeCloseTo(0, 9)
    }
  })

  it('lights PARK green on the handle, with no in-motion state', () => {
    expect(stack({ parking: true })).toContain('GR:PARK')
    expect(stack({ parking: false }).some((row) => row.endsWith('PARK'))).toBe(false)
  })

  it('raises WING UNLK on the same handle condition, and PARK BRK only with both engines above 80%', () => {
    for (const handle of ['fold', 'hold', 'spread']) expect(cautions({ handle, jet: { fold: 0 } }), handle).toContain('WING UNLK')
    expect(cautions({ handle: 'lock', jet: { fold: 0 } })).not.toContain('WING UNLK')
    expect(cautions({ parking: true, jet: { gauges: { rpmL: 85, rpmR: 85 } } })).toContain('PARK BRK')
    expect(cautions({ parking: true, jet: { gauges: { rpmL: 70, rpmR: 99 } } })).not.toContain('PARK BRK')
    expect(cautions({ parking: false, jet: { gauges: { rpmL: 99, rpmR: 99 } } })).not.toContain('PARK BRK')
  })

  it('raises CANOPY until down and locked, and PROBE UNLK only on a retract that has not finished', () => {
    expect(cautions({ jet: { canopyTarget: 1, canopy: 0 } })).toContain('CANOPY')
    expect(cautions({ jet: { canopyTarget: 0, canopy: 0.3 } })).toContain('CANOPY')
    expect(cautions({ jet: { canopyTarget: 0, canopy: 0 } })).not.toContain('CANOPY')
    expect(cautions({ gone: true, jet: { canopyTarget: 0, canopy: 0 } })).toContain('CANOPY') // jettisoned (#113): never down and locked again
    expect(cautions({ jet: { probeTarget: 1, probe: 1 } })).not.toContain('PROBE UNLK') // extended normally: no light
    expect(cautions({ jet: { probeTarget: 0, probe: 0.5 } })).toContain('PROBE UNLK')
    expect(cautions({ jet: { probeTarget: 0, probe: 0 } })).not.toContain('PROBE UNLK')
  })
})

describe('switch states sit on the status stack', () => {
  it('shows fuel dump, a secured engine, radar silent, the jammer, the ACM condition and the reject level', () => {
    expect(stack({ dump: true })).toContain('GR:FUEL DUMP')
    expect(stack({ secured: [true, false] })).toContain('AM:L ENG SECURED')
    expect(stack({ secured: [false, true] })).toContain('AM:R ENG SECURED')
    expect(stack({ sil: true })).toContain('GR:SIL')
    expect(stack({ jammer: 'armed' })).toContain('GR:JAM ARM')
    expect(stack({ jammer: 'loud' })).toContain('AM:XMIT')
    expect(stack({ acm: 'bst' })).toContain('GR:ACM BST')
    expect(stack({ acm: 'vacq' })).toContain('GR:ACM VACQ')
    expect(stack({ acm: 'wacq' })).toContain('GR:ACM WACQ')
    expect(stack({ declutter: 2 })).toContain('GR:REJ 2')
    expect(stack({})).toEqual([]) // a clean jet in its default switch positions shows nothing
  })

  // An aircraft's own display stands in the middle once its cockpit is there (edge.ts).
  it("shows the autopilot and the automatic throttle where an aircraft's own display leaves them out", () => {
    expect(stack({ kind: 'typhoon', engaged: true, throttle: true })).toEqual(['GR:A/P', 'GR:A/T'])
    expect(stack({ kind: 'rafale', engaged: true, throttle: true })).toEqual(['GR:A/P'])
    expect(stack({ kind: 'j35', engaged: true, throttle: true })).toEqual([])
    expect(stack({ engaged: true, throttle: true })).toEqual([]) // the F/A-18C's shows them itself
  })
  it("shows an autopilot that is the cockpit's own", () => {
    expect(stack({ kind: 'rafale', hands: true })).toEqual(['GR:A/P'])
    expect(stack({ kind: 'rafale', hands: false })).toEqual([])
    expect(stack({ kind: 'sr22', hands: true })).toEqual([]) // its own display does
  })
  it('flashes the automatic throttle for ten seconds after it drops out, its row kept', () => {
    const at = [0, 0.3, 9.9, 10.1].map((dropped) => stack({ kind: 'typhoon', dropped }))
    expect(at).toEqual([['GR:A/T'], ['GR:A/T'], ['GR:A/T'], []])
  })
  it('shows a braking parachute called out, on an aircraft that has one', () => {
    expect(stack({ kind: 'typhoon', parachute: true })).toEqual(['GR:PARACHUTE'])
    expect(stack({ parachute: true })).toEqual([])
    expect(catalogue).toContain('PARACHUTE: msg`PARACHUTE`')
  })
  it("leaves the reject level, which works the F/A-18C's display alone, off the others'", () => {
    expect(stack({ kind: 'typhoon', declutter: 2 })).toEqual([])
  })

  it('no longer announces those switches on the centre banner, keeping only the refusals', () => {
    const refusals = ['WINGS LOCKED', 'CANOPY LOCKED']
    for (const action of ['probe', 'fold', 'canopy', 'brake.parking', 'dump', 'secure.port', 'secure.starboard', 'jammer', 'radar.silent', 'reject', 'uncage']) {
      const line = source.split('\n').find((at) => at.includes(`ch===key_of("${action}")`)) ?? ''
      expect(line, action).not.toBe('')
      const calls = [...line.matchAll(/notice\(([^;]*?)\);/g)].map((m) => m[1])
      expect(calls.filter((call) => !refusals.some((word) => call.includes(word))), action).toEqual([])
    }
    const acm = /\nfunction acm_press\(\)\{[\s\S]*?\n(?=function |let |const )/.exec(source)?.[0] ?? source.slice(source.indexOf('RADAR.acm="vacq"') - 200, source.indexOf('RADAR.acm="vacq"') + 200)
    expect(acm).not.toMatch(/notice\("ACM/)
    expect(source).not.toMatch(/notice\(translate\("(CANOPY CLOSING|WINGS SPREADING)"\)\)/)
  })

  it('drops the retired announcements from the HUD catalogue', () => {
    for (const retired of ['PROBE IN', 'PROBE OUT', 'CANOPY OPEN', 'CANOPY CLOSED', 'CANOPY CLOSING', 'WINGS FOLDING', 'WINGS SPREADING']) {
      expect(catalogue, retired).not.toContain(`'${retired}': msg`)
    }
  })
})

// The radar's search on the HUD view's stack (#318): the mode, the bars scanned
// and a tilted scan's elevation, as the attack format prints them, under an
// air-to-air master, SIL or not. In ACM the condition's row stands alone.
describe("the radar's row in the HUD view", () => {
  const tilted = (degrees: number) => (r: Radar) => { r.centre = { azimuth: 0, elevation: (degrees * Math.PI) / 180 } }
  it('reads RWS and the bars scanned under each air-to-air master, SIL or not', () => {
    for (const master of ['gun', '9m', '120c']) expect(stack({ master }), master).toEqual(['GR:RWS 4B'])
    expect(stack({ master: '120c', sil: true })).toEqual(['GR:SIL', 'GR:RWS 4B'])
  })
  it('reads TWS with the bars it scans, and the bars stepped', () => {
    expect(stack({ master: '120c', radar: (r) => { r.mode = 'tws' } })).toEqual(['GR:TWS 2B']) // four asked, two scanned as TWS caps the frame
    expect(stack({ master: 'gun', radar: (r) => { r.bars = 0 } })).toEqual(['GR:RWS 1B'])
    expect(stack({ master: 'gun', radar: (r) => { r.bars = 3 } })).toEqual(['GR:RWS 6B'])
  })
  it('adds where a tilted scan points, in signed whole degrees, and nothing pointed level', () => {
    expect(stack({ master: 'gun', radar: tilted(-10) })).toEqual(['GR:RWS 4B EL -10°'])
    expect(stack({ master: 'gun', radar: tilted(6.4) })).toEqual(['GR:RWS 4B EL +6°'])
    expect(stack({ master: 'gun', radar: tilted(-0.4) })).toEqual(['GR:RWS 4B'])
  })
  it('gives way to the ACM row while a condition is armed', () => {
    expect(stack({ master: 'gun', acm: 'bst' })).toEqual(['GR:ACM BST'])
    expect(stack({ master: '9m', acm: 'wacq', sil: true })).toEqual(['GR:SIL', 'GR:ACM WACQ'])
  })
  it('is not shown in NAV or air-to-ground, nor where the stack is not drawn', () => {
    expect(stack({ master: 'nav' })).toEqual([])
    expect(stack({ master: 'ag' })).toEqual([])
    expect(stack({ master: 'gun', authentic: true })).toEqual([])
    expect(stack({ master: 'gun', overlay: 'bare' })).toEqual([])
  })
  it('reads the mode, the bars and the tilt as the attack format does', () => {
    const page = /\nfunction ddi_rdr\(x\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''
    for (const piece of ['RADAR.mode==="rws"?"RWS":"TWS"', 'RADAR.count()+"B"', 'Math.round(RADAR.centre.elevation/D2R)', 'EL "+(tilt>0?"+":"-")+Math.abs(tilt)+"°"']) {
      expect(page, piece).toContain(piece)
      expect(statusCode, piece).toContain(piece)
    }
  })
})

// The cockpit has the gear lights in the handle and on the panel and the HOOK
// light (NATOPS 2.10.1, FO-5), so GEAR and HOOK leave the cockpit view's screen
// corner; the HUD view, which has no panel, keeps them.
describe('the gear and hook legends', () => {
  const jet = { gear: 0.5, hook: 1 }
  it('show in the HUD view', () => {
    expect(stack({ jet })).toEqual(expect.arrayContaining(['AM:GEAR', 'GR:HOOK']))
  })
  it('says nothing of gear that never moves', () => {
    expect(stack({ jet: { gear: 0, group: { userData: { exterior: { fixed: true } } } } })).toEqual([])
  })
  // the F-35B has no hook: that lever converts it (lift.ts)
  it('name the lift fan on a jet that has one, amber until it is converted', () => {
    const at = (converted: number) => stack({ jet: { gear: 1, hook: 1, lifted: { converted } } })
    expect([at(0), at(0.5), at(1)]).toEqual([[], ['AM:LIFT FAN'], ['GR:LIFT FAN']])
  })
  it('leave the cockpit view, where the panel lights show the gear and hook', () => {
    const rows = stack({ jet, authentic: true })
    expect(rows.some((row) => row.endsWith(':GEAR') || row.endsWith(':HOOK'))).toBe(false)
  })
  it("leave the HUD view's clean and bare overlays with the rest of the edge, and stay at full and edge (#260)", () => {
    for (const overlay of ['full', 'edge'] as const) expect(stack({ jet, overlay }), overlay).toEqual(expect.arrayContaining(['AM:GEAR', 'GR:HOOK']))
    for (const overlay of ['clean', 'bare'] as const) expect(stack({ jet, overlay, sil: true }), overlay).toEqual([])
  })
})

// The glareshield's AI light (#241), which the HUD view has no glareshield to
// show: the status stack carries it at its foot, steady for an air intercept
// radar locked on and flashing for a threat engaging us, its row held through
// a dark flash so the rows above do not jump.
describe('the AI light in the HUD view', () => {
  it('stands at the foot of the stack, steady for a lock', () => {
    expect(stack({ ai: 1, sil: true })).toEqual(['AM:AI', 'GR:SIL'])
    expect(stack({ ai: 1, lit: false })).toEqual(['AM:AI']) // a lock does not flash
  })
  it('flashes for a threat engaging us, keeping its row while dark', () => {
    expect(stack({ ai: 2, sil: true })).toEqual(['AM:AI', 'GR:SIL'])
    expect(stack({ ai: 2, sil: true, lit: false })).toEqual(['AM:', 'GR:SIL'])
  })
  it('is gone with nothing locked on, and never in the cockpit view, whose glareshield has the light itself', () => {
    expect(stack({ ai: 0 })).toEqual([])
    expect(stack({ ai: 2, authentic: true })).toEqual([])
  })
  it('follows the light: the lamp and the row read one state', () => {
    const line = /\n\t\{ const ai=rwr_ai\(\); lit\.threat_interceptor=[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe('')
    const lamp = (ai: number, flash: boolean) => new Function('ai', 'flash', `const lit={}, rwr_ai=()=>ai, rwr_flash=()=>flash; ${line} return lit.threat_interceptor;`)(ai, flash) as boolean
    for (const ai of [0, 1, 2] as const) for (const lit of [true, false]) expect(lamp(ai, lit), `${ai} ${lit}`).toBe(stack({ ai, lit }).includes('AM:AI'))
    expect(points.cockpit.lamps!.threat_interceptor.colour).toBeTruthy() // the glareshield's AI lens
  })
})
