// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
//
// The targeting pod's half in the engine: what the F/A-18C asks of its pod, what
// the pod follows, and what its page designates. engine.ts cannot be imported
// (WebGL at module scope), so its section is lifted from the source and run with
// the real pod (pod.ts), page (flir.ts) and sights over a level sea.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import * as avionics from './avionics'
import * as delivery from './delivery'
import * as flir_lib from './flir'
import litening from './litening.json'
import * as pod_lib from './pod'
import { strike } from './radar'

const source = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const section = (() => {
  const from = source.indexOf('// ---- the targeting pod (pod.ts) ----'), to = source.indexOf('function map_undesignate(){', from)
  expect(from, 'the pod in engine.ts').toBeGreaterThan(0)
  expect(to).toBeGreaterThan(from)
  return source.slice(from, to)
})()
const lift = (name: string) => new RegExp(`\\nfunction ${name}\\([^]*?\\n(?=\\S)`).exec(source)?.[0] ?? expect.fail(`${name} not in engine.ts`)

type State = Record<string, any> // eslint-disable-line @typescript-eslint/no-explicit-any
interface Rig extends State {
  pod: pod_lib.Pod
  flir: flir_lib.Page
  step(seconds: number): void
}
// A clean jet at 3,000 m going north at 200 m/s, its pod on station 4, warmed up.
function rig(change: State = {}): Rig {
  const scope: State = {
    THREE, avionics, delivery, flir_lib, pod_lib, litening, radar_strike: strike, SURFACE: true, playback: null, pit_station: null, dead: false,
    pod: pod_lib.fresh(), flir: flir_lib.fresh(), pod_asked: null, pod_view: { valid: true, ready: true, clock: { reset() {} } }, world_up: { x: 0, y: 1, z: 0 },
    ownship: { aircraft: 'fa18c', loadout: { 4: { fixture: 'litening', stores: [] } }, failures: [], gear: 1, grounded: false, pos: { x: 0, y: 3000, z: 0 }, fwd: { x: 0, y: 0, z: -1 }, up: { x: 0, y: 1, z: 0 }, right: { x: 1, y: 0, z: 0 }, velx: 0, vely: 0, velz: -200 },
    buses: { ac: true }, sensors: { infrared: 'on', laser: 'arm' }, hotas: { trigger: false }, master: 'ag', sms_delivery: delivery.fresh(), sim_time: 0, sea: 0,
    RADAR: { stt: null, ls: null }, jets: [], nav: { designation: null, auto: true }, nav_sense: () => 0, navigate: { place: () => ({ x: 1000, z: 2000 }) }, theatre: { frame: { altitude: (p: pod_lib.Vector) => p.y }, charting: null, charted: null },
    obstacles: { buildings: [] }, lots: [], hmd: { priority: false }, hud_priority: false, designator: 'right', ddi_state: { left: { page: 'sms', menu: '' }, right: { page: 'flir', menu: '' }, center: { page: 'sa', menu: '' } }, ddi_dirty: false,
    ufc: { func: '' }, uhf: { pulled: '' }, ufc_dirty: false, ufc_update: () => {},
    LOT_OBJECT: 1000, AIRCRAFT_MODELS: { fa18c: { length: 17 } }, CARRIER: { x: 0, y: 0, z: 0, deckY: 20 }, SHIP: { key: 'ford', length: 330 }, hand: { under: true },
    moved: (p: pod_lib.Vector) => Object.assign(p, { x: p.x + 100 }), turned: (v: pod_lib.Vector) => Object.assign(v, { x: -v.x, z: -v.z }),
  }
  Object.assign(scope, change)
  const run = new Function('scope', `with(scope){
    const lost=()=>dead, surfaced=()=>SURFACE&&master==="ag", contacts=()=>jets, homeward=(p)=>p, earth_vector=(_,v)=>({ y:0, ...v }), sunk=(x,y)=>y<=sea, ground_height=()=>-1e9, ships_each=(f)=>f(), map_way=()=>({ x:3, z:0 }), lot_place=(l,p)=>p;
    ${lift('aim_target')}
    ${section}
    Object.assign(scope,{ pod_steer, pod_step, pod_world, pod_carry, pod_aboard, pod_strike, flir_designate, flir_track, flir_press, flir_asked, flir_aim, tdc_flir, ddi_offers }); }`)
  run(scope)
  scope.step = (seconds: number) => { for (let i = 0; i < seconds * 20; i++) { scope.sim_time += 0.05; scope.pod_step(0.05) } }
  scope.pod.warmth = pod_lib.WARM
  return scope as Rig
}
const down = (r: Rig) => Math.asin(-r.pod.look!.y) * (180 / Math.PI)

describe("the F/A-18C's targeting pod", () => {
  it('is aboard on either station that takes it, for developers alone, and not once it is shot off', () => {
    const aboard = (change: State) => rig(change).pod_aboard()?.station ?? null
    const with_ = (loadout: State, failures: number[] = []) => ({ ownship: { aircraft: 'fa18c', loadout, failures } })
    const pod = { fixture: 'litening', stores: [] }
    expect([aboard(with_({ 4: pod })), aboard(with_({ 5: pod })), aboard(with_({ 5: { fixture: 'pylon', stores: ['tank'] } })), aboard(with_({ 4: pod }, [4]))]).toEqual([4, 5, null, null])
    expect(rig({ SURFACE: false }).pod_aboard()).toBeFalsy()
  })
  it('has its power from the FLIR switch and the ac buses, and its head turned in with the gear down', () => {
    const r = rig()
    r.step(0.1)
    expect([r.pod.power, r.pod.stowed]).toEqual(['operating', false])
    r.ownship.gear = 0.5; r.step(0.1)
    expect([r.pod.power, r.pod.stowed]).toEqual(['operating', true])
    r.sensors.infrared = 'standby'; r.step(0.1)
    expect(r.pod.power).toBe('standby')
    r.buses.ac = false; r.step(0.1)
    expect(r.pod.power).toBe('off')
  })
  it('is laden by stores on the other stations, not by missiles at its tips or beside the intakes', () => {
    const laden = (loadout: State) => rig({ ownship: { ...rig().ownship, loadout: { 4: { fixture: 'litening', stores: [] }, ...loadout } } }).flir_asked().laden
    expect([laden({ 1: { stores: ['9m'] }, 9: { stores: ['9m'] }, 6: { stores: ['120c'] } }), laden({ 3: { stores: ['blu117'] } }), laden({ 5: { stores: ['tank'] } })]).toEqual([false, true, true])
  })
  it('fires its laser on the trigger with TRIG boxed, armed, off the ground and with no gun chosen', () => {
    const fires = (change: (r: Rig) => void) => { const r = rig(); r.flir.trigger = true; r.hotas.trigger = true; change(r); r.step(0.5); r.pod.place = { x: 0, y: 0, z: -4000 }; r.pod.hold = 'place'; r.step(0.5); return r.pod.laser.firing }
    expect(fires(() => {})).toBe(true)
    expect([fires((r) => { r.flir.trigger = false }), fires((r) => { r.sensors.laser = 'safe' }), fires((r) => { r.master = 'gun' }), fires((r) => { r.ownship.grounded = true })]).toEqual([false, false, false, false])
    expect(rig({ ownship: { ...rig().ownship, grounded: true } }).flir_asked().laser).toBe('safe') // and offers none of its options there
  })
})

describe('what it follows', () => {
  it('is the designated target, on the ground under it', () => {
    const r = rig({ nav: { designation: { x: 1000, z: 2000 - 3000, elevation: 0, stage: 'tgt', sensor: 'hud' }, auto: true } }) // 3 km ahead, 3 km down
    r.step(3)
    expect(down(r)).toBeCloseTo(45, 0)
    expect(r.pod.place!.x).toBeCloseTo(0, 6)
  })
  it('is a target far off at its own elevation, where the sea lies below the frame\'s level', () => {
    const r = rig({ theatre: { frame: { altitude: (p: pod_lib.Vector) => p.y + (p.x ** 2 + p.z ** 2) / 12.742e6 } }, sea: -1e9, nav: { designation: { x: 1000, z: 2000 - 30000, elevation: 50, stage: 'tgt' }, auto: true } })
    r.step(3)
    expect(r.pod.place!.y).toBeCloseTo(50 - 30000 ** 2 / 12.742e6, 0)
  })
  it('is the way the jet goes with VVSLV boxed, and nothing new with neither', () => {
    const r = rig()
    r.step(1)
    expect(r.pod.look).toBeNull() // nothing has sent it anywhere yet
    r.flir.vector = true; r.ownship.vely = -200; r.step(3)
    expect(down(r)).toBeCloseTo(45, 0)
  })
  it("is the radar's target against aircraft, and back to the ground's own after", () => {
    const r = rig({ master: '120c', jets: [{ id: 7, x: 10000, y: 3000, z: -10000, vx: 0, vy: 0, vz: 0 }], RADAR: { stt: null, ls: 7 } })
    r.step(3)
    expect(Math.atan2(r.pod.look!.x, -r.pod.look!.z) * (180 / Math.PI)).toBeCloseTo(45, 0)
    r.RADAR.ls = null; r.step(3)
    expect(r.pod.look!.x).toBeCloseTo(0, 2) // the way the jet goes
  })
  it('is called back by a target something else designates, but never off a track', () => {
    const target = (z: number) => ({ x: 1000, z: 2000 + z, elevation: 0, stage: 'tgt', sensor: 'radar' })
    const r = rig({ nav: { designation: target(-6000), auto: true } })
    r.step(2)
    pod_lib.hold(r.pod, 'place', r.pod_world); r.pod.place = { x: 500, y: 0, z: -9000 }; r.step(1)
    expect(r.pod.hold).toBe('place')
    expect(r.nav.designation).toEqual(target(-6000)) // which slewing does not move
    r.nav.designation = target(-4000); r.step(2)
    expect([r.pod.hold, Math.round(r.pod.place!.z)]).toEqual(['slave', -4000])
    r.pod.hold = 'area'; r.nav.designation = target(-8000); r.step(0.2)
    expect(r.pod.hold).toBe('area')
  })
})

describe('its page', () => {
  const looking = (change: State = {}) => {
    const r = rig(change)
    r.step(0.1); r.pod.look = { x: 0, y: -0.6, z: -0.8 }; r.step(0.1); pod_lib.hold(r.pod, 'place', r.pod_world); r.step(1)
    return r
  }
  it('has the TDC on the display that shows it, with neither the HUD nor the helmet having it', () => {
    expect(rig().tdc_flir()).toBe(true)
    expect([rig({ designator: 'left' }).tdc_flir(), rig({ hud_priority: true }).tdc_flir(), rig({ hmd: { priority: true } }).tdc_flir(), rig({ ddi_state: { right: { page: 'flir', menu: 'tac' } } }).tdc_flir()]).toEqual([false, false, false, false])
  })
  it('designates the place under the cross as the navigation holds places, and ranges it with an armed laser', () => {
    const r = looking()
    expect(r.flir_designate()).toBe(true)
    expect(r.nav.designation).toMatchObject({ stage: 'tgt', sensor: 'pod' })
    expect([r.nav.designation.x, r.nav.designation.z]).toEqual([expect.closeTo(1000 + r.pod.place!.x, 0), expect.closeTo(2000 + r.pod.place!.z, 0)])
    expect([r.nav.auto, r.nav.designation.elevation]).toEqual([false, expect.closeTo(0, 0)])
    r.step(1)
    expect([r.pod.laser.firing, r.pod.measured, r.pod.hold]).toEqual([true, true, 'place']) // and it holds what it held: its own target does not call it back
    r.step(1.5)
    expect(r.pod.laser.firing).toBe(false)
  })
  it('designates nothing against aircraft, or while it shows nothing', () => {
    expect([looking({ master: '120c' }).flir_designate(), rig().flir_designate()]).toEqual([false, false])
  })
  it('carries its target along with a thing it holds, until something else is designated', () => {
    const jets = [{ id: 7, x: 0, y: 2, z: -4000, vx: 0, vy: 0, vz: 0 }]
    const r = rig({ jets })
    r.step(0.1); r.pod.look = { x: 0, y: -2996 / 5000, z: -4000 / 5000 }; pod_lib.hold(r.pod, 'place', r.pod_world); r.step(1)
    r.pod.place = { x: 0, y: 2, z: -4000 }; r.step(0.5)
    r.flir_track(); r.flir_track()
    expect([r.pod.hold, r.pod.held]).toEqual(['point', 7])
    r.flir_designate(); const was = r.nav.designation.x
    jets[0].x = 60; r.step(1)
    expect(r.nav.designation.x - was).toBeCloseTo(60, 0)
    const other = { x: 0, z: 0, elevation: 0, stage: 'tgt', sensor: 'radar' }
    r.nav.designation = other; jets[0].x = 90; r.step(1)
    expect(r.nav.designation).toEqual({ x: 0, z: 0, elevation: 0, stage: 'tgt', sensor: 'radar' })
  })
  it('measures no range with the pointer alone', () => {
    const r = looking()
    r.flir.beam = 'PTR'; r.flir_designate(); r.step(1)
    expect([r.pod.laser.firing, r.pod.measured]).toEqual([true, false])
  })
  it('brings up the laser\'s code on the UFC from its UFC option, and puts it away', () => {
    const r = looking()
    r.flir_press(14)
    expect(r.ufc.func).toBe('laser')
    r.flir_press(14)
    expect(r.ufc.func).toBe('')
    expect(source).toContain('\tif(func==="laser") return flir_lib.code(pod,entry);')
  })
})

describe('what it sees', () => {
  it('stops at a building before the ground behind it', () => {
    const r = rig({ obstacles: { buildings: [{ pts: [[-20, -2020], [20, -2020], [20, -1980], [-20, -1980]], topY: 30 }] } })
    const far = (z: number) => r.pod_strike({ x: 0, y: 1000, z: 0 }, new THREE.Vector3(0, -1000, z).normalize(), 60000)
    expect(far(-2000)).toBeCloseTo(Math.hypot(1000, 2000) * 0.99, 0) // its near wall, 10 m up
    expect(far(-3000)).toBeCloseTo(Math.hypot(1000, 3000), 0)
    expect(r.pod_world.clear({ x: 0, y: 40, z: 0 }, { x: 0, y: 1, z: -2300 })).toBe(false)
    expect(r.pod_world.clear({ x: 200, y: 40, z: 0 }, { x: 200, y: 1, z: -2300 })).toBe(true)
  })
  it('has the ships and the parked aircraft to hold, a ship on her way', () => {
    const lot = { ship: '', each: (f: (n: number, stand: unknown) => void) => { f(0, {}); f(1, {}) }, berth: (n: number) => ({ position: [n * 30, 10, 0] }) }
    const things = rig({ hand: { under: false }, lots: [{ lot }, { lot: { ...lot, ship: 'ford' } }] }).pod_world.things as pod_lib.Thing[]
    expect(things.map((t) => t.id)).toEqual(['ship:ford', 1000, 1001])
    expect(things[0].velocity.x).toBe(3)
    expect(things[2].position).toEqual({ x: 30, y: 12, z: 0 })
  })
  it('keeps to what it looks at as the frame moves under the flight', () => {
    const r = rig()
    r.step(0.1)
    Object.assign(r.pod, { place: { x: 1, y: 2, z: 3 }, look: { x: 1, y: 0, z: 0 }, cue: { place: { x: 5, y: 0, z: 0 } } })
    r.pod_carry()
    expect([r.pod.place, r.pod.look!.x, (r.pod.cue as { place: pod_lib.Vector }).place.x, r.pod_view.valid]).toEqual([{ x: 101, y: 2, z: 3 }, -1, 105, false])
    expect(lift('theatre_carry') + lift('carry_state')).toContain('\tpod_carry();\n')
  })
})

describe('its place in the engine', () => {
  it('steps after the radar, which designates first, and starts each flight afresh', () => {
    expect(source).toContain('radar_step(h); pod_step(h);')
    const reset = source.slice(source.indexOf('\nfunction reset_ownship(){'), source.indexOf('\n}\n', source.indexOf('\nfunction reset_ownship(){')))
    expect(reset).toContain('\tpod_fresh(); pod.laser.code=pod_lib.CODE; Object.assign(flir,flir_lib.fresh());')
  })
  it('hands its pod to an aircraft with its own cockpit, and steps what that asks for', () => {
    const asked = { sight: litening.fa18c['4'], laden: false, switch: 'on', shut: false, laser: 'safe', trigger: false, shown: true }
    const r = rig({ pit_station: { pod: () => asked } })
    r.step(0.1)
    expect([r.pod.power, r.pod_asked]).toEqual(['operating', asked])
    r.pit_station = {}; r.step(0.1)
    expect(r.pod.power).toBe('off')
    expect(lift('station_begin')).toContain('...(SURFACE&&{ pod:{ state:pod, world:pod_world, picture:pod_view.canvas, ready:()=>pod_view.ready, fix:pod_fix, steer:pod_steer } })')
  })
  it('tells it where the place steered to stands, with the target before the waypoint and none with neither', () => {
    const goal = { x: 1000 + 500, z: 2000 - 30000, elevation: 50 }
    const steer = (nav: State, place: State | null = goal) => rig({
      theatre: { frame: { altitude: (p: pod_lib.Vector) => p.y + (p.x ** 2 + p.z ** 2) / 12.742e6 } }, nav, navigate: { place: () => ({ x: 1000, z: 2000 }), goal: () => place },
    }).pod_steer()
    const at = { x: 500, z: -30000, y: expect.closeTo(50 - (30000 ** 2 + 500 ** 2) / 12.742e6, 6) } // at its own height over a sea that falls away
    expect([steer({ designation: null, steer: 'wypt' }), steer({ designation: {}, steer: '' })]).toEqual([at, at])
    expect([steer({ designation: null, steer: 'tcn' }), steer({ designation: null, steer: 'wypt' }, null)]).toEqual([null, null])
  })
  it("offers its cockpit the hands' keys first, once each, and leaves the game those it does not take", () => {
    const asked: string[] = [], bound: Record<string, string> = { acquire: 'Enter', 'sensor.left': 'Shift+BracketLeft', 'range.up': 'Minus', gear: 'KeyG' }
    const key = (ch: string, pit_station: unknown, playback = false) =>
      new Function('ch', 'pit_station', 'playback', 'key_of', `${/\nconst HAND_KEYS=[^\n]*/.exec(source)![0]} ${lift('station_key')} return station_key(ch);`)(ch, pit_station, playback, (action: string) => bound[action]) as boolean
    const station = { key: (action: string) => { asked.push(action); return action !== 'range.up' } }
    expect(['Enter', 'Shift+BracketLeft', 'Minus', 'KeyG'].map((ch) => key(ch, station))).toEqual([true, true, false, false])
    expect(asked).toEqual(['acquire', 'sensor.left', 'range.up'])
    expect([key('Enter', {}), key('Enter', null), key('Enter', station, true)]).toEqual([false, false, false])
    // asked where the keys are read, each of them behind the answer
    const keys = source.slice(source.indexOf('const taken=station_key(ch);'), source.indexOf('if(ch===key_of("map")) map_toggle(source);'))
    for (const action of ['acquire', 'radar.undesignate', 'sensor.forward', 'sensor.aft', 'sensor.left', 'sensor.right', 'tdc.designate']) expect(keys).toContain(`if(!taken&&ch===key_of("${action}")`)
    expect(keys).toContain('if(!taken&&(ch===key_of("range.up")||ch===key_of("range.down")))')
  })
  it("gives its cockpit the slew first, let go of too, and moves nothing of the game's where that takes it", () => {
    const run = (takes: boolean | null) => {
      const calls: unknown[] = [], hotas = { tdc: { x: 0, y: 0, slewed: 0 } }
      const slew = takes === null ? undefined : (x: number, y: number) => { calls.push(['station', x, y]); return takes }
      new Function('hotas', 'pit_station', 'calls', `let hud_priority=false; const glance=9, hsi_slew=()=>calls.push('hsi'), tdc_grid=()=>false, tdc_radar=()=>false, pod={}, pod_lib={}, tdc_flir=()=>false; ${lift('tdc_slew')} tdc_slew(1,-1,0.1); tdc_slew(0,0,0.1);`)(hotas, { slew }, calls)
      return [calls, hotas.tdc]
    }
    const thumb = { x: 0, y: 0, slewed: 9 } // the throttle's own control moves whoever has it
    expect(run(true)).toEqual([[['station', 1, -1], ['station', 0, 0]], thumb])
    expect(run(false)).toEqual([[['station', 1, -1], 'hsi', ['station', 0, 0]], thumb])
    expect(run(null)).toEqual([['hsi'], thumb])
  })
  it('is let go of while the TDC lines the helmet up', () => {
    const line = /\n[^\n]*if\(hmd\.mode==="fine"\)\{([^\n]*)\n/.exec(source)![1]
    const run = (mode: string) => { const calls: unknown[] = []; new Function('hmd', 'helmet', 'pod_lib', 'pod', 'pit_station', 'tdc_slew', 'x', 'y', 'dt', `if(hmd.mode==="fine"){${line.replace(/\/\/.*$/, '').replace(/\}\s*$/, '')}`)({ mode }, { nudge: () => calls.push('helmet') }, { slew: (_: unknown, x: number, y: number) => calls.push([x, y]) }, {}, null, () => calls.push('tdc'), 1, -1, 0.1); return calls }
    expect([run('fine'), run('')]).toEqual([['helmet', [0, 0]], ['tdc']])
  })
  it('draws its picture only where a display that shows it is drawn', () => {
    const shown = (view: string, o: { own?: boolean; left?: string; menu?: string; masked?: boolean } = {}) =>
      new Function('view', 'o', `const cfg={ view }, pod={ masked:!!o.masked }, pod_lib={ looks:()=>true }, pod_asked={ shown:true }, pit_station=o.own?{}:null, ddi_focus=()=>"right";
        const ddi_state={ left:{ page:o.left??"flir", menu:o.menu??"" }, right:{ page:"rdr", menu:"" } }; ${lift('pod_shown')} return pod_shown();`)(view, o) as boolean
    const views = ['cockpit', 'ddi', 'hud', 'chase', 'flypast', 'weapon']
    expect(views.map((view) => shown(view, { own: true }))).toEqual([true, true, false, false, false, false]) // an aircraft with its own cockpit
    expect(views.map((view) => shown(view))).toEqual([true, false, false, false, false, false]) // the F/A-18C, its page on the left, the display view on the right
    expect([shown('cockpit', { left: 'rdr' }), shown('cockpit', { menu: 'tac' }), shown('cockpit', { masked: true })]).toEqual([false, false, false])
  })
  it('lays the clouds over its picture from its own eye, with inputs the cloud shaders have', () => {
    const inputs = (name: string) => {
      const from = source.indexOf(`const ${name}=new THREE.ShaderMaterial(`), text = source.slice(from, source.indexOf('vertexShader', from))
      return Object.fromEntries([...text.matchAll(/\b(\w+):\{ ?value:(?:new THREE\.(\w+)\()?/g)].map(([, input, kind]) => [input, { value: kind ? new (THREE as State)[kind]() : null }]))
    }
    const cloud = inputs('cloud_mat'), acc = inputs('acc_mat'), comp = inputs('comp_mat'), drawn: unknown[] = [], finished: unknown[] = []
    let target: string | null = null
    const named = (name: string) => ({ name, texture: `${name} colour`, depthTexture: `${name} depth` })
    const view: State = { camera: { position: new THREE.Vector3(1, 2, 3), near: 7, far: 900 }, world: named('world'), past: named('past'), out: named('out'), march: { name: 'march', texture: ['march light', 'march range'] }, hist: [named('first'), named('second')],
      write: 0, valid: false, jitter: 0, view: new THREE.Matrix4().makeTranslation(4, 5, 6), inverse: new THREE.Matrix4(), previous: new THREE.Matrix4() }
    const lay = new Function('pod_view', 'cloud_mat', 'acc_mat', 'comp_mat', 'renderer', 'pod_finish', `const pod_picture={ SIDE:512 }, fs_scene="march", acc_scene="blend", mirror_copy_scene="copy", comp_scene="lay", fs_cam=null, mirror_copy={ uniforms:{ tMap:{ value:null } } }, _mirror_fog={ copy(){} }, scene={ fog:{ color:{ copy(){} } } };
      const cloud_active=()=>true, cloud_bend=()=>{}, cloud_history=()=>0.9, fog_toward=()=>{}, air_pass=()=>{}; ${lift('pod_clouds')} return pod_clouds;`)(
      view, { uniforms: cloud }, { uniforms: acc }, { uniforms: comp }, { setRenderTarget: (t: { name: string }) => { target = t.name }, render: (what: string) => drawn.push([what, target]) }, (texture: unknown) => finished.push(texture)) as () => void
    lay()
    expect(drawn).toEqual([['march', 'march'], ['blend', 'first'], ['copy', 'out'], ['lay', 'out']])
    expect([cloud.tDepth.value, acc.tDepth.value, comp.tDepthLow.value, comp.tDepthHigh.value]).toEqual(Array(4).fill('world depth'))
    expect([acc.uNear.value, acc.uFar.value, comp.uNear.value, comp.uFar.value]).toEqual([7, 900, 7, 900])
    expect([cloud.uCamPos.value.toArray(), acc.uCamPos.value.toArray(), acc.uPast.value]).toEqual([[1, 2, 3], [1, 2, 3], 0])
    lay() // the next picture blends into this one's clouds, from where the pod then stood
    expect([acc.tHist.value, acc.tPast.value, acc.uPast.value, acc.uHistValid.value, acc.uPrevVP.value.equals(view.view)]).toEqual(['first colour', 'world depth', 1, 1, true])
    expect(finished).toEqual(['out colour', 'out colour'])
  })
  it('draws heat in the pod\'s passes alone', () => {
    expect(source.match(/pod_picture\.heat\.value=/g)).toHaveLength(2)
    expect(lift('pod_frame')).toMatch(/try\{[^\n]*\n\tfinally\{ pod_picture\.heat\.value=0;/)
  })
})
