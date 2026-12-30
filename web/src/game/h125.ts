// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The Airbus H125 (claude/plans/air-h125.md): its models, and how its rotors,
// skids and lamps move with the flight.
import { Group, type Object3D } from 'three'

import { STATE } from './flight'
import { advance, CRUISE, FEET, MAIN, type Moving, value, within } from './h125-rotors'
import type { Cabin, Rotorcraft } from './rotorcraft'
import { turning, type Turning } from './rotorcraft-disc'
import type { Disc } from './rotorcraft-wash'

// built is each model tools/h125 has built, by its file's name, to its url: the
// helicopter, the cockpit its pilot sees and its distant stages.
const files = import.meta.glob<string>('../assets/h125{,-cockpit,-far}.glb', { query: '?url', import: 'default', eager: true })
export const built: Record<string, string> = Object.fromEntries(Object.entries(files).map(([path, url]) => [path.slice(path.lastIndexOf('/') + 1), url]))

// shown is a build as the model viewer shows it: standing with its rotors
// stopped, so its blades and not the discs they turn into, and without the sling
// hook unless it is asked for, as it is optional; its distant stages side by side.
export function shown(scene: Object3D, sling = false): Object3D {
  const model = scene.clone(true)
  const hide = (root: Object3D, ...names: string[]) => {
    for (const name of names) {
      const part = root.getObjectByName(name)
      if (part) part.visible = false
    }
  }
  hide(model, 'rotor_main_disc', 'rotor_tail_disc', 'disc', ...(sling ? [] : ['sling']))
  if (!model.getObjectByName('blades')) return model
  const last = model.clone(true) // its distant stages stand in one place: the last goes beside the nearer, to port
  hide(model, 'far')
  hide(last, 'airframe', 'sling')
  last.position.z -= 14
  const both = new Group()
  both.add(model, last)
  return both
}

// sound is what is heard of it (rotorcraft.ts). The blades slap as they meet
// their own wakes: sinking gently under power, neither slow nor fast. footing is how what
// it stands on moves, m/s, a ship's deck as she steams: without it its skids are not heard
// to slide. cabin is what its own pilot hears beside.
const slapping = (speed: number, sink: number, torque: number) =>
  within((speed - 12) / 10, 0, 1) * within((50 - speed) / 12, 0, 1) * within((sink - 0.5) / 1.5, 0, 1) * within((9 - sink) / 3, 0, 1) * within(torque / 0.25, 0, 1)
export function sound(words: ArrayLike<number> | null | undefined, footing?: (() => { x: number; z: number }) | null, cabin?: Cabin | null): Rotorcraft {
  if (!words) return { rotor: 1, gas: 0.93, torque: CRUISE.torque, slap: 0, speed: 0, sink: 0, shake: 0, fire: 0.75 }
  const speed = 340 * (words[STATE.mach] || 0), sink = -words[STATE.velocity + 1], stands = words[STATE.wow] > 0.5, under = stands && footing ? footing() : null
  return {
    speed, sink, cabin, shake: Math.max(words[STATE.buffet], words[STATE.tremor] || 0), fire: within((words[STATE.engine + 6] - 450) / 500, 0, 1), // K
    slide: stands ? (under ? Math.hypot(words[STATE.velocity] - under.x, words[STATE.velocity + 2] - under.z) : 0) : null,
    rotor: words[STATE.engine + 2], gas: words[STATE.engine], torque: words[STATE.engine + 7],
    slap: slapping(speed, sink, words[STATE.engine + 7]),
  }
}

// told is the same of one that flies a round and not a flight core (sortie.ts), by its
// speed, how fast it sinks, its torque and whether it stands: its turbine turns as fast
// as the core's does standing with its rotors at their speed, and as it does at a cruise.
export function told(speed: number, sink: number, torque: number, stands: boolean): Rotorcraft {
  return { rotor: 1, gas: 0.7644 + 0.347 * (torque - 0.193), torque, slap: slapping(speed, sink, torque), speed, sink, shake: 0, fire: 0.75, slide: stands ? 0 : null }
}

// still is whether its rotors turn too slowly to be seen as discs (tools/h125
// layout.json, rotor): a flight nothing is known of has them turning.
export const still = (moving?: Moving | null): boolean => (moving?.drives['rotor.main.speed'] ?? MAIN.speed) < 32

// WASH is the main rotor as what lies under it feels it (rotorcraft-wash.ts), at 2,100 kg.
const WASH: Disc = { radius: MAIN.radius, above: 1.614, load: 2100 / (Math.PI * MAIN.radius ** 2) }

// ROTORS are how its blades stand and turn (tools/h125 rotor.py): the main rotor's first
// over the tail, about the mast, leant 1.7 degrees forward; the tail's top going aft.
export const ROTORS: Record<'main' | 'tail', Turning> = {
  main: { blades: MAIN.blades, axis: [-0.02967, -0.99956, 0], first: [-1, 0, 0] },
  tail: { blades: 2, axis: [0, 0, 1], first: [0.65354, 0.7569, 0] },
}

// EYE is the pilot's, m (tools/h125/cockpit fittings.json, eye).
const EYE = [1.62, 0.465, 0.355]

type Document = { points: Record<string, unknown>; joints: unknown; stages?: Record<string, number> }
const documents = Object.values(import.meta.glob<Document>('../assets/h125.json', { import: 'default', eager: true }))

// row is its entry in engine.ts AIRCRAFT_MODELS, null where its model or points
// file is not built.
export const row = (() => {
  const document = documents[0], url = built['h125.glb'], far = built['h125-far.glb']
  if (!document?.points || !url) return null
  const exhaust = (document.points.exhaust as { end: number[] }).end
  return {
    stages: document.stages,
    length: 10.93, // the fuselage's (Airbus's three-view)
    // It has no wheels, no arresting hook and no reheat, and draws no vapour. Its
    // exhaust stands for a jet's nozzles.
    exterior: { url, points: { ...document, points: { ...document.points, hook: undefined, hardpoints: {}, gear: {}, eye: EYE, nozzles: { left: { exit: exhaust }, right: { exit: exhaust } } } } },
    nose: 3.192, // the skin's foremost, m
    stance: -FEET[0][1],
    flames: true, // it has none: no burner's cones
    whole: true, // value is asked first
    lining: 'trim', // its cabin's walls, which its cockpit's model leaves to it
    centroid: true, // its red, white and blue lie side by side on one sheet, and run together when it is a few pixels long (model.ts)
    fixed: true, // its skids never retract
    value,
    advance: (moving: Moving | undefined, words: ArrayLike<number> | null | undefined, dt: number, _pulled?: number, _rounds?: unknown, clear?: readonly number[]) => advance(moving, words, dt, clear),
    feet: FEET, // the engine measures how high each is
    rotors: sound,
    told,
    wash: WASH,
    still,
    // its rotors' discs, each frame's from how they turn
    discs: (aircraft: Object3D) => {
      const main = turning(aircraft, 'rotor_main_disc', ROTORS.main), tail = turning(aircraft, 'rotor_tail_disc', ROTORS.tail)
      return (moving: Moving, dt: number) => {
        main?.turn(moving.main, moving.drives['rotor.main.speed'], dt)
        tail?.turn(moving.tail, moving.drives['rotor.tail.speed'], dt)
      }
    },
    far, // its distant stages (tools/h125 far.py)
    cockpit: () => import('./h125-station').then((m) => m.fitted(built['h125-cockpit.glb'])), // loaded for the pilot's own alone (station.ts)
    // by the pilot's lights' order (engine.ts exterior_lights)
    lights: { position: ['position_left', 'position_right', 'position_tail'], strobe: ['strobe'], landing: ['landing'] },
  }
})()

// rows is its entry by its name in the catalogue, where it is built.
export const rows: Record<string, NonNullable<typeof row>> = row ? { h125: row } : {}
