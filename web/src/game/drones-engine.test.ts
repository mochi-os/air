// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import * as THREE from 'three'
import { describe, expect, it, vi } from 'vitest'

vi.mock('@mochi/web', () => ({ getErrorMessage: (_error: unknown, fallback: string) => fallback }))

import { AHEAD, blended, dropping, drones, falling, lamps, LINGER, need, PAD, parted, posed, Route, routed, shows, standing, UNMEASURED, waiting } from './drones'
import { row as helicopter } from './h125'
import { light as sky_light } from './sky'
import { attitude, between, HOME, point, theatre, vector } from './earth'
import { place } from './fleet'
import { surface } from './impact'
import { within } from './helmet'
import { angle } from './missiles'

// The engine's half of free flight's drones (#371, #374): which it lays, how
// the pilot's weapons, radar and eyes meet them, what becomes of one that is
// hit, and which models each is drawn with. engine.ts cannot be imported (WebGL
// at module scope), so its block is run against stand-ins, with the real
// routes, frames and surface test. AIR_ENGINE_SOURCE points a negative control
// at a scratch copy.
const engine = readFileSync(process.env.AIR_ENGINE_SOURCE ?? fileURLToPath(new URL('./engine.ts', import.meta.url)), 'utf8')
const first = engine.search(/\n\/\/ =+ drones\n/)
const last = engine.indexOf('\nfunction apply_anim(')
const plain = (text: string) => text.replace(/ as any/g, '')
const block = plain(engine.slice(first, last))
// one function's whole text, from its keyword to its matching brace
function lift(name: string): string {
  const start = engine.search(new RegExp(`\\nfunction\\*? ${name}\\(`)) + 1
  if (start < 1) throw new Error(`${name} not found in engine.ts`)
  let depth = 0
  for (let i = engine.indexOf('{', engine.indexOf(')', start)); i < engine.length; i++) {
    if (engine[i] === '{') depth++
    else if (engine[i] === '}' && --depth === 0) return plain(engine.slice(start, i + 1))
  }
  throw new Error(`${name} never closes`)
}
const line = (pattern: RegExp) => {
  const found = pattern.exec(engine)?.[0]
  if (!found) throw new Error(`${pattern} not found in engine.ts`)
  return found
}
const LIFTED = ['jets_refresh', 'jets_all', 'jets_other', 'screen_size', 'stage_for', 'stage_limits', 'stages_stores', 'stages_attach', 'stage_show', 'stage_pass', 'separate_debris', 'panel_node', 'panel_show', 'panel_fall',
  'bandit_wrecked', 'contact_put', 'contact_foe', 'contact_jet', 'contacts', 'hud_target', 'look_target', 'seeker_sees', 'aimed', 'fired_on', 'amraam_prey', 'hunted', 'splash', 'check_collisions', 'swept', 'ahead', 'make_state', 'strobing', 'jet_lit', 'model_drop'] as const
const CALLED = ['drones_step', 'drones_dress', 'drones_aim', 'drones_harm', 'drone_pick', 'hulk_of', 'foes', 'jet_destroy', 'model_worn', 'drones_light', ...LIFTED] as const

interface Jet {
  slot: number
  hulk: number
  aircraft: string
  name: string
  shown?: boolean
  plain?: boolean
  fell?: number
  torn?: number
  shorn?: Record<string, boolean>
  speed: number
  pos: THREE.Vector3
  fwd: THREE.Vector3
  velx: number
  vely: number
  velz: number
  tanker?: boolean
  downed?: boolean
  drone?: unknown
  group: THREE.Group
}
type Wounds = { fire?: number[]; burning?: boolean; killed?: boolean; mask?: number; thrust?: number; wings?: number[]; leak?: number; hits?: number; downed?: boolean }
type Any = (...a: unknown[]) => unknown

const WIDE = 10 // m, the span of the stand-in models
// distant is a kind's distant models: a 10 m wide airframe laid through a mesh
// matrix, as a packed file has it, and the other parts the engine looks for.
function distant(): THREE.Group {
  const far = new THREE.Group()
  far.userData.albedo = new THREE.Color(0.3, 0.3, 0.3)
  for (const name of ['airframe', 'up', 'down', 'burner', 'far', 'blades', 'disc', 'pylon']) {
    const mesh = new THREE.Mesh(name === 'airframe' ? new THREE.PlaneGeometry(1, 1, 1, 10).rotateX(Math.PI / 2) : new THREE.BufferGeometry(), new THREE.MeshBasicMaterial())
    mesh.name = name
    if (name === 'airframe') mesh.scale.set(4, 1, WIDE)
    far.add(mesh)
  }
  return far
}
// whole is a kind's full model, with the outer half of each wing a part of its
// own where the kind has them to shed.
function whole(): THREE.Group {
  const model = new THREE.Group()
  for (const name of ['body', 'wing_left', 'wing_right']) {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshBasicMaterial())
    mesh.name = name
    model.add(mesh)
  }
  return model
}

const KINDS = ['f22', 'rafale', 'j20'] // those the stand-in build has every piece of
const LIGHTS = {
  position_left: { position: [-2, 0, -5], colour: 'red' },
  position_right: { position: [-2, 0, 5], colour: 'green' },
  position_tail: { position: [-8, 1, 0], colour: 'white' },
  formation_left: { position: [2, 0, -1], colour: 'green' },
}
const STROBE = { strobe_above: { position: [0, 1, 0], colour: 'red' } }
function world(options: Record<string, unknown> = {}) {
  const log: unknown[][] = []
  const note = (name: string, answer?: unknown) => (...a: unknown[]) => {
    log.push([name, ...a])
    return answer
  }
  const sheds = { left: 'wing_left', right: 'wing_right' }
  const models: Record<string, Record<string, unknown>> = Object.fromEntries(
    KINDS.map((kind) => [kind, { length: 18, far: `${kind}-far`, exterior: { url: `${kind}.glb`, points: { points: { stores: ['pylon'], lights: { ...LIGHTS, ...(kind === 'rafale' ? {} : STROBE) }, ...(kind === 'j20' ? {} : { sheds }) } } } }])
  )
  models.su57 = { length: 20, exterior: { url: 'su57.glb', points: { points: {} } } } // no distant model: not laid
  models.f35a = { length: 15.7, far: 'f35a-far', exterior: { url: 'f35a.glb', points: { points: {} } } } // the core has no airframe for it: not laid
  const wounds = new Map<number, Wounds>()
  const places: { hulk: number; x: number; y: number; z: number }[] = []
  const loads = new Map<string, () => void>()
  const scope: Record<string, unknown> = {
    THREE, JETS: 6, pod_near: () => Infinity, glance: 0, view_field: () => 45, DRONE_LINGER: LINGER, drones_listed: drones, drone_falling: falling, drone_calls: need, drone_parted: parted, drone_posed: posed, drone_lamps: lamps, drone_shows: shows, drone_blended: blended, sky_light, drone_routed: routed, drone_dropping: dropping, drone_waiting: waiting,
    LAMPS: { red: 0xff0000, green: 0x00ff00, white: 0xffffff }, POINT_HEIGHT: 1620, light_dot: null, screen_point: (m: THREE.PointsMaterial, size: number) => Object.assign(m, { size }), sim_time: 0.5, drones_standing: standing, UNMEASURED,
    CATALOGUE: [{ kind: 'fa18c', name: 'F/A-18C Hornet' }],
    aircraft_planned: (open: boolean) => (open ? [['f22', 'F-22A Raptor'], ['rafale', 'Rafale EH'], ['j20', 'J-20 Mighty Dragon']].map(([kind, name]) => ({ kind, name })) : []),
    earth_point: point, earth_vector: vector, earth_attitude: attitude, theatre, impact_surface: surface,
    MULTIPLAYER: false, playback: null, net: null, has_enemy: false, battle_rigged: true, STRIKE: false, DEV_MODE: false, presenting: true, D2R: Math.PI / 180, SEA: 3,
    cfg: { task: 'free', callsign: 'CHRIS', shadows: false },
    ship_place: place, hand: null, ship_under: () => undefined, ship_stow: () => {}, with_ship: (_ship: unknown, f: () => unknown) => f(), carrier_model: null, obstacles: { buildings: [], posts: [] }, ground_height: () => -1e9, homeward: (p: unknown) => p,
    AIRCRAFT_MODELS: models, LAYER_MIRROR: 3, BATTLE: { explode: 4 }, TANKER_ALONE: 127,
    ownship: { pos: new THREE.Vector3(8360, 3048, 9330), fwd: new THREE.Vector3(1, 0, 0), velx: 200, vely: 0, velz: 0, group: Object.assign(new THREE.Group(), { userData: { hasModel: 'fa18c' } }) },
    bandit: { harm: {}, pos: new THREE.Vector3(), group: Object.assign(new THREE.Group(), { visible: false }) },
    jets_stale: true, stage_dots: null, remotes: new Map<number, Jet>(), wrecks: [], falling: [], mirror_mats: [], scene: new THREE.Scene(), camera: new THREE.PerspectiveCamera(45),
    fleet: { fa18c: {} }, fleet_exterior: {}, fleet_loading: {}, fleet_far: {},
    battle_hulk: (hulk: number, kind: string) => { log.push(['hulk', hulk, kind]); return kind !== 'f35a' },
    flight_parked_burst: note('parked'), battle_targets: note('targets'), battle_aim: (st: Jet) => ({ position: st.pos }), battle_tick: 7,
    battle_blast: (hulk: number, _burst: unknown, _aim: unknown, identity: number) => { log.push(['blast', hulk, identity]); return { kill: hulk === scope.doomed, impacts: [] } },
    battle_wounds: () => ({ places, wound: (hulk: number) => ({ fire: [0, 0], burning: false, killed: false, mask: 0, thrust: 0, wings: [0, 0], leak: 0, hits: 0, damaged: 0, downed: false, ...wounds.get(hulk) }) }),
    init_far_model: note('far'),
    init_external_model: (kind: string) => { log.push(['full', kind]); return new Promise<void>((settle) => loads.set(kind, settle)) },
    apply_model_to: (g: THREE.Group, kind: string) => {
      const object = (scope.fleet_exterior as Record<string, { proto: THREE.Group }>)[kind].proto.clone(true), spec = models[kind].exterior as { points: { points: object } }
      g.add(object)
      const held = g.userData.stages as { holder: THREE.Object3D } | undefined
      held?.holder.removeFromParent()
      Object.assign(g.userData, { hasModel: kind, flames: ['lit'], exterior: { object, points: spec.points.points } })
      ;(scope.attach as Any)(g, kind)
    },
    jet_worn: note('worn'), jet_owned: () => [{ dispose: note('disposed') }], jet_kind: (kind: string) => kind, own_aircraft: () => 'fa18c', model_release: note('release'),
    ARRIVING: Number(/\bARRIVING=(\d+)/.exec(engine)![1]),
    model_ready: function* (object: THREE.Object3D) { log.push(['ready', object.name, object.visible]); yield true; yield true }, // a frame given up at each
    remote_drop: (slot: number) => { const st = (scope.remotes as Map<number, Jet>).get(slot); log.push(['drop', slot]); (scope.remotes as Map<number, Jet>).delete(slot); scope.jets_stale = true; if (st) { st.group.visible = false; (scope.scene as THREE.Scene).remove(st.group) } },
    tanker_fallen: note('tanker'), feed: note('feed'), notice: note('notice'), translate: (key: string) => key, explosion_at: (_x: number, _y: number, _z: number, kind: string) => log.push(['explosion', kind]), flight_debris_lay: note('debris'), hit_sparks: (x: number, y: number, z: number, _vx: number, _vy: number, _vz: number, st: Jet) => log.push(['sparks', st.name, Math.round(x), Math.round(y), Math.round(z)]),
    bandit_destroy: note('bandit'), crash_ownship: note('crash'), burn_trail: note('burn'), engine_smoke: note('smoke'), leak_trail: note('leaking'), audio_pass: note('pass'), audio_remote: note('roar'), jet_named: (st: Jet) => st.aircraft, airframe: () => ({ engines: 2 }), contrail_engines: () => [{ spool: 0.8, reheat: 0 }, { spool: 0.8, reheat: 0 }], cannon: () => ({ rate: 100 }), audio_remote_drop: note('hush'),
    on_stop: (f: () => void) => { scope.stop = f },
    _v: new THREE.Vector3(), _seek_to: new THREE.Vector3(), crash_t: 0, designated: -1, contact_list: [], contact_records: [], stores_laden: () => 0, burners: () => [0, 0], search_target: () => null, wrap_axis: (v: number) => v, carrier_start: () => false, look_ship: () => null,
    RADAR: { silent: () => false, stt: null, ls: null }, radar_record: () => ({ radar: { field: Math.cos((7.5 * Math.PI) / 180) } }), missile_angle: angle, helmet: { within },
    seeker_toward: (st: Jet, into: THREE.Vector3) => into.copy(st.pos).sub((scope.ownship as Jet).pos).normalize(), flight_debt: () => 0.01, bandit_acc: 0.02, cheat: () => false, hit_flash: 0, audio_hit: () => {}, posed: [], apply_anim: () => {}, world_up: new THREE.Vector3(0, 1, 0),
    ...options,
  }
  const code = `with (scope) {
    let jets_every=[], jets_rest=[];
    ${line(/\nconst STAGES=[^\n]*\n/)}${line(/\nconst DOT_SIZE=[^\n]*\n/)}${line(/\nconst stage_cache=[^\n]*\n/)}${line(/\nconst _stage_eye=[^\n]*\n/)}${line(/\nconst PANELS=[^\n]*\n/)}${line(/\nconst BESIDE=[^\n]*\n/)}
    ${LIFTED.filter((name) => name !== 'model_drop').map(lift).join('\n')}
    ${block}
    scope.attach=stages_attach;
    const look=(list)=>{ camera.getWorldPosition(_stage_eye); return stage_pass(list,0); }; // as update_stages does
    return { ${CALLED.join(', ')}, look, up:()=>drones_up, full:()=>drones_up.filter(st=>st.dressed), next:()=>drone_next, hold:(on)=>{ drones_held=on; }, brought, limits:DRONE_SLOT };
  }`
  const run = new Function('scope', code)(scope) as Record<(typeof CALLED)[number], Any> & { up(): Jet[]; full(): Jet[]; next(): Jet | null; hold(on: boolean): void; look(list: Jet[]): number; brought: Set<string> }
  const of = (name: string) => log.filter((l) => l[0] === name).map((l) => l.slice(1))
  const far = scope.fleet_far as Record<string, unknown>
  const w = {
    ...run, scope, log, of, wounds, places, loads, far,
    remotes: scope.remotes as Map<number, Jet>,
    camera: scope.camera as THREE.PerspectiveCamera,
    jet: (kind: string) => run.up().find((st) => st.aircraft === kind)!,
    frames: (n: number, dt = 1 / 60) => { for (let i = 0; i < n; i++) { scope.glance = (scope.glance as number) + dt; run.drones_step(dt); run.drones_dress() } },
    // seen lays them and gives every kind its distant models, until all are
    // drawn, with the view too far off for any to want its full one
    seen: () => { w.camera.position.set(0, 3000, 900000); w.frames(1); for (const kind of KINDS) far[kind] = distant(); w.frames(20); return w },
    // arrive ends a full model's fetch, with the model or without it
    arrive: async (kind: string, came = true) => {
      if (came) { (scope.fleet as Record<string, unknown>)[kind] = {}; (scope.fleet_exterior as Record<string, unknown>)[kind] = { proto: whole(), glass: [] } }
      loads.get(kind)!()
      for (let i = 0; i < 4; i++) await Promise.resolve()
    },
    // beside looks at one from the west, where no other flies within reach of the view
    beside: (st: Jet, metres: number) => { w.camera.position.copy(st.pos).add(new THREE.Vector3(-metres, 0, 0)) },
    // zoomed looks from so far off at a drone, or away from it, at a zoom
    zoomed: (st: Jet, metres: number, zoom: number, away = false) => {
      w.beside(st, metres)
      w.camera.fov = 45 / zoom
      w.camera.far = 1e6
      w.camera.updateProjectionMatrix()
      w.camera.lookAt(away ? w.camera.position.clone().multiplyScalar(2).sub(st.pos) : st.pos)
      w.camera.updateMatrixWorld()
    },
  }
  return w
}
const FULL = (18 * 1080) / (2 * Math.tan(Math.PI / 8)) // reference pixels an 18 m jet spans at a metre, at 45 degrees
const ranges = { full: FULL / (UNMEASURED.medium * 2), fetched: FULL / (UNMEASURED.medium * AHEAD * 1.3), clear: FULL / (UNMEASURED.medium * AHEAD * 0.7) }

it("takes the whole of the engine's block", () => {
  expect([first > 0, last > first]).toEqual([true, true])
})

describe('laying the drones', () => {
  it('lays each that has every piece, under a slot and a body of its own, unseen until its distant models can be drawn', () => {
    const w = world()
    w.frames(1)
    expect(w.up().map((st) => [st.aircraft, st.name, st.slot, st.hulk, st.group.visible]).sort()).toEqual([
      ['f22', 'F-22A Raptor', 200, 6, false], ['j20', 'J-20 Mighty Dragon', 202, 8, false], ['rafale', 'Rafale EH', 201, 7, false]])
    expect(w.of('hulk').map(([hulk, kind]) => [hulk, kind])).toEqual([[6, 'f22'], [7, 'f35a'], [7, 'rafale'], [8, 'j20']]) // a kind the core refuses leaves its body to the next
    expect(w.of('far').map(([kind]) => kind)).toEqual(['f22', 'rafale', 'j20'])
    expect(w.foes()).toEqual([])
    w.far.f22 = distant()
    w.frames(10)
    expect(w.up().filter((st) => st.group.visible).map((st) => st.aircraft)).toEqual(['f22'])
    expect((w.foes() as Jet[]).map((st) => st.aircraft)).toEqual(['f22'])
  })
  it('lays none in a joust, a match or a replay, nor before the battle core is up, and takes them away when the flight becomes one', () => {
    for (const other of [{ cfg: { task: 'joust' } }, { MULTIPLAYER: true }, { playback: {} }, { battle_rigged: false }]) {
      const w = world(other)
      w.frames(2)
      expect(w.up(), Object.keys(other)[0]).toEqual([])
    }
    const w = world().seen()
    expect(w.remotes.size).toBe(3)
    ;(w.scope.cfg as { task: string }).task = 'joust'
    w.frames(1)
    expect([w.up().length, w.remotes.size]).toEqual([0, 0])
    const without = world() // a developer's &drones=0
    without.hold(true)
    without.frames(2)
    expect(without.up()).toEqual([])
  })
  it('lays them all afresh for a new life, back at the start of their patterns', () => {
    const w = world()
    w.frames(1)
    const start = w.jet('f22').pos.clone()
    w.frames(600)
    expect(w.jet('f22').pos.distanceTo(start)).toBeGreaterThan(1000)
    const old = w.jet('f22')
    w.scope.bandit = { ...(w.scope.bandit as object), harm: {} } // battle_rig gives each life its own
    w.frames(1)
    expect(w.jet('f22')).not.toBe(old)
    expect(w.jet('f22').pos.distanceTo(start)).toBeLessThan(1)
    expect([w.up().length, w.remotes.size]).toEqual([3, 3])
  })
  it('drops one whose distant models never come', () => {
    const w = world()
    w.frames(1)
    w.far.rafale = null
    w.frames(1)
    expect(w.up().map((st) => st.aircraft)).toEqual(['f22', 'j20'])
  })
  it('flies each on its own route, carried from the chart into the frame the engine flies in', () => {
    const w = world().seen()
    const st = w.jet('f22'), listed = drones(place('free', 'ford')).find((d) => d.kind === 'f22')!
    const at = posed(listed, new Route(listed.corners), 21 / 60)
    expect(st.pos.distanceTo(new THREE.Vector3(at.position.x, at.position.y, at.position.z))).toBeLessThan(0.01)
    expect(Math.hypot(st.velx, st.vely, st.velz)).toBeCloseTo(st.speed, 6)
    expect(st.fwd.dot(new THREE.Vector3(st.velx, st.vely, st.velz).normalize())).toBeGreaterThan(0.98)
  })
})

describe("the pilot's weapons and sensors on the drones", () => {
  it('counts a body for the bandit while it fights, a drone and the tanker, and for none in a match or a replay', () => {
    const w = world().seen()
    const tanker = { tanker: true, group: { visible: true } }
    expect([w.hulk_of(w.scope.bandit), w.hulk_of(w.jet('rafale')), w.hulk_of(tanker), w.hulk_of(null), w.hulk_of({})]).toEqual([null, 7, 29, null, null])
    w.scope.has_enemy = true
    expect(w.hulk_of(w.scope.bandit)).toBe(0)
    w.scope.MULTIPLAYER = true
    expect(w.hulk_of(w.jet('rafale'))).toBeNull()
    w.scope.MULTIPLAYER = false
    w.scope.playback = {}
    expect(w.hulk_of(w.jet('rafale'))).toBeNull()
  })
  it('gives the core each one in sight to be hit, and never the bandit, which it is given on its own', () => {
    const w = world().seen()
    w.scope.has_enemy = true
    ;(w.scope.bandit as Jet).group.visible = true
    w.drones_aim()
    expect((w.of('targets').slice(-1)[0][0] as { hulk: number }[]).map((t) => t.hulk)).toEqual([6, 7, 8])
  })
  it('shows them to the radar under their slots, and lets one be designated, boxed and looked at', () => {
    const w = world().seen()
    expect((w.contacts() as { id: number; aircraft: string }[]).map((c) => [c.id, c.aircraft])).toEqual([[200, 'f22'], [201, 'rafale'], [202, 'j20']])
    expect(w.hud_target()).toBeNull()
    w.scope.designated = 201
    expect(w.hud_target()).toBe(w.jet('rafale'))
    expect(w.look_target()).toBe(w.jet('rafale'))
    w.scope.designated = -1
    ;(w.scope.ownship as Jet).pos.copy(w.jet('f22').pos).add(new THREE.Vector3(2000, 0, 0))
    expect(w.look_target()).toBe(w.jet('f22')) // the nearest near enough to be seen
    ;(w.scope.ownship as Jet).pos.set(0, 3000, 400000)
    expect(w.look_target()).toBeNull()
    expect([w.seeker_sees(w.jet('f22')), w.seeker_sees(w.scope.bandit)]).toEqual([true, false])
    ;(w.scope.RADAR as { stt: number }).stt = 201
    expect([w.fired_on(w.jet('rafale')), w.fired_on(w.jet('f22'))]).toEqual([201, null])
  })
  it("fires an AIM-120 at the jet its trackfile holds, and a VISUAL one at the jet nearest the nose inside the circle", () => {
    const w = world().seen(), own = w.scope.ownship as Jet
    expect(w.amraam_prey(202, false)).toBe(w.jet('j20'))
    expect(w.amraam_prey(null, false)).toBeNull()
    own.pos.set(0, 3000, 0)
    const put = (kind: string, degrees: number, metres: number) => w.jet(kind).pos.set(metres * Math.cos((degrees * Math.PI) / 180), 3000, metres * Math.sin((degrees * Math.PI) / 180))
    put('f22', 6, 3000); put('rafale', 2, 12000); put('j20', 9, 1000)
    expect(w.amraam_prey(null, true)).toBe(w.jet('rafale')) // nearest the nose, not nearest: the server's rule
    put('rafale', 20, 12000); put('f22', -8, 3000)
    expect(w.amraam_prey(null, true)).toBeNull()
  })
  it('shows a hunting round the jet nearest its path of those it could take, before any beyond its reach', () => {
    const w = world().seen(), m = { px: 0, py: 3000, pz: 0, vx: 900, vy: 0, vz: 0, record: { radar: { field: Math.cos((7.5 * Math.PI) / 180), terminal: 9000 } } }
    w.jet('f22').pos.set(40000, 3000, 0); w.jet('rafale').pos.set(8000, 3000, 800); w.jet('j20').pos.set(2000, 3000, 2000)
    expect(w.hunted(m)).toBe(w.jet('rafale')) // 5.7 degrees off and near, before one dead ahead at 40 km
    w.jet('rafale').pos.set(-8000, 3000, 0)
    expect(w.hunted(m)).toBe(w.jet('f22')) // none within its reach: the nearest its path, whom the seeker does not see yet
  })
  it('judges a burst on every drone beside it but the one it fused on, and on none far from it', () => {
    const w = world({ STRIKE: true }).seen()
    w.jet('f22').pos.set(0, 3000, 0); w.jet('rafale').pos.set(30, 3000, 0); w.jet('j20').pos.set(400, 3000, 0)
    ;(w.scope.ownship as Jet).pos.set(9000, 3000, 0)
    w.scope.doomed = 7
    w.splash({ x: 5, y: 3000, z: 0 }, 1.4, { vx: 600, vy: 0, vz: 0 }, 0, w.jet('f22'))
    expect(w.of('blast')).toEqual([[-1, 0], [7, 0]])
    expect(w.up().map((st) => st.aircraft)).toEqual(['f22', 'j20'])
  })
  it('steps a round with its drone at the frame\'s time and the tanker at the pilot\'s core\'s', () => {
    const w = world().seen()
    expect([w.ahead(w.jet('f22'), 0.03), w.ahead({ tanker: true }, 0.03), w.ahead(w.scope.bandit, 0.03), w.ahead({}, 0.03)].map((s) => Math.round((s as number) * 1000))).toEqual([30, 20, 10, 0])
  })
  it('loses both jets of a midair with one', () => {
    const w = world().seen(), own = w.scope.ownship as Jet, st = w.jet('j20')
    own.pos.copy(st.pos).add(new THREE.Vector3(5, 0, 0))
    Object.assign(own, { velx: st.velx, vely: st.vely, velz: st.velz })
    w.check_collisions(1 / 60)
    expect(w.of('crash')).toEqual([['midair', 'J-20 Mighty Dragon']])
    expect(w.jet('j20')).toBeUndefined()
    expect(w.of('feed')).toEqual([]) // the ownship's own crash reports it, naming both
  })
})

describe('a drone that is hit', () => {
  it('shows where rounds strike it, flies on trailing what burns and leaks, and is told of only once it is lost', () => {
    const w = world().seen(), st = w.jet('rafale')
    w.places.push({ hulk: 7, x: 0, y: 0, z: 0 })
    w.wounds.set(7, { fire: [0.4, 0], thrust: 0.3, leak: 0.2, hits: 3 })
    w.drones_harm()
    expect(w.of('sparks')).toEqual([['Rafale EH', ...st.pos.toArray().map(Math.round)]])
    w.log.length = 0
    w.frames(1)
    const trail = (name: string) => w.of(name).filter(([at]) => at === st.pos)
    expect([trail('burn')[0][1], trail('smoke')[0][1], trail('leaking')[0][1]].map((v) => Math.round((v as number) * 10) / 10)).toEqual([0.4, 0.3, 0.6])
    expect([st.fell, w.of('feed').length]).toEqual([undefined, 0])
  })
  it('falls once its pilot is dead or its engines are gone, credited then and not again as it strikes the sea', () => {
    for (const wound of [{ killed: true }, { thrust: 0.95 }]) {
      const w = world().seen(), st = w.jet('rafale'), height = st.pos.y
      w.wounds.set(7, wound)
      w.drones_harm()
      expect(w.of('feed')).toEqual([['battle', 'CHRIS', 'Rafale EH']])
      expect(w.of('notice')).toEqual([['KILL']])
      w.frames(60 * 20)
      expect(st.pos.y).toBeLessThan(height - 80)
      w.frames(60 * 240)
      expect(w.jet('rafale')).toBeUndefined()
      expect(w.of('explosion')).toEqual([['water']])
      expect([w.of('feed').length, w.of('debris').length]).toEqual([1, 0])
    }
  })
  it('breaks up in the air when the core has it downed or blown up, leaving wreckage', () => {
    for (const wound of [{ downed: true }, { mask: 4 }]) {
      const w = world().seen()
      w.wounds.set(7, wound)
      w.drones_harm()
      expect(w.up().map((st) => st.aircraft)).toEqual(['f22', 'j20'])
      expect([w.of('explosion'), w.of('debris').length, w.of('feed').length]).toEqual([[['air']], 1, 1])
    }
  })
  it('is destroyed by a missile that kills it, as the bandit and the tanker are by their own ends', () => {
    const w = world().seen()
    w.jet_destroy(w.jet('f22'), 'verdict')
    expect([w.jet('f22'), w.of('feed').length]).toEqual([undefined, 1])
    w.jet_destroy(w.scope.bandit, 'verdict')
    expect(w.of('bandit')).toEqual([['verdict']])
    const tanker = { tanker: true, name: 'KC-30A', downed: false }
    w.jet_destroy(tanker, 'verdict')
    expect([w.of('tanker'), w.of('feed').slice(-1)[0]]).toEqual([[[127]], ['battle', 'CHRIS', 'KC-30A']])
    tanker.downed = true
    w.jet_destroy(tanker, 'verdict')
    expect(w.of('tanker')).toHaveLength(1)
  })
  it('takes the tanker down only on what blows it up: the core has it fall', () => {
    for (const [wound, lost] of [[{ thrust: 1, wings: [0.4, 0] }, 0], [{ wings: [0, 0.75] }, 0], [{ killed: true }, 0], [{ mask: 4 }, 1]] as const) {
      const w = world()
      w.remotes.set(127, { tanker: true, name: 'KC-30A', downed: false, pos: new THREE.Vector3(), group: Object.assign(new THREE.Group(), { visible: true }) } as unknown as Jet)
      w.wounds.set(29, wound as Wounds)
      w.drones_harm()
      expect(w.of('tanker'), JSON.stringify(wound)).toHaveLength(lost)
    }
  })
  it('loses the outer half of the wing that is shot off, seen from afar: a piece falls, that wing alone is short, and it spirals down', () => {
    for (const [wings, side, sign] of [[[0.75, 0], 'left', -1], [[0, 0.75], 'right', 1]] as const) {
      const w = world().seen(), st = w.jet('f22'), stages = st.group.userData.stages
      w.beside(st, ranges.full)
      w.look([st])
      expect(stages.airframe.visible).toBe(true) // no full model on: its medium one, however near
      expect([st.group.userData.exterior ?? null, stages.disc.visible, stages.blades.visible]).toEqual([null, true, false]) // a helicopter's rotors turn
      const before = stages.airframe.geometry.index.count
      w.wounds.set(6, { wings: [...wings] })
      w.drones_harm()
      expect([st.torn, st.shorn, st.plain]).toEqual([sign, { [side]: true }, true])
      const across = (mesh: THREE.Mesh) => { const p = mesh.geometry.attributes.position, z = Array.from(mesh.geometry.index!.array, (i) => p.getZ(i) * WIDE); return [Math.min(...z), Math.max(...z)] }
      const [low, high] = across(stages.airframe)
      expect([low, high].map(Math.abs).sort((a, b) => a - b)[1]).toBeCloseTo(5, 5) // the other wing whole
      expect(Math.min(Math.abs(low), Math.abs(high))).toBeLessThan(4.5) // less the outermost of its strips
      expect(Math.sign(low + high)).toBe(-sign)
      const pieces = w.scope.falling as { piece: THREE.Mesh }[]
      expect(pieces).toHaveLength(1)
      expect(stages.airframe.geometry.index.count + pieces[0].piece.geometry.index!.count).toBe(before)
      expect(sign * pieces[0].piece.geometry.boundingBox!.getCenter(new THREE.Vector3()).z * WIDE).toBeGreaterThan(2.5) // it turns over about its own middle, not the drone's
      expect((w.far.f22 as THREE.Group).getObjectByName('airframe')).toHaveProperty('geometry.index.count', before) // the stock is untouched
      expect(st.fell).toBeGreaterThan(0)
      // it is drawn with the cut medium model at any distance, never the far one, which has both wings
      w.camera.position.copy(st.pos).add(new THREE.Vector3(FULL / 3, 0, 0))
      w.look([st])
      expect([st.group.userData.stage, stages.airframe.visible]).toEqual([1, true])
    }
  })
  it('meets the sea where the sea is, which curves away beneath the level of the frame', () => {
    const frame = HOME, far = { x: 60000, z: 0 } // the sea stands 280 m under the frame's level there
    const low = (above: number) => { let y = 0; for (let i = 0; i < 40; i++) y += above - frame.altitude({ x: far.x, y, z: far.z }); return { pos: { x: far.x, y, z: far.z } } }
    expect(low(200).pos.y).toBeLessThan(6) // under the level, and 200 m up
    const w = world({ theatre: { ...theatre, frame, charted: between(HOME, frame) } })
    expect([w.bandit_wrecked(low(200)), w.bandit_wrecked(low(1)), w.bandit_wrecked({ pos: { x: 0, y: 2, z: 0 } }), w.bandit_wrecked({ pos: { x: 0, y: 300, z: 0 } })]).toEqual(['', 'sea', 'sea', ''])
  })
})

describe('the models a drone is drawn with', () => {
  it('fetches no full model until one is near, and then that one\'s alone', async () => {
    const w = world().seen()
    w.frames(30)
    expect(w.of('full')).toEqual([])
    w.beside(w.jet('rafale'), ranges.clear)
    w.frames(5)
    expect(w.of('full')).toEqual([])
    w.beside(w.jet('rafale'), ranges.fetched)
    w.frames(5)
    expect(w.of('full')).toEqual([['rafale']])
  })
  it('hangs it unseen until it can be drawn at once, draws it in place of the medium one, and lights no burner', async () => {
    const w = world().seen(), st = w.jet('rafale'), g = st.group
    w.beside(st, ranges.full)
    w.frames(2)
    await w.arrive('rafale')
    w.frames(1)
    expect([g.userData.hasModel, g.userData.flames, g.userData.exterior.object.visible]).toEqual(['rafale', undefined, false])
    w.look([st])
    expect([g.userData.stage, g.userData.exterior.object.visible, g.userData.stages.airframe.visible]).toEqual([1, false, true])
    w.frames(5)
    w.beside(st, ranges.full)
    w.look([st])
    expect(w.full()).toEqual([st])
    expect([g.userData.stage, g.userData.exterior.object.visible, g.userData.stages.root.visible]).toEqual([0, true, false])
  })
  it('gives each its full model by its own distance, two at once where both are near enough', async () => {
    const w = world().seen(), a = w.jet('rafale'), b = w.jet('f22')
    const both = (n: number) => { // side by side, 300 m apart
      for (let i = 0; i < n; i++) {
        w.scope.glance = (w.scope.glance as number) + 1 / 60
        w.drones_step(1 / 60)
        b.pos.copy(a.pos).add(new THREE.Vector3(0, 0, 300))
        b.group.position.copy(b.pos)
        w.beside(a, ranges.full)
        w.drones_dress()
      }
    }
    both(3)
    expect(w.of('full')).toEqual([['rafale']]) // one is fetched at a time
    await w.arrive('rafale')
    both(6)
    expect([w.full(), w.of('full')]).toEqual([[a], [['rafale'], ['f22']]])
    await w.arrive('f22')
    both(6)
    expect(new Set(w.full())).toEqual(new Set([a, b]))
    w.look([a, b])
    expect([a.group.userData.stage, b.group.userData.stage]).toEqual([0, 0])
    both(Math.ceil(LINGER * 60) + 10)
    expect(w.full().length).toBe(2)
    expect(w.of('release')).toEqual([])
  })
  it('fetches first the one that is largest for its own distance, not the nearest', () => {
    const w = world().seen(), a = w.jet('rafale'), b = w.jet('f22')
    a.group.userData.stages.limits = [UNMEASURED.medium * 3, UNMEASURED.far, 0]
    for (const st of [a, b]) st.pos.set(0, 5000, st === a ? 0 : 200)
    w.camera.position.set(ranges.full / 2, 5000, 0)
    w.drones_dress()
    expect(w.of('full')).toEqual([['f22']])
  })
  it('counts the zoom for one in view and for none out of it', () => {
    const far = ranges.clear // too far off for any fetch without zoom, and near enough for the full model at 4x
    const w = world().seen(), st = w.jet('rafale')
    w.zoomed(st, far, 1); w.frames(1)
    w.zoomed(st, far, 4, true); w.frames(1)
    expect(w.of('full')).toEqual([])
    w.zoomed(st, far, 4); w.frames(1)
    expect(w.of('full')).toEqual([['rafale']])
  })
  it('lets a full model go from memory once nothing has called for it a while, and not sooner', async () => {
    const w = world().seen(), a = w.jet('rafale')
    w.beside(a, ranges.full); w.frames(2); await w.arrive('rafale'); w.frames(5)
    const glass = { dispose: () => w.log.push(['glass']) }, held = { other: true }
    ;(w.scope.fleet_exterior as Record<string, { glass: unknown[] }>).rafale.glass = [glass]
    ;(w.scope.mirror_mats as unknown[]).push(held, glass)
    w.camera.position.set(0, 3000, 900000)
    w.frames(LINGER * 60 - 30)
    expect([w.full(), w.of('release')]).toEqual([[a], []])
    w.beside(a, ranges.full); w.frames(1) // back beside it: the wait starts again
    w.camera.position.set(0, 3000, 900000)
    w.frames(LINGER * 60 - 30)
    expect([w.full(), w.of('release'), w.of('full').length]).toEqual([[a], [], 1])
    w.frames(60)
    expect([w.full(), a.group.userData.exterior, a.group.userData.hasModel, a.plain]).toEqual([[], null, undefined, undefined])
    expect(w.of('release')).toEqual([['rafale.glb']])
    expect([(w.scope.fleet as object), (w.scope.fleet_exterior as object), (w.scope.mirror_mats as unknown[]), w.of('glass').length]).toEqual([{ fa18c: {} }, {}, [held], 1])
    w.look([a])
    expect(a.group.userData.stages.parts).toEqual([])
    w.beside(a, ranges.full); w.frames(2) // and near again, it is fetched again
    expect(w.of('full').length).toBe(2)
    await w.arrive('rafale')
    w.frames(5)
    ;(w.scope.stop as () => void)() // the flight's end lets the last one go
    expect(w.of('release')).toEqual([['rafale.glb'], ['rafale.glb']])
  })
  it("never lets go a model the pilot's own jet wears", async () => {
    const w = world({ own_aircraft: () => 'rafale' }).seen(), a = w.jet('rafale')
    w.beside(a, ranges.full); w.frames(2); await w.arrive('rafale'); w.frames(5)
    w.jet_destroy(a, 'verdict')
    w.frames(3)
    expect(w.of('release')).toEqual([])
  })
  it('keeps a drone whose full model does not come to its distant ones, and asks no more', async () => {
    const w = world().seen(), st = w.jet('rafale')
    w.beside(st, ranges.full); w.frames(2)
    ;(w.scope.fleet_loading as Record<string, unknown>).rafale = Promise.resolve()
    await w.arrive('rafale', false)
    w.beside(st, ranges.full); w.frames(10)
    expect([st.plain, w.full(), w.of('full').filter(([kind]) => kind === 'rafale').length, w.scope.fleet_loading]).toEqual([true, [], 1, {}])
    w.look([st])
    expect(st.group.userData.stage).toBe(1)
  })
  it('shows the others as their distant models come, while a full one is still being fetched', () => {
    const w = world()
    w.frames(1)
    w.far.rafale = distant()
    w.frames(6)
    w.beside(w.jet('rafale'), ranges.full)
    w.frames(3)
    expect(w.of('full')).toEqual([['rafale']])
    w.far.j20 = distant()
    w.frames(6)
    expect(w.jet('j20').group.visible).toBe(true)
  })
  it('sheds the wing of its full model where that has one, and is not dressed whole again once that is let go', async () => {
    const w = world().seen(), st = w.jet('rafale')
    w.beside(st, ranges.full); w.frames(2); await w.arrive('rafale'); w.frames(5)
    w.look([st])
    w.wounds.set(7, { wings: [0, 0.75] })
    w.drones_harm()
    const wing = st.group.userData.exterior.object.getObjectByName('wing_right')
    expect([wing.visible, w.full(), st.plain]).toEqual([false, [st], undefined])
    const pieces = w.scope.falling as { piece: THREE.Object3D; kind: string }[]
    expect(pieces.map((f) => [f.piece.name, f.kind])).toEqual([['wing_right', 'rafale']]) // one piece, not the medium model's too
    w.look([st])
    expect(st.group.userData.stage).toBe(0)
    w.camera.position.set(0, 3000, 900000)
    w.frames(LINGER * 60 + 10)
    w.beside(st, ranges.full); w.frames(5)
    expect([w.full(), st.plain, w.of('full').length]).toEqual([[], true, 1])
    expect(w.of('release'), 'its wing still falls').toEqual([])
    pieces.length = 0
    w.frames(1)
    expect(w.of('release')).toEqual([['rafale.glb']])
  })
  it('puts a full model that has no wing to shed away as its wing goes, and cuts the medium one', async () => {
    const w = world().seen(), st = w.jet('j20')
    w.beside(st, ranges.full); w.frames(2); await w.arrive('j20'); w.frames(5)
    expect(w.full()).toEqual([st])
    w.wounds.set(8, { wings: [0.75, 0] })
    w.drones_harm()
    expect([w.full(), st.plain, st.group.userData.exterior, st.group.userData.stages.cut]).toEqual([[], true, null, true])
  })
  it('lets go of a model that lands after its drone was shot down', async () => {
    const w = world().seen(), st = w.jet('rafale')
    w.beside(st, ranges.full); w.frames(2)
    w.jet_destroy(st, 'verdict')
    await w.arrive('rafale')
    w.camera.position.set(0, 3000, 900000)
    w.frames(4)
    expect([st.group.userData.exterior, w.of('release'), [...w.brought]]).toEqual([undefined, [['rafale.glb']], []])
  })
})

describe("a drone's lights", () => {
  // night looks at one from so far off on a bearing right of its nose, degrees,
  // at a moment, and tells what of its lights are laid: each one's place, its
  // colour and strength, and its size
  const night = (w: ReturnType<typeof world>, st: Jet, bearing: number, metres: number, time = 0.5) => {
    Object.assign(w.scope, { sim_time: time })
    const cfg = w.scope.cfg as { tod?: string }
    cfg.tod ??= 'night'
    const angle = (bearing * Math.PI) / 180
    w.camera.position.set(Math.cos(angle) * metres, 0, Math.sin(angle) * metres).applyQuaternion(st.group.quaternion).add(st.pos)
    w.camera.updateMatrixWorld()
    w.look([])
    w.drones_light()
    const points = (w.scope.scene as THREE.Scene).children.find((o): o is THREE.Points => o instanceof THREE.Points)
    if (!points?.visible) return []
    const { position, color, span } = points.geometry.attributes
    const laid = Array.from({ length: points.geometry.drawRange.count }, (_, i) => ({
      at: new THREE.Vector3(position.getX(i), position.getY(i), position.getZ(i)),
      hue: [color.getX(i), color.getY(i), color.getZ(i)].join(),
      level: color.getW(i),
      span: span.getX(i),
    }))
    return laid.filter((l) => l.at.distanceTo(st.pos) < 20 + metres / 500)
  }
  const RED = '1,0,0', GREEN = '0,1,0', WHITE = '1,1,1'
  const late = (st: Jet) => st.group.userData.late as number
  const flash = (st: Jet) => 5 * 1.1 - late(st) + 0.03 // a moment its strobes are lit
  const dark = (st: Jet) => flash(st) + 0.5

  it('show the wing the eye is on, both from ahead and the white one from astern, where they stand on it', () => {
    const w = world().seen(), st = w.jet('f22')
    const hues = (bearing: number) => night(w, st, bearing, 2000, dark(st)).map((l) => l.hue)
    expect([hues(-60), hues(60), hues(0), hues(180)]).toEqual([[RED], [GREEN], [RED, GREEN], [WHITE]])
    const [red] = night(w, st, -60, 2000, dark(st))
    const place = new THREE.Vector3(-2, 0, -5).applyQuaternion(st.group.quaternion).add(st.pos)
    expect(red.at.distanceTo(place)).toBeLessThan(2.5)
    expect(place.distanceTo(w.camera.position) - red.at.distanceTo(w.camera.position), 'clear of its distant model').toBeGreaterThan(1)
  })
  it('flash their strobes, each in its own time, seen far beyond the steady ones', () => {
    const w = world().seen(), st = w.jet('f22'), other = w.jet('j20')
    expect(late(st)).not.toBe(late(other))
    expect(night(w, st, 180, 2000, flash(st)).map((l) => l.hue)).toEqual([WHITE, RED])
    expect(night(w, st, 180, 2000, dark(st)).map((l) => l.hue)).toEqual([WHITE])
    expect([night(w, other, 180, 2000, flash(other)), night(w, other, 180, 2000, dark(other))].map((all) => all.map((l) => l.hue))).toEqual([[WHITE, RED], [WHITE]])
    expect(night(w, st, 180, 15000, flash(st)).map((l) => l.hue)).toEqual([WHITE, RED])
    expect(night(w, st, 180, 30000, flash(st)).map((l) => l.hue)).toEqual([RED])
    expect(night(w, st, 180, 60000, flash(st))).toEqual([])
    expect(night(w, w.jet('rafale'), 180, 2000, flash(w.jet('rafale'))).map((l) => l.hue)).toEqual([WHITE])
  })
  it('glow as wide as the light near by, and far off look as a star of their brightness does', () => {
    const w = world().seen(), st = w.jet('f22')
    const [near] = night(w, st, 180, 60, dark(st)), [far] = night(w, st, 180, 6000, dark(st)), [, bright] = night(w, st, 90, 300, flash(st))
    expect(near.span).toBeCloseTo((1.2 * 1620) / (2 * 52 * Math.tan(Math.PI / 8)), 0)
    expect(near.level).toBe(1)
    const star = (name: string, metres: number) => sky_light(shows(lamps({ [name]: { position: [0, 0, 0], colour: 'white' } })[0], { x: -1, y: 0, z: 0 }, metres).magnitude)
    const faint = star('position_tail', 5992), strobe = star('strobe', 300)
    expect(faint.brightness).toBeLessThan(0.7)
    expect([far.level, far.span]).toEqual([expect.closeTo(faint.brightness, 2), expect.closeTo(faint.size * 1.5, 1)])
    expect(strobe.brightness, 'past white, so wider').toBeGreaterThan(1.5)
    expect([bright.level, bright.span]).toEqual([1, expect.closeTo(strobe.size * Math.sqrt(strobe.brightness) * 1.5, 1)])
  })
  it('run into one far off, as bright together as one star giving all their light', () => {
    const w = world().seen(), st = w.jet('f22'), laid = night(w, st, 180, 12000, flash(st))
    const magnitude = (name: string, metres: number) => shows(lamps({ [name]: { position: [0, 0, 0], colour: 'white' } })[0], { x: -1, y: 0, z: 0 }, metres).magnitude
    const all = [magnitude('position_tail', 11992), magnitude('strobe', 12000)].reduce((sum, m) => sum + Math.pow(10, -0.4 * m), 0)
    expect(laid.map((l) => l.hue)).toEqual([WHITE, RED])
    expect(laid[0].level + laid[1].level).toBeCloseTo(sky_light(-2.5 * Math.log10(all)).brightness, 2)
  })
  it('are out by day, on one not yet drawn and on one shot down', () => {
    const w = world().seen(), st = w.jet('f22')
    ;(w.scope.cfg as { tod: string }).tod = 'day'
    expect(night(w, st, 180, 2000, flash(st))).toEqual([])
    ;(w.scope.cfg as { tod: string }).tod = 'night'
    expect(night(w, st, 180, 2000, flash(st))).toHaveLength(2)
    st.group.visible = false
    expect(night(w, st, 180, 2000, flash(st))).toEqual([])
    st.group.visible = true
    w.wounds.set(st.hulk, { killed: true })
    w.drones_harm()
    expect(st.fell).toBeGreaterThan(0)
    expect(night(w, st, 180, 2000, flash(st))).toEqual([])
  })
  it('are laid after the stage each jet is drawn in is picked, from the same eye', () => {
    expect(engine).toMatch(/\n\tupdate_stages\(\); drones_light\(\);/)
  })
})

describe('what a drone goes without', () => {
  it('draws no gun, vapour or pylons, and is not in the flight recording', () => {
    expect(engine).toMatch(/function gun_rig\(st\)\{ const g=st\.group; if\(!g\|\|!g\.userData\.hasModel\|\|st\.drone\) return null;/)
    expect(engine).toMatch(/function vapour_rig\(st\)\{ const g=st\.group; if\(!g\|\|st\.tanker\|\|st\.drone\) return null;/)
    const w = world().seen()
    expect(w.jet('f22').group.userData.stages.pieces.pylon.visible).toBe(false)
    const track = new Function('remotes', `${line(/const recorded_track=[^\n]*/).split('   //')[0]}; return recorded_track`)(new Map([[200, { drone: {} }], [3, {}]])) as (id: unknown) => unknown
    expect([track('bandit'), track(3), track(200), track(null)]).toEqual([2, 13, undefined, undefined])
  })
  it('is heard only near, and the piston and rotor aircraft not as a jet at all', () => {
    const w = world().seen(), st = w.jet('f22'), own = w.scope.ownship as Jet
    expect(w.of('roar')).toEqual([])
    own.pos.copy(st.pos).add(new THREE.Vector3(500, 0, 0))
    w.frames(1)
    expect(w.of('roar').map(([key]) => key)).toEqual(['r200'])
    expect(w.of('roar')[0][1]).toMatchObject({ kind: 'f22', count: 2, power: 0.8, reheat: 0, gun: 0 })
    own.pos.copy(st.pos).add(new THREE.Vector3(9000, 0, 0))
    w.frames(2)
    expect(w.of('hush')).toEqual([['r200']])
    expect(drones({ x: 0, z: 0 }).filter((d) => d.quiet).map((d) => d.kind).sort()).toEqual(['sr22', 'sr22t'])
  })
})

describe('the world step', () => {
  it('flies the drones after the tankers and before the missiles, and dresses them on the frames shown', () => {
    const step = lift('step_world'), at = (text: string) => step.indexOf(text)
    expect(at('drones_step(dt); if(presenting) drones_dress();')).toBeGreaterThan(at('tankers_step(dt);'))
    expect(at('visuals(dt)')).toBeGreaterThan(at('drones_step(dt);'))
  })
  it('tells the core where they are before its rounds fly, and reads what struck them after', () => {
    const fly = lift('fly_player'), rounds = fly.indexOf('battle_fly(')
    expect(fly.lastIndexOf('drones_aim();', rounds)).toBeGreaterThan(0)
    expect(fly.indexOf('drones_harm();', rounds)).toBeGreaterThan(rounds)
  })
})

describe('the landing beam a station is given', () => {
  it('is the angles the jet stands off it, in radians, as every station reads them', () => {
    const code = line(/f\.landing=l\?[^;]*;/)
    const given = (l: { az: number; gs: number } | null) => new Function('l', 'D2R', `const f={}; ${code} return f.landing;`)(l, Math.PI / 180) as { across: number; up: number } | null
    // approach_deviation answers in shares of the needles' full throws: 3 degrees across and 0.8 up
    expect(engine).toMatch(/function approach_deviation\([^]*?\/3,-1,1\)[^]*?\/0\.8,-1,1\)/)
    const half = given({ az: 0.5, gs: -0.5 })!
    expect((half.across * 180) / Math.PI).toBeCloseTo(-1.5, 9)
    expect((half.up * 180) / Math.PI).toBeCloseTo(-0.4, 9)
    expect(given(null)).toBeNull()
  })
})

// It wears its own row of AIRCRAFT_MODELS, so what the engine asks of that is there to be asked.
describe.runIf(helicopter)('the helicopter among them', () => {
  const landed = () => {
    const w = world({ AIRCRAFT_MODELS: { h125: { ...helicopter!, far: 'h125-far', exterior: { url: 'h125.glb', points: { points: {} } } } } })
    w.camera.position.set(0, 3000, 900000)
    w.frames(1)
    w.far.h125 = distant()
    w.frames(20)
    return { ...w, h125: w.jet('h125'), own: w.scope.ownship as Jet }
  }
  // past flies the drones on by some seconds, four frames to each
  const past = (w: ReturnType<typeof landed>, seconds: number) => w.frames(seconds * 4, 0.25)
  const last = (w: ReturnType<typeof landed>) => { const all = w.of('roar'); return all[all.length - 1][1] } // what was last heard

  it('is heard by its rotors in its distant models too, and never as a jet passing', () => {
    const w = landed()
    w.own.pos.copy(w.h125.pos).add(new THREE.Vector3(300, 0, 0))
    w.frames(1)
    expect(last(w)).toMatchObject({ kind: 'h125', rotors: { rotor: 1, speed: expect.closeTo(0, 6), slide: expect.closeTo(0, 6) } })
    past(w, 60)
    expect(last(w)).toMatchObject({ rotors: { rotor: 1, slide: null } }) // off its skids
    expect(w.of('pass')).toEqual([])
  })
  it('stays on its pad while the pilot is beside it, and leaves once they are gone', () => {
    const w = landed()
    w.own.pos.copy(w.h125.pos).add(new THREE.Vector3(12, 0, 0))
    past(w, 200)
    expect([w.h125.pos.x, w.h125.pos.z].map(Math.round)).toEqual([PAD.x, PAD.z])
    w.own.pos.x += 500
    past(w, 60)
    expect(Math.hypot(w.h125.pos.x - PAD.x, w.h125.pos.z - PAD.z)).toBeGreaterThan(300)
  })
  it('ends where it stands when it is killed there', () => {
    const w = landed(), hulk = w.h125.hulk
    w.wounds.set(hulk, { killed: true })
    w.drones_harm()
    expect(w.h125.fell).toBeGreaterThan(0)
    w.scope.ground_height = () => PAD.ground
    past(w, 3)
    expect(w.of('explosion')).toEqual([['ground']])
    expect(w.jet('h125')).toBeUndefined()
  })
})
