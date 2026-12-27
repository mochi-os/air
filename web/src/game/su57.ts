// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Su-57 (claude/plans/air-su57.md) while it is made: what tools/su57 has
// built, by file name, kept out of git beside the game's models as
// <name>-new.glb, so a clone without one lists none.
import * as THREE from 'three'

import type { Layout } from './drogue'
import type { Carriage, Kind, Seat } from './hang'
import type { Jet as Other } from './raptor'

const files = import.meta.glob<string>(
  ['../assets/su57-new.glb', '../assets/su57-far-new.glb', '../assets/su57-cockpit-new.glb', '../assets/su57-parachute-new.glb', '../assets/r77m-new.glb', '../assets/r74m2-new.glb', '../assets/kh58-new.glb', '../assets/kh69-new.glb'],
  { query: '?url', import: 'default', eager: true }
)
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

const RADIAN = 180 / Math.PI
const within = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high)

// How the nozzles share the tail's work, and the fins' throw: the flight core's
// own figures (world/games/air/aircraft/su57 su57.go, Nozzle and Throw).
const NOZZLE = { pitch: 1.1, roll: 1, yaw: 0.3, limit: 16 / RADIAN, fade: { low: 8000, high: 40000, least: 0.33 } }
const FIN = 25 / RADIAN
const EXTENSION = 30 / RADIAN // how far the root extensions droop: guessed, the leading edge flaps' most

export type Side = 'left' | 'right'

// Jet is what the drives are read from: raptor.ts's, with the leading edge flaps
// and the braking parachutes.
export interface Jet extends Omit<Other, 'surfaces'> {
  parachute?: number // 0 stowed to 1 out
  surfaces?: NonNullable<Other['surfaces']> & { slat?: number }
}

// vector is how far one engine's nozzle stands turned, rad, positive exhaust
// down: with the tailplanes together, with their difference to roll and with the
// fins, whole when slow and a third of it fast.
export function vector(jet: Jet, side: Side): number {
  if (!jet.surfaces) return 0
  const { stabL, stabR, rudder } = jet.surfaces
  const { low, high, least } = NOZZLE.fade
  const share = 1 - (1 - least) * within((jet.pressure - low) / (high - low), 0, 1)
  const apart = NOZZLE.roll * ((stabL - stabR) / 2) - NOZZLE.yaw * rudder
  const turn = NOZZLE.pitch * ((stabL + stabR) / 2) + (side === 'left' ? apart : -apart)
  return within(turn * share, -NOZZLE.limit, NOZZLE.limit)
}

// value is a drive's setting that the F/A-18C has no such joint for, and
// undefined for any other. The fins turn whole, together to yaw and trailing
// edges out to brake; the root extensions droop with the leading edge flaps,
// never up; the braking parachutes' door opens as they are called out.
export function value(drive: string, jet: Jet): number | undefined {
  const [first, ...rest] = drive.split('.')
  const which = rest.join('.')
  switch (first) {
    case 'vector':
      return vector(jet, which as Side) / NOZZLE.limit
    case 'rudder':
      return which ? within((jet.surfaces?.rudder ?? 0) + (which === 'left' ? -jet.toe : jet.toe), -FIN, FIN) : undefined
    case 'extension':
      return within(jet.surfaces?.slat ?? 0, 0, EXTENSION)
    case 'bay':
      return within(jet.bays?.[which] ?? 0, 0, 1)
    case 'launcher':
      return within(jet.launchers?.[which] ?? 0, 0, 1)
    case 'parachute':
      return within(jet.parachute ?? 0, 0, 1)
    default:
      return undefined
  }
}

// Nozzle is where the points file puts one: its exit, and the hinge and axis it
// turns on, metres in the jet's frame.
export interface Nozzle {
  exit: number[]
  hinge: number[]
  axis: number[]
}

const AFT = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), Math.PI) // a flame's own +x onto the jet's aft, as plume.ts rig lays it
const _hinge = new THREE.Vector3()
const _axis = new THREE.Vector3()
const _turn = new THREE.Quaternion()

// swing turns each engine's flame with its own nozzle, port first, as far as each
// stands turned: they stand on slanting axes, and turn apart as well as together.
export function swing(rig: { flames: THREE.Object3D[]; exits: THREE.Vector3[] }, nozzles: Record<string, Nozzle>, turned: number[]): void {
  ;(['left', 'right'] as const).forEach((side, i) => {
    const { exit, hinge, axis } = nozzles[side]
    _hinge.fromArray(hinge)
    _turn.setFromAxisAngle(_axis.fromArray(axis).normalize(), turned[i])
    rig.exits[i].fromArray(exit).sub(_hinge).applyQuaternion(_turn).add(_hinge)
    rig.flames[i].position.copy(rig.exits[i])
    rig.flames[i].quaternion.copy(_turn).multiply(AFT)
  })
}

// Points is what is read here of the model's points file (tools/su57 rig.py),
// metres in the jet's frame: x forward, y up, z to starboard. A seat that takes
// several missiles lists their kinds, and one that needs a part fitted names it.
export interface Points {
  hardpoints: Record<string, { parts: string[]; rounds: Record<string, Seat & { kinds?: string[]; parts?: string[] }> }>
  nozzles: Record<string, Nozzle>
  [name: string]: unknown
}

// carriage is what each entry of the jet's stations (world games/air/aircraft/su57
// stations.go) shows: a missile on the rail or launcher of its own bay, an R-77M
// in the forward one by the adapter a heavy missile does without. The store's code
// is its model's name.
export function carriage(points: Points): Carriage['parts'] {
  const parts: Carriage['parts'] = {}
  for (const [number, point] of Object.entries(points.hardpoints))
    for (const [part, seat] of Object.entries(point.rounds))
      for (const kind of seat.kinds ?? [seat.kind]) parts[`${kind}${number}`] = { parts: [...point.parts, ...(seat.parts ?? [])], round: { part, kind: kind as Kind } }
  return parts
}

// CONTACTS is where the physics presses each leg on the ground, its strut's
// travel and spring (su57.go Gear), and the drawn tyre's radius. The tyres are
// drawn as they stand loaded, so none flattens further (limit 0).
export const CONTACTS = {
  nose: { attach: [5.48548, -2.047, 0], radius: 0.31, travel: 0.45, strut: 8.3e5, tyre: 1.6e6, limit: 0 },
  left: { attach: [-0.61319, -2.132, -2.49476], radius: 0.515, travel: 0.5, strut: 1.64e6, tyre: 2.2e6, limit: 0 },
  right: { attach: [-0.61319, -2.132, 2.49476], radius: 0.515, travel: 0.5, strut: 1.64e6, tyre: 2.2e6, limit: 0 },
}

type Document = { points: Points; joints: unknown; motion?: unknown; stages?: Record<string, number> }
const [document] = Object.values(import.meta.glob<Document>('../assets/su57-new.json', { import: 'default', eager: true }))
if (document) document.points.carriage = carriage(document.points)
const [canopies] = Object.values(import.meta.glob<Layout>('../assets/su57-parachute-new.json', { import: 'default', eager: true })) as (Layout | undefined)[]

// row is the jet's entry in engine.ts AIRCRAFT_MODELS, or null in a clone
// without its model.
export const row =
  document && built['su57-new.glb']
    ? {
        far: built['su57-far-new.glb'],
        stages: document.stages,
        length: 20.1,
        exterior: { url: built['su57-new.glb'], points: document },
        cockpit: () => import('./su57-station').then((module) => module.cockpit), // its own (station.ts), loaded with its model
        nose: CONTACTS.nose.attach[0],
        stance: 2.05, // where the core stands it with full internal fuel
        flames: true,
        flame: 1.34, // each flame's width over an F/A-18C's: the root of their engines' thrusts in full reheat, 142.2 kN to 78.7
        contacts: CONTACTS,
        value,
        ...(canopies && built['su57-parachute-new.glb'] && { drogue: { url: built['su57-parachute-new.glb'], layout: canopies } }), // its braking parachutes (drogue.ts), made fast at the points file's place
        vector: (jet: Jet) => [vector(jet, 'left'), vector(jet, 'right')],
        swing,
        // by the pilot's lights' order (engine.ts exterior_lights)
        lights: { position: ['position_left', 'position_right', 'position_tail'], strobe: ['beacon_upper'], landing: 'landing' },
        wing: { weight: 23600 * 9.81, area: 78.8 }, // N at mid fuel, and the press's wing area
      }
    : null
