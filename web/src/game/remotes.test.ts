// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it } from 'vitest'
import { MISSILES } from './missiles'
import * as stores from './stores'
import { acmi, BOMB_KIND, channels, SPLASH_KIND, WRECK_KIND, type Recorded } from './acmi'
import { identify, recorded as aircraft_recorded } from './aircraft'
import { attitude, HOME, placed, point, settle, theatre } from './earth'
import { flown, KINDS } from './hang'
import { deaths, items, number, parse, released, scene } from './playback'
import * as views from './views'
import { measured } from './wreckage'

// Another player's jet in a match: what it is drawn with, and what it takes
// with it when it goes. engine.ts cannot be imported (WebGL at module scope),
// so the functions are lifted from its source and run against stand-ins.
// AIR_ENGINE_SOURCE points a negative control at a scratch copy of engine.ts.
const engine = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
function lift(name: string): string {
  const start = engine.indexOf(`\nfunction ${name}(`) + 1
  expect(start, name).toBeGreaterThan(0)
  const rest = engine.slice(start)
  const end = /\n(?=\S)/.exec(rest.slice(1))
  return end ? rest.slice(0, end.index + 1) : rest
}
const OCCUPANT = /\nconst OCCUPANT=[^\n]*\n/.exec(engine)?.[0] ?? ''
const JETS = /\nlet jets_every=[^\n]*\n/.exec(engine)?.[0] ?? ''
// whole lifts a function whose closing brace stands on a line of its own
function whole(name: string): string {
  const start = engine.indexOf(`\nfunction ${name}(`) + 1
  expect(start, name).toBeGreaterThan(0)
  return engine.slice(start, engine.indexOf('\n}\n', start) + 3)
}

class Material {
  disposed = 0
  constructor(public name: string) {}
  dispose() {
    this.disposed++
  }
}
// group is a jet as apply_model_to leaves it: meshes drawn with the fleet's
// shared materials, its own glow and burner clones, a gear lamp, and a painted
// part apply_livery cloned
function group() {
  const shared = new Material('shared'), glow = new Material('glow'), burner = new Material('burner'), lamp = new Material('lamp'), paint = new Material('paint')
  const meshes = [
    { isMesh: true, material: shared, userData: {} },
    { isMesh: true, material: glow, userData: {} },
    { isMesh: true, material: paint, userData: { liveried: true } },
    { isMesh: true, material: [shared, burner], userData: {} },
  ]
  const g = { visible: true, userData: { glow: [glow], burner: [burner], gearLamps: { landing: lamp } }, traverse: (f: (o: unknown) => void) => meshes.forEach(f) }
  return { g, shared, owned: [glow, burner, lamp, paint] }
}

describe('a jet that leaves the match', () => {
  it('disposes the materials it made for itself and none of the fleet’s', () => {
    const { g, shared, owned } = group()
    const remotes = new Map<number, unknown>([[3, { group: g }]])
    const removed: unknown[] = []
    new Function('remotes', 'scene', `const bandit = {}, audio_remote_drop = () => {}
      ${lift('jet_owned')}${lift('remote_drop')}\n remote_drop(3)`)(remotes, { remove: (o: unknown) => removed.push(o) })
    expect(removed).toEqual([g])
    expect(g.visible, 'hidden too: a round still holding it reads it gone').toBe(false)
    expect(owned.map((m) => m.disposed)).toEqual([1, 1, 1, 1])
    expect(shared.disposed, 'the fleet prototype’s, every other jet’s too').toBe(0)
  })
})

describe('a banner in the recording', () => {
  it('records at most the 80 characters the log keeps of a line, whatever raised it', () => {
    const recorded = new Function(`const cfg = { record: true }, playback = null, sim_time = 0, record_notices = []; let net_notice = '', net_notice_t = 0, notice_last = '', notice_at = 0
      ${lift('notice')}
      notice('x'.repeat(65536) + ': ENGAGED'); notice('LEFT'); return record_notices`)() as string[]
    expect(recorded).toEqual(['x'.repeat(80), 'LEFT'])
  })
})

describe("a remote jet's rails", () => {
  // world runs body with remote_for and remote_magazine over a match whose
  // roster grants slot 5 a two-heater loadout, the player's own magazine six
  const world = (body: string) =>
    new Function(
      'body',
      `const remotes = new Map(), stores_rounds = (lo) => lo.rounds, stores_amraams = (lo) => lo.radar, magazine = () => 6, update_rails = () => {}, rearm_order = () => {}
       const roster = new Map([[5, { rounds: [1, 2], radar: [1, 2, 3] }]])
       const remote_racks = (st, slot) => { if (roster.has(slot) && !st.loadout) st.loadout = roster.get(slot) }
       const bandit = { group: { visible: false }, msl: 1, amraam: 0, loadout: { rounds: [1, 2, 3, 4, 5, 6, 7, 8] }, order: ['9m'], struck: 40, spent: 300, mechanisms: { nose: 1 }, rounds: 0 }
       const make_state = () => ({}), make_jet = () => ({ visible: false, traverse: () => {}, userData: {} }), scene = { add: () => {}, remove: () => {} }, model_active = false, apply_model_to = () => {}
       const THREE = { Vector3: class {} }, ownship = { own: true }, audio_remote_drop = () => {}, jet_owned = () => []
       const STANDARD = 'fa18c', net = { kinds: new Map([[5, 'other']]) }, jet_dress = (g, named) => { g.userData.named = named }
       ${OCCUPANT}${JETS}${lift('remote_dress')}${lift('jets_refresh')}${lift('jets_all')}${lift('jets_other')}${lift('remote_magazine')}${lift('remote_for')}${lift('remote_drop')}
       ${body}`
    )() as Record<string, unknown>

  it('are his own loadout’s when he respawns, not the player’s', () => {
    const respawn = /\n\t\telse \{ const st=remotes\.get\(slot\); if\(st\)\{ remote_racks\(st,slot\); st\.msl=[^\n]*\n/.exec(engine)?.[0] ?? ''
    expect(respawn).not.toBe('')
    const st = world(`const st = remote_for(5); st.msl = 0; st.amraam = 0; const slot = 5; ${respawn.trim().replace(/^else /, '')}\n return st`)
    expect([st.msl, st.amraam]).toEqual([2, 3])
  })

  it('are walked with every jet in the match: one that joins at once, none that has left', () => {
    expect(JETS).not.toBe('')
    const seen = world(`const n = () => [jets_all().length, jets_other().length]; const at = [n()]
      const a = remote_for(5); at.push(n()); const b = remote_for(6); at.push(n()); remote_drop(6); at.push(n())
      return { at, other: jets_other().includes(a) && !jets_other().includes(b) && !jets_other().includes(ownship) }`)
    expect(seen).toEqual({ at: [[2, 1], [2, 1], [3, 2], [2, 1]], other: true })
  })

  it('start fresh on the bandit’s state, with nothing of the last pilot who flew it', () => {
    const st = world(`return remote_for(5)`)
    expect(st.loadout).toEqual({ rounds: [1, 2], radar: [1, 2, 3] }) // the roster's grant, and no jettison from the last loadout
    expect(st.msl).toBe(2)
    expect([st.struck, st.spent, st.order, st.mechanisms]).toEqual([undefined, undefined, undefined, undefined])
    expect([st.aircraft, world(`return remote_for(6)`).aircraft]).toEqual(['other', 'fa18c']) // the roster's, and the standard one where it names none
  })

  // The bandit's single-player belt ran dry after 5.8 s of trigger, and the
  // remote flying it drew no tracers for the rest of the match.
  it('draw his tracers with no belt of the single player’s, however long the last one fired', () => {
    const st = world(`return remote_for(5)`)
    expect(st.rounds).toBeUndefined()
    const fire_gun = lift('fire_gun')
    expect(fire_gun).toContain('if(st.rounds!==undefined && st.rounds<=0) return 0;') // undefined is a gun with no count
  })
})

// The weapon view (#263): the camera rides one of the pilot's own weapons in
// flight, the foremost first (#312), looking at what it guides on; a weapon that goes is
// held in view, then the next is taken up or the view goes back.
describe('the weapon view', () => {
  const FOX3 = /\n\tcase "fox3":[\s\S]*?\n\t\tbreak;/.exec(engine)?.[0] ?? '' // net_event's case for a radar round's launch
  const line = (fragment: string) => {
    const found = engine.split('\n').filter((l) => l.includes(fragment))
    expect(found, fragment).toHaveLength(1)
    return found[0]
  }
  type Round = Record<string, unknown>
  type Rig = {
    zoom: (fov: number) => void
    press: () => void
    frame: (t: number) => void
    note: (t: number) => void
    darts: () => Round[]
    watched: () => number
    flying: () => { key: string; age: number; aim: unknown; name?: string; track?: unknown; forecast?: unknown }[]
    replay: (list: Round[]) => void
    seek: () => void
    stale: () => void
    turn: () => void
    fired: (key: string, track: unknown) => void
    fox3: (e: Record<string, unknown>, track: unknown) => void
    designated: () => string[]
    crash: (t: number) => void
    time: (t: number) => void
    forecasts: () => number
    predicted: () => unknown[][]
    state: () => { view: string; watch: string | null; ended: number | null; notices: string[]; saved: unknown[]; looked: number[][]; eyes: number[][] }
  }
  // rig lifts the view's engine half with the real views.ts beneath it: the
  // single player's rounds, or a match's darts, and the view it starts in.
  // fire is the fire control's half (#309): the radar's trackfiles by id, as
  // radar_target and filed carry them to now, and the forecast a round flown
  // out answers, which it records.
  // stale names files the radar has let go a scan frame, which filed still carries; silent is the radar off.
  // owed is slow motion's: the seconds the rounds have yet to step, which it draws them on by.
  type Fire = { files?: Record<string, Round>; predict?: (round: Round, track: Round) => Round | null; stale?: string[]; silent?: boolean; owed?: number }
  const rig = (missiles: Round[], view = 'hud', darts: Round[] = [], cfg: Record<string, unknown> = {}, jets: Record<number, Round> = {}, fire: Fire = {}): Rig =>
    new Function(
      'views',
      'missiles',
      'darts',
      'view',
      'saved_cfg',
      'jets',
      'fire',
      `const { follow, newer, foremost, retake, vantage, watch_on, anchored } = views
       const D2R=Math.PI/180, view_field=()=>45
       const files=fire.files||{}, predicted=[], RADAR={ silent:()=>!!fire.silent }
       const radar_target=(id)=>(fire.stale||[]).includes(String(id))?null:files[id]||null, filed=(id)=>files[id]||null
       const round_predict=(round,track)=>{ predicted.push([round.time,track.position]); return fire.predict?fire.predict(round,track):null; }
       const lost=()=>crash_t>0, search_target=()=>null, slowed=()=>fire.owed!==undefined, missile_acc=fire.owed||0
       const remotes=new Map(Object.entries(jets).map(([slot,jet])=>[Number(slot),jet])), bandit={ group:{ visible:true } }, ownship={ group:{ visible:true } }
       let sim_time=0, playback=null, playback_weapons=[], hist_valid=true, crash_t=0
       const MULTIPLAYER=darts.length>0, net=MULTIPLAYER?{ slot:3, darts, dartsAt:performance.now() }:null
       const theatre={ inward:null }, earth_point=(r,p)=>p, earth_vector=(r,v)=>v
       const cfg={ view, ...saved_cfg }, notices=[], saved=[], looked=[], eyes=[]
       const on_config=(p)=>saved.push(p), notice=(t)=>notices.push(t), translate=(t)=>t, view_note=()=>{}
       const set_view=(v)=>{ if(v!=="weapon") watch=null; cfg.view=v; }
       const camera={ fov:45, position:{ x:0, y:0, z:0, set(x,y,z){ eyes.push([x,y,z]); this.x=x; this.y=y; this.z=z; return this; } }, up:{ set(){} }, lookAt:(x,y,z)=>looked.push([x,y,z]) }
       const words_of=(words,radar)=>words||{ name:radar?'AIM-120C':'AIM-9M' }, round_words=()=>undefined, amraam_departure=()=>({})
       const camera_floor=(p)=>p, drifted=(t)=>({ ...t.bloom })
       ${line('let watch=null, rewatch=false;')}
       ${line('const dart_seen=new Map();')}
       ${line('const decoyed=new WeakMap();')}
       ${line('const CHAFF_HELD=')}
       ${line('const dart_fired=new Map();')}
       ${line('const forecasts=new Map(), FORECAST=')}
       ${line('const LEAVING=')}
       ${line('const dart_leaves=new Map();')}
       ${line('let weapon_sight=null;')}
       ${line('let forecast_turn=0, forecast_made=')}
       ${['dart_key', 'dart_note', 'watched_dart', 'weapon_aim', 'on_chaff', 'tracked', 'forecast', 'dart_shift', 'dart_loose', 'weapons_flying', 'weapon_press', 'weapon_camera', 'weapon_look'].map(lift).join('\n')}
       return { press:()=>weapon_press("key"), frame:(t)=>{ sim_time=t; weapon_camera(); }, note:(t)=>{ sim_time=t; dart_note(); },
         flying:()=>weapons_flying(),
         darts:()=>net.darts, watched:()=>watched_dart(), replay:(list)=>{ playback={}; playback_weapons=list; }, seek:()=>{ rewatch=!!watch; }, stale:()=>{ net.dartsAt=performance.now()-1500; },
         zoom:(fov)=>{ camera.fov=fov; weapon_look(); }, turn:()=>{ forecast_turn++; }, fired:(key,track)=>dart_fired.set(key,{ track, at:sim_time }), fox3:(e,track)=>{ const slot=net.slot, cheat=()=>false, audio_launch=()=>{}, update_rails=()=>{}, fired_on=()=>track, ownship={ amraam:1 }; switch(e.kind){ ${FOX3} } }, crash:(t)=>{ crash_t=t; }, time:(t)=>{ sim_time=t; }, forecasts:()=>forecasts.size, predicted:()=>predicted, designated:()=>[...dart_fired.keys()],
         state:()=>({ view:cfg.view, watch:watch&&watch.key, ended:watch&&watch.ended, notices, saved, looked, eyes }) }`
    )(views, missiles, darts, view, cfg, jets, fire) as Rig
  const bandit = { pos: { x: 5000, y: 3000, z: 0 }, velx: -200, vely: 0, velz: 0, group: { visible: true } }
  const heater = (flew: number, extra: Round = {}): Round => ({ active: true, enemy: false, kind: '9m', record: MISSILES['9m'], flew, px: 0, py: 3000, pz: 0, vx: 300, vy: 0, vz: 0, target: bandit, loose: false, blind: 0, ...extra })

  it("rides the oldest of the pilot's own rounds, never the bandit's", () => {
    const r = rig([heater(1), heater(4), heater(9, { enemy: true })])
    r.press()
    expect(r.state()).toMatchObject({ view: 'weapon', watch: 'm1' })
  })
  it('rides a round where slow motion draws it, on from its last step', () => {
    const eye = (owed?: number) => {
      const r = rig([heater(2, { target: null })], 'hud', [], {}, {}, { owed })
      r.press()
      r.frame(10)
      return r.state().eyes[0]
    }
    const [x, y, z] = eye()
    expect(eye(0.012)).toEqual([expect.closeTo(x + 300 * 0.012, 9), y, z])
  })
  it('steps to the next newer on the key again, round to the oldest', () => {
    const r = rig([heater(1), heater(4), heater(2)])
    r.press()
    r.press()
    expect(r.state().watch).toBe('m2')
    r.press()
    r.press()
    expect(r.state().watch).toBe('m1')
  })
  it('says so and stays with none in flight', () => {
    const r = rig([heater(3, { enemy: true }), heater(2, { active: false })], 'chase')
    r.press()
    expect(r.state()).toMatchObject({ view: 'chase', watch: null, notices: ['NO WEAPON IN FLIGHT'] })
  })
  it('looks at its target, or the flare that drew it, or along its path', () => {
    const aim = (m: Round) => rig([m]).flying()[0].aim
    expect(aim(heater(1))).toEqual({ x: 5000, y: 3000, z: 0 })
    expect(aim(heater(1, { blind: 1.2, lx: 4000, ly: 2900, lz: 10 }))).toEqual({ x: 4000, y: 2900, z: 10 })
    expect(aim(heater(1, { loose: true }))).toBeNull()
    expect(aim(heater(1, { target: { ...bandit, group: { visible: false } } }))).toBeNull()
  })
  it("looks at the chaff an AMRAAM took for the cloud's hold, from the time the view sees it take it", () => {
    const target = { ...bandit, bloom: { x: 4900, y: 2950, z: 0 } }
    const amraam = { ...heater(3), kind: '120c', record: MISSILES['120c'], target, took: 1 }
    const r = rig([amraam])
    expect(r.flying()[0].aim).toEqual(bandit.pos) // a cloud taken before the view looked is history
    amraam.took = 2
    expect(r.flying()[0].aim).toEqual(target.bloom)
  })
  it('holds where a round went, then goes back to the view it came from', () => {
    const m = heater(2)
    const r = rig([m], 'cockpit')
    r.press()
    r.frame(10)
    m.active = false
    r.frame(11)
    expect(r.state()).toMatchObject({ view: 'weapon', watch: 'm0', ended: 11 })
    r.frame(15.9)
    expect(r.state().view).toBe('weapon')
    r.frame(16)
    expect(r.state()).toMatchObject({ view: 'cockpit', watch: null })
  })
  it('takes up the oldest still flying once the hold is over', () => {
    const first = heater(5), second = heater(1)
    const r = rig([first, second])
    r.press()
    r.frame(1)
    first.active = false
    r.frame(2)
    r.frame(7)
    expect(r.state()).toMatchObject({ view: 'weapon', watch: 'm1', ended: null })
  })
  // One camera (#315): behind the round and above its line, whatever a config
  // saved before it chose, and nothing saved.
  it('stands behind the round, above its line, looking at the bandit', () => {
    for (const saved of [{}, { vantage: 'weapon' }, { vantage: 'target' }]) {
      const r = rig([heater(1)], 'hud', [], saved)
      r.press()
      r.frame(1)
      expect(r.state().eyes[0]).toEqual([-25, 3002.5, 0])
      expect(r.state().looked[0]).toEqual([5000, 3000, 0])
      expect(r.state().saved).toEqual([])
    }
  })
  // The zoom from behind (#308): the camera turns toward the round by the field
  // it has against the view's 45 degrees at 1x, so the round keeps its place on
  // the screen; aimed again once the frame has set the field.
  it('zooms about the round from behind it, by the field the camera has', () => {
    const r = rig([heater(1)])
    r.press()
    r.frame(1)
    expect(r.state().looked[0]).toEqual([5000, 3000, 0]) // at 1x, the composition: the bandit ahead
    const eye = [-25, 3002.5, 0], round = [0, 3000, 0]
    const angle = (look: number[]) => {
      const u = look.map((v, i) => v - eye[i]), w = round.map((v, i) => v - eye[i])
      return Math.acos(u.reduce((sum, v, i) => sum + v * w[i], 0) / (Math.hypot(...u) * Math.hypot(...w)))
    }
    const off = angle([5000, 3000, 0]), D = Math.PI / 180
    for (const z of [2, 4]) {
      r.zoom(45 / z)
      const look = r.state().looked[r.state().looked.length - 1]
      expect(Math.tan(angle(look)) / Math.tan((22.5 / z) * D), `zoom ${z}`).toBeCloseTo(Math.tan(off) / Math.tan(22.5 * D), 6)
      expect(look[2]).toBeCloseTo(0, 9)
    }
  })
  it('aims the weapon view again once the frame has set its field', () => {
    const lines = engine.split('\n'), field = lines.findIndex((l) => l.includes('const fov=view_field()/view_zoom;'))
    expect(field, 'the frame sets the field from the view and the zoom').toBeGreaterThan(-1)
    expect(lines[field + 1]).toContain('if(running&&cfg.view==="weapon") weapon_look();')
  })
  // The endgame (#315): the camera stays behind the round to the burst, the
  // round in frame and the zoom held on it, where it moved onto the nose before.
  it('stays behind the round in the last seconds before it arrives', () => {
    const near = { ...bandit, pos: { x: 600, y: 3000, z: 0 }, velx: 0 } // two seconds off at 300 m/s
    const r = rig([heater(1, { target: near })])
    r.press()
    r.frame(1)
    expect(r.state().eyes[0]).toEqual([-25, 3002.5, 0])
    r.zoom(45 / 4)
    expect(r.state().looked[1][1]).toBeLessThan(3000) // turned down toward the round, not straight ahead
  })
  // What the cockpit knows of its rounds (#309): the radar's trackfile of the
  // jet each was fired at, and for an AIM-120 the fire control's forecast,
  // never its seeker's state nor a decoy it has taken.
  const file = { position: { x: 5100, y: 2990, z: 30 }, velocity: { x: -190, y: 0, z: 0 } } // the trackfile, a little off the jet's truth
  const amraam = (extra: Round = {}): Round => ({ ...heater(3), kind: '120c', record: MISSILES['120c'], track: 'bandit', ...extra })
  const forecasting = { files: { bandit: file }, predict: () => ({ active: 12.3, impact: 40 }) }
  it("names each round, and marks only the radar's file on the jet it was fired at", () => {
    const first = (m: Round, fire: Fire = forecasting) => rig([m], 'hud', [], {}, {}, fire).flying()[0]
    expect(first(heater(1))).toMatchObject({ name: 'AIM-9M', track: null, forecast: null }) // fired with the radar on nothing
    expect(first(heater(1, { track: 'bandit' }))).toMatchObject({ name: 'AIM-9M', track: file.position, forecast: null }) // a 9M tells the cockpit nothing
    expect(first(amraam())).toMatchObject({ name: 'AIM-120C', track: file.position, forecast: { active: 12.3, impact: 40 } })
    expect(first(amraam(), { predict: forecasting.predict })).toMatchObject({ track: null, forecast: null }) // the radar holds no file on him
    expect(first(amraam({ phase: 3 }))).toMatchObject({ track: file.position, forecast: { active: 12.3, impact: 40 } }) // its seeker lost: the cockpit cannot know
    const bloom = { x: 4900, y: 2950, z: 0 }
    const cloud = amraam({ phase: 1, target: { ...bandit, bloom }, took: 0 })
    const r = rig([cloud], 'hud', [], {}, {}, forecasting)
    r.flying()
    cloud.took = 1
    expect(r.flying()[0]).toMatchObject({ aim: bloom, track: file.position }) // the camera follows the cloud; the box stays on the file
  })
  it("marks nothing while the radar is silent or has let the jet's file go, and forecasts nothing from it", () => {
    for (const fire of [{ ...forecasting, silent: true }, { ...forecasting, stale: ['bandit'] }]) {
      const r = rig([amraam()], 'hud', [], {}, {}, fire)
      expect(r.flying()[0]).toMatchObject({ track: null, forecast: null })
      expect(r.predicted()).toEqual([])
    }
  })
  it('shows nothing of the fire control once the jet is lost', () => {
    const r = rig([amraam()], 'hud', [], {}, {}, forecasting)
    expect(r.flying()[0].forecast).not.toBeNull()
    r.crash(1)
    expect(r.flying()[0]).toMatchObject({ track: null, forecast: null })
    expect(r.forecasts()).toBe(0)
  })
  it('enters on the oldest round still expected to arrive, past one the fire control forecasts a miss for (#312)', () => {
    const r = rig([amraam({ flew: 30 }), amraam({ flew: 10 })], 'hud', [], {}, {}, { files: forecasting.files, predict: (round) => ({ active: 0, impact: (round.time as number) > 20 ? -1 : 20 }) })
    r.flying()
    r.turn()
    expect(r.flying().map((f) => f.forecast)).toEqual([{ active: 0, impact: -1 }, { active: 0, impact: 20 }]) // one forecast a frame
    r.press()
    expect(r.state()).toMatchObject({ view: 'weapon', watch: 'm1' })
  })
  it('forecasts afresh each half second of flight, and counts the last forecast down once the radar loses him', () => {
    const m = amraam({ flew: 3 }), files: Record<string, Round> = { bandit: file }
    let made = 0
    const r = rig([m], 'hud', [], {}, {}, { files, predict: () => ({ active: 12.5 + made++, impact: made > 1 ? -1 : 40 }) })
    expect(r.flying()[0].forecast).toEqual({ active: 12.5, impact: 40 })
    r.turn()
    m.flew = 3.25
    expect(r.flying()[0].forecast).toEqual({ active: 12.25, impact: 39.75 }) // not half a second on: the forecast counted down
    expect(r.predicted()).toHaveLength(1)
    r.turn()
    m.flew = 3.5
    expect(r.flying()[0].forecast).toEqual({ active: 13.5, impact: -1 }) // forecast afresh; -1, never, stands
    expect(r.predicted()).toEqual([[3, file.position], [3.5, file.position]])
    delete files.bandit
    r.turn()
    m.flew = 9.5
    expect(r.flying()[0].forecast).toEqual({ active: 7.5, impact: -1 })
    m.flew = 30
    expect(r.flying()[0].forecast).toEqual({ active: 0, impact: -1 })
    expect(r.predicted()).toHaveLength(2)
  })
  it('has each forecast made from where that round was launched, and not the one in the slot before it', () => {
    const m = amraam({ flew: 0, py: 3000 }), asked: unknown[] = []
    const r = rig([m], 'hud', [], {}, {}, { files: { bandit: file }, predict: (round) => (asked.push((round.launch as { y: number }).y), { active: 5, impact: 20 }) })
    for (const [flew, py] of [[0, 3000], [30, 9000], [0, 5000], [2, 5200]]) {
      Object.assign(m, { flew, py })
      r.flying()
      r.turn()
    }
    expect(asked).toEqual([3000, 3000, 5000, 5000])
  })
  it('makes one forecast a frame, and drops a forecast that was another round\'s', () => {
    const one = amraam({ flew: 2 }), two = amraam({ flew: 2 })
    const r = rig([one, two], 'hud', [], {}, {}, forecasting)
    expect(r.flying().map((f) => f.forecast)).toEqual([{ active: 12.3, impact: 40 }, null])
    r.turn()
    expect(r.flying().map((f) => f.forecast)).toEqual([{ active: 12.3, impact: 40 }, { active: 12.3, impact: 40 }])
    const lone = amraam({ flew: 20 }), files: Record<string, Round> = { bandit: file }
    const later = rig([lone], 'hud', [], {}, {}, { files, predict: forecasting.predict })
    later.flying()
    delete files.bandit
    lone.flew = 1 // a fresh round in the slot
    expect(later.flying()[0].forecast).toBeNull()
  })
  it('keeps the forecasts current every frame, in whatever view, so a round first watched after its file went still counts down', () => {
    const ran = new Function(`let forecast_turn=0, listed=0; const cfg={ view:"hud" }, weapons_flying=()=>listed++;
       ${lift('forecast_frame')}
       forecast_frame(); const hud=[forecast_turn, listed]; cfg.view="weapon"; forecast_frame();
       return [hud, [forecast_turn, listed]]`)()
    expect(ran).toEqual([[1, 1], [2, 1]]) // the weapon view lists them itself as it frames the round
    expect(engine).toContain('if(!game_paused) forecast_frame();')
  })
  it('forgets the forecast of a round gone five seconds', () => {
    const m = amraam()
    const r = rig([m], 'hud', [], {}, {}, forecasting)
    r.flying()
    m.active = false
    r.time(5)
    r.flying()
    expect(r.forecasts()).toBe(1)
    r.time(5.1)
    r.flying()
    expect(r.forecasts()).toBe(0)
  })
  // A lost AIM-120, or one spent and falling (#302), guides on nothing: the
  // view follows its path down rather than looking at the jet it was fired at.
  it('looks along the path of an AIM-120 that is lost or spent, and of a dart whose seeker is', () => {
    expect(rig([{ ...heater(3), kind: '120c', record: MISSILES['120c'], phase: 3 }]).flying()[0].aim).toBeNull()
    const jet = { pos: { x: 9000, y: 3100, z: 50 }, velx: -250, vely: 0, velz: 5, group: { visible: true } }
    const dart = { position: [0, 3000, 0], velocity: [300, 0, 0], shooter: 3, radar: true, number: 7, target: 5, seeker: 3, chaff: false, spent: true }
    expect(rig([], 'hud', [dart], {}, { 5: jet }).flying()[0]).toMatchObject({ aim: null })
  })
  // heard runs a match's warning receiver over the darts and answers the
  // seekers it hands the set.
  function heard(darts: Record<string, unknown>[]) {
    const seen = { seekers: [] as { id: string }[] }
    new Function('darts', 'seen', `const MULTIPLAYER=true, running=true, presenting=false, net={ slot:2, darts, emitters:new Map() }, remotes=new Map(), lost=()=>false;
       const ownship={ pos:{ x:0, y:3000, z:0 } }, theatre={ inward:null, frame:{ altitude:(p)=>p.y } }, earth_point=(r,p)=>p, earth_vector=(r,v)=>v, ships_heard=()=>[], ship_radars=()=>[];
       const RWR={ step:(dt,own,emitters,random,seekers)=>{ seen.seekers=seekers; return { fresh:0 }; } };
       let rwr_fresh=0;
       ${lift('rwr_step')}
       rwr_step(1/60);`)(darts, seen)
    return seen.seekers.map((s) => s.id)
  }
  it('answers no spent dart on the warning receiver (#302): its seeker is dead', () => {
    const inbound = { position: [6000, 3000, 0], velocity: [-700, 0, 0], shooter: 7, radar: true, spent: false }
    expect(heard([{ ...inbound, number: 1 }, { ...inbound, number: 2, spent: true }])).toEqual(['m1'])
  })
  // burst runs net_event over the events and answers the bursts it drew.
  function burst(events: Record<string, unknown>[]) {
    const seen: number[][] = []
    new Function('events', 'seen', `const net={ slot:2 }, remotes=new Map();
       const theatre_point=(p)=>({ x:p.x+1, y:p.y, z:p.z }), explosion_at=(x,y,z)=>seen.push([x,y,z]);
       ${lift('net_event')}
       for(const e of events) net_event(e);`)(events, seen)
    return seen
  }
  it("bursts another's spent 9M where the server's round was, and not our own, whose visual bursts itself (#302)", () => {
    expect(burst([{ kind: 'destruct', slot: 7, position: [10, 20, 30] }])).toEqual([[11, 20, 30]]) // the server's frame, into the engine's
    expect(burst([{ kind: 'destruct', slot: 2, position: [10, 20, 30] }])).toEqual([])
    expect(burst([{ kind: 'destruct', slot: 7 }])).toEqual([])
  })
  it("looks at the jet the server names for a match's own AMRAAM, and at nothing on chaff or a jet unseen", () => {
    const dart = (extra: Round) => ({ position: [0, 3000, 0], velocity: [300, 0, 0], shooter: 3, radar: true, number: 7, target: 5, seeker: 2, chaff: false, ...extra })
    const jet = { pos: { x: 9000, y: 3100, z: 50 }, velx: -250, vely: 0, velz: 5, group: { visible: true } }
    const first = (extra: Round, jets: Record<number, Round> = { 5: jet }) => rig([], 'hud', [dart(extra)], {}, jets).flying()[0]
    expect(first({})).toMatchObject({ key: 'd7', aim: { x: 9000, y: 3100, z: 50 }, name: 'AIM-120C' })
    expect(first({ chaff: true, seeker: 1 })).toMatchObject({ aim: null })
    expect(first({}, { 5: { ...jet, group: { visible: false } } })).toMatchObject({ aim: null })
    expect(first({ target: -1, seeker: 0 })).toMatchObject({ aim: null })
  })
  it("marks and forecasts a match's own AMRAAM on the file our fox3 says it was fired on, whatever the server's round goes for", () => {
    const dart = { position: [0, 3000, 0], velocity: [300, 0, 0], shooter: 3, radar: true, number: 7, target: 5, seeker: 2, chaff: true }
    const jet = { pos: { x: 9000, y: 3100, z: 50 }, velx: -250, vely: 0, velz: 5, group: { visible: true } }
    const r = rig([], 'hud', [dart], {}, { 5: jet }, { files: { 5: file }, predict: forecasting.predict })
    expect(r.flying()[0]).toMatchObject({ track: null, forecast: null }) // no fox3 heard for it: fired on nothing the cockpit knows
    r.fired('d7', 5)
    r.turn()
    expect(r.flying()[0]).toMatchObject({ aim: null, track: file.position, forecast: { active: 12.3, impact: 40 } }) // on a cloud: the box stays on the file
    const visual = rig([], 'hud', [dart], {}, { 5: jet }, { files: { 5: file }, predict: forecasting.predict })
    visual.fired('d7', null)
    expect(visual.flying()[0]).toMatchObject({ track: null, forecast: null })
  })
  it("files our fox3's trackfile under the round's dart, whose number is the launch count's low 16 bits, past 65,535 launches", () => {
    expect(FOX3).not.toBe('')
    const dart = { position: [0, 3000, 0], velocity: [300, 0, 0], shooter: 3, radar: true, number: 7, target: 5, seeker: 2, chaff: true }
    const jet = { pos: { x: 9000, y: 3100, z: 50 }, velx: -250, vely: 0, velz: 5, group: { visible: true } }
    const r = rig([], 'hud', [dart], {}, { 5: jet }, { files: { 5: file }, predict: forecasting.predict })
    r.fox3({ kind: 'fox3', slot: 3, target: 5, number: 65536 * 3 + 7 }, 5)
    r.fox3({ kind: 'fox3', slot: 3, target: 5, number: 'x' }, 5) // no number: filed under none
    expect(r.designated()).toEqual(['d7'])
    r.turn()
    expect(r.flying()[0]).toMatchObject({ track: file.position, forecast: { active: 12.3, impact: 40 } })
  })
  it('forgets the file a round was fired on five seconds after the server last flew it, or never did', () => {
    const dart = { position: [0, 3000, 0], velocity: [300, 0, 0], shooter: 3, radar: true, number: 7, target: 5, seeker: 0 }
    const r = rig([], 'hud', [dart])
    r.fired('d7', 5)
    r.fired('d8', 5) // refused: the server never flies it
    r.note(0)
    r.note(3)
    r.stale() // the server stops sending: d7 is gone
    r.note(5)
    expect(r.designated()).toEqual(['d7', 'd8'])
    r.note(5.1)
    expect(r.designated()).toEqual(['d7']) // flown until 3 s
    r.note(8.1)
    expect(r.designated()).toEqual([])
  })
  it("captions the round with the fire control's countdown and boxes the radar's file with its range, while it flies", () => {
    const drawn = new Function(
      'views',
      `const { countdown, spent } = views
       const texts=[], boxes=[], projected=[]
       const hctx={ save(){}, restore(){}, setLineDash(){}, strokeRect:(x,y,w,h)=>boxes.push([x,y,w,h]), fillText:(t)=>texts.push(t) }
       const THREE={ Vector3: class { set(x,y,z){ this.x=x; this.y=y; this.z=z; return this; } } }
       const proj_point=(v,out)=>{ projected.push([v.x,v.y,v.z]); return v.x>0?(out[0]=400,out[1]=300,out):null; }
       const GR="#0f0", HW=800, HH=600, translate=(t)=>"<"+t+">"
       let watch={ key:"m0", age:75.6, position:{ x:0, y:3000, z:0 }, velocity:{ x:300, y:0, z:0 }, aim:{ x:900, y:2950, z:0 }, track:{ x:3704, y:3000, z:0 }, forecast:{ active:0, impact:11.2 }, name:"AIM-120C", ended:null, back:"hud" }
       ${line('const _weapon_aim=')}
       ${lift('weapon_overlay')}
       const take=()=>{ weapon_overlay(); const seen={ texts:[...texts], boxes:[...boxes] }; texts.length=0; boxes.length=0; return seen; }
       const flying=take()
       watch={ ...watch, track:null, forecast:{ active:6.1, impact:30 }, age:4 }; const blind=take()
       watch={ ...watch, forecast:{ active:0, impact:0 } }; const arrived=take()
       watch={ ...watch, forecast:null, name:"AIM-9M" }; const heater=take()
       watch={ ...watch, age:20.2 }; const burnt=take()
       watch={ ...watch, name:"AIM-120C", age:99.9, forecast:{ active:0, impact:0.4 } }; const last=take()
       watch={ ...watch, age:100 }; const flat=take()
       watch={ ...watch, ended:3 }; const gone=take()
       return { flying, blind, arrived, heater, burnt, last, flat, gone, projected }`
    )(views)
    expect(drawn.flying).toEqual({ texts: ['2.0 NM', 'AIM-120C · 1:15 · 12 TTG'], boxes: [[386, 286, 28, 28]] })
    expect(drawn.projected).toEqual([[3704, 3000, 0]]) // the box rides the radar's file, never the chaff the round took
    expect(drawn.blind).toEqual({ texts: ['AIM-120C · 0:04 · 7 ACT'], boxes: [] }) // the radar has lost him: the countdown runs on
    expect(drawn.arrived).toEqual({ texts: ['AIM-120C · 0:04'], boxes: [] })
    expect(drawn.heater).toEqual({ texts: ['AIM-9M · 0:04'], boxes: [] })
    expect(drawn.burnt).toEqual({ texts: ['AIM-9M · 0:20 · <SPENT>'], boxes: [] }) // its 20 s life flown: the pilot knows it falls harmless (#310)
    expect(drawn.last).toEqual({ texts: ['AIM-120C · 1:39 · 1 TTG'], boxes: [] })
    expect(drawn.flat).toEqual({ texts: ['AIM-120C · 1:40 · <SPENT>'], boxes: [] }) // its battery flown, whatever the last forecast said
    expect(drawn.gone).toEqual({ texts: [], boxes: [] })
    expect(engine).toContain('\tif(cfg.view==="weapon") weapon_overlay();\n\tif(cfg.view!=="hud" && cfg.view!=="cockpit"){ return; }')
  })
  it("rides a match's own AMRAAMs from their darts, and none of another's", () => {
    const dart = (number: number, shooter: number, radar = true) => ({ position: [0, 3000, 0], velocity: [300, 0, 0], shooter, radar, number })
    const r = rig([], 'hud', [dart(7, 3), dart(8, 5), dart(9, 3, false)])
    const list = r.flying()
    expect(list.map((f) => f.key)).toEqual(['d7']) // his 9M flies its own local visual, which the rounds give
    expect(list[0].aim).toBeNull()
  })
  // The server keeps the round the view rides among the six darts it sends
  // (#285), so each input sample names it; nothing else is named.
  it('names the AMRAAM it rides to the server, and only that', () => {
    const dart = (number: number) => ({ position: [0, 3000, 0], velocity: [300, 0, 0], shooter: 3, radar: true, number })
    const r = rig([heater(9)], 'hud', [dart(12), dart(9)])
    expect(r.watched()).toBe(-1)
    r.press() // the heater is older: a local round, which the server never sends
    expect([r.state().watch, r.watched()]).toEqual(['m0', -1])
    r.press()
    expect([r.state().watch, r.watched()]).toEqual(['d9', 9])
    expect(lift('net_frame')).toContain('watched:watched_dart(), release:bomb_owed??undefined, lasing:lasing_spot() };')
  })
  it("enters on a match's oldest AMRAAM by its launch, though the server sends the nearest first", () => {
    const dart = (number: number) => ({ position: [0, 3000, 0], velocity: [300, 0, 0], shooter: 3, radar: true, number })
    const r = rig([], 'hud', [dart(12), dart(9), dart(10)])
    r.press()
    expect(r.state().watch).toBe('d9')
    const wrapped = rig([], 'hud', [dart(3), dart(65534)]) // the launch count's low 16 bits, gone round
    wrapped.press()
    expect(wrapped.state().watch).toBe('d65534')
  })
  // Its age runs from its first dart, which every frame of a match notes, not
  // from the press that first asked: a round thirty seconds out is older than
  // a heater fired since, and one the six-dart set leaves out a moment keeps it.
  it("ages a match's AMRAAM from its first dart, not from the press", () => {
    const amraam = { position: [0, 3000, 0], velocity: [300, 0, 0], shooter: 3, radar: true, number: 4 }
    const r = rig([heater(2)], 'hud', [amraam])
    r.note(0)
    r.note(30)
    r.press()
    expect(r.state().watch).toBe('d4')
    const darts = r.darts()
    darts.length = 0 // left out of the set
    r.note(33)
    darts.push(amraam)
    r.note(34)
    expect(r.flying().find((f) => f.key === 'd4')?.age).toBe(34)
    darts.length = 0
    r.note(40) // five seconds unseen: gone
    darts.push(amraam)
    r.note(41)
    expect(r.flying().find((f) => f.key === 'd4')?.age).toBe(0)
  })
  it('rides no dart a second stale, as none is drawn: the server sends none while the pilot is down', () => {
    const r = rig([], 'hud', [{ position: [0, 3000, 0], velocity: [300, 0, 0], shooter: 3, radar: true, number: 4 }])
    expect(r.flying().map((f) => f.key)).toEqual(['d4'])
    r.stale()
    expect(r.flying()).toEqual([])
  })
  it('takes the round up again where a seek back or forward puts it, paused or not', () => {
    const round = (age: number, x: number) => ({ key: 'r5', age, position: { x, y: 3000, z: 0 }, velocity: { x: 300, y: 0, z: 0 }, aim: null })
    const r = rig([], 'chase')
    r.replay([round(6, 1800)])
    r.press()
    r.frame(20)
    r.replay([round(2, 600)]) // seek back four seconds: the same round, younger
    r.seek()
    r.frame(20) // paused: the world's time stands
    expect(r.state()).toMatchObject({ view: 'weapon', watch: 'r5', ended: null })
    expect(r.state().eyes[r.state().eyes.length - 1]).toEqual([575, 3002.5, 0])
    r.replay([]) // forward past its end, paused
    r.seek()
    r.frame(20)
    expect(r.state()).toMatchObject({ view: 'chase', watch: null })
  })
  it('marks every seek of a replay for the view to take up', () => {
    expect(engine).toMatch(/\tforecasts\.clear\(\); playback_snap=true; rewatch=!!watch; \}/) // and forgets the forecasts made at another time
    expect(engine).toContain('watch=rewatch?retake(watch,weapons_flying()):follow(watch,weapons_flying(),sim_time); rewatch=false;')
  })
})

// #264: a match's AMRAAM is the server's alone - no local round is launched
// for it - so the pilot's own are drawn from their darts, as everyone else's
// are; his 9Ms already fly a local visual.
describe("the pilot's own darts", () => {
  it('draws his AMRAAMs and leaves his heaters to their local visuals', () => {
    const drawn: number[] = []
    const seen = new Function(
      'drawn',
      `const net={ slot:3, dartsAt:0, darts:[{ shooter:3, radar:true, number:1, position:[0,0,0], velocity:[0,0,0] }, { shooter:3, radar:false, number:2, position:[0,0,0], velocity:[0,0,0] }, { shooter:4, radar:false, number:3, position:[0,0,0], velocity:[0,0,0] }] }
       const theatre={ inward:null }, earth_point=(r,p)=>p, earth_vector=(r,v)=>v, performance={ now:()=>0 }, remotes=new Map()
       const draw_darts=(list)=>{ for(const d of list) drawn.push(d.number); }, dart_seen=new Map(), dart_fired=new Map(), dart_leaves=new Map(), dart_leave=(d,p)=>p, sim_time=12
       ${lift('dart_key')}
       ${lift('dart_note')}
       ${lift('update_darts')} update_darts(1/60); return [...dart_seen.keys()]`
    )(drawn)
    expect(drawn).toEqual([1, 3])
    expect(seen).toEqual(['d1']) // and notes his radar round's first sight, every frame
  })
})

// A match's round is drawn leaving the station the server's launch event names,
// though its jet is drawn tens of metres from where the server had it fire.
describe("a match's round leaving its jet", () => {
  type Drawn = { number: number; position: number[] }
  type Turn = { x: number; y: number; z: number; w: number }
  const line = (fragment: string) => {
    const found = engine.split('\n').filter((l) => l.startsWith(fragment))
    expect(found, fragment).toHaveLength(1)
    return found[0]
  }
  // the server has the round 30 m ahead of the seat, which rides a jet at 300 m/s; the round leaves at 330
  function world(options: { cheating?: boolean; ahead?: number } = {}) {
    const node = { visible: true, getWorldQuaternion: (q: THREE.Quaternion) => q.set(0.6, 0, 0, 0.8) }
    const jet = { group: { visible: true }, racks: { nodes: { meteor10: node } }, loadout: ['a'], msl: 2, amraam: 4 }
    const told: string[] = []
    const run = new Function(
      'THREE', 'jet', 'told', 'cheating', 'ahead',
      `let sim_time=100, drawn=[]; const net={ slot:3, dartsAt:0, darts:[] }, theatre={ inward:null }, earth_point=(r,p)=>p, earth_vector=(r,v)=>v, performance={ now:()=>0 }
       const remotes=new Map([[7,jet]]), ownship={ group:{}, racks:{ nodes:{} }, msl:0, amraam:0 }, cheat=()=>cheating, rails_stages=()=>{}, stores_amraams=()=>['a','b','c','d']
       const update_rails=(st)=>{ told.push('rails'); if(st===jet&&!cheating) jet.racks.nodes.meteor10.visible=jet.amraam>3; }
       const store_position=(st,name)=>st.racks.nodes[name]?{ x:300*(sim_time-100), y:0, z:1.25 }:null
       const draw_darts=(list)=>{ drawn=list; }, dart_seen=new Map(), dart_fired=new Map(), dart_poses=new Map()
       ${line('const LEAVING=')}
       ${line('const dart_leaves=new Map();')}
       ${['dart_key', 'dart_note', 'dart_left', 'dart_loose', 'dart_leave', 'dart_shift', 'update_darts', 'net_event'].map(lift).join('\n')}
       return { event:(e)=>net_event(e), poses:dart_poses,
         frame:(t,number=65539&65535,ship=-1)=>{ sim_time=100+t; net.darts=number===null?[]:[{ shooter:7, ship, radar:true, number, position:[ahead+330*t,0,0], velocity:[330,0,0] }]; drawn=[]; update_darts(1/60); return drawn; } };`
    )(THREE, jet, told, options.cheating ?? false, options.ahead ?? 30) as { event: (e: object) => void; poses: Map<string, Turn>; frame: (t: number, number?: number | null, ship?: number) => Drawn[] }
    return { ...run, jet, node, told }
  }
  const shot = { kind: 'fox3', slot: 7, target: -1, number: 65539, entry: 'meteor10' } // the server's whole count: its dart carries the low 16 bits

  it('is first drawn on its station, turned as it hung, and comes over to the server without falling back', () => {
    const w = world()
    w.event(shot)
    expect(w.jet.amraam).toBe(3)
    expect(w.node.visible).toBe(true) // on its station until its dart is drawn
    expect(w.frame(0.05)[0].position).toEqual([expect.closeTo(15, 6), expect.closeTo(0, 6), expect.closeTo(1.25, 6)])
    expect(w.node.visible).toBe(false)
    expect(w.poses.get('c3')).toMatchObject({ x: 0.6, w: 0.8 })
    let ahead = 0
    for (let t = 0.1; t < 1.55; t += 0.05) {
      const [x, , z] = w.frame(t)[0].position
      expect(x - 300 * t, `${t}`).toBeGreaterThan(ahead) // from its jet
      expect(z).toBeLessThan(1.25)
      ahead = x - 300 * t
    }
    expect(w.frame(1.6)[0].position).toEqual([30 + 330 * 1.6, 0, 0]) // the server's own place
  })
  it('waits for the launch that names it, and no longer than a quarter of a second', () => {
    const late = world()
    expect(late.frame(0)).toEqual([])
    late.event(shot)
    expect(late.frame(0.02)[0].position[0]).toBeCloseTo(6, 6)
    const never = world()
    expect(never.frame(0)).toEqual([])
    expect(never.frame(0.2)).toEqual([])
    expect(never.frame(0.26)[0].position).toEqual([30 + 330 * 0.26, 0, 0])
    never.event(shot) // too late: it is not drawn back
    expect(never.node.visible).toBe(false)
    expect(never.frame(0.3)[0].position).toEqual([129, 0, 0])
  })
  it("draws a ship's at once, and one whose jet is drawn far off where the server has it", () => {
    expect(world().frame(0, 3, 1)).toHaveLength(1)
    const far = world({ ahead: 400 })
    far.event(shot)
    expect(far.frame(0)[0].position).toEqual([400, 0, 0])
  })
  it('empties the station of a round too far off to be sent, and keeps what the ammunition cheat keeps', () => {
    const w = world()
    w.event(shot)
    w.frame(0.2, null)
    expect(w.node.visible).toBe(true)
    w.frame(0.3, null)
    expect(w.node.visible).toBe(false)
    const cheat = world({ cheating: true })
    cheat.event(shot)
    cheat.frame(0)
    expect([cheat.jet.amraam, cheat.node.visible]).toEqual([4, true])
  })
  it('is ridden by the weapon view where it is drawn', () => {
    expect(lift('weapons_flying')).toContain('position:dart_shift(key,position)')
  })
})

// #346: the HUD's AMRAAM time cue lists the pilot's own rounds still guiding:
// single player's from the pool, which holds the bandit's too, and a match's
// from his own darts, where the server flies them and the pool holds none.
describe("the HUD's AMRAAM time cue", () => {
  type Round = Record<string, unknown>
  type Listed = { phase: number; reach: number; speed: number; stale: boolean }
  const ACTIVATION = /\nconst ACTIVATION=[^\n]*\n/.exec(engine)?.[0] ?? ''
  const rounds = (missiles: Round[], darts: Round[] = [], jets: Record<number, Round> = {}, age = 0): Listed[] =>
    new Function(
      'missiles',
      'darts',
      'jets',
      'age',
      `const remotes=new Map(Object.entries(jets).map(([slot,jet])=>[Number(slot),jet])), performance={ now:()=>age*1000 }
       const MULTIPLAYER=darts.length>0, net=MULTIPLAYER?{ slot:3, darts, dartsAt:0 }:null
       const theatre={ inward:null }, earth_point=(r,p)=>p, earth_vector=(r,v)=>v
       ${ACTIVATION}${lift('hud_rounds')} return hud_rounds()`
    )(missiles, darts, jets, age) as Listed[]
  const amraam = (extra: Round = {}): Round => ({ active: true, enemy: false, kind: '120c', phase: 0, rangeToGo: 30000, stale: 0, vx: 1000, vy: 0, vz: 0, ...extra })
  const dart = (extra: Round = {}): Round => ({ shooter: 3, radar: true, number: 1, seeker: 0, target: 7, stale: false, spent: false, position: [0, 3000, 0], velocity: [1000, 0, 0], ...extra })

  it("lists the pilot's own rounds in single player, never the bandit's", () => {
    const listed = rounds([amraam({ enemy: true, rangeToGo: 9000 }), amraam(), amraam({ kind: '9m' }), amraam({ active: false }), amraam({ phase: 1, rangeToGo: 12000, stale: 2.5 })])
    expect(listed).toEqual([
      { phase: 0, reach: 30000, speed: 1000, stale: false },
      { phase: 1, reach: 12000, speed: 1000, stale: true },
    ])
  })
  it('leaves out a round gone loose, and keeps the first four', () => {
    expect(rounds([amraam({ phase: 3 })])).toEqual([])
    expect(rounds([1, 2, 3, 4, 5].map((k) => amraam({ rangeToGo: k * 1000 }))).map((r) => r.reach)).toEqual([1000, 2000, 3000, 4000])
  })
  it("lists a match's own AMRAAMs from their darts, in launch order, to the jet each names", () => {
    const listed = rounds(
      [],
      [
        dart({ number: 2, target: -1 }),
        dart({ number: 65535, seeker: 1, stale: true }),
        dart({ shooter: 4 }),
        dart({ radar: false }),
        dart({ seeker: 3 }),
        dart({ spent: true }),
      ],
      { 7: { pos: { x: 30000, y: 3000, z: 0 } } }
    )
    expect(listed).toEqual([
      { phase: 1, reach: 30000, speed: 1000, stale: true },
      { phase: 0, reach: 18000, speed: 1000, stale: false }, // naming nobody: a seeker's reach ahead, as a searching core lays its point
    ])
  })
  it('carries a dart on to now, and drops a dart set a second old', () => {
    expect(rounds([], [dart()], { 7: { pos: { x: 30000, y: 3000, z: 0 } } }, 0.5)[0].reach).toBeCloseTo(29500)
    expect(rounds([], [dart()], { 7: { pos: { x: 30000, y: 3000, z: 0 } } }, 1.5)).toEqual([])
  })
  it('draws one line a round from the list: A-time to the wake, T-time from HUSKY, and LOST in midcourse', () => {
    const block = /\n\t\{ let y=cy\+3\.6\*ppdv;[\s\S]*?y\+=16; \} \}/.exec(engine)?.[0] ?? ''
    expect(block).toContain('hud_rounds()')
    const text = new Function(
      'listed',
      `const text=[], hctx={ font:'', textAlign:'', fillStyle:'', fillText(t){ text.push(t); } }, GR='g', cy=0, ppdv=20, lx=0, hud_rounds=()=>listed
       ${ACTIVATION}${block} return text`
    )([
      { phase: 0, reach: 30000, speed: 1000, stale: false },
      { phase: 0, reach: 30000, speed: 1000, stale: true },
      { phase: 1, reach: 9000, speed: 1000, stale: true },
      { phase: 2, reach: 3000, speed: 1000, stale: false },
    ]) as string[]
    expect(text).toEqual(['A 12', 'A 12 LOST', 'T 9 HUSKY', 'T 3 PITBULL'])
  })
})

describe('the sea', () => {
  // ended runs check_collisions with the jet at a height over open water
  const ended = (height: number, multiplayer: boolean) => {
    const deaths: string[] = []
    new Function(
      'height',
      'multiplayer',
      'deaths',
      `const MULTIPLAYER = multiplayer, crash_t = 0, has_enemy = false, ownship = { pos: {} }, drones_up = [], last_out = null
       const theatre = { frame: { altitude: () => height } }, ground_height = () => -1e9
       const crash_ownship = (why) => deaths.push(why)
       ${/\nconst SEA=[^\n]*\n/.exec(engine)?.[0] ?? ''}${whole('check_collisions')} check_collisions(1 / 60)`
    )(height, multiplayer, deaths)
    return deaths
  }
  it('ends a flight at the height the core and the server are given', () => {
    expect(engine).toMatch(/return \{ sea:SEA, fields/)
    expect([ended(3.2, false), ended(2.9, false)]).toEqual([[], ['sea']])
  })
  it('is the server’s to judge in a match', () => {
    expect(ended(1, true)).toEqual([])
  })
})

// A move of the engine's frame carries every point a round holds: a heater a
// flare has blinded steers for the lure for a second and a half, and a lure
// left in the old frame lay some 4 km from the flare.
describe('a round through a move of the frame', () => {
  it('carries its lure with its position', () => {
    const line = /\n\tfor\(const m of missiles\) if\(m\.active\)\{ moved_fields[^\n]*\n/.exec(engine)?.[0] ?? ''
    expect(line).not.toBe('')
    const m = { active: true, px: 10, py: 1000, pz: 0, vx: 1, vy: 0, vz: 0, lx: 50, ly: 990, lz: 5 }
    new Function(
      'missiles',
      `const _carried = {}, moved = (v) => { v.x -= 4000; return v }, turned = () => {}
       ${lift('moved_fields')}
       ${lift('turned_fields')}
       ${line}`
    )([m])
    expect([m.px, m.lx, m.ly, m.lz]).toEqual([-3990, -3950, 990, 5])
  })
})

// A round goes out at the sea, judged by its height over the water: the
// frame's own y is that only beneath the frame's anchor, and 40 km out the
// frame's level stands 125 m above the sea.
describe('a round low over the sea, far from the frame’s anchor', () => {
  it('flies on above the water, and goes out under it', () => {
    settle(HOME)
    const sunk = new Function('theatre', `${/\nconst _sunk=[^\n]*\n/.exec(engine)?.[0] ?? ''}${lift('sunk')} return sunk`)(theatre) as (x: number, y: number, z: number) => boolean
    expect([sunk(40000, -50, 0), sunk(40000, -130, 0)]).toEqual([false, true])
    expect([sunk(0, 1, 0), sunk(0, -1, 0)]).toEqual([false, true])
  })
  it('is how the AMRAAM and the 9M meet the sea', () => {
    expect(engine).toMatch(/\n\tconst wet=sunk\(m\.px,m\.py,m\.pz\);/) // step_guided
    expect(engine).toMatch(/\n\tif\(sunk\(m\.px,m\.py,m\.pz\)\)\{ m\.active=false; m\.mesh\.visible=false; post\("ocean"\); continue; \}/) // step_missiles
    expect(engine).not.toMatch(/m\.py<=0|f\.piece\.position\.y<0/)
  })
})

describe('the attack format', () => {
  it('reads a contact’s height over the sea, which far out lies well under the frame’s level', () => {
    settle(HOME)
    const height = new Function('theatre', `${/\nconst _rdr_at=[^\n]*\n/.exec(engine)?.[0] ?? ''}${lift('rdr_height')}
 return rdr_height`)(theatre) as (o: object, a: number, r: number, e: number) => number
    const own = { x: 0, y: 3000, z: 0, heading: 0 }
    expect(height(own, 0, 0, 0)).toBeCloseTo(3000 * 3.281, -1)
    expect(height(own, 0, 40 * 1852, 0) - 3000 * 3.281).toBeGreaterThan(1300) // 40 nm out, level with the jet in the frame: some 1,400 ft higher over the sea
  })
  it('shows the trackfiles and the data block at that height', () => {
    expect(engine).toMatch(/x\.fillText\(Math\.round\(theatre\.frame\.altitude\(t\)\*3\.281\/1000\)\+" KFT"/)
    expect(engine).toMatch(/x\.fillText\(String\(Math\.round\(theatre\.frame\.altitude\(t\)\*3\.281\/1000\)\),px,py\+26\)/)
    expect(engine).not.toMatch(/t\.y\*3\.281\/1000/)
  })
})

describe("another jet's jettisoned stores", () => {
  it('leave it at its own velocity', () => {
    const falling: { vel: { x: number; y: number; z: number } }[] = []
    const node = { visible: true, userData: {}, parent: { userData: {}, updateWorldMatrix: () => {}, matrixWorld: {} }, clone: () => ({ applyMatrix4: () => {}, traverse: () => {} }) }
    const st = { racks: { nodes: { tank: node }, parts: {} }, speed: 250, fwd: { x: 1, y: 0, z: 0 }, velx: 0, vely: 0, velz: -250 }
    class Vector3 {
      constructor(public x = 0, public y = 0, public z = 0) {}
      multiplyScalar(k: number) {
        this.x *= k
        this.y *= k
        this.z *= k
        return this
      }
    }
    // the names the function reaches that this does not ask about answer as inert stand-ins
    const inert: unknown = new Proxy(function () {}, { get: () => inert, apply: () => inert })
    const vars: Record<string, unknown> = { st, falling, THREE: { Vector3 }, scene: { add: () => {} } }
    const scope = new Proxy(vars, {
      has: (_, k) => typeof k === 'string' && !['Math', 'Object', 'Array', 'String', 'Set', 'Map', 'undefined'].includes(k),
      get: (t, k) => (k === Symbol.unscopables ? undefined : k in t ? t[k as string] : inert),
    })
    new Function('scope', `with (scope) { ${lift('separate_debris')}\n separate_debris(st, ['tank']) }`)(scope)
    expect(falling).toHaveLength(1)
    expect(falling[0].vel.z).toBeCloseTo(-247.5, 6) // his velocity, not his nose and not a standstill
    expect(falling[0].vel.x).toBeCloseTo(0, 6)
  })
  it('fall as one with the rack they hang on, and alone when it stays', () => {
    const drop = (names: string[]) => {
      const pieces: string[] = []
      const node = (name: string, parent: unknown) => ({ name, visible: true, userData: {}, parent: Object.assign(parent as object, { userData: {}, updateWorldMatrix: () => {}, matrixWorld: {} }), clone: () => ({ name, applyMatrix4: () => {}, traverse: () => {} }) })
      const rack = node('rack', {}), store = node('store', rack)
      new Function('st', 'names', 'scene', 'falling', 'THREE', `${lift('separate_debris')}
 separate_debris(st, names)`)(
        { racks: { nodes: { bru332: rack, blu1112c: store }, parts: {} }, speed: 200, fwd: { x: 1, y: 0, z: 0 } }, names, { add: (p: { name: string }) => pieces.push(p.name) }, [],
        { Vector3: class { y = 0; multiplyScalar() { return this } } })
      return pieces
    }
    expect(drop(['bru332', 'blu1112c'])).toEqual(['rack'])
    expect(drop(['blu1112c'])).toEqual(['store'])
  })
  it('turn over about their own middle, wherever they hung from, until that is in the sea', () => {
    const wing = new THREE.Mesh(new THREE.BoxGeometry(10, 1, 14).translate(-6, 1, 24)), scene = new THREE.Scene().add(wing)
    wing.position.set(100, 2000, 50)
    wing.quaternion.setFromEuler(new THREE.Euler(0.3, 1.2, -0.4))
    const falling = [{ piece: wing, vel: new THREE.Vector3(150, 0, 0), spin: new THREE.Vector3(1, -0.7, 2), age: 0 }], middle = () => new THREE.Box3().setFromObject(wing, true).getCenter(new THREE.Vector3())
    const splashes: number[][] = [], update = new Function('THREE', 'scene', 'falling', 'measured', 'sunk', 'ground_height', 'audio_splash', `const _fall_middle=new THREE.Vector3(); ${lift('falling_update')} return falling_update`)(THREE, scene, falling, measured, (_x: number, y: number) => y < 0, () => -1e9, (...where: number[]) => splashes.push(where)) as (dt: number) => void
    const at = middle(), was = wing.quaternion.clone()
    for (let k = 0; k < 120; k++) { update(1 / 60); at.addScaledVector(falling[0].vel, 1 / 60) }
    expect(wing.quaternion.angleTo(was)).toBeGreaterThan(0.5)
    expect(middle().distanceTo(at)).toBeLessThan(1e-6)
    wing.position.y += 0.5 - middle().y
    falling[0].vel.set(0, 0.1, 0)
    update(1e-3)
    expect(falling).toHaveLength(1)
    expect(splashes).toEqual([])
    wing.position.y -= 1
    update(1e-3)
    expect(splashes).toHaveLength(1) // and is heard to
    expect([falling.length, scene.children.length]).toEqual([0, 0])
  })
  it('leave the pylon a rack hung on, and nothing the slot keeps', () => {
    const names = (station: number, slot: unknown, what: string) =>
      new Function('ownship', 'stores_throws', 'stores_entries', 'stores_jettison', 'stores_hardware', 'station', 'slot', 'what', `${lift('departure_names')}
 return departure_names(station, slot, what)`)(
        { aircraft: 'fa18c' }, stores.throws, stores.entries, stores.jettison, stores.hardware, station, slot, what)
    const pair = { fixture: 'bru33', stores: ['blu111', 'blu111'] }
    expect(names(2, pair, 'rack')).toEqual(['bru332', 'blu1112c', 'blu1112d'])
    expect(names(2, pair, 'stores')).toEqual(['blu1112c', 'blu1112d'])
    expect(names(2, { fixture: 'pylon', stores: ['blu111'] }, 'rack')).toEqual(['blu1112'])
    expect(names(2, { fixture: 'rail', stores: ['9m'] }, 'rack')).toEqual(['rail2', '9m2a', 'shoulder2b'])
    expect(names(2, { fixture: 'pylon', stores: [''] }, 'rack')).toEqual([]) // bare already: no departure to send
    expect(names(8, { fixture: 'rail', stores: ['9m'] }, 'stores')).toEqual(['9m8a', 'shoulder8b'])
    expect(names(1, { fixture: 'rail', stores: ['9m'] }, 'rack')).toEqual([])
  })
})

// A jet whose pilot is lost flies on as a wreck the server collides the living
// with (#185): drawn, or an airframe nobody can see kills whoever meets it.
describe('the wrecks', () => {
  const line = (pattern: RegExp) => pattern.exec(engine)?.[0] ?? ''
  type Entry = { number: number; slot: number; position: number[]; velocity: number[]; attitude: number[]; burn: number[] }
  type Wreck = { number: number; recorded: number; group: THREE.Group; gear: number; loadout: unknown; order: unknown }
  // world runs update_wrecks over a match in which slot 7 is a remote flying
  // red and the pilot is slot 2, every airframe built standing in for the
  // model, the livery, the stores and the pose so that what it was built from shows
  function world() {
    const made: THREE.Group[] = [], removed: unknown[] = [], trails: number[] = [], applied: unknown[][] = [], lit: unknown[][] = []
    const remote = { aircraft: 'other', group: new THREE.Group(), livery: 'red', gear: 0.2, hook: 1, speedbrake: 0.5, loadout: { theirs: true }, order: { heaters: ['9m1'], amraams: ['cheek'] }, msl: 1, amraam: 0, shorn: { left: true, right: false } }
    const ownship = { group: new THREE.Group(), livery: 'blue', gear: 1, loadout: { mine: true }, msl: 2, amraam: 1 }
    const net = { slot: 2, wrecks: [] as Entry[], wrecksTick: 600, at: 10.05, render: () => net.at, teams: new Map([[9, 'blue']]), kinds: new Map([[9, 'third']]), racks: new Map([[9, { granted: true }]]) }
    const run = new Function(
      'THREE', 'theatre', 'earth_placed', 'net', 'remotes', 'ownship', 'made', 'removed', 'trails', 'applied', 'lit',
      `const model_active=true, scene={ add:(g)=>made.push(g), remove:(g)=>removed.push(g) };
       let crash_t=0, ejected=false;
       const stores_normalize=(r)=>({ ...r, normal:true }), stores_rounds=()=>[1,2,3], lenses_update=(g,own)=>lit.push([g,own]), worldward=(p)=>({ x:p.x+1, y:p.y, z:p.z });
       const STANDARD='fa18c', cfg={ registration:'M-OCHI' }, make_jet=()=>new THREE.Group(), own_aircraft=()=>'fa18c';
       const jet_dress=(g,named,worn)=>{ applied.push(['model',named]); worn(); }, apply_livery=(g,team)=>applied.push(['livery',team]);
       const apply_stores=(w)=>applied.push(['stores',w.loadout,w.order,w.msl]), apply_anim=(w)=>applied.push(['pose',w.gear,w.hook]);
       const owned={ disposed:0, dispose(){ owned.disposed++; } }, jet_owned=()=>[owned];
       const burn_trail=(pos,fire)=>trails.push(fire), PANELS=[{ side:'left' },{ side:'right' }], panel_show=(w,panel,gone)=>{ if(gone) applied.push(['torn',panel.side]); };
       ${[/\nconst wrecks=[^\n]*\n/, /\nconst _wreck_turn=[^\n]*\n/, /\nconst fallen=[^\n]*\n/, /\nconst WRECK_PLAIN=[^\n]*\n/, /\nconst SPLASH_OBJECT=[^\n]*\n/, /\nconst falls=[^\n]*\n/, /\nconst WRECK_OBJECT=[^\n]*\n/].map(line).join('')}
       ${['jet_named', 'wreck_look', 'wreck_build', 'wreck_clad', 'wreck_end', 'wreck_place', 'wreck_drop', 'wrecks_clear', 'update_wrecks'].map(lift).join('\n')}
       return { wrecks, wreck_ends, fallen, update_wrecks, wrecks_clear, wreck_end, owned, lose:(slot)=>fallen.set(slot,{ why:'eject', told:false, look:wreck_look(slot) }), crash:(t)=>{ crash_t=t; }, eject:(on)=>{ ejected=on; } };`
    )(THREE, theatre, placed, net, new Map([[7, remote]]), ownship, made, removed, trails, applied, lit) as {
      wrecks: Wreck[]
      wreck_ends: { number: number; recorded: number; team: string; x: number; y: number; z: number; turn: THREE.Quaternion }[]
      fallen: Map<number, unknown>
      update_wrecks(dt: number): void
      wrecks_clear(): void
      wreck_end(number: number, at: { x: number; y: number; z: number }): void
      owned: { disposed: number }
      lose(slot: number): void
      crash(t: number): void
      eject(on: boolean): void
    }
    return { ...run, net, made, removed, trails, applied, lit, remote }
  }
  // a wreck's record in the world frame, from a point and a velocity in the engine's
  const record = (number: number, slot: number, burn = [0, 0]): Entry => {
    const p = point(theatre.outward, { x: 1000, y: 3000, z: -2000 })
    return { number, slot, position: [p.x, p.y, p.z], velocity: [120, -10, 40], attitude: [Math.SQRT1_2, 0, Math.SQRT1_2, 0], burn }
  }

  it('builds one airframe per wreck, posed where the jets are drawn, in the engine’s frame', () => {
    settle(HOME)
    const w = world()
    expect(line(/\nconst wrecks=[^\n]*\n/)).not.toBe('')
    w.lose(7)
    w.net.wrecks = [record(5, 7)]
    w.update_wrecks(1 / 60)
    w.update_wrecks(1 / 60)
    expect([w.made.length, w.wrecks.length]).toEqual([1, 1])
    const [r] = w.net.wrecks, g = w.wrecks[0].group
    const at = point(theatre.inward, { x: r.position[0] + 120 * 0.05, y: r.position[1] - 10 * 0.05, z: r.position[2] + 40 * 0.05 }) // carried on to render(), 50 ms past its tick
    expect([g.position.x, g.position.y, g.position.z].map((n, i) => n - [at.x, at.y, at.z][i]).every((d) => Math.abs(d) < 1e-6)).toBe(true)
    const q = attitude(theatre.inward, { w: r.attitude[0], x: r.attitude[1], y: r.attitude[2], z: r.attitude[3] })
    expect(Math.abs(g.quaternion.x * q.x + g.quaternion.y * q.y + g.quaternion.z * q.z + g.quaternion.w * q.w)).toBeCloseTo(1, 9)
  })

  it('draws it as the jet it was: his aircraft, his side, his stores and their order, his gear and hook', () => {
    settle(HOME)
    const w = world()
    w.lose(7)
    w.net.wrecks = [record(5, 7)]
    w.update_wrecks(1 / 60)
    expect(w.applied).toEqual([['model', 'other'], ['livery', 'red'], ['stores', { theirs: true }, { heaters: ['9m1'], amraams: ['cheek'] }, 1], ['torn', 'left'], ['pose', 0.2, 1]]) // without the wing he had lost
    expect(w.wrecks[0].order).not.toBe(w.remote.order) // a copy: his next life's order is his own
  })

  it('takes its look from the pilot as he was lost, whoever holds the slot when it appears, and keeps it', () => {
    settle(HOME)
    const w = world()
    w.lose(7)
    Object.assign(w.remote, { livery: 'blue', loadout: { another: true }, gear: 0 })
    w.remote.shorn.left = false // the slot's next pilot, before the wreck is told of
    w.net.wrecks = [record(5, 7)]
    w.update_wrecks(1 / 60)
    w.lose(2)
    w.net.wrecks = [record(5, 2), record(6, 2)] // 5 keeps its airframe whatever its slot byte says now
    w.update_wrecks(1 / 60)
    expect(w.made).toHaveLength(2)
    expect(w.applied.filter((a) => a[0] === 'livery')).toEqual([['livery', 'red'], ['livery', 'blue']])
    expect(w.applied.filter((a) => a[0] === 'torn')).toEqual([['torn', 'left']])
    expect(w.wrecks.map((x) => [x.number, x.loadout, x.gear])).toEqual([[5, { theirs: true }, 0.2], [6, { mine: true }, 1]]) // his own wreck from his own jet
    w.remote.group.visible = false
    w.net.wrecks = [record(5, 2), record(6, 2), record(7, 7)] // a fifth, say, of a slot whose look its own wreck has taken
    w.update_wrecks(1 / 60)
    expect(w.wrecks.find((x) => x.number === 7)?.loadout).toBeUndefined()
  })

  it('hangs the roster’s stores on one whose jet was not drawn as its pilot was lost', () => {
    settle(HOME)
    const w = world()
    w.lose(9)
    w.net.wrecks = [record(5, 9)]
    w.update_wrecks(1 / 60)
    expect(w.applied.slice(0, 3)).toEqual([['model', 'third'], ['livery', 'blue'], ['stores', { granted: true, normal: true }, undefined, 3]])
  })

  // The snapshot can outrun the event that says whose it was: until it comes
  // his jet is still drawn, and the slot's later pilot is never the answer.
  it('waits for the word of whose it was while his own jet is drawn, and after half a second is nobody’s', () => {
    settle(HOME)
    const waiting = world()
    waiting.net.wrecks = [record(5, 7)]
    for (let k = 0; k < 6; k++) waiting.update_wrecks(0.05)
    expect(waiting.made).toHaveLength(0)
    waiting.lose(7)
    waiting.update_wrecks(0.05)
    expect(waiting.applied[1]).toEqual(['livery', 'red'])
    const never = world()
    never.net.wrecks = [record(5, 7)]
    for (let k = 0; k < 12; k++) never.update_wrecks(0.05)
    expect(never.applied.slice(0, 3)).toEqual([['model', 'fa18c'], ['livery', ''], ['stores', undefined, undefined, 0]])
    const hidden = world()
    hidden.remote.group.visible = false // nothing drawn in its place
    hidden.net.wrecks = [record(5, 7)]
    hidden.update_wrecks(0.05)
    expect(hidden.applied[1]).toEqual(['livery', ''])
  })

  // The pilot's own life can end here before the word of it comes: the
  // snapshot, an unreliable datagram, can outrun the reliable eject event. His
  // wreck waits for that word, half a second at most, rather than taking the
  // plain airframe: no livery, no stores, the gear down.
  it('waits for the word of the pilot’s own once his life has ended here', () => {
    settle(HOME)
    const waiting = world()
    waiting.crash(3)
    waiting.net.wrecks = [record(5, 2)]
    for (let k = 0; k < 6; k++) waiting.update_wrecks(0.05)
    expect(waiting.made).toHaveLength(0)
    waiting.lose(2)
    waiting.update_wrecks(0.05)
    expect(waiting.applied.slice(0, 3)).toEqual([['model', 'fa18c'], ['livery', 'blue'], ['stores', { mine: true }, undefined, 2]])
    const never = world()
    never.crash(3)
    never.net.wrecks = [record(5, 2)]
    for (let k = 0; k < 12; k++) never.update_wrecks(0.05)
    expect(never.applied.slice(0, 3)).toEqual([['model', 'fa18c'], ['livery', ''], ['stores', undefined, undefined, 0]])
  })

  // A pulled handle tells the pilot the word of his own wreck is coming, and
  // his jet is drawn alive until the kill: built plain on a reliable stream
  // stalled past half a second, the wreck was a second jet of his beside it.
  // One of his slot he has no reason to expect keeps the half second.
  it('waits for the word of the pilot’s own for as long as it takes once he has pulled the handle', () => {
    settle(HOME)
    const waiting = world()
    waiting.eject(true)
    waiting.net.wrecks = [record(5, 2)]
    for (let k = 0; k < 40; k++) waiting.update_wrecks(0.05) // two seconds of a stalled stream
    expect(waiting.made).toHaveLength(0)
    waiting.lose(2)
    waiting.update_wrecks(0.05)
    expect(waiting.applied.slice(0, 3)).toEqual([['model', 'fa18c'], ['livery', 'blue'], ['stores', { mine: true }, undefined, 2]])
    const unlooked = world()
    unlooked.net.wrecks = [record(5, 2)]
    for (let k = 0; k < 12; k++) unlooked.update_wrecks(0.05)
    expect(unlooked.applied.slice(0, 3)).toEqual([['model', 'fa18c'], ['livery', ''], ['stores', undefined, undefined, 0]])
    const second = world() // his look taken by one, the other is nobody's
    second.eject(true)
    second.lose(2)
    second.net.wrecks = [record(5, 2), record(6, 2)]
    for (let k = 0; k < 12; k++) second.update_wrecks(0.05)
    expect(second.made).toHaveLength(2)
  })

  it('is lit each frame as another jet is', () => {
    settle(HOME)
    const w = world()
    w.lose(7)
    w.net.wrecks = [record(5, 7)]
    for (let k = 0; k < 3; k++) w.update_wrecks(1 / 60)
    expect(w.lit).toEqual([0, 1, 2].map(() => [w.wrecks[0].group, false]))
  })

  it('goes with the match, one still waiting for its airframe too', () => {
    settle(HOME)
    const w = world()
    w.lose(7)
    w.net.wrecks = [record(5, 7)]
    w.update_wrecks(1 / 60)
    w.net.wrecks = [record(5, 7), record(6, 7)]
    w.update_wrecks(1 / 60)
    w.lose(2)
    const drawn = w.wrecks[0].group
    expect(w.wrecks).toHaveLength(2)
    w.wrecks_clear()
    expect([w.wrecks.length, w.fallen.size, w.removed]).toEqual([0, 0, [drawn]])
    expect(engine).toMatch(/function net_finish\(reason\)\{ if\(session_over\) return; session_over=true; lounge_stop\(\); wrecks_clear\(\);/)
  })

  it('keeps a ram’s end for the recording, where the server broke it up', () => {
    settle(HOME)
    const w = world()
    w.lose(7)
    w.net.wrecks = [record(5, 7)]
    w.update_wrecks(1 / 60)
    w.wreck_end(9, { x: 1, y: 2, z: 3 }) // a wreck never drawn
    w.wreck_end(5, { x: 10, y: 20, z: 30 })
    expect(w.wreck_ends.map((e) => [e.number, e.recorded, e.team, e.x, e.y, e.z])).toEqual([[5, w.wrecks[0].recorded, 'red', 11, 20, 30]]) // the stand-in world frame, a metre on
    expect(w.wreck_ends[0].turn.equals(w.wrecks[0].group.quaternion)).toBe(true)
    for (let k = 0; k < 50; k++) w.wreck_end(5, { x: 0, y: 0, z: 0 }) // a server that says so over and over, and a flight nobody records
    expect(w.wreck_ends).toHaveLength(16)
  })

  // The server numbers its wrecks 1-255 and comes round again: a wreck the
  // match shows under a number an earlier one had is recorded as an object of
  // its own, as is each wreck beside it.
  it('records each wreck it shows under an id of its own, a number used again included', () => {
    settle(HOME)
    const w = world()
    w.remote.group.visible = false
    w.net.wrecks = [record(5, 7), record(6, 7)]
    w.update_wrecks(1 / 60)
    const first = w.wrecks.map((x) => x.recorded)
    w.net.wrecks = []
    w.update_wrecks(1 / 60)
    w.net.wrecks = [record(5, 7)]
    w.update_wrecks(1 / 60)
    const again = w.wrecks[0].recorded
    expect(new Set([...first, again]).size).toBe(3)
    for (const id of [...first, again]) expect(id).toBeGreaterThanOrEqual(4096)
    for (const id of [...first, again]) expect(id).toBeLessThan(8192) // below the splashes' ids
  })

  it('takes a wreck the snapshot no longer carries out of the scene, with what its airframe made for itself', () => {
    settle(HOME)
    const w = world()
    w.remote.group.visible = false
    w.net.wrecks = [record(5, 7), record(6, 7)]
    w.update_wrecks(1 / 60)
    const gone = w.wrecks.find((x) => x.number === 5)!.group
    w.net.wrecks = [record(6, 7)]
    w.update_wrecks(1 / 60)
    expect(w.wrecks.map((x) => x.number)).toEqual([6])
    expect(w.removed).toEqual([gone])
    expect(w.owned.disposed).toBe(1)
  })

  it('burns as its worse fire says, and trails nothing when neither burns', () => {
    settle(HOME)
    const w = world()
    w.remote.group.visible = false
    w.net.wrecks = [record(5, 7, [0.3, 0.8]), record(6, 7)]
    w.update_wrecks(1 / 60)
    expect(w.trails).toEqual([0.8])
  })

  it('stands at its record before the clock has a time to carry it to', () => {
    settle(HOME)
    const w = world()
    w.net.at = NaN
    w.lose(7)
    w.net.wrecks = [record(5, 7)]
    w.update_wrecks(1 / 60)
    const [r] = w.net.wrecks, g = w.wrecks[0].group, at = point(theatre.inward, { x: r.position[0], y: r.position[1], z: r.position[2] })
    expect(g.position.distanceTo(new THREE.Vector3(at.x, at.y, at.z))).toBeLessThan(1e-6)
  })

  it('is drawn far off as the jets are, a dot past their last stage', () => {
    expect(engine).toContain('let n=stage_pass(jets_other(),0,pos,col); if(n>=0) n=stage_pass(wrecks,n,pos,col);')
    expect(engine).toMatch(/\n\tupdate_darts\(dt\); update_wrecks\(dt\); \}/) // every frame of a match
  })
})

// A radar round fired at us (#257): the server's fox3 event counts it on its
// shooter, the running count the RWR hears rise under his lock.
describe('a radar round fired at us', () => {
  function counted(events: Record<string, unknown>[]) {
    const remote = { group: { visible: true } } as Record<string, unknown>
    new Function('events', 'remote', `const net={ slot:2 }, remotes=new Map([[7,remote]]);
       ${lift('net_event')}
       for(const e of events) net_event(e);`)(events, remote)
    return remote.launched
  }
  it('counts each round his fox3 event says he fired at us, and none fired at another', () => {
    expect(counted([{ kind: 'fox3', slot: 7, target: 2 }])).toBe(1)
    expect(counted([{ kind: 'fox3', slot: 7, target: 2 }, { kind: 'fox3', slot: 7, target: 2 }])).toBe(2)
    expect(counted([{ kind: 'fox3', slot: 7, target: 4 }])).toBeUndefined()
    expect(counted([{ kind: 'missile', slot: 7, target: 2 }])).toBeUndefined() // a heater: no guidance for the set to hear
  })
})

// Our own radar round (#271): the server may refuse a shot (a TWS shot its
// search cannot paint), so the round leaves the magazine, sounds and empties
// its rail on the server's word that it flew, never on the trigger alone.
describe('our own radar round', () => {
  // radar is what our radar holds as the events come: its lock, its L&S, and whether it is silent
  function spent(events: Record<string, unknown>[], cheating = false, radar: { stt?: number | null; ls?: number | null; silent?: boolean } = {}) {
    const seen = { amraam: 2, msl: 4, sounds: 0, rails: 0, launched: [] as unknown[], remote: 3, fired: [] as unknown[] }
    new Function('events', 'seen', 'radar', `const target={ name:'viper', msl:2 }, net={ slot:2 }, remotes=new Map([[7,target],[8,{ name:'eagle' }]]), ownship={ get msl(){ return seen.msl; }, set msl(v){ seen.msl=v; }, get amraam(){ return seen.amraam; }, set amraam(v){ seen.amraam=v; } };
       const cheat=(n)=>n==="ammunition"&&${cheating}, audio_launch=()=>seen.sounds++, update_rails=()=>seen.rails++, launch_missile=(st,aim)=>{ seen.launched.push(aim&&aim.name); return true; };
       const amraam_departure=(st)=>({ name:'entry'+st.amraam }), round_words=(st,radar,entry)=>entry, MULTIPLAYER=true, bandit=null, sim_time=4, RADAR={ stt:radar.stt??null, ls:radar.ls??null, silent:()=>!!radar.silent }, designated=-1, search_target=()=>null;
       ${line('const dart_fired=new Map();')}
       ${lift('contact_jet')}
       ${lift('aimed')}${lift('fired_on')}
       ${lift('dart_key')}
       ${lift('net_event')}
       for(const e of events) net_event(e);
       seen.fired=[...dart_fired];`)(events, seen, radar)
    return seen
  }
  const line = (fragment: string) => {
    const found = engine.split('\n').filter((l) => l.includes(fragment))
    expect(found, fragment).toHaveLength(1)
    return found[0]
  }
  it('spends a round, sounds the launch and empties its rail when the server says it flew', () => {
    expect(spent([{ kind: 'fox3', slot: 2, target: 7 }])).toMatchObject({ amraam: 1, sounds: 1, rails: 1 })
    expect(spent([{ kind: 'fox3', slot: 2, target: -1 }, { kind: 'fox3', slot: 2, target: -1 }, { kind: 'fox3', slot: 2, target: -1 }])).toMatchObject({ amraam: 0, sounds: 3, rails: 3 })
    expect(spent([{ kind: 'fox3', slot: 2, target: 7 }], true).amraam).toBe(2) // the ammunition cheat keeps the round
  })
  it("spends none for another's round", () => {
    expect(spent([{ kind: 'fox3', slot: 7, target: 2 }])).toMatchObject({ amraam: 2, sounds: 0, rails: 0, fired: [] })
  })
  // A 9M the pilot fires (#309) carries the file the radar held on the jet it
  // went at; the bandit's carry none, nor does a slot a round of ours left.
  it("notes the file our 9M was fired on, and clears it from a reused slot", () => {
    // a remote shooter is a match's other pilot, firing at the jet our radar holds as 9
    const fired = (shooter: 'own' | 'bandit' | 'remote', radar: { stt?: number | null; ls?: number | null }, before?: unknown) =>
      new Function('THREE', 'radar', 'shooter', 'before', `const ownship={ fwd:{ x:1, y:0, z:0 }, pos:{ x:0, y:3000, z:0 }, speed:250 }, other={ fwd:{ x:-1, y:0, z:0 }, pos:{ x:5000, y:3000, z:0 }, speed:250 };
         const MULTIPLAYER=shooter==="remote", bandit=MULTIPLAYER?null:other, remotes=new Map([[9,other]]), RADAR={ stt:radar.stt??null, ls:radar.ls??null, silent:()=>false };
         const missiles=[{ active:false, mesh:{ visible:false }, track:before }], local_offset=()=>({ x:0, y:3000, z:0 }), dress_round=()=>{}, round_words=()=>undefined, round_record=()=>({ name:'9m', simple:{ boost:3 }, infrared:{}, battery:20 }), missile_reach=()=>Infinity, airflow=(st)=>({ wind:{ x:0, y:0, z:0 }, speed:st.speed }), designated=-1, search_target=()=>null;
         ${lift('contact_jet')}
         ${lift('aimed')}${lift('fired_on')}
         ${lift('launch_missile')}
         const st=shooter==="own"?ownship:shooter==="bandit"?bandit:{ fwd:{ x:0, y:0, z:1 }, pos:{ x:0, y:3000, z:-5000 }, speed:250 };
         launch_missile(st, st===bandit?ownship:other); return missiles[0].track;`)(THREE, radar, shooter, before)
    expect(fired('own', { stt: 9 })).toBe(9)
    expect(fired('own', { ls: 9 })).toBe(9)
    expect(fired('own', {}, 4)).toBeNull() // fired with the radar on nothing, in a slot whose last round was on file 4
    expect(fired('bandit', { stt: 9 }, 4)).toBeNull()
    expect(fired('remote', { stt: 9 }, 4)).toBeNull() // another pilot's round at the jet we hold
  })
  // The fire control knows which trackfile it fired a round on (#309), and
  // nothing of what a VISUAL round's seeker later finds.
  it('notes the file each of our rounds was fired on, from what our radar held as it flew', () => {
    expect(spent([{ kind: 'fox3', slot: 2, target: 7, number: 41 }], false, { stt: 7 }).fired).toEqual([['d41', { track: 7, at: 4, words: 'entry2' }]])
    expect(spent([{ kind: 'fox3', slot: 2, target: 7, number: 41 }], false, { ls: 7 }).fired).toEqual([['d41', { track: 7, at: 4, words: 'entry2' }]])
    expect(spent([{ kind: 'fox3', slot: 2, target: 7, number: 41 }], false, { ls: 8 }).fired).toEqual([['d41', { track: null, at: 4, words: 'entry2' }]]) // the seeker took a jet the radar did not hold
    expect(spent([{ kind: 'fox3', slot: 2, target: -1, number: 41 }], false, { stt: 7 }).fired).toEqual([['d41', { track: null, at: 4, words: 'entry2' }]]) // a maddog after nothing
    expect(spent([{ kind: 'fox3', slot: 2, target: 7, number: 41 }], false, { stt: 7, silent: true }).fired).toEqual([['d41', { track: null, at: 4, words: 'entry2' }]])
  })
  // The same for a match's heater (#280): the server may refuse the press,
  // so its round, its launch visual after what the server's seeker took, its
  // sound and its rail all wait on the server's missile event.
  it("flies, spends and sounds our own heater on the server's missile event, after what its seeker took", () => {
    expect(spent([{ kind: 'missile', slot: 2, target: 7 }])).toMatchObject({ msl: 3, sounds: 1, rails: 1, launched: ['viper'] })
    expect(spent([{ kind: 'missile', slot: 2, target: -1 }])).toMatchObject({ msl: 3, launched: [null] }) // nothing in the seeker: unguided
    expect(spent([{ kind: 'missile', slot: 7, target: 2 }])).toMatchObject({ msl: 4, sounds: 0, launched: [] }) // another's heater: his rail, not ours
  })
})

// The kill event tells everyone how a jet was lost. A wreck is nobody's: the
// pilot it carried is gone, and his slot may be someone else's by now.
describe('a kill by a wreck', () => {
  // heard runs net_event's kill and respawn for the pilot on slot 2, slot 7 a
  // remote named VIPER and slot 4 one named HORNET
  function heard(events: Record<string, unknown>[], stores: { own?: Record<string, unknown>; granted?: Record<string, unknown>; shed?: string[]; regranted?: string[] } = {}) {
    const seen = { racks: [] as number[][], granted: stores.granted ?? {}, regranted: stores.regranted, pushed: null as unknown, crashed: [] as unknown[][], fed: [] as unknown[][], blasts: 0, ended: [] as unknown[][], splashed: [] as unknown[], own: { fate: 'battle', intact: true, group: {}, ...(stores.own ? { loadout: stores.own } : {}) } as Record<string, unknown>, left: null as unknown, fallen: new Map<number, unknown>() }
    const remote: { group: { visible: boolean }; downed: boolean; loadout?: string[]; msl?: number; amraam?: number } = { group: { visible: true }, downed: false, ...(stores.shed ? { loadout: stores.shed } : {}) }
    seen.left = new Function(
      'events',
      'seen',
      'remote',
      `const net={ slot:2, names:new Map([[7,'VIPER'],[4,'HORNET'],[2,'ME']]) }, remotes=new Map([[7,remote]]), fallen=seen.fallen, ownship=seen.own, hmd={}, helmet={ fresh:()=>({}) };
       let own_deaths=0, own_kills=0, net_waiting=false, own_killer='HORNET', ejected=true, eject_flag=true, crash_t=3;
       let seat_armed=false, canopy_gone=true, cranked=true, seat_lift=-1, seat_aim=-1; const SEAT_START=1/3;   // the last life's seat fired, its canopy gone by the crank and its bucket low
       const wreck_look=(slot)=>({ look:slot }), wreck_end=(...a)=>seen.ended.push(a), splash_note=(p)=>seen.splashed.push(p), apply_own_state=()=>{}, arrival=(s)=>s, flight_push=()=>{ seen.pushed=[ownship.msl, ownship.amraam, ownship.loadout]; }, flight_tanker_broken=()=>{}, latch=()=>{}, systems_fresh=()=>{};
       const rack_jam=(stations)=>seen.racks.push(stations), crash_ownship=(...a)=>seen.crashed.push(a), feed=(...a)=>seen.fed.push(a), notice=()=>{}, translate=(s)=>s;
       const theatre_point=(p)=>p, explosion_at=()=>seen.blasts++, fall_note=()=>{}, wrecks=[], wreck_flown=()=>({}), wreck_met=()=>({});
       const remote_racks=(st)=>{ if(seen.regranted) st.loadout=seen.regranted; }, remote_magazine=(st)=>st.loadout==null?2:st.loadout.length, rearm_order=()=>{}, dispenser_fill=()=>{}, update_rails=()=>{};
       const belt=()=>578, magazine=()=>6, stores_amraams=()=>[1,2,3,4], loadout=()=>seen.granted, stores_normalize=(lo)=>lo, assign_loadout=(st,lo)=>{ st.loadout=lo; };
       ${lift('regrant')}
       ${lift('net_event')}
       for(const e of events) net_event(e);
       return { own_killer, ejected, crash_t, seat:{ armed:seat_armed, canopy:!canopy_gone, cranked, lift:seat_lift, aim:seat_aim } };`
    )(events, seen, remote)
    return { ...seen, remote }
  }

  // A respawn is a fresh jet: the server rearms it, and the client's magazines
  // must follow, or the trigger refuses rounds the server holds (#280).
  it('rearms the pilot on a respawn, a match’s and single player’s alike', () => {
    const seen = heard([{ kind: 'respawn', slot: 2, state: {} }])
    expect([seen.own.rounds, seen.own.msl, seen.own.amraam]).toEqual([578, 6, 4])
    expect((seen.pushed as unknown[]).slice(0, 2)).toEqual([6, 4]) // the core is trimmed for the full rails, not the last life's empty ones
    expect(lift('reset_ownship')).toContain('regrant(); ownship.rounds=belt(ownship); ownship.msl=magazine(); ownship.amraam=stores_amraams(ownship.loadout||loadout(),ownship.aircraft).length;')
  })

  // A jettison sheds stores for the life it was made in: the server gives the
  // jet its join request back on respawn, and the client hangs it again (#288).
  it('hangs the granted stores again on a respawn after a jettison', () => {
    const full = { '3': { fixture: 'pylon', stores: ['9m'] }, '7': { fixture: 'pylon', stores: ['9m'] } }
    const shed = { '3': { fixture: '', stores: [] }, '7': { fixture: 'pylon', stores: ['9m'] } }
    const seen = heard([{ kind: 'respawn', slot: 2, state: {} }], { own: shed, granted: full })
    expect(seen.own.loadout).toEqual(full)
    expect((seen.pushed as unknown[])[2]).toEqual(full) // hung before flight_push trims the jet for its stores
    const kept = heard([{ kind: 'respawn', slot: 2, state: {} }], { own: full, granted: { ...full } })
    expect(kept.own.loadout).toBe(full) // nothing shed: the loadout is not hung again
    const jammed = { '2': { fixture: 'bru33', stores: ['blu111', 'blu111'], jammed: true } }, sound = { '2': { fixture: 'bru33', stores: ['blu111', 'blu111'] } }
    expect(heard([{ kind: 'respawn', slot: 2, state: {} }], { own: jammed, granted: sound }).own.loadout).toEqual(sound) // nor is a rack jammed in the last life
  })

  it("jams the pilot's own rack on the server's word, and nobody else's", () => {
    expect(heard([{ kind: 'rack', slot: 7, station: 8 }, { kind: 'rack', slot: 2, station: 2 }]).racks).toEqual([[2]])
  })

  // Another pilot's regranted rack: the roster names it in the tick his respawn
  // does, and his fresh magazine is counted from it, not from the jettisoned
  // rack he died with.
  it('counts a remote pilot’s fresh magazine from the rack the roster regranted him', () => {
    const seen = heard([{ kind: 'respawn', slot: 7, state: {} }], { shed: ['9m1', '9m2', '9m3', '9m4'], regranted: ['9m1', '9m2', '9m3', '9m4', '9m5', '9m6'] })
    expect(seen.remote.msl).toBe(6)
    expect(seen.remote.amraam).toBe(4) // his radar rounds too
  })

  it('ends the pilot’s life as a collision with a wreck, naming nobody', () => {
    const seen = heard([{ kind: 'kill', slot: 2, by: -1, cause: 'wreck', other: -1, wreck: 5, position: [0, 0, 0] }])
    expect(seen.crashed).toEqual([['wreck', '', false, 0]])
    expect(seen.fed).toEqual([['wreck', '', 'ME']])
  })

  // One already alight, or with its pilot dead, dies of the fight: the server
  // credits his damager, who is named as any battle death's killer is. An
  // other on the event is never the answer.
  it('names the credited damager, and never an other on the event', () => {
    const seen = heard([{ kind: 'kill', slot: 2, by: 4, cause: 'wreck', other: 7, wreck: 5 }])
    expect(seen.crashed).toEqual([['wreck', 'HORNET', false, 0]])
    expect(seen.fed).toEqual([['wreck', 'HORNET', 'ME']])
    expect(heard([{ kind: 'kill', slot: 2, by: -1, cause: 'wreck', other: 7, wreck: 5 }]).crashed).toEqual([['wreck', '', false, 0]])
  })

  // The pilot alone is lost: his jet flies on as a wreck, and a fireball there
  // would have it flying out of its own explosion.
  it('draws no fireball for a pilot killed or ejected, his own included, and one for every other death', () => {
    const at = { by: 4, position: [1, 2, 3] }
    for (const why of ['eject', 'pilot']) {
      expect(heard([{ kind: why, slot: 7 }, { kind: 'kill', slot: 7, ...at }]).blasts, why).toBe(0)
      expect(heard([{ kind: why, slot: 2 }, { kind: 'kill', slot: 2, ...at }]).crashed, why).toEqual([[why, 'HORNET', true, 0]])
    }
    expect(heard([{ kind: 'kill', slot: 7, ...at }]).blasts).toBe(1)
    expect(heard([{ kind: 'kill', slot: 7, ...at, cause: 'midair', other: 4 }]).blasts).toBe(1)
    expect(heard([{ kind: 'eject', slot: 4 }, { kind: 'kill', slot: 7, ...at }]).blasts).toBe(1) // another's ejection
    expect(heard([{ kind: 'eject', slot: 7 }, { kind: 'kill', slot: 7, ...at }, { kind: 'kill', slot: 7, ...at }]).blasts).toBe(1) // the one kill
    expect(heard([{ kind: 'eject', slot: 7 }, { kind: 'respawn', slot: 7 }, { kind: 'kill', slot: 7, ...at }]).blasts).toBe(1) // a life later
    expect(heard([{ kind: 'shatter', wreck: 5, position: [1, 2, 3] }])).toMatchObject({ blasts: 1, ended: [[5, { x: 1, y: 2, z: 3 }]] })
  })

  it('draws a wreck meeting the sea where the server says, and keeps it for the recording', () => {
    expect(heard([{ kind: 'splash', position: [1, 2, 3] }])).toMatchObject({ blasts: 1, splashed: [{ x: 1, y: 2, z: 3 }] })
    expect(heard([{ kind: 'splash', position: [1, 'x', 3] }, { kind: 'splash' }])).toMatchObject({ blasts: 0, splashed: [] })
  })

  it('keeps how his jet looked for the wreck, for a slot that can be one', () => {
    const seen = heard([{ kind: 'eject', slot: 7 }, { kind: 'pilot', slot: 5000 }, { kind: 'pilot', slot: -1 }, { kind: 'eject' }])
    expect([...seen.fallen]).toEqual([[7, { why: 'eject', told: false, look: { look: 7 } }]])
  })

  // Kept through a respawn, the first death's fate was every later one's, so a
  // wreck's never showed, and the seat stayed fired.
  it('starts the next life with the last one’s end forgotten', () => {
    const seen = heard([{ kind: 'respawn', slot: 2, state: {} }])
    expect([seen.own.fate, seen.own.intact, seen.left]).toEqual([undefined, false, { own_killer: '', ejected: false, crash_t: 0, seat: { armed: true, canopy: true, cranked: false, lift: 1 / 3, aim: 1 / 3 } }]) // the seat armed, the canopy on and the bucket where a flight starts it
  })

  it('tells everyone of another pilot’s, and keeps his last pose hidden until he respawns', () => {
    const seen = heard([{ kind: 'kill', slot: 7, by: -1, cause: 'wreck', other: -1, wreck: 5, position: [1, 2, 3] }])
    expect(seen.fed).toEqual([['wreck', '', 'VIPER']])
    expect([seen.blasts, seen.remote.group.visible, seen.remote.downed]).toEqual([1, false, true])
    expect(heard([{ kind: 'kill', slot: 7, by: 4 }, { kind: 'respawn', slot: 7 }]).remote.downed).toBe(false)
    expect(engine).toContain('const st=remote_for(slot); if(st.downed) pose.alive=false;') // the pose loop draws his last pose as no living jet
  })

  it('still names the other jet in a midair', () => {
    expect(heard([{ kind: 'kill', slot: 2, by: -1, cause: 'midair', other: 7 }]).crashed).toEqual([['midair', 'VIPER', false, 0]])
  })
})

// A match's wrecks are in its recording, and a replay draws them: without them
// a pilot who hit one blew up in an empty sky.
describe('a wreck in the recording', () => {
  const attitudes = /\n\tconst attitude=(\(st\)=>\(\{[\s\S]*?\}\));/.exec(engine)?.[1] ?? ''
  const turn = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), Math.PI / 2) // the nose north: a heading of 0
  // sampled is each list the recorder's wreck code builds over the given samples
  const sampled = (samples: { wrecks: unknown[]; ends?: unknown[] }[]) =>
    new Function(
      'THREE', 'WRECK_KIND', 'aircraft_recorded', 'samples',
      `const degrees=(v)=>v*180/Math.PI, attitude=${attitudes}; let wrecks=[]; const wreck_ends=[];
       ${/\nconst WRECK_OBJECT=[^\n]*\n/.exec(engine)?.[0] ?? ''}${['basis', 'wreck_object', 'wrecks_record', 'wreck_ends_record'].map(lift).join('\n')}
       return samples.map(s=>{ wrecks=s.wrecks; wreck_ends.push(...(s.ends||[])); const list=[]; wrecks_record(list,attitude); wreck_ends_record(list,attitude); return list; });`
    )(THREE, WRECK_KIND, aircraft_recorded, samples) as Recorded[][]
  const earth = point(theatre.outward, { x: 0, y: 0, z: 0 })
  const hulk = (x: number, burning = true) => ({ number: 5, recorded: 4200, team: 'red', burning, group: { position: new THREE.Vector3(x, 0, 0), quaternion: turn } })
  const recorded = () => sampled([{ wrecks: [hulk(0), { number: 6, recorded: 4201, group: null }] }, { wrecks: [hulk(10)] }, { wrecks: [hulk(20)], ends: [{ number: 5, recorded: 4200, team: 'red', x: 25, y: 1, z: 2, turn }] }, { wrecks: [] }])

  it('is an object of its own, posed and burning, never a jet, and its end is where a ram broke it up', () => {
    expect(attitudes).not.toBe('')
    const [first, , last, after] = recorded()
    expect(first).toHaveLength(1) // one not yet drawn is not recorded
    expect(first[0]).toMatchObject({ id: 4200, x: 0, kind: WRECK_KIND, name: 'FA-18C', label: '', colour: 'Red', data: { burning: true } })
    expect(first[0].yaw % 360).toBeCloseTo(0, 6)
    expect(WRECK_KIND).not.toContain('Air')
    expect(last).toHaveLength(1)
    expect(last[0]).toMatchObject({ id: 4200, x: 25, y: 1, z: 2, data: { fate: 'shatter' } })
    expect(after).toEqual([])
    const sample = whole_sample()
    expect(sample).toMatch(/\n\tif\(MULTIPLAYER\) wrecks_record\(list,attitude\);/)
    expect(sample).toMatch(/o\.z=p\.z; \}[^\n]*\n\tif\(MULTIPLAYER\)\{ wreck_ends_record\(list,attitude\); splashes_record\(list\); falls_record\(list,attitude\); \}[^\n]*\n\trecorder\.add/) // after the list is carried into the world frame
  })
  const whole_sample = () => engine.slice(engine.indexOf('\nfunction recording_sample('), engine.indexOf('\nfunction recording_file('))

  it('is not the jet a replay follows, and shatters there once', () => {
    const text = acmi(
      recorded().map((objects, k) => ({ time: k / 10, objects: [...objects.map((o) => ({ ...o, x: earth.x + o.x, y: earth.y + o.y, z: earth.z + o.z }))] })),
      new Date(0),
      't'
    )
    const playback = parse(text)
    expect(playback.own).toBe(-1)
    const drawn = { made: 0, dropped: 0, blasts: [] as number[][], trails: 0, looks: [] as unknown[] }
    const wrecks: { number: number; group: THREE.Group }[] = []
    const step = new Function(
      'THREE', 'WRECK_KIND', 'drawn', 'wrecks', 'playback', 'identify',
      `const playback_gone=new Set(), playback_number=(p,k,f)=>p[k]===undefined?f:+p[k], WRECK_PLAIN={ kind:'fa18c', team:'' }, TANKER_NAME='KC-30A';
       const wreck_build=(w,look)=>{ drawn.made++; drawn.looks.push(look); w.group=new THREE.Group(); }, apply_anim=()=>{}, lenses_update=()=>{}, burn_trail=()=>drawn.trails++, playback_attitude=(pose,q)=>q, explosion_at=(...a)=>drawn.blasts.push(a);
       ${lift('wreck_flown')}
       ${lift('playback_wreck')}
       return (pose)=>playback_wreck(pose,0.1);`
    )(THREE, WRECK_KIND, drawn, wrecks, { information: { Match_multiplayer: '1' } }, identify) as (pose: unknown) => void
    for (const t of [0, 0.1, 0.2, 0.2]) for (const pose of scene(playback, t)) step(pose)
    expect([drawn.made, wrecks.length, wrecks[0].number]).toEqual([1, 1, 4200])
    expect(drawn.looks).toEqual([{ kind: 'fa18c', team: 'red' }])
    expect(drawn.trails).toBeGreaterThan(0)
    expect(drawn.blasts).toHaveLength(1)
    expect(scene(playback, 0.3)).toEqual([])
    expect(engine).toMatch(/if\(type===WRECK_KIND\)\{ seen\.add\(pose\.id\); playback_wreck\(pose,dt\); continue; \}\n[^\n]*\n\t\tif\(!type\.includes\("Air"\)\) continue;/)
    expect(engine).toMatch(/\n\tfor\(let k=wrecks\.length-1;k>=0;k--\) if\(!seen\.has\(wrecks\[k\]\.number\)\) wreck_drop\(k\);/)
  })

  // The server says where a wreck met the sea, not which it was, so each is an
  // object of its own, of the one sample.
  it('keeps where a wreck met the sea, and a replay draws it there once', () => {
    const code = `${/\nconst SPLASH_OBJECT=[^\n]*\n/.exec(engine)?.[0] ?? ''}${['splash_note', 'splashes_record'].map(lift).join('\n')}`
    const [first, second, third] = new Function('SPLASH_KIND', `const worldward=(p)=>({ x:p.x+${earth.x}, y:p.y+${earth.y}, z:p.z+${earth.z} }); ${code}
      const sample=()=>{ const list=[]; splashes_record(list); return list; };
      splash_note({ x:10, y:0, z:0 }); splash_note({ x:20, y:0, z:0 }); const first=sample(), second=sample();
      for(let k=0;k<100;k++) splash_note({ x:k, y:0, z:0 }); return [first,second,sample()];`)(SPLASH_KIND) as Recorded[][]
    expect(first.map((o) => [o.id, o.kind, o.x - earth.x, o.data])).toEqual([[8192, SPLASH_KIND, expect.closeTo(10, 5), { fate: 'splash' }], [8193, SPLASH_KIND, expect.closeTo(20, 5), { fate: 'splash' }]])
    expect([second.length, third.length, new Set([...first, ...third].map((o) => o.id)).size]).toEqual([0, 16, 18]) // each once, and no more than a server can make the game hold
    expect(SPLASH_KIND).not.toContain('Air')
    const playback = parse(acmi([{ time: 0, objects: [] }, { time: 0.1, objects: first }, { time: 0.2, objects: [] }], new Date(0), 't'))
    expect(playback.own).toBe(-1)
    const blasts: unknown[][] = []
    const wreck = (away: number, way: object) => ({ group: { position: { x: first[0].x + away, y: first[0].y, z: first[0].z } }, aircraft: 'f35c', way })
    const wrecks = [{ group: null }, wreck(410, { x: 1, y: 1, z: 1 }), wreck(-60, { x: 90, y: -70, z: 5 }), wreck(-200, { x: 2, y: 2, z: 2 })]
    const step = new Function('blasts', 'wrecks', `const playback_gone=new Set(), explosion_at=(...a)=>blasts.push(a); ${lift('wreck_flown')}\n${lift('wreck_met')}\n${lift('playback_splash')}\n return playback_splash;`)(blasts, wrecks) as (pose: unknown) => void
    for (const t of [0, 0.05, 0.11, 0.15, 0.2]) for (const pose of scene(playback, t)) step(pose) // no frame falls on the sample itself
    expect(blasts.map((b) => b[3])).toEqual(['water', 'water'])
    expect(blasts[0][5]).toMatchObject({ group: null, aircraft: 'f35c', velx: 90, vely: -70, velz: 5 }) // the nearest wreck's way, for its fire's length, and none of its airframe
    wrecks.length = 0; step({ id: 1, x: 0, y: 0, z: 0 }); expect(blasts[2][5]).toEqual({}) // none by: nothing is known of it
    expect(engine).toMatch(/\n\t\tif\(type===SPLASH_KIND\)\{ playback_splash\(pose\); continue; \}/)
  })

  // The same death live and in its replay: a pilot killed or ejected leaves his jet flying.
  it('draws no fireball in a replay for a pilot whose jet flew on, and one for any other death', () => {
    const blasts = (properties: Record<string, string>, id: number) => {
      const seen: unknown[] = []
      new Function('seen', 'end', `const playback={ own:1 }, ownship={}, playback_jets=new Map(), theatre={ inward:{ plain:true } }; const explosion_at=(...a)=>seen.push(a); ${lift('playback_death')}\n playback_death(end)`)(seen, { id, time: 0, x: 0, y: 0, z: 0, properties })
      return seen.length
    }
    for (const id of [1, 17]) expect([blasts({ Fate: 'eject', Intact: '1' }, id), blasts({ Fate: 'eject' }, id), blasts({ Fate: 'wreck', Intact: '0' }, id)], String(id)).toEqual([0, 1, 1])
    const crash = lift('crash_ownship').replace(/ as any/g, '')
    const died = (intact: boolean) => {
      const seen: unknown[] = [], ownship = { pos: {}, group: {}, fate: undefined as unknown, intact: undefined as unknown }
      const inert: unknown = new Proxy(function () {}, { get: () => inert, apply: () => inert })
      const vars: Record<string, unknown> = { crash_t: 0, mission_done: false, MULTIPLAYER: true, DEV_MODE: false, ownship, explosion_at: (...a: unknown[]) => seen.push(a), bandit_pending: () => false }
      const scope = new Proxy(vars, { has: (_, k) => typeof k === 'string' && k !== 'undefined', get: (t, k) => (k === Symbol.unscopables ? undefined : k in t ? t[k as string] : inert), set: (t, k, v) => ((t[k as string] = v), true) })
      new Function('scope', 'intact', `with (scope) { ${lift('lost')}${crash} crash_ownship('eject','',${intact}) }`)(scope, intact)
      return [seen.length, ownship.intact, ownship.fate]
    }
    expect([died(true), died(false)]).toEqual([[0, true, 'eject'], [1, false, 'eject']])
    const jet = (intact: boolean) => ({ id: 1, x: earth.x, y: earth.y, z: earth.z, roll: 0, pitch: 0, yaw: 0, name: 'FA-18C', label: 'P', colour: 'Blue' as const, kind: 'Air+FixedWing', data: { fate: 'eject', intact } })
    const text = acmi([true, false].map((intact, k) => ({ time: k, objects: [jet(intact)] })), new Date(0), 't')
    expect(text.match(/Intact=\d/g)).toEqual(['Intact=1', 'Intact=0']) // a later life's, not carried over
    expect(engine).toContain('...(ownship.fate?{fate:ownship.fate,intact:!!ownship.intact}:{})')
  })
})

type Life = Recorded['data'] | null
// track is a recording's samples a tenth of a second apart, each object's data in each of them, null where it is not there
const track = (objects: Record<number, Life[]>) =>
  acmi(
    Array.from({ length: Math.max(...Object.values(objects).map((l) => l.length)) }, (_, k) => ({
      time: k / 10,
      objects: Object.entries(objects).flatMap(([id, lives], lane): Recorded[] => {
        if (!lives[k]) return []
        const p = point(theatre.outward, { x: 20 * k, y: 3000, z: 500 * lane })
        return [{ id: +id, x: p.x, y: p.y, z: p.z, roll: 0, pitch: 0, yaw: 90, name: 'FA-18C', label: 'P' + id, colour: 'Blue', kind: 'Air+FixedWing', data: lives[k] ?? undefined }]
      }),
    })),
    new Date(0),
    't'
  )
// replay flies a recording back through the engine's own frame of it, parking
// the pilot's jet as the camera's update does, with everything that only draws
// or sounds inert. step advances it, and frames is what each step left: the
// clock, whether the pilot's jet is where it was last posed, and his banner.
// blasts are the bursts drawn: when, whose (by the lane it flew in) and the kind.
// more is what else of the engine a test runs, by name, and what those stand on.
function replay(text: string, view = 'chase', more: { names?: string[]; vars?: Record<string, unknown>; lines?: string } = {}) {
  type Frame = { clock: number; shown: boolean; fate: unknown; killer: unknown; ejected: unknown; crash: unknown }
  const names = ['playback_arm', 'playback_local', 'playback_messages', 'playback_own', 'playback_jet', 'playback_fallen', 'playback_death', 'playback_life', 'playback_seek', 'playback_step', 'lost', 'own_park', 'playback_radar', 'playback_aimed', 'forecast', ...(more.names ?? [])]
  const real = new Set(['Math', 'Number', 'Set', 'Map', 'String', 'JSON', 'Float64Array', 'NaN', 'Infinity', 'undefined', 'parseFloat', 'parseInt'])
  const inert: unknown = new Proxy(function () {}, { get: (_, k) => (k === Symbol.toPrimitive ? () => 0 : k === Symbol.iterator ? () => [][Symbol.iterator]() : inert), apply: () => inert, construct: () => inert as object })
  const jets = new Map<number, unknown>(), blasts: { clock: number; lane: number; kind: unknown }[] = [], drawn: { clock: number; ids: number[] }[] = []
  const ownship = { group: { visible: true, position: new THREE.Vector3(), quaternion: inert, userData: {} }, pos: new THREE.Vector3(), fate: undefined as unknown }
  const jet = () => ({ group: { visible: false, position: new THREE.Vector3(), quaternion: new THREE.Quaternion() }, pos: new THREE.Vector3(), fwd: new THREE.Vector3() })
  const rounds: { clock: number; darts: { number: number; store: string; radar: boolean; ship: number; burning?: boolean; position: number[]; velocity: number[] }[] }[] = []
  const home = point(theatre.outward, { x: 0, y: 3000, z: 0 }), side = point(theatre.outward, { x: 0, y: 3000, z: 500 })
  // + 0: lane 0's projection can fall a hair below zero, and rounds to -0, which toEqual tells from 0
  const lane = (p: THREE.Vector3) => Math.round(p.clone().sub(new THREE.Vector3(home.x, home.y, home.z)).dot(new THREE.Vector3(side.x - home.x, side.y - home.y, side.z - home.z)) / 250000) + 0
  const vars: Record<string, unknown> = {
    THREE, ownship, text, SPLASH_KIND, WRECK_KIND, playback_parse: parse, playback_scene: scene, playback_items: items, playback_number: number, playback_deaths: deaths,
    theatre: { inward: { plain: true } }, cfg: { view }, STATE: new Proxy({}, { get: (_, k) => ({ position: 0, velocity: 3, attitude: 6 } as Record<string, number>)[String(k)] ?? 100 }), playback_out: new Float64Array(200),
    playback: null, playback_held: false, playback_ends: [], playback_ended: 0, playback_absent: false, playback_gone: new Set(), playback_jets: new Map(), playback_rounds: new Map(), playback_fired: new Map(), playback_counts: new Map(), playback_words: new Map(), wrecks: [],
    crash_t: 0, mission_done: false, own_killer: '', ejected: false, sim_time: 0,
    playback_fired_on: new WeakMap(), forecasts: new Map(), launched: new Map(), FORECAST: 0.5, forecast_turn: 0, forecast_made: -1, stores_guidance: stores.guidance, stores_identity: stores.identity, playback_ships: new Map([[3, 0]]), round_predict: () => ({ active: 5, impact: 20 }),
    PLAYBACK_ASTRAY: new Function(`${/\nconst PLAYBACK_ASTRAY=[^;]*;/.exec(engine)![0]}\nreturn PLAYBACK_ASTRAY;`)(),
    sync_core: (o: Float64Array) => ownship.pos.set(o[0], o[1], o[2]),
    datum: (st: { pos: THREE.Vector3 }) => st.pos,
    remote_for: (id: number) => (jets.has(id) ? jets.get(id) : jets.set(id, jet()).get(id)),
    explosion_at: (x: number, y: number, z: number, kind: unknown) => blasts.push({ clock: vars.playback_clock as number, lane: lane(new THREE.Vector3(x, y, z)), kind }),
    draw_darts: (darts: (typeof rounds)[number]['darts']) => rounds.push({ clock: vars.playback_clock as number, darts }),
    out: {} as Record<string, (n: number) => void>,
    ...more.vars,
  }
  const scope = new Proxy(vars, { has: (_, k) => typeof k === 'string' && !real.has(k), get: (t, k) => (k === Symbol.unscopables ? undefined : k in t ? t[k as string] : inert), set: (t, k, v) => ((t[k as string] = v), true) })
  new Function('scope', `with (scope) { ${/\nconst PARKED=[^\n]*\n/.exec(engine)?.[0] ?? ''}${more.lines ?? ''}${names.map(lift).join('\n')}
    out.step=(dt)=>{ playback_step(dt); own_park(); }; out.seek=playback_seek; playback_arm(text); }`)(scope)
  const out = vars.out as Record<string, (n: number) => void>, duration = (vars.playback as { duration: number }).duration
  expect(duration).toBeGreaterThan(0)
  const step =(dt: number): Frame => {
    out.step(dt)
    drawn.push({ clock: vars.playback_clock as number, ids: [...(vars.playback_jets as Map<number, { group: { visible: boolean } }>)].filter(([, st]) => st.group.visible).map(([id]) => id) })
    return { clock: vars.playback_clock as number, shown: ownship.group.position.distanceTo(ownship.pos) < 1, fate: ownship.fate, killer: vars.own_killer, ejected: vars.ejected, crash: vars.crash_t }
  }
  // through steps to a moment, and is the frames on the way; the last lands on it exactly
  const through = (until: number, dt = 0.05): Frame[] => {
    const frames: Frame[] = []
    while ((vars.playback_clock as number) < until && frames.length < 2000) frames.push(step(Math.min(dt, until - (vars.playback_clock as number))))
    return frames
  }
  const seek = (t: number) => {
    out.seek(t)
    vars.playback_held = false // the end holds it
  }
  return { step, through, blasts, drawn, rounds, seek, duration, group: ownship.group, weapons: () => vars.playback_weapons as { key: string; aim: unknown; name: string; track: unknown; forecast: { active: number; impact: number } | null }[], jet: (id: number) => (vars.playback_jets as Map<number, { pos: THREE.Vector3 }>).get(id)! }
}
const many = (n: number, data: Life): Life[] => Array.from({ length: n }, () => data)

// What a jet lets go as a bomb (a bomb, a rocket, a flare, an anti-ship missile)
// is an object of its own in a recording, and a replay draws it along its path.
// What it jettisons is not, and tumbles off the jet.
describe('a replay of what falls as a bomb does', () => {
  const BOMB = 0x200001
  const at = (x: number, lane: number, fallen = 0) => point(theatre.outward, { x, y: 3000 - fallen, z: 500 * lane })
  const names = new Function(`return ${/BOMB_NAMES=(\{[^}]*\})/.exec(engine)![1]}`)() as Record<string, string>
  const slot = (...held: string[]) => ({ fixture: 'pylon', stores: held })
  type Falling = Partial<Omit<Recorded, 'round'>> & { round?: Record<string, unknown> }
  // recording is the pilot's jet, another's beside it, and what has been let go, a tenth of a second a sample
  const recording = (samples: { loadout?: unknown; falling?: Falling }[]) =>
    acmi(
      samples.map(({ loadout, falling }, k) => ({
        time: k / 10,
        objects: [
          { id: 1, ...at(20 * k, 0), roll: 0, pitch: 0, yaw: 90, name: 'FA-18C', label: 'P1', colour: 'Blue', kind: 'Air+FixedWing', ...(loadout ? { data: { stores: JSON.stringify(loadout) } } : {}) },
          { id: 12, ...at(20 * k, 2), roll: 0, pitch: 0, yaw: 90, name: 'FA-18C', label: 'P12', colour: 'Red', kind: 'Air+FixedWing' },
          ...(falling ? [{ id: BOMB, ...at(20 * k, 1, 4 * k), roll: 0, pitch: -30, yaw: 90, name: 'BLU-111', label: '', colour: 'Blue', kind: BOMB_KIND, ...falling, round: { shooter: 1, ...falling.round } }] : []),
        ] as Recorded[],
      })),
      new Date(0),
      't'
    )
  const model = () => {
    const whole = new THREE.Group(), hung = new THREE.Group()
    hung.name = 'hung'
    whole.add(new THREE.Mesh(), hung)
    return whole
  }
  const watch = (text: string, protos: Record<string, THREE.Object3D> = { blu111: model() }, carriage?: unknown) => {
    const pieces = new Set<THREE.Object3D>(), dropped: string[] = [], opened: number[] = [], flames: boolean[] = [], flares: unknown[][] = [], fetched: string[] = [], owners: unknown[] = []
    const shone = { frames: 0 }, jets = new Map<number, unknown>()
    const r = replay(text, 'chase', {
      names: ['playback_falling', 'playback_piece', 'playback_bomb', 'playback_loadout', 'playback_attitude', 'held_piece', 'store_held', 'bomb_add', 'bombs_clear'],
      lines: `${/\nconst _pf=[^\n]*\n/.exec(engine)![0]}const D2R=Math.PI/180;`,
      vars: {
        Object, cfg: { view: 'chase', shadows: true }, BOMB_KIND, BOMB_NAMES: names, FLARE: 'luu2', bombs: new Map(), MOTORS: { missile: 'missile', zuni: 'zuni' },
        scene: { add: (o: THREE.Object3D) => pieces.add(o), remove: (o: THREE.Object3D) => pieces.delete(o) },
        missile_protos: protos, round_kinds: KINDS, round_flown: flown, init_missile_model: (kind: string) => fetched.push(kind),
        stores_ordnance: stores.ORDNANCE, stores_normalize: stores.normalize, stores_entries: stores.entries, stores_carried: stores.carried,
        assign_loadout: (st: { loadout: unknown }, loadout: unknown) => (st.loadout = loadout),
        separate_debris: (_: unknown, gone: string[]) => dropped.push(...gone),
        playback_released: released, playback_looked: 0,
        rocket_piece: () => { const piece = model(); pieces.add(piece); return piece },
        flare_piece: () => null,
        flare_fall: (...told: unknown[]) => flares.push(told),
        flares_shine: () => shone.frames++,
        bomb_open: (_: unknown, __: string, open: number) => opened.push(open),
        bomb_flame: (b: { lit: boolean; owner: unknown }, burning: boolean) => { b.lit = true; owners.push(b.owner); flames.push(burning) },
        remote_for: (id: number) => (jets.has(id) ? jets : jets.set(id, { group: { visible: false, position: new THREE.Vector3(), quaternion: new THREE.Quaternion(), userData: { exterior: { points: { carriage } } } }, pos: new THREE.Vector3(), fwd: new THREE.Vector3() })).get(id),
      },
    })
    return { r, pieces, dropped, opened, flames, flares, fetched, owners, shone }
  }
  const full = { 2: slot('blu111'), 5: slot('tank') }, let_go = { 2: slot(''), 5: slot('tank') }, light = { 2: slot(''), 5: slot('') }
  const burst = { round: { fate: 'burst' } }
  const dropping = [{ loadout: full }, { loadout: full }, { loadout: let_go, falling: {} }, { loadout: let_go, falling: {} }, { loadout: light, falling: {} }, { loadout: light, falling: {} }, { loadout: light, falling: burst }, { loadout: light }, { loadout: light }]
  // where is how far a piece stands from where the recording has the bomb at a moment
  const where = (piece: THREE.Object3D, clock: number) => {
    const p = at(200 * clock, 1, 40 * clock)
    return piece.position.distanceTo(new THREE.Vector3(p.x, p.y, p.z))
  }

  it('draws a bomb once, its nose along its path, from the sample it was let go on to the one it burst on', () => {
    const { r, pieces } = watch(recording(dropping))
    for (let k = 0; k < 26; k++) {
      const { clock } = r.step(0.03) // no frame falls on a sample until the last of the fall
      expect(pieces.size, String(clock)).toBe(clock >= 0.2 && clock < 0.6 - 1e-9 ? 1 : 0)
      for (const piece of pieces) {
        expect(where(piece, clock)).toBeLessThan(0.2)
        const nose = new THREE.Vector3(1, 0, 0).applyQuaternion(piece.quaternion)
        expect([nose.x, nose.y, nose.z]).toEqual([expect.closeTo(Math.cos(Math.PI / 6), 5), expect.closeTo(-0.5, 5), expect.closeTo(0, 5)])
        expect(piece.getObjectByName('hung')!.visible).toBe(false) // its arming wire stays with the jet
        piece.traverse((o) => o instanceof THREE.Mesh && expect(o.castShadow).toBe(true))
      }
    }
    expect(r.blasts.map((b) => b.lane)).toEqual([1])
  })
  it('does not drop it as a jettison too, and still drops what was jettisoned', () => {
    const { r, dropped } = watch(recording(dropping))
    r.through(0.35, 0.03)
    expect(dropped).toEqual([])
    r.through(0.8, 0.03)
    expect(dropped).toEqual(stores.entries(5, slot('tank')).filter((name) => !stores.entries(5, slot('')).includes(name)))
    const thrown = watch(recording(dropping.map(({ loadout }) => ({ loadout })))) // the same bomb, with none recorded falling
    thrown.r.through(0.35, 0.03)
    expect(thrown.dropped).toEqual(stores.entries(2, slot('blu111')).filter((name) => !stores.entries(2, slot('')).includes(name)))
  })
  it('tells a bomb let go from its twin jettisoned with it, or after it', () => {
    const pair = { 2: slot('blu111'), 3: slot('blu111') }, none = { 2: slot(''), 3: slot('') }, one = { 2: slot(''), 3: slot('blu111') }
    const bomb = (station: number) => stores.carried(station, slot('blu111')).map((c) => c.name)
    const together = watch(recording([{ loadout: pair }, { loadout: pair }, { loadout: none, falling: {} }, { loadout: none, falling: {} }]))
    together.r.through(0.3, 0.05)
    expect(together.dropped).toEqual(bomb(3))
    const after = watch(recording([{ loadout: pair }, { loadout: one, falling: {} }, { loadout: one, falling: {} }, { loadout: none, falling: {} }, { loadout: none, falling: {} }]))
    after.r.through(0.4, 0.05)
    expect(after.dropped).toEqual(bomb(3))
  })
  it('opens and burns as recorded, and one from before those were kept does neither', () => {
    const round = (open: number, motor?: boolean) => ({ falling: { name: 'AGM-88', round: { open, ...(motor === undefined ? {} : { motor }) } } })
    const { r, opened, flames, owners } = watch(recording([{}, round(0), round(0), round(1, true), round(1, true), round(1, false), round(1, false)]), { agm88: model() })
    r.through(0.18, 0.03)
    expect([opened.every((open) => open === 0), opened.length > 0, flames]).toEqual([true, true, []])
    r.through(0.25, 0.07)
    expect(opened[opened.length - 1]).toBeCloseTo(0.5, 5) // between two samples
    r.through(0.6, 0.05)
    expect(opened[opened.length - 1]).toBe(1)
    expect([flames[0], flames[flames.length - 1]]).toEqual([true, false])
    expect(owners.every((owner) => owner === null)).toBe(true) // the pilot's launch is not heard again
    const old = watch(recording(dropping))
    old.r.through(0.5, 0.03)
    expect([old.pieces.size, old.opened, old.flames]).toEqual([1, [], []])
  })
  it('is where the moment has it after a seek either way, and drops nothing', () => {
    const { r, pieces, dropped } = watch(recording(dropping))
    r.through(0.5, 0.03)
    dropped.length = 0
    const [first] = pieces
    r.seek(0.1)
    expect(pieces.size).toBe(0)
    r.step(0)
    expect(pieces.size).toBe(0)
    r.seek(0.35)
    r.step(0)
    expect([...pieces].map((piece) => [piece === first, where(piece, 0.35) < 0.2])).toEqual([[false, true]])
    expect(dropped).toEqual([])
  })
  it('goes when the recording loses it with no end, and hangs where it was when the recording stops', () => {
    const lost = watch(recording([{}, { falling: {} }, { falling: {} }, {}, {}, {}]))
    lost.r.through(0.15, 0.03)
    expect(lost.pieces.size).toBe(1)
    lost.r.through(0.24, 0.03)
    expect([lost.pieces.size, lost.r.blasts]).toEqual([0, []])
    const stopped = watch(recording([{}, { falling: {} }, { falling: {} }, { falling: {} }]))
    stopped.r.through(stopped.r.duration, 0.03)
    stopped.r.step(0)
    expect([...stopped.pieces].map((piece) => where(piece, 0.3) < 0.2)).toEqual([true])
    const burst_last = watch(recording([{}, { falling: {} }, { falling: {} }, { falling: burst }]))
    burst_last.r.through(burst_last.r.duration, 0.03)
    burst_last.r.step(0)
    expect([burst_last.pieces.size, burst_last.r.blasts.length]).toEqual([0, 1])
  })
  it("waits for a model still on its way, and takes the one the jet's own stations hang", () => {
    const protos: Record<string, THREE.Object3D> = {}, late = watch(recording(dropping), protos)
    late.r.through(0.3, 0.05)
    expect([late.pieces.size, new Set(late.fetched)]).toEqual([0, new Set(['blu111'])])
    protos.blu111 = model()
    late.r.step(0.05)
    expect([...late.pieces].map((piece) => piece.userData.round)).toEqual(['blu111'])
    const plain = { gbu122: { round: { part: 'x', kind: 'gbu12_plain' } } }, falling = { name: 'GBU-12', round: { shooter: 12 } }
    const other = watch(recording([{}, { falling }, { falling }, { falling }]), { gbu12: model(), gbu12_plain: model() }, plain)
    other.r.through(0.25, 0.05)
    expect([...other.pieces].map((piece) => piece.userData.round)).toEqual(['gbu12_plain'])
  })
  it('draws a rocket out of its tube with its own flame, and hands a flare its fall and the scene its light', () => {
    const rocket = watch(recording([{}, { falling: { name: 'Zuni', round: { open: 0, motor: true } } }, { falling: { name: 'Zuni', round: { open: 0, motor: true } } }]))
    rocket.r.through(0.15, 0.05)
    expect([...rocket.pieces].map((piece) => piece.userData.burns)).toEqual(['zuni'])
    expect([rocket.opened, rocket.flames.length > 0]).toEqual([[], true]) // its fins stand open from the tube
    const falling = { name: 'LUU-2', round: { open: 1, motor: true } }, flare = watch(recording([{}, { falling }, { falling }]))
    const before = flare.shone.frames
    flare.r.through(0.15, 0.05)
    expect(flare.flares[0].slice(1)).toEqual([1, true, 0.05])
    expect(flare.flames).toEqual([])
    expect(flare.shone.frames - before).toBe(3)
  })
  it('is recorded with how far it stands open, and its motor once that has lit', () => {
    const place = { position: new THREE.Vector3(), velocity: new THREE.Vector3(100, -50, 0), owner: 'pilot' }
    const flare = { ...place, store: 'luu2', piece: null }
    new Function('flare', `${lift('flare_fall')}\n flare_fall(flare,0.7,true,0.1)`)(flare)
    const bombs = new Map<number, unknown>([[1, { ...place, store: 'blu111' }], [2, { ...place, store: 'bsu86', open: 0.4 }], [3, { ...place, store: 'agm88', open: 0, lit: true, burns: true }], [4, { ...place, store: 'zuni', lit: true, burns: false }], [5, flare]])
    const list: Recorded[] = []
    new Function('bombs', 'bomb_ends', 'BOMB_NAMES', 'BOMB_KIND', 'list', `const BOMB_OBJECT=0; ${lift('bombs_record')}\n bombs_record(list,()=>1)`)(bombs, [{ ...place, number: 6, store: 'blu111', fate: 'burst' }], names, BOMB_KIND, list)
    expect(list.map((o) => o.round)).toEqual([
      { shooter: 1, open: 0 },
      { shooter: 1, open: 0.4 },
      { shooter: 1, open: 0, motor: true },
      { shooter: 1, open: 0, motor: false },
      { shooter: 1, open: 0.7, motor: true },
      { shooter: 1, fate: 'burst' }, // its end leaves both as they were
    ])
  })
})

// The ships' missiles are in a recording as a jet's are, and a replay draws each
// as the missile it was, smoking as a ship's does. Its end is not written, only
// her burst among her weapons' rows: it flies on until the sample it is gone from.
describe("a replay of the ships' missiles", () => {
  const at = (x: number, lane: number) => point(theatre.outward, { x, y: 3000, z: 500 * lane })
  const text = acmi(
    Array.from({ length: 6 }, (_, k) => ({
      time: k / 10,
      objects: [
        { id: 1, ...at(20 * k, 0), roll: 0, pitch: 0, yaw: 90, name: 'FA-18C', label: 'P1', colour: 'Blue', kind: 'Air+FixedWing' },
        ...(k <= 3 ? [{ id: 4194304 + 5, ...at(60 * k, 1), roll: 0, pitch: 0, yaw: 90, name: 'RIM-116', label: 'RAM', colour: 'Blue', kind: 'Weapon+Missile', round: { shooter: 3, target: 1, seeker: 'pitbull', motor: k < 2 } }] : []),
        ...(k <= 3 ? [{ id: 300, ...at(60 * k, 2), roll: 0, pitch: 0, yaw: 90, name: 'AIM-120C', label: '120C', colour: 'Blue', kind: 'Weapon+Missile', round: { shooter: 1, motor: true, ...(k === 3 ? { fate: 'life' } : {}) } }] : []),
      ] as Recorded[],
    })),
    new Date(0),
    't'
  )
  const r = replay(text)
  r.through(0.5, 0.03) // no frame falls on a sample
  const drawn = (id: number) => r.rounds.map(({ clock, darts }) => ({ clock, dart: darts.find((d) => d.number === id) }))
  const along = (p: number[]) => {
    const from = at(0, 0), to = at(1, 0)
    return (p[0] - from.x) * (to.x - from.x) + (p[1] - from.y) * (to.y - from.y) + (p[2] - from.z) * (to.z - from.z)
  }
  it('draws hers as what it was, from where it was, with her smoke', () => {
    const hers = drawn(4194304 + 5).filter(({ dart }) => dart)
    expect(hers.length).toBeGreaterThan(10)
    for (const { clock, dart } of hers) {
      expect(dart).toMatchObject({ store: 'rim116', radar: false, ship: 0, burning: clock < 0.2 }) // the Rolling Airframe homes on heat since its own record was written (2026-12-28): it is drawn as a heater, and the AIM-120C below as a radar round
      expect(along(dart!.position)).toBeCloseTo(600 * clock, 0)
    }
    expect(drawn(300).every(({ dart }) => !dart || (dart.ship === -1 && dart.radar))).toBe(true) // a jet's is no ship's, and its AIM-120C is drawn as a radar round
  })
  it('flies one whose end was not written on until the sample it is gone from, and holds one that ended where it did', () => {
    const last = (id: number) => drawn(id).filter(({ dart }) => dart).slice(-1)[0]
    expect(last(4194304 + 5).clock).toBeGreaterThan(0.37)
    expect(last(4194304 + 5).clock).toBeLessThan(0.4)
    expect(along(last(4194304 + 5).dart!.position)).toBeGreaterThan(220)
    expect(along(last(300).dart!.position)).toBeCloseTo(180, 0)
    expect(engine).toMatch(/if\(t\) playback_ships\.set\(t\.id,b\.number\);/)
  })
})

// A replay's weapon view (#298) reads each of the pilot's rounds from the
// recording: its name for the caption, the jet it is locked to, which it looks
// at, and what the cockpit knew of it
// (#309): the radar's file on the jet it was fired at, by the AIM-120's recorded
// support or the radar's own lock for a 9M, and the AIM-120's countdown.
describe("a replay's weapon view", () => {
  it("names the pilot's round and looks at the jet it is locked to", () => {
    const at = (k: number, lane: number, x = 20 * k) => point(theatre.outward, { x, y: 3000, z: 500 * lane })
    const text = acmi(
      Array.from({ length: 4 }, (_, k) => ({
        time: k / 10,
        objects: [
          { id: 1, ...at(k, 0), roll: 0, pitch: 0, yaw: 90, name: 'FA-18C', label: 'P1', colour: 'Blue', kind: 'Air+FixedWing' },
          { id: 12, ...at(k, 1), roll: 0, pitch: 0, yaw: 90, name: 'FA-18C', label: 'P12', colour: 'Red', kind: 'Air+FixedWing' },
          { id: 300, ...at(k, 0, 100 + 60 * k), roll: 0, pitch: 0, yaw: 90, name: 'AIM-120C', label: '120C', colour: 'Blue', kind: 'Weapon+Missile', round: { shooter: 1, target: 12, seeker: 'pitbull', motor: true } },
        ] as Recorded[],
      })),
      new Date(0),
      't'
    )
    const r = replay(text)
    r.through(0.25)
    const [round] = r.weapons()
    expect(round).toMatchObject({ key: 'r300', name: 'AIM-120C' })
    const jet = r.jet(12).pos
    expect(round.aim).toEqual({ x: jet.x, y: jet.y, z: jet.z })
  })
  it('marks the jet a round was fired at while the radar held him, and counts the AIM-120 down', () => {
    const at = (k: number, lane: number, x = 20 * k) => point(theatre.outward, { x, y: 3000, z: 500 * lane })
    const missile = (id: number, k: number, name: string, round: Record<string, unknown>) =>
      ({ id, ...at(k, 0, 100 + 60 * k), roll: 0, pitch: 0, yaw: 90, name, label: name, colour: 'Blue', kind: 'Weapon+Missile', round: { shooter: 1, target: 12, motor: true, ...round } }) as Recorded
    const text = acmi(
      Array.from({ length: 10 }, (_, k) => ({
        time: k / 10,
        objects: [
          ...(k <= 7 ? [{ id: 1, ...at(k, 0), roll: 0, pitch: 0, yaw: 90, name: 'FA-18C', label: 'P1', colour: 'Blue', kind: 'Air+FixedWing', data: { ...(k < 2 ? { radar: 'stt', lock: 12 } : k < 5 ? { radar: 'sil', target: 12 } : { radar: 'tws', target: 12 }), ...(k === 7 ? { fate: 'pilot' } : {}) } }] : []), // locked, silent on his L&S, his L&S again, and killed
          { id: 12, ...at(k, 1), roll: 0, pitch: 0, yaw: 90, name: 'FA-18C', label: 'P12', colour: 'Red', kind: 'Air+FixedWing' },
          missile(300, k, 'AIM-120C', { seeker: 'pitbull', support: k < 2 || k >= 7 }),
          missile(301, k, 'AIM-9M', { seeker: 'loose' }),
          ...(k >= 2 ? [missile(302, k, 'AIM-9M', { seeker: 'track' })] : []),
        ] as Recorded[],
      })),
      new Date(0),
      't'
    )
    const r = replay(text)
    r.through(0.15)
    const jet = r.jet(12).pos
    const held = Object.fromEntries(r.weapons().map((w) => [w.key, w]))
    expect(held.r300).toMatchObject({ track: { x: jet.x, y: jet.y, z: jet.z } })
    expect(held.r300.forecast!.active).toBeCloseTo(4.9, 5) // forecast on the first frame, at 0.05 s, and counted down since
    expect(held.r300.forecast!.impact).toBeCloseTo(19.9, 5)
    expect(held.r301).toMatchObject({ track: { x: jet.x, y: jet.y, z: jet.z }, forecast: null }) // its seeker lost, which the cockpit cannot know
    r.through(0.35)
    const lost = Object.fromEntries(r.weapons().map((w) => [w.key, w]))
    expect(lost.r300.track).toBeNull() // its support gone with the lock
    expect(lost.r301.track).toBeNull()
    expect(lost.r302.track).toBeNull()
    r.through(0.65)
    const again = Object.fromEntries(r.weapons().map((w) => [w.key, w]))
    expect(again.r300.track).toBeNull() // the radar on him again, but not this round's support
    expect(again.r300.forecast!.active).toBeCloseTo(4.4, 5) // past the half second: nothing to forecast from, so the last counts down
    expect(again.r301.track).not.toBeNull() // the radar holds the jet it was fired at again
    expect(again.r302.track).toBeNull() // fired with the radar silent
    r.through(0.85)
    const dead = Object.fromEntries(r.weapons().map((w) => [w.key, w]))
    expect(dead.r300).toMatchObject({ track: null, forecast: null }) // its support written again, but the pilot is dead
  })
})

// A match's recording holds several of the pilot's lives on one object: he is
// written once as he dies, not at all until he respawns, and then alive again.
describe('a replay of more than one life', () => {
  const alive = { struck: 3 }, gone = null
  // ended is how the replay leaves the pilot at the recording's end: the bursts
  // drawn, the fate and killer the banner reads, and whether he left in the seat
  const ended = (lives: Life[]) => {
    const r = replay(track({ 1: lives })), { fate, killer, ejected, crash } = r.through(r.duration).pop()!
    return { blasts: r.blasts.length, fate, killer, ejected, crash }
  }
  const battle = { struck: 3, fate: 'battle', killer: 'VIPER', intact: false }

  it('does not end a pilot who respawned and left alive by the death before', () => {
    expect(ended([alive, battle, gone, gone, alive, alive])).toEqual({ blasts: 1, fate: undefined, killer: '', ejected: false, crash: 0 })
    const p = parse(track({ 1: [alive, battle, gone, gone, alive, alive] })), during = scene(p, 0.15)[0] // the death itself is still there, at its own sample
    expect([during.properties.Fate, during.properties.Killer]).toEqual(['battle', 'VIPER'])
  })
  it('ends the last life by its own death, the same as the first or another', () => {
    expect(ended([alive, battle, gone, gone, alive, battle])).toEqual({ blasts: 2, fate: 'battle', killer: 'VIPER', ejected: false, crash: 3 })
    expect(ended([alive, battle, gone, gone, alive, { struck: 3, fate: 'wreck', intact: false }])).toEqual({ blasts: 2, fate: 'wreck', killer: '', ejected: false, crash: 3 })
  })
  it('reads each ejection of several, and no life’s by the one before', () => {
    const eject = { struck: 3, fate: 'eject', intact: true, eject: true }
    expect(ended([alive, eject, gone, gone, alive, eject])).toEqual({ blasts: 0, fate: 'eject', killer: '', ejected: true, crash: 3 })
    expect(ended([alive, eject, gone, gone, alive, battle])).toEqual({ blasts: 1, fate: 'battle', killer: 'VIPER', ejected: false, crash: 3 })
    expect(ended([alive, eject, gone, gone, alive, { struck: 3, fate: 'battle' }]).blasts).toBe(1) // one that says nothing of his jet was no ejection
    expect(ended([alive, eject, gone, gone, alive])).toMatchObject({ blasts: 0, ejected: false, crash: 0 })
  })
  it('keeps an end through the samples it stands for without a break, as a fallen bandit’s second of grace did', () => {
    expect(ended([alive, battle, battle, battle])).toMatchObject({ blasts: 1, fate: 'battle' }) // written once, and held
  })
  // A pull the server's kill overtook: the seat fired here for a sample or two
  // before the word came that the pilot was killed or the jet lost, and the
  // life ended without it. Held, the Eject the recording wrote read as one.
  it('reads a pull the server overtook as no ejection', () => {
    const pulled = { struck: 3, eject: true }
    expect(ended([alive, pulled, { struck: 3, fate: 'pilot', intact: true, killer: 'VIPER' }])).toMatchObject({ fate: 'pilot', killer: 'VIPER', ejected: false, crash: 3 })
    expect(ended([alive, pulled, pulled, battle])).toMatchObject({ blasts: 1, fate: 'battle', ejected: false, crash: 3 })
  })
})

// The pilot is in none of a match's samples while he waits to respawn, and his
// jet hung where he died until his next life.
describe('the pilot’s own jet between two lives in a replay', () => {
  const alive = { struck: 0 }
  // dead from 0.5 s to 1.1 s, with another jet flying on throughout
  const match = (end: Life) => track({ 1: [...many(5, alive), end, ...many(5, null), ...many(10, alive)], 17: many(21, alive) })
  const battle = match({ struck: 0, fate: 'battle', killer: 'VIPER', intact: false })
  const waiting = (t: number) => t > 0.51 && t < 1.09, flying = (t: number) => t < 0.49 || t > 1.11

  it('is out of sight from his death to his next life, and then back, in every view of it from outside', () => {
    for (const view of ['chase', 'flypast', 'weapon', 'ddi']) {
      const frames = replay(battle, view).through(2)
      const seen = (when: (t: number) => boolean) => [...new Set(frames.filter((f) => when(f.clock)).map((f) => f.shown))]
      expect([view, seen(flying), seen(waiting)]).toEqual([view, [true], [false]])
    }
  })
  it('keeps the cockpit he sits in where he died, in the cockpit view', () => {
    expect(replay(battle, 'cockpit').through(2).every((f) => f.shown)).toBe(true)
  })
  it('is moved, not hidden, and the replay of the others runs on', () => {
    const r = replay(battle)
    r.through(0.8)
    expect([r.group.visible, r.drawn[r.drawn.length - 1].ids]).toEqual([true, [17]])
  })
  it('is under the banner of his death until then, and under none after it', () => {
    for (const f of replay(battle).through(2)) {
      if (waiting(f.clock)) expect(f).toMatchObject({ fate: 'battle', killer: 'VIPER', crash: 3 })
      if (flying(f.clock)) expect(f).toMatchObject({ fate: undefined, killer: '', ejected: false, crash: 0 })
    }
  })
  it('is wherever the recording has it after a seek, forwards or back', () => {
    const r = replay(battle)
    const at = (t: number) => {
      r.seek(t)
      return r.step(0)
    }
    expect(at(0.8)).toMatchObject({ shown: false, fate: 'battle', crash: 3 })
    expect(at(1.5)).toMatchObject({ shown: true, fate: undefined, crash: 0 })
    expect(at(0.8)).toMatchObject({ shown: false, fate: 'battle', crash: 3 })
    expect(at(0.2)).toMatchObject({ shown: true, fate: undefined, crash: 0 })
  })
  it('is out of sight where the recording does not say how he died, under no banner', () => {
    for (const f of replay(match(alive)).through(2)) {
      if (waiting(f.clock) && f.clock > 0.61) expect(f).toMatchObject({ shown: false, crash: 0 })
      if (flying(f.clock)) expect(f.shown).toBe(true)
    }
  })
})

// Only an object's last sample could end it, so a match drew one death of each
// jet's, if it was the last thing that jet did, and none but the pilot's were
// recorded at all.
describe('the deaths in a replay', () => {
  const alive = { struck: 0 }
  const battle = { struck: 9, fate: 'battle', killer: 'VIPER', intact: false }, eject = { struck: 2, fate: 'eject', intact: true, eject: true }
  // lane 0 the pilot: dies at 0.5 s and flies again from 1.1 s; lane 1 another: ejects at 0.8 s, flies again, is shot
  // down at 1.9 s and flies again; lane 2 dies at 1.2 s for good; lane 3 goes out of range and comes back
  const match = track({
    1: [...many(5, alive), battle, ...many(5, null), ...many(19, alive)],
    17: [...many(8, alive), eject, ...many(5, null), ...many(5, alive), battle, ...many(4, null), ...many(6, alive)],
    18: [...many(12, alive), { struck: 0, fate: 'midair', killer: 'P17', intact: false }],
    19: [...many(4, alive), ...many(5, null), ...many(21, alive)],
  })
  const every = [{ lane: 0, kind: 'own', at: 0.5 }, { lane: 2, kind: undefined, at: 1.2 }, { lane: 1, kind: undefined, at: 1.9 }]
  const named = (blasts: { clock: number; lane: number; kind: unknown }[], within: number) => blasts.map((b) => ({ lane: b.lane, kind: b.kind, at: every.find((w) => w.lane === b.lane && b.clock >= w.at - 1e-9 && b.clock < w.at + within)?.at }))

  it('are each drawn once, at their own time, with a fireball where the jet was lost too', () => {
    const r = replay(match)
    r.through(r.duration, 0.02)
    expect(named(r.blasts, 0.021)).toEqual(every)
  })
  it('are drawn by a frame that passes over them, and over whole lives', () => {
    const r = replay(match)
    r.through(r.duration, 0.7)
    expect(named(r.blasts, 0.71)).toEqual(every)
  })
  it('are drawn again after a seek back, and not by a seek past them', () => {
    const r = replay(match)
    r.through(r.duration)
    r.seek(0)
    r.through(r.duration)
    expect(named(r.blasts, 0.051)).toEqual([...every, ...every])
    r.blasts.length = 0
    r.seek(1.5)
    r.through(r.duration)
    expect(named(r.blasts, 0.051)).toEqual(every.slice(2))
  })
  it('are once each while the replay is held on one', () => {
    const r = replay(match)
    r.through(0.5)
    for (let k = 0; k < 5; k++) r.step(0)
    expect(r.blasts).toHaveLength(1)
  })
  it('are the pilot’s last alone in a recording from before any other was kept', () => {
    const r = replay(track({ 1: [...many(8, alive), { struck: 9, fate: 'battle' }], 17: [...many(4, alive), ...many(6, null), ...many(5, alive)], 18: many(6, alive) }))
    r.through(r.duration)
    expect(r.blasts.map((b) => [b.lane, b.kind])).toEqual([[0, 'own']])
    expect(r.blasts[0].clock).toBeCloseTo(0.8, 6)
  })

  it('are drawn where they happened, in the engine’s frame', () => {
    const blasts: number[][] = [], end = { id: 17, time: 0, ...point(theatre.outward, { x: 100, y: 3000, z: -50 }), properties: { Fate: 'battle' } }
    new Function('theatre', 'earth_point', 'explosion_at', 'end', `const playback={ own:1 }, playback_jets=new Map(); ${lift('playback_death')}\n playback_death(end)`)(theatre, point, (...a: number[]) => blasts.push(a), end)
    expect(theatre.inward.plain).toBeFalsy()
    expect(blasts).toEqual([[expect.closeTo(100, 3), expect.closeTo(3000, 3), expect.closeTo(-50, 3), undefined, undefined, {}]])
  })

  // recorded runs net_event over a match seen by slot 2, slot 7 a red remote
  // and wreck 5 drawn, the match ending (net_finish) after a step's events
  // where it says so, and is the recorder's list for each sample: the remotes
  // it is drawing, and the wrecks broken up, the splashes and the deaths since
  // the last
  type Step = { events?: Record<string, unknown>[]; visible?: boolean; end?: boolean }
  function recorded(steps: Step[], record = true) {
    const attitudes = /\n\tconst attitude=(\(st\)=>\(\{[\s\S]*?\}\));/.exec(engine)?.[1] ?? ''
    const st = { group: { visible: true, quaternion: new THREE.Quaternion(), userData: {} }, pos: { x: 100, y: 3000, z: -50 }, name: 'VIPER', struck: 4, spent: 60, speed: 250, downed: false }
    const loop = /\n\tif\(MULTIPLAYER&&net\)\{ for\(const \[slot,st\] of remotes\.entries\(\)\)[\s\S]*?\n(?=\tif\(MULTIPLAYER\) wrecks_record)/.exec(engine)?.[0] ?? ''
    const lists = new Function(
      'THREE', 'channels', 'WRECK_KIND', 'SPLASH_KIND', 'aircraft_recorded', 'st', 'steps', 'record',
      `const ownship={}, own_aircraft=()=>'fa18c', STANDARD='fa18c', degrees=(v)=>v*180/Math.PI, attitude=${attitudes}, MULTIPLAYER=true, cfg={ record }, fallen=new Map(), remotes=new Map([[7,st]]);
       let net={ slot:2, names:new Map([[7,'VIPER'],[4,'HORNET']]), teams:new Map([[7,'red']]), emitters:new Map(), leave:()=>{} };
       let own_deaths=0, own_kills=0, list=[], session_over=false, eject_flag=false, match_mode='furball';
       const match_started=0, lounge_stop=()=>{}, net_record=()=>{}, scene={ remove:()=>{} }, jet_owned=()=>[];
       const worldward=(p)=>({ x:p.x+1000, y:p.y, z:p.z }), theatre_point=(p)=>p, presented=(s)=>s.pos, burning_stores=()=>[], parachute_state=()=>null, alighted_none=()=>{}, explosion_at=()=>{}, feed=()=>{}, notice=()=>{}, translate=(s)=>s, wreck_look=()=>null, remote_racks=()=>{}, remote_magazine=()=>2, rearm_order=()=>{}, update_rails=()=>{}, drogue_text=()=>undefined;
       const add=(s,id,label,colour,mode,data)=>list.push({ id, label, colour, x:s.pos.x+1000, y:s.pos.y, z:s.pos.z, name:'FA-18C', kind:'Air+FixedWing', data });
       ${/\nconst SPLASH_OBJECT=[^\n]*\n/.exec(engine)?.[0] ?? ''}${/\nconst falls=[^\n]*\n/.exec(engine)?.[0] ?? ''}${/\nconst wrecks=[^\n]*\n/.exec(engine)?.[0] ?? ''}
       wrecks.push({ number:5, recorded:4200, team:'red', group:{ position:new THREE.Vector3(), quaternion:new THREE.Quaternion() } });
       ${['jet_named', 'remote_identity', 'remote_data', 'fall_note', 'falls_record', 'basis', 'wreck_object', 'wreck_flown', 'wreck_met', 'wreck_end', 'wreck_ends_record', 'splash_note', 'splashes_record', 'wreck_drop', 'wrecks_clear', 'welcome_mode', 'net_finish', 'net_event'].map(lift).join('\n')}
       return steps.map((s)=>{ for(const e of s.events||[]) net_event(e); if(s.end) net_finish('over'); if(s.visible!==undefined) st.group.visible=s.visible; list=[]; ${loop} wreck_ends_record(list,attitude); splashes_record(list); falls_record(list,attitude); return list; });`
    )(THREE, channels, WRECK_KIND, SPLASH_KIND, aircraft_recorded, st, steps, record) as Recorded[][]
    return { lists, loop }
  }
  const kill = (more: Record<string, unknown> = {}) => ({ kind: 'kill', slot: 7, by: 4, position: [140, 2990, -60], ...more })

  it('are recorded as another pilot is killed: once, where his fireball was, with how and by whom', () => {
    const { lists, loop } = recorded([{}, { events: [kill()] }, {}, { events: [{ kind: 'respawn', slot: 7 }], visible: true }, {}])
    expect(loop).not.toBe('')
    expect(lists.map((l) => l.map((o) => [o.id, o.x, !!o.data?.fate]))).toEqual([[[17, 1100, false]], [[17, 1140, true]], [], [[17, 1100, false]], [[17, 1100, false]]])
    expect(lists[1][0]).toMatchObject({ label: 'VIPER', colour: 'Red', name: 'FA-18C', kind: 'Air+FixedWing', y: 2990, z: -60, data: { fate: 'battle', intact: false, killer: 'HORNET', struck: 4, rounds: 60, tas: 250 } })
    expect(lists[1][0].yaw).toBeCloseTo(90, 6) // as he flew: the nose along x, east
  })
  it('are recorded where his jet was, and as the pilot’s alone, when it flies on without him', () => {
    for (const why of ['eject', 'pilot']) expect(recorded([{}, { events: [{ kind: why, slot: 7 }, kill({ by: -1 })] }]).lists[1]).toMatchObject([{ id: 17, x: 1100, y: 3000, z: -50, data: { fate: why, intact: true, killer: '' } }])
  })
  it('are recorded with the cause the server gives', () => {
    const fate = (more: Record<string, unknown>) => recorded([{ events: [kill(more)] }]).lists[0][0].data
    expect(fate({ by: -1, cause: 'midair', other: 4 })).toMatchObject({ fate: 'midair', killer: 'HORNET' })
    expect(fate({ by: -1, cause: 'wreck', other: -1, wreck: 5 })).toMatchObject({ fate: 'wreck', killer: '' })
    expect(fate({ by: 7 })).toMatchObject({ fate: 'battle', killer: '' }) // credited to himself is to nobody
  })
  it('are followed by a sample without him, however soon he flies again', () => {
    const { lists } = recorded([{}, { events: [kill(), { kind: 'respawn', slot: 7 }], visible: true }, {}, {}])
    expect(lists.map((l) => l.map((o) => o.data?.fate))).toEqual([[undefined], ['battle'], [], [undefined]])
  })
  it('are kept for the sample that comes, and no more of them than a match can have made in the time, or a flight not recorded', () => {
    expect(recorded([{ events: Array.from({ length: 40 }, () => kill()) }]).lists[0]).toHaveLength(1) // one to an aircraft
    expect(recorded([{ events: [kill()] }], false).lists[0]).toEqual([])
    expect(lift('fall_note')).toContain('falls.length>=ENDS')
    expect(recorded([{ events: [kill({ position: [140, NaN, 0] })] }]).lists[0]).toMatchObject([{ x: 1100, y: 3000, z: -50 }]) // a place that is none
  })
  // The server sends a finishing tick's events and then its end back to back,
  // with no sample between: a joust's midair or trade, a claimed win, a
  // loser's ejection. Gone with the match, the opponent's last death never
  // reached the recording, and his jet vanished from its replay.
  it('are recorded when the match ends on the tick that killed him, with the wrecks broken up and the splashes of that tick', () => {
    const { lists } = recorded([{}, { events: [{ kind: 'shatter', wreck: 5, position: [10, 20, 30] }, { kind: 'splash', position: [40, 0, 50] }, kill()], end: true }, {}])
    expect(lists.map((l) => l.map((o) => [o.id, o.data?.fate]))).toEqual([[[17, undefined]], [[4200, 'shatter'], [8192, 'splash'], [17, 'battle']], []])
    expect(lists[1][0]).toMatchObject({ x: 1010, y: 20, z: 30 })
    expect(lists[1][2]).toMatchObject({ label: 'VIPER', x: 1140, data: { fate: 'battle', intact: false, killer: 'HORNET' } })
  })
  it('come back out of the recording as they went in', () => {
    const earth = point(theatre.outward, { x: 0, y: 3000, z: 0 })
    const { lists } = recorded([{}, { events: [kill()] }, {}, { events: [{ kind: 'respawn', slot: 7 }], visible: true }, {}, { events: [{ kind: 'eject', slot: 7 }, kill({ by: -1 })] }, {}])
    const playback = parse(acmi(lists.map((l, k) => ({ time: k / 10, objects: l.map((o) => ({ ...o, x: earth.x + o.x, y: earth.y, z: earth.z + o.z, roll: 0, pitch: 0, yaw: 0 })) })), new Date(0), 't'))
    expect(deaths(playback).map((d) => [d.id, d.time, d.properties.Fate, d.properties.Intact, d.properties.Killer])).toEqual([[17, 0.1, 'battle', '0', 'HORNET'], [17, 0.5, 'eject', '1', undefined]])
  })

  // The single-player bandit's death was written over a second, its jet hanging
  // where it died and its fireball at the end of it.
  it('have the bandit’s written once too, as it is destroyed, and none for one left flying without its pilot', () => {
    const record = (moments: { enemy: boolean; destroyed?: boolean }[]) =>
      new Function('moments', `let has_enemy=true; const bandit={ group:{ visible:true } }; ${lift('bandit_record')}
        return moments.map((m)=>{ has_enemy=m.enemy; if(m.destroyed){ bandit.fated=5; bandit.written=false; } return bandit_record(); });`)(moments)
    expect(record([{ enemy: true }, { enemy: false, destroyed: true }, { enemy: false }, { enemy: false }])).toEqual(['alive', 'death', 'gone', 'gone'])
    expect(record([{ enemy: true }, { enemy: false }])).toEqual(['alive', 'gone']) // stood down, not destroyed
    expect(lift('bandit_destroy')).toContain('bandit.fated=sim_time; bandit.written=false;')
    expect(lift('recording_sample')).toMatch(/\n\tif\(!MULTIPLAYER&&bandit\.group&&bandit_record\(\)!=="gone"\)\n\t\tadd\(bandit,2,/)
    expect(lift('recording_sample')).toContain('...(bandit.fate?{fate:bandit.fate,intact:!bandit.fated,...(bandit.killer?{killer:bandit.killer}:{})}:{})')
    expect(lift('reset_ownship')).toContain('bandit.fate=undefined; bandit.fated=undefined;')
    const coasting = { struck: 8, fate: 'pilot', intact: true }
    const fight = (end: Life[]) => {
      const r = replay(track({ 1: many(20, alive), 2: [...many(5, alive), ...many(5, coasting), ...end] }))
      r.through(r.duration, 0.02)
      return r.blasts.map((b) => [b.lane, b.kind, Math.round(b.clock * 10) / 10])
    }
    expect(fight([{ ...coasting, intact: false }])).toEqual([[1, undefined, 1]])
    expect(fight([])).toEqual([])
    expect(fight([{ struck: 8, fate: 'sea', intact: false }])).toEqual([[1, 'water', 1]])
  })
})

// The pilot's own jet once it is lost: in a match its airframe flies on as a
// wreck, and left at the crash it hung beside it; in single player it stood
// whole in its own fireball, and behind the menu after it.
describe('the pilot’s own jet after his death', () => {
  const parked = (view: string, crash = 3, done = false) => {
    const ownship = { group: { visible: true, position: new THREE.Vector3(1, 2, 3) } }
    new Function('THREE', 'ownship', 'cfg', 'crash_t', 'mission_done', `const playback_absent=false, datum=()=>new THREE.Vector3(100,3000,-50);${/\nconst PARKED=[^\n]*\n/.exec(engine)?.[0] ?? ''}${lift('lost')}${lift('own_park')}\n own_park()`)(THREE, ownship, { view }, crash, done)
    return ownship.group
  }
  it('is out of sight in every view but the cockpit, which keeps its cockpit where he died', () => {
    for (const view of ['chase', 'flypast', 'weapon']) expect(parked(view).position.y, view).toBeLessThan(-1e6)
    expect(parked('cockpit').position.toArray()).toEqual([100, 3000, -50])
  })
  it('is moved, not hidden: its light leaving the scene would recompile every material at the kill', () => {
    expect(parked('chase').visible).toBe(true)
  })
  it('stays out of sight once the fireball is over and the mission with it', () => {
    expect(parked('chase', 0, true).position.y).toBeLessThan(-1e6)
    expect(parked('cockpit', 0, true).position.toArray()).toEqual([100, 3000, -50])
  })
  it('stays put alive', () => {
    expect(parked('chase', 0).position.toArray()).toEqual([1, 2, 3])
  })
  it('is seen to before the camera is placed, every frame', () => {
    expect(engine).toMatch(/\nfunction update_camera\(dt\)\{\n\tconst firstPerson[^\n]*\n\town_park\(\);/)
    expect(engine).toMatch(/\n\tcamera\.layers\.set\(0\); if\(!pit\) camera\.layers\.enable\(LAYER_OWN\);/)
  })
})
