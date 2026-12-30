// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The F-35A, F-35C and F-35B (claude/plans/air-f35.md) while they are made: what
// tools/f35 has built, kept out of git beside the game's models, so a clone
// without a build lists none.
import type { Object3D } from 'three'

import { built as rounds, type Carriage, type Hardpoint, type Kind } from './hang'
import { stowed, value as lift, type Lifted, type Stages } from './lift'
import type { Jet } from './raptor'
import { copy } from './skins'
import { PODS } from './stores'

const files = import.meta.glob<string>(['../assets/f35[abc]-new.glb', '../assets/f35[abc]-far-new.glb', '../assets/f35-cockpit-new.glb'], {
  query: '?url',
  import: 'default',
  eager: true,
})

// built is each model tools/f35 has built, by its file's name, to its url.
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// clean is the jet as it flies with nothing hung outside: its outer pylons and
// its gun's pod stand hidden until a load shows them, and so do the radar
// reflectors, which it wears only where it need not hide.
export function clean(scene: Object3D): Object3D {
  const jet = copy(scene)
  jet.traverse((node) => {
    if (/^(pylon_(left|right)|pod|reflectors)$/.test(node.name)) node.visible = false
  })
  return jet
}

// The rudders' throw: the flight core's own (world/games/air/aircraft/f35
// f35.go, Throw).
const RUDDER = (30 * Math.PI) / 180

// HELD stands for a B whose stages are not told: shut.
const HELD: Stages = { doors: 3, clutch: 9, nozzle: 2.5 }

const within = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high)

// value is a drive's setting that the F/A-18C has no such joint for, and
// undefined for any other.
export function value(drive: string, jet: Jet & { lifted?: Lifted | null; stages?: Stages | null }): number | undefined {
  const [first, which] = drive.split('.')
  switch (first) {
    case 'rudder':
      return which ? within((jet.surfaces?.rudder ?? 0) + (which === 'left' ? -jet.toe : jet.toe), -RUDDER, RUDDER) : undefined
    case 'bay':
      return within(jet.bays?.[which] ?? 0, 0, 1)
    case 'gun':
      return within(jet.gun ?? 0, 0, 1)
    case 'receptacle':
      return within(jet.receptacle ?? 0, 0, 1)
    case 'reflectors':
      return 0
    case 'lift': // the B's
      return lift(which, jet.lifted ?? stowed(), jet.stages ?? HELD)
    default:
      return undefined
  }
}

// Points is what is read here of a model's points file (tools/f35 build.py),
// metres in the jet's frame: x forward, y up, z to starboard.
export interface Points {
  hardpoints: Record<string, Hardpoint & { parts: string[] }>
  eye?: number[] // the pilot's design eye
  [name: string]: unknown
}

// CODES are the store codes the loadout uses for each missile a station seats.
const CODES: Partial<Record<Kind, string>> = { aim9x: '9x', aim120c: '120c' }

// carriage is what each entry of the jet's stations (world games/air/aircraft/f35
// stations.go) shows: a missile with the launcher it hangs from, on the outer
// pylons (1 and 11) an AIM-9X, or the AIM-9M where that model is not built, and
// those pylons alone once it has gone, and the pod the C's or the B's gun comes
// in on the middle line.
export function carriage(points: Points): Carriage['parts'] {
  const parts: Carriage['parts'] = {}
  for (const [number, point] of Object.entries(points.hardpoints)) {
    if (point.parts.includes('pod')) for (const pod of Object.keys(PODS)) parts[`${pod}${number}`] = { parts: point.parts }
    for (const [part, seat] of Object.entries(point.rounds)) {
      const code = CODES[seat.kind as Kind]
      if (!code) continue
      const kind = seat.kind === 'aim9x' && !rounds.aim9x ? 'aim9m' : (seat.kind as Kind)
      parts[`${code}${number}`] = { parts: point.parts, round: { part, kind } }
      if (code === '9x') parts[`rail${number}`] = { parts: point.parts }
    }
  }
  return parts
}

// Contact is where the physics presses a leg on the ground, its strut's travel
// and spring (the aircraft's Gear in the flight core), and the drawn tyre's
// radius. The tyres are drawn as they stand loaded, so none flattens further
// (limit 0).
type Contact = { attach: number[]; radius: number; travel: number; strut: number; tyre: number; limit: number }
type Contacts = Record<'nose' | 'left' | 'right', Contact>

export const CONTACTS: Record<string, Contacts> = {
  f35a: {
    nose: { attach: [4.86664, -2.128, 0], radius: 0.2921, travel: 0.45, strut: 6.4e5, tyre: 1.2e6, limit: 0 },
    left: { attach: [-0.9906, -2.115, -2.16408], radius: 0.4242, travel: 0.5, strut: 1.28e6, tyre: 1.8e6, limit: 0 },
    right: { attach: [-0.9906, -2.115, 2.16408], radius: 0.4242, travel: 0.5, strut: 1.28e6, tyre: 1.8e6, limit: 0 },
  },
  f35c: {
    nose: { attach: [4.87934, -2.1218, 0], radius: 0.2769, travel: 0.45, strut: 8e5, tyre: 1.5e6, limit: 0 },
    left: { attach: [-1.28778, -2.0656, -2.11582], radius: 0.442, travel: 0.5, strut: 1.45e6, tyre: 2e6, limit: 0 },
    right: { attach: [-1.28778, -2.0656, 2.11582], radius: 0.442, travel: 0.5, strut: 1.45e6, tyre: 2e6, limit: 0 },
  },
}
CONTACTS.f35b = CONTACTS.f35a // the A's own legs

type Document = { points: Points; joints: unknown; motion?: unknown; stages?: Record<string, number> }
const documents = Object.fromEntries(
  Object.entries(import.meta.glob<Document>(['../assets/f35a-new.json', '../assets/f35c-new.json', '../assets/f35b-new.json'], { import: 'default', eager: true })).map(
    ([path, document]) => [path.slice(path.lastIndexOf('/') + 1).replace('-new.json', ''), document]
  )
)

// SIZES are each one's length, m, the height its origin stands at with full
// internal fuel, and its weight at mid fuel, N, over its wing's area, m².
const SIZES: Record<string, { length: number; stance: number; weight: number; area: number }> = {
  f35a: { length: 15.67, stance: 2.04, weight: 17800 * 9.81, area: 42.74 },
  f35c: { length: 15.7, stance: 2, weight: 20260 * 9.81, area: 62.06 },
  f35b: { length: 15.6, stance: 2.04, weight: 18100 * 9.81, area: 42.74 },
}

function row(kind: string) {
  const document = documents[kind]
  const url = built[`${kind}-new.glb`]
  if (!document?.points.hardpoints || !url) return null
  document.points.carriage = carriage(document.points)
  const { length, stance, weight, area } = SIZES[kind]
  return {
    ...(built['f35-cockpit-new.glb'] && { cockpit: () => import('./lightning-station').then((m) => m.within(document.points.eye!)) }), // all three jets', loaded for the pilot's own alone (station.ts)
    far: built[`${kind}-far-new.glb`], // its distant stages, once built
    stages: document.stages,
    length,
    shine: { roughness: 0.51, metalness: 0 }, // its distant stages': the mean of its paint's own surface map
    exterior: { url, points: document },
    nose: CONTACTS[kind].nose.attach[0],
    stance,
    flames: true,
    flame: 1.56, // its one flame's width over an F/A-18C's: the root of their engines' thrusts in full reheat, 43,000 lbf to 17,700
    contacts: CONTACTS[kind],
    value,
    // by the pilot's lights' order (engine.ts exterior_lights)
    lights: {
      position: ['position_wing_left', 'position_wing_right', 'position_tail_left', 'position_tail_right'],
      strobe: ['strobe_upper', 'strobe_lower'],
      landing: 'landing',
    },
    wing: { weight, area },
  }
}

// rows are the jets' entries in engine.ts AIRCRAFT_MODELS, by their names in the
// catalogue: those whose model and points file are built.
export const rows: Record<string, NonNullable<ReturnType<typeof row>>> = Object.fromEntries(
  Object.keys(SIZES).flatMap((kind) => {
    const entry = row(kind)
    return entry ? [[kind, entry]] : []
  })
)
