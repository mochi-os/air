// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Rafale EH and its stores (claude/plans/air-rafale.md): what tools/rafale
// has built, by file name, each as <name>.glb once it is finished and
// <name>-new.glb, out of git, while it is made. A clone without them lists none.
import type { Carriage, Hardpoint, Kind } from './hang'

const urls = import.meta.glob<string>(['../assets/{rafale,mica-infrared,mica-radar}{,-far}{,-new}.glb', '../assets/rafale-{cockpit,parked}{,-new}.glb', '../assets/{hammer,scalp,at730}{,-new}.glb'], { query: '?url', import: 'default', eager: true })

export const built: Record<string, string> = Object.fromEntries(Object.entries(urls).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// model is one of them, the finished one where there is one.
export const model = (name: string): string | undefined => built[`${name}.glb`] ?? built[`${name}-new.glb`]

// Points is what is read here of the model's points file (tools/rafale
// build.py), metres in the jet's frame: x forward, y up, z to starboard.
export interface Points {
  hardpoints: Record<string, Partial<Hardpoint> & { parts: string[] }>
  [name: string]: unknown
}

// A rail or an ejector seats either missile of a kind of seat: MICA with either
// seeker on the wing's rails, a Meteor or a radar MICA under the fuselage's sides.
const SEATS: Record<string, string[]> = { mica: ['mica-infrared', 'mica-radar'], meteor: ['meteor', 'mica-radar'] }

// RACK is the places of the triple rack a middle pylon hangs in its launcher's
// stead, by the letter stations.go gives each.
const RACK = { a: 'centre', b: 'left', c: 'right' } as const

// carriage is what each entry of the jet's stations (world games/air/aircraft/rafale
// stations.go) shows: a missile on its rail or ejector, a pylon, and the tank on
// it, the middle line's the smaller one, or the SCALP under it. A store's code is
// its model's name.
export function carriage(points: Points): Carriage['parts'] {
  const parts: Carriage['parts'] = {}
  for (const [number, point] of Object.entries(points.hardpoints)) {
    const tanks = point.parts.filter((part) => part.startsWith('tank_'))
    const bare = point.parts.filter((part) => !part.startsWith('tank_'))
    if (tanks.length) parts[`${tanks[0] === 'tank_centre' ? 'tank-small' : 'tank'}${number}`] = { parts: tanks }
    if (tanks.length) parts[`pylon${number}`] = { parts: bare }
    if (tanks.some((part) => part.startsWith('tank_inner'))) parts[`scalp${number}`] = { round: { part: bare[0], kind: 'scalp' } }
    const launcher = bare.some((part) => part.startsWith('launcher_'))
    if (launcher && point.store) {
      const pylon = bare.filter((part) => part.startsWith('pylon_'))
      parts[`pylon-small${number}`] = { parts: pylon }
      parts[`at730${number}`] = { round: { part: pylon[0], kind: 'at730' } }
      for (const [letter, side] of Object.entries(RACK)) parts[`hammer${number}${letter}`] = { round: { part: pylon[0], kind: 'hammer', rack: { name: `at730${number}`, kind: 'at730', side } } }
    }
    for (const [part, seat] of Object.entries(point.rounds ?? {})) {
      const rail = seat.kind === 'mica' && bare.length > 0
      if (rail) parts[`rail${number}`] = { parts: bare }
      for (const kind of SEATS[seat.kind] ?? []) parts[`${kind}${number}`] = { ...(bare.length && !rail ? { parts: bare } : {}), round: { part, kind: kind as Kind } }
    }
  }
  return parts
}

// CONTACTS is where the physics presses each leg on the ground, its strut's
// travel and spring (rafale.go Gear), and the drawn tyre's radius. The tyres are
// drawn as they stand loaded, so none flattens further (limit 0).
export const CONTACTS = {
  nose: { attach: [4.431, -1.803, 0], radius: 0.181, travel: 0.4, strut: 4.5e5, tyre: 1e6, limit: 0 },
  left: { attach: [-0.381, -1.898, -1.414], radius: 0.39, travel: 0.45, strut: 9e5, tyre: 1.4e6, limit: 0 },
  right: { attach: [-0.381, -1.898, 1.414], radius: 0.39, travel: 0.45, strut: 9e5, tyre: 1.4e6, limit: 0 },
}

type Document = { points: Points; joints: unknown; motion?: unknown; stages?: Record<string, number> }
const documents = import.meta.glob<Document>('../assets/rafale{,-new}.json', { import: 'default', eager: true })
const document = documents['../assets/rafale.json'] ?? documents['../assets/rafale-new.json']
if (document) document.points.carriage = carriage(document.points)

// row is the jet's entry in engine.ts AIRCRAFT_MODELS, or null in a clone
// without its model.
export const row =
  document && model('rafale')
    ? {
        stages: document.stages,
        length: 15.3,
        far: model('rafale-far'), // its distant stages, once built
        exterior: { url: model('rafale')!, points: document },
        ...(model('rafale-cockpit') && { cockpit: () => import('./rafale-station').then((module) => module.cockpit) }), // loaded for the pilot's own jet alone (station.ts)
        nose: CONTACTS.nose.attach[0],
        stance: 1.82, // where the core stands it with full internal fuel
        flames: true,
        flame: 0.98, // each flame's width over an F/A-18C's: the root of their engines' thrusts in full reheat, 75 kN to 78.7
        contacts: CONTACTS,
        // by the pilot's lights' order (engine.ts exterior_lights): it has no flashing one
        lights: { position: ['position_tip_left', 'position_tip_right', 'position_tail', 'position_wing_left', 'position_wing_right'], strobe: [], landing: 'landing_nose_left' },
        wing: { weight: 11850 * 9.81, area: 45.7 }, // N at mid fuel, and the maker's wing area
      }
    : null
