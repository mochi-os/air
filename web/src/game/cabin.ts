// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What a light aircraft's cabin sounds of beside its engine (piston.ts): the air
// over it, the airframe shaking near the stall, its electric motors, and its own
// parachute going out. The tones and levels are ours, no recording being measured.
// Pure, so the shapes are tested where no AudioContext exists.

import { LOOP } from './piston'

// Heard is what a cockpit's own machinery is heard doing now.
export interface Heard {
  starter: boolean
  flaps: boolean // their motor
  fan: boolean // the avionics' cooling
  shaker: boolean // the stick's, near the stall
  buffet: number // how hard the airframe shakes, 0 to 1
}
export type Motor = 'starter' | 'flaps' | 'fan' | 'shaker'
export const MOTORS: Record<Motor, { shape: (d: Float32Array) => void; level: number; outside: number }> = {
  starter: { shape: starter_shape, level: 0.3, outside: 0.6 }, // outside: the share of it heard there
  flaps: { shape: flaps_shape, level: 0.1, outside: 0 },
  fan: { shape: fan_shape, level: 0.05, outside: 0 },
  shaker: { shape: shaker_shape, level: 0.3, outside: 0 },
}

const TURN = 2 * Math.PI
// hiss is a loop's noise, the same each time, of one sample and the next so that it closes on itself.
function hiss(n: number): number {
  let h = Math.imul(n + 7, 0x9e3779b1)
  h = Math.imul(h ^ (h >>> 15), 0x85ebca6b)
  h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35)
  return (((h ^ (h >>> 16)) >>> 0) / 4294967296) * 2 - 1
}

// Every pitch below goes a whole number of times into the loop, which so repeats
// without a click. Each shape is laid over LOOP seconds, whatever the rate.

// The starter labours over six compressions a second, its note and its force
// falling at each.
export function starter_shape(d: Float32Array): void {
  let low = 0
  for (let i = 0; i < d.length; i++) {
    const t = (i / d.length) * LOOP, load = Math.sin(TURN * 6 * t)
    const phase = TURN * 210 * t + 3.2 * Math.cos(TURN * 6 * t)
    low += (hiss(i) - low) * 0.2
    d[i] = (0.34 * Math.sin(phase) + 0.2 * Math.sin(2 * phase) + 0.13 * Math.sin(5 * phase) + 0.35 * low) * (0.68 - 0.3 * load)
  }
}
// The flaps' motor turns a screw through a gearbox: a whirr with the gears' rattle on it.
export function flaps_shape(d: Float32Array): void {
  for (let i = 0; i < d.length; i++) {
    const t = (i / d.length) * LOOP, phase = TURN * 385 * t + 0.6 * Math.sin(TURN * 3 * t)
    d[i] = (0.4 * Math.sin(phase) + 0.22 * Math.sin(2 * phase) + 0.12 * Math.sin(3 * phase) + 0.14 * hiss(i)) * (0.8 + 0.2 * Math.sin(TURN * 28 * t))
  }
}
// The fan is mostly the air it moves, with its blades' note faint in it.
export function fan_shape(d: Float32Array): void {
  let low = 0, floor = 0
  for (let lap = 0; lap < 2; lap++) // the first lap settles the filter, so the ends meet
    for (let i = 0; i < d.length; i++) {
      low += (hiss(i) - low) * 0.25
      floor += (low - floor) * 0.02
      d[i] = 1.1 * (low - floor) + 0.07 * Math.sin((TURN * 470 * LOOP * i) / d.length)
    }
}
// The shaker is a weight thrown round off its middle, knocking on the column.
export function shaker_shape(d: Float32Array): void {
  const every = d.length / (LOOP * 24)
  for (let i = 0; i < d.length; i++) {
    const t = ((i % every) / d.length) * LOOP
    d[i] = 0.7 * Math.exp(-t / 0.009) * Math.sin(TURN * 150 * t) + 0.16 * hiss(i) * Math.exp(-t / 0.004)
  }
}

// rush is the air over a light aircraft: how loud, and how high its top. It grows
// with the air's force, from nothing on the ground to as loud as the engine at the
// fastest it cruises, 95 m/s.
export function rush(speed: number): { gain: number; top: number } {
  const v = Math.min(Math.max(speed, 0) / 95, 1.3)
  return { gain: 0.2 * v * v, top: 250 + 1500 * v }
}

// ---- its own parachute ----

export type Cue = 'rocket' | 'taut' | 'opening' | 'drop'
export const LENGTHS: Record<Cue, number> = { rocket: 2, taut: 0.5, opening: 4, drop: 0.6 } // s
// cues are the sounds due between two moments after the pull: the rocket as it
// fires, the lines as they come taut, the canopy as it fills, and the aircraft as it
// drops level when the strap behind is cut. A replay moved along makes none.
export function cues(was: number, now: number, stages: readonly (readonly [number, string])[], cut: number): Cue[] {
  if (!(now > was) || now - was > 1) return []
  const at: [number, Cue][] = [[0, 'rocket'], [stages[0]?.[0] ?? 2, 'taut'], [stages[1]?.[0] ?? 4, 'opening'], [cut, 'drop']]
  return at.filter(([t]) => was <= t && now > t).map(([, cue]) => cue)
}
// flutter is how loud the filled canopy and its lines are overhead, coming down under it.
export const flutter = (seconds: number, full: number, torn: number, down: boolean): number => (down || !(seconds > 0) ? 0 : 0.11 * Math.min(1, Math.max(0, (seconds - full + 1) / 2)) * (1 - 0.5 * torn))

// die is a fall to nothing over so many seconds.
const die = (t: number, over: number): number => (t < 0 ? 0 : Math.exp(-t / over))
export const SHAPES: Record<Cue, (d: Float32Array, rate: number) => void> = {
  // a charge that throws the cover off, then the motor's roar, dying as it climbs away
  rocket: (d, rate) => {
    let low = 0
    for (let i = 0; i < d.length; i++) {
      const t = i / rate, white = hiss(i)
      low += (white - low) * (0.5 * die(t, 0.9) + 0.05)
      const roar = Math.min(1, t / 0.05) * (t < 1.2 ? 1 - 0.55 * (t / 1.2) : 0.45 * die(t - 1.2, 0.2))
      d[i] = 0.75 * white * die(t, 0.02) + 0.5 * Math.sin(TURN * 58 * t) * die(t, 0.09) + 0.75 * low * roar
    }
    ease(d, rate)
  },
  // a jerk through the straps
  taut: (d, rate) => {
    for (let i = 0; i < d.length; i++) {
      const t = i / rate
      d[i] = 0.7 * Math.sin(TURN * 64 * t) * die(t, 0.07) + 0.25 * hiss(i) * die(t, 0.03)
    }
    ease(d, rate)
  },
  // cloth beating as it fills, slower and heavier as it opens, and the pull as it stands full
  opening: (d, rate) => {
    const long = d.length / rate, full = 0.72 * long
    let low = 0, beat = 0
    for (let i = 0; i < d.length; i++) {
      const t = i / rate, share = Math.min(1, t / full)
      beat += (11 - 6 * share) / rate
      const flap = (1 - (beat % 1)) ** 3
      low += (hiss(i) - low) * (0.3 - 0.2 * share)
      d[i] = 1.1 * low * share * (0.35 + 0.65 * flap) * (t < full ? 1 : die(t - full, 0.35)) + 0.6 * Math.sin(TURN * 42 * (t - full)) * die(t - full, 0.22)
    }
    ease(d, rate)
  },
  // the cutters' crack, and the airframe settling into its straps
  drop: (d, rate) => {
    for (let i = 0; i < d.length; i++) {
      const t = i / rate
      d[i] = 0.5 * hiss(i) * die(t, 0.006) + 0.6 * Math.sin(TURN * 50 * (t - 0.12)) * die(t - 0.12, 0.1)
    }
    ease(d, rate)
  },
}
// ease brings a shot's end to nothing, against a click.
function ease(d: Float32Array, rate: number): void {
  const n = Math.min(d.length, Math.round(rate * 0.05))
  for (let k = 0; k < n; k++) d[d.length - 1 - k] *= k / n
}
