// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import ts from 'typescript'
import { describe, expect, it } from 'vitest'
import * as cockpit from './cockpit'
import * as countermeasures from './countermeasures'
import { live } from './rwr'
import { DEGREE } from './earth'
import * as magnetic from './magnetic'
import { cover, covered } from './model'
import { warns } from './proximity'

// The standby attitude reference indicator (NATOPS 2.12.2) carries pitch,
// roll, an OFF flag and a needle and ball - no ILS bars; the HUD needles and
// the ADI page keep the approach deviation. engine.ts cannot be imported (WebGL
// at module scope), so its functions are read as text, as the IFEI wiring test
// does, and the detailed cockpit's points file read beside them.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const points = JSON.parse(readFileSync(fileURLToPath(new URL('../assets/fa18c-cockpit.json', import.meta.url)), 'utf8')) as cockpit.Points & {
  cockpit: { dials: Record<string, { centre: number[]; normal: number[]; up: number[]; radius: number }> }
}
const strip = (text: string) => ts.transpileModule(text, { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText

// pit_faces run whole against the points file and cockpit.ts's disc, glass and pane: what it lays on the cockpit,
// kept in the jet's userData, and each drawing it starts, recorded with what it was given
interface Face { mesh: THREE.Mesh; canvas: { width: number; height: number }; tex: THREE.Texture }
function faces(): { u: Record<string, Face & Record<string, unknown>>; root: THREE.Group; drawn: Record<string, unknown[][]> } {
  const start = source.indexOf('\nfunction pit_faces(){')
  expect(start, 'pit_faces in engine.ts').toBeGreaterThan(0)
  const rest = source.slice(start + 1), text = rest.slice(0, (/\n(?=\S)/.exec(rest)?.index ?? rest.length) + 1)
  const line = (name: string) => { const m = new RegExp(`\\nconst ${name}=[^\\n]*\\n`).exec(source); expect(m, name).not.toBeNull(); return m![0] }
  const canvas = ['face_canvas', 'face_texture'].map((name) => lift(name)).join('')
  expect(canvas, 'face_canvas in engine.ts').toMatch(/function face_canvas\(width,height\)/)
  const drawn: Record<string, unknown[][]> = {}
  return new Function('THREE', 'cockpit', 'points', 'drawn', 'model_cover', 'model_covered', `const document={ createElement:()=>({ width:0, height:0, getContext:()=>({}) }) }, renderer={ capabilities:{ getMaxAnisotropy:()=>16 } };
    const u={}, ownship={ group:{ userData:u } }, PIT_NEW_POINTS=points, root=new THREE.Group(), pit_new={ root, windows:[], faces:false, cover:null }, mirror_env=null, mirror_mats=[];
    const part=new THREE.Mesh(new THREE.BoxGeometry()); part.layers.set(1); root.add(part);   // the cockpit's own meshes, on the ownship's layer
    const pit_glass=cockpit.glass, pit_pane=cockpit.pane, pit_disc=cockpit.disc, PIT_WINDOWS=cockpit.WINDOWS, screen_contrast=(m)=>m, ddi_blit=()=>{};
    let ifei_dirty=false, ufc_dirty=false; const law_index=200, radalt_inhibited=()=>true, brake_accumulator=2900, LAYER_OWN=1, LAYER_MIRROR=2;
    ${lift('mirror_drawn')}
    const gauge_material=(tex)=>new THREE.MeshStandardMaterial({ map:tex, name:"gauge" }), record=(name)=>(...a)=>{ (drawn[name]??=[]).push(a); };
    const standby_draw=record("standby"), rwr_draw=record("rwr"), radalt_draw=record("radalt"), brake_draw=record("brake"), cabin_draw=record("cabin"), clock_draw=record("clock"), pit_mirrors=()=>{}, pit_hud=()=>{}, pit_station=null;
    ${line('PIT_NEW_DISPLAYS')} ${line('PIT_NEW_WINDOW_SCALE')} ${canvas} ${strip(text)} pit_faces(); return { u, root, drawn };`)(THREE, cockpit, points, drawn, cover, covered)
}
// The cockpit's controls tied to the game (#308): pit_wiring() gives each joint the game has a state or an action
// for its wire, worked by a click (pit_new_click) or the wheel (pit_new_wheel). They are lifted together, from
// PitWire to pit_new_wheel, their types stripped, and run against a scope that hands every name they reach a
// stand-in, cockpit.ts stepping the controls.
// a stand-in that answers every property and every call with itself
const loose: unknown = new Proxy(function () {}, { get: (_t, k) => (k === Symbol.toPrimitive ? () => 0 : loose), apply: () => loose })
interface Wire { read?: () => number; set?: (v: number) => void; press?: () => void; pull?: () => void; act?: (d: number) => void }
type Fitted = ReturnType<typeof fitted>
type Ring = ReturnType<typeof ring>
interface Wiring { wires: Record<string, Wire>; click: (f: Fitted, r: Ring, d: number) => boolean; wheel: (f: Fitted, r: Ring, n: number) => boolean }
function pit(scope: Record<string, unknown>): Wiring {
  const start = source.indexOf('\ntype PitWire=')
  const end = source.indexOf('\nif(DEV_MODE) (dev_global as any).dev_pitclick=', start)
  expect(start, 'PitWire in engine.ts').toBeGreaterThan(0)
  expect(end, 'pit_new_wheel ends in engine.ts').toBeGreaterThan(start)
  const given = { pit_step: cockpit.step, pit_turn: cockpit.turn, pit_work: cockpit.press, pit_let: cockpit.release, pit_roll: cockpit.wheel, setTimeout: (f: () => void) => f() }   // a click's spring lets go at once
  for (const [k, v] of Object.entries(given)) if (!(k in scope)) scope[k] = v
  const world = new Proxy(scope as Record<string | symbol, unknown>, {
    has: (t, k) => k in t || !(k in globalThis),   // every free name the functions reach is the scope's
    get: (t, k) => (k in t ? t[k] : k === Symbol.unscopables ? undefined : loose),   // with() asks for unscopables first: none
    set: (t, k, v) => { t[k] = v; return true },
  })
  return new Function('world', `with(world){ ${strip(source.slice(start, end))}\n return { wires:pit_wiring(), click:pit_new_click, wheel:pit_new_wheel }; }`)(world) as Wiring
}
// a fitted cockpit with no meshes: the points file's joints, each drive at its rest
function fitted(values: Record<string, number> = {}) {
  const rests: Record<string, number> = {}
  for (const c of Object.values(points.joints)) if (c.drive) rests[c.drive] = c.rest ?? rests[c.drive] ?? 0
  return { root: new THREE.Object3D(), points, posed: [], values: { ...rests, ...values }, rests, held: null as string | null, sense: {} as Record<string, number> }
}
// the ring a click finds on a control
const ring = (name: string) => ({ name, x: 0, y: 0, radius: 1, depth: 1, world: new THREE.Vector3() })
// clicks one control through its wire, d +1 the right button, -1 the left, 0 the middle
const click = (scope: Record<string, unknown>, name: string, d: number) => pit(scope).click(fitted(), ring(name), d)

// whether a face lies on a dial of the points file as cockpit.ts disc lays one: its pose, its size, on the cockpit's layer
function seated(face: Face, dial: string, root: THREE.Group): void {
  const at = cockpit.disc(points.cockpit.dials[dial])
  expect(face.mesh.name).toBe(`dial_${dial}`)
  expect(face.mesh.parent, dial).toBe(root)
  face.mesh.position.toArray().forEach((v, k) => expect(v, dial).toBeCloseTo(at.position.getComponent(k), 9))
  expect(face.mesh.quaternion.angleTo(at.quaternion), dial).toBeLessThan(1e-6)
  expect((face.mesh.geometry as THREE.CircleGeometry).parameters.radius, dial).toBe(points.cockpit.dials[dial].radius)
  expect(face.mesh.layers.mask, dial).toBe((1 << 1) | (1 << 2)) // the cockpit pass's, and the mirrors' (an opaque face)
  const glass = face.mesh.children.filter((c) => c.name === `dial_${dial}_cover`) as THREE.Mesh[]
  expect(glass.map((c) => [c.geometry === face.mesh.geometry, (c.material as THREE.Material).userData.glass, c.layers.mask]), dial).toEqual([[true, true, face.mesh.layers.mask]]) // under the cockpit's glass (model.ts cover)
}

describe('the standby attitude indicator', () => {
  it('draws pitch, bank and the slip ball from the gauges, and no ILS channel', () => {
    const drawn: unknown[][] = []
    new Function('drawn', `const D2R=Math.PI/180, buses={ essential:true }, fed=()=>true, sari_trim=0, SARI_CAGE=4*D2R, sari_caged=()=>false, sari_testing=()=>false;
      const asi_face=()=>{}, alt_face=()=>{}, vsi_face=()=>{}, adi_face=(f,...a)=>drawn.push(a);
      ${/\nfunction standby_draw\(faces,gz\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''} standby_draw({ asi:{tex:{}}, alt:{tex:{}}, vsi:{tex:{}}, adi:{tex:{}} }, { pitch:0.3, bank:-0.5, yaw:0.01, slip:0.2, glide:9, loc:9 });`)(drawn)
    expect(drawn).toEqual([[0.3, -0.5, 0.01, 0.2, false, false, 0]]) // pitch, bank, the turn needle, the ball, TEST, the OFF flag and the trim: nothing else
    expect(source).toMatch(/\nfunction adi_face\(f,pitch,bank,yaw=0,slip=0,test=false,off=false,trim=0\)\{/)
    expect(/\nfunction standby_draw\(faces,gz\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0]).not.toMatch(/approach_deviation|glide|\bloc\b/)
  })

  it('turns the cockpit\'s magnetic compass card with its own magnetic reading', () => {
    // NATOPS 2.12.9 and foldout FO-5 item 19: the standby magnetic compass's card is a joint of the cockpit, turned
    // a degree a degree of its reading about the vertical, flown every frame from the card's own swing.
    expect(points.joints.compass_card).toMatchObject({ drive: 'cockpit.compass', flown: true, motion: 'rotate', axis: [0, 1, -0], keys: [[0, 0], [360, 2 * Math.PI]] })
    const flown = /v\["cockpit\.compass"\]=g\.compass==null\?undefined:(\(\(g\.compass\/D2R\)%360\+360\)%360);/.exec(source)?.[1] ?? ''
    expect(flown).not.toBe('')
    const degrees = (radians: number) => new Function('g', `const D2R=Math.PI/180; return ${flown};`)({ compass: radians }) as number
    expect([degrees(0), degrees(-10 * DEGREE), degrees(370 * DEGREE), degrees(90 * DEGREE)].map((d) => +d.toFixed(9))).toEqual([0, 350, 10, 90]) // wrapped onto the card's 0 to 360
    expect(source).toMatch(/v\["cockpit\.compass"\]=g\.compass==null\?undefined:/) // and left where it is with no reading (pit_fly passes an undefined drive by)
    expect(source).toContain('heading, compass:compass_card(out,heading,t), yaw:yaw_state.rate,') // the gauge the card turns by is the card's swing, on the core's clock
  })

  it('draws the radar altimeter bug and red light at the index the aural fires on, with a BIT light', () => {
    // NATOPS 2.12.5.4: the index pointer sets the altitude the red light and the
    // voice come on at. The face once painted the bug and lit the lamp at a
    // fixed 250 ft while the aural fired at law_index (200 in the pattern, 40
    // for a cat shot).
    const draw = /\nfunction radalt_draw\(r, agl, index, silent, test\)\{[\s\S]*?r\.tex\.needsUpdate=true; \}\n/.exec(source)?.[0] ?? ''
    expect(draw).not.toBe('')
    expect(draw).toMatch(/dial\(RADALT_DIAL,index\)/)
    expect(draw).toMatch(/lamp=!off&&agl<index/)
    expect(draw).not.toMatch(/250/)
    expect(draw).toMatch(/the green BIT light/)
    expect(source).toMatch(/radalt_draw\(r, \(ownship\.pos\.y-\(surface>-1e8\?Math\.max\(surface,0\):0\)\)\*3\.28084, law_index, radalt_inhibited\(\), radalt_on&&sim_time-radalt_test<5\);/) // feet, like the dial, the index and the aural
    const { u, root, drawn } = faces()
    seated(u.radalt, 'radar_altitude', root)
    expect(drawn.radalt).toEqual([[u.radalt, 1e9, 200, true, false]]) // laid out of range, at the index the aural fires on
  })

  it('keeps the approach deviation for the HUD and the ADI page only', () => {
    const gauges = /function update_gauges\(out\)\{[\s\S]*?\n\township\.gauges=\{[\s\S]*?\n\t\t[^\n]*ground:[^\n]*\};/.exec(source)?.[0] ?? ''
    expect(gauges).not.toBe('')
    expect(gauges).not.toMatch(/approach_deviation\(\)/)
    expect(gauges).not.toMatch(/\bglide:|\bloc:/)
    expect(source).toMatch(/function ddi_adi\([\s\S]*?const dev=approach_deviation\(\);/)
    expect(source).toMatch(/if\(fpm\)\{ const dev=approach_deviation\(\);/)
  })
})

// The ALR-67 azimuth indicator (#28): the EW page's picture, drawn by one
// function at the DDI's geometry and at the disc's in the right vertical
// panel's housing, so the two cannot drift. The function runs against a
// recording context.
interface Emitter { bearing: number; at?: number; locked?: boolean; missile?: boolean; engaged?: boolean }
// receiver: the control indicator's switches (#9), as countermeasures.ts holds them; the set is on by default.
// size is the symbols' height; glance the flash clock, at which a threat engaging us is lit at 0 and dark at 0.5.
function ew_calls(cx: number, cy: number, R: number, contacts: Emitter[], receiver: Partial<countermeasures.Receiver> = {}, size = 18, glance = 0): { text: [string, number, number][]; arcs: [number, number, number][] } {
  const fn = /\nfunction ew_draw\(x,cx,cy,R,size\)\{[\s\S]*?\n\tx\.globalAlpha=1; \}\n/.exec(source)?.[0] ?? ''
  const symbol = /\nfunction rwr_symbol\(x,c,px,py,size\)\{[\s\S]*?\n\tx\.globalAlpha=1; \}\n/.exec(source)?.[0] ?? ''
  const flash = /\nfunction rwr_flash\(\)\{[^\n]*/.exec(source)?.[0] ?? ''
  if (!fn || !symbol || !flash) throw new Error('ew_draw, rwr_symbol or rwr_flash not found in engine.ts')
  const run = new Function('cx', 'cy', 'R', 'contacts', 'countermeasures', 'receiver', 'size', 'glance', 'live', `const D2R=Math.PI/180, RWR={contacts:contacts.map(c=>({ at:10, ...c })), time:10, live(c){ return live(c,this.time); }}, ownship={gauges:{heading:0}}, rwr_sign=(c)=>c.symbol||"18";
    const suite=countermeasures.fresh(true); Object.assign(suite.receiver,receiver);
    const text=[], arcs=[];
    const x=new Proxy({}, { get:(t,k)=>{ if(k==='fillText') return (s,px,py)=>text.push([s,px,py]); if(k==='arc') return (ax,ay,r)=>arcs.push([ax,ay,r]); return ()=>{}; }, set:()=>true });
    ${fn}
    ${symbol}
    ${flash}
    ew_draw(x,cx,cy,R,size); return { text, arcs };`)
  return run(cx, cy, R, contacts, countermeasures, receiver, size, glance, live) as { text: [string, number, number][]; arcs: [number, number, number][] }
}
const near = (a: number, b: number) => Math.abs(a - b) < 1e-6

describe('the ALR-67 azimuth indicator', () => {
  it('puts a search emitter on the right beam right of centre at the outer band, at both geometries', () => {
    for (const [cx, cy, R] of [[256, 266, 190], [80, 80, 68]]) {
      const { text } = ew_calls(cx, cy, R, [{ bearing: Math.PI / 2, at: 10 }])
      expect(text.length).toBe(1)
      expect(text[0][0]).toBe('18')
      expect(near(text[0][1], cx + 0.74 * R) && near(text[0][2], cy), `${cx},${cy},${R}`).toBe(true)
    }
  })

  // The rings are sized from the symbol (#241), so they circle it at every scale: sized from the
  // ring, the azimuth indicator's ring around its 11 px "18" was 9.3 px across, inside the digits.
  it('draws a lock on the inner band with one ring and a missile innermost with two, each ring sized to circle its symbol', () => {
    for (const [R, size] of [[190, 18], [68, 11]]) {
      const lock = ew_calls(80, 80, R, [{ bearing: 0, locked: true }], {}, size)
      expect(near(lock.text[0][1], 80) && near(lock.text[0][2], 80 - 0.34 * R)).toBe(true)
      expect(lock.arcs.slice(2)).toEqual([[80, 80 - 0.34 * R, 13 * size / 18]]) // after the two band rings
      expect(13 * size / 18).toBeGreaterThan(0.6 * size) // wider than the two-character "18", whose half is 0.6 of the size in monospace
      const missile = ew_calls(80, 80, R, [{ bearing: 0, missile: true }], {}, size)
      expect(missile.text[0][0]).toBe('M')
      expect(missile.arcs.slice(2).map((a) => a[2])).toEqual([13 * size / 18, 17 * size / 18])
    }
  })
  it('seats a missile innermost on the EW page, and on the azimuth indicator far enough out that its rings clear the ownship symbol', () => {
    const page = ew_calls(256, 266, 190, [{ bearing: 0, missile: true }])
    expect(near(page.text[0][2], 266 - 0.18 * 190)).toBe(true) // the page's band, as it always was
    const disc = ew_calls(80, 80, 68, [{ bearing: 0, missile: true }], {}, 11)
    const r = 80 - disc.text[0][2]
    expect(r).toBeGreaterThan(0.18 * 68)
    expect(r - 17 * 11 / 18).toBeGreaterThan(14 * 68 / 190) // the outer ring's near edge beyond the ownship symbol's nose
  })
  it('flashes a threat engaging us, symbol and rings together, and holds a lock or a search steady', () => {
    const engaged: Emitter[] = [{ bearing: 0, locked: true, engaged: true }, { bearing: 2, missile: true, engaged: true }, { bearing: 4, locked: true }, { bearing: 5, at: 10 }]
    const lit = ew_calls(80, 80, 68, engaged, {}, 11, 0), dark = ew_calls(80, 80, 68, engaged, {}, 11, 0.5)
    expect(lit.text).toHaveLength(4)
    expect(lit.arcs.slice(2)).toHaveLength(4) // the engaged lock's ring, the seeker's two, the steady lock's one
    expect(dark.text.map((t) => t[0])).toEqual(['18', '18']) // the steady lock and the search radar
    expect(dark.arcs.slice(2)).toHaveLength(1)
  })
  // A lock no longer heard (#248): the radar dropped it, or died. The symbol
  // stays up for the contact's age, but leaves the lock band and its ring, and
  // stops flashing, as the tones and the AI light stop.
  it('draws a lock no longer heard as a fading search mark on the outer band, unringed and steady', () => {
    const stale: Emitter[] = [{ bearing: 0, locked: true, engaged: true, at: 9 }, { bearing: Math.PI, missile: true, engaged: true, at: 8.5 }]
    for (const glance of [0, 0.5]) {
      const d = ew_calls(80, 80, 68, stale, {}, 11, glance)
      expect(d.text.map((t) => t[0])).toEqual(['M', '18']) // both drawn, lit or dark: nothing flashes
      expect(d.arcs.slice(2)).toEqual([]) // no ring on either
      expect(near(d.text[1][2], 80 - 0.74 * 68)).toBe(true) // the lock back on the outer band
    }
    const fresh = ew_calls(80, 80, 68, [{ bearing: 0, locked: true, at: 9.6 }], {}, 11)
    expect(near(fresh.text[0][2], 80 - 0.34 * 68)).toBe(true) // heard 0.4 s ago: still a lock
    expect(fresh.arcs.slice(2)).toHaveLength(1)
  })

  // The control indicator's switches (#9): POWER, DISPLAY's LIMIT and OFFSET.
  it('draws nothing with the set\'s POWER off', () => {
    expect(ew_calls(80, 80, 68, [{ bearing: 0, locked: true }], { power: false }).text).toEqual([])
    expect(ew_calls(80, 80, 68, [{ bearing: 0, locked: true }]).text).toHaveLength(1)
  })
  it('draws the six emitters of the highest priority with LIMIT, a missile and a lock before the search radars', () => {
    const many: Emitter[] = [...Array.from({ length: 7 }, (_, k) => ({ bearing: k * 0.5, at: k })), { bearing: 4, missile: true, at: 10 }, { bearing: 5, locked: true, at: 10 }]
    expect(ew_calls(80, 80, 68, many).text).toHaveLength(9)
    const limited = ew_calls(80, 80, 68, many, { limit: true })
    expect(limited.text).toHaveLength(6)
    expect(limited.text.filter((t) => t[0] === 'M')).toHaveLength(1)
    expect(limited.arcs.slice(2)).toHaveLength(3) // the lock's ring and the missile's two
  })
  it('moves two symbols on one ring apart with OFFSET, and leaves them on one another without', () => {
    const pair: Emitter[] = [{ bearing: Math.PI / 2 }, { bearing: Math.PI / 2 }]
    const on = ew_calls(80, 80, 68, pair).text, apart = ew_calls(80, 80, 68, pair, { offset: true }).text
    expect(near(on[0][2], on[1][2])).toBe(true)
    expect(Math.abs(apart[0][2] - apart[1][2])).toBeCloseTo(2 * 0.74 * 68 * Math.sin(countermeasures.APART / 2), 6) // twelve degrees between them, about the bearing they share
    const rings = ew_calls(80, 80, 68, [{ bearing: Math.PI / 2 }, { bearing: Math.PI / 2, locked: true }], { offset: true }).text
    expect(near(rings[0][2], rings[1][2])).toBe(true) // on different rings they do not overlap
  })

  it('is drawn through the shared function by the EW page and by the disc', () => {
    expect(source).toMatch(/function ddi_ew\(x\)\{ x\.fillText\("EW",256,36\); ew_draw\(x,256,266,190,18\); \}/)
    expect(source).toMatch(/ew_draw\(x,80,80,68,11\); w\.count=RWR\.contacts\.length; w\.tex\.needsUpdate=true;/)
  })

  it('seats the disc on the cockpit\'s azimuth indicator at the standby cluster\'s upper right (FO-5 item 26), self-lit on the ownship layer, refreshed with the radar altimeter', () => {
    const dials = points.cockpit.dials, centre = (n: string) => dials[n].centre
    expect(Math.abs(centre('azimuth')[1] - centre('standby_attitude')[1])).toBeLessThan(0.01) // the upper row, beside the attitude indicator
    expect(centre('azimuth')[2]).toBeGreaterThan(centre('standby_attitude')[2]) // right of it
    for (const n of ['standby_airspeed', 'standby_altimeter', 'standby_climb']) expect(centre('azimuth')[1], n).toBeGreaterThan(centre(n)[1] + 0.03) // above the lower row
    const { u, root, drawn } = faces()
    seated(u.rwr, 'azimuth', root)
    expect(u.rwr.mesh.material).toBeInstanceOf(THREE.MeshBasicMaterial) // its own light, not the instrument lighting
    expect([(u.rwr.mesh.material as THREE.MeshBasicMaterial).map, (u.rwr.mesh.material as THREE.MeshBasicMaterial).toneMapped, u.rwr.canvas.width, u.rwr.last, u.rwr.count]).toEqual([u.rwr.tex, false, 160, 0, 0])
    expect(drawn.rwr).toEqual([[u.rwr]])
    expect(source).toMatch(/if\(w\)\{ const now=performance\.now\(\); if\(now-w\.last>\(RWR\.engaging\(\)\?80:250\)\)\{ w\.last=now; rwr_draw\(w\); \} \}/) // and faster while a symbol flashes, which a 250 ms refresh would beat against
  })
})

// Radar silence inhibits the radar altimeter (NATOPS 2.12.5, the EMCON
// inhibit; #29): the face shows OFF with the light out, the HUD falls from
// radar altitude to baro with the flashing B (2.12.5.4.7), and the primary
// low-altitude warning, the set's own (2.12.5.1), stays quiet.
function radalt_face(agl: number, index: number, silent: boolean): { off: boolean; lamp: boolean } {
  const draw = /\nfunction radalt_draw\(r, agl, index, silent, test\)\{[\s\S]*?r\.tex\.needsUpdate=true; \}\n/.exec(source)?.[0] ?? ''
  if (!draw) throw new Error('radalt_draw not found in engine.ts')
  const run = new Function('agl', 'index', 'silent', `const D2R=Math.PI/180, RADALT_DIAL=[], dial=()=>0;
    const x=new Proxy({}, { get:()=>()=>{}, set:()=>true }); const r={ canvas:{ getContext:()=>x }, tex:{}, scale:1 };
    ${lift('face_context')} ${draw} radalt_draw(r,agl,index,silent,false); return { off:!!r.off, lamp:!!r.lamp };`)
  return run(agl, index, silent) as { off: boolean; lamp: boolean }
}
function hud_altitude(feet: number, rdr: boolean, silent: boolean): { alt: number; radar: boolean; flashB: boolean } {
  const reading = /\nfunction altitude_reading\(\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''
  if (!reading) throw new Error('altitude_reading not found in engine.ts')
  const run = new Function('feet', 'rdr', 'silent', `const ownship={pos:{x:0,y:feet/3.28084,z:0}}, baro_error=()=>0, ground_height=()=>0, alt_radar=rdr, RADAR={sil:silent}, radalt_inhibited=()=>RADAR.sil;
    ${reading} const r=altitude_reading(); return { alt:Math.round(r.feet), radar:r.radar, flashB:r.fallback };`)
  return run(feet, rdr, silent) as { alt: number; radar: boolean; flashB: boolean }
}
// The primary radar low-altitude warning (NATOPS 2.12.5.1), lifted from the
// low-altitude block and stepped frame by frame: each frame gives the gear
// (1 up), the radar altitude, the index, radar silence and whether the UFC
// disabled the warning before it, and returns whether the whoop sounded.
// The GPWS lines that open the same block run too: escape is the GPWS recovery
// model's verdict, bank + is right wing down, knots the calibrated airspeed and
// wheels the seconds since weight off wheels.
interface Frame { gear?: number; agl: number; index?: number; silent?: boolean; disable?: boolean; escape?: boolean; bank?: number; knots?: number; wheels?: number }
interface Heard { whoop: boolean; gpws: boolean; call: string }
const lowblock = /\n\t\t\tlaw_active=closure&&flying[^\n]*\n[\s\S]*?law_calls\+\+; \}[^\n]*\n/.exec(source)?.[0] ?? ''
function warned(frames: Frame[], computer = true): Heard[] {
  if (!lowblock) throw new Error('low-altitude warnings not found in engine.ts')
  const run = new Function('frames', 'computer', `const D2R=Math.PI/180, flying=true, sim_time=100, RADAR={ sil:false }, mc=()=>({ one:computer, two:true }), radalt_inhibited=()=>RADAR.sil, ownship={ gear:1, cas:0, right:{ y:0 }, up:{ y:1 } }, gpws={ wheels:-Infinity, call:"" };
    let closure=false, law_active=false, law_primary=false, law_disabled=false, law_index=200, law_calls=0, sounded=false; const audio_law=()=>{ sounded=true; };
    return frames.map((f)=>{ ownship.gear=f.gear??1; RADAR.sil=!!f.silent; law_index=f.index??200; const agl=f.agl; sounded=false; closure=!!f.escape;
      const r=(f.bank??0)*D2R; ownship.right.y=-Math.sin(r); ownship.up.y=Math.cos(r); ownship.cas=(f.knots??300)/1.94384; gpws.wheels=f.wheels===undefined?-Infinity:sim_time-f.wheels;
      if(f.disable) law_disabled=law_disabled||law_primary;
      ${lowblock} return { whoop:sounded, gpws:law_active, call:gpws.call }; });`)
  return run(frames, computer) as Heard[]
}
function primary(frames: Frame[]): boolean[] {
  return warned(frames).map((h) => h.whoop)
}

describe('the radar altimeter under EMCON', () => {
  it('shows OFF with the red light out while silent, and reads again once the set is back', () => {
    expect(radalt_face(100, 200, false)).toEqual({ off: false, lamp: true })
    expect(radalt_face(100, 200, true)).toEqual({ off: true, lamp: false })
    expect(radalt_face(6000, 200, false)).toEqual({ off: true, lamp: false })
  })

  it('drops the HUD from radar altitude to baro with the flashing B while silent', () => {
    expect(hud_altitude(1000, true, false)).toEqual({ alt: 1000, radar: true, flashB: false })
    expect(hud_altitude(1000, true, true)).toEqual({ alt: 1000, radar: false, flashB: true })
    expect(hud_altitude(1000, false, true)).toEqual({ alt: 1000, radar: false, flashB: false })
    expect(hud_altitude(6000, true, false)).toEqual({ alt: 6000, radar: false, flashB: true }) // above the set's 5,000 ft
    expect(source).toMatch(/\n\tconst reading=altitude_reading\(\), alt=reading\.feet, radar=reading\.radar, flashB=reading\.fallback;/) // the HUD reads it, as the EADI does
  })

  it('withholds the primary low-altitude warning while silent', () => {
    expect(primary([{ agl: 100 }])).toEqual([true])
    expect(primary([{ agl: 100, silent: true }])).toEqual([false])
  })
})

describe('the warnings mission computer 1 runs', () => {
  it('does not sound the low altitude warning, nor the GPWS, with MC1 off (2.12.5.1, 2.17.5.1)', () => {
    expect(warned([{ agl: 150 }])[0].whoop).toBe(true); expect(warned([{ agl: 150 }], false)[0].whoop).toBe(false)
    const escape = { agl: 150, escape: true, gear: 0 }
    expect(warned([escape])[0]).toMatchObject({ gpws: true, call: 'PULL UP' }); expect(warned([escape], false)[0]).toMatchObject({ gpws: false, call: '' })
  })
})

describe('the primary radar low-altitude warning (NATOPS 2.12.5.1)', () => {
  it('sounds with the gear up and locked below the index, and keeps sounding', () => {
    expect(primary([{ agl: 150 }, { agl: 150 }, { agl: 120 }])).toEqual([true, true, true])
    expect(primary([{ agl: 250 }])).toEqual([false])
  })

  it('is silent with the gear down or travelling, at any height below the index', () => {
    expect(primary([{ gear: 0, agl: 150 }, { gear: 0, agl: 20 }])).toEqual([false, false])
    expect(primary([{ gear: 0.5, agl: 150 }])).toEqual([false])
  })

  it('stays quiet once disabled until it is reset by a climb above the index', () => {
    expect(primary([{ agl: 150 }, { agl: 150, disable: true }, { agl: 120 }, { agl: 250 }, { agl: 150 }])).toEqual([true, false, false, false, true])
  })

  it('resets when the index is turned below the present altitude', () => {
    expect(primary([{ agl: 150 }, { agl: 150, disable: true }, { agl: 150, index: 100 }, { agl: 150, index: 200 }])).toEqual([true, false, false, true])
  })

})

// The standby altimeter's barometric setting (NATOPS 2.12.4) and the HUD
// baro-set readout (2.13.4.8.11 item 4): the four window drums read the
// setting, and the HUD shows it below the altitude for 5 s after a change
// and flashing for 5 s on a descent through 10,000 ft below 300 knots. The
// latches are stepped with the jet (baro_update), the readout drawn by
// hud_cluster, so a descent flown with no HUD on screen is still caught.
interface Moment { feet: number; knots: number; t: number; set?: number; drawn?: boolean }
const baroupdate = /\nfunction baro_update\(\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''
function baroset(moments: Moment[]): (string | null)[] {
  const block = /\n\tif\(!limited&&keep\("BARO PRES",3\)\)\{\n\t\tif\(glance-baro_shown<5[\s\S]*?fixed-format like the real instrument\n/.exec(source)?.[0] ?? ''
  if (!block || !baroupdate) throw new Error('baro-set block or baro_update not found in engine.ts')
  const run = new Function('moments', `let baro_set=2992, baro_last=2992, baro_shown=-1e9, baro_flash=false, baro_armed=false, glance=0;
    const GR='#0f0', lx=0, wly=0, rej=0, limited=false, keep=(symbol,level)=>rej<level, ownship={ cas:0, speed:0, pos:{ y:0 } }, baro_error=()=>0;
    ${baroupdate}
    return moments.map((m)=>{ let drawn=null; const hctx={ fillText:(s)=>{ drawn=s; }, font:'', textAlign:'', fillStyle:'' };
      glance=m.t; ownship.pos.y=m.feet/3.28084; ownship.cas=m.knots/1.944; if(m.set!==undefined) baro_set=m.set;
      baro_update(); if(m.drawn!==false){ ${block} } return drawn; });`)
  return run(moments) as (string | null)[]
}

describe('the standby altimeter baro setting', () => {
  it('draws the setting in the altimeter\'s window from the gauge it publishes, 29.92 before any', () => {
    const run = (gz: Record<string, number>) => new Function('gz', `const D2R=Math.PI/180, buses={ essential:true }, fed=()=>true, sari_trim=0, SARI_CAGE=4*D2R, sari_caged=()=>false, sari_testing=()=>false, drawn=[];
      const asi_face=()=>{}, alt_face=(f,...a)=>drawn.push(a), vsi_face=()=>{}, adi_face=()=>{};
      ${/\nfunction standby_draw\(faces,gz\)\{[\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''} standby_draw({ asi:{tex:{}}, alt:{tex:{}}, vsi:{tex:{}}, adi:{tex:{}} }, gz); return drawn;`)(gz) as unknown[][]
    expect(run({ altitude: 1500, baro: 3010 })).toEqual([[1500, 3010]])
    expect(run({})).toEqual([[0, 2992]]) // the faces' first drawing, before the gauges run
    expect(face('alt_face', 0, 3010).text).toContain('3010') // the drums read hundredths of inHg with no point (FO-5 item 28)
    expect(source).toMatch(/\n\t\tbaro:baro_set,/)
    expect(source).toMatch(/\nlet baro_set=2992;/) // set with its knob; the change display shows it
  })

  it('flashes the setting for 5 s on a descent through 10,000 ft below 300 knots, armed from above', () => {
    const on = 100.1, off = 100.6 // (t*3)%2: 0.3 lit, 1.8 dark
    expect(baroset([{ feet: 5000, knots: 250, t: 0.1 }])).toEqual([null]) // a spawn below the level never arms
    expect(baroset([{ feet: 12000, knots: 250, t: 50 }, { feet: 9900, knots: 250, t: on }, { feet: 9800, knots: 250, t: off }, { feet: 9700, knots: 250, t: 104.9 }, { feet: 9600, knots: 250, t: 105.5 }]))
      .toEqual([null, '29.92', null, '29.92', null])
    expect(baroset([{ feet: 12000, knots: 320, t: 50 }, { feet: 9900, knots: 320, t: on }])).toEqual([null, null]) // fast through the level: no reminder
    expect(baroset([{ feet: 12000, knots: 250, t: 50 }, { feet: 9900, knots: 250, t: on }, { feet: 12000, knots: 250, t: 120 }, { feet: 9900, knots: 250, t: 200.1 }]))
      .toEqual([null, '29.92', null, '29.92']) // re-armed by the climb back above
  })

  it('catches the descent with no HUD drawn, and shows the reminder once one is', () => {
    // A descent through the level in the chase view, the HUD back on screen a second later
    expect(baroset([{ feet: 12000, knots: 250, t: 50, drawn: false }, { feet: 9900, knots: 250, t: 100.1, drawn: false }, { feet: 9800, knots: 250, t: 100.8 }]))
      .toEqual([null, null, '29.92'])
  })

  it('is latched by baro_update, stepped with the jet, and only drawn by hud_cluster', () => {
    const cluster = /\nfunction hud_cluster\([\s\S]*?\n(?=\S)/.exec(source)?.[0] ?? ''
    expect(cluster).not.toBe('')
    for (const latch of ['baro_armed=', 'baro_shown=', 'baro_flash=', 'baro_last=']) expect(cluster).not.toContain(latch)
    expect(source).toMatch(/\n\t\tcautions_update\(dt\);[^\n]*\n\t\ttones_update\(\); baro_update\(\);/)
  })

  it('shows a changed setting steadily for 5 s', () => {
    expect(baroset([{ feet: 5000, knots: 250, t: 0.1 }, { feet: 5000, knots: 250, t: 200, set: 3010 }, { feet: 5000, knots: 250, t: 200.6 }, { feet: 5000, knots: 250, t: 205.1 }]))
      .toEqual([null, '30.10', '30.10', null])
  })
})

// The standby flight instrument faces (#32): the model hides its mechanical
// airspeed, altimeter, VSI and attitude parts behind opaque discs on the
// cockpit tub, so canvas faces drawn from the gauges sit proud of the discs.
// Each draw runs against a recording context.
function lift(name: string): string {
  const start = source.indexOf(`function ${name}(`)
  if (start < 0) throw new Error(`${name} not found in engine.ts`)
  const rest = source.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}
interface Drawn { text: string[]; rotate: number[]; translate: [number, number][]; rects: [number, number, number, number][]; arcs: [number, number, number][]; points: [number, number][]; strokes: number }
function face(name: string, ...args: number[]): Drawn {
  const consts = /\nconst ASI_DIAL=[^\n]*\nconst VSI_DIAL=[^\n]*\n/.exec(source)?.[0] ?? ''
  const sizes = /\nconst STANDBY_C=[^\n]*\nconst ADI_PIXELS=[^\n]*\n/.exec(source)?.[0] ?? ''
  if (!consts || !sizes) throw new Error('standby constants not found in engine.ts')
  const run = new Function('args', `const D2R=Math.PI/180, THREE={MathUtils:{clamp:(v,lo,hi)=>Math.min(hi,Math.max(lo,v))}}; ${consts} ${sizes}
    ${lift('dial')} ${lift('face_context')} ${lift('face_start')} ${lift('face_needle')} ${lift('face_tick')} ${lift('face_label')} ${lift(name)}
    const text=[], rotate=[], translate=[], rects=[], arcs=[], points=[]; let strokes=0;
    const x=new Proxy({}, { get:(t,k)=>{ if(k==='stroke') return ()=>{ strokes++; }; if(k==='fillText') return (s)=>text.push(String(s)); if(k==='rotate') return (a)=>rotate.push(a); if(k==='translate') return (dx,dy)=>translate.push([dx,dy]); if(k==='fillRect') return (a,b,c,d)=>rects.push([a,b,c,d]); if(k==='arc') return (a,b,r)=>arcs.push([a,b,r]); if(k==='moveTo'||k==='lineTo') return (a,b)=>points.push([a,b]); return ()=>{}; }, set:()=>true });
    ${name}({ canvas:{ getContext:()=>x }, scale:1 }, ...args); return { text, rotate, translate, rects, arcs, points, strokes };`)
  return run(args) as Drawn
}
const has = (list: number[], v: number) => list.some((a) => Math.abs(a - v) < 1e-6)
// The bank gauge every attitude display reads, lifted from the gauges block and
// evaluated for a jet facing +x rolled right: the right wing (+z) dips.
function bank_right(degrees: number): number {
  const expression = /\n\township\.gauges=\{[\s\S]*?\n\t\tbank:(.*?),(?:\s*\/\/[^\n]*)?\n/.exec(source)?.[1] ?? ''
  if (!expression) throw new Error('the bank gauge not found in engine.ts')
  const r = degrees * Math.PI / 180
  const ownship = { right: { x: 0, y: -Math.sin(r), z: Math.cos(r) }, up: { x: 0, y: Math.cos(r), z: Math.sin(r) } }
  return new Function('ownship', `return ${expression}`)(ownship) as number
}

describe('the standby instrument faces', () => {
  it('turn the airspeed needle to the dial angle the rig uses, over that dial\'s labels', () => {
    const angle = 242 * Math.PI / 180 // ASI_DIAL: 300 knots
    const d = face('asi_face', angle)
    expect(has(d.rotate, angle)).toBe(true)
    // FO-5 item 27: hundreds of knots, .6 to 8, and KNOTS X 100 about the hub
    for (const label of ['.6', '1', '1.5', '2', '3', '8', 'KNOTS', 'X 100']) expect(d.text).toContain(label)
    for (const label of ['100', '300', '800']) expect(d.text).not.toContain(label)
  })

  it('turn the altimeter pointer once per 1,000 ft and show the thousands and the baro setting', () => {
    const d = face('alt_face', 1500, 2992)
    expect(has(d.rotate, Math.PI)).toBe(true)
    expect(d.text).toContain('01')
    expect(d.text).toContain('2992') // the drums read hundredths of inHg with no point (FO-5 item 28)
    expect(d.text).not.toContain('29.92')
  })

  // NATOPS 2.12.4 and FO-5 item 28: 20 graduations, 50 ft each, labelled 0 to 9,
  // and the setting window centred below the hub under ALT and IN HG.
  it('graduate the altimeter in 50 ft steps and centre the window under ALT and IN HG', () => {
    const d = face('alt_face', 0, 3001)
    expect(d.strokes).toBe(22) // the twenty graduations and the counter window's double bar
    for (const n of ['0', '1', '5', '9']) expect(d.text).toContain(n)
    expect(d.text).toEqual(expect.arrayContaining(['ALT', 'IN HG', '3001']))
    expect(d.rects).toContainEqual([128 - 32, 128 + 48, 64, 22]) // the window, centred on the hub's vertical
  })

  it('read the thousands in a counter window across the upper dial, 9 to 2 o\'clock, beside a fixed 00, as FO-5 item 28 draws it (#124)', () => {
    const R = 118, window = [128 - 0.64 * R, 128 - 0.47 * R, 1.01 * R, 0.26 * R]
    const near = (a: number[], b: number[]) => a.every((v, i) => Math.abs(v - b[i]) < 1e-9)
    expect(face('alt_face', 23450, 2992).rects.some((r) => near(r, window))).toBe(true)
    expect(face('alt_face', 23450, 2992).text.filter((t) => t === '23' || t === '00')).toEqual(['23', '00'])
    expect(face('alt_face', 800, 2992).text.filter((t) => t === '00')).toEqual(['00', '00']) // below 1,000 ft the drums read 00
    expect(face('alt_face', 800, 2992).rects.some((r) => near(r, [128 - 58, 128 - 14, 52, 28]))).toBe(false) // the old two-digit box left of the hub is gone
  })

  it('put the rate of climb needle at nine o\'clock plus the dial angle', () => {
    const angle = 60 * Math.PI / 180 // VSI_DIAL: 1,000 ft/min
    const d = face('vsi_face', angle)
    expect(has(d.rotate, -Math.PI / 2 + angle)).toBe(true)
    for (const label of ['0', '1', '6']) expect(d.text).toContain(label)
  })

  // FO-5 item 29, measured at 600 dpi from the dial's fitted centre, the climb and
  // dive sides averaged: 2,000 ft/min at twelve o'clock, 6,000 short of three.
  it('put the climb scale where FO-5 draws it', () => {
    const consts = /\nconst ASI_DIAL=[^\n]*\nconst VSI_DIAL=[^\n]*\n/.exec(source)?.[0] ?? ''
    const degrees = (fpm: number) => new Function('fpm', `const D2R=Math.PI/180; ${consts} ${lift('dial')} return dial(VSI_DIAL,fpm)/D2R;`)(fpm) as number
    expect(degrees(500)).toBeCloseTo(35.5, 1)
    expect(degrees(1000)).toBeCloseTo(60, 1)
    expect(degrees(2000)).toBeCloseTo(94, 1)
    expect(degrees(-4000)).toBeCloseTo(-140.5, 1)
    expect(degrees(6000)).toBeCloseTo(171, 1)
  })

  it('tick the climb scale every 100 ft/min to 1,000 and every 500 beyond, lettered as FO-5 is', () => {
    const d = face('vsi_face', 0)
    expect(d.strokes).toBe(41) // 20 each side and the zero
    expect(d.text).toEqual(expect.arrayContaining(['UP', 'DOWN', '1000 FT PER MN']))
    expect(d.text.filter((s) => s === '6')).toHaveLength(1) // one 6, at three o'clock between the climb and dive ticks
  })

  it('roll the ball against the bank and slide it with the pitch, as the ADI page does', () => {
    const bank = 30 * Math.PI / 180, pitch = 10 * Math.PI / 180
    const d = face('adi_face', pitch, bank)
    expect(d.rotate[0]).toBeCloseTo(-bank, 9) // the ball's roll comes first; the bank pointer's rotate follows
    const px = 118 * 0.22 // 10° of pitch
    expect(d.translate.some(([dx, dy]) => dx === 0 && Math.abs(dy - px) < 1e-6)).toBe(true)
  })

  it('roll the ball anticlockwise in a right bank, the sky pointer with it', () => {
    const d = face('adi_face', 0, bank_right(30))
    expect(d.rotate[0]).toBeCloseTo(-30 * Math.PI / 180, 9) // the canvas y axis runs down, so a negative turn is anticlockwise
    expect(d.rotate[1]).toBeCloseTo(-30 * Math.PI / 180, 9)
  })

  // NATOPS 2.12.2: pitch display is limited by mechanical stops at about 90° climb
  // and 80° dive; a needle and ball are at the bottom, one needle width a turn of
  // 90° a minute. C=128 and R=118, so the mask ring under the window (0.8 R) holds
  // them: the needle 4 px wide below the window, the ball's tube at C+R-7.
  it('stop the ball\'s pitch at about 90° climb and 80° dive', () => {
    const pitched = (degrees: number) => face('adi_face', degrees * Math.PI / 180, 0).translate.find(([dx]) => dx === 0 && true)?.[1]
    const px = 118 * 0.22 / 10
    expect(pitched(-89)).toBeCloseTo(-80 * px, 6)
    expect(pitched(-60)).toBeCloseTo(-60 * px, 6)
    expect(pitched(89)).toBeCloseTo(89 * px, 6)
  })

  it('deflect the turn needle one needle width for 90° a minute, to the side of the turn', () => {
    const needle = (rate: number) => face('adi_face', 0, 0, rate * Math.PI / 180, 0).rects.find(([, y, w, h]) => w === 4 && h === 8 && y > 128)?.[0]
    expect(needle(0)).toBe(128 - 2)
    expect(needle(1.5)).toBeCloseTo(128 + 4 - 2, 6)    // one needle width right for a turn right at 90° a minute
    expect(needle(-3)).toBeCloseTo(128 - 8 - 2, 6)
    expect(needle(30)).toBeCloseTo(128 + 24 - 2, 6)    // pegged
  })

  it('show the OFF flag with its ac power and its inverter\'s essential bus both gone, and not otherwise (2.12.2, #116)', () => {
    expect(face('adi_face', 0, 0, 0, 0, 0, 1).text).toContain('OFF')
    expect(face('adi_face', 0, 0, 0, 0, 0, 0).text).not.toContain('OFF')
    expect(face('adi_face', 0, 0, 0, 0, 1, 0).text).not.toContain('OFF') // the TEST switch is no flag
  })

  it('slide the ball along its tube with the slip, to the velocity vector\'s side', () => {
    const ball = (slip: number) => face('adi_face', 0, 0, 0, slip).arcs.find(([, y, r]) => r === 5 && y === 128 + 118 - 7)?.[0]
    expect(ball(0)).toBe(128)
    expect(ball(0.5)).toBe(128 + 12)
    expect(ball(-2)).toBe(128 - 24)
  })

  // NATOPS 25.2.4.2: the vertical and horizontal pointers stay stowed, the vertical one behind the pointer
  // shield, until the TEST switch is pressed, which centres both on the miniature airplane and deflects the turn
  // needle two needle widths. A click on the face presses it for two seconds.
  it('centre both pointers and deflect the turn needle two widths under TEST, and stow them otherwise', () => {
    const needle = (d: Drawn) => d.rects.find(([, y, w, h]) => w === 4 && h === 8 && y > 128)?.[0]
    const rest = face('adi_face', 0, 0, 3 * Math.PI / 180, 0), test = face('adi_face', 0, 0, 3 * Math.PI / 180, 0, 1)
    expect(needle(test)).toBeCloseTo(128 + 8 - 2, 6) // two widths whatever the turn
    expect(needle(rest)).toBeCloseTo(128 + 8 - 2, 6) // ...which a 3°/s turn also gives, so check the pointers too
    expect(test.strokes - rest.strokes).toBe(2) // the pointer pair, black under yellow
    expect(needle(face('adi_face', 0, 0, 0, 0, 1))).toBeCloseTo(128 + 8 - 2, 6)
    expect(needle(face('adi_face', 0, 0, 0, 0))).toBe(128 - 2)
    expect(lift('adi_face')).toMatch(/x\.moveTo\(C,C-W\+6\); x\.lineTo\(C,C\+W-6\); x\.moveTo\(C-W\+6,A\); x\.lineTo\(C\+W-6,A\);/) // vertical through the centre, horizontal through the miniature airplane
  })

  // NATOPS 25.2.4.2 item 2: the miniature airplane trims +5° to -10° of pitch, and TEST centres the
  // horizontal pointer on it wherever it sits.
  it('raise the miniature airplane by the trim in degrees of the ball\'s pitch, the TEST pointer with it', () => {
    const pixels = 118 * 0.22 / 10 // ADI_PIXELS
    const airplane = (d: Drawn) => d.points.find(([x]) => x === 128 - 48)?.[1] // its left wing tip
    const pointer = (d: Drawn) => d.points.find(([x]) => Math.abs(x - (128 - 118 * 0.8 + 6)) < 1e-9)?.[1]
    expect(airplane(face('adi_face', 0, 0))).toBe(128)
    expect(airplane(face('adi_face', 0, 0, 0, 0, 0, 0, 5))).toBeCloseTo(128 - 5 * pixels, 9)
    expect(airplane(face('adi_face', 0, 0, 0, 0, 0, 0, -10))).toBeCloseTo(128 + 10 * pixels, 9)
    expect(pointer(face('adi_face', 0, 0, 0, 0, 1, 0, 5))).toBeCloseTo(128 - 5 * pixels, 9)
    expect(pointer(face('adi_face', 0, 0, 0, 0, 1, 0, 0))).toBe(128)
  })

  // NATOPS 2.12.2 and 25.2.4.2 items 1 and 3: pulled, the knob cages the gyro to the case, 4° nose up and
  // wings level whatever the jet's attitude, with the OFF flag in view.
  it('read the case\'s 4° nose up and wings level with the OFF flag while caged, the jet and the trim otherwise', () => {
    const draw = (caged: boolean, essential = true, trim = 0) => new Function('caged', 'essential', 'trim', `const D2R=Math.PI/180, drawn=[], buses={ essential }, fed=()=>true;
      ${/\nconst SARI_TRIM=[^\n]*\n/.exec(source)?.[0] ?? ''} let sari_trim=trim; const sari_caged=()=>caged, sari_testing=()=>false;
      const asi_face=()=>{}, alt_face=()=>{}, vsi_face=()=>{}, adi_face=(f,...a)=>drawn.push(a);
      ${lift('standby_draw')} standby_draw({ asi:{tex:{}}, alt:{tex:{}}, vsi:{tex:{}}, adi:{tex:{}} }, { pitch:0.3, bank:-0.5, yaw:0.01, slip:0.2 }); return drawn[0];`)(caged, essential, trim) as unknown[]
    expect(draw(false)).toEqual([0.3, -0.5, 0.01, 0.2, false, false, 0])
    expect(draw(true)).toEqual([4 * Math.PI / 180, 0, 0.01, 0.2, false, true, 0]) // the turn needle and the ball are not the gyro's
    expect(draw(false, false)[5]).toBe(true) // its power gone
    expect(draw(false, true, -3)[6]).toBe(-3)
  })

  it('hold the TEST switch two seconds from a click on it, and the cage knob two from a middle click, both clear at a spawn', () => {
    const fn = /\nfunction sari_testing\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(fn).not.toBe('')
    const testing = (now: number, clicked: number) => new Function('now', 'clicked', `const glance=now, sari_clicked=clicked; ${fn} return sari_testing();`)(now, clicked) as boolean
    expect([testing(10, 9), testing(10, 8.01), testing(10, 8), testing(10, -Infinity)]).toEqual([true, true, false, false])
    const cage = /\nfunction sari_caged\(\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(cage).not.toBe('')
    const caged = (now: number, pulled: number) => new Function('now', 'pulled', `const glance=now, sari_pulled=pulled; ${cage} return sari_caged();`)(now, pulled) as boolean
    expect([caged(10, 9), caged(10, 8.01), caged(10, 8), caged(10, -Infinity)]).toEqual([true, true, false, false])
    expect(source).toMatch(/\n\tlights_clicked=-Infinity; sari_clicked=-Infinity; sari_pulled=-Infinity; sari_trim=0;/)
  })

  it('letter the ball CLIMB on its white half and DIVE on its black half, as FO-5 item 25 draws it', () => {
    const d = face('adi_face', 0, 0)
    expect(d.text).toContain('CLIMB')
    expect(d.text).toContain('DIVE')
    const draw = lift('adi_face')
    expect(draw).toMatch(/white="#dcdcd4", black="#141514"/)
    expect(draw).not.toMatch(/#3a6ea8|#7a5230/) // no blue sky or brown earth
  })

  it('are laid on the cockpit\'s dials, a hair toward the pilot, lit as its gauges and refreshed from the gauges', () => {
    const { u, root, drawn } = faces(), standby = u.standby as unknown as Record<string, Face>
    for (const [k, dial] of [['asi', 'standby_airspeed'], ['alt', 'standby_altimeter'], ['vsi', 'standby_climb'], ['adi', 'standby_attitude']]) {
      seated(standby[k], dial, root)
      expect([(standby[k].mesh.material as THREE.MeshStandardMaterial).name, (standby[k].mesh.material as THREE.MeshStandardMaterial).map, standby[k].canvas.width], k).toEqual(['gauge', standby[k].tex, 256]) // lit like the cockpit's own gauges
    }
    expect(drawn.standby).toEqual([[standby, {}]]) // drawn as they are laid
    expect(source).toMatch(/if\(now-\(sb\.last\|\|0\)>100\)\{ sb\.last=now; standby_draw\(sb,ownship\.gauges\|\|\{\}\); \}/)
  })
})

// The secondary radar and barometric low-altitude warnings (NATOPS 2.12.5.2,
// 2.12.5.3): one ALTITUDE, ALTITUDE as the jet descends through the altitude
// set for each, 0 disabling it. The loop is lifted from the low-altitude block
// and stepped frame by frame; each frame returns whether the call was made.
interface Pass { radar?: number; baro: number; silent?: boolean; flying?: boolean }
function called(frames: Pass[], set: { radar: number; baro: number }): boolean[] {
  const block = /\n\t\t\t\{ const readings=[\s\S]*?altitude_called=sim_time; \} \} \}/.exec(source)?.[0] ?? ''
  if (!block) throw new Error('secondary low-altitude warnings not found in engine.ts')
  const run = new Function('frames', 'set', `const RADAR={ sil:false }, radalt_inhibited=()=>RADAR.sil, ownship={ pos:{ y:0 } }, altitude_set=set, altitude_armed={ radar:false, baro:false }, baro_error=()=>0;
    let altitude_called=-Infinity, sim_time=0, flying=true, agl=0;
    return frames.map((f)=>{ sim_time++; RADAR.sil=!!f.silent; flying=f.flying??true; agl=f.radar??9999; ownship.pos.y=f.baro/3.28084;
      ${block} return altitude_called===sim_time; });`)
  return run(frames, set) as boolean[]
}

describe('the secondary and barometric low-altitude warnings', () => {
  const power = { radar: 0, baro: 5000 } // power-up with weight on wheels (2.12.5.2, 2.12.5.3)

  it('call once descending through the barometric altitude, and again only after climbing back above it', () => {
    expect(called([{ baro: 5500 }, { baro: 5100 }, { baro: 4990 }, { baro: 4800 }, { baro: 4600 }], power)).toEqual([false, false, true, false, false])
    expect(called([{ baro: 5500 }, { baro: 4990 }, { baro: 5200 }, { baro: 4900 }], power)).toEqual([false, true, false, true])
  })

  it('stay quiet for a jet levelled at the setting', () => {
    expect(called([{ baro: 5000 }, { baro: 4999 }, { baro: 5020 }, { baro: 4998 }], power)).toEqual([false, false, false, false])
  })

  it('leave the radar warning off at its power-up 0, and call it once set', () => {
    expect(called([{ radar: 700, baro: 9000 }, { radar: 450, baro: 9000 }], power)).toEqual([false, false])
    expect(called([{ radar: 700, baro: 9000 }, { radar: 450, baro: 9000 }], { radar: 500, baro: 0 })).toEqual([false, true])
  })

  it('make no radar call while radar silence inhibits the set, and none on the ground', () => {
    expect(called([{ radar: 700, baro: 9000, silent: true }, { radar: 450, baro: 9000, silent: true }], { radar: 500, baro: 0 })).toEqual([false, false])
    expect(called([{ baro: 5500, flying: false }, { baro: 4900, flying: false }], power)).toEqual([false, false])
  })

  it('power up each spawn as the ground power-up leaves them, and speak through the voice queue', () => {
    expect(source).toMatch(/altitude_set\.radar=0; altitude_set\.baro=[^;]+; altitude_armed\.radar=altitude_armed\.baro=false; altitude_called=-Infinity;/)
    expect(source).toMatch(/if\(sim_time-altitude_called<1\) active\.add\("ALTITUDE"\);/)
  })

  // The barometric setting each start leaves: NATOPS's 5,000 ft on the deck and the runway and through
  // the recoveries, and off for the free flight air start, which begins at 5,000 ft (the first ripple
  // armed it and the next called), and for the joust.
  it('leave the barometric warning off for the free flight air start and the joust, and at 5,000 ft for the rest', () => {
    const m = /altitude_set\.radar=0; altitude_set\.baro=([^;]+);/.exec(source)
    expect(m, 'the reset of the warnings').not.toBeNull()
    const baro = (st: string) => new Function('st', `return ${m![1]};`)(st) as number
    for (const st of ['carrier', 'runway', 'case1', 'case2', 'case3']) expect(baro(st), st).toBe(5000)
    for (const st of ['air', 'joust']) expect(baro(st), st).toBe(0)
    expect(source).toMatch(/const block=opens\(ownship\.aircraft,1524,220\);\s*ownship\.pos\.set\(rwy\.x\+Math\.sin\(b\)\*15000, block\.altitude, /)   // the air start's 5,000 ft, which a 5,000 ft warning sat on
    expect(called([{ baro: 5000 }, { baro: 5100 }, { baro: 4990 }], { radar: 0, baro: baro('air') })).toEqual([false, false, false])   // the dip that called no longer does
    expect(called([{ baro: 5000 }, { baro: 5100 }, { baro: 4990 }], { radar: 0, baro: baro('case3') })).toEqual([false, false, true])   // Case III still calls through its platform
  })
})

// The height indicator's knob (NATOPS 2.12.5.4.1): clockwise raises the index,
// in notches that follow the dial's expanded scale, from 0 to 5,000 ft.
describe('the low-altitude index knob', () => {
  const fn = /\nfunction index_step\(index,direction\)\{[^\n]*\n[^\n]*\n/.exec(source)?.[0] ?? ''
  const step = (index: number, direction: number) => new Function('index', 'direction', `const THREE={MathUtils:{clamp:(v,lo,hi)=>Math.min(hi,Math.max(lo,v))}}; ${fn} return index_step(index, direction);`)(index, direction) as number

  it('turns in notches that follow the dial', () => {
    expect(fn).not.toBe('')
    expect([step(40, 1), step(200, 1), step(200, -1), step(100, -1), step(600, 1), step(1000, -1), step(1000, 1)]).toEqual([50, 250, 150, 90, 700, 900, 1500])
  })

  it('stops at 0 and 5,000 ft', () => {
    expect(step(0, -1)).toBe(0)
    expect(step(5000, 1)).toBe(5000)
  })

  it('is the only thing that moves the index, from its knob, the keys and nothing else', () => {
    expect(source).toMatch(/case "index": if\(!radalt_on\)\{ if\(\(d\|\|1\)>0\)\{ radalt_on=true; radalt_greet=!!ownship\.grounded; \} \} else if\(\(d\|\|1\)<0&&law_index<=0\) radalt_on=false; else law_index=index_step\(law_index,d\|\|1\); break;/)
    // turned by a click or the wheel through the knob's wire; its push to test shares its grip, one family with it
    // (#338): a left or right click on either ring turns the knob, the middle button pushes it for its test
    for (const [d, n] of [[1, 1], [-1, -3]]) {
      const turned: unknown[][] = [], scope = { pit_press: (a: string, k: number) => { turned.push([a, k]) } }
      expect(click(scope, 'radar_altimeter_set', d)).toBe(true)
      expect(pit(scope).wheel(fitted(), ring('radar_altimeter_set'), n)).toBe(true)
      expect(turned, `${d} ${n}`).toEqual([['index', d], ['index', Math.sign(n)]]) // a notch of the wheel a step of the knob
    }
    const pushed: unknown[][] = []
    expect(click({ pit_press: (a: string, k: number) => { pushed.push([a, k]) } }, 'radar_altimeter_test', -1)).toBe(true)
    expect(click({ pit_press: (a: string, k: number) => { pushed.push([a, k]) } }, 'radar_altimeter_test', 0)).toBe(true)
    expect(pushed).toEqual([['index', -1], ['radalt.test', 0]])
    expect(points.joints.radar_altimeter_set).toMatchObject({ parent: 'radar_altimeter_test', smooth: true }) // the knob rides its push
    expect(source).toMatch(/if\(ch===key_of\("index\.up"\)\) pit_press\("index",1\);/)
    expect(source).toMatch(/if\(ch===key_of\("index\.down"\)\) pit_press\("index",-1\);/)
    expect((source.match(/law_index=/g) ?? []).length).toBe(4) // its declaration, the knob, the spawn's pre-flight setting, and a number typed in a cockpit of its own (station_enter)
  })
})

// The GPWS (NATOPS 2.17.5): its recovery model works in any gear position, stays
// out of the first 6 seconds after weight off wheels, and speaks the recovery the
// jet needs first (2.17.5.4) rather than sounding the radar altimeter's whoop.
describe('the GPWS warning', () => {
  it('calls ROLL LEFT or RIGHT past 45 degrees of bank, the shorter way to wings level', () => {
    const call = (bank: number) => warned([{ agl: 800, escape: true, bank }])[0].call
    expect([call(60), call(-60), call(170), call(-170)]).toEqual(['ROLL LEFT', 'ROLL RIGHT', 'ROLL LEFT', 'ROLL RIGHT'])
    expect(call(45)).toBe('PULL UP')
  })

  it('calls POWER below 210 knots and PULL UP at or above it', () => {
    expect(warned([{ agl: 800, escape: true, knots: 180 }])[0].call).toBe('POWER')
    expect(warned([{ agl: 800, escape: true, knots: 210 }])[0].call).toBe('PULL UP')
  })

  it('speaks instead of whooping, and warns with the gear down too', () => {
    expect(warned([{ agl: 800, escape: true }])[0]).toEqual({ whoop: false, gpws: true, call: 'PULL UP' })
    expect(warned([{ agl: 800, escape: true, gear: 0 }])[0].gpws).toBe(true)
    expect(warned([{ agl: 800 }])[0]).toEqual({ whoop: false, gpws: false, call: '' })
  })

  it('gives no protection in the first 6 seconds after weight off wheels', () => {
    expect(warned([{ agl: 800, escape: true, wheels: 3 }])[0]).toMatchObject({ gpws: false, call: '' })
    expect(warned([{ agl: 800, escape: true, wheels: 7 }])[0].gpws).toBe(true)
  })

  it('runs its recovery model whatever the gear', () => {
    const call = /const closure=proximity_warns\([^\n]*?\);/.exec(source)?.[0] ?? ''
    expect(call).not.toBe('')
    expect(call).not.toMatch(/gear/) // the escape model (proximity.ts) is given no gear position
    const escape = (gearTarget: number) => new Function('proximity_warns', 'gearTarget', `const ownship={ gearTarget, gear:gearTarget, velx:0, vely:-40, velz:-196, up:{ x:0, y:0.98, z:-0.2 }, gload:1 }, agl=330;
      ${call} return closure;`)(warns, gearTarget) as boolean
    expect(escape(0)).toBe(true) // gear down, sinking 40 m/s at 330 ft: above the 300 ft floor, so it is the escape that warns
    expect(escape(1)).toBe(true)
  })
})

// The recovery arrow (NATOPS 2.17.5.3, figure 2-41): a steady arrow at the HUD
// centre, perpendicular to the horizon and pointing the way to pull, so it turns
// with the bank. The draw runs against a canvas stand-in that tracks the transform.
describe('the GPWS recovery arrow', () => {
  const fn = /\nfunction gpws_arrow\(x,cx,cy,dpp,bank\)\{[\s\S]*?\n\tx\.restore\(\); \}\n/.exec(source)?.[0] ?? ''
  const tip = (bank: number) => new Function('bank', `let a=1,b=0,c=0,d=1,e=0,f=0; const tips=[];
    const x={ save(){}, restore(){}, setLineDash(){}, beginPath(){}, lineTo(){}, closePath(){}, stroke(){}, set lineWidth(v){},
      translate(dx,dy){ e+=a*dx+c*dy; f+=b*dx+d*dy; }, rotate(t){ const k=Math.cos(t), s=Math.sin(t); [a,b,c,d]=[a*k+c*s, b*k+d*s, c*k-a*s, d*k-b*s]; },
      moveTo(px,py){ tips.push([a*px+c*py+e, b*px+d*py+f]); } };
    ${fn} gpws_arrow(x, 400, 300, 10, bank); return tips[0];`)(bank) as number[]

  it('points up the ladder when level and to the sky side in a bank', () => {
    expect(fn).not.toBe('')
    const [x0, y0] = tip(0)
    expect(x0).toBeCloseTo(400, 6)
    expect(y0).toBeCloseTo(300 - 45, 6)
    const [x1, y1] = tip(Math.PI / 2) // right wing down 90 degrees: the sky is to the left
    expect(x1).toBeCloseTo(400 - 45, 6)
    expect(y1).toBeCloseTo(300, 6)
  })

  it('is drawn at the HUD optical centre while the warning holds', () => {
    expect(source).toMatch(/if\(law_active\)\{ hctx\.strokeStyle=GR; gpws_arrow\(hctx,centre\[0\],centre\[1\],HH\/45\*hs,-Math\.atan2\(ownship\.right\.y,ownship\.up\.y\)\); \}/)
  })
})

// The altimeter's knob (NATOPS 2.12.4): a click on the face turns it, right raising
// the setting by 0.01 inHg and left lowering it, over the window's 28.10 to 31.00;
// the air data use the setting too, so the barometric altitude on the standby, the
// HUD and the barometric warning reads 10 ft high for every 0.01 inHg set too high.
describe('the standby altimeter knob', () => {
  it('reads the barometric altitude off the setting, 1,000 ft to the inch', () => {
    const line = /\nfunction baro_error\(\)[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe('')
    const error = (set: number) => new Function('baro_set', `${line} return baro_error();`)(set) as number
    expect(error(2992)).toBe(0)
    expect(error(3002)).toBe(100)
    expect(error(2982)).toBe(-100)
  })

  it('feeds the setting to every barometric altitude reader', () => {
    // each from the jet's height over the sea, which the frame's y is not away from its anchor (#134)
    expect(source).toMatch(/altitude=Math\.max\(0,\(ownship\.altitude\?\?out\[STATE\.position\+1\]\?\?0\)\*3\.281\+baro_error\(\)\);/) // the standby altimeter and the ADI page
    expect(source).toMatch(/\nfunction altitude_reading\(\)\{ const height=ownship\.altitude\?\?ownship\.pos\.y, baro=height\*3\.28084\+baro_error\(\);/) // the HUD's altitude box
    expect(source).toMatch(/\nfunction baro_update\(\)\{ const baro=\(ownship\.altitude\?\?ownship\.pos\.y\)\*3\.28084\+baro_error\(\),/) // the HUD's baro-set reminder
    expect(source).toMatch(/baro:\(ownship\.altitude\?\?ownship\.pos\.y\)\*3\.28084\+baro_error\(\) \};/) // the barometric low-altitude warning
  })

  it('turns 0.01 inHg a click between 28.10 and 31.00', () => {
    const line = /\n\tcase "baro":[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe('')
    const turn = (set: number, d: number) => new Function('set', 'd', `let baro_set=set; const THREE={MathUtils:{clamp:(v,lo,hi)=>Math.min(hi,Math.max(lo,v))}};
      switch("baro"){ ${line} } return baro_set;`)(set, d) as number
    expect(turn(2992, 1)).toBe(2993)
    expect(turn(2992, -1)).toBe(2991)
    expect(turn(3100, 1)).toBe(3100)
    expect(turn(2810, -1)).toBe(2810)
  })

  it('is turned by a click on its knob or the wheel, shown where the setting stands, and set back to 29.92 on a fresh jet', () => {
    const turned: unknown[][] = [], scope = { pit_press: (a: string, k: number) => { turned.push([a, k]) } }, p = pit(scope)
    for (const d of [1, -1]) expect(p.click(fitted(), ring('standby_altimeter_set'), d)).toBe(true)
    for (const n of [2, -1]) expect(p.wheel(fitted(), ring('standby_altimeter_set'), n)).toBe(true)
    expect(turned).toEqual([['baro', 1], ['baro', -1], ['baro', 1], ['baro', -1]]) // 0.01 inHg a click or a notch
    const shown = (baro_set: number) => pit({ baro_set }).wires.standby_altimeter_set.read!()
    expect([shown(2810), shown(3100)]).toEqual([0, 1]) // the window's 28.10 to 31.00 over the knob's turn
    expect(shown(2992)).toBeCloseTo(182 / 290, 9)
    expect(source).toMatch(/baro_armed=false; baro_shown=-1e9; baro_flash=false; baro_set=2992; baro_last=2992;/)
  })

  it('is turned by its two keys, unbound until the player binds them, each with a settings label', () => {
    const lines = /\n\t\tif\(ch===key_of\("baro\.up"\)\)[^\n]*\n\t\tif\(ch===key_of\("baro\.down"\)\)[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(lines).not.toBe('')
    const press = (ch: string) => new Function('ch', `const turned=[], key_of=(a)=>({ "baro.up":"KeyU", "baro.down":"KeyD" })[a], pit_press=(a,d)=>turned.push(a+" "+d); ${lines} return turned;`)(ch) as string[]
    expect([press('KeyU'), press('KeyD'), press('KeyX')]).toEqual([['baro 1'], ['baro -1'], []])
    const keys = readFileSync(fileURLToPath(new URL('./keys.ts', import.meta.url)), 'utf8')
    expect(keys).toMatch(/'baro\.down': 'None',[^\n]*\n {2}'baro\.up': 'None',/)
    const settings = readFileSync(fileURLToPath(new URL('../components/SettingsDialog.tsx', import.meta.url)), 'utf8')
    expect(settings).toMatch(/id: 'baro\.down',\s*label: msg`Lower altimeter setting`,\s*group: 'instruments'/)
    expect(settings).toMatch(/id: 'baro\.up',\s*label: msg`Raise altimeter setting`,\s*group: 'instruments'/)
  })
})

// The height indicator per FO-5 item 41 and NATOPS 2.12.5 (#58): the scale measured
// from FO-5's dial, 0 at twelve o'clock; ticks every 20 ft to 100, every 50 to 1,000
// and every 500 to 5,000; labelled 0 to 50 in hundreds under R ALT X100 FT; the green
// BIT and red warning lights either side of the hub and the OFF flag's window below
// it. The set's power (the knob) joins radar silence in every gate, and it sounds the
// familiarisation whoop at ground power-up.
describe('the radar altimeter height indicator', () => {
  const draw = /\nfunction radalt_draw\(r, agl, index, silent, test\)\{[\s\S]*?r\.tex\.needsUpdate=true; \}\n/.exec(source)?.[0] ?? ''
  const consts = /\nconst RADALT_DIAL=[^\n]*\n/.exec(source)?.[0] ?? ''
  const face = (agl: number, silent: boolean, test: boolean) => new Function('agl', 'silent', 'test', `const D2R=Math.PI/180; ${consts} ${lift('dial')}
    const text=[], lights=[]; let strokes=0, fill='';
    const x=new Proxy({}, { get:(t,k)=>{ if(k==='fillText') return (s)=>text.push(String(s)); if(k==='stroke') return ()=>{ strokes++; }; if(k==='arc') return (ax,ay,r)=>{ if(r===7) lights.push([ax,ay,fill]); }; return ()=>{}; },
      set:(t,k,v)=>{ if(k==='fillStyle') fill=v; return true; } });
    const r={ canvas:{ getContext:()=>x }, tex:{}, scale:1 };
    ${lift('face_context')} ${draw} radalt_draw(r,agl,200,silent,test); return { text, strokes, lights, off:!!r.off };`)(agl, silent, test) as { text: string[]; strokes: number; lights: [number, number, string][]; off: boolean }

  it('puts the scale where FO-5 draws it: 0 at twelve o\'clock, 1,000 ft at 258°, 5,000 at 320°', () => {
    const degrees = (ft: number) => new Function('ft', `const D2R=Math.PI/180; ${consts} ${lift('dial')} return dial(RADALT_DIAL,ft)/D2R;`)(ft) as number
    expect(degrees(0)).toBe(0)
    expect(degrees(50)).toBeCloseTo(20.1, 1)
    expect(degrees(200)).toBeCloseTo(79.2, 1)
    expect(degrees(1000)).toBeCloseTo(257.6, 1)
    expect(degrees(5000)).toBeCloseTo(319.9, 1)
  })

  it('ticks, labels and letters the dial as FO-5 does', () => {
    const d = face(100, false, false)
    expect(d.strokes).toBe(6 + 18 + 8 + 1) // 0-100 by 20, 150-1,000 by 50, 1,500-5,000 by 500, and the pointer
    for (const label of ['0', '1', '4', '6', '8', '10', '30', '50', 'R ALT', 'X100 FT']) expect(d.text).toContain(label)
    for (const label of ['5', '20', '40', 'RADAR ALT']) expect(d.text).not.toContain(label)
  })

  it('lights the green BIT light left of the hub while the BIT runs, and never with the set off', () => {
    const lit = (silent: boolean, test: boolean) => face(100, silent, test).lights.find(([lx]) => lx === 80 - 27)?.[2]
    expect(lit(false, true)).toBe('#30d040')
    expect(lit(false, false)).toBe('#173a17')
    expect(lit(true, true)).toBe('#173a17')
    expect(face(100, false, false).lights.map(([lx, ly]) => [lx, ly])).toEqual([[80 + 27, 80 - 9], [80 - 27, 80 - 9]]) // red right of the hub, green left, level with it
  })

  it('shows OFF with the set off, as under EMCON, and not for the radar\'s own silence (NATOPS 2.12.5, 2.13.5.2)', () => {
    const inhibited = /\nfunction radalt_inhibited\(\)[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(inhibited).not.toBe('')
    const run = (emcon: boolean, on: boolean, sil = false, ac = true) => new Function('emcon', 'on', 'sil', 'ac', `const RADAR={ sil, silent:()=>sil||emcon }, radalt_on=on, buses={ ac }, fed=()=>true; ${inhibited} return radalt_inhibited();`)(emcon, on, sil, ac) as boolean
    expect(run(false, true)).toBe(false)
    expect(run(false, true, false, false)).toBe(true) // no ac power: the set is off (#116)
    expect(run(true, true)).toBe(true)
    expect(run(false, false)).toBe(true)
    expect(run(false, true, true)).toBe(false)
    expect(face(100, run(false, false), false).off).toBe(true)
    // the gates the power joins: the primary warning, the secondary warning's reading and the HUD's radar altitude
    expect(source).toMatch(/const below=flying&&\(ownship\.gear\?\?1\)>0\.98&&!radalt_inhibited\(\)&&agl<law_index;/)
    expect(source).toMatch(/radar:\(!radalt_inhibited\(\)&&agl<=5000\)\?agl:null/)
    expect(source).toMatch(/if\(agl<=5000&&!radalt_inhibited\(\)\) return \{ feet:Math\.max\(agl,0\), radar:true, fallback:false \};/)
  })

  it('sounds the familiarisation whoop once at ground power-up, and a spawn, whose set the pre-flight left on, is not one', () => {
    const line = /\n\t\t\tif\(radalt_greet\)\{[^\n]*\n/.exec(source)?.[0] ?? ''
    expect(line).not.toBe('')
    const whoops = new Function(`let radalt_greet=true, whoops=0; const audio_law=()=>{ whoops++; }; for(let i=0;i<3;i++){ ${line} } return whoops;`)() as number
    expect(whoops).toBe(1)
    // The carrier and runway starts sounded it on their first frame with the set already on.
    expect(source).toMatch(/radalt_on=true; radalt_test=-Infinity; radalt_greet=false;/)
    expect(source).not.toMatch(/radalt_greet=st===/)
  })

  // The knob's push to test is a joint of its own on the knob's grip, one family with the knob (#308, #338): the left
  // and right buttons turn the knob whichever ring the pointer finds, the middle button pushes it for the BIT, and
  // only a control with a pull or a push answers the middle button.
  it('pushes the BIT with the middle button on either ring, and answers it with nothing but the pulled controls', () => {
    const press = (name: string, d: number, state: Record<string, unknown> = {}) => { const pressed: unknown[][] = []; click({ ...state, pit_press: (a: string, k: number) => { pressed.push([a, k]) } }, name, d); return pressed }
    expect([press('radar_altimeter_test', 1), press('radar_altimeter_test', -1)]).toEqual([[['index', 1]], [['index', -1]]]) // the knob turned, from the push's ring too
    expect([press('radar_altimeter_set', 0), press('radar_altimeter_test', 0), press('standby_altimeter_set', 0)]).toEqual([[['radalt.test', 0]], [['radalt.test', 0]], []]) // a middle click on either ring pushes it for its test; on another knob it works nothing
    expect(press('standby_attitude_knob', 0)).toEqual([['sari.cage', 0]]) // the attitude indicator's knob pulled to cage (25.2.4.2)
    expect(press('gear_handle', 0, { ownship: { gearTarget: 0 } })).toEqual([['gear.emergency', 0]]) // the gear handle turned and pulled (2.10.1.6)
    expect(press('canopy_jettison', 0)).toEqual([['canopy.jettison', 0]]) // the canopy jettison handle (#113)
    const pulled = Object.entries(pit({}).wires).filter(([, w]) => w.pull).map(([n]) => n).sort()
    expect(pulled).toEqual(['canopy_jettison', 'gear_handle', 'radar_altimeter_set', 'standby_attitude_knob', 'upfront_channel_1', 'upfront_channel_2']) // and the UFC's channel knobs, pulled for their frequencies (2.13.5.12)
  })
})

// The standby compass's card in the jet (NATOPS 2.12.9): compass_card lifted from engine.ts and run on the
// real model at Midway, the jet's load and speed given as the flight core's state words. magnetic.test.ts
// holds the card's own physics; this holds what the engine feeds it.
describe('the standby compass', () => {
  const lift = (name: string) => {
    const start = source.indexOf(`function ${name}(`)
    const rest = source.slice(start)
    return rest.slice(0, (/\n(?=\S)/.exec(rest.slice(1))?.index ?? rest.length) + 1)
  }
  const line = (name: string) => new RegExp(`\\n(?:const|let) ${name}=[^\\n]*\\n`).exec(source)![0]
  const MIDWAY = { latitude: 28.2072 * DEGREE, longitude: -177.3735 * DEGREE, altitude: 3000 }, TIME = 2026.83
  const field = magnetic.field(MIDWAY, TIME), V = magnetic.variation(MIDWAY, TIME) / DEGREE
  // fly: the jet on a true heading, banked right, for seconds at 60 frames a second, its speed changing
  // by gain each second; what the card reads at the end, degrees, and the speed change it measured
  const fly = (heading: number, bank: number, seconds: number, gain = 0, turn = 0, pitch = 0) => new Function('magnetic', 'field', 'o', `const STATE={ velocity:3, nz:119, time:55 }, yaw_state={ rate:0 };
      const ownship={ fwd:{ x:0, y:0, z:-1 }, up:{ x:0, y:1, z:0 } };
      ${line('magnetism')} ${lift('compass_card')}
      magnetism.field=field; magnetism.card=magnetic.settled(o.heading,o.heading-o.variation);
      const out=new Array(130).fill(0); let reading=0, speed=200;
      for(let k=0;k<o.seconds*60;k++){ const t=k/60, h=o.heading+o.turn*t, b=o.bank;
        const c=Math.cos(o.pitch), s=Math.sin(o.pitch);
        ownship.fwd={ x:Math.sin(h)*c, y:s, z:-Math.cos(h)*c };
        ownship.up={ x:-Math.sin(h)*s*Math.cos(b)+Math.cos(h)*Math.sin(b), y:c*Math.cos(b), z:Math.cos(h)*s*Math.cos(b)+Math.sin(h)*Math.sin(b) };   // pitched up, and the lift tilted toward the low wing
        speed+=o.gain/60; const r=o.rotate*t;   // the velocity's axes may turn (the engine's frame moving), its size kept
        out[3]=speed*Math.cos(r); out[4]=0; out[5]=-speed*Math.sin(r); out[119]=Math.cos(o.pitch)/Math.cos(b); out[55]=t;
        yaw_state.rate=o.turn; reading=compass_card(out,h,t); }
      return [reading/(Math.PI/180), magnetism.along];`)(magnetic, field, { heading: heading * DEGREE, bank: bank * DEGREE, seconds, gain, variation: V * DEGREE, turn: 0, rotate: turn, pitch: pitch * DEGREE }) as [number, number]
  const off = (reading: number, magnetic: number) => ((((reading - magnetic + 540) % 360) + 360) % 360) - 180

  it('reads the magnetic heading in steady level flight: the true heading less Midway\'s variation', () => {
    expect(off(fly(92, 0, 5)[0], 92 - V)).toBeCloseTo(0, 3)
    expect(off(fly(250, 0, 5)[0], 250 - V)).toBeCloseTo(0, 3)
  })
  it('reads the magnetic heading in a steady climb inside the float\'s stop: gravity along the nose hangs it level', () => {
    expect(off(fly(90 + V, 0, 6, 0, 0, 15)[0], 90)).toBeCloseTo(0, 2)
    expect(off(fly(270 + V, 0, 6, 0, 0, -15)[0], 270)).toBeCloseTo(0, 2)
  })
  it('turns the wrong way banked off magnetic north, and leads off magnetic south, as the dip at Midway says', () => {
    expect(off(fly(V, 30, 8)[0], 0)).toBeLessThan(-10)
    expect(off(fly(180 + V, 30, 8)[0], 180)).toBeGreaterThan(10)
  })
  it('swings toward north as the jet speeds up heading east, from the change in its speed', () => {
    const [reading, along] = fly(90 + V, 0, 6, 5)
    expect(along).toBeCloseTo(5, 3)
    expect(off(reading, 90)).toBeLessThan(-1)
  })
  it('measures no change of speed when only the velocity\'s axes turn, as they do when the engine moves its frame', () => {
    const [reading, along] = fly(90 + V, 0, 3, 0, 0.05)
    expect(along).toBeCloseTo(0, 9)
    expect(off(reading, 90)).toBeCloseTo(0, 3)
  })
})
