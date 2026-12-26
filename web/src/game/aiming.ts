// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// Air-to-ground aiming (#21, the DCS F/A-18C guide's CCIP, AUTO and MAN
// bombing): what the HUD's cues say, from the fall the flight core predicts
// for a bomb released now (flight.ts flight_bomb_predict), which is the fall
// the release then flies. Pure: the engine asks the core for the fall and
// draws the HUD from these.

import { type Program } from './delivery'
import { GRAVITY, LIFE, launch, travel } from './pipper'

export interface Point {
  x: number
  y: number
  z: number
}

// DEPRESSION: the AUTO reticle sits on the velocity vector or this far below
// the horizon, whichever is lower, as a CCIP designation's TD starts (the
// guide: "on the Velocity Vector or at 7.5°, whichever pitch angle is
// greater"), radians.
export const DEPRESSION = (7.5 * Math.PI) / 180

// LATE: how long after its release point AUTO still lets the train go, s. A
// press held from before the point releases on it; one made later than this
// releases nothing, its bombs bound to fall long.
export const LATE = 0.1

// ANTICIPATION: how long before the release the release cue appears on the
// ASL, s, coming down it a degree a second to meet the velocity vector at the
// release. The guide gives five seconds for high-drag bombs and nothing for
// low-drag; ours.
export const ANTICIPATION = 10

// PULLUP: how far the pull-up cue stands below the velocity vector for the
// jet's clearance of its bomb's fragments, m of clearance a degree, and the
// most it stands off either way, degrees. The guide gives no scale; ours.
export const PULLUP = { rate: 30, most: 8 }

// SLEW: how fast the TDC moves the HUD's target designator at full
// deflection, degrees a second. No source gives it; ours.
export const SLEW = 4

const FEET = 0.3048

// SLANT: the A/G gun's slant ranges, m: the most its CCIP reticle's range bar
// reads (the guide: 0 to 23,000 ft), where the cage fixes the reticle
// (5,000 ft), and where HOT GUN's cross stands (2,000 ft).
export const SLANT = { most: 23000 * FEET, caged: 5000 * FEET, hot: 2000 * FEET }

// ROCKET is the furthest a rocket is worth firing at a point, m of slant range,
// which IN RNG and SHOOT show: the 2.75 in rocket's maximum range as the Navy's
// makers of it give it (Hawley, Naval Surface Warfare Center, 2003), some 6 km. It
// flies on past that, too scattered to aim.
export const ROCKET = 6000

// strike is a rocket's answer as a Shot, from where the core has the one fired now
// come down, time seconds on, or stand at the slant its aiming looks out to: slant's
// when the cage fixes it, SLANT.most otherwise, where no ground met is beyond.
export function strike(position: Point, impact: Point, time: number, slant?: number): Shot {
  const range = Math.hypot(impact.x - position.x, impact.y - position.y, impact.z - position.z)
  const beyond = slant == null && range >= SLANT.most - 1
  return { point: impact, time, slant: range, range: range <= ROCKET, beyond }
}

// mode is the delivery the HUD works for a program: its own, except that a
// target designated off the CCIP cross enters AUTO on that point (the guide's
// CCIP target designation). sensor is what designated the target, if one is.
export function mode(program: Program, sensor: string | undefined): string {
  return program.mode === 'ccip' && sensor === 'ccip' ? 'auto' : program.mode
}

// lead is how far short of the target AUTO lets the first bomb fall, m: half
// the train's length, so its impacts straddle the target.
export function lead(program: Program): number {
  const releases = Math.ceil(program.quantity / Math.max(1, program.multiple))
  return ((releases - 1) / 2) * program.interval * FEET
}

// A Solution is AUTO's answer for a target: the time to the release point, s
// (negative past it); the turn of the flight path that brings the impact's
// bearing onto the target's (steer) and the target's bearing off the flight
// path (command), radians, both turning as atan2(x, z) does; and the target's
// range over the ground, m.
export interface Solution {
  go: number
  steer: number
  command: number
  range: number
}

// wrap is an angle within ±π.
export function wrap(a: number): number {
  return Math.atan2(Math.sin(a), Math.cos(a))
}

// solve is AUTO's solution: the jet at position flying velocity, the bomb
// released now meeting the ground at impact, the target designated at target.
// The release point is where the impact, carried along the ground track as the
// jet flies on, falls lead short of the target; null for a jet with no ground
// speed to fly it.
export function solve(program: Program, position: Point, velocity: Point, impact: Point, target: Point): Solution | null {
  const speed = Math.hypot(velocity.x, velocity.z)
  if (speed < 1) return null
  const ux = velocity.x / speed
  const uz = velocity.z / speed
  const along = (target.x - impact.x) * ux + (target.z - impact.z) * uz - lead(program)
  const heading = Math.atan2(velocity.x, velocity.z)
  const toward = Math.atan2(target.x - position.x, target.z - position.z)
  const falls = Math.atan2(impact.x - position.x, impact.z - position.z)
  return {
    go: along / speed,
    steer: wrap(toward - falls),
    command: wrap(toward - heading),
    range: Math.hypot(target.x - position.x, target.z - position.z),
  }
}

// steered reports whether AUTO steers to a target: within 90° of the flight
// path, past which the ASL and the TD go (the guide).
export function steered(solution: Solution): boolean {
  return Math.abs(solution.command) <= Math.PI / 2
}

// due is the clock's time AUTO lets the train go, from a solution worked out
// at the clock's time then; null with none to steer.
export function due(solution: Solution | null, worked: number): number | null {
  return solution && steered(solution) ? worked + solution.go : null
}

// cue is how far above the velocity vector the release cue rides the ASL,
// degrees, or null while the release is further off than ANTICIPATION.
export function cue(solution: Solution): number | null {
  return solution.go >= 0 && solution.go <= ANTICIPATION ? solution.go : null
}

// pullup is where the pull-up cue stands off the velocity vector for a release
// now, degrees below it (negative above it), and whether the breakaway X
// flashes: the jet recovering from the release clears its bomb's fragments by
// clear metres (Escape), and low says the recovery meets the ground first.
// Clearance gone, or the ground met, puts the velocity vector below the cue,
// where the X flashes (the guide).
export function pullup(clear: number, low: boolean): { below: number; breakaway: boolean } {
  const most = PULLUP.most
  let below = Math.max(-most, Math.min(most, clear / PULLUP.rate))
  if (low) below = Math.min(below, -1)
  return { below, breakaway: below < 0 }
}

// dud reports whether the DUD cue shows: the fuze not armed when the bomb
// meets the ground, too short a fall for it or none set, or a program that
// cannot release.
export function dud(armed: boolean, valid: boolean): boolean {
  return !armed || !valid
}

// reticle is the AUTO reticle's pitch off the horizon for a flight path's,
// radians: on the velocity vector, or DEPRESSION below the horizon when that
// is lower.
export function reticle(path: number): number {
  return Math.min(path, -DEPRESSION)
}

// remaining is the countdown the HUD writes after a release, whole seconds to
// the last bomb's impact, or null once it has met the ground.
export function remaining(impact: number, now: number): number | null {
  const left = impact - now
  return left > 0 ? Math.ceil(left) : null
}

// A Shot is the A/G gun's answer: where a round fired now is when it meets the
// ground, or stands at the slant asked for; its time of flight, s; its slant
// range from the muzzle, m; whether it gets there inside its life, which is the
// IN RNG cue (the guide: within the gun's maximum slant range of the aim point);
// and whether it met no ground within SLANT.most and stands there instead.
export interface Shot {
  point: Point
  time: number
  slant: number
  range: boolean
  beyond: boolean
}

// round is where a round fired now is after t seconds, as pipper.ts flies it
// (battle.Fly): along its launch, the barrel's velocity on the jet's, slowed by
// its drag at the muzzle's altitude, falling under gravity.
export function round(muzzle: Point, bore: Point, own: Point, t: number, altitude: number): Point {
  const u = launch(bore, own)
  const v0 = Math.hypot(u.x, u.y, u.z) || 1
  const along = travel(v0, t, altitude) / v0
  return { x: muzzle.x + u.x * along, y: muzzle.y + u.y * along - 0.5 * GRAVITY * t * t, z: muzzle.z + u.z * along }
}

// shot is the gun's solution: the muzzle above the ground the aiming takes,
// height metres (altitude, the muzzle's own, sets the drag), the round meeting
// it, or with slant given, standing at that slant range (the cage's, HOT
// GUN's). Each is found by halving the time down to a millimetre or so.
export function shot(muzzle: Point, bore: Point, own: Point, height: number, altitude: number, slant?: number): Shot {
  const at = (t: number) => round(muzzle, bore, own, t, altitude)
  const far = (t: number) => {
    const p = at(t)
    return Math.hypot(p.x - muzzle.x, p.y - muzzle.y, p.z - muzzle.z)
  }
  const below = (t: number) => at(t).y - muzzle.y + height <= 0
  let high = 0.5
  while (far(high) < (slant ?? SLANT.most) && high < 120) high *= 2
  let low = 0
  const ground = slant == null && below(high)
  const reached = (t: number) => (ground ? below(t) : far(t) >= (slant ?? SLANT.most))
  for (let k = 0; k < 50; k++) {
    const middle = (low + high) / 2
    if (reached(middle)) high = middle
    else low = middle
  }
  const point = at(high)
  return { point, time: high, slant: far(high), range: high <= LIFE, beyond: slant == null && !ground }
}
