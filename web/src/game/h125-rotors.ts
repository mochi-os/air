// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// How the H125's rotors, skids and slip string move with its flight, for the game
// (h125.ts) and the model viewer (motion/h125.ts).
import { STATE } from './flight'
import { roll } from './joints'

// The rotors, the flight core's own figures (world/games/air/aircraft/h125
// h125.go): lengths in m, speeds in rad/s, angles in rad. twist is the blade's
// from its shaft to its tip; still is the pitch each rotor's blades were drawn
// at, told where the core tells pitch, at 0.7 of the radius (tools/h125
// layout.json, twist).
const RADIAN = 180 / Math.PI
export const MAIN = {
  blades: 3, radius: 5.345, chord: 0.35, twist: -8.7 / RADIAN, speed: (386 * Math.PI) / 30, loss: 0.97, induced: 1.1, slope: 5.9, zero: 1.4 / RADIAN,
  hinge: 0.205, spring: 12200, weight: 98.8, beat: 349, still: 1.59 / RADIAN,
}
export const TAIL = { speed: (2022 * Math.PI) / 30, still: 4.84 / RADIAN }

// Where the pitch rods stand on the plate: how far from the mast, m, and round
// from their blade the way it turns, rad; how far each lifts for a radian of its
// blade's pitch; and the scissors' place on the plate, the same (layout.json rotor).
export const ROD = { radius: Math.hypot(0.214, 0.096), ahead: Math.atan2(0.096, 0.214), arm: 0.115 }
export const SCISSORS = { radius: 0.176, ahead: Math.PI / 3 }

export const PRESSED = 0.046 // m, how far its weight presses the skids up from where they hang in flight (h125.go)
// FEET is where each skid stands on the ground under it, at its middle, the port one
// first, m from the datum, forward, up and to starboard (h125.go).
export const FEET = [[0.0625, -1.465, -1.079], [0.0625, -1.465, 1.079]] as const
const SPLAY = Math.hypot(1, 0.35) // how far a skid slides for each metre it rises, out as well as up (tools/h125 build.py, skid_left)
const TRAVEL = 0.28 // m, the furthest up it is drawn

export const within = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high)

// Feather is how the main blades stand as the servos have them, and Tilt how
// they have flapped: all round, and by the cosine and the sine of a blade's place
// from the tail, the way it turns (rotor.go Feather, Tilt).
export interface Feather { collective: number; aft: number; side: number }
export interface Tilt { cone: number; aft: number; side: number }

// flap is where the main blades settle in the air they meet: rotor.go's flap,
// line for line, but for the blades' weight, which the model's sag draws. speed
// is the rotor's, rad/s; through the hub's motion through the air in the rotor's
// own axes, m/s, forward, up the mast and to starboard; inflow the air it draws,
// m/s, and that air's lean aft and to the side; turning the body's, rad/s, in the
// same axes; density in kg/m³ and sound in m/s the air's.
const STATIONS = 12
export function flap(set: Feather, inflow: { mean: number; aft: number; side: number }, speed: number, through: readonly number[], turning: readonly number[], density: number, sound: number): Tilt {
  const q = MAIN
  if (speed < 0.02 * q.speed) return { cone: 0, aft: 0, side: 0 }
  const tip = speed * q.radius, forward = through[0] / tip, starboard = through[2] / tip
  const edge = Math.min(Math.hypot(through[0], through[2]) / tip, 0.4)
  const drawn = (q.induced * (1 + 30 * edge ** 3) * inflow.mean + through[1]) / tip
  const bent = inflow.aft / tip, leant = inflow.side / tip, rolling = turning[0] / speed, pitching = turning[2] / speed
  const mach = Math.min((0.75 * tip) / sound, 0.8)
  const lock = ((density * q.slope) / Math.sqrt(1 - mach * mach) * q.chord * q.radius ** 4 / q.beat) * q.loss ** 3
  const lead = -0.7 * q.twist + q.zero
  // the lift's moments about the hinge for no flap, and for each part of it
  const held = [[0, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, 0]]
  for (let i = 0; i < STATIONS; i++) {
    const at = (2 * Math.PI * (i + 0.5)) / STATIONS, s = Math.sin(at), k = Math.cos(at)
    const m = forward * s - starboard * k, n = forward * k + starboard * s
    const root = set.collective + lead + set.aft * k + set.side * s
    const third = 1 / 3 + m / 2, quarter = 0.25 + m / 3, square = 0.25 + (2 * m) / 3 + (m * m) / 2
    const parts = [
      root * square + q.twist * (0.2 + m / 2 + (m * m) / 3) - drawn * third - (bent * k + leant * s + rolling * s - pitching * k) * quarter,
      -n * third,
      -n * k * third + s * quarter,
      -n * s * third - k * quarter,
    ]
    parts.forEach((x, t) => {
      held[t][0] += x
      held[t][1] += 2 * x * k
      held[t][2] += 2 * x * s
    })
  }
  const g = lock / 2 / STATIONS, stiff = (q.hinge * q.weight + q.spring / (speed * speed)) / q.beat
  const load = [-g * held[0][0], -(g * held[0][1] - 2 * rolling), -(g * held[0][2] - 2 * pitching)]
  const rows = [0, 1, 2].map((r) => [1, 2, 3].map((t) => g * held[t][r] - (t - 1 === r ? stiff + (r === 0 ? 1 : 0) : 0)))
  const [a, b, c] = rows, minor = (p: number[], r: number[], i: number, j: number) => p[i] * r[j] - p[j] * r[i]
  const whole = a[0] * minor(b, c, 1, 2) - a[1] * minor(b, c, 0, 2) + a[2] * minor(b, c, 0, 1)
  const solved = [0, 1, 2].map((column) => {
    const [x, y, z] = rows.map((row, r) => row.map((v, i) => (i === column ? load[r] : v)))
    return (x[0] * minor(y, z, 1, 2) - x[1] * minor(y, z, 0, 2) + x[2] * minor(y, z, 0, 1)) / whole
  })
  // its lift is taken about the shaft; about the hinge, and with all that is lost at the tip, it cones this much less
  const less = (1 - (4 * q.hinge) / (3 * q.radius)) * q.loss
  return { cone: within(solved[0] * less, -0.15, 0.3), aft: within(solved[1], -0.25, 0.25), side: within(solved[2], -0.25, 0.25) }
}

// Moving is what its own parts are drawn by from frame to frame: the rotors'
// angles, rad, and every drive's setting as it stands.
export interface Moving { main: number; tail: number; drives: Record<string, number> }

// One flown elsewhere sends none of the core's state, and is drawn as in a
// cruise: these are the core's own words in one at 120 knots.
export const CRUISE = { rotor: 1, torque: 0.67, set: { collective: 0.154, aft: 0.028, side: -0.157 }, tail: 0.068, tilt: { cone: 0.039, aft: 0.066, side: -0.006 } }
const LAG = 0.04 // rad, how far the blades trail at full torque and speed: guessed, and only seen while they turn slowly
const REST = ['door.front.left', 'door.front.right', 'door.rear.left', 'door.rear.right', 'door.hold.left', 'door.hold.right', 'door.hold.rear', 'window.front.left', 'window.front.right', 'hook.open', 'hook.fore', 'hook.side', 'mirror.pan', 'mirror.tilt', 'rotor.tail.seesaw']

// air is the standard atmosphere's density and speed of sound at a height, m.
function air(height: number): { density: number; sound: number } {
  const share = 1 - 2.25577e-5 * within(height, 0, 11000)
  return { density: 1.225 * share ** 4.2559, sound: 340.3 * Math.sqrt(share) }
}

// advance moves them on by dt, s, from the flight core's state, or as in a cruise
// without one. clear is how high each of FEET is over what lies under it, m.
export function advance(moving: Moving | undefined, words: ArrayLike<number> | null | undefined, dt: number, clear: readonly number[] = [Infinity, Infinity]): Moving {
  const m = moving ?? { main: 0, tail: 0, drives: Object.fromEntries(REST.map((name) => [name, 0])) }, d = m.drives
  let { rotor, torque, set, tail, tilt } = CRUISE as { rotor: number; torque: number; set: Feather; tail: number; tilt: Tilt }
  let slip = 0
  if (words) {
    const w = words[STATE.attitude], x = words[STATE.attitude + 1], y = words[STATE.attitude + 2], z = words[STATE.attitude + 3]
    const v = [words[STATE.velocity], words[STATE.velocity + 1], words[STATE.velocity + 2]]
    const body = [ // its velocity in its own axes
      v[0] * (1 - 2 * (y * y + z * z)) + v[1] * 2 * (x * y + w * z) + v[2] * 2 * (x * z - w * y),
      v[0] * 2 * (x * y - w * z) + v[1] * (1 - 2 * (x * x + z * z)) + v[2] * 2 * (y * z + w * x),
      v[0] * 2 * (x * z + w * y) + v[1] * 2 * (y * z - w * x) + v[2] * (1 - 2 * (x * x + y * y)),
    ]
    const { density, sound } = air(words[STATE.position + 1])
    rotor = words[STATE.engine + 2]
    torque = words[STATE.engine + 7]
    set = { collective: words[STATE.trailing], aft: words[STATE.slat], side: words[STATE.flap] }
    tail = words[STATE.trailing + 1]
    // the mast leans 1.7 degrees forward: a turn small enough to take as a slope
    const lean = 0.02967, spun = [words[STATE.omega], words[STATE.omega + 1], words[STATE.omega + 2]]
    const mast = (p: number[]) => [p[0] - lean * p[1], p[1] + lean * p[0], p[2]]
    tilt = flap(set, { mean: words[STATE.engine + 3], aft: words[STATE.engine + 4], side: words[STATE.engine + 5] }, rotor * MAIN.speed, mast(body), mast(spun), density, sound)
    // the string on the windscreen points down the wind, once there is some
    const speed = Math.hypot(...body)
    slip = body[0] > 1 ? -Math.atan2(body[2], body[0]) * within((speed - 5) / 10, 0, 1) : 0
  }
  m.main = roll(m.main + rotor * MAIN.speed * dt)
  m.tail = roll(m.tail + rotor * TAIL.speed * dt)
  d['rotor.main'] = m.main
  d['rotor.main.speed'] = rotor * MAIN.speed
  d['rotor.tail'] = m.tail
  d['rotor.tail.speed'] = rotor * TAIL.speed
  d['rotor.tail.pitch'] = tail - TAIL.still
  const lag = (-LAG * within(torque, 0, 1.2)) / (0.4 + 0.6 * rotor * rotor), collective = set.collective - MAIN.still
  for (let n = 1; n <= MAIN.blades; n++) {
    const at = m.main + (2 * Math.PI * (n - 1)) / MAIN.blades, k = Math.cos(at), s = Math.sin(at)
    d[`rotor.pitch.${n}`] = collective + set.aft * k + set.side * s
    d[`rotor.flap.${n}`] = tilt.cone + tilt.aft * k + tilt.side * s
    d[`rotor.lag.${n}`] = lag
  }
  // the plate under them: at each rod's foot as high as its blade's pitch asks
  const lift = ROD.arm / ROD.radius, c = Math.cos(ROD.ahead), t = Math.sin(ROD.ahead)
  const fore = lift * (set.aft * c - set.side * t), port = lift * (set.aft * t + set.side * c)
  d['rotor.collective'] = collective
  d['rotor.cyclic.fore'] = fore
  d['rotor.cyclic.side'] = port
  d['rotor.scissors'] = ROD.arm * collective + SCISSORS.radius * (fore * Math.cos(m.main + SCISSORS.ahead) + port * Math.sin(m.main + SCISSORS.ahead))
  d['rotor.cone'] = tilt.cone
  d['rotor.tilt.fore'] = tilt.aft
  d['rotor.tilt.side'] = tilt.side
  // each skid hangs in flight, and gives to the ground under it
  for (const [i, side] of ['left', 'right'].entries()) d[`skid.${side}`] = within(-clear[i], -PRESSED, TRAVEL) * SPLAY
  d.slip = within(slip, -1.2, 1.2)
  return m
}

// value is each of its drives' setting, asked before the F/A-18C's own reading of
// a name: undefined for one that is not the H125's.
export const value = (drive: string, jet: { moving?: Moving | null }): number | undefined => jet.moving?.drives[drive]
