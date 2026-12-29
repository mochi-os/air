// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The A-10C (claude/plans/air-a10.md) while it is made: what tools/a10 has built, by
// file name, kept out of git beside the game's models, so a clone without them lists
// none, and what the engine draws it by.
import { airframe } from './airframes'
import { STATE } from './flight'
import { built as rounds, KINDS, type Carriage, type Kind, type Rack, type Side } from './hang'

const files = import.meta.glob<string>('../assets/a10c{,-cockpit,-far}{,-new}.glb', { query: '?url', import: 'default', eager: true })
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))
// model is one of them, the finished one where there is one, or <name>-new.glb while it is made.
export const model = (name: string): string | undefined => built[`${name}.glb`] ?? built[`${name}-new.glb`]

// The flight core's own figures (world/games/air/aircraft/a10c a10c.go): the flaps' whole
// travel, and the gun's rate over its seven barrels.
export const FLAP = 20 * (Math.PI / 180)
const FIRING = { turn: ((3900 / 60) * 2 * Math.PI) / 7, rise: 0.55, stop: 0.5, gap: 0.1 } // rad/s; s to its full rate, and to stand still again (both guessed); s without a round that end a burst, since a quick screen draws frames between two
// A tab turns against its elevator, so much of its angle (guessed)
export const TAB = 0.6
// The fans turn far faster than a frame is drawn. Turned by hand's pace on the ground
// at idle and a few times that at full, they are seen to turn and never to flicker or
// run backwards.
const FAN = 14 // rad/s

// Moving is what goes on turning between one frame and the next, for one jet.
export interface Moving {
  fans: [number, number] // rad
  barrels: number // rad
  turning: number // rad/s, the barrels'
  spent: number // the rounds it had fired a frame ago
  since: number // s since the last
}

const whole = 2 * Math.PI
const about = (angle: number) => (angle > Math.PI ? angle - whole : angle)

// advance moves them on by dt from the flight core's state, or, for a jet flown
// elsewhere, which sends none, as one in a cruise. The barrels turn while the count of
// rounds it has fired goes up. Its fourth argument is the SR22's, the seconds since a
// parachute was pulled.
export function advance(moving: Moving | undefined, words: ArrayLike<number> | null | undefined, dt: number, _pulled?: number, spent = 0): Moving {
  const m = moving ?? { fans: [0, 0], barrels: 0, turning: 0, spent, since: FIRING.gap }
  for (const k of [0, 1] as const) m.fans[k] = (m.fans[k] + FAN * Math.max(0, words ? words[STATE.engine + 2 * k] * (1 - Math.min(1, words[STATE.engine_harm + k])) : 0.8) * dt) % whole
  if (dt > 0) {
    m.since = spent > m.spent ? 0 : m.since + dt
    m.turning = m.since < FIRING.gap ? Math.min(FIRING.turn, m.turning + (FIRING.turn * dt) / FIRING.rise) : Math.max(0, m.turning - (FIRING.turn * dt) / FIRING.stop)
    m.spent = spent
  }
  m.barrels = (m.barrels + m.turning * dt) % whole
  return m
}

// value is each drive's setting that the F/A-18C has no such joint for, and the few it
// has that a jet flown elsewhere, which sends no surfaces, would move as an F/A-18C's.
type Surfaces = { stabL: number; stabR: number; rudder: number; slat?: number; aileronL?: number; aileronR?: number; trailingL?: number }
export interface Jet {
  surfaces?: Surfaces | null
  receptacle?: number
  moving?: Moving
}
const share = (value: number) => Math.min(Math.max(value, 0), 1)
export function value(drive: string, jet: Jet): number | undefined {
  const { surfaces: s, moving: m } = jet
  switch (drive) {
    case 'elevator':
      return s ? (s.stabL + s.stabR) / 2 : 0
    case 'elevator_tab':
      return s ? (-TAB * (s.stabL + s.stabR)) / 2 : 0
    case 'rudder':
      return s?.rudder ?? 0
    case 'aileron.left':
      return s?.aileronL ?? 0
    case 'aileron.right':
      return s?.aileronR ?? 0
    case 'flap':
      return share((s?.trailingL ?? 0) / FLAP)
    case 'slat':
      return share(s?.slat ?? 0)
    case 'receptacle':
      return share(jet.receptacle ?? 0)
    case 'fan.left':
      return about(m?.fans[0] ?? 0)
    case 'fan.right':
      return about(m?.fans[1] ?? 0)
    case 'gun':
      return about(m?.barrels ?? 0)
    default:
      return undefined
  }
}

// CONTACTS is where the physics presses each leg on the ground, its strut's travel and
// spring (a10c.go Gear), and the drawn tyre's radius. The tyres are drawn as they stand
// loaded, so none flattens further (limit 0).
export const CONTACTS = {
  nose: { attach: [4.80178, -2.5552, 0.33782], radius: 0.301, travel: 0.45, strut: 3e5, tyre: 1e6, limit: 0 },
  left: { attach: [-0.62683, -2.6384, -2.65176], radius: 0.442, travel: 0.45, strut: 9e5, tyre: 1.2e6, limit: 0 },
  right: { attach: [-0.62683, -2.6384, 2.65176], radius: 0.442, travel: 0.45, strut: 9e5, tyre: 1.2e6, limit: 0 },
}

// MODELS are the stores that hang here as another model than their code's own
// (KINDS): the Air Force's guided bombs, on bodies without the Navy's coat, the
// 600 gallon tank, the Sidewinders' twin launcher and the targeting pod.
const MODELS: Record<string, Kind> = { gbu12: 'gbu12_plain', gbu38: 'gbu38_plain', gbu54: 'gbu54_plain', gbu10: 'gbu10_plain', gbu31: 'gbu31_plain', tank: 'tank600', twin: 'lau105', litening: 'litening-right' }
// SIDES is where on its rack or launcher each place the stations name by a letter is:
// the triple rack's, the Mavericks' single launcher's, and their triple one's.
const SIDES: Record<string, Side> = { a: 'centre', b: 'left', c: 'right', d: 'centre', e: 'centre', f: 'left', g: 'right' }

// carriage is what each entry of the jet's stations (world games/air/aircraft/a10c
// stations.go) hangs: a store or a rack from the station's pylon, which is part of
// the airframe, or a store on the rack there. The twin launcher's outboard rail is
// the first of its two places, to port on station 1 and to starboard on 11.
export function carriage(points: Points): Carriage['parts'] {
  const parts: Carriage['parts'] = {}
  airframe('a10c').stores.stations.forEach((station, at) => {
    const number = at + 1
    const [part] = points.hardpoints[number]?.parts ?? []
    if (!part) return
    const add = (id: string, entry: string, rack?: Rack) => {
      const kind = MODELS[id] ?? KINDS[id]
      if (kind && (kind === 'aim9m' || rounds[kind])) parts[entry] = { round: { part, kind, ...(rack && { rack }) } }
    }
    for (const fixture of station.fixtures) {
      const [name] = fixture.hardware ?? []
      if (name) add(fixture.name, name)
      const kind = parts[name]?.round?.kind
      fixture.places?.forEach((place, index) => {
        const outboard = (index === 0) === (number === 1) ? 'left' : 'right'
        for (const [id, [entry]] of Object.entries(place)) add(id, entry, kind && { name, kind, side: fixture.name === 'twin' ? outboard : SIDES[entry.slice(-1)] })
      })
    }
  })
  return parts
}

// Points is what is read here of the model's points file (tools/a10 places.py),
// metres in the jet's frame: x forward, y up, z to starboard.
export interface Points {
  hardpoints: Record<string, { parts: string[] }>
  [name: string]: unknown
}
type Document = { points: Points; joints: unknown; motion?: unknown; stages?: Record<string, number> }
const documents = import.meta.glob<Document>('../assets/a10c{,-new}.json', { import: 'default', eager: true })
const document = (documents['../assets/a10c.json'] ?? documents['../assets/a10c-new.json']) as Document | undefined

if (document) document.points.carriage = carriage(document.points)

// row is the jet's entry in engine.ts AIRCRAFT_MODELS, or null in a clone without its
// model.
export const row =
  document && model('a10c')
    ? {
        ...(model('a10c-cockpit') && { cockpit: () => import('./a10c-station').then((module) => module.cockpit) }), // loaded for the pilot's own jet alone (station.ts)
        far: model('a10c-far'), // its distant stages, once built
        stages: document.stages,
        length: 16.26, // 53 ft 4 in
        exterior: { url: model('a10c')!, points: document },
        nose: CONTACTS.nose.attach[0],
        stance: 2.54, // where the core stands it with full internal fuel
        flames: true, // it has none: no burner's cones
        contacts: CONTACTS,
        whole: true, // value is asked first
        value,
        advance,
        // by the pilot's lights' order (engine.ts exterior_lights)
        lights: { position: ['position_tip_left', 'position_tip_right', 'position_tail'], strobe: ['strobe_spine'], landing: 'landing' },
        wing: { weight: 16580 * 9.81, area: 47.0 }, // N at mid fuel, and 506 ft²
      }
    : null
