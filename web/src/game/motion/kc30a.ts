// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The KC-30A's motion in the model viewer (cycle.ts): its fans and the pods' turbines
// turning, its wings bending, its boom worked from stowed and back without end, one
// aileron up as the other goes down, and its gear and other surfaces as its points file
// times them. The drogues stay in their pods, where the model has them: only the engine
// draws a hose.
import { type Aircraft, aircraft, type Motion, type Mover, spin, stroke } from '../cycle'

const DEGREE = Math.PI / 180
// A second. Airbus gives the boom's attitude 2 to 6 degrees (ICAS 2016-0586), and NATO's
// standard its tube at least 1.22 m out and 3.05 m in (ATP-3.3.4.5). The rest are guesses.
const RATE = { attitude: 5 * DEGREE, out: 1.22, in: 3.05, nozzle: 0.6, rudder: 1 }
const FLYING = 0.755 // rad from stowed: 30 degrees below level, where it waits for a receiver
const HIGH = 0.582 // rad: 20 degrees below level, as high as it flies a receiver
const MIDDLE = 3.83 // m run out: the middle of its travel in contact
// What the ruddervators hold with the boom flying (photos), and move by to turn it, a guess
const TRIM = -0.42, TURN = 0.2
const AILERON = 25 * DEGREE // each way, down positive

interface Boom {
  pitch: number
  roll: number
  extend: number
  up: number // the nozzle's own turns, down positive
  across: number
}
const STOWED: Boom = { pitch: 0, roll: 0, extend: 0, up: 0, across: 0 }

// Where the boom goes, one leg after another: what each does not name stays as it is.
// Only a lowered boom rolls or runs out, since stowed it lies against the tail.
const LEGS: (Partial<Boom> & { hold?: number })[] = [
  { hold: 2 },
  { pitch: FLYING },
  { extend: 6.4 },
  { extend: MIDDLE },
  { roll: 0.3 },
  { roll: -0.3 },
  { roll: 0 },
  { pitch: 0.96 },
  { pitch: HIGH },
  { pitch: FLYING },
  { up: 0.3 },
  { across: 0.3 },
  { up: -0.3 },
  { across: -0.3 },
  { up: 0, across: 0 },
  { extend: 0 },
  { pitch: 0 },
]

const toward = (from: number, to: number, most: number) => from + Math.max(-most, Math.min(most, to - from))

function boom(): Record<string, Mover> {
  const now = { ...STOWED }
  const rudder = { left: 0, right: 0 }
  let leg = 0
  let held = 0
  const advance = (dt: number) => {
    const before = { ...now }
    const { hold = 0, ...to } = LEGS[leg]
    for (const [name, end] of Object.entries(to) as [keyof Boom, number][]) {
      const rate = name === 'extend' ? (end > now.extend ? RATE.out : RATE.in) : name === 'pitch' || name === 'roll' ? RATE.attitude : RATE.nozzle
      now[name] = toward(now[name], end, rate * dt)
    }
    held += dt
    // both trailing edges up take it down; the port one down and the starboard one up roll it to starboard
    const down = TRIM * Math.min(1, now.pitch / FLYING) - (TURN * (now.pitch - before.pitch)) / (RATE.attitude * dt)
    const aside = (TURN * (now.roll - before.roll)) / (RATE.attitude * dt)
    rudder.left = toward(rudder.left, down + aside, RATE.rudder * dt)
    rudder.right = toward(rudder.right, down - aside, RATE.rudder * dt)
    if (held >= hold && (Object.keys(to) as (keyof Boom)[]).every((name) => now[name] === to[name])) {
      leg = (leg + 1) % LEGS.length
      held = 0
    }
  }
  const read = (value: () => number, step: Mover['step'] = () => {}): Mover => ({
    get value() {
      return value()
    },
    step,
  })
  return {
    // the first moves them all, in steps short enough for the ruddervators to follow
    'boom.pitch': read(
      () => now.pitch,
      (seconds) => {
        const steps = Math.max(1, Math.ceil(seconds * 120))
        for (let i = 0; i < steps && seconds > 0; i++) advance(seconds / steps)
      }
    ),
    'boom.roll': read(() => now.roll),
    'boom.extend': read(() => now.extend),
    'boom.nozzle.pitch': read(() => now.up),
    'boom.nozzle.yaw': read(() => now.across),
    'boom.rudder.left': read(() => rudder.left),
    'boom.rudder.right': read(() => rudder.right),
  }
}

export function motion(points: Aircraft): Motion {
  const stowed: Mover = { value: 1, step: () => {} }
  const aileron = stroke(-AILERON, AILERON, (2 * AILERON) / (points.motion?.seconds?.['aileron.left'] ?? 1.5))
  // by the tailplane's own travel: the skin round it, which reads the same drive, follows only part of it
  const keys = points.joints.tailplane?.keys ?? [[-0.2], [0.035]]
  const [low, high] = [keys[0][0], keys[keys.length - 1][0]]
  return aircraft(points, {
    ...boom(),
    'aileron.left': aileron,
    'aileron.right': {
      get value() {
        return -aileron.value
      },
      step() {}, // the left one's step moves both
    },
    trim: stroke(low, high, (high - low) / (points.motion?.seconds?.trim ?? 15)),
    'stowed.left': stowed,
    'stowed.right': stowed,
    fan: spin(2), // rad a second, slow enough to see the blades
    turbine: spin(3),
    load: stroke(-1, 2.5, 0.5), // g, and a second: an airliner's wing bends slowly
  })
}
