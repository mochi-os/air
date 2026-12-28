// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The naval J-35 (claude/plans/air-j35.md): what tools/j35 has built, by file
// name. A model still being made is named -new and kept out of git, so a clone
// lists only the finished ones.
import type { Object3D } from 'three'

import type { Carriage, Hardpoint, Kind } from './hang'
import type { Jet } from './raptor'

const urls = import.meta.glob<string>(['../assets/j35{,-far}{,-new}.glb', '../assets/j35-cockpit-new.glb'], { query: '?url', import: 'default', eager: true })

export const built: Record<string, string> = Object.fromEntries(Object.entries(urls).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// model is one of them, the finished one where there is one.
const model = (name: string): string | undefined => built[`${name}.glb`] ?? built[`${name}-new.glb`]

// clean is the jet as it flies with nothing hung outside: its wing pylons,
// launchers and racks and the radar reflector stand hidden until a load shows
// them.
export function clean(scene: Object3D): Object3D {
  const jet = scene.clone(true)
  jet.traverse((node) => {
    if (/^(pylon|launcher|rack)_\d+$|^reflector$/.test(node.name)) node.visible = false
  })
  return jet
}

// value is a drive's setting that the F/A-18C has no such joint for, its two
// weapon bays' doors, and undefined for any other.
export function value(drive: string, jet: Jet): number | undefined {
  const [first, which] = drive.split('.')
  return first === 'bay' ? Math.min(Math.max(jet.bays?.[which] ?? 0, 0), 1) : undefined
}

// Points is what is read here of the model's points file (tools/j35 build.py),
// metres in the jet's frame: x forward, y up, z to starboard.
export interface Points {
  hardpoints: Record<string, Hardpoint & { parts: string[] }>
  [name: string]: unknown
}

// carriage is what each entry of the jet's stations (world games/air/aircraft/j35
// stations.go) shows: a wing station's pylon with the launcher or the rack its
// round hangs from, which stay once it has gone, and each round on its own seat.
// The bay's PL-15 is the one whose tail fins fold.
export function carriage(points: Points): Carriage['parts'] {
  const parts: Carriage['parts'] = {}
  for (const [number, point] of Object.entries(points.hardpoints)) {
    const held = (fixture: string) => point.parts.filter((part) => part.startsWith('pylon_') || part.startsWith(fixture))
    const rail = held('launcher_')
    const rack = held('rack_')
    if (rail.length) parts[`rail${number}`] = { parts: rail }
    if (rack.length > 1) parts[`rack${number}`] = { parts: rack }
    for (const [part, seat] of Object.entries(point.rounds)) {
      const code = seat.kind === 'pl15e' ? 'pl15' : seat.kind
      parts[`${code}${number}`] = { parts: part.startsWith('rack_') ? rack : rail, round: { part, kind: seat.kind as Kind } }
    }
  }
  return parts
}

// CONTACTS is where the physics presses each leg on the ground, its strut's
// travel and spring (j35.go Gear), and the drawn tyre's radius. The tyres are
// drawn as they stand loaded, so none flattens further (limit 0).
export const CONTACTS = {
  nose: { attach: [4.605, -2.069, 0], radius: 0.278, travel: 0.45, strut: 7.2e5, tyre: 1.4e6, limit: 0 },
  left: { attach: [-0.63, -2.057, -1.837], radius: 0.412, travel: 0.5, strut: 1.43e6, tyre: 1.9e6, limit: 0 },
  right: { attach: [-0.63, -2.057, 1.837], radius: 0.412, travel: 0.5, strut: 1.43e6, tyre: 1.9e6, limit: 0 },
}

type Document = { points: Points; joints: unknown; motion?: unknown; stages?: Record<string, number> }
const documents = import.meta.glob<Document>('../assets/j35{,-new}.json', { import: 'default', eager: true })
const document = documents['../assets/j35.json'] ?? documents['../assets/j35-new.json']
if (document) document.points.carriage = carriage(document.points)

// row is the jet's entry in engine.ts AIRCRAFT_MODELS, or null in a clone
// without its model.
export const row =
  document && model('j35')
    ? {
        far: model('j35-far'), // its distant stages, once built
        stages: document.stages,
        length: 17.7,
        exterior: { url: model('j35')!, points: document },
        cockpit: () => import('./j35cockpit').then((module) => module.cockpit), // null where it is not built: flown from its HUD then
        nose: CONTACTS.nose.attach[0],
        stance: 1.99, // where the core stands it with full internal fuel
        flames: true,
        flame: 1.06, // each flame's width over an F/A-18C's: the root of their engines' thrusts in full reheat, 88.3 kN to 78.7
        contacts: CONTACTS,
        value,
        // a lamp above and below each wing tip and one on each fin, by the pilot's lights' order (engine.ts exterior_lights)
        lights: {
          position: ['position_above_left', 'position_above_right', 'position_tail_left', 'position_tail_right', 'position_below_left', 'position_below_right'],
          strobe: ['strobe_above', 'strobe_below'],
          landing: 'landing',
        },
        wing: { weight: 21200 * 9.81, area: 63.5 }, // N at mid fuel, and m²
      }
    : null
