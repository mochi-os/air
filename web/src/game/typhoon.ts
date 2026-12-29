// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Typhoon FGR4 and its missiles (claude/plans/air-typhoon.md).
import type { Carriage, Hardpoint, Kind } from './hang'
import type { Layout } from './drogue'
import type { Jet as Other } from './raptor'

// built is each model tools/typhoon has built, by its file's name, to its url.
// A build sits beside the game as <name>-new.glb until it ships, kept out of
// git, so a clone without one lists none.
const files = import.meta.glob<string>(['../assets/typhoon-new.glb', '../assets/typhoon-cockpit-new.glb', '../assets/typhoon-far-new.glb', '../assets/typhoon-parachute-new.glb', '../assets/meteor-new.glb', '../assets/asraam-new.glb'], {
  query: '?url',
  import: 'default',
  eager: true,
})
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

const within = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high)

// Jet is what the drives are read from: raptor.ts's, with the leading edge slats and
// the braking parachute.
export interface Jet extends Omit<Other, 'surfaces'> {
  surfaces?: NonNullable<Other['surfaces']> & { slat?: number }
  parachute?: number // 0 stowed to 1 out
}

// value is a drive's setting that the F/A-18C has no such joint for, and undefined
// for any other. The intakes' lips lower as the slats do, for the air to turn into
// them when slow and nose high, once the jet moves fast enough for it to matter: a
// guess, no schedule being published; parked jets' photos show them raised.
const LIPS = { slat: (20 * Math.PI) / 180, slow: 1000, moving: 3000 } // rad; Pa, some 40 to 70 m/s near the ground
export function value(drive: string, jet: Jet): number | undefined {
  switch (drive) {
    case 'intake':
      return within((jet.surfaces?.slat ?? 0) / LIPS.slat, 0, 1) * within((jet.pressure - LIPS.slow) / (LIPS.moving - LIPS.slow), 0, 1)
    case 'parachute':
      return within(jet.parachute ?? 0, 0, 1)
    default:
      return undefined
  }
}

// Points is what is read here of the model's points file (tools/typhoon build.py),
// metres in the jet's frame: x forward, y up, z to starboard.
export interface Points {
  hardpoints: Record<string, Partial<Hardpoint> & { parts: string[] }>
  [name: string]: unknown
}

// SEATS are the stores each of the jet's seats takes, by the kind its points file
// names there: an ASRAAM on a rail, a Meteor or an AIM-120C under the body.
const SEATS: Record<string, [string, string][]> = { asraam: [['asraam', 'asraam']], meteor: [['meteor', 'meteor'], ['120c', 'aim120c']] }

// carriage is what each entry of the jet's stations (world games/air/aircraft/typhoon
// stations.go) shows, by its name there: a rail with the pylon it hangs from, a tank's
// pylon, the tank, and a missile on what carries its kind. The recesses' launchers are
// inside the body, which carries their missiles itself.
export function carriage(points: Points): Carriage['parts'] {
  const parts: Carriage['parts'] = {}
  for (const [number, point] of Object.entries(points.hardpoints)) {
    const tanks = point.parts.filter((part) => part.startsWith('tank_')), bare = point.parts.filter((part) => !part.startsWith('tank_'))
    if (tanks.length) parts[`tank${number}`] = { parts: tanks }
    if (bare.length) parts[`${bare.some((part) => part.startsWith('rail_')) ? 'rail' : 'pylon'}${number}`] = { parts: bare }
    for (const [part, seat] of Object.entries(point.rounds ?? {})) for (const [store, kind] of SEATS[seat.kind] ?? []) parts[`${store}${number}`] = { round: { part, kind: kind as Kind } }
  }
  return parts
}

// CONTACTS is where the physics presses each leg on the ground, its strut's travel
// and spring (typhoon.go Gear), and the drawn tyre's radius. The tyres are drawn as
// they stand loaded, so none flattens further (limit 0).
export const CONTACTS = {
  nose: { attach: [3.693, -2.245, 0], radius: 0.251, travel: 0.45, strut: 4.5e5, tyre: 1e6, limit: 0 },
  left: { attach: [-0.498, -2.283, -2.023], radius: 0.384, travel: 0.5, strut: 9e5, tyre: 1.4e6, limit: 0 },
  right: { attach: [-0.498, -2.283, 2.023], radius: 0.384, travel: 0.5, strut: 9e5, tyre: 1.4e6, limit: 0 },
}

type Document = { points: Points; joints: unknown; motion?: unknown; stages?: Record<string, number> }
const [document] = Object.values(import.meta.glob<Document>('../assets/typhoon-new.json', { import: 'default', eager: true })) as (Document | undefined)[]
if (document) document.points.carriage = carriage(document.points)
const [canopy] = Object.values(import.meta.glob<Layout>('../assets/typhoon-parachute-new.json', { import: 'default', eager: true })) as (Layout | undefined)[]

// row is the jet's entry in engine.ts AIRCRAFT_MODELS, or null in a clone without its
// model.
export const row =
  document && built['typhoon-new.glb']
    ? {
        stages: document.stages,
        length: 15.96,
        far: built['typhoon-far-new.glb'], // its distant stages, once built
        exterior: { url: built['typhoon-new.glb'], points: document },
        nose: CONTACTS.nose.attach[0],
        stance: 2.21, // where the core stands it with full internal fuel
        flames: true,
        flame: 1.07, // each flame's width over an F/A-18C's: the root of their engines' thrusts in full reheat, 90 kN to 78.7
        contacts: CONTACTS,
        value,
        ...(canopy && built['typhoon-parachute-new.glb'] && { drogue: { url: built['typhoon-parachute-new.glb'], layout: canopy } }), // its braking parachute (drogue.ts), made fast at the points file's place
        // by the pilot's lights' order (engine.ts exterior_lights); a landing light on each main leg's door
        lights: { position: ['position_left', 'position_right', 'position_tail'], strobe: ['strobe_spine', 'strobe_belly'], landing: ['landing_left', 'landing_right'] },
        wing: { weight: 14000 * 9.81, area: 51.2 }, // N at mid fuel, and the maker's wing area
        ...(built['typhoon-cockpit-new.glb'] && { cockpit: () => import('./typhoon-station').then((module) => module.cockpit) }), // loaded for the pilot's own jet alone (station.ts)
      }
    : null
