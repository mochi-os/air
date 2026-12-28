// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The J-15T and its missiles (claude/plans/air-j15t.md): what tools/j15t has
// built, by file name, each as <name>.glb once it is finished and
// <name>-new.glb, out of git, while it is made. A clone without them lists none.
import type { Object3D } from 'three'

import type { Carriage, Hardpoint, Kind } from './hang'
import type { Jet as Other } from './raptor'

const urls = import.meta.glob<string>(['../assets/j15t{,-far,-cockpit}{,-new}.glb', '../assets/{pl10,pl15,yj83k}{,-new}.glb'], { query: '?url', import: 'default', eager: true })

export const built: Record<string, string> = Object.fromEntries(Object.entries(urls).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// model is one of them, the finished one where there is one.
export const model = (name: string): string | undefined => built[`${name}.glb`] ?? built[`${name}-new.glb`]

// clean is a model as it flies with nothing hung under its wings: the pylons,
// launchers and racks stand hidden until a load shows them, and the holdback
// until the catapult takes the jet.
export function clean(scene: Object3D): Object3D {
  const model = scene.clone(true)
  model.traverse((node) => {
    if (/^((pylon|launcher|rack|ejector)_\d+|holdback)$/.test(node.name)) node.visible = false
  })
  return model
}

// Jet is what the drives are read from: raptor.ts's, and whether the jet stands
// held on a catapult.
export interface Jet extends Other {
  held?: boolean
}

// value is a drive's setting that the F/A-18C has no such joint for, and
// undefined for any other. The infrared search sensor's ball looks ahead: it
// searches nothing the game has.
export function value(drive: string, jet: Jet): number | undefined {
  switch (drive) {
    case 'holdback':
      return jet.held ? 1 : 0
    case 'sensor':
      return 0
    default:
      return undefined
  }
}

// Points is what is read here of the model's points file (tools/j15t parts.py),
// metres in the jet's frame: x forward, y up, z to starboard.
export interface Points {
  hardpoints: Record<string, Hardpoint & { parts: string[] }>
  [name: string]: unknown
}

// carriage is what each entry of the jet's stations (world
// games/air/aircraft/j15t stations.go) shows, by its name there: a launcher or
// rack with the pylon it hangs from, an ejector, and a missile on the one that
// carries its kind. The wingtips' rails are the wing's own. The store's code is
// its model's name.
export function carriage(points: Points): Carriage['parts'] {
  const parts: Carriage['parts'] = {}
  for (const [number, point] of Object.entries(points.hardpoints)) {
    const pylon = point.parts.filter((part) => part.startsWith('pylon_'))
    for (const part of point.parts) if (!pylon.includes(part)) parts[part.replace('_', '')] = { parts: [...pylon, part] }
    for (const [part, seat] of Object.entries(point.rounds)) parts[`${seat.kind}${number}`] = { round: { part, kind: seat.kind as Kind } }
  }
  return parts
}

// CONTACTS is where the physics presses each leg on the ground, its strut's
// travel and spring (j15t.go Gear), and the drawn tyre's radius. The tyres are
// drawn as they stand loaded, so none flattens further (limit 0).
export const CONTACTS = {
  nose: { attach: [5.39511, -2.4367, 0], radius: 0.31, travel: 0.48, strut: 7.9e5, tyre: 1.6e6, limit: 0 },
  left: { attach: [-0.725, -2.6155, -2.33], radius: 0.495, travel: 0.5, strut: 1.58e6, tyre: 2.2e6, limit: 0 },
  right: { attach: [-0.725, -2.6155, 2.33], radius: 0.495, travel: 0.5, strut: 1.58e6, tyre: 2.2e6, limit: 0 },
}

type Document = { points: Points; joints: unknown; motion?: unknown; stages?: Record<string, number> }
const documents = import.meta.glob<Document>('../assets/j15t{,-new}.json', { import: 'default', eager: true })
const document = documents['../assets/j15t.json'] ?? documents['../assets/j15t-new.json']
if (document) document.points.carriage = carriage(document.points)

// row is the jet's entry in engine.ts AIRCRAFT_MODELS, or null in a clone
// without its model.
export const row =
  document && model('j15t')
    ? {
        stages: document.stages,
        length: 21.9,
        far: model('j15t-far'), // its distant stages, once built
        exterior: { url: model('j15t')!, points: document },
        nose: CONTACTS.nose.attach[0],
        stance: 2.52, // where the core stands it with full internal fuel
        flames: true,
        flame: 1.3, // each flame's width over an F/A-18C's: the root of their engines' thrusts in full reheat, 132 kN to 78.7
        contacts: CONTACTS,
        value,
        // by the pilot's lights' order (engine.ts exterior_lights)
        lights: { position: ['position_fold_left', 'position_fold_right', 'position_tail_left', 'position_tail_right'], strobe: ['strobe_above', 'strobe_below'], landing: 'landing' },
        wing: { weight: 22200 * 9.81, area: 67.84 }, // N at mid fuel, and the manual's wing area
        ...(model('j15t-cockpit') && { cockpit: () => import('./j15t-station').then((module) => module.cockpit) }), // loaded for the pilot's own jet alone (station.ts)
      }
    : null
