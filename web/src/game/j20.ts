// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The J-20 (claude/plans/air-j20.md): what tools/j20 has built, by file name. A
// build being tried sits beside each as <name>-new, kept out of git.
import type { Object3D } from 'three'

import type { Layout } from './drogue'
import type { Carriage, Hardpoint, Kind } from './hang'
import type { Jet as Other } from './raptor'

const urls = import.meta.glob<string>('../assets/j20{,-cockpit,-far,-parachute}{,-new}.glb', { query: '?url', import: 'default', eager: true })

export const built: Record<string, string> = Object.fromEntries(Object.entries(urls).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// model is one of them, the finished one where there is one.
export const model = (name: string): string | undefined => built[`${name}.glb`] ?? built[`${name}-new.glb`]

// clean is the jet as it flies with nothing hung outside: its wing pylons, their
// racks, rails and tanks stand hidden until a load shows them.
export function clean(scene: Object3D): Object3D {
  const jet = scene.clone(true)
  jet.traverse((node) => {
    if (/^(pylon|rack|rail|tank)_\d+[ab]?$/.test(node.name)) node.visible = false
  })
  return jet
}

const RADIAN = 180 / Math.PI
const within = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high)

// Jet is what the drives are read from: raptor.ts's, with the braking parachutes.
export interface Jet extends Other {
  parachute?: number // 0 stowed to 1 out
}

const FIN = 25 / RADIAN // the fins' throw: the flight core's own (world/games/air/aircraft/j20 j20.go, Throw)

// value is a drive's setting that the F/A-18C has no such joint for, and
// undefined for any other. The fins turn whole, together to yaw and trailing
// edges out to brake; the braking parachutes' lid opens as they are called out.
export function value(drive: string, jet: Jet): number | undefined {
  const [first, ...rest] = drive.split('.')
  const which = rest.join('.')
  switch (first) {
    case 'rudder':
      return which ? within((jet.surfaces?.rudder ?? 0) + (which === 'left' ? -jet.toe : jet.toe), -FIN, FIN) : undefined
    case 'bay':
      return within(jet.bays?.[which] ?? 0, 0, 1)
    case 'parachute':
      return within(jet.parachute ?? 0, 0, 1)
    default:
      return undefined
  }
}

// Points is what is read here of the model's points file (tools/j20 points.py),
// metres in the jet's frame: x forward, y up, z to starboard.
export interface Points {
  hardpoints: Record<string, Hardpoint & { parts: string[] }>
  [name: string]: unknown
}

// carriage is what each entry of the jet's stations (world games/air/aircraft/j20
// stations.go) shows: a missile on its bay's rail or ejector, and under the wing a
// pylon alone, one with its tank, or one with a rack, its two rails and what each
// holds. A missile's code is its model's name.
export function carriage(points: Points): Carriage['parts'] {
  const parts: Carriage['parts'] = {}
  for (const [number, point] of Object.entries(points.hardpoints)) {
    const seats = Object.entries(point.rounds)
    if (!point.parts.includes(`pylon_${number}`)) {
      for (const [part, seat] of seats) parts[`${seat.kind}${number}`] = { parts: point.parts, round: { part, kind: seat.kind as Kind } }
      continue
    }
    const pylon = `pylon_${number}`
    parts[`pylon${number}`] = { parts: [pylon] }
    parts[`tank${number}`] = { parts: [`tank_${number}`] }
    parts[`rack${number}`] = { parts: [pylon, `rack_${number}`, ...seats.map(([part]) => part)] }
    for (const [part, seat] of seats) parts[`${seat.kind}${number}${part.slice(-1)}`] = { round: { part, kind: seat.kind as Kind } }
  }
  return parts
}

// CONTACTS is where the physics presses each leg on the ground, its strut's
// travel and spring (j20.go Gear), and the drawn tyre's radius. The tyres are
// drawn round: each flattens by as much as the photos show it stand flattened,
// its spring the load it then carries over that.
export const CONTACTS = {
  nose: { attach: [5.95127, -2.11, 0], radius: 0.285, travel: 0.45, strut: 6.5e5, tyre: 1.7e6, limit: 0.013 },
  left: { attach: [-0.815, -2.175, -1.8234], radius: 0.475, travel: 0.5, strut: 1.64e6, tyre: 1.44e6, limit: 0.071 },
  right: { attach: [-0.815, -2.175, 1.8234], radius: 0.475, travel: 0.5, strut: 1.64e6, tyre: 1.44e6, limit: 0.071 },
}

type Document = { points: Points; joints: unknown; motion?: unknown; stages?: Record<string, number> }
const documents = import.meta.glob<Document>('../assets/j20{,-new}.json', { import: 'default', eager: true })
const document = documents['../assets/j20.json'] ?? documents['../assets/j20-new.json']
if (document) document.points.carriage = carriage(document.points)
const layouts = import.meta.glob<Layout>('../assets/j20-parachute{,-new}.json', { import: 'default', eager: true })
const canopies = (layouts['../assets/j20-parachute.json'] ?? layouts['../assets/j20-parachute-new.json']) as Layout | undefined

// row is the jet's entry in engine.ts AIRCRAFT_MODELS, or null in a clone
// without its model.
export const row =
  document && model('j20')
    ? {
        ...(model('j20-cockpit') && { cockpit: () => import('./j20-station').then((m) => m.cockpit) }), // loaded for the pilot's own jet alone (station.ts)
        far: model('j20-far'),
        stages: document.stages,
        length: 20.9,
        shine: { roughness: 0.62, metalness: 0.4 }, // its distant stages': the means of its skin's own surface map, which their colours are made for (tools/j20/far.py METAL)
        exterior: { url: model('j20')!, points: document },
        nose: CONTACTS.nose.attach[0],
        stance: 2.1, // where the core stands it with full internal fuel
        flames: true,
        flame: 1.34, // each flame's width over an F/A-18C's: the root of their engines' thrusts in full reheat, 142 kN to 78.7
        contacts: CONTACTS,
        value,
        ...(canopies && model('j20-parachute') && { drogue: { url: model('j20-parachute')!, layout: canopies } }), // its braking parachutes (drogue.ts), made fast at the points file's place
        // by the pilot's lights' order (engine.ts exterior_lights)
        lights: { position: ['position_wing_left', 'position_wing_right', 'position_wing_lower_left', 'position_wing_lower_right', 'position_tail_left', 'position_tail_right'], strobe: ['strobe_above', 'strobe_below'], landing: 'landing' },
        wing: { weight: 23100 * 9.81, area: 73.4 }, // N at mid fuel, and the wing's area as measured (j20.go)
      }
    : null
