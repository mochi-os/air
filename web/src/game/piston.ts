// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// What a flat-six and its propeller sound like: two loops, the exhaust's and
// the blades', played as fast as the shaft turns, and how loud and how muffled
// each is. The rates are the engine's own (three firings a turn, a blade's
// passing for each blade); the tones and levels are ours, no recording being
// measured. Pure, so the shapes are tested where no AudioContext exists.

// Sound is what of an engine is heard: its shaft's speed, rad/s, its power, a
// share of the most it gives, and its blades. One windmilling dead has none.
export interface Sound {
  speed: number
  power: number
  blades: number
}

// The loops are laid at a cruise's speed, 40 turns a second, over two seconds,
// so that each holds whole cycles and repeats without a stumble.
export const LOOP = 2 // s
const TURNS = 40 // a second
export const SHAFT = TURNS * 2 * Math.PI // rad/s
const FIRINGS = TURNS * LOOP * 3
const RADIUS = 0.99 // m, both propellers' (flight manual, section 1)

// chance is a number from 0 to 1 that hangs on n alone, so a loop is always the
// same one.
function chance(n: number): number {
  let h = Math.imul(n + 1, 0x9e3779b1)
  h = Math.imul(h ^ (h >>> 15), 0x85ebca6b)
  h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35)
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296
}

// Six cylinders never fire quite alike: their shares, in firing order. The two
// banks fire in turn, each into its own pipe.
const CYLINDERS = [1, 0.8, 0.94, 0.86, 0.97, 0.76]

// exhaust_shape fills a loop with the firings: each a thump and the pipe's
// ring, dying as the next come, under a breath of the gas.
export function exhaust_shape(d: Float32Array): void {
  const every = d.length / FIRINGS
  const rate = d.length / LOOP
  let breath = 0
  for (let i = 0; i < d.length; i++) {
    const latest = Math.floor(i / every)
    let sum = 0
    let gas = 0
    for (let back = 0; back < 4; back++) {
      const firing = (latest - back + FIRINGS) % FIRINGS
      const t = (i - (latest - back) * every) / rate
      const force = CYLINDERS[firing % 6] * (0.92 + 0.16 * chance(firing))
      const ring = firing % 2 ? 236 : 212 // the two pipes' own notes, Hz
      const rise = Math.min(1, t / 0.0006)
      sum += force * rise * (Math.sin(2 * Math.PI * 118 * t) * Math.exp(-t / 0.0065) + 0.55 * Math.sin(2 * Math.PI * ring * t) * Math.exp(-t / 0.0045) + 0.2 * Math.sin(2 * Math.PI * 3.1 * ring * t) * Math.exp(-t / 0.0016))
      gas += force * Math.exp(-t / 0.003)
    }
    breath += (chance(i + 100000) * 2 - 1 - breath) * 0.35
    d[i] = 0.42 * sum + 0.16 * breath * gas
  }
}

// blades_shape fills a loop with the blades' passings: each a push and a pull
// of the air, narrow, so that a buzz of many harmonics rides on the note.
export function blades_shape(d: Float32Array, blades: number): void {
  const every = d.length / (TURNS * LOOP * blades)
  for (let i = 0; i < d.length; i++) {
    let x = (i % every) / every
    if (x > 0.5) x -= 1
    d[i] = -9.4 * x * Math.exp(-(x * x) / 0.0144) * 0.62
  }
}

export interface Mix {
  pace: number // the loops' playing speed
  exhaust: number // a gain
  blades: number // a gain
  muffle: number // Hz, what the cabin or the air lets through
}

// mix is how the loops play. The exhaust's force goes with the power, an idle's
// with little; the blades' is their tips' speed over sound's to a high power,
// why a propeller snarls at take-off and purrs in a cruise. Inside, the cabin
// and a headset take the top off both, and a cruise sits as loud as a jet at
// three quarters of its power.
export function mix(sound: Sound, outside: boolean): Mix {
  const speed = Math.max(sound.speed, 0)
  const tip = (speed * RADIUS) / 340
  const turning = Math.min(speed / 60, 1) // under an idle the voice goes with the shaft
  const power = Math.min(Math.max(sound.power, 0), 1)
  return {
    pace: speed / SHAFT,
    exhaust: power > 0 ? turning * (0.025 + 0.235 * power ** 0.6) : 0,
    blades: Math.min((outside ? 0.7 : 0.45) * tip ** 3.5 * (0.35 + 0.65 * power), 0.5),
    muffle: (outside ? 1500 : 480) + (outside ? 3200 : 900) * power,
  }
}
