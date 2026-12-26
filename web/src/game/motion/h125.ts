// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The H125's motion in the model viewer (cycle.ts). Its rotors run a flight without
// end: from rest they turn slowly, so that the hub, the rods and the plates under it
// show as the pilot's levers are worked; run up until the blades are lost in their
// discs, the levers worked again; and run down to a stop. Every part of them is worked
// out by the game's own code (h125-rotors.ts) from one state, so the parts agree. The
// doors, windows, mirror and hook go through their travel as any aircraft's do.
import { type Aircraft, aircraft, type Motion, type Mover, stroke } from '../cycle'
import { SIZE, STATE } from '../flight'
import { advance, MAIN, type Moving, PRESSED, TAIL, within } from '../h125-rotors'

const DEGREE = Math.PI / 180
const SLOW = 0.06 // of the full speed: a turn of the main rotor in 2.6 s
// When, in s, the rotors start, the levers are worked, the rotors run up, the levers
// are worked again, and the rotors run down and stand: estimates, long enough to see each.
const START = [1, 4], SLOWLY = [5, 25], UP = [26, 36], FAST = [37, 47], DOWN = [48, 60]
export const CYCLE = 64
// How far each lever takes the blades: half and more of its whole travel (world
// games/air/aircraft/h125 h125.go, Controls).
const COLLECTIVE = 11 * DEGREE, CYCLIC = 6 * DEGREE, PEDAL = 11 * DEGREE

// ease goes from 0 to 1 between two moments, starting and ending gently.
const ease = (time: number, [from, to]: number[]) => {
  const x = within((time - from) / (to - from), 0, 1)
  return x * x * (3 - 2 * x)
}

// flying is the state the flight core would have at a moment of the cycle: the words
// h125-rotors.ts reads, and how high the skids are.
export function flying(time: number): { words: Float64Array; clear: number } {
  const words = new Float64Array(SIZE + 8)
  const rotor = SLOW * ease(time, START) + (1 - SLOW) * ease(time, UP) - ease(time, DOWN)
  const worked = [SLOWLY, FAST].find(([from, to]) => time > from && time < to)
  const t = worked ? (time - worked[0]) / (worked[1] - worked[0]) : 0
  // the collective up and down, the stick once round, the pedals each way
  const part = (from: number, to: number) => within((t - from) / (to - from), 0, 1)
  const pull = Math.sin(Math.PI * part(0, 0.4)) ** 2, round = 2 * Math.PI * part(0.35, 0.8), out = ease(t, [0.35, 0.45]) - ease(t, [0.7, 0.8])
  const blades = COLLECTIVE * pull
  words[STATE.attitude] = 1
  words[STATE.position + 1] = 10
  words[STATE.engine + 2] = rotor
  words[STATE.engine + 3] = rotor * (2 + 60 * blades) // m/s, the air a hover draws
  words[STATE.engine + 7] = rotor * (0.2 + 2.6 * blades)
  words[STATE.trailing] = MAIN.still + blades
  words[STATE.slat] = CYCLIC * out * Math.cos(round)
  words[STATE.flap] = CYCLIC * out * Math.sin(round)
  words[STATE.trailing + 1] = TAIL.still + PEDAL * Math.sin(2 * Math.PI * part(0.6, 1))
  return { words, clear: PRESSED * (ease(time, UP) - ease(time, DOWN)) }
}

export function motion(points: Aircraft): Motion {
  let time = 0
  let moving: Moving = advance(undefined, flying(0).words, 0, [0, 0])
  // the first of them to be stepped moves them all
  const step = (seconds: number) => {
    time = (time + seconds) % CYCLE
    const { words, clear } = flying(time)
    moving = advance(moving, words, seconds, [clear, clear])
  }
  const own: Record<string, Mover> = {
    slip: stroke(-0.6, 0.6, 0.6), // rad, and a second: a guess at a gusty day's
    'rotor.tail.seesaw': { value: 0, step: () => {} }, // it rocks only as it turns too fast to be seen
  }
  Object.keys(moving.drives)
    .filter((drive) => /^(rotor|skid)\./.test(drive))
    .forEach((drive, i) => {
      own[drive] = {
        get value() {
          return moving.drives[drive]
        },
        step: i ? () => {} : step,
      }
    })
  return aircraft(points, own)
}
