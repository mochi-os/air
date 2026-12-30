// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F-22A Raptor (claude/plans/air-f22.md): what tools/f22 has built, by file
// name. Its cockpit is still being made, kept out of git as f22-cockpit-new, so
// a clone lists none.
import type { Object3D } from 'three'

import { built as rounds, type Carriage, type Hardpoint, type Kind } from './hang'

const urls = import.meta.glob<string>(['../assets/f22.glb', '../assets/f22-far.glb', '../assets/f22-cockpit-new.glb'], { query: '?url', import: 'default', eager: true })

export const built: Record<string, string> = Object.fromEntries(Object.entries(urls).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// clean is the jet as it flies with nothing hung outside: its wing pylons and
// their tanks stand hidden until a load shows them.
export function clean(scene: Object3D): Object3D {
  const jet = scene.clone(true)
  jet.traverse((node) => {
    if (/^(pylon|tank)_(left|right)$/.test(node.name)) node.visible = false
  })
  return jet
}

// Jet is what the drives the F/A-18C lacks are read from. The bays, by name
// (main.left, side.right), run 0 shut to 1 open, and the launchers, by their
// station's number, 0 stowed to 1 out.
export interface Jet {
  surfaces?: { stabL: number; stabR: number; rudder: number } // rad, positive trailing edges down, and to port
  toe: number // rad, both rudders' trailing edges in; out, as they brake, below 0
  pressure: number // Pa, the dynamic pressure it flies in
  bays?: Record<string, number>
  launchers?: Record<string, number>
  gun?: number // its door, 0 shut to 1 open
  receptacle?: number
}

// How the nozzles turn with the tailplanes, and the rudders' throw: the flight
// core's own figures (world/games/air/aircraft/f22 f22.go, Nozzle and Throw).
const RADIAN = 180 / Math.PI
const NOZZLE = { pitch: 0.9, limit: 20 / RADIAN, fade: { low: 8000, high: 40000, least: 0.33 } }
const RUDDER = 30 / RADIAN

// LAUNCHERS is the station each launcher's drive belongs to, port to starboard.
export const LAUNCHERS: Record<string, string> = { 'side.left': '1', 1: '2', 2: '3', 3: '4', 4: '5', 5: '6', 6: '7', 'side.right': '8' }

const within = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high)

// vector is how far both engines' nozzles stand turned, rad, positive exhaust
// down: with the tailplanes together, whole when slow and a third of it fast.
export function vector(jet: Jet): number {
  if (!jet.surfaces) return 0
  const { low, high, least } = NOZZLE.fade
  const share = 1 - (1 - least) * within((jet.pressure - low) / (high - low), 0, 1)
  return within(((jet.surfaces.stabL + jet.surfaces.stabR) / 2) * NOZZLE.pitch * share, -NOZZLE.limit, NOZZLE.limit)
}

// value is a drive's setting that the F/A-18C has no such joint for, and
// undefined for any other. The intakes' doors stay shut: when they open is not
// published.
export function value(drive: string, jet: Jet): number | undefined {
  const [first, ...rest] = drive.split('.')
  const which = rest.join('.')
  switch (first) {
    case 'vector':
      return vector(jet)
    case 'rudder':
      return which ? within((jet.surfaces?.rudder ?? 0) + (which === 'left' ? -jet.toe : jet.toe), -RUDDER, RUDDER) : undefined
    case 'bay':
      return within(jet.bays?.[which] ?? 0, 0, 1)
    case 'launcher':
      return within(jet.launchers?.[LAUNCHERS[which]] ?? 0, 0, 1)
    case 'gun':
      return within(jet.gun ?? 0, 0, 1)
    case 'receptacle':
      return within(jet.receptacle ?? 0, 0, 1)
    case 'intake':
      return 0
    default:
      return undefined
  }
}

// Points is what is read here of the model's points file (tools/f22 build.py),
// metres in the jet's frame: x forward, y up, z to starboard.
export interface Points {
  hardpoints: Record<string, Hardpoint & { parts: string[] }>
  [name: string]: unknown
}

// CODES are the store codes the loadout uses for each missile a launcher seats.
const CODES: Partial<Record<Kind, string>> = { aim9m: '9x', aim9x: '9x', aim120c: '120c' }

// carriage is what each entry of the jet's stations (world games/air/aircraft/f22
// stations.go) shows: a missile on its own launcher, numbered 1 to 8 from port,
// and under the wings, 9 and 10, a pylon and its tank. A side launcher seats an
// AIM-9X, or the AIM-9M where that model is not built.
export function carriage(points: Points): Carriage['parts'] {
  const parts: Carriage['parts'] = {
    pylon9: { parts: ['pylon_left'] },
    tank9: { parts: ['tank_left'] },
    pylon10: { parts: ['pylon_right'] },
    tank10: { parts: ['tank_right'] },
  }
  for (const [number, point] of Object.entries(points.hardpoints))
    for (const [part, seat] of Object.entries(point.rounds)) {
      const code = CODES[seat.kind as Kind]
      if (code) parts[`${code}${number}`] = { parts: point.parts, round: { part, kind: seat.kind === 'aim9x' && !rounds.aim9x ? 'aim9m' : (seat.kind as Kind) } }
    }
  return parts
}

// CONTACTS is where the physics presses each leg on the ground, its strut's
// travel and spring (f22.go Gear), and the drawn tyre's radius. The tyres are
// drawn as they stand loaded, so none flattens further (limit 0).
export const CONTACTS = {
  nose: { attach: [5.64388, -1.8945, 0], radius: 0.2464, travel: 0.45, strut: 5e5, tyre: 1e6, limit: 0 },
  left: { attach: [-0.3937, -1.8727, -1.63068], radius: 0.4166, travel: 0.5, strut: 1.6e6, tyre: 2e6, limit: 0 },
  right: { attach: [-0.3937, -1.8727, 1.63068], radius: 0.4166, travel: 0.5, strut: 1.6e6, tyre: 2e6, limit: 0 },
}

const documents = import.meta.glob<{ points: Points; joints: unknown; motion?: unknown; stages?: Record<string, number> }>('../assets/f22.json', { import: 'default', eager: true })
const [document] = Object.values(documents)
if (document) document.points.carriage = carriage(document.points)

// row is the jet's entry in engine.ts AIRCRAFT_MODELS, or null in a clone
// without its model.
export const row =
  document && built['f22.glb']
    ? {
        ...(built['f22-cockpit-new.glb'] && { cockpit: () => import('./raptor-station').then((m) => m.cockpit) }), // loaded for the pilot's own jet alone (station.ts)
        far: built['f22-far.glb'],
        stages: document.stages,
        length: 18.92,
        exterior: { url: built['f22.glb'], points: document },
        lining: 'lining', // its canopy's inside, seen from the seat beside its cockpit's walls
        nose: CONTACTS.nose.attach[0],
        stance: 1.83, // where the core stands it with full internal fuel
        flames: true,
        contacts: CONTACTS,
        value,
        vector,
        // two lamps on each wingtip and one between the tails, by the pilot's lights' order (engine.ts exterior_lights)
        lights: {
          position: ['position_wing_left_high', 'position_wing_right_high', 'position_tail', 'position_wing_left_low', 'position_wing_right_low'],
          strobe: ['strobe_upper', 'strobe_lower'],
          landing: 'landing_left',
        },
        wing: { weight: 24500 * 9.81, area: 78.04 }, // N at mid fuel, and 840 ft²
      }
    : null
