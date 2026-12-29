// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The spray a ship's bow throws up as it drops into a wave, laid from the clock and how she
// rides (world/games/air/sea), so every player sees the same burst off the same bow.

import { chance } from './damage'
import { carried } from './funnel'

type Point = [number, number, number]

// Jet is one spurt of it as it is drawn: its head, how far from its foot that is, how wide and how
// thick it is, and how much of its time is over, 0 to 1.
export interface Jet {
  x: number
  y: number
  z: number
  foot: Point
  wide: number
  alpha: number
  tint: Point
  seed: number
  gone: number
}

// Bow is a ship's waterline, her frame's metres: its ends along her, and where her sides lie at
// stations evenly from stern to stem, port then starboard.
interface Bow {
  stern: number
  stem: number
  sides: number[][]
}

const LASTS = 2.2 // s: the longest any of it is in the air
const JETS = 280 // of it in that time off one bow at full detail, were she plunging all the while
const THROWN = 0.45 // s: how long the water of one jet keeps leaving her side
const FLARE = 0.5 // m further out her sides lean for each metre up them
const TINT: Point = [0.92, 0.95, 0.97]

// plunge is how hard a stem drops at a time, 0 none to 1: from 0.35 m/s down, which a destroyer's
// at 30 kt in the trades passes every few waves, to 1.6, about the most hers does, and the harder
// the faster she drives into it. A guess: no figures for it are published
export function plunge(stem: Point, time: number, from: (time: number, at: Point) => Point | null): number {
  const [before, after] = [from(time - 0.5, stem), from(time + 0.5, stem)]
  if (!before || !after) return 0
  const way = Math.hypot(after[0] - before[0], after[2] - before[2])
  return Math.min(1, Math.max(0, (before[1] - after[1] - 0.35) / 1.25)) * Math.min(1, way / 8)
}

// side is how far off her middle a ship's side stands at her waterline, so far forward.
function side(bow: Bow, forward: number, board: number): number {
  const last = bow.sides.length - 1
  const at = Math.min(last, Math.max(0, ((forward - bow.stern) / (bow.stem - bow.stern)) * last))
  const [low, high] = [bow.sides[Math.floor(at)], bow.sides[Math.ceil(at)]]
  const of = (pair: number[]) => (board < 0 ? -pair[0] : pair[1])
  return of(low) + (of(high) - of(low)) * (at % 1)
}

// spray is what is in the air at a time off a ship's bow. Each jet left at a whole step of the
// clock from where the bow was, thrown up and out along the lean of her side, with most of her
// own way on it until the wind takes it, and falls back; from gives a place on her at a time, in
// the frame drawn in, or null where the sea was over it.
export function spray(bow: Bow, number: number, time: number, from: (time: number, at: Point) => Point | null, wind: { x: number; z: number }, detail: number, out: Jet[]): void {
  const every = LASTS / Math.max(1, Math.round(JETS * detail))
  const last = Math.floor(time / every)
  const [here, before] = [from(time, [bow.stem, 4, 0]), from(time - 1, [bow.stem, 4, 0])]
  const way = here && before ? [here[0] - before[0], here[2] - before[2]] : [0, 0]
  const speed = Math.hypot(way[0], way[1])
  for (let k = last - Math.round((LASTS + THROWN) / every) + 1; k <= last; k++) {
    const seed = number * 131 + 90001
    const [a, b, c, d] = [chance(k, seed), chance(k, seed + 7919), chance(k, seed + 15838), chance(k, seed + 23757)]
    const hard = plunge([bow.stem, 4, 0], k * every, from)
    if (hard <= 0 || d > 0.35 + 0.65 * hard) continue
    const up = (4 + 7 * c) * (0.4 + 0.6 * hard)
    const life = Math.min(LASTS, (2 * up) / 9.81 + 0.25)
    const board = b < 0.5 ? -1 : 1
    const back = 14 * a ** 1.5 // m aft of the stem, most of it at the stem
    const wide = 0.8 + 1.3 * chance(k, seed + 31676) ** 2
    // where what was thrown at a moment has got to: up and out along her side, falling, with most
    // of her own way on it until the wind takes it
    const since = time - k * every
    const reach = (age: number): Point | null => {
      const [gust, rise] = [0.6 * carried(age), up * age - 4.9 * age * age]
      const gone = [wind.x * gust + 0.8 * way[0] * (age - gust), wind.z * gust + 0.8 * way[1] * (age - gust)]
      // she gains on it, so it must clear her side where it has come to
      const forward = bow.stem - back - speed * age + (gone[0] * way[0] + gone[1] * way[1]) / Math.max(speed, 1)
      const off = side(bow, forward, board) + FLARE * Math.max(0, rise) + 0.4 * wide + (1 + 3 * c) * hard * age
      const at = from(time - age, [bow.stem - back, 4, board * off])
      return at && [at[0] + gone[0], at[1] - 3.5 + rise, at[2] + gone[1]]
    }
    if (since <= 0 || since - THROWN >= life) continue
    const [head, foot] = [reach(Math.min(since, life)), reach(Math.max(0, since - THROWN))]
    if (!head || !foot) continue
    const gone = Math.min(1, since / (life + THROWN))
    out.push({ x: head[0], y: head[1], z: head[2], foot: [head[0] - foot[0], head[1] - foot[1], head[2] - foot[2]], wide: wide * (1 + 1.8 * gone), alpha: (1.4 + 1.4 * hard) * Math.min(1, since / 0.08), tint: TINT, seed: b * 0.5 + c * 0.5, gone })
  }
}
