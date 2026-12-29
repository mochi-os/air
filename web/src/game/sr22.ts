// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Cirrus SR22 and SR22T (claude/plans/air-sr22.md), and the parachute both
// carry.
import type { Object3D } from 'three'

import { type Fixing, type Layout, row as filling } from './deployment'
import { STATE } from './flight'
import type { Sound } from './piston'
import type { Jet } from './raptor'

// built is each model tools/sr22 has built, by its file's name, to its url. One
// still open to correction, the cockpit or the parachute, is <name>-new.glb and
// kept out of git, so a clone lists the finished ones alone.
const files = import.meta.glob<string>(['../assets/sr22{,t}{,-far}{,-new}.glb', '../assets/sr22-{cockpit,parachute}{,-new}.glb'], { query: '?url', import: 'default', eager: true })
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))
const model = (name: string): string | undefined => built[`${name}.glb`] ?? built[`${name}-new.glb`]

// clean is the aircraft standing with its engine stopped: its blades show, and
// not the disc they turn into.
export function clean(scene: Object3D): Object3D {
  const aircraft = scene.clone(true)
  const disc = aircraft.getObjectByName('propeller_disc')
  if (disc) disc.visible = false
  return aircraft
}

// shown is a build as the model viewer shows it: an aircraft standing, the
// parachute in every stage of its filling, a distant model by its nearer stage.
const layouts = Object.values(import.meta.glob<Layout>('../assets/sr22-parachute{,-new}.json', { import: 'default', eager: true }))
export function shown(name: string, scene: Object3D): Object3D {
  if (layouts.length && name.startsWith('sr22-parachute')) return filling(scene, layouts[0])
  const model = clean(scene)
  const last = name.includes('-far') ? model.getObjectByName('far') : null
  if (last) last.visible = false // the nearer of its two distant stages, which stand in one place
  return model
}

// Engine is what the drawing needs of each one's propeller, the flight core's
// own figures (world/games/air/aircraft/sr22 piston.go): the speed its slot's
// share is of, rad/s, the blades' angle on their fine stop, rad, where the
// model has them, how many there are, and its fullest manifold pressure, a
// share of the sea's.
const RADIAN = 180 / Math.PI
export const ENGINES: Record<string, { speed: number; low: number; blades: number; full: number }> = {
  sr22: { speed: (2700 * Math.PI) / 30, low: 14.1 / RADIAN, blades: 3, full: 1 },
  sr22t: { speed: (2500 * Math.PI) / 30, low: 14.8 / RADIAN, blades: 4, full: 36.5 / 29.92 },
}

// IDLES are each engine turning over with its throttle shut, standing at sea
// level, as the flight core settles to it (piston.go Settle): shares of its
// rated speed and of the sea's pressure.
const IDLES: Record<string, { speed: number; manifold: number }> = {
  sr22: { speed: 0.245, manifold: 0.318 },
  sr22t: { speed: 0.27, manifold: 0.292 },
}
// running puts its engine in a state being composed for an aircraft standing:
// turning over, or `cold`, stopped with the air's own pressure in the manifold,
// its blades on their fine stop either way. A jet's words, a few hundredths of
// its speed and an empty manifold, are slower than any piston engine turns.
// False, and nothing written, for an aircraft without one.
export function running(kind: string, words: Float64Array | number[], layout: { engine: number; rundown: number }, cold = false): boolean {
  const idle = IDLES[kind]
  if (!idle) return false
  words[layout.engine] = cold ? 0 : idle.speed
  words[layout.engine + 1] = cold ? 1 : idle.manifold
  words[layout.rundown] = ENGINES[kind].low
  return true
}

const CRUISE = 10 / RADIAN // the blades' pitch over their fine stop where the core does not fly the aircraft: a cruise's, guessed
const WHEELBASE = 2.06 // m, the nosewheel ahead of the main wheels
const CASTOR = 85 / RADIAN // the nosewheel's travel either way (flight manual, section 7)

// Moving is what an aircraft's own parts are drawn by from frame to frame: its
// propeller's angle, rad, and speed, rad/s, its blades' pitch over their fine
// stop, its nosewheel's angle, rad to starboard, and the seconds since its
// parachute was pulled, 0 for one still packed.
export interface Moving {
  angle: number
  speed: number
  pitch: number
  castor: number
  pulled: number
}

const within = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high)

// advance moves them on by dt from the flight core's state, or, for an aircraft
// flown elsewhere, which sends none, as one in a cruise. pulled is the seconds
// since its parachute's pull.
export function advance(kind: string, moving: Moving | undefined, words: ArrayLike<number> | null | undefined, dt: number, pulled = 0): Moving {
  const m = moving ?? { angle: 0, speed: 0, pitch: 0, castor: 0, pulled: 0 }
  const engine = ENGINES[kind]
  m.speed = (words ? words[STATE.engine] : 0.93) * engine.speed
  m.pitch = words ? Math.max(words[STATE.rundown] - engine.low, 0) : CRUISE
  m.angle = (m.angle + m.speed * dt) % (2 * Math.PI)
  m.pulled = pulled
  // the nosewheel is free: rolling, it trails the way its foot goes, and in the
  // air its spring holds it straight
  if (!words || words[STATE.wow] < 0.5) m.castor = 0
  else {
    const w = words[STATE.attitude], x = words[STATE.attitude + 1], y = words[STATE.attitude + 2], z = words[STATE.attitude + 3]
    const ahead = words[STATE.velocity] * (1 - 2 * (y * y + z * z)) + words[STATE.velocity + 1] * 2 * (x * y + w * z) + words[STATE.velocity + 2] * 2 * (x * z - w * y)
    if (Math.abs(ahead) > 0.3) m.castor = within(Math.atan2(-words[STATE.omega + 1] * WHEELBASE, Math.abs(ahead)) * Math.sign(ahead), -CASTOR, CASTOR)
  }
  return m
}

// sound is what is heard of its engine: from the flight core's state, or, for
// one flown elsewhere, which sends none, a cruise's. One without fuel, or shot
// dead, turns in the wind and fires no more.
export function sound(kind: string, words: ArrayLike<number> | null | undefined): Sound {
  const { speed, blades, full } = ENGINES[kind]
  if (!words) return { speed: 0.93 * speed, power: 0.7, blades }
  const share = words[STATE.engine], harm = within(words[STATE.engine_harm], 0, 1)
  return { speed: share * speed, power: words[STATE.fuel] > 0 ? within((words[STATE.engine + 1] / full) * share, 0, 1) * (1 - harm) : 0, blades }
}

// value is each of its drives' setting, before the F/A-18C's own reading of the
// same names, which droops the flaps of one that sends none and toes the
// rudders in: undefined for the wheels and legs, which stand as any aircraft's.
type Surfaces = { aileronL?: number; aileronR?: number; trailingL?: number; trailingR?: number }
export function value(drive: string, jet: Jet & { surfaces?: Surfaces; moving?: Moving }): number | undefined {
  const { surfaces: s, moving: m } = jet
  switch (drive) {
    case 'elevator':
      return s ? (s.stabL + s.stabR) / 2 : 0
    case 'rudder':
      return s?.rudder ?? 0
    case 'aileron.left':
      return s?.aileronL ?? 0
    case 'aileron.right':
      return s?.aileronR ?? 0
    case 'trailing.left':
      return s?.trailingL ?? 0
    case 'trailing.right':
      return s?.trailingR ?? 0
    case 'steering':
      return m?.castor ?? 0
    case 'propeller':
      return m ? (m.angle > Math.PI ? m.angle - 2 * Math.PI : m.angle) : 0
    case 'propeller.speed':
      return m?.speed ?? 0
    case 'pitch':
      return m?.pitch ?? 0
    case 'parachute':
      return m?.pulled ?? 0
    case 'door.left':
    case 'door.right':
    case 'door.baggage':
    case 'handle.left':
    case 'handle.right':
      return 0
    default:
      return undefined
  }
}

// CONTACTS is where the physics presses each leg on the ground, its travel and
// spring (sr22.go Gear), and the drawn tyre's radius. The model's legs give by
// the whole of it, the tyre's share with them, so none flattens (limit 0).
export const CONTACTS = {
  nose: { attach: [1.77546, -1.09728, 0], radius: 0.1778, travel: 0.12, strut: 4.2e4, tyre: 1e6, limit: 0 },
  left: { attach: [-0.28702, -1.00838, -1.3589], radius: 0.1905, travel: 0.2, strut: 8.8e4, tyre: 1e6, limit: 0 },
  right: { attach: [-0.28702, -1.00838, 1.3589], radius: 0.1905, travel: 0.2, strut: 8.8e4, tyre: 1e6, limit: 0 },
}

// SHEDS is each wing outboard of its flap, by the node that goes when the
// battle tears it off, with the aileron, tip and lamps on it. STRIPS is where
// it lies in the flight core, the first of its elements and how many: eight
// strips a wing, then the tailplane's three, the port side first (sr22.go
// surfaces).
export const SHEDS = { left: 'wing_outer_left', right: 'wing_outer_right' }
export const STRIPS = { left: [4, 4], right: [15, 4] }

type Document = { points: Record<string, unknown>; joints: unknown; stages?: Record<string, number> }
const documents = Object.fromEntries(
  Object.entries(import.meta.glob<Document>('../assets/sr22{,t}{,-new}.json', { import: 'default', eager: true })).map(([path, document]) => [
    path.slice(path.lastIndexOf('/') + 1).replace(/(-new)?\.json$/, ''),
    document,
  ])
)

function row(kind: string) {
  const document = documents[kind]
  const url = model(kind), canopy = model('sr22-parachute')
  if (!document?.points || !url) return null
  const exhaust = document.points.exhaust as Record<string, number[]>
  return {
    far: model(`${kind}-far`), // its distant stages, drawn below the sizes measured for them
    stages: document.stages,
    shine: { roughness: 0.27, metalness: 0 }, // of those stages: the outside paint's own (tools/sr22 paint.py), most of the skin by area
    centroid: true, // its red, white and black lie side by side on one sheet, and run together when it is a few pixels long (model.ts)
    length: 7.92, // 26.0 ft (flight manual, figure 1-1)
    // no vapour is drawn for it, too slow for any: it gives no wing's weight
    // and area. Its exhausts stand for a jet's nozzles.
    exterior: { url, points: { ...document, points: { ...document.points, nozzles: { left: { exit: exhaust.left }, right: { exit: exhaust.right } }, sheds: SHEDS, strips: STRIPS } } },
    nose: CONTACTS.nose.attach[0],
    stance: 0.945, // where the core stands it with full tanks and a pilot
    flames: true, // it has none: no burner's cones
    contacts: CONTACTS,
    whole: true, // value is asked first
    fixed: true, // its gear never retracts
    value,
    advance: (moving: Moving | undefined, words: ArrayLike<number> | null | undefined, dt: number, pulled?: number) => advance(kind, moving, words, dt, pulled),
    sound: (words: ArrayLike<number> | null | undefined) => sound(kind, words),
    parachute: canopy && layouts.length ? { url: canopy, layout: layouts[0], fixing: document.points.parachute as Fixing } : undefined, // drawn once it is pulled (deployment.ts)
    cockpit: () => import('./cirrus-station').then((m) => m.cockpit), // both aircraft's, loaded for the pilot's own alone (station.ts)
    // by the pilot's lights' order (engine.ts exterior_lights)
    lights: {
      position: ['position_tip_left', 'position_tip_right', 'position_aft_left', 'position_aft_right'],
      strobe: ['strobe_tip_left', 'strobe_tip_right', 'strobe_aft_left', 'strobe_aft_right'],
      landing: ['landing_cowl', 'landing_tip_left', 'landing_tip_right'],
    },
  }
}

// rows are the aircraft's entries in engine.ts AIRCRAFT_MODELS, by their names
// in the catalogue: those whose model and points file are built.
export const rows: Record<string, NonNullable<ReturnType<typeof row>>> = Object.fromEntries(
  Object.keys(ENGINES).flatMap((kind) => {
    const entry = row(kind)
    return entry ? [[kind, entry]] : []
  })
)
